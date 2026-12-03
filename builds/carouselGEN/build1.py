# carouselGEN — build1: contenido (logos + textos), maquetación de textos, secuenciador y salida (Cut / Fade)
# Ejecutar DENTRO del COMP (Text DAT build1 → Run Script). Idempotente; conserva los valores del panel.
#
#   Carrusel en bucle de logos y textos sobre fondo transparente (premultiplicado), a beats o segundos.
#
#   Logos: util.reload lista la carpeta (Folder) y carga un archivo por frame:
#     mv_load (Movie File In, premultiplica) → fit_cell (celda cuadrada Logo Resolution, Fit Best, transparente)
#     → tex_logos (Texture 3D, 2D array, una capa por logo; Active off + Replace Single) · tab_logos (nombre,
#     ruta, w, h, proporción, capa)
#   Textos: text1..3 (Text TOP a la resolución del lienzo con Spec DAT spec1..3: una fila por segmento, línea base
#     en px); util.apply_text escribe fuente / tamaño / color y calcula la maqueta (Layout) solo al cambiar un par.
#   Secuenciador (util.tick en onFrameStart, unos µs): estados slot → (blank) → slot; escribe los datos de las
#     capas A (sale) / B (entra) y de la transición en slot_a / slot_b / slot_t solo al cambiar de estado.
#   Relojes: beats (libclock / Manual / Free) y segundos → clock_live → null_clock (Cook Always, lo lee Python)
#     → clock_sw (quieto si no hay transición: el GLSL no se procesa) → null_clock_gl → uniform uClock.
#   Render: glsl_carousel (GLSL Multi: logos[array], text1..3, in) → null_out → out1.
#   Las fases siguientes amplían el shader en las regiones <<trans … trans>> y el util tras su marca.

comp = me.parent()
VERSION = '0.1.2'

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
		for d in list(o.docked):
			d.dock = None
		o.destroy()
		o = None
	if o is None:
		o = comp.create(optype, name)
	o.nodeX, o.nodeY = x, y
	o.viewer = True
	return o

def connect(dst, idx, src):
	ic = dst.inputConnectors[idx]
	if ic.connections and ic.connections[0].owner != src:
		ic.disconnect()
	if not ic.connections:
		ic.connect(src)

# Parámetros: se crean si faltan y se actualizan si existen (sin destruir páginas, #342).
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

def strmenu(pg, name, label, default):
	p, new = _get(name, lambda: pg.appendStrMenu(name, label=label))
	p.label = label
	p.default = default
	if new:
		p.val = default
	return p

def toggle(pg, name, label, default):
	p, new = _get(name, lambda: pg.appendToggle(name, label=label))
	p.label = label
	p.default = default
	if new:
		p.val = default
	return p

def text(pg, name, label, default):
	p, new = _get(name, lambda: pg.appendStr(name, label=label))
	p.label = label
	p.default = default
	if new:
		p.val = default
	return p

def pathpar(pg, kind, name, label):
	p, new = _get(name, lambda: (pg.appendFolder if kind == 'folder' else pg.appendFile)(name, label=label))
	p.label = label
	p.default = ''
	return p

def pulse(pg, name, label):
	p, new = _get(name, lambda: pg.appendPulse(name, label=label))
	p.label = label
	return p

def color(pg, name, label, rgb):
	p0 = getattr(comp.par, name + 'r', None)
	new = p0 is None
	ps = pg.appendRGB(name, label=label) if new else list(p0.tuplet)
	if not new:
		ps[0].label = label
	for p, v in zip(ps, rgb):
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
		sp.normMax = 1920
		sp.clampMin = True
		if new:
			sp.val = v
	return ps[0]

def section(p):
	try:
		p.startSection = True
	except Exception:
		pass

UNITS = (['beats', 'seconds'], ['Beats', 'Seconds'])
LAYOUTS = (['center', 'flagleft', 'flagright', 'corners', 'spread', 'topbottom', 'spreadv', 'staircase'],
		   ['Center (stacked)', 'Flag Left', 'Flag Right', 'Corners', 'Spread (full width)', 'Top / Bottom',
			'Spread Vertical', 'Staircase'])

# ---------------------------------------------------------------------------
# 1. Parámetros
# ---------------------------------------------------------------------------
pg = page('Content')
pathpar(pg, 'folder', 'Folder', 'Logo Folder')
pulse(pg, 'Reload', 'Reload Logos')
num(pg, 'i', 'Maxlogos', 'Max Logos', 32, 1, 64, (True, True))
menu(pg, 'Logores', 'Logo Resolution', ['256', '512', '1024'], ['256', '512', '1024'], '1024')
p = text(pg, 'Status', 'Status', '')
p.readOnly = True
TEXT_DEF = {1: 'PLAYING NOW | DJ NAME', 2: '', 3: ''}
for k in (1, 2, 3):
	p = toggle(pg, 'Text%denable' % k, 'Text %d' % k, True)
	section(p)
	text(pg, 'Text%d' % k, 'Text %d (| = split)' % k, TEXT_DEF[k])
p = menu(pg, 'Mix', 'Mix', ['all', 'alternate', 'logos', 'texts'],
		 ['All (logos, then texts)', 'Alternate (logo, text…)', 'Logos Only', 'Texts Only'], 'all')
section(p)

pg = page('Text')
LAY_DEF = {1: 'spread', 2: 'center', 3: 'corners'}
for k in (1, 2, 3):
	P = 'T%d' % k
	p = strmenu(pg, P + 'font', 'T%d Font' % k, 'Arial')
	section(p)
	strmenu(pg, P + 'typeface', 'T%d Style' % k, 'Bold')
	pathpar(pg, 'file', P + 'fontfile', 'T%d Font File (optional)' % k)
	num(pg, 'f', P + 'size', 'T%d Size (× height)' % k, 0.1, 0.01, 0.5)
	color(pg, P + 'color', 'T%d Color' % k, (1.0, 1.0, 1.0))
	menu(pg, P + 'layout', 'T%d Layout' % k, LAYOUTS[0], LAYOUTS[1], LAY_DEF[k])
	p = menu(pg, P + 'align', 'T%d Align' % k, ['left', 'center', 'right'], ['Left', 'Center', 'Right'], 'center')
	p.enableExpr = "me.par.%slayout in ('spreadv', 'topbottom')" % P
	num(pg, 'f', P + 'linespacing', 'T%d Line Spacing (× size)' % k, 1.2, 0.5, 3.0, (True, False))
	num(pg, 'f', P + 'tracking', 'T%d Tracking' % k, 0.0, -0.2, 1.0, (False, False))
	num(pg, 'f', P + 'margin', 'T%d Margin' % k, 0.06, 0.0, 0.3)
	num(pg, 'f', P + 'posx', 'T%d Position X' % k, 0.0, -0.5, 0.5, (False, False))
	num(pg, 'f', P + 'posy', 'T%d Position Y' % k, 0.0, -0.5, 0.5, (False, False))
try:
	pg.sort(*['T%d%s' % (k, n) for k in (1, 2, 3) for n in ('font', 'typeface', 'fontfile', 'size', 'color', 'layout',
			  'align', 'linespacing', 'tracking', 'margin', 'posx', 'posy')])
