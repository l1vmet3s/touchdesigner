# city3D — build1: motor (fase 1). Categoría 3D: ciudad de edificios apilados en isométrica, axonométrica,
# skyline frontal o perspectiva. Ejecutar DENTRO del COMP (Text DAT build1 → Run Script). Idempotente; conserva
# el panel.
#
#   util.layout   plano (Python, solo al cambiar un par de City / Buildings): manzanas Blocks X × Y separadas por
#                 calles → parcelas por cortes guillotina (Density por manzana) → un edificio por parcela con su
#                 huella (Box, L, Court / U, Podium + Tower, Tower, Stepped) → volúmenes (cajas) que nunca se
#                 solapan: cada parcela es un trozo distinto de la manzana y los volúmenes de un edificio se
#                 reparten la parcela o se apilan por plantas
#   vol_tex       Script TOP (32f, 1024 de ancho): 2 texels por volumen (x, z, ancho, fondo) (planta inicial,
#                 planta final, tipo, edificio). Solo cocina al cambiar el plano (lee los pars en el cook)
#   fill_geo      una caja 0..1 instanciada por volumen → fill_mat: papel (Line) o tono por la luz (Shaded) y
#                 las líneas de planta en px, en el propio relleno
#   edges_geo     tira instanciada, 12 por volumen (aristas de la caja) → edges_mat: ancho exacto en px con
#                 sesgo hacia la cámara (las de detrás quedan ocultas por la profundidad)
#   cam1          posición, giro y encuadre calculados en util.cam (la ciudad entera cabe en el cuadro a Zoom 1)
#   render1 (fondo Background) → null_out → out1

import math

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
PAGES = ('City', 'Buildings', 'Look', 'Camera', 'Output')
saved = snapshot(PAGES)
for pg in list(comp.customPages):
	if pg.name in PAGES:
		pg.destroy()

FREE = (False, False)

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

pg = comp.appendCustomPage('City')
pmenu(pg, 'Streetlayout', 'Street Layout', ['grid', 'sectors'], ['Grid', 'Sectors (avenues, districts)'], 'grid')
inum(pg, 'Blocksx', 'Blocks X', 4, 1, 16, (True, True))
inum(pg, 'Blocksy', 'Blocks Y', 4, 1, 16, (True, True))
num(pg, 'Blocksize', 'Block Size (m)', 40.0, 10.0, 120.0)
num(pg, 'Streetwidth', 'Street Width (m, 0 = none)', 12.0, 0.0, 40.0)
inum(pg, 'Avenues', 'Avenues (per axis)', 2, 0, 8, (True, True))
num(pg, 'Avenuewidth', 'Avenue Width (m)', 24.0, 6.0, 60.0)
num(pg, 'Avenuejitter', 'Avenue Jitter', 0.6, 0.0, 1.0, (True, True))
num(pg, 'Minblock', 'Min Block (m)', 22.0, 6.0, 120.0)
num(pg, 'Maxblock', 'Max Block (m)', 70.0, 10.0, 200.0)
num(pg, 'Oldtown', 'Old Town Chance (small blocks)', 0.25, 0.0, 1.0, (True, True))
num(pg, 'Bigblock', 'Big Block Chance', 0.1, 0.0, 1.0, (True, True))
num(pg, 'Chamfer', 'Chamfer (m, 0 = square corners)', 0.0, 0.0, 20.0)
num(pg, 'Chamferchance', 'Chamfer Chance (blocks)', 1.0, 0.0, 1.0, (True, True))
num(pg, 'Density', 'Density (parcels per block)', 6.0, 1.0, 16.0, (True, False))
num(pg, 'Densityvar', 'Density Variation', 0.4, 0.0, 1.0, (True, True))
num(pg, 'Minparcel', 'Min Parcel (m)', 8.0, 2.0, 40.0)
num(pg, 'Emptychance', 'Empty Chance (plazas)', 0.05, 0.0, 1.0, (True, True))
num(pg, 'Setback', 'Setback (m)', 1.0, 0.0, 8.0)
inum(pg, 'Seed', 'Seed', 1, 0, 9999)

pg = comp.appendCustomPage('Buildings')
inum(pg, 'Minfloors', 'Min Floors', 2, 1, 80, (True, False))
inum(pg, 'Maxfloors', 'Max Floors', 14, 1, 80, (True, False))
num(pg, 'Heightcurve', 'Height Curve (> 1 = more low)', 1.6, 0.25, 4.0)
num(pg, 'Downtown', 'Downtown (taller near center)', 0.5, 0.0, 1.0, (True, True))
num(pg, 'Downtownx', 'Downtown X', 0.0, -1.0, 1.0, FREE)
num(pg, 'Downtowny', 'Downtown Y', 0.0, -1.0, 1.0, FREE)
num(pg, 'Downtownradius', 'Downtown Radius', 0.6, 0.05, 1.5)
num(pg, 'Floorheight', 'Floor Height (m)', 3.2, 1.0, 8.0)
num(pg, 'Towerboost', 'Tower Boost (× floors)', 1.5, 1.0, 3.0)
num(pg, 'Wbox', 'Chance Box', 1.0, 0.0, 1.0)
num(pg, 'Wlshape', 'Chance L', 0.6, 0.0, 1.0)
num(pg, 'Wcourt', 'Chance Court / U', 0.4, 0.0, 1.0)
num(pg, 'Wpodium', 'Chance Podium + Tower', 0.6, 0.0, 1.0)
num(pg, 'Wtower', 'Chance Tower', 0.4, 0.0, 1.0)
num(pg, 'Wstepped', 'Chance Stepped', 0.3, 0.0, 1.0)

pg = comp.appendCustomPage('Look')
STYLES = ['line', 'shaded', 'screen', 'palette', 'night']            # Screen / Palette: build2; Night: build3; nuevos al final
pmenu(pg, 'Style', 'Style', STYLES, ['Line', 'Shaded', 'Screen (halftone)', 'Palette', 'Night'], 'line')
num(pg, 'Linewidth', 'Line Width (px)', 1.0, 0.25, 4.0)
toggle(pg, 'Floorlines', 'Floor Lines', True)
num(pg, 'Floorlinewidth', 'Floor Line Width (px)', 0.75, 0.25, 4.0)
rgba(pg, 'Papercolor', 'Paper', (1.0, 1.0, 1.0, 1.0))
rgba(pg, 'Linecolor', 'Line Color', (0.0, 0.0, 0.0, 1.0))
rgba(pg, 'Shadecolor', 'Shade Color (Shaded)', (0.3, 0.3, 0.3, 1.0))
num(pg, 'Lightazimuth', 'Light Azimuth', -30.0, -180.0, 180.0, FREE)
num(pg, 'Lightelevation', 'Light Elevation', 50.0, 0.0, 90.0, (True, True))
toggle(pg, 'Streets', 'Streets (block slabs)', True)
num(pg, 'Curb', 'Curb Height (m)', 0.3, 0.0, 2.0)
rgba(pg, 'Bgcolor', 'Background', (0.0, 0.0, 0.0, 0.0))
for n_ in ('Avenues', 'Avenuewidth', 'Avenuejitter', 'Minblock', 'Maxblock', 'Oldtown', 'Bigblock'):
	comp.par[n_].enableExpr = "me.par.Streetlayout == 'sectors'"
