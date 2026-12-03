# stillXPORT — build1: motor de fotos fijas (fase 1)
# Ejecutar DENTRO del COMP (Text DAT build1 → Run Script). Idempotente; conserva los valores del panel.
#
#   Categoría XPORT: in1 TOP → archivos de imagen; out1 = in1 tal cual; out2 CHOP de estado (shot = 1 el frame del
#   disparo, count, armed).
#   Snap: foto ya o en el siguiente beat / compás del reloj común (libclock). La escribe un Movie File Out en modo
#   imagen (en otro hilo): medido, como mucho un frame de 17–34 ms; guardar con TOP.save desde Python congela
#   (PNG 408–441 ms a 1280 × 720).
#
#   in1 → st_size (Resolution: Input / Half / Custom) → st_alpha (GLSL: Keep / Flatten / Opaque) → null_still
#       → mfo (Movie File Out, type image, addframe por foto)
#   in1 → out1
#   tempo: beat_rate → beat_speed / beat_lib (libclock) → beat_src → null_beats
#   tick_exec (Execute, onFrameStart) → util.tick (en reposo sale al momento) · snap_exec (Parameter Execute)
#   state (Constant: armed, shot, count) → null_state → out2 · tile_label (texto para el tile de la fase 2)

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
		for d in list(o.docked):
			d.dock = None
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

def text(pg, name, label, default, kind='str'):
	fn = {'str': pg.appendStr, 'folder': pg.appendFolder}[kind]
	p, new = _get(name, lambda: fn(name, label=label))
	p.label = label
	p.default = default
	if new:
		p.val = default
	return p

def pulse(pg, name, label):
	p, new = _get(name, lambda: pg.appendPulse(name, label=label))
	p.label = label
	return p

def color(pg, name, label, rgb):
	p0 = getattr(comp.par, name + 'r', None)
	new = p0 is None
	ps = pg.appendRGB(name, label=label) if new else list(p0.tuplet)
	for p, v in zip(ps, rgb):
		p.default = v
		if new:
			p.val = v
	return ps[0]

def size2(pg, name, label, vals):
	p0 = getattr(comp.par, name + '1', None)
	new = p0 is None
	ps = pg.appendInt(name, label=label, size=2) if new else list(p0.tuplet)
	for sp, v in zip(ps, vals):
		sp.default = v
		sp.min = sp.normMin = 16
		sp.normMax = 3840
		sp.clampMin = True
		if new:
			sp.val = v
	return ps[0]

def readonly(p):
	p.readOnly = True
	return p

# ---------------------------------------------------------------------------
# 1. Parámetros
# ---------------------------------------------------------------------------
pg = page('Snap')
pulse(pg, 'Snap', 'Snap (arm / cancel)')
menu(pg, 'Start', 'Start', ['now', 'beat', 'bar'], ['Now', 'Next Beat', 'Next Bar'], 'now')

pg = page('File')
text(pg, 'Folder', 'Folder (empty = Documents/stillXPORT)', '', 'folder')
text(pg, 'Title', 'Title', 'still')
menu(pg, 'Naming', 'Naming', ['date', 'number'], ['Title + Date and Time', 'Title + Number'], 'date')
pulse(pg, 'Openfolder', 'Open Folder')

pg = page('Format')
menu(pg, 'Format', 'Format', ['png', 'jpeg', 'tiff', 'exr'],
	 ['PNG (lossless, alpha)', 'JPEG (small)', 'TIFF (lossless, alpha)', 'EXR (16-bit float, for retouching)'], 'png')
num(pg, 'f', 'Quality', 'JPEG Quality', 0.9, 0.1, 1.0, (True, True))
comp.par.Quality.enableExpr = "me.par.Format == 'jpeg'"
menu(pg, 'Alpha', 'Alpha', ['flatten', 'keep', 'opaque'],
	 ['Flatten on Background (as seen)', 'Keep Transparency', 'Opaque (ignore alpha)'], 'flatten')
