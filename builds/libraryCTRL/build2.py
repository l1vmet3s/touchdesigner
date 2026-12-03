# libraryCTRL — build2: panel del nodo y ventana, vista del proyecto (fase 2)
# Ejecutar DENTRO del COMP, DESPUÉS de build1 (build1 rehace util: tras re-ejecutarlo, re-ejecutar este). Idempotente.
#
#   util.say / show / check / finish… → redraw → tile_draw (una vez, en el frame siguiente): textos en tile_spec, cajas en el estado
#   tile_data (Script TOP: N cajas × 3 texels) + tile_txt (Text TOP, blanco) → tile_glsl → null_tile → tile (Container) = opviewer
#   tile_click (Panel Execute) → util.tile_click → do_click: las mismas funciones que los parámetros
#   win (Window COMP): el mismo panel suelto; enganchado solo mientras está abierto
# Nada por frame. Con la ventana abierta, una mirada cada 30 frames para saber si la han cerrado.

comp = me.parent()
VERSION = '0.2.0'

def setpar(o, name, val):
	p = getattr(o.par, name, None)
	if p is None:
		print('build2: AVISO, {} no tiene par {}'.format(o.path, name))
		return None
	if p.style == 'Menu' and isinstance(val, str) and val not in p.menuNames:
		print('build2: AVISO, {}.{}: {!r} no está en {}'.format(o.path, name, val, list(p.menuNames)))
		return p
	try:
		p.val = val
	except Exception as e:
		print('build2: AVISO, {}.{} = {!r}: {}'.format(o.path, name, val, e))
	return p

def setexpr(o, name, expr):
	p = getattr(o.par, name, None)
	if p is None:
		print('build2: AVISO, {} no tiene par {}'.format(o.path, name))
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
	o.viewer = True
	return o

def connect(dst, idx, src):
	ic = dst.inputConnectors[idx]
	if ic.connections and ic.connections[0].owner != src:
		ic.disconnect()
	if not ic.connections:
		ic.connect(src)

