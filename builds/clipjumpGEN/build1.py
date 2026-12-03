# clipjumpGEN — build1: clips de una carpeta que cambian y saltan a tempo (fase 1)
# Ejecutar DENTRO del COMP (Text DAT build1 → Run Script). Idempotente; conserva el panel.
# Sustituye a clipmixer (en tox/Old).
#
#   folder (Folder DAT, vídeos) → util.files()
#   beat_rate → beat_speed (Speed CHOP: integra) → null_beats
#   clock (vstep, jstep, beat por expresión) → null_clock (Cook Always) → exec_clock:
#       vstep cambia → vídeo nuevo (+ salto) · jstep cambia → salto a un punto al azar del clip
#   movie (Movie File In) → glsl_clip (encaje + transform + extend, como mediaGEN) → null_out → out1
#   movie_info (Info CHOP: index_fraction) → panel del tile (archivo, posición, próximo cambio)
#   Python SOLO en los cambios y saltos.

comp = me.parent()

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

def snapshot(pages):
	saved = {}
	for pg in comp.customPages:
		if pg.name in pages:
			for p in pg.pars:
				if p.readOnly or p.style in ('Pulse', 'Momentary'):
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

# ---------------------------------------------------------------------------
# 1. Parámetros
# ---------------------------------------------------------------------------
PAGES = ('Media', 'Trigger', 'Transform', 'Motion', 'Output', 'View')
saved = snapshot(PAGES)
for pg in list(comp.customPages):
	if pg.name in PAGES:
		pg.destroy()

def num(page, kind, name, label, default, lo, hi, clamp=(True, True)):
	p = (page.appendFloat if kind == 'f' else page.appendInt)(name, label=label)[0]
	p.default = p.val = default
	p.normMin, p.normMax = lo, hi
	p.min, p.max = lo, hi
	p.clampMin, p.clampMax = clamp
	return p

def menu(page, name, label, names, labels, default):
	p = page.appendMenu(name, label=label)[0]
	p.menuNames, p.menuLabels = names, labels
	p.default = p.val = default
	return p

pg = comp.appendCustomPage('Media')
p = pg.appendFolder('Folder', label='Folder')[0]; p.default = ''
menu(pg, 'Order', 'Order', ['random', 'sequential'], ['Random (no repeat)', 'Sequential'], 'random')
pg.appendPulse('Next', label='Next Clip')
pg.appendPulse('Rescan', label='Rescan Folder')
num(pg, 'f', 'Playspeed', 'Play Speed', 1.0, 0.0, 4.0, (True, False))
p = pg.appendStr('Current', label='Current File')[0]; p.readOnly = True
p = pg.appendInt('Files', label='Files in Folder')[0]; p.readOnly = True

pg = comp.appendCustomPage('Trigger')
menu(pg, 'Videoevery', 'Clip Every (beats)', ['1', '2', '4', '8', '16', '32', '64'],
     ['1', '2', '4', '8', '16', '32', '64'], '32')
menu(pg, 'Jumpevery', 'Jump Every (beats)', ['off', '0.25', '0.5', '1', '2', '4', '8'],
     ['Off', '1/4', '1/2', '1', '2', '4', '8'], 'off')
for sub, v in zip(pg.appendFloat('Jumprange', label='Jump Range (fraction)', size=2), (0.0, 0.85)):
	sub.default = sub.val = v
	sub.min = sub.normMin = 0.0
	sub.max = sub.normMax = 1.0
	sub.clampMin = sub.clampMax = True
menu(pg, 'Sync', 'Tempo Sync', ['timeline', 'manual', 'free'], ['Timeline Tempo', 'Manual BPM', 'Free (1 beat = 1 s)'], 'timeline')
num(pg, 'f', 'Bpm', 'Manual BPM', 124.0, 40.0, 200.0, (True, False))

