# carouselGEN — build2: transiciones (Slide, Zoom, Wipe, Dissolve), animación y tint
# Ejecutar DENTRO del COMP (Text DAT build2 → Run Script) DESPUÉS de build1. Idempotente; conserva los valores.
# Si se re-ejecuta build1 (rehace el util y el shader de la fase 1), re-ejecutar build2 después.
#
#   Animación (página Animation), por beats del reloj del módulo:
#     Logos: Spin (vueltas por compás, spin_rate → spin_speed: Speed CHOP en bucle 0..1) y Beat Pulse (escala).
#     Textos: Pulse (escala por segmento, desde su centro), Blink y Reveal (un segmento más cada N beats).
#     Intensity multiplica los pulsos.
#   Color: Tint de logos y de textos (Amount 0 = original, 1 = color plano con su alfa).
#   Datos: seg_rects (Table DAT, la caja de cada segmento: 16 por campo) → seg_chop → seg_tex (48 × 1, 32f), que
#     el shader lee para escalar y revelar por segmento; slot_s (inicio en beats de las capas A / B, para Reveal).
#   El reloj del shader (clock_sw) va en vivo durante una transición o si la capa visible tiene animación.

comp = me.parent()
VERSION = '0.2.0'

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
		for d in list(o.docked):
			d.dock = None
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

def color(pg, name, label, rgb):
	p0 = getattr(comp.par, name + 'r', None)
	new = p0 is None
	ps = pg.appendRGB(name, label=label) if new else list(p0.tuplet)
	if not new:
		ps[0].label = label
	for p, v in zip(ps, rgb):
		p.default = v
		if new:
			p.val = v
	return ps[0]

def section(p):
	try:
		p.startSection = True
	except Exception:
		pass

BEATS = (['0.25', '0.5', '1', '2', '4', '8', '16', '32'], ['1/4', '1/2', '1', '2', '4', '8', '16', '32'])

# ---------------------------------------------------------------------------
# 1. Parámetros
# ---------------------------------------------------------------------------
pg = page('Time')
menu(pg, 'Transdir', 'Transition Direction', ['left', 'right', 'up', 'down'],
	 ['Left ←', 'Right →', 'Up ↑', 'Down ↓'], 'left')
comp.par.Transdir.enableExpr = "me.par.Trans in ('slide', 'wipe')"
try:
	pg.sort('Sync', 'Bpm', 'Resync', 'Logounit', 'Logobeats', 'Logosecs', 'Textunit', 'Textbeats', 'Textsecs',
			'Blank', 'Blankunit', 'Blankbeats', 'Blanksecs', 'Order', 'Quantize', 'Snap', 'Trans', 'Transdir',
			'Transunit', 'Transbeats', 'Transsecs', 'Next', 'Prev', 'Hold', 'Restart')
except Exception as e:
	print('build2: AVISO, no pude ordenar Time:', e)

pg = page('Animation')
num(pg, 'f', 'Animamount', 'Intensity (pulses)', 1.0, 0.0, 2.0, (True, False))
p = num(pg, 'f', 'Logospin', 'Logo Spin (turns / bar)', 0.0, -2.0, 2.0, (False, False))
section(p)
num(pg, 'f', 'Logopulse', 'Logo Beat Pulse', 0.0, 0.0, 1.0, (True, False))
menu(pg, 'Logopulseevery', 'Logo Pulse Every (beats)', BEATS[0], BEATS[1], '1')
num(pg, 'f', 'Logopulsedecay', 'Logo Pulse Decay', 0.5, 0.05, 1.0, (True, True))
for n in ('Logopulseevery', 'Logopulsedecay'):
	comp.par[n].enableExpr = 'me.par.Logopulse > 0'
p = num(pg, 'f', 'Textpulse', 'Text Pulse', 0.0, 0.0, 1.0, (True, False))
section(p)
menu(pg, 'Textpulseevery', 'Text Pulse Every (beats)', BEATS[0], BEATS[1], '1')
num(pg, 'f', 'Textpulsedecay', 'Text Pulse Decay', 0.5, 0.05, 1.0, (True, True))
for n in ('Textpulseevery', 'Textpulsedecay'):
	comp.par[n].enableExpr = 'me.par.Textpulse > 0'
