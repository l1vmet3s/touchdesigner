# loopFX — build1: buffer y loop a tempo (fase 1)
# Ejecutar DENTRO del COMP (Text DAT build1 → Run Script). Idempotente: crea los parámetros que faltan y actualiza
# los que existen (no destruye páginas: conserva los valores).
#
#   in1 → buf_in (resolución del buffer: Full / Half / Quarter) → cache (Cache TOP: graba mientras no hay loop;
#         se congela al empezar el loop; Max Buffer beats)
#   cache → sel_a (frame del loop) ┐
#   cache → sel_b (frame del fundido) ┴→ seam (Cross: fundido en el corte del loop, a la resolución de in1)
#   in1 ┐
#   seam ┴→ loop_sw (Switch: 0 directo, 1 loop) → null_fx → cross1 (Dry/Wet) → switch1 (Bypass) → out1
#   tempo: beat_rate → beat_speed / beat_lib (libclock) → beat_src → null_beats
#
#   util.state(): máquina de estados una vez por frame (estado en un dict del módulo, no en el storage: escribirlo
#   desde una expresión crea bucles de dependencias). Loop On → se arma; empieza en el siguiente golpe de la
#   rejilla de Quantize (o ya); al empezar, el buffer deja de grabar y el loop reproduce los últimos Length beats
#   (antes de Start Offset) a tempo: Forward / Reverse / Ping-Pong, Speed ×½ / ×1 / ×2. Loop Off → directo.

comp = me.parent()
VERSION = '1.0.0'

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
	return o

def connect(dst, idx, src):
	ic = dst.inputConnectors[idx]
	if ic.connections and ic.connections[0].owner != src:
		ic.disconnect()
	if not ic.connections:
		ic.connect(src)

# Parámetros: se crean si faltan y se actualizan si existen (sin destruir páginas, #342)
def page(name):
	for x in comp.customPages:
		if x.name == name:
			return x
	return comp.appendCustomPage(name)

def _get(name, create):
	p = getattr(comp.par, name, None)
	if p is not None:
		return p, False
	return create()[0], True

def num(pg, kind, name, label, default, lo, hi, clamp=(True, False)):
	p, new = _get(name, lambda: (pg.appendInt if kind == 'i' else pg.appendFloat)(name, label=label))
	p.label = label
	p.default = default
	p.min = p.normMin = lo
	p.max = p.normMax = hi
	p.clampMin, p.clampMax = clamp
	if new:
		p.val = default
	return p

def menu(pg, name, label, names, labels, default):
	p, new = _get(name, lambda: pg.appendMenu(name, label=label))
	p.label = label
	p.menuNames, p.menuLabels = names, labels
	p.default = default
	if new or str(p.eval()) not in names:
		p.val = default
	return p

def toggle(pg, name, label, default):
	p, new = _get(name, lambda: pg.appendToggle(name, label=label))
	p.label = label
	p.default = default
	if new:
		p.val = default
	return p

def text(pg, name, label, default):
	p, new = _get(name, lambda: pg.appendStr(name, label=label))
	p.label = label
	p.default = default
	if new:
		p.val = default
	return p

# ---------------------------------------------------------------------------
# 1. Parámetros
# ---------------------------------------------------------------------------
BEATS = (['0.0625', '0.125', '0.25', '0.5', '1', '2', '4', '8'], ['1/16', '1/8', '1/4', '1/2', '1', '2', '4', '8'])

pg = page('Loop')
toggle(pg, 'Loop', 'Loop', False)
menu(pg, 'Length', 'Length (beats)', BEATS[0], BEATS[1], '1')
menu(pg, 'Direction', 'Direction', ['forward', 'reverse', 'pingpong'], ['Forward', 'Reverse', 'Ping-Pong'], 'forward')
menu(pg, 'Speed', 'Speed', ['0.5', '1', '2'], ['x1/2 (half-time)', 'x1', 'x2 (double-time)'], '1')
menu(pg, 'Quantize', 'Quantize Start', ['off'] + BEATS[0][:6], ['Off (now)'] + BEATS[1][:6], '1')
num(pg, 'f', 'Startoffset', 'Start Offset (beats back)', 0.0, 0.0, 4.0, (True, False))
num(pg, 'f', 'Seam', 'Seam Blend (fraction of the loop)', 0.1, 0.0, 0.5, (True, True))

