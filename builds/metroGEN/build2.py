# metroGEN — build2: dibujado progresivo (Draw), tempo (reloj común), paleta propia, degradado de línea, glow y grano
# Ejecutar DENTRO del COMP DESPUÉS de build1 (re-ejecutar build1 obliga a re-ejecutar build2: reescribe el shader y
# redefine pack en el util). Idempotente; conserva los valores del panel.
#
#   Página Draw:
#   - Draw (la cabeza) y Erase (la cola) en fracción de cada línea; Draw From Start / End / Both Ends / Center;
#     Stagger 0 = todas a la vez, 1 = una detrás de otra (Line Order Number / Random / Longest / Shortest).
#   - Draw Mode Beat Cycle: cada Cycle beats del reloj común se dibuja (Draw Time), se mantiene y se borra
#     (Erase Time) con Reverse (se recoge), Chase (la cola persigue a la cabeza) o Cut (desaparece de golpe).
#   - Las estaciones, finales y correspondencias aparecen con un pequeño salto cuando la cabeza llega a ellas.
#   Lines: Line Fade (degradado a lo largo de lo dibujado, transparente en la cola) y paleta Custom (2–6 colores).
#   Look: Glow (halo de las líneas, a media resolución; apagado no cocina) y Grain (grano fijo de papel).
#   Tempo: Timeline (reloj común libclock) / Manual BPM / Free y Resync.
#
#   draw_glsl ahora con 2 color buffers (0 = imagen, 1 = solo líneas y estaciones para el glow) → look_glsl
#   (glow + grano) → null_out. glow_sel (buffer 1) → glow_res (½) → glow_blur → glow_sw (vacío si Glow = 0).
#   Datos nuevos en la textura: por línea longitud y orden; por estación (línea, posición a lo largo) de hasta 4.

comp = me.parent()
TAG = 'build2'

def setpar(o, name, val):
	p = getattr(o.par, name, None)
	if p is None:
		print('{}: AVISO, {} no tiene par {}'.format(TAG, o.path, name))
		return None
	try:
		p.val = val
	except Exception as e:
		print('{}: AVISO, {}.{} = {!r}: {}'.format(TAG, o.path, name, val, e))
	return p

def setexpr(o, name, expr):
	p = getattr(o.par, name, None)
	if p is None:
		print('{}: AVISO, {} no tiene par {}'.format(TAG, o.path, name))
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

for need in ('util', 'data', 'draw_glsl', 'draw_shader', 'null_out', 'parexec'):
	assert comp.op(need) is not None, '{}: falta {} (ejecutar antes build1)'.format(TAG, need)

# ---------------------------------------------------------------------------
# 1. Parámetros
# ---------------------------------------------------------------------------
pg = page('Draw')
menu(pg, 'Drawmode', 'Draw Mode', ['manual', 'beat'], ['Manual', 'Beat Cycle'], 'manual')
num(pg, 'f', 'Draw', 'Draw', 1.0, 0.0, 1.0, (True, True))
num(pg, 'f', 'Erase', 'Erase', 0.0, 0.0, 1.0, (True, True))
menu(pg, 'Drawfrom', 'Draw From', ['start', 'end', 'both', 'center'], ['Start', 'End', 'Both Ends', 'Center'], 'start')
num(pg, 'f', 'Stagger', 'Stagger', 0.3, 0.0, 1.0, (True, True))
menu(pg, 'Lineorder', 'Line Order', ['number', 'random', 'longest', 'shortest'],
	 ['Number', 'Random', 'Longest First', 'Shortest First'], 'number')
CYC = ['1', '2', '4', '8', '16', '32', '64']
menu(pg, 'Cycle', 'Cycle (beats)', CYC, CYC, '16')
num(pg, 'f', 'Drawtime', 'Draw Time', 0.5, 0.05, 1.0, (True, True))
num(pg, 'f', 'Erasetime', 'Erase Time', 0.25, 0.0, 0.95, (True, True))
menu(pg, 'Erasestyle', 'Erase Style', ['reverse', 'chase', 'cut'], ['Reverse', 'Chase', 'Cut'], 'chase')
menu(pg, 'Easing', 'Easing', ['smooth', 'linear'], ['Smooth', 'Linear'], 'smooth')
for n_ in ('Draw', 'Erase'):
	getattr(comp.par, n_).enableExpr = "me.par.Drawmode == 'manual'"
for n_ in ('Cycle', 'Drawtime', 'Erasetime', 'Erasestyle', 'Easing'):
	getattr(comp.par, n_).enableExpr = "me.par.Drawmode == 'beat'"

pg = page('Lines')
num(pg, 'f', 'Linefade', 'Line Fade', 0.0, 0.0, 1.0, (True, True))
p = comp.par.Palette
names = ['classic', 'soft', 'monoaccent', 'mono', 'custom']
labels = ['Classic', 'Soft', 'Mono + Accent', 'Mono', 'Custom']
cur = p.eval()
p.menuNames, p.menuLabels = names, labels
if cur in names:
	p.val = cur
num(pg, 'i', 'Customcolors', 'Custom Colors', 4, 2, 6, (True, True))
CUSTOM = [(0.96, 0.25, 0.2), (0.2, 0.42, 0.9), (1.0, 0.78, 0.15), (0.25, 0.7, 0.4), (0.9, 0.45, 0.75), (0.55, 0.4, 0.85)]
for i, c in enumerate(CUSTOM):
	color(pg, 'Pal%d' % (i + 1), 'Color %d' % (i + 1), c)