except Exception as e:
	print('build1: AVISO, no pude ordenar Text:', e)

pg = page('Time')
menu(pg, 'Sync', 'Tempo Sync', ['timeline', 'manual', 'free'], ['Timeline Tempo', 'Manual BPM', 'Free (1 beat = 1 s)'], 'timeline')
num(pg, 'f', 'Bpm', 'Manual BPM', 120.0, 40.0, 200.0)
comp.par.Bpm.enableExpr = "me.par.Sync == 'manual'"
pulse(pg, 'Resync', 'Resync (Timeline: all modules)')
# Duraciones: Unit + menú de beats (como el resto de módulos) + segundos. Migra las Float de 0.1.0 (Logodur…).
BEATS = (['0.25', '0.5', '1', '2', '4', '8', '16', '32'], ['1/4', '1/2', '1', '2', '4', '8', '16', '32'])
TBEATS = (['0.125', '0.25', '0.5', '1', '2', '4'], ['1/8', '1/4', '1/2', '1', '2', '4'])
DUR = [  # prefijo, etiqueta, menú de beats, beats por defecto, segundos por defecto
	('Logo', 'Logo', BEATS, '4', 2.0), ('Text', 'Text', BEATS, '4', 2.0),
	('Blank', 'Blank', BEATS, '1', 0.5), ('Trans', 'Transition', TBEATS, '0.5', 0.25)]
MIG = {}
for pre, lab, bm, bd, sd in DUR:
	old = getattr(comp.par, pre + 'dur', None)
	if old is not None:
		u = getattr(comp.par, pre + 'unit', None)
		MIG[pre] = (float(old.eval()), str(u.eval()) if u is not None else 'beats')
		old.destroy()

def durpars(pg, pre, lab, bm, bd, sd, first=False):
	p = menu(pg, pre + 'unit', lab + ' Unit', UNITS[0], UNITS[1], 'beats')
	if first:
		section(p)
	b = menu(pg, pre + 'beats', lab + ' Duration (beats)', bm[0], bm[1], bd)
	s = num(pg, 'f', pre + 'secs', lab + ' Duration (s)', sd, 0.05, 30.0, (True, False))
	b.enableExpr = "me.par.%sunit == 'beats'" % pre
	s.enableExpr = "me.par.%sunit == 'seconds'" % pre
	if pre in MIG:                              # valor de la versión anterior
		v, u = MIG[pre]
		if u == 'seconds':
			s.val = v
		else:
			b.val = min(bm[0], key=lambda n: abs(float(n) - v))
	return p

durpars(pg, *DUR[0], first=True)
durpars(pg, *DUR[1])
p = toggle(pg, 'Blank', 'Blank Between Slots', False)
section(p)
durpars(pg, *DUR[2])
for n in ('Blankunit', 'Blankbeats', 'Blanksecs'):
	comp.par[n].enableExpr = 'me.par.Blank'
comp.par.Blankbeats.enableExpr = "me.par.Blank and me.par.Blankunit == 'beats'"
comp.par.Blanksecs.enableExpr = "me.par.Blank and me.par.Blankunit == 'seconds'"
p = menu(pg, 'Order', 'Order', ['sequential', 'pingpong', 'random', 'shuffle'],
		 ['Sequential', 'Ping-Pong', 'Random', 'Shuffle (no repeat)'], 'sequential')
section(p)
toggle(pg, 'Quantize', 'Quantize to Beat', True)
toggle(pg, 'Snap', 'Snap to Grid (beats)', False)
p = menu(pg, 'Trans', 'Transition', ['cut', 'fade', 'slide', 'zoom', 'wipe', 'dissolve'],
		 ['Cut', 'Fade', 'Slide', 'Zoom', 'Wipe', 'Dissolve'], 'fade')
section(p)
durpars(pg, *DUR[3])
comp.par.Transunit.enableExpr = "me.par.Trans != 'cut'"
comp.par.Transbeats.enableExpr = "me.par.Trans != 'cut' and me.par.Transunit == 'beats'"
comp.par.Transsecs.enableExpr = "me.par.Trans != 'cut' and me.par.Transunit == 'seconds'"
p = pulse(pg, 'Next', 'Next')
section(p)
pulse(pg, 'Prev', 'Prev')
toggle(pg, 'Hold', 'Hold', False)
pulse(pg, 'Restart', 'Restart')
TIME_ORDER = ['Sync', 'Bpm', 'Resync', 'Logounit', 'Logobeats', 'Logosecs', 'Textunit', 'Textbeats', 'Textsecs',
			  'Blank', 'Blankunit', 'Blankbeats', 'Blanksecs', 'Order', 'Quantize', 'Snap', 'Trans', 'Transunit',
			  'Transbeats', 'Transsecs', 'Next', 'Prev', 'Hold', 'Restart']
try:
	pg.sort(*TIME_ORDER)
except Exception as e:
	print('build1: AVISO, no pude ordenar Time:', e)

# Logos: tamaño y posición (en 0.1.0 estaban en Animation: se mueven conservando el valor)
pg = page('Logos')
for n in ('Logosize', 'Logox', 'Logoy'):
	p = getattr(comp.par, n, None)
	if p is not None and p.page.name != 'Logos':
		MIG[n] = p.eval()
		p.destroy()
num(pg, 'f', 'Logosize', 'Logo Size (× canvas)', 0.6, 0.05, 1.0, (True, False))
num(pg, 'f', 'Logox', 'Logo Position X', 0.0, -0.5, 0.5, (False, False))
num(pg, 'f', 'Logoy', 'Logo Position Y', 0.0, -0.5, 0.5, (False, False))
for n in ('Logosize', 'Logox', 'Logoy'):
	if n in MIG:
		comp.par[n].val = MIG[n]
p = toggle(pg, 'Trim', 'Trim Transparent Margins', True)
section(p)
menu(pg, 'Normalize', 'Normalize', ['fit', 'area', 'ink'],
	 ['Fit (box)', 'Area (same surface)', 'Ink (same surface and fill)'], 'area')
num(pg, 'f', 'Maxw', 'Max Width (× canvas)', 0.9, 0.1, 1.0, (True, False))
num(pg, 'f', 'Maxh', 'Max Height (× canvas)', 0.6, 0.1, 1.0, (True, False))
p = text(pg, 'Scaletip', 'Per Logo', 'name@120.png = 120 %')
p.readOnly = False
p.val = 'name@120.png = 120 %'
p.readOnly = True
try:
	pg.sort('Logosize', 'Logox', 'Logoy', 'Trim', 'Normalize', 'Maxw', 'Maxh', 'Scaletip')
except Exception as e:
	print('build1: AVISO, no pude ordenar Logos:', e)

pg = page('Output')
menu(pg, 'Outres', 'Output Resolution', ['project', 'custom'], ['Project', 'Custom'], 'project')
p = size2(pg, 'Outsize', 'Custom Size', (1280, 720))
for sub in p.tuplet:
	sub.enableExpr = "me.par.Outres == 'custom'"

