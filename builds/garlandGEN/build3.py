# garlandGEN — build3: animación de las luces (fase 3). Ejecutar DENTRO del COMP tras build2. Idempotente.
#
#   clk_rate / clk_speed (Free: ciclos por segundo, integrados) · clk_lib (Beat: beats del reloj común ÷ Every) → clk_src → null_clk
#   sec_rate / sec_speed → null_sec (segundos; solo se leen con animación o golpes activos)
#   hit_data: nº del último golpe y su hora; el pulso Hit (y el audio en la fase 5) llama a anim.fire()
#   Todo el nivel de cada bombilla se calcula en bulb_vertex (level()): quieto, 0 cooks.

comp = me.parent()
VERSION = '0.3.0'

ANIM = r'''# anim de garlandGEN (fase 3): reloj y golpes de las luces. Sin Python por frame: el nivel de cada bombilla se calcula en el
# vertex shader a partir de los ciclos (null_clk), los segundos (null_sec) y el último golpe (hit_data).
MODES = ['steady', 'twinkle', 'blink', 'alternate', 'chase', 'wave', 'sparkle', 'drawon', 'breathe']
HITS = ['off', 'flash', 'step', 'pop', 'burst']


def mode(comp):
	return MODES.index(comp.par.Anim.eval())


def running(comp):
	return comp.par.Anim.eval() != 'steady'


def need_sec(comp):
	return comp.par.Anim.eval() != 'steady' or comp.par.Hitaction.eval() != 'off'


def sign(comp):
	return -1.0 if comp.par.Reverse.eval() else 1.0


def fire(comp):
	"""Un golpe (el pulso Hit, y desde la fase 5 el golpe del audio): cuenta y hora para el shader."""
	h = comp.op('hit_data')
	h.par.const0value = h.par.const0value.eval() + 1
	h.par.const1value = float(comp.op('null_sec')['s'].eval())
	comp.op('null_sec').cook(force=True)


# ---- Hit Trigger: Manual (solo el pulso), Beat (cada Hit Every beats del reloj común), Audio Hit o Both ----
STATE = {}


def audio_live(comp):
	am = comp.op('audiomod')
	return am is not None and am.module.hits_live(comp)


def beat_on(comp):
	"""¿Hay que vigilar el reloj? Beat / Both, o Audio Hit sin audio que leer (vuelve a beats, como en el resto de la librería)."""
	t = comp.par.Hittrigger.eval()
	return t in ('beat', 'both') or (t == 'audio' and not audio_live(comp))


def audio_hit(comp):
	"""Desde util.on_hit_extra (golpe de audiomod)."""
	if comp.par.Hittrigger.eval() in ('audio', 'both'):
		fire(comp)


def tick(comp):
	"""Frame Start (solo activo con beat_on): un golpe cada vez que cambia el nº de intervalo del reloj común."""
	k = int(comp.op('libclock').module.beats() // float(comp.par.Hitevery.eval()))
	s = STATE.setdefault(comp.path, {})
	prev = s.get('k')
	s['k'] = k
	if prev is not None and k != prev:
		fire(comp)
'''
LIBCLOCK = r'''# libclock: reloj común de la librería para Sync = Timeline.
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
BULB_V = r'''// bulb_mat (vertex): una instancia = una bombilla. Lee su posición, normal, posición en el circuito y azar de dos
// texturas; elige color, forma y orientación; el quad (cuadrado de lado 2H px, centrado en el punto del cable) deja
// sitio a la bombilla y a su glow. Todo lo que cambia con el tiempo (fase 3) se calcula aquí, por bombilla.
uniform sampler2D sA;       // x, y, nx, ny (0..1, y hacia abajo)
uniform sampler2D sB;       // u (0..1 en el circuito), tira, nº en la tira, azar
uniform vec4 uRes;          // xy = resolución de salida, z = nº de bombillas
uniform vec4 uL1;           // x = Size (px), y = Size Variation, z = Glow Size (en tamaños de bombilla), w = Orient
uniform vec4 uL2;           // x = gravedad (rad, 0 = hacia abajo), y = forma (8 = mezcla), z = paleta, w = patrón
uniform vec4 uL3;           // x = nº de colores (Custom), y = Brightness, z = Seed, w = Saturation
uniform vec4 uAn1;          // x = modo (0 Steady … 8 Breathe), y = ciclos (reloj), z = Spread, w = On Time
uniform vec4 uAn2;          // x = Softness, y = Min Level, z = Flicker, w = segundos
uniform vec4 uAn3;          // x = acción del golpe (0 off, 1 flash, 2 step, 3 pop, 4 burst), y = nº de golpe, z = t0, w = Decay (s)
uniform vec4 uAn4;          // x = Pop Amount, y = Group (chase)
uniform vec4 uC0; uniform vec4 uC1; uniform vec4 uC2; uniform vec4 uC3; uniform vec4 uC4; uniform vec4 uC5;
out vec2 vD;                // px desde el punto del cable (y hacia abajo)
flat out vec2 vAxis;        // hacia dónde apunta la bombilla (desde el cable)
flat out vec4 vInfo;        // x = tamaño px, y = forma, z = nivel, w = radio del glow px
flat out vec3 vCol;
uint hashu(uint x) { x ^= x >> 16; x *= 0x7feb352du; x ^= x >> 15; x *= 0x846ca68bu; x ^= x >> 16; return x; }
float rk(uint h, uint k) { return float(hashu(h + k * 0x9e3779b9u) & 0xFFFFFFu) / 16777216.0; }
vec3 hsv(float h, float s, float v) {
	vec3 k = clamp(abs(mod(h * 6.0 + vec3(0.0, 4.0, 2.0), 6.0) - 3.0) - 1.0, 0.0, 1.0);
	return v * mix(vec3(1.0), k, s);
}
int nCols(int mode) {
	if (mode == 4) return 5;
	if (mode == 5) return 5;
	if (mode == 6) return max(int(uL3.x + 0.5), 1);
	return 1;
}
vec3 pal(int mode, int i) {
	if (mode == 0) return vec3(1.0, 0.72, 0.38);
	if (mode == 1) return vec3(0.78, 0.88, 1.0);
	if (mode == 2) return vec3(1.0);
	if (mode == 3) return vec3(0.80, 0.84, 0.92);
	if (mode == 4) {
		if (i == 0) return vec3(1.0, 0.10, 0.08);
		if (i == 1) return vec3(0.10, 0.90, 0.20);
		if (i == 2) return vec3(0.15, 0.30, 1.0);
		if (i == 3) return vec3(1.0, 0.80, 0.10);
		return vec3(1.0, 0.42, 0.05);
	}
	if (mode == 5) {
		if (i == 0) return vec3(1.0, 0.70, 0.80);
		if (i == 1) return vec3(0.70, 0.95, 0.80);
		if (i == 2) return vec3(0.70, 0.80, 1.0);
		if (i == 3) return vec3(1.0, 0.95, 0.70);
		return vec3(0.85, 0.75, 1.0);
	}
	if (i == 0) return uC0.rgb;
	if (i == 1) return uC1.rgb;
	if (i == 2) return uC2.rgb;
	if (i == 3) return uC3.rgb;
	if (i == 4) return uC4.rgb;
	return uC5.rgb;
}
float pulse(float x, float duty, float s) {
	s = max(s, 1e-3);
	duty = min(duty, 1.0 - s);
	return smoothstep(0.0, s, x) - smoothstep(duty, duty + s, x);
}
// nivel 0..1 de la bombilla i (u = posición en el circuito, h = azar propio)
float level(int i, float u, float h) {
	int mode = int(uAn1.x + 0.5);
	float t = uAn1.y;
	float spread = uAn1.z, duty = uAn1.w;
	float soft = uAn2.x * 0.5;
	float G = max(uAn4.y, 1.0);
	int ha = int(uAn3.x + 0.5);
	float cnt = uAn3.y;
	if (ha == 2) t += cnt * (mode == 4 ? 1.0 / G : 0.125);
	float raw = 1.0;
	if (mode == 1) raw = pulse(fract(t + h), duty, soft);
	else if (mode == 2) raw = pulse(fract(t), duty, soft);
	else if (mode == 3) raw = pulse(fract(t + 0.5 * float(i & 1)), duty, soft);
	else if (mode == 4) raw = pulse(fract(float(i) / G - t), duty, soft);
	else if (mode == 5) raw = pulse(fract(u * spread - t), duty, soft);
	else if (mode == 6) {
		float c = floor(t + h), x = fract(t + h);
		uint hh = hashu(uint(i) * 1000003u + uint(max(c, 0.0)) * 7919u + 11u);
		raw = rk(hh, 0u) < duty ? smoothstep(0.0, 0.03, x) * exp(-x * 6.0 / (0.15 + soft * 2.0)) : 0.0;
	}
	else if (mode == 7) {
		float w = soft * 0.6 + 0.002;
		float p = min(fract(t) / max(duty, 0.02), 1.0) * (1.0 + w);
		raw = 1.0 - smoothstep(p - w, p, u);
	}
	else if (mode == 8) raw = 0.5 + 0.5 * cos(6.2831853 * (t + u * spread));
	float L = mix(uAn2.y, 1.0, raw);
	if (uAn2.z > 0.0)
		L *= 1.0 - uAn2.z * 0.5 * (1.0 + sin(uAn2.w * 23.0 + h * 44.0)) * (0.6 + 0.4 * sin(uAn2.w * 7.3 + h * 91.0));
	if (ha > 0 && cnt > 0.5) {
		float since = uAn2.w - uAn3.z;
		if (since >= 0.0) {
			float env = exp(-since / max(uAn3.w, 0.02));
			if (ha == 1) L = mix(L, 1.0, env);
			else if (ha == 3) { if (rk(hashu(uint(i) * 2654435761u + uint(cnt) * 40503u), 0u) < uAn4.x) L = max(L, env); }
			else if (ha == 4) {
				float front = since * 1.5;
				L = max(L, exp(-abs(u - front) * 18.0) * (1.0 - clamp(since * 0.7, 0.0, 1.0)));
			}
		}
	}
	return clamp(L, 0.0, 1.0);
}
void main() {
	int i = TDInstanceID();
	vD = vec2(0.0); vAxis = vec2(0.0, 1.0); vInfo = vec4(1.0, 0.0, 0.0, 1.0); vCol = vec3(0.0);
	if (float(i) >= uRes.z) { gl_Position = vec4(2.0, 2.0, 2.0, 1.0); return; }
	ivec2 ci = ivec2(i & 1023, i >> 10);
	vec4 A = texelFetch(sA, ci, 0);
	vec4 B = texelFetch(sB, ivec2(ci.x, ci.y + 6), 0);
	uint hb = hashu(uint(B.w * 16777216.0) + uint(uL3.z) * 977u + 13u);
	float S = uL1.x * (1.0 + uL1.y * (rk(hb, 1u) * 2.0 - 1.0));
	// orientación
	int orient = int(uL1.w + 0.5);
	vec2 g = vec2(sin(uL2.x), cos(uL2.x));
	vec2 nn = A.zw;
	vec2 axis = g;
	if (orient == 1) axis = nn;
	else if (orient == 2) axis = vec2(-nn.y, nn.x);
	else if (orient == 3) { float an = rk(hb, 2u) * 6.2831853; axis = vec2(sin(an), cos(an)); }
	// color: patrón → índice o posición en la paleta
	int mode = int(uL2.z + 0.5), pat = int(uL2.w + 0.5);
	int n = nCols(mode);
	vec3 col;
	if (pat == 3 && n > 1) {
		float f = B.x * float(n);
		int i0 = int(floor(f)) % n, i1 = (i0 + 1) % n;
		col = mix(pal(mode, i0), pal(mode, i1), fract(f));
	} else {
		int idx = pat == 1 ? int(B.z + 0.5) % n : (pat == 2 ? int(B.y + 0.5) % n : int(rk(hb, 3u) * float(n)) % n);
		col = pal(mode, idx);
	}
	float l = dot(col, vec3(0.299, 0.587, 0.114));
	col = mix(vec3(l), col, uL3.w);
	// forma
	float sh = uL2.y;
	if (sh > 7.5) {
		int m = int(rk(hb, 4u) * 5.0);
		sh = m == 0 ? 0.0 : (m == 1 ? 2.0 : (m == 2 ? 3.0 : (m == 3 ? 4.0 : 5.0)));
	}
	float Rg = S * uL1.z;
	float H = S * 1.9 + Rg;
	vec3 P = TDPos();
	vec2 d = vec2(P.x, P.y) * 2.0 * H;
	vec2 pos = A.xy * uRes.xy + d;
	vD = d; vAxis = axis;
	vInfo = vec4(S, sh, level(i, B.x, rk(hb, 5u)) * uL3.y, Rg);
	vCol = col;
	gl_Position = vec4(pos.x / uRes.x * 2.0 - 1.0, 1.0 - pos.y / uRes.y * 2.0, 0.0, 1.0);
}
'''
PEXEC = r'''# pexec de garlandGEN: un par de Trace / Circuit / Lights / Cable cambia → traza cuando deje de moverse; Retrace = ya.
def onValueChange(par, prev):
	comp = me.parent()
	ctl = comp.op('ctl').module
	if par.name in ctl.TRACE_PARS:
		ctl.mark_dirty(comp)
	return

