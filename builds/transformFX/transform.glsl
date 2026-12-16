// transform: por píxel, hacia atrás. Vista -> simetría -> qué copia lo cubre -> variación de esa copia
// -> imagen en su ventana. Entradas: 0 = imagen, 1 = imagen B (sin cable = la 0), 2 = espectro (64 x 1).
// Coordenadas en px con el origen en el centro del lienzo.
out vec4 fragColor;
uniform vec4 uImg;    // fit (0 fill, 1 fit, 2 stretch, 3 native), escala, stretch x, stretch y
uniform vec4 uPos;    // posición x, y (medias ventanas), giro (rad), fuera de la imagen (0 transp, 1 hold, 2 repeat, 3 mirror)
uniform vec4 uAnc;    // ancla x, y, flip x (+-1), flip y (+-1)
uniform vec4 uCrop;   // izquierda, derecha, abajo, arriba
uniform vec4 uScroll; // scroll x, y (vueltas), activo, -
uniform vec4 uView;   // zoom, pan x, pan y, giro (rad)
uniform vec4 uSym;    // modo (0 no, 1 x, 2 y, 3 quad, 4 kaleido), segmentos, ángulo (rad), otro lado
uniform vec4 uSymC;   // centro x, y
uniform vec4 uRep;    // modo (0 no, 1 grid, 2 brick, 3 radial, 4 line, 5 spiral, 6 scatter, 7 path), columnas, filas, gap
uniform vec4 uRep2;   // desplazamiento de ladrillo, espejo alterno (0 no, 1 col, 2 filas, 3 ambos), copias, tamaño
uniform vec4 uRep3;   // radio, separación, ángulo (rad), arco (rad)
uniform vec4 uRep4;   // orientar, giro por copia (rad), escala final, fade
uniform vec4 uRep5;   // vueltas, fase, semilla, nº de vuelta de la fase (identidad de la copia)
uniform vec4 uGrad;   // orden (0 índice, 1 x, 2 y, 3 centro, 4 azar), tono final (rad), -, -
uniform vec4 uTint;   // color final, a = cantidad
uniform vec4 uAlt;    // alternas: flip (0 no, 1 x, 2 y, 3 ambos), giro (rad), escala, imagen B (0 no, 1 alternas, 2 azar, 3 mitad)
uniform vec4 uWave;   // modo (0 no, 1 beats, 2 golpe, 3 seno), fase (intervalos), reparto, caída
uniform vec4 uWaveA;  // escala, giro (rad), x, y
uniform vec4 uWaveB;  // atenuar las demás, tono (rad), -, -
uniform vec4 uSpec;   // activo, escala, altura, giro (rad)
uniform vec4 uSpecB;  // subir, fade, graves al centro, -
uniform vec4 uBg;
uniform vec4 uDly;    // retraso por copia (intervalos entre la primera y la última), suavidad del Step, Pulse a las copias
uniform vec4 uStep;   // (0 no, 1 beats, 2 golpe), nº de disparo, intervalos desde él, ángulo (rad)
uniform vec4 uPul;    // (0 no, 1 beats, 2 golpe), intervalos desde el disparo, caída, tamaño
uniform vec4 uFlp;    // (0 no, 1 beats, 2 golpe), intervalos desde el disparo, volteo ahora y antes (1 x, 2 y, 3 ambos)
uniform vec4 uSpace;  // modo (0 no, 1 polar, 2 túnel, 3 Droste), vueltas alrededor, espejo en la costura, hueco
uniform vec4 uSpace2; // profundidad del túnel, escala Droste, forma (0 rect, 1 círculo), torsión (rad)
uniform vec4 uSpace3; // centro x, y, giro (rad), avance
uniform vec4 uTilt;   // inclinación x, y (rad), ángulo de cámara (rad), plano (0 solo, 1 repetir, 2 espejo)
uniform vec4 uWarp;   // onda x, onda y, frecuencia, remolino (rad)
uniform vec4 uWarp2;  // onda circular, su frecuencia, fase 0..1, atenuar la lejanía

