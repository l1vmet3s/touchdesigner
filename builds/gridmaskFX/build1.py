# gridmaskFX — build1: motor (fase 1)
# Ejecutar DENTRO del COMP (Text DAT build1 → Run Script). Idempotente; conserva el panel.
#
#   gm_exec (Execute, inicio de frame) → util.tick: rejilla (Classic / Liquid), orden de las celdas,
#       selección (Step / Coverage), fundidos → table_cells → datto_cells → chopto_cells → null_cells
#   ids_cells (Render de quads instanciados): índice de celda + 1 por píxel
#   in1 ─┬→ glsl_mask (GLSL Multi: in1, null_cells, ids_cells; buffer 1 = máscara) → null_fx → cross1 → switch1 → out1
#        │                                       └→ mask_sel (Render Select 1) → null_mask → out2
#   Reloj: libclock (Sync = Timeline) o tempo propio integrado (Manual / Free)
#   layout = builds/liquidgridGEN/layout_module.py (tools/splice_module.py): solo sus funciones puras
#
# Cada celda: forma (SDF con antialias) dentro de su rectángulo, Fit Cell / Square, Size, Rotation…
# Sin nada en in1: la máscara sobre transparente a la resolución del proyecto (out2 sirve igual).

comp = me.parent()

def setpar(o, name, val):
	p = getattr(o.par, name, None)
	if p is None:
		print('build1: AVISO, {} no tiene par {}'.format(o.path, name))
		return None
	try:
		p.val = val
	except Exception as e:
		print('build1: AVISO, {}.{} = {!r}: {}'.format(o.path, name, val, e))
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
	return o

def snapshot(pages):
	saved = {}
	for pg in comp.customPages:
		if pg.name in pages:
			for p in pg.pars:
				if p.readOnly or p.style in ('Pulse', 'Momentary'):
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
			elif p.style == 'Menu' and str(val) not in p.menuNames:
				print('restore: %s=%r ya no es válido, queda %r' % (name, val, p.val))
			elif p.isMenu:
				p.val = str(val)
			else:
				p.val = val
		except Exception as e:
			print('restore: AVISO', name, e)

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

def inum(page, name, label, default, lo, hi, clamp=(True, True)):
	p = page.appendInt(name, label=label)[0]
	p.default = p.val = default
	p.normMin, p.normMax = lo, hi
	p.clampMin, p.clampMax = clamp
	p.min, p.max = lo, hi
	return p

def pmenu(page, name, label, names, labels, default):
	p = page.appendMenu(name, label=label)[0]
	p.menuNames, p.menuLabels = names, labels
	p.default = p.val = default
	return p

def toggle(page, name, label, default):
	p = page.appendToggle(name, label=label)[0]
	p.default = p.val = default
	return p

def when(names, expr):
	for n in names:
		try:
			comp.par[n].enableExpr = expr
		except Exception as e:
			print('build1: AVISO, enableExpr %s:' % n, e)

FREE = (False, False)
ORDERS = ['random', 'norepeat', 'left', 'right', 'top', 'bottom', 'center', 'edge', 'reading', 'diagonal']
SHAPES = ['rect', 'rounded', 'circle', 'triangle', 'diamond', 'cross', 'x']
HIDDEN = ['transparent', 'color', 'dim', 'input3']        # input3: fase 2 (in3)
TRANS = ['cut', 'fade', 'grow']

# ---------------------------------------------------------------------------
# 1. Parámetros
# ---------------------------------------------------------------------------
PAGES = ('Grid', 'Select', 'Shape', 'Transition', 'Look', 'FX')
saved = snapshot(PAGES)
for pg in list(comp.customPages):
	if pg.name in PAGES:
		pg.destroy()

pg = comp.appendCustomPage('Grid')
pmenu(pg, 'Gridmode', 'Grid', ['classic', 'liquid'], ['Classic (Columns × Rows)', 'Liquid'], 'classic')
inum(pg, 'Columns', 'Columns', 4, 1, 16)
inum(pg, 'Rows', 'Rows', 3, 1, 16)
p = inum(pg, 'Cells', 'Cells (liquid)', 12, 2, 64); p.startSection = True
num(pg, 'Balance', 'Unevenness', 0.5, 0.0, 1.0, (True, True))
num(pg, 'Minsize', 'Min Cell Size', 0.05, 0.005, 0.5, (True, True))
num(pg, 'Splitlong', 'Split Long Side', 0.8, 0.0, 1.0, (True, True))
inum(pg, 'Seed', 'Seed', 1, 0, 9999, (True, False))
pg.appendPulse('Randomize', label='Randomize Layout')
pmenu(pg, 'Breathe', 'Breathe Every (beats)', ['0', '0.25', '0.5', '1', '2', '4', '8', '16'],
	  ['Off', '1/4', '1/2', '1', '2', '4', '8', '16'], '1')
num(pg, 'Amount', 'Breathe Amount', 0.35, 0.0, 1.0, (True, False))   # sin tope: Modulate puede pasar de 1 (como en los líquidos)
num(pg, 'Glide', 'Glide (s)', 0.25, 0.02, 2.0)
num(pg, 'Elastic', 'Elastic', 0.3, 0.0, 0.9, (True, True))
# valores en compases (como el motor liquid); etiquetas en beats para lo rápido
pmenu(pg, 'Restructure', 'Restructure Every', ['0', '0.25', '0.5', '1', '2', '4', '8', '16'],
	  ['Off', '1 beat', '2 beats', '1 bar', '2 bars', '4 bars', '8 bars', '16 bars'], '4')
pg.appendPulse('Nextlayout', label='Next Layout')
p = num(pg, 'Gap', 'Gap (px)', 0.0, 0.0, 40.0); p.startSection = True
when(('Columns', 'Rows'), "me.par.Gridmode == 'classic'")
when(('Cells', 'Balance', 'Minsize', 'Splitlong', 'Seed', 'Randomize', 'Breathe', 'Amount', 'Glide', 'Elastic',
	  'Restructure', 'Nextlayout'), "me.par.Gridmode == 'liquid'")

pg = comp.appendCustomPage('Select')
pmenu(pg, 'Selmode', 'Mode', ['step', 'coverage'], ['Step (K cells per step)', 'Coverage (fraction visible)'], 'step')
inum(pg, 'Count', 'Cells per Step', 1, 1, 64, (True, False))
num(pg, 'Coverage', 'Coverage', 0.5, 0.0, 1.0, (True, True))
pmenu(pg, 'Order', 'Order', ORDERS,
	  ['Random', 'Random No Repeat', 'Left → Right', 'Right → Left', 'Top → Bottom', 'Bottom → Top',
	   'Center → Out', 'Out → Center', 'Reading (row by row)', 'Diagonal'], 'norepeat')
pmenu(pg, 'Stepdir', 'Direction', ['forward', 'backward', 'pingpong'], ['Forward', 'Backward', 'Ping-Pong'], 'forward')
p = pmenu(pg, 'Stepevery', 'Step Every (beats)', ['0', '0.25', '0.5', '1', '2', '4', '8', '16'],
		  ['Off (Step pulse / audio)', '1/4', '1/2', '1', '2', '4', '8', '16'], '1')
p.startSection = True
pmenu(pg, 'Sync', 'Tempo Sync', ['timeline', 'manual', 'free'], ['Timeline Tempo', 'Manual BPM', 'Free (1 beat = 1 s)'], 'timeline')
num(pg, 'Bpm', 'Manual BPM', 124.0, 40.0, 200.0)
pg.appendPulse('Resync', label='Resync (beat = now)')
pg.appendPulse('Step', label='Step (next)')
p = toggle(pg, 'Invert', 'Invert Selection', False); p.startSection = True
when(('Count', 'Stepdir', 'Stepevery'), "me.par.Selmode == 'step'")
when(('Coverage',), "me.par.Selmode == 'coverage'")
when(('Bpm',), "me.par.Sync == 'manual'")

pg = comp.appendCustomPage('Shape')
pmenu(pg, 'Shape', 'Shape', SHAPES, ['Rectangle', 'Rounded', 'Circle', 'Triangle', 'Diamond', 'Cross', 'X'], 'rect')
pmenu(pg, 'Fit', 'Fit', ['cell', 'square'], ['Cell (stretch to the cell)', 'Square (proportional)'], 'cell')
num(pg, 'Size', 'Size', 1.0, 0.0, 1.0, (True, True))
num(pg, 'Thickness', 'Thickness (Cross, X)', 0.3, 0.02, 1.0, (True, True))
num(pg, 'Roundness', 'Roundness (Rounded)', 0.3, 0.0, 1.0, (True, True))
num(pg, 'Rotation', 'Rotation (deg)', 0.0, -180.0, 180.0, FREE)
num(pg, 'Softness', 'Softness (px)', 1.0, 0.0, 50.0)
when(('Thickness',), "me.par.Shape in ('cross', 'x')")
when(('Roundness',), "me.par.Shape == 'rounded'")