p = toggle(pg, 'Textblink', 'Text Blink', False)
section(p)
menu(pg, 'Textblinkevery', 'Text Blink Every (beats)', BEATS[0], BEATS[1], '1')
num(pg, 'f', 'Textblinkduty', 'Text Blink On', 0.5, 0.05, 0.95, (True, True))
for n in ('Textblinkevery', 'Textblinkduty'):
	comp.par[n].enableExpr = 'me.par.Textblink'
p = toggle(pg, 'Textreveal', 'Text Reveal (one segment each)', False)
section(p)
menu(pg, 'Textrevealevery', 'Text Reveal Every (beats)', BEATS[0], BEATS[1], '1')
comp.par.Textrevealevery.enableExpr = 'me.par.Textreveal'

pg = page('Color')
color(pg, 'Logotint', 'Logo Tint', (1.0, 1.0, 1.0))
num(pg, 'f', 'Logotintamt', 'Logo Tint Amount', 0.0, 0.0, 1.0, (True, True))
p = color(pg, 'Texttint', 'Text Tint', (1.0, 1.0, 1.0))
section(p)
num(pg, 'f', 'Texttintamt', 'Text Tint Amount', 0.0, 0.0, 1.0, (True, True))

comp.par.Version.readOnly = False
comp.par.Version.val = VERSION
comp.par.Version.readOnly = True
ORDER = ['Content', 'Logos', 'Text', 'Time', 'Animation', 'Color', 'Input', 'Output', 'About']
try:
	comp.sortCustomPages(*[n for n in ORDER if n in [x.name for x in comp.customPages]])
except Exception as e:
	print('build2: AVISO, no pude ordenar páginas:', e)
print('build2: parámetros OK')

# ---------------------------------------------------------------------------
# 2. util: se añade tras una marca (re-ejecutable)
# ---------------------------------------------------------------------------
MARK = '\n# ---- build2: animación, cajas de segmentos, inicio de las capas ----\n'
UTIL2 = MARK + '''
def spin_rate(comp):
	"""Vueltas por segundo del Spin (vueltas por compás de 4 beats)."""
	return float(pv(comp, 'Logospin', 0.0)) * rate(comp) / 4.0


def anim_on(comp, btype):
	"""¿La capa visible (B) tiene animación? Si no, el reloj del shader se queda quieto."""
	if btype == LOGO:
		return float(pv(comp, 'Logospin', 0.0)) != 0.0 or float(pv(comp, 'Logopulse', 0.0)) * float(pv(comp, 'Animamount', 1.0)) > 0.0
	if btype == TEXT:
		return (float(pv(comp, 'Textpulse', 0.0)) * float(pv(comp, 'Animamount', 1.0)) > 0.0
				or bool(pv(comp, 'Textblink', False)) or bool(pv(comp, 'Textreveal', False)))
	return False


def write_rects(comp):
	"""Caja de cada segmento (px, origen abajo-izquierda), 16 por campo, para Pulse y Reveal."""
	t = comp.op('seg_rects')
	if t is None:
		return
	new = [['x0', 'y0', 'x1', 'y1']]
	for k in (1, 2, 3):
		size, rows = ROWS.get((comp.path, k), (0.0, []))
		tt = comp.op('text%d' % k)
		R = [['0', '0', '0', '0'] for i in range(16)]
		for r in rows:
			x, y, s, i = r
			if i < 16:
				w = float(tt.evalTextSize(s)[0])
				R[i] = ['%.1f' % v for v in (x - 0.15 * size, y - 0.3 * size, x + w + 0.15 * size, y + 1.05 * size)]
		new += R
	old = [[c.val for c in t.row(r)] for r in range(t.numRows)]
	if new != old:
		t.clear()
		for r in new:
			t.appendRow(r)


_apply_text_b1 = apply_text


def apply_text(comp, k):
	_apply_text_b1(comp, k)
	write_rects(comp)


_show_b1 = show


def show(comp, s, item, state_len, state_unit):
	"""Además: inicio en beats de las capas A / B (Reveal cuenta desde el inicio de su capa)."""
	bt = now(comp, 'beats')
	cur = s.get('cur') or {}
	if cur.get('unit') == 'beats' and abs(float(cur.get('t0', bt)) - bt) < 1.0:
		bt = float(cur['t0'])                       # el inicio exacto del estado (Quantize, encadenado)
	s['a_t0'] = s.get('b_t0', bt)
	s['b_t0'] = bt
	c = comp.op('slot_s')
	if c is not None:
		c.par.const0value, c.par.const1value = s['a_t0'], s['b_t0']
	_show_b1(comp, s, item, state_len, state_unit)
'''
ut = comp.op('util')
txt = ut.text
if MARK in txt:
	txt = txt[:txt.index(MARK)]