pg = page('About')
for name, label, val in (('Version', 'Version', VERSION), ('Module', 'Module', 'carouselGEN · Módulo 47 · GEN'),
						 ('Docs', 'Docs', 'docs/modulos/carouselGEN_documentacion.md')):
	p = text(pg, name, label, val)
	p.readOnly = False
	p.val = val
	p.readOnly = True
ORDER = ['Content', 'Logos', 'Text', 'Time', 'Animation', 'Color', 'Input', 'Output', 'About']
for x in list(comp.customPages):            # páginas vacías (Animation hasta la fase 2)
	if not x.pars:
		x.destroy()
try:
	comp.sortCustomPages(*[n for n in ORDER if n in [x.name for x in comp.customPages]])
except Exception as e:
	print('build1: AVISO, no pude ordenar páginas:', e)
print('build1: parámetros OK')

# ---------------------------------------------------------------------------
# 2. util: contenido, maquetación y secuenciador
# ---------------------------------------------------------------------------
UTIL = '''# util de carouselGEN: contenido (logos, textos), maquetación de textos y secuenciador.
# El estado del secuenciador vive en comp.storage['cg_seq'] (los uniforms leen slot_a / slot_b / slot_t).
import math
import os
import random

import numpy as np

LOGO_COLS = ['name', 'path', 'w', 'h', 'aspect', 'layer', 'ink', 'scale']
EXTS = ('.png', '.jpg', '.jpeg', '.tif', '.tiff', '.tga', '.bmp', '.exr', '.webp')
NONE, LOGO, TEXT, IN = 0, 1, 2, 3
TRANS = ['cut', 'fade', 'slide', 'zoom', 'wipe', 'dissolve']   # el shader de build1 hace Fade con todos
ROWS = {}                     # filas maquetadas por (comp, campo): (tamaño, [(x, y, texto, nº de segmento)])
CAP = {}                      # altura de mayúsculas / tamaño, por (fuente, estilo, archivo)


def pv(comp, name, default):
	p = getattr(comp.par, name, None)
	return p.eval() if p is not None else default


def set_ro(comp, name, val):
	p = getattr(comp.par, name, None)
	if p is None or p.eval() == val:
		return
	p.readOnly = False
	p.val = val
	p.readOnly = True


def canvas(comp):
	if pv(comp, 'Outres', 'project') == 'custom':
		return max(16, int(comp.par.Outsize1.eval())), max(16, int(comp.par.Outsize2.eval()))
	win = op('/perform')
	c = win.par.winop.eval() if win is not None else None
	if c is not None and hasattr(c.par, 'w'):
		return max(16, int(c.par.w.eval())), max(16, int(c.par.h.eval()))
	return 1280, 720


def rate(comp):
	"""Beats por segundo del reloj propio (Manual / Free; Timeline usa libclock)."""
	mode = pv(comp, 'Sync', 'timeline')
	if mode == 'manual':
		return max(float(pv(comp, 'Bpm', 120.0)), 1.0) / 60.0
	if mode == 'free':
		return 1.0
	t = op('/local/time')
	try:
		return float(t.par.tempo.eval()) / 60.0
	except Exception:
		return 2.0


# ---- contenido: logos ----
def nlogos(comp):
	return max(0, comp.op('tab_logos').numRows - 1)


def logo_row(comp, i):
	t = comp.op('tab_logos')
	r = i + 1
	return t[r, 'name'].val, float(t[r, 'aspect'].val), int(t[r, 'layer'].val)


def reload(comp):
	"""Lista la carpeta y carga un logo por frame (cada PNG se decodifica en el hilo principal)."""
	tok = int(comp.fetch('cg_tok', 0, search=False)) + 1
	comp.store('cg_tok', tok)
	folder = str(pv(comp, 'Folder', '')).strip()
	files = []
	if folder and os.path.isdir(folder):
		files = sorted([f for f in os.listdir(folder) if f.lower().endswith(EXTS)], key=str.lower)
	files = files[:max(1, int(pv(comp, 'Maxlogos', 32)))]
	comp.store('cg_files', [folder.rstrip('/') + '/' + f for f in files])
	tab = comp.op('tab_logos')
	tab.clear()
	tab.appendRow(LOGO_COLS)
	tex = comp.op('tex_logos')
	tex.par.cachesize = max(1, len(files))
	tex.par.resetpulse.pulse()
	invalidate(comp)
	if not folder:
		status(comp, None)
	elif not os.path.isdir(folder):
		status(comp, 'Folder not found')
	elif not files:
		status(comp, 'No images in folder')
	else:
		status(comp, 'Loading 0/%d' % len(files))
		run("args[0].op('util').module.load_step(args[0], 0, args[1])", comp, tok, delayFrames=3)


def load_step(comp, i, tok):
	if int(comp.fetch('cg_tok', 0, search=False)) != tok:
		return
	files = comp.fetch('cg_files', [], search=False)
	if i >= len(files):
		status(comp, None)
		refresh_layers(comp)
		return
	mv, crop, fit, tex = comp.op('mv_load'), comp.op('crop_trim'), comp.op('fit_cell'), comp.op('tex_logos')
	tex.par.replaceindex = i
	mv.par.file = files[i]
	mv.cook(force=True)
	w, h = mv.width, mv.height
	if w > 1 and h > 1 and not mv.errors():
		x0, y0, x1, y1, ink = measure(mv, w, h, bool(pv(comp, 'Trim', True)))
		crop.par.cropleft, crop.par.cropright = x0 / float(w), x1 / float(w)
		crop.par.cropbottom, crop.par.croptop = y0 / float(h), y1 / float(h)
		crop.cook(force=True)
		fit.cook(force=True)
		tex.cook(force=True)
		name = files[i].split('/')[-1]
		tw, th = x1 - x0, y1 - y0
		comp.op('tab_logos').appendRow([name, files[i], tw, th, round(tw / float(th), 5), i, round(ink, 4),
										name_scale(name)])
	else:
		print('carouselGEN: no se pudo cargar', files[i])
	status(comp, 'Loading %d/%d' % (i + 1, len(files)))
	run("args[0].op('util').module.load_step(args[0], args[1], args[2])", comp, i + 1, tok, delayFrames=1)


def measure(mv, w, h, trim):
	"""Caja de la tinta (alfa > 2 %, px desde abajo-izquierda) y relleno medio dentro de ella. Solo al cargar."""
	x0, y0, x1, y1, ink = 0, 0, w, h, 1.0
	try:
		a = mv.numpyArray(delayed=False)[..., 3]
		on = a > 0.02
		rows = np.nonzero(on.any(axis=1))[0]
		cols = np.nonzero(on.any(axis=0))[0]
		if len(rows) and len(cols):
			if trim:
				x0, x1, y0, y1 = int(cols[0]), int(cols[-1]) + 1, int(rows[0]), int(rows[-1]) + 1
			ink = float(a[y0:y1, x0:x1].mean())
	except Exception as e:
		print('carouselGEN: medida del logo', e)
	return x0, y0, x1, y1, max(ink, 0.01)


def name_scale(name):
	"""Escala por logo en el nombre: sponsor@120.png = 120 %."""
	base = name.rsplit('.', 1)[0]
	if '@' not in base:
		return 1.0
	try:
		return max(0.05, min(10.0, float(base.rsplit('@', 1)[1].strip()) / 100.0))
	except ValueError:
		return 1.0


def ink_ref(comp):
	t = comp.op('tab_logos')
	v = sorted(float(t[r, 'ink'].val) for r in range(1, t.numRows))
	return v[len(v) // 2] if v else 0.5


def status(comp, msg):
	if msg is None:
		nl = nlogos(comp)
		nt = len([k for k in (1, 2, 3) if text_on(comp, k)])
		msg = '%d logo%s · %d text%s' % (nl, '' if nl == 1 else 's', nt, '' if nt == 1 else 's')
	set_ro(comp, 'Status', msg)


# ---- contenido: textos ----
def segs(comp, k):
	raw = str(pv(comp, 'Text%d' % k, ''))
	return [s.strip() for s in raw.split('|') if s.strip()]


def text_on(comp, k):
	return bool(pv(comp, 'Text%denable' % k, True)) and len(segs(comp, k)) > 0


def _font_to(t, comp, P):
	ff = str(pv(comp, P + 'fontfile', '')).strip()
	if t.par.fontfile.eval() != ff:
		t.par.fontfile = ff
	font = str(pv(comp, P + 'font', 'Arial')).strip() or 'Arial'
	if t.par.font.eval() != font:
		t.par.font = font
	tf = str(pv(comp, P + 'typeface', 'Regular'))
	names = list(t.par.typeface.menuNames)
	if names and tf not in names:
		tf = 'Regular' if 'Regular' in names else names[0]
	if t.par.typeface.eval() != tf:
		t.par.typeface = tf


def cap_ratio(comp, k):
	"""Altura de las mayúsculas / tamaño de la fuente, medida con una H (una vez por fuente)."""
	t = comp.op('text%d' % k)
	key = (t.par.font.eval(), t.par.typeface.eval(), t.par.fontfile.eval())
	if key in CAP:
		return CAP[key]
	m = comp.op('text_measure')
	m.par.fontfile = key[2]
	m.par.font = key[0]
	if key[1] in list(m.par.typeface.menuNames):
		m.par.typeface = key[1]
	r = 0.72
	try:
		m.cook(force=True)
		a = m.numpyArray(delayed=False)[..., 3]
		rows = np.nonzero((a > 0.5).any(axis=1))[0]
		if len(rows):
			r = (rows.max() - 40 + 1) / 160.0
	except Exception as e:
		print('carouselGEN: medida de fuente', e)
	r = r if 0.3 < r < 1.2 else 0.72
	CAP[key] = r
	return r


def apply_text(comp, k):
	"""Fuente, tamaño y color del Text TOP k + maqueta de sus segmentos en spec k."""
	t, sp = comp.op('text%d' % k), comp.op('spec%d' % k)
	P = 'T%d' % k
	W, H = canvas(comp)
	_font_to(t, comp, P)
	t.par.fontsizex = max(4.0, float(pv(comp, P + 'size', 0.1)) * H)
	t.par.trackingx = float(pv(comp, P + 'tracking', 0.0))
	t.par.fontcolorr = pv(comp, P + 'colorr', 1.0)
	t.par.fontcolorg = pv(comp, P + 'colorg', 1.0)
	t.par.fontcolorb = pv(comp, P + 'colorb', 1.0)
	rows = layout(comp, k, W, H) if pv(comp, 'Text%denable' % k, True) else []
	ROWS[(comp.path, k)] = (float(t.par.fontsizex.eval()), rows)
	new = [['x', 'y', 'text']] + [['%.1f' % r[0], '%.1f' % r[1], r[2]] for r in rows]
	old = [[c.val for c in sp.row(r)] for r in range(sp.numRows)]
	if new != old:
		sp.clear()
		for r in new:
			sp.appendRow(r)
	if t.errors():
		print('carouselGEN: text%d' % k, t.errors())


def apply_texts(comp):
	for k in (1, 2, 3):
		apply_text(comp, k)
	comp.store('cg_canvas', canvas(comp))


def layout(comp, k, W, H):
	"""Segmentos → filas (x, línea base y, texto) en px, origen abajo-izquierda."""
	t = comp.op('text%d' % k)
	P = 'T%d' % k
	sg = segs(comp, k)
	if not sg:
		return []
	size = float(t.par.fontsizex.eval())
	cap = cap_ratio(comp, k) * size
	pitch = size * float(pv(comp, P + 'linespacing', 1.2))
	m = float(pv(comp, P + 'margin', 0.06)) * min(W, H)
	ox = float(pv(comp, P + 'posx', 0.0)) * W
	oy = float(pv(comp, P + 'posy', 0.0)) * H
	ws = [float(t.evalTextSize(s)[0]) for s in sg]
	n = len(sg)
	cx, cy = W / 2.0, H / 2.0
	top, bot = H - m - cap / 2.0, m + cap / 2.0      # centros de línea pegados a los márgenes
	mode = pv(comp, P + 'layout', 'center')
	rows = []

	def put(x, yc, i):                              # yc = centro visual de la línea (mayúsculas)
		rows.append((x + ox, yc - cap / 2.0 + oy, sg[i], i))

	def stacked(i):
		return cy + ((n - 1) / 2.0 - i) * pitch

	al = pv(comp, P + 'align', 'center')

	def ax(i):                                      # x según Align (Spread Vertical, Top / Bottom)
		if al == 'left':
			return m
		if al == 'right':
			return W - m - ws[i]
		return cx - ws[i] / 2.0

	if mode == 'flagleft':
		for i in range(n):
			put(m, stacked(i), i)
	elif mode == 'flagright':
		for i in range(n):
			put(W - m - ws[i], stacked(i), i)
	elif mode == 'corners':
		for c in range(4):
			g = [i for i in range(n) if i % 4 == c]
			for r, i in enumerate(g):
				x = m if c in (0, 2) else W - m - ws[i]
				yc = top - r * pitch if c < 2 else bot + (len(g) - 1 - r) * pitch
				put(x, yc, i)
	elif mode == 'spread':
		if n == 1:
			put(cx - ws[0] / 2.0, cy, 0)
		else:
			gap = (W - 2.0 * m - sum(ws)) / (n - 1)
			x = m
			for i in range(n):
				put(x, cy, i)
				x += ws[i] + gap
	elif mode == 'topbottom':
		put(ax(0), top, 0)
		rest = list(range(1, n))
		for r, i in enumerate(rest):
			put(ax(i), bot + (len(rest) - 1 - r) * pitch, i)
	elif mode == 'spreadv':
		for i in range(n):
			yc = cy if n == 1 else top + (bot - top) * i / (n - 1.0)
			put(ax(i), yc, i)
	elif mode == 'staircase':
		for i in range(n):
			f = 0.5 if n == 1 else i / (n - 1.0)
			put(m + f * (W - 2.0 * m - ws[i]), stacked(i), i)
	else:                                           # center
		for i in range(n):
			put(cx - ws[i] / 2.0, stacked(i), i)
	return rows


# ---- secuenciador ----
def seq(comp):
	s = comp.fetch('cg_seq', None, search=False)
	if not isinstance(s, dict):
		s = {}
		comp.store('cg_seq', s)
	return s


def now(comp, unit):
	c = comp.op('null_clock')
	return float(c['beats'][0] if unit == 'beats' else c['seconds'][0])


def bps(comp):
	return rate(comp)


def convert(v, a, b, comp):
	if a == b:
		return v
	r = max(bps(comp), 1e-3)
	return v / r if a == 'beats' else v * r


def groups(comp):
	L = [(LOGO, i) for i in range(nlogos(comp))]
	T = [(TEXT, k) for k in (1, 2, 3) if text_on(comp, k)]
	mix = pv(comp, 'Mix', 'all')
	if mix == 'logos':
		T = []
	elif mix == 'texts':
		L = []
	return mix, L, T


def pick(s, key, n, order):
	g = s.setdefault('pk', {}).setdefault(key, {'last': -1, 'dir': 1, 'bag': []})
	last = g['last'] if g['last'] < n else -1
	if n <= 1:
		i = 0
	elif order == 'random':
		if last < 0:
			i = random.randrange(n)
		else:
			i = random.randrange(n - 1)
			i = i + 1 if i >= last else i
	elif order == 'shuffle':
		bag = [b for b in g['bag'] if b < n]
		if not bag:
			bag = list(range(n))
			random.shuffle(bag)
			if bag[0] == last:                      # sin repetir en la unión entre vueltas
				bag.append(bag.pop(0))
		i = bag.pop(0)
		g['bag'] = bag
	elif order == 'pingpong':
		d = g['dir']
		i = last + d
		if i >= n or i < 0:
			d = -d
			i = last + d
		i = max(0, min(n - 1, i))
		g['dir'] = d
	else:
		i = (last + 1) % n
	g['last'] = i
	return i


def draw_item(comp, s):
	"""Sortea el siguiente item según Mix y Order (cambia el estado de los sorteos)."""
	mix, L, T = groups(comp)
	order = pv(comp, 'Order', 'sequential')
	if mix == 'alternate' and L and T:
		kind = 'T' if s.get('alt') == 'L' else 'L'
		s['alt'] = kind
		grp = L if kind == 'L' else T
		return list(grp[pick(s, kind, len(grp), order)])
	allx = L + T
	if not allx:
		return [NONE, 0]
	return list(allx[pick(s, 'all', len(allx), order)])


def valid(comp, item):
	if item is None:
		return False
	t, i = item
	if t == LOGO:
		return i < nlogos(comp)
	if t == TEXT:
		return text_on(comp, i)
	if t == NONE:
		mix, L, T = groups(comp)
		return not (L or T)
	return True


def peek_next(comp, s):
	if not valid(comp, s.get('next')):
		s['next'] = draw_item(comp, s)
	return s['next']


def invalidate(comp):
	s = seq(comp)
	s['next'] = None
	s['pk'] = {}


def layer_of(comp, item):
	"""Datos de una capa para el shader: tipo, índice (capa del array / campo), proporción, escala."""
	if item is None:
		return [NONE, 0, 1.0, 1.0]
	t, i = item
	if t == LOGO and i < nlogos(comp):
		tab = comp.op('tab_logos')
		r = i + 1
		mult = float(tab[r, 'scale'].val)
		if pv(comp, 'Normalize', 'area') == 'ink':  # relleno: menos tinta → algo más grande (respecto a la mediana)
			mult *= min(1.4, max(0.7, math.sqrt(ink_ref(comp) / max(float(tab[r, 'ink'].val), 0.01))))
		return [LOGO, int(tab[r, 'layer'].val), float(tab[r, 'aspect'].val), round(mult, 4)]
	if t == TEXT:
		return [TEXT, i, 1.0, 1.0]
	return [NONE, 0, 1.0, 1.0]


def refresh_layers(comp):
	"""Reescribe A / B con los datos actuales (al cambiar Normalize o al terminar una recarga)."""
	s = seq(comp)
	if 'cur' not in s:
		return
	A, B = layer_of(comp, s.get('prev_item')), layer_of(comp, s.get('vis_item'))
	s['vis'] = B
	t = comp.op('slot_t')
	vals = [t.par['const%dvalue' % j].eval() for j in range(5)]
	if not vals[4]:
		A = B
	write(comp, A, B, vals[0], vals[1], 'beats' if vals[2] < 0.5 else 'seconds', int(vals[3]), int(vals[4]))


def dur_of(comp, pre, beats, secs):
	"""Duración de un prefijo (Logo, Text, Blank, Trans): menú de beats o segundos según su Unit."""
	u = pv(comp, pre + 'unit', 'beats')
	if u == 'seconds':
		return max(0.01, float(pv(comp, pre + 'secs', secs))), u
	return max(0.01, float(pv(comp, pre + 'beats', beats))), u


def item_dur(comp, kind, item):
	if kind == 'blank':
		return dur_of(comp, 'Blank', '1', 0.5)
	if item is not None and item[0] == TEXT:
		return dur_of(comp, 'Text', '4', 2.0)
	return dur_of(comp, 'Logo', '4', 2.0)


def write(comp, A, B, t0, td, tu, mode, moving):
	for name, v in (('slot_a', A), ('slot_b', B)):
		c = comp.op(name)
		c.par.const0value, c.par.const1value, c.par.const2value = v[0], v[1], v[2]
		c.par.const3value = v[3] if len(v) > 3 else 1.0
	t = comp.op('slot_t')
	t.par.const0value, t.par.const1value = t0, td
	t.par.const2value = 0 if tu == 'beats' else 1
	t.par.const3value, t.par.const4value = mode, moving


def show(comp, s, item, state_len, state_unit):
	"""Capa nueva: transición desde la visible (A) a la nueva (B)."""
	vis = layer_of(comp, item)
	prev = s.get('vis') or [NONE, 0, 1.0, 1.0]
	s['prev_item'] = s.get('vis_item')
	s['vis_item'] = item
	s['vis'] = vis
	mode = pv(comp, 'Trans', 'fade')
	mi = TRANS.index(mode) if mode in TRANS else 0
	td, tu = dur_of(comp, 'Trans', '0.5', 0.25)
	td = min(td, convert(state_len, state_unit, tu, comp))
	if mode == 'cut' or td <= 0 or prev == vis:
		write(comp, vis, vis, 0.0, 0.0, 'beats', mi, 0)
		s['tend'] = None
		return
	t0 = now(comp, tu)
	write(comp, prev, vis, t0, td, tu, mi, 1)
	s['tend'] = [tu, t0 + td]


def begin(comp, s, kind, item, t0=None):
	dval, unit = item_dur(comp, kind, item)
	if t0 is None:
		t0 = now(comp, unit)
		if unit == 'beats' and pv(comp, 'Quantize', True):
			t0 = math.floor(t0 + 1e-6)
	end = t0 + dval
	if unit == 'beats' and pv(comp, 'Snap', False):
		end = math.floor(t0 / dval + 1e-6) * dval + dval
		if end - t0 < 0.5 * dval:
			end += dval
	s['cur'] = {'kind': kind, 'item': item, 'unit': unit, 't0': t0, 'end': end}
	if kind == 'slot':
		h = s.setdefault('hist', [])
		h.append(item)
		del h[:-32]
	show(comp, s, item if kind == 'slot' else None, end - t0, unit)


def advance(comp, s, skip_blank=False):
	cur = s['cur']
	if cur['kind'] == 'slot' and pv(comp, 'Blank', False) and not skip_blank:
		kind, item = 'blank', None
	else:
		kind, item = 'slot', peek_next(comp, s)
	dval, unit = item_dur(comp, kind, item)
	if (pv(comp, 'Quantize', True) and unit == 'beats' and cur['unit'] == 'seconds'
			and not cur.get('waited') and not skip_blank):
		cur['unit'] = 'beats'                       # segundos → beats: espera al siguiente beat entero
		cur['end'] = math.ceil(now(comp, 'beats') - 1e-6)
		cur['waited'] = True
		return
	t0 = None
	if unit == cur['unit'] and not skip_blank:
		late = now(comp, unit) - cur['end']
		if late < min(0.25 * dval, 0.5):            # encadenado exacto: sin deriva
			t0 = cur['end']
	begin(comp, s, kind, item, t0)
	if kind == 'slot':
		s['next'] = draw_item(comp, s)


def restart(comp):
	s = seq(comp)
	s.clear()
	item = draw_item(comp, s)
	begin(comp, s, 'slot', item)
	s['next'] = draw_item(comp, s)
	comp.store('cg_seq', s)


def next_now(comp):
	s = seq(comp)
	if 'cur' not in s:
		restart(comp)
		return
	advance(comp, s, skip_blank=True)


def prev_now(comp):
	s = seq(comp)
	h = s.get('hist', [])
	if len(h) < 2:
		return
	h.pop()
	item = h.pop()
	if not valid(comp, item):
		return
	begin(comp, s, 'slot', item)
	seat(comp, s, item)


def seat(comp, s, item):
	"""Tras Prev, Sequential / Ping-Pong siguen desde el item al que se ha vuelto."""
	s['next'] = None
	if pv(comp, 'Order', 'sequential') not in ('sequential', 'pingpong'):
		return
	mix, L, T = groups(comp)
	if mix == 'alternate' and L and T:
		key, grp = ('L', L) if item[0] == LOGO else ('T', T)
		s['alt'] = key
	else:
		key, grp = 'all', L + T
	grp = [tuple(x) for x in grp]
	if tuple(item) in grp:
		g = s.setdefault('pk', {}).setdefault(key, {'last': -1, 'dir': 1, 'bag': []})
		g['last'] = grp.index(tuple(item))


def tick(comp):
	s = seq(comp)
	if 'cur' not in s:
		restart(comp)
		return
	if absTime.frame % 30 == 0 and comp.fetch('cg_canvas', None, search=False) != canvas(comp):
		apply_texts(comp)
	te = s.get('tend')
	if te and now(comp, te[0]) >= te[1]:            # fin de la transición: solo B, reloj del shader quieto
		vis = s.get('vis') or [NONE, 0, 1.0, 1.0]
		write(comp, vis, vis, 0.0, 0.0, 'beats', int(comp.op('slot_t').par.const3value.eval()), 0)
		s['tend'] = None
	cur = s['cur']
	if cur['kind'] == 'slot' and not valid(comp, cur['item']):
		advance(comp, s, skip_blank=True)           # el item ha desaparecido (recarga, texto vacío)
		return
	if s.get('vis', [NONE])[0] == NONE and cur['kind'] == 'slot' and cur['item'][0] == NONE:
		mix, L, T = groups(comp)
		if L or T:                                  # llegó contenido: empezar
			restart(comp)
			return
	if pv(comp, 'Hold', False):
		return
	if now(comp, cur['unit']) >= cur['end']:
		advance(comp, s)


def init(comp):
	apply_texts(comp)
	reload(comp)
	restart(comp)
'''
ut = make(textDAT, 'util', 0, 500)
ut.par.language = 'python'
ut.text = UTIL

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
lcd = make(textDAT, 'libclock', 175, 500)
lcd.par.language = 'python'
lcd.text = LIBCLOCK