comp.par.Chamferchance.enableExpr = 'me.par.Chamfer > 0'
comp.par.Shadecolorr.enableExpr = comp.par.Lightazimuth.enableExpr = comp.par.Lightelevation.enableExpr = "me.par.Style != 'line'"
comp.par.Floorlinewidth.enableExpr = 'me.par.Floorlines'
comp.par.Curb.enableExpr = 'me.par.Streets'

pg = comp.appendCustomPage('Camera')
pmenu(pg, 'View', 'View', ['isometric', 'axonometric', 'skyline', 'perspective'],
	['Isometric', 'Axonometric', 'Skyline (front)', 'Perspective'], 'isometric')
pmenu(pg, 'Isorotate', 'Iso Rotate', ['0', '90', '180', '270'], ['0°', '90°', '180°', '270°'], '0')
num(pg, 'Azimuth', 'Azimuth', 30.0, -180.0, 180.0, FREE)
num(pg, 'Elevation', 'Elevation', 30.0, 0.0, 90.0, (True, True))
num(pg, 'Fov', 'FOV (Perspective)', 40.0, 10.0, 100.0, (True, True))
num(pg, 'Zoom', 'Zoom', 1.0, 0.2, 40.0)
num(pg, 'Panx', 'Pan X', 0.0, -2.0, 2.0, FREE)          # 1 = medio cuadro o media ciudad (lo mayor): llega al borde con cualquier Zoom
num(pg, 'Pany', 'Pan Y', 0.0, -2.0, 2.0, FREE)
num(pg, 'Orbitspeed', 'Orbit Speed (° per beat)', 0.0, -45.0, 45.0, FREE)
num(pg, 'Orbitswing', 'Orbit Swing (°)', 0.0, 0.0, 90.0)
pmenu(pg, 'Swingevery', 'Swing Every (beats)', ['1', '2', '4', '8', '16', '32'], ['1', '2', '4', '8', '16', '32'], '8')
comp.par.Swingevery.enableExpr = 'me.par.Orbitswing > 0'
comp.par.Isorotate.enableExpr = "me.par.View == 'isometric'"
comp.par.Azimuth.enableExpr = "me.par.View != 'isometric'"
comp.par.Elevation.enableExpr = "me.par.View in ('axonometric', 'perspective')"
comp.par.Fov.enableExpr = "me.par.View == 'perspective'"

pg = comp.appendCustomPage('Output')
pmenu(pg, 'Outres', 'Resolution', ['project', 'custom'], ['Project', 'Custom'], 'project')
for sub, v in zip(pg.appendInt('Outsize', label='Custom Size', size=2), (1280, 720)):
	sub.default = sub.val = v
	sub.normMin, sub.normMax = 16, 1280
	sub.clampMin, sub.min = True, 16
comp.par.Outsize1.enableExpr = "me.par.Outres == 'custom'"
pmenu(pg, 'Antialias', 'Antialias', ['aa1', 'aa2', 'aa4', 'aa8'], ['Off', '2×', '4×', '8×'], 'aa4')
restore(saved)

