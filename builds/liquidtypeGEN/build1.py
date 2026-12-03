# liquidtypeGEN — build1: lienzo líquido con frases, medios y bloques (fase 1: motor de texto)
# Ejecutar DENTRO del COMP (Text DAT build1 → Run Script). Idempotente; conserva el panel.
#
# Inspirado en el comportamiento de TYPOPLUGIN303 (303.mtl); implementación propia.
# Fork de liquidgridGEN/build1: el motor de layout es el MISMO archivo
# (builds/liquidgridGEN/layout_module.py), insertado con tools/splice_module.py.
#
#   layout (módulo Python): árbol de cortes guillotina → hojas = celdas
#   typeset (módulo Python): frases → text0..text15 (Text TOP; 8-15 = en dos líneas) + caja de
#       la tinta → table_text; elige variante (giro, dos líneas) y aplica Min Text Height;
#       reparte las frases en las celdas (columna media = 100 + nº de frase)
#   exec_layout (Execute DAT): typeset.update + layout.tick cada frame
#   table_cells → datto_cells → chopto_cells → null_cells  (textura 32f, 2 filas)
#       fila 0: x0 y0 x1 y1  (0..1, origen ARRIBA-IZQUIERDA)
#       fila 1: media (-1 = bloque · 0-5 = entrada · 100+j = frase j) · rot · invert · solid
#   table_text → datto_text → chopto_text → null_text  (fila 0: caja de la tinta, fila 1: aspecto)
#   in1..in6 + null_cells + null_prev + null_text + text0..11 → glsl_grid → null_out → out1

# 1.2: Audio y Modulate comunes (Text DAT audiomod = builds/_shared/audiomod_module.py, bloque AUDIOMOD;
#   install al final): el audio entra por in7 (CHOP: audio en bruto o niveles) o desde un audioCTRL del
#   proyecto sin cable, con bandas Low / Mid / High / Full y Hit Band. El motor (layout) lee el nivel, los
#   golpes y los pars modulados de audiomod. Al reconstruir una 1.1: Audio CHOP → in7 / audioCTRL,
#   Level → Amount y Level → Coverage → slots de Modulate (Amount usa el pico entre respiraciones).

comp = me.parent()
N_IN = 6
MAX_CELLS = 32
N_TEXT = 16       # 8 frases × (una línea, dos líneas)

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
			elif p.style == 'Menu' and str(val) not in p.menuNames:     # StrMenu admite cualquier texto
				print('restore: %s=%r ya no es válido, queda %r' % (name, val, p.val))
			elif p.isMenu:
				p.val = str(val)             # por nombre (un int sería el índice; Int → menú)
			else:
				p.val = val
		except Exception as e:
			print('restore: AVISO', name, e)

# ---------------------------------------------------------------------------
# 1. Parámetros
# ---------------------------------------------------------------------------
# Level → Coverage (1.1) vive en la página Coverage, que se rehace aquí: se lee antes para convertirlo en un slot
_q = getattr(comp.par, 'Levelcoverage', None)
OLD_LC = _q.eval() if _q is not None and _q.mode == ParMode.CONSTANT else 0.0
PAGES = ('Layout', 'Motion', 'Text', 'Media', 'Color', 'Coverage', 'Output')    # Audio / Modulate: audiomod
saved = snapshot(PAGES)
for pg in list(comp.customPages):
	if pg.name in PAGES:
		pg.destroy()

def num(page, kind, name, label, default, lo, hi, clamp=(True, True)):
	p = (page.appendFloat if kind == 'f' else page.appendInt)(name, label=label)[0]
	p.default = p.val = default
	p.normMin, p.normMax = lo, hi
	p.min, p.max = lo, hi
	p.clampMin, p.clampMax = clamp
	return p

def menu(page, name, label, names, labels, default):
	p = page.appendMenu(name, label=label)[0]
	p.menuNames, p.menuLabels = names, labels
	p.default = p.val = default
	return p

pg = comp.appendCustomPage('Layout')
num(pg, 'i', 'Cells', 'Cells', 7, 1, MAX_CELLS)
num(pg, 'f', 'Balance', 'Unevenness', 0.6, 0.0, 1.0)          # 0 = cortes a la mitad · 1 = muy desiguales
num(pg, 'f', 'Minsize', 'Min Cell Size', 0.12, 0.02, 0.5)       # fracción del lado corto del lienzo
num(pg, 'f', 'Splitlong', 'Split Long Side', 0.8, 0.0, 1.0)    # prob. de cortar el lado largo de la celda
num(pg, 'i', 'Seed', 'Seed', 1, 0, 9999, (True, False))
pg.appendPulse('Randomize', label='Randomize Layout')
num(pg, 'f', 'Gap', 'Line Width (px)', 2.0, 0.0, 20.0, (True, False))
for sub, v in zip(pg.appendRGB('Linecolor', label='Line Color'), (0.85, 0.85, 0.85)):
	sub.default = sub.val = v

pg = comp.appendCustomPage('Motion')
p = pg.appendToggle('Animate', label='Animate')[0]; p.default = p.val = True
menu(pg, 'Sync', 'Sync', ['timeline', 'manual', 'free'],
     ['Timeline Tempo', 'Manual BPM', 'Free (seconds)'], 'timeline')
num(pg, 'f', 'Bpm', 'Manual BPM', 124.0, 40.0, 200.0, (True, False))
menu(pg, 'Breathe', 'Breathe Every (beats)', ['0.25', '0.5', '1', '2', '4', '8', '16'],
     ['1/4', '1/2', '1', '2', '4', '8', '16'], '1')
num(pg, 'f', 'Amount', 'Amount', 0.35, 0.0, 1.0, (True, False))   # sin tope: Modulate (audio) puede pasar de 1 (las paredes topan con Min Cell Size)
num(pg, 'f', 'Glide', 'Glide (s)', 0.25, 0.02, 2.0, (True, False))
num(pg, 'f', 'Elastic', 'Elastic', 0.3, 0.0, 0.9)          # 0 = suave · alto = rebota
# valores en compases (lo que lee el motor); etiquetas en beats para lo rápido (como gridGEN)
menu(pg, 'Restructure', 'Restructure Every', ['0', '0.0625', '0.125', '0.25', '0.5', '1', '2', '4', '8', '16', '32', '64'],
     ['Off', '1/4 beat', '1/2 beat', '1 beat', '2 beats', '1 bar', '2 bars', '4 bars', '8 bars', '16 bars', '32 bars', '64 bars'], '4')
menu(pg, 'Transition', 'Transition', ['cut', 'morph'], ['Cut', 'Morph (crossfade)'], 'cut')
num(pg, 'f', 'Morphtime', 'Morph Time (s)', 0.4, 0.05, 4.0, (True, False))
pg.appendPulse('Nextlayout', label='Next Layout')

pg = comp.appendCustomPage('Text')
# Una frase = una celda: nunca se corta ni se junta con otra. Text DAT (una por línea o fila)
# tiene prioridad sobre el par Text (frases separadas por |). Máximo 8.
p = pg.appendStr('Text', label='Text (phrases separated by |)')[0]
p.default = p.val = 'La Terrrazza|Closing Party'
pg.appendDAT('Textdat', label='Text DAT (one phrase per line)')
p = pg.appendToggle('Uppercase', label='Uppercase')[0]; p.default = p.val = False
num(pg, 'f', 'Textchance', 'Text Chance (with media)', 0.5, 0.0, 1.0)   # sin medios: todas
p = pg.appendToggle('Repeat', label='Repeat Phrases')[0]; p.default = p.val = True
p = pg.appendStrMenu('Font', label='Font')[0]; p.default = p.val = 'Arial'
try:
	# desplegable con las fuentes del sistema (y se puede escribir). me = el COMP: op('text0')
	# a secas buscaría desde el padre del COMP
	p.menuSource = "me.op('text0').par.font"
except Exception as e:
	print('build1: AVISO, menuSource de Font:', e)
# Style = variante real de la familia (typeface del Text TOP: Bold, ExtraCondensed Thin…). Si
# no existe en la familia elegida, typeset pone una válida (Regular si la hay)
p = pg.appendStrMenu('Typeface', label='Style')[0]; p.default = p.val = 'Bold'
try:
	p.menuSource = "me.op('text0').par.typeface"
except Exception as e:
	print('build1: AVISO, menuSource de Style:', e)
pg.appendFile('Fontfile', label='Font File (optional, overrides Font)')
num(pg, 'f', 'Tracking', 'Tracking (em)', 0.0, -0.1, 0.5, (False, False))   # espacio entre letras
num(pg, 'f', 'Textpad', 'Padding', 0.04, 0.0, 0.4)            # fracción del lado corto de la celda
# Legibilidad. Max Stretch: la frase se deforma como mucho N × su forma natural (1 = conserva
# la forma; alto = llena la celda siempre). Auto Rotate: en vertical si así la letra es más alta.
# Two Lines: frases de varias palabras en dos líneas si así es más legible. Las dos se deciden
# con la forma BASE de la celda (no saltan con la respiración). Min Text Height: por debajo, la
# celda pasa a bloque (con histéresis).
num(pg, 'f', 'Maxstretch', 'Max Stretch (×)', 3.0, 1.0, 8.0, (True, False))
p = pg.appendToggle('Autorotate', label='Auto Rotate')[0]; p.default = p.val = True
p = pg.appendToggle('Twolines', label='Two Lines')[0]; p.default = p.val = True
# interlineado extra entre las dos líneas, en em (0 = el de la fuente; negativo las junta)
num(pg, 'f', 'Linespacing', 'Line Spacing (em, 2 lines)', 0.0, -0.5, 1.0, (False, False))
num(pg, 'f', 'Mintextheight', 'Min Text Height (px, 0 = off)', 24.0, 0.0, 200.0, (True, False))
num(pg, 'i', 'Changeevery', 'Change Every (beats, 0 = with layout)', 0, 0, 32, (True, False))
# con Audio activo, cada golpe (Hit Level) reparte las frases de nuevo
p = pg.appendToggle('Changeonhit', label='Change on Audio Hit')[0]; p.default = p.val = True
# lado de la textura de cada frase (cuadrada; 1280 = máximo de la licencia no comercial)
menu(pg, 'Textres', 'Text Resolution', ['512', '1024', '1280'], ['512 px', '1024 px', '1280 px'], '1024')
# Tinta y papel: Palette = papel A, tinta B (como el duotono) · Custom = Text/Paper Color ·
# Auto = Palette en Duotone, Custom en Original/Mono. Invert = intercambia tinta y papel.
menu(pg, 'Inksource', 'Ink Source', ['auto', 'palette', 'custom'], ['Auto', 'Palette (A paper, B ink)', 'Custom'], 'auto')
for sub, v in zip(pg.appendRGB('Textcolor', label='Text Color'), (1.0, 1.0, 1.0)):
	sub.default = sub.val = v
for sub, v in zip(pg.appendRGBA('Papercolor', label='Paper Color'), (0.0, 0.0, 0.0, 1.0)):
	sub.default = sub.val = v
num(pg, 'f', 'Textinvert', 'Invert Chance (text)', 0.2, 0.0, 1.0)
p = pg.appendInt('Phrases', label='Phrases Loaded')[0]; p.readOnly = True

pg = comp.appendCustomPage('Media')
menu(pg, 'Fill', 'Fill', ['cover', 'stretch', 'fit'], ['Cover (crop)', 'Stretch', 'Fit (letterbox)'], 'cover')
menu(pg, 'Assign', 'Assign Media', ['shuffle', 'random', 'order'],
     ['Shuffle (all inputs used)', 'Random', 'In Order'], 'shuffle')
for sub, v in zip(pg.appendRGBA('Blockcolor', label='Block Color'), (0.9, 0.05, 0.05, 1)):
	sub.default = sub.val = v
# Bloques lisos (Solid Chance) y celdas sin medio. Single = todos en Block Color · Color +
# Negative = Block Color y su negativo (tono opuesto) · Palette = A y B · Auto = Palette en
# Duotone, Color + Negative en Original/Mono. Second Color Chance = proporción con el 2.º color
# (sorteo propio: Invert Chance solo afecta a las imágenes).
menu(pg, 'Blockcolors', 'Block Colors', ['auto', 'single', 'negative', 'palette'],
     ['Auto', 'Single (Block Color)', 'Color + Negative', 'Palette A/B'], 'auto')
num(pg, 'f', 'Secondprob', 'Second Color Chance', 0.2, 0.0, 1.0)
num(pg, 'f', 'Solidprob', 'Solid Chance', 0.1, 0.0, 1.0)      # bloque liso de color A
# Hide Empty Cells: las celdas sin frase ni medio no se dibujan (ni bloque, ni línea, ni fondo: transparentes).
# Los bloques lisos de Solid Chance sí se dibujan: con Solid Chance 0, solo tipo.
p = pg.appendToggle('Hideempty', label='Hide Empty Cells')[0]; p.default = p.val = False
num(pg, 'f', 'Rotprob', 'Rotate Chance', 0.0, 0.0, 1.0)       # contenido girado 90°
num(pg, 'f', 'Zoom', 'Zoom', 0.15, 0.0, 1.0, (True, False))   # zoom lento dentro de la celda
num(pg, 'f', 'Zoomspeed', 'Zoom Speed (cycles/bar)', 0.25, 0.0, 4.0, (True, False))

pg = comp.appendCustomPage('Color')
menu(pg, 'Colormode', 'Mode', ['original', 'duotone', 'mono'], ['Original', 'Duotone (A → B)', 'Mono'], 'original')
for sub, v in zip(pg.appendRGB('Colora', label='Color A (shadows)'), (0.93, 0.08, 0.08)):
	sub.default = sub.val = v
for sub, v in zip(pg.appendRGB('Colorb', label='Color B (lights)'), (1.0, 1.0, 1.0)):
	sub.default = sub.val = v
num(pg, 'f', 'Threshold', 'Threshold', 0.5, 0.0, 1.0)
num(pg, 'f', 'Softness', 'Softness', 0.3, 0.0, 1.0)            # 0 = dos tintas duras · 1 = degradado
num(pg, 'f', 'Invertprob', 'Invert Chance', 0.2, 0.0, 1.0)

pg = comp.appendCustomPage('Coverage')
# Fracción de celdas visibles; las apagadas muestran Background (alpha 0 = transparente). Fade:
# fundido por celda (s). Order: cuáles se van primero. El audio, por Modulate (slot sobre Coverage).
# Protect Text: las celdas con frase son las últimas en apagarse.
num(pg, 'f', 'Coverage', 'Coverage', 1.0, 0.0, 1.0)
num(pg, 'f', 'Coveragefade', 'Fade (s)', 0.3, 0.0, 4.0, (True, False))
menu(pg, 'Coverageorder', 'Order', ['random', 'small', 'large'], ['Random', 'Small First', 'Large First'], 'random')
p = pg.appendToggle('Linesonempty', label='Lines on Empty')[0]; p.default = p.val = False
p = pg.appendToggle('Protecttext', label='Protect Text')[0]; p.default = p.val = True

pg = comp.appendCustomPage('Output')
menu(pg, 'Outres', 'Output Resolution', ['project', 'custom'], ['Project', 'Custom'], 'project')
for sub, v in zip(pg.appendInt('Outsize', label='Custom Size', size=2), (1920, 1080)):
	sub.default = sub.val = v
	sub.min = sub.normMin = 16
	sub.clampMin = True
	sub.normMax = 3840
	try:
		sub.enableExpr = "me.par.Outres == 'custom'"
	except Exception as e:
		print('build1: AVISO, enableExpr:', e)
for sub, v in zip(pg.appendRGBA('Background', label='Background'), (0, 0, 0, 1)):
	sub.default = sub.val = v

restore(saved)
print('build1: parámetros OK')

