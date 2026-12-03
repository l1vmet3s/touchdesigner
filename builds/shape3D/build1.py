# shape3D — build1: motor (fase 1). Categoría 3D: geometría renderizada, salida con alpha.
# Ejecutar DENTRO del COMP (Text DAT build1 → Run Script). Idempotente; conserva el panel.
#
#   geo_data (Script TOP, v1.1): la geometría entera en numpy (puntos, normales, aristas de los polígonos y
#              triángulos del relleno) → textura 1024 × N; solo cocina al cambiar Shape o sus divisiones
#   fill_geo:  un triángulo molde instanciado, una instancia por triángulo de geo_data (antes: SOPs)
#   fill_mat     relleno: solo profundidad / Flat / Toon / Gradient (normal facetada por derivadas)
#   outline_mat  contorno: casco de caras traseras ensanchado en px (Outline)
#   edges_mat    aristas instanciadas en px (All Edges sin profundidad; Visible Edges con profundidad)
#   points_mat   puntos instanciados en px
#   render1 (fondo transparente, antialias) → null_out → out1  (premultiplicado)
#
# Todas las capas pasan por la misma función de vértice (ObjToWorld: Deform + giro + tamaño):
# la deformación de la fase 2 se aplica igual al relleno, al contorno, a las aristas y a los puntos.

comp = me.parent()

def setpar(o, name, val):
	p = getattr(o.par, name, None)
	if p is None:
		print('build1: AVISO, {} no tiene par {}'.format(o.path, name))
		return None
	try:
		p.val = val
	except Exception as e:
		print('build1: AVISO, {}.{} = {!r}: {}'.format(o.path, name, val, e))
	return p

def setexpr(o, name, expr):
	p = getattr(o.par, name, None)
	if p is None:
		print('build1: AVISO, {} no tiene par {}'.format(o.path, name))
		return
	p.expr = expr
	p.mode = ParMode.EXPRESSION

def make(optype, name, x, y, parent=None):
	host = parent or comp
	o = host.op(name)
	if o is not None and o.OPType != optype.__name__:
		o.destroy()
		o = None
	if o is None:
		o = host.create(optype, name)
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
PAGES = ('Shape', 'Fill', 'Lines', 'Points', 'Camera', 'Output')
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

def inum(page, name, label, default, lo, hi, clamp=(True, False)):
	p = page.appendInt(name, label=label)[0]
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

def rgba(page, name, label, vals):
	for sub, v in zip(page.appendRGBA(name, label=label), vals):
		sub.default = sub.val = v

FREE = (False, False)
SHAPES = ['sphere', 'cube', 'prism', 'cylinder', 'torus', 'pyramid', 'prism4', 'circle', 'line']   # valores nuevos al final
TUBES = "('prism', 'prism4', 'cylinder', 'pyramid')"
pg = comp.appendCustomPage('Shape')
pmenu(pg, 'Shape', 'Shape', SHAPES, ['Sphere', 'Cube', 'Prism (triangle)', 'Cylinder', 'Torus', 'Pyramid', 'Prism (square)',
									 'Circle (flat)', 'Line'], 'sphere')
# v1.1: divisiones por forma (antes todo salía de Detail) y polígonos de la esfera
pmenu(pg, 'Spherepolys', 'Sphere Polygons', ['triangles', 'quads', 'hexpent', 'cubesphere'],
	  ['Triangles (geodesic)', 'Quads (meridians / parallels)', 'Hexagons + Pentagons', 'Cube Sphere (quads)'], 'triangles')
inum(pg, 'Detail', 'Detail (sphere, torus)', 12, 3, 64, (True, True))
inum(pg, 'Segments', 'Segments (cylinder, circle, line)', 24, 1, 128, (True, False))
inum(pg, 'Sidediv', 'Side Divisions (prisms, pyramid)', 1, 1, 16, (True, False))
inum(pg, 'Cubediv', 'Divisions (cube)', 3, 1, 32, (True, False))
inum(pg, 'Rows', 'Rows (height)', 4, 1, 64, (True, False))
inum(pg, 'Caprings', 'Cap Rings (0 = flat)', 0, 0, 32, (True, False))
toggle(pg, 'Capgrid', 'Cap Grid (follows Side Divisions)', True)   # prismas y pirámide: la tapa sigue a los lados
comp.par.Spherepolys.enableExpr = "me.par.Shape == 'sphere'"
comp.par.Detail.enableExpr = "me.par.Shape in ('sphere', 'torus')"
comp.par.Segments.enableExpr = "me.par.Shape in ('cylinder', 'circle', 'line')"
comp.par.Sidediv.enableExpr = "me.par.Shape in ('prism', 'prism4', 'pyramid')"
comp.par.Cubediv.enableExpr = "me.par.Shape == 'cube'"
comp.par.Rows.enableExpr = "me.par.Shape in %s" % TUBES
comp.par.Caprings.enableExpr = "me.par.Shape in ('cylinder', 'circle')"
comp.par.Capgrid.enableExpr = "me.par.Shape in ('prism', 'prism4', 'pyramid')"
num(pg, 'Size', 'Size', 1.0, 0.0, 3.0)
# dimensiones en el shader de vértice (animables sin recocinar la geometría)
num(pg, 'Height', 'Height (prisms, cylinder, pyramid)', 2.0, 0.1, 6.0)
num(pg, 'Torusradius', 'Torus Radius', 1.0, 0.2, 2.0)
num(pg, 'Torusthick', 'Torus Thickness', 0.35, 0.02, 1.0)
comp.par.Height.enableExpr = "me.par.Shape in ('prism', 'prism4', 'cylinder', 'pyramid')"
for n in ('Torusradius', 'Torusthick'):
	comp.par[n].enableExpr = "me.par.Shape == 'torus'"
num(pg, 'Rotx', 'Rotate X (deg)', 20.0, -180.0, 180.0, FREE)
num(pg, 'Roty', 'Rotate Y (deg)', 30.0, -180.0, 180.0, FREE)
num(pg, 'Rotz', 'Rotate Z (deg)', 0.0, -180.0, 180.0, FREE)

pg = comp.appendCustomPage('Fill')
FILLS = ['none', 'flat', 'toon', 'gradient', 'lit']             # valores nuevos al final (v1.1: lit)
pmenu(pg, 'Fill', 'Fill', FILLS, ['None (transparent)', 'Flat', 'Toon', 'Gradient', 'Lit (shaded)'], 'toon')
toggle(pg, 'Faceted', 'Faceted', True)                             # normal por cara (look low-poly)
rgba(pg, 'Color1', 'Color 1 (lit / start)', (0.98, 0.45, 0.32, 1.0))
rgba(pg, 'Color2', 'Color 2 (shadow / mid)', (0.32, 0.12, 0.3, 1.0))
rgba(pg, 'Color3', 'Color 3 (gradient end / highlight)', (1.0, 0.85, 0.3, 1.0))
pmenu(pg, 'Toonsteps', 'Toon Steps', ['2', '3'], ['2', '3'], '2')
pmenu(pg, 'Gradaxis', 'Gradient Axis', ['height', 'depth', 'rim', 'axis', 'screen'],
	  ['Height', 'Depth', 'Rim (center → edge)', 'Custom Axis (object)', 'Screen (angle)'], 'height')
pmenu(pg, 'Gradcount', 'Gradient Colors', ['2', '3'], ['2', '3'], '2')
# v1.1: control de la rampa
num(pg, 'Gradtilt', 'Gradient Axis Tilt (deg)', 0.0, -180.0, 180.0, FREE)
num(pg, 'Gradturn', 'Gradient Axis Turn (deg)', 0.0, -180.0, 180.0, FREE)
num(pg, 'Gradangle', 'Gradient Screen Angle (deg)', 90.0, -180.0, 180.0, FREE)
num(pg, 'Gradstart', 'Gradient Start', 0.0, -1.0, 2.0, FREE)
num(pg, 'Gradend', 'Gradient End', 1.0, -1.0, 2.0, FREE)
num(pg, 'Gradmid', 'Gradient Mid (color 2)', 0.5, 0.0, 1.0, (True, True))
num(pg, 'Gradrepeat', 'Gradient Repeat', 1.0, 0.1, 10.0, (True, False))
toggle(pg, 'Gradmirror', 'Gradient Mirror', False)
inum(pg, 'Gradbands', 'Gradient Bands (0 = smooth)', 0, 0, 16, (True, False))
# v1.1: Lit, sombreado con luces (sin sombras proyectadas): Color 2 → Color 1 con la luz, Color 3 = brillo y borde
num(pg, 'Litambient', 'Lit Ambient', 0.15, 0.0, 1.0, (True, True))
num(pg, 'Litfill', 'Lit Fill Light', 0.2, 0.0, 1.0, (True, False))
num(pg, 'Litspec', 'Lit Specular', 0.6, 0.0, 2.0, (True, False))
num(pg, 'Litgloss', 'Lit Gloss', 32.0, 1.0, 256.0, (True, False))
num(pg, 'Litrim', 'Lit Rim', 0.3, 0.0, 2.0, (True, False))
num(pg, 'Litrimpow', 'Lit Rim Power', 3.0, 0.5, 8.0, (True, False))
inum(pg, 'Litbands', 'Lit Bands (0 = smooth)', 0, 0, 8, (True, False))
num(pg, 'Lightaz', 'Light Azimuth (deg)', 35.0, -180.0, 180.0, FREE)
num(pg, 'Lightel', 'Light Elevation (deg)', 40.0, -90.0, 90.0, (True, True))
comp.par.Faceted.enableExpr = "me.par.Fill in ('toon', 'gradient', 'lit')"
for n in ('Color1r', 'Color1g', 'Color1b', 'Color1a'):
	comp.par[n].enableExpr = "me.par.Fill != 'none'"
for n in ('Color2r', 'Color2g', 'Color2b', 'Color2a'):
	comp.par[n].enableExpr = "me.par.Fill in ('toon', 'gradient', 'lit')"
for n in ('Color3r', 'Color3g', 'Color3b', 'Color3a'):
	comp.par[n].enableExpr = "(me.par.Fill == 'gradient' and me.par.Gradcount == '3') or me.par.Fill == 'lit'"
comp.par.Toonsteps.enableExpr = "me.par.Fill == 'toon'"
GON = "me.par.Fill == 'gradient'"
for n in ('Gradaxis', 'Gradcount', 'Gradstart', 'Gradend', 'Gradrepeat', 'Gradmirror', 'Gradbands'):
	comp.par[n].enableExpr = GON
comp.par.Gradmid.enableExpr = GON + " and me.par.Gradcount == '3'"
for n in ('Gradtilt', 'Gradturn'):
	comp.par[n].enableExpr = GON + " and me.par.Gradaxis == 'axis'"
comp.par.Gradangle.enableExpr = GON + " and me.par.Gradaxis == 'screen'"
for n in ('Litambient', 'Litfill', 'Litspec', 'Litgloss', 'Litrim', 'Litrimpow', 'Litbands'):
	comp.par[n].enableExpr = "me.par.Fill == 'lit'"
for n in ('Lightaz', 'Lightel'):
	comp.par[n].enableExpr = "me.par.Fill in ('toon', 'lit') or me.par.Patternshade != 0"

pg = comp.appendCustomPage('Lines')
pmenu(pg, 'Lines', 'Lines', ['off', 'all', 'visible', 'outline'], ['Off', 'All Edges', 'Visible Edges', 'Outline'], 'visible')
# v1.1: las aristas de los polígonos o las del dual (centro de cada cara → mitad de cada arista)
pmenu(pg, 'Edgeset', 'Edge Set', ['polygons', 'dual'], ['Polygons', 'Dual (face centers)'], 'polygons')
num(pg, 'Linewidth', 'Width (px)', 2.0, 0.5, 12.0)
rgba(pg, 'Linecolor', 'Color', (1.0, 1.0, 1.0, 1.0))
for p in pg.pars:
	if p.name != 'Lines':
		p.enableExpr = "me.par.Lines != 'off'"
