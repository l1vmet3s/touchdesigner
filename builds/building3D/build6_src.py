# building3D — build6: correcciones antes del export (fase 6). Ejecutar DENTRO del COMP después de build5. Idempotente.
#
#   Rise sin restos: antes, todo lo que era «muro» (también el pretil y las tapas de cubierta) se aplastaba a la altura
#        del corte y dibujaba su contorno dentro del edificio; los tejados inclinados salían como superficies planas.
#        Ahora nada que empiece por encima del corte se dibuja, y la tapa de cada volumen (marcada en la geometría con
#        la altura de su base) baja al corte solo si el volumen ya ha empezado.
#   Parcela (Extras → Ground): losa Rectangle / Round bajo todo el edificio, con Margin, Height y Color; el Grow no
#        la toca (siempre a la vista) y la sombra del suelo se dibuja encima.
#   Escaleras nuevas (geo_script): incendios con rellanos en U, tramos de peldaños y barandillas de panel; caracol
#        con peldaños en abanico y barandilla en hélice. Solo donde caben: tramo recto, sin balcones, sin otro volumen.
#   Choques: balcones, lamas, columnas del porche, ascensores y escaleras se cortan o no se ponen donde caerían
#        dentro de otro volumen (o de las escaleras / ascensores ya colocados).

comp = me.parent()

def setpar(o, name, val):
	p = getattr(o.par, name, None)
	if p is None:
		print('build6: AVISO, {} no tiene par {}'.format(o.path, name))
		return None
	try:
		p.val = val
	except Exception as e:
		print('build6: AVISO, {}.{} = {!r}: {}'.format(o.path, name, val, e))
	return p

def setexpr(o, name, expr):
	p = getattr(o.par, name, None)
	if p is None:
		print('build6: AVISO, {} no tiene par {}'.format(o.path, name))
		return
	p.expr = expr
	p.mode = ParMode.EXPRESSION

def page(name):
	for pg in comp.customPages:
		if pg.name == name:
			return pg
	return comp.appendCustomPage(name)

def getp(pg, name, kind, label):
	p = getattr(comp.par, name, None)
	if p is not None and p.style != kind:
		try:
			p.destroy()
		except Exception as e:
			print('build6: AVISO, %s: %s' % (name, e))
		p = None
	new = p is None
	if new:
		f = {'Float': pg.appendFloat, 'Menu': pg.appendMenu}[kind]
		tup = f(name, label=label)
	else:
		tup = p.tuplet
	for q in tup:
		q.label = label
	return tup, new

def num(pg, name, label, default, lo, hi, clamp=(True, False)):
	(p,), new = getp(pg, name, 'Float', label)
	p.normMin, p.normMax = lo, hi
	p.clampMin, p.clampMax = clamp
	if clamp[0]:
		p.min = lo
	if clamp[1]:
		p.max = hi
	p.default = default
	if new:
		p.val = default
	return p

def pmenu(pg, name, label, names, labels, default):
	(p,), new = getp(pg, name, 'Menu', label)
	old = None if new else str(p.eval())
	p.menuNames, p.menuLabels = names, labels
	p.default = default
	p.val = default if (new or old not in names) else old
	return p

# ---------------------------------------------------------------------------
# 1. Parámetros: Extras → Ground
# ---------------------------------------------------------------------------
P = comp.par
px = page('Extras')
g = pmenu(px, 'Ground', 'Ground', ['off', 'rect', 'round'], ['Off', 'Rectangle', 'Round'], 'off')
g.startSection = True
num(px, 'Groundmargin', 'Ground Margin (m)', 3.0, 0.0, 20.0, (True, False))
num(px, 'Groundheight', 'Ground Height (m)', 0.3, 0.05, 2.0, (True, False))
pmenu(px, 'Groundcolor', 'Ground Color', ['1', '2', '3', '4'], ['Color 1', 'Color 2', 'Color 3', 'Color 4'], '4')
for n in ('Groundmargin', 'Groundheight', 'Groundcolor'):
	P[n].enableExpr = "me.par.Ground != 'off'"

# ---------------------------------------------------------------------------
# 2. Geometría (escaleras, choques, parcela, tapas marcadas)
# ---------------------------------------------------------------------------
GEO = '''__GEO__'''
comp.op('geo_script').text = GEO

# ---------------------------------------------------------------------------
# 3. Shaders: Rise baja solo la tapa; la parcela (elemento 10) fuera del crecimiento y de la sombra propia
# ---------------------------------------------------------------------------
NL = chr(10)
SHELL_OLD = ('		bool shell = elem == 0 || elem == 1 || elem == 4 || elem == 6;' + NL +
			 '		if (!shell && minY > H - 1e-3) return false;')
