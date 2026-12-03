# mediaGEN — build1: archivos de una carpeta (GIF / imagen / vídeo) que cambian a tempo (fase 1: motor)
# Ejecutar DENTRO del COMP (Text DAT build1 → Run Script). Idempotente; conserva el panel.
#
#   folder (Folder DAT) → util.files()                     (solo imagen / vídeo; vacío si no hay Folder)
#   beat_rate → beat_speed (Speed) → null_beats → limit_every (floor a Every) → slope_every → null_step
#   null_step → exec_beat (offToOn) ─┐
#   in1 (In CHOP) → exec_in (offToOn) ┴→ util.advance()   (Python solo en el cambio, nunca por frame)
#   movie_a ┐ uno se ve; el otro tiene ya cargado el siguiente → en el cambio solo se intercambian
#   movie_b ┴→ glsl_media (encaje + transform + extend + fade A↔B) → null_out → out1
#   mix_target (0 = A, 1 = B) → mix_rate (±1/Fade) → mix_ramp (Speed, 0..1) → null_mix → uC.x y Speed de cada Movie
#
# Estado en comp.storage['md']: show ('a' / 'b'), cur (archivo visible), nxt (precargado).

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

def slider(p, default, lo, hi, clamp_lo=None, clamp_hi=None):
	p.default = p.val = default
	p.normMin, p.normMax = lo, hi
	p.clampMin = clamp_lo is not None
	p.clampMax = clamp_hi is not None
	if clamp_lo is not None:
		p.min = clamp_lo
	if clamp_hi is not None:
		p.max = clamp_hi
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

# ---------------------------------------------------------------------------
# 1. Parámetros
# ---------------------------------------------------------------------------
PAGES = ('Media', 'Trigger', 'Transform', 'Output', 'About')
saved = snapshot(PAGES)
for pg in list(comp.customPages):
	if pg.name in PAGES:
		pg.destroy()

pg = comp.appendCustomPage('Media')
p = pg.appendFolder('Folder', label='Folder')[0]; p.default = p.val = ''   # vacío: portable
menu(pg, 'Order', 'Order', ['random', 'sequential'], ['Random (no repeat)', 'Sequential'], 'random')
pg.appendPulse('Next', label='Next')
pg.appendPulse('Rescan', label='Rescan Folder')
p = slider(pg.appendFloat('Playspeed', label='Play Speed (GIF / video)')[0], 1.0, 0, 4, 0); p.startSection = True
p = pg.appendStr('Current', label='Current File')[0]; p.readOnly = True; p.startSection = True
p = pg.appendInt('Files', label='Files in Folder')[0]; p.readOnly = True
p = pg.appendStr('Warning', label='Warning')[0]; p.readOnly = True

pg = comp.appendCustomPage('Trigger')
menu(pg, 'Trigger', 'Trigger', ['beat', 'input', 'both', 'manual', 'hit', 'beathit'],   # hit / beathit: build5 (1.2)
	 ['Beat', 'Input (in1 pulses)', 'Beat + Input', 'Manual (Next only)', 'Audio Hit (in1)', 'Beat + Audio Hit'], 'beat')
menu(pg, 'Every', 'Every (beats)', ['0.25', '0.5', '1', '2', '4', '8'], ['1/4', '1/2', '1', '2', '4', '8'], '1')
p = menu(pg, 'Sync', 'Tempo Sync', ['timeline', 'manual', 'free'], ['Timeline Tempo', 'Manual BPM', 'Free (1 beat = 1 s)'], 'timeline')
p.startSection = True
slider(pg.appendFloat('Bpm', label='Manual BPM')[0], 120.0, 40, 200, 1)
p = slider(pg.appendFloat('Fade', label='Fade (s, 0 = cut; max 80% of Every)')[0], 0.0, 0, 2, 0); p.startSection = True

