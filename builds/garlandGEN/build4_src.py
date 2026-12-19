# garlandGEN — build4: modos de trazado para imágenes complejas (fase 4). Ejecutar DENTRO del COMP tras build3. Idempotente.
#
#   Mode: Silhouette, Edges, Centerline (línea central), Levels (curvas de nivel del brillo), Concentric (anillos hacia dentro)

comp = me.parent()
VERSION = '0.4.0'

ENGINE = r'''__ENGINE__'''
CTL = r'''__CTL__'''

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

def setexpr(o, name, expr):
	p = getattr(o.par, name, None)
	if p is None:
		print('build4: AVISO, {} no tiene par {}'.format(o.path, name))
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
MODES = [('silhouette', 'Silhouette'), ('edges', 'Edges'), ('centerline', 'Centerline'), ('levels', 'Levels'), ('concentric', 'Concentric')]
pg = page('Trace')
menu(pg, 'Mode', 'Mode', [m[0] for m in MODES], [m[1] for m in MODES], 'silhouette')
num(pg, 'i', 'Levels', 'Levels', 4, 2, 8, (True, True))
num(pg, 'i', 'Rings', 'Rings', 4, 1, 12, (True, True))
num(pg, 'f', 'Ringstep', 'Ring Step (px)', 20.0, 3.0, 120.0, (True, False))
try:
	pg.sort(*[n for n in ('Mode', 'Source', 'Threshold', 'Invert', 'Blur', 'Levels', 'Rings', 'Ringstep') if getattr(comp.par, n, None) is not None])
except Exception as e:
	print('build4: AVISO, no pude ordenar Trace:', e)
comp.par.Threshold.enableExpr = "me.par.Mode != 'edges' and me.par.Mode != 'levels'"
comp.par.Levels.enableExpr = "me.par.Mode == 'levels'"
comp.par.Rings.enableExpr = "me.par.Mode == 'concentric'"
comp.par.Ringstep.enableExpr = "me.par.Mode == 'concentric'"
comp.par.Edgelow.enableExpr = "me.par.Mode == 'edges'"
comp.par.Edgehigh.enableExpr = "me.par.Mode == 'edges'"
comp.par.Version.readOnly = False
comp.par.Version.val = VERSION
comp.par.Version.readOnly = True
print('build4: parámetros OK')

# ---------------------------------------------------------------------------------------------------------------
# 2. Motor y control
# ---------------------------------------------------------------------------------------------------------------
if comp.op('engine') is None or comp.op('ctl') is None:
	raise Exception('build4: ejecuta antes build1')
comp.op('engine').text = ENGINE
comp.op('ctl').text = CTL
mod = comp.op('ctl').module
mod.STATE.update(res=None, tex=None, tried=False)
try:
	mod.retrace(comp)
except Exception as e:
	print('build4: AVISO, primer trazado:', e)
print('build4: hecho')
