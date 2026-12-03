# mixer6MIX — build1: motor de mezcla de 6 canales (fase 1)
# Ejecutar DENTRO del COMP (Text DAT build1 → Run Script). Idempotente y conserva
# los valores del panel.
#
# Por canal k (1 ARRIBA … 6 abajo, como se lee en el panel):
#   in_k → fit_k (resolución de salida + Fit) ─┐
#   acc_{k-1} ───────────────────────────────┬┴→ comp_k (Composite, modo Modek)
#                                            └──→ cross_k (Cross: acc_{k-1} ↔ comp_k, cross = gain_k)
#   orden de composición: bg → canal 6 → … → canal 1; acc = cross del canal anterior
# gain_k = Opacityk (suavizada por Lag) × visible_k; Flash k = 100 %.
#   En CHOPs: null_opac × vis → max(flash) → null_gain (g1…g6, master). Los cortes secos (vis, flash, conn)
#   son Constant CHOPs con Python que TD solo reevalúa al cambiar un par o un cable; cross_* y master leen
#   null_gain con expresiones optimizadas: nada de Python por frame (v1.1.0).
# visible = Flash, o bien conectado y no Mute y (sin Solo activo o con Solo).
# Modo del canal = Global Mode si Override All, si no Mode k.
# Master: cross entre negro y la mezcla (Master suavizado; Blackout = 0).
# El fundido por Cross hace que la opacidad funcione con CUALQUIER modo (no solo Over).

comp = me.parent()
N = 6

MODES = ['add', 'atop', 'average', 'brightest', 'burncolor', 'burnlinear', 'chromadifference', 'color',
		 'darkercolor', 'difference', 'dimmest', 'divide', 'dodge', 'exclude', 'freeze', 'glow', 'hardlight',
		 'hardmix', 'heat', 'hue', 'inside', 'insideluminance', 'inverse', 'lightercolor',
		 'luminancedifference', 'maximum', 'minimum', 'multiply', 'negate', 'outside', 'outsideluminance',
		 'over', 'overlay', 'pinlight', 'reflect', 'screen', 'softlight', 'linearlight', 'stencilluminance',
		 'subtract', 'subtractive', 'under', 'vividlight', 'xor', 'yfilm', 'zfilm']
LABELS = ['Add', 'Atop', 'Average', 'Brightest', 'Burn Color', 'Burn Linear', 'Chroma Difference', 'Color',
		  'Darker Color', 'Difference', 'Dimmest', 'Divide', 'Dodge', 'Exclude', 'Freeze', 'Glow', 'Hard Light',
		  'Hard Mix', 'Heat', 'Hue', 'Inside', 'Inside Luminance', 'Inverse', 'Lighter Color',
		  'Luminance Difference', 'Maximum', 'Minimum', 'Multiply', 'Negate', 'Outside', 'Outside Luminance',
		  'Over', 'Overlay', 'Pinlight', 'Reflect', 'Screen', 'Soft Light', 'Linear Light', 'Stencil Luminance',
		  'Subtract', 'Subtractive', 'Under', 'Vivid Light', 'Xor', 'Y Film', 'Z Film']

def setpar(o, name, val):
	p = getattr(o.par, name, None)
	if p is None:
		print('build1: AVISO, {} no tiene par {}'.format(o.path, name))
		return None
	p.val = val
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

# --- conservar los valores del usuario al reconstruir páginas -----------------
def snapshot(pages):
	saved = {}
	for pg in comp.customPages:
		if pg.name in pages:
			for p in pg.pars:
				if p.readOnly or p.style == 'Pulse':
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
PAGES = ('Mixer', 'Master', 'Modes', 'Solo/Mute', 'Output')     # 'Solo/Mute' es de una versión anterior
saved = snapshot(PAGES)
for pg in list(comp.customPages):
	if pg.name in PAGES:
		pg.destroy()

def fader(page, name, label, default=1.0, hi=1.0):
	p = page.appendFloat(name, label=label)[0]
	p.default = p.val = default
	p.min = p.normMin = 0.0
	p.max = p.normMax = hi
	p.clampMin = True
	p.clampMax = hi == 1.0
	return p

# Mixer: una tira por canal (Opacity, Solo, Mute, Flash) en una sola página, para trabajar rápido.
pg = comp.appendCustomPage('Mixer')
for k in range(1, N + 1):
	fader(pg, 'Opacity%d' % k, '%d  Opacity' % k)
	for kind in ('Solo', 'Mute'):
		p = pg.appendToggle('%s%d' % (kind, k), label='%d  %s' % (k, kind))[0]
		p.default = p.val = False
	pg.appendMomentary('Flash%d' % k, label='%d  Flash' % k)   # al 100 % mientras se pulsa

pg = comp.appendCustomPage('Master')
fader(pg, 'Master', 'Master')
p = pg.appendToggle('Blackout', label='Blackout')[0]; p.default = p.val = False
fader(pg, 'Lag', 'Fader Lag (s)', 0.0, 2.0)       # suaviza faders; Solo/Mute/Flash/Blackout son cortes

