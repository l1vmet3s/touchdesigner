// bulb_mat (pixel): casquillo + cuerpo de cristal por SDF (en unidades de bombilla, el cable en el origen y +y hacia
// fuera), núcleo caliente, brillo de cristal y glow redondo; premultiplicado.
uniform vec4 uGlow;         // x = Glow Amount, y = Core White, z = Glass, w = Off Level
uniform vec4 uSock;         // rgb = color del casquillo, a = casquillo (0 / 1)
in vec2 vD;
flat in vec2 vAxis;
flat in vec4 vInfo;
flat in vec3 vCol;
out vec4 oFragColor;
float sdRoundedCone(vec2 p, float r1, float r2, float h) {
	p.x = abs(p.x);
	float b = (r1 - r2) / h;
	float a = sqrt(1.0 - b * b);
	float k = dot(p, vec2(-b, a));
	if (k < 0.0) return length(p) - r1;
	if (k > a * h) return length(p - vec2(0.0, h)) - r2;
	return dot(p, vec2(a, b)) - r1;
}
float sdStar(vec2 p) {
	const vec2 k1 = vec2(0.809016994, -0.587785252);
	const vec2 k2 = vec2(-k1.x, k1.y);
	float r = 1.0, rf = 0.45;
	p.x = abs(p.x);
	p -= 2.0 * max(dot(k1, p), 0.0) * k1;
	p -= 2.0 * max(dot(k2, p), 0.0) * k2;
	p.x = abs(p.x);
	p.y -= r;
	vec2 ba = rf * vec2(-k1.y, k1.x) - vec2(0, 1);
	float h = clamp(dot(p, ba) / dot(ba, ba), 0.0, r);
	return length(p - ba * h) * sign(p.y * ba.x - p.x * ba.y);
}
float sdBox(vec2 p, vec2 b) { vec2 q = abs(p) - b; return length(max(q, 0.0)) + min(max(q.x, q.y), 0.0); }
float body(vec2 p, int sh) {
	if (sh == 0) return length(p - vec2(0.0, 0.80)) - 0.5;
	if (sh == 1) return length(p - vec2(0.0, 0.62)) - 0.32;
	if (sh == 2) return sdRoundedCone(p - vec2(0.0, 0.55), 0.30, 0.05, 0.95);
	if (sh == 3) return sdRoundedCone(p - vec2(0.0, 0.45), 0.10, 0.42, 0.65);
	if (sh == 4) return sdRoundedCone(p - vec2(0.0, 0.60), 0.38, 0.14, 0.80);
	if (sh == 5) return sdStar((p - vec2(0.0, 0.85)) / 0.7) * 0.7;
	if (sh == 6) return sdBox(p - vec2(0.0, 0.70), vec2(0.36)) - 0.06;
	return (abs(p.x) + abs(p.y - 0.80) - 0.55) * 0.7071;
}
void main() {
	TDCheckDiscard();
	float S = vInfo.x;
	vec2 pl = vec2(dot(vD, vec2(-vAxis.y, vAxis.x)), dot(vD, vAxis)) / S;
	int sh = int(vInfo.y + 0.5);
	float lvl = vInfo.z;
	float on = clamp(lvl, 0.0, 1.0);
	// cuerpo
	float d = body(pl, sh);
	float cov = clamp(0.5 - d * S, 0.0, 1.0);
	float depth = clamp(-d / 0.30, 0.0, 1.0);
	vec3 glass = vCol * mix(uGlow.w, 1.0, on);
	vec3 bc = glass * (0.55 + 0.45 * depth);
	bc += vec3(1.0) * uGlow.y * lvl * pow(depth, 2.5);
	vec2 hl = (pl - vec2(-0.14, 1.0)) / vec2(0.10, 0.17);
	bc += vec3(1.0) * uGlow.z * 0.55 * smoothstep(1.0, 0.2, length(hl)) * (0.4 + 0.6 * on);
	vec4 bodyP = vec4(bc * cov, cov);
	// casquillo
	float ds = sdBox(pl - vec2(0.0, 0.15), vec2(0.20, 0.15));
	float covS = clamp(0.5 - ds * S, 0.0, 1.0) * uSock.a;
	vec4 sockP = vec4(uSock.rgb * covS, covS);
	vec4 col = bodyP + sockP * (1.0 - bodyP.a);
	// glow
	float Rg = max(vInfo.w, 1.0);
	float r = length(pl - vec2(0.0, 0.80)) * S;
	float gl = exp(-3.5 * (r / Rg) * (r / Rg)) * (1.0 - smoothstep(0.7, 1.0, r / Rg)) * uGlow.x * lvl;
	vec3 gc = mix(vCol, vec3(1.0), 0.25) * gl;
	vec4 glowP = vec4(gc, max(max(gc.r, gc.g), gc.b) * 0.7);
	vec4 outc = col + glowP * (1.0 - col.a);
	if (outc.a < 0.002) discard;
	oFragColor = TDOutputSwizzle(outc);
}
