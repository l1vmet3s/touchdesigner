# mapOUT — build1: slices rectangulares con trozo de entrada, 4 esquinas en perspectiva, subdivisiones (Linear / Bezier), recortes, máscaras, color,
# fusión entre proyectores, guías, Test Card y ajustes guardados por sala
# Ejecutar DENTRO del COMP (Text DAT build1 → Run Script). Idempotente: crea o actualiza, conserva slices y valores.
#
#   in1 … in4 (default = empty) ─┐
#   card_in … card_in4 ──────────┴→ src_sw … src_sw4 (la que no usa ningún slice no cocina) ─┐
#   mesh (Script TOP: 49 × 49 vértices homogéneos por slice) ──┼→ map_mat (GLSL MAT) → map_geo (malla × n) → map_render ─┐
#   look (Script TOP: opacidad efectiva, elegido y pantalla) ──┤        (uno por pantalla: map_mat2 … map_render4)   │
#   shape (Script TOP: color, fusión y contornos por slice) ───┘                                     card_out ── empty ┴→ out_sw → over_sw → null_out → out1
#   over (rejilla y cruz del ratón) entra por over_sw solo si hacen falta; cursor = posición del ratón (la escribe la ventana)
#   screens (Constant: tamaño, On y color de proyector de cada pantalla; lo escribe util al cambiar)
#
# La forma de cada slice vive en su propio bloque de la lista (SliceKgeo, JSON en fracciones): viaja con el .tox, con copiar /
# pegar y con libraryCTRL. La página Selected enseña en píxeles el slice elegido y escribe en él.
# Fracciones con el origen ARRIBA a la izquierda (x a la derecha, y hacia abajo), como en Resolume.
# 1.1: hasta 4 pantallas (lista Screens); cada slice dibuja en la suya (sc en la forma) y cada pantalla sale por su out1 … out4.
# La página Output enseña la pantalla elegida (Edit Screen) y escribe en ella (SCREENkdata, JSON).

comp = me.parent()
VERSION = '1.1.0'
MAXS = 64                                        # slices como mucho
GRID = 49                                        # vértices por lado de la malla (48 tramos: exacto con 2, 3, 4, 6, 8, 12 y 16 divisiones)
MAXD = 16                                        # divisiones por lado como mucho
NIN = 4                                          # entradas
NSC = 4                                          # pantallas (salidas)
TEXW = 1024                                      # ancho de la textura de vértices (la licencia no comercial no pasa de 1280)
SFX = lambda k: '' if k == 0 else str(k + 1)     # sufijo de los operadores de la pantalla k (map_render, map_render2 …)


def setpar(o, name, val):
	p = getattr(o.par, name, None)
	if p is None:
		print('build1: AVISO, {} no tiene par {}'.format(o.path, name))
		return None
	try:
		p.val = val
		if p.mode != ParMode.CONSTANT:
			p.mode = ParMode.CONSTANT
		if p.style == 'Menu' and isinstance(val, str) and p.eval() != val:
			print('build1: AVISO, {}.{} no acepta {!r}'.format(o.path, name, val))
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


def connect(dst, idx, src):
	ic = dst.inputConnectors[idx]
	if ic.connections and ic.connections[0].owner != src:
		ic.disconnect()
	if not ic.connections:
		ic.connect(src)


def text_dat(name, x, y, txt, lang='python'):
	d = make(textDAT, name, x, y)
	d.text = txt
	setpar(d, 'language', lang)
	return d


def undock(o, keep=()):
	for d in list(o.docked):
		if d.name not in keep:
			d.destroy()


# ---------------------------------------------------------------------------
# 1. Parámetros (crear o actualizar)
# ---------------------------------------------------------------------------
def page(name):
	return next((p for p in comp.customPages if p.name == name), None) or comp.appendCustomPage(name)


def par(pg, kind, name, label, default=None, section=False):
	p = getattr(comp.par, name, None)
	new = p is None
	if new:
		p = getattr(pg, 'append' + kind)(name, label=label)[0]
	p.label = label
	p.startSection = section
	if default is not None:
		p.default = default
		if new:
			p.val = default
	return p


def num(pg, kind, name, label, default, lo, hi, cmin=None, cmax=None, section=False):
	p = par(pg, kind, name, label, default, section)
	p.normMin, p.normMax = lo, hi
	p.clampMin, p.clampMax = cmin is not None, cmax is not None
	if cmin is not None:
		p.min = cmin
	if cmax is not None:
		p.max = cmax
	return p


def menu(pg, name, label, names, labels, default, section=False):
	p = par(pg, 'Menu', name, label, None, section)
	cur = p.eval()
	p.menuNames, p.menuLabels = names, labels
	p.default = default
	p.val = cur if cur in names else default
	return p


UNLOCKED = 'not me.par.Lock'

pg = page('Map')
menu(pg, 'Testcard', 'Test Card', ['off', 'input', 'output'],
	 ['Off', 'Input (through the slices)', 'Output (the whole projector)'], 'off')
par(pg, 'Toggle', 'Guides', 'Show Guides in Output', False)
par(pg, 'Toggle', 'Identify', 'Identify (selected slice in white)', False)
num(pg, 'Int', 'Select', 'Selected Slice', 1, 1, 8, 1, MAXS, section=True)
for n, l in (('Add', 'Add Slice'), ('Addmask', 'Add Mask'), ('Duplicate', 'Duplicate Slice'), ('Delete', 'Delete Slice'),
			 ('Up', 'Bring Forward'), ('Down', 'Send Backward')):
	par(pg, 'Pulse', n, l, section=n == 'Add').enableExpr = UNLOCKED
par(pg, 'Toggle', 'Lock', 'Lock Shapes', False, section=True)
p = par(pg, 'Str', 'Status', 'Status')
p.readOnly = True

VIEW = ('Grid', 'Griddiv', 'Cursor', 'Cursorcolorr')
for n in VIEW:                                   # en la 0.6 estaban en Map
	q = getattr(comp.par, n, None)
	if q is not None and q.page.name == 'Map':
		q.page = page('View')
order = [q.name for q in pg.pars]
order.remove('Addmask')
order.insert(order.index('Add') + 1, 'Addmask')
pg.sort(*order)

pg = page('Slices')
if getattr(comp.seq, 'Slice', None) is None:
	pg.appendSequence('Slice', label='Slice')
	pg.appendStr('Name', label='Name')
	pg.appendToggle('On', label='On')
	pg.appendFloat('Opacity', label='Opacity')
	pg.appendToggle('Solo', label='Solo')
	pg.appendStr('Geo', label='Shape (data)')
	comp.seq.Slice.blockSize = 5
	comp.par.Slice0name = 'Slice 1'
	comp.par.Slice0on = True
	comp.par.Slice0opacity = 1
for k in range(comp.seq.Slice.numBlocks):
	def g(f):
		return getattr(comp.par, 'Slice%d%s' % (k, f))
	g('name').default = ''
	g('on').default = True
	p = g('opacity')
	p.default, p.normMin, p.normMax, p.min, p.max, p.clampMin, p.clampMax = 1, 0, 1, 0, 1, True, True
	g('solo').default = False
	g('geo').default = ''

pg = page('Screens')
SCDEF = {'r': 'project', 'z': [1920, 1080], 'p': [1.0] * 6, 'e': [2.2, 2.0, 0.5], 'b': [0.0] * 3}
if getattr(comp.seq, 'Screen', None) is None:
	import json as _json
	pg.appendSequence('Screen', label='Screen')
	pg.appendStr('Name', label='Name')
	pg.appendToggle('On', label='On')
	pg.appendStr('Data', label='Settings (data)')
	comp.seq.Screen.blockSize = 3
	comp.par.Screen0name = 'Screen 1'
	comp.par.Screen0on = True
	d0 = dict(SCDEF)                             # sobre una 1.0: lo que tenia la pagina Output pasa a la pantalla 1
	gv = lambda n, v: getattr(comp.par, n).eval() if getattr(comp.par, n, None) is not None else v
	d0['r'] = gv('Outres', 'project')
	d0['z'] = [int(gv('Outsize1', 1920)), int(gv('Outsize2', 1080))]
	d0['p'] = [float(gv(n, 1.0)) for n in ('Projbright', 'Projcontrast', 'Projgamma', 'Projred', 'Projgreen', 'Projblue')]
	d0['e'] = [float(gv(n, v)) for n, v in (('Edgegamma', 2.2), ('Edgepower', 2.0), ('Edgelum', 0.5))]
	d0['b'] = [float(gv(n, 0.0)) for n in ('Blackr', 'Blackg', 'Blackb')]
	comp.par.Screen0data = '' if d0 == SCDEF else _json.dumps(d0, separators=(',', ':'))
for k in range(comp.seq.Screen.numBlocks):
	for f, v in (('name', ''), ('on', True), ('data', '')):
		getattr(comp.par, 'Screen%d%s' % (k, f)).default = v
SCN = [str(k) for k in range(NSC)]
SCL = ['Screen %d' % (k + 1) for k in range(NSC)]

pg = page('Selected')
menu(pg, 'Source', 'Source', ['in%d' % (k + 1) for k in range(NIN)], ['Input %d' % (k + 1) for k in range(NIN)], 'in1').enableExpr = UNLOCKED
p = getattr(comp.par, 'Outscreen', None)
if p is None:
	p = pg.appendMenu('Outscreen', label='Screen')[0]
	p.menuNames, p.menuLabels = SCN, SCL
	p.default = p.val = '0'
p.label = 'Screen'
p.default = '0'
p.enableExpr = UNLOCKED
for n, l, d, lo, hi in (('Inx', 'Input X', 640, 0, 1280), ('Iny', 'Input Y', 360, 0, 720),
						('Inw', 'Input Width', 1280, 0, 1280), ('Inh', 'Input Height', 720, 0, 720),
						('Inrot', 'Input Rotate', 0, -180, 180)):
	num(pg, 'Float', n, l, d, lo, hi).enableExpr = UNLOCKED
par(pg, 'Toggle', 'Flipx', 'Flip X', False).enableExpr = UNLOCKED
par(pg, 'Toggle', 'Flipy', 'Flip Y', False).enableExpr = UNLOCKED
par(pg, 'Pulse', 'Matchout', 'Input = Output Box').enableExpr = UNLOCKED
par(pg, 'Pulse', 'Resetin', 'Reset Input').enableExpr = UNLOCKED
for n, l, d, hi in (('Boxx', 'Output X', 640, 1280), ('Boxy', 'Output Y', 360, 720),
					('Boxw', 'Output Width', 1280, 1280), ('Boxh', 'Output Height', 720, 720)):
	num(pg, 'Float', n, l, d, 0, hi, section=n == 'Boxx').enableExpr = UNLOCKED
for n, l, dx, dy in (('Tl', 'Top Left', 0, 0), ('Tr', 'Top Right', 1280, 0),
					 ('Br', 'Bottom Right', 1280, 720), ('Bl', 'Bottom Left', 0, 720)):
	num(pg, 'Float', n + 'x', l + ' X', dx, 0, 1280, section=n == 'Tl').enableExpr = UNLOCKED
	num(pg, 'Float', n + 'y', l + ' Y', dy, 0, 720).enableExpr = UNLOCKED
par(pg, 'Pulse', 'Squareout', 'Straighten Output', section=True).enableExpr = UNLOCKED
par(pg, 'Pulse', 'Resetout', 'Reset Output').enableExpr = UNLOCKED
par(pg, 'Pulse', 'Matchin', 'Match Input Proportions').enableExpr = UNLOCKED
menu(pg, 'Warpmode', 'Warp', ['linear', 'bezier'], ['Linear', 'Bezier'], 'linear', section=True).enableExpr = UNLOCKED
num(pg, 'Int', 'Warpcols', 'Warp Columns', 1, 1, 8, 1, MAXD).enableExpr = UNLOCKED
num(pg, 'Int', 'Warprows', 'Warp Rows', 1, 1, 8, 1, MAXD).enableExpr = UNLOCKED
par(pg, 'Pulse', 'Autocurve', 'Smooth Curves').enableExpr = "not me.par.Lock and me.par.Warpmode == 'bezier'"
par(pg, 'Pulse', 'Flatwarp', 'Flatten Warp').enableExpr = UNLOCKED
for n, l in (('Shapenone', 'Shape: Rectangle'), ('Shapetri', 'Shape: Triangle'), ('Shapehex', 'Shape: Hexagon'), ('Shapecircle', 'Shape: Ellipse')):
	par(pg, 'Pulse', n, l, section=n == 'Shapenone').enableExpr = UNLOCKED
par(pg, 'Toggle', 'Cutinvert', 'Invert Shape', False).enableExpr = UNLOCKED
num(pg, 'Float', 'Soft', 'Edge Softness (px)', 0, 0, 200, 0).enableExpr = UNLOCKED

