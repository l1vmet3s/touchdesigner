# powerCTRL — build2: tile clicable y coste de cada módulo (fase 2)
# Ejecutar DENTRO del COMP, DESPUÉS de build1 (build1 rehace util: tras re-ejecutarlo, re-ejecutar este) y antes de
# build4 (build2 corta el util en su marca y se lleva lo de build4: después, build4 otra vez). Idempotente.
#
#   util.apply → tile_draw (APPLY_HOOKS): textos en tile_spec, rectángulos en el estado, tamaño en tile_size
#   tile_exec (Execute, onFrameEnd) → util.cost_tick: cada 60 frames mide un frame de cada módulo despierto
#   tile_data (Script TOP: N rects × 3 texels: caja, relleno, tinta del texto) + tile_txt (Text TOP, blanco)
#     → tile_glsl (rellenos y textos coloreados por zona) → null_tile → tile (Container, clics) = opviewer
#   tile_click (Panel Execute sobre tile, lselect) → util.tile_click: escena, fila (Awake), All On
#
#   Arriba la escena activa y lo que se ahorra; una fila de botones de escena (Manual + 1…N); una fila por módulo
#   (LED, nombre, estado, coste en ms) que despierta / duerme al pulsarla; abajo All On y el resumen.

comp = me.parent()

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