def onPulse(par):
	comp = me.parent()
	if par.name == 'Hit':
		comp.op('anim').module.fire(comp)
	if par.name == 'Resync':
		if comp.par.Sync.eval() == 'beat':
			comp.op('libclock').module.resync()
		else:
			comp.op('clk_speed').par.resetpulse.pulse()
	if par.name == 'Retrace':
		comp = me.parent()
		comp.op('ctl').module.retrace(comp)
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

MODES = [('steady', 'Steady'), ('twinkle', 'Twinkle'), ('blink', 'Blink'), ('alternate', 'Alternate'), ('chase', 'Chase'),
		 ('wave', 'Wave'), ('sparkle', 'Sparkle'), ('drawon', 'Draw On'), ('breathe', 'Breathe')]
HITS = [('off', 'Off'), ('flash', 'Flash'), ('step', 'Step'), ('pop', 'Random Pop'), ('burst', 'Burst')]
EVERY = [('0.25', '1/4'), ('0.5', '1/2'), ('1', '1'), ('2', '2'), ('4', '4'), ('8', '8'), ('16', '16')]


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
	return o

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

def num(pg, kind, name, label, default, lo, hi, clamp=(False, False)):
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

def pulse(pg, name, label):
	p, new = _get(name, lambda: pg.appendPulse(name, label=label))
	p.label = label
	return p

