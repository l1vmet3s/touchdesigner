// glyph_mat: un rectángulo 1 × 1 por glifo = su celda del atlas bitmap, colocada en px, con la vista (centro + zoom)
// y la animación In / Out por unidad (letra, palabra, línea o frase).
// Custom attrib 0 = (x, y de la pluma en px del lienzo, giro, escala), 1 = (celda x0, y0 en el atlas, pluma dentro de la celda,
// atlas: 0 = texto, 1 = destacado), 2 = color RGBA (recto), 3 = (palabra, línea, frase, índice de letra).
uniform vec4 uRes;       // xy = lienzo (px)
uniform vec4 uAtlas0;    // x = celda (px), y = línea base en la celda, zw = tamaño del atlas bitmap del texto
uniform vec4 uFont;      // x = tamaño de letra del atlas del texto, y = letra del SDF (px del atlas SDF), z = celda SDF, w = alcance SDF
uniform vec4 uSdf;       // xy = tamaño del atlas SDF del texto, z = pluma en la celda SDF (x), w = línea base en la celda SDF
uniform vec4 uView;      // xy = centro de la vista (px del lienzo), z = zoom, w = hay SDF del texto (0 / 1)
uniform vec4 uAnim;      // x = modo (0 entero, 1 entra, 2 sale, 3 oculto), y = fase (s), z = duración de cada pieza (s), w = reparto (s)
uniform vec4 uAnim2;     // x = efecto de entrada, y = efecto de salida, z = distancia (px), w = nº de unidades
uniform vec4 uAnim3;     // x = unidad (0 letra, 1 palabra, 2 línea, 3 frase), y = orden, z = semilla
uniform vec4 uAtlas1;    // como uAtlas0, para el atlas del destacado
uniform vec4 uFont1;     // x = tamaño de letra del atlas del destacado
uniform vec4 uSdf1;      // xy = tamaño del atlas SDF del destacado, z = hay SDF del destacado (0 / 1)
uniform vec4 uCov;       // x = Coverage On, y = Coverage, z = Softness, w = Keep Highlighted
uniform vec4 uCov2;      // x = orden (0 Random, 1 Sentence, 2 Forward, 3 Reverse), y = semilla, z = nº de palabras, w = nº de frases

out Vertex {
	vec2 uv;
	vec2 sp;
	flat vec2 so;
	float sk;
	vec4 col;
	flat float vv;
	flat float mx;
} oVert;

float hash1(float n)
{
	return fract(sin(n * 12.9898 + uAnim3.z * 78.233) * 43758.5453);
}

float covHash(float n)
{
	return fract(sin(n * 12.9898 + uCov2.y * 78.233 + 4.1) * 43758.5453);
}

// palabra visible (1) o quitada (0) según su rango: quedan las primeras del orden elegido (clamp suave, como el Coverage del resto)
float covVis(float w, float sn)
{
	float rank = uCov2.x < 0.5 ? covHash(w) : (uCov2.x < 1.5 ? covHash(sn + 977.0) : (uCov2.x < 2.5 ? w / max(uCov2.z - 1.0, 1.0) : 1.0 - w / max(uCov2.z - 1.0, 1.0)));
	float sf = max(uCov.z, 0.0001);
	return clamp((uCov.y * (1.0 + sf) - rank) / sf, 0.0, 1.0);
}