comp.par.Customcolors.enableExpr = "me.par.Palette == 'custom'"
for i in range(6):
	for sub in getattr(comp.par, 'Pal%dr' % (i + 1)).tuplet:
		sub.enableExpr = "me.par.Palette == 'custom' and me.par.Customcolors >= %d" % (i + 1)
try:
	pg.sort('Linewidth', 'Cornerradius', 'Bundlegap', 'Lineopacity', 'Lineblend', 'Linefade', 'Palette',
			'Monocolor', 'Accentcolor', 'Accentlines', 'Customcolors', 'Pal1', 'Pal2', 'Pal3', 'Pal4', 'Pal5', 'Pal6')
except Exception as e:
	print('{}: AVISO, no pude ordenar Lines: {}'.format(TAG, e))

pg = page('Look')
num(pg, 'f', 'Glow', 'Glow', 0.0, 0.0, 2.0)
num(pg, 'i', 'Glowsize', 'Glow Size', 12, 1, 64)
num(pg, 'f', 'Grain', 'Grain', 0.0, 0.0, 0.5)
comp.par.Glowsize.enableExpr = 'me.par.Glow > 0'

pg = page('Tempo')
menu(pg, 'Sync', 'Tempo Sync', ['timeline', 'manual', 'free'], ['Timeline Tempo', 'Manual BPM', 'Free (1 beat = 1 s)'], 'timeline')
num(pg, 'f', 'Bpm', 'Manual BPM', 120.0, 40.0, 200.0)
comp.par.Bpm.enableExpr = "me.par.Sync == 'manual'"
pulse(pg, 'Resync', 'Resync (Timeline: all modules)')
try:
	order = ['Network', 'Lines', 'Stations', 'Draw', 'Camera', 'Look', 'Tempo', 'Audio', 'Modulate', 'Output', 'About']
	comp.sortCustomPages(*[n for n in order if n in [x.name for x in comp.customPages]])
except Exception as e:
	print('{}: AVISO, no pude ordenar páginas: {}'.format(TAG, e))
print('{}: parámetros OK'.format(TAG))

