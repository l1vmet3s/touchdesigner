# mapOUT — build2: ventana de edición (fase 2): pestañas Input / Output, ratón, teclado, imán, zoom, deshacer
# Ejecutar DENTRO del COMP después de build1 (re-ejecutar build1 obliga a re-ejecutar este). Idempotente.
#
#   win (Window COMP, enganchada solo mientras está abierta) → editor (Container, sigue el tamaño de la ventana)
#     side   = null_side   ← side_glsl ← side_data (cajas) + side_txt (textos)      lista, herramientas y ayudas
#     canvas = null_canvas ← canvas_glsl ← ed_src (imagen) + items_render (líneas y tiradores) + canvas_txt
#     tabs   = pestañas propias; params = Parameter COMP con la página elegida (con las de TouchDesigner, la barra tapaba los controles)
#   canvas_exec / side_exec (Panel Execute) y keys (Keyboard In) → util. Cerrada, no cocina ni calcula nada.

comp = me.parent()
VERSION = '1.1.0'


def setpar(o, name, val):
	p = getattr(o.par, name, None)
	if p is None:
		print('build2: AVISO, {} no tiene par {}'.format(o.path, name))
		return None
	try:
		p.val = val
		if p.mode != ParMode.CONSTANT:
			p.mode = ParMode.CONSTANT
		if p.style == 'Menu' and isinstance(val, str) and p.eval() != val:
			print('build2: AVISO, {}.{} no acepta {!r}'.format(o.path, name, val))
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


def make(optype, name, x, y, parent_=None):
	q = parent_ or comp
	o = q.op(name)
	if o is not None and o.OPType != optype.__name__:
		o.destroy()
		o = None
	if o is None:
		o = q.create(optype, name)
	o.nodeX, o.nodeY = x, y
	return o


def connect(dst, idx, src):
	ic = dst.inputConnectors[idx]
	if ic.connections and ic.connections[0].owner != src:
		ic.disconnect()
	if not ic.connections:
		ic.connect(src)


def text_dat(name, x, y, txt, lang='python'):
	d = make(textDAT, name, x, y)
	d.text = txt
	setpar(d, 'language', lang)
	return d


def undock(o, keep=()):
	for d in list(o.docked):
		if d.name not in keep:
			d.destroy()


# ---------------------------------------------------------------------------
# 1. Parámetros
# ---------------------------------------------------------------------------
def page(name):
	return next(p for p in comp.customPages if p.name == name)


if getattr(comp.par, 'Openeditor', None) is None:
	page('Map').appendPulse('Openeditor', label='Open / Close Editor')
comp.par.Openeditor.label = 'Open / Close Editor'
if getattr(comp.par, 'Selname', None) is None:
	page('Selected').appendStr('Selname', label='Name')
if getattr(comp.par, 'Selopacity', None) is None:
	p = page('Selected').appendFloat('Selopacity', label='Opacity')[0]
	p.default = p.val = 1
	p.min, p.max, p.clampMin, p.clampMax, p.normMin, p.normMax = 0, 1, True, True, 0, 1
page('Map').sort('Openeditor', *dict.fromkeys(p.tupletName for p in page('Map').pars if p.name != 'Openeditor'))
TOP = ('Selname', 'Source', 'Outscreen', 'Selopacity', 'Soft', 'Cutinvert')
page('Selected').sort(*TOP, *[p.name for p in page('Selected').pars if p.name not in TOP])
comp.par.Testcard.startSection = True
comp.par.Inx.startSection = True
p = comp.par.Version
p.readOnly = False
p.default = p.val = VERSION
p.readOnly = True