def code(name, txt, x, y, lang='python'):
	d = make(textDAT, name, x, y)
	d.par.language = lang
	d.text = txt
	return d

# ---------------------------------------------------------------------------------------------------------------
# 1. Parámetros
# ---------------------------------------------------------------------------------------------------------------
pg = page('Animate')
menu(pg, 'Anim', 'Animation', [m[0] for m in MODES], [m[1] for m in MODES], 'steady')
menu(pg, 'Sync', 'Sync', ['free', 'beat'], ['Free (seconds)', 'Beat (common clock)'], 'free')
num(pg, 'f', 'Speed', 'Speed (cycles/s)', 0.5, 0.0, 4.0, (True, False))
menu(pg, 'Every', 'Every (beats)', [e[0] for e in EVERY], [e[1] for e in EVERY], '4')
toggle(pg, 'Reverse', 'Reverse', False)
num(pg, 'f', 'Spread', 'Spread (waves)', 1.0, 0.0, 16.0, (True, False))
num(pg, 'f', 'Ontime', 'On Time', 0.5, 0.05, 1.0, (True, True))
num(pg, 'f', 'Softness', 'Softness', 0.4, 0.0, 1.0, (True, True))
num(pg, 'f', 'Minlevel', 'Min Level', 0.0, 0.0, 1.0, (True, True))
num(pg, 'f', 'Flicker', 'Flicker', 0.0, 0.0, 1.0, (True, True))
num(pg, 'i', 'Group', 'Chase Length (bulbs)', 4, 1, 16, (True, False))
pulse(pg, 'Resync', 'Resync')
comp.par.Speed.enableExpr = "me.par.Sync == 'free'"
comp.par.Every.enableExpr = "me.par.Sync == 'beat'"

