# city3D — build7: formas de edificio (1.1, fase 6). Ejecutar DENTRO del COMP DESPUÉS de build1 → build5
# (re-ejecutar build1, build2, build4 o build5 obliga a re-ejecutar build7: parchea util, el VolBox y el relleno).
# Idempotente; conserva el panel.
#
#   Seis huellas nuevas con su Chance (a 0 por defecto: la ciudad de la 1.0 sale igual):
#     Round (torre cilíndrica, a veces sobre un podio), Oval (elipse), Rounded (caja de esquinas curvas),
#     Curved (bloque curvado en arco), Twisted (torre que gira con la altura), Tapered (torre que se estrecha).
#   Un volumen con forma sigue en vol_tex (crece, se mueve con Drift, Build-up, Map…) pero lo dibuja un molde aparte
#   (curve_geo: anillo de 64 puntos × 9 niveles + tapas en escalera) con sus aristas (curve_edges_geo: anillos de
#   arriba y abajo, siluetas o esquinas verticales y el peto) y su sombra (curve_shadow_geo), con los MISMOS materiales
#   (fill_mat, edges_mat, shadow_mat: los uniforms se evalúan una vez): el vertex reconoce el molde curvo por la z de
#   sus puntos y reparte entre MainBox (el de build5) y MainCurve. El prisma de siempre oculta los volúmenes con forma
#   (marca en el 4.º texel). shape_tex: 3 texels por volumen con forma.
#   Marco canónico del molde: x = eje largo. Curvar → estrechar → girar → eje → centro del volumen.

import math

comp = me.parent()

def setpar(o, name, val):
	p = getattr(o.par, name, None)
	if p is None:
		print('build7: AVISO, {} no tiene par {}'.format(o.path, name))
		return None
	try:
		p.val = val
	except Exception as e:
		print('build7: AVISO, {}.{} = {!r}: {}'.format(o.path, name, val, e))
	return p

def setexpr(o, name, expr):
	p = getattr(o.par, name, None)
	if p is None:
		print('build7: AVISO, {} no tiene par {}'.format(o.path, name))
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

def rep_(dat, a, b, done):
	t_ = dat.text
	if done in t_:
		return
	assert t_.count(a) == 1, 'build7: no encuentro en %s: %r' % (dat.name, a[:70])
	dat.text = t_.replace(a, b)

for need in ('util', 'fill_mat', 'edges_mat', 'shadow_mat', 'fill_geo', 'edges_geo', 'shadow_geo', 'vol_tex', 'cdata',
		'shadow_render'):
	assert comp.op(need) is not None, 'build7: falta %s (ejecutar antes build1 → build5)' % need
assert 'fin VolBox (fase 5)' in comp.op('fill_mat_vertex').text, 'build7: ejecutar antes build5'

# ---------------------------------------------------------------------------
# 1. Parámetros (página Buildings: se crean si faltan y se actualizan si existen, #342)
# ---------------------------------------------------------------------------
bp = [pg for pg in comp.customPages if pg.name == 'Buildings'][0]

def fnum(name, label, default, lo, hi, cmax=False):
	p = getattr(comp.par, name, None)
	if p is None:
		p = bp.appendFloat(name, label=label)[0]
		p.val = default
	p.label = label
	p.default = default
	p.normMin, p.normMax = lo, hi
	p.clampMin = True
	p.min = lo
	p.clampMax = cmax
	if cmax:
		p.max = hi
	return p

fnum('Wround', 'Chance Round', 0.0, 0.0, 1.0)
fnum('Woval', 'Chance Oval', 0.0, 0.0, 1.0)
fnum('Wrounded', 'Chance Rounded Corners', 0.0, 0.0, 1.0)
fnum('Wcurved', 'Chance Curved', 0.0, 0.0, 1.0)
fnum('Wtwisted', 'Chance Twisted', 0.0, 0.0, 1.0)
fnum('Wtapered', 'Chance Tapered', 0.0, 0.0, 1.0)
fnum('Cornerradius', 'Corner Radius (m)', 4.0, 0.5, 15.0)
fnum('Curvemax', 'Curve Max (deg)', 90.0, 10.0, 180.0, cmax=True)
fnum('Twistmax', 'Twist Max (deg / floor)', 3.0, 0.0, 10.0, cmax=True)
fnum('Tapermax', 'Taper Max', 0.5, 0.0, 0.9, cmax=True)
names = [p.tupletName for p in bp.pars]
seen = []
for n in names:
	if n not in seen:
		seen.append(n)
NEW = ['Wround', 'Woval', 'Wrounded', 'Wcurved', 'Wtwisted', 'Wtapered', 'Cornerradius', 'Curvemax', 'Twistmax', 'Tapermax']
order = [n for n in seen if n not in NEW]
k_ = order.index('Wstepped') + 1 if 'Wstepped' in order else len(order)
try:
	bp.sort(*(order[:k_] + NEW + order[k_:]))
except Exception as e:
	print('build7: AVISO, no pude ordenar Buildings:', e)

# ---------------------------------------------------------------------------
# 2. util: parches del plano (build1) y de las azoteas (build2) + sección de la fase 7
# ---------------------------------------------------------------------------
ut = comp.op('util')
rep_(ut, "	weights = [max(0.0, P[n]) for n in ('Wbox', 'Wlshape', 'Wcourt', 'Wpodium', 'Wtower', 'Wstepped')]\n",
	"	weights = [max(0.0, P[n]) for n in globals().get('KW_NAMES', ('Wbox', 'Wlshape', 'Wcourt', 'Wpodium', 'Wtower', 'Wstepped'))]\n",
	"globals().get('KW_NAMES'")
rep_(ut, "		weights = [1.0, 0, 0, 0, 0, 0]\n", "		weights = [1.0] + [0] * (len(KINDS) - 1)\n", "[0] * (len(KINDS) - 1)")
rep_(ut, "	rows, slabs, blks, sids, sblk, bsid, chs, sch = [], [], [], [], [], [], [], []\n",
	"	rows, slabs, blks, sids, sblk, bsid, chs, sch = [], [], [], [], [], [], [], []\n	shp = []                                                # fase 7: forma de cada volumen (o None)\n",
	"	shp = []  ")