pg = comp.appendCustomPage('Transition')
pmenu(pg, 'Transition', 'Transition', TRANS, ['Cut', 'Fade', 'Grow (shape scales)'], 'cut')
pmenu(pg, 'Timeunit', 'Time Unit', ['beats', 'seconds'], ['Beats', 'Seconds'], 'beats')
num(pg, 'Tin', 'In', 0.25, 0.0, 4.0)
num(pg, 'Tout', 'Out', 0.25, 0.0, 4.0)
when(('Timeunit', 'Tin', 'Tout'), "me.par.Transition != 'cut'")

pg = comp.appendCustomPage('Look')
pmenu(pg, 'Hidden', 'Hidden Areas', HIDDEN, ['Transparent', 'Color', 'Dim (image darker)', 'Image (in3)'], 'transparent')
for sub, v in zip(pg.appendRGBA('Background', label='Background Color'), (0.0, 0.0, 0.0, 1.0)):
	sub.default = sub.val = v
num(pg, 'Dim', 'Dim (image level)', 0.2, 0.0, 1.0, (True, True))
when(('Backgroundr', 'Backgroundg', 'Backgroundb', 'Backgrounda'), "me.par.Hidden == 'color'")
when(('Dim',), "me.par.Hidden == 'dim'")

pg = comp.appendCustomPage('FX')
num(pg, 'Drywet', 'Dry/Wet', 1.0, 0.0, 1.0, (True, True))
toggle(pg, 'Bypass', 'Bypass', False)
restore(saved)
# los pars de fases posteriores que estaban en estas páginas: build2 los recupera de aquí al rehacerlos
pend = {k: (v[0] == ParMode.EXPRESSION, v[1], v[2]) for k, v in saved.items() if getattr(comp.par, k, None) is None}
if pend:
	comp.store('gm_pending', dict(comp.fetch('gm_pending', {}, search=False), **pend))
print('build1: parámetros OK')

# ---------------------------------------------------------------------------
# 2. util: rejilla, selección y fundidos; Execute por frame → table_cells
# ---------------------------------------------------------------------------
UTIL = '''# util: rejilla (Classic / Liquid), orden y selección de celdas, fundidos → table_cells (tick, desde gm_exec).
import math
import random

HEADER = ['x0', 'y0', 'x1', 'y1', 'vis', 'shape', 'rnd', 'c4']
ORDERS = ['random', 'norepeat', 'left', 'right', 'top', 'bottom', 'center', 'edge', 'reading', 'diagonal']
STATE = {}                     # por ruta del COMP (no se guarda: se rehace al abrir)


def project_size():
	win = op('/perform')
	c = win.par.winop.eval() if win is not None else None
	if c is not None and hasattr(c.par, 'w'):
		return int(c.par.w.eval()), int(c.par.h.eval())
	return 1280, 720


def has_input(comp):
	return len(comp.inputConnectors[0].connections) > 0


def out_res(comp):
	"""Con entrada, su resolución; sin ella, la del proyecto (máscara sobre transparente)."""
	if has_input(comp):
		i = comp.op('in1')
		return max(int(i.width), 1), max(int(i.height), 1)
	return project_size()


def tempo(comp):
	p = comp.par
	mode = p.Sync.eval()
	if mode == 'manual':
		return max(p.Bpm.eval(), 1.0)
	if mode == 'free':
		return 60.0
	try:
		return float(op('/local/time').par.tempo.eval())
	except Exception:
		return 120.0


def bps(comp):
	return tempo(comp) / 60.0


def state(comp):
	return STATE.setdefault(comp.path, {})


def resync(comp):
	lc = comp.op('libclock')
	if comp.par.Sync.eval() == 'timeline' and lc is not None:
		lc.module.resync()
	else:
		state(comp)['beats'] = 0.0


def step_pulse(comp):
	s = state(comp)
	s['manual'] = s.get('manual', 0) + 1


def next_layout(comp):
	state(comp)['next'] = True


# ---- accesores que la fase 2 redefine al final del módulo (Python busca el nombre al llamarlo)
def count(comp):
	return int(comp.par.Count.eval())


def coverage(comp):
	return comp.par.Coverage.eval()


def amount(comp):
	return comp.par.Amount.eval()


def extra_steps(comp):
	"""Pasos que no vienen del reloj (fase 2: golpes de audio)."""
	return 0


def targets(comp, s, n, sel):
	"""Hacia dónde va cada celda (0..1): 1 las elegidas (fase 2: Trail, los pasos anteriores más tenues)."""
	return [1.0 if i in sel else 0.0 for i in range(n)]


def post_cells(comp, s, rows):
	"""Retoque final de las filas (fase 2: Shape Mix)."""
	return rows


# ---- rejilla
def classic_rects(cols, rows):
	out = []
	for r in range(rows):
		for c in range(cols):
			out.append((c / cols, r / rows, (c + 1) / cols, (r + 1) / rows))
	return out


def make_liquid(comp, s, W, H, struct):
	p = comp.par
	L = comp.op('layout').module
	s['nodes'] = L.generate(int(p.Cells.eval()), p.Balance.eval(), p.Minsize.eval(), p.Splitlong.eval(),
						   int(p.Seed.eval()) * 1009 + struct, W, H)
	s['struct'] = struct
	s['base'] = None


def liquid_targets(comp, s):
	rng = random.Random((int(comp.par.Seed.eval()) * 1009 + s.get('struct', 0)) * 31 + s.get('breath', 0))
	a = amount(comp)
	for nd in s['nodes']:
		if 'axis' in nd:
			nd['target'] = nd['base'] + (rng.random() - 0.5) * a


def grid(comp, s, W, H, beats, dt):
	"""Rectángulos actuales (0..1, origen arriba-izquierda) y los BASE (para ordenar, sin respiración)."""
	p = comp.par
	if p.Gridmode.eval() == 'classic':
		sig = ('classic', int(p.Columns.eval()), int(p.Rows.eval()))
		if s.get('sig') != sig:
			s['sig'] = sig
			s['rects'] = classic_rects(sig[1], sig[2])
			s['base'] = s['rects']
			s['struct'] = 0
		return s['rects'], s['base']
	L = comp.op('layout').module
	sig = ('liquid', int(p.Cells.eval()), round(p.Balance.eval(), 4), round(p.Minsize.eval(), 4),
		   round(p.Splitlong.eval(), 4), int(p.Seed.eval()), W, H)
	if s.get('sig') != sig or s.get('nodes') is None:
		s['sig'] = sig
		make_liquid(comp, s, W, H, 0)
		s['bar'] = None
		s['breath'] = None
	bars = float(p.Restructure.eval())
	if bars > 0:
		bar = int(beats // (4.0 * bars))
		if s.get('bar') is None:
			s['bar'] = bar
		elif bar != s['bar']:
			s['bar'] = bar
			s['next'] = True
	if s.pop('next', False):
		make_liquid(comp, s, W, H, s.get('struct', 0) + 1)
		s['breath'] = None
	nodes = s['nodes']
	every = float(p.Breathe.eval())
	if every > 0:
		br = int(beats // every)
		if br != s.get('breath'):
			s['breath'] = br
			liquid_targets(comp, s)
	else:
		for nd in nodes:
			if 'axis' in nd:
				nd['target'] = nd['base']
	L.step_springs(comp, nodes, dt)
	minpx = p.Minsize.eval() * min(W, H)
	rs = L.rects(nodes, W, H, minpx)
	if s.get('base') is None:
		copy = [dict(nd) for nd in nodes]
		for nd in copy:
			if 'axis' in nd:
				nd['cur'] = nd['target'] = nd['base']
		b = L.rects(copy, W, H, minpx)
		s['base'] = [b[i] for i in range(len(b))]
	return [rs[i] for i in range(len(rs))], s['base']


# ---- orden y selección
def ranking(comp, s, base, W, H):
	"""Celdas de la primera a la última según Order (sobre la rejilla base). En caché."""
	p = comp.par
	order = p.Order.eval()
	key = (s.get('sig'), s.get('struct', 0), order, int(p.Seed.eval()), len(base))
	if s.get('rank_key') == key:
		return s['rank']
	n = len(base)
	rng = random.Random(int(p.Seed.eval()) * 7349 + 3 + s.get('struct', 0) * 101)
	u = [rng.random() for _ in range(n)]
	asp = H / float(max(W, 1))
	def k(i):
		x0, y0, x1, y1 = base[i]
		cx, cy = (x0 + x1) * 0.5, (y0 + y1) * 0.5
		d = math.hypot(cx - 0.5, (cy - 0.5) * asp)
		if order == 'left':
			return (round(cx, 4), cy)
		if order == 'right':
			return (-round(cx, 4), cy)
		if order == 'top':
			return (round(cy, 4), cx)
		if order == 'bottom':
			return (-round(cy, 4), cx)
		if order == 'center':
			return (round(d, 4), u[i])
		if order == 'edge':
			return (-round(d, 4), u[i])
		if order == 'reading':
			return (round(cy, 2), cx)
		if order == 'diagonal':
			return (round(cx + cy * asp, 4), cx)
		return (u[i],)
	s['rank'] = sorted(range(n), key=k)
	s['rank_key'] = key
	return s['rank']


def perm(comp, n, c):
	r = list(range(n))
	random.Random(int(comp.par.Seed.eval()) * 104729 + c).shuffle(r)
	return r


def selection(comp, s, n, rank, step):
	p = comp.par
	if n == 0:
		return set()
	if p.Selmode.eval() == 'coverage':
		raw = min(max(coverage(comp), 0.0), 1.0) * n
		k = s.get('covk')
		if k is None or k > n or abs(raw - k) > 0.6:          # histéresis: no parpadea en el límite
			k = int(round(raw))
			s['covk'] = k
		sel = set(rank[:k])
	else:
		K = max(1, min(count(comp), n))
		order = p.Order.eval()
		if order == 'random':
			sel = set(random.Random(int(p.Seed.eval()) * 7919 + step).sample(range(n), K))
		else:
			m = int(math.ceil(n / float(K)))                   # ventanas de K celdas en el orden
			d = p.Stepdir.eval()
		if order == 'norepeat':
			# barajado por vueltas seguidas: todas salen antes de repetir y siempre K distintas por paso
			pos = step * K
			c = pos // n
			seq = perm(comp, n, c) + perm(comp, n, c + 1)
			sel, j = set(), pos % n
			while len(sel) < K and j < len(seq):
				sel.add(seq[j])
				j += 1
		elif order != 'random':
			if d == 'pingpong' and m > 1:
				per = 2 * (m - 1)
				w = step % per
				w = w if w < m else per - w
			else:
				w = step % m
				if d == 'backward':
					w = m - 1 - w
			sel = set(rank[w * K:w * K + K])
	if p.Invert.eval():
		sel = set(range(n)) - sel
	return sel


def seconds(comp, v):
	return v / max(bps(comp), 1e-3) if comp.par.Timeunit.eval() == 'beats' else v


def tick(comp):
	p = comp.par
	s = state(comp)
	if p.Bypass.eval():
		return
	f = absTime.frame
	df = f - s.get('frame', f - 1)
	if df <= 0 or df > 600:                               # reinicio o salto raro: un frame
		df = 1
	s['frame'] = f
	dt = df / max(project.cookRate, 1.0)                  # frames reales: con frames perdidos no se alarga
	W, H = out_res(comp)
	lc = comp.op('libclock')
	if p.Sync.eval() == 'timeline' and lc is not None:
		beats = lc.module.beats()
	else:
		beats = s.get('beats', 0.0) + dt * bps(comp)
		s['beats'] = beats
	rects, base = grid(comp, s, W, H, beats, dt)
	n = len(rects)
	rank = ranking(comp, s, base, W, H)
	every = float(p.Stepevery.eval())
	step = (int(beats // every) if every > 0 else 0) + s.get('manual', 0) + extra_steps(comp)
	if step != s.get('step'):
		s['step'] = step
		s['nsteps'] = s.get('nsteps', 0) + 1
	sel = selection(comp, s, n, rank, step)
	tg = targets(comp, s, n, sel)
	vis = s.get('vis')
	if vis is None or len(vis) != n or p.Transition.eval() == 'cut':
		vis = list(tg)
	else:
		ti, to = seconds(comp, p.Tin.eval()), seconds(comp, p.Tout.eval())
		up = dt / ti if ti > 0 else 1.0
		dn = dt / to if to > 0 else 1.0
		vis = [min(t, v + up) if t > v else max(t, v - dn) for v, t in zip(vis, tg)]
	s['vis'] = vis
	s['sel'] = sel
	rows = [[r[0], r[1], r[2], r[3], vis[i], -1, 0.0, 0.0] for i, r in enumerate(rects)]
	rows = post_cells(comp, s, rows)
	write(comp, s, rows)


def write(comp, s, rows):
	"""Solo las filas que cambian (replaceRow; con 256 filas cada frame, ~1 ms)."""
	t = comp.op('table_cells')
	n = len(rows)
	if t.numRows != n + 1 or t.numCols != len(HEADER):
		t.clear()
		t.appendRow(HEADER)
		for _ in range(n):
			t.appendRow([0] * len(HEADER))
		s['last'] = None
	last = s.get('last') or [None] * n
	cur = []
	for i, row in enumerate(rows):
		txt = ['%.6g' % v for v in row]
		if txt != last[i]:
			t.replaceRow(i + 1, txt)
		cur.append(txt)
	s['last'] = cur
'''
ud = make(textDAT, 'util', -1000, 350)
ud.par.language = 'python'
ud.text = UTIL

