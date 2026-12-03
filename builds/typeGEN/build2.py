# typeGEN — build2: composición Path (el texto recorre el trazo de una forma) y su animación
# Ejecutar DENTRO del COMP, DESPUÉS de build1 (re-ejecutar build1 deja el shader de la fase 1: volver a correr build2).
#
#   Formas: Circle, Ellipse, Arc, Rectangle, Polygon, Star (esquinas redondeables), Wave, Spiral, Infinity.
#   util.build_path las muestrea por longitud de arco (1024 puntos: posición + tangente) → path_tex (Script TOP
#   32f, solo cocina tras compose). Cada letra lleva su posición a lo largo del trazo (centro de la letra), el
#   desvío de su línea base (Side) y su avance; el vertex shader la coloca sobre el trazo y la gira con la
#   tangente (Follow) o la deja recta (Upright). Fill: Natural / Fit to Path / Repeat (con Separator).
#   Animación en el shader, sin Python por frame: Travel (el texto avanza por el trazo) y Spin (gira la forma) en
#   vueltas por compás, integradas por un Speed CHOP en bucle (cambiar la velocidad no da saltos); Pulse escala la
#   forma a beat. Show Path dibuja el trazo (segmentos instanciados, ancho en px). Con algo en movimiento el render
#   va en vivo (util.moving); quieto, congelado.

comp = me.parent()
VERSION = '0.2.0'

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

def setexpr(o, name, expr):
	p = getattr(o.par, name, None)
	if p is None:
		print('build2: AVISO, {} no tiene par {}'.format(o.path, name))
		return
	p.expr = expr
	p.mode = ParMode.EXPRESSION

def make(optype, name, x, y, parent=None):
	base = parent or comp
	o = base.op(name)
	if o is not None and o.OPType != optype.__name__:
		for d in list(o.docked):
			d.dock = None
		o.destroy()
		o = None
	if o is None:
		o = base.create(optype, name)
	o.nodeX, o.nodeY = x, y
	o.viewer = True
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

def color(pg, name, label, vals):
	p0 = getattr(comp.par, name + 'r', None)
	new = p0 is None
	if new:
		ps = (pg.appendRGBA if len(vals) == 4 else pg.appendRGB)(name, label=label)
	else:
		ps = list(p0.tuplet)
		ps[0].label = label
	for p, v in zip(ps, vals):
		p.default = v
		if new:
			p.val = v
	return ps[0]

def section(p):
	try:
		p.startSection = True
	except Exception:
		pass

def en(p, expr):
	for sp in (p.tuplet if len(p.tuplet) > 1 else [p]):
		sp.enableExpr = expr

def sort_page(pg, names):
	try:
		pg.sort(*[n for n in names if getattr(comp.par, n, None) is not None or getattr(comp.par, n + 'r', None) is not None])
	except Exception as e:
		print('build2: AVISO, no pude ordenar {}: {}'.format(pg.name, e))

SHAPES = (['circle', 'ellipse', 'arc', 'rectangle', 'polygon', 'star', 'wave', 'spiral', 'infinity'],
		  ['Circle', 'Ellipse', 'Arc', 'Rectangle', 'Polygon', 'Star', 'Wave', 'Spiral', 'Infinity'])
PULSE_EVERY = (['0.25', '0.5', '1', '2', '4', '8'], ['1/4', '1/2', '1', '2', '4', '8'])
PATH_ON = "me.par.Composition == 'path'"

# ---------------------------------------------------------------------------
# 1. Parámetros (página Path)
# ---------------------------------------------------------------------------
pg = page('Path')
p = menu(pg, 'Pathshape', 'Shape', SHAPES[0], SHAPES[1], 'circle')
menu(pg, 'Pathsizeby', 'Size Relative To', ['short', 'cell'], ['Short Side', 'Canvas / Cell (W and H)'], 'short')
num(pg, 'f', 'Pathw', 'Width (× Size Relative To)', 0.7, 0.05, 1.5, (True, False))
p = num(pg, 'f', 'Pathh', 'Height (× Size Relative To)', 0.5, 0.0, 1.5, (True, False))
en(p, "me.par.Pathshape != 'circle'")
p = num(pg, 'f', 'Pathround', 'Corner Roundness', 0.0, 0.0, 1.0, (True, True))
en(p, "me.par.Pathshape in ('rectangle', 'polygon', 'star')")
p = num(pg, 'i', 'Pathsides', 'Sides / Points', 6, 3, 12, (True, True))
en(p, "me.par.Pathshape in ('polygon', 'star')")
p = num(pg, 'f', 'Pathinner', 'Inner Radius (star, spiral)', 0.5, 0.05, 0.95, (True, True))
en(p, "me.par.Pathshape in ('star', 'spiral')")
p = num(pg, 'f', 'Patharc', 'Arc Angle (°)', 180.0, 10.0, 360.0, (True, True))
en(p, "me.par.Pathshape == 'arc'")
p = num(pg, 'f', 'Pathcycles', 'Wave Cycles', 2.0, 0.25, 8.0, (True, False))
en(p, "me.par.Pathshape == 'wave'")
p = num(pg, 'f', 'Pathturns', 'Spiral Turns', 2.5, 0.5, 8.0, (True, False))
en(p, "me.par.Pathshape == 'spiral'")
num(pg, 'f', 'Pathrot', 'Shape Rotation (°)', 0.0, -180.0, 180.0, (False, False))

