# neonGEN — build4: animación y golpes (fase 4). Ejecutar DENTRO del COMP tras build3. Idempotente.
#
#   clk_rate → clk_speed (Free) · clk_lib (Beat, reloj común ÷ Every) · clk_zero → clk_src → null_clk
#   sec_speed → null_sec · hit_data (nº y hora del golpe) · hit_exec (golpes a beat)
#   El nivel de cada tubo se calcula en tube_vertex; apagado queda el vidrio (glass_geo, en render_hw).

comp = me.parent()
VERSION = '0.4.0'

CTL = r'''__CTL__'''
ANIM = r'''__ANIM__'''
LIBCLOCK = r'''__LIBCLOCK__'''
PEXEC = r'''__PEXEC__'''
TUBE_V = r'''__TUBE_V__'''
TUBE_P = r'''__TUBE_P__'''
GLASS_P = r'''__GLASS_P__'''

MODES = [('steady', 'Steady'), ('ignite', 'Ignite'), ('chase', 'Chase'), ('alternate', 'Alternate'), ('blink', 'Blink'),
		 ('drawon', 'Draw On'), ('breathe', 'Breathe')]
HITS = [('off', 'Off'), ('flash', 'Flash'), ('blackout', 'Blackout'), ('step', 'Step'), ('random', 'Random Off'),
		('reignite', 'Reignite')]
EVERY = [('0.25', '1/4'), ('0.5', '1/2'), ('1', '1'), ('2', '2'), ('4', '4'), ('8', '8'), ('16', '16')]

def setpar(o, name, val):
	p = getattr(o.par, name, None)
	if p is None:
		print('build4: AVISO, {} no tiene par {}'.format(o.path, name))
		return
	try:
		p.val = val
	except Exception as e:
		print('build4: AVISO, {}.{} = {!r}: {}'.format(o.path, name, val, e))

def setexpr(o, name, expr):
	p = getattr(o.par, name, None)
	if p is None:
		print('build4: AVISO, {} no tiene par {}'.format(o.path, name))
		return
	p.expr = expr
	p.mode = ParMode.EXPRESSION

def make(optype, name, x, y, parent=None):
	par = parent or comp
	o = par.op(name)
	if o is not None and o.OPType != optype.__name__:
		o.destroy()
		o = None
	if o is None:
		o = par.create(optype, name)
	o.nodeX, o.nodeY = x, y
	return o

def connect(dst, idx, src):
	ic = dst.inputConnectors[idx]
	if ic.connections and ic.connections[0].owner != src:
		ic.disconnect()
	if not ic.connections:
		ic.connect(src)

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
	p.default = default
	p.min = p.normMin = lo
	p.max = p.normMax = hi
	p.clampMin, p.clampMax = clamp
	if new:
		p.val = default
	return p

def menu(pg, name, label, items, default):
	p, new = _get(name, lambda: pg.appendMenu(name, label=label))
	p.menuNames = [i[0] for i in items]
	p.menuLabels = [i[1] for i in items]
	p.default = default
	if new:
		p.val = default
	return p

def toggle(pg, name, label, default):
	p, new = _get(name, lambda: pg.appendToggle(name, label=label))
	p.default = default
	if new:
		p.val = default
	return p

def code(name, txt, x, y, lang='python'):
	d = make(textDAT, name, x, y)
	d.par.language = lang
	d.text = txt
	return d

def rgb(pg, name, label, vals):
	p0 = getattr(comp.par, name + 'r', None)
	ps = pg.appendRGB(name, label=label) if p0 is None else list(p0.tuplet)
	for p, v in zip(ps, vals):
		p.default = v
		if p0 is None:
			p.val = v

