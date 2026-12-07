# mapOUT — build5: pestaña CHASE de la ventana de edición (fase C de la 1.1).
# Ejecutar DENTRO del COMP después de build1, build2 y build4 (re-ejecutar build2 obliga a re-ejecutar este). Idempotente.
#
#   CHASE = la salida (una pantalla o All) con el Chase en vivo; cada slice lleva el número de sus pasos.
#   Pinchar un slice lo mete o lo saca del paso elegido (la secuencia pasa a Custom Steps).
#   Lista de la izquierda: Chase On (vista previa), secuencias, patrón, pantallas, tira de pasos (+, vaciar, borrar, mover),
#   Step / Restart y cómo avanza. Los parámetros de la derecha enseñan la página Chase.
#   Solo cambia la ventana: con ella cerrada no se calcula nada.

comp = me.parent()
MARK = '# ---- build5: pestaña CHASE'
UTIL5 = MARK + ''' ----
CSHORT = {'onebyone': 'One by one', 'columns': 'Columns', 'rows': 'Rows', 'center': 'Center', 'mirror': 'Mirror',
		  'random': 'Random', 'all': 'All', 'custom': 'Custom'}


def chase_mode(comp):
	e = ed(comp)
	return bool(e.get('chase')) and e['tab'] == 'out'


def cstep(comp, n):
	"""Paso que se edita (el que llenan los clics), dentro de la secuencia."""
	e = ed(comp)
	e['cstep'] = min(max(int(e.get('cstep', 0)), 0), max(n - 1, 0))
	return e['cstep']


def set_steps(comp, k, sts):
	"""Pasos de la secuencia k como Custom Steps ('0' = paso vacio)."""
	put(sqp(comp, k, 'steps'), ', '.join(' '.join(str(j + 1) for j in s) or '0' for s in sts))
	put(sqp(comp, k, 'pattern'), 'custom')
	ch(comp)['key'] = None


def edit_steps(comp):
	"""(secuencia, pasos como listas, paso elegido): lo que se ve, listo para cambiarlo."""
	k = cur_seq(comp)
	sts = [list(s) for s in seq_steps(comp, k)[1]] or [[]]
	return k, sts, cstep(comp, len(sts))


def chase_click(comp, j):
	"""Un slice entra o sale del paso elegido. Si no estaba en las pantallas de la secuencia, pasa a todas."""
	if is_mask(comp, j):
		return
	k, sts, i = edit_steps(comp)
	if j not in seq_members(comp, k) and sqp(comp, k, 'scope').eval() != 'all':
		put(sqp(comp, k, 'scope'), 'all')
		ch(comp)['key'] = None
	if j in sts[i]:
		sts[i].remove(j)
	else:
		sts[i].append(j)
	set_steps(comp, k, sts)


def chase_at(comp, p):
	"""El slice que se pincha: de los que hay debajo, el mas pequeño (uno a pantalla completa no tapa a los de encima). Sin mascaras."""
	ALL, (ox, oy), ns, sc0 = all_view(comp), off(comp), nscreens(comp), sel_screen(comp)
	best = None
	for j in range(count(comp)):
		g = get_geo(comp, j)
		sj = g.get('sc', 0)
		if g.get('k') or sj >= ns or (not ALL and sj != sc0):
			continue
		o = off(comp, sj) if ALL else (ox, oy)
		_SC.append(sj)
		try:
			ed_ = edge(comp, g, 'out')
		finally:
			_SC.pop()
		if inside((p[0] + ox - o[0], p[1] + oy - o[1]), ed_):
			a = box(ed_)
			if best is None or a[2] * a[3] < best[0]:
				best = (a[2] * a[3], j)
	return best and best[1]


def del_seq(comp, k):
	n = comp.seq.Seq.numBlocks
	if n <= 1:
		for f, v in (('name', 'Sequence 1'), ('pattern', 'columns'), ('scope', 'all'), ('count', 1), ('steps', '')):
			put(sqp(comp, 0, f), v)
	else:
		for b in range(k, n - 1):
			for f in ('name', 'pattern', 'scope', 'count', 'steps'):
				sqp(comp, b, f).val = sqp(comp, b + 1, f).eval()
		comp.seq.Seq.numBlocks = n - 1
	seq_setup(comp)
	put(comp.par.Chaseseq, str(min(k, nseq(comp) - 1)))


def chase_tool(comp, a, arg):
	e, k = ed(comp), cur_seq(comp)
	if a == 'c_on':
		comp.par.Chase = not comp.par.Chase.eval()
	elif a == 'c_seq':
		put(comp.par.Chaseseq, str(arg))
		e['cstep'] = 0
	elif a == 'c_addseq':
		n = comp.seq.Seq.numBlocks
		if n < MAXSEQ:
			comp.seq.Seq.numBlocks = n + 1
			seq_setup(comp)
			for f, v in (('name', 'Sequence %d' % (n + 1)), ('pattern', 'custom'), ('scope', 'all'), ('count', 1), ('steps', '0')):
				put(sqp(comp, n, f), v)
			seq_setup(comp)
			put(comp.par.Chaseseq, str(n))
			e['cstep'] = 0
	elif a == 'c_delseq':
		del_seq(comp, k)
		e['cstep'] = 0
	elif a == 'c_pat':
		put(sqp(comp, k, 'pattern'), arg)
	elif a == 'c_scope':
		put(sqp(comp, k, 'scope'), arg)
	elif a == 'c_count':
		p = sqp(comp, k, 'count')
		put(p, min(max(int(p.eval()) + arg, 1), MAXS))
	elif a == 'c_step':
		e['cstep'] = arg
	elif a in ('c_addstep', 'c_delstep', 'c_clear', 'c_left', 'c_right'):
		k, sts, i = edit_steps(comp)
		if a == 'c_addstep':
			sts.insert(i + 1, [])
			e['cstep'] = i + 1
		elif a == 'c_delstep':
			sts.pop(i)
			sts = sts or [[]]
			e['cstep'] = min(i, len(sts) - 1)
		elif a == 'c_clear':
			sts[i] = []
		elif a == 'c_left' and i > 0:
			sts[i - 1], sts[i] = sts[i], sts[i - 1]
			e['cstep'] = i - 1
		elif a == 'c_right' and i < len(sts) - 1:
			sts[i + 1], sts[i] = sts[i], sts[i + 1]
			e['cstep'] = i + 1
		set_steps(comp, k, sts)
	elif a == 'c_go':
		chase_pulse(comp, 'Chasestep')
	elif a == 'c_restart':
		chase_pulse(comp, 'Chaserestart')
	elif a == 'c_adv':
		m = comp.par.Chaseadvance
		m.val = m.menuNames[(m.menuIndex + 1) % len(m.menuNames)]
	elif a == 'c_every':
		m = comp.par.Chaseevery
		m.val = m.menuNames[min(max(m.menuIndex + arg, 0), len(m.menuNames) - 1)]
	ch(comp)['key'] = None


# ---- lista de la izquierda en CHASE
def chase_side(comp):
	e, boxes, txt, hits = ed(comp), [], [], []
	H = comp.op('ed_state')['ch'].eval()

	def rect(x, y, w, h, fill, ink=WHITE):
		boxes.append(((x, y, x + w, y + h), fill + (1.0,), ink + (1.0,)))

	def label(t, x, y, h, w=None, right=False):
		t = cut(comp, t, (w or 400) - 6)
		px = x if w is None else (x + w - tw(comp, t) - 6 if right else x + (w - tw(comp, t)) / 2)
		txt.append((round(px), round(H - (y + h / 2) - 5), t))

	def button(t, x, y, w, h, a, arg=None, on=False, dim=False):
		rect(x, y, w, h, FLU if on else (0.30, 0.30, 0.28))
		rect(x + 1, y + 1, w - 2, h - 2, FLU if on else (0.04, 0.04, 0.04), (0.02, 0.02, 0.02) if on else (GREY if dim else WHITE))
		label(t, x, y, h, w)
		hits.append((x, y, x + w, y + h, a, arg))

	rect(0, 0, SW, H, (0.024, 0.024, 0.024))
	rect(SW - 1, 0, 1, H, (0.30, 0.30, 0.28))
	x0, w = 10, SW - 21
	h2, h3 = (w - 6) / 2, (w - 12) / 3
	y = 10
	button('INPUT', x0, y, h3, 32, 'in')
	button('OUTPUT', x0 + h3 + 6, y, h3, 32, 'out')
	button('CHASE', x0 + 2 * (h3 + 6), y, h3, 32, 'chase', on=True)
	y += 38
	ns, sc0, ALL = nscreens(comp), sel_screen(comp), all_view(comp)
	if ns > 1:
		b4 = (w - (ns + 1) * 4) / (ns + 1)
		button('All', x0, y, b4, 24, 'all', on=ALL)
		for i in range(ns):
			button('S%d' % (i + 1), x0 + (i + 1) * (b4 + 4), y, b4, 24, 'screen', i, on=i == sc0 and not ALL, dim=not screen_on(comp, i))
		y += 30
	on = bool(comp.par.Chase.eval())
	button('CHASE ON · playing' if on else 'Chase off · press to play', x0, y, w, 28, 'c_on', on=on)
	y += 36
	c, k = ch(comp), cur_seq(comp)
	label('SEQUENCES', x0, y, 18)
	y += 20
	for b in range(nseq(comp)):
		me_ = b == k
		rect(x0, y, w, 24, FLU if me_ else (0.10, 0.10, 0.095), (0.02, 0.02, 0.02) if me_ else WHITE)
		label(sqp(comp, b, 'name').eval() or 'Sequence %d' % (b + 1), x0 + 8, y, 24, None)
		label(CSHORT.get(sqp(comp, b, 'pattern').eval(), ''), x0, y, 24, w, right=True)
		hits.append((x0, y, x0 + w, y + 24, 'c_seq', b))
		y += 27
	button('+ Sequence', x0, y, h2, 24, 'c_addseq', dim=comp.seq.Seq.numBlocks >= MAXSEQ)
	button('Delete', x0 + h2 + 6, y, h2, 24, 'c_delseq')
	y += 34
	pat = sqp(comp, k, 'pattern').eval()
	label('PATTERN', x0, y, 18)
	y += 20
	for i, pn in enumerate(PATTERNS):
		button(CSHORT[pn], x0 + (i % 2) * (h2 + 6), y + (i // 2) * 28, h2, 24, 'c_pat', pn, on=pat == pn)
	y += 4 * 28 + 2
	if ns > 1:
		scope = sqp(comp, k, 'scope').eval()
		b4 = (w - ns * 4) / (ns + 1)
		button('All', x0, y, b4, 24, 'c_scope', 'all', on=scope == 'all')
		for i in range(ns):
			button('S%d' % (i + 1), x0 + (i + 1) * (b4 + 4), y, b4, 24, 'c_scope', str(i), on=scope == str(i))
		y += 30
	if pat == 'random':
		n_ = int(sqp(comp, k, 'count').eval())
		button('−', x0, y, 26, 24, 'c_count', -1, dim=n_ <= 1)
		label('%d slice%s per step' % (n_, '' if n_ == 1 else 's'), x0 + 26, y, 24, w - 52)
		button('+', x0 + w - 26, y, 26, 24, 'c_count', 1)
		y += 30
	ks, sts = seq_steps(comp, k)
	n = max(len(sts), 1)
	i0 = cstep(comp, n)
	label('STEPS · %d' % len(sts), x0, y, 18)
	y += 20
	play = c.get('i') if on and c.get('seq') == k and pat != 'random' else None
	bw = (w - 5 * 4) / 6
	rows_ = max(int((H - y - 4 * 32 - 14) // 28), 1)
	first = max(0, min(i0 // 6 - rows_ + 1, (n - 1) // 6 - rows_ + 1)) * 6     # la fila del paso elegido siempre a la vista
	for s in range(first, min(n, first + rows_ * 6)):
		x, yy = x0 + (s % 6) * (bw + 4), y + ((s - first) // 6) * 28
		empty = not (sts[s] if s < len(sts) else [])
		button(str(s + 1), x, yy, bw, 24, 'c_step', s, on=s == i0, dim=empty)
		if s == play:
			rect(x + 3, yy + 19, bw - 6, 3, CYAN)
	y += min(-(-(n - first) // 6), rows_) * 28 + 4
	button('+ Step', x0, y, h3, 24, 'c_addstep')
	button('Empty', x0 + h3 + 6, y, h3, 24, 'c_clear')
	button('Delete', x0 + 2 * (h3 + 6), y, h3, 24, 'c_delstep', dim=n <= 1)
	y += 30
	button('◀ Move', x0, y, h2, 24, 'c_left', dim=i0 <= 0)
	button('Move ▶', x0 + h2 + 6, y, h2, 24, 'c_right', dim=i0 >= n - 1)
	y += 30
	button('Step ▶', x0, y, h2, 24, 'c_go', dim=not on)
	button('Restart', x0 + h2 + 6, y, h2, 24, 'c_restart', dim=not on)
	y += 30
	adv = comp.par.Chaseadvance
	button(adv.menuLabels[adv.menuIndex], x0, y, h2, 24, 'c_adv')
	ev = comp.par.Chaseevery
	x = x0 + h2 + 6
	button('−', x, y, 22, 24, 'c_every', -1, dim=ev.menuIndex <= 0)
	label('%s beat' % ev.menuLabels[ev.menuIndex], x + 22, y, 24, h2 - 44)
	button('+', x + h2 - 22, y, 22, 24, 'c_every', 1, dim=ev.menuIndex >= len(ev.menuNames) - 1)
	e['hits'] = hits
	table(comp.op('side_spec'), txt)
	return np.array([[b[i] for b in boxes] for i in range(3)], dtype=np.float32)


# ---- lienzo en CHASE
def chase_canvas(comp):
	e, items, txt = ed(comp), [], []
	(W, H), (w, h) = space(comp, 'out'), cv(comp)
	vx, vy, z = view(comp)
	ALL, (ox, oy) = all_view(comp), off(comp)

	def V(p, o=None):
		o = o or (ox, oy)
		return (p[0] + o[0] - vx) * z + w / 2, (p[1] + o[1] - vy) * z + h / 2

	def line(a, b, col, al=1.0, t=1.0):
		items.append((a + b, col + (al,), (0.0, t, 0.0, 0.0)))

	def text(t, x, y, col=(0.02, 0.02, 0.02), al=0.75):
		m = tw(comp, t)
		items.append(((x - 5, y - 10, x + m + 5, y + 10), col + (al,), (3.0, 0.0, 0.0, 0.0)))
		txt.append((round(x), round(h - y - 5), t))

	sc0, ns = sel_screen(comp), nscreens(comp)
	frames = [(j, (x_, 0), z_) for j, (x_, z_) in enumerate(zip(*layout(comp)[:2]))] if ALL else [(sc0, (ox, oy), (W, H))]
	for j, o, (W_, H_) in frames:
		a, b, c_, d = V((0, 0), o), V((W_, 0), o), V((W_, H_), o), V((0, H_), o)
		for p, q in ((a, b), (b, c_), (c_, d), (d, a)):
			line(p, q, GREY, 0.7)
	k = cur_seq(comp)
	ks, sts = seq_steps(comp, k)
	pat = sqp(comp, k, 'pattern').eval()
	i0 = cstep(comp, max(len(sts), 1))
	cur = set(sts[i0]) if sts and pat != 'random' else set()
	where = {}
	for n_, s in enumerate(sts):
		for j in s:
			where.setdefault(j, []).append(n_ + 1)
	live = set(ch(comp)['lit']) if comp.par.Chase.eval() and ch(comp).get('seq') == k else set()
	marks = []
	for j in range(count(comp) - 1, -1, -1):
		g = get_geo(comp, j)
		sj = g.get('sc', 0)
		if sj >= ns or (not ALL and sj != sc0):
			continue
		if ALL:
			_SC.append(sj)
			try:
				o = [V(p, off(comp, sj)) for p in edge(comp, g, 'out')]
			finally:
				_SC.pop()
		else:
			o = [V(p) for p in edge(comp, g, 'out')]
		if g.get('k'):
			col, al, t = CYAN, 0.35, 1.0
		elif j in cur:
			col, al, t = FLU, 1.0, 3.0
		elif j in ks:
			col, al, t = WHITE, 0.8, 1.0
		else:
			col, al, t = GREY, 0.45, 1.0
		for i in range(len(o)):
			line(o[i], o[(i + 1) % len(o)], col, al, t)
		x, y, bw, bh = box(o)
		if g.get('k'):
			continue
		lb = '?' if pat == 'random' and j in ks else ' '.join(str(s) for s in where.get(j, [])[:8])
		if lb and bw > 24 and bh > 22:
			marks.append((lb, x - tw(comp, lb) / 2, y, j in cur))
		if j in live and bw > 16:
			items.append(((o[0][0] + 10, o[0][1] + 10, o[0][0] + 10, o[0][1] + 10), CYAN + (1.0,), (2.0, 5.0, 1.0, 0.0)))
	for lb, x, y, hot in marks:
		text(lb, x, y, FLU if hot else (0.02, 0.02, 0.02), 0.95 if hot else 0.75)
	name = sqp(comp, k, 'name').eval() or 'Sequence %d' % (k + 1)
	text('CHASE · %s · %s · step %d of %d   %d%%' % (name.upper(), CSHORT.get(pat, pat).upper(), i0 + 1, max(len(sts), 1),
															 round(z * 100)), 14, 20)
	if ALL:
		for j, o, (W_, H_) in frames:
			x_, y_ = V((0, 0), o)
			if y_ > 40:
				text('S%d · %s' % (j + 1, screen_name(comp, j)), x_, y_ - 16)
	hint = 'Click a slice: in or out of step %d · Left / Right: step · N: new step · Delete: empty it' % (i0 + 1)
	if pat != 'custom':
		hint += ' · A click turns this sequence into Custom Steps'
	text(hint, 14, h - 18)
	table(comp.op('canvas_spec'), txt, comp.op('ed_state')['k'].eval())
	s = state(comp)
	s['nitems'] = len(items)
	a = np.zeros((3, max(-(-len(items) // 1024), 1) * 1024, 4), dtype=np.float32)
	if items:
		a[:, :len(items)] = np.array([[i[j] for i in items] for j in range(3)])
	return a.reshape(3, -1, 1024, 4).transpose(1, 0, 2, 3).reshape(-1, 1024, 4)


# ---- enganches con la ventana (build2)
_side_b2, _canvas_b2, _press_b2, _key_b2, _tool_b2, _edtick_b2 = side_draw, canvas_draw, press, key, tool, ed_tick


def side_draw(comp):
	return chase_side(comp) if chase_mode(comp) else _side_b2(comp)


def canvas_draw(comp):
	return chase_canvas(comp) if chase_mode(comp) else _canvas_b2(comp)


def press(comp, btn, x, y):
	e = ed(comp)
	if not chase_mode(comp) or btn != 'l' or 'space' in e['held']:
		return _press_b2(comp, btn, x, y)
	e['drag'] = None
	j = chase_at(comp, to_space(comp, x, y))
	if j is not None:
		chase_click(comp, j)
	draw(comp)


def leave_chase(comp):
	e = ed(comp)
	if e.get('chase'):
		e['chase'] = False
		p = comp.op('editor/params').par.pagescope
		if p.eval() == 'Chase':
			p.val = e.get('scope_was') or 'Selected'


def tool(comp, a, arg=None):
	e = ed(comp)
	if a == 'chase':
		if not e.get('chase'):
			e['chase'], e['tab'], e['pts'], e['drag'] = True, 'out', set(), None
			p = comp.op('editor/params').par.pagescope
			e['scope_was'] = p.eval() if p.eval() != 'Chase' else e.get('scope_was')
			p.val = 'Chase'
	elif a.startswith('c_'):
		chase_tool(comp, a, arg)
	else:
		if a in ('in', 'out', 'points', 'transform', 'warp', 'shape', 'Addmask'):
			leave_chase(comp)
		return _tool_b2(comp, a, arg)
	e['dirty'] = True
	draw(comp)


def key(comp, name, on, sh, ct, al=False):
	e = ed(comp)
	if name == 'k' and on and not ct:
		return tool(comp, 'chase')
	if not chase_mode(comp):
		return _key_b2(comp, name, on, sh, ct, al)
	if name in ARROWS or name == 'space':            # los atajos de TD (frame adelante / atras, pausa) no paran el timeline
		if on:
			keep_time(comp)
			e['held'][name] = [0, 0.0]
			if name in ('left', 'right'):
				k, sts, i = edit_steps(comp)
				e['cstep'] = min(max(i + (1 if name == 'right' else -1), 0), len(sts) - 1)
				draw(comp)
		else:
			e['held'].pop(name, None)
		return
	if not on or ct:
		return
	if name in ('delete', 'backspace'):
		return tool(comp, 'c_clear')
	if name == 'n':
		return tool(comp, 'c_addstep')
	if name in ('i', 'o', 'f'):
		return tool(comp, {'i': 'in', 'o': 'out', 'f': 'fit'}[name])


def ed_tick(comp):
	e = ed(comp)
	if chase_mode(comp):                             # cada paso del Chase cambia el slice marcado en vivo y la tira
		c = ch(comp)
		k_ = (c.get('i'), tuple(c.get('lit', ())), bool(comp.par.Chase.eval()), cur_seq(comp))
		if e.get('ckey') != k_:
			e['ckey'], e['dirty'] = k_, True
	_edtick_b2(comp)
'''
u = comp.op('util')
t = u.text
i = t.find(MARK)
j = t.find('# ---- build', i + 10) if i >= 0 else -1
u.text = (t[:i] if i >= 0 else t).rstrip() + chr(10) * 3 + UTIL5.rstrip() + chr(10) + (chr(10) * 2 + t[j:] if j >= 0 else '')

# la tecla K abre CHASE: el Keyboard In de la ventana tiene que dejarla pasar
kb = comp.op('keys')
if kb is not None and getattr(kb.par, 'keys', None) is not None:
	ks = kb.par.keys.eval()
	if ks.strip() and 'k' not in ks.split():
		kb.par.keys = ks + ' k n'
if u.module.is_open(comp):
	u.module.ed(comp)['dirty'] = True
print('build5: hecho')
