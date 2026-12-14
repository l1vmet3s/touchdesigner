# floraGEN — build5: jardines, paletas, rellenos y patrones (fase 5). Ejecutar DENTRO del COMP después de build4. Idempotente.
# build5.py se monta desde build5_src.py + geo_script.py con assemble.py.
#
#   Garden (página nueva): varias plantas en fila, rejilla, al azar o en corro, cada una distinta (altura, tallos, giro)
#   y creciendo una detrás de otra; suelo y encuadre comunes.
#   Color (página nueva): paletas de fábrica (Load Palette), segundo color de pétalo y variación por flor y por hoja,
#   rellenos Flat / Gradient / Shaded / Stipple / Watercolor y patrones de pétalo (Spots, Stripes, Edge, Eye) y de
#   hoja (Variegated, Spotted, Midrib).
#   Con Layout Single, Fill Flat, patrones None y variaciones a 0 la imagen es la de la fase 4.

comp = me.parent()
P = 'parent().par.'

def setpar(o, name, val):
	p = getattr(o.par, name, None)
	if p is None:
		print('build5: AVISO, {} no tiene par {}'.format(o.path, name))
		return None
	try:
		p.val = val
	except Exception as e:
		print('build5: AVISO, {}.{} = {!r}: {}'.format(o.path, name, val, e))
	return p

def setexpr(o, name, expr):
	p = getattr(o.par, name, None)
	if p is None:
		print('build5: AVISO, {} no tiene par {}'.format(o.path, name))
		return
	p.expr = expr
	p.mode = ParMode.EXPRESSION

# ---------------------------------------------------------------------------
# 1. Parámetros (páginas Garden y Color)
# ---------------------------------------------------------------------------
GPAGE, CPAGE = 'Garden', 'Color'
saved = {}
for pg_ in list(comp.customPages):
	if pg_.name in (GPAGE, CPAGE):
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

def menu(pg, name, label, names, labels, default):
	q = pg.appendMenu(name, label=label)[0]
	q.menuNames, q.menuLabels = names, labels
	q.default = q.val = default
	return q

def rgb(pg, name, label, vals):
	tp = pg.appendRGB(name, label=label)
	for t, v in zip(tp, vals):
		t.default = t.val = v
	return tp

pg = comp.appendCustomPage(GPAGE)
menu(pg, 'Layout', 'Layout', ['single', 'row', 'grid', 'scatter', 'ring'], ['Single', 'Row', 'Grid', 'Scatter', 'Ring'], 'single')
num(pg, 'Plants', 'Plants', 5, 1, 16, (True, True), 'Int')
num(pg, 'Spacing', 'Spacing', 1.0, 0.2, 3, (True, False))
num(pg, 'Plantvariation', 'Variation', 0.5, 0, 1, (True, True))
num(pg, 'Plantturn', 'Turn', 1.0, 0, 1, (True, True))
menu(pg, 'Groworder', 'Grow Order', ['together', 'random', 'left', 'center'], ['Together', 'Random', 'Left to Right', 'From Center'], 'random')
num(pg, 'Gardenstagger', 'Stagger', 0.4, 0, 1, (True, True))
for q in pg.pars:
	if q.name != 'Layout':
		q.enableExpr = "me.par.Layout.eval() != 'single'"
comp.par.Gardenstagger.enableExpr = "me.par.Layout.eval() != 'single' and me.par.Groworder.eval() != 'together'"

PALS = ['pick', 'botanical', 'meadow', 'wildflower', 'autumn', 'pastel', 'ink', 'blueprint', 'neon']
pc = comp.appendCustomPage(CPAGE)
menu(pc, 'Loadpalette', 'Load Palette', PALS,
	 ['Load…', 'Botanical', 'Meadow', 'Wildflower', 'Autumn', 'Pastel', 'Ink', 'Blueprint', 'Neon'], 'pick')
