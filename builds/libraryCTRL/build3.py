# libraryCTRL — build3: vista de la librería y ADD (fase 3)
# Ejecutar DENTRO del COMP, DESPUÉS de build1 y build2 (los dos rehacen util: tras re-ejecutarlos, re-ejecutar este). Idempotente.
#
#   library_view: pestaña LIBRARY del panel (VIEWS / TABS de build2) · página Add con lo mismo en parámetros
#   add: .tox comprobado → stage (parado) → copia en la red abierta (network), en el hueco libre más cercano al centro (free_spot)

comp = me.parent()
VERSION = '0.3.0'

# ---------------------------------------------------------------------------
# 1. Página Add
# ---------------------------------------------------------------------------
pg = next((p for p in comp.customPages if p.name == 'Add'), None) or comp.appendCustomPage('Add')
CATS = ['all', 'GEN', 'FX', '3D', 'MIX', 'CTRL', 'OUT', 'XPORT']


def par(kind, name, label, **kw):
	p = getattr(comp.par, name, None)
	new = p is None
	if new:
		p = getattr(pg, 'append' + kind)(name, label=label)[0]
	p.label = label
	for k, v in kw.items():
		setattr(p, k, v)
	return p, new


p, new = par('Menu', 'Category', 'Category', menuNames=CATS, menuLabels=['All'] + CATS[1:])
p.default = 'all'
p, new = par('Menu', 'Addmodule', 'Module')
if new:
	p.menuNames, p.menuLabels = ['none'], ['Press Check Now']
p.default = 'none'
par('Str', 'What', 'What It Does', readOnly=True)
par('Pulse', 'Add', 'Add to the Open Network', startSection=True)
comp.sortCustomPages('Library', 'Project', 'Add', 'Backups', 'About')
comp.par.Version.default = comp.par.Version.val = VERSION
comp.op('list_exec').par.pars = 'Pick Language Skip Allwhat Check Update Updateall Restore Openbackups Openwindow Category Addmodule Add'