# ---------------------------------------------------------------------------
# 1. util: se corta en la marca al re-ejecutar
# ---------------------------------------------------------------------------
MARK = '# ---- build2: panel ----'
UTIL2 = MARK + r'''
import numpy as np

# ---- maqueta (px, y hacia abajo): alto fijo, para que la ventana no cambie de tamaño
TW, NROW, ROWH = 680, 9, 32
Y_TOOL, Y_ROWS = 44, 92
Y_DET = Y_ROWS + NROW * ROWH + 8
NLINE, LINEH = 8, 20
Y_BTN = Y_DET + 40 + NLINE * LINEH + 16
Y_FOOT = Y_BTN + 40
TH = Y_FOOT + 40
PAD, TXTX = 14, 124
C_BG, C_ROW, C_SEL = (0.025, 0.025, 0.025), (0.07, 0.07, 0.07), (0.17, 0.17, 0.16)
C_BTN, C_LINE, C_OFF = (0.19, 0.19, 0.18), (0.24, 0.24, 0.23), (0.35, 0.35, 0.34)
C_ACC, C_INK = (0.863, 1.0, 0.18), (0.025, 0.025, 0.025)      # flúor de la casa (#dcff2e)
C_TXT, C_DIM = (0.93, 0.93, 0.9), (0.56, 0.56, 0.53)
C_AMB, C_ERR = (1.0, 0.68, 0.0), (1.0, 0.4, 0.33)
LATE = ('update', 'major', 'unknown')
DOTS = chr(8230)
TAB = chr(9)
SURE = 10                                        # segundos para la segunda pulsación


def text_w(comp, t):
	c = state(comp).setdefault('tw', {})
	if t not in c:
		if len(c) > 4000:
			c.clear()
		c[t] = float(comp.op('tile_txt').evalTextSize(t)[0]) if t else 0.0
	return c[t]


def cut(comp, t, w):
	if text_w(comp, t) <= w:
		return t
	while len(t) > 1 and text_w(comp, t + DOTS) > w:
		t = t[:-1]
	return t.rstrip() + DOTS


def wrap(comp, t, w, n):
	"""Parte un texto en n líneas como mucho; lo que no cabe acaba en puntos suspensivos."""
	r, cur = [], ''
	for word in t.split():
		k = (cur + ' ' + word).strip()
		if cur and text_w(comp, k) > w:
			r.append(cur)
			cur = word
		else:
			cur = k
	if cur:
		r.append(cur)
	if len(r) > n:
		r = r[:n - 1] + [' '.join(r[n - 1:])]
	return [cut(comp, x, w) for x in r]


def armed(comp, what):
	a = state(comp).get('armed')
	return bool(a) and a[0] == what and time.time() - a[1] <= SURE


# ---- dibujar: se pide al cambiar algo y se hace una vez, en el frame siguiente
def redraw(comp, ms=0):
	s = state(comp)
	if ms:
		run("args[0].valid and args[0].op('util').module.redraw(args[0])", comp, delayRef=op.TDResources, delayMilliSeconds=ms)
	elif not s.get('drawing'):
		s['drawing'] = True
		run("args[0].valid and args[0].op('util').module.tile_draw(args[0])", comp, delayRef=op.TDResources, delayFrames=1)


def pages_bar(comp, n, pg, kind, label, button):
	"""< 1 / 3 > arriba a la derecha. Devuelve la página que toca."""
	k = max(1, -(-n // NROW))
	pg = max(0, min(pg, k - 1))
	if k > 1:
		y = Y_TOOL + 9
		button(TW - PAD - 116, y, 30, 30, '<', kind, pg - 1, on=pg > 0)
		t = '%d / %d' % (pg + 1, k)
		label(TW - PAD - 58 - text_w(comp, t) / 2, y + 15, t, C_DIM)
		button(TW - PAD - 30, y, 30, 30, '>', kind, pg + 1, on=pg < k - 1)
	return pg


def details(comp, parts, rect, label):
	"""La ficha: (título, texto, tinta, líneas como mucho)"""
	y, left = Y_DET + 48, NLINE
	for h, t, ink, n in parts:
		ls = wrap(comp, t.replace('`', ''), TW - PAD - TXTX - 8, min(n, left)) if t and left > 0 else []
		for i, l in enumerate(ls):
			if i == 0:
				label(PAD, y, h, C_DIM)
			label(TXTX + 8, y, l, ink)
			y += LINEH
		left -= len(ls)
		if ls:
			y += 4


def project_view(comp, s, busy, rect, label, button, hits):
	rr, y = rows(comp), Y_TOOL + 9
	# botones de todo el proyecto
	button(PAD, y, 122, 30, 'CHECK NOW', 'check', on=not busy, fill=C_BTN if rr else C_ACC, ink=C_TXT if rr else C_INK)
	if rr:
		_, jobs = takes(comp)
		if armed(comp, 'all'):
			button(PAD + 130, y, 176, 30, 'SURE? PRESS AGAIN', 'all', fill=C_AMB, ink=C_INK, on=not busy)
		else:
			button(PAD + 130, y, 176, 30, 'UPDATE ALL (%d)' % len(jobs), 'all', on=bool(jobs) and not busy, fill=C_ACC, ink=C_INK)
		lossy = comp.par.Allwhat.eval() == 'lossy'
		x = PAD + 318
		rect(x, y + 8, x + 14, y + 22, C_DIM)
		rect(x + 2, y + 10, x + 12, y + 20, C_ACC if lossy else C_BG)
		w = label(x + 22, y + 15, 'even if settings are lost', C_TXT if lossy else C_DIM)
		hits.append((x - 4, y, x + 26 + w, y + 30, 'lossy', 0))
	pg = s['page'] = pages_bar(comp, len(rr), s.get('page', 0), 'page', label, button)
	# módulos
	pick = comp.par.Pick.eval()
	if not rr:
		label(PAD, Y_ROWS + 24, 'CHECK NOW looks for modules of the library in this project.', C_TXT)
		label(PAD, Y_ROWS + 48, 'Nothing changes until you press UPDATE.', C_DIM)
	for j, r in enumerate(rr[pg * NROW:(pg + 1) * NROW]):
		ya = Y_ROWS + j * ROWH
		yc, yb = ya + ROWH / 2 - 1, ya + ROWH - 2
		sel = r['path'] == pick
		rect(PAD, ya, TW - PAD, yb, C_SEL if sel else C_ROW)
		if sel:
			rect(PAD, ya, PAD + 3, yb, C_TXT)
		hits.append((PAD, ya, TW - PAD, yb, 'row', r['path']))
		big = r['state'] in ('major', 'unknown')
		led = C_ACC if r['state'] == 'update' else C_AMB if big else C_ERR if r['state'] == 'blocked' else C_OFF
		rect(PAD + 12, yc - 5, PAD + 22, yc + 5, led)
		old = r['state'] in LATE
		label(PAD + 34, yc, cut(comp, short(comp, r['path']), 220), C_TXT if old or sel else C_DIM)
		x = PAD + 266
		if old or r['state'] == 'blocked':
			w = label(x, yc, (r['from'] or '?') + ARROW, C_DIM)
			label(x + w + text_w(comp, ' '), yc, r['to'], led)
		else:
			label(x, yc, r['from'], C_DIM)
		note = 'out of Update All' if r['skip'] == '1' else '%s lost' % r['lost'] if old and int(r['lost']) else 'big change' if big else \
			'file problem' if r['state'] == 'blocked' else 'newer than the library' if r['state'] == 'newer' else ''
		label(TW - PAD - 104, yc, note, C_DIM if r['skip'] == '1' or r['state'] == 'newer' else C_AMB, right=True)
		if old:
			sure = armed(comp, r['path'])
			button(TW - PAD - 94, ya + 3, 90, ROWH - 8, 'SURE?' if sure else 'UPDATE', 'update', r['path'], on=not busy,
				fill=C_AMB if sure else C_LINE if not sel else C_OFF, ink=C_INK if sure else C_TXT)
	# ficha del elegido
	rect(0, Y_DET, TW, Y_DET + 1, C_LINE)
	r = row(comp)
	if r:
		w = label(PAD, Y_DET + 20, cut(comp, short(comp, r['path']), 300), C_TXT)
		what = r['module'] + '   ' if short(comp, r['path']) != r['module'] else ''
		label(PAD + w + 16, Y_DET + 20, cut(comp, what + comp.par.Change.eval(), TW - 2 * PAD - w - 16), C_DIM)
		parts = [('WILL BE LOST', comp.par.Lost.eval() if r['state'] in LATE else '', C_AMB, 3),
				 ('KEEP IN MIND', comp.par.Note.eval(), C_TXT, 3), ("WHAT'S NEW", comp.par.News.eval(), C_TXT, 3)]
		k = s.get('last', {}).get(r['path'])
		if k:
			parts.insert(0, ('LAST CHANGE', k[0], k[1], 3))
		details(comp, parts, rect, label)
		old = r['state'] in LATE
		if old:
			sure = armed(comp, r['path'])
			t = 'UPDATE TO ' + r['to']
			if sure:
				t = 'SURE? PRESS AGAIN'
			button(PAD, Y_BTN, 190, 30, t, 'update', r['path'], on=not busy, fill=C_AMB if sure else C_ACC, ink=C_INK)
		x = PAD + (198 if old else 0)
		c = copies(comp, r['path'])
		if c:
			button(x, Y_BTN, 190, 30, 'GO BACK TO ' + (c[-1]['version'] or 'THE OLD ONE'), 'restore', r['path'], on=not busy)
			x += 198
		if old or r['skip'] == '1':
			on = r['skip'] == '1'
			rect(x + 6, Y_BTN + 8, x + 20, Y_BTN + 22, C_DIM)
			rect(x + 8, Y_BTN + 10, x + 18, Y_BTN + 20, C_ACC if on else C_BG)
			w = label(x + 28, Y_BTN + 15, 'out of Update All', C_TXT if on else C_DIM)
			hits.append((x, Y_BTN, x + 32 + w, Y_BTN + 30, 'skip', r['path']))


VIEWS = {'project': project_view}                # las fases siguientes añaden la suya
TABS = [('project', 'PROJECT')]


def foot_tag(comp):
	return ''                                    # la fase 4 dice de dónde sale la lista


def tile_draw(comp):
	s = state(comp)
	s['drawing'] = False
	rects, texts, hits = [], [], []
	busy = bool(s.get('busy'))

	def rect(x0, y0, x1, y1, fill=None, ink=None):
		rects.append((x0, y0, x1, y1, fill, ink))

	def label(x, yc, t, ink=C_TXT, right=False):
		if not t:
			return 0
		w = text_w(comp, t)
		x0 = round(x - w if right else x)
		texts.append((x0, TH - round(yc) - 5, t))
		rect(x0 - 1, yc - 11, x0 + w + 2, yc + 10, None, ink)
		return w

	def button(x0, y0, w, h, t, kind, arg=0, on=True, fill=C_BTN, ink=C_TXT):
		"""on False = apagado: se ve, pero no responde."""
		rect(x0, y0, x0 + w, y0 + h, fill if on else C_ROW)
		label(x0 + (w - text_w(comp, t)) / 2, y0 + h / 2, t, ink if on else C_OFF)
		if on:
			hits.append((x0, y0, x0 + w, y0 + h, kind, arg))

	rr = rows(comp)
	late = [r for r in rr if r['state'] in LATE]
	rect(0, 0, TW, TH, C_BG)
	# cabecera
	view = s.get('view', 'project')
	if len(TABS) > 1:
		for i, (k, t) in enumerate(TABS):
			on = k == view
			button(PAD + i * 90, 8, 86, 28, t, 'tab', k, fill=C_TXT if on else C_BTN, ink=C_INK if on else C_TXT)
	else:
		label(PAD, 22, 'libraryCTRL', C_DIM)
	hx = PAD + 90 * len(TABS) + 12 if len(TABS) > 1 else TXTX
	st, ink = comp.par.Status.eval(), C_TXT
	if busy:
		ink = C_AMB
	elif rr:
		st, ink = ('%d of %d have a newer version' % (len(late), len(rr)), C_ACC) if late else ('%d modules, all up to date' % len(rr), C_TXT)
		if any(r['state'] == 'blocked' for r in rr):
			st, ink = '%d of %d with a file problem' % (sum(r['state'] == 'blocked' for r in rr), len(rr)), C_ERR
	elif view != 'project' and s.get('cat'):
		st = '%d modules in the library' % len(s['cat'])
	win = comp.op('win').isOpen
	button(TW - PAD - 130, 8, 130, 28, 'CLOSE WINDOW' if win else 'OPEN WINDOW', 'window')
	label(hx, 22, cut(comp, st, TW - PAD - 142 - hx), ink)
	if busy:
		done = (s.get('total', 1) - len(s.get('queue', ()))) / max(1, s.get('total', 1))
		rect(0, Y_TOOL - 3, TW * done, Y_TOOL, C_AMB)
	else:
		rect(0, Y_TOOL - 1, TW, Y_TOOL, C_LINE)
	VIEWS[view](comp, s, busy, rect, label, button, hits)
	rect(0, Y_FOOT, TW, Y_FOOT + 1, C_LINE)
	t = comp.par.Report.eval().replace(' (details in the report DAT)', '')
	fw = TW - 2 * PAD - label(TW - PAD, Y_FOOT + 20, foot_tag(comp), C_OFF, right=True) - 12
	if not busy and s.get('warn'):
		label(PAD, Y_FOOT + 20, cut(comp, s['warn'], fw), C_AMB)
	elif t:
		label(PAD, Y_FOOT + 20, cut(comp, 'Last: ' + t, fw), C_ERR if 'error' in t or 'not changed' in t else C_DIM)
	else:
		label(PAD, Y_FOOT + 20, 'The old version is always saved before a change.' if view == 'project' else 'ADD puts a new one in the network you are looking at.', C_DIM)

	# escribir solo lo que cambia
	s['hits'] = hits
	tx = NL.join(['x' + TAB + 'y' + TAB + 'text'] + ['%d%s%d%s%s' % (x, TAB, y, TAB, t.replace(TAB, ' ')) for x, y, t in texts])
	d = comp.op('tile_spec')
	if s.get('ttext') != tx:
		s['ttext'] = d.text = tx
	arr = np.zeros((3, len(rects), 4), dtype=np.float32)
	for i, (x0, y0, x1, y1, fill, ink) in enumerate(rects):
		arr[0, i] = (x0, y0, x1, y1)
		if fill is not None:
			arr[1, i] = fill + (1.0,)
		if ink is not None:
			arr[2, i] = ink + (1.0,)
	old = s.get('tarr')
	if old is None or old.shape != arr.shape or not np.array_equal(old, arr):
		s['tarr'] = arr
		ts = comp.op('tile_size')
		ts.par.const0value = len(rects)
		ts.par.const1value = (ts.par.const1value.eval() + 1) % 100000


def tile_array(comp):
	a = state(comp).get('tarr')
	return a if a is not None else np.zeros((3, 1, 4), dtype=np.float32)


# ---- clics
def tile_click(comp, u, v):
	s = state(comp)
	x, y = u * TW, (1.0 - v) * TH
	for x0, y0, x1, y1, kind, arg in reversed(s.get('hits', [])):     # el último dibujado manda (UPDATE va sobre su fila)
		if x0 <= x < x1 and y0 <= y < y1:
			return do_click(comp, kind, arg)


def do_click(comp, kind, arg):
	s = state(comp)
	s['warn'] = ''
	redraw(comp)
	if kind == 'window':
		return close_window(comp) if comp.op('win').isOpen else open_window(comp)
	if kind == 'page':
		s['page'] = arg
		return
	if kind == 'row':
		comp.par.Pick.val = arg
		return
	if kind == 'lossy':
		comp.par.Allwhat.val = 'safe' if comp.par.Allwhat.eval() == 'lossy' else 'lossy'
		return
	if kind == 'skip':
		comp.par.Skip.val = not comp.par.Skip.eval()
		return
	if locked(comp):
		if ui.performMode:
			s['warn'] = 'Not in Perform Mode'
		return
	if kind == 'check':
		check(comp)
	elif kind == 'all':
		if armed(comp, 'all'):
			s['armed'] = None
			on_update_all(comp)
		else:
			s['armed'] = ('all', time.time())
			redraw(comp, SURE * 1000 + 300)
	else:
		comp.par.Pick.val = arg
		show(comp)
		if kind == 'update':
			on_update(comp)
			if s.get('armed'):
				redraw(comp, SURE * 1000 + 300)
		else:
			on_restore(comp)


# ---- ventana: el panel solo está enganchado a ella mientras está abierta (si no, le quita el ratón al nodo)
def open_window(comp):
	w = comp.op('win')
	w.par.winop = 'tile'
	run("args[0].valid and args[0].par.winopen.pulse()", w, delayRef=op.TDResources, delayFrames=2)
	run("args[0].valid and args[0].op('util').module.watch_window(args[0])", comp, delayRef=op.TDResources, delayFrames=20)


def close_window(comp):
	w = comp.op('win')
	if w.isOpen:
		w.par.winclose.pulse()
	run("args[0].valid and setattr(args[0].par, 'winop', '')", w, delayRef=op.TDResources, delayFrames=2)
	redraw(comp)
	run("args[0].valid and args[0].op('util').module.redraw(args[0])", comp, delayRef=op.TDResources, delayFrames=6)


def watch_window(comp, was=False):
	"""Solo mientras está abierta: dos veces por segundo mira si la han cerrado con Esc o con la X."""
	if not comp.op('win').isOpen:
		return close_window(comp)
	if not was:
		redraw(comp)
	run("args[0].valid and args[0].op('util').module.watch_window(args[0], True)", comp, delayRef=op.TDResources, delayFrames=30)


# ---- enganches con la fase 1: todo lo que cambia algo pasa por aquí
_say_b1, _set_skip_b1, _on_change_b1, _on_pulse_b1, _on_start_b1, _finish_b1, _check_b1 = \
	say, set_skip, on_change, on_pulse, on_start, finish, check


def say(comp, msg, name='Status'):
	_say_b1(comp, msg, name)
	redraw(comp)


def set_skip(comp, on):
	_set_skip_b1(comp, on)
	redraw(comp)


def check(comp):
	_check_b1(comp)
	rr = rows(comp)
	if rr and rr[0]['state'] in LATE and (row(comp) or {}).get('state') not in LATE and not state(comp).get('keep_pick'):
		comp.par.Pick.val = rr[0]['path']            # lo primero que se ve es lo que hay por actualizar
		show(comp)
	redraw(comp)


def on_change(comp, par, prev):
	_on_change_b1(comp, par, prev)
	if par.name == 'Pick':
		i = next((i for i, r in enumerate(rows(comp)) if r['path'] == par.eval()), None)
		if i is not None:
			state(comp)['page'] = i // NROW
	redraw(comp)


def on_pulse(comp, par):
	if par.name == 'Openwindow':
		return open_window(comp) if not comp.op('win').isOpen else close_window(comp)
	_on_pulse_b1(comp, par)
	redraw(comp)


def finish(comp):
	s = state(comp)
	last = s.setdefault('last', {})
	for j in s['log']:
		if 'error' in j:
			last[j['path']] = ('Not changed: ' + j['error'], C_ERR)
		else:
			t = j['from'] + ARROW + j['to'] + ', '
			if j['errors']:
				last[j['path']] = (t + 'with an error: ' + j['errors'], C_ERR)
			else:
				last[j['path']] = (t + ('nothing lost' if not j['lost'] else 'not carried over: ' + ', '.join(j['lost'])), C_AMB if j['lost'] else C_ACC)
	s['keep_pick'] = True                            # tras actualizar se queda en el que se ha cambiado
	_finish_b1(comp)
	s['keep_pick'] = False


def on_start(comp):
	w = comp.op('win')
	if w is not None:
		if w.isOpen:
			w.par.winclose.pulse()                   # TD reabre al cargar las ventanas que se guardaron abiertas
		w.par.winop = ''
	_on_start_b1(comp)
	if comp.op('tile_spec') is not None:
		redraw(comp)
'''
u = comp.op('util')
t = u.text
i = t.find(MARK)
j = t.find('# ---- build', i + 10) if i >= 0 else -1
u.text = (t[:i] if i >= 0 else t).rstrip() + chr(10) * 3 + UTIL2.rstrip() + chr(10) + (chr(10) * 2 + t[j:] if j >= 0 else '')     # en su sitio: lo de detrás se apoya en esto
M = u.module
TW, TH = M.TW, M.TH

