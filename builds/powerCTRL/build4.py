# powerCTRL — build4: avisos de consumo (fase 3)
# Ejecutar DENTRO del COMP después de build1 → build2 (build2 corta el util en su marca y se lleva esta parte: tras
# re-ejecutar build1 o build2, re-ejecutar este). Idempotente. build3 (export) va siempre el último.
#
#   Coste por turnos: un frame se apunta UN módulo (totalCooks de sus OPs) y el siguiente se lee lo que gastó en ese
#   frame (CPU + GPU; In / Select solo CPU); luego el siguiente módulo. Por módulo, las muestras de los últimos ~3 s →
#   mediana (lo que gasta) y pico (el peor frame). Sustituye a la medida de build2 (todos los módulos en un frame cada
#   60: ~0,9 ms de golpe con 8 módulos): ~0,1 ms el peor frame, ~0,04 de media, más muestras y sin caer siempre en
#   el mismo frame de cada segundo.
#   Nivel por módulo con su mediana frente al presupuesto del frame (1000 / cookRate): 0 ok, 1 Warn, 2 Alert.
#   Tile: el coste en ámbar / rojo, ↑pico cuando pasa de Warn y una franja TOP con los 3 que más gastan.
#   out1 (con Warnings On): <módulo>_level por módulo y level (el máximo).
#   Cada 60 frames: guarda pw_cost, escribe Limits y out1 y redibuja el tile (solo si cambia algo).

comp = me.parent()

def setpar(o, name, val):
	p = getattr(o.par, name, None)
	if p is None:
		print('build4: AVISO, {} no tiene par {}'.format(o.path, name))
		return None
	try:
		p.val = val
	except Exception as e:
		print('build4: AVISO, {}.{} = {!r}: {}'.format(o.path, name, val, e))
	return p

# ---------------------------------------------------------------------------
# 1. Página Warnings
# ---------------------------------------------------------------------------
PAGE = 'Warnings'
saved = {}
for pg in comp.customPages:
	if pg.name == PAGE:
		for p in pg.pars:
			if p.readOnly or p.style in ('Pulse', 'Momentary', 'Header'):
				continue
			saved[p.name] = (p.mode, p.expr, p.val)
for pg in list(comp.customPages):
	if pg.name == PAGE:
		pg.destroy()

pg = comp.appendCustomPage(PAGE)
p = pg.appendToggle('Warnings', label='Warnings')[0]
p.default = p.val = True
for name, label, d in (('Warnlevel', 'Warn at (% of frame)', 15.0), ('Alertlevel', 'Alert at (% of frame)', 30.0)):
	p = pg.appendFloat(name, label=label)[0]
	p.default = p.val = d
	p.min = p.normMin = 1.0
	p.max = p.normMax = 100.0
	p.clampMin = p.clampMax = True
	try:
		p.enableExpr = 'me.par.Warnings'
	except Exception as e:
		print('build4: AVISO, enableExpr:', e)
p = pg.appendStr('Limits', label='Limits')[0]
p.default = p.val = ''
p.readOnly = True

for name, (mode, expr, val) in saved.items():
	p = getattr(comp.par, name, None)
	if p is None:
		continue
	try:
		if mode == ParMode.EXPRESSION:
			p.expr = expr
			p.mode = mode
		else:
			p.val = val
	except Exception as e:
		print('restore: AVISO', name, e)
order = ['Modules', 'Scenes', 'Control', 'Warnings', 'About']
try:
	comp.sortCustomPages(*[n for n in order if n in [x.name for x in comp.customPages]])
except Exception as e:
	print('build4: AVISO, no pude ordenar páginas:', e)
print('build4: parámetros OK')

