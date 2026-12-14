# transformFX — build3: coreografía (página Live): poses A–D, punch-in, retraso por copia y motion blur.
# Ejecutar DENTRO del COMP después de build1 y build2. Idempotente; conserva el panel y las poses guardadas.
#
#   Live → choreo_exec (pulsos) / choreo_frame (solo mientras hay morph, punch o auto) → pars / punch_state
#   transform → blur_mix ← blur_fb ; blur_sw → null_fx   (Motion Blur 0 = transform directo, sin cocinar el bucle)

comp = me.parent()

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

g = comp.op('transform')
names = [getattr(g.par, 'vec%dname' % i).eval() for i in range(g.seq.vec.numBlocks)] if g is not None else []
if 'uDly' not in names or comp.op('util') is None or 'def beats' not in comp.op('util').text:
	raise Exception('build3: ejecuta antes build1 y build2')

# ---------------------------------------------------------------------------
# 1. Parámetros
# ---------------------------------------------------------------------------
saved = {}
for pg in list(comp.customPages):
	if pg.name == 'Live':
		for p in pg.pars:
			if not p.readOnly and p.style not in ('Pulse', 'Momentary'):
				saved[p.name] = (p.mode, p.expr, p.val)
		pg.destroy()

pg = comp.appendCustomPage('Live')

def num(name, label, default, lo, hi, clamp=(False, False)):
	p = pg.appendFloat(name, label=label)[0]
	p.default = p.val = default
	p.normMin, p.normMax = lo, hi
	p.clampMin, p.clampMax = clamp
	if clamp[0]:
		p.min = lo
	if clamp[1]:
		p.max = hi
	return p

def menu(name, label, items, labels, default):
	p = pg.appendMenu(name, label=label)[0]
	p.menuNames, p.menuLabels = items, labels
	p.default = p.val = default
	return p

def toggle(name, label, default):
	p = pg.appendToggle(name, label=label)[0]
	p.default = p.val = default
	return p

def pulse(name, label):
	return pg.appendPulse(name, label=label)[0]

def when(items, expr):
	for n in items:
		comp.par[n].enableExpr = expr

EV = (['0.25', '0.5', '1', '2', '4', '8', '16', '32'], ['1/4', '1/2', '1', '2', '4', '8', '16', '32'])
ON = (['off', 'beat', 'hit'], ['Off', 'Beats', 'Audio Hit'])

toggle('Posestore', 'Store (next pose pressed)', False)
pulse('Posea', 'Pose A')
pulse('Poseb', 'Pose B')
pulse('Posec', 'Pose C')
pulse('Posed', 'Pose D')
menu('Posetime', 'Morph Time (beats)', ['0'] + EV[0][:7], ['Cut'] + EV[1][:7], '1')
menu('Poseauto', 'Auto Pose', ON[0], ON[1], 'off')
menu('Poseevery', 'Auto Every (beats)', EV[0], EV[1], '4')
menu('Poseorder', 'Auto Order', ['seq', 'pingpong', 'random'], ['A to D', 'Ping-Pong', 'Random'], 'seq')
p = pg.appendStr('Posestatus', label='Stored / Now')[0]
p.readOnly = True
when(('Poseevery', 'Poseorder'), "me.par.Poseauto != 'off'")

pulse('Punch', 'Punch In').startSection = True
menu('Punchauto', 'Auto Punch', ON[0], ON[1], 'off')
menu('Punchevery', 'Punch Every (beats)', EV[0], EV[1], '2')
menu('Punchmode', 'Punch Release', ['hold', 'ease'], ['Hold, then cut back', 'Ease back'], 'hold')
num('Punchlength', 'Punch Length (beats)', 0.5, 0.0, 4.0, (True, False))
num('Punchzoom', 'Punch Zoom', 0.8, -0.5, 3.0)
num('Punchpan', 'Punch Random Framing', 0.4, 0.0, 1.0)
num('Punchroll', 'Punch Random Roll (deg)', 0.0, 0.0, 90.0)
when(('Punchevery',), "me.par.Punchauto != 'off'")

num('Copydelay', 'Copy Delay (Step / Pulse / Flip)', 0.0, 0.0, 1.0, (True, True)).startSection = True
when(('Copydelay',), "me.par.Repeat != 'none'")
num('Motionblur', 'Motion Blur', 0.0, 0.0, 0.95, (True, True)).startSection = True

for name, (mode, expr, val) in saved.items():
	p = getattr(comp.par, name, None)
	if p is None:
		continue
	try:
		if mode == ParMode.EXPRESSION:
			p.expr = expr
			p.mode = mode
		elif p.isMenu:
			if str(val) in p.menuNames:
				p.val = str(val)
		else:
			p.val = val
	except Exception as e:
		print('build3: AVISO', name, e)

