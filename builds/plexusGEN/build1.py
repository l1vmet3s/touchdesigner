# plexusGEN v2 — build1: plexus 3D todo en GPU (fase 1: motor, puntos y líneas)
# Ejecutar DENTRO del COMP (Text DAT build1 → Run Script). Idempotente; conserva el panel.
# Sustituye a plexusGEN v1 (en tox/Old/plexusGEN_v1.tox).
#
#   points (GLSL 64 × 32: un punto por píxel, pos.xyz + activo; movimiento y giro de la vista)
#   links  (GLSL 64 × 32, 2 buffers: hasta 8 vecinos j > i por punto, los más cercanos dentro de
#          [Min Distance, Sensitivity]) → links_b (Render Select, buffer 1)
#   lines_geo: tira de quads instanciada N × Max Links; lines_mat (GLSL MAT) lee points/links y
#          la ensancha en píxeles de pantalla; fade por distancia y discontinua (Dash) en el fragment
#   points_geo: quad instanciado N; points_mat (GLSL MAT) mira siempre a la cámara, gira sobre sí
#          (Spin) y dibuja la forma por SDF con Fill y Stroke
#   cam1 → render1 → null_out → out1 · los puntos se dibujan siempre encima (sin profundidad + orden)
#   noise_rate → noise_speed · cam_rate → cam_speed (Speed CHOP): tiempos integrados (sin saltos)
#
# v1: dos Script SOP en Python por frame; el de líneas construía cada polilínea vértice a vértice
# (65 puntos 6 ms, 300 puntos 140 ms, 600 puntos 620 ms por frame).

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

def make(optype, name, x, y, parent=None):
	c = parent or comp
	o = c.op(name)
	if o is not None and o.OPType != optype.__name__:
		o.destroy()
		o = None
	if o is None:
		o = c.create(optype, name)
	o.nodeX, o.nodeY = x, y
	return o

def snapshot(pages):
	saved = {}
	for pg in comp.customPages:
		if pg.name in pages:
			for p in pg.pars:
				if p.readOnly or p.style in ('Pulse', 'Momentary', 'Header'):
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
			else:
				p.val = val
		except Exception as e:
			print('restore: AVISO', name, e)

# limpieza de la v1 (si se ejecuta sobre el COMP antiguo)
for n in ('plexusBase', 'plexusLines', 'script1_callbacks', 'script1_callbacks1', 'forceCook', 'dotsGeo', 'linesGeo',
		  'dotMAT', 'lineMAT1', 'camPivot', 'cam1', 'render1', 'out1'):
	o = comp.op(n)
	if o is not None and getattr(comp.par, 'Maxlinks', None) is None:
		o.destroy()

# ---------------------------------------------------------------------------
# 1. Parámetros
# ---------------------------------------------------------------------------
PAGES = ('Points', 'Lines', 'Motion', 'Attractor', 'Tempo', 'Camera', 'Output')   # Audio / Modulate: audiomod
saved = snapshot(PAGES)
for pg in list(comp.customPages):
	if pg.name in PAGES:
		pg.destroy()

def num(page, kind, name, label, default, lo, hi, clamp=(False, False), size=1):
	ps = (page.appendFloat if kind == 'f' else page.appendInt)(name, label=label, size=size)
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

def menu(page, name, label, names, labels, default):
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

SHAPES = ['circle', 'square', 'triangle', 'diamond', 'hexagon', 'star', 'cross']
pg = comp.appendCustomPage('Points')
num(pg, 'i', 'Numpoints', 'Points', 65, 2, 2048, (True, True))
num(pg, 'i', 'Seed', 'Seed', 2771, 0, 10000, (True, False))
num(pg, 'f', 'Spreadx', 'Spread X', 0.84, 0.0, 2.0, (True, False))
num(pg, 'f', 'Spready', 'Spread Y', 0.79, 0.0, 2.0, (True, False))
num(pg, 'f', 'Spreadz', 'Spread Z', 0.78, 0.0, 2.0, (True, False))
num(pg, 'f', 'Spreadscale', 'Spread Scale (×)', 1.0, 0.0, 4.0, (True, False))     # 2.1: × los tres Spread
menu(pg, 'Pointshape', 'Shape', SHAPES + ['none'],
	 ['Circle', 'Square', 'Triangle', 'Diamond', 'Hexagon', 'Star', 'Cross', 'None (only lines)'], 'circle')
num(pg, 'f', 'Pointsize', 'Point Size', 0.03, 0.0, 0.2, (True, False))
rgb(pg, 'Pointcolor', 'Fill Color', (1.0, 1.0, 1.0))
num(pg, 'f', 'Fillalpha', 'Fill Opacity', 1.0, 0.0, 1.0, (True, True))
rgb(pg, 'Strokecolor', 'Stroke Color', (1.0, 0.4, 0.2))
num(pg, 'f', 'Strokealpha', 'Stroke Opacity', 1.0, 0.0, 1.0, (True, True))
num(pg, 'f', 'Strokewidth', 'Stroke Width (px)', 0.0, 0.0, 10.0, (True, False))
toggle(pg, 'Randomrot', 'Random Rotation', True)
num(pg, 'f', 'Spinmin', 'Spin Min (deg/s)', -45.0, -360.0, 360.0)
num(pg, 'f', 'Spinmax', 'Spin Max (deg/s)', 45.0, -360.0, 360.0)

pg = comp.appendCustomPage('Lines')
num(pg, 'f', 'Linewidth', 'Line Width (px)', 1.5, 0.0, 10.0, (True, False))
rgb(pg, 'Linecolor', 'Line Color', (1.0, 1.0, 1.0))
num(pg, 'f', 'Lineopacity', 'Line Opacity', 1.0, 0.0, 1.0, (True, True))
num(pg, 'f', 'Distfade', 'Fade by Distance', 0.5, 0.0, 1.0, (True, True))
num(pg, 'f', 'Sensitivity', 'Max Distance', 0.48, 0.0, 2.0, (True, False))
num(pg, 'f', 'Mindist', 'Min Distance', 0.0, 0.0, 1.0, (True, False))
num(pg, 'i', 'Maxlinks', 'Max Links per Point', 6, 1, 8, (True, True))
toggle(pg, 'Dash', 'Dashed', False)
num(pg, 'f', 'Dashlength', 'Dash Length (px)', 8.0, 1.0, 60.0, (True, False))
num(pg, 'f', 'Gaplength', 'Gap Length (px)', 6.0, 1.0, 60.0, (True, False))
num(pg, 'f', 'Dashspeed', 'Dash Speed (px/s)', 0.0, -200.0, 200.0)
menu(pg, 'Curvemode', 'Curve', ['none', 'arc', 'wave', 'flow', 'center'],
	 ['Straight', 'Arc (own side per link)', 'Wave', 'Flow (noise field)', 'Center (v1)'], 'none')
