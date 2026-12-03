# videoinGEN — build1: fuentes, escaneo y estado (fase 1)
# Ejecutar DENTRO del COMP (Text DAT build1 → Run Script). Idempotente; conserva los valores de los pars.
#
#   dev_in (Video Device In: webcam, USB, capturadora) ┐
#   ndi_in (NDI In)                                     ├→ src (Switch: solo cocina la elegida) → hold (Cache: último frame)
#   sp_in  (Syphon Spout In)                            │      → loss (Switch: hold / black / empty) → null_out → out1
#   empty  (Constant transparente)                      ┘
#   dev_info / ndi_info / sp_info (Info CHOP: frames recibidos, resolución, fps)
#   scan_dev (Video Device In inactivo: lista de dispositivos) · ndi_list (NDI DAT: fuentes NDI) · sources (tabla)
#   state (Constant: live, lost, connecting, type, width, height, fps) → null_state → out2
#   util (lógica) · parexec (pars) · exec (onStart / onCreate → refresh; onFrameStart → watch)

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

def setexpr(o, name, expr):
	p = getattr(o.par, name, None)
	if p is None:
		print('build1: AVISO, {} no tiene par {}'.format(o.path, name))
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

def snapshot(pages):
	saved = {}
	for pg in comp.customPages:
		if pg.name in pages:
			for p in pg.pars:
				if p.readOnly or p.style in ('Pulse', 'Momentary', 'Header'):
					continue
				saved[p.name] = (p.mode, p.expr, p.val)
	return saved

def restore(saved):
	for name, (mode, expr, val) in saved.items():
		p = getattr(comp.par, name, None)
		if p is None:
			continue
		try:
			if mode == ParMode.EXPRESSION:
				p.expr = expr
				p.mode = mode
			elif p.style == 'Menu' and str(val) not in p.menuNames:
				print('restore: %s=%r ya no es válido, queda %r' % (name, val, p.val))
			else:
				p.val = val
		except Exception as e:
			print('restore: AVISO', name, e)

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

def strmenu(pg, name, label, names, labels, default):
	p = pg.appendStrMenu(name, label=label)[0]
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

# ---------------------------------------------------------------------------
# 1. Entradas (antes de los pars: el menú Bandwidth sale del NDI In de esta build de TD)
# ---------------------------------------------------------------------------
dev = make(videodeviceinTOP, 'dev_in', 0, 300)
ndi = make(ndiinTOP, 'ndi_in', 0, 150)
sp = make(syphonspoutinTOP, 'sp_in', 0, 0)

BW = (list(ndi.par.bandwidth.menuNames), list(ndi.par.bandwidth.menuLabels))
if not BW[0]:
	print('build1: AVISO, el NDI In no da menú de bandwidth')
	BW = (['highest'], ['Highest'])

# ---------------------------------------------------------------------------
# 2. Parámetros
# ---------------------------------------------------------------------------
PAGES = ('Source', 'Device', 'NDI', 'About')
saved = snapshot(PAGES)
for pg in list(comp.customPages):
	if pg.name in PAGES:
		pg.destroy()

pg = comp.appendCustomPage('Source')
toggle(pg, 'Active', 'Active', True)
strmenu(pg, 'Source', 'Source', ['none'], ['None'], 'none')       # el menú lo rellena util.sync_menu
menu(pg, 'Show', 'Show', ['all', 'dev', 'ndi', 'spout'],
	 ['All', 'Cameras / Capture', 'NDI', 'Spout'], 'all')
pg.appendPulse('Refresh', label='Refresh')
toggle(pg, 'Autoscan', 'Autoscan', True)
p = num(pg, 'f', 'Scanevery', 'Scan Every (s)', 2.0, 0.5, 10.0, (True, False), cmin=0.5)
p.enableExpr = 'me.par.Autoscan'
menu(pg, 'Onloss', 'On Signal Loss', ['hold', 'black', 'transparent'],
	 ['Hold Last Frame', 'Black', 'Transparent'], 'hold')
num(pg, 'f', 'Losttime', 'Lost After (s)', 1.0, 0.2, 5.0, (True, False), cmin=0.1)
text(pg, 'Status', 'Status', 'No source', ro=True)
text(pg, 'Sourceinfo', 'Source Info', '', ro=True)

