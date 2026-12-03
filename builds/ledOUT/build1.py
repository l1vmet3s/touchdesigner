# ledOUT — build1: red, tiras, test y Override (fase 1)
# Ejecutar DENTRO del COMP (Text DAT build1 → Run Script). Idempotente; conserva los valores de los pars
# (también la lista de tiras).
#
#   exec (onStart / onCreate → init; onFrameStart → tick: layout si algo cambió, cook de pack, estado)
#   parexec (pars → dirty / Override / Identify)
#   pack (Script CHOP: patrones → Override → Master → Test → gamma → orden de color → un canal de 512 por universo)
#     → dmx_out (DMX Out, Packet per Channel; route = tabla channel / net / subnet / universe / netaddress)
#   tick (Constant: +1 por frame) → preview (Script TOP: una fila por tira) → null_preview → out1
#   state (Constant: send, universes, strips, override, fade, test) → null_state → out2
#   util (lógica)
#
# Medido (TD 2025.33230): el DMX Out solo envía cuando su entrada se procesa (pack se fuerza cada frame);
# la routing table necesita la columna `channel` (nombre del canal) y admite `netaddress` por fila.

comp = me.parent()
VERSION = '0.1.0'

def setpar(o, name, val):
	p = getattr(o.par, name, None)
	if p is None:
		print('build1: AVISO, {} no tiene par {}'.format(o.path, name))
		return None
	try:
		p.val = val
	except Exception as e:
		print('build1: AVISO, {}.{} = {!r}: {}'.format(o.path, name, val, e))
	return p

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

def textdat(name, x, y, txt, lang='python'):
	d = make(textDAT, name, x, y)
	d.text = txt
	setpar(d, 'language', lang)
	return d

def undock(o):
	for d in list(o.docked):
		d.destroy()

def num(pg, kind, name, label, default, lo, hi, clamp=(False, False), cmin=None, cmax=None):
	p = (pg.appendFloat if kind == 'f' else pg.appendInt)(name, label=label)[0]
	p.normMin, p.normMax = lo, hi
	p.clampMin, p.clampMax = clamp
	if clamp[0]:
		p.min = lo if cmin is None else cmin
	if clamp[1]:
		p.max = hi if cmax is None else cmax
	p.default = p.val = default
	return p

def menu(pg, name, label, names, labels, default):
	p = pg.appendMenu(name, label=label)[0]
	p.menuNames, p.menuLabels = names, labels
	p.default = p.val = default
	return p

def toggle(pg, name, label, default=False):
	p = pg.appendToggle(name, label=label)[0]
	p.default = p.val = default
	return p

def text(pg, name, label, default='', ro=False):
	p = pg.appendStr(name, label=label)[0]
	p.default = p.val = default
	p.readOnly = ro
	return p

def color(pg, name, label, default):
	t = pg.appendRGB(name, label=label)
	for p, v in zip(t, default):
		p.default = p.val = v
	return t

# ---------------------------------------------------------------------------
# 1. Parámetros
# ---------------------------------------------------------------------------
PAGES = ('Network', 'Strips', 'Output', 'Override', 'About')       # Pattern A–D son de build2 (aquí solo si faltan)
SF = ('name', 'enable', 'ip', 'universe', 'address', 'channels', 'order', 'pattern', 'offset', 'reverse',
	  'brightness', 'override')

saved = {}
for pg in comp.customPages:
	if pg.name in PAGES:
		for p in pg.pars:
			if p.readOnly or p.style in ('Pulse', 'Momentary', 'Sequence', 'Header') or p.sequenceBlock is not None:
				continue
			saved[p.name] = p.val
strips = []
seq = getattr(comp.seq, 'Strip', None)
if seq is not None:
	for k in range(seq.numBlocks):
		row = {}
		for f in SF:
			p = getattr(comp.par, 'Strip%d%s' % (k, f), None)
			if p is not None:
				row[f] = p.val
		strips.append(row)
for pg in list(comp.customPages):
	if pg.name in PAGES:
		pg.destroy()

