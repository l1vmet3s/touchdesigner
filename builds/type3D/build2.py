# type3D — build2: movimiento (fase 2). Se ejecuta DENTRO del COMP, después de build1. Idempotente.
#   Motion: Animate, Travel U (copias del texto por beat), Travel V (filas por beat), Alternate Rows, Row Variation, Spin X / Y / Z (grados por beat)
#   Tempo : Sync Timeline / Manual / Free, Bpm, Resync
#   Los fases se integran en Speed CHOPs (sin saltos al cambiar la velocidad) y las leen los uniforms de surf_mat.

comp = me.parent()
P = 'parent().par.'

def setpar(o, name, val):
	p = getattr(o.par, name, None)
	if p is None:
		print('build2: AVISO, {} no tiene par {}'.format(o.path, name))
		return None
	try:
		p.val = val
	except Exception as e:
		print('build2: AVISO, {}.{} = {!r}: {}'.format(o.path, name, val, e))
	return p

def setexpr(o, name, expr):
	p = getattr(o.par, name, None)
	if p is None:
		print('build2: AVISO, {} no tiene par {}'.format(o.path, name))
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
PAGES = ('Motion', 'Tempo')
saved = {}
for pg in comp.customPages:
	if pg.name in PAGES:
		for p in pg.pars:
			if not p.readOnly and p.style not in ('Pulse', 'Momentary'):
				saved[p.name] = (p.mode, p.expr, p.val)
		pg.destroy()

FREE = (False, False)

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

pg = comp.appendCustomPage('Motion')
p = pg.appendToggle('Animate', label='Animate')[0]
p.default = p.val = True
num(pg, 'Travelu', 'Travel Along (copies / beat)', 0.25, -2.0, 2.0, FREE)
num(pg, 'Travelv', 'Travel Across (rows / beat)', 0.0, -2.0, 2.0, FREE)
p = pg.appendToggle('Alternate', label='Alternate Rows (opposite ways)')[0]
p.default = p.val = False
num(pg, 'Rowvary', 'Row Speed Variation', 0.0, 0.0, 1.0, (True, True))
num(pg, 'Spinx', 'Spin X (deg / beat)', 0.0, -90.0, 90.0, FREE)
num(pg, 'Spiny', 'Spin Y (deg / beat)', 0.0, -90.0, 90.0, FREE)
num(pg, 'Spinz', 'Spin Z (deg / beat)', 0.0, -90.0, 90.0, FREE)
comp.par.Rowvary.enableExpr = 'abs(me.par.Travelu) > 0'

pg = comp.appendCustomPage('Tempo')
p = pg.appendMenu('Sync', label='Tempo Sync')[0]
p.menuNames = ['timeline', 'manual', 'free']
p.menuLabels = ['Timeline Tempo', 'Manual BPM', 'Free (1 beat = 1 s)']
p.default = p.val = 'timeline'
num(pg, 'Bpm', 'Manual BPM', 124.0, 40.0, 200.0)
pg.appendPulse('Resync', label='Resync (phase = 0)')
comp.par.Bpm.enableExpr = "me.par.Sync == 'manual'"

for name, (mode, expr, val) in saved.items():
	p = getattr(comp.par, name, None)
	if p is None:
		continue
	try:
		if mode == ParMode.EXPRESSION:
			p.expr = expr
			p.mode = mode
		elif p.isMenu:
			p.val = str(val)
		else:
			p.val = val
	except Exception as e:
		print('build2 restore:', name, e)

# ---------------------------------------------------------------------------
# 2. util: tempo y lectura de las fases
# ---------------------------------------------------------------------------
MARK = '# ---- build2: movimiento ----'
UT = comp.op('util')
if MARK in UT.text:
	UT.text = UT.text[:UT.text.index(MARK)]
UT.text = UT.text.rstrip() + '\n\n\n' + MARK + '''
def bps(comp):
	"""Beats por segundo: tempo del proyecto, manual o libre; 0 con Animate Off."""
	p = comp.par
	if not p.Animate.eval():
		return 0.0
	mode = p.Sync.eval()
	if mode == 'manual':
		return max(p.Bpm.eval(), 1.0) / 60.0
	if mode == 'free':
		return 1.0
	try:
		return float(op('/local/time').par.tempo.eval()) / 60.0
	except Exception:
		return 2.0


def row_mix(comp):
	"""Interruptor de filas alternas y variación (se pasan juntos al shader)."""
	return (1.0 if comp.par.Alternate.eval() else 0.0, float(comp.par.Rowvary.eval()))


def resync(comp):
	for n in ('sp_move', 'sp_spin'):
		o = comp.op(n)
		if o is not None:
			o.par.resetpulse.pulse()
'''

# ---------------------------------------------------------------------------
# 3. Relojes: Speed CHOPs que integran (sin saltos al cambiar de velocidad)
# ---------------------------------------------------------------------------
U = "op('util').module."
cm = make(constantCHOP, 'move_rate', -775, 1300)
setpar(cm, 'const0name', 'tu')
setexpr(cm, 'const0value', P + 'Travelu * ' + U + 'bps(parent())')
setpar(cm, 'const1name', 'tv')
setexpr(cm, 'const1value', P + 'Travelv * ' + U + 'bps(parent())')
sm_ = make(speedCHOP, 'sp_move', -600, 1300)
sm_.inputConnectors[0].connect(cm)
setpar(sm_, 'limittype', 'loop')       # 12 = múltiplo de 1, 2, 3 (filas) y de los cuartos de la variación por fila
setpar(sm_, 'min', 0)
setpar(sm_, 'max', 12)
nm = make(nullCHOP, 'null_move', -425, 1300)
nm.inputConnectors[0].connect(sm_)
setpar(nm, 'cooktype', 'always')

