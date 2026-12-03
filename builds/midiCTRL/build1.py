# midiCTRL — build1: MIDI learn y control de parámetros (fase 1)
# Ejecutar DENTRO del COMP (Text DAT build1 → Run Script). Idempotente; conserva el panel y los mapeos.
#
#   midi_in (MIDI In DAT, id = la fila del dispositivo en /local/midi/device) → midi_callbacks → util.on_midi
#       Learn: el mensaje completa el mapeo · si no: aplica los mapeos de ese control (Python por mensaje)
#   learn_watch (Parameter Execute sobre los COMPs del proyecto, activo solo en Learn) → util.on_par
#   values (Constant: un canal por mapeo, 0–1) → null_values → out1 · last (ch, type, num, value) → null_last → out2
#   panel_text (DAT, solo se reescribe si cambia) → panel (Text TOP, tile del nodo)
#
# Mapeos = secuencia de parámetros Map (página Mappings): Name, Target (relativo al padre del módulo),
# Parameter, Chan, Msg (CC / Note), Number, Min, Max, Mode, Invert, Bank, Delete.
# 1.2.0: un control puede llevar varios mapeos (se aplican todos, en el orden de la lista); Same Control decide qué
# hace Learn con los que ya tenía (session / replace / add) y el LED lo lleva el primero (build2, led_owner).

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

def ro_str(page, name, label):
	p = page.appendStr(name, label=label)[0]
	p.readOnly = True
	return p

MODES = ['auto', 'toggle', 'momentary', 'pickup', 'relative', 'relative64']
MODE_LABELS = ['Auto (by parameter type)', 'Toggle (note: flip)', 'Momentary (note: while held)',
			   'Pickup (no jumps)', 'Relative (encoder, 2s complement)', 'Relative 64 (encoder, offset 64)']
MAPF = ['name', 'target', 'par', 'chan', 'msg', 'number', 'min', 'max', 'mode', 'invert', 'mbank', 'ledon', 'ledoff',
		'ledpar', 'ledval']

# ---------------------------------------------------------------------------
# 1. Parámetros (los mapeos se conservan aparte: son datos del autor)
# ---------------------------------------------------------------------------
PAGES = ('MIDI', 'Learn', 'Mappings')
saved = {}
for pg in comp.customPages:
	if pg.name in PAGES:
		for p in pg.pars:
			# Learnpad es de solo lectura pero es un dato del autor (el pad elegido): también se conserva
			if (not p.readOnly or p.name == 'Learnpad') and p.style not in ('Pulse', 'Momentary', 'Sequence') and p.sequenceBlock is None:
				saved[p.name] = p.val
maps = []
seq = getattr(comp.seq, 'Map', None)
if seq is not None:
	for b in seq.blocks:
		row = {}
		for f in MAPF:
			p = getattr(b.par, f.capitalize(), None)
			row[f] = p.eval() if p is not None else None
		maps.append(row)
for pg in list(comp.customPages):
	if pg.name in PAGES:
		pg.destroy()

pg = comp.appendCustomPage('MIDI')
p = pg.appendStrMenu('Device', label='Device')[0]
p.default = p.val = 'none'                       # un nombre de menú vacío no vale
pg.appendPulse('Rescan', label='Rescan Devices')
p = pg.appendInt('Deviceid', label='Device ID (in /local/midi/device)')[0]
p.readOnly = True
pmenu(pg, 'Channel', 'Channel', ['all'] + [str(i) for i in range(1, 17)], ['All'] + [str(i) for i in range(1, 17)], 'all')
p = ro_str(pg, 'Lastmsg', 'Last Message')
p.startSection = True

pg = comp.appendCustomPage('Learn')
toggle(pg, 'Learn', 'Learn', False)
ro_str(pg, 'Status', 'Status')
# 1.2.0: un control puede llevar varios mapeos (pad = escena + efecto). Sustituye al toggle Replace (On → session,
# Off → add, ver el restore)
pmenu(pg, 'Samecontrol', 'Same Control', ['session', 'replace', 'add'],
	  ['Add in This Learn (replace older)', 'Replace', 'Add (keep all)'], 'session')
p = ro_str(pg, 'Learnpad', 'Learn Pad (toggles Learn)')
p.startSection = True
pg.appendPulse('Setlearnpad', label='Set Learn Pad (next control)')
pg.appendPulse('Clearlearnpad', label='Clear Learn Pad')