# ---------------------------------------------------------------------------
# 1. util: maqueta del tile, coste por módulo y clics (se corta en la marca al re-ejecutar)
# ---------------------------------------------------------------------------
MARK = '# ---- build2: tile ----'
UTIL2 = MARK + '''
import numpy as np

TW = 480                                         # ancho del tile (px)
HEAD, SCN, ROWH, FOOT, PAD = 44, 44, 32, 48, 12
BG = (0.07, 0.07, 0.07)
ROWBG = (0.105, 0.105, 0.105)
BTN = (0.16, 0.16, 0.16)
LINE = (0.22, 0.22, 0.22)
ACC = (0.863, 1.0, 0.18)                         # flúor de la librería (#dcff2e)
INK = (0.05, 0.05, 0.05)
TXT = (0.92, 0.92, 0.92)
DIM = (0.5, 0.5, 0.5)
OFF = (0.3, 0.3, 0.3)
AMB = (1.0, 0.68, 0.0)
ERR = (1.0, 0.4, 0.33)
DOT = '  ' + chr(183) + '  '
MINUS = chr(8722)


def tstate(comp):
	s = state(comp)
	s.setdefault('tw', {})
	return s


def text_w(comp, t):
	cache = tstate(comp)['tw']
	if t not in cache:
		try:
			cache[t] = float(comp.op('tile_txt').evalTextSize(t)[0])
		except Exception:
			cache[t] = 8.0 * len(t)
		if len(cache) > 2000:
			cache.clear()
	return cache[t]


def fit(comp, t, w):
	if text_w(comp, t) <= w:
		return t
	while len(t) > 1 and text_w(comp, t + chr(8230)) > w:
		t = t[:-1]
	return t + chr(8230)


# ---- coste: cada 60 frames, un frame de cada módulo que cocina (CPU + GPU de sus OPs, sin COMPs: no se cuenta dos veces)
# In / Select: solo CPU. Su reloj de GPU abarca la cocción del módulo de arriba cuando son los primeros en pedirle
# la imagen (la GPU parada esperando a la CPU de ese módulo): gridGEN → mixer6MIX/in3 sumaba ~11 ms que no eran del mixer.
NOGPU = ('in', 'select')
def cost_tick(comp, frame):
	s = tstate(comp)
	ph = s.get('cphase')
	if ph is None:
		if frame % 60 != 0:
			return
		mods = []
		for k, path, how, awake, why in s.get('res', []):
			o = op(path) if path else None
			if o is not None and o.allowCooking:
				ops = [x for x in o.findChildren() if not x.isCOMP]
				mods.append((path, ops, [x.totalCooks for x in ops]))
		s['cphase'] = (frame, mods)
		return
	f0, mods = ph
	if frame == f0:
		return
	s['cphase'] = None
	costs = dict(comp.fetch('pw_cost', {}))
	man = comp.fetch('pw_managed', {})
	for path, ops, counts in mods:
		ms = 0.0
		try:
			for x, c in zip(ops, counts):
				if x.totalCooks != c:
					ms += x.cpuCookTime + (0.0 if x.type in NOGPU else x.gpuCookTime)
		except Exception:
			continue                             # un OP borrado entre los dos frames
		e = dict(costs.get(path, {}))
		kind = 'byp' if man.get(path, {}).get('how') == 'bypass' else 'full'
		hist = (list(e.get(kind + '_s', [])) + [ms])[-5:]   # mediana de las 5 últimas: sin los picos (compilar un shader)
		e[kind + '_s'] = hist
		if len(hist) >= 3:
			e[kind] = sorted(hist)[len(hist) // 2]
		costs[path] = e
	comp.store('pw_cost', costs)
	tile_draw(comp)


def cost_text(comp, path, how, awake):
	e = comp.fetch('pw_cost', {}).get(path, {})
	full, byp = e.get('full'), e.get('byp')
	if awake:
		return ('%.1f ms' % full) if full is not None else chr(8212), 0.0
	if how == 'sleep':
		return (MINUS + '%.1f ms' % full, full) if full is not None else (MINUS + ' ms', 0.0)
	if byp is not None and full is not None:
		return '%.1f ms  (%s%.1f)' % (byp, MINUS, max(0.0, full - byp)), max(0.0, full - byp)
	return ('%.1f ms' % byp) if byp is not None else chr(8212), 0.0


# ---- enganches del tile que redefine build4 (avisos de consumo); aquí no hacen nada
def cost_ink(comp, path, how, awake):
	return DIM


def row_extra(comp, path, how, awake, yc, ctext, label):
	return


def extra_h(comp, rows):
	return 0


def extra_draw(comp, rows, y0, rect, label):
	return


# ---- maqueta: rects (y hacia abajo) con relleno y tinta del texto; textos para el Text TOP (y desde abajo)
def tile_draw(comp):
	s = tstate(comp)
	res = s.get('res', [])
	rows = [r for r in res if r[1] is not None or (r[4] and r[4] != 'empty')]
	n = max(1, len(rows))
	XH = extra_h(comp, rows)
	H = HEAD + SCN + n * ROWH + 8 + XH + FOOT
	rects, texts, hits = [], [], []

	def rect(x0, y0, x1, y1, fill=None, ink=None):
		rects.append((x0, y0, x1, y1, fill, ink))

	def label(x, yc, t, ink=TXT, right=False):
		w = text_w(comp, t)
		x0 = x - w if right else x
		texts.append((x0, H - yc - 5, t))
		rect(x0 - 1, yc - 10, x0 + w + 2, yc + 10, None, ink)

	rect(0, 0, TW, H, BG)
	# cabecera: escena activa y ahorro
	sc = cur_scene(comp)
	scene = 'MANUAL' if sc == 0 else (getattr(comp.par, 'Scenename%d' % sc).eval() or 'Scene %d' % sc)
	label(PAD, HEAD / 2, 'powerCTRL', DIM)
	if not comp.par.Enable.eval():
		label(PAD + 96, HEAD / 2, 'ENABLE OFF ' + chr(183) + ' all awake', AMB)
	else:
		label(PAD + 96, HEAD / 2, fit(comp, scene, 200), TXT)
	saving = 0.0
	ctexts = []
	for r in rows:
		k, path, how, awake, why = r
		t, sv = cost_text(comp, path, how, awake) if path else ('', 0.0)
		saving += sv
		ctexts.append(t)
	if saving > 0.05:
		label(TW - PAD, HEAD / 2, 'saving ' + chr(8776) + ' %.1f ms' % saving, ACC, right=True)
	rect(0, HEAD - 1, TW, HEAD, LINE)
	# escenas: Manual + 1…N
	ns = int(comp.par.Scenes.eval())
	nb = ns + 1
	gap = 6
	bw = (TW - 2 * PAD - gap * (nb - 1)) / nb
	y0, y1 = HEAD + 8, HEAD + SCN - 4
	for i in range(nb):
		x0 = PAD + i * (bw + gap)
		x1 = x0 + bw
		on = (i == sc)
		rect(x0, y0, x1, y1, ACC if on else BTN)
		if i == 0:
			t = 'Manual'
		else:
			nm = getattr(comp.par, 'Scenename%d' % i).eval() or 'Scene %d' % i
			t = '%d %s' % (i, nm) if nm != 'Scene %d' % i else str(i)
		t = fit(comp, t, bw - 10)
		label(x0 + (bw - text_w(comp, t)) / 2, (y0 + y1) / 2, t, INK if on else TXT)
		hits.append((x0, y0, x1, y1, 'scene', i))
	# módulos
	top = HEAD + SCN + 4
	if not rows:
		label(PAD, top + ROWH / 2, 'No modules: Add Module on the Modules page', DIM)
	for j, r in enumerate(rows):
		k, path, how, awake, why = r
		ya, yb = top + j * ROWH + 1, top + (j + 1) * ROWH - 1
		yc = (ya + yb) / 2
		rect(PAD, ya, TW - PAD, yb, ROWBG)
		name = getattr(comp.par, 'Mod%dtarget' % k).eval()
		if path is None:
			word, led, nink = (why or '').split(':')[0].upper(), ERR, DIM
		elif how == 'none':
			word, led, nink = ('PROTECTED' if why.startswith('protected') else 'AWAKE'), ACC, TXT
			if why and not why.startswith('protected'):
				word = 'NO REST'
		elif awake:
			word, led, nink = 'AWAKE', ACC, TXT
		elif how == 'sleep':
			word, led, nink = 'ASLEEP', OFF, DIM
		else:
			word, led, nink = 'BYPASS', AMB, TXT
		rect(PAD + 10, yc - 6, PAD + 22, yc + 6, led)
		label(PAD + 32, yc, fit(comp, name, 180), nink)
		label(PAD + 228, yc, word, led if word not in ('ASLEEP',) else DIM)
		if ctexts[j]:
			label(TW - PAD - 10, yc, ctexts[j], cost_ink(comp, path, how, awake), right=True)
			row_extra(comp, path, how, awake, yc, ctexts[j], label)
		if path is not None and how != 'none':
			hits.append((PAD, ya, TW - PAD, yb, 'row', k))
	if XH:
		extra_draw(comp, rows, top + n * ROWH + 4, rect, label)
	# pie: All On y resumen
	fy0, fy1 = H - FOOT + 8, H - 10
	rect(0, H - FOOT, TW, H - FOOT + 1, LINE)
	rect(PAD, fy0, PAD + 104, fy1, BTN)
	label(PAD + (104 - text_w(comp, 'ALL ON')) / 2, (fy0 + fy1) / 2, 'ALL ON', TXT)
	hits.append((PAD, fy0, PAD + 104, fy1, 'allon', 0))
	na = sum(1 for r in rows if r[1] and r[3])
	nz = sum(1 for r in rows if r[1] and not r[3] and r[2] == 'sleep')
	nby = sum(1 for r in rows if r[1] and not r[3] and r[2] == 'bypass')
	label(TW - PAD, (fy0 + fy1) / 2, '%d awake%s%d asleep%s%d bypass' % (na, DOT, nz, DOT, nby), DIM, right=True)

	# escribir solo lo que cambia
	s['hits'] = hits
	s['H'] = H
	key = tuple(texts)
	if s.get('tkey') != key:
		s['tkey'] = key
		d = comp.op('tile_spec')
		d.clear()
		d.appendRow(['x', 'y', 'text'])
		for x, y, t in texts:
			d.appendRow(['%.1f' % x, '%.1f' % y, t])
	arr = np.zeros((3, max(1, len(rects)), 4), dtype=np.float32)
	for i, (x0, y0, x1, y1, fill, ink) in enumerate(rects):
		arr[0, i] = (x0, y0, x1, y1)
		if fill is not None:
			arr[1, i] = (fill[0], fill[1], fill[2], 1.0)
		if ink is not None:
			arr[2, i] = (ink[0], ink[1], ink[2], 1.0)
	old = s.get('tarr')
	if old is None or old.shape != arr.shape or not np.array_equal(old, arr):
		s['tarr'] = arr
		ts = comp.op('tile_size')
		if ts.par.const1value.eval() != H:
			ts.par.const1value = H
		if ts.par.const2value.eval() != len(rects):
			ts.par.const2value = len(rects)
		ts.par.const3value = (ts.par.const3value.eval() + 1) % 100000


def tile_array(comp):
	a = tstate(comp).get('tarr')
	return a if a is not None else np.zeros((3, 1, 4), dtype=np.float32)


def tile_click(comp, u, v):
	s = tstate(comp)
	H = s.get('H')
	if not H:
		return
	x, y = u * TW, (1.0 - v) * H
	for x0, y0, x1, y1, kind, arg in s.get('hits', []):
		if x0 <= x < x1 and y0 <= y < y1:
			if kind == 'scene':
				if arg == 0:
					comp.par.Scene.val = 'manual'
				else:
					go_scene(comp, arg)
			elif kind == 'row':
				p = getattr(comp.par, 'Mod%dawake' % arg)
				p.val = not bool(p.eval())
			elif kind == 'allon':
				all_on(comp)
			schedule(comp)
			return


if tile_draw not in APPLY_HOOKS:
	APPLY_HOOKS.append(tile_draw)
'''
u = comp.op('util')
txt = u.text
if MARK in txt:
	txt = txt[:txt.index(MARK)]
