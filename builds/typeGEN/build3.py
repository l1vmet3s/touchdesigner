# typeGEN — build3: destacados (Highlight 1 = *…*, Highlight 2 = **…**) y pastilla (Pill)
# Ejecutar DENTRO del COMP, DESPUÉS de build1 y build2 (orden: build1 → build2 → build3).
#
#   Cada destacado combina lo que se active en su panel: Color, Font (su propio atlas: atlas1 / atlas2), Size,
#   Underline (grosor, distancia, extensión, color) y Outline (Rectangle / Oval: grosor, distancia, esquinas,
#   color), por palabra o por tramo entero. Pill: una pastilla sólida debajo de cada palabra, segmento o bloque
#   (de todo el texto, de los destacados o del resto), con color, Padding, Offset y Roundness.
#   Los adornos son cajas instanciadas (deco_geo: una tira de 64 tramos por caja) con SDF en el pixel shader;
#   en Path la tira se curva sobre el trazo (subrayado, pastilla y contornos siguen la forma y el Travel).
#   Medidas en × tamaño de la letra: escalan con Justify, Spread o el Grid de la fase 4.

comp = me.parent()
VERSION = '0.3.0'

def setpar(o, name, val):
	p = getattr(o.par, name, None)
	if p is None:
		print('build3: AVISO, {} no tiene par {}'.format(o.path, name))
		return None
	try:
		p.val = val
	except Exception as e:
		print('build3: AVISO, {}.{} = {!r}: {}'.format(o.path, name, val, e))
	return p

def setexpr(o, name, expr):
	p = getattr(o.par, name, None)
	if p is None:
		print('build3: AVISO, {} no tiene par {}'.format(o.path, name))
		return
	p.expr = expr
	p.mode = ParMode.EXPRESSION

def make(optype, name, x, y, parent=None):
	base = parent or comp
	o = base.op(name)
	if o is not None and o.OPType != optype.__name__:
		for d in list(o.docked):
			d.dock = None
		o.destroy()
		o = None
	if o is None:
		o = base.create(optype, name)
	o.nodeX, o.nodeY = x, y
	o.viewer = True
	return o

def page(name):
	for x in comp.customPages:
		if x.name == name:
			return x
	return comp.appendCustomPage(name)

def _get(name, create):
	p = getattr(comp.par, name, None)
	if p is not None:
		return p, False
	return create()[0], True

def num(pg, kind, name, label, default, lo, hi, clamp=(True, False)):
	p, new = _get(name, lambda: (pg.appendInt if kind == 'i' else pg.appendFloat)(name, label=label))
	p.label = label
	p.default = default
	p.min = p.normMin = lo
	p.max = p.normMax = hi
	p.clampMin, p.clampMax = clamp
	if new:
		p.val = default
	return p

def menu(pg, name, label, names, labels, default):
	p, new = _get(name, lambda: pg.appendMenu(name, label=label))
	p.label = label
	p.menuNames, p.menuLabels = names, labels
	p.default = default
	if new or str(p.eval()) not in names:
		p.val = default
	return p

def strmenu(pg, name, label, default):
	p, new = _get(name, lambda: pg.appendStrMenu(name, label=label))
	p.label = label
	p.default = default
	if new:
		p.val = default
	return p

def toggle(pg, name, label, default):
	p, new = _get(name, lambda: pg.appendToggle(name, label=label))
	p.label = label
	p.default = default
	if new:
		p.val = default
	return p

def filepar(pg, name, label):
	p, new = _get(name, lambda: pg.appendFile(name, label=label))
	p.label = label
	p.default = ''
	return p

def color(pg, name, label, vals):
	p0 = getattr(comp.par, name + 'r', None)
	new = p0 is None
	if new:
		ps = (pg.appendRGBA if len(vals) == 4 else pg.appendRGB)(name, label=label)
	else:
		ps = list(p0.tuplet)
		ps[0].label = label
	for p, v in zip(ps, vals):
		p.default = v
		if new:
			p.val = v
	return ps[0]

def section(p):
	try:
		p.startSection = True
	except Exception:
		pass

def en(p, expr):
	for sp in (p.tuplet if len(p.tuplet) > 1 else [p]):
		sp.enableExpr = expr

def sort_page(pg, names):
	try:
		pg.sort(*[n for n in names if getattr(comp.par, n, None) is not None or getattr(comp.par, n + 'r', None) is not None])
	except Exception as e:
		print('build3: AVISO, no pude ordenar {}: {}'.format(pg.name, e))

FLU = (0.863, 1.0, 0.18, 1.0)
WHITE = (1.0, 1.0, 1.0, 1.0)

