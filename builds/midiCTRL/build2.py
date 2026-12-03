# midiCTRL — build2: presets, feedback por MIDI Out, Quick Map y bancos (fase 2)
# Ejecutar DENTRO del COMP después de build1 (Text DAT build2 → Run Script). Idempotente; conserva el panel.
#
#   Presets: los mapeos (y el pad de Learn) a un .json y de vuelta (Target relativo al padre del módulo)
#   Feedback: fb_watch (Parameter Execute sobre los módulos mapeados) → util.on_fb → midi_out (MIDI Out CHOP):
#       el valor vuelve al controlador (LEDs, faders motorizados) cuando el par cambia por otro lado
#   Quick Map: elegir un módulo, tocar el primer control de una fila → sus primeros N pars a N controles seguidos
#   Bancos: Bank 1–8; un mapeo de banco 0 está siempre activo; los demás solo en su banco. Bank, Next / Prev
#       Bank y Send All se pueden mapear con el mismo Learn
# util: accesores de build1 redefinidos al final del módulo (marca '# ---- fase 2 ----').

comp = me.parent()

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

def make(optype, name, x, y):
	o = comp.op(name)
	if o is not None and o.OPType != optype.__name__:
		o.destroy()
		o = None
	if o is None:
		o = comp.create(optype, name)
	o.nodeX, o.nodeY = x, y
	return o

def toggle(page, name, label, default):
	p = page.appendToggle(name, label=label)[0]
	p.default = p.val = default
	return p

def inum(page, name, label, default, lo, hi):
	p = page.appendInt(name, label=label)[0]
	p.default = p.val = default
	p.normMin, p.normMax = lo, hi
	p.min, p.max = lo, hi
	p.clampMin = p.clampMax = True
	return p

def pmenu(page, name, label, names, labels, default):
	p = page.appendMenu(name, label=label)[0]
	p.menuNames, p.menuLabels = names, labels
	p.default = p.val = default
	return p

# ---------------------------------------------------------------------------
# 1. Parámetros
# ---------------------------------------------------------------------------
PAGES = ('Banks', 'Quick Map', 'Feedback', 'Presets')
saved = {}
for pg in comp.customPages:
	if pg.name in PAGES:
		for p in pg.pars:
			if not p.readOnly and p.style not in ('Pulse', 'Momentary'):
				saved[p.name] = p.val
for pg in list(comp.customPages):
	if pg.name in PAGES:
		pg.destroy()

pg = comp.appendCustomPage('Banks')
toggle(pg, 'Usebanks', 'Use Banks', False)
inum(pg, 'Bank', 'Bank', 1, 1, 8)
pg.appendPulse('Banknext', label='Next Bank')
pg.appendPulse('Bankprev', label='Prev Bank')
for n in ('Bank', 'Banknext', 'Bankprev'):
	comp.par[n].enableExpr = 'me.par.Usebanks'

pg = comp.appendCustomPage('Quick Map')
pg.appendCOMP('Qmtarget', label='Module')
inum(pg, 'Qmcount', 'Controls', 8, 1, 16)
pmenu(pg, 'Qmkind', 'Parameters', ['sliders', 'buttons', 'all'],
	  ['Sliders (Float / Int / Menu)', 'Buttons (Toggle / Pulse)', 'All'], 'sliders')
pg.appendPulse('Qmstart', label='Quick Map (then touch the first control)')

pg = comp.appendCustomPage('Feedback')
toggle(pg, 'Feedback', 'Send Values Back (MIDI Out)', False)
p = pg.appendStrMenu('Outdevice', label='Out Device')[0]
p.default = p.val = 'same'
pg.appendPulse('Sendall', label='Send All')

pg = comp.appendCustomPage('Presets')
p = pg.appendFile('Presetfile', label='Preset File (.json)')[0]
p.default = p.val = ''
pg.appendPulse('Savepreset', label='Save')
pg.appendPulse('Loadpreset', label='Load')
toggle(pg, 'Merge', 'Load Adds (instead of Replace)', False)
p = pg.appendStr('Presetinfo', label='Info')[0]
p.readOnly = True