pg = comp.appendCustomPage('Transform')
menu(pg, 'Fit', 'Fit', ['fill', 'fit', 'fitoutside', 'native'], ['Fill (stretch)', 'Fit Best', 'Fit Outside', 'Native Resolution'], 'fitoutside')
num(pg, 'f', 'Scale', 'Scale', 1.0, 0.1, 4.0, (True, False))
num(pg, 'f', 'Rotate', 'Rotate (deg)', 0.0, -180.0, 180.0, (False, False))
num(pg, 'f', 'Posx', 'Position X', 0.0, -1.0, 1.0, (False, False))
num(pg, 'f', 'Posy', 'Position Y', 0.0, -1.0, 1.0, (False, False))
p = pg.appendToggle('Flipx', label='Flip X')[0]; p.default = p.val = False
p = pg.appendToggle('Flipy', label='Flip Y')[0]; p.default = p.val = False
menu(pg, 'Extend', 'Extend (outside the image)', ['zero', 'hold', 'repeat', 'mirror'], ['Zero', 'Hold', 'Repeat', 'Mirror'], 'zero')

pg = comp.appendCustomPage('Motion')
# a tempo (como mediaGEN): Spin, Scroll (con Repeat / Mirror = mosaico infinito), Zoom Pulse (golpe y cae)
num(pg, 'f', 'Spin', 'Spin (deg/beat)', 0.0, -90.0, 90.0, (False, False))
num(pg, 'f', 'Scrollx', 'Scroll X (images/beat)', 0.0, -1.0, 1.0, (False, False))
num(pg, 'f', 'Scrolly', 'Scroll Y (images/beat)', 0.0, -1.0, 1.0, (False, False))
num(pg, 'f', 'Pulse', 'Zoom Pulse (amount)', 0.0, 0.0, 1.0, (True, False))
num(pg, 'f', 'Pulserate', 'Pulse Rate (per beat)', 1.0, 0.25, 4.0, (True, False))
# al azar en cada clip nuevo (o también en cada salto): se suman al Transform
menu(pg, 'Randon', 'Random On', ['clip', 'jump'], ['Clip Change', 'Clip Change + Jump'], 'clip')
num(pg, 'f', 'Randrotate', 'Random Rotate ± (deg)', 0.0, 0.0, 180.0, (True, False))
num(pg, 'f', 'Randpos', 'Random Position ±', 0.0, 0.0, 1.0, (True, False))
num(pg, 'f', 'Randscale', 'Random Scale ±', 0.0, 0.0, 1.0, (True, False))
p = pg.appendToggle('Randflip', label='Random Flip X')[0]; p.default = p.val = False

pg = comp.appendCustomPage('Output')
menu(pg, 'Outres', 'Output Resolution', ['project', 'custom'], ['Project', 'Custom'], 'project')
for sub, v in zip(pg.appendInt('Outsize', label='Custom Size', size=2), (1920, 1080)):
	sub.default = sub.val = v
	sub.min = sub.normMin = 16
	sub.clampMin = True
	sub.normMax = 3840
	try:
		sub.enableExpr = "me.par.Outres == 'custom'"
	except Exception as e:
		print('build1: AVISO, enableExpr:', e)
for sub, v in zip(pg.appendRGBA('Background', label='Background'), (0, 0, 0, 1)):
	sub.default = sub.val = v

pg = comp.appendCustomPage('View')
p = pg.appendToggle('Panel', label='Panel in Node Tile')[0]; p.default = p.val = True

restore(saved)
print('build1: parámetros OK')

