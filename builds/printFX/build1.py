# printFX — build1: impresión riso / serigrafía (motor, hasta 6 tintas, tramas por tinta, paletas, looks, defectos de impresora, papeles y pasada)
# Ejecutar DENTRO del COMP (Text DAT build1 → Run Script). Idempotente; conserva el panel.
#
#   in1 ─┬→ soft_down (¼ de res, mipmap) → soft_blur → soft_sw (Switch: solo si Softness o Bleed) ─┐
#        │   noise_tex (256², se cocina una vez) ────────────────────────────────────────────────┤
#        │   ink_table (Table DAT: una fila por tinta) → ink_chop → ink_tex (6 × 4, 32f) ─────────┤
#        └────────────────────────────────────────────────────────────────── print (GLSL Multi, 1 pasada)
#   print → null_fx → cross1 (Dry/Wet) → switch1 (Bypass) → out1
#
# Los datos de las tintas (color, fuente, modo, trama, ángulo…) viajan por una textura que solo se
# reescribe cuando cambia un par de las tintas (Parameter Execute → util.write_inks): leerlos como
# uniforms por expresión costaría 60+ evaluaciones por cook.
# Nace de la página Print de analogFX 1.1 (módulo 26): mismos nombres de parámetro, salvo Ink N Opaque,
# que pasa a Ink N Mode (Multiply / Opaque / Add). Con los mismos ajustes se ve igual.

comp = me.parent()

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

def snapshot(pages):
	saved = {}
	for pg in comp.customPages:
		if pg.name in pages:
			for p in pg.pars:
				if p.readOnly or p.style in ('Pulse', 'Momentary'):
					continue
				saved[p.name] = (p.mode, p.expr, p.val)
	return saved

def restore(saved):
	for name, (mode, expr, val) in saved.items():
		p = getattr(comp.par, name, None)
		if p is None:
			continue
		try:
			if mode == ParMode.EXPRESSION:
				p.expr = expr
				p.mode = mode
			elif p.isMenu and str(val) not in p.menuNames:
				print('restore: %s=%r ya no es válido, queda %r' % (name, val, p.val))
			elif p.isMenu:
				p.val = str(val)
			else:
				p.val = val
		except Exception as e:
			print('restore: AVISO', name, e)

def num(page, name, label, default, lo, hi, clamp=(True, False), size=1):
	ps = page.appendFloat(name, label=label, size=size)
	vals = default if isinstance(default, (tuple, list)) else [default] * size
	for p, v in zip(ps, vals):
		p.default = p.val = v
		p.normMin, p.normMax = lo, hi
		p.clampMin, p.clampMax = clamp
		if clamp[0]:
			p.min = lo
		if clamp[1]:
			p.max = hi
	return ps[0]

def pmenu(page, name, label, names, labels, default):
	p = page.appendMenu(name, label=label)[0]
	p.menuNames, p.menuLabels = names, labels
	p.default = p.val = default
	return p

def toggle(page, name, label, default):
	p = page.appendToggle(name, label=label)[0]
	p.default = p.val = default
	return p

def rgb(page, name, label, vals):
	for sub, v in zip(page.appendRGB(name, label=label), vals):
		sub.default = sub.val = v

def gate(names, expr):
	for n in names:
		try:
			comp.par[n].enableExpr = expr
		except Exception as e:
			print('build1: AVISO, enableExpr %s:' % n, e)

# ---------------------------------------------------------------------------
# 1. Parámetros
# ---------------------------------------------------------------------------
NINK = 6
SRC = ['dark', 'mid', 'light', 'red', 'green', 'blue', 'cyan', 'magenta', 'yellow', 'reds', 'yellows', 'greens', 'cyans', 'blues', 'magentas', 'key']
SRCL = ['Darks', 'Mids', 'Lights', 'Red (channel)', 'Green (channel)', 'Blue (channel)', 'Cyan (low red)',
		'Magenta (low green)', 'Yellow (low blue)', 'Reds (hue)', 'Yellows (hue)', 'Greens (hue)', 'Cyans (hue)',
		'Blues (hue)', 'Magentas (hue)', 'Key Color']
SCREENS = ['dots', 'lines', 'cross', 'grain']
SCREENL = ['Dots', 'Lines', 'Cross-hatch', 'Grain (stochastic)']
# tintas de risografía y de imprenta (valores aproximados, sRGB)
SWATCHES = [('black', 'Black', '#000000'), ('burgundy', 'Burgundy', '#914E72'), ('blue', 'Blue', '#0078BF'),
			('green', 'Green', '#00A95C'), ('medium_blue', 'Medium Blue', '#3255A4'), ('bright_red', 'Bright Red', '#F15060'),
			('federal_blue', 'Federal Blue', '#3D5588'), ('purple', 'Purple', '#765BA7'), ('teal', 'Teal', '#00838A'),
			('hunter_green', 'Hunter Green', '#407060'), ('red', 'Red', '#FF665E'), ('brown', 'Brown', '#925F52'),
			('yellow', 'Yellow', '#FFE800'), ('sunflower', 'Sunflower', '#FFB511'), ('orange', 'Orange', '#FF6C2F'),
			('fluorescent_pink', 'Fluorescent Pink', '#FF48B0'), ('light_gray', 'Light Gray', '#88898A'),
			('mint', 'Mint', '#82D8D5'), ('cornflower', 'Cornflower', '#62A8E5'), ('cyan', 'Cyan (process)', '#00AEEF'),
			('magenta', 'Magenta (process)', '#EC008C')]
PAPERS = [('plain', 'Smooth white'), ('cream', 'Cream'), ('recycled', 'Recycled'), ('kraft', 'Kraft'),
		  ('newsprint', 'Newsprint'), ('black', 'Black'), ('transparent', 'Transparent (no paper)')]
LOOKS = [('riso2', 'Riso: Pink + Blue'), ('riso3', 'Riso: 3 inks'), ('cmyk', 'CMYK offset'),
		 ('poster', 'Screen-print poster'), ('newspaper', 'Newspaper'), ('neon', 'Neon on black (add)')]

PAGES = ('Print', 'Inks', 'Screen', 'Defects', 'Paper', 'Tone', 'Looks', 'Tempo', 'FX')   # Audio / Modulate: audiomod
saved = snapshot(PAGES)
for pg in list(comp.customPages):
	if pg.name in PAGES:
		pg.destroy()

pg = comp.appendCustomPage('Print')
pmenu(pg, 'Printmode', 'Print Mode', ['channels', 'inks'], ['Channels (CMY)', 'Inks (2–6)'], 'inks')
pmenu(pg, 'Inkcount', 'Inks', ['2', '3', '4', '5', '6'], ['2', '3', '4', '5', '6'], '4')
pmenu(pg, 'Look', 'Load Look', ['pick'] + [n for n, _ in LOOKS], ['Load Look…'] + [l for _, l in LOOKS], 'pick')
num(pg, 'Pass', 'Pass (inks enter one by one)', 1.0, 0.0, 1.0, (True, True))
num(pg, 'Passslip', 'Pass Slip (px)', 24.0, 0.0, 200.0)
num(pg, 'Inkhard', 'Ink Hardness', 1.5, 0.5, 6.0)
num(pg, 'Misreg', 'Misregistration (px)', 4.0, 0.0, 30.0)
num(pg, 'Misrot', 'Misregistration Rotation (deg)', 0.3, 0.0, 3.0)
p = pg.appendInt('Misseed', label='Misregistration Seed')[0]
p.default = p.val = 1
num(pg, 'Rough', 'Edge Roughness (px)', 1.5, 0.0, 8.0)
num(pg, 'Roughscale', 'Roughness Scale (px)', 6.0, 1.0, 40.0)
num(pg, 'Erosion', 'Edge Erosion', 0.35, 0.0, 1.0, (True, True))
num(pg, 'Bleed', 'Ink Bleed', 0.2, 0.0, 1.0, (True, True))
num(pg, 'Inktexture', 'Ink Texture', 0.25, 0.0, 1.0, (True, True))
num(pg, 'Texscale', 'Texture Scale', 1.0, 0.3, 4.0)
toggle(pg, 'Softness', 'Source Softness', True)
num(pg, 'Softamount', 'Softness Amount', 0.35, 0.0, 1.0, (True, True))
num(pg, 'Softsize', 'Softness Size', 4.0, 1.0, 20.0)
gate(('Inkcount', 'Look'), "me.par.Printmode == 'inks'")

pg = comp.appendCustomPage('Inks')
# Orden como una lista de capas: la Ink 1 queda encima. Multiply: la tinta transparente multiplica lo de
# debajo; Opaque: lo tapa (con trama, en toda su zona); Add: suma luz (tintas de neón sobre papel negro).
DEFS = (((0.0, 0.47, 0.75), 'dark', 1.0, 15.0), ((1.0, 0.28, 0.6), 'magenta', 0.8, 75.0),
		((1.0, 0.85, 0.0), 'yellow', 0.8, 0.0), ((0.1, 0.1, 0.1), 'dark', 0.6, 45.0),
		((0.0, 0.66, 0.36), 'greens', 0.8, 30.0), ((1.0, 0.42, 0.18), 'reds', 0.8, 60.0))
for k, (col, src, dens, ang) in enumerate(DEFS, 1):
	rgb(pg, 'Ink%d' % k, 'Ink %d Color' % k, col)
	comp.par['Ink%dr' % k].startSection = True
	pmenu(pg, 'Ink%dswatch' % k, 'Ink %d Swatch' % k, ['pick'] + [n for n, _, _ in SWATCHES], ['Pick ink…'] + [l for _, l, _ in SWATCHES], 'pick')
	pmenu(pg, 'Ink%dsrc' % k, 'Ink %d Source' % k, SRC, SRCL, src)
	rgb(pg, 'Ink%dkey' % k, 'Ink %d Key Color' % k, (0.9, 0.25, 0.15))
	num(pg, 'Ink%drange' % k, 'Ink %d Range (Low / High)' % k, (0.0, 1.0), 0.0, 1.0, (True, True), size=2)
	num(pg, 'Ink%ddens' % k, 'Ink %d Density' % k, dens, 0.0, 2.0)
	pmenu(pg, 'Ink%dmode' % k, 'Ink %d Mode' % k, ['multiply', 'opaque', 'add'], ['Multiply', 'Opaque', 'Add'], 'multiply')
	pmenu(pg, 'Ink%dscreen' % k, 'Ink %d Screen' % k, ['global', 'dots', 'lines', 'cross', 'grain', 'none'],
		  ['Global', 'Dots', 'Lines', 'Cross-hatch', 'Grain', 'None (solid)'], 'global')
	num(pg, 'Ink%dangle' % k, 'Ink %d Screen Angle (deg)' % k, ang, -90.0, 90.0, (False, False))
	num(pg, 'Ink%dsize' % k, 'Ink %d Screen Size (×)' % k, 1.0, 0.5, 3.0)
	on = "me.par.Printmode == 'inks' and int(me.par.Inkcount.eval()) >= %d" % k
	gate(['Ink%d%s' % (k, s) for s in ('r', 'g', 'b')] + ['Ink%d%s' % (k, s) for s in ('swatch', 'src', 'range1', 'range2', 'dens', 'mode', 'screen', 'angle', 'size')], on)
	gate(['Ink%dkey%s' % (k, s) for s in ('r', 'g', 'b')], on + " and me.par.Ink%dsrc == 'key'" % k)

pg = comp.appendCustomPage('Screen')
# Trama global: tamaño de la celda en px (0 = sin trama) y tipo. Cada tinta puede usar otra (página Inks).
num(pg, 'Halftone', 'Screen Cell (px, 0 = off)', 0.0, 0.0, 30.0)
pmenu(pg, 'Screentype', 'Screen Type', SCREENS, SCREENL, 'dots')

pg = comp.appendCustomPage('Defects')
# Defectos de impresora (todo a 0 = impresión limpia). Banding: franjas de tinta desigual del rodillo.
# Ghost: segunda imagen tenue desplazada. Specks: motas sin imprimir. Stray Ink: motas de tinta donde no toca.
# Drift: el registro se mueve despacio (a tempo).
num(pg, 'Banding', 'Drum Banding', 0.0, 0.0, 1.0, (True, True))
num(pg, 'Bandwidth', 'Band Width (px)', 40.0, 4.0, 200.0, (True, False))
pmenu(pg, 'Banddir', 'Band Direction', ['vertical', 'horizontal'], ['Vertical streaks', 'Horizontal bands'], 'vertical')
num(pg, 'Ghost', 'Ghosting', 0.0, 0.0, 1.0, (True, True))
num(pg, 'Ghostoff', 'Ghost Offset (px)', (6.0, -4.0), -40.0, 40.0, (False, False), size=2)
num(pg, 'Specks', 'Unprinted Specks', 0.0, 0.0, 1.0, (True, True))
num(pg, 'Strayink', 'Stray Ink Specks', 0.0, 0.0, 1.0, (True, True))
num(pg, 'Speckscale', 'Speck Spacing (px)', 20.0, 4.0, 100.0, (True, False))
num(pg, 'Drift', 'Registration Drift (px)', 0.0, 0.0, 40.0)
num(pg, 'Driftspeed', 'Drift Speed (per beat)', 0.25, 0.0, 4.0)
gate(('Bandwidth', 'Banddir'), 'me.par.Banding > 0')
gate(('Ghostoff1', 'Ghostoff2'), 'me.par.Ghost > 0')
gate(('Speckscale',), 'me.par.Specks > 0 or me.par.Strayink > 0')
gate(('Driftspeed',), 'me.par.Drift > 0')

pg = comp.appendCustomPage('Paper')
pmenu(pg, 'Paperpick', 'Load Paper', ['pick'] + [n for n, _ in PAPERS], ['Load Paper…'] + [l for _, l in PAPERS], 'pick')
rgb(pg, 'Paper', 'Paper Color', (0.96, 0.94, 0.89))
num(pg, 'Paperalpha', 'Paper Opacity', 1.0, 0.0, 1.0, (True, True))
num(pg, 'Papertexture', 'Paper Texture', 0.3, 0.0, 1.0, (True, True))

