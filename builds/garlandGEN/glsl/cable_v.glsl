// cable_mat (vertex): una instancia = un tramo del cable (punto i → i + 1). El quad cubre el tramo ensanchado
// (ancho de cable + 1 px de borde); el pixel shader dibuja una cápsula, así las uniones son redondas.
uniform sampler2D sCable;   // texel = (x, y, tipo, empieza) en 0..1 de la imagen, y hacia abajo; 1024 por fila
uniform vec4 uRes;          // xy = resolución de salida
uniform vec4 uCab;          // x = ancho (px), y = nº de tramos
out vec2 vLoc;              // x = px a lo largo del tramo, y = px de través
out float vLen;
out float vHw;
void main() {
	int i = TDInstanceID();
	vLoc = vec2(0.0); vLen = 0.0; vHw = 0.0;
	if (float(i) >= uCab.y) { gl_Position = vec4(2.0, 2.0, 2.0, 1.0); return; }
	vec4 a4 = texelFetch(sCable, ivec2(i & 1023, i >> 10), 0);
	vec4 b4 = texelFetch(sCable, ivec2((i + 1) & 1023, (i + 1) >> 10), 0);
	if (b4.w > 0.5) { gl_Position = vec4(2.0, 2.0, 2.0, 1.0); return; }      // b empieza otra polilínea
	vec2 a = a4.xy * uRes.xy;
	vec2 b = b4.xy * uRes.xy;
	vec2 d = b - a;
	float L = length(d);
	vec2 dir = L > 1e-4 ? d / L : vec2(1.0, 0.0);
	float hw = uCab.x * 0.5;
	float e = hw + 1.0;
	vec3 P = TDPos();
	float la = P.x > 0.0 ? L + e : -e;
	float lc = P.y > 0.0 ? e : -e;
	vec2 pos = a + dir * la + vec2(-dir.y, dir.x) * lc;
	vLoc = vec2(la, lc); vLen = L; vHw = hw;
	gl_Position = vec4(pos.x / uRes.x * 2.0 - 1.0, 1.0 - pos.y / uRes.y * 2.0, 0.0, 1.0);
}
