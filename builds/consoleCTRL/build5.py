# consoleCTRL — build5: Edit Layout (1.2, fase 1): reordenar arrastrando en la propia consola
# Ejecutar DENTRO del COMP DESPUÉS de build1, build2 y build3 (Text DAT build5 → Run Script). Idempotente.
# Si se re-ejecuta build3 (corta el util en su marca), volver a ejecutar build5. Para exportar: build4 al final.
#
#   Edit Layout (página Console, o el botón EDIT del título; oculto en Perform): encima de la consola hay una capa
#   que se queda los clics (los controles no tocan nada).
#     Arrastrar un elemento → línea flúor donde cae. Arrastrar una sección (cabecera o pestaña) → con su contenido.
#     Soltar un elemento sobre una pestaña → al final de esa sección.
#     Clic → seleccionar: lo siguiente que se añada (Learn / Add Item) entra justo debajo.

comp = me.parent()

# ---------------------------------------------------------------------------
# 1. Parámetro Edit Layout (página Console)
# ---------------------------------------------------------------------------
pg = next((x for x in comp.customPages if x.name == 'Console'), None)
assert pg is not None, 'build5: ejecutar build1 antes'
if getattr(comp.par, 'Editlayout', None) is None:
	p = pg.appendToggle('Editlayout', label='Edit Layout (drag to reorder)')[0]
	p.default = p.val = False
comp.par.Editlayout.startSection = True
try:
	pg.sort('Title', 'Width', 'Scale', 'Openviewer', 'Closeviewer', 'Editlayout', 'Count')
except Exception as e:
	print('build5: AVISO, no pude ordenar la página Console:', e)

