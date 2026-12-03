# blobtrackFX — build1: detección y seguimiento (fase 1), dibujo (fase 2), tempo y audio (fase 3)
# Ejecutar DENTRO del COMP (Text DAT build1 → Run Script). Idempotente; conserva el panel.
#
#   in1 → an_res (Analysis Width) → an_blur ─┬──────────────────────────────→ an_mask (GLSL) → null_mask → out3
#                                            ├→ an_local (media local) → loc_sw ┤          (máscara 0/1)
#                                            └→ an_bg_fb ⇄ an_bg (fondo) → bg_sw ┘
#   null_mask → tracker (Script CHOP: cv2.connectedComponentsWithStats + seguimiento numpy) → null_blobs → out4
#   null_blobs → blobs_tex (CHOP to TOP, 32f: una fila por canal, una columna por hueco)
#   beat_rate → beat_speed / beat_lib (libclock) → beat_src → null_beats · in2 → audio_* → null_level / null_hit
#   pairs (Script CHOP: conexiones) → pairs_tex · trails_tex (Script TOP: estelas) · labels_spec → labels_txt
#   gfx_render (Render TOP): trails_geo / lines_geo / shapes_geo con GLSL MATs instanciados (en px, sin cámara)
#   in1 + gfx_render + labels + null_mask → draw (GLSL Multi, 2 buffers) → null_fx → cross1 (Dry/Wet) → switch1 → out1
#                                                                      └→ gfx (Render Select, buffer 1: solo gráficos) → out2
#
# La GPU hace la parte por píxel (mono, blur, umbral / movimiento / color); Python solo lee una
# máscara pequeña (Analysis Width) y trabaja con arrays. Los blobs van en huecos fijos (Max Blobs):
# un blob conserva su hueco mientras vive, y los huecos libres salen con id = −1.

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
			elif p.style == 'Menu' and str(val) not in p.menuNames:
				print('restore: %s=%r ya no es válido, queda %r' % (name, val, p.val))
			elif p.isMenu:
				p.val = str(val)             # por nombre (un int sería el índice)
			else:
				p.val = val
		except Exception as e:
			print('restore: AVISO', name, e)

# ---------------------------------------------------------------------------
# 1. Parámetros
# ---------------------------------------------------------------------------
PAGES = ('Detect', 'Track', 'Shape', 'Lines', 'Trails', 'Labels', 'Tempo', 'View', 'FX')   # Audio / Modulate: audiomod
saved = snapshot(PAGES)
for pg in list(comp.customPages):
	if pg.name in PAGES:
		pg.destroy()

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

def inum(page, name, label, default, lo, hi, clamp=(True, False)):
	p = page.appendInt(name, label=label)[0]
	p.default = p.val = default
	p.normMin, p.normMax = lo, hi
	p.clampMin, p.clampMax = clamp
	if clamp[0]:
		p.min = lo
	if clamp[1]:
		p.max = hi
	return p

def pmenu(name, label, names, labels, default):
	# menú en la página actual (pg)
	p = pg.appendMenu(name, label=label)[0]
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

pg = comp.appendCustomPage('Detect')
# Brightness: lo claro (o lo oscuro con Invert) sobre un umbral fijo, o sobre la media de su zona
# (Adaptive: aguanta cambios de luz). Motion: lo que se aparta de un fondo que se adapta despacio.
# Color: lo que se parece en tono a Key Color, con saturación y brillo mínimos.
pmenu('Mode', 'Mode', ['brightness', 'motion', 'color'], ['Brightness', 'Motion', 'Color'], 'brightness')
inum(pg, 'Analysiswidth', 'Analysis Width (px)', 320, 80, 960)
num(pg, 'Blur', 'Blur (px)', 2.0, 0.0, 16.0)
num(pg, 'Threshold', 'Threshold', 0.5, 0.0, 1.0, (True, True))
toggle(pg, 'Invert', 'Invert (dark blobs)', False)
toggle(pg, 'Adaptive', 'Adaptive Threshold', False)
num(pg, 'Blocksize', 'Adaptive Block Size (px)', 15.0, 3.0, 80.0)
num(pg, 'Adaptoffset', 'Adaptive Offset', 0.04, -0.3, 0.3, (False, False))
num(pg, 'Motionthreshold', 'Motion Threshold', 0.08, 0.0, 0.5, (True, True))
num(pg, 'Bgadapt', 'Background Adapt (s)', 2.0, 0.05, 20.0)
rgb(pg, 'Keycolor', 'Key Color', (0.9, 0.2, 0.15))
num(pg, 'Huerange', 'Hue Range (deg)', 20.0, 1.0, 90.0, (True, True))
num(pg, 'Minsat', 'Min Saturation', 0.3, 0.0, 1.0, (True, True))
num(pg, 'Minval', 'Min Value', 0.15, 0.0, 1.0, (True, True))
inum(pg, 'Erode', 'Erode (px)', 0, 0, 6)
inum(pg, 'Dilate', 'Dilate (px)', 1, 0, 6)
num(pg, 'Minarea', 'Min Area (%)', 0.05, 0.0, 5.0)          # % del cuadro
num(pg, 'Maxarea', 'Max Area (%)', 25.0, 0.1, 100.0, (True, True))
for name, modes in (('Threshold', "('brightness',)"), ('Invert', "('brightness',)"), ('Adaptive', "('brightness',)"),
					('Motionthreshold', "('motion',)"), ('Bgadapt', "('motion',)"),
					('Huerange', "('color',)"), ('Minsat', "('color',)"), ('Minval', "('color',)")):
	comp.par[name].enableExpr = "me.par.Mode in %s" % modes
for name in ('Blocksize', 'Adaptoffset'):
	comp.par[name].enableExpr = "me.par.Mode == 'brightness' and me.par.Adaptive"
for ch in 'rgb':
	comp.par['Keycolor' + ch].enableExpr = "me.par.Mode == 'color'"

pg = comp.appendCustomPage('Track')
# Cada blob nuevo se une al más cercano de los que ya existían (posición prevista con su velocidad
# + parecido de tamaño). Confirm: tiempo que tiene que durar antes de mostrarse (quita parpadeos).
# Lost Time: cuánto sigue vivo sin verse (se desvanece; si reaparece cerca, conserva su id).
inum(pg, 'Maxblobs', 'Max Blobs', 32, 1, 128, (True, True))
num(pg, 'Maxdistance', 'Max Distance', 0.15, 0.01, 1.0)      # en altos del cuadro
num(pg, 'Sizeweight', 'Size Weight', 0.3, 0.0, 1.0, (True, True))
toggle(pg, 'Predict', 'Predict (velocity)', True)
num(pg, 'Smooth', 'Smooth (s)', 0.06, 0.0, 1.0)
num(pg, 'Confirm', 'Confirm (s)', 0.1, 0.0, 2.0)
num(pg, 'Losttime', 'Lost Time (s)', 0.5, 0.0, 5.0)
pg.appendPulse('Reset', label='Reset Tracks')
p = pg.appendInt('Count', label='Count')[0]; p.readOnly = True

pg = comp.appendCustomPage('Shape')
# Una forma por blob, del tamaño del blob (Fit Blob) o fija; trazo en px centrado en el borde;
# relleno de color, lupa de la imagen (Zoom) o negativo. Corners = solo las esquinas de la caja.
SHAPES = ['box', 'corners', 'circle', 'triangle', 'crosshair', 'dot', 'none']
pmenu('Shape', 'Shape', SHAPES, ['Box', 'Corners', 'Circle', 'Triangle', 'Crosshair', 'Dot', 'None'], 'box')
pmenu('Sizemode', 'Size', ['fit', 'fixed'], ['Fit Blob', 'Fixed'], 'fit')
num(pg, 'Fixedsize', 'Fixed Size (px)', 60.0, 4.0, 400.0)
toggle(pg, 'Square', 'Square', False)
num(pg, 'Padding', 'Padding (px)', 4.0, -20.0, 60.0, (False, False))
num(pg, 'Cornerlength', 'Corner Length', 0.3, 0.05, 1.0, (True, True))
rgb(pg, 'Linecolor', 'Line Color', (1.0, 0.25, 0.2))
num(pg, 'Lineopacity', 'Line Opacity', 1.0, 0.0, 1.0, (True, True))
num(pg, 'Linewidth', 'Line Width (px)', 2.0, 0.0, 12.0)
num(pg, 'Shapescale', 'Shape Scale (×)', 1.0, 0.0, 4.0)          # 1.1: × el tamaño de las formas (Pulse encima)
FILLS = ['none', 'color', 'zoom', 'negative']
pmenu('Fill', 'Fill', FILLS, ['None', 'Color', 'Zoom (magnifier)', 'Negative'], 'none')
rgb(pg, 'Fillcolor', 'Fill Color', (1.0, 0.25, 0.2))
num(pg, 'Fillopacity', 'Fill Opacity', 0.35, 0.0, 1.0, (True, True))
num(pg, 'Zoom', 'Zoom', 2.0, 1.0, 8.0)
comp.par.Fixedsize.enableExpr = "me.par.Sizemode == 'fixed'"
comp.par.Cornerlength.enableExpr = "me.par.Shape == 'corners'"
comp.par.Fillopacity.enableExpr = "me.par.Fill != 'none'"
comp.par.Zoom.enableExpr = "me.par.Fill == 'zoom'"
for ch in 'rgb':
	comp.par['Fillcolor' + ch].enableExpr = "me.par.Fill == 'color'"

