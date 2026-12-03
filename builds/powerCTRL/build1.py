# powerCTRL — build1: lista de módulos, Sleep / Bypass, escenas y out1 (fase 1)
# Ejecutar DENTRO del COMP (Text DAT build1 → Run Script). Idempotente; conserva los valores y la lista de módulos.
#
#   Lista = secuencia Mod (página Modules): Target (módulo hermano), Mode (Auto / Sleep / Bypass), Awake, S1…S8
#   (despierto en cada escena), Status (solo lectura), Up, Down, Delete.
#   list_exec (Parameter Execute del propio módulo) → util.on_change / on_pulse → util.schedule → util.apply
#   apply: Sleep = allowCooking Off del COMP (no cocina nada dentro); Bypass = su par Bypass On (se devuelve el
#   valor que tenía al despertarlo). Lo que se ha tocado, en storage['pw_managed'] (ruta → cómo y valor original).
#   start (Execute): onStart / onCreate → on_start; cada 30 frames → check (lista, cables y estado real)
#   state (Constant CHOP: scene + un canal por módulo, 1 despierto / 0 en reposo) → null_out → out1

comp = me.parent()
VERSION = '0.1.0'
NSC = 8                                          # escenas como mucho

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

def text_dat(name, x, y, txt):
	d = make(textDAT, name, x, y)
	d.text = txt
	setpar(d, 'language', 'python')
	return d

def num(pg, kind, name, label, default, lo, hi, clamp=(False, False), cmin=None, cmax=None):
	p = (pg.appendFloat if kind == 'f' else pg.appendInt)(name, label=label)[0]
	p.normMin, p.normMax = lo, hi
	p.clampMin, p.clampMax = clamp
	if clamp[0]:
		p.min = lo if cmin is None else cmin
	if clamp[1]:
		p.max = hi if cmax is None else cmax
	p.default = p.val = default
	return p

def menu(pg, name, label, names, labels, default):
	p = pg.appendMenu(name, label=label)[0]
	p.menuNames, p.menuLabels = names, labels
	p.default = p.val = default
	return p

def toggle(pg, name, label, default=False):
	p = pg.appendToggle(name, label=label)[0]
	p.default = p.val = default
	return p

def text(pg, name, label, default='', ro=False):
	p = pg.appendStr(name, label=label)[0]
	p.default = p.val = default
	p.readOnly = ro
	return p

# ---------------------------------------------------------------------------
# 1. Parámetros (la lista de módulos se guarda aparte: son datos del autor)
# ---------------------------------------------------------------------------
PAGES = ('Modules', 'Scenes', 'Control', 'About')
ROWF = ['target', 'mode', 'awake'] + ['s%d' % i for i in range(1, NSC + 1)]

saved = {}
for pg in comp.customPages:
	if pg.name in PAGES:
		for p in pg.pars:
			if p.readOnly or p.sequenceBlock is not None or p.style in ('Pulse', 'Momentary', 'Header', 'Sequence'):
				continue
			saved[p.name] = (p.mode, p.expr, p.val)
rows = []
seq = getattr(comp.seq, 'Mod', None)
if seq is not None:
	for k in range(seq.numBlocks):
		row = {}
		for f in ROWF:
			p = getattr(comp.par, 'Mod%d%s' % (k, f), None)
			row[f] = p.eval() if p is not None else None
		if row.get('target'):
			rows.append(row)
for pg in list(comp.customPages):
	if pg.name in PAGES:
		pg.destroy()

pg = comp.appendCustomPage('Modules')
p = menu(pg, 'Addmodule', 'Add Module', ['add'], ['Add…'], 'add')
pg.appendPulse('Addselected', label='Add Selected')
p = pg.appendPulse('Clearall', label='Clear List (wakes all)')[0]
p = pg.appendSequence('Mod', label='Module')[0]
p.startSection = True
pg.appendStr('Target', label='Target (module)')
menu(pg, 'Mode', 'Mode', ['auto', 'sleep', 'bypass'],
	 ['Auto', 'Sleep (stop cooking)', 'Bypass (module Bypass)'], 'auto')
toggle(pg, 'Awake', 'Awake', True)
for i in range(1, NSC + 1):
	p = toggle(pg, 'S%d' % i, 'In Scene %d' % i, True)
	p.enableExpr = 'me.par.Scenes >= %d' % i
