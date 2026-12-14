# shapeGEN — build2: Echoes (ecos del contorno) y Repeat (corona o fila de copias)
# Ejecutar DENTRO del COMP, después de build1 (si se re-ejecuta build1, volver a ejecutar este). Idempotente.
# Conserva la función Shape del shader de build1 y reescribe lo que va desde Cov() hasta el final.
#
#   Echoes: Offset (líneas a distancia constante del contorno, coste casi nulo) o Scale (copias escaladas y giradas,
#     una evaluación por copia). Phase 0..1 hace nacer un eco y morir el último: en bucle no salta.
#   Repeat: Radial (corona) o Line (fila); cada píxel solo evalúa las copias cuyo círculo lo alcanza.

comp = me.parent()
VERSION = '1.0.0'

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

def rgba(pg, name, label, vals):
	p0 = getattr(comp.par, name + 'r', None)
	new = p0 is None
	ps = pg.appendRGBA(name, label=label) if new else list(p0.tuplet)
	if not new:
		ps[0].label = label
	for p, v in zip(ps, vals):
		p.default = v
		if new:
			p.val = v
	return ps[0]

def enable(name, expr):
	for sub in getattr(comp.par, name).tuplet:
		sub.enableExpr = expr

# ---------------------------------------------------------------------------
# 1. Parámetros
# ---------------------------------------------------------------------------
pg = page('Echo')
num(pg, 'i', 'Echoes', 'Echoes', 0, 0, 16, (True, True))
menu(pg, 'Echomode', 'Mode', ['offset', 'scale'], ['Offset (distance)', 'Scale (copies)'], 'offset')
menu(pg, 'Echodir', 'Direction', ['outside', 'inside', 'both'], ['Outside', 'Inside', 'Both'], 'outside')
num(pg, 'f', 'Echospacing', 'Spacing', 0.14, 0.01, 0.5, (True, False))
num(pg, 'f', 'Echophase', 'Phase', 0.0, 0.0, 1.0)
num(pg, 'f', 'Echowidth', 'Width (px)', 3.0, 0.0, 40.0, (True, False))
num(pg, 'f', 'Echowidthend', 'Width End', 1.0, 0.0, 3.0, (True, False))
num(pg, 'f', 'Echofade', 'Fade', 0.7, 0.0, 1.0, (True, True))
rgba(pg, 'Echocolor', 'Color', (0.96, 0.96, 0.94, 1.0))
rgba(pg, 'Echocolorend', 'Color End', (0.83, 1.0, 0.18, 1.0))
num(pg, 'f', 'Echotwist', 'Twist (deg / echo)', 0.0, -45.0, 45.0)
for n_ in ('Echomode', 'Echodir', 'Echospacing', 'Echophase', 'Echowidth', 'Echowidthend', 'Echofade', 'Echocolor',
		   'Echocolorend'):
	enable(n_ + ('r' if n_ in ('Echocolor', 'Echocolorend') else ''), "me.par.Echoes > 0")
enable('Echotwist', "me.par.Echoes > 0 and me.par.Echomode.eval() == 'scale'")

pg = page('Repeat')
menu(pg, 'Repeat', 'Repeat', ['none', 'radial', 'line'], ['None', 'Radial', 'Line'], 'none')
num(pg, 'i', 'Copies', 'Copies', 6, 1, 32, (True, True))
num(pg, 'f', 'Radius', 'Radius', 0.6, 0.0, 1.5)
num(pg, 'f', 'Linespacing', 'Spacing', 0.4, 0.0, 1.5)
num(pg, 'f', 'Repeatangle', 'Angle (deg)', 0.0, -180.0, 180.0)
num(pg, 'f', 'Repeatspan', 'Span (deg)', 360.0, 0.0, 360.0, (True, True))
toggle(pg, 'Orient', 'Orient To Center', True)
num(pg, 'f', 'Copyrotate', 'Copy Rotate (deg)', 0.0, -180.0, 180.0)
num(pg, 'f', 'Copyscale', 'Copy Scale End', 1.0, 0.0, 2.0, (True, False))
num(pg, 'f', 'Copyfade', 'Copy Fade', 0.0, 0.0, 1.0, (True, True))
num(pg, 'f', 'Repeatphase', 'Phase', 0.0, 0.0, 1.0)
for n_ in ('Copies', 'Repeatangle', 'Copyrotate', 'Copyscale', 'Copyfade', 'Repeatphase'):
	enable(n_, "me.par.Repeat.eval() != 'none'")
for n_ in ('Radius', 'Repeatspan', 'Orient'):
	enable(n_, "me.par.Repeat.eval() == 'radial'")