# ---------------------------------------------------------------------------
# 2. util: tempo, Draw, paleta propia y pack con los datos nuevos (tras una marca; re-ejecutable)
# ---------------------------------------------------------------------------
MARK = '\n# ---- build2: draw, tempo, estilos ----\n'
UTIL2 = MARK + r'''
def bpm(comp):
	s = pv(comp, 'Sync', 'timeline')
	if s == 'manual':
		return max(float(pv(comp, 'Bpm', 120.0)), 1.0)
	if s == 'free':
		return 60.0
	return comp.op('libclock').module.tempo()

def rate(comp):
	return bpm(comp) / 60.0

def _ease(x, smooth):
	x = min(max(x, 0.0), 1.0)
	return x * x * (3.0 - 2.0 * x) if smooth else x

def draw_he(comp):
	"""(cabeza, cola) del dibujado en fracción de línea. En Beat Cycle lee el reloj (solo entonces depende del tiempo)."""
	if pv(comp, 'Drawmode', 'manual') != 'beat':
		return float(pv(comp, 'Draw', 1.0)), float(pv(comp, 'Erase', 0.0))
	b = float(comp.op('null_beats')['beats'].eval())
	cyc = float(pv(comp, 'Cycle', '16'))
	ph = (b / cyc) % 1.0
	D = float(pv(comp, 'Drawtime', 0.5))
	style = pv(comp, 'Erasestyle', 'chase')
	E = 0.0 if style == 'cut' else float(pv(comp, 'Erasetime', 0.25))
	if D + E > 1.0:
		D, E = D / (D + E), E / (D + E)
	sm = pv(comp, 'Easing', 'smooth') == 'smooth'
	if ph < D:
		return _ease(ph / D, sm), 0.0
	if ph < 1.0 - E or E <= 0.0:
		return 1.0, 0.0
	k = _ease((ph - (1.0 - E)) / E, sm)
	if style == 'reverse':
		return 1.0 - k, 0.0
	return 1.0, k

def line_colors(comp, n, seed):
	pal = pv(comp, 'Palette', 'classic')
	rng = random.Random(seed * 31 + 5)
	if pal in PALETTES:
		cols = [hexrgb(h) for h in PALETTES[pal]]
		rng.shuffle(cols)
		return [cols[i % len(cols)] for i in range(n)], [i for i in range(n)]
	if pal == 'custom':
		m = int(pv(comp, 'Customcolors', 4))
		cols = [tuple(float(pv(comp, 'Pal%d%s' % (j + 1, c), 1.0)) for c in 'rgb') for j in range(m)]
		return [cols[i % m] for i in range(n)], [i for i in range(n)]
	mono = (float(pv(comp, 'Monocolorr', 0.9)), float(pv(comp, 'Monocolorg', 0.9)), float(pv(comp, 'Monocolorb', 0.9)))
	acc = (float(pv(comp, 'Accentcolorr', 1)), float(pv(comp, 'Accentcolorg', 0)), float(pv(comp, 'Accentcolorb', 0)))
	na = int(pv(comp, 'Accentlines', 2)) if pal == 'monoaccent' else 0
	chosen = set(rng.sample(range(n), min(na, n))) if n else set()
	cols = [acc if i in chosen else mono for i in range(n)]
	z = [i + (100 if i in chosen else 0) for i in range(n)]
	return cols, z

def _s_on(plist, pt):
	"""Posición a lo largo de la línea (longitud de arco) del punto de la línea más cercano a pt."""
	best, bs = 1e18, 0.0
	x, y = pt
	for p in plist:
		if p[0] == 0:
			ax, ay, bx, by = p[2], p[3], p[4], p[5]
			vx, vy = bx - ax, by - ay
			l2 = vx * vx + vy * vy
			h = 0.0 if l2 < 1e-12 else min(max(((x - ax) * vx + (y - ay) * vy) / l2, 0.0), 1.0)
			d = math.hypot(x - ax - vx * h, y - ay - vy * h)
			s = p[6] + h * (p[7] - p[6])
		else:
			cx, cy, R, a0, sw = p[2], p[3], p[4], p[5], p[8]
			ang = math.atan2(y - cy, x - cx)
			rel = (ang - a0) % (2 * math.pi) if sw > 0 else (a0 - ang) % (2 * math.pi)
			if rel <= abs(sw):
				d = abs(math.hypot(x - cx, y - cy) - R)
				s = p[6] + rel / max(abs(sw), 1e-9) * (p[7] - p[6])
			else:
				e0 = (cx + R * math.cos(a0), cy + R * math.sin(a0))
				e1 = (cx + R * math.cos(a0 + sw), cy + R * math.sin(a0 + sw))
				d0 = math.hypot(x - e0[0], y - e0[1])
				d1 = math.hypot(x - e1[0], y - e1[1])
				d, s = (d0, p[6]) if d0 <= d1 else (d1, p[7])
		if d < best:
			best, bs = d, s
	return bs

def pack(comp):
	net = network(comp)
	prims, stations = geometry(comp, net)
	nl = len(net['lines'])
	cols, z = line_colors(comp, nl, net['seed'])
	w = float(pv(comp, 'Linewidth', 0.22))
	ss = float(pv(comp, 'Stationsize', 0.75))
	si = float(pv(comp, 'Intersize', 0.95))
	pad_l = w * 0.5 + 0.12
	pad_s = max(ss, si, 1.6) * w * 1.7 + w + 0.12
	# por línea: primitivas, longitud, orden de dibujo
	by_line = {}
	for p in prims:
		by_line.setdefault(p[1], []).append(p)
	Llen = [max([p[7] for p in by_line.get(k, [])] or [0.0]) for k in range(nl)]
	ids = list(range(nl))
	order = pv(comp, 'Lineorder', 'number')
	if order == 'random':
		random.Random(net['seed'] * 101 + 3).shuffle(ids)
	elif order == 'longest':
		ids.sort(key=lambda k: -Llen[k])
	elif order == 'shortest':
		ids.sort(key=lambda k: Llen[k])
	rank = [0] * nl
	for j, k in enumerate(ids):
		rank[k] = j
	# por estación: (línea, s) de hasta 4 líneas
	for s in stations:
		if s['kind'] == 1:
			s['ls'] = []
		else:
			s['ls'] = [(s['line'], _s_on(by_line.get(s['line'], []), s['p']))]
	caps = [s for s in stations if s['kind'] == 1]
	for s in caps:
		lst = [(o['line'], o['ls'][0][1]) for o in stations
			   if o['kind'] == 3 and abs(o['p'][0] - s['p'][0]) + abs(o['p'][1] - s['p'][1]) +
			   abs(o['p'][0] - s['p2'][0]) + abs(o['p'][1] - s['p2'][1]) <=
			   math.hypot(s['p'][0] - s['p2'][0], s['p'][1] - s['p2'][1]) * 1.5 + w * 3]
		s['ls'] = lst[:4]
	prims.sort(key=lambda p: (z[p[1]], p[1], p[6]))
	korder = {0: 0, 2: 1, 3: 2, 1: 3}
	stations.sort(key=lambda s: (korder[s['kind']], z[s['line']]))
	xs, ys = [], []
	for p in prims:
		if p[0] == 0:
			xs += [p[2], p[4]]; ys += [p[3], p[5]]
		else:
			xs += [p[2] - p[4], p[2] + p[4]]; ys += [p[3] - p[4], p[3] + p[4]]
	if not xs:
		xs, ys = [0.0, 1.0], [0.0, 1.0]
	m = w * 1.5
	bb = (min(xs) - m, min(ys) - m, max(xs) + m, max(ys) + m)
	gpad = pad_s + 0.5
	gx0, gy0 = bb[0] - gpad, bb[1] - gpad
	ext = max(bb[2] - bb[0], bb[3] - bb[1]) + 2 * gpad
	cell = max(ext / 40.0, 0.3)
	gx = int(math.ceil((bb[2] - bb[0] + 2 * gpad) / cell))
	gy = int(math.ceil((bb[3] - bb[1] + 2 * gpad) / cell))
	cp = [[] for _ in range(gx * gy)]
	cs = [[] for _ in range(gx * gy)]
	def cells(x0, y0, x1, y1):
		i0 = max(0, int((x0 - gx0) // cell)); i1 = min(gx - 1, int((x1 - gx0) // cell))
		j0 = max(0, int((y0 - gy0) // cell)); j1 = min(gy - 1, int((y1 - gy0) // cell))
		for j in range(j0, j1 + 1):
			for i in range(i0, i1 + 1):
				yield j * gx + i
	for n_, p in enumerate(prims):
		if p[0] == 0:
			box = (min(p[2], p[4]) - pad_l, min(p[3], p[5]) - pad_l, max(p[2], p[4]) + pad_l, max(p[3], p[5]) + pad_l)
		else:
			r = p[4] + pad_l
			box = (p[2] - r, p[3] - r, p[2] + r, p[3] + r)
		for c in cells(*box):
			cp[c].append(n_)
	for n_, s in enumerate(stations):
		p1 = s['p']
		p2 = s.get('p2', p1)
		box = (min(p1[0], p2[0]) - pad_s, min(p1[1], p2[1]) - pad_s, max(p1[0], p2[0]) + pad_s, max(p1[1], p2[1]) + pad_s)
		for c in cells(*box):
			cs[c].append(n_)
	np_, ns = len(prims), len(stations)
	I = [i for lst in cp for i in lst]
	J = [i for lst in cs for i in lst]
	P0 = 8
	C0 = P0 + 3 * np_
	I0 = C0 + gx * gy
	J0 = I0 + len(I)
	S0 = J0 + len(J)
	L0 = S0 + 4 * ns
	total = L0 + 2 * max(nl, 1)
	rows = int(math.ceil(total / float(TW)))
	A = np.zeros((rows * TW, 4), dtype=np.float32)
	A[0] = (gx0, gy0, cell, gx)
	A[1] = (gy, np_, ns, nl)
	A[2] = bb
	A[3] = (P0, C0, I0, S0)
	A[4] = (L0, J0, w, 0)
	for n_, p in enumerate(prims):
		b = P0 + 3 * n_
		A[b] = (p[2], p[3], p[4], p[5])
		A[b + 1] = (p[0], p[1], p[6], p[7])
		A[b + 2] = (p[8], 0, 0, 0)
	ps = 0
	ss_ = 0
	for c in range(gx * gy):
		A[C0 + c] = (ps, len(cp[c]), ss_, len(cs[c]))
		ps += len(cp[c])
		ss_ += len(cs[c])
	if I:
		A[I0:I0 + len(I), 0] = I
	if J:
		A[J0:J0 + len(J), 0] = J
	for n_, s in enumerate(stations):
		b = S0 + 4 * n_
		p2 = s.get('p2', s['p'])
		A[b] = (s['p'][0], s['p'][1], s['kind'], s['line'])
		A[b + 1] = (p2[0], p2[1], s['dir'][0], s['dir'][1])
		ls = list(s['ls']) + [(-1, 0.0)] * (4 - len(s['ls']))
		A[b + 2] = (ls[0][0], ls[0][1], ls[1][0], ls[1][1])
		A[b + 3] = (ls[2][0], ls[2][1], ls[3][0], ls[3][1])
	for k in range(nl):
		A[L0 + 2 * k] = (cols[k][0], cols[k][1], cols[k][2], 1.0)
		A[L0 + 2 * k + 1] = (z[k], Llen[k], rank[k], 1.0 if net['lines'][k]['closed'] else 0.0)
	comp.store('metro_stats', {'lines': nl, 'prims': np_, 'stations': ns, 'grid': (gx, gy),
							   'maxcell': max(len(x) for x in cp) if cp else 0, 'rows': rows})
	return A.reshape(rows, TW, 4)
'''
ut = comp.op('util')
txt = ut.text
if MARK in txt:
	txt = txt[:txt.index(MARK)]