ut.text = txt + UTIL2

# ---------------------------------------------------------------------------
# 3. Operadores nuevos
# ---------------------------------------------------------------------------
U = "op('util').module."
srt = make(constantCHOP, 'spin_rate', 0, -1125)
setpar(srt, 'const0name', 'spin')
setexpr(srt, 'const0value', U + 'spin_rate(parent())')
ssp = make(speedCHOP, 'spin_speed', 175, -1125)
connect(ssp, 0, srt)
setpar(ssp, 'limittype', 'loop')
setpar(ssp, 'min', 0)
setpar(ssp, 'max', 1)
nsp = make(nullCHOP, 'null_spin', 350, -1125)
connect(nsp, 0, ssp)

cl = comp.op('clock_live')
cl.seq.const.numBlocks = 3
setpar(cl, 'const2name', 'spin')
setexpr(cl, 'const2value', "op('null_spin')[0].eval()")
cf = comp.op('clock_frozen')
cf.seq.const.numBlocks = 3
setpar(cf, 'const2name', 'spin')
setexpr(comp.op('clock_sw'), 'index', "1 if op('slot_t')['moving'].eval() >= 0.5 or "
		"op('util').module.anim_on(parent(), int(op('slot_b')['type'].eval())) else 0")

ss = make(constantCHOP, 'slot_s', 1050, -625)
ss.seq.const.numBlocks = 2
setpar(ss, 'const0name', 'a_t0')
setpar(ss, 'const1name', 'b_t0')

sr = make(tableDAT, 'seg_rects', 0, -625)
sc = make(dattoCHOP, 'seg_chop', 175, -625)
setpar(sc, 'dat', sr.name)
setpar(sc, 'output', 'chanpercol')
setpar(sc, 'firstrow', 'names')
setpar(sc, 'firstcolumn', 'values')
st = make(choptoTOP, 'seg_tex', 350, -625)
setpar(st, 'chop', sc.name)
setpar(st, 'dataformat', 'rgba')
setpar(st, 'format', 'rgba32float')

