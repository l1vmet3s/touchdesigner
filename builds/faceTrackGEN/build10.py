# faceTrackGEN — build10: Grid por celdas (v2.1, fase A: Fill, Shuffle, Coverage)
# Ejecutar DENTRO del COMP (Text DAT build10 → Run Script) después de build9. Idempotente; conserva el panel.
# Orden de reconstrucción: build1 → 2 → 3 → 4 → 5 → 7 → 8 → 9 → 10 → 6 (export).
# (build3 reescribe fmap_vertex y build8 glsl_image_pixel: después de ellos, siempre build10.)
# 2.2: al final vuelve a llamar a audiomod.install (build9) para que la página Grid entre en Modulate;
#   Level → Coverage (2.1) pasa a un slot (Coverage, la banda que usaba, Min = Coverage, Max = Coverage + k).
#
#   El Grid deja de ser "una instancia por cara": grid_util (cada frame) reparte las celdas en
#   table_grid → null_grid (textura, un texel por entrada):
#     r = columna de null_boxes (−1 = vacía)   g = celda (−1 = sin celda)
#     b = visibilidad de la celda (Coverage)   a = 1 si es una copia (Fill)
#   Las entradas 0…n−1 son las caras (en el orden de las columnas de null_boxes); detrás, las copias
#   que llenan las celdas vacías. fmap (una instancia por entrada) y glsl_image leen null_grid.
#   Fill: Off / Repeat (en orden) / Random. Las copias nacen de su cara al subir Layout.
#   Shuffle Every / on Hit: reparte otra vez caras y copias entre las celdas.
#   Coverage: fracción de celdas visibles, en un Order, con fundido (2.2: el audio, por Modulate).
#   Fase B — Frame: marco por celda (frame_render, una instancia por entrada de null_grid) sobre el
#   rectángulo de la celda, Align Inside / Center / Outside, Radius = radio del borde exterior (0 =
#   esquinas vivas; el interior = Radius − Width, como CSS). Aparece con Layout; con Frame on el Outline
#   se desvanece hacia el Grid y la celda ya no se encoge con el grosor del borde.
#   Fase C — Labels in Grid / Overlay in Grid: una etiqueta y un overlay por entrada (copias incluidas)
#   que siguen el morph. La etiqueta va de su Position (página Labels) al Anchor de la celda (9 puntos +
#   Inset X / Y). grid_util.write_labels (exec_grid, tras tick) sustituye a exec_labels; la opacidad de
#   cada etiqueta (Coverage, copias) va en una máscara (labmask_render) que multiplica glsl_labels.
#   ov_vertex: una instancia por entrada; con Keep Image Aspect la imagen cabe en la celda.

comp = me.parent()

def setpar(o, name, val):
	p = getattr(o.par, name, None)
	if p is None:
		print('build10: AVISO, {} no tiene par {}'.format(o.path, name))
		return None
	try:
		p.val = val
	except Exception as e:
		print('build10: AVISO, {}.{} = {!r}: {}'.format(o.path, name, val, e))
	return p

def setexpr(o, name, expr):
	p = getattr(o.par, name, None)
	if p is None:
		print('build10: AVISO, {} no tiene par {}'.format(o.path, name))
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

for need in ('morph_fn', 'shape_core', 'fmap_mat_main', 'glsl_image', 'sort_faces', 'util_tempo'):
	if comp.op(need) is None:
		raise RuntimeError('build10: falta %s, ejecuta antes build1 … build9' % need)

# ---------------------------------------------------------------------------
# 1. Parámetros (página Grid de build4): se crean si faltan y se actualizan si existen
# ---------------------------------------------------------------------------
pg = None
for p_ in comp.customPages:
	if p_.name == 'Grid':
		pg = p_
if pg is None:
	raise RuntimeError('build10: falta la página Grid (build4)')

def get(name):
	return getattr(comp.par, name, None)

def num(name, label, default, lo, hi, clamp=(True, True)):
	p = get(name)
	if p is None:
		p = pg.appendFloat(name, label=label)[0]
		p.val = default
	p.label = label
	p.default = default
	p.normMin, p.normMax = lo, hi
	p.clampMin, p.clampMax = clamp
	if clamp[0]:
		p.min = lo
	if clamp[1]:
		p.max = hi
	return p

def menu(name, label, names, labels, default):
	p = get(name)
	if p is None:
		p = pg.appendMenu(name, label=label)[0]
		p.menuNames, p.menuLabels = names, labels
		p.val = default
	else:
		cur = p.eval()
		p.menuNames, p.menuLabels = names, labels
		if cur not in names:
			p.val = default
	p.label = label
	p.default = default
	return p

def toggle(name, label, default):
	p = get(name)
	if p is None:
		p = pg.appendToggle(name, label=label)[0]
		p.val = default
	p.label = label
	p.default = default
	return p

BEATS = ['off', '0.25', '0.5', '1', '2', '4', '8', '16']
BEATSL = ['Off', '1/4', '1/2', '1', '2', '4', '8', '16']
menu('Gridfill', 'Fill Empty Cells', ['off', 'repeat', 'random'], ['Off', 'Repeat Faces (in order)', 'Repeat Faces (random)'], 'repeat')
menu('Gridshuffleevery', 'Shuffle Cells Every (beats)', BEATS, BEATSL, 'off')
toggle('Gridshuffleonhit', 'Shuffle Cells on Audio Hit', False)
num('Coverage', 'Coverage', 1.0, 0.0, 1.0)
menu('Coverageorder', 'Coverage Order',
	 ['random', 'left', 'right', 'top', 'bottom', 'center', 'edges'],
	 ['Random', 'Left → Right', 'Right → Left', 'Top → Bottom', 'Bottom → Top', 'From Center', 'From Edges'], 'random')
num('Coveragefade', 'Coverage Fade (s)', 0.3, 0.0, 4.0, (True, False))

def rgb(name, label, default):
	if get(name + 'r') is None:
		pg.appendRGB(name, label=label)
		for c_, v in zip('rgb', default):
			get(name + c_).val = v
	for c_, v in zip('rgb', default):
		p = get(name + c_)
		p.default = v
		p.label = label

toggle('Frame', 'Frame', True)
rgb('Framecolor', 'Frame Color', (1.0, 1.0, 1.0))
num('Framewidth', 'Frame Width (px)', 2.0, 0.0, 40.0, (True, False))
num('Frameopacity', 'Frame Opacity', 1.0, 0.0, 1.0)
menu('Framealign', 'Frame Align', ['inside', 'center', 'outside'], ['Inside', 'Center', 'Outside'], 'inside')
num('Frameradius', 'Frame Radius (px)', 0.0, 0.0, 100.0, (True, False))

# fase C: etiquetas (texto y estilo de la página Labels) y overlay (página Overlay) en cada celda
ANCHORS = ['topleft', 'top', 'topright', 'left', 'center', 'right', 'bottomleft', 'bottom', 'bottomright']
toggle('Gridlabels', 'Labels in Grid', True)
menu('Gridlabelanchor', 'Label Anchor', ANCHORS,
	 ['Top Left', 'Top', 'Top Right', 'Left', 'Center', 'Right', 'Bottom Left', 'Bottom', 'Bottom Right'], 'topleft')
num('Gridlabelinsetx', 'Label Inset X (px)', 8.0, 0.0, 100.0, (False, False))
num('Gridlabelinsety', 'Label Inset Y (px)', 8.0, 0.0, 100.0, (False, False))
toggle('Gridoverlay', 'Overlay in Grid', True)

