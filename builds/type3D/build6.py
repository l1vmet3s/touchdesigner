# type3D — build6: copias (rejilla / pila) y sombra sobre el suelo (fase 5, segunda parte). Se ejecuta DENTRO del COMP,
# después de build1–5. Idempotente.
#   Copies : Copies X / Y / Z, Gap X / Y / Z, Height Variation, Ground Align, Rotation Step, Text Shift, Cycle Faces, Seed
#   Look   : Ground Shadow (Opacity, Softness, Offset): silueta proyectada según la luz, en su propio render

comp = me.parent()
U = "op('util').module."

def setpar(o, name, val):
	p = getattr(o.par, name, None)
	if p is None:
		print('build6: AVISO, {} no tiene par {}'.format(o.path, name))
		return None
	try:
		p.val = val
	except Exception as e:
		print('build6: AVISO, {}.{} = {!r}: {}'.format(o.path, name, val, e))
	return p

def setexpr(o, name, expr):
	p = getattr(o.par, name, None)
	if p is None:
		print('build6: AVISO, {} no tiene par {}'.format(o.path, name))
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
# 1. Parámetros
# ---------------------------------------------------------------------------
def page(name):
	for x in comp.customPages:
		if x.name == name:
			return x
	return comp.appendCustomPage(name)

def addnum(pg, name, label, default, lo, hi, kind='Float', clamp_lo=True, clamp_hi=True):
	old = getattr(comp.par, name, None)
	keep = None
	if old is not None:
		keep = old.val if old.mode == ParMode.CONSTANT else None
		old.destroy()
	p = (pg.appendInt if kind == 'Int' else pg.appendFloat)(name, label=label)[0]
	p.min, p.max, p.normMin, p.normMax = lo, hi, lo, hi
	p.clampMin, p.clampMax = clamp_lo, clamp_hi
	p.default = default
	p.val = default if keep is None else keep
	return p

def addtoggle(pg, name, label, default):
	old = getattr(comp.par, name, None)
	keep = None
	if old is not None:
		keep = old.val
		old.destroy()
	p = pg.appendToggle(name, label=label)[0]
	p.default = default
	p.val = default if keep is None else keep
	return p

pc = page('Copies')
addnum(pc, 'Copiesx', 'Copies X', 1, 1, 10, 'Int')
addnum(pc, 'Copiesy', 'Copies Y (stack)', 1, 1, 10, 'Int')
addnum(pc, 'Copiesz', 'Copies Z', 1, 1, 10, 'Int')
addnum(pc, 'Gapx', 'Gap X', 0.0, -1.0, 4.0, clamp_lo=False, clamp_hi=False)
addnum(pc, 'Gapy', 'Gap Y', 0.0, -1.0, 4.0, clamp_lo=False, clamp_hi=False)
addnum(pc, 'Gapz', 'Gap Z', 0.0, -1.0, 4.0, clamp_lo=False, clamp_hi=False)
addnum(pc, 'Heightvar', 'Height Variation', 0.0, 0.0, 1.0)
addtoggle(pc, 'Groundalign', 'Ground Align (same base)', True)
addnum(pc, 'Rotstep', 'Rotation Step (deg per copy)', 0.0, -90.0, 90.0, clamp_lo=False, clamp_hi=False)
addnum(pc, 'Textshift', 'Text Shift (repeats per copy)', 0.0, -2.0, 2.0, clamp_lo=False, clamp_hi=False)
addnum(pc, 'Cyclefaces', 'Cycle Faces per Copy', 0, 0, 3, 'Int')
addnum(pc, 'Copyseed', 'Copy Seed', 0, 0, 999, 'Int')
addtoggle(pc, 'Autoframe', 'Auto Frame Camera', False)
try:
	pc.sort('Copiesx', 'Copiesy', 'Copiesz', 'Gapx', 'Gapy', 'Gapz', 'Heightvar', 'Groundalign', 'Rotstep', 'Textshift', 'Cyclefaces', 'Copyseed', 'Autoframe')