# ---------------------------------------------------------------------------
# 4. Shader (completo: sustituye al de build1)
# ---------------------------------------------------------------------------
SHADER = '''// carouselGEN: capa A (sale) y capa B (entra) con animación, tint y transiciones; salida premultiplicada.
uniform vec4 uRes;       // xy = lienzo (px)
uniform vec4 uLogo;      // x = tamaño, yz = posición (× lienzo), w = Normalize (0 Fit, 1 Area, 2 Ink)
uniform vec4 uLogo2;     // xy = Max Width / Max Height (× lienzo)
uniform vec4 uAnimL;     // logos: x = pulso (× Intensity), y = cada (beats), z = caída (× intervalo), w = Spin on
uniform vec4 uAnimT;     // textos: x = pulso, y = cada, z = caída
uniform vec4 uAnimT2;    // textos: x = Blink on, y = cada, z = tiempo encendido, w = Reveal cada (0 = off)
uniform vec4 uTintL;     // rgb + cantidad
uniform vec4 uTintT;
uniform vec4 uTrans;     // x = dirección (0 izquierda, 1 derecha, 2 arriba, 3 abajo)
uniform vec4 uClock[1];  // x = beats, y = segundos, z = giro del Spin (vueltas 0..1)
uniform vec4 uA[1];      // tipo (0 nada, 1 logo, 2 texto, 3 in), índice, proporción, escala
uniform vec4 uB[1];
uniform vec4 uT[1];      // t0, duración, unidad (0 beats, 1 s), modo
uniform vec4 uS[1];      // x = inicio de A (beats), y = inicio de B
out vec4 fragColor;

const float TAU = 6.28318530718;

float env(float every, float decay) {             // 1 en el golpe, cae a 0 en decay × intervalo
	float ph = fract(uClock[0].x / max(every, 0.001));
	float d = clamp(ph / max(decay, 0.001), 0.0, 1.0);
	return (1.0 - d) * (1.0 - d);
}

vec4 tint(vec4 c, vec4 t) {
	c.rgb = mix(c.rgb, t.rgb * c.a, t.w);
	return c;
}

// <<inputs
vec4 inAt(vec2 px) {
	return texture(sTD2DInputs[3], px / uRes.xy);
}
// inputs>>

vec2 logoSize(float aspect, float scale) {
	float a = max(aspect, 0.01);
	vec2 wh;
	if (uLogo.w < 0.5) {
		vec2 box = max(uLogo.x, 0.001) * uRes.xy;
		wh = (a > box.x / box.y) ? vec2(box.x, box.x / a) : vec2(box.y * a, box.y);
	} else {
		float q = sqrt(a);
		wh = max(uLogo.x, 0.001) * min(uRes.x, uRes.y) * vec2(q, 1.0 / q);
	}
	wh *= max(scale, 0.01);
	vec2 cap = max(uLogo2.xy, 0.01) * uRes.xy;
	return wh * min(1.0, min(cap.x / wh.x, cap.y / wh.y));
}

vec4 logoAt(vec4 L, vec2 px) {
	vec2 wh = logoSize(L.z, L.w);
	float side = max(wh.x, wh.y);                 // celda cuadrada con el logo encajado
	float s = 1.0 + uAnimL.x * env(uAnimL.y, uAnimL.z);
	vec2 d = (px - uRes.xy * (0.5 + uLogo.yz)) / s;
	if (uAnimL.w > 0.5) {
		float a = uClock[0].z * TAU;                // positivo = sentido horario
		d = vec2(cos(a) * d.x - sin(a) * d.y, sin(a) * d.x + cos(a) * d.y);
	}
	vec2 uv = d / side + 0.5;
	if (uv.x < 0.0 || uv.y < 0.0 || uv.x > 1.0 || uv.y > 1.0) return vec4(0.0);
	float g = 1.0 / (side * s);
	return tint(textureGrad(sTD2DArrayInputs[0], vec3(uv, L.y), vec2(g, 0.0), vec2(0.0, g)), uTintL);
}

vec4 textTex(int k, vec2 q) {
	vec2 uv = q / uRes.xy;
	if (k == 1) return texture(sTD2DInputs[0], uv);
	if (k == 2) return texture(sTD2DInputs[1], uv);
	if (k == 3) return texture(sTD2DInputs[2], uv);
	return vec4(0.0);
}

vec4 textAt(vec4 L, vec2 px, float t0) {
	int k = int(L.y + 0.5);
	if (uAnimT2.x > 0.5 && fract(uClock[0].x / max(uAnimT2.y, 0.001)) >= uAnimT2.z) return vec4(0.0);   // Blink
	float s = 1.0 + uAnimT.x * env(uAnimT.y, uAnimT.z);
	bool rev = uAnimT2.w > 0.0;
	if (s == 1.0 && !rev) return tint(textTex(k, px), uTintT);
	int shown = rev ? int(floor(max(uClock[0].x - t0, 0.0) / uAnimT2.w + 0.001)) + 1 : 16;
	for (int i = 0; i < 16; i++) {                // cada segmento escala desde su centro; Reveal por orden
		if (i >= shown) break;
		vec4 r = texelFetch(sTD2DInputs[4], ivec2((k - 1) * 16 + i, 0), 0);
		if (r.z <= r.x) break;
		vec2 c = 0.5 * (r.xy + r.zw);
		vec2 q = c + (px - c) / s;
		if (q.x >= r.x && q.x <= r.z && q.y >= r.y && q.y <= r.w) return tint(textTex(k, q), uTintT);
	}
	return vec4(0.0);
}

vec4 layerAt(vec4 L, vec2 px, float t0) {
	int t = int(L.x + 0.5);
	if (t == 1) return logoAt(L, px);
	if (t == 2) return textAt(L, px, t0);
	if (t == 3) return inAt(px);
	return vec4(0.0);
}

float progress() {
	if (uT[0].y <= 0.0) return 1.0;
	float t = (uT[0].z < 0.5) ? uClock[0].x : uClock[0].y;
	return clamp((t - uT[0].x) / uT[0].y, 0.0, 1.0);
}

vec2 dirv() {
	int d = int(uTrans.x + 0.5);
	if (d == 1) return vec2(1.0, 0.0);
	if (d == 2) return vec2(0.0, 1.0);
	if (d == 3) return vec2(0.0, -1.0);
	return vec2(-1.0, 0.0);
}

float hash12(vec2 p) {
	vec3 p3 = fract(vec3(p.xyx) * 0.1031);
	p3 += dot(p3, p3.yzx + 33.33);
	return fract((p3.x + p3.y) * p3.z);
}

// <<trans
vec4 transition(vec2 px, float p, int mode) {
	if (mode == 0 || p >= 1.0) return layerAt(uB[0], px, uS[0].y);
	vec2 R = uRes.xy;
	float e = p * p * (3.0 - 2.0 * p);
	if (mode == 2) {                              // Slide: B empuja a A en la dirección
		vec2 dv = dirv() * R;
		vec4 a = layerAt(uA[0], px - dv * e, uS[0].x);
		vec4 b = layerAt(uB[0], px - dv * (e - 1.0), uS[0].y);
		return b + a * (1.0 - b.a);
	}
	if (mode == 3) {                              // Zoom: A crece y se va, B llega desde pequeño
		vec2 c = 0.5 * R;
		vec4 a = layerAt(uA[0], c + (px - c) / (1.0 + 0.5 * e), uS[0].x);
		vec4 b = layerAt(uB[0], c + (px - c) / (0.6 + 0.4 * e), uS[0].y);
		return mix(a, b, e);
	}
	vec4 a = layerAt(uA[0], px, uS[0].x);
	vec4 b = layerAt(uB[0], px, uS[0].y);
	if (mode == 4) {                              // Wipe con borde suave, avanza en la dirección
		float w = dot(px / R - 0.5, -dirv()) + 0.5;
		float soft = 0.06;
		float edge = mix(1.0 + soft, -soft, e);
		return mix(a, b, smoothstep(edge - soft, edge + soft, w));
	}
	if (mode == 5) {                              // Dissolve en bloques
		float blk = max(R.y / 60.0, 2.0);
		return mix(a, b, step(hash12(floor(px / blk)), p));
	}
	return mix(a, b, p);                          // Fade
}
// trans>>

void main() {
	vec2 px = vUV.st * uRes.xy;
	fragColor = TDOutputSwizzle(transition(px, progress(), int(uT[0].w + 0.5)));
}
'''
gl = comp.op('glsl_carousel')
comp.op('carousel_px').text = SHADER
want = [comp.op('tex_logos'), comp.op('text1'), comp.op('text2'), comp.op('text3'), comp.op('in_empty'), st]
have = [ic.connections[0].owner.name if ic.connections else None for ic in gl.inputConnectors]
if have[:len(want)] != [w.name for w in want]:
	cur4 = gl.inputConnectors[4].connections[0].owner if len(gl.inputConnectors) > 4 and gl.inputConnectors[4].connections else None
	if cur4 is not None:
		want[4] = cur4                           # la entrada In la gestiona build3
	if have[:len(want)] != [w.name for w in want]:
		for ic in reversed(list(gl.inputConnectors)):
			if ic.connections:
				ic.disconnect()
		for i, w in enumerate(want):
			gl.inputConnectors[i].connect(w)