# ---------------------------------------------------------------------------
# 2. Lógica. Sin comillas triples simples ni barras invertidas dentro.
# ---------------------------------------------------------------------------
MARK = '# ---- build2: ventana de edición'
UTIL2 = MARK + ''' ----
# Espacio = px de la imagen de entrada (Input) o de la salida (Output), y hacia abajo. Vista = px del lienzo de la ventana.
import math

SW, PW, TH = 232, 420, 34                              # anchos de la lista y de los parametros
FLU, WHITE, GREY, CYAN = (0.863, 1.0, 0.18), (0.96, 0.96, 0.94), (0.45, 0.45, 0.42), (0.18, 0.95, 1.0)
MAG = (1.0, 0.36, 0.96)                          # slices de otras pantallas en OUTPUT
HANDLES = [(-1, -1), (0, -1), (1, -1), (1, 0), (1, 1), (0, 1), (-1, 1), (-1, 0)]
ARROWS = {'left': (-1, 0), 'right': (1, 0), 'up': (0, -1), 'down': (0, 1)}
VKEYS = {'left': 0x25, 'up': 0x26, 'right': 0x27, 'down': 0x28, 'space': 0x20}
GRAB = 11                                        # px de la vista para coger un tirador
SNAP = 7                                         # px de la vista a los que salta el iman
SEL = SEL + ('Selname', 'Selopacity')


def ed(comp):
	s = state(comp)
	if 'ed' not in s:
		s['ed'] = {'open': False, 'age': 0, 'tab': 'out', 'mode': 'points', 'snap': True, 'picks': {sel(comp)}, 'pts': set(),
				   'view': {}, 'drag': None, 'lines': [None, None], 'held': {}, 'scroll': 0, 'hits': [], 'dirty': False, 'read': ''}
	return s['ed']


def is_open(comp):
	return ed(comp)['open']


# ---- vista
def cv(comp):
	st = comp.op('ed_state')
	return st['cw'].eval(), st['ch'].eval()


def space(comp, tab):
	return size(comp) if tab == 'out' else src_size(comp)


def all_view(comp):
	"""OUTPUT con todas las pantallas una al lado de otra."""
	e = ed(comp)
	return bool(e.get('all')) and e['tab'] == 'out' and nscreens(comp) > 1


def layout(comp):
	"""ALL: x de cada pantalla, sus tamaños y el del conjunto (px; arriba alineadas, con un hueco entre ellas)."""
	zs = [size(comp, k) for k in range(nscreens(comp))]
	gap = round(max(z[0] for z in zs) * 0.04)
	xs, x = [], 0
	for z in zs:
		xs.append(x)
		x += z[0] + gap
	return xs, zs, (x - gap, max(z[1] for z in zs))


def off(comp, k=None):
	"""Donde empieza en la vista la pantalla k (la del elegido): solo en ALL."""
	if not all_view(comp):
		return 0, 0
	xs = layout(comp)[0]
	return xs[min(sel_screen(comp) if k is None else k, len(xs) - 1)], 0


def vspace(comp):
	"""Tamaño de lo que enseña el lienzo."""
	return layout(comp)[2] if all_view(comp) else space(comp, ed(comp)['tab'])


_SC = []                                             # pantalla que manda en size() mientras se dibuja o se busca en otra
_size_b2 = size


def size(comp, k=None):
	return _size_b2(comp, _SC[-1] if k is None and _SC else k)


def vkey(comp):
	"""Cada entrada guarda su propio zoom."""
	t = ed(comp)['tab']
	if all_view(comp):
		return (t, 'all')
	return (t, get_geo(comp, sel(comp)).get('n', 0)) if t == 'in' else (t, sel_screen(comp))


def hidden(comp, g, tab):
	"""En Input solo se ven los slices de la misma entrada que el elegido; en Output, los de su pantalla."""
	if tab == 'out':
		return g.get('sc', 0) != sel_screen(comp)
	return bool(g.get('k') or g.get('n', 0) != get_geo(comp, sel(comp)).get('n', 0))


def mates(comp):
	"""Los elegidos que se mueven juntos."""
	e = ed(comp)
	return [k for k in sorted(picks(comp)) if k == sel(comp) or not hidden(comp, get_geo(comp, k), e['tab'])]


def view(comp):
	"""(cx, cy, z): centro de la vista en px del espacio y zoom."""
	e = ed(comp)
	t = vkey(comp)
	v = e['view'].get(t)
	if v is None:
		(W, H), (w, h) = vspace(comp), cv(comp)
		v = e['view'][t] = [W / 2, H / 2, max(min((w - 70) / W, (h - 110) / H), 0.01)]
	return v


def to_view(comp, p):
	(cx, cy, z), (w, h), (ox, oy) = view(comp), cv(comp), off(comp)
	return (p[0] + ox - cx) * z + w / 2, (p[1] + oy - cy) * z + h / 2


def to_strip(comp, x, y):
	(cx, cy, z), (w, h) = view(comp), cv(comp)
	return (x - w / 2) / z + cx, (y - h / 2) / z + cy


def to_space(comp, x, y):
	"""Px de la pantalla del elegido (en ALL, quitando donde empieza)."""
	(px, py), (ox, oy) = to_strip(comp, x, y), off(comp)
	return px - ox, py - oy


def zoom_at(comp, x, y, f):
	v, (w, h) = view(comp), cv(comp)
	p = to_strip(comp, x, y)
	v[2] = min(max(v[2] * f, 0.02), 40.0)
	v[0], v[1] = p[0] - (x - w / 2) / v[2], p[1] - (y - h / 2) / v[2]


# ---- formas en px del espacio
def frame(comp, g, tab):
	"""Marco para escalar y girar: centro, giro (rad), medio ancho y medio alto."""
	W, H = space(comp, tab)
	if tab == 'in':
		x, y, w, h, r = g['i']
		return (x * W, y * H), math.radians(r), abs(w) * W / 2, abs(h) * H / 2
	x, y, w, h = box(g['q'])
	return (x * W, y * H), 0.0, w * W / 2, h * H / 2


def rot(a, x, y):
	c, s = math.cos(a), math.sin(a)
	return c * x - s * y, s * x + c * y


def outline(comp, g, tab):
	"""Las 4 esquinas en px del espacio (TL, TR, BR, BL)."""
	if tab == 'out':
		W, H = space(comp, tab)
		return [(p[0] * W, p[1] * H) for p in g['q']]
	c, a, hw, hh = frame(comp, g, tab)
	out = []
	for sx, sy in ((-1, -1), (1, -1), (1, 1), (-1, 1)):
		x, y = rot(a, sx * hw, sy * hh)
		out.append((c[0] + x, c[1] + y))
	return out


def shift(comp, g, tab, dx, dy):
	"""Copia de la forma movida (px del espacio)."""
	W, H = space(comp, tab)
	g = parse(dump(g))
	if tab == 'in':
		g['i'][0] += dx / W
		g['i'][1] += dy / H
	else:
		g['q'] = [[p[0] + dx / W, p[1] + dy / H] for p in g['q']]
	return g


def inside(p, poly):
	ok, n = False, len(poly)
	for i in range(n):
		(x0, y0), (x1, y1) = poly[i], poly[i - 1]
		if (y0 > p[1]) != (y1 > p[1]) and p[0] < (x1 - x0) * (p[1] - y0) / (y1 - y0) + x0:
			ok = not ok
	return ok


def handles(comp, g, tab, mode):
	"""[(clase, dato, punto)] del slice elegido."""
	if tab == 'in' and g.get('k'):
		return []
	if mode == 'shape':
		return [('pt', i, p) for i, p in enumerate(rim_xy(comp, g, tab))] + [('mid', i, p) for i, p in enumerate(rim_xy(comp, g, tab, True))]
	if tab == 'out' and mode == 'points':
		return [('pt', i, p) for i, p in enumerate(outline(comp, g, tab))]
	if tab == 'out' and mode == 'warp':
		return [('tg', k, p) for k, p in grips(comp, g, ed(comp)['pts'])] + [('pt', i, p) for i, p in enumerate(nodes(comp, g))]
	c, a, hw, hh = frame(comp, g, tab)
	out = []
	for hx, hy in HANDLES:
		x, y = rot(a, hx * hw, hy * hh)
		out.append(('sc', (hx, hy), (c[0] + x, c[1] + y)))
	x, y = rot(a, 0, -hh - 28 / view(comp)[2])
	out.append(('ro', None, (c[0] + x, c[1] + y)))
	return out


def slice_at(comp, p):
	tab = ed(comp)['tab']
	for k in range(count(comp)):
		g = get_geo(comp, k)
		if not hidden(comp, g, tab) and inside(p, edge(comp, g, tab)):
			return k
	if all_view(comp):                               # en ALL, el de otra pantalla que haya debajo
		(ox, oy), ns = off(comp), nscreens(comp)
		for k in range(count(comp)):
			g = get_geo(comp, k)
			j = g.get('sc', 0)
			if hidden(comp, g, tab) and j < ns:
				o = off(comp, j)
				_SC.append(j)
				try:
					if inside((p[0] + ox - o[0], p[1] + oy - o[1]), edge(comp, g, tab)):
						return k
				finally:
					_SC.pop()
	return None


# ---- iman
def targets(comp, skip, own=()):
	"""Lineas a las que se pega: bordes y centro del lienzo, esquinas y centro de los demas slices."""
	tab = ed(comp)['tab']
	W, H = space(comp, tab)
	xs, ys = [0, W / 2, W], [0, H / 2, H]
	pts = list(own)
	for k in range(count(comp)):
		if k not in skip:
			g = get_geo(comp, k)
			if hidden(comp, g, tab):
				continue
			o = outline(comp, g, tab)
			pts += o + [box(o)[:2]] + (rim_xy(comp, g, tab) if g.get('o') else [])
			if tab == 'out' and g.get('w'):              # los puntos del borde de su malla
				c, r = g['w']['c'], g['w']['r']
				pts += [p for i, p in enumerate(nodes(comp, g)) if i % (c + 1) in (0, c) or i // (c + 1) in (0, r)]
	return xs + [p[0] for p in pts], ys + [p[1] for p in pts]


def snap_to(comp, pts, tg, on):
	"""Correccion (dx, dy) para que el punto mas cercano caiga en una linea; apunta las lineas para dibujarlas."""
	e = ed(comp)
	e['lines'] = [None, None]
	if not on:
		return 0.0, 0.0
	out, lim = [0.0, 0.0], SNAP / view(comp)[2]
	for a in (0, 1):
		best = min(((abs(t - p[a]), t - p[a], t) for p in pts for t in tg[a]), default=None)
		if best is not None and best[0] <= lim:
			out[a], e['lines'][a] = best[1], best[2]
	return tuple(out)


# ---- elegir
def pick(comp, k, add=False):
	e = ed(comp)
	if k != sel(comp):
		e['pts'] = set()
	if add:
		if k in e['picks'] and len(e['picks']) > 1:
			e['picks'].discard(k)
			k = min(e['picks']) if k == sel(comp) else sel(comp)
		else:
			e['picks'].add(k)
	elif k not in e['picks'] or add is None:
		e['picks'] = {k}
	e['picks'].add(k)
	if is_mask(comp, k):
		e['tab'] = 'out'                             # las mascaras viven en la salida
	if sel(comp) != k:
		comp.par.Select = k + 1
		load_selected(comp)


def picks(comp):
	e = ed(comp)
	e['picks'] = {k for k in e['picks'] if k < count(comp)}
	if sel(comp) not in e['picks']:
		e['picks'] = {sel(comp)}
	return e['picks']


def edge(comp, g, tab):
	"""Contorno real del slice (px del espacio): con subdivisiones, el de la malla."""
	if g.get('o') or g.get('k'):
		return [tuple(p) for p in (contour(g, src_size(comp, g), size(comp), tab) * space(comp, tab)).tolist()]
	return border(comp, g, tab)


def border(comp, g, tab):
	"""El slice entero, sin recortar."""
	if tab == 'in' or not g.get('w'):
		return outline(comp, g, tab)
	w = get_w(g)
	nu, nv = ((w['c'], w['r']) if not w['m'] else (max(36, 2 * w['c']), max(36, 2 * w['r'])))
	u, v = np.arange(nu + 1) / nu, np.arange(nv + 1) / nv
	L, R = surface(w, (0, 1), v).transpose(1, 0, 2)
	T, B = surface(w, u, (0, 1))
	P = np.concatenate([T[:-1], R[:-1], B[:0:-1], L[:0:-1]])
	return [tuple(p) for p in (out_pts(g, P) * size(comp)).tolist()]


def nodes(comp, g):
	"""Puntos de la malla en px de la salida."""
	return [tuple(p) for p in (out_pts(g, get_w(g)['P'].reshape(-1, 2)) * size(comp)).tolist()]


def grips(comp, g, pts):
	"""Tiradores Bezier de los puntos elegidos: [((punto, eje, sentido), xy)]"""
	w = get_w(g)
	if not w['m'] or len(pts) > 6:                   # con muchos puntos elegidos, solo estorban
		return []
	T, c, r, out = tangents(w), w['c'], w['r'], []
	for k in sorted(pts):
		j, i = divmod(k, c + 1)
		if j > r:
			continue
		for a, n, hi in ((0, i, c), (1, j, r)):
			for s in (-1, 1):
				if 0 <= n + s <= hi:
					p = out_pts(g, w['P'][j, i] + s * T[a][j, i] / 3) * size(comp)
					out.append(((k, a, s), (float(p[0]), float(p[1]))))
	return out


def mode_of(comp):
	"""points / transform / warp / shape que de verdad se edita: en Input no hay Points ni Warp, y una mascara no tiene malla."""
	e = ed(comp)
	m = e['mode']
	if e['tab'] == 'in':
		return 'shape' if m == 'shape' else 'transform'
	return 'shape' if m == 'warp' and is_mask(comp, sel(comp)) else m


def warping(comp):
	return mode_of(comp) == 'warp'


def dotted(comp):
	"""Modos con puntos sueltos: arrastrar en vacio los elige."""
	return mode_of(comp) in ('warp', 'shape')


def rim_xy(comp, g, tab, mids=False):
	z = src_size(comp, g)
	P = contour(g, z, size(comp), tab, True) if mids else rim_pts(g, z, tab)
	return [tuple(p) for p in (P * space(comp, tab)).tolist()]


def dots(comp, g):
	"""Los puntos que se editan en el modo actual, en px del espacio."""
	m = mode_of(comp)
	if m == 'shape':
		return rim_xy(comp, g, ed(comp)['tab'])
	return nodes(comp, g) if m == 'warp' else (outline(comp, g, 'out') if m == 'points' else [])


# ---- raton en el lienzo
def mods(comp):
	p = comp.op('editor/canvas').panel
	return bool(p.shift.val), bool(p.ctrl.val), bool(p.alt.val)


def press(comp, btn, x, y):
	e = ed(comp)
	p = to_space(comp, x, y)
	if btn != 'l' or 'space' in e['held']:
		e['drag'] = {'kind': 'pan', 'x': x, 'y': y, 'v': list(view(comp))}
		return
	sh, ct, al = mods(comp)
	tab, k = e['tab'], sel(comp)
	g, z, lock = get_geo(comp, k), view(comp)[2], bool(comp.par.Lock.eval())
	d = {'kind': None, 'x': x, 'y': y, 'p': p, 'on': False, 'tab': tab, 'k': k}
	near = min(((math.hypot(q[0] - p[0], q[1] - p[1]) * z, c, v, q) for c, v, q in handles(comp, g, tab, mode_of(comp))), key=lambda h: h[0], default=(1e9,))
	if near[0] <= GRAB and near[1] == 'mid' and not lock:          # punto nuevo en mitad de un lado, y se arrastra
		n = add_rim(g, near[2], src_size(comp), size(comp))
		if n is not None:
			e['pts'], e['made'] = {near[2] + 1}, True
			e['dims'] = (k, len(rim(n)))
			d.update(kind='pt', val=near[2] + 1, at=near[3], was=g)
			set_geo(comp, k, n)
	elif near[0] <= GRAB and not lock:
		d.update(kind=near[1], val=near[2], at=near[3])
		if near[1] == 'pt':
			i = near[2]
			if sh:
				e['pts'] ^= {i}
			elif i not in e['pts']:
				e['pts'] = {i}
	elif dotted(comp):
		d.update(kind='rect', had=set(e['pts']) if sh else set())   # arrastrar elige puntos; un clic, el slice de debajo
	elif not (tab == 'in' and g.get('k')) and inside(p, edge(comp, g, tab)) and not sh:
		d['kind'] = 'body'                       # el elegido manda; sin arrastrar, al soltar se elige el de encima
		d['alt'] = al
	else:
		j = slice_at(comp, p)
		if j is None:
			e['pts'] = set()
			if not sh:
				e['picks'] = {k}
		else:
			pick(comp, j, sh)
			d.update(kind='body', k=sel(comp), fresh=True, alt=al, p=to_space(comp, x, y))   # en ALL puede ser de otra pantalla
	if lock and d['kind'] in ('body', 'rect'):
		d['kind'] = 'locked'
	e['drag'] = d if d['kind'] else None
	draw(comp)


def begin(comp, d):
	"""El raton ya se ha movido: guarda como estaba todo."""
	e = ed(comp)
	d['on'] = True
	if d['kind'] == 'body' and d.get('alt'):
		duplicate(comp, 0.0)
	d['k'] = sel(comp)
	d['ks'] = mates(comp) if d['kind'] == 'body' else [d['k']]
	d['geo'] = {k: get_geo(comp, k) for k in d['ks']}
	o = outline(comp, d['geo'][d['k']], d['tab'])
	d['o'] = o
	if d['kind'] == 'pt' and mode_of(comp) == 'shape':
		N = d['nodes'] = rim_xy(comp, d['geo'][d['k']], d['tab'])
		d['tg'] = targets(comp, set(d['ks']), [q for i, q in enumerate(N) if i not in e['pts']] + ([] if d['geo'][d['k']].get('k') else o))
		return
	if d['kind'] == 'pt' and warping(comp):
		N, c = nodes(comp, d['geo'][d['k']]), get_w(d['geo'][d['k']])['c'] + 1
		d['nodes'], k = N, d['val']
		d['tg'] = targets(comp, set(d['ks']))        # de los suyos, solo la columna y la fila del punto
		rest = [(i, q) for i, q in enumerate(N) if i not in e['pts']]
		d['tg'] = (d['tg'][0] + [q[0] for i, q in rest if i % c == k % c], d['tg'][1] + [q[1] for i, q in rest if i // c == k // c])
	else:
		d['tg'] = targets(comp, set(d['ks']), [q for i, q in enumerate(o) if i not in e['pts']] if d['kind'] == 'pt' else ())


def drag(comp, x, y):
	e = ed(comp)
	d = e['drag']
	if d is None or d['kind'] == 'locked':
		return
	if d['kind'] == 'pan':
		v = view(comp)
		v[0], v[1] = d['v'][0] - (x - d['x']) / d['v'][2], d['v'][1] - (y - d['y']) / d['v'][2]
		return draw(comp)
	if not d['on']:
		if math.hypot(x - d['x'], y - d['y']) < 3:
			return
		d.update(on=True) if d['kind'] == 'rect' else begin(comp, d)
	elif (x, y) == d.get('last') and mods(comp) == d.get('mods'):
		return
	d['last'], d['mods'] = (x, y), mods(comp)
	sh, ct, al = d['mods']
	if d['kind'] == 'rect':
		p = to_space(comp, x, y)
		(x0, x1), (y0, y1) = sorted((p[0], d['p'][0])), sorted((p[1], d['p'][1]))
		d['box'] = (x0, y0, x1, y1)
		e['pts'] = d['had'] | {i for i, q in enumerate(dots(comp, get_geo(comp, d['k']))) if x0 <= q[0] <= x1 and y0 <= q[1] <= y1}
		return draw(comp)
	k, tab, g = d['k'], d['tab'], d['geo'][d['k']]
	W, H = space(comp, tab)
	p = to_space(comp, x, y)
	dx, dy = p[0] - d['p'][0], p[1] - d['p'][1]
	snap = e['snap'] and not ct
	e['lines'] = [None, None]
	if d['kind'] in ('pt', 'body'):
		if sh:
			dx, dy = (dx, 0.0) if abs(dx) >= abs(dy) else (0.0, dy)
		base = [d['at']] if d['kind'] == 'pt' else d['o'] + [box(d['o'])[:2]]
		ax, ay = snap_to(comp, [(q[0] + dx, q[1] + dy) for q in base], d['tg'], snap)
		if sh and dx == 0.0:
			ax, e['lines'][0] = 0.0, None
		elif sh:
			ay, e['lines'][1] = 0.0, None
		dx, dy = dx + ax, dy + ay
		if d['kind'] == 'body':
			for j in d['ks']:
				set_geo(comp, j, shift(comp, d['geo'][j], tab, dx, dy))
			e['read'] = 'X %.1f   Y %.1f' % tuple(v + w for v, w in zip(box(d['o'])[:2], (dx, dy)))
		else:
			set_geo(comp, k, moved(comp, g, d.get('nodes'), dx, dy) or get_geo(comp, k))
			e['read'] = 'X %.1f   Y %.1f' % (d['at'][0] + dx, d['at'][1] + dy)
	elif d['kind'] == 'tg':
		i, a, s = d['val']
		n, w = parse(dump(g)), get_w(g)
		T, j = tangents(w), divmod(i, w['c'] + 1)
		X = unproject(g['q'], np.array([p[0] / W, p[1] / H]), w['P'][j] + s * T[a][j] / 3)
		if X is not None:
			t = np.stack([T[0][j], T[1][j]])
			t[a] = s * 3 * (X - w['P'][j])
			w['t'][i] = t
			set_geo(comp, k, set_w(n, w))
		e['read'] = 'Curve'
	elif d['kind'] == 'sc':
		c, a, hw, hh = frame(comp, g, tab)
		hx, hy = d['val']
		h = (d['at'][0] + dx, d['at'][1] + dy)
		if a == 0.0:
			ax, ay = snap_to(comp, [h], d['tg'], snap)
			h = (h[0] + (ax if hx else 0.0), h[1] + (ay if hy else 0.0))
			e['lines'] = [e['lines'][0] if hx else None, e['lines'][1] if hy else None]
		l = rot(-a, h[0] - c[0], h[1] - c[1])
		A, f, half = [0.0, 0.0], [1.0, 1.0], (max(hw, 1e-3), max(hh, 1e-3))
		for i, s in ((0, hx), (1, hy)):
			if s:
				A[i] = 0.0 if al else -s * half[i]
				f[i] = max((l[i] - A[i]) / (s * half[i] - A[i]), 1.0 / half[i])
		if sh:
			f = [max(f)] * 2 if hx and hy else [f[0 if hx else 1]] * 2
		n = parse(dump(g))
		if tab == 'in':
			ox, oy = rot(a, A[0] * (1 - f[0]), A[1] * (1 - f[1]))
			n['i'][0], n['i'][1] = (c[0] + ox) / W, (c[1] + oy) / H
			n['i'][2], n['i'][3] = g['i'][2] * f[0], g['i'][3] * f[1]
		else:
			n['q'] = [[(c[0] + A[0] + (q[0] - c[0] - A[0]) * f[0]) / W, (c[1] + A[1] + (q[1] - c[1] - A[1]) * f[1]) / H] for q in d['o']]
		set_geo(comp, k, n)
		e['read'] = 'W %.1f   H %.1f' % (2 * hw * f[0], 2 * hh * f[1])
	elif d['kind'] == 'ro':
		c, a, hw, hh = frame(comp, g, tab)
		t = math.degrees(math.atan2(p[1] - c[1], p[0] - c[0]) - math.atan2(d['p'][1] - c[1], d['p'][0] - c[0]))
		n = parse(dump(g))
		if tab == 'in':
			t = g['i'][4] + t
			t = round(t / 15) * 15.0 if sh else t
			t = n['i'][4] = (t + 180) % 360 - 180
		else:
			t = (t + 180) % 360 - 180
			t = round(t / 15) * 15.0 if sh else t
			n['q'] = []
			for q in d['o']:
				rx, ry = rot(math.radians(t), q[0] - c[0], q[1] - c[1])
				n['q'].append([(c[0] + rx) / W, (c[1] + ry) / H])
		set_geo(comp, k, n)
		e['read'] = 'Rotate %.1f' % t
	load_selected(comp)
	draw(comp)


def moved(comp, g, N, dx, dy):
	"""La forma con las esquinas o los puntos de malla elegidos movidos (px de la salida)."""
	e, (W, H) = ed(comp), size(comp)
	if mode_of(comp) == 'shape':
		(W, H), tab = space(comp, e['tab']), e['tab']
		N = N or rim_xy(comp, g, tab)
		return move_rim(g, {i: ((N[i][0] + dx) / W, (N[i][1] + dy) / H) for i in e['pts'] if i < len(N)}, src_size(comp), tab)
	if warping(comp):
		N = N or nodes(comp, g)
		return move_nodes(g, {i: ((N[i][0] + dx) / W, (N[i][1] + dy) / H) for i in e['pts'] if i < len(N)})
	n = parse(dump(g))
	for i in e['pts']:
		n['q'][i] = [g['q'][i][0] + dx / W, g['q'][i][1] + dy / H]
	return n


def release(comp):
	e = ed(comp)
	d, e['drag'] = e['drag'], None
	e['lines'], e['read'] = [None, None], ''
	if d is not None and d['kind'] != 'pan':
		if d['on'] or 'was' in d:
			load_selected(comp)
			commit(comp)
		elif d['kind'] in ('body', 'locked', 'rect') and not d.get('fresh'):
			j = slice_at(comp, d['p'])
			if j is not None:
				pick(comp, j, None)
			e['pts'] = set()
	draw(comp)


def wheel(comp, w):
	cw, ch = cv(comp)
	x, y = mouse(comp) or (cw / 2, ch / 2)
	if w and ed(comp)['drag'] is None:
		zoom_at(comp, x, y, 1.15 ** max(min(w, 4), -4))
		draw(comp)


# ---- teclado
def down(name):
	"""Sigue pulsada de verdad (si la ventana pierde el foco, no llega el aviso de soltar)."""
	try:
		import ctypes
		return bool(ctypes.windll.user32.GetAsyncKeyState(VKEYS[name]) & 0x8000)
	except Exception:
		return False


def nudge(comp, dx, dy):
	e = ed(comp)
	if comp.par.Lock.eval() or e['drag'] is not None:
		return
	tab = e['tab']
	if mode_of(comp) != 'transform' and e['pts']:
		k = sel(comp)
		set_geo(comp, k, moved(comp, get_geo(comp, k), None, dx, dy) or get_geo(comp, k))
	else:
		for k in mates(comp):
			set_geo(comp, k, shift(comp, get_geo(comp, k), tab, dx, dy))
	load_selected(comp)
	draw(comp)


def keep_time(comp):
	"""Las flechas y el espacio tambien son atajos de TouchDesigner (un frame adelante / atras, pausa) y paraban el timeline:
	se deja como estaba antes de pulsar, ahora y un frame despues (no se sabe quien recibe la tecla antes)."""
	if 'play' in ed(comp):
		restore_time(comp)
		run("args[0].valid and args[0].op('util').module.restore_time(args[0])", comp, delayRef=op.TDResources, delayFrames=1)


def restore_time(comp):
	e, t = ed(comp), comp.time
	if e['play']:
		if not t.play:
			t.play = True
	elif t.frame != e['frame']:
		t.frame = e['frame']


def key(comp, name, on, sh, ct, al=False):
	e = ed(comp)
	if name in ARROWS or name == 'space':
		if on:
			keep_time(comp)
		if not on:
			e['held'].pop(name, None)
			return
		e['held'][name] = [0, 10.0 if al else (0.1 if ct else 1.0)]
		if name in ARROWS:
			s = e['held'][name][1]
			nudge(comp, ARROWS[name][0] * s, ARROWS[name][1] * s)
		return
	if not on:
		return
	if name == 'esc':
		d = e['drag']
		if d is not None and d.get('on') and 'geo' in d:
			for k, g in d['geo'].items():
				set_geo(comp, k, d.get('was', g))
			e['drag'], e['lines'], e['read'] = None, [None, None], ''
			load_selected(comp)
		else:
			e['pts'], e['drag'] = set(), None
	elif ct and name == 'a':
		e['pts'] = set(range(len(dots(comp, get_geo(comp, sel(comp))))))
	elif ct and name in ('z', 'y'):
		return step(comp, 1 if name == 'y' or sh else -1)
	elif ct and name == 'd':
		return tool(comp, 'Duplicate')
	elif ct:
		return
	elif name in ('delete', 'backspace'):
		if mode_of(comp) == 'shape' and e['pts']:
			return cut_points(comp)
		return tool(comp, 'Delete')
	elif name in ('i', 'o', 'p', 't', 'w', 'h', 'c', 'm', 's', 'f', 'g', 'x'):
		return tool(comp, {'i': 'in', 'o': 'out', 'p': 'points', 't': 'transform', 'w': 'warp', 'h': 'shape', 'c': 'curve', 'm': 'Addmask', 's': 'snap', 'f': 'fit', 'g': 'Grid', 'x': 'Cursor'}[name])
	draw(comp)


def edit_rim(comp, f):
	"""Cambia la lista de puntos del contorno elegido: f(o) -> o nuevo o None."""
	if comp.par.Lock.eval() or ed(comp)['drag'] is not None:
		return
	k = sel(comp)
	g = get_geo(comp, k)
	o = f(rim(g))
	if o is not None:
		g = set_rim(g, o)
		set_geo(comp, k, (move_rim(g, {0: rim_pts(g, src_size(comp))[0]}, src_size(comp)) or g) if g.get('k') else g)
		load_selected(comp)
		commit(comp)
	draw(comp)


def cut_points(comp):
	e = ed(comp)

	def f(o):
		keep = [i for i in range(len(o)) if i not in e['pts']]
		if len(keep) < 3:
			return status(comp, 'A shape needs 3 points')
		e['pts'] = set()
		return o[keep]
	edit_rim(comp, f)


def curve_points(comp):
	"""Los puntos elegidos (o todos) pasan a curvos; si ya lo son, a esquinas."""
	def f(o):
		ks = [i for i in ed(comp)['pts'] if i < len(o)] or list(range(len(o)))
		o[ks, 2] = 0 if o[ks, 2].all() else 1
		return o
	edit_rim(comp, f)


# ---- lista con varios elegidos
def duplicate(comp, off=0.02):
	rs, ks, out, new = rows(comp), picks(comp), [], []
	first = sel(comp)
	if len(rs) + len(ks) > MAXS:
		return status(comp, 'No more than %d slices' % MAXS)
	at = 0
	for i, r in enumerate(rs):
		if i in ks:
			g, f = parse(r['geo']), 'i' if ed(comp)['tab'] == 'in' else 'q'
			if off and f == 'i':
				g['i'][0], g['i'][1] = g['i'][0] + off, g['i'][1] + off
			elif off:
				g['q'] = [[p[0] + off, p[1] + off] for p in g['q']]
			new.append(len(out))
			if i == first:
				at = len(out)
			out.append(dict(r, name=new_name(rs + out, 'Mask' if g.get('k') else 'Slice'), solo=False, geo=dump(g)))
		out.append(r)
	write_rows(comp, out, at)
	ed(comp)['picks'] = set(new)


def remove(comp):
	ks = picks(comp)
	rs = [r for i, r in enumerate(rows(comp)) if i not in ks] or [blank('Slice 1')]
	k = min(min(ks), len(rs) - 1)
	write_rows(comp, rs, k)
	ed(comp)['picks'] = {k}


_act_b1 = act


def act(comp, name):
	if name == 'Openeditor':
		return close_editor(comp) if comp.op('win').isOpen else open_editor(comp)
	if comp.par.Lock.eval():
		return
	e = ed(comp)
	many = e['open'] and len(picks(comp)) > 1
	if many and name in ('Duplicate', 'Delete'):
		edit_selected(comp, SEL)
		ui.undo.startBlock('mapOUT ' + name)
		try:
			duplicate(comp) if name == 'Duplicate' else remove(comp)
		finally:
			ui.undo.endBlock()
	else:
		_act_b1(comp, name)
		e['picks'] = {sel(comp)}
		if name == 'Addmask':
			e['tab'], e['mode'] = 'out', 'shape'
	e['pts'] = set()
	commit(comp)
	e['dirty'] = True


# ---- deshacer propio (formas, nombres y lista; On, Opacity y Solo son de directo y no cuentan)
def snapshot(comp):
	return rows(comp), sel(comp)


def same_map(a, b):
	return [(r['name'], r['geo']) for r in a[0]] == [(r['name'], r['geo']) for r in b[0]]


def commit(comp):
	s = state(comp)
	s['mark'] = None
	h, cur = s.setdefault('hist', []), snapshot(comp)
	if h and same_map(h[s['hi']], cur):
		return
	del h[s.get('hi', -1) + 1:]
	h.append(cur)
	del h[:-200]
	s['hi'] = len(h) - 1


def step(comp, d):
	"""-1 deshace, +1 rehace."""
	if comp.par.Lock.eval() or ed(comp)['drag'] is not None:
		return
	commit(comp)
	s = state(comp)
	i = s['hi'] + d
	if not 0 <= i < len(s['hist']):
		return
	s['hi'] = i
	rs, k = s['hist'][i]
	e, keep = ed(comp), [r['name'] for r in rs] == [r['name'] for r in rows(comp)]
	if keep:
		k = sel(comp)                                # la lista no cambia: sigue elegido el mismo
	live = {r['name']: r for r in rows(comp)}
	out = [dict(r, **{f: live[r['name']][f] for f in ('on', 'opacity', 'solo')}) if r['name'] in live else dict(r) for r in rs]
	write_rows(comp, out, k)
	if not keep:
		e['picks'], e['pts'] = {k}, set()
	s['mark'] = None
	draw(comp)


# ---- botones y lista del lado izquierdo
def tool(comp, a, arg=None):
	e = ed(comp)
	if a in ('in', 'out'):
		e['tab'], e['pts'], e['drag'] = a, set(), None
	elif a == 'curve':
		return curve_points(comp) if mode_of(comp) == 'shape' else None
	elif a == 'Cutinvert':
		edit_par(comp, a, not comp.par.Cutinvert.eval())
	elif a in ('points', 'transform', 'warp', 'shape'):
		e['mode'], e['pts'], e['drag'] = a, set(), None
		if a in ('points', 'warp'):
			e['tab'] = 'out'
	elif a in WMODES:
		edit_par(comp, 'Warpmode', a)
	elif a in ('Warpcols', 'Warprows'):
		edit_par(comp, a, min(max(int(getattr(comp.par, a).eval()) + arg, 1), MAXD))
	elif a == 'snap':
		e['snap'] = not e['snap']
	elif a == 'fit':
		e['view'].pop(vkey(comp), None)
	elif a in ('undo', 'redo'):
		return step(comp, -1 if a == 'undo' else 1)
	elif a == 'Source':
		edit_par(comp, a, arg)
	elif a == 'screen':
		e['all'] = False
		go_screen(comp, arg)
	elif a == 'all':
		if nscreens(comp) > 1:
			e['all'], e['tab'], e['pts'], e['drag'] = True, 'out', set(), None
	elif a == 'others':
		e['others'] = not e.get('others', True)
	elif a == 'addscreen':
		if not comp.par.Lock.eval() and nscreens(comp) < NSC:
			k = nscreens(comp)
			comp.seq.Screen.numBlocks = k + 1
			put(scp(comp, k, 'name'), 'Screen %d' % (k + 1))
			put(scp(comp, k, 'on'), True)
			put(scp(comp, k, 'data'), '')
			sync(comp)
			e['all'] = False
			go_screen(comp, k)
	elif a == 'Grid':
		m = comp.par.Grid.menuNames
		comp.par.Grid = m[(comp.par.Grid.menuIndex + 1) % len(m)]
	elif a == 'card':
		comp.par.Testcard = arg
	elif a in ('Guides', 'Identify', 'Lock', 'Cursor'):
		p = getattr(comp.par, a)
		p.val = not p.eval()
	elif a == 'pick':
		sh = comp.op('editor/side').panel
		pick(comp, arg, True if (sh.shift.val or sh.ctrl.val) else None)
	elif a in ('on', 'solo'):
		p = bp(comp, arg, a)
		p.val = not p.eval()
	else:
		act(comp, a)
	e['dirty'] = True
	draw(comp)


def go_screen(comp, k):
	"""Pantalla k en la ventana: elige su primer slice; si no tiene, le pone uno a pantalla completa (un paso de deshacer)."""
	e = ed(comp)
	e['tab'], e['pts'], e['drag'] = 'out', set(), None
	ks = [i for i in range(count(comp)) if sc_of(bp(comp, i, 'geo').eval()) == k]
	if ks:
		pick(comp, ks[0], None)
	elif not comp.par.Lock.eval():
		edit_selected(comp, SEL)
		rs = rows(comp)
		rs.insert(0, blank(new_name(rs), dump({'sc': k}) if k else ''))
		ui.undo.startBlock('mapOUT Add Slice')
		try:
			write_rows(comp, rs, 0)
		finally:
			ui.undo.endBlock()
		e['picks'] = {0}
		commit(comp)
	put(comp.par.Editscreen, str(k))
	load_screen(comp)


def edit_par(comp, name, v):
	if not comp.par.Lock.eval():
		edit_selected(comp, SEL)
		getattr(comp.par, name).val = v
		edit_selected(comp, [name])
		commit(comp)


def side_click(comp, u, v):
	st = comp.op('ed_state')
	x, y = u * SW, (1 - v) * st['ch'].eval()
	for x0, y0, x1, y1, a, arg in reversed(ed(comp)['hits']):
		if x0 <= x < x1 and y0 <= y < y1:
			tool(comp, a, arg)
			break
	comp.op('editor/canvas').setFocus()


def side_wheel(comp, w):
	e = ed(comp)
	e['scroll'] = max(e['scroll'] - (1 if w > 0 else -1), 0)
	draw(comp)


# ---- dibujo
def tw(comp, t):
	"""Ancho de un texto en px (en cache: medir es lento)."""
	c = state(comp).setdefault('tw', {})
	if t not in c:
		c[t] = comp.op('side_txt').evalTextSize(t)[0] if t else 0.0
	return c[t]


def cut(comp, t, w):
	if tw(comp, t) <= w:
		return t
	while t and tw(comp, t + '…') > w:
		t = t[:-1]
	return t + '…'


def table(dat, rs, k=1.0):
	"""Escribe el Spec DAT de una vez y solo si cambia."""
	if k < 1:
		rs = [(round(x * k), round(y * k), t) for x, y, t in rs]
	txt = chr(10).join(chr(9).join(str(c) for c in r) for r in [('x', 'y', 'text')] + (rs or [(0, -50, ' ')]))
	if dat.text.strip() != txt.strip():
		dat.text = txt


def side_draw(comp):
	"""Cajas (x0 y0 x1 y1, relleno, tinta), textos y zonas de clic de la lista."""
	e, boxes, txt, hits = ed(comp), [], [], []
	H = comp.op('ed_state')['ch'].eval()
	lock = bool(comp.par.Lock.eval())

	def rect(x, y, w, h, fill, ink=WHITE):
		boxes.append(((x, y, x + w, y + h), fill + (1.0,), ink + (1.0,)))

	def label(t, x, y, h, w=None):
		t = cut(comp, t, (w or 400) - 6)
		px = x if w is None else x + (w - tw(comp, t)) / 2
		txt.append((round(px), round(H - (y + h / 2) - 5), t))

	def button(t, x, y, w, h, a, arg=None, on=False, dim=False):
		line = FLU if on else (0.30, 0.30, 0.28)
		rect(x, y, w, h, line)
		rect(x + 1, y + 1, w - 2, h - 2, FLU if on else (0.04, 0.04, 0.04), (0.02, 0.02, 0.02) if on else (GREY if dim else WHITE))
		label(t, x, y, h, w)
		hits.append((x, y, x + w, y + h, a, arg))

	rect(0, 0, SW, H, (0.024, 0.024, 0.024))
	rect(SW - 1, 0, 1, H, (0.30, 0.30, 0.28))
	x0, w = 10, SW - 21
	h2 = (w - 6) / 2
	y = 10
	h3 = (w - 12) / 3 if 'chase_side' in globals() else h2       # con la pestaña CHASE (build5), tres
	button('INPUT', x0, y, h3, 32, 'in', on=e['tab'] == 'in' and not e.get('chase'))
	button('OUTPUT', x0 + h3 + 6, y, h3, 32, 'out', on=e['tab'] == 'out' and not e.get('chase'))
	if h3 != h2:
		button('CHASE', x0 + 2 * (h3 + 6), y, h3, 32, 'chase', on=bool(e.get('chase')))
	y += 38
	ns, sc0 = nscreens(comp), sel_screen(comp)
	ALL = all_view(comp)
	b4 = (w - (NSC + 1) * 4) / (NSC + 2)
	button('All', x0, y, b4, 24, 'all', on=ALL, dim=ns < 2)                       # todas a la vez
	for i in range(NSC):                             # pantallas: la del elegido encendida; + añade una
		xi = x0 + (i + 1) * (b4 + 4)
		if i < ns:
			button('S%d' % (i + 1), xi, y, b4, 24, 'screen', i, on=i == sc0 and not ALL, dim=not screen_on(comp, i))
		elif i == ns:
			button('+', xi, y, b4, 24, 'addscreen', dim=lock)
	y += 30
	if ns > 1:
		button('Other screens', x0, y, w, 24, 'others', on=e.get('others', True) and not ALL, dim=e['tab'] != 'out' or ALL)
		y += 30
	md, msk = mode_of(comp), is_mask(comp, sel(comp))
	for i, (t, a) in enumerate((('Points', 'points'), ('Transform', 'transform'), ('Warp', 'warp'), ('Shape', 'shape'))):
		button(t, x0 + (i % 2) * (h2 + 6), y + (i // 2) * 32, h2, 26, a, on=md == a, dim=(e['tab'] == 'in' and i in (0, 2)) or (msk and i == 2))
	y += 72
	if md == 'shape':
		o = rim(get_geo(comp, sel(comp)))
		m4 = (w - 12) / 4
		for i, (t, a) in enumerate((('Rect', 'Shapenone'), ('Tri', 'Shapetri'), ('Hex', 'Shapehex'), ('Oval', 'Shapecircle'))):
			button(t, x0 + i * (m4 + 4), y, m4, 26, a, dim=lock)
		y += 32
		ks = [i for i in e['pts'] if i < len(o)] or list(range(len(o)))
		button('Curved points', x0, y, h2 + 12, 26, 'curve', on=bool(o[ks, 2].all()), dim=lock)
		button('Invert', x0 + h2 + 18, y, h2 - 12, 26, 'Cutinvert', on=bool(comp.par.Cutinvert.eval()), dim=lock)
		y += 40
	if warping(comp):
		q = get_geo(comp, sel(comp)).get('w') or {'m': 0, 'c': 1, 'r': 1}
		for i, (t, a) in enumerate((('Linear', 'linear'), ('Bezier', 'bezier'))):
			button(t, x0 + i * (h2 + 6), y, h2, 26, a, on=q['m'] == i, dim=lock)
		y += 32
		for i, (t, n, a) in enumerate((('col', q['c'], 'Warpcols'), ('row', q['r'], 'Warprows'))):
			x = x0 + i * (h2 + 6)
			button('−', x, y, 26, 26, a, -1, dim=lock or n <= 1)
			label('%d %s%s' % (n, t, '' if n == 1 else 's'), x + 26, y, 26, h2 - 52)
			button('+', x + h2 - 26, y, 26, 26, a, 1, dim=lock or n >= MAXD)
		y += 32
		button('Flatten', x0, y, h2, 26, 'Flatwarp', dim=lock)
		button('Smooth', x0 + h2 + 6, y, h2, 26, 'Autocurve', dim=lock or not q['m'])
		y += 40
	if not msk:
		n0, c4 = get_geo(comp, sel(comp)).get('n', 0), (w - 62) / NIN
		label('Source', x0, y, 26)
		for i, c_ in enumerate(connected(comp)):
			button(str(i + 1), x0 + 50 + i * (c4 + 4), y, c4, 26, 'Source', 'in%d' % (i + 1), on=i == n0, dim=lock or not c_)
		y += 32
		button('Match input proportions', x0, y, w, 26, 'Matchin', dim=lock)
		y += 40
	button('+ Slice', x0, y, h2, 26, 'Add', dim=lock)
	button('+ Mask', x0 + h2 + 6, y, h2, 26, 'Addmask', dim=lock)
	y += 32
	b = (w - 12) / 4
	for i, (t, a) in enumerate((('Copy', 'Duplicate'), ('Delete', 'Delete'), ('▲', 'Up'), ('▼', 'Down'))):
		button(t, x0 + i * (b + 4), y, b, 26, a, dim=lock)
	y += 34
	foot = 6 * 32 + 12
	s_ = state(comp)
	n, fit = count(comp), max(int((H - foot - y) // 30), 1)
	e['scroll'] = min(e['scroll'], max(n - fit, 0))
	ps, k0 = picks(comp), sel(comp)
	for k in range(e['scroll'], min(n, e['scroll'] + fit)):
		on, solo, chosen = bool(bp(comp, k, 'on').eval()), bool(bp(comp, k, 'solo').eval()), k in ps
		rect(x0, y, w, 27, FLU if k == k0 else ((0.40, 0.46, 0.10) if chosen else (0.10, 0.10, 0.095)),
			 (0.02, 0.02, 0.02) if k == k0 else (WHITE if on else GREY))
		hits.append((x0, y, x0 + w, y + 27, 'pick', k))
		label(cut(comp, bp(comp, k, 'name').eval() or 'Slice', w - 78), x0 + 36, y, 27)
		rect(x0 + 5, y + 4, 24, 19, (0.04, 0.04, 0.04), FLU if on else GREY)
		label('On' if on else '—', x0 + 5, y + 4, 19, 24)
		hits.append((x0, y, x0 + 32, y + 27, 'on', k))
		gk = get_geo(comp, k)
		tag = 'S%d ' % (gk.get('sc', 0) + 1) if ns > 1 else ''
		if is_mask(comp, k):
			tag += 'mask'
			label(tag, x0 + w - 8 - tw(comp, tag), y, 27)
			y += 30
			continue
		if any(s_['used'][1:]):                          # con varias entradas, cual enseña cada uno
			tag += 'in %d' % (gk.get('n', 0) + 1)
		if tag:
			label(tag.strip(), x0 + w - 36 - tw(comp, tag.strip()), y, 27)
		rect(x0 + w - 29, y + 4, 24, 19, CYAN if solo else (0.04, 0.04, 0.04), (0.02, 0.02, 0.02) if solo else GREY)
		label('S', x0 + w - 29, y + 4, 19, 24)
		hits.append((x0 + w - 32, y, x0 + w, y + 27, 'solo', k))
		y += 30
	if n > fit:
		rect(x0 + w + 3, y - fit * 30 + fit * 30 * e['scroll'] / n, 4, fit * 30 * fit / n, GREY)
	y = H - foot
	c3 = (w - 8) / 3
	tc = comp.par.Testcard.eval()
	for i, (t, a) in enumerate((('No card', 'off'), ('Card in', 'input'), ('Card out', 'output'))):
		button(t, x0 + i * (c3 + 4), y, c3, 26, 'card', a, on=tc == a and a != 'off', dim=a == 'off' and tc == 'off')
	y += 32
	button('Guides', x0, y, h2, 26, 'Guides', on=bool(comp.par.Guides.eval()))
	button('Identify', x0 + h2 + 6, y, h2, 26, 'Identify', on=bool(comp.par.Identify.eval()))
	y += 32
	gm = comp.par.Grid.eval()
	button({'off': 'Grid', 'window': 'Grid: window', 'all': 'Grid: projection'}[gm], x0, y, h2 + 12, 26, 'Grid', on=gm != 'off')
	button('Mouse lines', x0 + h2 + 18, y, h2 - 12, 26, 'Cursor', on=bool(comp.par.Cursor.eval()))
	y += 32
	button('Snap', x0, y, h2, 26, 'snap', on=e['snap'])
	button('Fit view', x0 + h2 + 6, y, h2, 26, 'fit')
	y += 32
	s = state(comp)
	hi, hn = s.get('hi', 0), len(s.get('hist', ()))
	button('Undo', x0, y, h2, 26, 'undo', dim=hi <= 0 and s.get('mark') is None)
	button('Redo', x0 + h2 + 6, y, h2, 26, 'redo', dim=hi >= hn - 1)
	y += 32
	button('SHAPES LOCKED' if lock else 'Lock shapes', x0, y, w, 26, 'Lock', on=lock)
	e['hits'] = hits
	table(comp.op('side_spec'), txt)
	return np.array([[b[i] for b in boxes] for i in range(3)], dtype=np.float32)


def canvas_draw(comp):
	"""Lineas y tiradores (px de la vista) y nombres. Filas: a b, color, (tipo, grosor, relleno, -). Tipo 0 linea, 1 cuadro, 2 circulo, 3 fondo."""
	e, items, txt = ed(comp), [], []
	tab, (W, H), (w, h) = e['tab'], space(comp, e['tab']), cv(comp)
	vx, vy, z = view(comp)
	ALL, (ox, oy) = all_view(comp), off(comp)

	def V(p, o=None):
		o = o or (ox, oy)
		return (p[0] + o[0] - vx) * z + w / 2, (p[1] + o[1] - vy) * z + h / 2

	def line(a, b, col, al=1.0, t=1.0):
		items.append((a + b, col + (al,), (0.0, t, 0.0, 0.0)))

	def text(t, x, y, col=(0.02, 0.02, 0.02), al=0.75):
		m = tw(comp, t)
		items.append(((x - 5, y - 10, x + m + 5, y + 10), col + (al,), (3.0, 0.0, 0.0, 0.0)))
		txt.append((round(x), round(h - y - 5), t))

	frames = [(j, (x_, 0), z_) for j, (x_, z_) in enumerate(zip(*layout(comp)[:2]))] if ALL else [(None, (ox, oy), (W, H))]
	for j, o, (W_, H_) in frames:                    # el marco de cada pantalla (en ALL, con su nombre)
		a, b, c, d = V((0, 0), o), V((W_, 0), o), V((W_, H_), o), V((0, H_), o)
		for p, q in ((a, b), (b, c), (c, d), (d, a)):
			line(p, q, FLU if j == sel_screen(comp) else GREY, 0.9 if j == sel_screen(comp) else 0.7)
	k0, ps = sel(comp), picks(comp)
	g0 = get_geo(comp, k0)
	w0 = get_w(g0)
	md = mode_of(comp)
	dims = (k0, w0['c'], w0['r']) if md == 'warp' else ((k0, len(rim(g0))) if md == 'shape' else None)
	if e.get('dims') != dims:                        # otra malla: los puntos elegidos ya no son esos
		e['dims'], e['pts'] = dims, set()
	order = [k for k in range(count(comp) - 1, -1, -1) if k != k0] + [k0]
	sc0, ns = sel_screen(comp), nscreens(comp)
	if tab == 'out':                                 # los de otras pantallas, debajo
		order.sort(key=lambda k: get_geo(comp, k).get('sc', 0) == sc0)
	names = []
	for k in order:
		g = get_geo(comp, k)
		other = False
		if hidden(comp, g, tab):
			if not (tab == 'out' and (ALL or e.get('others', True)) and g.get('sc', 0) < ns):
				continue
			other = True                             # de otra pantalla: solo su borde, en magenta (no se coge)
		if other and ALL:                            # en su pantalla, en su sitio
			j = g.get('sc', 0)
			_SC.append(j)
			try:
				o = [V(p, off(comp, j)) for p in edge(comp, g, tab)]
			finally:
				_SC.pop()
		else:
			o = [V(p) for p in edge(comp, g, tab)]
		on = bool(bp(comp, k, 'on').eval())
		col, al, t = (FLU, 1.0, 2.0) if k == k0 else ((FLU, 0.7, 1.0) if k in ps else ((CYAN if g.get('k') else WHITE) if on else GREY, 0.8 if on else 0.5, 1.0))
		if other:
			col, al, t = MAG, 0.75 if on else 0.35, 1.0
		if g.get('o') and not g.get('k') and not other:                    # el slice entero, flojo, detras de su recorte
			b_ = [V(p) for p in border(comp, g, tab)]
			for i in range(len(b_)):
				line(b_[i], b_[(i + 1) % len(b_)], FLU if k == k0 else WHITE, 0.4 if k == k0 else 0.2)
		if k == k0 and md == 'warp' and w0['c'] * w0['r'] > 1:       # lineas de la malla
			a_ = max(48 // max(w0['c'], w0['r']), 2) if w0['m'] else 1
			u_, v_ = np.arange(w0['c'] * a_ + 1) / (w0['c'] * a_), np.arange(w0['r'] * a_ + 1) / (w0['r'] * a_)
			for L in list(surface(w0, u_, np.arange(1, w0['r']) / w0['r'])) + list(surface(w0, np.arange(1, w0['c']) / w0['c'], v_).transpose(1, 0, 2)):
				q_ = [V(p) for p in (out_pts(g, L) * (W, H)).tolist()]
				for i in range(len(q_) - 1):
					line(q_[i], q_[i + 1], FLU, 0.6)
		for i in range(len(o)):
			line(o[i], o[(i + 1) % len(o)], col, al, t)
		x, y, bw, bh = box(o)
		nm = ('S%d · ' % (g.get('sc', 0) + 1) if other and not ALL else '') + (bp(comp, k, 'name').eval() or 'Slice')
		if not (k == k0 and dims) and bw > tw(comp, nm) + 20 and bh > 40 and -50 < x < w + 50 and -50 < y < h + 50:
			names.append((nm, x - tw(comp, nm) / 2, y))
	for j, b in enumerate(blends(g0, src_size(comp)) if g0.get('e') and not g0.get('k') else ()):      # donde acaba la fusion
		if b > 0:
			m, f = np.linspace(0, 1, 49 if g0.get('w') else 2), np.array([b if j % 2 == 0 else 1 - b])
			if tab == 'in':
				L = np.stack(input_uv(g0, *((f + 0 * m, m) if j < 2 else (m, f + 0 * m)), W, H), -1)
			else:
				L = out_pts(g0, surface(w0, *((f, m) if j < 2 else (m, f))).reshape(-1, 2))
			q_ = [V(p) for p in (L * (W, H)).tolist()]
			for i in range(len(q_) - 1):
				line(q_[i], q_[i + 1], CYAN, 0.8)
	for j, (p, q) in enumerate((((e['lines'][0], 0), (e['lines'][0], H)), ((0, e['lines'][1]), (W, e['lines'][1])))):
		if e['lines'][j] is not None:
			p, q = V(p), V(q)
			line((p[0], -5.0) if j == 0 else (-5.0, p[1]), (q[0], h + 5.0) if j == 0 else (w + 5.0, q[1]), CYAN, 0.9)
	for n in names:
		text(*n)
	if not comp.par.Lock.eval():
		g = g0
		hs = handles(comp, g, tab, md)
		if dims:
			N = [p for c_, v, p in hs if c_ == 'pt']
			for c_, v, p in hs:
				if c_ == 'tg':
					line(V(N[v[0]]), V(p), CYAN, 0.9)
		big = 8.0 if len(hs) < 60 else 6.0
		if hs and hs[-1][0] == 'ro':
			if tab == 'out':                         # el marco de escalar, si la forma no es un rectangulo
				for i in range(0, 8, 2):
					line(V(hs[i][2]), V(hs[(i + 2) % 8][2]), FLU, 0.45)
			line(V(hs[1][2]), V(hs[-1][2]), FLU, 0.8)
		for c_, v, p in hs:
			x, y = V(p)
			if c_ == 'pt':
				items.append(((x, y, x, y), FLU + (1.0,), (2.0, big, 1.0 if v in e['pts'] else 0.0, 0.0)))
			elif c_ == 'mid':
				items.append(((x, y, x, y), FLU + (0.8,), (2.0, 3.5, 1.0, 0.0)))
			elif c_ == 'tg':
				items.append(((x, y, x, y), CYAN + (1.0,), (1.0, 4.5, 0.0, 0.0)))
			else:
				items.append(((x, y, x, y), FLU + (1.0,), (2.0 if c_ == 'ro' else 1.0, 5.0, 0.0, 0.0)))
	r_ = (e['drag'] or {}).get('box')
	if r_:
		a, b, c, d = V((r_[0], r_[1])), V((r_[2], r_[1])), V((r_[2], r_[3])), V((r_[0], r_[3]))
		for p, q in ((a, b), (b, c), (c, d), (d, a)):
			line(p, q, CYAN, 0.9)
	lock = bool(comp.par.Lock.eval())
	if e['read']:
		hint = e['read']
	elif lock:
		hint = 'Shapes locked'
	elif tab == 'in' and g0.get('k'):
		hint = 'Masks are edited in OUTPUT'
	elif md == 'shape':
		hint = 'Drag a point · Small dots: drag to add one · Delete: remove · C: curved or corner · Drag an empty area: select'
	elif dims:
		hint = 'Drag a point · Drag an empty area: select points · Ctrl+A: all · Arrows: move them (Alt x10, Ctrl x0.1)' + (' · Blue handles: bend the curve' if w0['m'] else '')
	elif tab == 'out' and e['mode'] == 'points':
		n = len(e['pts'])
		hint = 'Drag a corner or the slice · Shift-click: more corners · Arrows: %s (Alt x10, Ctrl x0.1)' % ('move the corner%s' % ('' if n == 1 else 's') if n else 'move the slice')
	else:
		hint = 'Drag, resize or rotate · Shift: straight / keep ratio · Alt: from the center, or copy · Ctrl: no snap'
	where = 'INPUT %d' % (g0.get('n', 0) + 1) if tab == 'in' else 'OUTPUT · ' + ('ALL SCREENS · ' if ALL else '') + screen_name(comp, sel_screen(comp)).upper()
	text('%s   %d x %d   %d%%' % (where, W, H, round(view(comp)[2] * 100)), 14, 20)
	if ALL:                                          # nombre de cada pantalla encima de su marco
		for j, o, (W_, H_) in frames:
			x_, y_ = V((0, 0), o)
			nm = 'S%d · %s' % (j + 1, screen_name(comp, j))
			if y_ > 40:
				text(nm, x_, y_ - 16)
	text(hint, 14, h - 18)
	table(comp.op('canvas_spec'), txt, comp.op('ed_state')['k'].eval())
	s = state(comp)
	s['nitems'] = len(items)
	a = np.zeros((3, -(-len(items) // 1024) * 1024, 4), dtype=np.float32)   # filas de 1024: la licencia no pasa de 1280
	a[:, :len(items)] = np.array([[i[j] for i in items] for j in range(3)])
	return a.reshape(3, -1, 1024, 4).transpose(1, 0, 2, 3).reshape(-1, 1024, 4)


def draw(comp):
	"""Recalcula lo que se ve en la ventana. Solo con la ventana abierta."""
	e = ed(comp)
	if not e['open']:
		return
	e['dirty'] = False
	st, v, (W, H) = comp.op('ed_state'), view(comp), vspace(comp)
	ALL = all_view(comp)
	if ALL:                                          # la imagen de ALL: cada pantalla en su rect (uv, y hacia arriba), max. 1280 px
		xs, zs, _ = layout(comp)
		r = comp.op('ed_allr').par
		for j in range(NSC):
			x0, x1, y0 = (xs[j] / W, (xs[j] + zs[j][0]) / W, 1 - zs[j][1] / H) if j < len(xs) else (0.0, 0.0, 1.0)
			for i, x in enumerate((x0, y0, x1, 1.0)):
				put(getattr(r, 'const%dvalue' % (j * 4 + i)), x)
		k_ = min(1280 / W, 1280 / H, 1.0)
		setc(st, 'aw', max(int(W * k_), 1))
		setc(st, 'ah', max(int(H * k_), 1))
	setc(st, 'all', 1 if ALL else 0)
	s = state(comp)
	s['items'], s['boxes'] = canvas_draw(comp), side_draw(comp)
	for n, x in (('cx', v[0]), ('cy', v[1]), ('z', v[2]), ('w', W), ('h', H), ('out', 1 if e['tab'] == 'out' else 0),
				 ('items', s['nitems']), ('boxes', s['boxes'].shape[1]), ('tick', (st['tick'].eval() + 1) % 1000000), ('src', get_geo(comp, sel(comp)).get('n', 0)), ('scr', sel_screen(comp)),
				 ('grid', 0 if ALL else comp.par.Griddiv.eval() if comp.par.Grid.eval() == 'window' or (comp.par.Grid.eval() == 'all' and e['tab'] == 'in') else 0)):
		setc(st, n, x)


def setc(st, name, x):
	for i in range(st.seq.const.numBlocks):
		if getattr(st.par, 'const%dname' % i).eval() == name:
			return put(getattr(st.par, 'const%dvalue' % i), x)


# ---- ventana
def open_editor(comp):
	e, w = ed(comp), comp.op('win')
	w.par.title = 'mapOUT · ' + comp.name
	w.par.winop = 'editor'
	e.update(open=True, age=0, drag=None, held={}, view={}, dirty=True)
	commit(comp)
	run("args[0].valid and args[0].par.winopen.pulse()", w, delayRef=op.TDResources, delayFrames=2)
	e['loop'] = e.get('loop', 0) + 1
	loop(comp, e['loop'])


def loop(comp, token):
	"""Reloj de la ventana: con el timeline en pausa no hay onFrameStart (ni whileOn de los paneles) y se quedaba trabada."""
	if not comp.valid or not is_open(comp) or ed(comp).get('loop') != token:
		return
	s = state(comp)
	if s.get('beat') == s.get('beat_seen'):
		tick(comp)
	s['beat_seen'] = s.get('beat')
	run("args[0].valid and args[0].op('util').module.loop(args[0], args[1])", comp, token, delayRef=op.TDResources, delayFrames=1)


def mouse(comp):
	"""El raton de verdad, en px de la vista: con el timeline en pausa los paneles no actualizan su posicion (los clics si)."""
	uv = comp.op('editor/canvas').locateMouseUV()
	w, h = cv(comp)
	return uv and (uv[0] * w, (1 - uv[1]) * h)


def follow(comp):
	"""Arrastre con el timeline en pausa."""
	if ed(comp)['drag'] is None or comp.time.play:
		return
	p = comp.op('editor/canvas').panel
	if not (p.lselect.val or p.mselect.val or p.rselect.val):
		return release(comp)
	q = mouse(comp)
	if q and q != ed(comp).get('was'):               # quieto no hay nada que recalcular
		ed(comp)['was'] = q
		drag(comp, *q)


def point(comp):
	"""La cruz del raton en la salida: donde esta el raton en el lienzo, en OUTPUT."""
	e, st, on = ed(comp), comp.op('cursor').par, 0
	if comp.par.Cursor.eval() and e['tab'] == 'out' and (comp.op('editor/canvas').panel.inside.val or e['drag'] or not comp.time.play):
		q, (w, h), (W, H) = mouse(comp), cv(comp), size(comp)
		if q and 0 <= q[0] <= w and 0 <= q[1] <= h:
			x, y = to_space(comp, *q)
			if 0 <= x <= W and 0 <= y <= H:
				on = 1
				put(st.const0value, x / W)
				put(st.const1value, y / H)
				put(st.const3value, sel_screen(comp))
	put(st.const2value, on)


def close_editor(comp):
	e, w = ed(comp), comp.op('win')
	if w.isOpen:
		w.par.winclose.pulse()
	e.update(open=False, drag=None, held={})
	put(comp.op('cursor').par.const2value, 0)
	run("args[0].valid and setattr(args[0].par, 'winop', '')", w, delayRef=op.TDResources, delayFrames=2)


def fit_panels(comp):
	"""Lista, lienzo y parametros al tamaño de la ventana."""
	q, st = comp.op('editor'), comp.op('ed_state')
	W, H = max(int(q.width), SW + PW + 200), max(int(q.height), 420)
	cw = W - SW - PW
	c = q.op('canvas').par
	if (st['cw'].eval(), st['ch'].eval()) == (cw, H) == (c.w.eval(), c.h.eval()) and (q.op('params').par.w.eval(), q.op('params').par.h.eval()) == (PW, H - TH):
		return False
	for n, x, y, w, h in (('side', 0, 0, SW, H), ('canvas', SW, 0, cw, H), ('params', SW + cw, 0, PW, H - TH), ('tabs', SW + cw, H - TH, PW, TH)):
		c = q.op(n)
		for p, v in (('x', x), ('y', y), ('w', w), ('h', h)):
			put(getattr(c.par, p), v)
	setc(st, 'cw', cw)
	setc(st, 'ch', H)
	t = comp.op('canvas_glsl')                       # con la licencia no comercial ningun TOP pasa de 1280 px: los textos, a escala
	setc(st, 'k', 1)
	t.cook(force=True)
	setc(st, 'k', min(t.width / cw, 1.0))
	ed(comp)['view'] = {}
	return True


def ed_tick(comp):
	e = ed(comp)
	e['age'] += 1
	if e['age'] > 30 and not comp.op('win').isOpen:
		return close_editor(comp)                    # cerrada con la X
	if e['age'] == 10:
		comp.op('editor/canvas').setFocus()
	follow(comp)
	point(comp)
	for n in ('canvas', 'side'):                     # cada diente de la rueda, un cambio: si se queda puesto, el siguiente igual no avisa
		w = comp.op('editor/' + n).panel.wheel
		if w.val:
			w.val = 0
	if fit_panels(comp):
		e['dirty'] = True
	if not e['held']:                                # como estaba el timeline antes de pulsar una flecha o el espacio
		e['play'], e['frame'] = comp.time.play, comp.time.frame
	for n in list(e['held']):
		if not down(n):
			e['held'].pop(n)
			continue
		t = e['held'][n]
		t[0] += 1
		if n in ARROWS and t[0] > 20 and t[0] % 2 == 0:
			nudge(comp, ARROWS[n][0] * t[1], ARROWS[n][1] * t[1])
	if e['held'] and 'play' in e:                    # la repeticion de la tecla vuelve a llegar a TD
		restore_time(comp)
	if e['dirty']:
		draw(comp)


# ---- enganches con la fase 1
_tick_b1, _on_changed_b1, _sync_b1, _values_b1, _same_b1, _edit_b1 = tick, on_changed, sync, values, same, edit_selected


def same(a, b):
	return a == b if isinstance(a, str) else _same_b1(a, b)


def values(comp, g):
	k = sel(comp)
	return dict(_values_b1(comp, g), Selname=bp(comp, k, 'name').eval(), Selopacity=float(bp(comp, k, 'opacity').eval()))


def edit_selected(comp, names):
	k = sel(comp)
	if state(comp).get('shown') == (k, bp(comp, k, 'geo').eval()):
		for n, f in (('Selname', 'name'), ('Selopacity', 'opacity')):
			if n in names:
				put(bp(comp, k, f), getattr(comp.par, n).eval())
	_edit_b1(comp, [n for n in names if n not in ('Selname', 'Selopacity')])


def on_changed(comp, names):
	_on_changed_b1(comp, names)
	k = sel(comp)
	if 'Slice%dname' % k in names or 'Slice%dopacity' % k in names:
		load_selected(comp)
	if any(n.startswith('Slice') and n[-3:] in ('geo', 'ame') for n in names):
		state(comp)['mark'] = 0
	ed(comp)['dirty'] = True


def sync(comp):
	_sync_b1(comp)
	state(comp)['mark'] = 0
	e = ed(comp)
	if state(comp).get('spaces') != (state(comp)['in'], sizes(comp)):
		state(comp)['spaces'] = (state(comp)['in'], sizes(comp))
		e['view'] = {}
	e['dirty'] = True


def tick(comp):
	_tick_b1(comp)
	s = state(comp)
	s['beat'] = s.get('beat', 0) + 1
	if s.get('mark') is not None:
		s['mark'] += 1
		if s['mark'] > 15 and ed(comp)['drag'] is None:
			commit(comp)
			ed(comp)['dirty'] = True
	if ed(comp)['open']:
		ed_tick(comp)


def on_start(comp):
	w = comp.op('win')
	if w.isOpen:
		w.par.winclose.pulse()                       # TD reabre al cargar las ventanas que se guardaron abiertas
	w.par.winop = ''
	put(comp.op('cursor').par.const2value, 0)
	sync(comp)
'''
u = comp.op('util')
t = u.text
i = t.find(MARK)
j = t.find('# ---- build', i + 10) if i >= 0 else -1
if comp.op('win') is not None and comp.op('win').isOpen:
	comp.op('win').par.winclose.pulse()