pg = page('Buffer')
num(pg, 'i', 'Maxbuffer', 'Max Buffer (beats)', 4, 1, 16, (True, True))
menu(pg, 'Bufres', 'Buffer Resolution', ['full', 'half', 'quarter'], ['Full', 'Half', 'Quarter'], 'half')
p = text(pg, 'Bufinfo', 'Buffer', '')
p.readOnly = True

pg = page('Tempo')
menu(pg, 'Sync', 'Tempo Sync', ['timeline', 'manual', 'free'], ['Timeline Tempo', 'Manual BPM', 'Free (1 beat = 1 s)'], 'timeline')
num(pg, 'f', 'Bpm', 'Manual BPM', 120.0, 40.0, 200.0)
comp.par.Bpm.enableExpr = "me.par.Sync == 'manual'"

pg = page('FX')
num(pg, 'f', 'Drywet', 'Dry/Wet', 1.0, 0.0, 1.0, (True, True))
toggle(pg, 'Bypass', 'Bypass', False)

pg = page('About')
for name, label, val in (('Version', 'Version', VERSION), ('Module', 'Module', 'loopFX · Módulo 39 · FX'),
						 ('Docs', 'Docs', 'docs/modulos/loopFX_documentacion.md')):
	p = text(pg, name, label, val)
	p.readOnly = False
	p.val = val
	p.readOnly = True
try:
	order = ['Loop', 'Roll', 'Slicer', 'Tape', 'Scrub', 'Audio', 'Buffer', 'Tempo', 'FX', 'About']
	comp.sortCustomPages(*[n for n in order if n in [x.name for x in comp.customPages]])
except Exception as e:
	print('build1: AVISO, no pude ordenar páginas:', e)
print('build1: parámetros OK')