# ---------------------------------------------------------------------------
# 1. Parámetros: Highlight 1 / Highlight 2 / Pill
# ---------------------------------------------------------------------------
HDEF = {1: dict(usecolor=True, color=FLU, usefont=False, usesize=False, underline=False, outline=False, outshape='rect'),
		2: dict(usecolor=False, color=FLU, usefont=False, usesize=False, underline=False, outline=True, outshape='oval')}
for k in (1, 2):
	P = 'H%d' % k
	d = HDEF[k]
	pg = page('Highlight %d' % k)
	p = toggle(pg, P + 'usecolor', 'Color', d['usecolor'])
	p = color(pg, P + 'color', 'Text Color', d['color'])
	en(p, 'me.par.%susecolor' % P)
	p = toggle(pg, P + 'usefont', 'Font', d['usefont'])
	section(p)
	for n, lab in (('font', 'Font Family'), ('typeface', 'Style')):
		p = strmenu(pg, P + n, lab, 'Arial' if n == 'font' else 'Bold')
		en(p, 'me.par.%susefont' % P)
	p = filepar(pg, P + 'fontfile', 'Font File (optional)')
	en(p, 'me.par.%susefont' % P)
	p = toggle(pg, P + 'usesize', 'Size', d['usesize'])
	section(p)
	p = num(pg, 'f', P + 'size', 'Size (× text size)', 1.3, 0.3, 3.0, (True, False))
	en(p, 'me.par.%susesize' % P)
	p = toggle(pg, P + 'underline', 'Underline', d['underline'])
	section(p)
	for n, lab, dv, lo, hi in (('ulwidth', 'Underline Width (× size)', 0.06, 0.01, 0.3),
							   ('uloffset', 'Underline Distance (× size)', 0.12, -0.5, 0.6),
							   ('ulextend', 'Underline Extend (× size)', 0.0, -0.3, 1.0)):
		p = num(pg, 'f', P + n, lab, dv, lo, hi, (False, False) if n != 'ulwidth' else (True, False))
		en(p, 'me.par.%sunderline' % P)
	p = color(pg, P + 'ulcolor', 'Underline Color', WHITE)
	en(p, 'me.par.%sunderline' % P)
	p = toggle(pg, P + 'outline', 'Outline', d['outline'])
	section(p)
	p = menu(pg, P + 'outshape', 'Outline Shape', ['rect', 'oval'], ['Rectangle', 'Oval'], d['outshape'])
	en(p, 'me.par.%soutline' % P)
	for n, lab, dv, lo, hi in (('outwidth', 'Outline Width (× size)', 0.04, 0.005, 0.3),
							   ('outpadx', 'Outline Distance X (× size)', 0.2, -0.3, 1.5),
							   ('outpady', 'Outline Distance Y (× size)', 0.2, -0.3, 1.5),
							   ('outround', 'Outline Corner Roundness', 0.0, 0.0, 1.0)):
		p = num(pg, 'f', P + n, lab, dv, lo, hi, (True, True) if n == 'outround' else ((True, False) if n == 'outwidth' else (False, False)))
		en(p, 'me.par.%soutline' % P + (" and me.par.%soutshape == 'rect'" % P if n == 'outround' else ''))
	p = color(pg, P + 'outcolor', 'Outline Color', WHITE)
	en(p, 'me.par.%soutline' % P)
	p = menu(pg, P + 'scope', 'Underline / Outline Around', ['word', 'span'], ['Each Word', 'Whole Highlight'], 'span')
	en(p, 'me.par.%sunderline or me.par.%soutline' % (P, P))
	sort_page(pg, [P + n for n in ('usecolor', 'color', 'usefont', 'font', 'typeface', 'fontfile', 'usesize', 'size',
								   'underline', 'ulwidth', 'uloffset', 'ulextend', 'ulcolor', 'outline', 'outshape',
								   'outwidth', 'outpadx', 'outpady', 'outround', 'outcolor', 'scope')])

pg = page('Pill')
toggle(pg, 'Pill', 'Pill', False)
p = menu(pg, 'Pillapply', 'Apply To', ['all', 'hl', 'hl1', 'hl2', 'plain'],
		 ['All Text', 'Highlights (1 + 2)', 'Highlight 1', 'Highlight 2', 'Not Highlighted'], 'all')
