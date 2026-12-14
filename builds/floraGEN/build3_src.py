# floraGEN — build3: tipos de flor, centros y capullos (fase 3). Ejecutar DENTRO del COMP después de build2. Idempotente.
# build3.py se monta desde build3_src.py + geo_script.py con assemble.py.
#
#   Flowers: Type (Simple, Daisy, Pompom, Thistle, Globe, Bell, Mixed), Center (Dots, Rings, Plain, Stamens) y Buds.
#   Leaves: formas Monstera (seno, cortes y agujeros), Lobed, Palmate, Fern y Mixed.
#   Ground: Rectangle y Circle (un plano que no tapa las raíces), Depth, Detail (Hatch / Stipple) y Ground Color.
#   Roots (página nueva): raíces que cuelgan bajo cada tallo, con ramas; Root Color.
#   geo_script: la versión con los tipos nuevos (con Simple / Dots / Buds 0 la planta es la de la fase 2).
#   Shaders (parches sobre los de build2): tallos sueltos (filamentos, estambres) y puntos (cabezas, cuentas, anteras)
#   con el color del pétalo o del centro; centros de anillos o lisos; los filamentos se recogen antes al marchitarse.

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

def setexpr(o, name, expr):
	p = getattr(o.par, name, None)
	if p is None:
		print('build3: AVISO, {} no tiene par {}'.format(o.path, name))
		return
	p.expr = expr
	p.mode = ParMode.EXPRESSION

def page(name):
	for pg in comp.customPages:
		if pg.name == name:
			return pg
	return comp.appendCustomPage(name)

# ---------------------------------------------------------------------------
# 1. Parámetros (página Flowers)
# ---------------------------------------------------------------------------
NEW = ('Flowertype', 'Centerstyle', 'Buds')
saved = {}
for n in NEW:
	p = getattr(comp.par, n, None)
	if p is not None:
		saved[n] = (p.mode, p.expr, p.val)
		p.destroy()

pf = page('Flowers')
TYPES = ['simple', 'daisy', 'pompom', 'thistle', 'globe', 'bell', 'mixed']
p = pf.appendMenu('Flowertype', label='Type')[0]
p.menuNames, p.menuLabels = TYPES, ['Simple', 'Daisy', 'Pompom', 'Thistle', 'Globe', 'Bell', 'Mixed']
p.default = p.val = 'simple'
p = pf.appendMenu('Centerstyle', label='Center')[0]
p.menuNames, p.menuLabels = ['dots', 'rings', 'plain', 'stamens'], ['Dots', 'Rings', 'Plain', 'Stamens']
p.default = p.val = 'dots'
p = pf.appendInt('Buds', label='Buds')[0]
p.default = p.val = 0
p.normMin, p.normMax, p.min, p.max = 0, 8, 0, 16
p.clampMin, p.clampMax = True, True

for n, (mode, expr, val) in saved.items():
	p = comp.par[n]
	try:
		if mode == ParMode.EXPRESSION:
			p.expr, p.mode = expr, mode
		elif p.isMenu and str(val) not in p.menuNames:
			print('restore: %s=%r ya no es válido' % (n, val))
		else:
			p.val = str(val) if p.isMenu else val
	except Exception as e:
		print('restore: AVISO', n, e)

order = []
for q in pf.pars:
	if q.tupletName not in order and q.tupletName not in NEW:
		order.append(q.tupletName)
order.insert(order.index('Flowers') + 1, 'Flowertype')
order.insert(order.index('Centersize') + 1, 'Centerstyle')
order.append('Buds')
pf.sort(*order)
# Leaves: formas nuevas al final del menú (los valores guardados no cambian)
def extend_menu(par, names, labels):
	v = par.eval()
	par.menuNames, par.menuLabels = names, labels
	par.val = v