u.text = (t[:i] if i >= 0 else t).rstrip() + chr(10) * 3 + UTIL2.rstrip() + chr(10) + (chr(10) * 2 + t[j:] if j >= 0 else '')

# arranque: con la ventana cerrada
ex = comp.op('exec')
ex.text = ex.text.replace("module.sync(me.parent())", "module.on_start(me.parent())")

# ---------------------------------------------------------------------------
# 3. Estado y datos
# ---------------------------------------------------------------------------
X, Y = -400, -700
CH = (('tick', 0), ('cw', 868), ('ch', 820), ('cx', 640), ('cy', 360), ('z', 0.6), ('w', 1280), ('h', 720), ('out', 1), ('items', 1), ('boxes', 1), ('k', 1), ('src', 0), ('grid', 0), ('scr', 0), ('all', 0), ('aw', 1280), ('ah', 720))
st = make(constantCHOP, 'ed_state', X, Y)
have = [getattr(st.par, 'const%dname' % k).eval() for k in range(st.seq.const.numBlocks)]
if have != [c[0] for c in CH]:
	st.seq.const.numBlocks = len(CH)
	for k, (n, v) in enumerate(CH):
		setpar(st, 'const%dname' % k, n)
		setpar(st, 'const%dvalue' % k, v)

for name, what, x in (('items_data', 'items', X + 175), ('side_data', 'boxes', X + 175)):
	y = Y if name == 'items_data' else Y - 400
	cb = text_dat(name + '_callbacks', x, y + 120, '''# NAME (Script TOP): lo que calculó util.draw; cocina con cada redibujado (tick).
import numpy as np

def onSetupParameters(scriptOp):
	return

def onPulse(par):
	return

def onCook(scriptOp):
	comp = scriptOp.parent()
	comp.op('ed_state')['tick'].eval()
	a = comp.op('util').module.state(comp).get('WHAT')
	scriptOp.copyNumpyArray(np.zeros((3, 1, 4), dtype=np.float32) if a is None else a)
	return
'''.replace('NAME', name).replace('WHAT', what))
	d = make(scriptTOP, name, x, y)
	setpar(d, 'callbacks', cb.name)
	undock(d, (cb.name,))
	setpar(d, 'format', 'rgba32float')