cs = make(constantCHOP, 'spin_rate', -775, 1450)
for i, a in enumerate('xyz'):
	setpar(cs, 'const%dname' % i, 's' + a)
	setexpr(cs, 'const%dvalue' % i, '%sSpin%s * %sbps(parent())' % (P, a, U))
ss = make(speedCHOP, 'sp_spin', -600, 1450)
ss.inputConnectors[0].connect(cs)
setpar(ss, 'limittype', 'loop')        # 4 vueltas: el giro envuelve sin saltar
setpar(ss, 'min', 0)
setpar(ss, 'max', 1440)
ns = make(nullCHOP, 'null_spin', -425, 1450)
ns.inputConnectors[0].connect(ss)
setpar(ns, 'cooktype', 'always')

PEX = '''# pexec2: Resync
def onValueChange(par, prev):
	return

def onValuesChanged(changes):
	return

def onPulse(par):
	if par.name == 'Resync':
		mod('util').resync(me.parent())
	return

def onExpressionChange(par, val, prev):
	return

def onExportChange(par, val, prev):
	return

def onEnableChange(par, val, prev):
	return

def onModeChange(par, val, prev):
	return
'''
pe = make(parameterexecuteDAT, 'pexec_resync', 1100, 450)
setpar(pe, 'op', '..')
setpar(pe, 'pars', 'Resync')
setpar(pe, 'valuechange', False)
setpar(pe, 'onpulse', True)
setpar(pe, 'custom', True)
setpar(pe, 'builtin', False)
pe.text = PEX

# ---------------------------------------------------------------------------
# 4. Shader: Travel U / V, filas alternas y variación (parche sobre el pixel shader de build1)
# ---------------------------------------------------------------------------
px = comp.op('surf_mat_pixel')
s = px.text
if 'uMove' not in s:
	def sub(old, new):
		global s
		if old not in s:
			print('build2: AVISO, no encuentro en el shader: ' + old[:50])
		s = s.replace(old, new)
	sub('uniform vec4 uLight;\n', 'uniform vec4 uLight;\nuniform vec4 uMove;    // x = fase a lo largo (copias), y = fase a través (filas), z = filas alternas, w = variación por fila\n')
	sub('float r = (q.y + 0.5 * L.y) / pe;', 'float r = (q.y + 0.5 * L.y) / pe + uMove.y;')
	sub('	float xp;\n	if (rot || fillm == 0) xp = x / Pw;',
	    '	float xp;\n	float xp0;\n	if (rot || fillm == 0) xp = x / Pw;')
	sub('	float tv = (fv - 0.5) / gs + 0.5;',
	    '''	xp0 = xp;                                                            // derivadas sin la fase (salta entre filas)
	float rh = fract(sin(row * 12.9898 + 4.1414) * 43758.5453);
	float kr = floor(mix(1.0, 2.0 * rh - 1.0, uMove.w) * 4.0 + 0.5) / 4.0;   // cuartos: la vuelta de 12 copias no salta
	float dir = uMove.z > 0.5 ? (mod(row, 2.0) < 1.0 ? 1.0 : -1.0) : 1.0;
	xp += dir * kr * uMove.x;
	float tv = (fv - 0.5) / gs + 0.5;''')
	sub('vec2 gx = vec2(dFdx(xp) * m.y, dFdx(r) / (gs * fn));', 'vec2 gx = vec2(dFdx(xp0) * m.y, dFdx(r) / (gs * fn));')
	sub('vec2 gy = vec2(dFdy(xp) * m.y, dFdy(r) / (gs * fn));', 'vec2 gy = vec2(dFdy(xp0) * m.y, dFdy(r) / (gs * fn));')
	px.text = s

sm = comp.op('surf_mat')
names = {}
for i in range(sm.seq.vec.numBlocks):
	names[sm.par['vec%dname' % i].eval()] = i
if 'uMove' not in names:
	sm.seq.vec.numBlocks += 1
	i = sm.seq.vec.numBlocks - 1
	names['uMove'] = i
	setpar(sm, 'vec%dname' % i, 'uMove')
i = names['uMove']
setexpr(sm, 'vec%dvaluex' % i, "op('null_move')['tu']")
setexpr(sm, 'vec%dvaluey' % i, "op('null_move')['tv']")
setexpr(sm, 'vec%dvaluez' % i, U + 'row_mix(parent())[0]')
setexpr(sm, 'vec%dvaluew' % i, U + 'row_mix(parent())[1]')
# Spin: se suma al giro del objeto
j = names['uXf']
for k, a in enumerate('xyz'):
	setexpr(sm, 'vec%dvalue%s' % (j, a), "math.radians(%sRot%s.eval() + op('null_spin')['s%s'])" % (P, a, a))

try:
	comp.sortCustomPages('Shape', 'Text', 'Faces', 'Look', 'Motion', 'Tempo', 'Camera', 'Output')
except Exception as e:
	print('build2: AVISO sortCustomPages', e)
print('build2: hecho')