ut.text = txt.rstrip('\n') + '\n' + UTIL2

U = "op('util').module."
P = 'parent().par.'

# ---------------------------------------------------------------------------
# 3. Tempo (reloj común)
# ---------------------------------------------------------------------------
br = make(constantCHOP, 'beat_rate', 0, -550)
setpar(br, 'const0name', 'beats')
setexpr(br, 'const0value', U + 'rate(parent())')
bs = make(speedCHOP, 'beat_speed', 175, -550)
connect(bs, 0, br)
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
lcd = make(textDAT, 'libclock', 525, -400)
lcd.par.language = 'python'
lcd.text = LIBCLOCK
bl = make(constantCHOP, 'beat_lib', 175, -400)
setpar(bl, 'const0name', 'beats')
setexpr(bl, 'const0value', "op('libclock').module.held(parent(), True)")
bw = make(switchCHOP, 'beat_src', 350, -550)
connect(bw, 0, bs)
connect(bw, 1, bl)
setexpr(bw, 'index', "1 if parent().par.Sync.eval() == 'timeline' else 0")
nb = make(nullCHOP, 'null_beats', 525, -550)
connect(nb, 0, bw)
setpar(nb, 'cooktype', 'always')

# ---------------------------------------------------------------------------
# 4. Shaders
# ---------------------------------------------------------------------------
DRAW = '''// metroGEN · draw: líneas por SDF (segmentos y arcos, por celdas) recortadas a lo dibujado, estaciones que
// aparecen cuando llega la cabeza y correspondencias. Entrada 0 = data (1024 × N, 32f).
// Buffer 0 = imagen (desde el fondo, Over / Multiply). Buffer 1 = líneas y estaciones sobre transparente (glow).
uniform vec4 uCam;    // pan x, pan y, zoom, giro (rad)
uniform vec4 uView;   // margin, opacidad de línea, blend (0 over / 1 multiply), -
uniform vec4 uSty;    // estilo estación, tamaño, estilo correspondencia, tamaño
uniform vec4 uSty2;   // final de línea, grosor del contorno, -, -
uniform vec4 uFill;
uniform vec4 uOutl;
uniform vec4 uBg;
uniform vec4 uDraw;   // cabeza, cola, stagger, desde (0 start, 1 end, 2 both, 3 center)
uniform vec4 uDraw2;  // line fade, -, -, -
layout(location = 0) out vec4 fragColor;
layout(location = 1) out vec4 fragGlow;

#define TWD 1024
#define TAU 6.2831853
vec4 F(int i) { return texelFetch(sTD2DInputs[0], ivec2(i % TWD, i / TWD), 0); }

float gPx;
int gL0;
float gNL;
vec4 gAcc;
vec4 gGlow;
float Cov(float d) { return clamp(0.5 - d / gPx, 0.0, 1.0); }

vec4 Blend(vec4 acc, vec3 c, float a, float blend)
{
	vec3 s = c * a;
	if (blend < 0.5)
		return vec4(s + acc.rgb * (1.0 - a), a + acc.a * (1.0 - a));
	return vec4(s * (1.0 - acc.a) + acc.rgb * (1.0 - a) + s * acc.rgb, a + acc.a * (1.0 - a));
}
void Comp(vec3 c, float a, float blend)
{
	gAcc = Blend(gAcc, c, a, blend);
	gGlow = Blend(gGlow, c, a, 0.0);
}

float SdSeg(vec2 p, vec2 a, vec2 b)
{
	vec2 pa = p - a, ba = b - a;
	float h = clamp(dot(pa, ba) / max(dot(ba, ba), 1e-9), 0.0, 1.0);
	return length(pa - ba * h);
}

float SdBox(vec2 p, vec2 b)
{
	vec2 d = abs(p) - b;
	return length(max(d, 0.0)) + min(max(d.x, d.y), 0.0);
}

// avance de una línea (cabeza, cola) con Stagger y su orden; L = longitud
vec2 LineHT(int ln, out float L)
{
	vec4 t = F(gL0 + ln * 2 + 1);
	L = max(t.y, 1e-4);
	float st = uDraw.z;
	float tot = 1.0 + st * (gNL - 1.0);
	float r = t.z * st;
	return vec2(clamp(uDraw.x * tot - r, 0.0, 1.0), clamp(uDraw.y * tot - r, 0.0, 1.0));
}

float UofS(float s, float L)
{
	int f = int(uDraw.w + 0.5);
	float x = s / L;
	if (f == 0) return x;
	if (f == 1) return 1.0 - x;
	if (f == 2) return min(x, 1.0 - x) * 2.0;
	return abs(x - 0.5) * 2.0;
}

// tramos visibles en longitud de arco (dos como mucho; vacío = x >= y)
vec4 Intervals(vec2 he, float L)
{
	float h = he.x, e = he.y;
	int f = int(uDraw.w + 0.5);
	if (f == 0) return vec4(e * L, h * L, 1.0, 0.0);
	if (f == 1) return vec4(L * (1.0 - h), L * (1.0 - e), 1.0, 0.0);
	if (f == 2) return vec4(e * L * 0.5, h * L * 0.5, L - h * L * 0.5, L - e * L * 0.5);
	return vec4(L * 0.5 - h * L * 0.5, L * 0.5 - e * L * 0.5, L * 0.5 + e * L * 0.5, L * 0.5 + h * L * 0.5);
}

// distancia a la parte [lo, hi] de una primitiva; sn = posición a lo largo del punto más cercano
float ClipDist(vec4 a, vec4 b, float sw, float lo, float hi, vec2 p, out float sn)
{
	float s0 = b.z, s1 = b.w;
	lo = max(lo, s0);
	hi = min(hi, s1);
	sn = 0.0;
	if (hi - lo <= 1e-5)
		return 1e9;
	float il = 1.0 / max(s1 - s0, 1e-6);
	if (b.x < 0.5) {
		vec2 A = mix(a.xy, a.zw, (lo - s0) * il), B = mix(a.xy, a.zw, (hi - s0) * il);
		vec2 pa = p - A, ba = B - A;
		float t = clamp(dot(pa, ba) / max(dot(ba, ba), 1e-9), 0.0, 1.0);
		sn = mix(lo, hi, t);
		return length(pa - ba * t);
	}
	float a0 = a.w + sw * (lo - s0) * il;
	float sw2 = sw * (hi - lo) * il;
	vec2 v = p - a.xy;
	float ang = atan(v.y, v.x);
	float rel = sw2 > 0.0 ? mod(ang - a0, TAU) : mod(a0 - ang, TAU);
	if (rel <= abs(sw2)) {
		sn = lo + rel / max(abs(sw2), 1e-6) * (hi - lo);
		return abs(length(v) - a.z);
	}
	vec2 e0 = a.xy + a.z * vec2(cos(a0), sin(a0));
	vec2 e1 = a.xy + a.z * vec2(cos(a0 + sw2), sin(a0 + sw2));
	float d0 = length(p - e0), d1 = length(p - e1);
	sn = d0 < d1 ? lo : hi;
	return min(d0, d1);
}

void LineComp(int ln, float dmin, float sb, vec2 he, float L, float hw)
{
	float fade = 1.0;
	if (uDraw2.x > 0.0) {
		float k = clamp((UofS(sb, L) - he.y) / max(he.x - he.y, 1e-4), 0.0, 1.0);
		fade = mix(1.0 - uDraw2.x, 1.0, k);
	}
	Comp(F(gL0 + ln * 2).rgb, Cov(dmin - hw) * uView.y * fade, uView.z);
}

// cuánto se ve una marca en la posición s de la línea ln (salta al llegar la cabeza; se va con la cola)
float Reveal(int ln, float s, float pop)
{
	if (ln < 0)
		return 0.0;
	float L;
	vec2 he = LineHT(ln, L);
	float u = UofS(s, L);
	float pu = pop / L;
	float a = he.x >= 1.0 ? 1.0 : clamp((he.x - u) / pu, 0.0, 1.0);
	float b = he.y <= 0.0 ? 1.0 : clamp((u - he.y) / pu, 0.0, 1.0);
	return a * b;
}

float Pop(float v)
{
	return v + 0.35 * sin(v * 3.14159265);   // un poco más grande a medio salto
}

void Disc(float d, float r, float ow, vec3 fill, vec3 outl, float a)
{
	Comp(outl, Cov(d - r) * a, 0.0);
	Comp(fill, Cov(d - (r - ow)) * a, 0.0);
}

void main()
{
	vec2 res = uTDOutputInfo.res.zw;
	vec4 h0 = F(0), h1 = F(1), bb = F(2), bs = F(3), h4 = F(4);
	vec2 bc = (bb.xy + bb.zw) * 0.5;
	vec2 bh = max((bb.zw - bb.xy) * 0.5, vec2(1e-3));
	float m = clamp(uView.x, 0.0, 0.45);
	float s = max(bh.x * 2.0 / (res.x * (1.0 - 2.0 * m)), bh.y * 2.0 / (res.y * (1.0 - 2.0 * m)));
	s /= max(uCam.z, 1e-3);
	vec2 q = (gl_FragCoord.xy - res * 0.5) * s;
	float cr = cos(uCam.w), sr = sin(uCam.w);
	q = vec2(cr * q.x - sr * q.y, sr * q.x + cr * q.y);
	vec2 p = bc + uCam.xy * bh + q;
	gPx = s;
	gL0 = int(h4.x + 0.5);
	gNL = h1.w;

	gAcc = vec4(uBg.rgb * uBg.a, uBg.a);
	gGlow = vec4(0.0);
	float w = h4.z, hw = w * 0.5;
	int gx = int(h0.w + 0.5), gy = int(h1.x + 0.5);
	ivec2 c = ivec2(floor((p - h0.xy) / h0.z));
	if (c.x >= 0 && c.y >= 0 && c.x < gx && c.y < gy) {
		int P0 = int(bs.x + 0.5), C0 = int(bs.y + 0.5), I0 = int(bs.z + 0.5), S0 = int(bs.w + 0.5);
		int J0 = int(h4.y + 0.5);
		vec4 ce = F(C0 + c.y * gx + c.x);
		int ps = int(ce.x + 0.5), pc = int(ce.y + 0.5), ss = int(ce.z + 0.5), sc = int(ce.w + 0.5);
		// líneas: distancia mínima a lo dibujado de cada línea (las primitivas vienen ordenadas por línea)
		int cur = -1;
		float dmin = 1e9, sb = 0.0, Lc = 1.0;
		vec2 he = vec2(1.0, 0.0);
		vec4 iv = vec4(0.0);
		for (int k = 0; k < pc; k++) {
			int i = int(F(I0 + ps + k).x + 0.5);
			vec4 a = F(P0 + i * 3);
			vec4 b = F(P0 + i * 3 + 1);
			int ln = int(b.y + 0.5);
			if (ln != cur) {
				if (cur >= 0)
					LineComp(cur, dmin, sb, he, Lc, hw);
				cur = ln;
				dmin = 1e9;
				he = LineHT(ln, Lc);
				iv = Intervals(he, Lc);
			}
			float sw = b.x > 0.5 ? F(P0 + i * 3 + 2).x : 0.0;
			float sn;
			float d = ClipDist(a, b, sw, iv.x, iv.y, p, sn);
			if (d < dmin) { dmin = d; sb = sn; }
			if (iv.w > iv.z) {
				d = ClipDist(a, b, sw, iv.z, iv.w, p, sn);
				if (d < dmin) { dmin = d; sb = sn; }
			}
		}
		if (cur >= 0)
			LineComp(cur, dmin, sb, he, Lc, hw);

		// estaciones, finales, puntos de correspondencia y cápsulas (ordenados por tipo)
		int sst = int(uSty.x + 0.5), ist = int(uSty.z + 0.5), tst = int(uSty2.x + 0.5);
		float rs = uSty.y * w, ri = uSty.w * w, ow = uSty2.y * w;
		float pop = w * 2.5;
		float ext = (max(max(rs, ri), max(rs, hw) + hw * 1.2) + ow) * 1.4 + 1.5 * gPx;
		if (ist == 4)
			ext += 1e3;                       // Big Circle: el radio depende de la cápsula
		bool full = uDraw.x >= 1.0 && uDraw.y <= 0.0;
		for (int k = 0; k < sc; k++) {
			int j = int(F(J0 + ss + k).x + 0.5);
			vec4 t0 = F(S0 + j * 4), t1 = F(S0 + j * 4 + 1);
			if (SdSeg(p, t0.xy, t1.xy) > ext)    // lejos de la marca: nada que dibujar
				continue;
			int kind = int(t0.z + 0.5);
			vec4 t2 = F(S0 + j * 4 + 2), t3 = F(S0 + j * 4 + 3);
			float vis = 1.0;
			if (full)
				vis = 1.0;
			else if (kind == 1)
				vis = max(max(Reveal(int(t2.x), t2.y, pop), Reveal(int(t2.z), t2.w, pop)),
						  max(Reveal(int(t3.x), t3.y, pop), Reveal(int(t3.z), t3.w, pop)));
			else
				vis = Reveal(int(t2.x), t2.y, pop);
			if (vis <= 0.0)
				continue;
			float sc_ = Pop(vis);
			float al = clamp(vis * 4.0, 0.0, 1.0);
			vec3 lc = F(gL0 + int(t0.w + 0.5) * 2).rgb;
			vec2 dir = t1.zw, nrm = vec2(-dir.y, dir.x);
			vec2 v = p - t0.xy;
			float r1 = rs * sc_, r2 = ri * sc_, o1 = ow * sc_;
			int st = sst;
			if (kind == 2) {
				if (tst == 0) continue;
				if (tst == 1) {            // barra perpendicular (fin en T)
					float d = SdBox(vec2(dot(v, dir), dot(v, nrm)), vec2(hw * 0.75, (max(rs, hw) + hw * 1.2) * sc_));
					Comp(lc, Cov(d) * al, 0.0);
					continue;
				}
				if (tst == 2) { Disc(length(v), max(r1, r2), o1, uFill.rgb, uOutl.rgb, al); continue; }
			}
			if (kind == 0 || kind == 2) {
				float dc = length(v);
				if (st == 1) {             // tick hacia la izquierda de la línea
					float L = hw + max(rs, hw * 0.6) * sc_;
					float d = SdBox(vec2(dot(v, dir), dot(v, nrm) - L * 0.5), vec2(hw * 0.7, L * 0.5));
					Comp(lc, Cov(d) * al, 0.0);
				} else if (st == 2) {
					Comp(uFill.rgb, Cov(dc - r1) * al, 0.0);
				} else if (st == 3) {
					Comp(lc, Cov(dc - r1) * al, 0.0);
				} else if (st == 4) {
					Disc(dc, r1, o1, uFill.rgb, uOutl.rgb, al);
				} else if (st == 5) {
					Comp(uOutl.rgb, Cov(abs(dc - r1 + o1 * 0.5) - o1 * 0.5) * al, 0.0);
				}
			} else if (kind == 3) {
				if (ist == 3)
					Comp(lc, Cov(length(v) - r2 * 0.75) * al, 0.0);
			} else if (kind == 1) {
				if (ist == 1) {
					Disc(SdSeg(p, t0.xy, t1.xy), r2, o1, uFill.rgb, uOutl.rgb, al);
				} else if (ist == 2) {
					float d = SdSeg(p, t0.xy, t1.xy);
					Comp(uOutl.rgb, Cov(abs(d - r2 + o1 * 0.5) - o1 * 0.5) * al, 0.0);
				} else if (ist == 4) {
					vec2 mc = (t0.xy + t1.xy) * 0.5;
					Disc(length(p - mc), length(t1.xy - t0.xy) * 0.5 * sc_ + r2, o1, uFill.rgb, uOutl.rgb, al);
				}
			}
		}
	}
	fragColor = TDOutputSwizzle(gAcc);
	fragGlow = TDOutputSwizzle(gGlow);
}
'''