# ---------------------------------------------------------------------------
# 2. Lógica
# ---------------------------------------------------------------------------
UTIL = '''# util: reloj, lista de clips, cambios y saltos (Python solo en los eventos).
# Estado en comp.storage: cj_cur (ruta actual), cj_vframe (frame del último cambio de clip).
import os
import random


def size(comp):
	if comp.par.Outres.eval() == 'custom':
		return int(comp.par.Outsize1.eval()), int(comp.par.Outsize2.eval())
	win = op('/perform')
	c = win.par.winop.eval() if win is not None else None
	if c is not None and hasattr(c.par, 'w'):
		return int(c.par.w.eval()), int(c.par.h.eval())
	return 1280, 720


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


def vstep(comp):
	return int(beats(comp) // float(comp.par.Videoevery.eval()))


def jstep(comp):
	j = comp.par.Jumpevery.eval()
	return 0 if j == 'off' else int(beats(comp) // float(j))


def files(comp):
	"""Vídeos de la carpeta (rutas, ordenadas). Carpeta vacía = ninguno."""
	f = comp.op('folder')
	if not comp.par.Folder.eval() or f is None or f.numRows < 2:
		return []
	return sorted(f[r, 'path'].val for r in range(1, f.numRows))


def count(comp):
	return len(files(comp))


def randomize(comp):
	"""Valores al azar de Motion (se suman al Transform) en la tabla rand_state: las expresiones
	de los uniforms leen celdas (un DAT crea dependencia; comp.fetch no)."""
	p = comp.par
	t = comp.op('rand_state')
	if t is None:
		return
	rr, rp, rs = p.Randrotate.eval(), p.Randpos.eval(), p.Randscale.eval()
	vals = {'rot': random.uniform(-rr, rr), 'posx': random.uniform(-rp, rp), 'posy': random.uniform(-rp, rp),
			'scale': random.uniform(-rs, rs), 'flip': float(p.Randflip.eval() and random.random() < 0.5)}
	for k, v in vals.items():
		t[k, 'v'] = round(v, 5)


def jump(comp, from_change=False):
	"""Salto a un punto al azar del clip dentro de Jump Range (y Random On = Clip + Jump)."""
	m = comp.op('movie')
	if not m.par.file.eval():                   # sin archivo: el pulso haría cocinar el Movie File In (aviso)
		return
	lo, hi = sorted((comp.par.Jumprange1.eval(), comp.par.Jumprange2.eval()))
	m.par.cuepoint = random.uniform(lo, hi)
	m.par.cuepulse.pulse()
	if not from_change and comp.par.Randon.eval() == 'jump':
		randomize(comp)


def change(comp):
	"""Clip nuevo (Random sin repetir el actual / Sequential) y salto a un punto al azar."""
	lst = files(comp)
	m = comp.op('movie')
	cur = comp.fetch('cj_cur', '', search=False)
	if not lst:
		m.par.file = ''
		comp.store('cj_cur', '')
		comp.par.Current = ''
		return
	if comp.par.Order.eval() == 'sequential':
		nxt = lst[(lst.index(cur) + 1) % len(lst)] if cur in lst else lst[0]
	else:
		pool = [f for f in lst if f != cur] or lst
		nxt = random.choice(pool)
	m.par.file = nxt
	comp.store('cj_cur', nxt)
	comp.store('cj_vframe', absTime.frame)
	comp.par.Current = os.path.basename(nxt)
	randomize(comp)
	jump(comp, from_change=True)


def on_step(comp, name):
	"""Desde exec_clock: vstep → clip nuevo; jstep → salto (si no cambió de clip este frame)."""
	if name == 'vstep':
		change(comp)
	elif name == 'jstep':
		if comp.par.Jumpevery.eval() == 'off' or comp.fetch('cj_vframe', -1, search=False) == absTime.frame:
			return
		jump(comp)


def rescan(comp):
	"""Relee la carpeta; el Folder DAT tiene el resultado al frame siguiente."""
	f = comp.op('folder')
	if f is not None and comp.par.Folder.eval():  # sin carpeta no se toca (aviso "folder not found")
		f.par.refreshpulse.pulse()
	run("args[0].op('util').module.change(args[0])", comp, delayFrames=1)


def next_in(comp):
	"""Beats que faltan para el próximo clip."""
	ve = float(comp.par.Videoevery.eval())
	b = beats(comp)
	return int(-(-(ve - (b % ve)) // 1))


def label(comp):
	name = comp.par.Current.eval() or '(no clip: set Folder)'
	return name + chr(10) + 'next clip in %d beats  ·  %d files' % (next_in(comp), count(comp))
'''
ut = make(textDAT, 'util', 0, 500)
ut.par.language = 'python'
ut.text = UTIL

