# shapemaskFX — build2: Motion, Change (morph a beat o golpe), reloj común, audio común y Modulate
# Ejecutar DENTRO del COMP, después de build1 (si se re-ejecuta build1, volver a ejecutar este). Idempotente;
# conserva los valores del panel. build2.py se monta con assemble.py (libclock, audiomod y shader incluidos).
#
#   beat_rate → beat_speed ┐ beat_lib (libclock) ┴→ beat_src → null_beats → util (giro, saltos, Pulse, Move)
#   in2 → am_* (audiomod) → Audio + Modulate de 6 slots
#   anim_exec (solo con Change o con un slot sobre la geometría) → chg (Constant CHOP) → geo (33 filas: A y B)

comp = me.parent()
VERSION = '1.0.0'
SLOTS_ = 'ABCD'

def setpar(o, name, val):
	p = getattr(o.par, name, None)
	if p is None:
		print('build2: AVISO, {} no tiene par {}'.format(o.path, name))
		return None
	p.val = val
	return p

def setexpr(o, name, expr):
	p = getattr(o.par, name, None)
	if p is None:
		print('build2: AVISO, {} no tiene par {}'.format(o.path, name))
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

def num(pg, kind, name, label, default, lo, hi, clamp=(False, False)):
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

def pulse(pg, name, label):
	p, new = _get(name, lambda: pg.appendPulse(name, label=label))
	p.label = label
	return p

def text(pg, name, label, default):
	p, new = _get(name, lambda: pg.appendStr(name, label=label))
	p.label = label
	p.default = default
	if new:
		p.val = default
	return p

def enable(name, expr):
	getattr(comp.par, name).enableExpr = expr

if comp.op('glsl_mask') is None:
	raise Exception('build2: ejecuta antes build1')

# ---------------------------------------------------------------------------
# 1. Parámetros
# ---------------------------------------------------------------------------
EV = ['0.25', '0.5', '1', '2', '4', '8', '16', '32']
EVL = ['1/4', '1/2', '1', '2', '4', '8', '16', '32']
ON = (['off', 'beat', 'hit'], ['Off', 'Beats', 'Audio Hit'])
NAMES_P = comp.par.Ashape.menuNames
LABELS_P = comp.par.Ashape.menuLabels

for s in SLOTS_:
	pg = page('Shape ' + s)
	toggle(pg, s + 'motion', 'Follow Motion', True)
	toggle(pg, s + 'change', 'Follow Change', True)
	menu(pg, s + 'morphto', 'Morph To', NAMES_P, LABELS_P, 'circle')
	num(pg, 'f', s + 'morph', 'Morph', 0.0, 0.0, 1.0, (True, True))
	try:
		pg.sort(*[s + n for n in ('on', 'op', 'shape', 'size', 'width', 'height', 'posx', 'posy', 'rotate', 'round',
								   'sides', 'inner', 'thick', 'aperture', 'exponent', 'turns', 'morphto', 'morph',
								   'motion', 'change')])
	except Exception as e:
		print('build2: AVISO, orden de Shape {}: {}'.format(s, e))
	getattr(comp.par, s + 'motion').startSection = True
	getattr(comp.par, s + 'morphto').startSection = True
	manual = "me.par.{0}on and not (me.par.Change != 'off' and me.par.{0}change)".format(s)
	for n_ in ('shape', 'morphto', 'morph'):
		enable(s + n_, manual)
	enable(s + 'motion', 'me.par.{}on'.format(s))
	enable(s + 'change', 'me.par.{}on'.format(s))

pg = page('Motion')
num(pg, 'f', 'Spin', 'Spin (deg/beat)', 0.0, -90.0, 90.0)
menu(pg, 'Stepon', 'Spin Step', ON[0], ON[1], 'off')
menu(pg, 'Stepevery', 'Step Every (beats)', EV, EVL, '1')
num(pg, 'f', 'Stepangle', 'Step Angle (deg)', 45.0, -180.0, 180.0)
num(pg, 'f', 'Stepease', 'Step Ease (of interval)', 0.25, 0.0, 1.0, (True, True))
menu(pg, 'Pulseon', 'Pulse', ON[0], ON[1], 'off')
menu(pg, 'Pulseevery', 'Pulse Every (beats)', EV, EVL, '1')
num(pg, 'f', 'Pulsedecay', 'Pulse Decay (of interval)', 0.7, 0.05, 1.0, (True, True))
num(pg, 'f', 'Pulsesize', 'Pulse Size', 0.25, -1.0, 1.0)
num(pg, 'f', 'Pulseborder', 'Pulse Border Width', 1.0, 0.0, 4.0)
menu(pg, 'Movemode', 'Move', ['off', 'circle', 'eight', 'wander', 'jump'],
	 ['Off', 'Circle', 'Figure 8', 'Wander', 'Random Jump'], 'off')
menu(pg, 'Moveevery', 'Move Every (beats)', EV, EVL, '4')
toggle(pg, 'Moveonhit', 'Jump on Audio Hit', False)
num(pg, 'f', 'Movex', 'Move Range X', 0.6, 0.0, 1.0)
num(pg, 'f', 'Movey', 'Move Range Y', 0.6, 0.0, 1.0)
num(pg, 'f', 'Moveglide', 'Jump Glide (of interval)', 0.0, 0.0, 1.0, (True, True))
num(pg, 'f', 'Moverot', 'Jump Rotate (deg)', 0.0, 0.0, 180.0)
num(pg, 'i', 'Moveseed', 'Seed', 1, 0, 999)
for n_ in ('Stepevery', 'Stepangle', 'Stepease'):
	enable(n_, "me.par.Stepon != 'off'")
for n_ in ('Pulseevery', 'Pulsedecay', 'Pulsesize', 'Pulseborder'):
	enable(n_, "me.par.Pulseon != 'off'")
for n_ in ('Moveevery', 'Movex', 'Movey'):
	enable(n_, "me.par.Movemode != 'off'")
