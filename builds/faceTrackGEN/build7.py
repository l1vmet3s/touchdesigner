# faceTrackGEN — build7: Labels (v2, fase 2)
# Ejecutar DENTRO del COMP (Text DAT build7 → Run Script) después de build5. Idempotente; conserva el panel.
# Orden de reconstrucción: build1 → build2 → build3 → build4 → build5 → build7 → build6 (export).
#
#   etiqueta por cara (ID, Text, ID + Text, Confidence) con pastilla opcional; build8 la compone
#   labels_util.write (exec_labels, Frame Start) → labels_spec → labels_txt (Text TOP, Spec DAT)
#                                              → pills_spec → pills_chop → pills_tex → pills_render
#   glsl_labels (pastillas + texto) → null_labels (→ build8)
# Text / Text DAT como liquidtypeGEN y blobtrackFX: textbankCTRL puede cargar textos aquí.

comp = me.parent()

def setpar(o, name, val):
	p = getattr(o.par, name, None)
	if p is None:
		print('build7: AVISO, {} no tiene par {}'.format(o.path, name))
		return None
	try:
		p.val = val
	except Exception as e:
		print('build7: AVISO, {}.{} = {!r}: {}'.format(o.path, name, val, e))
	return p

def setexpr(o, name, expr):
	p = getattr(o.par, name, None)
	if p is None:
		print('build7: AVISO, {} no tiene par {}'.format(o.path, name))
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

def snapshot(pages):
	saved = {}
	for pg in comp.customPages:
		if pg.name in pages:
			for p in pg.pars:
				if p.readOnly or p.style in ('Pulse', 'Momentary'):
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
			elif p.style == 'Menu' and str(val) not in p.menuNames:
				print('restore: %s=%r ya no es válido, queda %r' % (name, val, p.val))
			elif p.isMenu:
				p.val = str(val)
			else:
				p.val = val
		except Exception as e:
			print('restore: AVISO', name, e)

# ---------------------------------------------------------------------------
# 1. Parámetros
# ---------------------------------------------------------------------------
PAGES = ('Labels',)
saved = snapshot(PAGES)
for pg in list(comp.customPages):
	if pg.name in PAGES:
		pg.destroy()

def num(page, name, label, default, lo, hi, clamp=(True, False)):
	p = page.appendFloat(name, label=label)[0]
	p.default = p.val = default
	p.normMin, p.normMax = lo, hi
	p.clampMin, p.clampMax = clamp
	if clamp[0]:
		p.min = lo
	if clamp[1]:
		p.max = hi
	return p

def pmenu(page, name, label, names, labels, default):
	p = page.appendMenu(name, label=label)[0]
	p.menuNames, p.menuLabels = names, labels
	p.default = p.val = default
	return p

def toggle(page, name, label, default):
	p = page.appendToggle(name, label=label)[0]
	p.default = p.val = default
	return p

def rgb(page, name, label, vals):
	for sub, v in zip(page.appendRGB(name, label=label), vals):
		sub.default = sub.val = v

