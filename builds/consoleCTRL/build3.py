# consoleCTRL — build3: instalación (fase 3): ventana, persistencia y Restaurar
# Ejecutar DENTRO del COMP DESPUÉS de build1 y build2 (Text DAT build3 → Run Script). Idempotente.
# Si se re-ejecuta build2 (corta el util en su marca), volver a ejecutar build3.
#
#   Window: monitor por su etiqueta (Display N · nombre), Fullscreen (la consola centrada en el monitor) o Window
#     (X, Y desde arriba-izquierda), Borders, Always on Top, Close on Esc, Cursor, Open on Start (Off / Perform Mode /
#     Always). No toca /perform (de ahí leen la resolución los módulos de la librería).
#   Persist: Remember Changes (Off / Perform Mode / Always) → <Folder>/<Save Name>.json con los valores de todos los
#     controles (cada 2 s si cambian; también lo que cambie MIDI u otro módulo) y se cargan al arrancar.
#     Store Installation Values (en el storage: viaja con el .toe) · Restore Installation Values · fila Restore Button
#     (doble toque) para el operador.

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

# ---------------------------------------------------------------------------
# 1. Parámetros: páginas Window y Persist (se conservan los valores)
# ---------------------------------------------------------------------------
PAGES = ('Window', 'Persist')
saved = {}
for pg in comp.customPages:
	if pg.name in PAGES:
		for p in pg.pars:
			if not p.readOnly and p.style not in ('Pulse', 'Momentary', 'Header'):
				saved[p.name] = p.val
for pg in list(comp.customPages):
	if pg.name in PAGES:
		pg.destroy()

pg = comp.appendCustomPage('Window')
p = pg.appendStrMenu('Display', label='Display')[0]
p.menuNames, p.menuLabels = ['primary'], ['Primary display']
p.default = p.val = 'primary'
pg.appendPulse('Refreshdisplays', label='Refresh Displays')
p = pg.appendMenu('Mode', label='Mode')[0]
p.menuNames, p.menuLabels = ['fullscreen', 'window'], ['Fullscreen (console centered)', 'Window']
p.default = p.val = 'window'
p = pg.appendInt('Winx', label='X (from left of display)')[0]
p.default, p.normMin, p.normMax = 100, 0, 1920
p.val = 100
p = pg.appendInt('Winy', label='Y (from top of display)')[0]
p.default, p.normMin, p.normMax = 100, 0, 1080
p.val = 100
p = pg.appendToggle('Borders', label='Borders (Window mode)')[0]
p.default = p.val = True
p = pg.appendToggle('Ontop', label='Always on Top')[0]
p.default = p.val = False
p = pg.appendToggle('Escclose', label='Close on Esc')[0]
p.default = p.val = True
p = pg.appendMenu('Cursor', label='Cursor')[0]
p.menuNames, p.menuLabels = ['always', 'move', 'hidden'], ['Always Visible', 'Visible When Moving', 'Hidden']
p.default = p.val = 'always'
p = pg.appendMenu('Openonstart', label='Open on Start')[0]
p.menuNames, p.menuLabels = ['off', 'perform', 'always'], ['Off', 'In Perform Mode (Player)', 'Always']
p.default = p.val = 'perform'
p.startSection = True

pg = comp.appendCustomPage('Persist')
p = pg.appendMenu('Remember', label='Remember Changes')[0]
p.menuNames, p.menuLabels = ['off', 'perform', 'always'], ['Off', 'In Perform Mode (Player)', 'Always']
p.default = p.val = 'perform'
p = pg.appendFolder('Folder', label='Folder (empty = Documents)')[0]
p.default = p.val = ''
p = pg.appendStr('Savename', label='Save Name (empty = project + module)')[0]
p.default = p.val = ''
p = pg.appendStr('Savefile', label='File')[0]
p.readOnly = True
p = pg.appendStr('Persiststatus', label='Status')[0]
p.readOnly = True
p = pg.appendPulse('Storeinstall', label='Store Installation Values')[0]
p.startSection = True
pg.appendPulse('Restoreinstall', label='Restore Installation Values')
p = pg.appendStr('Installinfo', label='Installation Values')[0]
p.readOnly = True