p = menu(pg, 'Pathfill', 'Fill', ['natural', 'fit', 'repeat'], ['Natural', 'Fit to Path', 'Repeat to Fill'], 'natural')
section(p)
text(pg, 'Pathsep', 'Separator (segments / repeats)', ' · ')
p = menu(pg, 'Pathalign', 'Align (from Start)', ['start', 'center', 'end'], ['Start', 'Center', 'End'], 'center')
en(p, "me.par.Pathfill == 'natural'")
num(pg, 'f', 'Pathstart', 'Start (along path, 0–1)', 0.0, 0.0, 1.0, (False, False))
menu(pg, 'Pathdir', 'Direction', ['cw', 'ccw'], ['Clockwise / Forward', 'Counterclockwise / Reverse'], 'cw')
menu(pg, 'Pathside', 'Side', ['above', 'center', 'below'], ['Above (baseline on path)', 'Centered on Path', 'Below (hanging)'], 'above')
menu(pg, 'Pathorient', 'Letters', ['follow', 'upright'], ['Follow Path', 'Upright'], 'follow')

p = toggle(pg, 'Pathshow', 'Show Path', False)
section(p)
p = num(pg, 'f', 'Pathlinew', 'Line Width (px)', 2.0, 0.5, 20.0, (True, False))
en(p, 'me.par.Pathshow')
p = color(pg, 'Pathlinecolor', 'Line Color', (1.0, 1.0, 1.0, 0.5))
en(p, 'me.par.Pathshow')

p = num(pg, 'f', 'Pathtravel', 'Travel (turns / bar)', 0.0, -2.0, 2.0, (False, False))
section(p)
num(pg, 'f', 'Pathspin', 'Spin (turns / bar, + = clockwise)', 0.0, -2.0, 2.0, (False, False))
num(pg, 'f', 'Pathpulse', 'Pulse (shape scale)', 0.0, 0.0, 1.0, (True, False))
p = menu(pg, 'Pathpulseevery', 'Pulse Every (beats)', PULSE_EVERY[0], PULSE_EVERY[1], '1')
en(p, 'me.par.Pathpulse > 0')
p = num(pg, 'f', 'Pathpulsedecay', 'Pulse Decay', 0.5, 0.05, 1.0, (True, True))
en(p, 'me.par.Pathpulse > 0')
sort_page(pg, ['Pathshape', 'Pathsizeby', 'Pathw', 'Pathh', 'Pathround', 'Pathsides', 'Pathinner', 'Patharc', 'Pathcycles',
			   'Pathturns', 'Pathrot', 'Pathfill', 'Pathsep', 'Pathalign', 'Pathstart', 'Pathdir', 'Pathside',
			   'Pathorient', 'Pathshow', 'Pathlinew', 'Pathlinecolor', 'Pathtravel', 'Pathspin', 'Pathpulse',
			   'Pathpulseevery', 'Pathpulsedecay'])

# Align de Layout también vale (y Rotate / Position mueven la forma)
v = getattr(comp.par, 'Version', None)
if v is not None:
	v.readOnly = False
	v.val = VERSION
	v.readOnly = True
ORDER = ['Text', 'Style', 'Layout', 'Path', 'Highlight 1', 'Highlight 2', 'Pill', 'Grid', 'Time', 'Audio', 'Modulate', 'Output', 'About']
try:
	comp.sortCustomPages(*[n for n in ORDER if n in [x.name for x in comp.customPages]])
except Exception as e:
	print('build2: AVISO, no pude ordenar páginas:', e)
print('build2: parámetros OK')

