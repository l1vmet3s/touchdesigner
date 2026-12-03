# smearFX — build4: regiones que siguen las caras (fase 4)
# Ejecutar DENTRO del COMP después de build3 (build1 → build2 → build3 → build4). Idempotente.
#
#   - in3 (CHOP): out2 Faces de faceTrackGEN (una muestra por cara: xc yc w h id …, 0..1, origen
#     arriba-izquierda; sin caras, una fila con id −1).
#   - Layout = Faces: una banda por cara (hasta Max Faces, las más grandes; la más grande encima),
#     con Scale W / H y Offset X / Y (en tamaños de cara), Min Size y Smooth por id.
#   - Sin caras no hay bandas: el Script CHOP saca un hueco vacío (válida = 0) que el shader salta.
#   - El azar por banda (Slices, Edge Glitch) usa el id de la banda (la cara), no su posición en la
#     lista: si entra o sale una cara, las tiras de las demás no cambian.

comp = me.parent()

def setpar(o, name, val):
	p = getattr(o.par, name, None)
	if p is None:
		print('build4: AVISO, {} no tiene par {}'.format(o.path, name))
		return None
	try:
		p.val = val
	except Exception as e:
		print('build4: AVISO, {}.{} = {!r}: {}'.format(o.path, name, val, e))
	return p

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
# 1. Parámetros: Layout + Faces, página Faces
# ---------------------------------------------------------------------------
lay = comp.par.Layout
cur = lay.eval()
lay.menuNames = ['manual', 'random', 'faces']                 # valores nuevos al final
lay.menuLabels = ['Manual (list)', 'Random', 'Faces (in3)']
if cur in lay.menuNames:
	lay.val = cur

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
	p.enableExpr = "me.par.Shape == 'band' and me.par.Layout == 'faces'"
for name, val in saved.items():
	if comp.par[name] is not None:
		comp.par[name].val = val
try:
	comp.sortCustomPages(*[n for n in ('Region', 'Faces', 'Slices', 'Stretch', 'Wave', 'Liquify', 'Look', 'Tempo', 'Audio', 'Modulate', 'FX', 'About') if n in [x.name for x in comp.customPages]])
except Exception as e:
	print('build4: AVISO, no pude ordenar páginas:', e)
print('build4: parámetros OK')

# ---------------------------------------------------------------------------
# 2. in3 + bandas
# ---------------------------------------------------------------------------
i3 = make(inCHOP, 'in3', -775, 0)
i3.par.label = 'faces'