text(pg, 'Status', 'Status', '', ro=True)
pg.appendPulse('Up', label='Move Up')
pg.appendPulse('Down', label='Move Down')
pg.appendPulse('Delete', label='Delete (wakes it)')
comp.seq.Mod.blockSize = 3 + NSC + 1 + 3
comp.seq.Mod.numBlocks = max(len(rows), 1)       # una secuencia tiene al menos 1 bloque: vacío = sin módulos
if not rows:
	for f, v in (('target', ''), ('mode', 'auto'), ('awake', True)):
		setpar(comp, 'Mod0' + f, v)
	for i in range(1, NSC + 1):
		setpar(comp, 'Mod0s%d' % i, True)
for k, row in enumerate(rows):
	for f in ROWF:
		p = getattr(comp.par, 'Mod%d%s' % (k, f), None)
		if p is None or row.get(f) is None:
			continue
		try:
			if p.isMenu and str(row[f]) not in p.menuNames:
				print('restore: módulo', k, f, repr(row[f]), 'ya no es válido')
			else:
				p.val = row[f]
		except Exception as e:
			print('restore: AVISO, módulo', k, f, e)

pg = comp.appendCustomPage('Scenes')
num(pg, 'i', 'Scenes', 'Scenes', 3, 2, NSC, (True, True))
menu(pg, 'Scene', 'Scene', ['manual'] + [str(i) for i in range(1, NSC + 1)],
	 ['Manual'] + ['%d · Scene %d' % (i, i) for i in range(1, NSC + 1)], 'manual')
p = pg.appendPulse('Prev', label='Prev Scene')[0]
p.startSection = True
pg.appendPulse('Next', label='Next Scene')
for i in range(1, NSC + 1):
	p = pg.appendPulse('Go%d' % i, label='Go Scene %d' % i)[0]
	p.enableExpr = 'me.par.Scenes >= %d' % i
	if i == 1:
		p.startSection = True
for i in range(1, NSC + 1):
	p = text(pg, 'Scenename%d' % i, 'Scene %d Name' % i, 'Scene %d' % i)
	p.enableExpr = 'me.par.Scenes >= %d' % i
	if i == 1:
		p.startSection = True

pg = comp.appendCustomPage('Control')
toggle(pg, 'Enable', 'Enable', True)
pg.appendPulse('Allon', label='All On (wake all)')
menu(pg, 'Onstart', 'On Start', ['restore', 'allon'], ['Restore Saved State', 'All On'], 'restore')
p = text(pg, 'Info', 'Info', '', ro=True)
p.startSection = True
p = pg.appendInt('Count', label='Modules')[0]
p.readOnly = True

pg = comp.appendCustomPage('About')
for name, label, val in (('Version', 'Version', VERSION),
						 ('Module', 'Module', 'powerCTRL · Módulo 54 · CTRL'),
						 ('Docs', 'Docs', 'docs/modulos/powerCTRL_documentacion.md')):
	text(pg, name, label, val, ro=True)

for name, (mode, expr, val) in saved.items():
	p = getattr(comp.par, name, None)
	if p is None:
		continue
	try:
		if mode == ParMode.EXPRESSION:
			p.expr = expr
			p.mode = mode
		elif p.isMenu and name not in ('Scene', 'Addmodule') and str(val) not in p.menuNames:
			print('restore: %s=%r ya no es válido, queda %r' % (name, val, p.val))
		else:
			p.val = val                          # Scene: el menú se rehace con util.labels
	except Exception as e:
		print('restore: AVISO', name, e)
print('build1: parámetros OK (%d módulos)' % len(rows))