except Exception as e:
	print('build6: AVISO orden de Copies', e)
for n in ('Gapx', 'Heightvar', 'Rotstep', 'Cyclefaces'):
	getattr(comp.par, n).startSection = True

pl = page('Look')
for n in ('Shadow', 'Shadowopacity', 'Shadowsoft', 'Shadowoffset'):
	pass
addtoggle(pl, 'Shadow', 'Ground Shadow', False)
addnum(pl, 'Shadowopacity', 'Shadow Opacity', 0.35, 0.0, 1.0)
addnum(pl, 'Shadowsoft', 'Shadow Softness (px)', 6.0, 0.0, 60.0, clamp_hi=False)
addnum(pl, 'Shadowoffset', 'Shadow Ground Offset', 0.0, -2.0, 2.0, clamp_lo=False, clamp_hi=False)
comp.par.Shadow.startSection = True
for n, e in (('Shadowopacity', "me.par.Shadow"), ('Shadowsoft', "me.par.Shadow"), ('Shadowoffset', "me.par.Shadow")):
	getattr(comp.par, n).enable = True
	getattr(comp.par, n).enableExpr = "%s.eval()" % e

# ---------------------------------------------------------------------------
# 2. util
# ---------------------------------------------------------------------------
UT = comp.op('util')
MARK = '# ---- build6: copias y sombra ----'
t = UT.text
TAIL = ''                                              # bloques de util de builds posteriores (si se repite este build, se conservan)
if MARK in t:
	j = t.find('\n# ---- build', t.index(MARK) + len(MARK))
	TAIL = t[j:] if j >= 0 else ''
	t = t[:t.index(MARK)]