# ---------------------------------------------------------------------------
# 2. util: fase 4 (después de la marca de fase 3; se corta en su propia marca al re-ejecutar)
# ---------------------------------------------------------------------------
UTIL4 = r'''def editing(comp):
	p = getattr(comp.par, 'Editlayout', None)
	return p is not None and bool(p.eval())


def block_type(comp, k):
	return getattr(comp.par, 'Ctl%dtype' % k).eval()


def sec_span(comp, k):
	"""Nº de bloques de la sección que empieza en k (cabecera + contenido)."""
	n = nctl(comp)
	j = k + 1
	while j < n and block_type(comp, j) != 'section':
		j += 1
	return j - k


def move_items(comp, k, num, dest):
	"""Mueve num bloques desde k para que queden delante del bloque dest (índice de ahora; nctl = al final).
	Devuelve el índice nuevo del primero."""
	n = nctl(comp)
	if k <= dest <= k + num:
		return k
	order = list(range(n))
	seg, rest = order[k:k + num], order[:k] + order[k + num:]
	at = dest if dest < k else dest - num
	cur = list(range(n))
	for i, orig in enumerate(rest[:at] + seg + rest[at:]):
		j = cur.index(orig)
		if j != i:
			comp.seq.Ctl.moveBlock(j, i)
			cur.insert(i, cur.pop(j))
	schedule(comp)
	return at


# ---- lo nuevo entra debajo de lo seleccionado
def place_new(comp, before):
	s = state(comp)
	n = nctl(comp)
	sel = s.get('sel')
	if not editing(comp) or sel is None or n <= before or sel >= n - 1:
		return
	s['sel'] = move_items(comp, n - 1, 1, sel + 1)


_add_ctl_b3 = add_ctl


def add_ctl(comp, par):
	before = nctl(comp)
	_add_ctl_b3(comp, par)
	place_new(comp, before)


_add_item_b3 = add_item


def add_item(comp, t):
	before = nctl(comp)
	_add_item_b3(comp, t)
	place_new(comp, before)


_delete_ctl_b3 = delete_ctl


def delete_ctl(comp, k):
	state(comp)['sel'] = None
	_delete_ctl_b3(comp, k)


_move_ctl_b3 = move_ctl


def move_ctl(comp, k, dk):
	state(comp)['sel'] = None
	_move_ctl_b3(comp, k, dk)


_clear_all_b3 = clear_all


def clear_all(comp):
	state(comp)['sel'] = None
	_clear_all_b3(comp)


# ---- capa de edición
def scale(comp):
	return max(0.5, float(comp.par.Scale.eval()))


def place(o, x, y, w, h):
	o.par.x, o.par.y = int(x), int(y)
	o.par.w, o.par.h = max(1, int(w)), max(1, int(h))
	o.par.display = True


def hide(ov, *names):
	for nm in names:
		o = ov.op(nm)
		if o is not None:
			o.par.display = False


def rows_now(comp):
	"""Filas a la vista: nombre → (x, y desde abajo, ancho, alto)."""
	out = {}
	for it in state(comp).get('items', []):
		r = op(it['path'])
		if r is not None and r.par.display.eval():
			out[r.name] = (r.par.x.eval(), r.par.y.eval(), r.par.w.eval(), r.par.h.eval())
	return out


def block_of(name):
	return int(name[1:]) if name[:1] == 'r' and name[1:].isdigit() else None


def edit_button(comp):
	"""Botón EDIT / DONE a la derecha del título; en Perform no se ve (la consola es del operador)."""
	r = comp.op('ui/title')
	if r is None:
		return
	S = scale(comp)
	w, h = r.par.w.eval(), r.par.h.eval()
	bw, bh = int(62 * S), int(26 * S)
	b = r.op('editbtn')
	if b is None:
		load_style(comp)
		b = box(r, 'editbtn', w - bw - 6 * S, (h - bh) / 2 + 3 * S, bw, bh, TRACK)
		t = text(b, 'label', 0, 0, bw, bh, 'EDIT', size=13 * S, align='center')
		b.par.clickthrough = t.par.clickthrough = True
	on = editing(comp)
	b.op('label').par.text = 'DONE' if on else 'EDIT'
	rgb(b, 'bgcolor', ACC if on else TRACK)
	rgb(b.op('label'), 'fontcolor', INK if on else TXT)
	b.par.display = on or not ui.performMode


def on_button(comp, X, Y):
	"""¿El punto (X, Y del ui) cae en el botón?"""
	r = comp.op('ui/title')
	b = r.op('editbtn') if r is not None else None
	if b is None or not b.par.display.eval():
		return False
	x = X - r.par.x.eval() - b.par.x.eval()
	y = Y - r.par.y.eval() - b.par.y.eval()
	return 0 <= x <= b.par.w.eval() and 0 <= y <= b.par.h.eval()


def edit_dress(comp):
	edit_button(comp)
	ui_ = comp.op('ui')
	ov = ui_.op('overlay')
	if not editing(comp):
		if ov is not None:
			ov.destroy()
		return
	if ov is None:
		load_style(comp)
		S = scale(comp)
		ov = box(ui_, 'overlay', 0, 0, 10, 10)
		ov.par.layer = 10
		ov.nodeX, ov.nodeY = -200, 0
		for nm in ('ft', 'fb', 'fl', 'fr', 'st', 'sb', 'sl', 'sr', 'drop'):
			box(ov, nm, 0, 0, 1, 1, ACC)
		g = box(ov, 'ghost', 0, 0, 10, 10, ACC, 0.92)
		text(g, 'label', 8 * S, 0, 10, 10, '', color=INK, size=13 * S)
		for c in ov.findChildren(type=COMP, depth=None):
			c.par.clickthrough = True
	place_overlay(comp)


def frame(ov, pre, x, y, w, h, t):
	place(ov.op(pre + 't'), x, y + h - t, w, t)
	place(ov.op(pre + 'b'), x, y, w, t)
	place(ov.op(pre + 'l'), x, y, t, h)
	place(ov.op(pre + 'r'), x + w - t, y, t, h)


def place_overlay(comp):
	ui_ = comp.op('ui')
	ov = ui_.op('overlay')
	if ov is None:
		return
	W, H = ui_.par.w.eval(), ui_.par.h.eval()
	place(ov, 0, 0, W, H)
	frame(ov, 'f', 0, 0, W, H, 2)
	hide(ov, 'drop', 'ghost')
	draw_sel(comp)


def draw_sel(comp):
	ov = comp.op('ui/overlay')
	if ov is None:
		return
	sel = state(comp).get('sel')
	rc = rows_now(comp).get('r%d' % sel) if sel is not None else None
	if rc is None:
		hide(ov, 'st', 'sb', 'sl', 'sr')
	else:
		frame(ov, 's', *rc, t=max(2, int(2 * scale(comp))))


_relayout_b3 = relayout


def relayout(comp):
	_relayout_b3(comp)
	edit_button(comp)
	place_overlay(comp)


_rebuild_b3 = rebuild


def rebuild(comp):
	state(comp).pop('ed', None)
	ui_ = comp.op('ui')                                  # margen que dejó la fase 1 en el .tox: con align none desplaza
	ui_.par.marginl = ui_.par.marginr = ui_.par.marginb = ui_.par.margint = 0       # las filas (Padding ya lo pone)
	_rebuild_b3(comp)
	n = nctl(comp)
	if state(comp).get('sel') is not None and state(comp)['sel'] >= n:
		state(comp)['sel'] = None
	edit_dress(comp)


_bind_panels_b3 = bind_panels


def bind_panels(comp, lst):
	if editing(comp):
		lst += ' ui/overlay'
	_bind_panels_b3(comp, lst)


def set_edit(comp, on):
	s = state(comp)
	s.pop('ed', None)
	s['sel'] = None
	edit_dress(comp)
	bind_panels(comp, ' '.join('ui/' + op(it['path']).name for it in s.get('items', []) if op(it['path']) is not None))
	status(comp, 'Edit Layout: drag to reorder, click to insert below' if on else '')


def select(comp, k):
	s = state(comp)
	s['sel'] = k
	draw_sel(comp)
	if k is None:
		status(comp, 'Edit Layout: drag to reorder, click to insert below')
	else:
		status(comp, 'selected: %s (Item %d) - new items go below' % (item_name(comp, k), k + 1))


def item_name(comp, k):
	d = get_ctl(comp, k)
	return d['label'] or d['par'] or d['type']


# ---- arrastre
def headers(comp):
	"""Bloques de las cabeceras a la vista, en el orden de las pestañas."""
	return [k for k in range(nctl(comp)) if block_type(comp, k) == 'section'
			and getattr(comp.par, 'Ctl%dshow' % k).eval()]


def tab_at(comp, X, Y):
	rc = rows_now(comp).get('tabs')
	if rc is None:
		return None
	x, y, w, h = rc
	n = int(comp.op('ui/tabs').par.Count.eval())
	if not (x <= X <= x + w and y <= Y <= y + h) or not n:
		return None
	return min(n - 1, int((X - x) / w * n))


def tab_rect(comp, i):
	x, y, w, h = rows_now(comp)['tabs']
	n = int(comp.op('ui/tabs').par.Count.eval())
	return x + i * w / n, y, w / n, h


def dist(X, Y, rc):
	x, y, w, h = rc
	return max(x - X, 0, X - x - w) * 4 + max(y - Y, 0, Y - y - h)      # primero la columna / la celda de la línea


def find_drop(comp, ed, X, Y):
	"""(destino = bloque delante del que cae, rectángulo de la línea) o None."""
	s = state(comp)
	n = nctl(comp)
	t = max(3, int(3 * scale(comp)))
	rows = rows_now(comp)
	body = {block_of(nm): rc for nm, rc in rows.items() if block_of(nm) is not None}
	heads = headers(comp)
	tabs = s['geom']['tabs']
	if ed.get('tab') is not None:                        # una pestaña: solo entre pestañas
		j = tab_at(comp, X, Y)
		if j is None or j == ed['tab'] or j >= len(heads):
			return None
		x, y, w, h = tab_rect(comp, j)
		left = j < ed['tab']
		dest = heads[j] if left else heads[j] + sec_span(comp, heads[j])
		return dest, (x if left else x + w - t, y, t, h)
	if ed['section']:                                    # una sección: delante de otra cabecera o al final
		spots = [(k, body[k][0], body[k][1] + body[k][3], body[k][2]) for k in heads if k in body]
		if body:
			last = max(body)
			x, y, w, h = body[last]
			spots.append((n, x, y, s['geom']['RW']))
		if not spots:
			return None
		dest, x, y, w = min(spots, key=lambda p: dist(X, Y, (p[1], p[2], p[3], 0)))
		return dest, (x, y - t / 2, w, t)
	if tabs:
		j = tab_at(comp, X, Y)
		if j is not None and j < len(heads):             # sobre una pestaña: al final de esa sección
			return heads[j] + sec_span(comp, heads[j]), tab_rect(comp, j)[:3] + (t,)
	if not body:
		return None
	k = min(body, key=lambda i: dist(X, Y, body[i]))
	x, y, w, h = body[k]
	if w < s['geom']['RW'] - 2:                          # elemento estrecho: a la izquierda o a la derecha
		before = X < x + w / 2
		line = (x - t / 2 if before else x + w - t / 2, y, t, h)
	else:
		before = Y > y + h / 2
		line = (x, (y + h if before else y) - t / 2, w, t)
	return (k if before else k + 1), line


def mouse(comp, o):
	ui_ = comp.op('ui')
	return o.panel.u.val * ui_.par.w.eval(), o.panel.v.val * ui_.par.h.eval()


def edit_press(comp, o):
	s = state(comp)
	if s.get('press') == (o.path, absTime.frame):
		return
	s['press'] = (o.path, absTime.frame)
	X, Y = mouse(comp, o)
	if on_button(comp, X, Y):
		comp.par.Editlayout = False
		return
	ed = {'x': X, 'y': Y, 'moved': False, 'drop': None, 'k': None, 'tab': None, 'section': False, 'num': 1}
	j = tab_at(comp, X, Y)
	if j is not None:
		heads = headers(comp)
		if j >= len(heads):
			return
		ed.update(tab=j, section=True, k=heads[j], num=sec_span(comp, heads[j]))
	else:
		for name, (x, y, w, h) in rows_now(comp).items():
			k = block_of(name)
			if k is not None and x <= X <= x + w and y <= Y <= y + h:
				sect = block_type(comp, k) == 'section'
				ed.update(k=k, section=sect, num=sec_span(comp, k) if sect else 1)
	s['ed'] = ed


def edit_drag(comp, o):
	ed = state(comp).get('ed')
	if ed is None or ed['k'] is None:
		return
	X, Y = mouse(comp, o)
	S = scale(comp)
	if not ed['moved'] and abs(X - ed['x']) + abs(Y - ed['y']) < 6 * S:
		return
	ed['moved'] = True
	ov = comp.op('ui/overlay')
	hit = find_drop(comp, ed, X, Y)
	if hit is not None and ed['k'] <= hit[0] <= ed['k'] + ed['num']:
		hit = None                                       # se quedaría donde está: sin línea
	ed['drop'] = None if hit is None else hit[0]
	if hit is None:
		hide(ov, 'drop')
	else:
		place(ov.op('drop'), *hit[1])
	gw, gh = int(170 * S), int(24 * S)
	g = ov.op('ghost')
	gx = max(0, min(ov.par.w.eval() - gw, X + 12 * S))
	place(g, gx, max(0, Y - gh - 6 * S), gw, gh)
	lb = g.op('label')
	lb.par.w, lb.par.h = int(gw - 16 * S), gh
	name = item_name(comp, ed['k'])
	lb.par.text = name + (' (+%d)' % (ed['num'] - 1) if ed['num'] > 1 else '')


def edit_release(comp):
	s = state(comp)
	ed = s.pop('ed', None)
	if ed is None:
		return
	ov = comp.op('ui/overlay')
	if ov is not None:
		hide(ov, 'drop', 'ghost')
	if not ed['moved']:
		if ed['tab'] is not None:
			s['sel'] = None
			comp.par.Tab = ed['tab']
			select(comp, None)
		else:
			select(comp, None if ed['k'] == s.get('sel') else ed['k'])
		return
	if ed['drop'] is None:
		return
	new = move_items(comp, ed['k'], ed['num'], ed['drop'])
	if s['geom']['tabs'] and ed['section']:
		comp.par.Tab = sum(1 for k in headers(comp) if k < new)
	s['sel'] = None if ed['tab'] is not None else new
	status(comp, 'moved: %s (Item %d)' % (item_name(comp, new), new + 1))


_on_press_b3 = on_press


def on_press(comp, o):
	r = row_of(o)
	if r is not None and r.name == 'overlay':
		edit_press(comp, r)
		return
	if r is not None and r.name == 'title':
		if on_button(comp, r.par.x.eval() + r.panel.u.val * r.par.w.eval(),
					 r.par.y.eval() + r.panel.v.val * r.par.h.eval()):
			s = state(comp)
			if s.get('press') != (r.path, absTime.frame):
				s['press'] = (r.path, absTime.frame)
				comp.par.Editlayout = not comp.par.Editlayout.eval()
		return
	_on_press_b3(comp, o)


_on_drag_b3 = on_drag


def on_drag(comp, o):
	r = row_of(o)
	if r is not None and r.name == 'overlay':
		edit_drag(comp, r)
		return
	_on_drag_b3(comp, o)


_on_release_b3 = on_release


def on_release(comp, o):
	r = row_of(o)
	if r is not None and r.name == 'overlay':
		edit_release(comp)
		return
	_on_release_b3(comp, o)


# ---- en la instalación no se edita
_on_start_b3 = on_start


def on_start(comp):
	comp.par.Editlayout = False
	_on_start_b3(comp)


_check_b3 = check


def check(comp):
	_check_b3(comp)
	s = state(comp)
	pm = bool(ui.performMode)
	if s.get('pm4') != pm:
		s['pm4'] = pm
		if pm and editing(comp):
			comp.par.Editlayout = False
		edit_button(comp)
'''

