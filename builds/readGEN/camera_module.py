# camera de readGEN (build4): recorre los destacados en el orden de la lista Terms (y, dentro de cada término, del texto).
# Cammode Tour: Next / Prev / Reset a mano o Auto a beat (reloj común). El viaje interpola zoom (en log) y centro (pan constante en
# pantalla) entre la vista actual y la del destacado; escribe Viewx / Viewy / Viewzoom, así que el render solo se mueve mientras viaja.
# Un destacado en varias líneas: se encuadra el conjunto si el zoom resultante llega a Min Zoom; si no, solo la primera parte.
import math

PULSES = ('Camnext', 'Camprev', 'Camreset')
CAMP = ('Cammode', 'Camminzoom', 'Cammaxzoom', 'Campad', 'Camtravel', 'Camease', 'Camauto', 'Camevery', 'Camloop',
		'Camnext', 'Camprev', 'Camreset')
CAM = {}                  # comp.path → {'idx', 't0', 'dur', 'a', 'b', 'on'}


def pv(comp, name, default):
	p = getattr(comp.par, name, None)
	if p is None:
		return default
	try:
		return p.eval()
	except Exception:
		return default


def st(comp):
	s = CAM.get(comp.path)
	if s is None:
		s = CAM[comp.path] = {'idx': -1, 't0': 0.0, 'dur': 1.0, 'a': (0.5, 0.5, 1.0), 'b': (0.5, 0.5, 1.0), 'on': False}
	return s


def set_ro(comp, name, val):
	p = getattr(comp.par, name, None)
	if p is not None:
		p.readOnly = False
		if p.eval() != val:
			p.val = val
		p.readOnly = True


def tour(comp):
	return pv(comp, 'Cammode', 'manual') == 'tour'


def hits(comp):
	"""Los destacados en el orden de visita: por término (el orden de la lista) y por aparición."""
	info = comp.op('util').module.LAST.get(comp.path)
	if not info:
		return [], None
	hs = sorted(info.get('hits', []), key=lambda h: (h['term'], h['occ']))
	return [h for h in hs if h.get('segs')], info


def view_of(comp, h, info):
	"""(x, y, zoom) de la vista que encuadra un destacado: x, y en fracción del lienzo."""
	W, H = comp.op('util').module.canvas(comp)
	f, cr = info['f'], info.get('capr', 0.72)
	pad = min(0.45, max(0.0, float(pv(comp, 'Campad', 0.15))))
	zmin = max(1.0, float(pv(comp, 'Camminzoom', 2.0)))
	zmax = max(zmin, float(pv(comp, 'Cammaxzoom', 6.0)))

	def fit(segs):
		x0 = min(s['x0'] for s in segs)
		x1 = max(s['x1'] for s in segs)
		y0 = min(s['base'] - 0.3 * f * s['sv'] for s in segs)
		y1 = max(s['base'] + (cr + 0.12) * f * s['sv'] for s in segs)
		z = (1.0 - 2.0 * pad) * min(W / max(x1 - x0, 1.0), H / max(y1 - y0, 1.0))
		return (x0 + x1) / 2.0, (y0 + y1) / 2.0, z

	cx, cy, z = fit(h['segs'])
	if z < zmin and len(h['segs']) > 1:          # el conjunto no llega a Min Zoom: la primera parte
		cx, cy, z = fit(h['segs'][:1])
	z = min(zmax, max(zmin, z))
	return cx / W, cy / H, z


def current(comp):
	return (float(pv(comp, 'Viewx', 0.5)), float(pv(comp, 'Viewy', 0.5)), float(pv(comp, 'Viewzoom', 1.0)))


def put(comp, v):
	for n, x in zip(('Viewx', 'Viewy', 'Viewzoom'), v):
		p = getattr(comp.par, n)
		if abs(p.eval() - x) > 1e-7:
			p.val = x


def ease(s, kind):
	s = min(1.0, max(0.0, s))
	if kind == 'linear':
		return s
	if kind == 'out':
		return 1.0 - (1.0 - s) ** 3
	return s * s * (3.0 - 2.0 * s)


def blend(a, b, s):
	"""Zoom en log; centro con pan constante en pantalla (1 / zoom lineal)."""
	z = math.exp(math.log(a[2]) + (math.log(b[2]) - math.log(a[2])) * s)
	if abs(a[2] - b[2]) > 1e-6:
		w = (1.0 / a[2] - 1.0 / z) / (1.0 / a[2] - 1.0 / b[2])
	else:
		w = s
	return (a[0] + (b[0] - a[0]) * w, a[1] + (b[1] - a[1]) * w, z)


