# layout: partición guillotina del lienzo en celdas (árbol de cortes) + animación.
# Nodo interno: {'axis': 0 vertical (corta en x) | 1 horizontal (corta en y),
#               'base', 'target', 'cur', 'vel': proporciones 0..1, 'a', 'b': hijos}.
# Hoja: {'leaf': i}.
# Estado en comp.storage: lg_tree, lg_sig, lg_beats, lg_breath, lg_bar, lg_struct,
#                         lg_media, lg_morph (0..1, 1 = sin morph).
# Audio: si el COMP tiene audiomod (builds/_shared/audiomod_module.py), el nivel, los golpes y los pars
# modulados salen de ahí (pv pasa por su val; los Level → X son slots de Modulate); sin audiomod, el
# audio propio de siempre (par Audio CHOP, Level → Amount / Coverage, Hit Level).
import math
import random

N_IN = 6
MAX_CELLS = 32
HEADER = ['x0', 'y0', 'x1', 'y1', 'media', 'rot', 'invert', 'solid', 'vis', 'c1', 'c2', 'c3']
# fila 2 de la textura: vis = opacidad de la celda (Coverage), c1..c3 libres


def am(comp):
	"""El módulo audiomod del COMP, o None (versiones con el audio propio)."""
	d = comp.op('audiomod')
	return d.module if d is not None else None


_MODS = {}                                   # pars que lleva algún slot, por COMP y frame


def modset(comp, a):
	"""Pars con un slot de Modulate activo (leído una vez por frame: val() de cada par costaba ~0,25 ms)."""
	f = absTime.frame
	hit = _MODS.get(comp.path)
	if hit is not None and hit[0] == f:
		return hit[1]
	k2p = a._keys(comp)[1]
	p = comp.par
	out = set()
	for i in range(1, a.SLOTS + 1):
		if p['M%dsrc' % i].eval() != 'off':
			n = k2p.get(p['M%dtarget' % i].eval())
			if n:
				out.add(n)
	_MODS[comp.path] = (f, out)
	return out


def pv(comp, name, default):
	"""Valor de un par que no todos los módulos tienen (liquidwarpFX no tiene Assign, Rotprob…).
	Con audiomod, por su val si un slot de Modulate lleva el par (el valor modulado)."""
	p = getattr(comp.par, name, None)
	if p is None:
		return default
	a = am(comp)
	if a is None or name not in modset(comp, a):
		return p.eval()
	return a.val(comp, name)


def connected(comp):
	out = []
	for k in range(N_IN):
		try:
			if comp.inputConnectors[k].connections:
				out.append(k)
		except Exception:
			pass
	return out


def size(comp):
	if comp.par.Outres.eval() == 'custom':
		return int(comp.par.Outsize1.eval()), int(comp.par.Outsize2.eval())
	win = op('/perform')
	c = win.par.winop.eval() if win is not None else None
	if c is not None and hasattr(c.par, 'w'):
		return int(c.par.w.eval()), int(c.par.h.eval())
	return 1280, 720


