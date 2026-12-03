# city3D — build5: Drift, calles, mapa y sombras (fase 5). Ejecutar DENTRO del COMP DESPUÉS de build1 → build4
# (re-ejecutar uno obliga a re-ejecutar los siguientes: build5 sustituye el VolBox de build4 y parchea el relleno).
# Idempotente; conserva el panel.
#
#   Drift: la ciudad avanza sin fin. El plano es de manzanas virtuales (build1: el contenido de cada una depende solo
#   de su índice) y Python solo lo rehace en cada paso entero (drift_i); la fracción mueve los volúmenes en el vertex.
#   Por el eje que avanza hay una fila de más: la que entra crece y la que sale se hunde (Edge Fade).
#   Streets: Lines (eje discontinuo y pasos de cebra en el suelo, en un shader) y Full (+ árboles: billboards con su
#   contorno). Ground Fill rellena las calles.
#   Map (in1): la luminancia de la imagen en el centro de cada edificio escala su altura (Height) o decide si está
#   (Presence: umbral), en el vertex y en vivo (vídeo).
#   Shadows: mapa de sombras desde la luz (Light Azimuth / Elevation): un Render TOP de profundidad (1024², 32f) con
#   el material de sombra sobre la misma geometría (overridemat); el relleno y el suelo lo comparan (4 muestras).
#   Tone (oscurece hacia Shadow Color) o Hatch (rayado en px de pantalla, como un dibujo a línea).

import math

comp = me.parent()

def setpar(o, name, val):
	p = getattr(o.par, name, None)
	if p is None:
		print('build5: AVISO, {} no tiene par {}'.format(o.path, name))
		return None
	try:
		p.val = val
	except Exception as e:
		print('build5: AVISO, {}.{} = {!r}: {}'.format(o.path, name, val, e))
	return p

def setexpr(o, name, expr):
	p = getattr(o.par, name, None)
	if p is None:
		print('build5: AVISO, {} no tiene par {}'.format(o.path, name))
		return
	p.expr = expr
	p.mode = ParMode.EXPRESSION

def make(optype, name, x, y, parent=None):
	host = parent or comp
	o = host.op(name)
	if o is not None and o.OPType != optype.__name__:
		o.destroy()
		o = None
	if o is None:
		o = host.create(optype, name)
	o.nodeX, o.nodeY = x, y
	return o

def connect(dst, idx, src):
	ic = dst.inputConnectors[idx]
	cur = ic.connections[0].owner if ic.connections else None
	if cur is None or cur.path != src.path:
		ic.disconnect()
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
			elif p.style == 'Menu' and str(val) not in p.menuNames:
				print('restore: %s=%r ya no es válido, queda %r' % (name, val, p.val))
			elif p.isMenu:
				p.val = str(val)
			else:
				p.val = val
		except Exception as e:
			print('restore: AVISO', name, e)

for need in ('util', 'audiomod', 'fill_mat_vertex', 'edges_mat_vertex', 'fill_mat_pixel', 'bld_tex', 'cdata'):
	assert comp.op(need) is not None, 'build5: falta %s (ejecutar antes build1 → build4)' % need
assert 'fin VolBox (fase 4)' in comp.op('fill_mat_vertex').text or 'fin VolBox (fase 5)' in comp.op('fill_mat_vertex').text, \
	'build5: ejecutar antes build4'

# ---------------------------------------------------------------------------
# 1. Parámetros
# ---------------------------------------------------------------------------
PAGES = ('Drift', 'Streets', 'Map', 'Shadows')
saved = snapshot(PAGES)
for pg in list(comp.customPages):
	if pg.name in PAGES:
		pg.destroy()

def num(page, name, label, default, lo, hi, clamp=(True, False)):
	p = page.appendFloat(name, label=label)[0]
	p.default = p.val = default
	p.normMin, p.normMax = lo, hi
	p.clampMin, p.clampMax = clamp
	if clamp[0]:
		p.min = lo
	if clamp[1]:
		p.max = hi
	return p

def pmenu(page, name, label, names, labels, default):
	p = page.appendMenu(name, label=label)[0]
	p.menuNames, p.menuLabels = names, labels
	p.default = p.val = default
	return p

def toggle(page, name, label, default):
	p = page.appendToggle(name, label=label)[0]
	p.default = p.val = default
	return p

def rgba(page, name, label, vals):
	for sub, v in zip(page.appendRGBA(name, label=label), vals):
		sub.default = sub.val = v

def rgb(page, name, label, vals):
	for sub, v in zip(page.appendRGB(name, label=label), vals):
		sub.default = sub.val = v

pg = comp.appendCustomPage('Drift')
num(pg, 'Driftspeed', 'Drift Speed (0 = still)', 0.0, 0.0, 1.0)
pmenu(pg, 'Driftunit', 'Speed Unit', ['beat', 'second'], ['Blocks per Beat', 'Blocks per Second'], 'beat')
num(pg, 'Driftangle', 'Drift Direction (°)', 0.0, -180.0, 180.0, (False, False))
toggle(pg, 'Driftfade', 'Edge Fade (rise / sink)', True)
pg.appendPulse('Driftreset', label='Reset Drift')

DETAILS = ['plain', 'lines', 'full']
pg = comp.appendCustomPage('Streets')
pmenu(pg, 'Streetdetail', 'Street Detail', DETAILS, ['Plain', 'Lines (lanes, crossings)', 'Full (+ trees)'], 'plain')
toggle(pg, 'Groundfill', 'Ground Fill (streets)', False)
rgba(pg, 'Groundcolor', 'Ground Color', (0.93, 0.93, 0.91, 1.0))
rgba(pg, 'Markcolor', 'Marking Color', (0.0, 0.0, 0.0, 0.7))
toggle(pg, 'Median', 'Avenue Median (trees)', True)
num(pg, 'Treespacing', 'Tree Spacing (m)', 9.0, 3.0, 30.0)
num(pg, 'Treesize', 'Tree Size', 1.0, 0.3, 3.0)
rgb(pg, 'Treecolor', 'Tree Color (Palette)', (0.5, 0.74, 0.42))
rgb(pg, 'Treecolor2', 'Tree Color 2', (0.3, 0.56, 0.36))
num(pg, 'Treevariety', 'Tree Variety (shapes, sizes)', 0.7, 0.0, 1.0, (True, True))
num(pg, 'Treecolorvar', 'Tree Color Variation', 0.5, 0.0, 1.0, (True, True))
comp.par.Groundcolorr.enableExpr = 'me.par.Groundfill'
comp.par.Markcolorr.enableExpr = "me.par.Streetdetail != 'plain'"
for n in ('Treespacing', 'Treesize', 'Treecolorr', 'Treecolor2r', 'Treevariety', 'Treecolorvar'):
	comp.par[n].enableExpr = "me.par.Streetdetail == 'full'"
comp.par.Median.enableExpr = "me.par.Streetdetail != 'plain' and me.par.Streetlayout == 'sectors'"
p = pg.appendStr('Streetinfo', label='Streets Info')[0]
p.readOnly = True

MAPS = ['off', 'height', 'presence', 'both']
pg = comp.appendCustomPage('Map')
pmenu(pg, 'Mapmode', 'Map (in1)', MAPS, ['Off', 'Height', 'Presence', 'Height + Presence'], 'off')
num(pg, 'Mapamount', 'Height Amount', 1.0, 0.0, 1.0, (True, True))
num(pg, 'Mapthreshold', 'Presence Threshold', 0.3, 0.0, 1.0, (True, True))
toggle(pg, 'Mapinvert', 'Invert', False)
comp.par.Mapamount.enableExpr = "me.par.Mapmode in ('height', 'both')"
comp.par.Mapthreshold.enableExpr = "me.par.Mapmode in ('presence', 'both')"

pg = comp.appendCustomPage('Shadows')
toggle(pg, 'Shadows', 'Cast Shadows', False)
pmenu(pg, 'Shadowstyle', 'Shadow Style', ['tone', 'hatch'], ['Tone', 'Hatch (line drawing)'], 'tone')
num(pg, 'Shadowopacity', 'Shadow Opacity', 0.55, 0.0, 1.0, (True, True))
rgb(pg, 'Shadowcolor', 'Shadow Color (Tone)', (0.35, 0.38, 0.52))
num(pg, 'Hatchsize', 'Hatch Spacing (px)', 4.0, 2.0, 12.0)
num(pg, 'Shadowsoft', 'Softness (texels)', 1.0, 0.0, 4.0)
for n in ('Shadowstyle', 'Shadowopacity', 'Shadowcolorr', 'Hatchsize', 'Shadowsoft'):
	comp.par[n].enableExpr = 'me.par.Shadows'
restore(saved)
for n in ('Lightazimuth', 'Lightelevation'):
	comp.par[n].enableExpr = "me.par.Style != 'line' or me.par.Shadows"