pg = comp.appendCustomPage('Labels')
# Etiqueta por cara. Text = frases separadas por | (o Text DAT, una por fila), como liquidtypeGEN y
# blobtrackFX: textbankCTRL puede cargar textos aquí (Target = este módulo). Cada cara toma la frase
# id % nº de frases (se queda la suya mientras vive).
pmenu(pg, 'Labels', 'Labels', ['off', 'id', 'text', 'idtext', 'conf'], ['Off', 'ID', 'Text', 'ID + Text', 'Confidence'], 'off')
p = pg.appendStr('Text', label='Text ( phrase|phrase )')[0]; p.default = p.val = 'DANCER|SMILE|LOOK|HELLO'
p = pg.appendDAT('Textdat', label='Text DAT')[0]; p.default = p.val = ''
toggle(pg, 'Uppercase', 'Uppercase', True)
p = pg.appendStrMenu('Font', label='Font')[0]; p.default = p.val = 'Arial'
# Style = variante real de la familia; si no existe, se corrige sola. Font File manda sobre Font (y es
# lo que funciona con las familias cuyo nombre acaba en número, p. ej. 'OT Bulb Monoline 900').
p = pg.appendStrMenu('Typeface', label='Style')[0]; p.default = p.val = 'Regular'
pg.appendFile('Fontfile', label='Font File (optional)')
num(pg, 'Fontsize', 'Font Size (px)', 20.0, 4.0, 120.0)
rgb(pg, 'Fontcolor', 'Font Color', (1.0, 1.0, 1.0))
num(pg, 'Fontopacity', 'Font Opacity', 1.0, 0.0, 1.0, (True, True))
pmenu(pg, 'Labelpos', 'Position', ['above', 'below', 'center', 'right'], ['Above', 'Below', 'Center', 'Right'], 'above')
num(pg, 'Labeloffset', 'Gap (px)', 4.0, -40.0, 80.0, (False, False))
num(pg, 'Labelshiftx', 'Shift X (px)', 0.0, -200.0, 200.0, (False, False))
num(pg, 'Labelshifty', 'Shift Y (px)', 0.0, -200.0, 200.0, (False, False))
toggle(pg, 'Labelbg', 'Background', False)
rgb(pg, 'Labelbgcolor', 'Background Color', (0.0, 0.0, 0.0))
num(pg, 'Labelbgopacity', 'Background Opacity', 0.8, 0.0, 1.0, (True, True))
num(pg, 'Labelpadx', 'Background Padding X (px)', 6.0, 0.0, 40.0)
num(pg, 'Labelpady', 'Background Padding Y (px)', 3.0, 0.0, 40.0)
num(pg, 'Labelradius', 'Corner Radius (px)', 4.0, 0.0, 40.0)
for name in ('Labelbgopacity', 'Labelpadx', 'Labelpady', 'Labelradius'):
	comp.par[name].enableExpr = "me.par.Labelbg"
for ch in 'rgb':
	comp.par['Labelbgcolor' + ch].enableExpr = "me.par.Labelbg"
restore(saved)

order = ['Detector', 'Output', 'Shape', 'Borders', 'Lines', 'Labels', 'Overlay', 'Grid', 'Transport', 'Status', 'About']
try:
	comp.sortCustomPages(*[n for n in order if n in [pg.name for pg in comp.customPages]])
except Exception as e:
	print('build7: AVISO, no pude ordenar páginas:', e)
print('build7: parámetros OK')