ORDER = (['rgb', 'rbg', 'grb', 'gbr', 'brg', 'bgr', 'rgbw', 'grbw'],
		 ['RGB', 'RBG', 'GRB', 'GBR', 'BRG', 'BGR', 'RGBW', 'GRBW'])
PATT = (['a', 'b', 'c', 'd', 'off'], ['A', 'B', 'C', 'D', 'Off'])

pg = comp.appendCustomPage('Network')
toggle(pg, 'Send', 'Send', False)
menu(pg, 'Protocol', 'Protocol', ['artnet', 'sacn'], ['Art-Net', 'sACN'], 'artnet')
text(pg, 'Targetip', 'Target IP', '10.0.0.5')
p = pg.appendStrMenu('Interface', label='Interface (local IP)')[0]
p.default = p.val = ''
num(pg, 'i', 'Rate', 'Rate (packets/s)', 40, 1, 44, (True, True), cmin=1, cmax=60)
toggle(pg, 'Artsync', 'Send ArtSync', False)
p = num(pg, 'i', 'Priority', 'sACN Priority', 100, 0, 200, (True, True), cmin=0, cmax=200)
p.enableExpr = "me.par.Protocol == 'sacn'"
text(pg, 'Status', 'Status', 'Off', ro=True)

pg = comp.appendCustomPage('Strips')
pg.appendSequence('Strip', label='Strip')
pg.appendStr('Name', label='Name')
pg.appendToggle('Enable', label='Enable')
pg.appendStr('Ip', label='IP (empty = Target IP)')
pg.appendInt('Universe', label='Universe')
pg.appendInt('Address', label='Address')
pg.appendInt('Channels', label='Channels')
pg.appendMenu('Order', label='Color Order')
pg.appendMenu('Pattern', label='Pattern')
pg.appendFloat('Offset', label='Offset')
pg.appendToggle('Reverse', label='Reverse')
pg.appendFloat('Brightness', label='Brightness')
pg.appendToggle('Override', label='Override')
pg.appendPulse('Identify', label='Identify')
comp.seq.Strip.blockSize = 13

def strip_defaults(k):
	g = lambda f: getattr(comp.par, 'Strip%d%s' % (k, f))
	g('name').default = ''
	g('enable').default = True
	g('ip').default = ''
	p = g('universe'); p.normMin, p.normMax, p.clampMin, p.min = 0, 15, True, 0; p.default = 0
	p = g('address'); p.normMin, p.normMax, p.clampMin, p.clampMax, p.min, p.max = 1, 512, True, True, 1, 512; p.default = 1
	p = g('channels'); p.normMin, p.normMax, p.clampMin, p.min = 0, 510, True, 0; p.default = 180
	p = g('order'); p.menuNames, p.menuLabels = ORDER; p.default = 'rgb'
	p = g('pattern'); p.menuNames, p.menuLabels = PATT; p.default = 'a'
	p = g('offset'); p.normMin, p.normMax = 0, 1; p.default = 0
	g('reverse').default = False
	p = g('brightness'); p.normMin, p.normMax, p.clampMin, p.min = 0, 1, True, 0; p.default = 1
	g('override').default = True

strip_defaults(0)
rows = strips if strips else [{}]
comp.seq.Strip.numBlocks = len(rows)
for k, row in enumerate(rows):
	strip_defaults(k)
	for f in SF:
		p = getattr(comp.par, 'Strip%d%s' % (k, f))
		v = row.get(f, p.default)
		try:
			if p.isMenu and str(v) not in p.menuNames:
				v = p.default
			p.val = v
		except Exception as e:
			print('build1: AVISO, Strip%d%s = %r: %s' % (k, f, v, e))
if not strips:
	comp.par.Strip0name = 'Strip 1'

