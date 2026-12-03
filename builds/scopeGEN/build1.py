# scopeGEN — build1: motor de audio, aspecto común y panel Waveform (fase 1)
# Ejecutar DENTRO del COMP (Text DAT build1 → Run Script). Idempotente; conserva los valores del panel.
#
#   Representaciones 2D del audio tipo DAW, un panel por salida (cada uno con su Enable: apagado no cocina):
#     out1 Waveform (esta fase) · out2 Scope · out3 Bands · out4 BPM · out5 Dial · out6 Bars (fases 2 y 3)
#
#   audio: in1 (audio en bruto) → aud_src (Switch: silence si no hay canales) → aud_sel (Channel) → aud_mono
#          → aud_gain → null_aud
#   Waveform: null_aud → wave_blocks (Script CHOP numpy: anillo de bloques max / min / x² de la ventana, hasta
#          4096 bloques; parado con Freeze) → wave_data (CHOP to TOP rgb 32f)
#          → wave_cols (GLSL: min / max / rms por COLUMNA, con zoom y Scroll / Sweep; Resolution × 1)
#          → wave_glsl (GLSL Multi: fondo, rejilla, líneas de beat, onda, cabezal, cabecera, marco)
#          → wave_sw (Switch: blank si Waveform off) → out1
#   cabecera: wave_title / wave_info (Text TOP, blanco sobre transparente, solo cocinan al cambiar el texto)
#   estilo: style_table (fila = panel; 11 grupos rgba: 8 colores + marco / cabecera / rejilla / líneas)
#          → style_chop → style_tex (6 × 11, 32f), reescrito solo al cambiar un par de aspecto (#314)
#   tempo: beat_rate → beat_speed / beat_lib (libclock) → beat_src → null_beats; sec_rate → sec_speed → null_sec

comp = me.parent()
VERSION = '1.0.0'
PANELS = ['wave', 'scope', 'bands', 'bpm', 'dial', 'bars']
PFX = {'wave': 'Wave', 'scope': 'Scope', 'bands': 'Bands', 'bpm': 'Bpm', 'dial': 'Dial', 'bars': 'Bars'}

def setpar(o, name, val):
	p = getattr(o.par, name, None)
	if p is None:
		print('build1: AVISO, {} no tiene par {}'.format(o.path, name))
		return None
	try:
		p.val = val
	except Exception as e:
		print('build1: AVISO, {}.{} = {!r}: {}'.format(o.path, name, val, e))
	return p

def setexpr(o, name, expr):
	p = getattr(o.par, name, None)
	if p is None:
		print('build1: AVISO, {} no tiene par {}'.format(o.path, name))
		return
	p.expr = expr
	p.mode = ParMode.EXPRESSION

def make(optype, name, x, y):
	o = comp.op(name)
	if o is not None and o.OPType != optype.__name__:
		o.destroy()
		o = None
	if o is None:
		o = comp.create(optype, name)
	o.nodeX, o.nodeY = x, y
	return o

def connect(dst, idx, src):
	ic = dst.inputConnectors[idx]
	if ic.connections and ic.connections[0].owner != src:
		ic.disconnect()
	if not ic.connections:
		ic.connect(src)

# Parámetros: se CREAN solo si faltan y se ACTUALIZAN si existen (sin destruir páginas: destruirlas rompía un
# instante las expresiones de los otros paneles que las leen y Run Script avisaba de una excepción). Los valores
# del usuario se conservan; los menús con un valor que ya no existe vuelven al default.
def page(name):
	for x in comp.customPages:
		if x.name == name:
			return x
	return comp.appendCustomPage(name)

def _get(name, create):
	p = getattr(comp.par, name, None)
	if p is not None:
		return p, False
	return create()[0], True

def num(pg, kind, name, label, default, lo, hi, clamp=(True, False)):
	p, new = _get(name, lambda: (pg.appendInt if kind == 'i' else pg.appendFloat)(name, label=label))
	p.label = label
	p.default = default
	p.min = p.normMin = lo
	p.max = p.normMax = hi
	p.clampMin, p.clampMax = clamp
	if new:
		p.val = default
	return p

def menu(pg, name, label, names, labels, default):
	p, new = _get(name, lambda: pg.appendMenu(name, label=label))
	p.label = label
	p.menuNames, p.menuLabels = names, labels
	p.default = default
	if new or str(p.eval()) not in names:
		p.val = default
	return p

def toggle(pg, name, label, default):
	p, new = _get(name, lambda: pg.appendToggle(name, label=label))
	p.label = label
	p.default = default
	if new:
		p.val = default
	return p

def text(pg, name, label, default, kind='str'):
	fn = {'str': pg.appendStr, 'file': pg.appendFile, 'strmenu': pg.appendStrMenu}[kind]
	p, new = _get(name, lambda: fn(name, label=label))
	p.label = label
	p.default = default
	if new:
		p.val = default
	return p

def color(pg, name, label, rgba, alpha=False):
	p0 = getattr(comp.par, name + 'r', None)
	new = p0 is None
	ps = (pg.appendRGBA if alpha else pg.appendRGB)(name, label=label) if new else list(p0.tuplet)
	for p, v in zip(ps, rgba):
		p.default = v
		if new:
			p.val = v
	return ps[0]

def size2(pg, name, label, vals):
	p0 = getattr(comp.par, name + '1', None)
	new = p0 is None
	ps = pg.appendInt(name, label=label, size=2) if new else list(p0.tuplet)
	for sp, v in zip(ps, vals):
		sp.default = v
		sp.min = sp.normMin = 16
		sp.normMax = 3840
		sp.clampMin = True
		if new:
			sp.val = v
	return ps[0]

# ---------------------------------------------------------------------------
# 1. Parámetros
# ---------------------------------------------------------------------------
# colores por defecto (estilo de la librería: negro + flúor)
C = {'bg': (0.043, 0.043, 0.043, 1.0), 'motif': (0.863, 1.0, 0.18), 'accent': (0.929, 0.929, 0.918),
	 'dim': (0.36, 0.36, 0.345), 'headbg': (0.11, 0.11, 0.106), 'headtext': (0.929, 0.929, 0.918),
	 'frame': (0.929, 0.929, 0.918), 'grid': (0.929, 0.929, 0.918)}
CL = {'bg': 'Background', 'motif': 'Motif', 'accent': 'Accent', 'dim': 'Dim', 'headbg': 'Header Background',
	  'headtext': 'Header Text', 'frame': 'Frame', 'grid': 'Grid'}