pg = comp.appendCustomPage('Tone')
num(pg, 'Fade', 'Fade (lift blacks)', 0.0, 0.0, 0.5, (True, True))
rgb(pg, 'Fadecolor', 'Fade Color', (0.12, 0.1, 0.13))
num(pg, 'Contrast', 'Contrast', 1.0, 0.5, 1.5)
num(pg, 'Saturation', 'Saturation', 1.0, 0.0, 2.0)
rgb(pg, 'Tint', 'Tint', (1.0, 0.96, 0.88))
num(pg, 'Tintamount', 'Tint Amount', 0.0, 0.0, 1.0, (True, True))

pg = comp.appendCustomPage('Looks')
# Looks propios: Save Look guarda la impresión (tintas, tramas, defectos, papel y tono) en un .json de la carpeta;
# aparecen en el menú Look de la página Print, detrás de los de fábrica. Tempo, audio y Pass no se guardan.
p = pg.appendStr('Lookname', label='Look Name')[0]
p.default = p.val = ''
pg.appendPulse('Savelook', label='Save Look')
p = pg.appendFolder('Looksfolder', label='Looks Folder (empty = Documents/printFX_looks)')[0]
p.default = p.val = ''
pg.appendPulse('Openlooks', label='Open Folder')
pg.appendPulse('Refreshlooks', label='Refresh List')
p = pg.appendStr('Lookinfo', label='Info')[0]
p.readOnly = True

pg = comp.appendCustomPage('Tempo')
pmenu(pg, 'Sync', 'Tempo Sync', ['timeline', 'manual', 'free'], ['Timeline Tempo', 'Manual BPM', 'Free (1 beat = 1 s)'], 'timeline')
num(pg, 'Bpm', 'Manual BPM', 124.0, 40.0, 200.0)
pg.appendPulse('Resync', label='Resync (beat = now)')
pmenu(pg, 'Misevery', 'Reroll Print Every (beats)', ['0', '0.25', '0.5', '1', '2', '4', '8', '16', '32'],
	  ['Off', '1/4', '1/2', '1', '2', '4', '8', '16', '32'], '0')
toggle(pg, 'Misonhit', 'Reroll Print on Audio Hit', False)
gate(('Bpm',), "me.par.Sync == 'manual'")