SHELL_NEW = ('		if (minY > H - 1e-3) return false;    // fase 6: nada por encima del corte (la tapa lleva la base de su volumen)')
M0_OLD = '	if (m == 0) return true;'
M0_NEW = '	if (m == 0 || elem == 10) return true;                  // parcela: siempre a la vista'

def patch(dat, pairs, tag):
	t = dat.text
	for old, new in pairs:
		if new in t:
			continue
		if t.count(old) != 1:
			print('build6: AVISO, %s: no encuentro %r' % (tag, old[:60]))
			continue
		t = t.replace(old, new)
	dat.text = t

FILL_CALL = ('	bool vis = Grow(Q, off, int(N.w + 0.5), minY, int(P.w + 0.5), true);',
			 '	bool vis = Grow(Q, off, int(N.w + 0.5), A.y < -0.5 ? A.x : minY, int(P.w + 0.5), true);   // tapa: su base')
for name in ('fill_mat_vertex', 'shadow_mat_vertex'):
	patch(comp.op(name), [(SHELL_OLD, SHELL_NEW), (M0_OLD, M0_NEW), FILL_CALL], name)
patch(comp.op('edges_mat_vertex'), [
	(SHELL_OLD, SHELL_NEW), (M0_OLD, M0_NEW),
	('	bool vis = Grow(a, oa, int(B.w + 0.5), minY, int(N1.w + 0.5), false);' + NL +
	 '	vis = vis && Grow(b, ob, int(B.w + 0.5), minY, int(N1.w + 0.5), false);',
	 '	float gY = kind == 3 ? texelFetch(sGeo, ci + ivec2(0, 3 * Re), 0).w : minY;   // borde de tapa: la base de su volumen' + NL +
	 '	bool vis = Grow(a, oa, int(B.w + 0.5), gY, int(N1.w + 0.5), false);' + NL +
	 '	vis = vis && Grow(b, ob, int(B.w + 0.5), gY, int(N1.w + 0.5), false);'),
	('	if (gm == 2 && vis)' + NL, '	if (gm == 2 && vis && int(N1.w + 0.5) != 10)' + NL)], 'edges_mat_vertex')
patch(comp.op('fill_mat_pixel'), [
	('	if (int(uGrow.x + 0.5) == 2 && vYw < 0.0) discard;',
	 '	if (int(uGrow.x + 0.5) == 2 && vYw < 0.0 && int(vF.x + 0.5) != 10) discard;'),
	('	if (uShadow.x > 0.5)' + NL, '	if (uShadow.x > 0.5 && elem != 10)              // la parcela la sombrea el suelo' + NL)],
	'fill_mat_pixel')
patch(comp.op('ground_mat_vertex'), [
	('vec3(uGround.x + t.x * 2.0 * uGround.w, 0.0, uGround.z + t.y * 2.0 * uGround.w)',
	 'vec3(uGround.x + t.x * 2.0 * uGround.w, uGround.y, uGround.z + t.y * 2.0 * uGround.w)')], 'ground_mat_vertex')

# suelo de la sombra: encima de la parcela (y = 2 cm) y dibujado al final (sobre la parcela ya pintada)
UT = '''# ---- fase 6: parcela ----
def ground_y(comp):
	g = getattr(comp.par, 'Ground', None)
	return 0.02 if (g is not None and g.eval() != 'off') else 0.0
'''
MARK = '# ---- fase 6: parcela ----'
ut = comp.op('util')
t = ut.text
if MARK in t:
	i_ = t.index(MARK)
	j_ = t.find(NL + '# ---- fase ', i_ + len(MARK))
	ut.text = t[:i_] + UT.rstrip() + NL * 3 + (t[j_ + 1:] if j_ >= 0 else '')
else:
	ut.text = t.rstrip() + NL * 3 + UT
gm = comp.op('ground_mat')
found = False
for i in range(gm.seq.vec.numBlocks):
	if getattr(gm.par, 'vec%dname' % i).eval() == 'uGround':
		setexpr(gm, 'vec%dvaluey' % i, "op('util').module.ground_y(parent())")
		found = True
if not found:
	print('build6: AVISO, ground_mat sin uGround')
setpar(comp.op('ground_geo'), 'drawpriority', -1)

# ---------------------------------------------------------------------------
# 4. Comprobación
# ---------------------------------------------------------------------------
gd = comp.op('geo_data')
gd.cook(force=True)
errs = [o.path + ': ' + o.errors() for o in comp.findChildren(depth=1) if o.errors()]
print('build6: ' + ('OK  ' + ' '.join('%s=%s' % (r[0].val, r[1].val) for r in comp.op('geo_info').rows()[:7]) if not errs else 'ERRORES ' + ' | '.join(errs)))