pg = next(p for p in comp.customPages if p.name == 'Library')
if getattr(comp.par, 'Openwindow', None) is None:
	pg.appendPulse('Openwindow', label='Open / Close Window')
comp.par.Version.default = comp.par.Version.val = VERSION
pe = comp.op('list_exec')
setpar(pe, 'pars', 'Pick Language Skip Allwhat Check Update Updateall Restore Openbackups Openwindow')

# ---------------------------------------------------------------------------
# 2. Red del panel
# ---------------------------------------------------------------------------
X0 = -600
Y0 = -450
ts = make(constantCHOP, 'tile_size', X0, Y0 + 300)    # nº de cajas, tick (cambia al redibujar)
if ts.seq.const.numBlocks < 2:
	ts.seq.const.numBlocks = 2
setpar(ts, 'const0name', 'n')
setpar(ts, 'const1name', 'tick')

TCB = '''# libraryCTRL: rects del tile (util.tile_array) a la textura; solo cocina cuando cambia tile_size (tick)
def onSetupParameters(scriptOp):
	return

def onPulse(par):
	return

def onCook(scriptOp):
	scriptOp.parent().op('tile_size')['tick'].eval()
	scriptOp.copyNumpyArray(scriptOp.parent().op('util').module.tile_array(scriptOp.parent()))
	return
'''
tcb = make(textDAT, 'tile_data_callbacks', X0 + 150, Y0 + 450)
tcb.par.language = 'python'
tcb.text = TCB
td_ = make(scriptTOP, 'tile_data', X0 + 175, Y0 + 300)
setpar(td_, 'callbacks', 'tile_data_callbacks')
for d in list(td_.docked):
	if d is not tcb:
		d.destroy()