UT.text = t.rstrip() + '\n\n\n' + MARK + r'''
MAXCOPIES = 400


def counts(comp):
	p = comp.par
	nx, ny, nz = (max(1, int(p.Copiesx.eval())), max(1, int(p.Copiesy.eval())), max(1, int(p.Copiesz.eval())))
	while nx * ny * nz > MAXCOPIES:                 # tope de seguridad: se recorta el eje mayor
		m = max(nx, ny, nz)
		if nx == m:
			nx -= 1
		elif nz == m:
			nz -= 1
		else:
			ny -= 1
	return nx, ny, nz


def footprint(comp):
	"""Caja que ocupa una copia sin escalar (x, y, z) según la forma."""
	sh = comp.par.Shape.eval()
	W, H, D = val(comp, 'Width'), val(comp, 'Height'), val(comp, 'Depth')
	R = val(comp, 'Radius')
	if sh == 'box':
		return W, H, D
	if sh in ('prism', 'cylinder', 'cone', 'tube'):
		return 2 * R, H, 2 * R
	if sh == 'torus':
		r = val(comp, 'Tuberadius')
		return 2 * (R + r), 2 * r, 2 * (R + r)
	if sh == 'sphere':
		return 2 * R, 2 * R, 2 * R
	if sh == 'ribbon':
		w = val(comp, 'Ribbonwidth')
		path = comp.par.Ribbonpath.eval()
		k = 3.0 if path == 'knot' else 2.0
		return k * R * (1.0 if path != 'knot' else 0.9) + w, (H if path == 'helix' else 0.6 * w), k * R * (1.0 if path != 'knot' else 0.9) + w
	return W, H, D


def instance_count(comp):
	nx, ny, nz = counts(comp)
	return patch_count(comp) * nx * ny * nz


def pitch(comp):
	f = footprint(comp)
	s = val(comp, 'Size')
	return ((f[0] + val(comp, 'Gapx')) * s, (f[1] + val(comp, 'Gapy')) * s, (f[2] + val(comp, 'Gapz')) * s)


def ground_y(comp):
	"""Altura del suelo (mundo): la base de la copia más baja + Ground Offset."""
	nx, ny, nz = counts(comp)
	f = footprint(comp)
	s = val(comp, 'Size')
	py = pitch(comp)[1]
	return -0.5 * f[1] * s - 0.5 * (ny - 1) * py + val(comp, 'Shadowoffset')


def total_radius(comp):
	"""Radio de la esfera que contiene todas las copias."""
	nx, ny, nz = counts(comp)
	f = footprint(comp)
	s = val(comp, 'Size')
	px, py, pz = pitch(comp)
	hv = 1.0 + 0.75 * val(comp, 'Heightvar')                 # con Height Variation, la copia más alta mide hasta 1 + 0,75 × Variation
	tx, ty, tz = f[0] * s + (nx - 1) * px, f[1] * s * hv + (ny - 1) * py, f[2] * s + (nz - 1) * pz
	return 0.5 * math.sqrt(tx * tx + ty * ty + tz * tz)


def fit(comp):
	"""Factor de Auto Frame: cuánto se aleja la cámara (o crece Ortho Size) para que quepan todas las copias."""
	if not comp.par.Autoframe.eval():
		return 1.0
	f = footprint(comp)
	s = val(comp, 'Size')
	r1 = 0.5 * math.sqrt(f[0] ** 2 + f[1] ** 2 + f[2] ** 2) * s
	return max(1.0, 1.0 + (total_radius(comp) / max(r1, 1e-4) - 1.0) * 1.25)     # +25 % de margen sobre la esfera: la imagen es más ancha que alta


def cam_range(comp, k):
	"""near / far de la cámara: la escena entera (copias incluidas) dentro."""
	d = val(comp, 'Camdist') * fit(comp)
	R = 6.0 * val(comp, 'Size') + total_radius(comp)
	return max(0.05, d - R) if k == 0 else d + R


def cu(comp, k, i):
	"""Uniforms de las copias: k = 1..4 (uCopy1..4), 5 = uShadow."""
	if k == 1:
		return (counts(comp) + (patch_count(comp),))[i]
	if k == 2:
		return (pitch(comp) + (val(comp, 'Heightvar'),))[i]
	if k == 3:
		return (math.radians(val(comp, 'Rotstep')), val(comp, 'Textshift'), int(comp.par.Cyclefaces.eval()), int(comp.par.Copyseed.eval()))[i]
	if k == 4:
		return (1.0 if comp.par.Groundalign.eval() else 0.0, 0.0, 0.0, 0.0)[i]
	return (ground_y(comp), 0.0, 0.0, 0.0)[i]
''' + TAIL