EXEC = '''# gm_exec: la máscara una vez por frame
def onFrameStart(frame):
	op('util').module.tick(me.parent())
	return
'''
ex = make(executeDAT, 'gm_exec', -825, 350)
ex.text = EXEC
setpar(ex, 'framestart', True)
for n in ('start', 'create', 'exit', 'frameend', 'playstatechange', 'devicechange', 'projectpresave', 'projectpostsave'):
	setpar(ex, n, False)

PE = '''# param_exec: Step, Resync, Randomize, Next Layout
import random

def onPulse(par):
	u = op('util').module
	if par.name == 'Step':
		u.step_pulse(me.parent())
	elif par.name == 'Resync':
		u.resync(me.parent())
	elif par.name == 'Randomize':
		me.parent().par.Seed = random.randint(0, 9999)
	elif par.name == 'Nextlayout':
		u.next_layout(me.parent())
	return
'''
pe = make(parameterexecuteDAT, 'param_exec', -650, 350)
pe.text = PE
setpar(pe, 'op', '..')
setpar(pe, 'pars', 'Step Resync Randomize Nextlayout')
setpar(pe, 'onpulse', True)
setpar(pe, 'valuechange', False)

# motor liquid (solo funciones puras: generate, rects, step_springs): builds/liquidgridGEN/layout_module.py
LAYOUT = '''# layout: partición guillotina del lienzo en celdas (árbol de cortes) + animación.
# Nodo interno: {'axis': 0 vertical (corta en x) | 1 horizontal (corta en y),
#               'base', 'target', 'cur', 'vel': proporciones 0..1, 'a', 'b': hijos}.
# Hoja: {'leaf': i}.
# Estado en comp.storage: lg_tree, lg_sig, lg_beats, lg_breath, lg_bar, lg_struct,
#                         lg_media, lg_morph (0..1, 1 = sin morph).
# Audio: si el COMP tiene audiomod (builds/_shared/audiomod_module.py), el nivel, los golpes y los pars
# modulados salen de ahí (pv pasa por su val; los Level → X son slots de Modulate); sin audiomod, el
# audio propio de siempre (par Audio CHOP, Level → Amount / Coverage, Hit Level).
import math
import random

N_IN = 6
MAX_CELLS = 32
HEADER = ['x0', 'y0', 'x1', 'y1', 'media', 'rot', 'invert', 'solid', 'vis', 'c1', 'c2', 'c3']
# fila 2 de la textura: vis = opacidad de la celda (Coverage), c1..c3 libres


def am(comp):
	"""El módulo audiomod del COMP, o None (versiones con el audio propio)."""
	d = comp.op('audiomod')
	return d.module if d is not None else None


_MODS = {}                                   # pars que lleva algún slot, por COMP y frame


def modset(comp, a):
	"""Pars con un slot de Modulate activo (leído una vez por frame: val() de cada par costaba ~0,25 ms)."""
	f = absTime.frame
	hit = _MODS.get(comp.path)
	if hit is not None and hit[0] == f:
		return hit[1]
	k2p = a._keys(comp)[1]
	p = comp.par
	out = set()
	for i in range(1, a.SLOTS + 1):
		if p['M%dsrc' % i].eval() != 'off':
			n = k2p.get(p['M%dtarget' % i].eval())
			if n:
				out.add(n)
	_MODS[comp.path] = (f, out)
	return out


def pv(comp, name, default):
	"""Valor de un par que no todos los módulos tienen (liquidwarpFX no tiene Assign, Rotprob…).
	Con audiomod, por su val si un slot de Modulate lleva el par (el valor modulado)."""
	p = getattr(comp.par, name, None)
	if p is None:
		return default
	a = am(comp)
	if a is None or name not in modset(comp, a):
		return p.eval()
	return a.val(comp, name)


def connected(comp):
	out = []
	for k in range(N_IN):
		try:
			if comp.inputConnectors[k].connections:
				out.append(k)
		except Exception:
			pass
	return out


def size(comp):
	if comp.par.Outres.eval() == 'custom':
		return int(comp.par.Outsize1.eval()), int(comp.par.Outsize2.eval())
	win = op('/perform')
	c = win.par.winop.eval() if win is not None else None
	if c is not None and hasattr(c.par, 'w'):
		return int(c.par.w.eval()), int(c.par.h.eval())
	return 1280, 720


# ---------------------------------------------------------------------------
# Generación
# ---------------------------------------------------------------------------
def generate(n, unevenness, minsize, splitlong, seed, W, H):
	"""Árbol con hasta n hojas. minsize = fracción del lado corto del lienzo."""
	rng = random.Random(seed)
	minpx = minsize * min(W, H)
	nodes = [{'leaf': 0}]
	leaves = {0: (0.0, 0.0, 1.0, 1.0)}          # nodo -> rect normalizado
	nleaf = 1
	tries = 0
	while nleaf < n and tries < max(400, n * 12):       # cientos de celdas necesitan más intentos
		tries += 1
		ids = list(leaves)
		areas = [(leaves[i][2] - leaves[i][0]) * W * (leaves[i][3] - leaves[i][1]) * H for i in ids]
		nid = rng.choices(ids, weights=[a * a for a in areas])[0]   # las grandes, más papeletas
		x0, y0, x1, y1 = leaves[nid]
		wpx, hpx = (x1 - x0) * W, (y1 - y0) * H
		longer = 0 if wpx >= hpx else 1
		axis = longer if rng.random() < splitlong else 1 - longer
		span = wpx if axis == 0 else hpx
		if span < 2 * minpx:
			axis = 1 - axis
			span = wpx if axis == 0 else hpx
			if span < 2 * minpx:
				continue
		lo = minpx / span
		ratio = 0.5 + (rng.random() - 0.5) * unevenness
		ratio = min(max(ratio, lo), 1.0 - lo)
		ia, ib = len(nodes), len(nodes) + 1
		nodes.append({'leaf': 0})
		nodes.append({'leaf': 0})
		nodes[nid] = {'axis': axis, 'base': ratio, 'target': ratio, 'cur': ratio, 'vel': 0.0,
					  'a': ia, 'b': ib}
		del leaves[nid]
		if axis == 0:
			xm = x0 + (x1 - x0) * ratio
			leaves[ia], leaves[ib] = (x0, y0, xm, y1), (xm, y0, x1, y1)
		else:
			ym = y0 + (y1 - y0) * ratio
			leaves[ia], leaves[ib] = (x0, y0, x1, ym), (x0, ym, x1, y1)
		nleaf += 1
	order = []
	def walk(i):
		nd = nodes[i]
		if 'axis' in nd:
			walk(nd['a'])
			walk(nd['b'])
		else:
			nd['leaf'] = len(order)
			order.append(i)
	walk(0)
	return nodes


def required(nodes, minpx, i=0, memo=None):
	"""Ancho y alto mínimos (px) que necesita la rama i para que TODAS sus hojas midan
	al menos minpx. Corte vertical: anchos se suman, alto = el mayor; horizontal, al revés."""
	if memo is None:
		memo = {}
	nd = nodes[i]
	if 'axis' not in nd:
		memo[i] = (minpx, minpx)
		return memo
	required(nodes, minpx, nd['a'], memo)
	required(nodes, minpx, nd['b'], memo)
	wa, ha = memo[nd['a']]
	wb, hb = memo[nd['b']]
	memo[i] = (wa + wb, max(ha, hb)) if nd['axis'] == 0 else (max(wa, wb), ha + hb)
	return memo


def rects(nodes, W, H, minpx, i=0, r=(0.0, 0.0, 1.0, 1.0), out=None, req=None):
	"""Rectángulos de las hojas con las proporciones actuales ('cur'), en orden de 'leaf'.
	Recorta 'cur' y 'target' con lo que necesita cada rama (no solo los hijos directos),
	así ninguna celda baja del tamaño mínimo aunque los cortes se muevan mucho."""
	if out is None:
		out = {}
	if req is None:
		req = required(nodes, minpx)
	nd = nodes[i]
	x0, y0, x1, y1 = r
	if 'axis' not in nd:
		out[nd['leaf']] = r
		return out
	k = 0 if nd['axis'] == 0 else 1
	span = (x1 - x0) * W if k == 0 else (y1 - y0) * H
	need_a, need_b = req[nd['a']][k], req[nd['b']][k]
	if span <= 0:
		lo = hi = 0.5
	elif need_a + need_b >= span:                    # no cabe: reparto proporcional
		lo = hi = need_a / (need_a + need_b)
	else:
		lo, hi = need_a / span, 1.0 - need_b / span
	nd['cur'] = min(max(nd['cur'], lo), hi)
	nd['target'] = min(max(nd['target'], lo), hi)
	t = nd['cur']
	if nd['axis'] == 0:
		xm = x0 + (x1 - x0) * t
		rects(nodes, W, H, minpx, nd['a'], (x0, y0, xm, y1), out, req)
		rects(nodes, W, H, minpx, nd['b'], (xm, y0, x1, y1), out, req)
	else:
		ym = y0 + (y1 - y0) * t
		rects(nodes, W, H, minpx, nd['a'], (x0, y0, x1, ym), out, req)
		rects(nodes, W, H, minpx, nd['b'], (x0, ym, x1, y1), out, req)
	return out


def assign(ncell, conn, mode, seed):
	"""Medio por celda (índice de entrada 0..5, -1 = bloque liso si no hay entradas)."""
	if not conn:
		return [-1] * ncell
	rng = random.Random(seed * 7919 + 13)
	if mode == 'order':
		return [conn[i % len(conn)] for i in range(ncell)]
	if mode == 'random':
		return [rng.choice(conn) for _ in range(ncell)]
	out = []                                   # shuffle: todas las entradas salen antes de repetir
	while len(out) < ncell:
		bag = list(conn)
		rng.shuffle(bag)
		out += bag
	return out[:ncell]


def struct_seed(comp, struct):
	return int(comp.par.Seed.eval()) * 1009 + struct


def make_structure(comp, struct):
	p = comp.par
	W, H = size(comp)
	seed = struct_seed(comp, struct)
	# tope = el máximo del par Cells de cada módulo (32 en grid/type, más en liquidwarpFX)
	cap = int(p.Cells.max) if p.Cells.clampMax else MAX_CELLS
	nodes = generate(min(int(p.Cells.eval()), cap), p.Balance.eval(), p.Minsize.eval(),
					 p.Splitlong.eval(), seed, W, H)
	nleaf = sum(1 for nd in nodes if 'axis' not in nd)
	comp.store('lg_tree', nodes)
	comp.store('lg_media', assign(nleaf, connected(comp), pv(comp, 'Assign', 'order'), seed))
	# sorteos fijos por celda (giro, inversión, bloque liso, 2.º color, texto): se comparan en
	# cada frame con las probabilidades del panel → cambiar una probabilidad actúa al momento
	# (el 5.º, para liquidtypeGEN, sale de otra semilla: los 4 primeros no cambian)
	# (el 5.º, texto, y el 6.º, Coverage, salen de otras semillas: los 4 primeros no cambian)
	rng = random.Random(seed * 104729 + 7)
	rng5 = random.Random(seed * 7349 + 3)
	rng6 = random.Random(seed * 5501 + 11)
	comp.store('lg_rand', [(rng.random(), rng.random(), rng.random(), rng.random(), rng5.random(),
							rng6.random()) for _ in range(nleaf)])
	comp.store('lg_struct', struct)
	comp.unstore('lg_vis')                       # la estructura nueva nace con su opacidad, sin fundido
	comp.unstore('lg_covk')


# ---------------------------------------------------------------------------
# Tablas
# ---------------------------------------------------------------------------
def write(comp, table='table_cells'):
	nodes = comp.fetch('lg_tree', None, search=False)
	media = comp.fetch('lg_media', [], search=False)
	if nodes is None:
		return
	W, H = size(comp)
	rs = rects(nodes, W, H, comp.par.Minsize.eval() * min(W, H))
	t = comp.op(table)
	if t.numRows != len(rs) + 1 or t.numCols != len(HEADER):
		t.clear()
		t.appendRow(HEADER)
		for i in range(len(rs)):
			t.appendRow([0] * len(HEADER))
	rnd = comp.fetch('lg_rand', [], search=False)
	p = comp.par
	prot, pinv, psol = pv(comp, 'Rotprob', 0.0), pv(comp, 'Invertprob', 0.0), pv(comp, 'Solidprob', 0.0)
	psec = pv(comp, 'Secondprob', 0.0)
	rows = []
	for i in range(len(rs)):
		x0, y0, x1, y1 = rs[i]
		m = media[i] if i < len(media) else -1
		ur, ui, us, ub = (tuple(rnd[i]) + (1.0,))[:4] if i < len(rnd) else (1.0, 1.0, 1.0, 1.0)
		solid = us < psol
		# columna invert: imagen invertida (Invert Chance) o, en un bloque, 2.º color (Second Color Chance)
		inv = ub < psec if (m < 0 or solid) else ui < pinv
		rows.append([x0, y0, x1, y1, m, int(ur < prot), int(inv), int(solid), 1.0, 0, 0, 0])
	# enganches opcionales: 'typeset' (liquidtypeGEN) reparte frases en la columna media
	# (100 + j); 'cellfx' (liquidwarpFX) pone el efecto de cada celda en c1..c3
	for hook in ('typeset', 'cellfx'):
		hd = comp.op(hook)
		if hd is not None:
			hd.module.apply(comp, rows, rnd)
	vis = coverage(comp, rows, rnd, W, H)
	# fila entera de una vez y como texto: con valores que cambian, celda a celda cuesta ~18 ms
	# con 256 celdas y replaceRow ~1 ms
	for i, row in enumerate(rows):
		row[8] = vis[i]
		t.replaceRow(i + 1, ['%.6g' % v for v in row])


def base_rects(comp, W, H):
	"""Celdas con los cortes en su proporción BASE (sin respiración): para decisiones que no
	deben saltar mientras las paredes se mueven (orden de Coverage, variante de texto)."""
	nodes = comp.fetch('lg_tree', None, search=False)
	if nodes is None:
		return {}
	copy = [dict(nd) for nd in nodes]
	for nd in copy:
		if 'axis' in nd:
			nd['cur'] = nd['target'] = nd['base']
	return rects(copy, W, H, comp.par.Minsize.eval() * min(W, H))


def coverage(comp, rows, rnd, W, H):
	"""Opacidad por celda. Coverage (+ Level → Coverage × nivel de audio) = fracción visible; las
	celdas se ordenan (Random por su sorteo / Small First / Large First, por el área BASE) y las
	k primeras se ven (k = Coverage × nº redondeado, con histéresis: no parpadea si Coverage
	oscila en un límite). Nunca queda una celda a medias: cada una va de 1 a 0 (o al revés) a
	ritmo lineal (Fade s). Protect Text (liquidtypeGEN): las frases son las últimas en irse.
	Left / Right / Top / Bottom (gridGEN): barrido desde ese lado del lienzo."""
	p = comp.par
	n = len(rows)
	if getattr(p, 'Coverage', None) is None or n == 0:
		return [1.0] * n
	if am(comp) is not None:                     # audio por Modulate (slot sobre Coverage)
		cov = min(max(pv(comp, 'Coverage', 1.0), 0.0), 1.0)
	else:
		lvl = comp.fetch('lg_level', 0.0, search=False) if p.Audio.eval() else 0.0
		cov = min(max(p.Coverage.eval() + pv(comp, 'Levelcoverage', 0.0) * lvl, 0.0), 1.0)
	order = p.Coverageorder.eval()
	base = base_rects(comp, W, H) if order != 'random' else {}
	protect = getattr(p, 'Protecttext', None) is not None and p.Protecttext.eval()
	def key(i):
		r = rnd[i] if i < len(rnd) else ()
		u = r[5] if len(r) > 5 else 0.5
		if order == 'random':
			k = u
		else:
			x0, y0, x1, y1 = base.get(i, rows[i][:4])
			if order in ('left', 'right', 'top', 'bottom'):
				# barrido por el lienzo (gridGEN): visibles primero las de ese lado (centro de la celda)
				c = (x0 + x1) * 0.5 if order in ('left', 'right') else (y0 + y1) * 0.5
				k = c if order in ('left', 'top') else -c
			else:
				area = (x1 - x0) * (y1 - y0)
				k = -area if order == 'small' else area    # visibles primero: grandes / pequeñas
		return (0 if (protect and rows[i][4] >= 100) else 1, k)
	ranked = sorted(range(n), key=key)
	raw = cov * n
	k = comp.fetch('lg_covk', None, search=False)
	if k is None or k > n or abs(raw - k) > 0.6:     # histéresis de ±0,6 celdas
		k = int(round(raw))
		comp.store('lg_covk', k)
	target = [0.0] * n
	for rank, i in enumerate(ranked):
		target[i] = 1.0 if rank < k else 0.0
	cur = comp.fetch('lg_vis', None, search=False)
	if cur is None or len(cur) != n:
		cur = list(target)
	else:
		step = 1.0 / max(project.cookRate, 1.0) / max(pv(comp, 'Coveragefade', 0.3), 1e-3)
		cur = [c + max(min(tg - c, step), -step) for c, tg in zip(cur, target)]
	comp.store('lg_vis', cur)
	return cur


def next_structure(comp, morph=None):
	"""Cambio de estructura: layout y reparto de medios nuevos (corte o morph)."""
	if morph is None:
		morph = comp.par.Transition.eval() == 'morph'
	if morph:
		comp.op('table_prev').copy(comp.op('table_cells'))
		comp.store('lg_morph', 0.0)
	else:
		comp.store('lg_morph', 1.0)
	old = comp.fetch('lg_tree', None, search=False) or []
	vels = [abs(nd['vel']) for nd in old if 'axis' in nd]
	momentum = sum(vels) / len(vels) if vels else 0.0
	make_structure(comp, comp.fetch('lg_struct', 0, search=False) + 1)
	# la estructura nueva nace con los cortes en su base: sus objetivos se sortean YA (si
	# esperara a la siguiente respiración se quedaría quieta un Breathe entero) y hereda el
	# impulso de la anterior (velocidad media hacia su objetivo): sin él, el muelle arranca
	# desde cero y se ve un arranque lento tras cada cambio.
	if comp.par.Animate.eval():
		nodes = comp.fetch('lg_tree', None, search=False)
		# mismo pico de audio que la respiración que acaba de empezar (o lo que va sonando desde ella)
		new_targets(comp, nodes, comp.fetch('lg_breath', 0, search=False), consume=False)
		for nd in nodes:
			if 'axis' in nd:
				nd['vel'] = momentum * (1.0 if nd['target'] >= nd['base'] else -1.0)
	write(comp)


# ---------------------------------------------------------------------------
# Animación
# ---------------------------------------------------------------------------
def signature(comp):
	p = comp.par
	return (p.Cells.eval(), round(p.Balance.eval(), 4), round(p.Minsize.eval(), 4),
			round(p.Splitlong.eval(), 4), p.Seed.eval(), pv(comp, 'Assign', 'order'), size(comp),
			tuple(connected(comp)))


def bpm(comp):
	p = comp.par
	mode = p.Sync.eval()
	if mode == 'manual':
		return max(p.Bpm.eval(), 1.0)
	if mode == 'free':
		return 60.0                              # 1 "beat" = 1 segundo
	t = op('/local/time')
	try:
		return float(t.par.tempo.eval()) if t is not None else float(comp.time.tempo)
	except Exception:
		return 120.0


def audio_level(comp):
	"""Nivel 0..1. Level: canal del CHOP tal cual. Raw: null_audio (mono → filtro → RMS → gain).
	Auto: Raw si el CHOP es de audio (> 1 kHz), Level si no."""
	p = comp.par
	if not p.Audio.eval():
		return 0.0
	c = p.Audiochop.eval()
	if c is None or not c.numChans:
		return 0.0
	mode = p.Audioinput.eval()
	if mode == 'auto':
		mode = 'raw' if c.rate > 1000 else 'level'
	try:
		if mode == 'raw':
			n = comp.op('null_audio')
			return min(max(float(n[0].eval()), 0.0), 1.0) if n is not None and n.numChans else 0.0
		name = p.Audiochan.eval().strip()
		ch = c[name] if name else c[0]
		return float(ch.eval()) if ch is not None else 0.0
	except Exception:
		return 0.0


def hit(comp, nodes):
	"""Un golpe de audio: lg_hits + 1 (lo leen typeset / cellfx), Push y New Targets on Hit."""
	hits = comp.fetch('lg_hits', 0, search=False) + 1
	comp.store('lg_hits', hits)
	rng = random.Random(struct_seed(comp, comp.fetch('lg_struct', 0, search=False)) * 17 + hits)
	push = pv(comp, 'Push', 0.0) * 3.0          # gridmaskFX no tiene Push ni Hit Targets
	for nd in nodes:
		if 'axis' in nd:
			nd['vel'] += push * (1.0 if rng.random() < 0.5 else -1.0)
	if pv(comp, 'Hittargets', False):
		new_targets(comp, nodes, 1000000 + hits)


def audio_step(comp, nodes, level):
	"""Sin audiomod. Golpe = cruce de Hit Level hacia arriba (rearme por debajo del 80 %, mínimo 0,1 s)."""
	p = comp.par
	thr = p.Hitlevel.eval()
	armed = comp.fetch('lg_armed', True, search=False)
	now = absTime.frame / max(project.cookRate, 1.0)
	last = comp.fetch('lg_lasthit', -1.0, search=False)
	if last > now:                                # de otra sesión: el reloj vuelve a 0 al abrir
		last = -1.0
	if armed and level >= thr and now - last > 0.1:
		comp.store('lg_lasthit', now)
		comp.store('lg_armed', False)
		hit(comp, nodes)
	elif level < thr * 0.8:
		comp.store('lg_armed', True)


def hit_poll(comp, nodes, a):
	"""Con audiomod: los golpes los detecta audiomod (Hit Band, Hit Level); aquí se aplican los nuevos
	desde el frame anterior (como mucho 4 de una vez). Un contador que vuelve atrás (recarga) solo se
	resincroniza."""
	if not a.hits_live(comp):
		return
	h = a.hit_count(comp)
	seen = comp.fetch('lg_hitseen', None, search=False)
	comp.store('lg_hitseen', h)
	if seen is None or h <= seen:
		return
	for _ in range(min(h - seen, 4)):
		hit(comp, nodes)


def breath_amount(comp, consume=True):
	"""Amount de una respiración nueva. El audio SUMA movimiento: se usa el PICO desde la respiración
	anterior (no el valor del instante, que puede caer entre dos bombos) y se reinicia (consume) para el
	siguiente tramo; lg_lastpeak guarda el último usado: una estructura nueva lo reutiliza (consume=False;
	si no, su primer beat iría sin audio). Con audiomod: el pico del Amount modulado si lo lleva un slot
	con una banda de audio (Min = en silencio, Max = a tope); con otra fuente (LFO, Beat…), su valor ahora.
	Sin audiomod: Amount + Level → Amount × pico de nivel."""
	a = am(comp)
	if a is not None:
		v = pv(comp, 'Amount', 0.0)
		if 'Amount' not in modset(comp, a) or a.mod_src(comp, 'Amount') not in a.BANDS:
			return v
		pk = max(v, comp.fetch('lg_apeak', 0.0, search=False))
		if consume:
			comp.store('lg_apeak', 0.0)
			comp.store('lg_lastapeak', pk)
			return pk
		return max(pk, comp.fetch('lg_lastapeak', 0.0, search=False))
	peak = comp.fetch('lg_peak', 0.0, search=False)
	if consume:
		comp.store('lg_peak', 0.0)
		comp.store('lg_lastpeak', peak)
	else:
		peak = max(comp.fetch('lg_lastpeak', 0.0, search=False), peak)
	return comp.par.Amount.eval() + pv(comp, 'Levelamount', 0.0) * peak


def new_targets(comp, nodes, breath, consume=True):
	amount = breath_amount(comp, consume)
	rng = random.Random(struct_seed(comp, comp.fetch('lg_struct', 0, search=False)) * 31 + breath)
	for nd in nodes:
		if 'axis' in nd:
			nd['target'] = nd['base'] + (rng.random() - 0.5) * amount


def step_springs(comp, nodes, dt):
	# Muelle: omega fija el tiempo de llegada (Glide); zeta < 1 rebota (Elastic).
	glide = max(pv(comp, 'Glide', 0.25), 0.02)
	omega = 4.0 / glide
	zeta = max(1.0 - pv(comp, 'Elastic', 0.3), 0.1)
	sub = max(1, int(math.ceil(dt * omega / 0.5)))   # subpasos: estable con Glide corto
	h = dt / sub
	for nd in nodes:
		if 'axis' not in nd:
			continue
		for _ in range(sub):
			acc = omega * omega * (nd['target'] - nd['cur']) - 2.0 * zeta * omega * nd['vel']
			nd['vel'] += acc * h
			nd['cur'] += nd['vel'] * h


def tick(comp):
	"""Desde exec_layout cada frame."""
	sig = signature(comp)
	if comp.fetch('lg_sig', None, search=False) != sig or comp.fetch('lg_tree', None, search=False) is None:
		comp.store('lg_sig', sig)
		comp.store('lg_morph', 1.0)
		make_structure(comp, 0)
		comp.store('lg_breath', -1)
		comp.store('lg_bar', -1)
	nodes = comp.fetch('lg_tree', None, search=False)
	p = comp.par
	dt = 1.0 / max(project.cookRate, 1.0)

	if p.Animate.eval():
		# Sync = Timeline: el reloj común de la librería (libclock), alineado con los demás módulos
		lc = comp.op('libclock')
		if p.Sync.eval() == 'timeline' and lc is not None:
			beats = lc.module.beats()
		else:
			beats = comp.fetch('lg_beats', 0.0, search=False) + dt * bpm(comp) / 60.0
		comp.store('lg_beats', beats)
		every = max(float(p.Breathe.eval()), 0.0625)          # beats; admite ¼ y ½ (gridGEN: menú)
		breath = int(beats // every)
		if breath != comp.fetch('lg_breath', -1, search=False):
			comp.store('lg_breath', breath)
			new_targets(comp, nodes, breath)
		bars = max(float(p.Restructure.eval()), 0.0)          # compases; admite ¼ y ½ (gridGEN: menú)
		if bars > 0:
			bar = int(beats // (4 * bars))
			last = comp.fetch('lg_bar', -1, search=False)
			if last < 0:
				comp.store('lg_bar', bar)
			elif bar != last:
				comp.store('lg_bar', bar)
				next_structure(comp)
				nodes = comp.fetch('lg_tree', None, search=False)
		a = am(comp)
		if a is not None:
			comp.store('lg_level', a.level(comp))
			if 'Amount' in modset(comp, a) and a.mod_src(comp, 'Amount') in a.BANDS:   # pico del Amount modulado hasta la siguiente respiración
				comp.store('lg_apeak', max(comp.fetch('lg_apeak', 0.0, search=False), pv(comp, 'Amount', 0.0)))
			hit_poll(comp, nodes, a)
		else:
			level = audio_level(comp)
			comp.store('lg_level', level)
			comp.store('lg_peak', max(comp.fetch('lg_peak', 0.0, search=False), level))
			if p.Audio.eval():
				audio_step(comp, nodes, level)
		step_springs(comp, nodes, dt)
	else:
		for nd in nodes:
			if 'axis' in nd:
				nd['target'] = nd['cur'] = nd['base']
				nd['vel'] = 0.0

	m = comp.fetch('lg_morph', 1.0, search=False)
	if m < 1.0:
		m = min(1.0, m + dt / max(pv(comp, 'Morphtime', 0.4), 0.01))
		comp.store('lg_morph', m)
	write(comp)
	st = comp.op('table_state')
	if st is not None:
		if float(st['morph', 1]) != m:
			st['morph', 1] = m
		st['beats', 1] = round(comp.fetch('lg_beats', 0.0, search=False), 3)
		st['struct', 1] = comp.fetch('lg_struct', 0, search=False)
		st['bpm', 1] = round(bpm(comp), 2)
	if getattr(p, 'Audiolevel', None) is not None:
		lv = round(comp.fetch('lg_level', 0.0, search=False), 3)
		if p.Audiolevel.eval() != lv:
			p.Audiolevel.val = lv
		h = comp.fetch('lg_hits', 0, search=False)
		if p.Hits.eval() != h:
			p.Hits.val = h
'''
ld = make(textDAT, 'layout', -475, 350)
ld.par.language = 'python'
ld.text = LAYOUT