MARK4 = '# ==== fase 4 (build5) ===='
util = comp.op('util')
src = util.text
assert '# ==== fase 3 (build3) ====' in src, 'build5: ejecutar build3 antes'
cut = src.find(MARK4)
if cut >= 0:
	src = src[:cut]
util.text = src.rstrip() + '\n\n\n' + MARK4 + '\n' + UTIL4

# ---------------------------------------------------------------------------
# 3. Callbacks: list_exec avisa de Edit Layout; panel_exec sigue también el arrastre vertical
# ---------------------------------------------------------------------------
le = comp.op('list_exec')
src = le.text
if "n == 'Editlayout'" not in src:
	old = '\telif n in u().WINPARS:\n'
	assert src.count(old) == 1, 'build5: list_exec ha cambiado'
	le.text = src.replace(old, "\telif n == 'Editlayout':\n\t\tu().set_edit(comp, par.eval())\n" + old)
pe = comp.op('panel_exec')
src = pe.text
if "if n in ('u', 'v'):" not in src:
	old = "\tif n == 'u':\n"
	assert src.count(old) == 1, 'build5: panel_exec ha cambiado'
	pe.text = src.replace(old, "\tif n in ('u', 'v'):\n")

b = comp.op('build5')
if b is not None:
	b.nodeX, b.nodeY = -900, -150
u = comp.op('util').module
comp.par.Editlayout = False
u.rebuild(comp)
print('build5: OK')
