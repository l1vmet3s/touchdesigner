# city3D — build11: rendimiento y sin avenidas diagonales (1.2, fase 10). Ejecutar DENTRO del COMP DESPUÉS de
# build1 → build5 → build7 → build8 → build9 → build10 (re-ejecutar cualquiera de ellos obliga a re-ejecutar build11).
# Idempotente; conserva el panel.
#
#   1. Fuera las avenidas diagonales (fase 9): pasaban por encima de las calles sin formar parte del trazado.
#      Se quitan sus pars, sus operadores, su sección del util y sus parches en los shaders.
#   2. Uniforms en dos arrays: ~200 expresiones de Python por frame en 7 MATs → dos Script CHOPs (ustat: lo que solo
#      cambia con un par o con el plano; udyn: tiempo, cámara, Drift) leídos como `uniform vec4 uS[]` / `uD[]`.
#      Los shaders no cambian: cada `uniform vec4 uCity;` pasa a `#define uCity uS[0]`. La tabla uni_table dice qué
#      expresión va en cada hueco (las lecturas de los pars pasan por Modulate).
#   3. vbox_tex: una pasada de GPU calcula una vez por frame la caja animada de cada volumen (alturas, Grow, Build-up,
#      Reroll, bandas, mapa, Drift); los vértices de relleno, aristas y sombra solo la leen (antes cada vértice la
#      recalculaba: 96 veces por volumen en las aristas, 715 en el molde curvo).
#   4. ring_tex: los 65 puntos del anillo de cada volumen con forma (solo cambian con el plano).
#   5. Orden de dibujo: con edificios opacos, primero los edificios y después suelo, calles y parques (la prueba de
#      profundidad descarta lo tapado antes de pintarlo). Con papel transparente o Night, el orden de antes.
#   6. Cámara con Orbit: el encuadre se calcula una vez y en cada frame solo se gira (antes, el encuadre entero).

import re

comp = me.parent()
TAG = 'build11'

def warn(msg):
	print('%s: AVISO, %s' % (TAG, msg))

def setpar(o, name, val):
	p = getattr(o.par, name, None)
	if p is None:
		warn('%s no tiene par %s' % (o.path, name))
		return None
	try:
		if p.mode != ParMode.CONSTANT:
			p.mode = ParMode.CONSTANT
		if p.isMenu and isinstance(val, str) and val not in p.menuNames:
			warn('%s.%s: %r no está en el menú %s' % (o.path, name, val, list(p.menuNames)))
			return p
		p.val = val
	except Exception as e:
		warn('%s.%s = %r: %s' % (o.path, name, val, e))
	return p

def setexpr(o, name, expr):
	p = getattr(o.par, name, None)
	if p is None:
		warn('%s no tiene par %s' % (o.path, name))
		return
	p.expr = expr
	p.mode = ParMode.EXPRESSION

def make(optype, name, x, y, where=None):
	w_ = comp if where is None else where
	o = w_.op(name)
	if o is not None and o.OPType != optype.__name__:
		for d_ in list(o.docked):
			d_.dock = None
		o.destroy()
		o = None
	if o is None:
		o = w_.create(optype, name)
	o.nodeX, o.nodeY = x, y
	return o

def kill(name):
	o = comp.op(name)
	if o is not None:
		for d_ in list(o.docked):
			d_.dock = None
		o.destroy()

def rep_(dat, a, b, n=1, need=True):
	t_ = dat.text
	c_ = t_.count(a)
	if c_ == 0 and not need:
		return False
	assert c_ == n, '%s: en %s encuentro %d veces (espero %d): %r' % (TAG, dat.name, c_, n, a[:70])
	dat.text = t_.replace(a, b)
	return True

for need in ('util', 'fill_mat', 'edges_mat', 'shadow_mat', 'fill_mat_vertex', 'vol_tex', 'bld_tex', 'shape_tex',
		'null_map', 'cdata', 'camdata', 'audiomod'):
	assert comp.op(need) is not None, '%s: falta %s (ejecutar antes build1 → build10)' % (TAG, need)
assert "'parks': parks}" in comp.op('util').text, '%s: ejecutar antes build9' % TAG

MATS = [m for m in comp.findChildren(type=glslMAT, depth=1)]

# ---------------------------------------------------------------------------
# 1. Fuera las avenidas diagonales (lo que añadió build10)
# ---------------------------------------------------------------------------
for n_ in ('Diagonals', 'Diagonalangle', 'Diagonalwidth'):
	p = getattr(comp.par, n_, None)
	if p is not None:
		try:
			p.destroy()
		except Exception as e:
			warn('no puedo quitar %s: %s' % (n_, e))
for n_ in ('diag_geo', 'diag_mat', 'diag_mat_vertex', 'diag_mat_pixel', 'diag_tex', 'blk_tex', 'diag_script',
		'blk_script'):
	kill(n_)
MATS = [m for m in comp.findChildren(type=glslMAT, depth=1)]

ut = comp.op('util')
MARK9 = '# ---- fase 9: avenidas diagonales ----'
t = ut.text
if MARK9 in t:
	i_ = t.index(MARK9)
	j_ = t.find(chr(10) + '# ---- fase ', i_ + len(MARK9))
	ut.text = t[:i_].rstrip() + chr(10) * 3 + (t[j_ + 1:] if j_ >= 0 else '')
rep_(ut, "			if globals().get('_diag_cut', lambda *a_: False)(P, vols, vxp, vzp, geo):   # fase 9: avenida diagonal\n"
	"				continue\n", '', need=False)