en(p, 'me.par.Pill')
p = menu(pg, 'Pillunit', 'Unit', ['word', 'segment', 'block'], ['Word', 'Segment (line)', 'Block (everything)'], 'word')
en(p, 'me.par.Pill')
p = color(pg, 'Pillcolor', 'Pill Color', FLU)
en(p, 'me.par.Pill')
for n, lab, dv, lo, hi in (('Pillpadx', 'Padding X (× size)', 0.25, 0.0, 1.5), ('Pillpady', 'Padding Y (× size)', 0.2, 0.0, 1.5),
						   ('Pilloffx', 'Offset X (× size)', 0.0, -1.0, 1.0), ('Pilloffy', 'Offset Y (× size)', 0.0, -1.0, 1.0),
						   ('Pillround', 'Roundness (1 = capsule)', 1.0, 0.0, 1.0)):
	p = num(pg, 'f', n, lab, dv, lo, hi, (True, True) if n == 'Pillround' else (False, False))
	en(p, 'me.par.Pill')
	if n == 'Pilloffx':
		section(p)
sort_page(pg, ['Pill', 'Pillapply', 'Pillunit', 'Pillcolor', 'Pillpadx', 'Pillpady', 'Pilloffx', 'Pilloffy', 'Pillround'])

v = getattr(comp.par, 'Version', None)
if v is not None:
	v.readOnly = False
	v.val = VERSION
	v.readOnly = True
ORDER = ['Text', 'Style', 'Layout', 'Path', 'Highlight 1', 'Highlight 2', 'Pill', 'Grid', 'Time', 'Audio', 'Modulate', 'Output', 'About']
try:
	comp.sortCustomPages(*[n for n in ORDER if n in [x.name for x in comp.customPages]])
except Exception as e:
	print('build3: AVISO, no pude ordenar páginas:', e)
print('build3: parámetros OK')