# reloj común de la librería (Sync = Timeline): builds/_shared/libclock_module.py
LIBCLOCK = '''# libclock: reloj común de la librería para Sync = Timeline.
# Un solo contador de beats en op('/').storage['lib_clock'] = {'frame', 'beats'}: lo avanza el
# primer módulo que lo lee en cada frame (beats += frames / cookRate × tempo / 60) y todos los
# módulos en Timeline leen el mismo valor → sus golpes coinciden. Integra el tempo: no salta al
# cambiarlo (beats = absTime × tempo saltaba 16,8 beats con +0,1 BPM tras horas abiertas).
# Se inserta en cada módulo con tools/splice_module.py (bloque LIBCLOCK); fuente: este archivo.
import math

BAR = 16.0         # Resync global: la fase 0 cae en un múltiplo de 16 beats (sirve a cualquier Every)


def tempo():
	t = op('/local/time')
	try:
		return float(t.par.tempo.eval())
	except Exception:
		return 120.0


def beats():
	"""Beats del reloj común. Lee absTime.frame siempre: la expresión que lo use se recalcula cada frame."""
	f = absTime.frame
	root = op('/')
	st = root.fetch('lib_clock', None, search=False)
	bpm = tempo()
	if not isinstance(st, dict) or 'frame' not in st or 'beats' not in st:
		st = {'frame': f, 'beats': 0.0}  # desde 0: los CHOPs guardan float32 (a 23 000 beats, pasos de 0,002)
	elif st['frame'] != f:
		df = f - st['frame']
		if df < 0 or df > 600:                   # reinicio del proyecto o salto raro: un frame
			df = 1
		st['beats'] += df / max(project.cookRate, 1.0) * bpm / 60.0
		st['frame'] = f
	root.store('lib_clock', st)
	return st['beats']


def held(comp, running):
	"""Para un Constant CHOP 'beat_lib': el reloj común mientras el módulo corre; con la animación
	parada (Animate / Play off) se queda en el último valor (guardado en el storage del módulo)."""
	if running:
		b = beats()
		comp.store('lib_hold', b)
		return b
	return comp.fetch('lib_hold', 0.0, search=False)


def resync():
	"""Fase 0 AHORA para todos los módulos en Timeline (salta al siguiente múltiplo de BAR)."""
	b = beats()
	st = op('/').fetch('lib_clock', None, search=False)
	st['beats'] = (math.floor(b / BAR) + 1.0) * BAR
	op('/').store('lib_clock', st)
'''
lcd = make(textDAT, 'libclock', -300, 350)
lcd.par.language = 'python'
lcd.text = LIBCLOCK