# ---------------------------------------------------------------------------
# 2. util: trazados y maqueta sobre el trazo (tras la marca: re-ejecutable)
# ---------------------------------------------------------------------------
MARK = chr(10) + '# ---- build2: Path ----' + chr(10)
UTIL2 = MARK + '''PATHN = 1024
PATHS = {}                # comp.path → {'arr': (N, 4) x, y, tx, ty en px (centro de la forma = 0), 'L', 'closed', 'P', 'off'}
TAU = 2.0 * math.pi


def _ellipse(w, h, a):
	return np.stack([0.5 * w * np.cos(a), 0.5 * h * np.sin(a)], 1)


def _round_poly(V, rnd, seg=24):
	"""Polígono → contorno con las esquinas redondeadas (rnd 0–1 = fracción de media arista)."""
	if rnd <= 0.0:
		return np.asarray(V, dtype=np.float64)
	V = np.asarray(V, dtype=np.float64)
	n = len(V)
	out = []
	for i in range(n):
		a, v, b = V[i - 1], V[i], V[(i + 1) % n]
		ua, ub = a - v, b - v
		la, lb = np.linalg.norm(ua), np.linalg.norm(ub)
		ua, ub = ua / max(la, 1e-9), ub / max(lb, 1e-9)
		th = math.acos(max(-1.0, min(1.0, float(np.dot(ua, ub)))))
		bis = ua + ub
		bn = np.linalg.norm(bis)
		if bn < 1e-6 or th < 1e-3:
			out.append(v)
			continue
		bis /= bn
		d = rnd * 0.5 * min(la, lb)
		r = d * math.tan(th / 2.0)
		c = v + bis * (d / math.cos(th / 2.0))
		p1, p2 = v + ua * d, v + ub * d
		a1 = math.atan2(p1[1] - c[1], p1[0] - c[0])
		a2 = math.atan2(p2[1] - c[1], p2[0] - c[0])
		da = (a2 - a1 + math.pi) % TAU - math.pi
		t = np.linspace(0.0, 1.0, seg)
		out.extend(np.stack([c[0] + r * np.cos(a1 + da * t), c[1] + r * np.sin(a1 + da * t)], 1))
	return np.asarray(out)


def shape_points(comp, W, H):
	"""Contorno denso de la forma (px, centro = 0), en sentido horario desde arriba; (puntos, cerrada)."""
	S = float(min(W, H))
	sh = pv(comp, 'Pathshape', 'circle')
	SW, SH = (float(W), float(H)) if pv(comp, 'Pathsizeby', 'short') == 'cell' else (S, S)
	w = float(pv(comp, 'Pathw', 0.7)) * SW
	h = w if sh == 'circle' else float(pv(comp, 'Pathh', 0.5)) * SH
	M = 4096
	if sh in ('circle', 'ellipse'):
		a = 0.5 * math.pi - np.linspace(0.0, TAU, M, endpoint=False)
		return _ellipse(w, h, a), True
	if sh == 'arc':
		span = math.radians(float(pv(comp, 'Patharc', 180.0)))
		a = np.linspace(0.5 * math.pi + span / 2.0, 0.5 * math.pi - span / 2.0, M)
		return _ellipse(w, h, a), span >= TAU - 1e-6
	if sh in ('rectangle', 'polygon', 'star'):
		rnd = float(pv(comp, 'Pathround', 0.0))
		if sh == 'rectangle':
			V = [(-w / 2, h / 2), (w / 2, h / 2), (w / 2, -h / 2), (-w / 2, -h / 2)]
		elif sh == 'polygon':
			n = int(pv(comp, 'Pathsides', 6))
			V = _ellipse(w, h, 0.5 * math.pi - TAU * np.arange(n) / n)
		else:
			n = int(pv(comp, 'Pathsides', 6))
			k = np.arange(2 * n)
			r = np.where(k % 2 == 0, 1.0, float(pv(comp, 'Pathinner', 0.5)))
			a = 0.5 * math.pi - math.pi * k / n
			V = np.stack([0.5 * w * r * np.cos(a), 0.5 * h * r * np.sin(a)], 1)
		return _round_poly(V, rnd), True
	if sh == 'wave':
		x = np.linspace(-w / 2.0, w / 2.0, M)
		y = 0.5 * h * np.sin(TAU * float(pv(comp, 'Pathcycles', 2.0)) * (x / w + 0.5))
		return np.stack([x, y], 1), False
	if sh == 'spiral':
		t = np.linspace(0.0, 1.0, M)
		a = 0.5 * math.pi - TAU * float(pv(comp, 'Pathturns', 2.5)) * t
		r = 1.0 - (1.0 - float(pv(comp, 'Pathinner', 0.5))) * t
		return np.stack([0.5 * w * r * np.cos(a), 0.5 * h * r * np.sin(a)], 1), False
	t = np.linspace(0.0, TAU, M, endpoint=False)              # infinity (lemniscata de Gerono)
	return np.stack([0.5 * w * np.sin(t), h * np.sin(t) * np.cos(t)], 1), True


def build_path(comp, W, H):
	"""Muestreo uniforme por longitud de arco: N puntos con su tangente; empieza arriba en las cerradas."""
	pts, closed = shape_points(comp, W, H)
	P = np.vstack([pts, pts[:1]]) if closed else pts
	seg = np.linalg.norm(np.diff(P, axis=0), axis=1)
	cum = np.concatenate([[0.0], np.cumsum(seg)])
	L = float(cum[-1])
	N = PATHN
	s = np.linspace(0.0, L, N, endpoint=not closed)
	R = np.stack([np.interp(s, cum, P[:, 0]), np.interp(s, cum, P[:, 1])], 1)
	if closed and pv(comp, 'Pathshape', 'circle') != 'infinity':
		i0 = int(np.argmin(np.abs(np.arctan2(R[:, 0], R[:, 1]))))   # el punto más cercano a "arriba"
		R = np.roll(R, -i0, axis=0)
	if pv(comp, 'Pathdir', 'cw') == 'ccw':
		R = np.vstack([R[:1], R[1:][::-1]]) if closed else R[::-1]
	if closed:
		T = np.roll(R, -1, axis=0) - np.roll(R, 1, axis=0)
	else:
		T = np.gradient(R, axis=0)
	T /= np.maximum(np.linalg.norm(T, axis=1, keepdims=True), 1e-9)
	arr = np.concatenate([R, T], 1).astype(np.float32)
	PATHS[comp.path] = {'arr': arr, 'L': max(L, 1e-3), 'closed': closed, 'P': max(L, 1e-3), 'off': 0.0}
	return PATHS[comp.path]


def path_layout(comp, segs, W, H):
	"""Letras sobre el trazo: X = centro de la letra a lo largo del trazo (px), Y = desvío de la línea base,
	A = avance (el shader centra la letra en su punto)."""
	pd = build_path(comp, W, H)
	L, closed = pd['L'], pd['closed']
	size = float(pv(comp, 'Size', 0.1)) * H
	track = float(pv(comp, 'Tracking', 0.0))
	tr = track * size
	capr = cap_ratio(comp, 0)
	fill = pv(comp, 'Pathfill', 'natural')
	sep = str(pv(comp, 'Pathsep', ' · '))
	sepl = build_line(comp, [(sep, 0)], size, track, -1) if sep else {'g': [], 'w': 0.0, 'size': size, 'n': 0}
	# una tira: seg 1, sep, seg 2… (Fit y Repeat en una cerrada: separador también al final, en la junta)
	units = []
	for i, r in enumerate(segs):
		if i:
			units.append(sepl)
		units.append(build_line(comp, r, size, track, i))
	if not units:
		return []
	loop = fill == 'repeat' or (fill == 'fit' and closed)
	if loop and sep:
		units.append(sepl)
	g, x, gi, wd = [], 0.0, 0, 0
	for j, u in enumerate(units):
		for gg in u['g']:
			g.append(dict(gg, x=x + gg['x'], gi=gi + gg['ci'], word=wd + gg['word']))
		x += u['w'] + (tr if j < len(units) - 1 else 0.0)
		gi += u['n']
		wd += max([gg['word'] for gg in u['g']] or [0]) + 1
	Wt = x + (tr if loop else 0.0)                    # ancho de la tira (con la junta si da la vuelta)
	nch = max(gi, 1)

	def scale(f):
		for gg in g:
			gg['x'] *= f
			gg['k'] *= f
			gg['adv'] *= f
			gg['size'] *= f

	extra, copies, period, off = 0.0, 1, L, 0.0
	s0 = float(pv(comp, 'Pathstart', 0.0)) * L
	if fill == 'repeat':
		if Wt > L:
			scale(L / Wt)
			Wt = L
		if closed:
			copies = max(1, int(L // Wt))
			extra = (L - copies * Wt) / float(copies * nch)
			Wt += extra * nch
		else:
			copies = int(math.ceil(L / Wt)) + 1
			period = copies * Wt
	elif fill == 'fit':
		span = Wt if closed else (g[-1]['x'] + g[-1]['adv'] if g else Wt)
		if span > L:
			scale(L / span)
			span = L
		gaps = nch if closed else max(len(set(gg['gi'] for gg in g)) - 1, 1)
		if not closed:                                # de la primera letra (en 0) al final de la última (en L)
			idx = sorted(set(gg['gi'] for gg in g))
			rank = {v: k for k, v in enumerate(idx)}
			extra = (L - span) / float(max(len(idx) - 1, 1))
			for gg in g:
				gg['gi'] = rank[gg['gi']]
		else:
			extra = (L - span) / float(gaps)
		if not closed:
			period, off = L + span, span
	else:                                             # natural
		avail = L - (sepl['w'] + 2.0 * tr if closed else 0.0)
		if Wt > avail:
			scale(avail / Wt)
			Wt = avail
		al = pv(comp, 'Pathalign', 'center')
		if closed:
			s0 -= {'start': 0.0, 'center': Wt / 2.0, 'end': Wt}[al]
		else:
			s0 += {'start': 0.0, 'center': (L - Wt) / 2.0, 'end': L - Wt}[al]
			period, off = L + Wt, Wt
	pd['P'], pd['off'] = max(period, 1e-3), off
	side = pv(comp, 'Pathside', 'above')
	out = []
	for c in range(copies):
		base = s0 + c * Wt
		for gg in g:
			cap = capr * gg['size']
			y = 0.0 if side == 'above' else (-cap / 2.0 if side == 'center' else -cap)
			out.append(dict(gg, X=base + gg['x'] + gg['gi'] * extra + gg['adv'] / 2.0, Y=y, A=gg['adv'], P=True, cp=c))
	return out


_variants_b1 = variants


def variants(comp, segs):
	"""+ los caracteres del separador (también van al atlas de la fuente base)."""
	need = _variants_b1(comp, segs)
	if pv(comp, 'Composition', 'center') == 'path':
		need.setdefault(0, set()).update(str(pv(comp, 'Pathsep', '')))
	return need


_layout_b1 = layout


def layout(comp, segs, W, H):
	if pv(comp, 'Composition', 'center') == 'path':
		return path_layout(comp, segs, W, H)
	return _layout_b1(comp, segs, W, H)


def fill_path(scriptOp):
	"""onCook de path_tex: el trazo muestreado (1 fila × N, rgba32f)."""
	pd = PATHS.get(scriptOp.parent().path)
	arr = pd['arr'] if pd is not None else np.zeros((PATHN, 4), dtype=np.float32)
	scriptOp.copyNumpyArray(arr.reshape(1, PATHN, 4).astype(np.float32))


def path_state(comp):
	"""Longitud, periodo, desvío, cerrada y nº de segmentos a dibujar → state (los leen los uniforms)."""
	pd = PATHS.get(comp.path)
	if pd is None:
		W, H = layout_size(comp)
		pd = build_path(comp, W, H)
	st = comp.op('state')
	vals = {'pathlen': pd['L'], 'pathperiod': pd['P'], 'pathoff': pd['off'], 'pathclosed': float(pd['closed']),
			'pathsegs': float(PATHN if pd['closed'] else PATHN - 1)}
	for j in range(st.seq.const.numBlocks):
		n = getattr(st.par, 'const%dname' % j).eval()
		if n in vals:
			p = getattr(st.par, 'const%dvalue' % j)
			if abs(float(p.eval()) - vals[n]) > 1e-4:
				p.val = vals[n]
	pt = comp.op('path_tex')
	if pt is not None:
		pt.cook(force=True)


_compose_b1 = compose


def compose(comp):
	W, H = layout_size(comp)
	if pv(comp, 'Composition', 'center') != 'path':
		build_path(comp, W, H)                        # el trazo existe igual (Show Path lo ignora fuera de Path)
	out = _compose_b1(comp)
	path_state(comp)
	return out


def path_center(comp):
	W, H = layout_size(comp)
	return W / 2.0 + float(pv(comp, 'Posx', 0.0)) * W, H / 2.0 + float(pv(comp, 'Posy', 0.0)) * H


def motion_rate(comp, which):
	"""Vueltas por segundo de Travel / Spin (vueltas por compás de 4 beats)."""
	if pv(comp, 'Composition', 'center') != 'path':
		return 0.0
	v = float(pv(comp, 'Pathtravel' if which == 'travel' else 'Pathspin', 0.0))
	return v * rate(comp) / 4.0


def moving(comp):
	if pv(comp, 'Composition', 'center') != 'path':
		return False
	return (float(pv(comp, 'Pathtravel', 0.0)) != 0.0 or float(pv(comp, 'Pathspin', 0.0)) != 0.0
			or float(pv(comp, 'Pathpulse', 0.0)) > 0.0)
'''
ut = comp.op('util')
txt = ut.text
if MARK in txt:
	txt = txt[:txt.index(MARK)]