u.text = txt.rstrip() + '\n\n' + UTIL2

# ---------------------------------------------------------------------------
# 2. Red del tile
# ---------------------------------------------------------------------------
X0 = 300
ts = make(constantCHOP, 'tile_size', X0, 300)    # w, h, nº de rects, tick (cambia al redibujar)
try:
	ts.seq.const.numBlocks = 4
except Exception as e:
	print('build2: AVISO, numBlocks de tile_size:', e)
for i, (n, v) in enumerate((('w', 480), ('h', 180), ('n', 1), ('tick', 0))):
	setpar(ts, 'const%dname' % i, n)
	if i < 3 or ts.par['const%dvalue' % i].eval() == 0:
		setpar(ts, 'const%dvalue' % i, v)

TCB = '''# powerCTRL: rects del tile (util.tile_array) a la textura; solo cocina cuando cambia tile_size (tick)
def onSetupParameters(scriptOp):
	return

def onPulse(par):
	return

def onCook(scriptOp):
	scriptOp.parent().op('tile_size')['tick'].eval()
	scriptOp.copyNumpyArray(scriptOp.parent().op('util').module.tile_array(scriptOp.parent()))
	return
'''
tcb = make(textDAT, 'tile_data_callbacks', X0 + 175, 450)
tcb.par.language = 'python'
tcb.text = TCB
td_ = make(scriptTOP, 'tile_data', X0 + 175, 300)
setpar(td_, 'callbacks', 'tile_data_callbacks')
for d in list(td_.docked):
	if d is not tcb:
		d.destroy()
