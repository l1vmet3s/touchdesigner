# cueCTRL — build2: tile clicable con las miniaturas de cada cue (fase 2)
# Ejecutar DENTRO del COMP después de build1 (build1 → build2). Idempotente; no toca valores ni cues.
# Re-ejecutar build1 rehace util: después, build2 otra vez.
#
#   Filas = cues, columnas = sceneCTRL (hasta 8). Las miniaturas salen del banco de cada sceneCTRL (no se copian).
#   util.draw → rects en una textura (tile_data) + textos (tile_txt) + atlas de miniaturas (thumbs) → tile_glsl → tile.
#   Clic en una fila = pad del cue (con Store, guarda); STORE, < y > en la cabecera.

comp = me.parent()
VERSION = '0.2.0'

def setpar(o, name, val):
	p = getattr(o.par, name, None)
	if p is None:
		print('build2: AVISO, {} no tiene par {}'.format(o.path, name))
		return None
	try:
		p.val = val
	except Exception as e:
		print('build2: AVISO, {}.{} = {!r}: {}'.format(o.path, name, val, e))
	return p

def setexpr(o, name, expr):
	p = getattr(o.par, name, None)
	if p is None:
		print('build2: AVISO, {} no tiene par {}'.format(o.path, name))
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
assert ut is not None and 'def fire' in ut.text, 'build2: ejecutar antes build1'

