// bulb_mat (pixel): una bombilla por SDF (unidades de bombilla; el cable en el origen y +y hacia fuera): vidrio con
// borde y reflejos, filamento (o mate / LED) y casquillo con rosca. Salida 0 = lo que se ve (premultiplicado),
// salida 1 = la luz que emite (HDR), de la que comp saca el halo y la luz sobre la pared.
uniform vec4 uGlow;         // x = Glow Amount (lo usa comp), y = Core White, z = Glass, w = Unlit Glass
uniform vec4 uSock;         // rgb = color del casquillo, a = casquillo (0 / 1)
uniform vec4 uReal;         // x = inclinación, y = acabado (0 clear, 1 frosted, 2 led)
in vec2 vD;
flat in vec2 vAxis;
flat in vec4 vInfo;
flat in vec3 vCol;
out vec4 oFragColor[TD_NUM_COLOR_BUFFERS];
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
float sdSeg(vec2 p, vec2 a, vec2 b) { vec2 pa = p - a, ba = b - a; return length(pa - ba * clamp(dot(pa, ba) / dot(ba, ba), 0.0, 1.0)); }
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
// centro de la luz dentro de cada forma (y) y medio ancho del filamento
vec2 heart(int sh) {
	const vec2 H[8] = vec2[8](vec2(0.82, 0.20), vec2(0.64, 0.13), vec2(0.78, 0.13), vec2(0.98, 0.18),
		vec2(0.82, 0.17), vec2(0.85, 0.17), vec2(0.72, 0.18), vec2(0.80, 0.18));
	return H[clamp(sh, 0, 7)];
}
void main() {
	TDCheckDiscard();
	float S = vInfo.x;
	vec2 perp = vec2(-vAxis.y, vAxis.x);
	vec2 pl = vec2(dot(vD, perp), dot(vD, vAxis)) / S;
	int sh = int(vInfo.y + 0.5);
	int fin = int(uReal.y + 0.5);
	float lvl = vInfo.z;
	float on = clamp(lvl, 0.0, 1.0);
	float hot = max(lvl - 1.0, 0.0);                      // Brightness por encima de 1
	float px = 1.0 / S;
	float detail = smoothstep(5.0, 13.0, S);              // filamento, rosca y facetas solo si caben
	vec3 col = vCol;
	vec2 hr = heart(sh);
	vec2 q = pl - vec2(0.0, hr.x);

	// ---- vidrio
	float d = body(pl, sh);
	float cov = clamp(0.5 - d * S, 0.0, 1.0);
	float rim = smoothstep(-0.20, 0.0, d);
	float facet = 1.0;
	if (sh == 4 || sh == 2) facet -= 0.22 * detail * pow(abs(sin(pl.x * (sh == 4 ? 13.0 : 17.0) / (1.0 + max(1.1 - pl.y, 0.0) * 0.6))), 3.0);
	float core = exp(-dot(q, q) / 0.050);
	vec3 offC, onC;
	float offA, onA;
	vec3 emit;
	if (fin == 1) {                                       // mate / cerámica: toda la superficie difunde
		offC = col * mix(0.10, 0.55, uGlow.w) * (1.0 - 0.35 * rim);
		offA = 1.0; onA = 1.0;
		onC = col * (1.0 - 0.28 * rim) + vec3(1.0) * uGlow.y * 0.45 * exp(-dot(q, q) / 0.09);
		emit = onC * 0.8;
	} else if (fin == 2) {                                // LED: resina con el chip abajo y una lente arriba
		vec2 c = pl - vec2(0.0, hr.x - 0.14);
		float chip = exp(-dot(c, c) / 0.018);
		offC = mix(vec3(0.20), col * 0.55, 0.6) * mix(0.25, 1.0, uGlow.w);
		offA = mix(0.40, 0.85, rim); onA = 0.97;
		onC = col * (0.62 + 0.38 * core + 0.18 * rim) + vec3(1.0) * uGlow.y * chip * 0.9;
		emit = col * (0.55 + 0.45 * core) + vec3(chip) * uGlow.y * 0.8;
	} else {                                              // clara: el vidrio deja ver el filamento
		offC = mix(vec3(0.22), col * 0.6, 0.7) * mix(0.15, 0.85, uGlow.w) * (0.6 + 0.6 * rim);
		offA = mix(0.30, 0.85, rim); onA = mix(0.88, 0.97, rim);
		onC = col * (0.62 + 0.30 * core - 0.12 * rim) + vec3(1.0, 0.92, 0.80) * uGlow.y * core * 0.45;
		emit = col * (0.55 + 0.35 * core);
	}
	float a = mix(offA, onA, on);
	vec3 bc = mix(offC, onC * min(lvl, 1.0), on) * facet * a;
	bc += onC * hot * 0.35 * a;
	vec3 em = emit * lvl * cov;

	// ---- filamento (bombilla clara): espiral entre dos hilos de soporte
	if (fin == 0) {
		float w = hr.y;
		float zig = abs(fract(q.x * 3.5 / w * 0.5) - 0.5) * 0.14 - 0.035;
		float coil = max(abs(q.y - zig) * 0.75, abs(q.x) - w);
		float legs = min(sdSeg(pl, vec2(-0.05, 0.36), vec2(-w, hr.x)), sdSeg(pl, vec2(0.05, 0.36), vec2(w, hr.x)));
		float fc = clamp(0.5 + max(0.024 * S, 0.55) - coil * S, 0.0, 1.0) * cov * detail;
		float fl = clamp(0.5 + max(0.010 * S, 0.35) - legs * S, 0.0, 1.0) * cov * detail;
		vec3 warm = mix(vec3(1.0, 0.34, 0.06), mix(col, vec3(1.0, 0.93, 0.78), 0.35 + 0.6 * uGlow.y), smoothstep(0.0, 0.8, vInfo.w));
		bc = mix(bc, vec3(0.05, 0.04, 0.035) * a, fl * (1.0 - 0.7 * on));
		bc = mix(bc, mix(vec3(0.06, 0.05, 0.045), warm * 1.25, smoothstep(0.02, 0.35, on)) * a, fc);
		em += warm * fc * lvl * 1.6;
	}

	// ---- reflejos: la luz de la habitación viene de arriba a la izquierda (en pantalla, no gira con la bombilla)
	vec2 e = vec2(max(px, 0.01), 0.0);
	vec2 grad = vec2(body(pl + e.xy, sh) - body(pl - e.xy, sh), body(pl + e.yx, sh) - body(pl - e.yx, sh));
	vec2 n = normalize(perp * grad.x + vAxis * grad.y + 1e-5);
	float facing = dot(n, normalize(vec2(-0.6, -0.8)));
	float band = smoothstep(0.015, 0.05, -d) * (1.0 - smoothstep(0.07, 0.15, -d));
	float spec = band * (pow(max(facing, 0.0), 5.0) + 0.30 * pow(max(-facing, 0.0), 9.0));
	vec2 dotP = vD / S - vAxis * hr.x + vec2(0.13, 0.17) * (sh == 1 ? 0.6 : 1.0);
	spec += exp(-dot(dotP, dotP) / 0.0030) * step(d, -0.03);
	bc += vec3(1.0, 0.98, 0.95) * spec * uGlow.z * (0.75 - 0.25 * on) * cov;
	vec4 outc = vec4(bc * cov, a * cov);

	// ---- casquillo (delante del vidrio): collar que abraza el cable + cuerpo con rosca
	float ds = min(sdBox(pl - vec2(0.0, 0.045), vec2(0.215, 0.065)) - 0.025, sdBox(pl - vec2(0.0, 0.27), vec2(0.175, 0.17)) - 0.025);
	float covS = clamp(0.5 - ds * S, 0.0, 1.0) * uSock.a;
	if (covS > 0.0) {
		float side = clamp(pl.x / 0.22, -1.0, 1.0);
		float lit = sqrt(1.0 - side * side * 0.85);
		float ridge = 1.0 - 0.40 * detail * smoothstep(0.55, 0.95, sin(pl.y * 62.0)) * step(0.11, pl.y);
		vec3 sc = max(uSock.rgb, vec3(0.035)) * (0.35 + 0.85 * lit) * ridge;   // ni el negro es un agujero
		sc += vec3(0.20) * exp(-pow((side + 0.45) / 0.18, 2.0)) * ridge;            // brillo del plástico
		sc += col * lvl * 0.55 * smoothstep(0.20, 0.45, pl.y) * lit;                // lo ilumina su propia bombilla
		outc = vec4(sc * covS, covS) + outc * (1.0 - covS);
		em *= 1.0 - covS;
	}
	if (outc.a < 0.002) discard;
	oFragColor[0] = TDOutputSwizzle(outc);
#if TD_NUM_COLOR_BUFFERS > 1
	oFragColor[1] = TDOutputSwizzle(vec4(em, outc.a));
#endif
}
