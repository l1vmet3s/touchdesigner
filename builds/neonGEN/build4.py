# neonGEN — build4: animación y golpes (fase 4). Ejecutar DENTRO del COMP tras build3. Idempotente.
#
#   clk_rate → clk_speed (Free) · clk_lib (Beat, reloj común ÷ Every) · clk_zero → clk_src → null_clk
#   sec_speed → null_sec · hit_data (nº y hora del golpe) · hit_exec (golpes a beat)
#   El nivel de cada tubo se calcula en tube_vertex; apagado queda el vidrio (glass_geo, en render_hw).

comp = me.parent()
VERSION = '0.4.0'

CTL = r'''# ctl de neonGEN: lee los pares, lanza el trazado (engine) y guarda el resultado. Solo trabaja al cambiar algo
# (Retrace, un par de Trace / Circuit, o la imagen de in1 con Auto On).
import time
import zlib
import numpy as np

STATE = {'res': None, 'tex': None, 'tried': False, 'seen': None, 'last_s': None, 'seen_t': 0.0, 'dirty_t': 0.0, 'n': 0}

TRACE_PARS = ('Mode', 'Source', 'Threshold', 'Invert', 'Blur', 'Levels', 'Rings', 'Ringstep', 'Edgelow', 'Edgehigh',
			  'Minlen', 'Simplify', 'Smooth', 'Cornerangle', 'Traceres', 'Start', 'Direction', 'Seed', 'Width',
			  'Tubelength', 'Gap', 'Openloops', 'Cutstyle', 'Double', 'Doublegap', 'Caps', 'Jumps', 'Maxjump', 'Supports',
			  'Supportspacing', 'Cables', 'Cablesag')


def params(comp):
	P = {}
	for n in TRACE_PARS:
		p = comp.par[n]
		if p is None:                      # par de una fase posterior: usa el del motor
			continue
		v = p.eval()
		P['res' if n == 'Traceres' else n.lower()] = bool(v) if p.style == 'Toggle' else v
	for k in ('res', 'smooth', 'seed', 'levels', 'rings'):
		P[k] = int(P[k])
	return P


def has_input(comp):
	return len(comp.inputConnectors[0].connections) > 0


def set_status(comp, text):
	p = comp.par.Status
	p.readOnly = False
	p.val = text
	p.readOnly = True


def sig(a):
	if a is None:
		return None
	h, w = a.shape[:2]
	return zlib.crc32(np.ascontiguousarray(a[::max(h // 48, 1), ::max(w // 48, 1)]).tobytes())


def retrace(comp):
	"""Traza ahora (aunque Freeze esté On: Retrace es explícito)."""
	STATE['tried'] = True
	STATE['dirty_t'] = 0.0
	a = comp.op('in1').numpyArray(delayed=False) if has_input(comp) else None
	if a is None or a.ndim != 3 or a.shape[0] < 8:
		STATE['res'] = None
		set_status(comp, 'No input')
	else:
		STATE['seen'] = STATE['last_s'] = sig(a)
		arr = np.ascontiguousarray(np.flipud(a).astype(np.float32))      # TD: fila 0 abajo → el motor la quiere arriba
		try:
			STATE['res'] = comp.op('engine').module.trace(arr, params(comp))
		except Exception as e:
			STATE['res'] = None
			set_status(comp, 'Error: {}'.format(e))
			raise
		i = STATE['res']['info']
		set_status(comp, '{} tubes · {} shapes · {} points · {:.0f} ms'.format(i['tubes'], i['groups'], i['points'], i['ms']))
	publish(comp)


def publish(comp):
	"""Resultado → textura de datos y nº de tramos (solo al cambiar el trazado)."""
	inp = comp.op('in1')
	tex = comp.op('engine').module.pack(STATE['res'], inp.width, inp.height)
	STATE['tex'] = tex
	comp.op('n_data').par.const0value = tex['npts']
	comp.op('tube_data').cook(force=True)
	res = STATE['res']
	nd = comp.op('n_data')
	setattr(nd.par, 'const2name', 'ngroups')
	setattr(nd.par, 'const3name', 'ntubes')
	nd.par.const2value = res['info']['groups'] if res else 0
	nd.par.const3value = res['info']['tubes'] if res else 0
	if comp.op('hw_data') is not None:
		hw = comp.op('engine').module.pack_hw(STATE['res'])
		STATE['hw'] = hw
		comp.op('n_data').par.const1value = hw['n']
		comp.op('hw_data').cook(force=True)
	if tex['truncated']:
		set_status(comp, comp.par.Status.eval() + ' · TRUNCATED')


def mark_dirty(comp):
	"""Un par cambió: traza cuando deje de moverse (≈ 0,2 s)."""
	if comp.par.Freeze.eval():
		return
	STATE['dirty_t'] = time.time()
	run("op({!r}).module.flush({!r})".format(comp.op('ctl').path, comp.path), delayMilliSeconds=220)


def flush(path):
	comp = op(path)
	if comp is None or STATE['dirty_t'] == 0 or time.time() - STATE['dirty_t'] < 0.2:
		return
	retrace(comp)


def watch(comp):
	"""Carga en frío: traza una vez. Después, con Auto, cada 15 frames mira si in1 cambió y lleva 0,5 s quieta."""
	STATE['n'] += 1
	if not STATE['tried']:
		if STATE['n'] > 2:
			retrace(comp)
		return
	if STATE['n'] % 15 or comp.par.Freeze.eval() or not comp.par.Auto.eval():
		return
	s = sig(comp.op('in1').numpyArray(delayed=True) if has_input(comp) else None)
	now = time.time()
	if s == STATE['seen']:
		STATE['last_s'] = s
	elif s != STATE['last_s']:
		STATE['last_s'] = s
		STATE['seen_t'] = now
	elif now - STATE['seen_t'] > 0.5:
		retrace(comp)
'''
ANIM = r'''# anim de neonGEN: reloj y golpes. Sin Python por frame: el nivel de cada tubo se calcula en el vertex shader.
MODES = ['steady', 'ignite', 'chase', 'alternate', 'blink', 'drawon', 'breathe']
HITS = ['off', 'flash', 'blackout', 'step', 'random', 'reignite']


def running(comp):
	return comp.par.Anim.eval() != 'steady'


def used(comp, name):
	"""¿El efecto puede estar activo? Valor > 0 o un slot de Modulate moviéndolo."""
	am = comp.op('audiomod')
	return comp.par[name].eval() > 0 or (am is not None and am.module.mod_src(comp, name) != 'off')


def need_sec(comp):
	"""¿Hay algo que mire los segundos? Zumbido, parpadeo, averías o golpes."""
	return (used(comp, 'Buzz') or used(comp, 'Flicker') or used(comp, 'Broken')
			or comp.par.Hitaction.eval() != 'off')


def sign(comp):
	return -1.0 if comp.par.Reverse.eval() else 1.0


def fire(comp):
	"""Un golpe (pulso Hit, beat y, en la fase 5, audio): cuenta y hora para el shader."""
	h = comp.op('hit_data')
	comp.op('null_sec').cook(force=True)
	h.par.const1value = float(comp.op('null_sec')['s'].eval())
	h.par.const0value = h.par.const0value.eval() + 1


STATE = {}


def audio_live(comp):
	am = comp.op('audiomod')
	return am is not None and am.module.hits_live(comp)


def beat_on(comp):
	"""¿Hay que vigilar el reloj? Beat / Both, o Audio Hit sin audio que leer (vuelve a beats, como en la librería)."""
	t = comp.par.Hittrigger.eval()
	return t in ('beat', 'both') or (t == 'audio' and not audio_live(comp))


def audio_hit(comp):
	"""Desde util.on_hit_extra (golpe de audiomod)."""
	if comp.par.Hittrigger.eval() in ('audio', 'both'):
		fire(comp)


def tick(comp):
	"""Frame Start (solo con Hit Trigger Beat): un golpe cada vez que cambia el intervalo del reloj común."""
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
PEXEC = r'''# pexec de neonGEN: un par de trazado cambia → traza cuando deje de moverse; Retrace = ya.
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
TUBE_V = r'''// tube_mat (vertex): una instancia = un tramo de tubo (punto i → i + 1). El quad cubre el tramo ensanchado.
uniform sampler2D sTube;    // filas 0-63: x, y, tubo, empieza (x, y en 0..1, y hacia abajo); 1024 por fila
uniform vec4 uRes;          // xy = resolución de salida, z = nº de puntos
uniform vec4 uTube;         // x = grosor (px a 720 de alto)
uniform vec4 uPal;          // x = paleta, y = reparto, z = nº de colores propios
uniform vec4 uC0;           // colores propios (rgb)
uniform vec4 uC1;
uniform vec4 uC2;
uniform vec4 uC3;
uniform vec4 uDouble;       // x = la segunda línea usa el color siguiente
flat out vec3 vCol;
flat out float vLev;        // nivel del tubo (0 apagado, >1 con golpe)
out float vU;               // posición a lo largo del circuito (Draw On)
flat out float vDraw;       // hasta dónde está dibujado (2 = sin Draw On)
uniform vec4 uAn1;          // x = modo, y = reloj (ciclos), z = unidad (0 letra, 1 tubo), w = On Time
uniform vec4 uAn2;          // x = softness, y = posiciones (Alternate), z = segundos, w = semilla
uniform vec4 uLife;         // x = zumbido, y = fracción averiada, z = parpadeo, w = nº de letras
uniform vec4 uHit;          // x = acción, y = nº de golpe, z = hora, w = caída (s)
uniform vec4 uN;            // x = nº de tubos

float h11(float p) { p = fract(p * 0.1031); p *= p + 33.33; p *= p + p; return fract(p); }

// ventana [0, on) de un ciclo, con bordes suaves
float gate(float d, float on, float soft) {
	float e = max(soft * 0.25, 0.001);
	if (on >= 0.999) return 1.0;
	return smoothstep(0.0, e, d) * (1.0 - smoothstep(on - e, on, d));
}

// encendido con titubeos: t = fracción de ciclo desde que le toca
float strike(float t, float key) {
	if (t < 0.0) return 0.0;
	if (t > 0.1) return 1.0;
	return step(0.35 + 0.45 * (1.0 - t / 0.1), h11(floor(t * 160.0) + key * 17.0));
}

float level(float tube, float group, out float draw) {
	int mode = int(uAn1.x + 0.5);
	bool byTube = uAn1.z > 0.5;
	float U = byTube ? tube : group;
	float N = max(byTube ? uN.x : uLife.w, 1.0);
	float key = U + uAn2.w * 0.13;
	float ph = uAn1.y, sec = uAn2.z;
	int act = int(uHit.x + 0.5);
	if (act == 3) ph += uHit.y / (mode == 3 ? max(uAn2.y, 2.0) : N);      // Step
	float c = fract(ph);
	float on = uAn1.w, soft = uAn2.x;
	float lv = 1.0;
	draw = 2.0;
	if (mode == 1) {                                             // Ignite
		lv = strike(c - (U + 0.3 * h11(key)) / N * 0.6, key) * (1.0 - smoothstep(0.96 - soft * 0.1, 0.962, c));
	} else if (mode == 2) {                                      // Chase
		lv = gate(fract(ph - U / N), max(on, 1.0 / N), soft);
	} else if (mode == 3) {                                      // Alternate
		float steps = max(uAn2.y, 2.0);
		float k = floor(c * steps);
		float f = fract(c * steps);
		lv = mod(U, steps) == k ? mix(1.0, smoothstep(0.0, 0.5, f) * smoothstep(1.0, 0.5, f) * 1.0, soft) : 0.0;
	} else if (mode == 4) {                                      // Blink
		lv = gate(c, on, soft);
	} else if (mode == 5) {                                      // Draw On
		draw = c / 0.75;
		lv = 1.0 - smoothstep(0.94 - soft * 0.1, 0.96, c);
	} else if (mode == 6) {                                      // Breathe
		lv = 0.5 - 0.5 * cos(c * 6.2831853);
	}
	// vida propia: zumbido, parpadeo y tubos averiados
	if (uLife.x > 0.0) lv *= 1.0 - uLife.x * 0.3 * h11(floor(sec * 47.0) + key * 3.1);
	if (uLife.z > 0.0) lv *= 1.0 - uLife.z * step(0.9, h11(floor(sec * 14.0) + key * 7.7));
	if (h11(key * 5.3 + 1.7) < uLife.y) {
		float burst = step(0.45, h11(floor(sec * 1.3) + key));             // a ratos falla, a ratos aguanta
		float spark = step(0.55, h11(floor(sec * 19.0) + key * 11.0));
		lv *= mix(1.0, spark * 0.85, burst);
	}
	// golpes
	if (act > 0 && uHit.y > 0.5) {
		float age = sec - uHit.z;
		float env = age >= 0.0 ? exp(-age / max(uHit.w, 0.02) * 3.0) : 0.0;
		if (act == 1) lv = max(lv, env) + env * 0.6;                                        // Flash
		else if (act == 2) lv *= 1.0 - step(0.15, env);                                     // Blackout
		else if (act == 4) {                                                                // Random Off
			if (U == floor(h11(uHit.y * 7.31) * N)) lv *= 1.0 - step(0.08, env) * step(0.3, h11(floor(age * 30.0) + key));
		} else if (act == 5) {                                                              // Reignite
			lv *= strike(age / max(uHit.w, 0.02) * 0.6 - (U + 0.3 * h11(key)) / N * 0.45, key);
		}
	}
	return lv;
}

// 1-9 = gases: rojo neón, azul argón, rosa, verde, amarillo, turquesa, violeta, blanco cálido, blanco frío
vec3 gas(int k) {
	const vec3 G[9] = vec3[9](vec3(1.0, 0.16, 0.06), vec3(0.10, 0.36, 1.0), vec3(1.0, 0.12, 0.55), vec3(0.12, 1.0, 0.36),
		vec3(1.0, 0.74, 0.08), vec3(0.05, 0.92, 0.90), vec3(0.58, 0.20, 1.0), vec3(1.0, 0.72, 0.42), vec3(0.72, 0.86, 1.0));
	return G[k];
}

vec3 pick(float k, int n, bool custom) {
	int i = int(mod(k, float(n)));
	if (custom) return i == 0 ? uC0.rgb : (i == 1 ? uC1.rgb : (i == 2 ? uC2.rgb : uC3.rgb));
	const int MIX[6] = int[6](0, 1, 3, 4, 2, 5);                 // Classic Mix
	return gas(MIX[i]);
}

vec3 tubeColor(float tube, vec4 info) {      // info = u del circuito, u del tubo, letra, azar
	int pal = int(uPal.x + 0.5);
	int second = uDouble.x > 0.5 ? int(info.w) : 0;              // 1 en la segunda línea de Double
	if (pal == 0) return second > 0 ? uC1.rgb : uC0.rgb;         // Single Color
	if (pal < 10) return gas(second > 0 ? (pal + 1) % 9 : pal - 1);
	bool custom = pal == 11;
	int n = custom ? clamp(int(uPal.z + 0.5), 1, 4) : 6;
	int pat = int(uPal.y + 0.5);                                 // letra, tubo, degradado, azar
	float k = info.z;
	if (pat == 1) k = tube;
	else if (pat == 2) k = floor(min(info.x, 0.999) * float(n));
	else if (pat == 3) k = floor(fract(info.w) * 997.0);
	return pick(k + float(second), n, custom);
}
out vec2 vLoc;              // x = px a lo largo del tramo, y = px de través
out float vLen;
out float vHw;
void main() {
	int i = TDInstanceID();
	vLoc = vec2(0.0); vLen = 0.0; vHw = 0.0; vCol = vec3(0.0);
	vLev = 0.0; vU = 0.0; vDraw = 2.0;
	gl_Position = vec4(2.0, 2.0, 2.0, 1.0);
	if (float(i + 1) >= uRes.z) return;
	vec4 a4 = texelFetch(sTube, ivec2(i & 1023, i >> 10), 0);
	vec4 b4 = texelFetch(sTube, ivec2((i + 1) & 1023, (i + 1) >> 10), 0);
	if (b4.w > 0.5) return;                                     // b empieza otro tubo
	vec2 a = a4.xy * uRes.xy;
	vec2 b = b4.xy * uRes.xy;
	vec2 d = b - a;
	float L = length(d);
	vec2 dir = L > 1e-4 ? d / L : vec2(1.0, 0.0);
	float hw = max(uTube.x * uRes.y / 720.0, 0.5) * 0.5;
	float e = hw + 1.0;
	vec3 P = TDPos();
	float la = P.x > 0.0 ? L + e : -e;
	float lc = P.y > 0.0 ? e : -e;
	vec2 pos = a + dir * la + vec2(-dir.y, dir.x) * lc;
	vLoc = vec2(la, lc); vLen = L; vHw = hw;
	vec4 ia = texelFetch(sTube, ivec2(i & 1023, 64 + (i >> 10)), 0);
	vec4 ib = texelFetch(sTube, ivec2((i + 1) & 1023, 64 + ((i + 1) >> 10)), 0);
	vCol = tubeColor(a4.z, ia);
	float draw;
	vLev = level(a4.z, ia.z, draw);
	vDraw = draw;
	vU = P.x > 0.0 ? ib.x : ia.x;
	gl_Position = vec4(pos.x / uRes.x * 2.0 - 1.0, 1.0 - pos.y / uRes.y * 2.0, 0.0, 1.0);
}
'''
TUBE_P = r'''// tube_mat (pixel): sección de un tubo de neón (vidrio de color + gas casi blanco en el eje), premultiplicado.
// Se mezcla con MÁXIMO: como todo decrece con la distancia al eje, la unión de cápsulas no deja costuras.
uniform vec4 uCol;          // a = brillo
flat in vec3 vCol;          // color del gas
flat in float vLev;
in float vU;
flat in float vDraw;
uniform vec4 uCore;         // x = tamaño del núcleo (fracción del radio), y = cuánto blanquea
in vec2 vLoc;
in float vLen;
in float vHw;
out vec4 oFragColor;
void main() {
	TDCheckDiscard();
	float x = clamp(vLoc.x, 0.0, vLen);
	float dist = length(vec2(vLoc.x - x, vLoc.y));
	float a = clamp(0.5 + vHw - dist, 0.0, 1.0);
	if (a < 0.002) discard;
	float r = clamp(dist / vHw, 0.0, 1.0);
	float core = 1.0 - smoothstep(uCore.x - 0.25, uCore.x + 0.25, r);
	vec3 c = vCol * (1.0 - 0.3 * r * r);
	c = mix(c, vec3(1.0), core * uCore.y);
	c = clamp(c * uCol.a, 0.0, 1.0);
	float lv = vLev * step(vU, vDraw);              // apagado: transparente, debajo queda el vidrio (glass_pixel)
	c = clamp(c * (1.0 + max(lv - 1.0, 0.0)), 0.0, 1.0);
	a *= clamp(lv, 0.0, 1.0);
	if (a < 0.002) discard;
	oFragColor = TDOutputSwizzle(vec4(c * a, a));
}
'''
GLASS_P = r'''// glass_mat (pixel): el vidrio del tubo sin luz (se ve cuando el tubo está apagado). Premultiplicado, mezcla over.
uniform vec4 uGlass;        // x = visibilidad del vidrio apagado
in vec2 vLoc;
in float vLen;
in float vHw;
flat in vec3 vCol;
out vec4 oFragColor;
void main() {
	TDCheckDiscard();
	float x = clamp(vLoc.x, 0.0, vLen);
	float dist = length(vec2(vLoc.x - x, vLoc.y));
	float a = clamp(0.5 + vHw - dist, 0.0, 1.0) * uGlass.x;
	if (a < 0.002) discard;
	float side = vLoc.y / max(vHw, 0.5);
	float r = clamp(dist / vHw, 0.0, 1.0);
	vec3 c = mix(vec3(0.16, 0.17, 0.19), vCol * 0.3, 0.45) * (1.0 - 0.45 * r * r);
	c += 0.22 * smoothstep(0.35, 0.0, abs(side - 0.4));          // reflejo a un lado
	oFragColor = TDOutputSwizzle(vec4(c * a, a));
}
'''

