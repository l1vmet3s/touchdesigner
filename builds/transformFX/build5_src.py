# transformFX — build5 (1.1): Repeat Path (formas), zona visible animable y página Coverage. Hasta 128 copias.
# Ejecutar DENTRO del COMP después de build1 → build2 → build3 (sobre una 1.0 basta con este). Idempotente; conserva
# el panel. Re-ejecutar build1, build2 o build3 obliga a re-ejecutar este. build5.py = build5_src.py + transform.glsl
# (assemble5.py).
#
#   path_in → path_pts (256 puntos a distancias iguales) → uPath ;  perm_in → perm_pts → uPerm (Coverage al azar)

comp = me.parent()
VERSION = '1.1.0'

def setpar(o, name, val):
	p = getattr(o.par, name, None)
	if p is None:
		print('build5: AVISO, {} no tiene par {}'.format(o.path, name))
		return None
	try:
		p.val = val
	except Exception as e:
		print('build5: AVISO, {}.{} = {!r}: {}'.format(o.path, name, val, e))
	return p

def setexpr(o, name, expr):
	p = getattr(o.par, name, None)
	if p is None:
		print('build5: AVISO, {} no tiene par {}'.format(o.path, name))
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

g = comp.op('transform')
util = comp.op('util')
choreo = comp.op('choreo')
if g is None or util is None or choreo is None or 'def phase(comp)' not in util.text:
	raise Exception('build5: ejecuta antes build1, build2 y build3')

# ---------------------------------------------------------------------------
# 1. Parámetros (se añaden; nada se destruye)
# ---------------------------------------------------------------------------
def page(name):
	for pg in comp.customPages:
		if pg.name == name:
			return pg
	return comp.appendCustomPage(name)

def add(pg, kind, name, label, default, lo=None, hi=None, clamp=(False, False), items=None, section=False):
	p = getattr(comp.par, name, None)
	if p is None:
		f = {'float': pg.appendFloat, 'int': pg.appendInt, 'menu': pg.appendMenu, 'toggle': pg.appendToggle}[kind]
		p = f(name, label=label)[0]
		if items:
			p.menuNames, p.menuLabels = items
		if lo is not None:
			p.normMin, p.normMax = lo, hi
			p.clampMin, p.clampMax = clamp
			if clamp[0]:
				p.min = lo
			if clamp[1]:
				p.max = hi
		p.default = p.val = default
	p.startSection = section
	return p

EV = (['0.25', '0.5', '1', '2', '4', '8', '16', '32'], ['1/4', '1/2', '1', '2', '4', '8', '16', '32'])
LOW, BOTH = (True, False), (True, True)

rp = comp.par.Repeat
if 'path' not in rp.menuNames:
	cur = rp.eval()
	rp.menuNames, rp.menuLabels = list(rp.menuNames) + ['path'], list(rp.menuLabels) + ['Path']
	rp.val = cur

pg = page('Repeat')
add(pg, 'menu', 'Pathshape', 'Path Shape', 'wave', items=(['wave', 'zigzag', 'lissajous', 'polygon', 'star', 'rose', 'heart'],
	['Wave', 'Zigzag', 'Lissajous', 'Polygon', 'Star', 'Rose', 'Heart']), section=True)
add(pg, 'float', 'Pathsize', 'Path Size', 0.8, 0.0, 2.0, LOW)
add(pg, 'float', 'Pathamp', 'Path Amplitude', 0.4, 0.0, 1.0)
add(pg, 'float', 'Pathfreq', 'Path Frequency (X)', 2.0, 0.0, 8.0, LOW)
add(pg, 'int', 'Pathfreqy', 'Frequency Y (Lissajous)', 3, 1, 8, LOW)
add(pg, 'int', 'Pathsides', 'Sides / Points / Petals', 5, 2, 12, LOW)
add(pg, 'float', 'Pathphase', 'Shape Phase', 0.0, 0.0, 1.0)