pg = comp.appendCustomPage('Lines')
# Conexiones entre blobs: Chain = en orden de id; Nearest = cada blob con sus Neighbors más cercanos;
# All = todos los pares a menos de Max Distance (en altos del cuadro). Dash como en plexusGEN.
pmenu('Connect', 'Connect', ['off', 'chain', 'nearest', 'all'], ['Off', 'Chain (by id)', 'Nearest', 'All within Distance'], 'off')
inum(pg, 'Neighbors', 'Neighbors', 2, 1, 6, (True, True))
num(pg, 'Connectdist', 'Max Distance', 0.5, 0.02, 2.0)
rgb(pg, 'Connectcolor', 'Line Color', (1.0, 1.0, 1.0))
num(pg, 'Connectopacity', 'Line Opacity', 0.8, 0.0, 1.0, (True, True))
num(pg, 'Connectwidth', 'Line Width (px)', 1.5, 0.5, 12.0)
num(pg, 'Widthscale', 'Width Scale (×, shapes / lines / trails)', 1.0, 0.0, 4.0)   # 1.1
num(pg, 'Distfade', 'Fade by Distance', 0.5, 0.0, 1.0, (True, True))
pmenu('Curve', 'Curve', ['straight', 'arc'], ['Straight', 'Arc'], 'straight')
num(pg, 'Curveamount', 'Curve Amount', 0.3, -1.0, 1.0, (False, False))
toggle(pg, 'Dash', 'Dashed', False)
num(pg, 'Dashlength', 'Dash Length (px)', 8.0, 1.0, 60.0)
num(pg, 'Gaplength', 'Gap Length (px)', 6.0, 1.0, 60.0)
num(pg, 'Dashspeed', 'Dash Speed (px/s)', 0.0, -200.0, 200.0, (False, False))
comp.par.Neighbors.enableExpr = "me.par.Connect == 'nearest'"
comp.par.Curveamount.enableExpr = "me.par.Curve == 'arc'"
for name in ('Dashlength', 'Gaplength', 'Dashspeed'):
	comp.par[name].enableExpr = "me.par.Dash"

pg = comp.appendCustomPage('Trails')
# Estela de cada blob: sus últimas posiciones (32 puntos repartidos en Trail Length); Taper = se
# estrecha y se desvanece hacia la cola.
toggle(pg, 'Trails', 'Trails', False)
num(pg, 'Traillength', 'Trail Length (s)', 0.6, 0.05, 4.0)
rgb(pg, 'Trailcolor', 'Trail Color', (1.0, 1.0, 1.0))
num(pg, 'Trailopacity', 'Trail Opacity', 0.7, 0.0, 1.0, (True, True))
num(pg, 'Trailwidth', 'Trail Width (px)', 2.0, 0.5, 16.0)
num(pg, 'Taper', 'Taper', 1.0, 0.0, 1.0, (True, True))

pg = comp.appendCustomPage('Labels')
# Etiqueta por blob: id, coordenadas, área o un texto. Text = frases separadas por | (o Text DAT,
# una por fila), igual que liquidtypeGEN: textbankCTRL puede cargar textos aquí (Target = este
# módulo). Cada blob toma la frase id % nº de frases (se queda la suya mientras vive).
pmenu('Labels', 'Labels', ['off', 'id', 'coords', 'area', 'text', 'idtext'],
	  ['Off', 'ID', 'Coordinates', 'Area', 'Text', 'ID + Text'], 'off')
p = pg.appendStr('Text', label='Text ( phrase|phrase )')[0]; p.default = p.val = 'TARGET|SUBJECT|OBJECT|UNKNOWN'
p = pg.appendDAT('Textdat', label='Text DAT')[0]; p.default = p.val = ''
toggle(pg, 'Uppercase', 'Uppercase', True)
p = pg.appendStrMenu('Font', label='Font')[0]; p.default = p.val = 'Arial'
# Style = variante real de la familia (typeface del Text TOP: Bold, 55 Roman…); si no existe en la
# familia elegida, se corrige solo (Regular / Book / Roman o la primera). Font File manda sobre Font.
p = pg.appendStrMenu('Typeface', label='Style')[0]; p.default = p.val = 'Regular'
pg.appendFile('Fontfile', label='Font File (optional)')
num(pg, 'Fontsize', 'Font Size (px)', 16.0, 4.0, 120.0)
rgb(pg, 'Fontcolor', 'Font Color', (1.0, 1.0, 1.0))
num(pg, 'Fontopacity', 'Font Opacity', 1.0, 0.0, 1.0, (True, True))
pmenu('Labelpos', 'Position', ['above', 'below', 'center', 'right'], ['Above', 'Below', 'Center', 'Right'], 'above')
num(pg, 'Labeloffset', 'Gap (px)', 4.0, -40.0, 80.0, (False, False))        # separación de la forma
num(pg, 'Labelshiftx', 'Shift X (px)', 0.0, -200.0, 200.0, (False, False))
num(pg, 'Labelshifty', 'Shift Y (px)', 0.0, -200.0, 200.0, (False, False))
# Background: pastilla detrás de cada etiqueta (rectángulo redondeado; Corner Radius alto = pastilla)
toggle(pg, 'Labelbg', 'Background', False)
rgb(pg, 'Labelbgcolor', 'Background Color', (0.0, 0.0, 0.0))
num(pg, 'Labelbgopacity', 'Background Opacity', 0.8, 0.0, 1.0, (True, True))
num(pg, 'Labelpadx', 'Background Padding X (px)', 6.0, 0.0, 40.0)
num(pg, 'Labelpady', 'Background Padding Y (px)', 3.0, 0.0, 40.0)
num(pg, 'Labelradius', 'Corner Radius (px)', 4.0, 0.0, 40.0)
for name in ('Labelbgopacity', 'Labelpadx', 'Labelpady', 'Labelradius'):
	comp.par[name].enableExpr = "me.par.Labelbg"
for ch in 'rgb':
	comp.par['Labelbgcolor' + ch].enableExpr = "me.par.Labelbg"

pg = comp.appendCustomPage('Tempo')
# Reloj: Timeline = reloj común de la librería (los golpes caen con los demás módulos), Manual BPM o
# Free. Pulse: las formas crecen en cada golpe y vuelven en Pulse Decay (fracción del intervalo).
# Rewire: nuevo reparto de las conexiones (Chain en otro orden, Nearest con vecinos al azar dentro
# de Max Distance). Change Text: cada blob pasa a la frase siguiente.
BEATS = ['off', '0.25', '0.5', '1', '2', '4', '8', '16']
BEATSL = ['Off', '1/4', '1/2', '1', '2', '4', '8', '16']
pmenu('Sync', 'Tempo Sync', ['timeline', 'manual', 'free'], ['Timeline Tempo', 'Manual BPM', 'Free (1 beat = 1 s)'], 'timeline')
num(pg, 'Bpm', 'Manual BPM', 124.0, 40.0, 200.0)
pg.appendPulse('Resync', label='Resync (beat = now)')
pmenu('Pulseevery', 'Pulse Every (beats)', BEATS, BEATSL, 'off')
toggle(pg, 'Pulseonhit', 'Pulse on Audio Hit', False)
num(pg, 'Pulsesize', 'Pulse Size', 0.3, 0.0, 2.0)
num(pg, 'Pulsedecay', 'Pulse Decay (of interval)', 0.5, 0.05, 1.0, (True, True))
pmenu('Rewireevery', 'Rewire Lines Every (beats)', BEATS, BEATSL, 'off')
toggle(pg, 'Rewireonhit', 'Rewire on Audio Hit', False)
pmenu('Textevery', 'Change Text Every (beats)', BEATS, BEATSL, 'off')
toggle(pg, 'Textonhit', 'Change Text on Audio Hit', False)
comp.par.Bpm.enableExpr = "me.par.Sync == 'manual'"

# Audio y Modulate comunes (1.1): el módulo audiomod en su Text DAT; install (al final) crea / actualiza las páginas.
# Level → Size / Line Width / Opacity de la 1.0 → slots de Shape Scale / Width Scale / Graphics Opacity.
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
amd = make(textDAT, 'audiomod', -275, 1475)
amd.par.language = 'python'
amd.text = AUDIOMOD
am = amd.module
MOD_T = [('shapescale', 'Shape Scale', 'Shapescale'), ('widthscale', 'Width Scale', 'Widthscale'), ('opacity', 'Graphics Opacity', 'Opacity'), ('linewidth', 'Shape Line Width', 'Linewidth'), ('padding', 'Shape Padding', 'Padding'), ('lineopacity', 'Shape Line Opacity', 'Lineopacity'), ('connectwidth', 'Connection Width', 'Connectwidth'), ('connectopacity', 'Connection Opacity', 'Connectopacity'), ('curveamount', 'Curve Amount', 'Curveamount'), ('trailwidth', 'Trail Width', 'Trailwidth'), ('trailopacity', 'Trail Opacity', 'Trailopacity'), ('drywet', 'Dry/Wet', 'Drywet')]
MOD_DEF = ['shapescale', 'widthscale', 'opacity', 'curveamount', 'padding', 'trailwidth']

pg = comp.appendCustomPage('View')
# Máscara de la detección por encima (en Line Color), para ajustar Detect.
toggle(pg, 'Showmask', 'Show Mask', False)
num(pg, 'Maskopacity', 'Mask Opacity', 0.5, 0.0, 1.0, (True, True))
num(pg, 'Opacity', 'Graphics Opacity', 1.0, 0.0, 1.0, (True, True))   # 1.1: formas, líneas y estelas

pg = comp.appendCustomPage('FX')
num(pg, 'Drywet', 'Dry/Wet', 1.0, 0.0, 1.0, (True, True))
toggle(pg, 'Bypass', 'Bypass', False)

restore(saved)
try:
	comp.par.Count.expr = "int(me.op('info')['count'])"          # me = el COMP
	comp.par.Count.mode = ParMode.EXPRESSION
except Exception as e:
	print('build1: AVISO, Count:', e)
try:
	pass
except Exception as e:
	print('build1: AVISO, Audiolevel:', e)
print('build1: parámetros OK')

# ---------------------------------------------------------------------------
# 2. Red
# ---------------------------------------------------------------------------
P = 'parent().par.'

i1 = make(inTOP, 'in1', -800, 0)
none = make(constantTOP, 'none_1px', -275, -650)
setpar(none, 'outputresolution', 'custom')
setpar(none, 'resolutionw', 1)
setpar(none, 'resolutionh', 1)
for c_ in ('colorr', 'colorg', 'colorb', 'alpha'):
	setpar(none, c_, 0.0)

