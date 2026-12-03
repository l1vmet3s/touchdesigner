// ============================================================================
//  BORDER ONLY  ·  solo los marcos de cada cara (SIN la imagen)
//  Para: GLSL TOP en TouchDesigner (pixel shader)
//
//  Saca unicamente el marco de cada caja de deteccion, sobre fondo NEGRO
//  transparente (premultiplicado), para mezclarlo aparte de las caras y de las
//  lineas en el mixer. Usa el MISMO uHead que face_only.frag para que el marco
//  coincida exactamente con el recorte de la cara (mismo padding, etc.).
//
//  ENTRADAS:
//    Input 0 -> cualquier TOP del tamano del lienzo (el Switch). Solo se usa
//               para la resolucion (para que el grosor sea uniforme en px).
//    Input 1 -> data texture de cajas (R=Xc G=Yc B=W A=H, normalizado, top-left)
//
//  UNIFORMS (pagina "Vectors 1"):
//    uColor  -> xyz = color del marco
//    uParams -> x = grosor del marco en PIXELES | y,z,w = (libres)
//    uHead   -> x = proporcion de ALTO del bbox (1.0 = todo)
//               y = proporcion de ANCHO del bbox (1.0 = todo)
//               z = PADDING (igual que en face_only) | w = (libre)
// ============================================================================

uniform vec4 uColor;
uniform vec4 uParams;
uniform vec4 uHead;

out vec4 fragColor;

void main()
{
    vec2 res = uTD2DInfos[0].res.zw;
    vec2 p   = vec2(vUV.s, 1.0 - vUV.t);

    int n = min(textureSize(sTD2DInputs[1], 0).x, 128);
    vec2 th = vec2(uParams.x) / res;     // grosor px -> normalizado, por eje
    float pad = 1.0 + max(uHead.z, 0.0);

    bool onEdge = false;

    for (int i = 0; i < n; i++)
    {
        vec4 b = texelFetch(sTD2DInputs[1], ivec2(i, 0), 0);
        if (b.z <= 0.0 || b.w <= 0.0) continue;

        vec2 c  = b.xy;
        vec2 hs = vec2(b.z * 0.5 * uHead.y, b.w * 0.5 * uHead.x) * pad;
        vec2 lo = c - hs;
        vec2 hi = c + hs;

        if (p.x >= lo.x && p.x <= hi.x && p.y >= lo.y && p.y <= hi.y)
        {
            bool edgeX = (p.x < lo.x + th.x) || (p.x > hi.x - th.x);
            bool edgeY = (p.y < lo.y + th.y) || (p.y > hi.y - th.y);
            if (edgeX || edgeY) onEdge = true;
        }
    }

    // Premultiplicado: color donde hay marco, negro transparente donde no.
    float a = onEdge ? 1.0 : 0.0;
    fragColor = TDOutputSwizzle(vec4(uColor.rgb * a, a));
}