# Audio y Modulate comunes (1.1): Text DAT audiomod (builds/_shared/audiomod_module.py, bloque AUDIOMOD); install
# (al final) crea / actualiza las páginas Audio y Modulate sin destruirlas. Level → X de la 1.0 → slots de Modulate.
AUDIOMOD = '''# audiomod: audio y Modulate comunes de la librería.
# - Audio: 4 bandas (Low / Mid / High / Full) desde la entrada propia del módulo (audio en bruto o niveles) o desde
#   un audioCTRL del proyecto elegido en el panel (sin cable). Gate, Smooth, Trim por banda, golpes en una banda.
# - Modulate: 6 slots (Target, Source, Min / Max, Every, Steps); Source = Audio Low / Mid / High / Full, Beat Pulse,
#   Beat Random, LFO o Ramp. Solo las expresiones de los pars que lleva un slot pasan por val() (route).
# Se inserta en cada módulo con tools/splice_module.py (bloque AUDIOMOD) en un Text DAT 'audiomod'.
# Fuente: builds/_shared/audiomod_module.py. install(comp, cfg) crea / actualiza las páginas Audio y Modulate y la
# red am_* (crece hacia arriba desde cfg['pos']: filtros, niveles a +200, golpes a +350; re-ejecutable, sin destruir páginas: los valores del usuario se conservan). El resto son las funciones
# que leen las expresiones del módulo.
import math
import re
import zlib

VERSION = '1.2'          # 1.1: install(..., {'modulate': False}) = solo la página Audio
                         # 1.2: la búsqueda del audioCTRL no enlaza con los demás módulos y, sin ninguno, va a ~1 por segundo
SLOTS = 6
BANDS = ('low', 'mid', 'high', 'full')
BAND_LABELS = ('Low', 'Mid', 'High', 'Full')
SRC = (['off', 'low', 'mid', 'high', 'full', 'pulse', 'random', 'lfo', 'ramp'],
	   ['Off', 'Audio Low', 'Audio Mid', 'Audio High', 'Audio Full', 'Beat Pulse', 'Beat Random', 'LFO', 'Ramp'])
EV = (['0.25', '0.5', '1', '2', '4', '8', '16', '32'], ['1/4', '1/2', '1', '2', '4', '8', '16', '32'])
# compensación interna en Raw (× Gain): la música tiene menos energía en medios y agudos que en graves.
# Medido con música (p90 del RMS con cortes 200 / 2500 Hz: graves 0,39, medios 0,14, agudos 0,03): con Gain 2 y
# Trim 1 las tres bandas llegan a ~0,6–0,8 en los golpes.
RAW_COMP = [1.0, 2.5, 10.0, 1.0]
HIT_MIN = 0.12            # segundos mínimos entre golpes
RETRY = 1.0               # segundos entre búsquedas del audioCTRL mientras no se encuentra
STATE = {}


def state(comp):
	return STATE.setdefault(comp.path, {})


def pv(comp, name, default=None):
	p = getattr(comp.par, name, None)
	return p.eval() if p is not None else default


def cfg(comp):
	"""{'input': nombre del In CHOP de audio}: Table DAT am_cfg (viaja en el .tox; el storage lo vacía el export)."""
	s = state(comp)
	c = s.get('cfg')
	if c is None:
		c = {'input': 'in2'}
		t = comp.op('am_cfg')
		if t is not None:
			for r in t.rows():
				if len(r) >= 2:
					c[r[0].val] = r[1].val
		s['cfg'] = c
	return c


def targets(comp):
	"""[(key, label, par)] de los destinos de Modulate: el menú de M1 Target; key = par en minúsculas."""
	q = getattr(comp.par, 'M1target', None)
	if q is None:
		return []
	return [(k, l, k.capitalize()) for k, l in zip(q.menuNames, q.menuLabels)]


def _keys(comp):
	s = state(comp)
	k = s.get('keys')
	if k is None:
		t = targets(comp)
		k = ({x[2]: x[0] for x in t}, {x[0]: x[2] for x in t})
		s['keys'] = k
	return k


# ---- reloj ----
def beats(comp):
	n = comp.op('null_beats')
	if n is not None and n.numChans:
		return float(n[0].eval())
	lc = comp.op('libclock')
	return lc.module.beats() if lc is not None else 0.0


def bps(comp):
	u = comp.op('util')
	try:
		return float(u.module.bps(comp))
	except Exception:
		pass
	try:
		return float(op('/local/time').par.tempo.eval()) / 60.0
	except Exception:
		return 2.0


# ---- audioCTRL del proyecto (sin cable) ----
def _is_ctrl(o):
	p = getattr(o.par, 'Module', None)
	return p is not None and str(p.eval()).startswith('audioCTRL')


def _scope(comp):
	"""El COMP de proyecto que contiene al módulo (/project1 o el que sea): ahí se buscan los audioCTRL."""
	r = comp
	while r.parent() is not None and r.parent().parent() is not None:
		r = r.parent()
	return r


def ctrl_list(comp):
	"""audioCTRL del proyecto: primero los hermanos del módulo, después el resto."""
	# el filtro va en key=: mirar el par Module de cada COMP fuera de findChildren deja una dependencia (una línea en la
	# red) con todos los módulos del proyecto; así solo queda con los audioCTRL
	out = comp.parent().findChildren(type=COMP, depth=1, key=_is_ctrl)
	return out + [o for o in _scope(comp).findChildren(type=COMP, key=_is_ctrl) if o not in out]


def ctrl_name(comp, o):
	return o.name if o.parent() == comp.parent() else comp.parent().relativePath(o)


class _Menu:
	def __init__(self, names):
		self.menuNames = names
		self.menuLabels = names


def ctrl_menu(comp):
	"""menuSource del par Audioctrl: se evalúa al abrir el desplegable (lista viva)."""
	try:
		return _Menu([ctrl_name(comp, o) for o in ctrl_list(comp)])
	except Exception:
		return _Menu([])


def ctrl_op(comp):
	"""El audioCTRL elegido (vacío = el primero que se encuentre) o None. Encontrado, no se busca más mientras exista;
	si se pierde, se busca al momento y después cada RETRY s (cada módulo con su ritmo: no todos en el mismo frame)."""
	name = str(pv(comp, 'Audioctrl', '')).strip()
	s = state(comp)
	hit = s.get('ctrl')
	now = absTime.seconds
	if hit is not None and hit[0] == name:
		if hit[1]:
			o = op(hit[1])
			if o is not None and _is_ctrl(o):
				return o
		elif now < hit[2]:
			return None
	o = None
	if name:
		o = comp.parent().op(name)
		if o is not None and not _is_ctrl(o):
			o = None
	if o is None:
		lst = ctrl_list(comp)
		if name:
			lst = [x for x in lst if x.name == name] or []
		o = lst[0] if lst else None
	s['ctrl'] = (name, o.path if o is not None else '', now + RETRY * (1.0 + 0.5 * (zlib.crc32(comp.path.encode()) % 997) / 997.0))
	return o


# ---- niveles (0..1) por banda ----
def _input(comp):
	return comp.op(cfg(comp).get('input', 'in2'))


def mode(comp):
	"""'off', 'ctrl', 'raw' o 'level' (lo que se está usando ahora)."""
	p = comp.par
	if not p.Audio.eval():
		return 'off'
	if p.Audiosource.eval() == 'ctrl':
		return 'ctrl'
	c = _input(comp)
	if c is None or not c.numChans:
		return 'off'
	m = p.Audioinput.eval()
	if m == 'auto':
		m = 'raw' if c.rate > 1000 else 'level'
	return m


def _chan(c, name):
	try:
		ch = c[name]
		return float(ch.eval()) if ch is not None else None
	except Exception:
		return None


def raw_levels(comp):
	"""(low, mid, high, full) antes de Gate, 0..1. Una vez por frame (lo piden 5 expresiones)."""
	s = state(comp)
	f = absTime.frame
	hit = s.get('raw')
	if hit is not None and hit[0] == f:
		return hit[1]
	p = comp.par
	m = mode(comp)
	v = [0.0, 0.0, 0.0, 0.0]
	try:
		if m == 'ctrl':
			o = ctrl_op(comp)
			if o is not None:
				b, l = o.op('bandsOut'), o.op('level_name')
				for k in range(3):
					v[k] = _chan(b, 'band%d' % (k + 1)) or 0.0
				v[3] = _chan(l, 'level') or 0.0
		elif m == 'raw':
			n = comp.op('am_rms')
			if n is not None and n.numChans >= 4:
				g = p.Audiogain.eval()
				v = [float(n[k].eval()) * g * RAW_COMP[k] for k in range(4)]
		elif m == 'level':
			c = _input(comp)
			name = p.Audiochan.eval().strip()
			bands = [_chan(c, 'band%d' % (k + 1)) for k in range(3)]
			full = _chan(c, name) if name else _chan(c, 'level')
			if full is None:
				full = float(c[0].eval())
			v = [b if b is not None else full for b in bands] + [full]
	except Exception:
		v = [0.0, 0.0, 0.0, 0.0]
	if m in ('ctrl', 'raw', 'level'):
		for k, t in enumerate(('Lowtrim', 'Midtrim', 'Hightrim')):
			v[k] *= p[t].eval()
	v = tuple(min(max(x, 0.0), 1.0) for x in v)
	s['raw'] = (f, v)
	return v


def gated(comp, k):
	"""Banda k (0 low … 3 full) tras el Gate. Con Audio Off no lee nada (no crea dependencias)."""
	if not comp.par.Audio.eval():
		return 0.0
	g = comp.par.Audiogate.eval()
	v = raw_levels(comp)[k]
	return 0.0 if v <= g else (v - g) / max(1.0 - g, 1e-4)


def hit_in(comp):
	"""Lo que mira el detector de golpes: la banda Hit Band tras el Gate, menos Hit Level (> 0 = golpe)."""
	if not comp.par.Audio.eval():
		return -1.0
	return gated(comp, BANDS.index(comp.par.Hitband.eval())) - comp.par.Hitlevel.eval()


def band(comp, name):
	"""Nivel final (tras Gate y Smooth) de 'low' / 'mid' / 'high' / 'full'. 0 con Audio Off."""
	if not comp.par.Audio.eval():
		return 0.0
	n = comp.op('am_level')
	return float(n[name].eval()) if n is not None and n.numChans >= 4 else 0.0


def level(comp):
	return band(comp, 'full')


# ---- golpes ----
def on_hit(comp):
	"""Desde am_exec_hit: golpe de audio (mínimo HIT_MIN s entre golpes)."""
	now = absTime.seconds
	s = state(comp)
	if now - s.get('hit_t', -1e9) < HIT_MIN:
		return
	s['hit_t'] = now
	s['hits'] = s.get('hits', 0) + 1
	comp.op('hit').par.const0value = s['hits'] % 65536
	try:
		comp.par.Hits.val = s['hits']
	except Exception:
		pass
	u = comp.op('util')
	f = getattr(u.module, 'on_hit_extra', None) if u is not None else None
	if f is not None:
		f(comp)


def hit_count(comp):
	return int(comp.op('hit')['n'].eval())


def hit_age(comp):
	"""Segundos desde el último golpe (lee absTime: solo llamarla con la opción que la usa activa)."""
	return absTime.seconds - state(comp).get('hit_t', -1e9)


def hits_live(comp):
	"""¿Hay golpes posibles? (Audio On con algo que leer). Si no, lo que va por golpes vuelve a beats."""
	return mode(comp) != 'off'


# ---- Modulate ----
def mod_slot(comp, name):
	"""Primer slot activo cuyo Target es el par (0 = ninguno). Solo lee Target / Source: sin tiempo."""
	key = _keys(comp)[0].get(name)
	if key is None:
		return 0
	p = comp.par
	for i in range(1, SLOTS + 1):
		if p['M%dtarget' % i].eval() == key and p['M%dsrc' % i].eval() != 'off':
			return i
	return 0


def _acts(comp, i):
	"""¿El slot i actúa? (una fuente de audio con Audio Off no: manda el par)."""
	return not (comp.par['M%dsrc' % i].eval() in BANDS and not comp.par.Audio.eval())


def modded(comp, name):
	"""¿Lo lleva un slot ahora? (atenúa el par en su página)."""
	i = mod_slot(comp, name)
	return i > 0 and _acts(comp, i)


def _smooth(x):
	x = min(max(x, 0.0), 1.0)
	return x * x * (3.0 - 2.0 * x)


def _hash01(k, salt, seed):
	h = (int(k) * 374761393 + int(salt) * 668265263 + int(seed) * 2246822519) & 0xFFFFFFFF
	h = ((h ^ (h >> 13)) * 1274126177) & 0xFFFFFFFF
	h ^= h >> 16
	return (h & 0xFFFFFF) / float(0x1000000)


def mod_phase(comp, i):
	"""(nº de ciclo o disparo, fase 0..1). Pulse / Random con Trigger = Audio Hit: el nº de golpe y el tiempo desde
	él en intervalos de Every (sin audio, beats)."""
	p = comp.par
	ev = max(float(p['M%devery' % i].eval()), 0.0625)
	src = p['M%dsrc' % i].eval()
	if src in ('pulse', 'random') and p.Modtrigger.eval() == 'hit' and hits_live(comp):
		since = hit_age(comp) * bps(comp)
		return hit_count(comp), min(max(since / ev, 0.0), 1.0)
	b = beats(comp) / ev
	k = math.floor(b)
	return int(k), b - k


def mod_value(comp, i):
	"""0..1 de la fuente del slot i (antes de Min / Max)."""
	p = comp.par
	src = p['M%dsrc' % i].eval()
	if src in BANDS:
		v = band(comp, src)
	else:
		k, ph = mod_phase(comp, i)
		if src == 'lfo':
			v = 0.5 - 0.5 * math.cos(ph * 2.0 * math.pi)
		elif src == 'ramp':
			v = ph
		elif src == 'pulse':
			v = max(0.0, 1.0 - ph / max(p.Moddecay.eval(), 1e-3)) ** 2
		else:
			seed = pv(comp, 'Seed', 0)
			r1 = _hash01(k, 100 + i, seed)
			g = p.Modglide.eval()
			if g > 0.0:
				r0 = _hash01(k - 1, 100 + i, seed)
				v = r0 + (r1 - r0) * _smooth(ph / g)
			else:
				v = r1
	n = int(p['M%dsteps' % i].eval())
	if n >= 2:
		v = round(v * (n - 1)) / (n - 1)
	return v


def val(comp, name):
	"""El par tal cual, o su Modulate: Min → Max (fuente de audio con Audio Off = el par tal cual), en sus límites."""
	base = comp.par[name]
	i = mod_slot(comp, name)
	if not i or not _acts(comp, i):
		return base.eval()
	# caché por frame: un valor modulado lo piden a menudo varias expresiones (ya depende del tiempo)
	c = state(comp).setdefault('modcache', {})
	f = absTime.frame
	hit = c.get(name)
	if hit is not None and hit[0] == f:
		return hit[1]
	p = comp.par
	lo, hi = p['M%dmin' % i].eval(), p['M%dmax' % i].eval()
	v = lo + (hi - lo) * mod_value(comp, i)
	if base.clampMin:
		v = max(v, base.min)
	if base.clampMax:
		v = min(v, base.max)
	c[name] = (f, v)
	return v


def mod_src(comp, name):
	"""Source del slot que lleva el par ('off' si ninguno actúa)."""
	i = mod_slot(comp, name)
	return comp.par['M%dsrc' % i].eval() if i and _acts(comp, i) else 'off'


def mod_ranges(comp, i=None, reset=False):
	"""Rango de los sliders Min / Max = el de su Target; reset (al cambiar de Target): Min / Max a ese rango."""
	k2p = _keys(comp)[1]
	for j in ((i,) if i else range(1, SLOTS + 1)):
		pn = k2p.get(comp.par['M%dtarget' % j].eval())
		base = getattr(comp.par, pn, None) if pn else None
		if base is None:
			continue
		for suf in ('min', 'max'):
			q = comp.par['M%d%s' % (j, suf)]
			q.normMin, q.normMax = base.normMin, base.normMax
			if reset:
				q.val = base.normMin if suf == 'min' else base.normMax


# route: las expresiones de los pars que lleva un slot leen val(); las demás, el par directo (sin coste)
_RX = {}


def _rx(names):
	key = tuple(names)
	r = _RX.get(key)
	if r is None:
		alt = '(' + '|'.join(re.escape(n) for n in names) + ')'
		e = re.escape
		B = chr(92) + 'b'
		plain = re.compile(e('parent(') + '([0-9]*)' + e(').par.') + alt + B + '(' + e('.eval()') + ')?')
		viaval = re.compile(e('parent(') + '([0-9]*)' + e(").op('audiomod').module.val(parent(") + '[0-9]*' +
							e("), '") + alt + e("')"))
		legacy = re.compile(e("op('util').module.val(parent(), '") + alt + e("')"))
		r = (plain, viaval, legacy)
		_RX[key] = r
	return r


def route(comp):
	"""Reescribe las expresiones del módulo: par modulado → val(); si no, el par directo. Devuelve cuántas van por val."""
	names = [x[2] for x in targets(comp)]
	if not names:
		return 0
	plain, viaval, legacy = _rx(names)
	act = set(n for n in names if mod_slot(comp, n))
	n = 0
	for o in comp.findChildren(depth=None):
		for q in o.pars():
			if q.mode != ParMode.EXPRESSION:
				continue
			e = q.expr
			if '.par.' not in e and '.val(parent(' not in e:
				continue
			e2 = legacy.sub(lambda m: 'parent().par.%s.eval()' % m.group(1), e)
			e2 = viaval.sub(lambda m: 'parent(%s).par.%s.eval()' % (m.group(1), m.group(2)), e2)
			e2 = plain.sub(lambda m: ("parent(%s).op('audiomod').module.val(parent(%s), '%s')" % (m.group(1), m.group(1), m.group(2)))
						   if m.group(2) in act else m.group(0), e2)
			n += e2.count('.val(parent(')
			if e2 != e:
				q.expr = e2
	return n


def on_par(par):
	"""Desde am_param_exec."""
	comp = par.owner
	n = par.name
	if n[:1] == 'M' and n.endswith('target'):
		mod_ranges(comp, int(n[1:-6]), reset=True)
	if n[:1] == 'M' and (n.endswith('target') or n.endswith('src')):
		state(comp).pop('modcache', None)
		route(comp)
	if n in ('Audio', 'Audioctrl', 'Audiosource'):
		state(comp).pop('ctrl', None)


# =====================================================================================================
# install(comp, cfg): páginas Audio y Modulate + red am_* (lo llama el build del módulo)
#   cfg = {'input': 'in2', 'targets': [(key, label, par)...], 'defaults': [key × SLOTS],
#          'audio_extra': [pars del módulo en la página Audio, tras Hit Level], 'pos': (x, y),
#          'legacy_ops': [OPs del bloque de audio anterior], 'legacy_level': [(par viejo, target key, 'add' | 'mul' | 'fade')],
#          'legacy_slots': [{'key', 'src', 'min', 'max', 'every'}] (bloques fijos de Modulate), 'legacy_pars': {par: valor},
#          'legacy_chop': nombre del par OP 'Audio CHOP' de la versión anterior,
#          'modulate': False = solo la página Audio y la red am_* (módulos de solo golpes: targets puede ir vacío)}
# =====================================================================================================
def _warn(msg):
	print('audiomod: AVISO, ' + msg)


def _get(page, name, kind, label):
	"""Crea el par si falta (o si es de otro tipo) y le pone el label; conserva el valor si ya existía."""
	comp = page.owner
	p = getattr(comp.par, name, None)
	if p is not None and p.style != kind:
		try:
			p.destroy()
		except Exception as e:
			_warn('%s: %s' % (name, e))
		p = None
	new = p is None
	if new:
		f = {'Float': page.appendFloat, 'Int': page.appendInt, 'Toggle': page.appendToggle, 'Menu': page.appendMenu,
			 'StrMenu': page.appendStrMenu, 'Str': page.appendStr, 'Pulse': page.appendPulse}[kind]
		p = f(name, label=label)[0]
	p.label = label
	return p, new


def _num(page, name, label, default, lo, hi, clamp=(True, True), kind='Float'):
	p, new = _get(page, name, kind, label)
	p.normMin, p.normMax = lo, hi
	p.clampMin, p.clampMax = clamp
	if clamp[0]:
		p.min = lo
	if clamp[1]:
		p.max = hi
	p.default = default
	if new:
		p.val = default
	return p


def _menu(page, name, label, names, labels, default):
	p, new = _get(page, name, 'Menu', label)
	old = str(p.eval()) if not new else None
	p.menuNames, p.menuLabels = names, labels
	p.default = default
	if new or old not in names:
		p.val = default
	else:
		p.val = old
	return p


def _toggle(page, name, label, default):
	p, new = _get(page, name, 'Toggle', label)
	p.default = default
	if new:
		p.val = default
	return p


def _readonly(page, name, label, kind='Float'):
	p, new = _get(page, name, kind, label)
	p.readOnly = True
	return p


def _page(comp, name):
	for pg in comp.customPages:
		if pg.name == name:
			return pg
	return comp.appendCustomPage(name)


def _make(comp, optype, name, x, y):
	o = comp.op(name)
	if o is not None and o.OPType != optype.__name__:
		o.destroy()
		o = None
	if o is None:
		o = comp.create(optype, name)
	o.nodeX, o.nodeY = x, y
	o.viewer = False                                # con el visor abierto en el editor, cocinaría cada frame
	return o


def _connect(dst, idx, src):
	ic = dst.inputConnectors[idx]
	if ic.connections and ic.connections[0].owner != src:
		ic.disconnect()
	if not ic.connections:
		ic.connect(src)


def _set(o, name, v):
	p = getattr(o.par, name, None)
	if p is None:
		_warn('%s no tiene par %s' % (o.path, name))
		return
	p.val = v


def _expr(o, name, e):
	p = getattr(o.par, name, None)
	if p is None:
		_warn('%s no tiene par %s' % (o.path, name))
		return
	p.expr = e
	p.mode = ParMode.EXPRESSION


def _when(comp, names, e):
	for n in names:
		p = getattr(comp.par, n, None)
		if p is not None:
			p.enableExpr = e


CB = """def onOffToOn(channel, sampleIndex, val, prev):
	op('audiomod').module.on_hit(parent())
	return

def whileOn(channel, sampleIndex, val, prev):
	return

def onOnToOff(channel, sampleIndex, val, prev):
	return

def whileOff(channel, sampleIndex, val, prev):
	return

def onValueChange(channel, sampleIndex, val, prev):
	return
"""

PE = """def onValueChange(par, prev):
	op('audiomod').module.on_par(par)
	return

def onPulse(par):
	return
"""


NO_PAGES = ('Audio', 'Modulate', 'About', 'Tempo', 'Output', 'Presets', 'Looks', 'View')
NO_PARS = ('Bpm', 'Seed', 'Bypass', 'Version')
_RXR = []


def _rx_reads():
	"""Nombres de par leídos en el código Python de un DAT (comp.par.X / p.X / par['X'])."""
	if not _RXR:
		_RXR.append(re.compile("[.]par[.]([A-Z][a-z0-9]*)"))
		_RXR.append(re.compile("par[[]['" + chr(34) + "]([A-Z][a-z0-9]*)['" + chr(34) + "][]]"))
		_RXR.append(re.compile("(?<![A-Za-z0-9_])p[.]([A-Z][a-z0-9]*)[.]eval"))
	return _RXR


def foreign_reads(comp, skip=()):
	"""Pars que lee el Python de otros DATs del módulo (callbacks de Script OPs, motores insertados…): Modulate no los
	alcanza (route solo reescribe expresiones; val solo lo llama el util), así que no se ofrecen como destino."""
	out = set()
	for d in comp.findChildren(type=DAT, depth=None):
		n = d.name
		if n in ('util', 'audiomod', 'libclock') or n in skip or n.startswith(('build', 'diag')) or d.family != 'DAT':
			continue
		try:
			t = d.text
		except Exception:
			continue
		if '.par' not in t and 'p.' not in t:
			continue
		for rx in _rx_reads():
			out.update(rx.findall(t))
	return out


def auto_targets(comp, c):
	"""Todos los Float del módulo (y los Int de c['int_ok']) de sus páginas de contenido, en el orden del panel, con la
	página delante en la etiqueta. Fuera: Audio / Modulate / Tempo / Output…, solo lectura, expresiones, Seed / BPM y
	lo que lee Python fuera del util."""
	no_pages = set(NO_PAGES) | set(c.get('no_pages', ()))
	no_pars = set(NO_PARS) | set(c.get('no_pars', ())) | foreign_reads(comp, tuple(c.get('val_dats', ())))
	ints = set(c.get('int_ok', ()))
	out = []
	for pg in comp.customPages:
		if pg.name in no_pages:
			continue
		for q in pg.pars:
			if q.readOnly or q.name in no_pars or q.mode != ParMode.CONSTANT:
				continue
			if q.style == 'Float' or (q.style == 'Int' and q.name in ints):
				lab = q.label
				if len(q.tuplet) > 1:            # Position X / Y / Z (o 1 / 2 si no es un vector)
					lab += ' ' + ('XYZW' if len(q.tuplet) <= 4 else '1234')[q.vecIndex]
				out.append((q.name.lower(), '%s · %s' % (pg.name, lab), q.name))
	return out


PV_MARK = '# ---- audiomod: pv por val ----'
PV_TXT = chr(10).join([PV_MARK, 'def pv(comp, name, default=None):', chr(9) + 'p = getattr(comp.par, name, None)',
					   chr(9) + 'return default if p is None else val(comp, name)', ''])
_RXD = []


def _rx_dyn():
	if not _RXD:
		e = re.escape
		_RXD.append(re.compile(e('getattr(') + '(?:p|comp[.]par), ([^(),]+?)' + e(').eval()')))
		_RXD.append(re.compile(e('comp.par[') + '([^][,]+?)' + e('].eval()')))
	return _RXD


def util_val(comp, names, dats=()):
	"""En el util (y en los DATs de c['val_dats'], p. ej. callbacks de Script OPs), las lecturas de un par modulable
	(comp.par.X.eval() / p.X.eval() / getattr / comp.par[X], dentro de funciones con comp) pasan por val(): así
	Modulate llega también a lo que se calcula en Python. En el util solo si tiene val; en los otros, por audiomod."""
	n = 0
	for dn in ('util',) + tuple(dats):
		u = comp.op(dn)
		if u is None:
			continue
		if dn == 'util':
			if 'def val(comp, name)' not in u.text:
				continue
			fn = 'val('
		else:
			fn = "op('audiomod').module.val("
		t = u.text
		parts = t.split(chr(10) + 'def ')
		for k in range(1, len(parts)):
			head = parts[k].split(chr(10), 1)[0]
			if '(comp' not in head or head.startswith('val('):
				continue
			body = parts[k]
			for nm in names:
				for pre in ('comp.par.', 'p.'):
					a = pre + nm + '.eval()'
					if a in body:
						c = body.count(a)
						rep_ = fn + "comp, '%s')" % nm
						if pre == 'p.':          # solo el p del par: (?<![A-Za-z0-9_.])
							body = re.sub('(?<![A-Za-z0-9_.])' + re.escape(a), lambda m, r=rep_: r, body)
						else:
							body = body.replace(a, rep_)
						n += c
			# nombres calculados: getattr(p, X).eval() / getattr(comp.par, X).eval() / comp.par[X].eval()
			for rx in _rx_dyn():
				body, c = rx.subn(lambda m: fn + 'comp, %s)' % m.group(1), body)
				n += c
			parts[k] = body
		t2 = (chr(10) + 'def ').join(parts)
		# pv(comp, name, default) de los módulos que leen por nombre (gradientGEN): por val si existe el par
		if dn == 'util' and 'def pv(comp, name' in t2 and PV_MARK not in t2:
			t2 = t2.rstrip() + chr(10) * 3 + PV_TXT
		if t2 != t:
			u.text = t2
	return n


def relink(comp):
	"""Para los builds que se ejecutan después de install y reescriben el util o un DAT de val_dats (o añaden
	expresiones): vuelve a pasar sus lecturas por val() y a enrutar las expresiones."""
	cf = cfg(comp)
	n = 0
	if cf.get('auto') == '1':
		n = util_val(comp, [x[2] for x in targets(comp)], tuple(cf.get('val_dats', '').split()))
	return n, route(comp)


def install(comp, c):
	inp = c.get('input', 'in2')
	MOD = c.get('modulate', True)
	tl = list(c.get('targets', [])) if MOD else []
	if MOD and c.get('auto_targets'):            # la lista elegida primero; después, todos los demás números del panel
		have = set(x[2] for x in tl)
		tl += [x for x in auto_targets(comp, c) if x[2] not in have]
		lab = []                         # con la página delante también en los elegidos (la lista es larga)
		for key, l, pn in tl:
			q = getattr(comp.par, pn, None)
			pgn = q.page.name if q is not None and q.page is not None else ''
			lab.append((key, l if ' · ' in l or not pgn else '%s · %s' % (pgn, l), pn))
		tl = lab
	keys = [x[0] for x in tl]
	k2p = {x[0]: x[2] for x in tl}
	for key, lab, pn in tl:
		assert key == pn.lower(), 'audiomod: la key de %s debe ser %s' % (pn, pn.lower())
	ct = _make(comp, tableDAT, 'am_cfg', c.get('pos', (0, -800))[0] + 700, c.get('pos', (0, -800))[1] + 200)
	ct.clear()
	ct.appendRow(['input', inp])
	ct.appendRow(['auto', '1' if (MOD and c.get('auto_targets')) else '0'])
	ct.appendRow(['val_dats', ' '.join(c.get('val_dats', ()))])
	comp.unstore('am_cfg')
	state(comp).clear()
	P = comp.par

	# ---- 1. lo que hay que convertir, leído antes de tocar menús ----
	ab = getattr(P, 'Audioband', None)
	old_band = 'low' if (ab is not None and ab.eval() == 'kick') else 'full'
	old_src = {}
	for i in range(1, SLOTS + 1):
		q = getattr(P, 'M%dsrc' % i, None)
		if q is not None:
			old_src[i] = q.eval()
	old_chop = None                       # par OP 'Audio CHOP' de los módulos sin entrada de audio (patternGEN, liquid*)
	q = getattr(P, c.get('legacy_chop', ''), None) if c.get('legacy_chop') else None
	if q is not None:
		try:
			old_chop = q.eval()
		except Exception:
			old_chop = None
		q.destroy()
	legacy = []
	for old, key, how in c.get('legacy_level', []):
		q = getattr(P, old, None)
		if q is not None and q.mode == ParMode.CONSTANT and q.eval() and key in k2p:
			legacy.append((old, key, how, q.eval()))

	# ---- 2. página Audio ----
	pg = _page(comp, 'Audio')
	_toggle(pg, 'Audio', 'Enable', False)
	_menu(pg, 'Audiosource', 'Source', ['input', 'ctrl'], ['Input (%s)' % inp, 'audioCTRL (no cable)'], 'input')
	p, new = _get(pg, 'Audioctrl', 'StrMenu', 'audioCTRL (empty = first found)')
	if new:
		p.val = ''
	p.default = ''
	p.menuSource = "me.op('audiomod').module.ctrl_menu(me)"
	_menu(pg, 'Audioinput', 'Input Type', ['auto', 'level', 'raw'], ['Auto', 'Level (0-1)', 'Raw Audio'], 'auto')
	p, new = _get(pg, 'Audiochan', 'Str', 'Channel (empty = all / level)')
	p.default = ''
	_num(pg, 'Lowsplit', 'Low / Mid Split (Hz)', 200.0, 40.0, 1000.0, (True, False))
	_num(pg, 'Highsplit', 'Mid / High Split (Hz)', 2500.0, 500.0, 12000.0, (True, False))
	_num(pg, 'Audiogain', 'Gain (raw)', 2.0, 0.0, 20.0, (True, False))
	_num(pg, 'Lowtrim', 'Low Trim', 1.0, 0.0, 4.0, (True, False))
	_num(pg, 'Midtrim', 'Mid Trim', 1.0, 0.0, 4.0, (True, False))
	_num(pg, 'Hightrim', 'High Trim', 1.0, 0.0, 4.0, (True, False))
	_num(pg, 'Audiogate', 'Gate', 0.02, 0.0, 0.5)
	_num(pg, 'Audiolag', 'Smooth (s)', 0.08, 0.0, 1.0, (True, False))
	hb = _menu(pg, 'Hitband', 'Hit Band', list(BANDS), list(BAND_LABELS), 'low')
	if ab is not None:
		hb.val = old_band
	_num(pg, 'Hitlevel', 'Hit Level', 0.5, 0.0, 1.0)
	for k, b in enumerate(BAND_LABELS):
		_readonly(pg, 'Level' + BANDS[k], 'Level %s' % b)
	_readonly(pg, 'Hits', 'Hits', 'Int')
	for n in ('Audioband', 'Audiolevel'):
		q = getattr(P, n, None)
		if q is not None:
			q.destroy()
	extra = [n for n in c.get('audio_extra', []) if getattr(P, n, None) is not None]
	order = ['Audio', 'Audiosource', 'Audioctrl', 'Audioinput', 'Audiochan', 'Lowsplit', 'Highsplit', 'Audiogain',
			 'Lowtrim', 'Midtrim', 'Hightrim', 'Audiogate', 'Audiolag', 'Hitband', 'Hitlevel'] + extra + [
			'Levellow', 'Levelmid', 'Levelhigh', 'Levelfull', 'Hits']
	try:
		pg.sort(*order)
	except Exception as e:
		_warn('orden de Audio: %s' % e)
	for n in order:
		getattr(P, n).startSection = n in ('Audiosource', 'Lowsplit', 'Lowtrim', 'Hitband', 'Levellow') or bool(
			extra and n == extra[0])
	on = 'me.par.Audio'
	_when(comp, ['Audiosource', 'Lowtrim', 'Midtrim', 'Hightrim', 'Audiogate', 'Audiolag', 'Hitband', 'Hitlevel'], on)
	_when(comp, ['Audioctrl'], on + " and me.par.Audiosource == 'ctrl'")
	_when(comp, ['Audioinput', 'Audiochan'], on + " and me.par.Audiosource == 'input'")
	_when(comp, ['Lowsplit', 'Highsplit', 'Audiogain'], on + " and me.par.Audiosource == 'input' and me.par.Audioinput != 'level'")
	for k, b in enumerate(BANDS):
		q = getattr(P, 'Level' + b)
		q.expr = "me.op('am_level')['%s']" % b
		q.mode = ParMode.EXPRESSION

	# ---- 3. página Modulate ----
	if MOD:
		_modulate_page(comp, c, tl, keys, k2p)
	elif c.get('legacy_level') or c.get('legacy_slots'):
		_warn('modulate False: legacy_level / legacy_slots no se convierten')
	return _install_rest(comp, c, inp, tl, keys, k2p, legacy, old_src, old_band, old_chop, MOD)


def _modulate_page(comp, c, tl, keys, k2p):
	P = comp.par
	pg = _page(comp, 'Modulate')
	defs = list(c.get('defaults', [])) + keys * SLOTS
	order = []
	for i in range(1, SLOTS + 1):
		k = 'M%d' % i
		t = _menu(pg, k + 'target', 'Mod %d Target' % i, keys, [x[1] for x in tl], defs[i - 1])
		t.startSection = i > 1
		_menu(pg, k + 'src', 'Mod %d Source' % i, SRC[0], SRC[1], 'off')
		base = getattr(P, k2p[t.eval()])
		_num(pg, k + 'min', 'Mod %d Min' % i, base.normMin, base.normMin, base.normMax, (False, False))
		_num(pg, k + 'max', 'Mod %d Max' % i, base.normMax, base.normMin, base.normMax, (False, False))
		_menu(pg, k + 'every', 'Mod %d Every (beats)' % i, EV[0], EV[1], '1')
		_num(pg, k + 'steps', 'Mod %d Steps (0 = smooth)' % i, 0, 0, 16, (True, False), kind='Int')
		_when(comp, [k + 'min', k + 'max', k + 'steps'], "me.par.%ssrc != 'off'" % k)
		_when(comp, [k + 'every'], "me.par.%ssrc in ('pulse', 'random', 'lfo', 'ramp')" % k)
		order += [k + s for s in ('target', 'src', 'min', 'max', 'every', 'steps')]
	q = _menu(pg, 'Modtrigger', 'Pulse / Random Trigger', ['beat', 'hit'], ['Beats', 'Audio Hit'], 'beat')
	q.startSection = True
	_num(pg, 'Moddecay', 'Pulse Decay (of interval)', 1.0, 0.05, 1.0)
	_num(pg, 'Modglide', 'Random Glide (of interval)', 0.0, 0.0, 1.0)
	try:
		pg.sort(*(order + ['Modtrigger', 'Moddecay', 'Modglide']))
	except Exception as e:
		_warn('orden de Modulate: %s' % e)


def _install_rest(comp, c, inp, tl, keys, k2p, legacy, old_src, old_band, old_chop, MOD):
	P = comp.par
	# ---- 4. conversiones: Audio Level (1 banda) → la banda que usaba; Level → X viejos → slots libres ----
	for i, v in old_src.items():
		if v == 'level':
			P['M%dsrc' % i].val = old_band
			print('audiomod: Mod %d Audio Level → Audio %s' % (i, old_band.capitalize()))
	# bloques fijos de Modulate de versiones anteriores (particleGEN 2.1, shape3D 1.1, terrain3D): cada uno a un slot
	for d in (c.get('legacy_slots', []) if MOD else []):
		if d.get('src', 'off') == 'off' or d.get('key') not in k2p:
			continue
		free = [i for i in range(1, SLOTS + 1) if P['M%dsrc' % i].eval() == 'off']
		if not free:
			print('audiomod: AVISO, el Modulate de %s no se convierte: no quedan slots libres' % k2p[d['key']])
			continue
		i = free[0]
		src = old_band if d['src'] == 'level' else d['src']
		P['M%dtarget' % i].val = d['key']
		P['M%dsrc' % i].val = src
		P['M%dmin' % i].val = d.get('min', 0.0)
		P['M%dmax' % i].val = d.get('max', 1.0)
		if str(d.get('every')) in EV[0]:
			P['M%devery' % i].val = str(d['every'])
		print('audiomod: Modulate de %s → Mod %d (%s, %g → %g)' % (k2p[d['key']], i, src, d.get('min', 0.0), d.get('max', 1.0)))
	for old, key, how, k in (legacy if MOD else []):
		free = [i for i in range(1, SLOTS + 1) if P['M%dsrc' % i].eval() == 'off']
		pn = k2p[key]
		if any(P['M%dtarget' % i].eval() == key and P['M%dsrc' % i].eval() != 'off' for i in range(1, SLOTS + 1)):
			print('audiomod: AVISO, %s = %g no se convierte: %s ya lo lleva un slot' % (old, k, pn))
		elif not free:
			print('audiomod: AVISO, %s = %g no se convierte: no quedan slots libres' % (old, k))
		else:
			i = free[0]
			b = P[pn].eval()
			P['M%dtarget' % i].val = key
			P['M%dsrc' % i].val = old_band
			if how == 'fade':                       # Level → Opacity: silencio = base × (1 − k), nivel 1 = base
				P['M%dmin' % i].val = b * (1.0 - k)
				P['M%dmax' % i].val = b
			else:
				P['M%dmin' % i].val = b
				P['M%dmax' % i].val = b + k if how == 'add' else b * (1.0 + k)
			print('audiomod: %s %g → Mod %d (%s, Audio %s, %g → %g)' % (old, k, i, pn, old_band.capitalize(), P['M%dmin' % i].eval(), P['M%dmax' % i].eval()))
		q = getattr(P, old, None)
		if q is not None:
			q.destroy()
	for old, key, how in c.get('legacy_level', []):
		q = getattr(P, old, None)
		if q is not None:
			q.destroy()
	if old_chop is not None:              # apuntaba a un audioCTRL (o a algo dentro): Source = audioCTRL con ese nombre
		o, ctrl = old_chop, None
		while o is not None and ctrl is None:
			ctrl = o if (o.isCOMP and _is_ctrl(o)) else None
			o = o.parent()
		if ctrl is not None:
			P.Audiosource.val = 'ctrl'
			P.Audioctrl.val = ctrl_name(comp, ctrl)
			print('audiomod: Audio CHOP (%s) → Source = audioCTRL (%s)' % (old_chop.path, P.Audioctrl.eval()))
		else:
			print('audiomod: AVISO, Audio CHOP (%s): ahora el audio entra por %s (conectar el cable)' % (old_chop.path, inp))
	for n, v in c.get('legacy_pars', {}).items():
		q = getattr(P, n, None)
		if q is not None:
			q.val = v

	# ---- 5. red ----
	for n in c.get('legacy_ops', []):
		o = comp.op(n)
		if o is not None:
			o.destroy()
	x0, y0 = c.get('pos', (0, -800))
	i_in = comp.op(inp)
	if i_in is None:
		i_in = _make(comp, inCHOP, inp, x0, y0)
		i_in.par.label = 'audio'
	sel = _make(comp, selectCHOP, 'am_select', x0 + 175, y0)
	_connect(sel, 0, i_in)
	_expr(sel, 'channames', "parent().par.Audiochan.eval().strip() or '*'")
	mono = _make(comp, mathCHOP, 'am_mono', x0 + 350, y0)
	_connect(mono, 0, sel)
	_set(mono, 'chanop', 'avg')
	flt = []
	for j, (nm, kind, cut, src) in enumerate((('am_low', 'lowpass', 'Lowsplit', mono),
											   ('am_midhp', 'highpass', 'Lowsplit', mono),
											   ('am_high', 'highpass', 'Highsplit', mono))):
		f = _make(comp, audiofilterCHOP, nm, x0 + 525, y0 + 100 - 100 * j)
		_connect(f, 0, src)
		_set(f, 'filter', kind)
		_set(f, 'units', 'frequency')
		_expr(f, 'cutofffrequency', 'parent().par.%s' % cut)
		_set(f, 'rolloff', 24)
		flt.append(f)
	mid = _make(comp, audiofilterCHOP, 'am_mid', x0 + 700, y0)
	_connect(mid, 0, flt[1])
	_set(mid, 'filter', 'lowpass')
	_set(mid, 'units', 'frequency')
	_expr(mid, 'cutofffrequency', 'parent().par.Highsplit')
	_set(mid, 'rolloff', 24)
	mg = _make(comp, mergeCHOP, 'am_merge', x0 + 875, y0)
	for j, src in enumerate((flt[0], mid, flt[2], mono)):
		_connect(mg, j, src)
	_set(mg, 'duplicate', 'unique')
	rms = _make(comp, analyzeCHOP, 'am_rms', x0 + 1050, y0)
	_connect(rms, 0, mg)
	_set(rms, 'function', 'rmspower')
	lv = _make(comp, constantCHOP, 'am_levels', x0, y0 + 200)
	for k, b in enumerate(BANDS):
		_set(lv, 'const%dname' % k, b)
		_expr(lv, 'const%dvalue' % k, "op('audiomod').module.gated(parent(), %d)" % k)
	lg = _make(comp, lagCHOP, 'am_lag', x0 + 175, y0 + 200)
	_connect(lg, 0, lv)
	_set(lg, 'lagunit', 'seconds')
	_expr(lg, 'lag1', 'parent().par.Audiolag')
	_expr(lg, 'lag2', 'parent().par.Audiolag')
	nl = _make(comp, nullCHOP, 'am_level', x0 + 350, y0 + 200)
	_connect(nl, 0, lg)
	hi_ = _make(comp, constantCHOP, 'am_hitin', x0, y0 + 350)
	_set(hi_, 'const0name', 'hit')
	_expr(hi_, 'const0value', "op('audiomod').module.hit_in(parent())")
	hl = _make(comp, logicCHOP, 'am_hitlogic', x0 + 175, y0 + 350)
	_connect(hl, 0, hi_)
	_set(hl, 'convert', 'pos')
	nh = _make(comp, nullCHOP, 'am_hitnull', x0 + 350, y0 + 350)
	_connect(nh, 0, hl)
	_expr(nh, 'cooktype', "'always' if parent().par.Audio else 'selective'")   # el CHOP Execute no tira de su CHOP
	eh = _make(comp, chopexecuteDAT, 'am_exec_hit', x0 + 525, y0 + 350)
	eh.text = CB
	_set(eh, 'chop', 'am_hitnull')
	_set(eh, 'offtoon', True)
	_set(eh, 'valuechange', False)
	ht = _make(comp, constantCHOP, 'hit', x0 + 700, y0 + 350)     # nº de golpes (lo escribe on_hit)
	_set(ht, 'const0name', 'n')
	pe = _make(comp, parameterexecuteDAT, 'am_param_exec', x0 + 525, y0 + 200)
	pe.text = PE
	_set(pe, 'op', '..')
	_set(pe, 'pars', ' '.join(['M%d%s' % (i, s) for i in range(1, SLOTS + 1) for s in ('target', 'src') if MOD] +
						   ['Audio', 'Audioctrl', 'Audiosource']))
	_set(pe, 'valuechange', True)
	_set(pe, 'onpulse', False)

	# ---- 6. los pars que puede llevar Modulate se atenúan cuando un slot los lleva ----
	for key, lab, pn in tl:
		q = P[pn]
		e = _unmod(q.enableExpr or '')
		m = "not me.op('audiomod').module.modded(me, '%s')" % pn
		q.enableExpr = '(%s) and %s' % (e, m) if e else m
	# Modulate justo después de Audio y About al final (el resto de páginas, en su orden)
	names = [x.name for x in comp.customPages if x.name not in ('Modulate', 'About')]
	k = names.index('Audio') + 1 if 'Audio' in names else len(names)
	has_mod = 'Modulate' in [x.name for x in comp.customPages]
	names = names[:k] + (['Modulate'] if has_mod else []) + names[k:] + (['About'] if 'About' in [x.name for x in comp.customPages] else [])
	try:
		comp.sortCustomPages(*names)
	except Exception as e:
		_warn('orden de páginas: %s' % e)
	if MOD:
		mod_ranges(comp)
	nv = util_val(comp, [x[2] for x in tl], tuple(c.get('val_dats', ()))) if (MOD and c.get('auto_targets')) else 0
	n = route(comp)
	pe.cook(force=True)
	if nv:
		print('audiomod: %d lecturas del util por val()' % nv)
	if MOD:
		print('audiomod %s: Audio + Modulate (%d slots, %d destinos), %d expresiones por val' % (VERSION, SLOTS, len(tl), n))
	else:
		print('audiomod %s: solo Audio (sin Modulate)' % VERSION)
	return n


def _unmod(e):
	"""Quita el 'not …modded(me, X)' que añadió una instalación anterior (o el util de decayFX 1.1): el resto es el
	enableExpr propio del par (que se envolvió entre paréntesis)."""
	for mod in ('audiomod', 'util'):
		tag = "not me.op('%s').module.modded(me, '" % mod
		if tag in e:
			e = e[:e.index(tag)].rstrip()
			if e.endswith(' and'):
				e = e[:-4].rstrip()
				if e.startswith('(') and e.endswith(')'):
					e = e[1:-1]
			return e.strip()
	return e
'''
amd = make(textDAT, 'audiomod', -250, 1450)
amd.par.language = 'python'
amd.text = AUDIOMOD
am = amd.module
MOD_T = [('pass', 'Pass', 'Pass'), ('passslip', 'Pass Slip', 'Passslip'), ('misreg', 'Misregistration', 'Misreg'),
		 ('misrot', 'Misregistration Rotation', 'Misrot'), ('rough', 'Edge Roughness', 'Rough'),
		 ('erosion', 'Edge Erosion', 'Erosion'), ('bleed', 'Ink Bleed', 'Bleed'), ('inktexture', 'Ink Texture', 'Inktexture'),
		 ('softamount', 'Softness Amount', 'Softamount'), ('halftone', 'Screen Cell', 'Halftone'),
		 ('banding', 'Drum Banding', 'Banding'), ('ghost', 'Ghosting', 'Ghost'), ('specks', 'Unprinted Specks', 'Specks'),
		 ('strayink', 'Stray Ink Specks', 'Strayink'), ('drift', 'Registration Drift', 'Drift'),
		 ('paperalpha', 'Paper Opacity', 'Paperalpha'), ('papertexture', 'Paper Texture', 'Papertexture'),
		 ('fade', 'Fade', 'Fade'), ('contrast', 'Contrast', 'Contrast'), ('saturation', 'Saturation', 'Saturation'),
		 ('tintamount', 'Tint Amount', 'Tintamount'), ('drywet', 'Dry/Wet', 'Drywet')]