# ---------------------------------------------------------------------------
# 4. Lienzo: imagen + líneas y tiradores + nombres
# ---------------------------------------------------------------------------
VERT = '''// items_mat (vertex): un quad por elemento, en px de la vista (y hacia abajo). Linea: a lo largo de a-b; cuadro y circulo:
// alrededor de a; fondo: la caja a-b.
uniform sampler2D sItems;
uniform vec4 uView;        // ancho y alto de la vista
out vec2 vP;               // px desde el centro, en los ejes del elemento
flat out vec2 vH;          // medio tamaño
flat out vec4 vC;
flat out vec4 vT;
void main() {
	int i = TDInstanceID();
	vec4 ab = texelFetch(sItems, ivec2(i % 1024, 3 * (i / 1024) + 0), 0);
	vC = texelFetch(sItems, ivec2(i % 1024, 3 * (i / 1024) + 1), 0);
	vT = texelFetch(sItems, ivec2(i % 1024, 3 * (i / 1024) + 2), 0);
	vec2 c = 0.5 * (ab.xy + ab.zw), ax = vec2(1.0, 0.0);
	if (vT.x < 0.5) {
		vec2 d = ab.zw - ab.xy;
		float l = length(d);
		if (l > 1e-4) ax = d / l;
		vH = vec2(0.5 * l + 0.5 * vT.y, 0.5 * vT.y);
	} else if (vT.x < 2.5) vH = vec2(vT.y);
	else vH = 0.5 * abs(ab.zw - ab.xy);
	vP = TDPos().xy * 2.0 * (vH + 1.5);
	vec2 p = c + ax * vP.x + vec2(-ax.y, ax.x) * vP.y;
	gl_Position = vec4(2.0 * p.x / uView.x - 1.0, 1.0 - 2.0 * p.y / uView.y, 0.5, 1.0);
}
'''
PIX = '''// items_mat (pixel): premultiplicado, borde de 1 px. Cuadro y circulo: fondo negro y trazo de 2 px (o llenos).
in vec2 vP;
flat in vec2 vH;
flat in vec4 vC;
flat in vec4 vT;
out vec4 oFragColor;
void main() {
	vec2 q = abs(vP) - vH;
	float d = vT.x > 1.5 && vT.x < 2.5 ? length(vP) - vH.x : max(q.x, q.y);
	float a = clamp(0.5 - d, 0.0, 1.0) * vC.a;
	vec3 c = vC.rgb;
	if (vT.x > 0.5 && vT.x < 2.5 && vT.z < 0.5) c = mix(vec3(0.02), c, clamp(d + 2.5, 0.0, 1.0));
	oFragColor = TDOutputSwizzle(vec4(c * a, a));
}
'''
text_dat('items_vertex', X + 350, Y + 270, VERT, 'glsl')
text_dat('items_pixel', X + 525, Y + 270, PIX, 'glsl')
m = make(glslMAT, 'items_mat', X + 350, Y + 120)
for n, v in (('vdat', 'items_vertex'), ('pdat', 'items_pixel'), ('blending', True), ('srcblend', 'one'), ('destblend', 'omsa'),
			 ('depthtest', False), ('depthwriting', False), ('cullface', 'neither')):
	setpar(m, n, v)
