# cueCTRL — build1: cues que llaman a una escena en cada sceneCTRL de la red (fase 1)
# Ejecutar DENTRO del COMP (Text DAT build1 → Run Script). Idempotente; conserva los valores y los cues (Text DAT bank).
#
#   bank (Text DAT): JSON {'cues': {'1': {nombre del sceneCTRL: escena}}, 'decks': {nombre: {'alias', 'use'}}}
#   list_exec (pars propios) → util.on_change / on_pulse;  start (Execute) → util.on_start / tick
#   util.fire → util.module.go de cada sceneCTRL;  state (Constant CHOP: cue, change, armed, waiting) → null_out → out1

comp = me.parent()
VERSION = '0.1.0'
NCUE = 16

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

def num(pg, kind, name, label, default, lo, hi, clamp=(False, False), cmin=None):
	p = (pg.appendFloat if kind == 'f' else pg.appendInt)(name, label=label)[0]
	p.normMin, p.normMax = lo, hi
	p.clampMin, p.clampMax = clamp
	if clamp[0]:
		p.min = lo if cmin is None else cmin
	if clamp[1]:
		p.max = hi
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

LIBCLOCK = r'''# libclock: reloj común de la librería para Sync = Timeline.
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
	op('/').store('lib_clock', st)'''

# ---------------------------------------------------------------------------
# 1. Parámetros
# ---------------------------------------------------------------------------
PAGES = ('Cues', 'Modules', 'Names', 'Timing', 'About')
saved = {}
for pg in comp.customPages:
	if pg.name in PAGES:
		for p in pg.pars:
			if p.readOnly or p.sequenceBlock is not None or p.style in ('Pulse', 'Momentary', 'Header', 'Sequence'):
				continue
			saved[p.name] = (p.mode, p.expr, p.val)
for pg in list(comp.customPages):
	if pg.name in PAGES:
		pg.destroy()

pg = comp.appendCustomPage('Cues')
num(pg, 'i', 'Cue', 'Cue', 0, 0, NCUE, (True, True))
num(pg, 'i', 'Cues', 'Cues Used', 8, 1, NCUE, (True, True))
p = pg.appendPulse('Prev', label='Prev')[0]
p.startSection = True
pg.appendPulse('Next', label='Next')
for i in range(1, NCUE + 1):
	p = pg.appendPulse('Go%d' % i, label='Cue %d' % i)[0]
	p.enableExpr = 'me.par.Cues >= %d' % i
	if i == 1:
		p.startSection = True
p = toggle(pg, 'Store', 'Store (then press a Cue)')
p.startSection = True
pg.appendPulse('Update', label='Store in Current Cue')
pg.appendPulse('Storenew', label='Store in Next Empty Cue')
pg.appendPulse('Clearcue', label='Clear Current Cue')
pg.appendPulse('Undo', label='Undo Last Change')
p = text(pg, 'Info', 'Status', '', ro=True)
p.startSection = True

pg = comp.appendCustomPage('Modules')
p = pg.appendSequence('Deck', label='sceneCTRL')[0]
text(pg, 'Module', 'Controls', '', ro=True)
num(pg, 'i', 'Scene', 'Scene in this Cue (0 = leave)', 0, 0, NCUE, (True, True))
text(pg, 'Scenename', 'Scene Name', '', ro=True)
text(pg, 'Alias', 'Alias', '')
toggle(pg, 'Use', 'Include', True)
comp.seq.Deck.blockSize = 5
comp.seq.Deck.numBlocks = 1

pg = comp.appendCustomPage('Names')
for i in range(1, NCUE + 1):
	p = text(pg, 'Name%d' % i, 'Cue %d' % i, '')
	p.enableExpr = 'me.par.Cues >= %d' % i

pg = comp.appendCustomPage('Timing')
menu(pg, 'Quantize', 'Pads Wait for', ['now', '1', '4', '16'], ['Nothing (now)', 'Next Beat', 'Next Bar', 'Next 4 Bars'], 'now')
menu(pg, 'Sync', 'Tempo Sync', ['timeline', 'manual'], ['Timeline (project tempo)', 'Manual BPM'], 'timeline')
p = num(pg, 'f', 'Bpm', 'Manual BPM', 120.0, 40.0, 240.0, (True, False), cmin=1.0)
p.enableExpr = "me.par.Sync == 'manual'"
pg.appendPulse('Resync', label='Resync')