tcb.dock = td_
setpar(td_, 'format', 'rgba32float')

sp = make(tableDAT, 'tile_spec', X0, 150)
if sp.numRows == 0:
	sp.appendRow(['x', 'y', 'text'])
tt = make(textTOP, 'tile_txt', X0 + 175, 150)
setpar(tt, 'specdat', 'tile_spec')
setpar(tt, 'text', '')
setpar(tt, 'outputresolution', 'custom')
setexpr(tt, 'resolutionw', "op('tile_size')['w']")
setexpr(tt, 'resolutionh', "op('tile_size')['h']")
setpar(tt, 'format', 'rgba8fixed')
setpar(tt, 'font', 'Arial')
setpar(tt, 'bold', True)
setpar(tt, 'fontsizexunit', 'pixels')
setpar(tt, 'fontsizex', 15)
setpar(tt, 'keepfontratio', True)
setpar(tt, 'alignx', 'left')
setpar(tt, 'aligny', 'bottom')
for n, v in (('fontcolorr', 1.0), ('fontcolorg', 1.0), ('fontcolorb', 1.0), ('fontalpha', 1.0),
			 ('bgcolorr', 0.0), ('bgcolorg', 0.0), ('bgcolorb', 0.0), ('bgalpha', 0.0)):
	setpar(tt, n, v)

