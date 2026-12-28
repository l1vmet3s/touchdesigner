# partsFX — build2: reglas. Hasta seis, una encima de otra: qué partes, y qué pasa en ellas (Fill, Stamp, Color, Hide).
# Ejecutar DENTRO del COMP (Text DAT build2 → Run Script) después de build1. Idempotente; conserva los valores del panel.
# build2.py se monta con assemble.py (build2_src.py + engine.py + rules.glsl).
#
#   photo ─┐
#   still ─┴→ hold ─┬→ rules (data, zone0-2, in2-in4) → null_fx ─┐
#                   ├→ view (partes en colores) ─────────────────┴→ viewsw → cross1 → switch1 → out1
#                   └→ rules_mask → masksw → null_mask → out2
comp = me.parent()
VERSION = '0.2.0'

ENGINE = '''@@ENGINE@@'''

RULES_GLSL = '''@@GLSL@@'''

# @@HELPERS@@
def rewire(o, srcs):
	# en un OP de varias entradas, desconectar una corre las demás: se rehacen todas
	if [k.connections[0].owner if k.connections else None for k in o.inputConnectors][:len(srcs)] != srcs:
		for k in reversed(o.inputConnectors):
			if k.connections:
				k.disconnect()
		for i, x in enumerate(srcs):
			o.inputConnectors[i].connect(x)

# 1. Parámetros
pg = page('Parts')
v = par('View', lambda: pg.appendMenu('View', label='View'))
was = v.eval() if len(v.menuNames) == 3 else 'result'
v.menuNames, v.menuLabels = ['result', 'all', 'one'], ['Result', 'All Parts', 'One Part']
v.default = 'result'
v.val = was
par('Trim', lambda: pg.appendToggle('Trim', label='Trim Symbols'), True, startSection=True)

KEYS = [('Hair', 'Hair'), ('Face', 'Face Skin'), ('Eyes', 'Eyes'), ('Brows', 'Eyebrows'), ('Nose', 'Nose'), ('Mouth', 'Mouth'),
		('Body', 'Body Skin'), ('Clothes', 'Clothes'), ('Accessories', 'Accessories'), ('Background', 'Background')]
#        partes, invertir, acción
START = [(['Hair'], False, 'fill'), (['Eyes'], False, 'stamp'), (['Mouth'], True, 'color'), (['Clothes'], False, 'fill'),
		 (['Background'], False, 'hide'), (['Face'], False, 'fill')]
COLORS = [(1, .92, .1), (1, .15, .35), (.05, .05, .05), (.1, .9, .55), (1, 1, 1), (.35, .4, 1)]
def rule(r):
	n = str(r)
	pg = page('Rule ' + n)
	on, inv, act = START[r - 1]
	F = lambda name, label, d, lo, hi, cmin=True, cmax=False, **k: par(name + n, lambda: pg.appendFloat(name + n, label=label), d,
		normMin=lo, normMax=hi, min=lo, max=hi, clampMin=cmin, clampMax=cmax, **k)
	def M(name, label, d, names, labels, **k):
		new = getattr(comp.par, name + n, None) is None
		p = par(name + n, lambda: pg.appendMenu(name + n, label=label), menuNames=names, menuLabels=labels, **k)
		p.default = d
		if new:
			p.val = d
	def RGB(name, label, d):
		new = getattr(comp.par, name + n + 'r', None) is None
		if new:
			pg.appendRGB(name + n, label=label)
		for c, x in zip('rgb', d):
			p = getattr(comp.par, name + n + c)
			p.default = x
			if new:
				p.val = x
	T = lambda name, label, d, **k: par(name + n, lambda: pg.appendToggle(name + n, label=label), d, **k)
	T('On', 'Rule On', r == 1)
	M('Action', 'Action', act, ['fill', 'stamp', 'color', 'hide'], ['Fill with Symbols', 'Stamp on Each Part', 'Solid Color', 'Hide'])
	F('Opacity', 'Opacity', 1.0, 0, 1, cmax=True)
	for i, (k, lab) in enumerate(KEYS):
		T(k, lab, k in on, startSection=i == 0)
	T('Invert', 'Invert (All But These)', inv)
	F('Grow', 'Grow / Shrink %', 0.0, -10, 10, cmin=False, startSection=True)
	F('Feather', 'Feather %', 0.0, 0, 10)
	M('Symbol', 'Symbol', 'a', ['a', 'b', 'c', 'mix'], ['A', 'B', 'C', 'Mix'], startSection=True)
	F('Size', 'Size %', 5.0, 1, 30)
	F('Spacing', 'Spacing', 0.8, 0.4, 3)
	M('Layout', 'Layout', 'brick', ['grid', 'brick'], ['Grid', 'Brick'])
	M('Edge', 'Edge', 'cut', ['cut', 'whole'], ['Cut at the Edge', 'Whole Symbols'])
	F('Stampscale', 'Stamp Scale', 1.4, 0.2, 4)
	F('Rotate', 'Rotate', 0.0, -180, 180, cmin=False)
	F('Rotrandom', 'Random Rotate', 0.0, 0, 180, startSection=True)
	F('Sizerandom', 'Random Size', 0.0, 0, 1, cmax=True)
	F('Posrandom', 'Random Position', 0.0, 0, 1, cmax=True)
	par('Seed' + n, lambda: pg.appendInt('Seed' + n, label='Seed'), r, normMin=0, normMax=100)
	M('Colormode', 'Symbol Color', 'tint', ['original', 'tint', 'photo'], ['Original', 'Color', 'From Photo'], startSection=True)
	RGB('Color', 'Color', COLORS[r - 1])
	M('Behind', 'Behind Symbols', 'photo', ['photo', 'color', 'none'], ['Photo', 'Color', 'Transparent'])
	RGB('Backcolor', 'Behind Color', (.05, .05, .05))
	a = 'me.par.Action%s' % n
	fill, sym = a + " == 'fill'", a + " in ('fill', 'stamp')"
	for names, e in ((('Size', 'Spacing', 'Layout', 'Edge', 'Sizerandom', 'Posrandom'), fill), (('Stampscale',), a + " == 'stamp'"),
			(('Symbol', 'Rotate', 'Rotrandom', 'Seed', 'Colormode'), sym), (('Behind',), fill), (('Grow', 'Feather'), a + " != 'stamp'")):
		for q in names:
			getattr(comp.par, q + n).enableExpr = e
	for c in 'rgb':
		getattr(comp.par, 'Color' + n + c).enableExpr = "%s == 'color' or (%s and me.par.Colormode%s == 'tint')" % (a, sym, n)
		getattr(comp.par, 'Backcolor' + n + c).enableExpr = "%s and me.par.Behind%s == 'color'" % (fill, n)