uniform vec4 uPathB;  // tamaño de la forma, abierta, -, -
uniform vec4 uZone;   // zona visible: inicio, largo, tramos, borde suave
uniform vec4 uZoneB;  // copias dentro de la zona, -, -, -
uniform vec4 uCov;    // coverage, orden (0 índice, 1 revés, 2 del medio, 3 de los extremos, 4 x, 5 arriba-abajo, 6 centro, 7 azar), entrada (0 corte, 1 fundido, 2 escala), suavidad
uniform vec4 uPath[256];   // forma a distancias iguales: x, y (medios lados cortos), tangente x, y
uniform float uPerm[256];  // Coverage al azar: puesto de cada copia

const float TAU = 6.28318530718;
vec2 res;

struct Var { float scale; float rot; float height; vec2 off; vec2 flip; float alpha; float hue; float tint; bool b; vec4 img; };

mat2 Rot(float a) { float c = cos(a), s = sin(a); return mat2(c, s, -s, c); }

float Hash(uint x)
{
	x ^= x >> 16; x *= 0x7feb352du;
	x ^= x >> 15; x *= 0x846ca68bu;
	x ^= x >> 16;
	return float(x & 0xFFFFFFu) / 16777216.0;
}

// El disparo visto con retraso d: (nº, intervalos desde él, 0..1)
vec2 Late(float mode, float k, float ph, float d)
{
	float a = ph - d;
	if (a < 0.0) return vec2(k - 1.0, mode > 1.5 ? 1.0 : fract(a));
	return vec2(k, min(a, 1.0));
}

// Lo que distingue a una copia: u = su puesto 0..1 en el orden, alt = copia alterna, hr = azar propio.
Var Vary(float u, bool alt, float hr)
{
	Var v;
	v.scale = mix(1.0, uRep4.z, u);
	v.alpha = 1.0 - uRep4.w * u;
	v.hue = uGrad.y * u;
	v.tint = uTint.a * u;
	v.rot = 0.0;
	v.height = 1.0;
	v.off = vec2(0.0);
	v.flip = vec2(1.0);
	v.img = vec4(0.0, 1.0, 1.0, 1.0);                    // dentro de la ventana: giro, escala, volteo
	int ib = int(uAlt.w + 0.5);
	v.b = (ib == 1 && alt) || (ib == 2 && hr < 0.5) || (ib == 3 && u > 0.5);
	if (alt)
	{
		int f = int(uAlt.x + 0.5);
		if (f == 1 || f == 3) v.flip.x = -1.0;
		if (f == 2 || f == 3) v.flip.y = -1.0;
		v.rot += uAlt.y;
		v.scale *= uAlt.z;
	}
	int wave = int(uWave.x + 0.5);
	if (wave > 0)                                        // una ola que recorre las copias
	{
		float d = uWave.y - u * uWave.z;
		float e;
		if (wave == 3) e = 0.5 - 0.5 * cos(TAU * d);
		else
		{
			if (wave == 1) d = fract(d);
			e = d < 0.0 ? 0.0 : max(1.0 - d / max(uWave.w, 0.02), 0.0);
			e *= e;
		}
		v.scale *= max(1.0 + uWaveA.x * e, 0.0);
		v.rot += uWaveA.y * e;
		v.off += uWaveA.zw * e;
		v.alpha *= 1.0 - uWaveB.x * (1.0 - e);
		v.hue += uWaveB.y * e;
	}
	float late = u * uDly.x;                             // Step, Pulse y Flip llegan más tarde a cada copia
	if (uStep.x > 0.5)
	{
		vec2 e = Late(uStep.x, uStep.y, uStep.z, late);
		float t = uDly.y > 0.0 ? smoothstep(0.0, uDly.y, e.y) : 1.0;
		v.img.x += uStep.w * (e.x - 1.0 + t);
	}
	if (uPul.x > 0.5)
	{
		float ph = Late(uPul.x, 0.0, uPul.y, late).y;
		float e = max(1.0 - ph / uPul.z, 0.0);
		float f = max(1.0 + uPul.w * e * e, 0.0);
		if (uDly.z > 0.5) v.scale *= f;
		else v.img.y *= f;
	}
	if (uFlp.x > 0.5)
	{
		int f = int((Late(uFlp.x, 1.0, uFlp.y, late).x > 0.5 ? uFlp.z : uFlp.w) + 0.5);
		if (f == 1 || f == 3) v.img.z = -1.0;
		if (f == 2 || f == 3) v.img.w = -1.0;
	}
	if (uSpec.x > 0.5)                                   // cada copia, su frecuencia
	{
		float s = uSpecB.z > 0.5 ? abs(u * 2.0 - 1.0) : u;
		float lv = textureLod(sTD2DInputs[2], vec2((s * 63.0 + 0.5) / 64.0, 0.5), 0.0).r;
		v.scale *= max(1.0 + uSpec.y * lv, 0.0);
		v.height = mix(1.0, lv, uSpec.z);
		v.rot += uSpec.w * lv;
		v.off.y += uSpecB.x * lv;
		v.alpha *= mix(1.0, lv, uSpecB.y);
	}
	return v;
}