extend_menu(comp.par.Leafshape,
			['oval', 'lance', 'round', 'heart', 'blade', 'clover3', 'clover4', 'monstera', 'lobed', 'palmate', 'fern', 'mixed'],
			['Oval', 'Lance', 'Round', 'Heart', 'Blade', 'Clover 3', 'Clover 4', 'Monstera', 'Lobed', 'Palmate', 'Fern', 'Mixed'])
extend_menu(comp.par.Ground, ['none', 'line', 'rectangle', 'circle'], ['None', 'Line', 'Rectangle', 'Circle'])

GNEW = ('Grounddepth', 'Grounddetail', 'Groundcolor')
RPAGE = 'Roots'
saved2 = {}
def tup(name):
	"""Los pars de una tupla por su nombre (Groundcolor → r, g, b, a), o None."""
	for q_ in comp.customPars:
		if q_.tupletName == name:
			return q_.tuplet
	return None

for n in GNEW:
	q = tup(n)
	if q is not None:
		for t in q:
			saved2[t.name] = (t.mode, t.expr, t.val)
		try:
			q[0].destroy()
		except Exception:
			pass
for pg_ in list(comp.customPages):
	if pg_.name == RPAGE:
		for q in pg_.pars:
			saved2[q.name] = (q.mode, q.expr, q.val)
		pg_.destroy()

def num(pg, name, label, default, lo, hi, clamp=(True, False), kind='Float'):
	q = (pg.appendInt if kind == 'Int' else pg.appendFloat)(name, label=label)[0]
	q.default = q.val = default
	q.normMin, q.normMax = lo, hi
	q.min, q.max = lo, hi
	q.clampMin, q.clampMax = clamp
	return q

def rgb(pg, name, label, vals, alpha=False):
	tp = (pg.appendRGBA if alpha else pg.appendRGB)(name, label=label)
	for t, v in zip(tp, vals):
		t.default = t.val = v
	return tp

pgg = page('Ground')
num(pgg, 'Grounddepth', 'Depth (Rectangle)', 0.6, 0.1, 1.5, (True, False))
q = pgg.appendMenu('Grounddetail', label='Detail')[0]
q.menuNames, q.menuLabels = ['none', 'hatch', 'stipple'], ['None', 'Hatch', 'Stipple']
q.default = q.val = 'stipple'
rgb(pgg, 'Groundcolor', 'Ground Color (Fill)', (0.62, 0.52, 0.36, 1.0), alpha=True)
comp.par.Grounddepth.enableExpr = "me.par.Ground.eval() == 'rectangle'"
comp.par.Grounddetail.enableExpr = "me.par.Ground.eval() in ('rectangle', 'circle')"
for t in tup('Groundcolor'):
	t.enableExpr = "me.par.Ground.eval() in ('rectangle', 'circle')"

pr = comp.appendCustomPage(RPAGE)
q = pr.appendToggle('Roots', label='Roots')[0]
q.default = q.val = False
num(pr, 'Rootcount', 'Roots per Stem', 3, 1, 8, (True, True), 'Int')
num(pr, 'Rootdepth', 'Depth', 0.5, 0.05, 1.5, (True, False))
num(pr, 'Rootspread', 'Spread', 1.0, 0, 2, (True, False))
num(pr, 'Rootbranches', 'Branches', 0.5, 0, 1, (True, True))
num(pr, 'Rootwidth', 'Width', 1.0, 0.2, 3, (True, False))
rgb(pr, 'Rootcolor', 'Root Color (Fill)', (0.78, 0.68, 0.52))
for q in pr.pars:
	if q.name != 'Roots':
		q.enableExpr = "me.par.Roots.eval()"
for n, (mode, expr, val) in saved2.items():
	q = getattr(comp.par, n, None)
	if q is None:
		continue
	try:
		if mode == ParMode.EXPRESSION:
			q.expr, q.mode = expr, mode
		elif q.isMenu and str(val) not in q.menuNames:
			print('restore: %s=%r ya no es válido' % (n, val))
		else:
			q.val = str(val) if q.isMenu else val
	except Exception as e:
		print('restore: AVISO', n, e)
