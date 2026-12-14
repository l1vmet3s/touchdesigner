# floraGEN — build1: motor (fase 1). Categoría GEN: ilustración botánica, salida premultiplicada con fondo transparente.
# Ejecutar DENTRO del COMP (Text DAT build1 → Run Script). Idempotente; conserva los valores del panel.
# build1.py se monta desde build1_src.py + geo_script.py con assemble.py (ver builds/floraGEN/diseno.md).
#
#   geo_data (Script TOP): la planta en numpy como piezas colocadas en 3D: tallos (cápsulas encadenadas) y piezas
#            planas (hojas, pétalos, centros) → textura; solo cocina al cambiar las páginas Plant / Leaves / Flowers /
#            Ground. Cada pieza guarda su nacimiento (0–1) para crecer en la fase 2
#   caps_geo / cards_geo: un quad por cápsula / pieza, dibujado en px con contorno a tinta, nervios y rayado
#   caps_depth / cards_depth: pasada previa solo de profundidad (lo de delante tapa aunque el relleno sea transparente)
#   cam1: Ortho / Perspective girando alrededor de la planta (Azimuth) con encuadre fijo al girar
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
PAGES = ('Plant', 'Leaves', 'Flowers', 'Ground', 'Camera', 'Style', 'Output')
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

pp = comp.appendCustomPage('Plant')
num(pp, 'Seed', 'Seed', 7, 0, 999, (True, False), 'Int')
num(pp, 'Stems', 'Stems', 3, 1, 12, (True, True), 'Int')
num(pp, 'Height', 'Height', 1.0, 0.2, 3, (True, False))
num(pp, 'Spread', 'Spread', 1.0, 0, 3, (True, False))
num(pp, 'Curve', 'Curve', 0.5, 0, 2, (True, False))
num(pp, 'Lean', 'Lean (deg)', 15, 0, 60, (True, True))
num(pp, 'Stemwidth', 'Stem Width', 1.0, 0.2, 4, (True, False))

pl = comp.appendCustomPage('Leaves')
toggle(pl, 'Leaves', 'Leaves', True)
pmenu(pl, 'Arrangement', 'Arrangement', ['alternate', 'opposite', 'basal'], ['Alternate', 'Opposite', 'Basal'], 'alternate')
num(pl, 'Leafcount', 'Leaf Count', 6, 1, 24, (True, True), 'Int')
LSH = ['oval', 'lance', 'round', 'heart', 'blade', 'clover3', 'clover4']
pmenu(pl, 'Leafshape', 'Shape', LSH, ['Oval', 'Lanceolate', 'Round', 'Heart', 'Blade', 'Clover 3', 'Clover 4'], 'oval')
num(pl, 'Leafsize', 'Size', 1.0, 0.2, 3, (True, False))
num(pl, 'Leafvariation', 'Size Variation', 0.3, 0, 1, (True, True))
num(pl, 'Petiole', 'Petiole', 0.3, 0, 1.5, (True, False))
num(pl, 'Leafangle', 'Angle (deg)', 50, 5, 120, (True, True))
num(pl, 'Leafdroop', 'Droop', 0.2, 0, 1.5, (True, False))
num(pl, 'Leaffacing', 'Facing', 0.6, 0, 1, (True, True))
pmenu(pl, 'Leafdetail', 'Detail', ['none', 'midrib', 'veins', 'hatch'], ['None', 'Midrib', 'Veins', 'Hatch'], 'veins')

pf = comp.appendCustomPage('Flowers')
toggle(pf, 'Flowers', 'Flowers', True)
num(pf, 'Flowerchance', 'Chance', 0.7, 0, 1, (True, True))
num(pf, 'Petals', 'Petals', 5, 3, 24, (True, True), 'Int')
PSH = ['oval', 'round', 'pointed', 'heart']
pmenu(pf, 'Petalshape', 'Petal Shape', PSH, ['Oval', 'Round', 'Pointed', 'Notched'], 'round')
num(pf, 'Petalsize', 'Petal Size', 1.0, 0.2, 3, (True, False))
num(pf, 'Cup', 'Cup', 0.2, 0, 1, (True, True))
num(pf, 'Flowerfacing', 'Facing', 0.8, 0, 1, (True, True))
num(pf, 'Facingjitter', 'Facing Jitter', 0.3, 0, 1, (True, True))
num(pf, 'Centersize', 'Center Size', 0.5, 0, 1.5, (True, False))
pmenu(pf, 'Petaldetail', 'Detail', ['none', 'hatch', 'veins'], ['None', 'Hatch', 'Veins'], 'hatch')