// La imagen en una ventana de semiejes half (px). k = px de salida por unidad de la ventana.
vec4 Window(vec2 local, vec2 half_, float k, bool b, vec4 im)
{
	vec2 m = clamp((half_ - abs(local)) * k + 0.5, 0.0, 1.0);
	float mask = m.x * m.y;
	if (mask <= 0.0) return vec4(0.0);

	vec2 inres = b ? uTD2DInfos[1].res.zw : uTD2DInfos[0].res.zw;
	int fit = int(uImg.x + 0.5);
	vec2 win = half_ * 2.0;
	vec2 sc = win / inres;
	if (fit == 0) sc = vec2(max(sc.x, sc.y));
	else if (fit == 1) sc = vec2(min(sc.x, sc.y));
	else if (fit == 3) sc = vec2(1.0);
	vec2 size = inres * sc * uImg.y * im.y * uImg.zw;
	if (size.x < 1e-3 || size.y < 1e-3) return vec4(0.0);

	int edge = int(uPos.w + 0.5);
	vec2 q = local - uPos.xy * half_;
	bool scroll = uScroll.z > 0.5 && (uRep.x < 0.5 || uRep.x > 2.5);   // en Grid / Brick se mueve la rejilla
	if (scroll && edge < 2)
	{
		vec2 per = win + size;                     // sale por un lado y entra por el otro
		q = mod(q - uScroll.xy * per + per * 0.5, per) - per * 0.5;
	}
	vec2 A = uAnc.xy * size * 0.5;
	vec2 i = Rot(-(uPos.z + im.x)) * (q - A) + A;
	vec2 uv = i / size * uAnc.zw * im.zw + 0.5;

	vec2 lo = uCrop.xz;
	vec2 span = vec2(1.0 - uCrop.y, 1.0 - uCrop.w) - lo;
	if (span.x <= 1e-4 || span.y <= 1e-4) return vec4(0.0);
	vec2 cuv = (uv - lo) / span;
	if (scroll && edge >= 2) cuv -= uScroll.xy;
	if (edge == 0)
	{
		vec2 d = clamp(min(cuv, 1.0 - cuv) * span * size * k + 0.5, 0.0, 1.0);
		mask *= d.x * d.y;
		if (mask <= 0.0) return vec4(0.0);
		cuv = clamp(cuv, 0.0, 1.0);
	}
	else if (edge == 1) cuv = clamp(cuv, 0.0, 1.0);
	else if (edge == 2) cuv = fract(cuv);
	else cuv = 1.0 - abs(mod(cuv, 2.0) - 1.0);

	vec2 half_texel = 0.5 / inres;
	vec2 suv = clamp(lo + cuv * span, lo + half_texel, lo + span - half_texel);
	vec2 texels = inres / (size * k);              // téxeles por píxel de salida (mipmap al reducir)
	float lod = max(log2(max(texels.x, texels.y)), 0.0);
	if (lod < 0.01) lod = 0.0;
	vec4 s = b ? textureLod(sTD2DInputs[1], suv, lod) : textureLod(sTD2DInputs[0], suv, lod);
	return s * mask;
}