# análisis a Analysis Width px de ancho (alto con el aspecto de la entrada)
ar = make(resolutionTOP, 'an_res', -625, -200)
ar.inputConnectors[0].connect(i1)
setpar(ar, 'outputresolution', 'custom')
setexpr(ar, 'resolutionw', P + 'Analysiswidth')
setexpr(ar, 'resolutionh', "max(1, round(%sAnalysiswidth.eval() * op('in1').height / max(op('in1').width, 1)))" % P)
setpar(ar, 'inputfiltertype', 'mipmap')
setpar(ar, 'format', 'rgba8fixed')
ab = make(blurTOP, 'an_blur', -450, -200)
ab.inputConnectors[0].connect(ar)
setexpr(ab, 'size', P + 'Blur')
setpar(ab, 'extend', 'hold')
# Adaptive: media local (blur grande) para comparar cada píxel con su zona
al = make(blurTOP, 'an_local', -275, -325)
al.inputConnectors[0].connect(ab)
setexpr(al, 'size', P + 'Blocksize')
setpar(al, 'extend', 'hold')
ls = make(switchTOP, 'loc_sw', -100, -325)
ls.inputConnectors[0].connect(none)
ls.inputConnectors[1].connect(al)
setexpr(ls, 'index', "int(%sMode.eval() == 'brightness' and %sAdaptive.eval())" % (P, P))
# Motion: fondo que se adapta (media exponencial con constante Background Adapt), 16f
BG = '''// an_bg: fondo para Motion = mezcla del anterior hacia el actual (k por frame)
out vec4 fragColor;
uniform vec4 uBg;      // x = k (0..1; 1 = el actual)
void main() {
	vec4 cur = texture(sTD2DInputs[0], vUV.st);
	vec4 prev = texture(sTD2DInputs[1], vUV.st);
	fragColor = mix(prev, cur, clamp(uBg.x, 0.0, 1.0));
}
'''
bgd = make(textDAT, 'bg_shader', -100, -575)
bgd.par.language = 'glsl'
bgd.text = BG
fb = make(feedbackTOP, 'an_bg_fb', -275, -450)
fb.inputConnectors[0].connect(ab)
setpar(fb, 'top', 'an_bg')
bgt = make(glslTOP, 'an_bg', -100, -450)
bgt.inputConnectors[0].connect(ab)
bgt.inputConnectors[1].connect(fb)
setpar(bgt, 'pixeldat', 'bg_shader')
setpar(bgt, 'computedat', '')
setpar(bgt, 'format', 'rgba16float')
bs = make(switchTOP, 'bg_sw', 75, -450)
bs.inputConnectors[0].connect(none)
bs.inputConnectors[1].connect(bgt)
setexpr(bs, 'index', "int(%sMode.eval() == 'motion')" % P)

MASK = '''// an_mask: 1 donde hay blob. Entradas: 0 = imagen (Blur), 1 = media local, 2 = fondo (Motion)
out vec4 fragColor;
uniform vec4 uDet;     // x = modo (0 brillo, 1 movimiento, 2 color), y = Threshold, z = Invert, w = Adaptive
uniform vec4 uDet2;    // x = Adaptive Offset, y = Motion Threshold
uniform vec4 uKey;     // rgb = Key Color, w = Hue Range (grados)
uniform vec4 uKey2;    // x = Min Saturation, y = Min Value
vec3 Unpre(vec4 c) { return c.a > 0.0 ? c.rgb / c.a : vec3(0.0); }
float Lum(vec3 c) { return dot(c, vec3(0.299, 0.587, 0.114)); }
vec3 Hsv(vec3 c) {
	float mx = max(c.r, max(c.g, c.b)), mn = min(c.r, min(c.g, c.b)), d = mx - mn;
	float h = 0.0;
	if (d > 1e-5)
		h = mx == c.r ? mod((c.g - c.b) / d, 6.0) : mx == c.g ? (c.b - c.r) / d + 2.0 : (c.r - c.g) / d + 4.0;
	return vec3(h * 60.0, mx > 0.0 ? d / mx : 0.0, mx);
}
void main() {
	vec4 c = texture(sTD2DInputs[0], vUV.st);
	vec3 rgb = Unpre(c);
	float l = Lum(rgb);
	int mode = int(uDet.x + 0.5);
	float m = 0.0;
	if (mode == 0) {
		float s = uDet.z > 0.5 ? -1.0 : 1.0;                  // Invert: lo oscuro
		if (uDet.w > 0.5)
			m = step(uDet2.x, s * (l - Lum(Unpre(texture(sTD2DInputs[1], vUV.st)))));
		else
			m = step(0.0, s * (l - uDet.y)) * step(1e-4, abs(l - uDet.y) + 1e-4);
	} else if (mode == 1) {
		vec3 d = abs(rgb - Unpre(texture(sTD2DInputs[2], vUV.st)));
		m = step(uDet2.y, max(d.r, max(d.g, d.b)));
	} else {
		vec3 h = Hsv(rgb), k = Hsv(uKey.rgb);
		float dh = abs(mod(h.x - k.x + 180.0, 360.0) - 180.0);
		m = step(dh, uKey.w) * step(uKey2.x, h.y) * step(uKey2.y, h.z);
	}
	m *= step(0.5, c.a);                                       // lo transparente no cuenta
	fragColor = vec4(m, m, m, 1.0);
}
'''
mdd = make(textDAT, 'mask_shader', 100, -75)
mdd.par.language = 'glsl'
mdd.text = MASK
mk = make(glslTOP, 'an_mask', 250, -200)
mk.inputConnectors[0].connect(ab)
mk.inputConnectors[1].connect(ls)
mk.inputConnectors[2].connect(bs)
setpar(mk, 'pixeldat', 'mask_shader')
setpar(mk, 'computedat', '')
setpar(mk, 'format', 'mono8fixed')
nm = make(nullTOP, 'null_mask', 425, -200)
nm.inputConnectors[0].connect(mk)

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

uniforms(bgt, [('uBg', ("1.0 - 2.718281828 ** (-absTime.stepSeconds / max(%sBgadapt.eval(), 0.01))" % P,))])
uniforms(mk, [
	('uDet', ("['brightness', 'motion', 'color'].index(%sMode.eval())" % P, P + 'Threshold', 'float(%sInvert)' % P, 'float(%sAdaptive)' % P)),
	('uDet2', (P + 'Adaptoffset', P + 'Motionthreshold')),
	('uKey', (P + 'Keycolorr', P + 'Keycolorg', P + 'Keycolorb', P + 'Huerange')),
	('uKey2', (P + 'Minsat', P + 'Minval')),
])