# ---------------------------------------------------------------------------
# Generación
# ---------------------------------------------------------------------------
def generate(n, unevenness, minsize, splitlong, seed, W, H):
	"""Árbol con hasta n hojas. minsize = fracción del lado corto del lienzo."""
	rng = random.Random(seed)
	minpx = minsize * min(W, H)
	nodes = [{'leaf': 0}]
	leaves = {0: (0.0, 0.0, 1.0, 1.0)}          # nodo -> rect normalizado
	nleaf = 1
	tries = 0
	while nleaf < n and tries < max(400, n * 12):       # cientos de celdas necesitan más intentos
		tries += 1
		ids = list(leaves)
		areas = [(leaves[i][2] - leaves[i][0]) * W * (leaves[i][3] - leaves[i][1]) * H for i in ids]
		nid = rng.choices(ids, weights=[a * a for a in areas])[0]   # las grandes, más papeletas
		x0, y0, x1, y1 = leaves[nid]
		wpx, hpx = (x1 - x0) * W, (y1 - y0) * H
		longer = 0 if wpx >= hpx else 1
		axis = longer if rng.random() < splitlong else 1 - longer
		span = wpx if axis == 0 else hpx
		if span < 2 * minpx:
			axis = 1 - axis
			span = wpx if axis == 0 else hpx
			if span < 2 * minpx:
				continue
		lo = minpx / span
		ratio = 0.5 + (rng.random() - 0.5) * unevenness
		ratio = min(max(ratio, lo), 1.0 - lo)
		ia, ib = len(nodes), len(nodes) + 1
		nodes.append({'leaf': 0})
		nodes.append({'leaf': 0})
		nodes[nid] = {'axis': axis, 'base': ratio, 'target': ratio, 'cur': ratio, 'vel': 0.0,
					  'a': ia, 'b': ib}
		del leaves[nid]
		if axis == 0:
			xm = x0 + (x1 - x0) * ratio
			leaves[ia], leaves[ib] = (x0, y0, xm, y1), (xm, y0, x1, y1)
		else:
			ym = y0 + (y1 - y0) * ratio
			leaves[ia], leaves[ib] = (x0, y0, x1, ym), (x0, ym, x1, y1)
		nleaf += 1
	order = []
	def walk(i):
		nd = nodes[i]
		if 'axis' in nd:
			walk(nd['a'])
			walk(nd['b'])
		else:
			nd['leaf'] = len(order)
			order.append(i)
	walk(0)
	return nodes


def required(nodes, minpx, i=0, memo=None):
	"""Ancho y alto mínimos (px) que necesita la rama i para que TODAS sus hojas midan
	al menos minpx. Corte vertical: anchos se suman, alto = el mayor; horizontal, al revés."""
	if memo is None:
		memo = {}
	nd = nodes[i]
	if 'axis' not in nd:
		memo[i] = (minpx, minpx)
		return memo
	required(nodes, minpx, nd['a'], memo)
	required(nodes, minpx, nd['b'], memo)
	wa, ha = memo[nd['a']]
	wb, hb = memo[nd['b']]
	memo[i] = (wa + wb, max(ha, hb)) if nd['axis'] == 0 else (max(wa, wb), ha + hb)
	return memo


def rects(nodes, W, H, minpx, i=0, r=(0.0, 0.0, 1.0, 1.0), out=None, req=None):
	"""Rectángulos de las hojas con las proporciones actuales ('cur'), en orden de 'leaf'.
	Recorta 'cur' y 'target' con lo que necesita cada rama (no solo los hijos directos),
	así ninguna celda baja del tamaño mínimo aunque los cortes se muevan mucho."""
	if out is None:
		out = {}
	if req is None:
		req = required(nodes, minpx)
	nd = nodes[i]
	x0, y0, x1, y1 = r
	if 'axis' not in nd:
		out[nd['leaf']] = r
		return out
	k = 0 if nd['axis'] == 0 else 1
	span = (x1 - x0) * W if k == 0 else (y1 - y0) * H
	need_a, need_b = req[nd['a']][k], req[nd['b']][k]
	if span <= 0:
		lo = hi = 0.5
	elif need_a + need_b >= span:                    # no cabe: reparto proporcional
		lo = hi = need_a / (need_a + need_b)
	else:
		lo, hi = need_a / span, 1.0 - need_b / span
	nd['cur'] = min(max(nd['cur'], lo), hi)
	nd['target'] = min(max(nd['target'], lo), hi)
	t = nd['cur']
	if nd['axis'] == 0:
		xm = x0 + (x1 - x0) * t
		rects(nodes, W, H, minpx, nd['a'], (x0, y0, xm, y1), out, req)
		rects(nodes, W, H, minpx, nd['b'], (xm, y0, x1, y1), out, req)
	else:
		ym = y0 + (y1 - y0) * t
		rects(nodes, W, H, minpx, nd['a'], (x0, y0, x1, ym), out, req)
		rects(nodes, W, H, minpx, nd['b'], (x0, ym, x1, y1), out, req)
	return out