// Una copia: d = píxel respecto a su centro, th = su giro, k = px de salida por unidad.
vec4 Copy(vec2 d, vec2 half_, float th, float k, Var v)
{
	if (v.scale <= 1e-4 || v.alpha <= 0.0 || v.height <= 1e-3) return vec4(0.0);
	vec2 q = Rot(-(th + v.rot)) * (d - v.off * half_) / v.scale * v.flip;
	if (v.height != 1.0) q.y = (q.y + half_.y) / v.height - half_.y;     // crece desde su base
	vec4 c = Window(q, half_, k * v.scale, v.b, v.img);
	if (c.a <= 0.0 && c.r + c.g + c.b <= 0.0) return vec4(0.0);
	if (v.hue != 0.0)
	{
		const vec3 g = vec3(0.57735027);
		float cs = cos(v.hue), sn = sin(v.hue);
		c.rgb = clamp(c.rgb * cs + cross(g, c.rgb) * sn + g * dot(g, c.rgb) * (1.0 - cs), 0.0, c.a);
	}
	c.rgb = mix(c.rgb, uTint.rgb * c.a, v.tint);
	return c * v.alpha;
}

float Order(int order, float index, vec2 c, float hr)
{
	if (order == 1) return clamp(c.x / res.x + 0.5, 0.0, 1.0);
	if (order == 2) return clamp(c.y / res.y + 0.5, 0.0, 1.0);
	if (order == 3) return clamp(length(c) / (0.5 * length(res)), 0.0, 1.0);
	if (order == 4) return hr;
	return clamp(index, 0.0, 1.0);
}

float Tri(float x) { return 1.0 - abs(mod(x, 2.0) - 1.0); }

// Punto de la forma en s (0..1)
vec4 PathAt(float s)
{
	bool open = uPathB.y > 0.5;
	float f = open ? clamp(s, 0.0, 1.0) * 255.0 : fract(s) * 256.0;
	int i = min(int(f), 255);
	int j = open ? min(i + 1, 255) : (i + 1) % 256;
	return mix(uPath[i], uPath[j], f - floor(f));
}

// Zona visible: q = sitio de la copia a lo largo del recorrido (0..1)
float Zone(float q)
{
	float len = clamp(uZone.y, 0.0, 1.0);
	if (len >= 0.9999) return 1.0;
	float w = fract((q - uZone.x) * max(uZone.z, 1.0) + 1e-5);
	if (w >= len) return 0.0;
	float e = uZone.w * len * 0.5;
	return e > 1e-4 ? clamp(min(w, len - w) / e, 0.0, 1.0) : 1.0;
}

// Coverage: i = puesto de la copia en la secuencia, n = cuántas hay, c = dónde está
float Cover(int i, int n, vec2 c)
{
	float amt = clamp(uCov.x, 0.0, 1.0);
	if (amt >= 0.9999) return 1.0;
	if (amt <= 1e-4) return 0.0;
	float last = float(n - 1);
	int order = int(uCov.y + 0.5);
	float r = float(i);
	if (order == 1) r = last - r;
	else if (order == 2) r = abs(r * 2.0 - last);
	else if (order == 3) r = last - abs(r * 2.0 - last);
	else if (order == 4) r = clamp(c.x / res.x + 0.5, 0.0, 1.0) * last;
	else if (order == 5) r = clamp(0.5 - c.y / res.y, 0.0, 1.0) * last;
	else if (order == 6) r = clamp(length(c) / (0.5 * length(res)), 0.0, 1.0) * last;
	else if (order == 7) r = uPerm[((i % n) + n) % n % 256];
	if (uCov.z < 0.5) return r + 0.5 < amt * float(n) ? 1.0 : 0.0;
	float k = max(uCov.w * float(n), 1.0);
	return clamp((amt * (last + k) - r) / k, 0.0, 1.0);
}

// La zona y el Coverage sobre una copia; false = no se ve
bool Show(inout Var v, float zone, float cov)
{
	if (zone <= 0.0 || cov <= 0.0) return false;
	v.scale *= zone;
	int trans = int(uCov.z + 0.5);
	if (trans == 1) v.alpha *= cov;
	else v.scale *= cov;
	return true;
}