pg = comp.appendCustomPage('Output')
num(pg, 'f', 'Master', 'Master', 1.0, 0, 1, (True, True))
toggle(pg, 'Blackout', 'Blackout', False)
num(pg, 'f', 'Gamma', 'Gamma', 2.2, 1, 3, (True, False), cmin=0.1)
num(pg, 'f', 'Maxlevel', 'Max Level', 1.0, 0, 1, (True, True))
menu(pg, 'Test', 'Test', ['off', 'white', 'red', 'green', 'blue', 'walk', 'ends'],
	 ['Off', 'All White', 'Red', 'Green', 'Blue', 'Walk', 'Ends (start green, end red)'], 'off')
num(pg, 'f', 'Testlevel', 'Test Level', 0.5, 0, 1, (True, True))
p = num(pg, 'f', 'Walkspeed', 'Walk Speed (px/s)', 10, 1, 60, (True, False), cmin=0.1)
p.enableExpr = "me.par.Test == 'walk'"

pg = comp.appendCustomPage('Override')
menu(pg, 'Ovmode', 'Mode', ['off', 'color', 'house'], ['Off (patterns)', 'Color', 'House Lights'], 'off')
pg.appendPulse('Ovgocolor', label='Go Color')
pg.appendPulse('Ovgohouse', label='Go House Lights')
pg.appendPulse('Ovrelease', label='Release')
color(pg, 'Ovcolor', 'Color', (1.0, 0.0, 0.0))
num(pg, 'f', 'Ovcolorfade', 'Color Fade (s)', 2.0, 0, 10, (True, False))
color(pg, 'Ovhouse', 'House Color', (1.0, 1.0, 1.0))
num(pg, 'f', 'Ovhousefade', 'House Fade (s)', 20.0, 0, 60, (True, False))
num(pg, 'f', 'Ovreleasefade', 'Release Fade (s)', 2.0, 0, 10, (True, False))
toggle(pg, 'Ovhousemaster', 'House Ignores Master', True)
text(pg, 'Ovstate', 'State', 'Off', ro=True)

PCOL = {'A': (0.0, 0.35, 1.0), 'B': (1.0, 0.0, 0.45), 'C': (0.0, 1.0, 0.5), 'D': (1.0, 0.55, 0.0)}
for L in 'ABCD':
	if getattr(comp.par, L + 'color1r', None) is None:
		pg = comp.appendCustomPage('Pattern ' + L)
		color(pg, L + 'color1', 'Color 1', PCOL[L])

pg = comp.appendCustomPage('About')
for name, label, val in (('Version', 'Version', VERSION),
						 ('Module', 'Module', 'ledOUT · Módulo 52 · OUT'),
						 ('Docs', 'Docs', 'docs/modulos/ledOUT_documentacion.md')):
	text(pg, name, label, val, ro=True)

for name, val in saved.items():
	p = getattr(comp.par, name, None)
	if p is None:
		continue
	try:
		if p.isMenu and p.style == 'Menu' and str(val) not in p.menuNames:
			print('restore: %s=%r ya no es válido, queda %r' % (name, val, p.val))
			continue
		p.val = val
	except Exception as e:
		print('restore: AVISO', name, e)
print('build1: parámetros OK (%d tiras)' % comp.seq.Strip.numBlocks)