add(pg, 'float', 'Zonestart', 'Visible Start', 0.0, 0.0, 1.0, section=True)
add(pg, 'float', 'Zonelength', 'Visible Length', 1.0, 0.0, 1.0, BOTH)
add(pg, 'int', 'Zonesegments', 'Visible Segments', 1, 1, 12, LOW)
add(pg, 'float', 'Zonesoft', 'Visible Soft Edge', 0.3, 0.0, 1.0, BOTH)
add(pg, 'toggle', 'Zonefit', 'Fit Copies In Zone', False)
add(pg, 'menu', 'Zonemode', 'Visible Animate', 'off', items=(['off', 'slide', 'draw', 'pingpong'],
	['Off', 'Slide', 'Draw', 'Ping-Pong']))
add(pg, 'menu', 'Zoneevery', 'Animate Every (beats)', '4', items=EV)

pg = page('Coverage')
add(pg, 'float', 'Coverage', 'Coverage', 1.0, 0.0, 1.0, BOTH)
add(pg, 'menu', 'Covorder', 'Order', 'index',
	items=(['index', 'reverse', 'middle', 'ends', 'x', 'y', 'center', 'random'],
		   ['In Order', 'Reverse', 'Middle Out', 'Ends In', 'Left to Right', 'Top to Bottom', 'From Screen Center', 'Random']))
add(pg, 'menu', 'Covtrans', 'Transition', 'scale', items=(['cut', 'fade', 'scale'], ['Cut', 'Fade', 'Scale']))
add(pg, 'float', 'Covsoft', 'Softness', 0.1, 0.0, 1.0, BOTH)
add(pg, 'menu', 'Covsource', 'Source', 'manual', items=(['manual', 'build', 'pulse', 'audio'],
	['Manual', 'Beat Build', 'Beat Pulse', 'Audio Level']), section=True)
add(pg, 'menu', 'Covevery', 'Source Every (beats)', '4', items=EV)
add(pg, 'menu', 'Covshuffle', 'Reshuffle (Random)', 'off', items=(['off', 'beat', 'hit'], ['Off', 'Beats', 'Audio Hit']),
	section=True)
add(pg, 'menu', 'Covshevery', 'Reshuffle Every (beats)', '1', items=EV)
add(pg, 'int', 'Covseed', 'Random Seed', 1, 0, 999, LOW)

add(page('Motion'), 'float', 'Pathflow', 'Shape Flow (cycles/beat)', 0.0, -2.0, 2.0)

p = comp.par.Copies
p.max = 128
p.normMax = 128

def when(names, expr):
	for n in names:
		comp.par[n].enableExpr = expr

R = "me.par.Repeat.eval() in "
LOOP = "('radial', 'line', 'spiral', 'path')"
when(('Copies', 'Copysize'), R + "('radial', 'line', 'spiral', 'scatter', 'path')")
when(('Angle', 'Phase', 'Flow', 'Repeatspin'), R + LOOP)
when(('Orient',), R + "('radial', 'spiral', 'path')")
when(('Pathshape', 'Pathsize'), R + "('path',)")
S_ = R + "('path',) and me.par.Pathshape.eval() in "
when(('Pathamp',), S_ + "('wave', 'zigzag', 'star', 'rose')")
when(('Pathfreq',), S_ + "('wave', 'zigzag', 'lissajous')")
when(('Pathfreqy',), S_ + "('lissajous',)")
when(('Pathsides',), S_ + "('polygon', 'star', 'rose')")
when(('Pathphase', 'Pathflow'), S_ + "('wave', 'zigzag', 'lissajous')")
when(('Zonestart', 'Zonelength', 'Zonesegments', 'Zonesoft', 'Zonefit', 'Zonemode'), R + LOOP)
when(('Zoneevery',), R + LOOP + " and me.par.Zonemode != 'off'")
when(('Coverage', 'Covorder', 'Covtrans', 'Covsource'), "me.par.Repeat != 'none'")
when(('Covsoft',), "me.par.Repeat != 'none' and me.par.Covtrans != 'cut'")
when(('Covevery',), "me.par.Repeat != 'none' and me.par.Covsource.eval() in ('build', 'pulse')")
when(('Covshuffle', 'Covseed'), "me.par.Repeat != 'none' and me.par.Covorder == 'random'")
when(('Covshevery',), "me.par.Repeat != 'none' and me.par.Covorder == 'random' and me.par.Covshuffle != 'off'")