P = 'parent().par.'
U = "op('util').module."

fo = make(folderDAT, 'folder', 0, 300)
setexpr(fo, 'rootfolder', P + 'Folder')
setexpr(fo, 'active', 'bool(%sFolder.eval())' % P)
setpar(fo, 'type', 'files')
setpar(fo, 'allextensions', False)
setpar(fo, 'movieextensions', True)
setpar(fo, 'subfolders', False)
for d in list(fo.docked):                       # el Folder DAT crea y acopla su callbacks DAT: no se usa
	d.destroy()
setpar(fo, 'callbacks', '')                     # si no, aviso "Invalid path … folder_callbacks"

br = make(constantCHOP, 'beat_rate', 0, 100)
setpar(br, 'const0name', 'rate')
setexpr(br, 'const0value', U + 'rate(parent())')
bs = make(speedCHOP, 'beat_speed', 200, 100)
bs.inputConnectors[0].connect(br)
nb = make(nullCHOP, 'null_beats', 400, 100)
# reloj común de la librería (Sync = Timeline): builds/_shared/libclock_module.py. Switch entre el
# contador propio (beat_speed) y el común (beat_lib); con la animación parada, el común se congela.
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
lcd = make(textDAT, 'libclock', nb.nodeX + 175, nb.nodeY + 120)
lcd.par.language = 'python'
lcd.text = LIBCLOCK
bl = make(constantCHOP, 'beat_lib', bs.nodeX, bs.nodeY + 120)
setpar(bl, 'const0name', 'rate')                # mismo nombre de canal que beat_speed
setexpr(bl, 'const0value', "op('libclock').module.held(parent(), op('beat_rate')[0].eval() > 0)")
bw = make(switchCHOP, 'beat_src', nb.nodeX, nb.nodeY + 120)
bw.inputConnectors[0].connect(bs)
bw.inputConnectors[1].connect(bl)
setexpr(bw, 'index', "1 if parent().par.Sync.eval() == 'timeline' else 0")
nb.inputConnectors[0].connect(bw)

ck = make(constantCHOP, 'clock', 0, -100)
for k, (n, f) in enumerate((('vstep', 'vstep'), ('jstep', 'jstep'))):
	setpar(ck, 'const%dname' % k, n)
	setexpr(ck, 'const%dvalue' % k, U + f + '(parent())')
setpar(ck, 'const2name', 'beat')
setexpr(ck, 'const2value', 'int(' + U + 'beats(parent()))')
nc = make(nullCHOP, 'null_clock', 200, -100)
nc.inputConnectors[0].connect(ck)
setpar(nc, 'cooktype', 'always')                # el CHOP Execute no tira de su CHOP
ec = make(chopexecuteDAT, 'exec_clock', 400, -100)
setpar(ec, 'chop', 'null_clock')
setpar(ec, 'channel', 'vstep jstep')
setpar(ec, 'valuechange', True)
setpar(ec, 'offtoon', False)
ec.text = '''def onOffToOn(channel, sampleIndex, val, prev):
	return

def whileOn(channel, sampleIndex, val, prev):
	return

def onOnToOff(channel, sampleIndex, val, prev):
	return

def whileOff(channel, sampleIndex, val, prev):
	return

def onValueChange(channel, sampleIndex, val, prev):
	op('util').module.on_step(parent(), channel.name)
	return
'''

pe = make(parameterexecuteDAT, 'param_exec', 600, -100)
setpar(pe, 'op', '..')
setpar(pe, 'pars', 'Folder Next Rescan')
setpar(pe, 'onpulse', True)
setpar(pe, 'valuechange', True)
pe.text = '''def onValueChange(par, prev):
	if par.name == 'Folder':
		op('util').module.rescan(parent())
	return

def onValuesChanged(changes):
	return

def onPulse(par):
	u = op('util').module
	if par.name == 'Next':
		u.change(parent())
	elif par.name == 'Rescan':
		u.rescan(parent())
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

es = make(executeDAT, 'exec_start', 600, 100)
setpar(es, 'start', True)
setpar(es, 'create', True)
es.text = '''def onStart():
	op('util').module.rescan(parent())
	return