# ---------------------------------------------------------------------------
# 2. util
# ---------------------------------------------------------------------------
P = 'parent().par.'
UTIL = '''# util: plano de la ciudad (solo al cambiar un par), textura de volúmenes, cámara y valores de los uniforms.
import math
import random
import numpy as np

TEXW = 1024        # texels por fila de vol_tex (la licencia no comercial no pasa de 1280)
KINDS = ('box', 'lshape', 'court', 'podium', 'tower', 'stepped')
_cache = {}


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


# ---- plano ----
LAYOUT_PARS = ('Streetlayout', 'Avenues', 'Avenuewidth', 'Avenuejitter', 'Minblock', 'Maxblock', 'Oldtown', 'Bigblock',
	'Chamfer', 'Chamferchance',
	'Blocksx', 'Blocksy', 'Blocksize', 'Streetwidth', 'Density', 'Densityvar', 'Minparcel', 'Emptychance',
	'Setback', 'Seed', 'Minfloors', 'Maxfloors', 'Heightcurve', 'Downtown', 'Downtownx', 'Downtowny', 'Downtownradius',
	'Towerboost', 'Wbox', 'Wlshape', 'Wcourt', 'Wpodium', 'Wtower', 'Wstepped')


def _pars(comp):
	pp = comp.par                                     # así audiomod no pasa estas lecturas por val(): no se modulan
	d = {n: pp[n].eval() for n in LAYOUT_PARS}
	d['Salt'] = salt(comp)
	return d


def salt(comp):
	"""Reroll (fase 4): contador en un Constant CHOP (crea dependencia: el plano se rehace al cambiar)."""
	r = comp.op('reroll_n')
	return int(r['n'].eval()) if r is not None and r.numChans else 0


def seed(comp):
	return int(comp.par.Seed.eval()) + 7919 * salt(comp)


def _split(rng, block, n, minp):
	"""Cortes guillotina: parte la parcela más grande que se pueda partir hasta tener n (o no quedar ninguna)."""
	parcels = [block]
	while len(parcels) < n:
		parcels.sort(key=lambda r: -r[2] * r[3])
		done = False
		for k, (x, z, w, d) in enumerate(parcels):
			along_x = w >= d
			L = w if along_x else d
			if L < 2.0 * minp:
				continue
			t = rng.uniform(0.35, 0.65)
			a = max(minp, min(L - minp, L * t))
			if along_x:
				new = [(x, z, a, d), (x + a, z, w - a, d)]
			else:
				new = [(x, z, w, a), (x, z + a, w, d - a)]
			parcels[k:k + 1] = new
			done = True
			break
		if not done:
			break
	return parcels


def _floors(rng, P, fall):
	lo = max(1, int(P['Minfloors']))
	hi = max(lo, int(P['Maxfloors']))
	u = rng.random() ** max(P['Heightcurve'], 0.05)
	u *= (1.0 - P['Downtown']) + P['Downtown'] * fall
	return max(1, int(round(lo + (hi - lo) * u)))


def _building(rng, P, kind, x, z, w, d, F):
	"""Volúmenes (x, z, ancho, fondo, planta inicial, planta final) de un edificio dentro de su huella."""
	hi = max(1, int(P['Maxfloors']))
	small = min(w, d)
	if kind == 'lshape' and small >= 10.0:
		aw = w * rng.uniform(0.35, 0.55)
		ad = d * rng.uniform(0.35, 0.55)
		F2 = max(1, F - rng.randint(0, max(0, F // 3)))
		fx, fz = rng.random() < 0.5, rng.random() < 0.5          # esquina del ala
		zs = z if fz else z + d - ad                             # ala larga a lo ancho
		xs = x if fx else x + w - aw
		za = z + ad if fz else z                                 # ala corta, el resto del fondo
		return [(x, zs, w, ad, 0, F), (xs, za, aw, d - ad, 0, F2)]
	if kind == 'court' and small >= 16.0:
		t = small * rng.uniform(0.25, 0.33)
		vols = [(x, z, w, t, 0, F), (x, z + d - t, w, t, 0, F)]
		sides = [(x, z + t, t, d - 2 * t, 0, F), (x + w - t, z + t, t, d - 2 * t, 0, F)]
		if rng.random() < 0.5:                                   # U: un lado abierto
			vols.pop(rng.randint(0, 1))
		return vols + sides
	if kind == 'podium' and F >= 3 and small >= 10.0:
		pf = rng.randint(1, min(3, F - 1))
		F = min(hi, int(round(F * rng.uniform(1.0, P['Towerboost']))))
		r = rng.uniform(0.45, 0.7)
		tw, td = w * r, d * r
		tx = x + (w - tw) * rng.uniform(0.15, 0.85)
		tz = z + (d - td) * rng.uniform(0.15, 0.85)
		return [(x, z, w, d, 0, pf), (tx, tz, tw, td, pf, max(pf + 1, F))]
	if kind == 'tower' and small >= 6.0:
		r = rng.uniform(0.45, 0.7)
		tw, td = w * r, d * r
		F = min(hi, int(round(F * P['Towerboost'])))
		return [(x + (w - tw) * 0.5, z + (d - td) * 0.5, tw, td, 0, max(1, F))]
	if kind == 'stepped' and F >= 4 and small >= 10.0:
		n = 3 if F >= 8 and small >= 18.0 else 2
		cuts = [0] + sorted(set(max(1, min(F - 1, int(round(F * f)))) for f in ((0.5,) if n == 2 else (0.45, 0.75)))) + [F]
		vols = []
		cx, cz, cw, cd = x, z, w, d
		for k in range(len(cuts) - 1):
			vols.append((cx, cz, cw, cd, cuts[k], cuts[k + 1]))
			s = rng.uniform(0.7, 0.85)
			nw, nd = cw * s, cd * s
			cx, cz = cx + (cw - nw) * 0.5, cz + (cd - nd) * 0.5
			cw, cd = nw, nd
		return vols
	return [(x, z, w, d, 0, F)]


_BLK = {}          # por COMP: contenido de cada manzana virtual y teselas de Sectors (coordenadas locales)


def drift_int(comp):
	"""Desplazamiento entero de Drift (fase 5) en manzanas: un Constant CHOP que Python solo reescribe en cada paso."""
	d = comp.op('drift_i')
	if d is None or d.numChans < 4:
		return 0, 0, 0, 0
	return int(d['x'].eval()), int(d['z'].eval()), int(d['ax'].eval()), int(d['az'].eval())


def _block(P, rkey, vxp, vzp, bw, bd, geo, weights):
	"""Contenido de una manzana (bw × bd) en coordenadas locales: [volúmenes de cada edificio]. Solo depende de su
	semilla rkey y de su posición virtual (Downtown): con Drift una manzana es la misma al pasar de un hueco a otro."""
	B, S, x0, z0, X, Z = geo
	rng = random.Random(rkey)
	n = P['Density'] * (1.0 + P['Densityvar'] * (rng.random() * 2.0 - 1.0)) * max(bw * bd / (B * B), 0.15)
	parcels = _split(rng, (0.0, 0.0, bw, bd), max(1, int(round(n))), max(1.0, P['Minparcel']))
	out = []
	for (x, z, w, d) in parcels:
		if rng.random() < P['Emptychance']:
			continue
		s = min(P['Setback'], 0.25 * min(w, d))
		x, z, w, d = x + s, z + s, w - 2 * s, d - 2 * s
		if w < 1.5 or d < 1.5:
			continue
		# Downtown: caída gaussiana desde el centro elegido (en fracción de media ciudad), por parcela
		px = (vxp + x + w * 0.5) / max(X * 0.5, 1e-3) - P['Downtownx']
		pz = (vzp + z + d * 0.5) / max(Z * 0.5, 1e-3) + P['Downtowny']
		fall = math.exp(-(px * px + pz * pz) / max(P['Downtownradius'], 0.01) ** 2)
		F = _floors(rng, P, fall)
		kind = rng.choices(KINDS, weights)[0]
		out.append(_building(rng, P, kind, x, z, w, d, F))
	return out


def block_key(vx, vz):
	"""Id de 14 bits de una manzana virtual (azar por manzana en el shader y parte del id estable de sus edificios)."""
	return float(((vx * 73856093) ^ (vz * 19349663)) & 0x3FFF)


def _cut_rect(rng, rect, minb, maxb, s, out_blocks, out_segs, depth=0):
	"""Parte un sector en manzanas con calles de ancho s (cortes guillotina por el lado largo, posición al azar)."""
	x, z, w, d = rect
	along_x = w >= d
	L = w if along_x else d
	stop = max(w, d) <= maxb * (0.75 + 0.5 * rng.random())
	if stop or L < 2.0 * minb + s or depth > 12:
		out_blocks.append(rect)
		return
	a = rng.uniform(minb, L - minb - s)
	if along_x:
		out_segs.append((x + a, z, s, d, 0.0, 1.0))             # calle que corre a lo largo de Z
		_cut_rect(rng, (x, z, a, d), minb, maxb, s, out_blocks, out_segs, depth + 1)
		_cut_rect(rng, (x + a + s, z, w - a - s, d), minb, maxb, s, out_blocks, out_segs, depth + 1)
	else:
		out_segs.append((x, z + a, w, s, 0.0, 0.0))             # calle que corre a lo largo de X
		_cut_rect(rng, (x, z, w, a), minb, maxb, s, out_blocks, out_segs, depth + 1)
		_cut_rect(rng, (x, z + a + s, w, d - a - s), minb, maxb, s, out_blocks, out_segs, depth + 1)


def _tile(P, tx, tz, geo):
	"""Tesela de Sectors (la ciudad entera, X × Z, en coordenadas locales): avenidas en posiciones irregulares que la
	parten en sectores; cada sector en manzanas (normal, casco antiguo o manzana grande). Devuelve
	(manzanas [(x, z, w, d, semilla, casco)], tramos [(x, z, w, d, tipo, eje)]); tipo 0 calle, 1 avenida."""
	B, S, x0, z0, X, Z = geo
	seed = int(P['Seed']) + 7919 * P['Salt']
	rng = random.Random(seed * 7777777 + tx * 2654435 + tz * 40503 + 99)
	A = max(S, P['Avenuewidth'])
	na = max(0, int(P['Avenues']))
	segs, blocks = [], []
	cuts = {}
	for axis, L, W in ((0, X, Z), (1, Z, X)):
		cs = []
		for k in range(na):
			pos = L * (k + 1) / (na + 1) + (rng.random() - 0.5) * P['Avenuejitter'] * L / (na + 1)
			cs.append(min(max(pos, A), L - A))
		cuts[axis] = sorted(cs)
	for xa in cuts[0]:                                          # avenidas que corren a lo largo de Z (cortan en X)
		segs.append((xa - A * 0.5, 0.0, A, Z, 1.0, 1.0))
	for za in cuts[1]:
		segs.append((0.0, za - A * 0.5, X, A, 1.0, 0.0))
	xs = [0.0] + [c for c in cuts[0]] + [X]
	zs = [0.0] + [c for c in cuts[1]] + [Z]
	minb = max(6.0, P['Minblock'])
	maxb = max(minb * 1.5, P['Maxblock'])
	idx = 0
	for j in range(len(zs) - 1):
		for i in range(len(xs) - 1):
			sx0 = xs[i] + (A * 0.5 if i > 0 else 0.0)
			sx1 = xs[i + 1] - (A * 0.5 if i < len(xs) - 2 else 0.0)
			sz0 = zs[j] + (A * 0.5 if j > 0 else 0.0)
			sz1 = zs[j + 1] - (A * 0.5 if j < len(zs) - 2 else 0.0)
			if sx1 - sx0 < 4.0 or sz1 - sz0 < 4.0:
				continue
			r = rng.random()
			srng = random.Random(rng.randrange(1 << 30))
			bl = []
			old = 0.0
			if r < P['Bigblock']:
				bl = [(sx0, sz0, sx1 - sx0, sz1 - sz0)]
			elif r < P['Bigblock'] + P['Oldtown']:
				old = 1.0
				_cut_rect(srng, (sx0, sz0, sx1 - sx0, sz1 - sz0), minb * 0.45, maxb * 0.4, max(2.0, S * 0.6), bl, segs)
			else:
				_cut_rect(srng, (sx0, sz0, sx1 - sx0, sz1 - sz0), minb, maxb, S, bl, segs)
			for (bx, bz, bw, bd) in bl:
				blocks.append((bx, bz, bw, bd, rng.randrange(1 << 30), old))
				idx += 1
	# calles entre teselas (solo se ven con Drift): a la derecha y arriba de la tesela
	segs.append((X, 0.0, S, Z, 0.0, 1.0))
	segs.append((0.0, Z, X + S, S, 0.0, 0.0))
	return blocks, segs


def _split_segs(segs):
	"""Parte cada tramo donde lo toca otro perpendicular: el trozo del cruce es tipo 2 (sin marcas) y los pasos de cebra
	van en los extremos de cada tramo."""
	out = []
	for s in segs:
		x, z, w, d, t, ax = s
		if ax > 0.5:                                         # a lo largo de Z: busca los que cruzan en X
			a0, a1, o0, o1 = z, z + d, x, x + w
		else:
			a0, a1, o0, o1 = x, x + w, z, z + d
		cuts = []
		for q in segs:
			if q is s or (q[5] > 0.5) == (ax > 0.5):
				continue
			qx, qz, qw, qd = q[0], q[1], q[2], q[3]
			if ax > 0.5:
				q0, q1, p0, p1 = qz, qz + qd, qx, qx + qw          # q corre a lo largo de X
			else:
				q0, q1, p0, p1 = qx, qx + qw, qz, qz + qd
			if p1 < o0 - 0.05 or p0 > o1 + 0.05:                # no toca el ancho del tramo
				continue
			lo_, hi_ = max(q0, a0), min(q1, a1)
			if hi_ - lo_ > 0.05:
				cuts.append((lo_, hi_))
		cuts.sort()
		pos = a0
		pieces = []
		for (c0, c1) in cuts:
			if c0 > pos + 0.05:
				pieces.append((pos, c0, t))
			pieces.append((max(c0, pos), c1, 2.0))
			pos = max(pos, c1)
		if a1 > pos + 0.05:
			pieces.append((pos, a1, t))
		for (p0_, p1_, tt) in pieces:
			if ax > 0.5:
				out.append((x, p0_, w, p1_ - p0_, tt, ax))
			else:
				out.append((p0_, z, p1_ - p0_, d, tt, ax))
	return out


def _chamfer_block(P, rkey):
	c = max(0.0, P['Chamfer'])
	if c <= 0.0:
		return 0.0
	return c if random.Random(rkey * 31 + 17).random() < P['Chamferchance'] else 0.0


def _vol_chamfer(vx, vz, vw, vd, bx, bz, bw, bd, c):
	"""Chaflán de las 4 esquinas de un volumen (0 = (x0, z0), 1 = (x1, z0), 2 = (x0, z1), 3 = (x1, z1)) dentro de una
	manzana achaflanada c a 45°: corte = c − (distancia en X + en Z de su esquina a la de la manzana)."""
	if c <= 0.0:
		return (0.0, 0.0, 0.0, 0.0)
	out = []
	lim = 0.9 * min(vw, vd)
	for k in range(4):
		px = vx + vw if k & 1 else vx
		pz = vz + vd if k & 2 else vz
		cx = bx + bw if k & 1 else bx
		cz = bz + bd if k & 2 else bz
		out.append(min(max(c - abs(px - cx) - abs(pz - cz), 0.0), lim))
	return tuple(out)


def layout(comp):
	return layout_at(comp, *drift_int(comp))


def layout_at(comp, ox, oz, ax, az):
	"""Plano de la ciudad: dict con vol (n × 8: x, z, ancho, fondo, f0, f1, tipo, edificio), ch (n × 4: chaflán por
	esquina), blk / sid por volumen, bsid por edificio (id estable), segs (tramos de calle: x, z, ancho, fondo, tipo,
	eje), bbox y totales. Grid: rejilla de manzanas; Sectors: avenidas, sectores y manzanas de tamaños distintos."""
	P = _pars(comp)
	# ax / az: Drift por ese eje (una fila de más que entra); ox / oz: paso entero (layout_at: también el siguiente)
	pkey = (P['Salt'],) + tuple(P[n] for n in LAYOUT_PARS)
	key = (comp.path, ox, oz, ax, az) + pkey
	lc = _cache.setdefault(comp.path + '#lay', {})             # el plano actual y el siguiente de Drift (adelantado)
	hit = lc.get(key)
	if hit is not None:
		if next(reversed(lc)) != key:                          # LRU: el que se usa va al final
			lc[key] = lc.pop(key)
		return hit
	nx, nz = max(1, int(P['Blocksx'])), max(1, int(P['Blocksy']))
	B, S = max(1.0, P['Blocksize']), max(0.0, P['Streetwidth'])
	X = nx * B + (nx - 1) * S
	Z = nz * B + (nz - 1) * S
	x0, z0 = -X * 0.5, -Z * 0.5
	step = B + S
	geo = (B, S, x0, z0, X, Z)
	weights = [max(0.0, P[n]) for n in ('Wbox', 'Wlshape', 'Wcourt', 'Wpodium', 'Wtower', 'Wstepped')]
	if sum(weights) <= 0.0:
		weights = [1.0, 0, 0, 0, 0, 0]
	bc = _BLK.get(comp.path)
	if bc is None or bc['key'] != (pkey, geo):
		bc = {'key': (pkey, geo), 'b': {}, 't': {}}
		_BLK[comp.path] = bc
	seed = int(P['Seed']) + 7919 * P['Salt']
	sectors = P['Streetlayout'] == 'sectors'

	def content(ck, rkey, vxp, vzp, bw, bd):
		c = bc['b'].get(ck)
		if c is None:
			c = _block(P, rkey, vxp, vzp, bw, bd, geo, weights)
			bc['b'][ck] = c
		return c

	# manzanas visibles: (x, z, w, d en el plano, clave de caché, semilla, posición virtual x, z, clave de azar)
	vis = []
	segs = []
	if not sectors:
		for bz in range(nz + az):
			for bx in range(nx + ax):
				vx, vz = bx + ox, bz + oz
				bxp, bzp = x0 + bx * step, z0 + bz * step
				vis.append((bxp, bzp, B, B, ('g', vx, vz), seed * 1000003 + vx * 7919 + vz * 104729,
					x0 + vx * step, z0 + vz * step, block_key(vx, vz)))
		ex1 = x0 + (nx + ax) * step - S
		ez1 = z0 + (nz + az) * step - S
		for bx in range(nx + ax - 1):                           # calles entre columnas (a lo largo de Z) y entre filas
			segs.append((x0 + bx * step + B, z0, S, ez1 - z0, 0.0, 1.0))
		for bz in range(nz + az - 1):
			segs.append((x0, z0 + bz * step + B, ex1 - x0, S, 0.0, 0.0))
		segs = _split_segs(segs) if S > 0.0 else []
	else:
		PX, PZ = X + S, Z + S                                   # paso de las teselas (una calle entre ellas)
		wx0 = x0 + ox * step - (step if ax else 0.0)
		wx1 = x0 + ox * step + X + (step if ax else 0.0)
		wz0 = z0 + oz * step - (step if az else 0.0)
		wz1 = z0 + oz * step + Z + (step if az else 0.0)
		sh = (ox * step, oz * step)
		for tz in range(int(math.floor((wz0 - z0) / PZ)), int(math.floor((wz1 - z0) / PZ)) + 1):
			for tx in range(int(math.floor((wx0 - x0) / PX)), int(math.floor((wx1 - x0) / PX)) + 1):
				t = bc['t'].get((tx, tz))
				if t is None:
					tb, ts = _tile(P, tx, tz, geo)
					t = (tb, _split_segs(ts))
					bc['t'][(tx, tz)] = t
				tox, toz = x0 + tx * PX, z0 + tz * PZ
				for k, (bx, bz, bw, bd, rk, old) in enumerate(t[0]):
					vx_, vz_ = tox + bx, toz + bz
					if vx_ + bw < wx0 + 0.01 or vx_ > wx1 - 0.01 or vz_ + bd < wz0 + 0.01 or vz_ > wz1 - 0.01:
						continue
					vis.append((vx_ - sh[0], vz_ - sh[1], bw, bd, ('s', tx, tz, k), rk, vx_, vz_,
						float(((tx * 73856093) ^ (tz * 19349663) ^ (k * 83492791)) & 0x3FFF)))
				for (sx, sz, sw, sd, st, sa) in t[1]:
					vx_, vz_ = tox + sx, toz + sz
					if vx_ + sw < wx0 + 0.01 or vx_ > wx1 - 0.01 or vz_ + sd < wz0 + 0.01 or vz_ > wz1 - 0.01:
						continue
					if not ax and (vx_ >= x0 + X - 0.01 or vx_ + sw <= x0 + 0.01):   # sin Drift: nada por fuera
						continue
					if not az and (vz_ >= z0 + Z - 0.01 or vz_ + sd <= z0 + 0.01):
						continue
					segs.append((vx_ - sh[0], vz_ - sh[1], sw, sd, st, sa))
	rows, slabs, blks, sids, sblk, bsid, chs, sch = [], [], [], [], [], [], [], []
	bid = 0
	maxf = 1
	blocks = []
	for (bxp, bzp, bw, bd, ck, rk, vxp, vzp, bk) in vis:
		c = min(_chamfer_block(P, rk), 0.25 * min(bw, bd))           # manzanas pequeñas: chaflán proporcional
		blocks.append((bxp, bzp, bw, bd, c))
		slabs.append((bxp, bzp, bw, bd, 0.0, 1.0, 1.0, -1.0))
		sblk.append(bk)
		sch.append((c, c, c, c))
		for k, vols in enumerate(content(ck, rk, vxp, vzp, bw, bd)):
			sid = bk * 1024.0 + (k % 1023)
			for v in vols:
				rows.append((bxp + v[0], bzp + v[1], v[2], v[3], v[4], v[5], 0.0, float(bid)))
				chs.append(_vol_chamfer(bxp + v[0], bzp + v[1], v[2], v[3], bxp, bzp, bw, bd, c))
				blks.append(bk)
				sids.append(sid)
				maxf = max(maxf, v[5])
			bsid.append(sid)
			bid += 1
	# altura del plano sin Drift (encuadre y órdenes estables mientras la ciudad avanza)
	maxf0 = maxf
	if ox or oz:
		maxf0 = bc.get('maxf0', maxf)
	else:
		bc['maxf0'] = maxf
	if len(bc['b']) > 8 * (nx + 1) * (nz + 1) + 256:            # Drift: olvida las manzanas que ya pasaron
		live = set(v_[4] for v_ in vis)
		bc['b'] = {k: v for k, v in bc['b'].items() if k in live}
	if len(bc['t']) > 16:
		bc['t'] = {k: v for k, v in bc['t'].items() if abs(k[0] - ox * step / (X + S)) < 3 and abs(k[1] - oz * step / (Z + S)) < 3}
	vol = np.array(slabs + rows, dtype=np.float32).reshape(-1, 8)
	ch = np.array(sch + chs, dtype=np.float32).reshape(-1, 4)
	blk = np.array(sblk + blks, dtype=np.float32)
	sid = np.array([b * 1024.0 + 1023.0 for b in sblk] + sids, dtype=np.float32)
	res = {'key': key, 'vol': vol, 'ch': ch, 'blk': blk, 'sid': sid, 'bsid': bsid, 'nslab': len(slabs), 'nbuild': bid,
		'maxf': maxf, 'maxf0': maxf0, 'bbox': (x0, x0 + X, z0, z0 + Z), 'geo': geo, 'nxz': (nx, nz),
		'segs': np.array(segs, dtype=np.float32).reshape(-1, 6), 'blocks': blocks}
	res['pkey'] = (comp.path,) + pkey                         # sin el paso de Drift: encuadre y luz no cambian con él
	while len(lc) >= 3:
		lc.pop(next(iter(lc)))
	lc[key] = res
	return res


def nvol(comp):
	"""Volúmenes que se dibujan (sin las losas de las manzanas con Streets Off: van al principio)."""
	L = layout(comp)
	return len(L['vol'])


def first_vol(comp):
	return 0 if comp.par.Streets.eval() else layout(comp)['nslab']


def draw_count(comp):
	return max(0, nvol(comp) - first_vol(comp))


def vol_extra(L):
	if L.get('_exk') == L['key']:
		return L['_ex']
	e = _vol_extra(L)
	L['_ex'], L['_exk'] = e, L['key']
	return e


def _vol_extra(L):
	"""Tercer texel por volumen: (arriba del todo, manzana, centro x, centro z del edificio). Arriba = ningún otro
	volumen del mismo edificio empieza donde acaba este (lo que crece con Grow, fase 4); azoteas, siempre."""
	v = L['vol']
	n = len(v)
	e = np.zeros((n, 4), dtype=np.float32)
	blk = L.get('blk')
	if blk is not None and len(blk) == n:
		e[:, 1] = blk
	bid = v[:, 7].astype(np.int64)
	kind = v[:, 6]
	bld = (kind < 0.5) & (bid >= 0)
	if bld.any():
		nb = int(bid[bld].max()) + 1
		x0 = np.full(nb, 1e9); x1 = np.full(nb, -1e9); z0 = np.full(nb, 1e9); z1 = np.full(nb, -1e9)
		ib = bid[bld]
		np.minimum.at(x0, ib, v[bld, 0]); np.maximum.at(x1, ib, v[bld, 0] + v[bld, 2])
		np.minimum.at(z0, ib, v[bld, 1]); np.maximum.at(z1, ib, v[bld, 1] + v[bld, 3])
		has = (kind != 1.0) & (bid >= 0) & (bid < nb)
		e[has, 2] = ((x0 + x1) * 0.5)[bid[has]]
		e[has, 3] = ((z0 + z1) * 0.5)[bid[has]]
		ks = bid[bld] * 100000 + np.round(v[bld, 4] * 100).astype(np.int64)     # empieza (edificio, planta)
		ke = bid[bld] * 100000 + np.round(v[bld, 5] * 100).astype(np.int64)     # acaba
		e[np.nonzero(bld)[0], 0] = np.where(np.isin(ke, ks), 0.0, 1.0)
	e[kind > 1.5, 0] = 1.0
	sl = kind == 1.0
	e[sl, 2] = v[sl, 0] + v[sl, 2] * 0.5
	e[sl, 3] = v[sl, 1] + v[sl, 3] * 0.5
	return e


def cook_vol(scriptOp):
	"""vol_tex: 5 filas de texels por cada TEXW volúmenes: (x, z, ancho, fondo), (f0, f1, tipo, edificio),
	(arriba, manzana, centro x, centro z del edificio), (id estable, 0, 0, 0) y (chaflán de las 4 esquinas)."""
	comp = scriptOp.parent()
	L = layout(comp)
	v = L['vol']
	ex = vol_extra(L)
	sid = L.get('sid')
	n = max(1, len(v))
	rows = -(-n // TEXW)
	ch = L.get('ch')
	a = np.zeros((rows * 5, TEXW, 4), dtype=np.float32)
	for k in range(rows):
		blk = v[k * TEXW:(k + 1) * TEXW]
		a[k * 5, :len(blk)] = blk[:, 0:4]
		a[k * 5 + 1, :len(blk)] = blk[:, 4:8]
		a[k * 5 + 2, :len(blk)] = ex[k * TEXW:(k + 1) * TEXW]
		if sid is not None and len(sid) == len(v):
			a[k * 5 + 3, :len(blk), 0] = sid[k * TEXW:(k + 1) * TEXW]
		if ch is not None and len(ch) == len(v):
			a[k * 5 + 4, :len(blk)] = ch[k * TEXW:(k + 1) * TEXW]
	scriptOp.copyNumpyArray(a)


# ---- cámara ----
def orbit_deg(comp):
	"""Giro de la cámara (°): Orbit Speed integrado (null_orbit, build4) + Swing a tempo (sin con los beats)."""
	d = 0.0
	o = comp.op('null_orbit')
	if o is not None and o.numChans:
		d += float(o[0].eval())
	A = float(comp.par.Orbitswing.eval())
	if A > 0.0:
		n = comp.op('null_beats')
		b = float(n[0].eval()) if n is not None and n.numChans else 0.0
		d += A * math.sin(2.0 * math.pi * b / max(float(comp.par.Swingevery.eval()), 1e-3))
	return d


def view_angles(comp):
	v = comp.par.View.eval()
	if v == 'isometric':
		return 45.0 + float(comp.par.Isorotate.eval()), math.degrees(math.atan(1.0 / math.sqrt(2.0)))   # 35,264°
	if v == 'skyline':
		return float(comp.par.Azimuth.eval()), 0.0
	return float(comp.par.Azimuth.eval()), float(comp.par.Elevation.eval())


def cam(comp):
	"""Cámara que encuadra la ciudad entera (Zoom 1) desde Azimuth / Elevation; Pan en fracciones de la ciudad."""
	L = layout(comp)
	az, el = view_angles(comp)
	w, h = out_size(comp)
	p = comp.par
	persp = p.View.eval() == 'perspective'
	base = p.Curb.eval() if p.Streets.eval() else 0.0
	top = base + L.get('maxf0', L['maxf']) * p.Floorheight.eval()
	orb = orbit_deg(comp)
	key = (L.get('pkey', L['key']), az, el, w, h, persp, top, p.Fov.eval(), p.Zoom.eval(), p.Panx.eval(), p.Pany.eval(), orb)
	c = _cache.get(comp.path + '#cam')
	if c is not None and c['key'] == key:
		return c
	a, e = math.radians(az), math.radians(el)
	d = np.array([math.sin(a) * math.cos(e), math.sin(e), math.cos(a) * math.cos(e)])   # de la ciudad a la cámara
	fwd = -d
	right = np.array([math.cos(a), 0.0, -math.sin(a)])
	up = np.cross(right, fwd)
	x0, x1, z0, z1 = L['bbox']
	pts = np.array([[x, y, z] for x in (x0, x1) for y in (0.0, top) for z in (z0, z1)])
	ctr = pts.mean(axis=0)
	q = pts - ctr
	px, py = q @ right, q @ up
	cx, cy = (px.max() + px.min()) * 0.5, (py.max() + py.min()) * 0.5
	ex, ey = px.max() - px.min(), py.max() - py.min()
	aspect = w / max(h, 1)
	zoom = max(p.Zoom.eval(), 0.01)
	ow = max(ex, ey * aspect) * 1.06 / zoom
	R = float(np.linalg.norm(q, axis=1).max()) + 1.0
	ux, uy = max(ex, ow) * 0.5, max(ey, ow / aspect) * 0.5        # Pan: medio cuadro o media ciudad (lo mayor)
	target = ctr + right * cx + up * cy + right * (p.Panx.eval() * ux) + up * (p.Pany.eval() * uy)
	if persp:
		hf = math.radians(p.Fov.eval())
		vf = 2.0 * math.atan(math.tan(hf * 0.5) / aspect)
		# la distancia mínima a la que cada esquina cabe en el cuadro (respecto al centro encuadrado), × 1 / Zoom
		qc = pts - (ctr + right * cx + up * cy)
		dz = qc @ d
		need = np.maximum(dz + np.abs(qc @ right) / math.tan(hf * 0.5), dz + np.abs(qc @ up) / math.tan(vf * 0.5))
		dist = float(need.max()) * 1.04 / zoom
		near, far = max(0.1, (dist - R) * 0.5), dist + R * 2.0
	else:
		dist = R * 2.0 + 10.0
		near, far = 1.0, dist + R * 2.0
	if orb != 0.0:                                            # Orbit / Swing: el encuadre de az y el giro alrededor del centro
		ca, sa = math.cos(math.radians(orb)), math.sin(math.radians(orb))
		def _ry(v):
			return np.array([v[0] * ca + v[2] * sa, v[1], -v[0] * sa + v[2] * ca])
		target = ctr + _ry(target - ctr)
		d = _ry(d)
		fwd = -d
		az = az + orb
	pos = target + d * dist
	c = {'key': key, 'pos': [float(v) for v in pos], 'rx': -el, 'ry': az, 'ow': ow, 'near': near, 'far': far,
		'persp': persp, 'fwd': [float(v) for v in fwd], 'size': R}
	_cache[comp.path + '#cam'] = c
	return c


def light(comp, i):
	a, e = math.radians(comp.par.Lightazimuth.eval()), math.radians(comp.par.Lightelevation.eval())
	return (math.sin(a) * math.cos(e), math.sin(e), math.cos(a) * math.cos(e))[i]


def bias(comp):
	"""Sesgo de las aristas hacia la cámara (mundo): proporcional al tamaño de la ciudad."""
	return 0.002 * cam(comp)['size']
'''
ut = make(textDAT, 'util', -775, 600)
ut.par.language = 'python'
_old = ut.text
_j = _old.find(chr(10) + '# ---- fase ')                   # conserva las secciones de los builds siguientes (cada uno
ut.text = UTIL.rstrip() + chr(10) * 3 + (_old[_j + 1:] if _j >= 0 else '')   # sustituye después la suya): sin errores
U = "op('util').module."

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