# ---------------------------------------------------------------------------
# 2. util y poses
# ---------------------------------------------------------------------------
UTIL11 = '''# ---- 1.1: Path, zona visible y Coverage ----
LOOPS = ('radial', 'line', 'spiral', 'path')

def phase_turn(comp):
	# vueltas completas de Phase + Flow: cada copia conserva su identidad al correr
	v = val(comp, 'Phase')
	f = comp.par.Flow.eval()
	if f:
		v += f * beats(comp)
	return int(math.floor(v)) % 4096

def shape_phase(comp):
	if comp.par.Repeat.eval() != 'path':
		return 0.0
	v = comp.par.Pathphase.eval()
	f = comp.par.Pathflow.eval()
	return (v + f * beats(comp)) % 1.0 if f else v

def zone(comp):
	# (inicio, largo, tramos, borde suave) de la zona visible
	if comp.par.Repeat.eval() not in LOOPS:
		return 0.0, 1.0, 1, 0.0
	start = comp.par.Zonestart.eval()
	length = min(max(comp.par.Zonelength.eval(), 0.0), 1.0)
	seg = max(int(comp.par.Zonesegments.eval()), 1)
	mode = comp.par.Zonemode.eval()
	if mode != 'off':
		b = beats(comp) / max(float(comp.par.Zoneevery.eval()), 0.0625)
		if mode == 'slide':
			start += b % 1.0
		elif mode == 'draw':                       # se dibuja en la primera mitad y se borra en la segunda
			x = b % 1.0
			if x < 0.5:
				length *= smooth(x * 2.0)
			else:
				e = smooth(x * 2.0 - 1.0)
				start += length * e / seg
				length *= 1.0 - e
		else:
			start += (1.0 - length) / seg * smooth(1.0 - abs(b % 2.0 - 1.0))
	return start % 1.0, length, seg, comp.par.Zonesoft.eval()

def coverage(comp):
	# (cantidad, orden, entrada, suavidad)
	if comp.par.Repeat.eval() == 'none':
		return 1.0, 0, 2, 0.0
	amt = comp.par.Coverage.eval()
	src = comp.par.Covsource.eval()
	if src == 'build':
		x = (beats(comp) / max(float(comp.par.Covevery.eval()), 0.0625)) % 1.0
		amt *= min(x / 0.875, 1.0)
	elif src == 'pulse':
		ph = event(comp, comp.par.Covevery.eval(), False)[1]
		amt *= max(1.0 - ph, 0.0) ** 2
	elif src == 'audio' and am(comp).hits_live(comp):
		amt *= am(comp).band(comp, 'full')
	order = ['index', 'reverse', 'middle', 'ends', 'x', 'y', 'center', 'random'].index(comp.par.Covorder.eval())
	trans = ['cut', 'fade', 'scale'].index(comp.par.Covtrans.eval())
	return amt, order, trans, comp.par.Covsoft.eval()

def cov_n(comp):
	if comp.par.Repeat.eval() in ('grid', 'brick'):
		return max(int(comp.par.Columns.eval()), 1) * max(int(comp.par.Rows.eval()), 1)
	return min(max(int(comp.par.Copies.eval()), 1), 128)

def cov_seed(comp):
	if comp.par.Covorder.eval() != 'random' or comp.par.Repeat.eval() == 'none':
		return 0
	seed = int(comp.par.Covseed.eval())
	mode = comp.par.Covshuffle.eval()
	if mode != 'off':
		k = event(comp, comp.par.Covshevery.eval(), mode == 'hit')[0]
		seed = seed * 100003 + int(k) % 100000
	return seed % 16000000
'''
MARK = '# ---- 1.1:'
t = util.text
if MARK in t:                                  # solo su bloque: lo que venga detrás de otra marca se conserva
	head, tail = t.split(MARK, 1)
	i = tail.find('\n# ---- ', 1)
	t = head + (tail[i + 1:] if i >= 0 else '')