# ---------------------------------------------------------------------------
# 2. util
# ---------------------------------------------------------------------------
UTIL = '''# util de loopFX: tempo, tamaño del buffer y la máquina de estados del loop (una vez por frame).
# Índices del Cache: 0 = el frame más nuevo, -k = k frames antes. Con el loop activo el Cache no graba, así que
# el más nuevo es el último frame antes de empezar.
import math
import random

STATE = {}                                      # por ruta del COMP (no en su storage: bucle de dependencias)


def rate(comp):
	"""Beats por segundo; lo integra beat_speed (sin saltos al cambiar el tempo)."""
	p = comp.par
	mode = p.Sync.eval()
	if mode == 'manual':
		return max(p.Bpm.eval(), 1.0) / 60.0
	if mode == 'free':
		return 1.0
	t = op('/local/time')
	try:
		return float(t.par.tempo.eval()) / 60.0 if t is not None else float(comp.time.tempo) / 60.0
	except Exception:
		return 2.0


def beats(comp):
	n = comp.op('null_beats')
	return float(n[0].eval()) if n is not None and n.numChans else 0.0


def fps():
	return max(float(project.cookRate), 1.0)


def cache_frames(comp):
	"""Frames del buffer: Max Buffer beats al tempo actual, redondeado a 30 (cambiarlo vacía el Cache)."""
	f = float(comp.par.Maxbuffer.eval()) / max(rate(comp), 0.1) * fps()
	return int(max(30, math.ceil(f / 30.0) * 30))


def buf_info(comp):
	n = cache_frames(comp)
	w = comp.op('buf_in')
	mb = (w.width * w.height * 4 * n / 1e6) if w is not None else 0.0
	return '%d frames  ·  %d × %d  ·  ~%d MB' % (n, w.width if w else 0, w.height if w else 0, round(mb))


def pv(comp, name, default):
	p = getattr(comp.par, name, None)
	return p.eval() if p is not None else default


def _new():
	return {'f': -1, 'lastb': None, 'rec': 0, 'key': None,
			'armed': False, 'active': False, 'b0': 0.0, 'pos': 0.0, 'ago': 0,
			'roll': False, 'rb0': 0.0, 'rpos': 0.0,
			'frz': False, 'frz_ago': 0,
			'tape': 0, 'tb': 0.0, 'lag': 0.0, 'v': 1.0,
			'hits': 0, 'hitc': 0, 'hit_t': -1e9, 'roll_until': -1.0, 'frz_until': -1.0,
			'out': (0, 0, 0.0, False, True)}


def _grid(b, q):
	return b if q in ('off', 0, 0.0) else math.ceil(b / float(q) - 1e-6) * float(q)


def _slice(comp, st, pc, cycle):
	"""Slicer: reordena los trozos del contenido (Random con semilla por ciclo, Reverse Slices, Stutter)."""
	S = int(pv(comp, 'Slices', '4'))
	j = min(S - 1, int(pc * S))
	fr = pc * S - j
	mode = pv(comp, 'Slicemode', 'random')
	if mode == 'reverse':
		return (j + (1.0 - fr)) / S
	if mode == 'stutter':
		return ((j // 2) * 2 + fr) / S if S > 1 else pc
	seed = int(pv(comp, 'Slicerseed', 0)) + (int(cycle) if pv(comp, 'Slicernew', 'cycle') == 'cycle' else 0)
	perm = list(range(S))
	random.Random(seed).shuffle(perm)
	return (perm[j] + fr) / S


def state(comp):
	"""(índice A, índice B, fundido B, ver el buffer, grabar) del frame; una vez por frame.
	Prioridad: Scrub > Freeze > Roll > Loop (con Slicer). Tape Stop / Start frena o arranca lo que suene (el loop
	o, sin loop, la imagen en directo, que entonces se reproduce desde el buffer con retraso creciente).
	`rec` = frames grabados de verdad (a 0 si cambian la resolución de la entrada o el tamaño del buffer)."""
	f = absTime.frame
	st = STATE.get(comp.path)
	if st is None:
		st = STATE[comp.path] = _new()
	if st['f'] == f:
		return st['out']
	df = f - st['f'] if 0 <= st['f'] < f else 1     # frames desde la última llamada
	st['f'] = f
	p = comp.par
	b = beats(comp)
	db = 0.0 if st['lastb'] is None else max(b - st['lastb'], 0.0)
	st['lastb'] = b
	bps = max(rate(comp), 1e-3)
	fr = fps()
	bi = comp.op('buf_in')
	size = cache_frames(comp)
	key = (bi.width, bi.height, size) if bi is not None else None
	if key != st['key']:
		st['key'] = key
		st['rec'] = 0
		st['active'] = st['armed'] = st['roll'] = st['frz'] = False
		st['lag'] = 0.0
	was_rec = st['out'][4]
	if was_rec:
		st['rec'] = min(st['rec'] + df, size)
	maxago = max(st['rec'] - 1, 0)

	# ---- Tape: factor de velocidad v (1 normal → 0 parado) ----
	T = max(float(pv(comp, 'Tapetime', 1.0)), 1e-3)
	if pv(comp, 'Tapestop', False):
		if st['tape'] != 1:
			st['tape'], st['tb'] = 1, b
		v = max(0.0, 1.0 - (b - st['tb']) / T)
	else:
		if st['tape'] == 1:
			st['tape'], st['tb'] = (2, b) if pv(comp, 'Tapestart', True) else (0, b)
		if st['tape'] == 2:
			v = min(1.0, (b - st['tb']) / T)
			if v >= 1.0:
				st['tape'] = 0
		else:
			v = 1.0
	st['v'] = v

	def out(ago, bago=None, w=0.0, show=True, rec=False):
		a = int(min(max(ago, 0), maxago))
		bb = a if bago is None else int(min(max(bago, 0), maxago))
		st['ago'] = a
		st['out'] = (-a, -bb, w, show, rec)
		return st['out']

	# ---- Scrub: un fader recorre el contenido del loop (o todo el buffer grabado) ----
	if pv(comp, 'Scrub', False):
		x = float(pv(comp, 'Scrubpos', 1.0))
		if st['active']:
			n = max(1, int(round(float(p.Length.eval()) / bps * fr)))
			off = int(round(float(p.Startoffset.eval()) / bps * fr))
			return out(off + (n - 1) - int(x * (n - 1)))
		return out(int((1.0 - x) * maxago))

	# ---- Freeze (también por golpe de audio durante Hit Hold) ----
	if pv(comp, 'Freeze', False) or b < st['frz_until']:
		if not st['frz']:
			st['frz'] = True
			st['frz_ago'] = st['ago'] if st['out'][3] else 0
		return out(st['frz_ago'])
	st['frz'] = False

	# ---- Roll: repite el último trozo de Roll Length; con Shrink se va acortando ----
	if pv(comp, 'Roll', False) or b < st['roll_until']:
		L0 = float(pv(comp, 'Rolllength', '0.25'))
		if not st['roll']:
			st['roll'] = True
			st['rb0'] = b
			st['rpos'] = 0.0
			st['rago0'] = st['ago'] if st['out'][3] else 0     # se rolla lo que se estaba viendo
		st['rpos'] += db * v
		L = L0
		if pv(comp, 'Rollshrink', True):
			every = max(int(pv(comp, 'Rollevery', 2)), 1)
			lmin = float(pv(comp, 'Rollmin', '0.0625'))
			t, L = st['rpos'], L0
			while t >= L * every and L / 2.0 >= lmin - 1e-9:
				t -= L * every
				L /= 2.0
			ph = (t % L) / L
		else:
			ph = (st['rpos'] % L) / L
		n = max(1, int(round(L / bps * fr)))
		n0 = max(1, int(round(L0 / bps * fr)))
		k = min(n - 1, int(ph * n))
		return out(st['rago0'] + (n0 - 1 - k))                  # el trozo empieza donde empezaba el primero
	st['roll'] = False

	# ---- Loop ----
	L = float(p.Length.eval())
	n = max(1, int(round(L / bps * fr)))
	off = int(round(float(p.Startoffset.eval()) / bps * fr))
	need = min(n + off, size)
	q = p.Quantize.eval()
	if not p.Loop.eval():
		st['armed'] = st['active'] = False
	elif not st['armed'] and not st['active']:
		st['b0'] = _grid(b, q)
		st['armed'] = True
	if st['armed'] and not st['active'] and b >= st['b0'] - 1e-6:
		if st['rec'] >= need:
			st['armed'] = False
			st['active'] = True
			st['pos'] = (b - st['b0'])
		else:
			st['b0'] = _grid(b + 1e-3, q)
	if st['active']:
		st['pos'] += db * float(p.Speed.eval()) * v
		cyc = st['pos'] / L
		ph = cyc % 1.0
		d = p.Direction.eval()
		if d == 'reverse':
			pc = 1.0 - ph
		elif d == 'pingpong':
			t = cyc % 2.0
			pc = t if t < 1.0 else 2.0 - t
		else:
			pc = ph
		sl = bool(pv(comp, 'Slicer', False))
		if sl:
			pc = _slice(comp, st, pc, math.floor(cyc))
		k = min(n - 1, int(pc * n))
		ago = off + (n - 1 - k)
		s = float(p.Seam.eval())
		if s > 0.0 and d != 'pingpong' and not sl and ph > 1.0 - s:
			w = (ph - (1.0 - s)) / s
			cand = ago + n if d == 'forward' else ago - n
			if 0 <= cand <= maxago:
				return out(ago, cand, w)
		return out(ago)

	# ---- Directo (con Tape: retraso creciente mientras frena; al acabar el arranque vuelve al directo) ----
	if v < 1.0 or st['lag'] > 0.0:
		if v >= 1.0 and st['tape'] == 0:
			st['lag'] = 0.0
			return out(0, show=False, rec=True)
		if v > 0.0:
			st['lag'] += df * (1.0 - v)
		return out(st['lag'], rec=v > 0.0)
	return out(0, show=False, rec=True)


def on_hit_extra(comp):
	"""Desde audiomod.on_hit (1.1: audio común; audiomod ya cuenta el golpe: CHOP hit, Hits, mínimo 0,12 s).
	Cada Hit Every golpes, Hit Action."""
	if not pv(comp, 'Audio', False):
		return
	st = STATE.get(comp.path)
	if st is None:
		st = STATE[comp.path] = _new()
	st['hitc'] += 1
	if st['hitc'] < max(int(pv(comp, 'Hitevery', 1)), 1):
		return
	st['hitc'] = 0
	b = beats(comp)
	act = pv(comp, 'Hitaction', 'retrigger')
	hold = float(pv(comp, 'Hithold', 0.5))
	if act == 'retrigger' and st['active']:
		st['pos'] = 0.0
	elif act == 'recapture' and st['active']:
		st['active'] = False
		st['armed'] = True
		st['b0'] = b
	elif act == 'roll':
		st['roll'] = False                         # vuelve a capturar desde este golpe
		st['roll_until'] = b + hold
	elif act == 'freeze':
		st['frz'] = False
		st['frz_until'] = b + hold
'''
ut = make(textDAT, 'util', -600, 450)
ut.par.language = 'python'
ut.text = UTIL
U = "op('util').module."
P = 'parent().par.'