pg = comp.appendCustomPage('Transform')
menu(pg, 'Fit', 'Fit', ['fill', 'fit', 'fitoutside', 'native'], ['Fill (stretch)', 'Fit Best', 'Fit Outside', 'Native Resolution'], 'fitoutside')
p = slider(pg.appendFloat('Scale', label='Scale')[0], 1.0, 0, 4, 0); p.startSection = True
slider(pg.appendFloat('Rotate', label='Rotate (deg)')[0], 0.0, -180, 180)
slider(pg.appendFloat('Posx', label='Position X')[0], 0.0, -1, 1)
slider(pg.appendFloat('Posy', label='Position Y')[0], 0.0, -1, 1)
p = toggle(pg, 'Flipx', 'Flip X'); p.startSection = True
toggle(pg, 'Flipy', 'Flip Y')
menu(pg, 'Extend', 'Extend (outside the image)', ['zero', 'hold', 'repeat', 'mirror'],
	 ['Zero (background)', 'Hold', 'Repeat', 'Mirror'], 'zero')

pg = comp.appendCustomPage('Output')
menu(pg, 'Outres', 'Output Resolution', ['project', 'custom'], ['Project', 'Custom'], 'project')
for sub, v in zip(pg.appendInt('Outsize', label='Custom Size', size=2), (1920, 1080)):
	sub.default = sub.val = v
	sub.min = sub.normMin = 1
	sub.clampMin = True
	sub.normMax = 3840
	try:
		sub.enableExpr = "me.par.Outres == 'custom'"
	except Exception as e:
		print('build1: AVISO, enableExpr:', e)
for sub, v in zip(pg.appendRGBA('Background', label='Background'), (0, 0, 0, 1)):
	sub.default = sub.val = v

pg = comp.appendCustomPage('About')
for name, label, val in (('Version', 'Version', '1.0.0'),
						 ('Module', 'Module', 'mediaGEN · Módulo 22 · GEN (antes GIFPlayer)'),
						 ('Docs', 'Docs', 'docs/modulos/mediaGEN_documentacion.md')):
	p = pg.appendStr(name, label=label)[0]
	p.default = p.val = val
	p.readOnly = True

restore(saved)
print('build1: parámetros OK')