rep_(ut, "				rows.append((bxp + v[0], bzp + v[1], v[2], v[3], v[4], v[5], 0.0, float(bid)))\n",
	"				rows.append((bxp + v[0], bzp + v[1], v[2], v[3], v[4], v[5], 0.0, float(bid)))\n				shp.append(v[6] if len(v) > 6 else None)\n",
	"shp.append(v[6]")
rep_(ut, "	vol = np.array(slabs + rows, dtype=np.float32).reshape(-1, 8)\n",
	"	globals().get('_shape_post', lambda *a_: None)(rows, chs, shp)   # fase 7: formas dentro del chaflán\n	vol = np.array(slabs + rows, dtype=np.float32).reshape(-1, 8)\n",
	"_shape_post'")
rep_(ut, "'blocks': blocks}\n", "'blocks': blocks, 'shp': shp}\n", "'blocks': blocks, 'shp': shp}")
rep_(ut, "	tch = {}\n", "	tch = {}\n	tsh = {}                                                # fase 7: forma del volumen de arriba\n", "	tsh = {}")
rep_(ut, "			top[int(bv[ii, 7])] = bv[ii]\n",
	"			top[int(bv[ii, 7])] = bv[ii]\n			_sh = L.get('shp')\n			tsh[int(bv[ii, 7])] = _sh[ii] if _sh is not None and ii < len(_sh) else None\n",
	"tsh[int(bv[ii, 7])]")
rep_(ut, "		cv = tch.get(b, (0.0, 0.0, 0.0, 0.0))",
	"		if tsh.get(b) is not None:                             # fase 7: objetos dentro de la azotea con forma\n"
	"			_ra = _roof_area(tsh[b], x, z, w, d)\n			if _ra is None:\n				continue\n			x, z, w, d = _ra\n"
	"		cv = tch.get(b, (0.0, 0.0, 0.0, 0.0))",
	"_roof_area(tsh[b]")

