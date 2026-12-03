# city3D — build10: avenidas diagonales (1.1, fase 9). Ejecutar DENTRO del COMP DESPUÉS de build1 → build5 → build7 →
# build8 → build9 (re-ejecutar build1 o build9 obliga a re-ejecutar build10 después). Idempotente; conserva el panel.
#
#   Diagonal Avenues (1–3, Angle, Width): avenidas en diagonal que cruzan la ciudad. Quitan los edificios que tocan (lo
#   que queda de la manzana a sus lados son placitas) y se dibujan en tramos de 12 m (diag_geo, diag_mat) por encima de
#   las losas. Una máscara de manzanas (blk_tex, 1 texel ≈ 1 m, rasterizada en numpy al cambiar el plano) dice en cada
#   píxel si la avenida pasa sobre una manzana (aceras, bordillos, carriles, doble línea) o sobre otra calle: ahí es un
#   cruce de asfalto liso que se funde con la calle (sin marcas, que tapa las de la calle). Árboles en las aceras.
#   Las diagonales están en coordenadas virtuales: con Drift se mueven con la ciudad. Con 0 diagonales (por defecto) la
#   ciudad es la de antes.
#   (Organic / Radial, la deformación de toda la ciudad, se probó y se quitó: deformaba también los edificios.)

import math

comp = me.parent()

def setpar(o, name, val):
	p = getattr(o.par, name, None)
	if p is None:
		print('build10: AVISO, {} no tiene par {}'.format(o.path, name))
		return None
	try:
		p.val = val
	except Exception as e:
		print('build10: AVISO, {}.{} = {!r}: {}'.format(o.path, name, val, e))
	return p

def setexpr(o, name, expr):
	p = getattr(o.par, name, None)
	if p is None:
		print('build10: AVISO, {} no tiene par {}'.format(o.path, name))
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

def rep_(dat, a, b, done, n=1):
	t_ = dat.text
	if done in t_:
		return
	assert t_.count(a) == n, 'build10: en %s encuentro %d veces (espero %d): %r' % (dat.name, t_.count(a), n, a[:70])
	dat.text = t_.replace(a, b)

for need in ('util', 'park_mat', 'park_geo', 'park_tex', 'ground_mat', 'ground_mat_pixel', 'fill_mat_vertex', 'tree_tex'):
	assert comp.op(need) is not None, 'build10: falta %s (ejecutar antes build1 → build9)' % need
assert "'parks': parks}" in comp.op('util').text, 'build10: ejecutar antes build9'
assert 'vec2 WarpXZ' not in comp.op('fill_mat_vertex').text, \
	'build10: este COMP tiene la versión con Organic / Radial: rehacerlo desde el .tox (build7 → build10)'

# ---------------------------------------------------------------------------
# 1. Parámetros (página City, al final)
# ---------------------------------------------------------------------------
cp = [pg for pg in comp.customPages if pg.name == 'City'][0]

def fnum(name, label, default, lo, hi, cmax=False):
	p = getattr(comp.par, name, None)
	if p is None:
		p = cp.appendFloat(name, label=label)[0]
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

p = getattr(comp.par, 'Diagonals', None)
if p is None:
	p = cp.appendInt('Diagonals', label='Diagonal Avenues')[0]
	p.val = 0
p.default = 0
p.normMin, p.normMax = 0, 3
p.clampMin = p.clampMax = True
p.min, p.max = 0, 3
fnum('Diagonalangle', 'Diagonal Angle (deg)', 35.0, 0.0, 90.0, cmax=True)
fnum('Diagonalwidth', 'Diagonal Width (m)', 20.0, 8.0, 50.0)
for n_ in ('Diagonalangle', 'Diagonalwidth'):
	getattr(comp.par, n_).enableExpr = 'me.par.Diagonals > 0'