# ---------------------------------------------------------------------------
# 2. Lógica (util). Sin comillas triples ni barras invertidas dentro.
# ---------------------------------------------------------------------------
UTIL = '''# ledOUT util — fase 1: red, tiras, test y Override
import time
import numpy as np

STATE = {}
ORDERS = {'rgb': (0, 1, 2), 'rbg': (0, 2, 1), 'grb': (1, 0, 2), 'gbr': (1, 2, 0),
		  'brg': (2, 0, 1), 'bgr': (2, 1, 0), 'rgbw': (0, 1, 2, 3), 'grbw': (1, 0, 2, 3)}
SF = ('name', 'enable', 'ip', 'universe', 'address', 'channels', 'order', 'pattern', 'offset', 'reverse',
	  'brightness', 'override')
NETPARS = ('Send', 'Protocol', 'Targetip', 'Interface', 'Rate', 'Artsync', 'Priority')
IDENT_S = 2.0
MAXW = 1280


def st(comp):
	s = STATE.get(comp.path)
	if s is None:
		s = {'ov0': [0.0] * 5, 'ov1': [0.0] * 5, 't0': 0.0, 'dur': 0.0, 'target': 'off', 'ident': {},
			 'dirty': True, 'key': None, 'strips': [], 'unis': [], 'warn': [], 'frame': [], 'n': 0,
			 'init': False}
		STATE[comp.path] = s
	return s


def now():
	return time.perf_counter()


def P(comp, name):
	return getattr(comp.par, name).eval()


def rgb(comp, name):
	return [float(P(comp, name + c)) for c in 'rgb']


def _ro(p, v):
	if p.eval() != v:
		p.readOnly = False
		p.val = v
		p.readOnly = True


# ---- tiras ----
def read_strip(comp, k):
	g = lambda f: getattr(comp.par, 'Strip%d%s' % (k, f)).eval()
	order = g('order')
	cpp = len(ORDERS.get(order, (0, 1, 2)))
	ch = max(int(g('channels')), 0)
	return {'k': k, 'name': g('name').strip() or ('Strip %d' % (k + 1)), 'enable': bool(g('enable')),
			'ip': g('ip').strip(), 'uni': int(g('universe')), 'addr': int(g('address')), 'ch': ch,
			'order': order, 'cpp': cpp, 'npix': ch // cpp, 'pattern': g('pattern'),
			'offset': float(g('offset')), 'reverse': bool(g('reverse')), 'bright': float(g('brightness')),
			'override': bool(g('override')), 'segs': []}


def make_key(comp):
	return tuple(p.eval() for p in comp.pars('Strip*')) + tuple(P(comp, n) for n in NETPARS)


def valid_ip(ip):
	parts = ip.split('.')
	if len(parts) != 4:
		return False
	try:
		return all(0 <= int(x) <= 255 for x in parts)
	except ValueError:
		return False


def layout(comp):
	# reparte cada tira en universos: un píxel nunca se parte entre dos (170 RGB por universo)
	s = st(comp)
	proto = P(comp, 'Protocol')
	target = P(comp, 'Targetip').strip()
	strips = [read_strip(comp, k) for k in range(comp.seq.Strip.numBlocks)]
	warn = []
	if not valid_ip(target):
		warn.append('bad Target IP')
	keys = set()
	for sp in strips:
		if not sp['enable'] or sp['npix'] <= 0:
			continue
		ip = sp['ip'] or target
		if sp['ip'] and not valid_ip(sp['ip']):
			warn.append('bad IP in ' + sp['name'])
		if proto == 'sacn' and sp['uni'] < 1:
			warn.append('sACN universes start at 1 (' + sp['name'] + ')')
		uni, slot, left, pix = sp['uni'], sp['addr'] - 1, sp['npix'], 0
		while left > 0:
			fit = (512 - slot) // sp['cpp']
			if fit <= 0:
				uni, slot = uni + 1, 0
				continue
			n = min(fit, left)
			sp['segs'].append(((ip, uni), slot, pix, n))
			keys.add((ip, uni))
			left, pix, uni, slot = left - n, pix + n, uni + 1, 0
		if len(sp['segs']) > 1:
			warn.append('%s spans %d universes' % (sp['name'], len(sp['segs'])))
	unis = sorted(keys, key=lambda kk: (kk[1], kk[0]))
	idx = {kk: i for i, kk in enumerate(unis)}
	count = np.zeros((len(unis), 512), dtype=np.int32)
	for sp in strips:
		sp['segs'] = [(idx[kk], slot, pix, n) for (kk, slot, pix, n) in sp['segs']]
		for (ui, slot, pix, n) in sp['segs']:
			count[ui, slot:slot + n * sp['cpp']] += 1
	for ui in range(len(unis)):
		if count[ui].max() > 1:
			warn.append('channels overlap in universe %d' % unis[ui][1])
	s['strips'], s['unis'], s['warn'] = strips, unis, warn
	apply_dmx(comp)


def apply_dmx(comp):
	s = st(comp)
	d = comp.op('dmx_out')
	proto = P(comp, 'Protocol')
	rows = [['channel', 'net', 'subnet', 'universe', 'netaddress']]
	for i, (ip, uni) in enumerate(s['unis']):
		if proto == 'artnet':
			rows.append(['u%d' % i, str((uni >> 8) & 127), str((uni >> 4) & 15), str(uni & 15), ip])
		else:
			rows.append(['u%d' % i, '0', '0', str(uni), ip])
	rt = comp.op('route')
	if [[c.val for c in r] for r in rt.rows()] != rows:
		rt.clear()
		for r in rows:
			rt.appendRow(r)
	la = P(comp, 'Interface').strip()
	want = {'interface': proto, 'rate': int(P(comp, 'Rate')), 'localaddress': la,
			'sendartsync': bool(P(comp, 'Artsync')) and proto == 'artnet', 'priority': int(P(comp, 'Priority')),
			'multicast': False, 'source': 'TD ' + comp.name}
	for name, v in want.items():
		p = getattr(d.par, name, None)
		if p is not None and p.eval() != v:
			p.val = v
	act = bool(P(comp, 'Send')) and len(s['unis']) > 0
	if d.par.active.eval() != act:
		d.par.active = act


# ---- Override: estado (q r g b premultiplicado por w, w = peso del color, b = cuánto ignora el Master) ----
def ov_now(comp):
	s = st(comp)
	k = 1.0 if s['dur'] <= 0 else min(max((now() - s['t0']) / s['dur'], 0.0), 1.0)
	a, b = s['ov0'], s['ov1']
	return [a[i] + (b[i] - a[i]) * k for i in range(5)], k


def target_vec(comp, mode):
	if mode == 'color':
		return rgb(comp, 'Ovcolor') + [1.0, 0.0]
	if mode == 'house':
		return rgb(comp, 'Ovhouse') + [1.0, 1.0 if P(comp, 'Ovhousemaster') else 0.0]
	return [0.0, 0.0, 0.0, 0.0, 0.0]


def go(comp, mode, instant=False):
	# funde desde lo que se ve ahora (también a medio fundido) hacia el modo nuevo
	s = st(comp)
	cur, k = ov_now(comp)
	durpar = {'color': 'Ovcolorfade', 'house': 'Ovhousefade'}.get(mode, 'Ovreleasefade')
	s['ov0'] = cur
	s['ov1'] = target_vec(comp, mode)
	s['t0'] = now()
	s['dur'] = 0.0 if instant else max(float(P(comp, durpar)), 0.0)
	s['target'] = mode
	if P(comp, 'Ovmode') != mode:
		comp.par.Ovmode = mode


def retarget(comp):
	s = st(comp)
	s['ov1'] = target_vec(comp, s['target'])


# ---- imagen ----
def pattern_rows(comp, strips, t):
	# fase 1: cada patrón es un color liso (la fase 2 redefine esta función)
	cols = {L: np.array(rgb(comp, L.upper() + 'color1'), dtype=np.float32) for L in 'abcd'}
	out = []
	for sp in strips:
		a = np.zeros((max(sp['npix'], 0), 3), dtype=np.float32)
		c = cols.get(sp['pattern'])
		if c is not None:
			a[:] = c
		out.append(a)
	return out


def render(comp):
	# lista de (píxeles, 3) por tira, en luz lineal 0-1; raw = test (sin gamma)
	s = st(comp)
	t = now()
	strips = s['strips']
	rows = pattern_rows(comp, strips, t)
	ov, k = ov_now(comp)
	q = np.array(ov[:3], dtype=np.float32)
	w, b = ov[3], ov[4]
	m = float(P(comp, 'Master')) * (0.0 if P(comp, 'Blackout') else 1.0)
	for i, sp in enumerate(strips):
		a = rows[i] * sp['bright']
		if sp['reverse']:
			a = a[::-1]
		if sp['override']:
			a = (a * (1.0 - w) + q) * (m * (1.0 - b) + b)
		else:
			a = a * m
		rows[i] = a
	s['ident'] = {kk: v for kk, v in s['ident'].items() if v > t}
	test = P(comp, 'Test')
	lvl = float(P(comp, 'Testlevel'))
	raw = False
	if s['ident']:
		on = lvl if (t * 4.0) % 1.0 < 0.5 else 0.0
		for i, sp in enumerate(strips):
			rows[i] = np.full_like(rows[i], on if sp['k'] in s['ident'] else 0.0)
		raw = True
	elif test != 'off':
		raw = True
		for i, sp in enumerate(strips):
			a = np.zeros_like(rows[i])
			n = len(a)
			if n:
				if test == 'white':
					a[:] = lvl
				elif test in ('red', 'green', 'blue'):
					a[:, ('red', 'green', 'blue').index(test)] = lvl
				elif test == 'walk':
					a[int(t * float(P(comp, 'Walkspeed'))) % n] = lvl
				elif test == 'ends':
					a[0] = (0.0, lvl, 0.0)
					a[-1] = (lvl, 0.0, 0.0)
			rows[i] = a
	return rows, raw


def to_bytes(comp, rows, raw):
	# luz 0-1 → bytes DMX con gamma, Max Level y el orden de color de cada tira: (universos, 512)
	s = st(comp)
	bufs = np.zeros((len(s['unis']), 512), dtype=np.float32)
	gamma = max(float(P(comp, 'Gamma')), 0.1)
	ml = float(P(comp, 'Maxlevel'))
	for i, sp in enumerate(s['strips']):
		if not sp['segs']:
			continue
		a = np.clip(rows[i], 0.0, 1.0)
		if not raw:
			a = np.power(a, gamma) * ml
		order = ORDERS.get(sp['order'], (0, 1, 2))
		if len(order) == 4:
			wv = a.min(axis=1, keepdims=True)
			a = np.concatenate([a - wv, wv], axis=1)
		o = np.round(a[:, list(order)] * 255.0)
		for (ui, slot, pix, n) in sp['segs']:
			bufs[ui, slot:slot + n * sp['cpp']] = o[pix:pix + n].reshape(-1)
	return bufs


def cook_pack(comp, sop):
	s = st(comp)
	sop.clear()
	sop.isTimeSlice = False
	sop.numSamples = 512
	rows, raw = render(comp)
	s['frame'] = rows
	bufs = to_bytes(comp, rows, raw)
	s['bytes'] = bufs
	for i in range(len(s['unis'])):
		sop.appendChan('u%d' % i).copyNumpyArray(bufs[i])


def cook_preview(comp, sop):
	# una fila por tira (la 1 arriba), un píxel por LED; lo que no existe, transparente
	s = st(comp)
	rows = s.get('frame') or []
	h = max(len(rows), 1)
	w = max([len(r) for r in rows] + [1])
	w = min(w, MAXW)
	img = np.zeros((h, w, 4), dtype=np.float32)
	for i, r in enumerate(rows):
		n = min(len(r), w)
		y = h - 1 - i
		img[y, :n, :3] = np.clip(r[:n], 0.0, 1.0)
		img[y, :n, 3] = 1.0
	sop.copyNumpyArray(img)


# ---- ciclo ----
def init(comp):
	s = st(comp)
	s['init'] = True
	s['dirty'] = True
	go(comp, P(comp, 'Ovmode'), instant=True)


def on_par(comp, par):
	s = st(comp)
	n = par.name
	if n.startswith('Strip') or n in NETPARS:
		s['dirty'] = True
	elif n.startswith('Ovcolor') and n != 'Ovcolorfade' and s['target'] == 'color':
		retarget(comp)
	elif (n.startswith('Ovhouse') and n != 'Ovhousefade') and s['target'] == 'house':
		retarget(comp)


def on_pulse(comp, par):
	s = st(comp)
	n = par.name
	if n == 'Ovgocolor':
		go(comp, 'color')
	elif n == 'Ovgohouse':
		go(comp, 'house')
	elif n == 'Ovrelease':
		go(comp, 'off')
	elif par.sequenceBlock is not None and n.endswith('identify'):
		s['ident'][par.sequenceBlock.index] = now() + IDENT_S


def status_text(comp):
	s = st(comp)
	ns = len([sp for sp in s['strips'] if sp['segs']])
	nu = len(s['unis'])
	head = 'Sending' if (P(comp, 'Send') and nu) else 'Off'
	proto = 'Art-Net' if P(comp, 'Protocol') == 'artnet' else 'sACN'
	ips = sorted(set(ip for ip, u in s['unis']))
	txt = '%s ' % head + chr(183) + ' %s to %s ' % (proto, ', '.join(ips) or '-') + chr(183)
	txt += ' %d strip%s ' % (ns, '' if ns == 1 else 's') + chr(183)
	txt += ' %d universe%s ' % (nu, '' if nu == 1 else 's') + chr(183) + ' %d Hz' % int(P(comp, 'Rate'))
	if s['warn']:
		txt += ' ' + chr(183) + ' ! ' + '; '.join(s['warn'])
	return txt


def pre_pack(comp):
	# fase 1: nada (la fase 2 la redefine: reloj común y audio antes de calcular)
	return


def tick(comp):
	s = st(comp)
	if not s['init']:
		init(comp)
	s['n'] += 1
	mode = P(comp, 'Ovmode')
	if mode != s['target']:
		go(comp, mode)
	if s['n'] % 30 == 0 and make_key(comp) != s['key']:
		s['dirty'] = True
	nb = comp.seq.Strip.numBlocks                # añadir / quitar tiras no avisa al Parameter Execute
	if nb != s.get('nb'):
		s['nb'] = nb
		s['dirty'] = True
	if s['dirty']:
		s['dirty'] = False
		s['key'] = make_key(comp)
		layout(comp)
	# se calcula y se envía a Rate paquetes/s (a 60 fps y 40 Hz, 2 de cada 3 frames): el DMX Out manda cuando pack se procesa
	t = now()
	dt = min(max(t - s.get('tt', t), 0.0), 0.25)
	s['tt'] = t
	s['sendacc'] = min(s.get('sendacc', 1.0) + dt * max(float(P(comp, 'Rate')), 1.0), 2.0)
	# lo que depende del tiempo del proyecto (reloj común, audio) se lee en pre_pack, fuera del cook de pack: si pack
	# leyera absTime o un CHOP que cambia cada frame, TD lo recalcularía cada frame y el límite a Rate no serviría
	if s['sendacc'] >= 1.0:
		s['sendacc'] = min(s['sendacc'] - 1.0, 1.0)
		pre_pack(comp)
		comp.op('pack').cook(force=True)
		t = comp.op('tick').par.const0value           # la vista previa y el tile se redibujan con cada envío
		t.val = (int(t.eval()) + 1) % 1000000
	ov, k = ov_now(comp)
	label = {'off': 'Off', 'color': 'Color', 'house': 'House Lights'}[s['target']]
	if k < 1.0:
		label += ' %d%%' % int(k * 100)
	_ro(comp.par.Ovstate, label)
	_ro(comp.par.Status, status_text(comp))
	vals = {'send': 1.0 if comp.op('dmx_out').par.active.eval() else 0.0, 'universes': float(len(s['unis'])),
			'strips': float(len([sp for sp in s['strips'] if sp['segs']])),
			'override': float(['off', 'color', 'house'].index(s['target'])), 'fade': float(k),
			'test': 0.0 if (P(comp, 'Test') == 'off' and not s['ident']) else 1.0}
	c = comp.op('state')
	for i, (name, v) in enumerate(vals.items()):
		p = getattr(c.par, 'const%dvalue' % i)
		if p.eval() != v:
			p.val = v
'''

