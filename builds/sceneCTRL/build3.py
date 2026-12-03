# sceneCTRL — build3: tile clicable con miniaturas y bancos de escenas en .json (fase 3)
# Ejecutar DENTRO del COMP después de build1 y build2 (build1 → build2 → build3). Idempotente.
#
#   Miniatura: al guardar, la salida del módulo (thumb_sel → thumb_fit, 256 × 144; no se procesan el resto del tiempo) va
#   en JPEG dentro del banco (viaja con el .toe y con el .json). Las escenas sin miniatura la toman al visitarlas.
#   Tile: util.draw → rects en una textura (tile_data) + textos (tile_txt) + atlas de miniaturas (thumbs) → tile_glsl.
#   El cambio de escena solo reescribe colores; el Text TOP solo se procesa si cambia un nombre o el modo de Auto.
#   Files: <carpeta>/<nombre>.json con escenas, nombres, casillas de Auto y filtro.

comp = me.parent()
VERSION = '0.3.0'

def setpar(o, name, val):
	p = getattr(o.par, name, None)
	if p is None:
		print('build3: AVISO, {} no tiene par {}'.format(o.path, name))
		return None
	try:
		p.val = val
	except Exception as e:
		print('build3: AVISO, {}.{} = {!r}: {}'.format(o.path, name, val, e))
	return p

def setexpr(o, name, expr):
	p = getattr(o.par, name, None)
	if p is None:
		print('build3: AVISO, {} no tiene par {}'.format(o.path, name))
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

def text_dat(name, x, y, txt, lang='python'):
	d = make(textDAT, name, x, y)
	d.text = txt
	setpar(d, 'language', lang)
	return d

ut = comp.op('util')
assert ut is not None and 'def morph_step' in ut.text, 'build3: ejecutar antes build1 y build2'

# ---------------------------------------------------------------------------
# 1. Página Files
# ---------------------------------------------------------------------------
saved = {}
for pg in list(comp.customPages):
	if pg.name == 'Files':
		for p in pg.pars:
			if not p.readOnly and p.style != 'Pulse' and p.name != 'Loadbank':
				saved[p.name] = p.val
		pg.destroy()
pg = comp.appendCustomPage('Files')
pg.appendStr('Bankname', label='Bank Name (empty = module)')
pg.appendPulse('Savebank', label='Save Bank')
p = pg.appendMenu('Loadbank', label='Load Bank')[0]
p.menuNames, p.menuLabels = ['pick'], ['Load…']
p.default = p.val = 'pick'
p.startSection = True
p = pg.appendToggle('Mergebank', label='Add to Empty Scenes (keep mine)')[0]
p.default = p.val = False
p = pg.appendFolder('Bankfolder', label='Folder (empty = Documents)')[0]
p.startSection = True
pg.appendPulse('Openbanks', label='Open Folder')
pg.appendPulse('Refreshbanks', label='Refresh List')
p = pg.appendPulse('Thumb', label='Retake Thumbnail (current scene)')[0]
p.startSection = True
p = pg.appendStr('Bankinfo', label='Info')[0]
p.readOnly = True
p.startSection = True
for n, v in saved.items():
	if getattr(comp.par, n, None) is not None:
		setpar(comp, n, v)