for name, val in saved.items():
	p = getattr(comp.par, name, None)
	if p is None:
		continue
	try:
		if p.style == 'Menu' and str(val) not in p.menuNames:
			print('restore: %s=%r ya no es válido' % (name, val))
		else:
			p.val = val
	except Exception as e:
		print('restore: AVISO', name, e)
print('build3: parámetros OK')

# ---------------------------------------------------------------------------
# 2. util: fase 3 (después de la marca de fase 2; se corta en su propia marca al re-ejecutar)
# ---------------------------------------------------------------------------
UTIL3 = r'''import os

CURSOR = {'hidden': 'nocursor', 'move': 'cursoronmove', 'always': 'alwaysvisible'}
WINPARS = ('Display', 'Mode', 'Winx', 'Winy', 'Borders', 'Ontop', 'Escclose', 'Cursor')


# ---- monitores (como videoOUT: por su etiqueta, un monitor que no está no se cambia por otro)
def mon_label(m):
	return 'Display %d %s %s%s' % (m.index + 1, chr(183), m.description, ' (primary)' if m.isPrimary else '')


def sync_displays(comp):
	labels = [mon_label(m) for m in monitors]
	p = comp.par.Display
	if list(p.menuNames) != ['primary'] + labels:
		p.menuNames = ['primary'] + labels
		p.menuLabels = ['Primary display'] + labels


def mon(comp):
	v = comp.par.Display.eval()
	prim = None
	for m in monitors:
		if m.isPrimary:
			prim = m
		if v != 'primary' and v == mon_label(m):
			return m
	return prim if v == 'primary' else None


# ---- ventana
def open_window(comp):
	s = state(comp)
	sync_displays(comp)
	m = mon(comp)
	if m is None:
		status(comp, 'display not found: %s (opening on the primary)' % comp.par.Display.eval())
		m = next((x for x in monitors if x.isPrimary), None)
	w = comp.op('win')
	if w.isOpen:
		w.par.winclose.pulse()                       # cambios de tamaño / sitio: cerrar y abrir (videoOUT #401)
	full = comp.par.Mode.eval() == 'fullscreen'
	s['winfull'] = (m.width, m.height) if (full and m is not None) else None
	relayout(comp)                                   # en Fullscreen el ui mide lo que el monitor (consola centrada)
	ui_ = comp.op('ui')
	for name, v in (('title', comp.par.Title.eval() or 'Console'), ('justifyoffsetto', 'specifydisplay'),
					('justifyh', 'left'), ('justifyv', 'top'), ('dpiscaling', 'native'),
					('closeescape', bool(comp.par.Escclose.eval())), ('allowminimize', False),
					('bordersinsize', False), ('alwaysontop', bool(comp.par.Ontop.eval())),
					('cursorvisible', CURSOR[comp.par.Cursor.eval()])):
		p = getattr(w.par, name, None)
		if p is not None:
			if p.mode != ParMode.CONSTANT:
				p.mode = ParMode.CONSTANT
			p.val = v
	if m is not None:
		w.par.display = m.index
	if full:
		w.par.size = 'fill'
		w.par.borders = False
		w.par.winoffsetx, w.par.winoffsety = 0, 0
	else:
		w.par.size = 'custom'
		for name, v in (('winw', int(ui_.par.w.eval())), ('winh', int(ui_.par.h.eval()))):
			p = getattr(w.par, name)
			p.mode = ParMode.CONSTANT
			p.val = v
		w.par.borders = bool(comp.par.Borders.eval())
		w.par.winoffsetx = int(comp.par.Winx.eval())
		w.par.winoffsety = -int(comp.par.Winy.eval())     # el Window COMP cuenta Y hacia arriba (#401)
	w.par.winop = 'ui'
	s['wintok'] = s.get('wintok', 0) + 1
	run("args[0].op('util').module.do_open(args[0], args[1])", comp, s['wintok'], delayFrames=3)


def do_open(comp, tok):
	s = state(comp)
	if s.get('wintok') != tok:
		return                                       # otra apertura o un cierre después
	comp.op('win').par.winopen.pulse()


def close_window(comp):
	s = state(comp)
	s['wintok'] = s.get('wintok', 0) + 1
	w = comp.op('win')
	w.par.winclose.pulse()
	s['winfull'] = None
	relayout(comp)
	run("args[0].par.winop = ''", w, delayFrames=2)


_relayout_b2 = relayout


def relayout(comp):
	_relayout_b2(comp)
	full = state(comp).get('winfull')
	if not full:
		return
	ui_ = comp.op('ui')
	cw, ch = ui_.par.w.eval(), ui_.par.h.eval()
	dx, dy = max(0, int((full[0] - cw) / 2)), max(0, int((full[1] - ch) / 2))
	for it in state(comp).get('items', []):
		r = op(it['path'])
		if r is not None and r.par.display.eval():
			r.par.x = r.par.x.eval() + dx
			r.par.y = r.par.y.eval() + dy
	ui_.par.w, ui_.par.h = max(cw, full[0]), max(ch, full[1])


def window_changed(comp):
	if comp.op('win').isOpen:
		open_window(comp)                            # reabrir con los ajustes nuevos


# ---- persistencia
def mode_on(menu):
	v = menu.eval()
	return v == 'always' or (v == 'perform' and ui.performMode)


def persist_path(comp):
	folder = comp.par.Folder.eval() or os.path.join(os.path.expanduser('~'), 'Documents', 'l1vmet3s_av', 'consoleCTRL')
	name = comp.par.Savename.eval().strip()
	if not name:
		base = re.sub(r'\.\d+$', '', os.path.splitext(project.name)[0])   # NewProject.3.toe → NewProject
		name = base + '_' + comp.name
	name = re.sub(r'[^\w\-]+', '_', name).strip('_') or 'console'
	return os.path.join(folder, name + '.json')


def snapshot(comp):
	out = []
	for k in range(nctl(comp)):
		d = get_ctl(comp, k)
		if (d['type'] or 'control') != 'control' or not d['par']:
			continue
		par = resolve(comp, d)
		if par is None:
			continue
		kd = kind(par)
		if kd in (None, 'pulse'):
			continue
		v = [float(p.eval()) for p in par.tuplet] if kd == 'color' else (par.val if kd == 'op' else par.eval())
		if isinstance(v, bool) or isinstance(v, (int, float, str, list)):
			out.append({'target': d['target'], 'par': d['par'], 'value': v})
	return out


def apply_snapshot(comp, snap):
	ok, miss = 0, 0
	for e in snap or []:
		par = resolve(comp, {'target': e.get('target', ''), 'par': e.get('par', '')})
		if par is None or kind(par) in (None, 'pulse'):
			miss += 1
			continue
		v = e.get('value')
		try:
			if kind(par) == 'color':
				for p, x in zip(par.tuplet, v):
					write(p, float(x))
			elif par.style == 'Menu' and str(v) not in par.menuNames:
				miss += 1
				continue
			else:
				write(par, v)
			ok += 1
		except Exception:
			miss += 1
	return ok, miss


def pstatus(comp, msg):
	comp.par.Persiststatus.val = msg


def save_values(comp, force=False):
	s = state(comp)
	snap = snapshot(comp)
	key = json.dumps(snap, sort_keys=True)
	if not force and key == s.get('savedkey'):
		return
	path = persist_path(comp)
	try:
		os.makedirs(os.path.dirname(path), exist_ok=True)
		tmp = path + '.tmp'
		with open(tmp, 'w', encoding='utf-8') as f:
			json.dump({'module': 'consoleCTRL', 'values': snap}, f, indent=1)
		os.replace(tmp, path)                        # escritura atómica: un corte de luz no deja el archivo a medias
		s['savedkey'] = key
		comp.par.Savefile.val = path
		pstatus(comp, 'saved %d values (%s)' % (len(snap), __import__('time').strftime('%H:%M:%S')))
	except Exception as e:
		pstatus(comp, 'could not save: %s' % e)


def load_values(comp):
	path = persist_path(comp)
	comp.par.Savefile.val = path
	if not os.path.isfile(path):
		pstatus(comp, 'no saved values yet')
		state(comp)['savedkey'] = json.dumps(snapshot(comp), sort_keys=True)
		return
	try:
		with open(path, encoding='utf-8') as f:
			data = json.load(f)
		ok, miss = apply_snapshot(comp, data.get('values', []))
		pstatus(comp, 'loaded %d values%s' % (ok, (', %d skipped' % miss) if miss else ''))
	except Exception as e:
		pstatus(comp, 'could not load: %s' % e)
	state(comp)['savedkey'] = json.dumps(snapshot(comp), sort_keys=True)


def store_install(comp):
	snap = snapshot(comp)
	comp.store('cc_install', snap)
	comp.par.Installinfo.val = '%d values stored %s' % (len(snap), __import__('time').strftime('%Y-%m-%d %H:%M'))


def restore_install(comp):
	snap = comp.fetch('cc_install', None, search=False)
	if not snap:
		pstatus(comp, 'no installation values stored (Persist > Store Installation Values)')
		return
	ok, miss = apply_snapshot(comp, snap)
	pstatus(comp, 'restored %d installation values%s' % (ok, (', %d skipped' % miss) if miss else ''))


# ---- arranque
def on_start(comp):
	s = state(comp)
	s['pm'] = bool(ui.performMode)
	if mode_on(comp.par.Remember):
		load_values(comp)
	if mode_on(comp.par.Openonstart):
		open_window(comp)
		s['pm_opened'] = bool(ui.performMode)
	elif comp.op('win').isOpen or comp.op('win').par.winop.val:
		# TD reabre al cargar la ventana que estaba abierta al guardar; mientras está enganchada al ui, el tile del
		# nodo no recibe el ratón (aunque la ventana quede escondida detrás del editor)
		close_window(comp)


def watch_perform(comp):
	"""Entrar en Perform (F1 en el editor o el Player) abre la consola si Open on Start no es Off; salir la cierra si
	la abrió el cambio a Perform."""
	s = state(comp)
	pm = bool(ui.performMode)
	if s.get('pm') is None:
		s['pm'] = pm
		return
	if pm == s['pm']:
		return
	s['pm'] = pm
	if pm and comp.par.Openonstart.eval() != 'off':
		open_window(comp)
		s['pm_opened'] = True
	elif not pm and s.get('pm_opened'):
		s['pm_opened'] = False
		close_window(comp)


_check_b1 = check


def check(comp):
	_check_b1(comp)
	watch_perform(comp)
	s = state(comp)
	is_open = comp.op('win').isOpen
	if s.get('wasopen3') and not is_open and s.get('winfull'):
		s['winfull'] = None                          # cerrada desde fuera (Esc, la X): el ui vuelve a su tamaño
		relayout(comp)
	s['wasopen3'] = is_open
	if absTime.frame % 120 < 15:
		if mode_on(comp.par.Remember):
			save_values(comp)                        # cada ~2 s, solo si algo cambió
		sync_displays(comp)


# ---- fila Restore Button (doble toque: el primero arma 3 s)
_build_display_b2 = build_display


def build_display(comp, ui_, name, t, d, G):
	if t != 'reset':
		return _build_display_b2(comp, ui_, name, t, d, G)
	S, RW, pad, fs = G['S'], G['RW'], G['pad'], G['fs']
	h = int(round(46 * S))
	r = G['mkrow'](name, h)
	pg = base_pars(r, t, d)
	p = pg.appendToggle('Armed')[0]
	p.val = False
	rgb_expr(r, 'bgcolor', 'me.par.Armed', ACC, BTN)
	tx = text(r, 'label', pad, 0, RW - 2 * pad, h, expr="'Tap again to restore' if me.parent().par.Armed else %r"
			  % (d['label'] or 'Restore'), size=fs, align='center')
	rgb_expr(tx, 'fontcolor', 'me.parent().par.Armed', INK, TXT)
	return r


_on_press_b2 = on_press


def on_press(comp, o):
	r = row_of(o)
	if r is not None and getattr(r.par, 'Kind', None) is not None and r.par.Kind.eval() == 'reset':
		s = state(comp)
		if s.get('press') == (r.path, absTime.frame):
			return
		s['press'] = (r.path, absTime.frame)
		if r.par.Armed.eval():
			r.par.Armed = False
			restore_install(comp)
		else:
			r.par.Armed = True
			s['armtok'] = s.get('armtok', 0) + 1
			run("args[0].op('util').module.disarm(args[0], args[1], args[2])", comp, r.path, s['armtok'],
				delayFrames=180)
		return
	_on_press_b2(comp, o)


def disarm(comp, path, tok):
	r = op(path)
	if r is not None and state(comp).get('armtok') == tok:
		r.par.Armed = False
'''