MARK = '# ---- fase 7: formas de edificio ----'
UTIL7 = MARK + '''
# huellas con forma: v[6] = (código, hw, hd, rx, rz, giro (rad), estrechamiento, curva (rad), signo, eje) en el marco
# canónico (x = eje largo; eje 1 = el largo va en Z); giro en rad por planta; estrechamiento a lo alto del volumen
# (entra entre 2 y 12 plantas: un edificio bajo no es una pirámide). Códigos: 1 round, 2 oval, 3 rounded, 4 curved, 5 twisted, 6 tapered
SHAPE_KINDS = ('round', 'oval', 'rounded', 'curved', 'twisted', 'tapered')
KINDS = ('box', 'lshape', 'court', 'podium', 'tower', 'stepped') + SHAPE_KINDS
KW_NAMES = ('Wbox', 'Wlshape', 'Wcourt', 'Wpodium', 'Wtower', 'Wstepped', 'Wround', 'Woval', 'Wrounded', 'Wcurved',
	'Wtwisted', 'Wtapered')
SHAPE_PARS = ('Wround', 'Woval', 'Wrounded', 'Wcurved', 'Wtwisted', 'Wtapered', 'Cornerradius', 'Curvemax',
	'Twistmax', 'Tapermax')
LAYOUT_PARS = tuple(n for n in LAYOUT_PARS if n not in SHAPE_PARS) + SHAPE_PARS


def _bend_ext(L, t, phi):
	"""Caja (largo, ancho) de un bloque de largo L (línea media) y grueso t curvado phi rad (phi <= pi)."""
	R = L / phi
	h = t * 0.5
	return 2.0 * (R + h) * math.sin(phi * 0.5), h + R - (R - h) * math.cos(phi * 0.5)


def _shape_vol(rng, P, kind, x, z, w, d, F):
	hi = max(1, int(P['Maxfloors']))
	small = min(w, d)
	if small < 6.0:
		return None
	cx, cz = x + w * 0.5, z + d * 0.5
	ax = 1.0 if d > w else 0.0
	boost = max(1.0, P['Towerboost'])
	rad = max(0.0, P['Cornerradius'])
	if kind == 'round':
		vols = []
		f0 = 0
		D = small * rng.uniform(0.72, 0.95)
		Ft = min(hi, int(round(F * rng.uniform(1.0, boost))))
		if F >= 3 and small >= 14.0 and rng.random() < 0.4:      # a veces sobre un podio
			f0 = rng.randint(1, min(3, F - 1))
			vols.append((x, z, w, d, 0, f0))
			D = small * rng.uniform(0.55, 0.75)
		r = D * 0.5
		vols.append((cx - r, cz - r, D, D, f0, max(f0 + 1, Ft), (1.0, r, r, r, r, 0.0, 0.0, 0.0, 1.0, 0.0)))
		return vols
	if kind == 'oval':
		k = rng.uniform(0.82, 0.96)
		ew, ed = w * k, d * k
		hw, hd = max(ew, ed) * 0.5, min(ew, ed) * 0.5
		return [(cx - ew * 0.5, cz - ed * 0.5, ew, ed, 0, F, (2.0, hw, hd, hw, hd, 0.0, 0.0, 0.0, 1.0, ax))]
	if kind == 'rounded':
		r = min(rad, 0.5 * small) * rng.uniform(0.75, 1.0)
		hw, hd = max(w, d) * 0.5, small * 0.5
		return [(x, z, w, d, 0, F, (3.0, hw, hd, r, r, 0.0, 0.0, 0.0, 1.0, ax))]
	if kind == 'curved':
		Lp, Dp = max(w, d), small
		t = min(max(Dp * rng.uniform(0.3, 0.5), 4.5), 14.0, Dp * 0.9)
		phi = math.radians(max(1.0, min(180.0, P['Curvemax']))) * rng.uniform(0.55, 1.0)
		for _ in range(5):
			lo_, hi_ = 0.0, Lp * 1.7
			for _ in range(30):
				m = (lo_ + hi_) * 0.5
				el, es = _bend_ext(m, t, phi)
				if el <= Lp * 0.98 and es <= Dp * 0.98:
					lo_ = m
				else:
					hi_ = m
			if lo_ >= 2.0 * t:
				break
			phi *= 0.6
		else:
			return None
		el, es = _bend_ext(lo_, t, phi)
		bw, bd = (es, el) if ax else (el, es)
		sg = 1.0 if rng.random() < 0.5 else -1.0
		return [(cx - bw * 0.5, cz - bd * 0.5, bw, bd, 0, F, (4.0, lo_ * 0.5, t * 0.5, 0.0, 0.0, 0.0, 0.0, phi, sg, ax))]
	if kind == 'twisted':
		s = small * rng.uniform(0.6, 0.68)                       # girada 45° cabe en la parcela (s·√2)
		r = min(rad, 0.3 * s) if rng.random() < 0.3 else 0.0
		tw = math.radians(max(0.0, P['Twistmax'])) * rng.uniform(0.5, 1.0) * (1.0 if rng.random() < 0.5 else -1.0)   # por planta
		Ft = min(hi, int(round(F * rng.uniform(1.0, boost))))
		h = s * 0.5
		return [(cx - h, cz - h, s, s, 0, max(1, Ft), (5.0, h, h, r, r, tw, 0.0, 0.0, 1.0, 0.0))]
	if kind == 'tapered':
		k = rng.uniform(0.55, 0.8)
		tw_, td_ = w * k, d * k
		r = min(rad, 0.5 * min(tw_, td_)) if rng.random() < 0.4 else 0.0
		tp = max(0.0, min(0.9, P['Tapermax'])) * rng.uniform(0.5, 1.0)
		Ft = min(hi, int(round(F * rng.uniform(1.0, boost))))
		return [(cx - tw_ * 0.5, cz - td_ * 0.5, tw_, td_, 0, max(1, Ft),
			(6.0, max(tw_, td_) * 0.5, min(tw_, td_) * 0.5, r, r, 0.0, tp, 0.0, 1.0, ax))]
	return None


_building_b1 = _building


def _building(rng, P, kind, x, z, w, d, F):
	if kind in SHAPE_KINDS:
		v = _shape_vol(rng, P, kind, x, z, w, d, F)
		if v:
			return v
		kind = 'box'                                             # parcela demasiado pequeña: caja
	return _building_b1(rng, P, kind, x, z, w, d, F)


def _ring_py(sh, scale=1.0, ang=0.0):
	"""Contorno (n × 2, relativo al centro del volumen, ejes del mundo) con un estrechamiento y un giro: el del vertex."""
	code, hw, hd, rx, rz, tw, tp, phi, sg, ax = sh
	rx, rz = min(rx, hw), min(rz, hd)
	cx, cz = hw - rx, hd - rz
	pts = []
	for q in range(4):
		ccx = cx if q in (0, 3) else -cx
		ccz = cz if q <= 1 else -cz
		for i in range(9):
			t = (q + i / 8.0) * math.pi * 0.5
			pts.append((ccx + rx * math.cos(t), ccz + rz * math.sin(t)))
	for i in range(9):                                           # lados largos (Curved: el arco exterior)
		f = i / 8.0
		pts.append((-cx + 2.0 * cx * f, hd))
		pts.append((-cx + 2.0 * cx * f, -hd))
	p = np.array(pts, dtype=np.float64)
	if abs(phi) > 1e-3:
		R = 2.0 * hw / phi
		a = p[:, 0] / R
		rr = R + p[:, 1]
		zc = 0.5 * (hd + (R - hd) * math.cos(0.5 * phi) - R)
		p = np.stack([rr * np.sin(a), rr * np.cos(a) - R - zc], axis=1)
	if sg < 0.0:
		p[:, 1] = -p[:, 1]
	p *= scale
	c, s = math.cos(ang), math.sin(ang)
	p = np.stack([c * p[:, 0] - s * p[:, 1], s * p[:, 0] + c * p[:, 1]], axis=1)
	if ax > 0.5:
		p = np.stack([-p[:, 1], p[:, 0]], axis=1)
	return p


def _shape_post(rows, chs, shp):
	"""En una manzana achaflanada la forma no puede cruzar el chaflán: se encoge hasta quedar dentro (el chaflán del
	volumen pasa a 0: el molde curvo no lo usa)."""
	for i, sh in enumerate(shp):
		if sh is None:
			continue
		c4 = chs[i]
		if max(c4) > 0.0:
			r = rows[i]
			hwb, hdb = r[2] * 0.5, r[3] * 0.5
			angs = (0.0, 0.3927, 0.7854, 1.1781) if abs(sh[5]) > 1e-6 else (0.0,)   # girada: cualquier ángulo (cuadrada)
			pts = np.concatenate([_ring_py(sh, 1.0, a_) for a_ in angs])
			f = 1.0
			for k in range(4):
				if c4[k] <= 0.0:
					continue
				sx = 1.0 if k & 1 else -1.0
				sz = 1.0 if k & 2 else -1.0
				h = float(np.max(pts[:, 0] * sx + pts[:, 1] * sz))
				lim = hwb + hdb - c4[k] - 0.3
				if h > 1e-6 and lim < h * f:
					f = lim / h
			if f < 0.4:                                          # casi cortada del todo: caja con su chaflán (como la 1.0)
				shp[i] = None
				continue
			if f < 1.0:
				s_ = list(sh)
				s_[1:5] = [v_ * f for v_ in s_[1:5]]
				shp[i] = tuple(s_)
			chs[i] = (0.0, 0.0, 0.0, 0.0)


def _roof_area(sh, x, z, w, d):
	"""Rectángulo (x, z, ancho, fondo) de la azotea con forma donde caben los objetos; None = sin objetos (Curved)."""
	code, hw, hd, rx, rz, tw, tp, phi, sg, ax = sh
	if abs(phi) > 1e-3:
		return None
	rx, rz = min(rx, hw), min(rz, hd)
	if code in (1.0, 2.0):
		ex, ez = hw * 0.7071, hd * 0.7071
	else:
		ex, ez = hw - 0.3 * rx, hd - 0.3 * rz
	if abs(tw) > 1e-4:
		ex = ez = min(ex, ez) * 0.7071
	s = max(1.0 - tp, 0.02)
	ex, ez = ex * s, ez * s
	if ax > 0.5:
		ex, ez = ez, ex
	cx, cz = x + w * 0.5, z + d * 0.5
	return (cx - ex, cz - ez, 2.0 * ex, 2.0 * ez)


def shape_list(comp):
	"""[(índice en vol_tex, forma)] de los volúmenes con forma (los dibuja curve_geo)."""
	L = layout(comp)
	if L.get('_shk') == L['key']:
		return L['_shl']
	ns = L['nslab']
	shl = [(ns + j, s) for j, s in enumerate(L.get('shp') or []) if s is not None]
	L['_shl'], L['_shk'] = shl, L['key']
	return shl


def cook_vol(scriptOp):
	"""vol_tex (build1) + fase 7: el 2.º valor del 4.º texel = 1 en los volúmenes con forma (el prisma no los dibuja)."""
	comp = scriptOp.parent()
	L = layout(comp)
	v = L['vol']
	ex = vol_extra(L)
	sid = L.get('sid')
	n = max(1, len(v))
	rows = -(-n // TEXW)
	ch = L.get('ch')
	a = np.zeros((rows * 5, TEXW, 4), dtype=np.float32)
	for k in range(rows):
		blk = v[k * TEXW:(k + 1) * TEXW]
		a[k * 5, :len(blk)] = blk[:, 0:4]
		a[k * 5 + 1, :len(blk)] = blk[:, 4:8]
		a[k * 5 + 2, :len(blk)] = ex[k * TEXW:(k + 1) * TEXW]
		if sid is not None and len(sid) == len(v):
			a[k * 5 + 3, :len(blk), 0] = sid[k * TEXW:(k + 1) * TEXW]
		if ch is not None and len(ch) == len(v):
			a[k * 5 + 4, :len(blk)] = ch[k * TEXW:(k + 1) * TEXW]
	for (vi, s) in shape_list(comp):
		a[(vi // TEXW) * 5 + 3, vi % TEXW, 1] = 1.0
	scriptOp.copyNumpyArray(a)


def cook_shape(scriptOp):
	"""shape_tex: 3 filas por cada TEXW volúmenes con forma: (volumen, código, giro, estrechamiento),
	(hw, hd, rx, rz) y (curva, signo, eje, 0)."""
	comp = scriptOp.parent()
	shl = shape_list(comp)
	n = max(1, len(shl))
	rows = -(-n // TEXW)
	a = np.zeros((rows * 3, TEXW, 4), dtype=np.float32)
	for j, (vi, s) in enumerate(shl):
		r, c = (j // TEXW) * 3, j % TEXW
		a[r, c] = (vi, s[0], s[5], s[6])
		a[r + 1, c] = (s[1], s[2], s[3], s[4])
		a[r + 2, c] = (s[7], s[8], s[9], 0.0)
	scriptOp.copyNumpyArray(a)


def cdata7(comp, d):
	d['ncurve'] = float(len(shape_list(comp)))


CDATA_HOOKS[:] = [f for f in CDATA_HOOKS if getattr(f, '__name__', '') != 'cdata7'] + [cdata7]

_geos_b5 = geos


def geos(comp):
	g = _geos_b5(comp)
	if len(shape_list(comp)):
		g += ' curve_geo curve_edges_geo'
	return g
'''
t = ut.text
if MARK in t:                                              # solo su sección y en su sitio (#497)
	i_ = t.index(MARK)
	j_ = t.find(chr(10) + '# ---- fase ', i_ + len(MARK))
	ut.text = t[:i_] + UTIL7.rstrip() + chr(10) * 3 + (t[j_ + 1:] if j_ >= 0 else '')