# ---------------------------------------------------------------------------
# 2. Lógica
# ---------------------------------------------------------------------------
CHOREO = '''# choreo: poses, punch-in y retraso por copia de transformFX.
import json
import math

POSE_PAGES = ('Transform', 'View', 'Space', 'Warp', 'Symmetry', 'Repeat', 'Per Copy', 'Wave')
LETTERS = 'ABCD'
STATE = {}

def state(comp):
	return STATE.setdefault(comp.path, {})

def U(comp):
	return comp.op('util').module

# ---- poses ----
def posed(comp):
	# pars que guarda una pose: los de imagen; fuera pulsos, solo lectura y expresiones
	for pg in comp.customPages:
		if pg.name in POSE_PAGES:
			for p in pg.pars:
				if not p.readOnly and p.style not in ('Pulse', 'Momentary') and p.mode == ParMode.CONSTANT:
					yield p

def table(comp):
	return comp.op('pose_table')

def load(comp, i):
	t = table(comp)
	c = t[LETTERS[i], 1]
	return json.loads(c.val) if c is not None and c.val else None

def stored(comp):
	return [i for i in range(4) if load(comp, i) is not None]

def status(comp):
	now = state(comp).get('now')
	s = ' '.join(LETTERS[i] if load(comp, i) is not None else '-' for i in range(4))
	comp.par.Posestatus.val = s + ('   now ' + LETTERS[now] if now is not None else '')

def store(comp, i):
	table(comp)[LETTERS[i], 1] = json.dumps({p.name: p.eval() for p in posed(comp)})
	state(comp)['now'] = i
	status(comp)

def go(comp, i):
	pose = load(comp, i)
	if pose is None:
		return
	s = state(comp)
	moves = []
	for p in posed(comp):
		if p.name not in pose:
			continue
		v = pose[p.name]
		if p.isMenu:
			if v in p.menuNames and p.eval() != v:
				p.val = v
		elif p.style == 'Toggle':
			p.val = v
		elif abs(float(p.eval()) - float(v)) > 1e-6:
			moves.append((p.name, float(p.eval()), float(v), p.isInt))
	s['now'] = i
	s['morph'] = None
	dur = float(comp.par.Posetime.eval())
	if dur <= 0.0 or U(comp).rate(comp) <= 0.0:
		for name, a, b, integer in moves:
			comp.par[name].val = int(round(b)) if integer else b
	elif moves:
		s['morph'] = (U(comp).beats(comp), dur, moves)
		wake(comp)
	status(comp)

def morph_step(comp):
	s = state(comp)
	m = s.get('morph')
	if m is None:
		return False
	t0, dur, moves = m
	x = min(max((U(comp).beats(comp) - t0) / dur, 0.0), 1.0)
	if U(comp).beats(comp) < t0:                 # Resync a mitad del morph
		x = 1.0
	e = x * x * (3.0 - 2.0 * x)
	for name, a, b, integer in moves:
		v = a + (b - a) * e
		comp.par[name].val = int(round(v)) if integer else v
	if x >= 1.0:
		s['morph'] = None
		return False
	return True

def next_pose(comp):
	lst = stored(comp)
	if len(lst) < 1:
		return None
	s = state(comp)
	now = s.get('now')
	order = comp.par.Poseorder.eval()
	if order == 'random':
		s['n'] = s.get('n', 0) + 1
		other = [i for i in lst if i != now] or lst
		return other[int(U(comp).rnd(s['n'], 31, 7) * len(other)) % len(other)]
	if now not in lst:
		return lst[0]
	k = lst.index(now)
	if order == 'pingpong' and len(lst) > 1:
		d = s.get('dir', 1)
		if not 0 <= k + d < len(lst):
			d = -d
		s['dir'] = d
		return lst[k + d]
	return lst[(k + 1) % len(lst)]

# ---- punch ----
def punch_go(comp):
	st = comp.op('punch_state')
	st.par.const0value = (int(st.par.const0value.eval()) + 1) % 4096
	st.par.const1value = U(comp).beats(comp)
	st.par.const2value = 1
	wake(comp)

def punch(comp):
	# (factor de zoom, pan x, pan y, giro en grados) que se suman a la vista. Sin punch no lee el reloj
	st = comp.op('punch_state')
	if st is None or st.par.const2value.eval() < 0.5:
		return 1.0, 0.0, 0.0, 0.0
	age = U(comp).beats(comp) - st.par.const1value.eval()
	length = max(comp.par.Punchlength.eval(), 1e-3)
	if age < -0.05 or age >= length:
		return 1.0, 0.0, 0.0, 0.0
	e = 1.0 if comp.par.Punchmode.eval() == 'hold' else (1.0 - max(age, 0.0) / length) ** 2
	n = int(st.par.const0value.eval())
	rnd = U(comp).rnd
	z = max(1.0 + comp.par.Punchzoom.eval() * e, 0.05)
	room = comp.par.Punchpan.eval() * max(z - 1.0, 0.0)     # el encuadre al azar no se sale de la imagen
	return (z, (rnd(n, 41, 5) * 2 - 1) * room, (rnd(n, 42, 5) * 2 - 1) * room,
			(rnd(n, 43, 5) * 2 - 1) * comp.par.Punchroll.eval() * e)

# ---- vigilante: solo corre mientras hay algo que hacer ----
def wake(comp):
	comp.op('choreo_frame').par.framestart = True

def every(comp, key, mode, ev):
	# True en el frame en que toca: cada Every beats, o el primer golpe pasado Every desde el anterior
	s = state(comp)
	u = U(comp)
	ev = float(ev)
	am = comp.op('audiomod').module
	b = u.beats(comp)
	if mode == 'hit' and am.hits_live(comp):
		n = am.hit_count(comp)
		last = s.get(key)
		if last is None or last[0] != 'hit':
			s[key] = ('hit', n, b)
			return False
		if n != last[1]:
			if b - last[2] >= ev * 0.9 or b < last[2]:
				s[key] = ('hit', n, b)
				return True
			s[key] = ('hit', n, last[2])
		return False
	k = math.floor(b / ev)
	last = s.get(key)
	s[key] = ('beat', k)
	return last is not None and last[0] == 'beat' and last[1] != k

def tick(comp):
	s = state(comp)
	busy = False
	mode = comp.par.Poseauto.eval()
	if mode != 'off':
		busy = True
		if every(comp, 'auto', mode, comp.par.Poseevery.eval()):
			i = next_pose(comp)
			if i is not None:
				go(comp, i)
	else:
		s.pop('auto', None)
	if morph_step(comp):
		busy = True
	mode = comp.par.Punchauto.eval()
	if mode != 'off':
		busy = True
		if every(comp, 'punch', mode, comp.par.Punchevery.eval()):
			punch_go(comp)
	else:
		s.pop('punch', None)
	st = comp.op('punch_state')
	if st.par.const2value.eval() > 0.5:
		age = U(comp).beats(comp) - st.par.const1value.eval()
		if age >= comp.par.Punchlength.eval() or age < -0.05:
			st.par.const2value = 0
		else:
			busy = True
	if not busy:
		comp.op('choreo_frame').par.framestart = False

def on_pulse(par):
	comp = par.owner
	n = par.name
	if n == 'Punch':
		punch_go(comp)
		return
	i = ('Posea', 'Poseb', 'Posec', 'Posed').index(n)
	if comp.par.Posestore.eval():
		store(comp, i)
		comp.par.Posestore = False
	else:
		go(comp, i)

def on_value(par):
	wake(par.owner)

# ---- retraso por copia: la sombra hace Step, Pulse y Flip copia a copia ----
def delayed(comp, kind):
	p = getattr(comp.par, 'Copydelay', None)
	if p is None or p.eval() <= 0.0 or comp.par.Repeat.eval() == 'none':
		return False
	if kind == 'step':
		return comp.par.Steptarget.eval() == 'image'
	if kind == 'pulse':
		t = comp.par.Pulsetarget.eval()                  # en Grid / Brick las copias no tienen tamaño propio
		return t == 'image' or (t == 'copies' and comp.par.Repeat.eval() not in ('grid', 'brick'))
	return True

def clock(comp, mode, ev):
	# (1 beats | 2 golpe, nº de disparo, intervalos desde él sin recortar)
	u = U(comp)
	am = comp.op('audiomod').module
	ev = max(float(ev), 0.0625)
	if mode == 'hit' and am.hits_live(comp):
		return 2, am.hit_count(comp) % 3600, min(am.hit_age(comp) * u.rate(comp) / ev, 100.0)
	x = u.beats(comp) / ev
	k = math.floor(x)
	return 1, int(k) % 3600, x - k

def step_u(comp):
	mode = comp.par.Stepon.eval()
	if mode == 'off' or not delayed(comp, 'step'):
		return 0, 0, 0, 0
	m, k, ph = clock(comp, mode, comp.par.Stepevery.eval())
	return m, k, ph, math.radians(comp.par.Stepangle.eval())

def pulse_u(comp):
	mode = comp.par.Pulseon.eval()
	if mode == 'off' or not delayed(comp, 'pulse'):
		return 0, 0, 0, 0
	m, k, ph = clock(comp, mode, comp.par.Pulseevery.eval())
	return m, ph, max(comp.par.Pulsedecay.eval(), 0.05), comp.par.Pulsesize.eval()

def flip_u(comp):
	mode = comp.par.Flipon.eval()
	if mode == 'off' or not delayed(comp, 'flip'):
		return 0, 0, 0, 0
	m, k, ph = clock(comp, mode, comp.par.Flipevery.eval())
	if m == 2:
		k = comp.op('audiomod').module.hit_count(comp)
	else:
		k = math.floor(U(comp).beats(comp) / max(float(comp.par.Flipevery.eval()), 0.0625))
	axis = comp.par.Flipaxis.eval()
	rnd = U(comp).rnd
	def bits(i):                                         # el mismo sorteo que util.flip
		if axis == 'random':
			return (1 if rnd(i, 7, 3) < 0.5 else 0) + (2 if rnd(i, 8, 3) < 0.5 else 0)
		return {'x': 1, 'y': 2, 'both': 3}[axis] if i % 2 == 1 else 0
	return m, ph, bits(k), bits(k - 1)

def pulse_copies(comp):
	return 1 if comp.par.Pulsetarget.eval() == 'copies' else 0
'''
ch = make(textDAT, 'choreo', 300, 450)
ch.par.language = 'python'
ch.text = CHOREO