tcb.dock = td_
setpar(td_, 'format', 'rgba32float')

sp = make(tableDAT, 'tile_spec', X0, Y0 + 150)
if sp.numRows == 0:
	sp.appendRow(['x', 'y', 'text'])
tt = make(textTOP, 'tile_txt', X0 + 175, Y0 + 150)
setpar(tt, 'specdat', 'tile_spec')
setpar(tt, 'text', '')
setpar(tt, 'outputresolution', 'custom')
setpar(tt, 'resolutionw', TW)
setpar(tt, 'resolutionh', TH)
setpar(tt, 'format', 'rgba8fixed')
setpar(tt, 'font', 'Arial')
setpar(tt, 'bold', True)
setpar(tt, 'fontsizexunit', 'pixels')
setpar(tt, 'fontsizex', 15)
setpar(tt, 'keepfontratio', True)
setpar(tt, 'alignx', 'left')
setpar(tt, 'aligny', 'bottom')
for n, v in (('fontcolorr', 1.0), ('fontcolorg', 1.0), ('fontcolorb', 1.0), ('fontalpha', 1.0),
			 ('bgcolorr', 0.0), ('bgcolorg', 0.0), ('bgcolorb', 0.0), ('bgalpha', 0.0)):
	setpar(tt, n, v)