ut.text = txt + UTIL2

# ---------------------------------------------------------------------------
# 3. Operadores: trazo, movimiento, estado
# ---------------------------------------------------------------------------
U = "op('util').module."
pcb = make(textDAT, 'path_cb', 350, 0)
pcb.par.language = 'python'
pcb.text = '''def onSetupParameters(scriptOp):
	return

def onCook(scriptOp):
	op('util').module.fill_path(scriptOp)
	return
'''
pt = make(scriptTOP, 'path_tex', 525, 0)
setpar(pt, 'callbacks', pcb.name)
for d in list(pt.docked):
	if d != pcb:
		d.destroy()

for n in ('motion_rate', 'motion_speed', 'null_motion'):   # 0.2.0 previa: un solo Speed CHOP para los dos
	if comp.op(n) is not None:
		comp.op(n).destroy()
# Travel y Spin integrados (cambiar la velocidad no da saltos), en bucle 0..1; con velocidad 0 vuelven a 0
for k, (n, par) in enumerate((('travel', 'Pathtravel'), ('spin', 'Pathspin'))):
	y = -350 - 125 * k
	r_ = make(constantCHOP, 'rate_' + n, 0, y)
	setpar(r_, 'const0name', n)
	setexpr(r_, 'const0value', U + "motion_rate(parent(), '%s')" % n)
	s_ = make(speedCHOP, 'speed_' + n, 175, y)
	connect(s_, 0, r_)
	setpar(s_, 'limittype', 'loop')
	setpar(s_, 'min', 0)
	setpar(s_, 'max', 1)
	setpar(s_, 'resetcondition', 'on')
	setpar(s_, 'resetvalue', 0)
	setexpr(s_, 'reset', "parent().par.%s == 0 or parent().par.Composition.eval() != 'path'" % par)
	n_ = make(nullCHOP, 'null_' + n, 350, y)
	connect(n_, 0, s_)
	setpar(n_, 'cooktype', 'always')              # si no, el Speed CHOP solo avanza cuando alguien mira la salida (#357)
