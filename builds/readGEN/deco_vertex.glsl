// deco_mat: adornos de los destacados (Pill, Underline, Oval), un rectángulo por adorno con su forma por distancia en el pixel shader.
// Custom attrib 0 = (x, y del centro en px del lienzo, semiancho, semialto), 1 = (forma 0 rect. redondeado / 1 elipse en trazo,
// grosor del trazo en px, redondeo 0..1, palabra de su destacado), 2 = color RGBA. La forma va en dt (impar = elipse) + 2 × la frase.
uniform vec4 uRes;       // xy = lienzo (px)
uniform vec4 uView;      // xy = centro de la vista (px del lienzo), z = zoom
uniform vec4 uCov;       // x = Coverage On, y = Coverage, z = Softness, w = Keep Highlighted
uniform vec4 uCov2;      // x = orden (0 Random, 1 Sentence, 2 Forward, 3 Reverse), y = semilla, z = nº de palabras, w = nº de frases

out Vertex {
	vec2 lp;
	flat vec2 hs;
	flat vec4 par;
	flat vec4 col;
} oVert;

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
	vec4 a0 = TDInstanceCustomAttrib0();
	vec4 a1 = TDInstanceCustomAttrib1();
	vec4 a2 = TDInstanceCustomAttrib2();
	float Z = uView.z;
	vec2 hs = a0.zw * Z;
	float th = a1.y * Z;
	vec2 ext = hs + vec2(th * 0.5 + 2.0);                        // la forma + el trazo + el borde suave
	vec2 lp = p.xy * 2.0 * ext;
	vec2 c = (a0.xy - uView.xy) * Z + uRes.xy * 0.5;
	oVert.lp = lp;
	oVert.hs = hs;
	float sh = mod(a1.x, 2.0);
	float vis = (uCov.x > 0.5 && uCov.w < 0.5) ? covVis(a1.w, floor(a1.x * 0.5)) : 1.0;   // sin Keep, el adorno se va con su palabra
	oVert.par = vec4(sh, th, a1.z, 0.0);
	oVert.col = vec4(a2.rgb, a2.a * vis);
	gl_Position = vec4((c + lp) / uRes.xy * 2.0 - 1.0, 0.0, 1.0);
}
