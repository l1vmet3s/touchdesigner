# building3D — build1: motor (fase 1). Categoría 3D: un solo edificio procedural, salida premultiplicada.
# Ejecutar DENTRO del COMP (Text DAT build1 → Run Script). Idempotente; conserva los valores del panel.
#
#   geo_data (Script TOP): gramática de volúmenes en numpy (presets, plantas con forma, retranqueos, núcleos,
#            podios, puentes) → malla + aristas en una textura; solo cocina al cambiar la página Building
#   fill_geo:  molde de 256 triángulos instanciado por lotes; fill_mat lee los vértices de geo_data
#   edges_geo: una tira por arista; edges_mat ensancha en px, oculta las aristas lisas que no son silueta
#   cam1: Isometric / Axonometric / Elevation / Perspective con encuadre automático al edificio
#   render1 (fondo transparente) → null_out → out1  (premultiplicado)

comp = me.parent()

def setpar(o, name, val):
	p = getattr(o.par, name, None)
	if p is None:
		print('build1: AVISO, {} no tiene par {}'.format(o.path, name))
		return None
	try:
		p.val = val
	except Exception as e:
		print('build1: AVISO, {}.{} = {!r}: {}'.format(o.path, name, val, e))
	return p

def setexpr(o, name, expr):
	p = getattr(o.par, name, None)
	if p is None:
		print('build1: AVISO, {} no tiene par {}'.format(o.path, name))
		return
	p.expr = expr
	p.mode = ParMode.EXPRESSION

def setmenu(o, name, want):
	"""Menú nativo: el primer token que contenga alguno de los textos de want (avisa si no)."""
	p = getattr(o.par, name, None)
	if p is None:
		print('build1: AVISO, {} no tiene par {}'.format(o.path, name))
		return
	for w in want:
		for t in p.menuNames:
			if w == t or (w.startswith('~') and w[1:] in t):
				p.val = t
				return
	print('build1: AVISO, {}.{} sin {} en {}'.format(o.path, name, want, list(p.menuNames)))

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
			elif p.isMenu and str(val) not in p.menuNames:
				print('restore: %s=%r ya no es válido, queda %r' % (name, val, p.val))
			elif p.isMenu:
				p.val = str(val)
			else:
				p.val = val
		except Exception as e:
			print('restore: AVISO', name, e)

# ---------------------------------------------------------------------------
# 1. Parámetros
# ---------------------------------------------------------------------------
PAGES = ('Building', 'Camera', 'Style', 'Output')
saved = snapshot(PAGES)
for pg in list(comp.customPages):
	if pg.name in PAGES:
		pg.destroy()

def num(page, name, label, default, lo, hi, clamp=(True, False), kind='Float'):
	p = (page.appendInt if kind == 'Int' else page.appendFloat)(name, label=label)[0]
	p.default = p.val = default
	p.normMin, p.normMax = lo, hi
	p.min, p.max = lo, hi
	p.clampMin, p.clampMax = clamp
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

def rgba(page, name, label, vals, alpha=True):
	ps = (page.appendRGBA if alpha else page.appendRGB)(name, label=label)
	for p, v in zip(ps, vals):
		p.default = p.val = v
	return ps

