# floraGEN — build4: estolones, cayados y musgo (fase 4) y monstera nueva. Ejecutar DENTRO del COMP después de build3. Idempotente.
# build4.py se monta desde build4_src.py + geo_script.py con assemble.py.
#
#   Extras (página nueva): Runners (estolones que corren por el suelo y echan plantitas y raicillas en los nudos),
#   Fiddleheads (frondes jóvenes enrolladas en espiral) y Moss (matitas de musgo alrededor de la base, con esporofitos).
#   Monstera: cortes que siguen los nervios y se abren hacia el borde, agujeros alargados en fila junto al nervio,
#   seno estrecho en la base y punta algo más aguda; los nervios van por el centro de cada segmento.
#   geo_script: con Runners / Fiddleheads / Moss a 0 la planta es la de la fase 3.

comp = me.parent()

def setpar(o, name, val):
	p = getattr(o.par, name, None)
	if p is None:
		print('build4: AVISO, {} no tiene par {}'.format(o.path, name))
		return None
	try:
		p.val = val
	except Exception as e:
		print('build4: AVISO, {}.{} = {!r}: {}'.format(o.path, name, val, e))
	return p

# ---------------------------------------------------------------------------
# 1. Parámetros (página Extras)
# ---------------------------------------------------------------------------
XPAGE = 'Extras'
saved = {}
for pg_ in list(comp.customPages):
	if pg_.name == XPAGE:
		for q in pg_.pars:
			saved[q.name] = (q.mode, q.expr, q.val)
		pg_.destroy()

def num(pg, name, label, default, lo, hi, clamp=(True, False), kind='Float'):
	q = (pg.appendInt if kind == 'Int' else pg.appendFloat)(name, label=label)[0]
	q.default = q.val = default
	q.normMin, q.normMax = lo, hi
	q.min, q.max = lo, hi
	q.clampMin, q.clampMax = clamp
	return q

px = comp.appendCustomPage(XPAGE)
num(px, 'Runners', 'Runners', 0, 0, 8, (True, True), 'Int')
num(px, 'Runnerlength', 'Runner Length', 1.0, 0.3, 2.5, (True, False))
q = px.appendToggle('Plantlets', label='Plantlets')[0]
q.default = q.val = True
num(px, 'Fiddleheads', 'Fiddleheads', 0, 0, 8, (True, True), 'Int')
num(px, 'Fiddleheight', 'Fiddle Height', 0.6, 0.1, 1.2, (True, False))
num(px, 'Curl', 'Curl', 0.7, 0, 1, (True, True))
num(px, 'Moss', 'Moss', 0.0, 0, 1, (True, False))
num(px, 'Mossradius', 'Moss Radius', 1.0, 0.2, 2.5, (True, False))
num(px, 'Sporophytes', 'Sporophytes', 0.3, 0, 1, (True, True))
comp.par.Runnerlength.enableExpr = "me.par.Runners.eval() > 0"
comp.par.Plantlets.enableExpr = "me.par.Runners.eval() > 0"
comp.par.Fiddleheight.enableExpr = "me.par.Fiddleheads.eval() > 0"
comp.par.Curl.enableExpr = "me.par.Fiddleheads.eval() > 0"
comp.par.Mossradius.enableExpr = "me.par.Moss.eval() > 0"
comp.par.Sporophytes.enableExpr = "me.par.Moss.eval() > 0"
for n, (mode, expr, val) in saved.items():
	q = getattr(comp.par, n, None)
	if q is None:
		continue
	try:
		if mode == ParMode.EXPRESSION:
			q.expr, q.mode = expr, mode
		else:
			q.val = val
	except Exception as e:
		print('restore: AVISO', n, e)
# Extras detrás de Roots
names = [pg_.name for pg_ in comp.customPages if pg_.name != XPAGE]
at = names.index('Roots') + 1 if 'Roots' in names else len(names)
try:
	comp.sortCustomPages(*(names[:at] + [XPAGE] + names[at:]))
except Exception as e:
	print('build4: AVISO, orden de páginas', e)

# ---------------------------------------------------------------------------
# 2. Generador
# ---------------------------------------------------------------------------
GEO = '''__GEO_SCRIPT__'''
comp.op('geo_script').text = GEO

# ---------------------------------------------------------------------------
# 3. Monstera nueva (sustituye la de build3 en cards_pixel)
# ---------------------------------------------------------------------------
OLD_W = "	if (sh == 7) return sqrt(max(0.0, 1.0 - pow((s - 0.38) / 0.62, 2.0)));\n"
NEW_W = "	if (sh == 7) return sqrt(max(0.0, 1.0 - pow((s - 0.4) / 0.6, 2.0))) * (1.0 - 0.3 * clamp((s - 0.55) / 0.45, 0.0, 1.0));\n"
OLD_B = ("		if (sh == 7)\n		{\n"
		 "			// monstera: seno en la base, cortes desde el borde y agujeros junto al nervio\n"
		 "			f = max(f, 0.3 - length(vec2(s * asp, t)));\n"
		 "			float N = 5.0 + floor(vShape.z * 3.0);\n"
		 "			float at = abs(t);\n"
		 "			float q = (s - at * 0.12) * N;\n"
		 "			float ds = abs(fract(q) - 0.5) / N * asp;\n"
		 "			float on = step(0.08, s) * step(s, 0.88);\n"
		 "			float sd = sign(t) * 17.0 + vShape.z * 50.0;\n"
		 "			if (at > 0.42 && on > 0.5 && Hash(floor(q) + sd) > 0.2) f = max(f, 0.03 + 0.08 * (at - 0.42) - ds);\n"
		 "			if (on > 0.5 && Hash(floor(q) * 3.0 + sd) > 0.4) f = max(f, 0.075 - length(vec2(ds, (at - 0.25) * 0.7)));\n"
		 "		}\n")
