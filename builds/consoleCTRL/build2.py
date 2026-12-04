# consoleCTRL — build2: información, maqueta y estilo (fase 2)
# Ejecutar DENTRO del COMP DESPUÉS de build1 (Text DAT build2 → Run Script). Idempotente.
# Si se re-ejecuta build1, volver a ejecutar build2 (build1 rehace la lista sin Type / Height: build2 los repone en
# 'control' / 0 y las filas de información se perderían; build1 guarda la lista en el storage para build2).
#
#   Lista Ctl con Type: Control (parámetro), Section, Text, Separator, Preview (TOP), BPM / Beat, Audio Meter, Value
#   Add (menú) → añade una fila de información; Learn sigue añadiendo controles.
#   Controles nuevos: Field (Str, editable, Bind al parámetro) y File (File / Folder: diálogo del sistema).
#   Layout: Sections = Headers / Tabs (barra de pestañas; las filas antes de la 1.ª sección se ven siempre), Columns 1–4.
#   Style: fondo, filas, acento, texto, fuente (segura en Windows).
#   start: tick por frame solo si hay filas BPM (beat del reloj común, libclock) · relayout al cambiar de pestaña.

comp = me.parent()

def setpar(o, name, val):
	p = getattr(o.par, name, None)
	if p is None:
		print('build2: AVISO, {} no tiene par {}'.format(o.path, name))
		return None
	try:
		p.val = val
	except Exception as e:
		print('build2: AVISO, {}.{} = {!r}: {}'.format(o.path, name, val, e))
	return p

def make(optype, name, x, y):
	o = comp.op(name)
	if o is not None and o.OPType != optype.__name__:
		o.destroy()
		o = None
	if o is None:
		o = comp.create(optype, name)
	o.nodeX, o.nodeY = x, y
	return o

def text_dat(name, x, y, text):
	d = make(textDAT, name, x, y)
	d.text = text
	setpar(d, 'language', 'python')
	return d

CTLF = ['type', 'label', 'target', 'par', 'widget', 'min', 'max', 'step', 'height', 'size', 'show', 'metric']
# métricas de las filas Performance (build6); las nuevas, al final
METRICS = ['fps', 'cpu', 'gpu', 'ram', 'vram', 'temp', 'dropped']
METRIC_LABELS = ['FPS', 'CPU', 'GPU', 'RAM', 'VRAM', 'GPU Temp', 'Dropped Frames (10 s)']
SIZES = ['1', '3/4', '2/3', '1/2', '1/3', '1/4']
SIZE_LABELS = ['1/1 (full width)', '3/4', '2/3', '1/2', '1/3', '1/4']
TYPES = ['control', 'section', 'text', 'separator', 'preview', 'bpm', 'meter', 'value', 'reset', 'perf', 'bands']
TYPE_LABELS = ['Control (parameter)', 'Section', 'Text', 'Separator', 'Preview (TOP)', 'BPM / Beat', 'Audio Meter',
			   'Value (read only)', 'Restore Button (installation values)', 'Performance (perfmonCTRL)', 'Audio Bands (audioCTRL)']
WIDGETS = ['auto', 'slider', 'toggle', 'button', 'segments', 'dropdown', 'color', 'field', 'file']
WIDGET_LABELS = ['Auto (by parameter type)', 'Slider', 'Toggle', 'Button', 'Segments (menu, 2-4 options)',
				 'Dropdown (menu)', 'Color (hue / saturation / brightness)', 'Text Field', 'File / Folder']
FONTS = ['Bahnschrift', 'Segoe UI', 'Arial', 'Calibri', 'Consolas', 'Tahoma', 'Verdana', 'Trebuchet MS']

# ---------------------------------------------------------------------------
# 1. Parámetros: lista Ctl ampliada (Type, Height) + páginas Layout y Style
# ---------------------------------------------------------------------------
ctls = []
for b in comp.seq.Ctl.blocks:
	row = {}
	for f in CTLF:
		p = getattr(b.par, f.capitalize(), None)
		row[f] = p.eval() if p is not None else None
	ctls.append(row)
prev = comp.fetch('cc_blocks', None, search=False)  # build1 re-ejecutado: la lista completa de antes (sin Type)
if isinstance(prev, list) and len(prev) == len(ctls) and all(r.get('type') is None for r in ctls):
	for row, pr in zip(ctls, prev):
		for f in CTLF:
			if row.get(f) is None and pr.get(f) is not None:
				row[f] = pr[f]
saved = {}
for pg in comp.customPages:
	if pg.name in ('Layout', 'Style'):
		for p in pg.pars:
			if not p.readOnly and p.style not in ('Pulse', 'Momentary', 'Sequence', 'Header'):
				saved[p.name] = p.val
for pg in list(comp.customPages):
	if pg.name in ('Controls', 'Layout', 'Style'):
		pg.destroy()

pg = comp.appendCustomPage('Controls')
p = pg.appendMenu('Add', label='Add Item')[0]
p.menuNames = ['pick'] + TYPES[1:] + ['perfset']
p.menuLabels = ['Add…'] + TYPE_LABELS[1:] + ['Performance: FPS + CPU + GPU + RAM']
p.default = p.val = 'pick'
p = pg.appendSequence('Ctl', label='Item')[0]
p.startSection = True
p = pg.appendMenu('Type', label='Type')[0]
p.menuNames, p.menuLabels = TYPES, TYPE_LABELS
pg.appendStr('Label', label='Label / Text')
pg.appendStr('Target', label='Target (module / OP)')
pg.appendStr('Par', label='Parameter / Channel')
p = pg.appendMenu('Widget', label='Widget')[0]
p.menuNames, p.menuLabels = WIDGETS, WIDGET_LABELS
p = pg.appendFloat('Min', label='Min')[0]
p.default = 0
p = pg.appendFloat('Max', label='Max')[0]
p.default = 1
p = pg.appendFloat('Step', label='Step (0 = continuous)')[0]
p.default, p.min, p.clampMin, p.normMin, p.normMax = 0, 0, True, 0, 1
p = pg.appendFloat('Height', label='Height (px, 0 = auto)')[0]
p.default, p.min, p.clampMin, p.normMin, p.normMax = 0, 0, True, 0, 600
p = pg.appendMenu('Size', label='Width (side by side if they fit)')[0]
p.menuNames, p.menuLabels = SIZES, SIZE_LABELS
p.default = '1'
p = pg.appendToggle('Show', label='Show')[0]
p.default = True
p = pg.appendMenu('Metric', label='Metric (Performance)')[0]
p.menuNames, p.menuLabels = METRICS, METRIC_LABELS
p.default = 'fps'
pg.appendPulse('Up', label='Move Up')
pg.appendPulse('Down', label='Move Down')
pg.appendPulse('Delete', label='Delete')
comp.seq.Ctl.blockSize = 15
comp.seq.Ctl.numBlocks = max(len(ctls), 1)
# TD puede devolver a un bloque la definición que tenía antes (menú sin las opciones nuevas): la del bloque 0 a todos
for k in range(1, comp.seq.Ctl.numBlocks):
	for f in ('type', 'widget', 'size', 'metric'):
		p, t0 = getattr(comp.par, 'Ctl%d%s' % (k, f)), getattr(comp.par, 'Ctl0' + f)
		p.menuNames, p.menuLabels = t0.menuNames, t0.menuLabels
