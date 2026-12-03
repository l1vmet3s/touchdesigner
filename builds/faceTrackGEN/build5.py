# faceTrackGEN — build5: Overlay (imágenes encima de las caras) (fase 4)
# Ejecutar DENTRO del COMP (Text DAT build5 → Run Script) después de build3. Idempotente.
#
#   out5 Overlay  una imagen (PNG con alpha) sobre cada detección, premultiplicada.
#                 Random: cada id tiene su imagen mientras el tracking lo mantenga.
#
# Carga: folder_overlay → ov_loader → ov_fit (cuadrado transparente) → tex_overlay
# (Texture 3D TOP en modo 2D array, una capa por imagen). La carga la hace
# FaceTrackExt.LoadOverlays() escalonada en frames.

comp = me.parent()
DEFAULT_OVERLAYS = ''   # vacío = <Detector Folder>/overlays_demo (FaceTrackExt.OverlayFolder)

def setpar(o, name, val):
	p = getattr(o.par, name, None)
	if p is None:
		print('build5: AVISO, {} no tiene par {}'.format(o.path, name))
		return None
	p.val = val
	return p

def setexpr(o, name, expr):
	p = getattr(o.par, name, None)
	if p is None:
		print('build5: AVISO, {} no tiene par {}'.format(o.path, name))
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
	o.viewer = True
	return o

if comp.op('shape_lib') is None:
	raise RuntimeError('build5: falta shape_lib, ejecuta build3 primero')

# --- conservar los valores del usuario al reconstruir páginas -----------------
def snapshot(pages, skip=()):
	saved = {}
	for pg in comp.customPages:
		if pg.name in pages:
			for p in pg.pars:
				if p.readOnly or p.style == 'Pulse' or p.name in skip:
					continue
				saved[p.name] = (p.mode, p.expr, p.val)
	return saved

def restore(saved):
	for name, (mode, expr, val) in saved.items():
		p = getattr(comp.par, name, None)
		if p is None:
			continue
		try:
			if mode == ParMode.EXPRESSION:
				p.expr = expr
				p.mode = mode
			elif p.isMenu and str(val) not in p.menuNames:
				print('restore: %s=%r ya no es válido, queda %r' % (name, val, p.val))
			else:
				p.val = val
		except Exception as e:
			print('restore: AVISO', name, e)

# ---------------------------------------------------------------------------
# 1. Parámetros
# ---------------------------------------------------------------------------
saved = snapshot(('Overlay', 'Augment'))
for pg in list(comp.customPages):
	if pg.name in ('Overlay', 'Augment'):
		pg.destroy()

def num(page, kind, name, label, default, lo, hi, clamp=(True, True)):
	p = (page.appendFloat if kind == 'f' else page.appendInt)(name, label=label)[0]
	p.default = p.val = default
	p.normMin, p.normMax = lo, hi
	p.min, p.max = lo, hi
	p.clampMin, p.clampMax = clamp
	return p

pg = comp.appendCustomPage('Overlay')
p = pg.appendToggle('Overlay', label='Enable')[0]; p.default = p.val = True
# Mode: Images = PNG de la carpeta (una por cara); Pixelate = la cara pixelada (con la forma de Shape);
# Solid = una forma de color (Rectangle, Circle, Cross, X) que la tapa. Scale / Jitter / Opacity valen
# para los tres.
p = pg.appendMenu('Overlaymode', label='Mode')[0]
p.menuNames, p.menuLabels = ['images', 'pixelate', 'solid'], ['Images (folder)', 'Pixelate', 'Solid Shape']
p.default = p.val = 'images'
p = pg.appendFolder('Overlayfolder', label='Image Folder')[0]; p.default = p.val = DEFAULT_OVERLAYS
pg.appendPulse('Reloadoverlays', label='Reload Images')
p = pg.appendMenu('Overlaysel', label='Selection')[0]
p.menuNames, p.menuLabels = ['random', 'fixed'], ['Random per id', 'Fixed']
p.default = p.val = 'random'
num(pg, 'i', 'Overlayindex', 'Fixed Index', 0, 0, 63)
num(pg, 'f', 'Overlayscale', 'Scale', 1.0, 0.1, 3.0, (True, False))
p = pg.appendToggle('Overlayaspect', label='Keep Image Aspect')[0]; p.default = p.val = True
num(pg, 'f', 'Overlayjitter', 'Rotation Jitter (deg)', 0.0, 0.0, 45.0, (True, False))
num(pg, 'f', 'Overlayopacity', 'Opacity', 1.0, 0.0, 1.0)
num(pg, 'f', 'Pixelsize', 'Pixel Size (px)', 16.0, 2.0, 80.0, (True, False))
p = pg.appendMenu('Solidshape', label='Solid Shape')[0]
p.menuNames, p.menuLabels = ['rect', 'circle', 'cross', 'x'], ['Rectangle', 'Circle', 'Cross', 'X']
p.default = p.val = 'rect'
for sub, v in zip(pg.appendRGB('Solidcolor', label='Solid Color'), (0.0, 0.0, 0.0)):
	sub.default = sub.val = v
