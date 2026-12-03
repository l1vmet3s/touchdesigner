# composeMIX (antes composeFX) — build1: compositor de 4 capas de tamaño nativo (fase 1: motor)
# Ejecutar DENTRO del COMP (Text DAT build1 → Run Script). Idempotente; conserva el panel.
#
#   in1..in4 (In TOP, default = empty: transparente 16×16) ─┐
#                                                           ├→ glsl_compose (GLSL Multi) → null_out → out1
#   util (módulo Python): resolución del lienzo, orden de capas
#   param_exec: Reset Transform de cada capa
#
# Cada capa conserva su tamaño en píxeles (Scale 1 = nativo) y se coloca en el lienzo con
# Position normalizada (0, 0 = centro, ±1 = bordes), Rotate, Scale, Stretch, Anchor, Crop y Flip.
# Order 1 = encima (como una lista de capas: Layer 1 arriba, Layer 4 abajo; empates, la de nº de
# entrada más bajo encima). Se componen de abajo arriba con su Blend, en alpha premultiplicado,
# sobre Background. Sin Python por frame.
# 1.1.0: categoría MIX, Order invertido (antes el más alto encima), Blend Difference / Subtract /
# Lighten / Darken (al final del menú: los índices viejos no cambian).

comp = me.parent()
N = 4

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
			else:
				p.val = val
		except Exception as e:
			print('restore: AVISO', name, e)

def slider(p, default, lo, hi, clamp_lo=None, clamp_hi=None):
	"""Float/Int de un componente: slider lo..hi; clamp solo donde se pide (sin techo por defecto)."""
	p.default = p.val = default
	p.normMin, p.normMax = lo, hi
	p.clampMin = clamp_lo is not None
	p.clampMax = clamp_hi is not None
	if clamp_lo is not None:
		p.min = clamp_lo
	if clamp_hi is not None:
		p.max = clamp_hi
	return p

# ---------------------------------------------------------------------------
# 1. Parámetros
# ---------------------------------------------------------------------------
VERSION = '1.1.0'
BLENDS = ['over', 'add', 'screen', 'multiply', 'difference', 'subtract', 'lighten', 'darken']
BLEND_LABELS = ['Over', 'Add', 'Screen', 'Multiply', 'Difference', 'Subtract', 'Lighten', 'Darken']
LAYER_PAGES = tuple('Layer %d' % k for k in range(1, N + 1))
PAGES = LAYER_PAGES + ('Canvas', 'About')
saved = snapshot(PAGES)
for pg in list(comp.customPages):
	if pg.name in PAGES:
		pg.destroy()

# Transform que devuelve Reset Transform (nombre sin el nº de capa → default)
RESETTABLE = {'Posx': 0.0, 'Posy': 0.0, 'Rotate': 0.0, 'Scale': 1.0, 'Stretchx': 1.0, 'Stretchy': 1.0,
			  'Anchorx': 0.0, 'Anchory': 0.0, 'Cropleft': 0.0, 'Cropright': 0.0, 'Cropbottom': 0.0,
			  'Croptop': 0.0, 'Flipx': False, 'Flipy': False}

for k in range(1, N + 1):
	pg = comp.appendCustomPage('Layer %d' % k)
	p = pg.appendToggle('Active%d' % k, label='Active')[0]; p.default = p.val = True
	slider(pg.appendFloat('Opacity%d' % k, label='Opacity')[0], 1.0, 0, 1, 0, 1)
	slider(pg.appendInt('Order%d' % k, label='Order (1 = top)')[0], k, 1, N, 1, N)
	p = pg.appendMenu('Blend%d' % k, label='Blend')[0]
	p.menuNames, p.menuLabels = BLENDS, BLEND_LABELS
	p.default = p.val = 'over'

	p = slider(pg.appendFloat('Posx%d' % k, label='Position X')[0], 0.0, -1, 1); p.startSection = True
	slider(pg.appendFloat('Posy%d' % k, label='Position Y')[0], 0.0, -1, 1)
	slider(pg.appendFloat('Rotate%d' % k, label='Rotate (deg)')[0], 0.0, -180, 180)
	slider(pg.appendFloat('Scale%d' % k, label='Scale (1 = native)')[0], 1.0, 0, 4, 0)
	slider(pg.appendFloat('Stretchx%d' % k, label='Stretch X')[0], 1.0, 0, 3, 0)
	slider(pg.appendFloat('Stretchy%d' % k, label='Stretch Y')[0], 1.0, 0, 3, 0)

	p = slider(pg.appendFloat('Anchorx%d' % k, label='Anchor X')[0], 0.0, -1, 1); p.startSection = True
	slider(pg.appendFloat('Anchory%d' % k, label='Anchor Y')[0], 0.0, -1, 1)

	p = slider(pg.appendFloat('Cropleft%d' % k, label='Crop Left')[0], 0.0, 0, 1, 0, 1); p.startSection = True
	slider(pg.appendFloat('Cropright%d' % k, label='Crop Right')[0], 0.0, 0, 1, 0, 1)
	slider(pg.appendFloat('Cropbottom%d' % k, label='Crop Bottom')[0], 0.0, 0, 1, 0, 1)
	slider(pg.appendFloat('Croptop%d' % k, label='Crop Top')[0], 0.0, 0, 1, 0, 1)

	p = pg.appendToggle('Flipx%d' % k, label='Flip X')[0]; p.default = p.val = False; p.startSection = True
	p = pg.appendToggle('Flipy%d' % k, label='Flip Y')[0]; p.default = p.val = False
	p = pg.appendPulse('Reset%d' % k, label='Reset Transform')[0]; p.startSection = True