pg = page('Color')
COL = (('bright', 'Brightness', 0, 2), ('contrast', 'Contrast', 0, 2), ('gamma', 'Gamma', 0.2, 3), ('red', 'Red', 0, 2), ('green', 'Green', 0, 2),
	   ('blue', 'Blue', 0, 2))
for n, l, lo, hi in COL:
	num(pg, 'Float', 'C' + n, l, 1, lo, hi, 0.05 if n == 'gamma' else 0).enableExpr = UNLOCKED
par(pg, 'Pulse', 'Resetcolor', 'Reset Color').enableExpr = UNLOCKED
par(pg, 'Toggle', 'Blackbg', 'Black Background', False, section=True).enableExpr = UNLOCKED
par(pg, 'Toggle', 'Iskey', 'Is Key (alpha as white)', False).enableExpr = UNLOCKED
for n, l in (('l', 'Left'), ('r', 'Right'), ('t', 'Top'), ('b', 'Bottom')):
	num(pg, 'Float', 'Blend' + n, 'Blend %s (input px)' % l, 0, 0, 640, 0, section=n == 'l').enableExpr = UNLOCKED

pg = page('Output')
p = getattr(comp.par, 'Editscreen', None)
if p is None:
	p = pg.appendMenu('Editscreen', label='Edit Screen')[0]
	p.menuNames, p.menuLabels = SCN, SCL
	p.default = p.val = '0'
p.label = 'Edit Screen'
p.default = '0'
menu(pg, 'Outres', 'Output Resolution', ['project', 'custom'], ['Project', 'Custom'], 'project', section=True)
if getattr(comp.par, 'Outsize1', None) is None:
	pg.appendInt('Outsize', label='Custom Size', size=2)
	comp.par.Outsize1, comp.par.Outsize2 = 1920, 1080
for n, v in (('Outsize1', 1920), ('Outsize2', 1080)):
	p = getattr(comp.par, n)
	p.default, p.min, p.normMin, p.clampMin, p.normMax = v, 1, 1, True, 3840
	p.enableExpr = "me.par.Outres == 'custom'"
if getattr(comp.par, 'Backgroundr', None) is None:
	for p, v in zip(pg.appendRGBA('Background', label='Background'), (0, 0, 0, 1)):
		p.default = p.val = v
for n, l, lo, hi in COL:
	num(pg, 'Float', 'Proj' + n, 'Projector ' + l, 1, lo, hi, 0.05 if n == 'gamma' else 0, section=n == 'bright')
par(pg, 'Pulse', 'Resetproj', 'Reset Projector Color')
num(pg, 'Float', 'Edgegamma', 'Blend Gamma', 2.2, 1, 3, 0.1, section=True)
num(pg, 'Float', 'Edgepower', 'Blend Power', 2, 1, 4, 0.1)
num(pg, 'Float', 'Edgelum', 'Blend Luminance', 0.5, 0, 1, 0, 1)
if getattr(comp.par, 'Blackr', None) is None:
	for p in pg.appendRGB('Black', label='Black Level'):
		p.default = p.val = 0
		p.normMax = 0.2
comp.par.Backgroundr.label = 'Background (all screens)'
comp.par.Backgroundr.startSection = True
pg.sort('Editscreen', 'Outres', 'Outsize', *[n for n in dict.fromkeys(q.tupletName for q in pg.pars) if n not in ('Editscreen', 'Outres', 'Outsize', 'Background')], 'Background')

pg = page('View')
menu(pg, 'Grid', 'Grid', ['off', 'window', 'all'], ['Off', 'Window', 'Window + Projection'], 'off')
num(pg, 'Int', 'Griddiv', 'Grid Divisions', 8, 2, 32, 1, 64)
num(pg, 'Float', 'Gridwidth', 'Grid Line Width (px)', 1, 1, 10, 0.5)
par(pg, 'Toggle', 'Cursor', 'Mouse Lines', False, section=True)
num(pg, 'Float', 'Cursorwidth', 'Mouse Line Width (px)', 2, 1, 20, 0.5)
for n, l, v in (('Gridcolor', 'Grid Color', (0.18, 0.95, 1, 0.6)), ('Cursorcolor', 'Mouse Line Color', (1, 0.1, 0.8))):
	if getattr(comp.par, n + 'r', None) is None:
		for p, x in zip((pg.appendRGBA if len(v) == 4 else pg.appendRGB)(n, label=l), v):
			p.default = p.val = x
	getattr(comp.par, n + 'r').label = l
pg.sort('Grid', 'Griddiv', 'Gridcolor', 'Gridwidth', 'Cursor', 'Cursorcolor', 'Cursorwidth')

pg = page('Setup')
par(pg, 'Folder', 'Setupfolder', 'Folder (empty = Documents)', '')
par(pg, 'Str', 'Setupname', 'Name', '')
par(pg, 'Pulse', 'Setupsave', 'Save Setup')
if getattr(comp.par, 'Setupload', None) is None:
	menu(pg, 'Setupload', 'Load Setup', ['pick'], ['Load' + chr(8230)], 'pick', True)
comp.par.Setupload.enableExpr = UNLOCKED
par(pg, 'Pulse', 'Setuprefresh', 'Refresh')
p = par(pg, 'Str', 'Setupstate', 'State')
p.readOnly = True

pg = page('About')
for n, l, v in (('Version', 'Version', VERSION), ('Module', 'Module', 'mapOUT · Módulo 58 · OUT'),
				('Docs', 'Docs', 'docs/modulos/mapOUT_documentacion.md')):
	p = par(pg, 'Str', n, l)
	p.readOnly = False
	p.default = p.val = v
	p.readOnly = True
have = [q.name for q in comp.customPages]
comp.sortCustomPages(*[n for n in ('Map', 'Slices', 'Selected', 'Color', 'Screens', 'Output', 'View', 'Setup', 'About') if n in have])
print('build1: parámetros OK (%d slices, %d pantallas)' % (comp.seq.Slice.numBlocks, comp.seq.Screen.numBlocks))