# ---------------------------------------------------------------------------
# 3. Shaders de la superficie: copias
# ---------------------------------------------------------------------------
import re
vx = comp.op('surf_mat_vertex')
s = vx.text
if 'uCopy1' not in s:
	s = re.sub(r'\buDim\b', 'gDim', s)
	s = s.replace('uniform vec4 gDim;', 'uniform vec4 uDim;', 1)
	def sub(old, new):
		global s
		if old not in s:
			print('build6: AVISO, no encuentro en el vertex: ' + old[:70])
		s = s.replace(old, new, 1)
	sub('out vec2 vUV;', '''uniform vec4 uCopy1;    // x, y, z = copias, w = parches por copia
uniform vec4 uCopy2;    // xyz = paso entre copias (mundo), w = Height Variation
uniform vec4 uCopy3;    // x = giro por copia (rad), y = desfase del texto, z = ciclo de caras, w = semilla
uniform vec4 uCopy4;    // x = base común
uniform vec4 uShadow;   // x = suelo (mundo)
vec4 gDim;
out vec2 vUV;''')
	sub('flat out int vSlot;', 'flat out int vSlot;\nflat out float vShift;')
	sub('	int pat = TDInstanceID();', '''	int iid = TDInstanceID();
	int PP = max(int(uCopy1.w + 0.5), 1);
	int pat = iid % PP;
	int cid = iid / PP;
	int cnx = max(int(uCopy1.x + 0.5), 1), cny = max(int(uCopy1.y + 0.5), 1), cnz = max(int(uCopy1.z + 0.5), 1);
	int cix = cid % cnx;
	int ciz = (cid / cnx) % cnz;
	int ciy = cid / (cnx * cnz);
	float hh = fract(sin(float(cid) * 127.1 + uCopy3.w * 311.7) * 43758.5453);
	gDim = uDim;
	gDim.y = uDim.y * (1.0 + uCopy2.w * (hh * 2.0 - 1.0) * 0.75);
	vec3 off = vec3((float(cix) - 0.5 * float(cnx - 1)) * uCopy2.x, (float(ciy) - 0.5 * float(cny - 1)) * uCopy2.y, (float(ciz) - 0.5 * float(cnz - 1)) * uCopy2.z);
	if (uCopy4.x > 0.5) off.y += (gDim.y - uDim.y) * 0.5 * uXf.w;''')
	sub('mat3 M = Rot(uXf.xyz);', 'mat3 M = Rot(uXf.xyz + vec3(0.0, uCopy3.x * float(cid), 0.0));')
	sub('vec3 w = M * (p0 * uXf.w);', 'vec3 w = M * (p0 * uXf.w) + off;')
	sub('	vSlot = slot;', '''	if (slot < 4 && uCopy3.z > 0.5) slot = (slot + cid * int(uCopy3.z + 0.5)) % 4;
	vSlot = slot;
	vShift = float(cid) * uCopy3.y;''')
	vx.text = s

px = comp.op('surf_mat_pixel')
s = px.text
if 'vShift' not in s:
	def subp(old, new):
		global s
		if old not in s:
			print('build6: AVISO, no encuentro en el pixel: ' + old[:70])
		s = s.replace(old, new, 1)
	subp('flat in int vSlot;', 'flat in int vSlot;\nflat in float vShift;')
	subp('	xp += dir * kr * uMove.x;', '	xp += dir * kr * uMove.x + vShift;')
	px.text = s

sm = comp.op('surf_mat')
def vec_index(mat, name):
	for i in range(mat.seq.vec.numBlocks):
		if mat.par['vec%dname' % i].eval() == name:
			return i
	return None

def addvec(mat, name, k):
	i = vec_index(mat, name)
	if i is None:
		mat.seq.vec.numBlocks += 1
		i = mat.seq.vec.numBlocks - 1
		setpar(mat, 'vec%dname' % i, name)
	for j, cn in enumerate('xyzw'):
		setexpr(mat, 'vec%dvalue%s' % (i, cn), U + 'cu(parent(), %d, %d)' % (k, j))

for k in range(1, 5):
	addvec(sm, 'uCopy%d' % k, k)
addvec(sm, 'uShadow', 5)

setexpr(comp.op('surf_geo'), 'numinstances', U + 'instance_count(parent())')

# cámara: Auto Frame y near / far con todas las copias dentro
UT = comp.op('util')
CAMOLD = "d = val(comp, 'Camdist')\n\treturn (d * math.cos"
if CAMOLD in UT.text:                                    # (cam_range ya lleva '* fit(comp)': se mira solo la función cam)
	UT.text = UT.text.replace(CAMOLD, "d = val(comp, 'Camdist') * fit(comp)\n\treturn (d * math.cos", 1)
elif "d = val(comp, 'Camdist') * fit(comp)\n\treturn (d * math.cos" not in UT.text:
	print('build6: AVISO, no encuentro la función cam del util')
cam = comp.op('cam1')
setexpr(cam, 'orthowidth', 'parent().par.Orthosize * ' + U + 'fit(parent())')
setexpr(cam, 'near', U + 'cam_range(parent(), 0)')
setexpr(cam, 'far', U + 'cam_range(parent(), 1)')

