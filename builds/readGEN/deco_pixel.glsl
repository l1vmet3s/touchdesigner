// deco_mat: cobertura por distancia con signo (px de pantalla); salida premultiplicada.
in Vertex {
	vec2 lp;
	flat vec2 hs;
	flat vec4 par;
	flat vec4 col;
} iVert;

out vec4 oFragColor;

float sdRoundBox(vec2 p, vec2 b, float r)
{
	vec2 q = abs(p) - b + vec2(r);
	return length(max(q, vec2(0.0))) + min(max(q.x, q.y), 0.0) - r;
}

void main()
{
	TDCheckDiscard();
	float cov;
	if (iVert.par.x < 0.5) {
		float r = clamp(iVert.par.z, 0.0, 1.0) * min(iVert.hs.x, iVert.hs.y);
		float d = sdRoundBox(iVert.lp, iVert.hs, r);
		cov = clamp(0.5 - d, 0.0, 1.0);
	} else {
		vec2 h = max(iVert.hs, vec2(0.5));
		float k0 = length(iVert.lp / h);
		float k1 = length(iVert.lp / (h * h));
		float d = k1 > 1e-6 ? k0 * (k0 - 1.0) / k1 : -min(h.x, h.y);   // distancia aproximada a la elipse
		cov = clamp(iVert.par.y * 0.5 - abs(d) + 0.5, 0.0, 1.0);
	}
	float a = cov * iVert.col.a;
	if (a <= 0.0005) discard;
	oFragColor = TDOutputSwizzle(vec4(iVert.col.rgb * a, a));
}