# ---------------------------------------------------------------------------
# 3. Textura de volúmenes (solo cocina al cambiar el plano)
# ---------------------------------------------------------------------------
VOLCB = '''# vol_tex: plano → textura (lo calcula util)
def onSetupParameters(scriptOp):
	return


def onPulse(par):
	return


def onCook(scriptOp):
	op('util').module.cook_vol(scriptOp)
	return
'''
vcb = make(textDAT, 'vol_script', -775, 300)
vcb.par.language = 'python'
vcb.text = VOLCB
vt = make(scriptTOP, 'vol_tex', -600, 300)
setpar(vt, 'callbacks', vcb.name)
setpar(vt, 'format', 'rgba32float')
setpar(vt, 'filtertype', 'nearest')
for d in list(vt.docked):
	if d is not vcb:
		d.destroy()

# ---------------------------------------------------------------------------
# 4. Materiales
# ---------------------------------------------------------------------------
COMMON = '''
uniform sampler2D sVol;
uniform vec4 uCity;     // x = primer volumen, y = Floor Height, z = bordillo (Curb, 0 sin calles), w = nº a dibujar
const int TEXW = 1024;
// volumen i: caja lo..hi en el mundo; info = (planta inicial, planta final, tipo 0 edificio / 1 losa, base y)
void VolBox(int i, out vec3 lo, out vec3 hi, out vec4 info)
{
	ivec2 t = ivec2(i % TEXW, (i / TEXW) * 5);
	vec4 a = texelFetch(sVol, t, 0);
	vec4 b = texelFetch(sVol, t + ivec2(0, 1), 0);
	float slab = b.z;
	float base = slab > 0.5 ? 0.0 : uCity.z;
	float y0 = slab > 0.5 ? 0.0 : base + b.x * uCity.y;
	float y1 = slab > 0.5 ? uCity.z : base + b.y * uCity.y;
	lo = vec3(a.x, y0, a.y);
	hi = vec3(a.x + a.z, max(y1, y0 + 0.001), a.y + a.w);
	info = vec4(b.x, b.y, slab, base);
}
'''
FILL_V = '''// fill_mat (vertex): una instancia = un volumen; la caja 0..1 del molde se estira a su sitio
out vec3 vW;
out vec4 vInfo;
''' + COMMON + '''
void main()
{
	int i = TDInstanceID() + int(uCity.x + 0.5);
	vec3 lo, hi;
	vec4 info;
	VolBox(i, lo, hi, info);
	if (TDInstanceID() >= int(uCity.w + 0.5))
	{
		gl_Position = vec4(2.0, 2.0, 2.0, 1.0);
		vW = vec3(0.0);
		vInfo = vec4(0.0);
		return;
	}
	vec3 p = mix(lo, hi, TDPos());
	vW = p;
	vInfo = info;
	gl_Position = uTDMats[TDCameraIndex()].proj * (uTDMats[TDCameraIndex()].cam * vec4(p, 1.0));
}
'''
FILL_P = '''// fill_mat (pixel): Line (papel) / Shaded (tono por la luz) + líneas de planta en px; premultiplicado
uniform vec4 uCity;
uniform vec4 uStyle;    // x = estilo (0 line, 1 shaded), y = Floor Lines, z = ancho de las líneas de planta (px)
uniform vec4 uPaper;
uniform vec4 uShade;
uniform vec4 uLineCol;
uniform vec4 uLight;    // xyz = hacia la luz (mundo)
uniform vec4 uCamFwd;   // xyz = dirección de la cámara (mundo)
in vec3 vW;
in vec4 vInfo;
out vec4 fragColor;
void main()
{
	TDCheckDiscard();
	vec3 N = normalize(cross(dFdx(vW), dFdy(vW)));          // cara plana; las derivadas, fuera de ramas
	if (dot(N, uCamFwd.xyz) > 0.0) N = -N;
	float fy = (vW.y - vInfo.w) / max(uCity.y, 1e-4);        // planta (continua) desde la base
	float fw = fwidth(fy);
	vec4 c = uPaper;
	if (uStyle.x > 0.5)
		c = mix(uShade, uPaper, clamp(dot(N, normalize(uLight.xyz)) * 0.5 + 0.5, 0.0, 1.0));
	c = vec4(c.rgb * c.a, c.a);
	bool side = abs(N.y) < 0.5;
	if (uStyle.y > 0.5 && side && vInfo.z < 0.5 && fw > 1e-6 && fy > vInfo.x + 0.3 && fy < vInfo.y - 0.3)
	{
		float dd = abs(fract(fy + 0.5) - 0.5) / fw;
		float a = clamp(uStyle.z * 0.5 - dd + 0.5, 0.0, 1.0) * uLineCol.a;
		c = vec4(uLineCol.rgb * a, a) + c * (1.0 - a);
	}
	fragColor = TDOutputSwizzle(c);
}
'''
EDGE_V = '''// edges_mat (vertex): una instancia = una arista de un volumen (12 por caja); la tira se ensancha en px
uniform vec4 uEdge;     // x = ancho (px), y = sesgo hacia la cámara (mundo)
uniform vec4 uRes;
out vec2 vData;         // x = px de través (con signo), y = medio ancho
''' + COMMON + '''
vec2 toPx(vec4 c) { return c.xy / c.w * uRes.xy * 0.5; }
void main()
{
	int inst = TDInstanceID();
	int i = inst / 12 + int(uCity.x + 0.5);
	int e = inst % 12;
	if (inst / 12 >= int(uCity.w + 0.5))
	{
		gl_Position = vec4(2.0, 2.0, 2.0, 1.0);
		vData = vec2(0.0);
		return;
	}
	vec3 lo, hi;
	vec4 info;
	VolBox(i, lo, hi, info);
	int ax = e / 4, k = e % 4;
	vec2 b = vec2(float(k & 1), float(k >> 1));
	vec3 c0 = ax == 0 ? vec3(0.0, b.x, b.y) : ax == 1 ? vec3(b.x, 0.0, b.y) : vec3(b.x, b.y, 0.0);
	vec3 c1 = ax == 0 ? vec3(1.0, b.x, b.y) : ax == 1 ? vec3(b.x, 1.0, b.y) : vec3(b.x, b.y, 1.0);
	mat4 C = uTDMats[TDCameraIndex()].cam, Pm = uTDMats[TDCameraIndex()].proj;
	vec4 va = C * vec4(mix(lo, hi, c0), 1.0);
	vec4 vb = C * vec4(mix(lo, hi, c1), 1.0);
	bool ortho = Pm[3][3] > 0.5;
	va.xyz += (ortho ? vec3(0.0, 0.0, 1.0) : normalize(-va.xyz)) * uEdge.y;    // sesgo en el espacio de la cámara
	vb.xyz += (ortho ? vec3(0.0, 0.0, 1.0) : normalize(-vb.xyz)) * uEdge.y;
	vec4 ca = Pm * va;
	vec4 cb = Pm * vb;
	vec3 P0 = TDPos();
	float u = clamp(P0.x + 0.5, 0.0, 1.0);
	float sd = P0.y > 0.0 ? 1.0 : -1.0;
	vec2 dir = toPx(cb) - toPx(ca);
	dir = dot(dir, dir) > 1e-8 ? normalize(dir) : vec2(1.0, 0.0);
	float hw = uEdge.x * 0.5 + 1.0;                          // +1 px de borde suave
	vec4 p = mix(ca, cb, u);
	vec2 off = vec2(-dir.y, dir.x) * sd * hw + dir * (u * 2.0 - 1.0) * hw * 0.5;   // ancho + media tapa en los extremos
	p.xy += off / (uRes.xy * 0.5) * p.w;
	gl_Position = p;
	vData = vec2(sd * hw, hw);
}
'''
EDGE_P = '''// edges_mat (pixel): borde suave de 1 px; premultiplicado
uniform vec4 uEdge;
uniform vec4 uLineCol;
in vec2 vData;
out vec4 fragColor;
void main()
{
	TDCheckDiscard();
	float a = clamp(vData.y - abs(vData.x), 0.0, 1.0);
	a = clamp(min(a, uEdge.x), 0.0, 1.0) * uLineCol.a;      // líneas de menos de 1 px: más tenues, no más finas
	if (a < 0.002) discard;
	fragColor = TDOutputSwizzle(vec4(uLineCol.rgb * a, a));
}
'''