# ---------------------------------------------------------------------------
# 2. util: el corte de los edificios en el plano (build1) + sección de la fase 9
# ---------------------------------------------------------------------------
ut = comp.op('util')
rep_(ut, "		for k, vols in enumerate(content(ck, rk, vxp, vzp, bw, bd)):\n",
	"		for k, vols in enumerate(content(ck, rk, vxp, vzp, bw, bd)):\n"
	"			if globals().get('_diag_cut', lambda *a_: False)(P, vols, vxp, vzp, geo):   # fase 9: avenida diagonal\n"
	"				continue\n", "_diag_cut'")

MARK = '# ---- fase 9: avenidas diagonales ----'
UTIL10 = MARK + '''
DIAG_PARS = ('Diagonals', 'Diagonalangle', 'Diagonalwidth')
LAYOUT_PARS = tuple(n for n in LAYOUT_PARS if n not in DIAG_PARS) + DIAG_PARS


def _diag_lines(P, geo):
	"""Ejes de las avenidas en coordenadas virtuales: [(punto, dirección, medio ancho)]. 1: por el centro; 2: en X;
	3: + una paralela a la primera desplazada un tercio de la ciudad."""
	n = int(P['Diagonals'])
	if n <= 0:
		return []
	B, S, x0, z0, X, Z = geo
	hw = max(4.0, float(P['Diagonalwidth'])) * 0.5
	a = math.radians(float(P['Diagonalangle']))
	d0 = (math.cos(a), math.sin(a))
	out = [((0.0, 0.0), d0, hw)]
	if n >= 2:
		out.append(((0.0, 0.0), (-d0[0], d0[1]), hw))
	if n >= 3:
		off = 0.33 * max(X, Z)
		out.append(((-d0[1] * off, d0[0] * off), d0, hw))
	return out


def _diag_cut(P, vols, vxp, vzp, geo):
	"""True si algún volumen del edificio toca una avenida diagonal (el edificio no se construye)."""
	lines = _diag_lines(P, geo)
	if not lines:
		return False
	for v in vols:
		m = 1.5 + (0.21 * max(v[2], v[3]) if len(v) > 6 and v[6][0] == 5.0 else 0.0)   # Twisted: la caja girada
		xs = (vxp + v[0], vxp + v[0] + v[2])
		zs = (vzp + v[1], vzp + v[1] + v[3])
		for (p, d, hw) in lines:
			s = [(x - p[0]) * -d[1] + (z - p[1]) * d[0] for x in xs for z in zs]
			if min(s) < hw + m and max(s) > -(hw + m):
				return True
	return False


def diag_segs(comp):
	"""Tramos de 12 m de las avenidas en el plano: (x0, z0, x1, z1, ancho, recorrido al inicio)."""
	L = layout(comp)
	if L.get('_dgk') == L['key']:
		return L['_dg']
	P = _pars(comp)
	lines = _diag_lines(P, L['geo'])
	segs = []
	if lines:
		B, S, x0, z0, X, Z = L['geo']
		ox, oz, ax, az = drift_int(comp)
		step = B + S
		sx, sz = ox * step, oz * step
		wx0, wx1 = x0 + sx - S, x0 + X + sx + S + (step if ax else 0.0)
		wz0, wz1 = z0 + sz - S, z0 + Z + sz + S + (step if az else 0.0)
		for (p, d, hw) in lines:
			t0, t1 = -1e9, 1e9
			for (pc, dc, lo, hi) in ((p[0], d[0], wx0, wx1), (p[1], d[1], wz0, wz1)):
				if abs(dc) < 1e-9:
					if pc < lo or pc > hi:
						t0, t1 = 1.0, 0.0
					continue
				a_, b_ = (lo - pc) / dc, (hi - pc) / dc
				t0, t1 = max(t0, min(a_, b_)), min(t1, max(a_, b_))
			if t1 <= t0:
				continue
			t0 = math.floor(t0 / 12.0) * 12.0
			n = int(math.ceil((t1 - t0) / 12.0))
			for k in range(n):
				ta, tb = t0 + 12.0 * k, t0 + 12.0 * (k + 1)
				segs.append((p[0] + d[0] * ta - sx, p[1] + d[1] * ta - sz, p[0] + d[0] * tb - sx, p[1] + d[1] * tb - sz,
					2.0 * hw, ta))
	segs = segs[:8192]
	L['_dg'], L['_dgk'] = segs, L['key']
	return segs


def blk_mask(comp):
	"""Máscara de manzanas en el plano (1 = manzana, con sus chaflanes; 0 = calle), ≤ 1280 texels por eje (≈ 1 m),
	y su caja (x0, z0, ancho, fondo). Solo con diagonales: en otro caso, 4 × 4 vacía."""
	L = layout(comp)
	if L.get('_bmk') == L['key']:
		return L['_bm']
	B, S, x0, z0, X, Z = L['geo']
	if not diag_segs(comp):
		m, box = np.zeros((4, 4), dtype=np.float32), (x0, z0, 1.0, 1.0)
	else:
		ax, az = drift_int(comp)[2:]
		bx0, bz0 = x0 - S - 2.0, z0 - S - 2.0
		W_, H_ = X + 2 * S + 4.0 + (B + S if ax else 0.0), Z + 2 * S + 4.0 + (B + S if az else 0.0)
		nx, nz = int(min(1280, max(16, math.ceil(W_)))), int(min(1280, max(16, math.ceil(H_))))
		m = np.zeros((nz, nx), dtype=np.float32)
		fx, fz = nx / W_, nz / H_
		for (bx, bz, bw, bd, c) in L.get('blocks') or []:
			i0, i1 = max(0, int(math.floor((bx - bx0) * fx))), min(nx, int(math.ceil((bx + bw - bx0) * fx)))
			j0, j1 = max(0, int(math.floor((bz - bz0) * fz))), min(nz, int(math.ceil((bz + bd - bz0) * fz)))
			if i1 <= i0 or j1 <= j0:
				continue
			cx = bx0 + (np.arange(i0, i1) + 0.5) / fx
			cz = bz0 + (np.arange(j0, j1) + 0.5) / fz
			inside = ((cx >= bx) & (cx <= bx + bw))[None, :] & ((cz >= bz) & (cz <= bz + bd))[:, None]
			if c > 0.0:
				for (kx, kz) in ((bx, bz), (bx + bw, bz), (bx, bz + bd), (bx + bw, bz + bd)):
					inside &= (np.abs(cx - kx)[None, :] + np.abs(cz - kz)[:, None]) >= c
			m[j0:j1, i0:i1] = np.maximum(m[j0:j1, i0:i1], inside.astype(np.float32))
		box = (bx0, bz0, W_, H_)
	L['_bm'], L['_bmk'] = (m, box), L['key']
	return m, box


def blk_at(comp, x, z):
	"""¿Manzana en (x, z) del plano? (la misma máscara que lee diag_mat)"""
	m, (bx0, bz0, W_, H_) = blk_mask(comp)
	j = np.clip(((np.asarray(z) - bz0) / H_ * m.shape[0]).astype(int), 0, m.shape[0] - 1)
	i = np.clip(((np.asarray(x) - bx0) / W_ * m.shape[1]).astype(int), 0, m.shape[1] - 1)
	return m[j, i] > 0.5


def cook_diag(scriptOp):
	"""diag_tex: 2 filas por cada TEXW tramos: (x0, z0, x1, z1) y (ancho, recorrido, 0, 0)."""
	comp = scriptOp.parent()
	g = diag_segs(comp)
	n = max(1, len(g))
	rows = -(-n // TEXW)
	a = np.zeros((rows * 2, TEXW, 4), dtype=np.float32)
	for j, s in enumerate(g):
		r, c = (j // TEXW) * 2, j % TEXW
		a[r, c] = s[0:4]
		a[r + 1, c] = (s[4], s[5], 0.0, 0.0)
	scriptOp.copyNumpyArray(a)


def cook_blk(scriptOp):
	"""blk_tex: la máscara de manzanas (fila 0 = z más pequeño)."""
	m, box = blk_mask(scriptOp.parent())
	scriptOp.copyNumpyArray(np.repeat(m[:, :, None], 4, axis=2))


def cdata10(comp, d):
	d['ndiag'] = float(len(diag_segs(comp)))
	L = layout(comp)
	lines = _diag_lines(_pars(comp), L['geo'])                  # ejes en el plano del paso actual (la losa se recorta)
	ox, oz = drift_int(comp)[:2]
	B, S = L['geo'][0], L['geo'][1]
	d['dn'] = float(len(lines) if diag_segs(comp) else 0)
	d['dhw'] = float(lines[0][2]) if lines else 0.0
	for k in range(3):
		p, dd, hw = lines[k] if k < len(lines) else ((0.0, 0.0), (1.0, 0.0), 0.0)
		d.update({'dl%dx' % k: p[0] - ox * (B + S), 'dl%dz' % k: p[1] - oz * (B + S), 'dl%du' % k: dd[0], 'dl%dv' % k: dd[1]})
	m, box = blk_mask(comp)
	for k, v in enumerate(box):
		d['bk%d' % k] = float(v)


CDATA_HOOKS[:] = [f for f in CDATA_HOOKS if getattr(f, '__name__', '') != 'cdata10'] + [cdata10]

_trees_b9 = trees


def trees(comp):
	"""Árboles de build9 sin los que caen en una avenida + los de sus aceras (Street Detail Full), solo donde la
	avenida cruza una manzana (en los cruces con otras calles, no)."""
	L = layout(comp)
	key = (L['key'], comp.par.Streetdetail.eval(), float(comp.par.Treespacing.eval()), bool(comp.par.Median.eval()),
		drift_int(comp))
	c = _cache.get(comp.path + '#trees10')
	if c is not None and c['key'] == key:
		return c['t']
	t = _trees_b9(comp)
	P = _pars(comp)
	lines = _diag_lines(P, L['geo'])
	if lines and len(t):
		keep = np.ones(len(t), dtype=bool)
		for (p, d, hw) in lines:
			s = (t[:, 2] - p[0]) * -d[1] + (t[:, 3] - p[1]) * d[0]
			keep &= np.abs(s) > hw + 0.5
		t = t[keep]
	if lines and trees_on(comp):
		ox, oz = drift_int(comp)[:2]
		B, S = L['geo'][0], L['geo'][1]
		sx, sz = ox * (B + S), oz * (B + S)
		sp = max(float(comp.par.Treespacing.eval()), 4.0)
		extra = []
		for (a0x, a0z, a1x, a1z, w, ta) in diag_segs(comp):
			if w < 12.0:
				continue
			dx, dz = (a1x - a0x) / 12.0, (a1z - a0z) / 12.0
			for k in range(int(12.0 // sp) + 1):
				u = math.ceil(ta / sp) * sp - ta + k * sp
				if u >= 12.0:
					break
				for side in (-1.0, 1.0):
					o = side * (w * 0.5 - 1.2)
					px_, pz_ = a0x + dx * u - dz * o, a0z + dz * u + dx * o
					extra.append((px_, pz_, px_ + sx, pz_ + sz))
		if extra:
			e = np.array(extra, dtype=np.float32)
			keep = blk_at(comp, e[:, 0], e[:, 1])                      # sobre una manzana (acera), no en un cruce
			for (p, d, hw) in lines:                                   # ni en la calzada de otra avenida
				s = np.abs((e[:, 2] - p[0]) * -d[1] + (e[:, 3] - p[1]) * d[0])
				keep &= (s > hw + 0.5) | (np.abs(s - (hw - 1.2)) < 0.05)
			t = np.concatenate([t, e[keep]])[:8192]
	_cache[comp.path + '#trees10'] = {'key': key, 't': t}
	return t


_geos_b9 = geos


def geos(comp):
	g = _geos_b9(comp)
	if len(diag_segs(comp)):
		g += ' diag_geo'
	if 'tree_geo' not in g and len(trees(comp)):
		g += ' tree_geo'
	return g


_street_info_b9 = street_info


def street_info(comp):
	s = _street_info_b9(comp)
	n = int(comp.par.Diagonals.eval())
	if n:
		s += ' · %d diagonal avenue%s' % (n, '' if n == 1 else 's')
	return s
'''
t = ut.text
if MARK in t:                                              # solo su sección y en su sitio (#497)
	i_ = t.index(MARK)
	j_ = t.find(chr(10) + '# ---- fase ', i_ + len(MARK))
	ut.text = t[:i_] + UTIL10.rstrip() + chr(10) * 3 + (t[j_ + 1:] if j_ >= 0 else '')