# ---------------------------------------------------------------------------
# 4. Sombra: misma geometría proyectada sobre el suelo, en su propio render
# ---------------------------------------------------------------------------
svx = make(textDAT, 'shadow_mat_vertex', 0, 450)
svx.par.language = 'glsl'
t = comp.op('surf_mat_vertex').text
a = t.index('	vec4 view = uTDMats')
t = t[:a] + '''	{
		vec3 Lh = normalize(uLight.xyz);
		float ly = max(Lh.y, 0.12);
		float ts = (w.y - uShadow.x) / ly;
		w = vec3(w.x - Lh.x * ts, uShadow.x, w.z - Lh.z * ts);
	}
''' + t[a:]
svx.text = t
spx = make(textDAT, 'shadow_mat_pixel', 175, 450)
spx.par.language = 'glsl'
spx.text = '''// shadow_mat (pixel): silueta opaca; la opacidad y el desenfoque se aplican después, sobre la imagen
layout(location = 0) out vec4 oFragColor;
void main()
{
	TDCheckDiscard();
	oFragColor = TDOutputSwizzle(vec4(0.0, 0.0, 0.0, 1.0));
}
'''
shm = comp.op('shadow_mat')
if shm is not None:
	shm.destroy()
shm = comp.copy(comp.op('surf_mat'), name='shadow_mat')
shm.nodeX, shm.nodeY = 0, 600
setpar(shm, 'vdat', svx.name)
setpar(shm, 'pdat', spx.name)
shm.par.vdat = svx
shm.par.pdat = spx
setpar(shm, 'blending', False)
setpar(shm, 'depthtest', False)
setpar(shm, 'depthwriting', False)
setpar(shm, 'cullface', 'nocull')

sgeo = comp.op('shadow_geo')
if sgeo is not None:
	sgeo.destroy()
sgeo = comp.copy(comp.op('surf_geo'), name='shadow_geo')
sgeo.nodeX, sgeo.nodeY = 350, 600
sgeo.par.material = shm.name

srd = comp.op('shadow_render')
if srd is not None:
	srd.destroy()
srd = comp.copy(comp.op('render1'), name='shadow_render')
srd.nodeX, srd.nodeY = 350, 450
srd.par.geometry = sgeo.name
lv = make(levelTOP, 'shadow_lvl', 525, 450)
lv.inputConnectors[0].connect(srd)
setexpr(lv, 'opacity', 'parent().par.Shadowopacity')
bl = make(blurTOP, 'shadow_blur', 700, 450)
bl.inputConnectors[0].connect(lv)
setexpr(bl, 'size', 'parent().par.Shadowsoft')
ov = make(compositeTOP, 'shadow_comp', 875, 450)
setpar(ov, 'operand', 'over')
ov.inputConnectors[0].connect(comp.op('render1'))
ov.inputConnectors[1].connect(bl)
sw = make(switchTOP, 'shadow_sw', 1050, 450)
sw.inputConnectors[0].connect(comp.op('render1'))
sw.inputConnectors[1].connect(ov)
setexpr(sw, 'index', '1 if parent().par.Shadow else 0')
comp.op('null_out').inputConnectors[0].connect(sw)

# Modulate: los pars nuevos (Gap, Height Variation, Rotation Step, Text Shift, Shadow…) entran en la lista de destinos
am = comp.op('audiomod')
if am is not None and comp.op('in2') is not None:
	am.module.install(comp, {'auto_targets': True, 'input': 'in2', 'targets': [], 'defaults': ['travelu', 'twist', 'bend', 'noiseamt', 'waveamt', 'size'],
							 'pos': (-1300, 1700), 'no_pages': ['Faces', 'Palette'], 'no_pars': ['Gap']})
try:
	comp.sortCustomPages('Shape', 'Deform', 'Text', 'Faces', 'Palette', 'Look', 'Copies', 'Motion', 'Tempo', 'Camera', 'Audio', 'Modulate', 'Output')
except Exception as e:
	print('build6: AVISO sortCustomPages', e)
print('build6: hecho')
