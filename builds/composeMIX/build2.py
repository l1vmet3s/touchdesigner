# composeMIX — build2: guías en el visor del nodo (fase 2)
# Ejecutar DENTRO del COMP (Text DAT build2 → Run Script), después de build1. Idempotente.
#
#   null_out ─┐
#   in1..in4 ─┴→ glsl_guides (GLSL Multi) → null_guides        (out1 sigue siendo la composición limpia)
#
# Encima de la composición dibuja, por cada capa activa y conectada: su marco (con el recorte
# aplicado y girado con la capa), su número en la esquina superior izquierda y su ancla
# (círculo con cruz en Position). Node Viewer elige qué muestra el propio nodo.

comp = me.parent()
N = 4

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

def make(optype, name, x, y):
	o = comp.op(name)
	if o is not None and o.OPType != optype.__name__:
		o.destroy()
		o = None
	if o is None:
		o = comp.create(optype, name)
	o.nodeX, o.nodeY = x, y
	o.viewer = True
	return o

# ---------------------------------------------------------------------------
# 1. Parámetros (página Guides)
# ---------------------------------------------------------------------------
saved = {}
for pg in comp.customPages:
	if pg.name == 'Guides':
		for p in pg.pars:
			saved[p.name] = p.val
		pg.destroy()
		break

pg = comp.appendCustomPage('Guides')
p = pg.appendMenu('Viewer', label='Node Viewer')[0]
p.menuNames, p.menuLabels = ['composition', 'guides'], ['Composition', 'Guides']
p.default = p.val = 'composition'
for sub, v in zip(pg.appendRGB('Guidecolor', label='Guide Color'), (1, 1, 0)):
	sub.default = sub.val = v
p = pg.appendFloat('Guidewidth', label='Guide Width (px)')[0]
p.default = p.val = 2
p.min, p.clampMin, p.normMin, p.normMax, p.clampMax = 0.5, True, 0.5, 8, False

for name, val in saved.items():
	p = getattr(comp.par, name, None)
	if p is not None:
		try:
			p.val = val
		except Exception as e:
			print('restore: AVISO', name, e)
try:
	comp.sortCustomPages(*[n for n in ['Layer %d' % k for k in range(1, N + 1)] + ['Canvas', 'Guides', 'About']
						   if n in [pg.name for pg in comp.customPages]])
except Exception as e:
	print('build2: AVISO, no pude ordenar páginas:', e)
print('build2: parámetros OK')

# util.connected(): para no dibujar el marco de 16×16 de las entradas vacías
u = comp.op('util')
if 'def connected' not in u.text:
	u.text += '''
def connected(comp, k):
	try:
		return len(comp.inputConnectors[k - 1].connections) > 0
	except Exception:
		return False
'''

# ---------------------------------------------------------------------------
# 2. Shader
# ---------------------------------------------------------------------------
SHADER = '''// composeMIX guides: marco, número y ancla de cada capa sobre la composición (input 0).
// Inputs 1..4 = las capas (solo para su tamaño). uA/uB/uC = los mismos datos que glsl_compose.
// uE = (mostrar, -, -, -) por capa · uGuide = color rgb, grosor (px)
uniform vec4 uA0; uniform vec4 uA1; uniform vec4 uA2; uniform vec4 uA3;
uniform vec4 uB0; uniform vec4 uB1; uniform vec4 uB2; uniform vec4 uB3;
uniform vec4 uC0; uniform vec4 uC1; uniform vec4 uC2; uniform vec4 uC3;
uniform vec4 uE0; uniform vec4 uE1; uniform vec4 uE2; uniform vec4 uE3;
uniform vec4 uGuide;

out vec4 fragColor;

vec4 GetA(int i) { if (i == 0) return uA0; if (i == 1) return uA1; if (i == 2) return uA2; return uA3; }
vec4 GetB(int i) { if (i == 0) return uB0; if (i == 1) return uB1; if (i == 2) return uB2; return uB3; }
vec4 GetC(int i) { if (i == 0) return uC0; if (i == 1) return uC1; if (i == 2) return uC2; return uC3; }
vec4 GetE(int i) { if (i == 0) return uE0; if (i == 1) return uE1; if (i == 2) return uE2; return uE3; }

vec2 InRes(int i) {
	if (i == 0) return uTD2DInfos[1].res.zw;
	if (i == 1) return uTD2DInfos[2].res.zw;
	if (i == 2) return uTD2DInfos[3].res.zw;
	return uTD2DInfos[4].res.zw;
}

float SdBox(vec2 p, vec2 c, vec2 h) {
	vec2 d = abs(p - c) - h;
	return length(max(d, 0.0)) + min(max(d.x, d.y), 0.0);
}

float SdSeg(vec2 p, vec2 a, vec2 b) {
	vec2 pa = p - a, ba = b - a;
	float t = clamp(dot(pa, ba) / dot(ba, ba), 0.0, 1.0);
	return length(pa - ba * t);
}

// Dígito 1..4 en siete segmentos; p en px desde la esquina inferior izquierda de una caja 10×16.
float SdDigit(vec2 p, int n) {
	float d = 1e5;
	bool a = n != 1 && n != 4, b = true, c = n != 2, dd = n != 1 && n != 4;
	bool e = n == 2, f = n == 4, g = n != 1;
	if (a)  d = min(d, SdSeg(p, vec2(0.0, 16.0), vec2(10.0, 16.0)));
	if (b)  d = min(d, SdSeg(p, vec2(10.0, 16.0), vec2(10.0, 8.0)));
	if (c)  d = min(d, SdSeg(p, vec2(10.0, 8.0), vec2(10.0, 0.0)));
	if (dd) d = min(d, SdSeg(p, vec2(0.0, 0.0), vec2(10.0, 0.0)));
	if (e)  d = min(d, SdSeg(p, vec2(0.0, 8.0), vec2(0.0, 0.0)));
	if (f)  d = min(d, SdSeg(p, vec2(0.0, 16.0), vec2(0.0, 8.0)));
	if (g)  d = min(d, SdSeg(p, vec2(0.0, 8.0), vec2(10.0, 8.0)));
	return d;
}

// Pinta una línea de distancia d y grosor w: halo oscuro para leerse sobre cualquier fondo.
void Ink(inout vec4 col, float d, float w) {
	float halo = clamp(w * 0.5 + 1.5 - d, 0.0, 1.0) * 0.6;
	col = vec4(col.rgb * (1.0 - halo), max(col.a, halo));
	float a = clamp(w * 0.5 + 0.5 - d, 0.0, 1.0);
	col = vec4(mix(col.rgb, uGuide.rgb, a), max(col.a, a));
}

void main() {
	vec2 res = uTDOutputInfo.res.zw;
	vec2 pc = (vUV.st - 0.5) * res;
	vec4 col = texture(sTD2DInputs[0], vUV.st);
	float w = uGuide.w;
	for (int i = 0; i < 4; i++) {
		if (GetE(i).x < 0.5) continue;
		vec4 a = GetA(i), b = GetB(i), c = GetC(i);
		vec2 S = InRes(i) * a.w * b.xy;
		if (S.x < 0.01 || S.y < 0.01) continue;
		vec2 P = a.xy * 0.5 * res;
		vec2 q = pc - P;
		float cs = cos(a.z), sn = sin(a.z);
		vec2 lp = vec2(cs * q.x + sn * q.y, -sn * q.x + cs * q.y) + b.zw * 0.5 * S + 0.5 * S;   // px desde la esquina inf. izq. de la capa
		vec2 lo = c.xz * S, hi = (1.0 - c.yw) * S;
		if (hi.x > lo.x && hi.y > lo.y) {
			Ink(col, abs(SdBox(lp, (lo + hi) * 0.5, (hi - lo) * 0.5)), w);
			Ink(col, SdDigit(lp - vec2(lo.x + 6.0, hi.y - 22.0), i + 1), w);
		}
		float r = length(q);                                                  // ancla: círculo con cruz
		Ink(col, abs(r - 7.0), w);
		Ink(col, min(SdSeg(q, vec2(-11.0, 0.0), vec2(11.0, 0.0)), SdSeg(q, vec2(0.0, -11.0), vec2(0.0, 11.0))), w * 0.5);
	}
	fragColor = TDOutputSwizzle(col);
}
'''
sh = make(textDAT, 'glsl_guides_pixel', 700, 300)
setpar(sh, 'language', 'glsl')
sh.text = SHADER