# ---------------------------------------------------------------------------
# 2. Motor de layout
# ---------------------------------------------------------------------------
LAYOUT = '''# layout: partición guillotina del lienzo en celdas (árbol de cortes) + animación.
# Nodo interno: {'axis': 0 vertical (corta en x) | 1 horizontal (corta en y),
#               'base', 'target', 'cur', 'vel': proporciones 0..1, 'a', 'b': hijos}.
# Hoja: {'leaf': i}.
# Estado en comp.storage: lg_tree, lg_sig, lg_beats, lg_breath, lg_bar, lg_struct,
#                         lg_media, lg_morph (0..1, 1 = sin morph).
# Audio: si el COMP tiene audiomod (builds/_shared/audiomod_module.py), el nivel, los golpes y los pars
# modulados salen de ahí (pv pasa por su val; los Level → X son slots de Modulate); sin audiomod, el
# audio propio de siempre (par Audio CHOP, Level → Amount / Coverage, Hit Level).
import math
import random

N_IN = 6
MAX_CELLS = 32
HEADER = ['x0', 'y0', 'x1', 'y1', 'media', 'rot', 'invert', 'solid', 'vis', 'c1', 'c2', 'c3']
# fila 2 de la textura: vis = opacidad de la celda (Coverage), c1..c3 libres


def am(comp):
	"""El módulo audiomod del COMP, o None (versiones con el audio propio)."""
	d = comp.op('audiomod')
	return d.module if d is not None else None


_MODS = {}                                   # pars que lleva algún slot, por COMP y frame


def modset(comp, a):
	"""Pars con un slot de Modulate activo (leído una vez por frame: val() de cada par costaba ~0,25 ms)."""
	f = absTime.frame
	hit = _MODS.get(comp.path)
	if hit is not None and hit[0] == f:
		return hit[1]
	k2p = a._keys(comp)[1]
	p = comp.par
	out = set()
	for i in range(1, a.SLOTS + 1):
		if p['M%dsrc' % i].eval() != 'off':
			n = k2p.get(p['M%dtarget' % i].eval())
			if n:
				out.add(n)
	_MODS[comp.path] = (f, out)
	return out


def pv(comp, name, default):
	"""Valor de un par que no todos los módulos tienen (liquidwarpFX no tiene Assign, Rotprob…).
	Con audiomod, por su val si un slot de Modulate lleva el par (el valor modulado)."""
	p = getattr(comp.par, name, None)
	if p is None:
		return default
	a = am(comp)
	if a is None or name not in modset(comp, a):
		return p.eval()
	return a.val(comp, name)


def connected(comp):
	out = []
	for k in range(N_IN):
		try:
			if comp.inputConnectors[k].connections:
				out.append(k)
		except Exception:
			pass
	return out


def size(comp):
	if comp.par.Outres.eval() == 'custom':
		return int(comp.par.Outsize1.eval()), int(comp.par.Outsize2.eval())
	win = op('/perform')
	c = win.par.winop.eval() if win is not None else None
	if c is not None and hasattr(c.par, 'w'):
		return int(c.par.w.eval()), int(c.par.h.eval())
	return 1280, 720


# ---------------------------------------------------------------------------
# Generación
# ---------------------------------------------------------------------------
def generate(n, unevenness, minsize, splitlong, seed, W, H):
	"""Árbol con hasta n hojas. minsize = fracción del lado corto del lienzo."""
	rng = random.Random(seed)
	minpx = minsize * min(W, H)
	nodes = [{'leaf': 0}]
	leaves = {0: (0.0, 0.0, 1.0, 1.0)}          # nodo -> rect normalizado
	nleaf = 1
	tries = 0
	while nleaf < n and tries < max(400, n * 12):       # cientos de celdas necesitan más intentos
		tries += 1
		ids = list(leaves)
		areas = [(leaves[i][2] - leaves[i][0]) * W * (leaves[i][3] - leaves[i][1]) * H for i in ids]
		nid = rng.choices(ids, weights=[a * a for a in areas])[0]   # las grandes, más papeletas
		x0, y0, x1, y1 = leaves[nid]
		wpx, hpx = (x1 - x0) * W, (y1 - y0) * H
		longer = 0 if wpx >= hpx else 1
		axis = longer if rng.random() < splitlong else 1 - longer
		span = wpx if axis == 0 else hpx
		if span < 2 * minpx:
			axis = 1 - axis
			span = wpx if axis == 0 else hpx
			if span < 2 * minpx:
				continue
		lo = minpx / span
		ratio = 0.5 + (rng.random() - 0.5) * unevenness
		ratio = min(max(ratio, lo), 1.0 - lo)
		ia, ib = len(nodes), len(nodes) + 1
		nodes.append({'leaf': 0})
		nodes.append({'leaf': 0})
		nodes[nid] = {'axis': axis, 'base': ratio, 'target': ratio, 'cur': ratio, 'vel': 0.0,
					  'a': ia, 'b': ib}
		del leaves[nid]
		if axis == 0:
			xm = x0 + (x1 - x0) * ratio
			leaves[ia], leaves[ib] = (x0, y0, xm, y1), (xm, y0, x1, y1)
		else:
			ym = y0 + (y1 - y0) * ratio
			leaves[ia], leaves[ib] = (x0, y0, x1, ym), (x0, ym, x1, y1)
		nleaf += 1
	order = []
	def walk(i):
		nd = nodes[i]
		if 'axis' in nd:
			walk(nd['a'])
			walk(nd['b'])
		else:
			nd['leaf'] = len(order)
			order.append(i)
	walk(0)
	return nodes


def required(nodes, minpx, i=0, memo=None):
	"""Ancho y alto mínimos (px) que necesita la rama i para que TODAS sus hojas midan
	al menos minpx. Corte vertical: anchos se suman, alto = el mayor; horizontal, al revés."""
	if memo is None:
		memo = {}
	nd = nodes[i]
	if 'axis' not in nd:
		memo[i] = (minpx, minpx)
		return memo
	required(nodes, minpx, nd['a'], memo)
	required(nodes, minpx, nd['b'], memo)
	wa, ha = memo[nd['a']]
	wb, hb = memo[nd['b']]
	memo[i] = (wa + wb, max(ha, hb)) if nd['axis'] == 0 else (max(wa, wb), ha + hb)
	return memo


def rects(nodes, W, H, minpx, i=0, r=(0.0, 0.0, 1.0, 1.0), out=None, req=None):
	"""Rectángulos de las hojas con las proporciones actuales ('cur'), en orden de 'leaf'.
	Recorta 'cur' y 'target' con lo que necesita cada rama (no solo los hijos directos),
	así ninguna celda baja del tamaño mínimo aunque los cortes se muevan mucho."""
	if out is None:
		out = {}
	if req is None:
		req = required(nodes, minpx)
	nd = nodes[i]
	x0, y0, x1, y1 = r
	if 'axis' not in nd:
		out[nd['leaf']] = r
		return out
	k = 0 if nd['axis'] == 0 else 1
	span = (x1 - x0) * W if k == 0 else (y1 - y0) * H
	need_a, need_b = req[nd['a']][k], req[nd['b']][k]
	if span <= 0:
		lo = hi = 0.5
	elif need_a + need_b >= span:                    # no cabe: reparto proporcional
		lo = hi = need_a / (need_a + need_b)
	else:
		lo, hi = need_a / span, 1.0 - need_b / span
	nd['cur'] = min(max(nd['cur'], lo), hi)
	nd['target'] = min(max(nd['target'], lo), hi)
	t = nd['cur']
	if nd['axis'] == 0:
		xm = x0 + (x1 - x0) * t
		rects(nodes, W, H, minpx, nd['a'], (x0, y0, xm, y1), out, req)
		rects(nodes, W, H, minpx, nd['b'], (xm, y0, x1, y1), out, req)
	else:
		ym = y0 + (y1 - y0) * t
		rects(nodes, W, H, minpx, nd['a'], (x0, y0, x1, ym), out, req)
		rects(nodes, W, H, minpx, nd['b'], (x0, ym, x1, y1), out, req)
	return out


def assign(ncell, conn, mode, seed):
	"""Medio por celda (índice de entrada 0..5, -1 = bloque liso si no hay entradas)."""
	if not conn:
		return [-1] * ncell
	rng = random.Random(seed * 7919 + 13)
	if mode == 'order':
		return [conn[i % len(conn)] for i in range(ncell)]
	if mode == 'random':
		return [rng.choice(conn) for _ in range(ncell)]
	out = []                                   # shuffle: todas las entradas salen antes de repetir
	while len(out) < ncell:
		bag = list(conn)
		rng.shuffle(bag)
		out += bag
	return out[:ncell]


def struct_seed(comp, struct):
	return int(comp.par.Seed.eval()) * 1009 + struct


def make_structure(comp, struct):
	p = comp.par
	W, H = size(comp)
	seed = struct_seed(comp, struct)
	# tope = el máximo del par Cells de cada módulo (32 en grid/type, más en liquidwarpFX)
	cap = int(p.Cells.max) if p.Cells.clampMax else MAX_CELLS
	nodes = generate(min(int(p.Cells.eval()), cap), p.Balance.eval(), p.Minsize.eval(),
					 p.Splitlong.eval(), seed, W, H)
	nleaf = sum(1 for nd in nodes if 'axis' not in nd)
	comp.store('lg_tree', nodes)
	comp.store('lg_media', assign(nleaf, connected(comp), pv(comp, 'Assign', 'order'), seed))
	# sorteos fijos por celda (giro, inversión, bloque liso, 2.º color, texto): se comparan en
	# cada frame con las probabilidades del panel → cambiar una probabilidad actúa al momento
	# (el 5.º, para liquidtypeGEN, sale de otra semilla: los 4 primeros no cambian)
	# (el 5.º, texto, y el 6.º, Coverage, salen de otras semillas: los 4 primeros no cambian)
	rng = random.Random(seed * 104729 + 7)
	rng5 = random.Random(seed * 7349 + 3)
	rng6 = random.Random(seed * 5501 + 11)
	comp.store('lg_rand', [(rng.random(), rng.random(), rng.random(), rng.random(), rng5.random(),
							rng6.random()) for _ in range(nleaf)])
	comp.store('lg_struct', struct)
	comp.unstore('lg_vis')                       # la estructura nueva nace con su opacidad, sin fundido
	comp.unstore('lg_covk')


# ---------------------------------------------------------------------------
# Tablas
# ---------------------------------------------------------------------------
def write(comp, table='table_cells'):
	nodes = comp.fetch('lg_tree', None, search=False)
	media = comp.fetch('lg_media', [], search=False)
	if nodes is None:
		return
	W, H = size(comp)
	rs = rects(nodes, W, H, comp.par.Minsize.eval() * min(W, H))
	t = comp.op(table)
	if t.numRows != len(rs) + 1 or t.numCols != len(HEADER):
		t.clear()
		t.appendRow(HEADER)
		for i in range(len(rs)):
			t.appendRow([0] * len(HEADER))
	rnd = comp.fetch('lg_rand', [], search=False)
	p = comp.par
	prot, pinv, psol = pv(comp, 'Rotprob', 0.0), pv(comp, 'Invertprob', 0.0), pv(comp, 'Solidprob', 0.0)
	psec = pv(comp, 'Secondprob', 0.0)
	rows = []
	for i in range(len(rs)):
		x0, y0, x1, y1 = rs[i]
		m = media[i] if i < len(media) else -1
		ur, ui, us, ub = (tuple(rnd[i]) + (1.0,))[:4] if i < len(rnd) else (1.0, 1.0, 1.0, 1.0)
		solid = us < psol
		# columna invert: imagen invertida (Invert Chance) o, en un bloque, 2.º color (Second Color Chance)
		inv = ub < psec if (m < 0 or solid) else ui < pinv
		rows.append([x0, y0, x1, y1, m, int(ur < prot), int(inv), int(solid), 1.0, 0, 0, 0])
	# enganches opcionales: 'typeset' (liquidtypeGEN) reparte frases en la columna media
	# (100 + j); 'cellfx' (liquidwarpFX) pone el efecto de cada celda en c1..c3
	for hook in ('typeset', 'cellfx'):
		hd = comp.op(hook)
		if hd is not None:
			hd.module.apply(comp, rows, rnd)
	vis = coverage(comp, rows, rnd, W, H)
	# fila entera de una vez y como texto: con valores que cambian, celda a celda cuesta ~18 ms
	# con 256 celdas y replaceRow ~1 ms
	for i, row in enumerate(rows):
		row[8] = vis[i]
		t.replaceRow(i + 1, ['%.6g' % v for v in row])


def base_rects(comp, W, H):
	"""Celdas con los cortes en su proporción BASE (sin respiración): para decisiones que no
	deben saltar mientras las paredes se mueven (orden de Coverage, variante de texto)."""
	nodes = comp.fetch('lg_tree', None, search=False)
	if nodes is None:
		return {}
	copy = [dict(nd) for nd in nodes]
	for nd in copy:
		if 'axis' in nd:
			nd['cur'] = nd['target'] = nd['base']
	return rects(copy, W, H, comp.par.Minsize.eval() * min(W, H))


def coverage(comp, rows, rnd, W, H):
	"""Opacidad por celda. Coverage (+ Level → Coverage × nivel de audio) = fracción visible; las
	celdas se ordenan (Random por su sorteo / Small First / Large First, por el área BASE) y las
	k primeras se ven (k = Coverage × nº redondeado, con histéresis: no parpadea si Coverage
	oscila en un límite). Nunca queda una celda a medias: cada una va de 1 a 0 (o al revés) a
	ritmo lineal (Fade s). Protect Text (liquidtypeGEN): las frases son las últimas en irse.
	Left / Right / Top / Bottom (gridGEN): barrido desde ese lado del lienzo."""
	p = comp.par
	n = len(rows)
	if getattr(p, 'Coverage', None) is None or n == 0:
		return [1.0] * n
	if am(comp) is not None:                     # audio por Modulate (slot sobre Coverage)
		cov = min(max(pv(comp, 'Coverage', 1.0), 0.0), 1.0)
	else:
		lvl = comp.fetch('lg_level', 0.0, search=False) if p.Audio.eval() else 0.0
		cov = min(max(p.Coverage.eval() + pv(comp, 'Levelcoverage', 0.0) * lvl, 0.0), 1.0)
	order = p.Coverageorder.eval()
	base = base_rects(comp, W, H) if order != 'random' else {}
	protect = getattr(p, 'Protecttext', None) is not None and p.Protecttext.eval()
	def key(i):
		r = rnd[i] if i < len(rnd) else ()
		u = r[5] if len(r) > 5 else 0.5
		if order == 'random':
			k = u
		else:
			x0, y0, x1, y1 = base.get(i, rows[i][:4])
			if order in ('left', 'right', 'top', 'bottom'):
				# barrido por el lienzo (gridGEN): visibles primero las de ese lado (centro de la celda)
				c = (x0 + x1) * 0.5 if order in ('left', 'right') else (y0 + y1) * 0.5
				k = c if order in ('left', 'top') else -c
			else:
				area = (x1 - x0) * (y1 - y0)
				k = -area if order == 'small' else area    # visibles primero: grandes / pequeñas
		return (0 if (protect and rows[i][4] >= 100) else 1, k)
	ranked = sorted(range(n), key=key)
	raw = cov * n
	k = comp.fetch('lg_covk', None, search=False)
	if k is None or k > n or abs(raw - k) > 0.6:     # histéresis de ±0,6 celdas
		k = int(round(raw))
		comp.store('lg_covk', k)
	target = [0.0] * n
	for rank, i in enumerate(ranked):
		target[i] = 1.0 if rank < k else 0.0
	cur = comp.fetch('lg_vis', None, search=False)
	if cur is None or len(cur) != n:
		cur = list(target)
	else:
		step = 1.0 / max(project.cookRate, 1.0) / max(pv(comp, 'Coveragefade', 0.3), 1e-3)
		cur = [c + max(min(tg - c, step), -step) for c, tg in zip(cur, target)]
	comp.store('lg_vis', cur)
	return cur


def next_structure(comp, morph=None):
	"""Cambio de estructura: layout y reparto de medios nuevos (corte o morph)."""
	if morph is None:
		morph = comp.par.Transition.eval() == 'morph'
	if morph:
		comp.op('table_prev').copy(comp.op('table_cells'))
		comp.store('lg_morph', 0.0)
	else:
		comp.store('lg_morph', 1.0)
	old = comp.fetch('lg_tree', None, search=False) or []
	vels = [abs(nd['vel']) for nd in old if 'axis' in nd]
	momentum = sum(vels) / len(vels) if vels else 0.0
	make_structure(comp, comp.fetch('lg_struct', 0, search=False) + 1)
	# la estructura nueva nace con los cortes en su base: sus objetivos se sortean YA (si
	# esperara a la siguiente respiración se quedaría quieta un Breathe entero) y hereda el
	# impulso de la anterior (velocidad media hacia su objetivo): sin él, el muelle arranca
	# desde cero y se ve un arranque lento tras cada cambio.
	if comp.par.Animate.eval():
		nodes = comp.fetch('lg_tree', None, search=False)
		# mismo pico de audio que la respiración que acaba de empezar (o lo que va sonando desde ella)
		new_targets(comp, nodes, comp.fetch('lg_breath', 0, search=False), consume=False)
		for nd in nodes:
			if 'axis' in nd:
				nd['vel'] = momentum * (1.0 if nd['target'] >= nd['base'] else -1.0)
	write(comp)


# ---------------------------------------------------------------------------
# Animación
# ---------------------------------------------------------------------------
def signature(comp):
	p = comp.par
	return (p.Cells.eval(), round(p.Balance.eval(), 4), round(p.Minsize.eval(), 4),
			round(p.Splitlong.eval(), 4), p.Seed.eval(), pv(comp, 'Assign', 'order'), size(comp),
			tuple(connected(comp)))


def bpm(comp):
	p = comp.par
	mode = p.Sync.eval()
	if mode == 'manual':
		return max(p.Bpm.eval(), 1.0)
	if mode == 'free':
		return 60.0                              # 1 "beat" = 1 segundo
	t = op('/local/time')
	try:
		return float(t.par.tempo.eval()) if t is not None else float(comp.time.tempo)
	except Exception:
		return 120.0


def audio_level(comp):
	"""Nivel 0..1. Level: canal del CHOP tal cual. Raw: null_audio (mono → filtro → RMS → gain).
	Auto: Raw si el CHOP es de audio (> 1 kHz), Level si no."""
	p = comp.par
	if not p.Audio.eval():
		return 0.0
	c = p.Audiochop.eval()
	if c is None or not c.numChans:
		return 0.0
	mode = p.Audioinput.eval()
	if mode == 'auto':
		mode = 'raw' if c.rate > 1000 else 'level'
	try:
		if mode == 'raw':
			n = comp.op('null_audio')
			return min(max(float(n[0].eval()), 0.0), 1.0) if n is not None and n.numChans else 0.0
		name = p.Audiochan.eval().strip()
		ch = c[name] if name else c[0]
		return float(ch.eval()) if ch is not None else 0.0
	except Exception:
		return 0.0


def hit(comp, nodes):
	"""Un golpe de audio: lg_hits + 1 (lo leen typeset / cellfx), Push y New Targets on Hit."""
	hits = comp.fetch('lg_hits', 0, search=False) + 1
	comp.store('lg_hits', hits)
	rng = random.Random(struct_seed(comp, comp.fetch('lg_struct', 0, search=False)) * 17 + hits)
	push = pv(comp, 'Push', 0.0) * 3.0          # gridmaskFX no tiene Push ni Hit Targets
	for nd in nodes:
		if 'axis' in nd:
			nd['vel'] += push * (1.0 if rng.random() < 0.5 else -1.0)
	if pv(comp, 'Hittargets', False):
		new_targets(comp, nodes, 1000000 + hits)


def audio_step(comp, nodes, level):
	"""Sin audiomod. Golpe = cruce de Hit Level hacia arriba (rearme por debajo del 80 %, mínimo 0,1 s)."""
	p = comp.par
	thr = p.Hitlevel.eval()
	armed = comp.fetch('lg_armed', True, search=False)
	now = absTime.frame / max(project.cookRate, 1.0)
	last = comp.fetch('lg_lasthit', -1.0, search=False)
	if last > now:                                # de otra sesión: el reloj vuelve a 0 al abrir
		last = -1.0
	if armed and level >= thr and now - last > 0.1:
		comp.store('lg_lasthit', now)
		comp.store('lg_armed', False)
		hit(comp, nodes)
	elif level < thr * 0.8:
		comp.store('lg_armed', True)


def hit_poll(comp, nodes, a):
	"""Con audiomod: los golpes los detecta audiomod (Hit Band, Hit Level); aquí se aplican los nuevos
	desde el frame anterior (como mucho 4 de una vez). Un contador que vuelve atrás (recarga) solo se
	resincroniza."""
	if not a.hits_live(comp):
		return
	h = a.hit_count(comp)
	seen = comp.fetch('lg_hitseen', None, search=False)
	comp.store('lg_hitseen', h)
	if seen is None or h <= seen:
		return
	for _ in range(min(h - seen, 4)):
		hit(comp, nodes)


def breath_amount(comp, consume=True):
	"""Amount de una respiración nueva. El audio SUMA movimiento: se usa el PICO desde la respiración
	anterior (no el valor del instante, que puede caer entre dos bombos) y se reinicia (consume) para el
	siguiente tramo; lg_lastpeak guarda el último usado: una estructura nueva lo reutiliza (consume=False;
	si no, su primer beat iría sin audio). Con audiomod: el pico del Amount modulado si lo lleva un slot
	con una banda de audio (Min = en silencio, Max = a tope); con otra fuente (LFO, Beat…), su valor ahora.
	Sin audiomod: Amount + Level → Amount × pico de nivel."""
	a = am(comp)
	if a is not None:
		v = pv(comp, 'Amount', 0.0)
		if 'Amount' not in modset(comp, a) or a.mod_src(comp, 'Amount') not in a.BANDS:
			return v
		pk = max(v, comp.fetch('lg_apeak', 0.0, search=False))
		if consume:
			comp.store('lg_apeak', 0.0)
			comp.store('lg_lastapeak', pk)
			return pk
		return max(pk, comp.fetch('lg_lastapeak', 0.0, search=False))
	peak = comp.fetch('lg_peak', 0.0, search=False)
	if consume:
		comp.store('lg_peak', 0.0)
		comp.store('lg_lastpeak', peak)
	else:
		peak = max(comp.fetch('lg_lastpeak', 0.0, search=False), peak)
	return comp.par.Amount.eval() + pv(comp, 'Levelamount', 0.0) * peak


def new_targets(comp, nodes, breath, consume=True):
	amount = breath_amount(comp, consume)
	rng = random.Random(struct_seed(comp, comp.fetch('lg_struct', 0, search=False)) * 31 + breath)
	for nd in nodes:
		if 'axis' in nd:
			nd['target'] = nd['base'] + (rng.random() - 0.5) * amount


def step_springs(comp, nodes, dt):
	# Muelle: omega fija el tiempo de llegada (Glide); zeta < 1 rebota (Elastic).
	glide = max(pv(comp, 'Glide', 0.25), 0.02)
	omega = 4.0 / glide
	zeta = max(1.0 - pv(comp, 'Elastic', 0.3), 0.1)
	sub = max(1, int(math.ceil(dt * omega / 0.5)))   # subpasos: estable con Glide corto
	h = dt / sub
	for nd in nodes:
		if 'axis' not in nd:
			continue
		for _ in range(sub):
			acc = omega * omega * (nd['target'] - nd['cur']) - 2.0 * zeta * omega * nd['vel']
			nd['vel'] += acc * h
			nd['cur'] += nd['vel'] * h


def tick(comp):
	"""Desde exec_layout cada frame."""
	sig = signature(comp)
	if comp.fetch('lg_sig', None, search=False) != sig or comp.fetch('lg_tree', None, search=False) is None:
		comp.store('lg_sig', sig)
		comp.store('lg_morph', 1.0)
		make_structure(comp, 0)
		comp.store('lg_breath', -1)
		comp.store('lg_bar', -1)
	nodes = comp.fetch('lg_tree', None, search=False)
	p = comp.par
	dt = 1.0 / max(project.cookRate, 1.0)

	if p.Animate.eval():
		# Sync = Timeline: el reloj común de la librería (libclock), alineado con los demás módulos
		lc = comp.op('libclock')
		if p.Sync.eval() == 'timeline' and lc is not None:
			beats = lc.module.beats()
		else:
			beats = comp.fetch('lg_beats', 0.0, search=False) + dt * bpm(comp) / 60.0
		comp.store('lg_beats', beats)
		every = max(float(p.Breathe.eval()), 0.0625)          # beats; admite ¼ y ½ (gridGEN: menú)
		breath = int(beats // every)
		if breath != comp.fetch('lg_breath', -1, search=False):
			comp.store('lg_breath', breath)
			new_targets(comp, nodes, breath)
		bars = max(float(p.Restructure.eval()), 0.0)          # compases; admite ¼ y ½ (gridGEN: menú)
		if bars > 0:
			bar = int(beats // (4 * bars))
			last = comp.fetch('lg_bar', -1, search=False)
			if last < 0:
				comp.store('lg_bar', bar)
			elif bar != last:
				comp.store('lg_bar', bar)
				next_structure(comp)
				nodes = comp.fetch('lg_tree', None, search=False)
		a = am(comp)
		if a is not None:
			comp.store('lg_level', a.level(comp))
			if 'Amount' in modset(comp, a) and a.mod_src(comp, 'Amount') in a.BANDS:   # pico del Amount modulado hasta la siguiente respiración
				comp.store('lg_apeak', max(comp.fetch('lg_apeak', 0.0, search=False), pv(comp, 'Amount', 0.0)))
			hit_poll(comp, nodes, a)
		else:
			level = audio_level(comp)
			comp.store('lg_level', level)
			comp.store('lg_peak', max(comp.fetch('lg_peak', 0.0, search=False), level))
			if p.Audio.eval():
				audio_step(comp, nodes, level)
		step_springs(comp, nodes, dt)
	else:
		for nd in nodes:
			if 'axis' in nd:
				nd['target'] = nd['cur'] = nd['base']
				nd['vel'] = 0.0

	m = comp.fetch('lg_morph', 1.0, search=False)
	if m < 1.0:
		m = min(1.0, m + dt / max(pv(comp, 'Morphtime', 0.4), 0.01))
		comp.store('lg_morph', m)
	write(comp)
	st = comp.op('table_state')
	if st is not None:
		if float(st['morph', 1]) != m:
			st['morph', 1] = m
		st['beats', 1] = round(comp.fetch('lg_beats', 0.0, search=False), 3)
		st['struct', 1] = comp.fetch('lg_struct', 0, search=False)
		st['bpm', 1] = round(bpm(comp), 2)
	if getattr(p, 'Audiolevel', None) is not None:
		lv = round(comp.fetch('lg_level', 0.0, search=False), 3)
		if p.Audiolevel.eval() != lv:
			p.Audiolevel.val = lv
		h = comp.fetch('lg_hits', 0, search=False)
		if p.Hits.eval() != h:
			p.Hits.val = h
'''
lg = make(textDAT, 'layout', 0, 480)
lg.par.language = 'python'
lg.text = LAYOUT