pg = comp.appendCustomPage('About')
for name, label, val in (('Version', 'Version', VERSION),
						 ('Module', 'Module', 'cueCTRL · Módulo 72 · CTRL'),
						 ('Docs', 'Docs', 'docs/modulos/cueCTRL_documentacion.md')):
	text(pg, name, label, val, ro=True)

for name, (mode, expr, val) in saved.items():
	p = getattr(comp.par, name, None)
	if p is None or name == 'Store' or p.readOnly:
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

# ---------------------------------------------------------------------------
# 2. Lógica (util). Sin comillas triples ni barras invertidas dentro.
# ---------------------------------------------------------------------------
UTIL = r'''# cueCTRL util — cues sobre los sceneCTRL de la misma red. Todo por evento; cada 30 frames, una revisión barata.
import json
import math

NCUE = 16
STATE = {}


def state(comp):
	return STATE.setdefault(comp.path, {})


def put(p, v):
	if p.eval() != v:
		p.val = v


def info(comp, msg):
	put(comp.par.Info, msg)


# ---- los sceneCTRL de la red
def is_scenectrl(o):
	if not o.isCOMP:
		return False
	p = getattr(o.par, 'Module', None)
	return (p is not None and str(p.eval()).startswith('sceneCTRL')
			and o.op('util') is not None and o.op('bank') is not None)


def ctrls(comp):
	return sorted([o for o in comp.parent().children if o.path != comp.path and is_scenectrl(o)],
				  key=lambda o: o.name.lower())


def ctrl(comp, name):
	o = comp.parent().op(name) if name else None
	return o if o is not None and is_scenectrl(o) else None


def decks(comp):
	return state(comp).get('decks', [])


def deck(comp, name):
	return bank(comp)['decks'].get(name, {'alias': '', 'use': True})


def label(comp, name):
	a = deck(comp, name).get('alias', '')
	if a:
		return a
	o = ctrl(comp, name)
	return (o.par.Target.eval() if o is not None else '') or name


def scene_of(o):
	return int(o.fetch('sc_current', 0, search=False))


def scene_name(o, k):
	if o is None or not k:
		return ''
	if not o.op('util').module.scene(o, k):
		return 'empty'
	return getattr(o.par, 'Name%d' % k).eval() or 'Scene %d' % k


# ---- el banco
def bank(comp):
	s = state(comp)
	if s.get('bank') is None:
		try:
			s['bank'] = json.loads(comp.op('bank').text or '{}')
		except Exception as e:
			print('cueCTRL: bank no se puede leer:', e)
			s['bank'] = {}
		s['bank'].setdefault('cues', {})
		s['bank'].setdefault('decks', {})
	return s['bank']


def write_bank(comp, keep_undo=True):
	d = comp.op('bank')
	if keep_undo:
		state(comp)['undo'] = d.text
	d.text = json.dumps(bank(comp), ensure_ascii=False, separators=(',', ':'))


def cue(comp, n):
	return bank(comp)['cues'].get(str(n))


def used(comp):
	return int(comp.par.Cues.eval())


def filled(comp):
	return [i for i in range(1, used(comp) + 1) if cue(comp, i)]


def title(comp, n):
	nm = getattr(comp.par, 'Name%d' % n).eval()
	return 'Cue %d · %s' % (n, nm) if nm else 'Cue %d' % n


def current(comp):
	return int(comp.fetch('cq_current', 0, search=False))


def set_current(comp, n):
	comp.store('cq_current', n)
	put(comp.par.Cue, n)


# ---- la página Modules: la escribe el módulo
def show(comp, full=True):
	"""full=False (revisión periódica): solo lo de lectura, para no pisar una edición que aún no ha avisado."""
	names = decks(comp)
	if comp.seq.Deck.numBlocks != max(len(names), 1):
		comp.seq.Deck.numBlocks = max(len(names), 1)
	c = cue(comp, current(comp)) or {}
	for k in range(max(len(names), 1)):
		n = names[k] if k < len(names) else ''
		o = ctrl(comp, n)
		v = int(c.get(n, 0))
		g = lambda f: getattr(comp.par, 'Deck%d%s' % (k, f))
		put(g('module'), '%s  (%s)' % (o.par.Target.eval() or 'no target', n) if o is not None else 'No sceneCTRL found')
		put(g('scenename'), scene_name(o, v))
		if not full:
			continue
		put(g('scene'), v)
		put(g('alias'), deck(comp, n).get('alias', '') if n else '')
		put(g('use'), bool(deck(comp, n).get('use', True)))
		for f in ('scene', 'alias', 'use'):
			g(f).enable = bool(n)


def rename(comp, old, new):
	b = bank(comp)
	for c in b['cues'].values():
		if old in c:
			c[new] = c.pop(old)
	if old in b['decks']:
		b['decks'][new] = b['decks'].pop(old)
	write_bank(comp, keep_undo=False)
	state(comp).pop('undo', None)


def scan(comp):
	"""Lista de sceneCTRL; sigue a los renombrados. Devuelve True si algo cambió."""
	s = state(comp)
	found = ctrls(comp)
	names = [o.name for o in found]
	ids = s.get('ids', {})
	for old, i in ids.items():
		if old not in names:
			new = next((o.name for o in found if o.id == i), None)
			if new:
				rename(comp, old, new)
	s['ids'] = {o.name: o.id for o in found}
	sig = [(o.name, o.par.Target.eval()) for o in found]
	if sig == s.get('sig'):
		return False
	s['sig'] = sig
	s['decks'] = names
	return True


# ---- guardar
def snapshot(comp):
	out = {}
	for n in decks(comp):
		o = ctrl(comp, n)
		if o is not None and deck(comp, n).get('use', True) and scene_of(o):
			out[n] = scene_of(o)
	return out


def store_cue(comp, n):
	if n < 1 or n > used(comp):
		info(comp, 'Choose a cue first (Store, then press a Cue)')
		return False
	c = snapshot(comp)
	if not c:
		info(comp, 'Nothing to store: go to a scene in your sceneCTRL first')
		return False
	old = cue(comp, n)
	bank(comp)['cues'][str(n)] = c
	write_bank(comp)
	set_current(comp, n)
	edited = [label(comp, k) for k in c if ctrl(comp, k).op('state').par.const2value.eval()]
	state(comp)['note'] = 'updated' if old else 'stored'
	if edited:
		state(comp)['note'] += ' · unsaved edits not included: ' + ', '.join(edited)
	review(comp)
	return True


def clear_cue(comp, n):
	if not cue(comp, n):
		info(comp, 'No cue to clear')
		return
	bank(comp)['cues'].pop(str(n))
	write_bank(comp)
	set_current(comp, 0)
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
	if not cue(comp, current(comp)):
		set_current(comp, 0)
	s['note'] = 'undone'
	review(comp)


# ---- lanzar
def fire(comp, n):
	c = cue(comp, n)
	if not c or n > used(comp):
		info(comp, '%s is empty' % title(comp, n))
		put(comp.par.Cue, current(comp))
		return False
	set_current(comp, n)
	missed = []
	for name, k in c.items():
		if not deck(comp, name).get('use', True):
			continue
		o = ctrl(comp, name)
		if o is None:
			missed.append('%s is gone' % name)
			continue
		try:
			m = o.op('util').module
			if hasattr(m, 'cancel_wait'):
				m.cancel_wait(o)                   # un pad suyo en espera pisaría el cue
			if not m.go(o, k):
				missed.append('%s: %s' % (label(comp, name), o.par.Info.eval()))
		except Exception as e:
			missed.append('%s: %s' % (label(comp, name), e))
			print('cueCTRL:', name, e)
	state(comp)['note'] = ' · '.join(missed)
	flash(comp)
	review(comp)
	return True


def cancel_wait(comp):
	state(comp)['wait'] = None
	put(comp.op('state').par.const3value, 0)


def request(comp, n):
	q = comp.par.Quantize.eval()
	s = state(comp)
	if q == 'now' or not cue(comp, n) or n > used(comp):
		cancel_wait(comp)
		fire(comp, n)
		return
	put(comp.par.Cue, current(comp))             # el slider no enseña el cue hasta que entra
	w = s.get('wait')
	if w is not None and w[0] == n:
		cancel_wait(comp)
	else:
		u = float(q)
		s['wait'] = (n, (math.floor(beats(comp) / u + 1e-6) + 1.0) * u)
		put(comp.op('state').par.const3value, n)
	review(comp)


def press(comp, n):
	"""Un pad de cue: con Store armado guarda ahí; si no, va."""
	if comp.par.Store.eval():
		comp.par.Store.val = False
		if not store_cue(comp, n):
			comp.par.Store.val = True
		return
	request(comp, n)


def step(comp, d):
	f = filled(comp)
	if not f:
		info(comp, 'No cues stored yet')
		return
	c = current(comp)
	if d > 0:
		request(comp, next((x for x in f if x > c), f[0]))
	else:
		request(comp, next((x for x in reversed(f) if x < c), f[-1]))


def beats(comp):
	if comp.par.Sync.eval() == 'timeline':
		return comp.op('libclock').module.beats()
	s = state(comp)
	f = absTime.frame
	if 'mb' not in s:
		s['mb'], s['mf'] = 0.0, f
	df = f - s['mf']
	if df < 0 or df > 600:
		df = 1
	s['mb'] += df / max(project.cookRate, 1.0) * comp.par.Bpm.eval() / 60.0
	s['mf'] = f
	return s['mb']


def flash(comp):
	comp.op('state').par.const1value = 1
	run("args[0].op('state').par.const1value = 0", comp, delayFrames=1)


# ---- Status, out1 y página Modules
def extra_status(comp):                      # build3 lo redefine
	return ''


def review(comp, full=True):
	s = state(comp)
	c = current(comp)
	armed = bool(comp.par.Store.eval())
	names = decks(comp)
	if not names:
		msg = 'No sceneCTRL found in this network'
	elif armed:
		msg = 'STORE: press a Cue'
	else:
		msg = title(comp, c) if c else 'No cue'
		if s.get('note'):
			msg += ' · ' + s['note']
		w = s.get('wait')
		if w is not None:
			msg += ' · waiting: %s' % title(comp, w[0])
		x = extra_status(comp)
		if x:
			msg += ' · ' + x
		auto = [label(comp, n) for n in names if ctrl(comp, n) is not None and deck(comp, n).get('use', True)
				and ctrl(comp, n).par.Auto.eval() != 'off']
		if auto:
			msg += ' · sceneCTRL Auto is on in ' + ', '.join(auto)
		msg += ' · %d sceneCTRL · %d cues' % (len(names), len(filled(comp)))
	info(comp, msg)
	st = comp.op('state').par
	put(st.const0value, c)
	put(st.const2value, 1 if armed else 0)
	show(comp, full)


# ---- eventos
def on_change(comp, par, prev):
	if par.readOnly:
		return
	n = par.name
	b = par.sequenceBlock
	if b is not None:
		names = decks(comp)
		if b.index >= len(names):
			return
		name = names[b.index]
		if n.endswith('scene'):
			set_scene(comp, name, int(par.eval()))
		elif n.endswith('alias') or n.endswith('use'):
			key = 'alias' if n.endswith('alias') else 'use'
			v = str(par.eval()) if key == 'alias' else bool(par.eval())
			d = dict(deck(comp, name))
			if d.get(key) != v:
				d[key] = v
				bank(comp)['decks'][name] = d
				write_bank(comp, keep_undo=False)
				review(comp)
		return
	if n == 'Cue':
		v = int(par.eval())
		if v != current(comp):
			if v:
				press(comp, v)
			else:
				put(par, current(comp))
	elif n == 'Quantize':
		cancel_wait(comp)
		review(comp)
	elif n in ('Store', 'Cues') or n.startswith('Name'):
		state(comp)['note'] = ''
		review(comp)


def set_scene(comp, name, v):
	"""Editar a mano la escena de un sceneCTRL en el cue actual (no lanza nada)."""
	n = current(comp)
	c = dict(cue(comp, n) or {})
	if v == int(c.get(name, 0)):
		return
	if not n:
		review(comp)
		info(comp, 'Choose a cue first')
		return
	if v:
		c[name] = v
	else:
		c.pop(name, None)
	if c:
		bank(comp)['cues'][str(n)] = c
	else:
		bank(comp)['cues'].pop(str(n), None)
	write_bank(comp)
	state(comp)['note'] = 'edited'
	review(comp)


def on_pulse(comp, par):
	n = par.name
	if n.startswith('Go') and n[2:].isdigit():
		press(comp, int(n[2:]))
	elif n == 'Next':
		step(comp, 1)
	elif n == 'Prev':
		step(comp, -1)
	elif n == 'Update':
		store_cue(comp, current(comp))
	elif n == 'Storenew':
		e = next((i for i in range(1, used(comp) + 1) if not cue(comp, i)), None)
		if e is None:
			info(comp, 'All %d cues are full: raise Cues Used' % used(comp))
		else:
			store_cue(comp, e)
	elif n == 'Clearcue':
		clear_cue(comp, current(comp))
	elif n == 'Undo':
		undo(comp)
	elif n == 'Resync':
		if comp.par.Sync.eval() == 'timeline':
			comp.op('libclock').module.resync()
		else:
			state(comp)['mb'] = 0.0
		cancel_wait(comp)
		review(comp)


def tick(comp, frame):
	v = int(comp.par.Cue.eval())                 # dos cambios seguidos entre avisos del Parameter Execute no llegan
	if v != current(comp):
		on_change(comp, comp.par.Cue, None)
	s = state(comp)
	w = s.get('wait')
	if w is not None and beats(comp) >= w[1] - 1e-6:
		cancel_wait(comp)
		fire(comp, w[0])
	s['ntick'] = s.get('ntick', 0) + 1
	if s['ntick'] % 30 == 0:
		review(comp, scan(comp))


def on_start(comp):
	s = state(comp)
	for k in ('bank', 'sig', 'ids', 'wait'):
		s.pop(k, None)
	comp.par.Store.val = False
	scan(comp)
	cancel_wait(comp)
	review(comp)
'''
text_dat('libclock', -425, 300, LIBCLOCK)
u = text_dat('util', -600, 300, UTIL)
b = comp.op('bank')
if b is None:
	b = make(textDAT, 'bank', -600, 450)
	b.text = ''

