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