pg = comp.appendCustomPage('Modes')
p = pg.appendToggle('Globalmode', label='Override All')[0]; p.default = p.val = False
p = pg.appendMenu('Globalop', label='Global Mode')[0]
p.menuNames, p.menuLabels = MODES, LABELS
p.default = p.val = 'over'
for k in range(1, N + 1):
	p = pg.appendMenu('Mode%d' % k, label='Mode %d' % k)[0]
	p.menuNames, p.menuLabels = MODES, LABELS
	p.default = p.val = 'over'
	try:
		p.enableExpr = 'not me.par.Globalmode'
	except Exception as e:
		print('build1: AVISO, enableExpr:', e)

pg = comp.appendCustomPage('Output')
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
p = pg.appendMenu('Fit', label='Fit Inputs')[0]
p.menuNames = ['fill', 'fithorz', 'fitvert', 'fitbest', 'fitoutside', 'nativeres']
p.menuLabels = ['Fill', 'Fit Horizontal', 'Fit Vertical', 'Fit Best', 'Fit Outside', 'Native Resolution']
p.default = p.val = 'fitbest'
for sub, v in zip(pg.appendRGBA('Background', label='Background'), (0, 0, 0, 1)):
	sub.default = sub.val = v
p = pg.appendMenu('Viewer', label='Node Viewer')[0]       # qué se ve en el propio nodo
p.menuNames, p.menuLabels = ['mix', 'multiview'], ['Mix', 'Multiview']
p.default = p.val = 'mix'

restore(saved)
print('build1: parámetros OK')

# ---------------------------------------------------------------------------
# 2. Lógica (visibilidad, ganancia, resolución)
# ---------------------------------------------------------------------------
LOGIC = '''# mixlogic: lo usan vis / flash / conn (cortes secos) y las expresiones de fit_*, comp_* y bg.
N = 6

def connected(comp, k):
	try:
		return len(comp.inputConnectors[k - 1].connections) > 0
	except Exception:
		return False

def flash(comp, k):
	return connected(comp, k) and bool(getattr(comp.par, 'Flash%d' % k).eval())

def visible(comp, k):
	# Flash gana a todo (Mute y Solo); si no, conectado, sin Mute y (sin Solos o con Solo).
	p = comp.par
	if flash(comp, k):
		return 1
	if not connected(comp, k) or getattr(p, 'Mute%d' % k).eval():
		return 0
	solos = [i for i in range(1, N + 1) if connected(comp, i) and getattr(p, 'Solo%d' % i).eval()]
	return 0 if (solos and k not in solos) else 1

def gain(comp, k):
	# Ganancia efectiva: la calcula la red de CHOPs (null_gain); aquí solo se lee (compatibilidad).
	return float(op('null_gain')['g%d' % k])

def master(comp):
	return float(op('null_gain')['master'])

def mode(comp, k):
	if comp.par.Globalmode.eval():
		return comp.par.Globalop.eval()
	return getattr(comp.par, 'Mode%d' % k).eval()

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
'''
lg = make(textDAT, 'mixlogic', 0, 320)
lg.par.language = 'python'
lg.text = LOGIC

# ---------------------------------------------------------------------------
# 3. Red
# ---------------------------------------------------------------------------
bg = make(constantTOP, 'bg', 400, 160)
setpar(bg, 'outputresolution', 'custom')
setexpr(bg, 'resolutionw', "mod('mixlogic').size(parent())[0]")
setexpr(bg, 'resolutionh', "mod('mixlogic').size(parent())[1]")
for ch, src in zip(('colorr', 'colorg', 'colorb', 'alpha'), ('Backgroundr', 'Backgroundg', 'Backgroundb', 'Backgrounda')):
	setexpr(bg, ch, 'parent().par.%s' % src)
setpar(bg, 'multrgbbyalpha', True)        # premultiplicado

# Faders → Lag (suavizado) → null_opac: o1..o6, master
oc = make(constantCHOP, 'opac', 200, 320)
oc.seq.const.numBlocks = N + 1
for i in range(N):
	setpar(oc, 'const%dname' % i, 'o%d' % (i + 1))
	setexpr(oc, 'const%dvalue' % i, 'parent().par.Opacity%d' % (i + 1))
setpar(oc, 'const%dname' % N, 'master')
setexpr(oc, 'const%dvalue' % N, 'parent().par.Master')
lg2 = make(lagCHOP, 'lag_opac', 400, 320)
lg2.inputConnectors[0].connect(oc)
setpar(lg2, 'lagunit', 'seconds')
setexpr(lg2, 'lag1', 'parent().par.Lag')
setexpr(lg2, 'lag2', 'parent().par.Lag')
# Con Lag = 0 no se cocina el Lag CHOP (sw_lag coge opac): null_opac solo cambia al mover un fader.
sw = make(switchCHOP, 'sw_lag', 600, 320)
sw.inputConnectors[0].connect(oc)
sw.inputConnectors[1].connect(lg2)
setexpr(sw, 'index', 'parent().par.Lag > 0')
no = make(nullCHOP, 'null_opac', 800, 320)
no.inputConnectors[0].connect(sw)