def assign(ncell, conn, mode, seed):
	"""Medio por celda (índice de entrada 0..5, -1 = bloque liso si no hay entradas)."""
	if not conn:
		return [-1] * ncell
	rng = random.Random(seed * 7919 + 13)
	if mode == 'order':
		return [conn[i % len(conn)] for i in range(ncell)]
	if mode == 'random':
		return [rng.choice(conn) for _ in range(ncell)]
	out = []                                   # shuffle: todas las entradas salen antes de repetir
	while len(out) < ncell:
		bag = list(conn)
		rng.shuffle(bag)
		out += bag
	return out[:ncell]


def struct_seed(comp, struct):
	return int(comp.par.Seed.eval()) * 1009 + struct


def make_structure(comp, struct):
	p = comp.par
	W, H = size(comp)
	seed = struct_seed(comp, struct)
	# tope = el máximo del par Cells de cada módulo (32 en grid/type, más en liquidwarpFX)
	cap = int(p.Cells.max) if p.Cells.clampMax else MAX_CELLS
	nodes = generate(min(int(p.Cells.eval()), cap), p.Balance.eval(), p.Minsize.eval(),
					 p.Splitlong.eval(), seed, W, H)
	nleaf = sum(1 for nd in nodes if 'axis' not in nd)
	comp.store('lg_tree', nodes)
	comp.store('lg_media', assign(nleaf, connected(comp), pv(comp, 'Assign', 'order'), seed))
	# sorteos fijos por celda (giro, inversión, bloque liso, 2.º color, texto): se comparan en
	# cada frame con las probabilidades del panel → cambiar una probabilidad actúa al momento
	# (el 5.º, para liquidtypeGEN, sale de otra semilla: los 4 primeros no cambian)
	# (el 5.º, texto, y el 6.º, Coverage, salen de otras semillas: los 4 primeros no cambian)
	rng = random.Random(seed * 104729 + 7)
	rng5 = random.Random(seed * 7349 + 3)
	rng6 = random.Random(seed * 5501 + 11)
	comp.store('lg_rand', [(rng.random(), rng.random(), rng.random(), rng.random(), rng5.random(),
							rng6.random()) for _ in range(nleaf)])
	comp.store('lg_struct', struct)
	comp.unstore('lg_vis')                       # la estructura nueva nace con su opacidad, sin fundido
	comp.unstore('lg_covk')


# ---------------------------------------------------------------------------
# Tablas
# ---------------------------------------------------------------------------
def write(comp, table='table_cells'):
	nodes = comp.fetch('lg_tree', None, search=False)
	media = comp.fetch('lg_media', [], search=False)
	if nodes is None:
		return
	W, H = size(comp)
	rs = rects(nodes, W, H, comp.par.Minsize.eval() * min(W, H))
	t = comp.op(table)
	if t.numRows != len(rs) + 1 or t.numCols != len(HEADER):
		t.clear()
		t.appendRow(HEADER)
		for i in range(len(rs)):
			t.appendRow([0] * len(HEADER))
	rnd = comp.fetch('lg_rand', [], search=False)
	p = comp.par
	prot, pinv, psol = pv(comp, 'Rotprob', 0.0), pv(comp, 'Invertprob', 0.0), pv(comp, 'Solidprob', 0.0)
	psec = pv(comp, 'Secondprob', 0.0)
	rows = []
	for i in range(len(rs)):
		x0, y0, x1, y1 = rs[i]
		m = media[i] if i < len(media) else -1
		ur, ui, us, ub = (tuple(rnd[i]) + (1.0,))[:4] if i < len(rnd) else (1.0, 1.0, 1.0, 1.0)
		solid = us < psol
		# columna invert: imagen invertida (Invert Chance) o, en un bloque, 2.º color (Second Color Chance)
		inv = ub < psec if (m < 0 or solid) else ui < pinv
		rows.append([x0, y0, x1, y1, m, int(ur < prot), int(inv), int(solid), 1.0, 0, 0, 0])
	# enganches opcionales: 'typeset' (liquidtypeGEN) reparte frases en la columna media
	# (100 + j); 'cellfx' (liquidwarpFX) pone el efecto de cada celda en c1..c3
	for hook in ('typeset', 'cellfx'):
		hd = comp.op(hook)
		if hd is not None:
			hd.module.apply(comp, rows, rnd)
	vis = coverage(comp, rows, rnd, W, H)
	# fila entera de una vez y como texto: con valores que cambian, celda a celda cuesta ~18 ms
	# con 256 celdas y replaceRow ~1 ms
	for i, row in enumerate(rows):
		row[8] = vis[i]
		t.replaceRow(i + 1, ['%.6g' % v for v in row])