# ---------------------------------------------------------------------------
# 2. Lógica
# ---------------------------------------------------------------------------
UTIL = '''# util: carpeta, orden, A/B con precarga, reloj de beats, resolución.
import os
import random

EXT = {'jpg', 'jpeg', 'png', 'gif', 'tif', 'tiff', 'bmp', 'tga', 'exr', 'webp', 'dds',
	   'mov', 'mp4', 'm4v', 'avi', 'mkv', 'webm', 'mpg', 'mpeg', 'wmv'}
RETRIES = 120                                   # frames que se espera a que abra el precargado

def files(comp):
	# Rutas de imagen/vídeo de la carpeta, ordenadas. Vacío si no hay Folder (el Folder DAT con
	# la ruta vacía listaría la carpeta del proyecto).
	if not comp.par.Folder.eval():
		return []
	t = comp.op('folder')
	if t is None or t.numRows < 2 or t[0, 'path'] is None:
		return []
	out = []
	for r in range(1, t.numRows):
		p = t[r, 'path'].val
		if os.path.splitext(p)[1].lstrip('.').lower() in EXT:
			out.append(p)
	return sorted(out)

def count(comp):
	return len(files(comp))

def state(comp):
	return comp.fetch('md', {'show': 'a', 'cur': '', 'nxt': ''}, search=False)

def movie(comp, which):
	return comp.op('movie_' + which)

def pick(comp, fs, after):
	# Siguiente archivo: Sequential = el que sigue a `after`; Random = al azar, nunca `after`.
	if not fs:
		return ''
	if comp.par.Order.eval() == 'sequential':
		i = fs.index(after) + 1 if after in fs else 0
		return fs[i % len(fs)]
	pool = [f for f in fs if f != after] or fs
	return random.choice(pool)

def load(comp, which, path):
	m = movie(comp, which)
	if m.par.file.eval() != path:
		m.par.file = path
	if path:                                    # sin archivo no se fuerza el cook (aviso "File not found")
		warm(comp, which, 0)

def warm(comp, which, n):
	# El Movie File In oculto (Speed 0) no lo pide nadie: se le fuerza un cook por frame hasta que
	# termina de abrir (o hasta RETRIES frames).
	m = movie(comp, which)
	m.cook(force=True)
	if getattr(m, 'isFileOpening', False) and n < RETRIES:
		run('args[0].op("util").module.warm(args[0], args[1], args[2])', comp, which, n + 1, delayFrames=1)

def randomize(comp, which):
	# Random on Change (build2): valores al azar de la fuente `which` (columna a / b de rand_state,
	# que leen los uniforms uRand0/uRand1/uRandF). Sin build2 no hace nada.
	t = comp.op('rand_state')
	p = comp.par
	if t is None or getattr(p, 'Randrotate', None) is None:
		return
	def r(amp):
		return random.uniform(-amp, amp)
	pos = p.Randpos.eval()
	vals = {'rot': r(p.Randrotate.eval()), 'posx': r(pos), 'posy': r(pos), 'scale': r(p.Randscale.eval()),
			'flip': float(bool(p.Randflip.eval()) and random.random() < 0.5)}
	for k, v in vals.items():
		t[k, which] = round(v, 5)

def set_mix(comp, show):
	comp.op('mix_target').par.const0value = 1.0 if show == 'b' else 0.0

def init(comp):
	# (Re)arranque: un archivo visible en A y el siguiente precargado en B.
	fs = files(comp)
	cur = pick(comp, fs, '') if comp.par.Order.eval() == 'random' else (fs[0] if fs else '')
	nxt = pick(comp, fs, cur)
	load(comp, 'a', cur)
	load(comp, 'b', nxt)
	randomize(comp, 'a')
	randomize(comp, 'b')
	set_mix(comp, 'a')
	ramp = comp.op('mix_ramp')                  # arranque sin fade: A al 100 % ya
	ramp.par.resetvalue = 0
	ramp.par.resetpulse.pulse()
	comp.store('md', {'show': 'a', 'cur': cur, 'nxt': nxt, 'token': 0, 'pending': False})
	comp.par.Current = os.path.basename(cur)
	comp.par.Warning = warning(comp, fs)
	if 'md_wait' in comp.storage:
		comp.unstore('md_wait')

def ready(m):
	if getattr(m, 'isFileOpening', False):
		return False
	return bool(getattr(m, 'isOpen', True))

def advance(comp, retry=0):
	# Cambio: el precargado pasa a verse; el que se veía carga el siguiente cuando acaba el fade.
	st = dict(state(comp))
	other = 'b' if st['show'] == 'a' else 'a'
	m = movie(comp, other)
	if not m.par.file.eval():
		init(comp)
		return
	if not ready(m):
		if retry < RETRIES:                      # aún abriendo: se reintenta un frame después
			comp.store('md_wait', True)
			run('args[0].op("util").module.advance(args[0], %d)' % (retry + 1), comp, delayFrames=1)
		return
	if 'md_wait' in comp.storage:
		comp.unstore('md_wait')
	if st.get('pending'):
		# Llega otro cambio antes de que se hiciera la precarga (fade largo / trigger rápido): el
		# oculto aún tiene el archivo anterior y se repetiría. Se precarga ya y se reintenta.
		preload(comp, st.get('token', 0))
		run('args[0].op("util").module.advance(args[0], 1)', comp, delayFrames=1)
		return
	try:
		m.par.cuepulse.pulse()                  # el GIF / vídeo empieza desde el principio
	except Exception:
		pass
	randomize(comp, other)                      # el que entra trae su giro / posición / escala al azar
	set_mix(comp, other)
	st['show'], st['cur'] = other, m.par.file.eval()
	comp.par.Current = os.path.basename(st['cur'])
	st['token'] = st.get('token', 0) + 1
	st['pending'] = True
	comp.store('md', st)
	frames = int(fade(comp) * float(project.cookRate)) + 2
	run('args[0].op("util").module.preload(args[0], args[1])', comp, st['token'], delayFrames=frames)

def preload(comp, token):
	# Carga el siguiente en el Movie File In que está oculto AHORA. Solo cuenta la última precarga
	# programada (token): si entretanto hubo otro cambio, esa ya se hizo.
	st = dict(state(comp))
	if not st.get('pending') or st.get('token') != token:
		return
	hidden = 'a' if st['show'] == 'b' else 'b'
	st['nxt'] = pick(comp, files(comp), st['cur'])
	st['pending'] = False
	comp.store('md', st)
	load(comp, hidden, st['nxt'])

def fade(comp):
	# Fade efectivo: con el trigger de Beat, como mucho el 80 % del intervalo entre cambios, para que
	# la precarga del siguiente llegue antes del próximo cambio.
	f = max(comp.par.Fade.eval(), 0.0)
	if comp.par.Trigger.eval() in ('beat', 'both'):
		r = rate(comp)
		if r > 0:
			f = min(f, 0.8 * float(comp.par.Every.eval()) / r)
	return f

HEAVY_MB = 2.0                                  # GIF o imagen por encima de esto: aviso

def warning(comp, fs):
	# Aviso del panel: GIF e imágenes se decodifican en el hilo principal al abrirse (tirones de
	# 30-140 ms medidos con GIF de 10-20 MB); en HAP abren en segundo plano.
	heavy = 0
	for f in fs:
		ext = os.path.splitext(f)[1].lstrip('.').lower()
		if ext in ('mov', 'mp4', 'm4v', 'avi', 'mkv', 'webm', 'mpg', 'mpeg', 'wmv'):
			continue
		try:
			if ext == 'gif' or os.path.getsize(f) > HEAVY_MB * 1e6:
				heavy += 1
		except OSError:
			pass
	if not heavy:
		return ''
	return '%d GIF / heavy images: may stutter on load. Convert with tools/convert_to_hap' % heavy

def trigger_on(comp, source):
	return comp.par.Trigger.eval() in (source, 'both')

def rate(comp):
	# Beats por segundo; lo integra beat_speed (los beats no saltan si cambia el tempo).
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

def project_size():
	win = op('/perform')
	c = win.par.winop.eval() if win is not None else None
	if c is not None and hasattr(c.par, 'w'):
		return int(c.par.w.eval()), int(c.par.h.eval())
	return 1280, 720

def size(comp):
	if comp.par.Outres.eval() == 'custom':
		return int(comp.par.Outsize1.eval()), int(comp.par.Outsize2.eval())
	return project_size()
'''
u = make(textDAT, 'util', 0, 400)
setpar(u, 'language', 'python')
u.text = UTIL