# seguimiento: Script CHOP con huecos fijos (una muestra por hueco)
TRACK = '''# tracker: blobs de la máscara (cv2) + seguimiento (numpy). Estado en comp.storage['bt_state'].
# Canales (una muestra por hueco, Max Blobs huecos): u, v (centro 0..1, origen abajo-izquierda),
# w, h (fracción del cuadro), id (−1 = libre), active (visto y confirmado), life (1 visible → 0 al
# perderse), area (fracción), vu, vv (por segundo), age (s), lost (s sin verse). De 4 en 4 = una fila
# RGBA de blobs_tex (CHOP to TOP descarta un grupo incompleto: siempre múltiplo de 4).
import math
import numpy as np
import cv2

CH = ('u', 'v', 'w', 'h', 'id', 'active', 'life', 'area', 'vu', 'vv', 'age', 'lost')
F = ('u', 'v', 'w', 'h', 'area', 'vu', 'vv', 'age', 'lost')
K = 32             # puntos de la estela (igual que trails_tex)


def new_state(n):
	st = {k: np.zeros(n, np.float64) for k in F}
	st['id'] = np.full(n, -1, np.int64)
	st['n'] = n
	st['next'] = 1
	st['t'] = None
	st['hist'] = np.zeros((n, K, 2))                                # estela: K posiciones por hueco (0 = la actual)
	st['hcnt'] = np.zeros(n)
	st['ht'] = np.zeros(n)
	return st


def detect(comp, maxn):
	"""Blobs de null_mask: arrays (u, v, w, h, area), los más grandes primero, como mucho maxn."""
	p = comp.par
	a = comp.op('null_mask').numpyArray(delayed=True)          # la del frame anterior: sin esperar a la GPU
	if a is None or a.size == 0:
		return None
	m = (a[:, :, 0] > 0.5).astype(np.uint8)                     # fila 0 = abajo (como v)
	k = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (3, 3))
	if p.Erode.eval() > 0:
		m = cv2.erode(m, k, iterations=int(p.Erode.eval()))
	if p.Dilate.eval() > 0:
		m = cv2.dilate(m, k, iterations=int(p.Dilate.eval()))
	H, W = m.shape
	n, _, stats, cent = cv2.connectedComponentsWithStats(m, connectivity=8)
	if n <= 1:
		return np.zeros((5, 0))
	s = stats[1:].astype(np.float64)
	area = s[:, 4] / float(W * H)
	keep = (area >= p.Minarea.eval() / 100.0) & (area <= p.Maxarea.eval() / 100.0)
	s, c, area = s[keep], cent[1:][keep], area[keep]
	order = np.argsort(-area)[:maxn]
	s, c, area = s[order], c[order], area[order]
	return np.stack([(c[:, 0] + 0.5) / W, (c[:, 1] + 0.5) / H, s[:, 2] / W, s[:, 3] / H, area])


def match(st, alive, det, aspect, maxd, sw):
	"""Greedy por coste: pares (hueco vivo, detección) de menor a mayor coste, cada uno una vez."""
	if not len(alive) or not det.shape[1]:
		return []
	du = (st['pu'][alive][:, None] - det[0][None, :]) * aspect
	dv = st['pv'][alive][:, None] - det[1][None, :]
	d = np.sqrt(du * du + dv * dv)                               # en altos del cuadro
	a0, a1 = st['area'][alive][:, None], det[4][None, :]
	size = 1.0 - np.minimum(a0, a1) / np.maximum(np.maximum(a0, a1), 1e-9)
	cost = d / maxd + sw * size
	ci, cj = np.nonzero(d < maxd)                                # solo candidatos (el bucle en Python es lo caro)
	pairs = []
	ui, uj = set(), set()
	for o in np.argsort(cost[ci, cj]):
		i, j = int(ci[o]), int(cj[o])
		if i in ui or j in uj:
			continue
		ui.add(i)
		uj.add(j)
		pairs.append((int(alive[i]), j))
	return pairs


def onCook(scriptOp):
	comp = scriptOp.parent()
	p = comp.par
	n = int(p.Maxblobs.eval())
	st = comp.fetch('bt_state', None, search=False)
	if not isinstance(st, dict) or st.get('n') != n or 'hist' not in st:     # o un estado de una versión anterior
		st = new_state(n)
	now = absTime.seconds
	dt = 1.0 / 60.0 if st['t'] is None else min(max(now - st['t'], 1.0 / 240.0), 0.25)
	st['t'] = now
	det = detect(comp, n)
	src = comp.op('null_mask')
	aspect = src.width / max(src.height, 1)

	alive = np.nonzero(st['id'] >= 0)[0]
	pred = 1.0 if p.Predict.eval() else 0.0
	st['pu'] = st['u'] + st['vu'] * dt * pred
	st['pv'] = st['v'] + st['vv'] * dt * pred
	pairs = match(st, alive, det, aspect, max(p.Maxdistance.eval(), 1e-3), p.Sizeweight.eval()) if det is not None else []

	sm = p.Smooth.eval()
	k = 1.0 if sm <= 0 else 1.0 - math.exp(-dt / sm)
	kv = 1.0 - math.exp(-dt / max(sm, 0.05))                     # velocidad: siempre algo suavizada
	seen = set()
	for i, j in pairs:
		u0, v0 = st['u'][i], st['v'][i]
		for f, row in (('u', 0), ('v', 1), ('w', 2), ('h', 3), ('area', 4)):
			st[f][i] += (det[row][j] - st[f][i]) * k
		st['vu'][i] += ((st['u'][i] - u0) / dt - st['vu'][i]) * kv
		st['vv'][i] += ((st['v'][i] - v0) / dt - st['vv'][i]) * kv
		st['age'][i] += dt
		st['lost'][i] = 0.0
		seen.add(i)
	# perdidos: siguen con su velocidad (amortiguada) y se liberan tras Lost Time
	lt = max(p.Losttime.eval(), 0.0)
	for i in alive:
		if i in seen:
			continue
		st['lost'][i] += dt
		st['age'][i] += dt
		st['u'][i] += st['vu'][i] * dt * pred
		st['v'][i] += st['vv'][i] * dt * pred
		st['vu'][i] *= 0.9
		st['vv'][i] *= 0.9
		if st['lost'][i] > lt or st['age'][i] - st['lost'][i] < p.Confirm.eval():
			st['id'][i] = -1                                         # sin confirmar: fuera al momento
	# nuevos: al primer hueco libre (los más grandes primero)
	if det is not None:
		used = {j for _, j in pairs}
		free = list(np.nonzero(st['id'] < 0)[0])
		for j in range(det.shape[1]):
			if j in used or not free:
				continue
			i = free.pop(0)
			st['id'][i] = st['next']
			st['next'] = st['next'] + 1 if st['next'] < 99999 else 1
			for f, row in (('u', 0), ('v', 1), ('w', 2), ('h', 3), ('area', 4)):
				st[f][i] = det[row][j]
			for f in ('vu', 'vv', 'age', 'lost'):
				st[f][i] = 0.0

	# estela: un punto nuevo cada Trail Length / (K − 1) s; el 0 sigue siempre al blob
	on = st['id'] >= 0
	born = on & (st['age'] <= 0.0)
	due = on & ~born & (now - st['ht'] >= max(p.Traillength.eval(), 0.01) / (K - 1))
	st['hist'][due, 1:] = st['hist'][due, :-1]
	st['hcnt'][due] = np.minimum(st['hcnt'][due] + 1, K)
	st['ht'][due] = now
	st['hist'][born] = np.stack([st['u'][born], st['v'][born]], -1)[:, None, :]
	st['hcnt'][born] = 1
	st['ht'][born] = now
	st['hist'][on, 0, 0] = st['u'][on]
	st['hist'][on, 0, 1] = st['v'][on]
	st['hcnt'][~on] = 0

	conf = on & (st['age'] >= p.Confirm.eval())
	active = conf & (st['lost'] <= 0.0)
	life = np.where(conf, 1.0 - st['lost'] / max(lt, 1e-3), 0.0).clip(0.0, 1.0)
	out = {'id': np.where(conf, st['id'], -1), 'active': active, 'life': life}
	st['conf'], st['life'], st['aspect'] = conf, life, aspect          # para pairs, trails_tex y etiquetas
	comp.store('bt_state', st)
	scriptOp.clear()
	scriptOp.numSamples = n
	for name in CH:
		v = out[name] if name in out else np.where(conf, st[name], 0.0)
		scriptOp.appendChan(name).copyNumpyArray(np.asarray(v, np.float32))
	# info: nº de activos y huecos usados (último ocupado + 1: el shader no recorre más)
	info = comp.op('info')
	used = np.nonzero(out['id'] >= 0)[0]
	vals = (int(active.sum()), int(used[-1]) + 1 if len(used) else 0)
	if info is not None:
		for k, v in enumerate(vals):
			pv = info.par['const%dvalue' % k]
			if pv.eval() != v:
				pv.val = v


def onSetupParameters(scriptOp):
	return


def onPulse(par):
	return
'''
tcb = make(textDAT, 'tracker_cb', 425, -425)
tcb.par.language = 'python'
tcb.text = TRACK
tk = make(scriptCHOP, 'tracker', 600, -200)
setpar(tk, 'callbacks', 'tracker_cb')
for d in list(tk.docked):
	if d is not tcb:
		d.destroy()
nbl = make(nullCHOP, 'null_blobs', 775, -200)
nbl.inputConnectors[0].connect(tk)
inf = make(constantCHOP, 'info', 775, -325)                      # nº de blobs activos (lo escribe tracker)
setpar(inf, 'const0name', 'count')
setpar(inf, 'const1name', 'slots')
ninf = make(nullCHOP, 'null_info', 950, -325)
ninf.inputConnectors[0].connect(inf)

# fuerza el cook del seguimiento en cada frame (nadie más lo pide si no se mira la salida)
EX = '''def onFrameStart(frame):
	c = parent()
	if c.par.Bypass.eval() or op('in1').width <= 1:
		return
	op('tracker').cook(force=True)
	c.store('lg_beats', op('util').module.beats(c))          # textbankCTRL (Auto) lee este reloj
	if c.par.Connect.eval() != 'off':
		op('pairs').cook(force=True)
	if c.par.Trails.eval():
		op('trails_tex').cook(force=True)
	if c.par.Labels.eval() != 'off' or op('labels_spec').numRows > 1:
		op('util').module.write_labels(c)
	return
'''
ex = make(executeDAT, 'exec_track', 600, -425)
ex.text = EX
setpar(ex, 'framestart', True)
setpar(ex, 'active', True)

pe = make(parameterexecuteDAT, 'param_exec', 775, -425)
setpar(pe, 'op', '..')
setpar(pe, 'pars', 'Reset Resync')
setpar(pe, 'onpulse', True)
pe.text = '''def onValueChange(par, prev):
	return

def onValuesChanged(changes):
	return

def onPulse(par):
	if par.name == 'Reset':
		parent().unstore('bt_state')
		op('an_bg_fb').par.resetpulse.pulse()
	elif par.name == 'Resync':
		op('util').module.resync(parent())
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

tx = make(choptoTOP, 'blobs_tex', 950, -200)
setpar(tx, 'chop', 'null_blobs')
setpar(tx, 'dataformat', 'rgba')                   # 4 canales por texel: fila 0 = u v w h, 1 = id active life area, 2 = vu vv age lost
setpar(tx, 'layout', 'rowscropped')
setpar(tx, 'format', 'rgba32float')

# ---- fase 2: conexiones, estelas, etiquetas y formas ----
PAIRS = '''# pairs: conexiones entre blobs visibles (Lines). Una muestra por par: a, b (huecos), fade
# (1 − d / Max Distance), spare. Sin pares, una muestra con a = −1 (la textura nunca queda vacía).
import numpy as np

MAXP = 512


def onCook(scriptOp):
	comp = scriptOp.parent()
	p = comp.par
	st = comp.fetch('bt_state', None, search=False)
	A, B, Fd = [], [], []
	mode = p.Connect.eval()
	if isinstance(st, dict) and 'conf' in st and mode != 'off':
		vis = np.nonzero(st['conf'] & (st['life'] > 0.0))[0]
		vis = vis[np.argsort(st['id'][vis])]                          # en orden de id
		rew = p.Rewireevery.eval() != 'off' or p.Rewireonhit.eval()
		rng = np.random.default_rng(comp.op('util').module.turn(comp, 'Rewireevery', 'Rewireonhit') % (2 ** 31)) if rew else None
		if rng is not None and mode == 'chain':
			vis = vis[rng.permutation(len(vis))]                       # Rewire: la cadena en otro orden
		if len(vis) > 1:
			x = st['u'][vis] * st.get('aspect', 1.0)
			y = st['v'][vis]
			d = np.sqrt((x[:, None] - x[None, :]) ** 2 + (y[:, None] - y[None, :]) ** 2)
			maxd = max(p.Connectdist.eval(), 1e-3)
			pr = []
			if mode == 'chain':
				pr = [(i, i + 1) for i in range(len(vis) - 1)]
			elif mode == 'nearest':
				k = int(p.Neighbors.eval())
				seen = set()
				order = np.argsort(d, axis=1)
				if rng is not None:                                          # Rewire: vecinos al azar dentro de Max Distance
					order = np.argsort(np.where(d <= maxd, rng.random(d.shape), 2.0 + d), axis=1)
				for i in range(len(vis)):
					c = 0
					for j in order[i]:
						if j == i:
							continue
						if d[i, j] > maxd or c >= k:
							break
						c += 1
						key = (min(i, j), max(i, j))
						if key not in seen:
							seen.add(key)
							pr.append(key)
			else:
				iu, ju = np.triu_indices(len(vis), 1)
				ok = d[iu, ju] < maxd
				iu, ju = iu[ok], ju[ok]
				o = np.argsort(d[iu, ju])[:MAXP]
				pr = list(zip(iu[o], ju[o]))
			for i, j in pr[:MAXP]:
				A.append(vis[i])
				B.append(vis[j])
				Fd.append(max(0.0, 1.0 - d[i, j] / maxd))
	if not A:
		A, B, Fd = [-1], [-1], [0.0]
	scriptOp.clear()
	scriptOp.numSamples = len(A)
	for name, v in (('a', A), ('b', B), ('fade', Fd), ('spare', [0.0] * len(A))):
		scriptOp.appendChan(name).copyNumpyArray(np.asarray(v, np.float32))


