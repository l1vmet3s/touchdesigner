# tiledeformFX — build3: una rejilla por cara (fase 3)
# Ejecutar DENTRO del COMP después de build2 (build1 → build2 → build3). Idempotente; conserva el panel.
#
#   - Region (página Grid): Full / Band / Faces (in3). Con Faces, una rejilla por cara de faceTrackGEN
#     (out2 Faces en in3: xc yc w h id …, 0..1, origen arriba-izquierda): Columns × Rows dentro de
#     cada cara, así que una cara lejana tiene celdas pequeñas y una cercana, grandes.
#   - Página Faces (como smearFX): Max Faces (las más grandes; la mayor, encima), Scale W / H,
#     Offset X / Y en tamaños de cara, Min Size, Smooth (s) por id.
#   - regions (Script CHOP): 2 muestras por región → array de uniforms uRegions:
#     (cx, cy, w, h) en fracción del cuadro, origen abajo-izquierda; (id, válida, 0, 0).
#   - Shader: el píxel usa la última región que lo contiene; la semilla incluye el id de la región
#     (cada cara, su propio collage; con Full / Band, id 0 = la imagen de las fases 1–2).

comp = me.parent()

def setpar(o, name, val):
	p = getattr(o.par, name, None)
	if p is None:
		print('build3: AVISO, {} no tiene par {}'.format(o.path, name))
		return None
	try:
		p.val = val
	except Exception as e:
		print('build3: AVISO, {}.{} = {!r}: {}'.format(o.path, name, val, e))
	return p

def setexpr(o, name, expr):
	p = getattr(o.par, name, None)
	if p is None:
		print('build3: AVISO, {} no tiene par {}'.format(o.path, name))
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
	return o

# ---------------------------------------------------------------------------
# 1. Parámetros: Region con Faces y página Faces
# ---------------------------------------------------------------------------
sh = comp.par.Shape
cur = sh.eval()
sh.menuNames = ['full', 'band', 'faces']                     # valores nuevos al final
sh.menuLabels = ['Full Frame', 'Band', 'Faces (in3)']
if cur in sh.menuNames:
	sh.val = cur

saved = {}
for pg in list(comp.customPages):
	if pg.name == 'Faces':
		for p in pg.pars:
			saved[p.name] = p.val
		pg.destroy()

def num(page, name, label, default, lo, hi, clamp=(True, False)):
	p = page.appendFloat(name, label=label)[0]
	p.default = p.val = default
	p.normMin, p.normMax = lo, hi
	p.clampMin, p.clampMax = clamp
	if clamp[0]:
		p.min = lo
	if clamp[1]:
		p.max = hi
	return p

pg = comp.appendCustomPage('Faces')
p = pg.appendInt('Maxfaces', label='Max Faces')[0]
p.default = p.val = 8
p.min, p.max, p.clampMin, p.clampMax, p.normMin, p.normMax = 1, 8, True, True, 1, 8
num(pg, 'Facescalew', 'Scale W', 1.0, 0.1, 4.0)
num(pg, 'Facescaleh', 'Scale H', 1.0, 0.1, 4.0)
num(pg, 'Faceoffsetx', 'Offset X (face widths)', 0.0, -2.0, 2.0, (False, False))
num(pg, 'Faceoffsety', 'Offset Y (face heights)', 0.0, -2.0, 2.0, (False, False))   # + = arriba
num(pg, 'Faceminsize', 'Min Size (frame height)', 0.0, 0.0, 0.5)
num(pg, 'Facesmooth', 'Smooth (s)', 0.1, 0.0, 1.0)
for p in pg.pars:
	p.enableExpr = "me.par.Shape == 'faces'"
for name, val in saved.items():
	if comp.par[name] is not None:
		comp.par[name].val = val
try:
	comp.sortCustomPages(*[n for n in ('Grid', 'Faces', 'Zones', 'Repeat', 'Zoom', 'Deform', 'Border', 'Tempo', 'Audio', 'Modulate', 'FX', 'About') if n in [x.name for x in comp.customPages]])
except Exception as e:
	print('build3: AVISO, no pude ordenar páginas:', e)
print('build3: parámetros OK')

# ---------------------------------------------------------------------------
# 2. in3 + regions (Script CHOP → array de uniforms)
# ---------------------------------------------------------------------------
i3 = make(inCHOP, 'in3', -775, 150)
i3.par.label = 'faces'

