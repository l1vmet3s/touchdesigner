# faceTrackGEN — build8: imagen única y salidas (v2)
# Ejecutar DENTRO del COMP (Text DAT build8 → Run Script) después de build7. Idempotente.
# Orden de reconstrucción: build1 → build2 → build3 → build4 → build5 → build7 → build8 → build6 (export).
#
#   glsl_image (GLSL Multi): vídeo → líneas → caras → relleno / borde → Corners-Crosshair → overlay →
#   etiquetas (Augment agranda la propia cara en MorphBox), con el morph de Output → Layout (0 = posición real → 1 = Grid). Lee el mapa de caras
#   (fmap_main) una vez por píxel. Las capas apagadas pasan a un Constant de 1 px (no cocinan).
#
#   out1 Image  (TOP)  la composición, o Preview (vídeo + cajas del detector) con View = Preview
#   out2 Faces  (CHOP) una muestra por cara: xc yc w h (0..1, origen arriba-izq) id conf slot
#   out3 Status (CHOP) Count, Fps, Latency

comp = me.parent()

def setpar(o, name, val):
	p = getattr(o.par, name, None)
	if p is None:
		print('build8: AVISO, {} no tiene par {}'.format(o.path, name))
		return None
	try:
		p.val = val
	except Exception as e:
		print('build8: AVISO, {}.{} = {!r}: {}'.format(o.path, name, val, e))
	return p

def setexpr(o, name, expr):
	p = getattr(o.par, name, None)
	if p is None:
		print('build8: AVISO, {} no tiene par {}'.format(o.path, name))
		return
	p.expr = expr
	p.mode = ParMode.EXPRESSION

def make(optype, name, x, y):
	o = comp.op(name)
	if o is not None and o.OPType != optype.__name__:
		o.destroy()
		o = None
	if o is None:
		o = comp.create(optype, name)
	o.nodeX, o.nodeY = x, y
	return o

P = 'parent().par.'
SHAPES = list(comp.par.Shape.menuNames)
SHAPE_U = ('uShape', ("%r.index(parent().par.Shape.eval()) - 1" % SHAPES, P + 'Corner', P + 'Padding', 'float(' + P + 'Square)'))
BORDER_EN = "float(%sBorders.eval() and %sBorderstyle.eval() == 'outline')" % (P, P)
KEEP = "%sLayout.eval() < 0.999" % P                  # en el Grid del todo, lo de la posición real no se ve

none = make(constantTOP, 'none_1px', 1900, 1500)
setpar(none, 'outputresolution', 'custom')
setpar(none, 'resolutionw', 1)
setpar(none, 'resolutionh', 1)
for c_ in ('colorr', 'colorg', 'colorb', 'alpha'):
	setpar(none, c_, 0.0)

def sw(name, src, cond, x, y):
	s = make(switchTOP, name, x, y)
	s.inputConnectors[0].connect(none)
	s.inputConnectors[1].connect(src)
	setexpr(s, 'index', 'int(%s)' % cond)
	return s

lines_sw = sw('lines_sw', comp.op('null_lines'), "%sLines.eval() and %s" % (P, KEEP), 2075, 1500)
hud_sw = sw('hud_sw', comp.op('bhud_render'), "%sBorders.eval() and %sBorderstyle.eval() != 'outline' and %s" % (P, P, KEEP), 2075, 1350)
ov_sw = sw('ov_sw', comp.op('ov_render'), "%sOverlay.eval() and (%sOverlaymode.eval() != 'images' or %sOverlaycount.eval() > 0) and %s" % (P, P, P, KEEP), 2075, 1200)
if comp.op('aug_sw') is not None:                  # Augment ya no es una capa aparte
	comp.op('aug_sw').destroy()
lab_sw = sw('lab_sw', comp.op('null_labels'), "%sLabels.eval() != 'off' and %s" % (P, KEEP), 2075, 1050)