MOD_DEF = ['misreg', 'ghost', 'banding', 'pass', 'bleed', 'specks']

pg = comp.appendCustomPage('FX')
num(pg, 'Drywet', 'Dry/Wet', 1.0, 0.0, 1.0, (True, True))
toggle(pg, 'Bypass', 'Bypass', False)

# valores de analogFX 1.1 si se reconstruye sobre una copia suya: Ink N Opaque → Ink N Mode
for k in range(1, NINK + 1):
	old = saved.pop('Ink%dopaque' % k, None)
	if old is not None and 'Ink%dmode' % k not in saved:
		saved['Ink%dmode' % k] = (ParMode.CONSTANT, None, 'opaque' if old[2] else 'multiply')
restore(saved)
print('build1: parámetros OK')

# ---------------------------------------------------------------------------
# 2. util: tempo, Reroll, audio, tabla de tintas, swatches y looks
# ---------------------------------------------------------------------------
P = 'parent().par.'

UTIL = '''# util: tempo, Reroll del fuera de registro, audio, datos de las tintas, swatches y looks.
# Python en expresiones de uniforms (unas pocas funciones por frame) y al cambiar un par de las tintas.
import json
import os
import re

NINK = 6
SRC = ['dark', 'mid', 'light', 'red', 'green', 'blue', 'cyan', 'magenta', 'yellow', 'reds', 'yellows', 'greens', 'cyans', 'blues', 'magentas', 'key']
SCREENS = ['dots', 'lines', 'cross', 'grain']
MODES = ['multiply', 'opaque', 'add']
HEX = {
	'black': '#000000', 'burgundy': '#914E72', 'blue': '#0078BF', 'green': '#00A95C', 'medium_blue': '#3255A4',
	'bright_red': '#F15060', 'federal_blue': '#3D5588', 'purple': '#765BA7', 'teal': '#00838A',
	'hunter_green': '#407060', 'red': '#FF665E', 'brown': '#925F52', 'yellow': '#FFE800', 'sunflower': '#FFB511',
	'orange': '#FF6C2F', 'fluorescent_pink': '#FF48B0', 'light_gray': '#88898A', 'mint': '#82D8D5',
	'cornflower': '#62A8E5', 'cyan': '#00AEEF', 'magenta': '#EC008C',
}
PAPERS = {'plain': ('#F6F4EE', 0.15, 1.0), 'cream': ('#F4EFE3', 0.3, 1.0), 'recycled': ('#E9E3D3', 0.55, 1.0),
		  'kraft': ('#B9946A', 0.5, 1.0), 'newsprint': ('#D9D4C3', 0.6, 1.0), 'black': ('#0B0B0B', 0.0, 1.0),
		  'transparent': ('#F6F4EE', 0.0, 0.0)}
LOOK_LABELS = [('riso2', 'Riso: Pink + Blue'), ('riso3', 'Riso: 3 inks'), ('cmyk', 'CMYK offset'),
			   ('poster', 'Screen-print poster'), ('newspaper', 'Newspaper'), ('neon', 'Neon on black (add)')]
# páginas cuyo contenido define un look propio (sin Pass, swatches ni menús de carga)
LOOK_PAGES = ('Print', 'Inks', 'Screen', 'Defects', 'Paper', 'Tone')
LOOK_SKIP = ('Look', 'Pass', 'Passslip', 'Paperpick')
# looks: nº de tintas, tintas (swatch, fuente, densidad, modo, trama, ángulo, rango), ajustes globales y defectos
LOOKS = {
	'riso2': dict(count=2, paper='#F4EFE3', halftone=1.3, screentype='grain', hard=1.5, erosion=0.4, texture=0.3, misreg=4.0, band=0.2, specks=0.15,
				  inks=[('fluorescent_pink', 'mid', 0.9, 'multiply', 'global', None, (0.0, 1.0)),
						('blue', 'dark', 1.0, 'multiply', 'global', None, (0.0, 1.0))]),
	'riso3': dict(count=3, paper='#F4EFE3', halftone=1.3, screentype='grain', hard=1.5, erosion=0.4, texture=0.3, misreg=4.0, band=0.2, specks=0.15,
				  inks=[('teal', 'dark', 1.0, 'multiply', 'global', None, (0.0, 0.55)),
						('fluorescent_pink', 'mid', 0.9, 'multiply', 'global', None, (0.0, 1.0)),
						('sunflower', 'yellows', 0.9, 'multiply', 'global', None, (0.0, 1.0))]),
	'cmyk': dict(count=4, paper='#F7F5EE', halftone=6.0, screentype='dots', hard=1.2, erosion=0.1, texture=0.1, misreg=2.0,
				 inks=[('black', 'dark', 0.55, 'multiply', 'global', 45.0, (0.0, 0.5)),
					   ('cyan', 'cyan', 0.9, 'multiply', 'global', 15.0, (0.0, 1.0)),
					   ('magenta', 'magenta', 0.9, 'multiply', 'global', 75.0, (0.0, 1.0)),
					   ('yellow', 'yellow', 0.9, 'multiply', 'global', 0.0, (0.0, 1.0))]),
	'poster': dict(count=3, paper='#F2E8D5', halftone=0.0, screentype='dots', hard=3.0, erosion=0.3, texture=0.3, misreg=5.0, band=0.12, specks=0.1,
				   inks=[('black', 'dark', 1.0, 'opaque', 'none', None, (0.0, 0.3)),
						 ('orange', 'mid', 1.0, 'opaque', 'none', None, (0.2, 0.75)),
						 ('teal', 'light', 1.0, 'opaque', 'none', None, (0.4, 1.0))]),
	'newspaper': dict(count=2, paper='#D9D4C3', halftone=4.5, screentype='dots', hard=1.3, erosion=0.2, texture=0.2, misreg=1.5,
					  inks=[('black', 'dark', 1.0, 'multiply', 'global', 45.0, (0.0, 0.85)),
							('light_gray', 'mid', 0.8, 'multiply', 'global', 15.0, (0.0, 1.0))]),
	'neon': dict(count=3, paper='#000000', halftone=0.0, screentype='dots', hard=1.0, erosion=0.1, texture=0.0, misreg=3.0,
				 inks=[('fluorescent_pink', 'reds', 1.0, 'add', 'global', None, (0.0, 1.0)),
					   ('cyan', 'blues', 1.0, 'add', 'global', None, (0.0, 1.0)),
					   ('yellow', 'greens', 1.0, 'add', 'global', None, (0.0, 1.0))]),
}


def rgb01(h):
	h = h.lstrip('#')
	return [int(h[i:i + 2], 16) / 255.0 for i in (0, 2, 4)]


def tempo(comp):
	p = comp.par
	mode = p.Sync.eval()
	if mode == 'manual':
		return max(p.Bpm.eval(), 1.0)
	if mode == 'free':
		return 60.0
	t = op('/local/time')
	try:
		return float(t.par.tempo.eval())
	except Exception:
		return 120.0


def rate(comp):
	return tempo(comp) / 60.0


def beats(comp):
	n = comp.op('null_beats')
	return float(n[0].eval()) if n is not None and n.numChans else 0.0


def resync(comp):
	lc = comp.op('libclock')
	if comp.par.Sync.eval() == 'timeline' and lc is not None:
		lc.module.resync()
	else:
		comp.op('beat_speed').par.resetpulse.pulse()


def am(comp):
	return comp.op('audiomod').module


def val(comp, name):
	"""El par tal cual, o su Modulate (lo resuelve audiomod)."""
	return am(comp).val(comp, name)


def hits(comp):
	return am(comp).hit_count(comp) if comp.par.Audio.eval() else 0


# ---- Reroll del fuera de registro ----
def mis_seed(comp):
	p = comp.par
	s = int(p.Misseed.eval())
	ev = float(p.Misevery.eval())
	if ev > 0:
		s += int(beats(comp) // ev) * 7
	if p.Misonhit.eval():
		s += hits(comp) * 13
	return s % 65536


# ---- datos de las tintas (ink_table → ink_chop → ink_tex) ----
def ink_rows(comp):
	"""Una fila por tinta: r g b dens | src mode screen angle(rad) | lo hi size · | keyr keyg keyb ·"""
	p = comp.par
	gt = SCREENS.index(p.Screentype.eval())
	rows = []
	for i in range(1, NINK + 1):
		g = lambda s: getattr(p, 'Ink%d%s' % (i, s))
		scr = g('screen').eval()
		si = gt if scr == 'global' else (-1 if scr == 'none' else SCREENS.index(scr))
		rows.append([g('r').eval(), g('g').eval(), g('b').eval(), g('dens').eval(),
					 SRC.index(g('src').eval()), MODES.index(g('mode').eval()), si, g('angle').eval() * 0.017453292519943295,
					 g('range1').eval(), g('range2').eval(), g('size').eval(), 0.0,
					 g('keyr').eval(), g('keyg').eval(), g('keyb').eval(), 0.0])
	return rows


def write_inks(comp):
	t = comp.op('ink_table')
	if t is None:
		return
	rows = ink_rows(comp)
	if t.numRows != NINK + 1:
		t.clear()
		t.appendRow(['r', 'g', 'b', 'dens', 'src', 'mode', 'screen', 'angle', 'lo', 'hi', 'size', 'x1', 'keyr', 'keyg', 'keyb', 'x2'])
		for _ in range(NINK):
			t.appendRow([0] * 16)
	for i, r in enumerate(rows):
		t.replaceRow(i + 1, [str(round(v, 6)) for v in r])


def apply_swatch(comp, i, name):
	if name == 'pick' or name not in HEX:
		return
	for s, v in zip('rgb', rgb01(HEX[name])):
		getattr(comp.par, 'Ink%d%s' % (i, s)).val = v
	getattr(comp.par, 'Ink%dswatch' % i).val = 'pick'


def pass_eff(comp):
	"""Pass (o su Modulate), recortado a 0..1."""
	return min(max(val(comp, 'Pass'), 0.0), 1.0)


def drift_t(comp):
	"""Tiempo del Registration Drift en beats × velocidad (0 con Drift = 0: sin dependencia del reloj)."""
	p = comp.par
	if val(comp, 'Drift') <= 0.0:
		return 0.0
	return (beats(comp) * p.Driftspeed.eval()) % 1000.0


def apply_paper(comp, name):
	if name not in PAPERS:
		return
	h, tex, alpha = PAPERS[name]
	for s, v in zip('rgb', rgb01(h)):
		getattr(comp.par, 'Paper' + s).val = v
	comp.par.Papertexture.val = tex
	comp.par.Paperalpha.val = alpha
	comp.par.Paperpick.val = 'pick'


def apply_look(comp, name):
	L = LOOKS.get(name)
	if L is None:
		return
	p = comp.par
	p.Printmode.val = 'inks'
	p.Inkcount.val = str(L['count'])
	p.Halftone.val = L['halftone']
	p.Screentype.val = L['screentype']
	p.Inkhard.val = L['hard']
	p.Erosion.val = L['erosion']
	p.Inktexture.val = L['texture']
	p.Misreg.val = L['misreg']
	for s, v in zip('rgb', rgb01(L['paper'])):
		getattr(p, 'Paper' + s).val = v
	p.Paperalpha.val = 1.0
	p.Papertexture.val = 0.0 if L['paper'] == '#000000' else 0.3
	p.Banding.val = L.get('band', 0.0)
	p.Specks.val = L.get('specks', 0.0)
	p.Ghost.val = L.get('ghost', 0.0)
	p.Strayink.val = L.get('stray', 0.0)
	angs = [15.0, 75.0, 0.0, 45.0, 30.0, 60.0]
	for i, (sw, src, dens, mode, scr, ang, rg) in enumerate(L['inks'], 1):
		for s, v in zip('rgb', rgb01(HEX[sw])):
			getattr(p, 'Ink%d%s' % (i, s)).val = v
		getattr(p, 'Ink%dsrc' % i).val = src
		getattr(p, 'Ink%ddens' % i).val = dens
		getattr(p, 'Ink%dmode' % i).val = mode
		getattr(p, 'Ink%dscreen' % i).val = scr
		getattr(p, 'Ink%dangle' % i).val = angs[i - 1] if ang is None else ang
		getattr(p, 'Ink%dsize' % i).val = 1.0
		getattr(p, 'Ink%drange1' % i).val = rg[0]
		getattr(p, 'Ink%drange2' % i).val = rg[1]
	p.Look.val = 'pick'


# ---- looks propios (.json en una carpeta, fuera del proyecto) ----
def looks_dir(comp):
	d = comp.par.Looksfolder.eval().strip()
	return d if d else os.path.join(os.path.expanduser('~'), 'Documents', 'printFX_looks')


def user_looks(comp):
	d = looks_dir(comp)
	if not os.path.isdir(d):
		return []
	return sorted(os.path.splitext(f)[0] for f in os.listdir(d) if f.lower().endswith('.json'))


def refresh_menu(comp):
	"""Look = los de fábrica y, detrás, los .json de la carpeta (token u_<nombre>)."""
	p = comp.par.Look
	cur = p.eval()
	us = user_looks(comp)
	names = ['pick'] + [n for n, _ in LOOK_LABELS] + ['u_' + s for s in us]
	labels = ['Load Look…'] + [l for _, l in LOOK_LABELS] + ['★ ' + s for s in us]
	p.menuNames, p.menuLabels = names, labels
	p.val = cur if cur in names else 'pick'
	return len(us)


def look_pars(comp):
	out = []
	for pg in comp.customPages:
		if pg.name in LOOK_PAGES:
			for q in pg.pars:
				if q.readOnly or q.style in ('Pulse', 'Momentary') or q.name in LOOK_SKIP or q.name.endswith('swatch'):
					continue
				out.append(q)
	return out


def save_look(comp):
	name = ''.join(ch for ch in comp.par.Lookname.eval() if ch.isalnum() or ch in ' -_').strip()
	if not name:
		comp.par.Lookinfo.val = 'Type a Look Name first'
		return
	d = looks_dir(comp)
	try:
		os.makedirs(d, exist_ok=True)
		path = os.path.join(d, name + '.json')
		existed = os.path.exists(path)
		data = {'module': 'printFX', 'version': 1, 'name': name,
				'pars': {q.name: q.eval() for q in look_pars(comp) if q.mode == ParMode.CONSTANT}}
		with open(path, 'w', encoding='utf-8') as f:
			json.dump(data, f, indent=1, ensure_ascii=False)
	except Exception as e:
		comp.par.Lookinfo.val = 'Save error: %s' % e
		return
	n = refresh_menu(comp)
	comp.par.Lookinfo.val = '%s %s (%d own looks)' % ('Overwrote' if existed else 'Saved', name, n)


def load_user_look(comp, stem):
	path = os.path.join(looks_dir(comp), stem + '.json')
	try:
		with open(path, 'r', encoding='utf-8') as f:
			data = json.load(f)
	except Exception as e:
		comp.par.Lookinfo.val = 'Load error: %s' % e
		return
	n = skipped = 0
	for k, v in data.get('pars', {}).items():
		q = getattr(comp.par, k, None)
		if q is None or q.readOnly or k in LOOK_SKIP:
			skipped += 1
			continue
		try:
			if q.isMenu and str(v) not in q.menuNames:
				skipped += 1
				continue
			q.val = v
			n += 1
		except Exception:
			skipped += 1
	comp.par.Look.val = 'pick'
	comp.par.Lookinfo.val = 'Loaded %s (%d values%s)' % (stem, n, (', %d skipped' % skipped) if skipped else '')


def open_looks(comp):
	d = looks_dir(comp)
	try:
		os.makedirs(d, exist_ok=True)
		os.startfile(d)
	except Exception as e:
		comp.par.Lookinfo.val = 'Cannot open the folder: %s' % e


def params_changed(comp, par):
	"""Desde el Parameter Execute: Look y Swatch se aplican; cualquier par de las tintas reescribe la tabla."""
	n = par.name
	v = par.eval()
	if n == 'Look':
		if v.startswith('u_'):
			load_user_look(comp, v[2:])
		else:
			apply_look(comp, v)
	elif n == 'Paperpick':
		apply_paper(comp, v)
	else:
		m = re.match(r'^Ink(\\d)swatch$', n)
		if m:
			apply_swatch(comp, int(m.group(1)), v)
	write_inks(comp)
'''
ut = make(textDAT, 'util', -600, 450)
ut.par.language = 'python'
ut.text = UTIL
U = "op('util').module."