REGIONS = '''# regions: 2 muestras por región para el array uRegions del shader.
# Muestra 2i: cx, cy, w, h (fracción del cuadro, origen abajo-izquierda).
# Muestra 2i + 1: id (semilla de la región), válida (1 / 0), 0, 0.
# Lee los parámetros con .eval(): cocina solo cuando cambian (o cada frame mientras suaviza caras).
import math

MAXR = 8


def faces(comp):
	"""(id, cx, cy, w, h) de in3 (out2 Faces de faceTrackGEN: xc yc w h id, origen arriba-izquierda)."""
	c = comp.op('in3')
	if c is None or not c.numChans or not c.numSamples:
		return []
	def col(name, k):
		ch = c[name]
		if ch is None and k < c.numChans:
			ch = c[k]
		return list(ch.vals) if ch is not None else None
	xc, yc, w, h = col('xc', 0), col('yc', 1), col('w', 2), col('h', 3)
	ids = col('id', 4)
	if None in (xc, yc, w, h):
		return []
	p = comp.par
	out = []
	for i in range(c.numSamples):
		fid = int(ids[i]) if ids is not None else i
		if fid < 0 or w[i] <= 0 or h[i] <= 0 or h[i] < p.Faceminsize.eval():
			continue
		out.append((fid, xc[i], 1.0 - yc[i], w[i], h[i]))
	out.sort(key=lambda f: -f[4])                       # las más grandes
	out = out[:max(1, min(MAXR, p.Maxfaces.eval()))]
	out.reverse()                                      # la más grande, la última (encima)
	return smooth(comp, out)


def smooth(comp, out):
	"""Suavizado exponencial por id (Smooth en segundos); una cara nueva entra en su sitio."""
	T = comp.par.Facesmooth.eval()
	if T <= 0 or not out:
		comp.store('td_faces', {})
		return out
	f = absTime.frame                                  # mientras suaviza, cocina cada frame
	st = comp.fetch('td_faces', {}, search=False)
	dt = max(f - st.get('_frame', f), 0) / max(project.cookRate, 1.0)
	a = 1.0 - math.exp(-dt / T)
	new = {'_frame': f}
	res = []
	for fid, cx, cy, w, h in out:
		prev = st.get(fid)
		cur = [cx, cy, w, h]
		if prev is not None:
			cur = [pv + (cv - pv) * a for pv, cv in zip(prev, cur)]
		new[fid] = cur
		res.append((fid, cur[0], cur[1], cur[2], cur[3]))
	comp.store('td_faces', new)
	return res


def regions(comp):
	"""(cx, cy, w, h, id) por región."""
	p = comp.par
	shape = p.Shape.eval()
	if shape == 'full':
		return [(0.5, 0.5, 1.0, 1.0, 0)]
	if shape == 'band':
		return [(p.Centerx.eval(), p.Centery.eval(), p.Width.eval(), p.Height.eval(), 0)]
	sw, sh = p.Facescalew.eval(), p.Facescaleh.eval()
	ox, oy = p.Faceoffsetx.eval(), p.Faceoffsety.eval()
	return [(cx + ox * w, cy + oy * h, w * sw, h * sh, fid) for fid, cx, cy, w, h in faces(comp)]


def onSetupParameters(scriptOp):
	return


def onPulse(par):
	return


def onCook(scriptOp):
	r = [x + (1.0,) for x in regions(scriptOp.parent())]
	if not r:
		r = [(0.5, 0.5, 0.0, 0.0, 0, 0.0)]            # hueco vacío: el shader lo salta
	scriptOp.clear()
	scriptOp.isTimeSlice = False
	scriptOp.numSamples = 2 * len(r)
	cols = {'cx': [], 'cy': [], 'w': [], 'h': []}
	for cx, cy, w, h, fid, ok in r:
		for k, v in zip(('cx', 'cy', 'w', 'h'), (cx, cy, w, h)):
			cols[k].append(v)
		for k, v in zip(('cx', 'cy', 'w', 'h'), (float(fid), ok, 0.0, 0.0)):
			cols[k].append(v)
	for k in ('cx', 'cy', 'w', 'h'):
		scriptOp.appendChan(k).vals = cols[k]
	return
'''
rd = make(textDAT, 'regions_script', -775, 300)
rd.par.language = 'python'
rd.text = REGIONS
rc = make(scriptCHOP, 'regions', -600, 150)
setpar(rc, 'callbacks', 'regions_script')
for d in list(rc.docked):
	if d is not rd:
		d.destroy()
rc.cook(force=True)