pg = comp.appendCustomPage('Mappings')
p = pg.appendInt('Count', label='Mappings')[0]
p.readOnly = True
pg.appendPulse('Clearall', label='Clear All Mappings')
pg.appendSequence('Map', label='Map')
pg.appendStr('Name', label='Name')
pg.appendStr('Target', label='Target (module)')
pg.appendStr('Par', label='Parameter')
p = pg.appendInt('Chan', label='Channel')[0]      # no 'Channel': ya existe en la página MIDI
p.min, p.max, p.normMin, p.normMax, p.clampMin, p.clampMax = 1, 16, 1, 16, True, True
p.default = 1
p = pg.appendMenu('Msg', label='Message')[0]
p.menuNames, p.menuLabels = ['cc', 'note'], ['CC', 'Note']
p = pg.appendInt('Number', label='CC / Note Number')[0]
p.min, p.max, p.normMin, p.normMax, p.clampMin, p.clampMax = 0, 127, 0, 127, True, True
p = pg.appendFloat('Min', label='Min')[0]
p.default = 0
p = pg.appendFloat('Max', label='Max')[0]
p.default = 1
p = pg.appendMenu('Mode', label='Mode')[0]
p.menuNames, p.menuLabels = MODES, MODE_LABELS
pg.appendToggle('Invert', label='Invert')
p = pg.appendInt('Mbank', label='Bank (0 = all)')[0]    # no 'Bank': ya existe en la página Banks (fase 2)
p.min, p.max, p.normMin, p.normMax, p.clampMin, p.clampMax = 0, 8, 0, 8, True, True
p = pg.appendInt('Ledon', label='LED On (feedback value / color)')[0]
p.min, p.max, p.normMin, p.normMax, p.clampMin, p.clampMax = 0, 127, 0, 127, True, True
p.default = 127
p = pg.appendInt('Ledoff', label='LED Off')[0]
p.min, p.max, p.normMin, p.normMax, p.clampMin, p.clampMax = 0, 127, 0, 127, True, True
# el LED sigue a otro par del mismo módulo (pad de Scene 3: encendido mientras Scene = 3); vacío = el del par mapeado
pg.appendStr('Ledpar', label='LED Follows (par of the module)')
pg.appendStr('Ledval', label='LED When (value)')
pg.appendPulse('Delete', label='Delete')
comp.seq.Map.blockSize = 16
comp.seq.Map.numBlocks = max(len(maps), 1)       # una secuencia tiene al menos 1 bloque: vacío = sin mapeos
for k, row in enumerate(maps):
	if row.get('ledon') is None:                     # mapeos de antes de LED On / Off
		row['ledon'], row['ledoff'] = 127, 0
	for f in MAPF:
		p = getattr(comp.par, 'Map%d%s' % (k, f), None)
		if p is not None and row.get(f) is not None:
			try:
				p.val = row[f]
			except Exception as e:
				print('restore: AVISO, mapeo', k, f, e)

for name, val in saved.items():
	p = getattr(comp.par, name, None)
	if p is None:
		continue
	try:
		if p.style == 'Menu' and str(val) not in p.menuNames:
			print('restore: %s=%r ya no es válido, queda %r' % (name, val, p.val))
		else:
			p.val = val
	except Exception as e:
		print('restore: AVISO', name, e)
if 'Replace' in saved and 'Samecontrol' not in saved:   # 1.1 → 1.2: el toggle Replace pasa al menú Same Control
	comp.par.Samecontrol.val = 'session' if saved['Replace'] else 'add'
	print('restore: Replace=%r → Same Control %r' % (saved['Replace'], comp.par.Samecontrol.eval()))
print('build1: parámetros OK (%d mapeos)' % sum(1 for m in maps if m.get('target')))