# Ganancia = max(opacidad × visible, flash). Cortes secos en Constant CHOPs (Python solo al cambiar un par
# o un cable); el producto y el máximo, en Math CHOPs.
def consts(name, x, y, chans):
	c = make(constantCHOP, name, x, y)
	c.seq.const.numBlocks = len(chans)
	for i, (cn, ex) in enumerate(chans):
		setpar(c, 'const%dname' % i, cn)
		setexpr(c, 'const%dvalue' % i, ex)
	return c

ML = "mod('mixlogic')"
vis = consts('vis', 800, 160, [('v%d' % k, 'float(%s.visible(parent(), %d))' % (ML, k)) for k in range(1, N + 1)]
			 + [('master', '0.0 if parent().par.Blackout else 1.0')])
fl = consts('flash', 1000, 160, [('f%d' % k, 'float(%s.flash(parent(), %d))' % (ML, k)) for k in range(1, N + 1)]
			+ [('master', '0.0')])
consts('conn', 1200, 160, [('c%d' % k, 'float(%s.connected(parent(), %d))' % (ML, k)) for k in range(1, N + 1)])
mvis = make(mathCHOP, 'math_vis', 1000, 320)
mvis.inputConnectors[0].connect(no)
mvis.inputConnectors[1].connect(vis)
setpar(mvis, 'chopop', 'mul')
setpar(mvis, 'match', 'index')
mfl = make(mathCHOP, 'math_flash', 1200, 320)
mfl.inputConnectors[0].connect(mvis)
mfl.inputConnectors[1].connect(fl)
setpar(mfl, 'chopop', 'max')
setpar(mfl, 'match', 'index')
setpar(mfl, 'commonrenamefrom', 'o*')
setpar(mfl, 'commonrenameto', 'g*')
ng = make(nullCHOP, 'null_gain', 1400, 320)
ng.inputConnectors[0].connect(mfl)

# Apilado: el 6 se compone primero (abajo) y el 1 el último (arriba), como se lee en el panel.
acc = bg
for k in range(N, 0, -1):
	y = -k * 160
	i = make(inTOP, 'in%d' % k, 0, y)
	f = make(fitTOP, 'fit%d' % k, 200, y)
	f.inputConnectors[0].connect(i)
	setpar(f, 'outputresolution', 'custom')
	setexpr(f, 'resolutionw', "mod('mixlogic').size(parent())[0]")
	setexpr(f, 'resolutionh', "mod('mixlogic').size(parent())[1]")
	setexpr(f, 'fit', 'parent().par.Fit.eval()')
	for ch in 'rgba':
		setpar(f, 'bgcolor' + ch, 0)

	c = make(compositeTOP, 'comp%d' % k, 400, y)
	c.inputConnectors[0].connect(f)            # input 0 = capa (delante)
	c.inputConnectors[1].connect(acc)          # input 1 = lo acumulado (detrás)
	setexpr(c, 'operand', "mod('mixlogic').mode(parent(), %d)" % k)
	setpar(c, 'size', 'input2')

	x = make(crossTOP, 'cross%d' % k, 600, y)
	x.inputConnectors[0].connect(acc)
	x.inputConnectors[1].connect(c)
	setexpr(x, 'cross', "op('null_gain')['g%d']" % k)
	setpar(x, 'size', 'input1')
	acc = x

# Master: fundido hacia negro opaco; Blackout = corte a negro.
nm = make(nullTOP, 'null_mix', 800, -N * 160)
nm.inputConnectors[0].connect(acc)
blk = make(constantTOP, 'black', 800, -N * 160 - 160)
setpar(blk, 'outputresolution', 'custom')
setexpr(blk, 'resolutionw', "mod('mixlogic').size(parent())[0]")
setexpr(blk, 'resolutionh', "mod('mixlogic').size(parent())[1]")
for ch, v in (('colorr', 0), ('colorg', 0), ('colorb', 0), ('alpha', 1)):
	setpar(blk, ch, v)
mx = make(crossTOP, 'master', 1000, -N * 160)
mx.inputConnectors[0].connect(blk)
mx.inputConnectors[1].connect(nm)
setexpr(mx, 'cross', "op('null_gain')['master']")
setpar(mx, 'size', 'input2')

for old in ('null_out',):                     # versión anterior: null_out tras la cadena
	o_ = comp.op(old)
	if o_ is not None and o_.inputs and o_.inputs[0].name != 'master':
		o_.destroy()
nl = make(nullTOP, 'null_out', 1200, -N * 160)
nl.inputConnectors[0].connect(mx)
o = make(outTOP, 'out1', 1400, -N * 160)
o.inputConnectors[0].connect(nl)
o.par.label = 'Mix'
# Visor del nodo: Mix u out2 (Multiview, lo crea build2; si aún no existe, Mix).
comp.par.opviewer.expr = "'./out2' if (me.par.Viewer.eval() == 'multiview' and me.op('out2')) else './out1'"
comp.par.opviewer.mode = ParMode.EXPRESSION
print('build1: hecho')
