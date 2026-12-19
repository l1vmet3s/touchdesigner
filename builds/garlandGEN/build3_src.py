# garlandGEN — build3: animación de las luces (fase 3). Ejecutar DENTRO del COMP tras build2. Idempotente.
#
#   clk_rate / clk_speed (Free: ciclos por segundo, integrados) · clk_lib (Beat: beats del reloj común ÷ Every) → clk_src → null_clk
#   sec_rate / sec_speed → null_sec (segundos; solo se leen con animación o golpes activos)
#   hit_data: nº del último golpe y su hora; el pulso Hit (y el audio en la fase 5) llama a anim.fire()
#   Todo el nivel de cada bombilla se calcula en bulb_vertex (level()): quieto, 0 cooks.

comp = me.parent()
VERSION = '0.3.0'

ANIM = r'''__ANIM__'''
LIBCLOCK = r'''__LIBCLOCK__'''
BULB_V = r'''__BULB_V__'''
PEXEC = r'''__PEXEC__'''

MODES = [('steady', 'Steady'), ('twinkle', 'Twinkle'), ('blink', 'Blink'), ('alternate', 'Alternate'), ('chase', 'Chase'),
		 ('wave', 'Wave'), ('sparkle', 'Sparkle'), ('drawon', 'Draw On'), ('breathe', 'Breathe')]
HITS = [('off', 'Off'), ('flash', 'Flash'), ('step', 'Step'), ('pop', 'Random Pop'), ('burst', 'Burst')]
EVERY = [('0.25', '1/4'), ('0.5', '1/2'), ('1', '1'), ('2', '2'), ('4', '4'), ('8', '8'), ('16', '16')]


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

def page(name):
	for x in comp.customPages:
		if x.name == name:
			return x
	return comp.appendCustomPage(name)

def _get(name, create):
	p = getattr(comp.par, name, None)
	if p is not None:
		return p, False
	return create()[0], True

def num(pg, kind, name, label, default, lo, hi, clamp=(False, False)):
	p, new = _get(name, lambda: (pg.appendInt if kind == 'i' else pg.appendFloat)(name, label=label))
	p.label = label
	p.default = default
	p.min = p.normMin = lo
	p.max = p.normMax = hi
	p.clampMin, p.clampMax = clamp
	if new:
		p.val = default
	return p

def menu(pg, name, label, names, labels, default):
	p, new = _get(name, lambda: pg.appendMenu(name, label=label))
	p.label = label
	p.menuNames, p.menuLabels = names, labels
	p.default = default
	if new or str(p.eval()) not in names:
		p.val = default
	return p

def toggle(pg, name, label, default):
	p, new = _get(name, lambda: pg.appendToggle(name, label=label))
	p.label = label
	p.default = default
	if new:
		p.val = default
	return p

def pulse(pg, name, label):
	p, new = _get(name, lambda: pg.appendPulse(name, label=label))
	p.label = label
	return p

def code(name, txt, x, y, lang='python'):
	d = make(textDAT, name, x, y)
	d.par.language = lang
	d.text = txt
	return d

# ---------------------------------------------------------------------------------------------------------------
# 1. Parámetros
# ---------------------------------------------------------------------------------------------------------------
pg = page('Animate')
menu(pg, 'Anim', 'Animation', [m[0] for m in MODES], [m[1] for m in MODES], 'steady')
menu(pg, 'Sync', 'Sync', ['free', 'beat'], ['Free (seconds)', 'Beat (common clock)'], 'free')
num(pg, 'f', 'Speed', 'Speed (cycles/s)', 0.5, 0.0, 4.0, (True, False))
menu(pg, 'Every', 'Every (beats)', [e[0] for e in EVERY], [e[1] for e in EVERY], '4')
toggle(pg, 'Reverse', 'Reverse', False)
num(pg, 'f', 'Spread', 'Spread (waves)', 1.0, 0.0, 16.0, (True, False))
num(pg, 'f', 'Ontime', 'On Time', 0.5, 0.05, 1.0, (True, True))
num(pg, 'f', 'Softness', 'Softness', 0.4, 0.0, 1.0, (True, True))
num(pg, 'f', 'Minlevel', 'Min Level', 0.0, 0.0, 1.0, (True, True))
num(pg, 'f', 'Flicker', 'Flicker', 0.0, 0.0, 1.0, (True, True))
num(pg, 'i', 'Group', 'Chase Length (bulbs)', 4, 1, 16, (True, False))
pulse(pg, 'Resync', 'Resync')
comp.par.Speed.enableExpr = "me.par.Sync == 'free'"
comp.par.Every.enableExpr = "me.par.Sync == 'beat'"

pg = page('Hits')
menu(pg, 'Hitaction', 'Hit Action', [h[0] for h in HITS], [h[1] for h in HITS], 'flash')
num(pg, 'f', 'Hitdecay', 'Hit Decay (s)', 0.35, 0.02, 3.0, (True, False))
num(pg, 'f', 'Hitamount', 'Pop Amount', 0.25, 0.0, 1.0, (True, True))
pulse(pg, 'Hit', 'Hit')
menu(pg, 'Hittrigger', 'Hit Trigger', ['manual', 'beat', 'audio', 'both'], ['Manual (Hit button)', 'Beat', 'Audio Hit', 'Beat + Audio Hit'], 'manual')
menu(pg, 'Hitevery', 'Hit Every (beats)', [e[0] for e in EVERY], [e[1] for e in EVERY], '1')
comp.par.Hitevery.enableExpr = "me.par.Hittrigger != 'manual'"
try:
	pg.sort(*[n for n in ('Hittrigger', 'Hitevery', 'Hitaction', 'Hitdecay', 'Hitamount', 'Hit')])