# ---------------------------------------------------------------------------
# 2. util (corta su sección y la vuelve a añadir)
# ---------------------------------------------------------------------------
MARK = '# ---- fase 5: drift, calles, mapa, sombras ----'
UTIL5 = MARK + '''
def drift_rate(comp, i):
	"""Manzanas por segundo en X (i = 0) o Z (i = 1)."""
	if am().modded(comp, 'Driftspeed') or am().modded(comp, 'Driftangle'):
		absTime.frame                                      # modulado: depende del tiempo (val guarda en caché por frame, #487)
	v = float(val(comp, 'Driftspeed'))
	if v == 0.0:
		return 0.0
	a = math.radians(float(val(comp, 'Driftangle')))
	r = v * (rate(comp) if comp.par.Driftunit.eval() == 'beat' else 1.0)
	return r * (math.cos(a) if i == 0 else math.sin(a))


def drift_pos(comp):
	n = comp.op('null_drift')
	if n is None or n.numChans < 2:
		return 0.0, 0.0
	return float(n['x'].eval()), float(n['z'].eval())


def drift_tick(comp):
	"""Paso entero de Drift: reescribe drift_i (el plano se rehace solo entonces)."""
	x, z = drift_pos(comp)
	ix, iz = math.floor(x), math.floor(z)
	ax = 1 if (drift_rate(comp, 0) != 0.0 or x != ix) else 0
	az = 1 if (drift_rate(comp, 1) != 0.0 or z != iz) else 0
	d = comp.op('drift_i')
	cur = (int(d['x'].eval()), int(d['z'].eval()), int(d['ax'].eval()), int(d['az'].eval()))
	if cur != (ix, iz, ax, az):
		d.par.const0value, d.par.const1value, d.par.const2value, d.par.const3value = ix, iz, ax, az
	elif ax or az:                                             # a mitad de camino: el plano del paso siguiente
		rx_, rz_ = drift_rate(comp, 0), drift_rate(comp, 1)
		fx_, fz_ = x - ix, z - iz
		nx_ = ix + (1 if rx_ > 0 and fx_ > 0.4 else -1 if rx_ < 0 and fx_ < 0.6 else 0)
		nz_ = iz + (1 if rz_ > 0 and fz_ > 0.4 else -1 if rz_ < 0 and fz_ < 0.6 else 0)
		if (nx_, nz_) != (ix, iz):
			st_ = _cache.setdefault(comp.path + '#pre', {})
			if st_.get('t') != (nx_, nz_, ax, az):
				st_['t'] = (nx_, nz_, ax, az)
				vol_extra(roof_of(comp, layout_at(comp, nx_, nz_, ax, az)))


def drift_f(comp, i):
	"""Fracción de manzana ya avanzada (lee null_drift: solo cambia mientras avanza)."""
	x, z = drift_pos(comp)
	v = x if i == 0 else z
	return v - math.floor(v)


_tick_b4 = tick


def tick(comp):
	_tick_b4(comp)
	drift_tick(comp)


TREE_MIN = 5.0         # m: en calles más estrechas no caben árboles (sí el eje y los pasos de cebra desde 3 m)


def ground_on(comp):
	p = comp.par
	return bool(p.Groundfill.eval()) or bool(p.Shadows.eval())


def streets_on(comp):
	return comp.par.Streetdetail.eval() != 'plain' and len(layout(comp)['segs']) > 0


def trees_on(comp):
	return comp.par.Streetdetail.eval() == 'full'


def geos(comp):
	g = 'fill_geo edges_geo'
	if ground_on(comp):
		g += ' ground_geo'
	if streets_on(comp):
		g += ' street_geo'
	if trees_on(comp) and len(trees(comp)):
		g += ' tree_geo'
	return g


def street_count(comp):
	return len(layout(comp)['segs']) if streets_on(comp) else 0


def cook_streets(scriptOp):
	"""street_tex: 2 filas por cada TEXW tramos: (x, z, ancho, fondo) y (tipo, eje, 0, 0)."""
	comp = scriptOp.parent()
	g = layout(comp)['segs']
	n = max(1, len(g))
	rows = -(-n // TEXW)
	a = np.zeros((rows * 2, TEXW, 4), dtype=np.float32)
	for k in range(rows):
		blk = g[k * TEXW:(k + 1) * TEXW]
		a[k * 2, :len(blk)] = blk[:, 0:4]
		a[k * 2 + 1, :len(blk), 0:2] = blk[:, 4:6]
	scriptOp.copyNumpyArray(a)


def trees(comp):
	"""Árboles a lo largo de los tramos de calle (x, z, 0, 0): aceras de las calles anchas y avenidas, y la mediana de
	las avenidas; cacheados por tramo virtual (con Drift solo se plantan los nuevos)."""
	L = layout(comp)
	pp = comp.par
	med = bool(pp.Median.eval()) and pp.Streetlayout.eval() == 'sectors'
	sp = max(float(pp.Treespacing.eval()), 2.0)
	key = (L['key'], pp.Streetdetail.eval(), sp, med)
	c = _cache.get(comp.path + '#trees')
	if c is not None and c['key'] == key:
		return c['t']
	t = []
	if trees_on(comp):
		B, S, x0, z0, X, Z = L['geo']
		ox, oz, ax, az = drift_int(comp)
		step = B + S
		tc = _cache.get(comp.path + '#treeb')
		if tc is None or tc['key'] != (sp, med):
			tc = {'key': (sp, med), 'b': {}}
			_cache[comp.path + '#treeb'] = tc
		for (x, z, w, d, ty, axs) in L['segs']:
			if ty > 1.5:
				continue
			Lg, W = (w, d) if axs < 0.5 else (d, w)
			if W < TREE_MIN or Lg < 8.0:
				continue
			vk = (round((x + ox * step) * 10.0), round((z + oz * step) * 10.0), round(Lg * 10.0), round(W * 10.0), int(axs))
			rel = tc['b'].get(vk)
			if rel is None:
				rng = random.Random(hash(vk) & 0x7FFFFFFF)
				rel = []
				off = min(1.8, W * 0.16)
				vs = [off, W - off]
				if med and ty > 0.5 and W >= 14.0:
					vs.append(W * 0.5)
				n = max(1, int((Lg - 6.0) / sp) + 1)
				for v in vs:
					for k in range(n):
						if rng.random() < 0.12:
							continue
						rel.append((3.0 + (Lg - 6.0) * (k + 0.5) / n, v))
				tc['b'][vk] = rel
			vx0, vz0 = ox * step, oz * step                      # posición virtual: el azar de cada árbol no cambia con Drift
			for (u, v) in rel:
				px_, pz_ = (x + u, z + v) if axs < 0.5 else (x + v, z + u)
				t.append((px_, pz_, px_ + vx0, pz_ + vz0))
		if len(tc['b']) > 4000:
			tc['b'] = {}
		t = t[:8192]
	arr = np.array(t, dtype=np.float32).reshape(-1, 4)
	_cache[comp.path + '#trees'] = {'key': key, 't': arr}
	return arr


def street_info(comp):
	"""Texto para Streets Info (y aviso si las calles son demasiado estrechas para los árboles)."""
	L = layout(comp)
	g = L['segs']
	n = int((g[:, 4] < 1.5).sum()) if len(g) else 0
	msg = '%d blocks · %d street segments' % (len(L.get('blocks', [])), n)
	if trees_on(comp):
		msg += ' · %d trees' % len(trees(comp))
		if n and not len(trees(comp)):
			msg += ' · streets under %g m: no trees' % TREE_MIN
	return msg


def tree_count(comp):
	return len(trees(comp)) if trees_on(comp) else 0


def cook_trees(scriptOp):
	comp = scriptOp.parent()
	t = trees(comp)
	n = max(1, len(t))
	rows = -(-n // TEXW)
	a = np.zeros((rows * TEXW, 4), dtype=np.float32)
	a[:len(t)] = t
	scriptOp.copyNumpyArray(a.reshape(rows, TEXW, 4))


def light_vp(comp):
	"""Matriz (filas) de la cámara ortográfica de la luz que cubre la ciudad entera (con su altura máxima)."""
	L = layout(comp)
	p = comp.par
	az_, el_ = float(val(comp, 'Lightazimuth')), float(p.Lightelevation.eval())
	base = p.Curb.eval() if p.Streets.eval() else 0.0
	top = base + float(L.get('maxf0', L['maxf'])) * p.Floorheight.eval() * max(float(val(comp, 'Height')), 1.0) * 1.6 + 15.0
	key = (L.get('pkey', L['key']), az_, el_, top)
	c = _cache.get(comp.path + '#lvp')
	if c is not None and c['key'] == key:
		return c['m']
	a, e = math.radians(az_), math.radians(max(el_, 5.0))
	Ld = np.array([math.sin(a) * math.cos(e), math.sin(e), math.cos(a) * math.cos(e)])
	x0, x1, z0, z1 = L['bbox']
	B, S = L['geo'][0], L['geo'][1]
	x1 += B + S
	z1 += B + S                                                 # la fila de más de Drift
	pts = np.array([[x, y, z] for x in (x0, x1) for y in (0.0, top) for z in (z0, z1)])
	ctr = pts.mean(axis=0)
	f = -Ld
	up0 = np.array([0.0, 1.0, 0.0]) if abs(Ld[1]) < 0.99 else np.array([0.0, 0.0, 1.0])
	r = np.cross(f, up0)
	r /= np.linalg.norm(r)
	u = np.cross(r, f)
	R = float(np.linalg.norm(pts - ctr, axis=1).max()) + 5.0
	eye = ctr + Ld * (R * 2.0)
	V = np.eye(4)
	V[0, :3], V[1, :3], V[2, :3] = r, u, -f
	V[:3, 3] = -V[:3, :3] @ eye
	q = (V @ np.c_[pts, np.ones(len(pts))].T).T
	lx, hx = q[:, 0].min() - 2.0, q[:, 0].max() + 2.0
	ly, hy = q[:, 1].min() - 2.0, q[:, 1].max() + 2.0
	n_, f_ = -q[:, 2].max() - 2.0, -q[:, 2].min() + 2.0
	Pm = np.zeros((4, 4))
	Pm[0, 0], Pm[0, 3] = 2.0 / (hx - lx), -(hx + lx) / (hx - lx)
	Pm[1, 1], Pm[1, 3] = 2.0 / (hy - ly), -(hy + ly) / (hy - ly)
	Pm[2, 2], Pm[2, 3] = -2.0 / (f_ - n_), -(f_ + n_) / (f_ - n_)
	Pm[3, 3] = 1.0
	m = [float(v) for v in (Pm @ V).ravel()]
	_cache[comp.path + '#lvp'] = {'key': key, 'm': m}
	return m


def cdata5(comp, d):
	"""Canales de cdata de esta fase: matriz de la luz y rejilla (solo cambian con el plano o la luz)."""
	for k, v in enumerate(light_vp(comp)):
		d['lv%d' % k] = v
	L = layout(comp)
	B, S, x0, z0, X, Z = L['geo']
	d.update({'gstep': B + S, 'gblock': B, 'gstreet': S, 'gx0': x0, 'gz0': z0, 'gX': X, 'gZ': Z, 'ghalf': B * 0.5,
		'nx': float(L['nxz'][0]), 'nz': float(L['nxz'][1])})


CDATA_HOOKS[:] = [f for f in CDATA_HOOKS if getattr(f, '__name__', '') != 'cdata5'] + [cdata5]


def shadows_on(comp):
	return 1 if comp.par.Shadows.eval() and comp.par.Style.eval() != 'night' else 0


def grid_info(comp, i):
	L = layout(comp)
	B, S, x0, z0, X, Z = L['geo']
	return (B + S, B, S, x0, z0, X, Z)[i]


def ground_col(comp, i):
	pp = comp.par
	if night(comp):
		return (pp.Nightwallr.eval() * 0.6, pp.Nightwallg.eval() * 0.6, pp.Nightwallb.eval() * 0.6, 1.0)[i]
	return pp['Groundcolor' + 'rgba'[i]].eval()


def mark_col(comp, i):
	pp = comp.par
	n = 'Nightline' if night(comp) else 'Markcolor'
	return pp[n + 'rgba'[i]].eval()


def tree_col2(comp, i):
	pp = comp.par
	if pp.Style.eval() in ('palette', 'shaded'):
		return pp['Treecolor2' + 'rgb'[i]].eval()
	return tree_col(comp, i)


def tree_col(comp, i):
	"""Copa: papel (Line / Screen), Tree Color (Palette / Shaded), muro de noche (Night)."""
	pp = comp.par
	st = pp.Style.eval()
	if st == 'night':
		return (pp.Nightwallr.eval() * 1.6, pp.Nightwallg.eval() * 1.6, pp.Nightwallb.eval() * 1.6)[i]
	if st in ('palette', 'shaded'):
		return pp['Treecolor' + 'rgb'[i]].eval()
	return pp['Papercolor' + 'rgb'[i]].eval()
'''
ut = comp.op('util')
t = ut.text
if MARK in t:                                              # solo su sección y en su sitio (#497): las de las fases
	i_ = t.index(MARK)                                     # siguientes la envuelven y deben seguir detrás
	j_ = t.find(chr(10) + '# ---- fase ', i_ + len(MARK))
	ut.text = t[:i_] + UTIL5.rstrip() + chr(10) * 3 + (t[j_ + 1:] if j_ >= 0 else '')