pg = comp.appendCustomPage('Canvas')
p = pg.appendMenu('Outres', label='Output Resolution')[0]
p.menuNames, p.menuLabels = ['project', 'custom'], ['Project', 'Custom']
p.default = p.val = 'project'
for sub, v in zip(pg.appendInt('Outsize', label='Custom Size', size=2), (1920, 1080)):
	sub.default = sub.val = v
	sub.min = sub.normMin = 1
	sub.clampMin = True
	sub.normMax = 3840
	try:
		sub.enableExpr = "me.par.Outres == 'custom'"
	except Exception as e:
		print('build1: AVISO, enableExpr:', e)
for sub, v in zip(pg.appendRGBA('Background', label='Background'), (0, 0, 0, 1)):
	sub.default = sub.val = v

pg = comp.appendCustomPage('About')
for name, label, val in (('Version', 'Version', VERSION),
						 ('Module', 'Module', 'composeMIX · Módulo 20 · MIX'),
						 ('Docs', 'Docs', 'docs/modulos/composeMIX_documentacion.md')):
	p = pg.appendStr(name, label=label)[0]
	p.default = p.val = val
	p.readOnly = True

restore(saved)
print('build1: parámetros OK')

# ---------------------------------------------------------------------------
# 2. Lógica
# ---------------------------------------------------------------------------
UTIL = '''# util: lo usan las expresiones de glsl_compose y param_exec.
N = 4

def project_size():
	# Tamaño del COMP que abre la ventana Perform; si no, 1280x720.
	win = op('/perform')
	c = win.par.winop.eval() if win is not None else None
	if c is not None and hasattr(c.par, 'w'):
		return int(c.par.w.eval()), int(c.par.h.eval())
	return 1280, 720

def size(comp):
	if comp.par.Outres.eval() == 'custom':
		return int(comp.par.Outsize1.eval()), int(comp.par.Outsize2.eval())
	return project_size()

def order(comp):
	# Capas (0..N-1) de abajo arriba. Order 1 = encima: Order descendente; empates, la de nº de
	# entrada más bajo encima (va después).
	return sorted(range(N), key=lambda i: (-int(getattr(comp.par, 'Order%d' % (i + 1)).eval()), -i))

def reset(comp, k):
	for base, v in RESETTABLE.items():
		p = getattr(comp.par, '%s%d' % (base, k), None)
		if p is not None:
			p.val = p.default
'''.replace('RESETTABLE', repr(RESETTABLE))

u = make(textDAT, 'util', 175, 300)
setpar(u, 'language', 'python')
u.text = UTIL

PEXEC = '''def onPulse(par):
	if par.name.startswith('Reset'):
		op('util').module.reset(par.owner, int(par.name[5:]))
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
pe = make(parameterexecuteDAT, 'param_exec', 350, 300)
setpar(pe, 'language', 'python')
setpar(pe, 'op', '..')
setpar(pe, 'pars', ' '.join('Reset%d' % k for k in range(1, N + 1)))
setpar(pe, 'custom', True)
setpar(pe, 'builtin', False)
setpar(pe, 'onpulse', True)
setpar(pe, 'valuechange', False)
pe.text = PEXEC

# ---------------------------------------------------------------------------
# 3. Shader
# ---------------------------------------------------------------------------
SHADER = '''// composeMIX: 4 capas de tamaño nativo sobre el lienzo, alpha premultiplicado.
// Por capa i: uA = pos x, pos y (normalizado: 0 = centro, 1 = borde), giro (rad), escala
//             uB = stretch x, stretch y, ancla x, ancla y (en la capa: -1..1)
//             uC = crop izquierda, derecha, abajo, arriba (fracción de la capa)
//             uD = opacidad efectiva (Opacity x Active), blend (0 over, 1 add, 2 screen, 3 multiply,
//                  4 difference, 5 subtract, 6 lighten, 7 darken), flip x, flip y
// Los modos separables (Multiply, Difference, Lighten, Darken) en su forma premultiplicada
// s·(1 - da) + d·(1 - sa) + B(s, d): lineales en la capa, así Opacity es un fundido real en todos.
uniform vec4 uOrder;      // capas de abajo arriba
uniform vec4 uBg;         // fondo RGBA (recto)
uniform vec4 uA0; uniform vec4 uA1; uniform vec4 uA2; uniform vec4 uA3;
uniform vec4 uB0; uniform vec4 uB1; uniform vec4 uB2; uniform vec4 uB3;
uniform vec4 uC0; uniform vec4 uC1; uniform vec4 uC2; uniform vec4 uC3;
uniform vec4 uD0; uniform vec4 uD1; uniform vec4 uD2; uniform vec4 uD3;