tc = make(tableDAT, 'table_cells', -1000, -300)
if tc.numRows < 2:
	tc.clear()
	tc.appendRow(['x0', 'y0', 'x1', 'y1', 'vis', 'shape', 'rnd', 'c4'])
	tc.appendRow([0, 0, 1, 1, 0, -1, 0, 0])
dc = make(dattoCHOP, 'datto_cells', -825, -300)
setpar(dc, 'dat', 'table_cells')
setpar(dc, 'output', 'chanpercol')
setpar(dc, 'firstrow', 'names')
setpar(dc, 'firstcolumn', 'values')
ct = make(choptoTOP, 'chopto_cells', -650, -300)
setpar(ct, 'chop', 'datto_cells')
setpar(ct, 'dataformat', 'rgba')                   # 8 canales → 2 filas: x0 y0 x1 y1 · vis shape rnd c4
setpar(ct, 'format', 'rgba32float')
nc = make(nullTOP, 'null_cells', -475, -300)
nc.inputConnectors[0].connect(ct)

# ---------------------------------------------------------------------------
# 3. Mapa de celdas (como gridGEN): Render de quads instanciados con el índice de celda + 1 por píxel
# ---------------------------------------------------------------------------
U = "op('util').module."
P = 'parent().par.'
ID_V = """// ids: quad de la celda i (TDInstanceID) a partir de la fila 0 de la textura de celdas
uniform sampler2D sCells;
flat out int vId;
void main() {
	int i = TDInstanceID();
	vec4 r = texelFetch(sCells, ivec2(i, 0), 0);              // x0 y0 x1 y1, 0..1 arriba-izquierda
	vec2 q = mix(r.xy, r.zw, TDPos().xy + 0.5);
	vId = i;
	gl_Position = vec4(q.x * 2.0 - 1.0, 1.0 - q.y * 2.0, 0.0, 1.0);
}
"""
ID_P = """flat in int vId;
out vec4 oFragColor;
void main() {
	oFragColor = vec4(float(vId) + 1.0, 0.0, 0.0, 1.0);       // 0 = sin celda
}
"""
idv = make(textDAT, 'ids_vertex', -1000, -600)
idv.par.language = 'glsl'
idv.text = ID_V
idp = make(textDAT, 'ids_pixel', -825, -600)
idp.par.language = 'glsl'
idp.text = ID_P
mt = make(glslMAT, 'ids_mat', -650, -600)
setpar(mt, 'vdat', 'ids_vertex')
setpar(mt, 'pdat', 'ids_pixel')
mt.seq.sampler.numBlocks = 1
setpar(mt, 'sampler0name', 'sCells')
setpar(mt, 'sampler0top', 'null_cells')
setpar(mt, 'depthtest', False)
setpar(mt, 'depthwriting', False)
setpar(mt, 'cullface', 'neither')
for d in list(mt.docked):
	d.destroy()