# reloj común de la librería (Sync = Timeline): builds/_shared/libclock_module.py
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
lcd = make(textDAT, 'libclock', -400, 450)
lcd.par.language = 'python'
lcd.text = LIBCLOCK
br = make(constantCHOP, 'beat_rate', -600, 760)
setpar(br, 'const0name', 'rate')
setexpr(br, 'const0value', U + 'rate(parent())')
bs = make(speedCHOP, 'beat_speed', -425, 760)
connect(bs, 0, br)
bl = make(constantCHOP, 'beat_lib', -600, 860)
setpar(bl, 'const0name', 'rate')
setexpr(bl, 'const0value', "op('libclock').module.held(parent(), True)")
bw = make(switchCHOP, 'beat_src', -250, 760)
connect(bw, 0, bs)
connect(bw, 1, bl)
setexpr(bw, 'index', "1 if %sSync.eval() == 'timeline' else 0" % P)
nb = make(nullCHOP, 'null_beats', -75, 760)
connect(nb, 0, bw)

PE = '''def onValueChange(par, prev):
	op('util').module.params_changed(parent(), par)
	return

def onValuesChanged(changes):
	return

def onPulse(par):
	u = op('util').module
	if par.name == 'Resync':
		u.resync(parent())
	elif par.name == 'Savelook':
		u.save_look(parent())
	elif par.name == 'Openlooks':
		u.open_looks(parent())
	elif par.name == 'Refreshlooks':
		n = u.refresh_menu(parent())
		parent().par.Lookinfo.val = '%d own looks in %s' % (n, u.looks_dir(parent()))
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
pe = make(parameterexecuteDAT, 'param_exec', -200, 450)
pe.text = PE
setpar(pe, 'op', '..')
setpar(pe, 'pars', 'Resync Savelook Openlooks Refreshlooks Look Paperpick Printmode Inkcount Ink* Halftone Screentype')
setpar(pe, 'onpulse', True)
setpar(pe, 'valuechange', True)
pe.cook(force=True)                              # sin un primer cook no avisa de los cambios de pars hechos justo después

es = make(executeDAT, 'exec_start', -200, 600)
es.text = """def onStart():
	op('util').module.refresh_menu(parent())
	return

def onCreate():
	op('util').module.refresh_menu(parent())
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
"""
setpar(es, 'start', True)
setpar(es, 'create', True)
setpar(es, 'framestart', False)
setpar(es, 'frameend', False)
setpar(es, 'exit', False)

# audio: in2 → red am_* de audiomod (install, al final)
i2 = make(inCHOP, 'in2', -600, 950)
i2.par.label = 'audio'

# ---------------------------------------------------------------------------
# 3. Red de imagen
# ---------------------------------------------------------------------------
i1 = make(inTOP, 'in1', -600, 0)

# versión suave (¼ de resolución): Softness de la fuente e Ink Bleed
sd = make(resolutionTOP, 'soft_down', -425, -200)
connect(sd, 0, i1)
setpar(sd, 'outputresolution', 'quarter')
setpar(sd, 'inputfiltertype', 'mipmap')
setpar(sd, 'format', 'rgba16float')
sb = make(blurTOP, 'soft_blur', -250, -200)
connect(sb, 0, sd)
setpar(sb, 'type', 'gaussian')
setexpr(sb, 'size', P + 'Softsize')
none = make(constantTOP, 'none_1px', -250, -350)
setpar(none, 'outputresolution', 'custom')
setpar(none, 'resolutionw', 1)
setpar(none, 'resolutionh', 1)
for c_ in ('colorr', 'colorg', 'colorb', 'alpha'):
	setpar(none, c_, 0.0)
ss = make(switchTOP, 'soft_sw', -75, -200)
connect(ss, 0, none)
connect(ss, 1, sb)
setexpr(ss, 'index', "int((%sSoftness.eval() and %sSoftamount.eval() > 0) or %sBleed.eval() > 0)" % (P, P, P))

# datos de las tintas: tabla → CHOP → textura 6 × 4 (rgba32f): r g b dens | src mode screen angle | lo hi size · | key rgb ·
tb = make(tableDAT, 'ink_table', -425, -500)
dc = make(dattoCHOP, 'ink_chop', -250, -500)
setpar(dc, 'dat', 'ink_table')
setpar(dc, 'output', 'chanpercol')
setpar(dc, 'firstrow', 'names')
setpar(dc, 'firstcolumn', 'values')
ct = make(choptoTOP, 'ink_tex', -75, -500)
setpar(ct, 'chop', 'ink_chop')
setpar(ct, 'dataformat', 'rgba')
setpar(ct, 'format', 'rgba32float')
ut.module.write_inks(comp)
ut.module.refresh_menu(comp)

MAIN = '''// print: impresión riso / serigrafía en una pasada.
// Entradas: 0 = imagen, 1 = suave (¼ res), 2 = ruido 256², 3 = datos de las tintas (6 × 4, 32f)
out vec4 fragColor;
uniform vec4 uPrint;   // x = modo (1 channels, 2 inks), y = nº de tintas, z = dureza, w = celda de la trama (px, 0 = sin trama)
uniform vec4 uSrc;     // x = Softness Amount de la fuente (0 = apagado)
uniform vec4 uMis;     // x = desplazamiento px, y = giro (grados), z = semilla, w = rugosidad px
uniform vec4 uEdge;    // x = escala de la rugosidad px, y = erosión, z = Ink Bleed, w = textura de la tinta
uniform vec4 uPaper;   // rgb = papel, w = opacidad del papel
uniform vec4 uPaper2;  // x = textura del papel, y = Texture Scale
uniform vec4 uScr;     // x = tipo de trama global (0 puntos, 1 líneas, 2 cruz, 3 grano)
uniform vec4 uDef;     // x = Banding, y = ancho de banda px, z = dirección (0 franjas verticales, 1 horizontales), w = Ghosting
uniform vec4 uDef2;    // xy = desplazamiento del ghost px, z = Specks, w = separación de las motas px
uniform vec4 uDef3;    // x = Stray Ink, y = Drift px, z = tiempo del drift (beats × velocidad), w = Pass 0..1
uniform vec4 uDef4;    // x = Pass Slip px
uniform vec4 uTone;    // x = Fade, y = Contrast, z = Saturation, w = Tint Amount
uniform vec4 uFadeCol;
uniform vec4 uTint;