# ---------------------------------------------------------------------------
# 2. util
# ---------------------------------------------------------------------------
MARK = '# ---- build3: tile, miniaturas y archivos ----'
UTIL = MARK + r'''
import base64
import os
import cv2
import numpy as np

TW = 640                                         # ancho del tile (px)
TH = (256, 144)                                  # miniatura
HEAD, PAD, GAP, LAB = 48, 12, 8, 26
BG = (0.024, 0.024, 0.024)
CELL = (0.085, 0.085, 0.08)
BTN = (0.16, 0.16, 0.155)
LINE = (0.3, 0.3, 0.28)
ACC = (0.863, 1.0, 0.18)
INK = (0.024, 0.024, 0.024)
TXT = (0.96, 0.96, 0.94)
DIM = (0.5, 0.5, 0.48)
AMB = (1.0, 0.6, 0.18)
PUTS = (cv2.IMWRITE_JPEG_QUALITY, 82)


# ---- miniaturas
def out_path(comp):
	"""Expresión de thumb_sel: la primera salida de imagen del módulo ('' si no tiene)."""
	o = target(comp)
	if o is not None:
		for c in o.outputConnectors:
			t = c.outOP
			if t is not None and t.family == 'TOP':
				return t.path
	return ''


def grab(comp):
	"""JPEG en base64 de lo que sale ahora del módulo, sobre el fondo del tile. None si no hay imagen."""
	if not out_path(comp):
		return None
	try:
		f = comp.op('thumb_fit')
		comp.op('thumb_sel').cook(force=True)
		f.cook(force=True)
		a = np.clip(f.numpyArray(delayed=False), 0.0, 1.0)
		if a.shape[:2] != (TH[1], TH[0]):
			return None
		rgb = a[..., :3] + (1.0 - a[..., 3:4]) * np.array(CELL, np.float32)
		img = (np.clip(rgb, 0.0, 1.0)[::-1, :, ::-1] * 255.0 + 0.5).astype(np.uint8)
		ok, buf = cv2.imencode('.jpg', img, PUTS)
		return base64.b64encode(buf.tobytes()).decode('ascii') if ok else None
	except Exception as e:
		print('sceneCTRL: miniatura:', e)
		return None


def make_scene(comp, n):
	d = {'pars': snapshot(comp)}
	t = grab(comp)
	if t:
		d['thumb'] = t
	return d


def retake(comp):
	n = current(comp)
	if not n or not scene(comp, n):
		return False
	t = grab(comp)
	if not t:
		return False
	scene(comp, n)['thumb'] = t
	write_bank(comp, keep_undo=False)
	draw(comp)
	return True


def visit_thumb(comp):
	"""Escenas de antes (o cargadas) sin miniatura: se toma al estar en ellas, quietas y sin tocar."""
	s, n = state(comp), current(comp)
	sc = scene(comp, n) if n else None
	if not sc or sc.get('thumb') or s.get('busy') or moving(comp) or n in s.get('tries', ()):
		return
	if absTime.frame - s.get('went', 0) < 12 or comp.op('state').par.const2value.eval() or not out_path(comp):
		return
	s['tries'] = set(s.get('tries', ())) | {n}
	retake(comp)


_go_2 = go


def go(comp, n):
	state(comp)['went'] = absTime.frame
	return _go_2(comp, n)


def atlas(comp):
	"""Atlas 4 × 4 (RGBA 8 bits, la fila 0 abajo): solo decodifica las que cambian."""
	s = state(comp)
	if s.get('atlas') is None:
		s['atlas'] = np.zeros((TH[1] * 4, TH[0] * 4, 4), np.uint8)
		s['akeys'] = {}
	return s['atlas']


def update_atlas(comp):
	a, s = atlas(comp), state(comp)
	hit = False
	for i in range(1, NSC + 1):
		sc = scene(comp, i)
		t = sc.get('thumb') if sc else None
		if s['akeys'].get(i) == t:
			continue
		s['akeys'][i] = t
		hit = True
		r, c = divmod(i - 1, 4)
		y, x = r * TH[1], c * TH[0]
		a[y:y + TH[1], x:x + TH[0]] = 0
		if t:
			try:
				img = cv2.imdecode(np.frombuffer(base64.b64decode(t), np.uint8), cv2.IMREAD_COLOR)
				if img.shape[:2] != (TH[1], TH[0]):
					img = cv2.resize(img, TH)
				a[y:y + TH[1], x:x + TH[0], :3] = img[::-1, :, ::-1]
				a[y:y + TH[1], x:x + TH[0], 3] = 255
			except Exception as e:
				print('sceneCTRL: miniatura %d: %s' % (i, e))
	return hit


# ---- tile
def text_w(comp, t):
	c = state(comp).setdefault('tw', {})
	if t not in c:
		if len(c) > 1000:
			c.clear()
		try:
			c[t] = float(comp.op('tile_txt').evalTextSize(t)[0])
		except Exception:
			c[t] = 8.0 * len(t)
	return c[t]


def fit(comp, t, w):
	if text_w(comp, t) <= w:
		return t
	while len(t) > 1 and text_w(comp, t + chr(8230)) > w:
		t = t[:-1]
	return t + chr(8230)


def auto_label(comp):
	a = comp.par.Auto.eval()
	if a == 'off':
		return 'AUTO'
	ev = comp.par.Every
	beat = '%s beat%s' % (ev.menuLabels[ev.menuIndex], '' if float(ev.eval()) <= 1 else 's')
	h = int(comp.par.Hitevery.eval())
	hit = 'hit' if h == 1 else '%d hits' % h
	return 'AUTO  ' + {'beat': beat, 'hit': hit, 'beathit': beat + ' + ' + hit}[a]


def look_key(comp):
	"""Lo que cambia el tile y no pasa por review (revisado cada 15 frames)."""
	w = state(comp).get('wait')
	p = comp.par
	return (p.Inbreak.eval(), p.Auto.eval(), p.Every.eval(), p.Hitevery.eval(), current(comp), w[0] if w else 0,
			tuple(getattr(p, 'Use%d' % i).eval() for i in range(1, NSC + 1)))


def blink(comp):
	return state(comp).get('wait') is not None and int(absTime.frame // 10) % 2 == 0


def draw(comp):
	if comp.op('tile_size') is None:
		return
	s = state(comp)
	s['look'] = look_key(comp)
	n, cur = used(comp), current(comp)
	w = s.get('wait')
	wait = w[0] if w else 0
	armed = bool(comp.par.Store.eval())
	auto = comp.par.Auto.eval() != 'off'
	cols = 2 if n <= 4 else 3 if n <= 9 else 4
	nrow = (n + cols - 1) // cols
	cw = (TW - 2 * PAD - GAP * (cols - 1)) / cols
	ih = round(cw * 9 / 16)
	ch = ih + LAB
	H = int(HEAD + nrow * (ch + GAP) - GAP + PAD)
	rects, texts, hits = [], [], []
	bar = (0, 0, 0, 0)

	def rect(x0, y0, x1, y1, fill=None, ink=None, pic=0):
		rects.append((x0, y0, x1, y1, fill, ink, pic))

	def label(x, yc, t, ink, right=False):
		tw = text_w(comp, t)
		x0 = x - tw if right else x
		texts.append((x0, H - yc - 5, t))
		rect(x0 - 1, yc - 11, x0 + tw + 2, yc + 11, None, ink)

	def button(x1, t, what, fill, ink):
		x0 = x1 - text_w(comp, t) - 20
		rect(x0, 9, x1, HEAD - 11, fill)
		label(x0 + 10, HEAD / 2 - 1, t, ink)
		hits.append((x0, 4, x1, HEAD - 6, what, 0))
		return x0 - 6

	rect(0, 0, TW, H, BG)
	o = target(comp)
	x = TW - PAD
	brk = auto and bool(comp.par.Inbreak.eval())
	x = button(x, auto_label(comp), 'auto', (AMB if brk else ACC) if auto else BTN, INK if auto else TXT)
	for t, what in (('RND', 'random'), ('>', 'next'), ('<', 'prev')):
		x = button(x, t, what, BTN, TXT)
	x = button(x, 'STORE', 'store', AMB if armed else BTN, INK if armed else TXT)
	label(PAD, HEAD / 2 - 1, fit(comp, o.name if o is not None else 'Choose a Target', x - PAD - 10), TXT if o is not None else AMB)
	for i in range(1, n + 1):
		r, c = divmod(i - 1, cols)
		x0 = round(PAD + c * (cw + GAP))
		x1 = round(PAD + c * (cw + GAP) + cw)
		y0 = HEAD + r * (ch + GAP)
		y1, ym = y0 + ch, y0 + ih
		sc = scene(comp, i)
		on, wt = i == cur, i == wait
		edge = ACC if on else AMB if armed or (wt and blink(comp)) else LINE
		b = 3 if on or wt or armed else 1
		rect(x0, y0, x1, y1, edge)
		rect(x0 + b, y0 + b, x1 - b, y1 - b, CELL if sc else BG)
		if sc and sc.get('thumb'):
			rect(x0 + b, y0 + b, x1 - b, ym, None, None, i)
		if on:
			rect(x0, ym, x1, y1, ACC)
			bar = (x0 + 3, ym - 9, x1 - 3, ym)
			if comp.op('state').par.const2value.eval():
				rect(x1 - 18, ym + 8, x1 - 8, ym + 18, (0.9, 0.2, 0.1))   # tocada desde que se guardó
		elif wt and blink(comp):
			rect(x0, ym, x1, y1, AMB)
		inr = bool(getattr(comp.par, 'Use%d' % i).eval())
		ink = INK if on or (wt and blink(comp)) else TXT if sc and (inr or not auto) else DIM
		label(x0 + 9, ym + LAB / 2, str(i), ink)
		nm = getattr(comp.par, 'Name%d' % i).eval()
		if nm:
			label(x0 + 32, ym + LAB / 2, fit(comp, nm, x1 - x0 - 56), ink)
		hits.append((x0, y0, x1, y1, 'go', i))

	s['hits'], s['H'] = hits, H
	key = tuple(texts)
	if s.get('tkey') != key:
		s['tkey'] = key
		comp.op('tile_spec').text = chr(10).join(['x' + chr(9) + 'y' + chr(9) + 'text'] +
			['%.1f%s%.1f%s%s' % (a, chr(9), b, chr(9), t.replace(chr(9), ' ').replace(chr(10), ' ')) for a, b, t in texts])
	arr = np.zeros((3, len(rects), 4), np.float32)
	for k, (x0, y0, x1, y1, fill, ink, pic) in enumerate(rects):
		arr[0, k] = (x0, y0, x1, y1)
		if fill is not None:
			arr[1, k] = fill + (1.0,)
		if pic:
			arr[1, k] = (pic, 0.0, 0.0, 2.0)
		if ink is not None:
			arr[2, k] = ink + (1.0,)
	ts = comp.op('tile_size').par
	old = s.get('tarr')
	if old is None or old.shape != arr.shape or not np.array_equal(old, arr):
		s['tarr'] = arr
		for k, v in enumerate((H, len(rects)) + bar):
			put(getattr(ts, 'const%dvalue' % (k + 1)), v)
		ts.const7value = (ts.const7value.eval() + 1) % 100000
	if update_atlas(comp):
		ts.const8value = (ts.const8value.eval() + 1) % 100000


def tile_array(comp):
	a = state(comp).get('tarr')
	return a if a is not None else np.zeros((3, 1, 4), np.float32)


def tile_click(comp, u, v):
	s = state(comp)
	x, y = u * TW, (1.0 - v) * s.get('H', 1)
	for x0, y0, x1, y1, what, i in s.get('hits', []):
		if x0 <= x < x1 and y0 <= y < y1:
			if what == 'go':
				press(comp, i)
			elif what == 'store':
				comp.par.Store.val = not comp.par.Store.eval()
			elif what == 'auto':
				a = comp.par.Auto.eval()
				if a != 'off':
					comp.store('sc_auto', a)
					comp.par.Auto.val = 'off'
				else:
					comp.par.Auto.val = comp.fetch('sc_auto', 'beat', search=False)
			elif what == 'random':
				random_scene(comp)
			else:
				step(comp, 1 if what == 'next' else -1)
			draw(comp)
			return


# ---- bancos en .json
def bank_dir(comp):
	d = comp.par.Bankfolder.eval()
	return d if d else os.path.join(os.path.expanduser('~'), 'Documents', 'l1vmet3s_av', 'sceneCTRL')


def safe(name):
	return re.sub('[^A-Za-z0-9 _.()-]', '_', name).strip(' .')


def bank_menu(comp):
	d = bank_dir(comp)
	try:
		f = sorted((x[:-5] for x in os.listdir(d) if x.lower().endswith('.json')), key=str.lower)
	except OSError:
		f = []
	p = comp.par.Loadbank
	names = ['pick'] + ['f%d' % i for i in range(len(f))]
	labels = ['Load' + chr(8230)] + f
	if list(p.menuNames) != names or list(p.menuLabels) != labels:
		p.menuNames, p.menuLabels = names, labels
	put(p, 'pick')


def save_bank(comp):
	o = target(comp)
	name = safe(comp.par.Bankname.eval() or (o.name if o is not None else bank(comp).get('module', '')))
	if not name or not bank(comp)['scenes']:
		put(comp.par.Bankinfo, 'Nothing to save' if name else 'Write a Bank Name')
		return
	data = {'sceneCTRL': 1, 'module': bank(comp).get('module', ''), 'used': used(comp),
			'names': {str(i): getattr(comp.par, 'Name%d' % i).eval() for i in range(1, NSC + 1)},
			'use': {str(i): bool(getattr(comp.par, 'Use%d' % i).eval()) for i in range(1, NSC + 1)},
			'filter': {'setup': bool(comp.par.Skipsetup.eval()), 'pages': comp.par.Skippages.eval(), 'exc': exceptions(comp)},
			'scenes': bank(comp)['scenes']}
	try:
		d = bank_dir(comp)
		os.makedirs(d, exist_ok=True)
		path = os.path.join(d, name + '.json')
		with open(path + '.tmp', 'w', encoding='utf-8') as f:
			json.dump(data, f, ensure_ascii=False, indent=1)
		os.replace(path + '.tmp', path)
		put(comp.par.Bankinfo, 'Saved %d scenes: %s.json' % (len(data['scenes']), name))
	except Exception as e:
		put(comp.par.Bankinfo, 'Save error: %s' % e)
	bank_menu(comp)


def labels(comp):
	ns = ['Scenes'] + [a + str(i) for i in range(1, NSC + 1) for a in ('Name', 'Use')]
	return [(n, getattr(comp.par, n).eval()) for n in ns]


_undo_2 = undo


def undo(comp):
	"""Deshacer la carga de un banco devuelve también los nombres, las casillas de Auto y el nº de escenas."""
	l = state(comp).pop('loaded', None)
	same_bank = l is not None and l[0] == comp.op('bank').text
	r = _undo_2(comp)
	if same_bank:
		for n, v in l[1]:
			put(getattr(comp.par, n), v)
	draw(comp)
	return r


def load_bank(comp, name):
	try:
		with open(os.path.join(bank_dir(comp), name + '.json'), encoding='utf-8') as f:
			data = json.load(f)
		new = {int(k): v for k, v in data['scenes'].items() if isinstance(v.get('pars'), dict) and 1 <= int(k) <= NSC}
	except Exception as e:
		put(comp.par.Bankinfo, 'Load error: %s' % e)
		return
	stop(comp)
	was = labels(comp)
	b = bank(comp)
	merge = bool(comp.par.Mergebank.eval()) and bool(b['scenes'])
	names, use = data.get('names', {}), data.get('use', {})
	n = 0
	if merge:
		free = [i for i in range(1, NSC + 1) if not scene(comp, i)]
		pairs = list(zip(sorted(new), free))
	else:
		b['scenes'] = {}
		b['module'] = data.get('module', '')
		pairs = [(i, i) for i in sorted(new)]
		for i in range(1, NSC + 1):
			put(getattr(comp.par, 'Name%d' % i), names.get(str(i), ''))
			put(getattr(comp.par, 'Use%d' % i), bool(use.get(str(i), True)))
	for i, j in pairs:
		b['scenes'][str(j)] = new[i]
		if merge:
			put(getattr(comp.par, 'Name%d' % j), names.get(str(i), ''))
			put(getattr(comp.par, 'Use%d' % j), bool(use.get(str(i), True)))
		n += 1
	if pairs:
		last = max(j for i, j in pairs)
		put(comp.par.Scenes, max(used(comp), last) if merge else max(min(int(data.get('used', last)), NSC), last))
	f = data.get('filter')
	if f and not merge:
		put(comp.par.Skipsetup, bool(f.get('setup', True)))
		put(comp.par.Skippages, f.get('pages', ''))
		ex = list(f.get('exc', {}).items()) or [('', 'ignore')]
		comp.seq.Exc.numBlocks = len(ex)
		for k, (pn, do) in enumerate(ex):
			getattr(comp.par, 'Exc%dpar' % k).val = pn
			getattr(comp.par, 'Exc%ddo' % k).val = do
	write_bank(comp)
	state(comp)['loaded'] = (comp.op('bank').text, was)
	if not merge:
		set_current(comp, 0)
	state(comp)['tries'] = set()
	msg = 'Loaded %d scenes: %s' % (n, name)
	if n < len(new):
		msg += ' (%d did not fit)' % (len(new) - n)
	put(comp.par.Bankinfo, msg)
	refilter(comp)


_on_change_2 = on_change


def on_change(comp, par, prev):
	n = par.name
	if n == 'Loadbank':
		v = par.eval()
		if v != 'pick':
			name = par.menuLabels[par.menuIndex]
			par.val = 'pick'
			load_bank(comp, name)
		return
	if n == 'Bankfolder':
		bank_menu(comp)
		return
	_on_change_2(comp, par, prev)


_on_pulse_2 = on_pulse


def on_pulse(comp, par):
	n = par.name
	if n == 'Savebank':
		save_bank(comp)
	elif n == 'Refreshbanks':
		bank_menu(comp)
	elif n == 'Openbanks':
		os.makedirs(bank_dir(comp), exist_ok=True)
		os.startfile(bank_dir(comp))
	elif n == 'Thumb':
		put(comp.par.Bankinfo, 'Thumbnail retaken' if retake(comp) else 'No thumbnail: go to a scene first')
	else:
		_on_pulse_2(comp, par)


_tick_2 = tick


def tick(comp, frame):
	_tick_2(comp, frame)
	s = state(comp)
	if s.get('wait') is not None and frame % 10 == 0:
		draw(comp)                               # la que espera parpadea
	elif frame % 15 == 0:
		if s.get('look') != look_key(comp):
			draw(comp)
		visit_thumb(comp)


_on_start_2 = on_start


def on_start(comp):
	s = state(comp)
	for k in ('tkey', 'tarr', 'atlas'):
		s.pop(k, None)
	bank_menu(comp)
	_on_start_2(comp)
'''
t = ut.text
if MARK in t:
	i = t.index(MARK)
	j = t.find('# ---- build', i + len(MARK))
	t = t[:i].rstrip() + (chr(10) * 3 + t[j:] if j >= 0 else '')