# ---------------------------------------------------------------------------
# 2. util
# ---------------------------------------------------------------------------
UTIL = '''# util: dispositivo, learn y aplicación de los mapeos (todo por evento: mensaje MIDI o cambio de par).
import re

STATE = {}                     # por ruta del COMP: learn pendiente, último x por mapeo, caché de índice
F = ['name', 'target', 'par', 'chan', 'msg', 'number', 'min', 'max', 'mode', 'invert', 'mbank', 'ledon', 'ledoff',
	 'ledpar', 'ledval']


def state(comp):
	return STATE.setdefault(comp.path, {})


# ---- dispositivo
def inputs():
	t = op('/local/midi/midi_inputs')
	return [t[r, 0].val for r in range(t.numRows)] if t is not None else []


def outputs():
	t = op('/local/midi/midi_outputs')
	return [t[r, 0].val for r in range(t.numRows)] if t is not None else []


def rescan(comp):
	names = inputs()
	p = comp.par.Device
	p.menuNames = ['none'] + names
	p.menuLabels = ['(none)'] + names
	ensure_device(comp)


def ensure_device(comp):
	"""Fila del dispositivo en /local/midi/device (la del MIDI Device Mapper): la reutiliza si ya está o
	añade una con el siguiente id libre. No toca las demás."""
	name = comp.par.Device.eval()
	mi = comp.op('midi_in')
	if not name or name == 'none':
		mi.par.active = False
		comp.par.Deviceid.val = 0
		status(comp)
		return 0
	t = op('/local/midi/device')
	if t is None:
		return 0
	ids = []
	for r in range(1, t.numRows):
		try:
			ids.append(int(t[r, 'id'].val))
		except Exception:
			pass
		if t[r, 'indevice'].val == name:
			did = int(t[r, 'id'].val)
			break
	else:
		did = max(ids) + 1 if ids else 1
		outn = name if name in outputs() else ''
		row = {'id': did, 'indevice': name, 'outdevice': outn, 'definition': '', 'channel': ''}
		t.appendRow([row.get(t[0, c].val, '') for c in range(t.numCols)])
	mi.par.id = did
	mi.par.active = True
	comp.par.Deviceid.val = did
	status(comp)
	return did


# ---- mapeos (secuencia Map)
EMPTY = {'name': '', 'target': '', 'par': '', 'chan': 1, 'msg': 'cc', 'number': 0, 'min': 0.0, 'max': 1.0,
		 'mode': 'auto', 'invert': False, 'mbank': 0, 'ledon': 127, 'ledoff': 0, 'ledpar': '', 'ledval': ''}


def nmaps(comp):
	# Una secuencia tiene al menos 1 bloque: un único bloque sin Target = ningún mapeo
	n = comp.seq.Map.numBlocks
	if n == 1 and not comp.par.Map0target.eval():
		return 0
	return n


def get_map(comp, k):
	d = {}
	for f in F:
		p = getattr(comp.par, 'Map%d%s' % (k, f), None)
		d[f] = p.eval() if p is not None else None
	return d


def set_map(comp, k, d):
	for f, v in d.items():
		p = getattr(comp.par, 'Map%d%s' % (k, f), None)
		if p is not None and v is not None:
			p.val = v


def invalidate(comp):
	"""La lista de mapeos cambió: índice y canales de out1 de nuevo (al momento, no en el siguiente mensaje)."""
	s = state(comp)
	s.pop('index', None)
	s.pop('names', None)
	index(comp)


def index(comp):
	"""(canal, msg, número) → bloques. En caché; se invalida cuando cambia la lista (param_exec)."""
	s = state(comp)
	if s.get('index') is None:
		idx = {}
		for k in range(nmaps(comp)):
			m = get_map(comp, k)                         # los datos del mapeo, ya leídos: por mensaje no se leen pars
			idx.setdefault((int(m['chan']), m['msg'], int(m['number'])), []).append((k, m))
		s['index'] = idx
		refresh_values(comp)
	return s['index']


def target(comp, m):
	o = comp.parent().op(m['target']) if m['target'] else None
	if o is None:
		o = op(m['target']) if m['target'] else None
	return getattr(o.par, m['par'], None) if o is not None and m['par'] else None


def kind(par):
	if par.isPulse or par.isMomentary:
		return 'pulse'
	if par.isToggle:
		return 'toggle'
	if par.isMenu:
		return 'menu'
	if par.isNumber:
		return 'num'
	return None


def rel_path(comp, o):
	base = comp.parent()
	return o.path[len(base.path) + 1:] if o.path.startswith(base.path + '/') else o.path


def same_control(comp, ctl, bank):
	"""Bloques de ese control (canal, msg, número) activos en ese banco, en el orden de la lista."""
	out = []
	for k in range(nmaps(comp)):
		m = get_map(comp, k)
		if (int(m['chan']), m['msg'], int(m['number'])) == tuple(ctl) and int(m['mbank'] or 0) in (0, bank):
			out.append((k, m))
	return out


def add_map(comp, par, ctl):
	"""Same Control: session = un control acumula pars dentro de una sesión de Learn y lo que tenía de antes se
	sustituye la primera vez (fuera de Learn, p. ej. Quick Map, como replace); replace = el nuevo sustituye a todos;
	add = siempre se añade. El mismo par en el mismo control nunca se duplica."""
	ch, msg, n = ctl
	p = comp.par
	s = state(comp)
	bank = 0 if par.owner.path == comp.path else current_bank(comp)   # los pars del propio módulo (bancos): siempre activos
	how = p.Samecontrol.eval()
	if how == 'session' and not p.Learn.eval():
		how = 'replace'
	lk = s.setdefault('learnkeys', set())                # controles ya mapeados en esta sesión de Learn
	skey = (ch, msg, n, bank)
	tgt = rel_path(comp, par.owner)
	for k, m in reversed(same_control(comp, ctl, bank)):
		if how == 'replace' or (how == 'session' and skey not in lk) or (m['target'] == tgt and m['par'] == par.name):
			delete_map(comp, k)
	lk.add(skey)
	k = nmaps(comp)
	if k >= comp.seq.Map.numBlocks:
		comp.seq.Map.numBlocks = k + 1                # si no, reutiliza el bloque vacío
	lo, hi = 0.0, 1.0
	if kind(par) == 'num':
		lo, hi = par.normMin, par.normMax
		if hi <= lo:
			lo, hi = (par.min, par.max) if par.max > par.min else (0.0, 1.0)
	set_map(comp, k, {'name': '%s %s' % (par.owner.name, par.name), 'target': rel_path(comp, par.owner), 'par': par.name,
					  'chan': ch, 'msg': msg, 'number': n, 'min': lo, 'max': hi, 'mode': 'auto', 'invert': False,
					  'mbank': bank, 'ledon': 127, 'ledoff': 0, 'ledpar': '', 'ledval': ''})
	h = state(comp).get('ledhint')
	if h is not None and (par.owner.path, par.name) == (h[0], h[1]):
		set_map(comp, k, {'ledpar': h[2], 'ledval': h[3]})   # Learn vio qué par cambia este botón (ver led_hint)
	invalidate(comp)
	both = same_control(comp, ctl, bank)
	if len(both) > 1:                                # varios pars en este control: todos, en el orden en que se aplican
		names = ' + '.join(m['par'] for j, m in both)
		names = names if len(names) <= 34 else names[:33] + '~'
		s['lastmap'] = '%s <- %s %d ch%d (%d)' % (names, msg.upper(), n, ch, len(both))
	else:
		s['lastmap'] = '%s.%s <- %s %d ch%d' % (par.owner.name, par.name, msg.upper(), n, ch)
	comp.par.Count.val = nmaps(comp)


def delete_map(comp, k):
	n = nmaps(comp)
	for j in range(k, n - 1):                        # desplaza los de detrás y quita el último
		set_map(comp, j, get_map(comp, j + 1))
	if n > 1:
		comp.seq.Map.numBlocks = n - 1
	else:
		set_map(comp, 0, EMPTY)                      # el último: queda el bloque vacío
	s = state(comp)
	s.pop('prev', None)
	invalidate(comp)
	comp.par.Count.val = nmaps(comp)


def clear_all(comp):
	comp.seq.Map.numBlocks = 1
	set_map(comp, 0, EMPTY)
	invalidate(comp)
	comp.par.Count.val = 0
	status(comp)


# ---- learn
def learn_scope(comp):
	"""COMPs con parámetros propios bajo el padre del módulo (no el propio módulo)."""
	out = []
	for o in comp.parent().findChildren(type=COMP, depth=None):
		if o.path == comp.path or o.path.startswith(comp.path + '/'):
			continue
		if o.customPars:
			out.append(o.path)
	return out


def set_learn(comp, on):
	s = state(comp)
	s['par'] = s['ctl'] = None
	s.pop('ledhint', None)
	s.pop('learnkeys', None)                         # Same Control = session: cada Learn empieza de cero
	s['handsig'] = undo_sig()                        # lo que ya había en la lista de deshacer no es un gesto nuevo
	w = comp.op('learn_watch')
	if on:
		w.par.op = ' '.join(learn_scope(comp))
	w.par.active = bool(on)
	comp.op('exec_start').par.framestart = bool(on)  # learn_tick: solo corre con Learn encendido
	if comp.par.Learn.eval() != bool(on):
		comp.par.Learn.val = bool(on)
	status(comp)


def learn_tick(comp):
	"""Frame Start, solo con Learn: una vez por segundo, los módulos añadidos (o quitados) con Learn ya encendido."""
	s = state(comp)
	s['nscope'] = s.get('nscope', 0) + 1
	if s['nscope'] % 60:
		return
	w = comp.op('learn_watch')
	scope = ' '.join(learn_scope(comp))
	if w.par.op.val != scope:
		w.par.op = scope
		w.cook(force=True)                           # no avisa de cambios anteriores a su primer cook


def on_par(comp, par):
	"""Desde learn_watch: un parámetro movido a mano mientras Learn está activo."""
	if not comp.par.Learn.eval() or par.readOnly or par.mode != ParMode.CONSTANT or kind(par) is None:
		return
	if par.owner.path == comp.path and not self_par_ok(comp, par):
		return
	s = state(comp)
	if (par.owner.path, par.name) in s.get('written', {}).get(absTime.frame, ()):  # lo escribió el propio midiCTRL
		return
	who = (par.owner.path, par.name)
	lp = s.get('lastpar')
	if lp is not None and lp[0] != who and absTime.frame - lp[1] <= 30 and kind(par) != 'pulse':
		# otro par que cambia justo después del que tocó el autor (Next Bank → Bank, Scene 3 → Scene): el aviso llega
		# un par de frames después y es una consecuencia, no lo que se quiere mapear. Un pulso (otro botón) sí cuenta
		led_hint(comp, lp, par)
		return
	if kind(par) != 'pulse' and not user_change(comp, par, who):
		return                                   # lo cambió un módulo por código (Auto Switch…), no el autor
	s['lastpar'] = (who, absTime.frame, kind(par))
	s['par'] = par
	if s.get('ctl') is not None:
		add_map(comp, par, s['ctl'])
		s['justmapped'] = s['ctl']
		s['par'] = s['ctl'] = None
	else:
		s['justmapped'] = None                       # parámetro nuevo: el mismo control ya puede mapearse otra vez
	status(comp)


def user_change(comp, par, who):
	"""¿Lo cambió el autor desde la interfaz? Un cambio a mano entra en la lista de deshacer de TD
	('Parameter Change: <label>') desde el primer valor de un arrastre; lo que un módulo cambia por código (Auto
	Switch de switcherMIX: Scene en cada beat) no. Los pulsos no dejan entrada: on_par los acepta siempre.
	TD guarda mal los caracteres que no son ASCII ('×' llega como dos letras): se comparan sin ellos. Reset, pegar y
	soltar no llevan el nombre: valen si la entrada es nueva desde que se encendió Learn."""
	try:
		if not ui.undo.globalState:
			return True                          # sin deshacer no hay forma de saberlo: como antes
		st = ui.undo.undoStack
	except Exception:
		return True
	if not st:
		return False
	s = state(comp)
	pre = 'Parameter Change: '
	if st[0].startswith(pre):
		if plain(st[0][len(pre):]) != plain(par.label):
			return False
	elif st[0] not in HAND or undo_sig() == s.get('handsig'):
		return False
	sig = (len(st), tuple(st[:3]))
	lp = s.get('lastpar')
	if sig == s.get('undosig') and (lp is None or lp[0] != who):
		return False                             # la misma entrada ya usada y otro par: no es un gesto nuevo
	s['undosig'] = sig
	return True


HAND = ('Parameter Change', 'Reset Parameter', 'Paste Parameter', 'Drop Parameter', 'Drop Parameter(s)',
		'Drop Script Parameter')


def plain(t):
	return re.sub('[^ -~]+', '', t).strip()


def undo_sig():
	try:
		st = ui.undo.undoStack
		return (len(st), tuple(st[:3]))
	except Exception:
		return None


def led_hint(comp, lp, par):
	"""Learn: un botón con número (Go3) que pone otro par del mismo módulo a ese número (Scene = 3) → su LED sigue
	a ese par (LED Follows / LED When). Next / Prev / Random no tienen número: no se rellena. Vale en los dos
	órdenes: si el mapeo ya existe se rellena ahora; si no, add_map lo usa al crearlo."""
	(path, name), kd = lp[0], (lp[2] if len(lp) > 2 else None)
	mt = re.search(r'(\\d+)$', name)
	if kd != 'pulse' or mt is None or par.owner.path != path:
		return
	n = int(mt.group(1))
	if par.isMenu:
		ok = par.eval() == str(n)
	elif par.isNumber:
		ok = abs(float(par.eval()) - n) < 1e-6
	else:
		ok = False
	if not ok:
		return
	s = state(comp)
	s['ledhint'] = (path, name, par.name, str(n))
	for k in range(nmaps(comp)):
		m = get_map(comp, k)
		o = comp.parent().op(m['target']) if m['target'] else None
		if o is not None and o.path == path and m['par'] == name and not m.get('ledpar'):
			set_map(comp, k, {'ledpar': par.name, 'ledval': str(n)})
			invalidate(comp)


# ---- MIDI
def on_midi(comp, msg, ch, num, val, raw=None):
	p = comp.par
	s = state(comp)
	m = msg.lower()
	if 'control' in m:
		mt = 'cc'
	elif 'note' in m:
		mt = 'note'
		if 'off' in m:
			val = 0
	else:
		return
	ch, num, val = int(ch), int(num), int(val)
	if raw is not None and len(raw) >= 2:
		# desfase entre lo que da el MIDI In DAT (índice y canal) y los bytes reales: el feedback manda bytes
		# crudos con esta corrección (con sendNoteOn se encendía el pad de al lado)
		# por tipo de mensaje (notas y CC podrían no numerarse igual en TD)
		off = (int(raw[1]) - num, (int(raw[0]) & 0x0F) - ch)
		offs = comp.fetch('midi_off', None, search=False)
		offs = dict(offs) if isinstance(offs, dict) else {}
		if offs.get(mt) != off:
			offs[mt] = off
			comp.store('midi_off', offs)                # se guarda con el proyecto: Send All acierta al abrirlo
	if p.Channel.eval() != 'all' and str(ch) != p.Channel.eval():
		return
	s['last'] = (ch, mt, num, val)
	write_last(comp, ch, mt, num, val)
	key = (ch, mt, num)
	if pre_midi(comp, key, mt, val):                     # fase 2: Quick Map
		return
	if s.pop('await_pad', False):
		p.Learnpad.val = '%s:%d:%d' % (mt, ch, num)
		s['padprev'] = val
		status(comp)
		return
	if p.Learnpad.eval() == '%s:%d:%d' % (mt, ch, num):   # pad de Learn: alterna al pulsar
		if val > 63 and s.get('padprev', 0) <= 63:
			set_learn(comp, not p.Learn.eval())
		s['padprev'] = val
		return
	if p.Learn.eval():
		if mt == 'note' and val == 0:                    # el note off de la nota que se acaba de aprender
			return
		if s.get('justmapped') == key:
			# lo que sigue mandando el control recién mapeado (el CC al soltar un botón, una perilla que se sigue
			# moviendo) no queda pendiente: si no, el siguiente parámetro se mapeaba a ese control y pisaba el anterior
			return
		s['justmapped'] = None
		s['ctl'] = key
		if s.get('par') is not None:
			add_map(comp, s['par'], key)
			s['par'] = s['ctl'] = None
			s['justmapped'] = key
		status(comp)
		return
	for k, m in index(comp).get(key, ()):
		apply_map(comp, k, m, mt, val)


def apply_map(comp, k, m, mt, val):
	if not bank_on(comp, m):
		return
	par = target(comp, m)
	if par is None:
		return
	s = state(comp)
	prev = s.setdefault('prev', {})
	x = val / 127.0
	mode = m['mode']
	if m['invert'] and not mode.startswith('relative'):
		x = 1.0 - x
	px = prev.get(k)
	prev[k] = x
	set_value(comp, k, x)                           # out1: la posición del control (también en pulsos / pickup)
	kd = kind(par)
	lo, hi = float(m['min']), float(m['max'])
	press = mt == 'note' and val > 0
	new = None
	if mode.startswith('relative') and mt == 'cc':
		d = val if val < 64 else val - 128             # complemento a 2: 1 = +1, 127 = −1
		if mode == 'relative64':
			d = val - 64                               # binario desplazado: 65 = +1, 63 = −1
		if m['invert']:
			d = -d
		if kd == 'num':
			step = d if par.isInt else d * (hi - lo) / 127.0   # Int: de 1 en 1 (una fracción se perdería al redondear)
			v = par.eval() + step
			new = min(max(v, min(lo, hi)), max(lo, hi))
		elif kd == 'menu' and d:
			new = ('menu', max(0, min(len(par.menuNames) - 1, par.menuIndex + (1 if d > 0 else -1))))
		elif kd == 'toggle' and d:
			new = d > 0
		elif kd == 'pulse' and d:
			par.pulse()
	elif kd == 'num':
		if mt == 'note':
			if mode == 'toggle':
				if press:
					new = lo if abs(par.eval() - hi) < abs(par.eval() - lo) else hi
			else:
				new = hi if press else lo
		else:
			v = lo + x * (hi - lo)
			if mode == 'pickup':
				# sin saltos: escribe cuando el control alcanza (o cruza) el valor actual del parámetro
				cur = (par.eval() - lo) / (hi - lo) if hi != lo else 0.0
				picked = s.setdefault('picked', {})
				if picked.get(k) is not None and abs(par.eval() - picked[k]) > 1e-6:
					picked[k] = None                     # lo cambió otro (ratón): hay que volver a recogerlo
				if picked.get(k) is None:
					if abs(x - cur) < 0.03 or (px is not None and (px - cur) * (x - cur) <= 0):
						picked[k] = v
					else:
						v = None
				if v is not None:
					picked[k] = int(round(v)) if par.isInt else v
			if v is not None:
				new = v
		if new is not None and par.isInt:
			new = int(round(new))
	elif kd == 'toggle':
		if mt == 'note':
			if mode == 'momentary':
				new = press
			elif press:
				new = not par.eval()
		else:
			new = x >= 0.5
	elif kd == 'pulse':
		if (mt == 'note' and press) or (mt == 'cc' and x >= 0.5 and (px is None or px < 0.5)):
			par.pulse()
	elif kd == 'menu':
		n = len(par.menuNames)
		if n:
			if mt == 'note':
				if press:
					new = ('menu', (par.menuIndex + 1) % n)
			else:
				new = ('menu', min(int(x * n), n - 1))
	if new is None:
		return
	w = s.setdefault('written', {})
	w.clear() if absTime.frame not in w else None
	w.setdefault(absTime.frame, set()).add((par.owner.path, par.name))
	wrote(comp, k, m, par)                           # ANTES de escribir: el aviso de cambio puede llegar al momento
	if isinstance(new, tuple):
		if par.menuIndex != new[1]:
			par.menuIndex = new[1]
	elif par.eval() != new:
		par.val = new


# ---- accesores que la fase 2 redefine al final del módulo (Python busca el nombre al llamarlo)
def bank_on(comp, m):
	"""Bancos: en la fase 1 todos los mapeos están activos."""
	return True


def current_bank(comp):
	return 0


def self_par_ok(comp, par):
	"""Pars del propio módulo que se pueden mapear con Learn (fase 2: Bank, Next / Prev Bank, Send All)."""
	return False


def pre_midi(comp, key, mt, val):
	"""Antes de learn / aplicar (fase 2: Quick Map). True = mensaje consumido."""
	return False


def wrote(comp, k, m, par):
	"""Justo antes de escribir un par desde MIDI (fase 2: el feedback no lo devuelve)."""
	return


def extra_status(comp):
	return []


# ---- salidas
def chan_name(m, k):
	n = re.sub(r'[^A-Za-z0-9_]', '_', (m['name'] or 'map%d' % k).strip()) or 'map%d' % k
	return n if not n[0].isdigit() else 'm' + n


def refresh_values(comp):
	c = comp.op('values')
	n = nmaps(comp)
	names = [chan_name(get_map(comp, k), k) for k in range(n)]
	seen = {}
	for i, nm in enumerate(names):                     # nombres únicos
		if nm in seen:
			names[i] = '%s_%d' % (nm, i)
		seen[nm] = 1
	c.seq.const.numBlocks = max(n, 1)
	if n == 0:
		c.par.const0name = 'none'
		c.par.const0value = 0
	for i, nm in enumerate(names):
		if c.par['const%dname' % i].eval() != nm:
			c.par['const%dname' % i] = nm
	state(comp)['names'] = names
	comp.par.Count.val = n


def set_value(comp, k, x):
	c = comp.op('values')
	p = c.par['const%dvalue' % k]
	if p is not None and p.eval() != x:
		p.val = x


def write_last(comp, ch, mt, num, val):
	c = comp.op('last')
	for i, v in enumerate((ch, 0 if mt == 'cc' else 1, num, val / 127.0)):
		if c.par['const%dvalue' % i].eval() != v:
			c.par['const%dvalue' % i] = v
	txt = '%s %d  ch %d  = %d' % ('CC' if mt == 'cc' else 'Note', num, ch, val)
	comp.par.Lastmsg.val = txt
	status(comp)


def status(comp):
	p = comp.par
	s = state(comp)
	if p.Learn.eval():
		if s.get('par') is not None:
			st = 'LEARN: %s.%s - now move a control' % (s['par'].owner.name, s['par'].name)
		elif s.get('ctl') is not None:
			st = 'LEARN: %s %d ch%d - now move a parameter' % (s['ctl'][1].upper(), s['ctl'][2], s['ctl'][0])
		else:
			st = 'LEARN: move a parameter and a control'
	elif s.get('await_pad'):
		st = 'Press the pad / control for Learn'
	else:
		st = 'Ready'
	if p.Status.eval() != st:
		p.Status.val = st
	dev = p.Device.eval() if p.Device.eval() not in ('', 'none') else '(no device)'
	lines = ['DEVICE  %s' % dev, st, 'LAST    %s' % (p.Lastmsg.eval() or '-'),
			 'MAP     %s' % s.get('lastmap', '-'), 'MAPS    %d' % nmaps(comp)] + extra_status(comp)
	t = comp.op('panel_text')
	txt = chr(10).join(lines)
	if t.text != txt:
		t.text = txt


def init(comp):
	STATE.pop(comp.path, None)
	comp.par.Lastmsg.val = ''                       # el último mensaje de la sesión anterior no sirve
	for i in range(4):
		comp.op('last').par['const%dvalue' % i] = 0
	rescan(comp)
	set_learn(comp, False)
	invalidate(comp)
	index(comp)
	status(comp)
'''
u = make(textDAT, 'util', -600, 300)
u.par.language = 'python'
u.text = UTIL