color(pg, 'Background', 'Background', (0.0, 0.0, 0.0))
for sub in comp.par.Backgroundr.tuplet:
	sub.enableExpr = "me.par.Alpha == 'flatten'"
menu(pg, 'Size', 'Size', ['input', 'half', 'custom'], ['Input', 'Half', 'Custom'], 'input')
p = size2(pg, 'Customsize', 'Custom Size', (1280, 720))
for sub in p.tuplet:
	sub.enableExpr = "me.par.Size == 'custom'"

pg = page('Tempo')
menu(pg, 'Sync', 'Tempo Sync', ['timeline', 'manual', 'free'], ['Timeline Tempo', 'Manual BPM', 'Free (1 beat = 1 s)'], 'timeline')
num(pg, 'f', 'Bpm', 'Manual BPM', 120.0, 40.0, 200.0)
num(pg, 'i', 'Beatsperbar', 'Beats per Bar', 4, 1, 16, (True, True))
comp.par.Bpm.enableExpr = "me.par.Sync == 'manual'"

pg = page('Status')
readonly(text(pg, 'State', 'State', 'Ready'))
readonly(num(pg, 'i', 'Shots', 'Shots', 0, 0, 10, (True, False)))
readonly(text(pg, 'Lastfile', 'Last File', ''))
readonly(text(pg, 'Diskfree', 'Disk Free', ''))

pg = page('About')
for name, label, val in (('Version', 'Version', VERSION), ('Module', 'Module', 'stillXPORT · Módulo 43 · XPORT'),
						 ('Docs', 'Docs', 'docs/modulos/stillXPORT_documentacion.md')):
	p = text(pg, name, label, val)
	p.readOnly = False
	p.val = val
	p.readOnly = True
try:
	order = ['Snap', 'File', 'Format', 'Tempo', 'Status', 'About']
	comp.sortCustomPages(*[n for n in order if n in [x.name for x in comp.customPages]])
except Exception as e:
	print('build1: AVISO, no pude ordenar páginas:', e)
print('build1: parámetros OK')