# ---------------------------------------------------------------------------
# 3. Tempo (reloj común de la librería)
# ---------------------------------------------------------------------------
br = make(constantCHOP, 'beat_rate', -600, 300)
setpar(br, 'const0name', 'rate')
setexpr(br, 'const0value', U + 'rate(parent())')
bs = make(speedCHOP, 'beat_speed', -425, 300)
connect(bs, 0, br)
LIBCLOCK = '''# libclock: reloj común de la librería para Sync = Timeline.
# Un solo contador de beats en op('/').storage['lib_clock'] = {'frame', 'beats'}: lo avanza el
# primer módulo que lo lee en cada frame (beats += frames / cookRate × tempo / 60) y todos los
# módulos en Timeline leen el mismo valor → sus golpes coinciden. Integra el tempo: no salta al
# cambiarlo (beats = absTime × tempo saltaba 16,8 beats con +0,1 BPM tras horas abiertas).
# Se inserta en cada módulo con tools/splice_module.py (bloque LIBCLOCK); fuente: este archivo.
import math

BAR = 16.0         # Resync global: la fase 0 cae en un múltiplo de 16 beats (sirve a cualquier Every)


def tempo():
	t = op('/local/time')
	try:
		return float(t.par.tempo.eval())
	except Exception:
		return 120.0


def beats():
	"""Beats del reloj común. Lee absTime.frame siempre: la expresión que lo use se recalcula cada frame."""
	f = absTime.frame
	root = op('/')
	st = root.fetch('lib_clock', None, search=False)
	bpm = tempo()
	if not isinstance(st, dict) or 'frame' not in st or 'beats' not in st:
		st = {'frame': f, 'beats': 0.0}  # desde 0: los CHOPs guardan float32 (a 23 000 beats, pasos de 0,002)
	elif st['frame'] != f:
		df = f - st['frame']
		if df < 0 or df > 600:                   # reinicio del proyecto o salto raro: un frame
			df = 1
		st['beats'] += df / max(project.cookRate, 1.0) * bpm / 60.0
		st['frame'] = f
	root.store('lib_clock', st)
	return st['beats']


def held(comp, running):
	"""Para un Constant CHOP 'beat_lib': el reloj común mientras el módulo corre; con la animación
	parada (Animate / Play off) se queda en el último valor (guardado en el storage del módulo)."""
	if running:
		b = beats()
		comp.store('lib_hold', b)
		return b
	return comp.fetch('lib_hold', 0.0, search=False)


def resync():
	"""Fase 0 AHORA para todos los módulos en Timeline (salta al siguiente múltiplo de BAR)."""
	b = beats()
	st = op('/').fetch('lib_clock', None, search=False)
	st['beats'] = (math.floor(b / BAR) + 1.0) * BAR
	op('/').store('lib_clock', st)
'''
lcd = make(textDAT, 'libclock', -75, 420)
lcd.par.language = 'python'
lcd.text = LIBCLOCK
bl = make(constantCHOP, 'beat_lib', -425, 420)
setpar(bl, 'const0name', 'rate')
setexpr(bl, 'const0value', "op('libclock').module.held(parent(), op('beat_rate')[0].eval() > 0)")
bw = make(switchCHOP, 'beat_src', -250, 300)
connect(bw, 0, bs)
connect(bw, 1, bl)
setexpr(bw, 'index', "1 if parent().par.Sync.eval() == 'timeline' else 0")
nb = make(nullCHOP, 'null_beats', -75, 300)
connect(nb, 0, bw)