num(pg, 'f', 'Curveamount', 'Curve Amount', 0.3, -1.0, 1.0)
num(pg, 'i', 'Curvesegments', 'Curve Segments', 12, 2, 32, (True, True))
num(pg, 'f', 'Wavefreq', 'Wave Cycles', 1.5, 0.5, 6.0, (True, False))
num(pg, 'f', 'Curvespeed', 'Wave / Flow Speed', 0.3, -2.0, 2.0)
num(pg, 'f', 'Flowscale', 'Flow Scale', 2.0, 0.1, 8.0, (True, False))

pg = comp.appendCustomPage('Motion')
num(pg, 'f', 'Noiseamount', 'Noise Amount', 0.25, 0.0, 1.0, (True, False))
num(pg, 'f', 'Noisescale', 'Noise Frequency', 5.0, 0.0, 20.0, (True, False))
num(pg, 'f', 'Noisespeed', 'Noise Speed', 0.1, 0.0, 2.0)

pg = comp.appendCustomPage('Attractor')
toggle(pg, 'Attractor', 'Enable', False)
num(pg, 'f', 'Attrpos', 'Position', (0.0, 0.0, 0.0), -1.0, 1.0, size=3)
num(pg, 'f', 'Attrstrength', 'Strength (− = repel)', 0.5, -2.0, 1.0)
num(pg, 'f', 'Attrtwist', 'Twist (deg, spiral)', 0.0, -720.0, 720.0)
num(pg, 'f', 'Attrswirl', 'Spin (deg/s)', 0.0, -180.0, 180.0)
menu(pg, 'Attraxis', 'Swirl Axis', ['z', 'y', 'x'], ['Z (facing)', 'Y', 'X'], 'z')
num(pg, 'f', 'Attrradius', 'Radius', 0.5, 0.01, 2.0, (True, False))
menu(pg, 'Attranim', 'Animate', ['off', 'circle', 'eight', 'wander'], ['Off', 'Circle', 'Figure 8', 'Wander'], 'off')
num(pg, 'f', 'Attrsize', 'Animate Size', 0.5, 0.0, 1.5, (True, False))
menu(pg, 'Attrevery', 'Animate Cycle (beats)', ['1', '2', '4', '8', '16', '32'], ['1', '2', '4', '8', '16', '32'], '8')

pg = comp.appendCustomPage('Tempo')
menu(pg, 'Sync', 'Tempo Sync', ['timeline', 'manual', 'free'], ['Timeline Tempo', 'Manual BPM', 'Free (1 beat = 1 s)'], 'timeline')
num(pg, 'f', 'Bpm', 'Manual BPM', 124.0, 40.0, 200.0, (True, False))
pg.appendPulse('Resync', label='Resync (beat = now)')
menu(pg, 'Trigger', 'Trigger (Pulse / Shuffle)', ['beat', 'hit'], ['Beat', 'Audio Hit'], 'beat')
menu(pg, 'Every', 'Pulse Every (beats)', ['0.25', '0.5', '1', '2', '4', '8', '16'], ['1/4', '1/2', '1', '2', '4', '8', '16'], '1')
num(pg, 'f', 'Pulsedecay', 'Pulse Decay (of interval)', 0.5, 0.05, 1.0, (True, True))
num(pg, 'f', 'Pulsespread', 'Pulse Spread', 0.0, -0.5, 1.0)
num(pg, 'f', 'Pulsesize', 'Pulse Point Size', 0.0, 0.0, 3.0, (True, False))
num(pg, 'f', 'Pulsewidth', 'Pulse Line Width', 0.0, 0.0, 3.0, (True, False))
num(pg, 'f', 'Pulseopacity', 'Pulse Line Opacity', 0.0, 0.0, 1.0, (True, True))
menu(pg, 'Shuffleevery', 'Shuffle Every (beats)', ['off', '1', '2', '4', '8', '16', '32'], ['Off', '1', '2', '4', '8', '16', '32'], 'off')
num(pg, 'f', 'Shuffleamount', 'Shuffle Amount', 1.0, 0.0, 1.0, (True, True))
num(pg, 'f', 'Shufflemorph', 'Shuffle Morph (of interval)', 0.5, 0.01, 1.0, (True, True))
toggle(pg, 'Tempomotion', 'Speeds per Beat (not per s)', False)

# Audio y Modulate comunes (2.1): Text DAT audiomod (builds/_shared/audiomod_module.py, bloque AUDIOMOD); install
# (al final) crea / actualiza las páginas Audio y Modulate. Los Level → X de la 2.0 pasan a slots de Modulate.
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
amd = make(textDAT, 'audiomod', 450, -1075)
amd.par.language = 'python'
amd.text = AUDIOMOD
am = amd.module
MOD_T = [('sensitivity', 'Max Distance', 'Sensitivity'), ('spreadscale', 'Spread Scale', 'Spreadscale'), ('noiseamount', 'Noise Amount', 'Noiseamount'), ('pointsize', 'Point Size', 'Pointsize'), ('lineopacity', 'Line Opacity', 'Lineopacity'), ('linewidth', 'Line Width', 'Linewidth'), ('attrstrength', 'Attr Strength', 'Attrstrength'), ('attrtwist', 'Attr Twist', 'Attrtwist'), ('attrradius', 'Attr Radius', 'Attrradius'), ('noisescale', 'Noise Frequency', 'Noisescale')]
MOD_DEF = ['sensitivity', 'spreadscale', 'noiseamount', 'pointsize', 'lineopacity', 'attrstrength']