# ---------------------------------------------------------------------------
# 2. Lógica (util). Sin comillas triples ni barras invertidas dentro.
# ---------------------------------------------------------------------------
UTIL = r'''# powerCTRL util — fase 1: lista, Sleep / Bypass, escenas y out1. Todo por evento (cambio de un par, pulso) y una
# revisión cada 30 frames (bloques nuevos de la secuencia, cables, módulos renombrados o tocados a mano).
import re

NSC = 8
F = ['target', 'mode', 'awake'] + ['s%d' % i for i in range(1, NSC + 1)]
PROTECT = ('CTRL', 'OUT', 'XPORT', 'MIX')        # Auto no los duerme: otros leen de ellos o son la salida
STATE = {}                                       # por ruta del COMP: apply pendiente, última clave de check
APPLY_HOOKS = []                                 # funciones (comp) que corren al final de cada apply (build2: tile)


def state(comp):
	return STATE.setdefault(comp.path, {})


def info(comp, msg):
	if comp.par.Info.eval() != msg:
		comp.par.Info.val = msg


# ---- la lista (secuencia Mod)
def nrows(comp):
	n = comp.seq.Mod.numBlocks
	if n == 1 and not comp.par.Mod0target.eval():
		return 0
	return n


def get_row(comp, k):
	d = {}
	for f in F:
		p = getattr(comp.par, 'Mod%d%s' % (k, f), None)
		d[f] = p.eval() if p is not None else None
	return d


def set_row(comp, k, d):
	for f, v in d.items():
		p = getattr(comp.par, 'Mod%d%s' % (k, f), None)
		if p is not None and v is not None and p.eval() != v:
			p.val = v


def empty_row():
	d = {'target': '', 'mode': 'auto', 'awake': True}
	for i in range(1, NSC + 1):
		d['s%d' % i] = True
	return d


def base(comp):
	return comp.parent()


def category(o):
	m = re.findall('(XPORT|CTRL|GEN|MIX|OUT|FX|3D)', o.name)
	return m[-1] if m else ''


def forbidden(comp, o):
	"""Ni el propio powerCTRL ni un COMP que lo contenga (se dormiría a sí mismo)."""
	return o.path == comp.path or comp.path.startswith(o.path + '/') or 'powerCTRL' in o.tags


def target_of(comp, name):
	if not name:
		return None
	o = base(comp).op(name)
	if o is None or not o.isCOMP or forbidden(comp, o):
		return None
	return o


def candidates(comp):
	out = []
	for o in base(comp).children:
		if o.isCOMP and not forbidden(comp, o):
			out.append(o)
	out.sort(key=lambda o: (category(o) == '', o.name.lower()))   # los de la librería primero
	return out


def refresh_menu(comp):
	listed = set(get_row(comp, k)['target'] for k in range(nrows(comp)))
	names, labels = ['add'], ['Add…']
	for o in candidates(comp):
		if o.name in listed:
			continue
		names.append(o.name)
		c = category(o)
		labels.append(o.name + ('  (protected in Auto)' if c in PROTECT else ''))
	p = comp.par.Addmodule
	if list(p.menuNames) != names or list(p.menuLabels) != labels:
		p.menuNames, p.menuLabels = names, labels
	if p.eval() != 'add':
		p.val = 'add'


def labels(comp):
	n = int(comp.par.Scenes.eval())
	names = ['manual'] + [str(i) for i in range(1, n + 1)]
	labs = ['Manual'] + ['%d · %s' % (i, getattr(comp.par, 'Scenename%d' % i).eval() or 'Scene %d' % i)
						 for i in range(1, n + 1)]
	p = comp.par.Scene
	cur = p.eval()
	if list(p.menuNames) != names or list(p.menuLabels) != labs:
		p.menuNames, p.menuLabels = names, labs
		if cur not in names:
			p.val = 'manual'
		elif p.eval() != cur:
			p.val = cur


def add_row(comp, o):
	for k in range(nrows(comp)):
		if get_row(comp, k)['target'] == o.name:
			info(comp, 'already in the list: %s' % o.name)
			return False
	k = nrows(comp)
	if k >= comp.seq.Mod.numBlocks:
		comp.seq.Mod.numBlocks = k + 1           # si no, reutiliza el bloque vacío
	d = empty_row()
	d['target'] = o.name
	set_row(comp, k, d)
	return True


def add_selected(comp):
	n = 0
	for o in base(comp).selectedChildren:
		if o.isCOMP and not forbidden(comp, o) and add_row(comp, o):
			n += 1
	info(comp, 'added %d selected module%s' % (n, '' if n == 1 else 's'))
	schedule(comp)


def delete_row(comp, k):
	n = nrows(comp)
	for j in range(k, n - 1):                    # desplaza los de detrás y quita el último
		set_row(comp, j, get_row(comp, j + 1))
	if n > 1:
		comp.seq.Mod.numBlocks = n - 1
	else:
		set_row(comp, 0, empty_row())            # el último: queda el bloque vacío
	schedule(comp)                               # apply despierta lo que ya no está en la lista


def move_row(comp, k, dk):
	j = k + dk
	if k >= nrows(comp) or j < 0 or j >= nrows(comp):
		return
	a, b = get_row(comp, k), get_row(comp, j)
	set_row(comp, k, b)
	set_row(comp, j, a)
	schedule(comp)


def clear_all(comp):
	comp.seq.Mod.numBlocks = 1
	set_row(comp, 0, empty_row())
	info(comp, 'list cleared: all modules awake')
	schedule(comp)


# ---- escenas
def cur_scene(comp):
	s = comp.par.Scene.eval()
	return 0 if s == 'manual' else int(s)


def go_scene(comp, n):
	"""Pone Awake de cada fila según su casilla de la escena n (0 = Manual: no toca nada)."""
	if n < 1 or n > int(comp.par.Scenes.eval()):
		return
	if comp.par.Scene.eval() != str(n):
		comp.par.Scene.val = str(n)
	for k in range(nrows(comp)):
		v = bool(getattr(comp.par, 'Mod%ds%d' % (k, n)).eval())
		p = getattr(comp.par, 'Mod%dawake' % k)
		if bool(p.eval()) != v:
			p.val = v
	schedule(comp)


def step_scene(comp, d):
	n = int(comp.par.Scenes.eval())
	s = cur_scene(comp)
	if s == 0:
		s = 1 if d > 0 else n
	else:
		s = (s - 1 + d) % n + 1
	go_scene(comp, s)


def all_on(comp):
	comp.par.Scene.val = 'manual'
	for k in range(nrows(comp)):
		p = getattr(comp.par, 'Mod%dawake' % k)
		if not p.eval():
			p.val = True
	info(comp, 'all on')
	schedule(comp)


# ---- aplicar
def schedule(comp):
	s = state(comp)
	if s.get('pending'):
		return
	s['pending'] = True
	run("args[0].op('util').module.apply(args[0])", comp, delayFrames=1)


def resolve(comp, o, mode):
	"""Cómo se pone en reposo este módulo: ('sleep' | 'bypass' | 'none', motivo)."""
	hasb = getattr(o.par, 'Bypass', None) is not None
	if mode == 'sleep':
		return 'sleep', ''
	if mode == 'bypass':
		return ('bypass', '') if hasb else ('none', 'no Bypass parameter')
	c = category(o)
	if c in PROTECT:
		return 'none', 'protected (%s): use Mode Sleep to force' % c
	feeds = [x for x in consumers(o) if category(x) != 'MIX']
	if not feeds:
		return 'sleep', ''                       # va a un MIX o a nada: dormido, la capa queda vacía
	if hasb:
		return 'bypass', ''                      # FX en mitad de una cadena: la imagen sigue pasando
	return 'sleep', ''


def consumers(o):
	out = []
	for oc in o.outputConnectors:
		for c in oc.connections:
			x = c.owner
			if x.path != o.path and x not in out:
				out.append(x)
	return out


def undo(o, prev):
	if prev.get('how') == 'sleep':
		o.allowCooking = True
	elif prev.get('how') == 'bypass':
		p = getattr(o.par, 'Bypass', None)
		if p is not None and p.mode == ParMode.CONSTANT:
			p.val = prev.get('orig', False)


def apply(comp):
	s = state(comp)
	s['pending'] = False
	man = dict(comp.fetch('pw_managed', {}))
	enabled = bool(comp.par.Enable.eval())
	seen = {}
	res = []                                     # (k, op o None, cómo, despierto, motivo)
	for k in range(nrows(comp)):
		d = get_row(comp, k)
		o = target_of(comp, d['target'])
		if o is None:
			why = 'not found' if d['target'] else 'empty'
			if d['target'] and base(comp).op(d['target']) is not None:
				why = 'not allowed (powerCTRL or its parent)'
			res.append((k, None, 'none', True, why))
			continue
		if o.path in seen:
			res.append((k, o, 'none', True, 'duplicate of row %d' % (seen[o.path] + 1)))
			continue
		seen[o.path] = k
		how, why = resolve(comp, o, d['mode'])
		awake = (not enabled) or bool(d['awake']) or how == 'none'
		if how == 'bypass' and not awake and o.par.Bypass.mode != ParMode.CONSTANT:
			how, why, awake = 'none', 'Bypass is driven by an expression or export', True
		prev = man.get(o.path)
		if prev is not None and (awake or prev.get('how') != how):
			undo(o, prev)
			man.pop(o.path, None)
		if not awake:
			if how == 'sleep':
				man[o.path] = {'how': 'sleep'}
				if o.allowCooking:
					o.allowCooking = False
			elif how == 'bypass':
				if o.path not in man:
					man[o.path] = {'how': 'bypass', 'orig': bool(o.par.Bypass.eval())}
				if not o.par.Bypass.eval():
					o.par.Bypass.val = True
		res.append((k, o, how, awake, why))
	for path, prev in list(man.items()):         # ya no están en la lista (borrados, renombrados): despertarlos
		if path not in seen:
			o = op(path)
			if o is not None:
				undo(o, prev)
			man.pop(path, None)
	comp.store('pw_managed', man)
	write_status(comp, res)
	write_out(comp, res)
	s['key'] = key(comp)
	s['res'] = [(k, None if o is None else o.path, how, awake, why) for k, o, how, awake, why in res]
	for h in APPLY_HOOKS:                        # build2: el tile
		h(comp)


def write_status(comp, res):
	nawake = nsleep = nbyp = 0
	for k, o, how, awake, why in res:
		if o is None:
			txt = why.upper() if why != 'empty' else ''
		else:
			if how == 'none':
				txt = 'AWAKE'
			elif awake:
				txt = 'AWAKE · rests by %s' % how
			elif how == 'sleep':
				txt = 'ASLEEP'
			else:
				txt = 'BYPASSED'
			if awake:
				nawake += 1
			elif how == 'sleep':
				nsleep += 1
			else:
				nbyp += 1
			if not awake and how == 'sleep':
				black = [x.name for x in consumers(o) if x.allowCooking and category(x) != 'MIX']
				if black:
					why = (why + ' · ' if why else '') + 'black into ' + ', '.join(black)
			if why:
				txt += ' · ' + why
		p = getattr(comp.par, 'Mod%dstatus' % k)
		if p.eval() != txt:
			p.val = txt
	n = sum(1 for r in res if r[1] is not None)
	if comp.par.Count.eval() != n:
		comp.par.Count.val = n
	sc = cur_scene(comp)
	scene = 'Manual' if sc == 0 else (getattr(comp.par, 'Scenename%d' % sc).eval() or 'Scene %d' % sc)
	off = '' if comp.par.Enable.eval() else ' · Enable Off: all awake'
	info(comp, '%s · %d awake · %d asleep · %d bypassed%s' % (scene, nawake, nsleep, nbyp, off))


def chan_name(name, used):
	c = re.sub('[^A-Za-z0-9_]', '_', name) or 'module'
	if c[0].isdigit():
		c = 'm_' + c
	b, i = c, 2
	while c in used:
		c = '%s_%d' % (b, i)
		i += 1
	used.add(c)
	return c


def write_out(comp, res):
	chans = [('scene', float(cur_scene(comp)))]
	used = set(['scene'])
	for k, o, how, awake, why in res:
		if o is None:
			continue
		chans.append((chan_name(o.name, used), 1.0 if awake else 0.0))
	c = comp.op('state')
	if c.seq.const.numBlocks != len(chans):
		c.seq.const.numBlocks = len(chans)
	for i, (n, v) in enumerate(chans):
		pn, pv = getattr(c.par, 'const%dname' % i), getattr(c.par, 'const%dvalue' % i)
		if pn.eval() != n:
			pn.val = n
		if pv.eval() != v:
			pv.val = v


# ---- vigilancia (cada 30 frames): bloques nuevos (#462), cables, renombres y cambios a mano del cooking / Bypass
def key(comp):
	parts = [comp.seq.Mod.numBlocks]
	for k in range(nrows(comp)):
		o = target_of(comp, get_row(comp, k)['target'])
		if o is None:
			parts.append(None)
			continue
		b = getattr(o.par, 'Bypass', None)
		parts.append((o.path, o.allowCooking, None if b is None else bool(b.eval()),
					  tuple(x.path for x in consumers(o))))
	return tuple(parts)


def check(comp):
	refresh_menu(comp)
	s = state(comp)
	if not s.get('pending') and key(comp) != s.get('key'):
		schedule(comp)


def on_start(comp):
	refresh_menu(comp)
	labels(comp)
	if comp.par.Onstart.eval() == 'allon':
		all_on(comp)
	schedule(comp)


# ---- eventos de los pars propios (list_exec)
def on_change(comp, par, prev):
	if par.readOnly:
		return                                   # Status, Info, Count: los escribe apply
	n = par.name
	if n == 'Addmodule':
		v = par.eval()
		if v != 'add':
			o = target_of(comp, v)
			if o is not None and add_row(comp, o):
				info(comp, 'added: %s' % o.name)
			par.val = 'add'
			run("args[0].op('util').module.refresh_menu(args[0])", comp, delayFrames=1)
			schedule(comp)
		return
	if n == 'Scene':
		go_scene(comp, cur_scene(comp))
		schedule(comp)
		return
	if n == 'Scenes' or n.startswith('Scenename'):
		labels(comp)
		schedule(comp)
		return
	b = par.sequenceBlock
	if b is not None:
		f = n[len('Mod%d' % b.index):]
		sc = cur_scene(comp)
		if sc and f == 's%d' % sc:               # la casilla de la escena activa: se aplica al momento
			p = getattr(comp.par, 'Mod%dawake' % b.index)
			if bool(p.eval()) != bool(par.eval()):
				p.val = bool(par.eval())
		if f == 'target':
			run("args[0].op('util').module.refresh_menu(args[0])", comp, delayFrames=1)
		schedule(comp)
		return
	if n in ('Enable',):
		schedule(comp)


def on_pulse(comp, par):
	n = par.name
	b = par.sequenceBlock
	if b is not None:
		k = b.index
		what = n[len('Mod%d' % k):]
		if what == 'delete':
			delete_row(comp, k)
			return                               # el par puede no existir ya (#311)
		if what == 'up':
			move_row(comp, k, -1)
		elif what == 'down':
			move_row(comp, k, 1)
		return
	if n == 'Allon':
		all_on(comp)
	elif n == 'Prev':
		step_scene(comp, -1)
	elif n == 'Next':
		step_scene(comp, 1)
	elif n.startswith('Go') and n[2:].isdigit():
		go_scene(comp, int(n[2:]))
	elif n == 'Addselected':
		add_selected(comp)
	elif n == 'Clearall':
		clear_all(comp)
'''
u = text_dat('util', -600, 300, UTIL)

