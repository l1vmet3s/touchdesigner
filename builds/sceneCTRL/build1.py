# sceneCTRL — build1: escenas de los parámetros de otro módulo, pads, filtro y corte (fase 1)
# Ejecutar DENTRO del COMP (Text DAT build1 → Run Script). Idempotente; conserva los valores, las excepciones y el
# banco de escenas (Text DAT bank).
#
#   bank (Text DAT): JSON {'module', 'scenes': {'1': {'pars': {nombre: valor}}}}. Se guarda TODO lo guardable del módulo y
#   el filtro (Skip Setup, Skip Pages, excepciones) se aplica al ir a la escena: cambiarlo vale para las ya guardadas.
#   list_exec (pars propios) → util.on_change / on_pulse;  target_exec (pars del módulo) → util.on_target
#   util.go → write (solo lo que cambia) → settle a +1, +2 y +4 frames (hay módulos que tocan sus pars al cambiar otro)
#   state (Constant CHOP: scene, change, modified, armed, hit, progress, waiting) → null_out → out1

comp = me.parent()
VERSION = '0.1.0'
NSC = 16                                         # escenas como mucho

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
# 1. Parámetros
# ---------------------------------------------------------------------------
PAGES = ('Scenes', 'Names', 'Filter', 'About')
saved = {}
for pg in comp.customPages:
	if pg.name in PAGES:
		for p in pg.pars:
			if p.readOnly or p.sequenceBlock is not None or p.style in ('Pulse', 'Momentary', 'Header', 'Sequence'):
				continue
			saved[p.name] = (p.mode, p.expr, p.val)
rows = []
seq = getattr(comp.seq, 'Exc', None)
if seq is not None:
	for k in range(seq.numBlocks):
		n = getattr(comp.par, 'Exc%dpar' % k).eval()
		if n:
			rows.append((n, getattr(comp.par, 'Exc%ddo' % k).eval()))
for pg in list(comp.customPages):
	if pg.name in PAGES:
		pg.destroy()

pg = comp.appendCustomPage('Scenes')
pg.appendStrMenu('Target', label='Target (module)')
p = num(pg, 'i', 'Scene', 'Scene', 0, 0, NSC, (True, True))
num(pg, 'i', 'Scenes', 'Scenes Used', 8, 1, NSC, (True, True))
p = pg.appendPulse('Prev', label='Prev')[0]
p.startSection = True
pg.appendPulse('Next', label='Next')
pg.appendPulse('Random', label='Random')
for i in range(1, NSC + 1):
	p = pg.appendPulse('Go%d' % i, label='Scene %d' % i)[0]
	p.enableExpr = 'me.par.Scenes >= %d' % i
	if i == 1:
		p.startSection = True
p = toggle(pg, 'Store', 'Store (then press a Scene)')
p.startSection = True
pg.appendPulse('Update', label='Store in Current Scene')
pg.appendPulse('Storenew', label='Store in Next Empty Scene')
pg.appendPulse('Clearscene', label='Clear Current Scene')
pg.appendPulse('Undo', label='Undo Last Store / Clear')
menu(pg, 'Onleave', 'Unsaved Edits on Leave', ['discard', 'keep'], ['Discard', 'Keep (store them)'], 'discard')
p = text(pg, 'Info', 'Status', '', ro=True)
p.startSection = True

pg = comp.appendCustomPage('Names')
for i in range(1, NSC + 1):
	p = text(pg, 'Name%d' % i, 'Scene %d' % i, '')
	p.enableExpr = 'me.par.Scenes >= %d' % i
	p.startSection = i > 1
	p = toggle(pg, 'Use%d' % i, 'Scene %d in Auto' % i, True)
	p.enableExpr = 'me.par.Scenes >= %d' % i