def base_rects(comp, W, H):
	"""Celdas con los cortes en su proporción BASE (sin respiración): para decisiones que no
	deben saltar mientras las paredes se mueven (orden de Coverage, variante de texto)."""
	nodes = comp.fetch('lg_tree', None, search=False)
	if nodes is None:
		return {}
	copy = [dict(nd) for nd in nodes]
	for nd in copy:
		if 'axis' in nd:
			nd['cur'] = nd['target'] = nd['base']
	return rects(copy, W, H, comp.par.Minsize.eval() * min(W, H))


def coverage(comp, rows, rnd, W, H):
	"""Opacidad por celda. Coverage (+ Level → Coverage × nivel de audio) = fracción visible; las
	celdas se ordenan (Random por su sorteo / Small First / Large First, por el área BASE) y las
	k primeras se ven (k = Coverage × nº redondeado, con histéresis: no parpadea si Coverage
	oscila en un límite). Nunca queda una celda a medias: cada una va de 1 a 0 (o al revés) a
	ritmo lineal (Fade s). Protect Text (liquidtypeGEN): las frases son las últimas en irse.
	Left / Right / Top / Bottom (gridGEN): barrido desde ese lado del lienzo."""
	p = comp.par
	n = len(rows)
	if getattr(p, 'Coverage', None) is None or n == 0:
		return [1.0] * n
	if am(comp) is not None:                     # audio por Modulate (slot sobre Coverage)
		cov = min(max(pv(comp, 'Coverage', 1.0), 0.0), 1.0)
	else:
		lvl = comp.fetch('lg_level', 0.0, search=False) if p.Audio.eval() else 0.0
		cov = min(max(p.Coverage.eval() + pv(comp, 'Levelcoverage', 0.0) * lvl, 0.0), 1.0)
	order = p.Coverageorder.eval()
	base = base_rects(comp, W, H) if order != 'random' else {}
	protect = getattr(p, 'Protecttext', None) is not None and p.Protecttext.eval()
	def key(i):
		r = rnd[i] if i < len(rnd) else ()
		u = r[5] if len(r) > 5 else 0.5
		if order == 'random':
			k = u
		else:
			x0, y0, x1, y1 = base.get(i, rows[i][:4])
			if order in ('left', 'right', 'top', 'bottom'):
				# barrido por el lienzo (gridGEN): visibles primero las de ese lado (centro de la celda)
				c = (x0 + x1) * 0.5 if order in ('left', 'right') else (y0 + y1) * 0.5
				k = c if order in ('left', 'top') else -c
			else:
				area = (x1 - x0) * (y1 - y0)
				k = -area if order == 'small' else area    # visibles primero: grandes / pequeñas
		return (0 if (protect and rows[i][4] >= 100) else 1, k)
	ranked = sorted(range(n), key=key)
	raw = cov * n
	k = comp.fetch('lg_covk', None, search=False)
	if k is None or k > n or abs(raw - k) > 0.6:     # histéresis de ±0,6 celdas
		k = int(round(raw))
		comp.store('lg_covk', k)
	target = [0.0] * n
	for rank, i in enumerate(ranked):
		target[i] = 1.0 if rank < k else 0.0
	cur = comp.fetch('lg_vis', None, search=False)
	if cur is None or len(cur) != n:
		cur = list(target)
	else:
		step = 1.0 / max(project.cookRate, 1.0) / max(pv(comp, 'Coveragefade', 0.3), 1e-3)
		cur = [c + max(min(tg - c, step), -step) for c, tg in zip(cur, target)]
	comp.store('lg_vis', cur)
	return cur