enable('Linespacing', "me.par.Repeat.eval() == 'line'")

try:
	order = ['Shape', 'Fill', 'Stroke', 'Echo', 'Repeat', 'Motion', 'Tempo', 'Audio', 'Modulate', 'Output', 'About']
	comp.sortCustomPages(*[n for n in order if n in [x.name for x in comp.customPages]])
except Exception as e:
	print('build2: AVISO, no pude ordenar páginas:', e)
print('build2: parámetros OK')

# ---------------------------------------------------------------------------
# 2. Shader: desde Cov() hasta el final
# ---------------------------------------------------------------------------
TAIL = '''float Cov(float dpx, float soft) { return clamp(0.5 - dpx / soft, 0.0, 1.0); }

uniform vec4 uE;    // Echoes, Mode (0 offset, 1 scale), Direction (0 out, 1 in, 2 both), Spacing (unidades locales)
uniform vec4 uE2;   // Phase, Fade, Width (px), Twist (rad por eco)
uniform vec4 uE3;   // Width End, -, -, -
uniform vec4 uEc;
uniform vec4 uEc2;
uniform vec4 uP;    // Repeat (0 none, 1 radial, 2 line), Copies, Radius o Spacing, Angle (rad)
uniform vec4 uP2;   // Span (rad), Orient, Copy Rotate (rad), Copy Scale End
uniform vec4 uP3;   // Copy Fade, Phase, -, -

// figura (o mezcla de dos) en el punto p
void Eval(vec2 p, float cap, out float sdF, out float sdS, out float s, out float len) {
	vec4 info = G(0, 4);
	Shape(0, p, cap, sdF, sdS, s, len);
	if (info.x > 0.0) {
		float sdF2, sdS2, s2, len2;
		Shape(2, p, cap, sdF2, sdS2, s2, len2);
		sdF = mix(sdF, sdF2, info.x);
		sdS = mix(sdS, sdS2, info.x);
		if (info.x > 0.5) { s = s2; len = len2; }
	}
}

// dash: distancia en px al borde del guion más cercano
float Dash(float s, float len, float unit, float soft) {
	if (uD.x < 0.5 || uD.z >= 1.0) return 1.0;
	if (uD.z <= 0.0) return 0.0;
	float f = fract(s * uD.y - uD.w + uD.z * 0.5);     // s = 0 cae en el centro de un guion (puntas abiertas enteras)
	float e = f < uD.z ? min(f, uD.z - f) : -min(f - uD.z, 1.0 - f);
	return clamp(e * len * unit / uD.y / soft + 0.5, 0.0, 1.0);
}

vec4 Over(vec4 top, vec4 bot) { return top + bot * (1.0 - top.a); }

// eco en la posición u (en pasos de Spacing desde el contorno): color, ancho y alfa
void EchoStyle(float u, float n, out vec4 ec, out float wpx) {
	float t = clamp((u - 1.0) / max(n - 1.0, 1.0), 0.0, 1.0);
	float a = 1.0 - uE2.y * clamp((u - 1.0) / max(n, 1.0), 0.0, 1.0);
	if (uE2.x > 0.0) a *= clamp(min(u, n + 1.0 - u), 0.0, 1.0);   // con Phase nace junto al contorno y muere al final
	ec = mix(uEc, uEc2, t);
	ec.a *= a;
	wpx = uE2.z * mix(1.0, uE3.x, t);
}

// una copia completa (relleno, ecos, trazo) en sus coordenadas locales; premultiplicado
vec4 Draw(vec2 p, float unit, float fade, float soft) {
	vec4 info = G(0, 4);
	float n = floor(uE.x + 0.5), sp = max(uE.w, 1e-3), ph = fract(uE2.x);
	bool echo = n > 0.5 && uE2.z > 0.0;
	bool scaled = uE.y > 0.5;
	int dir = int(uE.z + 0.5);
	float margin = (max(uS.y, uE2.z * max(uE3.x, 1.0)) + soft + 2.0) / max(unit, 1e-3);
	float grow = (echo && !scaled && dir != 1) ? (n + 1.0) * sp : 0.0;    // ecos Offset hacia fuera
	vec4 col = vec4(0.0);
	float r = length(p);
	if (r <= info.y + margin + grow) {
		float sdF, sdS, s, len;
		bool exact = info.x > 0.0 || (uR.w > 1.5 && uR.w < 2.5 && uG.x > 2.5);
		float cap = exact ? 1e5 : margin + ((echo && !scaled) ? (n + 1.0) * sp : 0.0);
		Eval(p, cap, sdF, sdS, s, len);
		float dash = Dash(s, len, unit, soft);
		bool isOpen = G(0, 0).z > 0.5;
		if (uR.w > 0.5) {
			vec4 fill = uC1;
			if (uR.w > 2.5) {
				fill = texture(sTD2DInputs[1], vUV.st);
			} else {
				if (uR.w > 1.5) {
					int type = int(uG.x + 0.5);
					float t;
					if (type == 0) t = dot(p, vec2(cos(uG.y), sin(uG.y))) * 0.5 + 0.5;
					else if (type == 1) t = length(p);
					else if (type == 2) t = fract((atan(p.y, p.x) - uG.y) / 6.2831853);
					else t = max(-sdF, 0.0) * 2.0;
					t = t * uG.z + uG.w;
					if (uTr.w > 0.5) t = 1.0 - abs(fract(t * 0.5) * 2.0 - 1.0);
					else if (t < 0.0 || t > 1.0) t = fract(t);
					fill = mix(uC1, uC2, t);
				}
				fill = vec4(fill.rgb * fill.a, fill.a);
			}
			float cov = Cov(sdF * unit, soft) * uS.w * fade;
			if (isOpen) cov *= dash;
			col = fill * cov;
		}
		if (echo && !scaled) {
			// solo los ecos cercanos al píxel: x = su distancia al contorno en pasos
			float d = sdS / sp;
			float x = dir == 0 ? d : (dir == 1 ? -d : abs(d));
			float k0 = floor(x - ph);
			for (int j = 3; j >= -2; j--) {          // de fuera a dentro
				float k = k0 + float(j);
				if (k < (ph > 0.0 ? 0.0 : 1.0) || k > n) continue;
				float u = k + ph;
				vec4 ec; float wpx;
				EchoStyle(u, n, ec, wpx);
				float cov = clamp((wpx * 0.5 - abs(x - u) * sp * unit) / soft + 0.5, 0.0, 1.0) * dash * fade;
				float a = ec.a * cov * min(wpx, 1.0);
				col = Over(vec4(ec.rgb * a, a), col);
			}
		}
		if (uS.x > 0.5 && uS.y > 0.0 && !(echo && scaled)) {
			float hwp = uS.y * 0.5;
			float off = uS.z < 0.5 ? 0.0 : (uS.z < 1.5 ? -hwp : hwp);
			float a = uSc.a * clamp((hwp - abs(sdS * unit - off)) / soft + 0.5, 0.0, 1.0) * dash * fade;
			col = Over(vec4(uSc.rgb * a, a), col);
		}
	}
	if (echo && scaled) {
		int first = ph > 0.0 ? 0 : 1;
		for (int k = int(n); k >= first; k--) {
			float u = float(k) + ph;
			vec4 ec; float wpx;
			EchoStyle(u, n, ec, wpx);
			if (ec.a <= 0.0 || wpx <= 0.0) continue;
			float ang = uE2.w * u;
			float cs = cos(ang), sn = sin(ang);
			vec2 q = vec2(cs * p.x + sn * p.y, -sn * p.x + cs * p.y);
			float m = (wpx + soft + 2.0) / max(unit, 1e-3);
			for (int side = 0; side < 2; side++) {
				if ((side == 0 && dir == 1) || (side == 1 && dir == 0)) continue;
				float sc = side == 0 ? 1.0 + u * sp : 1.0 - u * sp;
				if (sc <= 0.02 || r > (info.y * sc + m)) continue;
				float sdF, sdS, s, len;
				Eval(q / sc, (info.x > 0.0) ? 1e5 : m / sc, sdF, sdS, s, len);
				float cov = clamp((wpx * 0.5 - abs(sdS) * sc * unit) / soft + 0.5, 0.0, 1.0)
					* Dash(s, len, unit * sc, soft) * fade;
				float a = ec.a * cov * min(wpx, 1.0);
				col = Over(vec4(ec.rgb * a, a), col);
			}
		}
		// el trazo, encima de sus copias
		if (uS.x > 0.5 && uS.y > 0.0 && r <= info.y + margin) {
			float sdF, sdS, s, len;
			Eval(p, info.x > 0.0 ? 1e5 : margin, sdF, sdS, s, len);
			float hwp = uS.y * 0.5;
			float off = uS.z < 0.5 ? 0.0 : (uS.z < 1.5 ? -hwp : hwp);
			float a = uSc.a * clamp((hwp - abs(sdS * unit - off)) / soft + 0.5, 0.0, 1.0)
				* Dash(s, len, unit, soft) * fade;
			col = Over(vec4(uSc.rgb * a, a), col);
		}
	}
	return col;
}

void main() {
	float H = uR.x, soft = max(uR.y, 1.0);
	vec2 screen = (vUV.st * 2.0 - 1.0) * vec2(uR.z, 1.0) - vec2(uT.z * uR.z, uT.w);
	int mode = int(uP.x + 0.5);
	int count = mode == 0 ? 1 : int(uP.y + 0.5);
	float ph = fract(uP3.y);
	vec4 col = vec4(0.0);
	// en fila o corona abierta, Phase mete una copia por un extremo y saca la del otro: el bucle no salta
	bool open_ = (mode == 2 || (mode == 1 && uP2.x < 6.2831)) && ph > 0.0;
	for (int i = open_ ? -1 : 0; i < count; i++) {
		float fi = float(i) + (mode == 0 ? 0.0 : ph);
		float t = count > 1 ? clamp(fi / float(count - 1), 0.0, 1.0) : 0.0;
		float size = uT.x, rot = uT.y, alpha = 1.0;
		vec2 c = vec2(0.0);
		if (mode > 0) {
			size *= mix(1.0, uP2.w, t);
			rot += uP2.z * fi;
			alpha = 1.0 - uP3.x * t;
			if (open_) alpha *= clamp(min(fi + 1.0, float(count) - fi), 0.0, 1.0);
			if (mode == 1) {
				bool full = uP2.x >= 6.2831;
				float step_ = uP2.x / float(max(full ? count : count - 1, 1));
				float a = 1.5707963 + uP.w - step_ * fi;            // la primera arriba, en el sentido del reloj
				c = vec2(cos(a), sin(a)) * uP.z;
				if (uP2.y > 0.5) rot += a - 1.5707963;
			} else {
				c = vec2(cos(uP.w), sin(uP.w)) * uP.z * (fi - float(count - 1) * 0.5);
			}
		}
		float sz = max(size, 1e-4);
		float unit = sz * H * 0.5;                              // px de salida por unidad local
		float fade = clamp(size * H * 0.5, 0.0, 1.0) * alpha;
		if (fade <= 0.0) continue;
		vec2 d = screen - c;
		float cs = cos(rot), sn = sin(rot);
		vec2 p = vec2(cs * d.x + sn * d.y, -sn * d.x + cs * d.y) / sz;
		vec4 one = Draw(p, unit, fade, soft);
		col = Over(one, col);                                   // cada copia tapa a la anterior
	}
	vec3 rgb = col.rgb + uBg.rgb * uBg.a * (1.0 - col.a);
	float a = col.a + uBg.a * (1.0 - col.a);
	fragColor = TDOutputSwizzle(vec4(rgb, a));
}
'''

