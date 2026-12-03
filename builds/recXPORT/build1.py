# recXPORT — build1: motor de grabación (fase 1)
# Ejecutar DENTRO del COMP (Text DAT build1 → Run Script). Idempotente; conserva los valores del panel.
#
#   Categoría XPORT: in1 TOP → archivo en disco; out1 = in1 tal cual (para ponerlo en mitad de una cadena sin
#   coste); out2 CHOP de estado (armed, recording, progress, takes) para LEDs.
#   Record: arma y empieza Now / en el siguiente beat / compás / 4 compases del reloj común (libclock); Length Free
#   (hasta Stop) / Seconds / Bars (1–32 compases, la duración exacta en frames: loops limpios). Nombre único:
#   Title + fecha y hora o Title + número.
#
#   in1 → rec_size (Resolution TOP: Input / Half / Custom) → null_rec → mfo (Movie File Out, el archivo)
#   in1 → out1
#   tempo: beat_rate → beat_speed / beat_lib (libclock) → beat_src → null_beats
#   tick_exec (Execute, onFrameStart) → util.tick: no hace nada en reposo (unos µs); armado / grabando decide el
#   frame de inicio y de fin. rec_exec (Parameter Execute) → Record / Stop / Open Folder.
#   state (Constant CHOP: armed, recording, progress, takes, saved, arming) → null_state → out2; tile_label (texto)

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
pg = page('Record')
pulse(pg, 'Record', 'Record (arm / cancel / stop)')
pulse(pg, 'Stop', 'Stop')
p = menu(pg, 'Start', 'Start', ['now', 'beat', 'bar', 'phrase'], ['Now', 'Next Beat', 'Next Bar', 'Next 4 Bars'], 'bar')
p.startSection = True
menu(pg, 'Length', 'Length', ['free', 'seconds', 'bars'], ['Free (until Stop)', 'Seconds', 'Bars'], 'bars')
num(pg, 'f', 'Seconds', 'Seconds', 10.0, 0.5, 120.0, (True, False))
menu(pg, 'Bars', 'Bars', ['1', '2', '4', '8', '16', '32'], ['1', '2', '4', '8', '16', '32'], '4')
toggle(pg, 'Stopatbar', 'Stop at Bar End (Free)', True)
comp.par.Seconds.enableExpr = "me.par.Length == 'seconds'"
comp.par.Bars.enableExpr = "me.par.Length == 'bars'"
comp.par.Stopatbar.enableExpr = "me.par.Length == 'free'"

pg = page('File')
text(pg, 'Folder', 'Folder (empty = Documents/recXPORT)', '', 'folder')
text(pg, 'Title', 'Title', 'show')
menu(pg, 'Naming', 'Naming', ['date', 'number'], ['Title + Date and Time', 'Title + Number'], 'date')
toggle(pg, 'Addinfo', 'Add Length and BPM', False)
pulse(pg, 'Openfolder', 'Open Folder')

pg = page('Format')
# Medido (1280 × 720 a 60 fps): por encima de ~10 MB/s el Movie File Out se bloquea a ratos en tomas largas (a partir
# de ~10 s). Con la imagen del autor (printFX, mucho grano): Motion JPEG 39 MB/s (61 tirones de hasta 3 s en 22 s), HAP
# 26,5 (4), ProRes 422 Proxy 5,8 y HAP a media resolución 6,9 (0). El peso depende de la imagen: Proxy es el más
# estable, por eso es el de por defecto. H.264 por GPU (1–3 MB/s) pide licencia comercial.
CODECS = ['prores422proxy', 'mjpa', 'hap', 'hapq', 'hapr', 'prores422', 'prores4444', 'notchlc', 'h264']
CODECL = ['ProRes 422 Proxy (light, recommended)', 'Motion JPEG (light on clean images, very heavy on grain)',
		  'HAP (heavy: use Size Half for long takes)', 'HAP Q (heavy)', 'HAP R (alpha, heavy)', 'ProRes 422 (heavy)',
		  'ProRes 4444 (alpha, heavy)', 'NotchLC (very heavy)', 'H.264 NVIDIA (Commercial license only)']