geo = make(geometryCOMP, 'ids_geo', -475, -600)
for o_ in list(geo.children):
	if o_.name != 'quad':
		o_.destroy()
qd = geo.op('quad') or geo.create(rectangleSOP, 'quad')
setpar(qd, 'sizex', 1.0)
setpar(qd, 'sizey', 1.0)
qd.render = qd.display = True
setpar(geo, 'material', 'ids_mat')
setpar(geo, 'instancing', True)
setpar(geo, 'instancecountmode', 'manual')
setexpr(geo, 'numinstances', "max(op('table_cells').numRows - 1, 1)")
cam = make(cameraCOMP, 'ids_cam', -475, -750)
rd = make(renderTOP, 'ids_cells', -300, -600)
setpar(rd, 'geometry', 'ids_geo')
setpar(rd, 'camera', 'ids_cam')
setpar(rd, 'lights', '')
setpar(rd, 'bgcolora', 0.0)
setpar(rd, 'outputresolution', 'custom')
setexpr(rd, 'resolutionw', U + 'out_res(parent())[0]')
setexpr(rd, 'resolutionh', U + 'out_res(parent())[1]')
setpar(rd, 'antialias', 'aa1')
setpar(rd, 'format', 'mono16float')                # índices enteros exactos hasta 2 048

