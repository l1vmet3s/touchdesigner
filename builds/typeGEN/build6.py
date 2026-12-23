# typeGEN — build6 (1.3.0): Corners Repeat y salto de línea forzado con ||
# Ejecutar DENTRO del COMP, DESPUÉS de build1 → build2 → build3 → build4 (build5 solo exporta).
#
#   Corners Repeat (página Layout, Composition = Corners, menos de 4 textos): los textos se repiten hasta llenar las
#   cuatro esquinas. Sequential = en orden de lectura (A B / A B); Crossed = las iguales enfrentadas en diagonal
#   (A B / B A).
#   || = salto de línea dentro de un texto (| sigue separando textos):
#     Corners y Top / Bottom: las líneas se quedan juntas en la misma esquina o bloque.
#     Spread por segmentos o palabras: lo que sigue a || pasa a otra fila, repartida también a todo el ancho.
#     Grid Distribute: el texto entero sigue en su celda.
#     Path: es un espacio (el trazo es una sola tira).
#     Resto: una línea más.

comp = me.parent()
VERSION = '1.3.0'


def page(name):
	for x in comp.customPages:
		if x.name == name:
			return x
	return comp.appendCustomPage(name)


pg = page('Layout')
p = getattr(comp.par, 'Cornerfill', None)
if p is None:
	p = pg.appendMenu('Cornerfill', label='Corners Repeat')[0]
	p.menuNames = ['off', 'sequential', 'crossed']
	p.menuLabels = ['Off', 'Sequential (A B / A B)', 'Crossed (A B / B A)']
	p.default = 'off'
	p.val = 'off'
p.enableExpr = "me.par.Composition == 'corners'"
names = [q.name for q in pg.pars if q.name != 'Cornerfill']
names.insert(names.index('Spreadby') + 1, 'Cornerfill')
pg.sort(*names)

t = getattr(comp.par, 'Text', None)
if t is not None:
	t.label = 'Text (| split · || new line · *hl 1* · **hl 2**)'
v = getattr(comp.par, 'Version', None)
if v is not None:
	v.readOnly = False
	v.default = VERSION
	v.val = VERSION
	v.readOnly = True