mg = make(constantCHOP, 'motion', 525, -350)               # una muestra, 4 canales → uniform vec4 uMotion[1]
mg.seq.const.numBlocks = 4
for j, (n, e) in enumerate((('travel', "op('null_travel')[0]"), ('spin', "op('null_spin')[0]"),
							('beats', "op('null_beats')[0]"), ('pad', '0'))):
	setpar(mg, 'const%dname' % j, n)
	setexpr(mg, 'const%dvalue' % j, e)
nmg = make(nullCHOP, 'null_motion_gl', 700, -350)
connect(nmg, 0, mg)

st = comp.op('state')
NAMES = ['segments', 'glyphs', 'atlascell', 'atlasbl', 'pathlen', 'pathperiod', 'pathoff', 'pathclosed', 'pathsegs']
st.seq.const.numBlocks = len(NAMES)
for j, n in enumerate(NAMES):
	if getattr(st.par, 'const%dname' % j).eval() != n:
		setpar(st, 'const%dname' % j, n)

# ---------------------------------------------------------------------------
# 4. Shaders: glifos sobre el trazo + línea del trazo
# ---------------------------------------------------------------------------
COMMON = '''uniform vec4 uRes;       // xy = lienzo (px)
uniform vec4 uPathA;     // modo Path (1), longitud, periodo, letras rectas (1)
uniform vec4 uPathB;     // centro x, y (px), giro (rad), cerrada (1)
uniform vec4 uPathC;     // Pulse, Every (beats), Decay, desvío del periodo (abiertas)
uniform vec4 uMotion[1]; // Travel (0–1), Spin (0–1), beats, ·
uniform sampler2D sPath; // trazo: x, y, tangente (px, centro de la forma = 0)

mat2 rot2(float a)
{
	float c = cos(a);
	float s = sin(a);
	return mat2(c, s, -s, c);
}

float pathPulse()
{
	if (uPathC.x <= 0.0) return 1.0;
	float ph = fract(uMotion[0].z / max(uPathC.y, 1e-3));
	float k = max(1.0 - ph / max(uPathC.z, 1e-3), 0.0);
	return 1.0 + uPathC.x * k * k;
}

float pathRot()
{
	return uPathB.z - uMotion[0].y * 6.28318530718;      // Spin positivo = horario (como carouselGEN)
}

vec4 pathAt(float s)
{
	int N = textureSize(sPath, 0).x;
	float L = max(uPathA.y, 1e-3);
	float f;
	int i0;
	int i1;
	if (uPathB.w > 0.5) {
		f = mod(s, L) / L * float(N);
		i0 = int(floor(f)) % N;
		i1 = (i0 + 1) % N;
	} else {
		f = clamp(s / L, 0.0, 1.0) * float(N - 1);
		i0 = min(int(floor(f)), N - 1);
		i1 = min(i0 + 1, N - 1);
	}
	float t = fract(f);
	vec4 a = texelFetch(sPath, ivec2(i0, 0), 0);
	vec4 b = texelFetch(sPath, ivec2(i1, 0), 0);
	vec2 tg = a.zw + (b.zw - a.zw) * t;
	return vec4(mix(a.xy, b.xy, t), tg / max(length(tg), 1e-6));
}

vec2 pathToCanvas(vec2 p)
{
	return uPathB.xy + rot2(pathRot()) * (p * pathPulse());
}
'''
VERT = '''// glyph_mat: un rectángulo 1 × 1 por letra = su celda del atlas.
// Sin Path: custom attrib 0 = (x, y de la pluma en px, giro, escala lienzo / atlas).
// Con Path: attrib 0 = (centro de la letra a lo largo del trazo en px, desvío de la línea base, avance, escala).
// attrib 1 = (celda x0, y0 en el atlas, pluma dentro de la celda, variante), 2 = color RGBA, 3 = (estilo, segmento, palabra, índice).
uniform vec4 uAtlas0;    // celda px, línea base en la celda, ancho y alto del atlas
''' + COMMON + '''
out Vertex {
	vec2 uv;
	vec4 col;
} oVert;

void main()
{
	vec3 p = TDPos();
	vec2 q = p.xy + 0.5;
	vec4 a0 = TDInstanceCustomAttrib0();
	vec4 a1 = TDInstanceCustomAttrib1();
	vec4 a2 = TDInstanceCustomAttrib2();
	vec4 at = uAtlas0;
	vec2 loc = (q * at.x - vec2(a1.z, at.y)) * a0.w;
	vec2 pos;
	float vis = 1.0;
	if (uPathA.x > 0.5) {
		float P = max(uPathA.z, 1e-3);
		float s = mod(a0.x + uPathC.w + uMotion[0].x * P, P) - uPathC.w;
		if (uPathB.w < 0.5 && (s < 0.0 || s > uPathA.y)) vis = 0.0;
		vec4 pt = pathAt(s);
		vec2 t = rot2(pathRot()) * pt.zw;
		vec2 n = vec2(-t.y, t.x);
		float ang = uPathA.w > 0.5 ? 0.0 : atan(t.y, t.x);
		pos = pathToCanvas(pt.xy) + n * a0.y + rot2(ang) * (loc - vec2(0.5 * a0.z, 0.0));
	} else {
		pos = a0.xy + rot2(a0.z) * loc;
	}
	oVert.uv = (a1.xy + q * at.x) / at.zw;
	oVert.col = vec4(a2.rgb, a2.a * vis);
	gl_Position = vec4(pos / uRes.xy * 2.0 - 1.0, 0.0, 1.0);
}
'''
LVERT = '''// path_mat: un segmento del trazo por instancia (entre la muestra i y la siguiente), ancho en px.
uniform vec4 uLine;      // ancho (px), ·, ·, ·
''' + COMMON + '''
out Vertex {
	float d;
} oVert;

void main()
{
	vec3 p = TDPos();
	vec2 q = p.xy + 0.5;
	int N = textureSize(sPath, 0).x;
	int i = TDInstanceID();
	int j = uPathB.w > 0.5 ? (i + 1) % N : min(i + 1, N - 1);
	vec2 a = pathToCanvas(texelFetch(sPath, ivec2(i, 0), 0).xy);
	vec2 b = pathToCanvas(texelFetch(sPath, ivec2(j, 0), 0).xy);
	vec2 dir = b - a;
	dir = dir / max(length(dir), 1e-6);
	vec2 n = vec2(-dir.y, dir.x);
	float hw = 0.5 * uLine.x + 1.0;
	oVert.d = (q.y - 0.5) * 2.0 * hw;
	vec2 pos = mix(a, b, q.x) + n * oVert.d;
	gl_Position = vec4(pos / uRes.xy * 2.0 - 1.0, 0.0, 1.0);
}
'''
LPIX = '''// path_mat: línea con antialias de 1 px; salida premultiplicada.
uniform vec4 uLine;
uniform vec4 uLineCol;   // RGBA (recto)

in Vertex {
	float d;
} iVert;

out vec4 oFragColor;

void main()
{
	TDCheckDiscard();
	float a = clamp(0.5 * uLine.x + 0.5 - abs(iVert.d), 0.0, 1.0) * uLineCol.a;
	if (a <= 0.0005) discard;
	oFragColor = TDOutputSwizzle(vec4(uLineCol.rgb * a, a));
}
'''
comp.op('glyph_vertex').text = VERT

