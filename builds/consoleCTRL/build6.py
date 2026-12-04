# consoleCTRL — build6: filas Performance (1.2, fase 2): datos de perfmonCTRL
# Ejecutar DENTRO del COMP DESPUÉS de build1, build2, build3 y build5 (Text DAT build6 → Run Script). Idempotente.
# Si se re-ejecuta build5 (corta el util en su marca), volver a ejecutar build6. Para exportar: build4 al final.
#
#   Una fila por métrica (FPS, CPU, GPU, RAM, VRAM, GPU Temp, Dropped): nombre, valor y barra en verde / ámbar / rojo
#   según los umbrales de perfmonCTRL. Target vacío = el primer perfmonCTRL (hermano antes que el resto).
#   Add Item → Performance (una) o Performance: FPS + CPU + GPU + RAM (cuatro de 1/4, en una línea).

comp = me.parent()
assert 'perfset' in comp.par.Add.menuNames, 'build6: volver a ejecutar build2, build3 y build5 (falta Performance)'

UTIL5 = r'''PERF = {                          # métrica: (canal de perfmonCTRL out1, nombre en la fila)
	'fps': ('fps', 'FPS'), 'cpu': ('cpu', 'CPU'), 'gpu': ('gpu', 'GPU'), 'ram': ('ram', 'RAM'),
	'vram': ('vram', 'VRAM'), 'temp': ('gpu_temp', 'GPU Temp'), 'dropped': ('dropped_10s', 'Dropped')}
LEVELS = ((0.35, 0.9, 0.45), (1.0, 0.7, 0.15), (1.0, 0.33, 0.28))       # verde, ámbar, rojo


def find_monitor(comp, t=''):
	"""El perfmonCTRL: el Target, o el primero por su par Module (hermanos antes que el resto del proyecto)."""
	if t:
		o = target_op(comp, t)
		return o if o is not None and o.isCOMP and o.op('out1') is not None else None
	def is_mon(o):
		p = getattr(o.par, 'Module', None)
		return p is not None and str(p.eval()).startswith('perfmonCTRL')
	for o in comp.parent().findChildren(type=COMP, depth=1):
		if is_mon(o):
			return o
	found = root.findChildren(type=COMP, key=is_mon)
	return found[0] if found else None


def perf_value(r):
	o = r.parent(3).op(r.par.Mon.eval())
	if o is None:
		return -1.0
	c = o.op('out1').chan(PERF[r.par.Metric.eval()][0])
	return float(c.eval()) if c is not None else -1.0


def perf_target(r):
	o = r.parent(3).op(r.par.Mon.eval())
	c = o.op('out1').chan('fps_target') if o is not None else None
	v = float(c.eval()) if c is not None else 0.0
	return v if v > 0 else 60.0


def perf_level(r):
	"""0 verde, 1 ámbar, 2 rojo, -1 sin dato; con los umbrales de la página Alerts de perfmonCTRL."""
	m, v = r.par.Metric.eval(), r.par.Value.eval()
	o = r.parent(3).op(r.par.Mon.eval())
	if v < 0 or o is None:
		return -1
	def th(name, d):
		p = getattr(o.par, name, None)
		return float(p.eval()) if p is not None else d
	if m == 'fps':
		pc = 100.0 * v / perf_target(r)
		return 2 if pc < th('Fpsalert', 80) else (1 if pc < th('Fpswarn', 95) else 0)
	if m == 'dropped':
		return 2 if v >= 10 else (1 if v >= 1 else 0)
	warn, alert = (th('Tempwarn', 80), th('Tempalert', 90)) if m == 'temp' else (th('Loadwarn', 75), th('Loadalert', 90))
	return 2 if v >= alert else (1 if v >= warn else 0)


def perf_norm(r):
	m, v = r.par.Metric.eval(), r.par.Value.eval()
	full = perf_target(r) if m == 'fps' else (30.0 if m == 'dropped' else 100.0)
	return max(0.0, min(1.0, v / full))


def perf_disp(r):
	m, v = r.par.Metric.eval(), r.par.Value.eval()
	if v < 0:
		return '-'
	n = '%d' % round(v)
	if m in ('fps', 'dropped'):
		return n
	return n + (chr(176) + 'C' if m == 'temp' else '%')


_build_display_b5 = build_display


def build_display(comp, ui_, name, t, d, G):
	if t != 'perf':
		return _build_display_b5(comp, ui_, name, t, d, G)
	mon = find_monitor(comp, d['target'])
	if mon is None:
		return None
	S, RW, fs = G['S'], G['RW'], G['fs']
	pad = int(min(G['pad'], RW * 0.08))                  # en 1/4 el margen normal se come la barra
	metric = d['metric'] if d['metric'] in PERF else 'fps'
	h = int(round(48 * S))
	r = G['mkrow'](name, h)
	pg = base_pars(r, t, d)
	for nm, val in (('Mon', rel_path(comp, mon)), ('Metric', metric)):
		p = pg.appendStr(nm)[0]
		p.val = val
	for nm, fn in (('Value', 'perf_value'), ('Level', 'perf_level'), ('Norm', 'perf_norm')):
		p = pg.appendFloat(nm)[0]
		setexpr(p, "me.parent(2).op('util').module.%s(me)" % fn)
	p = pg.appendStr('Disp')[0]
	setexpr(p, "me.parent(2).op('util').module.perf_disp(me)")
	ly = h - int(round(28 * S))
	tw = RW - 2 * pad
	text(r, 'label', pad, ly, tw * 0.55, 22 * S, d['label'] or PERF[metric][1], size=fs)
	val = text(r, 'value', pad + tw * 0.45, ly, tw * 0.55, 22 * S, expr='me.parent().par.Disp', size=fs, align='right')
	th = max(3, int(round(6 * S)))
	tr = box(r, 'track', pad, int(round(12 * S)), tw, th, TRACK)
	f = box(tr, 'fill', 0, 0, 1, th, ACC)
	setexpr(f.par.w, 'max(1, int(me.parent().par.w * me.parent(2).par.Norm))')
	for i, ch in enumerate('rgb'):
		ex = '%r[max(0, int(me.parent(%%d).par.Level))]' % (tuple(c[i] for c in LEVELS),)
		setexpr(getattr(f.par, 'bgcolor' + ch), ex % 2)
		setexpr(getattr(val.par, 'fontcolor' + ch), ex % 1)
	return r


def add_perf(comp, metric, size):
	before = k = nctl(comp)
	if k >= comp.seq.Ctl.numBlocks:
		comp.seq.Ctl.numBlocks = k + 1
	mon = find_monitor(comp)
	d = dict(EMPTY)
	d.update(type='perf', metric=metric, size=size, target=rel_path(comp, mon) if mon is not None else '')
	set_ctl(comp, k, d)
	status(comp, 'added: performance %s%s' % (PERF[metric][1], '' if mon is not None else ' (no perfmonCTRL found)'))
	schedule(comp)
	place_new(comp, before)


_add_item_b5 = add_item


def add_item(comp, t):
	if t == 'perf':
		add_perf(comp, 'fps', '1')
	elif t == 'perfset':
		for m in ('fps', 'cpu', 'gpu', 'ram'):
			add_perf(comp, m, '1/4')
	else:
		_add_item_b5(comp, t)


_item_name_b5 = item_name


def item_name(comp, k):
	d = get_ctl(comp, k)
	if d['type'] == 'perf' and not d['label']:
		return PERF.get(d['metric'], PERF['fps'])[1]
	return _item_name_b5(comp, k)
'''

MARK5 = '# ==== fase 5 (build6) ===='
util = comp.op('util')
src = util.text
assert '# ==== fase 4 (build5) ====' in src, 'build6: ejecutar build5 antes'
cut = src.find(MARK5)
if cut >= 0:
	src = src[:cut]
util.text = src.rstrip() + '\n\n\n' + MARK5 + '\n' + UTIL5

b = comp.op('build6')
if b is not None:
	b.nodeX, b.nodeY = -900, -300
comp.op('util').module.rebuild(comp)
print('build6: OK')