# ---------------------------------------------------------------------------
# 3. Logos: carga → celda → array
# ---------------------------------------------------------------------------
tab = make(tableDAT, 'tab_logos', 700, 500)
if [c.val for c in tab.row(0)] != ['name', 'path', 'w', 'h', 'aspect', 'layer', 'ink', 'scale'] if tab.numRows else True:
	tab.clear()
	tab.appendRow(['name', 'path', 'w', 'h', 'aspect', 'layer', 'ink', 'scale'])
mv = make(moviefileinTOP, 'mv_load', 0, 250)
setpar(mv, 'premultrgbbyalpha', 'on')
setpar(mv, 'loadingerrorimage', 'zero')
cr = make(cropTOP, 'crop_trim', 350, 250)
connect(cr, 0, mv)
for n in ('cropleftunit', 'croprightunit', 'cropbottomunit', 'croptopunit'):
	setpar(cr, n, 'fraction')
fit = make(fitTOP, 'fit_cell', 525, 250)
connect(fit, 0, cr)
setpar(fit, 'fit', 'fitbest')
setpar(fit, 'outputresolution', 'custom')
setexpr(fit, 'resolutionw', 'int(parent().par.Logores.eval())')
setexpr(fit, 'resolutionh', 'int(parent().par.Logores.eval())')
setpar(fit, 'inputfiltertype', 'mipmap')
setpar(fit, 'format', 'rgba8fixed')
tex = make(texture3dTOP, 'tex_logos', 700, 250)
connect(tex, 0, fit)
setpar(tex, 'type', 'texture2darray')
setpar(tex, 'active', False)
setpar(tex, 'replacesingle', True)
if tex.par.cachesize.eval() < 1:
	tex.par.cachesize = 1