def onSetupParameters(scriptOp):
	return


def onPulse(par):
	return
'''
TRAILS = '''# trails_tex: estela de cada hueco (fila = hueco, columna = punto, 0 = el actual):
# u, v, nº de puntos válidos, life (0 = no se dibuja).
import numpy as np

K = 32             # igual que en tracker_cb


def onCook(scriptOp):
	comp = scriptOp.parent()
	n = int(comp.par.Maxblobs.eval())
	a = np.zeros((n, K, 4), np.float32)
	st = comp.fetch('bt_state', None, search=False)
	if isinstance(st, dict) and 'conf' in st and st['hist'].shape[0] == n:
		a[:, :, 0:2] = st['hist']
		a[:, :, 2] = st['hcnt'][:, None]
		a[:, :, 3] = np.where(st['conf'], st['life'], 0.0)[:, None]
	scriptOp.copyNumpyArray(a)


def onSetupParameters(scriptOp):
	return


def onPulse(par):
	return
'''
UTIL = '''# util: etiquetas (Labels) → labels_spec (x, y en px con origen abajo-izquierda, text) para labels_txt.
# En el Spec DAT cada texto empieza en (x, y) (esquina inferior izquierda; la alineación del Text TOP no
# cuenta): se centra aquí con su tamaño (evalTextSize, en caché por texto, fuente y tamaño).
import math
import numpy as np

_SIZE = {}


# ---- tempo ----
def tempo(comp):
	p = comp.par
	mode = p.Sync.eval()
	if mode == 'manual':
		return max(p.Bpm.eval(), 1.0)
	if mode == 'free':
		return 60.0
	try:
		return float(op('/local/time').par.tempo.eval())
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


def env(ph, decay, attack=0.0):
	# golpe: sube en `attack` beats y baja a 0 en `decay` beats (cuadrático)
	if ph < 0.0:
		return 0.0
	a = min(ph / attack, 1.0) if attack > 0.0 else 1.0
	d = max(0.0, 1.0 - max(ph - attack, 0.0) / max(decay, 1e-3))
	return a * d * d