# ---------------------------------------------------------------------------
# 3. Red
# ---------------------------------------------------------------------------
MCB = '''# midi_callbacks: cada mensaje al util
def onReceiveMIDI(dat, event):
	raw = bytes(event.byteData) if getattr(event, 'byteData', None) is not None else None
	op('util').module.on_midi(parent(), event.message, event.channel, event.index, event.value, raw)
	return
'''
mc = make(textDAT, 'midi_callbacks', -425, 150)
mc.par.language = 'python'
mc.text = MCB
mi = make(midiinDAT, 'midi_in', -600, 150)
for d in list(mi.docked):
	if d is not mc:
		d.destroy()
setpar(mi, 'callbacks', 'midi_callbacks')
setpar(mi, 'maxlines', 10)

LW = '''# learn_watch: el parámetro que el autor mueve con el ratón mientras Learn está activo
def onValueChange(par, prev):
	op('util').module.on_par(parent(), par)
	return

def onPulse(par):
	op('util').module.on_par(parent(), par)
	return

def onValuesChanged(changes):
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
lw = make(parameterexecuteDAT, 'learn_watch', -250, 150)
lw.text = LW
setpar(lw, 'pars', '*')
setpar(lw, 'custom', True)
setpar(lw, 'builtin', False)
setpar(lw, 'valuechange', True)
setpar(lw, 'onpulse', True)
setpar(lw, 'active', False)

PE = '''# param_exec: pulsos y cambios del panel
def onPulse(par):
	u = op('util').module
	c = par.owner
	if par.name == 'Rescan':
		u.rescan(c)
	elif par.name == 'Setlearnpad':
		u.state(c)['await_pad'] = True
		u.status(c)
	elif par.name == 'Clearlearnpad':
		c.par.Learnpad.val = ''
	elif par.name == 'Clearall':
		u.clear_all(c)
	elif par.sequenceBlock is not None and par.name.endswith('delete'):
		u.delete_map(c, par.sequenceBlock.index)
		return                                       # borrar quita el último bloque: este par puede ya no existir
	return