# ---------------------------------------------------------------------------
# 4. Imagen
# ---------------------------------------------------------------------------
S = U + 'state(parent())'
i1 = make(inTOP, 'in1', -600, 0)
bi = make(resolutionTOP, 'buf_in', -425, 0)     # un Null TOP no cambia de resolución aunque se le pida Half
connect(bi, 0, i1)
setexpr(bi, 'outputresolution', "{'full': 'useinput', 'half': 'half', 'quarter': 'quarter'}[%sBufres.eval()]" % P)
ca = make(cacheTOP, 'cache', -250, 0)
connect(ca, 0, bi)
setexpr(ca, 'cachesize', U + 'cache_frames(parent())')
setexpr(ca, 'active', S + '[4]')                 # graba en directo (y mientras Tape frena)
setpar(ca, 'step', 1)
setexpr(ca, 'alwayscook', 'not ' + P + 'Bypass')    # sin loop nadie tira del Cache: tiene que grabar igual
setpar(ca, 'outputindex', 0)
sa = make(cacheselectTOP, 'sel_a', -75, 75)
setpar(sa, 'cachetop', 'cache')
setexpr(sa, 'index', S + '[0]')
sb = make(cacheselectTOP, 'sel_b', -75, -75)
setpar(sb, 'cachetop', 'cache')
setexpr(sb, 'index', S + '[1]')
sm = make(crossTOP, 'seam', 100, 0)
connect(sm, 0, sa)
connect(sm, 1, sb)
setexpr(sm, 'cross', S + '[2]')
setpar(sm, 'extend', 'hold')                    # al ampliar el buffer (Half / Quarter) el borde no se vuelve transparente
setpar(sm, 'outputresolution', 'custom')
setexpr(sm, 'resolutionw', "op('in1').width")
setexpr(sm, 'resolutionh', "op('in1').height")
ls = make(switchTOP, 'loop_sw', 275, 0)
connect(ls, 0, i1)
connect(ls, 1, sm)
setexpr(ls, 'index', '1 if %s[3] else 0' % S)   # 1 = el buffer
nf = make(nullTOP, 'null_fx', 450, 0)
connect(nf, 0, ls)
cr = make(crossTOP, 'cross1', 625, 0)
connect(cr, 0, i1)
connect(cr, 1, nf)
setexpr(cr, 'cross', P + 'Drywet')
sw = make(switchTOP, 'switch1', 800, 0)
connect(sw, 0, cr)
connect(sw, 1, i1)
setexpr(sw, 'index', 'int(%sBypass)' % P)
o = make(outTOP, 'out1', 975, 0)
connect(o, 0, sw)
o.par.label = 'image'
comp.par.Bufinfo.readOnly = False
comp.par.Bufinfo.expr = "me.op('util').module.buf_info(me)"
comp.par.Bufinfo.mode = ParMode.EXPRESSION
comp.par.Bufinfo.readOnly = True
comp.par.opviewer = './out1'
comp.showCustomOnly = True
print('build1: hecho')