else:
	ut.text = t.rstrip() + chr(10) * 3 + UTIL7

# ---------------------------------------------------------------------------
# 3. VolBox: el prisma oculta los volúmenes con forma (los dibuja el molde curvo)
# ---------------------------------------------------------------------------
for vn in ('fill_mat_vertex', 'edges_mat_vertex', 'shadow_mat_vertex'):
	dv = comp.op(vn)
	rep_(dv, 'bool gHide = false;', 'bool gCurve = false;    // fase 7: volumen con forma (lo dibuja curve_geo)\n'
		'bool gCurvePass = false; // fase 7: lo pide el molde curvo\nbool gHide = false;', 'bool gCurvePass')
	rep_(dv, '	gSid = texelFetch(sVol, t + ivec2(0, 3), 0).x;\n',
		'	vec4 sidT = texelFetch(sVol, t + ivec2(0, 3), 0);\n	gSid = sidT.x;\n	gCurve = sidT.y > 0.5;\n', 'gCurve = sidT.y')
	rep_(dv, '	info = vec4(f0, f1, kind, base);\n',
		'	if (gCurve && !gCurvePass)\n		gHide = true;\n	info = vec4(f0, f1, kind, base);\n', 'if (gCurve && !gCurvePass)')

fv = comp.op('fill_mat_vertex').text
END5 = '// ---- fin VolBox (fase 5) ----'
COMMON = fv[fv.index('uniform sampler2D sVol;'):fv.index(END5) + len(END5)] + '\n'

# ---------------------------------------------------------------------------
# 4. Relleno: el mismo material para los dos moldes (vCurve: recorrido u del anillo y normal suave)
# ---------------------------------------------------------------------------
fpx = comp.op('fill_mat_pixel')
rep_(fpx, 'flat in vec4 vCh;\n', 'flat in vec4 vCh;\nflat in float vCurve;    // fase 7: molde curvo\nin float vU;\nflat in float vLen;\nin vec3 vNs;\n',
	'flat in float vCurve;')