EXEC_CHOP = '''def offToOn(channel, sampleIndex, val, prev):
	op('util').module.advance(parent())
	return

def whileOn(channel, sampleIndex, val, prev):
	return

def onToOff(channel, sampleIndex, val, prev):
	return

def whileOff(channel, sampleIndex, val, prev):
	return

def valueChange(channel, sampleIndex, val, prev):
	return
'''
PEXEC = '''def onPulse(par):
	u = op('util').module
	if par.name == 'Next':
		u.advance(par.owner)
	elif par.name == 'Rescan':
		op('folder').par.refreshpulse.pulse()
		run('args[0].op("util").module.init(args[0])', par.owner, delayFrames=2)
	return

def onValueChange(par, prev):
	if par.name in ('Folder', 'Order'):
		run('args[0].op("util").module.init(args[0])', par.owner, delayFrames=2)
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
EXEC_START = '''def onStart():
	run('args[0].op("util").module.init(args[0])', parent(), delayFrames=2)
	return

def onCreate():
	run('args[0].op("util").module.init(args[0])', parent(), delayFrames=2)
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
# 3. Shader
# ---------------------------------------------------------------------------
SHADER = '''// mediaGEN: encaje al lienzo + transform + extend de A y B, fundido A↔B, sobre el fondo.
uniform vec4 uA;      // scale, giro (rad), posición x, y (normalizado: 0 = centro, 1 = borde)
uniform vec4 uB;      // fit (0 fill, 1 fit, 2 fit outside, 3 native), extend (0 zero, 1 hold, 2 repeat, 3 mirror), flip x, flip y
uniform vec4 uC;      // mezcla A↔B (0 = A, 1 = B)
uniform vec4 uBg;     // fondo RGBA (recto)
uniform vec4 uAnim;   // fase 2: spin (rad), scroll x, y (imágenes), pulso de escala (suma)
uniform vec4 uRand0;  // fase 2: al azar por cambio, de A: giro (rad), posición x, y, escala (suma)
uniform vec4 uRand1;  // fase 2: lo mismo de B (cada fuente lleva el suyo: el fade no salta)
uniform vec4 uRandF;  // fase 2: flip X al azar de A (x) y de B (y)

out vec4 fragColor;

vec2 InRes(int i) { return i == 0 ? uTD2DInfos[0].res.zw : uTD2DInfos[1].res.zw; }
vec4 InTex(int i, vec2 uv) { return i == 0 ? texture(sTD2DInputs[0], uv) : texture(sTD2DInputs[1], uv); }

vec4 Media(int i, vec2 pc, vec2 res) {
	vec2 I = max(InRes(i), vec2(1.0));
	int fit = int(uB.x + 0.5);
	vec2 S;                                                  // tamaño encajado en el lienzo (px)
	if (fit == 0)      S = res;
	else if (fit == 1) S = I * min(res.x / I.x, res.y / I.y);
	else if (fit == 2) S = I * max(res.x / I.x, res.y / I.y);
	else               S = I;
	vec4 rnd = i == 0 ? uRand0 : uRand1;
	float rflip = i == 0 ? uRandF.x : uRandF.y;
	float sc = max((uA.x + rnd.w) * (1.0 + uAnim.w), 0.001);
	float rot = uA.y + rnd.x + uAnim.x;
	vec2 q = pc - (uA.zw + rnd.yz) * 0.5 * res;
	float cs = cos(rot), sn = sin(rot);
	vec2 local = vec2(cs * q.x + sn * q.y, -sn * q.x + cs * q.y) / sc;   // transform inverso
	vec2 uv = local / S + 0.5 - uAnim.yz;
	if ((uB.z > 0.5) != (rflip > 0.5)) uv.x = 1.0 - uv.x;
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
	return InTex(i, uv) * m;
}

void main() {
	vec2 res = uTDOutputInfo.res.zw;
	vec2 pc = (vUV.st - 0.5) * res;
	float mx = clamp(uC.x, 0.0, 1.0);
	vec4 c;
	if (mx <= 0.001)      c = Media(0, pc, res);           // sin fade: una sola fuente
	else if (mx >= 0.999) c = Media(1, pc, res);
	else                  c = mix(Media(0, pc, res), Media(1, pc, res), mx);
	vec4 bg = vec4(uBg.rgb * uBg.a, uBg.a);
	fragColor = TDOutputSwizzle(c + bg * (1.0 - c.a));
}
'''

