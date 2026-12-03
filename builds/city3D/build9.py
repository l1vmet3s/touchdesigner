# city3D — build9: parques y plazas (1.1, fase 8). Ejecutar DENTRO del COMP DESPUÉS de build1 → build5 → build7 → build8
# (re-ejecutar build1 o build5 obliga a re-ejecutar build7 → build9). Idempotente; conserva el panel.
#
#   Una manzana puede ser Park o Plaza (Chance cada una, Placement Anywhere / Center / Edges): no lleva edificios y su
#   losa se tapa con una capa propia (park_geo: un quad por manzana, park_mat con profundidad) que dibuja en el shader:
#     Park: césped, caminos (5 trazados: cruz, diagonales, diagonales + anillo, paseo perimetral + eje, sinuoso) y a
#           veces un estanque; árboles en bosquecillos fuera de caminos y agua.
#     Plaza: pavimento con dibujo (rejilla, diagonal, anillos), a veces una fuente en el centro y árboles en hileras.
#   La decisión y la forma salen de la clave de la manzana (como su contenido): con Drift una manzana es la misma.
#   Los árboles de parques y plazas se suman a los de la calle (tree_tex) y salen aunque Street Detail no sea Full.
#   Con las dos Chances a 0 (por defecto) la ciudad es la de antes.

comp = me.parent()

def setpar(o, name, val):
	p = getattr(o.par, name, None)
	if p is None:
		print('build9: AVISO, {} no tiene par {}'.format(o.path, name))
		return None
	try:
		p.val = val
	except Exception as e:
		print('build9: AVISO, {}.{} = {!r}: {}'.format(o.path, name, val, e))
	return p

def setexpr(o, name, expr):
	p = getattr(o.par, name, None)
	if p is None:
		print('build9: AVISO, {} no tiene par {}'.format(o.path, name))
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
	assert t_.count(a) == 1, 'build9: no encuentro en %s: %r' % (dat.name, a[:70])
	dat.text = t_.replace(a, b)

for need in ('util', 'street_mat', 'street_geo', 'ground_mat', 'fill_mat', 'tree_tex', 'shape_tex'):
	assert comp.op(need) is not None, 'build9: falta %s (ejecutar antes build1 → build5 → build7)' % need
assert "'shp': shp" in comp.op('util').text, 'build9: ejecutar antes build7'

# ---------------------------------------------------------------------------
# 1. Parámetros: página Parks (se crea si falta; los pars se crean o se actualizan, #342)
# ---------------------------------------------------------------------------
pg = [x for x in comp.customPages if x.name == 'Parks']
pg = pg[0] if pg else comp.appendCustomPage('Parks')

def fnum(name, label, default, lo, hi, cmax=False):
	p = getattr(comp.par, name, None)
	if p is None:
		p = pg.appendFloat(name, label=label)[0]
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

def color(name, label, rgb):
	p = getattr(comp.par, name + 'r', None)
	if p is None:
		t = pg.appendRGB(name, label=label)
		for q, v in zip(t, rgb):
			q.val = v
	t = getattr(comp.par, name + 'r').tuplet
	t[0].label = label
	for q, v in zip(t, rgb):
		q.default = v

fnum('Parkchance', 'Park Chance (blocks)', 0.0, 0.0, 1.0, cmax=True)
fnum('Plazachance', 'Plaza Chance (blocks)', 0.0, 0.0, 1.0, cmax=True)
p = getattr(comp.par, 'Parkplace', None)
if p is None:
	p = pg.appendMenu('Parkplace', label='Placement')[0]
	p.val = 'anywhere'