def set_path_uniforms(mat, first_vec, first_sampler):
	"""uPathA / B / C (a partir del bloque vec first_vec), sPath y el array uMotion en un GLSL MAT."""
	mat.seq.vec.numBlocks = max(mat.seq.vec.numBlocks, first_vec + 3)
	defs = (
		('uPathA', ("1 if parent().par.Composition.eval() == 'path' else 0", "op('state')['pathlen']",
					"op('state')['pathperiod']", "1 if parent().par.Pathorient.eval() == 'upright' else 0")),
		('uPathB', (U + 'path_center(parent())[0]', U + 'path_center(parent())[1]',
					'math.radians(parent().par.Pathrot + parent().par.Rotate)', "op('state')['pathclosed']")),
		('uPathC', ('parent().par.Pathpulse', 'float(parent().par.Pathpulseevery.eval())', 'parent().par.Pathpulsedecay',
					"op('state')['pathoff']")),
	)
	for k, (name, exprs) in enumerate(defs):
		b = first_vec + k
		setpar(mat, 'vec%dname' % b, name)
		for cn, e in zip('xyzw', exprs):
			setexpr(mat, 'vec%dvalue%s' % (b, cn), e)
	mat.seq.sampler.numBlocks = max(mat.seq.sampler.numBlocks, first_sampler + 1)
	setpar(mat, 'sampler%dname' % first_sampler, 'sPath')
	setpar(mat, 'sampler%dtop' % first_sampler, 'path_tex')
	setpar(mat, 'sampler%dfilter' % first_sampler, 'nearest')
	mat.seq.array.numBlocks = 1
	setpar(mat, 'array0name', 'uMotion')
	setpar(mat, 'array0type', 'vec4')
	setpar(mat, 'array0chop', 'null_motion_gl')
	setpar(mat, 'array0arraytype', 'uniformarray')