def onCreate():
	op('util').module.rescan(parent())
	return

def onExit():
	return

def onFrameStart(frame):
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

# ---------------------------------------------------------------------------
# 3. Imagen
# ---------------------------------------------------------------------------
mv = make(moviefileinTOP, 'movie', 0, -300)
setpar(mv, 'play', True)
setexpr(mv, 'speed', P + 'Playspeed')
setpar(mv, 'cuepointunit', 'fraction')
# sin archivo, el shader lee un Constant transparente: el Movie File In no cocina (sin aviso
# "File not found" en un proyecto nuevo)
bl = make(constantTOP, 'blank', 0, -600)
setpar(bl, 'outputresolution', 'custom')
setpar(bl, 'resolutionw', 16)
setpar(bl, 'resolutionh', 16)
for ch in ('colorr', 'colorg', 'colorb', 'alpha'):
	setpar(bl, ch, 0.0)
sws = make(switchTOP, 'src', 200, -600)
sws.inputConnectors[0].connect(mv)
sws.inputConnectors[1].connect(bl)
setexpr(sws, 'index', "0 if op('movie').par.file.eval() else 1")
rs = make(tableDAT, 'rand_state', 0, -450)
if rs.numRows != 6:
	rs.clear()
	rs.appendRow(['name', 'v'])
	for k in ('rot', 'posx', 'posy', 'scale', 'flip'):
		rs.appendRow([k, 0])
mi = make(infoCHOP, 'movie_info', 200, -450)
setpar(mi, 'op', 'movie')
nmi = make(nullCHOP, 'null_movie_info', 400, -450)
nmi.inputConnectors[0].connect(mi)

SHADER = '''// clipjumpGEN: encaje al lienzo + transform + extend del clip, sobre el fondo (como mediaGEN).
uniform vec4 uA;      // scale, giro (rad), posición x, y (normalizado: 0 = centro, 1 = borde)
uniform vec4 uB;      // fit (0 fill, 1 fit, 2 fit outside, 3 native), extend (0 zero, 1 hold, 2 repeat, 3 mirror), flip x, flip y
uniform vec4 uBg;     // fondo RGBA (recto)
uniform vec4 uAnim;   // spin (rad), scroll x, y (imágenes), pulso de escala (suma)
uniform vec4 uRand;   // al azar por cambio: giro (rad), posición x, y, escala (suma)
uniform vec4 uRandF;  // x = flip X al azar
out vec4 fragColor;

vec4 Clip(vec2 pc, vec2 res) {
	vec2 I = max(uTD2DInfos[0].res.zw, vec2(1.0));
	int fit = int(uB.x + 0.5);
	vec2 S;                                                  // tamaño encajado en el lienzo (px)
	if (fit == 0)      S = res;
	else if (fit == 1) S = I * min(res.x / I.x, res.y / I.y);
	else if (fit == 2) S = I * max(res.x / I.x, res.y / I.y);
	else               S = I;
	float sc = max((uA.x + uRand.w) * (1.0 + uAnim.w), 0.001);
	float rot = uA.y + uRand.x + uAnim.x;
	vec2 q = pc - (uA.zw + uRand.yz) * 0.5 * res;
	float cs = cos(rot), sn = sin(rot);
	vec2 local = vec2(cs * q.x + sn * q.y, -sn * q.x + cs * q.y) / sc;   // transform inverso
	vec2 uv = local / S + 0.5 - uAnim.yz;
	if ((uB.z > 0.5) != (uRandF.x > 0.5)) uv.x = 1.0 - uv.x;
	if (uB.w > 0.5) uv.y = 1.0 - uv.y;
	int ext = int(uB.y + 0.5);
	float m = 1.0;
	if (ext == 0) {                                          // fuera = fondo, borde antialiasado (½ px)
		vec2 d = min(uv, 1.0 - uv) * S * sc;
		m = clamp(min(d.x, d.y) + 0.5, 0.0, 1.0);
		if (m <= 0.0) return vec4(0.0);
		uv = clamp(uv, 0.0, 1.0);
	}
	else if (ext == 1) uv = clamp(uv, 0.0, 1.0);
	else if (ext == 2) uv = fract(uv);
	else               uv = 1.0 - abs(mod(uv, 2.0) - 1.0);
	return texture(sTD2DInputs[0], uv) * m;
}

void main() {
	vec2 res = uTDOutputInfo.res.zw;
	vec2 pc = (vUV.st - 0.5) * res;
	vec4 c = Clip(pc, res);
	vec4 bg = vec4(uBg.rgb * uBg.a, uBg.a);
	fragColor = TDOutputSwizzle(c + bg * (1.0 - c.a));
}
'''
gd = make(textDAT, 'glsl_clip_shader', 200, -205)
gd.par.language = 'glsl'
gd.text = SHADER
og = comp.op('glsl_clip')
if og is not None and og.OPType != 'glslTOP':
	gd.dock = None                                # el GLSL Multi de build3 se llevaría el shader acoplado al destruirlo