# ---------------------------------------------------------------------------
# 2. util: estilos de los destacados y adornos (tras la marca: re-ejecutable)
# ---------------------------------------------------------------------------
MARK = chr(10) + '# ---- build3: Highlight / Pill ----' + chr(10)
UTIL3 = MARK + '''DECO = {}                 # comp.path → arrays de adornos (una caja por muestra)
DCHANS = [['dx', 'dy', 'da', 'dm'], ['dl', 'dh', 'dw', 'dr'], ['kr', 'kg', 'kb', 'ka'], ['dk', 'd1', 'd2', 'd3']]
LINE_ID = [0]
FILL, RECT, OVAL = 0.0, 1.0, 2.0


def font_prefix(v):
	return '' if v == 0 else 'H%d' % v


def _font_to(t, comp, P):
	"""Fuente del atlas: la base (Font / Typeface / Fontfile) o la del destacado (H1font / H1typeface…)."""
	nm = (lambda n: n) if not P else (lambda n: P + n.lower())
	ff = str(pv(comp, nm('Fontfile'), '')).strip()
	if t.par.fontfile.eval() != ff:
		t.par.fontfile = ff
	font = str(pv(comp, nm('Font'), 'Arial')).strip() or 'Arial'
	if t.par.font.eval() != font:
		t.par.font = font
	tf = str(pv(comp, nm('Typeface'), 'Regular'))
	names = list(t.par.typeface.menuNames)
	if names and tf not in names:
		tf = 'Regular' if 'Regular' in names else names[0]
	if t.par.typeface.eval() != tf:
		t.par.typeface = tf


def style_var(comp, st):
	return st if st in (1, 2) and pv(comp, 'H%dusefont' % st, False) else 0


def style_size(comp, st):
	if st in (1, 2) and pv(comp, 'H%dusesize' % st, False):
		return float(pv(comp, 'H%dsize' % st, 1.3))
	return 1.0


_style_color_b1 = style_color


def style_color(comp, st):
	if st in (1, 2) and pv(comp, 'H%dusecolor' % st, False):
		P = 'H%dcolor' % st
		return tuple(float(pv(comp, P + c, 1.0)) for c in 'rgba')
	return _style_color_b1(comp, st)


_build_line_b2 = build_line


def build_line(comp, runs, size, track, seg):
	"""+ un id por línea (lid): los adornos agrupan por línea, palabra y estilo."""
	L = _build_line_b2(comp, runs, size, track, seg)
	LINE_ID[0] += 1
	for g in L['g']:
		g['lid'] = LINE_ID[0]
	return L


# ---- adornos ----
def _rgba(comp, P):
	return tuple(float(pv(comp, P + c, 1.0)) for c in 'rgba')


def _groups(out, pred, unit):
	"""Grupos de letras: word / span (seguidas) o segment / block (aunque haya letras sin adorno entre medias)."""
	groups, cur, prev_key, prev_i = [], None, None, -2
	for i, g in enumerate(out):
		if g.get('seg', 0) < 0 or not pred(g):             # el separador de Path no lleva adornos
			continue
		cp, lid = g.get('cp', 0), g.get('lid', 0)
		if unit == 'block':
			key = (cp,)                               # una por copia de Repeat y por celda del Grid
		elif unit == 'segment':
			key = (cp, lid)
		elif unit == 'word':
			key = (cp, lid, g['word'], g['st'])
		else:
			key = (cp, lid, g['st'])
		together = unit in ('block', 'segment') or i == prev_i + 1
		if cur is not None and key == prev_key and together:
			cur.append(g)
		else:
			cur = [g]
			groups.append(cur)
		prev_key, prev_i = key, i
	return groups


def _box(comp, grp):
	"""Caja de un grupo en su marco local: x a lo largo de la línea (o del trazo), y desde la línea base."""
	cap = max(cap_ratio(comp, g['v']) * g['size'] for g in grp)
	size = max(g['size'] for g in grp)
	if grp[0].get('P'):
		x0 = min(g['X'] - g['adv'] / 2.0 for g in grp)
		x1 = max(g['X'] + g['adv'] / 2.0 for g in grp)
		y0 = min(g['Y'] for g in grp)
		return {'P': True, 'x0': x0, 'x1': x1, 'y0': y0, 'y1': y0 + cap, 'size': size}
	g0 = grp[0]
	a = g0.get('A', 0.0)
	c, s = math.cos(a), math.sin(a)
	xs = [(g['X'] - g0['X']) * c + (g['Y'] - g0['Y']) * s for g in grp]
	ys = [-(g['X'] - g0['X']) * s + (g['Y'] - g0['Y']) * c for g in grp]
	return {'P': False, 'ox': g0['X'], 'oy': g0['Y'], 'a': a, 'size': size,
			'x0': min(xs), 'x1': max(x + g['adv'] for x, g in zip(xs, grp)), 'y0': min(ys), 'y1': max(ys) + cap}


def _emit(D, b, cx, cy, hl, hh, w, rnd, col, kind):
	if b['P']:
		X, Y, A = cx, cy, 0.0
	else:
		c, s = math.cos(b['a']), math.sin(b['a'])
		X, Y, A = b['ox'] + cx * c - cy * s, b['oy'] + cx * s + cy * c, b['a']
	D.append((X, Y, A, 0.0, max(hl, 0.0), max(hh, 0.0), w, rnd) + tuple(col) + (kind, 0.0, 0.0, 0.0))


def decorations(comp, out):
	"""Pastillas (debajo), subrayados y contornos → una caja por muestra."""
	D = []
	if pv(comp, 'Pill', False):
		ap = pv(comp, 'Pillapply', 'all')
		pred = {'all': lambda g: True, 'hl': lambda g: g['st'] > 0, 'hl1': lambda g: g['st'] == 1,
				'hl2': lambda g: g['st'] == 2, 'plain': lambda g: g['st'] == 0}[ap]
		col = _rgba(comp, 'Pillcolor')
		for grp in _groups(out, pred, pv(comp, 'Pillunit', 'word')):
			b = _box(comp, grp)
			sz = b['size']
			_emit(D, b, (b['x0'] + b['x1']) / 2.0 + float(pv(comp, 'Pilloffx', 0.0)) * sz,
				  (b['y0'] + b['y1']) / 2.0 + float(pv(comp, 'Pilloffy', 0.0)) * sz,
				  (b['x1'] - b['x0']) / 2.0 + float(pv(comp, 'Pillpadx', 0.25)) * sz,
				  (b['y1'] - b['y0']) / 2.0 + float(pv(comp, 'Pillpady', 0.2)) * sz,
				  0.0, float(pv(comp, 'Pillround', 1.0)), col, FILL)
	for st in (1, 2):
		P = 'H%d' % st
		ul, ol = pv(comp, P + 'underline', False), pv(comp, P + 'outline', False)
		if not (ul or ol):
			continue
		for grp in _groups(out, lambda g, st=st: g['st'] == st, pv(comp, P + 'scope', 'span')):
			b = _box(comp, grp)
			sz = b['size']
			cx, hx = (b['x0'] + b['x1']) / 2.0, (b['x1'] - b['x0']) / 2.0
			if ul:
				w = float(pv(comp, P + 'ulwidth', 0.06)) * sz
				_emit(D, b, cx, b['y0'] - float(pv(comp, P + 'uloffset', 0.12)) * sz - w / 2.0,
					  hx + float(pv(comp, P + 'ulextend', 0.0)) * sz, w / 2.0, 0.0, 0.0, _rgba(comp, P + 'ulcolor'), FILL)
			if ol:
				oval = pv(comp, P + 'outshape', 'rect') == 'oval'
				hl = hx + float(pv(comp, P + 'outpadx', 0.2)) * sz
				hh = (b['y1'] - b['y0']) / 2.0 + float(pv(comp, P + 'outpady', 0.2)) * sz
				if oval:                                      # pasa por las esquinas de la caja, ceñido a lo ancho:
					rx = hl + 0.9 * hh                        # rx = semiancho + 0,9 × semialto; ry lo que haga falta
					hh = hh / math.sqrt(max(1.0 - (hl / rx) ** 2, 1e-4))
					hl = rx
				_emit(D, b, cx, (b['y0'] + b['y1']) / 2.0, hl, hh, float(pv(comp, P + 'outwidth', 0.04)) * sz,
					  float(pv(comp, P + 'outround', 0.0)), _rgba(comp, P + 'outcolor'), OVAL if oval else RECT)
	n = max(len(D), 1)
	a = {ch: np.zeros(n, dtype=np.float32) for blk in DCHANS for ch in blk}
	names = [ch for blk in DCHANS for ch in blk]
	for i, row in enumerate(D):
		for ch, v in zip(names, row):
			a[ch][i] = v
	DECO[comp.path] = a
	return len(D)


def fill_deco(scriptOp):
	"""onCook de deco_chop: una caja por muestra (sin adornos: una invisible)."""
	a = DECO.get(scriptOp.parent().path)
	scriptOp.clear()
	scriptOp.isTimeSlice = False
	scriptOp.numSamples = len(a['dx']) if a is not None else 1
	for blk in DCHANS:
		for ch in blk:
			c = scriptOp.appendChan(ch)
			if a is not None:
				c.copyNumpyArray(a[ch])


_compose_b2 = compose


def compose(comp):
	out = _compose_b2(comp)
	st = comp.op('state')
	vals = {'atlascell1': atlas_info(comp, 1)['cell'], 'atlasbl1': atlas_info(comp, 1)['bl'],
			'atlascell2': atlas_info(comp, 2)['cell'], 'atlasbl2': atlas_info(comp, 2)['bl'],
			'highlights': float(sum(1 for g in out if g['st'] > 0)), 'decos': float(decorations(comp, out))}
	for j in range(st.seq.const.numBlocks):
		n = getattr(st.par, 'const%dname' % j).eval()
		if n in vals:
			p = getattr(st.par, 'const%dvalue' % j)
			if abs(float(p.eval()) - vals[n]) > 1e-4:
				p.val = vals[n]
	dc = comp.op('deco_chop')
	if dc is not None:
		dc.cook(force=True)
	return out
'''
ut = comp.op('util')
txt = ut.text
if MARK in txt:
	txt = txt[:txt.index(MARK)]