PRESETS = ['random', 'slab', 'tower', 'podium', 'twin', 'stepped', 'ziggurat', 'curved', 'cluster']
pb = comp.appendCustomPage('Building')
pmenu(pb, 'Preset', 'Preset', PRESETS, ['Random', 'Slab', 'Tower', 'Podium + Tower', 'Twin Towers', 'Stepped', 'Ziggurat', 'Curved', 'Cluster'], 'cluster')
num(pb, 'Seed', 'Seed', 1, 0, 999, (True, False), 'Int')
num(pb, 'Floors', 'Floors', 24, 2, 80, (True, False), 'Int')
num(pb, 'Floorheight', 'Floor Height (m)', 3.2, 2.5, 5.0, (True, True))
num(pb, 'Width', 'Width (m)', 36, 8, 90, (True, False))
num(pb, 'Depth', 'Depth (m)', 16, 6, 60, (True, False))
num(pb, 'Complexity', 'Complexity', 0.7, 0, 1, (True, True))
num(pb, 'Setbacks', 'Setbacks', 0.5, 0, 1, (True, True))
toggle(pb, 'Floorlines', 'Floor Lines', True)
for nm, lb, dv in (('Chbox', 'Box Chance', 1.0), ('Chchamfer', 'Chamfer Chance', 0.5), ('Chrounded', 'Rounded Chance', 0.5),
				   ('Chround', 'Round Chance', 0.3), ('Choval', 'Oval Chance', 0.2), ('Chl', 'L Chance', 0.4), ('Chcurved', 'Curved Chance', 0.3)):
	num(pb, nm, lb, dv, 0, 1, (True, True))

VIEWS = ['iso', 'axo', 'elevation', 'persp']
pc = comp.appendCustomPage('Camera')
pmenu(pc, 'View', 'View', VIEWS, ['Isometric', 'Axonometric', 'Elevation', 'Perspective'], 'iso')
num(pc, 'Azimuth', 'Azimuth', 45, -180, 180, (False, False))
num(pc, 'Elevation', 'Elevation', 30, 0, 85, (True, True))
num(pc, 'Fov', 'FOV (Perspective)', 35, 10, 100, (True, True))
num(pc, 'Zoom', 'Zoom', 1.0, 0.2, 5, (True, False))
num(pc, 'Panx', 'Pan X', 0, -1, 1, (False, False))
num(pc, 'Pany', 'Pan Y', 0, -1, 1, (False, False))
comp.par.Elevation.enableExpr = "me.par.View.eval() in ('axo', 'persp')"
comp.par.Fov.enableExpr = "me.par.View.eval() == 'persp'"

ps = comp.appendCustomPage('Style')
pmenu(ps, 'Style', 'Style', ['line', 'shaded'], ['Line', 'Shaded'], 'shaded')
rgba(ps, 'Fillcolor', 'Fill Color (Line)', (0.97, 0.96, 0.93, 1.0))
rgba(ps, 'Basecolor', 'Base Color (Shaded)', (0.92, 0.9, 0.86), alpha=False)
num(ps, 'Shade', 'Shade Amount', 0.85, 0, 1, (True, True))
num(ps, 'Lightaz', 'Light Azimuth', 20, -180, 180, (False, False))
num(ps, 'Lightel', 'Light Elevation', 50, 0, 90, (True, True))
rgba(ps, 'Linecolor', 'Line Color', (0.06, 0.06, 0.06, 1.0))
num(ps, 'Linewidth', 'Line Width (px)', 1.5, 0, 6, (True, False))
comp.par.Fillcolorr.enableExpr = "me.par.Style.eval() == 'line'"
comp.par.Basecolorr.enableExpr = "me.par.Style.eval() == 'shaded'"
comp.par.Shade.enableExpr = "me.par.Style.eval() == 'shaded'"

po = comp.appendCustomPage('Output')
pmenu(po, 'Outres', 'Resolution', ['project', 'custom'], ['Project', 'Custom'], 'project')
for p, v in zip(po.appendInt('Outsize', label='Custom Size', size=2), (1280, 720)):
	p.default = p.val = v
	p.clampMin = True
	p.min = p.normMin = 16
	p.normMax = 3840
comp.par.Outsize1.enableExpr = "me.par.Outres.eval() == 'custom'"
num(po, 'Antialias', 'Antialias', 4, 1, 8, (True, True), 'Int')
restore(saved)