def next_structure(comp, morph=None):
	"""Cambio de estructura: layout y reparto de medios nuevos (corte o morph)."""
	if morph is None:
		morph = comp.par.Transition.eval() == 'morph'
	if morph:
		comp.op('table_prev').copy(comp.op('table_cells'))
		comp.store('lg_morph', 0.0)
	else:
		comp.store('lg_morph', 1.0)
	old = comp.fetch('lg_tree', None, search=False) or []
	vels = [abs(nd['vel']) for nd in old if 'axis' in nd]
	momentum = sum(vels) / len(vels) if vels else 0.0
	make_structure(comp, comp.fetch('lg_struct', 0, search=False) + 1)
	# la estructura nueva nace con los cortes en su base: sus objetivos se sortean YA (si
	# esperara a la siguiente respiración se quedaría quieta un Breathe entero) y hereda el
	# impulso de la anterior (velocidad media hacia su objetivo): sin él, el muelle arranca
	# desde cero y se ve un arranque lento tras cada cambio.
	if comp.par.Animate.eval():
		nodes = comp.fetch('lg_tree', None, search=False)
		# mismo pico de audio que la respiración que acaba de empezar (o lo que va sonando desde ella)
		new_targets(comp, nodes, comp.fetch('lg_breath', 0, search=False), consume=False)
		for nd in nodes:
			if 'axis' in nd:
				nd['vel'] = momentum * (1.0 if nd['target'] >= nd['base'] else -1.0)
	write(comp)


# ---------------------------------------------------------------------------
# Animación
# ---------------------------------------------------------------------------
def signature(comp):
	p = comp.par
	return (p.Cells.eval(), round(p.Balance.eval(), 4), round(p.Minsize.eval(), 4),
			round(p.Splitlong.eval(), 4), p.Seed.eval(), pv(comp, 'Assign', 'order'), size(comp),
			tuple(connected(comp)))


def bpm(comp):
	p = comp.par
	mode = p.Sync.eval()
	if mode == 'manual':
		return max(p.Bpm.eval(), 1.0)
	if mode == 'free':
		return 60.0                              # 1 "beat" = 1 segundo
	t = op('/local/time')
	try:
		return float(t.par.tempo.eval()) if t is not None else float(comp.time.tempo)
	except Exception:
		return 120.0


def audio_level(comp):
	"""Nivel 0..1. Level: canal del CHOP tal cual. Raw: null_audio (mono → filtro → RMS → gain).
	Auto: Raw si el CHOP es de audio (> 1 kHz), Level si no."""
	p = comp.par
	if not p.Audio.eval():
		return 0.0
	c = p.Audiochop.eval()
	if c is None or not c.numChans:
		return 0.0
	mode = p.Audioinput.eval()
	if mode == 'auto':
		mode = 'raw' if c.rate > 1000 else 'level'
	try:
		if mode == 'raw':
			n = comp.op('null_audio')
			return min(max(float(n[0].eval()), 0.0), 1.0) if n is not None and n.numChans else 0.0
		name = p.Audiochan.eval().strip()
		ch = c[name] if name else c[0]
		return float(ch.eval()) if ch is not None else 0.0
	except Exception:
		return 0.0


def hit(comp, nodes):
	"""Un golpe de audio: lg_hits + 1 (lo leen typeset / cellfx), Push y New Targets on Hit."""
	hits = comp.fetch('lg_hits', 0, search=False) + 1
	comp.store('lg_hits', hits)
	rng = random.Random(struct_seed(comp, comp.fetch('lg_struct', 0, search=False)) * 17 + hits)
	push = pv(comp, 'Push', 0.0) * 3.0          # gridmaskFX no tiene Push ni Hit Targets
	for nd in nodes:
		if 'axis' in nd:
			nd['vel'] += push * (1.0 if rng.random() < 0.5 else -1.0)
	if pv(comp, 'Hittargets', False):
		new_targets(comp, nodes, 1000000 + hits)