p.menuNames = ['anywhere', 'center', 'edges']
p.menuLabels = ['Anywhere', 'Center', 'Edges']
p.default = 'anywhere'
fnum('Parktrees', 'Park Trees (density)', 0.6, 0.0, 1.0, cmax=True)
fnum('Pondchance', 'Pond Chance (parks)', 0.5, 0.0, 1.0, cmax=True)
fnum('Fountainchance', 'Fountain Chance (plazas)', 0.7, 0.0, 1.0, cmax=True)
fnum('Pathwidth', 'Path Width (m)', 2.5, 0.5, 6.0)
color('Lawncolor', 'Lawn Color', (0.66, 0.8, 0.52))
color('Pathcolor', 'Path Color', (0.94, 0.91, 0.83))
color('Watercolor', 'Water Color', (0.56, 0.78, 0.9))
color('Pavecolor', 'Paving Color', (0.9, 0.88, 0.84))
pg.sort('Parkchance', 'Plazachance', 'Parkplace', 'Parktrees', 'Pondchance', 'Fountainchance', 'Pathwidth',
	'Lawncolor', 'Pathcolor', 'Watercolor', 'Pavecolor')
ORDER = ['City', 'Buildings', 'Facades', 'Roofs', 'Parks', 'Streets', 'Look', 'Colors', 'Night', 'Motion', 'Drift', 'Map',
	'Shadows', 'Camera', 'Time', 'Audio', 'Modulate', 'Output', 'About']
have = [x.name for x in comp.customPages]
try:
	comp.sortCustomPages(*([n for n in ORDER if n in have] + [n for n in have if n not in ORDER]))
except Exception as e:
	print('build9: AVISO, no pude ordenar páginas:', e)

# ---------------------------------------------------------------------------
# 2. util: parche del plano (build1: manzanas que son parque o plaza) + sección de la fase 8
# ---------------------------------------------------------------------------
ut = comp.op('util')
rep_(ut, "	shp = []                                                # fase 7: forma de cada volumen (o None)\n",
	"	shp = []                                                # fase 7: forma de cada volumen (o None)\n"
	"	parks = []                                              # fase 8: manzanas que son parque o plaza\n", "	parks = []")
rep_(ut, "		sch.append((c, c, c, c))\n",
	"		sch.append((c, c, c, c))\n"
	"		_pk = globals().get('_park_kind', lambda *a_: 0)(P, rk, vxp, vzp, bw, bd, geo)   # fase 8: sin edificios\n"
	"		if _pk:\n			parks.append((bxp, bzp, bw, bd, _pk, rk, vxp, vzp, c))\n			continue\n", "_park_kind'")
rep_(ut, "'blocks': blocks, 'shp': shp}", "'blocks': blocks, 'shp': shp, 'parks': parks}", "'parks': parks}")

