# timeMachineFX — build1: motor (fase 1)
# Ejecutar DENTRO del COMP (Text DAT build1 → Run Script). Idempotente; conserva el panel.
#
#   in1 ─┬→ hist (Texture 3D TOP, 2D array: los últimos N frames, una capa por frame) ─┐
#        └───────────────────────────────────────────────────────────────→ timefx (GLSL) → fx_sw → null_fx
#   null_fx → cross1 (Dry/Wet) → switch1 (Bypass) → out1
#   tm_exec (Execute, inicio de frame) → util.tick → tm_state (Constant CHOP: cabeza y edades)
#
# La historia es un anillo: hist escribe cada frame SOLO la capa `head` (Active Off + Replace Single;
# con Active On escribía además en su propio anillo interno). util.tick lleva un contador de frames
# cocinados (no absTime.frame: con frames perdidos saltaría capas) y traduce el tiempo a EDADES
# (frames hacia atrás): Stop Motion, Hold y RGB Delay son funciones del tiempo, así que los ecos de
# una imagen en stop motion salen bien. El shader solo lee capas: capa = (head − edad) mod N.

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
			elif p.isMenu:
				p.val = str(val)
			else:
				p.val = val
		except Exception as e:
			print('restore: AVISO', name, e)

# ---------------------------------------------------------------------------
# 1. Parámetros
# ---------------------------------------------------------------------------
PAGES = ('Stop Motion', 'Echo', 'Exposure', 'History', 'FX')
saved = snapshot(PAGES)
for pg in list(comp.customPages):
	if pg.name in PAGES:
		pg.destroy()

def num(page, name, label, default, lo, hi, clamp=(True, False)):
	p = page.appendFloat(name, label=label)[0]
	p.default = p.val = default
	p.normMin, p.normMax = lo, hi
	p.clampMin, p.clampMax = clamp
	if clamp[0]:
		p.min = lo
	if clamp[1]:
		p.max = hi
	return p

def inum(page, name, label, default, lo, hi, clamp=(True, False)):
	p = page.appendInt(name, label=label)[0]
	p.default = p.val = default
	p.normMin, p.normMax = lo, hi
	p.clampMin, p.clampMax = clamp
	if clamp[0]:
		p.min = lo
	if clamp[1]:
		p.max = hi
	return p

def pmenu(page, name, label, names, labels, default):
	p = page.appendMenu(name, label=label)[0]
	p.menuNames, p.menuLabels = names, labels
	p.default = p.val = default
	return p

def toggle(page, name, label, default):
	p = page.appendToggle(name, label=label)[0]
	p.default = p.val = default
	return p

FREE = (False, False)
BLENDS = ['over', 'add', 'screen', 'lighten', 'average', 'darken', 'difference']
BLEND_LABELS = ['Over', 'Add', 'Screen', 'Lighten (Max)', 'Average', 'Darken (Min)', 'Difference']

pg = comp.appendCustomPage('Stop Motion')
toggle(pg, 'Smenable', 'Enable', False)
pmenu(pg, 'Smunit', 'Rate Unit', ['frames', 'fps', 'beats'], ['Every N Frames', 'Target FPS', 'Every N Beats (tempo)'], 'frames')
inum(pg, 'Smevery', 'Every (frames)', 4, 1, 30)
num(pg, 'Smfps', 'Target FPS', 8.0, 1.0, 30.0)
num(pg, 'Smjitter', 'Jitter', 0.0, 0.0, 1.0, (True, True))         # intervalo irregular: ±Jitter × intervalo
inum(pg, 'Smseed', 'Seed', 1, 0, 9999)
num(pg, 'Smonion', 'Onion Skin', 0.0, 0.0, 1.0, (True, True))       # fantasma del retenido anterior
num(pg, 'Smxfade', 'Crossfade (frames)', 0.0, 0.0, 30.0)            # 0 = corte seco
comp.par.Smevery.enableExpr = "me.par.Smunit == 'frames'"
comp.par.Smfps.enableExpr = "me.par.Smunit == 'fps'"
comp.par.Smseed.enableExpr = "me.par.Smjitter > 0"