g = make(glslTOP, 'glsl_clip', 200, -300)
g.inputConnectors[0].connect(sws)
setpar(g, 'pixeldat', 'glsl_clip_shader')
setpar(g, 'outputresolution', 'custom')
setexpr(g, 'resolutionw', U + 'size(parent())[0]')
setexpr(g, 'resolutionh', U + 'size(parent())[1]')
setpar(g, 'format', 'rgba8fixed')
def ix(names, par):
	return "%r.index(parent().par.%s.eval())" % (names, par)     # menús por .eval() + índice
unis = [('uA', (P + 'Scale', P + 'Rotate * 0.01745329', P + 'Posx', P + 'Posy')),
		('uB', (ix(['fill', 'fit', 'fitoutside', 'native'], 'Fit'), ix(['zero', 'hold', 'repeat', 'mirror'], 'Extend'),
				'float(' + P + 'Flipx)', 'float(' + P + 'Flipy)')),
		('uBg', (P + 'Backgroundr', P + 'Backgroundg', P + 'Backgroundb', P + 'Backgrounda')),
		# beats envueltos antes del shader (float32 pierde precisión con beats grandes, #169)
		('uAnim', ("((%sSpin * op('null_beats')[0].eval()) %% 360) * 0.01745329" % P,
				   "(%sScrollx * op('null_beats')[0].eval()) %% 2" % P,
				   "(%sScrolly * op('null_beats')[0].eval()) %% 2" % P,
				   "%sPulse * (1 - (op('null_beats')[0].eval() * %sPulserate) %% 1) ** 2" % (P, P))),
		('uRand', ("float(op('rand_state')['rot', 'v']) * 0.01745329", "float(op('rand_state')['posx', 'v'])",
				   "float(op('rand_state')['posy', 'v'])", "float(op('rand_state')['scale', 'v'])")),
		('uRandF', ("float(op('rand_state')['flip', 'v'])", '0', '0', '0'))]
g.seq.vec.numBlocks = len(unis)
for i, (uname, exprs) in enumerate(unis):
	setpar(g, 'vec%dname' % i, uname)
	for cn, e in zip('xyzw', exprs):
		setexpr(g, 'vec%dvalue%s' % (i, cn), e)
for d in list(g.docked):                        # pixel/compute/info acoplados que crea el GLSL TOP
	if d is not gd:
		d.destroy()
no = make(nullTOP, 'null_out', 400, -300)
no.inputConnectors[0].connect(g)
o = make(outTOP, 'out1', 600, -300)
o.inputConnectors[0].connect(no)
o.par.label = 'Clip'