# ---------------------------------------------------------------------------
# 1. util
# ---------------------------------------------------------------------------
MARK = '# ---- build2: tile ----'
UTIL = MARK + r'''
import base64
import cv2
import numpy as np

TW = 640                                         # ancho del tile (px)
HMAX = 1280                                      # licencia no comercial
THW, THH = 128, 72                               # miniatura en el atlas
ACOLS, AROWS = 8, 16                             # atlas 1024 x 1152: 16 cues x 8 sceneCTRL como mucho
MAXD = 8
HEAD, COLH, PAD, GAP, NAMEW = 48, 24, 12, 6, 150
BG = (0.024, 0.024, 0.024)
CELL = (0.085, 0.085, 0.08)
BTN = (0.16, 0.16, 0.155)
LINE = (0.3, 0.3, 0.28)
ACC = (0.863, 1.0, 0.18)
INK = (0.024, 0.024, 0.024)
TXT = (0.96, 0.96, 0.94)
DIM = (0.5, 0.5, 0.48)
AMB = (1.0, 0.6, 0.18)


def thumb_of(o, k):
	"""JPEG en base64 de la escena k de un sceneCTRL, o None. Segundo valor: si la escena existe."""
	try:
		sc = o.op('util').module.scene(o, k) if o is not None else None
	except Exception:
		sc = None
	return (sc.get('thumb') if sc else None), bool(sc)


def atlas(comp):
	s = state(comp)
	if s.get('atlas') is None:
		s['atlas'] = np.zeros((THH * AROWS, THW * ACOLS, 4), np.uint8)
		s['akeys'] = {}
		s['dec'] = {}
	return s['atlas']


def update_atlas(comp, pics):
	"""pics = lista de JPEG; la posición es el hueco. Solo copia los que cambian y decodifica cada uno una vez."""
	a, s = atlas(comp), state(comp)
	hit = False
	for j, t in enumerate(pics):
		if s['akeys'].get(j) == t:
			continue
		s['akeys'][j] = t
		hit = True
		img = s['dec'].get(t)
		if img is None:
			try:
				img = cv2.imdecode(np.frombuffer(base64.b64decode(t), np.uint8), cv2.IMREAD_COLOR)
				img = cv2.resize(img, (THW, THH), interpolation=cv2.INTER_AREA)[::-1, :, ::-1].copy()
			except Exception as e:
				print('cueCTRL: miniatura:', e)
				img = np.zeros((THH, THW, 3), np.uint8)
			if len(s['dec']) > 300:
				s['dec'].clear()
			s['dec'][t] = img
		r, c = divmod(j, ACOLS)
		y, x = r * THH, c * THW
		a[y:y + THH, x:x + THW, :3] = img
		a[y:y + THH, x:x + THW, 3] = 255
	return hit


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


# Ganchos que build3 redefine (Auto)
def header_extra(comp, x, button):
	return x


def cue_dim(comp, i):
	return False


def extra_look(comp):
	return ()


def toggle_auto(comp):
	return


def look_key(comp):
	"""Lo que cambia el tile y puede no pasar por review (nombres, miniaturas retomadas en un sceneCTRL)."""
	names = decks(comp)[:MAXD]
	cells = []
	for i in range(1, used(comp) + 1):
		c = cue(comp, i) or {}
		for n in names:
			k = int(c.get(n, 0))
			cells.append((k,) + thumb_of(ctrl(comp, n), k) if k else 0)
	w = state(comp).get('wait')
	return (extra_look(comp), tuple(cells), tuple(label(comp, n) for n in names), current(comp), w[0] if w else 0,
			tuple(getattr(comp.par, 'Name%d' % i).eval() for i in range(1, used(comp) + 1)))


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
	allnames = decks(comp)
	names = allnames[:MAXD]
	nd = max(len(names), 1)
	cw = (TW - 2 * PAD - NAMEW - GAP * nd) / nd
	# alto de fila: la miniatura a 16:9, sin pasar de 72 px ni del alto máximo del tile
	room = (HMAX - HEAD - COLH - PAD) // n - GAP
	ih = int(max(24, min(THH, round(cw * 9 / 16), room - 4)))
	iw = int(min(cw - 4, round(ih * 16 / 9)))
	rh = ih + 4
	H = int(HEAD + COLH + n * (rh + GAP) - GAP + PAD)
	rects, texts, hits, pics, slot = [], [], [], [], {}

	def rect(x0, y0, x1, y1, fill=None, ink=None, pic=0):
		rects.append((x0, y0, x1, y1, fill, ink, pic))

	def words(x, yc, t, ink):
		tw = text_w(comp, t)
		texts.append((x, H - yc - 5, t))
		rect(x - 1, yc - 11, x + tw + 2, yc + 11, None, ink)

	def button(x1, t, what, fill, ink):
		x0 = x1 - text_w(comp, t) - 20
		rect(x0, 9, x1, HEAD - 11, fill)
		words(x0 + 10, HEAD / 2 - 1, t, ink)
		hits.append((x0, 4, x1, HEAD - 6, what, 0))
		return x0 - 6

	rect(0, 0, TW, H, BG)
	x = TW - PAD
	for t, what in (('>', 'next'), ('<', 'prev')):
		x = button(x, t, what, BTN, TXT)
	x = button(x, 'STORE', 'store', AMB if armed else BTN, INK if armed else TXT)
	x = header_extra(comp, x, button)
	head = 'No sceneCTRL found' if not allnames else 'cueCTRL'
	if len(allnames) > MAXD:
		head = 'cueCTRL  (%d of %d shown)' % (MAXD, len(allnames))
	words(PAD, HEAD / 2 - 1, fit(comp, head, x - PAD - 10), TXT if allnames else AMB)

	colx = [round(PAD + NAMEW + GAP + k * (cw + GAP)) for k in range(len(names))]
	for k, name in enumerate(names):
		on = deck(comp, name).get('use', True)
		words(colx[k] + 2, HEAD + COLH / 2 - 3, fit(comp, label(comp, name), cw - 4),
			  AMB if ctrl(comp, name) is None else TXT if on else DIM)

	for i in range(1, n + 1):
		y0 = HEAD + COLH + (i - 1) * (rh + GAP)
		y1, yc = y0 + rh, y0 + rh / 2
		c = cue(comp, i)
		on, wt = i == cur, i == wait and blink(comp)
		edge = ACC if on else AMB if armed or wt else LINE
		b = 3 if on or wt else 1
		rect(PAD, y0, PAD + NAMEW, y1, edge)
		rect(PAD + b, y0 + b, PAD + NAMEW - b, y1 - b, ACC if on else AMB if wt else CELL if c else BG)
		ink = INK if on or wt else TXT if c and not cue_dim(comp, i) else DIM
		words(PAD + 9, yc, str(i), ink)
		nm = getattr(comp.par, 'Name%d' % i).eval()
		if nm:
			words(PAD + 32, yc, fit(comp, nm, NAMEW - 38), ink)
		for k, name in enumerate(names):
			x0 = colx[k]
			x1 = round(x0 + cw)
			v = int(c.get(name, 0)) if c else 0
			use = deck(comp, name).get('use', True)
			rect(x0, y0, x1, y1, ACC if on and v and use else LINE)
			rect(x0 + 1 + on, y0 + 1 + on, x1 - 1 - on, y1 - 1 - on, CELL if v else BG)
			if not v:
				if c:
					words(x0 + cw / 2 - text_w(comp, '-') / 2, yc, '-', DIM)
				continue
			t, there = thumb_of(ctrl(comp, name), v)
			px = round(x0 + (cw - iw) / 2)
			if t:
				if t not in slot and len(pics) < ACOLS * AROWS:
					slot[t] = len(pics)
					pics.append(t)
				if t in slot:
					rect(px, y0 + 2, px + iw, y0 + 2 + ih, None, None, slot[t] + 1)
			tag = str(v) if there else '%d empty' % v
			if not use:
				tag += ' off'
			tw = text_w(comp, tag)
			rect(x0 + 2, y1 - 21, x0 + tw + 12, y1 - 2, BG)
			words(x0 + 7, y1 - 11, tag, AMB if not there else TXT if use else DIM)
		hits.append((PAD, y0, TW - PAD, y1, 'go', i))

	s['hits'], s['H'] = hits, H
	key = (H, tuple(texts))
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
		put(ts.const1value, H)
		put(ts.const2value, len(rects))
		ts.const3value = (ts.const3value.eval() + 1) % 100000
	if update_atlas(comp, pics):
		ts.const4value = (ts.const4value.eval() + 1) % 100000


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
				toggle_auto(comp)
			else:
				step(comp, 1 if what == 'next' else -1)
			draw(comp)
			return


_review_1 = review


def review(comp, full=True):
	_review_1(comp, full)
	draw(comp)


_tick_1 = tick


def tick(comp, frame):
	_tick_1(comp, frame)
	s = state(comp)
	if s.get('wait') is not None and frame % 10 == 0:
		draw(comp)                               # el cue que espera parpadea
	elif frame % 15 == 0 and s.get('look') != look_key(comp):
		draw(comp)


_on_start_1 = on_start


def on_start(comp):
	s = state(comp)
	for k in ('tkey', 'tarr', 'atlas'):
		s.pop(k, None)
	_on_start_1(comp)
'''
t = ut.text
if MARK in t:
	t = t[:t.index(MARK)]