// Vista -> ondas -> inclinación -> espacio -> plano. p: del lienzo a la composición;
// k: px de salida por unidad de composición (para el antialias y el mipmap); a: opacidad que queda.
bool Place(inout vec2 p, inout float k, inout float a, out float inner)
{
	inner = 0.0;                                   // Droste: escala de la copia interior
	float S = min(res.x, res.y) * 0.5;
	float ph = TAU * uWarp2.z;

	// ondas
	if (uWarp.x != 0.0 || uWarp.y != 0.0)
	{
		vec2 w = vec2(sin(TAU * p.y / res.y * uWarp.z + ph), sin(TAU * p.x / res.x * uWarp.z + ph));
		p += uWarp.xy * w * S * 0.25;
	}
	if (uWarp2.x != 0.0)
	{
		float r = max(length(p), 1e-3);
		p *= 1.0 + uWarp2.x * S * 0.15 * sin(TAU * r / S * uWarp2.y * 0.5 - ph) / r;
	}
	if (uWarp.w != 0.0)
	{
		float fall = clamp(1.0 - length(p) / (0.5 * length(res)), 0.0, 1.0);
		p = Rot(uWarp.w * fall * fall) * p;
	}

	// inclinación: el lienzo es un plano visto por una cámara con perspectiva
	if (uTilt.x != 0.0 || uTilt.y != 0.0)
	{
		float dist = res.y * 0.5 / tan(clamp(uTilt.z, 0.1, 2.6) * 0.5);
		float cx = cos(uTilt.x), sx = sin(uTilt.x), cy = cos(uTilt.y), sy = sin(uTilt.y);
		vec3 ex = vec3(cy, 0.0, -sy);
		vec3 ey = vec3(sy * sx, cx, cy * sx);
		vec3 n = cross(ex, ey);
		vec3 o = vec3(0.0, 0.0, dist);
		vec3 dir = vec3(p, -dist);
		float den = dot(dir, n);
		float t = den < -1e-4 ? -dot(o, n) / den : -1.0;
		vec3 hit = o + max(t, 0.0) * dir;
		vec2 q = vec2(dot(hit, ex), dot(hit, ey));
		float foot = sqrt(length(dFdx(q)) * length(dFdy(q)));
		float base = sqrt(length(dFdx(p)) * length(dFdy(p)));
		k *= base / max(foot, 1e-5);
		p = q;
		if (t <= 0.0 || t > 40.0) return false;
		a *= mix(1.0, clamp(2.0 - t, 0.0, 1.0), uWarp2.w);
	}

	// espacio
	int space = int(uSpace.x + 0.5);
	if (space > 0)
	{
		vec2 c = uSpace3.xy * res * 0.5;
		vec2 q = p - c;
		float r = max(length(q), 0.5);
		if (space == 3)                                   // Droste: la composición dentro de sí misma
		{
			float s = clamp(uSpace2.y, 0.05, 0.95);
			vec2 h = res * 0.5;
			float n = uSpace2.z > 0.5 ? r / S : max(abs(q.x) / h.x, abs(q.y) / h.y);
			n = max(n, 1e-4);
			float lv = log(n) / log(s);
			float f = fract(lv - uSpace3.w);
			float m = pow(s, f) / n;
			q = Rot(uSpace3.z + uSpace2.w * (lv - uSpace3.w)) * q * m;
			k /= m;
			p = q + c;
			inner = s;
		}
		else
		{
			float around = max(uSpace.y, 1.0);
			float u = (atan(q.x, q.y) + uSpace3.z) / TAU + 0.5;
			float t = u * around;
			bool mirror = uSpace.z > 0.5;
			t = mirror ? Tri(t * 2.0) : fract(t);
			float dx = res.x * around * (mirror ? 2.0 : 1.0) / (TAU * r);
			float y, dy;
			if (space == 1)                               // polar: la imagen enrollada en un disco
			{
				float hole = clamp(uSpace.w, 0.0, 0.95);
				float rr = (r / S - hole) / (1.0 - hole);
				if (rr < 0.0 || rr > 1.0) return false;
				if (uSpace3.w != 0.0) rr = fract(rr - uSpace3.w);
				y = (rr - 0.5) * res.y;
				dy = res.y / ((1.0 - hole) * S);
			}
			else                                          // túnel: la profundidad es 1 / radio
			{
				float depth = max(uSpace2.x, 0.01) * S * 0.5;
				y = (Tri(depth / r + uSpace3.w) - 0.5) * res.y;
				dy = res.y * depth / (r * r);
				float near = smoothstep(uSpace.w * 0.6, uSpace.w * 0.6 + 0.5, r / S);
				a *= mix(1.0, near, uWarp2.w);
				if (r / S < uSpace.w) return false;
			}
			k /= max(sqrt(dx * dy), 1e-4);
			p = vec2((t - 0.5) * res.x, y);
		}
	}

	int tile = int(uTilt.w + 0.5);
	if (tile == 1) p = mod(p + res * 0.5, res) - res * 0.5;
	else if (tile == 2) p = vec2(Tri(p.x / res.x + 0.5), Tri(p.y / res.y + 0.5)) * res - res * 0.5;
	return true;
}

