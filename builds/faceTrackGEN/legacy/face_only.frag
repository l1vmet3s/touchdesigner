// ============================================================================
//  FACE ONLY  ·  solo las caras recortadas (SIN marco)
//  Para: GLSL TOP en TouchDesigner (pixel shader)
//
//  Saca unicamente las caras recortadas en su posicion, sobre fondo negro o
//  transparente. El marco va en un shader aparte (face_border_only.frag) para
//  poder mezclar ambas capas por separado en el mixer.
//
//  ENTRADAS:
//    Input 0 -> imagen fuente (el Switch / NDI)
//    Input 1 -> data texture de cajas (R=Xc G=Yc B=W A=H, normalizado, top-left)
//
//  UNIFORMS (pagina "Vectors 1"):
//    uParams -> x = (libre) | y = fondo 0=transparente / 1=opaco
//               z = atenuacion del fondo (0=negro, 1=video a tope) | w = (libre)
//    uHead   -> x = proporcion de ALTO del bbox (1.0 = todo)
//               y = proporcion de ANCHO del bbox (1.0 = todo)
//               z = PADDING (0 = ceñido, 0.3 = +30%) | w = (libre)
// ============================================================================

uniform vec4 uParams;
uniform vec4 uHead;

out vec4 fragColor;

void main()
{
    vec2 p = vec2(vUV.s, 1.0 - vUV.t);
    int n = min(textureSize(sTD2DInputs[1], 0).x, 128);

    float pad = 1.0 + max(uHead.z, 0.0);
    bool inside = false;

    for (int i = 0; i < n; i++)
    {
        vec4 b = texelFetch(sTD2DInputs[1], ivec2(i, 0), 0);
        if (b.z <= 0.0 || b.w <= 0.0) continue;

        vec2 c  = b.xy;
        vec2 hs = vec2(b.z * 0.5 * uHead.y, b.w * 0.5 * uHead.x) * pad;
        vec2 lo = c - hs;
        vec2 hi = c + hs;

        if (p.x >= lo.x && p.x <= hi.x && p.y >= lo.y && p.y <= hi.y)
            inside = true;
    }

    vec2 srcUV = vec2(p.x, 1.0 - p.y);
    vec4 src   = texture(sTD2DInputs[0], srcUV);

    vec4 col;
    if (inside)
        col = vec4(src.rgb, 1.0);                      // cara
    else
        col = vec4(src.rgb * uParams.z, uParams.y);    // fondo

    fragColor = TDOutputSwizzle(col);
}
