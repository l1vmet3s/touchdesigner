// cable_mat (pixel): cápsula con borde suave de 1 px y un poco de volumen (más claro en el centro); premultiplicado
uniform vec4 uCabCol;       // rgb = color del cable, a = opacidad
in vec2 vLoc;
in float vLen;
in float vHw;
out vec4 oFragColor;
void main() {
	TDCheckDiscard();
	float x = clamp(vLoc.x, 0.0, vLen);
	float d = length(vec2(vLoc.x - x, vLoc.y)) - vHw;
	float a = clamp(0.5 - d, 0.0, 1.0) * uCabCol.a;
	if (a < 0.002) discard;
	float t = 1.0 - clamp(abs(vLoc.y) / max(vHw, 0.5), 0.0, 1.0);
	vec3 c = uCabCol.rgb * (0.7 + 0.4 * t);
	oFragColor = TDOutputSwizzle(vec4(c * a, a));
}