# Roots detrás de Ground
names = [pg_.name for pg_ in comp.customPages]
if 'Ground' in names:
	try:
		comp.sortCustomPages(*([n for n in names if n != RPAGE][:names.index('Ground') + 1] + [RPAGE] +
							   [n for n in names if n != RPAGE][names.index('Ground') + 1:]))
	except Exception as e:
		print('build3: AVISO, orden de páginas', e)

# Cup y Petal Shape solo cuentan en las que tienen pétalos sueltos
comp.par.Cup.enableExpr = "me.par.Flowertype.eval() in ('simple', 'daisy', 'mixed')"
comp.par.Petalshape.enableExpr = "me.par.Flowertype.eval() in ('simple', 'bell', 'mixed')"
comp.par.Centerstyle.enableExpr = "me.par.Flowertype.eval() in ('simple', 'daisy', 'mixed')"

# ---------------------------------------------------------------------------
# 2. Generador
# ---------------------------------------------------------------------------
GEO = '''__GEO_SCRIPT__'''
comp.op('geo_script').text = GEO

# ---------------------------------------------------------------------------
# 3. Parches de los shaders (sobre los de build2; se comprueba que cada uno entra una vez)
# ---------------------------------------------------------------------------
def patch(dat, pairs):
	t = dat.text
	for old, new in pairs:
		if new in t:
			continue
		if t.count(old) != 1:
			print('build3: AVISO, no encuentro en %s: %s' % (dat.name, old[:60]))
			continue
		t = t.replace(old, new)
	dat.text = t

