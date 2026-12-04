# decayFX — build4 (1.2.2): los datos del frame se calculan UNA vez
# Ejecutar DENTRO del COMP después de build2 (build1 → build2 → build4; build3 = export, el último). Idempotente.
#
#   Antes: cada uniform uWarp / uWarp2 / uWarp3 llamaba a util.warp_u (10 componentes × 7 shaders) y varias
#   repetían la geometría del lienzo (~0,18 ms por llamada): con un Direction libre, ~1 ms de CPU por shader.
#   Ahora: un Script CHOP 'fdata' calcula geometría, Decay efectivo y sal del Reroll una sola vez y los
#   uniforms y la resolución del lienzo leen sus canales. Los shaders no cambian: misma imagen.
#
# Re-ejecutar build2 vuelve a poner las expresiones viejas: ejecutar build4 detrás.

comp = me.parent()
VERSION = '1.2.2'
MARK = '\n\n# ---- build4: datos del frame ----\n'

# ---------------------------------------------------------------------------
# 1. util: una función que devuelve todo lo que leen los uniforms
# ---------------------------------------------------------------------------
DATA = '''FDATA = ('w0', 'w1', 'w2', 'w3', 'w4', 'w5', 'w6', 'w7', 'w8', 'w9', 'lw', 'lh', 'decay', 'salt')


def frame_data(comp):
	"""Valores de FDATA, en orden: los 10 de warp_u, el tamaño del lienzo de línea, Decay efectivo y sal."""
	m = warp_mode(comp)
	W, H = img_size(comp)
	g = warp_geom(comp)
	cap = max(1280, W, H)
	if m:
		w = [m, math.radians(flow_angle(comp)), warp_rev(comp), g[0], g[1], g[2], g[3], g[4], W, H]
	else:
		w = [0.0] * 10
	lw = int(min(g[3], cap, 2048))
	lh = int(min(g[4], cap))
	return [float(v) for v in w] + [float(lw), float(lh), decay_eff(comp), salt(comp)]
'''

u = comp.op('util')
t = u.text
if MARK in t:
	t = t[:t.index(MARK)]
u.text = t.rstrip('\n') + '\n' + MARK + DATA

# ---------------------------------------------------------------------------
# 2. Script CHOP 'fdata'
# ---------------------------------------------------------------------------
CB = '''# fdata: geometría del lienzo, Decay efectivo y sal del Reroll, una vez por cook
def onCook(scriptOp):
	comp = scriptOp.parent()
	u = comp.op('util').module
	vals = u.frame_data(comp)
	scriptOp.clear()
	scriptOp.numSamples = 1
	for name, v in zip(u.FDATA, vals):
		scriptOp.appendChan(name)[0] = v
	return
'''
cb = comp.op('fdata_cb')
if cb is None:
	cb = comp.create(textDAT, 'fdata_cb')
cb.nodeX, cb.nodeY = 250, 1300
cb.par.language = 'python'
cb.text = CB

fd = comp.op('fdata')
if fd is None:
	fd = comp.create(scriptCHOP, 'fdata')
fd.nodeX, fd.nodeY = 250, 1150
for d in list(fd.docked):
	if d != cb:
		d.destroy()
fd.par.callbacks = 'fdata_cb'
for d in list(comp.findChildren(depth=1, name='fdata_callbacks')):
	d.destroy()

# ---------------------------------------------------------------------------
# 3. Las expresiones leen los canales
# ---------------------------------------------------------------------------
W0 = "op('util').module.warp_u(parent(), "
DECAY = "op('util').module.decay_eff(parent())"
SALT = "op('util').module.salt(parent())"
count = {'warp': 0, 'decay': 0, 'salt': 0, 'size': 0}

for g in comp.findChildren(depth=1, type=glslTOP):
	for p in g.pars('vec*value*'):
		if p.mode != ParMode.EXPRESSION:
			continue
		e = p.expr
		if e.startswith(W0) and e.endswith(')'):
			p.expr = "op('fdata')['w%d']" % int(e[len(W0):-1])
			count['warp'] += 1
			continue
		if SALT in e:
			e = e.replace(SALT, "op('fdata')['salt']")
			count['salt'] += 1
		if DECAY in e:
			e = e.replace(DECAY, "op('fdata')['decay']")
			count['decay'] += 1
		if e != p.expr:
			p.expr = e

wi = comp.op('warp_in')
for name, k, ch in (('resolutionw', 0, 'lw'), ('resolutionh', 1, 'lh')):
	p = wi.par[name]
	if p.expr == "op('util').module.line_size(parent(), %d)" % k:
		p.expr = "int(op('fdata')['%s'])" % ch
		count['size'] += 1

print('build4: expresiones cambiadas:', count)
v = comp.par['Version']
if v is not None:
	v.readOnly = False
	v.default = v.val = VERSION
	v.readOnly = True
fd.cook(force=True)
print('build4: fdata', fd.numChans, 'canales;', fd.errors() or 'sin errores')
