// hw_mat (vertex): una instancia = un tramo de herraje (cable, soporte, salto pintado o electrodo).
uniform sampler2D sHw;      // filas 0-15: x0, y0, x1, y1 (0..1, y hacia abajo); filas 16-31: tipo, factor de ancho
uniform vec4 uRes;          // xy = resolución, z = nº de tramos
uniform vec4 uHw;           // x = grosor del tubo (px a 720), y = grosor del cable (px a 720)
out vec2 vLoc;
out float vLen;
out float vHw;
flat out int vKind;
void main() {
	int i = TDInstanceID();
	vLoc = vec2(0.0); vLen = 0.0; vHw = 0.0; vKind = 0;
	gl_Position = vec4(2.0, 2.0, 2.0, 1.0);
	if (float(i) >= uRes.z) return;
	vec4 s = texelFetch(sHw, ivec2(i & 1023, i >> 10), 0);
	vec4 t = texelFetch(sHw, ivec2(i & 1023, 16 + (i >> 10)), 0);
	int kind = int(t.x + 0.5);
	vec2 a = s.xy * uRes.xy, b = s.zw * uRes.xy;
	vec2 d = b - a;
	float L = length(d);
	vec2 dir = L > 1e-4 ? d / L : vec2(1.0, 0.0);
	float k = uRes.y / 720.0;
	float hw = (kind == 0 ? uHw.y : uHw.x * t.y) * k * 0.5;
	hw = max(hw, 0.5);
	float e = hw + 1.0;
	vec3 P = TDPos();
	float la = P.x > 0.0 ? L + e : -e;
	float lc = P.y > 0.0 ? e : -e;
	vec2 pos = a + dir * la + vec2(-dir.y, dir.x) * lc;
	vLoc = vec2(la, lc); vLen = L; vHw = hw; vKind = kind;
	gl_Position = vec4(pos.x / uRes.x * 2.0 - 1.0, 1.0 - pos.y / uRes.y * 2.0, 0.0, 1.0);
}
