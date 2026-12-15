// deco_mat: adornos de los destacados (Pill, Underline, Oval), un rectángulo por adorno con su forma por distancia en el pixel shader.
// Custom attrib 0 = (x, y del centro en px del lienzo, semiancho, semialto), 1 = (forma 0 rect. redondeado / 1 elipse en trazo,
// grosor del trazo en px, redondeo 0..1, -), 2 = color RGBA.
uniform vec4 uRes;       // xy = lienzo (px)
uniform vec4 uView;      // xy = centro de la vista (px del lienzo), z = zoom

out Vertex {
	vec2 lp;
	flat vec2 hs;
	flat vec4 par;
	flat vec4 col;
} oVert;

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
	oVert.par = vec4(a1.x, th, a1.z, 0.0);
	oVert.col = a2;
	gl_Position = vec4((c + lp) / uRes.xy * 2.0 - 1.0, 0.0, 1.0);
}