def turn(comp, every, onhit):
	"""Turno para Rewire / Change Text: cambia cada `every` beats y con cada golpe (si `onhit`)."""
	p = comp.par
	t = 0
	ev = p[every].eval()
	if ev != 'off':
		t += int(beats(comp) // float(ev))
	if p[onhit].eval():
		t += hits(comp) * 7919
	return t


def pulse(comp):
	"""Escala de las formas: Shape Scale (o su Modulate) × (1 + Pulse Size × golpe, a tempo o de audio)."""
	p = comp.par
	e = 0.0
	if p.Pulseevery.eval() != 'off':
		ev = float(p.Pulseevery.eval())
		e = env((beats(comp) / ev) % 1.0 * ev, p.Pulsedecay.eval() * ev)
	if p.Pulseonhit.eval() and p.Audio.eval() and hits(comp) > 0:
		e = max(e, env(since_hit(comp), p.Pulsedecay.eval()))
	return val(comp, 'Shapescale') * (1.0 + p.Pulsesize.eval() * e)


# ---- audio y Modulate: audiomod ----
def am(comp):
	return comp.op('audiomod').module


def val(comp, name):
	"""El par tal cual, o su Modulate (lo resuelve audiomod)."""
	return am(comp).val(comp, name)


def hits(comp):
	return am(comp).hit_count(comp) if comp.par.Audio.eval() else 0


def since_hit(comp):
	# beats (al tempo actual) desde el último golpe de audio
	return am(comp).hit_age(comp) * rate(comp)


def alpha(comp):
	"""Graphics Opacity (o su Modulate): formas, líneas y estelas."""
	return val(comp, 'Opacity')


# ---- etiquetas ----


def sync_font(comp):
	"""Fuente de labels_txt desde el panel, como valor fijo: por expresión el Text TOP no abría algunas
	familias ('OT Bulb Monoline 900' → Verdana). Style se valida contra las variantes de la familia."""
	p = comp.par
	t = comp.op('labels_txt')
	ff = p.Fontfile.eval()
	if t.par.fontfile.eval() != ff:
		t.par.fontfile = ff
	fam = p.Font.eval()
	if t.par.font.eval() != fam:
		t.par.font = fam
	sty = p.Typeface.eval()
	names = list(dict.fromkeys(t.par.typeface.menuNames))
	if names and not ff and sty not in names:
		sty = next((n for n in names if n.lower() in ('regular', 'book', 'roman', 'normal')), names[0])
		p.Typeface.val = sty
	if t.par.typeface.eval() != sty:
		t.par.typeface = sty


def text_size(comp, txt):
	t = comp.op('labels_txt')
	key = (txt, t.par.font.eval(), t.par.typeface.eval(), t.par.fontfile.eval(), t.par.fontsizex.eval())
	if key not in _SIZE:
		if len(_SIZE) > 2000:
			_SIZE.clear()
		_SIZE[key] = t.evalTextSize(txt)
	return _SIZE[key]


def phrases(comp):
	"""Frases de Text DAT (una por fila, 1.ª columna) o del par Text (separadas por |)."""
	p = comp.par
	d = p.Textdat.eval()
	if d is not None:
		ts = [d[r, 0].val for r in range(d.numRows)] if d.numCols else []
	else:
		ts = p.Text.eval().split('|')
	ts = [t.strip() for t in ts if t.strip()]
	if p.Uppercase.eval():
		ts = [t.upper() for t in ts]
	return ts or ['']


def write_labels(comp):
	p = comp.par
	t = comp.op('labels_spec')
	mode = p.Labels.eval()
	st = comp.fetch('bt_state', None, search=False)
	rows, pills = [], []
	if mode != 'off' and isinstance(st, dict) and 'conf' in st:
		sync_font(comp)
		W, H = comp.op('in1').width, comp.op('in1').height
		sx, sy = p.Labelshiftx.eval(), p.Labelshifty.eval()
		bx, by = (p.Labelpadx.eval(), p.Labelpady.eval()) if p.Labelbg.eval() else (0.0, 0.0)
		vis = np.nonzero(st['conf'] & (st['life'] > 0.0))[0]
		ph = phrases(comp) if mode in ('text', 'idtext') else None
		pos, off, pad = p.Labelpos.eval(), p.Labeloffset.eval(), p.Padding.eval()
		fixed, fs, sq = p.Sizemode.eval() == 'fixed', p.Fixedsize.eval() * 0.5, p.Square.eval()
		tt = turn(comp, 'Textevery', 'Textonhit')               # Change Text: frase siguiente
		sc = pulse(comp)
		for i in vis[np.argsort(st['id'][vis])]:
			bid = int(st['id'][i])
			cx, cy = st['u'][i] * W, st['v'][i] * H
			hx, hy = (fs, fs) if fixed else (st['w'][i] * W * 0.5, st['h'][i] * H * 0.5)
			if sq:
				hx = hy = max(hx, hy)
			hx, hy = (hx + pad) * sc, (hy + pad) * sc
			if mode == 'id':
				txt = '%03d' % bid
			elif mode == 'coords':
				txt = '%.3f  %.3f' % (st['u'][i], st['v'][i])
			elif mode == 'area':
				txt = '%.2f%%' % (st['area'][i] * 100.0)
			elif mode == 'text':
				txt = ph[(bid + tt) % len(ph)]
			else:
				txt = '%03d  %s' % (bid, ph[(bid + tt) % len(ph)])
			tw, th = text_size(comp, txt)
			# (x, y) del Spec DAT = línea base; caja visual del texto = [y − 0,2·th, y + 0,8·th] (deja
			# sitio a los descendentes; medido con Arial: mayúsculas de y a y + 0,75·th)
			if pos == 'above':                                     # con pastilla, el hueco cuenta desde ella
				x, y = cx - tw * 0.5, cy + hy + off + by + 0.2 * th
			elif pos == 'below':
				x, y = cx - tw * 0.5, cy - hy - off - by - 0.8 * th
			elif pos == 'right':
				x, y = cx + hx + off + bx, cy - 0.3 * th
			else:
				x, y = cx - tw * 0.5, cy - 0.3 * th
			x, y = x + sx, y + sy
			rows.append(['%.1f' % x, '%.1f' % y, txt])
			pills.append(['%.1f' % (x - bx), '%.1f' % (y - 0.2 * th - by), '%.1f' % (tw + 2 * bx), '%.1f' % (th + 2 * by)])
	n = len(rows) + 1
	if t.numRows != n or t.numCols != 3:
		t.setSize(n, 3)
		t.replaceRow(0, ['x', 'y', 'text'])
	for r, row in enumerate(rows):                 # fila entera de una vez (celda a celda es mucho más lento)
		t.replaceRow(r + 1, row)
	# pastillas: x, y, w, h (px, origen abajo-izquierda); siempre una fila como mínimo (w = 0: no se dibuja)
	pt = comp.op('pills_spec')
	pills = pills or [['0', '0', '0', '0']]
	if pt.numRows != len(pills) + 1 or pt.numCols != 4:
		pt.setSize(len(pills) + 1, 4)
		pt.replaceRow(0, ['x', 'y', 'w', 'h'])
	for r, row in enumerate(pills):
		pt.replaceRow(r + 1, row)
'''

SHAPE_V = '''// shapes_mat (vertex): un quad por hueco, centrado en el blob y en px; gl_Position directo en clip
uniform sampler2D sBlobs;
uniform vec4 uRes;     // xy = resolución de salida
uniform vec4 uShape;   // x = forma, y = Line Width px, z = Padding px, w = Fixed Size px (0 = Fit Blob)
uniform vec4 uShape2;  // x = Square, y = escala (Pulse, fase 3), z = Corner Length, w = Zoom
out vec2 vLocal;       // px desde el centro
flat out vec2 vHalf;   // semitamaño de la forma (px)
flat out vec2 vCenter; // centro (uv)
flat out float vLife;
void main() {
	int i = TDInstanceID();
	vec4 st = texelFetch(sBlobs, ivec2(i, 1), 0);                 // id, active, life, area
	vLocal = vec2(0.0); vHalf = vec2(1.0); vCenter = vec2(0.0); vLife = 0.0;
	if (st.x < 0.0 || st.z <= 0.0) { gl_Position = vec4(2.0, 2.0, 2.0, 1.0); return; }
	vec4 bx = texelFetch(sBlobs, ivec2(i, 0), 0);                 // u, v, w, h
	vec2 hs = uShape.w > 0.0 ? vec2(uShape.w * 0.5) : bx.zw * uRes.xy * 0.5;
	if (uShape2.x > 0.5) hs = vec2(max(hs.x, hs.y));
	hs = max((hs + uShape.z) * uShape2.y, vec2(1.0));
	vec2 ext = hs + uShape.y + 2.0;                               // sitio para el trazo y el borde suave
	vLocal = TDPos().xy * 2.0 * ext;
	vHalf = hs;
	vCenter = bx.xy;
	vLife = st.z;
	gl_Position = vec4((bx.xy * uRes.xy + vLocal) / uRes.xy * 2.0 - 1.0, 0.0, 1.0);
}
'''
SHAPE_P = '''// shapes_mat (pixel): forma por SDF en px; trazo (Line Width) centrado en el borde; relleno de color,
// lupa de la imagen (Zoom) o negativo; todo × life; premultiplicado
uniform sampler2D sSrc;
uniform vec4 uRes;
uniform vec4 uShape;
uniform vec4 uShape2;
uniform vec4 uStroke;  // rgb, a = Line Opacity
uniform vec4 uFill;    // rgb, a = Fill Opacity
uniform vec4 uFillMode; // x = 0 none · 1 color · 2 zoom · 3 negative
in vec2 vLocal;
flat in vec2 vHalf;
flat in vec2 vCenter;
flat in float vLife;
out vec4 oFragColor;
float sdBox(vec2 p, vec2 b) { vec2 d = abs(p) - b; return length(max(d, 0.0)) + min(max(d.x, d.y), 0.0); }
float sdTri(vec2 p, vec2 q) {      // isósceles con la punta en el origen (q.y < 0: base por debajo)
	p.x = abs(p.x);
	vec2 a = p - q * clamp(dot(p, q) / dot(q, q), 0.0, 1.0);
	vec2 b = p - q * vec2(clamp(p.x / q.x, 0.0, 1.0), 1.0);
	float s = -sign(q.y);
	vec2 d = min(vec2(dot(a, a), s * (p.x * q.y - p.y * q.x)), vec2(dot(b, b), s * (p.y - q.y)));
	return -sqrt(d.x) * sign(d.y);
}
void main() {
	TDCheckDiscard();
	int k = int(uShape.x + 0.5);
	vec2 p = vLocal, hs = vHalf;
	float lw = uShape.y;
	float d, sa, fa;
	if (k == 4) {                       // crosshair: dos segmentos con hueco en el centro
		float g = 0.3 * min(hs.x, hs.y);
		float dx = max(max(g - abs(p.x), abs(p.x) - hs.x), 0.0);
		float dy = max(max(g - abs(p.y), abs(p.y) - hs.y), 0.0);
		d = min(length(vec2(dx, p.y)), length(vec2(dy, p.x)));
		sa = clamp(max(lw, 1.0) * 0.5 + 0.5 - d, 0.0, 1.0);
		fa = 0.0;
	} else if (k == 5) {                // dot: punto lleno en el centro
		d = length(p) - max(lw * 1.5, 3.0);
		sa = clamp(0.5 - d, 0.0, 1.0);
		fa = 0.0;
	} else {
		if (k == 2) d = (length(p / hs) - 1.0) * min(hs.x, hs.y);
		else if (k == 3) d = sdTri(p - vec2(0.0, hs.y), vec2(hs.x, -2.0 * hs.y));
		else d = sdBox(p, hs);
		sa = lw > 0.0 ? clamp(lw * 0.5 + 0.5 - abs(d), 0.0, 1.0) : 0.0;
		if (k == 1) {                   // corners: solo cerca de las esquinas
			float c = 1.0 - uShape2.z;
			sa *= clamp(abs(p.x) - hs.x * c + 0.5, 0.0, 1.0) * clamp(abs(p.y) - hs.y * c + 0.5, 0.0, 1.0);
		}
		fa = clamp(0.5 - d, 0.0, 1.0);
	}
	vec4 f = vec4(0.0);
	int fm = int(uFillMode.x + 0.5);
	if (fm > 0 && fa > 0.0) {
		vec3 fc = uFill.rgb;
		if (fm >= 2) {
			vec2 off = p / uRes.xy;
			vec4 s = texture(sSrc, vCenter + (fm == 2 ? off / max(uShape2.w, 0.01) : off));
			vec3 rgb = s.a > 0.0 ? s.rgb / s.a : vec3(0.0);
			fc = fm == 2 ? rgb : 1.0 - rgb;
		}
		f = vec4(fc, 1.0) * fa * uFill.a;
	}
	vec4 s = vec4(uStroke.rgb, 1.0) * sa * uStroke.a;
	vec4 col = (s + f * (1.0 - s.a)) * vLife;
	if (col.a < 0.002) discard;
	oFragColor = TDOutputSwizzle(col);
}
'''
LINE_V = '''// lines_mat (vertex): una instancia = un par (a, b) de pairs_tex; tira Grid 2 × S de u = 0 a 1,
// ensanchada en px perpendicular a la línea; gl_Position directo en clip
uniform sampler2D sBlobs;
uniform sampler2D sPairs;
uniform vec4 uRes;
uniform vec4 uLine;    // x = Line Width px, y = curva (0 recta, 1 arco), z = Curve Amount, w = Fade by Distance
out vec3 vData;        // x = px a lo largo, y = px de través (con signo), z = alpha
out float vHalf;
vec2 gA, gB, gN;
float gL;
vec2 linePos(float u) {
	vec2 m = mix(gA, gB, u);
	if (uLine.y > 0.5) m += gN * uLine.z * gL * 0.5 * sin(u * 3.14159265);
	return m;
}
void main() {
	vec4 pr = texelFetch(sPairs, ivec2(TDInstanceID(), 0), 0);   // a, b, fade
	vData = vec3(0.0); vHalf = 0.0;
	if (pr.x < 0.0) { gl_Position = vec4(2.0, 2.0, 2.0, 1.0); return; }
	int a = int(pr.x + 0.5), b = int(pr.y + 0.5);
	gA = texelFetch(sBlobs, ivec2(a, 0), 0).xy * uRes.xy;
	gB = texelFetch(sBlobs, ivec2(b, 0), 0).xy * uRes.xy;
	float life = min(texelFetch(sBlobs, ivec2(a, 1), 0).z, texelFetch(sBlobs, ivec2(b, 1), 0).z);
	vec2 ab = gB - gA;
	gL = length(ab);
	gN = gL > 1e-4 ? vec2(-ab.y, ab.x) / gL : vec2(0.0, 1.0);
	vec3 P0 = TDPos();
	float u = clamp(P0.x + 0.5, 0.0, 1.0);
	float side = P0.y > 0.0 ? 1.0 : -1.0;
	vec2 dir = linePos(min(u + 0.01, 1.0)) - linePos(max(u - 0.01, 0.0));
	dir = dot(dir, dir) > 1e-10 ? normalize(dir) : vec2(1.0, 0.0);
	float hw = uLine.x * 0.5 + 1.0;                               // +1 px de borde suave
	vec2 q = linePos(u) + vec2(-dir.y, dir.x) * side * hw;
	gl_Position = vec4(q / uRes.xy * 2.0 - 1.0, 0.0, 1.0);
	vData = vec3(u * gL, side * hw, mix(1.0, pr.z, uLine.w) * life);
	vHalf = hw;
}
'''
LINE_P = '''// lines_mat (pixel): borde suave de 1 px, fade por distancia, Dash con extremos suaves; premultiplicado
uniform vec4 uLineCol;  // rgb = Line Color, a = Line Opacity
uniform vec4 uDash;     // x = Dashed, y = Dash (px), z = Gap (px), w = desplazamiento (px)
in vec3 vData;
in float vHalf;
out vec4 oFragColor;
void main() {
	TDCheckDiscard();
	float a = clamp(vHalf - abs(vData.y), 0.0, 1.0) * vData.z * uLineCol.a;
	if (uDash.x > 0.5) {
		float per = uDash.y + uDash.z;
		float m = mod(vData.x - uDash.w, per);
		a *= clamp(min(m, uDash.y - m) + 0.5, 0.0, 1.0);
	}
	if (a < 0.002) discard;
	oFragColor = TDOutputSwizzle(vec4(uLineCol.rgb * a, a));
}
'''
TRAIL_V = '''// trails_mat (vertex): una instancia = la estela de un hueco (fila de trails_tex); tira Grid 2 × K,
// columna j = punto j (0 = el actual); Taper la estrecha y la desvanece hacia la cola
uniform sampler2D sTrail;
uniform vec4 uRes;
uniform vec4 uTrail;   // x = Trail Width px, y = Taper, z = K
out float vA;
out float vAcross;
out float vHalf;
vec2 Pt(int slot, int j) { return texelFetch(sTrail, ivec2(j, slot), 0).xy * uRes.xy; }
void main() {
	int slot = TDInstanceID();
	vec4 h = texelFetch(sTrail, ivec2(0, slot), 0);               // u, v, nº de puntos, life
	int cnt = int(h.z + 0.5);
	vA = 0.0; vAcross = 0.0; vHalf = 0.0;
	if (cnt < 2 || h.w <= 0.0) { gl_Position = vec4(2.0, 2.0, 2.0, 1.0); return; }
	int K = int(uTrail.z + 0.5);
	vec3 P0 = TDPos();
	float t = clamp(P0.x + 0.5, 0.0, 1.0);
	int j = min(int(t * float(K - 1) + 0.5), cnt - 1);            // los que sobran se juntan en la cola
	float tt = float(j) / float(max(cnt - 1, 1));                 // 0 = cabeza, 1 = cola
	vec2 p = Pt(slot, j);
	vec2 dir = Pt(slot, max(j - 1, 0)) - Pt(slot, min(j + 1, cnt - 1));
	dir = dot(dir, dir) > 1e-8 ? normalize(dir) : vec2(1.0, 0.0);
	float side = P0.y > 0.0 ? 1.0 : -1.0;
	float taper = mix(1.0, 1.0 - tt, uTrail.y);
	float hw = uTrail.x * 0.5 * taper + 1.0;
	gl_Position = vec4((p + vec2(-dir.y, dir.x) * side * hw) / uRes.xy * 2.0 - 1.0, 0.0, 1.0);
	vA = h.w * taper;
	vAcross = side * hw;
	vHalf = hw;
}
'''
TRAIL_P = '''// trails_mat (pixel): borde suave de 1 px; premultiplicado
uniform vec4 uTrailCol; // rgb = Trail Color, a = Trail Opacity
in float vA;
in float vAcross;
in float vHalf;
out vec4 oFragColor;
void main() {
	TDCheckDiscard();
	float a = clamp(vHalf - abs(vAcross), 0.0, 1.0) * vA * uTrailCol.a;
	if (a < 0.002) discard;
	oFragColor = TDOutputSwizzle(vec4(uTrailCol.rgb * a, a));
}
'''
PILL_V = '''// pills_mat (vertex): un rectángulo por etiqueta (pills_tex: x, y, w, h en px, origen abajo-izquierda)
uniform sampler2D sPills;
uniform vec4 uRes;
out vec2 vLocal;       // px desde el centro
flat out vec2 vHalf;
void main() {
	vec4 r = texelFetch(sPills, ivec2(TDInstanceID(), 0), 0);
	vLocal = vec2(0.0); vHalf = vec2(0.0);
	if (r.z <= 0.0 || r.w <= 0.0) { gl_Position = vec4(2.0, 2.0, 2.0, 1.0); return; }
	vHalf = r.zw * 0.5;
	vLocal = TDPos().xy * 2.0 * (vHalf + 1.0);
	gl_Position = vec4((r.xy + vHalf + vLocal) / uRes.xy * 2.0 - 1.0, 0.0, 1.0);
}
'''
PILL_P = '''// pills_mat (pixel): rectángulo redondeado (Corner Radius, como mucho medio alto = pastilla); premultiplicado
uniform vec4 uPill;    // rgb = Background Color, a = Background Opacity
uniform vec4 uPill2;   // x = Corner Radius px
in vec2 vLocal;
flat in vec2 vHalf;
out vec4 oFragColor;
void main() {
	TDCheckDiscard();
	float r = min(uPill2.x, min(vHalf.x, vHalf.y));
	vec2 q = abs(vLocal) - vHalf + r;
	float d = length(max(q, 0.0)) + min(max(q.x, q.y), 0.0) - r;
	float a = clamp(0.5 - d, 0.0, 1.0) * uPill.a;
	if (a < 0.002) discard;
	oFragColor = TDOutputSwizzle(vec4(uPill.rgb * a, a));
}
'''
DRAW = '''// draw: compone. Entradas: 0 = imagen, 1 = gfx_render (estelas, líneas, formas), 2 = etiquetas, 3 = máscara.
// Buffer 0: gráficos sobre la imagen · buffer 1: solo gráficos (premultiplicado)
layout(location = 0) out vec4 fragColor;
layout(location = 1) out vec4 fragGfx;
uniform vec4 uMask;    // rgb = color (Line Color), w = opacidad (0 = sin máscara)
vec4 Over(vec4 top, vec4 bot) { return top + bot * (1.0 - top.a); }
void main() {
	vec4 g = vec4(uMask.rgb, 1.0) * texture(sTD2DInputs[3], vUV.st).r * uMask.w;
	g = Over(texture(sTD2DInputs[1], vUV.st), g);
	g = Over(texture(sTD2DInputs[2], vUV.st), g);
	vec4 img = texture(sTD2DInputs[0], vUV.st);
	fragColor = TDOutputSwizzle(Over(g, img));
	fragGfx = TDOutputSwizzle(g);
}
'''

def text(name, body, x, y, lang='glsl'):
	d = make(textDAT, name, x, y)
	d.par.language = lang
	d.text = body
	return d

def samplers(m, items):
	m.seq.sampler.numBlocks = len(items)
	for i, (sname, top) in enumerate(items):
		setpar(m, 'sampler%dname' % i, sname)
		setpar(m, 'sampler%dtop' % i, top)

def mat(name, vtext, ptext, x, y):
	v = text(name + '_vertex', vtext, x, y + 150)
	px = text(name + '_pixel', ptext, x + 175, y + 150)
	m = make(glslMAT, name, x, y)
	setpar(m, 'vdat', v.name)
	setpar(m, 'pdat', px.name)
	setpar(m, 'blending', True)                      # premultiplicado: one / 1 − alpha
	setpar(m, 'srcblend', 'one')
	setpar(m, 'destblend', 'omsa')
	setpar(m, 'depthtest', False)
	setpar(m, 'depthwriting', False)
	setpar(m, 'cullface', 'neither')
	for d in list(m.docked):
		if d not in (v, px):
			d.destroy()
	return m

def geo(name, x, y, soptype, material, prio, count):
	g = make(geometryCOMP, name, x, y)
	for o in list(g.children):
		if o.name != 'quad' or o.OPType != soptype.__name__:
			o.destroy()
	q = g.op('quad') or g.create(soptype, 'quad')
	q.render = q.display = True
	setpar(g, 'material', material)
	setpar(g, 'instancing', True)
	setpar(g, 'instancecountmode', 'manual')
	setexpr(g, 'numinstances', count)
	setpar(g, 'drawpriority', prio)                  # el número más alto se dibuja antes
	return g, q

ut = text('util', UTIL, 600, 300, 'python')
U = "op('util').module."
pcb = text('pairs_cb', PAIRS, 600, 425, 'python')
pr_ = make(scriptCHOP, 'pairs', 775, 425)
setpar(pr_, 'callbacks', 'pairs_cb')
for d in list(pr_.docked):
	if d is not pcb:
		d.destroy()
ptx = make(choptoTOP, 'pairs_tex', 950, 425)
setpar(ptx, 'chop', 'pairs')
setpar(ptx, 'dataformat', 'rgba')                  # una fila: a, b, fade, spare por par
setpar(ptx, 'layout', 'rowscropped')
setpar(ptx, 'format', 'rgba32float')
tcb2 = text('trails_cb', TRAILS, 600, 550, 'python')
ttx = make(scriptTOP, 'trails_tex', 775, 550)
setpar(ttx, 'callbacks', 'trails_cb')
setpar(ttx, 'format', 'rgba32float')
for d in list(ttx.docked):
	if d is not tcb2:
		d.destroy()

RES = ("op('in1').width", "op('in1').height")
sm = mat('shapes_mat', SHAPE_V, SHAPE_P, 1125, 300)
samplers(sm, [('sBlobs', 'blobs_tex'), ('sSrc', 'in1')])
uniforms(sm, [
	('uRes', RES),
	('uShape', ("%s.index(%sShape.eval())" % (repr(SHAPES), P), P + "Linewidth.eval() * " + P + "Widthscale.eval()", P + 'Padding',
				"%sFixedsize.eval() if %sSizemode.eval() == 'fixed' else 0" % (P, P))),
	('uShape2', ('float(%sSquare)' % P, U + 'pulse(parent())', P + 'Cornerlength', P + 'Zoom')),
	('uStroke', (P + 'Linecolorr', P + 'Linecolorg', P + 'Linecolorb', P + 'Lineopacity.eval() * %salpha(parent())' % U)),
	('uFill', (P + 'Fillcolorr', P + 'Fillcolorg', P + 'Fillcolorb', P + 'Fillopacity')),
	('uFillMode', ("%s.index(%sFill.eval())" % (repr(FILLS), P),)),
])
lm = mat('lines_mat', LINE_V, LINE_P, 1475, 300)
samplers(lm, [('sBlobs', 'blobs_tex'), ('sPairs', 'pairs_tex')])
uniforms(lm, [
	('uRes', RES),
	('uLine', (P + "Connectwidth.eval() * " + P + "Widthscale.eval()", "float(%sCurve.eval() == 'arc')" % P, P + 'Curveamount', P + 'Distfade')),
	('uLineCol', (P + 'Connectcolorr', P + 'Connectcolorg', P + 'Connectcolorb', P + 'Connectopacity.eval() * %salpha(parent())' % U)),
	('uDash', ('float(%sDash)' % P, P + 'Dashlength', P + 'Gaplength', "absTime.seconds * %sDashspeed.eval() %% 100000" % P)),
])
tm = mat('trails_mat', TRAIL_V, TRAIL_P, 1825, 300)
samplers(tm, [('sTrail', 'trails_tex')])
uniforms(tm, [
	('uRes', RES),
	('uTrail', (P + "Trailwidth.eval() * " + P + "Widthscale.eval()", P + 'Taper', '32')),
	('uTrailCol', (P + 'Trailcolorr', P + 'Trailcolorg', P + 'Trailcolorb', P + 'Trailopacity.eval() * %salpha(parent())' % U)),
])

sg, sq_ = geo('shapes_geo', 1125, 600, rectangleSOP, 'shapes_mat', 0,
			  "int(op('info')['slots']) if parent().par.Shape.eval() != 'none' else 0")
setpar(sq_, 'sizex', 1.0)
setpar(sq_, 'sizey', 1.0)
lg, lq = geo('lines_geo', 1475, 600, gridSOP, 'lines_mat', 1,
			 "op('pairs').numSamples if parent().par.Connect.eval() != 'off' else 0")
setpar(lq, 'rows', 2)
setexpr(lq, 'cols', "24 if parent(2).par.Curve.eval() == 'arc' else 2")      # dentro del Geo: parent(2)
setpar(lq, 'sizex', 1.0)
setpar(lq, 'sizey', 1.0)
setpar(lq, 'orient', 'xy')
tg, tq = geo('trails_geo', 1825, 600, gridSOP, 'trails_mat', 2,
			 "int(op('info')['slots']) if parent().par.Trails.eval() else 0")
setpar(tq, 'rows', 2)
setpar(tq, 'cols', 32)
setpar(tq, 'sizex', 1.0)
setpar(tq, 'sizey', 1.0)
setpar(tq, 'orient', 'xy')

# pastillas de las etiquetas: pills_spec (util) → pills_chop → pills_tex → pills_geo (encima de las formas)
pls = make(tableDAT, 'pills_spec', 600, 800)
if pls.numRows < 2 or pls[0, 0] is None or pls[0, 0].val != 'x':
	pls.clear()
	pls.appendRow(['x', 'y', 'w', 'h'])
	pls.appendRow([0, 0, 0, 0])
pc_ = make(dattoCHOP, 'pills_chop', 775, 800)
setpar(pc_, 'dat', 'pills_spec')
setpar(pc_, 'output', 'chanpercol')
setpar(pc_, 'firstrow', 'names')
setpar(pc_, 'firstcolumn', 'values')
pt_ = make(choptoTOP, 'pills_tex', 950, 800)
setpar(pt_, 'chop', 'pills_chop')
setpar(pt_, 'dataformat', 'rgba')
setpar(pt_, 'layout', 'rowscropped')
setpar(pt_, 'format', 'rgba32float')
plm = mat('pills_mat', PILL_V, PILL_P, 2175, 300)
samplers(plm, [('sPills', 'pills_tex')])
uniforms(plm, [
	('uRes', RES),
	('uPill', (P + 'Labelbgcolorr', P + 'Labelbgcolorg', P + 'Labelbgcolorb', P + 'Labelbgopacity')),
	('uPill2', (P + 'Labelradius',)),
])
pg_, pq_ = geo('pills_geo', 2175, 600, rectangleSOP, 'pills_mat', -1,
			   "op('pills_spec').numRows - 1 if parent().par.Labelbg.eval() and parent().par.Labels.eval() != 'off' else 0")
setpar(pq_, 'sizex', 1.0)
setpar(pq_, 'sizey', 1.0)

cam = make(cameraCOMP, 'cam1', 1650, 750)          # el Render lo pide; los MATs escriben clip directamente
rn = make(renderTOP, 'gfx_render', 1650, 600)
setpar(rn, 'camera', 'cam1')
setpar(rn, 'geometry', 'trails_geo lines_geo shapes_geo pills_geo')
setpar(rn, 'outputresolution', 'custom')
setexpr(rn, 'resolutionw', RES[0])
setexpr(rn, 'resolutionh', RES[1])
setpar(rn, 'format', 'rgba8fixed')
setpar(rn, 'antialias', 'aa1')
setpar(rn, 'bgcolora', 0.0)

# etiquetas: una sola Text TOP dibuja todas (Spec DAT: x, y, text)
ls_ = make(tableDAT, 'labels_spec', 600, 675)
if ls_.numRows < 1 or ls_[0, 0] is None or ls_[0, 0].val != 'x':
	ls_.clear()
	ls_.appendRow(['x', 'y', 'text'])
# se recrea siempre: un Text TOP que tuvo la fuente por expresión seguía sin abrir algunas familias
# ('OT Bulb Monoline 900' → Verdana) aunque después se pusiera fija
if comp.op('labels_txt') is not None:
	comp.op('labels_txt').destroy()
lt_ = make(textTOP, 'labels_txt', 775, 675)
setpar(lt_, 'specdat', 'labels_spec')
setpar(lt_, 'text', '')
for a_ in ('font', 'typeface', 'fontfile'):        # util.sync_font los escribe (por expresión fallaban fuentes)
	pa_ = getattr(lt_.par, a_)
	if pa_.mode != ParMode.CONSTANT:
		pa_.mode = ParMode.CONSTANT
setpar(lt_, 'fontsizexunit', 'pixels')
setexpr(lt_, 'fontsizex', P + 'Fontsize')
setpar(lt_, 'fontautosize', 'nofit')
for ch in 'rgb':
	setexpr(lt_, 'fontcolor' + ch, P + 'Fontcolor' + ch)
setexpr(lt_, 'fontalpha', P + 'Fontopacity')
setpar(lt_, 'bgalpha', 0.0)
for a_, v_ in (('alignx', 'left'), ('aligny', 'bottom')):     # util centra cada texto con su tamaño
	pa_ = getattr(lt_.par, a_)
	pa_.mode = ParMode.CONSTANT
	pa_.val = v_
setpar(lt_, 'outputresolution', 'custom')
setexpr(lt_, 'resolutionw', RES[0])
setexpr(lt_, 'resolutionh', RES[1])
lsw = make(switchTOP, 'labels_sw', 950, 675)
lsw.inputConnectors[0].connect(none)
lsw.inputConnectors[1].connect(lt_)
setexpr(lsw, 'index', "int(%sLabels.eval() != 'off')" % P)

dd = make(textDAT, 'draw_shader', 1125, -150)
dd.par.language = 'glsl'
dd.text = DRAW
dr = make(glslmultiTOP, 'draw', 1125, 0)
for k_, src_ in enumerate((i1, rn, lsw, nm)):
	dr.inputConnectors[k_].connect(src_)
setpar(dr, 'pixeldat', 'draw_shader')
setpar(dr, 'computedat', '')
setpar(dr, 'numcolorbufs', 2)
setpar(dr, 'format', 'rgba8fixed')
setpar(dr, 'outputresolution', 'useinput')
uniforms(dr, [
	('uMask', (P + 'Linecolorr', P + 'Linecolorg', P + 'Linecolorb', "%sMaskopacity.eval() if %sShowmask.eval() else 0" % (P, P))),
])
for top, keep in ((mk, mdd), (bgt, bgd), (dr, dd)):
	for d in list(top.docked):
		if d is not keep:
			d.destroy()
info_d = make(infoDAT, 'draw_info', 1125, -300)
setpar(info_d, 'op', 'draw')
info_m = make(infoDAT, 'mask_info', 250, -75)
setpar(info_m, 'op', 'an_mask')
for n_ in ('shapes_mat', 'lines_mat', 'trails_mat', 'pills_mat'):
	inf_ = make(infoDAT, n_ + '_info', {'shapes_mat': 1125, 'lines_mat': 1475, 'trails_mat': 1825, 'pills_mat': 2175}[n_], 175)
	setpar(inf_, 'op', n_)

gf = make(renderselectTOP, 'gfx', 1300, -125)
setpar(gf, 'top', 'draw')
if not setpar(gf, 'bufferindex', 1):
	setpar(gf, 'colorbufindex', 1)
nf = make(nullTOP, 'null_fx', 1300, 0)
nf.inputConnectors[0].connect(dr)
# Dry/Wet: input 0 = seco, input 1 = efecto · Bypass: input 1 = seco
cr = make(crossTOP, 'cross1', 1475, 0)
cr.inputConnectors[0].connect(i1)
cr.inputConnectors[1].connect(nf)
setexpr(cr, 'cross', P + 'Drywet')
sw = make(switchTOP, 'switch1', 1650, 0)
sw.inputConnectors[0].connect(cr)
sw.inputConnectors[1].connect(i1)
setexpr(sw, 'index', 'int(%sBypass)' % P)

# ---- fase 3: reloj y audio ----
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
lcd = make(textDAT, 'libclock', -800, 750)
lcd.par.language = 'python'
lcd.text = LIBCLOCK
br = make(constantCHOP, 'beat_rate', -625, 750)
setpar(br, 'const0name', 'rate')
setexpr(br, 'const0value', U + 'rate(parent())')
bsp = make(speedCHOP, 'beat_speed', -450, 750)
bsp.inputConnectors[0].connect(br)
bl = make(constantCHOP, 'beat_lib', -625, 875)
setpar(bl, 'const0name', 'rate')
setexpr(bl, 'const0value', "op('libclock').module.held(parent(), True)")
bw = make(switchCHOP, 'beat_src', -275, 750)
bw.inputConnectors[0].connect(bsp)
bw.inputConnectors[1].connect(bl)
setexpr(bw, 'index', "1 if %sSync.eval() == 'timeline' else 0" % P)
nb = make(nullCHOP, 'null_beats', -100, 750)
nb.inputConnectors[0].connect(bw)

# audio: in2 → (Raw) select → mono → paso bajo → RMS → gain → null_audio; nivel con Gate → lag → null_level
i2 = make(inCHOP, 'in2', -800, 1000)
i2.par.label = 'audio'


outs = (('out1', outTOP, sw, 'image', 1825, 0), ('out2', outTOP, gf, 'graphics', 1825, -125),
		('out3', outTOP, nm, 'mask', 1825, -250), ('out4', outCHOP, nbl, 'blobs', 1825, -375),
		('out5', outCHOP, ninf, 'info', 1825, -500))
for name, t, src, label, x, y in outs:
	o = make(t, name, x, y)
	o.inputConnectors[0].connect(src)
	o.par.label = label
comp.par.opviewer = './out1'
# menú de fuentes: el del Text TOP (al final: si se evalúa antes de que exista, deja un error de script)
comp.par.Font.menuSource = "me.op('labels_txt').par.font"
comp.par.Typeface.menuSource = "me.op('labels_txt').par.typeface"

# Audio + Modulate comunes (audiomod.install): páginas, red am_*, conversión de la 1.0 y route
ORDER = ['Detect', 'Track', 'Shape', 'Lines', 'Trails', 'Labels', 'Tempo', 'Audio', 'View', 'FX', 'About']
try:
	comp.sortCustomPages(*[n for n in ORDER if n in [x.name for x in comp.customPages]])
except Exception as e:
	print('build1: AVISO, no pude ordenar páginas:', e)
OLD_AUDIO = ['audio_select', 'audio_mono', 'audio_lowpass', 'audio_band', 'audio_rms', 'audio_gain', 'null_audio',
			 'audio_level', 'audio_lag', 'null_level', 'hit_sub', 'hit_logic', 'null_hit', 'exec_hit']
am.install(comp, {'auto_targets': True, 'input': 'in2', 'targets': MOD_T, 'defaults': MOD_DEF, 'pos': (-800, 1000), 'legacy_ops': OLD_AUDIO,
				  'legacy_level': [('Tosize', 'shapescale', 'mul'), ('Towidth', 'widthscale', 'mul'), ('Toopacity', 'opacity', 'fade')]})
print('build1: hecho')