# valores guardados por build4 al rehacer la página (si se reconstruyó desde build4)
pend = comp.fetch('grid_pending', {}, search=False)
for name, (mode, expr, val) in (pend or {}).items():
	p = get(name)
	if p is None:
		continue
	try:
		if mode == ParMode.EXPRESSION:
			p.expr = expr
			p.mode = mode
		elif p.isMenu:
			if str(val) in p.menuNames:
				p.val = str(val)
		else:
			p.val = val
	except Exception as e:
		print('build10: AVISO, restore', name, e)
comp.unstore('grid_pending')

try:
	pg.sort('Columns', 'Rows', 'Gap', 'Slots', 'Gridfill', 'Gridshuffleevery', 'Gridshuffleonhit',
			'Coverage', 'Coverageorder', 'Coveragefade',
			'Frame', 'Framecolor', 'Framewidth', 'Frameopacity', 'Framealign', 'Frameradius',
			'Gridlabels', 'Gridlabelanchor', 'Gridlabelinsetx', 'Gridlabelinsety', 'Gridoverlay')
except Exception as e:
	print('build10: AVISO, no pude ordenar la página Grid:', e)
for n_ in ('Framecolorr', 'Framecolorg', 'Framecolorb', 'Framewidth', 'Frameopacity', 'Framealign', 'Frameradius'):
	get(n_).enableExpr = 'me.par.Frame'
for n_ in ('Gridlabelanchor', 'Gridlabelinsetx', 'Gridlabelinsety'):
	get(n_).enableExpr = "me.par.Gridlabels and me.par.Labels != 'off'"
comp.par.Gridlabels.enableExpr = "me.par.Labels != 'off'"
comp.par.Gridoverlay.enableExpr = 'me.par.Overlay'
print('build10: parámetros OK')