pg = comp.appendCustomPage('Echo')
toggle(pg, 'Echoenable', 'Enable', False)
inum(pg, 'Echoes', 'Echoes', 4, 1, 8, (True, True))
inum(pg, 'Echostart', 'Start (frames back)', 4, 0, 60)               # edad del primer eco
inum(pg, 'Echospacing', 'Spacing (frames)', 4, 1, 30)               # separación entre ecos
inum(pg, 'Echohold', 'Hold (frames)', 1, 1, 30)                     # cada eco se congela N frames
num(pg, 'Echomix', 'Mix', 1.0, 0.0, 1.0, (True, False))
num(pg, 'Echodecay', 'Decay', 0.7, 0.0, 1.0, (True, True))          # opacidad de cada eco respecto al anterior
pmenu(pg, 'Echocurve', 'Decay Curve', ['exp', 'linear'], ['Exponential', 'Linear (to Decay)'], 'exp')
pmenu(pg, 'Echoblend', 'Blend', BLENDS, BLEND_LABELS, 'lighten')
pmenu(pg, 'Echoorder', 'Over Order', ['behind', 'front'], ['Echoes Behind', 'Echoes in Front'], 'front')
num(pg, 'Echooffsetx', 'Offset X (per echo)', 0.0, -0.1, 0.1, FREE)  # fracción del cuadro
num(pg, 'Echooffsety', 'Offset Y (per echo)', 0.0, -0.1, 0.1, FREE)
num(pg, 'Echoscale', 'Scale (per echo)', 1.0, 0.8, 1.2, (True, False))
num(pg, 'Echorotate', 'Rotate (deg per echo)', 0.0, -30.0, 30.0, FREE)
pg.appendRGB('Echotint', label='Tint')
for c, v in zip('rgb', (1.0, 0.2, 0.6)):
	p = comp.par['Echotint' + c]
	p.default = p.val = v
num(pg, 'Echotintamt', 'Tint Amount', 0.0, 0.0, 1.0, (True, True))  # crece con la edad del eco
# Key: solo cuenta lo claro (o lo oscuro) de cada eco; con vídeo opaco, sin él los ecos arrastran el fondo entero
pmenu(pg, 'Echokey', 'Key', ['off', 'bright', 'dark'], ['Off', 'Bright Parts', 'Dark Parts'], 'off')
num(pg, 'Echothresh', 'Key Threshold', 0.2, 0.0, 1.0, (True, True))
num(pg, 'Echosoft', 'Key Softness', 0.1, 0.0, 0.5, (True, True))
inum(pg, 'Rgbdelay', 'RGB Delay (frames)', 0, 0, 15)                 # R ahora, G −d, B −2d (aparte de Enable)
for n in ('Echoes', 'Echostart', 'Echospacing', 'Echohold', 'Echomix', 'Echodecay', 'Echocurve', 'Echoblend',
		  'Echooffsetx', 'Echooffsety', 'Echoscale', 'Echorotate', 'Echotintamt', 'Echokey'):
	comp.par[n].enableExpr = "me.par.Echoenable"
for c in 'rgb':
	comp.par['Echotint' + c].enableExpr = "me.par.Echoenable and me.par.Echotintamt > 0"
comp.par.Echoorder.enableExpr = "me.par.Echoenable and me.par.Echoblend == 'over'"
for n in ('Echothresh', 'Echosoft'):
	comp.par[n].enableExpr = "me.par.Echoenable and me.par.Echokey != 'off'"

pg = comp.appendCustomPage('Exposure')
num(pg, 'Energy', 'Energy Limit', 0.0, 0.0, 1.0, (True, True))      # 0 = suma libre; > 0 = techo de luz (1 = el frame más claro que se mezcla, 0,5 = ×2,5)
num(pg, 'Ghostlevel', 'Ghost Level', 1.0, 0.0, 2.0, (True, False))  # brillo de lo que viene del pasado
num(pg, 'Ghostsat', 'Ghost Saturation', 1.0, 0.0, 2.0, (True, False))
num(pg, 'Rolloff', 'Highlight Rolloff', 0.0, 0.0, 1.0, (True, True)) # techo suave en vez de quemar a blanco
num(pg, 'Knee', 'Knee', 0.7, 0.0, 0.99, (True, True))
comp.par.Knee.enableExpr = "me.par.Rolloff > 0"