ut.text = t.rstrip() + chr(10) * 3 + UTIL

# ---------------------------------------------------------------------------
# 3. Red: miniatura y tile
# ---------------------------------------------------------------------------
X = 300
se = make(selectTOP, 'thumb_sel', X, -200)
setexpr(se, 'top', "op('util').module.out_path(parent())")
fi = make(fitTOP, 'thumb_fit', X + 175, -200)
connect(fi, 0, se)
setpar(fi, 'outputresolution', 'custom')
setpar(fi, 'resolutionw', 256)
setpar(fi, 'resolutionh', 144)
setpar(fi, 'fit', 'fitbest')
setpar(fi, 'format', 'rgba8fixed')
setpar(fi, 'inputfiltertype', 'mipmap')          # reduce 5x: sin esto las líneas finas salen rotas
setpar(fi, 'bgcolora', 0)
se.viewer = fi.viewer = False                    # con el visor encendido se procesarían cada frame

ts = make(constantCHOP, 'tile_size', X, 300)
CH = ('w', 'h', 'n', 'bx0', 'by0', 'bx1', 'by1', 'tick', 'pics')
ts.seq.const.numBlocks = len(CH)
for i, n in enumerate(CH):
	setpar(ts, 'const%dname' % i, n)
setpar(ts, 'const0value', 640)
if ts.par.const1value.eval() < 1:
	setpar(ts, 'const1value', 360)