# ---------------------------------------------------------------------------
# 2. Reparto de celdas (Python, cada frame; la tabla solo se reescribe si cambia)
# ---------------------------------------------------------------------------
UTIL = '''# grid_util: reparto del Grid por celdas (build10). Lo llama exec_grid al inicio de cada frame.
#   table_grid: una fila por entrada (col, cell, vis, copy). Entradas 0…n−1 = las caras (columnas de
#   null_boxes, ya ordenadas por sort_faces); detrás, las copias que llenan las celdas vacías (Fill).
#   Slot (FaceTrackExt) → celda con la permutación del Shuffle; Coverage = celdas visibles con fundido.
#   write_labels (fase C): las etiquetas por entrada (sustituye a labels_util.write / exec_labels).
import math
import random

_ST = {}                                     # estado por COMP (ruta): sobrevive entre frames


def _h(a, b):
	"""Hash entero (PCG) de dos enteros → 0 … 2^32 − 1."""
	x = (a * 747796405 + b * 2891336453 + 1442695040) & 0xFFFFFFFF
	w = (((x >> ((x >> 28) + 4)) ^ x) * 277803737) & 0xFFFFFFFF
	return ((w >> 22) ^ w) & 0xFFFFFFFF


def _state(comp):
	st = _ST.get(comp.path)
	if st is None:
		st = {'frame': absTime.frame, 'k': None, 'vis': {}, 'permkey': None, 'perm': None,
			  'rankkey': None, 'rank': None, 'rows': None}
		_ST[comp.path] = st
	return st


def faces(comp):
	"""(columna, id, slot, válida) de cada fila de sort_faces (columna = la de null_boxes)."""
	sf = comp.op('sort_faces')
	out = []
	if sf is None or sf.numRows < 2:
		return out
	ci = {sf[0, c].val: c for c in range(sf.numCols)}
	for r in range(1, sf.numRows):
		row = sf.row(r)
		try:
			w = float(row[ci['w']].val)
			h = float(row[ci['h']].val)
			fid = int(float(row[ci['id']].val))
			slot = int(float(row[ci['slot']].val))
		except Exception:
			w, h, fid, slot = 0.0, 0.0, -1, -1
		out.append((r - 1, fid, slot, w > 0.0 and h > 0.0))
	return out


def shuffle_turn(comp):
	try:
		return int(comp.op('util_tempo').module.turn(comp, 'Gridshuffleevery', 'Gridshuffleonhit'))
	except Exception:
		return 0


def _perm(st, n, s):
	"""Permutación slot → celda (identidad sin Shuffle). Cambia con cada turno del Shuffle."""
	if st['permkey'] != (n, s):
		p = list(range(n))
		if s:
			random.Random(s * 7919 + 13).shuffle(p)
		st['perm'], st['permkey'] = p, (n, s)
	return st['perm']


def _rank(st, cols, rows, order, s):
	"""Orden de aparición de las celdas para Coverage (índice 0 = la primera que se ve)."""
	key = (cols, rows, order, s if order == 'random' else 0)
	if st['rankkey'] != key:
		n = cols * rows
		keys = []
		for c in range(n):
			x = (c % cols + 0.5) / cols
			y = (c // cols + 0.5) / rows
			d = (x - 0.5) ** 2 + (y - 0.5) ** 2
			tie = _h(c, 7 + s) / 4294967296.0 * 1e-3
			k = {'random': _h(c, 1000 + s) / 4294967296.0, 'left': x, 'right': -x, 'top': y,
				 'bottom': -y, 'center': d, 'edges': -d}.get(order, x)
			keys.append((k + tie, c))
		rank = [0] * n
		for i, (_, c) in enumerate(sorted(keys)):
			rank[c] = i
		st['rank'], st['rankkey'] = rank, key
	return st['rank']


def coverage(comp):
	# con un slot de Modulate sobre Coverage, audiomod.install cambia esta lectura por val()
	return min(max(comp.par.Coverage.eval(), 0.0), 1.0)


def tick(comp):
	p = comp.par
	st = _state(comp)
	cols = max(int(p.Columns.eval()), 1)
	rows = max(int(p.Rows.eval()), 1)
	n = cols * rows
	s = shuffle_turn(comp)
	perm = _perm(st, n, s)

	# Coverage: k celdas visibles (con histéresis: no parpadea si Coverage × celdas cae en medio)
	x = coverage(comp) * n
	if st['k'] is None or abs(x - st['k']) > 0.6:
		st['k'] = int(round(x))
	k = min(max(st['k'], 0), n)
	f = absTime.frame
	dt = min(max((f - st['frame']) / max(project.cookRate, 1.0), 0.0), 0.5)
	st['frame'] = f
	sf = comp.op('sort_faces')
	key = (sf.text if sf is not None else '', cols, rows, s, k, p.Coverageorder.eval(), p.Gridfill.eval(),
		   p.Layout.eval() > 0.0)
	if key == st.get('key') and not st.get('fading'):
		return                                   # nada ha cambiado: ni recalcular ni escribir
	st['key'] = key
	rank = _rank(st, cols, rows, p.Coverageorder.eval(), s)
	fade = p.Coveragefade.eval()
	step = dt / fade if fade > 1e-4 else 1.0
	vis = st['vis']
	for c in list(vis):
		if c >= n:
			del vis[c]
	fading = False
	for c in range(n):
		tgt = 1.0 if rank[c] < k else 0.0
		v = vis.get(c)
		if v is None:
			vis[c] = tgt                         # celdas nuevas nacen ya en su estado
		elif v < tgt:
			vis[c] = min(tgt, v + step)
		elif v > tgt:
			vis[c] = max(tgt, v - step)
		if vis[c] != tgt:
			fading = True
	st['fading'] = fading

	fl = faces(comp)
	ent = []
	for col, fid, slot, ok in fl:
		cell = perm[slot] if ok and 0 <= slot < n else -1
		ent.append((col, cell, vis[cell] if cell >= 0 else 1.0, 0))
	mode = p.Gridfill.eval()
	if mode != 'off' and p.Layout.eval() > 0.0:        # en la posición real las copias no se ven
		src = sorted((slot, col) for col, fid, slot, ok in fl if ok and 0 <= slot < n)
		if src:
			used = {sl for sl, _ in src}
			j = 0
			for sl in range(n):
				if sl in used:
					continue
				if mode == 'random':
					col = src[_h(sl, 101 + s) % len(src)][1]
				else:
					col = src[j % len(src)][1]
				j += 1
				cell = perm[sl]
				ent.append((col, cell, vis[cell], 1))
	if not ent:
		ent = [(-1, -1, 0.0, 0)]
	out = [[str(a), str(b), '%.4f' % v, str(cp)] for a, b, v, cp in ent]
	old = st['rows']
	if out == old:
		return
	st['rows'] = out
	t = comp.op('table_grid')
	if t.numRows != len(out) + 1 or t.numCols != 4 or old is None or len(old) != len(out):
		t.setSize(len(out) + 1, 4)
		t.replaceRow(0, ['col', 'cell', 'vis', 'copy'])
		old = [None] * len(out)
	for r, row in enumerate(out):
		if row != old[r]:                        # solo las filas que cambian (fundidos de Coverage)
			t.replaceRow(r + 1, row)


# ---- etiquetas (fase C) ----
# Anchor de la etiqueta en la celda: (x, y) en −1 / 0 / 1, y hacia arriba (origen abajo-izquierda)
ANCH = {'topleft': (-1, 1), 'top': (0, 1), 'topright': (1, 1), 'left': (-1, 0), 'center': (0, 0),
		'right': (1, 0), 'bottomleft': (-1, -1), 'bottom': (0, -1), 'bottomright': (1, -1)}


def _smooth(x):
	x = min(max(x, 0.0), 1.0)
	return x * x * (3.0 - 2.0 * x)


_TS = {}                                     # tamaño de texto por (fuente, texto)


def _write(comp, st, name, head, data):
	"""La tabla entera de una vez (fila a fila costaba ~8 ms con 256 etiquetas), solo si cambia."""
	txt = '\\t'.join(head) + '\\n' + ''.join('\\t'.join(r) + '\\n' for r in data)
	if st.get('t_' + name) != txt:
		st['t_' + name] = txt
		comp.op(name).text = txt


def write_labels(comp):
	"""Una etiqueta por entrada de table_grid (cara o copia) en la caja de su morph (como MorphBox):
	va de su Position (página Labels) al Anchor de su celda con Layout. Sin Labels in Grid, solo las
	caras en su sitio (como build7; glsl_image las apaga hacia el Grid). Escribe labels_spec (x, y,
	text), pills_spec (x, y, w, h) y labmask_spec (rectángulo + alpha de cada etiqueta)."""
	p = comp.par
	lu = comp.op('labels_util').module
	st = _state(comp)
	mode = p.Labels.eval()
	sf = comp.op('sort_faces')
	ent = st['rows'] or []
	if mode == 'off' or sf is None or sf.numRows < 2:
		ent = []
	else:
		lu.sync_font(comp)
	lt = comp.op('labels_txt')
	W, H = float(comp.op('in1').width), float(comp.op('in1').height)
	tm = comp.op('util_tempo')
	aug = tm.module.face_scale(comp) if tm is not None else (p.Augamount.eval() if p.Augment.eval() else 1.0)
	grid = bool(p.Gridlabels.eval())
	ph = lu.phrases(comp) if mode in ('text', 'idtext') else None
	font = (lt.par.font.eval(), lt.par.typeface.eval(), lt.par.fontfile.eval(), lt.par.fontsizex.eval())
	# nada ha cambiado (caras, reparto, panel, tempo): ni recalcular ni escribir. En el Grid del todo la
	# etiqueta no depende de dónde esté la cara: basta con sus ids y si son válidas.
	if not ent:
		fk = ''
	elif grid and p.Layout.eval() >= 1.0 and mode != 'conf':
		fk = tuple((a_.val, float(b_.val) > 0.0 and float(c_.val) > 0.0)
				   for a_, b_, c_ in zip(sf.col('id')[1:], sf.col('w')[1:], sf.col('h')[1:]))
	else:
		fk = sf.text
	key = (id(ent), fk, W, H, aug, grid, mode, tuple(ph or ()), lu.turn(comp), font,
		   p.Layout.eval(), p.Columns.eval(), p.Rows.eval(), p.Gap.eval(), p.Padding.eval(), p.Square.eval(),
		   p.Labelpos.eval(), p.Labeloffset.eval(), p.Labelshiftx.eval(), p.Labelshifty.eval(), p.Labelbg.eval(),
		   p.Labelpadx.eval(), p.Labelpady.eval(), p.Gridlabelanchor.eval(), p.Gridlabelinsetx.eval(),
		   p.Gridlabelinsety.eval(), p.Borders.eval(), p.Borderstyle.eval(), p.Borderwidth.eval(), p.Frame.eval())
	if key == st.get('labkey'):
		return
	st['labkey'] = key
	rows, pills, mask = [], [], []
	if ent:
		pad, sq = max(p.Padding.eval(), 0.0), p.Square.eval()
		pos, off = p.Labelpos.eval(), p.Labeloffset.eval()
		sx, sy = p.Labelshiftx.eval(), p.Labelshifty.eval()
		bx, by = (p.Labelpadx.eval(), p.Labelpady.eval()) if p.Labelbg.eval() else (0.0, 0.0)
		tt = key[8]
		t = _smooth(p.Layout.eval()) if grid else 0.0
		cols, rws = max(int(p.Columns.eval()), 1), max(int(p.Rows.eval()), 1)
		gap = min(max(p.Gap.eval(), 0.0), 0.45)
		shrink = p.Borderwidth.eval() if (p.Borders.eval() and p.Borderstyle.eval() == 'outline' and not p.Frame.eval()) else 0.0
		cw, chh = W / cols, H / rws
		ax, ay = ANCH.get(p.Gridlabelanchor.eval(), (-1, 1))
		ix, iy = p.Gridlabelinsetx.eval(), p.Gridlabelinsety.eval()
		# celda (igual para todas): semitamaño antes de ajustar a píxeles
		gx0 = max(cw * 0.5 * (1.0 - 2.0 * gap) - shrink, 1.0)
		gy0 = max(chh * 0.5 * (1.0 - 2.0 * gap) - shrink, 1.0)
		if sq:
			gx0 = gy0 = min(gx0, gy0)
		# columnas de sort_faces de una vez; cada cara (y su texto) se calcula una sola vez
		cv = {}
		for c_ in range(sf.numCols):
			cv[sf[0, c_].val] = [v.val for v in sf.col(c_)[1:]]
		if len(_TS) > 4000:
			_TS.clear()
		face = {}
		for e in ent:
			col, cell, vis, cp = int(e[0]), int(e[1]), float(e[2]), int(e[3])
			if col < 0 or (cp and not grid):
				continue
			f = face.get(col)
			if f is None:
				try:
					w, h = float(cv['w'][col]), float(cv['h'][col])
					fid = int(float(cv['id'][col]))
					cx, cy = float(cv['xc'][col]) * W, float(cv['yc'][col]) * H
				except Exception:
					w = h = 0.0
				if w <= 0.0 or h <= 0.0:
					face[col] = f = False
				else:
					hx, hy = w * W * 0.5 * (1.0 + pad), h * H * 0.5 * (1.0 + pad)
					if sq:
						hx = hy = max(hx, hy)
					if mode == 'id':
						txt = '%03d' % fid
					elif mode == 'conf':
						txt = '%.2f' % float(cv['conf'][col])
					elif mode == 'text':
						txt = ph[(fid + tt) % len(ph)]
					else:
						txt = '%03d  %s' % (fid, ph[(fid + tt) % len(ph)])
					sz = _TS.get((font, txt))
					if sz is None:
						sz = _TS[(font, txt)] = lt.evalTextSize(txt)
					face[col] = f = (cx, cy, hx, hy, txt, sz[0], sz[1])
			if not f:
				continue
			cx, cy, gx, gy, txt, tw, th = f              # sin celda: vuelve a la caja sin Augment
			ex, ey = cx, cy
			hx, hy = gx * aug, gy * aug
			a = 1.0
			if t > 0.0:
				if 0 <= cell < cols * rws:
					ex, ey = (cell % cols + 0.5) * cw, (cell // cols + 0.5) * chh
					lx, ly = math.floor(ex - gx0 + 0.5), math.floor(ey - gy0 + 0.5)
					rx, ry = math.floor(ex + gx0 + 0.5), math.floor(ey + gy0 + 0.5)
					ex, ey, gx, gy = (lx + rx) * 0.5, (ly + ry) * 0.5, max((rx - lx) * 0.5, 1.0), max((ry - ly) * 0.5, 1.0)
					a = t * vis if cp else 1.0 - t + t * vis
				else:
					a = 1.0 - t
				cx, cy = cx + (ex - cx) * t, cy + (ey - cy) * t
				hx, hy = hx + (gx - hx) * t, hy + (gy - hy) * t
			if a < 0.002:
				continue
			cyb = H - cy                                     # origen abajo-izquierda
			# caja visual del texto = [y − 0,2·th, y + 0,8·th] (deja sitio a los descendentes)
			if pos == 'above':
				x0, y0 = cx - tw * 0.5, cyb + hy + off + by + 0.2 * th
			elif pos == 'below':
				x0, y0 = cx - tw * 0.5, cyb - hy - off - by - 0.8 * th
			elif pos == 'right':
				x0, y0 = cx + hx + off + bx, cyb - 0.3 * th
			else:
				x0, y0 = cx - tw * 0.5, cyb - 0.3 * th
			x, y = x0 + sx, y0 + sy
			if t > 0.0:
				x1 = cx - hx + ix + bx if ax < 0 else (cx + hx - ix - bx - tw if ax > 0 else cx - tw * 0.5)
				y1 = cyb + hy - iy - by - 0.8 * th if ay > 0 else (cyb - hy + iy + by + 0.2 * th if ay < 0 else cyb - 0.3 * th)
				x, y = x + (x1 - x) * t, y + (y1 - y) * t
			px_, py_, pw_, phh = x - bx, y - 0.2 * th - by, tw + 2 * bx, th + 2 * by
			rows.append(('%.1f' % x, '%.1f' % y, txt))
			pills.append(('%.1f' % px_, '%.1f' % py_, '%.1f' % pw_, '%.1f' % phh))
			mask.append(('%.1f' % (px_ - 3), '%.1f' % (py_ - 3), '%.1f' % (pw_ + 6), '%.1f' % (phh + 6), '%.3f' % a, '0', '0', '0'))
	_write(comp, st, 'labels_spec', ('x', 'y', 'text'), rows)
	_write(comp, st, 'pills_spec', ('x', 'y', 'w', 'h'), pills or [('0', '0', '0', '0')])
	_write(comp, st, 'labmask_spec', ('x', 'y', 'w', 'h', 'a', 's1', 's2', 's3'), mask or [('0',) * 8])
'''
gu = make(textDAT, 'grid_util', 1200, 1650)
gu.par.language = 'python'
gu.text = UTIL