pg = page('Hits')
menu(pg, 'Hitaction', 'Hit Action', [h[0] for h in HITS], [h[1] for h in HITS], 'flash')
num(pg, 'f', 'Hitdecay', 'Hit Decay (s)', 0.35, 0.02, 3.0, (True, False))
num(pg, 'f', 'Hitamount', 'Pop Amount', 0.25, 0.0, 1.0, (True, True))
pulse(pg, 'Hit', 'Hit')
menu(pg, 'Hittrigger', 'Hit Trigger', ['manual', 'beat', 'audio', 'both'], ['Manual (Hit button)', 'Beat', 'Audio Hit', 'Beat + Audio Hit'], 'manual')
menu(pg, 'Hitevery', 'Hit Every (beats)', [e[0] for e in EVERY], [e[1] for e in EVERY], '1')
comp.par.Hitevery.enableExpr = "me.par.Hittrigger != 'manual'"
try:
	pg.sort(*[n for n in ('Hittrigger', 'Hitevery', 'Hitaction', 'Hitdecay', 'Hitamount', 'Hit')])
except Exception as e:
	print('build3: AVISO, no pude ordenar Hits:', e)

try:
	order = ['Trace', 'Circuit', 'Lights', 'Color', 'Glow', 'Cable', 'Animate', 'Hits', 'Preview', 'About']
	comp.sortCustomPages(*[n for n in order if n in [x.name for x in comp.customPages]])
except Exception as e:
	print('build3: AVISO, no pude ordenar páginas:', e)