ut.text = t.rstrip() + chr(10) * 3 + UTIL

# ---------------------------------------------------------------------------
# 2. Red del tile
# ---------------------------------------------------------------------------
X = 300
ts = make(constantCHOP, 'tile_size', X, 300)
CH = ('w', 'h', 'n', 'tick', 'pics')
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
			 ('font', 'Arial'), ('bold', True), ('fontsizexunit', 'pixels'), ('fontsizex', 15), ('keepfontratio', True),
			 ('alignx', 'left'), ('aligny', 'bottom'), ('fontcolorr', 1), ('fontcolorg', 1), ('fontcolorb', 1),
			 ('fontalpha', 1), ('bgcolorr', 0), ('bgcolorg', 0), ('bgcolorb', 0), ('bgalpha', 0)):
	setpar(tt, n, v)
tg = make(glslTOP, 'tile_glsl', X + 525, 100)
for k, o in enumerate((td_, tt, th)):
	connect(tg, k, o)
sh = text_dat('tile_shader', X + 525, 230, '''// tile. Entrada 0 = rects (N x 3: fila 0 caja x0 y0 x1 y1 en px, y hacia abajo; fila 1 relleno, alfa 2 = miniatura nº r;
// fila 2 tinta del texto). Entrada 1 = textos en blanco. Entrada 2 = atlas 8 x 16 de miniaturas. El último rect manda.
uniform float uN;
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
				q = clamp(vec2(q.x, 1.0 - q.y), 0.006, 0.994);
				c = textureLod(sTD2DInputs[2], (vec2(float(j - (j / 8) * 8), float(j / 8)) + q) / vec2(8.0, 16.0), 0.0).rgb;
			} else if (f.a > 0.0) c = f.rgb;
			if (k.a > 0.0) ink = k.rgb;
		}
	}
	c = mix(c, ink, texture(sTD2DInputs[1], vUV.st).a);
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
tg.seq.vec.numBlocks = 1
setpar(tg, 'vec0name', 'uN')
setexpr(tg, 'vec0valuex', "op('tile_size')['n']")
nt = make(nullTOP, 'null_tile', X + 700, 100)
connect(nt, 0, tg)
tl = make(containerCOMP, 'tile', X + 875, 100)
setexpr(tl, 'w', "op('tile_size')['w']")
setexpr(tl, 'h', "op('tile_size')['h']")
setpar(tl, 'top', 'null_tile')
setpar(tl, 'topfill', 'best')
setpar(tl, 'bgalpha', 1)
pc = make(panelexecuteDAT, 'tile_click', X + 875, -50)
pc.text = '''# tile_click: un clic en el tile (fila de un cue, Store, Prev, Next)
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

p = comp.par.Version
p.readOnly = False
p.default = p.val = VERSION
p.readOnly = True
b2 = comp.op('build2')
if b2 is not None:
	b2.nodeX, b2.nodeY = -900, 150
comp.clearScriptErrors(recurse=True)
comp.op('list_exec').cook(force=True)
ut.module.on_start(comp)
print('build2: hecho,', comp.par.Info.eval())