MARK = '# ---- fase 8: parques y plazas ----'
UTIL9 = MARK + '''
PARK_PARS = ('Parkchance', 'Plazachance', 'Parkplace', 'Parktrees', 'Pondchance', 'Fountainchance', 'Pathwidth')
LAYOUT_PARS = tuple(n for n in LAYOUT_PARS if n not in PARK_PARS) + PARK_PARS


def _park_kind(P, rk, vxp, vzp, bw, bd, geo):
	"""0 = manzana normal, 1 = parque, 2 = plaza. Sale de la clave de la manzana y de su posición virtual (Placement)."""
	pc, qc = max(0.0, P['Parkchance']), max(0.0, P['Plazachance'])
	if (pc <= 0.0 and qc <= 0.0) or min(bw, bd) < 14.0:
		return 0
	B, S, x0, z0, X, Z = geo
	r = min(1.0, math.hypot((vxp + bw * 0.5) / max(X * 0.5, 1e-3), (vzp + bd * 0.5) / max(Z * 0.5, 1e-3)) / 1.2)
	pl = P['Parkplace']
	w = 1.0 if pl == 'anywhere' else (2.0 * (1.0 - r) if pl == 'center' else 2.0 * r)
	u = random.Random(int(rk) * 13 + 7).random()
	if u < pc * w:
		return 1
	if u < (pc + qc) * w:
		return 2
	return 0


def _path_d(px, pz, hx, hz, st):
	"""Distancia (m) al eje del camino más cercano: la misma función que park_mat (PathD)."""
	if st == 0:
		return min(abs(px), abs(pz))
	if st in (1, 2):
		L = math.hypot(hx, hz)
		d = min(abs(px * hz - pz * hx), abs(px * hz + pz * hx)) / L
		if st == 2:
			d = min(d, abs(math.hypot(px, pz) - 0.55 * min(hx, hz)))
		return d
	if st == 3:
		m = 2.5 + P_PATHW[0]
		qx, qz = abs(px) - (hx - m), abs(pz) - (hz - m)
		box = math.hypot(max(qx, 0.0), max(qz, 0.0)) + min(max(qx, qz), 0.0)
		ax = abs(pz) if hx >= hz else abs(px)
		al = (abs(px) - (hx - m)) if hx >= hz else (abs(pz) - (hz - m))
		return min(abs(box), max(ax, al))
	if hx < hz:                                                  # sinuoso a lo largo del lado largo
		px, pz, hx, hz = pz, px, hz, hx
	A, k = 0.3 * hz, 3.14159265 * 1.5 / max(hx, 1e-3)
	return abs(pz - A * math.sin(k * px)) / math.sqrt(1.0 + (A * k * math.cos(k * px)) ** 2)


P_PATHW = [2.5]


def _park_info(P, rk, bw, bd, c, kind, sp):
	"""(estilo, semilla, estanque (cx, cz, rx, rz), fuente r, dibujo, árboles [(u, v)]) en metros desde la esquina."""
	rng = random.Random(int(rk) * 7 + 991)
	seed = float(rng.randrange(1, 60000))
	hx, hz = bw * 0.5, bd * 0.5
	pw = max(0.5, P['Pathwidth'])
	P_PATHW[0] = pw
	st, pond, fr, pat = 0, (0.0, 0.0, 0.0, 0.0), 0.0, 0
	if kind == 1:
		st = rng.randrange(5)
		if rng.random() < P['Pondchance'] and min(bw, bd) >= 22.0:
			pond = (rng.uniform(0.3, 0.7) * bw, rng.uniform(0.3, 0.7) * bd, rng.uniform(0.12, 0.2) * bw, rng.uniform(0.1, 0.17) * bd)
	else:
		pat = rng.randrange(3)
		if rng.random() < P['Fountainchance']:
			fr = min(bw, bd) * rng.uniform(0.11, 0.17)
	dens = max(0.0, P['Parktrees'])
	pts = []

	def free(u, v, m):
		if c > 0.0:                                              # chaflán de la manzana
			for (kx, kz) in ((0.0, 0.0), (bw, 0.0), (0.0, bd), (bw, bd)):
				if abs(u - kx) + abs(v - kz) < c + m:
					return False
		return True

	if dens > 0.0 and kind == 1:
		step = max(sp * 0.5, 4.0)
		cl = [(rng.uniform(0.0, bw), rng.uniform(0.0, bd), rng.uniform(0.18, 0.4) * min(bw, bd)) for _ in range(3)]
		u = 2.5
		while u < bw - 2.5:
			v = 2.5
			while v < bd - 2.5:
				uu = u + rng.uniform(-0.35, 0.35) * step
				vv = v + rng.uniform(-0.35, 0.35) * step
				f = max(math.exp(-((uu - a) ** 2 + (vv - b) ** 2) / (r * r)) for (a, b, r) in cl)
				ok = rng.random() < dens * (0.2 + 0.9 * f)
				if ok and _path_d(uu - hx, vv - hz, hx, hz, st) > pw * 0.5 + 1.6 and free(uu, vv, 1.5):
					if pond[2] <= 0.0 or ((uu - pond[0]) / (pond[2] + 2.0)) ** 2 + ((vv - pond[1]) / (pond[3] + 2.0)) ** 2 > 1.0:
						pts.append((uu, vv))
				v += step
			u += step
	elif dens > 0.0:
		off = 2.5
		for (u0, v0, u1, v1) in ((off, off, bw - off, off), (off, bd - off, bw - off, bd - off), (off, off, off, bd - off),
				(bw - off, off, bw - off, bd - off)):
			L = math.hypot(u1 - u0, v1 - v0)
			n = max(1, int(L / max(sp, 4.0)))
			for k in range(n + 1):
				t = k / float(n)
				uu, vv = u0 + (u1 - u0) * t, v0 + (v1 - v0) * t
				if rng.random() < dens and free(uu, vv, 1.5) and (fr <= 0.0 or math.hypot(uu - hx, vv - hz) > fr + 3.0):
					pts.append((uu, vv))
		pts = list(dict.fromkeys((round(a, 2), round(b, 2)) for a, b in pts))
	return (float(st), seed, pond, fr, float(pat), pts)


def park_list(comp):
	"""[(x, z, w, d, tipo, estilo, semilla, chaflán, estanque, fuente, dibujo, árboles, vx, vz)] de las manzanas libres."""
	L = layout(comp)
	if L.get('_pkk') == L['key']:
		return L['_pkl']
	P = _pars(comp)
	sp = max(float(comp.par.Treespacing.eval()), 2.0)
	pk = (sp,) + tuple(P[n] for n in PARK_PARS)
	pc = _cache.get(comp.path + '#parkb')                   # por manzana virtual: con Drift solo se calculan las nuevas
	if pc is None or pc['key'] != pk or len(pc['b']) > 4000:
		pc = {'key': pk, 'b': {}}
		_cache[comp.path + '#parkb'] = pc
	out = []
	for (bx, bz, bw, bd, kind, rk, vx, vz, c) in L.get('parks') or []:
		ck = (int(rk), round(bw, 3), round(bd, 3), round(c, 3), kind)
		inf = pc['b'].get(ck)
		if inf is None:
			inf = _park_info(P, rk, bw, bd, c, kind, sp)
			pc['b'][ck] = inf
		st, seed, pond, fr, pat, pts = inf
		out.append((bx, bz, bw, bd, float(kind), st, seed, c, pond, fr, pat, pts, vx, vz))
	L['_pkl'], L['_pkk'] = out, L['key']
	return out


def cook_parks(scriptOp):
	"""park_tex: 4 filas por cada TEXW manzanas: (x, z, ancho, fondo), (tipo, estilo, semilla, chaflán),
	(estanque cx, cz, rx, rz) y (fuente r, dibujo, 0, 0)."""
	comp = scriptOp.parent()
	pl = park_list(comp)
	n = max(1, len(pl))
	rows = -(-n // TEXW)
	a = np.zeros((rows * 4, TEXW, 4), dtype=np.float32)
	for j, q in enumerate(pl):
		r, c = (j // TEXW) * 4, j % TEXW
		a[r, c] = q[0:4]
		a[r + 1, c] = (q[4], q[5], q[6], q[7])
		a[r + 2, c] = q[8]
		a[r + 3, c] = (q[9], q[10], 0.0, 0.0)
	scriptOp.copyNumpyArray(a)


def cdata9(comp, d):
	d['npark'] = float(len(park_list(comp)))


CDATA_HOOKS[:] = [f for f in CDATA_HOOKS if getattr(f, '__name__', '') != 'cdata9'] + [cdata9]

_trees_b5 = trees


def trees(comp):
	"""Árboles de la calle (build5, si Street Detail = Full) + los de parques y plazas."""
	L = layout(comp)
	key = (L['key'], comp.par.Streetdetail.eval(), float(comp.par.Treespacing.eval()), bool(comp.par.Median.eval()))
	c = _cache.get(comp.path + '#trees9')
	if c is not None and c['key'] == key:
		return c['t']
	t = _trees_b5(comp) if trees_on(comp) else np.zeros((0, 4), dtype=np.float32)
	extra = []
	for q in park_list(comp):
		for (u, v) in q[11]:
			extra.append((q[0] + u, q[1] + v, q[12] + u, q[13] + v))
	if extra:
		t = np.concatenate([t, np.array(extra, dtype=np.float32)])[:8192]
	_cache[comp.path + '#trees9'] = {'key': key, 't': t}
	return t


def tree_count(comp):
	return len(trees(comp))


_geos_b7 = geos


def geos(comp):
	g = _geos_b7(comp)
	if len(park_list(comp)):
		g += ' park_geo'
	if 'tree_geo' not in g and len(trees(comp)):
		g += ' tree_geo'
	return g


_street_info_b5 = street_info


def street_info(comp):
	pl = park_list(comp)
	s = _street_info_b5(comp)
	if pl:
		npk = sum(1 for q in pl if q[4] < 1.5)
		s += ' · %d parks · %d plazas' % (npk, len(pl) - npk)
	return s
'''
t = ut.text
if MARK in t:                                              # solo su sección y en su sitio (#497)
	i_ = t.index(MARK)
	j_ = t.find(chr(10) + '# ---- fase ', i_ + len(MARK))
	ut.text = t[:i_] + UTIL9.rstrip() + chr(10) * 3 + (t[j_ + 1:] if j_ >= 0 else '')