def audio_step(comp, nodes, level):
	"""Sin audiomod. Golpe = cruce de Hit Level hacia arriba (rearme por debajo del 80 %, mínimo 0,1 s)."""
	p = comp.par
	thr = p.Hitlevel.eval()
	armed = comp.fetch('lg_armed', True, search=False)
	now = absTime.frame / max(project.cookRate, 1.0)
	last = comp.fetch('lg_lasthit', -1.0, search=False)
	if last > now:                                # de otra sesión: el reloj vuelve a 0 al abrir
		last = -1.0
	if armed and level >= thr and now - last > 0.1:
		comp.store('lg_lasthit', now)
		comp.store('lg_armed', False)
		hit(comp, nodes)
	elif level < thr * 0.8:
		comp.store('lg_armed', True)


def hit_poll(comp, nodes, a):
	"""Con audiomod: los golpes los detecta audiomod (Hit Band, Hit Level); aquí se aplican los nuevos
	desde el frame anterior (como mucho 4 de una vez). Un contador que vuelve atrás (recarga) solo se
	resincroniza."""
	if not a.hits_live(comp):
		return
	h = a.hit_count(comp)
	seen = comp.fetch('lg_hitseen', None, search=False)
	comp.store('lg_hitseen', h)
	if seen is None or h <= seen:
		return
	for _ in range(min(h - seen, 4)):
		hit(comp, nodes)


def breath_amount(comp, consume=True):
	"""Amount de una respiración nueva. El audio SUMA movimiento: se usa el PICO desde la respiración
	anterior (no el valor del instante, que puede caer entre dos bombos) y se reinicia (consume) para el
	siguiente tramo; lg_lastpeak guarda el último usado: una estructura nueva lo reutiliza (consume=False;
	si no, su primer beat iría sin audio). Con audiomod: el pico del Amount modulado si lo lleva un slot
	con una banda de audio (Min = en silencio, Max = a tope); con otra fuente (LFO, Beat…), su valor ahora.
	Sin audiomod: Amount + Level → Amount × pico de nivel."""
	a = am(comp)
	if a is not None:
		v = pv(comp, 'Amount', 0.0)
		if 'Amount' not in modset(comp, a) or a.mod_src(comp, 'Amount') not in a.BANDS:
			return v
		pk = max(v, comp.fetch('lg_apeak', 0.0, search=False))
		if consume:
			comp.store('lg_apeak', 0.0)
			comp.store('lg_lastapeak', pk)
			return pk
		return max(pk, comp.fetch('lg_lastapeak', 0.0, search=False))
	peak = comp.fetch('lg_peak', 0.0, search=False)
	if consume:
		comp.store('lg_peak', 0.0)
		comp.store('lg_lastpeak', peak)
	else:
		peak = max(comp.fetch('lg_lastpeak', 0.0, search=False), peak)
	return comp.par.Amount.eval() + pv(comp, 'Levelamount', 0.0) * peak


def new_targets(comp, nodes, breath, consume=True):
	amount = breath_amount(comp, consume)
	rng = random.Random(struct_seed(comp, comp.fetch('lg_struct', 0, search=False)) * 31 + breath)
	for nd in nodes:
		if 'axis' in nd:
			nd['target'] = nd['base'] + (rng.random() - 0.5) * amount