MODES = [('steady', 'Steady'), ('ignite', 'Ignite'), ('chase', 'Chase'), ('alternate', 'Alternate'), ('blink', 'Blink'),
		 ('drawon', 'Draw On'), ('breathe', 'Breathe')]
HITS = [('off', 'Off'), ('flash', 'Flash'), ('blackout', 'Blackout'), ('step', 'Step'), ('random', 'Random Off'),
		('reignite', 'Reignite')]
EVERY = [('0.25', '1/4'), ('0.5', '1/2'), ('1', '1'), ('2', '2'), ('4', '4'), ('8', '8'), ('16', '16')]

def setpar(o, name, val):
	p = getattr(o.par, name, None)
	if p is None:
		print('build4: AVISO, {} no tiene par {}'.format(o.path, name))
		return
	try:
		p.val = val
	except Exception as e:
		print('build4: AVISO, {}.{} = {!r}: {}'.format(o.path, name, val, e))

def setexpr(o, name, expr):
	p = getattr(o.par, name, None)
	if p is None:
		print('build4: AVISO, {} no tiene par {}'.format(o.path, name))
		return
	p.expr = expr
	p.mode = ParMode.EXPRESSION

def make(optype, name, x, y, parent=None):
	par = parent or comp
	o = par.op(name)
	if o is not None and o.OPType != optype.__name__:
		o.destroy()
		o = None
	if o is None:
		o = par.create(optype, name)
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