ut.text = txt + UTIL3

# ---------------------------------------------------------------------------
# 3. Atlas de los destacados (cada uno con su fuente) y estado
# ---------------------------------------------------------------------------
for k in (1, 2):
	sa = make(tableDAT, 'spec_atlas%d' % k, -575, 450 - 150 * k)
	if sa.numRows == 0 or sa[0, 0].val != 'x':          # un Table DAT nuevo trae una celda vacía
		sa.clear()
		sa.appendRow(['x', 'y', 'text'])
	at = make(textTOP, 'atlas%d' % k, -400, 450 - 150 * k)
	setpar(at, 'text', '')
	setpar(at, 'specdat', sa.name)
	setpar(at, 'outputresolution', 'custom')
	setpar(at, 'resolutionw', 16)
	setpar(at, 'resolutionh', 16)
	setpar(at, 'fontsizexunit', 'pixels')
	setpar(at, 'keepfontratio', True)
	setpar(at, 'fontautosize', 'nofit')
	setpar(at, 'bgalpha', 0)
	setpar(at, 'fontalpha', 1)
	for n in ('fontcolorr', 'fontcolorg', 'fontcolorb'):
		setpar(at, n, 1)
	setpar(at, 'wordwrap', False)
	setpar(at, 'format', 'rgba8fixed')
	for n in ('trackingx', 'trackingy'):
		if getattr(at.par, n, None) is not None:
			setpar(at, n, 0)
	mt = make(textTOP, 'metrics%d' % k, -750, 450 - 150 * k)     # medidas a tamaño fijo (build1: mwidth)
	setpar(mt, 'text', '')
	setpar(mt, 'outputresolution', 'custom')
	setpar(mt, 'resolutionw', 16)
	setpar(mt, 'resolutionh', 16)
	setpar(mt, 'fontsizexunit', 'pixels')
	setpar(mt, 'fontsizex', 200)
	setpar(mt, 'keepfontratio', True)
	for n in ('trackingx', 'trackingy'):
		if getattr(mt.par, n, None) is not None:
			setpar(mt, n, 0)