# ---------------------------------------------------------------------------
# 4. Textos: Text TOP + Spec DAT por campo (y uno para medir la altura de las mayúsculas)
# ---------------------------------------------------------------------------
U = "op('util').module."
for k in (1, 2, 3):
	sp = make(tableDAT, 'spec%d' % k, 0, 100 - 125 * k)
	if sp.numRows == 0:
		sp.appendRow(['x', 'y', 'text'])
	t = make(textTOP, 'text%d' % k, 175, 100 - 125 * k)
	setpar(t, 'text', '')
	setpar(t, 'specdat', sp.name)
	setpar(t, 'outputresolution', 'custom')
	setexpr(t, 'resolutionw', U + 'canvas(parent())[0]')
	setexpr(t, 'resolutionh', U + 'canvas(parent())[1]')
	setpar(t, 'fontsizexunit', 'pixels')
	setpar(t, 'keepfontratio', True)
	setpar(t, 'fontautosize', 'nofit')
	setpar(t, 'bgalpha', 0)
	setpar(t, 'fontalpha', 1)
	setpar(t, 'wordwrap', False)
	setpar(t, 'format', 'rgba8fixed')
spm = make(tableDAT, 'spec_measure', 0, -400)
spm.clear()
spm.appendRow(['x', 'y', 'text'])
spm.appendRow([20, 40, 'H'])
tm = make(textTOP, 'text_measure', 175, -400)
setpar(tm, 'text', '')
setpar(tm, 'specdat', spm.name)
setpar(tm, 'outputresolution', 'custom')
setpar(tm, 'resolutionw', 256)
setpar(tm, 'resolutionh', 256)
setpar(tm, 'fontsizexunit', 'pixels')
setpar(tm, 'fontsizex', 160)
setpar(tm, 'keepfontratio', True)
setpar(tm, 'bgalpha', 0)