MARK3 = '# ==== fase 3 (build3) ===='
util = comp.op('util')
src = util.text
assert '# ==== fase 2 (build2) ====' in src, 'build3: ejecutar build2 antes'
cut = src.find(MARK3)
if cut >= 0:
	src = src[:cut]
util.text = src.rstrip() + '\n\n\n' + MARK3 + '\n' + UTIL3

# ---------------------------------------------------------------------------
# 3. Callbacks: list_exec (ventana, persistencia) y start (arranque de instalación)
# ---------------------------------------------------------------------------
LIST_EXEC = '''# list_exec: pars del propio consoleCTRL → rebuild / relayout / ventana / persistencia / Learn / Add / pulsos
REBUILD = ('Title', 'Width', 'Scale', 'Columns', 'Sections', 'Font', 'Padding', 'Spacing')
STYLE = ('Bgcolor', 'Rowcolor', 'Accent', 'Textcolor')

def u():
	return op('util').module

def onValueChange(par, prev):
	comp = me.parent()
	n = par.name
	if n == 'Learn':
		u().set_learn(comp, par.eval())
	elif n == 'Add':
		if par.eval() != 'pick':
			u().add_item(comp, par.eval())
			run("args[0].par.Add = 'pick'", comp, delayFrames=1)
	elif n == 'Tab':
		u().relayout(comp)
	elif n in u().WINPARS:
		u().window_changed(comp)
	elif n.startswith('Ctl') or n in REBUILD or any(n.startswith(x) for x in STYLE):
		u().schedule(comp)
	return

def onPulse(par):
	comp = me.parent()
	n = par.name
	if n == 'Clearall':
		u().clear_all(comp)
	elif n == 'Openviewer':
		u().open_window(comp)
	elif n == 'Closeviewer':
		u().close_window(comp)
	elif n == 'Refreshdisplays':
		u().sync_displays(comp)
	elif n == 'Storeinstall':
		u().store_install(comp)
	elif n == 'Restoreinstall':
		u().restore_install(comp)
	elif par.sequenceBlock is not None:
		u().on_block_pulse(comp, par)
	return
'''
comp.op('list_exec').text = LIST_EXEC

START = '''# start: al abrir el proyecto (Player): reconstruir, cargar los valores guardados y abrir la ventana; tick del beat
def onStart():
	comp = me.parent()
	op('util').module.schedule(comp)
	run("args[0].op('util').module.on_start(args[0])", comp, delayFrames=10)
	return

def onCreate():
	op('util').module.schedule(me.parent())       # soltar el .tox no abre ventanas ni carga valores
	return

def onFrameStart(frame):
	m = op('util').module
	m.tick(me.parent())
	if frame % 15 == 0:
		m.check(me.parent())
	return
'''
comp.op('start').text = START

w = comp.op('win')
for name in ('winw', 'winh'):                     # build1 los dejó por expresión: ahora los fija open_window
	p = getattr(w.par, name)
	p.mode = ParMode.CONSTANT
u = comp.op('util').module
u.sync_displays(comp)
u.state(comp)['winfull'] = None
b = comp.op('build3')
if b is not None:
	b.nodeX, b.nodeY = -900, 0
u.rebuild(comp)
print('build3: OK')