rgb(pc, 'Petalcolor2', 'Petal Color 2', (0.98, 0.85, 0.4))
num(pc, 'Petalvariation', 'Petal Variation', 0.0, 0, 1, (True, True))
num(pc, 'Leaftint', 'Leaf Variation', 0.0, 0, 1, (True, True))
menu(pc, 'Fill', 'Fill', ['flat', 'gradient', 'shaded', 'stipple', 'watercolor'], ['Flat', 'Gradient', 'Shaded', 'Stipple', 'Watercolor'], 'flat')
num(pc, 'Fillamount', 'Fill Amount', 0.6, 0, 1, (True, True))
menu(pc, 'Petalpattern', 'Petal Pattern', ['none', 'spots', 'stripes', 'edge', 'eye'], ['None', 'Spots', 'Stripes', 'Edge', 'Eye'], 'none')
menu(pc, 'Leafpattern', 'Leaf Pattern', ['none', 'variegated', 'spotted', 'midrib'], ['None', 'Variegated', 'Spotted', 'Midrib'], 'none')
rgb(pc, 'Patterncolor', 'Pattern Color', (0.45, 0.1, 0.35))
num(pc, 'Patternamount', 'Pattern Amount', 1.0, 0, 1, (True, True))
FILL_ONLY = "me.par.Style.eval() == 'fill'"
for n in ('Petalcolor2r', 'Petalvariation', 'Leaftint', 'Petalpattern', 'Leafpattern', 'Patterncolorr', 'Patternamount'):
	getattr(comp.par, n).enableExpr = FILL_ONLY
comp.par.Petalcolor2r.enableExpr = FILL_ONLY + " and me.par.Petalvariation.eval() > 0"
comp.par.Fillamount.enableExpr = "me.par.Fill.eval() != 'flat'"
comp.par.Patterncolorr.enableExpr = FILL_ONLY + " and (me.par.Petalpattern.eval() != 'none' or me.par.Leafpattern.eval() != 'none')"
comp.par.Patternamount.enableExpr = comp.par.Patterncolorr.enableExpr

for n, (mode, expr, val) in saved.items():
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
comp.par.Loadpalette.val = 'pick'

# Garden detrás de Extras; Color detrás de Style
names = [p_.name for p_ in comp.customPages if p_.name not in (GPAGE, CPAGE)]
at = names.index('Extras') + 1 if 'Extras' in names else len(names)
names = names[:at] + [GPAGE] + names[at:]
at = names.index('Style') + 1 if 'Style' in names else len(names)
names = names[:at] + [CPAGE] + names[at:]
try:
	comp.sortCustomPages(*names)
except Exception as e:
	print('build5: AVISO, orden de páginas', e)