pg = page('Audio')
text(pg, 'Audiochan', 'Channel (empty = mix of all)', '')
num(pg, 'f', 'Audiogain', 'Gain', 1.0, 0.0, 8.0)
toggle(pg, 'Freeze', 'Freeze', False)

pg = page('Tempo')
menu(pg, 'Sync', 'Tempo Sync', ['timeline', 'manual', 'free'], ['Timeline Tempo', 'Manual BPM', 'Free (1 beat = 1 s)'], 'timeline')
num(pg, 'f', 'Bpm', 'Manual BPM', 120.0, 40.0, 200.0)
num(pg, 'i', 'Beatsperbar', 'Beats per Bar', 4, 1, 16, (True, True))

PER = ('bg', 'motif', 'headbg')                 # colores que puede cambiar cada panel; el resto, siempre comunes

def head_info(pg, pfx):
	"""Lado derecho de la cabecera: Auto (info técnica del panel), Custom (texto propio) u Off."""
	menu(pg, pfx + 'infomode', 'Header Right', ['auto', 'custom', 'off'], ['Auto (panel info)', 'Custom Text', 'Off'], 'auto')
	text(pg, pfx + 'infotext', 'Header Right Text', '')
	comp.par[pfx + 'infotext'].enableExpr = "me.par.%sinfomode == 'custom'" % pfx

def panel_colors(pg, pfx):
	"""Background, Motif y Header Background por panel (con Colors = Per Panel); quita los de versiones previas."""
	for k in C:
		if k not in PER and getattr(comp.par, pfx + k + 'r', None) is not None:
			getattr(comp.par, pfx + k + 'r').destroy()   # destruye la tupla RGB entera
	first = True
	for k in PER:
		p = color(pg, pfx + k, CL[k], C[k], alpha=(k == 'bg'))
		if first:
			p.startSection = True
			first = False
		for sub in p.tuplet:
			sub.enableExpr = "me.par.Colormode == 'panel'"

pg = page('Waveform')
toggle(pg, 'Waveon', 'Enable (out1)', True)
for sub in size2(pg, 'Wavesize', 'Size', (1280, 320)).tuplet:
	sub.enableExpr = "me.par.Sizemode == 'panel'"
text(pg, 'Wavetitle', 'Title', 'WAVEFORM')
head_info(pg, 'Wave')
p = menu(pg, 'Wavewinunit', 'Window Unit', ['seconds', 'bars'], ['Seconds', 'Bars (tempo)'], 'seconds')
p.startSection = True
num(pg, 'f', 'Wavewindow', 'Window (s)', 4.0, 0.25, 30.0, (True, True))
menu(pg, 'Wavebars', 'Window (bars)', ['1', '2', '4', '8', '16'], ['1', '2', '4', '8', '16'], '4')
menu(pg, 'Wavemode', 'Mode', ['scroll', 'sweep'], ['Scroll (newest at right)', 'Sweep (write head)'], 'scroll')
num(pg, 'i', 'Waveres', 'Resolution (columns)', 400, 16, 2048, (True, True))
num(pg, 'f', 'Wavezoom', 'Zoom', 1.0, 1.0, 16.0, (True, True))
num(pg, 'f', 'Wavecenter', 'Zoom Center', 0.5, 0.0, 1.0, (True, True))
p = menu(pg, 'Wavestyle', 'Style', ['filled', 'outline', 'bars'], ['Filled', 'Outline', 'Bars'], 'filled')
p.startSection = True
menu(pg, 'Waveshape', 'Shape', ['minmax', 'mirror'], ['Min / Max', 'Mirrored'], 'minmax')
toggle(pg, 'Waverms', 'RMS Inside', True)
num(pg, 'f', 'Wavegain', 'Vertical Gain', 1.0, 0.1, 8.0)
toggle(pg, 'Wavebeats', 'Beat Lines', True)
toggle(pg, 'Wavehead', 'Playhead', True)
toggle(pg, 'Waveclip', 'Show Clipping (accent)', True)
panel_colors(pg, 'Wave')

pg = page('Colors')
menu(pg, 'Colormode', 'Colors', ['all', 'panel'], ['All Panels the Same', 'Per Panel (Background, Motif, Header Bg)'], 'all')
first = True
for k in C:
	p = color(pg, k[0].upper() + k[1:] + 'color', CL[k], C[k], alpha=(k == 'bg'))
	if first:
		p.startSection = True
		first = False

pg = page('Style')
menu(pg, 'Sizemode', 'Panel Size', ['panel', 'all'], ['Per Panel (on each panel page)', 'Same for All Panels'], 'panel')
size2(pg, 'Allsize', 'Size (All Panels)', (1280, 320))
for sub in comp.par.Allsize1.tuplet:
	sub.enableExpr = "me.par.Sizemode == 'all'"
p = toggle(pg, 'Frameon', 'Frame', True)
p.startSection = True
num(pg, 'f', 'Framewidth', 'Frame Width (px)', 1.0, 0.0, 16.0)
num(pg, 'f', 'Framepad', 'Inner Padding (px)', 10.0, 0.0, 64.0)
p = toggle(pg, 'Headeron', 'Header', True)
p.startSection = True
num(pg, 'f', 'Headerh', 'Header Height (px)', 26.0, 8.0, 120.0)
text(pg, 'Headerfont', 'Header Font', 'Consolas', 'strmenu')     # menuSource: al final (wave_title)
text(pg, 'Headerfontfile', 'Header Font File (overrides)', '', 'file')
num(pg, 'f', 'Headersize', 'Header Font Size (px)', 14.0, 6.0, 96.0)
toggle(pg, 'Headerbold', 'Header Bold', False)
num(pg, 'f', 'Headertracking', 'Header Tracking', 0.0, -5.0, 20.0, (False, False))
num(pg, 'f', 'Headerpad', 'Header Text Padding (px)', 10.0, 0.0, 64.0)
if getattr(comp.par, 'Headerinfo', None) is not None:   # 1.0 previa: ahora es por panel (Header Right)
	comp.par.Headerinfo.destroy()
