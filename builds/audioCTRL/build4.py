# audioCTRL — build4: suavizado de la salida (2.2.0)
# Ejecutar DENTRO del COMP después de build1 y build2 (Text DAT build4 → Run Script). Idempotente.
# Re-ejecutar build1 obliga a re-ejecutar build4 (build1 rehace las páginas y los Lag por banda).
#
#   bandsRaw (pico × Gain, sin tocar: lo leen Kick y el gate) → smooth (Script, numpy, con estado)
#          → shape (Min/Max/Int) → bandsOut
#   smooth, por banda:  Floor  → resta el fondo (en la escala 0..1 de la salida) y reescala
#                       Curve  → v ** Curve (< 1 levanta lo flojo, > 1 deja solo los picos)
#                       Hold   → mantiene el pico Hold s antes de caer
#                       Mode   → Lag: el Lag CHOP de antes (Attack al subir, Release al bajar)
#                                Adaptive: el tiempo depende de cuánto se aleja la señal de la salida:
#                                temblor pequeño → Smooth; golpe → Attack; caída grande → Release
#   Con Floor 0, Curve 1, Hold 0 y Mode Lag la salida es la de la 2.1 (mismo Lag: 90 % en el tiempo).
#   Sustituye a selB1..3 → lagB1..3 → mergeBands.

comp = me.parent()
VERSION = '2.2.0'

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
	o.viewer = True
	return o

def connect(dst, idx, src):
	ic = dst.inputConnectors[idx]
	if ic.connections and ic.connections[0].owner != src:
		ic.disconnect()
	if not ic.connections:
		ic.connect(src)

def page(name):
	for pg in comp.customPages:
		if pg.name == name:
			return pg
	return comp.appendCustomPage(name)

def num(pg, name, label, default, lo, hi, clamp=(False, False), cmin=None, cmax=None):
	# crea el par si falta (conserva el valor si ya existe) y pone rango, etiqueta y default
	p = getattr(comp.par, name, None)
	if p is None:
		p = pg.appendFloat(name, label=label)[0]
		p.val = default
	p.label = label
	p.normMin, p.normMax = lo, hi
	p.clampMin, p.clampMax = clamp
	if clamp[0]:
		p.min = lo if cmin is None else cmin
	if clamp[1]:
		p.max = hi if cmax is None else cmax
	p.default = default
	return p

def menu(pg, name, label, names, labels, default):
	p = getattr(comp.par, name, None)
	keep = p.eval() if p is not None else default
	if p is None:
		p = pg.appendMenu(name, label=label)[0]
	p.label = label
	p.menuNames, p.menuLabels = names, labels
	p.default = default
	p.val = keep if keep in names else default
	return p

# ---------------------------------------------------------------------------
# 1. Parámetros
# ---------------------------------------------------------------------------
sm = page('Smoothing')
order = []
for k in range(1, 4):
	m = menu(sm, 'Mode%d' % k, 'Band %d Smooth Mode' % k, ['lag', 'adaptive'], ['Lag (Attack / Release)', 'Adaptive'], 'lag')
	m.startSection = k > 1
	a = getattr(comp.par, 'Attack%d' % k)
	a.startSection = False
	a.label = 'Band %d Attack (s)' % k
	comp.par['Release%d' % k].label = 'Band %d Release (s)' % k
	num(sm, 'Hold%d' % k, 'Band %d Hold (s)' % k, 0.0, 0, 0.5, (True, False))
	s = num(sm, 'Smooth%d' % k, 'Band %d Adaptive Smooth (s)' % k, 0.25, 0, 1, (True, False))
	r = num(sm, 'Response%d' % k, 'Band %d Adaptive Response' % k, 1.0, 0, 5, (True, False))
	for p in (s, r):
		p.enableExpr = "me.par.Mode%d.eval() == 'adaptive'" % k
	order += ['Mode%d' % k, 'Attack%d' % k, 'Release%d' % k, 'Hold%d' % k, 'Smooth%d' % k, 'Response%d' % k]
sm.sort(*order)

op_ = page('Output')
order = []
for k in range(1, 4):
	num(op_, 'Floor%d' % k, 'Band %d Floor' % k, 0.0, 0, 0.5, (True, True), cmax=0.95)
	num(op_, 'Curve%d' % k, 'Band %d Curve' % k, 1.0, 0.25, 3, (True, True), cmin=0.1, cmax=5)
	order += ['B%dgain' % k, 'Floor%d' % k, 'Curve%d' % k, 'B%dmin' % k, 'B%dmax' % k, 'B%dint' % k]