# ---------------------------------------------------------------------------
# 2. util: valores para uniforms, cámara y encuadre (Python solo en expresiones; recocinan al cambiar algo)
# ---------------------------------------------------------------------------
UTIL = '''# util: cámara con encuadre automático, resoluciones y datos de la malla para los uniforms.
import math


def project_size():
	win = op('/perform')
	c = win.par.winop.eval() if win is not None else None
	if c is not None and hasattr(c.par, 'w'):
		return int(c.par.w.eval()), int(c.par.h.eval())
	return 1280, 720


def out_size(comp):
	if comp.par.Outres.eval() == 'custom':
		return int(comp.par.Outsize1.eval()), int(comp.par.Outsize2.eval())
	return project_size()


def info(comp, key, default=0.0):
	t = comp.op('geo_info')
	try:
		return float(t[key, 1].val)
	except Exception:
		return default


def view_angles(comp):
	p = comp.par
	v = p.View.eval()
	az = p.Azimuth.eval()
	if v == 'iso':
		return az, math.degrees(math.atan(1 / math.sqrt(2))), True
	if v == 'elevation':
		return az, 0.0, True
	return az, p.Elevation.eval(), v != 'persp'


def basis(az, el):
	a, e = math.radians(az), math.radians(el)
	d = (math.sin(a) * math.cos(e), math.sin(e), math.cos(a) * math.cos(e))
	r = (math.cos(a), 0.0, -math.sin(a))
	u = (d[1] * r[2] - d[2] * r[1], d[2] * r[0] - d[0] * r[2], d[0] * r[1] - d[1] * r[0])
	return d, r, u


def dot(a, b):
	return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def cam(comp):
	"""(posición, objetivo, orthowidth, near, far, orto) encuadrando la caja del edificio."""
	p = comp.par
	az, el, ortho = view_angles(comp)
	d, r, u = basis(az, el)
	lo = [info(comp, k, -1.0) for k in ('minx', 'miny', 'minz')]
	hi = [info(comp, k, 1.0) for k in ('maxx', 'maxy', 'maxz')]
	c = [(lo[i] + hi[i]) * 0.5 for i in range(3)]
	R = max(1.0, 0.5 * math.sqrt(sum((hi[i] - lo[i]) ** 2 for i in range(3))))
	corners = [(x, y, z) for x in (lo[0], hi[0]) for y in (lo[1], hi[1]) for z in (lo[2], hi[2])]
	q = [(dot([k[i] - c[i] for i in range(3)], r), dot([k[i] - c[i] for i in range(3)], u),
		  dot([k[i] - c[i] for i in range(3)], d)) for k in corners]
	w, h = out_size(comp)
	asp = w / max(1.0, h)
	zoom = max(0.05, p.Zoom.eval())
	margin = 1.12
	xm = (min(k[0] for k in q) + max(k[0] for k in q)) * 0.5
	ym = (min(k[1] for k in q) + max(k[1] for k in q)) * 0.5
	if ortho:
		hx = max(abs(k[0] - xm) for k in q)
		hy = max(abs(k[1] - ym) for k in q)
		ow = 2.0 * max(hx, hy * asp) * margin / zoom
		oh = ow / asp
		tx = xm + p.Panx.eval() * ow * 0.5
		ty = ym + p.Pany.eval() * oh * 0.5
		t = [c[i] + r[i] * tx + u[i] * ty for i in range(3)]
		dist = 4.0 * R
		pos = [t[i] + d[i] * dist for i in range(3)]
		return pos, t, ow, max(0.1, dist - 2.5 * R), dist + 2.5 * R, True
	th = math.tan(math.radians(p.Fov.eval()) * 0.5)
	tv = th / asp
	dist = max(max(k[2] + abs(k[0] - xm) / th * margin, k[2] + abs(k[1] - ym) / tv * margin) for k in q) / zoom
	t = [c[i] + r[i] * (xm + p.Panx.eval() * dist * th) + u[i] * (ym + p.Pany.eval() * dist * tv) for i in range(3)]
	pos = [t[i] + d[i] * dist for i in range(3)]
	return pos, t, 2.0 * dist * th, max(0.1, dist - 2.5 * R), dist + 2.5 * R, False


def cam_pos(comp, i):
	return cam(comp)[0][i]


def cam_target(comp, i):
	return cam(comp)[1][i]


def cam_val(comp, k):
	return cam(comp)[k]


def px_world(comp):
	"""Tamaño de un píxel en el mundo: absoluto en orto, por unidad de distancia en perspectiva."""
	w, h = out_size(comp)
	_, _, ow, _, _, ortho = cam(comp)
	if ortho:
		return ow / max(1, w)
	return 2.0 * math.tan(math.radians(comp.par.Fov.eval()) * 0.5) / max(1, w)


def light(comp, i):
	az = math.radians(comp.par.Lightaz.eval())
	el = math.radians(comp.par.Lightel.eval())
	return (math.cos(el) * math.sin(az), math.sin(el), math.cos(el) * math.cos(az))[i]
'''
ut = make(textDAT, 'util', -775, 600)
ut.par.language = 'python'
ut.text = UTIL
U = "op('util').module."
P = 'parent().par.'