pg = comp.appendCustomPage('Device')
menu(pg, 'Driver', 'Driver',
	 ['directshow', 'mediafoundation', 'blackmagic', 'aja', 'datapath', 'deltacast', 'bluefish444'],
	 ['DirectShow (webcams, USB capture)', 'Media Foundation', 'Blackmagic', 'AJA', 'Datapath', 'Deltacast', 'BlueFish444'],
	 'directshow')
strmenu(pg, 'Format', 'Signal Format', ['auto'], ['Auto (best)'], 'auto')
menu(pg, 'Deinterlace', 'Deinterlace', ['off', 'even', 'odd', 'bob'], ['Off', 'Even', 'Odd', 'Bob'], 'off')
pg.appendPulse('Reopen', label='Reopen Device')

pg = comp.appendCustomPage('NDI')
text(pg, 'Extraips', 'Extra Search IPs', '127.0.0.1')
menu(pg, 'Bandwidth', 'Bandwidth', BW[0], BW[1], BW[0][0])

pg = comp.appendCustomPage('About')
for name, label, val in (('Version', 'Version', VERSION),
						 ('Module', 'Module', 'videoinGEN · Módulo 49 · GEN'),
						 ('Docs', 'Docs', 'docs/modulos/videoinGEN_documentacion.md')):
	text(pg, name, label, val, ro=True)

restore(saved)
print('build1: parámetros OK')