else:
	ut.text = t.rstrip() + chr(10) * 3 + UTIL5
U = "op('util').module."
P = 'parent().par.'
D = "op('cdata')['%s']"

# ---------------------------------------------------------------------------
# 3. Operadores: Drift, mapa, árboles, suelo, sombras
# ---------------------------------------------------------------------------
dr = make(constantCHOP, 'drift_rate', 1000, -925)
dr.seq.const.numBlocks = 2
setpar(dr, 'const0name', 'x')
setexpr(dr, 'const0value', U + 'drift_rate(parent(), 0)')
setpar(dr, 'const1name', 'z')
setexpr(dr, 'const1value', U + 'drift_rate(parent(), 1)')
ds = make(speedCHOP, 'drift_speed', 1175, -925)
connect(ds, 0, dr)
setpar(ds, 'limittype', 'loop')
setpar(ds, 'min', -100000.0)
setpar(ds, 'max', 100000.0)
nd = make(nullCHOP, 'null_drift', 1350, -925)
connect(nd, 0, ds)
setpar(nd, 'cooktype', 'always')
df = make(limitCHOP, 'drift_frac', 1525, -1050)              # fracción 0..1 (los uniforms la leen sin Python)
connect(df, 0, nd)
setpar(df, 'type', 'loop')
setpar(df, 'min', 0.0)
setpar(df, 'max', 1.0)
ndf = make(nullCHOP, 'null_dfrac', 1700, -1050)
connect(ndf, 0, df)
setpar(ndf, 'cooktype', 'always')
di = make(constantCHOP, 'drift_i', 1525, -925)
di.seq.const.numBlocks = 4
for k, n_ in enumerate(('x', 'z', 'ax', 'az')):
	setpar(di, 'const%dname' % k, n_)
dx = make(parameterexecuteDAT, 'drift_exec', 1525, 400)
setpar(dx, 'op', '..')
setpar(dx, 'pars', 'Driftreset')
setpar(dx, 'onpulse', True)
setpar(dx, 'valuechange', False)
dx.text = '''def onPulse(par):
	if par.name == 'Driftreset':
		op('drift_speed').par.resetpulse.pulse()
	return

def onValueChange(par, prev):
	return

def onValuesChanged(changes):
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

# in1 (imagen para Map): con el cable de audio de in2 conservado (los conectores van por nombre)
src2 = None
for ic in comp.inputConnectors:
	if ic.inOP is not None and ic.inOP.name == 'in2' and ic.connections:
		src2 = ic.connections[0].owner
i1 = make(inTOP, 'in1', -1300, 900)
i1.par.label = 'map'
for ic in comp.inputConnectors:
	if ic.inOP is not None and ic.inOP.name == 'in2' and src2 is not None and not ic.connections:
		ic.connect(src2)
mw = make(constantTOP, 'map_none', -1300, 1050)
for c_, v in (('colorr', 1), ('colorg', 1), ('colorb', 1), ('alpha', 1)):
	setpar(mw, c_, v)
setpar(mw, 'outputresolution', 'custom')
setpar(mw, 'resolutionw', 4)
setpar(mw, 'resolutionh', 4)
msw = make(switchTOP, 'map_sw', -1125, 975)
connect(msw, 0, mw)
connect(msw, 1, i1)
setexpr(msw, 'index', "1 if parent().par.Mapmode.eval() != 'off' and len(parent().inputConnectors[0].connections) and op('in1').width > 0 else 0")
mres = make(resolutionTOP, 'map_res', -950, 975)
connect(mres, 0, msw)
setpar(mres, 'outputresolution', 'custom')
setpar(mres, 'resolutionw', 256)
setpar(mres, 'resolutionh', 256)
setpar(mres, 'inputfiltertype', 'mipmap')
setpar(mres, 'format', 'rgba16float')
nmap = make(nullTOP, 'null_map', -775, 975)
connect(nmap, 0, mres)

# árboles: textura de posiciones (solo cocina al cambiar el plano o sus pars)
tcb = make(textDAT, 'tree_script', -775, 0)
tcb.par.language = 'python'
tcb.text = '''# tree_tex: árboles (los calcula util)
def onSetupParameters(scriptOp):
	return


def onPulse(par):
	return


def onCook(scriptOp):
	op('util').module.cook_trees(scriptOp)
	return