sh = comp.op('shape_shader')
MARK = 'float Cov(float dpx, float soft)'
if sh is None or MARK not in sh.text:
	raise Exception('build2: ejecuta antes build1')
sh.text = sh.text.split(MARK)[0] + TAIL

P = 'parent().par.'
rad = lambda n_: 'math.radians(' + P + n_ + ')'
idx = lambda par, names_: '{}.index({}{}.eval())'.format(names_, P, par)
UNIS = [
	('uE', (P + 'Echoes', idx('Echomode', ['offset', 'scale']), idx('Echodir', ['outside', 'inside', 'both']),
			P + 'Echospacing')),
	('uE2', (P + 'Echophase', P + 'Echofade', P + 'Echowidth', rad('Echotwist'))),
	('uE3', (P + 'Echowidthend',)),
	('uEc', (P + 'Echocolorr', P + 'Echocolorg', P + 'Echocolorb', P + 'Echocolora')),
	('uEc2', (P + 'Echocolorendr', P + 'Echocolorendg', P + 'Echocolorendb', P + 'Echocolorenda')),
	('uP', (idx('Repeat', ['none', 'radial', 'line']), P + 'Copies',
			P + "Radius if " + P + "Repeat.eval() == 'radial' else " + P + 'Linespacing', rad('Repeatangle'))),
	('uP2', (rad('Repeatspan'), 'int(' + P + 'Orient)', rad('Copyrotate'), P + 'Copyscale')),
	('uP3', (P + 'Copyfade', P + 'Repeatphase')),
]
g = comp.op('shape_glsl')
base = 10   # uniforms de build1
g.seq.vec.numBlocks = base + len(UNIS)
for k, (uname, exprs) in enumerate(UNIS):
	n = base + k
	getattr(g.par, 'vec%dname' % n).val = uname
	for j, cn in enumerate('xyzw'):
		par = getattr(g.par, 'vec%dvalue%s' % (n, cn))
		if j < len(exprs):
			par.expr = exprs[j]
			par.mode = ParMode.EXPRESSION
		else:
			par.mode = ParMode.CONSTANT
			par.val = 0
print('build2: hecho')