else:
	ut.text = t.rstrip() + chr(10) * 3 + UTIL9

# ---------------------------------------------------------------------------
# 3. Shaders de park_mat
# ---------------------------------------------------------------------------
fv = comp.op('fill_mat_vertex').text
END5 = '// ---- fin VolBox (fase 5) ----'
COMMON = fv[fv.index('uniform sampler2D sVol;'):fv.index(END5) + len(END5)] + '\n'
gp = comp.op('ground_mat_pixel').text
SHADOW = gp[gp.index('uniform sampler2D sShadow;'):gp.index('void main()')]
fp_ = comp.op('fill_mat_pixel').text
i_ = fp_.index('// trama de impresión en px de pantalla')
SCREEN = fp_[i_:fp_.index('\n}\n', i_) + 3]

PARK_V = """// park_mat (vertex): una instancia = una manzana que es parque o plaza; coordenadas locales en metros
uniform sampler2D sPark;
uniform vec4 uPark;     // x = nº de manzanas, y = Path Width (m), z = ancho de línea (px)
out vec2 vL;
out vec3 vW;
flat out vec4 vA;       // ancho, fondo, tipo (1 parque, 2 plaza), estilo de caminos
flat out vec4 vB;       // semilla, chaflán, dibujo del pavimento, radio de la fuente
flat out vec4 vPond;    // estanque: centro (m desde la esquina) y radios (0 = sin estanque)
""" + COMMON + """
void main()
{
	int i = TDInstanceID();
	vL = vec2(0.0);
	vW = vec3(0.0);
	vA = vec4(0.0);
	vB = vec4(0.0);
	vPond = vec4(0.0);
	if (i >= int(uPark.x + 0.5))
	{
		gl_Position = vec4(2.0, 2.0, 2.0, 1.0);
		return;
	}
	ivec2 t = ivec2(i % TEXW, (i / TEXW) * 4);
	vec4 a = texelFetch(sPark, t, 0);
	vec4 b = texelFetch(sPark, t + ivec2(0, 1), 0);
	vec4 c = texelFetch(sPark, t + ivec2(0, 2), 0);
	vec4 d = texelFetch(sPark, t + ivec2(0, 3), 0);
	vec3 q = TDPos() + 0.5;
	vec2 ctr = a.xy + 0.5 * a.zw;
	float k = DriftFade(ctr);                                // la manzana que entra o sale con Drift (como su losa)
	vec2 lp = vec2(q.x * a.z, q.y * a.w);
	vec2 wp = ctr + (lp - 0.5 * a.zw) * k + DriftShift();
	vec3 p = vec3(wp.x, uCity.z + 0.03, wp.y);
	vL = lp;
	vW = p;
	vA = vec4(a.z, a.w, b.x, b.y);
	vB = vec4(b.z, b.w, d.y, d.x);
	vPond = c;
	gl_Position = uTDMats[TDCameraIndex()].proj * (uTDMats[TDCameraIndex()].cam * vec4(p, 1.0));
}
"""