NEW_B = ("		if (sh == 7)\n		{\n"
		 "			// monstera v2: seno estrecho en la base; cortes por los bordes de cada segmento (siguen los nervios,\n"
		 "			// empiezan a media hoja con punta redonda y se abren hacia el borde); agujeros alargados en fila junto al nervio\n"
		 "			fb = f;\n"
		 "			float at = abs(t);\n"
		 "			f = max(f, max((0.03 - s) * asp * 0.22 - at, 0.02 - length(vec2((s - 0.03) * asp, t))));\n"
		 "			float N = MonN(vShape.z);\n"
		 "			float q = MonQ(s, t, vShape.z);\n"
		 "			float sd = (t > 0.0 ? 17.0 : 41.0) + vShape.z * 50.0;\n"
		 "			float sc = asp * 0.8 / N;\n"
		 "			float kc = floor(q + 0.5), k = floor(q);\n"
		 "			float r0 = 0.36 + 0.2 * Hash(kc + sd);\n"
		 "			if (kc / N > -0.2 && kc / N < 0.86 && Hash(kc * 1.7 + sd) > 0.1)\n"
		 "				f = max(f, 0.015 + 0.12 * max(at - r0, 0.0) - length(vec2(abs(q - kc) * sc, max(r0 - at, 0.0))));\n"
		 "			float r0k = 0.36 + 0.2 * Hash(k + sd);\n"
		 "			float ah = r0k * (0.45 + 0.15 * Hash(k + sd * 3.0)), ha = 0.1 + 0.05 * Hash(k * 5.0 + sd), hb = 0.045;\n"
		 "			if ((k + 0.5) / N > 0.04 && (k + 0.5) / N < 0.8 && Hash(k * 2.3 + sd) > 0.45)\n"
		 "				f = max(f, -SdEllipse(vec2((q - k - 0.5) * sc, at - ah), vec2(hb, ha)));\n"
		 "		}\n")
MONF = ("float MonN(float seed) { return 5.0 + floor(seed * 3.0); }\n"
		"float SdEllipse(vec2 p, vec2 r) { float k0 = length(p / r), k1 = length(p / (r * r)); return k0 * (k0 - 1.0) / max(k1, 1e-6); }\n"
		"// segmentos de la monstera: líneas q = entero suben hacia la punta al alejarse del nervio (como los nervios laterales)\n"
		"float MonQ(float s, float t, float seed)\n{\n"
		"	float at = abs(t);\n"
		"	return (s - 0.15 * at - 0.4 * at * at) * MonN(seed) + 0.07 * sin(at * 6.0 + seed * 20.0) + (t > 0.0 ? 0.0 : 0.37);\n}\n")
HASH = "float Hash(float n) { return fract(sin(n * 12.9898 + 4.1414) * 43758.5453); }\n"
OLD_V = "			float q = (s - abs(t) * 0.28) * n;"
NEW_V = "			float q = sh == 7 ? MonQ(s, t, seed) + 0.5 : (s - abs(t) * 0.28) * n;   // monstera: un nervio por segmento"

# el ancho del píxel de la monstera sale del contorno liso: los cortes y agujeros son saltos de la distancia
OLD_F = "	float f;\n	if (sh == 6)"
NEW_F = "	float f, fb = 0.0;\n	if (sh == 6)"
OLD_G = "	float gf = max(length(vec2(dFdx(f), dFdy(f))), 1e-6);\n"
NEW_G = ("	float gf = max(length(vec2(dFdx(f), dFdy(f))), 1e-6);\n"
		 "	float gb = max(length(vec2(dFdx(fb), dFdy(fb))), 1e-6);\n"
		 "	if (sh == 7) gf = gb;\n")

OLD_H = "				float q2 = (s - abs(t) * 0.5) * n * 5.0;"
NEW_H = "				float q2 = sh == 7 ? (MonQ(s, t, seed) + 0.5) * 4.0 : (s - abs(t) * 0.5) * n * 5.0;"

def replace_once(dat, old, new, mark=None):
	t = dat.text
	if (mark or new) in t:
		return
	if t.count(old) != 1:
		print('build4: AVISO, no encuentro en %s: %s' % (dat.name, old.strip()[:60]))
		return
	dat.text = t.replace(old, new)

for nm in ('cards_pixel',):
	d = comp.op(nm)
	if d is None:
		print('build4: AVISO, falta', nm)
		continue
	replace_once(d, OLD_W, NEW_W)
	replace_once(d, OLD_B, NEW_B)
	replace_once(d, HASH, HASH + MONF, mark='float MonN(')
	replace_once(d, OLD_V, NEW_V)
	replace_once(d, OLD_F, NEW_F)
	replace_once(d, OLD_G, NEW_G)
	replace_once(d, OLD_H, NEW_H)

g = comp.op('geo_data')
g.cook(force=True)
print('build4: OK  caps=%s cards=%s' % (comp.op('geo_info')['caps', 1], comp.op('geo_info')['cards', 1]))