fpx = comp.op('fill_mat_pixel')
rep_(fpx, ('out vec4 fragColor;\n'
	'uniform vec4 uDiagN;   // fase 9: x = nº de avenidas diagonales, y = medio ancho\n'
	'uniform vec4 uDL0;     // eje de cada avenida en el plano del paso actual: punto (x, z) y dirección\n'
	'uniform vec4 uDL1;\nuniform vec4 uDL2;\nuniform vec4 uDrift;\nuniform vec4 uDriftE;\n'), 'out vec4 fragColor;\n',
	need=False)
i_ = fpx.text.find('	if (vInfo.z > 0.5 && vInfo.z < 1.5 && uDiagN.x > 0.5)')
if i_ >= 0:
	j_ = fpx.text.index('	// ---- derivadas, fuera de ramas ----\n', i_)
	fpx.text = fpx.text[:i_] + fpx.text[j_:]
# (los huecos uDiag*, uDL*, uBlk de los MATs se van con el paso 2)
DIAG_U = ('uDiag', 'uBlk', 'uDiagN', 'uDL0', 'uDL1', 'uDL2')

# Modulate: fuera de los menús de Target los pars que ya no existen
for i in range(1, 7):
	q = getattr(comp.par, 'M%dtarget' % i, None)
	if q is None:
		continue
	nm, lb = list(q.menuNames), list(q.menuLabels)
	keep = [k for k, n_ in enumerate(nm) if n_ not in ('diagonals', 'diagonalangle', 'diagonalwidth')]
	if len(keep) != len(nm):
		cur = q.eval()
		q.menuNames = [nm[k] for k in keep]
		q.menuLabels = [lb[k] for k in keep]
		if cur not in q.menuNames:
			q.val = q.menuNames[0]
			src = getattr(comp.par, 'M%dsrc' % i, None)
			if src is not None:
				src.val = 'off'
try:
	comp.op('audiomod').module.state(comp).pop('keys', None)
except Exception as e:
	warn('audiomod.state: %s' % e)