def num(pg, kind, name, label, default, lo, hi, clamp=(False, False)):
	p, new = _get(name, lambda: (pg.appendInt if kind == 'i' else pg.appendFloat)(name, label=label))
	p.default = default
	p.min = p.normMin = lo
	p.max = p.normMax = hi
	p.clampMin, p.clampMax = clamp
	if new:
		p.val = default
	return p

def menu(pg, name, label, items, default):
	p, new = _get(name, lambda: pg.appendMenu(name, label=label))
	p.menuNames = [i[0] for i in items]
	p.menuLabels = [i[1] for i in items]
	p.default = default
	if new:
		p.val = default
	return p

def toggle(pg, name, label, default):
	p, new = _get(name, lambda: pg.appendToggle(name, label=label))
	p.default = default
	if new:
		p.val = default
	return p

def code(name, txt, x, y, lang='python'):
	d = make(textDAT, name, x, y)
	d.par.language = lang
	d.text = txt
	return d

def rgb(pg, name, label, vals):
	p0 = getattr(comp.par, name + 'r', None)
	ps = pg.appendRGB(name, label=label) if p0 is None else list(p0.tuplet)
	for p, v in zip(ps, vals):
		p.default = v
		if p0 is None:
			p.val = v

pg = page('Animate')
menu(pg, 'Anim', 'Animation', MODES, 'steady')
menu(pg, 'Unit', 'Unit', [('letter', 'Letter / Shape'), ('tube', 'Tube')], 'letter')
menu(pg, 'Sync', 'Sync', [('free', 'Free (seconds)'), ('beat', 'Beat (common clock)')], 'free')
num(pg, 'f', 'Speed', 'Speed (cycles/s)', 0.25, 0.0, 4.0, (True, False))
menu(pg, 'Every', 'Every (beats)', EVERY, '4')
toggle(pg, 'Reverse', 'Reverse', False)
num(pg, 'f', 'Ontime', 'On Time', 0.5, 0.02, 1.0, (True, True))
num(pg, 'i', 'Steps', 'Alternate Positions', 2, 2, 4, (True, True))
num(pg, 'f', 'Softness', 'Softness', 0.1, 0.0, 1.0, (True, True))
_get('Resync', lambda: pg.appendPulse('Resync', label='Resync'))
num(pg, 'f', 'Buzz', 'Buzz', 0.0, 0.0, 1.0, (True, True))
num(pg, 'f', 'Flicker', 'Flicker', 0.0, 0.0, 1.0, (True, True))
num(pg, 'f', 'Broken', 'Broken Tubes', 0.0, 0.0, 1.0, (True, True))
num(pg, 'f', 'Unlit', 'Unlit Glass', 0.8, 0.0, 1.0, (True, True))
comp.par.Speed.enableExpr = "me.par.Sync == 'free'"
comp.par.Every.enableExpr = "me.par.Sync == 'beat'"
comp.par.Ontime.enableExpr = "me.par.Anim in ('chase', 'blink')"
comp.par.Steps.enableExpr = "me.par.Anim == 'alternate'"