util = textdat('util', 0, 400, UTIL)

PACK_CB = '''# ledOUT pack: un canal de 512 muestras por universo (u0, u1…), valores DMX 0-255
def onSetupParameters(scriptOp):
	return

def onPulse(par):
	return

def onCook(scriptOp):
	scriptOp.parent().op('util').module.cook_pack(scriptOp.parent(), scriptOp)
	return
'''

PREVIEW_CB = '''# ledOUT preview: una fila por tira
def onSetupParameters(scriptOp):
	return

def onPulse(par):
	return

def onCook(scriptOp):
	scriptOp.parent().op('tick')['n']
	scriptOp.parent().op('util').module.cook_preview(scriptOp.parent(), scriptOp)
	return
'''

EXEC = '''# ledOUT exec
def u():
	return me.parent().op('util').module

def onStart():
	u().init(me.parent())
	return

def onCreate():
	u().init(me.parent())
	return

def onExit():
	return

def onFrameStart(frame):
	u().tick(me.parent())
	return

def onFrameEnd(frame):
	return

def onPlayStateChange(state):
	return

def onDeviceChange():
	return

def onProjectPreSave():
	return

def onProjectPostSave():
	return
'''

PAREXEC = '''# ledOUT parexec
def u():
	return me.parent().op('util').module

def onValueChange(par, prev):
	u().on_par(me.parent(), par)
	return

def onValuesChanged(changes):
	return

def onPulse(par):
	u().on_pulse(me.parent(), par)
	return

def onExpressionChange(par, val, prev):
	return

def onExportChange(par, val, prev):
	return

def onEnableChange(par, val, prev):
	return

def onModeChange(par, val, prev):
	return
'''

