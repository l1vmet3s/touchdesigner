# mixer6MIX — build2: nombres, Multiview y CHOP de estado (fase 2)
# Ejecutar DENTRO del COMP (Text DAT build2 → Run Script) después de build1. Idempotente.
#
#   out2 Multiview (TOP): mosaico 3×2 de las 6 entradas (antes del fader) con
#        nombre, barra de opacidad efectiva y marco de estado:
#        blanco = Flash · amarillo = Solo · rojo = Mute · verde = en antena · gris = apagado
#        canal sin conectar = gris oscuro.
#   out3 State (CHOP): chK_opacity (efectiva), chK_solo, chK_mute, chK_flash, chK_on
#        (conectado) por canal + master (efectivo) y blackout. Para LEDs de un controlador.

comp = me.parent()
N = 6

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
			else:
				p.val = val
		except Exception as e:
			print('restore: AVISO', name, e)

# ---------------------------------------------------------------------------
# 1. Parámetros
# ---------------------------------------------------------------------------
PAGES = ('Names', 'Multiview')
saved = snapshot(PAGES)
for pg in list(comp.customPages):
	if pg.name in PAGES:
		pg.destroy()

pg = comp.appendCustomPage('Names')
for k in range(1, N + 1):
	p = pg.appendStr('Name%d' % k, label='Name %d' % k)[0]
	p.default = p.val = 'Ch %d' % k

pg = comp.appendCustomPage('Multiview')
for sub, v in zip(pg.appendInt('Mvsize', label='Size', size=2), (960, 540)):
	sub.default = sub.val = v
	sub.min = sub.normMin = 64
	sub.clampMin = True
	sub.normMax = 1920
p = pg.appendFloat('Mvborder', label='Border (px)')[0]
p.default = p.val = 4.0
p.min = p.normMin = 0.0
p.normMax = 12.0
p.clampMin = True
restore(saved)

order = ['Mixer', 'Master', 'Modes', 'Names', 'Multiview', 'Output']
try:
	comp.sortCustomPages(*[n for n in order if n in [pg.name for pg in comp.customPages]])
except Exception as e:
	print('build2: AVISO, no pude ordenar páginas:', e)
print('build2: parámetros OK')

# ---------------------------------------------------------------------------
# 2. Etiquetas (una Text TOP por canal, transparente, tamaño de una celda)
# ---------------------------------------------------------------------------
TILE_W = 'int(parent().par.Mvsize1.eval() / 3)'
TILE_H = 'int(parent().par.Mvsize2.eval() / 2)'
labels = []
for k in range(1, N + 1):
	t = make(textTOP, 'mv_label%d' % k, 1600, -k * 160)
	setexpr(t, 'text', "'%d  ' + parent().par.Name%d.eval()" % (k, k))
	setpar(t, 'outputresolution', 'custom')
	setexpr(t, 'resolutionw', TILE_W)
	setexpr(t, 'resolutionh', TILE_H)
	setpar(t, 'fontautosize', 'nofit')
	setpar(t, 'fontsizexunit', 'pixels')
	setexpr(t, 'fontsizex', '%s * 0.11' % TILE_H)
	setpar(t, 'alignx', 'left')
	setpar(t, 'aligny', 'top')
	setexpr(t, 'borderspace1', '%s * 0.05' % TILE_H)    # margen (2025: borderspace1/2)
	setexpr(t, 'borderspace2', '%s * 0.05' % TILE_H)
	setpar(t, 'bgalpha', 0)
	for ch in 'rgb':
		setpar(t, 'fontcolor' + ch, 1)
	setpar(t, 'fontalpha', 1)
	labels.append(t)