LOOK = '''// metroGEN · look: glow (líneas a media resolución desenfocadas, sumadas) y grano fijo de papel.
uniform vec4 uLook;   // glow, grain, -, -
out vec4 fragColor;
float Hash(vec2 p)
{
	p = fract(p * vec2(443.897, 441.423));
	p += dot(p, p.yx + 19.19);
	return fract((p.x + p.y) * p.x);
}
void main()
{
	vec4 c = texture(sTD2DInputs[0], vUV.st);
	if (uLook.x > 0.0) {
		vec4 g = texture(sTD2DInputs[1], vUV.st) * uLook.x;
		c = vec4(min(c.rgb + g.rgb, vec3(1.0)), min(c.a + g.a * (1.0 - c.a), 1.0));
		c.rgb = min(c.rgb, vec3(c.a));
	}
	if (uLook.y > 0.0) {
		float n = Hash(floor(gl_FragCoord.xy)) - 0.5;
		c.rgb = clamp(c.rgb + n * uLook.y * c.a, vec3(0.0), vec3(c.a));
	}
	fragColor = TDOutputSwizzle(c);
}
'''

def glsl_uniforms(g, unis):
	g.seq.vec.numBlocks = max(1, len(unis))
	for n, (uname, exprs) in enumerate(unis):
		setpar(g, 'vec%dname' % n, uname)
		for cn in 'xyzw':
			pvv = getattr(g.par, 'vec%dvalue%s' % (n, cn))
			pvv.mode = ParMode.CONSTANT
			pvv.val = 0
		for cn, e in zip('xyzw', exprs):
			setexpr(g, 'vec%dvalue%s' % (n, cn), e)