# ---------------------------------------------------------------------------
# 4. Panel del tile: imagen + archivo, posición en el clip y próximo cambio
# ---------------------------------------------------------------------------
PANEL = '''// panel: la salida encajada arriba, franja abajo con la posición en el clip
uniform vec4 uP;   // x = posición en el clip (0..1), y = fase hasta el próximo clip (0..1)
out vec4 fragColor;
void main() {
	vec2 uv = vUV.st;
	const float STRIP = 0.2;                          // franja de texto (abajo)
	vec3 col = vec3(0.06);
	if (uv.y > STRIP) {
		vec2 R = uTDOutputInfo.res.zw * vec2(1.0, 1.0 - STRIP);
		vec2 I = max(uTD2DInfos[0].res.zw, vec2(1.0));
		vec2 S = I * min(R.x / I.x, R.y / I.y);
		vec2 p = (vec2(uv.x, (uv.y - STRIP) / (1.0 - STRIP)) - 0.5) * R / S + 0.5;
		if (all(greaterThanEqual(p, vec2(0.0))) && all(lessThanEqual(p, vec2(1.0)))) {
			vec4 s = texture(sTD2DInputs[0], p);
			col = s.rgb + col * (1.0 - s.a);
		}
	} else {
		col = vec3(0.12);
		if (uv.y < 0.025 && uv.x < uP.x) col = vec3(0.3, 0.8, 0.45);                 // posición en el clip
		if (uv.y > 0.025 && uv.y < 0.045 && uv.x < uP.y) col = vec3(0.9, 0.55, 0.2);  // hacia el próximo clip
	}
	fragColor = TDOutputSwizzle(vec4(col, 1.0));
}
'''
pd = make(textDAT, 'panel_shader', 800, -150)
pd.par.language = 'glsl'
pd.text = PANEL
pb = make(glslTOP, 'panel_bg', 800, -300)
pb.inputConnectors[0].connect(no)
setpar(pb, 'pixeldat', 'panel_shader')
setpar(pb, 'outputresolution', 'custom')
setpar(pb, 'resolutionw', 320)
setpar(pb, 'resolutionh', 230)
pb.seq.vec.numBlocks = 1
setpar(pb, 'vec0name', 'uP')
# la posición solo se lee con clip (si no, el Info CHOP haría cocinar el Movie File In vacío)
setexpr(pb, 'vec0valuex', "op('null_movie_info')['index_fraction'].eval() if op('movie').par.file.eval() else 0")
setexpr(pb, 'vec0valuey', "(op('null_beats')[0].eval() % float(parent().par.Videoevery.eval())) / float(parent().par.Videoevery.eval())")
for d in list(pb.docked):
	if d is not pd:
		d.destroy()
pt = make(textTOP, 'panel_text', 800, -450)
setpar(pt, 'outputresolution', 'custom')
setpar(pt, 'resolutionw', 320)
setpar(pt, 'resolutionh', 230)
setpar(pt, 'bgalpha', 0.0)
setpar(pt, 'alignx', 'left')
setpar(pt, 'aligny', 'bottom')
setpar(pt, 'borderspace1', 7)
setpar(pt, 'borderspace2', 12)
setpar(pt, 'fontsizexunit', 'pixels')
setpar(pt, 'fontsizex', 13)
setpar(pt, 'fontautosize', 'fitiffat')           # nombres largos: encoge en vez de cortarse
# se recalcula una vez por beat (null_clock['beat']) y al cambiar de clip (Current)
setexpr(pt, 'text', U + "label(parent()) + ('' if op('null_clock')['beat'] is None else '') + ('' if parent().par.Current is None else '')")
pc = make(compositeTOP, 'panel_comp', 1000, -300)
pc.inputConnectors[0].connect(pt)                # input 0 = capa (delante)
pc.inputConnectors[1].connect(pb)
setpar(pc, 'operand', 'over')
npn = make(nullTOP, 'null_panel', 1200, -300)
npn.inputConnectors[0].connect(pc)
comp.par.opviewer.expr = "'./null_panel' if me.par.Panel.eval() else './out1'"
comp.par.opviewer.mode = ParMode.EXPRESSION

try:
	comp.par.Files.expr = "me.op('util').module.count(me)"     # me = el COMP
	comp.par.Files.mode = ParMode.EXPRESSION
except Exception as e:
	print('build1: AVISO, Files:', e)
ut.module.rescan(comp)
print('build1: hecho')