st = comp.op('state')
NAMES = ['segments', 'glyphs', 'atlascell', 'atlasbl', 'pathlen', 'pathperiod', 'pathoff', 'pathclosed', 'pathsegs',
		 'atlascell1', 'atlasbl1', 'atlascell2', 'atlasbl2', 'highlights', 'decos']
st.seq.const.numBlocks = len(NAMES)
for j, n in enumerate(NAMES):
	if getattr(st.par, 'const%dname' % j).eval() != n:
		setpar(st, 'const%dname' % j, n)

# ---------------------------------------------------------------------------
# 4. Shader de las letras: un atlas por variante (parche sobre el de build2, idempotente)
# ---------------------------------------------------------------------------
vd = comp.op('glyph_vertex')
vt = vd.text
if 'uAtlas1' not in vt:
	reps = [
		('uniform vec4 uAtlas0;    // celda px, línea base en la celda, ancho y alto del atlas',
		 'uniform vec4 uAtlas0;    // celda px, línea base en la celda, ancho y alto del atlas' + chr(10) +
		 'uniform vec4 uAtlas1;    // atlas del destacado 1 (su fuente)' + chr(10) + 'uniform vec4 uAtlas2;    // atlas del destacado 2'),
		('out Vertex {' + chr(10) + chr(9) + 'vec2 uv;' + chr(10) + chr(9) + 'vec4 col;' + chr(10) + '} oVert;',
		 'out Vertex {' + chr(10) + chr(9) + 'vec2 uv;' + chr(10) + chr(9) + 'vec4 col;' + chr(10) + chr(9) + 'flat int var;' + chr(10) + '} oVert;'),
		(chr(9) + 'vec4 at = uAtlas0;',
		 chr(9) + 'int vi = int(a1.w + 0.5);' + chr(10) + chr(9) + 'vec4 at = vi == 1 ? uAtlas1 : (vi == 2 ? uAtlas2 : uAtlas0);'),
		(chr(9) + 'gl_Position = vec4(pos',
		 chr(9) + 'oVert.var = vi;' + chr(10) + chr(9) + 'gl_Position = vec4(pos'),
	]
	for a, b in reps:
		if vt.count(a) != 1:
			print('build3: AVISO, el shader de build2 no tiene', repr(a[:40]), '(¿se corrió build2?)')
		vt = vt.replace(a, b, 1)
	vd.text = vt
comp.op('glyph_pixel').text = '''// glyph_mat: alfa del glifo en el atlas de su variante × color; salida premultiplicada.
uniform sampler2D sAtlas0;
uniform sampler2D sAtlas1;
uniform sampler2D sAtlas2;

in Vertex {
	vec2 uv;
	vec4 col;
	flat int var;
} iVert;

out vec4 oFragColor;

void main()
{
	TDCheckDiscard();
	float g = iVert.var == 1 ? texture(sAtlas1, iVert.uv).a : (iVert.var == 2 ? texture(sAtlas2, iVert.uv).a : texture(sAtlas0, iVert.uv).a);
	float a = g * iVert.col.a;
	if (a <= 0.0005) discard;
	oFragColor = TDOutputSwizzle(vec4(iVert.col.rgb * a, a));
}
'''
gm = comp.op('glyph_mat')
gm.seq.vec.numBlocks = max(gm.seq.vec.numBlocks, 7)
for k, b in ((1, 5), (2, 6)):
	setpar(gm, 'vec%dname' % b, 'uAtlas%d' % k)
	setexpr(gm, 'vec%dvaluex' % b, "op('state')['atlascell%d']" % k)
	setexpr(gm, 'vec%dvaluey' % b, "op('state')['atlasbl%d']" % k)
	setexpr(gm, 'vec%dvaluez' % b, "op('atlas%d').width" % k)
	setexpr(gm, 'vec%dvaluew' % b, "op('atlas%d').height" % k)
gm.seq.sampler.numBlocks = max(gm.seq.sampler.numBlocks, 4)
for k, b in ((1, 2), (2, 3)):
	setpar(gm, 'sampler%dname' % b, 'sAtlas%d' % k)
	setpar(gm, 'sampler%dtop' % b, 'atlas%d' % k)
	setpar(gm, 'sampler%dfilter' % b, 'mipmaplinear')
	for ax_ in 'uvw':
		setpar(gm, 'sampler%dextend%s' % (b, ax_), 'zero')