undock(m, ('items_vertex', 'items_pixel'))
m.seq.sampler.numBlocks = 1
for k, v in (('name', 'sItems'), ('top', 'items_data'), ('filter', 'nearest')):
	setpar(m, 'sampler0' + k, v)
m.seq.vec.numBlocks = 1
setpar(m, 'vec0name', 'uView')
setexpr(m, 'vec0valuex', "op('ed_state')['cw']")
setexpr(m, 'vec0valuey', "op('ed_state')['ch']")
geo = make(geometryCOMP, 'items_geo', X + 525, Y + 120)
for o in list(geo.children):
	if o.name != 'quad':
		o.destroy()
q = geo.op('quad') or geo.create(rectangleSOP, 'quad')
q.render = q.display = True
setpar(geo, 'material', 'items_mat')
setpar(geo, 'instancing', True)
setpar(geo, 'instancecountmode', 'manual')
setexpr(geo, 'numinstances', "op('ed_state')['items']")
r = make(renderTOP, 'items_render', X + 350, Y)
for n, v in (('camera', 'map_cam'), ('geometry', 'items_geo'), ('lights', ''), ('antialias', 'aa1'), ('outputresolution', 'custom'),
			 ('bgcolorr', 0), ('bgcolorg', 0), ('bgcolorb', 0), ('bgcolora', 0)):
	setpar(r, n, v)

