// glyph_mat: alfa del glifo = mezcla de bitmap y SDF × color; salida premultiplicada.
uniform sampler2D sAtlas0;
uniform sampler2D sSdf;
uniform sampler2D sAtlas1;
uniform sampler2D sSdf1;
uniform vec4 uFont;
uniform vec4 uSdf;
uniform vec4 uSdf1;

in Vertex {
	vec2 uv;
	vec2 sp;
	flat vec2 so;
	float sk;
	vec4 col;
	flat float vv;
	flat float mx;
} iVert;

out vec4 oFragColor;

void main()
{
	TDCheckDiscard();
	bool v1 = iVert.vv > 0.5;
	float a = v1 ? texture(sAtlas1, iVert.uv).a : texture(sAtlas0, iVert.uv).a;
	if (iVert.mx > 0.0) {
		vec2 sp = clamp(iVert.sp, iVert.so + 1.0, iVert.so + uFont.z - 1.0);   // sin sangrar a la celda vecina
		float r = v1 ? texture(sSdf1, sp / uSdf1.xy).r : texture(sSdf, sp / uSdf.xy).r;
		float d = (r - 0.5) * 2.0 * uFont.w;                                    // px del atlas SDF, + = dentro
		float ad = clamp(d * iVert.sk + 0.5, 0.0, 1.0);
		a = mix(a, ad, iVert.mx);
	}
	a *= iVert.col.a;
	if (a <= 0.0005) discard;
	oFragColor = TDOutputSwizzle(vec4(iVert.col.rgb * a, a));
}