# ---------------------------------------------------------------------------
# 2. util: reloj, nombres y disparo
# ---------------------------------------------------------------------------
UTIL = '''# util de stillXPORT: reloj, nombre único y disparo (idle → armed → disparo en el inicio de un frame).
# tick() corre en cada frame desde tick_exec pero en reposo sale al momento.
import datetime
import math
import os
import re
import shutil

STATE = {}
EXT = {'png': 'png', 'jpeg': 'jpg', 'tiff': 'tif', 'exr': 'exr'}


def st_of(comp):
	return STATE.setdefault(comp.path, {'mode': 'idle', 'target': 0.0, 'queue': [], 'token': 0, 'burst': None})


def rate(comp):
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


def bpb(comp):
	return max(1, int(comp.par.Beatsperbar.eval()))


def still_dir(comp):
	d = comp.par.Folder.eval().strip()
	return d if d else os.path.join(os.path.expanduser('~'), 'Documents', 'stillXPORT')


def clean(s):
	s = ''.join(ch if (ch.isalnum() or ch in ' -_') else '_' for ch in s).strip().replace(' ', '_')
	return s or 'still'


def new_file(comp, suffix=''):
	"""Ruta única: Title_fecha_hora o Title_NNN (siguiente número libre de ese título); nunca sobrescribe."""
	d = still_dir(comp)
	os.makedirs(d, exist_ok=True)
	title = clean(comp.par.Title.eval())
	ext = EXT.get(comp.par.Format.eval(), 'png')
	if comp.par.Naming.eval() == 'number':
		pat = re.compile(r'^' + re.escape(title) + r'_(\\d+)(_|\\.)', re.IGNORECASE)
		used = [int(m.group(1)) for f in os.listdir(d) for m in [pat.match(f)] if m]
		base = '%s_%03d%s' % (title, (max(used) + 1) if used else 1, suffix)
	else:
		base = '%s_%s%s' % (title, datetime.datetime.now().strftime('%Y-%m-%d_%H%M%S'), suffix)
	path = os.path.join(d, base + '.' + ext)
	k = 2
	while os.path.exists(path):
		path = os.path.join(d, '%s_%d.%s' % (base, k, ext))
		k += 1
	return path


def disk_free(comp):
	try:
		d = still_dir(comp)
		while d and not os.path.isdir(d):
			d = os.path.dirname(d)
		return shutil.disk_usage(d).free / 1e9
	except Exception:
		return -1.0


def set_ro(comp, name, v):
	p = getattr(comp.par, name)
	if p.eval() != v:
		p.readOnly = False
		p.val = v
		p.readOnly = True


def label(comp, s):
	d = comp.op('tile_label')
	if d is not None and d[0, 0].val != s:
		d[0, 0] = s


def write_state(comp, armed=None, shot=None):
	s = comp.op('state')
	if armed is not None and s.par.const0value.eval() != armed:
		s.par.const0value = armed
	if shot is not None:
		s.par.const1value = shot
	c = comp.par.Shots.eval()
	if s.par.const2value.eval() != c:
		s.par.const2value = c


def unit(comp):
	return {'now': 0, 'beat': 1, 'bar': bpb(comp)}[comp.par.Start.eval()]


def next_beat(comp, u):
	b = beats(comp)
	return -1e12 if u == 0 else (math.floor(b / u + 1e-6) + 1) * u


def snap_pulse(comp):
	"""Snap en un pad: reposo → arma (o dispara ya con Start = Now, en el siguiente inicio de frame); armado → cancela."""
	st = st_of(comp)
	if st['mode'] != 'idle':
		cancel(comp)
		return
	gb = disk_free(comp)
	set_ro(comp, 'Diskfree', ('%.1f GB' % gb) if gb >= 0 else '?')
	if 0 <= gb < 0.5:
		set_ro(comp, 'State', 'Low disk space (%.1f GB)' % gb)
		label(comp, 'LOW DISK SPACE')
		return
	start_queue(comp, [next_beat(comp, unit(comp))])


def start_queue(comp, targets, burst=None):
	st = st_of(comp)
	st['mode'] = 'armed'
	st['queue'] = list(targets)
	st['burst'] = burst
	st['token'] += 1
	write_state(comp, armed=1)
	label(comp, 'ARMED')


def cancel(comp):
	st = st_of(comp)
	st['mode'] = 'idle'
	st['queue'] = []
	st['burst'] = None
	set_ro(comp, 'State', 'Cancelled')
	label(comp, 'READY')
	write_state(comp, armed=0)


def shoot(comp, suffix=''):
	"""Una foto: ruta única al Movie File Out y addframe (lo escribe en otro hilo)."""
	m = comp.op('mfo')
	fmt = comp.par.Format.eval()
	try:
		path = new_file(comp, suffix)
	except Exception as e:
		set_ro(comp, 'State', 'Folder error: %s' % e)
		label(comp, 'FOLDER ERROR')
		return None
	m.par.imagefiletype = fmt
	m.par.qualityscale = comp.par.Quality.eval() if fmt == 'jpeg' else 1.0
	m.par.file = path
	m.par.addframe.pulse()
	set_ro(comp, 'Shots', comp.par.Shots.eval() + 1)
	set_ro(comp, 'Lastfile', path)
	write_state(comp, shot=1)
	run("args[0].op('state').par.const1value = 0", comp, delayFrames=1)
	on_shot(comp, path)
	return path


def on_shot(comp, path):
	"""Enganche tras cada foto (la fase 2 guarda la miniatura para el tile)."""
	return


def tick(comp):
	st = STATE.get(comp.path)
	if st is None or st['mode'] == 'idle':
		return
	b = beats(comp)
	if not st['queue']:
		st['mode'] = 'idle'
		write_state(comp, armed=0)
		return
	t = st['queue'][0]
	if b < t - 1e-6:
		left = (t - b) / max(rate(comp), 1e-6)
		set_ro(comp, 'State', 'Armed: shot in %.1f s' % left)
		label(comp, 'ARMED  ·  %d' % int(math.ceil(t - b - 1e-6)))
		return
	st['queue'].pop(0)
	path = shoot(comp, after_shot_suffix(comp, st))
	if path is None:
		cancel(comp)
		return
	name = os.path.basename(path)
	if st['queue']:
		set_ro(comp, 'State', 'Shot %s' % name)
		return
	st['mode'] = 'idle'
	write_state(comp, armed=0)
	set_ro(comp, 'State', 'Saved %s' % name)
	label(comp, 'SHOT  ' + name)
	run("args[0].op('util').module.label_ready(args[0], args[1])", comp, st['token'], delayFrames=int(project.cookRate * 2))


def after_shot_suffix(comp, st):
	"""Sufijo del nombre de esta foto (la fase 2 lo usa para las ráfagas: _01, _02…)."""
	return ''


def label_ready(comp, token):
	st = st_of(comp)
	if st['token'] == token and st['mode'] == 'idle':
		label(comp, 'READY')


def open_folder(comp):
	d = still_dir(comp)
	try:
		os.makedirs(d, exist_ok=True)
		os.startfile(d)
	except Exception as e:
		set_ro(comp, 'State', 'Cannot open the folder: %s' % e)


def still_size(comp):
	s = comp.par.Size.eval()
	i = comp.op('in1')
	w, h = (i.width, i.height) if i is not None and i.width > 1 else (1280, 720)
	if s == 'half':
		return max(16, w // 2), max(16, h // 2)
	if s == 'custom':
		return int(comp.par.Customsize1.eval()), int(comp.par.Customsize2.eval())
	return w, h
'''
ut = make(textDAT, 'util', 0, 300)
ut.par.language = 'python'
ut.text = UTIL
U = "op('util').module."
P = 'parent().par.'