pg = comp.appendCustomPage('Camera')
num(pg, 'f', 'Camrotatex', 'Rotate X', 0.0, -180.0, 180.0)
num(pg, 'f', 'Camrotatey', 'Rotate Y', 0.0, -180.0, 180.0)
num(pg, 'f', 'Camrotatez', 'Rotate Z', 0.0, -180.0, 180.0)
toggle(pg, 'Camautox', 'Auto Rotate X', False)
toggle(pg, 'Camautoy', 'Auto Rotate Y', False)
num(pg, 'f', 'Camrotatespeed', 'Auto Speed (deg/s)', 20.0, -180.0, 180.0)
num(pg, 'f', 'Camdist', 'Distance', 5.0, 1.0, 20.0, (True, False))
num(pg, 'f', 'Camfov', 'FOV', 45.0, 5.0, 120.0, (True, True))

pg = comp.appendCustomPage('Output')
menu(pg, 'Outres', 'Output Resolution', ['project', 'custom'], ['Project', 'Custom'], 'project')
for sub, v in zip(pg.appendInt('Outsize', label='Custom Size', size=2), (1920, 1080)):
	sub.default = sub.val = v
	sub.min = sub.normMin = 1
	sub.clampMin = True
	sub.normMax = 3840
	try:
		sub.enableExpr = "me.par.Outres == 'custom'"
	except Exception as e:
		print('build1: AVISO, enableExpr:', e)
menu(pg, 'Antialias', 'Antialias', ['aa1', 'aa2', 'aa4', 'aa8'], ['Off', '2x', '4x', '8x'], 'aa4')

restore(saved)
print('build1: parámetros OK')

# ---------------------------------------------------------------------------
# 2. util (Python solo en expresiones de parámetros)
# ---------------------------------------------------------------------------
UTIL = '''# util: resolución, cantidades, tempo, attractor. Nada por punto ni por línea: todo va en GLSL.
import math

TEXW = 64           # textura de puntos 64 × 32 = 2 048 como máximo


def project_size():
	win = op('/perform')
	c = win.par.winop.eval() if win is not None else None
	if c is not None and hasattr(c.par, 'w'):
		return int(c.par.w.eval()), int(c.par.h.eval())
	return 1280, 720


def size(comp):
	if comp.par.Outres.eval() == 'custom':
		return int(comp.par.Outsize1.eval()), int(comp.par.Outsize2.eval())
	return project_size()


def count(comp):
	return max(2, min(int(comp.par.Numpoints.eval()), 2048))


def links(comp):
	return max(1, min(int(comp.par.Maxlinks.eval()), 8))


def shape(comp):
	names = ''' + repr(SHAPES + ['none']) + '''
	return names.index(comp.par.Pointshape.eval())


def cam_rate(comp, axis):
	p = comp.par
	on = p.Camautox.eval() if axis == 0 else p.Camautoy.eval()
	return p.Camrotatespeed.eval() if on else 0.0


def curve(comp):
	return ['none', 'arc', 'wave', 'flow', 'center'].index(comp.par.Curvemode.eval())


def segments(comp):
	"""Puntos a lo largo de la tira: 2 en recta; Curve Segments + 1 con curva."""
	return 2 if comp.par.Curvemode.eval() == 'none' else int(comp.par.Curvesegments.eval()) + 1


# ---- tempo ----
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


def tk(comp):
	"""Factor de las velocidades: beats/s con Speeds per Beat (Noise, Curve, Dash, Swirl, giro auto); si no, 1."""
	return rate(comp) if comp.par.Tempomotion.eval() else 1.0


def beats(comp):
	n = comp.op('null_beats')
	return float(n[0].eval()) if n is not None and n.numChans else 0.0


def last_hit_t(comp, key):
	"""Hora del último golpe. absTime vuelve a 0 al abrir el proyecto y el storage viaja en el .toe:
	un golpe "en el futuro" es de otra sesión y cuenta como ninguno (si no, se descartaban todos)."""
	t = comp.fetch(key, -1e9, search=False)
	return t if t <= absTime.seconds else -1e9


def since_hit(comp, beats_len):
	"""Fracción de un intervalo de `beats_len` beats (al tempo actual) desde el último golpe de audio."""
	dt = am(comp).hit_age(comp)
	return dt / max(beats_len * 60.0 / tempo(comp), 1e-3)


def env(comp):
	"""Golpe 1 → 0 tras cada disparo (Pulse Every o golpe de audio), en Pulse Decay × intervalo."""
	e = float(comp.par.Every.eval())
	ph = since_hit(comp, e) if comp.par.Trigger.eval() == 'hit' else (beats(comp) / e) % 1.0
	x = max(0.0, 1.0 - ph / max(comp.par.Pulsedecay.eval(), 0.01))
	return x * x


def shuffle(comp, what):
	"""Shuffle cada N beats (o en cada golpe de audio): idx = intervalo actual (mod 65 536),
	t = transición (smoothstep en Morph × intervalo)."""
	p = comp.par
	s = p.Shuffleevery.eval()
	if s == 'off':
		return 0.0
	if p.Trigger.eval() == 'hit':
		if what == 'idx':
			return float(comp.op('hit')['n'].eval())          # CHOP: la expresión depende de él (fetch no)
		f = since_hit(comp, float(s))
	else:
		x = beats(comp) / float(s)
		if what == 'idx':
			return float(int(x // 1) % 65536)
		f = x % 1.0
	t = min(f / max(p.Shufflemorph.eval(), 0.01), 1.0)
	return t * t * (3.0 - 2.0 * t)


# ---- audio y Modulate: audiomod (builds/_shared/audiomod_module.py) ----
def am(comp):
	return comp.op('audiomod').module


def val(comp, name):
	"""El par tal cual, o su Modulate (lo resuelve audiomod)."""
	return am(comp).val(comp, name)


def lineop(comp):
	"""Opacidad de las líneas: Line Opacity (o su Modulate) × pulso."""
	p = comp.par
	return val(comp, 'Lineopacity') * (1.0 - p.Pulseopacity.eval() * (1.0 - env(comp)))


def maxdist(comp):
	return val(comp, 'Sensitivity')


def resync(comp):
	lc = comp.op('libclock')
	if comp.par.Sync.eval() == 'timeline' and lc is not None:
		lc.module.resync()
	else:
		comp.op('beat_speed').par.resetpulse.pulse()


# ---- attractor ----
def attr_pos(comp, axis):
	"""Posición del attractor (x, y, z), animada en ciclos de beats del reloj (en el plano XY)."""
	p = comp.par
	v = [p.Attrpos1.eval(), p.Attrpos2.eval(), p.Attrpos3.eval()]
	mode = p.Attranim.eval()
	if mode != 'off' and axis < 2:
		b = comp.op('null_beats')[0].eval()
		ph = (b / float(p.Attrevery.eval())) % 1.0 * 6.28318530718
		r = p.Attrsize.eval()
		if mode == 'circle':
			d = (math.cos(ph), math.sin(ph))
		elif mode == 'eight':
			d = (math.sin(ph), 0.5 * math.sin(2.0 * ph))
		else:
			d = (0.5 * (math.sin(ph + 1.3) + 0.6 * math.sin(2.0 * ph + 4.1) + 0.4 * math.sin(3.0 * ph + 0.7)),
				 0.5 * (0.8 * math.sin(ph + 2.9) + 0.7 * math.sin(2.0 * ph + 0.4) + 0.3 * math.sin(4.0 * ph + 5.2)))
		v[axis] += r * d[axis]
	return v[axis]


def swirl_rate(comp):
	p = comp.par
	return p.Attrswirl.eval() if p.Attractor.eval() else 0.0
'''
ut = make(textDAT, 'util', -600, 600)
ut.par.language = 'python'
ut.text = UTIL
U = "op('util').module."
P = 'parent().par.'