LIST_EXEC = '''# list_exec: pars del propio powerCTRL → util
def onValueChange(par, prev):
	op('util').module.on_change(me.parent(), par, prev)
	return

def onPulse(par):
	op('util').module.on_pulse(me.parent(), par)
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
pe = make(parameterexecuteDAT, 'list_exec', -600, 150)
pe.text = LIST_EXEC
setpar(pe, 'op', '..')
setpar(pe, 'pars', '*')
setpar(pe, 'custom', True)
setpar(pe, 'builtin', False)
setpar(pe, 'valuechange', True)
setpar(pe, 'onpulse', True)
setpar(pe, 'active', True)

START = '''# start: al abrir el proyecto o soltar el .tox, y revisión cada 30 frames
def onStart():
	op('util').module.on_start(me.parent())
	return

def onCreate():
	op('util').module.on_start(me.parent())
	return

def onExit():
	return

def onFrameStart(frame):
	if frame % 30 == 0:
		op('util').module.check(me.parent())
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
st = make(executeDAT, 'start', -600, 0)
st.text = START
setpar(st, 'start', True)
setpar(st, 'create', True)
setpar(st, 'framestart', True)
setpar(st, 'active', True)

# ---------------------------------------------------------------------------
# 3. Salida
# ---------------------------------------------------------------------------
sc = make(constantCHOP, 'state', -300, 0)
no = make(nullCHOP, 'null_out', -125, 0)
connect(no, 0, sc)
o1 = make(outCHOP, 'out1', 50, 0)
setpar(o1, 'label', 'state')
connect(o1, 0, no)

comp.tags.add('powerCTRL')                       # otro powerCTRL no lo puede dormir
if comp.op('tile') is None:                      # con build2 el visor es el tile
	comp.par.opviewer = './null_out'
comp.showCustomOnly = True
for d in ('build1',):
	b = comp.op(d)
	if b is not None:
		b.nodeX, b.nodeY = -900, 300

# ---------------------------------------------------------------------------
# 4. Puesta en marcha
# ---------------------------------------------------------------------------
comp.clearScriptErrors(recurse=True)
pe.cook(force=True)
m = u.module
m.refresh_menu(comp)
m.labels(comp)
m.apply(comp)
print('build1: hecho, %d módulos' % m.nrows(comp))