def material(name, vtext, ptext, x, y):
	v = shader(name + '_vertex', vtext, x, y + 150)
	p = shader(name + '_pixel', ptext, x + 175, y + 150)
	m = make(glslMAT, name, x, y)
	setpar(m, 'vdat', v.name)
	setpar(m, 'pdat', p.name)
	setpar(m, 'blending', True)
	setpar(m, 'srcblend', 'one')
	setpar(m, 'destblend', 'omsa')
	setpar(m, 'cullface', 'neither')
	for d in list(m.docked):
		if d not in (v, p):
			d.destroy()
	return m

CITY = (U + 'first_vol(parent())', P + 'Floorheight', "%sCurb.eval() if %sStreets.eval() else 0.0" % (P, P),
	U + 'draw_count(parent())')
LCOL = tuple(P + 'Linecolor' + c for c in 'rgba')
RES = (U + 'out_size(parent())[0]', U + 'out_size(parent())[1]')
fm = material('fill_mat', FILL_V, FILL_P, -425, 600)
samplers(fm, [('sVol', 'vol_tex')])
uniforms(fm, [
	('uCity', CITY),
	('uStyle', ("%r.index(%sStyle.eval())" % (STYLES, P), 'float(%sFloorlines)' % P, P + 'Floorlinewidth')),
	('uPaper', tuple(P + 'Papercolor' + c for c in 'rgba')),
	('uShade', tuple(P + 'Shadecolor' + c for c in 'rgba')),
	('uLineCol', LCOL),
	('uLight', tuple(U + 'light(parent(), %d)' % k for k in range(3))),
	('uCamFwd', tuple(U + "cam(parent())['fwd'][%d]" % k for k in range(3))),
])
em = material('edges_mat', EDGE_V, EDGE_P, -75, 600)
samplers(em, [('sVol', 'vol_tex')])
uniforms(em, [
	('uCity', CITY),
	('uEdge', (P + 'Linewidth', U + 'bias(parent())')),
	('uRes', RES),
	('uLineCol', LCOL),
])
setpar(em, 'depthwriting', False)
setpar(em, 'depthtest', True)

