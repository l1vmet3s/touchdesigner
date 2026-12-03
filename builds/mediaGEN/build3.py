# mediaGEN — build3: varias salidas (1.1.0)
# Ejecutar DENTRO del COMP después de build1 y build2 (Text DAT build3 → Run Script). Idempotente.
#
#   Vía k (1..6) = movie_a / movie_b (vía 1, los de build1) o movie_a{k} / movie_b{k}: el visible y el
#   precargado de esa salida. UN solo glsl_media para todas las vías: entradas 2·(k−1) y 2·(k−1)+1,
#   un color buffer por vía (numcolorbufs = Outputs) → null_out → out1 (vía 1, como en 1.0.0) y
#   out_sel{k} (Render Select k−1) → out_sw{k} (Switch: blank si k > Outputs, no cocina) → out{k}.
#   Medido con 3 salidas: un GLSL por vía costaba más CPU que 3 módulos (0,78 frente a 0,65 ms); el
#   coste de CPU es el cook del GLSL, no la lectura de archivos → un solo GLSL y uniforms compartidos.
#   mix_target / mix_rate / mix_ramp / null_mix: un canal por vía (mix, mix2…mix6).
#   rand_state: columnas a / b (vía 1) y a{k} / b{k}.
#   util (sustituye al de build1): sorteo por vía sin repetir entre salidas (Different Files), cambios
#   Together / Stagger / One at a Time, precargas de vías distintas en frames distintos.

comp = me.parent()
VERSION = '1.1.0'
MAXL = 6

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

# restos de una versión con un COMP por vía
for k in range(2, MAXL + 1):
	o = comp.op('lane%d' % k)
	if o is not None:
		o.destroy()

# ---------------------------------------------------------------------------
# 1. Parámetros (página Outputs)
# ---------------------------------------------------------------------------
saved = {}
for pg in list(comp.customPages):
	if pg.name == 'Outputs':
		for p in pg.pars:
			if not p.readOnly and p.style not in ('Pulse', 'Momentary'):
				saved[p.name] = p.val
		pg.destroy()
pg = comp.appendCustomPage('Outputs')
p = pg.appendInt('Outputs', label='Outputs')[0]
p.default = p.val = 1
p.min = p.normMin = 1
p.max = p.normMax = MAXL
p.clampMin = p.clampMax = True
p = pg.appendMenu('Changemode', label='Change Mode')[0]
p.menuNames = ['together', 'stagger', 'onebyone']
p.menuLabels = ['Together', 'Stagger (spread over Every)', 'One at a Time (round robin)']
p.default = p.val = 'together'
p = pg.appendToggle('Unique', label='Different Files per Output')[0]
p.default = p.val = True
for n in ('Changemode', 'Unique'):
	comp.par[n].enableExpr = 'me.par.Outputs > 1'
for name, val in saved.items():
	p = getattr(comp.par, name, None)
	if p is not None:
		try:
			p.val = str(val) if p.isMenu else val
		except Exception as e:
			print('restore: AVISO', name, e)
p = comp.par.Version
p.readOnly = False
p.default = p.val = VERSION
p.readOnly = True
try:
	order = ['Media', 'Outputs', 'Trigger', 'Transform', 'Motion', 'Output', 'About']
	comp.sortCustomPages(*[n for n in order if n in [x.name for x in comp.customPages]])
except Exception as e:
	print('build3: AVISO, no pude ordenar páginas:', e)
print('build3: parámetros OK')