util.text = t.rstrip() + '\n\n' + UTIL11

t = choreo.text
if "'Coverage'" not in t:
	if "'Repeat', 'Per Copy'" in t:
		choreo.text = t.replace("'Repeat', 'Per Copy'", "'Repeat', 'Coverage', 'Per Copy'")
	else:
		print('build5: AVISO, no encontré POSE_PAGES: las poses no guardan Coverage')

# ---------------------------------------------------------------------------
# 3. Forma y permutación (solo cocinan al cambiar su entrada)
# ---------------------------------------------------------------------------
PATH_CB = '''# path_pts: la forma de Repeat = Path como 256 puntos a distancias iguales (medios lados cortos) y su tangente
import math
import numpy as np

N, DENSE = 256, 4096

def contour(shape, fx, fy, amp, sides, phase, ax, ay):
	# (x, y, abierta) de la forma, en sentido horario desde arriba
	u = np.linspace(0.0, 1.0, DENSE + 1)
	a = u * 2.0 * math.pi
	if shape in (0, 1):                                 # onda y zigzag: de lado a lado
		w = fx * u + phase
		y = np.sin(2.0 * math.pi * w) if shape == 0 else 1.0 - 4.0 * np.abs((w + 0.25) % 1.0 - 0.5)
		return (u * 2.0 - 1.0) * ax, y * amp * ay, True
	if shape == 2:
		kx, ky = max(int(round(fx)), 1), max(int(round(fy)), 1)
		return np.sin(a * kx), np.sin(a * ky + phase * 2.0 * math.pi), False
	if shape in (3, 4):                                 # polígono y estrella: vértices
		n = max(int(sides), 2 if shape == 4 else 3)
		m = n if shape == 3 else n * 2
		va = math.pi / 2.0 - 2.0 * math.pi * np.arange(m + 1) / m
		r = np.ones(m + 1)
		if shape == 4:
			r[1::2] = max(1.0 - amp, 0.05)
		k = np.linspace(0.0, 1.0, m + 1)
		return np.interp(u, k, r * np.cos(va)), np.interp(u, k, r * np.sin(va)), False
	if shape == 5:                                      # rosa: un lóbulo por pétalo
		n = max(int(sides), 1)
		d = min(max(amp * 2.0, 0.0), 1.0)
		r = 1.0 - d + d * np.abs(np.cos(a * n * 0.5))
		return r * np.sin(a), r * np.cos(a), False
	x = 16.0 * np.sin(a) ** 3                           # corazón
	y = 13.0 * np.cos(a) - 5.0 * np.cos(2 * a) - 2.0 * np.cos(3 * a) - np.cos(4 * a)
	return x / 16.0, (y + 2.5) / 16.0, False

def onSetupParameters(scriptOp):
	return

def onCook(scriptOp):
	c = scriptOp.inputs[0]
	v = {ch.name: float(ch[0]) for ch in c.chans()}
	x, y, open_ = contour(int(v['shape']), v['fx'], v['fy'], v['amp'], v['sides'], v['phase'], v['ax'], v['ay'])
	s = np.concatenate(([0.0], np.cumsum(np.hypot(np.diff(x), np.diff(y)))))
	total = max(s[-1], 1e-6)
	q = np.linspace(0.0, total, N) if open_ else np.arange(N) * total / N
	px, py = np.interp(q, s, x), np.interp(q, s, y)
	e = total / N * 0.5
	if open_:
		a, b = np.clip(q - e, 0.0, total), np.clip(q + e, 0.0, total)
	else:
		a, b = (q - e) % total, (q + e) % total
	tx, ty = np.interp(b, s, x) - np.interp(a, s, x), np.interp(b, s, y) - np.interp(a, s, y)
	l = np.maximum(np.hypot(tx, ty), 1e-9)
	scriptOp.clear()
	scriptOp.numSamples = N
	for name, arr in (('x', px), ('y', py), ('tx', tx / l), ('ty', ty / l)):
		scriptOp.appendChan(name).vals = arr.tolist()
	return
'''
PERM_CB = '''# perm_pts: puesto de cada copia cuando Coverage va al azar (permutación exacta de n según la semilla)
import numpy as np

def onSetupParameters(scriptOp):
	return

def onCook(scriptOp):
	c = scriptOp.inputs[0]
	n, seed = max(int(c['n'][0]), 1), int(c['seed'][0])
	p = np.random.RandomState(seed).permutation(n).astype(float)[:256]
	out = np.zeros(256)
	out[:len(p)] = p
	scriptOp.clear()
	scriptOp.numSamples = 256
	scriptOp.appendChan('rank').vals = out.tolist()
	return
'''