# ---------------------------------------------------------------------------
# 3. Operadores
# ---------------------------------------------------------------------------
pack_cb = textdat('pack_cb', 0, 150, PACK_CB)
pack = make(scriptCHOP, 'pack', 0, 0)
undock(pack)
pack.par.callbacks = 'pack_cb'

route = make(tableDAT, 'route', 200, 150)
dmx = make(dmxoutCHOP, 'dmx_out', 200, 0)
for d in list(dmx.docked):
	if d != route:
		d.destroy()
connect(dmx, 0, pack)
setpar(dmx, 'active', False)
setpar(dmx, 'format', 'packetperchan')
setpar(dmx, 'timeslice', False)
setpar(dmx, 'netaddress', '255.255.255.255')
setpar(dmx, 'multicast', False)
dmx.par.routingtable = 'route'

tick = make(constantCHOP, 'tick', 0, -200)
tick.par.const0name = 'n'
prev_cb = textdat('preview_cb', 350, -75, PREVIEW_CB)
preview = make(scriptTOP, 'preview', 175, -200)
undock(preview)
preview.par.callbacks = 'preview_cb'
setpar(preview, 'format', 'rgba32float')
setpar(preview, 'filtertype', 'nearest')
null_prev = make(nullTOP, 'null_preview', 350, -200)
connect(null_prev, 0, preview)
setpar(null_prev, 'filtertype', 'nearest')
out1 = make(outTOP, 'out1', 525, -200)
connect(out1, 0, null_prev)
out1.par.label = 'preview'