for k, row in enumerate(ctls):
	if row.get('type') is None:
		row['type'] = 'control'
	if row.get('height') is None:
		row['height'] = 0.0
	if row.get('size') not in SIZES:
		row['size'] = '1'
	if row.get('metric') not in METRICS:
		row['metric'] = 'fps'
	for f in CTLF:
		p = getattr(comp.par, 'Ctl%d%s' % (k, f), None)
		if p is not None and row.get(f) is not None:
			try:
				p.val = row[f]
			except Exception as e:
				print('restore: AVISO, item', k, f, e)
if not ctls:
	comp.par.Ctl0show = True

pg = comp.appendCustomPage('Layout')
p = pg.appendMenu('Sections', label='Sections')[0]
p.menuNames, p.menuLabels = ['headers', 'tabs'], ['Headers (all visible)', 'Tabs (one at a time)']
p.default = p.val = 'headers'
p = pg.appendInt('Columns', label='Columns')[0]
p.default = p.val = 1
p.min, p.max, p.normMin, p.normMax, p.clampMin, p.clampMax = 1, 4, 1, 4, True, True
p = pg.appendInt('Tab', label='Current Tab')[0]
p.default = p.val = 0
p.min, p.normMin, p.normMax, p.clampMin = 0, 0, 8, True
p = pg.appendInt('Padding', label='Padding (px, around the console)')[0]
p.default = p.val = 10
p.min, p.normMin, p.normMax, p.clampMin = 0, 0, 60, True
p.startSection = True
p = pg.appendInt('Spacing', label='Spacing (px, between items)')[0]
p.default = p.val = 3
p.min, p.normMin, p.normMax, p.clampMin = 0, 0, 30, True

pg = comp.appendCustomPage('Style')
for name, label, val in (('Bgcolor', 'Background', (0.07, 0.07, 0.07)), ('Rowcolor', 'Rows', (0.115, 0.115, 0.115)),
						 ('Accent', 'Accent', (0.863, 1.0, 0.18)), ('Textcolor', 'Text', (0.92, 0.92, 0.92))):
	t = pg.appendRGB(name, label=label)
	for p, v in zip(t, val):
		p.default = p.val = v
p = pg.appendStrMenu('Font', label='Font')[0]
p.menuNames = p.menuLabels = FONTS
p.default = p.val = 'Bahnschrift'

for name, val in saved.items():
	p = getattr(comp.par, name, None)
	if p is None:
		continue
	try:
		if p.style == 'Menu' and str(val) not in p.menuNames:
			print('restore: %s=%r ya no es válido' % (name, val))
		else:
			p.val = val
	except Exception as e:
		print('restore: AVISO', name, e)
print('build2: parámetros OK (%d items)' % len(ctls))

# ---------------------------------------------------------------------------
# 2. libclock (reloj común de la librería: beat de las filas BPM)
# ---------------------------------------------------------------------------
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
text_dat('libclock', -600, 450, LIBCLOCK)