if ts.par.const2value.eval() < 1:
	setpar(ts, 'const2value', 1)

def script_top(name, x, y, chan, call, fmt):
	s = make(scriptTOP, name, x, y)
	cb = text_dat(name + '_cb', x, y + 130, """# %s: solo se procesa cuando cambia tile_size (%s)
def onSetupParameters(scriptOp):
	return

def onPulse(par):
	return

def onCook(scriptOp):
	c = scriptOp.parent()
	c.op('tile_size')['%s'].eval()
	scriptOp.copyNumpyArray(c.op('util').module.%s(c))
	return
""" % (name, chan, chan, call))
	setpar(s, 'callbacks', cb.name)
	for d in list(s.docked):
		if d is not cb:
			d.destroy()
	cb.dock = s
	setpar(s, 'format', fmt)
	return s

td_ = script_top('tile_data', X + 175, 300, 'tick', 'tile_array', 'rgba32float')
th = script_top('thumbs', X + 350, 300, 'pics', 'atlas', 'rgba8fixed')

sp = make(tableDAT, 'tile_spec', X, 100)
if sp.numRows < 1 or sp[0, 0].val != 'x':
	sp.clear()
	sp.appendRow(['x', 'y', 'text'])
tt = make(textTOP, 'tile_txt', X + 175, 100)
for n, v in (('specdat', 'tile_spec'), ('text', ''), ('outputresolution', 'custom'), ('format', 'rgba8fixed'),
			 ('font', 'Arial'), ('bold', True), ('fontsizexunit', 'pixels'), ('fontsizex', 16), ('keepfontratio', True),
			 ('alignx', 'left'), ('aligny', 'bottom'), ('fontcolorr', 1), ('fontcolorg', 1), ('fontcolorb', 1),
			 ('fontalpha', 1), ('bgcolorr', 0), ('bgcolorg', 0), ('bgcolorb', 0), ('bgalpha', 0)):
	setpar(tt, n, v)