# ---------------------------------------------------------------------------
# 2. Red
# ---------------------------------------------------------------------------
P = 'parent().par.'
UTIL = '''# labels_util: etiquetas por cara → labels_spec (x, y en px con origen abajo-izquierda, text) para
# labels_txt y pills_spec (x, y, w, h) para las pastillas. En el Spec DAT (x, y) es la línea base y la
# alineación del Text TOP no cuenta: se centra aquí con evalTextSize (en caché).
_SIZE = {}


def sync_font(comp):
	"""Fuente de labels_txt desde el panel como valor fijo (por expresión el Text TOP no abría algunas
	familias); Style se valida contra las variantes de la familia."""
	p = comp.par
	t = comp.op('labels_txt')
	ff = p.Fontfile.eval()
	if t.par.fontfile.eval() != ff:
		t.par.fontfile = ff
	fam = p.Font.eval()
	if t.par.font.eval() != fam:
		t.par.font = fam
	sty = p.Typeface.eval()
	names = list(dict.fromkeys(t.par.typeface.menuNames))
	if names and not ff and sty not in names:
		sty = next((n for n in names if n.lower() in ('regular', 'book', 'roman', 'normal')), names[0])
		p.Typeface.val = sty
	if t.par.typeface.eval() != sty:
		t.par.typeface = sty


def text_size(comp, txt):
	t = comp.op('labels_txt')
	key = (txt, t.par.font.eval(), t.par.typeface.eval(), t.par.fontfile.eval(), t.par.fontsizex.eval())
	if key not in _SIZE:
		if len(_SIZE) > 2000:
			_SIZE.clear()
		_SIZE[key] = t.evalTextSize(txt)
	return _SIZE[key]


def phrases(comp):
	"""Frases de Text DAT (una por fila, 1.ª columna) o del par Text (separadas por |)."""
	p = comp.par
	d = p.Textdat.eval()
	if d is not None:
		ts = [d[r, 0].val for r in range(d.numRows)] if d.numCols else []
	else:
		ts = p.Text.eval().split('|')
	ts = [t.strip() for t in ts if t.strip()]
	if p.Uppercase.eval():
		ts = [t.upper() for t in ts]
	return ts or ['']


def turn(comp):
	"""Desplazamiento de las frases (Change Text, fase 4); 0 sin reloj."""
	f = comp.op('util_tempo')
	return f.module.text_turn(comp) if f is not None else 0


def write(comp):
	p = comp.par
	mode = p.Labels.eval()
	t = comp.op('table_faces')
	rows, pills = [], []
	if mode != 'off' and t.numRows > 1:
		sync_font(comp)
		W, H = comp.op('in1').width, comp.op('in1').height
		col = {c.val: i for i, c in enumerate(t.row(0))}
		pad, sq = max(p.Padding.eval(), 0.0), p.Square.eval()
		pos, off = p.Labelpos.eval(), p.Labeloffset.eval()
		sx, sy = p.Labelshiftx.eval(), p.Labelshifty.eval()
		bx, by = (p.Labelpadx.eval(), p.Labelpady.eval()) if p.Labelbg.eval() else (0.0, 0.0)
		ph = phrases(comp) if mode in ('text', 'idtext') else None
		tm_ = comp.op('util_tempo')                   # Augment × Pulse × nivel (build9)
		aug = tm_.module.face_scale(comp) if tm_ is not None else (p.Augamount.eval() if p.Augment.eval() else 1.0)
		tt = turn(comp)
		for r in range(1, t.numRows):
			w = float(t[r, col['w']].val)
			if w <= 0.0:
				continue
			fid = int(float(t[r, col['id']].val))
			cx = float(t[r, col['xc']].val) * W
			cy = (1.0 - float(t[r, col['yc']].val)) * H              # origen abajo-izquierda
			hx = w * W * 0.5 * (1.0 + pad)
			hy = float(t[r, col['h']].val) * H * 0.5 * (1.0 + pad)
			if sq:
				hx = hy = max(hx, hy)
			hx, hy = hx * aug, hy * aug                      # Augment: la cara aumentada
			if mode == 'id':
				txt = '%03d' % fid
			elif mode == 'conf':
				txt = '%.2f' % float(t[r, col['conf']].val)
			elif mode == 'text':
				txt = ph[(fid + tt) % len(ph)]
			else:
				txt = '%03d  %s' % (fid, ph[(fid + tt) % len(ph)])
			tw, th = text_size(comp, txt)
			# caja visual del texto = [y − 0,2·th, y + 0,8·th] (deja sitio a los descendentes)
			if pos == 'above':
				x, y = cx - tw * 0.5, cy + hy + off + by + 0.2 * th
			elif pos == 'below':
				x, y = cx - tw * 0.5, cy - hy - off - by - 0.8 * th
			elif pos == 'right':
				x, y = cx + hx + off + bx, cy - 0.3 * th
			else:
				x, y = cx - tw * 0.5, cy - 0.3 * th
			x, y = x + sx, y + sy
			rows.append(['%.1f' % x, '%.1f' % y, txt])
			pills.append(['%.1f' % (x - bx), '%.1f' % (y - 0.2 * th - by), '%.1f' % (tw + 2 * bx), '%.1f' % (th + 2 * by)])
	for name, data, head in (('labels_spec', rows, ['x', 'y', 'text']), ('pills_spec', pills or [['0', '0', '0', '0']], ['x', 'y', 'w', 'h'])):
		d = comp.op(name)
		if d.numRows != len(data) + 1 or d.numCols != len(head):
			d.setSize(len(data) + 1, len(head))
			d.replaceRow(0, head)
		for r, row in enumerate(data):               # fila entera de una vez
			d.replaceRow(r + 1, row)
'''
ut = make(textDAT, 'labels_util', 2500, 1350)
ut.par.language = 'python'
ut.text = UTIL

EX = '''def onFrameStart(frame):
	c = parent()
	if c.par.Labels.eval() != 'off' or op('labels_spec').numRows > 1:
		op('labels_util').module.write(c)
	return
'''
ex = make(executeDAT, 'exec_labels', 2675, 1350)
ex.text = EX
setpar(ex, 'framestart', True)
setpar(ex, 'active', True)