pg = comp.appendCustomPage('History')
inum(pg, 'Historylength', 'Length (frames)', 60, 2, 240)
pmenu(pg, 'Historyres', 'Resolution', ['full', 'half', 'quarter'], ['Full', 'Half', 'Quarter'], 'full')
pmenu(pg, 'Historyformat', 'Format', ['rgba8fixed', 'rgba16float'], ['8 bit', '16 bit float'], 'rgba8fixed')
p = num(pg, 'Historymb', 'Memory (MB)', 0.0, 0.0, 1000.0, FREE)
p.readOnly = True

pg = comp.appendCustomPage('FX')
num(pg, 'Drywet', 'Dry/Wet', 1.0, 0.0, 1.0, (True, True))
toggle(pg, 'Bypass', 'Bypass', False)
restore(saved)
print('build1: parámetros OK')

# ---------------------------------------------------------------------------
# 2. util (estado del tiempo) + Execute + estado en un Constant CHOP
# ---------------------------------------------------------------------------
UTIL = '''# util: el reloj de la historia y las edades (frames hacia atrás) de cada lectura.
# tick() corre al inicio de cada frame (tm_exec) solo si hay alguna etapa activa.
import math
import random

STATE = {}                     # por ruta del COMP; se pierde al editar este DAT (la historia vuelve a empezar)
CHANS = ['head', 'n', 'a0', 'ap', 'xf', 'onion', 'ag', 'ab'] + ['e%d' % i for i in range(8)]


def hist_len(comp):
	return max(2, int(comp.par.Historylength.eval()))


def echoes(comp):
	return int(comp.par.Echoes.eval()) if comp.par.Echoenable.eval() else 0


# accesores que la fase 4 (tempo y audio) redefine al final de este módulo: las funciones se buscan al
# llamarlas, así que la versión de build4 sustituye a esta sin tocar el resto
def echo_mix(comp):
	return comp.par.Echomix.eval()


def echo_timing(comp):
	"""(Start, Spacing, Hold) de los ecos, en frames."""
	return int(comp.par.Echostart.eval()), int(comp.par.Echospacing.eval()), max(1, int(comp.par.Echohold.eval()))


def rgb_on(comp):
	return comp.par.Rgbdelay.eval() > 0


def rgb_delay(comp):
	return int(comp.par.Rgbdelay.eval())


def sm_event(comp, s, now):
	"""¿Cambia el frame retenido de Stop Motion en este frame? (cada N frames o a unos fps, con Jitter)"""
	if s['ticks'] and now < s['next']:
		return False
	s['k'] += 1
	nxt = s['next'] + _interval(comp, s['k'])
	s['next'] = nxt if nxt > now else now + _interval(comp, s['k'])   # sin arrastrar retraso
	return True


# las fases siguientes se enganchan aquí (build2 en adelante añaden su código tras la marca de fase):
EXTRA_ACTIVE = []              # funciones comp → bool: etapas fuera de la historia (Trails…)
EXTRA_TICK = []                # funciones (comp, s, now) → valores de sus canales (añadidos a CHANS)
EXTRA_TIME = []                # funciones comp → bool: más etapas que leen la historia (Stutter, Time Grid…)
EXTRA_MAP = []                 # funciones (comp, s, now) → f(t) o None: remapeo del tiempo ANTES de Stop Motion


def time_active(comp):
	"""Alguna etapa que lee la historia (Stop Motion, Echo, RGB Delay y las de fases siguientes)."""
	return bool(comp.par.Smenable.eval() or echoes(comp) or rgb_on(comp)) or any(f(comp) for f in EXTRA_TIME)


def active(comp):
	"""Alguna etapa encendida (si no, la entrada pasa directa y nada cocina)."""
	if comp.par.Bypass.eval():
		return False
	return time_active(comp) or any(f(comp) for f in EXTRA_ACTIVE)


def hist_mb(comp):
	src = comp.op('in1')
	div = {'full': 1, 'half': 2, 'quarter': 4}[comp.par.Historyres.eval()]
	bpp = 4 if comp.par.Historyformat.eval() == 'rgba8fixed' else 8
	return round(hist_len(comp) * (src.width // div) * (src.height // div) * bpp / 1e6, 1)


def _interval(comp, k):
	"""Frames hasta el siguiente cambio de Stop Motion (k = nº de cambio, para el Jitter)."""
	if comp.par.Smunit.eval() == 'fps':
		base = max(1.0, me.time.rate / max(0.1, comp.par.Smfps.eval()))
	else:                                        # frames (y beats sin la fase 4)
		base = float(comp.par.Smevery.eval())
	j = comp.par.Smjitter.eval()
	if j > 0:
		r = random.Random(int(comp.par.Smseed.eval()) * 7919 + k).random()
		base *= 1.0 + j * (r * 2.0 - 1.0)
	return max(1.0, base)


def tick(comp):
	if not active(comp):
		return
	N = hist_len(comp)
	s = STATE.get(comp.path)
	if s is None:
		s = STATE[comp.path] = {'now': 0, 'ticks': [], 'next': 0.0, 'k': 0, 'last': None, 'sig': None}
	# con Active Off, hist no reasigna la textura al cambiar formato / tamaño: hace falta su Reset
	src = comp.op('in1')
	sig = (N, comp.par.Historyformat.eval(), comp.par.Historyres.eval(), src.width, src.height)
	if sig != s['sig']:
		s['sig'] = sig
		comp.op('hist').par.resetpulse.pulse()
	s['now'] += 1
	now = s['now']
	sm = bool(comp.par.Smenable.eval())
	ticks = s['ticks']
	if sm:
		if sm_event(comp, s, now) or not ticks:
			ticks.append(now)
		while len(ticks) > 2 and ticks[1] <= now - N:
			ticks.pop(0)
	elif ticks:
		ticks.clear()
		s['next'] = 0.0

	maps = [m for m in (f(comp, s, now) for f in EXTRA_MAP) if m is not None]

	def src(t):
		"""Tiempo del frame que se ve en el instante t: remapeos (Stutter…) y Stop Motion (el último cambio <= t)."""
		for m in maps:
			t = m(t)
		if sm:
			for tk in reversed(ticks):
				if tk <= t:
					return tk
		return t

	def age(t):
		return min(N - 1, max(0, now - src(t)))

	a0 = age(now)
	ap, xf, onion = a0, 1.0, 0.0
	if sm and len(ticks) >= 2:
		ap = min(N - 1, now - ticks[-2])
		xd = comp.par.Smxfade.eval()
		xf = min(1.0, (now - ticks[-1] + 1) / xd) if xd > 0 else 1.0
		onion = comp.par.Smonion.eval()
	d = rgb_delay(comp)
	ag, ab = (age(now - d), age(now - 2 * d)) if d > 0 else (a0, a0)
	ne = echoes(comp)
	es = []
	st, sp, hold = echo_timing(comp)
	for i in range(8):
		if i < ne:
			t = now - st - i * sp
			t = (t // hold) * hold               # cada eco se congela Hold frames (todos a la vez)
			es.append(age(t))
		else:
			es.append(0)
	vals = [now % N, N, a0, ap, xf, onion, ag, ab] + es
	for f in EXTRA_TICK:
		vals += f(comp, s, now)
	last = s['last']
	if last is not None and len(last) != len(vals):
		last = None
	sc = comp.op('tm_state')
	for i, v in enumerate(vals):
		if last is None or last[i] != v:
			sc.par['const%dvalue' % i] = v
	s['last'] = vals
'''
ud = make(textDAT, 'util', -775, -450)
ud.par.language = 'python'
ud.text = UTIL