tg = make(tableDAT, 'table_grid', 1375, 1650)
if tg.numRows < 2 or tg[0, 0].val != 'col':
	tg.clear()
	tg.appendRow(['col', 'cell', 'vis', 'copy'])
	tg.appendRow([-1, -1, 0, 0])
dg = make(dattoCHOP, 'datto_grid', 1550, 1650)
setpar(dg, 'dat', 'table_grid')
setpar(dg, 'output', 'chanpercol')
setpar(dg, 'firstrow', 'names')
setpar(dg, 'firstcolumn', 'values')
cg = make(choptoTOP, 'chopto_grid', 1725, 1650)
setpar(cg, 'chop', 'datto_grid')
setpar(cg, 'dataformat', 'rgba')
setpar(cg, 'format', 'rgba32float')
ng = make(nullTOP, 'null_grid', 1900, 1650)
ng.inputConnectors[0].connect(cg)

eg = make(executeDAT, 'exec_grid', 1200, 1800)
eg.text = '''def onFrameStart(frame):
	c = parent()
	m = op('grid_util').module
	m.tick(c)
	if c.par.Labels.eval() != 'off' or op('labels_spec').numRows > 1:
		m.write_labels(c)                    # después del reparto: mismas entradas este frame
	return

def onStart():
	return

def onCreate():
	return

def onExit():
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
setpar(eg, 'framestart', True)
setpar(eg, 'active', True)

# ---------------------------------------------------------------------------
# 3. Shaders: el mapa (una instancia por entrada) y la imagen leen null_grid
# ---------------------------------------------------------------------------
# fase B: la celda en píxeles enteros (bordes nítidos; marco e imagen comparten borde). Ya está en
# build3; aquí se aplica a los COMP construidos antes.
SNAP = '''		vec2 lo = floor(cb - hb + 0.5), hi = floor(cb + hb + 0.5);   // celda en píxeles enteros: bordes nítidos
		cb = (lo + hi) * 0.5;
		hb = max((hi - lo) * 0.5, vec2(1.0));