# ---------------------------------------------------------------------------
# 2. Paletas: Load Palette escribe los colores (siguen editables) y vuelve a «Load…»
# ---------------------------------------------------------------------------
PAL_EXEC = '''# palette_exec: Load Palette escribe los colores del panel y vuelve a «Load…» (se puede lanzar desde un pad).
# ink, stem, leaf, petal, petal 2, center, root, ground, paper (Line), pattern
PALETTES = {
	'botanical':  [(0.13, 0.55, 0.24), (0.36, 0.58, 0.3), (0.45, 0.7, 0.35), (0.96, 0.62, 0.78), (0.98, 0.85, 0.4),
				   (0.98, 0.8, 0.25), (0.78, 0.68, 0.52), (0.62, 0.52, 0.36), (0.93, 0.93, 0.91), (0.45, 0.1, 0.35)],
	'meadow':     [(0.08, 0.16, 0.1), (0.4, 0.58, 0.3), (0.42, 0.66, 0.32), (0.97, 0.96, 0.9), (0.99, 0.84, 0.28),
				   (0.96, 0.72, 0.16), (0.76, 0.66, 0.5), (0.55, 0.47, 0.32), (0.95, 0.95, 0.9), (0.55, 0.25, 0.55)],
	'wildflower': [(0.1, 0.1, 0.12), (0.36, 0.5, 0.32), (0.36, 0.56, 0.36), (0.5, 0.38, 0.88), (0.97, 0.38, 0.3),
				   (0.99, 0.82, 0.2), (0.72, 0.62, 0.48), (0.5, 0.42, 0.3), (0.95, 0.94, 0.9), (0.2, 0.12, 0.35)],
	'autumn':     [(0.24, 0.12, 0.06), (0.5, 0.36, 0.2), (0.8, 0.46, 0.15), (0.86, 0.26, 0.14), (0.96, 0.7, 0.2),
				   (0.36, 0.2, 0.1), (0.7, 0.55, 0.4), (0.45, 0.31, 0.2), (0.95, 0.9, 0.82), (0.35, 0.12, 0.06)],
	'pastel':     [(0.36, 0.32, 0.42), (0.6, 0.76, 0.6), (0.7, 0.86, 0.7), (1.0, 0.78, 0.86), (0.78, 0.8, 1.0),
				   (1.0, 0.92, 0.6), (0.86, 0.8, 0.72), (0.86, 0.8, 0.7), (0.97, 0.96, 0.94), (0.9, 0.55, 0.7)],
	'ink':        [(0.05, 0.05, 0.05), (0.97, 0.97, 0.94), (0.97, 0.97, 0.94), (0.97, 0.97, 0.94), (0.88, 0.88, 0.85),
				   (0.97, 0.97, 0.94), (0.97, 0.97, 0.94), (0.9, 0.9, 0.87), (0.97, 0.97, 0.94), (0.05, 0.05, 0.05)],
	'blueprint':  [(0.92, 0.95, 1.0), (0.1, 0.25, 0.6), (0.12, 0.3, 0.68), (0.18, 0.38, 0.78), (0.3, 0.5, 0.9),
				   (0.25, 0.45, 0.85), (0.14, 0.3, 0.66), (0.08, 0.2, 0.5), (0.1, 0.25, 0.6), (0.92, 0.95, 1.0)],
	'neon':       [(0.86, 1.0, 0.18), (0.04, 0.04, 0.04), (0.05, 0.05, 0.05), (1.0, 0.36, 0.96), (0.18, 0.95, 1.0),
				   (0.86, 1.0, 0.18), (0.06, 0.06, 0.06), (0.03, 0.03, 0.03), (0.02, 0.02, 0.02), (0.86, 1.0, 0.18)],
}
PARS = ['Inkcolor', 'Stemcolor', 'Leafcolor', 'Petalcolor', 'Petalcolor2', 'Centercolor', 'Rootcolor', 'Groundcolor',
		'Papercolor', 'Patterncolor']


def apply(comp, name):
	cols = PALETTES.get(name)
	if cols is None:
		return
	for pn, c in zip(PARS, cols):
		for ch, v in zip('rgb', c):
			q = getattr(comp.par, pn + ch, None)
			if q is not None:
				q.val = v


def onValueChange(par, prev):
	if par.name == 'Loadpalette' and par.eval() != 'pick':
		apply(par.owner, par.eval())
		par.val = 'pick'
	return


def onPulse(par):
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
pe = comp.op('palette_exec')
if pe is None:
	pe = comp.create(parameterexecuteDAT, 'palette_exec')
	ge = comp.op('grow_exec')
	if ge is not None:
		pe.nodeX, pe.nodeY = ge.nodeX, ge.nodeY - 150
pe.text = PAL_EXEC
setpar(pe, 'op', '..')
setpar(pe, 'pars', 'Loadpalette')
setpar(pe, 'valuechange', True)
setpar(pe, 'active', True)

# ---------------------------------------------------------------------------
# 3. Generador
# ---------------------------------------------------------------------------
GEO = '''__GEO_SCRIPT__'''
comp.op('geo_script').text = GEO

# ---------------------------------------------------------------------------
# 4. Shaders de las piezas: grupo por flor, color, relleno y patrones
# ---------------------------------------------------------------------------
def replace_once(dat, old, new, mark=None):
	t = dat.text
	if (mark or new) in t:
		return
	if t.count(old) != 1:
		print('build5: AVISO, no encuentro en %s: %s' % (dat.name, old.strip()[:60]))
		return
	dat.text = t.replace(old, new)

cv = comp.op('cards_vertex')
replace_once(cv, "flat out float vFade;\n",
			 "flat out float vFade;\nflat out float vGroup;  // azar común a los pétalos de una flor (su eje), o el de la pieza\n")
replace_once(cv, "	vFade = 1.0 - wc;\n",
			 "	vFade = 1.0 - wc;\n"
			 "	vGroup = dot(fn, fn) > 0.5 ? fract(sin(dot(fn, vec3(12.9898, 78.233, 37.719))) * 43758.5453) : seed;\n")

UNI = ("uniform vec4 uFill;     // x relleno (0 Flat, 1 Gradient, 2 Shaded, 3 Stipple, 4 Watercolor), y cantidad, z variación de pétalo, w de hoja\n"
	   "uniform vec4 uPetal2;\n"
	   "uniform vec4 uPattern;  // x patrón de pétalo (0 none, 1 spots, 2 stripes, 3 edge, 4 eye), y de hoja (0 none, 1 variegated, 2 spotted, 3 midrib), z cantidad\n"
	   "uniform vec4 uPatCol;\n"
	   "flat in float vGroup;\n")
FUNCS = '''float VNoise(vec2 p)
{
	vec2 i = floor(p), f = fract(p);
	f = f * f * (3.0 - 2.0 * f);
	float a = Hash(i.x * 57.0 + i.y * 113.0), b = Hash(i.x * 57.0 + 57.0 + i.y * 113.0);
	float c = Hash(i.x * 57.0 + i.y * 113.0 + 113.0), d = Hash(i.x * 57.0 + 57.0 + i.y * 113.0 + 113.0);
	return mix(mix(a, b, f.x), mix(c, d, f.x), f.y);
}
// puntos repartidos en una rejilla: cobertura (0..1) de un punto de radio r (en celdas) si la celda sale con probabilidad pr
float Dots(vec2 g, float r, float pr, float sd)
{
	vec2 cl = floor(g);
	vec2 fr = fract(g) - 0.5 - (vec2(Hash(cl.x * 13.0 + cl.y + sd), Hash(cl.y * 7.0 + cl.x * 3.0 + sd)) - 0.5) * (1.0 - 2.0 * r);
	float px = max(max(length(vec2(dFdx(g.x), dFdy(g.x))), length(vec2(dFdx(g.y), dFdy(g.y)))), 1e-6);
	return clamp(0.5 - (length(fr) - r) / px, 0.0, 1.0) * step(Hash(cl.x * 31.0 + cl.y * 17.0 + sd * 3.0), pr);
}
'''
DOTS_DET = '''	// Stipple: puntos de tinta más densos en la base y hacia el borde (hojas y pétalos)
	if (int(uFill.x + 0.5) == 3 && (cls == 0 || cls == 1) && sh != 6)
	{
		float dens = uFill.y * (1.0 - smoothstep(0.0, 0.9, s)) * (0.35 + 0.65 * clamp(abs(t) / max(w, 1e-3), 0.0, 1.0));
		vec2 g2 = vec2(s * asp, t) * 4.5;
		float px2 = max(length(vec2(dFdx(g2.x), dFdy(g2.x))), length(vec2(dFdx(g2.y), dFdy(g2.y))));
		det = max(det, Dots(g2, 0.17, min(1.0, dens * 1.3), seed * 77.0) * clamp((0.3 - px2) / 0.1, 0.0, 1.0));
	}
	det *= inside;'''
OLD_FILL = ("		vec3 base = cls == 0 ? uLeaf.rgb : (cls == 1 ? uPetal.rgb : (cls == 3 ? uGround.rgb : uCenter.rgb));\n"
			"		if (!gl_FrontFacing) base *= 0.85;\n")
NEW_FILL = '''		vec3 base = cls == 0 ? uLeaf.rgb : (cls == 1 ? uPetal.rgb : (cls == 3 ? uGround.rgb : uCenter.rgb));
		// variación: cada flor entre el pétalo y el pétalo 2; cada hoja algo más clara u oscura
		if (cls == 1) base = mix(base, uPetal2.rgb, uFill.z * Hash(vGroup * 91.7 + 3.1));
		if (cls == 0) base *= 1.0 + uFill.w * (Hash(seed * 57.3 + 1.7) - 0.5) * 0.7;
		// patrones (coordenadas de la pieza: s a lo largo, t de través en medios anchos; f < 0 dentro)
		float pa = uPattern.z;
		int pp = int(uPattern.x + 0.5), lp = int(uPattern.y + 0.5);
		if (cls == 1 && pp > 0 && sh != 6)
		{
			float m = 0.0;
			if (pp == 1) m = Dots(vec2(s * asp, t) * 3.0, 0.26, 0.6, seed * 19.0) * (1.0 - smoothstep(0.35, 0.6, s));
			else if (pp == 2)
			{
				float mm = t / (s + 0.08) * 2.6 + seed * 5.0;
				float gm = max(length(vec2(dFdx(mm), dFdy(mm))), 1e-6);
				m = clamp((0.16 - abs(fract(mm + 0.5) - 0.5)) / gm + 0.5, 0.0, 1.0) * (1.0 - smoothstep(0.55, 0.9, s));
			}
			else if (pp == 3) m = smoothstep(-0.32, -0.2, f);
			else m = 1.0 - smoothstep(0.38, 0.5, s + 0.12 * abs(t));
			base = mix(base, uPatCol.rgb, m * pa);
		}
		if (cls == 0 && lp > 0 && sh != 6)
		{
			vec3 pale = mix(base, vec3(0.98, 0.97, 0.84), 0.9);
			float m = 0.0;
			if (lp == 1) m = smoothstep(-0.5, -0.36, f + 0.06 * sin(s * 31.0 + seed * 9.0));
			else if (lp == 2) m = Dots(vec2(s * asp, t) * 2.2, 0.28, 0.5, seed * 23.0) * step(abs(t), w * 0.85);
			else m = 1.0 - smoothstep(0.1, 0.18, abs(t) / max(w, 0.05));
			base = mix(base, pale, m * pa);
		}
		// relleno
		int fm = int(uFill.x + 0.5);
		float fa = uFill.y;
		float gs = sh == 6 ? clamp(1.0 - length(vec2((s - 0.5) * 2.0, t)), 0.0, 1.0) : clamp(s, 0.0, 1.0);
		if (fm == 1) base *= mix(1.0 - 0.5 * fa, 1.0 + 0.15 * fa, smoothstep(0.0, 1.0, gs));
		else if (fm == 2) base *= t < 0.0 ? 1.0 - 0.38 * fa : 1.0 + 0.06 * fa;
		else if (fm == 4)
		{
			float nz = VNoise(vec2(s * asp, t) * 1.3 + seed * 31.0) * 0.6 + VNoise(vec2(s * asp, t) * 3.1 + seed * 7.0) * 0.4;
			base = mix(base, vec3(1.0), 0.22 * fa) * (1.0 + 0.3 * fa * (nz - 0.5));
			base *= 1.0 - 0.3 * fa * exp(min(dpx + lw, 0.0) / 4.0);   // pigmento acumulado junto al borde
		}
		base = clamp(base, 0.0, 1.0);
		if (!gl_FrontFacing) base *= 0.85;