t = comp.op('pose_table')
if t is None:                                     # las poses guardadas no se borran al reconstruir
	t = make(tableDAT, 'pose_table', 475, 450)
	t.clear()
	for k in 'ABCD':
		t.appendRow([k, ''])

st = make(constantCHOP, 'punch_state', 300, 300)
for i, n in enumerate(('n', 't0', 'on')):
	setpar(st, 'const%dname' % i, n)
	setpar(st, 'const%dvalue' % i, 0)

pe = make(parameterexecuteDAT, 'choreo_exec', 475, 300)
pe.text = '''def onValueChange(par, prev):
	op('choreo').module.on_value(par)
	return

def onPulse(par):
	op('choreo').module.on_pulse(par)
	return
'''
setpar(pe, 'op', '..')
setpar(pe, 'pars', 'Posea Poseb Posec Posed Punch Poseauto Punchauto')
setpar(pe, 'valuechange', True)
setpar(pe, 'onpulse', True)

fr = make(executeDAT, 'choreo_frame', 650, 300)
fr.text = '''def onFrameStart(frame):
	op('choreo').module.tick(me.parent())
	return

def onStart():
	op('choreo').module.wake(me.parent())
	return
'''
setpar(fr, 'framestart', True)                    # el primer tick lo apaga si no hay nada que hacer
setpar(fr, 'start', True)
ch.module.status(comp)