op_.sort(*order)
for k in range(1, 4):
	comp.par['B%dgain' % k].startSection = k > 1
	comp.par['Floor%d' % k].startSection = False

p = comp.par.Version
p.readOnly = False
p.default = p.val = VERSION
p.readOnly = True
print('build4: parámetros OK')

# ---------------------------------------------------------------------------
# 2. Lógica
# ---------------------------------------------------------------------------
SMOOTH = '''# smooth: Floor, Curve, Hold y suavizado (Lag o Adaptive) por banda, una muestra por frame.
# Estado por ruta del COMP (no en storage). dt = frames reales desde el cook anterior (con frames
# perdidos el filtro avanza lo mismo que el Lag CHOP, que recibe una muestra por frame).
import math

_st = {}
NAMES = ('band1', 'band2', 'band3')

def _k(dt, t):
	# fracción que queda de la distancia tras dt con tiempo t: 90 % recorrido en t (como el Lag CHOP)
	return 0.0 if t <= 0 else 0.1 ** (dt / t)

def onCook(scriptOp):
	scriptOp.clear()
	src = scriptOp.inputs[0] if scriptOp.inputs else None
	comp = parent()
	st = _st.setdefault(comp.path, {})
	f = absTime.frame
	rate = float(project.cookRate) or 60.0
	n = f - st.get('frame', f - 1)
	n = 1 if n < 1 else (30 if n > 30 else n)
	st['frame'] = f
	dt = n / rate
	now = f / rate
	P = comp.par
	for i, name in enumerate(NAMES):
		k = i + 1
		x = 0.0
		if src is not None and src.chan(name) is not None:
			x = float(src[name].eval())
		x = max(0.0, x)
		fl = min(0.95, max(0.0, P['Floor%d' % k].eval()))
		if fl > 0:
			x = max(0.0, (x - fl) / (1.0 - fl))
		cv = P['Curve%d' % k].eval()
		if cv != 1.0 and x > 0:
			x = x ** max(0.05, cv)
		b = st.setdefault(name, {'y': x, 'hv': x, 'ht': now})
		hold = P['Hold%d' % k].eval()
		if hold > 0:                                    # pico mantenido Hold s, después sigue a x
			if x >= b['hv'] or now - b['ht'] >= hold:
				b['hv'], b['ht'] = x, now
			x = b['hv']
		else:
			b['hv'], b['ht'] = x, now
		y = b['y']
		att, rel = P['Attack%d' % k].eval(), P['Release%d' % k].eval()
		if P['Mode%d' % k].eval() == 'adaptive':
			xc = min(x, 1.0)                            # por encima de 1 la salida ya está saturada
			# cuánto se aleja la señal de la salida: poco (temblor) → Smooth; mucho (golpe) → Attack /
			# Release. Response 1: a 0,1 de distancia pesa un 22 % lo rápido, a 0,3 un 89 %.
			dev = abs(xc - y) * P['Response%d' % k].eval() * 5.0
			w = 1.0 - math.exp(-dev * dev)
			slow = P['Smooth%d' % k].eval()
			fast = att if xc > y else rel
			y = xc + (y - xc) * _k(dt, slow + (fast - slow) * w)
		else:
			y = x +(y - x) * _k(dt, att if x > y else rel)
			if abs(y - x) < 1e-4:                       # snap del Lag CHOP
				y = x
		b['y'] = y
		scriptOp.appendChan(name)[0] = y
	return
'''

for name in ('mergeBands', 'selB1', 'selB2', 'selB3', 'lagB1', 'lagB2', 'lagB3'):
	o = comp.op(name)
	if o is not None:
		o.destroy()
br = comp.op('bandsRaw')
smc = make(textDAT, 'smooth_callbacks', 1050, 100)
setpar(smc, 'language', 'python')
smc.text = SMOOTH
smo = make(scriptCHOP, 'smooth', 1050, -75)
connect(smo, 0, br)
setpar(smo, 'callbacks', 'smooth_callbacks')
for d in list(smo.docked):
	d.destroy()
connect(comp.op('shape'), 0, smo)

# Visor: agujas de nivel desde smooth (antes mergeBands)
vz = comp.op('viz')
for n in range(vz.seq.vec.numBlocks):
	if getattr(vz.par, 'vec%dname' % n).eval() == 'uLvl':
		for cn, b in zip('xyz', ('band1', 'band2', 'band3')):
			setexpr(vz, 'vec%dvalue%s' % (n, cn), "op('smooth')['%s']" % b)
smo.cook(force=True)
print('build4: hecho', smo.errors() or '')