# ---------------------------------------------------------------------------
# 5. Adornos: cajas instanciadas con SDF (se curvan sobre el trazo en Path)
# ---------------------------------------------------------------------------
lv = comp.op('path_vertex').text
COMMON = lv[lv.index('uniform vec4 uRes;'):lv.index('out Vertex')]        # funciones del trazo (build2)
DVERT = '''// deco_mat: una caja por instancia (pastilla, subrayado, contorno), en una tira de 64 tramos.
// Sin Path: attrib 0 = (centro x, y px, giro, ·). Con Path: (centro a lo largo del trazo, desvío, ·, ·) y la tira se curva.
// attrib 1 = (semilargo, semialto px, grosor del trazo px, redondeo 0–1), 2 = color RGBA, 3 = (tipo 0 relleno / 1 rect / 2 óvalo, ·, ·, ·).
''' + COMMON + '''
out Vertex {
	vec2 p;
	flat vec4 box;
	flat vec4 col;
	flat float kind;
} oVert;

void main()
{
	vec3 P = TDPos();
	vec2 q = P.xy + 0.5;
	vec4 a0 = TDInstanceCustomAttrib0();
	vec4 a1 = TDInstanceCustomAttrib1();
	vec4 a2 = TDInstanceCustomAttrib2();
	vec4 a3 = TDInstanceCustomAttrib3();
	float m = 0.5 * a1.z + 1.5;
	vec2 l = (q * 2.0 - 1.0) * (a1.xy + m);
	vec2 pos;
	float vis = 1.0;
	if (uPathA.x > 0.5) {
		float Pp = max(uPathA.z, 1e-3);
		float sc = mod(a0.x + uPathC.w + uMotion[0].x * Pp, Pp) - uPathC.w;
		if (uPathB.w < 0.5 && (sc < 0.0 || sc > uPathA.y)) vis = 0.0;
		vec4 pt = pathAt(sc + l.x);
		vec2 t = rot2(pathRot()) * pt.zw;
		vec2 n = vec2(-t.y, t.x);
		pos = pathToCanvas(pt.xy) + n * (a0.y + l.y);
	} else {
		pos = a0.xy + rot2(a0.z) * l;
	}
	oVert.p = l;
	oVert.box = a1;
	oVert.col = vec4(a2.rgb, a2.a * vis);
	oVert.kind = a3.x;
	gl_Position = vec4(pos / uRes.xy * 2.0 - 1.0, 0.0, 1.0);
}
'''
DPIX = '''// deco_mat: relleno o contorno por SDF (caja redondeada / elipse) con antialias de 1 px; premultiplicado.
in Vertex {
	vec2 p;
	flat vec4 box;
	flat vec4 col;
	flat float kind;
} iVert;

out vec4 oFragColor;

float sdRoundBox(vec2 p, vec2 b, float r)
{
	vec2 q = abs(p) - b + r;
	return length(max(q, 0.0)) + min(max(q.x, q.y), 0.0) - r;
}

float sdEllipse(vec2 p, vec2 r)
{
	r = max(r, vec2(1e-3));
	float k0 = length(p / r);
	float k1 = length(p / (r * r));
	return k1 < 1e-6 ? -min(r.x, r.y) : k0 * (k0 - 1.0) / k1;
}

void main()
{
	TDCheckDiscard();
	vec2 b = iVert.box.xy;
	float a;
	if (iVert.kind > 1.5) {
		a = clamp(0.5 * iVert.box.z + 0.5 - abs(sdEllipse(iVert.p, b)), 0.0, 1.0);
	} else {
		float d = sdRoundBox(iVert.p, b, clamp(iVert.box.w, 0.0, 1.0) * min(b.x, b.y));
		a = iVert.kind > 0.5 ? clamp(0.5 * iVert.box.z + 0.5 - abs(d), 0.0, 1.0) : clamp(0.5 - d, 0.0, 1.0);
	}
	a *= iVert.col.a;
	if (a <= 0.0005) discard;
	oFragColor = TDOutputSwizzle(vec4(iVert.col.rgb * a, a));
}
'''
dcb = make(textDAT, 'deco_cb', 350, -650)
dcb.par.language = 'python'
dcb.text = '''def onSetupParameters(scriptOp):
	return

def onPulse(par):
	return

def onCook(scriptOp):
	op('util').module.fill_deco(scriptOp)
	return
'''
dc = make(scriptCHOP, 'deco_chop', 350, -800)
setpar(dc, 'callbacks', dcb.name)
for d in list(dc.docked):
	if d != dcb:
		d.destroy()
