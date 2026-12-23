// tube_mat (pixel): sección de un tubo de neón (vidrio de color + gas casi blanco en el eje), premultiplicado.
// Se mezcla con MÁXIMO: como todo decrece con la distancia al eje, la unión de cápsulas no deja costuras.
uniform vec4 uCol;          // a = brillo
flat in vec3 vCol;          // color del gas
flat in float vLev;
in float vU;
flat in float vDraw;
uniform vec4 uCore;         // x = tamaño del núcleo (fracción del radio), y = cuánto blanquea
in vec2 vLoc;
in float vLen;
in float vHw;
out vec4 oFragColor;
void main() {
	TDCheckDiscard();
	float x = clamp(vLoc.x, 0.0, vLen);
	float dist = length(vec2(vLoc.x - x, vLoc.y));
	float a = clamp(0.5 + vHw - dist, 0.0, 1.0);
	if (a < 0.002) discard;
	float r = clamp(dist / vHw, 0.0, 1.0);
	float core = 1.0 - smoothstep(uCore.x - 0.25, uCore.x + 0.25, r);
	vec3 c = vCol * (1.0 - 0.3 * r * r);
	c = mix(c, vec3(1.0), core * uCore.y);
	c = clamp(c * uCol.a, 0.0, 1.0);
	float lv = vLev * step(vU, vDraw);              // apagado: transparente, debajo queda el vidrio (glass_pixel)
	c = clamp(c * (1.0 + max(lv - 1.0, 0.0)), 0.0, 1.0);
	a *= clamp(lv, 0.0, 1.0);
	if (a < 0.002) discard;
	oFragColor = TDOutputSwizzle(vec4(c * a, a));
}