# ---------------------------------------------------------------------------
# 2. Lógica (util). Sin comillas triples simples ni barras invertidas dentro.
# ---------------------------------------------------------------------------
UTIL = '''# mapOUT util — fase 1: slices, perspectiva, página Selected. Por frame solo se mira si cambió el nº de slices.
# Forma de un slice (JSON en SliceKgeo, fracciones 0..1, origen arriba a la izquierda):
#   i = [x, y, w, h, giro en grados] del trozo de entrada (x, y = centro);  q = [x, y] de TL, TR, BR, BL en la salida
#   fx, fy = volteos. Vacío = la imagen entera en toda la salida.
#   w = subdivisiones {m: 0 Linear / 1 Bezier, c, r: columnas y filas, p: x y de cada punto (por filas) en el cuadrado unidad, ANTES de
#       la perspectiva de q, t: tiradores puestos a mano {punto: [tangente en u, tangente en v]}}. Sin w = plano, sin subdividir.
#   o = contorno [x, y, 1 si curvo] en el cuadrado unidad, inv = 1 lo de dentro es lo que se quita, s = borde suave en px de la salida.
#   n = entrada que enseña (0 = in1, la que hay si falta).
#   k = 1: mascara = negro con la forma de o (inv: negro por fuera), en su sitio de la lista: tapa lo que tiene debajo.
#   c = color [brillo, contraste, gamma, r, g, b] (1 = igual), key = 1: el alfa en blanco, bg = 1: negro opaco detras.
#   e = fusion con otro proyector [izquierda, derecha, arriba, abajo] en px de la ENTRADA: el mismo numero en los dos proyectores.
#   sc = pantalla en la que dibuja (0 = Screen 1, la que hay si falta). Las fracciones de q son de SU pantalla.
# Pantalla (JSON en ScreenKdata): r = project / custom, z = [ancho, alto], p = color del proyector [brillo, contraste, gamma, r, g, b],
#   e = curva de la fusion [gamma, potencia, luminancia], b = nivel de negro [r, g, b]. Vacio = los valores por defecto.
import json
import os
import numpy as np

MAXS = <MAXS>
GRID, MAXD, TEXW, NIN, NSC = <GRID>, <MAXD>, <TEXW>, <NIN>, <NSC>
FIELDS = ('name', 'on', 'opacity', 'solo', 'geo')
FULLQ = [[0.0, 0.0], [1.0, 0.0], [1.0, 1.0], [0.0, 1.0]]
CORNERS = ('Tl', 'Tr', 'Br', 'Bl')
SEL = ('Source', 'Outscreen', 'Inx', 'Iny', 'Inw', 'Inh', 'Inrot', 'Flipx', 'Flipy', 'Boxx', 'Boxy', 'Boxw', 'Boxh',
	   'Tlx', 'Tly', 'Trx', 'Try', 'Brx', 'Bry', 'Blx', 'Bly', 'Warpmode', 'Warpcols', 'Warprows', 'Cutinvert', 'Soft')
CPARS = ('Cbright', 'Ccontrast', 'Cgamma', 'Cred', 'Cgreen', 'Cblue')
BPARS = ('Blendl', 'Blendr', 'Blendt', 'Blendb')
COLOR = CPARS + BPARS + ('Iskey', 'Blackbg')
SEL = SEL + COLOR
PROJ = ('Projbright', 'Projcontrast', 'Projgamma', 'Projred', 'Projgreen', 'Projblue')
EDGE = ('Edgegamma', 'Edgepower', 'Edgelum')
BLACK = ('Blackr', 'Blackg', 'Blackb')
BG = ('Backgroundr', 'Backgroundg', 'Backgroundb', 'Backgrounda')
SETUP_OUT = PROJ + EDGE + BLACK + BG             # la pagina Output de la 1.0 (al cargar una sala vieja: pantalla 1)
OUTP = ('Outres', 'Outsize1', 'Outsize2') + PROJ + EDGE + BLACK     # los de la pantalla elegida (Edit Screen)
SCDEF = {'r': 'project', 'z': [1920, 1080], 'p': [1.0] * 6, 'e': [2.2, 2.0, 0.5], 'b': [0.0] * 3}
SFX = lambda k: '' if k == 0 else str(k + 1)     # sufijo de los operadores de la pantalla k
SCF = ('w', 'h', 'on', 'bright', 'contrast', 'gamma', 'red', 'green', 'blue', 'egam', 'epow', 'elum', 'blackr', 'blackg', 'blackb')
WMODES = ('linear', 'bezier')
STATE = {}
SHAPES = {'Shapenone': [p + [0] for p in FULLQ], 'Shapetri': [[0.5, 0, 0], [1, 1, 0], [0, 1, 0]],
		  'Shapehex': [[0.25, 0, 0], [0.75, 0, 0], [1, 0.5, 0], [0.75, 1, 0], [0.25, 1, 0], [0, 0.5, 0]],
		  'Shapecircle': [[0.5 + 0.5 * float(np.sin(a * np.pi / 4)), 0.5 - 0.5 * float(np.cos(a * np.pi / 4)), 1] for a in range(8)]}


def state(comp):
	return STATE.setdefault(comp.path, {'frame': 0})


# ---- tamaños
def project_size():
	win = op('/perform')
	c = win.par.winop.eval() if win is not None else None
	if c is not None and hasattr(c.par, 'w'):
		return int(c.par.w.eval()), int(c.par.h.eval())
	return 1280, 720


def size(comp, k=None):
	"""Tamaño de la pantalla k (por defecto, la del slice elegido)."""
	d = screen_data(comp, sel_screen(comp) if k is None else k)
	return (int(d['z'][0]), int(d['z'][1])) if d['r'] == 'custom' else project_size()


def sizes(comp):
	return tuple(size(comp, k) for k in range(NSC))


# ---- pantallas
def nscreens(comp):
	return min(comp.seq.Screen.numBlocks, NSC)


def scp(comp, k, f):
	return getattr(comp.par, 'Screen%d%s' % (k, f))


def screen_data(comp, k):
	"""Ajustes de la pantalla k (una que no existe, los de por defecto). En cache por texto: se lee muchas veces."""
	txt = scp(comp, k, 'data').eval() if k < nscreens(comp) else ''
	c = state(comp).setdefault('scd', {})
	d = c.get(txt)
	if d is None:
		d = json.loads(json.dumps(SCDEF))
		if txt:
			try:
				d.update(json.loads(txt))
			except Exception as e:
				print('mapOUT: ajustes de pantalla ilegibles:', e)
		c[txt] = d
	return d


def screen_on(comp, k):
	return k < nscreens(comp) and bool(scp(comp, k, 'on').eval())


def screen_name(comp, k):
	return (scp(comp, k, 'name').eval() if k < nscreens(comp) else '') or 'Screen %d' % (k + 1)


def sc_of(txt):
	"""Pantalla de un slice desde su texto (sin leer el JSON)."""
	return next((j for j in range(1, NSC) if '"sc":%d' % j in txt), 0)


def sel_screen(comp):
	return sc_of(bp(comp, sel(comp), 'geo').eval())


def screen_dump(d):
	d = {k: v for k, v in d.items() if v != SCDEF.get(k)}
	return json.dumps(d, separators=(',', ':')) if d else ''


def screen_values(comp, k):
	d = screen_data(comp, k)
	v = {'Outres': d['r'], 'Outsize1': int(d['z'][0]), 'Outsize2': int(d['z'][1])}
	v.update(zip(PROJ, d['p']))
	v.update(zip(EDGE, d['e']))
	v.update(zip(BLACK, d['b']))
	return v


def edit_screen_k(comp):
	return min(max(int(comp.par.Editscreen.eval() or 0), 0), NSC - 1)


def load_screen(comp):
	"""Pagina Output = pantalla elegida. Solo escribe lo que cambia."""
	k = edit_screen_k(comp)
	state(comp)['scr_shown'] = (k, scp(comp, k, 'data').eval() if k < nscreens(comp) else None)
	for n, v in screen_values(comp, k).items():
		p = getattr(comp.par, n)
		if not same(v, p.eval()):
			p.val = v if isinstance(v, str) else (int(v) if n.startswith('Outsize') else round(v, 4))


def edit_screen(comp, names):
	"""Pars de Output tocados por el usuario -> ajustes de la pantalla elegida."""
	k = edit_screen_k(comp)
	if k >= nscreens(comp) or state(comp).get('scr_shown') != (k, scp(comp, k, 'data').eval()):
		return load_screen(comp)
	d = json.loads(json.dumps(screen_data(comp, k)))
	now = screen_values(comp, k)
	v = {n: getattr(comp.par, n).eval() for n in names if n in OUTP}
	v = {n: x for n, x in v.items() if not same(now[n], x)}
	if not v:
		return
	if 'Outres' in v:
		d['r'] = v['Outres']
	for j, n in enumerate(('Outsize1', 'Outsize2')):
		if n in v:
			d['z'][j] = max(int(v[n]), 1)
	for f, ns in (('p', PROJ), ('e', EDGE), ('b', BLACK)):
		for j, n in enumerate(ns):
			if n in v:
				d[f][j] = float(v[n])
	put(scp(comp, k, 'data'), screen_dump(d))
	sync(comp)


def write_screens(comp):
	"""Lo que leen los renders y los materiales, en el Constant screens (solo lo que cambia)."""
	c, i = comp.op('screens'), 0
	for k in range(NSC):
		d, on = screen_data(comp, k), screen_on(comp, k)
		w, h = size(comp, k)
		for v in [w, h, 1 if on else 0] + list(d['p']) + list(d['e']) + list(d['b']):
			put(getattr(c.par, 'const%dvalue' % i), v)
			i += 1


def screen_menus(comp):
	"""Las etiquetas de Edit Screen y de Screen (Selected) = los nombres de las pantallas. Siempre 4 opciones (si no, un valor que falta
	caeria a la primera y moveria el slice)."""
	n = nscreens(comp)
	labels = [screen_name(comp, k) if k < n else 'Screen %d (not added)' % (k + 1) for k in range(NSC)]
	for p in (comp.par.Editscreen, comp.par.Outscreen):
		if list(p.menuLabels) != labels:
			p.menuNames, p.menuLabels = [str(k) for k in range(NSC)], labels


def connected(comp):
	return tuple(bool(c.connections) for c in comp.inputConnectors)


def used(comp):
	"""Que entradas enseña algun slice."""
	out = [False] * NIN
	for k in range(count(comp)):
		txt = bp(comp, k, 'geo').eval()
		if '"k":1' not in txt:
			out[next((j for j in range(1, NIN) if '"n":%d' % j in txt), 0)] = True
	return tuple(out)


def route(comp, j):
	"""Entrada j: 0 la imagen, 1 la carta de ajuste, 2 nada (no la usa ningun slice: no cocina)."""
	return (1 if comp.par.Testcard.eval() == 'input' else 0) if used(comp)[j] else 2


def in_sizes(comp):
	"""Tamaño de cada entrada. Las que no se usan no se miran: leer su tamaño las haria cocinar."""
	out, z = [], size(comp)
	for j, (c, u) in enumerate(zip(connected(comp), used(comp))):
		t = comp.op('in%d' % (j + 1))
		out.append((t.width, t.height) if c and u and t.width > 0 and t.height > 0 else z)
	return tuple(out)


def src_size(comp, g=None):
	"""Tamaño de la entrada de un slice (por defecto, el elegido)."""
	g = get_geo(comp, sel(comp)) if g is None else g
	return (state(comp).get('in') or in_sizes(comp))[g.get('n', 0)]


def state_sizes(comp):
	"""Nº de slices, tamaño de cada entrada y de cada pantalla (de los CHOPs: leerlos crea la dependencia)."""
	st, sc = comp.op('state'), comp.op('screens')
	return (int(st['slices'].eval()), [(st['in%dw' % (j + 1)].eval(), st['in%dh' % (j + 1)].eval()) for j in range(NIN)],
			[(sc['w%d' % (k + 1)].eval(), sc['h%d' % (k + 1)].eval()) for k in range(NSC)])


# ---- la forma de un slice
def parse(text):
	g = {'i': [0.5, 0.5, 1.0, 1.0, 0.0], 'q': [list(p) for p in FULLQ], 'fx': 0, 'fy': 0}
	if text:
		try:
			g.update(json.loads(text))
		except Exception as e:
			print('mapOUT: forma ilegible, se usa la completa:', e)
	return g


def dump(g):
	def rnd(v):
		if isinstance(v, (list, tuple)):
			return [rnd(x) for x in v]
		return round(v, 7) if isinstance(v, float) else v
	return json.dumps({k: rnd(v) for k, v in g.items()}, separators=(',', ':'))


def count(comp):
	return comp.seq.Slice.numBlocks


def sel(comp):
	return min(max(int(comp.par.Select.eval()), 1), count(comp)) - 1


def bp(comp, k, f):
	return getattr(comp.par, 'Slice%d%s' % (k, f))


def get_geo(comp, k):
	return parse(bp(comp, k, 'geo').eval())


def set_geo(comp, k, g):
	put(bp(comp, k, 'geo'), dump(g))


def put(p, v):
	if p.eval() != v:
		p.val = v


# ---- perspectiva
def homography(q):
	"""3 x 3 del cuadrado unidad a las 4 esquinas, o None si el cuadrilatero no es convexo (cruzado o con un pico hacia dentro)."""
	(x0, y0), (x1, y1), (x2, y2), (x3, y3) = q
	dx1, dx2, sx = x1 - x2, x3 - x2, x0 - x1 + x2 - x3
	dy1, dy2, sy = y1 - y2, y3 - y2, y0 - y1 + y2 - y3
	det = dx1 * dy2 - dx2 * dy1
	if abs(det) < 1e-9:
		return None
	g = (sx * dy2 - dx2 * sy) / det
	h = (dx1 * sy - sx * dy1) / det
	if min(1.0, 1.0 + g, 1.0 + h, 1.0 + g + h) < 1e-3:
		return None
	return np.array([[x1 - x0 + g * x1, x3 - x0 + h * x3, x0],
					 [y1 - y0 + g * y1, y3 - y0 + h * y3, y0],
					 [g, h, 1.0]])


def project(q, u, v):
	"""(X, Y, W) homogeneos de los puntos (u, v) del slice. Sin perspectiva posible, bilineal."""
	H = homography(q)
	if H is None:
		P = [(1 - u) * (1 - v) * q[0][a] + u * (1 - v) * q[1][a] + u * v * q[2][a] + (1 - u) * v * q[3][a] for a in (0, 1)]
		return np.stack([P[0], P[1], np.ones_like(u)], -1)
	return np.stack([u, v, np.ones_like(u)], -1) @ H.T


def unproject(q, N, guess):
	"""Lo contrario de project: puntos de la salida (…, 2) -> cuadrado unidad. None si alguno cae detras del horizonte."""
	H = homography(q)
	if H is not None:
		h = np.concatenate([N, np.ones(N.shape[:-1] + (1,))], -1) @ np.linalg.inv(H).T
		if (h[..., 2] <= 0).any() or (h[..., 2] > 1000).any():
			return None
		return h[..., :2] / h[..., 2:]
	q = np.array(q, dtype=float)                 # bilineal: Newton desde donde estaba
	P, e = np.array(guess, dtype=float), q[0] - q[1] + q[2] - q[3]
	for _ in range(12):
		u, v = P[..., :1], P[..., 1:]
		F = q[0] + u * (q[1] - q[0]) + v * (q[3] - q[0]) + u * v * e - N
		a, b = q[1] - q[0] + v * e, q[3] - q[0] + u * e
		det = a[..., 0] * b[..., 1] - a[..., 1] * b[..., 0]
		det = np.where(np.abs(det) < 1e-9, 1e-9, det)
		P = P - np.stack([F[..., 0] * b[..., 1] - F[..., 1] * b[..., 0], a[..., 0] * F[..., 1] - a[..., 1] * F[..., 0]], -1) / det[..., None]
	return P if np.isfinite(P).all() and np.abs(P).max() < 50 else None


# ---- subdivisiones
def flat(c, r):
	u, v = np.meshgrid(np.arange(c + 1) / c, np.arange(r + 1) / r)
	return np.stack([u, v], -1)


def get_w(g):
	"""{m, c, r, P (filas, columnas, 2), t {punto: [tu, tv]}}"""
	w = g.get('w')
	if not w:
		return {'m': 0, 'c': 1, 'r': 1, 'P': flat(1, 1), 't': {}}
	return {'m': w['m'], 'c': w['c'], 'r': w['r'], 'P': np.array(w['p'], dtype=float).reshape(w['r'] + 1, w['c'] + 1, 2),
			't': {int(k): np.array(t, dtype=float) for k, t in w.get('t', {}).items()}}


def set_w(g, w):
	if w['m'] == 0 and w['c'] == w['r'] == 1 and np.abs(w['P'] - flat(1, 1)).max() < 1e-6:
		g.pop('w', None)
		return g
	g['w'] = {'m': w['m'], 'c': w['c'], 'r': w['r'], 'p': w['P'].ravel().round(7).tolist()}
	if w['t']:
		g['w']['t'] = {str(k): np.round(t, 7).tolist() for k, t in w['t'].items()}
	return g


def diff(c):
	"""Tangente automatica de cada punto a partir de sus vecinos (por division)."""
	D = np.zeros((c + 1, c + 1))
	if c == 1:
		D[:] = (-1, 1)
		return D
	for i in range(1, c):
		D[i, i - 1], D[i, i + 1] = -0.5, 0.5
	D[0, :3], D[c, c - 2:] = (-1.5, 2, -0.5), (0.5, -2, 1.5)
	return D


def basis(u, c, bez):
	"""Peso de cada punto (A) y de cada tangente (B) en las posiciones u de un lado."""
	u = np.asarray(u, dtype=float) * c
	i = np.clip(np.floor(u + 1e-9).astype(int), 0, c - 1)
	t, n = u - i, np.arange(len(u))
	A, B = np.zeros((len(u), c + 1)), np.zeros((len(u), c + 1))
	if bez:
		A[n, i], A[n, i + 1] = (2 * t - 3) * t * t + 1, (3 - 2 * t) * t * t
		B[n, i], B[n, i + 1] = ((t - 2) * t + 1) * t, (t - 1) * t * t
	else:
		A[n, i], A[n, i + 1] = 1 - t, t
	return A, B


def tangents(w):
	P = w['P']
	Pu, Pv = diff(w['c']) @ P, (diff(w['r']) @ P.transpose(1, 0, 2)).transpose(1, 0, 2)
	for k, (tu, tv) in w['t'].items():
		j, i = divmod(k, w['c'] + 1)
		if j <= w['r']:
			Pu[j, i], Pv[j, i] = tu, tv
	return Pu, Pv


def surface(w, u, v):
	"""Puntos del cuadrado unidad deformado en la rejilla u x v: (len v, len u, 2)."""
	(Au, Bu), (Av, Bv) = basis(u, w['c'], w['m']), basis(v, w['r'], w['m'])
	S = lambda a, M, b: (a @ M.transpose(2, 0, 1) @ b.T).transpose(1, 2, 0)
	out = S(Av, w['P'], Au)
	if w['m']:
		Pu, Pv = tangents(w)
		Puv = ((diff(w['r']) @ Pu.transpose(1, 0, 2)).transpose(1, 0, 2) + diff(w['c']) @ Pv) / 2
		out = out + S(Av, Pu, Bu) + S(Bv, Pv, Au) + S(Bv, Puv, Bu)
	return out


def out_pts(g, P):
	"""Cuadrado unidad -> fraccion de la salida."""
	h = project(g['q'], P[..., 0], P[..., 1])
	return h[..., :2] / np.maximum(h[..., 2:], 1e-3)


def resize_warp(g, c, r):
	"""Otro numero de divisiones sin mover la forma."""
	w = get_w(g)
	u, v = np.arange(c + 1) / c, np.arange(r + 1) / r
	n = dict(w, c=c, r=r, P=surface(w, u, v), t={})
	if w['m'] and w['t']:
		e = 1e-4
		d = lambda x: (np.maximum(x - e, 0), np.minimum(x + e, 1))
		(u0, u1), (v0, v1) = d(u), d(v)
		Tu = (surface(w, u1, v) - surface(w, u0, v)) / (u1 - u0)[None, :, None] / c
		Tv = (surface(w, u, v1) - surface(w, u, v0)) / (v1 - v0)[:, None, None] / r
		n['t'] = {j * (c + 1) + i: np.stack([Tu[j, i], Tv[j, i]]) for j in range(r + 1) for i in range(c + 1)}
	return set_w(g, n)


def corner_ids(w):
	c, r = w['c'], w['r']
	return [0, c, r * (c + 1) + c, r * (c + 1)]


def move_nodes(g, new):
	"""Copia de la forma con los puntos {n: (x, y) en la salida} en su sitio nuevo; los demas no se mueven. Las 4 esquinas de la malla
	son las del slice: al mover una, q la sigue. None si no hay perspectiva que lo aguante."""
	g = parse(dump(g))
	w = get_w(g)
	P = w['P'].reshape(-1, 2)
	N = out_pts(g, P)
	for k, p in new.items():
		N[k] = p
	q = [[float(a) for a in N[k]] for k in corner_ids(w)]
	if homography(q) is None or not any(k in new for k in corner_ids(w)):
		q = g['q']
	if q is g['q']:
		ks = list(new)
		X = unproject(q, N[ks], P[ks])
		if X is None:
			return None
		P[ks] = X
	else:
		Q = unproject(q, N, P)
		if Q is None:
			return None
		if w['t']:
			ks = list(w['t'])
			T = np.stack([w['t'][k] for k in ks])
			E = unproject(q, out_pts(g, P[ks][:, None] + T / 3), P[ks][:, None] + T / 3)
			if E is None:
				return None
			w['t'] = {k: (E[n] - Q[k]) * 3 for n, k in enumerate(ks)}
		g['q'], P = q, Q
	w['P'] = P.reshape(w['P'].shape)
	return set_w(g, w)


def knots(c):
	"""Posiciones de los vertices de un lado: siempre hay uno en cada linea de division."""
	return np.interp(np.arange(GRID), np.round(np.arange(c + 1) * (GRID - 1) / c), np.arange(c + 1) / c)


# ---- contornos: recorte de un slice y mascaras
def rim(g):
	"""Puntos del contorno: (n, 3) = x, y en el cuadrado unidad y 1 si el punto es curvo. Sin contorno, las 4 esquinas."""
	return np.array(g.get('o') or [p + [0] for p in FULLQ], dtype=float)


def set_rim(g, o):
	if not g.get('k') and len(o) == 4 and np.abs(o - rim({})).max() < 1e-6:
		g.pop('o', None)
	else:
		g['o'] = [[round(float(a), 7), round(float(b), 7), int(c)] for a, b, c in o]
	return g


def surface_at(w, p):
	"""surface en puntos sueltos (n, 2)."""
	(Au, Bu), (Av, Bv) = basis(p[:, 0], w['c'], w['m']), basis(p[:, 1], w['r'], w['m'])
	S = lambda a, M, b: np.einsum('nj,jix,ni->nx', a, M, b)
	out = S(Av, w['P'], Au)
	if w['m']:
		Pu, Pv = tangents(w)
		Puv = ((diff(w['r']) @ Pu.transpose(1, 0, 2)).transpose(1, 0, 2) + diff(w['c']) @ Pv) / 2
		out = out + S(Av, Pu, Bu) + S(Bv, Pv, Au) + S(Bv, Puv, Bu)
	return out


def curve(C, sm, flat_n):
	"""Contorno cerrado que pasa por C, en tramos: lista de (len, 2) sin el punto final. Los puntos curvos, con tangente segun sus vecinos."""
	n, out = len(C), []
	L = [max(np.hypot(*(C[(i + 1) % n] - C[i])), 1e-9) for i in range(n)]
	for i in range(n):
		j = (i + 1) % n
		a, b = C[i], C[j]
		if not (sm[i] or sm[j]):
			t = (np.arange(flat_n) / flat_n)[:, None]
			out.append(a + (b - a) * t)
			continue
		t = (np.arange(16) / 16)[:, None]
		ha = (b - C[i - 1]) * 0.375 * L[i] / (L[i] + L[i - 1]) if sm[i] else 0.0
		hb = (C[(j + 1) % n] - a) * 0.375 * L[i] / (L[i] + L[j]) if sm[j] else 0.0
		out.append((1 - t) ** 3 * a + 3 * (1 - t) ** 2 * t * (a + ha) + 3 * (1 - t) * t * t * (b - hb) + t ** 3 * b)
	return out


def contour(g, inz, outz, tab='out', mids=False):
	"""Contorno en fracciones de la salida (o de la entrada): (n, 2). mids = solo el punto medio de cada lado."""
	o = rim(g)
	if g.get('k'):                                   # mascara: las curvas se calculan en px de la salida
		z = np.array(outz, dtype=float)
		T = curve(out_pts(g, o[:, :2]) * z, o[:, 2], 2 if mids else 1)
	else:
		z = np.array([max(abs(g['i'][2]) * inz[0], 1.0), max(abs(g['i'][3]) * inz[1], 1.0)])
		T = curve(o[:, :2] * z, o[:, 2], 2 if mids else (16 if g.get('w') and tab == 'out' else 1))
	L = np.stack([t[len(t) // 2] for t in T]) if mids else np.concatenate(T)
	L = L / z
	if g.get('k'):
		return L
	L = np.clip(L, 0.0, 1.0)
	if tab == 'in':
		return np.stack(input_uv(g, L[:, 0], L[:, 1], *inz), -1)
	return out_pts(g, surface_at(get_w(g), L) if g.get('w') else L)


def rim_pts(g, inz, tab='out'):
	"""Los puntos del contorno, en fracciones de la salida o de la entrada."""
	p = rim(g)[:, :2]
	if tab == 'in':
		return np.stack(input_uv(g, p[:, 0], p[:, 1], *inz), -1)
	return out_pts(g, surface_at(get_w(g), p) if g.get('w') and not g.get('k') else p)


def move_rim(g, new, inz, tab='out'):
	"""Copia con los puntos del contorno {n: (x, y) en fracciones} en su sitio nuevo. None si no se puede."""
	g, ks = parse(dump(g)), list(new)
	o, N = rim(g), np.array([new[k] for k in new], dtype=float)
	if g.get('k'):                                   # el marco de la mascara se ajusta a sus puntos
		X = rim_pts(g, inz)
		X[ks] = N
		lo, hi = X.min(0), X.max(0)
		d = np.maximum(hi - lo, 1e-4)
		g['q'] = [[float(lo[0] + a * d[0]), float(lo[1] + b * d[1])] for a, b in FULLQ]
		o[:, :2] = (X - lo) / d
		return set_rim(g, o)
	P = o[ks, :2]
	if tab == 'in':
		x, y, w, h, r = g['i']
		d, t = (N - (x, y)) * inz, np.radians(r)
		X = np.stack([(np.cos(t) * d[:, 0] + np.sin(t) * d[:, 1]) / (w * inz[0] or 1), (np.cos(t) * d[:, 1] - np.sin(t) * d[:, 0]) / (h * inz[1] or 1)], -1) + 0.5
		X = np.where((g['fx'], g['fy']), 1 - X, X)
	elif not g.get('w'):
		X = unproject(g['q'], N, P)
	else:
		w = get_w(g)
		Q = unproject(g['q'], N, surface_at(w, P))
		if Q is None:
			return None
		X, e = P.copy(), 1e-4
		for _ in range(15):                          # Newton: de la malla deformada al cuadrado unidad
			F = surface_at(w, X) - Q
			a, b = (surface_at(w, X + (e, 0)) - Q - F) / e, (surface_at(w, X + (0, e)) - Q - F) / e
			det = a[:, 0] * b[:, 1] - a[:, 1] * b[:, 0]
			det = np.where(np.abs(det) < 1e-6, 1e-6, det)
			s = np.stack([F[:, 0] * b[:, 1] - F[:, 1] * b[:, 0], a[:, 0] * F[:, 1] - a[:, 1] * F[:, 0]], -1) / det[:, None]
			X = np.clip(X - np.clip(s, -0.2, 0.2), -0.2, 1.2)
	if X is None or not np.isfinite(X).all():
		return None
	o[ks, :2] = np.clip(X, 0.0, 1.0)
	return set_rim(g, o)


def add_rim(g, i, inz, outz):
	"""Punto nuevo en medio del lado i (queda detras de i)."""
	o = rim(g)
	M = contour(g, inz, outz, 'in' if not g.get('k') else 'out', True)[i]
	s = 1 if o[i, 2] and o[(i + 1) % len(o), 2] else 0
	n = set_rim(parse(dump(g)), np.insert(o, i + 1, [*o[i, :2], s], 0))
	return move_rim(n, {i + 1: M}, inz, 'in' if not g.get('k') else 'out')


def blends(g, inz):
	"""Fusion de cada lado (izquierda, derecha, arriba, abajo) en fraccion del slice."""
	s = [max(abs(g['i'][2 + j // 2]) * inz[j // 2], 1.0) for j in range(4)]
	return [min(max(float(a), 0.0) / b, 1.0) for a, b in zip(g.get('e') or (0, 0, 0, 0), s)]


def shape(comp):
	"""Textura de datos por slice: 4 texeles en orden de dibujo (donde empieza su contorno, cuantos grupos, borde suave / alto, 1 mascara +
	2 invertido; brillo, contraste, gamma, 1 key + 2 fondo negro; ganancias r g b; fusion de los 4 lados) y detras los contornos: grupos de 9: la caja de 8 lados seguidos y los 8 lados (a, b), en fracciones de la salida. El shader se salta los grupos lejanos."""
	n, ins, outs = state_sizes(comp)
	s = state(comp)
	cache, new = s.get('shape', {}), {}
	head, segs, at = np.zeros((4 * max(n, 1), 4)), [], 4 * max(n, 1)
	for j in range(n):
		txt = bp(comp, n - 1 - j, 'geo').eval()
		outz = outs[sc_of(txt)]
		key = (txt, tuple(ins), outz)
		m = cache.get(key)
		if m is None:
			g = parse(txt)
			inz = ins[g.get('n', 0)]
			soft, inv, k = float(g.get('s', 0)), g.get('inv', 0), g.get('k', 0)
			if g.get('o') or soft or inv or k:
				L = contour(g, inz, outz)
				e = -(-len(L) // 8) * 8
				Q = np.concatenate([L, np.repeat(L[:1], e + 1 - len(L), 0)])      # cerrado y completado con lados de largo 0
				S = np.concatenate([Q[:-1], Q[1:]], 1).reshape(-1, 8, 4)
				X, Y = S[..., 0::2].reshape(len(S), -1), S[..., 1::2].reshape(len(S), -1)
				B = np.stack([X.min(1), Y.min(1), X.max(1), Y.max(1)], -1)[:, None]
				m = (np.concatenate([B, S], 1).reshape(-1, 4), soft / outz[1], k + 2 * inv)
			else:
				m = (np.zeros((0, 4)), 0.0, 0)
			c = [1.0] * 6 if k else [float(a) for a in g.get('c') or [1.0] * 6]
			m += ((c[:3] + [0 if k else g.get('key', 0) + 2 * g.get('bg', 0)], c[3:] + [g.get('n', 0)], [0.0] * 4 if k else blends(g, inz)),)
		new[key] = m
		head[4 * j] = at, len(m[0]) // 9, m[1], m[2]
		head[4 * j + 1:4 * j + 4] = m[3]
		segs.append(m[0])
		at += len(m[0])
	s['shape'] = new
	h = -(-at // TEXW)
	out = np.zeros((h * TEXW, 4), dtype=np.float32)
	out[:at] = np.concatenate([head] + segs)
	return out.reshape(h, TEXW, 4)


def input_uv(g, u, v, inw, inh):
	"""Punto de la imagen de entrada (fraccion, arriba a la izquierda) de cada punto del slice."""
	x, y, w, h, r = g['i']
	a = 1 - u if g['fx'] else u
	b = 1 - v if g['fy'] else v
	px, py = (a - 0.5) * w * inw, (b - 0.5) * h * inh
	t = np.radians(r)
	return x + (np.cos(t) * px - np.sin(t) * py) / inw, y + (np.sin(t) * px + np.cos(t) * py) / inh


def mesh(comp):
	"""Textura de vertices, seguidos: por slice, todos sus X Y W y despues todas sus uv (entrada + slice). El slice 1 va el ultimo (encima)."""
	n, ins, outs = state_sizes(comp)
	s = state(comp)
	cache = s.get('mesh', {})
	K = GRID * GRID
	h = -(-2 * K * max(n, 1) // TEXW)
	out = np.zeros((h * TEXW, 4), dtype=np.float32)
	new = {}
	for j in range(n):
		txt = bp(comp, n - 1 - j, 'geo').eval()
		outz = outs[sc_of(txt)]
		key = (txt, tuple(ins), outz)
		m = cache.get(key)
		if m is None:
			g = parse(txt)
			inw, inh = ins[g.get('n', 0)]
			if g.get('k'):                           # mascara: un rectangulo recto que la contiene (invertida, toda la salida)
				lo, hi = np.full(2, -0.01), np.full(2, 1.01)
				if not g.get('inv'):
					L, e = contour(g, (inw, inh), outz), (float(g.get('s', 0)) + 4) / np.array(outz)
					lo, hi = np.clip(L.min(0) - e, lo, hi), np.clip(L.max(0) + e, lo, hi)
				X, Y = np.meshgrid(np.linspace(lo[0], hi[0], GRID), np.linspace(lo[1], hi[1], GRID))
				m = np.zeros((2, K, 4), dtype=np.float32)
				m[0, :, 0], m[0, :, 1], m[0, :, 2] = X.ravel(), Y.ravel(), 1.0
				new[key] = m
				out[2 * K * j:2 * K * (j + 1)] = m.reshape(-1, 4)
				continue
			w = get_w(g)
			u, v = knots(w['c']), knots(w['r'])
			U, V = np.meshgrid(u, v)
			S = surface(w, u, v)
			m = np.zeros((2, K, 4), dtype=np.float32)
			X = project(g['q'], S[..., 0], S[..., 1])
			X[..., 2] = np.maximum(X[..., 2], 1e-3)
			m[0, :, :3] = X.reshape(-1, 3)
			tu, tv = input_uv(g, U, V, inw, inh)
			m[1] = np.stack([tu, tv, U, V], -1).reshape(-1, 4)
		new[key] = m
		out[2 * K * j:2 * K * (j + 1)] = m.reshape(-1, 4)
	s['mesh'] = new
	return out.reshape(h, TEXW, 4)


def is_mask(comp, k):
	return '"k":1' in bp(comp, k, 'geo').eval()


def look(comp):
	"""Un texel por slice en orden de dibujo: opacidad efectiva (On, Solo, Opacity), 1 si es el elegido y su pantalla. El Solo vale por
	pantalla: un slice en Solo no apaga los de las demas."""
	n = int(comp.op('state')['slices'].eval())
	out = np.zeros((1, max(n, 1), 4), dtype=np.float32)
	txt = [bp(comp, k, 'geo').eval() for k in range(n)]
	mask = ['"k":1' in t for t in txt]               # una mascara tapa tambien con un Solo puesto
	scr = [sc_of(t) for t in txt]
	solo = [bool(bp(comp, k, 'solo').eval()) and not mask[k] for k in range(n)]
	anysolo, pick = {scr[k] for k in range(n) if solo[k]}, int(comp.par.Select.eval()) - 1
	for k in range(n):
		on = bool(bp(comp, k, 'on').eval()) and (solo[k] or mask[k] or scr[k] not in anysolo)
		out[0, n - 1 - k] = (float(bp(comp, k, 'opacity').eval()) if on else 0.0, 1.0 if k == pick else 0.0, float(scr[k]), 0.0)
	return out


# ---- pagina Selected: los numeros del slice elegido, en pixeles
def box(q):
	xs, ys = [p[0] for p in q], [p[1] for p in q]
	return (min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2, max(xs) - min(xs), max(ys) - min(ys)


def values(comp, g):
	iw, ih = src_size(comp, g)
	ow, oh = size(comp)
	x, y, w, h, r = g['i']
	bx, by, bw, bh = box(g['q'])
	d = {'Inx': x * iw, 'Iny': y * ih, 'Inw': w * iw, 'Inh': h * ih, 'Inrot': r, 'Flipx': bool(g['fx']), 'Flipy': bool(g['fy']),
		 'Boxx': bx * ow, 'Boxy': by * oh, 'Boxw': bw * ow, 'Boxh': bh * oh}
	for c, p in zip(CORNERS, g['q']):
		d[c + 'x'], d[c + 'y'] = p[0] * ow, p[1] * oh
	w = g.get('w') or {'m': 0, 'c': 1, 'r': 1}
	d['Warpmode'], d['Warpcols'], d['Warprows'] = WMODES[w['m']], w['c'], w['r']
	d['Cutinvert'], d['Soft'] = bool(g.get('inv')), float(g.get('s', 0))
	d.update(zip(CPARS, g.get('c') or [1.0] * 6))
	d.update(zip(BPARS, g.get('e') or [0.0] * 4))
	d['Source'] = 'in%d' % (g.get('n', 0) + 1)
	d['Outscreen'] = str(g.get('sc', 0))
	d['Iskey'], d['Blackbg'] = bool(g.get('key')), bool(g.get('bg'))
	return d


def match_in(comp, g):
	"""La salida pasa a ser un rectangulo con las proporciones del trozo de entrada: mismo centro e inclinacion, dentro de lo que ocupaba."""
	(iw, ih), z = src_size(comp, g), np.array(size(comp), dtype=float)
	q = np.array(g['q'], dtype=float) * z
	top, bot, left, right = q[1] - q[0], q[2] - q[3], q[3] - q[0], q[2] - q[1]
	w, h = (np.hypot(*top) + np.hypot(*bot)) / 2, (np.hypot(*left) + np.hypot(*right)) / 2
	a, b = max(abs(g['i'][2]) * iw, 1.0), max(abs(g['i'][3]) * ih, 1.0)
	s, u = min(w / a, h / b), top + bot
	u = u / np.hypot(*u) if np.hypot(*u) > 1e-6 else np.array((1.0, 0.0))
	v = np.array((-u[1], u[0])) * (1 if u[0] * (left + right)[1] - u[1] * (left + right)[0] >= 0 else -1)     # reflejado sigue reflejado
	c = q.mean(0)
	g['q'] = [[float(x) for x in (c + (m - 0.5) * a * s * u + (n - 0.5) * b * s * v) / z] for m, n in FULLQ]


def same(a, b):
	return a == b if isinstance(a, (bool, str)) else abs(float(a) - float(b)) < 2e-3


def load_selected(comp):
	"""Panel = slice elegido. Solo escribe lo que cambia."""
	k = sel(comp)
	ranges(comp)
	state(comp)['shown'] = (k, bp(comp, k, 'geo').eval())
	for n, v in values(comp, get_geo(comp, k)).items():
		p = getattr(comp.par, n)
		if not same(v, p.eval()):
			p.val = v if isinstance(v, (bool, str)) else round(v, 3)


def edit_selected(comp, names):
	"""Pars de Selected que ha tocado el usuario -> forma del slice elegido. Los ecos de load_selected no cambian nada."""
	k = sel(comp)
	if state(comp).get('shown') != (k, bp(comp, k, 'geo').eval()):
		return load_selected(comp)               # el panel aun enseñaba otro slice: sus numeros no son de este
	g = get_geo(comp, k)
	now = values(comp, g)
	v = {n: getattr(comp.par, n).eval() for n in names}
	v = {n: x for n, x in v.items() if not same(now[n], x)}
	if not v:
		return
	if comp.par.Lock.eval():
		return load_selected(comp)
	iw, ih = src_size(comp)
	ow, oh = size(comp)
	for j, (n, s) in enumerate((('Inx', iw), ('Iny', ih), ('Inw', iw), ('Inh', ih), ('Inrot', 1.0))):
		if n in v:
			g['i'][j] = v[n] / s
	for n, f in (('Flipx', 'fx'), ('Flipy', 'fy')):
		if n in v:
			g[f] = int(v[n])
	bx, by, bw, bh = box(g['q'])
	for a, c, b, pn, wn, s in ((0, bx, bw, 'Boxx', 'Boxw', ow), (1, by, bh, 'Boxy', 'Boxh', oh)):
		nc = v[pn] / s if pn in v else c
		f = max(v[wn] / s, 1e-4) / b if wn in v and b > 1e-6 else 1.0
		if pn in v or wn in v:
			for p in g['q']:
				p[a] = nc + (p[a] - c) * f
	for j, c in enumerate(CORNERS):
		for a, s in ((0, ow), (1, oh)):
			n = c + 'xy'[a]
			if n in v:
				g['q'][j][a] = v[n] / s
	if g.get('k'):
		v = {n: x for n, x in v.items() if not n.startswith('Warp') and n not in COLOR + ('Source',)}   # una mascara no tiene malla ni color
	for n, f in (('Cutinvert', 'inv'), ('Soft', 's')):
		if n in v:
			g[f] = int(v[n]) if f == 'inv' else float(v[n])
			if not g[f]:
				g.pop(f)
	for ns, f, z in ((CPARS, 'c', 1.0), (BPARS, 'e', 0.0)):
		if any(n in v for n in ns):
			g[f] = [float(v.get(n, now[n])) for n in ns]
			if all(abs(a - z) < 1e-6 for a in g[f]):
				g.pop(f)
	if 'Source' in v:
		g['n'] = int(v['Source'][2:]) - 1
		if not g['n']:
			g.pop('n')
	if 'Outscreen' in v:                             # otra pantalla: las fracciones se quedan (mismo sitio relativo)
		g['sc'] = min(max(int(v['Outscreen']), 0), NSC - 1)
		if not g['sc']:
			g.pop('sc')
		put(comp.par.Editscreen, str(g.get('sc', 0)))
	for n, f in (('Iskey', 'key'), ('Blackbg', 'bg')):
		if n in v:
			g[f] = int(v[n])
			if not g[f]:
				g.pop(f)
	if 'Warpmode' in v:
		w = get_w(g)
		w['m'] = WMODES.index(v['Warpmode'])
		set_w(g, w)
	if 'Warpcols' in v or 'Warprows' in v:
		resize_warp(g, int(v.get('Warpcols', now['Warpcols'])), int(v.get('Warprows', now['Warprows'])))
	set_geo(comp, k, g)
	load_selected(comp)


def ranges(comp):
	"""Recorrido de los sliders = tamaño real. Escribir normMax es lento: solo si cambia."""
	(iw, ih), (ow, oh) = src_size(comp), size(comp)
	for names, hi in ((('Inx', 'Inw'), iw), (('Iny', 'Inh'), ih), (('Boxx', 'Boxw', 'Tlx', 'Trx', 'Brx', 'Blx'), ow),
					  (('Boxy', 'Boxh', 'Tly', 'Try', 'Bry', 'Bly'), oh),
					  (('Blendl', 'Blendr'), iw / 2), (('Blendt', 'Blendb'), ih / 2)):
		for n in names:
			p = getattr(comp.par, n)
			if p.normMax != hi:
				p.normMax = hi


# ---- la lista
def rows(comp):
	return [{f: bp(comp, k, f).eval() for f in FIELDS} for k in range(count(comp))]


def write_rows(comp, rs, pick):
	comp.seq.Slice.numBlocks = max(len(rs), 1)
	for k, r in enumerate(rs):
		for f in FIELDS:
			put(bp(comp, k, f), r[f])
	put(comp.par.Select, pick + 1)
	sync(comp)


def new_name(rs, base='Slice'):
	used = {r['name'] for r in rs}
	i = sum(r['name'].startswith(base) for r in rs) + 1
	while '%s %d' % (base, i) in used:
		i += 1
	return '%s %d' % (base, i)


def blank(name, geo=''):
	return {'name': name, 'on': True, 'opacity': 1.0, 'solo': False, 'geo': geo}


def act(comp, name):
	"""Botones. Cada uno, un paso de deshacer."""
	if comp.par.Lock.eval():
		return
	edit_selected(comp, SEL)                     # numeros tocados en este mismo frame, antes de actuar
	rs, k = rows(comp), sel(comp)
	g = parse(rs[k]['geo'])
	if name in ('Add', 'Addmask', 'Duplicate') and len(rs) >= MAXS:
		return status(comp, 'No more than %d slices' % MAXS)
	ui.undo.startBlock('mapOUT ' + name)
	try:
		sc = {'sc': g['sc']} if g.get('sc') else {}  # lo nuevo, en la pantalla del elegido
		if name == 'Add':
			rs.insert(0, blank(new_name(rs), dump(dict({'q': [[0.25, 0.25], [0.75, 0.25], [0.75, 0.75], [0.25, 0.75]]}, **sc))))
			write_rows(comp, rs, 0)
		elif name == 'Addmask':
			ow, oh = size(comp)
			a, b = 0.25 * min(ow, oh) / ow, 0.25 * min(ow, oh) / oh
			q = [[0.5 + (x - 0.5) * 2 * a, 0.5 + (y - 0.5) * 2 * b] for x, y in FULLQ]
			rs.insert(0, blank(new_name(rs, 'Mask'), dump(dict({'k': 1, 'q': q}, **sc))))
			write_rows(comp, rs, 0)
		elif name == 'Duplicate':
			g['q'] = [[p[0] + 0.02, p[1] + 0.02] for p in g['q']]
			rs.insert(k, dict(rs[k], name=new_name(rs, 'Mask' if g.get('k') else 'Slice'), solo=False, geo=dump(g)))
			write_rows(comp, rs, k)
		elif name == 'Delete':
			rs.pop(k)
			rs = rs or [blank('Slice 1', dump(sc) if sc else '')]
			write_rows(comp, rs, min(k, len(rs) - 1))
		elif name in ('Up', 'Down'):
			j = k + (-1 if name == 'Up' else 1)
			if 0 <= j < len(rs):
				rs[k], rs[j] = rs[j], rs[k]
				write_rows(comp, rs, j)
		elif name in ('Resetin', 'Matchout', 'Resetout', 'Squareout', 'Flatwarp', 'Autocurve', 'Resetcolor', 'Matchin') or name in SHAPES:
			if name == 'Resetin':
				g['i'], g['fx'], g['fy'] = [0.5, 0.5, 1.0, 1.0, 0.0], 0, 0
			elif name == 'Matchout':
				g['i'] = list(box(g['q'])) + [0.0]
			elif name == 'Resetout':
				g['q'] = [list(p) for p in FULLQ]
				g.pop('w', None)
			elif name in SHAPES:
				set_rim(g, np.array(SHAPES[name], dtype=float))
			elif name == 'Flatwarp':
				w = get_w(g)
				set_w(g, dict(w, P=flat(w['c'], w['r']), t={}))
			elif name == 'Matchin':
				if g.get('k'):
					return
				match_in(comp, g)
			elif name == 'Resetcolor':
				g.pop('c', None)
			elif name == 'Autocurve':
				set_w(g, dict(get_w(g), t={}))
			else:
				x, y, w, h = box(g['q'])
				g['q'] = [[x + (a - 0.5) * w, y + (b - 0.5) * h] for a, b in FULLQ]
			set_geo(comp, k, g)
			load_selected(comp)
	finally:
		ui.undo.endBlock()


# ---- ajustes de la sala en un .json: slices, mascaras y lo del proyector (Output), menos la resolucion
def setup_dir(comp):
	return comp.par.Setupfolder.eval().strip() or os.path.join(os.path.expanduser('~'), 'Documents', 'l1vmet3s_av', 'mapOUT')


def setup_list(comp):
	try:
		names = sorted(f[:-5] for f in os.listdir(setup_dir(comp)) if f.lower().endswith('.json'))
	except OSError:
		names = []
	p = comp.par.Setupload
	if list(p.menuNames) != ['pick'] + names:
		p.menuNames, p.menuLabels = ['pick'] + names, ['Load' + chr(8230)] + names
	return names


def setup_save(comp):
	name = ''.join(c if c.isalnum() or c in ' -_' else '_' for c in comp.par.Setupname.eval().strip()).strip()[:64]
	if not name or name == 'pick':
		return put(comp.par.Setupstate, 'Write a Name first')
	edit_selected(comp, SEL)
	data = {'module': 'mapOUT', 'version': comp.par.Version.eval(), 'made_for': list(size(comp, 0)), 'slices': rows(comp),
			'screens': [{f: scp(comp, k, f).eval() for f in ('name', 'on', 'data')} for k in range(nscreens(comp))],
			'output': {n: getattr(comp.par, n).eval() for n in BG}}
	d = setup_dir(comp)
	try:
		os.makedirs(d, exist_ok=True)
		path = os.path.join(d, name + '.json')
		with open(path + '.tmp', 'w', encoding='utf-8') as f:
			json.dump(data, f, indent=1, ensure_ascii=False)
		os.replace(path + '.tmp', path)
	except OSError as e:
		return put(comp.par.Setupstate, 'Save failed: %s' % e)
	setup_list(comp)
	put(comp.par.Setupstate, 'Saved ' + name)


def setup_load(comp, name):
	if comp.par.Lock.eval():
		return put(comp.par.Setupstate, 'Shapes are locked')
	try:                                             # todo leido y comprobado antes de tocar nada
		with open(os.path.join(setup_dir(comp), name + '.json'), encoding='utf-8') as f:
			data = json.load(f)
		if data.get('module') != 'mapOUT' or not data['slices']:
			raise ValueError('not a mapOUT setup')
		rs = []
		for r in data['slices'][:MAXS]:
			if r['geo']:
				json.loads(r['geo'])
			rs.append({'name': str(r['name']), 'on': bool(r['on']), 'opacity': float(r['opacity']), 'solo': bool(r['solo']), 'geo': str(r['geo'])})
		out = {n: float(v) for n, v in data.get('output', {}).items() if n in SETUP_OUT}
		made = tuple(data.get('made_for') or size(comp, 0))
		scs = []
		if 'screens' in data:
			for r in data['screens'][:NSC]:
				d = json.loads(r['data']) if r['data'] else {}
				scs.append({'name': str(r['name']), 'on': bool(r['on']), 'data': d})
		else:                                            # sala de la 1.0: lo del proyector va a la pantalla 1
			d = {'p': [out.get(n, 1.0) for n in PROJ], 'e': [out.get(n, v) for n, v in zip(EDGE, SCDEF['e'])], 'b': [out.get(n, 0.0) for n in BLACK]}
			scs.append({'name': 'Screen 1', 'on': True, 'data': d})
		scs = scs or [{'name': 'Screen 1', 'on': True, 'data': {}}]
	except Exception as e:
		return put(comp.par.Setupstate, 'Load failed: %s' % e)
	commit(comp)
	have = nscreens(comp)
	comp.seq.Screen.numBlocks = len(scs)
	for k, r in enumerate(scs):                      # la resolucion de una pantalla que ya habia no cambia (como en la 1.0)
		d = dict(SCDEF, **r['data'])
		if k < have:
			cur = screen_data(comp, k)
			d['r'], d['z'] = cur['r'], cur['z']
		put(scp(comp, k, 'name'), r['name'])
		put(scp(comp, k, 'on'), r['on'])
		put(scp(comp, k, 'data'), screen_dump(d))
	write_rows(comp, rs, 0)
	for n, v in out.items():
		if n in BG:
			put(getattr(comp.par, n), v)
	commit(comp)
	put(comp.par.Editscreen, str(sel_screen(comp)))
	load_screen(comp)
	put(comp.par.Setupstate, 'Loaded ' + name + ('' if made == tuple(size(comp, 0)) else ' (made for %d x %d)' % made))


def commit(comp):
	"""Paso de deshacer (lo pone build2)."""


# ---- avisos
def status(comp, msg=None):
	if msg is None:
		rs, masks = rows(comp), sum(is_mask(comp, k) for k in range(count(comp)))
		hid = sum(1 for r in rs if not r['on'])
		n = len(rs) - masks
		msg = '1 slice' if n == 1 else '%d slices' % n
		if masks:
			msg += ', 1 mask' if masks == 1 else ', %d masks' % masks
		if hid:
			msg += ', %d off' % hid
		if any(r['solo'] for r in rs):
			msg += ' · SOLO'
		ns = nscreens(comp)
		for k in range(ns):
			w, h = size(comp, k)
			msg += (' · ' if ns == 1 else ' · S%d ' % (k + 1)) + ('%d x %d' % (w, h) if screen_on(comp, k) else 'off')
			t = comp.op('null_out' + SFX(k))
			if screen_on(comp, k) and 0 < t.width < w:
				msg += ' (the license gives %d x %d)' % (t.width, t.height)
		lost = sum(1 for r in rs if sc_of(r['geo']) >= ns)
		if lost:
			msg += ' · %d on a screen that is not added' % lost
		lost = [j + 1 for j, (c, u_) in enumerate(zip(connected(comp), used(comp))) if u_ and not c]
		if lost:
			msg += ' · no input' + ('' if lost == [1] else ' ' + ', '.join(str(j) for j in lost))
	put(comp.par.Status, msg)


def sync(comp):
	"""Nº de slices y tamaños -> state (lo leen mesh, look y el render) y panel."""
	s, st = state(comp), comp.op('state')
	if comp.seq.Screen.numBlocks > NSC:
		comp.seq.Screen.numBlocks = NSC
	for k in range(comp.seq.Screen.numBlocks):       # un bloque nuevo del '+' de la lista sale sin nombre
		if not scp(comp, k, 'name').eval().strip():
			put(scp(comp, k, 'name'), 'Screen %d' % (k + 1))
	s['n'], s['in'], s['out'], s['con'] = count(comp), in_sizes(comp), sizes(comp), connected(comp)
	s['used'], s['nsc'] = used(comp), comp.seq.Screen.numBlocks
	for j, v in enumerate((min(s['n'], MAXS),) + tuple(a for z in s['in'] for a in z)):
		put(getattr(st.par, 'const%dvalue' % j), v)
	write_screens(comp)
	screen_menus(comp)
	if int(comp.par.Select.eval()) > s['n']:
		comp.par.Select = s['n']
	load_selected(comp)
	load_screen(comp)
	status(comp)
	if 'setups' not in s:
		s['setups'] = True
		setup_list(comp)


def on_changed(comp, names):
	if 'Setupfolder' in names:
		setup_list(comp)
	if 'Setupload' in names and comp.par.Setupload.eval() != 'pick':
		name = comp.par.Setupload.eval()
		comp.par.Setupload = 'pick'
		return setup_load(comp, name)
	k = 'Slice%dgeo' % sel(comp)
	if 'Select' in names or k in names:
		if int(comp.par.Select.eval()) > count(comp):
			comp.par.Select = count(comp)
		if 'Select' in names:                        # la pagina Output sigue a la pantalla del elegido
			put(comp.par.Editscreen, str(sel_screen(comp)))
		load_selected(comp)
	else:
		mine = [n for n in names if n in SEL]
		if mine:
			edit_selected(comp, mine)
	ke = edit_screen_k(comp)
	if 'Editscreen' in names or 'Screen%ddata' % ke in names:
		load_screen(comp)
	elif any(n in OUTP for n in names):
		edit_screen(comp, names)
	if (any(n.startswith('Screen') or n == 'Outscreen' for n in names) or
			(any(n.endswith('geo') for n in names) and used(comp) != state(comp).get('used'))):
		sync(comp)
	elif any(n.startswith('Slice') and not n.endswith('geo') for n in names):
		status(comp)


def on_pulse(comp, name):
	if name == 'Setupsave':
		setup_save(comp)
	elif name == 'Setuprefresh':
		put(comp.par.Setupstate, '%d setups in the folder' % len(setup_list(comp)))
	elif name == 'Resetproj':
		for n in PROJ:
			put(getattr(comp.par, n), 1.0)
		edit_screen(comp, PROJ)
	else:
		act(comp, name)


def tick(comp):
	"""Cada frame: si han cambiado los bloques con + / -. Cada 30: tamaños y cable (sin pedir la imagen si nadie la mira)."""
	s = state(comp)
	s['frame'] += 1
	if count(comp) != s.get('n') or comp.seq.Screen.numBlocks != s.get('nsc'):
		return sync(comp)
	if s['frame'] >= 30:
		s['frame'] = 0
		t = comp.op('map_render').totalCooks
		moved = connected(comp) != s.get('con') or sizes(comp) != s.get('out')
		if moved or (t != s.get('cooks') and in_sizes(comp) != s.get('in')):
			sync(comp)
		s['cooks'] = t
'''.replace('<MAXS>', str(MAXS)).replace('<GRID>', str(GRID)).replace('<MAXD>', str(MAXD)).replace('<TEXW>', str(TEXW)).replace('<NIN>', str(NIN)).replace('<NSC>', str(NSC))
util = text_dat('util', -400, 400, UTIL)

