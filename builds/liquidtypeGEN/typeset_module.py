# typeset: frases → slots de texto (Text TOP text0..text15) + recorte por la tinta, y reparto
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