num(pg, 'f', 'Headerline', 'Header Separator (px)', 1.0, 0.0, 8.0)
p = menu(pg, 'Gridstyle', 'Grid', ['off', 'lines', 'dots'], ['Off', 'Lines', 'Dots'], 'lines')
p.startSection = True
num(pg, 'i', 'Gridx', 'Grid Divisions X', 16, 1, 64, (True, True))
num(pg, 'i', 'Gridy', 'Grid Divisions Y', 4, 1, 32, (True, True))
num(pg, 'f', 'Gridwidth', 'Grid Line Width (px)', 1.0, 0.5, 8.0)
num(pg, 'f', 'Gridalpha', 'Grid Opacity', 0.12, 0.0, 1.0, (True, True))
p = num(pg, 'f', 'Linewidth', 'Line Width (px)', 2.0, 0.5, 16.0)
p.startSection = True
num(pg, 'f', 'Fillopacity', 'Fill Opacity', 0.45, 0.0, 1.0, (True, True))

pg = page('About')
for name, label, val in (('Version', 'Version', VERSION), ('Module', 'Module', 'scopeGEN · Módulo 38 · GEN'),
						 ('Docs', 'Docs', 'docs/modulos/scopeGEN_documentacion.md')):
	p = text(pg, name, label, val)
	p.readOnly = False
	p.val = val
	p.readOnly = True

for n in ('Wavewindow',):
	comp.par[n].enableExpr = "me.par.Wavewinunit == 'seconds'"
comp.par.Wavebars.enableExpr = "me.par.Wavewinunit == 'bars'"
comp.par.Wavecenter.enableExpr = 'me.par.Wavezoom > 1'
for n in ('Framewidth', 'Framepad'):
	comp.par[n].enableExpr = 'me.par.Frameon'
for n in ('Headerh', 'Headerfont', 'Headerfontfile', 'Headersize', 'Headerbold', 'Headertracking', 'Headerpad',
		  'Headerline'):
	comp.par[n].enableExpr = 'me.par.Headeron'
for n in ('Gridx', 'Gridy', 'Gridwidth', 'Gridalpha'):
	comp.par[n].enableExpr = "me.par.Gridstyle != 'off'"
comp.par.Bpm.enableExpr = "me.par.Sync == 'manual'"

try:
	comp.sortCustomPages(*[n for n in ('Audio', 'Waveform', 'Scope', 'Bands', 'BPM', 'Dial', 'Bars', 'Colors', 'Style', 'Tempo', 'About')
						   if n in [x.name for x in comp.customPages]])
except Exception as e:
	print('build1: AVISO, no pude ordenar páginas:', e)
print('build1: parámetros OK')