else:
	ut.text = t.rstrip() + chr(10) * 3 + UTIL10

# ---------------------------------------------------------------------------
# 3. diag_tex + blk_tex + diag_mat + diag_geo
# ---------------------------------------------------------------------------
END5 = '// ---- fin VolBox (fase 5) ----\n'
fv = comp.op('fill_mat_vertex').text
COMMON = fv[fv.index('uniform sampler2D sVol;'):fv.index(END5) + len(END5)]
gp = comp.op('ground_mat_pixel').text
i_ = gp.index('uniform sampler2D sShadow;')
SHADOW = gp[i_:gp.index('void main()', i_)]
assert 'ShadowApply' in SHADOW

DIAG_V = """// diag_mat (vertex): una instancia = un tramo de 12 m de avenida diagonal; coordenadas a lo largo y de través (m)
uniform sampler2D sDiag;
uniform vec4 uDiag;     // x = nº de tramos
out vec2 vL;
out vec2 vP;            // posición en el plano sin Drift (la de la máscara de manzanas)
out vec3 vW;
flat out float vWd;
""" + COMMON + """
void main()
{
	int i = TDInstanceID();
	vL = vec2(0.0);
	vP = vec2(0.0);
	vW = vec3(0.0);
	vWd = 0.0;
	if (i >= int(uDiag.x + 0.5))
	{
		gl_Position = vec4(2.0, 2.0, 2.0, 1.0);
		return;
	}
	ivec2 t = ivec2(i % TEXW, (i / TEXW) * 2);
	vec4 a = texelFetch(sDiag, t, 0);
	vec4 b = texelFetch(sDiag, t + ivec2(0, 1), 0);
	vec3 q = TDPos() + 0.5;
	vec2 dir = a.zw - a.xy;
	float len = max(length(dir), 1e-3);
	vec2 d = dir / len, n = vec2(-d.y, d.x);
	vec2 pp = a.xy + d * (q.x * len) + n * ((q.y - 0.5) * b.x);
	vP = pp;
	pp += DriftShift();
	vec3 p = vec3(pp.x, uCity.z + 0.04, pp.y);
	vL = vec2(b.y + q.x * len, q.y * b.x);
	vWd = b.x;
	vW = p;
	gl_Position = uTDMats[TDCameraIndex()].proj * (uTDMats[TDCameraIndex()].cam * vec4(p, 1.0));
}
"""