# ---------------------------------------------------------------------------
# util
# ---------------------------------------------------------------------------
MARK = chr(10) + '# ---- build6: saltos de línea y Corners Repeat ----' + chr(10)
UTIL6 = MARK + '''BR = chr(10)                                        # tramo especial dentro de un segmento: salto de línea
BRMARK = chr(1)


def parse(comp):
	"""→ lista de segmentos; cada segmento = lista de tramos (texto, estilo). || deja un tramo (BR, 0)."""
	raw = apply_case(source_text(comp), pv(comp, 'Case', 'astyped')).replace(chr(13), '').replace(NL, ' ')
	segs = []
	for part in raw.replace('||', BRMARK).split('|'):
		lines, s1, s2 = [], False, False             # un destacado abierto sigue abierto al otro lado del salto
		for chunk in part.split(BRMARK):
			runs, buf, i = [], '', 0

			def flush():
				if buf:
					st = 2 if s2 else (1 if s1 else 0)
					if runs and runs[-1][1] == st:
						runs[-1] = (runs[-1][0] + buf, st)
					else:
						runs.append((buf, st))

			while i < len(chunk):
				if chunk.startswith('**', i):
					flush()
					buf = ''
					s2 = not s2
					i += 2
					continue
				if chunk[i] == '*':
					flush()
					buf = ''
					s1 = not s1
					i += 1
					continue
				buf += chunk[i]
				i += 1
			flush()
			if runs:
				runs[0] = (runs[0][0].lstrip(), runs[0][1])
				runs[-1] = (runs[-1][0].rstrip(), runs[-1][1])
				runs = [r for r in runs if r[0]]
			if runs and any(r[0].strip() for r in runs):
				lines.append(runs)
		if lines:
			seg = list(lines[0])
			for ln in lines[1:]:
				seg.append((BR, 0))
				seg.extend(ln)
			segs.append(seg)
	return segs


def seg_lines(runs):
	"""Un segmento → sus líneas."""
	out = [[]]
	for r in runs:
		if r[0] == BR:
			out.append([])
		else:
			out[-1].append(r)
	return out


def corner_order(comp, n):
	"""Qué texto va en cada esquina (arriba izq., arriba der., abajo izq., abajo der.); None = sin repetir."""
	mode = pv(comp, 'Cornerfill', 'off')
	if mode == 'off' or not 0 < n < 4:
		return None
	if mode == 'sequential' or n == 3:
		return [k % n for k in range(4)]
	return [0, 1 % n, 1 % n, 0]


def stack_layout(comp, segs, W, H, groups):
	"""Corners y Top / Bottom: cada grupo (una esquina o un borde) apila las líneas de sus textos."""
	size = float(pv(comp, 'Size', 0.1)) * H
	track = float(pv(comp, 'Tracking', 0.0))
	pitch = size * float(pv(comp, 'Linespacing', 1.2))
	m = float(pv(comp, 'Margin', 0.06)) * min(W, H)
	cap = cap_ratio(comp, 0) * size
	top, bot = H - m - cap / 2.0, m + cap / 2.0
	out = []
	for members, upper, side in groups:
		lines = [build_line(comp, ln, size, track, i) for i in members for ln in seg_lines(segs[i])]
		for r, L in enumerate(lines):
			if side == 'left':
				x = m
			elif side == 'right':
				x = W - m - L['w']
			else:
				x = W / 2.0 - L['w'] / 2.0
			yc = top - r * pitch if upper else bot + (len(lines) - 1 - r) * pitch
			place(out, L, x, yc - cap / 2.0)
	return out


if '_layout_base6' not in globals():
	_layout_base6 = _layout_b3                       # la composición sin Grid (build1 + Path)


def _layout_b3(comp, segs, W, H):
	"""La que build4 llama por celda (o para todo el lienzo): aquí entran los saltos y Corners Repeat."""
	mode = pv(comp, 'Composition', 'center')
	n = len(segs)
	if n == 0:
		return _layout_base6(comp, segs, W, H)
	if mode == 'corners':
		order = corner_order(comp, n)
		groups = []
		for c in range(4):
			members = [order[c]] if order else [i for i in range(n) if i % 4 == c]
			groups.append((members, c < 2, 'left' if c in (0, 2) else 'right'))
		return stack_layout(comp, segs, W, H, groups)
	if not any(r[0] == BR for s in segs for r in s):
		return _layout_base6(comp, segs, W, H)
	if mode == 'topbottom':
		al = pv(comp, 'Align', 'center')
		return stack_layout(comp, segs, W, H, [([0], True, al), (list(range(1, n)), False, al)])
	if mode == 'path':
		joined = [[(' ', r[1]) if r[0] == BR else r for r in s] for s in segs]
		return _layout_base6(comp, joined, W, H)
	if mode == 'spread' and pv(comp, 'Spreadby', 'segments') != 'letters':
		rows = [[]]
		for s in segs:
			for j, ln in enumerate(seg_lines(s)):
				if j:
					rows.append([])
				rows[-1].append(ln)
		rows = [r for r in rows if r]
		pitch = float(pv(comp, 'Size', 0.1)) * H * float(pv(comp, 'Linespacing', 1.2))
		out = []
		for r, row in enumerate(rows):
			part = _layout_base6(comp, row, W, H)
			dy = ((len(rows) - 1) / 2.0 - r) * pitch
			for g in part:
				g['Y'] += dy
			out.extend(part)
		return out
	return _layout_base6(comp, [ln for s in segs for ln in seg_lines(s)], W, H)
'''

ut = comp.op('util')
txt = ut.text
if MARK in txt:
	txt = txt[:txt.index(MARK)]
ut.text = txt + UTIL6

ut.module.compose(comp)
print('build6: OK', VERSION)