pg = page('Hits')
menu(pg, 'Hittrigger', 'Hit Trigger', [('manual', 'Manual (Hit button)'), ('beat', 'Beat')], 'manual')
menu(pg, 'Hitevery', 'Hit Every (beats)', EVERY, '1')
menu(pg, 'Hitaction', 'Hit Action', HITS, 'flash')
num(pg, 'f', 'Hitdecay', 'Hit Decay (s)', 0.4, 0.02, 3.0, (True, False))
_get('Hit', lambda: pg.appendPulse('Hit', label='Hit'))
comp.par.Hitevery.enableExpr = "me.par.Hittrigger != 'manual'"
comp.sortCustomPages('Trace', 'Circuit', 'Tubes', 'Mount', 'Color', 'Glow', 'Wall', 'Animate', 'Hits', 'Preview', 'About')
comp.par.Version.readOnly = False
comp.par.Version.val = comp.par.Version.default = VERSION
comp.par.Version.readOnly = True

code('ctl', CTL, 175, 400)
code('anim', ANIM, 175, 650)
code('libclock', LIBCLOCK, 350, 650)
code('tube_vertex', TUBE_V, 525, 500, 'glsl')
code('tube_pixel', TUBE_P, 700, 500, 'glsl')
code('glass_pixel', GLASS_P, 1400, 500, 'glsl')
comp.op('pexec').text = PEXEC