pg = page('Animate')
menu(pg, 'Anim', 'Animation', MODES, 'steady')
menu(pg, 'Unit', 'Unit', [('letter', 'Letter / Shape'), ('tube', 'Tube')], 'letter')
menu(pg, 'Sync', 'Sync', [('free', 'Free (seconds)'), ('beat', 'Beat (common clock)')], 'free')
num(pg, 'f', 'Speed', 'Speed (cycles/s)', 0.25, 0.0, 4.0, (True, False))
menu(pg, 'Every', 'Every (beats)', EVERY, '4')
toggle(pg, 'Reverse', 'Reverse', False)
num(pg, 'f', 'Ontime', 'On Time', 0.5, 0.02, 1.0, (True, True))
num(pg, 'i', 'Steps', 'Alternate Positions', 2, 2, 4, (True, True))
num(pg, 'f', 'Softness', 'Softness', 0.1, 0.0, 1.0, (True, True))
_get('Resync', lambda: pg.appendPulse('Resync', label='Resync'))
num(pg, 'f', 'Buzz', 'Buzz', 0.0, 0.0, 1.0, (True, True))
num(pg, 'f', 'Flicker', 'Flicker', 0.0, 0.0, 1.0, (True, True))
num(pg, 'f', 'Broken', 'Broken Tubes', 0.0, 0.0, 1.0, (True, True))
num(pg, 'f', 'Unlit', 'Unlit Glass', 0.8, 0.0, 1.0, (True, True))
comp.par.Speed.enableExpr = "me.par.Sync == 'free'"
comp.par.Every.enableExpr = "me.par.Sync == 'beat'"
comp.par.Ontime.enableExpr = "me.par.Anim in ('chase', 'blink')"
comp.par.Steps.enableExpr = "me.par.Anim == 'alternate'"

pg = page('Hits')
menu(pg, 'Hittrigger', 'Hit Trigger', [('manual', 'Manual (Hit button)'), ('beat', 'Beat')], 'manual')
menu(pg, 'Hitevery', 'Hit Every (beats)', EVERY, '1')
menu(pg, 'Hitaction', 'Hit Action', HITS, 'flash')
num(pg, 'f', 'Hitdecay', 'Hit Decay (s)', 0.4, 0.02, 3.0, (True, False))
_get('Hit', lambda: pg.appendPulse('Hit', label='Hit'))
comp.par.Hitevery.enableExpr = "me.par.Hittrigger != 'manual'"
comp.sortCustomPages('Trace', 'Circuit', 'Tubes', 'Mount', 'Color', 'Glow', 'Wall', 'Animate', 'Hits', 'Preview', 'About')
comp.par.Version.readOnly = False
comp.par.Version.val = comp.par.Version.default = VERSION
comp.par.Version.readOnly = True

code('ctl', CTL, 175, 400)
code('anim', ANIM, 175, 650)
code('libclock', LIBCLOCK, 350, 650)
code('tube_vertex', TUBE_V, 525, 500, 'glsl')
code('tube_pixel', TUBE_P, 700, 500, 'glsl')
code('glass_pixel', GLASS_P, 1400, 500, 'glsl')
comp.op('pexec').text = PEXEC

P = 'parent().par.'
A = "op('anim').module."

def wire(dst, i, src):
	if len(dst.inputConnectors) <= i or not dst.inputConnectors[i].connections:
		src.outputConnectors[0].connect(dst)

cr = make(constantCHOP, 'clk_rate', 0, 800)
setpar(cr, 'const0name', 't')
setexpr(cr, 'const0value', P + "Speed.eval() * " + A + "sign(parent()) if " + A + "running(parent()) else 0")
cs = make(speedCHOP, 'clk_speed', 175, 800)
wire(cs, 0, cr)
cl = make(constantCHOP, 'clk_lib', 175, 950)
setpar(cl, 'const0name', 't')
setexpr(cl, 'const0value', "op('libclock').module.held(parent(), " + A + "running(parent())) / float(parent().par.Every.eval()) * " + A + "sign(parent())")
c0 = make(constantCHOP, 'clk_zero', 175, 1100)
setpar(c0, 'const0name', 't')
setpar(c0, 'const0value', 0)
sw = make(switchCHOP, 'clk_src', 350, 950)
for i, src in enumerate((cs, cl, c0)):
	wire(sw, i, src)
setexpr(sw, 'index', "2 if parent().par.Anim.eval() == 'steady' else (1 if parent().par.Sync.eval() == 'beat' else 0)")
nc = make(nullCHOP, 'null_clk', 525, 950)
wire(nc, 0, sw)

sr = make(constantCHOP, 'sec_rate', 0, 1250)
setpar(sr, 'const0name', 's')
setpar(sr, 'const0value', 1)
ss = make(speedCHOP, 'sec_speed', 175, 1250)
wire(ss, 0, sr)
ns = make(nullCHOP, 'null_sec', 350, 1250)
wire(ns, 0, ss)