for n_ in ('Moveonhit', 'Moveglide', 'Moverot'):
	enable(n_, "me.par.Movemode == 'jump'")

pg = page('Change')
menu(pg, 'Change', 'Change Shape', ON[0], ON[1], 'off')
menu(pg, 'Changeevery', 'Every (beats)', EV, EVL, '4')
menu(pg, 'Changeset', 'Shapes', ['all', 'basic', 'polygons', 'stars', 'curves', 'signs', 'list'],
	 ['All', 'Basic', 'Polygons', 'Stars & Gears', 'Curves', 'Signs', 'My List'], 'all')
text(pg, 'Changelist', 'My List (names)', 'circle square triangle star')
menu(pg, 'Changeorder', 'Order', ['random', 'sequence'], ['Random', 'Sequence'], 'random')
num(pg, 'f', 'Changeglide', 'Morph Time (of interval)', 0.35, 0.0, 1.0, (True, True))
pulse(pg, 'Changenext', 'Next Shape')
for n_ in ('Changeevery', 'Changeset', 'Changeorder', 'Changeglide', 'Changenext'):
	enable(n_, "me.par.Change != 'off'")
enable('Changelist', "me.par.Change != 'off' and me.par.Changeset == 'list'")

pg = page('Tempo')
toggle(pg, 'Animate', 'Animate', True)
menu(pg, 'Sync', 'Sync', ['timeline', 'manual', 'free'], ['Timeline Tempo', 'Manual BPM', 'Free (seconds)'], 'timeline')
num(pg, 'f', 'Bpm', 'Manual BPM', 124.0, 40.0, 200.0, (True, False))
pulse(pg, 'Resync', 'Resync')
enable('Bpm', "me.par.Sync == 'manual'")
print('build2: parámetros OK')