gm = comp.op('glyph_mat')
set_path_uniforms(gm, 2, 1)                       # vec0 = uRes, vec1 = uAtlas0 (build1)

lm = make(glslMAT, 'path_mat', 700, -150)
lv = make(textDAT, 'path_vertex', 875, -150)
lv.par.language = 'glsl'
lv.text = LVERT
lp = make(textDAT, 'path_pixel', 1050, -150)
lp.par.language = 'glsl'
lp.text = LPIX
for d in list(lm.docked):
	if d not in (lv, lp):
		d.destroy()
lv.dock = lm
lp.dock = lm
setpar(lm, 'vdat', lv.name)
setpar(lm, 'pdat', lp.name)
lm.seq.vec.numBlocks = 6
setpar(lm, 'vec0name', 'uRes')
setexpr(lm, 'vec0valuex', U + 'canvas(parent())[0]')
setexpr(lm, 'vec0valuey', U + 'canvas(parent())[1]')
set_path_uniforms(lm, 1, 0)
setpar(lm, 'vec4name', 'uLine')
setexpr(lm, 'vec4valuex', 'parent().par.Pathlinew')
setpar(lm, 'vec5name', 'uLineCol')
for cn in 'rgba':
	setexpr(lm, 'vec5value%s' % {'r': 'x', 'g': 'y', 'b': 'z', 'a': 'w'}[cn], 'parent().par.Pathlinecolor%s' % cn)