TILE = '''// libraryCTRL: tile. Entrada 0 = rects (N x 3: fila 0 caja x0 y0 x1 y1 en px con y hacia abajo, fila 1 relleno,
// fila 2 tinta del texto; alfa 0 = no cambia), entrada 1 = textos en blanco (Text TOP). El último rect manda.
uniform vec4 uN;    // x: nº de rects
out vec4 fragColor;
void main() {
	vec2 R = uTDOutputInfo.res.zw;
	vec2 p = vUV.st * R;
	float yd = R.y - p.y;
	vec3 c = vec3(0.07);
	vec3 ink = vec3(0.92);
	int n = int(uN.x + 0.5);
	for (int i = 0; i < n; i++) {
		vec4 r = texelFetch(sTD2DInputs[0], ivec2(i, 0), 0);
		if (p.x >= r.x && p.x < r.z && yd >= r.y && yd < r.w) {
			vec4 f = texelFetch(sTD2DInputs[0], ivec2(i, 1), 0);
			vec4 k = texelFetch(sTD2DInputs[0], ivec2(i, 2), 0);
			if (f.a > 0.0) c = f.rgb;
			if (k.a > 0.0) ink = k.rgb;
		}
	}
	vec4 t = texture(sTD2DInputs[1], vUV.st);
	c = mix(c, ink, t.a);
	fragColor = TDOutputSwizzle(vec4(c, 1.0));
}
'''
tg = make(glslTOP, 'tile_glsl', X0 + 350, Y0 + 150)
connect(tg, 0, td_)
connect(tg, 1, tt)
tsh = make(textDAT, 'tile_shader', X0 + 350, Y0 + 300)
tsh.par.language = 'glsl'
tsh.text = TILE
tsh.dock = tg
setpar(tg, 'pixeldat', 'tile_shader')
for d in list(tg.docked):
	if d is not tsh:
		d.destroy()
