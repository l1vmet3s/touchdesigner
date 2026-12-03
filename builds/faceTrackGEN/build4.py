# faceTrackGEN — build4: página Grid y mapa de caras (fmap_main)
# Ejecutar DENTRO del COMP (Text DAT build4 → Run Script) después de build3. Idempotente.
#
#   fmap_main: Render TOP de quads instanciados (un quad por cara) con la caja en su morph
#   (Output → Layout: 0 = posición original → 1 = su celda del grid). En cada píxel: índice de la
#   cara más cercana + distancia con signo (la profundidad = distancia → unión de las formas).
#   build8 lo lee para componer la imagen. Caras sin celda (más gente que celdas) se desvanecen.
# Slots: los asigna FaceTrackExt en la columna 'slot' (fila 1, canal B de null_boxes).

comp = me.parent()

def setpar(o, name, val):
	p = getattr(o.par, name, None)
	if p is None:
		print('build4: AVISO, {} no tiene par {}'.format(o.path, name))
		return None
	p.val = val
	return p

def setexpr(o, name, expr):
	p = getattr(o.par, name, None)
	if p is None:
		print('build4: AVISO, {} no tiene par {}'.format(o.path, name))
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
	raise RuntimeError('build4: falta shape_lib, ejecuta build3 primero')

# ---------------------------------------------------------------------------
# 1. Parámetros
# ---------------------------------------------------------------------------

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

saved = snapshot(('Grid', 'Mix'))           # Mix: de la v1 (se borra)
for pg in list(comp.customPages):
	if pg.name in ('Grid', 'Mix'):
		pg.destroy()

def num(page, kind, name, label, default, lo, hi, clamp=(True, True)):
	p = (page.appendFloat if kind == 'f' else page.appendInt)(name, label=label)[0]
	p.default = p.val = default
	p.normMin, p.normMax = lo, hi
	p.min, p.max = lo, hi
	p.clampMin, p.clampMax = clamp
	return p

pg = comp.appendCustomPage('Grid')
num(pg, 'i', 'Columns', 'Columns', 5, 1, 16)
num(pg, 'i', 'Rows', 'Rows', 4, 1, 16)
num(pg, 'f', 'Gap', 'Gap', 0.05, 0.0, 0.45)
p = pg.appendMenu('Slots', label='Slots')[0]
p.menuNames, p.menuLabels = ['fixed', 'packed'], ['Fixed per id', 'Packed']
p.default = p.val = 'fixed'

# Reordenar páginas: el orden del panel sigue el flujo de trabajo.
order = ['Detector', 'Output', 'Shape', 'Borders', 'Lines', 'Grid', 'Transport', 'Status']
try:
	comp.sortCustomPages(*[n for n in order if n in [pg.name for pg in comp.customPages]])
except Exception as e:
	print('build4: AVISO, no pude ordenar páginas:', e)
restore(saved)
# los pars que build10 añade a esta página (Fill, Shuffle, Coverage) se guardan para que build10 los restaure
comp.store('grid_pending', {n: v for n, v in saved.items() if getattr(comp.par, n, None) is None})
print('build4: parámetros OK')

# ---------------------------------------------------------------------------
# 2. Mapa de caras (el shader está en fmap_vertex / fmap_pixel, de build3)
# ---------------------------------------------------------------------------
P = 'parent().par.'
# Menús con .eval() (siempre crea dependencia); .menuIndex podía quedarse en caché
SHAPE_X = "%r.index(parent().par.Shape.eval()) - 1" % list(comp.par.Shape.menuNames)
SHAPE_U = ('uShape', (SHAPE_X, P + 'Corner', P + 'Padding', 'float(' + P + 'Square)'))
BORDER_C = ('uBorderColor', (P + 'Bordercolorr', P + 'Bordercolorg', P + 'Bordercolorb', None))
FILL_U = ('uFill', (P + 'Fillcolorr', P + 'Fillcolorg', P + 'Fillcolorb', P + 'Fillcolora'))

def morph_map(suffix, x, y, t_expr, border_en):
	"""Mapa de caras de este morph (el mismo shader que fmap_base, con t y la celda del grid)."""
	bw = "%sBorderwidth.eval() if (%s) else 0.0" % (P, border_en)
	m = make(glslMAT, 'fmap_mat_' + suffix, x, y)
	setpar(m, 'vdat', 'fmap_vertex')
	setpar(m, 'pdat', 'fmap_pixel')
	setpar(m, 'depthtest', True)                   # profundidad = distancia: gana la cara más cercana
	setpar(m, 'depthwriting', True)
	setpar(m, 'blending', False)
	setpar(m, 'cullface', 'neither')
	m.seq.sampler.numBlocks = 1
	setpar(m, 'sampler0name', 'sBoxes')
	setpar(m, 'sampler0top', 'null_boxes')
	unis = [('uRes', ("op('in1').width", "op('in1').height", None, None)), SHAPE_U,
			('uGrid', (P + 'Columns', P + 'Rows', P + 'Gap', t_expr)),
			('uGrid2', (bw, '(%s) + 2.0' % bw, None, None)),
			('uAug', ('parent().par.Augamount.eval() if parent().par.Augment.eval() else 1.0', None, None, None))]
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
	g = make(geometryCOMP, 'fmap_geo_' + suffix, x, y + 150)
	for o in list(g.children):
		if o.name != 'quad':
			o.destroy()
	q = g.op('quad') or g.create(rectangleSOP, 'quad')
	q.render = q.display = True
	setpar(g, 'material', m.name)
	setpar(g, 'instancing', True)
	setpar(g, 'instancecountmode', 'manual')
	setexpr(g, 'numinstances', "op('null_boxes').width")
	r = make(renderTOP, 'fmap_' + suffix, x, y - 150)
	setpar(r, 'camera', 'cam_lines')               # los MATs escriben clip directamente
	setpar(r, 'lights', '')
	setpar(r, 'antialias', 'aa1')                  # sin antialias: los índices no se promedian
	setpar(r, 'outputresolution', 'custom')
	setpar(r, 'format', 'rgba32float')
	setpar(r, 'geometry', g.name)
	for ch in 'rgba':
		setpar(r, 'bgcolor' + ch, 0)
	setexpr(r, 'resolutionw', "op('in1').width")
	setexpr(r, 'resolutionh', "op('in1').height")
	n = make(nullTOP, 'null_fmap_' + suffix, x, y - 300)
	n.inputConnectors[0].connect(r)
	return n

# v1 / fase 1: capas Grid y Mix y sus mapas → ahora un solo mapa y una sola imagen (build8)
for old in ('glsl_grid', 'glsl_grid_pixel', 'glsl_grid_info', 'null_grid', 'out4',
			'glsl_mix', 'glsl_mix_pixel', 'glsl_mix_info', 'null_mix', 'out6'):
	o = comp.op(old)
	if o is not None:
		o.destroy()
for suf in ('grid', 'mix'):
	for nm in ('fmap_mat_', 'fmap_geo_', 'fmap_', 'null_fmap_'):
		o = comp.op(nm + suf)
		if o is not None:
			o.destroy()

# la celda se encoge con el borde solo si se dibuja el contorno (Outline)
BORDER_EN = "float(%sBorders.eval() and %sBorderstyle.eval() == 'outline')" % (P, P)
morph_map('main', 1550, 1200, P + 'Layout', BORDER_EN)
inf_ = make(infoDAT, 'fmap_mat_main_info', 1725, 1200)
setpar(inf_, 'op', 'fmap_mat_main')
print('build4: hecho')