# ---------------------------------------------------------------------------
# 2. util, reloj, geometría y ticks
# ---------------------------------------------------------------------------
UTIL = '''# util de shapemaskFX: lienzo sin entrada, reloj, movimiento (lo que leen los uniforms) y cambio de figura.
# Solo se lee el reloj cuando algo lo usa: con todo quieto el GLSL no vuelve a cocinar.
import math

NAMES = ['circle', 'ellipse', 'semicircle', 'arc', 'ring', 'sector', 'line', 'cross', 'xmark', 'triangle', 'square',
		 'rectangle', 'rhombus', 'trapezoid', 'parallelogram', 'polygon', 'star', 'sunburst', 'gear', 'superellipse',
		 'flower', 'heart', 'drop', 'moon', 'lens', 'capsule', 'spiral', 'infinity', 'arrow', 'chevron']
SETS = {'all': NAMES,
		'basic': ['circle', 'ellipse', 'semicircle', 'arc', 'ring', 'sector', 'line', 'cross', 'xmark'],
		'polygons': ['triangle', 'square', 'rectangle', 'rhombus', 'trapezoid', 'parallelogram', 'polygon'],
		'stars': ['star', 'sunburst', 'gear'],
		'curves': ['superellipse', 'flower', 'heart', 'drop', 'moon', 'lens', 'capsule', 'spiral', 'infinity'],
		'signs': ['cross', 'xmark', 'arrow', 'chevron']}
GEO_PARS = ('width', 'height', 'round', 'sides', 'inner', 'thick', 'aperture', 'morph')
STATE = {}

def state(comp):
	return STATE.setdefault(comp.path, {})

def canvas(comp):
	win = op('/perform')
	c = win.par.winop.eval() if win is not None else None
	if c is not None and hasattr(c.par, 'w'):
		return int(c.par.w.eval()), int(c.par.h.eval())
	return 1920, 1080

def am(comp):
	return comp.op('audiomod').module

def val(comp, name):
	return am(comp).val(comp, name)

def rate(comp):
	if not comp.par.Animate.eval():
		return 0.0
	mode = comp.par.Sync.eval()
	if mode == 'manual':
		return max(comp.par.Bpm.eval(), 1.0) / 60.0
	if mode == 'free':
		return 1.0
	try:
		return float(op('/local/time').par.tempo.eval()) / 60.0
	except Exception:
		return 2.0

def bps(comp):
	return rate(comp)

def beats(comp):
	n = comp.op('null_beats')
	return float(n[0].eval()) if n is not None and n.numChans else 0.0

def event(comp, every, hit):
	# (nº de disparo, fase en intervalos de Every). Con golpe: el nº de golpe y el tiempo desde él; sin audio, beats
	ev = max(float(every), 0.0625)
	if hit and am(comp).hits_live(comp):
		since = am(comp).hit_age(comp) * rate(comp)
		return am(comp).hit_count(comp), min(max(since / ev, 0.0), 1.0)
	b = beats(comp) / ev
	k = math.floor(b)
	return int(k), b - k

def smooth(x):
	x = min(max(x, 0.0), 1.0)
	return x * x * (3.0 - 2.0 * x)

def rnd(k, salt, seed):
	h = (int(k) * 374761393 + int(salt) * 668265263 + int(seed) * 2246822519) & 0xFFFFFFFF
	h = ((h ^ (h >> 13)) * 1274126177) & 0xFFFFFFFF
	h ^= h >> 16
	return (h & 0xFFFFFF) / float(0x1000000)

def pulse_env(comp):
	mode = comp.par.Pulseon.eval()
	if mode == 'off':
		return 0.0
	k, ph = event(comp, comp.par.Pulseevery.eval(), mode == 'hit')
	d = max(comp.par.Pulsedecay.eval(), 0.05)
	return max(0.0, 1.0 - ph / d) ** 2

def move(comp):
	# (x, y, giro en grados) que se suman a Position y Rotate de las figuras con Follow Motion
	mode = comp.par.Movemode.eval()
	if mode == 'off':
		return 0.0, 0.0, 0.0
	rx, ry = comp.par.Movex.eval(), comp.par.Movey.eval()
	every = comp.par.Moveevery.eval()
	if mode == 'jump':
		seed = comp.par.Moveseed.eval()
		k, ph = event(comp, every, comp.par.Moveonhit.eval())
		def spot(i):
			return ((rnd(i, 1, seed) * 2 - 1) * rx, (rnd(i, 2, seed) * 2 - 1) * ry,
					(rnd(i, 3, seed) * 2 - 1) * comp.par.Moverot.eval())
		b = spot(k)
		g = comp.par.Moveglide.eval()
		if g <= 0.0:
			return b
		a, t = spot(k - 1), smooth(ph / g)
		return tuple(x + (y - x) * t for x, y in zip(a, b))
	t = beats(comp) / max(float(every), 0.0625) * 2.0 * math.pi
	if mode == 'circle':
		return math.cos(t) * rx, math.sin(t) * ry, 0.0
	if mode == 'eight':
		return math.sin(t) * rx, math.sin(2.0 * t) * ry * 0.5, 0.0
	return ((math.sin(t) + 0.5 * math.sin(t * 2.31 + 1.7)) / 1.5 * rx,
			(math.sin(t * 1.37 + 4.2) + 0.5 * math.sin(t * 2.89 + 0.6)) / 1.5 * ry, 0.0)

def follows(comp, s):
	return comp.par[s + 'on'].eval() and comp.par[s + 'motion'].eval()

def size(comp, s):
	v = val(comp, s + 'size')
	if comp.par.Pulseon.eval() != 'off' and follows(comp, s):
		v *= max(0.0, 1.0 + comp.par.Pulsesize.eval() * pulse_env(comp))
	return v

def rotation(comp, s):
	a = val(comp, s + 'rotate')
	if follows(comp, s):
		if comp.par.Spin.eval():
			a += comp.par.Spin.eval() * beats(comp)
		mode = comp.par.Stepon.eval()
		if mode != 'off':
			k, ph = event(comp, comp.par.Stepevery.eval(), mode == 'hit')
			ease = comp.par.Stepease.eval()
			t = smooth(ph / ease) if ease > 0.0 else 1.0
			a += comp.par.Stepangle.eval() * (k - 1 + t)
		a += move(comp)[2]
	return math.radians(math.fmod(a, 360.0))

def posx(comp, s):
	return val(comp, s + 'posx') + (move(comp)[0] if follows(comp, s) else 0.0)

def posy(comp, s):
	return val(comp, s + 'posy') + (move(comp)[1] if follows(comp, s) else 0.0)

def border(comp):
	v = val(comp, 'Borderwidth')
	if comp.par.Pulseon.eval() != 'off':
		v *= 1.0 + comp.par.Pulseborder.eval() * pulse_env(comp)
	return v

# ---- cambio de figura ----
def shape_list(comp):
	s = comp.par.Changeset.eval()
	if s == 'list':
		words = comp.par.Changelist.eval().replace(',', ' ').lower().split()
		return [w for w in words if w in NAMES] or ['circle']
	return SETS.get(s, NAMES)

def change(comp):
	# avanza una vez por disparo nuevo; devuelve ({figura: (anterior, actual)}, morph 0..1)
	st = state(comp)
	lst = shape_list(comp)
	mode = comp.par.Change.eval()
	k, ph = event(comp, comp.par.Changeevery.eval(), mode == 'hit')
	if 'k' not in st:
		st.update(k=k, n=0, pairs={})
	pairs = st['pairs']
	for s in 'ABCD':
		if s not in pairs:
			now = comp.par[s + 'shape'].eval()
			pairs[s] = (now, now)
	extra = st.get('next', 0)
	if k != st['k'] or extra:
		st['k'] = k
		st['next'] = 0
		st['n'] = st.get('n', 0) + 1
		for i, s in enumerate('ABCD'):
			cur = pairs[s][1]
			if comp.par.Changeorder.eval() == 'sequence':
				j = lst.index(cur) if cur in lst else -1
				new = lst[(j + 1) % len(lst)]
			else:
				pool = [x for x in lst if x != cur] or lst
				new = pool[int(rnd(st['n'], 7 + i, comp.par.Moveseed.eval()) * len(pool)) % len(pool)]
			pairs[s] = (cur, new)
		if extra:
			st['t0'] = absTime.seconds
	g = comp.par.Changeglide.eval()
	if 't0' in st:                      # Next a mano: el morph va desde la pulsación
		ph = (absTime.seconds - st['t0']) * max(rate(comp), 0.01) / max(float(comp.par.Changeevery.eval()), 0.0625)
		if ph >= g:
			del st['t0']
			ph = 1.0
	m = smooth(ph / g) if g > 0.0 else 1.0
	return pairs, round(m, 3)

def shapes(comp, s):
	# lo que dibuja geo: (figura A, figura B, mezcla)
	if comp.par.Change.eval() != 'off' and comp.par[s + 'change'].eval():
		st = state(comp)
		if s in st.get('pairs', {}):
			a, b = st['pairs'][s]
			return a, b, (1.0 if a == b else st.get('m', 1.0))
	return comp.par[s + 'shape'].eval(), comp.par[s + 'morphto'].eval(), min(max(val(comp, s + 'morph'), 0.0), 1.0)

def modded_geo(comp):
	a = am(comp)
	return [s + n for s in 'ABCD' for n in GEO_PARS if a.modded(comp, (s + n).capitalize())]

def bump(comp):
	st = state(comp)
	st['ver'] = st.get('ver', 0) + 1
	comp.op('chg').par.const0value = st['ver'] % 65536

def tick(comp):
	on = comp.par.Change.eval() != 'off'
	pairs, m = change(comp) if on else ({}, 0.0)
	st = state(comp)
	st['m'] = m
	mods = tuple(round(val(comp, n.capitalize()), 4) for n in modded_geo(comp))
	key = (on, tuple(sorted(pairs.items())), m, mods)
	if st.get('key') != key:
		st['key'] = key
		bump(comp)

def refresh(comp):
	# activa el tick solo cuando hace falta
	ex = comp.op('anim_exec')
	live = comp.par.Change.eval() != 'off' or bool(modded_geo(comp))
	ex.par.framestart = live
	st = state(comp)
	if comp.par.Change.eval() == 'off':
		for k in ('k', 'pairs', 't0', 'm'):
			st.pop(k, None)
	st.pop('key', None)
	bump(comp)
'''