PARK_P = """// park_mat (pixel): parque (césped, caminos, estanque) o plaza (pavimento con dibujo, fuente) según el estilo;
// contornos en px; sombras; premultiplicado
uniform vec4 uPark;
uniform vec4 uStyle;
uniform vec4 uPaper;
uniform vec4 uLineCol;
uniform vec4 uScreen;
uniform vec4 uNWall;
uniform vec4 uNWarm;
uniform vec4 uLight;
uniform vec4 uLawn;
uniform vec4 uPathC;
uniform vec4 uWater;
uniform vec4 uPave;
in vec2 vL;
in vec3 vW;
flat in vec4 vA;
flat in vec4 vB;
flat in vec4 vPond;
out vec4 fragColor;
""" + SHADOW + SCREEN + """
float SdBox(vec2 p, vec2 h) { vec2 q = abs(p) - h; return length(max(q, 0.0)) + min(max(q.x, q.y), 0.0); }
// distancia (m) al eje del camino más cercano (la misma que util._path_d, que aparta los árboles)
float PathD(vec2 p, vec2 h, int s)
{
	if (s == 0)
		return min(abs(p.x), abs(p.y));
	if (s == 1 || s == 2)
	{
		float L = length(h);
		float d = min(abs(p.x * h.y - p.y * h.x), abs(p.x * h.y + p.y * h.x)) / L;
		if (s == 2)
			d = min(d, abs(length(p) - 0.55 * min(h.x, h.y)));
		return d;
	}
	if (s == 3)
	{
		float m = 2.5 + uPark.y;
		float box = SdBox(p, h - vec2(m));
		float ax = h.x >= h.y ? abs(p.y) : abs(p.x);
		float al = h.x >= h.y ? abs(p.x) - (h.x - m) : abs(p.y) - (h.y - m);
		return min(abs(box), max(ax, al));
	}
	if (h.x < h.y)
	{
		p = p.yx;
		h = h.yx;
	}
	float A = 0.3 * h.y, k = 3.14159265 * 1.5 / max(h.x, 1e-3);
	return abs(p.y - A * sin(k * p.x)) / sqrt(1.0 + pow(A * k * cos(k * p.x), 2.0));
}
void main()
{
	TDCheckDiscard();
	float pxm = max(fwidth(vL.x), fwidth(vL.y));
	vec2 h = vA.xy * 0.5;
	vec2 p = vL - h;
	float lw = max(uPark.z, 0.5);
	// chaflán de la manzana
	float c = vB.y;
	float inside = c > 0.0 ? clamp(0.5 - (abs(p.x) + abs(p.y) - (h.x + h.y - c)) * 0.70711 / pxm, 0.0, 1.0) : 1.0;
	if (inside <= 0.0)
		discard;
	int st = int(uStyle.x + 0.5);
	bool park = vA.z < 1.5;
	float ink = 0.0;
	float pathC = 0.0, waterC = 0.0, featC = 0.0;            // coberturas: camino / agua / bordillo de la fuente
	float stip = 0.0;                                        // punteado del césped (Line / Screen)
	if (park)
	{
		float dp = PathD(p, h, int(vA.w + 0.5)) - uPark.y * 0.5;
		pathC = clamp(0.5 - dp / pxm, 0.0, 1.0);
		ink = clamp(lw * 0.5 + 0.5 - abs(dp) / pxm, 0.0, 1.0) * 0.7;
		if (vPond.z > 0.0)
		{
			vec2 q = (vL - vPond.xy) / vPond.zw;
			float dw = (length(q) - 1.0) * min(vPond.z, vPond.w);
			waterC = clamp(0.5 - dw / pxm, 0.0, 1.0);
			ink = max(ink * (1.0 - waterC), clamp(lw * 0.5 + 0.5 - abs(dw) / pxm, 0.0, 1.0));
		}
		vec2 g = fract(gl_FragCoord.xy / 7.0 + vec2(0.0, 0.5) * step(0.5, fract(gl_FragCoord.x / 14.0))) - 0.5;
		stip = clamp(1.2 - length(g) * 7.0, 0.0, 1.0) * (1.0 - pathC) * (1.0 - waterC);
	}
	else
	{
		int pat = int(vB.z + 0.5);
		float q = pat == 0 ? min(abs(fract(p.x / 3.0 + 0.5) - 0.5), abs(fract(p.y / 3.0 + 0.5) - 0.5)) * 3.0
			: pat == 1 ? min(abs(fract((p.x + p.y) / 4.24 + 0.5) - 0.5), abs(fract((p.x - p.y) / 4.24 + 0.5) - 0.5)) * 3.0
			: abs(fract(length(p) / 3.0 + 0.5) - 0.5) * 3.0;
		ink = clamp(lw * 0.35 + 0.5 - q / pxm, 0.0, 1.0) * 0.3 * smoothstep(1.0, 3.0, 1.5 / pxm);
		float r = vB.w;
		if (r > 0.0)
		{
			float dr = length(p) - r;
			float dwt = length(p) - (r - 0.7);
			featC = clamp(0.5 - dr / pxm, 0.0, 1.0) * (1.0 - clamp(0.5 - dwt / pxm, 0.0, 1.0));
			waterC = clamp(0.5 - dwt / pxm, 0.0, 1.0);
			float dj = length(p) - r * 0.18;
			waterC *= 1.0 - clamp(0.5 - dj / pxm, 0.0, 1.0);
			featC = max(featC, clamp(0.5 - dj / pxm, 0.0, 1.0));
			float lf = max(clamp(lw * 0.5 + 0.5 - abs(dr) / pxm, 0.0, 1.0), max(clamp(lw * 0.5 + 0.5 - abs(dwt) / pxm, 0.0, 1.0),
				clamp(lw * 0.5 + 0.5 - abs(dj) / pxm, 0.0, 1.0)));
			ink = max(ink * (1.0 - featC - waterC), lf);
		}
	}
	vec3 base = park ? uLawn.rgb : uPave.rgb;
	vec3 pathc = uPathC.rgb, water = uWater.rgb, feat = uPaper.rgb;
	vec3 col;
	if (st == 4)                                             // Night: suelo oscuro, el agua aún más
	{
		col = mix(uNWall.rgb * (park ? 0.45 : 0.7), uNWall.rgb * 0.85, pathC);
		col = mix(col, uNWall.rgb * 0.95, featC);
		col = mix(col, uNWall.rgb * 0.22, waterC);
		// farolas: en una rejilla (9 m en el parque, 15 m en la plaza), las que caen sobre un camino o fuera de la fuente
		float gs = park ? 9.0 : 15.0;
		vec2 cc = (floor(vL / gs) + 0.5) * gs;
		bool on = park ? PathD(cc - h, h, int(vA.w + 0.5)) < uPark.y * 0.5 : (vB.w <= 0.0 || length(cc - h) > vB.w + 1.5);
		if (on && abs(cc.x - h.x) < h.x - 1.5 && abs(cc.y - h.y) < h.y - 1.5)
		{
			float dl = length(vL - cc);
			float lamp = clamp(0.5 - (dl - 0.3) / pxm, 0.0, 1.0) + 0.3 * exp(-dl * dl / 2.0);
			col = mix(col, uNWarm.rgb, clamp(lamp, 0.0, 1.0));
		}
	}
	else if (st == 0 || st == 2)                             // Line / Screen: papel con tinta
	{
		float tone = park ? mix(0.72, 0.97, pathC) : 0.92;
		tone = mix(tone, 0.45, waterC);
		tone = mix(tone, 0.97, featC);
		float tk = st == 2 ? Screen(tone) : (1.0 - tone) * 0.35 + stip * 0.5 * (park ? 1.0 : 0.0);
		if (st == 0)
			tk = mix(tk, 0.0, pathC + featC);
		col = mix(uPaper.rgb, uLineCol.rgb, clamp(tk, 0.0, 1.0));
	}
	else                                                     // Shaded / Palette
	{
		col = mix(base, pathc, pathC);
		col = mix(col, feat, featC);
		col = mix(col, water, waterC);
	}
	vec4 o = vec4(col * uPaper.a, uPaper.a);
	if (uShadow.x > 0.5)
		o = ShadowApply(o, ShadowLit(vW, normalize(uLight.xyz).y), uLineCol);
	float a = ink * uLineCol.a;
	o = vec4(uLineCol.rgb * a, a) + o * (1.0 - a);
	fragColor = TDOutputSwizzle(o * inside);
}
"""