# ---------------------------------------------------------------------------
# 2. util por vías (sustituye al de build1; mismos nombres para las expresiones y callbacks)
# ---------------------------------------------------------------------------
UTIL = '''# util: carpeta, orden, A/B con precarga POR VÍA (1..6), reloj de beats, resolución.
# Vía k: movie_a / movie_b (k = 1) o movie_a{k} / movie_b{k}; estado en storage md / md{k}: show ('a' / 'b'),
# cur (visible), nxt (precargado), token, pending; fundido = canal k−1 de mix_target; azar = columnas
# a / b (k = 1) o a{k} / b{k} de rand_state.
import os
import random

EXT = {'jpg', 'jpeg', 'png', 'gif', 'tif', 'tiff', 'bmp', 'tga', 'exr', 'webp', 'dds',
	   'mov', 'mp4', 'm4v', 'avi', 'mkv', 'webm', 'mpg', 'mpeg', 'wmv'}
RETRIES = 120                                   # frames que se espera a que abra el precargado
MAXL = 6


def sfx(k):
	return '' if k == 1 else str(k)


def nlanes(comp):
	p = getattr(comp.par, 'Outputs', None)
	return max(1, min(MAXL, int(p.eval()))) if p is not None else 1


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


def state(comp, k=1):
	return comp.fetch('md' + sfx(k), {'show': 'a', 'cur': '', 'nxt': ''}, search=False)


def movie(comp, which, k=1):
	return comp.op('movie_' + which + sfx(k))


def unique(comp):
	p = getattr(comp.par, 'Unique', None)
	return bool(p.eval()) if p is not None else True


def in_use(comp, k):
	"""Archivos visibles o precargados en las OTRAS vías activas (Different Files per Output)."""
	if not unique(comp):
		return set()
	s = set()
	for j in range(1, nlanes(comp) + 1):
		if j != k:
			st = state(comp, j)
			s.update(x for x in (st.get('cur'), st.get('nxt')) if x)
	return s


def pick(comp, fs, after, avoid=()):
	# Siguiente archivo: Sequential = el que sigue a `after` (saltando los que usan otras vías);
	# Random = al azar, nunca `after` ni uno en uso. Con pocos archivos se permite repetir.
	if not fs:
		return ''
	free = [f for f in fs if f not in avoid] or fs
	if comp.par.Order.eval() == 'sequential':
		i = fs.index(after) + 1 if after in fs else 0
		for j in range(len(fs)):
			f = fs[(i + j) % len(fs)]
			if f in free:
				return f
		return fs[i % len(fs)]
	pool = [f for f in free if f != after] or free
	return random.choice(pool)


def load(comp, which, path, k=1):
	m = movie(comp, which, k)
	if m.par.file.eval() != path:
		m.par.file = path
	if path:                                    # sin archivo no se fuerza el cook (aviso "File not found")
		warm(comp, which, 0, k)


def warm(comp, which, n, k=1):
	# El Movie File In oculto (Speed 0) no lo pide nadie: se le fuerza un cook por frame hasta que
	# termina de abrir (o hasta RETRIES frames).
	m = movie(comp, which, k)
	m.cook(force=True)
	if getattr(m, 'isFileOpening', False) and n < RETRIES:
		run('args[0].op("util").module.warm(args[0], args[1], args[2], args[3])', comp, which, n + 1, k, delayFrames=1)


def randomize(comp, which, k=1):
	# Random on Change (build2): valores al azar de la fuente `which` de la vía k (su columna de
	# rand_state, que leen los uniforms). Sin build2 no hace nada.
	t = comp.op('rand_state')
	p = comp.par
	col = which + sfx(k)
	if t is None or getattr(p, 'Randrotate', None) is None or t[0, col] is None:
		return
	def r(amp):
		return random.uniform(-amp, amp)
	pos = p.Randpos.eval()
	vals = {'rot': r(p.Randrotate.eval()), 'posx': r(pos), 'posy': r(pos), 'scale': r(p.Randscale.eval()),
			'flip': float(bool(p.Randflip.eval()) and random.random() < 0.5)}
	for key, v in vals.items():
		t[key, col] = round(v, 5)


def set_mix(comp, show, k=1):
	comp.op('mix_target').par['const%dvalue' % (k - 1)] = 1.0 if show == 'b' else 0.0


def clear_lane(comp, k):
	for w in ('a', 'b'):
		m = movie(comp, w, k)
		if m is not None and m.par.file.eval():
			m.par.file = ''
	set_mix(comp, 'a', k)
	comp.store('md' + sfx(k), {'show': 'a', 'cur': '', 'nxt': '', 'token': 0, 'pending': False})


def init_lane(comp, k, fs, used):
	"""(Re)arranque de la vía k: un archivo visible en A y el siguiente precargado en B. `used` = los de
	las vías anteriores (se amplía)."""
	avoid = set(used) if unique(comp) else set()
	after = used[-2] if (len(used) >= 2 and comp.par.Order.eval() == 'sequential') else ''
	cur = pick(comp, fs, after, avoid)
	used.append(cur)
	nxt = pick(comp, fs, cur, (set(used) if unique(comp) else set()) | {cur})
	used.append(nxt)
	load(comp, 'a', cur, k)
	load(comp, 'b', nxt, k)
	randomize(comp, 'a', k)
	randomize(comp, 'b', k)
	set_mix(comp, 'a', k)
	comp.store('md' + sfx(k), {'show': 'a', 'cur': cur, 'nxt': nxt, 'token': 0, 'pending': False})
	if 'md_wait' + sfx(k) in comp.storage:
		comp.unstore('md_wait' + sfx(k))


def init(comp):
	fs = files(comp)
	used = []
	n = nlanes(comp)
	for k in range(1, MAXL + 1):
		if movie(comp, 'a', k) is None:
			continue
		if k <= n:
			init_lane(comp, k, fs, used)
		else:
			clear_lane(comp, k)
	ramp = comp.op('mix_ramp')                  # arranque sin fade: todas en A al 100 % ya
	ramp.par.resetvalue = 0
	ramp.par.resetpulse.pulse()
	comp.store('md_turn', 0)
	show_current(comp)
	comp.par.Warning = warning(comp, fs)


def show_current(comp):
	comp.par.Current = ' | '.join(os.path.basename(state(comp, k).get('cur', '')) for k in range(1, nlanes(comp) + 1))


def ready(m):
	if getattr(m, 'isFileOpening', False):
		return False
	return bool(getattr(m, 'isOpen', True))


def interval(comp):
	"""Segundos entre cambios a tempo (Every / beats por segundo)."""
	r = rate(comp)
	return float(comp.par.Every.eval()) / r if r > 0 else 1.0


def advance(comp):
	"""Un cambio (beat, in1 o Next): según Change Mode, todas las vías, repartidas en el intervalo o una por turno."""
	n = nlanes(comp)
	mode = comp.par.Changemode.eval() if getattr(comp.par, 'Changemode', None) is not None else 'together'
	if n == 1 or mode == 'together':
		for k in range(1, n + 1):
			advance_lane(comp, k)
	elif mode == 'onebyone':
		t = comp.fetch('md_turn', 0, search=False)
		comp.store('md_turn', t + 1)
		advance_lane(comp, t % n + 1)
	else:                                       # stagger: la vía k, (k − 1) / N del intervalo después
		step = interval(comp) / n
		for k in range(1, n + 1):
			fr = int(round((k - 1) * step * float(project.cookRate)))
			if fr <= 0:
				advance_lane(comp, k)
			else:
				run('args[0].op("util").module.advance_lane(args[0], args[1])', comp, k, delayFrames=fr)


def advance_lane(comp, k, retry=0):
	# Cambio de una vía: el precargado pasa a verse; el que se veía carga el siguiente cuando acaba el fade.
	if k > nlanes(comp):
		return
	st = dict(state(comp, k))
	other = 'b' if st['show'] == 'a' else 'a'
	m = movie(comp, other, k)
	if not m.par.file.eval():
		used = []
		for j in range(1, nlanes(comp) + 1):
			if j != k:
				sj = state(comp, j)
				used += [x for x in (sj.get('cur'), sj.get('nxt')) if x]
		init_lane(comp, k, files(comp), used)
		show_current(comp)
		return
	if not ready(m):
		if retry < RETRIES:                      # aún abriendo: se reintenta un frame después
			comp.store('md_wait' + sfx(k), True)
			run('args[0].op("util").module.advance_lane(args[0], args[1], %d)' % (retry + 1), comp, k, delayFrames=1)
		return
	if 'md_wait' + sfx(k) in comp.storage:
		comp.unstore('md_wait' + sfx(k))
	if st.get('pending'):
		# Llega otro cambio antes de que se hiciera la precarga (fade largo / trigger rápido): el
		# oculto aún tiene el archivo anterior y se repetiría. Se precarga ya y se reintenta.
		preload(comp, k, st.get('token', 0))
		run('args[0].op("util").module.advance_lane(args[0], args[1], 1)', comp, k, delayFrames=1)
		return
	try:
		m.par.cuepulse.pulse()                  # el GIF / vídeo empieza desde el principio
	except Exception:
		pass
	randomize(comp, other, k)                   # el que entra trae su giro / posición / escala al azar
	set_mix(comp, other, k)
	st['show'], st['cur'] = other, m.par.file.eval()
	st['token'] = st.get('token', 0) + 1
	st['pending'] = True
	comp.store('md' + sfx(k), st)
	show_current(comp)
	# precargas de vías distintas en frames distintos: varios archivos abriéndose en el mismo frame
	# sumarían su coste (con H.264, 83-117 ms cada uno)
	frames = int(fade(comp) * float(project.cookRate)) + 2 + (k - 1)
	run('args[0].op("util").module.preload(args[0], args[1], args[2])', comp, k, st['token'], delayFrames=frames)


def preload(comp, k, token):
	# Carga el siguiente en el Movie File In que está oculto AHORA en la vía k. Solo cuenta la última
	# precarga programada (token): si entretanto hubo otro cambio, esa ya se hizo.
	st = dict(state(comp, k))
	if not st.get('pending') or st.get('token') != token:
		return
	hidden = 'a' if st['show'] == 'b' else 'b'
	st['nxt'] = pick(comp, files(comp), st['cur'], in_use(comp, k) | {st['cur']})
	st['pending'] = False
	comp.store('md' + sfx(k), st)
	load(comp, hidden, st['nxt'], k)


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
u = comp.op('util')
u.text = UTIL

pe = comp.op('param_exec')
pe.par.pars = 'Next Rescan Folder Order Outputs Unique'
pe.text = pe.text.replace("if par.name in ('Folder', 'Order'):", "if par.name in ('Folder', 'Order', 'Outputs', 'Unique'):")

# ---------------------------------------------------------------------------
# 3. Fuentes y fundidos por vía
# ---------------------------------------------------------------------------
P = 'parent().par.'
for k in range(2, MAXL + 1):
	for j, w in enumerate(('a', 'b')):
		m = make(moviefileinTOP, 'movie_%s%d' % (w, k), -175 * (k - 1), -j * 150)
		p = m.par.play
		p.mode = ParMode.CONSTANT
		p.val = True
for k in range(1, MAXL + 1):                     # el oculto en Speed 0: abre al momento y no cocina
	ch = "op('null_mix')[%d]" % (k - 1)
	for w, visible in (('a', ch + ' < 0.999'), ('b', ch + ' > 0.001')):
		setexpr(comp.op('movie_%s%s' % (w, '' if k == 1 else k)), 'speed', '%sPlayspeed if %s else 0' % (P, visible))

mt = comp.op('mix_target')
mr = comp.op('mix_rate')
mt.seq.const.numBlocks = MAXL
mr.seq.const.numBlocks = MAXL
for k in range(1, MAXL + 1):
	nm = 'mix' if k == 1 else 'mix%d' % k
	setpar(mt, 'const%dname' % (k - 1), nm)
	setpar(mr, 'const%dname' % (k - 1), nm)
	setexpr(mr, 'const%dvalue' % (k - 1),
			"(1.0 if op('mix_target')[%d] > 0.5 else -1.0) / max(op('util').module.fade(parent()), 0.0001)" % (k - 1))

rs = comp.op('rand_state')
cols = ['name'] + [w + ('' if k == 1 else str(k)) for k in range(1, MAXL + 1) for w in ('a', 'b')]
if rs is not None and [rs[0, c].val for c in range(rs.numCols)] != cols:
	old = {(rs[r, 0].val, rs[0, c].val): rs[r, c].val for r in range(1, rs.numRows) for c in range(1, rs.numCols)}
	names = [rs[r, 0].val for r in range(1, rs.numRows)]
	rs.clear()
	rs.appendRow(cols)
	for n in names:
		rs.appendRow([n] + [old.get((n, c), 0) for c in cols[1:]])

# ---------------------------------------------------------------------------
# 4. Un GLSL para todas las vías
# ---------------------------------------------------------------------------
SHADER = '''// mediaGEN: encaje al lienzo + transform + extend de A y B de cada vía, fundido A↔B, sobre el fondo.
// Vía k (0..5): entradas 2k (A) y 2k+1 (B); color buffer k (vía 0 = out1, como en 1.0.0).
uniform vec4 uA;      // scale, giro (rad), posición x, y (normalizado: 0 = centro, 1 = borde)
uniform vec4 uB;      // fit (0 fill, 1 fit, 2 fit outside, 3 native), extend (0 zero, 1 hold, 2 repeat, 3 mirror), flip x, flip y
uniform vec4 uBg;     // fondo RGBA (recto)
uniform vec4 uAnim;   // spin (rad), scroll x, y (imágenes), pulso de escala (suma)
uniform vec4 uMix0;   // mezcla A↔B (0 = A, 1 = B) de las vías 0..3
uniform vec4 uMix1;   // x, y: vías 4, 5 · z: nº de vías activas
// Entrada 12 = azar por cambio (rand_state como textura 12 × 5): columna = fuente (A, B de cada vía, en
// el orden de las entradas), filas = giro (grados), posición x, y, escala (suma), flip X. Como uniforms
// eran 60 expresiones que se reevalúan en cada cook del GLSL (0,32 ms de CPU); la textura solo cambia
// cuando cambia la tabla.