setpar(lm, 'blending', True)
setpar(lm, 'srcblend', 'one')
setpar(lm, 'destblend', 'omsa')
setpar(lm, 'srcblenda', 'one')
setpar(lm, 'destblenda', 'omsa')
setpar(lm, 'depthtest', False)
setpar(lm, 'depthwriting', False)
setpar(lm, 'cullface', 'neither')

pg_ = make(geometryCOMP, 'path_geo', 700, 0)
for o in list(pg_.children):
	if o.name != 'rect':
		o.destroy()
rc = make(rectangleSOP, 'rect', 0, 0, parent=pg_)
setpar(rc, 'sizex', 1)
setpar(rc, 'sizey', 1)
rc.render = True
rc.display = True
setpar(pg_, 'material', 'path_mat')
setpar(pg_, 'instancing', True)
setpar(pg_, 'instancecountmode', 'manual')
setexpr(pg_, 'numinstances', "int(op('state')['pathsegs'])")
for a_ in ('instancetx', 'instancety', 'instancetz', 'instancesx', 'instancesy', 'instancesz'):
	setpar(pg_, a_, '')
setexpr(pg_, 'render', "parent().par.Pathshow and parent().par.Composition.eval() == 'path'")
setpar(pg_, 'drawpriority', 1)                    # el número más alto se dibuja antes: el trazo debajo
setpar(comp.op('glyph_geo'), 'drawpriority', 0)
setpar(comp.op('render'), 'geometry', 'glyph_geo path_geo')

# ---------------------------------------------------------------------------
# 5. Ejecutores: el Parameter Execute ya rehace la maqueta con cualquier par (build1)
# ---------------------------------------------------------------------------
try:
	comp.clearScriptErrors(recurse=True)
except Exception:
	pass
ut.module.init(comp)
print('build2: OK', VERSION)