DIAG_P = """// diag_mat (pixel): avenida diagonal. Sobre una manzana: aceras, bordillos, carriles discontinuos y doble línea en el
// centro; sobre otra calle (máscara de manzanas = 0): cruce de asfalto liso (o transparente sin Ground Fill), que se
// funde con la calle. Sombras; premultiplicado
uniform sampler2D sBlk;
uniform vec4 uBlk;      // caja de la máscara: x0, z0, ancho, fondo (m)
uniform vec4 uGFill;
uniform vec4 uMark;
uniform vec4 uPaper;
uniform vec4 uLight;
uniform vec4 uStyle;
uniform vec4 uNWall;
in vec2 vL;
in vec2 vP;
in vec3 vW;
flat in float vWd;
out vec4 fragColor;
""" + SHADOW + """
float LineAt(float x, float w, float px) { return clamp(w * 0.5 / px - abs(x) / px + 0.5, 0.0, 1.0); }
void main()
{
	TDCheckDiscard();
	float px = max(fwidth(vL.x), fwidth(vL.y));
	float W = vWd, u = vL.x, v = vL.y;
	float blk = clamp((texture(sBlk, (vP - uBlk.xy) / uBlk.zw).r - 0.5) * 2.0 + 0.5, 0.0, 1.0);   // 1 manzana, 0 calle
	float side = W < 12.0 ? 1.4 : 2.4;
	float walk = (1.0 - clamp((v - side) / px + 0.5, 0.0, 1.0) * clamp((W - side - v) / px + 0.5, 0.0, 1.0)) * blk;
	bool hasG = uGFill.a > 0.01;
	vec3 asph = hasG ? uGFill.rgb : uPaper.rgb;
	vec3 walkc = uStyle.x > 3.5 ? uNWall.rgb * 0.7 : uPaper.rgb;      // Night: acera oscura, como las losas
	vec3 col = mix(asph, walkc, walk);
	float alpha = hasG ? 1.0 : walk;                                 // sin Ground Fill, como las calles: solo aceras y marcas
	float ink = max(LineAt(v - side, 0.12, px), LineAt(v - (W - side), 0.12, px));
	ink = max(ink, max(LineAt(v, 0.1, px), LineAt(v - W, 0.1, px)));
	float hv = W * 0.5;
	ink = max(ink, max(LineAt(v - hv - 0.22, 0.1, px), LineAt(v - hv + 0.22, 0.1, px)));
	float lane = hv - side - 0.4;
	float nl = max(1.0, floor(lane / 3.4));
	float lw = lane / nl;
	float m = (abs(v - hv) - 0.4) / lw;
	float fm = (fract(m + 0.5) - 0.5) * lw;
	ink = max(ink, LineAt(fm, 0.1, px) * step(fract(u / 6.0), 0.55) * step(0.5, m) * step(m, nl - 0.5));
	ink *= blk;                                                      // en el cruce, sin marcas
	vec4 o = vec4(col * uPaper.a * alpha, uPaper.a * alpha);
	if (uShadow.x > 0.5)
		o = ShadowApply(o, ShadowLit(vW, normalize(uLight.xyz).y), vec4(uMark.rgb, 1.0));
	float a = ink * uMark.a;
	o = vec4(uMark.rgb * a, a) + o * (1.0 - a);
	if (o.a < 0.002)
		discard;
	fragColor = TDOutputSwizzle(o);
}
"""