# ---------------------------------------------------------------------------
# 4. Red
# ---------------------------------------------------------------------------
P = 'parent().par.'
for name in ('fit1', 'out1', 'datto1', 'folder1', 'GIFPlayer', 'RandomNum', 'annotate1', 'constant1',
			 'transform1', 'SelectedGif', 'InTriggerRndm', 'folder1_callbacks'):   # restos de GIFPlayer
	o = comp.op(name)
	if o is not None and name != 'out1':
		o.destroy()

fo = make(folderDAT, 'folder', 0, 250)
setexpr(fo, 'rootfolder', P + 'Folder')
setexpr(fo, 'active', 'bool(%sFolder.eval())' % P)
setpar(fo, 'type', 'files')
setpar(fo, 'subfolders', False)
for d in list(fo.docked):                       # el Folder DAT crea y acopla su callbacks DAT: no se usa
	d.destroy()
setpar(fo, 'callbacks', '')

br = make(constantCHOP, 'beat_rate', 0, -350)
setpar(br, 'const0name', 'rate')
setexpr(br, 'const0value', "op('util').module.rate(parent())")
bs = make(speedCHOP, 'beat_speed', 175, -350)
connect(bs, 0, br)
nb = make(nullCHOP, 'null_beats', 350, -350)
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
lcd = make(textDAT, 'libclock', nb.nodeX + 175, nb.nodeY - 420)
lcd.par.language = 'python'
lcd.text = LIBCLOCK
bl = make(constantCHOP, 'beat_lib', bs.nodeX, bs.nodeY - 420)
setpar(bl, 'const0name', 'rate')                # mismo nombre de canal que beat_speed
setexpr(bl, 'const0value', "op('libclock').module.held(parent(), op('beat_rate')[0].eval() > 0)")
bw = make(switchCHOP, 'beat_src', nb.nodeX, nb.nodeY - 420)
connect(bw, 0, bs)
connect(bw, 1, bl)
setexpr(bw, 'index', "1 if parent().par.Sync.eval() == 'timeline' else 0")
connect(nb, 0, bw)
le = make(limitCHOP, 'limit_every', 525, -350)
connect(le, 0, nb)
setpar(le, 'type', 'off')
setpar(le, 'quantvalue', 'floor')
setexpr(le, 'vstep', 'float(%sEvery.eval())' % P)
se = make(slopeCHOP, 'slope_every', 700, -350)
connect(se, 0, le)
ns = make(nullCHOP, 'null_step', 875, -350)
connect(ns, 0, se)
setpar(ns, 'cooktype', 'always')               # un CHOP Execute no tira de su CHOP: sin esto no cocina
eb = make(chopexecuteDAT, 'exec_beat', 1050, -350)
setpar(eb, 'language', 'python')
setpar(eb, 'chop', 'null_step')
setexpr(eb, 'active', "op('util').module.trigger_on(parent(), 'beat')")
setpar(eb, 'offtoon', True)
setpar(eb, 'valuechange', False)
eb.text = EXEC_CHOP

