# videoinGEN — build2: lienzo, encaje y encuadre manual (fase 2)
# Ejecutar DENTRO del COMP, DESPUÉS de build1 (build1 vuelve a cablear null_out ← loss: tras re-ejecutarlo, re-ejecutar este).
# Idempotente; conserva los valores de los pars.
#
#   hold (Cache de build1) → fit (GLSL: rotación, espejo, Fit, Scale, Position, Lock, fondo, outmode) → null_out → out1
#   outmode (Constant CHOP de build1: 0 imagen, 1 negro, 2 transparente) → uniform uMode
#   util += canvas(), reset_framing() · parexec_fit (pulso Reset Framing)

comp = me.parent()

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

def connect(dst, idx, src):
	ic = dst.inputConnectors[idx]
	if ic.connections and ic.connections[0].owner != src:
		ic.disconnect()
	if not ic.connections:
		ic.connect(src)

def snapshot(pages):
	saved = {}
	for pg in comp.customPages:
		if pg.name in pages:
			for p in pg.pars:
				if p.readOnly or p.style in ('Pulse', 'Momentary', 'Header'):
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

def num(pg, name, label, default, lo, hi, clamp=(False, False), cmin=None, cmax=None):
	p = pg.appendFloat(name, label=label)[0]
	p.normMin, p.normMax = lo, hi
	p.clampMin, p.clampMax = clamp
	if clamp[0]:
		p.min = lo if cmin is None else cmin
	if clamp[1]:
		p.max = hi if cmax is None else cmax
	p.default = p.val = default
	return p

def menu(pg, name, label, names, labels, default):
	p = pg.appendMenu(name, label=label)[0]
	p.menuNames, p.menuLabels = names, labels
	p.default = p.val = default
	return p

def toggle(pg, name, label, default=False):
	p = pg.appendToggle(name, label=label)[0]
	p.default = p.val = default
	return p

# ---------------------------------------------------------------------------
# 1. Parámetros (página Fit, detrás de Source)
# ---------------------------------------------------------------------------
PAGES = ('Fit',)
saved = snapshot(PAGES)
for pg in list(comp.customPages):
	if pg.name in PAGES:
		pg.destroy()

FIT = (['fit', 'fill', 'stretch', 'native', 'fitw', 'fith'],
	   ['Fit (whole image)', 'Fill (crop)', 'Stretch', 'Native (1:1 px)', 'Fit Width', 'Fit Height'])
ROT = (['r0', 'r90', 'r180', 'r270'], ['0', '90 CW', '180', '90 CCW'])

pg = comp.appendCustomPage('Fit')
menu(pg, 'Outres', 'Canvas', ['project', 'custom'], ['Project', 'Custom'], 'project')
ps = pg.appendInt('Outsize', label='Custom Size', size=2)
for sp, v in zip(ps, (1280, 720)):
	sp.default = sp.val = v
	sp.min = sp.normMin = 16
	sp.normMax = 1920
	sp.clampMin = True
	sp.enableExpr = "me.par.Outres == 'custom'"
menu(pg, 'Fit', 'Fit', FIT[0], FIT[1], 'fit')
num(pg, 'Scale', 'Scale', 1.0, 0.25, 4.0, (True, False), cmin=0.01)
num(pg, 'Posx', 'Position X', 0.0, -1.0, 1.0)
num(pg, 'Posy', 'Position Y', 0.0, -1.0, 1.0)
toggle(pg, 'Lock', 'Lock to Edges', True)
menu(pg, 'Rotate', 'Rotate', ROT[0], ROT[1], 'r0')
toggle(pg, 'Flipx', 'Flip X', False)
toggle(pg, 'Flipy', 'Flip Y', False)
ps = pg.appendRGBA('Bgcolor', label='Background')
for sp, v in zip(ps, (0.0, 0.0, 0.0, 1.0)):
	sp.default = sp.val = v
pg.appendPulse('Resetframing', label='Reset Framing')

restore(saved)
try:
	comp.sortCustomPages('Source', 'Fit', 'Device', 'NDI', 'About')
except Exception as e:
	print('build2: AVISO, orden de páginas:', e)
print('build2: parámetros OK')

# ---------------------------------------------------------------------------
# 2. util: lienzo y Reset Framing (se corta en la marca al re-ejecutar)
# ---------------------------------------------------------------------------
MARK = '# ---- build2: lienzo ----'
UTIL2 = MARK + '''
def canvas(comp):
	# (ancho, alto) del lienzo: Custom o la resolución del proyecto (Container de /perform, como el resto de la librería)
	if comp.par.Outres.eval() == 'custom':
		return max(16, int(comp.par.Outsize1.eval())), max(16, int(comp.par.Outsize2.eval()))
	win = op('/perform')
	c = win.par.winop.eval() if win is not None else None
	if c is not None and hasattr(c.par, 'w'):
		return max(16, int(c.par.w.eval())), max(16, int(c.par.h.eval()))
	return 1280, 720

def reset_framing(comp):
	for n, v in (('Scale', 1.0), ('Posx', 0.0), ('Posy', 0.0), ('Rotate', 'r0'), ('Flipx', False), ('Flipy', False)):
		getattr(comp.par, n).val = v
'''
u = comp.op('util')
txt = u.text
if MARK in txt:
	txt = txt[:txt.index(MARK)]
u.text = txt.rstrip() + '\n\n' + UTIL2