def shader(g, name, txt, x, y):
	d = comp.op(name)
	if d is None or d.OPType != 'textDAT':
		if d is not None:
			d.destroy()
		d = comp.create(textDAT, name)
	d.nodeX, d.nodeY = x, y
	d.par.language = 'glsl'
	d.text = txt
	d.dock = g
	for o in list(g.docked):
		if o is not d:
			o.destroy()
	setpar(g, 'pixeldat', name)
	return d

def idx(par, names):
	return '{}.index({}{}.eval())'.format(repr(names), P, par)

dg = comp.op('draw_glsl')
shader(dg, 'draw_shader', DRAW, 175, 150)
setpar(dg, 'numcolorbufs', 2)
glsl_uniforms(dg, [
	('uCam', (P + 'Panx', P + 'Pany', P + 'Zoom', 'math.radians(' + P + 'Rotate)')),
	('uView', (P + 'Margin', P + 'Lineopacity', idx('Lineblend', ['over', 'multiply']), '0')),
	('uSty', (idx('Stationstyle', ['none', 'tick', 'dot', 'linedot', 'circle', 'ring']), P + 'Stationsize',
			  idx('Interstyle', ['none', 'capsule', 'ring', 'linedots', 'bigcircle']), P + 'Intersize')),
	('uSty2', (idx('Terminus', ['none', 'bar', 'circle', 'station']), P + 'Outlinewidth', '0', '0')),
	('uFill', (P + 'Fillcolorr', P + 'Fillcolorg', P + 'Fillcolorb', '1')),
	('uOutl', (P + 'Outlinecolorr', P + 'Outlinecolorg', P + 'Outlinecolorb', '1')),
	('uBg', (P + 'Bgcolorr', P + 'Bgcolorg', P + 'Bgcolorb', P + 'Bgalpha')),
	('uDraw', (U + 'draw_he(parent())[0]', U + 'draw_he(parent())[1]', P + 'Stagger',
			   idx('Drawfrom', ['start', 'end', 'both', 'center']))),
	('uDraw2', (P + 'Linefade', '0', '0', '0')),
])