i1 = make(inCHOP, 'in1', 0, -500)
ei = make(chopexecuteDAT, 'exec_in', 175, -500)
setpar(ei, 'language', 'python')
setpar(ei, 'chop', 'in1')
setexpr(ei, 'active', "op('util').module.trigger_on(parent(), 'input')")
setpar(ei, 'offtoon', True)
setpar(ei, 'valuechange', False)
ei.text = EXEC_CHOP

# Fade lineal: ±1/Fade por segundo integrado por un Speed CHOP con límites 0..1 (un Lag CHOP es
# exponencial: un fade de 0,5 s tardaba ~3 s en terminar y la precarga cortaba la imagen saliente)
if comp.op('mix_lag') is not None:
	comp.op('mix_lag').destroy()
mt = make(constantCHOP, 'mix_target', 0, -650)
setpar(mt, 'const0name', 'mix')
mr = make(constantCHOP, 'mix_rate', 175, -650)
setpar(mr, 'const0name', 'rate')
setexpr(mr, 'const0value', "(1.0 if op('mix_target')[0] > 0.5 else -1.0) / max(op('util').module.fade(parent()), 0.0001)")
ms = make(speedCHOP, 'mix_ramp', 350, -650)
connect(ms, 0, mr)
setpar(ms, 'limittype', 'clamp')
setpar(ms, 'min', 0)
setpar(ms, 'max', 1)
nm = make(nullCHOP, 'null_mix', 525, -650)
connect(nm, 0, ms)
setpar(nm, 'cooktype', 'always')               # el fade avanza aunque la imagen sea fija

# El oculto se "pausa" con Speed 0, no con Play off: con Play off un vídeo no llega a terminar de
# abrir (se queda isFileOpening) y la precarga no serviría. Con Speed 0 abre al momento y no cocina.
for k, (w, visible) in enumerate((('a', "op('null_mix')[0] < 0.999"), ('b', "op('null_mix')[0] > 0.001"))):
	m = make(moviefileinTOP, 'movie_%s' % w, 0, -k * 150)
	p = m.par.play
	p.mode = ParMode.CONSTANT
	p.val = True
	setexpr(m, 'speed', '%sPlayspeed if %s else 0' % (P, visible))

