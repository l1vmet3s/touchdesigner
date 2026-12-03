# cellfx: efecto de cada celda (liquidwarpFX). Lo llama layout.write con las filas de la tabla.
# Columnas que escribe: c1 = efecto (0 = ninguno), c2 y c3 = sorteos 0..1 de la celda (lado del
# espejo, eje del estirado, fase…). Cada celda muestra SU porción de la imagen, transformada.
# Estado en comp.storage: lw_affk (nº de celdas con efecto, con histéresis).
import random

EFFECTS = ['none', 'zoom', 'stretch', 'rotate', 'mirrorh', 'mirrorv', 'flip',
		   'pixelate', 'smear', 'swap', 'shift']
POOL = [('Fxzoom', 'zoom'), ('Fxstretch', 'stretch'), ('Fxrotate', 'rotate'),
		('Fxmirrorh', 'mirrorh'), ('Fxmirrorv', 'mirrorv'), ('Fxflip', 'flip'),
		('Fxpixelate', 'pixelate'), ('Fxsmear', 'smear'), ('Fxswap', 'swap'), ('Fxshift', 'shift')]
SWAP = EFFECTS.index('swap')
HYST = 0.6         # histéresis en celdas: Affected moviéndose con el audio no hace parpadear


def apply(comp, rows, rnd):
	"""Affected = fracción de celdas (sin contar bloques lisos) que llevan efecto: 0 = la imagen
	tal cual. Quiénes: ranking por un sorteo fijo de la estructura (las mismas celdas al subir o
	bajar). Qué efecto: Single = el elegido para todas; Random = al azar entre los activados.
	Change Every (beats) y Change on Hit vuelven a sortear los efectos; Shuffle Cells Every
	(beats) y Shuffle on Hit, qué celdas llevan efecto (el mismo número)."""
	p = comp.par
	struct = comp.fetch('lg_struct', 0, search=False)
	seed = int(p.Seed.eval()) * 1009 + struct
	beats = comp.fetch('lg_beats', 0.0, search=False) if p.Animate.eval() else 0.0
	hits = comp.fetch('lg_hits', 0, search=False) if p.Audio.eval() else 0
	# quiénes llevan efecto: sorteo por estructura; Shuffle Cells Every / on Hit lo rehacen
	# (el nº de celdas con efecto no cambia, cambia cuáles)
	severy = max(int(p.Shuffleevery.eval()), 0)
	sturn = int(beats // severy) if severy else 0
	shits = hits if p.Shuffleonhit.eval() else 0
	cand = [i for i, r in enumerate(rows) if not r[7]]          # los bloques lisos no llevan efecto
	if sturn or shits:
		order = random.Random(seed * 3571 + sturn * 977 + shits * 389)
		keys = {i: order.random() for i in range(len(rows))}
		cand.sort(key=lambda i: keys[i])
	else:
		cand.sort(key=lambda i: rnd[i][4] if i < len(rnd) and len(rnd[i]) > 4 else 0.5)
	# el audio, por Modulate (slot sobre Affected: cellfx va en val_dats, así esta lectura pasa por val)
	raw = min(max(p.Affected.eval(), 0.0), 1.0) * len(cand)
	st = comp.fetch('lw_affk', None, search=False)
	k = st[2] if st and st[0] == struct and st[1] == len(cand) else None
	if k is None or abs(raw - k) > HYST:
		k = int(round(raw))
		comp.store('lw_affk', (struct, len(cand), k))

	if p.Fxmode.eval() == 'single':
		pool = [p.Fxsingle.eval()]
	else:
		pool = [name for par, name in POOL if getattr(p, par).eval()] or ['none']
	every = max(int(p.Changeevery.eval()), 0)
	turn = int(beats // every) if every else 0
	chits = hits if p.Changeonhit.eval() else 0
	# un generador por reparto y sorteos para TODAS las celdas en orden de índice: el efecto de
	# una celda no depende de cuántas lleven efecto (y no se crea un Random por celda)
	rng = random.Random(seed * 7919 + turn * 31 + chits * 613)
	n = len(rows)
	draws = [(rng.choice(pool), rng.random(), rng.random(), rng.random()) for _ in range(n)]
	for i in cand[:k]:
		e, a, b, u = draws[i]
		rows[i][9] = EFFECTS.index(e) if e in EFFECTS else 0
		rows[i][10] = a
		rows[i][11] = b
		if rows[i][9] == SWAP and n > 1:               # c3 = celda de origen (otra cualquiera)
			j = int(u * (n - 1))
			rows[i][11] = j + 1 if j >= i else j