# ---------------------------------------------------------------------------
# 4. Shader
# ---------------------------------------------------------------------------
MASK = '''// glsl_mask: la imagen solo dentro de la forma de las celdas visibles (premultiplicado).
// Entradas: 0 = imagen, 1 = celdas (fila 0: x0 y0 x1 y1, 0..1 arriba-izq; fila 1: vis, forma (−1 = la del
// panel), rnd, c4), 2 = mapa de celdas (índice + 1). Buffer 0 = imagen, buffer 1 = máscara.
uniform vec4 uShape;    // x forma (0 rect, 1 rounded, 2 circle, 3 triangle, 4 diamond, 5 cross, 6 x), y fit (0 cell, 1 square), z size, w thickness
uniform vec4 uShape2;   // x roundness, y rotation (rad), z softness (px), w gap (px)
uniform vec4 uLook;     // x hidden (0 transparent, 1 color, 2 dim), y dim, z transition (0 cut, 1 fade, 2 grow), w hay entrada
uniform vec4 uBg;       // color de fondo (recto)
layout(location = 0) out vec4 fragColor;
layout(location = 1) out vec4 fragMask;

float SdBox(vec2 p, vec2 b)
{
	vec2 d = abs(p) - b;
	return length(max(d, 0.0)) + min(max(d.x, d.y), 0.0);
}
float SdSeg(vec2 p, vec2 a, vec2 b)
{
	vec2 pa = p - a, ba = b - a;
	float h = clamp(dot(pa, ba) / dot(ba, ba), 0.0, 1.0);
	return length(pa - ba * h);
}
float SdTri(vec2 p, vec2 p0, vec2 p1, vec2 p2)
{
	vec2 e0 = p1 - p0, e1 = p2 - p1, e2 = p0 - p2;
	vec2 v0 = p - p0, v1 = p - p1, v2 = p - p2;
	vec2 q0 = v0 - e0 * clamp(dot(v0, e0) / dot(e0, e0), 0.0, 1.0);
	vec2 q1 = v1 - e1 * clamp(dot(v1, e1) / dot(e1, e1), 0.0, 1.0);
	vec2 q2 = v2 - e2 * clamp(dot(v2, e2) / dot(e2, e2), 0.0, 1.0);
	float s = sign(e0.x * e2.y - e0.y * e2.x);
	vec2 d = min(min(vec2(dot(q0, q0), s * (v0.x * e0.y - v0.y * e0.x)),
					 vec2(dot(q1, q1), s * (v1.x * e1.y - v1.y * e1.x))),
					 vec2(dot(q2, q2), s * (v2.x * e2.y - v2.y * e2.x)));
	return -sqrt(d.x) * sign(d.y);
}
float SdRhombus(vec2 p, vec2 b)
{
	p = abs(p);
	vec2 a = b - 2.0 * p;
	float h = clamp((a.x * b.x - a.y * b.y) / dot(b, b), -1.0, 1.0);
	float d = length(p - 0.5 * b * vec2(1.0 - h, 1.0 + h));
	return d * sign(p.x * b.y + p.y * b.x - b.x * b.y);
}

// distancia con signo (px) a la forma k de semiejes b, p en px desde el centro (Y hacia arriba)
float Shape(int k, vec2 p, vec2 b)
{
	float m = min(b.x, b.y);
	float t = max(uShape.w, 0.0) * m;                          // medio grosor del brazo
	if (k == 0) return SdBox(p, b);
	if (k == 1) { float r = clamp(uShape2.x, 0.0, 1.0) * m; return SdBox(p, b - r) - r; }
	if (k == 2) return (length(p / max(b, vec2(1e-3))) - 1.0) * m;          // elipse (círculo con Fit Square)
	if (k == 3) return SdTri(p, vec2(0.0, b.y), vec2(-b.x, -b.y), vec2(b.x, -b.y));
	if (k == 4) return SdRhombus(p, b);
	if (k == 5) return min(SdBox(p, vec2(b.x, t)), SdBox(p, vec2(t, b.y)));
	float x = min(SdSeg(p, -b, b), SdSeg(p, vec2(-b.x, b.y), vec2(b.x, -b.y))) - t;
	return max(x, SdBox(p, b));                                 // X: las diagonales, recortadas a la caja
}

void main()
{
	vec2 res = uTDOutputInfo.res.zw;
	vec2 fc = gl_FragCoord.xy;
	vec4 img = uLook.w > 0.5 ? texture(sTD2DInputs[0], vUV.st) : vec4(0.0);
	float m = 0.0;
	int i = int(texelFetch(sTD2DInputs[2], ivec2(fc), 0).r + 0.5) - 1;
	if (i >= 0 && i < textureSize(sTD2DInputs[1], 0).x)
	{
		vec4 r = texelFetch(sTD2DInputs[1], ivec2(i, 0), 0);
		vec4 c = texelFetch(sTD2DInputs[1], ivec2(i, 1), 0);
		float vis = clamp(c.x, 0.0, 1.0);
		if (vis > 0.0)
		{
			vec2 px = vec2(fc.x, res.y - fc.y);                // arriba-izquierda, como la tabla
			float g = max(uShape2.w, 0.0);
			vec2 c0 = r.xy * res + 0.5 * g;
			vec2 cs = (r.zw - r.xy) * res - g;
			if (cs.x > 0.5 && cs.y > 0.5)
			{
				vec2 q = px - (c0 + 0.5 * cs);
				q.y = -q.y;                                     // Y hacia arriba (el triángulo apunta arriba)
				float a = uShape2.y, cs_ = cos(a), sn = sin(a);
				q = vec2(cs_ * q.x + sn * q.y, -sn * q.x + cs_ * q.y);
				vec2 b = uShape.y > 0.5 ? vec2(0.5 * min(cs.x, cs.y)) : 0.5 * cs;
				float sz = clamp(uShape.z, 0.0, 1.0);
				int tr = int(uLook.z + 0.5);
				if (tr == 2) sz *= vis;                         // Grow: la forma crece desde el centro
				b *= sz;
				int k = c.y >= 0.0 ? int(c.y + 0.5) : int(uShape.x + 0.5);
				if (b.x > 0.05 && b.y > 0.05)
				{
					float d = Shape(k, q, b);
					m = clamp(0.5 - d / max(uShape2.z, 0.7), 0.0, 1.0);
					d = SdBox(px - (c0 + 0.5 * cs), 0.5 * cs);  // nunca fuera de su celda (con giro)
					m *= clamp(0.5 - d, 0.0, 1.0);
				}
				if (tr != 2) m *= vis;                          // Cut / Fade (vis < 1 también en Trail)
			}
		}
	}
	int hid = int(uLook.x + 0.5);
	vec4 h = hid == 0 ? vec4(0.0) : hid == 1 ? vec4(uBg.rgb * uBg.a, uBg.a) : img * uLook.y;
	fragColor = TDOutputSwizzle(mix(h, img, m));
	fragMask = TDOutputSwizzle(vec4(m));
}
'''
i1 = make(inTOP, 'in1', -1000, 0)
sd = make(textDAT, 'glsl_mask_shader', -100, 150)
sd.par.language = 'glsl'
sd.text = MASK
g = make(glslmultiTOP, 'glsl_mask', -100, 0)
g.inputConnectors[0].connect(i1)
g.inputConnectors[1].connect(nc)
g.inputConnectors[2].connect(rd)
setpar(g, 'pixeldat', 'glsl_mask_shader')
setpar(g, 'computedat', '')
setpar(g, 'numcolorbufs', 2)
setpar(g, 'outputresolution', 'custom')
setexpr(g, 'resolutionw', U + 'out_res(parent())[0]')
setexpr(g, 'resolutionh', U + 'out_res(parent())[1]')
setexpr(g, 'format', "'useinput' if %shas_input(parent()) else 'rgba8fixed'" % U)
setpar(g, 'inputextenduv', 'hold')