# glow: buffer 1 → ½ → blur → (Glow 0: vacío, no cocina)
gs = make(renderselectTOP, 'glow_sel', 175, -150)
setpar(gs, 'top', 'draw_glsl')
if getattr(gs.par, 'colorbufindex', None) is not None:
	setpar(gs, 'colorbufindex', 1)
else:
	setpar(gs, 'bufferindex', 1)
gr = make(resolutionTOP, 'glow_res', 350, -150)
connect(gr, 0, gs)
setpar(gr, 'outputresolution', 'half')
setpar(gr, 'format', 'rgba16float')
gb = make(blurTOP, 'glow_blur', 525, -150)
connect(gb, 0, gr)
setexpr(gb, 'size', P + 'Glowsize')
setpar(gb, 'extend', 'hold')
ge = make(constantTOP, 'glow_empty', 525, -300)
for n_, v_ in (('outputresolution', 'custom'), ('resolutionw', 16), ('resolutionh', 16), ('colorr', 0), ('colorg', 0),
			   ('colorb', 0), ('alpha', 0)):
	setpar(ge, n_, v_)
gw = make(switchTOP, 'glow_sw', 700, -150)
connect(gw, 0, ge)
connect(gw, 1, gb)
setexpr(gw, 'index', '1 if ' + P + 'Glow > 0 else 0')