rep_(fpx, '	vec3 N = normalize(cross(dFdx(vW), dFdy(vW)));\n',
	'	vec3 Nd = normalize(cross(dFdx(vW), dFdy(vW)));\n	vec3 N = vCurve > 0.5 ? normalize(vNs) : Nd;\n',
	'vec3 Nd = normalize(cross(')
rep_(fpx, '	FaceFrame(N, fFace, fLo, fLen, fTg);\n',
	'	if (vCurve > 0.5)\n	{\n		fFace = 9.0;\n		fLo = 0.0;\n		fLen = vLen;\n		fTg = vec2(1.0, 0.0);\n	}\n	else\n		FaceFrame(N, fFace, fLo, fLen, fTg);\n',
	'fLen = vLen;')
rep_(fpx, '	float fU = dot(vW.xz, fTg);', '	float fU = vCurve > 0.5 ? vU : dot(vW.xz, fTg);', 'vCurve > 0.5 ? vU :')
rep_(fpx, '	if (top && kind < 0.5 && detail >= 2 && uFacW2.w > 0.5 && vW.y > vHi.y - 0.01)',
	'	if (top && kind < 0.5 && detail >= 2 && uFacW2.w > 0.5 && vW.y > vHi.y - 0.01 && vCurve < 0.5)   // curvo: en las aristas',
	'&& vCurve < 0.5)')

# ---------------------------------------------------------------------------
# 5. Molde curvo en los vertex de relleno, aristas y sombra: main() reparte entre MainBox (el de siempre) y MainCurve
# ---------------------------------------------------------------------------
CURVE = """// ---- formas (fase 7): anillo de 64 tramos en el marco canónico (x = eje largo) ----
uniform sampler2D sShape;
uniform vec4 uShape;    // x = nº de volúmenes con forma, y = peto (Detail High y Parapet)
int gCV = 0;
float gCS = 0.0, gTw = 0.0, gTp = 0.0, gHW = 1.0, gHD = 1.0, gRX = 0.0, gRZ = 0.0, gPhi = 0.0, gSg = 1.0, gAx = 0.0;
float gFl = 1.0;        // plantas del volumen (VolBox): el giro es por planta y el estrechamiento entra con la altura
void ShapeFetch(int j)
{
	ivec2 t = ivec2(j % TEXW, (j / TEXW) * 3);
	vec4 a = texelFetch(sShape, t, 0);
	vec4 b = texelFetch(sShape, t + ivec2(0, 1), 0);
	vec4 c = texelFetch(sShape, t + ivec2(0, 2), 0);
	gCV = int(a.x + 0.5); gCS = a.y; gTw = a.z; gTp = a.w;
	gHW = max(b.x, 0.01); gHD = max(b.y, 0.01); gRX = min(b.z, gHW); gRZ = min(b.w, gHD);
	gPhi = c.x; gSg = c.y < 0.0 ? -1.0 : 1.0; gAx = c.z;
}
// tramos del anillo: medio lado (x+), esquina 0, lado (z+), esquina 1, lado (x-), esquina 2, lado (z-), esquina 3,
// medio lado (x+). El punto j y el 64 − j son simétricos (z → −z): las tapas son una escalera entre ellos.
const int RSEG[9] = int[9](4, 8, 8, 8, 8, 8, 8, 8, 4);
float QArc(float a, float b)
{
	return 0.25 * 3.14159265 * (3.0 * (a + b) - sqrt(max((3.0 * a + b) * (a + 3.0 * b), 0.0)));
}
vec2 CornerC(int q)
{
	float cx = gHW - gRX, cz = gHD - gRZ;
	return vec2(q == 0 || q == 3 ? cx : -cx, q <= 1 ? cz : -cz);
}
// punto j (0..64) del anillo: posición y normal en el marco canónico, recorrido u (m) y perímetro L
void RingLocal(int jj, out vec2 p, out vec2 n, out float u, out float L)
{
	float rx = gRX, rz = gRZ;
	float A = gHD - rz, Sx = 2.0 * (gHW - rx), Sz = 2.0 * A, Q = QArc(rx, rz);
	float sl[9] = float[9](A, Q, Sx, Q, Sz, Q, Sx, Q, A);
	L = 4.0 * Q + 2.0 * Sx + 2.0 * Sz;
	int j = clamp(jj, 0, 64);
	int s = 0, b = 0;
	float acc = 0.0;
	for (int k = 0; k < 9; k++)
	{
		s = k;
		if (j < b + RSEG[k] || k == 8)
			break;
		acc += sl[k];
		b += RSEG[k];
	}
	float f = float(j - b) / float(RSEG[s]);
	u = acc + sl[s] * f;
	float cx = gHW - rx, cz = gHD - rz;
	if (s == 1 || s == 3 || s == 5 || s == 7)
	{
		int q = (s - 1) / 2;
		float t = (float(q) + f) * 1.5707963;
		vec2 cs = vec2(cos(t), sin(t));
		p = CornerC(q) + vec2(rx * cs.x, rz * cs.y);
		n = normalize(vec2(cs.x * max(rz, 1e-3), cs.y * max(rx, 1e-3)));
	}
	else if (s == 0) { p = vec2(gHW, cz * f); n = vec2(1.0, 0.0); }
	else if (s == 8) { p = vec2(gHW, -cz * (1.0 - f)); n = vec2(1.0, 0.0); }
	else if (s == 2) { p = vec2(mix(cx, -cx, f), gHD); n = vec2(0.0, 1.0); }
	else if (s == 4) { p = vec2(-gHW, mix(cz, -cz, f)); n = vec2(-1.0, 0.0); }
	else { p = vec2(mix(-cx, cx, f), -gHD); n = vec2(0.0, -1.0); }
}
// marco canónico → horizontal del mundo (relativo al centro): curvar, reflejar, estrechar, girar, eje
void ShapeXform(inout vec2 p, inout vec2 n, float l)
{
	if (abs(gPhi) > 1e-3)
	{
		float R = 2.0 * gHW / gPhi;
		float a = p.x / R, rr = R + p.y, ca = cos(a), sa = sin(a);
		float zc = 0.5 * (gHD + (R - gHD) * cos(0.5 * gPhi) - R);
		p = vec2(rr * sa, rr * ca - R - zc);
		n = vec2(n.x * ca + n.y * sa, -n.x * sa + n.y * ca);
	}
	if (gSg < 0.0) { p.y = -p.y; n.y = -n.y; }
	p *= max(1.0 - gTp * l * clamp((gFl - 2.0) / 10.0, 0.0, 1.0), 0.02);
	float g = gTw * l * gFl, c = cos(g), s = sin(g);
	p = vec2(c * p.x - s * p.y, s * p.x + c * p.y);
	n = vec2(c * n.x - s * n.y, s * n.x + c * n.y);
	if (gAx > 0.5) { p = vec2(-p.y, p.x); n = vec2(-n.y, n.x); }
}
vec3 ShapeWorld(vec2 p, float l, vec3 lo, vec3 hi)
{
	vec2 c = (lo.xz + hi.xz) * 0.5;
	return vec3(c.x + p.x, mix(lo.y, hi.y, l), c.y + p.y);
}
// ---- fin formas (fase 7) ----
"""

