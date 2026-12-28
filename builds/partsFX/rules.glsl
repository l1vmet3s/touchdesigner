// 0 foto · 1 datos (una fila por regla) · 2-4 zonas (máscara suave, distancia; dos reglas por textura) · 5-7 símbolos
out vec4 fragColor;
#define T(x, r) texelFetch(sTD2DInputs[1], ivec2(x, r), 0)
const float PI = 3.14159265;

uvec3 pcg(uvec3 v) {
	v = v * 1664525u + 1013904223u;
	v.x += v.y * v.z; v.y += v.z * v.x; v.z += v.x * v.y;
	v ^= v >> 16u;
	v.x += v.y * v.z; v.y += v.z * v.x; v.z += v.x * v.y;
	return v;
}
vec3 rnd(ivec2 c, float seed, uint k) { return vec3(pcg(uvec3(c + 40000, uint(int(seed) + 20000) * 8u + k)) >> 8u) / 16777216.; }

vec2 zone(int r, vec2 uv) {
	vec4 z = r < 2 ? textureLod(sTD2DInputs[2], uv, 0.) : r < 4 ? textureLod(sTD2DInputs[3], uv, 0.) : textureLod(sTD2DInputs[4], uv, 0.);
	return (r & 1) == 0 ? z.xy : z.zw;
}

// Zona con Grow y Feather. Sin ellos, la máscara suave tal cual (conserva los pelos sueltos)
float cover(vec2 z, float grow, float feather, float px) {
	float d = z.y + grow;
	float hard = clamp(d / px + .5, 0., 1.);
	float m = grow > 0. ? max(z.x, hard) : grow < 0. ? min(z.x, hard) : z.x;
	float w = max(feather, px);
	return mix(m, smoothstep(-.5 * w, .5 * w, d), clamp(feather / (4. * px), 0., 1.));
}

// Símbolo i en su cuadrado (q de -0,5 a 0,5), sin deformarlo; sz = lado en px. 3 = triángulo propio
vec4 symbol(int i, vec2 q, float sz) {
	if (i > 2) {
		vec2 t = vec2(abs(q.x), q.y + .433);                       // equilátero de lado 1
		float d = max(-t.y, dot(t - vec2(.5, 0.), vec2(.8660254, .5)));
		return vec4(clamp(.5 - d * sz, 0., 1.));
	}
	vec4 b = T(i, 6);
	vec2 res = i == 0 ? vec2(textureSize(sTD2DInputs[5], 0)) : i == 1 ? vec2(textureSize(sTD2DInputs[6], 0)) : vec2(textureSize(sTD2DInputs[7], 0));
	vec2 s = (b.zw - b.xy) * res;
	float big = max(s.x, s.y);
	q *= big / s;
	vec2 e = (.5 - abs(q)) * s / big * sz + .5;
	float in_ = clamp(min(e.x, e.y), 0., 1.);
	if (in_ <= 0.) return vec4(0.);
	vec2 uv = mix(b.xy, b.zw, q + .5);
	float lod = max(0., log2(big / max(sz, 1.)));
	vec4 c = i == 0 ? textureLod(sTD2DInputs[5], uv, lod) : i == 1 ? textureLod(sTD2DInputs[6], uv, lod) : textureLod(sTD2DInputs[7], uv, lod);
	return c * in_;
}

// Qué símbolo toca: el pedido; si no está conectado, el primero que haya; sin ninguno, el triángulo
int pick(int want, float h) {
	vec4 have = T(3, 6), list = T(4, 6);
	int n = int(have.w + .5);
	if (n == 0) return 3;
	if (want < 3 && have[want] > .5) return want;
	return int(list[want < 3 ? 0 : min(int(h * float(n)), n - 1)] + .5);
}

vec4 paint(vec4 c, int mode, vec3 tint, vec2 at, vec2 res, float sz) {
	if (mode == 1) return vec4(tint * c.a, c.a);
	if (mode == 2) {
		vec4 f = textureLod(sTD2DInputs[0], clamp(at / res, 0., 1.), max(0., log2(sz) - 1.));
		return vec4(f.rgb / max(f.a, 1e-3) * c.a, c.a);
	}
	return c;
}