def target(comp, idx):
	hs, info = hits(comp)
	if 0 <= idx < len(hs):
		return view_of(comp, hs[idx], info)
	return (0.5, 0.5, 1.0)


def go(comp, idx):
	"""Viaja al destacado idx (-1 = vista general)."""
	s = st(comp)
	hs, _ = hits(comp)
	idx = max(-1, min(idx, len(hs) - 1))
	s['idx'] = idx
	s['a'] = current(comp)
	s['b'] = target(comp, idx)
	s['dur'] = max(0.0, float(pv(comp, 'Camtravel', 1.2)))
	s['t0'] = absTime.seconds
	s['on'] = s['dur'] > 0.0
	if not s['on']:
		put(comp, s['b'])
	status(comp)
	comp.op('util').module.wake(comp, 6)


def fire(comp, what):
	if not tour(comp):
		return
	s = st(comp)
	hs, _ = hits(comp)
	n = len(hs)
	if what == 'reset' or n == 0:
		go(comp, -1)
		return
	i = s['idx']
	if what == 'next':
		if i + 1 < n:
			go(comp, i + 1)
		elif pv(comp, 'Camloop', True):
			go(comp, -1 if i >= 0 and pv(comp, 'Camoverview', False) else 0)
	elif what == 'prev':
		go(comp, i - 1 if i >= 0 else (n - 1 if pv(comp, 'Camloop', True) else -1))


def status(comp):
	hs, info = hits(comp)
	s = st(comp)
	if not tour(comp):
		msg = 'Manual'
	elif not hs:
		msg = 'No highlights to visit (write Terms)'
	elif s['idx'] < 0:
		msg = 'Overview · %d to visit' % len(hs)
	else:
		t = str(pv(comp, 'Terms', '')).split('|')
		term = t[hs[s['idx']]['term']].strip() if hs[s['idx']]['term'] < len(t) else ''
		msg = '%d / %d · %s%s' % (s['idx'] + 1, len(hs), term, ' · travelling' if s['on'] else '')
	set_ro(comp, 'Camstate', msg)
	u = comp.op('util').module
	u.setch(comp, 'camidx', s['idx'] + 1 if tour(comp) else 0)
	u.setch(comp, 'camcount', len(hs))
	u.setch(comp, 'camtravel', 1.0 if s['on'] else 0.0)


def refresh(comp):
	"""Tras una maqueta: los destacados pueden haberse movido; la vista sigue a su destacado."""
	if not tour(comp):
		return
	s = st(comp)
	hs, _ = hits(comp)
	if s['idx'] >= len(hs):
		s['idx'] = len(hs) - 1
	s['b'] = target(comp, s['idx'])
	if not s['on']:
		put(comp, s['b'])
	status(comp)


def on_param(comp, par):
	n = par.name
	if n in PULSES:
		fire(comp, {'Camnext': 'next', 'Camprev': 'prev', 'Camreset': 'reset'}[n])
		return
	if n == 'Cammode':
		s = st(comp)
		s['on'] = False
		if tour(comp):
			s['idx'] = -1
			put(comp, (0.5, 0.5, 1.0))
		comp.unstore('rg_ck')
		status(comp)
	elif n in ('Camauto', 'Camevery'):
		comp.unstore('rg_ck')
	elif n in ('Camminzoom', 'Cammaxzoom', 'Campad'):
		refresh(comp)
	comp.op('util').module.wake(comp, 6)


def active(comp):
	return bool(tour(comp) and st(comp)['on'])


def tick(comp):
	if not tour(comp):
		return
	s = st(comp)
	if pv(comp, 'Camauto', False):
		lc = comp.op('libclock')
		if lc is not None:
			ev = float(pv(comp, 'Camevery', '4'))
			k = int(math.floor(lc.module.beats() / ev))
			last = comp.fetch('rg_ck', None, search=False)
			comp.store('rg_ck', k)
			if last is not None and k != last:
				fire(comp, 'next')
	if s['on']:
		t = (absTime.seconds - s['t0']) / max(s['dur'], 1e-4)
		if t >= 1.0:
			s['on'] = False
			put(comp, s['b'])
			status(comp)
		else:
			put(comp, blend(s['a'], s['b'], ease(t, str(pv(comp, 'Camease', 'smooth')))))


def init(comp):
	CAM.pop(comp.path, None)
	comp.unstore('rg_ck')
	status(comp)