comp.par.Version.readOnly = False
comp.par.Version.val = VERSION
comp.par.Version.readOnly = True
print('build3: parámetros OK')

# ---------------------------------------------------------------------------------------------------------------
# 2. Reloj, segundos y golpes
# ---------------------------------------------------------------------------------------------------------------
code('anim', ANIM, 175, 500)
code('libclock', LIBCLOCK, 350, 800)
A = "op('anim').module."
cr = make(constantCHOP, 'clk_rate', 0, 800)
setpar(cr, 'const0name', 't')
setexpr(cr, 'const0value', "parent().par.Speed.eval() * " + A + "sign(parent()) if parent().par.Anim.eval() != 'steady' else 0")
cs = make(speedCHOP, 'clk_speed', 175, 800)
cs.inputConnectors[0].connect(cr)
cl = make(constantCHOP, 'clk_lib', 175, 950)
setpar(cl, 'const0name', 't')
setexpr(cl, 'const0value', "op('libclock').module.held(parent(), " + A + "running(parent())) / float(parent().par.Every.eval()) * " + A + "sign(parent())")
c0 = make(constantCHOP, 'clk_zero', 175, 1100)
setpar(c0, 'const0name', 't')
setpar(c0, 'const0value', 0)
sw = make(switchCHOP, 'clk_src', 350, 950)
for i, src in enumerate((cs, cl, c0)):
	if len(sw.inputConnectors[i].connections) == 0:
		sw.inputConnectors[i].connect(src)
setexpr(sw, 'index', "2 if parent().par.Anim.eval() == 'steady' else (1 if parent().par.Sync.eval() == 'beat' else 0)")
nc = make(nullCHOP, 'null_clk', 525, 950)
if not nc.inputConnectors[0].connections:
	nc.inputConnectors[0].connect(sw)
setpar(nc, 'cooktype', 'always')

sr = make(constantCHOP, 'sec_rate', 0, 1250)
setpar(sr, 'const0name', 's')
setpar(sr, 'const0value', 1)
ss = make(speedCHOP, 'sec_speed', 175, 1250)
ss.inputConnectors[0].connect(sr)
ns = make(nullCHOP, 'null_sec', 350, 1250)
ns.inputConnectors[0].connect(ss)
setpar(ns, 'cooktype', 'always')

hd = make(constantCHOP, 'hit_data', 525, 1250)
setpar(hd, 'const0name', 'count')
setpar(hd, 'const1name', 't0')

# ---------------------------------------------------------------------------------------------------------------
# 3. Shader y uniforms
# ---------------------------------------------------------------------------------------------------------------
code('bulb_vertex', BULB_V, 700, 650, 'glsl')
bm = comp.op('bulb_mat')
if bm is None:
	raise Exception('build3: ejecuta antes build2')
names = [getattr(bm.par, 'vec%dname' % i).eval() for i in range(bm.seq.vec.numBlocks)]
items = [
	('uAn1', ("op('anim').module.mode(parent())", "op('null_clk')['t']", 'parent().par.Spread', 'parent().par.Ontime')),
	('uAn2', ('parent().par.Softness', 'parent().par.Minlevel', 'parent().par.Flicker',
			  "float(op('null_sec')['s']) if op('anim').module.need_sec(parent()) else 0")),
	('uAn3', ("op('anim').module.HITS.index(parent().par.Hitaction.eval())", "float(op('hit_data')['count'])",
			  "float(op('hit_data')['t0'])", 'parent().par.Hitdecay')),
	('uAn4', ('parent().par.Hitamount', 'parent().par.Group')),
]
for uname, exprs in items:
	if uname in names:
		i = names.index(uname)
	else:
		i = bm.seq.vec.numBlocks
		bm.seq.vec.numBlocks = i + 1
		names.append(uname)
	setpar(bm, 'vec%dname' % i, uname)
	for cn in 'xyzw':
		pv = getattr(bm.par, 'vec%dvalue%s' % (i, cn))
		pv.mode = ParMode.CONSTANT
		pv.val = 0
	for cn, e in zip('xyzw', exprs):
		setexpr(bm, 'vec%dvalue%s' % (i, cn), e)

pe = comp.op('pexec')
if pe is None:
	raise Exception('build3: ejecuta antes build1')
pe.text = PEXEC

HEXEC = '''def onFrameStart(frame):
	comp = me.parent()
	comp.op('anim').module.tick(comp)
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
he = make(executeDAT, 'hit_exec', 0, 150)
he.text = HEXEC
setpar(he, 'framestart', True)
setexpr(he, 'active', "op('anim').module.beat_on(parent())")
print('build3: hecho')
