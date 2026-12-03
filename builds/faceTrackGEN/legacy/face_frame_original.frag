// ============================================================================
//  FACE FRAME  ·  Modo "posicion original"  (con padding ajustable)
//  Para: GLSL TOP en TouchDesigner (pixel shader)
//
//  Dibuja cada cara detectada en su sitio real sobre la imagen, recortada y
//  con un marco de color y grosor configurables. El resto queda en negro o
//  transparente. Permite "agrandar" el recuadro alrededor de la cara (padding)
//  para no recortar tan ceñido.
//
//  ENTRADAS:
//    Input 0 (sTD2DInputs[0]) -> imagen fuente (el feed del Switch / NDI).
//    Input 1 (sTD2DInputs[1]) -> data texture de cajas. Cada texel = 1 cara:
//                                R = X_centro  G = Y_centro  B = Ancho  A = Alto
//                                normalizado 0..1, origen ARRIBA-IZQUIERDA.
//
//  UNIFORMS (pagina "Vectors 1" del GLSL TOP):
//    uColor  -> xyz = color del marco (R,G,B en 0..1)
//    uParams -> x = grosor del marco en PIXELES
//               y = fondo visible: 0 = transparente | 1 = opaco
//               z = atenuacion del fondo (0 = negro, 1 = video a tope)
//               w = (libre)
//    uHead   -> x = proporcion de ALTO del bbox usada desde arriba (1.0 = todo)
//               y = proporcion de ANCHO del bbox, centrada (1.0 = todo)
//               z = PADDING: cuanto agranda la caja (0 = nada, 0.3 = +30%)
//               w = (libre)
// ============================================================================

uniform vec4 uColor;
uniform vec4 uParams;
uniform vec4 uHead;

out vec4 fragColor;

void main()
{
    vec2 res = uTD2DInfos[0].res.zw;

    // UV de TD (origen abajo-izq) -> espacio ARRIBA-IZQ, como el report.
    vec2 p = vec2(vUV.s, 1.0 - vUV.t);

    int n = min(textureSize(sTD2DInputs[1], 0).x, 128);

    // Grosor del marco a espacio normalizado, por eje, para que se vea uniforme.
    vec2 th = vec2(uParams.x) / res;

    // Factor de padding: 1.0 = sin cambio, 1.3 = un 30% mas grande.
    float pad = 1.0 + max(uHead.z, 0.0);

    bool inside = false;
    bool onEdge = false;

    for (int i = 0; i < n; i++)
    {
        vec4 b = texelFetch(sTD2DInputs[1], ivec2(i, 0), 0);
        if (b.z <= 0.0 || b.w <= 0.0) continue;

        vec2 c  = b.xy;
        // Tamano de media-caja aplicando recorte de cabeza (uHead.xy) y padding.
        vec2 hs = vec2(b.z * 0.5 * uHead.y, b.w * 0.5 * uHead.x) * pad;

        // Para el modo cabeza (uHead.x < 1) anclamos arriba; con 1.0 es centrado.
        vec2 lo = c - hs;
        vec2 hi = c + hs;

        if (p.x >= lo.x && p.x <= hi.x && p.y >= lo.y && p.y <= hi.y)
        {
            inside = true;
            bool edgeX = (p.x < lo.x + th.x) || (p.x > hi.x - th.x);
            bool edgeY = (p.y < lo.y + th.y) || (p.y > hi.y - th.y);
            if (edgeX || edgeY) onEdge = true;
        }
    }

    vec2 srcUV = vec2(p.x, 1.0 - p.y);
    vec4 src   = texture(sTD2DInputs[0], srcUV);

    vec4 col;
    if (onEdge)
        col = vec4(uColor.rgb, 1.0);                  // marco
    else if (inside)
        col = vec4(src.rgb, 1.0);                     // cara + padding
    else
        col = vec4(src.rgb * uParams.z, uParams.y);   // fondo

    fragColor = TDOutputSwizzle(col);
}