# ---------------------------------------------------------------------------
# 3. Lógica (util). Sin comillas triples ni barras invertidas dentro.
# ---------------------------------------------------------------------------
UTIL = '''# videoinGEN util — fase 1: fuentes, escaneo y estado
import time

DOT = ' ' + chr(183) + ' '
PREFIX = {'dev': 'CAM', 'ndi': 'NDI', 'spout': 'SPOUT'}
TYPE_ID = {'none': 0, 'dev': 1, 'ndi': 2, 'spout': 3}
SRC_INDEX = {'dev': 0, 'ndi': 1, 'spout': 2}
INFO = {'dev': 'dev_info', 'ndi': 'ndi_info', 'spout': 'sp_info'}
HOLD_BACK = -2      # frames hacia atrás al congelar (la pérdida se detecta 1-2 frames tarde)
STATE = {}

def st(comp):
	return STATE.setdefault(comp.path, {})

def _set(p, v):
	if p.eval() != v:
		p.val = v

def _ro(p, v):
	if p.eval() != v:
		p.readOnly = False
		p.val = v
		p.readOnly = True

def key_type(key):
	for t, pre in PREFIX.items():
		if key.startswith(pre + DOT):
			return t, key[len(pre + DOT):]
	return 'none', ''

# ---------- lista de fuentes ----------
def scan(comp):
	# lee las tres listas y reescribe la tabla sources solo si cambia; True si ha cambiado
	rows = []
	sd = comp.op('scan_dev')
	drv = comp.par.Driver.eval()
	if sd.par.driver.eval() != drv:
		sd.par.driver = drv
	try:
		sd.par.refreshdevices.pulse()
	except Exception as e:
		print('videoinGEN: refresh devices', e)
	# cada lectura del menú de dispositivos recorre el sistema (~2 ms): etiquetas solo si cambian los nombres
	s = st(comp)
	names = list(sd.par.device.menuNames)
	if s.get('dev_names') != names:
		s['dev_names'] = names
		s['dev_labels'] = list(sd.par.device.menuLabels)
	seen = {}
	for name, label in zip(names, s['dev_labels']):
		n = seen.get(label, 0) + 1
		seen[label] = n
		lab = label if n == 1 else label + ' (%d)' % n
		rows.append(('dev', 'CAM' + DOT + lab, name))
	nd = comp.op('ndi_list')
	if nd.numRows > 1:
		hdr = [c.val for c in nd.row(0)]
		ci = hdr.index('sourceName') if 'sourceName' in hdr else 0
		ca = hdr.index('active') if 'active' in hdr else -1
		for r in range(1, nd.numRows):
			nm = nd[r, ci].val
			if nm and (ca < 0 or nd[r, ca].val != '0'):
				rows.append(('ndi', 'NDI' + DOT + nm, nm))
	for nm in comp.op('sp_in').par.sendername.menuNames:
		if nm:
			rows.append(('spout', 'SPOUT' + DOT + nm, nm))
	key = tuple(rows)
	if s.get('rows') == key:
		return False
	s['rows'] = key
	t = comp.op('sources')
	t.clear()
	t.appendRow(['type', 'key', 'internal'])
	for r in rows:
		t.appendRow(list(r))
	return True

def lookup(comp, key):
	# (tipo, nombre interno) de una fuente presente en la lista; None si no está
	for typ, k, internal in st(comp).get('rows', ()):
		if k == key:
			return typ, internal
	return None

def sync_menu(comp):
	show = comp.par.Show.eval()
	cur = comp.par.Source.eval()
	names, labels = ['none'], ['None']
	present = False
	for typ, k, internal in st(comp).get('rows', ()):
		if k == cur:
			present = True
		if show == 'all' or show == typ or k == cur:
			names.append(k)
			labels.append(k)
	if cur != 'none' and not present:
		names.append(cur)
		labels.append(cur + '  (not found)')
	p = comp.par.Source
	if list(p.menuNames) != names or list(p.menuLabels) != labels:
		p.menuNames = names
		p.menuLabels = labels

# ---------- formato de señal (dispositivos) ----------
def parse_fmt(label):
	# '1280x720p 30.00Hz' -> (1280, 720, 30.0); (0, 0, 0) si no se entiende
	s = label.lower()
	try:
		a, rest = s.split('x', 1)
		w = int(''.join(ch for ch in a if ch.isdigit()))
		hs = ''
		for ch in rest:
			if ch.isdigit():
				hs += ch
			else:
				break
		h = int(hs)
		fps = 0.0
		if 'hz' in rest:
			tok = rest.split('hz')[0].split()[-1]
			fps = float(''.join(ch for ch in tok if ch.isdigit() or ch == '.'))
		return w, h, fps
	except Exception:
		return 0, 0, 0.0

def best_fmt(names, labels):
	# la mayor resolución con fps fluidos (>= 24 o el del proyecto), y los fps más cercanos al proyecto
	rate = float(project.cookRate)
	best, score = names[0], None
	for n, l in zip(names, labels):
		w, h, f = parse_fmt(l)
		sc = (f >= min(24.0, rate) - 0.5, w * h, -abs(f - rate))
		if score is None or sc > score:
			best, score = n, sc
	return best

def sync_format(comp):
	# rellena el menú Signal Format con los formatos del dispositivo abierto y aplica el elegido (o Auto)
	s = st(comp)
	dv = comp.op('dev_in')
	sf = dv.par.signalformat
	names, labels = list(sf.menuNames), list(sf.menuLabels)
	if not names:
		return
	p = comp.par.Format
	fn, fl = ['auto'] + names, ['Auto (best)'] + labels
	if list(p.menuNames) != fn:
		p.menuNames = fn
		p.menuLabels = fl
	want = p.eval()
	auto = want not in names
	if auto:
		want = best_fmt(names, labels)
	k = (dv.par.device.eval(), want)
	if s.get('fmt') != k:
		s['fmt'] = k
		s['fmt_label'] = labels[names.index(want)]
		if sf.eval() != want:
			sf.val = want
			reset_signal(comp)

# ---------- aplicar la fuente elegida ----------
def reset_signal(comp):
	s = st(comp)
	s['count'] = None
	s['ever'] = False
	s['t_last'] = None

def _reactivate(path, token):
	comp = op(path)
	if comp is None or st(comp).get('reopen') != token:
		return
	if st(comp).get('typ') == 'dev':
		comp.op('dev_in').par.active = True

def apply(comp, reopen=False):
	s = st(comp)
	key = comp.par.Source.eval()
	typ, name = key_type(key)
	if not comp.par.Active.eval():
		typ = 'none'
	found = lookup(comp, key)
	dv, nd, spi = comp.op('dev_in'), comp.op('ndi_in'), comp.op('sp_in')
	changed = (s.get('key'), s.get('typ')) != (key, typ)
	# dispositivo (webcam, USB, capturadora): solo con la fuente en la lista (el par es un menú de nombres internos)
	_set(dv.par.driver, comp.par.Driver.eval())
	_set(dv.par.deinterlace, comp.par.Deinterlace.eval())
	if typ == 'dev' and found is not None:
		internal = found[1]
		if internal not in dv.par.device.menuNames:
			dv.par.refreshdevices.pulse()
		if dv.par.device.eval() != internal:
			dv.par.device = internal
			s['fmt'] = None
			changed = True
		if reopen and dv.par.active.eval():
			dv.par.active = False
			tok = s.get('reopen', 0) + 1
			s['reopen'] = tok
			run('args[0](args[1], args[2])', _reactivate, comp.path, tok, delayFrames=3)
			changed = True
		elif not dv.par.active.eval():
			dv.par.active = True
	else:
		_set(dv.par.active, False)
	# NDI: el nombre se pone aunque no esté en la lista (se conecta sola cuando aparezca)
	ips = comp.par.Extraips.eval()
	_set(nd.par.extraips, ips)
	_set(comp.op('ndi_list').par.extraips, ips)
	_set(nd.par.bandwidth, comp.par.Bandwidth.eval())
	if typ == 'ndi':
		_set(nd.par.name, name)
		_set(nd.par.active, True)
	else:
		_set(nd.par.active, False)
	# Spout: sin Active; solo cocina si el Switch lo elige
	_set(spi.par.sendername, name if typ == 'spout' else '')
	_set(comp.op('src').par.index, SRC_INDEX.get(typ, 3))
	if changed:
		reset_signal(comp)
		comp.op('hold').par.resetpulse.pulse()
	s['key'], s['typ'], s['act'] = key, typ, bool(comp.par.Active.eval())
	update(comp)

# ---------- estado (cada frame) ----------
def read_info(comp, typ):
	i = comp.op(INFO[typ])
	def g(n):
		c = i.chan(n)
		return float(c.eval()) if c is not None else 0.0
	if typ == 'dev':
		return g('capture_total'), g('connected'), g('resx'), g('resy'), g('capture_fps')
	if typ == 'ndi':
		return g('received_frames'), g('connected'), g('resx'), g('resy'), g('receive_fps')
	return None, 1.0, g('resx'), g('resy'), g('sender_fps')

def update(comp, t=None):
	s = st(comp)
	if t is None:
		t = time.perf_counter()
	typ = s.get('typ', 'none')
	key = comp.par.Source.eval()
	w = h = fps = 0.0
	if not comp.par.Active.eval():
		state = 'off'
	elif typ == 'none':
		state = 'none'
	else:
		found = lookup(comp, key) is not None
		count, conn, w, h, fps = read_info(comp, typ)
		if typ == 'spout':
			# sin contador de frames: vivo si el emisor sigue en la lista (leída cada frame, ~25 us) y no es
			# el 128 x 128 vacío que da el Spout In cuando el emisor desaparece
			found = key_type(key)[1] in comp.op('sp_in').par.sendername.menuNames
			fresh = found and not (int(w) == 128 and int(h) == 128)
		else:
			fresh = count is not None and s.get('count') is not None and count != s['count']
			s['count'] = count
		if fresh:
			s['t_last'] = t
			s['ever'] = True
		alive = s.get('t_last') is not None and t - s['t_last'] < comp.par.Losttime.eval() and conn > 0.5
		if typ == 'spout':
			alive = fresh        # el Spout In pasa a negro al momento: congelar ya, sin esperar Lost After
		if alive:
			state = 'live'
		elif s.get('ever'):
			state = 'lost'
		elif not found:
			state = 'waiting'
		else:
			state = 'connecting'
		if typ == 'dev' and found:
			sync_format(comp)
	s['state'] = state
	# salida: en directo por el Cache (graba); perdida = congelado unos frames atrás, negro o transparente
	# (outmode: 0 imagen, 1 negro, 2 transparente; lo leen el Switch loss y, desde la fase 2, el shader del lienzo)
	hold = comp.op('hold')
	mode = comp.par.Onloss.eval()
	if state == 'live':
		idx = 0
		_set(hold.par.active, True)
		_set(hold.par.outputindex, 0)
	elif state == 'lost' and mode == 'hold':
		idx = 0
		_set(hold.par.active, False)
		_set(hold.par.outputindex, HOLD_BACK)
	elif state == 'lost' and mode == 'black':
		idx = 1
	else:
		idx = 2
	_set(comp.op('outmode').par.const0value, idx)
	# out2
	sc = comp.op('state')
	vals = (1 if state == 'live' else 0, 1 if state == 'lost' else 0,
			1 if state in ('connecting', 'waiting') else 0, TYPE_ID.get(typ, 0),
			int(w) if state in ('live', 'lost') else 0, int(h) if state in ('live', 'lost') else 0,
			int(round(fps)) if state == 'live' else 0)
	for i, v in enumerate(vals):
		_set(getattr(sc.par, 'const%dvalue' % i), v)
	# textos de solo lectura
	status = {'off': 'Off', 'none': 'No source', 'waiting': 'Waiting (source not found)',
			  'connecting': 'Connecting...', 'live': 'Live',
			  'lost': 'Signal lost' + {'hold': DOT + 'holding last frame', 'black': DOT + 'black',
									   'transparent': DOT + 'transparent'}[mode]}[state]
	_ro(comp.par.Status, status)
	if typ == 'none':
		info = ''
	elif state in ('live', 'lost'):
		info = key + DOT + '%d %s %d' % (w, chr(215), h)
		if state == 'live' and fps > 0:
			info += DOT + '%d fps' % round(fps)
		if typ == 'dev' and s.get('fmt_label'):
			info += DOT + s['fmt_label'] + (' (auto)' if comp.par.Format.eval() == 'auto' else '')
	else:
		info = key
	_ro(comp.par.Sourceinfo, info)

def on_list_change(comp):
	sync_menu(comp)
	s = st(comp)
	typ = s.get('typ', 'none')
	if typ == 'none':
		return
	found = lookup(comp, comp.par.Source.eval())
	state = s.get('state')
	if typ == 'dev':
		if found is not None and (state in ('waiting', 'lost') or comp.op('dev_in').par.device.eval() != found[1]):
			apply(comp, reopen=(state == 'lost'))
	elif state == 'waiting' and found is not None:
		apply(comp)

def refresh(comp):
	STATE.pop(comp.path, None)
	scan(comp)
	sync_menu(comp)
	apply(comp)
	st(comp)['t_scan'] = time.perf_counter()

def watch(comp):
	s = st(comp)
	if 'typ' not in s:
		refresh(comp)
		return
	# red de seguridad: el Parameter Execute no avisa de lo cambiado antes de su primer cook (copias, cargas)
	if (comp.par.Source.eval(), bool(comp.par.Active.eval())) != (s.get('key'), s.get('act')):
		sync_menu(comp)
		apply(comp)
	t = time.perf_counter()
	if comp.par.Autoscan.eval() and t - s.get('t_scan', 0.0) >= comp.par.Scanevery.eval():
		s['t_scan'] = t
		if scan(comp):
			on_list_change(comp)
	update(comp, t)

def on_par(comp, par):
	n = par.name
	if n in ('Active', 'Source', 'Deinterlace', 'Extraips', 'Bandwidth'):
		sync_menu(comp)
		apply(comp)
	elif n == 'Show':
		sync_menu(comp)
	elif n == 'Driver':
		scan(comp)
		sync_menu(comp)
		apply(comp)
	elif n == 'Format':
		st(comp)['fmt'] = None
		update(comp)
	elif n in ('Onloss', 'Losttime'):
		update(comp)

def on_pulse(comp, par):
	if par.name == 'Refresh':
		st(comp)['t_scan'] = time.perf_counter()
		scan(comp)
		on_list_change(comp)
		sync_menu(comp)
	elif par.name == 'Reopen':
		apply(comp, reopen=True)
'''
u = make(textDAT, 'util', 0, -450)
u.par.language = 'python'
u.text = UTIL