num(pg, 'f', 'Solidthick', 'Cross / X Thickness', 0.25, 0.05, 1.0)
p = pg.appendMenu('Overlayres', label='Image Resolution')[0]
p.menuNames, p.menuLabels = ['128', '256', '512'], ['128 px', '256 px', '512 px']
p.default = p.val = '256'
for name, label, kind in (('Overlaycount', 'Images Loaded', 'i'), ('Overlaystatus', 'Load Status', 's')):
	p = (pg.appendInt if kind == 'i' else pg.appendStr)(name, label=label)[0]
	p.readOnly = True
for name in ('Overlayfolder', 'Overlaysel', 'Overlayindex', 'Overlayaspect', 'Overlayres'):
	comp.par[name].enableExpr = "me.par.Overlaymode == 'images'"
comp.par.Pixelsize.enableExpr = "me.par.Overlaymode == 'pixelate'"
for name in ('Solidshape', 'Solidcolorr', 'Solidcolorg', 'Solidcolorb'):
	comp.par[name].enableExpr = "me.par.Overlaymode == 'solid'"
comp.par.Solidthick.enableExpr = "me.par.Overlaymode == 'solid' and me.par.Solidshape in ('cross', 'x')"

pg = comp.appendCustomPage('Augment')
# Augment: agranda cada cara en su sitio: su forma se dibuja Amount × la caja y la imagen de dentro se
# amplía lo mismo; borde, relleno, Corners, overlay y etiquetas siguen a la cara aumentada.
# Las caras más grandes quedan encima.
p = pg.appendToggle('Augment', label='Enable')[0]; p.default = p.val = False
num(pg, 'f', 'Augamount', 'Amount', 1.6, 1.0, 4.0, (True, False))
restore(saved)

order = ['Detector', 'Output', 'Shape', 'Borders', 'Lines', 'Labels', 'Overlay', 'Augment', 'Grid', 'Transport', 'Status']
try:
	comp.sortCustomPages(*[n for n in order if n in [pg.name for pg in comp.customPages]])
except Exception as e:
	print('build5: AVISO, no pude ordenar páginas:', e)
print('build5: parámetros OK')

# ---------------------------------------------------------------------------
# 2. Cadena de carga
# ---------------------------------------------------------------------------
fo = make(folderDAT, 'folder_overlay', 1550, 1050)
setexpr(fo, 'rootfolder', "parent().OverlayFolder()")
setpar(fo, 'type', 'files')
setpar(fo, 'allextensions', False)
setpar(fo, 'imageextensions', True)
setpar(fo, 'subfolders', False)

ld = make(moviefileinTOP, 'ov_loader', 1550, 900)
setpar(ld, 'premultrgbbyalpha', 'on')      # PNG con alpha recto → premultiplicado

fit = make(fitTOP, 'ov_fit', 1725, 900)
fit.inputConnectors[0].connect(ld)
setpar(fit, 'fit', 'fitbest')
setpar(fit, 'outputresolution', 'custom')
setexpr(fit, 'resolutionw', "int(parent().par.Overlayres.eval())")
setexpr(fit, 'resolutionh', "int(parent().par.Overlayres.eval())")
for ch in 'rgba':
	setpar(fit, 'bgcolor' + ch, 0)