menu(pg, 'Codec', 'Codec', CODECS, CODECL, 'prores422proxy')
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
readonly(text(pg, 'State', 'State', 'Idle'))
readonly(num(pg, 'f', 'Progress', 'Progress', 0.0, 0.0, 1.0, (True, True)))
readonly(num(pg, 'f', 'Elapsed', 'Elapsed (s)', 0.0, 0.0, 60.0, (True, False)))
readonly(num(pg, 'i', 'Dropped', 'Slow Frames (filled, this take)', 0, 0, 10, (True, False)))
readonly(num(pg, 'i', 'Takes', 'Takes', 0, 0, 10, (True, False)))
readonly(text(pg, 'Lastfile', 'Last File', ''))
readonly(text(pg, 'Diskfree', 'Disk Free', ''))
readonly(text(pg, 'Measuredrate', 'Data Rate (this take, measured)', ''))
p = text(pg, 'Datarate', 'Data Rate (estimate, grainy image)', '')
p.readOnly = False
p.expr = "me.op('util').module.data_rate_text(me)"
p.mode = ParMode.EXPRESSION
p.readOnly = True

pg = page('About')
for name, label, val in (('Version', 'Version', VERSION), ('Module', 'Module', 'recXPORT · Módulo 42 · XPORT'),
						 ('Docs', 'Docs', 'docs/modulos/recXPORT_documentacion.md')):
	p = text(pg, name, label, val)
	p.readOnly = False
	p.val = val
	p.readOnly = True
try:
	order = ['Record', 'File', 'Format', 'Audio', 'Tempo', 'Status', 'About']
	comp.sortCustomPages(*[n for n in order if n in [x.name for x in comp.customPages]])
except Exception as e:
	print('build1: AVISO, no pude ordenar páginas:', e)
print('build1: parámetros OK')