# reloj común de la librería (Sync = Timeline): builds/_shared/libclock_module.py
LIBCLOCK = '''# libclock: reloj común de la librería para Sync = Timeline.
# Un solo contador de beats en op('/').storage['lib_clock'] = {'frame', 'beats'}: lo avanza el
# primer módulo que lo lee en cada frame (beats += frames / cookRate × tempo / 60) y todos los
# módulos en Timeline leen el mismo valor → sus golpes coinciden. Integra el tempo: no salta al
# cambiarlo (beats = absTime × tempo saltaba 16,8 beats con +0,1 BPM tras horas abiertas).
# Se inserta en cada módulo con tools/splice_module.py (bloque LIBCLOCK); fuente: este archivo.
import math

BAR = 16.0         # Resync global: la fase 0 cae en un múltiplo de 16 beats (sirve a cualquier Every)


def tempo():
	t = op('/local/time')
	try:
		return float(t.par.tempo.eval())
	except Exception:
		return 120.0


def beats():
	"""Beats del reloj común. Lee absTime.frame siempre: la expresión que lo use se recalcula cada frame."""
	f = absTime.frame
	root = op('/')
	st = root.fetch('lib_clock', None, search=False)
	bpm = tempo()
	if not isinstance(st, dict) or 'frame' not in st or 'beats' not in st:
		st = {'frame': f, 'beats': 0.0}  # desde 0: los CHOPs guardan float32 (a 23 000 beats, pasos de 0,002)
	elif st['frame'] != f:
		df = f - st['frame']
		if df < 0 or df > 600:                   # reinicio del proyecto o salto raro: un frame
			df = 1
		st['beats'] += df / max(project.cookRate, 1.0) * bpm / 60.0
		st['frame'] = f
	root.store('lib_clock', st)
	return st['beats']


def held(comp, running):
	"""Para un Constant CHOP 'beat_lib': el reloj común mientras el módulo corre; con la animación
	parada (Animate / Play off) se queda en el último valor (guardado en el storage del módulo)."""
	if running:
		b = beats()
		comp.store('lib_hold', b)
		return b
	return comp.fetch('lib_hold', 0.0, search=False)


def resync():
	"""Fase 0 AHORA para todos los módulos en Timeline (salta al siguiente múltiplo de BAR)."""
	b = beats()
	st = op('/').fetch('lib_clock', None, search=False)
	st['beats'] = (math.floor(b / BAR) + 1.0) * BAR
	op('/').store('lib_clock', st)
'''
lcd = make(textDAT, 'libclock', 200, 640)
lcd.par.language = 'python'
lcd.text = LIBCLOCK