# ---------------------------------------------------------------------------
# 2. util: sección de la fase 10
# ---------------------------------------------------------------------------
MARK = '# ---- fase 10: rendimiento ----'
UTIL11 = MARK + r'''
# Uniforms en dos arrays (ustat / udyn): la tabla uni_table (nombre, array, x, y, z, w) son las expresiones de antes;
# se compilan una vez y se evalúan en el cook de su Script CHOP (crean las mismas dependencias que en los MATs).
DYN_KEYS = ('anim_t(', 'bands(', 'change_pos(', 'flicker_t(', 'reroll_amount(', "op('camdata')", "op('null_dfrac')",
	"op('drift_i')", 'absTime')
UTIL_MOD_READS = ('Lightazimuth', 'Flicker', 'Bandheights', 'Glow')   # pars modulables que leen funciones del util
import re as _re
_RXPAR = _re.compile(r"parent\(\)\.par\.(\w+)(\.eval\(\))?")


def mod_keys(comp):
	"""Keys (par en minúsculas) que lleva ahora algún slot de Modulate. Lee los 12 pars una vez (dependencia)."""
	p = comp.par
	audio = bool(p.Audio.eval()) if hasattr(p, 'Audio') else False
	bands = getattr(am(), 'BANDS', ('low', 'mid', 'high', 'full'))
	ks = set()
	for i in range(1, 7):
		q = getattr(p, 'M%dsrc' % i, None)
		if q is None:
			break
		s = q.eval()
		if s == 'off' or (s in bands and not audio):
			continue
		ks.add(p['M%dtarget' % i].eval())
	_MK[comp.path] = (_TICK.get(comp.path, 0), ks)
	return ks


_MK = {}           # por COMP: (nº de tick, keys moduladas) del último mod_keys
_TICK = {}         # por COMP: frames contados en tick (sin leer absTime: no crea dependencia del tiempo)
_tick_b10 = tick


def tick(comp):
	_TICK[comp.path] = _TICK.get(comp.path, 0) + 1
	return _tick_b10(comp)


_val_b10 = val


def val(comp, name):
	"""Como antes, pero sin recorrer los 6 slots si ya se miraron en este frame y el par no va modulado."""
	f = _MK.get(comp.path)
	if f is not None and f[0] == _TICK.get(comp.path, 0) and name.lower() not in f[1]:
		P_ = comp.par
		return P_[name].eval()
	return _val_b10(comp, name)


def uni_rows(comp):
	"""[(nombre, array, (x, y, z, w))] de uni_table, en orden."""
	t = comp.op('uni_table')
	if t is None:
		return []
	out = []
	for r in t.rows()[1:]:
		out.append((r[0].val, r[1].val, tuple(c.val for c in r[2:6])))
	return out


def _uni_compiled(comp, arr):
	t = comp.op('uni_table')
	key = (t.numRows if t is not None else 0, arr)      # build11 vacía esta caché al reescribir la tabla
	c = _cache.get(comp.path + '#uni' + arr)
	if c is not None and c['key'] == key:
		return c
	codes, names, reads = [], [], set()
	for nm, a, ex in uni_rows(comp):
		if a != arr:
			continue
		row = []
		for e in ex:
			e = e.strip() or '0'
			for m in _RXPAR.finditer(e):
				reads.add(m.group(1).lower())
			e2 = _RXPAR.sub(lambda m: "V('%s')" % m.group(1), e)
			try:
				row.append(compile(e2, 'uni:%s' % nm, 'eval'))
			except Exception as ex_:
				print('city3D uni: no compila %s (%s): %s' % (nm, e, ex_))
				row.append(compile('0.0', 'uni', 'eval'))
		codes.append(row)
		names.append(nm)
	c = {'key': key, 'codes': codes, 'names': names, 'reads': reads | set(n.lower() for n in UTIL_MOD_READS)}
	_cache[comp.path + '#uni' + arr] = c
	return c


def cook_uni(scriptOp, arr):
	"""ustat (arr 'S') / udyn (arr 'D'): una muestra por uniform, canales x y z w (array de vec4 en los shaders)."""
	comp = scriptOp.parent()
	C = _uni_compiled(comp, arr)
	mk = mod_keys(comp)
	if mk & C['reads']:
		absTime.frame                                            # algo modulado: depende del tiempo (#523)
	pp = comp.par
	AM = am()
	def V(n):
		if n.lower() in mk:
			return AM.val(comp, n)
		return pp[n].eval()
	ns = {'op': comp.op, 'parent': lambda *a_: comp, 'V': V, 'float': float, 'int': int, 'max': max, 'min': min,
		'absTime': absTime, 'me': scriptOp}
	n = max(1, len(C['codes']))
	a = np.zeros((n, 4), dtype=np.float32)
	for k, row in enumerate(C['codes']):
		for j, code in enumerate(row):
			try:
				a[k, j] = float(eval(code, ns))
			except Exception as e:
				st = _cache.setdefault(comp.path + '#unierr', set())
				if (C['names'][k], j) not in st:
					st.add((C['names'][k], j))
					print('city3D uni: %s.%s: %s' % (C['names'][k], 'xyzw'[j], e))
	scriptOp.clear()
	scriptOp.isTimeSlice = False
	scriptOp.numSamples = n
	for j, cn in enumerate('xyzw'):
		scriptOp.appendChan(cn).vals = a[:, j].tolist()


def fill_opaque(comp):
	p = comp.par
	return p.Style.eval() != 'night' and p.Papercolora.eval() >= 0.999


def fill_prio(comp):
	"""drawpriority de los edificios: opacos → antes que suelo y calles (5); si no, el orden de antes (2)."""
	return 5 if fill_opaque(comp) else 2


def ring_rows(comp):
	"""Filas de ring_tex: 65 puntos por volumen con forma, 2 texels cada uno."""
	c = comp.op('cdata')
	n = int(c['ncurve'].eval()) if c is not None and c.numChans and c.chan('ncurve') is not None else 0
	return max(1, -(-max(n, 1) * 65 // TEXW)) * 2


# ---- cámara: el encuadre una vez, la órbita cada frame ----
def _fv(comp, name, mk):
	if name.lower() in mk:
		absTime.frame
		return float(am().val(comp, name))
	P_ = comp.par                                       # (así util_val no lo pasa por val(): ya lo resuelve mod_keys)
	return float(P_[name].eval())


def _layout_fast(comp):
	"""El plano sin recalcular su clave: leer cdata crea la dependencia (cdata cocina con cada cambio del plano)."""
	c = comp.op('cdata')
	if c is not None and c.numChans:
		c[0].eval()
	L = _cache.get(comp.path + '#lastL')
	if L is None:
		L = layout(comp)
	return L


_layout_b10 = layout


def layout(comp):
	L = _layout_b10(comp)
	_cache[comp.path + '#lastL'] = L
	return L


def cam(comp):
	"""Como la de build1 + Orbit / Swing (build4), con el encuadre en caché sin el giro: con la cámara girando solo se
	rota (antes ~0,65 ms por frame)."""
	L = _layout_fast(comp)
	mk = mod_keys(comp)
	P_ = comp.par
	v = P_.View.eval()
	if v == 'isometric':
		az, el = 45.0 + _fv(comp, 'Isorotate', mk), math.degrees(math.atan(1.0 / math.sqrt(2.0)))
	elif v == 'skyline':
		az, el = _fv(comp, 'Azimuth', mk), 0.0
	else:
		az, el = _fv(comp, 'Azimuth', mk), _fv(comp, 'Elevation', mk)
	w, h = out_size(comp)
	persp = v == 'perspective'
	base = _fv(comp, 'Curb', mk) if P_.Streets.eval() else 0.0
	top = base + L.get('maxf0', L['maxf']) * _fv(comp, 'Floorheight', mk)
	zoom_, panx, pany = _fv(comp, 'Zoom', mk), _fv(comp, 'Panx', mk), _fv(comp, 'Pany', mk)
	fov = _fv(comp, 'Fov', mk)
	key = (L.get('pkey', L['key']), az, el, w, h, persp, top, fov, zoom_, panx, pany)
	c0 = _cache.get(comp.path + '#cam0')
	if c0 is None or c0['key'] != key:
		a, e = math.radians(az), math.radians(el)
		d = np.array([math.sin(a) * math.cos(e), math.sin(e), math.cos(a) * math.cos(e)])
		fwd = -d
		right = np.array([math.cos(a), 0.0, -math.sin(a)])
		up = np.cross(right, fwd)
		x0, x1, z0, z1 = L['bbox']
		pts = np.array([[x, y, z] for x in (x0, x1) for y in (0.0, top) for z in (z0, z1)])
		ctr = pts.mean(axis=0)
		q = pts - ctr
		px, py = q @ right, q @ up
		cx, cy = (px.max() + px.min()) * 0.5, (py.max() + py.min()) * 0.5
		ex, ey = px.max() - px.min(), py.max() - py.min()
		aspect = w / max(h, 1)
		zoom = max(zoom_, 0.01)
		ow = max(ex, ey * aspect) * 1.06 / zoom
		R = float(np.linalg.norm(q, axis=1).max()) + 1.0
		ux, uy = max(ex, ow) * 0.5, max(ey, ow / aspect) * 0.5
		target = ctr + right * cx + up * cy + right * (panx * ux) + up * (pany * uy)
		if persp:
			hf = math.radians(fov)
			vf = 2.0 * math.atan(math.tan(hf * 0.5) / aspect)
			qc = pts - (ctr + right * cx + up * cy)
			dz = qc @ d
			need = np.maximum(dz + np.abs(qc @ right) / math.tan(hf * 0.5), dz + np.abs(qc @ up) / math.tan(vf * 0.5))
			dist = float(need.max()) * 1.04 / zoom
			near, far = max(0.1, (dist - R) * 0.5), dist + R * 2.0
		else:
			dist = R * 2.0 + 10.0
			near, far = 1.0, dist + R * 2.0
		c0 = {'key': key, 'ctr': [float(x_) for x_ in ctr], 'target': [float(x_) for x_ in target],
			'd': [float(x_) for x_ in d], 'dist': dist, 'el': el, 'az': az, 'ow': ow, 'near': near, 'far': far,
			'persp': persp, 'size': R}
		_cache[comp.path + '#cam0'] = c0
	orb = orbit_deg(comp, mk)
	ctr, target, d = c0['ctr'], c0['target'], c0['d']
	if orb != 0.0:
		ca, sa = math.cos(math.radians(orb)), math.sin(math.radians(orb))
		def _ry(v_):
			return [v_[0] * ca + v_[2] * sa, v_[1], -v_[0] * sa + v_[2] * ca]
		tr = _ry([target[k] - ctr[k] for k in range(3)])
		target = [ctr[k] + tr[k] for k in range(3)]
		d = _ry(d)
	pos = [target[k] + d[k] * c0['dist'] for k in range(3)]
	return {'key': key + (orb,), 'pos': pos, 'rx': -c0['el'], 'ry': c0['az'] + orb, 'ow': c0['ow'], 'near': c0['near'],
		'far': c0['far'], 'persp': c0['persp'], 'fwd': [-x_ for x_ in d], 'size': c0['size']}


def orbit_deg(comp, mk=None):
	d = 0.0
	o = comp.op('null_orbit')
	if o is not None and o.numChans:
		d += float(o[0].eval())
	A = _fv(comp, 'Orbitswing', mod_keys(comp) if mk is None else mk)
	if A > 0.0:
		n = comp.op('null_beats')
		b = float(n[0].eval()) if n is not None and n.numChans else 0.0
		P_ = comp.par
		d += A * math.sin(2.0 * math.pi * b / max(float(P_.Swingevery.eval()), 1e-3))
	return d


def cook_camdata(scriptOp):
	comp = scriptOp.parent()
	C = cam(comp)
	vals = [('pos' + a_, C['pos'][k]) for k, a_ in enumerate('xyz')] + \
		[('fwd' + a_, C['fwd'][k]) for k, a_ in enumerate('xyz')] + \
		[('rx', C['rx']), ('ry', C['ry']), ('ow', C['ow']), ('near', C['near']), ('far', C['far']),
		 ('persp', float(C['persp'])), ('bias', 0.002 * C['size'])]
	scriptOp.clear()
	scriptOp.isTimeSlice = False
	scriptOp.numSamples = 1
	for n_, v_ in vals:
		scriptOp.appendChan(n_)[0] = float(v_)


def bias(comp):
	return 0.002 * cam(comp)['size']


# Volúmenes con forma: primero los de sección constante en altura (molde de 2 niveles, curve_geo2), después los que
# giran o se estrechan (molde de 9 niveles, curve_geo). Curvar no depende de la altura: con 2 niveles es la misma forma.
# Estrechar sí necesita los niveles: la cara es un trapecio y la GPU interpola columna de ventana y normal en línea
# recta por triángulo (con un solo tramo se notaba en el contorno).
_shape_list_b10 = shape_list


def _needs_levels(s):
	return abs(float(s[5])) >= 1e-9 or abs(float(s[6])) >= 1e-9      # giro por planta o estrechamiento


def shape_list(comp):
	L = layout(comp)
	if L.get('_shk11') == L['key']:
		return L['_shl11']
	shl = _shape_list_b10(comp)
	flat = [x for x in shl if not _needs_levels(x[1])]
	shl = flat + [x for x in shl if _needs_levels(x[1])]
	L['_shl11'], L['_shk11'], L['_nflat11'] = shl, L['key'], len(flat)
	return shl


def nflat(comp):
	shape_list(comp)
	return layout(comp).get('_nflat11', 0)


def cdata11(d_comp, d):
	d['nflat'] = float(nflat(d_comp))


CDATA_HOOKS[:] = [f for f in CDATA_HOOKS if getattr(f, '__name__', '') != 'cdata11'] + [cdata11]

_geos_b10 = geos


def geos(comp):
	g = _geos_b10(comp)
	if ' curve_geo' in g and 'curve_geo2' not in g:
		g = g.replace(' curve_geo', ' curve_geo2 curve_geo', 1)
	return g
'''
t = ut.text
if MARK in t:
	i_ = t.index(MARK)
	j_ = t.find(chr(10) + '# ---- fase ', i_ + len(MARK))
	ut.text = t[:i_] + UTIL11.lstrip().rstrip() + chr(10) * 3 + (t[j_ + 1:] if j_ >= 0 else '')