def cb_text(name, fn):
	return """# %s (los calcula util)
def onSetupParameters(scriptOp):
	return


def onPulse(par):
	return


def onCook(scriptOp):
	op('util').module.%s(scriptOp)
	return
""" % (name, fn)

def copy_of(src_name, name, x, y):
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

def shader(name, text, x, y):
	d = make(textDAT, name, x, y)
	d.par.language = 'glsl'
	d.text = text
	return d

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

def exprs_of(m, uname):
	for i in range(m.seq.vec.numBlocks):
		if getattr(m.par, 'vec%dname' % i).eval() == uname:
			return tuple(getattr(m.par, 'vec%dvalue%s' % (i, c)).expr or None for c in 'xyzw')
	raise AssertionError('build10: %s no tiene %s' % (m.name, uname))

D = "op('cdata')['%s']"
pt0 = comp.op('park_tex')
for (tname, sname, fn, dy) in (('diag_tex', 'diag_script', 'cook_diag', 150), ('blk_tex', 'blk_script', 'cook_blk', 300)):
	st = copy_of('vol_tex', tname, pt0.nodeX, pt0.nodeY - dy)
	cb = make(textDAT, sname, pt0.nodeX - 175, pt0.nodeY - dy)
	cb.par.language = 'python'
	cb.text = cb_text(tname, fn)
	setpar(st, 'callbacks', sname)
	for d_ in list(st.docked):
		if d_ is not cb:
			d_.destroy()