def step_springs(comp, nodes, dt):
	# Muelle: omega fija el tiempo de llegada (Glide); zeta < 1 rebota (Elastic).
	glide = max(pv(comp, 'Glide', 0.25), 0.02)
	omega = 4.0 / glide
	zeta = max(1.0 - pv(comp, 'Elastic', 0.3), 0.1)
	sub = max(1, int(math.ceil(dt * omega / 0.5)))   # subpasos: estable con Glide corto
	h = dt / sub
	for nd in nodes:
		if 'axis' not in nd:
			continue
		for _ in range(sub):
			acc = omega * omega * (nd['target'] - nd['cur']) - 2.0 * zeta * omega * nd['vel']
			nd['vel'] += acc * h
			nd['cur'] += nd['vel'] * h


def tick(comp):
	"""Desde exec_layout cada frame."""
	sig = signature(comp)
	if comp.fetch('lg_sig', None, search=False) != sig or comp.fetch('lg_tree', None, search=False) is None:
		comp.store('lg_sig', sig)
		comp.store('lg_morph', 1.0)
		make_structure(comp, 0)
		comp.store('lg_breath', -1)
		comp.store('lg_bar', -1)
	nodes = comp.fetch('lg_tree', None, search=False)
	p = comp.par
	dt = 1.0 / max(project.cookRate, 1.0)

	if p.Animate.eval():
		# Sync = Timeline: el reloj común de la librería (libclock), alineado con los demás módulos
		lc = comp.op('libclock')
		if p.Sync.eval() == 'timeline' and lc is not None:
			beats = lc.module.beats()
		else:
			beats = comp.fetch('lg_beats', 0.0, search=False) + dt * bpm(comp) / 60.0
		comp.store('lg_beats', beats)
		every = max(float(p.Breathe.eval()), 0.0625)          # beats; admite ¼ y ½ (gridGEN: menú)
		breath = int(beats // every)
		if breath != comp.fetch('lg_breath', -1, search=False):
			comp.store('lg_breath', breath)
			new_targets(comp, nodes, breath)
		bars = max(float(p.Restructure.eval()), 0.0)          # compases; admite ¼ y ½ (gridGEN: menú)
		if bars > 0:
			bar = int(beats // (4 * bars))
			last = comp.fetch('lg_bar', -1, search=False)
			if last < 0:
				comp.store('lg_bar', bar)
			elif bar != last:
				comp.store('lg_bar', bar)
				next_structure(comp)
				nodes = comp.fetch('lg_tree', None, search=False)
		a = am(comp)
		if a is not None:
			comp.store('lg_level', a.level(comp))
			if 'Amount' in modset(comp, a) and a.mod_src(comp, 'Amount') in a.BANDS:   # pico del Amount modulado hasta la siguiente respiración
				comp.store('lg_apeak', max(comp.fetch('lg_apeak', 0.0, search=False), pv(comp, 'Amount', 0.0)))
			hit_poll(comp, nodes, a)
		else:
			level = audio_level(comp)
			comp.store('lg_level', level)
			comp.store('lg_peak', max(comp.fetch('lg_peak', 0.0, search=False), level))
			if p.Audio.eval():
				audio_step(comp, nodes, level)
		step_springs(comp, nodes, dt)
	else:
		for nd in nodes:
			if 'axis' in nd:
				nd['target'] = nd['cur'] = nd['base']
				nd['vel'] = 0.0

	m = comp.fetch('lg_morph', 1.0, search=False)
	if m < 1.0:
		m = min(1.0, m + dt / max(pv(comp, 'Morphtime', 0.4), 0.01))
		comp.store('lg_morph', m)
	write(comp)
	st = comp.op('table_state')
	if st is not None:
		if float(st['morph', 1]) != m:
			st['morph', 1] = m
		st['beats', 1] = round(comp.fetch('lg_beats', 0.0, search=False), 3)
		st['struct', 1] = comp.fetch('lg_struct', 0, search=False)
		st['bpm', 1] = round(bpm(comp), 2)
	if getattr(p, 'Audiolevel', None) is not None:
		lv = round(comp.fetch('lg_level', 0.0, search=False), 3)
		if p.Audiolevel.eval() != lv:
			p.Audiolevel.val = lv
		h = comp.fetch('lg_hits', 0, search=False)
		if p.Hits.eval() != h:
			p.Hits.val = h