else:
	ut.text = t.rstrip() + chr(10) * 3 + UTIL11.lstrip()

# ---------------------------------------------------------------------------
# 3. Tabla de uniforms (de los MATs; se conserva entre re-ejecuciones)
# ---------------------------------------------------------------------------
DYN_KEYS = ('anim_t(', 'bands(', 'change_pos(', 'flicker_t(', 'reroll_amount(', "op('camdata')", "op('null_dfrac')",
	"op('drift_i')", 'absTime')
ref = comp.op('cdata')
tab = make(tableDAT, 'uni_table', ref.nodeX, ref.nodeY - 300)
rows = {}
order = []
if tab.numRows > 0 and tab[0, 0] is not None and tab[0, 0].val == 'name':
	for r in tab.rows()[1:]:
		rows[r[0].val] = (r[1].val, [c.val for c in r[2:6]])
		order.append(r[0].val)
for m in MATS:
	for i in range(m.seq.vec.numBlocks):
		nm = getattr(m.par, 'vec%dname' % i).eval().strip()
		if not nm or nm in DIAG_U:
			continue
		ex = []
		for cn in 'xyzw':
			p = getattr(m.par, 'vec%dvalue%s' % (i, cn))
			ex.append(p.expr if p.mode == ParMode.EXPRESSION else repr(float(p.eval())))
		# lo que route() había pasado por val() vuelve a ser el par: Modulate lo resuelve cook_uni
		ex = [re.sub(r"parent\(\)\.op\('audiomod'\)\.module\.val\(parent\(\), '(\w+)'\)", r"parent().par.\1.eval()", e_)
			for e_ in ex]
		jx = ' '.join(ex)
		arr = 'C' if "op('camdata')" in jx else 'D' if any(k in jx for k in DYN_KEYS) else 'S'
		if nm in rows and rows[nm][1] != ex:
			warn('uniform %s con otras expresiones en %s: me quedo con las de ahora' % (nm, m.name))
		if nm not in rows:
			order.append(nm)
		rows[nm] = (arr, ex)