tg = make(glslTOP, 'tile_glsl', X + 525, 100)
for k, o in enumerate((td_, tt, th)):
	connect(tg, k, o)
sh = text_dat('tile_shader', X + 525, 230, '''// tile. Entrada 0 = rects (N x 3: fila 0 caja x0 y0 x1 y1 en px, y hacia abajo; fila 1 relleno, alfa 2 = miniatura nº r;
// fila 2 tinta del texto). Entrada 1 = textos en blanco. Entrada 2 = atlas 4 x 4 de miniaturas. El último rect manda.
uniform float uN;
uniform vec4 uBar;    // barra del morph en la escena activa (px)
uniform float uProg;
out vec4 fragColor;
void main() {
	vec2 R = uTDOutputInfo.res.zw;
	vec2 p = vUV.st * R;
	p.y = R.y - p.y;
	vec3 c = vec3(0.024);
	vec3 ink = vec3(0.96);
	int n = int(uN + 0.5);
	for (int i = 0; i < n; i++) {
		vec4 r = texelFetch(sTD2DInputs[0], ivec2(i, 0), 0);
		if (p.x >= r.x && p.x < r.z && p.y >= r.y && p.y < r.w) {
			vec4 f = texelFetch(sTD2DInputs[0], ivec2(i, 1), 0);
			vec4 k = texelFetch(sTD2DInputs[0], ivec2(i, 2), 0);
			if (f.a > 1.5) {
				int j = int(f.r + 0.5) - 1;
				vec2 q = (p - r.xy) / (r.zw - r.xy);
				q = clamp(vec2(q.x, 1.0 - q.y), 0.004, 0.996);
				c = textureLod(sTD2DInputs[2], (vec2(float(j - (j / 4) * 4), float(j / 4)) + q) / 4.0, 0.0).rgb;
			} else if (f.a > 0.0) c = f.rgb;
			if (k.a > 0.0) ink = k.rgb;
		}
	}
	c = mix(c, ink, texture(sTD2DInputs[1], vUV.st).a);
	if (uProg > 0.0 && p.y >= uBar.y && p.y < uBar.w && p.x >= uBar.x && p.x < uBar.z)
		c = p.x < mix(uBar.x, uBar.z, uProg) && p.y < uBar.w - 2.0 && p.y >= uBar.y + 2.0 ? vec3(0.863, 1.0, 0.18) : vec3(0.024);
	fragColor = TDOutputSwizzle(vec4(c, 1.0));
}
''', 'glsl')
sh.dock = tg
setpar(tg, 'pixeldat', 'tile_shader')
for d in list(tg.docked):
	if d is not sh:
		d.destroy()
