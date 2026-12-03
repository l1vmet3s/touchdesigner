# clipmixer — build2: resolución de salida + Fit
# Ejecutar DENTRO del COMP (Text DAT build2 → Run Script). Idempotente.
#
# Añade la página "Output":
#   Outres  (Menu)  Project / Custom
#   Outsize (Int×2) ancho/alto si Outres = Custom
#   Fit     (Menu)  modos del Fit TOP
# y mete fit_output entre moviePlayer y out1.
#
# "Resolución del proyecto" = tamaño del COMP que abre la ventana Perform
# (/perform → Window Operator, normalmente /project1). Es la única ruta absoluta
# del módulo y es deliberada: /perform existe en cualquier proyecto de TD.

comp = me.parent()

def setpar(o, name, val):
	p = getattr(o.par, name, None)
	if p is None:
		print('build2: AVISO, {} no tiene par {}'.format(o.path, name))
		return None
	p.val = val
	return p

def setexpr(o, name, expr):
	p = getattr(o.par, name, None)
	if p is None:
		print('build2: AVISO, {} no tiene par {}'.format(o.path, name))
		return
	p.expr = expr
	p.mode = ParMode.EXPRESSION

# --- 1. Página Output (se rehace entera) ------------------------------------
for pg in comp.customPages:
	if pg.name == 'Output':
		pg.destroy()
page = comp.appendCustomPage('Output')

p = page.appendMenu('Outres', label='Output Resolution')[0]
p.menuNames  = ['project', 'custom']
p.menuLabels = ['Project', 'Custom']
p.default = p.val = 'project'

t = page.appendInt('Outsize', label='Custom Size', size=2)
for sub, v in zip(t, (1920, 1080)):
	sub.default = sub.val = v
	sub.clampMin = True
	sub.min = sub.normMin = 1
	sub.normMax = 3840
	try:
		sub.enableExpr = "me.par.Outres == 'custom'"
	except Exception as e:
		print('build2: AVISO, enableExpr no disponible:', e)

p = page.appendMenu('Fit', label='Fit')[0]
p.menuNames  = ['fill', 'fithorz', 'fitvert', 'fitbest', 'fitoutside', 'nativeres']
p.menuLabels = ['Fill', 'Fit Horizontal', 'Fit Vertical', 'Fit Best', 'Fit Outside', 'Native Resolution']
p.default = p.val = 'fitbest'
print('build2: página Output OK')

# --- 2. Helper de resolución -------------------------------------------------
u = comp.op('outres') or comp.create(textDAT, 'outres')
u.par.language = 'python'
u.nodeX, u.nodeY = 400, 200
u.text = '''def project_size():
	# Tamaño del COMP que abre la ventana Perform; si no, 1280x720.
	win = op('/perform')
	c = win.par.winop.eval() if win is not None else None
	if c is not None and hasattr(c.par, 'w'):
		return int(c.par.w.eval()), int(c.par.h.eval())
	return 1280, 720

def size():
	p = parent()
	if p.par.Outres.eval() == 'custom':
		return int(p.par.Outsize1.eval()), int(p.par.Outsize2.eval())
	return project_size()
'''

# --- 3. Fit TOP entre moviePlayer y out1 -------------------------------------
m   = comp.op('moviePlayer')
out = comp.op('out1')
fit = comp.op('fit_output') or comp.create(fitTOP, 'fit_output')
fit.viewer = True
fit.nodeX = m.nodeX + 175
fit.nodeY = m.nodeY
if out.nodeX < fit.nodeX + 175:
	out.nodeX = fit.nodeX + 175
fit.inputConnectors[0].connect(m)
out.inputConnectors[0].connect(fit)

setpar(fit, 'outputresolution', 'custom')
setexpr(fit, 'resolutionw', "mod('outres').size()[0]")
setexpr(fit, 'resolutionh', "mod('outres').size()[1]")
setexpr(fit, 'fit', "parent().par.Fit.eval()")

print('build2: hecho ->', fit.width, 'x', fit.height)