comp.par.Edgeset.enableExpr = "me.par.Lines in ('all', 'visible')"
# v1.1: líneas dibujadas sobre la superficie (en el shader, con ancho exacto en px), combinables con las aristas.
# Contours = curvas de nivel a lo largo de un eje (con Warp de ruido); Meridians = alrededor del eje; Hatch =
# rayado en pantalla. Shade → Width las engorda en la sombra y las adelgaza (o quita) en la luz.
PATS = ['off', 'contours', 'meridians', 'grid', 'hatch', 'crosshatch']
pmenu(pg, 'Pattern', 'Surface Lines', PATS, ['Off', 'Contours', 'Meridians', 'Contours + Meridians', 'Hatch (screen)', 'Cross Hatch (screen)'], 'off')
pmenu(pg, 'Patternvis', 'Surface Lines Visibility', ['visible', 'all'], ['Visible (front)', 'All (x-ray)'], 'visible')
num(pg, 'Patterncount', 'Contours (count)', 24.0, 1.0, 120.0)
inum(pg, 'Patternmer', 'Meridians (count)', 24, 2, 128, (True, False))
num(pg, 'Patterntilt', 'Axis Tilt (deg)', 0.0, -180.0, 180.0, FREE)
num(pg, 'Patternturn', 'Axis Turn (deg)', 0.0, -180.0, 180.0, FREE)
num(pg, 'Patternwarp', 'Warp', 0.0, 0.0, 1.0)
num(pg, 'Patternwarpscale', 'Warp Scale', 1.5, 0.1, 8.0)
num(pg, 'Hatchspacing', 'Hatch Spacing (px)', 8.0, 2.0, 40.0)
num(pg, 'Hatchangle', 'Hatch Angle (deg)', 45.0, -180.0, 180.0, FREE)
pmenu(pg, 'Patternstyle', 'Style', ['solid', 'dashed', 'dotted'], ['Solid', 'Dashed', 'Dotted'], 'solid')
num(pg, 'Patterndash', 'Dashes (count)', 48.0, 2.0, 200.0)
num(pg, 'Patternduty', 'Dash Length', 0.5, 0.05, 0.95, (True, True))
num(pg, 'Patternshade', 'Shade → Width (+ shadow / − light)', 0.0, -1.0, 1.0, (True, True))
num(pg, 'Patternwidth', 'Surface Width (px)', 1.5, 0.3, 8.0)
rgba(pg, 'Patterncolor', 'Surface Color', (1.0, 1.0, 1.0, 1.0))
PON = "me.par.Pattern != 'off'"
for p in pg.pars:
	if p.name.startswith(('Pattern', 'Hatch')) and p.name != 'Pattern':
		p.enableExpr = PON
comp.par.Patterncount.enableExpr = "me.par.Pattern in ('contours', 'grid')"
comp.par.Patternmer.enableExpr = "me.par.Pattern in ('meridians', 'grid')"
for n in ('Patterntilt', 'Patternturn', 'Patternwarp', 'Patternwarpscale'):
	comp.par[n].enableExpr = "me.par.Pattern in ('contours', 'meridians', 'grid')"
for n in ('Hatchspacing', 'Hatchangle'):
	comp.par[n].enableExpr = "me.par.Pattern in ('hatch', 'crosshatch')"
for n in ('Patterndash', 'Patternduty'):
	comp.par[n].enableExpr = "me.par.Pattern != 'off' and me.par.Patternstyle != 'solid'"

pg = comp.appendCustomPage('Points')
toggle(pg, 'Points', 'Points (vertices)', False)
pmenu(pg, 'Pointshape', 'Shape', ['circle', 'square', 'diamond', 'triangle', 'cross'], ['Circle', 'Square', 'Diamond', 'Triangle', 'Cross'], 'circle')
num(pg, 'Pointsize', 'Size (px)', 6.0, 1.0, 30.0)
rgba(pg, 'Pointcolor', 'Fill Color', (1.0, 1.0, 1.0, 1.0))      # alpha 0 = solo trazo
num(pg, 'Pointstrokew', 'Stroke Width (px)', 0.0, 0.0, 8.0)
rgba(pg, 'Pointstroke', 'Stroke Color', (0.1, 0.1, 0.15, 1.0))
toggle(pg, 'Pointshidden', 'Hide Back Points', True)
# Coverage: qué fracción de puntos se ve; los que entran / salen crecen / encogen en el Fade
num(pg, 'Pointcover', 'Coverage', 1.0, 0.0, 1.0, (True, True))
pmenu(pg, 'Covermode', 'Coverage Mode', ['random', 'x', 'y', 'z', 'radial'], ['Random', 'Axis X', 'Axis Y', 'Axis Z', 'Radial (center out)'], 'random')
toggle(pg, 'Coverinvert', 'Invert', False)
num(pg, 'Coverfade', 'Fade', 0.1, 0.0, 0.5, (True, True))
inum(pg, 'Coverseed', 'Seed', 1, 0, 9999)
comp.par.Coverseed.enableExpr = "me.par.Points and me.par.Covermode == 'random'"
for p in pg.pars:
	if p.name != 'Points':
		p.enableExpr = 'me.par.Points'

pg = comp.appendCustomPage('Camera')
pmenu(pg, 'Projection', 'Projection', ['perspective', 'ortho'], ['Perspective', 'Orthographic'], 'perspective')
num(pg, 'Fov', 'FOV (deg)', 35.0, 5.0, 120.0, (True, True))
num(pg, 'Orthosize', 'Ortho Size', 4.0, 0.5, 20.0)
num(pg, 'Camdist', 'Distance', 9.0, 1.5, 30.0)
num(pg, 'Camazim', 'Orbit Azimuth (deg)', 0.0, -180.0, 180.0, FREE)
num(pg, 'Camelev', 'Orbit Elevation (deg)', 0.0, -89.0, 89.0, (True, True))
comp.par.Fov.enableExpr = "me.par.Projection == 'perspective'"
comp.par.Orthosize.enableExpr = "me.par.Projection == 'ortho'"

pg = comp.appendCustomPage('Output')
pmenu(pg, 'Outres', 'Output Resolution', ['project', 'custom'], ['Project', 'Custom'], 'project')
for sub, v in zip(pg.appendInt('Outsize', label='Custom Size', size=2), (1920, 1080)):
	sub.default = sub.val = v
	sub.min = sub.normMin = 16
	sub.clampMin = True
	sub.normMax = 3840
	sub.enableExpr = "me.par.Outres == 'custom'"