PEXEC = '''def onValuesChanged(changes):
	op('util').module.on_changed(me.parent(), [c.par.name for c in changes])
	return

def onPulse(par):
	op('util').module.on_pulse(me.parent(), par.name)
	return

def onValueChange(par, prev):
	return

def onExpressionChange(par, val, prev):
	return

def onExportChange(par, val, prev):
	return

def onEnableChange(par, val, prev):
	return

def onModeChange(par, val, prev):
	return
'''
pe = make(parameterexecuteDAT, 'parexec', -200, 400)
pe.text = PEXEC
for n, v in (('op', '..'), ('pars', '* ^Status ^Setupstate'), ('custom', True), ('builtin', False), ('onpulse', True), ('valuechange', False),
			 ('valueschanged', True), ('active', True)):
	setpar(pe, n, v)

EXEC = '''def onStart():
	op('util').module.sync(me.parent())
	return

def onCreate():
	op('util').module.sync(me.parent())
	return

def onExit():
	return

def onFrameStart(frame):
	op('util').module.tick(me.parent())
	return

def onFrameEnd(frame):
	return

def onPlayStateChange(state):
	return

def onDeviceChange():
	return

def onProjectPreSave():
	return

def onProjectPostSave():
	return
'''
ex = make(executeDAT, 'exec', 0, 400)
ex.text = EXEC
for n in ('start', 'create', 'framestart', 'active'):
	setpar(ex, n, True)