# ---------------------------------------------------------------------------
# 2. util: coste por turnos, niveles, enganches del tile y out1 (se corta en la marca al re-ejecutar)
# ---------------------------------------------------------------------------
MARK = '# ---- build4: avisos ----'
UTIL4 = MARK + '''
WIN_S = 3.0                                      # ventana de muestras por módulo (mediana y pico)
REFRESH = 60                                     # cada cuántos frames: pw_cost, Limits, out1 y tile
OPS_TTL = 600                                    # frames que vale la lista de OPs de un módulo
UP = chr(8593)
WPARS = ('Warnings', 'Warnlevel', 'Alertlevel')


def budget():
	return 1000.0 / max(1.0, float(project.cookRate))


def limits(comp):
	# (warn, alert) en ms, o None con Warnings Off
	if not comp.par.Warnings.eval():
		return None
	b = budget()
	w = b * float(comp.par.Warnlevel.eval()) / 100.0
	return w, max(w, b * float(comp.par.Alertlevel.eval()) / 100.0)


def level_of(comp, ms, lim=None):
	if lim is None:
		lim = limits(comp)
	if lim is None or ms is None:
		return 0
	return 2 if ms >= lim[1] else (1 if ms >= lim[0] else 0)


def costs_of(comp):
	s = tstate(comp)
	if 'costs' not in s:
		s['costs'] = dict(comp.fetch('pw_cost', {}))
	return s['costs']


def now_cost(comp, path, how, awake):
	# (mediana, pico) del estado actual: despierto = full, en Bypass = byp, dormido = nada (no gasta)
	if not path:
		return None, None
	kind = 'full' if awake else ('byp' if how == 'bypass' else None)
	if kind is None:
		return None, None
	e = costs_of(comp).get(path, {})
	return e.get(kind), e.get(kind + '_pk', e.get(kind))


def cost_tick(comp, frame):
	s = tstate(comp)
	rr = s.setdefault('rr', {'i': 0, 'pend': None, 'ops': {}})
	costs = costs_of(comp)
	man = comp.fetch('pw_managed', {})
	live = []
	for k, path, how, awake, why in s.get('res', []):
		o = op(path) if path else None
		if o is not None and o.allowCooking:
			live.append(path)
	pend = rr['pend']
	if pend is not None:
		# frame de leer: lo que cocinó el módulo desde el frame en que se apuntó (un frame entero)
		if pend[4] != frame:
			path, kind, ops, gpu, counts, f0 = pend[0], pend[1], pend[2], pend[3], pend[5], pend[4]
			rr['pend'] = None
			o = op(path)
			now = 'byp' if man.get(path, {}).get('how') == 'bypass' else 'full'
			if o is not None and o.allowCooking and now == kind:     # si se durmió o cambió de modo, no vale
				try:
					ms = 0.0
					for x, g, c in zip(ops, gpu, counts):
						if x.totalCooks != c:
							ms += x.cpuCookTime + (x.gpuCookTime if g else 0.0)
					e = costs.setdefault(path, {})
					n = max(5, int(WIN_S * float(project.cookRate) / (2 * max(1, len(live)))))
					h = (list(e.get(kind + '_h', [])) + [ms])[-n:]
					e[kind + '_h'] = h
					if len(h) >= 3:
						e[kind] = sorted(h)[len(h) // 2]
						e[kind + '_pk'] = max(h)
				except Exception:
					rr['ops'].pop(path, None)            # un OP borrado entre los dos frames: lista nueva en su turno
	elif live:
		# frame de apuntar (se alterna con el de leer: la mitad de coste por frame)
		path = live[rr['i'] % len(live)]
		rr['i'] = (rr['i'] + 1) % len(live)
		c = rr['ops'].get(path)
		if c is None or frame - c[0] > OPS_TTL or frame < c[0]:
			ops = [x for x in op(path).findChildren() if not x.isCOMP]
			c = (frame, ops, [x.type not in NOGPU for x in ops])
			rr['ops'][path] = c
		kind = 'byp' if man.get(path, {}).get('how') == 'bypass' else 'full'
		try:
			rr['pend'] = (path, kind, c[1], c[2], frame, [x.totalCooks for x in c[1]])
		except Exception:
			rr['ops'].pop(path, None)
	if frame % REFRESH == 0:
		comp.store('pw_cost', dict(costs))
		refresh_warn(comp)


def refresh_warn(comp):
	lim = limits(comp)
	t = '' if lim is None else 'frame %.1f ms  %s  warn %.1f ms  %s  alert %.1f ms' % (
		budget(), chr(183), lim[0], chr(183), lim[1])
	p = comp.par.Limits
	if p.eval() != t:
		p.val = t
	s = tstate(comp)
	write_out(comp, [(k, op(path) if path else None, how, awake, why) for k, path, how, awake, why in s.get('res', [])])
	tile_draw(comp)


def write_out(comp, res):
	# build1 + niveles: scene, un canal por módulo (1 despierto / 0 en reposo) y, con Warnings, <módulo>_level y level
	chans = [('scene', float(cur_scene(comp)))]
	used = set(['scene'])
	lim = limits(comp)
	lv = []
	for k, o, how, awake, why in res:
		if o is None:
			continue
		nm = chan_name(o.name, used)
		chans.append((nm, 1.0 if awake else 0.0))
		if lim is not None:
			lv.append((nm + '_level', float(level_of(comp, now_cost(comp, o.path, how, awake)[0], lim))))
	if lim is not None:
		for n, v in lv:
			chans.append((chan_name(n, used), v))
		chans.append((chan_name('level', used), max([v for n, v in lv] + [0.0])))
	c = comp.op('state')
	if c.seq.const.numBlocks != len(chans):
		c.seq.const.numBlocks = len(chans)
	for i, (n, v) in enumerate(chans):
		pn, pv = getattr(c.par, 'const%dname' % i), getattr(c.par, 'const%dvalue' % i)
		if pn.eval() != n:
			pn.val = n
		if pv.eval() != v:
			pv.val = v


# ---- tile: tinta del coste, pico, franja TOP
INKS = (DIM, AMB, ERR)


def cost_ink(comp, path, how, awake):
	return INKS[level_of(comp, now_cost(comp, path, how, awake)[0])]


def row_extra(comp, path, how, awake, yc, ctext, label):
	if not awake:
		return
	lim = limits(comp)
	med, pk = now_cost(comp, path, how, awake)
	lv = level_of(comp, pk, lim)
	if lv == 0 or med is None or pk < med * 1.25 + 0.05:
		return
	label(TW - PAD - 10 - text_w(comp, ctext) - 12, yc, UP + '%.1f' % pk, INKS[lv], right=True)


def heaviest(comp, rows):
	items = []
	for k, path, how, awake, why in rows:
		med = now_cost(comp, path, how, awake)[0]
		if med is not None and med > 0.0:
			items.append((med, getattr(comp.par, 'Mod%dtarget' % k).eval()))
	items.sort(reverse=True)
	return items[:3]


def extra_h(comp, rows):
	return 30 if limits(comp) is not None and heaviest(comp, rows) else 0


def extra_draw(comp, rows, y0, rect, label):
	lim = limits(comp)
	yc = y0 + 15
	label(PAD + 10, yc, 'TOP', DIM)
	x = PAD + 10 + text_w(comp, 'TOP') + 16
	slot = (TW - PAD - 10 - x) / 3.0
	for med, name in heaviest(comp, rows):
		lv = level_of(comp, med, lim)
		v = '%.1f' % med
		nm = fit(comp, name, slot - text_w(comp, v) - 18)
		label(x, yc, nm, TXT if lv else DIM)
		label(x + text_w(comp, nm) + 6, yc, v, INKS[lv])
		x += slot


# ---- los pars de Warnings redibujan al momento
_on_change_b1 = on_change


def on_change(comp, par, prev):
	if par.name in WPARS:
		refresh_warn(comp)
		return
	_on_change_b1(comp, par, prev)
'''
u = comp.op('util')
txt = u.text
if MARK in txt:
	txt = txt[:txt.index(MARK)]
if '# ---- build2: tile ----' not in txt:
	print('build4: AVISO, falta la parte de build2 en util: ejecutar build2 antes')
u.text = txt.rstrip() + '\n\n' + UTIL4

b = comp.op('build4')
if b is not None:
	b.nodeX, b.nodeY = -900, -150

comp.clearScriptErrors(recurse=True)
m = u.module
m.apply(comp)                                    # apply → out1 y tile con los enganches nuevos
m.refresh_warn(comp)
print('build4: hecho')