PARK_CB = """# park_tex: manzanas que son parque o plaza (las calcula util)
def onSetupParameters(scriptOp):
	return


def onPulse(par):
	return


def onCook(scriptOp):
	op('util').module.cook_parks(scriptOp)
	return
"""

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
	raise AssertionError('build9: %s no tiene %s' % (m.name, uname))

# datos: park_tex (Script TOP, como vol_tex)
vt = comp.op('shape_tex')
pt = copy_of('vol_tex', 'park_tex', vt.nodeX, vt.nodeY - 150)
pcb = make(textDAT, 'park_script', vt.nodeX - 175, vt.nodeY - 150)
pcb.par.language = 'python'
pcb.text = PARK_CB
setpar(pt, 'callbacks', 'park_script')
for d_ in list(pt.docked):
	if d_ is not pcb:
		d_.destroy()

# material: copia de street_mat (uniforms del VolBox y de Drift) con profundidad, para tapar la losa
sm = comp.op('street_mat')
pm = copy_of('street_mat', 'park_mat', sm.nodeX, sm.nodeY - 450)
pv = shader('park_mat_vertex', PARK_V, pm.nodeX, pm.nodeY + 150)
pp_ = shader('park_mat_pixel', PARK_P, pm.nodeX + 175, pm.nodeY + 150)
setpar(pm, 'vdat', pv.name)
setpar(pm, 'pdat', pp_.name)
setpar(pm, 'depthwriting', True)
set_sampler(pm, 'sPark', 'park_tex')
set_sampler(pm, 'sShadow', 'shadow_sw')
fm, gm = comp.op('fill_mat'), comp.op('ground_mat')
P = 'parent().par.'
items = [(u, exprs_of(fm, u)) for u in ('uStyle', 'uPaper', 'uLineCol', 'uScreen', 'uNWall', 'uNWarm', 'uLight')]
items += [(u, exprs_of(gm, u)) for u in ('uShadow', 'uShadow2', 'uShadowCol', 'uLV0', 'uLV1', 'uLV2', 'uLV3')]
items += [('uPark', ("op('cdata')['npark']", P + 'Pathwidth', P + 'Linewidth')),
		  ('uLawn', tuple(P + 'Lawncolor' + c for c in 'rgb')),
		  ('uPathC', tuple(P + 'Pathcolor' + c for c in 'rgb')),
		  ('uWater', tuple(P + 'Watercolor' + c for c in 'rgb')),
		  ('uPave', tuple(P + 'Pavecolor' + c for c in 'rgb'))]
set_uniforms(pm, items)

# geometría: copia de street_geo (un quad instanciado por manzana)
sg = comp.op('street_geo')
pg_ = copy_of('street_geo', 'park_geo', sg.nodeX, sg.nodeY - 450)
setpar(pg_, 'material', 'park_mat')
setexpr(pg_, 'numinstances', "max(1, int(op('cdata')['npark']))")
setexpr(comp.op('tree_geo'), 'numinstances', "max(1, op('util').module.tree_count(parent()))")

comp.op('park_tex').cook(force=True)
comp.op('tree_tex').cook(force=True)
comp.op('cdata').cook(force=True)
comp.clearScriptErrors(recurse=True)
print('build9: hecho', len(comp.op('util').module.park_list(comp)), 'parques / plazas')