pg = comp.appendCustomPage('Ground')
pmenu(pg, 'Ground', 'Ground', ['none', 'line'], ['None', 'Line'], 'line')
num(pg, 'Groundwidth', 'Width', 1.0, 0.2, 3, (True, False))
comp.par.Groundwidth.enableExpr = "me.par.Ground.eval() != 'none'"

pc = comp.appendCustomPage('Camera')
pmenu(pc, 'Projection', 'Projection', ['ortho', 'persp'], ['Orthographic', 'Perspective'], 'ortho')
num(pc, 'Azimuth', 'Azimuth', 0, -180, 180, (False, False))
num(pc, 'Elevation', 'Elevation', 6, -30, 85, (True, True))
num(pc, 'Fov', 'FOV (Perspective)', 30, 10, 100, (True, True))
num(pc, 'Zoom', 'Zoom', 1.0, 0.2, 5, (True, False))
num(pc, 'Panx', 'Pan X', 0, -1, 1, (False, False))
num(pc, 'Pany', 'Pan Y', 0, -1, 1, (False, False))
comp.par.Fov.enableExpr = "me.par.Projection.eval() == 'persp'"

ps = comp.appendCustomPage('Style')
pmenu(ps, 'Style', 'Style', ['line', 'fill'], ['Line', 'Fill'], 'line')
rgba(ps, 'Inkcolor', 'Ink Color', (0.13, 0.55, 0.24, 1.0))
num(ps, 'Linewidth', 'Line Width (px)', 1.5, 0.5, 6, (True, False))
num(ps, 'Detailwidth', 'Detail Width', 0.7, 0.2, 1.5, (True, False))
rgba(ps, 'Papercolor', 'Paper (inside, Line)', (0.93, 0.93, 0.91, 0.0))
rgba(ps, 'Stemcolor', 'Stem Color', (0.36, 0.58, 0.3), alpha=False)
rgba(ps, 'Leafcolor', 'Leaf Color', (0.45, 0.7, 0.35), alpha=False)
rgba(ps, 'Petalcolor', 'Petal Color', (0.96, 0.62, 0.78), alpha=False)
rgba(ps, 'Centercolor', 'Center Color', (0.98, 0.8, 0.25), alpha=False)
comp.par.Papercolorr.enableExpr = "me.par.Style.eval() == 'line'"
for n in ('Stemcolorr', 'Leafcolorr', 'Petalcolorr', 'Centercolorr'):
	getattr(comp.par, n).enableExpr = "me.par.Style.eval() == 'fill'"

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
# 2. util: cámara (encuadre de un cilindro alrededor de la planta: girar no cambia el tamaño), resoluciones
# ---------------------------------------------------------------------------
UTIL = '''# util: cámara con encuadre automático, resoluciones y datos de la planta para los uniforms.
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
	# la geometría primero: si no, la cámara se evalúa con la caja de la planta anterior (un frame tarde)
	g = comp.op('geo_data')
	if g is not None:
		g.cook()
	t = comp.op('geo_info')
	try:
		return float(t[key, 1].val)
	except Exception:
		return default


def cam(comp):
	"""(posición, objetivo, orthowidth, near, far, orto)."""
	p = comp.par
	a, e = math.radians(p.Azimuth.eval()), math.radians(p.Elevation.eval())
	d = (math.sin(a) * math.cos(e), math.sin(e), math.cos(a) * math.cos(e))
	r = (math.cos(a), 0.0, -math.sin(a))
	u = (d[1] * r[2] - d[2] * r[1], d[2] * r[0] - d[0] * r[2], d[0] * r[1] - d[1] * r[0])
	cx, cz, rad = info(comp, 'cx'), info(comp, 'cz'), max(0.05, info(comp, 'rad', 0.5))
	y0, y1 = info(comp, 'ymin'), info(comp, 'ymax', 1.0)
	c = (cx, (y0 + y1) * 0.5, cz)
	hx = rad
	hy = (y1 - y0) * 0.5 * math.cos(e) + rad * abs(math.sin(e))
	w, h = out_size(comp)
	asp = w / max(1.0, h)
	zoom = max(0.05, p.Zoom.eval())
	margin = 1.12
	R = math.sqrt(rad * rad + ((y1 - y0) * 0.5) ** 2) + 0.01
	if p.Projection.eval() == 'ortho':
		ow = 2.0 * max(hx, hy * asp) * margin / zoom
		oh = ow / asp
		t = [c[i] + r[i] * p.Panx.eval() * ow * 0.5 + u[i] * p.Pany.eval() * oh * 0.5 for i in range(3)]
		dist = 4.0 * R
		return [t[i] + d[i] * dist for i in range(3)], t, ow, max(0.01, dist - 2.5 * R), dist + 2.5 * R, True
	th = math.tan(math.radians(p.Fov.eval()) * 0.5)
	tv = th / asp
	dist = max(hx / th, hy / tv) * margin / zoom + rad * 0.5
	t = [c[i] + r[i] * p.Panx.eval() * dist * th + u[i] * p.Pany.eval() * dist * tv for i in range(3)]
	return [t[i] + d[i] * dist for i in range(3)], t, 2.0 * dist * th, max(0.01, dist - 2.5 * R), dist + 2.5 * R, False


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
'''
ut = make(textDAT, 'util', -775, 600)
ut.par.language = 'python'
ut.text = UTIL
U = "op('util').module."
P = 'parent().par.'