BANDS = '''# bands: 2 muestras por banda para el array uBands del shader.
# Muestra 2i: cx, cy, w, h (fracción del cuadro, origen abajo-izquierda).
# Muestra 2i + 1: ángulo (rad), id (azar de Slices / Edge Glitch), válida (1 / 0), 0.
# Lee los parámetros con .eval(): cocina solo cuando cambian (o cada frame mientras suaviza caras).
import math, random

MAXB = 8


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
	out = out[:max(1, min(MAXB, p.Maxfaces.eval()))]
	out.reverse()                                      # la más grande, la última (encima)
	return smooth(comp, out)


def smooth(comp, out):
	"""Suavizado exponencial por id (Smooth en segundos); una cara nueva entra en su sitio."""
	T = comp.par.Facesmooth.eval()
	if T <= 0 or not out:
		comp.store('sm_faces', {})
		return out
	f = absTime.frame                                  # mientras suaviza, cocina cada frame
	st = comp.fetch('sm_faces', {}, search=False)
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
	comp.store('sm_faces', new)
	return res


def bands(comp):
	"""(cx, cy, w, h, ángulo en grados, id) por banda."""
	p = comp.par
	ang = p.Angle.eval()
	if p.Shape.eval() == 'full':
		return [(0.5, 0.5, 1.0, 1.0, ang, 0)]
	lay = p.Layout.eval()
	if lay == 'manual':
		out = []
		for i, b in enumerate(comp.seq.Bands.blocks[:MAXB]):
			out.append((b.par.Centerx.eval(), b.par.Centery.eval(), b.par.Width.eval(), b.par.Height.eval(), ang, i))
		return out or [(0.5, 0.5, 0.3, 0.5, ang, 0)]
	if lay == 'faces':
		sw, sh = p.Facescalew.eval(), p.Facescaleh.eval()
		ox, oy = p.Faceoffsetx.eval(), p.Faceoffsety.eval()
		return [(cx + ox * w, cy + oy * h, w * sw, h * sh, ang, fid) for fid, cx, cy, w, h in faces(comp)]
	rng = random.Random(op('util').module.band_seed(comp) * 7919 + 17)   # Bandseed + Reroll
	wl, wh = sorted((p.Widthmin.eval(), p.Widthmax.eval()))
	hl, hh = sorted((p.Heightmin.eval(), p.Heightmax.eval()))
	jit = p.Anglejitter.eval()
	out = []
	for i in range(max(1, min(MAXB, p.Count.eval()))):
		w, h = rng.uniform(wl, wh), rng.uniform(hl, hh)
		cx = rng.uniform(min(w / 2, 0.5), max(1 - w / 2, 0.5))
		cy = rng.uniform(min(h / 2, 0.5), max(1 - h / 2, 0.5))
		out.append((cx, cy, w, h, ang + rng.uniform(-jit, jit), i))
	return out


def onSetupParameters(scriptOp):
	return


def onPulse(par):
	return


def onCook(scriptOp):
	b = [x + (1.0,) for x in bands(scriptOp.parent())]
	if not b:
		b = [(0.5, 0.5, 0.0, 0.0, 0.0, 0, 0.0)]        # hueco vacío: el shader lo salta
	scriptOp.clear()
	scriptOp.isTimeSlice = False
	scriptOp.numSamples = 2 * len(b)
	cols = {'cx': [], 'cy': [], 'w': [], 'h': []}
	for cx, cy, w, h, a, fid, ok in b:
		for k, v in zip(('cx', 'cy', 'w', 'h'), (cx, cy, w, h)):
			cols[k].append(v)
		for k, v in zip(('cx', 'cy', 'w', 'h'), (math.radians(a), float(fid), ok, 0.0)):
			cols[k].append(v)
	for k in ('cx', 'cy', 'w', 'h'):
		scriptOp.appendChan(k).vals = cols[k]
	return
'''
comp.op('bands_script').text = BANDS

# ---------------------------------------------------------------------------
# 3. Shader: saltar huecos vacíos; azar por id de banda
# ---------------------------------------------------------------------------
sd = comp.op('smear_shader')
s = sd.text
EDITS = (
	('uniform vec4 uBands[16];  // 2 por banda: (cx, cy, w, h) fracción del cuadro; (ángulo rad, índice, 0, 0)',
	 'uniform vec4 uBands[16];  // 2 por banda: (cx, cy, w, h) fracción del cuadro; (ángulo rad, id, válida, 0)'),
	('\t\tvec4 g = uBands[2 * i], e = uBands[2 * i + 1];\n\t\tvec2 c',
	 '\t\tvec4 g = uBands[2 * i], e = uBands[2 * i + 1];\n\t\tif (e.z < 0.5) continue;                     // hueco vacío (Faces sin caras)\n\t\tvec2 c'),
	('int tick = int(floor(uLook.w * 15.0)) + i * 7919;', 'int tick = int(floor(uLook.w * 15.0)) + int(e.y) * 7919;'),
	('ivec2 id = ivec2(k, i);', 'ivec2 id = ivec2(k, int(e.y));'),
)
for old, new in EDITS:
	if old in s:
		s = s.replace(old, new)
	elif new not in s:
		print('build4: AVISO, no encuentro en el shader:', old[:60])
sd.text = s
comp.op('bands').cook(force=True)
if comp.op('audiomod') is not None:              # expresiones nuevas de este build: por val si un slot las lleva
	comp.op('audiomod').module.relink(comp)
print('build4: hecho')
