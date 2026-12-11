# building3D — build3: cubiertas y exteriores (fase 3). Ejecutar DENTRO del COMP después de build2. Idempotente.
#
#   Roof (página nueva): Chance por tipo de cubierta en los volúmenes libres por arriba (plana, a dos aguas,
#        a cuatro aguas, bóveda, cúpula con linterna, diente de sierra, aguja / pirámide), Pitch, Dome Height,
#        parapetos, objetos de azotea (aire, depósitos, placas solares, chimeneas, casetón) y antena con rombos.
#   Extras (página nueva): escalera de incendios, escalera de caracol, ascensor de cristal y soportales con columnas.
#   fill_mat: colores de los elementos nuevos (objetos, placas con su rejilla, detalles).

comp = me.parent()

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
			elif p.isMenu and str(val) not in p.menuNames:
				print('restore: %s=%r ya no es válido, queda %r' % (name, val, p.val))
			elif p.isMenu:
				p.val = str(val)
			else:
				p.val = val
		except Exception as e:
			print('restore: AVISO', name, e)

def num(pg, name, label, default, lo, hi, clamp=(True, False)):
	p = pg.appendFloat(name, label=label)[0]
	p.default = p.val = default
	p.normMin, p.normMax = lo, hi
	p.min, p.max = lo, hi
	p.clampMin, p.clampMax = clamp
	return p

def pmenu(pg, name, label, names, labels, default):
	p = pg.appendMenu(name, label=label)[0]
	p.menuNames, p.menuLabels = names, labels
	p.default = p.val = default
	return p

# ---------------------------------------------------------------------------
# 1. Parámetros
# ---------------------------------------------------------------------------
NEW = ('Roof', 'Extras')
saved = snapshot(NEW)
for pg in list(comp.customPages):
	if pg.name in NEW:
		pg.destroy()

pr = comp.appendCustomPage('Roof')
for k, lb, dv in (('flat', 'Flat', 1.0), ('gable', 'Gable', 0.3), ('hip', 'Hip', 0.3), ('vault', 'Vault', 0.2),
				  ('dome', 'Dome', 0.35), ('saw', 'Sawtooth', 0.15), ('spire', 'Spire', 0.25)):
	num(pr, 'R' + k, lb + ' Chance', dv, 0, 1, (True, True))
num(pr, 'Roofpitch', 'Pitch', 0.35, 0.1, 1.2, (True, False))
num(pr, 'Domeheight', 'Dome Height', 0.6, 0.2, 1.5, (True, False))
num(pr, 'Parapets', 'Parapets Chance', 0.5, 0, 1, (True, True))
num(pr, 'Rooftop', 'Rooftop Objects', 0.6, 0, 2, (True, False))
num(pr, 'Antenna', 'Antenna Chance', 0.5, 0, 1, (True, True))
num(pr, 'Antennaheight', 'Antenna Height', 0.25, 0.05, 0.8, (True, False))

px = comp.appendCustomPage('Extras')
num(px, 'Firestairs', 'Fire Stairs Chance', 0.3, 0, 1, (True, True))
num(px, 'Spiralstairs', 'Spiral Stairs Chance', 0.25, 0, 1, (True, True))
num(px, 'Lifts', 'Glass Lift Chance', 0.25, 0, 1, (True, True))
num(px, 'Porches', 'Porches Chance', 0.4, 0, 1, (True, True))
pmenu(px, 'Columns', 'Columns', ['square', 'round'], ['Square', 'Round'], 'round')
restore(saved)
comp.par.Antennaheight.enableExpr = 'me.par.Antenna > 0'
comp.par.Columns.enableExpr = 'me.par.Porches > 0'
comp.par.Roofpitch.enableExpr = 'me.par.Rgable + me.par.Rhip + me.par.Rspire > 0'
comp.par.Domeheight.enableExpr = 'me.par.Rdome + me.par.Rvault > 0'

# ---------------------------------------------------------------------------
# 2. Geometría v3
# ---------------------------------------------------------------------------
GEO = '''__GEO__'''
comp.op('geo_script').text = GEO

# ---------------------------------------------------------------------------
# 3. fill_mat: colores de los elementos nuevos y rejilla de las placas solares
# ---------------------------------------------------------------------------
fp = comp.op('fill_mat_pixel')
t = fp.text
OLD1 = '''		else if (elem == 4 || elem == 5) col = uC8.rgb;
	}'''
NEW1 = '''		else if (elem == 4 || elem == 5 || elem == 9) col = uC8.rgb;
		else if (elem == 7) col = uC6.rgb;
		else if (elem == 8) col = uC5.rgb;
	}
	else if (elem == 8)
		col = glassC;'''
OLD2 = '''	float l = 0.3 + 0.7 * max(dot(n, normalize(uLight.xyz)), 0.0);'''
NEW2 = '''	if (elem == 8 && n.y > 0.3)
	{
		float g = min(abs(fract(vPos.x + 0.5) - 0.5), abs(fract(vPos.z / 0.9 + 0.5) - 0.5) * 0.9);   // celdas de ~1 m
		line = max(line, clamp(lw * 0.5 + 0.5 - g / mppS, 0.0, 1.0) * smoothstep(2.0, 4.0, 1.0 / mppS) * step(0.01, lw));
	}
	float l = 0.3 + 0.7 * max(dot(n, normalize(uLight.xyz)), 0.0);'''
OLD3 = '''	float mpp = max(max(fwidth(vU), fwidth(vPos.y)), 1e-5);    // metros por píxel (fuera de las ramas)'''
NEW3 = '''	float mpp = max(max(fwidth(vU), fwidth(vPos.y)), 1e-5);    // metros por píxel (fuera de las ramas)
	float mppS = max(max(fwidth(vPos.x), fwidth(vPos.z)), 1e-5);   // en superficies horizontales (placas)'''
done = 0
for a, b in ((OLD1, NEW1), (OLD2, NEW2), (OLD3, NEW3)):
	if b in t:
		done += 1
	elif t.count(a) == 1:
		t = t.replace(a, b)
		done += 1
	else:
		print('build3: AVISO, fill_mat_pixel no tiene el texto esperado:', a.strip()[:50])
fp.text = t

gt = comp.op('geo_data')
gt.cook(force=True)
gi = comp.op('geo_info')
print('build3: OK (%d/3 cambios de shader)  tris=%s edges=%s preset=%s' % (done, gi['tris', 1], gi['edges', 1], gi['preset', 1]))