// La composición (simetría + copias) en el punto p, sin fondo. k: px de salida por unidad.
vec4 Compose(vec2 p, float k)
{
	float S = min(res.x, res.y) * 0.5;

	// 2. Simetría
	int sym = int(uSym.x + 0.5);
	if (sym > 0)
	{
		vec2 c = uSymC.xy * res * 0.5;
		vec2 q = Rot(-uSym.z) * (p - c);
		float side = uSym.w > 0.5 ? -1.0 : 1.0;
		if (sym == 1 || sym == 3) q.x = -side * abs(q.x);
		if (sym == 2 || sym == 3) q.y = side * abs(q.y);
		if (sym == 4)
		{
			float seg = TAU / max(uSym.y, 2.0);
			float a = mod(atan(q.y, q.x), seg);
			if (a > seg * 0.5) a = seg - a;
			if (uSym.w > 0.5) a += seg * 0.5;
			q = length(q) * vec2(cos(a), sin(a));
		}
		p = Rot(uSym.z) * q + c;
	}

	// 3. Copias
	int rep = int(uRep.x + 0.5);
	int order = int(uGrad.x + 0.5);
	uint seed = uint(uRep5.z) * 1009u;
	vec4 col = vec4(0.0);
	if (rep == 0)
		col = Copy(p, res * 0.5, 0.0, k, Vary(0.0, false, 1.0));
	else if (rep <= 2)
	{
		vec2 n = max(floor(uRep.yz + 0.5), vec2(1.0));
		vec2 cell = res / n;
		vec2 shift = uScroll.z > 0.5 ? uScroll.xy * cell : vec2(0.0);
		vec2 g = p + res * 0.5 - shift;
		float row = floor(g.y / cell.y);
		if (rep == 2)
		{
			float off = uRep2.x * cell.x * mod(row, 2.0);
			g.x -= off;
			shift.x += off;
		}
		float column = floor(g.x / cell.x);
		vec2 centre = (vec2(column, row) + 0.5) * cell;
		vec2 local = g - centre;
		int mir = int(uRep2.y + 0.5);
		if ((mir == 1 || mir == 3) && mod(column, 2.0) > 0.5) local.x = -local.x;
		if ((mir == 2 || mir == 3) && mod(row, 2.0) > 0.5) local.y = -local.y;
		vec2 sc = centre + shift - res * 0.5;           // dónde está la celda en el lienzo
		vec2 at = clamp(floor((sc + res * 0.5) / cell), vec2(0.0), n - 1.0);
		float count = n.x * n.y;
		float hr = Hash(seed + uint(int(column) + 4096) * 7919u + uint(int(row) + 4096) * 104729u);
		float u = Order(order, ((n.y - 1.0 - at.y) * n.x + at.x) / max(count - 1.0, 1.0), sc, hr);
		bool alt = mod(column + row, 2.0) > 0.5;
		Var v = Vary(u, alt, hr);
		int seat = int((n.y - 1.0 - at.y) * n.x + at.x);
		if (Show(v, 1.0, Cover(seat, int(count), sc)))
			col = Copy(local, cell * 0.5 * (1.0 - uRep.w), uRep4.y * u * (count - 1.0), k, v);
	}
	else
	{
		int N = clamp(int(uRep2.z + 0.5), 1, 128);
		vec2 inres = uTD2DInfos[0].res.zw;
		float fit = min(res.x / inres.x, res.y / inres.y);
		vec2 half0 = inres * fit * 0.5 * uRep2.w;    // ventana con la proporción de la imagen
		if (half0.x < 0.5 || half0.y < 0.5) N = 0;
		float reach = length(half0) + 1.0;
		for (int j = 0; j < N; j++)                  // en orden: las siguientes quedan encima
		{
			float t = float(j) + (rep == 6 ? 0.0 : fract(uRep5.y));
			int id = rep == 6 ? j : j - int(uRep5.w);
			vec2 c = vec2(0.0);
			float th = uRep4.y * t;
			// sitio en el recorrido y zona visible (Radial, Line, Spiral, Path)
			float zone = 1.0;
			if (rep != 6)
			{
				bool mid = rep == 4 || (rep == 7 && uPathB.y > 0.5);
				float q = (t + (mid ? 0.5 : 0.0)) / float(N);
				if (uZoneB.x > 0.5)                       // todas las copias dentro de la zona
				{
					float seg = max(uZone.z, 1.0);
					float part = q * seg;
					float w = fract(part);
					float len = clamp(uZone.y, 0.0, 1.0);
					float e = uZone.w * 0.5;
					if (len <= 1e-4) zone = 0.0;
					else if (len < 0.9999 && e > 1e-4) zone = clamp(min(w, 1.0 - w) / e, 0.0, 1.0);
					q = uZone.x + (floor(part) + w * len) / seg;
					t = q * float(N) - (mid ? 0.5 : 0.0);  // Radial, Line y Spiral la colocan con t
				}
				else zone = Zone(q);
				if (zone <= 0.0) continue;
			}
			if (rep == 3)
			{
				float a = uRep3.z + (uRep3.w > TAU - 0.001 ? -TAU * t / float(N)
					: uRep3.w * (0.5 - t / float(max(N - 1, 1))));
				c = uRep3.x * S * vec2(-sin(a), cos(a));
				if (uRep4.x > 0.5) th += a;
			}
			else if (rep == 4)
				c = uRep3.y * S * 2.0 * (t - float(N - 1) * 0.5) * vec2(cos(uRep3.z), sin(uRep3.z));
			else if (rep == 5)
			{
				float w = t / float(N);
				float a = uRep3.z - TAU * uRep5.x * w;
				c = uRep3.x * S * w * vec2(-sin(a), cos(a));
				if (uRep4.x > 0.5) th += a;
			}
			else if (rep == 7)
			{
				float q = (t + (uPathB.y > 0.5 ? 0.5 : 0.0)) / float(N);
				vec4 pt = PathAt(q);
				c = Rot(uRep3.z) * pt.xy * uPathB.x * S;
				if (uRep4.x > 0.5) th += uRep3.z + atan(pt.w, pt.z);
			}
			else
			{
				uint h = seed + uint(j) * 7919u;
				c = (vec2(Hash(h + 1u), Hash(h + 2u)) * 2.0 - 1.0) * uRep3.x * res * 0.5;
				th = uRep4.y * (Hash(h + 3u) * 2.0 - 1.0) * 4.0;
			}
			float hr = Hash(seed + uint(id + 8192) * 15485863u);
			float u = Order(order, t / float(max(N - 1, 1)), c, hr);
			Var v = Vary(u, (id & 1) != 0, hr);
			int order7 = int(uCov.y + 0.5);
			if (!Show(v, zone, Cover(order7 == 7 ? id : j, N, c))) continue;
			vec2 d = p - c;
			float far = reach * v.scale * max(2.0 * v.height - 1.0, 1.0) + length(v.off * half0);
			if (dot(d, d) > far * far) continue;
			vec4 s = Copy(d, half0, th, k, v);
			col = s + col * (1.0 - s.a);
		}
	}
	return col;
}

void main()
{
	res = uTDOutputInfo.res.zw;
	float S = min(res.x, res.y) * 0.5;
	vec2 p = gl_FragCoord.xy - res * 0.5;

	// 1. Vista
	float zoom = max(uView.x, 1e-4);
	p = Rot(-uView.w) * (p - uView.yz * res * 0.5) / zoom;
	float k = zoom, seen = 1.0;
	float inner;
	vec4 col = vec4(0.0);
	if (Place(p, k, seen, inner))
	{
		col = Compose(p, k);
		if (inner > 0.0)                               // Droste: detrás, las copias mayores (se ven si hay hueco)
		{
			vec2 c = uSpace3.xy * res * 0.5;
			float m = 1.0;
			for (int i = 0; i < 3 && col.a < 0.996; i++)
			{
				m *= inner;
				col += Compose(c + (p - c) * m, k / m) * (1.0 - col.a);
			}
		}
	}

	col *= seen;
	vec4 bg = vec4(uBg.rgb * uBg.a, uBg.a);
	fragColor = TDOutputSwizzle(col + bg * (1.0 - col.a));
}