EXEC = '''# tm_exec: el reloj de la historia avanza una vez por frame cocinado
def onFrameStart(frame):
	op('util').module.tick(me.parent())
	return
'''
ex = make(executeDAT, 'tm_exec', -600, -450)
ex.text = EXEC
setpar(ex, 'framestart', True)
for n in ('start', 'create', 'exit', 'frameend', 'playstatechange', 'devicechange', 'projectpresave', 'projectpostsave'):
	setpar(ex, n, False)

CHANS = ['head', 'n', 'a0', 'ap', 'xf', 'onion', 'ag', 'ab'] + ['e%d' % i for i in range(8)]
ts = make(constantCHOP, 'tm_state', -425, -450)
ts.seq.const.numBlocks = len(CHANS)
for i, n in enumerate(CHANS):
	setpar(ts, 'const%dname' % i, n)
	pv = ts.par['const%dvalue' % i]
	if pv.mode != ParMode.CONSTANT:
		pv.mode = ParMode.CONSTANT
setpar(ts, 'const1value', 60)
tn = make(nullCHOP, 'null_state', -250, -450)
tn.inputConnectors[0].connect(ts)

# ---------------------------------------------------------------------------
# 3. Historia
# ---------------------------------------------------------------------------
P = 'parent().par.'
U = "op('util').module."
i1 = make(inTOP, 'in1', -775, 0)
hs = make(texture3dTOP, 'hist', -600, -150)
hs.inputConnectors[0].connect(i1)
setpar(hs, 'type', 'texture2darray')
setpar(hs, 'active', False)           # sin el anillo interno: solo escribe la capa replaceindex
setpar(hs, 'replacesingle', True)
setexpr(hs, 'replaceindex', "int(op('null_state')['head'])")
setexpr(hs, 'cachesize', U + 'hist_len(parent())')
setexpr(hs, 'outputresolution', "{'full': 'useinput', 'half': 'half', 'quarter': 'quarter'}[%sHistoryres.eval()]" % P)
setexpr(hs, 'format', P + 'Historyformat.eval()')     # el par de menú sin .eval() da el índice (1 = rgba8fixed en este menú)
comp.par.Historymb.expr = "me.op('util').module.hist_mb(me)"     # en un par del propio COMP, op() es relativo a su padre
comp.par.Historymb.mode = ParMode.EXPRESSION