pg = comp.appendCustomPage('Filter')
toggle(pg, 'Skipsetup', 'Skip Setup (audio, tempo, resolution)', True)
menu(pg, 'Togglepage', 'Skip / Include Page', ['pick'], ['Choose…'], 'pick')
text(pg, 'Skippages', 'Skipped Pages', '')
p = toggle(pg, 'Learn', 'Learn (move a parameter)')
p.startSection = True
p = pg.appendSequence('Exc', label='Exception')[0]
p.startSection = True
pg.appendStrMenu('Par', label='Parameter')
menu(pg, 'Do', 'Do', ['ignore', 'jump'], ['Ignore (scenes never touch it)', 'Jump (no morph)'], 'ignore')
pg.appendPulse('Delete', label='Delete')
comp.seq.Exc.blockSize = 3
comp.seq.Exc.numBlocks = max(len(rows), 1)       # mínimo 1 bloque: vacío = sin excepciones
for k, (n, do) in enumerate(rows or [('', 'ignore')]):
	setpar(comp, 'Exc%dpar' % k, n)
	setpar(comp, 'Exc%ddo' % k, do)

pg = comp.appendCustomPage('About')
for name, label, val in (('Version', 'Version', VERSION),
						 ('Module', 'Module', 'sceneCTRL · Módulo 56 · CTRL'),
						 ('Docs', 'Docs', 'docs/modulos/sceneCTRL_documentacion.md')):
	text(pg, name, label, val, ro=True)

for name, (mode, expr, val) in saved.items():
	p = getattr(comp.par, name, None)
	if p is None or name in ('Store', 'Learn', 'Togglepage'):
		continue
	try:
		if mode == ParMode.EXPRESSION:
			p.expr = expr
			p.mode = mode
		elif p.style == 'Menu' and str(val) not in p.menuNames:
			print('restore: %s=%r ya no es válido, queda %r' % (name, val, p.val))
		else:
			p.val = val
	except Exception as e:
		print('restore: AVISO', name, e)
ORDER = ['Scenes', 'Names', 'Transition', 'Auto', 'Audio', 'Filter', 'Files', 'About']
have = [q.name for q in comp.customPages]
comp.sortCustomPages(*[n for n in ORDER if n in have])
print('build1: parámetros OK (%d excepciones)' % len(rows))