# ---------------------------------------------------------------------------
# 3. Imagen: paso directo y rama de la foto
# ---------------------------------------------------------------------------
ALPHA = '''// stillXPORT: alfa de la foto. Entrada premultiplicada (como sale de los módulos de la librería).
//   Flatten: sobre el color de fondo, opaca (lo que se ve) · Keep: alfa recta (los PNG / TIFF guardan el color sin
//   premultiplicar: si no, los bordes salen oscuros) · Opaque: el color tal cual, alfa 1.
uniform vec4 uA;    // modo (0 flatten, 1 keep, 2 opaque), fondo r g b en uB
uniform vec4 uB;
out vec4 fragColor;
void main() {
	vec4 c = texture(sTD2DInputs[0], vUV.st);
	vec4 o;
	if (uA.x < 0.5) o = vec4(c.rgb + uB.rgb * (1.0 - c.a), 1.0);
	else if (uA.x < 1.5) o = c.a > 1e-5 ? vec4(c.rgb / c.a, c.a) : vec4(0.0);
	else o = vec4(c.rgb, 1.0);
	fragColor = TDOutputSwizzle(o);
}
'''
i1 = make(inTOP, 'in1', 0, 0)
i1.par.label = 'image'
o1 = make(outTOP, 'out1', 875, 150)
connect(o1, 0, i1)
o1.par.label = 'image (thru)'
rs = make(resolutionTOP, 'st_size', 175, 0)
connect(rs, 0, i1)
setpar(rs, 'outputresolution', 'custom')
setexpr(rs, 'resolutionw', U + 'still_size(parent())[0]')
setexpr(rs, 'resolutionh', U + 'still_size(parent())[1]')
ga = make(glslTOP, 'st_alpha', 350, 0)
connect(ga, 0, rs)
ash = make(textDAT, 'st_alpha_shader', 350, 150)
ash.par.language = 'glsl'
ash.text = ALPHA
ash.dock = ga
setpar(ga, 'pixeldat', 'st_alpha_shader')
setexpr(ga, 'format', "'rgba16float' if parent().par.Format.eval() == 'exr' else 'rgba8fixed'")
ga.seq.vec.numBlocks = 2
setpar(ga, 'vec0name', 'uA')
setexpr(ga, 'vec0valuex', "['flatten', 'keep', 'opaque'].index(parent().par.Alpha.eval())")
setpar(ga, 'vec1name', 'uB')
for cn, ch in zip('xyz', 'rgb'):
	setexpr(ga, 'vec1value' + cn, P + 'Background' + ch)