# ---------------------------------------------------------------------------
# 3. Uniforms del retraso por copia
# ---------------------------------------------------------------------------
def uni(name, cn, expr):
	setexpr(g, 'vec%dvalue%s' % (names.index(name), cn), expr)

M = "op('choreo').module."
uni('uDly', 'x', "parent().par.Copydelay if parent().par.Repeat.eval() != 'none' else 0")
uni('uDly', 'y', 'parent().par.Stepease')
uni('uDly', 'z', M + 'pulse_copies(parent())')
for uname, fn in (('uStep', 'step_u'), ('uPul', 'pulse_u'), ('uFlp', 'flip_u')):
	for i, cn in enumerate('xyzw'):
		uni(uname, cn, '%s%s(parent())[%d]' % (M, fn, i))

# ---------------------------------------------------------------------------
# 4. Motion blur: media con el frame anterior (0 = directo, el bucle no cocina)
# ---------------------------------------------------------------------------
nf = comp.op('null_fx')
fb = make(feedbackTOP, 'blur_fb', -425, -300)
mix = make(crossTOP, 'blur_mix', -250, -300)
if not fb.inputConnectors[0].connections:
	fb.inputConnectors[0].connect(g)
if not mix.inputConnectors[0].connections:
	mix.inputConnectors[0].connect(g)
	mix.inputConnectors[1].connect(fb)
setpar(mix, 'format', 'rgba16float')
setexpr(mix, 'cross', 'parent().par.Motionblur')
setpar(fb, 'top', 'blur_mix')
sw = make(switchTOP, 'blur_sw', -100, -300)
if not sw.inputConnectors[0].connections:
	sw.inputConnectors[0].connect(g)
	sw.inputConnectors[1].connect(mix)
setexpr(sw, 'index', '1 if parent().par.Motionblur > 0 else 0')
if not nf.inputs or nf.inputs[0] != sw:
	nf.inputConnectors[0].disconnect()
	nf.inputConnectors[0].connect(sw)

order = ['Transform', 'View', 'Space', 'Warp', 'Symmetry', 'Repeat', 'Per Copy', 'Wave', 'Spectrum', 'Motion', 'Live',
		 'Tempo', 'Audio', 'Modulate', 'Output', 'About']
try:
	comp.sortCustomPages(*[n for n in order if n in [x.name for x in comp.customPages]])
except Exception as e:
	print('build3: AVISO, no pude ordenar páginas:', e)
print('build3: hecho')