# ---------------------------------------------------------------------------
# 3. util: fase 2 (sustituye funciones de build1; se corta en la marca al re-ejecutar)
# ---------------------------------------------------------------------------
UTIL2 = r'''F = ['type', 'label', 'target', 'par', 'widget', 'min', 'max', 'step', 'height', 'size', 'show', 'metric']
EMPTY = {'type': 'control', 'label': '', 'target': '', 'par': '', 'widget': 'auto', 'min': 0.0, 'max': 1.0,
		 'step': 0.0, 'height': 0.0, 'size': '1', 'show': True, 'metric': 'fps'}
FRAC = {'1': 1.0, '3/4': 0.75, '2/3': 2.0 / 3.0, '1/2': 0.5, '1/3': 1.0 / 3.0, '1/4': 0.25}
DISPLAY = ('section', 'text', 'separator', 'preview', 'bpm', 'meter', 'value', 'reset', 'perf', 'bands')
ADD_LABEL = {'section': 'Section', 'text': 'Instructions for the operator', 'separator': '', 'preview': 'Output',
			 'bpm': 'Tempo', 'meter': 'Audio', 'value': 'Value', 'reset': 'Restore', 'perf': '', 'bands': 'Audio Bands'}


_set_ctl_b1 = set_ctl


def set_ctl(comp, k, d):
	if k:                                            # un bloque que vuelve a crearse puede traer un menú antiguo
		for f in ('type', 'widget', 'size', 'metric'):
			p, t0 = getattr(comp.par, 'Ctl%d%s' % (k, f), None), getattr(comp.par, 'Ctl0' + f, None)
			if p is not None and t0 is not None and list(p.menuNames) != list(t0.menuNames):
				p.menuNames, p.menuLabels = t0.menuNames, t0.menuLabels
	_set_ctl_b1(comp, k, d)


def nctl(comp):
	n = comp.seq.Ctl.numBlocks
	if n == 1 and not comp.par.Ctl0par.eval() and comp.par.Ctl0type.eval() == 'control' \
			and not comp.par.Ctl0label.eval():
		return 0
	return n


def kind(par):
	if par.isPulse or par.isMomentary:
		return 'pulse'
	if par.isToggle:
		return 'toggle'
	if par.style in ('RGB', 'RGBA'):
		return 'color'
	if par.isMenu:
		return 'menu'
	if par.style in ('File', 'Folder', 'FileSave'):
		return 'file'
	if par.style == 'Str':
		return 'str'
	if par.isOP:
		return 'op'                                  # CHOP, DAT, TOP, COMP…: campo con la ruta del operador
	if par.isNumber:
		return 'num'
	return None


OK = {'slider': 'num', 'toggle': 'toggle', 'button': 'pulse', 'segments': 'menu', 'dropdown': 'menu',
	  'color': 'color', 'field': 'str', 'file': 'file'}


def widget(d, par):
	k = kind(par)
	if k is None:
		return None
	w = d['widget']
	if w != 'auto' and (OK.get(w) == k or (w == 'field' and par.style == 'StrMenu')):
		return w                                     # un StrMenu (fuente, dispositivo…) admite también texto libre
	if k == 'menu' and (par.style == 'StrMenu' or par.menuSource):
		return 'dropdown'                            # lista que cambia (Style según Font): nunca segmentos fijos
	return {'pulse': 'button', 'toggle': 'toggle', 'color': 'color', 'str': 'field', 'op': 'field', 'file': 'file',
			'num': 'slider'}.get(k) or ('segments' if 2 <= len(par.menuNames) <= 4 else 'dropdown')


def add_item(comp, t):
	if t not in ADD_LABEL:
		return
	k = nctl(comp)
	if k >= comp.seq.Ctl.numBlocks:
		comp.seq.Ctl.numBlocks = k + 1
	d = dict(EMPTY)
	d['type'], d['label'] = t, ADD_LABEL[t]
	if t == 'meter':                                  # la entrada de audio del proyecto, si está
		for o in comp.parent().findChildren(type=COMP, depth=1):
			if o.name.startswith('setupCTRL'):
				d['target'] = o.name
				break
	set_ctl(comp, k, d)
	status(comp, 'added: %s (fill Target / Label in Controls)' % t)
	schedule(comp)


def mix(a, b, t):
	return tuple(x + (y - x) * t for x, y in zip(a, b))


def load_style(comp):
	global BG, ROW, PRESS, BTN, TRACK, ACC, TXT, DIM, FONT
	g = lambda n: tuple(float(getattr(comp.par, n + ch).eval()) for ch in 'rgb')
	BG, ROW, ACC, TXT = g('Bgcolor'), g('Rowcolor'), g('Accent'), g('Textcolor')
	PRESS = mix(ROW, TXT, 0.08)
	BTN = mix(ROW, TXT, 0.05)
	TRACK = mix(ROW, TXT, 0.16)
	DIM = mix(ROW, TXT, 0.55)
	FONT = comp.par.Font.eval() or 'Arial'


def text(parent, name, x, y, w, h, txt='', expr=None, color=None, size=15, align='left'):
	t = parent.create(textCOMP, name)
	for dd in list(t.docked):                         # el Text COMP crea y acopla su callbacks DAT (#161)
		dd.destroy()
	t.par.callbacks = ''
	t.par.x, t.par.y, t.par.w, t.par.h = int(x), int(y), max(1, int(w)), max(1, int(h))
	if expr:
		t.par.text.expr = expr
		t.par.text.mode = ParMode.EXPRESSION
	else:
		t.par.text = txt
	t.par.font = FONT
	t.par.fontsizeunits = 'panelunits'
	t.par.fontsize = size
	t.par.scaletofit = 'onlyshrink'                  # en elementos estrechos (1/3, 1/4) el texto encoge, no se pisa
	t.par.alignx = align
	t.par.aligny = 'center'
	t.par.textpaddingl = t.par.textpaddingr = 0
	rgb(t, 'fontcolor', TXT if color is None else color)
	t.par.bgalpha = 0
	t.par.editmode = 'locked'
	return t


def setexpr(p, e):
	p.expr = e
	p.mode = ParMode.EXPRESSION


def base_pars(r, kd, d):
	pg = r.appendCustomPage('Row')
	for name, val in (('Kind', kd), ('Target', d['target']), ('Parname', d['par'])):
		p = pg.appendStr(name)[0]
		p.val = val
	p = pg.appendToggle('Pressed')[0]
	p.val = False
	return pg


def find_top(comp, t):
	o = target_op(comp, t)
	if o is None:
		return None
	if o.isTOP:
		return o
	if o.isCOMP:
		outs = sorted((c for c in o.children if c.OPType == 'outTOP'), key=lambda c: c.name)
		return outs[0] if outs else None
	return None


def find_chop(comp, t):
	o = target_op(comp, t)
	if o is None:
		return None
	if o.isCHOP:
		return o
	if o.isCOMP:
		outs = sorted((c for c in o.children if c.OPType == 'outCHOP'), key=lambda c: c.name)
		for c in outs:
			if c.chan('rms') is not None:
				return c
		return outs[0] if outs else None
	return None


def db_norm(x):
	import math
	x = abs(float(x))
	return max(0.0, min(1.0, (20.0 * math.log10(max(x, 1e-6)) + 60.0) / 60.0))


def meter(r):
	"""(rms, pico, clip) normalizados de −60 a 0 dB para una fila Audio Meter (0 si no hay canales)."""
	src = r.par.Src.eval()
	o = r.parent(3).op(src) if src else None
	if o is None or not o.isCHOP or o.numChans == 0:
		return (0.0, 0.0, 0.0)
	c_rms = o.chan('rms')                             # un Channel puede valer 0: comparar con None, no con 'or'
	if c_rms is None:
		c_rms = o[0]
	c_pk = o.chan('peak')
	if c_pk is None:
		c_pk = c_rms
	c_clip = o.chan('clip')
	return (db_norm(c_rms.eval()), db_norm(c_pk.eval()), float(c_clip.eval()) if c_clip is not None else 0.0)


def disp(r):
	k = r.par.Kind.eval()
	if k == 'value':
		v = r.par.Value.eval()
		try:
			f = float(v)
		except Exception:
			return str(v)
		if f.is_integer() and abs(f) < 1e9:
			return str(int(f))
		return ('%.1f' if abs(f) >= 100 else '%.2f') % f
	if k == 'file':
		import os
		v = str(r.par.Value.eval())
		return os.path.basename(v.rstrip('/')) or v or '(none)'
	return _disp_b1(r)


def outval(r):
	if r.par.Kind.eval() in DISPLAY + ('field', 'file'):
		return 0.0
	return _outval_b1(r)


def build_control(comp, ui, name, k, d, par, w, label, G):
	S, RW, pad, fs, fsl = G['S'], G['RW'], G['pad'], G['fs'], G['fsl']
	kd = kind(par)
	x0, x1 = pad / RW, (RW - pad) / RW
	subs = []
	if w == 'color':
		subs = ['h', 's', 'v'] + (['a'] if len(par.tuplet) == 4 else [])
		x0 = (pad + 22 * S) / RW
		h = int(round((34 + 22 * len(subs) + 8) * S))
	elif w == 'slider':
		h = int(round(58 * S))
	elif w == 'segments':
		h = int(round(66 * S))
	elif w == 'button':
		h = int(round(46 * S))
	else:
		h = int(round(44 * S))
	r = G['mkrow'](name, h)
	if w in ('field', 'file'):
		pg = base_pars(r, w, d)
		p = pg.appendStr('Value')[0]
		setexpr(p, 'me.parent(3).op(%r).par.%s.%s' % (d['target'], d['par'], 'val' if kd == 'op' else 'eval()'))
		p = pg.appendStr('Disp')[0]
		setexpr(p, "me.parent(2).op('util').module.disp(me)")
		p = pg.appendFloat('Out')[0]
	else:
		row_pars(r, k, kd, w, d, par, x0, x1)
	if w == 'button':
		rgb_expr(r, 'bgcolor', 'me.par.Pressed', ACC, BTN)
		t = text(r, 'label', pad, 0, RW - 2 * pad, h, label, size=fs, align='center')
		rgb_expr(t, 'fontcolor', 'me.parent().par.Pressed', INK, TXT)
	else:
		rgb_expr(r, 'bgcolor', 'me.par.Pressed', PRESS, ROW)
	if w == 'slider':
		ly = h - int(round(30 * S))
		text(r, 'label', pad, ly, RW * 0.62 - pad, 22 * S, label, size=fs)
		text(r, 'value', RW * 0.5, ly, RW * 0.5 - pad, 22 * S, expr='me.parent().par.Disp', color=ACC, size=fs,
			 align='right')
		th = max(2, int(round(6 * S)))
		ty = int(round(14 * S))
		tw = RW - 2 * pad
		tr = box(r, 'track', pad, ty, tw, th, TRACK)
		f = box(tr, 'fill', 0, 0, 1, th, ACC)
		setexpr(f.par.w, 'max(1, int(me.parent().par.w * me.parent(2).par.Norm))')
		kw = max(2, int(round(4 * S)))
		kh = int(round(18 * S))
		kn = box(r, 'knob', 0, ty + th / 2 - kh / 2, kw, kh, TXT)
		setexpr(kn.par.x, 'int(%d + me.parent().par.Norm * %d - %d)' % (pad, tw, kw // 2))
	elif w == 'toggle':
		bw, bh = int(round(46 * S)), int(round(24 * S))
		text(r, 'label', pad, 0, RW - 2 * pad - bw - 8 * S, h, label, size=fs)
		b = box(r, 'switch', RW - pad - bw, (h - bh) / 2, bw, bh, TRACK)
		rgb_expr(b, 'bgcolor', 'me.parent().par.Value', ACC, TRACK)
		dw = bh - int(round(6 * S))
		dot = box(b, 'dot', 0, (bh - dw) / 2, dw, dw, DIM)
		setexpr(dot.par.x, '%d if me.parent(2).par.Value else %d' % (bw - dw - int(round(3 * S)), int(round(3 * S))))
		rgb_expr(dot, 'bgcolor', 'me.parent(2).par.Value', INK, DIM)
	elif w == 'dropdown':
		text(r, 'label', pad, 0, RW * 0.45 - pad, h, label, size=fs)
		bw, bh = RW * 0.55 - pad, int(round(28 * S))
		b = box(r, 'field', RW * 0.45, (h - bh) / 2, bw, bh, TRACK)
		text(b, 'value', 10 * S, 0, bw - 34 * S, bh, expr='me.parent(2).par.Disp', color=ACC, size=fs)
		text(b, 'arrow', bw - 24 * S, 0, 16 * S, bh, 'v', color=DIM, size=fsl, align='center')
	elif w == 'segments':
		ly = h - int(round(28 * S))
		text(r, 'label', pad, ly, RW - 2 * pad, 22 * S, label, size=fs)
		names, labels = list(par.menuNames), list(par.menuLabels)
		sh = int(round(26 * S))
		sg = max(1, int(round(3 * S)))
		sw = (RW - 2 * pad - sg * (len(names) - 1)) / max(1, len(names))
		for i, (nm, lb) in enumerate(zip(names, labels)):
			cond = 'me.parent(%%d).par.Value.eval() == %r' % nm
			sb = box(r, 'seg%d' % i, pad + i * (sw + sg), int(round(10 * S)), sw, sh, TRACK)
			rgb_expr(sb, 'bgcolor', cond % 1, ACC, TRACK)
			st = text(sb, 'label', 0, 0, sw, sh, lb, size=fsl, align='center')
			rgb_expr(st, 'fontcolor', cond % 2, INK, TXT)
	elif w == 'color':
		ly = h - int(round(30 * S))
		text(r, 'label', pad, ly, RW * 0.5 - pad, 22 * S, label, size=fs)
		sww, swh = int(round(46 * S)), int(round(18 * S))
		sw_ = box(r, 'swatch', RW - pad - sww, ly + (22 * S - swh) / 2, sww, swh, TXT)
		for ch in 'rgb':
			setexpr(getattr(sw_.par, 'bgcolor' + ch), 'me.parent().par.Value' + ch)
		text(r, 'value', RW * 0.4, ly, RW * 0.6 - pad - sww - 10 * S, 22 * S, expr='me.parent().par.Disp', color=ACC,
			 size=fsl, align='right')
		tx0 = int(round(pad + 22 * S))
		tw = RW - pad - tx0
		kw, kh = max(2, int(round(4 * S))), int(round(14 * S))
		centers = []
		for i, sname in enumerate(subs):
			cy = h - (34 + 22 * (i + 0.5)) * S
			centers.append([sname, cy / h])
			text(r, 'l' + sname, pad, cy - 9 * S, 18 * S, 18 * S, {'h': 'H', 's': 'S', 'v': 'B', 'a': 'A'}[sname],
				 color=DIM, size=fsl)
			th = max(2, int(round((8 if sname == 'h' else 6) * S)))
			tr = box(r, 't' + sname, tx0, cy - th / 2, tw, th, TRACK)
			norm = {'h': 'Hn', 's': 'Sn', 'v': 'Vn', 'a': 'Valuea'}[sname]
			if sname == 'h':
				n = 24
				for j in range(n):
					xa, xb = int(round(j * tw / n)), int(round((j + 1) * tw / n))
					box(tr, 'hue%d' % j, xa, 0, xb - xa, th, colorsys.hsv_to_rgb((j + 0.5) / n, 1, 1))
			else:
				f = box(tr, 'fill', 0, 0, 1, th, TXT)
				setexpr(f.par.w, 'max(1, int(me.parent().par.w * me.parent(2).par.%s))' % norm)
				if sname != 'a':
					for ch in 'rgb':
						setexpr(getattr(f.par, 'bgcolor' + ch), 'me.parent(2).par.Value' + ch)
			kn = box(r, 'k' + sname, 0, cy - kh / 2, kw, kh, TXT)
			setexpr(kn.par.x, 'int(%d + me.parent().par.%s * %d - %d)' % (tx0, norm, tw, kw // 2))
		r.par.Subs = json.dumps(centers)
	elif w == 'field':
		text(r, 'label', pad, 0, RW * 0.4 - pad, h, label, size=fs)
		bw, bh = RW * 0.6 - pad, int(round(28 * S))
		b = box(r, 'box', RW * 0.4, (h - bh) / 2, bw, bh, TRACK)
		e = text(b, 'edit', 8 * S, 0, bw - 16 * S, bh, '', color=ACC, size=fs)
		e.par.editmode = 'editable'
		# edit → box → fila → ui → consola → su padre
		e.par.text.bindExpr = 'me.parent(5).op(%r).par.%s' % (d['target'], d['par'])
		e.par.text.mode = ParMode.BIND                # escribir en el campo (Enter) = escribir en el parámetro
	elif w == 'file':
		text(r, 'label', pad, 0, RW * 0.4 - pad, h, label, size=fs)
		bw, bh = RW * 0.6 - pad, int(round(28 * S))
		b = box(r, 'field', RW * 0.4, (h - bh) / 2, bw, bh, TRACK)
		text(b, 'value', 10 * S, 0, bw - 44 * S, bh, expr='me.parent(2).par.Disp', color=ACC, size=fsl)
		text(b, 'dots', bw - 34 * S, 0, 26 * S, bh, '...', color=DIM, size=fsl, align='center')
	return r


def build_display(comp, ui, name, t, d, G):
	S, RW, pad, fs, fsl = G['S'], G['RW'], G['pad'], G['fs'], G['fsl']
	label = d['label']
	hset = float(d['height'] or 0) * S
	if t == 'separator':
		h = int(round(hset or 12 * S))
		r = G['mkrow'](name, h, BG)
		base_pars(r, t, d)
		box(r, 'line', pad, h / 2, RW - 2 * pad, 1, mix(BG, TXT, 0.25))
		return r
	if t == 'section':
		h = int(round(36 * S))
		r = G['mkrow'](name, h, BG)
		base_pars(r, t, d)
		text(r, 'label', pad * 0.4, 4 * S, RW - pad * 0.8, h - 6 * S, (label or 'Section').upper(), color=ACC,
			 size=fsl)
		box(r, 'line', pad * 0.4, 2 * S, RW - pad * 0.8, 1, mix(BG, ACC, 0.6))
		return r
	if t == 'text':
		probe = text(ui, '_probe', 0, 0, 10, 10)
		probe.par.font, probe.par.fontsizeunits, probe.par.fontsize = FONT, 'panelunits', fsl
		lines, lh = 0, fsl * 1.35
		for para in (label or '').split('\n'):
			wpx = probe.evalTextSize(para or ' ')[0]
			lines += max(1, int(wpx // max(1, RW - 2 * pad)) + 1)
		probe.destroy()
		h = int(round(hset or (lines * lh + 16 * S)))
		r = G['mkrow'](name, h, BG)
		base_pars(r, t, d)
		tx = text(r, 'label', pad, 6 * S, RW - 2 * pad, h - 12 * S, label, color=DIM, size=fsl)
		tx.par.type = 'multiline'                     # sin esto wordwrap no salta de línea
		tx.par.wordwrap = True
		tx.par.aligny = 'top'
		return r
	if t == 'preview':
		top = find_top(comp, d['target'])
		lh = int(round(26 * S)) if label else 0
		iw = RW - 2 * pad
		if top is None:
			return None
		try:
			aspect = float(top.height) / max(1.0, float(top.width))
		except Exception:
			aspect = 9.0 / 16.0
		ih = int(round(hset or max(40 * S, min(700 * S, iw * aspect))))
		h = ih + lh + int(round(16 * S))
		r = G['mkrow'](name, h)
		base_pars(r, t, d)
		if label:
			text(r, 'label', pad, h - lh - 4 * S, iw, lh, label, size=fs)
		img = box(r, 'img', pad, 8 * S, iw, ih, (0, 0, 0))
		setexpr(img.par.top, 'me.parent(4).op(%r)' % rel_path(comp, top))
		img.par.topfill = 'best'
		return r
	if t == 'bpm':
		h = int(round(44 * S))
		r = G['mkrow'](name, h)
		pg = base_pars(r, t, d)
		p = pg.appendInt('Beat')[0]
		p.val = -1
		sig = G['sig']
		bw, bg_ = int(round(12 * S)), int(round(5 * S))
		bx0 = RW - pad - sig * bw - (sig - 1) * bg_
		for i in range(sig):
			b = box(r, 'b%d' % i, bx0 + i * (bw + bg_), (h - bw) / 2, bw, bw, TRACK)
			rgb_expr(b, 'bgcolor', 'me.parent().par.Beat == %d' % i, ACC if i else TXT, TRACK)
		vw = int(round(86 * S))                       # '128.0 BPM'
		lw = bx0 - 10 * S - vw - pad - 8 * S
		if lw >= 40 * S:                              # estrecho (1/2, 1/3): sin etiqueta, solo el tempo
			text(r, 'label', pad, 0, lw, h, label or 'Tempo', size=fs)
			vx = bx0 - 10 * S - vw
		else:
			vx = pad
			vw = bx0 - 10 * S - pad
		text(r, 'value', vx, 0, vw, h, expr="'%.1f BPM' % me.parent(3).op('libclock').module.tempo()", color=ACC,
			 size=fs, align='right' if lw >= 40 * S else 'left')
		G['bpmrows'].append(r.path)
		return r
	if t == 'meter':
		ch = find_chop(comp, d['target'])
		if ch is None:
			return None
		h = int(round(48 * S))
		r = G['mkrow'](name, h)
		pg = base_pars(r, t, d)
		p = pg.appendStr('Src')[0]
		p.val = rel_path(comp, ch)
		for i, nm in enumerate(('Rmsn', 'Peakn', 'Clip')):
			p = pg.appendFloat(nm)[0]
			setexpr(p, "me.parent(2).op('util').module.meter(me)[%d]" % i)
		ly = h - int(round(28 * S))
		text(r, 'label', pad, ly, RW - 2 * pad, 22 * S, label or 'Audio', size=fs)
		led = int(round(12 * S))
		th = max(3, int(round(8 * S)))
		tw = RW - 2 * pad - led - int(round(10 * S))
		tr = box(r, 'track', pad, int(round(12 * S)), tw, th, TRACK)
		f = box(tr, 'fill', 0, 0, 1, th, ACC)
		setexpr(f.par.w, 'max(1, int(me.parent().par.w * me.parent(2).par.Rmsn))')
		kw = max(2, int(round(3 * S)))
		pk = box(r, 'peak', 0, int(round(12 * S)) - 3 * S, kw, th + 6 * S, TXT)
		setexpr(pk.par.x, 'int(%d + me.parent().par.Peakn * %d)' % (pad, tw - kw))
		lb = box(r, 'clip', RW - pad - led, int(round(12 * S)) + th / 2 - led / 2, led, led, TRACK)
		rgb_expr(lb, 'bgcolor', 'me.parent().par.Clip > 0.5', ERR, TRACK)
		return r
	if t == 'value':
		o = target_op(comp, d['target'])
		if o is None or not d['par']:
			return None
		if o.isCHOP:
			ex = 'me.parent(3).op(%r)[%r].eval()' % (d['target'], d['par'])
			if o.chan(d['par']) is None:
				return None
		else:
			if getattr(o.par, d['par'], None) is None:
				return None
			ex = 'me.parent(3).op(%r).par.%s.eval()' % (d['target'], d['par'])
		h = int(round(40 * S))
		r = G['mkrow'](name, h)
		pg = base_pars(r, t, d)
		p = pg.appendStr('Value')[0]
		setexpr(p, ex)
		p = pg.appendStr('Disp')[0]
		setexpr(p, "me.parent(2).op('util').module.disp(me)")
		text(r, 'label', pad, 0, RW * 0.55 - pad, h, label or d['par'], size=fs)
		text(r, 'value', RW * 0.45, 0, RW * 0.55 - pad, h, expr='me.parent().par.Disp', color=ACC, size=fs,
			 align='right')
		return r
	return None


def rebuild(comp):
	s = state(comp)
	s['pending'] = False
	s['nb'] = comp.seq.Ctl.numBlocks
	load_style(comp)
	ui = comp.op('ui')
	for c in list(ui.children):
		try:
			c.destroy()
		except Exception:
			pass
	S = max(0.5, float(comp.par.Scale.eval()))
	W = int(comp.par.Width.eval())
	cols = max(1, min(4, int(comp.par.Columns.eval())))
	tabs_mode = comp.par.Sections.eval() == 'tabs'
	m = max(0, int(comp.par.Padding.eval()))         # margen alrededor de toda la consola
	gap = max(0, int(comp.par.Spacing.eval()))       # separación entre elementos (también en una misma línea)
	RW = W - 2 * m
	FW = cols * RW + (cols - 1) * m
	pad = int(round(14 * S))
	try:
		sig = max(1, min(8, int(op('/local/time').par.signature1.eval())))
	except Exception:
		sig = 4
	items, chans, used = [], [], set()
	errors = 0

	def mkrow(name, h, bg=None, w=None):
		r = ui.create(containerCOMP, name)
		r.par.w, r.par.h = int(w or G['RW']), int(h)       # G['RW'] = ancho del elemento (Width 1/1…1/4)
		r.par.bgalpha = 1
		rgb(r, 'bgcolor', ROW if bg is None else bg)
		r.nodeX, r.nodeY = (len(items) % 6) * 160, -(len(items) // 6) * 130
		return r

	G = {'S': S, 'RW': RW, 'pad': pad, 'fs': 15 * S, 'fsl': 13 * S, 'mkrow': mkrow, 'sig': sig, 'bpmrows': []}

	def err_row(name, k, msg):
		h = int(round(36 * S))
		r = mkrow(name, h)
		text(r, 'label', pad, 0, G['RW'] - 2 * pad, h, '!  ' + msg, color=ERR, size=13 * S)
		return r

	def item_w(d):
		f = FRAC.get(str(d.get('size') or '1'), 1.0)
		return f, (RW if f >= 1 else max(40, int(round(f * (RW + gap) - gap))))

	title = comp.par.Title.eval().strip()
	if title:
		h = int(round(46 * S))
		r = mkrow('title', h, BG, FW)
		text(r, 'label', pad * 0.4, 6 * S, FW - pad * 0.8, h - 6 * S, title, size=21 * S)
		box(r, 'line', pad * 0.4, 0, FW - pad * 0.8, max(1, round(2 * S)), ACC)
		items.append({'op': r, 'sec': -1, 'full': True})

	sections, sec = [], -1
	n = nctl(comp)
	for k in range(n):
		d = get_ctl(comp, k)
		t = d['type'] or 'control'
		if not d['show']:
			continue
		name = 'r%d' % k
		G['RW'] = RW
		if t == 'section':
			sec += 1
			sections.append(d['label'] or 'Section %d' % (sec + 1))
			if not tabs_mode:
				items.append({'op': build_display(comp, ui, name, t, d, G), 'sec': sec, 'head': True, 'frac': 1.0})
			continue
		frac, G['RW'] = item_w(d)
		if t == 'control':
			if not d['par']:
				continue
			par = resolve(comp, d)
			w = widget(d, par) if par is not None else None
			label = d['label'] or (par.label if par is not None else d['par'])
			if w is None:
				errors += 1
				why = 'not found' if par is None else 'type not supported'
				items.append({'op': err_row(name, k, '%s: %s (%s.%s)' % (label, why, d['target'], d['par'])),
							  'sec': sec, 'frac': frac})
				continue
			r = build_control(comp, ui, name, k, d, par, w, label, G)
			items.append({'op': r, 'sec': sec, 'frac': frac})
			if w == 'color':
				base = chan_name(label, used)
				for ch in 'rgb':
					chans.append((base + '_' + ch, "op('ui/%s').par.Value%s" % (name, ch)))
			elif w not in ('field', 'file'):
				chans.append((chan_name(label, used), "op('ui/%s').par.Out" % name))
			continue
		r = build_display(comp, ui, name, t, d, G)
		if r is None:
			errors += 1
			r = err_row(name, k, '%s: nothing to show at %r %s' % (ADD_LABEL.get(t, t), d['target'], d['par']))
		items.append({'op': r, 'sec': sec, 'frac': frac})
	G['RW'] = RW

	if tabs_mode and sections:
		h = int(round(36 * S))
		r = mkrow('tabs', h, BG, FW)
		pg = r.appendCustomPage('Row')
		p = pg.appendStr('Kind')[0]
		p.val = 'tabs'
		p = pg.appendInt('Count')[0]
		p.val = len(sections)
		sg = max(1, int(round(3 * S)))
		sw = (FW - sg * (len(sections) - 1)) / len(sections)
		for i, lb in enumerate(sections):
			sb =box(r, 'tab%d' % i, i * (sw + sg), 0, sw, h - 4 * S, TRACK)
			rgb_expr(sb, 'bgcolor', 'me.parent(3).par.Tab == %d' % i, ACC, TRACK)
			st = text(sb, 'label', 0, 0, sw, h - 4 * S, lb, size=13 * S, align='center')
			rgb_expr(st, 'fontcolor', 'me.parent(4).par.Tab == %d' % i, INK, TXT)
		items.insert(1 if title else 0, {'op': r, 'sec': -1, 'full': True})

	if not [it for it in items if not it.get('full')]:
		h = int(round(52 * S))
		r = mkrow('empty', h)
		text(r, 'label', pad, 0, RW - 2 * pad, h, 'Empty console: turn Learn on and move a parameter', color=DIM,
			 size=13 * S)
		items.append({'op': r, 'sec': -1})

	for it in items:
		r = it['op']
		for c in r.findChildren(type=COMP, depth=None):
			c.par.clickthrough = c.name != 'edit'        # el campo de texto sí recibe el clic
	ui.par.align = 'none'
	ui.par.pvscrollbar = 'off'                       # el ui mide lo mismo que su contenido (la barra recortaba)
	rgb(ui, 'bgcolor', BG)
	pack_lines(items, gap)
	s['items'] = [{'path': it['op'].path, 'sec': it['sec'], 'full': bool(it.get('full')),
				   'head': bool(it.get('head')), 'h': int(it['op'].par.h.eval()), 'line': it.get('line', -1),
				   'xoff': it.get('xoff', 0)} for it in items]
	s['geom'] = {'m': m, 'gap': gap, 'RW': RW, 'FW': FW, 'cols': cols, 'tabs': tabs_mode and bool(sections),
				 'nsec': len(sections)}
	s['bpmrows'] = G['bpmrows']
	s['sig'] = sig
	s['lastbeat'] = None
	relayout(comp)
	bind_panels(comp, ' '.join('ui/' + it['op'].name for it in items))

	v = comp.op('values')
	v.seq.const.numBlocks = max(1, len(chans))
	if chans:
		for i, (cn, ex) in enumerate(chans):
			getattr(v.par, 'const%dname' % i).val = cn
			setexpr(getattr(v.par, 'const%dvalue' % i), ex)
	else:
		v.par.const0name = 'none'
		v.par.const0value.mode = ParMode.CONSTANT
		v.par.const0value = 0
	comp.par.Count.val = n
	if errors:
		status(comp, '%d item(s) with problems (red rows)' % errors)


def bind_panels(comp, lst):
	"""El Panel Execute se queda enganchado a las filas destruidas si el texto de 'panels' no cambia (mismas filas al
	reconstruir: al abrir el proyecto, al cambiar estilo, anchos…) y la consola deja de responder. Vaciarlo y volver
	a escribirlo un frame después lo re-engancha (medido con clics simulados: sin esto, 0 eventos)."""
	s = state(comp)
	s['ptok'] = s.get('ptok', 0) + 1
	comp.op('panel_exec').par.panels = ''
	run("args[0].op('util').module._bind_panels(args[0], args[1], args[2])", comp, lst, s['ptok'], delayFrames=1)


def _bind_panels(comp, lst, tok):
	if state(comp).get('ptok') == tok:
		comp.op('panel_exec').par.panels = lst
		comp.op('panel_exec').cook(force=True)       # sin cocinar, el primer clic tras reconstruir se pierde


def pack_lines(items, gap):
	"""Elementos seguidos de la misma sección que caben en el ancho (1/2 + 1/2, 1/3 × 3…) van en una línea; los de una
	línea se igualan en alto (el contenido del más bajo se centra). Guarda en cada item 'line' y 'xoff' (px)."""
	line, acc, xoff, prev_sec, lines = -1, 9.0, 0, None, {}
	for it in items:
		if it.get('full'):
			continue
		f = it.get('frac', 1.0)
		if it.get('head') or it['sec'] != prev_sec or acc + f > 1.0 + 1e-6:
			line += 1
			acc, xoff = 0.0, 0
		prev_sec = it['sec']
		it['line'], it['xoff'] = line, xoff
		acc += f
		xoff += int(it['op'].par.w.eval()) + gap
		lines.setdefault(line, []).append(it)
	for grp in lines.values():
		hmax = max(int(it['op'].par.h.eval()) for it in grp)
		for it in grp:
			r = it['op']
			h = int(r.par.h.eval())
			if h >= hmax:
				continue
			dy = (hmax - h) // 2
			r.par.h = hmax
			for c in r.children:
				py = getattr(c.par, 'y', None)
				if py is not None and py.mode == ParMode.CONSTANT:
					c.par.y = c.par.y.eval() + dy
			sp = getattr(r.par, 'Subs', None)          # color: centros de las pistas en fracción del alto
			if sp is not None and sp.eval():
				sp.val = json.dumps([[n_, (v_ * h + dy) / hmax] for n_, v_ in json.loads(sp.eval())])


def plan(s, tab):
	"""Posiciones (x, y desde arriba) de las filas visibles con la pestaña tab; alto total."""
	g = s['geom']
	m, gap, RW, cols = g['m'], g['gap'], g['RW'], g['cols']
	full = [it for it in s['items'] if it['full']]
	body = [it for it in s['items'] if not it['full'] and (not g['tabs'] or it['sec'] < 0 or it['sec'] == tab)]
	pos = {}
	y = m
	for it in full:
		pos[it['path']] = (m, y)
		y += it['h'] + gap
	top = y
	lines = []                                       # elementos de una misma línea (mismo alto)
	for it in body:
		if not lines or lines[-1][0].get('line', -1) != it.get('line', -1) or it.get('line', -1) < 0:
			lines.append([])
		lines[-1].append(it)
	groups = []                                      # una sección con sus líneas no se parte entre columnas
	for ln in lines:
		if not groups or ln[0]['head'] or (g['tabs'] and ln[0]['sec'] >= 0):
			groups.append([])
		groups[-1].append(ln)
	gh = [sum(ln[0]['h'] + gap for ln in grp) for grp in groups]
	target = sum(gh) / cols
	colh, c = [0] * cols, 0
	for grp, hh in zip(groups, gh):
		if c < cols - 1 and colh[c] > 0 and colh[c] + hh / 2 > target:
			c += 1
		x = m + c * (RW + m)
		for ln in grp:
			for it in ln:
				pos[it['path']] = (x + it.get('xoff', 0), top + colh[c])
			colh[c] += ln[0]['h'] + gap
	return pos, top + max(colh) - gap + m


def relayout(comp):
	s = state(comp)
	if 'geom' not in s:
		return
	ui = comp.op('ui')
	g = s['geom']
	tab = max(0, min(g['nsec'] - 1, int(comp.par.Tab.eval()))) if g['tabs'] else 0
	H = 0
	for t in (range(g['nsec']) if g['tabs'] else [0]):
		H = max(H, plan(s, t)[1])                     # el alto mayor de todas las pestañas: la ventana no cambia
	pos, _ = plan(s, tab)
	H = int(max(H, 1))
	for it in s['items']:
		r = op(it['path'])
		if r is None:
			continue
		p = pos.get(it['path'])
		r.par.display = p is not None
		if p is not None:
			r.par.x = int(p[0])
			r.par.y = int(H - p[1] - it['h'])
	ui.par.w = g['FW'] + 2 * g['m']
	ui.par.h = H


def tick(comp):
	"""Frame Start: el beat del reloj común en las filas BPM (escribe solo al cambiar de beat)."""
	s = state(comp)
	rows = s.get('bpmrows')
	if not rows:
		return
	i = int(comp.op('libclock').module.beats()) % max(1, s.get('sig', 4))
	if i != s.get('lastbeat'):
		s['lastbeat'] = i
		for p in rows:
			r = op(p)
			if r is not None:
				r.par.Beat = i


def row_of(o):
	while o is not None and not (o.parent() is not None and o.parent().name == 'ui'
								 and o.parent().parent() is not None and o.parent().parent().op('util') is not None):
		o = o.parent()
	return o


def on_press(comp, o):
	r = row_of(o)
	if r is None or getattr(r.par, 'Kind', None) is None:
		return
	k = r.par.Kind.eval()
	if k == 'tabs':
		n = int(r.par.Count.eval())
		u = r.panel.u.val
		if n:
			comp.par.Tab = max(0, min(n - 1, int(u * n)))
		return
	if k in DISPLAY or k == 'field':
		return
	if k == 'file':
		s = state(comp)
		if s.get('press') == (r.path, absTime.frame):
			return
		s['press'] = (r.path, absTime.frame)
		par = target_of(comp, r)
		if par is None:
			return
		start = str(par.eval()) or None
		if par.style == 'Folder':
			p = ui.chooseFolder(title=par.label, start=start)
		else:
			p = ui.chooseFile(load=par.style != 'FileSave', start=start, title=par.label)
		if p:
			write(par, p)
		return
	_on_press_b1(comp, o)
'''