'''
ttx = make(scriptTOP, 'tree_tex', -600, 0)
setpar(ttx, 'callbacks', tcb.name)
setpar(ttx, 'format', 'rgba32float')
setpar(ttx, 'filtertype', 'nearest')
for d in list(ttx.docked):
	if d is not tcb:
		d.destroy()

# ---------------------------------------------------------------------------
# 4. Shaders
# ---------------------------------------------------------------------------
END5 = '// ---- fin VolBox (fase 5) ----'
COMMON5 = '''uniform sampler2D sVol;
uniform sampler2D sBld;
uniform sampler2D sMap;
uniform vec4 uCity;     // x = primer volumen, y = Floor Height, z = bordillo (Curb, 0 sin calles), w = nº a dibujar
uniform vec4 uAnim;     // x = tiempo (s; 0 sin animaciones en curso), y = Overshoot, z = modo (0 slide, 1 step, 2 pop), w = Height
uniform vec4 uBuild;    // x = Build-up, y = Softness, z = Order, w = media ciudad (m)
uniform vec4 uBuild2;   // x = Reroll (0..1), y = Reroll Stagger, z = Band Heights, w = reparto (0 por X, 1 al azar)
uniform vec4 uBands;    // niveles Low, Mid, High, Full
uniform vec4 uMaxF;     // x = Max Floors del plano (orden Low First)
uniform vec4 uDrift;    // x, y = fracción de manzana avanzada en X / Z, z, w = Drift por X / Z (fila de más)
uniform vec4 uDriftE;   // x = paso (manzana + calle, m), y = x0, z = z0 de la ciudad, w = Edge Fade
uniform vec4 uDriftN;   // x = nº de manzanas en X, y = en Z, z = ancho de la ciudad X, w = fondo Z
uniform vec4 uMap;      // x = modo (0 off, 1 altura, 2 presencia, 3 las dos), y = Amount, z = Threshold, w = Invert
uniform vec4 uDriftH;   // x = media manzana (m): dónde empieza a desvanecerse lo que entra o sale con Drift
uniform vec4 uHMode;    // x = Height Mode (0 plantas, 1 estirar), y = Whole Floors Only, z = Min Visible Floors, w = Footprints
float FloorScale(float f, float S)
{
	float v = f * S;
	return uHMode.y > 0.5 ? floor(v + 0.5) : v;
}
const int TEXW = 1024;
float gScale = 1.0;     // escala de altura del último VolBox (la planta mide Floor Height × gScale)
float gSid = 0.0;       // id estable del edificio (manzana virtual × 1024 + nº): azar de fachadas, ventanas, Build-up
bool gHide = false;     // objeto de azotea encogido del todo: no se dibuja (ni su punto de arista)
vec4 gCh = vec4(0.0);   // chaflán de las 4 esquinas del volumen (0 = (x0, z0), 1 = (x1, z0), 2 = (x0, z1), 3 = (x1, z1))
// vértice del prisma de 8 lados: m = (esquina 0..3, arriba 0 / 1, sub 0 = sobre el lado en X, 1 = sobre el lado en Z)
vec3 BoxVertex(vec3 lo, vec3 hi, vec4 ch, vec3 m)
{
	int k = int(m.x + 0.5);
	float x = (k & 1) != 0 ? hi.x : lo.x;
	float z = (k & 2) != 0 ? hi.z : lo.z;
	float c = k == 0 ? ch.x : k == 1 ? ch.y : k == 2 ? ch.z : ch.w;
	if (m.z < 0.5)
		x += (k & 1) != 0 ? -c : c;
	else
		z += (k & 2) != 0 ? -c : c;
	return vec3(x, m.y > 0.5 ? hi.y : lo.y, z);
}
uint CHash(uint x)
{
	x ^= x >> 16; x *= 0x7feb352du;
	x ^= x >> 15; x *= 0x846ca68bu;
	x ^= x >> 16; return x;
}
float CRand(float id, float salt) { return float(CHash(uint(id + 1.0) * 2654435761u ^ uint(salt) * 40503u) & 0xFFFFFFu) / 16777216.0; }
float CEase(float p, float s) { float q = p - 1.0; return 1.0 + (s + 1.0) * q * q * q + s * q * q; }
// desplazamiento de Drift (m) y aparición en los bordes: el hueco 0 se hunde, el de más (n) crece
vec2 DriftShift() { return -uDrift.xy * uDriftE.x; }
// lo que está fuera de la ciudad (con Drift) se desvanece en un paso: de 1 en el borde (a media manzana) a 0
float DriftFade(vec2 c)
{
	if (uDriftE.w < 0.5) return 1.0;
	vec2 p = c + DriftShift();
	float st = max(uDriftE.x, 1e-3), h = uDriftH.x;
	float f = 1.0;
	if (uDrift.z > 0.5)
	{
		float L = uDriftE.y + h, R = uDriftE.y + uDriftN.z - h;
		f *= clamp((p.x - (L - st)) / st, 0.0, 1.0) * clamp(((R + st) - p.x) / st, 0.0, 1.0);
	}
	if (uDrift.w > 0.5)
	{
		float L = uDriftE.z + h, R = uDriftE.z + uDriftN.w - h;
		f *= clamp((p.y - (L - st)) / st, 0.0, 1.0) * clamp(((R + st) - p.y) / st, 0.0, 1.0);
	}
	return f * f * (3.0 - 2.0 * f);
}
// plantas que suma o resta Grow ahora (de, a, t0, duración en bld_tex)
float GrowDelta(float bid)
{
	if (bid < 0.0) return 0.0;
	int ib = int(bid + 0.5);
	vec4 an = texelFetch(sBld, ivec2(ib % TEXW, ib / TEXW), 0);
	float p = an.w <= 0.0 ? 1.0 : clamp((uAnim.x - an.z) / an.w, 0.0, 1.0);
	if (uAnim.z > 0.5 && uAnim.z < 1.5)
	{
		float dd = an.y - an.x;
		return an.x + sign(dd) * floor(abs(dd) * p + 1e-4);
	}
	return mix(an.x, an.y, CEase(p, uAnim.y));
}
// Map (in1): luminancia en el centro del edificio (en su sitio en el cuadro de la ciudad)
float MapScale(vec2 bc)
{
	int m = int(uMap.x + 0.5);
	if (m == 0) return 1.0;
	vec2 uv = vec2((bc.x - uDriftE.y) / max(uDriftN.z, 1.0), 1.0 - (bc.y - uDriftE.z) / max(uDriftN.w, 1.0));
	vec3 c = textureLod(sMap, clamp(uv, 0.0, 1.0), 0.0).rgb;
	float l = dot(c, vec3(0.2126, 0.7152, 0.0722));
	if (uMap.w > 0.5) l = 1.0 - l;
	float s = 1.0;
	if (m == 1 || m == 3) s *= mix(1.0, l, uMap.y);
	if (m == 2 || m == 3) s *= smoothstep(uMap.z - 0.04, uMap.z + 0.04, l);
	return s;
}
// escala de altura del edificio: Height × Build-up × Reroll × Band Heights × Map × Drift
float BScale(float bid, vec2 bc, float blk, float f1)
{
	float hc = max(uBuild.w, 1.0);
	int ord = int(uBuild.z + 0.5);
	float r = ord == 1 ? clamp(length(bc) / hc, 0.0, 1.0) : ord == 2 ? clamp(bc.x / hc * 0.5 + 0.5, 0.0, 1.0)
		: ord == 3 ? clamp(f1 / max(uMaxF.x, 1.0), 0.0, 1.0) : ord == 4 ? CRand(blk, 7.0) : CRand(bid, 5.0);
	float E = max(uBuild.y, 0.002);
	float aB = clamp((uBuild.x * (1.0 + E) - r) / E, 0.0, 1.0);
	aB = aB * aB * (3.0 - 2.0 * aB);
	float St = uBuild2.y;
	float aR = clamp(uBuild2.x * (1.0 + St) - CRand(bid, 6.0) * St, 0.0, 1.0);
	aR = aR * aR * (3.0 - 2.0 * aR);
	float lv = 1.0;
	if (uBuild2.z > 0.0)
	{
		float u = uBuild2.w > 0.5 ? CRand(bid, 8.0) : clamp(bc.x / hc * 0.5 + 0.5, 0.0, 1.0);
		float k = u * 2.0;
		float l = k < 1.0 ? mix(uBands.x, uBands.y, k) : mix(uBands.y, uBands.z, k - 1.0);
		lv = mix(1.0, l * 1.5, uBuild2.z);
	}
	vec2 bs = bc + DriftShift();
	return max(uAnim.w, 0.0) * aB * aR * lv * MapScale(bs) * DriftFade(bc);
}
// volumen i: caja lo..hi en el mundo; info = (planta inicial, planta final, tipo 0 edificio / 1 losa / 2 azotea, base y)
void VolBox(int i, out vec3 lo, out vec3 hi, out vec4 info, out float bid)
{
	ivec2 t = ivec2(i % TEXW, (i / TEXW) * 5);
	vec4 a = texelFetch(sVol, t, 0);
	vec4 b = texelFetch(sVol, t + ivec2(0, 1), 0);
	vec4 e = texelFetch(sVol, t + ivec2(0, 2), 0);
	gSid = texelFetch(sVol, t + ivec2(0, 3), 0).x;
	gCh = texelFetch(sVol, t + ivec2(0, 4), 0);
	gHide = false;
	float kind = b.z;
	bid = b.w;
	float f0 = b.x, f1 = b.y;
	float S = 1.0;
	bool slab = kind > 0.5 && kind < 1.5;
	if (!slab)
	{
		float d = e.x > 0.5 ? GrowDelta(bid) : 0.0;      // crecen los volúmenes de arriba y lo que hay en su azotea
		if (kind > 1.5)
			f0 += d;
		else
			f1 = max(f1 + d, f0 + 0.05);
		S = BScale(gSid, e.zw, e.y, b.y);
	}
	// Floors: la escala suma o quita plantas enteras (las ventanas no se estiran); Stretch: plantas más altas
	bool floorsM = uHMode.x < 0.5;
	gScale = floorsM ? 1.0 : max(S, 1e-4);
	float fh = uCity.y * (floorsM ? 1.0 : S);
	if (!slab && floorsM)
	{
		bool baseVol = kind > 1.5 || f0 < 0.01;
		float f0s = FloorScale(f0, S), f1s = FloorScale(f1, S);
		if (uHMode.z > 0.0)                    // Min Visible Floors (el volumen de la base y lo que va en su azotea)
		{
			if (kind > 1.5)
				f0s = max(f0s, min(f0, uHMode.z));
			else if (baseVol)
				f1s = max(f1s, min(f1, uHMode.z));
		}
		f0 = f0s;
		f1 = f1s;
	}
	float base = slab ? 0.0 : uCity.z;
	float y0, y1;
	if (kind > 1.5)                         // objeto de azotea: f0 = planta de la azotea, b.y = altura (m)
	{
		float hs = floorsM ? clamp(S / 0.25, 0.0, 1.0) : S;
		y0 = base + f0 * fh;
		y1 = y0 + b.y * hs;
		if (abs(kind - 2.2) < 0.05)           // depósito: sobre sus patas (1,5 m)
		{
			y0 += 1.5 * hs;
			y1 += 1.5 * hs;
		}
	}
	else if (slab)
	{
		y0 = 0.0;
		y1 = uCity.z;
	}
	else
	{
		y0 = base + f0 * fh;
		y1 = base + f1 * fh;
	}
	vec2 sh = DriftShift();
	lo = vec3(a.x + sh.x, y0, a.y + sh.y);
	hi = vec3(a.x + a.z + sh.x, max(y1, y0 + 0.001), a.y + a.w + sh.y);
	float k = 1.0;
	if (kind > 1.5)                         // los objetos de azotea se encogen con el edificio (Build-up 0 = plano limpio)
		k = clamp(S / 0.25, 0.0, 1.0);
	else if (slab)                          // la losa de la manzana que entra / sale con Drift
		k = DriftFade(e.zw);
	if (k < 1.0)
	{
		vec3 c = (lo + hi) * 0.5;
		lo.xz = mix(c.xz, lo.xz, k);
		hi.xz = mix(c.xz, hi.xz, k);
		gCh *= k;
		gHide = k <= 0.001;
	}
	// sin plantas a la vista: ni volumen ni su contorno en el solar (salvo Show Footprints)
	if (!slab && uHMode.w < 0.5)
	{
		if (kind < 1.5 && (f1 - f0) * (floorsM ? 1.0 : S) < 0.02)
			gHide = true;
		if (kind > 1.5 && (floorsM ? f0 < 0.02 : S < 0.01))
			gHide = true;
	}
	info = vec4(f0, f1, kind, base);
}
''' + END5 + '\n'

def swap_common(dat):
	s = dat.text
	a = s.index('uniform sampler2D sVol;')
	for end in (END5, '// ---- fin VolBox (fase 4) ----'):
		if end in s:
			b = s.index(end) + len(end) + 1
			break
	else:
		raise AssertionError('build5: %s no tiene el VolBox de build4' % dat.name)
	dat.text = s[:a] + COMMON5 + s[b:]

swap_common(comp.op('fill_mat_vertex'))
swap_common(comp.op('edges_mat_vertex'))

# ---- chaflanes: molde de prisma de 8 lados (con chaflán 0 es una caja) y 24 aristas por volumen ----
PRISM = """# prism: molde del relleno. Punto = (esquina 0..3, arriba 0 / 1, sub 0 / 1); el vertex lo coloca con el chaflán
PER = [(0, 1), (0, 0), (1, 0), (1, 1), (3, 1), (3, 0), (2, 0), (2, 1)]


def onSetupParameters(scriptOp):
	return


def onPulse(par):
	return


def onCook(scriptOp):
	scriptOp.clear()
	pts = {}
	for y in (0, 1):
		for (k, sub) in PER:
			p = scriptOp.appendPoint()
			p.P = (float(k), float(y), float(sub))
			pts[(k, sub, y)] = p
	for i in range(8):
		a, b = PER[i], PER[(i + 1) % 8]
		q = scriptOp.appendPoly(4, closed=True, addPoints=False)
		for j, key in enumerate(((a[0], a[1], 0), (b[0], b[1], 0), (b[0], b[1], 1), (a[0], a[1], 1))):
			q[j].point = pts[key]
	for y in (0, 1):
		q = scriptOp.appendPoly(8, closed=True, addPoints=False)
		order = PER if y else list(reversed(PER))
		for j, (k, sub) in enumerate(order):
			q[j].point = pts[(k, sub, y)]
	return
"""
fg = comp.op('fill_geo')
for o_ in list(fg.children):
	if o_.name not in ('prism', 'prism_script'):
		o_.destroy()
psd = make(textDAT, 'prism_script', -175, 0, fg)
psd.par.language = 'python'
psd.text = PRISM
pso = make(scriptSOP, 'prism', 0, 0, fg)
setpar(pso, 'callbacks', 'prism_script')
for d_ in list(pso.docked):
	if d_ is not psd:
		d_.destroy()
pso.render = pso.display = True
pso.cook(force=True)

EDGE_V5 = """// edges_mat (vertex): una instancia = una arista del prisma de un volumen (24: 8 abajo, 8 arriba, 8 verticales);
// la tira se ensancha en px con sesgo hacia la cámara
uniform vec4 uEdge;     // x = ancho (px), y = sesgo hacia la cámara (mundo)
uniform vec4 uRes;
out vec2 vData;         // x = px de través (con signo), y = medio ancho
""" + COMMON5 + """
const int PK[8] = int[8](0, 0, 1, 1, 3, 3, 2, 2);
const int PS[8] = int[8](1, 0, 0, 1, 1, 0, 0, 1);
vec2 toPx(vec4 c) { return c.xy / c.w * uRes.xy * 0.5; }
void main()
{
	int inst = TDInstanceID();
	int i = inst / 24 + int(uCity.x + 0.5);
	int e = inst % 24;
	if (inst / 24 >= int(uCity.w + 0.5))
	{
		gl_Position = vec4(2.0, 2.0, 2.0, 1.0);
		vData = vec2(0.0);
		return;
	}
	vec3 lo, hi;
	vec4 info;
	float bid;
	VolBox(i, lo, hi, info, bid);
	if (gHide)
	{
		gl_Position = vec4(2.0, 2.0, 2.0, 1.0);
		vData = vec2(0.0);
		return;
	}
	int g = e / 8, j = e % 8, j1 = (j + 1) % 8;
	vec3 m0 = g == 2 ? vec3(PK[j], 0.0, PS[j]) : vec3(PK[j], float(g), PS[j]);
	vec3 m1 = g == 2 ? vec3(PK[j], 1.0, PS[j]) : vec3(PK[j1], float(g), PS[j1]);
	mat4 C = uTDMats[TDCameraIndex()].cam, Pm = uTDMats[TDCameraIndex()].proj;
	vec4 va = C * vec4(BoxVertex(lo, hi, gCh, m0), 1.0);
	vec4 vb = C * vec4(BoxVertex(lo, hi, gCh, m1), 1.0);
	bool ortho = Pm[3][3] > 0.5;
	va.xyz += (ortho ? vec3(0.0, 0.0, 1.0) : normalize(-va.xyz)) * uEdge.y;    // sesgo en el espacio de la cámara
	vb.xyz += (ortho ? vec3(0.0, 0.0, 1.0) : normalize(-vb.xyz)) * uEdge.y;
	vec4 ca = Pm * va;
	vec4 cb = Pm * vb;
	vec3 P0 = TDPos();
	float u = clamp(P0.x + 0.5, 0.0, 1.0);
	float sd = P0.y > 0.0 ? 1.0 : -1.0;
	vec2 dir = toPx(cb) - toPx(ca);
	if (dot(dir, dir) < 1e-6)                                // arista de largo 0 (chaflán 0): no se dibuja
	{
		gl_Position = vec4(2.0, 2.0, 2.0, 1.0);
		vData = vec2(0.0);
		return;
	}
	dir = normalize(dir);
	float hw = uEdge.x * 0.5 + 1.0;                          // +1 px de borde suave
	vec4 p = mix(ca, cb, u);
	vec2 off = vec2(-dir.y, dir.x) * sd * hw + dir * (u * 2.0 - 1.0) * hw * 0.5;   // ancho + media tapa en los extremos
	p.xy += off / (uRes.xy * 0.5) * p.w;
	gl_Position = p;
	vData = vec2(sd * hw, hw);
}
"""
comp.op('edges_mat_vertex').text = EDGE_V5
setexpr(comp.op('edges_geo'), 'numinstances', "max(1, 24 * int(op('cdata')['count']))")

def rep_(dat, a, b, done):
	t_ = dat.text
	if done in t_:
		return
	assert t_.count(a) == 1, 'build5: no encuentro en %s: %r' % (dat.name, a[:70])
	dat.text = t_.replace(a, b)

fv5 = comp.op('fill_mat_vertex')
rep_(fv5, 'flat out float vScale;\n', 'flat out float vScale;\nflat out vec4 vCh;\n', 'flat out vec4 vCh;')
rep_(fv5, '	vScale = gScale;\n', '	vScale = gScale;\n	vCh = gCh;\n', 'vCh = gCh;')
rep_(fv5, '	vec3 p = mix(lo, hi, TDPos());\n', '	vec3 p = BoxVertex(lo, hi, gCh, TDPos());\n', 'BoxVertex(lo, hi, gCh, TDPos())')

FACE = """// marco de cada cara vertical: dirección horizontal tg, inicio y largo (las caras de los lados recortadas por el
// chaflán de sus esquinas; las del chaflán, a 45°) y nº de cara para el azar de las ventanas
void FaceFrame(vec3 N, out float face, out float lo, out float len, out vec2 tg)
{
	vec4 c = vCh;
	if (abs(N.x) > 0.9)
	{
		tg = vec2(0.0, 1.0);
		face = N.x > 0.0 ? 1.0 : 2.0;
		lo = vLo.z + (N.x > 0.0 ? c.y : c.x);
		len = (vHi.z - (N.x > 0.0 ? c.w : c.z)) - lo;
	}
	else if (abs(N.z) > 0.9)
	{
		tg = vec2(1.0, 0.0);
		face = N.z > 0.0 ? 3.0 : 4.0;
		lo = vLo.x + (N.z > 0.0 ? c.z : c.x);
		len = (vHi.x - (N.z > 0.0 ? c.w : c.y)) - lo;
	}
	else
	{
		int k = (N.x > 0.0 ? 1 : 0) + (N.z > 0.0 ? 2 : 0);
		float ck = k == 0 ? c.x : k == 1 ? c.y : k == 2 ? c.z : c.w;
		vec2 cr = vec2((k & 1) != 0 ? vHi.x : vLo.x, (k & 2) != 0 ? vHi.z : vLo.z);
		vec2 p0 = cr + vec2((k & 1) != 0 ? -ck : ck, 0.0);
		vec2 p1 = cr + vec2(0.0, (k & 2) != 0 ? -ck : ck);
		tg = normalize(p1 - p0 + vec2(1e-6));
		face = 5.0 + float(k);
		lo = min(dot(p0, tg), dot(p1, tg));
		len = ck * 1.41421;
	}
}
float SdChamferBox(vec2 p, vec2 h, vec4 ch)
{
	float d = SdBox(p, h);
	int k = (p.x > 0.0 ? 1 : 0) + (p.y > 0.0 ? 2 : 0);
	float c = k == 0 ? ch.x : k == 1 ? ch.y : k == 2 ? ch.z : ch.w;
	if (c > 0.0)
		d = max(d, (abs(p.x) + abs(p.y) - (h.x + h.y - c)) * 0.70711);
	return d;
}
"""
fp5 = comp.op('fill_mat_pixel')
rep_(fp5, 'flat in float vScale;\n', 'flat in float vScale;\nflat in vec4 vCh;\n', 'flat in vec4 vCh;')
rep_(fp5, 'float Cov(float d, float px)', FACE + 'float Cov(float d, float px)', 'void FaceFrame(')
rep_(fp5, '	float fwX = fwidth(vW.x), fwY = fwidth(vW.y), fwZ = fwidth(vW.z);\n',
	"""	float fwX = fwidth(vW.x), fwY = fwidth(vW.y), fwZ = fwidth(vW.z);
	float fFace, fLo, fLen;
	vec2 fTg;
	FaceFrame(N, fFace, fLo, fLen, fTg);
	float fU = dot(vW.xz, fTg);                              // recorrido de la cara (también a 45°)
	float fwU = fwidth(fU);
""", 'FaceFrame(N, fFace')
rep_(fp5, """		float lo = alongZ ? vLo.z : vLo.x;
		float len = alongZ ? vHi.z - vLo.z : vHi.x - vLo.x;
		float ua = alongZ ? vW.z : vW.x;
		float pxm = max(alongZ ? fwZ : fwX, fwY);            // metros por px en la cara
""", """		float lo = fLo;
		float len = fLen;
		float ua = fU;
		float pxm = max(fwU, fwY);                           // metros por px en la cara
""", 'float lo = fLo;')
rep_(fp5, '		float face = alongZ ? (N.x > 0.0 ? 1.0 : 2.0) : (N.z > 0.0 ? 3.0 : 4.0);\n', '		float face = fFace;\n',
	'float face = fFace;')
rep_(fp5, '			lines = max(lines, Ln(SdBox(vW.xz - c, h), max(fwX, fwZ), wl));\n',
	'			lines = max(lines, Ln(SdChamferBox(vW.xz - c, h, max(vCh - 0.2, 0.0)), max(fwX, fwZ), wl));\n',
	'SdChamferBox(vW.xz - c, h')

ROOF_GLSL = """	// objetos de azotea (High): ventilador y rejilla en las máquinas, puerta del casetón, aros del depósito, paneles
	if (kind > 1.5 && detail >= 2)
	{
		int sub = int((kind - 2.0) * 10.0 + 0.5);
		float pxm2 = max(max(fwX, fwZ), fwY);
		float lod2 = smoothstep(0.12, 0.04, pxm2);
		vec2 cxz = (vLo.xz + vHi.xz) * 0.5, hxz = (vHi.xz - vLo.xz) * 0.5;
		float hy = vHi.y - vLo.y, ly = vW.y - vLo.y;
		float roofL = 0.0, roofF = 0.0, roofG = 0.0;
		if (sub == 1)
		{
			if (top)
			{
				float rr = min(hxz.x, hxz.y) * 0.75;
				float dd = length(vW.xz - cxz) - rr;
				roofL = max(Ln(dd, pxm2, wl), Ln(length(vW.xz - cxz) - rr * 0.22, pxm2, wl));
				roofF = Cov(dd, pxm2) * 0.7;
			}
			else
				roofL = Ln(abs(fract(ly / 0.16) - 0.5) * 0.16, pxm2, wl * 0.8) * step(hy * 0.15, ly) * step(ly, hy * 0.85);
		}
		else if (sub == 0 && !top && (fFace == 1.0 || fFace == 3.0))
		{
			float dd = SdBox(vec2(fU - fLo - fLen * 0.5, ly - 1.0), vec2(0.45, 1.0));
			roofL = Ln(dd, pxm2, wl);
			roofF = Cov(dd, pxm2);
		}
		else if (sub == 2 && !top)
			roofL = max(Ln(ly - hy * 0.33, pxm2, wl), Ln(ly - hy * 0.66, pxm2, wl));
		else if (sub == 4 && top)
		{
			vec2 qq = vW.xz - vLo.xz;
			float gx = abs(fract(qq.x / 1.0) - 0.5), gz = abs(fract(qq.y / 0.9) - 0.5) * 0.9;
			roofG = 1.0;
			roofL = max(Ln(0.5 - gx, pxm2, wl * 0.7), Ln(0.45 - gz, pxm2, wl * 0.7));
		}
		lines = max(lines, roofL * lod2);
		feat = max(feat, roofF * lod2);
		glass = max(glass, roofG);
	}
"""
rep_(fp5, '	// High: peto (línea interior) en la azotea de cada volumen\n', ROOF_GLSL + '	// High: peto (línea interior) en la azotea de cada volumen\n',
	'objetos de azotea (High): ventilador')

SHADOW_GLSL = '''uniform sampler2D sShadow;
uniform vec4 uShadow;   // x = on, y = Opacity, z = estilo (0 tono, 1 rayado), w = Softness (texels)
uniform vec4 uShadow2;  // x = Hatch Spacing (px), y = sesgo
uniform vec4 uShadowCol;
uniform vec4 uLV0;
uniform vec4 uLV1;
uniform vec4 uLV2;
uniform vec4 uLV3;
// fracción iluminada del punto w del mundo (1 = al sol); ndl <= 0: la cara no mira a la luz
float ShadowLit(vec3 w, float ndl)
{
	if (ndl <= 0.0) return 0.0;
	vec4 p = vec4(w, 1.0);
	vec4 lp = vec4(dot(uLV0, p), dot(uLV1, p), dot(uLV2, p), dot(uLV3, p));
	vec2 uv = lp.xy * 0.5 + 0.5;
	if (uv.x < 0.0 || uv.y < 0.0 || uv.x > 1.0 || uv.y > 1.0) return 1.0;
	float dz = lp.z * 0.5 + 0.5 - uShadow2.y * (1.0 + 2.0 * (1.0 - ndl));
	vec2 tx = vec2(1.0) / vec2(textureSize(sShadow, 0)) * max(uShadow.w, 0.0);
	float lit = 0.0;
	lit += step(dz, texture(sShadow, uv + vec2(-0.5, -0.5) * tx).r);
	lit += step(dz, texture(sShadow, uv + vec2(0.5, -0.5) * tx).r);
	lit += step(dz, texture(sShadow, uv + vec2(-0.5, 0.5) * tx).r);
	lit += step(dz, texture(sShadow, uv + vec2(0.5, 0.5) * tx).r);
	return lit * 0.25;
}
// aplica la sombra a un color premultiplicado (tono hacia Shadow Color o rayado con la tinta de línea)
vec4 ShadowApply(vec4 c, float lit, vec4 ink)
{
	float s = (1.0 - lit) * uShadow.y;
	if (s <= 0.0) return c;
	if (uShadow.z > 0.5)
	{
		float P = max(uShadow2.x, 2.0);
		float d = abs(fract((gl_FragCoord.x - gl_FragCoord.y) / (P * 1.41421)) - 0.5) * P;
		float a = clamp(1.0 - d, 0.0, 1.0) * clamp(s * 1.6, 0.0, 1.0) * ink.a;
		return vec4(ink.rgb * a, a) + c * (1.0 - a);
	}
	return vec4(mix(c.rgb, c.rgb * uShadowCol.rgb, s), c.a);
}
'''
SMARK = '// ---- sombras (fase 5) ----'
fpx = comp.op('fill_mat_pixel')
s = fpx.text
if SMARK not in s:
	a_ = '	c = vec4(c.rgb * uPaper.a, uPaper.a);\n'
	assert s.count(a_) == 1, 'build5: no encuentro la premultiplicación del papel en el relleno'
	s = s.replace(a_, a_ + '''	''' + SMARK + '''
	if (uShadow.x > 0.5)
		c = ShadowApply(c, ShadowLit(vW, dot(N, normalize(uLight.xyz))), uLineCol);