# ---------------------------------------------------------------------------
# 3. Datos → texturas
# ---------------------------------------------------------------------------
st = make(constantCHOP, 'state', -400, 150)
CHS = [('slices', comp.seq.Slice.numBlocks)] + [('in%d%s' % (k + 1, a), v) for k in range(NIN) for a, v in (('w', 1280), ('h', 720))]
st.seq.const.numBlocks = len(CHS)
for j, (n, v) in enumerate(CHS):
	setpar(st, 'const%dname' % j, n)
	if not getattr(st.par, 'const%dvalue' % j).eval() or n.startswith('in'):
		setpar(st, 'const%dvalue' % j, v)

sc_ = make(constantCHOP, 'screens', -600, 150)
SCH = [(f + str(k + 1), v) for k in range(NSC) for f, v in zip(('w', 'h', 'on', 'bright', 'contrast', 'gamma', 'red', 'green', 'blue', 'egam', 'epow',
																 'elum', 'blackr', 'blackg', 'blackb'), (1280, 720, 0, 1, 1, 1, 1, 1, 1, 2.2, 2, 0.5, 0, 0, 0))]
sc_.seq.const.numBlocks = len(SCH)
for j, (n, v) in enumerate(SCH):
	setpar(sc_, 'const%dname' % j, n)
	setpar(sc_, 'const%dvalue' % j, v)