# tiempos integrados (cambiar una velocidad no hace saltar nada): t ruido · rx ry giro auto ·
# ct onda / flow de las curvas · sw ángulo del vortex
for n in ('noise_rate', 'noise_speed', 'cam_rate', 'cam_speed', 'merge_time'):
	if comp.op(n) is not None:
		comp.op(n).destroy()
tr = make(constantCHOP, 'time_rate', -600, -360)
TK = ' * ' + U + 'tk(parent())'
for k, (n, e) in enumerate((('t', P + 'Noisespeed.eval()' + TK), ('rx', U + 'cam_rate(parent(), 0)' + TK),
							('ry', U + 'cam_rate(parent(), 1)' + TK), ('ct', P + 'Curvespeed.eval()' + TK),
							('sw', U + 'swirl_rate(parent())' + TK), ('ds', P + 'Dashspeed.eval()' + TK))):
	setpar(tr, 'const%dname' % k, n)
	setexpr(tr, 'const%dvalue' % k, e)
tsp = make(speedCHOP, 'time_speed', -425, -360)
tsp.inputConnectors[0].connect(tr)
nt = make(nullCHOP, 'null_time', -250, -360)
nt.inputConnectors[0].connect(tsp)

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
lcd = make(textDAT, 'libclock', -400, 600)
lcd.par.language = 'python'
lcd.text = LIBCLOCK
br = make(constantCHOP, 'beat_rate', -600, -525)
setpar(br, 'const0name', 'rate')
setexpr(br, 'const0value', U + 'rate(parent())')
bs = make(speedCHOP, 'beat_speed', -425, -525)
bs.inputConnectors[0].connect(br)
bl = make(constantCHOP, 'beat_lib', -425, -650)
setpar(bl, 'const0name', 'rate')
setexpr(bl, 'const0value', "op('libclock').module.held(parent(), True)")
bw = make(switchCHOP, 'beat_src', -250, -525)
bw.inputConnectors[0].connect(bs)
bw.inputConnectors[1].connect(bl)
setexpr(bw, 'index', "1 if %sSync.eval() == 'timeline' else 0" % P)
nb = make(nullCHOP, 'null_beats', -75, -525)
nb.inputConnectors[0].connect(bw)

# audio: in1 → (Raw) select → mono → paso bajo → RMS → gain → null_audio; nivel con Gate → lag → null_level
i1 = make(inCHOP, 'in1', -600, -800)
i1.par.label = 'audio'

