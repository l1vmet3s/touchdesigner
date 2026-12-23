// tube_mat (vertex): una instancia = un tramo de tubo (punto i → i + 1). El quad cubre el tramo ensanchado.
uniform sampler2D sTube;    // filas 0-63: x, y, tubo, empieza (x, y en 0..1, y hacia abajo); 1024 por fila
uniform vec4 uRes;          // xy = resolución de salida, z = nº de puntos
uniform vec4 uTube;         // x = grosor (px a 720 de alto)
uniform vec4 uPal;          // x = paleta, y = reparto, z = nº de colores propios
uniform vec4 uC0;           // colores propios (rgb)
uniform vec4 uC1;
uniform vec4 uC2;
uniform vec4 uC3;
uniform vec4 uDouble;       // x = la segunda línea usa el color siguiente
flat out vec3 vCol;
flat out float vLev;        // nivel del tubo (0 apagado, >1 con golpe)
out float vU;               // posición a lo largo del circuito (Draw On)
flat out float vDraw;       // hasta dónde está dibujado (2 = sin Draw On)
uniform vec4 uAn1;          // x = modo, y = reloj (ciclos), z = unidad (0 letra, 1 tubo), w = On Time
uniform vec4 uAn2;          // x = softness, y = posiciones (Alternate), z = segundos, w = semilla
uniform vec4 uLife;         // x = zumbido, y = fracción averiada, z = parpadeo, w = nº de letras
uniform vec4 uHit;          // x = acción, y = nº de golpe, z = hora, w = caída (s)
uniform vec4 uN;            // x = nº de tubos

float h11(float p) { p = fract(p * 0.1031); p *= p + 33.33; p *= p + p; return fract(p); }

// ventana [0, on) de un ciclo, con bordes suaves
float gate(float d, float on, float soft) {
	float e = max(soft * 0.25, 0.001);
	if (on >= 0.999) return 1.0;
	return smoothstep(0.0, e, d) * (1.0 - smoothstep(on - e, on, d));
}

// encendido con titubeos: t = fracción de ciclo desde que le toca
float strike(float t, float key) {
	if (t < 0.0) return 0.0;
	if (t > 0.1) return 1.0;
	return step(0.35 + 0.45 * (1.0 - t / 0.1), h11(floor(t * 160.0) + key * 17.0));
}

float level(float tube, float group, out float draw) {
	int mode = int(uAn1.x + 0.5);
	bool byTube = uAn1.z > 0.5;
	float U = byTube ? tube : group;
	float N = max(byTube ? uN.x : uLife.w, 1.0);
	float key = U + uAn2.w * 0.13;
	float ph = uAn1.y, sec = uAn2.z;
	int act = int(uHit.x + 0.5);
	if (act == 3) ph += uHit.y / (mode == 3 ? max(uAn2.y, 2.0) : N);      // Step
	float c = fract(ph);
	float on = uAn1.w, soft = uAn2.x;
	float lv = 1.0;
	draw = 2.0;
	if (mode == 1) {                                             // Ignite
		lv = strike(c - (U + 0.3 * h11(key)) / N * 0.6, key) * (1.0 - smoothstep(0.96 - soft * 0.1, 0.962, c));
	} else if (mode == 2) {                                      // Chase
		lv = gate(fract(ph - U / N), max(on, 1.0 / N), soft);
	} else if (mode == 3) {                                      // Alternate
		float steps = max(uAn2.y, 2.0);
		float k = floor(c * steps);
		float f = fract(c * steps);
		lv = mod(U, steps) == k ? mix(1.0, smoothstep(0.0, 0.5, f) * smoothstep(1.0, 0.5, f) * 1.0, soft) : 0.0;
	} else if (mode == 4) {                                      // Blink
		lv = gate(c, on, soft);
	} else if (mode == 5) {                                      // Draw On
		draw = c / 0.75;
		lv = 1.0 - smoothstep(0.94 - soft * 0.1, 0.96, c);
	} else if (mode == 6) {                                      // Breathe
		lv = 0.5 - 0.5 * cos(c * 6.2831853);
	}
	// vida propia: zumbido, parpadeo y tubos averiados
	if (uLife.x > 0.0) lv *= 1.0 - uLife.x * 0.3 * h11(floor(sec * 47.0) + key * 3.1);
	if (uLife.z > 0.0) lv *= 1.0 - uLife.z * step(0.9, h11(floor(sec * 14.0) + key * 7.7));
	if (h11(key * 5.3 + 1.7) < uLife.y) {
		float burst = step(0.45, h11(floor(sec * 1.3) + key));             // a ratos falla, a ratos aguanta
		float spark = step(0.55, h11(floor(sec * 19.0) + key * 11.0));
		lv *= mix(1.0, spark * 0.85, burst);
	}
	// golpes
	if (act > 0 && uHit.y > 0.5) {
		float age = sec - uHit.z;
		float env = age >= 0.0 ? exp(-age / max(uHit.w, 0.02) * 3.0) : 0.0;
		if (act == 1) lv = max(lv, env) + env * 0.6;                                        // Flash
		else if (act == 2) lv *= 1.0 - step(0.15, env);                                     // Blackout
		else if (act == 4) {                                                                // Random Off
			if (U == floor(h11(uHit.y * 7.31) * N)) lv *= 1.0 - step(0.08, env) * step(0.3, h11(floor(age * 30.0) + key));
		} else if (act == 5) {                                                              // Reignite
			lv *= strike(age / max(uHit.w, 0.02) * 0.6 - (U + 0.3 * h11(key)) / N * 0.45, key);
		}
	}
	return lv;
}