setpar(fit, 'format', 'rgba8fixed')

tx = make(texture3dTOP, 'tex_overlay', 1900, 900)
tx.inputConnectors[0].connect(fit)
setpar(tx, 'type', 'texture2darray')
setpar(tx, 'replacesingle', True)    # escribe en replaceindex; la extensión la congela (active off)
setpar(tx, 'cachesize', 1)

# ---------------------------------------------------------------------------
# 3. Shader
# ---------------------------------------------------------------------------
# v2: quads instanciados (uno por cara) en un Render TOP en vez de un GLSL que recorría todas las
# caras en cada píxel: solo cuestan los píxeles de las imágenes; las posteriores quedan encima.
OV_V = '''// overlay (vertex): un quad por cara con su imagen (capa de tex_overlay), escalado y girado (jitter
// por id); en px arriba-izq, gl_Position directo en clip
uniform sampler2D sBoxes;
uniform vec4 uRes;
uniform vec4 uShape;
uniform vec4 uOverlay;      // x = escala, y = opacidad, z = jitter (grados), w = mantener aspecto
uniform vec4 uOverlaySel;   // x = 0 random / 1 fijo, y = índice fijo, z = nº de imágenes, w = enable
uniform vec4 uOvMode;       // x = modo (0 images, 1 pixelate, 2 solid)
uniform vec4 uAug;          // x = factor de Augment
uniform vec4 uOvShuf;       // x = turno de Shuffle Overlays (0 = la de siempre; build9)
out vec2 vUVo;
out vec2 vL;                // px desde el centro, en el espacio de la imagen (girado con el jitter)
flat out vec2 vH;           // semitamaño px
flat out float vLayer;
flat out float vId;
''' + comp.op('shape_core').text + '''
void main()
{
	int i = TDInstanceID();
	vec4 b = texelFetch(sBoxes, ivec2(i, 0), 0);
	float id = texelFetch(sBoxes, ivec2(i, 1), 0).x;
	int cnt = int(uOverlaySel.z + 0.5);
	int mode = int(uOvMode.x + 0.5);
	vUVo = vec2(0.0); vL = vec2(0.0); vH = vec2(1.0); vLayer = 0.0; vId = id;
	if (b.z <= 0.0 || b.w <= 0.0 || uOverlaySel.w < 0.5 || (mode == 0 && cnt < 1)) { gl_Position = vec4(2.0, 2.0, 2.0, 1.0); return; }
	vec2 c = b.xy * uRes.xy;
	vec2 hs = b.zw * 0.5 * uRes.xy * (1.0 + max(uShape.z, 0.0));
	if (uShape.w > 0.5) hs = vec2(max(hs.x, hs.y));
	vec2 h = hs * max(uOverlay.x, 0.01) * max(uAug.x, 0.01);
	if (mode == 0 && uOverlay.w > 0.5) h = vec2(max(h.x, h.y));    // imagen cuadrada: no se deforma
	float ang = radians((Rand01(id, 0xA7u) - 0.5) * 2.0 * uOverlay.z);
	vec3 P0 = TDPos();
	vec2 l = vec2(P0.x, -P0.y) * 2.0 * h;                             // en el espacio de la imagen
	float cs = cos(ang), sn = sin(ang);
	vec2 q = vec2(cs * l.x - sn * l.y, sn * l.x + cs * l.y);         // girada al cuadro (px, y abajo)
	vUVo = l / h * 0.5 + 0.5;
	vL = l;
	vH = h;
	vLayer = float((uOverlaySel.x > 0.5) ? clamp(int(uOverlaySel.y + 0.5), 0, max(cnt - 1, 0)) : PickFor(id + uOvShuf.x * 9973.0, 0x0Fu, max(cnt, 1)));
	vec2 px = c + q;
	gl_Position = vec4(px.x / uRes.x * 2.0 - 1.0, 1.0 - px.y / uRes.y * 2.0, 0.0, 1.0);
}
'''
OV_P = '''// overlay (pixel): Images = capa de la textura array; Pixelate = in1 muestreado en una rejilla de
// Pixel Size px, recortado con la forma de la cara; Solid = Rectangle / Circle / Cross / X de color.
// Todo × opacidad (premultiplicado).
uniform sampler2DArray sOv;
uniform sampler2D sSrc;
uniform vec4 uRes;
uniform vec4 uShape;
uniform vec4 uOverlay;
uniform vec4 uOvMode;      // x = modo, y = Pixel Size px, z = forma sólida (0 rect, 1 circle, 2 cross, 3 x), w = grosor
uniform vec4 uSolid;       // rgb = Solid Color
in vec2 vUVo;
in vec2 vL;
flat in vec2 vH;
flat in float vLayer;
flat in float vId;
out vec4 oFragColor;
''' + comp.op('shape_core').text + '''
float SdBox(vec2 p, vec2 b) { vec2 d = abs(p) - b; return length(max(d, 0.0)) + min(max(d.x, d.y), 0.0); }
float SdSeg(vec2 p, vec2 a, vec2 b) { vec2 pa = p - a, ba = b - a; return length(pa - ba * clamp(dot(pa, ba) / dot(ba, ba), 0.0, 1.0)); }
void main()
{
	int mode = int(uOvMode.x + 0.5);
	float op = clamp(uOverlay.y, 0.0, 1.0);
	vec4 s;
	if (mode == 0)
		s = texture(sOv, vec3(vUVo.x, 1.0 - vUVo.y, vLayer));
	else if (mode == 1)
	{
		float ps = max(uOvMode.y, 1.0);
		vec2 q = (floor(gl_FragCoord.xy / ps) + 0.5) * ps;          // rejilla fija de la pantalla
		vec4 c = texture(sSrc, q / uRes.xy);
		float a = clamp(0.5 - SdShape(vL, vH, ShapeFor(vId)), 0.0, 1.0);
		s = vec4(c.rgb * a, a);
	}
	else
	{
		int k = int(uOvMode.z + 0.5);
		float th = max(uOvMode.w, 0.01) * min(vH.x, vH.y) * 0.5;
		float d;
		if (k == 0) d = SdBox(vL, vH);
		else if (k == 1) d = (length(vL / vH) - 1.0) * min(vH.x, vH.y);
		else if (k == 2) d = min(SdBox(vL, vec2(vH.x, th)), SdBox(vL, vec2(th, vH.y)));
		else d = min(SdSeg(vL, -vH, vH), SdSeg(vL, vec2(-vH.x, vH.y), vec2(vH.x, -vH.y))) - th;
		float a = clamp(0.5 - d, 0.0, 1.0);
		s = vec4(uSolid.rgb * a, a);
	}
	s *= op;
	if (s.a < 0.002) discard;
	oFragColor = TDOutputSwizzle(s);
}
'''
for old in ('glsl_overlay', 'glsl_overlay_pixel', 'glsl_overlay_info'):
	o = comp.op(old)
	if o is not None:
		o.destroy()