for nm in DIAG_U:
	if nm in rows:
		del rows[nm]
		order.remove(nm)
if 'uShape' in rows:                                     # z = volúmenes con forma que no giran (curve_geo2)
	ex_ = list(rows['uShape'][1])
	ex_[2] = "op('cdata')['nflat']"
	rows['uShape'] = (rows['uShape'][0], ex_)
def classify(ex):
	jx = ' '.join(ex)
	return 'C' if "op('camdata')" in jx else 'D' if any(k in jx for k in DYN_KEYS) else 'S'
for nm in order:                                         # también las filas guardadas (re-ejecuciones)
	rows[nm] = (classify(rows[nm][1]), rows[nm][1])
tab.clear()
tab.appendRow(['name', 'arr', 'x', 'y', 'z', 'w'])
for nm in order:
	arr, ex = rows[nm]
	tab.appendRow([nm, arr] + list(ex))
IDX = {}
CNT = {'S': 0, 'D': 0, 'C': 0}
for nm in order:
	a_ = rows[nm][0] if rows[nm][0] in CNT else 'S'
	IDX[nm] = ('u' + a_, CNT[a_])
	CNT[a_] += 1
NS, ND, NC = max(CNT['S'], 1), max(CNT['D'], 1), max(CNT['C'], 1)
print('%s: %d uniforms (%d en ustat, %d en udyn, %d en ucam)' % (TAG, len(order), CNT['S'], CNT['D'], CNT['C']))
try:
	_um = comp.op('util').module
	for k_ in list(_um._cache.keys()):
		if '#uni' in str(k_):
			del _um._cache[k_]
except Exception as e:
	warn('caché de uniforms: %s' % e)

# ---------------------------------------------------------------------------
# 4. ustat / udyn (Script CHOPs) y los MATs con arrays en vez de Vectors
# ---------------------------------------------------------------------------
def cb_text(label, fn):
	return '''# %s (lo calcula util)
def onSetupParameters(scriptOp):
	return


def onPulse(par):
	return


def onCook(scriptOp):
	%s
	return
''' % (label, fn)

for k, (cname, arr) in enumerate((('ustat', 'S'), ('udyn', 'D'), ('ucam', 'C'))):
	sc = make(textDAT, cname + '_script', ref.nodeX - 175, ref.nodeY - 450 - 150 * k)
	sc.par.language = 'python'
	sc.text = cb_text(cname + ': uniforms del array u' + arr, "op('util').module.cook_uni(scriptOp, '%s')" % arr)
	ch = make(scriptCHOP, cname, ref.nodeX, ref.nodeY - 450 - 150 * k)
	setpar(ch, 'callbacks', sc.name)
	for d_ in list(ch.docked):
		if d_ is not sc:
			d_.destroy()

def set_arrays(o, which='SDC'):
	arrs = [(a_, c_) for a_, c_ in (('uS', 'ustat'), ('uD', 'udyn'), ('uC', 'ucam')) if a_[1] in which]
	o.seq.array.numBlocks = max(1, len(arrs))
	if not arrs:
		setpar(o, 'array0name', '')
		setpar(o, 'array0chop', '')
	for i, (nm, chop) in enumerate(arrs):
		setpar(o, 'array%dname' % i, nm)
		setpar(o, 'array%dtype' % i, 'vec4')
		setpar(o, 'array%darraytype' % i, 'uniformarray')
		setpar(o, 'array%dchop' % i, chop)

for m in MATS:
	set_arrays(m)
	m.seq.vec.numBlocks = 1
	setpar(m, 'vec0name', '')
	for cn in 'xyzw':
		setpar(m, 'vec0value%s' % cn, 0.0)

# ---------------------------------------------------------------------------
# 5. Shaders: uniform → #define sobre el array (en su sitio, con su comentario)
# ---------------------------------------------------------------------------
SWZ = {'float': '.x', 'vec2': '.xy', 'vec3': '.xyz', 'vec4': ''}
RX_DECL = re.compile(r'^[ \t]*uniform[ \t]+(float|vec2|vec3|vec4)[ \t]+(\w+)[ \t]*;([^\n]*)$', re.M)
RX_DEF = re.compile(r'^#define (\w+) u[SDC]\[\d+\](\.[xyzw]+)?([^\n]*)$', re.M)
RX_ARR = re.compile(r'^uniform vec4 u[SDC]\[\d+\];[^\n]*\n', re.M)
HEAD = '// ---- uniforms (fase 10): uS = ustat, uD = udyn, uC = ucam; cada uniform es un #define sobre su hueco ----\n'