'''
mf = comp.op('morph_fn')
if 'floor(cb - hb + 0.5)' not in mf.text:
	key = '\t\tfloat asp = hb.x / hb.y;\n'
	if key in mf.text:
		mf.text = mf.text.replace(key, SNAP + key, 1)
	else:
		print('build10: AVISO, no encuentro dónde ajustar la celda a píxeles en morph_fn')
MORPH = mf.text
CORE = comp.op('shape_core').text
GRID_FN = '''
// Entrada de null_grid: r = columna de null_boxes (−1 = vacía), g = celda (−1 = sin celda),
// b = visibilidad de la celda (Coverage), a = 1 si es una copia (Fill)
float EntryFade(vec4 g, float t)
{
	if (g.a > 0.5) return t * g.b;               // copia: nace de su cara al ir hacia el Grid
	if (g.g > -0.5) return mix(1.0, g.b, t);     // cara con celda: Coverage solo cuenta en el Grid
	return 1.0;                                   // sin celda: MorphBox ya la desvanece
}
'''
MAP_V = '''// fmap (vertex, build10): un quad por entrada de null_grid (cara o copia) en px arriba-izq, con su
// morph hacia su celda si t > 0; gl_Position directo en clip (sin cámara)
uniform sampler2D sBoxes;
uniform sampler2D sGrid;
uniform vec4 uRes;     // xy = resolución de in1
uniform vec4 uShape;
uniform vec4 uGrid;    // x = columnas, y = filas, z = gap, w = t (0 = posición real)
uniform vec4 uGrid2;   // x = grosor del borde (encoge la celda), y = margen del quad px (borde + 2)
out vec2 vQ;           // px desde el centro (y hacia abajo)
flat out vec2 vH;      // semitamaño px
flat out float vIdx;   // índice de la entrada (fmap.r − 1)
flat out float vId;
''' + MORPH + GRID_FN + '''
void main()
{
	int e = TDInstanceID();
	vec4 g = texelFetch(sGrid, ivec2(e, 0), 0);
	vQ = vec2(0.0); vH = vec2(1.0); vIdx = float(e); vId = -1.0;
	if (g.r < -0.5) { gl_Position = vec4(2.0, 2.0, 2.0, 1.0); return; }
	int i = int(g.r + 0.5);
	vec4 b = texelFetch(sBoxes, ivec2(i, 0), 0);
	vec4 m = texelFetch(sBoxes, ivec2(i, 1), 0);
	vId = m.x;
	if (b.z <= 0.0 || b.w <= 0.0) { gl_Position = vec4(2.0, 2.0, 2.0, 1.0); return; }
	float t = smoothstep(0.0, 1.0, clamp(uGrid.w, 0.0, 1.0));
	vec2 ca, ha, c, h, crop;
	float fade;
	MorphBox(b, g.g, uRes.xy, t, ca, ha, c, h, crop, fade);
	fade *= EntryFade(g, t);
	if (fade <= 0.001) { gl_Position = vec4(2.0, 2.0, 2.0, 1.0); return; }
	vec3 P0 = TDPos();
	vQ = vec2(P0.x, -P0.y) * 2.0 * (h + uGrid2.y);
	vH = h;
	vec2 px = c + vQ;
	gl_Position = vec4(px.x / uRes.x * 2.0 - 1.0, 1.0 - px.y / uRes.y * 2.0, 0.0, 1.0);
}
'''
comp.op('fmap_vertex').text = MAP_V

m = comp.op('fmap_mat_main')
m.seq.sampler.numBlocks = 2
setpar(m, 'sampler1name', 'sGrid')
setpar(m, 'sampler1top', 'null_grid')
setexpr(comp.op('fmap_geo_main'), 'numinstances', "op('null_grid').width")

IMAGE = '''// glsl_image (build10): la imagen de faceTrackGEN. Cada cara viaja de su caja (Layout 0) a su celda
// (Layout 1); las copias (Fill) nacen de su cara. Entradas: 0 = in1, 1 = null_boxes, 2 = líneas,
// 3 = fmap_main (índice de la entrada más cercana + 1, distancia; ya en el morph), 4 = Corners /
// Crosshair, 5 = overlay, 6 = etiquetas (premultiplicados), 7 = null_grid (entradas del Grid),
// 8 = Frame (marcos de las celdas, premultiplicado). Orden: caras → borde → Corners → overlay →
// Frame → etiquetas.
uniform vec4 uShape;
uniform vec4 uGrid;         // x = columnas, y = filas, z = gap, w = Layout
uniform vec4 uGrid2;        // x = grosor del borde (encoge la celda)
uniform vec4 uBorder;       // x = grosor px, y = opacidad, z = contorno (Borders y Style Outline)
uniform vec4 uBorderColor;  // rgb
uniform vec4 uFill;         // rgb + alpha
uniform vec4 uMix;          // x = vídeo de fondo, y = opacidad de las caras (0 = Faces off)
uniform vec4 uFrameOn;      // x = 1 si Frame on (el Outline se desvanece hacia el Grid), y = Width px,
							// z = Align (0 inside, 1 center, 2 outside), w = Radius px (recorta la cara)