# ---------------------------------------------------------------------------
# 2. util
# ---------------------------------------------------------------------------
UTIL = '''# util de scopeGEN: tempo, ventana del Waveform, estado de la vista (congelable), estilo → textura.
# Python solo en expresiones baratas (una vez por frame, cacheadas) y al cambiar un par de aspecto.
import math

PANELS = ['wave', 'scope', 'bands', 'bpm', 'dial', 'bars']
PFX = {'wave': 'Wave', 'scope': 'Scope', 'bands': 'Bands', 'bpm': 'Bpm', 'dial': 'Dial', 'bars': 'Bars'}
COLORS = ['bg', 'motif', 'accent', 'dim', 'headbg', 'headtext', 'frame', 'grid']
PERPANEL = ('bg', 'motif', 'headbg')             # con Colors = Per Panel; los de la interfaz, siempre comunes


def rate(comp):
	"""Beats por segundo; lo integra beat_speed (sin saltos al cambiar el tempo)."""
	p = comp.par
	mode = p.Sync.eval()
	if mode == 'manual':
		return max(p.Bpm.eval(), 1.0) / 60.0
	if mode == 'free':
		return 1.0
	t = op('/local/time')
	try:
		return float(t.par.tempo.eval()) / 60.0 if t is not None else float(comp.time.tempo) / 60.0
	except Exception:
		return 2.0


def beats(comp):
	n = comp.op('null_beats')
	return float(n[0].eval()) if n is not None and n.numChans else 0.0


def seconds(comp):
	n = comp.op('null_sec')
	return float(n[0].eval()) if n is not None and n.numChans else 0.0


def wave_span(comp):
	"""Beats de la ventana en modo Bars (0 en Seconds)."""
	p = comp.par
	if p.Wavewinunit.eval() != 'bars':
		return 0.0
	return float(p.Wavebars.eval()) * max(int(p.Beatsperbar.eval()), 1)


def wave_window(comp):
	"""Segundos de la ventana del Waveform."""
	s = wave_span(comp)
	if s > 0:
		return s / max(rate(comp), 1e-3)
	return max(float(comp.par.Wavewindow.eval()), 0.05)


def info(comp, panel):
	"""Texto de la derecha de la cabecera: Header Right del panel = Auto (esta info), Custom (su texto) u Off."""
	p = comp.par
	mode = getattr(p, PFX[panel] + 'infomode', None)
	mode = mode.eval() if mode is not None else 'auto'
	if mode == 'off':
		return ''
	if mode == 'custom':
		return getattr(p, PFX[panel] + 'infotext').eval()
	if panel == 'wave':
		s = wave_span(comp)
		if s > 0:
			w = '%s BAR%s' % (p.Wavebars.eval(), '' if p.Wavebars.eval() == '1' else 'S')
		else:
			w = '%.2g s' % wave_window(comp)
		z = p.Wavezoom.eval()
		ch = p.Audiochan.eval().strip().upper() or 'MIX'
		return '  ·  '.join(x for x in (ch, w, ('x%.3g' % z) if z > 1.001 else '') if x)
	if panel == 'scope' and getattr(p, 'Scopewindow', None) is not None:
		ch = p.Audiochan.eval().strip().upper() or 'MIX'
		trig = 'TRIG' if p.Scopetrigger.eval() == 'rising' else 'FREE'
		return '  ·  '.join((ch, '%.3g ms' % p.Scopewindow.eval(), trig))
	if panel == 'bands' and getattr(p, 'Bandscount', None) is not None:
		def hz(f):
			return ('%.3g kHz' % (f / 1000.0)) if f >= 1000 else ('%d Hz' % round(f))
		return '%d  ·  %s – %s' % (p.Bandscount.eval(), hz(p.Bandsfmin.eval()), hz(p.Bandsfmax.eval()))
	sig = '%d/4' % int(p.Beatsperbar.eval())
	sync = {'timeline': 'SYNC', 'manual': 'MANUAL', 'free': 'FREE'}[p.Sync.eval()]
	if panel == 'bpm':
		return '  ·  '.join((sync, sig))
	if panel == 'dial' and getattr(p, 'Dialturn', None) is not None:
		return '  ·  '.join(('1 TURN / ' + ('BEAT' if p.Dialturn.eval() == 'beat' else 'BAR'), sig))
	if panel == 'bars' and getattr(p, 'Barscount', None) is not None:
		n = int(p.Barscount.eval())
		return '  ·  '.join(('%d BAR%s' % (n, '' if n == 1 else 'S'), sig))
	return ''


def content_res(comp, panel):
	"""Resolución del contenido de un panel (dentro del marco y del padding, bajo la cabecera)."""
	w, h = size(comp, panel)
	m = frame_w(comp) + float(comp.par.Framepad.eval())
	return max(int(round(w - 2 * m)), 1), max(int(round(h - 2 * m - head_h(comp))), 1)


def bpm_text(comp):
	d = int(comp.par.Bpmdecimals.eval()) if getattr(comp.par, 'Bpmdecimals', None) is not None else 1
	return '%.*f' % (d, rate(comp) * 60.0)


def pos_text(comp):
	"""Posición compás.beat (desde 1) dentro del ciclo de Bars (el reloj común cuenta desde que se abrió TD:
	el compás absoluto saldría en miles)."""
	b = int(beats(comp))
	bpb = max(int(comp.par.Beatsperbar.eval()), 1)
	nb = int(comp.par.Barscount.eval()) if getattr(comp.par, 'Barscount', None) is not None else 4
	return '%d.%d' % ((b // bpb) % max(nb, 1) + 1, b % bpb + 1)


def size(comp, panel):
	"""Tamaño del panel: el suyo o, con Panel Size = Same for All Panels, el común."""
	sm = getattr(comp.par, 'Sizemode', None)
	if sm is not None and sm.eval() == 'all':
		return max(int(comp.par.Allsize1.eval()), 16), max(int(comp.par.Allsize2.eval()), 16)
	pr = getattr(comp.par, PFX[panel] + 'size1', None)
	if pr is None:
		return 512, 512
	return max(int(pr.eval()), 16), max(int(getattr(comp.par, PFX[panel] + 'size2').eval()), 16)


def frame_w(comp):
	return float(comp.par.Framewidth.eval()) if comp.par.Frameon.eval() else 0.0


def head_h(comp):
	return float(comp.par.Headerh.eval()) if comp.par.Headeron.eval() else 0.0


def head_res(comp, panel):
	"""Resolución de los Text TOP de la cabecera: el ancho dentro del marco × el alto de la cabecera."""
	w, h = size(comp, panel)
	fw = frame_w(comp)
	return max(int(round(w - 2 * fw)), 1), max(int(round(head_h(comp))), 1)


def _col(comp, panel, key):
	p = comp.par
	per = key in PERPANEL and p.Colormode.eval() == 'panel' and getattr(p, PFX[panel] + key + 'r', None) is not None
	base = (PFX[panel] + key) if per else (key[0].upper() + key[1:] + 'color')
	r = getattr(p, base + 'r').eval()
	g = getattr(p, base + 'g').eval()
	b = getattr(p, base + 'b').eval()
	a = getattr(p, base + 'a', None)
	a = a.eval() if a is not None else 1.0
	if key == 'grid':
		a = p.Gridalpha.eval()
	return [r, g, b, a]


def style_row(comp, panel):
	"""11 grupos rgba: 8 colores | marco (ancho, padding, alto cabecera, separador) | rejilla (estilo, x, y,
	ancho) | líneas (ancho, opacidad del relleno, ·, ·)."""
	p = comp.par
	row = []
	for k in COLORS:
		row += _col(comp, panel, k)
	row += [frame_w(comp), p.Framepad.eval(), head_h(comp), p.Headerline.eval() if p.Headeron.eval() else 0.0]
	row += [['off', 'lines', 'dots'].index(p.Gridstyle.eval()), p.Gridx.eval(), p.Gridy.eval(), p.Gridwidth.eval()]
	row += [p.Linewidth.eval(), p.Fillopacity.eval(), 0.0, 0.0]
	return [round(float(v), 5) for v in row]


def write_style(comp):
	t = comp.op('style_table')
	if t is None:
		return
	names = ['s%d%s' % (i, c) for i in range(11) for c in 'rgba']
	if t.numRows != len(PANELS) + 1 or t.numCols != len(names):
		t.clear()
		t.appendRow(names)
		for _ in PANELS:
			t.appendRow([0] * len(names))
	for i, panel in enumerate(PANELS):
		for j, v in enumerate(style_row(comp, panel)):
			if t[i + 1, j].val != str(v):
				t[i + 1, j] = v
'''
ut = make(textDAT, 'util', 0, 600)
ut.par.language = 'python'
ut.text = UTIL
U = "op('util').module."
P = 'parent().par.'