# ---------------------------------------------------------------------------
# 4. Shader
# ---------------------------------------------------------------------------
TIME = '''// timefx: lee la historia (2D array, una capa por frame) con las edades que calcula util.tick
// 1. frame principal (Stop Motion) con RGB Delay · 2. crossfade / onion con el retenido anterior
// 3. Echo (7 modos; Spread: desplazamiento, escala, giro y tinte por eco) · 4. Exposure
out vec4 fragColor;
uniform vec4 uHist;     // x = head (capa del frame actual), y = N capas, z = onion, w = crossfade (1 = el retenido entero)
uniform vec4 uAge;      // x = edad del frame principal, y = del retenido anterior, z / w = de G / B (RGB Delay)
uniform vec4 uE0;       // edades de los ecos 1–4
uniform vec4 uE1;       // edades de los ecos 5–8
uniform vec4 uEcho;     // x = nº de ecos (0 = off), y = mix, z = decay, w = curva (0 exp, 1 lineal)
uniform vec4 uEcho2;    // x = blend, y = orden en Over (0 detrás, 1 delante), z = giro por eco (rad), w = escala por eco
uniform vec4 uEcho3;    // x, y = desplazamiento por eco (fracción del cuadro), z = tint amount
uniform vec4 uKey;      // x = modo (0 off, 1 claro, 2 oscuro), y = umbral, z = suavidad
uniform vec4 uTint;     // rgb = tinte de los ecos
uniform vec4 uExpo;     // x = energy, z = ghost level, w = ghost saturation
uniform vec4 uExpo2;    // x = rolloff, y = knee, z = 1 si hay Trails detrás (el Rolloff lo hace Trails, al final)

const vec3 LUMA = vec3(0.2126, 0.7152, 0.0722);

// frame de hace `age` frames: el actual sale de la entrada a resolución completa; el resto, de la historia
vec4 Hist(vec2 uv, float age)
{
	if (age < 0.5)
		return texture(sTD2DInputs[0], uv);
	float layer = mod(uHist.x - age, uHist.y);
	return texture(sTD2DArrayInputs[0], vec3(uv, layer));
}

// <<frame (build3 sustituye esta región: Time Grid)
void PrepFrame(vec2 uv) {}
vec4 Frame(vec2 uv, float age) { return Hist(uv, age); }
vec4 PostFrame(vec4 c) { return c; }
// frame>>

vec2 Rot(vec2 v, float a) { float c = cos(a), s = sin(a); return vec2(c * v.x - s * v.y, s * v.x + c * v.y); }

// UV del eco número f (1 = el primero): desplazamiento, escala y giro acumulados, en píxeles (sin deformar por aspecto)
vec2 EchoUV(vec2 uv, float f, vec2 res)
{
	vec2 p = uv * res - res * 0.5 - uEcho3.xy * res * f;
	p = Rot(p, -uEcho2.z * f) / pow(max(uEcho2.w, 1e-3), f);
	return (p + res * 0.5) / res;
}

float Luma(vec4 c) { return dot(c.rgb, LUMA); }

// Key de los ecos: cuánto de este píxel del pasado cuenta (premultiplicado: se multiplica el color entero)
vec4 Key(vec4 e)
{
	int m = int(uKey.x + 0.5);
	if (m == 0) return e;
	float l = Luma(e) / max(e.a, 1e-4);
	float k = smoothstep(uKey.y - uKey.z, uKey.y + uKey.z + 1e-4, l);
	return e * (m == 1 ? k : 1.0 - k);
}

// lo que viene del pasado: saturación y tinte (más tinte cuanto más viejo)
vec4 Ghost(vec4 e, float age01)
{
	float l = dot(e.rgb, LUMA);
	e.rgb = max(mix(vec3(l), e.rgb, uExpo.w), 0.0);
	e.rgb = mix(e.rgb, uTint.rgb * l, uEcho3.z * age01);
	return e;
}

// techo suave: por encima de Knee la luz se comprime hacia 1 (en premultiplicado, hacia el alpha), sin cambiar el tono
vec4 Rolloff(vec4 c)
{
	c.a = clamp(c.a, 0.0, 1.0);
	if (uExpo2.x <= 0.0) return c;
	float m = max(c.r, max(c.g, c.b));
	float top = max(c.a, 1e-4);
	float k = uExpo2.y * top;
	if (m <= k) return c;
	float r = top - k;
	float mm = k + r * (1.0 - exp(-(m - k) / max(r, 1e-4)));
	c.rgb *= mix(1.0, mm / m, uExpo2.x);
	return c;
}

void main()
{
	vec2 uv = vUV.st;
	vec2 res = uTD2DInfos[0].res.zw;
	PrepFrame(uv);

	// 1. frame principal y RGB Delay
	vec4 c = Frame(uv, uAge.x);
	if (uAge.z != uAge.x || uAge.w != uAge.x)
	{
		vec4 g = Frame(uv, uAge.z);
		vec4 b = Frame(uv, uAge.w);
		c = vec4(c.r, g.g, b.b, max(c.a, max(g.a, b.a)));
	}
	// 2. crossfade desde el retenido anterior y onion skin
	if (uHist.w < 1.0 || uHist.z > 0.0)
	{
		vec4 p = Frame(uv, uAge.y);
		c = mix(p, c, uHist.w);
		c = mix(c, p, uHist.z * 0.5);
	}

	// 3. Echo
	int n = int(uEcho.x + 0.5);
	if (n > 0)
	{
		int mode = int(uEcho2.x + 0.5);
		vec4 acc = c;                       // modos que van mezclando sobre el actual
		vec4 S = c;                         // Add / Average: suma
		float Wn = 1.0;                     // Average: suma de pesos
		float Lmax = Luma(c);               // Energy: la luz del frame más claro que entra en la mezcla
		vec4 back = vec4(0.0);              // Over: ecos apilados, el más viejo al fondo
		for (int k = 7; k >= 0; k--)        // del más viejo al más nuevo
		{
			if (k >= n) continue;
			float f = float(k + 1);
			float age = k < 4 ? uE0[k] : uE1[k - 4];
			vec2 q = EchoUV(uv, f, res);
			vec4 e = (q.x < 0.0 || q.y < 0.0 || q.x > 1.0 || q.y > 1.0) ? vec4(0.0) : Frame(q, age);
			e = Ghost(Key(e), f / float(n));
			float t = n > 1 ? float(k) / float(n - 1) : 0.0;
			float w = uEcho.y * uExpo.z * (uEcho.w < 0.5 ? pow(uEcho.z, float(k)) : mix(1.0, uEcho.z, t));
			Lmax = max(Lmax, Luma(e) * min(w, 1.0));
			if (mode == 0)      back = e * w + back * (1.0 - e.a * w);
			else if (mode == 1) S += e * w;
			else if (mode == 2) acc = 1.0 - (1.0 - acc) * (1.0 - clamp(e * w, 0.0, 1.0));
			else if (mode == 3) acc = max(acc, e * w);
			else if (mode == 4) { S += e * w; Wn += w; }
			else if (mode == 5) acc = mix(acc, min(acc, e), clamp(w * e.a, 0.0, 1.0));
			else                acc = vec4(mix(acc.rgb, abs(acc.rgb - e.rgb), clamp(w, 0.0, 1.0)), max(acc.a, e.a * w));
		}
		if (mode == 0)      c = uEcho2.y < 0.5 ? c + back * (1.0 - c.a) : back + c * (1.0 - clamp(back.a, 0.0, 1.0));
		else if (mode == 1) c = S;
		else if (mode == 4) c = S / Wn;
		else                c = acc;
		// Energy: techo de luz = el frame más claro que entra × un margen (1 con Energy 1, hasta 4 cerca de 0);
		// por encima se escala (mismo tono). El fondo repetido deja de subir y las copias solapadas no queman
		float L = Luma(c), Lc = Lmax * (1.0 + (1.0 - uExpo.x) * 3.0);
		if (uExpo.x > 0.0 && L > Lc)
			c *= Lc / L;
	}

	// 4. Exposure (antes, lo que añada la región <<frame: el borde del Time Grid)
	c = PostFrame(c);
	fragColor = TDOutputSwizzle(uExpo2.z > 0.5 ? c : Rolloff(c));
}
'''
sd = make(textDAT, 'time_shader', -425, 150)
sd.par.language = 'glsl'
sd.text = TIME
tf = make(glslTOP, 'timefx', -425, 0)
tf.inputConnectors[0].connect(i1)
tf.inputConnectors[1].connect(hs)
setpar(tf, 'pixeldat', 'time_shader')
setpar(tf, 'computedat', '')
setpar(tf, 'outputresolution', 'useinput')
setpar(tf, 'format', 'useinput')
setpar(tf, 'inputextenduv', 'zero')