pmenu(pg, 'Antialias', 'Antialias', ['aa1', 'aa2', 'aa4', 'aa8'], ['Off', '2×', '4×', '8×'], 'aa4')
restore(saved)
# 1.0 → 1.1: las divisiones salían todas de Detail; se calculan igual la primera vez (misma geometría)
if 'Segments' not in saved and 'Detail' in saved and saved['Detail'][0] == ParMode.CONSTANT:
	D = int(saved['Detail'][2])
	comp.par.Segments.val = min(128, max(6, 2 * D))          # cilindro: 2 × Detail lados
	comp.par.Rows.val = max(1, D // 3)                        # prismas, cilindro, pirámide: Detail / 3 filas
	comp.par.Cubediv.val = max(1, D // 4)                     # cubo: Detail / 4 por cara
	print('build1: divisiones desde Detail %d: Segments %d, Rows %d, Cube %d' % (D, comp.par.Segments.eval(), comp.par.Rows.eval(), comp.par.Cubediv.eval()))
print('build1: parámetros OK')

# ---------------------------------------------------------------------------
# 2. util
# ---------------------------------------------------------------------------
P = 'parent().par.'
UTIL = '''# util: valores para uniforms y listas del render (Python solo en expresiones baratas).
import math


def project_size():
	win = op('/perform')
	c = win.par.winop.eval() if win is not None else None
	if c is not None and hasattr(c.par, 'w'):
		return int(c.par.w.eval()), int(c.par.h.eval())
	return 1280, 720


def out_size(comp):
	"""Resolución de salida: la del proyecto (ventana de Perform) o Custom Size."""
	if comp.par.Outres.eval() == 'custom':
		return int(comp.par.Outsize1.eval()), int(comp.par.Outsize2.eval())
	return project_size()


def info(comp, key):
	t = comp.op('geo_info')
	try:
		return int(t[key, 1].val)
	except Exception:
		return 0


def has_fill(comp):
	return info(comp, 'tris') > 0


def geos(comp):
	p = comp.par
	g = []
	lines = p.Lines.eval()
	# el relleno se dibuja también con Fill None si hace falta tapar (Visible Edges, Outline, Hide Back Points);
	# Line no tiene caras (0 triángulos)
	pat = p.Pattern.eval()
	pvis = pat != 'off' and p.Patternvis.eval() == 'visible'
	if (p.Fill.eval() != 'none' or lines in ('visible', 'outline') or pvis) and has_fill(comp):
		g.append('fill_geo')
	if pat != 'off' and not pvis and has_fill(comp):
		g.append('pattern_geo')                            # Surface Lines All: todas las caras, sin profundidad
	if lines in ('all', 'visible'):
		g.append('edges_geo')
	if p.Points.eval():
		g.append('points_geo')
	return ' '.join(g)


def tilt_turn(tilt, turn, i):
	"""Y girado Tilt sobre X y después Turn sobre Y (grados), componente i."""
	t = math.radians(tilt)
	r = math.radians(turn)
	x, y, z = 0.0, math.cos(t), math.sin(t)
	return (x * math.cos(r) + z * math.sin(r), y, -x * math.sin(r) + z * math.cos(r))[i]


def pat_axis(comp, i):
	"""Eje de Contours / Meridians (en el objeto)."""
	return tilt_turn(comp.par.Patterntilt.eval(), comp.par.Patternturn.eval(), i)


def grad_axis(comp, i):
	"""Eje del Gradient con Custom Axis (en el objeto)."""
	return tilt_turn(comp.par.Gradtilt.eval(), comp.par.Gradturn.eval(), i)


def pat_mode(comp, pass_all):
	"""Tipo de Surface Lines para una pasada (0 = no dibuja): el relleno lo dibuja con Visible, pattern_geo con All."""
	p = comp.par
	pat = p.Pattern.eval()
	if pat == 'off' or (p.Patternvis.eval() == 'all') != pass_all:
		return 0
	return ['off', 'contours', 'meridians', 'grid', 'hatch', 'crosshatch'].index(pat)


def light(comp, i):
	az = math.radians(comp.par.Lightaz.eval())
	el = math.radians(comp.par.Lightel.eval())
	return (math.cos(el) * math.sin(az), math.sin(el), math.cos(el) * math.cos(az))[i]


def cam(comp, i):
	"""Posición de la cámara en la órbita (mira al origen)."""
	p = comp.par
	az = math.radians(p.Camazim.eval())
	el = math.radians(p.Camelev.eval())
	d = p.Camdist.eval()
	return (d * math.cos(el) * math.sin(az), d * math.sin(el), d * math.cos(el) * math.cos(az))[i]
'''
ut = make(textDAT, 'util', -775, 600)
ut.par.language = 'python'
ut.text = UTIL
U = "op('util').module."

# ---------------------------------------------------------------------------
# 3. Geometría (v1.1): se genera en numpy en geo_data (sin SOPs). fill_geo dibuja un triángulo molde
# instanciado (una instancia = un triángulo de geo_data); el vertex lee sus 3 puntos de la textura.
# Solo se recalcula al cambiar Shape o las divisiones: 0,5–35 ms (la 1.0, con SOPs + Script TOP, hasta 186).
# ---------------------------------------------------------------------------
fg = make(geometryCOMP, 'fill_geo', -425, 0)
for o in list(fg.children):
	if o.name not in ('tris', 'tris_script'):
		o.destroy()                                       # los SOPs de la 1.0 (sphere, cube_*, prism…, facet)
# molde: TRI_BATCH triángulos sueltos; punto = (esquina 0..2, nº de triángulo en el lote, 0). Una instancia dibuja
# un lote: con un triángulo por instancia, 16 384 instancias costaban 1,78 ms de GPU frente a 1,09 de la 1.0
TRI_BATCH = 256
TRIS = '''# tris: molde del relleno, %d triángulos sueltos (solo cocina una vez)
def onSetupParameters(scriptOp):
	return


def onPulse(par):
	return


def onCook(scriptOp):
	scriptOp.clear()
	for j in range(%d):
		poly = scriptOp.appendPoly(3, closed=True, addPoints=True)
		for k in range(3):
			poly[k].point.P = (float(k), float(j), 0.0)
	return
''' % (TRI_BATCH, TRI_BATCH)
tsd = make(textDAT, 'tris_script', -175, 0, fg)
tsd.par.language = 'python'
tsd.text = TRIS
tso = make(scriptSOP, 'tris', 0, 0, fg)
setpar(tso, 'callbacks', 'tris_script')
for d in list(tso.docked):
	if d is not tsd:
		d.destroy()
tso.render = tso.display = True
setpar(fg, 'instancing', True)
setpar(fg, 'instancecountmode', 'manual')
setexpr(fg, 'numinstances', 'max(1, -(-%sinfo(parent(), "tris") // %d))' % (U, TRI_BATCH))

# ---------------------------------------------------------------------------
# 4. Geometría en numpy → textura (Script TOP, solo al cambiar la forma o sus divisiones)
# ---------------------------------------------------------------------------
gi = make(tableDAT, 'geo_info', -600, 300)
GEO = '''# geo_data: geometría de la figura generada en numpy (v1.1: sin SOPs). Una textura de 1024 texels por fila:
#   [0, R) extremo a de las aristas · [R, 2R) extremo b · [2R, 2R + Rp) puntos · [2R + Rp, 2R + 2Rp) normales
#   · [2R + 2Rp, 2R + 2Rp + Rt) triángulos del relleno (índices de punto i0, i1, i2)
# Las aristas son las de los polígonos (quads, hexágonos, tapas con anillos), no las de los triángulos.
# geo_info (edges, points, tris, erows, prows, trows) solo se reescribe si cambia.
# Lee los pars del COMP con .eval() durante el cook: solo recocina al cambiar Shape o las divisiones.
import math
import numpy as np

W = 1024
SHAPES = ['sphere', 'cube', 'prism', 'cylinder', 'torus', 'pyramid', 'prism4', 'circle', 'line']


def onSetupParameters(scriptOp):
	return


def onPulse(par):
	return


def rows(n):
	return max(1, -(-n // W))


# ---- piezas ----
def _quads(idx, wrap_u=False, wrap_v=False):
	"""Quads de una rejilla de índices (filas v, columnas u)."""
	a = idx
	if wrap_u:
		a = np.concatenate([a, a[:, :1]], 1)
	if wrap_v:
		a = np.concatenate([a, a[:1]], 0)
	return np.stack([a[:-1, :-1], a[:-1, 1:], a[1:, 1:], a[1:, :-1]], -1).reshape(-1, 4)


def _ring(k, m, rot):
	"""Contorno de un polígono regular de k lados de radio 1 con m divisiones por lado: (k·m, 2)."""
	ang = rot + 2.0 * math.pi * np.arange(k) / k
	cor = np.stack([np.cos(ang), np.sin(ang)], 1)
	t = (np.arange(m) / m)[None, :, None]
	pts = cor[:, None, :] * (1.0 - t) + np.roll(cor, -1, 0)[:, None, :] * t
	return pts.reshape(-1, 2)


def _disc(ring2, C):
	"""Tapa: C = 0 un solo polígono (el contorno); C ≥ 1 centro + C anillos (triángulos al centro, quads entre anillos)."""
	K = len(ring2)
	if C <= 0:
		return ring2.copy(), [np.arange(K)[None, :]]
	P = np.concatenate([np.zeros((1, 2))] + [ring2 * (j / C) for j in range(1, C + 1)])
	i = np.arange(K)
	i1 = (i + 1) % K
	faces = [np.stack([np.zeros(K, dtype=np.int64), 1 + i, 1 + i1], 1)]
	for j in range(1, C):
		a = 1 + (j - 1) * K
		b = a + K
		faces.append(np.stack([a + i, b + i, b + i1, a + i1], 1))
	return P, faces


class Build:
	def __init__(self):
		self.P = []
		self.F = []
		self.n = 0

	def add(self, P, faces):
		for f in faces:
			self.F.append(np.asarray(f, dtype=np.int64) + self.n)
		self.P.append(np.asarray(P, dtype=np.float64))
		self.n += len(P)


def _icosa():
	t = (1.0 + 5.0 ** 0.5) / 2.0
	V = np.array([[-1, t, 0], [1, t, 0], [-1, -t, 0], [1, -t, 0], [0, -1, t], [0, 1, t], [0, -1, -t], [0, 1, -t],
				  [t, 0, -1], [t, 0, 1], [-t, 0, -1], [-t, 0, 1]], dtype=np.float64)
	F = np.array([[0, 11, 5], [0, 5, 1], [0, 1, 7], [0, 7, 10], [0, 10, 11], [1, 5, 9], [5, 11, 4], [11, 10, 2],
				  [10, 7, 6], [7, 1, 8], [3, 9, 4], [3, 4, 2], [3, 2, 6], [3, 6, 8], [3, 8, 9], [4, 9, 5], [2, 4, 11],
				  [6, 2, 10], [8, 6, 7], [9, 8, 1]])
	V /= np.linalg.norm(V, axis=1, keepdims=True)
	# girado como el Sphere SOP geodésico de la 1.0 (un vértice en +Z): la esfera no cambia al pasar a 1.1
	R = np.array([[-0.5, -0.309017, 0.809017], [0.688191, 0.425326, 0.587785], [-0.525731, 0.850651, 0.0]])
	u, _, vt = np.linalg.svd(R)
	return V @ (u @ vt).T, F


def _geodesic(f):
	"""Icosaedro subdividido (frecuencia f) proyectado a la esfera: 10 f² + 2 puntos, 20 f² triángulos."""
	V, F = _icosa()
	I, J, loc = [], [], {}
	for j in range(f + 1):
		for i in range(f + 1 - j):
			loc[(i, j)] = len(I)
			I.append(i)
			J.append(j)
	I = np.array(I, dtype=np.float64)[:, None] / f
	J = np.array(J, dtype=np.float64)[:, None] / f
	tl = []
	for j in range(f):
		for i in range(f - j):
			tl.append((loc[(i, j)], loc[(i + 1, j)], loc[(i, j + 1)]))
			if i + j < f - 1:
				tl.append((loc[(i + 1, j)], loc[(i + 1, j + 1)], loc[(i, j + 1)]))
	tl = np.array(tl, dtype=np.int64)
	b = Build()
	for a_, b_, c_ in F:
		A, B, C = V[a_], V[b_], V[c_]
		p = A + (B - A) * I + (C - A) * J
		b.add(p / np.linalg.norm(p, axis=1, keepdims=True), [tl])
	return b


def _merge(b, line_edges=None):
	"""Une los puntos repetidos (1e-5), reindexa y quita vértices repetidos seguidos de cada cara."""
	P = np.concatenate(b.P) if b.P else np.zeros((0, 3))
	key = np.round(P * 1e5).astype(np.int64)
	_, first, inv = np.unique(key, axis=0, return_index=True, return_inverse=True)
	inv = inv.reshape(-1)
	order = np.argsort(first)                       # conserva el orden de creación de los puntos
	remap = np.empty_like(order)
	remap[order] = np.arange(len(order))
	inv = remap[inv]
	P = P[first[order]]
	faces = []
	for F in b.F:
		F = inv[F]
		L = F.shape[1]
		bad = np.zeros(len(F), dtype=bool)
		for k in range(L):
			bad |= F[:, k] == F[:, (k + 1) % L]
		if bad.any():
			for row in F[bad]:                          # caras con vértices repetidos (vértice de la pirámide)
				r = [v for k, v in enumerate(row) if v != row[(k + 1) % L]]
				if len(r) >= 3:
					faces.append(np.array([r], dtype=np.int64))
			F = F[~bad]
		if len(F):
			faces.append(F)
	E = inv[line_edges] if line_edges is not None else None
	return P, faces, E


def _dual(P, T):
	"""Poliedro dual de una geodésica: un polígono por punto (12 pentágonos, el resto hexágonos) con los centros
	de sus triángulos, ordenados alrededor del punto."""
	C = P[T].mean(1)
	C /= np.linalg.norm(C, axis=1, keepdims=True)
	v = T.reshape(-1)
	f = np.repeat(np.arange(len(T)), 3)
	n = P[v]
	ref = np.where(np.abs(n[:, 1:2]) < 0.9, np.array([[0.0, 1.0, 0.0]]), np.array([[1.0, 0.0, 0.0]]))
	t1 = np.cross(n, ref)
	t1 /= np.linalg.norm(t1, axis=1, keepdims=True)
	t2 = np.cross(n, t1)
	d = C[f] - n
	ang = np.arctan2((d * t2).sum(1), (d * t1).sum(1))
	o = np.lexsort((ang, v))
	v, f = v[o], f[o]
	cnt = np.bincount(v, minlength=len(P))
	start = np.concatenate([[0], np.cumsum(cnt)[:-1]])
	faces = []
	for L in (5, 6):
		s = start[cnt == L]
		if len(s):
			faces.append(f[s[:, None] + np.arange(L)[None, :]])
	b = Build()
	b.add(C, faces)
	return b


def _cubeish(n, sphere):
	"""6 caras de n × n quads. sphere: cubo inflado (deformación tangente para celdas parecidas)."""
	u = np.linspace(-1.0, 1.0, n + 1)
	A, B = np.meshgrid(u, u)
	idx = np.arange((n + 1) ** 2).reshape(n + 1, n + 1)
	q = _quads(idx)
	if sphere:
		A, B = np.tan(A * math.pi / 4.0), np.tan(B * math.pi / 4.0)
	b = Build()
	for ax in range(3):
		o = [k for k in range(3) if k != ax]
		for s in (-1.0, 1.0):
			p = np.zeros(((n + 1) ** 2, 3))
			p[:, o[0]] = A.reshape(-1)
			p[:, o[1]] = B.reshape(-1)
			p[:, ax] = s
			if sphere:
				p /= np.linalg.norm(p, axis=1, keepdims=True)
			else:
				p *= 0.75                                  # lado 1,5 (como la 1.0)
			b.add(p, [q])
	return b


def _uvsphere(c, r):
	"""Meridianos y paralelos: c columnas, r filas; quads salvo los triángulos de los polos."""
	b = Build()
	th = math.pi * np.arange(1, r) / r
	ph = 2.0 * math.pi * np.arange(c) / c
	T, PH = np.meshgrid(th, ph, indexing='ij')
	p = np.stack([np.sin(T) * np.cos(PH), np.cos(T), np.sin(T) * np.sin(PH)], -1).reshape(-1, 3)
	P = np.concatenate([[[0.0, 1.0, 0.0]], p, [[0.0, -1.0, 0.0]]])
	idx = 1 + np.arange((r - 1) * c).reshape(r - 1, c)
	faces = [_quads(idx, wrap_u=True)] if r > 2 else []
	i = np.arange(c)
	i1 = (i + 1) % c
	faces.append(np.stack([np.zeros(c, dtype=np.int64), idx[0, i1], idx[0, i]], 1))
	last = len(P) - 1
	faces.append(np.stack([np.full(c, last), idx[-1, i], idx[-1, i1]], 1))
	b.add(P, faces)
	return b


def _lattice(m):
	"""Rejilla triangular de un triángulo con m divisiones por lado: (I, J) en fracciones y sus triángulos."""
	I, J, loc = [], [], {}
	for j in range(m + 1):
		for i in range(m + 1 - j):
			loc[(i, j)] = len(I)
			I.append(i)
			J.append(j)
	tl = []
	for j in range(m):
		for i in range(m - j):
			tl.append((loc[(i, j)], loc[(i + 1, j)], loc[(i, j + 1)]))
			if i + j < m - 1:
				tl.append((loc[(i + 1, j)], loc[(i + 1, j + 1)], loc[(i, j + 1)]))
	return np.array(I, dtype=np.float64)[:, None] / m, np.array(J, dtype=np.float64)[:, None] / m, np.array(tl, dtype=np.int64)


def _polycap(k, m, rot, r):
	"""Tapa de un prisma que sigue la rejilla de los lados (Cap Grid): cuadrado → m × m cuadrados;
	triángulo → líneas paralelas a sus 3 lados (m divisiones). El borde coincide con el de los lados."""
	ang = rot + 2.0 * math.pi * np.arange(k) / k
	c = np.stack([np.cos(ang), np.sin(ang)], 1) * r
	if k == 4:
		t = np.linspace(0.0, 1.0, m + 1)
		a = c[0][None, :] + (c[1] - c[0])[None, :] * t[:, None]     # lado 0 → 1
		d = c[3][None, :] + (c[2] - c[3])[None, :] * t[:, None]     # lado 3 → 2
		P = a[None, :, :] + (d - a)[None, :, :] * t[:, None, None]   # [j][i]
		return P.reshape(-1, 2), [_quads(np.arange((m + 1) ** 2).reshape(m + 1, m + 1))]
	I, J, tl = _lattice(m)
	P = c[0][None, :] + (c[1] - c[0])[None, :] * I + (c[2] - c[0])[None, :] * J
	return P, [tl]


def _tube(k, m, R, C, r1, r2, rot, grid=False):
	"""Prisma / cilindro / pirámide: k lados con m divisiones, R filas a lo alto (y de −1 a 1). Tapas: con grid
	(prismas, pirámide) la rejilla de los lados; si no, C anillos con radios (cilindro; 0 = una sola cara)."""
	ring = _ring(k, m, rot)
	K = len(ring)
	b = Build()
	y = np.linspace(-1.0, 1.0, R + 1)
	rad = r1 + (r2 - r1) * (y + 1.0) / 2.0
	p = np.zeros((R + 1, K, 3))
	p[..., 0] = ring[None, :, 0] * rad[:, None]
	p[..., 2] = ring[None, :, 1] * rad[:, None]
	p[..., 1] = y[:, None]
	b.add(p.reshape(-1, 3), [_quads(np.arange((R + 1) * K).reshape(R + 1, K), wrap_u=True)])
	for yy, r in ((-1.0, r1), (1.0, r2)):
		if r <= 1e-9:
			continue
		d2, faces = _polycap(k, m, rot, r) if grid and k in (3, 4) else _disc(ring * r, 0 if grid else C)
		b.add(np.stack([d2[:, 0], np.full(len(d2), yy), d2[:, 1]], 1), faces)
	return b


def _torus(rows_, cols_, R=1.0, r=0.35):
	u = 2.0 * math.pi * np.arange(cols_) / cols_                 # alrededor del anillo
	v = 2.0 * math.pi * np.arange(rows_) / rows_                 # alrededor del tubo
	V, U = np.meshgrid(v, u, indexing='ij')
	p = np.stack([(R + r * np.cos(V)) * np.cos(U), r * np.sin(V), (R + r * np.cos(V)) * np.sin(U)], -1).reshape(-1, 3)
	b = Build()
	b.add(p, [_quads(np.arange(rows_ * cols_).reshape(rows_, cols_), wrap_u=True, wrap_v=True)])
	return b


def build(p):
	"""p: dict con shape, detail, spherepolys, segments, sidediv, cubediv, rows, caprings.
	Devuelve P (n, 3), N (n, 3), T (t, 3) triángulos, A, B (e, 3) extremos de los segmentos de las aristas (polígonos o dual)."""
	s = p['shape']
	D = max(3, int(p['detail']))
	ref = None                                     # orientación de las caras: hacia fuera desde el centro
	line_edges = None
	if s == 'sphere':
		f = max(1, D // 3)
		sp = p['spherepolys']
		if sp == 'quads':
			b = _uvsphere(max(3, D), max(2, D // 2))
		elif sp == 'cubesphere':
			b = _cubeish(max(1, D // 3), True)
		else:
			b = _geodesic(f)
			if sp == 'hexpent':
				P0, F0, _ = _merge(b)
				b = _dual(P0, np.concatenate(F0))
	elif s == 'cube':
		b = _cubeish(max(1, int(p['cubediv'])), False)
	elif s == 'torus':
		b = _torus(max(3, D), max(3, 2 * D))
		ref = lambda c: np.stack([c[:, 0], np.zeros(len(c)), c[:, 2]], 1) / np.maximum(np.linalg.norm(c[:, [0, 2]], axis=1, keepdims=True), 1e-9)
	elif s == 'circle':
		d2, faces = _disc(_ring(max(3, int(p['segments'])), 1, math.pi / 2.0), int(p['caprings']))
		b = Build()
		b.add(np.stack([d2[:, 0], d2[:, 1], np.zeros(len(d2))], 1), faces)
		ref = lambda c: c - np.array([[0.0, 0.0, 1.0]])
	elif s == 'line':
		S = max(1, int(p['segments']))
		b = Build()
		b.add(np.stack([np.linspace(-1.0, 1.0, S + 1), np.zeros(S + 1), np.zeros(S + 1)], 1), [])
		line_edges = np.stack([np.arange(S), np.arange(1, S + 1)], 1)
	else:
		R, C, m = max(1, int(p['rows'])), max(0, int(p['caprings'])), max(1, int(p['sidediv']))
		G = bool(p['capgrid'])
		if s == 'cylinder':
			b = _tube(max(3, int(p['segments'])), 1, R, C, 1.0, 1.0, 0.0)
		elif s == 'prism':                            # Cap Grid off: tapa plana (Cap Rings es solo del cilindro)
			b = _tube(3, m, R, 0, 1.0, 1.0, 0.0, G)
		elif s == 'prism4':
			b = _tube(4, m, R, 0, 1.0, 1.0, math.pi / 4.0, G)
		else:                                         # pyramid: vértice en y = −1, como en la 1.0
			b = _tube(4, m, R, 0, 0.0, 1.2, math.pi / 4.0, G)
	P, faces, E = _merge(b, line_edges)
	# aristas de los polígonos
	if E is None:
		es = [np.stack([F[:, k], F[:, (k + 1) % F.shape[1]]], 1) for F in faces for k in range(F.shape[1])]
		E = np.concatenate(es) if es else np.zeros((0, 2), dtype=np.int64)
	E = np.sort(E, 1)
	E = E[E[:, 0] != E[:, 1]]
	E = np.unique(E, axis=0) if len(E) else E
	# triángulos del relleno (abanico por polígono) orientados hacia fuera, y normales suaves por punto
	faces_t = [F[:, [1, 2, 3, 0]] if F.shape[1] == 4 else F for F in faces]   # quads por la diagonal 1-3, como TD (cubo idéntico a la 1.0)
	ts = [np.stack([F[:, 0], F[:, k], F[:, k + 1]], 1) for F in faces_t for k in range(1, F.shape[1] - 1)]
	T = np.concatenate(ts) if ts else np.zeros((0, 3), dtype=np.int64)
	N = np.zeros_like(P)
	if len(T):
		a, bb, c = P[T[:, 0]], P[T[:, 1]], P[T[:, 2]]
		n = np.cross(bb - a, c - a)
		cen = (a + bb + c) / 3.0
		out = cen - ref(cen) if ref is not None else cen
		flip = (n * out).sum(1) < 0.0
		T[flip] = T[flip][:, [0, 2, 1]]
		n[flip] *= -1.0
		for k in range(3):
			np.add.at(N, T[:, k], n)
	l = np.linalg.norm(N, axis=1, keepdims=True)
	N = np.where(l > 1e-12, N / np.maximum(l, 1e-12), np.array([[0.0, 0.0, 1.0]]))
	# extremos de los segmentos que dibujan las aristas: los de los polígonos o, con Edge Set = Dual, del centro
	# de cada cara a la mitad de cada una de sus aristas (las dos caras de una arista se unen por su mitad)
	if p.get('edgeset') == 'dual' and faces:
		cen, ea, eb, fid = [], [], [], []
		off = 0
		for F in faces:
			L = F.shape[1]
			cen.append(P[F].mean(1))
			for k in range(L):
				ea.append(F[:, k])
				eb.append(F[:, (k + 1) % L])
				fid.append(off + np.arange(len(F)))
			off += len(F)
		C = np.concatenate(cen)
		ea, eb, fid = np.concatenate(ea), np.concatenate(eb), np.concatenate(fid)
		A, B = C[fid], (P[ea] + P[eb]) * 0.5
		if s == 'sphere':                              # sobre la superficie (en caras curvas el centro queda dentro)
			A /= np.linalg.norm(A, axis=1, keepdims=True)
			B /= np.linalg.norm(B, axis=1, keepdims=True)
		elif s == 'torus':
			def onto(X):
				ring = X * np.array([[1.0, 0.0, 1.0]])
				ring /= np.maximum(np.linalg.norm(ring, axis=1, keepdims=True), 1e-9)
				d = X - ring
				return ring + 0.35 * d / np.maximum(np.linalg.norm(d, axis=1, keepdims=True), 1e-9)
			A, B = onto(A), onto(B)
	else:
		A, B = P[E[:, 0]], P[E[:, 1]]
	return P.astype(np.float32), N.astype(np.float32), T, A.astype(np.float32), B.astype(np.float32)


def params(comp):
	c = comp.par
	return {'shape': c.Shape.eval(), 'detail': c.Detail.eval(), 'spherepolys': c.Spherepolys.eval(),
			'segments': c.Segments.eval(), 'sidediv': c.Sidediv.eval(), 'cubediv': c.Cubediv.eval(),
			'rows': c.Rows.eval(), 'caprings': c.Caprings.eval(), 'capgrid': c.Capgrid.eval(), 'edgeset': c.Edgeset.eval()}


def onCook(scriptOp):
	comp = scriptOp.parent()
	P, N, T, A, B = build(params(comp))
	ne, npt, nt = len(A), len(P), len(T)
	re, rp, rt = rows(ne), rows(npt), rows(nt)
	img = np.zeros((2 * re + 2 * rp + rt, W, 4), dtype=np.float32)

	def put(row0, arr, nrows, w=1.0):
		flat = np.zeros((nrows * W, 4), dtype=np.float32)
		flat[:len(arr), :3] = arr
		flat[:len(arr), 3] = w
		img[row0:row0 + nrows] = flat.reshape(nrows, W, 4)
	if ne:
		put(0, A, re)
		put(re, B, re)
	if npt:
		put(2 * re, P, rp)
		put(2 * re + rp, N, rp)
	if nt:
		put(2 * re + 2 * rp, T.astype(np.float32), rt)        # índices exactos en float32 hasta 16 M
	scriptOp.copyNumpyArray(img)
	t = comp.op('geo_info')
	new = [['edges', str(ne)], ['points', str(npt)], ['tris', str(nt)], ['erows', str(re)], ['prows', str(rp)], ['trows', str(rt)]]
	if [[c.val for c in r] for r in t.rows()] != new:
		t.clear()
		t.appendRows(new)
	return
'''
gd = make(textDAT, 'geo_script', -775, 300)
gd.par.language = 'python'
gd.text = GEO
gt = make(scriptTOP, 'geo_data', -425, 300)
setpar(gt, 'callbacks', 'geo_script')
for d in list(gt.docked):
	if d is not gd:
		d.destroy()
setpar(gt, 'format', 'rgba32float')

# ---------------------------------------------------------------------------
# 5. Shaders
# ---------------------------------------------------------------------------
XFORM = '''
uniform vec4 uXf;       // x, y, z = giro del objeto (rad), w = tamaño
uniform vec4 uShape;    // x = forma, y = escala de alto, z = radio del toro, w = grosor del toro (× reposo 0,35)
mat3 RotXYZ(vec3 a)
{
	float cx = cos(a.x), sx = sin(a.x), cy = cos(a.y), sy = sin(a.y), cz = cos(a.z), sz = sin(a.z);
	mat3 rx = mat3(1.0, 0.0, 0.0,  0.0, cx, sx,  0.0, -sx, cx);
	mat3 ry = mat3(cy, 0.0, -sy,  0.0, 1.0, 0.0,  sy, 0.0, cy);
	mat3 rz = mat3(cz, sz, 0.0,  -sz, cz, 0.0,  0.0, 0.0, 1.0);
	return rz * ry * rx;
}
// dimensiones de la forma (sobre la geometría en reposo: alto ±1, toro de radio 1 y grosor 0,35)
bool HasHeight() { int k = int(uShape.x + 0.5); return k == 2 || k == 3 || k == 5 || k == 6; }
vec3 ShapeXform(vec3 p)
{
	if (int(uShape.x + 0.5) == 4)
	{
		float l = length(p.xz);
		vec3 dir = l > 1e-6 ? vec3(p.x / l, 0.0, p.z / l) : vec3(1.0, 0.0, 0.0);
		return dir * uShape.z + (p - dir) * uShape.w;          // centro del tubo + desplazamiento escalado
	}
	if (HasHeight())
		p.y *= uShape.y;
	return p;
}
vec3 ShapeNrm(vec3 n)
{
	return HasHeight() ? normalize(vec3(n.x, n.y / max(uShape.y, 1e-3), n.z)) : n;
}
// ---- deformación (fase 2) ----
vec3 Deform(vec3 p) { return p; }
// ---- fin deformación ----
uniform vec4 uMove;     // xyz = desplazamiento en el mundo (Move de build2: la figura por la pantalla)
vec3 ObjToWorld(vec3 p) { return RotXYZ(uXf.xyz) * (Deform(ShapeXform(p)) * uXf.w) + uMove.xyz; }
vec3 NrmToWorld(vec3 n) { return RotXYZ(uXf.xyz) * ShapeNrm(n); }
'''
FILL_V = '''// fill_mat (vertex): una instancia = un triángulo de geo_data (v1.1); la esquina sale del triángulo molde.
// Posición y normal en el espacio de la cámara; posición en reposo para el gradiente
uniform sampler2D sGeo;
uniform vec4 uGeo;      // x = filas de aristas (R), y = filas de puntos (Rp), z = nº de triángulos, w = triángulos por lote
out vec3 vView;
out vec3 vNrm;
out vec3 vRest;
out vec3 vLightV;       // luz (fija en el mundo) en el espacio de la cámara
uniform vec4 uLight;
''' + XFORM + '''
void main()
{
	int R = int(uGeo.x + 0.5), Rp = int(uGeo.y + 0.5);
	vec3 t = TDPos();                                          // molde: (esquina, nº en el lote, 0)
	int k = int(t.x + 0.5);
	int i = TDInstanceID() * int(uGeo.w + 0.5) + int(t.y + 0.5);
	if (i >= int(uGeo.z + 0.5))
	{
		gl_Position = vec4(2.0, 2.0, 2.0, 1.0);                // lote incompleto: triángulo a un punto, fuera
		vView = vNrm = vRest = vLightV = vec3(0.0);
		return;
	}
	vec4 tri = texelFetch(sGeo, ivec2(i % 1024, 2 * R + 2 * Rp + i / 1024), 0);
	int pi = int((k == 0 ? tri.x : k == 1 ? tri.y : tri.z) + 0.5);
	ivec2 pc = ivec2(pi % 1024, 2 * R + pi / 1024);
	vec3 p = texelFetch(sGeo, pc, 0).xyz;
	vec3 n = texelFetch(sGeo, pc + ivec2(0, Rp), 0).xyz;
	vRest = p;
	mat4 C = uTDMats[TDCameraIndex()].cam;
	vec4 view = C * vec4(ObjToWorld(p), 1.0);
	vView = view.xyz;
	vNrm = mat3(C) * NrmToWorld(n);
	vLightV = mat3(C) * uLight.xyz;
	gl_Position = uTDMats[TDCameraIndex()].proj * view;
}
'''
PATTERN = '''
// ---- Surface Lines (v1.1): líneas sobre la superficie con ancho exacto en px (fwidth), en el relleno o en pattern_mat ----
uniform vec4 uPat;      // x = tipo (0 off, 1 contours, 2 meridians, 3 contours + meridians, 4 hatch, 5 cross hatch), y = nº de contornos, z = meridianos, w = ancho (px)
uniform vec4 uPat2;     // x = Warp, y = escala del Warp, z = tiempo del Warp, w = Flow (desplazamiento, en líneas)
uniform vec4 uPat3;     // x = estilo (0 solid, 1 dashed, 2 dotted), y = guiones, z = largo del guion, w = Shade → Width
uniform vec4 uPat4;     // xyz = eje (objeto), w = separación del rayado (px)
uniform vec4 uPat5;     // x = ángulo del rayado (rad), y = facetado
uniform vec4 uPatCol;
const float PTAU = 6.28318530718;
uint PHash(uvec3 q)
{
	uint h = q.x * 73856093u ^ q.y * 19349663u ^ q.z * 83492791u;
	h ^= h >> 16; h *= 0x7feb352du;
	h ^= h >> 15; h *= 0x846ca68bu;
	h ^= h >> 16; return h;
}
float PCorner(ivec3 i) { return float(PHash(uvec3(i + 4096)) & 0xFFFFu) / 32767.5 - 1.0; }
float PNoise(vec3 p)                            // ruido de valor 3D suave en [−1, 1]
{
	ivec3 i = ivec3(floor(p));
	vec3 f = fract(p);
	f = f * f * (3.0 - 2.0 * f);
	float x00 = mix(PCorner(i), PCorner(i + ivec3(1, 0, 0)), f.x);
	float x10 = mix(PCorner(i + ivec3(0, 1, 0)), PCorner(i + ivec3(1, 1, 0)), f.x);
	float x01 = mix(PCorner(i + ivec3(0, 0, 1)), PCorner(i + ivec3(1, 0, 1)), f.x);
	float x11 = mix(PCorner(i + ivec3(0, 1, 1)), PCorner(i + ivec3(1, 1, 1)), f.x);
	return mix(mix(x00, x10, f.y), mix(x01, x11, f.y), f.z);
}
// derivada de una coordenada cíclica (ángulo × nº entero): sin el salto de la costura
float PCyclicFw(float g) { return min(fwidth(g), fwidth(fract(g + 0.5))); }
// cobertura de una familia de líneas: f = coordenada (una línea por entero), fw = su derivada, g / fwg = coordenada a lo largo
float PLayer(float f, float fw, float g, float fwg, float hw)
{
	if (hw <= 0.0 || fw < 1e-5) return 0.0;                         // cara perpendicular al eje (tapa): sin líneas
	float dA = abs(fract(f + 0.5) - 0.5) / fw;                      // px a la línea más cercana
	int st = int(uPat3.x + 0.5);
	if (st == 2)                                                    // Dotted: puntos redondos a lo largo
	{
		float dB = abs(fract(g) - 0.5) / max(fwg, 1e-6);
		return clamp(hw - length(vec2(dA, dB)) + 0.5, 0.0, 1.0);
	}
	float c = clamp(hw - dA + 0.5, 0.0, 1.0);
	if (st == 1)                                                    // Dashed: guiones de largo Dash Length
	{
		float half_ = uPat3.z * 0.5;
		c *= clamp((half_ - abs(fract(g) - half_)) / max(fwg, 1e-6) + 0.5, 0.0, 1.0);
	}
	return c;
}
float Pattern(vec3 rest, vec3 N, vec3 L)
{
	int ty = int(uPat.x + 0.5);
	vec3 a = normalize(uPat4.xyz);
	vec3 t1 = normalize(cross(a, abs(a.x) < 0.9 ? vec3(1.0, 0.0, 0.0) : vec3(0.0, 1.0, 0.0)));
	vec3 t2 = cross(a, t1);
	float h = dot(rest, a);                                         // altura a lo largo del eje
	float ang = atan(dot(rest, t2), dot(rest, t1)) / PTAU;          // vuelta alrededor del eje (−0,5..0,5)
	float wn = uPat2.x != 0.0 ? PNoise(rest * uPat2.y + vec3(0.0, uPat2.z, uPat2.z * 0.7)) * uPat2.x : 0.0;
	float sh = dot(N, L) * 0.5 + 0.5;                               // 0 en la sombra, 1 en la luz
	float k = uPat3.w;                                              // Shade → Width: > 0 más gruesas en la sombra, < 0 en la luz
	float tt = k >= 0.0 ? 1.0 - sh : sh;
	float hw = uPat.w * 0.5 * mix(1.0, 2.0 * tt, abs(k));
	float hw2 = uPat.w * 0.5 * mix(1.0, 2.0 * max(0.0, 2.0 * tt - 1.0), abs(k));   // 2.ª trama: solo la mitad más marcada
	// todas las derivadas aquí, fuera de ramas que dependan del píxel
	float fc = (h + wn) * uPat.y * 0.5 + uPat2.w;                   // Contours
	float fwc = fwidth(fc);
	float fm = (ang + wn * 0.25) * floor(uPat.z + 0.5);             // Meridians (nº entero: cierran la vuelta)
	float fwm = PCyclicFw(fm);
	float gc = ang * uPat3.y;                                       // a lo largo de un contorno (vuelta)
	float fwgc = PCyclicFw(gc);
	float gm = h * uPat3.y * 0.5;                                   // a lo largo de un meridiano (altura)
	float fwgm = fwidth(gm);
	vec2 sp = gl_FragCoord.xy / max(uPat4.w, 1.0);                  // rayado en pantalla
	vec2 hd = vec2(cos(uPat5.x), sin(uPat5.x));
	float s1 = dot(sp, hd), s2 = dot(sp, vec2(-hd.y, hd.x));
	float fws1 = fwidth(s1), fws2 = fwidth(s2);
	float cov = 0.0;
	if (ty == 1 || ty == 3) cov = max(cov, PLayer(fc, fwc, gc, fwgc, hw));
	if (ty == 2 || ty == 3) cov = max(cov, PLayer(fm, fwm, gm, fwgm, hw));
	if (ty == 4 || ty == 5) cov = max(cov, PLayer(s1, fws1, s2 * 0.5, fws2 * 0.5, hw));
	if (ty == 5)                                                    // 2.ª trama: con Shade → Width, solo en la mitad marcada
		cov = max(cov, PLayer(s2, fws2, s1 * 0.5, fws1 * 0.5, hw2));
	return cov;
}
// ---- fin Surface Lines ----
'''
FILL_P = '''// fill_mat (pixel): solo profundidad / Flat / Toon / Gradient + Surface Lines (Visible); premultiplicado
uniform vec4 uFillM;    // x = modo (0 solo profundidad, 1 flat, 2 toon, 3 gradient), y = pasos toon, z = facetado, w = eje (0 altura, 1 profundidad, 2 borde)
uniform vec4 uColA;
uniform vec4 uColB;
uniform vec4 uColC;
uniform vec4 uLight;    // xyz = luz (mundo), w = colores del gradiente
uniform vec4 uDepth;    // x = distancia de la cámara, y = radio aprox.
uniform vec4 uGrad;     // x = Start, y = End, z = Mid (color 2), w = Bands (0 = suave)
uniform vec4 uGrad2;    // x = Repeat, y = Mirror, z = Flow (desplazamiento), w = ángulo en pantalla (rad)
uniform vec4 uGradAx;   // xyz = eje propio (objeto)
uniform vec4 uScr;      // xy = resolución de salida
uniform vec4 uLit;      // x = Ambient, y = Fill Light, z = Specular, w = Gloss
uniform vec4 uLit2;     // x = Rim, y = Rim Power, z = Bands (0 = suave)
in vec3 vView;
in vec3 vNrm;
in vec3 vRest;
in vec3 vLightV;
layout(location = 0) out vec4 oFragColor;
layout(location = 1) out vec4 oData;            // profundidad lineal y máscara, para el contorno (Outline)
''' + PATTERN + '''
void main()
{
	TDCheckDiscard();
	oData = vec4(-vView.z, 1.0, 0.0, 1.0);
	int mode = int(uFillM.x + 0.5);
	vec3 V = normalize(-vView);
	vec3 N = uFillM.z > 0.5 ? normalize(cross(dFdx(vView), dFdy(vView))) : normalize(vNrm);
	if (dot(N, V) < 0.0) N = -N;
	float pc = uPat.x > 0.5 ? Pattern(vRest, N, normalize(vLightV)) : 0.0;
	vec4 lc = vec4(uPatCol.rgb * uPatCol.a, uPatCol.a) * pc;            // Surface Lines encima del relleno
	if (mode == 0)
	{
		oFragColor = TDOutputSwizzle(lc);         // sin relleno: solo tapa (profundidad) y las Surface Lines
		return;
	}
	vec4 c;
	if (mode == 1)
		c = uColA;
	else if (mode == 2)
	{
		float d = dot(N, normalize(vLightV)) * 0.5 + 0.5;   // luz fija en el mundo
		float n = max(uFillM.y, 2.0);
		float s = min(floor(d * n), n - 1.0) / (n - 1.0);
		c = mix(uColB, uColA, s);
	}
	else if (mode == 3)
	{
		// Gradient (v1.1): coordenada por eje → Start / End → Repeat + Flow (Mirror = ida y vuelta) → Bands → colores
		int ax = int(uFillM.w + 0.5);
		vec2 sc = (gl_FragCoord.xy - uScr.xy * 0.5) / max(uScr.y, 1.0);   // pantalla, alto = 1
		float t = ax == 0 ? vRest.y * 0.5 + 0.5
				: ax == 1 ? (-vView.z - (uDepth.x - uDepth.y)) / (2.0 * uDepth.y)
				: ax == 2 ? 1.0 - abs(dot(N, V))
				: ax == 3 ? dot(vRest, normalize(uGradAx.xyz)) * 0.5 + 0.5
				: dot(sc, vec2(cos(uGrad2.w), sin(uGrad2.w))) + 0.5;
		float e = uGrad.y - uGrad.x;
		t = (t - uGrad.x) / (abs(e) < 1e-4 ? 1e-4 : e);
		if (uGrad2.x != 1.0 || uGrad2.y > 0.5 || uGrad2.z != 0.0)
		{
			t = t * uGrad2.x + uGrad2.z;
			t = uGrad2.y > 0.5 ? 1.0 - abs(fract(t * 0.5) * 2.0 - 1.0) : fract(t);
		}
		t = clamp(t, 0.0, 1.0);
		float nb = floor(uGrad.w + 0.5);
		if (nb >= 2.0)
			t = min(floor(t * nb), nb - 1.0) / (nb - 1.0);                // Bands: tramos planos
		float mid = clamp(uGrad.z, 0.001, 0.999);
		c = uLight.w > 2.5 ? (t < mid ? mix(uColA, uColB, t / mid) : mix(uColB, uColC, (t - mid) / (1.0 - mid))) : mix(uColA, uColB, t);
	}
	else
	{
		// Lit (v1.1): luz principal (Color 2 → Color 1) + ambiente + relleno desde la cámara + brillo especular y
		// borde en Color 3; Bands lo pasa a tramos (look toon con brillo)
		vec3 L = normalize(vLightV);
		float d = max(dot(N, L), 0.0);
		float nb = floor(uLit2.z + 0.5);
		if (nb >= 2.0)
			d = min(floor(d * nb), nb - 1.0) / (nb - 1.0);
		float lit = clamp(uLit.x + (1.0 - uLit.x) * d + uLit.y * max(dot(N, V), 0.0) * 0.5, 0.0, 1.0);
		c = mix(uColB, uColA, lit);
		float sp = pow(max(dot(N, normalize(L + V)), 0.0), max(uLit.w, 1.0)) * uLit.z;
		float rim = pow(1.0 - max(dot(N, V), 0.0), max(uLit2.y, 0.1)) * uLit2.x;
		if (nb >= 2.0)
		{
			sp = step(0.5, sp) * uLit.z;
			rim = step(0.5, rim) * uLit2.x;
		}
		c.rgb += uColC.rgb * uColC.a * (sp + rim);
	}
	oFragColor = TDOutputSwizzle(lc + vec4(c.rgb * c.a, c.a) * (1.0 - lc.a));
}
'''
PAT_P = '''// pattern_mat (pixel): Surface Lines con visibilidad All (todas las caras, sin profundidad); premultiplicado
in vec3 vView;
in vec3 vNrm;
in vec3 vRest;
in vec3 vLightV;
layout(location = 0) out vec4 oFragColor;
layout(location = 1) out vec4 oData;
''' + PATTERN + '''
void main()
{
	TDCheckDiscard();
	oData = vec4(0.0);
	vec3 V = normalize(-vView);
	vec3 N = uPat5.y > 0.5 ? normalize(cross(dFdx(vView), dFdy(vView))) : normalize(vNrm);
	if (dot(N, V) < 0.0) N = -N;
	float pc = Pattern(vRest, N, normalize(vLightV));
	if (pc < 0.002) discard;
	oFragColor = TDOutputSwizzle(vec4(uPatCol.rgb * uPatCol.a, uPatCol.a) * pc);
}
'''
EDGE_V = '''// edges_mat (vertex): una instancia = una arista; la tira se ensancha en px de pantalla
uniform sampler2D sGeo;
uniform vec4 uEdge;     // x = filas de aristas, y = ancho (px), z = sesgo hacia la cámara (unidades del mundo)
uniform vec4 uRes;
out vec2 vData;         // x = px de través (con signo), y = medio ancho
''' + XFORM + '''
vec2 toPx(vec4 c) { return c.xy / c.w * uRes.xy * 0.5; }
void main()
{
	int i = TDInstanceID();
	int R = int(uEdge.x + 0.5);
	ivec2 ci = ivec2(i % 1024, i / 1024);
	vec3 a = texelFetch(sGeo, ci, 0).xyz;
	vec3 b = texelFetch(sGeo, ci + ivec2(0, R), 0).xyz;
	mat4 C = uTDMats[TDCameraIndex()].cam, Pm = uTDMats[TDCameraIndex()].proj;
	// sesgo en el espacio de la cámara (en NDC, con perspectiva, valía ~0,3 unidades a 9 de distancia)
	vec4 va = C * vec4(ObjToWorld(a), 1.0);
	vec4 vb = C * vec4(ObjToWorld(b), 1.0);
	va.xyz += normalize(-va.xyz) * uEdge.z;
	vb.xyz += normalize(-vb.xyz) * uEdge.z;
	vec4 ca = Pm * va;
	vec4 cb = Pm * vb;
	vec3 P0 = TDPos();
	float u = clamp(P0.x + 0.5, 0.0, 1.0);
	float side = P0.y > 0.0 ? 1.0 : -1.0;
	vec2 dir = toPx(cb) - toPx(ca);
	dir = dot(dir, dir) > 1e-8 ? normalize(dir) : vec2(1.0, 0.0);
	float hw = (uEdge.y * 0.5 + 1.0) * clamp(uXf.w / 0.05, 0.0, 1.0);   // +1 px de borde suave; con la figura a ~0 (Modulate), nada
	vec4 c0 = mix(ca, cb, u);
	vec2 off = vec2(-dir.y, dir.x) * side * hw + dir * (u * 2.0 - 1.0) * hw * 0.5;   // ancho + media tapa en los extremos
	c0.xy += off / (uRes.xy * 0.5) * c0.w;
	gl_Position = c0;
	vData = vec2(side * hw, hw);
}
'''
EDGE_P = '''// edges_mat (pixel): borde suave de 1 px; premultiplicado
uniform vec4 uLineCol;
in vec2 vData;
layout(location = 0) out vec4 oFragColor;
layout(location = 1) out vec4 oData;
void main()
{
	TDCheckDiscard();
	oData = vec4(0.0);
	float a = clamp(vData.y - abs(vData.x), 0.0, 1.0) * uLineCol.a;
	if (a < 0.002) discard;
	oFragColor = TDOutputSwizzle(vec4(uLineCol.rgb * a, a));
}
'''
PT_V = '''// points_mat (vertex): un quad en px por punto
uniform sampler2D sGeo;
uniform sampler2D sDepth;  // profundidad lineal del relleno (x) y máscara (y), de depth_render
uniform vec4 uPt;       // x = fila del primer punto, y = tamaño (px), z = sesgo mínimo hacia la cámara (mundo), w = forma
uniform vec4 uPt2;      // x = grosor del trazo (px), y = filas de puntos, z = ocultar los de detrás, w = margen (mundo)
uniform vec4 uRes;
uniform vec4 uCover;    // x = Coverage, y = modo (0 random, 1 x, 2 y, 3 z, 4 radial), z = Fade, w = Invert
uniform vec4 uCover2;   // x = semilla
out vec2 vLocal;        // px desde el centro
out float vVis;         // escala del punto (Coverage con Fade)
''' + XFORM + '''
uint CoverHash(uint x)
{
	x ^= x >> 16; x *= 0x7feb352du;
	x ^= x >> 15; x *= 0x846ca68bu;
	x ^= x >> 16; return x;
}
void main()
{
	int i = TDInstanceID();
	int R0 = int(uPt.x + 0.5);
	vec3 p = texelFetch(sGeo, ivec2(i % 1024, R0 + i / 1024), 0).xyz;
	// Coverage: rango del punto (al azar, a lo largo de un eje o desde el centro, en reposo) frente a la
	// cobertura; con Fade los que entran / salen crecen / encogen. Cobertura 1 = todos enteros, 0 = ninguno
	int cm = int(uCover.y + 0.5);
	float rk = cm == 0 ? float(CoverHash(uint(i) * 2654435761u + uint(uCover2.x) * 40503u + 17u) & 0xFFFFFFu) / 16777216.0
			 : cm <= 3 ? clamp(p[cm - 1] / 1.5 * 0.5 + 0.5, 0.0, 1.0)
			 : clamp(length(p) / 1.5, 0.0, 1.0);
	if (uCover.w > 0.5) rk = 1.0 - rk;
	float cf = max(uCover.z, 1e-3);
	vVis = clamp((uCover.x * (1.0 + cf) - rk) / cf, 0.0, 1.0) * clamp(uXf.w / 0.05, 0.0, 1.0);   // figura a ~0: sin puntos
	if (vVis <= 0.0)
	{
		gl_Position = vec4(2.0, 2.0, 2.0, 1.0);
		vLocal = vec2(0.0);
		return;
	}
	mat4 Pm = uTDMats[TDCameraIndex()].proj;
	mat4 C = uTDMats[TDCameraIndex()].cam;
	vec4 v = C * vec4(ObjToWorld(p), 1.0);
	if (uPt2.z > 0.5)
	{
		// el punto entero o nada: se mira la profundidad del relleno en el píxel de su centro. Delante (o en el
		// borde, o sin figura detrás) se dibuja entero y sin prueba de profundidad; detrás, fuera entero.
		// Vale para convexas, el toro, el facetado y cualquier deformación
		vec4 cc = Pm * v;
		vec4 sd = texture(sDepth, cc.xy / cc.w * 0.5 + 0.5);
		if (sd.y > 0.5 && -v.z > sd.x / sd.y + uPt2.w)
		{
			gl_Position = vec4(2.0, 2.0, 2.0, 1.0);
			vLocal = vec2(0.0);
			vVis = 0.0;
			return;
		}
	}
	float r = (uPt.y * 0.5 + uPt2.x * 0.5) * vVis + 1.0;       // radio del quad en px: forma + medio trazo (× Coverage) + borde
	// el punto entero delante de lo que le rodea: se acerca a la cámara su propio radio (px → mundo a su
	// profundidad). Si no, las caras junto al vértice lo cortaban; ahora o se ve entero o lo tapa algo de verdad
	float wpp = 2.0 * (Pm * v).w / (Pm[1][1] * uRes.y);           // unidades del mundo por px (perspectiva y orto)
	v.xyz += normalize(-v.xyz) * max(uPt.z, r * wpp * 1.2);
	vec4 c = Pm * v;
	vLocal = TDPos().xy * 2.0 * r;
	c.xy += vLocal / (uRes.xy * 0.5) * c.w;
	gl_Position = c;
}
'''
PT_P = '''// points_mat (pixel): Circle / Square / Diamond / Triangle / Cross por SDF (radio 1), borde suave; premultiplicado
uniform vec4 uPt;       // y = tamaño (px), w = forma
uniform vec4 uPt2;      // x = grosor del trazo (px)
uniform vec4 uPtCol;    // relleno
uniform vec4 uStroke;   // trazo
in vec2 vLocal;
in float vVis;
layout(location = 0) out vec4 oFragColor;
layout(location = 1) out vec4 oData;
float sdTri(vec2 p)
{
	const float k = 1.7320508;
	float r = 0.87;
	p.y += 0.25;
	p.x = abs(p.x) - r;
	p.y = p.y + r / k;
	if (p.x + k * p.y > 0.0) p = vec2(p.x - k * p.y, -k * p.x - p.y) / 2.0;
	p.x -= clamp(p.x, -2.0 * r, 0.0);
	return -length(p) * sign(p.y);
}
float sdCross(vec2 p)
{
	p = abs(p);
	p = p.y > p.x ? p.yx : p;
	vec2 q = p - vec2(1.0, 0.3);
	float k = max(q.y, q.x);
	vec2 w = k > 0.0 ? q : vec2(0.3 - p.x, -k);
	return sign(k) * length(max(w, 0.0));
}
float Sdf(vec2 p, int k)
{
	if (k == 0) return length(p) - 1.0;
	if (k == 1) { vec2 d = abs(p) - vec2(0.85); return length(max(d, 0.0)) + min(max(d.x, d.y), 0.0); }
	if (k == 2) return (abs(p.x) + abs(p.y) - 1.0) * 0.7071068;
	if (k == 3) return sdTri(p);
	return sdCross(p);
}
void main()
{
	TDCheckDiscard();
	oData = vec4(0.0);
	float r = max(uPt.y * 0.5 * vVis, 0.5);
	float sw = uPt2.x * vVis;
	float d = Sdf(vLocal / r, int(uPt.w + 0.5)) * r;          // distancia en px
	float fa = clamp(0.5 - d, 0.0, 1.0);
	float sa = sw > 0.0 ? clamp(0.5 - (abs(d) - sw * 0.5), 0.0, 1.0) : 0.0;   // trazo centrado en el borde
	vec4 st = vec4(uStroke.rgb, 1.0) * uStroke.a * sa;
	vec4 fi = vec4(uPtCol.rgb, 1.0) * uPtCol.a * fa;
	vec4 col = st + fi * (1.0 - st.a);
	if (col.a < 0.002) discard;
	oFragColor = TDOutputSwizzle(col);
}
'''

def shader(name, text, x, y):
	d = make(textDAT, name, x, y)
	d.par.language = 'glsl'
	d.text = text
	return d

def uniforms(g, items):
	g.seq.vec.numBlocks = len(items)
	for i, (uname, exprs) in enumerate(items):
		setpar(g, 'vec%dname' % i, uname)
		for cn in 'xyzw':
			pv = getattr(g.par, 'vec%dvalue%s' % (i, cn))
			pv.mode = ParMode.CONSTANT
			pv.val = 0
		for cn, e in zip('xyzw', exprs):
			if e is not None:
				setexpr(g, 'vec%dvalue%s' % (i, cn), e)

def samplers(m, items):
	m.seq.sampler.numBlocks = len(items)
	for i, (sname, top) in enumerate(items):
		setpar(m, 'sampler%dname' % i, sname)
		setpar(m, 'sampler%dtop' % i, top)

def material(name, vtext, ptext, x, y):
	v = shader(name + '_vertex', vtext, x, y + 150)
	p = shader(name + '_pixel', ptext, x + 175, y + 150)
	m = make(glslMAT, name, x, y)
	setpar(m, 'vdat', v.name)
	setpar(m, 'pdat', p.name)
	setpar(m, 'blending', True)
	setpar(m, 'srcblend', 'one')
	setpar(m, 'destblend', 'omsa')
	for d in list(m.docked):
		if d not in (v, p):
			d.destroy()
	return m

XF = ('math.radians(%sRotx.eval())' % P, 'math.radians(%sRoty.eval())' % P, 'math.radians(%sRotz.eval())' % P, P + 'Size')
SHP = ("%r.index(%sShape.eval())" % (SHAPES, P), '%sHeight.eval() / 2' % P, P + 'Torusradius', '%sTorusthick.eval() / 0.35' % P)
RES = (U + 'out_size(parent())[0]', U + 'out_size(parent())[1]')   # out_size: build2 define size() (tamaño de la figura)
LCOL = tuple(P + 'Linecolor' + c for c in 'rgba')

fm = material('fill_mat', FILL_V, FILL_P, -425, 600)
samplers(fm, [('sGeo', 'geo_data')])
uniforms(fm, [
	('uGeo', ('max(1, %sinfo(parent(), "erows"))' % U, 'max(1, %sinfo(parent(), "prows"))' % U, '%sinfo(parent(), "tris")' % U, str(TRI_BATCH))),
	('uXf', XF),
	('uShape', SHP),
	('uFillM', ("%r.index(%sFill.eval())" % (FILLS, P), 'int(%sToonsteps.eval())' % P,
				'float(%sFaceted)' % P, "['height', 'depth', 'rim', 'axis', 'screen'].index(%sGradaxis.eval())" % P)),
	('uColA', tuple(P + 'Color1' + c for c in 'rgba')),
	('uColB', tuple(P + 'Color2' + c for c in 'rgba')),
	('uColC', tuple(P + 'Color3' + c for c in 'rgba')),
	('uLight', (U + 'light(parent(), 0)', U + 'light(parent(), 1)', U + 'light(parent(), 2)', 'int(%sGradcount.eval())' % P)),
	('uDepth', (P + 'Camdist', '1.2 * %sSize.eval()' % P)),
])
setpar(fm, 'cullface', 'neither')
setpar(fg, 'material', 'fill_mat')
setpar(fg, 'drawpriority', 3)                              # el número más alto se dibuja antes

# Surface Lines: el relleno las dibuja con Visible; pattern_geo (mismos triángulos, sin profundidad) con All.
# Tiempo del Warp y Flow: build2 (tempo / audio)
def pat_uniforms(pass_all):
	return [
		('uPat', ('%spat_mode(parent(), %s)' % (U, pass_all), P + 'Patterncount', P + 'Patternmer', P + 'Patternwidth')),
		('uPat2', (P + 'Patternwarp', P + 'Patternwarpscale', '0', '0')),
		('uPat3', ("['solid', 'dashed', 'dotted'].index(%sPatternstyle.eval())" % P, P + 'Patterndash', P + 'Patternduty', P + 'Patternshade')),
		('uPat4', ('%spat_axis(parent(), 0)' % U, '%spat_axis(parent(), 1)' % U, '%spat_axis(parent(), 2)' % U, P + 'Hatchspacing')),
		('uPat5', ('math.radians(%sHatchangle.eval())' % P, 'float(%sFaceted)' % P)),
		('uPatCol', tuple(P + 'Patterncolor' + c for c in 'rgba')),
	]

def add_uniforms(g, items):
	"""Añade uniforms a los que ya tiene un GLSL MAT (uniforms() los sustituye todos)."""
	n0 = g.seq.vec.numBlocks
	g.seq.vec.numBlocks = n0 + len(items)
	for j, (uname, exprs) in enumerate(items):
		i = n0 + j
		setpar(g, 'vec%dname' % i, uname)
		for cn in 'xyzw':
			pv = getattr(g.par, 'vec%dvalue%s' % (i, cn))
			pv.mode = ParMode.CONSTANT
			pv.val = 0
		for cn, e in zip('xyzw', exprs):
			setexpr(g, 'vec%dvalue%s' % (i, cn), e)

add_uniforms(fm, pat_uniforms(False))
add_uniforms(fm, [                                       # v1.1: rampa del Gradient y Lit (Flow del Gradient: build2)
	('uGrad', (P + 'Gradstart', P + 'Gradend', P + 'Gradmid', P + 'Gradbands')),
	('uGrad2', (P + 'Gradrepeat', 'float(%sGradmirror)' % P, '0', 'math.radians(%sGradangle.eval())' % P)),
	('uGradAx', ('%sgrad_axis(parent(), 0)' % U, '%sgrad_axis(parent(), 1)' % U, '%sgrad_axis(parent(), 2)' % U)),
	('uScr', RES),
	('uLit', (P + 'Litambient', P + 'Litfill', P + 'Litspec', P + 'Litgloss')),
	('uLit2', (P + 'Litrim', P + 'Litrimpow', P + 'Litbands')),
])
ptm = material('pattern_mat', FILL_V, PAT_P, -75, 600)
samplers(ptm, [('sGeo', 'geo_data')])
uniforms(ptm, [
	('uGeo', ('max(1, %sinfo(parent(), "erows"))' % U, 'max(1, %sinfo(parent(), "prows"))' % U, '%sinfo(parent(), "tris")' % U, str(TRI_BATCH))),
	('uXf', XF),
	('uShape', SHP),
	('uLight', (U + 'light(parent(), 0)', U + 'light(parent(), 1)', U + 'light(parent(), 2)')),
] + pat_uniforms(True))
setpar(ptm, 'cullface', 'neither')
setpar(ptm, 'depthtest', False)
setpar(ptm, 'depthwriting', False)
ptg = make(geometryCOMP, 'pattern_geo', -75, 0)
for o in list(ptg.children):
	if o.name not in ('tris', 'tris_script'):
		o.destroy()
psd = make(textDAT, 'tris_script', -175, 0, ptg)
psd.par.language = 'python'
psd.text = TRIS
pso = make(scriptSOP, 'tris', 0, 0, ptg)
setpar(pso, 'callbacks', 'tris_script')
for d in list(pso.docked):
	if d is not psd:
		d.destroy()
pso.render = pso.display = True
setpar(ptg, 'material', 'pattern_mat')
setpar(ptg, 'instancing', True)
setpar(ptg, 'instancecountmode', 'manual')
setexpr(ptg, 'numinstances', 'max(1, -(-%sinfo(parent(), "tris") // %d))' % (U, TRI_BATCH))
setpar(ptg, 'drawpriority', 2)

# el contorno ya no es un casco de caras traseras (terminaba en punta donde la silueta se mete detrás
# de la propia figura): ahora se dibuja en imagen desde la profundidad (ol_* más abajo)
for n in ('outline_mat', 'outline_mat_vertex', 'outline_mat_pixel', 'outline_mat_info', 'outline_geo'):
	if comp.op(n) is not None:
		comp.op(n).destroy()

em = material('edges_mat', EDGE_V, EDGE_P, 275, 600)
samplers(em, [('sGeo', 'geo_data')])
uniforms(em, [('uXf', XF), ('uShape', SHP), ('uEdge', ('max(1, %sinfo(parent(), "erows"))' % U, P + 'Linewidth', '0.012 * %sSize.eval()' % P)), ('uRes', RES), ('uLineCol', LCOL)])
setpar(em, 'cullface', 'neither')
setpar(em, 'depthwriting', False)
setexpr(em, 'depthtest', "%sLines.eval() == 'visible'" % P)
eg = make(geometryCOMP, 'edges_geo', 275, 0)
for o in list(eg.children):
	if o.name != 'strip':
		o.destroy()
st = make(rectangleSOP, 'strip', 0, 0, eg)
setpar(st, 'sizex', 1.0)
setpar(st, 'sizey', 1.0)
st.render = st.display = True
setpar(eg, 'material', 'edges_mat')
setpar(eg, 'instancing', True)
setpar(eg, 'instancecountmode', 'manual')
setexpr(eg, 'numinstances', 'max(1, %sinfo(parent(), "edges"))' % U)
setpar(eg, 'drawpriority', 1)

pm = material('points_mat', PT_V, PT_P, 625, 600)
samplers(pm, [('sGeo', 'geo_data'), ('sDepth', 'depth_data')])
PT = ('2 * max(1, %sinfo(parent(), "erows"))' % U, P + 'Pointsize', '0.012 * %sSize.eval()' % P,
	  "['circle', 'square', 'diamond', 'triangle', 'cross'].index(%sPointshape.eval())" % P)
uniforms(pm, [('uXf', XF), ('uShape', SHP), ('uPt', PT), ('uPt2', (P + 'Pointstrokew', 'max(1, %sinfo(parent(), "prows"))' % U, 'float(%sPointshidden)' % P, '0.03 * %sSize.eval()' % P)), ('uRes', RES),
			   ('uPtCol', tuple(P + 'Pointcolor' + c for c in 'rgba')), ('uStroke', tuple(P + 'Pointstroke' + c for c in 'rgba')),
			   ('uCover', (P + 'Pointcover', "['random', 'x', 'y', 'z', 'radial'].index(%sCovermode.eval())" % P, P + 'Coverfade', 'float(%sCoverinvert)' % P)),
			   ('uCover2', (P + 'Coverseed',))])
setpar(pm, 'cullface', 'neither')
setpar(pm, 'depthwriting', False)
setpar(pm, 'depthtest', False)                           # la visibilidad se decide por punto (sDepth)
pg_ = make(geometryCOMP, 'points_geo', 625, 0)
for o in list(pg_.children):
	if o.name != 'quad':
		o.destroy()
qd = make(rectangleSOP, 'quad', 0, 0, pg_)
setpar(qd, 'sizex', 1.0)
setpar(qd, 'sizey', 1.0)
qd.render = qd.display = True
setpar(pg_, 'material', 'points_mat')
setpar(pg_, 'instancing', True)
setpar(pg_, 'instancecountmode', 'manual')
setexpr(pg_, 'numinstances', 'max(1, %sinfo(parent(), "points"))' % U)
setpar(pg_, 'drawpriority', 0)

# ---------------------------------------------------------------------------
# 6. Cámara y render
# ---------------------------------------------------------------------------
tg = make(nullCOMP, 'cam_target', 800, 150)
cam = make(cameraCOMP, 'cam1', 800, 0)
for i, a in enumerate('xyz'):
	setexpr(cam, 't' + a, U + 'cam(parent(), %d)' % i)
setpar(cam, 'lookat', 'cam_target')
setexpr(cam, 'projection', P + 'Projection')
setexpr(cam, 'fov', P + 'Fov')
setexpr(cam, 'orthowidth', P + 'Orthosize')
setexpr(cam, 'near', 'max(0.05, %sCamdist.eval() - 4 * %sSize.eval())' % (P, P))   # rango justo: más precisión de profundidad
setexpr(cam, 'far', '%sCamdist.eval() + 4 * %sSize.eval()' % (P, P))
rd = make(renderTOP, 'render1', 975, 0)
setexpr(rd, 'geometry', U + 'geos(parent())')
setpar(rd, 'camera', 'cam1')
setpar(rd, 'lights', '')
setpar(rd, 'bgcolora', 0.0)
setpar(rd, 'outputresolution', 'custom')
setexpr(rd, 'resolutionw', RES[0])
setexpr(rd, 'resolutionh', RES[1])
setexpr(rd, 'antialias', P + 'Antialias')
setpar(rd, 'format', 'rgba16float')                      # el 2.º buffer guarda la profundidad: 8 bits no basta
setexpr(rd, 'numcolorbufs', "2 if %sLines.eval() == 'outline' else 1" % P)

# contorno en imagen: borde de la máscara + lado cercano de los saltos de profundidad → distancia
# euclídea en dos pasadas (horizontal, vertical) → línea de ancho exacto en px, sin remates en punta
OL_EDGE = '''// ol_edge: píxeles de la figura junto al fondo o en el lado cercano de un salto de profundidad
uniform vec4 uOl;       // x = salto mínimo (unidades del mundo)
out vec4 fragColor;
void main()
{
	ivec2 p = ivec2(gl_FragCoord.xy);
	ivec2 sz = textureSize(sTD2DInputs[0], 0);
	vec4 c = texelFetch(sTD2DInputs[0], p, 0);
	float e = 0.0;
	if (c.y >= 0.5)                                              // con antialias 4× la máscara va en pasos de 0,25: el 0,5 cuenta como dentro
	{
		float z = c.x / c.y;                                     // con antialias, la profundidad viene ponderada
		ivec2 nb[4] = ivec2[](ivec2(1, 0), ivec2(-1, 0), ivec2(0, 1), ivec2(0, -1));
		for (int k = 0; k < 4; k++)
		{
			vec4 n = texelFetch(sTD2DInputs[0], clamp(p + nb[k], ivec2(0), sz - 1), 0);
			if (n.y < 0.5 || n.x / max(n.y, 1e-4) - z > uOl.x)
				e = 1.0;
		}
	}
	fragColor = vec4(e, 0.0, 0.0, 1.0);
}
'''
OL_H = '''// ol_h: distancia horizontal (px) al píxel de borde más cercano, hasta R
uniform vec4 uOl;       // y = R (px)
out vec4 fragColor;
void main()
{
	ivec2 p = ivec2(gl_FragCoord.xy);
	int w = textureSize(sTD2DInputs[0], 0).x;
	int R = int(uOl.y + 0.5);
	float m = 1e4;
	for (int dx = -16; dx <= 16; dx++)
	{
		if (abs(dx) > R) continue;
		int x = p.x + dx;
		if (x < 0 || x >= w) continue;
		if (texelFetch(sTD2DInputs[0], ivec2(x, p.y), 0).r > 0.5)
			m = min(m, abs(float(dx)));
	}
	fragColor = vec4(m, 0.0, 0.0, 1.0);
}
'''
OL_V = '''// ol_v: distancia euclídea = min(h(y + dy)² + dy²); línea de ancho W centrada en el borde, premultiplicada
uniform vec4 uOl;       // y = R (px), z = ancho W (px)
uniform vec4 uLineCol;
out vec4 fragColor;
void main()
{
	ivec2 p = ivec2(gl_FragCoord.xy);
	int h = textureSize(sTD2DInputs[0], 0).y;
	int R = int(uOl.y + 0.5);
	float m2 = 1e8;
	for (int dy = -16; dy <= 16; dy++)
	{
		if (abs(dy) > R) continue;
		int y = p.y + dy;
		if (y < 0 || y >= h) continue;
		float hx = texelFetch(sTD2DInputs[0], ivec2(p.x, y), 0).r;
		m2 = min(m2, hx * hx + float(dy * dy));
	}
	float a = clamp(uOl.z * 0.5 - sqrt(m2) + 0.5, 0.0, 1.0) * uLineCol.a;
	fragColor = TDOutputSwizzle(vec4(uLineCol.rgb * a, a));
}
'''
# profundidad del relleno para la visibilidad de los puntos: un render aparte (no puede leer el suyo propio)
dr = make(renderTOP, 'depth_render', 975, 200)
setexpr(dr, 'geometry', "'fill_geo' if %sPoints.eval() and %sPointshidden.eval() and %shas_fill(parent()) else ''" % (P, P, U))
setpar(dr, 'camera', 'cam1')
setpar(dr, 'lights', '')
setpar(dr, 'bgcolora', 0.0)
setpar(dr, 'outputresolution', 'custom')
setexpr(dr, 'resolutionw', 'max(1, %sout_size(parent())[0] // 2)' % U)   # para decidir delante / detrás basta media resolución
setexpr(dr, 'resolutionh', 'max(1, %sout_size(parent())[1] // 2)' % U)
setpar(dr, 'antialias', 'aa1')
setpar(dr, 'format', 'rgba16float')                      # 32 bits costaba 0,68 ms (más que el render principal)
setpar(dr, 'numcolorbufs', 2)
dd_ = make(renderselectTOP, 'depth_data', 1150, 200)
setpar(dd_, 'top', 'depth_render')
setpar(dd_, 'bufferindex', 1)

rs = make(renderselectTOP, 'render_data', 975, -200)
setpar(rs, 'top', 'render1')
setexpr(rs, 'bufferindex', "1 if %sLines.eval() == 'outline' else 0" % P)   # sin Outline el render tiene un solo buffer (aviso)
OL_U = ('0.1 * %sSize.eval()' % P, 'min(16, int(%sLinewidth.eval() * 0.5) + 2)' % P, P + 'Linewidth')

def post(name, text, src, x, fmt):
	d = make(textDAT, name + '_shader', x, -350)
	d.par.language = 'glsl'
	d.text = text
	g = make(glslTOP, name, x, -200)
	g.inputConnectors[0].connect(src)
	setpar(g, 'pixeldat', d.name)
	setpar(g, 'computedat', '')
	setpar(g, 'outputresolution', 'useinput')
	setpar(g, 'format', fmt)
	for dd in list(g.docked):
		if dd is not d:
			dd.destroy()
	return g

oe = post('ol_edge', OL_EDGE, rs, 1150, 'rgba8fixed')
oh = post('ol_h', OL_H, oe, 1325, 'rgba16float')
ov = post('ol_v', OL_V, oh, 1500, 'rgba16float')
uniforms(oe, [('uOl', OL_U)])
uniforms(oh, [('uOl', OL_U)])
uniforms(ov, [('uOl', OL_U), ('uLineCol', LCOL)])
oo = make(overTOP, 'ol_over', 1675, -100)
oo.inputConnectors[0].connect(ov)
oo.inputConnectors[1].connect(rd)
setpar(oo, 'size', 'input2')
osw = make(switchTOP, 'ol_sw', 1850, 0)                 # sin Outline, la cadena del contorno no cocina
osw.inputConnectors[0].connect(rd)
osw.inputConnectors[1].connect(oo)
setexpr(osw, 'index', "1 if %sLines.eval() == 'outline' else 0" % P)
no = make(nullTOP, 'null_out', 2025, 0)
no.inputConnectors[0].connect(osw)
o1 = make(outTOP, 'out1', 2200, 0)
o1.inputConnectors[0].connect(no)
o1.par.label = 'shape'
comp.par.opviewer = './null_out'
gt.cook(force=True)
print('build1: hecho', comp.op('geo_info').rows())
