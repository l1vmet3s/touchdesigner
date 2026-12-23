// hw_mat (pixel): cápsula premultiplicada, con un poco de volumen. No emite luz: la recibe en comp.
in vec2 vLoc;
in float vLen;
in float vHw;
flat in int vKind;
out vec4 oFragColor;
void main() {
	TDCheckDiscard();
	float x = clamp(vLoc.x, 0.0, vLen);
	float dist = length(vec2(vLoc.x - x, vLoc.y));
	float a = clamp(0.5 + vHw - dist, 0.0, 1.0);
	if (a < 0.002) discard;
	float t = 1.0 - clamp(abs(vLoc.y) / max(vHw, 0.5), 0.0, 1.0);
	// 0 cable, 1 soporte, 2 vidrio pintado de negro, 3 electrodo
	vec3 c = vKind == 0 ? vec3(0.14, 0.13, 0.12) : (vKind == 1 ? vec3(0.38, 0.38, 0.40) : (vKind == 2 ? vec3(0.035) : vec3(0.11, 0.10, 0.095)));
	c *= 0.7 + 0.6 * t;
	if (vKind == 2) c += 0.10 * smoothstep(0.55, 0.9, t);        // reflejo del vidrio pintado
	if (vKind == 3) c += 0.07 * step(0.6, fract(vLoc.x / max(vHw, 1.0))) * t;      // anillos del casquillo
	oFragColor = TDOutputSwizzle(vec4(c * a, a));
}