# ---------------------------------------------------------------------------
# 3. Geometría en numpy → textura (solo al cambiar la página Building)
# ---------------------------------------------------------------------------
GEO = '''__GEO__'''
gi = make(tableDAT, 'geo_info', -600, 300)
gd = make(textDAT, 'geo_script', -775, 300)
gd.par.language = 'python'
gd.text = GEO
gt = make(scriptTOP, 'geo_data', -425, 300)
setpar(gt, 'callbacks', 'geo_script')
for d in list(gt.docked):
	if d is not gd:
		d.destroy()
setpar(gt, 'format', 'rgba32float')
gt.cook(force=True)

# ---------------------------------------------------------------------------
# 4. Shaders
# ---------------------------------------------------------------------------
FILL_V = '''// fill_mat (vertex): una instancia = un lote de 256 triángulos; el molde da (esquina, nº en el lote)
uniform sampler2D sGeo;
uniform vec4 uGeo;      // x = filas de vértices (Rv), y = nº de triángulos, z = triángulos por lote
out vec3 vNrm;          // normal en el mundo
flat out float vMat;
void main()
{
	vec3 t = TDPos();
	int k = int(t.x + 0.5);
	int i = TDInstanceID() * int(uGeo.z + 0.5) + int(t.y + 0.5);
	if (i >= int(uGeo.y + 0.5))
	{
		gl_Position = vec4(2.0, 2.0, 2.0, 1.0);
		vNrm = vec3(0.0);
		vMat = 0.0;
		return;
	}
	int vi = 3 * i + k;
	ivec2 c = ivec2(vi % 1024, vi / 1024);
	vec4 P = texelFetch(sGeo, c, 0);
	vec4 N = texelFetch(sGeo, c + ivec2(0, int(uGeo.x + 0.5)), 0);
	vNrm = N.xyz;
	vMat = P.w;
	gl_Position = uTDMats[TDCameraIndex()].proj * (uTDMats[TDCameraIndex()].cam * vec4(P.xyz, 1.0));
}
'''
FILL_P = '''// fill_mat (pixel): Line = relleno plano (tapa lo de detrás); Shaded = tono por orientación (luz fija en el mundo)
uniform vec4 uStyle;    // x = estilo (0 Line, 1 Shaded), y = Shade Amount
uniform vec4 uFill;
uniform vec4 uBase;
uniform vec4 uLight;    // xyz = dirección de la luz
in vec3 vNrm;
flat in float vMat;
layout(location = 0) out vec4 oFragColor;
void main()
{
	TDCheckDiscard();
	vec4 c;
	if (uStyle.x < 0.5)
		c = vec4(uFill.rgb * uFill.a, uFill.a);
	else
	{
		vec3 n = normalize(vNrm);
		float l = 0.3 + 0.7 * max(dot(n, normalize(uLight.xyz)), 0.0);
		c = vec4(uBase.rgb * mix(1.0, l, uStyle.y), 1.0);
	}
	oFragColor = TDOutputSwizzle(c);
}
'''
EDGE_V = '''// edges_mat (vertex): una instancia = una arista; tira ensanchada en px de pantalla.
// Tipo 0 = viva (siempre), 1 = de superficie curva (solo si es silueta: sus dos caras miran a lados distintos),
// 2 = línea de planta (Floor Lines)
uniform sampler2D sGeo;
uniform vec4 uGeo;      // x = Rv, y = Re, z = nº de aristas, w = Floor Lines
uniform vec4 uEdge;     // x = ancho (px), y = sesgo hacia la cámara (px), z = orto, w = px en el mundo
uniform vec4 uRes;
out vec2 vData;         // x = px de través (con signo), y = medio ancho
vec2 toPx(vec4 c) { return c.xy / c.w * uRes.xy * 0.5; }
void main()
{
	int i = TDInstanceID();
	int Rv = int(uGeo.x + 0.5), Re = int(uGeo.y + 0.5);
	ivec2 ci = ivec2(i % 1024, 2 * Rv + i / 1024);
	vec4 A = texelFetch(sGeo, ci, 0);
	vec4 B = texelFetch(sGeo, ci + ivec2(0, Re), 0);
	vec3 N1 = texelFetch(sGeo, ci + ivec2(0, 2 * Re), 0).xyz;
	vec3 N2 = texelFetch(sGeo, ci + ivec2(0, 3 * Re), 0).xyz;
	mat4 C = uTDMats[TDCameraIndex()].cam, Pm = uTDMats[TDCameraIndex()].proj;
	vec4 va = C * vec4(A.xyz, 1.0);
	vec4 vb = C * vec4(B.xyz, 1.0);
	int kind = int(A.w + 0.5);
	bool ortho = uEdge.z > 0.5;
	bool hide = i >= int(uGeo.z + 0.5) || uEdge.x <= 0.0 || (kind == 2 && uGeo.w < 0.5);
	if (kind == 1)
	{
		vec3 toCam = ortho ? vec3(0.0, 0.0, 1.0) : -0.5 * (va.xyz + vb.xyz);
		float f1 = dot(mat3(C) * N1, toCam), f2 = dot(mat3(C) * N2, toCam);
		if (f1 * f2 > 0.0)
			hide = true;
	}
	if (hide)
	{
		gl_Position = vec4(2.0, 2.0, 2.0, 1.0);
		vData = vec2(0.0);
		return;
	}
	// sesgo hacia la cámara en el espacio de la cámara, en px a la distancia de cada extremo
	float pa = ortho ? uEdge.w : uEdge.w * max(-va.z, 0.01);
	float pb = ortho ? uEdge.w : uEdge.w * max(-vb.z, 0.01);
	va.xyz += (ortho ? vec3(0.0, 0.0, 1.0) : normalize(-va.xyz)) * pa * uEdge.y;
	vb.xyz += (ortho ? vec3(0.0, 0.0, 1.0) : normalize(-vb.xyz)) * pb * uEdge.y;
	vec4 ca = Pm * va;
	vec4 cb = Pm * vb;
	vec3 P0 = TDPos();
	float u = clamp(P0.x + 0.5, 0.0, 1.0);
	float side = P0.y > 0.0 ? 1.0 : -1.0;
	vec2 dir = toPx(cb) - toPx(ca);
	dir = dot(dir, dir) > 1e-8 ? normalize(dir) : vec2(1.0, 0.0);
	float hw = uEdge.x * 0.5 + 1.0;
	vec4 c0 = mix(ca, cb, u);
	vec2 off = vec2(-dir.y, dir.x) * side * hw + dir * (u * 2.0 - 1.0) * hw * 0.5;
	c0.xy += off / (uRes.xy * 0.5) * c0.w;
	gl_Position = c0;
	vData = vec2(side * hw, hw);
}
'''
EDGE_P = '''// edges_mat (pixel): borde suave de 1 px; premultiplicado
uniform vec4 uLineCol;
in vec2 vData;
layout(location = 0) out vec4 oFragColor;
void main()
{
	TDCheckDiscard();
	float a = clamp(vData.y - abs(vData.x), 0.0, 1.0) * uLineCol.a;
	if (a < 0.002) discard;
	oFragColor = TDOutputSwizzle(vec4(uLineCol.rgb * a, a));
}
'''