setpar(tg, 'pixeldat', 'tile_shader')
setpar(tg, 'format', 'rgba8fixed')
setpar(tg, 'outputresolution', 'custom')
setpar(tg, 'resolutionw', TW)
setpar(tg, 'resolutionh', TH)
setpar(tg, 'inputfiltertype', 'nearest')
tg.seq.vec.numBlocks = 1
setpar(tg, 'vec0name', 'uN')
setexpr(tg, 'vec0valuex', "op('tile_size')['n']")
for cn in 'yzw':
	setpar(tg, 'vec0value' + cn, 0)

nt = make(nullTOP, 'null_tile', X0 + 525, Y0 + 150)
connect(nt, 0, tg)

tl = make(containerCOMP, 'tile', X0 + 700, Y0 + 150)
setpar(tl, 'w', TW)
setpar(tl, 'h', TH)
setpar(tl, 'top', 'null_tile')
setpar(tl, 'topfill', 'best')
setpar(tl, 'bgalpha', 1)

CLICK = '''# tile_click: un clic en el panel
def onOffToOn(panelValue):
	t = me.parent().op('tile')
	op('util').module.tile_click(me.parent(), float(t.panel.u), float(t.panel.v))
	return

def whileOn(panelValue):
	return

def onOnToOff(panelValue):
	return

def whileOff(panelValue):
	return

def onValueChange(panelValue, prev):
	return
'''
pc = make(panelexecuteDAT, 'tile_click', X0 + 700, Y0 + 0)
pc.text = CLICK
setpar(pc, 'panels', 'tile')
setpar(pc, 'panelvalue', 'lselect')
setpar(pc, 'offtoon', True)
setpar(pc, 'ontooff', False)
setpar(pc, 'whileon', False)
setpar(pc, 'whileoff', False)
setpar(pc, 'valuechange', False)
setpar(pc, 'active', True)

w = make(windowCOMP, 'win', X0 + 875, Y0 + 150)
for k, v in (('winop', ''), ('title', 'libraryCTRL'), ('size', 'custom'), ('winw', TW), ('winh', TH), ('dpiscaling', 'native'),
			 ('justifyoffsetto', 'primarydisplay'), ('justifyh', 'center'), ('justifyv', 'center'), ('winoffsetx', 0), ('winoffsety', 0),
			 ('borders', True), ('bordersinsize', False), ('alwaysontop', True), ('closeescape', True), ('cursorvisible', 'alwaysvisible')):
	setpar(w, k, v)

comp.par.opviewer = './tile'
b = comp.op('build2')
if b is not None:
	b.nodeX, b.nodeY = -900, 150
comp.clearScriptErrors(recurse=True)
M.on_start(comp)
M.tile_draw(comp)
pe.cook(force=True)
print('build2: hecho (%s)' % VERSION)