def rewrite(text):
	seen = set()
	def decl(m):
		typ, nm, rest = m.group(1), m.group(2), m.group(3)
		if nm not in IDX:
			return m.group(0)
		if nm in seen:
			return '//' + m.group(0).lstrip()
		seen.add(nm)
		a, i = IDX[nm]
		return '#define %s %s[%d]%s%s' % (nm, a, i, SWZ[typ], rest)
	def redef(m):
		nm, sw, rest = m.group(1), m.group(2) or '', m.group(3)
		if nm not in IDX:
			return '// (quitado) ' + m.group(0)
		seen.add(nm)
		a, i = IDX[nm]
		return '#define %s %s[%d]%s%s' % (nm, a, i, sw, rest)
	text = RX_DEF.sub(redef, text)
	text = RX_DECL.sub(decl, text)
	text = RX_ARR.sub('', text)
	text = re.sub(r'^// ---- uniforms \(fase 10\)[^\n]*\n', '', text, flags=re.M)
	return HEAD + 'uniform vec4 uS[%d];\nuniform vec4 uD[%d];\nuniform vec4 uC[%d];\n' % (NS, ND, NC) + text


def used_arrays(text):
	'''Qué arrays usa de verdad un shader (los #define de uniforms que aparecen fuera de su línea).'''
	body = RX_DEF.sub('', text)
	got = ''
	for nm, (an, ix) in IDX.items():
		if an[1] not in got and re.search(r'\b' + nm + r'\b', body):
			got += an[1]
	return got

for m in MATS:
	for pn in ('vdat', 'pdat'):
		d = comp.op(getattr(m.par, pn).eval()) if getattr(m.par, pn).eval() else None
		if d is not None:
			d.text = rewrite(d.text)

# ---------------------------------------------------------------------------
# 6. vbox_tex y ring_tex (GLSL TOP) y los vertex que los leen
# ---------------------------------------------------------------------------
END5 = '// ---- fin VolBox (fase 5) ----\n'
VB0 = 'void VolBox(int i, out vec3 lo, out vec3 hi, out vec4 info, out float bid)\n'
FETCH_MARK = '// fase 10: la caja ya resuelta en vbox_tex'
fv_src = comp.op('fill_mat_vertex').text
assert FETCH_MARK not in fv_src or comp.op('vbox_pixel') is not None, '%s: falta vbox_pixel' % TAG

if FETCH_MARK in fv_src:                                  # re-ejecución: los shaders de las TOP ya existen
	VBOX_COMMON = None
else:
	VBOX_COMMON = fv_src[fv_src.index('uniform sampler2D sVol;'):fv_src.index(END5) + len(END5)]
	SHAPE_COMMON = fv_src[fv_src.index('uniform sampler2D sShape;'):fv_src.index('// ---- fin formas (fase 7) ----')]

def strip_samplers(txt, names):
	for s_ in names:
		txt = re.sub(r'^[ \t]*uniform[ \t]+sampler2D[ \t]+%s[ \t]*;[^\n]*\n' % s_, '', txt, flags=re.M)
	return txt

vt = comp.op('vol_tex')
if VBOX_COMMON is not None:
	VBOX_P = ('// vbox_tex (fase 10): la caja animada de cada volumen, una vez por frame. 5 texels por volumen (como vol_tex):\n'
		'// (lo, escala) (hi, sid) (info: f0, f1, tipo, base) (chaflán) (bid, oculto, con forma, 0)\n'
		'#define sVol sTD2DInputs[0]\n#define sBld sTD2DInputs[1]\n#define sMap sTD2DInputs[2]\n'
		+ strip_samplers(VBOX_COMMON, ('sVol', 'sBld', 'sMap')) +
		'out vec4 fragColor;\n'
		'void main()\n{\n'
		'	ivec2 p = ivec2(gl_FragCoord.xy);\n'
		'	int r = p.y % 5;\n'
		'	int i = (p.y / 5) * TEXW + p.x;\n'
		'	gCurvePass = true;\n'
		'	vec3 lo, hi;\n	vec4 info;\n	float bid;\n'
		'	VolBox(i, lo, hi, info, bid);\n'
		'	vec4 o = r == 0 ? vec4(lo, gScale) : r == 1 ? vec4(hi, gSid) : r == 2 ? info : r == 3 ? gCh\n'
		'		: vec4(bid, gHide ? 1.0 : 0.0, gCurve ? 1.0 : 0.0, 0.0);\n'
		'	fragColor = TDOutputSwizzle(o);\n}\n')
	RING_P = ('// ring_tex (fase 10): los 65 puntos del anillo de cada volumen con forma (2 texels: (p, n) (recorrido, perímetro))\n'
		'#define sShape sTD2DInputs[0]\nconst int TEXW = 1024;\n'
		+ strip_samplers(SHAPE_COMMON, ('sShape',)) +
		'out vec4 fragColor;\n'
		'void main()\n{\n'
		'	ivec2 q = ivec2(gl_FragCoord.xy);\n'
		'	int k = (q.y / 2) * TEXW + q.x;\n'
		'	int jv = k / 65, j = k - jv * 65;\n'
		'	vec4 o = vec4(0.0);\n'
		'	if (jv < int(uShape.x + 0.5))\n	{\n'
		'		ShapeFetch(jv);\n'
		'		vec2 p, n;\n		float u, L;\n'
		'		RingLocal(j, p, n, u, L);\n'
		'		o = q.y % 2 == 0 ? vec4(p, n) : vec4(u, L, 0.0, 0.0);\n	}\n'
		'	fragColor = TDOutputSwizzle(o);\n}\n')
else:
	VBOX_P = comp.op('vbox_pixel').text
	RING_P = comp.op('ring_pixel').text

