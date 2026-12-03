// ============================================================================
//  FACE LINES  ·  estilo "Plexus"
//  Para: GLSL TOP en TouchDesigner (pixel shader)
//
//  Dibuja una linea entre cada par de caras que esten lo bastante cerca (a menos
//  de la distancia uLine.y). Todas las lineas con la MISMA opacidad (uLine.z).
//  Pensado para componerse con las caras del modo "posicion original" (Add o Over).
//
//  El color sale "premultiplicado": donde no hay linea queda NEGRO (no solo
//  transparente), para que se vea bien tanto en el visor como al componer.
//
//  ENTRADAS:
//    Input 0 -> cualquier TOP del tamano del lienzo (p.ej. el Switch).
//               SOLO se usa para conocer la resolucion y la proporcion.
//    Input 1 -> data texture de cajas (R=Xc G=Yc B=W A=H, normalizado, top-left).
//
//  UNIFORMS (pagina "Vectors 1"):
//    uColor -> xyz = color de las lineas
//    uLine  -> x = grosor de la linea en PIXELES
//              y = distancia maxima de conexion (fraccion 0..1; mayor = mas lineas)
//              z = opacidad global (0..1)
//              w = (libre)
// ============================================================================

uniform vec4 uColor;
uniform vec4 uLine;

out vec4 fragColor;

const int MAXN = 64;

void main()
{
    vec2 res = uTD2DInfos[0].res.zw;
    float aspect = res.x / res.y;

    vec2 p  = vec2(vUV.s, 1.0 - vUV.t);
    vec2 pa = vec2(p.x * aspect, p.y);

    int n = min(textureSize(sTD2DInputs[1], 0).x, MAXN);

    vec2 pos[MAXN];
    int cnt = 0;
    for (int i = 0; i < n; i++)
    {
        vec4 b = texelFetch(sTD2DInputs[1], ivec2(i, 0), 0);
        if (b.z > 0.0 && b.w > 0.0)
            pos[cnt++] = vec2(b.x * aspect, b.y);
    }

    float lineW = (uLine.x * 0.5) / res.y;
    float aa    = 1.0 / res.y;
    float maxD  = max(uLine.y, 0.0001);

    float alpha = 0.0;
    for (int i = 0; i < cnt; i++)
    {
        for (int j = i + 1; j < cnt; j++)
        {
            float dij = distance(pos[i], pos[j]);
            if (dij > maxD) continue;

            vec2 e = pos[j] - pos[i];
            float t = clamp(dot(pa - pos[i], e) / max(dot(e, e), 1e-6), 0.0, 1.0);
            float dseg = distance(pa, pos[i] + t * e);

            float edge = 1.0 - smoothstep(lineW, lineW + aa, dseg);
            alpha = max(alpha, edge);
        }
    }

    alpha *= clamp(uLine.z, 0.0, 1.0);

    // Premultiplicado: fondo NEGRO donde no hay linea, color donde si la hay.
    vec3 rgb = uColor.rgb * alpha;
    fragColor = TDOutputSwizzle(vec4(rgb, alpha));
}