sh = make(textDAT, 'glsl_media_pixel', 350, 250)
setpar(sh, 'language', 'glsl')
sh.text = SHADER
g = make(glslmultiTOP, 'glsl_media', 350, -75)
for d in list(g.docked):                        # el GLSL crea sus propios DATs acoplados: fuera
	d.destroy()
setpar(g, 'pixeldat', 'glsl_media_pixel')
setpar(g, 'computedat', '')
setpar(g, 'outputresolution', 'custom')
setexpr(g, 'resolutionw', "mod('util').size(parent())[0]")
setexpr(g, 'resolutionh', "mod('util').size(parent())[1]")
setpar(g, 'format', 'rgba8fixed')
setpar(g, 'inputextenduv', 'hold')
connect(g, 0, comp.op('movie_a'))
connect(g, 1, comp.op('movie_b'))

def ix(names, par):
	return '%r.index(%s%s.eval())' % (names, P, par)

unis = [('uA', (P + 'Scale', P + 'Rotate * 0.01745329', P + 'Posx', P + 'Posy')),
		('uB', (ix(['fill', 'fit', 'fitoutside', 'native'], 'Fit'), ix(['zero', 'hold', 'repeat', 'mirror'], 'Extend'),
				'float(%sFlipx)' % P, 'float(%sFlipy)' % P)),
		('uC', ("op('null_mix')[0]", None, None, None)),
		('uBg', (P + 'Backgroundr', P + 'Backgroundg', P + 'Backgroundb', P + 'Backgrounda')),
		('uAnim', (None, None, None, None)),      # fase 2
		('uRand0', (None, None, None, None)),     # fase 2
		('uRand1', (None, None, None, None)),     # fase 2
		('uRandF', (None, None, None, None))]     # fase 2
PHASE2 = ('uAnim', 'uRand0', 'uRand1', 'uRandF')
existing = [getattr(g.par, 'vec%dname' % n).eval() for n in range(g.seq.vec.numBlocks)]
if g.seq.vec.numBlocks < len(unis):
	g.seq.vec.numBlocks = len(unis)
for n, (uname, exprs) in enumerate(unis):
	setpar(g, 'vec%dname' % n, uname)
	if uname in PHASE2 and uname in existing and n < len(existing) and existing[n] == uname:
		continue                                 # build2 ya los cableó: no pisarlos
	for cn, e in zip('xyzw', exprs):
		pv = getattr(g.par, 'vec%dvalue%s' % (n, cn))
		if e is None:
			pv.mode = ParMode.CONSTANT
			pv.val = 0
		else:
			setexpr(g, 'vec%dvalue%s' % (n, cn), e)
info = make(infoDAT, 'glsl_media_info', 525, 250)
setpar(info, 'op', 'glsl_media')

no = make(nullTOP, 'null_out', 525, -75)
connect(no, 0, g)
o = make(outTOP, 'out1', 700, -75)
connect(o, 0, no)
setpar(o, 'label', 'Media')

pe = make(parameterexecuteDAT, 'param_exec', 175, 400)
setpar(pe, 'language', 'python')
setpar(pe, 'op', '..')
setpar(pe, 'pars', 'Next Rescan Folder Order')
setpar(pe, 'custom', True)
setpar(pe, 'builtin', False)
setpar(pe, 'onpulse', True)
setpar(pe, 'valuechange', True)
pe.text = PEXEC
ex = make(executeDAT, 'exec_start', 350, 400)
setpar(ex, 'language', 'python')
setpar(ex, 'start', True)
setpar(ex, 'create', True)
ex.text = EXEC_START

comp.par.Files.expr = "me.op('util').module.count(me)"     # en un par del COMP, `me` = el COMP
comp.par.Files.mode = ParMode.EXPRESSION
comp.par.opviewer = './out1'
comp.showCustomOnly = True
u.module.init(comp)
print('build1: hecho')