def code(name, txt, x, y, lang='python'):
	d = make(textDAT, name, x, y)
	d.par.language = lang
	d.text = txt
	return d

code('util', UTIL, -350, 300)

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

br = make(constantCHOP, 'beat_rate', -350, 600)
setpar(br, 'const0name', 'rate')
setexpr(br, 'const0value', "op('util').module.rate(parent())")
bs = make(speedCHOP, 'beat_speed', -175, 600)
connect(bs, 0, br)
code('libclock', LIBCLOCK, 175, 475)
bl = make(constantCHOP, 'beat_lib', -175, 475)
setpar(bl, 'const0name', 'rate')
setexpr(bl, 'const0value', "op('libclock').module.held(parent(), op('beat_rate')[0].eval() > 0)")
bw = make(switchCHOP, 'beat_src', 0, 600)
connect(bw, 0, bs)
connect(bw, 1, bl)
setexpr(bw, 'index', "1 if parent().par.Sync.eval() == 'timeline' else 0")
nb = make(nullCHOP, 'null_beats', 175, 600)
connect(nb, 0, bw)
setpar(nb, 'cooktype', 'always')

chg = make(constantCHOP, 'chg', -175, -150)
setpar(chg, 'const0name', 'ver')

GEO = '''# geo de shapemaskFX (contornos de shapeGEN). Textura 1024 × 33, figura i = 0..3:
#   filas 4i .. 4i+3: contornos (A: 2 filas, B: 2 filas, solo al mezclar abierta con cerrada)
#     texel 0 = (nº de vértices, longitud, abierta, medio grosor), texel 1.. = (x, y, longitud acumulada)
#   filas 16 + fila: caja de cada tramo de CH segmentos
#   fila 32: texel i = (encendida, radio máximo, mezcla A → B por distancia, 0)
import math
import numpy as np
W = 1024
TAU = 2.0 * math.pi
OPEN = ('arc', 'line', 'spiral', 'infinity', 'chevron')
MN = 256
CH = 16
CACHE = {}

def arr(pts):
	return np.asarray(pts, dtype=np.float64)

def circ(r, a0=90.0, a1=450.0, n=128, cx=0.0, cy=0.0, ry=None):
	a = np.radians(np.linspace(a0, a1, n))
	return np.stack([cx + r * np.cos(a), cy + (r if ry is None else ry) * np.sin(a)], axis=1)

def ring_pts(angles, radii):
	a = np.radians(arr(angles))
	r = arr(radii)
	return np.stack([r * np.cos(a), r * np.sin(a)], axis=1)

def shape_loops(name, P):
	# -> (lista de contornos, medio grosor si es abierta)
	n, inner, th, ap = P['sides'], P['inner'], P['thick'], P['aper']
	hw = 0.02 + 0.3 * th
	if name == 'circle':
		return [circ(1.0)], 0.0
	if name == 'ellipse':
		return [circ(1.0, ry=0.62)], 0.0
	if name == 'semicircle':
		return [circ(1.0, 0.0, 180.0, 96, cy=-0.5)], 0.0
	if name == 'ring':
		return [circ(1.0), circ(min(max(inner, 0.02), 0.98))], 0.0
	if name == 'arc':
		a = min(ap, 360.0)
		return [circ(1.0 - hw, 90.0 - a / 2, 90.0 + a / 2, max(8, int(a / 360.0 * 160) + 2))], hw
	if name == 'sector':
		k = min(inner, 0.98)
		if ap >= 359.9:
			return ([circ(1.0), circ(k)] if k > 0.01 else [circ(1.0)]), 0.0
		m = max(8, int(ap / 360.0 * 128) + 2)
		out = circ(1.0, 90.0 - ap / 2, 90.0 + ap / 2, m)
		back = circ(k, 90.0 + ap / 2, 90.0 - ap / 2, m) if k > 0.01 else arr([[0.0, 0.0]])
		return [np.concatenate([out, back])], 0.0
	if name == 'line':
		return [arr([[-(1.0 - hw), 0.0], [1.0 - hw, 0.0]])], hw
	if name in ('cross', 'xmark'):
		t = 0.04 + 0.45 * th
		p = arr([[-t, t], [-t, 1], [t, 1], [t, t], [1, t], [1, -t], [t, -t], [t, -1], [-t, -1], [-t, -t],
				 [-1, -t], [-1, t]])[::-1]
		if name == 'xmark':
			c = math.sqrt(0.5)
			p = p @ arr([[c, c], [-c, c]])
		return [p], 0.0
	if name == 'triangle':
		p = ring_pts([90, 210, 330], [1, 1, 1])
		p[:, 1] -= 0.25
		return [p], 0.0
	if name == 'square':
		return [arr([[0.8, -0.8], [0.8, 0.8], [-0.8, 0.8], [-0.8, -0.8]])], 0.0
	if name == 'rectangle':
		return [arr([[1, -0.6], [1, 0.6], [-1, 0.6], [-1, -0.6]])], 0.0
	if name == 'rhombus':
		return [arr([[0.7, 0], [0, 1], [-0.7, 0], [0, -1]])], 0.0
	if name == 'trapezoid':
		return [arr([[1, -0.65], [inner, 0.65], [-inner, 0.65], [-1, -0.65]])], 0.0
	if name == 'parallelogram':
		s = inner * 0.8 - 0.0
		return [arr([[1 - s, -0.6], [1, 0.6], [-1 + s, 0.6], [-1, -0.6]])], 0.0
	if name == 'polygon':
		return [ring_pts(90 + np.arange(n) * 360.0 / n, np.ones(n))], 0.0
	if name == 'star':
		a = 90 + np.arange(2 * n) * 180.0 / n
		r = np.where(np.arange(2 * n) % 2 == 0, 1.0, max(inner, 0.03))
		return [ring_pts(a, r)], 0.0
	if name == 'sunburst':
		step = 360.0 / n
		k = min(max(inner, 0.05), 0.95)
		ang, rad = [], []
		for i in range(n):
			c = 90 + i * step
			for d, r in ((-0.34, k), (-0.13, 1.0), (0.0, 1.0), (0.13, 1.0), (0.34, k), (0.5, k)):
				ang.append(c + d * step)
				rad.append(r)
		return [ring_pts(ang, rad)], 0.0
	if name == 'gear':
		step = 360.0 / n
		ang, rad = [], []
		for i in range(n):
			c = 90 + i * step
			for d, r in ((-0.32, 0.78), (-0.2, 1.0), (0.0, 1.0), (0.2, 1.0), (0.32, 0.78), (0.5, 0.78)):
				ang.append(c + d * step)
				rad.append(r)
		loops = [ring_pts(ang, rad)]
		if inner > 0.01:
			loops.append(circ(0.7 * inner))
		return loops, 0.0
	if name == 'superellipse':
		a = np.linspace(0, TAU, 161)[:-1] + math.pi / 2
		e = 2.0 / P['exp']
		c, s = np.cos(a), np.sin(a)
		return [np.stack([np.sign(c) * np.abs(c) ** e, np.sign(s) * np.abs(s) ** e], axis=1)], 0.0
	if name == 'flower':
		m = n * 32
		a = np.arange(m) * TAU / m
		k = min(max(inner, 0.05), 0.95)
		r = k + (1.0 - k) * np.abs(np.cos(a * n / 2.0))
		return [np.stack([r * np.cos(a + math.pi / 2), r * np.sin(a + math.pi / 2)], axis=1)], 0.0
	if name == 'heart':
		t = np.linspace(0, TAU, 161)[:-1]
		x = 16 * np.sin(t) ** 3
		y = 13 * np.cos(t) - 5 * np.cos(2 * t) - 2 * np.cos(3 * t) - np.cos(4 * t)
		return [np.stack([-x / 16.0, (y + 2.5) / 16.0], axis=1)], 0.0
	if name == 'drop':
		t = np.linspace(0, TAU, 161)[:-1]
		return [np.stack([-0.92 * np.sin(t) * np.sin(t / 2), np.cos(t)], axis=1)], 0.0
	if name == 'moon':
		d = 0.25 + 1.35 * inner
		a0 = math.degrees(math.acos(d / 2.0))
		out = circ(1.0, a0, 360.0 - a0, 128)
		back = circ(1.0, 180.0 + a0, 180.0 - a0, 96, cx=d)
		p = np.concatenate([out, back[1:-1]])
		p[:, 0] -= (p[:, 0].min() + p[:, 0].max()) / 2.0
		return [p], 0.0
	if name == 'lens':
		w = min(max(inner, 0.08), 1.0)
		R = (1.0 + w * w) / (2.0 * w)
		a = math.degrees(math.asin(1.0 / R)) if w < 1.0 else 90.0
		right = circ(R, -a, a, 80, cx=-(R - w))
		left = circ(R, 180 - a, 180 + a, 80, cx=R - w)
		return [np.concatenate([right, left[1:-1]])], 0.0
	if name == 'capsule':
		h = 0.08 + 0.6 * th
		c = 1.0 - h
		return [np.concatenate([circ(h, -90, 90, 48, cx=c), circ(h, 90, 270, 48, cx=-c)])], 0.0
	if name == 'spiral':
		turns = P['turns']
		hws = hw * min(1.0, 1.4 / turns)
		t = np.linspace(0, 1, int(48 * turns) + 2)
		a = math.pi / 2 + t * turns * TAU
		r = t * (1.0 - hws)
		return [np.stack([r * np.cos(a), r * np.sin(a)], axis=1)], hws
	if name == 'infinity':
		hwi = hw * 0.6
		t = np.linspace(0, TAU, 193) + math.pi / 2
		den = 1.0 + np.sin(t) ** 2
		return [np.stack([np.cos(t) / den, np.sin(t) * np.cos(t) / den], axis=1) * (1.0 - hwi)], hwi
	if name == 'arrow':
		s = 0.05 + 0.4 * th
		hh = min(1.0, s + 0.4)
		return [arr([[-1, -s], [0.15, -s], [0.15, -hh], [1, 0], [0.15, hh], [0.15, s], [-1, s]])], 0.0
	if name == 'chevron':
		k = 1.0 - hw
		return [arr([[-0.5 * k, 0.9 * k], [0.45 * k, 0.0], [-0.5 * k, -0.9 * k]])], hw
	return [circ(1.0)], 0.0

def dedupe(p, closed):
	if len(p) > 1:
		keep = np.concatenate([[True], np.hypot(*np.diff(p, axis=0).T) > 1e-7])
		p = p[keep]
	if closed and len(p) > 2 and np.hypot(*(p[0] - p[-1])) < 1e-7:
		p = p[:-1]
	return p

def rounded(p, rad, closed):
	# esquinas (giro > 20 grados) cambiadas por una curva; el recorte, como mucho media arista
	if rad <= 0.0 or len(p) < 3:
		return p
	a = np.roll(p, 1, axis=0) - p
	b = np.roll(p, -1, axis=0) - p
	la = np.hypot(a[:, 0], a[:, 1])
	lb = np.hypot(b[:, 0], b[:, 1])
	turn = math.pi - np.arccos(np.clip((a * b).sum(axis=1) / np.maximum(la * lb, 1e-12), -1, 1))
	t = np.linspace(0, 1, 9 if len(p) <= 24 else 5)[:, None]
	out = []
	for i in range(len(p)):
		if turn[i] < 0.35 or (not closed and i in (0, len(p) - 1)):
			out.append(p[i:i + 1])
			continue
		d = min(rad, la[i] * 0.5, lb[i] * 0.5)
		s = p[i] + a[i] / la[i] * d
		e = p[i] + b[i] / lb[i] * d
		out.append((1 - t) ** 2 * s + 2 * (1 - t) * t * p[i] + t ** 2 * e)
	return dedupe(np.concatenate(out), closed)

def build(name, P, sx, sy, rnd):
	raw, hw = shape_loops(name, P)
	isopen = name in OPEN
	loops = []
	for p in raw:
		closed = not isopen
		p = dedupe(p.astype(np.float64), closed)
		p = p * arr([sx, sy])
		p = rounded(p, rnd * 0.45, closed)
		if closed:
			x, y = p[:, 0], p[:, 1]
			if np.sum(x * np.roll(y, -1) - np.roll(x, -1) * y) < 0:
				p = p[::-1]
		if closed or name == 'infinity':
			if np.hypot(*(p[0] - p[-1])) > 1e-7:
				p = np.concatenate([p, p[:1]])
		loops.append(p[:W - 1])
	return loops, isopen, hw * min(sx, sy)

def cumlen(p):
	return np.concatenate([[0.0], np.cumsum(np.hypot(*np.diff(p, axis=0).T))])

def from_top(p):
	# contorno cerrado (último = primero): empieza en el corte más alto con la vertical del centro
	q = p[:-1]
	cx = (q[:, 0].min() + q[:, 0].max()) / 2.0
	a, b = p[:-1], p[1:]
	dx = b[:, 0] - a[:, 0]
	hit = ((a[:, 0] - cx) * (b[:, 0] - cx) <= 0) & (np.abs(dx) > 1e-9)
	if not hit.any():
		return p
	idx = np.nonzero(hit)[0]
	t = (cx - a[idx, 0]) / dx[idx]
	pts = a[idx] + (b[idx] - a[idx]) * t[:, None]
	k = int(np.argmax(pts[:, 1]))
	i = idx[k]
	return np.concatenate([pts[k:k + 1], p[i + 1:-1], p[:i + 1], pts[k:k + 1]])

def resample(p, n):
	L = cumlen(p)
	s = np.linspace(0, L[-1], n)
	return np.stack([np.interp(s, L, p[:, 0]), np.interp(s, L, p[:, 1])], axis=1)

def pair(loops_a, loops_b, isopen):
	out_a, out_b = [], []
	for i in range(max(len(loops_a), len(loops_b))):
		both = []
		for mine, other in ((loops_a, loops_b), (loops_b, loops_a)):
			if i < len(mine):
				p = mine[i] if isopen else from_top(mine[i])
				both.append(resample(p, MN))
			else:
				q = other[i]
				both.append(np.tile((q.min(axis=0) + q.max(axis=0)) / 2.0, (MN, 1)))
		out_a.append(both[0])
		out_b.append(both[1])
	return out_a, out_b


def write(tex, row, loops, isopen, hw):
	for i in range(2):
		if i >= len(loops):
			continue
		p = loops[i]
		n = len(p)
		L = cumlen(p)
		tex[row + i, 0] = (n, L[-1], 1.0 if isopen else 0.0, hw)
		tex[row + i, 1:n + 1, 0] = p[:, 0]
		tex[row + i, 1:n + 1, 1] = p[:, 1]
		tex[row + i, 1:n + 1, 2] = L
		for j in range(0, max(n - 1, 0), CH):
			q = p[j:j + CH + 1]
			tex[16 + row + i, j // CH] = (q[:, 0].min(), q[:, 1].min(), q[:, 0].max(), q[:, 1].max())

def cached(name, P, sx, sy, rnd):
	key = (name, sx, sy, rnd) + tuple(sorted(P.items()))
	hit = CACHE.get(key)
	if hit is None:
		if len(CACHE) > 160:
			CACHE.clear()
		hit = CACHE[key] = build(name, P, sx, sy, rnd)
	return hit

def onSetupParameters(scriptOp):
	return

def onCook(scriptOp):
	comp = scriptOp.parent()
	util = comp.op('util').module
	comp.op('chg')['ver'][0]        # dependencia: anim_exec avisa (cambio de figura y geometría modulada)
	tex = np.zeros((33, W, 4), dtype=np.float32)
	for i, s in enumerate('ABCD'):
		if not getattr(comp.par, s + 'on').eval():
			continue
		v = lambda n: float(util.val(comp, s + n))
		P = {'sides': min(max(int(round(v('sides'))), 3), 32), 'inner': round(v('inner'), 4),
			 'thick': round(v('thick'), 4), 'aper': round(v('aperture'), 3),
			 'exp': round(float(getattr(comp.par, s + 'exponent').eval()), 3),
			 'turns': round(float(getattr(comp.par, s + 'turns').eval()), 3)}
		sx, sy = max(round(v('width'), 4), 0.02), max(round(v('height'), 4), 0.02)
		rnd = round(v('round'), 4)
		sa, sb, m = util.shapes(comp, s)
		A = cached(sa, P, sx, sy, rnd) if m < 1.0 else None
		B = cached(sb, P, sx, sy, rnd) if m > 0.0 else None
		mix = 0.0
		if A is None or B is None:
			loops, isopen, hw = A or B
			write(tex, 4 * i, loops, isopen, hw)
			used = [(loops, hw)]
		elif A[1] == B[1]:
			la, lb = pair(A[0], B[0], A[1])
			loops = [a * (1 - m) + b * m for a, b in zip(la, lb)]
			hw = A[2] * (1 - m) + B[2] * m
			write(tex, 4 * i, loops, A[1], hw)
			used = [(loops, hw)]
		else:
			write(tex, 4 * i, A[0], A[1], A[2])
			write(tex, 4 * i + 2, B[0], B[1], B[2])
			mix = m
			used = [(A[0], A[2]), (B[0], B[2])]
		radius = max(float(np.hypot(p[:, 0], p[:, 1]).max()) + hw for loops, hw in used for p in loops)
		tex[32, i] = (1.0, radius, mix, 0.0)
	scriptOp.copyNumpyArray(tex)
'''
code('geo_script', GEO, 0, 150)