layout(location = 0) out vec4 fragColor;
layout(location = 1) out vec4 fragColor1;
layout(location = 2) out vec4 fragColor2;
layout(location = 3) out vec4 fragColor3;
layout(location = 4) out vec4 fragColor4;
layout(location = 5) out vec4 fragColor5;

vec2 InRes(int i)
{
	if (i == 0) return uTD2DInfos[0].res.zw;
	if (i == 1) return uTD2DInfos[1].res.zw;
	if (i == 2) return uTD2DInfos[2].res.zw;
	if (i == 3) return uTD2DInfos[3].res.zw;
	if (i == 4) return uTD2DInfos[4].res.zw;
	if (i == 5) return uTD2DInfos[5].res.zw;
	if (i == 6) return uTD2DInfos[6].res.zw;
	if (i == 7) return uTD2DInfos[7].res.zw;
	if (i == 8) return uTD2DInfos[8].res.zw;
	if (i == 9) return uTD2DInfos[9].res.zw;
	if (i == 10) return uTD2DInfos[10].res.zw;
	return uTD2DInfos[11].res.zw;
}
vec4 InTex(int i, vec2 uv)
{
	if (i == 0) return texture(sTD2DInputs[0], uv);
	if (i == 1) return texture(sTD2DInputs[1], uv);
	if (i == 2) return texture(sTD2DInputs[2], uv);
	if (i == 3) return texture(sTD2DInputs[3], uv);
	if (i == 4) return texture(sTD2DInputs[4], uv);
	if (i == 5) return texture(sTD2DInputs[5], uv);
	if (i == 6) return texture(sTD2DInputs[6], uv);
	if (i == 7) return texture(sTD2DInputs[7], uv);
	if (i == 8) return texture(sTD2DInputs[8], uv);
	if (i == 9) return texture(sTD2DInputs[9], uv);
	if (i == 10) return texture(sTD2DInputs[10], uv);
	return texture(sTD2DInputs[11], uv);
}
float R(int i, int row) { return texelFetch(sTD2DInputs[12], ivec2(i, row), 0).r; }
vec4 Rnd(int i) { return vec4(R(i, 0) * 0.01745329, R(i, 1), R(i, 2), R(i, 3)); }
float Flip(int i) { return R(i, 4); }
float Mix(int k)
{
	if (k < 4) return k == 0 ? uMix0.x : (k == 1 ? uMix0.y : (k == 2 ? uMix0.z : uMix0.w));
	return k == 4 ? uMix1.x : uMix1.y;
}

