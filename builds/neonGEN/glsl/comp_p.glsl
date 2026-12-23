// comp (GLSL Multi TOP): pared + halo + tubos. Entradas: 0 tubos (premultiplicado), 1 halo cercano, 2 halo amplio,
// 3 luz sobre la pared (muy desenfocada), 4 herrajes. Con Wall Off la salida es premultiplicada sobre transparente.
uniform vec4 uGlow;         // x = halo cercano, y = halo amplio, z = luz sobre la pared, w = luz ambiente
uniform vec4 uWall;         // x = tipo (0 off, 1 lisa, 2 ladrillo, 3 hormigón), y = tamaño del ladrillo (px a 720), z = relieve
uniform vec4 uWallCol;
uniform vec4 uRes;          // xy = resolución
out vec4 oFragColor;

float hash(vec2 p) { vec3 q = fract(vec3(p.xyx) * 0.1031); q += dot(q, q.yzx + 33.33); return fract((q.x + q.y) * q.z); }
float noise(vec2 p) {
	vec2 i = floor(p), f = fract(p);
	f = f * f * (3.0 - 2.0 * f);
	return mix(mix(hash(i), hash(i + vec2(1, 0)), f.x), mix(hash(i + vec2(0, 1)), hash(i + vec2(1, 1)), f.x), f.y);
}
float fbm(vec2 p) { return 0.5 * noise(p) + 0.3 * noise(p * 2.7) + 0.2 * noise(p * 7.1); }

// p en px a 720 de alto, y hacia arriba
vec3 wall(vec2 p) {
	int t = int(uWall.x + 0.5);
	vec3 c = uWallCol.rgb;
	float rel = uWall.z;
	if (t == 2) {
		vec2 b = vec2(uWall.y, uWall.y * 0.42);
		float row = floor(p.y / b.y);
		vec2 q = vec2(p.x / b.x + 0.5 * mod(row, 2.0), p.y / b.y);
		vec2 f = fract(q), id = floor(q);
		vec2 d = min(f, 1.0 - f) * b + (noise(p * 0.12) - 0.5) * 2.5 * rel;
		float brick = smoothstep(1.2, 2.8, min(d.x, d.y));
		float tone = 1.0 + (hash(id) - 0.5) * 0.7 * rel + (fbm(p * 0.08) - 0.5) * 0.9 * rel;
		float bevel = 1.0 + (smoothstep(5.0, 1.5, b.y * (1.0 - f.y)) - smoothstep(5.0, 1.5, b.y * f.y)) * 0.35 * rel;
		c *= mix(0.45 + (noise(p * 0.5) - 0.5) * 0.3 * rel, tone * bevel, brick);
	} else if (t == 3) {
		c *= 1.0 + ((fbm(p * 0.015) - 0.5) * 0.9 + (noise(p * 0.45) - 0.5) * 0.35) * rel;
	}
	return max(c, 0.0);
}

void main() {
	vec2 uv = vUV.st;
	vec4 tube = texture(sTD2DInputs[0], uv);
	vec3 near = texture(sTD2DInputs[1], uv).rgb * uGlow.x;
	vec3 wide = texture(sTD2DInputs[2], uv).rgb * uGlow.y;
	vec3 halo = 1.0 - exp(-(near + wide));
	vec4 hw = texture(sTD2DInputs[4], uv);                      // herrajes: bajo los tubos, iluminados por ellos
	vec3 lit = hw.rgb + hw.a * halo * 0.4;
	halo *= 1.0 - 0.65 * hw.a * (1.0 - tube.a);
	float dither = (hash(gl_FragCoord.xy) - 0.5) / 255.0;
	vec4 o;
	if (uWall.x < 0.5) {
		vec3 c = tube.rgb + lit * (1.0 - tube.a);
		c += halo * (1.0 - clamp(c, 0.0, 1.0));
		c = clamp(c + dither * step(0.002, c), 0.0, 1.0);
		o = vec4(c, clamp(max(max(tube.a, hw.a), max(c.r, max(c.g, c.b))), 0.0, 1.0));
	} else {
		vec2 p = uv * uRes.xy * 720.0 / uRes.y;
		vec3 spill = texture(sTD2DInputs[3], uv).rgb * uGlow.z;
		vec3 bg = wall(p) * (uGlow.w + 1.0 - exp(-spill));
		vec3 c = tube.rgb + (lit + bg * (1.0 - hw.a)) * (1.0 - tube.a);
		c += halo * (1.0 - clamp(c, 0.0, 1.0));          // el halo se suma también sobre el tubo, como con Wall Off
		o = vec4(clamp(c + dither, 0.0, 1.0), 1.0);
	}
	oFragColor = TDOutputSwizzle(o);
}