SHADER = '''// shapemaskFX: distancia con signo a cada figura (textura geo) en px → operaciones en orden → máscara.
uniform vec4 uR;    // ancho, alto (px de salida), Feather, Grow
uniform vec4 uA;    // figura A: Size, Rotate (rad), Position X, Position Y
uniform vec4 uB;
uniform vec4 uC;
uniform vec4 uD;
uniform vec4 uOp;   // operación de cada figura (0 add, 1 subtract, 2 intersect, 3 exclude)
uniform vec4 uM;    // Invert, Outside (0 transparent, 1 color, 2 dim, 3 in3), Dim, -
uniform vec4 uOc;   // color de fuera
uniform vec4 uBd;   // Border on, Width (px), Align (0 center, 1 inside, 2 outside), -
uniform vec4 uBc;
layout(location = 0) out vec4 fragColor;
layout(location = 1) out vec4 fragMask;

// Shape() de shapeGEN pide el recorte (Trim): aquí siempre entero
#define uTr vec4(0.0, 1.0, 0.0, 0.0)
const int CH = 16;

vec4 G(int x, int y) { return texelFetch(sTD2DInputs[1], ivec2(x, y), 0); }

// figura de las filas row, row + 1 en el punto p (unidades locales).
// sdF = relleno; sdS = trazo (con trim); s = posición 0..1 a lo largo; len = longitud de ese contorno
// cap = distancia a partir de la que da igual el valor exacto (fuera del alcance del trazo y del borde)
void Shape(int row, vec2 p, float cap, out float sdF, out float sdS, out float s, out float len) {
	bool inside = false;
	s = 0.0;
	len = 1.0;
	vec4 meta0 = G(0, row);
	bool isOpen = meta0.z > 0.5;
	float hw = meta0.w;
	float dFull = cap + hw, dTrim = cap + hw;
	float span = uTr.y - uTr.x;
	bool whole = span >= 1.0;
	float A = fract(uTr.x + uTr.z);
	float B = A + max(span, 0.0);
	for (int k = 0; k < 2; k++) {
		vec4 meta = G(0, row + k);
		int n = int(meta.x + 0.5);
		float total = meta.y;
		if (n < 2 || total < 1e-5) continue;
		for (int j = 0; j * CH < n - 1; j++) {
			int i0 = 1 + j * CH, i1 = min(i0 + CH, n);
			vec4 box = G(j, 16 + row + k);
			vec2 q = max(max(box.xy - p, p - box.zw), 0.0);
			bool cross = p.y >= box.y && p.y < box.w && p.x < box.z;    // el rayo a la derecha puede cortar el tramo
			if (dot(q, q) >= dTrim * dTrim) {
				if (!cross) continue;
				if (p.x < box.x) {                                       // toda la caja a la derecha: bastan los extremos
					if ((G(i0, row + k).y > p.y) != (G(i1, row + k).y > p.y)) inside = !inside;
					continue;
				}
			}
			vec4 a = G(i0, row + k);
			for (int i = i0 + 1; i <= i1; i++) {
				vec4 b = G(i, row + k);
				vec2 pa = p - a.xy, ba = b.xy - a.xy;
				float h = clamp(dot(pa, ba) / max(dot(ba, ba), 1e-12), 0.0, 1.0);
				float d = length(pa - ba * h);
				dFull = min(dFull, d);
				if ((a.y > p.y) != (b.y > p.y) && p.x < a.x + ba.x * (p.y - a.y) / ba.y) inside = !inside;
				float s0 = a.z / total, s1 = b.z / total;
				if (whole) {
					if (d < dTrim) { dTrim = d; s = mix(s0, s1, h); len = total; }
				} else if (span > 0.0) {
					for (int w = 0; w < 2; w++) {
						float lo = max(s0, A - float(w)), hi = min(s1, B - float(w));
						if (hi <= lo) continue;
						float ds = max(s1 - s0, 1e-9);
						float h2 = clamp(h, (lo - s0) / ds, (hi - s0) / ds);
						float d2 = length(pa - ba * h2);
						if (d2 < dTrim) { dTrim = d2; s = mix(s0, s1, h2); len = total; }
					}
				}
				a = b;
			}
		}
	}
	if (isOpen) {
		sdF = dTrim - hw;
		sdS = sdF;
	} else {
		sdF = inside ? -dFull : dFull;
		sdS = inside ? -dTrim : dTrim;
	}
}


void main() {
	vec2 res = uR.xy;
	float soft = max(uR.z, 1.0), grow = uR.w;
	float bw = (uBd.x > 0.5) ? uBd.y : 0.0;
	float margin = abs(grow) + soft + bw + 2.0;           // px a partir de los que da igual el valor exacto
	float S = min(res.x, res.y);
	vec2 screen = (vUV.st * 2.0 - 1.0) * res / S;          // ±1 = borde del lado corto
	float D = 1e6;
	bool any_ = false;
	for (int i = 0; i < 4; i++) {
		vec4 info = G(i, 32);
		if (info.x < 0.5) continue;
		vec4 t = i == 0 ? uA : (i == 1 ? uB : (i == 2 ? uC : uD));
		int oper = int((i == 0 ? uOp.x : (i == 1 ? uOp.y : (i == 2 ? uOp.z : uOp.w))) + 0.5);
		float size = max(t.x, 0.0);
		float unit = size * S * 0.5;                       // px por unidad local
		float d = 1e6;                                     // Size 0: la figura está vacía
		if (unit > 0.25) {
			vec2 q = screen - t.zw * res / S;
			float cs = cos(t.y), sn = sin(t.y);
			vec2 p = vec2(cs * q.x + sn * q.y, -sn * q.x + cs * q.y) / size;
			float cap = info.z > 0.0 ? 1e5 : margin / unit;
			if (length(p) > info.y + cap) {
				d = (length(p) - info.y) * unit;
			} else {
				float sdF, sdS, s, len;
				Shape(4 * i, p, cap, sdF, sdS, s, len);
				if (info.z > 0.0) {
					float sdF2, sdS2, s2, len2;
					Shape(4 * i + 2, p, cap, sdF2, sdS2, s2, len2);
					sdF = mix(sdF, sdF2, info.z);
				}
				d = sdF * unit;
			}
			// las figuras muy pequeñas se desvanecen en vez de dejar un punto
			d += max(1.0 - unit, 0.0) * soft;
		}
		if (!any_) {
			// la primera: si resta o excluye, parte del cuadro entero
			D = (oper == 1 || oper == 3) ? -d : d;
			any_ = true;
		} else if (oper == 0) D = min(D, d);
		else if (oper == 1) D = max(D, -d);
		else if (oper == 2) D = max(D, d);
		else D = min(max(D, -d), max(-D, d));
	}
	D -= grow;
	// borde suave: recto con 1 px (antialias), suavizado en S cuando Feather es grande
	float m = clamp(0.5 - D / soft, 0.0, 1.0);
	if (soft > 1.0) m = mix(m, m * m * (3.0 - 2.0 * m), clamp((soft - 1.0) / 8.0, 0.0, 1.0));
	if (uM.x > 0.5) m = 1.0 - m;

	vec4 img = texture(sTD2DInputs[0], vUV.st);
	int mode = int(uM.y + 0.5);
	vec4 col;
	if (mode == 1) col = mix(vec4(uOc.rgb * uOc.a, uOc.a), img, m);
	else if (mode == 2) col = vec4(img.rgb * mix(1.0 - uM.z, 1.0, m), img.a);
	else if (mode == 3) col = mix(texture(sTD2DInputs[2], vUV.st), img, m);
	else col = img * m;

	if (bw > 0.0) {
		float h = bw * 0.5;
		float off = uBd.z < 0.5 ? 0.0 : (uBd.z < 1.5 ? -h : h);
		float a = uBc.a * clamp(h - abs(D - off) + 0.5, 0.0, 1.0);
		col = vec4(uBc.rgb * a, a) + col * (1.0 - a);
	}
	fragColor = TDOutputSwizzle(col);
	fragMask = TDOutputSwizzle(vec4(m));
}
'''
comp.op('mask_shader').text = SHADER