P = 'parent().par.'
A = "op('anim').module."

def wire(dst, i, src):
	if len(dst.inputConnectors) <= i or not dst.inputConnectors[i].connections:
		src.outputConnectors[0].connect(dst)

cr = make(constantCHOP, 'clk_rate', 0, 800)
setpar(cr, 'const0name', 't')
setexpr(cr, 'const0value', P + "Speed.eval() * " + A + "sign(parent()) if " + A + "running(parent()) else 0")
cs = make(speedCHOP, 'clk_speed', 175, 800)
wire(cs, 0, cr)
cl = make(constantCHOP, 'clk_lib', 175, 950)
setpar(cl, 'const0name', 't')
setexpr(cl, 'const0value', "op('libclock').module.held(parent(), " + A + "running(parent())) / float(parent().par.Every.eval()) * " + A + "sign(parent())")
c0 = make(constantCHOP, 'clk_zero', 175, 1100)
setpar(c0, 'const0name', 't')
setpar(c0, 'const0value', 0)
sw = make(switchCHOP, 'clk_src', 350, 950)
for i, src in enumerate((cs, cl, c0)):
	wire(sw, i, src)
setexpr(sw, 'index', "2 if parent().par.Anim.eval() == 'steady' else (1 if parent().par.Sync.eval() == 'beat' else 0)")
nc = make(nullCHOP, 'null_clk', 525, 950)
wire(nc, 0, sw)