lk = make(glslTOP, 'look_glsl', 875, 0)
connect(lk, 0, dg)
connect(lk, 1, gw)
shader(lk, 'look_shader', LOOK, 875, 150)
setpar(lk, 'outputresolution', 'useinput')
setpar(lk, 'format', 'rgba8fixed')
setpar(lk, 'inputfiltertype', 'linear')
setpar(lk, 'inputextenduv', 'hold')
glsl_uniforms(lk, [('uLook', (P + 'Glow', P + 'Grain', '0', '0'))])

no = comp.op('null_out')
no.nodeX = 1050
connect(no, 0, lk)
o = comp.op('out1')
o.nodeX = 1225

# ---------------------------------------------------------------------------
# 5. parexec: Reroll y Resync
# ---------------------------------------------------------------------------
pe = comp.op('parexec')
pe.text = '''# parexec: Reroll → otra red (Seed + 1); Resync → fase 0 del reloj.
def onValueChange(par, prev):
	return
def onValuesChanged(changes):
	return
def onPulse(par):
	comp = par.owner
	if par.name == 'Reroll':
		comp.par.Seed = (int(comp.par.Seed.eval()) + 1) % 1000
	elif par.name == 'Resync':
		if comp.par.Sync.eval() == 'timeline':
			comp.op('libclock').module.resync()
		else:
			comp.op('beat_speed').par.resetpulse.pulse()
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
setpar(pe, 'pars', 'Reroll Resync')
comp.op('data').cook(force=True)
print('{}: hecho'.format(TAG), comp.fetch('metro_stats', None))