IMAGE = '''// glsl_image: la imagen de faceTrackGEN. Cada cara viaja de su caja (Layout 0) a su celda (Layout 1).
// Entradas: 0 = in1, 1 = null_boxes, 2 = líneas, 3 = fmap_main (índice de la cara más cercana +
// distancia, ya en el morph), 4 = Corners / Crosshair, 5 = overlay, 6 = etiquetas (premultiplicados)
uniform vec4 uShape;
uniform vec4 uGrid;         // x = columnas, y = filas, z = gap, w = Layout
uniform vec4 uGrid2;        // x = grosor del borde (encoge la celda)
uniform vec4 uBorder;       // x = grosor px, y = opacidad, z = contorno (Borders y Style Outline)
uniform vec4 uBorderColor;  // rgb
uniform vec4 uFill;         // rgb + alpha
uniform vec4 uMix;          // x = vídeo de fondo, y = opacidad de las caras (0 = Faces off)
out vec4 fragColor;
''' + comp.op('morph_fn').text + '''
vec4 Over(vec4 top, vec4 dst)       // premultiplicado
{
	return top + dst * (1.0 - top.a);
}

void main()
{
	vec2 res = uTD2DInfos[0].res.zw;
	vec2 p = vec2(vUV.s, 1.0 - vUV.t) * res;
	float t = smoothstep(0.0, 1.0, clamp(uGrid.w, 0.0, 1.0));
	float bw = (uBorder.z > 0.5) ? max(uBorder.x, 0.0) : 0.0;

	float bestD = 1e9;
	vec3 bestCol = vec3(0.0);
	float bestFade = 0.0;
	vec4 m = texelFetch(sTD2DInputs[3], ivec2(gl_FragCoord.xy), 0);
	if (m.r > 0.5)
	{
		int i = int(m.r - 0.5);
		vec4 b = texelFetch(sTD2DInputs[1], ivec2(i, 0), 0);
		float slot = texelFetch(sTD2DInputs[1], ivec2(i, 1), 0).z;
		vec2 ca, ha, c, h, crop;
		MorphBox(b, slot, res, t, ca, ha, c, h, crop, bestFade);
		bestD = m.g;
		vec2 src = ca + ((p - c) / h) * crop;
		vec2 uv = clamp(vec2(src.x / res.x, 1.0 - src.y / res.y), 0.0, 1.0);
		bestCol = texture(sTD2DInputs[0], uv).rgb;
	}

	float inside = 1.0 - smoothstep(-0.5, 0.5, bestD);
	float ring = (bw > 0.0) ? smoothstep(-0.5, 0.5, bestD) * (1.0 - smoothstep(bw - 0.5, bw + 0.5, bestD)) : 0.0;

	float keep = 1.0 - t;                                   // lo de la posición real se apaga hacia el Grid
	vec4 col = vec4(texture(sTD2DInputs[0], vUV.st).rgb, 1.0) * clamp(uMix.x, 0.0, 1.0) * keep;
	col = Over(texture(sTD2DInputs[2], vUV.st) * keep, col);
	float fa = inside * bestFade * clamp(uMix.y, 0.0, 1.0);
	col = Over(vec4(bestCol * fa, fa), col);
	float fl = clamp(uFill.a, 0.0, 1.0) * inside * bestFade;
	col = Over(vec4(uFill.rgb * fl, fl), col);
	float ra = ring * clamp(uBorder.y, 0.0, 1.0) * bestFade;
	col = Over(vec4(uBorderColor.rgb * ra, ra), col);
	col = Over(texture(sTD2DInputs[4], vUV.st) * keep, col);
	col = Over(texture(sTD2DInputs[5], vUV.st) * keep, col);
	col = Over(texture(sTD2DInputs[6], vUV.st) * keep, col);
	fragColor = TDOutputSwizzle(col);
}
'''
d = make(textDAT, 'glsl_image_pixel', 2250, 1500)
d.par.language = 'glsl'
d.text = IMAGE
g = make(glslmultiTOP, 'glsl_image', 2250, 1350)
while len(g.inputs) > 7:                          # quitar la entrada 7 (Augment aparte, ya no existe)
	g.inputConnectors[7].disconnect()
for k, src in enumerate((comp.op('in1'), comp.op('null_boxes'), lines_sw, comp.op('null_fmap_main'), hud_sw, ov_sw, lab_sw)):
	g.inputConnectors[k].connect(src)
setpar(g, 'pixeldat', d.name)
setpar(g, 'format', 'rgba16float')
unis = [SHAPE_U,
		('uGrid', (P + 'Columns', P + 'Rows', P + 'Gap', P + 'Layout')),
		('uGrid2', ("%sBorderwidth.eval() if (%s) else 0.0" % (P, BORDER_EN), None, None, None)),
		('uBorder', (P + 'Borderwidth', P + 'Borderopacity', BORDER_EN, None)),
		('uBorderColor', (P + 'Bordercolorr', P + 'Bordercolorg', P + 'Bordercolorb', None)),
		('uFill', (P + 'Fillcolorr', P + 'Fillcolorg', P + 'Fillcolorb', P + 'Fillcolora')),
		('uMix', (P + 'Background', "%sFacesopacity.eval() if %sFaces.eval() else 0.0" % (P, P), None, None)),
		('uAug', ('parent().par.Augamount.eval() if parent().par.Augment.eval() else 1.0', None, None, None))]
g.seq.vec.numBlocks = len(unis)
for i, (uname, exprs) in enumerate(unis):
	setpar(g, 'vec%dname' % i, uname)
	for cn, e in zip('xyzw', exprs):
		pv = getattr(g.par, 'vec%dvalue%s' % (i, cn))
		pv.mode = ParMode.CONSTANT
		pv.val = 0
		if e is not None:
			setexpr(g, 'vec%dvalue%s' % (i, cn), e)
for d_ in list(g.docked):
	if d_ is not d:
		d_.destroy()
info = make(infoDAT, 'glsl_image_info', 2425, 1500)
setpar(info, 'op', 'glsl_image')
ni = make(nullTOP, 'null_image', 2250, 1200)
ni.inputConnectors[0].connect(g)

# View: Composite / Preview (el preview solo cocina si se elige)
vs = make(switchTOP, 'view_sw', 2425, 1200)
vs.inputConnectors[0].connect(ni)
vs.inputConnectors[1].connect(comp.op('preview'))
setexpr(vs, 'index', "int(%sView.eval() == 'preview')" % P)

fc = make(dattoCHOP, 'faces_chop', 2250, 1050)
setpar(fc, 'dat', 'table_faces')
setpar(fc, 'output', 'chanpercol')
setpar(fc, 'firstrow', 'names')
setpar(fc, 'firstcolumn', 'values')
nfc = make(nullCHOP, 'null_faces_chop', 2425, 1050)
nfc.inputConnectors[0].connect(fc)

# salidas: solo 3 (antes 11)
for o in list(comp.children):
	if o.OPType in ('outTOP', 'outCHOP', 'outDAT') and o.name not in ('out1', 'out2', 'out3'):
		o.destroy()
for name, t_, src, label, x, y in (('out1', outTOP, vs, 'Image', 2600, 1200),
								   ('out2', outCHOP, nfc, 'Faces', 2600, 1050),
								   ('out3', outCHOP, comp.op('null_data'), 'Status', 2600, 900)):
	o = make(t_, name, x, y)
	o.inputConnectors[0].connect(src)
	o.par.label = label
comp.par.opviewer = './out1'
print('build8: hecho')