# ---------------------------------------------------------------------------
# 2. util: se corta en la marca al re-ejecutar
# ---------------------------------------------------------------------------
MARK = '# ---- build3: librería ----'
UTIL3 = MARK + r'''
# ---- vista de la librería: el catálogo por categorías y ADD
CATS = ('all', 'GEN', 'FX', '3D', 'MIX', 'CTRL', 'OUT', 'XPORT')
C_CAT = {'GEN': C_ACC, '3D': C_ACC, 'FX': (1.0, 0.36, 0.96), 'MIX': (1.0, 0.36, 0.96), 'CTRL': (0.18, 0.95, 1.0),
		 'OUT': (1.0, 0.6, 0.18), 'XPORT': (1.0, 0.6, 0.18)}     # los colores de la web: hacer, transformar, controlar, sacar


def lib_open(comp):
	"""Lee el catálogo si aún no está y cuenta lo que ya hay en el proyecto."""
	s = state(comp)
	if not s.get('cat'):
		try:
			if not load_catalog(comp):
				s['warn'] = 'No library found: choose the folder that has catalog.json'
		except Exception as e:
			s['warn'] = 'catalog.json cannot be read: %s' % e
	count_here(comp)
	lib_menu(comp)


def count_here(comp):
	d = {}
	if state(comp).get('cat'):
		for o, n, v, ren in walk(comp):
			d.setdefault(n, []).append(short(comp, o.path) + (' ' + v if v else ''))
	state(comp)['here'] = d


def lib_list(comp):
	c = comp.par.Category.eval()
	r = [m for m in state(comp).get('cat', {}).values() if c in ('all', m['cat'])]
	return sorted(r, key=lambda m: m['name'].lower())


def lib_menu(comp):
	p = comp.par.Addmodule
	names = [m['name'] for m in lib_list(comp)] or ['none']
	if list(p.menuNames) != names:
		cur = p.eval()
		p.menuNames, p.menuLabels = names, names if names != ['none'] else ['Press Check Now']
		p.val = cur if cur in names else names[0]
	lib_show(comp)


def lib_show(comp):
	m = state(comp).get('cat', {}).get(comp.par.Addmodule.eval())
	say(comp, m['what'].get(comp.par.Language.eval(), '').replace('`', '') if m else '', 'What')


def network(comp):
	"""La red que se está mirando. Nunca dentro de un módulo ni de las carpetas de TD: entonces, la de fuera."""
	pane = next((p for p in [ui.panes.current] + list(ui.panes) if p is not None and p.type == PaneType.NETWORKEDITOR), None)
	o = pane.owner if pane is not None else None
	if o is None or o.path == '/' or o.path.split('/')[1] in ('ui', 'sys', 'local', 'perform'):
		return comp.parent(), None
	box, a = o, o
	while a is not None and a.path != '/':
		if a == comp or identity(comp, a):
			box = a.parent()
		a = a.parent()
	return box, pane if box == o else None


def free_spot(box, new, x, y):
	"""El hueco libre más cercano a (x, y)."""
	w, h, m = new.nodeWidth, new.nodeHeight, 25
	busy = [(c.nodeX - m, c.nodeY - m, c.nodeX + c.nodeWidth + m, c.nodeY + c.nodeHeight + m) for c in box.children if c is not new and c != new]
	x, y = round((x - w / 2) / 25) * 25, round((y - h / 2) / 25) * 25
	for d in range(0, 200):
		ring = [(i, j) for i in range(-d, d + 1) for j in range(-d, d + 1) if max(abs(i), abs(j)) == d]
		for i, j in sorted(ring, key=lambda q: (q[0] ** 2 + q[1] ** 2, -q[0], q[1])):
			a, b = x + i * 50, y + j * 50
			if not any(a < q[2] and a + w > q[0] and b < q[3] and b + h > q[1] for q in busy):
				return a, b
	return x, y


def add(comp, name):
	"""Pone un módulo nuevo, tal como sale de la librería, en la red que está abierta."""
	s = state(comp)
	s['warn'] = ''
	m = s.get('cat', {}).get(name)
	if m is None:
		s['warn'] = 'Press Check Now first'
		return None
	try:
		f, why = fetch(comp, m)
		if f is None:
			raise IOError(why)
		box, pane = network(comp)
		n, k = name, 0
		while box.op(n) is not None:
			k += 1
			n = name + str(k)
		src = load(comp, f)
		ui.undo.startBlock('Add ' + n)
		try:
			c = box.copy(src, name=n)                # aquí arranca
			x, y = (pane.x, pane.y) if pane is not None else (comp.nodeX + comp.nodeWidth + 100, comp.nodeY + comp.nodeHeight / 2)
			c.nodeX, c.nodeY = free_spot(box, c, x, y)
			for q in list(box.selectedChildren):
				q.selected = False
			c.selected = c.current = True
		finally:
			ui.undo.endBlock()
		clear(comp.op('stage'))
	except Exception as e:
		clear(comp.op('stage'))
		s['warn'] = 'Not added: %s' % e
		return None
	run("args[0].valid and args[1].valid and args[0].op('util').module.alive(args[1])", comp, c, delayRef=op.TDResources, delayFrames=10)     # quejas de mientras se cargaba
	if rows(comp):
		s['keep_pick'] = True
		check(comp)                                  # la otra vista ya lo cuenta
		s['keep_pick'] = False
	count_here(comp)
	say(comp, '%s %s added to %s' % (n, m['version'], box.path), 'Report')
	redraw(comp)
	return c


def library_view(comp, s, busy, rect, label, button, hits):
	y, x = Y_TOOL + 9, PAD
	cat = comp.par.Category.eval()
	for c in CATS:
		t = c.upper()
		w = round(text_w(comp, t)) + 18
		on = c == cat
		button(x, y, w, 30, t, 'lcat', c, fill=C_CAT.get(c, C_TXT) if on else C_BTN, ink=C_INK if on else C_TXT)
		x += w + 5
	ml = lib_list(comp)
	s['lpage'] = pages_bar(comp, len(ml), s.get('lpage', 0), 'lpage', label, button)
	pick = comp.par.Addmodule.eval()
	here = s.get('here', {})
	if not ml:
		label(PAD, Y_ROWS + 24, 'No library found.', C_TXT)
		label(PAD, Y_ROWS + 48, 'Choose its folder (the one with catalog.json) on the Library page.', C_DIM)
	la = comp.par.Language.eval()
	for j, m in enumerate(ml[s['lpage'] * NROW:(s['lpage'] + 1) * NROW]):
		ya = Y_ROWS + j * ROWH
		yc, yb = ya + ROWH / 2 - 1, ya + ROWH - 2
		n, sel = m['name'], m['name'] == pick
		rect(PAD, ya, TW - PAD, yb, C_SEL if sel else C_ROW)
		if sel:
			rect(PAD, ya, PAD + 3, yb, C_TXT)
		hits.append((PAD, ya, TW - PAD, yb, 'lrow', n))
		rect(PAD + 12, yc - 5, PAD + 22, yc + 5, C_CAT[m['cat']])
		label(PAD + 34, yc, n, C_TXT)
		q = len(here.get(n, ()))
		wq = label(TW - PAD - 78, yc, '%d here' % q, C_DIM, right=True) + 14 if q else 0
		label(PAD + 170, yc, cut(comp, m['what'].get(la, '').replace('`', ''), TW - 2 * PAD - 170 - 80 - wq), C_TXT if sel else C_DIM)
		button(TW - PAD - 68, ya + 3, 64, ROWH - 8, 'ADD', 'add', n, on=not busy, fill=C_OFF if sel else C_LINE)
	rect(0, Y_DET, TW, Y_DET + 1, C_LINE)
	m = s.get('cat', {}).get(pick)
	if m:
		w = label(PAD, Y_DET + 20, m['name'], C_TXT)
		label(PAD + w + 16, Y_DET + 20, m['cat'], C_CAT[m['cat']])
		label(PAD + w + 16 + text_w(comp, m['cat']) + 16, Y_DET + 20, m['version'] + '   ' + m.get('date', ''), C_DIM)
		details(comp, [('WHAT IT DOES', m['what'].get(la, ''), C_TXT, 3), ('IN PROJECT', ', '.join(here.get(pick, ())), C_DIM, 1),
					   ("WHAT'S NEW", m.get('news', {}).get(la, ''), C_DIM, 3)], rect, label)
		button(PAD, Y_BTN, 270, 30, 'ADD TO THE OPEN NETWORK', 'add', pick, on=not busy, fill=C_ACC, ink=C_INK)


VIEWS['library'] = library_view
if ('library', 'LIBRARY') not in TABS:
	TABS.append(('library', 'LIBRARY'))


_do_click_b2, _on_change_b2, _on_pulse_b2, _on_start_b2, _check_b2 = do_click, on_change, on_pulse, on_start, check


def do_click(comp, kind, arg):
	s = state(comp)
	if kind not in ('tab', 'lcat', 'lpage', 'lrow', 'add'):
		return _do_click_b2(comp, kind, arg)
	s['warn'] = ''
	redraw(comp)
	if kind == 'tab':
		s['view'] = arg
		s['armed'] = None
		if arg == 'library':
			lib_open(comp)
	elif kind == 'lpage':
		s['lpage'] = arg
	elif kind == 'lcat':
		s['lpage'] = 0
		comp.par.Category.val = arg
		lib_menu(comp)
	elif kind == 'lrow':
		comp.par.Addmodule.val = arg
		lib_show(comp)
	elif kind == 'add':
		comp.par.Addmodule.val = arg
		lib_show(comp)
		if not locked(comp):
			add(comp, arg)
		elif ui.performMode:
			s['warn'] = 'Not in Perform Mode'


def on_change(comp, par, prev):
	_on_change_b2(comp, par, prev)
	if par.name == 'Category':
		lib_menu(comp)
	elif par.name in ('Addmodule', 'Language'):
		lib_show(comp)


def on_pulse(comp, par):
	if par.name == 'Add':
		if not locked(comp):
			add(comp, comp.par.Addmodule.eval())
			redraw(comp)
		return
	_on_pulse_b2(comp, par)


def check(comp):
	_check_b2(comp)
	count_here(comp)
	lib_menu(comp)


def on_start(comp):
	_on_start_b2(comp)
	lib_menu(comp)
'''
u = comp.op('util')
t = u.text
i = t.find(MARK)
j = t.find('# ---- build', i + 10) if i >= 0 else -1
u.text = (t[:i] if i >= 0 else t).rstrip() + chr(10) * 3 + UTIL3.rstrip() + chr(10) + (chr(10) * 2 + t[j:] if j >= 0 else '')     # en su sitio: lo de detrás se apoya en esto

b = comp.op('build3')
if b is not None:
	b.nodeX, b.nodeY = -900, 0
comp.clearScriptErrors(recurse=True)
M = u.module
M.on_start(comp)
M.tile_draw(comp)
comp.op('list_exec').cook(force=True)
print('build3: hecho (%s)' % VERSION)