setpar(tg, 'computedat', '')
setpar(tg, 'format', 'rgba8fixed')
setpar(tg, 'outputresolution', 'custom')
for o in (tt, tg):
	setexpr(o, 'resolutionw', "op('tile_size')['w']")
	setexpr(o, 'resolutionh', "op('tile_size')['h']")
tg.seq.vec.numBlocks = 3
for i, (n, e) in enumerate((('uN', ["op('tile_size')['n']"]), ('uBar', ["op('tile_size')['%s']" % k for k in CH[3:7]]),
							('uProg', ["op('state')['progress']"]))):
	setpar(tg, 'vec%dname' % i, n)
	for cn, x in zip('xyzw', e):
		setexpr(tg, 'vec%dvalue%s' % (i, cn), x)
nt = make(nullTOP, 'null_tile', X + 700, 100)
connect(nt, 0, tg)
tl = make(containerCOMP, 'tile', X + 875, 100)
setexpr(tl, 'w', "op('tile_size')['w']")
setexpr(tl, 'h', "op('tile_size')['h']")
setpar(tl, 'top', 'null_tile')
setpar(tl, 'topfill', 'best')
setpar(tl, 'bgalpha', 1)
pc = make(panelexecuteDAT, 'tile_click', X + 875, -50)
pc.text = '''# tile_click: un clic en el tile (escena, Store, Prev, Next, Random, Auto)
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
for n, v in (('panels', 'tile'), ('panelvalue', 'lselect'), ('offtoon', True), ('ontooff', False), ('whileon', False),
			 ('whileoff', False), ('valuechange', False), ('active', True)):
	setpar(pc, n, v)
comp.par.opviewer = './tile'
comp.viewer = True

ORDER = ['Scenes', 'Names', 'Transition', 'Auto', 'Audio', 'Filter', 'Files', 'About']
have = [q.name for q in comp.customPages]
comp.sortCustomPages(*[n for n in ORDER if n in have])
p = comp.par.Version
p.readOnly = False
p.default = p.val = VERSION
p.readOnly = True
b3 = comp.op('build3')
if b3 is not None:
	b3.nodeX, b3.nodeY = -900, 0
comp.clearScriptErrors(recurse=True)
comp.op('list_exec').cook(force=True)
ut.module.on_start(comp)
print('build3: hecho,', comp.par.Info.eval())