def script_chop(name, cb_name, code, src, x, y):
	d = make(textDAT, cb_name, x, y + 150)
	d.par.language = 'python'
	d.text = code
	o = make(scriptCHOP, name, x, y)
	dflt = o.par.callbacks.eval()
	setpar(o, 'callbacks', cb_name)
	if dflt is not None and dflt != d and dflt.name.startswith(name):
		dflt.destroy()
	if not o.inputConnectors[0].connections:
		o.inputConnectors[0].connect(src)
	return o

def const_chop(name, chans, x, y):
	o = make(constantCHOP, name, x, y)
	o.seq.const.numBlocks = len(chans)
	for i, (cn, expr) in enumerate(chans):
		setpar(o, 'const%dname' % i, cn)
		setexpr(o, 'const%dvalue' % i, expr)
	return o

U = "op('util').module."
P = 'parent().par.'
CANVAS = U + 'canvas(parent())'
pin = const_chop('path_in', (
	('shape', "['wave', 'zigzag', 'lissajous', 'polygon', 'star', 'rose', 'heart'].index(%sPathshape.eval())" % P),
	('fx', P + 'Pathfreq'), ('fy', P + 'Pathfreqy'), ('amp', P + 'Pathamp'), ('sides', P + 'Pathsides'),
	('phase', U + 'shape_phase(parent())'),
	('ax', '%s[0] / max(min(%s), 1)' % (CANVAS, CANVAS)), ('ay', '1.0')), -1000, -450)
path = script_chop('path_pts', 'path_callbacks', PATH_CB, pin, -825, -450)
perm_in = const_chop('perm_in', (('n', U + 'cov_n(parent())'), ('seed', U + 'cov_seed(parent())')), -1000, -750)
perm = script_chop('perm_pts', 'perm_callbacks', PERM_CB, perm_in, -825, -750)

# ---------------------------------------------------------------------------
# 4. Shader y uniforms
# ---------------------------------------------------------------------------
SHADER = '''@@SHADER@@'''
comp.op('transform_shader').text = SHADER

names = [getattr(g.par, 'vec%dname' % i).eval() for i in range(g.seq.vec.numBlocks)]
for n in ('uPathB', 'uZone', 'uZoneB', 'uCov'):
	if n not in names:
		names.append(n)
g.seq.vec.numBlocks = len(names)
for n in ('uPathB', 'uZone', 'uZoneB', 'uCov'):
	setpar(g, 'vec%dname' % names.index(n), n)

