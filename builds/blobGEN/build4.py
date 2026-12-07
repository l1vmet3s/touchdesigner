# blobGEN — build4: simetría, giro, contorno / líneas interiores y relleno desde in1 (fase 4).
# Ejecutar DENTRO del COMP después de build1, build2 y build3; idempotente. Al final vuelve a ejecutar build3 para
# que Modulate ofrezca también los parámetros nuevos (Rotate, Spin, Center, Outline Width…).
#
#   Symmetry: Mirror Left ↔ Right / Top ↔ Bottom / Both (4 cuartos) / Radial (Segments, siempre en espejo), con el
#   lado que se copia, centro y Seam Softness; Source X / Y / Rotate / Spin mueven lo que se copia bajo los ejes
#   (caleidoscopio). El plegado va en field_glsl (la figura sigue siendo una sola).
#   Rotate + Spin (grados por beat) giran la figura entera con sus ejes; Parts Spin + Parts Variation giran cada
#   forma alrededor de su centro (las espinas con su gusano). Giros integrados: cambiar la velocidad no salta.
#   Look: Fill Color / Input (in1) / Input × Color / None, Outline y Inlines (líneas interiores) con Line Color.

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

def setexpr(o, name, expr):
	p = getattr(o.par, name, None)
	if p is None:
		print('build4: AVISO, {} no tiene par {}'.format(o.path, name))
		return
	p.expr = expr
	p.mode = ParMode.EXPRESSION

def make(optype, name, x, y):
	o = comp.op(name)
	if o is not None and o.OPType != optype.__name__:
		for d in list(o.docked):
			d.dock = None
		o.destroy()
		o = None
	if o is None:
		o = comp.create(optype, name)
	o.nodeX, o.nodeY = x, y
	return o

def connect(dst, idx, src):
	ic = dst.inputConnectors[idx]
	if ic.connections and ic.connections[0].owner != src:
		ic.disconnect()
	if not ic.connections:
		ic.connect(src)

def page(name):
	for x in comp.customPages:
		if x.name == name:
			return x
	return comp.appendCustomPage(name)

def _get(name, create):
	p = getattr(comp.par, name, None)
	if p is not None:
		return p, False
	return create()[0], True

def num(pg, kind, name, label, default, lo, hi, clamp=(True, False)):
	p, new = _get(name, lambda: (pg.appendInt if kind == 'i' else pg.appendFloat)(name, label=label))
	p.label = label
	p.default = default
	p.min = p.normMin = lo
	p.max = p.normMax = hi
	p.clampMin, p.clampMax = clamp
	if new:
		p.val = default
	return p

def menu(pg, name, label, names, labels, default):
	p, new = _get(name, lambda: pg.appendMenu(name, label=label))
	p.label = label
	p.menuNames, p.menuLabels = names, labels
	p.default = default
	if new or str(p.eval()) not in names:
		p.val = default
	return p

def toggle(pg, name, label, default):
	p, new = _get(name, lambda: pg.appendToggle(name, label=label))
	p.label = label
	p.default = default
	if new:
		p.val = default
	return p

def rgba(pg, name, label, default):
	p = getattr(comp.par, name + 'r', None)
	if p is None:
		tup = pg.appendRGBA(name, label=label)
		for q, v in zip(tup, default):
			q.default = v
			q.val = v
	else:
		for q, v in zip(p.tuplet, default):
			q.default = v
		p.tuplet[0].label = label

def sort(pg, names):
	try:
		pg.sort(*names)
	except Exception as e:
		print('build4: AVISO, no pude ordenar {}: {}'.format(pg.name, e))

# ---------------------------------------------------------------------------
# 1. Parámetros
# ---------------------------------------------------------------------------
pg = page('Symmetry')
menu(pg, 'Symmetry', 'Symmetry', ['off', 'x', 'y', 'xy', 'radial'],
	 ['Off', 'Mirror Left / Right', 'Mirror Top / Bottom', 'Mirror Both (4 Quarters)', 'Radial'], 'off')