sr = make(constantCHOP, 'sec_rate', 0, 1250)
setpar(sr, 'const0name', 's')
setpar(sr, 'const0value', 1)
ss = make(speedCHOP, 'sec_speed', 175, 1250)
wire(ss, 0, sr)
ns = make(nullCHOP, 'null_sec', 350, 1250)
wire(ns, 0, ss)

hd = make(constantCHOP, 'hit_data', 525, 1250)
setpar(hd, 'const0name', 'count')
setpar(hd, 'const1name', 't0')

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
setexpr(he, 'active', A + 'beat_on(parent())')

def idx(par, table):
	return '{!r}.index({}{}.eval())'.format([t[0] for t in table], P, par)

tm = comp.op('tube_mat')

def uni(m, uname, exprs):
	names = [getattr(m.par, 'vec%dname' % i).eval() for i in range(m.seq.vec.numBlocks)]
	i = names.index(uname) if uname in names else m.seq.vec.numBlocks
	if uname not in names:
		m.seq.vec.numBlocks = i + 1
	setpar(m, 'vec%dname' % i, uname)
	for cn, e in zip('xyzw', exprs):
		setexpr(m, 'vec%dvalue%s' % (i, cn), e)

uni(tm, 'uAn1', (idx('Anim', MODES), "float(op('null_clk')['t']) if " + A + "running(parent()) else 0", "int(" + P + "Unit == 'tube')", P + 'Ontime'))
uni(tm, 'uAn2', (P + 'Softness', P + 'Steps', "float(op('null_sec')['s']) if " + A + "need_sec(parent()) else 0", P + 'Seed'))
uni(tm, 'uLife', (P + 'Buzz', P + 'Broken', P + 'Flicker', "float(op('n_data')['ngroups'])"))
uni(tm, 'uHit', (idx('Hitaction', HITS), "float(op('hit_data')['count'])", "float(op('hit_data')['t0'])", P + 'Hitdecay'))
uni(tm, 'uN', ("float(op('n_data')['ntubes'])",))