for name, x in (('mesh', -200), ('look', 0), ('shape', 175)):
	y = 280 if name == 'shape' else 150
	cb = text_dat(name + '_callbacks', x, y + 120, '''# NAME (Script TOP): solo cocina al cambiar un par que lee.
def onSetupParameters(scriptOp):
	return

def onPulse(par):
	return

def onCook(scriptOp):
	comp = scriptOp.parent()
	scriptOp.copyNumpyArray(comp.op('util').module.NAME(comp))
	return
'''.replace('NAME', name))
	t = make(scriptTOP, name, x, y)
	setpar(t, 'callbacks', cb.name)
	undock(t, (cb.name,))
	setpar(t, 'format', 'rgba32float')

# ---------------------------------------------------------------------------
# 4. Shaders
# ---------------------------------------------------------------------------
VERT = '''// map_mat (vertex): una instancia = un slice (la ultima es el slice 1, encima). La malla lee de mesh sus vertices en
// coordenadas homogeneas: la GPU interpola con la perspectiva exacta de las 4 esquinas.
uniform sampler2D sMesh;
uniform sampler2D sLook;
out vec2 vTex;             // punto de la imagen de entrada (origen arriba a la izquierda)
out vec2 vCell;            // punto del slice, 0..1
flat out vec4 vLook;
flat out vec4 vHead;       // contorno: donde empieza, cuantos lados, borde suave (fraccion del alto), 1 mascara + 2 invertido
flat out vec4 vTone;       // brillo, contraste, gamma, 1 key + 2 fondo negro
flat out vec4 vGain;       // ganancias r g b y entrada
flat out vec4 vBlend;      // fusion izquierda, derecha, arriba, abajo (fraccion del slice)
noperspective out vec2 vOut;   // punto de la salida, 0..1
uniform sampler2D sShape;
uniform vec4 uScr;         // x = pantalla de este material: los slices de las demas no se dibujan
const int SIDE = <GRID>;
const int TEXW = <TEXW>;
void main() {
	int s = TDInstanceID();
	ivec2 ij = ivec2(TDPos().xy * float(SIDE - 1) + 0.5);
	int k = ij.y * SIDE + ij.x;
	int a = 2 * SIDE * SIDE * s + k, b = a + SIDE * SIDE;
	vec3 h = texelFetch(sMesh, ivec2(a % TEXW, a / TEXW), 0).xyz;
	vec4 t = texelFetch(sMesh, ivec2(b % TEXW, b / TEXW), 0);
	vLook = texelFetch(sLook, ivec2(s, 0), 0);
	vHead = texelFetch(sShape, ivec2(4 * s, 0), 0);
	vTone = texelFetch(sShape, ivec2(4 * s + 1, 0), 0);
	vGain = texelFetch(sShape, ivec2(4 * s + 2, 0), 0);
	vBlend = texelFetch(sShape, ivec2(4 * s + 3, 0), 0);
	vOut = h.xy / h.z;
	vTex = t.xy;
	vCell = t.zw;
	gl_Position = vec4(2.0 * h.x - h.z, h.z - 2.0 * h.y, 0.5 * h.z, h.z);
	if (vLook.x <= 0.0 || abs(vLook.z - uScr.x) > 0.5) gl_Position = vec4(2.0, 2.0, 0.5, 1.0);
}
'''.replace('<GRID>', str(GRID)).replace('<TEXW>', str(TEXW))
PIX = '''// map_mat (pixel): la imagen (premultiplicada) con su opacidad; encima, guias del slice en px de la salida.
uniform sampler2D sSrc;
uniform sampler2D sSrc2;
uniform sampler2D sSrc3;
uniform sampler2D sSrc4;
uniform vec4 uMode;        // x = guias, y = identify
uniform vec4 uTone;        // del proyector: brillo, contraste, gamma
uniform vec4 uGain;
uniform vec4 uEdge;        // curva de la fusion: potencia, luminancia, gamma
uniform vec4 uBlack;       // negro de la zona sin fusion
flat in vec4 vTone;
flat in vec4 vGain;
flat in vec4 vBlend;
in vec2 vTex;
in vec2 vCell;
flat in vec4 vLook;
flat in vec4 vHead;
noperspective in vec2 vOut;
uniform sampler2D sShape;
out vec4 oFragColor;
const int TEXW = <TEXW>;
float Ink(float d, float w) { return clamp(w * 0.5 + 0.5 - d, 0.0, 1.0); }   // linea de w px a distancia d
vec4 Shp(int i) { return texelFetch(sShape, ivec2(i % TEXW, i / TEXW), 0); }
// distancia en px al contorno (negativa dentro), hasta far. n grupos de 8 lados desde o. R = px de la salida
float Rim(vec2 p, vec2 R, int o, int n, float far) {
	float d = far * far;
	bool in_ = false;
	for (int g = 0; g < n; g++, o += 9) {
		vec4 b = Shp(o);
		vec2 m = max(max(b.xy - p, p - b.zw), vec2(0.0)) * R;
		bool near = dot(m, m) < d, row = p.y >= b.y && p.y <= b.w && p.x <= b.z;
		if (!near) {
			if (row) {                                                         // todo el grupo a la derecha: basta con sus extremos
				if (p.x < b.x) { if ((Shp(o + 1).y > p.y) != (Shp(o + 8).w > p.y)) in_ = !in_; continue; }
			} else continue;
		}
		for (int i = o + 1; i < o + 9; i++) {
			vec4 s = Shp(i);
			vec2 a = (s.xy - p) * R, c = (s.zw - p) * R, e = c - a;
			vec2 q = a + e * clamp(-dot(a, e) / max(dot(e, e), 1e-9), 0.0, 1.0);
			d = min(d, dot(q, q));
			if ((s.y > p.y) != (s.w > p.y) && a.x - a.y * e.x / e.y > 0.0) in_ = !in_;
		}
	}
	return in_ ? -sqrt(d) : sqrt(d);
}
vec4 Grade(vec4 c, vec3 t, vec3 g) {
	if (c.a <= 0.0 || (t == vec3(1.0) && g == vec3(1.0))) return c;
	vec3 s = max((c.rgb / c.a * g * t.x - 0.5) * t.y + 0.5, vec3(0.0));
	return vec4(pow(s, vec3(1.0 / t.z)) * c.a, c.a);
}
// x = 0 en el borde, 1 donde acaba la fusion. Con luminancia 0.5 las dos rampas suman 1 (en luz)
float Ramp(float x, float w) {
	if (w <= 0.0) return 1.0;
	x = clamp(x / w, 0.0, 1.0);
	float f = x < 0.5 ? uEdge.y * pow(2.0 * x, uEdge.x) : 1.0 - (1.0 - uEdge.y) * pow(2.0 - 2.0 * x, uEdge.x);
	return pow(f, 1.0 / uEdge.z);
}
void main() {
	vec2 R = 1.0 / max(abs(vec2(dFdx(vOut.x), dFdy(vOut.y))), vec2(1e-7));
	int n = int(vHead.y + 0.5), kind = int(vHead.w + 0.5);
	bool isMask = (kind & 1) == 1, inv = (kind & 2) == 2;
	float soft = vHead.z * R.y, d = n > 0 ? Rim(vOut, R, int(vHead.x + 0.5), n, soft + 6.0) : -1e6;
	if (inv) d = -d;                                                           // d < 0: lo que se ve (slice) o lo que se tapa (mascara)
	if (isMask) d = -d;                                                        // el degradado cae siempre en la parte que se ve
	float v = soft > 0.5 ? smoothstep(0.0, soft, -d) : clamp(0.5 - d, 0.0, 1.0);
	vec2 ft = fwidth(vTex), fc = max(fwidth(vCell), vec2(1e-6));
	float f1 = max(fwidth(vCell.x - vCell.y), 1e-6), f2 = max(fwidth(vCell.x + vCell.y), 1e-6);
	vec2 uv = vec2(vTex.x, 1.0 - vTex.y);
	int src = int(vGain.w + 0.5);                                              // el mismo en todo el slice
	vec4 c = src == 0 ? texture(sSrc, uv) : src == 1 ? texture(sSrc2, uv) : src == 2 ? texture(sSrc3, uv) : texture(sSrc4, uv);
	// fuera de la imagen no hay nada (con un px de margen: el antialias del borde muestrea un poco mas alla)
	vec2 a = step(-ft, vTex) * step(vTex, 1.0 + ft);
	c *= a.x * a.y;
	bool mine = vLook.y > 0.5;
	if (isMask) {
		float a = (1.0 - v) * vLook.x;
		c = vec4(vec3(uMode.y > 0.5 && mine ? a : 0.0), a);
		if (uMode.x > 0.5) c = mix(c, vec4(mine ? vec3(0.863, 1.0, 0.18) : vec3(0.18, 0.95, 1.0), 1.0), Ink(abs(d), mine ? 3.0 : 1.5));
		oFragColor = TDOutputSwizzle(c);
		return;
	}
	int flags = int(vTone.w + 0.5);
	bool white = uMode.y > 0.5 && mine;                                        // identify: blanco, pero con su fusion (asi se comprueba)
	c = Grade(c, vTone.xyz, vGain.rgb);
	if ((flags & 1) == 1) c = vec4(c.aaa, 1.0);
	if ((flags & 2) == 2) c.a = 1.0;
	c = white ? vec4(1.0) : Grade(c, uTone.xyz, uGain.rgb);
	vec4 side = clamp(vec4(vCell.x, 1.0 - vCell.x, vCell.y, 1.0 - vCell.y), 0.0, 1.0);
	c *= Ramp(side.x, vBlend.x) * Ramp(side.y, vBlend.y) * Ramp(side.z, vBlend.z) * Ramp(side.w, vBlend.w);
	vec4 far = mix(vec4(1.0), clamp((side - vBlend) / fc.xxyy + 0.5, 0.0, 1.0), step(vec4(1e-6), vBlend));
	vec3 k = uBlack.rgb * far.x * far.y * far.z * far.w;                       // la fusion suma el negro de dos proyectores: se iguala el resto
	c = vec4(c.rgb * (1.0 - k) + k, c.a + (1.0 - c.a) * max(k.r, max(k.g, k.b)));
	c *= v * (white ? 1.0 : vLook.x);
	if (uMode.x > 0.5) {
		vec2 e = min(vCell, 1.0 - vCell) / fc;
		float g = Ink(min(e.x, e.y), mine ? 6.0 : 3.0);                        // el borde se ve solo por dentro: 3 y 1,5 px
		if (mine) {
			vec2 q = abs(fract(vCell * 8.0 + 0.5) - 0.5) / (8.0 * fc);
			g = max(g, 0.7 * Ink(min(q.x, q.y), 1.0));
			g = max(g, 0.5 * Ink(min(abs(vCell.x - vCell.y) / f1, abs(vCell.x + vCell.y - 1.0) / f2), 1.0));
		}
		vec4 b = mix(vec4(1e6), abs(side - vBlend) / fc.xxyy, step(vec4(1e-6), vBlend));
		g = max(g, Ink(min(min(b.x, b.y), min(b.z, b.w)), mine ? 2.0 : 1.0));  // donde acaba la fusion
		g *= clamp(0.5 - d, 0.0, 1.0);
		if (n > 0) g = max(g, Ink(abs(d), mine ? 3.0 : 1.5));
		c = mix(c, vec4(mine ? vec3(0.863, 1.0, 0.18) : vec3(1.0), 1.0), g);
	}
	oFragColor = TDOutputSwizzle(c);
}
'''.replace('<TEXW>', str(TEXW))
CARD = '''// Carta de ajuste: rejilla cuadrada (lado corto / 8) centrada, diagonales, circulos, cruz del centro, marco de 2 px y
// color segun la posicion (de izquierda a derecha, mas claro arriba) para reconocer cada zona.
out vec4 fragColor;
float L(float d, float w) { return clamp(w * 0.5 + 0.5 - d, 0.0, 1.0); }
void main() {
	vec2 res = uTDOutputInfo.res.zw, p = vUV.st * res, c = p - 0.5 * res;
	float s = min(res.x, res.y), cell = s / 8.0;
	vec2 id = floor(c / cell);
	float chk = mod(id.x + id.y, 2.0);
	vec3 hue = clamp(abs(mod(vUV.s * 5.0 + vec3(0.0, 4.0, 2.0), 6.0) - 3.0) - 1.0, 0.0, 1.0);
	vec3 col = mix(vec3(0.5), hue, 0.75) * mix(0.15, 0.55, vUV.t) * (0.5 + chk);
	vec2 g = abs(fract(c / cell + 0.5) - 0.5) * cell;
	float w = 0.8 * L(min(g.x, g.y), 1.0);
	vec2 n = normalize(vec2(res.y, res.x));
	w = max(w, 0.7 * L(min(abs(dot(c, vec2(n.x, -n.y))), abs(dot(c, n))), 1.5));
	float r = length(c);
	w = max(w, L(min(abs(r - 0.48 * s), abs(r - cell)), 2.0));
	vec2 m = abs(c);
	if (max(m.x, m.y) < cell) w = max(w, L(min(m.x, m.y), 3.0));
	vec2 e = min(p, res - p);
	w = max(w, step(min(e.x, e.y), 2.0));
	fragColor = TDOutputSwizzle(vec4(mix(col, vec3(1.0), w), 1.0));
}
'''
OVER = '''// Encima de todo: rejilla cuadrada centrada (lado corto / divisiones; los ejes, el doble de gruesos) y la cruz del raton.
uniform vec4 uGrid;        // x = divisiones (0 = sin rejilla), y = grosor en px
uniform vec4 uGcol;
uniform vec4 uCur;         // x, y (fraccion, origen arriba), 1 si se ve y grosor en px
uniform vec4 uCol;
out vec4 fragColor;
float L(float d, float w) { return clamp(w * 0.5 + 0.5 - d, 0.0, 1.0); }
void main() {
	vec2 R = uTDOutputInfo.res.zw, p = vUV.st * R, q = p - 0.5 * R;
	vec4 c = texture(sTD2DInputs[0], vUV.st);
	if (uGrid.x > 0.5) {
		float cell = min(R.x, R.y) / uGrid.x;
		vec2 g = abs(fract(q / cell + 0.5) - 0.5) * cell;
		c = mix(c, vec4(uGcol.rgb, 1.0), uGcol.a * max(L(min(g.x, g.y), uGrid.y), L(min(abs(q.x), abs(q.y)), 2.0 * uGrid.y)));
	}
	if (uCur.z > 0.5) {
		vec2 d = abs(p - vec2(uCur.x, 1.0 - uCur.y) * R);
		float w = uCur.w, m = min(d.x, d.y);
		c = mix(c, vec4(0.0, 0.0, 0.0, 1.0), 0.6 * L(m, w + 2.0));
		c = mix(c, vec4(uCol.rgb, 1.0), L(m, w));
	}
	fragColor = TDOutputSwizzle(c);
}
'''
text_dat('map_vertex', 350, 270, VERT, 'glsl')
text_dat('map_pixel', 525, 270, PIX, 'glsl')
text_dat('card_pixel', -200, -300, CARD, 'glsl')