menu(pg, 'Sidex', 'Copy Side X', ['left', 'right'], ['Left', 'Right'], 'left')
menu(pg, 'Sidey', 'Copy Side Y', ['top', 'bottom'], ['Top', 'Bottom'], 'top')
num(pg, 'i', 'Segments', 'Segments (Radial)', 6, 2, 16, (True, True))
q = getattr(comp.par, 'Kaleido', None)          # primera prueba de la fase 4 (radial sin espejo: cortes rectos)
if q is not None:
	q.destroy()
num(pg, 'f', 'Centerx', 'Center X', 0.0, -1.0, 1.0, (False, False))
num(pg, 'f', 'Centery', 'Center Y', 0.0, -1.0, 1.0, (False, False))
num(pg, 'f', 'Sourcex', 'Source X', 0.0, -1.0, 1.0, (False, False))
num(pg, 'f', 'Sourcey', 'Source Y', 0.0, -1.0, 1.0, (False, False))
num(pg, 'f', 'Sourcerotate', 'Source Rotate (deg)', 0.0, -180.0, 180.0, (False, False))
num(pg, 'f', 'Sourcespin', 'Source Spin (deg / beat)', 0.0, -45.0, 45.0, (False, False))
num(pg, 'f', 'Seam', 'Seam Softness', 0.3, 0.0, 1.0, (True, False))
comp.par.Sidex.enableExpr = "me.par.Symmetry in ('x', 'xy')"
comp.par.Sidey.enableExpr = "me.par.Symmetry in ('y', 'xy')"
comp.par.Segments.enableExpr = "me.par.Symmetry == 'radial'"
comp.par.Seam.enableExpr = "me.par.Symmetry != 'off'"
sort(pg, ['Symmetry', 'Sidex', 'Sidey', 'Segments', 'Centerx', 'Centery', 'Sourcex', 'Sourcey', 'Sourcerotate',
		  'Sourcespin', 'Seam'])

pg = page('Motion')
num(pg, 'f', 'Rotate', 'Rotate (deg)', 0.0, -180.0, 180.0, (False, False))
num(pg, 'f', 'Spin', 'Spin (deg / beat)', 0.0, -45.0, 45.0, (False, False))
num(pg, 'f', 'Partsspin', 'Parts Spin (deg / beat)', 0.0, -45.0, 45.0, (False, False))
num(pg, 'f', 'Partsvar', 'Parts Variation', 0.5, 0.0, 1.0, (True, True))
comp.par.Partsvar.enableExpr = "me.par.Partsspin != 0"
sort(pg, ['Wobble', 'Wobblespeed', 'Warp', 'Warpscale', 'Warpspeed', 'Rotate', 'Spin', 'Partsspin', 'Partsvar'])

pg = page('Look')
menu(pg, 'Fill', 'Fill', ['color', 'input', 'inputcolor', 'none'],
	 ['Color', 'Input (in1)', 'Input × Color', 'None (lines only)'], 'color')
toggle(pg, 'Outline', 'Outline', False)
num(pg, 'f', 'Outlinewidth', 'Outline Width (px)', 3.0, 0.5, 20.0, (True, False))
num(pg, 'i', 'Inlines', 'Inlines', 0, 0, 8, (True, True))
num(pg, 'f', 'Inlinespacing', 'Inline Spacing (px)', 14.0, 2.0, 60.0, (True, False))
num(pg, 'f', 'Inlinewidth', 'Inline Width (px)', 3.0, 0.5, 20.0, (True, False))
rgba(pg, 'Linecolor', 'Line Color', (0.83, 1.0, 0.0, 1.0))
comp.par.Outlinewidth.enableExpr = "me.par.Outline"
comp.par.Inlinespacing.enableExpr = "me.par.Inlines > 0"
comp.par.Inlinewidth.enableExpr = "me.par.Inlines > 0"
sort(pg, ['Color', 'Opacity', 'Fill', 'Outline', 'Outlinewidth', 'Inlines', 'Inlinespacing', 'Inlinewidth', 'Linecolor',
		  'Bgcolor', 'Bgalpha', 'Softness'])
print('build4: parámetros OK')