TYPESET = '''# typeset: frases → slots de texto (Text TOP text0..text15) + recorte por la tinta, y reparto
# de frases a celdas. Una frase es una unidad cerrada: nunca se corta ni se mezcla con otra.
# Slots: j = frase j en una línea · N_PHR + j = la misma frase en dos líneas (Two Lines).
# Estado en comp.storage: lt_slots (lo renderizado en cada slot), lt_count (nº de frases),
#                         lt_hidden (celdas ocultas por Min Text Height, con histéresis).
# table_text: una fila por slot · u0 v0 u1 v1 = caja de la tinta en UV del slot (v hacia arriba)
#             · aspect = ancho/alto real de la tinta · ok = 1 si hay texto · lines = 1 o 2.
import math
import random
import numpy

N_PHR = 8
N_TEXT = 2 * N_PHR
TCOLS = ['u0', 'v0', 'u1', 'v1', 'aspect', 'ok', 'lines', 'r1']
PER_FRAME = 1      # slots que se re-renderizan por frame (cada uno ~10 ms por la lectura)
BIAS = 1.15        # otra variante (rotada / dos líneas) solo si gana al menos un 15 %
HYST = 1.2         # Min Text Height: vuelve a mostrarse por encima de 1,2 × el mínimo


def phrases(comp):
	"""Text DAT (una frase por línea o fila) si está puesto; si no, el par Text separado por |."""
	p = comp.par
	d = p.Textdat.eval()
	if d is not None:
		if d.isTable:
			items = [' '.join(c.val for c in row) for row in d.rows()]
		else:
			items = d.text.splitlines()
	else:
		items = p.Text.eval().split('|')
	items = [' '.join(s.split()) for s in items]           # espacios repetidos fuera
	items = [s for s in items if s]
	if p.Uppercase.eval():
		items = [s.upper() for s in items]
	if len(items) > N_PHR:
		print('typeset: AVISO, %d frases; se usan las %d primeras' % (len(items), N_PHR))
	return items[:N_PHR]


def two_lines(s):
	"""Parte una frase de varias palabras en dos líneas lo más parejas posible (nunca una palabra)."""
	w = s.split(' ')
	if len(w) < 2:
		return ''
	best = min(range(1, len(w)), key=lambda k: abs(len(' '.join(w[:k])) - len(' '.join(w[k:]))))
	return ' '.join(w[:best]) + chr(10) + ' '.join(w[best:])


def ink_box(top):
	"""Caja de la tinta (alpha > 0) en píxeles: x0, y0, x1, y1 con y desde abajo, o None."""
	a = top.numpyArray(delayed=False)[:, :, 3]
	ys = numpy.nonzero(a.max(axis=1) > 0.004)[0]
	xs = numpy.nonzero(a.max(axis=0) > 0.004)[0]
	if not len(xs) or not len(ys):
		return None
	return int(xs[0]), int(ys[0]), int(xs[-1]) + 1, int(ys[-1]) + 1


def render(comp, j, s, res):
	"""Prepara el slot j con el texto s y devuelve su fila de table_text.
	El texto se dibuja COMPRIMIDO en una textura cuadrada (tamaño X e Y de la fuente
	independientes): la celda lo estira de todos modos, y así una frase larga conserva
	resolución vertical aunque la textura no pase de 1280 px (límite de la licencia)."""
	top = comp.op('text%d' % j)
	p = comp.par
	lines = 2 if chr(10) in s else 1
	top.par.text = s
	top.par.font = p.Font.eval()
	top.par.typeface = p.Typeface.eval()
	top.par.fontfile = p.Fontfile.eval()
	top.par.bold = False                        # la variante la da Style (typeface), no los toggles
	top.par.italic = False
	if not s:
		top.par.resolutionw, top.par.resolutionh = 16, 16
		return [0, 0, 1, 1, 1, 0, lines, 0]
	top.par.resolutionw, top.par.resolutionh = res, res
	# ancho por métricas (lineal con el tamaño X, tracking incluido) → la tinta ocupa ~90 %
	trk = p.Tracking.eval()                     # em: proporcional al tamaño X
	top.par.fontsizex, top.par.fontsizey = 100.0, 100.0
	top.par.trackingx = trk * 100.0
	w, h = top.evalTextSize(s)
	sx = 100.0 * 0.9 * res / max(w, 1.0)
	sy = (0.5 if lines == 1 else 0.3) * res
	# interlineado (solo dos líneas) en em del tamaño Y: así todo lo vertical escala junto
	lsp = p.Linespacing.eval() if lines == 2 else 0.0
	top.par.fontsizex, top.par.fontsizey = sx, sy
	top.par.trackingx = trk * sx
	top.par.linespacing = lsp * sy
	top.cook(force=True)
	box = ink_box(top)                          # una sola lectura de la textura (~10 ms)
	if box is None:
		return [0, 0, 1, 1, 1, 0, lines, 0]
	x0, y0, x1, y1 = box
	# aspecto real de la tinta (deshaciendo la compresión) para Max Stretch y la elección de variante
	asp = (x1 - x0) / sx / max((y1 - y0) / sy, 1e-6)
	# alto: la tinta medida (con ascendentes/descendentes) se escala a ~90 % del alto. El tamaño
	# Y es lineal y la alineación es por bbox centrada → la caja nueva se calcula, no se relee
	k = 0.9 * res / max(y1 - y0, 1)
	top.par.fontsizey = sy * k
	top.par.linespacing = lsp * sy * k
	hh = (y1 - y0) * k
	W, H = float(res), float(res)
	return [x0 / W, (H - hh) * 0.5 / H, x1 / W, (H + hh) * 0.5 / H, asp, 1, lines, 0]


def valid_style(comp):
	"""El menú Style lee las variantes de text0: se le pone la familia elegida al momento. Si
	el estilo no existe en esa familia (p. ej. 'Regular' en OT Neue Montreal), TD avisa y no
	dibuja la fuente → se elige uno válido: Regular/Book/Roman si lo hay, si no el primero."""
	p = comp.par
	t0 = comp.op('text0')
	if t0 is None or p.Fontfile.eval():
		return
	fam = p.Font.eval()
	if t0.par.font.eval() != fam:
		t0.par.font = fam
	names = list(dict.fromkeys(t0.par.typeface.menuNames))
	if names and p.Typeface.eval() not in names:
		pick = next((n for n in names if n.lower() in ('regular', 'book', 'roman', 'normal')), names[0])
		print('typeset: Style %r no existe en %r, queda %r' % (p.Typeface.eval(), fam, pick))
		p.Typeface.val = pick


def update(comp):
	"""Desde exec_layout cada frame. Solo re-renderiza los slots cuyo texto o fuente cambió,
	PER_FRAME por frame (cambiar la fuente con 8 frases en dos versiones = 16 frames)."""
	p = comp.par
	items = phrases(comp)
	res = int(p.Textres.eval())
	valid_style(comp)
	font = (p.Font.eval(), p.Typeface.eval(), p.Fontfile.eval(), res, round(p.Tracking.eval(), 4))
	two = p.Twolines.eval()
	texts = [items[j] if j < len(items) else '' for j in range(N_PHR)]
	texts += [two_lines(s) if two else '' for s in texts]
	lsp = round(p.Linespacing.eval(), 4)        # solo cambia los slots de dos líneas
	want = [(texts[j],) + font + ((lsp,) if j >= N_PHR else ()) for j in range(N_TEXT)]
	done = comp.fetch('lt_slots', None, search=False) or [None] * N_TEXT
	if len(done) != N_TEXT:
		done = [None] * N_TEXT
	if len(items) != comp.fetch('lt_count', -1, search=False):
		comp.store('lt_count', len(items))
		if getattr(p, 'Phrases', None) is not None:
			p.Phrases.val = len(items)
	todo = [j for j in range(N_TEXT) if done[j] != want[j]]
	if not todo:
		return
	t = comp.op('table_text')
	if t.numRows != N_TEXT + 1 or t.numCols != len(TCOLS):
		t.clear()
		t.appendRow(TCOLS)
		for _ in range(N_TEXT):
			t.appendRow([0] * len(TCOLS))
	done = list(done)
	for j in todo[:PER_FRAME]:
		row = render(comp, j, want[j][0], res)
		for c, v in enumerate(row):
			t[j + 1, c] = round(v, 6) if isinstance(v, float) else v
		done[j] = want[j]
	comp.store('lt_slots', done)


# ---------------------------------------------------------------------------
# Legibilidad
# ---------------------------------------------------------------------------
def letter_height(comp, rect, asp, lines, rot, W, H):
	"""Alto de letra (px) que tendría una variante en una celda, con Padding y Max Stretch
	(la frase se deforma como mucho Max Stretch × su forma natural; mismo cálculo que el shader)."""
	w, h = (rect[2] - rect[0]) * W, (rect[3] - rect[1]) * H
	if rot:
		w, h = h, w
	pad = max(comp.par.Textpad.eval(), 0.0) * min(w, h)
	iw, ih = max(w - 2 * pad, 1.0), max(h - 2 * pad, 1.0)
	m = max(comp.par.Maxstretch.eval(), 1.0)
	ea = min(max(iw / ih, asp / m), asp * m)
	return min(ih, iw / ea) / lines


def base_rects(comp, W, H):
	"""Celdas con los cortes en su proporción BASE (sin respiración): la elección de variante
	(giro, dos líneas) es estable mientras las paredes se mueven."""
	nodes = comp.fetch('lg_tree', None, search=False)
	lay = comp.op('layout')
	if nodes is None or lay is None:
		return {}
	copy = [dict(nd) for nd in nodes]
	for nd in copy:
		if 'axis' in nd:
			nd['cur'] = nd['target'] = nd['base']
	return lay.module.rects(copy, W, H, comp.par.Minsize.eval() * min(W, H))


def apply(comp, rows, rnd):
	"""Desde layout.write: decide qué celdas son texto, qué frase y qué variante lleva cada una.
	Sin medios conectados, todas las celdas que no son bloque liso; con medios, Text Chance.
	Las frases salen todas antes de repetir (Repeat off: cada frase una sola vez). Change Every
	reparte de nuevo cada N beats, y Change on Hit con cada golpe. Una celda donde la letra quedaría por debajo de Min Text
	Height pasa a bloque."""
	n = comp.fetch('lt_count', 0, search=False)
	if n <= 0:
		return
	p = comp.par
	hasmedia = any(r[4] >= 0 for r in rows)
	tc = p.Textchance.eval()
	cells = []
	for i, r in enumerate(rows):
		if r[7]:
			continue
		u = rnd[i][4] if i < len(rnd) and len(rnd[i]) > 4 else 0.0
		if not hasmedia or u < tc:
			cells.append(i)
	struct = comp.fetch('lg_struct', 0, search=False)
	every = max(int(p.Changeevery.eval()), 0)
	turn = int(comp.fetch('lg_beats', 0.0, search=False) // every) if every and p.Animate.eval() else 0
	# Change on Hit: cada golpe de audio (lg_hits, lo cuenta layout.audio_step) reparte de nuevo
	hits = comp.fetch('lg_hits', 0, search=False) if p.Changeonhit.eval() and p.Audio.eval() else 0
	seed = int(p.Seed.eval()) * 1009 + struct
	rng = random.Random(seed * 613 + n * 7 + turn * 104723 + hits * 7919)
	rng.shuffle(cells)
	bag = []
	while len(bag) < len(cells):
		b = list(range(n))
		rng.shuffle(b)
		bag += b
	if not p.Repeat.eval():
		bag = bag[:n]

	lay = comp.op('layout')
	W, H = lay.module.size(comp)
	base = base_rects(comp, W, H)
	tt = comp.op('table_text')
	info = []
	for s in range(N_TEXT):
		ok = tt.numRows > s + 1 and tt[s + 1, 'ok'] is not None and tt[s + 1, 'ok'].val == '1'
		info.append((float(tt[s + 1, 'aspect']), int(float(tt[s + 1, 'lines']))) if ok else None)
	autorot = p.Autorotate.eval()
	minh = max(p.Mintextheight.eval(), 0.0)
	hidden = comp.fetch('lt_hidden', None, search=False)
	if not hidden or hidden.get('struct') != struct:
		hidden = {'struct': struct}
	pinv, psec = p.Textinvert.eval(), p.Secondprob.eval()

	for k, i in enumerate(cells[:len(bag)]):
		j = bag[k]
		if info[j] is None:                     # aún renderizando: se queda como estaba
			continue
		cur = rows[i][:4]
		ref = base.get(i, cur)
		rot0 = 0 if autorot else rows[i][5]
		# variante: la que da la letra más alta en la celda base (la normal tiene ventaja)
		best, best_h = (j, rot0), letter_height(comp, ref, info[j][0], info[j][1], rot0, W, H) * BIAS
		for s in (j, N_PHR + j):
			if info[s] is None:
				continue
			for r in ((0, 1) if autorot else (rot0,)):
				if (s, r) == (j, rot0):
					continue
				hgt = letter_height(comp, ref, info[s][0], info[s][1], r, W, H)
				if hgt > best_h:
					best, best_h = (s, r), hgt
		slot, rot = best
		# Min Text Height con la celda ACTUAL (con histéresis para que no parpadee)
		lh = letter_height(comp, cur, info[slot][0], info[slot][1], rot, W, H)
		key = str(i)
		if minh > 0:
			if hidden.get(key):
				if lh > minh * HYST:
					hidden[key] = False
			elif lh < minh:
				hidden[key] = True
		if minh > 0 and hidden.get(key):
			rows[i][4] = -1                     # bloque (Block Colors)
			u = rnd[i][3] if i < len(rnd) else 1.0
			rows[i][6] = int(u < psec)
			continue
		rows[i][4] = 100 + slot
		rows[i][5] = int(rot)
		u = rnd[i][1] if i < len(rnd) else 1.0
		rows[i][6] = int(u < pinv)                   # texto invertido: tinta ↔ papel
	comp.store('lt_hidden', hidden)
'''
tsd = make(textDAT, 'typeset', 0, 640)
tsd.par.language = 'python'
tsd.text = TYPESET

ex = make(executeDAT, 'exec_layout', 200, 480)
for n in ('active', 'framestart'):
	setpar(ex, n, True)
ex.text = '''def onStart():
	return

def onCreate():
	return

def onExit():
	return

def onFrameStart(frame):
	op('typeset').module.update(parent())      # antes del layout: lt_count al día
	op('layout').module.tick(parent())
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

pe = make(parameterexecuteDAT, 'param_exec', 400, 480)
setpar(pe, 'op', '..')
setpar(pe, 'pars', 'Randomize Nextlayout')
setpar(pe, 'onpulse', True)
pe.text = '''import random

def onValueChange(par, prev):
	return

def onValuesChanged(changes):
	return

def onPulse(par):
	if par.name == 'Randomize':
		parent().par.Seed = random.randint(0, 9999)   # la firma cambia → exec_layout regenera
	elif par.name == 'Nextlayout':
		op('layout').module.next_structure(parent())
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

tc = make(tableDAT, 'table_cells', 0, 320)
tc.clear()
tc.appendRow(['x0', 'y0', 'x1', 'y1', 'media', 'rot', 'invert', 'solid', 'vis', 'c1', 'c2', 'c3'])
tc.appendRow([0, 0, 1, 1, -1, 0, 0, 0, 1, 0, 0, 0])

dc = make(dattoCHOP, 'datto_cells', 200, 320)
setpar(dc, 'dat', 'table_cells')
setpar(dc, 'output', 'chanpercol')
setpar(dc, 'firstrow', 'names')
setpar(dc, 'firstcolumn', 'values')
ct = make(choptoTOP, 'chopto_cells', 400, 320)
setpar(ct, 'chop', 'datto_cells')
setpar(ct, 'dataformat', 'rgba')
setpar(ct, 'format', 'rgba32float')
nc = make(nullTOP, 'null_cells', 600, 320)
nc.inputConnectors[0].connect(ct)

# Estado legible por expresiones (morph, beats, estructura); lo escribe layout.tick
ts = make(tableDAT, 'table_state', 800, 320)
ts.clear()
for row in (['morph', 1], ['beats', 0], ['struct', 0], ['bpm', 0]):
	ts.appendRow(row)

# Layout anterior (para el morph): se copia de table_cells al cambiar de estructura
tp = make(tableDAT, 'table_prev', 0, 160)
tp.copy(tc)
dp = make(dattoCHOP, 'datto_prev', 200, 160)
setpar(dp, 'dat', 'table_prev')
setpar(dp, 'output', 'chanpercol')
setpar(dp, 'firstrow', 'names')
setpar(dp, 'firstcolumn', 'values')
cp = make(choptoTOP, 'chopto_prev', 400, 160)
setpar(cp, 'chop', 'datto_prev')
setpar(cp, 'dataformat', 'rgba')
setpar(cp, 'format', 'rgba32float')
npv = make(nullTOP, 'null_prev', 600, 160)
npv.inputConnectors[0].connect(cp)

# Texto: un Text TOP por frase (blanco sobre transparente); typeset fija texto, fuente y
# resolución, y mide la caja de la tinta en table_text
tt = make(tableDAT, 'table_text', 0, 800)
tt.clear()
tt.appendRow(['u0', 'v0', 'u1', 'v1', 'aspect', 'ok', 'lines', 'r1'])
for _ in range(N_TEXT):
	tt.appendRow([0, 0, 1, 1, 1, 0, 1, 0])
dt_ = make(dattoCHOP, 'datto_text', 200, 800)
setpar(dt_, 'dat', 'table_text')
setpar(dt_, 'output', 'chanpercol')
setpar(dt_, 'firstrow', 'names')
setpar(dt_, 'firstcolumn', 'values')
ctt = make(choptoTOP, 'chopto_text', 400, 800)
setpar(ctt, 'chop', 'datto_text')
setpar(ctt, 'dataformat', 'rgba')
setpar(ctt, 'format', 'rgba32float')
ntx = make(nullTOP, 'null_text', 600, 800)
ntx.inputConnectors[0].connect(ctt)