# ---------------------------------------------------------------------------
# 3. Geometría en numpy → textura (solo al cambiar las páginas de la planta)
# ---------------------------------------------------------------------------
GEO = '''__GEO_SCRIPT__'''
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
setpar(gt, 'inputfiltertype', 'nearest')
gt.cook(force=True)

# ---------------------------------------------------------------------------
# 4. Shaders
# ---------------------------------------------------------------------------
COMMON_V = '''uniform sampler2D sGeo;
uniform vec4 uGeo;      // x = nº de cápsulas, y = Rc, z = nº de piezas, w = Rk
uniform vec4 uGrow;     // x = crecimiento 0..1 (fase 2), y = pasada (0 profundidad, 1 color)
uniform vec4 uLine;     // x = ancho de línea (px), y = orto, z = px en el mundo, w = ancho del detalle (px)
uniform vec4 uRes;
vec4 FetchK(int i, int row0) { return texelFetch(sGeo, ivec2(i % 1024, row0 + i / 1024), 0); }
'''
CAPS_V = '''// caps_mat (vertex): una instancia = un tramo de tallo (cápsula de radio variable) dibujado en px de pantalla.
// Lleva también los tramos vecinos de su cadena: el contorno no se dibuja dentro de ellos (curvas sin costuras)
''' + COMMON_V + '''noperspective out vec2 vPx;
flat out vec4 vSeg;     // a.xy, b.xy (px)
flat out vec2 vRad;     // ra, rb (px)
flat out vec4 vPrev;
flat out vec4 vNext;
flat out vec4 vNR;      // radios del anterior y del siguiente (0 = no hay)
flat out vec4 vInfo;    // x = material, y = tipo
mat4 C;
mat4 Pm;
// carga la cápsula j en px; false si no existe o aún no ha nacido
bool Cap(int j, out vec2 a, out vec2 b, out float ra, out float rb, out vec4 ca, out vec4 cb, out vec4 D)
{
	int Rc = int(uGeo.y + 0.5);
	vec4 A = FetchK(j, 0);
	vec4 B = FetchK(j, Rc);
	D = FetchK(j, 2 * Rc);
	int kind = int(mod(D.w, 4.0) + 0.5);
	float g = uGrow.x;
	if (kind == 2)
	{
		vec3 right = vec3(C[0][0], C[1][0], C[2][0]);
		vec3 c0 = A.xyz;
		A.xyz = c0 - right * B.x;
		B.xyz = c0 + right * B.x;
	}
	else
	{
		if (g <= D.x) return false;
		float f = clamp((g - D.x) / max(D.y - D.x, 1e-5), 0.0, 1.0);
		B = mix(A, B, f);
	}
	vec4 va = C * vec4(A.xyz, 1.0), vb = C * vec4(B.xyz, 1.0);
	ca = Pm * va;
	cb = Pm * vb;
	a = (ca.xy / ca.w * 0.5 + 0.5) * uRes.xy;
	b = (cb.xy / cb.w * 0.5 + 0.5) * uRes.xy;
	bool ortho = uLine.y > 0.5;
	float minr = uLine.x * 0.5 + 0.3;
	ra = max(A.w / (uLine.z * (ortho ? 1.0 : max(-va.z, 0.01))), minr);
	rb = max(B.w / (uLine.z * (ortho ? 1.0 : max(-vb.z, 0.01))), minr);
	return true;
}
void main()
{
	C = uTDMats[TDCameraIndex()].cam;
	Pm = uTDMats[TDCameraIndex()].proj;
	int i = TDInstanceID();
	vec2 a, b; float ra, rb; vec4 ca, cb, D;
	bool ok = i < int(uGeo.x + 0.5) && Cap(i, a, b, ra, rb, ca, cb, D);
	if (!ok)
	{
		gl_Position = vec4(2.0, 2.0, 2.0, 1.0);
		return;
	}
	int links = int(D.w / 4.0 + 0.01);
	vPrev = vec4(0.0); vNext = vec4(0.0); vNR = vec4(0.0);
	vec2 a2, b2; float r1, r2; vec4 c1, c2, D2;
	if ((links & 1) != 0 && Cap(i - 1, a2, b2, r1, r2, c1, c2, D2)) { vPrev = vec4(a2, b2); vNR.xy = vec2(r1, r2); }
	if ((links & 2) != 0 && Cap(i + 1, a2, b2, r1, r2, c1, c2, D2)) { vNext = vec4(a2, b2); vNR.zw = vec2(r1, r2); }
	vSeg = vec4(a, b);
	vRad = vec2(ra, rb);
	vInfo = vec4(D.z, mod(D.w, 4.0), 0.0, 0.0);
	vec3 P0 = TDPos();
	float s = P0.x > 0.0 ? 1.0 : 0.0;
	float side = P0.y > 0.0 ? 1.0 : -1.0;
	vec2 dir = b - a;
	dir = dot(dir, dir) > 1e-6 ? normalize(dir) : vec2(1.0, 0.0);
	float R = max(ra, rb) + uLine.x + 2.0;
	vec2 base = s > 0.5 ? b : a;
	vec4 c0 = s > 0.5 ? cb : ca;
	vec2 off = dir * (s * 2.0 - 1.0) * R + vec2(-dir.y, dir.x) * side * R;
	vPx = base + off;
	c0.xy += off / (uRes.xy * 0.5) * c0.w;
	// pasada de color un poco hacia la cámara: pasa la prueba contra su propia profundidad y la de sus vecinos
	if (uGrow.y > 0.5) c0.z -= 0.0005 * c0.w;
	gl_Position = c0;
}
'''
CAPS_P = '''// caps_mat (pixel): relleno + contorno a tinta en px; pasada 0 = solo profundidad (donde el centro del píxel está dentro)
uniform vec4 uGrow;
uniform vec4 uLine;
uniform vec4 uInk;
uniform vec4 uStemFill;   // relleno premultiplicado (papel en Line, color del tallo en Fill)
noperspective in vec2 vPx;
flat in vec4 vSeg;
flat in vec2 vRad;
flat in vec4 vPrev;
flat in vec4 vNext;
flat in vec4 vNR;
flat in vec4 vInfo;
layout(location = 0) out vec4 oFragColor;
float CapD(vec2 p, vec2 a, vec2 b, float ra, float rb)
{
	vec2 ba = b - a;
	float h = clamp(dot(p - a, ba) / max(dot(ba, ba), 1e-6), 0.0, 1.0);
	return length(p - a - ba * h) - mix(ra, rb, h);
}
void main()
{
	TDCheckDiscard();
	float d = CapD(vPx, vSeg.xy, vSeg.zw, vRad.x, vRad.y);
	if (uGrow.y < 0.5)
	{
		if (d > 0.0) discard;
		oFragColor = vec4(0.0);
		return;
	}
	float cov = clamp(0.5 - d, 0.0, 1.0);
	if (cov < 0.002) discard;
	float lw = uLine.x;
	float ink = clamp(d + lw + 0.5, 0.0, 1.0);
	if (vNR.x > 0.0) ink *= clamp(CapD(vPx, vPrev.xy, vPrev.zw, vNR.x, vNR.y) + lw + 0.5, 0.0, 1.0);
	if (vNR.z > 0.0) ink *= clamp(CapD(vPx, vNext.xy, vNext.zw, vNR.z, vNR.w) + lw + 0.5, 0.0, 1.0);
	if (vInfo.y > 1.5) ink = 1.0;
	vec4 ic = vec4(uInk.rgb * uInk.a, uInk.a);
	vec4 c = mix(uStemFill, ic, ink) * cov;
	oFragColor = TDOutputSwizzle(c);
}
'''
CARDS_V = '''// cards_mat (vertex): una instancia = una pieza plana (hoja, pétalo, centro) colocada en 3D; crece desde su base
''' + COMMON_V + '''out vec2 vST;           // s = a lo largo (0 base, 1 punta), t = de través (-1..1 = medio ancho)
flat out vec4 vShape;   // forma, clase, semilla, muesca
flat out float vAsp;    // largo / medio ancho
void main()
{
	int i = TDInstanceID();
	int o = 3 * int(uGeo.y + 0.5), Rk = int(uGeo.w + 0.5);
	vec4 T0 = FetchK(i, o), T1 = FetchK(i, o + Rk), T2 = FetchK(i, o + 2 * Rk), T3 = FetchK(i, o + 3 * Rk);
	float sc = clamp((uGrow.x - T3.x) / max(T3.y - T3.x, 1e-5), 0.0, 1.0);
	if (i >= int(uGeo.z + 0.5) || sc <= 0.0)
	{
		gl_Position = vec4(2.0, 2.0, 2.0, 1.0);
		return;
	}
	vec3 Uax = T1.xyz * sc, Vax = T2.xyz * sc;
	vec3 P0 = TDPos();
	float s = mix(-0.08, 1.08, P0.x + 0.5);
	float t = P0.y * 2.0 * 1.15;
	vec3 wp = T0.xyz + Uax * s + Vax * t;
	vST = vec2(s, t);
	vShape = vec4(T0.w, T1.w, T2.w, T3.z);
	vAsp = length(T1.xyz) / max(length(T2.xyz), 1e-6);
	gl_Position = uTDMats[TDCameraIndex()].proj * (uTDMats[TDCameraIndex()].cam * vec4(wp, 1.0));
	if (uGrow.y > 0.5) gl_Position.z -= 0.0005 * gl_Position.w;
}
'''
CARDS_P = '''// cards_mat (pixel): forma por función implícita (ancho según la posición a lo largo), contorno a tinta de ancho
// exacto en px (el gradiente da la escala; de canto la pieza se ve como una línea), nervios, rayado y punteado
uniform vec4 uGrow;
uniform vec4 uLine;     // x = ancho de línea, w = ancho del detalle
uniform vec4 uDetail;   // x = detalle de hojas (0 none, 1 midrib, 2 veins, 3 hatch), y = de pétalos (0 none, 1 hatch, 2 veins), z = estilo (0 Line, 1 Fill)
uniform vec4 uInk;
uniform vec4 uPaper;
uniform vec4 uLeaf;
uniform vec4 uPetal;
uniform vec4 uCenter;
in vec2 vST;
flat in vec4 vShape;
flat in float vAsp;
layout(location = 0) out vec4 oFragColor;
float Hash(float n) { return fract(sin(n * 12.9898 + 4.1414) * 43758.5453); }
float Width(int sh, float s)
{
	float x = clamp(s, 0.0, 1.0);
	if (sh == 0) return pow(sin(3.14159 * x), 0.75);
	if (sh == 1) return pow(sin(3.14159 * pow(x, 0.65)), 1.1);
	if (sh == 2 || sh == 3) return pow(sin(3.14159 * pow(x, 1.6)), 0.6);
	if (sh == 4) return pow(1.0 - x, 0.7) * clamp(x * 12.0, 0.0, 1.0) * 0.9 + 0.1 * (1.0 - x);
	return 1.0;
}
// línea en px: coverage de una línea de ancho w sobre la isolínea f = 0 (f con su gradiente)
float LineCov(float f, float w)
{
	float g = max(length(vec2(dFdx(f), dFdy(f))), 1e-6);
	return clamp(w * 0.5 + 0.5 - abs(f) / g, 0.0, 1.0);
}
void main()
{
	TDCheckDiscard();
	float s = vST.x, t = vST.y;
	int sh = int(vShape.x + 0.5), cls = int(vShape.y + 0.5);
	float asp = vAsp;
	float w = Width(sh, s);
	float f;
	if (sh == 6)
		f = length(vec2((s - 0.5) * 2.0, t)) - 1.0;
	else
	{
		f = abs(t) - w;
		f = max(f, max(-s, s - 1.0) * asp);
		if (vShape.w > 0.0)
			f = max(f, vShape.w * 0.42 - length(vec2((s - 1.0) * asp, t)));
	}
	// derivadas fuera de ramas que dependen del píxel
	float gf = max(length(vec2(dFdx(f), dFdy(f))), 1e-6);
	float gt = max(length(vec2(dFdx(t), dFdy(t))), 1e-6);
	float dpx = f / gf;
	if (uGrow.y < 0.5)
	{
		if (dpx > 0.0) discard;
		oFragColor = vec4(0.0);
		return;
	}
	float cov = clamp(0.5 - dpx, 0.0, 1.0);
	if (cov < 0.002) discard;
	float lw = uLine.x, dw = uLine.w;
	float ink = clamp(dpx + lw + 0.5, 0.0, 1.0);
	float det = 0.0;
	float inside = clamp(-dpx - lw, 0.0, 1.0);
	int ld = int(uDetail.x + 0.5), pd = int(uDetail.y + 0.5);
	float seed = vShape.z;
	if (cls == 0 && ld >= 1)
	{
		// nervio central
		det = max(det, clamp(dw * 0.5 + 0.5 - abs(t) / gt, 0.0, 1.0) * step(s, 0.93));
		if (ld >= 2)
		{
			// nervios laterales hacia la punta
			float n = 5.0 + floor(seed * 4.0);
			float q = (s - abs(t) * 0.28) * n;
			float gq = max(length(vec2(dFdx(q), dFdy(q))), 1e-6);
			float lim = ld == 3 ? 0.55 : 0.85;
			float lv = clamp(dw * 0.5 + 0.5 - abs(fract(q + 0.5) - 0.5) / gq, 0.0, 1.0);
			lv *= step(abs(t), w * lim) * step(0.04, s) * step(s, 0.92);
			if (ld == 3)
			{
				// rayado corto junto al nervio
				float q2 = (s - abs(t) * 0.5) * n * 5.0;
				float gq2 = max(length(vec2(dFdx(q2), dFdy(q2))), 1e-6);
				float hv = clamp(dw * 0.4 + 0.5 - abs(fract(q2 + 0.5) - 0.5) / gq2, 0.0, 1.0);
				lv = max(lv, hv * step(abs(t), w * (0.25 + 0.2 * Hash(floor(q2) + seed * 97.0))));
			}
			det = max(det, lv);
		}
	}
	else if (cls == 1 && pd >= 1)
	{
		// rayas en abanico desde la base del pétalo
		float m = t / (s + 0.06) * (pd == 1 ? 5.0 : 2.2) + seed * 7.0;
		float gm = max(length(vec2(dFdx(m), dFdy(m))), 1e-6);
		float lv = clamp(dw * 0.5 + 0.5 - abs(fract(m + 0.5) - 0.5) / gm, 0.0, 1.0);
		float len = pd == 1 ? 0.22 + 0.33 * Hash(floor(m) + seed * 31.0) : 0.8;
		det = lv * step(s, len) * step(pd == 1 ? 0.1 + 0.06 * Hash(floor(m) + seed * 53.0) : 0.04, s);
	}
	else if (cls == 2)
	{
		// puntos en espiral (filotaxis)
		vec2 q = vec2((s - 0.5) * 2.0, t);
		float best = 1e3;
		for (int k = 0; k < 34; k++)
		{
			float rr = sqrt((float(k) + 0.5) / 34.0) * 0.8;
			float aa = float(k) * 2.39996;
			best = min(best, length(q - rr * vec2(cos(aa), sin(aa))));
		}
		det = clamp(0.5 - (best - 0.08) / gt, 0.0, 1.0);
	}
	det *= inside;
	float lines = max(ink, det);
	vec4 fill = uPaper;
	if (uDetail.z > 0.5)
	{
		vec3 base = cls == 0 ? uLeaf.rgb : (cls == 1 ? uPetal.rgb : uCenter.rgb);
		if (!gl_FrontFacing) base *= 0.85;
		fill = vec4(base, 1.0);
	}
	vec4 ic = vec4(uInk.rgb * uInk.a, uInk.a);
	vec4 c = mix(fill, ic, lines) * cov;
	oFragColor = TDOutputSwizzle(c);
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

def material(name, vdat, pdat, x, y, depth_pass):
	m = make(glslMAT, name, x, y)
	setpar(m, 'vdat', vdat.name)
	setpar(m, 'pdat', pdat.name)
	setpar(m, 'blending', True)
	setpar(m, 'srcblend', 'one')
	setpar(m, 'destblend', 'omsa')
	setpar(m, 'cullface', 'neither')
	setpar(m, 'depthtest', True)
	setpar(m, 'depthwriting', depth_pass)
	setpar(m, 'depthfunc', 'less' if depth_pass else 'lessorequal')
	for d in list(m.docked):
		d.destroy()
	m.seq.sampler.numBlocks = 1
	setpar(m, 'sampler0name', 'sGeo')
	setpar(m, 'sampler0top', 'geo_data')
	return m

RES = (U + 'out_size(parent())[0]', U + 'out_size(parent())[1]')
col3 = lambda name: tuple(P + name + c for c in 'rgb')
STYLE = "['line', 'fill'].index(%sStyle.eval())" % P
GEOU = ('int(%sinfo(parent(), "caps"))' % U, U + 'info(parent(), "rc")', U + 'info(parent(), "cards")', U + 'info(parent(), "rk")')
LINEU = (P + 'Linewidth', 'float(%scam_val(parent(), 5))' % U, U + 'px_world(parent())', P + 'Linewidth * ' + P + 'Detailwidth')
# relleno del tallo: papel en Line, color del tallo en Fill (premultiplicado)
STEMF = tuple("(%sStemcolor%s if %sStyle.eval() == 'fill' else %sPapercolor%s * %sPapercolora)" % (P, c, P, P, c, P) for c in 'rgb') + \
	("(1.0 if %sStyle.eval() == 'fill' else %sPapercolora)" % (P, P),)
PAPER = tuple('%sPapercolor%s * %sPapercolora' % (P, c, P) for c in 'rgb') + (P + 'Papercolora',)

csv = shader('caps_vertex', CAPS_V, -250, 750)
csp = shader('caps_pixel', CAPS_P, -75, 750)
kv = shader('cards_vertex', CARDS_V, 450, 750)
kp = shader('cards_pixel', CARDS_P, 625, 750)
for name, depth in (('caps_mat', False), ('caps_depth_mat', True)):
	m = material(name, csv, csp, -250 if not depth else -75, 600, depth)
	uniforms(m, [('uGeo', GEOU), ('uGrow', ('1', '0' if depth else '1')), ('uLine', LINEU), ('uRes', RES),
				 ('uInk', tuple(P + 'Inkcolor' + c for c in 'rgba')), ('uStemFill', STEMF)])
for name, depth in (('cards_mat', False), ('cards_depth_mat', True)):
	m = material(name, kv, kp, 450 if not depth else 625, 600, depth)
	uniforms(m, [('uGeo', GEOU), ('uGrow', ('1', '0' if depth else '1')), ('uLine', LINEU), ('uRes', RES),
				 ('uDetail', ("['none', 'midrib', 'veins', 'hatch'].index(%sLeafdetail.eval())" % P,
							  "['none', 'hatch', 'veins'].index(%sPetaldetail.eval())" % P, STYLE)),
				 ('uInk', tuple(P + 'Inkcolor' + c for c in 'rgba')), ('uPaper', PAPER),
				 ('uLeaf', col3('Leafcolor')), ('uPetal', col3('Petalcolor')), ('uCenter', col3('Centercolor'))])

def quad_geo(name, mat, count_key, x, y, prio):
	g = make(geometryCOMP, name, x, y)
	for o in list(g.children):
		if o.name != 'quad':
			o.destroy()
	q = make(rectangleSOP, 'quad', 0, 0, g)
	setpar(q, 'sizex', 1.0)
	setpar(q, 'sizey', 1.0)
	q.render = q.display = True
	setpar(g, 'material', mat)
	setpar(g, 'instancing', True)
	setpar(g, 'instancecountmode', 'manual')
	setexpr(g, 'numinstances', 'max(1, int(%sinfo(parent(), "%s")))' % (U, count_key))
	setpar(g, 'drawpriority', prio)
	return g

# la pasada de profundidad se dibuja antes (drawpriority más alto = antes)
quad_geo('caps_depth', 'caps_depth_mat', 'caps', -75, 0, 11)
quad_geo('cards_depth', 'cards_depth_mat', 'cards', 625, 0, 10)
quad_geo('caps_geo', 'caps_mat', 'caps', -250, 0, 1)
quad_geo('cards_geo', 'cards_mat', 'cards', 450, 0, 0)

# ---------------------------------------------------------------------------
# 5. Cámara y render
# ---------------------------------------------------------------------------
tg = make(nullCOMP, 'cam_target', 975, 150)
for i, a in enumerate('xyz'):
	setexpr(tg, 't' + a, U + 'cam_target(parent(), %d)' % i)
cam = make(cameraCOMP, 'cam1', 975, 0)
for i, a in enumerate('xyz'):
	setexpr(cam, 't' + a, U + 'cam_pos(parent(), %d)' % i)
setpar(cam, 'lookat', 'cam_target')
setexpr(cam, 'projection', "'ortho' if %scam_val(parent(), 5) else 'perspective'" % U)
setexpr(cam, 'fov', P + 'Fov')
setexpr(cam, 'orthowidth', U + 'cam_val(parent(), 2)')
setexpr(cam, 'near', U + 'cam_val(parent(), 3)')
setexpr(cam, 'far', U + 'cam_val(parent(), 4)')
rd = make(renderTOP, 'render1', 1150, 0)
setpar(rd, 'geometry', 'caps_depth cards_depth caps_geo cards_geo')
setpar(rd, 'camera', 'cam1')
setpar(rd, 'lights', '')
setpar(rd, 'bgcolora', 0.0)
setpar(rd, 'outputresolution', 'custom')
setexpr(rd, 'resolutionw', RES[0])
setexpr(rd, 'resolutionh', RES[1])
setexpr(rd, 'antialias', "{1: 'aa1', 2: 'aa2', 4: 'aa4', 8: 'aa8'}.get(min((1, 2, 4, 8), key=lambda v: abs(v - %sAntialias.eval())), 'aa4')" % P)
setpar(rd, 'format', 'rgba16float')
no = make(nullTOP, 'null_out', 1325, 0)
no.inputConnectors[0].connect(rd)
o1 = make(outTOP, 'out1', 1500, 0)
o1.inputConnectors[0].connect(no)
comp.par.opviewer = './null_out'
print('build1: OK  caps=%s cards=%s' % (gi['caps', 1], gi['cards', 1]))