dv = make(textDAT, 'ov_vertex', 2075, 1200)
dv.par.language = 'glsl'
dv.text = OV_V
dp = make(textDAT, 'ov_pixel', 2250, 1200)
dp.par.language = 'glsl'
dp.text = OV_P
P = 'parent().par.'
# Menús con .eval() (siempre crea dependencia); .menuIndex podía quedarse en caché
SHAPE_X = "%r.index(parent().par.Shape.eval()) - 1" % list(comp.par.Shape.menuNames)
m = make(glslMAT, 'ov_mat', 2075, 1050)
setpar(m, 'vdat', dv.name)
setpar(m, 'pdat', dp.name)
setpar(m, 'blending', True)                       # premultiplicado: one / 1 − alpha
setpar(m, 'srcblend', 'one')
setpar(m, 'destblend', 'omsa')
setpar(m, 'depthtest', False)
setpar(m, 'depthwriting', False)
setpar(m, 'cullface', 'neither')
m.seq.sampler.numBlocks = 3
setpar(m, 'sampler0name', 'sBoxes')
setpar(m, 'sampler0top', 'null_boxes')
setpar(m, 'sampler1name', 'sOv')
setpar(m, 'sampler1top', 'tex_overlay')
setpar(m, 'sampler2name', 'sSrc')
setpar(m, 'sampler2top', 'in1')
setpar(m, 'sampler1filter', 'mipmaplinear')        # como el GLSL de la v1: sin dientes al reducir
unis = [('uRes', ("op('in1').width", "op('in1').height", None, None)),
		('uShape', (SHAPE_X, P + 'Corner', P + 'Padding', 'float(' + P + 'Square)')),
		('uOverlay', (P + 'Overlayscale', P + 'Overlayopacity', P + 'Overlayjitter', 'float(' + P + 'Overlayaspect)')),
		('uOverlaySel', ("1.0 if parent().par.Overlaysel.eval() == 'fixed' else 0.0",
						 P + 'Overlayindex', P + 'Overlaycount', 'float(' + P + 'Overlay)')),
		('uOvMode', ("['images', 'pixelate', 'solid'].index(parent().par.Overlaymode.eval())", P + 'Pixelsize',
					 "['rect', 'circle', 'cross', 'x'].index(parent().par.Solidshape.eval())", P + 'Solidthick')),
		('uSolid', (P + 'Solidcolorr', P + 'Solidcolorg', P + 'Solidcolorb', None)),
		('uAug', ('parent().par.Augamount.eval() if parent().par.Augment.eval() else 1.0', None, None, None)),
		('uOvShuf', ('0.0', None, None, None))]