def shader(name, text, x, y):
	d = make(textDAT, name, x, y)
	d.par.language = 'glsl'
	d.text = text
	return d

def uniforms(g, items):
	g.seq.vec.numBlocks = len(items)
	for i, (uname, exprs) in enumerate(items):
		setpar(g, 'vec%dname' % i, uname)
		for cn in 'xyzw':
			pv = getattr(g.par, 'vec%dvalue%s' % (i, cn))
			pv.mode = ParMode.CONSTANT
			pv.val = 0
		for cn, e in zip('xyzw', exprs):
			if e is not None:
				setexpr(g, 'vec%dvalue%s' % (i, cn), e)

def samplers(m, items):
	m.seq.sampler.numBlocks = len(items)
	for i, (sname, top) in enumerate(items):
		setpar(m, 'sampler%dname' % i, sname)
		setpar(m, 'sampler%dtop' % i, top)

def material(name, vtext, ptext, x, y):
	v = shader(name + '_vertex', vtext, x, y + 150)
	p = shader(name + '_pixel', ptext, x + 175, y + 150)
	m = make(glslMAT, name, x, y)
	setpar(m, 'vdat', v.name)
	setpar(m, 'pdat', p.name)
	setpar(m, 'blending', True)
	setpar(m, 'srcblend', 'one')
	setpar(m, 'destblend', 'omsa')
	for d in list(m.docked):
		if d not in (v, p):
			d.destroy()
	return m