FILL_CV = """flat out float vCurve;   // fase 7: molde curvo (punto del anillo, nivel 0..1, 10 + 0 lado / 1 tapa arriba / 2 abajo)
out float vU;
flat out float vLen;
out vec3 vNs;
""" + CURVE + """void MainCurve()
{
	int jv = TDInstanceID();
	vCurve = 1.0;
	vCh = vec4(0.0);
	vW = vec3(0.0);
	vInfo = vec4(0.0);
	vLo = vec3(0.0);
	vHi = vec3(0.0);
	vBid = 0.0;
	vScale = 1.0;
	if (jv >= int(uShape.x + 0.5))
	{
		gl_Position = vec4(2.0, 2.0, 2.0, 1.0);
		return;
	}
	ShapeFetch(jv);
	gCurvePass = true;
	vec3 lo, hi;
	vec4 info;
	float bid;
	VolBox(gCV, lo, hi, info, bid);
	gFl = max(info.y - info.x, 0.0);
	vLo = lo;
	vHi = hi;
	vInfo = info;
	vBid = gSid;
	vScale = gScale;
	if (gHide)
	{
		gl_Position = vec4(2.0, 2.0, 2.0, 1.0);
		return;
	}
	vec3 m = TDPos();
	int fl = int(m.z - 10.0 + 0.5);
	vec2 p, n;
	float u, L;
	RingLocal(int(m.x + 0.5), p, n, u, L);
	ShapeXform(p, n, m.y);
	vec3 w = ShapeWorld(p, m.y, lo, hi);
	vU = u;
	vLen = L;
	vNs = fl == 0 ? normalize(vec3(n.x, 0.0, n.y) + vec3(1e-6, 0.0, 0.0)) : vec3(0.0, fl == 1 ? 1.0 : -1.0, 0.0);
	vW = w;
	gl_Position = uTDMats[TDCameraIndex()].proj * (uTDMats[TDCameraIndex()].cam * vec4(w, 1.0));
}
"""
FILL_MAIN = """void main()
{
	vCurve = 0.0;
	vU = 0.0;
	vLen = 1.0;
	vNs = vec3(0.0, 1.0, 0.0);
	if (TDPos().z > 9.5)
		MainCurve();
	else
		MainBox();
}
"""