TILE = '''// powerCTRL: tile. Entrada 0 = rects (N x 3: fila 0 caja x0 y0 x1 y1 en px con y hacia abajo, fila 1 relleno,
// fila 2 tinta del texto; alfa 0 = no cambia), entrada 1 = textos en blanco (Text TOP). El último rect manda.
uniform vec4 uN;    // x: nº de rects
out vec4 fragColor;
void main() {
	vec2 R = uTDOutputInfo.res.zw;
	vec2 p = vUV.st * R;
	float yd = R.y - p.y;
	vec3 c = vec3(0.07);
	vec3 ink = vec3(0.92);
	int n = int(uN.x + 0.5);
	for (int i = 0; i < n; i++) {
		vec4 r = texelFetch(sTD2DInputs[0], ivec2(i, 0), 0);
		if (p.x >= r.x && p.x < r.z && yd >= r.y && yd < r.w) {
			vec4 f = texelFetch(sTD2DInputs[0], ivec2(i, 1), 0);
			vec4 k = texelFetch(sTD2DInputs[0], ivec2(i, 2), 0);
			if (f.a > 0.0) c = f.rgb;
			if (k.a > 0.0) ink = k.rgb;
		}
	}
	vec4 t = texture(sTD2DInputs[1], vUV.st);
	c = mix(c, ink, t.a);
	fragColor = TDOutputSwizzle(vec4(c, 1.0));
}
'''
tg = make(glslTOP, 'tile_glsl', X0 + 350, 150)
connect(tg, 0, td_)
connect(tg, 1, tt)
tsh = make(textDAT, 'tile_shader', X0 + 350, 300)
tsh.par.language = 'glsl'
tsh.text = TILE
tsh.dock = tg
setpar(tg, 'pixeldat', 'tile_shader')
for d in list(tg.docked):
	if d is not tsh:
		d.destroy()
setpar(tg, 'pixeldat', 'tile_shader')
setpar(tg, 'format', 'rgba8fixed')
setpar(tg, 'outputresolution', 'custom')
setexpr(tg, 'resolutionw', "op('tile_size')['w']")
setexpr(tg, 'resolutionh', "op('tile_size')['h']")
setpar(tg, 'inputfiltertype', 'nearest')
tg.seq.vec.numBlocks = 1
setpar(tg, 'vec0name', 'uN')
setexpr(tg, 'vec0valuex', "op('tile_size')['n']")
for cn in 'yzw':
	setpar(tg, 'vec0value' + cn, 0)

nt = make(nullTOP, 'null_tile', X0 + 525, 150)
connect(nt, 0, tg)

tl = make(containerCOMP, 'tile', X0 + 700, 150)
setexpr(tl, 'w', "op('tile_size')['w']")
setexpr(tl, 'h', "op('tile_size')['h']")
setpar(tl, 'top', 'null_tile')
setpar(tl, 'topfill', 'best')
setpar(tl, 'bgalpha', 1)

CLICK = '''# tile_click: un clic en el tile (escena, fila, All On)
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
pc = make(panelexecuteDAT, 'tile_click', X0 + 700, 0)
pc.text = CLICK
setpar(pc, 'panels', 'tile')
setpar(pc, 'panelvalue', 'lselect')
setpar(pc, 'offtoon', True)
setpar(pc, 'ontooff', False)
setpar(pc, 'whileon', False)
setpar(pc, 'whileoff', False)
setpar(pc, 'valuechange', False)
setpar(pc, 'active', True)

TEX = '''# tile_exec: coste de los módulos (util.cost_tick: un frame de cada 60)
def onFrameEnd(frame):
	op('util').module.cost_tick(me.parent(), frame)
	return

def onStart():
	return

def onCreate():
	return

def onExit():
	return

def onFrameStart(frame):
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
te = make(executeDAT, 'tile_exec', X0 + 525, 0)
te.text = TEX
setpar(te, 'frameend', True)
setpar(te, 'framestart', False)
setpar(te, 'active', True)

comp.par.opviewer = './tile'
b = comp.op('build2')
if b is not None:
	b.nodeX, b.nodeY = -900, 150

comp.clearScriptErrors(recurse=True)
m = u.module
m.apply(comp)                                    # apply → tile_draw
print('build2: hecho')