state = make(constantCHOP, 'state', 0, -350)
for i, n in enumerate(('send', 'universes', 'strips', 'override', 'fade', 'test')):
	getattr(state.par, 'const%dname' % i).val = n
null_state = make(nullCHOP, 'null_state', 175, -350)
connect(null_state, 0, state)
out2 = make(outCHOP, 'out2', 350, -350)
connect(out2, 0, null_state)
out2.par.label = 'state'

parexec = make(parameterexecuteDAT, 'parexec', 200, 400)
parexec.text = PAREXEC
setpar(parexec, 'op', '..')
setpar(parexec, 'pars', '*')
setpar(parexec, 'valuechange', True)
setpar(parexec, 'onpulse', True)
setpar(parexec, 'custom', True)
setpar(parexec, 'builtin', False)

ex = make(executeDAT, 'exec', 400, 400)
ex.text = EXEC
setpar(ex, 'start', True)
setpar(ex, 'create', True)
setpar(ex, 'framestart', True)

comp.par.opviewer = './null_preview'

# al final: el menú de interfaces sale del DMX Out (las IPs locales de la máquina, #157)
comp.par.Interface.menuSource = "me.op('dmx_out').par.localaddress"

util.module.init(comp)
parexec.cook(force=True)
print('build1: OK (v%s)' % VERSION)