EDGE_CV = CURVE + """// aristas del molde curvo (curve_edges_geo: la tira con z = 1): 240 por volumen con forma: anillo de arriba (64), de
// abajo (64), 6 verticales × 8 tramos (siluetas o esquinas) y el peto (64)
const int EPC = 240;
// punto de una vertical a la altura l: slots 0 / 1 = siluetas (formas redondeadas: donde la normal es perpendicular a la
// vista; Curved: arco exterior e interior), 2..5 = esquinas (formas de esquina viva)
bool VertPoint(int slot, float l, vec3 lo, vec3 hi, out vec2 q)
{
	q = vec2(0.0);
	vec2 n = vec2(1.0, 0.0);
	bool round_ = max(gRX, gRZ) >= 0.05;
	bool bent = abs(gPhi) > 1e-3;
	float u, L;
	if (slot >= 2)
	{
		if (round_)
			return false;
		RingLocal(8 + 16 * (slot - 2), q, n, u, L);
		ShapeXform(q, n, l);
		return true;
	}
	if (!round_ && !bent)
		return false;
	mat4 Ci = uTDMats[TDCameraIndex()].camInverse;
	bool ortho = uTDMats[TDCameraIndex()].proj[3][3] > 0.5;
	vec3 cw = vec3((lo.x + hi.x) * 0.5, mix(lo.y, hi.y, l), (lo.z + hi.z) * 0.5);
	vec3 v3 = ortho ? -Ci[2].xyz : cw - Ci[3].xyz;
	vec2 v = v3.xz;
	if (gAx > 0.5) v = vec2(v.y, -v.x);
	if (!bent)
	{
		float g = gTw * l * gFl, c = cos(g), s = sin(g);
		v = vec2(c * v.x + s * v.y, -s * v.x + c * v.y);
	}
	if (gSg < 0.0) v.y = -v.y;
	if (bent)
	{
		float R = 2.0 * gHW / gPhi;
		float a = abs(v.x) < 1e-6 ? 1.5707963 : atan(-v.y / v.x);
		if (abs(a) > 0.5 * gPhi)
			return false;
		q = vec2(a * R, slot == 0 ? gHD : -gHD);
		ShapeXform(q, n, l);
		return true;
	}
	if (dot(v, v) < 1e-10)
		return false;
	float t = atan(-gRZ * v.x, gRX * v.y) + (slot == 1 ? 3.14159265 : 0.0);
	t = mod(t, 6.2831853);
	int qd = clamp(int(t / 1.5707963), 0, 3);
	q = CornerC(qd) + vec2(gRX * cos(t), gRZ * sin(t));
	ShapeXform(q, n, l);
	return true;
}
// peto: el anillo de arriba 0,5 m hacia dentro (esquinas vivas: a inglete)
vec2 Inset(vec2 p, vec2 n)
{
	if (max(gRX, gRZ) < 0.05)
		return p - 0.5 * vec2(step(gHW - 0.01, abs(p.x)) * sign(p.x), step(gHD - 0.01, abs(p.y)) * sign(p.y));
	return p - 0.5 * n;
}
void HideC()
{
	gl_Position = vec4(2.0, 2.0, 2.0, 1.0);
	vData = vec2(0.0);
}
void MainCurve()
{
	int inst = TDInstanceID();
	int jv = inst / EPC, e = inst % EPC;
	if (jv >= int(uShape.x + 0.5))
	{
		HideC();
		return;
	}
	ShapeFetch(jv);
	gCurvePass = true;
	vec3 lo, hi;
	vec4 info;
	float bid;
	VolBox(gCV, lo, hi, info, bid);
	gFl = max(info.y - info.x, 0.0);
	if (gHide)
	{
		HideC();
		return;
	}
	vec3 A, B;
	if (e < 128 || e >= 176)
	{
		bool par = e >= 176;
		if (par && (uShape.y < 0.5 || min(gHW, gHD) < 1.5))
		{
			HideC();
			return;
		}
		int j = e % 64;
		if (e >= 128) j = e - 176;
		float l = e >= 64 && e < 128 ? 0.0 : 1.0;
		vec2 p, n, p2, n2;
		float u, L;
		RingLocal(j, p, n, u, L);
		RingLocal(j + 1, p2, n2, u, L);
		if (par)
		{
			p = Inset(p, n);
			p2 = Inset(p2, n2);
		}
		ShapeXform(p, n, l);
		ShapeXform(p2, n2, l);
		A = ShapeWorld(p, l, lo, hi);
		B = ShapeWorld(p2, l, lo, hi);
		if (par)
		{
			A.y += 0.01;
			B.y += 0.01;
		}
	}
	else
	{
		int slot = (e - 128) / 8, sg = (e - 128) % 8;
		float l0 = float(sg) / 8.0, l1 = float(sg + 1) / 8.0;
		vec2 q0, q1;
		if (!VertPoint(slot, l0, lo, hi, q0) || !VertPoint(slot, l1, lo, hi, q1))
		{
			HideC();
			return;
		}
		A = ShapeWorld(q0, l0, lo, hi);
		B = ShapeWorld(q1, l1, lo, hi);
	}
	mat4 C = uTDMats[TDCameraIndex()].cam, Pm = uTDMats[TDCameraIndex()].proj;
	vec4 va = C * vec4(A, 1.0);
	vec4 vb = C * vec4(B, 1.0);
	bool ortho = Pm[3][3] > 0.5;
	va.xyz += (ortho ? vec3(0.0, 0.0, 1.0) : normalize(-va.xyz)) * uEdge.y;
	vb.xyz += (ortho ? vec3(0.0, 0.0, 1.0) : normalize(-vb.xyz)) * uEdge.y;
	vec4 ca = Pm * va;
	vec4 cb = Pm * vb;
	vec3 P0 = TDPos();
	float u = clamp(P0.x + 0.5, 0.0, 1.0);
	float sd = P0.y > 0.0 ? 1.0 : -1.0;
	vec2 dir = toPx(cb) - toPx(ca);
	if (dot(dir, dir) < 1e-6)
	{
		HideC();
		return;
	}
	dir = normalize(dir);
	float hw = uEdge.x * 0.5 + 1.0;
	vec4 p = mix(ca, cb, u);
	vec2 off = vec2(-dir.y, dir.x) * sd * hw + dir * (u * 2.0 - 1.0) * hw * 0.5;
	p.xy += off / (uRes.xy * 0.5) * p.w;
	gl_Position = p;
	vData = vec2(sd * hw, hw);
}
"""
EDGE_MAIN = """void main()
{
	if (TDPos().z > 0.5)
		MainCurve();
	else
		MainBox();
}
"""

SHADOW_CV = CURVE + """void MainCurve()
{
	int jv = TDInstanceID();
	vZ = 1.0;
	if (jv >= int(uShape.x + 0.5))
	{
		gl_Position = vec4(2.0, 2.0, 2.0, 1.0);
		return;
	}
	ShapeFetch(jv);
	gCurvePass = true;
	vec3 lo, hi;
	vec4 info;
	float bid;
	VolBox(gCV, lo, hi, info, bid);
	gFl = max(info.y - info.x, 0.0);
	if (gHide)
	{
		gl_Position = vec4(2.0, 2.0, 2.0, 1.0);
		return;
	}
	vec3 m = TDPos();
	vec2 p, n;
	float u, L;
	RingLocal(int(m.x + 0.5), p, n, u, L);
	ShapeXform(p, n, m.y);
	vec4 w = vec4(ShapeWorld(p, m.y, lo, hi), 1.0);
	vec4 lp = vec4(dot(uLV0, w), dot(uLV1, w), dot(uLV2, w), dot(uLV3, w));
	vZ = lp.z * 0.5 + 0.5;
	gl_Position = vec4(lp.xy, vZ, 1.0);
}
"""
SHADOW_MAIN = """void main()
{
	if (TDPos().z > 9.5)
		MainCurve();
	else
		MainBox();
}
"""

B7 = '// ==== fase 7: molde curvo ====\n'
E7 = '// ==== fin fase 7 ====\n'
M7 = '// ==== main fase 7 ====\n'

