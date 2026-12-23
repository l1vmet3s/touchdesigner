// cable_mat (pixel): dos hilos trenzados con volumen y brillo; premultiplicado. La luz de las bombillas la añade comp.
uniform vec4 uCabCol;       // rgb = color del cable, a = opacidad
in vec2 vLoc;
in float vLen;
in float vHw;
in float vArc;
out vec4 oFragColor[TD_NUM_COLOR_BUFFERS];
// un hilo desplazado off px del eje: devuelve color premultiplicado
vec4 wire(float off, float rw) {
	float x = clamp(vLoc.x, 0.0, vLen);
	float y = vLoc.y - off;
	float a = clamp(0.5 + rw - length(vec2(vLoc.x - x, y)), 0.0, 1.0);
	float s = clamp(y / max(rw, 0.6), -1.0, 1.0);
	vec3 c = uCabCol.rgb * (0.35 + 0.85 * sqrt(1.0 - s * s * 0.85));
	c += vec3(0.10) * exp(-pow((s + 0.4) / 0.28, 2.0));
	return vec4(c * a, a);
}
void main() {
	TDCheckDiscard();
	float ph = vArc * 6.2831853 / max(vHw * 9.0, 8.0);
	float off = vHw * 0.48 * sin(ph) * smoothstep(1.2, 3.0, vHw);    // en un cable fino el trenzado solo parece temblor
	float rw = max(vHw * 0.60, 0.5);
	bool front = cos(ph) > 0.0;
	vec4 top = wire(front ? off : -off, rw);
	vec4 under = wire(front ? -off : off, rw);
	under.rgb *= 0.65;
	vec4 o = (top + under * (1.0 - top.a)) * uCabCol.a;
	if (o.a < 0.002) discard;
	oFragColor[0] = TDOutputSwizzle(o);
#if TD_NUM_COLOR_BUFFERS > 1
	oFragColor[1] = vec4(0.0, 0.0, 0.0, o.a);
#endif
}