ex = make(executeDAT, 'anim_exec', -350, -150)
ex.text = '''def onFrameStart(frame):
	op('util').module.tick(parent())
	return
'''
setpar(ex, 'active', True)

pe = make(parameterexecuteDAT, 'anim_param', -525, -150)
pe.text = '''def onValueChange(par, prev):
	comp = par.owner
	comp.op('util').module.refresh(comp)
	return

def onPulse(par):
	comp = par.owner
	if par.name == 'Changenext':
		comp.op('util').module.state(comp)['next'] = 1
	if par.name == 'Resync':
		if comp.par.Sync.eval() == 'timeline':
			comp.op('libclock').module.resync()
		else:
			comp.op('beat_speed').par.resetpulse.pulse()
	return
'''
setpar(pe, 'op', '..')
setpar(pe, 'pars', 'Change Changeset Changelist Changeorder Changeglide Changenext Resync Audio '
	   + ' '.join(s + n for s in SLOTS_ for n in ('on', 'shape', 'change')) + ' '
	   + ' '.join('M%d%s' % (i, s) for i in range(1, 7) for s in ('target', 'src')))
setpar(pe, 'valuechange', True)
setpar(pe, 'onpulse', True)

# ---------------------------------------------------------------------------
# 3. Uniforms animados
# ---------------------------------------------------------------------------
g = comp.op('glsl_mask')
names = [getattr(g.par, 'vec%dname' % i).eval() for i in range(g.seq.vec.numBlocks)]
U = "op('util').module."