def uniforms(top, items):
	top.seq.vec.numBlocks = len(items)
	for i, (uname, exprs) in enumerate(items):
		setpar(top, 'vec%dname' % i, uname)
		for cn in 'xyzw':
			pv = getattr(top.par, 'vec%dvalue%s' % (i, cn))
			pv.mode = ParMode.CONSTANT
			pv.val = 0
		for cn, e in zip('xyzw', exprs):
			if e is not None:
				setexpr(top, 'vec%dvalue%s' % (i, cn), e)

S = "op('null_state')['%s']"
uniforms(tf, [
	('uHist', (S % 'head', S % 'n', S % 'onion', S % 'xf')),
	('uAge', (S % 'a0', S % 'ap', S % 'ag', S % 'ab')),
	('uE0', tuple(S % ('e%d' % i) for i in range(4))),
	('uE1', tuple(S % ('e%d' % i) for i in range(4, 8))),
	('uEcho', (U + 'echoes(parent())', U + 'echo_mix(parent())', P + 'Echodecay', "['exp', 'linear'].index(%sEchocurve.eval())" % P)),
	('uEcho2', ("%r.index(%sEchoblend.eval())" % (BLENDS, P), "['behind', 'front'].index(%sEchoorder.eval())" % P,
				'math.radians(%sEchorotate.eval())' % P, P + 'Echoscale')),
	('uEcho3', (P + 'Echooffsetx', P + 'Echooffsety', P + 'Echotintamt')),
	('uKey', ("['off', 'bright', 'dark'].index(%sEchokey.eval())" % P, P + 'Echothresh', P + 'Echosoft')),
	('uTint', (P + 'Echotintr', P + 'Echotintg', P + 'Echotintb')),
	('uExpo', (P + 'Energy', None, P + 'Ghostlevel', P + 'Ghostsat')),
	('uExpo2', (P + 'Rolloff', P + 'Knee')),
])
for d in list(tf.docked):
	if d is not sd:
		d.destroy()
info = make(infoDAT, 'timefx_info', -250, 150)
setpar(info, 'op', 'timefx')

# sin etapas que lean la historia la entrada pasa directa: ni la historia ni el shader cocinan
fs = make(switchTOP, 'fx_sw', -250, 0)
fs.inputConnectors[0].connect(i1)
fs.inputConnectors[1].connect(tf)
setexpr(fs, 'index', 'int(%stime_active(parent()))' % U)

nf = make(nullTOP, 'null_fx', -75, 0)
nf.inputConnectors[0].connect(fs)
cr = make(crossTOP, 'cross1', 100, 0)
cr.inputConnectors[0].connect(i1)
cr.inputConnectors[1].connect(nf)
setexpr(cr, 'cross', P + 'Drywet')
sw = make(switchTOP, 'switch1', 275, 0)
sw.inputConnectors[0].connect(cr)
sw.inputConnectors[1].connect(i1)
setexpr(sw, 'index', 'int(%sBypass)' % P)
o = make(outTOP, 'out1', 450, 0)
o.inputConnectors[0].connect(sw)
o.par.label = 'time'
comp.par.opviewer = './out1'
print('build1: hecho')