# ---------------------------------------------------------------------------
# 3. Tempo (reloj común) y segundos
# ---------------------------------------------------------------------------
br = make(constantCHOP, 'beat_rate', 0, 400)
setpar(br, 'const0name', 'rate')
setexpr(br, 'const0value', U + 'rate(parent())')
bs = make(speedCHOP, 'beat_speed', 175, 400)
connect(bs, 0, br)
nb = make(nullCHOP, 'null_beats', 525, 400)
# reloj común de la librería (Sync = Timeline): builds/_shared/libclock_module.py (tools/splice_module.py)
LIBCLOCK = '''# libclock: reloj común de la librería para Sync = Timeline.
# Un solo contador de beats en op('/').storage['lib_clock'] = {'frame', 'beats'}: lo avanza el
# primer módulo que lo lee en cada frame (beats += frames / cookRate × tempo / 60) y todos los
# módulos en Timeline leen el mismo valor → sus golpes coinciden. Integra el tempo: no salta al
# cambiarlo (beats = absTime × tempo saltaba 16,8 beats con +0,1 BPM tras horas abiertas).
# Se inserta en cada módulo con tools/splice_module.py (bloque LIBCLOCK); fuente: este archivo.
import math

BAR = 16.0         # Resync global: la fase 0 cae en un múltiplo de 16 beats (sirve a cualquier Every)


def tempo():
	t = op('/local/time')
	try:
		return float(t.par.tempo.eval())
	except Exception:
		return 120.0


def beats():
	"""Beats del reloj común. Lee absTime.frame siempre: la expresión que lo use se recalcula cada frame."""
	f = absTime.frame
	root = op('/')
	st = root.fetch('lib_clock', None, search=False)
	bpm = tempo()
	if not isinstance(st, dict) or 'frame' not in st or 'beats' not in st:
		st = {'frame': f, 'beats': 0.0}  # desde 0: los CHOPs guardan float32 (a 23 000 beats, pasos de 0,002)
	elif st['frame'] != f:
		df = f - st['frame']
		if df < 0 or df > 600:                   # reinicio del proyecto o salto raro: un frame
			df = 1
		st['beats'] += df / max(project.cookRate, 1.0) * bpm / 60.0
		st['frame'] = f
	root.store('lib_clock', st)
	return st['beats']


def held(comp, running):
	"""Para un Constant CHOP 'beat_lib': el reloj común mientras el módulo corre; con la animación
	parada (Animate / Play off) se queda en el último valor (guardado en el storage del módulo)."""
	if running:
		b = beats()
		comp.store('lib_hold', b)
		return b
	return comp.fetch('lib_hold', 0.0, search=False)


def resync():
	"""Fase 0 AHORA para todos los módulos en Timeline (salta al siguiente múltiplo de BAR)."""
	b = beats()
	st = op('/').fetch('lib_clock', None, search=False)
	st['beats'] = (math.floor(b / BAR) + 1.0) * BAR
	op('/').store('lib_clock', st)
'''
lcd = make(textDAT, 'libclock', 700, 520)
lcd.par.language = 'python'
lcd.text = LIBCLOCK
bl = make(constantCHOP, 'beat_lib', 175, 520)
setpar(bl, 'const0name', 'rate')                # mismo nombre de canal que beat_speed
setexpr(bl, 'const0value', "op('libclock').module.held(parent(), op('beat_rate')[0].eval() > 0)")
bw = make(switchCHOP, 'beat_src', 350, 400)
connect(bw, 0, bs)
connect(bw, 1, bl)
setexpr(bw, 'index', "1 if parent().par.Sync.eval() == 'timeline' else 0")
connect(nb, 0, bw)
sr = make(constantCHOP, 'sec_rate', 0, 250)
setpar(sr, 'const0name', 'sec')
setpar(sr, 'const0value', 1.0)
ss = make(speedCHOP, 'sec_speed', 175, 250)
connect(ss, 0, sr)
nsec = make(nullCHOP, 'null_sec', 350, 250)
connect(nsec, 0, ss)

# ---------------------------------------------------------------------------
# 4. Audio
# ---------------------------------------------------------------------------
i1 = make(inCHOP, 'in1', 0, 0)
i1.par.label = 'audio'
sil = make(constantCHOP, 'silence', 0, -120)
setpar(sil, 'const0name', 'chan1')
setpar(sil, 'const0value', 0.0)
asrc = make(switchCHOP, 'aud_src', 175, 0)
connect(asrc, 0, sil)
connect(asrc, 1, i1)
setexpr(asrc, 'index', "1 if op('in1').numChans else 0")
asel = make(selectCHOP, 'aud_sel', 350, 0)
connect(asel, 0, asrc)
setexpr(asel, 'channames', "%sAudiochan.eval().strip() or '*'" % P)
amono = make(mathCHOP, 'aud_mono', 525, 0)
connect(amono, 0, asel)
setpar(amono, 'chanop', 'avg')
ag = make(mathCHOP, 'aud_gain', 700, 0)
connect(ag, 0, amono)
setexpr(ag, 'gain', P + 'Audiogain')
na = make(nullCHOP, 'null_aud', 875, 0)
connect(na, 0, ag)

# ---------------------------------------------------------------------------
# 5. Waveform: bloques (min / max / rms) → textura → columnas → dibujo
# ---------------------------------------------------------------------------
for n in ('env_max', 'env_min', 'env_rms', 'env_merge', 'trail_wave', 'wave_blocks', 'wave_blocks_callbacks'):
	o = comp.op(n)                              # restos de versiones anteriores
	if o is not None:
		o.destroy()
WDATA = '''# wave_data (Script TOP): anillo de bloques del Waveform en numpy, escrito directamente en la textura.
# Cada cook lee el trozo de audio del frame (null_aud), lo parte en bloques de B muestras (lo que sobra espera
# al siguiente) y guarda max / min / media de x² de los últimos NB bloques (la ventana; NB ≤ 4096, hasta
# 1000 bloques/s). Texel NB (el último) = la vista del frame: ventana (s), fase del Sweep, beats, beats/s,
# para que los shaders no necesiten expresiones Python por frame. Con Freeze no cambia nada.
import numpy as np

NBMAX = 4096
STATE = {}                                      # por ruta del Script TOP (no en su storage: escribirlo
                                                # durante el cook es un bucle de dependencias)


def onSetupParameters(scriptOp):
	return


def onPulse(par):
	return


def onCook(scriptOp):
	comp = scriptOp.parent()
	u = comp.op('util').module
	a = comp.op('null_aud')
	sr = float(a.rate) if a is not None and a.numChans else 44100.0
	w = u.wave_window(comp)
	nb = int(max(32, min(NBMAX, w * 1000.0)))
	B = max(1, int(round(sr * w / nb)))
	key = (sr, B, nb)
	st = STATE.get(scriptOp.path)
	if st is None or st['key'] != key:
		st = {'key': key, 'img': np.zeros((1, nb + 1, 4), dtype=np.float32), 'left': np.zeros(0, dtype=np.float32)}
	img = st['img']
	if not comp.par.Freeze.eval():
		if a is not None and a.numChans:
			buf = np.concatenate((st['left'], a[0].numpyArray()))
			k = len(buf) // B
			if k:
				blk = buf[:k * B].reshape(k, B)
				new = np.stack((blk.max(axis=1), blk.min(axis=1), (blk * blk).mean(axis=1)), axis=1)
				ring = img[0, :nb, :3]
				if k >= nb:
					ring[:] = new[-nb:]
				else:
					ring[:-k] = ring[k:]
					ring[-k:] = new
			st['left'] = buf[k * B:]
		b = u.beats(comp)
		span = u.wave_span(comp)
		ph = (b % span) / span if span > 0 else (u.seconds(comp) % w) / w
		img[0, nb] = (w, ph, b, u.rate(comp))
	STATE[scriptOp.path] = st
	scriptOp.copyNumpyArray(img)
	return
'''
wdd = make(textDAT, 'wave_data_callbacks', 1400, 150)
wdd.par.language = 'python'
wdd.text = WDATA
wd = make(scriptTOP, 'wave_data', 1400, 0)
for d in list(wd.docked):
	if d is not wdd:
		d.destroy()
setpar(wd, 'callbacks', 'wave_data_callbacks')
setpar(wd, 'format', 'rgba32float')