out vec4 fragColor;

vec4 GetA(int i) { if (i == 0) return uA0; if (i == 1) return uA1; if (i == 2) return uA2; return uA3; }
vec4 GetB(int i) { if (i == 0) return uB0; if (i == 1) return uB1; if (i == 2) return uB2; return uB3; }
vec4 GetC(int i) { if (i == 0) return uC0; if (i == 1) return uC1; if (i == 2) return uC2; return uC3; }
vec4 GetD(int i) { if (i == 0) return uD0; if (i == 1) return uD1; if (i == 2) return uD2; return uD3; }

vec2 InRes(int i) {
	if (i == 0) return uTD2DInfos[0].res.zw;
	if (i == 1) return uTD2DInfos[1].res.zw;
	if (i == 2) return uTD2DInfos[2].res.zw;
	return uTD2DInfos[3].res.zw;
}

vec4 InTex(int i, vec2 uv) {
	if (i == 0) return texture(sTD2DInputs[0], uv);
	if (i == 1) return texture(sTD2DInputs[1], uv);
	if (i == 2) return texture(sTD2DInputs[2], uv);
	return texture(sTD2DInputs[3], uv);
}

// Color premultiplicado de la capa i en el píxel pc (píxeles del lienzo desde el centro).
vec4 Layer(int i, vec2 pc, vec2 res) {
	vec4 a = GetA(i), b = GetB(i), c = GetC(i), d = GetD(i);
	if (d.x <= 0.0) return vec4(0.0);
	vec2 S = InRes(i) * a.w * b.xy;                     // tamaño en el lienzo (px)
	if (S.x < 0.01 || S.y < 0.01) return vec4(0.0);
	vec2 q = pc - a.xy * 0.5 * res;                     // relativo a Position
	float cs = cos(a.z), sn = sin(a.z);
	vec2 local = vec2(cs * q.x + sn * q.y, -sn * q.x + cs * q.y) + b.zw * 0.5 * S;   // giro inverso + ancla
	vec2 uv = local / S + 0.5;
	vec2 lo = c.xz, hi = 1.0 - c.yw;                    // recorte, en la capa tal como se ve
	if (hi.x <= lo.x || hi.y <= lo.y) return vec4(0.0);
	vec2 dl = (uv - lo) * S, dh = (hi - uv) * S;        // distancia a los bordes en px
	float m = clamp(min(min(dl.x, dl.y), min(dh.x, dh.y)) + 0.5, 0.0, 1.0);   // antialias de ½ px
	if (m <= 0.0) return vec4(0.0);
	if (d.z > 0.5) uv.x = 1.0 - uv.x;
	if (d.w > 0.5) uv.y = 1.0 - uv.y;
	return InTex(i, clamp(uv, 0.0, 1.0)) * (m * d.x);
}