pe = make(parameterexecuteDAT, 'list_exec', -600, 150)
pe.text = '''# list_exec: pars del propio cueCTRL → util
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
for n, v in (('op', '..'), ('pars', '*'), ('custom', True), ('builtin', False), ('valuechange', True),
			 ('onpulse', True), ('active', True)):
	setpar(pe, n, v)

st = make(executeDAT, 'start', -600, 0)
st.text = '''# start: al abrir el proyecto o soltar el .tox, y cada frame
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
for n in ('start', 'create', 'framestart', 'active'):
	setpar(st, n, True)

# ---------------------------------------------------------------------------
# 3. Salida
# ---------------------------------------------------------------------------
sc = make(constantCHOP, 'state', -300, 0)
CH = ('cue', 'change', 'armed', 'waiting')
if sc.seq.const.numBlocks < len(CH):
	sc.seq.const.numBlocks = len(CH)
for i, n in enumerate(CH):
	setpar(sc, 'const%dname' % i, n)
no = make(nullCHOP, 'null_out', -125, 0)
connect(no, 0, sc)
o1 = make(outCHOP, 'out1', 50, 0)
setpar(o1, 'label', 'state')
connect(o1, 0, no)
comp.par.opviewer = './null_out'
comp.viewer = True
comp.showCustomOnly = True
b1 = comp.op('build1')
if b1 is not None:
	b1.nodeX, b1.nodeY = -900, 300

comp.clearScriptErrors(recurse=True)
pe.cook(force=True)
u.module.on_start(comp)
print('build1: hecho,', comp.par.Info.eval())