# ---------------------------------------------------------------------------
# 3. Red
# ---------------------------------------------------------------------------
g = make(glslmultiTOP, 'glsl_guides', 525, -250)
setpar(g, 'pixeldat', 'glsl_guides_pixel')
setpar(g, 'outputresolution', 'useinput')
setpar(g, 'format', 'rgba8fixed')
srcs = [comp.op('null_out')] + [comp.op('in%d' % k) for k in range(1, N + 1)]
for n, s in enumerate(srcs):
	if g.inputConnectors[n].connections and g.inputConnectors[n].connections[0].owner != s:
		g.inputConnectors[n].disconnect()
	g.inputConnectors[n].connect(s)

# uA/uB/uC: mismas expresiones que glsl_compose (copiadas, así no se desincronizan al reconstruir)
gc = comp.op('glsl_compose')
src = {}
for n in range(gc.seq.vec.numBlocks):
	src[getattr(gc.par, 'vec%dname' % n).eval()] = [getattr(gc.par, 'vec%dvalue%s' % (n, cn)).expr for cn in 'xyzw']
P = 'parent().par.'
unis = []
for j in range(N):
	k = j + 1
	for base in ('uA', 'uB', 'uC'):
		unis.append(('%s%d' % (base, j), src.get('%s%d' % (base, j), ['0'] * 4)))
	unis.append(('uE%d' % j, ["float(%sActive%d) * float(mod('util').connected(parent(), %d))" % (P, k, k), '0', '0', '0']))
unis.append(('uGuide', [P + 'Guidecolorr', P + 'Guidecolorg', P + 'Guidecolorb', P + 'Guidewidth']))
g.seq.vec.numBlocks = len(unis)
for n, (uname, exprs) in enumerate(unis):
	setpar(g, 'vec%dname' % n, uname)
	for cn, e in zip('xyzw', exprs):
		setexpr(g, 'vec%dvalue%s' % (n, cn), e)

info = make(infoDAT, 'glsl_guides_info', 525, -410)
setpar(info, 'op', 'glsl_guides')

# El GLSL TOP crea solo `<nombre>_pixel1` y `_compute` acoplados: fuera los que no se usan.
keep = ('glsl_guides_pixel', 'glsl_guides_info')
for d in list(g.docked):
	if d.name not in keep:
		d.destroy()
setpar(g, 'computedat', '')
for d in keep:
	comp.op(d).dock = g

ng = make(nullTOP, 'null_guides', 700, -250)
ng.inputConnectors[0].connect(g)

# Node Viewer: qué muestra el propio nodo (out1 sigue siendo la composición limpia)
comp.par.opviewer.expr = "'./null_guides' if me.par.Viewer.eval() == 'guides' else './out1'"
comp.par.opviewer.mode = ParMode.EXPRESSION
comp.showCustomOnly = True
# Los defaults NO se copian de los valores: son el estado neutro al que vuelve Reset Transform.
# El .tox se exporta desde una copia con todos los pars en su default (ver la doc, Exportar).
print('build2: hecho')