patch(comp.op('caps_vertex'), [
	("	float g = uGrow.x * (1.0 - clamp((uGrow.z - 0.55) / 0.45, 0.0, 1.0));",
	 "	// filamentos y puntos (material 1 y 2) se recogen ya al empezar a marchitarse; el tallo, en la segunda mitad\n"
	 "	bool part = D.z > 0.5 && D.z < 2.5;\n"
	 "	float g = uGrow.x * (1.0 - (part ? clamp(uGrow.z / 0.6, 0.0, 1.0) : clamp((uGrow.z - 0.55) / 0.45, 0.0, 1.0)));"),
	("		B = mix(A, B, f);\n",
	 "		B = mix(A, B, f);\n"
	 "		if (kind == 1) { A.w *= f; B.w = A.w; }   // punto: crece de radio\n"),
])
patch(comp.op('caps_pixel'), [
	("uniform vec4 uStemFill;   // relleno premultiplicado (papel en Line, color del tallo en Fill)\n",
	 "uniform vec4 uStemFill;   // relleno premultiplicado (papel en Line, color del tallo en Fill)\n"
	 "uniform vec4 uPetalFill;  // material 1 (filamentos, cabezas, cuentas)\n"
	 "uniform vec4 uCenterFill; // material 2 (anteras)\n"
	 "uniform vec4 uMatInk;     // línea del material 1 (tinta en Line, pétalo oscurecido en Fill)\n"
	 "uniform vec4 uRootFill;   // material 4 (raíces)\n"),
	("	vec4 ic = vec4(uInk.rgb * uInk.a, uInk.a);\n	vec4 c = mix(uStemFill, ic, ink) * cov * uGrow.w;",
	 "	bool m1 = vInfo.x > 0.5 && vInfo.x < 1.5, m2 = vInfo.x > 1.5 && vInfo.x < 2.5, m4 = vInfo.x > 3.5;\n"
	 "	vec4 ic = m1 ? uMatInk : vec4(uInk.rgb * uInk.a, uInk.a);\n"
	 "	vec4 fc = m1 ? uPetalFill : (m2 ? uCenterFill : (m4 ? uRootFill : uStemFill));\n"
	 "	vec4 c = mix(fc, ic, ink) * cov * uGrow.w;"),
])
patch(comp.op('cards_vertex'), [
	("	float wc = clamp((uGrow.z - 0.45 * seed) * 2.2, 0.0, 1.0);",
	 "	float wc = cls == 3 ? 0.0 : clamp((uGrow.z - 0.45 * seed) * 2.2, 0.0, 1.0);   // el suelo no se marchita"),
	("		su = sv = lp * (1.0 + 0.12 * uBloom.x);",
	 "		su = sv = cls == 3 ? 1.0 : lp * (1.0 + 0.12 * uBloom.x);"),
	("	float s = mix(-0.08, 1.08, P0.x + 0.5);",
	 "	float s = mix(abs(T0.w - 7.0) < 0.5 ? -0.3 : -0.08, 1.08, P0.x + 0.5);   // monstera: lóbulos bajo el pecíolo"),
])
patch(comp.op('cards_pixel'), [
	("	if (sh == 4) return pow(1.0 - x, 0.7)",
	 "	if (sh == 7) return sqrt(max(0.0, 1.0 - pow((s - 0.38) / 0.62, 2.0)));\n"
	 "	if (sh == 8) return pow(sin(3.14159 * x), 0.75) * (0.55 + 0.45 * abs(cos(x * 3.14159 * 3.5)));\n"
	 "	if (sh == 4) return pow(1.0 - x, 0.7)"),
	("		f = max(f, max(-s, s - 1.0) * asp);",
	 "		f = max(f, max(sh == 7 ? -s - 0.3 : -s, s - 1.0) * asp);"),
	("			f = max(f, vShape.w * 0.42 - length(vec2((s - 1.0) * asp, t)));\n",
	 "			f = max(f, vShape.w * 0.42 - length(vec2((s - 1.0) * asp, t)));\n"
	 "		if (sh == 7)\n		{\n"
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
	 "		}\n"),
	("		if (dpx > 0.0 || vFade < 0.999 || uGrow.w < 0.999) discard;",
	 "		if (dpx > 0.0 || vFade < 0.999 || uGrow.w < 0.999 || cls == 3) discard;   // el suelo no tapa (raíces)"),
	("	det *= inside;",
	 "	if (cls == 3 && uDetail.w > 0.5)\n	{\n"
	 "		if (uDetail.w < 1.5)\n		{\n"
	 "			// Hatch: rayas cortas de tierra\n"
	 "			float q = t * 14.0;\n"
	 "			float gq = max(length(vec2(dFdx(q), dFdy(q))), 1e-6);\n"
	 "			det = clamp(dw * 0.5 + 0.5 - abs(fract(q + 0.5) - 0.5) / gq, 0.0, 1.0)\n"
	 "				* step(0.45, Hash(floor(q) * 7.0 + floor(s * asp * 2.0 + Hash(floor(q)) * 3.0)))\n"
	 "				* clamp((0.33 - gq) / 0.1, 0.0, 1.0);   // de canto, sin rayado apelmazado\n"
	 "		}\n		else\n		{\n"
	 "			// Stipple: puntos repartidos\n"
	 "			vec2 g2 = vec2(s * asp, t) * 9.0;\n"
	 "			vec2 cl = floor(g2);\n"
	 "			vec2 fr = fract(g2) - 0.5 - (vec2(Hash(cl.x * 13.0 + cl.y), Hash(cl.y * 7.0 + cl.x * 3.0)) - 0.5) * 0.6;\n"
	 "			float gg = max(length(vec2(dFdx(g2.x), dFdy(g2.x))), 1e-6);\n"
	 "			float gy = max(length(vec2(dFdx(g2.y), dFdy(g2.y))), 1e-6);\n"
	 "			det = clamp(0.5 - (length(fr) - 0.07) / max(gg, gy), 0.0, 1.0) * step(0.45, Hash(cl.x * 31.0 + cl.y * 17.0))\n"
	 "				* clamp((0.3 - max(gg, gy)) / 0.1, 0.0, 1.0);\n"
	 "		}\n	}\n"
	 "	det *= inside;"),
	("		vec3 base = cls == 0 ? uLeaf.rgb : (cls == 1 ? uPetal.rgb : uCenter.rgb);",
	 "		vec3 base = cls == 0 ? uLeaf.rgb : (cls == 1 ? uPetal.rgb : (cls == 3 ? uGround.rgb : uCenter.rgb));"),
	("		fill = vec4(base, 1.0);",
	 "		fill = cls == 3 ? vec4(base * uGround.a, uGround.a) : vec4(base, 1.0);"),
	("uniform vec4 uCenter;\n", "uniform vec4 uCenter;\nuniform vec4 uGround;   // suelo (Fill): rgb, alfa\n"),

	("	else if (cls == 2)\n	{\n		vec2 q = vec2((s - 0.5) * 2.0, t);",
	 "	else if (cls == 2 && vShape.w > 1.5)\n	{\n		det = 0.0;   // Plain\n	}\n"
	 "	else if (cls == 2 && vShape.w > 0.5)\n	{\n"
	 "		// Rings: anillos concéntricos\n"
	 "		float rr = length(vec2((s - 0.5) * 2.0, t)) * 4.0;\n"
	 "		float dr = abs(fract(rr + 0.5) - 0.5) / 4.0;\n"
	 "		det = clamp(dw * 0.5 + 0.5 - dr / gt, 0.0, 1.0) * step(rr, 3.6) * step(0.5, rr);\n	}\n"
	 "	else if (cls == 2)\n	{\n		vec2 q = vec2((s - 0.5) * 2.0, t);"),
])