# ---------------------------------------------------------------------------
# 5. Geometría instanciada (moldes que solo cocinan una vez)
# ---------------------------------------------------------------------------
fg = make(geometryCOMP, 'fill_geo', -425, 0)
for o in list(fg.children):
	if o.name != 'box':
		o.destroy()
bx = make(boxSOP, 'box', 0, 0, fg)
for n_, v in (('sizex', 1.0), ('sizey', 1.0), ('sizez', 1.0), ('tx', 0.5), ('ty', 0.5), ('tz', 0.5)):
	setpar(bx, n_, v)
bx.render = bx.display = True
setpar(fg, 'material', 'fill_mat')
setpar(fg, 'instancing', True)
setpar(fg, 'instancecountmode', 'manual')
setexpr(fg, 'numinstances', 'max(1, %sdraw_count(parent()))' % U)
setpar(fg, 'drawpriority', 1)                              # el número más alto se dibuja antes

eg = make(geometryCOMP, 'edges_geo', -75, 0)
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
setexpr(eg, 'numinstances', 'max(1, 12 * %sdraw_count(parent()))' % U)
setpar(eg, 'drawpriority', 0)

# ---------------------------------------------------------------------------
# 6. Cámara y render
# ---------------------------------------------------------------------------
cam = make(cameraCOMP, 'cam1', 275, 150)
CM = U + 'cam(parent())'
for k, n_ in enumerate(('tx', 'ty', 'tz')):
	setexpr(cam, n_, "%s['pos'][%d]" % (CM, k))