nd = make(nullCHOP, 'null_deco', 525, -800)
ic = nd.inputConnectors[0]
if ic.connections and ic.connections[0].owner != dc:
	ic.disconnect()
if not ic.connections:
	ic.connect(dc)

dm = make(glslMAT, 'deco_mat', 700, -650)
dv = make(textDAT, 'deco_vertex', 875, -650)
dv.par.language = 'glsl'
dv.text = DVERT
dp = make(textDAT, 'deco_pixel', 1050, -650)
dp.par.language = 'glsl'
dp.text = DPIX
for d in list(dm.docked):
	if d not in (dv, dp):
		d.destroy()
dv.dock = dm
dp.dock = dm
setpar(dm, 'vdat', dv.name)
setpar(dm, 'pdat', dp.name)
# los mismos uniforms del trazo que path_mat (build2): uRes, uPathA / B / C, sPath, uMotion
pm = comp.op('path_mat')
dm.seq.vec.numBlocks = 4
for b in range(4):
	setpar(dm, 'vec%dname' % b, pm.par['vec%dname' % b].eval())
	for cn in 'xyzw':
		src = pm.par['vec%dvalue%s' % (b, cn)]
		if src.mode == ParMode.EXPRESSION:
			setexpr(dm, 'vec%dvalue%s' % (b, cn), src.expr)
		else:
			setpar(dm, 'vec%dvalue%s' % (b, cn), src.eval())
dm.seq.sampler.numBlocks = 1
setpar(dm, 'sampler0name', 'sPath')
setpar(dm, 'sampler0top', 'path_tex')
setpar(dm, 'sampler0filter', 'nearest')
dm.seq.array.numBlocks = 1
setpar(dm, 'array0name', 'uMotion')
setpar(dm, 'array0type', 'vec4')
setpar(dm, 'array0chop', 'null_motion_gl')
setpar(dm, 'array0arraytype', 'uniformarray')
for n, v_ in (('blending', True), ('srcblend', 'one'), ('destblend', 'omsa'), ('srcblenda', 'one'), ('destblenda', 'omsa'),
			  ('depthtest', False), ('depthwriting', False), ('cullface', 'neither')):
	setpar(dm, n, v_)

dg = make(geometryCOMP, 'deco_geo', 700, -800)
for o in list(dg.children):
	if o.name != 'strip':
		o.destroy()
gs = make(gridSOP, 'strip', 0, 0, parent=dg)
setpar(gs, 'orient', 'xy')
setpar(gs, 'sizex', 1)
setpar(gs, 'sizey', 1)
setpar(gs, 'rows', 2)
setpar(gs, 'cols', 65)
setpar(gs, 'surftype', 'quads')
gs.render = True
gs.display = True
setpar(dg, 'material', 'deco_mat')
setpar(dg, 'instancing', True)
setpar(dg, 'instancecountmode', 'oplength')
setpar(dg, 'instanceop', 'null_deco')
for a_ in ('instancetx', 'instancety', 'instancetz', 'instancesx', 'instancesy', 'instancesz'):
	setpar(dg, a_, '')
dg.seq.instance.numBlocks = 4
for k_, chs in enumerate((('dx', 'dy', 'da', 'dm'), ('dl', 'dh', 'dw', 'dr'), ('kr', 'kg', 'kb', 'ka'), ('dk', 'd1', 'd2', 'd3'))):
	setpar(dg, 'instance%dcustomop' % k_, 'null_deco')
	for cn, ch in zip('xyzw', chs):
		setpar(dg, 'instance%dcustom%s' % (k_, cn), ch)
setexpr(dg, 'render', "op('state')['decos'] > 0")
# orden de dibujo (el número más alto, antes): trazo → adornos → letras
setpar(comp.op('path_geo'), 'drawpriority', 2)
setpar(dg, 'drawpriority', 1)
setpar(comp.op('glyph_geo'), 'drawpriority', 0)
setpar(comp.op('render'), 'geometry', 'glyph_geo path_geo deco_geo')

# ---------------------------------------------------------------------------
# 6. Menús de fuente de los destacados (al final, #157) y arranque
# ---------------------------------------------------------------------------
for k in (1, 2):
	comp.par['H%dfont' % k].menuSource = "me.op('atlas%d').par.font" % k
	comp.par['H%dtypeface' % k].menuSource = "me.op('atlas%d').par.typeface" % k
try:
	comp.clearScriptErrors(recurse=True)
except Exception:
	pass
ut.module.init(comp)
print('build3: OK', VERSION)