# ---- estilo → textura ----
st = make(tableDAT, 'style_table', 0, -350)
sc = make(dattoCHOP, 'style_chop', 175, -350)
setpar(sc, 'dat', 'style_table')
setpar(sc, 'output', 'chanpercol')
setpar(sc, 'firstrow', 'names')
setpar(sc, 'firstcolumn', 'values')
stx = make(choptoTOP, 'style_tex', 350, -350)
setpar(stx, 'chop', 'style_chop')
setpar(stx, 'dataformat', 'rgba')
setpar(stx, 'format', 'rgba32float')

COMMON = '''// scopeGEN: común a todos los paneles (fondo, rejilla, cabecera, marco). Alfa premultiplicado.
// Entradas: 1 = estilo (texelFetch(panel, grupo)), 2 = título, 3 = info de la cabecera.
#define STYLE 1
#define TITLE 2
#define INFO 3
vec4 S(int g) { return texelFetch(sTD2DInputs[STYLE], ivec2(PANEL, g), 0); }
void over(inout vec4 c, vec3 rgb, float a) { c = vec4(rgb * a, a) + c * (1.0 - a); }
float inBox(vec2 p, vec4 r) { vec2 d = min(p - r.xy, r.zw - p); return clamp(min(d.x, d.y) + 0.5, 0.0, 1.0); }
float lineCov(float dist, float w) { return clamp(w * 0.5 - dist + 0.5, 0.0, 1.0); }

// rectángulo del contenido (dentro del marco, bajo la cabecera, con padding)
vec4 contentRect(vec2 res)
{
	vec4 f = S(8);                                  // marco, padding, alto cabecera, separador
	return vec4(f.x + f.y, f.x + f.y, res.x - f.x - f.y, res.y - f.x - f.z - f.y);
}

void drawGrid(inout vec4 c, vec2 p, vec4 r)
{
	vec4 g = S(9);                                  // estilo (0 off, 1 lines, 2 dots), x, y, ancho
	if (g.x < 0.5) return;
	vec4 gc = S(7);
	vec2 sz = r.zw - r.xy;
	vec2 q = (p - r.xy) / sz * g.yz;                // en divisiones
	vec2 k = floor(q + 0.5);
	vec2 d = abs(q - k) * sz / g.yz;                // px a la línea más cercana
	bool ix = k.x > 0.5 && k.x < g.y - 0.5, iy = k.y > 0.5 && k.y < g.z - 0.5;
	float a;
	if (g.x < 1.5) a = max(ix ? lineCov(d.x, g.w) : 0.0, iy ? lineCov(d.y, g.w) : 0.0);
	else a = (ix && iy) ? clamp(g.w + 0.5 - length(d), 0.0, 1.0) : 0.0;
	over(c, gc.rgb, a * gc.a * inBox(p, r));
}

void drawChrome(inout vec4 c, vec2 p, vec2 res)
{
	vec4 f = S(8);
	float fw = f.x, hh = f.z, hl = f.w;
	if (hh > 0.5) {
		vec4 hr = vec4(fw, res.y - fw - hh, res.x - fw, res.y - fw);
		float a = inBox(p, hr);
		if (a > 0.0) {
			over(c, S(4).rgb, a);
			vec2 uv = (p - hr.xy) / (hr.zw - hr.xy);
			float t = max(texture(sTD2DInputs[TITLE], uv).a, texture(sTD2DInputs[INFO], uv).a);
			over(c, S(5).rgb, t * a);
		}
		if (hl > 0.0) over(c, S(6).rgb, lineCov(abs(p.y - (hr.y - hl * 0.5)), hl) * step(fw, p.x) * step(p.x, res.x - fw));
	}
	if (fw > 0.0) over(c, S(6).rgb, 1.0 - inBox(p, vec4(fw, fw, res.x - fw, res.y - fw)));
}
'''

COLS = '''// wave_cols: min / max / rms de cada COLUMNA del Waveform ((Resolution + 1) × 1), con zoom y Scroll / Sweep.
// Entrada 0 = wave_data: bloques (r max, g min, b media de x²; el más nuevo al final) + un último texel con la
// vista del frame (ventana s, fase del Sweep, beats, beats/s), que esta pasada copia a su última columna.
uniform vec4 uW;      // ·, ·, modo (0 scroll, 1 sweep), ·
uniform vec4 uV;      // columnas, zoom, centro del zoom, ·
out vec4 fragColor;

vec4 VW;              // la vista del frame

float back(float u)   // segundos hacia atrás de la posición u (0..1 de la ventana)
{
	return (uW.z < 0.5 ? (1.0 - u) : fract(VW.y - u)) * VW.x;
}

void main()
{
	int N = textureSize(sTD2DInputs[0], 0).x - 1;
	VW = texelFetch(sTD2DInputs[0], ivec2(N, 0), 0);
	if (int(gl_FragCoord.x) >= int(uV.x)) { fragColor = VW; return; }
	float x0 = floor(gl_FragCoord.x) / uV.x, x1 = (floor(gl_FragCoord.x) + 1.0) / uV.x;
	float u0 = uV.z + (x0 - 0.5) / uV.y, u1 = uV.z + (x1 - 0.5) / uV.y;
	float mn = 1e9, mx = -1e9, rms = 0.0;
	float valid = 0.0;
	if (u1 > 0.0 && u0 < 1.0) {
		u0 = clamp(u0, 0.0, 1.0);
		u1 = clamp(u1, 0.0, 1.0);
		float rt = float(N) / VW.x;                    // bloques por segundo (la textura cubre la ventana)
		float ia = float(N - 1) - back(u0) * rt, ib = float(N - 1) - back(u1) * rt;
		if (uW.z > 0.5 && ib < ia) ib = ia;           // la columna cruza el cabezal: solo un lado
		int a = int(floor(min(ia, ib))), b = int(ceil(max(ia, ib)));
		int n = max(b - a, 1);
		int stp = max(n / 96, 1);
		for (int i = 0; i <= 96; i++) {
			int k = a + i * stp;
			if (k > b) break;
			if (k < 0 || k >= N) continue;
			vec3 s = texelFetch(sTD2DInputs[0], ivec2(k, 0), 0).rgb;
			mx = max(mx, s.r);
			mn = min(mn, s.g);
			rms = max(rms, sqrt(max(s.b, 0.0)));
			valid = 1.0;
		}
	}
	if (valid < 0.5) { mn = 0.0; mx = 0.0; }
	fragColor = vec4(mn, mx, rms, valid);
}
'''