ls_ = make(tableDAT, 'labels_spec', 2500, 1200)
if ls_.numRows < 1 or ls_[0, 0] is None or ls_[0, 0].val != 'x':
	ls_.clear()
	ls_.appendRow(['x', 'y', 'text'])
pls = make(tableDAT, 'pills_spec', 2500, 1050)
if pls.numRows < 2 or pls[0, 0] is None or pls[0, 0].val != 'x':
	pls.clear()
	pls.appendRow(['x', 'y', 'w', 'h'])
	pls.appendRow([0, 0, 0, 0])

# Text TOP: se recrea siempre (si tuvo la fuente por expresión seguía sin abrir algunas familias)
if comp.op('labels_txt') is not None:
	comp.op('labels_txt').destroy()
lt_ = make(textTOP, 'labels_txt', 2675, 1200)
setpar(lt_, 'specdat', 'labels_spec')
setpar(lt_, 'text', '')
setpar(lt_, 'fontsizexunit', 'pixels')
setexpr(lt_, 'fontsizex', P + 'Fontsize')
setpar(lt_, 'fontautosize', 'nofit')
for ch in 'rgb':
	setexpr(lt_, 'fontcolor' + ch, P + 'Fontcolor' + ch)
setexpr(lt_, 'fontalpha', P + 'Fontopacity')
setpar(lt_, 'bgalpha', 0.0)
setpar(lt_, 'alignx', 'left')
setpar(lt_, 'aligny', 'bottom')
setpar(lt_, 'outputresolution', 'custom')
setexpr(lt_, 'resolutionw', "op('in1').width")
setexpr(lt_, 'resolutionh', "op('in1').height")

pc_ = make(dattoCHOP, 'pills_chop', 2675, 1050)
setpar(pc_, 'dat', 'pills_spec')
setpar(pc_, 'output', 'chanpercol')
setpar(pc_, 'firstrow', 'names')
setpar(pc_, 'firstcolumn', 'values')
pt_ = make(choptoTOP, 'pills_tex', 2850, 1050)
setpar(pt_, 'chop', 'pills_chop')
setpar(pt_, 'dataformat', 'rgba')
setpar(pt_, 'layout', 'rowscropped')
setpar(pt_, 'format', 'rgba32float')

PILL_V = '''// pills_mat (vertex): un rectángulo por etiqueta (pills_tex: x, y, w, h en px, origen abajo-izquierda)
uniform sampler2D sPills;
uniform vec4 uRes;
out vec2 vLocal;
flat out vec2 vHalf;
void main()
{
	vec4 r = texelFetch(sPills, ivec2(TDInstanceID(), 0), 0);
	vLocal = vec2(0.0); vHalf = vec2(0.0);
	if (r.z <= 0.0 || r.w <= 0.0) { gl_Position = vec4(2.0, 2.0, 2.0, 1.0); return; }
	vHalf = r.zw * 0.5;
	vLocal = TDPos().xy * 2.0 * (vHalf + 1.0);
	gl_Position = vec4((r.xy + vHalf + vLocal) / uRes.xy * 2.0 - 1.0, 0.0, 1.0);
}
'''
PILL_P = '''// pills_mat (pixel): rectángulo redondeado (Corner Radius, como mucho medio alto = pastilla); premultiplicado
uniform vec4 uPill;    // rgb = Background Color, a = Background Opacity
uniform vec4 uPill2;   // x = Corner Radius px
in vec2 vLocal;
flat in vec2 vHalf;
out vec4 oFragColor;
void main()
{
	float r = min(uPill2.x, min(vHalf.x, vHalf.y));
	vec2 q = abs(vLocal) - vHalf + r;
	float d = length(max(q, 0.0)) + min(max(q.x, q.y), 0.0) - r;
	float a = clamp(0.5 - d, 0.0, 1.0) * uPill.a;
	if (a < 0.002) discard;
	oFragColor = TDOutputSwizzle(vec4(uPill.rgb * a, a));
}
'''
for n_, body, x_ in (('pills_vertex', PILL_V, 2850), ('pills_pixel', PILL_P, 3025)):
	d_ = make(textDAT, n_, x_, 1350)
	d_.par.language = 'glsl'
	d_.text = body