# ---------------------------------------------------------------------------
# 2. Lógica (util). Sin comillas triples ni barras invertidas dentro.
# ---------------------------------------------------------------------------
UTIL = r'''# sceneCTRL util — fase 1: banco de escenas, ir a una escena en corte, filtro, excepciones y out1. Todo por evento;
# cada 30 frames, una revisión barata (módulo renombrado, pars nuevos, bloques de la secuencia).
import json
import random
import re

NSC = 16
NOSTYLE = ('Pulse', 'Momentary', 'Header', 'Sequence')
# Skip Setup: lo que es montaje y no parte del look (cambiarlo en directo da tirones o pierde la calibración)
SETUP_PARS = ('Sync', 'Bpm', 'Outres', 'Outsize1', 'Outsize2', 'Outw', 'Outh', 'Antialias', 'Outputs', 'Bypass')
SETUP_PAGES = ('Audio', 'Detector', 'Transport', 'History', 'Buffer', 'Network', 'Strips', 'Setup', 'Device')
SETTLE = (1, 2, 4)                               # frames en los que se repasa la escena recién puesta
STATE = {}


def state(comp):
	return STATE.setdefault(comp.path, {})


def put(p, v):
	if p.eval() != v:
		p.val = v


def info(comp, msg):
	put(comp.par.Info, msg)


# ---- el módulo
def base(comp):
	return comp.parent()


def allowed(comp, o):
	return (o is not None and o.isCOMP and o.path != comp.path and not comp.path.startswith(o.path + '/')
			and len(o.customPages) > 0)


def target(comp):
	n = comp.par.Target.eval()
	o = base(comp).op(n) if n else None
	return o if allowed(comp, o) else None


def target_path(comp):
	o = target(comp)                             # expresión de target_exec: '' sin módulo
	return o.path if o is not None else ''


class Menu:
	def __init__(self, names, labels=None):
		self.menuNames = names
		self.menuLabels = labels or names


def mods(comp):
	"""La lista del menú como Dependency: la expresión se vuelve a evaluar cuando cambia."""
	return state(comp).setdefault('mods', tdu.Dependency([]))


def scan(comp):
	"""Los módulos que se pueden elegir. Desde el Execute (on_start y tick), nunca desde la expresión del menú: mirar los
	vecinos en una expresión deja en la red una línea con cada uno."""
	names = sorted([o.name for o in base(comp).children if allowed(comp, o)], key=str.lower)
	if names != mods(comp).peekVal:
		mods(comp).val = names


def target_menu(comp):
	return Menu(list(mods(comp).val))


def storable(comp):
	"""[(par, página)] que se pueden guardar. En caché: Par.readOnly cuesta ~0,6 ms por par (140 ms en 230 pars)."""
	s, o = state(comp), target(comp)
	if o is None:
		return []
	k = (o.id, len(o.customPars))
	if s.get('stkey') != k:
		s['stnames'] = [(p.name, p.page.name) for p in o.customPars
						if p.style not in NOSTYLE and p.sequenceBlock is None and p.page.name != 'About' and not p.readOnly]
		s['stkey'] = k
	out = []
	for n, pg in s['stnames']:
		p = getattr(o.par, n, None)
		if p is not None:
			out.append((p, pg))
	return out


def par_menu(comp):
	try:
		ps = storable(comp)
		return Menu([p.name for p, pg in ps], ['%s · %s' % (pg, plabel(p)) for p, pg in ps])
	except Exception:
		return Menu([])


def plabel(p):
	return p.label if len(p.tuplet) == 1 else '%s (%s)' % (p.label, p.name)


# ---- el filtro
def exceptions(comp):
	d = {}
	for k in range(comp.seq.Exc.numBlocks):
		n = getattr(comp.par, 'Exc%dpar' % k).eval()
		if n:
			d[n] = getattr(comp.par, 'Exc%ddo' % k).eval()
	return d


def skipped(comp):
	return [x.strip() for x in comp.par.Skippages.eval().split(',') if x.strip()]


def scope(comp):
	"""Nombres de los pars que las escenas tocan (en caché: se rehace al cambiar el módulo o el filtro)."""
	s = state(comp)
	if s.get('scope') is None:
		o = target(comp)
		out = []
		if o is not None:
			setup = bool(comp.par.Skipsetup.eval())
			pages = set(skipped(comp)) | (set(SETUP_PAGES) if setup else set())
			exc = exceptions(comp)
			for p, pg in storable(comp):
				if pg in pages or exc.get(p.name) == 'ignore':
					continue
				if setup and p.name in SETUP_PARS:
					continue
				out.append(p.name)
		s['scope'] = out
	return s['scope']


def refilter(comp):
	"""Módulo o filtro nuevos: rehacer el ámbito, lo que vigila target_exec y el menú de páginas."""
	s = state(comp)
	s['scope'] = None
	names = scope(comp)
	o = target(comp)
	s['sig'] = signature(comp)
	te = comp.op('target_exec')
	watch = [p.name for p, pg in storable(comp)]
	put(te.par.pars, ' '.join(watch) or '-')
	te.cook(force=True)
	sk = skipped(comp)
	pn, pl = ['pick'], ['Choose…']
	if o is not None:
		for pg in o.customPages:
			if pg.name != 'About':
				pn.append(pg.name)
				pl.append(('skipped · ' if pg.name in sk else '') + pg.name)
	q = comp.par.Togglepage
	if list(q.menuNames) != pn or list(q.menuLabels) != pl:
		q.menuNames, q.menuLabels = pn, pl
	put(q, 'pick')
	s['mod'] = None
	review(comp)


def signature(comp):
	o = target(comp)
	return (o.path if o is not None else '', len(o.customPars) if o is not None else 0,
			comp.seq.Exc.numBlocks)


# ---- el banco
def bank(comp):
	s = state(comp)
	if s.get('bank') is None:
		try:
			s['bank'] = json.loads(comp.op('bank').text or '{}')
		except Exception as e:
			print('sceneCTRL: bank no se puede leer:', e)
			s['bank'] = {}
		s['bank'].setdefault('scenes', {})
	return s['bank']


def write_bank(comp, keep_undo=True):
	d = comp.op('bank')
	if keep_undo:
		state(comp)['undo'] = d.text
	d.text = json.dumps(bank(comp), ensure_ascii=False, separators=(',', ':'))


def scene(comp, n):
	return bank(comp)['scenes'].get(str(n))


def used(comp):
	return int(comp.par.Scenes.eval())


def filled(comp):
	return [i for i in range(1, used(comp) + 1) if scene(comp, i)]


def name_of(comp, n):
	return getattr(comp.par, 'Name%d' % n).eval() or 'Scene %d' % n


def title(comp, n):
	nm = getattr(comp.par, 'Name%d' % n).eval()
	return '%d · %s' % (n, nm) if nm else 'Scene %d' % n


def current(comp):
	return int(comp.fetch('sc_current', 0, search=False))


def set_current(comp, n):
	comp.store('sc_current', n)
	put(comp.par.Scene, n)


def value(p):
	"""Valor guardable en JSON; None si el par no es constante (lo lleva una expresión, un bind…)."""
	if p.mode != ParMode.CONSTANT:
		return None
	if p.style == 'Toggle':
		return bool(p.eval())
	if p.isNumber:
		return int(p.eval()) if p.style == 'Int' else float(p.eval())
	if p.isMenu:
		return str(p.eval())
	return str(p.val) if p.val is not None else ''


def same(a, b):
	if isinstance(a, float) or isinstance(b, float):
		try:
			return abs(a - b) <= 1e-6 * max(1.0, abs(a), abs(b))
		except TypeError:
			return False
	return a == b


def snapshot(comp):
	out = {}
	for p, pg in storable(comp):
		v = value(p)
		if v is not None:
			out[p.name] = v
	return out


def store_scene(comp, n, quiet=False):
	o = target(comp)
	if o is None:
		info(comp, 'Choose a Target first')
		return False
	if n < 1 or n > used(comp):
		info(comp, 'Choose a scene first (Store, then press a Scene)')
		return False
	b = bank(comp)
	b['module'] = o.name
	old = b['scenes'].get(str(n))
	b['scenes'][str(n)] = make_scene(comp, n)
	write_bank(comp)
	set_current(comp, n)
	stop(comp)                                   # a medio morph: se guarda lo que se ve y ahí se queda
	s = state(comp)
	s['token'] = s.get('token', 0) + 1           # un repaso pendiente de la escena anterior ya no cuenta
	s['mod'] = None
	s['note'] = ('updated' if old else 'stored')
	review(comp)
	return True


def clear_scene(comp, n):
	if not scene(comp, n):
		info(comp, 'No scene to clear')
		return
	bank(comp)['scenes'].pop(str(n))
	write_bank(comp)
	set_current(comp, 0)
	state(comp)['mod'] = None
	state(comp)['note'] = '%s cleared' % title(comp, n)
	review(comp)


def undo(comp):
	s = state(comp)
	t = s.get('undo')
	if t is None:
		info(comp, 'Nothing to undo')
		return
	d = comp.op('bank')
	s['undo'] = d.text                           # pulsarlo otra vez lo rehace
	d.text = t
	s['bank'] = None
	if not scene(comp, current(comp)):
		set_current(comp, 0)
	s['mod'] = None
	s['note'] = 'store undone'
	review(comp)


# ---- ir a una escena
def press(comp, n):
	"""Un pad de escena: con Store armado guarda ahí; si no, va."""
	if comp.par.Store.eval():
		comp.par.Store.val = False               # antes de guardar: el Status ya no dice STORE
		if not store_scene(comp, n):
			comp.par.Store.val = True
		return
	request(comp, n)


# Ganchos que build2 redefine (Quantize, morph)
def request(comp, n):
	go(comp, n)


def stop(comp):
	state(comp)['busy'] = False


def moving(comp):
	return False


def extra_note(comp):
	return ''


# Ganchos que build3 redefine (tile y miniaturas)
def make_scene(comp, n):
	return {'pars': snapshot(comp)}


def draw(comp):
	return




def go(comp, n):
	o = target(comp)
	sc = scene(comp, n)
	cur = current(comp)
	if o is None or not sc or n > used(comp):
		info(comp, 'Choose a Target first' if o is None else '%s is empty' % title(comp, n))
		put(comp.par.Scene, cur)
		return False
	s = state(comp)
	if cur and n != cur and comp.par.Onleave.eval() == 'keep' and not moving(comp) and scene(comp, cur) and differs(comp, cur):
		bank(comp)['scenes'][str(cur)] = make_scene(comp, cur)
		write_bank(comp)
	set_current(comp, n)
	s['note'] = ''
	apply_scene(comp, n)
	flash(comp)
	return True


def apply_scene(comp, n):
	write(comp, scene(comp, n)['pars'])
	settle_start(comp, n)


# Escribir de golpe: hay módulos que recalculan todo por cada par que cambia (typeGEN maqueta, Modulate re-enruta):
# 150 pars = casi 1 s de parón. Sus Parameter Execute se apagan 2 frames y lo suyo se llama una sola vez.
def batch_of(comp, o):
	s = state(comp)
	if s.get('bkey') != o.id:
		out = []
		for d in o.findChildren(type=parameterexecuteDAT, depth=1):
			if d.name == 'am_param_exec':
				out.append((d.name, None))
			elif d.par.pars.eval().strip() == '*':
				t = d.text
				i = t.find('def onValueChange')
				j = t.find('def ', i + 5)
				m = re.findall("op[(]'util'[)][.]module[.]([a-z_]+)[(]parent[(][)][)]", t[i:j if j > 0 else len(t)])
				if len(m) == 1:
					out.append((d.name, m[0]))
		s['batch'] = out
		s['bkey'] = o.id
	return s['batch']


def batch_on(o, names):
	for n in names:
		d = o.op(n)
		if d is not None:
			d.par.active = True


def batch_flush(comp, o, changed, light=None):
	"""light (morph): nombres que solo leen los shaders; si no cambió nada más, basta con despertar el render."""
	u, am = o.op('util'), o.op('audiomod')
	easy = bool(light) and light.issuperset(changed)
	for n, fn in batch_of(comp, o):
		try:
			if fn and easy and hasattr(u.module, 'wake'):
				u.module.wake(o)
			elif fn:
				getattr(u.module, fn)(o)
			elif any(x[:1] == 'M' and (x.endswith('target') or x.endswith('src')) for x in changed):
				am.module.state(o).pop('modcache', None)
				am.module.route(o)
			if not fn and ('Audioctrl' in changed or 'Audiosource' in changed):
				am.module.state(o).pop('ctrl', None)
		except Exception as e:
			print('sceneCTRL: %s de %s: %s' % (fn or 'Modulate', o.name, e))


def mod_ranges(comp, o):
	"""Rango de los sliders Min / Max de Modulate (solo aspecto; ~8 ms por slot): uno por revisión y fuera de Perform."""
	am = o.op('audiomod')
	if am is None or ui.performMode or getattr(o.par, 'M1target', None) is None:
		return
	k2p = {k.lower(): k for k, pg in state(comp).get('stnames', [])}
	for i in range(1, 7):
		b = getattr(o.par, k2p.get(getattr(o.par, 'M%dtarget' % i).eval(), '-'), None)
		q = getattr(o.par, 'M%dmin' % i)
		if b is not None and (q.normMin != b.normMin or q.normMax != b.normMax):
			am.module.mod_ranges(o, i)
			return


def write(comp, vals):
	"""Escribe en el módulo lo que cambia. Devuelve (cambiados, no válidos)."""
	o = target(comp)
	bad, changed = 0, []
	dats = [n for n, fn in batch_of(comp, o) if o.op(n) is not None and o.op(n).par.active.eval()]
	off = False
	par = o.par
	for name in scope(comp):
		if name not in vals:
			continue
		p = getattr(par, name, None)
		if p is None or p.mode != ParMode.CONSTANT:
			continue
		v = vals[name]
		if same(value(p), v):
			continue
		if p.style == 'Menu' and v not in p.menuNames:
			bad += 1                             # opción que ya no existe en esta versión
			continue
		try:
			if not off:
				off = True
				hush(comp, o, dats)
			p.val = v
			changed.append(name)
		except Exception as e:
			bad += 1
			print('sceneCTRL:', name, e)
	s = state(comp)
	s['bad'] = bad
	if off:
		wake(comp, o)
		batch_flush(comp, o, changed)
	return len(changed), bad


def hush(comp, o, dats):
	"""Apaga los Parameter Execute del módulo que se llaman aparte (batch) y el nuestro que lo vigila."""
	s = state(comp)
	s['off'] = sorted(set(s.get('off', [])) | set(dats))
	for n in dats:
		o.op(n).par.active = False
	comp.op('target_exec').par.active = False


def wake(comp, o):
	"""Los enciende 2 frames después del último cambio (antes, avisarían de todo lo escrito)."""
	s = state(comp)
	s['offn'] = s.get('offn', 0) + 1
	run("args[0].op('util').module.write_end(args[0], args[1], args[2])", comp, o, s['offn'], delayFrames=2)


def write_end(comp, o, n):
	s = state(comp)
	if n == s.get('offn') and comp.valid:
		if o.valid:
			batch_on(o, s.get('off', []))
		s['off'] = []
		comp.op('target_exec').par.active = True


def settle_start(comp, n):
	s = state(comp)
	s['token'] = s.get('token', 0) + 1
	s['busy'] = True
	for k in SETTLE:
		run("args[0].op('util').module.settle(args[0], args[1], args[2], args[3])", comp, n, s['token'],
			k == SETTLE[-1], delayFrames=k)


def settle(comp, n, token, last):
	"""Repaso: un módulo puede tocar sus propios pars al cambiarle otro (Modulate: Target nuevo → Min / Max)."""
	if not comp.valid:
		return
	s = state(comp)
	if token != s.get('token') or target(comp) is None or not scene(comp, n):
		return
	d, b = write(comp, scene(comp, n)['pars'])
	s['fixed'] = s.get('fixed', 0) + d
	if last:
		s['busy'] = False
		review(comp)


def flash(comp):
	comp.op('state').par.const1value = 1
	run("args[0].op('state').par.const1value = 0", comp, delayFrames=1)


def step(comp, d):
	f = filled(comp)
	if not f:
		info(comp, 'No scenes stored yet')
		return
	c = current(comp)
	if c in f:
		request(comp, f[(f.index(c) + d) % len(f)])
	elif d > 0:
		request(comp, next((x for x in f if x > c), f[0]))
	else:
		request(comp, next((x for x in reversed(f) if x < c), f[-1]))


def random_scene(comp):
	f = [x for x in filled(comp) if x != current(comp)]
	if f:
		request(comp, random.choice(f))


# ---- ¿tocado desde que se guardó? estado, Status y out1
def differs(comp, n):
	o, sc = target(comp), scene(comp, n)
	if o is None or not sc:
		return 0
	vals = sc['pars']
	k = 0
	for name in scope(comp):
		if name in vals:
			p = getattr(o.par, name, None)
			if p is not None and p.mode == ParMode.CONSTANT and not same(value(p), vals[name]):
				k += 1
	return k


def review(comp):
	s = state(comp)
	s['pending'] = False
	o, c = target(comp), current(comp)
	mod = differs(comp, c) if c else 0
	armed = bool(comp.par.Store.eval())
	if o is None:
		msg = 'Choose a Target' if not comp.par.Target.eval() else '%s not found' % comp.par.Target.eval()
	elif armed:
		msg = 'STORE: press a Scene'
	else:
		f = filled(comp)
		msg = title(comp, c) if c else 'No scene'
		if s.get('note'):
			msg += ' · ' + s['note'] if c else ''
			msg = msg if c else s['note']
		if mod:
			msg += ' · %d edited' % mod
		if extra_note(comp):
			msg += ' · ' + extra_note(comp)
		if s.get('bad'):
			msg += ' · %d not valid here' % s['bad']
		msg += ' · %d stored · %d parameters' % (len(f), len(scope(comp)))
		m = bank(comp).get('module')
		if f and m and m != o.name:
			msg += ' · stored from %s' % m
	info(comp, msg)
	st = comp.op('state').par
	put(st.const0value, c)
	put(st.const2value, 1 if mod else 0)
	put(st.const3value, 1 if armed else 0)
	draw(comp)


def schedule(comp):
	s = state(comp)
	if not s.get('pending'):
		s['pending'] = True
		run("args[0].op('util').module.review(args[0])", comp, delayFrames=1)


# ---- eventos
def on_target(comp, par):
	"""target_exec: cambió un par guardable del módulo."""
	s = state(comp)
	if s.get('busy'):
		return                                   # lo está escribiendo la escena
	s['note'] = ''
	if comp.par.Learn.eval():
		add_exception(comp, par.name)
		return
	if current(comp):
		schedule(comp)


def add_exception(comp, name):
	if name in exceptions(comp):
		return
	n = comp.seq.Exc.numBlocks
	k = 0 if n == 1 and not comp.par.Exc0par.eval() else n
	if k == n:
		comp.seq.Exc.numBlocks = n + 1
	getattr(comp.par, 'Exc%dpar' % k).val = name
	getattr(comp.par, 'Exc%ddo' % k).val = 'ignore'
	refilter(comp)


def delete_exception(comp, k):
	n = comp.seq.Exc.numBlocks
	for j in range(k, n - 1):
		for f in ('par', 'do'):
			getattr(comp.par, 'Exc%d%s' % (j, f)).val = getattr(comp.par, 'Exc%d%s' % (j + 1, f)).eval()
	if n > 1:
		comp.seq.Exc.numBlocks = n - 1
	else:
		comp.par.Exc0par.val = ''
		comp.par.Exc0do.val = 'ignore'
	refilter(comp)


def on_change(comp, par, prev):
	if par.readOnly:
		return
	n = par.name
	if n == 'Scene':
		v = int(par.eval())
		if v != current(comp):                   # 0 = ninguna
			if v:
				press(comp, v)
			else:
				put(par, current(comp))
	elif n == 'Target':
		o = target(comp)
		comp.store('sc_id', o.id if o is not None else 0)
		refilter(comp)
	elif n == 'Togglepage':
		v = par.eval()
		if v != 'pick':
			sk = skipped(comp)
			sk = [x for x in sk if x != v] if v in sk else sk + [v]
			comp.par.Skippages.val = ', '.join(sk)
			par.val = 'pick'
	elif n in ('Skipsetup', 'Skippages') or par.sequenceBlock is not None:
		refilter(comp)
	elif n == 'Learn':
		if par.eval():
			info(comp, 'LEARN: move the parameters the scenes must not touch')
		else:
			review(comp)
	elif n in ('Store', 'Scenes') or n.startswith('Name'):
		state(comp)['note'] = ''
		review(comp)


def on_pulse(comp, par):
	n = par.name
	b = par.sequenceBlock
	if b is not None:
		delete_exception(comp, b.index)
		return                                   # el par puede no existir ya (#311)
	if n.startswith('Go') and n[2:].isdigit():
		press(comp, int(n[2:]))
	elif n == 'Next':
		step(comp, 1)
	elif n == 'Prev':
		step(comp, -1)
	elif n == 'Random':
		random_scene(comp)
	elif n == 'Update':
		store_scene(comp, current(comp))
	elif n == 'Storenew':
		e = next((i for i in range(1, used(comp) + 1) if not scene(comp, i)), None)
		if e is None:
			info(comp, 'All %d scenes are full: raise Scenes Used' % used(comp))
		else:
			store_scene(comp, e)
	elif n == 'Clearscene':
		clear_scene(comp, current(comp))
	elif n == 'Undo':
		undo(comp)


def tick(comp, frame):
	"""Cada frame: el slider Scene manda (dos cambios seguidos entre avisos del Parameter Execute no llegan)."""
	v = int(comp.par.Scene.eval())
	if v != current(comp):
		on_change(comp, comp.par.Scene, None)
	s = state(comp)                              # contador propio: con frames perdidos, frame % 30 se salta revisiones
	s['ntick'] = s.get('ntick', 0) + 1
	if s['ntick'] % 30 == 0:
		scan(comp)
		check(comp)


def check(comp):
	"""Cada 30 frames: el módulo cambió de nombre, se rehízo o hay bloques nuevos en las excepciones."""
	if target(comp) is None:
		i = comp.fetch('sc_id', 0, search=False)
		o = op(i) if i else None
		if o is not None and o.parent() == base(comp) and allowed(comp, o):
			b = bank(comp)
			if b.get('module') == comp.par.Target.eval():
				b['module'] = o.name
				write_bank(comp, keep_undo=False)
			comp.par.Target.val = o.name         # renombrado: lo seguimos
			return
	if signature(comp) != state(comp).get('sig'):
		o = target(comp)
		comp.store('sc_id', o.id if o is not None else comp.fetch('sc_id', 0, search=False))
		refilter(comp)
	elif target(comp) is not None:
		mod_ranges(comp, target(comp))


def on_start(comp):
	scan(comp)
	o = target(comp)
	if o is not None:                            # guardado justo en un cambio de escena: nada se queda apagado
		batch_on(o, [n for n, fn in batch_of(comp, o)])
	comp.store('sc_id', o.id if o is not None else 0)     # los ids cambian al abrir el proyecto
	comp.op('target_exec').par.active = True
	comp.par.Store.val = False
	comp.par.Learn.val = False
	refilter(comp)
'''
u = text_dat('util', -600, 300, UTIL)
b = comp.op('bank')
if b is None:
	b = make(textDAT, 'bank', -600, 450)
	b.text = ''