WAVE = '''// wave_glsl: panel Waveform. Entrada 0 = wave_cols (min, max, rms, válido por columna; la última columna =
// la vista del frame: ventana s, fase del Sweep, beats, beats/s).
uniform vec4 uW;      // ·, ·, modo (0 scroll, 1 sweep), beats por compás
uniform vec4 uV;      // columnas, zoom, centro del zoom, ganancia vertical
uniform vec4 uS;      // estilo (0 filled, 1 outline, 2 bars), forma (0 min/max, 1 mirror), RMS, clipping
uniform vec4 uB;      // ·, ·, líneas de beat, cabezal
out vec4 fragColor;

vec4 colAt(int i) { return texelFetch(sTD2DInputs[0], ivec2(clamp(i, 0, int(uV.x) - 1), 0), 0); }
vec2 shapeOf(vec4 c) { if (uS.y > 0.5) { float m = max(abs(c.x), abs(c.y)); return vec2(-m, m); } return c.xy; }

void main()
{
	vec4 VW = texelFetch(sTD2DInputs[0], ivec2(int(uV.x), 0), 0);
	vec2 res = uTDOutputInfo.res.zw;
	vec2 p = vUV.st * res;
	vec4 bg = S(0);
	vec4 c = vec4(bg.rgb * bg.a, bg.a);
	vec4 r = contentRect(res);
	drawGrid(c, p, r);
	vec2 sz = r.zw - r.xy;
	float u = (p.x - r.x) / sz.x;                   // 0..1 en la vista
	float inside = inBox(p, r);
	vec4 L = S(10);                                 // ancho de línea, opacidad del relleno
	float lw = L.x;
	// líneas de beat / compás (detrás de la onda)
	if (uB.z > 0.5 && VW.w > 0.0) {
		float ud = uV.z + (u - 0.5) / uV.y;
		float d = (uW.z < 0.5 ? (1.0 - ud) : fract(VW.y - ud)) * VW.x;
		float t = VW.z - d * VW.w;
		float k = floor(t + 0.5);
		float pxb = sz.x * uV.y / max(VW.x * VW.w, 1e-3);
		float a = lineCov(abs(t - k) * pxb, S(9).w);
		bool bar = mod(k, max(uW.w, 1.0)) < 0.5;
		over(c, bar ? S(2).rgb : S(3).rgb, a * inside * (bar ? 0.55 : 0.8) * step(4.0, pxb));
	}
	// onda
	float fi = u * uV.x;
	int i = int(floor(fi));
	vec4 cc = colAt(i);
	vec2 v = shapeOf(cc) * uV.w;
	float half_ = sz.y * 0.5, yc = r.y + half_;
	float y0 = yc + clamp(v.x, -1.0, 1.0) * half_, y1 = yc + clamp(v.y, -1.0, 1.0) * half_;
	bool clipd = uS.w > 0.5 && max(abs(v.x), abs(v.y)) >= 0.999;
	vec3 mc = S(1).rgb;
	if (cc.w > 0.5 && u >= 0.0 && u <= 1.0) {
		if (uS.x < 0.5 || uS.x > 1.5) {             // filled / bars
			float bw = sz.x / uV.x;
			float gap = (uS.x > 1.5 && bw >= 3.0) ? step(fract(fi), 0.72) : 1.0;
			float lo = min(y0, y1 - 1.0), hi = max(y1, y0 + 1.0);
			float a = clamp(min(p.y - lo, hi - p.y) + 0.5, 0.0, 1.0) * gap;
			over(c, mc, a * (uS.z > 0.5 ? L.y : 1.0) * inside);   // sin RMS, la onda va opaca
			if (uS.z > 0.5) {
				float rr = cc.z * uV.w * half_;
				float ar = clamp(min(p.y - (yc - rr), (yc + rr) - p.y) + 0.5, 0.0, 1.0) * gap;
				over(c, mc, ar * inside);
			}
		} else {                                     // outline: contornos superior e inferior
			vec2 vp = shapeOf(colAt(i - 1)) * uV.w;
			float a = 0.0;
			for (int s = 0; s < 2; s++) {
				float ya = yc + clamp(s == 0 ? v.y : v.x, -1.0, 1.0) * half_;
				float yb = yc + clamp(s == 0 ? vp.y : vp.x, -1.0, 1.0) * half_;
				float lo = min(ya, yb), hi = max(ya, yb);
				float dist = p.y < lo ? lo - p.y : (p.y > hi ? p.y - hi : 0.0);
				a = max(a, lineCov(dist, lw));
			}
			over(c, mc, a * inside);
			if (uS.z > 0.5) {
				float rr = cc.z * uV.w * half_;
				over(c, mc, clamp(min(p.y - (yc - rr), (yc + rr) - p.y) + 0.5, 0.0, 1.0) * L.y * inside);
			}
		}
		// saturación: una franja (Accent) arriba y abajo de las columnas que llegan a ±1
		if (clipd) {
			float m = max(2.0, lw * 1.5);
			over(c, S(2).rgb, (step(r.w - m, p.y) + step(p.y, r.y + m)) * inside);
		}
	}
	// cabezal
	if (uB.w > 0.5) {
		float uh = uW.z < 0.5 ? 1.0 : (VW.y - uV.z) * uV.y + 0.5;
		float xh = r.x + uh * sz.x - (uW.z < 0.5 ? lw * 0.5 : 0.0);
		if (uh >= 0.0 && uh <= 1.0) over(c, S(2).rgb, lineCov(abs(p.x - xh), lw) * step(r.y, p.y) * step(p.y, r.w));
	}
	drawChrome(c, p, res);
	fragColor = TDOutputSwizzle(c);
}
'''

def docked_shader(g, name, text, x, y):
	d = make(textDAT, name, x, y)
	d.par.language = 'glsl'
	d.text = text
	d.dock = g
	return d

def glsl_uniforms(g, unis):
	g.seq.vec.numBlocks = len(unis)
	for n, (uname, exprs) in enumerate(unis):
		setpar(g, 'vec%dname' % n, uname)
		for cn in 'xyzw':
			pv = getattr(g.par, 'vec%dvalue%s' % (n, cn))
			pv.mode = ParMode.CONSTANT
			pv.val = 0
		for cn, e in zip('xyzw', exprs):
			setexpr(g, 'vec%dvalue%s' % (n, cn), e)

def clean_docked(g, keep):
	for d in list(g.docked):
		if d not in keep:
			d.destroy()