def uniforms(top, items):
	top.seq.vec.numBlocks = len(items)
	for i, (uname, exprs) in enumerate(items):
		setpar(top, 'vec%dname' % i, uname)
		for cn in 'xyzw':
			pv = getattr(top.par, 'vec%dvalue%s' % (i, cn))
			pv.mode = ParMode.CONSTANT
			pv.val = 0
		for cn, e in zip('xyzw', exprs):
			if e is not None:
				setexpr(top, 'vec%dvalue%s' % (i, cn), e)

uniforms(g, [
	('uShape', ("%r.index(%sShape.eval())" % (SHAPES, P), "1.0 if %sFit.eval() == 'square' else 0.0" % P, P + 'Size', P + 'Thickness')),
	('uShape2', (P + 'Roundness', P + 'Rotation * 0.0174532925', P + 'Softness', P + 'Gap')),
	('uLook', ("%r.index(%sHidden.eval())" % (HIDDEN, P), P + 'Dim', "%r.index(%sTransition.eval())" % (TRANS, P),
			   'float(%shas_input(parent()))' % U)),
	('uBg', (P + 'Backgroundr', P + 'Backgroundg', P + 'Backgroundb', P + 'Backgrounda')),
])
for d in list(g.docked):
	if d is not sd:
		d.destroy()
sd.dock = g
info = make(infoDAT, 'glsl_mask_info', 75, 150)
setpar(info, 'op', 'glsl_mask')

nf = make(nullTOP, 'null_fx', 75, 0)
nf.inputConnectors[0].connect(g)
ms = make(renderselectTOP, 'mask_sel', 75, -150)
setpar(ms, 'top', 'glsl_mask')
if getattr(ms.par, 'bufferindex', None) is not None:
	setpar(ms, 'bufferindex', 1)
else:
	setpar(ms, 'colorbufindex', 1)
nm = make(nullTOP, 'null_mask', 250, -150)
nm.inputConnectors[0].connect(ms)
o2 = make(outTOP, 'out2', 425, -150)
o2.inputConnectors[0].connect(nm)
o2.par.label = 'mask'

cr = make(crossTOP, 'cross1', 250, 0)
cr.inputConnectors[0].connect(i1)
cr.inputConnectors[1].connect(nf)
setexpr(cr, 'cross', P + 'Drywet')
setpar(cr, 'outputresolution', 'custom')           # sin entrada, in1 no manda la resolución
setexpr(cr, 'resolutionw', U + 'out_res(parent())[0]')
setexpr(cr, 'resolutionh', U + 'out_res(parent())[1]')
sw = make(switchTOP, 'switch1', 425, 0)
sw.inputConnectors[0].connect(cr)
sw.inputConnectors[1].connect(i1)
setexpr(sw, 'index', 'int(%sBypass)' % P)
o = make(outTOP, 'out1', 600, 0)
o.inputConnectors[0].connect(sw)
o.par.label = 'image'
comp.par.opviewer = './out1'
comp.showCustomOnly = True
op('util').module.STATE.pop(comp.path, None)       # rehacer la rejilla con el código nuevo
print('build1: hecho')