ine = make(constantTOP, 'in_empty', 175, -525)
setpar(ine, 'outputresolution', 'custom')
setpar(ine, 'resolutionw', 16)
setpar(ine, 'resolutionh', 16)
for n in ('colorr', 'colorg', 'colorb', 'alpha'):
	setpar(ine, n, 0)
# Sin archivo, el Movie File In no lo pide nadie (si no, avisa "File not found", #176)
swl = make(switchTOP, 'sw_load', 175, 250)
connect(swl, 0, ine)
connect(swl, 1, mv)
setexpr(swl, 'index', "1 if op('mv_load').par.file.eval() else 0")
connect(cr, 0, swl)

# ---------------------------------------------------------------------------
# 5. Relojes y datos de las capas
# ---------------------------------------------------------------------------
br = make(constantCHOP, 'beat_rate', 0, -750)
setpar(br, 'const0name', 'rate')
setexpr(br, 'const0value', U + 'rate(parent())')
bs = make(speedCHOP, 'beat_speed', 175, -750)
connect(bs, 0, br)
bl = make(constantCHOP, 'beat_lib', 175, -875)
setpar(bl, 'const0name', 'rate')
setexpr(bl, 'const0value', "op('libclock').module.held(parent(), True)")
bw = make(switchCHOP, 'beat_src', 350, -750)
connect(bw, 0, bs)
connect(bw, 1, bl)
setexpr(bw, 'index', "1 if parent().par.Sync.eval() == 'timeline' else 0")
nb = make(nullCHOP, 'null_beats', 525, -750)
connect(nb, 0, bw)
sr = make(constantCHOP, 'sec_rate', 0, -1000)
setpar(sr, 'const0name', 'seconds')
setpar(sr, 'const0value', 1)
ss = make(speedCHOP, 'sec_speed', 175, -1000)
connect(ss, 0, sr)
nsx = make(nullCHOP, 'null_secs', 350, -1000)
connect(nsx, 0, ss)