uint hashu(uint x){
	x ^= x >> 16; x *= 0x7feb352du;
	x ^= x >> 15; x *= 0x846ca68bu;
	x ^= x >> 16; return x;
}
float h1(uint a, uint b){ return float(hashu(a * 747796405u + b * 2891336453u + 1u) & 0x00ffffffu) / 16777216.0; }

vec4 Unpre(vec4 c) { return vec4(c.a > 0.0 ? c.rgb / c.a : vec3(0.0), c.a); }
float vnoise1(float t, uint s){                // ruido 1D suave −1..1 (drift del registro)
	float i = floor(t), f = fract(t);
	float u = f * f * (3.0 - 2.0 * f);
	return mix(h1(uint(int(i) + 100000), s), h1(uint(int(i) + 100001), s), u) * 2.0 - 1.0;
}
// mota redonda por celda de `scale` px: una como mucho por celda, con probabilidad prob (0..1 de cobertura)
float Spot(vec2 p, float scale, float prob, uint s) {
	float sc = max(scale, 2.0);
	vec2 q = p / sc;
	ivec2 g = ivec2(floor(q)) + ivec2(40000);
	vec2 f = fract(q);
	uint k = uint(g.x) * 73856093u ^ uint(g.y) * 19349663u;
	if (h1(k, s) > prob) return 0.0;
	vec2 c = vec2(0.25 + 0.5 * h1(k, s + 1u), 0.25 + 0.5 * h1(k, s + 2u));
	float r = 0.07 + 0.13 * h1(k, s + 3u);
	return clamp((r - length(f - c)) * sc + 0.5, 0.0, 1.0);
}