PE = '''def onValueChange(par, prev):
	return

def onPulse(par):
	if par.name == 'Resetframing':
		op('util').module.reset_framing(parent())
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
pe = make(parameterexecuteDAT, 'parexec_fit', 175, -600)
pe.par.language = 'python'
pe.text = PE
setpar(pe, 'op', '..')
setpar(pe, 'pars', 'Resetframing')
setpar(pe, 'custom', True)
setpar(pe, 'builtin', False)
setpar(pe, 'valuechange', False)
setpar(pe, 'onpulse', True)
for n in ('expressionchange', 'exportchange', 'enablechange', 'modechange'):
	setpar(pe, n, False)

# ---------------------------------------------------------------------------
# 3. Shader del lienzo
# ---------------------------------------------------------------------------
FIT_GLSL = '''// videoinGEN: la fuente en el lienzo. Rotación y espejo, Fit, Scale, Position (con Lock to Edges), fondo y modo.
//   Position: -1..1 = fracción del recorrido hasta que el borde de la imagen toca el del lienzo (Lock lo limita a +-1);
//   sin Lock, si la imagen no sobra ni falta, el recorrido es medio lienzo.
uniform vec4 uFit;    // x: modo (0 fit, 1 fill, 2 stretch, 3 native, 4 fit width, 5 fit height), y: scale, z: pos x, w: pos y
uniform vec4 uOpt;    // x: rotación (0, 1 = 90 CW, 2 = 180, 3 = 90 CCW), y: flip x, z: flip y, w: lock
uniform vec4 uBg;     // fondo RGBA (recto)
uniform vec4 uMode;   // x: 0 imagen, 1 negro, 2 transparente
out vec4 fragColor;
void main() {
	vec2 C = uTDOutputInfo.res.zw;
	if (uMode.x > 1.5) { fragColor = TDOutputSwizzle(vec4(0.0)); return; }
	if (uMode.x > 0.5) { fragColor = TDOutputSwizzle(vec4(0.0, 0.0, 0.0, 1.0)); return; }
	vec2 S = uTD2DInfos[0].res.zw;
	int rot = int(uOpt.x + 0.5);
	vec2 Sr = (rot == 1 || rot == 3) ? S.yx : S;
	vec2 k = C / Sr;
	int m = int(uFit.x + 0.5);
	vec2 sc = vec2(min(k.x, k.y));
	if (m == 1) sc = vec2(max(k.x, k.y));
	else if (m == 2) sc = k;
	else if (m == 3) sc = vec2(1.0);
	else if (m == 4) sc = vec2(k.x);
	else if (m == 5) sc = vec2(k.y);
	vec2 D = Sr * sc * max(uFit.y, 1e-4);
	vec2 travel = abs(D - C) * 0.5;
	vec2 pos = uFit.zw;
	vec2 unit = travel;
	if (uOpt.w > 0.5) pos = clamp(pos, -1.0, 1.0);
	else unit = max(travel, C * 0.5 * step(travel, vec2(0.5)));
	vec2 q = (gl_FragCoord.xy - (C * 0.5 + pos * unit)) / D + 0.5;
	vec2 edge = (0.5 - abs(q - 0.5)) * D;
	float inside = clamp(min(edge.x, edge.y) + 0.5, 0.0, 1.0);
	if (uOpt.y > 0.5) q.x = 1.0 - q.x;
	if (uOpt.z > 0.5) q.y = 1.0 - q.y;
	vec2 uv = q;
	if (rot == 1) uv = vec2(1.0 - q.y, q.x);
	else if (rot == 2) uv = 1.0 - q;
	else if (rot == 3) uv = vec2(q.y, 1.0 - q.x);
	vec4 img = texture(sTD2DInputs[0], uv) * inside;
	vec4 bg = vec4(uBg.rgb * uBg.a, uBg.a);
	fragColor = TDOutputSwizzle(img + bg * (1.0 - img.a));
}
'''
for name in ('loss', 'black'):
	o = comp.op(name)
	if o is not None:
		o.destroy()

fsh = make(textDAT, 'fit_shader', 525, 300)
fsh.par.language = 'glsl'
fsh.text = FIT_GLSL
fit = make(glslTOP, 'fit', 525, 150)
connect(fit, 0, comp.op('hold'))
fsh.dock = fit
setpar(fit, 'pixeldat', 'fit_shader')
for d in list(fit.docked):
	if d is not fsh:
		d.destroy()
setpar(fit, 'pixeldat', 'fit_shader')
setpar(fit, 'format', 'rgba8fixed')
setpar(fit, 'inputextenduv', 'hold')
setpar(fit, 'outputresolution', 'custom')
setexpr(fit, 'resolutionw', "mod('util').canvas(parent())[0]")
setexpr(fit, 'resolutionh', "mod('util').canvas(parent())[1]")
P = 'parent().par.'
UNI = (
	('uFit', ("['fit', 'fill', 'stretch', 'native', 'fitw', 'fith'].index(" + P + "Fit.eval())",
			  P + 'Scale', P + 'Posx', P + 'Posy')),
	('uOpt', ("['r0', 'r90', 'r180', 'r270'].index(" + P + "Rotate.eval())",
			  P + 'Flipx', P + 'Flipy', P + 'Lock')),
	('uBg', (P + 'Bgcolorr', P + 'Bgcolorg', P + 'Bgcolorb', P + 'Bgcolora')),
	('uMode', ("op('outmode')['mode']", '0', '0', '0')),
)
fit.seq.vec.numBlocks = len(UNI)
for i, (name, exprs) in enumerate(UNI):
	setpar(fit, 'vec%dname' % i, name)
	for cn, e in zip('xyzw', exprs):
		setexpr(fit, 'vec%dvalue%s' % (i, cn), e)

no = comp.op('null_out')
no.nodeX = 700
connect(no, 0, fit)

# outmode encima del shader; el Constant de lo vacío sigue en la entrada 3 de src
om = comp.op('outmode')
if om is not None:
	om.nodeX, om.nodeY = 700, 300

comp.clearScriptErrors(recurse=True)
pe.cook(force=True)
print('build2: hecho')