TRI_BATCH = 256
RES = (U + 'out_size(parent())[0]', U + 'out_size(parent())[1]')

fm = material('fill_mat', FILL_V, FILL_P, -425, 600)
samplers(fm, [('sGeo', 'geo_data')])
uniforms(fm, [('uGeo', (U + 'info(parent(), "rv")', U + 'info(parent(), "tris")', str(TRI_BATCH))),
			  ('uStyle', ("['line', 'shaded'].index(%sStyle.eval())" % P, P + 'Shade')),
			  ('uFill', tuple(P + 'Fillcolor' + c for c in 'rgba')),
			  ('uBase', tuple(P + 'Basecolor' + c for c in 'rgb')),
			  ('uLight', tuple(U + 'light(parent(), %d)' % i for i in range(3)))])
setpar(fm, 'cullface', 'neither')

em = material('edges_mat', EDGE_V, EDGE_P, 275, 600)
samplers(em, [('sGeo', 'geo_data')])
uniforms(em, [('uGeo', (U + 'info(parent(), "rv")', U + 'info(parent(), "re")', U + 'info(parent(), "edges")', 'float(%sFloorlines)' % P)),
			  ('uEdge', (P + 'Linewidth', '1.5', 'float(%scam_val(parent(), 5))' % U, U + 'px_world(parent())')),
			  ('uRes', RES),
			  ('uLineCol', tuple(P + 'Linecolor' + c for c in 'rgba'))])
setpar(em, 'cullface', 'neither')
setpar(em, 'depthwriting', False)