setpar(cam, 'rord', 'xyz')                                 # primero X (inclinación), luego Y (azimut)
setexpr(cam, 'rx', "%s['rx']" % CM)
setexpr(cam, 'ry', "%s['ry']" % CM)
setpar(cam, 'rz', 0.0)
setexpr(cam, 'projection', "'perspective' if %s['persp'] else 'ortho'" % CM)
setexpr(cam, 'fov', P + 'Fov')
setexpr(cam, 'orthowidth', "%s['ow']" % CM)
setexpr(cam, 'near', "%s['near']" % CM)
setexpr(cam, 'far', "%s['far']" % CM)
rd = make(renderTOP, 'render1', 450, 0)
setpar(rd, 'geometry', 'fill_geo edges_geo')
setpar(rd, 'camera', 'cam1')
setpar(rd, 'lights', '')
for c_ in 'rgb':
	setexpr(rd, 'bgcolor' + c_, '%sBgcolor%s * %sBgcolora' % (P, c_, P))   # premultiplicado
setexpr(rd, 'bgcolora', P + 'Bgcolora')
setpar(rd, 'outputresolution', 'custom')
setexpr(rd, 'resolutionw', RES[0])
setexpr(rd, 'resolutionh', RES[1])
setexpr(rd, 'antialias', P + 'Antialias')
setpar(rd, 'format', 'rgba16float')
no = make(nullTOP, 'null_out', 625, 0)
no.inputConnectors[0].connect(rd)
o1 = make(outTOP, 'out1', 800, 0)
o1.inputConnectors[0].connect(no)
o1.par.label = 'city'
comp.par.opviewer = './null_out'
print('build1: hecho')