PAREXEC = '''def onValueChange(par, prev):
	op('util').module.on_par(parent(), par)
	return

def onPulse(par):
	op('util').module.on_pulse(parent(), par)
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
pe = make(parameterexecuteDAT, 'parexec', 175, -450)
pe.par.language = 'python'
pe.text = PAREXEC
setpar(pe, 'op', '..')
setpar(pe, 'pars', 'Active Source Show Driver Format Deinterlace Extraips Bandwidth Onloss Losttime Refresh Reopen')
setpar(pe, 'custom', True)
setpar(pe, 'builtin', False)
setpar(pe, 'valuechange', True)
setpar(pe, 'onpulse', True)
for n in ('expressionchange', 'exportchange', 'enablechange', 'modechange'):
	setpar(pe, n, False)

EXEC = '''def onStart():
	op('util').module.refresh(parent())
	return

def onCreate():
	op('util').module.refresh(parent())
	return

def onExit():
	return

def onFrameStart(frame):
	op('util').module.watch(parent())
	return

def onFrameEnd(frame):
	return
'''
ex = make(executeDAT, 'exec', 350, -450)
ex.par.language = 'python'
ex.text = EXEC
for n, v in (('start', True), ('create', True), ('exit', False), ('framestart', True), ('frameend', False)):
	setpar(ex, n, v)

# ---------------------------------------------------------------------------
# 4. Entradas, selección y pérdida de señal
# ---------------------------------------------------------------------------
setpar(dev, 'active', False)
setpar(dev, 'allowfallback', False)          # sin esto, un dispositivo que falta abre otro cualquiera
setpar(ndi, 'active', False)
setpar(sp, 'usespoutactivesender', False)
setpar(sp, 'sendername', '')

em = make(constantTOP, 'empty', 0, -150)       # transparente (sin fuente); la fase 2 lo cambia por el lienzo
setpar(em, 'outputresolution', 'custom')
setpar(em, 'resolutionw', 16)
setpar(em, 'resolutionh', 16)
for n in ('colorr', 'colorg', 'colorb', 'alpha'):
	setpar(em, n, 0)

src = make(switchTOP, 'src', 175, 150)
for i, o in enumerate((dev, ndi, sp, em)):
	connect(src, i, o)
setpar(src, 'index', 3)

hold = make(cacheTOP, 'hold', 350, 150)        # graba en directo; con la señal perdida se congela unos frames atrás
connect(hold, 0, src)
setpar(hold, 'cachesize', 3)
setpar(hold, 'outputindex', 0)
setpar(hold, 'active', True)

blk = make(constantTOP, 'black', 350, 0)
setpar(blk, 'outputresolution', 'custom')
setexpr(blk, 'resolutionw', "max(16, op('hold').width)")
setexpr(blk, 'resolutionh', "max(16, op('hold').height)")
for n in ('colorr', 'colorg', 'colorb'):
	setpar(blk, n, 0)
setpar(blk, 'alpha', 1)

om = make(constantCHOP, 'outmode', 525, 300)   # 0 imagen, 1 negro, 2 transparente (lo escribe util.update)
setpar(om, 'const0name', 'mode')
setpar(om, 'const0value', 2)
loss = make(switchTOP, 'loss', 525, 150)
connect(loss, 0, hold)
connect(loss, 1, blk)
connect(loss, 2, em)
setexpr(loss, 'index', "int(op('outmode')['mode'])")

no = make(nullTOP, 'null_out', 700, 150)
connect(no, 0, loss)
o1 = make(outTOP, 'out1', 875, 150)
o1.par.label = 'image'
connect(o1, 0, no)

for name, target, y in (('dev_info', 'dev_in', 300), ('ndi_info', 'ndi_in', 150), ('sp_info', 'sp_in', 0)):
	ic = make(infoCHOP, name, -175, y)
	setpar(ic, 'op', target)

# ---------------------------------------------------------------------------
# 5. Escaneo y estado (out2)
# ---------------------------------------------------------------------------
sd = make(videodeviceinTOP, 'scan_dev', 525, -450)       # solo para leer la lista (nunca activo)
setpar(sd, 'active', False)
setpar(sd, 'allowfallback', False)
nl = make(ndiDAT, 'ndi_list', 700, -450)
setpar(nl, 'callbacks', '')
for d in list(nl.docked):
	d.destroy()
srcs = make(tableDAT, 'sources', 875, -450)
srcs.clear()
srcs.appendRow(['type', 'key', 'internal'])

stc = make(constantCHOP, 'state', 175, -250)
try:
	stc.seq.const.numBlocks = 7
except Exception as e:
	print('build1: AVISO, numBlocks de state:', e)
for i, n in enumerate(('live', 'lost', 'connecting', 'type', 'width', 'height', 'fps')):
	setpar(stc, 'const%dname' % i, n)
	setpar(stc, 'const%dvalue' % i, 0)
ns2 = make(nullCHOP, 'null_state', 350, -250)
connect(ns2, 0, stc)
o2 = make(outCHOP, 'out2', 525, -250)
o2.par.label = 'state'
connect(o2, 0, ns2)

comp.par.opviewer = './null_out'          # fase 3: el tile con preview y estado
comp.showCustomOnly = True

# ---------------------------------------------------------------------------
# 6. Puesta en marcha (lee las listas; abre la fuente guardada si la hay)
# ---------------------------------------------------------------------------
comp.clearScriptErrors(recurse=True)
pe.cook(force=True)
u.module.refresh(comp)
print('build1: hecho')