for r in range(1, 7):
	rule(r)
comp.sortCustomPages('Parts', *['Rule %d' % r for r in range(1, 7)], 'About')
p = comp.par.Version
p.readOnly = False
p.val = p.default = VERSION
p.readOnly = True

# 2. Entradas y datos
ph = comp.op('photo')
ins = []
for i, L in enumerate('ABC'):
	o = make(inTOP, 'in%d' % (i + 2), 0, 600 - 150 * i)
	o.par.label = 'Symbol ' + L
	setpar(o, 'connectorder', i + 1)
	t = make(resolutionTOP, 'sym%d' % i, 175, 600 - 150 * i)
	connect(t, 0, o)
	for n, v in (('outputresolution', 'custom'), ('resolutionw', 128), ('resolutionh', 128), ('outputaspect', 'resolution')):
		setpar(t, n, v)
	ins.append(o)
dat('engine', 0, -300, ENGINE)
def script(name, x, y, call):
	t = make(scriptTOP, name, x, y)
	cb = dat(name + '_code', x - 175, y, "def onCook(scriptOp):\n\tme.parent().op('engine').module.%s\n\treturn\n" % call)
	setpar(t, 'callbacks', cb.name)
	for d in list(t.docked):
		if d.name != cb.name:
			d.destroy()
	return t
st = script('still', 350, -600, 'draw_still(scriptOp, me.parent())')
da = script('data', 350, -750, 'draw_data(scriptOp, me.parent())')
zs = [script('zone%d' % i, 350, -900 - 150 * i, 'draw_zone(scriptOp, me.parent(), %d)' % i) for i in range(3)]
ho = make(switchTOP, 'hold', 525, 150)
connect(ho, 0, ph)
connect(ho, 1, st)

# 3. Shader de reglas
def glsl(name, x, y, txt):
	g = make(glslmultiTOP, name, x, y)
	rewire(g, [ho, da] + zs + ins)
	c = make(textDAT, name + '_code', x, y - 150)
	setpar(c, 'language', 'glsl')
	c.text = txt
	setpar(g, 'pixeldat', c.name)
	setpar(g, 'inputfiltertype', 'mipmap')
	setpar(g, 'format', 'rgba8fixed')
	for d in list(g.docked):
		if d.name != c.name:
			d.destroy()
	return g
g = glsl('rules', 525, -600, RULES_GLSL)
gm = glsl('rules_mask', 525, -900, '#define MASK\n' + RULES_GLSL)
vw, mk = comp.op('view'), comp.op('mask')
for o in (vw, mk):
	rewire(o, [ho] + [comp.op('parts%d' % i) for i in range(3)])
	setexpr(o, 'vec0valuex', 'max(parent().par.View.menuIndex - 1, 0)')
vs = make(switchTOP, 'viewsw', 700, 0)
ms = make(switchTOP, 'masksw', 700, -300)
nf, nm = comp.op('null_fx'), comp.op('null_mask')
nf.nodeX = nm.nodeX = 875
for s, a, b, n in ((vs, g, vw, nf), (ms, gm, mk, nm)):
	connect(s, 0, a)
	connect(s, 1, b)
	setexpr(s, 'index', 'min(parent().par.View.menuIndex, 1)')
	connect(n, 0, s)
cr = comp.op('cross1')
connect(cr, 0, ho)
for n, x in (('cross1', 1050), ('switch1', 1225), ('out1', 1400), ('out2', 1400)):
	comp.op(n).nodeX = x
print('build2: hecho')