// 1-9 = gases: rojo neón, azul argón, rosa, verde, amarillo, turquesa, violeta, blanco cálido, blanco frío
vec3 gas(int k) {
	const vec3 G[9] = vec3[9](vec3(1.0, 0.16, 0.06), vec3(0.10, 0.36, 1.0), vec3(1.0, 0.12, 0.55), vec3(0.12, 1.0, 0.36),
		vec3(1.0, 0.74, 0.08), vec3(0.05, 0.92, 0.90), vec3(0.58, 0.20, 1.0), vec3(1.0, 0.72, 0.42), vec3(0.72, 0.86, 1.0));
	return G[k];
}

vec3 pick(float k, int n, bool custom) {
	int i = int(mod(k, float(n)));
	if (custom) return i == 0 ? uC0.rgb : (i == 1 ? uC1.rgb : (i == 2 ? uC2.rgb : uC3.rgb));
	const int MIX[6] = int[6](0, 1, 3, 4, 2, 5);                 // Classic Mix
	return gas(MIX[i]);
}

vec3 tubeColor(float tube, vec4 info) {      // info = u del circuito, u del tubo, letra, azar
	int pal = int(uPal.x + 0.5);
	int second = uDouble.x > 0.5 ? int(info.w) : 0;              // 1 en la segunda línea de Double
	if (pal == 0) return second > 0 ? uC1.rgb : uC0.rgb;         // Single Color
	if (pal < 10) return gas(second > 0 ? (pal + 1) % 9 : pal - 1);
	bool custom = pal == 11;
	int n = custom ? clamp(int(uPal.z + 0.5), 1, 4) : 6;
	int pat = int(uPal.y + 0.5);                                 // letra, tubo, degradado, azar
	float k = info.z;
	if (pat == 1) k = tube;
	else if (pat == 2) k = floor(min(info.x, 0.999) * float(n));
	else if (pat == 3) k = floor(fract(info.w) * 997.0);
	return pick(k + float(second), n, custom);
}
out vec2 vLoc;              // x = px a lo largo del tramo, y = px de través
out float vLen;
out float vHw;
void main() {
	int i = TDInstanceID();
	vLoc = vec2(0.0); vLen = 0.0; vHw = 0.0; vCol = vec3(0.0);
	vLev = 0.0; vU = 0.0; vDraw = 2.0;
	gl_Position = vec4(2.0, 2.0, 2.0, 1.0);
	if (float(i + 1) >= uRes.z) return;
	vec4 a4 = texelFetch(sTube, ivec2(i & 1023, i >> 10), 0);
	vec4 b4 = texelFetch(sTube, ivec2((i + 1) & 1023, (i + 1) >> 10), 0);
	if (b4.w > 0.5) return;                                     // b empieza otro tubo
	vec2 a = a4.xy * uRes.xy;
	vec2 b = b4.xy * uRes.xy;
	vec2 d = b - a;
	float L = length(d);
	vec2 dir = L > 1e-4 ? d / L : vec2(1.0, 0.0);
	float hw = max(uTube.x * uRes.y / 720.0, 0.5) * 0.5;
	float e = hw + 1.0;
	vec3 P = TDPos();
	float la = P.x > 0.0 ? L + e : -e;
	float lc = P.y > 0.0 ? e : -e;
	vec2 pos = a + dir * la + vec2(-dir.y, dir.x) * lc;
	vLoc = vec2(la, lc); vLen = L; vHw = hw;
	vec4 ia = texelFetch(sTube, ivec2(i & 1023, 64 + (i >> 10)), 0);
	vec4 ib = texelFetch(sTube, ivec2((i + 1) & 1023, 64 + ((i + 1) >> 10)), 0);
	vCol = tubeColor(a4.z, ia);
	float draw;
	vLev = level(a4.z, ia.z, draw);
	vDraw = draw;
	vU = P.x > 0.0 ? ib.x : ia.x;
	gl_Position = vec4(pos.x / uRes.x * 2.0 - 1.0, 1.0 - pos.y / uRes.y * 2.0, 0.0, 1.0);
}