src = make(switchTOP, 'ed_src', X + 350, Y - 120)
connect(src, 0, comp.op('src_sw'))
connect(src, 1, comp.op('null_out'))
for k in (2, 3, 4):
	connect(src, k, comp.op('src_sw%d' % k))
for k in (2, 3, 4):                                  # 5 … 7: la salida de las pantallas 2 … 4
	connect(src, k + 3, comp.op('null_out%d' % k))
NSC = 4
ar = make(constantCHOP, 'ed_allr', X + 175, Y - 750)            # ALL: rect de cada pantalla en la imagen (x0 y0 x1 y1, uv)
if ar.seq.const.numBlocks != 4 * NSC:
	ar.seq.const.numBlocks = 4 * NSC
	for j in range(NSC):
		for i, a in enumerate('abcd'):
			setpar(ar, 'const%dname' % (j * 4 + i), '%s%d' % (a, j))
			setpar(ar, 'const%dvalue' % (j * 4 + i), 0)
ALLPIX = '''// ALL: las pantallas una al lado de otra, cada una en su rect (uv); fuera, el gris del lienzo.
uniform vec4 uR0;
uniform vec4 uR1;
uniform vec4 uR2;
uniform vec4 uR3;
out vec4 fragColor;
vec4 at(int i, vec4 r, vec2 uv) {
	vec2 q = (uv - r.xy) / max(r.zw - r.xy, vec2(1e-6));
	if (i == 0) return texture(sTD2DInputs[0], q);
	if (i == 1) return texture(sTD2DInputs[1], q);
	if (i == 2) return texture(sTD2DInputs[2], q);
	return texture(sTD2DInputs[3], q);
}
void main() {
	vec2 uv = vUV.st;
	vec4 c = vec4(0.075, 0.075, 0.07, 1.0);
	vec4 R[4] = vec4[4](uR0, uR1, uR2, uR3);
	for (int i = 0; i < 4; i++) {
		vec4 r = R[i];
		if (r.z > r.x && uv.x >= r.x && uv.x < r.z && uv.y >= r.y && uv.y <= r.w)
			c = vec4(at(i, r, uv).rgb, 1.0);
	}
	fragColor = TDOutputSwizzle(c);
}
'''
text_dat('ed_all_pixel', X + 350, Y - 870, ALLPIX, 'glsl')
ga = make(glslmultiTOP, 'ed_all', X + 350, Y - 750)
for k in range(NSC):
	connect(ga, k, comp.op('null_out' + ('' if k == 0 else str(k + 1))))