void main()
{
	vec3 p = TDPos();
	vec2 q = p.xy + 0.5;
	vec4 a0 = TDInstanceCustomAttrib0();
	vec4 a1 = TDInstanceCustomAttrib1();
	vec4 a2 = TDInstanceCustomAttrib2();
	vec4 a3 = TDInstanceCustomAttrib3();
	float Z = uView.z;
	float v1 = a1.w > 0.5 ? 1.0 : 0.0;
	float cell = v1 > 0.5 ? uAtlas1.x : uAtlas0.x;
	float bl = v1 > 0.5 ? uAtlas1.y : uAtlas0.y;
	vec2 asz = v1 > 0.5 ? uAtlas1.zw : uAtlas0.zw;
	float fb = v1 > 0.5 ? uFont1.x : uFont.x;
	float sdfok = v1 > 0.5 ? uSdf1.z : uView.w;

	// progreso de este glifo: su unidad, su posición en el orden y la fase global
	float vis = 1.0;
	float fx = 0.0;
	if (uAnim.x > 0.5) {
		if (uAnim.x > 2.5) {
			vis = 0.0;
		} else {
			float u = uAnim3.x < 0.5 ? a3.w : (uAnim3.x < 1.5 ? a3.x : (uAnim3.x < 2.5 ? a3.y : a3.z));
			float pos = u / max(uAnim2.w - 1.0, 1.0);
			if (uAnim3.y > 2.5) pos = hash1(u);
			else if (uAnim3.y > 1.5) pos = abs(pos * 2.0 - 1.0);
			else if (uAnim3.y > 0.5) pos = 1.0 - pos;
			float pr = clamp((uAnim.y - pos * uAnim.w) / max(uAnim.z, 0.0001), 0.0, 1.0);
			if (uAnim.x < 1.5) {
				vis = 1.0 - pow(1.0 - pr, 3.0);
				fx = uAnim2.x;
			} else {
				vis = 1.0 - pr * pr;
				fx = uAnim2.y;
			}
		}
	}
	float am = 1.0 - vis;                                         // cuánto falta para estar entero
	vec2 off = vec2(0.0);
	float sc = 1.0;
	float alpha = 1.0;
	if (uAnim.x > 0.5) {
		if (fx < 0.5) alpha = vis;                                // Fade
		else if (fx < 1.5) { off.y = -am * uAnim2.z; alpha = vis; }   // Rise
		else if (fx < 2.5) { off.y = am * uAnim2.z; alpha = vis; }    // Drop
		else if (fx < 3.5) { off.x = -am * uAnim2.z; alpha = vis; }   // Slide Left
		else if (fx < 4.5) { off.x = am * uAnim2.z; alpha = vis; }    // Slide Right
		else if (fx < 5.5) { sc = vis; alpha = step(0.002, vis); }    // Scale
		else alpha = step(0.002, vis);                                // Cut
	}
	if (uCov.x > 0.5 && !(v1 > 0.5 && uCov.w > 0.5)) alpha *= covVis(a3.x, a3.z);   // Coverage: palabras quitadas (los destacados, si Keep)

	vec2 locA = q * cell - vec2(a1.z, bl);                       // px del atlas respecto a la pluma
	vec2 cc = vec2(0.5 * cell - a1.z, 0.5 * cell - bl);          // centro de la celda
	vec2 loc = (cc + (locA - cc) * sc) * a0.w * Z;
	float c = cos(a0.z);
	float s = sin(a0.z);
	float ax = mix(floor(a0.x + 0.5), a0.x, clamp(Z * a0.w - 1.0, 0.0, 1.0));   // a escala 1, en su píxel; al acercarse, exacta
	vec2 pen = (vec2(ax, a0.y) + off - uView.xy) * Z + uRes.xy * 0.5;
	vec2 pos2 = pen + vec2(c * loc.x - s * loc.y, s * loc.x + c * loc.y);
	oVert.uv = (a1.xy + q * cell) / asz;
	vec2 e = locA / fb;                                          // em respecto a la pluma
	vec2 o = floor(a1.xy / cell + 0.5) * uFont.z;                // celda del mismo carácter en el atlas SDF
	oVert.so = o;
	oVert.sp = o + vec2(uSdf.z, uSdf.w) + e * uFont.y;
	oVert.sk = fb * a0.w * Z * max(sc, 0.0001) / uFont.y;        // px de pantalla por px del atlas SDF
	oVert.mx = smoothstep(1.5, 2.5, Z * a0.w) * sdfok;           // 0 = bitmap, 1 = SDF
	oVert.vv = v1;
	oVert.col = vec4(a2.rgb, a2.a * alpha);
	gl_Position = vec4(pos2 / uRes.xy * 2.0 - 1.0, 0.0, 1.0);
}