def gl_top(name, pix_name, text, x, y, inputs):
	g = make(glslTOP, name, x, y)
	d = make(textDAT, pix_name, x, y + 150)
	d.par.language = 'glsl'
	d.text = rewrite(text)
	setpar(g, 'pixeldat', d.name)
	setpar(g, 'format', 'rgba32float')
	for k_, src in enumerate(inputs):
		g.inputConnectors[k_].connect(comp.op(src))
	w_ = used_arrays(d.text)
	for a_ in 'SDC':                                   # sin declarar lo que no lee (si no, avisa: sin asignar)
		if a_ not in w_:
			d.text = re.sub(r'^uniform vec4 u%s\[\d+\];[^\n]*\n' % a_, '', d.text, flags=re.M)
	set_arrays(g, w_)
	print('%s: %s lee los arrays %s' % (TAG, name, ', '.join('u' + c for c in w_) or '(ninguno)'))
	return g

st = comp.op('shape_tex')
vb = gl_top('vbox_tex', 'vbox_pixel', VBOX_P, vt.nodeX + 350, vt.nodeY, ('vol_tex', 'bld_tex', 'null_map'))
setpar(vb, 'outputresolution', 'useinput')
rg = gl_top('ring_tex', 'ring_pixel', RING_P, st.nodeX + 350, st.nodeY, ('shape_tex',))
setpar(rg, 'outputresolution', 'custom')
setpar(rg, 'resolutionw', 1024)
setexpr(rg, 'resolutionh', "op('util').module.ring_rows(parent())")
for g_ in (vb, rg):
	for pn in ('inputfiltertype',):
		if getattr(g_.par, pn, None) is not None:
			setpar(g_, pn, 'nearest')
setpar(vb, 'inputfiltertype', 'linear')                # sMap se lee con textureLod (los datos con texelFetch)

VB_FETCH = (VB0 + '{\n	' + FETCH_MARK + ' (fill, aristas y sombra la leen)\n'
	'	ivec2 t = ivec2(i % TEXW, (i / TEXW) * 5);\n'
	'	vec4 a = texelFetch(sVBox, t, 0);\n'
	'	vec4 b = texelFetch(sVBox, t + ivec2(0, 1), 0);\n'
	'	info = texelFetch(sVBox, t + ivec2(0, 2), 0);\n'
	'	gCh = texelFetch(sVBox, t + ivec2(0, 3), 0);\n'
	'	vec4 m = texelFetch(sVBox, t + ivec2(0, 4), 0);\n'
	'	lo = a.xyz;\n	gScale = a.w;\n	hi = b.xyz;\n	gSid = b.w;\n	bid = m.x;\n'
	'	gHide = m.y > 0.5;\n	gCurve = m.z > 0.5;\n'
	'	if (gCurve && !gCurvePass)\n		gHide = true;\n}\n')
RING0 = 'void RingLocal(int jj, out vec2 p, out vec2 n, out float u, out float L)\n'
RING_FETCH = (RING0 + '{\n	// fase 10: el punto ya calculado en ring_tex\n'
	'	int k = gJV * 65 + clamp(jj, 0, 64);\n'
	'	ivec2 t = ivec2(k % TEXW, (k / TEXW) * 2);\n'
	'	vec4 a = texelFetch(sRing, t, 0);\n'
	'	vec4 b = texelFetch(sRing, t + ivec2(0, 1), 0);\n'
	'	p = a.xy;\n	n = a.zw;\n	u = b.x;\n	L = b.y;\n}\n')
SF0 = 'void ShapeFetch(int j)\n{\n'
SF1 = 'uniform sampler2D sRing;   // fase 10\nint gJV = 0;\nvoid ShapeFetch(int j)\n{\n	gJV = j;\n'

def set_sampler(m, sname, top, filt=None):
	names = [getattr(m.par, 'sampler%dname' % i).eval() for i in range(m.seq.sampler.numBlocks)]
	if sname in names:
		i = names.index(sname)
	else:
		i = m.seq.sampler.numBlocks
		m.seq.sampler.numBlocks = i + 1
	setpar(m, 'sampler%dname' % i, sname)
	setpar(m, 'sampler%dtop' % i, top)
	if filt:
		fp = getattr(m.par, 'sampler%dfilter' % i, None)
		if fp is not None and filt in fp.menuNames:
			fp.val = filt
		elif fp is not None:
			warn('%s: filtro %r no está en %s' % (m.name, filt, list(fp.menuNames)))

for mn in ('fill_mat', 'edges_mat', 'shadow_mat'):
	m = comp.op(mn)
	d = comp.op(m.par.vdat.eval())
	tx = d.text
	if FETCH_MARK not in tx:
		i0 = tx.index(VB0)
		i1 = tx.index(END5, i0)
		tx = tx[:i0] + VB_FETCH + tx[i1:]
		if 'gJV = j;' not in tx:
			assert tx.count(SF0) == 1, '%s: ShapeFetch en %s' % (TAG, d.name)
			tx = tx.replace(SF0, SF1)
		# sVBox antes de VolBox: declararlo junto a sVol
		tx = tx.replace('uniform sampler2D sVol;', 'uniform sampler2D sVol;\nuniform sampler2D sVBox;   // fase 10', 1)
		r0 = tx.index(RING0)
		r1 = tx.index('// marco canónico', r0)
		tx = tx[:r0] + RING_FETCH + tx[r1:]
		d.text = tx
	set_sampler(m, 'sVBox', 'vbox_tex', 'nearest')
	set_sampler(m, 'sRing', 'ring_tex', 'nearest')
	for sn in ('sVol', 'sBld', 'sShape'):
		set_sampler(m, sn, {'sVol': 'vol_tex', 'sBld': 'bld_tex', 'sShape': 'shape_tex'}[sn], 'nearest')