# ---------------------------------------------------------------------------
# 5. Red
# ---------------------------------------------------------------------------
emp = make(constantTOP, 'empty', -600, 0)                # default de in1 sin cable
setpar(emp, 'outputresolution', 'custom')
setpar(emp, 'resolutionw', 16)
setpar(emp, 'resolutionh', 16)
for ch in ('colorr', 'colorg', 'colorb', 'alpha'):
	setpar(emp, ch, 0)

def card(name, x, y, ew, eh):
	c_ = make(glslTOP, name, x, y)
	setpar(c_, 'pixeldat', 'card_pixel')
	setpar(c_, 'computedat', '')
	undock(c_, ('card_pixel',))
	setpar(c_, 'outputresolution', 'custom')
	setexpr(c_, 'resolutionw', ew)
	setexpr(c_, 'resolutionh', eh)
	return c_


SRC = []
for k in range(NIN):
	n = '' if k == 0 else str(k + 1)
	x, y = (-400, 0) if k == 0 else (-1400, 150 - 300 * (k - 1))
	i_ = make(inTOP, 'in%d' % (k + 1), x, y)
	setpar(i_, 'label', 'Image %d' % (k + 1))
	connect(i_, 0, emp)
	card('card_in' + n, x, y - 150, "op('state')['in%dw']" % (k + 1), "op('state')['in%dh']" % (k + 1))
	s_ = make(switchTOP, 'src_sw' + n, x + 200, y)
	for q_, o_ in enumerate((i_, comp.op('card_in' + n), emp)):
		connect(s_, q_, o_)
	setexpr(s_, 'index', "mod('util').route(parent(), %d)" % k)
	SRC.append('src_sw' + n)