# ---------------------------------------------------------------------------
# 3. GLSL
# ---------------------------------------------------------------------------
HASH = '''uint hashu(uint x){
	x ^= x >> 16; x *= 0x7feb352du;
	x ^= x >> 15; x *= 0x846ca68bu;
	x ^= x >> 16; return x;
}
float rk(uint base, uint k){ return float(hashu(base + k * 0x9e3779b9u) & 0x00ffffffu) / 16777216.0; }
'''
POINTS = '''// points: un punto por píxel (id = y × 64 + x): pos.xyz en el espacio de la vista girada, a = activo
out vec4 fragColor;
uniform vec4 uP;        // x = N, y = Seed, z = tiempo del ruido, w = Noise Amount
uniform vec4 uSpread;   // xyz = Spread, w = Noise Frequency
uniform vec4 uRot;      // xyz = giro de la vista (grados)
uniform vec4 uAttr;     // xyz = posición del attractor, w = Strength (0 si apagado)
uniform vec4 uAttr2;    // x = Radius, y = giro Spin (grados, integrado y envuelto), z = eje (0 z, 1 y, 2 x), w = Twist (grados)
uniform vec4 uShuf;     // x = índice del Shuffle, y = transición 0..1, z = Shuffle Amount, w = activo
uniform vec4 uPulse;    // x = golpe del beat (1 → 0), y = Pulse Spread
const float TAU = 6.28318530718;
''' + HASH + '''
mat3 rotX(float a){ float c = cos(a), s = sin(a); return mat3(1, 0, 0, 0, c, s, 0, -s, c); }
mat3 rotY(float a){ float c = cos(a), s = sin(a); return mat3(c, 0, -s, 0, 1, 0, s, 0, c); }
mat3 rotZ(float a){ float c = cos(a), s = sin(a); return mat3(c, s, 0, -s, c, 0, 0, 0, 1); }
void main() {
	ivec2 c = ivec2(gl_FragCoord.xy);
	int id = c.y * 64 + c.x;
	if (float(id) >= uP.x) { fragColor = vec4(0.0); return; }
	uint b = hashu(uint(id) * 747796405u + uint(uP.y) * 2891336453u + 12345u);
	vec3 pos = (vec3(rk(b, 0u), rk(b, 1u), rk(b, 2u)) * 2.0 - 1.0) * uSpread.xyz;
	if (uShuf.w > 0.5) {
		// Shuffle: cada intervalo un sitio nuevo (mezcla entre el de casa y uno al azar por Shuffle Amount);
		// de el del intervalo anterior al de este en la transición (sin estado: todo sale del hash)
		uint k = uint(uShuf.x);
		uint b1 = hashu(uint(id) * 2246822519u + (k + uint(uP.y)) * 3266489917u + 1u);
		uint b0 = hashu(uint(id) * 2246822519u + (k - 1u + uint(uP.y)) * 3266489917u + 1u);
		vec3 n1 = (vec3(rk(b1, 0u), rk(b1, 1u), rk(b1, 2u)) * 2.0 - 1.0) * uSpread.xyz;
		vec3 n0 = (vec3(rk(b0, 0u), rk(b0, 1u), rk(b0, 2u)) * 2.0 - 1.0) * uSpread.xyz;
		pos = mix(mix(pos, n0, uShuf.z), mix(pos, n1, uShuf.z), uShuf.y);
	}
	// movimiento: 3 octavas de senos con fase propia por punto y eje (ratios no enteros: no se nota el ciclo)
	const float F[3] = float[3](1.0, 2.13, 4.07);
	for (int h = 0; h < 3; h++)
		for (int a = 0; a < 3; a++)
			pos[a] += sin(uP.z * F[h] * uSpread.w + rk(b, uint(3 + h * 3 + a)) * TAU) * uP.w / float(h + 1);
	// Attractor / Vortex: desplazamiento (no acumula: la estructura no colapsa), caída 1 / (1 + (r / R)²)
	vec3 d = pos - uAttr.xyz;
	float f = 1.0 / (1.0 + dot(d, d) / max(uAttr2.x * uAttr2.x, 1e-4));
	if (uAttr2.y != 0.0 || uAttr2.w != 0.0) {
		// vortex: giro alrededor del eje que pasa por el attractor; cerca gira más (espiral)
		// Twist (espiral fija, más fuerte cerca) + Spin (giro rígido): acotado. Un giro × f que crece con
		// el tiempo enrollaba la espiral sin fin y cualquier cambio de radio (Shuffle) la hacía girar a lo loco
		float g = radians(uAttr2.w) * f + radians(uAttr2.y);
		int ax = int(uAttr2.z + 0.5);
		vec2 q = ax == 0 ? d.xy : ax == 1 ? d.xz : d.yz;
		q = mat2(cos(g), sin(g), -sin(g), cos(g)) * q;
		if (ax == 0) d.xy = q; else if (ax == 1) d.xz = q; else d.yz = q;
	}
	d *= 1.0 - clamp(uAttr.w * f, -2.0, 0.95);           // Strength > 0 atrae, < 0 repele
	pos = uAttr.xyz + d;
	pos *= 1.0 + uPulse.y * uPulse.x;                        // Pulse Spread: la estructura late con el beat
	vec3 r = radians(uRot.xyz);
	pos = rotZ(r.z) * rotY(r.y) * rotX(r.x) * pos;
	fragColor = vec4(pos, 1.0);
}
'''
LINKS = '''// links: para cada punto i, hasta Max Links vecinos j > i (cada par una sola vez), los más cercanos
// dentro de (Min Distance, Max Distance). buffer 0 = vecinos 0–3, buffer 1 = 4–7 (−1 = vacío)
layout(location = 0) out vec4 fragA;
layout(location = 1) out vec4 fragB;
uniform vec4 uL;        // x = N, y = Max Links, z = Max Distance, w = Min Distance
void main() {
	ivec2 c = ivec2(gl_FragCoord.xy);
	int id = c.y * 64 + c.x;
	int N = int(uL.x + 0.5), K = int(uL.y + 0.5);
	float bd[8];
	float bj[8];
	for (int s = 0; s < 8; s++) { bd[s] = 1e9; bj[s] = -1.0; }
	if (id < N) {
		vec3 p = texelFetch(sTD2DInputs[0], c, 0).xyz;
		float maxd2 = uL.z * uL.z, mind2 = uL.w * uL.w;
		for (int j = id + 1; j < N; j++) {
			vec3 q = texelFetch(sTD2DInputs[0], ivec2(j % 64, j / 64), 0).xyz - p;
			float d2 = dot(q, q);
			if (d2 >= maxd2 || d2 <= mind2 || d2 >= bd[K - 1]) continue;
			int s = K - 1;
			while (s > 0 && bd[s - 1] > d2) { bd[s] = bd[s - 1]; bj[s] = bj[s - 1]; s--; }
			bd[s] = d2; bj[s] = float(j);
		}
	}
	fragA = vec4(bj[0], bj[1], bj[2], bj[3]);
	fragB = vec4(bj[4], bj[5], bj[6], bj[7]);
}
'''
LINE_V = '''// lines_mat (vertex): una instancia = un enlace (i, k). La tira (Grid 2 × S) va de u = 0 a 1; se
// ensancha en píxeles de pantalla perpendicular a la línea proyectada.
uniform sampler2D sPts;
uniform sampler2D sLinkA;
uniform sampler2D sLinkB;
uniform vec4 uLine;     // x = Line Width (px), y = Max Links, z = Max Distance, w = Fade by Distance
uniform vec4 uRes;      // xy = resolución de salida
uniform vec4 uCurve;    // x = modo (0 recta, 1 arc, 2 wave, 3 flow, 4 center), y = Amount, z = Wave Cycles, w = tiempo
uniform vec4 uCurve2;   // x = Flow Scale
out vec3 vData;         // x = px a lo largo, y = px de través (con signo), z = alpha por distancia
out float vHalf;
''' + HASH + '''
vec3 gSide;             // perpendicular propia del enlace (Arc / Wave)
float gPhase;
vec3 field(vec3 p, float t) {
	// campo suave y coherente entre enlaces vecinos: las líneas se doblan como hilos al viento
	return vec3(sin(p.y * 1.7 + t) + sin(p.z * 2.3 - t * 0.7),
				sin(p.z * 1.9 + t * 1.1) + sin(p.x * 2.1 + t * 0.6),
				sin(p.x * 1.6 - t * 0.9) + sin(p.y * 2.4 + t * 1.3)) * 0.5;
}
vec3 linePos(vec3 a, vec3 b, float u) {
	vec3 m = mix(a, b, u);
	int mode = int(uCurve.x + 0.5);
	if (mode == 0) return m;
	float bow = sin(u * 3.14159265);
	float L = distance(a, b);
	if (mode == 1) return m + gSide * uCurve.y * L * 0.5 * bow;
	if (mode == 2) return m + gSide * uCurve.y * L * 0.25 * bow * sin(6.2831853 * u * uCurve.z + gPhase + uCurve.w * 6.2831853);
	if (mode == 3) return m + field(m * uCurve2.x, uCurve.w * 6.2831853) * uCurve.y * L * 0.5 * bow;
	return m * (1.0 - uCurve.y * bow);                       // Center: como la v1, hacia el origen
}
vec2 toPx(vec4 c) { return c.xy / c.w * uRes.xy * 0.5; }
void main() {
	int K = int(uLine.y + 0.5);
	int inst = TDInstanceID();
	int i = inst / K, k = inst - i * K;
	ivec2 ci = ivec2(i % 64, i / 64);
	float jf = k < 4 ? texelFetch(sLinkA, ci, 0)[k] : texelFetch(sLinkB, ci, 0)[k - 4];
	vData = vec3(0.0); vHalf = 0.0;
	if (jf < 0.0) { gl_Position = vec4(2.0, 2.0, 2.0, 1.0); return; }    // sin enlace: fuera de pantalla
	int j = int(jf + 0.5);
	vec3 a = texelFetch(sPts, ci, 0).xyz;
	vec3 b = texelFetch(sPts, ivec2(j % 64, j / 64), 0).xyz;
	// lado propio del enlace: perpendicular a a→b con una dirección al azar por par (estable)
	uint hb = hashu(uint(i) * 73856093u ^ uint(j) * 19349663u);
	vec3 rnd = vec3(rk(hb, 0u), rk(hb, 1u), rk(hb, 2u)) * 2.0 - 1.0;
	vec3 ab = b - a;
	vec3 sd = cross(ab, rnd);
	gSide = dot(sd, sd) > 1e-12 ? normalize(sd) : vec3(0.0, 1.0, 0.0);
	gPhase = rk(hb, 3u) * 6.2831853;
	vec3 P0 = TDPos();
	float u = clamp(P0.x + 0.5, 0.0, 1.0);
	float side = P0.y > 0.0 ? 1.0 : -1.0;
	vec4 c0 = TDWorldToProj(vec4(linePos(a, b, u), 1.0));
	vec2 s1 = toPx(TDWorldToProj(vec4(linePos(a, b, max(u - 0.01, 0.0)), 1.0)));
	vec2 s2 = toPx(TDWorldToProj(vec4(linePos(a, b, min(u + 0.01, 1.0)), 1.0)));
	vec2 dir = s2 - s1;
	dir = dot(dir, dir) > 1e-10 ? normalize(dir) : vec2(1.0, 0.0);
	float hw = uLine.x * 0.5 + 1.0;                       // +1 px de borde suave
	gl_Position = c0 + vec4(vec2(-dir.y, dir.x) * side * hw / (uRes.xy * 0.5) * c0.w, 0.0, 0.0);
	float Lpx = length(toPx(TDWorldToProj(vec4(b, 1.0))) - toPx(TDWorldToProj(vec4(a, 1.0))));
	float fade = mix(1.0, clamp(1.0 - distance(a, b) / max(uLine.z, 1e-4), 0.0, 1.0), uLine.w);
	vData = vec3(u * Lpx, side * hw, fade);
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
PT_V = '''// points_mat (vertex): quad que mira siempre a la cámara, en el sitio del punto, girado sobre sí (Spin)
uniform sampler2D sPts;
uniform vec4 uPt;       // x = Point Size, y = Random Rotation, z = segundos (envuelto), w = Seed
uniform vec4 uSpin;     // x = Spin Min, y = Spin Max (deg/s)
out vec2 vLocal;
''' + HASH + '''
const float QUAD = 1.5;   // el quad es 1,5 × el radio: sitio para el trazo por fuera
void main() {
	int i = TDInstanceID();
	vec4 p = texelFetch(sPts, ivec2(i % 64, i / 64), 0);
	vLocal = TDPos().xy * 2.0 * QUAD;                       // −1,5..1,5; la forma tiene radio 1
	if (p.w < 0.5) { gl_Position = vec4(2.0, 2.0, 2.0, 1.0); return; }
	uint b = hashu(uint(i) * 2654435761u + uint(uPt.w) * 40503u + 7u);
	float ang = radians(rk(b, 0u) * 360.0 * uPt.y + mix(uSpin.x, uSpin.y, rk(b, 1u)) * uPt.z);
	vec2 q = mat2(cos(ang), sin(ang), -sin(ang), cos(ang)) * vLocal * uPt.x;
	vec4 view = uTDMats[TDCameraIndex()].cam * vec4(p.xyz, 1.0);
	view.xy += q;
	gl_Position = uTDMats[TDCameraIndex()].proj * view;
}
'''
PT_P = '''// points_mat (pixel): forma por SDF (radio 1), Fill y Stroke (px, centrado en el borde); premultiplicado
uniform vec4 uFill;     // rgb, a
uniform vec4 uStroke;   // rgb, a
uniform vec4 uShape;    // x = forma, y = Stroke Width (px)
in vec2 vLocal;
out vec4 oFragColor;
float sdTri(vec2 p) {
	const float k = 1.7320508;
	float r = 0.87;
	p.y += 0.25;
	p.x = abs(p.x) - r;
	p.y = p.y + r / k;
	if (p.x + k * p.y > 0.0) p = vec2(p.x - k * p.y, -k * p.x - p.y) / 2.0;
	p.x -= clamp(p.x, -2.0 * r, 0.0);
	return -length(p) * sign(p.y);
}
float sdHex(vec2 p) {
	const vec3 k = vec3(-0.866025404, 0.5, 0.577350269);
	float r = 0.9;
	p = abs(p);
	p -= 2.0 * min(dot(k.xy, p), 0.0) * k.xy;
	p -= vec2(clamp(p.x, -k.z * r, k.z * r), r);
	return length(p) * sign(p.y);
}
float sdStar(vec2 p) {
	const vec2 k1 = vec2(0.809016994, -0.587785252);
	const vec2 k2 = vec2(-k1.x, k1.y);
	float r = 1.0, rf = 0.45;
	p.x = abs(p.x);
	p -= 2.0 * max(dot(k1, p), 0.0) * k1;
	p -= 2.0 * max(dot(k2, p), 0.0) * k2;
	p.x = abs(p.x);
	p.y -= r;
	vec2 ba = rf * vec2(-k1.y, k1.x) - vec2(0, 1);
	float h = clamp(dot(p, ba) / dot(ba, ba), 0.0, r);
	return length(p - ba * h) * sign(p.y * ba.x - p.x * ba.y);
}
float sdCross(vec2 p) {
	p = abs(p);
	p = p.y > p.x ? p.yx : p;
	vec2 q = p - vec2(1.0, 0.3);
	float k = max(q.y, q.x);
	vec2 w = k > 0.0 ? q : vec2(0.3 - p.x, -k);
	return sign(k) * length(max(w, 0.0));
}
float sdf(vec2 p, int k) {
	if (k == 0) return length(p) - 1.0;
	if (k == 1) { vec2 d = abs(p) - vec2(0.85); return length(max(d, 0.0)) + min(max(d.x, d.y), 0.0); }
	if (k == 2) return sdTri(p);
	if (k == 3) return (abs(p.x) + abs(p.y) - 1.0) * 0.7071068;
	if (k == 4) return sdHex(p);
	if (k == 5) return sdStar(p);
	return sdCross(p);
}
void main() {
	TDCheckDiscard();
	float d = sdf(vLocal, int(uShape.x + 0.5));
	float px = max(fwidth(d), 1e-5);                       // unidades locales por píxel
	float fa = clamp(0.5 - d / px, 0.0, 1.0);
	float sa = uShape.y > 0.0 ? clamp(0.5 - (abs(d) - uShape.y * 0.5 * px) / px, 0.0, 1.0) : 0.0;
	vec4 s = vec4(uStroke.rgb, 1.0) * uStroke.a * sa;
	vec4 f = vec4(uFill.rgb, 1.0) * uFill.a * fa;
	vec4 col = s + f * (1.0 - s.a);
	if (col.a < 0.002) discard;
	oFragColor = TDOutputSwizzle(col);
}
'''

def shader(name, text, x, y, lang='glsl'):
	d = make(textDAT, name, x, y)
	d.par.language = lang
	d.text = text
	return d

def uniforms(g, items):
	g.seq.vec.numBlocks = len(items)
	for i, (uname, exprs) in enumerate(items):
		setpar(g, 'vec%dname' % i, uname)
		for cn in 'xyzw':
			pv = getattr(g.par, 'vec%dvalue%s' % (i, cn))
			pv.mode = ParMode.CONSTANT
			pv.val = 0
		for cn, e in zip('xyzw', exprs):
			setexpr(g, 'vec%dvalue%s' % (i, cn), e)

def samplers(m, items):
	m.seq.sampler.numBlocks = len(items)
	for i, (sname, top) in enumerate(items):
		setpar(m, 'sampler%dname' % i, sname)
		setpar(m, 'sampler%dtop' % i, top)

def undock(o, keep):
	for d in list(o.docked):
		if d not in keep:
			d.destroy()

def data_top(name, dat, x, y):
	g = make(glslTOP, name, x, y)
	setpar(g, 'pixeldat', dat.name)
	setpar(g, 'computedat', '')
	setpar(g, 'outputresolution', 'custom')
	setpar(g, 'resolutionw', 64)
	setpar(g, 'resolutionh', 32)
	setpar(g, 'format', 'rgba32float')
	return g

pd = shader('points_shader', POINTS, -425, 175)
pts = data_top('points', pd, -425, 0)
uniforms(pts, [
	('uP', (U + 'count(parent())', P + 'Seed', "op('null_time')['t']", P + 'Noiseamount')),
	('uSpread', tuple(P + "Spread%s.eval() * " % a + P + "Spreadscale.eval()" for a in 'xyz') + (P + 'Noisescale',)),
	('uRot', (P + "Camrotatex.eval() + float(op('null_time')['rx']) % 360", P + "Camrotatey.eval() + float(op('null_time')['ry']) % 360", P + 'Camrotatez')),
	('uAttr', (U + 'attr_pos(parent(), 0)', U + 'attr_pos(parent(), 1)', U + 'attr_pos(parent(), 2)',
			   P + "Attrstrength.eval() if %sAttractor.eval() else 0" % P)),
	('uAttr2', (P + 'Attrradius', "float(op('null_time')['sw']) % 360 if " + P + "Attractor.eval() else 0",
				"['z', 'y', 'x'].index(%sAttraxis.eval())" % P,
				P + "Attrtwist.eval() if %sAttractor.eval() else 0" % P)),
	('uShuf', (U + "shuffle(parent(), 'idx')", U + "shuffle(parent(), 't')", P + 'Shuffleamount', "0 if %sShuffleevery.eval() == 'off' else 1" % P)),
	('uPulse', (U + 'env(parent())', P + 'Pulsespread')),
])
undock(pts, [pd])

ld = shader('links_shader', LINKS, -250, 175)
lk = data_top('links', ld, -250, 0)
lk.inputConnectors[0].connect(pts)
setpar(lk, 'numcolorbufs', 2)
uniforms(lk, [('uL', (U + 'count(parent())', U + 'links(parent())', U + 'maxdist(parent())', P + 'Mindist'))])
undock(lk, [ld])
lb = make(renderselectTOP, 'links_b', -250, -150)
setpar(lb, 'top', 'links')
setpar(lb, 'bufferindex', 1)

RES = (U + 'size(parent())[0]', U + 'size(parent())[1]')

# líneas
lv = shader('lines_vertex', LINE_V, 0, 325)
lpx = shader('lines_pixel', LINE_P, 175, 325)
lm = make(glslMAT, 'lines_mat', 0, 175)
setpar(lm, 'vdat', lv.name)
setpar(lm, 'pdat', lpx.name)
samplers(lm, [('sPts', 'points'), ('sLinkA', 'links'), ('sLinkB', 'links_b')])
uniforms(lm, [
	('uLine', (P + 'Linewidth.eval() * (1 + %sPulsewidth.eval() * %senv(parent()))' % (P, U), U + 'links(parent())', U + 'maxdist(parent())', P + 'Distfade')),
	('uRes', RES),
	('uCurve', (U + 'curve(parent())', P + 'Curveamount', P + 'Wavefreq', "op('null_time')['ct']")),
	('uCurve2', (P + 'Flowscale',)),
	('uLineCol', (P + 'Linecolorr', P + 'Linecolorg', P + 'Linecolorb',
				  U + 'lineop(parent())')),
	('uDash', (P + 'Dash', P + 'Dashlength', P + 'Gaplength', "op('null_time')['ds'] % 100000")),
])
for m_ in (lm,):
	setpar(m_, 'blending', True)
	setpar(m_, 'srcblend', 'one')
	setpar(m_, 'destblend', 'omsa')
	setpar(m_, 'depthtest', False)
	setpar(m_, 'depthwriting', False)
	setpar(m_, 'cullface', 'neither')
undock(lm, [lv, lpx])

lg = make(geometryCOMP, 'lines_geo', 0, 0)
for o in list(lg.children):
	if o.name != 'strip':
		o.destroy()
st = make(gridSOP, 'strip', 0, 0, parent=lg)
setpar(st, 'rows', 2)
setexpr(st, 'cols', "parent(2).op('util').module.segments(parent(2))")   # dentro del Geo: parent(2). Recta: 2 puntos; con curva, Segments + 1
setpar(st, 'sizex', 1.0)
setpar(st, 'sizey', 1.0)
setpar(st, 'orient', 'xy')
st.render = st.display = True
setpar(lg, 'material', 'lines_mat')
setpar(lg, 'instancing', True)
setpar(lg, 'instancecountmode', 'manual')
setexpr(lg, 'numinstances', U + 'count(parent()) * ' + U + 'links(parent())')
setpar(lg, 'drawpriority', 1)                     # el número más alto se dibuja antes: puntos siempre encima

# puntos
pv = shader('points_vertex', PT_V, 350, 325)
ppx = shader('points_pixel', PT_P, 525, 325)
pm = make(glslMAT, 'points_mat', 350, 175)
setpar(pm, 'vdat', pv.name)
setpar(pm, 'pdat', ppx.name)
samplers(pm, [('sPts', 'points')])
uniforms(pm, [
	('uPt', (P + "Pointsize.eval() * (1 + %sPulsesize.eval() * %senv(parent()))" % (P, U), P + 'Randomrot', 'absTime.seconds % 3600', P + 'Seed')),
	('uSpin', (P + 'Spinmin', P + 'Spinmax')),
	('uFill', (P + 'Pointcolorr', P + 'Pointcolorg', P + 'Pointcolorb', P + 'Fillalpha')),
	('uStroke', (P + 'Strokecolorr', P + 'Strokecolorg', P + 'Strokecolorb', P + 'Strokealpha')),
	('uShape', (U + 'shape(parent())', P + 'Strokewidth')),
])
setpar(pm, 'blending', True)
setpar(pm, 'srcblend', 'one')
setpar(pm, 'destblend', 'omsa')
setpar(pm, 'depthtest', False)
setpar(pm, 'depthwriting', False)
setpar(pm, 'cullface', 'neither')
undock(pm, [pv, ppx])

pgeo = make(geometryCOMP, 'points_geo', 350, 0)
for o in list(pgeo.children):
	if o.name != 'quad':
		o.destroy()
qd = make(rectangleSOP, 'quad', 0, 0, parent=pgeo)
setpar(qd, 'sizex', 1.0)
setpar(qd, 'sizey', 1.0)
qd.render = qd.display = True
setpar(pgeo, 'material', 'points_mat')
setpar(pgeo, 'instancing', True)
setpar(pgeo, 'instancecountmode', 'manual')
setexpr(pgeo, 'numinstances', '0 if parent().par.Pointshape.eval() == "none" else ' + U + 'count(parent())')
setpar(pgeo, 'drawpriority', 0)

cam = make(cameraCOMP, 'cam1', 525, 0)
setexpr(cam, 'tz', P + 'Camdist')
setexpr(cam, 'fov', P + 'Camfov')

rd = make(renderTOP, 'render1', 700, 0)
setpar(rd, 'geometry', 'lines_geo points_geo')
setpar(rd, 'camera', 'cam1')
setpar(rd, 'lights', '')
setpar(rd, 'bgcolora', 0.0)
setpar(rd, 'outputresolution', 'custom')
setexpr(rd, 'resolutionw', RES[0])
setexpr(rd, 'resolutionh', RES[1])
setexpr(rd, 'antialias', P + 'Antialias')
no = make(nullTOP, 'null_out', 875, 0)
no.inputConnectors[0].connect(rd)
o1 = make(outTOP, 'out1', 1050, 0)
o1.inputConnectors[0].connect(no)
o1.par.label = 'plexus'
comp.par.opviewer = './null_out'
# Audio + Modulate comunes (audiomod.install): páginas, red am_*, conversión de la 2.0 y route
ORDER = ['Points', 'Lines', 'Motion', 'Attractor', 'Tempo', 'Audio', 'Camera', 'Output', 'About']
try:
	comp.sortCustomPages(*[n for n in ORDER if n in [x.name for x in comp.customPages]])
except Exception as e:
	print('build1: AVISO, no pude ordenar páginas:', e)
OLD_AUDIO = ['audio_select', 'audio_mono', 'audio_lowpass', 'audio_band', 'audio_rms', 'audio_gain', 'null_audio',
			 'audio_level', 'audio_lag', 'null_level', 'hit_sub', 'hit_logic', 'null_hit', 'exec_hit']
am.install(comp, {'auto_targets': True, 'input': 'in1', 'targets': MOD_T, 'defaults': MOD_DEF, 'pos': (-600, -1300), 'legacy_ops': OLD_AUDIO,
				  'legacy_level': [('Tosens', 'sensitivity', 'mul'), ('Tospread', 'spreadscale', 'mul'), ('Tonoise', 'noiseamount', 'mul'),
								   ('Tosize', 'pointsize', 'mul'), ('Tolineop', 'lineopacity', 'fade'), ('Toattract', 'attrstrength', 'mul')]})
print('build1: hecho')