for d in list(ga.docked):
	if d is not ash:
		d.destroy()
ns = make(nullTOP, 'null_still', 525, 0)
connect(ns, 0, ga)
m = make(moviefileoutTOP, 'mfo', 700, 0)
connect(m, 0, ns)
setpar(m, 'type', 'image')
setpar(m, 'file', '')
setpar(m, 'record', False)

# ---------------------------------------------------------------------------
# 4. Tempo (reloj común)
# ---------------------------------------------------------------------------
br = make(constantCHOP, 'beat_rate', 0, -300)
setpar(br, 'const0name', 'rate')
setexpr(br, 'const0value', U + 'rate(parent())')
bs = make(speedCHOP, 'beat_speed', 175, -300)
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
lcd = make(textDAT, 'libclock', 525, -150)
lcd.par.language = 'python'
lcd.text = LIBCLOCK
bl = make(constantCHOP, 'beat_lib', 175, -450)
setpar(bl, 'const0name', 'rate')
setexpr(bl, 'const0value', "op('libclock').module.held(parent(), op('beat_rate')[0].eval() > 0)")
bw = make(switchCHOP, 'beat_src', 350, -300)
connect(bw, 0, bs)
connect(bw, 1, bl)
setexpr(bw, 'index', "1 if parent().par.Sync.eval() == 'timeline' else 0")
nb = make(nullCHOP, 'null_beats', 525, -300)
connect(nb, 0, bw)

# ---------------------------------------------------------------------------
# 5. Estado → out2
# ---------------------------------------------------------------------------
sc = make(constantCHOP, 'state', 0, -650)
for i, n in enumerate(('armed', 'shot', 'count')):
	setpar(sc, 'const%dname' % i, n)
ns2 = make(nullCHOP, 'null_state', 175, -650)
connect(ns2, 0, sc)
o2 = make(outCHOP, 'out2', 350, -650)
connect(o2, 0, ns2)
o2.par.label = 'state'
tl = make(tableDAT, 'tile_label', 0, -800)
if tl.numRows != 1 or tl.numCols != 1:
	tl.clear()
	tl.appendRow(['READY'])

# ---------------------------------------------------------------------------
# 6. Ejecutores
# ---------------------------------------------------------------------------
te = make(executeDAT, 'tick_exec', 700, -300)
setpar(te, 'framestart', True)
te.text = '''def onFrameStart(frame):
	op('util').module.tick(parent())
	return

def onStart():
	return

def onCreate():
	return

def onExit():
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
pe = make(parameterexecuteDAT, 'snap_exec', 700, -450)
setpar(pe, 'op', '..')
setpar(pe, 'pars', 'Snap Openfolder')
setpar(pe, 'onpulse', True)
setpar(pe, 'valuechange', False)
pe.text = '''def onPulse(par):
	u = op('util').module
	if par.name == 'Snap':
		u.snap_pulse(parent())
	elif par.name == 'Openfolder':
		u.open_folder(parent())
	return

def onValueChange(par, prev):
	return

def onValuesChanged(changes):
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
pe.cook(force=True)
if comp.par.opviewer.mode != ParMode.EXPRESSION:
	comp.par.opviewer = './out1'
print('build1: hecho')