MARK = '# ==== fase 2 (build2) ===='
util = comp.op('util')
src = util.text
cut = src.find(MARK)
if cut >= 0:
	src = src[:cut]                                  # re-ejecutable: se corta lo de una ejecución anterior
util.text = (src.rstrip() + '\n\n\n' + MARK + '\n_disp_b1 = disp\n_outval_b1 = outval\n_on_press_b1 = on_press\n\n'
			 + UTIL2)

# ---------------------------------------------------------------------------
# 4. Callbacks: list_exec (Add, Tab, Layout, Style) y start (tick por frame)
# ---------------------------------------------------------------------------
LIST_EXEC = '''# list_exec: pars del propio consoleCTRL → rebuild / relayout / Learn / Add / pulsos
REBUILD = ('Title', 'Width', 'Scale', 'Columns', 'Sections', 'Font', 'Padding', 'Spacing')
STYLE = ('Bgcolor', 'Rowcolor', 'Accent', 'Textcolor')

def u():
	return op('util').module

def onValueChange(par, prev):
	comp = me.parent()
	n = par.name
	if n == 'Learn':
		u().set_learn(comp, par.eval())
	elif n == 'Add':
		if par.eval() != 'pick':
			u().add_item(comp, par.eval())
			run("args[0].par.Add = 'pick'", comp, delayFrames=1)
	elif n == 'Tab':
		u().relayout(comp)
	elif n.startswith('Ctl') or n in REBUILD or any(n.startswith(x) for x in STYLE):
		u().schedule(comp)
	return

def onPulse(par):
	comp = me.parent()
	n = par.name
	if n == 'Clearall':
		u().clear_all(comp)
	elif n == 'Openviewer':
		u().open_window(comp)
	elif n == 'Closeviewer':
		u().close_window(comp)
	elif par.sequenceBlock is not None:
		u().on_block_pulse(comp, par)
	return
'''
comp.op('list_exec').text = LIST_EXEC

START = '''# start: reconstruye la interfaz al abrir el proyecto o al soltar el .tox; beat de las filas BPM; red de seguridad
def onStart():
	op('util').module.schedule(me.parent())
	return

def onCreate():
	op('util').module.schedule(me.parent())
	return

def onFrameStart(frame):
	m = op('util').module
	m.tick(me.parent())
	if frame % 15 == 0:
		m.check(me.parent())
	return
'''
comp.op('start').text = START

b = comp.op('build2')
if b is not None:
	b.nodeX, b.nodeY = -900, 150
comp.op('util').module.rebuild(comp)
print('build2: OK, %d filas' % len(comp.op('ui').children))