# el vidrio apagado: los mismos tramos, mezcla over, dentro del render de herrajes (bajo los tubos, fuera del halo)
gm = make(glslMAT, 'glass_mat', 700, -600)
for d in list(gm.docked):
	d.destroy()
for n_, v_ in (('vdat', 'tube_vertex'), ('pdat', 'glass_pixel'), ('blending', True), ('srcblend', 'one'), ('destblend', 'omsa'),
			   ('depthtest', False), ('depthwriting', False), ('cullface', 'neither')):
	setpar(gm, n_, v_)
gm.seq.sampler.numBlocks = 1
setpar(gm, 'sampler0name', 'sTube')
setpar(gm, 'sampler0top', 'tube_data')
setpar(gm, 'sampler0filter', 'nearest')
# uniforms del vertex: iguales que en tube_mat salvo el nivel, que aquí no se usa (así el vidrio no cocina por frame)
for uname in ('uRes', 'uTube', 'uPal', 'uC0', 'uC1', 'uC2', 'uC3', 'uDouble'):
	names = [getattr(tm.par, 'vec%dname' % i).eval() for i in range(tm.seq.vec.numBlocks)]
	i = names.index(uname)
	ex = []
	for cn in 'xyzw':
		p = getattr(tm.par, 'vec%dvalue%s' % (i, cn))
		ex.append(p.expr if p.mode == ParMode.EXPRESSION else repr(p.eval()))
	uni(gm, uname, ex)
uni(gm, 'uGlass', (P + 'Unlit',))
for uname in ('uAn1', 'uAn2', 'uLife', 'uHit', 'uN'):           # declarados en el vertex: a 0 (nivel 1, sin usar)
	uni(gm, uname, ('0', '0', '0', '0'))

g = make(geometryCOMP, 'glass_geo', 1050, -600)
for o in list(g.children):
	if o.name != 'quad':
		o.destroy()
q = make(rectangleSOP, 'quad', 0, 0, parent=g)
setpar(q, 'sizex', 1.0)
setpar(q, 'sizey', 1.0)
q.render = q.display = True
setpar(g, 'material', 'glass_mat')
setpar(g, 'instancing', True)
setpar(g, 'instancecountmode', 'manual')
setexpr(g, 'numinstances', "max(int(op('n_data')['npts']) - 1, 1)")
setpar(g, 'drawpriority', 0)
setpar(comp.op('hw_geo'), 'drawpriority', 1)             # el número más alto se dibuja antes
setpar(comp.op('render_hw'), 'geometry', 'hw_geo glass_geo')

mod = comp.op('ctl').module
mod.STATE.update(res=None, tex=None, hw=None, tried=False)
mod.retrace(comp)
print('build4: hecho')