# ---------------------------------------------------------------------------
# 6b. Menos vértices: molde de 2 niveles para las formas de sección constante y las aristas de un volumen en una instancia
#     (instancias de 4 vértices desaprovechan casi todo el trabajo de vértices de la GPU)
# ---------------------------------------------------------------------------
M2 = '// fase 10: curve_geo2'
CJV0 = '\tint jv = TDInstanceID();\n'
CJV1 = ('\tbool m2 = TDPos().z > 19.5;   ' + M2 + ' (molde de 2 niveles: formas que no giran)\n'
	'\tint jv = TDInstanceID() + (m2 ? 0 : int(uShape.z + 0.5));\n'
	'\tif (m2 && jv >= int(uShape.z + 0.5)) jv = 1 << 24;\n')
CM0 = '\tvec3 m = TDPos();\n'
CM1 = '\tvec3 m = TDPos();\n\tif (m.z > 19.5) m.z -= 10.0;\n'
EB0 = '\tint inst = TDInstanceID();\n\tint i = inst / 24'
EB1 = '\tint inst = TDInstanceID() * 24 + int(-TDPos().z - 0.5);   // fase 10: las 24 aristas en un molde\n\tint i = inst / 24'
EC0 = '\tint inst = TDInstanceID();\n\tint jv = inst / EPC'
EC1 = '\tint inst = TDInstanceID() * EPC + int(TDPos().z - 0.5);   // fase 10: las 240 aristas en un molde\n\tint jv = inst / EPC'

def patch_once(dat, pairs):
	tx = dat.text
	for a_, b_ in pairs:
		if b_ in tx:
			continue
		k_ = tx.count(a_)
		if k_ != 1:
			warn('%s: %d veces %r' % (dat.name, k_, a_[:40]))
			continue
		tx = tx.replace(a_, b_)
	dat.text = tx

for mn in ('fill_mat', 'shadow_mat'):
	patch_once(comp.op(comp.op(mn).par.vdat.eval()), [(CJV0, CJV1), (CM0, CM1)])
patch_once(comp.op(comp.op('edges_mat').par.vdat.eval()), [(EB0, EB1), (EC0, EC1)])

EMOLD = '''# %s: las %d tiras de aristas de un volumen en un molde (z = nº de arista; lo genera build11)
def onSetupParameters(scriptOp):
	return


def onPulse(par):
	return


def onCook(scriptOp):
	scriptOp.clear()
	for e in range(%d):
		z = %s
		pts = []
		for x, y in ((-0.5, -0.5), (0.5, -0.5), (0.5, 0.5), (-0.5, 0.5)):
			p = scriptOp.appendPoint()
			p.P = (x, y, z)
			pts.append(p)
		q = scriptOp.appendPoly(4, closed=True, addPoints=False)
		for k in range(4):
			q[k].point = pts[k]
	return
'''

def edge_mold(gname, n, zexpr, count_expr):
	g = comp.op(gname)
	md = make(textDAT, 'edgemold_script', -175, -150, g)
	md.par.language = 'python'
	md.text = EMOLD % (gname, n, n, zexpr)
	ms = make(scriptSOP, 'edgemold', 0, -150, g)
	setpar(ms, 'callbacks', 'edgemold_script')
	for d_ in list(ms.docked):
		if d_ is not md:
			d_.destroy()
	st_ = g.op('strip')
	if st_ is not None:
		st_.render = st_.display = False
	ms.render = ms.display = True
	ms.cook(force=True)
	setexpr(g, 'numinstances', count_expr)
	if ms.numPoints != 4 * n:
		warn('%s: el molde tiene %d puntos' % (gname, ms.numPoints))

edge_mold('edges_geo', 24, '-(e + 1.0)', "max(1, int(op('cdata')['count']))")
edge_mold('curve_edges_geo', 240, '1.0 + e', "max(1, int(op('cdata')['ncurve']))")

def short_copy(src, name, dx):
	s_ = comp.op(src)
	g = comp.op(name)
	if g is None:
		g = comp.copy(s_, name=name)
		g.nodeX, g.nodeY = s_.nodeX + dx, s_.nodeY
	md = g.op('curve_mold_script')
	tx = md.text
	if 'NL = 8' in tx:
		tx = tx.replace('NL = 8', 'NL = 1')
		tx = tx.replace('lv / float(NL), 10.0)', 'lv / float(NL), 20.0)').replace('(float(j), y, 10.0 + fl)', '(float(j), y, 20.0 + fl)')
		md.text = tx
	g.op('curve_mold').cook(force=True)
	if g.op('curve_mold').numPoints != 65 * 4:
		warn('%s: el molde tiene %d puntos' % (name, g.op('curve_mold').numPoints))
	setexpr(g, 'numinstances', "max(1, int(op('cdata')['nflat']))")
	setexpr(s_, 'numinstances', "max(1, int(op('cdata')['ncurve']) - int(op('cdata')['nflat']))")
	return g

comp.op('cdata').cook(force=True)
short_copy('curve_geo', 'curve_geo2', 175)
short_copy('curve_shadow_geo', 'curve_shadow_geo2', 175)
setpar(comp.op('shadow_render'), 'geometry', 'shadow_geo curve_shadow_geo2 curve_shadow_geo')

# ---------------------------------------------------------------------------
# 7. Orden de dibujo
# ---------------------------------------------------------------------------
for gn in ('fill_geo', 'curve_geo', 'curve_geo2'):
	g = comp.op(gn)
	if g is not None:
		setexpr(g, 'drawpriority', "op('util').module.fill_prio(parent())")

# ---------------------------------------------------------------------------
# 8. Cierre
# ---------------------------------------------------------------------------
try:
	comp.op('audiomod').module.relink(comp)
except Exception as e:
	warn('audiomod.relink: %s' % e)
for n_ in ('vol_tex', 'shape_tex', 'cdata', 'camdata', 'ustat', 'udyn', 'ucam', 'ring_tex', 'vbox_tex', 'tree_tex', 'street_tex'):
	o = comp.op(n_)
	if o is not None:
		o.cook(force=True)
comp.clearScriptErrors(recurse=True)
print('%s: hecho' % TAG)
