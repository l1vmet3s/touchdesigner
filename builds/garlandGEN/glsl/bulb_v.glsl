// bulb_mat (vertex): una instancia = una bombilla. Lee su posición, normal, posición en el circuito y azar de dos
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
uniform vec4 uReal;       // x = inclinación al azar (rad), y = acabado (0 clear, 1 frosted, 2 led)
uniform vec4 uOr;         // x = origen, y = sentido (0 adelante, 1 atrás, 2 ambos), z = nº de puntos, w = posición 0..1
uniform vec4 uOr2;        // x = origen nuevo en cada ciclo, y = final de Draw On (0 reset, 1 erase, 2 rewind), z = tamaño de grupo,
                          // w = agrupar por (0 cable, 1 zona, 2 tramo)
uniform vec4 uBox;        // caja que ocupan las bombillas (0..1): x0, y0, x1, y1
uniform vec4 uSp;         // x = separación entre bombillas (px)
out vec2 vD;                // px desde el punto del cable (y hacia abajo)
flat out vec2 vAxis;        // hacia dónde apunta la bombilla (desde el cable)
flat out vec4 vInfo;        // x = tamaño px, y = forma, z = nivel × brillo, w = nivel 0..1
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
vec2 bulbPos(int j) { return texelFetch(sA, ivec2(j & 1023, j >> 10), 0).xy * uRes.xy; }
// orden de llegada 0..1 de una bombilla según el origen elegido (Draw On, Wave, Breathe, Comet y el golpe Burst)
float field(int i, float u, float us, float srnd, vec2 pos, int cid, uint cyc) {
	int o = int(uOr.x + 0.5), way = int(uOr.y + 0.5);
	float n = max(uOr.z, 1.0);
	bool shuf = cyc > 0u;
	vec2 b0 = uBox.xy * uRes.xy, b1 = uBox.zw * uRes.xy;
	vec2 sz = max(b1 - b0, vec2(1.0));
	vec2 q = clamp((pos - b0) / sz, 0.0, 1.0);
	float f;
	if (o <= 1) {                                            // a lo largo del cable / de cada tramo
		float s = o == 0 ? u : us;
		float off = uOr.w;
		if (shuf) off += rk(hashu(cyc + (o == 1 ? uint(srnd * 65535.0) * 7u : 0u)), 1u);
		if (off != 0.0 || n > 1.0) s = fract((s - off) * n);
		f = way == 1 ? 1.0 - s : (way == 2 ? 1.0 - abs(2.0 * s - 1.0) : s);
		return f;
	}
	if (o == 2) f = q.x;
	else if (o == 3) f = 1.0 - q.x;
	else if (o == 4) f = q.y;
	else if (o == 5) f = 1.0 - q.y;
	else if (o == 6 || o == 7) {                             // desde el centro / hacia el centro
		vec2 c = (b0 + b1) * 0.5;
		if (shuf) c = bulbPos(int(hashu(cyc * 31u + 5u) % uint(max(uRes.z, 1.0))));
		vec2 far = max(c - b0, b1 - c);
		f = length(pos - c) / max(length(far), 1.0);
		if (o == 7) f = 1.0 - f;
	}
	else if (o == 8) {                                       // manchas: crecen desde bombillas al azar
		float d = 1e9;
		for (int k = 0; k < int(n); k++) {
			int j = int(hashu(cyc * 131u + uint(k) * 7919u + uint(uL3.z) + 3u) % uint(max(uRes.z, 1.0)));
			d = min(d, length(pos - bulbPos(j)));
		}
		f = d / (length(sz) * 0.6 / sqrt(n));
	}
	else f = rk(hashu(uint(cid) * 2246822519u + cyc * 3266489917u + 17u), 2u);      // una a una, al azar
	f = clamp(f, 0.0, 1.0) * 0.999;
	return way == 1 ? 0.999 - f : f;
}
float front(float p, float f, float w) { p = p * (1.0 + w); return 1.0 - smoothstep(p - w, p, f); }
// nivel 0..1 de la bombilla i (u = posición en el circuito, h = azar propio)
float level(int i, float u, float h, float us, float srnd, vec2 pos, int cid) {
	int mode = int(uAn1.x + 0.5);
	float t = uAn1.y;
	float spread = uAn1.z, duty = uAn1.w;
	float soft = uAn2.x * 0.5;
	float G = max(uAn4.y, 1.0);
	int ha = int(uAn3.x + 0.5);
	float cnt = uAn3.y;
	if (ha == 2) t += cnt * (mode == 4 ? 1.0 / G : 0.125);
	// las bombillas de un mismo grupo comparten azar
	if (uOr2.z > 1.5 || uOr2.w > 1.5) h = rk(hashu(uint(cid) * 374761393u + 29u), 5u);
	uint cyc = (mode == 7 && uOr2.x > 0.5) ? uint(int(floor(t)) + 100000) : 0u;
	float f = field(i, u, us, srnd, pos, cid, cyc);
	float raw = 1.0;
	if (mode == 1) raw = pulse(fract(t + h), duty, soft);
	else if (mode == 2) raw = pulse(fract(t), duty, soft);
	else if (mode == 3) raw = pulse(fract(t + 0.5 * float(cid & 1)), duty, soft);
	else if (mode == 4) raw = pulse(fract(float(cid) / G - t), duty, soft);
	else if (mode == 5) raw = pulse(fract(f * spread - t), duty, soft);
	else if (mode == 6) {
		float c = floor(t + h), x = fract(t + h);
		uint hh = hashu(uint(cid) * 1000003u + uint(max(c, 0.0)) * 7919u + 11u);
		raw = rk(hh, 0u) < duty ? smoothstep(0.0, 0.03, x) * exp(-x * 6.0 / (0.15 + soft * 2.0)) : 0.0;
	}
	else if (mode == 7) {                                    // Draw On
		float w = soft * 0.6 + 0.002;
		int end = int(uOr2.y + 0.5);
		float x = fract(t), d = max(duty, 0.02);
		if (end == 0) raw = front(min(x / d, 1.0), f, w);
		else {
			d = min(d, 0.5);                                 // encender y apagar caben en un ciclo
			float on = min(x / d, 1.0), off = clamp((x - (1.0 - d)) / d, 0.0, 1.0);
			raw = end == 1 ? front(on, f, w) * (1.0 - front(off, f, w)) : front(on * (1.0 - off), f, w);
		}
	}
	else if (mode == 8) raw = 0.5 + 0.5 * cos(6.2831853 * (t + f * spread));
	else if (mode == 9) {                                    // Comet: cabeza brillante y cola de largo On Time
		float d = fract(t - f);
		raw = pow(max(1.0 - d / max(duty, 0.02), 0.0), 2.0);
	}
	float L = mix(uAn2.y, 1.0, raw);
	if (uAn2.z > 0.0)
		L *= 1.0 - uAn2.z * 0.5 * (1.0 + sin(uAn2.w * 23.0 + h * 44.0)) * (0.6 + 0.4 * sin(uAn2.w * 7.3 + h * 91.0));
	if (ha > 0 && cnt > 0.5) {
		float since = uAn2.w - uAn3.z;
		if (since >= 0.0) {
			float env = exp(-since / max(uAn3.w, 0.02));
			if (ha == 1) L = mix(L, 1.0, env);
			else if (ha == 3) { if (rk(hashu(uint(cid) * 2654435761u + uint(cnt) * 40503u), 0u) < uAn4.x) L = max(L, env); }
			else if (ha == 4) {
				float head = since * 1.5;
				L = max(L, exp(-abs(f - head) * 18.0) * (1.0 - clamp(since * 0.7, 0.0, 1.0)));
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
	float tl = (rk(hb, 6u) * 2.0 - 1.0) * uReal.x;      // cada bombilla queda un poco torcida
	axis = mat2(cos(tl), sin(tl), -sin(tl), cos(tl)) * axis;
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
	float H = S * 2.0 + 2.0;
	vec3 P = TDPos();
	vec2 d = vec2(P.x, P.y) * 2.0 * H;
	vec2 pos = A.xy * uRes.xy + d;
	vD = d; vAxis = axis;
	vec4 C = texelFetch(sB, ivec2(ci.x, ci.y + 12), 0);   // u dentro del tramo, azar del tramo
	vec2 home = A.xy * uRes.xy;
	int K = max(int(uOr2.z + 0.5), 1), by = int(uOr2.w + 0.5);
	int cid = i / K;
	if (by == 1) {                                        // zona: las que están cerca, aunque el cable pase dos veces
		ivec2 cell = ivec2(floor(home / max(uSp.x * sqrt(float(K)), 1.0)));
		cid = K > 1 ? int(hashu(uint(cell.x) * 92821u + uint(cell.y) * 68917u) >> 1) : i;
	} else if (by == 2) cid = int(B.y + 0.5);             // tramo entero
	float lv = level(i, B.x, rk(hb, 5u), C.x, C.y, home, cid);
	vInfo = vec4(S, sh, lv * uL3.y * (0.88 + 0.24 * rk(hb, 7u)), lv);   // ninguna luce exactamente igual
	vCol = col;
	gl_Position = vec4(pos.x / uRes.x * 2.0 - 1.0, 1.0 - pos.y / uRes.y * 2.0, 0.0, 1.0);
}