slots = []
for j in range(N_TEXT):
	s = make(textTOP, 'text%d' % j, 200 + (j % 4) * 175, -1100 - (j // 4) * 160)
	s.viewer = False
	setpar(s, 'outputresolution', 'custom')
	setpar(s, 'fontautosize', 'nofit')          # tamaño X/Y lo fija typeset (frase comprimida)
	setpar(s, 'keepfontratio', False)
	setpar(s, 'fontsizexunit', 'pixels')
	setpar(s, 'fontsizeyunit', 'pixels')
	setpar(s, 'alignxmode', 'bbox')
	setpar(s, 'alignymode', 'bbox')
	setpar(s, 'alignx', 'center')
	setpar(s, 'aligny', 'center')
	setpar(s, 'wordwrap', False)
	setpar(s, 'linespacing', 0.0)               # interlineado proporcional al tamaño (escala lineal)
	for ch in 'rgb':
		setpar(s, 'fontcolor' + ch, 1.0)
	setpar(s, 'fontalpha', 1.0)
	setpar(s, 'bgalpha', 0.0)
	slots.append(s)

for k in ('lg_sig', 'lg_tree', 'lg_media', 'lg_struct', 'lg_beats', 'lg_breath', 'lg_bar', 'lg_morph',
		  'lt_slots', 'lt_count'):
	comp.unstore(k)          # fuerza regenerar con el código nuevo
print('build1: motor OK')

# ---------------------------------------------------------------------------
# 3. Render
# ---------------------------------------------------------------------------
GRID = '''// glsl_grid: pinta cada celda con su medio, su frase o su bloque.
// Entradas 0-5 = in1..in6, 6 = null_cells (actual), 7 = null_prev (anterior, para el morph),
// 8 = null_text (caja de la tinta por slot), 9-24 = text0..text15 (0-7 una línea, 8-15 dos líneas).
uniform vec4 uText;    // x = padding (fracción del lado corto), y = Max Stretch, z = tinta 0 paleta · 1 custom
uniform vec4 uInk;     // rgb = Text Color
uniform vec4 uPaper;   // rgba = Paper Color
uniform vec4 uLine;    // rgb = color de línea, w = grosor en px
uniform vec4 uBlock;   // color de celda sin medio (rgba)
uniform vec4 uBg;      // fondo (rgba), visible en Fit
uniform vec4 uMode;    // x = 0 cover · 1 stretch · 2 fit · y = morph (1 = solo el actual) · z = Lines on Empty · w = Hide Empty Cells
uniform vec4 uColA;    // rgb = color A (sombras / bloques lisos)
uniform vec4 uColB;    // rgb = color B (luces)
uniform vec4 uTone;    // x = 0 original · 1 duotono · 2 mono, y = umbral, z = suavidad, w = bloques 0 single · 1 negativo · 2 paleta
uniform vec4 uZoom;    // x = cantidad, y = beats, z = ciclos por compás
out vec4 fragColor;
const int MAXC = 32;

// tratamiento de color de una muestra premultiplicada; inv = invertir la celda
vec4 Tone(vec4 s, bool inv)
{
	vec3 rgb = s.a > 0.0 ? s.rgb / s.a : vec3(0.0);
	int mode = int(uTone.x + 0.5);
	if (mode == 0)
	{
		if (inv) rgb = 1.0 - rgb;
	}
	else
	{
		float l = dot(rgb, vec3(0.299, 0.587, 0.114));
		float h = max(uTone.z, 0.001) * 0.5;
		float t = smoothstep(uTone.y - h, uTone.y + h, l);
		if (inv) t = 1.0 - t;
		rgb = (mode == 1) ? mix(uColA.rgb, uColB.rgb, t) : vec3(t);
	}
	return vec4(rgb * s.a, s.a);
}

vec4 Media(int k, vec2 uv)
{
	if (k == 0) return texture(sTD2DInputs[0], uv);
	if (k == 1) return texture(sTD2DInputs[1], uv);
	if (k == 2) return texture(sTD2DInputs[2], uv);
	if (k == 3) return texture(sTD2DInputs[3], uv);
	if (k == 4) return texture(sTD2DInputs[4], uv);
	return texture(sTD2DInputs[5], uv);
}

vec2 MediaRes(int k)
{
	if (k == 0) return uTD2DInfos[0].res.zw;
	if (k == 1) return uTD2DInfos[1].res.zw;
	if (k == 2) return uTD2DInfos[2].res.zw;
	if (k == 3) return uTD2DInfos[3].res.zw;
	if (k == 4) return uTD2DInfos[4].res.zw;
	return uTD2DInfos[5].res.zw;
}

vec4 Premult(vec4 c)
{
	return vec4(c.rgb * c.a, c.a);
}

float TextA(int j, vec2 uv)
{
	if (j == 0)  return texture(sTD2DInputs[9], uv).a;
	if (j == 1)  return texture(sTD2DInputs[10], uv).a;
	if (j == 2)  return texture(sTD2DInputs[11], uv).a;
	if (j == 3)  return texture(sTD2DInputs[12], uv).a;
	if (j == 4)  return texture(sTD2DInputs[13], uv).a;
	if (j == 5)  return texture(sTD2DInputs[14], uv).a;
	if (j == 6)  return texture(sTD2DInputs[15], uv).a;
	if (j == 7)  return texture(sTD2DInputs[16], uv).a;
	if (j == 8)  return texture(sTD2DInputs[17], uv).a;
	if (j == 9)  return texture(sTD2DInputs[18], uv).a;
	if (j == 10) return texture(sTD2DInputs[19], uv).a;
	if (j == 11) return texture(sTD2DInputs[20], uv).a;
	if (j == 12) return texture(sTD2DInputs[21], uv).a;
	if (j == 13) return texture(sTD2DInputs[22], uv).a;
	if (j == 14) return texture(sTD2DInputs[23], uv).a;
	return texture(sTD2DInputs[24], uv).a;
}

// frase j en una celda: q = 0..1 en el espacio del contenido (arriba-izq), qs = tamaño en px
vec4 Phrase(int j, vec2 q, vec2 qs, bool inv)
{
	vec4 box = texelFetch(sTD2DInputs[8], ivec2(j, 0), 0);     // u0 v0 u1 v1 (v hacia arriba)
	vec4 info = texelFetch(sTD2DInputs[8], ivec2(j, 1), 0);    // x = aspecto de la tinta, y = ok
	vec4 ink = vec4(uInk.rgb, 1.0);
	vec4 paper = uPaper;
	if (uText.z < 0.5)                          // paleta: papel A, tinta B (como el duotono)
	{
		ink = vec4(uColB.rgb, 1.0);
		paper = vec4(uColA.rgb, 1.0);
	}
	if (inv)                                    // invertida: tinta ↔ papel (con papel transparente
	{                                           // las letras quedan caladas)
		vec4 t = ink; ink = paper; paper = t;
	}
	vec4 col = Premult(paper);
	if (info.y < 0.5) return col;
	float pad = max(uText.x, 0.0) * min(qs.x, qs.y);
	vec2 inner = max(qs - 2.0 * pad, vec2(1.0));
	vec2 lq = (q * qs - pad) / inner;           // 0..1 dentro de la caja útil
	// Max Stretch: el aspecto de la frase va de su forma natural / M a × M; si la celda pide más,
	// la frase deja de deformarse y sobra papel (M = 1 → conserva la forma). Igual que
	// typeset.letter_height, que decide variante y Min Text Height con este mismo cálculo.
	float ca = inner.x / inner.y;
	float ia = max(info.x, 0.01);
	float M = max(uText.y, 1.0);
	float ea = clamp(ca, ia / M, ia * M);
	if (ea > ca) lq.y = 0.5 + (lq.y - 0.5) * (ea / ca);
	else         lq.x = 0.5 + (lq.x - 0.5) * (ca / ea);
	if (any(lessThan(lq, vec2(0.0))) || any(greaterThan(lq, vec2(1.0)))) return col;
	vec2 uv = vec2(mix(box.x, box.z, lq.x), mix(box.w, box.y, lq.y));
	float a = clamp(TextA(j, uv), 0.0, 1.0);
	return mix(col, Premult(ink), a);
}

int NumCells(int which)
{
	return min(which == 0 ? textureSize(sTD2DInputs[6], 0).x : textureSize(sTD2DInputs[7], 0).x, MAXC);
}

vec4 Cell(int which, int i, int row)
{
	return which == 0 ? texelFetch(sTD2DInputs[6], ivec2(i, row), 0)
	                  : texelFetch(sTD2DInputs[7], ivec2(i, row), 0);
}

// color de un layout completo en este píxel (which: 0 = actual, 1 = anterior)
vec4 Shade(int which, vec2 p, vec2 px, vec2 res)
{
	vec4 col = Premult(uBg);
	int n = NumCells(which);
	for (int i = 0; i < n; i++)
	{
		vec4 r = Cell(which, i, 0);
		if (p.x < r.x || p.x >= r.z || p.y < r.y || p.y >= r.w) continue;

		vec4 m = Cell(which, i, 1);
		vec2 c0 = r.xy * res;
		vec2 cs = max((r.zw - r.xy) * res, vec2(1.0));
		vec2 lp = (px - c0) / cs;                   // 0..1 dentro de la celda (arriba-izq)

		bool rot = m.y > 0.5;
		bool inv = m.z > 0.5;
		bool solid = m.w > 0.5;
		if (uMode.w > 0.5 && m.x < -0.5 && !solid)  // Hide Empty Cells: ni bloque, ni línea, ni fondo (transparente,
		{                                           // como una celda apagada por Coverage)
			col = vec4(0.0);
			break;
		}

		if (m.x < -0.5 || solid)                    // celda sin medio o bloque liso
		{
			// inv en un bloque = 2.º color (Second Color Chance)
			int bm = int(uTone.w + 0.5);
			if (bm == 2)                            // paleta: A o B
				col = vec4(inv ? uColB.rgb : uColA.rgb, 1.0);
			else                                    // Block Color, o su negativo (solo en bm 1)
				col = Premult(vec4((inv && bm == 1) ? 1.0 - uBlock.rgb : uBlock.rgb, uBlock.a));
		}
		else if (m.x > 99.5)                        // frase: entera, estirada a la celda
		{
			vec2 q = rot ? vec2(lp.y, 1.0 - lp.x) : lp;
			col = Phrase(int(m.x - 100.0 + 0.5), q, rot ? cs.yx : cs, inv);
		}
		else
		{
			int k = int(m.x + 0.5);
			vec2 ir = max(MediaRes(k), vec2(1.0));
			// giro 90°: se trabaja en el espacio del contenido (celda con ejes cambiados)
			vec2 q = rot ? vec2(lp.y, 1.0 - lp.x) : lp;
			vec2 qs = rot ? cs.yx : cs;
			float ca = qs.x / qs.y;
			float ia = ir.x / ir.y;
			vec2 uv = q;
			int mode = int(uMode.x + 0.5);
			if (mode == 0)                          // cover: recorta lo que sobra
			{
				if (ia > ca) uv.x = 0.5 + (q.x - 0.5) * (ca / ia);
				else         uv.y = 0.5 + (q.y - 0.5) * (ia / ca);
			}
			else if (mode == 2)                     // fit: cabe entera, bandas = fondo
			{
				if (ia > ca) uv.y = 0.5 + (q.y - 0.5) * (ia / ca);
				else         uv.x = 0.5 + (q.x - 0.5) * (ca / ia);
			}
			// zoom lento, desfasado por celda, sincronizado con los beats (no sale del recorte)
			float ph = uZoom.y / 4.0 * uZoom.z * 6.2831853 + float(i) * 1.7;
			float z = 1.0 + max(uZoom.x, 0.0) * (0.5 + 0.5 * sin(ph));
			uv = 0.5 + (uv - 0.5) / z;
			if (all(greaterThanEqual(uv, vec2(0.0))) && all(lessThanEqual(uv, vec2(1.0))))
				col = Tone(Media(k, vec2(uv.x, 1.0 - uv.y)), inv);
		}

		// Coverage: la celda se funde a TRANSPARENTE según su opacidad (fila 2 de la tabla: vis),
		// para poder componer encima de otra cosa (premultiplicado: basta con multiplicar)
		float vis = clamp(Cell(which, i, 2).x, 0.0, 1.0);
		col *= vis;

		// línea: cada celda pinta media línea en su borde → las compartidas suman el grosor.
		// Lines on Empty (uMode.z): la línea no se apaga con la celda
		vec2 c1 = c0 + cs;
		float d = min(min(px.x - c0.x, c1.x - px.x), min(px.y - c0.y, c1.y - px.y));
		if (d < uLine.w * 0.5)
			col = mix(col, vec4(uLine.rgb, 1.0), uMode.z > 0.5 ? 1.0 : vis);
		break;
	}
	return col;
}

void main()
{
	vec2 res = uTDOutputInfo.res.zw;
	vec2 p = vec2(vUV.s, 1.0 - vUV.t);          // arriba-izquierda, como la tabla
	vec2 px = p * res;
	vec4 col = Shade(0, p, px, res);
	float t = clamp(uMode.y, 0.0, 1.0);
	if (t < 1.0)                                 // morph: el layout anterior se funde fuera
		col = mix(Shade(1, p, px, res), col, smoothstep(0.0, 1.0, t));
	fragColor = TDOutputSwizzle(col);
}
'''

ins = []
for k in range(1, N_IN + 1):
	ins.append(make(inTOP, 'in%d' % k, 0, -k * 160))

gp = make(textDAT, 'glsl_grid_shader', 800, 160)
gp.par.language = 'glsl'
gp.text = GRID
g = make(glslmultiTOP, 'glsl_grid', 800, 0)
for k in range(N_IN):
	g.inputConnectors[k].connect(ins[k])
g.inputConnectors[N_IN].connect(nc)
g.inputConnectors[N_IN + 1].connect(npv)
g.inputConnectors[N_IN + 2].connect(ntx)
for j in range(N_TEXT):
	g.inputConnectors[N_IN + 3 + j].connect(slots[j])
setpar(g, 'pixeldat', 'glsl_grid_shader')
setpar(g, 'outputresolution', 'custom')
setexpr(g, 'resolutionw', "op('layout').module.size(parent())[0]")
setexpr(g, 'resolutionh', "op('layout').module.size(parent())[1]")
setpar(g, 'format', 'rgba8fixed')
P = 'parent().par.'
unis = [('uLine', (P + 'Linecolorr', P + 'Linecolorg', P + 'Linecolorb', P + 'Gap')),
		('uBlock', (P + 'Blockcolorr', P + 'Blockcolorg', P + 'Blockcolorb', P + 'Blockcolora')),
		('uBg', (P + 'Backgroundr', P + 'Backgroundg', P + 'Backgroundb', P + 'Backgrounda')),
		# morph desde table_state: las celdas de un DAT SÍ crean dependencia (storage no)
		# Menús por .eval() (siempre crea dependencia); .menuIndex podía quedarse en caché
		('uMode', ("['cover', 'stretch', 'fit'].index(parent().par.Fill.eval())",
				   "float(op('table_state')['morph', 1])", 'float(' + P + 'Linesonempty)', 'float(' + P + 'Hideempty)')),
		('uColA', (P + 'Colorar', P + 'Colorag', P + 'Colorab', None)),
		('uColB', (P + 'Colorbr', P + 'Colorbg', P + 'Colorbb', None)),
		('uTone', ("['original', 'duotone', 'mono'].index(parent().par.Colormode.eval())",
				   P + 'Threshold', P + 'Softness',
				   "{'single': 0, 'negative': 1, 'palette': 2}.get(parent().par.Blockcolors.eval(),"
				   " 2 if parent().par.Colormode.eval() == 'duotone' else 1)")),
		('uZoom', (P + 'Zoom', "float(op('table_state')['beats', 1])", P + 'Zoomspeed', None)),
		('uText', (P + 'Textpad', P + 'Maxstretch',
				   "0.0 if (parent().par.Inksource.eval() == 'palette' or (parent().par.Inksource.eval() == 'auto'"
				   " and parent().par.Colormode.eval() == 'duotone')) else 1.0", None)),
		('uInk', (P + 'Textcolorr', P + 'Textcolorg', P + 'Textcolorb', None)),
		('uPaper', (P + 'Papercolorr', P + 'Papercolorg', P + 'Papercolorb', P + 'Papercolora'))]
g.seq.vec.numBlocks = len(unis)
for i, (uname, exprs) in enumerate(unis):
	setpar(g, 'vec%dname' % i, uname)
	for cn, e in zip('xyzw', exprs):
		if e is not None:
			setexpr(g, 'vec%dvalue%s' % (i, cn), e)
		else:                                   # sin uso: limpiar expresiones de builds anteriores
			pv = getattr(g.par, 'vec%dvalue%s' % (i, cn), None)
			if pv is not None:
				pv.mode = ParMode.CONSTANT
				pv.val = 0
info = make(infoDAT, 'glsl_grid_info', 950, 160)
setpar(info, 'op', 'glsl_grid')

no = make(nullTOP, 'null_out', 1000, 0)
no.inputConnectors[0].connect(g)
o = make(outTOP, 'out1', 1200, 0)
o.inputConnectors[0].connect(no)
o.par.label = 'Type'
comp.par.opviewer = './out1'

# ---------------------------------------------------------------------------
# 4. Audio y Modulate comunes (1.2)
# ---------------------------------------------------------------------------
AUDIOMOD = '''# audiomod: audio y Modulate comunes de la librería.
# - Audio: 4 bandas (Low / Mid / High / Full) desde la entrada propia del módulo (audio en bruto o niveles) o desde
#   un audioCTRL del proyecto elegido en el panel (sin cable). Gate, Smooth, Trim por banda, golpes en una banda.
# - Modulate: 6 slots (Target, Source, Min / Max, Every, Steps); Source = Audio Low / Mid / High / Full, Beat Pulse,
#   Beat Random, LFO o Ramp. Solo las expresiones de los pars que lleva un slot pasan por val() (route).
# Se inserta en cada módulo con tools/splice_module.py (bloque AUDIOMOD) en un Text DAT 'audiomod'.
# Fuente: builds/_shared/audiomod_module.py. install(comp, cfg) crea / actualiza las páginas Audio y Modulate y la
# red am_* (crece hacia arriba desde cfg['pos']: filtros, niveles a +200, golpes a +350; re-ejecutable, sin destruir páginas: los valores del usuario se conservan). El resto son las funciones
# que leen las expresiones del módulo.
import math
import re
import zlib

VERSION = '1.2'          # 1.1: install(..., {'modulate': False}) = solo la página Audio
                         # 1.2: la búsqueda del audioCTRL no enlaza con los demás módulos y, sin ninguno, va a ~1 por segundo
SLOTS = 6
BANDS = ('low', 'mid', 'high', 'full')
BAND_LABELS = ('Low', 'Mid', 'High', 'Full')
SRC = (['off', 'low', 'mid', 'high', 'full', 'pulse', 'random', 'lfo', 'ramp'],
	   ['Off', 'Audio Low', 'Audio Mid', 'Audio High', 'Audio Full', 'Beat Pulse', 'Beat Random', 'LFO', 'Ramp'])
EV = (['0.25', '0.5', '1', '2', '4', '8', '16', '32'], ['1/4', '1/2', '1', '2', '4', '8', '16', '32'])
# compensación interna en Raw (× Gain): la música tiene menos energía en medios y agudos que en graves.
# Medido con música (p90 del RMS con cortes 200 / 2500 Hz: graves 0,39, medios 0,14, agudos 0,03): con Gain 2 y
# Trim 1 las tres bandas llegan a ~0,6–0,8 en los golpes.
RAW_COMP = [1.0, 2.5, 10.0, 1.0]
HIT_MIN = 0.12            # segundos mínimos entre golpes
RETRY = 1.0               # segundos entre búsquedas del audioCTRL mientras no se encuentra
STATE = {}


def state(comp):
	return STATE.setdefault(comp.path, {})


def pv(comp, name, default=None):
	p = getattr(comp.par, name, None)
	return p.eval() if p is not None else default


def cfg(comp):
	"""{'input': nombre del In CHOP de audio}: Table DAT am_cfg (viaja en el .tox; el storage lo vacía el export)."""
	s = state(comp)
	c = s.get('cfg')
	if c is None:
		c = {'input': 'in2'}
		t = comp.op('am_cfg')
		if t is not None:
			for r in t.rows():
				if len(r) >= 2:
					c[r[0].val] = r[1].val
		s['cfg'] = c
	return c


def targets(comp):
	"""[(key, label, par)] de los destinos de Modulate: el menú de M1 Target; key = par en minúsculas."""
	q = getattr(comp.par, 'M1target', None)
	if q is None:
		return []
	return [(k, l, k.capitalize()) for k, l in zip(q.menuNames, q.menuLabels)]


def _keys(comp):
	s = state(comp)
	k = s.get('keys')
	if k is None:
		t = targets(comp)
		k = ({x[2]: x[0] for x in t}, {x[0]: x[2] for x in t})
		s['keys'] = k
	return k


# ---- reloj ----
def beats(comp):
	n = comp.op('null_beats')
	if n is not None and n.numChans:
		return float(n[0].eval())
	lc = comp.op('libclock')
	return lc.module.beats() if lc is not None else 0.0


def bps(comp):
	u = comp.op('util')
	try:
		return float(u.module.bps(comp))
	except Exception:
		pass
	try:
		return float(op('/local/time').par.tempo.eval()) / 60.0
	except Exception:
		return 2.0


# ---- audioCTRL del proyecto (sin cable) ----
def _is_ctrl(o):
	p = getattr(o.par, 'Module', None)
	return p is not None and str(p.eval()).startswith('audioCTRL')


def _scope(comp):
	"""El COMP de proyecto que contiene al módulo (/project1 o el que sea): ahí se buscan los audioCTRL."""
	r = comp
	while r.parent() is not None and r.parent().parent() is not None:
		r = r.parent()
	return r


def ctrl_list(comp):
	"""audioCTRL del proyecto: primero los hermanos del módulo, después el resto."""
	# el filtro va en key=: mirar el par Module de cada COMP fuera de findChildren deja una dependencia (una línea en la
	# red) con todos los módulos del proyecto; así solo queda con los audioCTRL
	out = comp.parent().findChildren(type=COMP, depth=1, key=_is_ctrl)
	return out + [o for o in _scope(comp).findChildren(type=COMP, key=_is_ctrl) if o not in out]


def ctrl_name(comp, o):
	return o.name if o.parent() == comp.parent() else comp.parent().relativePath(o)


class _Menu:
	def __init__(self, names):
		self.menuNames = names
		self.menuLabels = names


def ctrl_menu(comp):
	"""menuSource del par Audioctrl: se evalúa al abrir el desplegable (lista viva)."""
	try:
		return _Menu([ctrl_name(comp, o) for o in ctrl_list(comp)])
	except Exception:
		return _Menu([])


def ctrl_op(comp):
	"""El audioCTRL elegido (vacío = el primero que se encuentre) o None. Encontrado, no se busca más mientras exista;
	si se pierde, se busca al momento y después cada RETRY s (cada módulo con su ritmo: no todos en el mismo frame)."""
	name = str(pv(comp, 'Audioctrl', '')).strip()
	s = state(comp)
	hit = s.get('ctrl')
	now = absTime.seconds
	if hit is not None and hit[0] == name:
		if hit[1]:
			o = op(hit[1])
			if o is not None and _is_ctrl(o):
				return o
		elif now < hit[2]:
			return None
	o = None
	if name:
		o = comp.parent().op(name)
		if o is not None and not _is_ctrl(o):
			o = None
	if o is None:
		lst = ctrl_list(comp)
		if name:
			lst = [x for x in lst if x.name == name] or []
		o = lst[0] if lst else None
	s['ctrl'] = (name, o.path if o is not None else '', now + RETRY * (1.0 + 0.5 * (zlib.crc32(comp.path.encode()) % 997) / 997.0))
	return o


# ---- niveles (0..1) por banda ----
def _input(comp):
	return comp.op(cfg(comp).get('input', 'in2'))


def mode(comp):
	"""'off', 'ctrl', 'raw' o 'level' (lo que se está usando ahora)."""
	p = comp.par
	if not p.Audio.eval():
		return 'off'
	if p.Audiosource.eval() == 'ctrl':
		return 'ctrl'
	c = _input(comp)
	if c is None or not c.numChans:
		return 'off'
	m = p.Audioinput.eval()
	if m == 'auto':
		m = 'raw' if c.rate > 1000 else 'level'
	return m


def _chan(c, name):
	try:
		ch = c[name]
		return float(ch.eval()) if ch is not None else None
	except Exception:
		return None


def raw_levels(comp):
	"""(low, mid, high, full) antes de Gate, 0..1. Una vez por frame (lo piden 5 expresiones)."""
	s = state(comp)
	f = absTime.frame
	hit = s.get('raw')
	if hit is not None and hit[0] == f:
		return hit[1]
	p = comp.par
	m = mode(comp)
	v = [0.0, 0.0, 0.0, 0.0]
	try:
		if m == 'ctrl':
			o = ctrl_op(comp)
			if o is not None:
				b, l = o.op('bandsOut'), o.op('level_name')
				for k in range(3):
					v[k] = _chan(b, 'band%d' % (k + 1)) or 0.0
				v[3] = _chan(l, 'level') or 0.0
		elif m == 'raw':
			n = comp.op('am_rms')
			if n is not None and n.numChans >= 4:
				g = p.Audiogain.eval()
				v = [float(n[k].eval()) * g * RAW_COMP[k] for k in range(4)]
		elif m == 'level':
			c = _input(comp)
			name = p.Audiochan.eval().strip()
			bands = [_chan(c, 'band%d' % (k + 1)) for k in range(3)]
			full = _chan(c, name) if name else _chan(c, 'level')
			if full is None:
				full = float(c[0].eval())
			v = [b if b is not None else full for b in bands] + [full]
	except Exception:
		v = [0.0, 0.0, 0.0, 0.0]
	if m in ('ctrl', 'raw', 'level'):
		for k, t in enumerate(('Lowtrim', 'Midtrim', 'Hightrim')):
			v[k] *= p[t].eval()
	v = tuple(min(max(x, 0.0), 1.0) for x in v)
	s['raw'] = (f, v)
	return v


def gated(comp, k):
	"""Banda k (0 low … 3 full) tras el Gate. Con Audio Off no lee nada (no crea dependencias)."""
	if not comp.par.Audio.eval():
		return 0.0
	g = comp.par.Audiogate.eval()
	v = raw_levels(comp)[k]
	return 0.0 if v <= g else (v - g) / max(1.0 - g, 1e-4)


def hit_in(comp):
	"""Lo que mira el detector de golpes: la banda Hit Band tras el Gate, menos Hit Level (> 0 = golpe)."""
	if not comp.par.Audio.eval():
		return -1.0
	return gated(comp, BANDS.index(comp.par.Hitband.eval())) - comp.par.Hitlevel.eval()


def band(comp, name):
	"""Nivel final (tras Gate y Smooth) de 'low' / 'mid' / 'high' / 'full'. 0 con Audio Off."""
	if not comp.par.Audio.eval():
		return 0.0
	n = comp.op('am_level')
	return float(n[name].eval()) if n is not None and n.numChans >= 4 else 0.0


def level(comp):
	return band(comp, 'full')


# ---- golpes ----
def on_hit(comp):
	"""Desde am_exec_hit: golpe de audio (mínimo HIT_MIN s entre golpes)."""
	now = absTime.seconds
	s = state(comp)
	if now - s.get('hit_t', -1e9) < HIT_MIN:
		return
	s['hit_t'] = now
	s['hits'] = s.get('hits', 0) + 1
	comp.op('hit').par.const0value = s['hits'] % 65536
	try:
		comp.par.Hits.val = s['hits']
	except Exception:
		pass
	u = comp.op('util')
	f = getattr(u.module, 'on_hit_extra', None) if u is not None else None
	if f is not None:
		f(comp)


def hit_count(comp):
	return int(comp.op('hit')['n'].eval())


def hit_age(comp):
	"""Segundos desde el último golpe (lee absTime: solo llamarla con la opción que la usa activa)."""
	return absTime.seconds - state(comp).get('hit_t', -1e9)


def hits_live(comp):
	"""¿Hay golpes posibles? (Audio On con algo que leer). Si no, lo que va por golpes vuelve a beats."""
	return mode(comp) != 'off'


# ---- Modulate ----
def mod_slot(comp, name):
	"""Primer slot activo cuyo Target es el par (0 = ninguno). Solo lee Target / Source: sin tiempo."""
	key = _keys(comp)[0].get(name)
	if key is None:
		return 0
	p = comp.par
	for i in range(1, SLOTS + 1):
		if p['M%dtarget' % i].eval() == key and p['M%dsrc' % i].eval() != 'off':
			return i
	return 0


def _acts(comp, i):
	"""¿El slot i actúa? (una fuente de audio con Audio Off no: manda el par)."""
	return not (comp.par['M%dsrc' % i].eval() in BANDS and not comp.par.Audio.eval())


def modded(comp, name):
	"""¿Lo lleva un slot ahora? (atenúa el par en su página)."""
	i = mod_slot(comp, name)
	return i > 0 and _acts(comp, i)


def _smooth(x):
	x = min(max(x, 0.0), 1.0)
	return x * x * (3.0 - 2.0 * x)


def _hash01(k, salt, seed):
	h = (int(k) * 374761393 + int(salt) * 668265263 + int(seed) * 2246822519) & 0xFFFFFFFF
	h = ((h ^ (h >> 13)) * 1274126177) & 0xFFFFFFFF
	h ^= h >> 16
	return (h & 0xFFFFFF) / float(0x1000000)


def mod_phase(comp, i):
	"""(nº de ciclo o disparo, fase 0..1). Pulse / Random con Trigger = Audio Hit: el nº de golpe y el tiempo desde
	él en intervalos de Every (sin audio, beats)."""
	p = comp.par
	ev = max(float(p['M%devery' % i].eval()), 0.0625)
	src = p['M%dsrc' % i].eval()
	if src in ('pulse', 'random') and p.Modtrigger.eval() == 'hit' and hits_live(comp):
		since = hit_age(comp) * bps(comp)
		return hit_count(comp), min(max(since / ev, 0.0), 1.0)
	b = beats(comp) / ev
	k = math.floor(b)
	return int(k), b - k


def mod_value(comp, i):
	"""0..1 de la fuente del slot i (antes de Min / Max)."""
	p = comp.par
	src = p['M%dsrc' % i].eval()
	if src in BANDS:
		v = band(comp, src)
	else:
		k, ph = mod_phase(comp, i)
		if src == 'lfo':
			v = 0.5 - 0.5 * math.cos(ph * 2.0 * math.pi)
		elif src == 'ramp':
			v = ph
		elif src == 'pulse':
			v = max(0.0, 1.0 - ph / max(p.Moddecay.eval(), 1e-3)) ** 2
		else:
			seed = pv(comp, 'Seed', 0)
			r1 = _hash01(k, 100 + i, seed)
			g = p.Modglide.eval()
			if g > 0.0:
				r0 = _hash01(k - 1, 100 + i, seed)
				v = r0 + (r1 - r0) * _smooth(ph / g)
			else:
				v = r1
	n = int(p['M%dsteps' % i].eval())
	if n >= 2:
		v = round(v * (n - 1)) / (n - 1)
	return v


def val(comp, name):
	"""El par tal cual, o su Modulate: Min → Max (fuente de audio con Audio Off = el par tal cual), en sus límites."""
	base = comp.par[name]
	i = mod_slot(comp, name)
	if not i or not _acts(comp, i):
		return base.eval()
	# caché por frame: un valor modulado lo piden a menudo varias expresiones (ya depende del tiempo)
	c = state(comp).setdefault('modcache', {})
	f = absTime.frame
	hit = c.get(name)
	if hit is not None and hit[0] == f:
		return hit[1]
	p = comp.par
	lo, hi = p['M%dmin' % i].eval(), p['M%dmax' % i].eval()
	v = lo + (hi - lo) * mod_value(comp, i)
	if base.clampMin:
		v = max(v, base.min)
	if base.clampMax:
		v = min(v, base.max)
	c[name] = (f, v)
	return v


def mod_src(comp, name):
	"""Source del slot que lleva el par ('off' si ninguno actúa)."""
	i = mod_slot(comp, name)
	return comp.par['M%dsrc' % i].eval() if i and _acts(comp, i) else 'off'


def mod_ranges(comp, i=None, reset=False):
	"""Rango de los sliders Min / Max = el de su Target; reset (al cambiar de Target): Min / Max a ese rango."""
	k2p = _keys(comp)[1]
	for j in ((i,) if i else range(1, SLOTS + 1)):
		pn = k2p.get(comp.par['M%dtarget' % j].eval())
		base = getattr(comp.par, pn, None) if pn else None
		if base is None:
			continue
		for suf in ('min', 'max'):
			q = comp.par['M%d%s' % (j, suf)]
			q.normMin, q.normMax = base.normMin, base.normMax
			if reset:
				q.val = base.normMin if suf == 'min' else base.normMax


# route: las expresiones de los pars que lleva un slot leen val(); las demás, el par directo (sin coste)
_RX = {}


def _rx(names):
	key = tuple(names)
	r = _RX.get(key)
	if r is None:
		alt = '(' + '|'.join(re.escape(n) for n in names) + ')'
		e = re.escape
		B = chr(92) + 'b'
		plain = re.compile(e('parent(') + '([0-9]*)' + e(').par.') + alt + B + '(' + e('.eval()') + ')?')
		viaval = re.compile(e('parent(') + '([0-9]*)' + e(").op('audiomod').module.val(parent(") + '[0-9]*' +
							e("), '") + alt + e("')"))
		legacy = re.compile(e("op('util').module.val(parent(), '") + alt + e("')"))
		r = (plain, viaval, legacy)
		_RX[key] = r
	return r


def route(comp):
	"""Reescribe las expresiones del módulo: par modulado → val(); si no, el par directo. Devuelve cuántas van por val."""
	names = [x[2] for x in targets(comp)]
	if not names:
		return 0
	plain, viaval, legacy = _rx(names)
	act = set(n for n in names if mod_slot(comp, n))
	n = 0
	for o in comp.findChildren(depth=None):
		for q in o.pars():
			if q.mode != ParMode.EXPRESSION:
				continue
			e = q.expr
			if '.par.' not in e and '.val(parent(' not in e:
				continue
			e2 = legacy.sub(lambda m: 'parent().par.%s.eval()' % m.group(1), e)
			e2 = viaval.sub(lambda m: 'parent(%s).par.%s.eval()' % (m.group(1), m.group(2)), e2)
			e2 = plain.sub(lambda m: ("parent(%s).op('audiomod').module.val(parent(%s), '%s')" % (m.group(1), m.group(1), m.group(2)))
						   if m.group(2) in act else m.group(0), e2)
			n += e2.count('.val(parent(')
			if e2 != e:
				q.expr = e2
	return n


def on_par(par):
	"""Desde am_param_exec."""
	comp = par.owner
	n = par.name
	if n[:1] == 'M' and n.endswith('target'):
		mod_ranges(comp, int(n[1:-6]), reset=True)
	if n[:1] == 'M' and (n.endswith('target') or n.endswith('src')):
		state(comp).pop('modcache', None)
		route(comp)
	if n in ('Audio', 'Audioctrl', 'Audiosource'):
		state(comp).pop('ctrl', None)


# =====================================================================================================
# install(comp, cfg): páginas Audio y Modulate + red am_* (lo llama el build del módulo)
#   cfg = {'input': 'in2', 'targets': [(key, label, par)...], 'defaults': [key × SLOTS],
#          'audio_extra': [pars del módulo en la página Audio, tras Hit Level], 'pos': (x, y),
#          'legacy_ops': [OPs del bloque de audio anterior], 'legacy_level': [(par viejo, target key, 'add' | 'mul' | 'fade')],
#          'legacy_slots': [{'key', 'src', 'min', 'max', 'every'}] (bloques fijos de Modulate), 'legacy_pars': {par: valor},
#          'legacy_chop': nombre del par OP 'Audio CHOP' de la versión anterior,
#          'modulate': False = solo la página Audio y la red am_* (módulos de solo golpes: targets puede ir vacío)}
# =====================================================================================================
def _warn(msg):
	print('audiomod: AVISO, ' + msg)


def _get(page, name, kind, label):
	"""Crea el par si falta (o si es de otro tipo) y le pone el label; conserva el valor si ya existía."""
	comp = page.owner
	p = getattr(comp.par, name, None)
	if p is not None and p.style != kind:
		try:
			p.destroy()
		except Exception as e:
			_warn('%s: %s' % (name, e))
		p = None
	new = p is None
	if new:
		f = {'Float': page.appendFloat, 'Int': page.appendInt, 'Toggle': page.appendToggle, 'Menu': page.appendMenu,
			 'StrMenu': page.appendStrMenu, 'Str': page.appendStr, 'Pulse': page.appendPulse}[kind]
		p = f(name, label=label)[0]
	p.label = label
	return p, new


def _num(page, name, label, default, lo, hi, clamp=(True, True), kind='Float'):
	p, new = _get(page, name, kind, label)
	p.normMin, p.normMax = lo, hi
	p.clampMin, p.clampMax = clamp
	if clamp[0]:
		p.min = lo
	if clamp[1]:
		p.max = hi
	p.default = default
	if new:
		p.val = default
	return p


def _menu(page, name, label, names, labels, default):
	p, new = _get(page, name, 'Menu', label)
	old = str(p.eval()) if not new else None
	p.menuNames, p.menuLabels = names, labels
	p.default = default
	if new or old not in names:
		p.val = default
	else:
		p.val = old
	return p


def _toggle(page, name, label, default):
	p, new = _get(page, name, 'Toggle', label)
	p.default = default
	if new:
		p.val = default
	return p


def _readonly(page, name, label, kind='Float'):
	p, new = _get(page, name, kind, label)
	p.readOnly = True
	return p


def _page(comp, name):
	for pg in comp.customPages:
		if pg.name == name:
			return pg
	return comp.appendCustomPage(name)


def _make(comp, optype, name, x, y):
	o = comp.op(name)
	if o is not None and o.OPType != optype.__name__:
		o.destroy()
		o = None
	if o is None:
		o = comp.create(optype, name)
	o.nodeX, o.nodeY = x, y
	o.viewer = False                                # con el visor abierto en el editor, cocinaría cada frame
	return o


def _connect(dst, idx, src):
	ic = dst.inputConnectors[idx]
	if ic.connections and ic.connections[0].owner != src:
		ic.disconnect()
	if not ic.connections:
		ic.connect(src)


def _set(o, name, v):
	p = getattr(o.par, name, None)
	if p is None:
		_warn('%s no tiene par %s' % (o.path, name))
		return
	p.val = v


def _expr(o, name, e):
	p = getattr(o.par, name, None)
	if p is None:
		_warn('%s no tiene par %s' % (o.path, name))
		return
	p.expr = e
	p.mode = ParMode.EXPRESSION


def _when(comp, names, e):
	for n in names:
		p = getattr(comp.par, n, None)
		if p is not None:
			p.enableExpr = e


CB = """def onOffToOn(channel, sampleIndex, val, prev):
	op('audiomod').module.on_hit(parent())
	return

def whileOn(channel, sampleIndex, val, prev):
	return

def onOnToOff(channel, sampleIndex, val, prev):
	return

def whileOff(channel, sampleIndex, val, prev):
	return

def onValueChange(channel, sampleIndex, val, prev):
	return
"""

PE = """def onValueChange(par, prev):
	op('audiomod').module.on_par(par)
	return

def onPulse(par):
	return
"""


NO_PAGES = ('Audio', 'Modulate', 'About', 'Tempo', 'Output', 'Presets', 'Looks', 'View')
NO_PARS = ('Bpm', 'Seed', 'Bypass', 'Version')
_RXR = []


def _rx_reads():
	"""Nombres de par leídos en el código Python de un DAT (comp.par.X / p.X / par['X'])."""
	if not _RXR:
		_RXR.append(re.compile("[.]par[.]([A-Z][a-z0-9]*)"))
		_RXR.append(re.compile("par[[]['" + chr(34) + "]([A-Z][a-z0-9]*)['" + chr(34) + "][]]"))
		_RXR.append(re.compile("(?<![A-Za-z0-9_])p[.]([A-Z][a-z0-9]*)[.]eval"))
	return _RXR


def foreign_reads(comp, skip=()):
	"""Pars que lee el Python de otros DATs del módulo (callbacks de Script OPs, motores insertados…): Modulate no los
	alcanza (route solo reescribe expresiones; val solo lo llama el util), así que no se ofrecen como destino."""
	out = set()
	for d in comp.findChildren(type=DAT, depth=None):
		n = d.name
		if n in ('util', 'audiomod', 'libclock') or n in skip or n.startswith(('build', 'diag')) or d.family != 'DAT':
			continue
		try:
			t = d.text
		except Exception:
			continue
		if '.par' not in t and 'p.' not in t:
			continue
		for rx in _rx_reads():
			out.update(rx.findall(t))
	return out


def auto_targets(comp, c):
	"""Todos los Float del módulo (y los Int de c['int_ok']) de sus páginas de contenido, en el orden del panel, con la
	página delante en la etiqueta. Fuera: Audio / Modulate / Tempo / Output…, solo lectura, expresiones, Seed / BPM y
	lo que lee Python fuera del util."""
	no_pages = set(NO_PAGES) | set(c.get('no_pages', ()))
	no_pars = set(NO_PARS) | set(c.get('no_pars', ())) | foreign_reads(comp, tuple(c.get('val_dats', ())))
	ints = set(c.get('int_ok', ()))
	out = []
	for pg in comp.customPages:
		if pg.name in no_pages:
			continue
		for q in pg.pars:
			if q.readOnly or q.name in no_pars or q.mode != ParMode.CONSTANT:
				continue
			if q.style == 'Float' or (q.style == 'Int' and q.name in ints):
				lab = q.label
				if len(q.tuplet) > 1:            # Position X / Y / Z (o 1 / 2 si no es un vector)
					lab += ' ' + ('XYZW' if len(q.tuplet) <= 4 else '1234')[q.vecIndex]
				out.append((q.name.lower(), '%s · %s' % (pg.name, lab), q.name))
	return out


PV_MARK = '# ---- audiomod: pv por val ----'
PV_TXT = chr(10).join([PV_MARK, 'def pv(comp, name, default=None):', chr(9) + 'p = getattr(comp.par, name, None)',
					   chr(9) + 'return default if p is None else val(comp, name)', ''])
_RXD = []


def _rx_dyn():
	if not _RXD:
		e = re.escape
		_RXD.append(re.compile(e('getattr(') + '(?:p|comp[.]par), ([^(),]+?)' + e(').eval()')))
		_RXD.append(re.compile(e('comp.par[') + '([^][,]+?)' + e('].eval()')))
	return _RXD


def util_val(comp, names, dats=()):
	"""En el util (y en los DATs de c['val_dats'], p. ej. callbacks de Script OPs), las lecturas de un par modulable
	(comp.par.X.eval() / p.X.eval() / getattr / comp.par[X], dentro de funciones con comp) pasan por val(): así
	Modulate llega también a lo que se calcula en Python. En el util solo si tiene val; en los otros, por audiomod."""
	n = 0
	for dn in ('util',) + tuple(dats):
		u = comp.op(dn)
		if u is None:
			continue
		if dn == 'util':
			if 'def val(comp, name)' not in u.text:
				continue
			fn = 'val('
		else:
			fn = "op('audiomod').module.val("
		t = u.text
		parts = t.split(chr(10) + 'def ')
		for k in range(1, len(parts)):
			head = parts[k].split(chr(10), 1)[0]
			if '(comp' not in head or head.startswith('val('):
				continue
			body = parts[k]
			for nm in names:
				for pre in ('comp.par.', 'p.'):
					a = pre + nm + '.eval()'
					if a in body:
						c = body.count(a)
						rep_ = fn + "comp, '%s')" % nm
						if pre == 'p.':          # solo el p del par: (?<![A-Za-z0-9_.])
							body = re.sub('(?<![A-Za-z0-9_.])' + re.escape(a), lambda m, r=rep_: r, body)
						else:
							body = body.replace(a, rep_)
						n += c
			# nombres calculados: getattr(p, X).eval() / getattr(comp.par, X).eval() / comp.par[X].eval()
			for rx in _rx_dyn():
				body, c = rx.subn(lambda m: fn + 'comp, %s)' % m.group(1), body)
				n += c
			parts[k] = body
		t2 = (chr(10) + 'def ').join(parts)
		# pv(comp, name, default) de los módulos que leen por nombre (gradientGEN): por val si existe el par
		if dn == 'util' and 'def pv(comp, name' in t2 and PV_MARK not in t2:
			t2 = t2.rstrip() + chr(10) * 3 + PV_TXT
		if t2 != t:
			u.text = t2
	return n


def relink(comp):
	"""Para los builds que se ejecutan después de install y reescriben el util o un DAT de val_dats (o añaden
	expresiones): vuelve a pasar sus lecturas por val() y a enrutar las expresiones."""
	cf = cfg(comp)
	n = 0
	if cf.get('auto') == '1':
		n = util_val(comp, [x[2] for x in targets(comp)], tuple(cf.get('val_dats', '').split()))
	return n, route(comp)


def install(comp, c):
	inp = c.get('input', 'in2')
	MOD = c.get('modulate', True)
	tl = list(c.get('targets', [])) if MOD else []
	if MOD and c.get('auto_targets'):            # la lista elegida primero; después, todos los demás números del panel
		have = set(x[2] for x in tl)
		tl += [x for x in auto_targets(comp, c) if x[2] not in have]
		lab = []                         # con la página delante también en los elegidos (la lista es larga)
		for key, l, pn in tl:
			q = getattr(comp.par, pn, None)
			pgn = q.page.name if q is not None and q.page is not None else ''
			lab.append((key, l if ' · ' in l or not pgn else '%s · %s' % (pgn, l), pn))
		tl = lab
	keys = [x[0] for x in tl]
	k2p = {x[0]: x[2] for x in tl}
	for key, lab, pn in tl:
		assert key == pn.lower(), 'audiomod: la key de %s debe ser %s' % (pn, pn.lower())
	ct = _make(comp, tableDAT, 'am_cfg', c.get('pos', (0, -800))[0] + 700, c.get('pos', (0, -800))[1] + 200)
	ct.clear()
	ct.appendRow(['input', inp])
	ct.appendRow(['auto', '1' if (MOD and c.get('auto_targets')) else '0'])
	ct.appendRow(['val_dats', ' '.join(c.get('val_dats', ()))])
	comp.unstore('am_cfg')
	state(comp).clear()
	P = comp.par

	# ---- 1. lo que hay que convertir, leído antes de tocar menús ----
	ab = getattr(P, 'Audioband', None)
	old_band = 'low' if (ab is not None and ab.eval() == 'kick') else 'full'
	old_src = {}
	for i in range(1, SLOTS + 1):
		q = getattr(P, 'M%dsrc' % i, None)
		if q is not None:
			old_src[i] = q.eval()
	old_chop = None                       # par OP 'Audio CHOP' de los módulos sin entrada de audio (patternGEN, liquid*)
	q = getattr(P, c.get('legacy_chop', ''), None) if c.get('legacy_chop') else None
	if q is not None:
		try:
			old_chop = q.eval()
		except Exception:
			old_chop = None
		q.destroy()
	legacy = []
	for old, key, how in c.get('legacy_level', []):
		q = getattr(P, old, None)
		if q is not None and q.mode == ParMode.CONSTANT and q.eval() and key in k2p:
			legacy.append((old, key, how, q.eval()))

	# ---- 2. página Audio ----
	pg = _page(comp, 'Audio')
	_toggle(pg, 'Audio', 'Enable', False)
	_menu(pg, 'Audiosource', 'Source', ['input', 'ctrl'], ['Input (%s)' % inp, 'audioCTRL (no cable)'], 'input')
	p, new = _get(pg, 'Audioctrl', 'StrMenu', 'audioCTRL (empty = first found)')
	if new:
		p.val = ''
	p.default = ''
	p.menuSource = "me.op('audiomod').module.ctrl_menu(me)"
	_menu(pg, 'Audioinput', 'Input Type', ['auto', 'level', 'raw'], ['Auto', 'Level (0-1)', 'Raw Audio'], 'auto')
	p, new = _get(pg, 'Audiochan', 'Str', 'Channel (empty = all / level)')
	p.default = ''
	_num(pg, 'Lowsplit', 'Low / Mid Split (Hz)', 200.0, 40.0, 1000.0, (True, False))
	_num(pg, 'Highsplit', 'Mid / High Split (Hz)', 2500.0, 500.0, 12000.0, (True, False))
	_num(pg, 'Audiogain', 'Gain (raw)', 2.0, 0.0, 20.0, (True, False))
	_num(pg, 'Lowtrim', 'Low Trim', 1.0, 0.0, 4.0, (True, False))
	_num(pg, 'Midtrim', 'Mid Trim', 1.0, 0.0, 4.0, (True, False))
	_num(pg, 'Hightrim', 'High Trim', 1.0, 0.0, 4.0, (True, False))
	_num(pg, 'Audiogate', 'Gate', 0.02, 0.0, 0.5)
	_num(pg, 'Audiolag', 'Smooth (s)', 0.08, 0.0, 1.0, (True, False))
	hb = _menu(pg, 'Hitband', 'Hit Band', list(BANDS), list(BAND_LABELS), 'low')
	if ab is not None:
		hb.val = old_band
	_num(pg, 'Hitlevel', 'Hit Level', 0.5, 0.0, 1.0)
	for k, b in enumerate(BAND_LABELS):
		_readonly(pg, 'Level' + BANDS[k], 'Level %s' % b)
	_readonly(pg, 'Hits', 'Hits', 'Int')
	for n in ('Audioband', 'Audiolevel'):
		q = getattr(P, n, None)
		if q is not None:
			q.destroy()
	extra = [n for n in c.get('audio_extra', []) if getattr(P, n, None) is not None]
	order = ['Audio', 'Audiosource', 'Audioctrl', 'Audioinput', 'Audiochan', 'Lowsplit', 'Highsplit', 'Audiogain',
			 'Lowtrim', 'Midtrim', 'Hightrim', 'Audiogate', 'Audiolag', 'Hitband', 'Hitlevel'] + extra + [
			'Levellow', 'Levelmid', 'Levelhigh', 'Levelfull', 'Hits']
	try:
		pg.sort(*order)
	except Exception as e:
		_warn('orden de Audio: %s' % e)
	for n in order:
		getattr(P, n).startSection = n in ('Audiosource', 'Lowsplit', 'Lowtrim', 'Hitband', 'Levellow') or bool(
			extra and n == extra[0])
	on = 'me.par.Audio'
	_when(comp, ['Audiosource', 'Lowtrim', 'Midtrim', 'Hightrim', 'Audiogate', 'Audiolag', 'Hitband', 'Hitlevel'], on)
	_when(comp, ['Audioctrl'], on + " and me.par.Audiosource == 'ctrl'")
	_when(comp, ['Audioinput', 'Audiochan'], on + " and me.par.Audiosource == 'input'")
	_when(comp, ['Lowsplit', 'Highsplit', 'Audiogain'], on + " and me.par.Audiosource == 'input' and me.par.Audioinput != 'level'")
	for k, b in enumerate(BANDS):
		q = getattr(P, 'Level' + b)
		q.expr = "me.op('am_level')['%s']" % b
		q.mode = ParMode.EXPRESSION

	# ---- 3. página Modulate ----
	if MOD:
		_modulate_page(comp, c, tl, keys, k2p)
	elif c.get('legacy_level') or c.get('legacy_slots'):
		_warn('modulate False: legacy_level / legacy_slots no se convierten')
	return _install_rest(comp, c, inp, tl, keys, k2p, legacy, old_src, old_band, old_chop, MOD)


def _modulate_page(comp, c, tl, keys, k2p):
	P = comp.par
	pg = _page(comp, 'Modulate')
	defs = list(c.get('defaults', [])) + keys * SLOTS
	order = []
	for i in range(1, SLOTS + 1):
		k = 'M%d' % i
		t = _menu(pg, k + 'target', 'Mod %d Target' % i, keys, [x[1] for x in tl], defs[i - 1])
		t.startSection = i > 1
		_menu(pg, k + 'src', 'Mod %d Source' % i, SRC[0], SRC[1], 'off')
		base = getattr(P, k2p[t.eval()])
		_num(pg, k + 'min', 'Mod %d Min' % i, base.normMin, base.normMin, base.normMax, (False, False))
		_num(pg, k + 'max', 'Mod %d Max' % i, base.normMax, base.normMin, base.normMax, (False, False))
		_menu(pg, k + 'every', 'Mod %d Every (beats)' % i, EV[0], EV[1], '1')
		_num(pg, k + 'steps', 'Mod %d Steps (0 = smooth)' % i, 0, 0, 16, (True, False), kind='Int')
		_when(comp, [k + 'min', k + 'max', k + 'steps'], "me.par.%ssrc != 'off'" % k)
		_when(comp, [k + 'every'], "me.par.%ssrc in ('pulse', 'random', 'lfo', 'ramp')" % k)
		order += [k + s for s in ('target', 'src', 'min', 'max', 'every', 'steps')]
	q = _menu(pg, 'Modtrigger', 'Pulse / Random Trigger', ['beat', 'hit'], ['Beats', 'Audio Hit'], 'beat')
	q.startSection = True
	_num(pg, 'Moddecay', 'Pulse Decay (of interval)', 1.0, 0.05, 1.0)
	_num(pg, 'Modglide', 'Random Glide (of interval)', 0.0, 0.0, 1.0)
	try:
		pg.sort(*(order + ['Modtrigger', 'Moddecay', 'Modglide']))
	except Exception as e:
		_warn('orden de Modulate: %s' % e)


def _install_rest(comp, c, inp, tl, keys, k2p, legacy, old_src, old_band, old_chop, MOD):
	P = comp.par
	# ---- 4. conversiones: Audio Level (1 banda) → la banda que usaba; Level → X viejos → slots libres ----
	for i, v in old_src.items():
		if v == 'level':
			P['M%dsrc' % i].val = old_band
			print('audiomod: Mod %d Audio Level → Audio %s' % (i, old_band.capitalize()))
	# bloques fijos de Modulate de versiones anteriores (particleGEN 2.1, shape3D 1.1, terrain3D): cada uno a un slot
	for d in (c.get('legacy_slots', []) if MOD else []):
		if d.get('src', 'off') == 'off' or d.get('key') not in k2p:
			continue
		free = [i for i in range(1, SLOTS + 1) if P['M%dsrc' % i].eval() == 'off']
		if not free:
			print('audiomod: AVISO, el Modulate de %s no se convierte: no quedan slots libres' % k2p[d['key']])
			continue
		i = free[0]
		src = old_band if d['src'] == 'level' else d['src']
		P['M%dtarget' % i].val = d['key']
		P['M%dsrc' % i].val = src
		P['M%dmin' % i].val = d.get('min', 0.0)
		P['M%dmax' % i].val = d.get('max', 1.0)
		if str(d.get('every')) in EV[0]:
			P['M%devery' % i].val = str(d['every'])
		print('audiomod: Modulate de %s → Mod %d (%s, %g → %g)' % (k2p[d['key']], i, src, d.get('min', 0.0), d.get('max', 1.0)))
	for old, key, how, k in (legacy if MOD else []):
		free = [i for i in range(1, SLOTS + 1) if P['M%dsrc' % i].eval() == 'off']
		pn = k2p[key]
		if any(P['M%dtarget' % i].eval() == key and P['M%dsrc' % i].eval() != 'off' for i in range(1, SLOTS + 1)):
			print('audiomod: AVISO, %s = %g no se convierte: %s ya lo lleva un slot' % (old, k, pn))
		elif not free:
			print('audiomod: AVISO, %s = %g no se convierte: no quedan slots libres' % (old, k))
		else:
			i = free[0]
			b = P[pn].eval()
			P['M%dtarget' % i].val = key
			P['M%dsrc' % i].val = old_band
			if how == 'fade':                       # Level → Opacity: silencio = base × (1 − k), nivel 1 = base
				P['M%dmin' % i].val = b * (1.0 - k)
				P['M%dmax' % i].val = b
			else:
				P['M%dmin' % i].val = b
				P['M%dmax' % i].val = b + k if how == 'add' else b * (1.0 + k)
			print('audiomod: %s %g → Mod %d (%s, Audio %s, %g → %g)' % (old, k, i, pn, old_band.capitalize(), P['M%dmin' % i].eval(), P['M%dmax' % i].eval()))
		q = getattr(P, old, None)
		if q is not None:
			q.destroy()
	for old, key, how in c.get('legacy_level', []):
		q = getattr(P, old, None)
		if q is not None:
			q.destroy()
	if old_chop is not None:              # apuntaba a un audioCTRL (o a algo dentro): Source = audioCTRL con ese nombre
		o, ctrl = old_chop, None
		while o is not None and ctrl is None:
			ctrl = o if (o.isCOMP and _is_ctrl(o)) else None
			o = o.parent()
		if ctrl is not None:
			P.Audiosource.val = 'ctrl'
			P.Audioctrl.val = ctrl_name(comp, ctrl)
			print('audiomod: Audio CHOP (%s) → Source = audioCTRL (%s)' % (old_chop.path, P.Audioctrl.eval()))
		else:
			print('audiomod: AVISO, Audio CHOP (%s): ahora el audio entra por %s (conectar el cable)' % (old_chop.path, inp))
	for n, v in c.get('legacy_pars', {}).items():
		q = getattr(P, n, None)
		if q is not None:
			q.val = v

	# ---- 5. red ----
	for n in c.get('legacy_ops', []):
		o = comp.op(n)
		if o is not None:
			o.destroy()
	x0, y0 = c.get('pos', (0, -800))
	i_in = comp.op(inp)
	if i_in is None:
		i_in = _make(comp, inCHOP, inp, x0, y0)
		i_in.par.label = 'audio'
	sel = _make(comp, selectCHOP, 'am_select', x0 + 175, y0)
	_connect(sel, 0, i_in)
	_expr(sel, 'channames', "parent().par.Audiochan.eval().strip() or '*'")
	mono = _make(comp, mathCHOP, 'am_mono', x0 + 350, y0)
	_connect(mono, 0, sel)
	_set(mono, 'chanop', 'avg')
	flt = []
	for j, (nm, kind, cut, src) in enumerate((('am_low', 'lowpass', 'Lowsplit', mono),
											   ('am_midhp', 'highpass', 'Lowsplit', mono),
											   ('am_high', 'highpass', 'Highsplit', mono))):
		f = _make(comp, audiofilterCHOP, nm, x0 + 525, y0 + 100 - 100 * j)
		_connect(f, 0, src)
		_set(f, 'filter', kind)
		_set(f, 'units', 'frequency')
		_expr(f, 'cutofffrequency', 'parent().par.%s' % cut)
		_set(f, 'rolloff', 24)
		flt.append(f)
	mid = _make(comp, audiofilterCHOP, 'am_mid', x0 + 700, y0)
	_connect(mid, 0, flt[1])
	_set(mid, 'filter', 'lowpass')
	_set(mid, 'units', 'frequency')
	_expr(mid, 'cutofffrequency', 'parent().par.Highsplit')
	_set(mid, 'rolloff', 24)
	mg = _make(comp, mergeCHOP, 'am_merge', x0 + 875, y0)
	for j, src in enumerate((flt[0], mid, flt[2], mono)):
		_connect(mg, j, src)
	_set(mg, 'duplicate', 'unique')
	rms = _make(comp, analyzeCHOP, 'am_rms', x0 + 1050, y0)
	_connect(rms, 0, mg)
	_set(rms, 'function', 'rmspower')
	lv = _make(comp, constantCHOP, 'am_levels', x0, y0 + 200)
	for k, b in enumerate(BANDS):
		_set(lv, 'const%dname' % k, b)
		_expr(lv, 'const%dvalue' % k, "op('audiomod').module.gated(parent(), %d)" % k)
	lg = _make(comp, lagCHOP, 'am_lag', x0 + 175, y0 + 200)
	_connect(lg, 0, lv)
	_set(lg, 'lagunit', 'seconds')
	_expr(lg, 'lag1', 'parent().par.Audiolag')
	_expr(lg, 'lag2', 'parent().par.Audiolag')
	nl = _make(comp, nullCHOP, 'am_level', x0 + 350, y0 + 200)
	_connect(nl, 0, lg)
	hi_ = _make(comp, constantCHOP, 'am_hitin', x0, y0 + 350)
	_set(hi_, 'const0name', 'hit')
	_expr(hi_, 'const0value', "op('audiomod').module.hit_in(parent())")
	hl = _make(comp, logicCHOP, 'am_hitlogic', x0 + 175, y0 + 350)
	_connect(hl, 0, hi_)
	_set(hl, 'convert', 'pos')
	nh = _make(comp, nullCHOP, 'am_hitnull', x0 + 350, y0 + 350)
	_connect(nh, 0, hl)
	_expr(nh, 'cooktype', "'always' if parent().par.Audio else 'selective'")   # el CHOP Execute no tira de su CHOP
	eh = _make(comp, chopexecuteDAT, 'am_exec_hit', x0 + 525, y0 + 350)
	eh.text = CB
	_set(eh, 'chop', 'am_hitnull')
	_set(eh, 'offtoon', True)
	_set(eh, 'valuechange', False)
	ht = _make(comp, constantCHOP, 'hit', x0 + 700, y0 + 350)     # nº de golpes (lo escribe on_hit)
	_set(ht, 'const0name', 'n')
	pe = _make(comp, parameterexecuteDAT, 'am_param_exec', x0 + 525, y0 + 200)
	pe.text = PE
	_set(pe, 'op', '..')
	_set(pe, 'pars', ' '.join(['M%d%s' % (i, s) for i in range(1, SLOTS + 1) for s in ('target', 'src') if MOD] +
						   ['Audio', 'Audioctrl', 'Audiosource']))
	_set(pe, 'valuechange', True)
	_set(pe, 'onpulse', False)

	# ---- 6. los pars que puede llevar Modulate se atenúan cuando un slot los lleva ----
	for key, lab, pn in tl:
		q = P[pn]
		e = _unmod(q.enableExpr or '')
		m = "not me.op('audiomod').module.modded(me, '%s')" % pn
		q.enableExpr = '(%s) and %s' % (e, m) if e else m
	# Modulate justo después de Audio y About al final (el resto de páginas, en su orden)
	names = [x.name for x in comp.customPages if x.name not in ('Modulate', 'About')]
	k = names.index('Audio') + 1 if 'Audio' in names else len(names)
	has_mod = 'Modulate' in [x.name for x in comp.customPages]
	names = names[:k] + (['Modulate'] if has_mod else []) + names[k:] + (['About'] if 'About' in [x.name for x in comp.customPages] else [])
	try:
		comp.sortCustomPages(*names)
	except Exception as e:
		_warn('orden de páginas: %s' % e)
	if MOD:
		mod_ranges(comp)
	nv = util_val(comp, [x[2] for x in tl], tuple(c.get('val_dats', ()))) if (MOD and c.get('auto_targets')) else 0
	n = route(comp)
	pe.cook(force=True)
	if nv:
		print('audiomod: %d lecturas del util por val()' % nv)
	if MOD:
		print('audiomod %s: Audio + Modulate (%d slots, %d destinos), %d expresiones por val' % (VERSION, SLOTS, len(tl), n))
	else:
		print('audiomod %s: solo Audio (sin Modulate)' % VERSION)
	return n


def _unmod(e):
	"""Quita el 'not …modded(me, X)' que añadió una instalación anterior (o el util de decayFX 1.1): el resto es el
	enableExpr propio del par (que se envolvió entre paréntesis)."""
	for mod in ('audiomod', 'util'):
		tag = "not me.op('%s').module.modded(me, '" % mod
		if tag in e:
			e = e[:e.index(tag)].rstrip()
			if e.endswith(' and'):
				e = e[:-4].rstrip()
				if e.startswith('(') and e.endswith(')'):
					e = e[1:-1]
			return e.strip()
	return e
'''
amd = make(textDAT, 'audiomod', 400, 640)
amd.par.language = 'python'
amd.text = AUDIOMOD
amd.viewer = False
am = amd.module
apg = am._page(comp, 'Audio')
# acciones del golpe (las lee el motor): Push = empujón de las paredes, New Targets = respiración nueva
am._num(apg, 'Push', 'Push', 0.5, 0.0, 4.0, (True, False))
am._toggle(apg, 'Hittargets', 'New Targets on Hit', True)
for n_ in ('Push', 'Hittargets'):
	comp.par[n_].enableExpr = 'me.par.Audio'
MOD_T = [x for x in [('amount', 'Amount', 'Amount'), ('coverage', 'Coverage', 'Coverage'), ('glide', 'Glide (s)', 'Glide'), ('elastic', 'Elastic', 'Elastic'), ('gap', 'Line Width (px)', 'Gap'), ('zoom', 'Zoom', 'Zoom')] if hasattr(comp.par, x[2])]
MOD_DEF = [x[0] for x in MOD_T]
OLD_AUDIO = ['audio_select', 'audio_mono', 'audio_lowpass', 'audio_band', 'audio_rms', 'audio_gain', 'null_audio']
LEG = []
if OLD_LC > 0:                                     # Level → Coverage: Min = Coverage, Max = Coverage + k (val recorta a 1)
	c0_ = comp.par.Coverage.eval()
	LEG.append({'key': 'coverage', 'src': 'level', 'min': c0_, 'max': c0_ + OLD_LC})
am.install(comp, {'auto_targets': True, 'input': 'in7', 'targets': MOD_T, 'defaults': MOD_DEF, 'pos': (1000, 480),
				  'audio_extra': ['Push', 'Hittargets'], 'legacy_ops': OLD_AUDIO, 'legacy_chop': 'Audiochop',
				  'legacy_level': [('Levelamount', 'amount', 'add')], 'legacy_slots': LEG,
				  'no_pars': ['Cells', 'Balance', 'Minsize', 'Splitlong', 'Levelamount', 'Levelcoverage'],
				  'val_dats': ['layout']})
for n_ in ('Audiochop', 'Audiolevel'):
	q_ = getattr(comp.par, n_, None)
	if q_ is not None:
		q_.destroy()
ORDER = ['Layout', 'Motion', 'Text', 'Media', 'Color', 'Coverage', 'Audio', 'Modulate', 'Output', 'About']
try:
	comp.sortCustomPages(*[n for n in ORDER if n in [x.name for x in comp.customPages]])
except Exception as e:
	print('build1: AVISO, no pude ordenar páginas:', e)
for k in ('lg_level', 'lg_peak', 'lg_lastpeak', 'lg_armed', 'lg_lasthit', 'lg_hitseen', 'lg_apeak', 'lg_lastapeak'):
	comp.unstore(k)
print('build1: hecho')