pm0 = comp.op('park_mat')
dm = copy_of('park_mat', 'diag_mat', pm0.nodeX, pm0.nodeY - 450)
dv = shader('diag_mat_vertex', DIAG_V, dm.nodeX, dm.nodeY + 150)
dp = shader('diag_mat_pixel', DIAG_P, dm.nodeX + 175, dm.nodeY + 150)
setpar(dm, 'vdat', dv.name)
setpar(dm, 'pdat', dp.name)
set_sampler(dm, 'sDiag', 'diag_tex')
set_sampler(dm, 'sBlk', 'blk_tex')
gm = comp.op('ground_mat')
set_uniforms(dm, [('uDiag', (D % 'ndiag',)), ('uBlk', tuple(D % ('bk%d' % k) for k in range(4))),
	('uGFill', exprs_of(gm, 'uGFill')), ('uMark', exprs_of(gm, 'uMark'))])

# la losa de la manzana no pasa por debajo de la avenida (se ve con Ground Fill Off: la calzada es transparente)
fpx = comp.op('fill_mat_pixel')
DIAG_U = ('out vec4 fragColor;\n'
	'uniform vec4 uDiagN;   // fase 9: x = nº de avenidas diagonales, y = medio ancho\n'
	'uniform vec4 uDL0;     // eje de cada avenida en el plano del paso actual: punto (x, z) y dirección\n'
	'uniform vec4 uDL1;\nuniform vec4 uDL2;\nuniform vec4 uDrift;\nuniform vec4 uDriftE;\n')