def uni(name, cn, expr):
	setexpr(g, 'vec%dvalue%s' % (names.index(name), cn), expr)

setexpr(g, 'vec%dvaluex' % names.index('uRep'),
		"['none', 'grid', 'brick', 'radial', 'line', 'spiral', 'scatter', 'path'].index(%sRepeat.eval())" % P)
uni('uRep5', 'w', U + 'phase_turn(parent())')
uni('uPathB', 'x', P + 'Pathsize')
uni('uPathB', 'y', "1 if %sPathshape.eval() in ('wave', 'zigzag') else 0" % P)
# Python solo cuando algo se anima; quieto, los pares directos
for cn, i, par in (('x', 0, 'Zonestart'), ('y', 1, 'Zonelength')):
	uni('uZone', cn, "%s%s if %sZonemode.eval() == 'off' else %szone(parent())[%d]" % (P, par, P, U, i))
uni('uZone', 'z', P + 'Zonesegments')
uni('uZone', 'w', P + 'Zonesoft')
uni('uCov', 'x', "%sCoverage if %sCovsource.eval() == 'manual' else %scoverage(parent())[0]" % (P, P, U))
uni('uCov', 'y', "['index', 'reverse', 'middle', 'ends', 'x', 'y', 'center', 'random'].index(%sCovorder.eval())" % P)
uni('uCov', 'z', "['cut', 'fade', 'scale'].index(%sCovtrans.eval())" % P)
uni('uCov', 'w', P + 'Covsoft')
uni('uZoneB', 'x', P + 'Zonefit')

g.seq.array.numBlocks = 2
for i, (n, typ, chop) in enumerate((('uPath', 'vec4', 'path_pts'), ('uPerm', 'float', 'perm_pts'))):
	setpar(g, 'array%dname' % i, n)
	setpar(g, 'array%dtype' % i, typ)
	setpar(g, 'array%dchop' % i, chop)
	setpar(g, 'array%darraytype' % i, 'uniformarray')

# ---------------------------------------------------------------------------
# 5. Modulate (destinos nuevos), versión y orden de páginas
# ---------------------------------------------------------------------------
TGT = [(n.lower(), lab, n) for n, lab in (
	('Scale', 'Transform · Scale'), ('Rotate', 'Transform · Rotate'), ('Posx', 'Transform · Position X'),
	('Posy', 'Transform · Position Y'), ('Viewzoom', 'View · Zoom'), ('Viewrotate', 'View · Rotate'),
	('Copysize', 'Repeat · Copy Size'), ('Radius', 'Repeat · Radius'), ('Gap', 'Repeat · Gap'),
	('Symangle', 'Symmetry · Axis Angle'), ('Phase', 'Repeat · Phase'))]
am = comp.op('audiomod').module
am.install(comp, {
	'auto_targets': True, 'input': 'in2', 'targets': TGT,
	'int_ok': ('Columns', 'Rows', 'Copies', 'Segments', 'Spacerepeat', 'Pathsides', 'Zonesegments'),
	'no_pages': ('Motion', 'Live'), 'no_pars': ('Seed', 'Covseed'),
	'defaults': ['scale', 'rotate', 'viewzoom', 'copysize', 'posx', 'gap'], 'pos': (-600, 1000)})
am.relink(comp)

p = comp.par.Version
p.readOnly = False
p.val = p.default = VERSION
p.readOnly = True

order = ['Transform', 'View', 'Space', 'Warp', 'Symmetry', 'Repeat', 'Coverage', 'Per Copy', 'Wave', 'Spectrum', 'Motion',
		 'Live', 'Tempo', 'Audio', 'Modulate', 'Output', 'About']
try:
	comp.sortCustomPages(*[n for n in order if n in [x.name for x in comp.customPages]])
except Exception as e:
	print('build5: AVISO, no pude ordenar páginas:', e)
print('build5: hecho')