except Exception as e:
	print('build3: AVISO, no pude ordenar Hits:', e)

try:
	order = ['Trace', 'Circuit', 'Lights', 'Color', 'Glow', 'Cable', 'Animate', 'Hits', 'Preview', 'About']
	comp.sortCustomPages(*[n for n in order if n in [x.name for x in comp.customPages]])
except Exception as e:
	print('build3: AVISO, no pude ordenar páginas:', e)
comp.par.Version.readOnly = False
comp.par.Version.val = VERSION
comp.par.Version.readOnly = True
print('build3: parámetros OK')

# ---------------------------------------------------------------------------------------------------------------
# 2. Reloj, segundos y golpes
# ---------------------------------------------------------------------------------------------------------------
code('anim', ANIM, 175, 500)
code('libclock', LIBCLOCK, 350, 800)
A = "op('anim').module."
cr = make(constantCHOP, 'clk_rate', 0, 800)
setpar(cr, 'const0name', 't')
setexpr(cr, 'const0value', "parent().par.Speed.eval() * " + A + "sign(parent()) if parent().par.Anim.eval() != 'steady' else 0")
cs = make(speedCHOP, 'clk_speed', 175, 800)
cs.inputConnectors[0].connect(cr)
cl = make(constantCHOP, 'clk_lib', 175, 950)
setpar(cl, 'const0name', 't')
setexpr(cl, 'const0value', "op('libclock').module.held(parent(), " + A + "running(parent())) / float(parent().par.Every.eval()) * " + A + "sign(parent())")
c0 = make(constantCHOP, 'clk_zero', 175, 1100)
setpar(c0, 'const0name', 't')
setpar(c0, 'const0value', 0)
sw = make(switchCHOP, 'clk_src', 350, 950)
for i, src in enumerate((cs, cl, c0)):
	if len(sw.inputConnectors[i].connections) == 0:
		sw.inputConnectors[i].connect(src)
setexpr(sw, 'index', "2 if parent().par.Anim.eval() == 'steady' else (1 if parent().par.Sync.eval() == 'beat' else 0)")
nc = make(nullCHOP, 'null_clk', 525, 950)
if not nc.inputConnectors[0].connections:
	nc.inputConnectors[0].connect(sw)
setpar(nc, 'cooktype', 'always')

sr = make(constantCHOP, 'sec_rate', 0, 1250)
setpar(sr, 'const0name', 's')
setpar(sr, 'const0value', 1)
ss = make(speedCHOP, 'sec_speed', 175, 1250)
ss.inputConnectors[0].connect(sr)
ns = make(nullCHOP, 'null_sec', 350, 1250)
ns.inputConnectors[0].connect(ss)
setpar(ns, 'cooktype', 'always')

hd = make(constantCHOP, 'hit_data', 525, 1250)
setpar(hd, 'const0name', 'count')
setpar(hd, 'const1name', 't0')

# ---------------------------------------------------------------------------------------------------------------
# 3. Shader y uniforms
# ---------------------------------------------------------------------------------------------------------------
code('bulb_vertex', BULB_V, 700, 650, 'glsl')
bm = comp.op('bulb_mat')
if bm is None:
	raise Exception('build3: ejecuta antes build2')
names = [getattr(bm.par, 'vec%dname' % i).eval() for i in range(bm.seq.vec.numBlocks)]
items = [
	('uAn1', ("op('anim').module.mode(parent())", "op('null_clk')['t']", 'parent().par.Spread', 'parent().par.Ontime')),
	('uAn2', ('parent().par.Softness', 'parent().par.Minlevel', 'parent().par.Flicker',
			  "float(op('null_sec')['s']) if op('anim').module.need_sec(parent()) else 0")),
	('uAn3', ("op('anim').module.HITS.index(parent().par.Hitaction.eval())", "float(op('hit_data')['count'])",
			  "float(op('hit_data')['t0'])", 'parent().par.Hitdecay')),
	('uAn4', ('parent().par.Hitamount', 'parent().par.Group')),
]
for uname, exprs in items:
	if uname in names:
		i = names.index(uname)
	else:
		i = bm.seq.vec.numBlocks
		bm.seq.vec.numBlocks = i + 1
		names.append(uname)
	setpar(bm, 'vec%dname' % i, uname)
	for cn in 'xyzw':
		pv = getattr(bm.par, 'vec%dvalue%s' % (i, cn))
		pv.mode = ParMode.CONSTANT
		pv.val = 0
	for cn, e in zip('xyzw', exprs):
		setexpr(bm, 'vec%dvalue%s' % (i, cn), e)

pe = comp.op('pexec')
if pe is None:
	raise Exception('build3: ejecuta antes build1')
pe.text = PEXEC

HEXEC = '''def onFrameStart(frame):
	comp = me.parent()
	comp.op('anim').module.tick(comp)
	return

def onStart():
	return

def onCreate():
	return

def onExit():
	return

def onFrameEnd(frame):
	return

def onPlayStateChange(state):
	return

def onDeviceChange():
	return

def onProjectPreSave():
	return

def onProjectPostSave():
	return
'''
he = make(executeDAT, 'hit_exec', 0, 150)
he.text = HEXEC
setpar(he, 'framestart', True)
setexpr(he, 'active', "op('anim').module.beat_on(parent())")
print('build3: hecho')