def onValueChange(par, prev):
	u = op('util').module
	c = par.owner
	if par.name == 'Device':
		u.ensure_device(c)
	elif par.name == 'Learn':
		u.set_learn(c, par.eval())
	elif par.name.startswith('Map'):
		u.invalidate(c)
	return

def onValuesChanged(changes):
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
pe = make(parameterexecuteDAT, 'param_exec', -75, 150)
pe.text = PE
setpar(pe, 'op', '..')
setpar(pe, 'pars', '*')
setpar(pe, 'custom', True)
setpar(pe, 'builtin', False)
setpar(pe, 'valuechange', True)
setpar(pe, 'onpulse', True)

EX = '''# exec_start: al abrir el proyecto o crear el módulo, dispositivos y estado
def onStart():
	run('args[0].op("util").module.init(args[0])', parent(), delayFrames=2)
	return

def onCreate():
	run('args[0].op("util").module.init(args[0])', parent(), delayFrames=2)
	return

def onFrameStart(frame):                             # activo solo con Learn (util.set_learn)
	op('util').module.learn_tick(parent())
	return
'''
ex = make(executeDAT, 'exec_start', 100, 150)
ex.text = EX
for n in ('start', 'create'):
	setpar(ex, n, True)
for n in ('exit', 'framestart', 'frameend', 'playstatechange', 'devicechange', 'projectpresave', 'projectpostsave'):
	setpar(ex, n, False)