''')
	b_ = 'out vec4 fragColor;\n'
	assert s.count(b_) == 1
	s = s.replace(b_, b_ + SHADOW_GLSL)
	fpx.text = s

def shader(name, text, x, y):
	d = make(textDAT, name, x, y)
	d.par.language = 'glsl'
	d.text = text
	return d

def material(name, vtext, ptext, x, y):
	v = shader(name + '_vertex', vtext, x, y + 150)
	p = shader(name + '_pixel', ptext, x + 175, y + 150)
	m = make(glslMAT, name, x, y)
	setpar(m, 'vdat', v.name)
	setpar(m, 'pdat', p.name)
	setpar(m, 'blending', True)
	setpar(m, 'srcblend', 'one')
	setpar(m, 'destblend', 'omsa')
	setpar(m, 'cullface', 'neither')
	for d in list(m.docked):
		if d not in (v, p):
			d.destroy()
	return m

# material de sombra: la misma caja que el relleno, proyectada con la matriz de la luz; escribe la profundidad
SH_V = '''// shadow_mat (vertex): profundidad desde la luz (las losas no hacen sombra)
uniform vec4 uLV0;
uniform vec4 uLV1;
uniform vec4 uLV2;
uniform vec4 uLV3;
out float vZ;
''' + COMMON5 + '''
void main()
{
	int i = TDInstanceID() + int(uCity.x + 0.5);
	vec3 lo, hi;
	vec4 info;
	float bid;
	VolBox(i, lo, hi, info, bid);
	if (TDInstanceID() >= int(uCity.w + 0.5) || gHide || (info.z > 0.5 && info.z < 1.5))
	{
		gl_Position = vec4(2.0, 2.0, 2.0, 1.0);
		vZ = 1.0;
		return;
	}
	vec4 p = vec4(BoxVertex(lo, hi, gCh, TDPos()), 1.0);
	vec4 lp = vec4(dot(uLV0, p), dot(uLV1, p), dot(uLV2, p), dot(uLV3, p));
	vZ = lp.z * 0.5 + 0.5;
	gl_Position = vec4(lp.xy, vZ, 1.0);           // el Render TOP recorta z fuera de 0..1 (convención Vulkan)
}
'''
SH_P = '''// shadow_mat (pixel): profundidad 0..1 en el canal R
in float vZ;
out vec4 fragColor;
void main()
{
	fragColor = vec4(vZ, 0.0, 0.0, 1.0);
}
'''
smat = material('shadow_mat', SH_V, SH_P, 625, 900)
setpar(smat, 'blending', False)

# suelo: calles (eje y pasos de cebra), relleno y sombras
GR_V = '''// ground_mat (vertex): un quad que cubre la ciudad y sus calles exteriores
uniform vec4 uGround;   // x0, x1, z0, z1
out vec3 vW;
void main()
{
	vec3 t = TDPos();
	vec3 p = vec3(mix(uGround.x, uGround.y, t.x + 0.5), 0.01, mix(uGround.z, uGround.w, t.y + 0.5));
	vW = p;
	gl_Position = uTDMats[TDCameraIndex()].proj * (uTDMats[TDCameraIndex()].cam * vec4(p, 1.0));
}
'''
GR_P = '''// ground_mat (pixel): relleno opcional, eje discontinuo y pasos de cebra en px exactos, sombras; premultiplicado
uniform vec4 uGrid;     // x = paso (manzana + calle), y = manzana, z = calle, w = detalle (0 plain, 1 lines, 2 full)
uniform vec4 uGridO;    // x = x0, y = z0 de la rejilla, z, w = desplazamiento de Drift (m)
uniform vec4 uGFill;    // color del suelo (a = 0 sin Ground Fill)
uniform vec4 uMark;
uniform vec4 uLight;
in vec3 vW;
out vec4 fragColor;
''' + SHADOW_GLSL + '''
float Stripe(float q, float half_, float px) { return clamp((half_ - q) / max(px, 1e-5) + 0.5, 0.0, 1.0); }
void main()
{
	TDCheckDiscard();
	vec2 w = vW.xz;
	float pxm = max(fwidth(w.x), fwidth(w.y));
	vec2 g = (w - uGridO.xy - uGridO.zw) / max(uGrid.x, 1e-3);
	vec2 l = fract(g) * uGrid.x;                 // metros dentro de la celda manzana + calle
	float Bk = uGrid.y, S = uGrid.z;
	bool sx = l.x > Bk, sz = l.y > Bk;           // en la calle que corre a lo largo de Z / de X
	float dashZ = step(fract(w.y / 6.0), 0.55), dashX = step(fract(w.x / 6.0), 0.55);
	float ink = 0.0;
	if (uGrid.w > 0.5 && S >= 4.0)
	{
		if (sx && !sz)
		{
			ink = max(ink, Stripe(abs(l.x - Bk - S * 0.5), 0.12, pxm) * dashZ);
			float e = min(l.y, Bk - l.y);        // junto al cruce: paso de cebra (franjas a lo largo de X)
			float zone = Stripe(abs(e - 1.6), 1.1, pxm) * Stripe(abs(l.x - Bk - S * 0.5), S * 0.5 - 0.6, pxm);
			ink = max(ink, zone * Stripe(abs(fract((l.x - Bk) / 1.0) - 0.5), 0.25, pxm));
		}
		if (sz && !sx)
		{
			ink = max(ink, Stripe(abs(l.y - Bk - S * 0.5), 0.12, pxm) * dashX);
			float e = min(l.x, Bk - l.x);
			float zone = Stripe(abs(e - 1.6), 1.1, pxm) * Stripe(abs(l.y - Bk - S * 0.5), S * 0.5 - 0.6, pxm);
			ink = max(ink, zone * Stripe(abs(fract((l.y - Bk) / 1.0) - 0.5), 0.25, pxm));
		}
	}
	vec4 c = vec4(uGFill.rgb * uGFill.a, uGFill.a);
	float a = ink * uMark.a;
	c = vec4(uMark.rgb * a, a) + c * (1.0 - a);
	if (uShadow.x > 0.5)
	{
		float lit = ShadowLit(vW, normalize(uLight.xyz).y);
		if (c.a < 0.01)                          // sin suelo: la sombra se dibuja sola, transparente alrededor
		{
			float s = (1.0 - lit) * uShadow.y;
			if (uShadow.z > 0.5)
				c = ShadowApply(vec4(0.0), lit, uMark.a > 0.0 ? vec4(uMark.rgb, 1.0) : vec4(0.0, 0.0, 0.0, 1.0));
			else
				c = vec4(uShadowCol.rgb * 0.35 * s, s * 0.6);
		}
		else
			c = ShadowApply(c, lit, vec4(uMark.rgb, 1.0));
	}
	if (c.a < 0.002) discard;
	fragColor = TDOutputSwizzle(c);
}
'''
gm = material('ground_mat', GR_V, GR_P, 275, 900)
setpar(gm, 'depthwriting', False)
gg = make(geometryCOMP, 'ground_geo', 275, -150)
for o in list(gg.children):
	if o.name != 'quad':
		o.destroy()
gq = make(rectangleSOP, 'quad', 0, 0, gg)
setpar(gq, 'sizex', 1.0)
setpar(gq, 'sizey', 1.0)
gq.render = gq.display = True
setpar(gg, 'material', 'ground_mat')
setpar(gg, 'drawpriority', 3)

# calles: un quad por tramo (street_tex) con sus marcas (eje, carriles, mediana, pasos de cebra)
scb = make(textDAT, 'street_script', -775, -150)
scb.par.language = 'python'
scb.text = """# street_tex: tramos de calle (los calcula util)
def onSetupParameters(scriptOp):
	return


def onPulse(par):
	return


def onCook(scriptOp):
	op('util').module.cook_streets(scriptOp)
	return
"""
stx = make(scriptTOP, 'street_tex', -600, -150)
setpar(stx, 'callbacks', scb.name)
setpar(stx, 'format', 'rgba32float')
setpar(stx, 'filtertype', 'nearest')
for d_ in list(stx.docked):
	if d_ is not scb:
		d_.destroy()
ST_V = """// street_mat (vertex): una instancia = un tramo; coordenadas a lo largo (u) y de través (v) en metros
uniform sampler2D sStreet;
uniform vec4 uStreet;   // x = nº de tramos, y = Median
out vec2 vL;
flat out vec4 vSeg;     // x = largo, y = ancho, z = tipo (0 calle, 1 avenida, 2 cruce), w = Median
""" + COMMON5 + """
void main()
{
	int i = TDInstanceID();
	if (i >= int(uStreet.x + 0.5))
	{
		gl_Position = vec4(2.0, 2.0, 2.0, 1.0);
		vL = vec2(0.0);
		vSeg = vec4(0.0);
		return;
	}
	ivec2 t = ivec2(i % TEXW, (i / TEXW) * 2);
	vec4 a = texelFetch(sStreet, t, 0);
	vec4 b = texelFetch(sStreet, t + ivec2(0, 1), 0);
	vec3 q = TDPos() + 0.5;
	vec2 sh = DriftShift();
	vec3 p = vec3(a.x + q.x * a.z + sh.x, 0.02, a.y + q.y * a.w + sh.y);
	bool alongX = b.y < 0.5;
	vL = alongX ? vec2(q.x * a.z, q.y * a.w) : vec2(q.y * a.w, q.x * a.z);
	vSeg = vec4(alongX ? a.z : a.w, alongX ? a.w : a.z, b.x, uStreet.y);
	gl_Position = uTDMats[TDCameraIndex()].proj * (uTDMats[TDCameraIndex()].cam * vec4(p, 1.0));
}
"""
ST_P = """// street_mat (pixel): calle = eje discontinuo; avenida = carriles discontinuos y mediana (o doble línea);
// pasos de cebra en los extremos de cada tramo; anchos en metros con antialias; premultiplicado
uniform vec4 uMark;
in vec2 vL;
flat in vec4 vSeg;
out vec4 fragColor;
float Stripe(float q, float half_, float px) { return clamp((half_ - q) / max(px, 1e-5) + 0.5, 0.0, 1.0); }
void main()
{
	TDCheckDiscard();
	float px = max(fwidth(vL.x), fwidth(vL.y));
	float L = vSeg.x, W = vSeg.y, u = vL.x, v = vL.y;
	if (vSeg.z > 1.5 || W < 3.0) discard;
	float e = min(u, L - u);
	float ink = 0.0;
	if (L > 10.0)                                            // pasos de cebra: franjas a lo largo de la calle
		ink = max(ink, Stripe(abs(e - 2.3), 1.5, px) * Stripe(abs(v - W * 0.5), W * 0.5 - 0.6, px)
			* Stripe(abs(fract(v) - 0.5), 0.25, px));
	float body = step(4.2, e);
	float dash = step(fract(u / 6.0), 0.55);
	float hv = W * 0.5;
	if (vSeg.z < 0.5)
		ink = max(ink, Stripe(abs(v - hv), 0.1, px) * dash * body);
	else
	{
		float med = (vSeg.w > 0.5 && W >= 14.0) ? 1.2 : 0.25;
		ink = max(ink, Stripe(abs(abs(v - hv) - med), 0.08, px) * body);   // mediana (contorno) o doble línea
		float side = hv - med - 0.5;
		float n = max(1.0, floor(side / 3.4));
		float lw = side / n;
		float m = (abs(v - hv) - med - 0.5) / lw;
		float fm = abs(fract(m + 0.5) - 0.5) * lw;
		ink = max(ink, Stripe(fm, 0.08, px) * dash * body * step(0.5, m) * step(m, n - 0.5));
	}
	float a = ink * uMark.a;
	if (a < 0.002) discard;
	fragColor = TDOutputSwizzle(vec4(uMark.rgb * a, a));
}
"""
stm = material('street_mat', ST_V, ST_P, 450, 1150)
setpar(stm, 'depthwriting', False)
sg = make(geometryCOMP, 'street_geo', 450, -400)
for o_ in list(sg.children):
	if o_.name != 'quad':
		o_.destroy()
sq = make(rectangleSOP, 'quad', 0, 0, sg)
setpar(sq, 'sizex', 1.0)
setpar(sq, 'sizey', 1.0)
sq.render = sq.display = True
setpar(sg, 'material', 'street_mat')
setpar(sg, 'instancing', True)
setpar(sg, 'instancecountmode', 'manual')
setexpr(sg, 'numinstances', 'max(1, %sstreet_count(parent()))' % U)
setpar(sg, 'drawpriority', 3)
setpar(gg, 'drawpriority', 4)
comp.par.Streetinfo.expr = "me.op('util').module.street_info(me)"          # par del propio COMP: op() desde dentro (#265)
comp.par.Streetinfo.mode = ParMode.EXPRESSION

# árboles: billboards (copa con contorno + tronco)
TR_V = '''// tree_mat (vertex): un quad en el espacio de la cámara por árbol; forma, tamaño, tronco y color por su posición
uniform sampler2D sTree;
uniform vec4 uTree;     // x = nº de árboles, y = Tree Size, z = altura del suelo, w = Tree Variety
out vec2 vQ;
out vec3 vData;         // x = radio de la copa, y = largo del tronco (vista), z = aparición (Drift)
flat out vec4 vT;       // x = forma, y = mezcla de color, z = brillo, w = ancho del tronco (m)
flat out float vLean;
''' + COMMON5 + '''
void main()
{
	int i = TDInstanceID();
	if (i >= int(uTree.x + 0.5))
	{
		gl_Position = vec4(2.0, 2.0, 2.0, 1.0);
		vQ = vec2(0.0);
		vData = vec3(0.0);
		vT = vec4(0.0);
		vLean = 0.0;
		return;
	}
	vec4 t = texelFetch(sTree, ivec2(i % TEXW, i / TEXW), 0);
	float sd = float(CHash(uint(int(floor(t.z * 4.0)) * 73856093) ^ uint(int(floor(t.w * 4.0)) * 19349663)) & 0xFFFFFFu);
	float var = uTree.w;
	float sz = uTree.y * (1.0 + (CRand(sd, 1.0) - 0.5) * 0.6 * var);
	float shape = CRand(sd, 2.0) < var ? 1.0 + floor(CRand(sd, 3.0) * 4.999) : 0.0;
	float f = DriftFade(t.xy);
	float r = 1.7 * sz * f;
	float trunk = 2.4 * sz * (1.0 + (CRand(sd, 4.0) - 0.5) * 0.8 * var) * f;
	float cy = shape == 3.0 ? 1.45 : shape == 1.0 ? 1.2 : shape == 5.0 ? 0.9 : 1.0;   // copas altas: centro más arriba
	vec2 sh = DriftShift();
	vec3 base = vec3(t.x + sh.x, uTree.z, t.y + sh.y);
	vec3 ctr = base + vec3(0.0, trunk + r * cy, 0.0);
	mat4 C = uTDMats[TDCameraIndex()].cam, Pm = uTDMats[TDCameraIndex()].proj;
	vec4 vb = C * vec4(base, 1.0);
	vec4 vc = C * vec4(ctr, 1.0);
	float tv = max(vc.y - vb.y, 0.0);
	vec3 q0 = TDPos() + 0.5;
	vec2 q = vec2(mix(-1.5 * r, 1.5 * r, q0.x), mix(-tv - 0.05 * r, 1.8 * r, q0.y));
	vec4 v = vc + vec4(q, r * 0.6, 0.0);         // delante del plano de la copa
	gl_Position = Pm * v;
	vQ = q;
	vData = vec3(r, tv, f);
	vT = vec4(shape, CRand(sd, 5.0), CRand(sd, 6.0), 0.22 * sz * (0.8 + 0.6 * CRand(sd, 7.0)) * f);
	vLean = (CRand(sd, 8.0) - 0.5) * 0.3 * var;
}
'''
TR_P = '''// tree_mat (pixel): copa (redonda, óvalo alto, óvalo ancho, ciprés, racimo, cono) con contorno, tronco relleno
// de tinta con su ancho e inclinación, color y brillo variados; premultiplicado
uniform vec4 uTFill;
uniform vec4 uTFill2;
uniform vec4 uTLine;
uniform vec4 uTStyle;   // x = ancho de línea (px), y = sombreado (0..1), z = Color Variation, w = usar los colores (0 = papel)
in vec2 vQ;
in vec3 vData;
flat in vec4 vT;
flat in float vLean;
out vec4 fragColor;
float SdEll(vec2 p, vec2 ab) { return (length(p / ab) - 1.0) * min(ab.x, ab.y); }
void main()
{
	TDCheckDiscard();
	float px = max(fwidth(vQ.x), fwidth(vQ.y));
	float r = vData.x;
	if (r <= 1e-4) discard;
	vec2 q = vQ;
	int shp = int(vT.x + 0.5);
	float d;
	if (shp == 1)
		d = SdEll(q, vec2(0.72 * r, 1.25 * r));
	else if (shp == 2)
		d = SdEll(q, vec2(1.3 * r, 0.78 * r));
	else if (shp == 3)
		d = SdEll(q, vec2(0.42 * r, 1.5 * r));
	else if (shp == 4)
		d = min(min(length(q - vec2(-0.5 * r, -0.12 * r)) - 0.62 * r, length(q - vec2(0.5 * r, -0.12 * r)) - 0.62 * r),
			length(q - vec2(0.0, 0.42 * r)) - 0.68 * r);
	else if (shp == 5)                          // cono: base a −1 r, vértice a 1,6 r, medio ancho 0,9 r
	{
		float yb = -1.0 * r, h = 2.6 * r, w = 0.9 * r;
		d = max(yb - q.y, (abs(q.x) * h + (q.y - yb) * w - w * h) / length(vec2(h, w)));
	}
	else
		d = length(q) - r;
	float fill = clamp(0.5 - d / px, 0.0, 1.0);
	float ln = clamp(uTStyle.x * 0.5 + 0.5 - abs(d) / px, 0.0, 1.0);
	float lx = q.x - vLean * (q.y + vData.y);
	float tw = max(vT.w * 0.5, px * 0.5);
	float trunk = clamp((tw - abs(lx)) / px + 0.5, 0.0, 1.0) * step(q.y, -0.4 * r) * step(-vData.y, q.y);
	vec3 col = uTStyle.w > 0.5 ? mix(uTFill.rgb, uTFill2.rgb, vT.y) * (1.0 + (vT.z - 0.5) * 0.5 * uTStyle.z) : uTFill.rgb;
	col *= mix(1.0, mix(1.0, 0.62, smoothstep(-0.3, 0.6, q.x / r - q.y / r * 0.3)), uTStyle.y);
	vec4 c = vec4(col * fill, fill);
	float a = max(ln, trunk * (1.0 - fill)) * uTLine.a;
	c = vec4(uTLine.rgb * a, a) + c * (1.0 - a);
	if (c.a < 0.002) discard;
	fragColor = TDOutputSwizzle(c);
}
'''
tm = material('tree_mat', TR_V, TR_P, 975, 900)
tg = make(geometryCOMP, 'tree_geo', 625, -400)
for o in list(tg.children):
	if o.name != 'quad':
		o.destroy()
tq = make(rectangleSOP, 'quad', 0, 0, tg)
setpar(tq, 'sizex', 1.0)
setpar(tq, 'sizey', 1.0)
tq.render = tq.display = True
setpar(tg, 'material', 'tree_mat')
setpar(tg, 'instancing', True)
setpar(tg, 'instancecountmode', 'manual')
setexpr(tg, 'numinstances', 'max(1, %stree_count(parent()))' % U)
setpar(tg, 'drawpriority', 1)
setpar(comp.op('fill_geo'), 'drawpriority', 2)

# render de la sombra (solo con Shadows: Switch a un vacío, no cocina)
# geometría propia de la sombra (mismo molde que el relleno, con shadow_mat): si el render de sombra pintara
# fill_geo, su material (que lee la sombra) crearía un bucle de cocinado aunque se use overridemat
shg = make(geometryCOMP, 'shadow_geo', 625, 300)
for o_ in list(shg.children):
	if o_.name not in ('prism', 'prism_script'):
		o_.destroy()
psd2 = make(textDAT, 'prism_script', -175, 0, shg)
psd2.par.language = 'python'
psd2.text = PRISM
pso2 = make(scriptSOP, 'prism', 0, 0, shg)
setpar(pso2, 'callbacks', 'prism_script')
for d_ in list(pso2.docked):
	if d_ is not psd2:
		d_.destroy()
pso2.render = pso2.display = True
setpar(shg, 'material', 'shadow_mat')
setpar(shg, 'instancing', True)
setpar(shg, 'instancecountmode', 'manual')
setexpr(shg, 'numinstances', comp.op('fill_geo').par.numinstances.expr)
sr = make(renderTOP, 'shadow_render', 450, 450)
setpar(sr, 'geometry', 'shadow_geo')
setpar(sr, 'camera', 'cam1')
setpar(sr, 'lights', '')
setpar(sr, 'overridemat', '')
setpar(sr, 'outputresolution', 'custom')
setpar(sr, 'resolutionw', 1024)
setpar(sr, 'resolutionh', 1024)
setpar(sr, 'format', 'mono32float')
setpar(sr, 'antialias', 'aa1')
setpar(sr, 'bgcolorr', 1.0)
setpar(sr, 'bgcolora', 1.0)
setpar(sr, 'cullface', 'neither')
sn = make(constantTOP, 'shadow_none', 450, 600)
for c_, v in (('colorr', 1), ('colorg', 1), ('colorb', 1), ('alpha', 1)):
	setpar(sn, c_, v)
setpar(sn, 'outputresolution', 'custom')
setpar(sn, 'resolutionw', 4)
setpar(sn, 'resolutionh', 4)
setpar(sn, 'format', 'mono32float')
ssw = make(switchTOP, 'shadow_sw', 625, 525)
connect(ssw, 0, sn)
connect(ssw, 1, sr)
setexpr(ssw, 'index', U + 'shadows_on(parent())')
setexpr(comp.op('render1'), 'geometry', U + 'geos(parent())')

# ---------------------------------------------------------------------------
# 5. Uniforms, samplers y datos en cdata
# ---------------------------------------------------------------------------
def set_uniforms(g, items):
	names = [getattr(g.par, 'vec%dname' % i).eval() for i in range(g.seq.vec.numBlocks)]
	for uname, exprs in items:
		if uname in names:
			i = names.index(uname)
		else:
			i = g.seq.vec.numBlocks
			g.seq.vec.numBlocks = i + 1
			names.append(uname)
			setpar(g, 'vec%dname' % i, uname)
		for cn in 'xyzw':
			pv = getattr(g.par, 'vec%dvalue%s' % (i, cn))
			pv.mode = ParMode.CONSTANT
			pv.val = 0
		for cn, e in zip('xyzw', exprs):
			if e is not None:
				setexpr(g, 'vec%dvalue%s' % (i, cn), e)

def set_sampler(m, sname, top):
	names = [getattr(m.par, 'sampler%dname' % i).eval() for i in range(m.seq.sampler.numBlocks)]
	if sname in names:
		i = names.index(sname)
	else:
		i = m.seq.sampler.numBlocks
		m.seq.sampler.numBlocks = i + 1
	setpar(m, 'sampler%dname' % i, sname)
	setpar(m, 'sampler%dtop' % i, top)

LV = [('uLV%d' % r, tuple(D % ('lv%d' % (r * 4 + c)) for c in range(4))) for r in range(4)]
DRIFT = [
	('uDrift', ("op('null_dfrac')['x']", "op('null_dfrac')['z']", "op('drift_i')['ax']", "op('drift_i')['az']")),
	('uDriftE', (D % 'gstep', D % 'gx0', D % 'gz0', 'float(%sDriftfade)' % P)),
	('uDriftN', (D % 'nx', D % 'nz', D % 'gX', D % 'gZ')),
	('uDriftH', (D % 'ghalf',)),
	('uHMode', ("['floors', 'stretch'].index(%sHeightmode.eval())" % P, 'float(%sFloorsnap)' % P, P + 'Minvisible',
		'float(%sFootprints)' % P)),
	('uMap', ("%r.index(%sMapmode.eval())" % (MAPS, P), P + 'Mapamount', P + 'Mapthreshold', 'float(%sMapinvert)' % P)),
]
SHU = [
	('uShadow', (U + 'shadows_on(parent())', P + 'Shadowopacity', "['tone', 'hatch'].index(%sShadowstyle.eval())" % P, P + 'Shadowsoft')),
	('uShadow2', (P + 'Hatchsize', '0.0015')),
	('uShadowCol', tuple(P + 'Shadowcolor' + c for c in 'rgb')),
] + LV
for mname in ('fill_mat', 'edges_mat', 'shadow_mat', 'tree_mat', 'street_mat'):
	m = comp.op(mname)
	set_sampler(m, 'sVol', 'vol_tex')
	set_sampler(m, 'sBld', 'bld_tex')
	set_sampler(m, 'sMap', 'null_map')
	src = comp.op('fill_mat')
	if mname != 'fill_mat':                    # los uniforms del VolBox, copiados del relleno (mismas expresiones)
		items = []
		for i in range(src.seq.vec.numBlocks):
			un = getattr(src.par, 'vec%dname' % i).eval()
			if un in ('uCity', 'uAnim', 'uBuild', 'uBuild2', 'uBands', 'uMaxF'):
				items.append((un, tuple(getattr(src.par, 'vec%dvalue%s' % (i, c)).expr or None for c in 'xyzw')))
		set_uniforms(m, items)
	set_uniforms(m, DRIFT)
set_sampler(comp.op('fill_mat'), 'sShadow', 'shadow_sw')
set_uniforms(comp.op('fill_mat'), SHU)
set_uniforms(comp.op('shadow_mat'), LV)
set_sampler(gm, 'sShadow', 'shadow_sw')
set_uniforms(gm, SHU + [
	('uGround', ("%s - %s" % (D % 'gx0', D % 'gstreet'), "%s + %s + %s" % (D % 'gx0', D % 'gX', D % 'gstep'),
		"%s - %s" % (D % 'gz0', D % 'gstreet'), "%s + %s + %s" % (D % 'gz0', D % 'gZ', D % 'gstep'))),
	('uGrid', (D % 'gstep', D % 'gblock', D % 'gstreet', '0')),
	('uGridO', (D % 'gx0', D % 'gz0', "-op('null_dfrac')['x'] * %s" % (D % 'gstep'), "-op('null_dfrac')['z'] * %s" % (D % 'gstep'))),
	('uGFill', (U + 'ground_col(parent(), 0)', U + 'ground_col(parent(), 1)', U + 'ground_col(parent(), 2)',
		"%sground_col(parent(), 3) if %sGroundfill.eval() else 0.0" % (U, P))),
	('uMark', tuple(U + 'mark_col(parent(), %d)' % k for k in range(4))),
	('uLight', tuple(U + 'light(parent(), %d)' % k for k in range(3))),
])
set_sampler(stm, 'sStreet', 'street_tex')
set_uniforms(stm, DRIFT + [('uStreet', (U + 'street_count(parent())', 'float(%sMedian)' % P)),
	('uMark', tuple(U + 'mark_col(parent(), %d)' % k for k in range(4)))])
set_sampler(tm, 'sTree', 'tree_tex')
set_uniforms(tm, [
	('uTree', (U + 'tree_count(parent())', P + 'Treesize', '0.02', P + 'Treevariety')),
	('uTFill', tuple(U + 'tree_col(parent(), %d)' % k for k in range(3)) + ('1.0',)),
	('uTFill2', tuple(U + 'tree_col2(parent(), %d)' % k for k in range(3)) + ('1.0',)),
	('uTLine', tuple(U + 'line_col(parent(), %d)' % k for k in range(4))),
	('uTStyle', (P + 'Linewidth', "1.0 if %sStyle.eval() in ('shaded', 'palette') else 0.0" % P, P + 'Treecolorvar',
		"1.0 if %sStyle.eval() in ('shaded', 'palette') else 0.0" % P)),
])

# ---------------------------------------------------------------------------
# 6. Modulate: los destinos de build4 + los de esta fase (install es re-ejecutable y conserva los valores)
# ---------------------------------------------------------------------------
amod = comp.op('audiomod').module
MOD_T = [('height', 'Motion · Height', 'Height'), ('buildup', 'Motion · Build-up', 'Buildup'),
		 ('bandheights', 'Motion · Band Heights', 'Bandheights'), ('buildsoft', 'Motion · Build-up Softness', 'Buildsoft'),
		 ('growchance', 'Motion · Grow Chance', 'Growchance'),
		 ('coverage', 'Night · Coverage', 'Coverage'), ('litfade', 'Night · Coverage Softness', 'Litfade'),
		 ('glow', 'Night · Glow', 'Glow'), ('brightvar', 'Night · Brightness Variation', 'Brightvar'),
		 ('coolmix', 'Night · Cool Mix', 'Coolmix'), ('flicker', 'Night · Flicker Chance', 'Flicker'),
		 ('zoom', 'Camera · Zoom', 'Zoom'), ('panx', 'Camera · Pan X', 'Panx'), ('pany', 'Camera · Pan Y', 'Pany'),
		 ('azimuth', 'Camera · Azimuth', 'Azimuth'), ('elevation', 'Camera · Elevation', 'Elevation'),
		 ('orbitspeed', 'Camera · Orbit Speed', 'Orbitspeed'), ('orbitswing', 'Camera · Orbit Swing', 'Orbitswing'),
		 ('linewidth', 'Look · Line Width', 'Linewidth'), ('floorlinewidth', 'Look · Floor Line Width', 'Floorlinewidth'),
		 ('lightazimuth', 'Look · Light Azimuth', 'Lightazimuth'), ('winsize', 'Facades · Window Size', 'Winsize'),
		 ('palshade', 'Colors · Palette Shade', 'Palshade'),
		 ('driftspeed', 'Drift · Drift Speed', 'Driftspeed'), ('driftangle', 'Drift · Drift Direction', 'Driftangle'),
		 ('mapamount', 'Map · Height Amount', 'Mapamount'), ('mapthreshold', 'Map · Presence Threshold', 'Mapthreshold'),
		 ('shadowopacity', 'Shadows · Shadow Opacity', 'Shadowopacity'), ('treesize', 'Streets · Tree Size', 'Treesize')]
MOD_T = [x for x in MOD_T if getattr(comp.par, x[2], None) is not None]
MOD_DEF = ['height', 'buildup', 'coverage', 'bandheights', 'glow', 'zoom']
NOP = [x.name for x in comp.customPages if x.name not in ('Audio', 'Modulate')]
amod.install(comp, {'auto_targets': True, 'input': 'in2', 'targets': MOD_T, 'defaults': MOD_DEF, 'pos': (-1300, -1300),
					'no_pages': NOP})
comp.op('tree_tex').cook(force=True)
comp.op('street_tex').cook(force=True)
comp.op('cdata').cook(force=True)
comp.clearScriptErrors(recurse=True)              # los de un instante, al re-ejecutar los builds anteriores (#144)
print('build5: hecho')