# ---------------------------------------------------------------------------
# 2. util: reloj, nombres y máquina de estados
# ---------------------------------------------------------------------------
UTIL = '''# util de recXPORT: reloj, nombre único y máquina de estados (idle → armed → recording → idle).
# tick() corre en cada frame desde tick_exec pero en reposo sale al momento. El frame de inicio es el primero en
# el que el reloj pasa el golpe elegido; el de fin, cuando han pasado los frames de la duración (tiempo real: con
# frames lentos el Movie File Out repite el anterior: el archivo dura lo justo y el audio sigue en sincronía;
# se cuentan en Dropped).
import datetime
import time
import math
import os
import re
import shutil

STATE = {}
CODEC = {'hap': ('hap', 'hap'), 'hapq': ('hap', 'hapq'), 'hapr': ('hap', 'hapr'), 'prores422': ('prores', 'prores422'),
		 'prores422proxy': ('prores', 'prores422proxy'), 'prores4444': ('prores', 'prores4444'), 'notchlc': ('notchlc', ''),
		 'mjpa': ('mjpa', ''), 'h264': ('h264', '')}
# Bytes por píxel y frame con una imagen con mucho grano (el peor caso real: printFX), medidos a 1280 × 720 a 60 fps;
# HAP Q / R, 4444 y NotchLC estimados. Con imágenes limpias Motion JPEG pesa mucho menos (~4 MB/s).
BPP = {'mjpa': 0.7, 'prores422proxy': 0.105, 'hap': 0.48, 'hapq': 0.96, 'hapr': 0.96, 'prores422': 0.45,
	   'prores4444': 0.9, 'notchlc': 1.25, 'h264': 0.03}
SAFE_MBS = 10.0                                    # por encima, tirones medidos en tomas largas


def data_rate(comp):
	w, h = rec_size(comp)
	return w * h * project.cookRate * BPP.get(comp.par.Codec.eval(), 0.5) / 1e6


def data_rate_text(comp):
	if not comp.inputConnectors[0].connections:
		return 'no image on in1'
	r = data_rate(comp)
	return 'up to ≈ %.0f MB/s%s' % (r, '  ·  heavy: long takes may stutter' if r > SAFE_MBS else '')


def measure_rate(comp, st):
	"""Durante la toma, cada 2 s: cuánto crece el archivo (MB/s). Por encima de SAFE_MBS, aviso HEAVY."""
	try:
		sz = os.path.getsize(st['file'])
	except Exception:
		return
	now = time.perf_counter()
	if st.get('rt') is not None and now > st['rt']:
		mbs = (sz - st['rsz']) / 1e6 / (now - st['rt'])
		st['mbs'] = mbs
		set_ro(comp, 'Measuredrate', '%.1f MB/s%s' % (mbs, '  ·  HEAVY: may stutter (try ProRes Proxy or Size Half)' if mbs > SAFE_MBS else ''))
	st['rt'], st['rsz'] = now, sz


def st_of(comp):
	return STATE.setdefault(comp.path, {'mode': 'idle', 'target': 0.0, 'f0': 0, 'ticks': 0, 'nframes': 0,
										'stopbeat': None, 'b0': 0.0, 'file': '', 'last_ui': None, 'disk_t': -1e9})


def rate(comp):
	"""Beats por segundo (lo integra beat_speed)."""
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


def rec_dir(comp):
	d = comp.par.Folder.eval().strip()
	return d if d else os.path.join(os.path.expanduser('~'), 'Documents', 'recXPORT')


def clean(s):
	s = ''.join(ch if (ch.isalnum() or ch in ' -_') else '_' for ch in s).strip().replace(' ', '_')
	return s or 'rec'


def length_tag(comp):
	L = comp.par.Length.eval()
	bpm = rate(comp) * 60.0
	if L == 'bars':
		n = int(comp.par.Bars.eval())
		return '%dbar%s_%gbpm' % (n, '' if n == 1 else 's', round(bpm, 1))
	if L == 'seconds':
		return '%gs_%gbpm' % (round(comp.par.Seconds.eval(), 2), round(bpm, 1))
	return '%gbpm' % round(bpm, 1)


def new_file(comp):
	"""Ruta única: Title_fecha_hora o Title_NNN (siguiente número libre de ese título); nunca sobrescribe."""
	d = rec_dir(comp)
	os.makedirs(d, exist_ok=True)
	title = clean(comp.par.Title.eval())
	info = ('_' + length_tag(comp)) if comp.par.Addinfo.eval() else ''
	if comp.par.Naming.eval() == 'number':
		pat = re.compile(r'^' + re.escape(title) + r'_(\\d+)(_|\\.)', re.IGNORECASE)
		used = [int(m.group(1)) for f in os.listdir(d) for m in [pat.match(f)] if m]
		base = '%s_%03d%s' % (title, (max(used) + 1) if used else 1, info)
	else:
		base = '%s_%s%s' % (title, datetime.datetime.now().strftime('%Y-%m-%d_%H%M%S'), info)
	path = os.path.join(d, base + '.mov')
	k = 2
	while os.path.exists(path):
		path = os.path.join(d, '%s_%d.mov' % (base, k))
		k += 1
	return path


def disk_free(comp):
	try:
		d = rec_dir(comp)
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


def write_state(comp, armed, rec, prog, arming=0.0):
	"""out2 y el tile: armed, recording, progress, takes, (saved lo pone finish), arming (0–1 hasta el arranque)."""
	s = comp.op('state')
	for i, v in ((0, armed), (1, rec), (2, prog), (3, comp.par.Takes.eval()), (5, arming)):
		q = getattr(s.par, 'const%dvalue' % i)
		if q.eval() != v:
			q.val = v


def label(comp, s):
	"""Texto del tile (tabla tile_label): se reescribe solo si cambia, así su Text TOP no cocina cada frame."""
	d = comp.op('tile_label')
	if d is not None and d[0, 0].val != s:
		d[0, 0] = s


def saved_off(comp, token):
	"""A los 3 s de guardar: fuera el verde (si no ha empezado otra toma)."""
	st = st_of(comp)
	if st.get('token') == token and st['mode'] == 'idle':
		comp.op('state').par.const4value = 0
		label(comp, 'READY')


def audio_setup(comp, m):
	"""Audio de la toma (build3 la redefine). Sin build3: sin audio."""
	m.par.audiochop = ''


def setup_mfo(comp):
	m = comp.op('mfo')
	codec, typ = CODEC.get(comp.par.Codec.eval(), ('hap', 'hap'))
	m.par.videocodec = codec
	if typ and typ in m.par.videocodectype.menuNames:
		m.par.videocodectype = typ
	m.par.fps = project.cookRate
	return m


def arm(comp):
	"""Record: arma (o empieza ya con Start = Now)."""
	st = st_of(comp)
	start = comp.par.Start.eval()
	b = beats(comp)
	unit = {'now': 0, 'beat': 1, 'bar': bpb(comp), 'phrase': 4 * bpb(comp)}[start]
	gb = disk_free(comp)
	set_ro(comp, 'Diskfree', ('%.1f GB' % gb) if gb >= 0 else '?')
	if gb >= 0 and gb < 2.0:
		set_ro(comp, 'State', 'Low disk space (%.1f GB): not recording' % gb)
		label(comp, 'LOW DISK SPACE')
		return
	st['mode'] = 'armed'
	st['barm'] = b
	st['token'] = st.get('token', 0) + 1
	comp.op('state').par.const4value = 0
	label(comp, 'ARMED')
	# Now: empieza en el inicio del frame siguiente (como los demás: así la duración en frames es exacta)
	st['target'] = -1e12 if unit == 0 else (math.floor(b / unit + 1e-6) + 1) * unit


def begin(comp, b):
	st = st_of(comp)
	m = setup_mfo(comp)
	try:
		path = new_file(comp)
	except Exception as e:
		st['mode'] = 'idle'
		set_ro(comp, 'State', 'Folder error: %s' % e)
		label(comp, 'FOLDER ERROR')
		write_state(comp, 0, 0, 0)
		return
	m.par.file = path
	audio_setup(comp, m)
	m.par.record = True
	L = comp.par.Length.eval()
	fps = project.cookRate
	if L == 'bars':
		st['nframes'] = int(round(int(comp.par.Bars.eval()) * bpb(comp) / max(rate(comp), 1e-6) * fps))
	elif L == 'seconds':
		st['nframes'] = int(round(comp.par.Seconds.eval() * fps))
	else:
		st['nframes'] = 0
	st.update({'mode': 'recording', 'f0': absTime.frame, 'ticks': 0, 'stopbeat': None, 'b0': b, 'file': path,
			   'rt': None, 'rsz': 0, 'mbs': 0.0})
	set_ro(comp, 'Measuredrate', '…')
	set_ro(comp, 'Dropped', 0)
	set_ro(comp, 'Lastfile', path)


def finish(comp):
	st = st_of(comp)
	comp.op('mfo').par.record = False
	st['mode'] = 'idle'
	set_ro(comp, 'Takes', comp.par.Takes.eval() + 1)
	n = absTime.frame - st['f0']                    # frames del archivo (el Movie File Out rellena los lentos)
	set_ro(comp, 'State', 'Saved %s (%d frames, %.2f s)' % (os.path.basename(st['file']), n, n / project.cookRate))
	set_ro(comp, 'Progress', 0.0)
	write_state(comp, 0, 0, 0)
	comp.op('state').par.const4value = 1
	label(comp, 'SAVED  ' + os.path.basename(st['file']))
	run("args[0].op('util').module.saved_off(args[0], args[1])", comp, st['token'], delayFrames=int(project.cookRate * 3))


def cancel(comp):
	st = st_of(comp)
	st['mode'] = 'idle'
	set_ro(comp, 'State', 'Cancelled')
	label(comp, 'READY')
	write_state(comp, 0, 0, 0)


def stop(comp):
	"""Stop: armado → cancela; grabando → para ya, o (Free + Stop at Bar End) al final del compás."""
	st = st_of(comp)
	if st['mode'] == 'armed':
		cancel(comp)
	elif st['mode'] == 'recording':
		if comp.par.Length.eval() == 'free' and comp.par.Stopatbar.eval():
			u = bpb(comp)
			b = beats(comp)
			st['stopbeat'] = (math.floor(b / u + 1e-6) + 1) * u
		else:
			finish(comp)


def record_pulse(comp):
	"""Record en un solo pad: reposo → arma; armado → cancela; grabando → Stop."""
	mode = st_of(comp)['mode']
	if mode == 'idle':
		arm(comp)
	else:
		stop(comp)


def tick(comp):
	st = STATE.get(comp.path)
	if st is None or st['mode'] == 'idle':
		return
	if st['mode'] == 'armed':
		b = beats(comp)
		if b >= st['target'] - 1e-6:
			begin(comp, b)
		else:
			left = (st['target'] - b) / max(rate(comp), 1e-6)
			set_ro(comp, 'State', 'Armed: starts in %.1f s' % left)
			span = st['target'] - st['barm']
			write_state(comp, 1, 0, 0, round(min(1.0, max(0.0, (b - st['barm']) / span)), 3) if span > 0 else 0.0)
			label(comp, 'ARMED  ·  %d' % int(math.ceil(st['target'] - b - 1e-6)))
			return
	# grabando: este frame se escribe (record ya está activo cuando el Movie File Out cocina)
	el = absTime.frame - st['f0']                  # frames de tiempo real ya escritos o perdidos antes de este
	# Fin por frames del timeline: el Movie File Out escribe un frame por frame del timeline (los lentos los
	# rellena repitiendo) y el audio sigue al mismo reloj; tras un parón de 0,9 s el reloj de pared daba 210
	# frames en un archivo de 240 esperados, y el timeline, los 240 exactos.
	if st['nframes'] and el >= st['nframes']:
		finish(comp)
		return
	if st['stopbeat'] is not None and beats(comp) >= st['stopbeat'] - 1e-6:
		finish(comp)
		return
	st['ticks'] += 1
	set_ro(comp, 'Dropped', max(0, el + 1 - st['ticks']))
	prog = min(1.0, (el + 1) / st['nframes']) if st['nframes'] else 0.0
	set_ro(comp, 'Elapsed', round((el + 1) / project.cookRate, 2))
	set_ro(comp, 'Progress', round(prog, 3))
	if comp.par.Length.eval() == 'bars':
		bars = (el + 1) / project.cookRate * rate(comp) / bpb(comp)
		set_ro(comp, 'State', 'Recording %.1f / %s bars' % (bars, comp.par.Bars.eval()))
		label(comp, 'REC  %d / %s BARS%s' % (min(int(bars) + 1, int(comp.par.Bars.eval())), comp.par.Bars.eval(), heavy_tag(st)))
	elif st['nframes']:
		set_ro(comp, 'State', 'Recording %.1f / %g s' % ((el + 1) / project.cookRate, comp.par.Seconds.eval()))
		label(comp, 'REC  %d / %g S%s' % (int((el + 1) / project.cookRate), comp.par.Seconds.eval(), heavy_tag(st)))
	else:
		set_ro(comp, 'State', 'Recording %.1f s%s' % ((el + 1) / project.cookRate, ' (stops at bar end)' if st['stopbeat'] else ''))
		label(comp, 'REC  %d S%s%s' % (int((el + 1) / project.cookRate), '  ·  STOPPING' if st['stopbeat'] else '', heavy_tag(st)))
	write_state(comp, 0, 1, prog)
	if absTime.seconds - st['disk_t'] > 2.0:
		st['disk_t'] = absTime.seconds
		measure_rate(comp, st)
		gb = disk_free(comp)
		set_ro(comp, 'Diskfree', ('%.1f GB' % gb) if gb >= 0 else '?')
		if 0 <= gb < 0.5:
			finish(comp)
			set_ro(comp, 'State', 'Stopped: disk almost full')
			label(comp, 'STOPPED: DISK FULL')


def heavy_tag(st):
	return '  ·  HEAVY %.0f MB/s' % st['mbs'] if st.get('mbs', 0.0) > SAFE_MBS else ''


def open_folder(comp):
	d = rec_dir(comp)
	try:
		os.makedirs(d, exist_ok=True)
		os.startfile(d)
	except Exception as e:
		set_ro(comp, 'State', 'Cannot open the folder: %s' % e)


def rec_size(comp):
	"""Resolución de la grabación (la licencia no comercial no pasa de 1280 px por lado)."""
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
# 3. Imagen: paso directo y rama de grabación
# ---------------------------------------------------------------------------
i1 = make(inTOP, 'in1', 0, 0)
i1.par.label = 'image'
o1 = make(outTOP, 'out1', 875, 150)
connect(o1, 0, i1)
o1.par.label = 'image (thru)'
rs = make(resolutionTOP, 'rec_size', 175, 0)
connect(rs, 0, i1)
setpar(rs, 'outputresolution', 'custom')
setexpr(rs, 'resolutionw', U + 'rec_size(parent())[0]')
setexpr(rs, 'resolutionh', U + 'rec_size(parent())[1]')
nr = make(nullTOP, 'null_rec', 350, 0)
connect(nr, 0, rs)
m = make(moviefileoutTOP, 'mfo', 525, 0)
connect(m, 0, nr)
setpar(m, 'type', 'movie')
setpar(m, 'moviecontainer', 'mov')
setpar(m, 'record', False)
setpar(m, 'file', '')
setexpr(m, 'fps', 'project.cookRate')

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
for i, n in enumerate(('armed', 'recording', 'progress', 'takes', 'saved', 'arming')):
	setpar(sc, 'const%dname' % i, n)
tl = make(tableDAT, 'tile_label', 0, -800)          # texto del tile (util.label; lo dibuja build2)
if tl.numRows != 1 or tl.numCols != 1:
	tl.clear()
	tl.appendRow(['READY'])
ns = make(nullCHOP, 'null_state', 175, -650)
connect(ns, 0, sc)
o2 = make(outCHOP, 'out2', 350, -650)
connect(o2, 0, ns)
o2.par.label = 'state'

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
pe = make(parameterexecuteDAT, 'rec_exec', 700, -450)
setpar(pe, 'op', '..')
setpar(pe, 'pars', 'Record Stop Openfolder')
setpar(pe, 'onpulse', True)
setpar(pe, 'valuechange', False)
pe.text = '''def onPulse(par):
	u = op('util').module
	if par.name == 'Record':
		u.record_pulse(parent())
	elif par.name == 'Stop':
		u.stop(parent())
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