cur = make(constantCHOP, 'cursor', 525, -450)
cur.seq.const.numBlocks = 4
for j, n in enumerate(('x', 'y', 'on', 'scr')):              # scr = pantalla que enseña la ventana (la cruz solo sale en esa)
	setpar(cur, 'const%dname' % j, n)
make(cameraCOMP, 'map_cam', 175, 0)
text_dat('over_pixel', 700, -300, OVER, 'glsl')
VECS = (('uMode', ('parent().par.Guides', 'parent().par.Identify')), ('uTone', ('bright', 'contrast', 'gamma')), ('uGain', ('red', 'green', 'blue')),
		('uEdge', ('epow', 'elum', 'egam')), ('uBlack', ('blackr', 'blackg', 'blackb')), ('uScr', None))
for k in range(NSC):                             # una cadena por pantalla; la que no existe o esta apagada no cocina (out_sw -> empty)
	s_, dx = SFX(k), 1600 * k
	S = "op('screens')['%%s%d']" % (k + 1)
	if k == 0:
		card('card_out', -400, -300, S % 'w', S % 'h')
	else:
		card('card_out' + s_, 175 + dx, -150, S % 'w', S % 'h')
	m = make(glslMAT, 'map_mat' + s_, 350 + dx, 150)
	for n, v in (('vdat', 'map_vertex'), ('pdat', 'map_pixel'), ('blending', True), ('srcblend', 'one'), ('destblend', 'omsa'),
				 ('depthtest', False), ('depthwriting', False), ('cullface', 'neither')):
		setpar(m, n, v)
	undock(m, ('map_vertex', 'map_pixel'))
	m.seq.sampler.numBlocks = 3 + NIN
	for j, (n, t, f, a) in enumerate((('sSrc', 'src_sw', 'mipmaplinear', '8x'), ('sMesh', 'mesh', 'nearest', 'off'),
									  ('sLook', 'look', 'nearest', 'off'), ('sShape', 'shape', 'nearest', 'off')) +
									 tuple(('sSrc%d' % (i + 1), SRC[i], 'mipmaplinear', '8x') for i in range(1, NIN))):
		for a_, v in (('name', n), ('top', t), ('filter', f), ('anisotropy', a), ('extendu', 'hold'), ('extendv', 'hold')):
			setpar(m, 'sampler%d%s' % (j, a_), v)
	m.seq.vec.numBlocks = len(VECS)
	for j, (n, es) in enumerate(VECS):
		setpar(m, 'vec%dname' % j, n)
		if es is None:
			setpar(m, 'vec%dvaluex' % j, k)
			continue
		for a, e_ in zip('xyz', es):
			setexpr(m, 'vec%dvalue%s' % (j, a), e_ if e_.startswith('parent') else S % e_)

	geo = make(geometryCOMP, 'map_geo' + s_, 175 + dx, 150)
	for o in list(geo.children):
		if o.name != 'grid':
			o.destroy()
	gr = geo.op('grid') or geo.create(gridSOP, 'grid')
	for n, v in (('rows', GRID), ('cols', GRID), ('sizex', 1), ('sizey', 1), ('tx', 0.5), ('ty', 0.5)):
		setpar(gr, n, v)
	gr.render = gr.display = True
	setpar(geo, 'material', 'map_mat' + s_)
	setpar(geo, 'instancing', True)
	setpar(geo, 'instancecountmode', 'manual')
	setexpr(geo, 'numinstances', "op('state')['slices']")

	r = make(renderTOP, 'map_render' + s_, 350 + dx, 0)
	for n, v in (('camera', 'map_cam'), ('geometry', 'map_geo' + s_), ('lights', ''), ('antialias', 'aa8'), ('outputresolution', 'custom')):
		setpar(r, n, v)
	setexpr(r, 'resolutionw', S % 'w')
	setexpr(r, 'resolutionh', S % 'h')
	for ch in 'rgb':
		setexpr(r, 'bgcolor' + ch, 'parent().par.Background%s * parent().par.Backgrounda' % ch)
	setexpr(r, 'bgcolora', 'parent().par.Backgrounda')

	os_ = make(switchTOP, 'out_sw' + s_, 525 + dx, 0)
	connect(os_, 0, r)
	connect(os_, 1, comp.op('card_out' + s_))
	connect(os_, 2, emp)
	setexpr(os_, 'index', "(1 if parent().par.Testcard.eval() == 'output' else 0) if %s else 2" % (S % 'on'))
	ov = make(glslTOP, 'over' + s_, 700 + dx, -150)
	setpar(ov, 'pixeldat', 'over_pixel')
	setpar(ov, 'computedat', '')
	undock(ov, ('over_pixel',))
	connect(ov, 0, os_)
	CUR = "op('cursor')['on'] and int(op('cursor')['scr']) == %d" % k
	for j, (n, es) in enumerate((('uGrid', ("parent().par.Griddiv if parent().par.Grid == 'all' else 0", 'parent().par.Gridwidth')),
								 ('uCur', ("op('cursor')['x']", "op('cursor')['y']", "1 if %s else 0" % CUR, 'parent().par.Cursorwidth')),
								 ('uCol', tuple('parent().par.Cursorcolor' + a for a in 'rgb')), ('uGcol', tuple('parent().par.Gridcolor' + a for a in 'rgba')))):
		ov.seq.vec.numBlocks = max(ov.seq.vec.numBlocks, j + 1)
		setpar(ov, 'vec%dname' % j, n)
		for a, e_ in zip('xyzw', es):
			setexpr(ov, 'vec%dvalue%s' % (j, a), e_)
	osw = make(switchTOP, 'over_sw' + s_, 875 + dx, 0)
	connect(osw, 0, os_)
	connect(osw, 1, ov)
	setexpr(osw, 'index', "1 if %s and (parent().par.Grid == 'all' or (%s)) else 0" % (S % 'on', CUR))
	nu = make(nullTOP, 'null_out' + s_, 1050 + dx, 0)
	connect(nu, 0, osw)
	o1 = make(outTOP, 'out%d' % (k + 1), 1225 + dx, 0)
	setpar(o1, 'label', 'Screen %d' % (k + 1))
	connect(o1, 0, nu)

if comp.par.opviewer.mode == ParMode.CONSTANT:
	comp.par.opviewer = './null_out'
comp.clearScriptErrors(recurse=True)
util.module.sync(comp)
pe.cook(force=True)
print('build1: OK (v%s)' % VERSION)