uniform vec4 uGridC;        // x = Labels in Grid, y = Overlay in Grid (no se apagan hacia el Grid)
out vec4 fragColor;
''' + MORPH + GRID_FN + '''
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
	float clipA = 1.0;
	vec4 m = texelFetch(sTD2DInputs[3], ivec2(gl_FragCoord.xy), 0);
	if (m.r > 0.5)
	{
		vec4 g = texelFetch(sTD2DInputs[7], ivec2(int(m.r - 0.5), 0), 0);
		int i = int(g.r + 0.5);
		vec4 b = texelFetch(sTD2DInputs[1], ivec2(i, 0), 0);
		vec2 ca, ha, c, h, crop;
		MorphBox(b, g.g, res, t, ca, ha, c, h, crop, bestFade);
		bestFade *= EntryFade(g, t);
		bestD = m.g;
		vec2 src = ca + ((p - c) / h) * crop;
		vec2 uv = clamp(vec2(src.x / res.x, 1.0 - src.y / res.y), 0.0, 1.0);
		bestCol = texture(sTD2DInputs[0], uv).rgb;
		if (uFrameOn.x > 0.5 && uFrameOn.w > 0.0 && g.g > -0.5)
		{   // Frame con Radius: la cara no asoma por las esquinas redondeadas del borde exterior del marco
			vec2 ho = h + max(uFrameOn.y, 0.0) * 0.5 * clamp(uFrameOn.z, 0.0, 2.0);
			float r = min(uFrameOn.w, min(ho.x, ho.y));
			vec2 dd = abs(p - c) - ho + r;
			float dO = length(max(dd, 0.0)) + min(max(dd.x, dd.y), 0.0) - r;
			clipA = mix(1.0, clamp(0.5 - dO, 0.0, 1.0), t);
		}
	}

	float inside = (1.0 - smoothstep(-0.5, 0.5, bestD)) * clipA;
	float ring = (bw > 0.0) ? smoothstep(-0.5, 0.5, bestD) * (1.0 - smoothstep(bw - 0.5, bw + 0.5, bestD)) : 0.0;

	float keep = 1.0 - t;                                   // lo de la posición real se apaga hacia el Grid
	vec4 col = vec4(texture(sTD2DInputs[0], vUV.st).rgb, 1.0) * clamp(uMix.x, 0.0, 1.0) * keep;
	col = Over(texture(sTD2DInputs[2], vUV.st) * keep, col);
	float fa = inside * bestFade * clamp(uMix.y, 0.0, 1.0);
	col = Over(vec4(bestCol * fa, fa), col);
	float fl = clamp(uFill.a, 0.0, 1.0) * inside * bestFade;
	col = Over(vec4(uFill.rgb * fl, fl), col);
	float ra = ring * clamp(uBorder.y, 0.0, 1.0) * bestFade * ((uFrameOn.x > 0.5) ? keep : 1.0);
	col = Over(vec4(uBorderColor.rgb * ra, ra), col);
	col = Over(texture(sTD2DInputs[4], vUV.st) * keep, col);
	col = Over(texture(sTD2DInputs[5], vUV.st) * ((uGridC.y > 0.5) ? 1.0 : keep), col);
	col = Over(texture(sTD2DInputs[8], vUV.st), col);
	col = Over(texture(sTD2DInputs[6], vUV.st) * ((uGridC.x > 0.5) ? 1.0 : keep), col);
	fragColor = TDOutputSwizzle(col);
}
'''
comp.op('glsl_image_pixel').text = IMAGE

# ---------------------------------------------------------------------------
# 4. Frame (fase B): un marco por entrada del Grid, sobre el rectángulo de su celda
# ---------------------------------------------------------------------------
P = 'parent().par.'
BORDER_EN = "%sBorders.eval() and %sBorderstyle.eval() == 'outline'" % (P, P)
# la celda se encoge con el grosor del Outline solo si el Outline es el borde del Grid (Frame off)
GRID2X = "%sBorderwidth.eval() if (%s and not %sFrame.eval()) else 0.0" % (P, BORDER_EN, P)
FRAME_ON = "%sFrame.eval() and %sFramewidth.eval() > 0.0 and %sLayout.eval() > 0.001" % (P, P, P)
AUG = "op('util_tempo').module.face_scale(parent())"      # el mismo que pone build9 en fmap / glsl_image

def set_uniform(o, uname, exprs):
	"""Pone (o crea al final) el bloque vec de nombre uname con estas expresiones (None = 0)."""
	k = None
	for i in range(o.seq.vec.numBlocks):
		if getattr(o.par, 'vec%dname' % i).eval() == uname:
			k = i
	if k is None:
		k = o.seq.vec.numBlocks
		o.seq.vec.numBlocks = k + 1
		setpar(o, 'vec%dname' % k, uname)
	for cn, e in zip('xyzw', exprs):
		pv = getattr(o.par, 'vec%dvalue%s' % (k, cn))
		if e is None:
			pv.mode = ParMode.CONSTANT
			pv.val = 0
		else:
			setexpr(o, 'vec%dvalue%s' % (k, cn), e)

set_uniform(comp.op('fmap_mat_main'), 'uGrid2', (GRID2X, '(%s) + 2.0' % ("%sBorderwidth.eval() if (%s) else 0.0" % (P, BORDER_EN)), None, None))
set_uniform(comp.op('glsl_image'), 'uGrid2', (GRID2X, None, None, None))
set_uniform(comp.op('glsl_image'), 'uFrameOn', ('float(%sFrame.eval())' % P, P + 'Framewidth',
												"['inside', 'center', 'outside'].index(parent().par.Framealign.eval())",
												P + 'Frameradius'))

FRAME_V = '''// frame (vertex, build10): un quad por entrada de null_grid con la caja de su morph (MorphBox) y el
// margen del marco; en px arriba-izq; gl_Position directo en clip (la celda ya viene en píxeles
// enteros de MorphBox: líneas nítidas y el mismo borde que la imagen).
uniform sampler2D sBoxes;
uniform sampler2D sGrid;
uniform vec4 uRes;
uniform vec4 uShape;
uniform vec4 uGrid;    // x = columnas, y = filas, z = gap, w = Layout
uniform vec4 uGrid2;   // x = lo que se encoge la celda (Outline con Frame off)
uniform vec4 uFrame;   // x = Width px, y = Opacity, z = Align (0 inside, 1 center, 2 outside), w = Radius px
out vec2 vQ;           // px desde el centro de la caja
flat out vec2 vH;      // semitamaño de la caja
flat out float vA;     // alpha (t × fade de la entrada)
''' + MORPH + GRID_FN + '''
void main()
{
	int e = TDInstanceID();
	vec4 g = texelFetch(sGrid, ivec2(e, 0), 0);
	vQ = vec2(0.0); vH = vec2(1.0); vA = 0.0;
	float t = smoothstep(0.0, 1.0, clamp(uGrid.w, 0.0, 1.0));
	if (g.r < -0.5 || g.g < -0.5 || t <= 0.0 || uFrame.x <= 0.0) { gl_Position = vec4(2.0, 2.0, 2.0, 1.0); return; }
	vec4 b = texelFetch(sBoxes, ivec2(int(g.r + 0.5), 0), 0);
	if (b.z <= 0.0 || b.w <= 0.0) { gl_Position = vec4(2.0, 2.0, 2.0, 1.0); return; }
	vec2 ca, ha, c, h, crop;
	float fade;
	MorphBox(b, g.g, uRes.xy, t, ca, ha, c, h, crop, fade);
	fade *= EntryFade(g, t);
	if (fade * t <= 0.001) { gl_Position = vec4(2.0, 2.0, 2.0, 1.0); return; }
	float off = max(uFrame.x, 0.0) * 0.5 * clamp(uFrame.z, 0.0, 2.0);
	vec3 P0 = TDPos();
	vQ = vec2(P0.x, -P0.y) * 2.0 * (h + off + 2.0);
	vH = h;
	vA = fade * t;
	vec2 px = c + vQ;
	gl_Position = vec4(px.x / uRes.x * 2.0 - 1.0, 1.0 - px.y / uRes.y * 2.0, 0.0, 1.0);
}
'''
FRAME_P = '''// frame (pixel, build10): anillo entre el borde exterior y el interior de un rectángulo redondeado.
// Align: Inside = el trazo dentro de la celda, Center = a caballo, Outside = fuera. Radius = radio del
// borde exterior (0 = esquinas vivas); el interior = Radius − Width (como CSS). Premultiplicado.
uniform vec4 uFrame;       // x = Width px, y = Opacity, z = Align, w = Radius px
uniform vec4 uFrameColor;  // rgb
in vec2 vQ;
flat in vec2 vH;
flat in float vA;
out vec4 oFragColor;
float SdRR(vec2 q, vec2 hs, float r)
{
	r = clamp(r, 0.0, min(hs.x, hs.y));
	vec2 d = abs(q) - hs + r;
	return length(max(d, 0.0)) + min(max(d.x, d.y), 0.0) - r;
}
void main()
{
	float w = max(uFrame.x, 0.0);
	vec2 ho = vH + w * 0.5 * clamp(uFrame.z, 0.0, 2.0);
	vec2 hi = ho - w;
	float ro = max(uFrame.w, 0.0);
	float a = clamp(0.5 - SdRR(vQ, ho, ro), 0.0, 1.0);
	if (hi.x > 0.0 && hi.y > 0.0)
		a *= clamp(0.5 + SdRR(vQ, hi, max(ro - w, 0.0)), 0.0, 1.0);
	a *= vA * clamp(uFrame.y, 0.0, 1.0);
	if (a < 0.002) discard;
	oFragColor = TDOutputSwizzle(vec4(uFrameColor.rgb * a, a));
}
'''
for n_, body, x_ in (('frame_vertex', FRAME_V, 1200), ('frame_pixel', FRAME_P, 1375)):
	d_ = make(textDAT, n_, x_, 2100)
	d_.par.language = 'glsl'
	d_.text = body
fm = make(glslMAT, 'frame_mat', 1200, 1950)
setpar(fm, 'vdat', 'frame_vertex')
setpar(fm, 'pdat', 'frame_pixel')
setpar(fm, 'blending', True)
setpar(fm, 'srcblend', 'one')
setpar(fm, 'destblend', 'omsa')
setpar(fm, 'depthtest', False)
setpar(fm, 'depthwriting', False)
setpar(fm, 'cullface', 'neither')
fm.seq.sampler.numBlocks = 2
setpar(fm, 'sampler0name', 'sBoxes')
setpar(fm, 'sampler0top', 'null_boxes')
setpar(fm, 'sampler1name', 'sGrid')
setpar(fm, 'sampler1top', 'null_grid')
SHAPES = list(comp.par.Shape.menuNames)
FRAME_UNIS = (('uRes', ("op('in1').width", "op('in1').height", None, None)),
					 ('uShape', ("%r.index(parent().par.Shape.eval()) - 1" % SHAPES, P + 'Corner', P + 'Padding', 'float(' + P + 'Square)')),
					 ('uGrid', (P + 'Columns', P + 'Rows', P + 'Gap', P + 'Layout')),
					 ('uGrid2', (GRID2X, None, None, None)),
					 ('uAug', (AUG, None, None, None)),
					 ('uFrame', (P + 'Framewidth', P + 'Frameopacity', "['inside', 'center', 'outside'].index(parent().par.Framealign.eval())", P + 'Frameradius')),
					 ('uFrameColor', (P + 'Framecolorr', P + 'Framecolorg', P + 'Framecolorb', None)))
fm.seq.vec.numBlocks = len(FRAME_UNIS)
for i_, (uname, _) in enumerate(FRAME_UNIS):
	setpar(fm, 'vec%dname' % i_, uname)
for uname, exprs in FRAME_UNIS:
	set_uniform(fm, uname, exprs)
for d_ in list(fm.docked):
	d_.destroy()
fg = make(geometryCOMP, 'frame_geo', 1375, 1950)
for o in list(fg.children):
	if o.name != 'quad':
		o.destroy()
q_ = fg.op('quad') or fg.create(rectangleSOP, 'quad')
q_.render = q_.display = True
setpar(fg, 'material', 'frame_mat')
setpar(fg, 'instancing', True)
setpar(fg, 'instancecountmode', 'manual')
setexpr(fg, 'numinstances', "op('null_grid').width if (%s) else 0" % FRAME_ON)
fr = make(renderTOP, 'frame_render', 1550, 1950)
setpar(fr, 'camera', 'cam_lines')
setpar(fr, 'geometry', 'frame_geo')
setpar(fr, 'lights', '')
setpar(fr, 'antialias', 'aa1')
for ch in 'rgba':
	setpar(fr, 'bgcolor' + ch, 0)
setpar(fr, 'outputresolution', 'custom')
setexpr(fr, 'resolutionw', "op('in1').width")
setexpr(fr, 'resolutionh', "op('in1').height")
setpar(fr, 'format', 'rgba16float')
fi = make(infoDAT, 'frame_mat_info', 1550, 2100)
setpar(fi, 'op', 'frame_mat')
fs = make(switchTOP, 'frame_sw', 2075, 1650)    # apagado → none_1px (no cocina)
fs.inputConnectors[0].connect(comp.op('none_1px'))
fs.inputConnectors[1].connect(fr)
setexpr(fs, 'index', 'int(%s)' % FRAME_ON)

# ---------------------------------------------------------------------------
# 5. Etiquetas y overlay en el Grid (fase C)
# ---------------------------------------------------------------------------
KEEP = "%sLayout.eval() < 0.999" % P
set_uniform(comp.op('glsl_image'), 'uGridC', ('float(%sGridlabels.eval())' % P, 'float(%sGridoverlay.eval())' % P, None, None))
setexpr(comp.op('lab_sw'), 'index', "int(%sLabels.eval() != 'off' and (%s or %sGridlabels.eval()))" % (P, KEEP, P))
setexpr(comp.op('ov_sw'), 'index', "int(%sOverlay.eval() and (%sOverlaymode.eval() != 'images' or %sOverlaycount.eval() > 0) and (%s or %sGridoverlay.eval()))" % (P, P, P, KEEP, P))

# --- etiquetas: grid_util.write_labels (desde exec_grid) sustituye a exec_labels (build7) ---
el = comp.op('exec_labels')
if el is not None:
	setpar(el, 'active', False)
lm = make(tableDAT, 'labmask_spec', 3375, 1350)
if lm.numRows < 2 or lm[0, 0].val != 'x' or lm.numCols != 8:
	lm.clear()
	lm.appendRow(['x', 'y', 'w', 'h', 'a', 's1', 's2', 's3'])
	lm.appendRow(['0'] * 8)
lmc = make(dattoCHOP, 'labmask_chop', 3375, 1200)
setpar(lmc, 'dat', 'labmask_spec')
setpar(lmc, 'output', 'chanpercol')
setpar(lmc, 'firstrow', 'names')
setpar(lmc, 'firstcolumn', 'values')
lmt = make(choptoTOP, 'labmask_tex', 3550, 1200)     # 8 canales → 2 filas rgba (como null_boxes)
setpar(lmt, 'chop', 'labmask_chop')
setpar(lmt, 'dataformat', 'rgba')
setpar(lmt, 'format', 'rgba32float')
LM_V = '''// labmask (vertex, build10): un rectángulo por etiqueta (labmask_tex fila 0 = x, y, w, h en px,
// origen abajo-izquierda; fila 1 x = alpha de la etiqueta)
uniform sampler2D sMask;
uniform vec4 uRes;
flat out float vA;
void main()
{
	vec4 r = texelFetch(sMask, ivec2(TDInstanceID(), 0), 0);
	vA = texelFetch(sMask, ivec2(TDInstanceID(), 1), 0).x;
	if (r.z <= 0.0 || r.w <= 0.0 || vA <= 0.0) { gl_Position = vec4(2.0, 2.0, 2.0, 1.0); return; }
	vec2 px = r.xy + r.zw * (TDPos().xy + 0.5);
	gl_Position = vec4(px / uRes.xy * 2.0 - 1.0, 0.0, 1.0);
}
'''
LM_P = '''// labmask (pixel): alpha de la etiqueta (blend máximo: si dos se solapan gana la más visible)
flat in float vA;
out vec4 oFragColor;
void main()
{
	oFragColor = TDOutputSwizzle(vec4(vA));
}
'''
for n_, body, x_ in (('labmask_vertex', LM_V, 3550), ('labmask_pixel', LM_P, 3725)):
	d_ = make(textDAT, n_, x_, 1350)
	d_.par.language = 'glsl'
	d_.text = body
lmm = make(glslMAT, 'labmask_mat', 3725, 1200)
setpar(lmm, 'vdat', 'labmask_vertex')
setpar(lmm, 'pdat', 'labmask_pixel')
setpar(lmm, 'blending', True)
for n_, v_ in (('srcblend', 'one'), ('destblend', 'one'), ('blendop', 'maximum'),
			   ('srcblenda', 'one'), ('destblenda', 'one'), ('blendopa', 'maximum')):
	setpar(lmm, n_, v_)
setpar(lmm, 'depthtest', False)
setpar(lmm, 'depthwriting', False)
setpar(lmm, 'cullface', 'neither')
lmm.seq.sampler.numBlocks = 1
setpar(lmm, 'sampler0name', 'sMask')
setpar(lmm, 'sampler0top', 'labmask_tex')
lmm.seq.vec.numBlocks = 1
setpar(lmm, 'vec0name', 'uRes')
set_uniform(lmm, 'uRes', ("op('in1').width", "op('in1').height", None, None))
for d_ in list(lmm.docked):
	d_.destroy()
lmg = make(geometryCOMP, 'labmask_geo', 3900, 1200)
for o in list(lmg.children):
	if o.name != 'quad':
		o.destroy()
q_ = lmg.op('quad') or lmg.create(rectangleSOP, 'quad')
q_.render = q_.display = True
setpar(lmg, 'material', 'labmask_mat')
setpar(lmg, 'instancing', True)
setpar(lmg, 'instancecountmode', 'manual')
setexpr(lmg, 'numinstances', "op('labmask_spec').numRows - 1 if parent().par.Labels.eval() != 'off' else 0")
lmr = make(renderTOP, 'labmask_render', 3550, 1050)
setpar(lmr, 'camera', 'cam_lines')
setpar(lmr, 'geometry', 'labmask_geo')
setpar(lmr, 'lights', '')
setpar(lmr, 'antialias', 'aa1')
for ch in 'rgba':
	setpar(lmr, 'bgcolor' + ch, 0)
setpar(lmr, 'outputresolution', 'custom')
setexpr(lmr, 'resolutionw', "op('in1').width")
setexpr(lmr, 'resolutionh', "op('in1').height")
setpar(lmr, 'format', 'rgba8fixed')
lmi = make(infoDAT, 'labmask_mat_info', 3900, 1050)
setpar(lmi, 'op', 'labmask_mat')
comp.op('glsl_labels_pixel').text = '''// glsl_labels (build10): pastillas y texto (premultiplicados) × la opacidad de cada etiqueta.
// Input 0 = in1 (resolución), 1 = pills_render, 2 = labels_txt, 3 = labmask_render
out vec4 fragColor;
void main()
{
	vec4 pill = texture(sTD2DInputs[1], vUV.st);
	vec4 txt = texture(sTD2DInputs[2], vUV.st);
	float a = texture(sTD2DInputs[3], vUV.st).r;
	fragColor = TDOutputSwizzle((txt + pill * (1.0 - txt.a)) * a);
}
'''
gl_ = comp.op('glsl_labels')
if len(gl_.inputs) < 4 or gl_.inputs[3] is not lmr:
	if len(gl_.inputConnectors) > 3 and gl_.inputConnectors[3].connections:
		gl_.inputConnectors[3].disconnect()
	gl_.inputConnectors[3].connect(lmr)

# --- overlay: una instancia por entrada de null_grid, con la caja de su morph ---
OV_V = '''// overlay (vertex, build10): un quad por entrada de null_grid (cara o copia) con su imagen (capa de
// tex_overlay), escalado y girado (jitter por id), en la caja de su morph (MorphBox); px arriba-izq,
// gl_Position directo en clip. Sin Overlay in Grid: solo las caras, en su sitio (glsl_image las apaga).
uniform sampler2D sBoxes;
uniform sampler2D sGrid;
uniform vec4 uRes;
uniform vec4 uShape;
uniform vec4 uGrid;         // x = columnas, y = filas, z = gap, w = Layout
uniform vec4 uGrid2;        // x = lo que se encoge la celda
uniform vec4 uGridC;        // y = Overlay in Grid
uniform vec4 uOverlay;      // x = escala, y = opacidad, z = jitter (grados), w = mantener aspecto
uniform vec4 uOverlaySel;   // x = 0 random / 1 fijo, y = índice fijo, z = nº de imágenes, w = enable
uniform vec4 uOvMode;       // x = modo (0 images, 1 pixelate, 2 solid)
uniform vec4 uOvShuf;       // x = turno de Shuffle Overlays (0 = la de siempre; build9)
out vec2 vUVo;
out vec2 vL;                // px desde el centro, en el espacio de la imagen (girado con el jitter)
flat out vec2 vH;           // semitamaño px
flat out float vLayer;
flat out float vId;
flat out float vA;          // alpha de la entrada (Coverage, copias, sin celda)
''' + CORE + MORPH + GRID_FN + '''
void main()
{
	int e = TDInstanceID();
	vec4 g = texelFetch(sGrid, ivec2(e, 0), 0);
	int cnt = int(uOverlaySel.z + 0.5);
	int mode = int(uOvMode.x + 0.5);
	bool grid = uGridC.y > 0.5;
	vUVo = vec2(0.0); vL = vec2(0.0); vH = vec2(1.0); vLayer = 0.0; vId = -1.0; vA = 0.0;
	if (g.r < -0.5 || (g.a > 0.5 && !grid) || uOverlaySel.w < 0.5 || (mode == 0 && cnt < 1)) { gl_Position = vec4(2.0, 2.0, 2.0, 1.0); return; }
	int i = int(g.r + 0.5);
	vec4 b = texelFetch(sBoxes, ivec2(i, 0), 0);
	float id = texelFetch(sBoxes, ivec2(i, 1), 0).x;
	vId = id;
	if (b.z <= 0.0 || b.w <= 0.0) { gl_Position = vec4(2.0, 2.0, 2.0, 1.0); return; }
	float t = grid ? smoothstep(0.0, 1.0, clamp(uGrid.w, 0.0, 1.0)) : 0.0;
	vec2 ca, ha, c, hb, crop;
	float fade;
	MorphBox(b, g.g, uRes.xy, t, ca, ha, c, hb, crop, fade);
	fade *= EntryFade(g, t);
	if (fade <= 0.001) { gl_Position = vec4(2.0, 2.0, 2.0, 1.0); return; }
	vec2 h = hb * max(uOverlay.x, 0.01);
	if (mode == 0 && uOverlay.w > 0.5)        // imagen cuadrada: tapa la cara; en el Grid cabe en la celda
		h = vec2(mix(max(h.x, h.y), min(h.x, h.y), t));
	float ang = radians((Rand01(id, 0xA7u) - 0.5) * 2.0 * uOverlay.z);
	vec3 P0 = TDPos();
	vec2 l = vec2(P0.x, -P0.y) * 2.0 * h;                             // en el espacio de la imagen
	float cs = cos(ang), sn = sin(ang);
	vec2 q = vec2(cs * l.x - sn * l.y, sn * l.x + cs * l.y);         // girada al cuadro (px, y abajo)
	vUVo = l / h * 0.5 + 0.5;
	vL = l;
	vH = h;
	vA = fade;
	vLayer = float((uOverlaySel.x > 0.5) ? clamp(int(uOverlaySel.y + 0.5), 0, max(cnt - 1, 0)) : PickFor(id + uOvShuf.x * 9973.0, 0x0Fu, max(cnt, 1)));
	vec2 px = c + q;
	gl_Position = vec4(px.x / uRes.x * 2.0 - 1.0, 1.0 - px.y / uRes.y * 2.0, 0.0, 1.0);
}
'''
comp.op('ov_vertex').text = OV_V
op_ = comp.op('ov_pixel')                         # el pixel de build5 + el alpha de la entrada
tx_ = op_.text
if 'flat in float vA;' not in tx_:
	a_, b_ = 'flat in float vId;\n', 's *= op;'
	if a_ in tx_ and b_ in tx_:
		op_.text = tx_.replace(a_, a_ + 'flat in float vA;\n', 1).replace(b_, 's *= op * vA;', 1)
	else:
		print('build10: AVISO, no pude añadir el alpha de la entrada a ov_pixel')
om = comp.op('ov_mat')
om.seq.sampler.numBlocks = 4
setpar(om, 'sampler3name', 'sGrid')
setpar(om, 'sampler3top', 'null_grid')
for uname, exprs in (('uGrid', (P + 'Columns', P + 'Rows', P + 'Gap', P + 'Layout')),
					 ('uGrid2', (GRID2X, None, None, None)),
					 ('uGridC', ('float(%sGridlabels.eval())' % P, 'float(%sGridoverlay.eval())' % P, None, None))):
	set_uniform(om, uname, exprs)
setexpr(comp.op('ov_geo'), 'numinstances', "op('null_grid').width if parent().par.Overlay.eval() and (parent().par.Overlaymode.eval() != 'images' or parent().par.Overlaycount.eval() > 0) else 0")

# entradas de glsl_image: desconectar todas y conectar en orden si no coinciden (desconectar una
# desplaza las siguientes)
gi = comp.op('glsl_image')
want = ['in1', 'null_boxes', 'lines_sw', 'null_fmap_main', 'hud_sw', 'ov_sw', 'lab_sw', 'null_grid', 'frame_sw']
have = [ic.connections[0].owner.name if ic.connections else None for ic in gi.inputConnectors]
if have[:len(want)] != want or len(gi.inputs) != len(want):
	for k in range(len(gi.inputConnectors) - 1, -1, -1):
		if gi.inputConnectors[k].connections:
			gi.inputConnectors[k].disconnect()
	for k, nm in enumerate(want):
		gi.inputConnectors[k].connect(comp.op(nm))
got = [i.name for i in gi.inputs]
if got != want:
	print('build10: AVISO, entradas de glsl_image =', got)

# Audio y Modulate comunes (2.2): install otra vez, con la página Grid (Coverage y el resto como destinos)
amd = comp.op('audiomod')
if amd is None:
	print('build10: AVISO, falta audiomod: ejecutar build9 antes')
else:
	cfg = comp.op('util_tempo').module.am_cfg(comp)
	# Level → Coverage (2.1) → slot con la banda que usaba: build9 ya quitó Audio Band (Kick → Hit Band Low)
	q = getattr(comp.par, 'Levelcoverage', None)
	if q is not None and q.mode == ParMode.CONSTANT and q.eval() > 0:
		c0 = comp.par.Coverage.eval()
		cfg['legacy_slots'] = [{'key': 'coverage', 'src': comp.par.Hitband.eval(), 'min': c0, 'max': c0 + q.eval()}]   # val recorta a 1, como la 2.1
	amd.module.install(comp, cfg)
	q = getattr(comp.par, 'Levelcoverage', None)
	if q is not None:
		q.destroy()

comp.op('grid_util').module.tick(comp)
print('build10: hecho')