void main() {
	vec2 res = uTDOutputInfo.res.zw;
	vec2 pc = (vUV.st - 0.5) * res;
	vec4 col = vec4(uBg.rgb * uBg.a, uBg.a);
	for (int s = 0; s < 4; s++) {
		int i = int(uOrder[s] + 0.5);
		vec4 src = Layer(i, pc, res);
		if (src.a <= 0.0 && src.r + src.g + src.b <= 0.0) continue;
		float bm = GetD(i).y;
		float a = src.a + col.a * (1.0 - src.a);
		vec3 rest = src.rgb * (1.0 - col.a) + col.rgb * (1.0 - src.a);       // lo que no se solapa
		vec3 sd = src.rgb * col.a, ds = col.rgb * src.a;
		if (bm < 0.5)       col = vec4(src.rgb + col.rgb * (1.0 - src.a), a);                  // Over
		else if (bm < 1.5)  col = vec4(col.rgb + src.rgb, a);                                  // Add
		else if (bm < 2.5)  col = vec4(src.rgb + col.rgb - src.rgb * col.rgb, a);              // Screen
		else if (bm < 3.5)  col = vec4(src.rgb * col.rgb + rest, a);                           // Multiply
		else if (bm < 4.5)  col = vec4(src.rgb + col.rgb - 2.0 * min(sd, ds), a);              // Difference
		else if (bm < 5.5)  col = vec4(max(col.rgb - src.rgb, 0.0), col.a);                    // Subtract: solo quita luz
		else if (bm < 6.5)  col = vec4(max(sd, ds) + rest, a);                                 // Lighten
		else                col = vec4(min(sd, ds) + rest, a);                                 // Darken
	}
	fragColor = TDOutputSwizzle(col);
}
'''
sh = make(textDAT, 'glsl_compose_pixel', 525, 300)
setpar(sh, 'language', 'glsl')
sh.text = SHADER

# ---------------------------------------------------------------------------
# 4. Red
# ---------------------------------------------------------------------------
emp = make(constantTOP, 'empty', -175, -250)          # default de las entradas sin conectar
setpar(emp, 'outputresolution', 'custom')
setpar(emp, 'resolutionw', 16)
setpar(emp, 'resolutionh', 16)
for ch in ('colorr', 'colorg', 'colorb', 'alpha'):
	setpar(emp, ch, 0)

g = make(glslmultiTOP, 'glsl_compose', 350, 0)
setpar(g, 'pixeldat', 'glsl_compose_pixel')
setpar(g, 'outputresolution', 'custom')
setexpr(g, 'resolutionw', "mod('util').size(parent())[0]")
setexpr(g, 'resolutionh', "mod('util').size(parent())[1]")
setpar(g, 'format', 'rgba8fixed')
setpar(g, 'inputextenduv', 'zero')
setpar(g, 'inputfiltertype', 'linear')
for k in range(1, N + 1):
	i = make(inTOP, 'in%d' % k, 0, -(k - 1) * 125)
	i.inputConnectors[0].connect(emp)                 # default input (sin cable externo)
	if g.inputConnectors[k - 1].connections and g.inputConnectors[k - 1].connections[0].owner != i:
		g.inputConnectors[k - 1].disconnect()
	g.inputConnectors[k - 1].connect(i)

P = 'parent().par.'
B = repr(BLENDS)
unis = [('uOrder', tuple("mod('util').order(parent())[%d]" % s for s in range(N))),
		('uBg', (P + 'Backgroundr', P + 'Backgroundg', P + 'Backgroundb', P + 'Backgrounda'))]
for k in range(1, N + 1):
	j = k - 1
	unis += [('uA%d' % j, (P + 'Posx%d' % k, P + 'Posy%d' % k, P + 'Rotate%d * 0.01745329' % k, P + 'Scale%d' % k)),
			 ('uB%d' % j, (P + 'Stretchx%d' % k, P + 'Stretchy%d' % k, P + 'Anchorx%d' % k, P + 'Anchory%d' % k)),
			 ('uC%d' % j, (P + 'Cropleft%d' % k, P + 'Cropright%d' % k, P + 'Cropbottom%d' % k, P + 'Croptop%d' % k)),
			 # Blend por .eval() + índice (siempre crea dependencia; .menuIndex podía quedarse en caché)
			 ('uD%d' % j, ('%sOpacity%d * float(%sActive%d)' % (P, k, P, k),
						   "%s.index(parent().par.Blend%d.eval())" % (B, k),
						   'float(%sFlipx%d)' % (P, k), 'float(%sFlipy%d)' % (P, k)))]
g.seq.vec.numBlocks = len(unis)
for n, (uname, exprs) in enumerate(unis):
	setpar(g, 'vec%dname' % n, uname)
	for cn, e in zip('xyzw', exprs):
		setexpr(g, 'vec%dvalue%s' % (n, cn), e)

info = make(infoDAT, 'glsl_compose_info', 350, 160)
setpar(info, 'op', 'glsl_compose')

def clean_docked(g, keep):
	"""El GLSL TOP crea solo `<nombre>_pixel1` y `_compute` acoplados: fuera los que no se usan."""
	for d in list(g.docked):
		if d.name not in keep:
			d.destroy()
	setpar(g, 'computedat', '')
	for d in keep:
		if comp.op(d) is not None:
			comp.op(d).dock = g
clean_docked(g, ('glsl_compose_pixel', 'glsl_compose_info'))

no = make(nullTOP, 'null_out', 525, 0)
no.inputConnectors[0].connect(g)
o = make(outTOP, 'out1', 700, 0)
o.inputConnectors[0].connect(no)
setpar(o, 'label', 'Composition')
if comp.par.opviewer.mode != ParMode.EXPRESSION:     # build2 lo pone por expresión (Node Viewer)
	comp.par.opviewer = './out1'
print('build1: hecho')
