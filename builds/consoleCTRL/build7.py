# consoleCTRL — build7: fila Audio Bands (1.2, fase 3): las bandas de audioCTRL en la consola
# Ejecutar DENTRO del COMP DESPUÉS de build1, build2, build3, build5 y build6 (Text DAT build7 → Run Script).
# Idempotente. Si se re-ejecuta build6 (corta el util en su marca), volver a ejecutar build7. Export: build4 al final.
#
#   Espectro de audioCTRL (su TOP viz, estirado a la fila), botones Band 1 / 2 / 3 con el rango de cada una
#   (el activo en color) y arrastrar sobre el espectro fija Low / High de la banda activa (eje logarítmico
#   Fmin..Fmax, como en el nodo). Target vacío = el primer audioCTRL. Los rangos entran en Remember Changes y en
#   Installation Values.

comp = me.parent()
assert 'bands' in comp.par.Ctl0type.menuNames, 'build7: volver a ejecutar build2, build3, build5 y build6'

UTIL6 = r'''BANDPARS = tuple('B%d%s' % (k, e) for k in (1, 2, 3) for e in ('lo', 'hi'))


def find_bands(comp, t=''):
	"""El audioCTRL: el Target, o el primero por su par Module (hermanos antes que el resto del proyecto)."""
	def ok(o):
		return o is not None and o.isCOMP and o.op('viz') is not None and getattr(o.par, 'Activeband', None) is not None
	if t:
		o = target_op(comp, t)
		return o if ok(o) else None
	def is_audio(o):
		p = getattr(o.par, 'Module', None)
		return p is not None and str(p.eval()).startswith('audioCTRL') and ok(o)
	for o in comp.parent().findChildren(type=COMP, depth=1):
		if is_audio(o):
			return o
	found = root.findChildren(type=COMP, key=is_audio)
	return found[0] if found else None


def hz_text(v):
	return '%d' % round(v) if v < 1000 else '%.1fk' % (v / 1000.0)


def band_text(r, k):
	o = r.parent(3).op(r.par.Mon.eval())
	if o is None:
		return str(k)
	lo = float(getattr(o.par, 'B%dlo' % k).eval())
	hi = float(getattr(o.par, 'B%dhi' % k).eval())
	return '%d  %s%s%s' % (k, hz_text(lo), chr(8211), hz_text(hi))


_build_display_b6 = build_display


def build_display(comp, ui_, name, t, d, G):
	if t != 'bands':
		return _build_display_b6(comp, ui_, name, t, d, G)
	mon = find_bands(comp, d['target'])
	if mon is None:
		return None
	S, RW, pad, fs, fsl = G['S'], G['RW'], G['pad'], G['fs'], G['fsl']
	label = d['label']
	iw = RW - 2 * pad
	ih = int(round(float(d['height'] or 0) * S or max(110 * S, iw * 0.3)))
	pb, bh, sg = int(round(10 * S)), int(round(30 * S)), max(1, int(round(3 * S)))
	lh = int(round(26 * S)) if label else 0
	iy = pb + bh + int(round(6 * S))
	h = iy + ih + lh + int(round(10 * S))
	r = G['mkrow'](name, h)
	pg = base_pars(r, t, d)
	p = pg.appendStr('Mon')[0]
	p.val = rel_path(comp, mon)
	p = pg.appendStr('Active')[0]
	setexpr(p, 'me.parent(3).op(%r).par.Activeband.eval()' % rel_path(comp, mon))
	if label:
		text(r, 'label', pad, h - lh - 4 * S, iw, lh, label, size=fs)
	img = box(r, 'img', pad, iy, iw, ih, (0, 0, 0))
	setexpr(img.par.top, 'me.parent(4).op(%r)' % (rel_path(comp, mon) + '/viz'))
	img.par.topfill = 'off'                              # estirado: la x del clic es la x del espectro
	sw = (iw - 2 * sg) / 3.0
	for i in range(3):
		k = i + 1
		cond = "me.parent(%%d).par.Active.eval() == '%d'" % k
		b = box(r, 'band%d' % k, pad + i * (sw + sg), pb, sw, bh, TRACK)
		rgb_expr(b, 'bgcolor', cond % 1, ACC, TRACK)
		tx = text(b, 'label', 4 * S, 0, sw - 8 * S, bh,
				  expr="me.parent(4).op('util').module.band_text(me.parent(2), %d)" % k, size=fsl, align='center')
		rgb_expr(tx, 'fontcolor', cond % 2, INK, TXT)
	return r


# ---- interacción
def band_row(o):
	r = row_of(o)
	k = getattr(r.par, 'Kind', None) if r is not None else None
	return r if k is not None and k.eval() == 'bands' else None


def band_hz(mon, r):
	img = r.op('img')
	x = r.panel.u.val * r.par.w.eval() - img.par.x.eval()
	u = max(0.0, min(1.0, x / max(1.0, img.par.w.eval())))
	fmin, fmax = float(mon.par.Fmin.eval()), float(mon.par.Fmax.eval())
	return fmin * (fmax / fmin) ** u


def band_apply(mon, a, b):
	k = int(mon.par.Activeband.eval())
	write(getattr(mon.par, 'B%dlo' % k), min(a, b))
	write(getattr(mon.par, 'B%dhi' % k), max(a, b))


def band_press(comp, r):
	s = state(comp)
	if s.get('press') == (r.path, absTime.frame):
		return
	s['press'] = (r.path, absTime.frame)
	s.pop('bandrag', None)
	mon = target_op(comp, r.par.Mon.eval())
	if mon is None:
		return
	img = r.op('img')
	y = r.panel.v.val * r.par.h.eval()
	if y >= img.par.y.eval():                            # el espectro: empieza un rango
		if y <= img.par.y.eval() + img.par.h.eval():
			hz = band_hz(mon, r)
			s['bandrag'] = (r.path, hz)
			band_apply(mon, hz, hz)
		return
	b = r.op('band1')
	if not b.par.y.eval() <= y <= b.par.y.eval() + b.par.h.eval():
		return
	x = (r.panel.u.val * r.par.w.eval() - img.par.x.eval()) / max(1.0, img.par.w.eval())
	if 0 <= x <= 1:
		write(mon.par.Activeband, str(min(3, int(x * 3) + 1)))


_on_press_b6 = on_press


def on_press(comp, o):
	r = band_row(o)
	if r is not None:
		band_press(comp, r)
		return
	_on_press_b6(comp, o)


_on_drag_b6 = on_drag


def on_drag(comp, o):
	r = band_row(o)
	if r is None:
		_on_drag_b6(comp, o)
		return
	d = state(comp).get('bandrag')
	mon = target_op(comp, r.par.Mon.eval())
	if d is not None and d[0] == r.path and mon is not None:
		band_apply(mon, d[1], band_hz(mon, r))


_on_release_b6 = on_release


def on_release(comp, o):
	if band_row(o) is not None:
		state(comp).pop('bandrag', None)
		return
	_on_release_b6(comp, o)


# ---- alta y persistencia
_add_item_b6 = add_item


def add_item(comp, t):
	if t != 'bands':
		_add_item_b6(comp, t)
		return
	before = k = nctl(comp)
	if k >= comp.seq.Ctl.numBlocks:
		comp.seq.Ctl.numBlocks = k + 1
	mon = find_bands(comp)
	d = dict(EMPTY)
	d.update(type='bands', label=ADD_LABEL['bands'], target=rel_path(comp, mon) if mon is not None else '')
	set_ctl(comp, k, d)
	status(comp, 'added: audio bands%s' % ('' if mon is not None else ' (no audioCTRL found)'))
	schedule(comp)
	place_new(comp, before)


_snapshot_b6 = snapshot


def snapshot(comp):
	"""Los controles y, con una fila Audio Bands, los rangos de las tres bandas."""
	out = _snapshot_b6(comp)
	have = {(e['target'], e['par']) for e in out}
	for k in range(nctl(comp)):
		d = get_ctl(comp, k)
		if d['type'] != 'bands':
			continue
		mon = find_bands(comp, d['target'])
		if mon is None:
			continue
		t = d['target'] or rel_path(comp, mon)
		for name in BANDPARS:
			if (t, name) not in have:
				have.add((t, name))
				out.append({'target': t, 'par': name, 'value': float(getattr(mon.par, name).eval())})
	return out
'''

MARK6 = '# ==== fase 6 (build7) ===='
util = comp.op('util')
src = util.text
assert '# ==== fase 5 (build6) ====' in src, 'build7: ejecutar build6 antes'
cut = src.find(MARK6)
if cut >= 0:
	src = src[:cut]
util.text = src.rstrip() + '\n\n\n' + MARK6 + '\n' + UTIL6

b = comp.op('build7')
if b is not None:
	b.nodeX, b.nodeY = -900, -450
comp.op('util').module.rebuild(comp)
print('build7: OK')
