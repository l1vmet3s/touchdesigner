// glass_mat (pixel): el vidrio del tubo sin luz (se ve cuando el tubo está apagado). Premultiplicado, mezcla over.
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