# relleno: molde de TRI_BATCH triángulos sueltos; punto = (esquina 0..2, nº en el lote, 0)
TRIS = '''# tris: molde del relleno, %d triángulos sueltos (solo cocina una vez)
def onSetupParameters(scriptOp):
	return


def onPulse(par):
	return


def onCook(scriptOp):
	scriptOp.clear()
	for j in range(%d):
		poly = scriptOp.appendPoly(3, closed=True, addPoints=True)
		for k in range(3):
			poly[k].point.P = (float(k), float(j), 0.0)
	return
''' % (TRI_BATCH, TRI_BATCH)
fg = make(geometryCOMP, 'fill_geo', -425, 0)
for o in list(fg.children):
	if o.name not in ('tris', 'tris_script'):
		o.destroy()
tsd = make(textDAT, 'tris_script', -175, 0, fg)
tsd.par.language = 'python'
tsd.text = TRIS
tso = make(scriptSOP, 'tris', 0, 0, fg)
setpar(tso, 'callbacks', 'tris_script')
for d in list(tso.docked):
	if d is not tsd:
		d.destroy()
tso.render = tso.display = True
setpar(fg, 'material', 'fill_mat')
setpar(fg, 'instancing', True)
setpar(fg, 'instancecountmode', 'manual')
setexpr(fg, 'numinstances', 'max(1, -(-int(%sinfo(parent(), "tris")) // %d))' % (U, TRI_BATCH))
setpar(fg, 'drawpriority', 1)

eg = make(geometryCOMP, 'edges_geo', 275, 0)
for o in list(eg.children):
	if o.name != 'strip':
		o.destroy()
st = make(rectangleSOP, 'strip', 0, 0, eg)
setpar(st, 'sizex', 1.0)
setpar(st, 'sizey', 1.0)
st.render = st.display = True
setpar(eg, 'material', 'edges_mat')
setpar(eg, 'instancing', True)
setpar(eg, 'instancecountmode', 'manual')
setexpr(eg, 'numinstances', 'max(1, int(%sinfo(parent(), "edges")))' % U)
setpar(eg, 'drawpriority', 0)

# ---------------------------------------------------------------------------
# 5. Cámara y render
# ---------------------------------------------------------------------------
tg = make(nullCOMP, 'cam_target', 625, 150)
for i, a in enumerate('xyz'):
	setexpr(tg, 't' + a, U + 'cam_target(parent(), %d)' % i)
cam = make(cameraCOMP, 'cam1', 625, 0)
for i, a in enumerate('xyz'):
	setexpr(cam, 't' + a, U + 'cam_pos(parent(), %d)' % i)
setpar(cam, 'lookat', 'cam_target')
setexpr(cam, 'projection', "'ortho' if %scam_val(parent(), 5) else 'perspective'" % U)
setexpr(cam, 'fov', P + 'Fov')
setexpr(cam, 'orthowidth', U + 'cam_val(parent(), 2)')
setexpr(cam, 'near', U + 'cam_val(parent(), 3)')
setexpr(cam, 'far', U + 'cam_val(parent(), 4)')
rd = make(renderTOP, 'render1', 800, 0)
setpar(rd, 'geometry', 'fill_geo edges_geo')
setpar(rd, 'camera', 'cam1')
setpar(rd, 'lights', '')
setpar(rd, 'bgcolora', 0.0)
setpar(rd, 'outputresolution', 'custom')
setexpr(rd, 'resolutionw', RES[0])
setexpr(rd, 'resolutionh', RES[1])
setexpr(rd, 'antialias', "{1: 'aa1', 2: 'aa2', 4: 'aa4', 8: 'aa8'}.get(min((1, 2, 4, 8), key=lambda v: abs(v - %sAntialias.eval())), 'aa4')" % P)
setpar(rd, 'format', 'rgba16float')
no = make(nullTOP, 'null_out', 975, 0)
no.inputConnectors[0].connect(rd)
o1 = make(outTOP, 'out1', 1150, 0)
o1.inputConnectors[0].connect(no)
comp.par.opviewer = './null_out'
print('build1: OK  tris=%s edges=%s preset=%s' % (gi['tris', 1], gi['edges', 1], gi['preset', 1]))