# ---------------------------------------------------------------------------
# 3. Shader del Multiview
# ---------------------------------------------------------------------------
MV = '''// multiview: mosaico 3x2 (fila de arriba = canales 1-3), entradas 0-5 = fit1..6,
// entradas 6-11 = etiquetas. Estado por canal en uS1..uS6:
//   x = opacidad efectiva (-1 = sin conectar), y = solo, z = mute, w = flash
uniform vec4 uS1; uniform vec4 uS2; uniform vec4 uS3;
uniform vec4 uS4; uniform vec4 uS5; uniform vec4 uS6;
uniform vec4 uMv;   // x = grosor del marco en px
out vec4 fragColor;

vec4 Tile(int k, vec2 uv)
{
	if (k == 0) return texture(sTD2DInputs[0], uv);
	if (k == 1) return texture(sTD2DInputs[1], uv);
	if (k == 2) return texture(sTD2DInputs[2], uv);
	if (k == 3) return texture(sTD2DInputs[3], uv);
	if (k == 4) return texture(sTD2DInputs[4], uv);
	return texture(sTD2DInputs[5], uv);
}

vec4 Label(int k, vec2 uv)
{
	if (k == 0) return texture(sTD2DInputs[6], uv);
	if (k == 1) return texture(sTD2DInputs[7], uv);
	if (k == 2) return texture(sTD2DInputs[8], uv);
	if (k == 3) return texture(sTD2DInputs[9], uv);
	if (k == 4) return texture(sTD2DInputs[10], uv);
	return texture(sTD2DInputs[11], uv);
}

vec4 State(int k)
{
	if (k == 0) return uS1;
	if (k == 1) return uS2;
	if (k == 2) return uS3;
	if (k == 3) return uS4;
	if (k == 4) return uS5;
	return uS6;
}

vec4 Over(vec4 top, vec4 dst)
{
	return top + dst * (1.0 - top.a);
}

void main()
{
	vec2 res = uTDOutputInfo.res.zw;
	vec2 p = vec2(vUV.s, 1.0 - vUV.t);           // arriba-izquierda
	vec2 cell = floor(p * vec2(3.0, 2.0));
	int k = int(cell.y) * 3 + int(cell.x);
	vec2 local = fract(p * vec2(3.0, 2.0));      // 0..1 dentro de la celda, arriba-izq
	vec2 uv = vec2(local.x, 1.0 - local.y);      // de vuelta a espacio TD
	vec2 cellPx = res / vec2(3.0, 2.0);
	vec2 lp = local * cellPx;                    // píxeles dentro de la celda
	vec4 st = State(k);

	vec4 col;
	if (st.x < 0.0)
	{
		col = vec4(vec3(0.08), 1.0);              // sin conectar
	}
	else
	{
		vec3 img = Tile(k, uv).rgb;
		float on = step(0.001, st.x);
		col = vec4(img * mix(0.35, 1.0, on), 1.0);  // apagado = atenuado

		// barra de opacidad efectiva abajo
		float barH = max(cellPx.y * 0.03, 3.0);
		if (lp.y > cellPx.y - barH - uMv.x && lp.y < cellPx.y - uMv.x && local.x < st.x)
			col.rgb = vec3(0.2, 0.9, 0.4);
	}

	col = Over(Label(k, uv), col);

	// marco de estado
	float b = max(uMv.x, 0.0);
	bool edge = lp.x < b || lp.y < b || lp.x > cellPx.x - b || lp.y > cellPx.y - b;
	if (edge)
	{
		vec3 c = vec3(0.3);
		if (st.x >= 0.0)
		{
			if (st.w > 0.5) c = vec3(1.0);
			else if (st.y > 0.5) c = vec3(1.0, 0.85, 0.1);
			else if (st.z > 0.5) c = vec3(0.9, 0.15, 0.15);
			else if (st.x > 0.001) c = vec3(0.2, 0.9, 0.4);
		}
		col = vec4(c, 1.0);
	}
	fragColor = TDOutputSwizzle(col);
}
'''
d = make(textDAT, 'mv_pixel', 1800, 160)
d.par.language = 'glsl'
d.text = MV
g = make(glslmultiTOP, 'multiview', 1800, 0)
for k in range(N):
	g.inputConnectors[k].connect(comp.op('fit%d' % (k + 1)))
for k in range(N):
	g.inputConnectors[N + k].connect(labels[k])
setpar(g, 'pixeldat', 'mv_pixel')
setpar(g, 'outputresolution', 'custom')
setexpr(g, 'resolutionw', 'parent().par.Mvsize1')
setexpr(g, 'resolutionh', 'parent().par.Mvsize2')
g.seq.vec.numBlocks = N + 1
L = "mod('mixlogic')"
for k in range(1, N + 1):
	i = k - 1
	setpar(g, 'vec%dname' % i, 'uS%d' % k)
	# conectado: ganancia; sin conectar: -1. Aritmética (expresión optimizada, sin Python por frame)
	setexpr(g, 'vec%dvaluex' % i, "op('null_gain')['g%d'] * op('conn')['c%d'] + op('conn')['c%d'] - 1" % (k, k, k))
	setexpr(g, 'vec%dvaluey' % i, 'float(parent().par.Solo%d)' % k)
	setexpr(g, 'vec%dvaluez' % i, 'float(parent().par.Mute%d)' % k)
	setexpr(g, 'vec%dvaluew' % i, 'float(parent().par.Flash%d)' % k)
setpar(g, 'vec%dname' % N, 'uMv')
setexpr(g, 'vec%dvaluex' % N, 'parent().par.Mvborder')
info = make(infoDAT, 'multiview_info', 1950, 160)
setpar(info, 'op', 'multiview')

nmv = make(nullTOP, 'null_multiview', 2000, 0)
nmv.inputConnectors[0].connect(g)
o2 = make(outTOP, 'out2', 2200, 0)
o2.inputConnectors[0].connect(nmv)
o2.par.label = 'Multiview'

# ---------------------------------------------------------------------------
# 4. CHOP de estado
# ---------------------------------------------------------------------------
sc = make(constantCHOP, 'state', 1400, -1300)
chans = []
for k in range(1, N + 1):
	chans += [('ch%d_opacity' % k, "op('null_gain')['g%d']" % k),
			  ('ch%d_solo' % k, 'float(parent().par.Solo%d)' % k),
			  ('ch%d_mute' % k, 'float(parent().par.Mute%d)' % k),
			  ('ch%d_flash' % k, 'float(parent().par.Flash%d)' % k),
			  ('ch%d_on' % k, "op('conn')['c%d']" % k)]
chans += [('master', "op('null_gain')['master']"), ('blackout', 'float(parent().par.Blackout)')]
sc.seq.const.numBlocks = len(chans)
for i, (name, expr) in enumerate(chans):
	setpar(sc, 'const%dname' % i, name)
	setexpr(sc, 'const%dvalue' % i, expr)
ns = make(nullCHOP, 'null_state', 1600, -1300)
ns.inputConnectors[0].connect(sc)
o3 = make(outCHOP, 'out3', 1800, -1300)
o3.inputConnectors[0].connect(ns)
o3.par.label = 'State'
print('build2: hecho')