rep_(fpx, 'out vec4 fragColor;\n', DIAG_U, 'uniform vec4 uDiagN;')
DIAG_CUT = ('	TDCheckDiscard();\n'
	'	if (vInfo.z > 0.5 && vInfo.z < 1.5 && uDiagN.x > 0.5)      // fase 9: losa recortada por las avenidas diagonales\n'
	'	{\n'
	'		vec2 q = vW.xz + uDrift.xy * uDriftE.x;\n'
	'		for (int k = 0; k < 3; k++)\n'
	'		{\n'
	'			vec4 L = k == 0 ? uDL0 : k == 1 ? uDL1 : uDL2;\n'
	'			if (float(k) < uDiagN.x && abs(dot(q - L.xy, vec2(-L.w, L.z))) < uDiagN.y)\n'
	'				discard;\n'
	'		}\n'
	'	}\n'
	'	// ---- derivadas, fuera de ramas ----\n')
rep_(fpx, '	TDCheckDiscard();\n	// ---- derivadas, fuera de ramas ----\n', DIAG_CUT, 'losa recortada por las avenidas')
set_uniforms(comp.op('fill_mat'), [('uDiagN', (D % 'dn', D % 'dhw'))] +
	[('uDL%d' % k, tuple(D % ('dl%d%s' % (k, c_)) for c_ in 'xzuv')) for k in range(3)])

pg0 = comp.op('park_geo')
dg = copy_of('park_geo', 'diag_geo', pg0.nodeX, pg0.nodeY - 450)
setpar(dg, 'material', 'diag_mat')
setexpr(dg, 'numinstances', "max(1, int(op('cdata')['ndiag']))")

comp.op('vol_tex').cook(force=True)
comp.op('diag_tex').cook(force=True)
comp.op('blk_tex').cook(force=True)
comp.op('tree_tex').cook(force=True)
comp.op('cdata').cook(force=True)
comp.clearScriptErrors(recurse=True)
print('build10: hecho', len(comp.op('util').module.diag_segs(comp)), 'tramos de diagonal')