// fuente i (entrada) encajada y transformada en el píxel pc (px desde el centro)
vec4 Media(int i, vec2 pc, vec2 res)
{
	vec2 I = max(InRes(i), vec2(1.0));
	int fit = int(uB.x + 0.5);
	vec2 S;                                                  // tamaño encajado en el lienzo (px)
	if (fit == 0)      S = res;
	else if (fit == 1) S = I * min(res.x / I.x, res.y / I.y);
	else if (fit == 2) S = I * max(res.x / I.x, res.y / I.y);
	else               S = I;
	vec4 rnd = Rnd(i);
	float sc = max((uA.x + rnd.w) * (1.0 + uAnim.w), 0.001);
	float rot = uA.y + rnd.x + uAnim.x;
	vec2 q = pc - (uA.zw + rnd.yz) * 0.5 * res;
	float cs = cos(rot), sn = sin(rot);
	vec2 local = vec2(cs * q.x + sn * q.y, -sn * q.x + cs * q.y) / sc;   // transform inverso
	vec2 uv = local / S + 0.5 - uAnim.yz;
	if ((uB.z > 0.5) != (Flip(i) > 0.5)) uv.x = 1.0 - uv.x;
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

vec4 Lane(int k, vec2 pc, vec2 res)
{
	float mx = clamp(Mix(k), 0.0, 1.0);
	vec4 c;
	if (mx <= 0.001)      c = Media(2 * k, pc, res);         // sin fade: una sola fuente
	else if (mx >= 0.999) c = Media(2 * k + 1, pc, res);
	else                  c = mix(Media(2 * k, pc, res), Media(2 * k + 1, pc, res), mx);
	vec4 bg = vec4(uBg.rgb * uBg.a, uBg.a);
	return TDOutputSwizzle(c + bg * (1.0 - c.a));
}

void main()
{
	vec2 res = uTDOutputInfo.res.zw;
	vec2 pc = (vUV.st - 0.5) * res;
	int n = int(uMix1.z + 0.5);
	fragColor = Lane(0, pc, res);
	if (n > 1) fragColor1 = Lane(1, pc, res);
	if (n > 2) fragColor2 = Lane(2, pc, res);
	if (n > 3) fragColor3 = Lane(3, pc, res);
	if (n > 4) fragColor4 = Lane(4, pc, res);
	if (n > 5) fragColor5 = Lane(5, pc, res);
}
'''
comp.op('glsl_media_pixel').text = SHADER
g = comp.op('glsl_media')
# el GLSL hace cocinar TODAS sus entradas: las vías inactivas entran por un Switch a un vacío (sin archivo
# su Movie File In avisaría "File not found" y cocinaría para nada)
lb = make(constantTOP, 'lane_blank', -1050, -600)
setpar(lb, 'outputresolution', 'custom')
setpar(lb, 'resolutionw', 16)
setpar(lb, 'resolutionh', 16)
for ch in ('colorr', 'colorg', 'colorb', 'alpha'):
	setpar(lb, ch, 0)
for k in range(1, MAXL + 1):                     # también la vía 1: sin carpeta, en frío, no avisa
	for j, w in enumerate(('a', 'b')):
		mn = 'movie_%s%s' % (w, '' if k == 1 else k)
		sw = make(switchTOP, 'in_sw_%s%d' % (w, k), -175 * (k - 1) if k > 1 else -175 * MAXL, -300 - j * 150)
		connect(sw, 0, lb)
		connect(sw, 1, comp.op(mn))
		setexpr(sw, 'index', "1 if (%sOutputs >= %d and op('%s').par.file.eval()) else 0" % (P, k, mn))
setexpr(g, 'numcolorbufs', P + 'Outputs')

def ix(names, par):
	return '%r.index(%s%s.eval())' % (names, P, par)

# azar por cambio como textura: rand_state (filas rot, posx, posy, scale, flip; columnas a, b, a2…) → 12 × 5
rd = make(dattoCHOP, 'rand_chop', 875, -650)
setpar(rd, 'dat', 'rand_state')
setpar(rd, 'output', 'chanperrow')
setpar(rd, 'firstrow', 'names')
setpar(rd, 'firstcolumn', 'names')
rt = make(choptoTOP, 'rand_tex', 1050, -650)
setpar(rt, 'chop', 'rand_chop')
setpar(rt, 'dataformat', 'r')
setpar(rt, 'format', 'rgba32float')
# entradas del GLSL en orden: en un TOP de entradas múltiples, desconectar una desplaza las siguientes;
# cablear por índice una a una las revolvía (la 0 acababa en movie_b). Todas fuera y de nuevo en orden.
srcs = [comp.op('in_sw_%s%d' % (w, k)) for k in range(1, MAXL + 1) for w in ('a', 'b')] + [rt]
if [ic.connections[0].owner if ic.connections else None for ic in g.inputConnectors][:len(srcs)] != srcs:
	for ic in reversed(list(g.inputConnectors)):
		ic.disconnect()
	for i, s in enumerate(srcs):
		g.inputConnectors[i].connect(s)

B = "op('null_beats')[0].eval()"
unis = [('uA', (P + 'Scale', P + 'Rotate * 0.01745329', P + 'Posx', P + 'Posy')),
		('uB', (ix(['fill', 'fit', 'fitoutside', 'native'], 'Fit'), ix(['zero', 'hold', 'repeat', 'mirror'], 'Extend'),
				'float(%sFlipx)' % P, 'float(%sFlipy)' % P)),
		('uBg', (P + 'Backgroundr', P + 'Backgroundg', P + 'Backgroundb', P + 'Backgrounda')),
		('uAnim', ("((%sSpin * %s) %% 360) * 0.01745329" % (P, B), "(%sScrollx * %s) %% 2" % (P, B),
				   "(%sScrolly * %s) %% 2" % (P, B), "%sPulse * (1 - (%s * %sPulserate) %% 1) ** 2" % (P, B, P))),
		('uMix0', tuple("op('null_mix')[%d]" % i for i in range(4))),
		('uMix1', ("op('null_mix')[4]", "op('null_mix')[5]", P + 'Outputs', None))]
g.seq.vec.numBlocks = len(unis)
for n, (uname, exprs) in enumerate(unis):
	setpar(g, 'vec%dname' % n, uname)
	for cn in 'xyzw':
		pv = getattr(g.par, 'vec%dvalue%s' % (n, cn))
		pv.mode = ParMode.CONSTANT
		pv.val = 0
	for cn, e in zip('xyzw', exprs):
		if e is not None:
			setexpr(g, 'vec%dvalue%s' % (n, cn), e)

# salidas 2..6: Render Select del buffer k−1 detrás de un Switch (blank si la vía no está activa: no cocina)
bl = make(constantTOP, 'out_blank', 1400, 100)
setpar(bl, 'outputresolution', 'custom')
setpar(bl, 'resolutionw', 16)
setpar(bl, 'resolutionh', 16)
for ch in ('colorr', 'colorg', 'colorb', 'alpha'):
	setpar(bl, ch, 0)
for k in range(2, MAXL + 1):
	y = -75 - (k - 1) * 150
	rsel = make(renderselectTOP, 'out_sel%d' % k, 1225, y)
	setpar(rsel, 'top', 'glsl_media')
	if getattr(rsel.par, 'bufferindex', None) is not None:
		setpar(rsel, 'bufferindex', k - 1)
	else:
		setpar(rsel, 'colorbufindex', k - 1)
	sw = make(switchTOP, 'out_sw%d' % k, 1400, y)
	connect(sw, 0, bl)
	connect(sw, 1, rsel)
	setexpr(sw, 'index', '1 if %sOutputs >= %d else 0' % (P, k))
	o = make(outTOP, 'out%d' % k, 1575, y)
	connect(o, 0, sw)
	setpar(o, 'label', 'Media %d' % k)

comp.par.opviewer = './out1'
u.module.init(comp)
print('build3: hecho')