m.seq.vec.numBlocks = len(unis)
for i, (uname, exprs) in enumerate(unis):
	setpar(m, 'vec%dname' % i, uname)
	for cn, e in zip('xyzw', exprs):
		pv = getattr(m.par, 'vec%dvalue%s' % (i, cn))
		pv.mode = ParMode.CONSTANT
		pv.val = 0
		if e is not None:
			setexpr(m, 'vec%dvalue%s' % (i, cn), e)
for d_ in list(m.docked):
	d_.destroy()
geo = make(geometryCOMP, 'ov_geo', 2250, 1050)
for o in list(geo.children):
	if o.name != 'quad':
		o.destroy()
q = geo.op('quad') or geo.create(rectangleSOP, 'quad')
q.render = q.display = True
setpar(geo, 'material', 'ov_mat')
setpar(geo, 'instancing', True)
setpar(geo, 'instancecountmode', 'manual')
setexpr(geo, 'numinstances', "op('null_boxes').width if parent().par.Overlay.eval() and (parent().par.Overlaymode.eval() != 'images' or parent().par.Overlaycount.eval() > 0) else 0")
g = make(renderTOP, 'ov_render', 2075, 900)
setpar(g, 'camera', 'cam_lines')                  # el MAT escribe clip directamente
setpar(g, 'geometry', 'ov_geo')
setpar(g, 'lights', '')
setpar(g, 'antialias', 'aa1')
for ch in 'rgba':
	setpar(g, 'bgcolor' + ch, 0)
setpar(g, 'outputresolution', 'custom')
setexpr(g, 'resolutionw', "op('in1').width")
setexpr(g, 'resolutionh', "op('in1').height")
setpar(g, 'format', 'rgba16float')
info = make(infoDAT, 'ov_mat_info', 2425, 1050)
setpar(info, 'op', 'ov_mat')

# Augment ya no es una capa aparte: agranda la propia cara (MorphBox, Corners, overlay, etiquetas).
for old in ('aug_vertex', 'aug_pixel', 'aug_mat', 'aug_geo', 'aug_render', 'aug_mat_info'):
	o = comp.op(old)
	if o is not None:
		o.destroy()

# ov_render lo compone build8 (una sola imagen); fuera la salida suelta de la v1
for old in ('null_overlay', 'out5'):
	o = comp.op(old)
	if o is not None:
		o.destroy()

# Que la extensión recargue con la cadena ya creada.
try:
	comp.ext.FaceTrackExt.LoadOverlays()
except Exception as e:
	print('build5: AVISO, no pude lanzar la carga:', e)
print('build5: hecho')