cl = make(constantCHOP, 'clock_live', 700, -750)
cl.seq.const.numBlocks = 2
setpar(cl, 'const0name', 'beats')
setexpr(cl, 'const0value', "op('null_beats')[0].eval()")
setpar(cl, 'const1name', 'seconds')
setexpr(cl, 'const1value', "op('null_secs')[0].eval()")
nc = make(nullCHOP, 'null_clock', 875, -750)
connect(nc, 0, cl)
setpar(nc, 'cooktype', 'always')
cf = make(constantCHOP, 'clock_frozen', 875, -875)
cf.seq.const.numBlocks = 2
setpar(cf, 'const0name', 'beats')
setpar(cf, 'const1name', 'seconds')
csw = make(switchCHOP, 'clock_sw', 1050, -750)
connect(csw, 0, cf)
connect(csw, 1, nc)
setexpr(csw, 'index', "int(op('slot_t')['moving'].eval())")
ncg = make(nullCHOP, 'null_clock_gl', 1225, -750)
connect(ncg, 0, csw)

SLOT_CH = {'slot_a': ['type', 'index', 'aspect', 'scale'], 'slot_b': ['type', 'index', 'aspect', 'scale'],
		   'slot_t': ['t0', 'dur', 'unit', 'mode', 'moving']}
for i, (name, chans) in enumerate(SLOT_CH.items()):
	c = make(constantCHOP, name, 1050, -250 - 125 * i)
	c.seq.const.numBlocks = len(chans)
	for j, ch in enumerate(chans):
		setpar(c, 'const%dname' % j, ch)

# ---------------------------------------------------------------------------
# 6. Render: un GLSL Multi con las capas A / B
# ---------------------------------------------------------------------------
SHADER = '''// carouselGEN: capa A (sale) y capa B (entra) — logos del array, textos, In; salida premultiplicada.
uniform vec4 uRes;       // xy = lienzo (px)
uniform vec4 uLogo;      // x = tamaño (× lienzo), yz = posición (× lienzo), w = Normalize (0 Fit, 1 Area, 2 Ink)
uniform vec4 uLogo2;     // xy = Max Width / Max Height (× lienzo)
uniform vec4 uClock[1];  // x = beats, y = segundos
uniform vec4 uA[1];      // tipo (0 nada, 1 logo, 2 texto, 3 in), índice (capa / campo), proporción, escala
uniform vec4 uB[1];
uniform vec4 uT[1];      // t0, duración, unidad (0 beats, 1 s), modo
out vec4 fragColor;

vec2 logoSize(float aspect, float scale) {
	// Fit: encajado en la caja Size × lienzo. Area / Ink: misma superficie que un cuadrado de lado
	// Size × lado corto del lienzo. Después la escala del logo (nombre@120, relleno) y los topes.
	float a = max(aspect, 0.01);
	vec2 wh;
	if (uLogo.w < 0.5) {
		vec2 box = max(uLogo.x, 0.001) * uRes.xy;
		wh = (a > box.x / box.y) ? vec2(box.x, box.x / a) : vec2(box.y * a, box.y);
	} else {
		float q = sqrt(a);
		wh = max(uLogo.x, 0.001) * min(uRes.x, uRes.y) * vec2(q, 1.0 / q);
	}
	wh *= max(scale, 0.01);
	vec2 cap = max(uLogo2.xy, 0.01) * uRes.xy;
	return wh * min(1.0, min(cap.x / wh.x, cap.y / wh.y));
}

vec4 logoAt(float layer, float aspect, float scale, vec2 px) {
	vec2 wh = logoSize(aspect, scale);
	float side = max(wh.x, wh.y);                 // la celda es cuadrada: el logo va encajado dentro
	vec2 c = uRes.xy * (0.5 + uLogo.yz);
	vec2 uv = (px - c) / side + 0.5;
	if (uv.x < 0.0 || uv.y < 0.0 || uv.x > 1.0 || uv.y > 1.0) return vec4(0.0);
	vec2 d = vec2(1.0 / side, 0.0);
	return textureGrad(sTD2DArrayInputs[0], vec3(uv, layer), d, d.yx);
}

vec4 textAt(int k, vec2 uv) {
	if (k == 1) return texture(sTD2DInputs[0], uv);
	if (k == 2) return texture(sTD2DInputs[1], uv);
	if (k == 3) return texture(sTD2DInputs[2], uv);
	return vec4(0.0);
}

vec4 inAt(vec2 uv) {
	return texture(sTD2DInputs[3], uv);
}

vec4 layerAt(vec4 L, vec2 px, vec2 uv) {
	int t = int(L.x + 0.5);
	if (t == 1) return logoAt(L.y, L.z, L.w, px);
	if (t == 2) return textAt(int(L.y + 0.5), uv);
	if (t == 3) return inAt(uv);
	return vec4(0.0);
}

float progress() {
	if (uT[0].y <= 0.0) return 1.0;
	float t = (uT[0].z < 0.5) ? uClock[0].x : uClock[0].y;
	return clamp((t - uT[0].x) / uT[0].y, 0.0, 1.0);
}

// <<trans
vec4 transition(vec2 px, vec2 uv, float p, int mode) {
	vec4 b = layerAt(uB[0], px, uv);
	if (mode == 0 || p >= 1.0) return b;
	vec4 a = layerAt(uA[0], px, uv);
	return mix(a, b, p);                          // Fade (premultiplicado: mezcla lineal)
}
// trans>>

void main() {
	vec2 uv = vUV.st;
	vec2 px = uv * uRes.xy;
	fragColor = TDOutputSwizzle(transition(px, uv, progress(), int(uT[0].w + 0.5)));
}
'''
gl = make(glslmultiTOP, 'glsl_carousel', 525, 0)
px = make(textDAT, 'carousel_px', 525, 150)
px.par.language = 'glsl'
px.text = SHADER
for d in list(gl.docked):
	if d.name != px.name:
		d.destroy()