setpar(ga, 'pixeldat', 'ed_all_pixel')
setpar(ga, 'outputresolution', 'custom')
setexpr(ga, 'resolutionw', "int(op('ed_state')['aw'])")
setexpr(ga, 'resolutionh', "int(op('ed_state')['ah'])")
setpar(ga, 'format', 'rgba8fixed')
setpar(ga, 'inputfiltertype', 'mipmap')
undock(ga, ('ed_all_pixel',))
ga.seq.vec.numBlocks = NSC
for j in range(NSC):
	setpar(ga, 'vec%dname' % j, 'uR%d' % j)
	for i, a in enumerate('xyzw'):
		setexpr(ga, 'vec%dvalue%s' % (j, a), "op('ed_allr')['%s%d']" % ('abcd'[i], j))
connect(src, 8, ga)
setexpr(src, 'index', "8 if op('ed_state')['out'] and op('ed_state')['all'] else (1, 5, 6, 7)[int(op('ed_state')['scr'])] if op('ed_state')['out'] else (0, 2, 3, 4)[int(op('ed_state')['src'])]")


def text_top(name, spec, x, y):
	sp = make(tableDAT, spec, x, y + 120)
	if sp.numRows == 0 or sp[0, 0].val != 'x':
		sp.clear()
		sp.appendRow(['x', 'y', 'text'])
	tt = make(textTOP, name, x, y)
	for n, v in (('specdat', spec), ('text', ''), ('outputresolution', 'custom'), ('format', 'rgba8fixed'), ('font', 'Arial'),
				 ('bold', True), ('fontsizexunit', 'pixels'), ('fontsizex', 13), ('keepfontratio', True), ('alignx', 'left'),
				 ('aligny', 'bottom'), ('fontcolorr', 1), ('fontcolorg', 1), ('fontcolorb', 1), ('fontalpha', 1), ('bgcolorr', 0),
				 ('bgcolorg', 0), ('bgcolorb', 0), ('bgalpha', 0)):
		setpar(tt, n, v)
	return tt