P = 'parent().par.'
def fillc(col):
	return tuple("(%s%s%s if %sStyle.eval() == 'fill' else %sPapercolor%s * %sPapercolora)" % (P, col, c, P, P, c, P) for c in 'rgb') + \
		("(1.0 if %sStyle.eval() == 'fill' else %sPapercolora)" % (P, P),)
MATINK = tuple("(%sPetalcolor%s * 0.55 if %sStyle.eval() == 'fill' else %sInkcolor%s * %sInkcolora)" % (P, c, P, P, c, P) for c in 'rgb') + \
	("(1.0 if %sStyle.eval() == 'fill' else %sInkcolora)" % (P, P),)

def set_uniform(m, uname, exprs):
	idx = None
	for i in range(m.seq.vec.numBlocks):
		if getattr(m.par, 'vec%dname' % i).eval() == uname:
			idx = i
	if idx is None:
		idx = m.seq.vec.numBlocks
		m.seq.vec.numBlocks = idx + 1
		setpar(m, 'vec%dname' % idx, uname)
	for cn, e in zip('xyzw', exprs):
		setexpr(m, 'vec%dvalue%s' % (idx, cn), e)

for name in ('caps_mat', 'caps_depth_mat'):
	m = comp.op(name)
	set_uniform(m, 'uPetalFill', fillc('Petalcolor'))
	set_uniform(m, 'uCenterFill', fillc('Centercolor'))
	set_uniform(m, 'uMatInk', MATINK)
	set_uniform(m, 'uRootFill', fillc('Rootcolor'))
for name in ('cards_mat', 'cards_depth_mat'):
	m = comp.op(name)
	set_uniform(m, 'uGround', tuple(P + 'Groundcolor' + c for c in 'rgba'))
	for i in range(m.seq.vec.numBlocks):
		if getattr(m.par, 'vec%dname' % i).eval() == 'uDetail':
			setexpr(m, 'vec%dvaluew' % i, "['none', 'hatch', 'stipple'].index(%sGrounddetail.eval())" % P)
g = comp.op('geo_data')
g.cook(force=True)
print('build3: OK  caps=%s cards=%s' % (comp.op('geo_info')['caps', 1], comp.op('geo_info')['cards', 1]))