for name, val in saved.items():
	p = getattr(comp.par, name, None)
	if p is None:
		continue
	try:
		p.val = val
	except Exception as e:
		print('restore: AVISO', name, e)
try:
	comp.sortCustomPages(*[n for n in ('MIDI', 'Learn', 'Mappings', 'Banks', 'Quick Map', 'Feedback', 'Presets', 'About')
						   if n in [x.name for x in comp.customPages]])
except Exception as e:
	print('build2: AVISO, no pude ordenar páginas:', e)
print('build2: parámetros OK')

# ---------------------------------------------------------------------------
# 2. util (fase 2)
# ---------------------------------------------------------------------------
MARK = '# ---- fase 2 ----'
UTIL2 = MARK + '''
import json
import os

SELF_PARS = ('Bank', 'Banknext', 'Bankprev', 'Sendall')


# ---- bancos
def current_bank(comp):
	return int(comp.par.Bank.eval()) if comp.par.Usebanks.eval() else 0


def bank_on(comp, m):
	return not comp.par.Usebanks.eval() or int(m['mbank'] or 0) in (0, int(comp.par.Bank.eval()))


def self_par_ok(comp, par):
	return par.name in SELF_PARS


_learn_scope_1 = learn_scope


def learn_scope(comp):
	"""Los módulos del proyecto y el propio midiCTRL (para mapear Bank, Next / Prev Bank y Send All)."""
	return _learn_scope_1(comp) + [comp.path]


def bank_step(comp, d):
	p = comp.par
	p.Bank.val = (int(p.Bank.eval()) - 1 + d) % 8 + 1     # Learn: el cambio de Bank que sigue al pulso lo ignora on_par
	bank_changed(comp)


def bank_changed(comp):
	state(comp).pop('picked', None)              # Pickup: el banco nuevo se recoge de nuevo
	send_all(comp)
	status(comp)


# ---- Quick Map
def qm_start(comp):
	state(comp)['await_qm'] = True
	status(comp)


def qm_pars(comp, o):
	p = comp.par
	want = p.Qmkind.eval()
	out = []
	for par in o.customPars:
		if par.readOnly or par.mode != ParMode.CONSTANT:
			continue
		k = kind(par)
		if k is None:
			continue
		if want == 'sliders' and k not in ('num', 'menu'):
			continue
		if want == 'buttons' and k not in ('toggle', 'pulse'):
			continue
		out.append(par)
	return out


def pre_midi(comp, key, mt, val):
	s = state(comp)
	if not s.get('await_qm'):
		# pads (notas) con Feedback: el estado resultante vuelve al pad un frame después, al pulsar Y al soltar
		# (al soltar el pad apaga su LED aunque el Toggle siga en On)
		if mt == 'note' and fb_ready(comp) and not comp.par.Learn.eval():
			run('args[0].op("util").module.send_key(args[0], args[1])', comp, key, delayFrames=1)
		return False
	if mt == 'note' and val == 0:
		return True
	s['await_qm'] = False
	o = comp.par.Qmtarget.eval()
	if o is None:
		s['lastmap'] = 'Quick Map: choose a module first'
		status(comp)
		return True
	ch, msg, n0 = key
	pars = qm_pars(comp, o)[:int(comp.par.Qmcount.eval())]
	for i, par in enumerate(pars):
		if n0 + i > 127:
			break
		add_map(comp, par, (ch, msg, n0 + i))
	s['lastmap'] = 'Quick Map: %d pars of %s <- %s %d-%d' % (len(pars), o.name, msg.upper(), n0, n0 + len(pars) - 1)
	status(comp)
	return True


# ---- feedback
def fb_ready(comp):
	return comp.par.Feedback.eval() and comp.op('midi_out').par.active.eval()


def out_device(comp):
	"""Fila de salida: la del dispositivo de entrada (Out Device = same) o una propia para otro."""
	name = comp.par.Outdevice.eval()
	t = op('/local/midi/device')
	mo = comp.op('midi_out')
	if not comp.par.Feedback.eval() or t is None:
		mo.par.active = False
		return
	if name in ('', 'same'):
		mo.par.id = comp.op('midi_in').par.id.eval()
		mo.par.active = bool(comp.par.Deviceid.eval())
		return
	ids = []
	for r in range(1, t.numRows):
		try:
			ids.append(int(t[r, 'id'].val))
		except Exception:
			pass
		if t[r, 'outdevice'].val == name and not t[r, 'indevice'].val:
			did = int(t[r, 'id'].val)
			break
	else:
		did = max(ids) + 1 if ids else 1
		row = {'id': did, 'indevice': '', 'outdevice': name, 'definition': '', 'channel': ''}
		t.appendRow([row.get(t[0, c].val, '') for c in range(t.numCols)])
	mo.par.id = did
	mo.par.active = True


def rescan_out(comp):
	p = comp.par.Outdevice
	names = outputs()
	p.menuNames = ['same'] + names
	p.menuLabels = ['Same as Input'] + names


def fb_scope(comp):
	"""Los módulos que tienen algún mapeo: fb_watch los vigila."""
	ops = set()
	for k in range(nmaps(comp)):
		o = comp.parent().op(comp.par['Map%dtarget' % k].eval())
		if o is not None:
			ops.add(o.path)
	w = comp.op('fb_watch')
	w.par.op = ' '.join(sorted(ops))
	w.par.active = bool(ops) and bool(comp.par.Feedback.eval())


def control_value(m, par):
	"""Valor MIDI 0..127 que corresponde al estado actual del par (la inversa del mapeo)."""
	k = kind(par)
	lo, hi = float(m['min']), float(m['max'])
	if k == 'num':
		x = (par.eval() - lo) / (hi - lo) if hi != lo else 0.0
	elif k == 'toggle':
		x = 1.0 if par.eval() else 0.0
	elif k == 'menu':
		n = len(par.menuNames)
		x = par.menuIndex / float(n - 1) if n > 1 else 0.0
	else:
		return None
	x = min(max(x, 0.0), 1.0)
	if m['invert']:
		x = 1.0 - x
	return int(round(x * 127))


def led_follows(m, par):
	"""LED Follows / LED When: True si el par que sigue el LED (del mismo módulo) vale LED When. None = no existe."""
	lp = getattr(par.owner.par, m['ledpar'], None)
	if lp is None:
		return None
	w = str(m.get('ledval') or '').strip()
	if lp.isMenu:
		return lp.eval() == w
	try:
		return abs(float(lp.eval()) - float(w)) < 1e-6
	except (TypeError, ValueError):
		return str(lp.eval()) == w


def led_owner(comp, k, m):
	"""Un control con varios mapeos (pad = escena + efecto): el LED lo lleva el primero de la lista activo en el banco
	actual; los demás no mandan nada (si no, el LED recibe órdenes contradictorias)."""
	key = (int(m['chan']), m['msg'], int(m['number']))
	for j, mm in index(comp).get(key, ()):
		if bank_on(comp, mm):
			return j == k
	return True


def send(comp, m, par, force=False, k=None):
	if not fb_ready(comp) or m['mode'].startswith('relative') or not bank_on(comp, m):
		return
	if k is not None and not led_owner(comp, k, m):
		return
	if m.get('ledpar'):
		on = led_follows(m, par)                 # pads de escena: encendido mientras su escena esté activa
		v = None if on is None else (127 if on else 0)
	else:
		v = control_value(m, par)
	if v is None:
		return
	if m['msg'] == 'note' or kind(par) == 'toggle' or m.get('ledpar'):
		# pads y botones: encendido / apagado con los valores LED On / Off del mapeo (color en controladores RGB)
		lon = m.get('ledon')
		lon = 127 if lon is None else int(lon)
		loff = int(m.get('ledoff') or 0)
		v = lon if v >= 64 else loff
	s = state(comp)
	sent = s.setdefault('sent', {})
	key = (int(m['chan']), m['msg'], int(m['number']))
	if not force and absTime.frame - s.get('muted', {}).get(key, -10) <= 1:
		return                                       # lo acaba de mandar el propio controlador
	if not force and sent.get(key) == v:
		return
	sent[key] = v
	mo = comp.op('midi_out')
	# bytes crudos con el desfase medido en la entrada (índice y canal del MIDI In DAT frente a los bytes
	# reales): la misma nota / CC que mandó el control, sin depender de 'One Based Index'
	offs = comp.fetch('midi_off', None, search=False)
	if isinstance(offs, dict):                       # por tipo; si aún no llegó ese tipo, el del otro
		noff, coff = offs.get(m['msg']) or next(iter(offs.values()), (0, -1))
	elif isinstance(offs, (tuple, list)) and len(offs) == 2:
		noff, coff = offs                            # guardado por una versión anterior (uno para todo)
	else:
		noff, coff = 0, -1
	chan = min(max(key[0] + coff, 0), 15)
	num = min(max(key[2] + noff, 0), 127)
	if m['msg'] == 'cc':
		status_ = 0xB0 | chan
	else:
		status_ = (0x90 if v > 0 else 0x80) | chan
	try:
		mo.send(status_, num, v)
	except Exception as e:
		s['lastmap'] = 'Feedback error: %s' % e


def wrote(comp, k, m, par):
	# lo que acaba de llegar de una perilla / fader (CC) no se le devuelve (faders motorizados: temblarían). Se
	# llama antes de escribir: el aviso de fb_watch puede llegar al momento o al frame siguiente. Las notas
	# (pads) no se silencian: su LED debe mostrar el estado resultante (lo manda send_key)
	if m['msg'] == 'cc':
		state(comp).setdefault('muted', {})[(int(m['chan']), m['msg'], int(m['number']))] = absTime.frame


def send_key(comp, key):
	"""El estado actual de los pars mapeados a ese control (canal, msg, número), forzado."""
	for k, m in index(comp).get(tuple(key), ()):
		par = target(comp, m)
		if par is not None:
			send(comp, m, par, force=True, k=k)


def on_fb(comp, par):
	"""Desde fb_watch: un par mapeado cambió (ratón, otro módulo, preset…)."""
	if not fb_ready(comp):
		return
	for k in range(nmaps(comp)):
		m = get_map(comp, k)
		if m['par'] != par.name and m.get('ledpar') != par.name:     # el par mapeado o el que sigue su LED
			continue
		tp = target(comp, m)                     # objetos Par nuevos en cada acceso: comparar por módulo y nombre
		if tp is not None and tp.owner.path == par.owner.path:
			send(comp, m, tp, k=k)


def send_all(comp):
	if not fb_ready(comp):
		return
	for k in range(nmaps(comp)):
		m = get_map(comp, k)
		par = target(comp, m)
		if par is not None:
			send(comp, m, par, force=True, k=k)


# ---- presets
def save_preset(comp):
	path = comp.par.Presetfile.eval()
	if not path:
		comp.par.Presetinfo.val = 'Choose a Preset File'
		return
	if not path.lower().endswith('.json'):
		path += '.json'
	data = {'version': 1, 'device': comp.par.Device.eval(), 'learnpad': comp.par.Learnpad.eval(),
			'maps': [get_map(comp, k) for k in range(nmaps(comp))]}
	try:
		with open(path, 'w', encoding='utf-8') as f:
			json.dump(data, f, indent=1)
		comp.par.Presetinfo.val = 'Saved %d mappings: %s' % (len(data['maps']), os.path.basename(path))
	except Exception as e:
		comp.par.Presetinfo.val = 'Save error: %s' % e


def load_preset(comp):
	path = comp.par.Presetfile.eval()
	try:
		with open(path, encoding='utf-8') as f:
			data = json.load(f)
	except Exception as e:
		comp.par.Presetinfo.val = 'Load error: %s' % e
		return
	maps = [m for m in data.get('maps', []) if m.get('target')]
	if not comp.par.Merge.eval():
		clear_all(comp)
	start = nmaps(comp)
	if maps:
		comp.seq.Map.numBlocks = start + len(maps)
		for i, m in enumerate(maps):
			if 'mbank' not in m and 'bank' in m:      # presets guardados antes del cambio de nombre
				m['mbank'] = m['bank']
			set_map(comp, start + i, {f: m.get(f, EMPTY[f]) for f in F})
	if data.get('learnpad') and not comp.par.Learnpad.eval():
		comp.par.Learnpad.val = data['learnpad']
	missing = sorted({m['target'] for m in maps if comp.parent().op(m['target']) is None})
	invalidate(comp)
	fb_scope(comp)
	send_all(comp)
	comp.par.Presetinfo.val = 'Loaded %d mappings%s' % (len(maps), ('; missing: ' + ', '.join(missing)) if missing else '')
	status(comp)


def extra_status(comp):
	p = comp.par
	s = state(comp)
	out = []
	if p.Usebanks.eval():
		out.append('BANK    %d' % int(p.Bank.eval()))
	if s.get('await_qm'):
		o = p.Qmtarget.eval()
		out.append('QUICK MAP  %s: touch the first control' % (o.name if o is not None else '(choose a module)'))
	return out


_init_1 = init


def init(comp):
	_init_1(comp)
	rescan_out(comp)
	out_device(comp)
	fb_scope(comp)


_invalidate_1 = invalidate


def invalidate(comp):
	_invalidate_1(comp)
	if comp.op('fb_watch') is not None:
		fb_scope(comp)
'''
ud = comp.op('util')
t = ud.text
if MARK in t:
	t = t[:t.index(MARK)]
