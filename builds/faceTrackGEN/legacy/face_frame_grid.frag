// ============================================================================
//  FACE FRAME  ·  Modo "grid / mosaico"  (proporcion correcta, sin huecos)
//  Para: GLSL TOP en TouchDesigner (pixel shader)
//
//  Recoloca cada cara en una celda de una rejilla. Recorta una region con la
//  MISMA proporcion que la celda (centrada en la cara) para llenarla sin
//  deformar ni dejar huecos. Si la cara esta pegada al borde de la imagen,
//  repite el borde en lugar de mostrar negro.
//
//  IMPORTANTE: deja la resolucion de salida de este GLSL TOP heredando del
//  Input 0 (Switch), para que las proporciones cuadren.
//
//  ENTRADAS:
//    Input 0 -> imagen fuente (el Switch / NDI)
//    Input 1 -> data texture de cajas (R=Xc G=Yc B=W A=H, normalizado, top-left)
//
//  UNIFORMS (pagina "Vectors 1"):
//    uColor  -> xyz = color del marco
//    uParams -> x = grosor del marco (px) | y = fondo 0/1 | z = (libre) | w = PADDING
//    uGrid   -> x = COLUMNAS | y = FILAS | z = gap entre celdas (0..0.45) | w = (libre)
// ============================================================================

uniform vec4 uColor;
uniform vec4 uParams;
uniform vec4 uGrid;

out vec4 fragColor;

void main()
{
    vec2 res = uTD2DInfos[0].res.zw;     // resolucion (imagen fuente = salida)
    float W = res.x, H = res.y;

    vec2 p = vec2(vUV.s, 1.0 - vUV.t);   // espacio arriba-izquierda

    int cols = max(int(uGrid.x), 1);
    int rows = max(int(uGrid.y), 1);
    vec2 grid = vec2(float(cols), float(rows));

    int nFaces = min(textureSize(sTD2DInputs[1], 0).x, 128);

    vec2 cellP = p * grid;
    ivec2 cell = ivec2(floor(cellP));
    int cellIdx = cell.y * cols + cell.x;
    vec2 local = fract(cellP);

    vec4 col = vec4(0.0, 0.0, 0.0, uParams.y);   // fondo

    if (cellIdx >= 0 && cellIdx < nFaces && cell.x < cols && cell.y < rows)
    {
        vec4 b = texelFetch(sTD2DInputs[1], ivec2(cellIdx, 0), 0);
        if (b.z > 0.0 && b.w > 0.0)
        {
            float gap = clamp(uGrid.z, 0.0, 0.45);
            vec2 inner = (local - gap) / (1.0 - 2.0 * gap);

            if (all(greaterThanEqual(inner, vec2(0.0))) &&
                all(lessThanEqual(inner, vec2(1.0))))
            {
                // Proporcion de la celda (ancho/alto en pixeles)
                float aspectCell = (W / float(cols)) / (H / float(rows));

                // Media-caja de la cara con padding, en pixeles
                float pad = 1.0 + max(uParams.w, 0.0);
                vec2 hsPx = b.zw * 0.5 * pad * vec2(W, H);

                // Region con la proporcion de la celda que CONTIENE la cara
                float halfHpx = max(hsPx.y, hsPx.x / aspectCell);
                float halfWpx = halfHpx * aspectCell;
                vec2 cropHalf = vec2(halfWpx, halfHpx) / vec2(W, H);

                vec2 c  = b.xy;
                vec2 lo = c - cropHalf;
                vec2 hi = c + cropHalf;

                vec2 srcTL = lo + inner * (hi - lo);
                vec2 srcUV = clamp(vec2(srcTL.x, 1.0 - srcTL.y), 0.0, 1.0);
                vec3 face  = texture(sTD2DInputs[0], srcUV).rgb;

                // Marco: grosor en px -> espacio inner
                vec2 usable = (res / grid) * (1.0 - 2.0 * gap);
                vec2 th = vec2(uParams.x) / usable;
                bool edge = inner.x < th.x || inner.x > 1.0 - th.x ||
                            inner.y < th.y || inner.y > 1.0 - th.y;

                col = edge ? vec4(uColor.rgb, 1.0) : vec4(face, 1.0);
            }
        }
    }

    fragColor = TDOutputSwizzle(col);
}