// ruido de valor 2D (0..1) desde noise_tex (entrada 2): 4 lecturas con el envolvente a mano (texelFetch);
// la semilla elige canal y desfase
float N(ivec2 q, int ch) { return texelFetch(sTD2DInputs[2], q & 255, 0)[ch]; }
float vn2(vec2 p, uint s) {
	vec2 i = floor(p), f = fract(p);
	vec2 u = f * f * (3.0 - 2.0 * f);
	ivec2 q = ivec2(i) + ivec2(int(s) * 37, int(s) * 91);
	int ch = int(s % 4u);
	return mix(mix(N(q, ch), N(q + ivec2(1, 0), ch), u.x), mix(N(q + ivec2(0, 1), ch), N(q + ivec2(1, 1), ch), u.x), u.y);
}
vec2 Rot(vec2 v, float a) { float c = cos(a), s = sin(a); return vec2(c * v.x - s * v.y, s * v.x + c * v.y); }
float Hue(vec3 c, float t) {                  // parecido del tono a t (0 rojo, 1 amarillo … 5 magenta) × croma
	float mx = max(c.r, max(c.g, c.b)), ch = mx - min(c.r, min(c.g, c.b));
	if (ch < 1e-4) return 0.0;                    // blancos, grises y negros: nada
	float h = mx == c.r ? mod((c.g - c.b) / ch, 6.0) : mx == c.g ? (c.b - c.r) / ch + 2.0 : (c.r - c.g) / ch + 4.0;
	float d = abs(mod(h - t + 3.0, 6.0) - 3.0);   // distancia en sextos de vuelta
	return ch * (1.0 - smoothstep(0.25, 1.0, d)); // lleno a ±15°, nada a ±60° (el tono vecino)
}
// cuánta tinta pide la imagen (1 = toda); rg = Range Low / High
float Source(vec3 rgb, int k, vec2 rg, vec3 key) {
	float l = dot(rgb, vec3(0.299, 0.587, 0.114));
	float w = max(rg.y - rg.x, 1e-3);
	if (k == 0) return clamp((rg.y - l) / w, 0.0, 1.0);
	if (k == 1) return 1.0 - smoothstep(0.0, w * 0.5, abs(l - (rg.x + rg.y) * 0.5));
	if (k == 2) return clamp((l - rg.x) / w, 0.0, 1.0);
	float s = k == 3 ? rgb.r : k == 4 ? rgb.g : k == 5 ? rgb.b
			: k == 6 ? 1.0 - rgb.r : k == 7 ? 1.0 - rgb.g : k == 8 ? 1.0 - rgb.b
			: k < 15 ? Hue(rgb, float(k - 9)) : 1.0 - clamp(length(rgb - key) / 0.6, 0.0, 1.0);
	return clamp((s - rg.x) / w, 0.0, 1.0);
}

// ---- tramas: el área de tinta = la cobertura pedida ----
float Dots(float cov, vec2 p, float cell, float ang) {
	vec2 q = Rot(p, ang) / cell;
	vec2 g = fract(q) - 0.5;
	float c = clamp(cov, 0.0, 1.0);
	// al 100 % el punto crece hasta las esquinas de la celda (si no, quedan huecos y asoma lo de debajo)
	float r = mix(sqrt(c / 3.14159265), 0.7072, smoothstep(0.75, 1.0, c)) * cell;
	// con r < ½ px el borde suave dejaba medio punto aunque no hubiera tinta: se escala con r
	return clamp(r - length(g) * cell + 0.5, 0.0, 1.0) * clamp(r * 2.0, 0.0, 1.0);
}
float Lines(float cov, vec2 p, float cell, float ang) {
	float c = clamp(cov, 0.0, 1.0);
	float g = fract(Rot(p, ang).y / cell) - 0.5;
	return clamp(0.5 * c * cell - abs(g) * cell + 0.5, 0.0, 1.0) * clamp(c * cell, 0.0, 1.0);
}
float Cross(float cov, vec2 p, float cell, float ang) {
	float w = 1.0 - sqrt(1.0 - clamp(cov, 0.0, 1.0));          // dos juegos de líneas: área = 1 − (1 − w)²
	float a = Lines(w, p, cell, ang), b = Lines(w, p, cell, ang + 1.5707963);
	return 1.0 - (1.0 - a) * (1.0 - b);
}
float GrainAt(float c, vec2 q, float cell) {
	ivec2 g = ivec2(floor(q / cell)) + ivec2(40000);
	float n = h1(uint(g.x) * 73856093u ^ uint(g.y) * 19349663u, 17u);
	return clamp((c - n) / 0.12 + 0.5, 0.0, 1.0);             // lineal: la media de celdas = la cobertura
}
float Grain(float cov, vec2 p, float cell) {                    // trama estocástica (el grano de la riso)
	if (cov >= 0.995) return 1.0;                                // sin esto, el borde suave deja puntos sueltos al 0 / 100 %
	if (cov <= 0.005) return 0.0;
	// grumos: la tinta no cae pareja, hay zonas algo más cargadas (ruido suave a ~6 celdas; la media no cambia)
	float c = clamp(cov * (1.0 + 0.5 * (vn2(p / (cell * 6.0), 113u) - 0.5)), 0.0, 1.0);
	if (cell >= 2.0) return GrainAt(c, p, cell);
	// celda de menos de 2 px: 4 muestras por píxel (si no, el grano parpadea en bloques y se ve basto)
	return 0.25 * (GrainAt(c, p + vec2(-0.25, -0.25), cell) + GrainAt(c, p + vec2(0.25, -0.25), cell)
				 + GrainAt(c, p + vec2(-0.25, 0.25), cell) + GrainAt(c, p + vec2(0.25, 0.25), cell));
}
float Screen(float cov, vec2 p, int type, float cell, float ang) {
	return type == 0 ? Dots(cov, p, cell, ang) : type == 1 ? Lines(cov, p, cell, ang)
		 : type == 2 ? Cross(cov, p, cell, ang) : Grain(cov, p, cell);
}