vec2 turn(vec2 v, float a) { float c = cos(a), s = sin(a); return vec2(c * v.x + s * v.y, c * v.y - s * v.x); }

void main() {
	vec2 res = vec2(textureSize(sTD2DInputs[0], 0));
	vec2 p = vUV.st * res;
	float side = min(res.x, res.y), px = 1. / side;
	vec4 acc = textureLod(sTD2DInputs[0], vUV.st, 0.);
	float touched = 0.;
	for (int r = 0; r < 6; r++) {
		vec4 a = T(0, r);
		int act = int(a.x + .5);
		if (act == 0) continue;
		vec4 col = T(3, r), g = T(5, r), t1 = T(1, r), t2 = T(2, r);
		float op = col.a;
		int want = int(a.y + .5), mode = int(a.w + .5);
		if (act == 2) {                                              // Stamp
			for (int k = 0; k < int(g.z + .5); k++) {
				vec4 s = T(8 + 2 * k, r);
				float sz = max(s.z, s.w) * g.w * side;
				vec2 at = s.xy * res, d = p - at;
				if (dot(d, d) > sz * sz) continue;
				vec3 h = rnd(ivec2(k, 0), t2.w, 0u);
				vec4 c = symbol(pick(want, h.x), turn(d, T(9 + 2 * k, r).x + t1.z + (h.y * 2. - 1.) * t1.w) / sz, sz);
				c = paint(c, mode, col.rgb, at, res, sz) * op;
				acc = c + acc * (1. - c.a);
				touched = max(touched, c.a);
			}
			continue;
		}
		float m = cover(zone(r, vUV.st), g.x, g.y, px) * op;
		if (act == 3) { acc = vec4(col.rgb, 1.) * m + acc * (1. - m); touched = max(touched, m); continue; }
		if (act == 4) { acc *= 1. - m; touched = max(touched, m); continue; }
		vec4 back = T(4, r);                                         // Fill
		int bm = int(back.w + .5);
		if (bm == 1) acc = vec4(back.rgb, 1.) * m + acc * (1. - m);
		if (bm == 2) acc *= 1. - m;
		if (bm > 0) touched = max(touched, m);
		bool whole = a.z > .5;
		if (!whole && m <= 0.) continue;
		float size = max(t1.x * side, 1.), step_ = size * max(t1.y, .3);
		int N = clamp(int(ceil((.7072 * size + .5 * t2.y * step_) / step_ + .5 * t2.z - .01)), 1, 4);
		vec2 o = (p - .5 * res) / step_;
		int cy = int(floor(o.y));
		vec4 f = vec4(0.);
		for (int j = N; j >= -N; j--) {                              // de arriba abajo: cada fila tapa la anterior, como tejas
			int y = cy + j;
			float shift = t2.z > .5 && (y & 1) != 0 ? .5 : 0.;
			int cx = int(floor(o.x - shift));
			for (int i = -N; i <= N; i++) {
				ivec2 cell = ivec2(cx + i, y);
				vec3 h = rnd(cell, t2.w, 0u), h2 = rnd(cell, t2.w, 1u);
				vec2 at = (vec2(cell) + .5 + vec2(shift, 0.) + (h.xy - .5) * t2.y) * step_ + .5 * res;
				float sz = size * (1. - t2.x * h.z);
				vec2 d = p - at;
				if (sz < .5 || dot(d, d) > .52 * sz * sz) continue;
				if (whole && zone(r, clamp(at / res, 0., 1.)).y + g.x <= 0.) continue;
				vec4 c = symbol(pick(want, h2.y), turn(d, t1.z + (h2.x * 2. - 1.) * t1.w) / sz, sz);
				if (c.a <= 0.) continue;
				c = paint(c, mode, col.rgb, at, res, sz);
				f = c + f * (1. - c.a);
			}
		}
		f *= whole ? op : m;
		acc = f + acc * (1. - f.a);
		touched = max(touched, f.a);
	}
#ifdef MASK
	fragColor = TDOutputSwizzle(vec4(vec3(touched), 1.));
#else
	fragColor = TDOutputSwizzle(acc);
#endif
}