pm = make(glslMAT, 'pills_mat', 2850, 1200)
setpar(pm, 'vdat', 'pills_vertex')
setpar(pm, 'pdat', 'pills_pixel')
setpar(pm, 'blending', True)
setpar(pm, 'srcblend', 'one')
setpar(pm, 'destblend', 'omsa')
setpar(pm, 'depthtest', False)
setpar(pm, 'depthwriting', False)
setpar(pm, 'cullface', 'neither')
pm.seq.sampler.numBlocks = 1
setpar(pm, 'sampler0name', 'sPills')
setpar(pm, 'sampler0top', 'pills_tex')
unis = [('uRes', ("op('in1').width", "op('in1').height", None, None)),
		('uPill', (P + 'Labelbgcolorr', P + 'Labelbgcolorg', P + 'Labelbgcolorb', P + 'Labelbgopacity')),
		('uPill2', (P + 'Labelradius', None, None, None))]
pm.seq.vec.numBlocks = len(unis)
for i, (uname, exprs) in enumerate(unis):
	setpar(pm, 'vec%dname' % i, uname)
	for cn, e in zip('xyzw', exprs):
		pv = getattr(pm.par, 'vec%dvalue%s' % (i, cn))
		pv.mode = ParMode.CONSTANT
		pv.val = 0
		if e is not None:
			setexpr(pm, 'vec%dvalue%s' % (i, cn), e)
for d_ in list(pm.docked):
	d_.destroy()
pg_ = make(geometryCOMP, 'pills_geo', 3025, 1200)
for o in list(pg_.children):
	if o.name != 'quad':
		o.destroy()
q_ = pg_.op('quad') or pg_.create(rectangleSOP, 'quad')
q_.render = q_.display = True
setpar(pg_, 'material', 'pills_mat')
setpar(pg_, 'instancing', True)
setpar(pg_, 'instancecountmode', 'manual')
setexpr(pg_, 'numinstances', "op('pills_spec').numRows - 1 if parent().par.Labelbg.eval() and parent().par.Labels.eval() != 'off' else 0")
pr_ = make(renderTOP, 'pills_render', 2850, 1050)
setpar(pr_, 'camera', 'cam_lines')              # el MAT escribe clip directamente
setpar(pr_, 'geometry', 'pills_geo')
setpar(pr_, 'lights', '')
setpar(pr_, 'antialias', 'aa1')
for ch in 'rgba':
	setpar(pr_, 'bgcolor' + ch, 0)
setpar(pr_, 'outputresolution', 'custom')
setexpr(pr_, 'resolutionw', "op('in1').width")
setexpr(pr_, 'resolutionh', "op('in1').height")
setpar(pr_, 'format', 'rgba8fixed')

LAB = '''// glsl_labels: pastillas y texto (premultiplicados). Input 0 = in1 (resolución), 1 = pills_render, 2 = labels_txt
out vec4 fragColor;
void main()
{
	vec4 pill = texture(sTD2DInputs[1], vUV.st);
	vec4 txt = texture(sTD2DInputs[2], vUV.st);
	fragColor = TDOutputSwizzle(txt + pill * (1.0 - txt.a));
}
'''
ld = make(textDAT, 'glsl_labels_pixel', 3025, 900)
ld.par.language = 'glsl'
ld.text = LAB
gl_ = make(glslmultiTOP, 'glsl_labels', 2850, 900)
gl_.inputConnectors[0].connect(comp.op('in1'))
gl_.inputConnectors[1].connect(pr_)
gl_.inputConnectors[2].connect(lt_)
setpar(gl_, 'pixeldat', 'glsl_labels_pixel')
setpar(gl_, 'format', 'rgba8fixed')
for d_ in list(gl_.docked):
	if d_ is not ld:
		d_.destroy()
nl_ = make(nullTOP, 'null_labels', 2850, 750)
nl_.inputConnectors[0].connect(gl_)
if comp.op('out11') is not None:                  # fase 2: salida suelta; ahora la compone build8
	comp.op('out11').destroy()
inf_ = make(infoDAT, 'pills_mat_info', 3200, 1200)
setpar(inf_, 'op', 'pills_mat')

# menús de fuente: los del Text TOP (al final: si se evalúan antes de que exista, error de script)
comp.par.Font.menuSource = "me.op('labels_txt').par.font"
comp.par.Typeface.menuSource = "me.op('labels_txt').par.typeface"
print('build7: hecho')