// color premultiplicado de la impresión en uv (todo en px del cuadro)
vec4 Print(vec2 uv, vec2 res) {
	int mode = int(uPrint.x + 0.5);
	int n = mode == 1 ? 3 : int(uPrint.y + 0.5);
	vec2 pc = (uv - 0.5) * res;
	float ts = max(uPaper2.y, 0.1);           // Texture Scale
	// papel: ruido isotrópico en 3 escalas (manchas grandes, grano medio, fino), centrado en 0
	float pm = 0.0;
	if (uPaper2.x > 0.0)
		pm = (vn2(pc / (48.0 * ts), 91u) * 0.5 + vn2(pc / (12.0 * ts), 93u) * 0.3 + vn2(pc / (4.0 * ts), 97u) * 0.2) * 2.0 - 1.0;
	// capas premultiplicadas sobre el papel (Paper Opacity 0 = sobre transparente: sin tinta no hay nada)
	vec3 paper = uPaper.rgb * (1.0 + uPaper2.x * 0.06 * pm);
	vec4 C = vec4(paper * uPaper.w, uPaper.w);
	uint seed = uint(uMis.z) * 7919u + 3u;
	for (int j = 0; j < 6; j++) {               // se imprime de la última a la 1: la Ink 1 queda encima
		if (j >= n) break;
		int i = n - 1 - j;
		// Pass: la tinta j (la primera en imprimirse = j 0) entra cuando Pass llega a j / n y se desliza hasta el registro
		float amt = clamp(uDef3.w * float(n) - float(j), 0.0, 1.0);
		if (amt <= 0.0) continue;
		// fuera de registro: cada capa con su desplazamiento y su giro (sorteados con la semilla)
		uint li = uint(i);
		float a = (h1(seed, li * 3u) - 0.5) * 2.0 * radians(uMis.y);
		vec2 rnd = vec2(h1(seed, li * 3u + 1u), h1(seed, li * 3u + 2u)) - 0.5;
		vec2 off = rnd * 2.0 * (uMis.x + uDef4.x * (1.0 - amt));
		if (uDef3.y > 0.0)                      // deriva lenta del registro
			off += vec2(vnoise1(uDef3.z, 41u + li), vnoise1(uDef3.z + 7.3, 53u + li)) * uDef3.y;
		vec2 p = Rot(pc, a) + off;
		// bordes rugosos: la capa se muestrea con un desplazamiento de ruido
		if (uMis.w > 0.0) {
			vec2 rp = p / max(uEdge.x, 1.0);
			p += (vec2(vn2(rp, 11u + li), vn2(rp + 37.0, 29u + li)) * 2.0 - 1.0) * uMis.w;
		}
		vec2 uvi = p / res + 0.5;
		vec3 col, key = vec3(0.0);
		int src, blend = 0, scr;
		float dens = 1.0, ang, cell;
		vec2 rg = vec2(0.0, 1.0);
		if (mode == 1) {                        // Channels: separación CMY
			col = i == 0 ? vec3(0.0, 1.0, 1.0) : i == 1 ? vec3(1.0, 0.0, 1.0) : vec3(1.0, 1.0, 0.0);
			src = 6 + i;
			scr = int(uScr.x + 0.5);
			ang = radians(i == 0 ? 15.0 : i == 1 ? 75.0 : 0.0);
			cell = uPrint.w;
		} else {                                // Inks: datos de la textura (fila 0..3 de la tinta i)
			vec4 d0 = texelFetch(sTD2DInputs[3], ivec2(i, 0), 0);
			vec4 d1 = texelFetch(sTD2DInputs[3], ivec2(i, 1), 0);
			vec4 d2 = texelFetch(sTD2DInputs[3], ivec2(i, 2), 0);
			vec4 d3 = texelFetch(sTD2DInputs[3], ivec2(i, 3), 0);
			col = d0.rgb; dens = d0.w;
			src = int(d1.x + 0.5); blend = int(d1.y + 0.5); scr = int(d1.z + 0.5); ang = d1.w;
			rg = d2.xy; cell = uPrint.w * d2.z;
			key = d3.rgb;
		}
		dens *= amt;
		bool screened = cell > 0.0 && scr >= 0;
		vec4 sp = Unpre(texture(sTD2DInputs[0], uvi));
		if (uSrc.x > 0.0) sp = mix(sp, Unpre(texture(sTD2DInputs[1], uvi)), uSrc.x);
		float cov = Source(sp.rgb, src, rg, key) * dens * sp.a;
		// Ink Bleed: la tinta se corre (versión desenfocada de la propia capa)
		if (uEdge.z > 0.0) {
			vec4 sb = Unpre(texture(sTD2DInputs[1], uvi));
			cov = mix(cov, max(cov, Source(sb.rgb, src, rg, key) * dens * sb.a), uEdge.z);
		}
		cov = clamp((cov - 0.5) * uPrint.z + 0.5, 0.0, 1.0);          // dureza de la tinta
		// ghosting: una segunda imagen tenue, desplazada
		if (uDef.w > 0.0) {
			vec4 gs = Unpre(texture(sTD2DInputs[0], (p + uDef2.xy) / res + 0.5));
			float gc = clamp((Source(gs.rgb, src, rg, key) * dens * gs.a - 0.5) * uPrint.z + 0.5, 0.0, 1.0);
			cov = max(cov, uDef.w * gc);
		}
		// erosión: el ruido se come los bordes y las zonas de poca tinta
		if (uEdge.y > 0.0) {
			vec2 ep = p / (max(uEdge.x, 2.0) * ts);
			float er = vn2(ep, 51u + li) * 0.7 + vn2(ep * 2.5, 53u + li) * 0.3;
			cov = clamp(cov - uEdge.y * er * (1.0 - cov * cov) * 1.5, 0.0, 1.0);
		}
		// textura: poros donde la tinta no agarra (dos escalas, suaves)
		if (uEdge.w > 0.0) {
			float pore = vn2(p / (4.0 * ts), 71u + li) * 0.65 + vn2(p / (1.8 * ts), 73u + li) * 0.35;
			cov *= 1.0 - uEdge.w * smoothstep(0.45, 0.85, pore);
		}
		// la tinta agarra de forma desigual siguiendo la textura del papel
		if (uPaper2.x > 0.0)
			cov = clamp(cov * (1.0 - uPaper2.x * 0.35 * max(pm, 0.0)), 0.0, 1.0);
		// defectos del rodillo: franjas de tinta desigual, motas sin imprimir y tinta suelta
		if (uDef.x > 0.0) {
			float b = vn2(vec2((uDef.z > 0.5 ? p.y : p.x) / max(uDef.y, 1.0), 0.37), 131u + li);
			cov = clamp(cov * (1.0 + uDef.x * (0.35 - 1.1 * smoothstep(0.3, 0.85, b))), 0.0, 1.0);
		}
		if (uDef2.z > 0.0) cov *= 1.0 - Spot(p, uDef2.w, uDef2.z * 0.5, 211u + li);
		if (uDef3.x > 0.0) cov = max(cov, Spot(p, uDef2.w * 1.7, uDef3.x * 0.4, 227u + li) * dens);
		float cc = cov;                       // cobertura continua, antes de la trama
		if (screened)
			cov = Screen(cov, p, scr, cell, ang);
		if (blend == 1) {                     // opaca: tapa lo de debajo
			// con trama, además lo reserva en toda su zona: entre sus puntos queda papel, no las otras tintas
			if (screened) C = mix(C, vec4(paper * uPaper.w, uPaper.w), cc);
			C.rgb = col * cov + C.rgb * (1.0 - cov);
		}
		else if (blend == 2)                  // suma: luz sobre lo de debajo (pantalla)
			C.rgb = C.rgb + col * cov * (1.0 - C.rgb);
		else                                  // transparente: multiplica lo de debajo (sobre vacío, su color)
			C.rgb = col * cov * (1.0 - C.a) + C.rgb * (1.0 - cov + cov * col);
		C.a = cov + C.a * (1.0 - cov);
	}
	return C;
}

void main() {
	vec2 res = uTDOutputInfo.res.zw;
	vec4 u = Unpre(Print(vUV.st, res));
	vec3 rgb = u.rgb;
	// tono: contraste, saturación, tinte, negros levantados
	rgb = (rgb - 0.5) * uTone.y + 0.5;
	float l = dot(rgb, vec3(0.299, 0.587, 0.114));
	rgb = mix(vec3(l), rgb, uTone.z);
	rgb = mix(rgb, rgb * uTint.rgb, uTone.w);
	rgb = mix(uFadeCol.rgb, vec3(1.0), clamp(rgb, 0.0, 1.0)) * uTone.x + rgb * (1.0 - uTone.x);
	rgb = clamp(rgb, 0.0, 1.0);
	fragColor = TDOutputSwizzle(vec4(rgb * u.a, u.a));
}
'''
md = make(textDAT, 'print_shader', 300, 175)
md.par.language = 'glsl'
md.text = MAIN
g = make(glslmultiTOP, 'print', 300, 0)          # GLSL Multi: el GLSL TOP admite solo 3 entradas
NOISE = '''// noise_tex: un valor al azar por texel y canal (se cocina una vez); lo usa vn2 en el shader principal
out vec4 fragColor;
uint hashu(uint x){
	x ^= x >> 16; x *= 0x7feb352du;
	x ^= x >> 15; x *= 0x846ca68bu;
	x ^= x >> 16; return x;
}
float h(uvec2 q, uint c){ return float(hashu(q.x * 1973u + q.y * 9277u + c * 26699u + 1u) & 0x00ffffffu) / 16777216.0; }
void main() {
	uvec2 q = uvec2(gl_FragCoord.xy);
	fragColor = vec4(h(q, 0u), h(q, 1u), h(q, 2u), h(q, 3u));
}
'''
nd = make(textDAT, 'noise_shader', 100, -650)
nd.par.language = 'glsl'
nd.text = NOISE
nt = make(glslTOP, 'noise_tex', 100, -500)
setpar(nt, 'pixeldat', 'noise_shader')
setpar(nt, 'computedat', '')
setpar(nt, 'outputresolution', 'custom')
setpar(nt, 'resolutionw', 256)
setpar(nt, 'resolutionh', 256)
setpar(nt, 'format', 'rgba8fixed')
for d in list(nt.docked):
	if d is not nd:
		d.destroy()
cur = [ic.connections[0].owner if ic.connections else None for ic in g.inputConnectors]
want = [i1, ss, nt, ct]
if cur[:4] != want:                               # entradas en orden (#290): desconectar todas y conectar
	for ic in reversed(list(g.inputConnectors)):
		ic.disconnect()
for i, src in enumerate(want):
	connect(g, i, src)
setpar(g, 'inputextenduv', 'hold')               # bordes: repite el borde (con fuera de registro no entra negro)
setpar(g, 'pixeldat', 'print_shader')
setpar(g, 'computedat', '')

def uniforms(top, items):
	top.seq.vec.numBlocks = len(items)
	for i, (uname, exprs) in enumerate(items):
		setpar(top, 'vec%dname' % i, uname)
		for cn in 'xyzw':
			pv = getattr(top.par, 'vec%dvalue%s' % (i, cn))
			pv.mode = ParMode.CONSTANT
			pv.val = 0
		for cn, e in zip('xyzw', exprs):
			if e is not None:
				setexpr(top, 'vec%dvalue%s' % (i, cn), e)

uniforms(g, [
	('uPrint', ("['channels', 'inks'].index(%sPrintmode.eval()) + 1" % P, 'int(%sInkcount.eval())' % P, P + 'Inkhard', P + 'Halftone')),
	('uSrc', ("(%sSoftamount.eval() if %sSoftness.eval() else 0)" % (P, P),)),
	('uMis', (P + 'Misreg', P + 'Misrot', U + 'mis_seed(parent())', P + 'Rough')),
	('uEdge', (P + 'Roughscale', P + 'Erosion', P + 'Bleed', P + 'Inktexture')),
	('uPaper', (P + 'Paperr', P + 'Paperg', P + 'Paperb', P + 'Paperalpha')),
	('uPaper2', (P + 'Papertexture', P + 'Texscale')),
	('uScr', ("%r.index(%sScreentype.eval())" % (SCREENS, P),)),
	('uDef', (P + 'Banding', P + 'Bandwidth', "float(%sBanddir.eval() == 'horizontal')" % P,
			  P + 'Ghost')),
	('uDef2', (P + 'Ghostoff1', P + 'Ghostoff2', P + 'Specks', P + 'Speckscale')),
	('uDef3', (P + 'Strayink', P + 'Drift', U + 'drift_t(parent())', U + 'pass_eff(parent())')),
	('uDef4', (P + 'Passslip',)),
	('uTone', (P + 'Fade', P + 'Contrast', P + 'Saturation', P + 'Tintamount')),
	('uFadeCol', (P + 'Fadecolorr', P + 'Fadecolorg', P + 'Fadecolorb')),
	('uTint', (P + 'Tintr', P + 'Tintg', P + 'Tintb')),
])
for d in list(g.docked):
	if d is not md:
		d.destroy()
info = make(infoDAT, 'print_info', 450, 175)
setpar(info, 'op', 'print')

nf = make(nullTOP, 'null_fx', 475, 0)
connect(nf, 0, g)
# Dry/Wet: input 0 = seco, input 1 = efecto · Bypass: input 1 = seco
cr = make(crossTOP, 'cross1', 650, 0)
connect(cr, 0, i1)
connect(cr, 1, nf)
setexpr(cr, 'cross', P + 'Drywet')
sw = make(switchTOP, 'switch1', 825, 0)
connect(sw, 0, cr)
connect(sw, 1, i1)
setexpr(sw, 'index', 'int(%sBypass)' % P)
o = make(outTOP, 'out1', 1000, 0)
connect(o, 0, sw)
o.par.label = 'print'
comp.par.opviewer = './out1'
comp.showCustomOnly = True

# Audio + Modulate comunes (audiomod.install): páginas, red am_*, conversión de la 1.0 y route
ORDER = ['Print', 'Inks', 'Screen', 'Defects', 'Paper', 'Tone', 'Looks', 'Tempo', 'Audio', 'FX', 'About']
try:
	comp.sortCustomPages(*[n for n in ORDER if n in [x.name for x in comp.customPages]])
except Exception as e:
	print('build1: AVISO, no pude ordenar páginas:', e)
OLD_AUDIO = ['audio_select', 'audio_mono', 'audio_lowpass', 'audio_band', 'audio_rms', 'audio_gain', 'null_audio',
			 'audio_level', 'audio_lag', 'null_level', 'hit_sub', 'hit_logic', 'null_hit', 'exec_hit']
am.install(comp, {'auto_targets': True, 'input': 'in2', 'targets': MOD_T, 'defaults': MOD_DEF, 'pos': (-600, 950), 'legacy_ops': OLD_AUDIO,
				  'legacy_level': [('Tomisreg', 'misreg', 'mul'), ('Toghost', 'ghost', 'mul'), ('Toband', 'banding', 'mul'),
								   ('Topass', 'pass', 'add')]})
print('build1: hecho')