vc = make(constantCHOP, 'values', -600, -150)
nv = make(nullCHOP, 'null_values', -425, -150)
nv.inputConnectors[0].connect(vc)
o1 = make(outCHOP, 'out1', -250, -150)
o1.inputConnectors[0].connect(nv)
setpar(o1, 'label', 'values')
lc = make(constantCHOP, 'last', -600, -300)
lc.seq.const.numBlocks = 4
for i, n in enumerate(('ch', 'type', 'num', 'value')):
	setpar(lc, 'const%dname' % i, n)
nl = make(nullCHOP, 'null_last', -425, -300)
nl.inputConnectors[0].connect(lc)
o2 = make(outCHOP, 'out2', -250, -300)
o2.inputConnectors[0].connect(nl)
setpar(o2, 'label', 'last message')

pt = make(textDAT, 'panel_text', -600, -450)
pn = make(textTOP, 'panel', -425, -450)
setpar(pn, 'dat', 'panel_text')
setpar(pn, 'text', '')
setpar(pn, 'outputresolution', 'custom')
setpar(pn, 'resolutionw', 900)
setpar(pn, 'resolutionh', 260)
setpar(pn, 'fontsizex', 22)
setpar(pn, 'alignx', 'left')
setpar(pn, 'aligny', 'top')
setpar(pn, 'borderspace1', 18)
setpar(pn, 'borderspace2', 18)
setpar(pn, 'bgalpha', 1)
setpar(pn, 'bgcolorr', 0.07)
setpar(pn, 'bgcolorg', 0.07)
setpar(pn, 'bgcolorb', 0.08)

comp.par.opviewer = './panel'
comp.showCustomOnly = True
u.module.init(comp)
print('build1: hecho')