# ---------------------------------------------------------------------------
# 2. Giros integrados (grados; Spin en grados por beat del reloj del módulo). Envueltos a 4 vueltas (1440°): los
#    factores por forma son múltiplos de 1/4 y el ángulo no salta. Velocidad 0 → vuelve a 0 (reset).
# ---------------------------------------------------------------------------
U = "op('util').module."
for k, (ch, par, y) in enumerate((('whole', 'Spin', -850), ('parts', 'Partsspin', -975), ('source', 'Sourcespin', -1100))):
	r = make(constantCHOP, 'spin_rate_' + ch, 0, y)
	setpar(r, 'const0name', ch)
	setexpr(r, 'const0value', 'parent().par.%s * %srate(parent())' % (par, U))
	s = make(speedCHOP, 'spin_speed_' + ch, 175, y)
	connect(s, 0, r)
	setpar(s, 'limittype', 'loop')
	setpar(s, 'min', 0.0)
	setpar(s, 'max', 1440.0)
	setexpr(s, 'reset', 'parent().par.%s == 0' % par)
	n = make(nullCHOP, 'null_spin_' + ch, 350, y)
	connect(n, 0, s)
	setpar(n, 'cooktype', 'always')                     # lo leen uniforms (#357, #471)

# ---------------------------------------------------------------------------
# 3. Relleno desde in1 (Switch a un vacío si no se usa)
# ---------------------------------------------------------------------------
i1 = make(inTOP, 'in1', 350, 300)
fsw = comp.op('fill_src')
connect(fsw, 1, i1)
setexpr(fsw, 'index', "1 if parent().par.Fill.eval() in ('input', 'inputcolor') else 0")

# ---------------------------------------------------------------------------
# 4. Uniforms (los bloques los crea build1 a 0)
# ---------------------------------------------------------------------------
def uni(g, uname, exprs):
	for n in range(g.seq.vec.numBlocks):
		if getattr(g.par, 'vec%dname' % n).eval() == uname:
			for cn, e in zip('xyzw', exprs):
				q = getattr(g.par, 'vec%dvalue%s' % (n, cn))
				if e is None:
					q.mode = ParMode.CONSTANT
					q.val = 0
				else:
					setexpr(g, 'vec%dvalue%s' % (n, cn), e)
			return
	print('build4: AVISO, {} no tiene el uniform {} (¿build1 viejo?)'.format(g.path, uname))

P = 'parent().par.'
D2R = ' * 0.017453293'
uni(comp.op('skel_glsl'), 'uP', ("op('null_spin_parts')['parts']" + D2R, P + 'Partsvar'))
uni(comp.op('field_glsl'), 'uY', ("['off', 'x', 'y', 'xy', 'radial'].index(parent().par.Symmetry.eval())",
								  "-1 if parent().par.Sidex.eval() == 'left' else 1",
								  "1 if parent().par.Sidey.eval() == 'top' else -1", P + 'Segments'))
uni(comp.op('field_glsl'), 'uZ', (P + 'Centerx', P + 'Centery',
								  '(' + P + "Rotate + op('null_spin_whole')['whole'])" + D2R, P + 'Seam'))
uni(comp.op('field_glsl'), 'uK', (P + 'Sourcex', P + 'Sourcey',
								  '(' + P + "Sourcerotate + op('null_spin_source')['source'])" + D2R))
uni(comp.op('look_glsl'), 'uL', ("['color', 'input', 'inputcolor', 'none'].index(parent().par.Fill.eval())",
								 P + 'Outline', P + 'Outlinewidth', P + 'Inlines'))
uni(comp.op('look_glsl'), 'uLc', (P + 'Linecolorr', P + 'Linecolorg', P + 'Linecolorb', P + 'Linecolora'))
uni(comp.op('look_glsl'), 'uI', (P + 'Inlinespacing', P + 'Inlinewidth'))

# ---------------------------------------------------------------------------
# 5. Audio / Modulate otra vez (destinos nuevos) y orden de páginas
# ---------------------------------------------------------------------------
b3 = comp.op('build3')
if b3 is not None:
	b3.run()
else:
	print('build4: AVISO, falta build3 (Modulate no verá los parámetros nuevos)')
order = ['Shape', 'Motion', 'Symmetry', 'Mutate', 'Tempo', 'Audio', 'Modulate', 'Look', 'Output', 'About']
try:
	comp.sortCustomPages(*[n for n in order if n in [x.name for x in comp.customPages]])
except Exception as e:
	print('build4: AVISO, no pude ordenar páginas:', e)
print('build4: hecho')