EXEC = '''# %s
def onValueChange(par, prev):
	%s
	return

def onPulse(par):
	%s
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
pe.text = EXEC % ('list_exec: pars del propio sceneCTRL → util', "op('util').module.on_change(me.parent(), par, prev)",
				  "op('util').module.on_pulse(me.parent(), par)")
setpar(pe, 'op', '..')
setpar(pe, 'pars', '*')
te = make(parameterexecuteDAT, 'target_exec', -425, 150)
te.text = EXEC % ('target_exec: pars del módulo elegido → util', "op('util').module.on_target(me.parent(), par)", 'pass')
te.par.op.expr = "op('util').module.target_path(parent())"
te.par.op.mode = ParMode.EXPRESSION
for d, pulse in ((pe, True), (te, False)):
	setpar(d, 'custom', True)
	setpar(d, 'builtin', False)
	setpar(d, 'valuechange', True)
	setpar(d, 'onpulse', pulse)
	setpar(d, 'active', True)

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
	op('util').module.tick(me.parent(), frame)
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
CH = ('scene', 'change', 'modified', 'armed', 'hit', 'progress', 'waiting')   # los tres últimos, build2
if sc.seq.const.numBlocks < len(CH):
	sc.seq.const.numBlocks = len(CH)
for i, n in enumerate(CH):
	setpar(sc, 'const%dname' % i, n)
no = make(nullCHOP, 'null_out', -125, 0)
connect(no, 0, sc)
o1 = make(outCHOP, 'out1', 50, 0)
setpar(o1, 'label', 'state')
connect(o1, 0, no)
if comp.op('tile') is None:
	comp.par.opviewer = './null_out'
comp.showCustomOnly = True
b1 = comp.op('build1')
if b1 is not None:
	b1.nodeX, b1.nodeY = -900, 300

# ---------------------------------------------------------------------------
# 4. Puesta en marcha
# ---------------------------------------------------------------------------
comp.par.Target.menuSource = "me.op('util').module.target_menu(me)"
for k in range(comp.seq.Exc.numBlocks):
	getattr(comp.par, 'Exc%dpar' % k).menuSource = "me.op('util').module.par_menu(me)"
comp.clearScriptErrors(recurse=True)
pe.cook(force=True)
u.module.on_start(comp)
print('build1: hecho,', comp.par.Info.eval())