'''
cp = comp.op('cards_pixel')
replace_once(cp, "flat in float vFade;\n", "flat in float vFade;\n" + UNI, mark='uniform vec4 uFill;')
replace_once(cp, "float MonN(float seed)", FUNCS + "float MonN(float seed)", mark='float VNoise(')
replace_once(cp, "	det *= inside;", DOTS_DET, mark='// Stipple: puntos de tinta más densos')
replace_once(cp, OLD_FILL, NEW_FILL, mark='// variación: cada flor')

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

FILLS = "['flat', 'gradient', 'shaded', 'stipple', 'watercolor']"
for name in ('cards_mat', 'cards_depth_mat'):
	m = comp.op(name)
	if m is None:
		print('build5: AVISO, falta', name)
		continue
	set_uniform(m, 'uFill', ("%s.index(%sFill.eval())" % (FILLS, P), P + 'Fillamount', P + 'Petalvariation', P + 'Leaftint'))
	set_uniform(m, 'uPetal2', (P + 'Petalcolor2r', P + 'Petalcolor2g', P + 'Petalcolor2b', '1'))
	set_uniform(m, 'uPattern', ("['none', 'spots', 'stripes', 'edge', 'eye'].index(%sPetalpattern.eval())" % P,
								"['none', 'variegated', 'spotted', 'midrib'].index(%sLeafpattern.eval())" % P,
								P + 'Patternamount', '0'))
	set_uniform(m, 'uPatCol', (P + 'Patterncolorr', P + 'Patterncolorg', P + 'Patterncolorb', '1'))

g = comp.op('geo_data')
g.cook(force=True)
print('build5: OK  caps=%s cards=%s' % (comp.op('geo_info')['caps', 1], comp.op('geo_info')['cards', 1]))