ct = text_top('canvas_txt', 'canvas_spec', X + 525, Y - 260)
setexpr(ct, 'fontsizex', "13 * op('ed_state')['k']")
CANVAS = '''// Lienzo de la ventana: la imagen colocada con zoom y desplazamiento, lo de fuera en gris, y encima lineas, tiradores y textos.
uniform vec4 uC;           // centro de la vista (px de la imagen) y zoom
uniform vec4 uS;           // tamaño de la imagen y de la vista
uniform vec4 uGcol;        // color de la rejilla
uniform vec4 uGw;          // x = grosor en px de la imagen
out vec4 fragColor;
void main() {
	vec2 p = vec2(vUV.s, 1.0 - vUV.t) * uS.zw;
	vec2 uv = ((p - 0.5 * uS.zw) / uC.z + uC.xy) / uS.xy;
	vec4 i = texture(sTD2DInputs[0], vec2(uv.x, 1.0 - uv.y));
	bool in_ = uv.x >= 0.0 && uv.y >= 0.0 && uv.x <= 1.0 && uv.y <= 1.0;
	vec3 c = in_ ? i.rgb : vec3(0.075, 0.075, 0.07);
	if (uC.w > 0.5 && in_) {                                                   // rejilla de la ventana: como en la proyeccion, pero nunca menos de 1 px
		float cell = min(uS.x, uS.y) / uC.w;
		vec2 q = (uv - 0.5) * uS.xy, g = abs(fract(q / cell + 0.5) - 0.5) * cell * uC.z;
		q = abs(q) * uC.z;
		float w = max(uGw.x * uC.z, 1.0);
		c = mix(c, uGcol.rgb, uGcol.a * max(clamp(w * 0.5 + 0.5 - min(g.x, g.y), 0.0, 1.0), clamp(w + 0.5 - min(q.x, q.y), 0.0, 1.0)));
	}
	vec4 o = texture(sTD2DInputs[1], vUV.st);
	c = o.rgb + c * (1.0 - o.a);
	vec4 t = texture(sTD2DInputs[2], vUV.st);
	c = mix(c, vec3(0.96, 0.96, 0.94), t.a);
	fragColor = TDOutputSwizzle(vec4(c, 1.0));
}
'''
SIDE = '''// Lado izquierdo de la ventana. Entrada 0 = cajas (N x 3: caja x0 y0 x1 y1 con y hacia abajo, relleno, tinta del texto), entrada 1 =
// textos en blanco. La ultima caja manda.
uniform vec4 uC;           // x = nº de cajas
out vec4 fragColor;
void main() {
	vec2 R = uTDOutputInfo.res.zw;
	vec2 p = vec2(vUV.s, 1.0 - vUV.t) * R;
	vec3 c = vec3(0.024), ink = vec3(0.95);
	int n = int(uC.x + 0.5);
	for (int i = 0; i < n; i++) {
		vec4 r = texelFetch(sTD2DInputs[0], ivec2(i, 0), 0);
		if (p.x >= r.x && p.x < r.z && p.y >= r.y && p.y < r.w) {
			c = texelFetch(sTD2DInputs[0], ivec2(i, 1), 0).rgb;
			ink = texelFetch(sTD2DInputs[0], ivec2(i, 2), 0).rgb;
		}
	}
	fragColor = TDOutputSwizzle(vec4(mix(c, ink, texture(sTD2DInputs[1], vUV.st).a), 1.0));
}
'''
stx = text_top('side_txt', 'side_spec', X + 350, Y - 400)
for name, code, ins, x, y, vecs in (
		('canvas_glsl', CANVAS, (src, r, ct), X + 700, Y, (('uC', ('cx', 'cy', 'z', 'grid')), ('uS', ('w', 'h', 'cw', 'ch')),
																				  ('uGcol', ['parent().par.Gridcolor' + a for a in 'rgba']), ('uGw', ('parent().par.Gridwidth', None, None, None)))),
		('side_glsl', SIDE, (comp.op('side_data'), stx), X + 525, Y - 520, (('uC', ('boxes', None, None, None)),))):
	text_dat(name + '_pixel', x, y + 120, code, 'glsl')
	g = make(glslTOP, name, x, y)
	for k, o in enumerate(ins):
		connect(g, k, o)
	setpar(g, 'pixeldat', name + '_pixel')
	setpar(g, 'computedat', '')
	undock(g, (name + '_pixel',))
	setpar(g, 'outputresolution', 'custom')
	setpar(g, 'format', 'rgba8fixed')
	setpar(g, 'inputfiltertype', 'mipmap' if name == 'canvas_glsl' else 'nearest')
	g.seq.vec.numBlocks = len(vecs)
	for k, (un, chs) in enumerate(vecs):
		setpar(g, 'vec%dname' % k, un)
		for a, c_ in zip('xyzw', chs):
			if c_ is None:
				setpar(g, 'vec%dvalue%s' % (k, a), 0)
			else:
				setexpr(g, 'vec%dvalue%s' % (k, a), c_ if c_.startswith('parent') else "op('ed_state')['%s']" % c_)
for n in ('items_render', 'canvas_txt', 'canvas_glsl'):
	setexpr(comp.op(n), 'resolutionw', "int(op('ed_state')['cw'] * op('ed_state')['k'])")
	setexpr(comp.op(n), 'resolutionh', "int(op('ed_state')['ch'] * op('ed_state')['k'])")
for n in ('side_txt', 'side_glsl'):
	setpar(comp.op(n), 'resolutionw', 232)
	setexpr(comp.op(n), 'resolutionh', "op('ed_state')['ch']")
nc = make(nullTOP, 'null_canvas', X + 875, Y)
connect(nc, 0, comp.op('canvas_glsl'))
ns = make(nullTOP, 'null_side', X + 700, Y - 520)
connect(ns, 0, comp.op('side_glsl'))

# ---------------------------------------------------------------------------
# 5. Paneles, ventana y entradas
# ---------------------------------------------------------------------------
e = make(containerCOMP, 'editor', X + 1050, Y)
e.viewer = False
for n, v in (('w', 1520), ('h', 820), ('sizefromwindow', True), ('align', 'none'), ('bgcolorr', 0.024), ('bgcolorg', 0.024),
			 ('bgcolorb', 0.024), ('bgalpha', 1)):
	setpar(e, n, v)
for k, (n, kind) in enumerate((('side', containerCOMP), ('canvas', containerCOMP), ('params', parameterCOMP))):
	c = make(kind, n, k * 200, 0, e)
	if kind is containerCOMP:
		for a, v in (('topfill', 'best'), ('bgalpha', 1), ('mousewheel', True)):
			setpar(c, a, v)
		setexpr(c, 'top', "me.parent(2).op('null_%s')" % n)
	else:
		for a, v in (('header', False), ('pagenames', False), ('builtin', False), ('custom', True), ('pagescope', 'Selected'),
					 ('combinescopes', 'all'), ('labels', True)):
			setpar(c, a, v)
		setexpr(c, 'op', 'me.parent(2)')

tb = make(containerCOMP, 'tabs', 600, 0, e)
for n, v in (('align', 'none'), ('bgcolorr', 0.024), ('bgcolorg', 0.024), ('bgcolorb', 0.024), ('bgalpha', 1)):
	setpar(tb, n, v)
for k, n in enumerate(('Selected', 'Color', 'Output', 'View', 'Setup')):
	b = make(textCOMP, 'tab_' + n, k * 200, 0, tb)
	undock(b)
	on = "(me.parent(2).op('params').par.pagescope.eval() == '%s')" % n
	for a, v in (('callbacks', ''), ('text', n), ('x', 4 + k * 83), ('y', 4), ('w', 79), ('h', 26), ('font', 'Arial'), ('fontsize', 10), ('alignx', 'center'),
				 ('aligny', 'center'), ('bgalpha', 1), ('editmode', 'locked')):
		setpar(b, a, v)
	for a, hi, lo in zip('rgb', (0.863, 1.0, 0.18), (0.1, 0.1, 0.095)):
		setexpr(b, 'bgcolor' + a, '%s if %s else %s' % (hi, on, lo))
		setexpr(b, 'fontcolor' + a, '0.02 if %s else 0.95' % on)

PANEL = '''# PANEL (Panel Execute): raton en editor/PANEL
def xy(panelValue):
	p, c = panelValue.owner.panel, me.parent().op('ed_state')
	return float(p.trueu.val) * c['cw'].eval(), (1 - float(p.truev.val)) * c['ch'].eval()

def onOffToOn(panelValue):
	if panelValue.name != 'wheel':                   # la rueda hacia delante tambien pasa de 0 a 1
		op('util').module.press(me.parent(), panelValue.name[0], *xy(panelValue))
	return

def whileOn(panelValue):
	if panelValue.name != 'wheel' and me.time.play:
		op('util').module.drag(me.parent(), *xy(panelValue))
	return

def onOnToOff(panelValue):
	if panelValue.name != 'wheel':
		op('util').module.release(me.parent())
	return

def whileOff(panelValue):
	return

def onValueChange(panelValue, prev):
	if panelValue.name == 'wheel' and panelValue.val:
		op('util').module.wheel(me.parent(), float(panelValue.val))
	return
'''
SIDEX = '''# side_exec (Panel Execute): clic y rueda en la lista
def onOffToOn(panelValue):
	p = panelValue.owner.panel
	if panelValue.name == 'lselect':
		op('util').module.side_click(me.parent(), float(p.u.val), float(p.v.val))
	return

def whileOn(panelValue):
	return

def onOnToOff(panelValue):
	return

def whileOff(panelValue):
	return

def onValueChange(panelValue, prev):
	if panelValue.name == 'wheel' and panelValue.val:
		op('util').module.side_wheel(me.parent(), float(panelValue.val))
	return
'''
TABX = '''# tabs_exec (Panel Execute): pestañas de los parametros
def onOffToOn(panelValue):
	me.parent().op('editor/params').par.pagescope = panelValue.owner.name[4:]
	return

def whileOn(panelValue):
	return

def onOnToOff(panelValue):
	return

def whileOff(panelValue):
	return

def onValueChange(panelValue, prev):
	return
'''
for name, target, code, vals, hold, x in (('tabs_exec', 'editor/tabs/tab_*', TABX, 'lselect', False, X + 875),
										  ('canvas_exec', 'editor/canvas', PANEL.replace('PANEL', 'canvas'), 'lselect mselect rselect wheel', True, X + 1050),
										  ('side_exec', 'editor/side', SIDEX, 'lselect wheel', False, X + 1225)):
	d = make(panelexecuteDAT, name, x, Y - 150)
	d.text = code
	for n, v in (('panels', target), ('panelvalue', vals), ('offtoon', True), ('whileon', hold), ('ontooff', hold), ('whileoff', False),
				 ('valuechange', True), ('active', True)):
		setpar(d, n, v)

cb = text_dat('keys_callbacks', X + 1400, Y - 30, '''# keys (Keyboard In): solo con el lienzo de la ventana activo
def onKey(dat, key, character, alt, lAlt, rAlt, ctrl, lCtrl, rCtrl, shift, lShift, rShift, state, *rest):
	op('util').module.key(me.parent(), key, bool(state), bool(shift), bool(ctrl), bool(alt))
	return

def onShortcut(dat, shortcutName, *rest):
	return
''')
kb = make(keyboardinDAT, 'keys', X + 1400, Y - 150)
for n, v in (('callbacks', 'keys_callbacks'), ('keys', 'left right up down space esc delete backspace a z y d i o p t w h c m s f g x k n'), ('shortcuts', ''),
			 ('panels', 'editor/canvas'), ('perform', False), ('maxlines', 2), ('clamp', True), ('active', True)):
	setpar(kb, n, v)
undock(kb, ('keys_callbacks',))

w = make(windowCOMP, 'win', X + 1225, Y)
for n, v in (('winop', ''), ('title', 'mapOUT'), ('size', 'custom'), ('winw', 1520), ('winh', 820), ('dpiscaling', 'native'),
			 ('justifyoffsetto', 'primarydisplay'), ('justifyh', 'center'), ('justifyv', 'center'), ('winoffsetx', 0), ('winoffsety', 0),
			 ('borders', True), ('bordersinsize', False), ('alwaysontop', True), ('closeescape', False), ('cursorvisible', 'alwaysvisible')):
	setpar(w, n, v)

comp.clearScriptErrors(recurse=True)
M = u.module
M.on_start(comp)
M.fit_panels(comp)
comp.op('parexec').cook(force=True)
print('build2: OK (v%s)' % VERSION)