# ---------------------------------------------------------------------------
# 3. Shader: región = la última que contiene el píxel; semilla por región
# ---------------------------------------------------------------------------
sd = comp.op('tile_shader')
s = sd.text
OLD_DECL = 'uniform vec4 uRegion;   // x, y = centro, z, w = ancho, alto (fracción del cuadro)\n'
NEW_DECL = ('uniform vec4 uRegions[16]; // 2 por región: (cx, cy, w, h) fracción del cuadro; (id, válida, 0, 0)\n'
			'uniform vec4 uRegionN;  // x = nº de regiones\n')
if OLD_DECL in s:
	s = s.replace(OLD_DECL, NEW_DECL)
OLD = '''	bool full = uDeform2.w < 0.5;
	vec2 org = full ? vec2(0.0) : (uRegion.xy - uRegion.zw * 0.5) * res;
	vec2 rs = full ? res : max(uRegion.zw * res, vec2(1.0));
	vec2 uv = (p - org) / rs;                                   // 0..1 en la región
	if (any(lessThan(uv, vec2(0.0))) || any(greaterThanEqual(uv, vec2(1.0))))
	{
		fragColor = TDOutputSwizzle(texture(sTD2DInputs[0], p / res));
		return;
	}
	uint seed0 = uint(uZone.w) * 64u;
'''
NEW = '''	// región: la última de la lista que contiene el píxel (Faces: la cara más grande va la última, encima)
	int nr = clamp(int(uRegionN.x + 0.5), 1, 8);
	vec2 org = vec2(0.0), rs = res, uv = vec2(0.0);
	int rid = -1;
	for (int i = 7; i >= 0; i--)
	{
		if (i >= nr) continue;
		vec4 rg = uRegions[2 * i], re = uRegions[2 * i + 1];
		if (re.y < 0.5) continue;                                // hueco vacío (Faces sin caras)
		vec2 o = (rg.xy - rg.zw * 0.5) * res, r = max(rg.zw * res, vec2(1.0));
		vec2 u = (p - o) / r;
		if (all(greaterThanEqual(u, vec2(0.0))) && all(lessThan(u, vec2(1.0))))
		{
			org = o; rs = r; uv = u; rid = int(re.x);
			break;
		}
	}
	if (rid < 0)
	{
		fragColor = TDOutputSwizzle(texture(sTD2DInputs[0], p / res));
		return;
	}
	uint seed0 = (uint(uZone.w) + uint(rid) * 977u) * 64u;      // cada región (cara), su collage; id 0 = fases 1–2
'''
if OLD in s:
	s = s.replace(OLD, NEW)
elif 'uint(rid) * 977u' not in s:
	print('build3: AVISO, no encuentro la región en el shader')
sd.text = s

tt = comp.op('tile')
setpar(tt, 'array0name', 'uRegions')
setpar(tt, 'array0type', 'vec4')
setpar(tt, 'array0arraytype', 'uniformarray')
setpar(tt, 'array0chop', 'regions')
for i in range(tt.seq.vec.numBlocks):
	if getattr(tt.par, 'vec%dname' % i).eval() in ('uRegion', 'uRegionN'):
		setpar(tt, 'vec%dname' % i, 'uRegionN')
		setexpr(tt, 'vec%dvaluex' % i, "op('regions').numSamples // 2")
		for cn in 'yzw':
			pv = getattr(tt.par, 'vec%dvalue%s' % (i, cn))
			pv.mode = ParMode.CONSTANT
			pv.val = 0
		break
else:
	print('build3: AVISO, no encuentro el uniform uRegion')
# uDeform2.w leía ['full', 'band'].index(Shape): con el valor nuevo 'faces' la expresión fallaba y el
# shader no aplicaba nada. Las regiones salen ya de regions: el uniform queda como constante.
for i in range(tt.seq.vec.numBlocks):
	if getattr(tt.par, 'vec%dname' % i).eval() == 'uDeform2':
		pv = getattr(tt.par, 'vec%dvaluew' % i)
		pv.mode = ParMode.CONSTANT
		pv.val = 1
# y ningún otro par del módulo puede depender de la lista vieja del menú Shape
for o in [comp] + list(comp.findChildren(depth=None)):
	for p in o.pars():
		if p.mode == ParMode.EXPRESSION and "['full', 'band']" in p.expr:
			print('build3: AVISO, expresión con la lista vieja de Shape:', o.path, p.name)
if comp.op('audiomod') is not None:              # expresiones nuevas de este build: por val si un slot las lleva
	comp.op('audiomod').module.relink(comp)
print('build3: hecho')