hd = make(constantCHOP, 'hit_data', 525, 1250)
setpar(hd, 'const0name', 'count')
setpar(hd, 'const1name', 't0')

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
setexpr(he, 'active', A + 'beat_on(parent())')

def idx(par, table):
	return '{!r}.index({}{}.eval())'.format([t[0] for t in table], P, par)

tm = comp.op('tube_mat')

def uni(m, uname, exprs):
	names = [getattr(m.par, 'vec%dname' % i).eval() for i in range(m.seq.vec.numBlocks)]
	i = names.index(uname) if uname in names else m.seq.vec.numBlocks
	if uname not in names:
		m.seq.vec.numBlocks = i + 1
	setpar(m, 'vec%dname' % i, uname)
	for cn, e in zip('xyzw', exprs):
		setexpr(m, 'vec%dvalue%s' % (i, cn), e)

uni(tm, 'uAn1', (idx('Anim', MODES), "float(op('null_clk')['t']) if " + A + "running(parent()) else 0", "int(" + P + "Unit == 'tube')", P + 'Ontime'))
uni(tm, 'uAn2', (P + 'Softness', P + 'Steps', "float(op('null_sec')['s']) if " + A + "need_sec(parent()) else 0", P + 'Seed'))
uni(tm, 'uLife', (P + 'Buzz', P + 'Broken', P + 'Flicker', "float(op('n_data')['ngroups'])"))
uni(tm, 'uHit', (idx('Hitaction', HITS), "float(op('hit_data')['count'])", "float(op('hit_data')['t0'])", P + 'Hitdecay'))
uni(tm, 'uN', ("float(op('n_data')['ntubes'])",))

# el vidrio apagado: los mismos tramos, mezcla over, dentro del render de herrajes (bajo los tubos, fuera del halo)
gm = make(glslMAT, 'glass_mat', 700, -600)
for d in list(gm.docked):
	d.destroy()
for n_, v_ in (('vdat', 'tube_vertex'), ('pdat', 'glass_pixel'), ('blending', True), ('srcblend', 'one'), ('destblend', 'omsa'),
			   ('depthtest', False), ('depthwriting', False), ('cullface', 'neither')):
	setpar(gm, n_, v_)
gm.seq.sampler.numBlocks = 1
setpar(gm, 'sampler0name', 'sTube')
setpar(gm, 'sampler0top', 'tube_data')
setpar(gm, 'sampler0filter', 'nearest')
# uniforms del vertex: iguales que en tube_mat salvo el nivel, que aquí no se usa (así el vidrio no cocina por frame)
for uname in ('uRes', 'uTube', 'uPal', 'uC0', 'uC1', 'uC2', 'uC3', 'uDouble'):
	names = [getattr(tm.par, 'vec%dname' % i).eval() for i in range(tm.seq.vec.numBlocks)]
	i = names.index(uname)
	ex = []
	for cn in 'xyzw':
		p = getattr(tm.par, 'vec%dvalue%s' % (i, cn))
		ex.append(p.expr if p.mode == ParMode.EXPRESSION else repr(p.eval()))
	uni(gm, uname, ex)
uni(gm, 'uGlass', (P + 'Unlit',))
for uname in ('uAn1', 'uAn2', 'uLife', 'uHit', 'uN'):           # declarados en el vertex: a 0 (nivel 1, sin usar)
	uni(gm, uname, ('0', '0', '0', '0'))

g = make(geometryCOMP, 'glass_geo', 1050, -600)
for o in list(g.children):
	if o.name != 'quad':
		o.destroy()
q = make(rectangleSOP, 'quad', 0, 0, parent=g)
setpar(q, 'sizex', 1.0)
setpar(q, 'sizey', 1.0)
q.render = q.display = True
setpar(g, 'material', 'glass_mat')
setpar(g, 'instancing', True)
setpar(g, 'instancecountmode', 'manual')
setexpr(g, 'numinstances', "max(int(op('n_data')['npts']) - 1, 1)")
setpar(g, 'drawpriority', 0)
setpar(comp.op('hw_geo'), 'drawpriority', 1)             # el número más alto se dibuja antes
setpar(comp.op('render_hw'), 'geometry', 'hw_geo glass_geo')

mod = comp.op('ctl').module
mod.STATE.update(res=None, tex=None, hw=None, tried=False)
mod.retrace(comp)
print('build4: hecho')