WIDX = "['scroll', 'sweep'].index(%sWavemode.eval())" % P
wc = make(glslTOP, 'wave_cols', 1750, 0)
connect(wc, 0, wd)
dcs = docked_shader(wc, 'wave_cols_shader', COLS, 1750, 100)
setpar(wc, 'pixeldat', 'wave_cols_shader')
setpar(wc, 'outputresolution', 'custom')
setexpr(wc, 'resolutionw', P + 'Waveres + 1')       # + la columna con la vista del frame
setpar(wc, 'resolutionh', 1)
setpar(wc, 'format', 'rgba32float')
setpar(wc, 'inputfiltertype', 'nearest')
glsl_uniforms(wc, [('uW', ('0', '0', WIDX, '0')),
				   ('uV', (P + 'Waveres', P + 'Wavezoom', P + 'Wavecenter', '0'))])
clean_docked(wc, [dcs])

def header_text(name, panel, x, y, info):
	t = make(textTOP, name, x, y)
	setpar(t, 'outputresolution', 'custom')
	setexpr(t, 'resolutionw', "%shead_res(parent(), '%s')[0]" % (U, panel))
	setexpr(t, 'resolutionh', "%shead_res(parent(), '%s')[1]" % (U, panel))
	setexpr(t, 'text', ("%sinfo(parent(), '%s')" % (U, panel)) if info else (P + PFX[panel] + 'title'))
	setexpr(t, 'font', P + 'Headerfont')
	setexpr(t, 'fontfile', P + 'Headerfontfile')
	setexpr(t, 'bold', P + 'Headerbold')
	setpar(t, 'fontsizexunit', 'pixels')
	setexpr(t, 'fontsizex', P + 'Headersize')
	setpar(t, 'keepfontratio', True)
	setexpr(t, 'trackingx', P + 'Headertracking')
	setpar(t, 'alignx', 'right' if info else 'left')
	setpar(t, 'aligny', 'center')
	setpar(t, 'positionunit', 'pixels')
	setexpr(t, 'positionx', ('-' if info else '') + P + 'Headerpad')
	setpar(t, 'positiony', 0)
	for ch, v in (('fontcolorr', 1), ('fontcolorg', 1), ('fontcolorb', 1), ('fontalpha', 1), ('bgalpha', 0)):
		setpar(t, ch, v)
	return t

ttl = header_text('wave_title', 'wave', 1750, -150, False)
inf = header_text('wave_info', 'wave', 1750, -300, True)
wg = make(glslmultiTOP, 'wave_glsl', 1925, 0)
if [ic.connections[0].owner if ic.connections else None for ic in wg.inputConnectors][:4] != [wc, stx, ttl, inf]:
	for ic in reversed(list(wg.inputConnectors)):
		ic.disconnect()
	for j, s in enumerate((wc, stx, ttl, inf)):
		wg.inputConnectors[j].connect(s)
gcm = make(textDAT, 'glsl_common', 525, -350)   # lo reutilizan los paneles de build2 / build3
gcm.par.language = 'glsl'
gcm.text = COMMON
dws = docked_shader(wg, 'wave_glsl_shader', '#define PANEL 0\n' + COMMON + WAVE, 1925, 100)
setpar(wg, 'pixeldat', 'wave_glsl_shader')
setpar(wg, 'computedat', '')
setpar(wg, 'outputresolution', 'custom')
setexpr(wg, 'resolutionw', "%ssize(parent(), 'wave')[0]" % U)
setexpr(wg, 'resolutionh', "%ssize(parent(), 'wave')[1]" % U)
setpar(wg, 'format', 'rgba8fixed')
setpar(wg, 'inputfiltertype', 'nearest')
WS = "['filled', 'outline', 'bars'].index(%sWavestyle.eval())" % P
glsl_uniforms(wg, [('uW', ('0', '0', WIDX, P + 'Beatsperbar')),
				   ('uV', (P + 'Waveres', P + 'Wavezoom', P + 'Wavecenter', P + 'Wavegain')),
				   ('uS', (WS, "float(%sWaveshape.eval() == 'mirror')" % P, 'float(%sWaverms)' % P, 'float(%sWaveclip)' % P)),
				   ('uB', ('0', '0', 'float(%sWavebeats)' % P, 'float(%sWavehead)' % P))])
clean_docked(wg, [dws])

blank = make(constantTOP, 'blank', 1925, -300)
setpar(blank, 'outputresolution', 'custom')
setpar(blank, 'resolutionw', 16)
setpar(blank, 'resolutionh', 16)
for ch in ('colorr', 'colorg', 'colorb', 'alpha'):
	setpar(blank, ch, 0.0)
sw = make(switchTOP, 'wave_sw', 2100, 0)
connect(sw, 0, blank)
connect(sw, 1, wg)
setexpr(sw, 'index', '1 if %sWaveon else 0' % P)
o1 = make(outTOP, 'out1', 2275, 0)
connect(o1, 0, sw)
o1.par.label = 'Waveform'

# ---------------------------------------------------------------------------
# 6. Ejecutores
# ---------------------------------------------------------------------------
pe = make(parameterexecuteDAT, 'style_exec', 175, 750)
setpar(pe, 'op', '..')
setpar(pe, 'pars', '*')                         # todos: así valen también los colores de los paneles de build2 / build3
#                                                 (solo cambios de pars; write_style es barato)
setpar(pe, 'valuechange', True)
setpar(pe, 'onpulse', False)
pe.text = '''def onValueChange(par, prev):
	op('util').module.write_style(parent())
	return

def onValuesChanged(changes):
	return

def onPulse(par):
	return

def onExpressionChange(par, val, prev):
	return

def onExportChange(par, val, prev):
	return

def onEnableChange(par, val, prev):
	return

def onModeChange(par, val, prev):
	return
'''
pe.cook(force=True)
es = make(executeDAT, 'exec_start', 350, 600)
setpar(es, 'start', True)
setpar(es, 'create', True)
es.text = '''def onStart():
	op('util').module.write_style(parent())
	return

def onCreate():
	op('util').module.write_style(parent())
	return

def onExit():
	return

def onFrameStart(frame):
	return

def onFrameEnd(frame):
	return

def onPlayStateChange(state):
	return

def onDeviceChange():
	return

def onProjectPreSave():
	return

def onProjectPostSave():
	return
'''
try:
	comp.par.Headerfont.menuSource = "me.op('wave_title').par.font"   # me = el COMP    # la lista de fuentes del sistema
except Exception as e:
	print('build1: AVISO, menú de fuentes:', e)
ut.module.write_style(comp)
comp.par.opviewer = './out1'
print('build1: hecho')