ud.text = t.rstrip('\n') + '\n\n\n' + UTIL2

# ---------------------------------------------------------------------------
# 3. Red: MIDI Out, fb_watch y los pulsos nuevos en param_exec
# ---------------------------------------------------------------------------
mo = make(midioutCHOP, 'midi_out', -600, 0)
setpar(mo, 'onebased', False)                   # índices 0..127, como llegan
setpar(mo, 'controlnorm', 'off')                # valores 0..127
setpar(mo, 'notenorm', 'off')
setpar(mo, 'active', False)

FB = '''# fb_watch: un par mapeado cambió → su valor vuelve al controlador (Feedback)
def onValueChange(par, prev):
	op('util').module.on_fb(parent(), par)
	return

def onPulse(par):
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
fw = make(parameterexecuteDAT, 'fb_watch', -250, 0)
fw.text = FB
setpar(fw, 'pars', '*')
setpar(fw, 'custom', True)
setpar(fw, 'builtin', False)
setpar(fw, 'valuechange', True)
setpar(fw, 'onpulse', False)
setpar(fw, 'active', False)

pe = comp.op('param_exec')
PHASE2 = '''
	# ---- fase 2 ----
	if par.name == 'Banknext':
		u.bank_step(c, 1)
	elif par.name == 'Bankprev':
		u.bank_step(c, -1)
	elif par.name == 'Qmstart':
		u.qm_start(c)
	elif par.name == 'Sendall':
		u.send_all(c)
	elif par.name == 'Savepreset':
		u.save_preset(c)
	elif par.name == 'Loadpreset':
		u.load_preset(c)
	return
'''
PHASE2V = '''
	# ---- fase 2 ----
	if par.name in ('Bank', 'Usebanks'):
		u.bank_changed(c)
	elif par.name in ('Feedback', 'Outdevice'):
		u.out_device(c)
		u.fb_scope(c)
		u.send_all(c)
	return
'''
txt = pe.text
if '# ---- fase 2 ----' not in txt:
	# los bloques de la fase 2 van justo antes del return de onPulse y de onValueChange
	a = txt.index('def onPulse(par):')
	r1 = txt.index('\n\treturn\n', a)
	txt = txt[:r1] + PHASE2.rstrip('\n').replace('\n\treturn', '') + txt[r1:]
	b = txt.index('def onValueChange(par, prev):')
	r2 = txt.index('\n\treturn\n', b)
	txt = txt[:r2] + PHASE2V.rstrip('\n').replace('\n\treturn', '') + txt[r2:]
	pe.text = txt

comp.op('util').module.init(comp)
print('build2: hecho')