def uni(name, comp_, expr):
	setexpr(g, 'vec%dvalue%s' % (names.index(name), comp_), expr)

for s in SLOTS_:
	for k, fn in (('x', 'size'), ('y', 'rotation'), ('z', 'posx'), ('w', 'posy')):
		uni('u' + s, k, U + "{}(parent(), '{}')".format(fn, s))
uni('uBd', 'y', U + 'border(parent())')

# ---------------------------------------------------------------------------
# 4. Audio y Modulate comunes (audiomod)
# ---------------------------------------------------------------------------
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

# in2 entre in1 e in3 (el orden de los conectores sigue la posición)
i2 = make(inCHOP, 'in2', -175, -150 + 0)
i2.par.label = 'Audio'
chg.nodeX, chg.nodeY = 0, -300 - 150
code('audiomod', AUDIOMOD, 175, 750)

TGT = []
for s in SLOTS_:
	for n, lab in (('size', 'Size'), ('rotate', 'Rotate'), ('posx', 'Position X'), ('posy', 'Position Y'),
				   ('width', 'Width'), ('height', 'Height'), ('round', 'Round'), ('sides', 'Sides'), ('inner', 'Inner'),
				   ('thick', 'Thickness'), ('aperture', 'Aperture'), ('morph', 'Morph')):
		TGT.append(((s + n).lower(), 'Shape %s · %s' % (s, lab), s + n))
for n, lab in (('Feather', 'Mask · Feather'), ('Grow', 'Mask · Grow / Shrink'), ('Dim', 'Mask · Dim'),
			   ('Drywet', 'Mask · Dry/Wet'), ('Borderwidth', 'Border · Width')):
	TGT.append((n.lower(), lab, n))
first = ['asize', 'arotate', 'aposx', 'aposy', 'feather', 'grow']
comp.op('audiomod').module.install(comp, {
	'input': 'in2', 'targets': TGT, 'int_ok': tuple(s + 'sides' for s in SLOTS_), 'defaults': first, 'pos': (-350, 1000)})

comp.sortCustomPages(*[n for n in ('Mask', 'Shape A', 'Shape B', 'Shape C', 'Shape D', 'Border', 'Motion', 'Change',
								   'Tempo', 'Audio', 'Modulate', 'About')])
comp.op('util').module.STATE.pop(comp.path, None)
comp.op('util').module.refresh(comp)
comp.op('geo').cook(force=True)
print('build2: hecho')