def put_curve(dat, block, mainf):
	"""Inserta el bloque del molde curvo antes del main de build5 (renombrado MainBox) y un main que reparte.
	Re-ejecutable: quita lo de una pasada anterior y vuelve a ponerlo."""
	s = dat.text
	if B7 in s:
		s = s[:s.index(B7)] + s[s.index(E7) + len(E7):]
	if M7 in s:
		s = s[:s.index(M7)]
	s = s.replace('void MainBox()\n{', 'void main()\n{')
	assert s.count('void main()\n{') == 1, 'build7: %s no tiene un main' % dat.name
	i = s.index('void main()\n{')
	s = s[:i] + B7 + block + E7 + 'void MainBox()\n{' + s[i + len('void main()\n{'):]
	dat.text = s.rstrip() + '\n' + M7 + mainf

put_curve(comp.op('fill_mat_vertex'), FILL_CV, FILL_MAIN)
put_curve(comp.op('edges_mat_vertex'), EDGE_CV, EDGE_MAIN)
put_curve(comp.op('shadow_mat_vertex'), SHADOW_CV, SHADOW_MAIN)

MOLD = """# curve_mold: molde de los volúmenes con forma. Punto = (j del anillo 0..64, nivel 0..1, 10 + 0 lado / 1 tapa arriba /
# 2 tapa abajo; el 10 lo distingue del prisma); el vertex lo coloca. Lados: 64 tramos × 8 niveles; tapas: escalera
# entre j y 64 − j.
NL = 8


def onSetupParameters(scriptOp):
	return


def onPulse(par):
	return


def onCook(scriptOp):
	scriptOp.clear()
	side = {}
	for lv in range(NL + 1):
		for j in range(65):
			p = scriptOp.appendPoint()
			p.P = (float(j), lv / float(NL), 10.0)
			side[(j, lv)] = p
	for lv in range(NL):
		for j in range(64):
			q = scriptOp.appendPoly(4, closed=True, addPoints=False)
			for k, key in enumerate(((j, lv), (j + 1, lv), (j + 1, lv + 1), (j, lv + 1))):
				q[k].point = side[key]
	for fl, y in ((1, 1.0), (2, 0.0)):
		cap = {}
		for j in range(65):
			p = scriptOp.appendPoint()
			p.P = (float(j), y, 10.0 + fl)
			cap[j] = p
		for j in range(32):
			q = scriptOp.appendPoly(4, closed=True, addPoints=False)
			for k, jj in enumerate((j, j + 1, 63 - j, 64 - j) if fl == 1 else (64 - j, 63 - j, j + 1, j)):
				q[k].point = cap[jj]
	return
"""

SHAPE_CB = """# shape_tex: volúmenes con forma (los calcula util)
def onSetupParameters(scriptOp):
	return


def onPulse(par):
	return


def onCook(scriptOp):
	op('util').module.cook_shape(scriptOp)
	return
"""

def copy_of(src_name, name, x, y):
	"""Copia nueva de un OP de build1–5 (sus pars con las mismas expresiones)."""
	old = comp.op(name)
	if old is not None:
		for d_ in list(old.docked):
			d_.dock = None
		old.destroy()
	o = comp.copy(comp.op(src_name), name=name)
	o.nodeX, o.nodeY = x, y
	for d_ in list(o.docked):
		d_.destroy()
	return o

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

# una versión anterior de esta fase usaba materiales propios: fuera (sus uniforms costaban ~1,5 ms por frame)
for n_ in ('curve_mat', 'curve_edges_mat', 'curve_shadow_mat'):
	for o_ in (comp.op(n_), comp.op(n_ + '_vertex'), comp.op(n_ + '_pixel')):
		if o_ is not None:
			o_.destroy()

# datos: shape_tex (Script TOP, como vol_tex)
vt = comp.op('vol_tex')
st = copy_of('vol_tex', 'shape_tex', vt.nodeX, vt.nodeY - 150)
scb = make(textDAT, 'shape_script', vt.nodeX - 175, vt.nodeY - 150)
scb.par.language = 'python'
scb.text = SHAPE_CB
setpar(st, 'callbacks', 'shape_script')
for d_ in list(st.docked):
	if d_ is not scb:
		d_.destroy()

SHU = [('uShape', ("op('cdata')['ncurve']",
	"1.0 if parent().par.Detail.eval() == 'high' and parent().par.Parapet.eval() else 0.0"))]
for mname in ('fill_mat', 'edges_mat', 'shadow_mat'):
	m = comp.op(mname)
	set_sampler(m, 'sShape', 'shape_tex')
	set_uniforms(m, SHU)

# geometrías: copias de las de build5 (mismo material) con el molde curvo
def mold_geo(name, src, count_expr, mold=True):
	so = comp.op(src)
	g = copy_of(src, name, so.nodeX, so.nodeY - 450)
	if mold:
		for o_ in list(g.children):
			o_.destroy()
		md = make(textDAT, 'curve_mold_script', -175, 0, g)
		md.par.language = 'python'
		md.text = MOLD
		ms = make(scriptSOP, 'curve_mold', 0, 0, g)
		setpar(ms, 'callbacks', 'curve_mold_script')
		for d_ in list(ms.docked):
			if d_ is not md:
				d_.destroy()
		ms.render = ms.display = True
		ms.cook(force=True)
	setexpr(g, 'numinstances', count_expr)
	return g

mold_geo('curve_geo', 'fill_geo', "max(1, int(op('cdata')['ncurve']))")
ceg = mold_geo('curve_edges_geo', 'edges_geo', "max(1, 240 * int(op('cdata')['ncurve']))", mold=False)
setpar(ceg.op('strip'), 'tz', 1.0)                       # z = 1: el vertex de las aristas sabe que es del molde curvo
mold_geo('curve_shadow_geo', 'shadow_geo', "max(1, int(op('cdata')['ncurve']))")
setpar(comp.op('shadow_render'), 'geometry', 'shadow_geo curve_shadow_geo')

comp.op('vol_tex').cook(force=True)
comp.op('shape_tex').cook(force=True)
comp.op('cdata').cook(force=True)
comp.clearScriptErrors(recurse=True)
print('build7: hecho', len(comp.op('util').module.shape_list(comp)), 'volúmenes con forma')
