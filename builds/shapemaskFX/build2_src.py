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

LIBCLOCK = '''__LIBCLOCK__'''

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

__GEOM__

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

SHADER = '''__SHADER__'''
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
AUDIOMOD = '''__AUDIOMOD__'''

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