V = [('uAnimL', ('parent().par.Logopulse * parent().par.Animamount', 'float(parent().par.Logopulseevery.eval())',
				 'parent().par.Logopulsedecay', '1 if parent().par.Logospin != 0 else 0')),
	 ('uAnimT', ('parent().par.Textpulse * parent().par.Animamount', 'float(parent().par.Textpulseevery.eval())',
				 'parent().par.Textpulsedecay', '0')),
	 ('uAnimT2', ('1 if parent().par.Textblink else 0', 'float(parent().par.Textblinkevery.eval())',
				  'parent().par.Textblinkduty',
				  'float(parent().par.Textrevealevery.eval()) if parent().par.Textreveal else 0')),
	 ('uTintL', ('parent().par.Logotintr', 'parent().par.Logotintg', 'parent().par.Logotintb', 'parent().par.Logotintamt')),
	 ('uTintT', ('parent().par.Texttintr', 'parent().par.Texttintg', 'parent().par.Texttintb', 'parent().par.Texttintamt')),
	 ('uTrans', ("['left', 'right', 'up', 'down'].index(parent().par.Transdir.eval())", '0', '0', '0'))]
gl.seq.vec.numBlocks = 3 + len(V)
for j, (name, exprs) in enumerate(V):
	i = 3 + j
	setpar(gl, 'vec%dname' % i, name)
	for comp_, e in zip('xyzw', exprs):
		setexpr(gl, 'vec%dvalue%s' % (i, comp_), e)
gl.seq.array.numBlocks = 5
setpar(gl, 'array4name', 'uS')
setpar(gl, 'array4type', 'vec4')
setpar(gl, 'array4arraytype', 'uniformarray')
setpar(gl, 'array4chop', ss.name)

ut.module.apply_texts(comp)
ut.module.refresh_layers(comp)
print('build2: OK', VERSION)