px.dock = gl
setpar(gl, 'pixeldat', px.name)
setpar(gl, 'computedat', '')
want = [tex, comp.op('text1'), comp.op('text2'), comp.op('text3'), ine]
if [ic.connections[0].owner.name if ic.connections else None for ic in gl.inputConnectors[:len(want)]] != [w.name for w in want]:
	for ic in reversed(list(gl.inputConnectors)):
		if ic.connections:
			ic.disconnect()
	for i, w in enumerate(want):
		gl.inputConnectors[i].connect(w)
setpar(gl, 'outputresolution', 'custom')
setexpr(gl, 'resolutionw', U + 'canvas(parent())[0]')
setexpr(gl, 'resolutionh', U + 'canvas(parent())[1]')
setpar(gl, 'format', 'rgba8fixed')
setpar(gl, 'inputfiltertype', 'mipmap')
setpar(gl, 'inputextenduv', 'zero')
gl.seq.vec.numBlocks = 3
setpar(gl, 'vec0name', 'uRes')
setexpr(gl, 'vec0valuex', U + 'canvas(parent())[0]')
setexpr(gl, 'vec0valuey', U + 'canvas(parent())[1]')
setpar(gl, 'vec1name', 'uLogo')
setexpr(gl, 'vec1valuex', 'parent().par.Logosize')
setexpr(gl, 'vec1valuey', 'parent().par.Logox')
setexpr(gl, 'vec1valuez', 'parent().par.Logoy')
setexpr(gl, 'vec1valuew', "['fit', 'area', 'ink'].index(parent().par.Normalize.eval())")
setpar(gl, 'vec2name', 'uLogo2')
setexpr(gl, 'vec2valuex', 'parent().par.Maxw')
setexpr(gl, 'vec2valuey', 'parent().par.Maxh')
gl.seq.array.numBlocks = 4
for i, (name, chop) in enumerate((('uClock', ncg), ('uA', comp.op('slot_a')), ('uB', comp.op('slot_b')), ('uT', comp.op('slot_t')))):
	setpar(gl, 'array%dname' % i, name)
	setpar(gl, 'array%dtype' % i, 'vec4')
	setpar(gl, 'array%darraytype' % i, 'uniformarray')
	setpar(gl, 'array%dchop' % i, chop.name)
no = make(nullTOP, 'null_out', 700, 0)
connect(no, 0, gl)
o1 = make(outTOP, 'out1', 875, 0)
connect(o1, 0, no)
o1.par.label = 'carousel'

# ---------------------------------------------------------------------------
# 7. Ejecutores
# ---------------------------------------------------------------------------
pe = make(parameterexecuteDAT, 'param_exec', 350, 500)
setpar(pe, 'op', '..')
setpar(pe, 'pars', 'T1* T2* T3* Text1* Text2* Text3* Outres Outsize* Folder Logores Maxlogos Trim Normalize Mix Order Reload Next Prev Restart Resync')
setpar(pe, 'onpulse', True)
setpar(pe, 'valuechange', True)
pe.text = '''import re

def onValueChange(par, prev):
	u = op('util').module
	c = parent()
	n = par.name
	m = re.match(r'^T([123])', n) or re.match(r'^Text([123])$', n)
	if m:
		u.apply_text(c, int(m.group(1)))
		u.status(c, None) if not c.par.Status.eval().startswith('Loading') else None
	elif re.match(r'^Text[123]enable$', n):
		u.apply_text(c, int(n[4]))
		u.invalidate(c)
	elif n in ('Outres', 'Outsize1', 'Outsize2'):
		u.apply_texts(c)
	elif n in ('Folder', 'Logores', 'Maxlogos', 'Trim'):
		u.reload(c)
	elif n == 'Normalize':
		u.refresh_layers(c)
	elif n in ('Mix', 'Order'):
		u.invalidate(c)
	return

def onPulse(par):
	u = op('util').module
	c = parent()
	n = par.name
	if n == 'Reload':
		u.reload(c)
	elif n == 'Next':
		u.next_now(c)
	elif n == 'Prev':
		u.prev_now(c)
	elif n == 'Restart':
		u.restart(c)
	elif n == 'Resync':
		if c.par.Sync.eval() == 'timeline':
			op('libclock').module.resync()
		else:
			op('beat_speed').par.resetpulse.pulse()
	return

def onValuesChanged(changes):
	return

def onExpressionChange(par, val, prev):
	return

def onExportChange(par, val, prev):
	return

def onEnableChange(par, val, prev):
	return
'''
ex = make(executeDAT, 'exec_frame', 525, 500)
setpar(ex, 'start', True)
setpar(ex, 'create', True)
setpar(ex, 'framestart', True)
ex.text = '''def onStart():
	op('util').module.init(parent())
	return

def onCreate():
	op('util').module.init(parent())
	return

def onExit():
	return

def onFrameStart(frame):
	op('util').module.tick(parent())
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

# ---------------------------------------------------------------------------
# 8. Menús de fuente (al final: necesitan que existan los Text TOP, #157) y arranque
# ---------------------------------------------------------------------------
for k in (1, 2, 3):
	comp.par['T%dfont' % k].menuSource = "me.op('text%d').par.font" % k
	comp.par['T%dtypeface' % k].menuSource = "me.op('text%d').par.typeface" % k
if comp.par.opviewer.mode != ParMode.EXPRESSION:
	comp.par.opviewer = './out1'
try:
	comp.clearScriptErrors(recurse=True)
except Exception:
	pass
pe.cook(force=True)
ut.module.init(comp)
print('build1: OK', VERSION)
