# floraGEN — build7: arreglos (fase 7). Ejecutar DENTRO del COMP después de build6. Idempotente.
# build7.py se monta desde build7_src.py + geo_script.py (bloque GEO) con assemble.py.
#
#   Rebuild (Plant): Smooth = la planta / el jardín se recalcula en segundo plano y se sigue viendo la anterior hasta que
#        termina (sin tirones); con Reroll Each Cycle la planta de la vuelta siguiente ya está hecha. Instant = en el frame.
#   Petal Variation también en las flores hechas de puntos y filamentos (Globe, Thistle, estambres): cada flor tiene un
#        número propio que comparten sus pétalos y sus cápsulas. Con Petal Variation 0 la imagen no cambia.

comp = me.parent()
P = 'parent().par.'

def setpar(o, name, val):
	p = getattr(o.par, name, None)
	if p is None:
		print('build7: AVISO, {} no tiene par {}'.format(o.path, name))
		return None
	try:
		p.val = val
	except Exception as e:
		print('build7: AVISO, {}.{} = {!r}: {}'.format(o.path, name, val, e))
	return p

def setexpr(o, name, expr):
	p = getattr(o.par, name, None)
	if p is None:
		print('build7: AVISO, {} no tiene par {}'.format(o.path, name))
		return
	p.expr = expr
	p.mode = ParMode.EXPRESSION

def make(optype, name, x, y):
	o = comp.op(name)
	if o is not None and o.OPType != optype.__name__:
		o.destroy()
		o = None
	if o is None:
		o = comp.create(optype, name)
	o.nodeX, o.nodeY = x, y
	return o

def page(name):
	for pg in comp.customPages:
		if pg.name == name:
			return pg
	return comp.appendCustomPage(name)

def replace_once(dat, old, new, mark=None):
	t = dat.text
	if (mark or new) in t:
		return
	if t.count(old) != 1:
		print('build7: AVISO, no encuentro en %s: %s' % (dat.name, old.strip()[:60]))
		return
	dat.text = t.replace(old, new)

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

# ---------------------------------------------------------------------------
# 1. Rebuild (página Plant, al final)
# ---------------------------------------------------------------------------
rb = getattr(comp.par, 'Rebuildmode', None)
if rb is None:
	rb = page('Plant').appendMenu('Rebuildmode', label='Rebuild')[0]
	rb.menuNames, rb.menuLabels = ['smooth', 'instant'], ['Smooth (background)', 'Instant']
	rb.default = rb.val = 'smooth'

GP = '''# geo_poll: solo encendido mientras la planta se calcula en segundo plano (geo_script lo enciende y lo apaga)
def onFrameStart(frame):
	op('geo_script').module.poll(me.parent())
	return
'''
gd = comp.op('geo_data')
gpl = make(executeDAT, 'geo_poll', gd.nodeX, gd.nodeY - 300)
gpl.text = GP
setpar(gpl, 'framestart', True)
setpar(gpl, 'active', False)

GEO = '''__GEO_SCRIPT__'''
comp.op('geo_script').text = GEO

# ---------------------------------------------------------------------------
# 2. Petal Variation por flor también en las cápsulas (material 1 + 0,4 × azar de la flor)
# ---------------------------------------------------------------------------
cv = comp.op('cards_vertex')
replace_once(cv, "	vGroup = dot(fn, fn) > 0.5 ?",
			 "	// fase 7: el número de la flor (T3.w = 1 + 0,4 × azar), común con sus filamentos y cuentas\n"
			 "	vGroup = T3.w > 0.5 ? (T3.w - 1.0) / 0.4 : dot(fn, fn) > 0.5 ?",
			 mark="vGroup = T3.w > 0.5")
cp = comp.op('caps_pixel')
replace_once(cp, "uniform vec4 uRootFill;   // material 4 (raíces)\n",
			 "uniform vec4 uRootFill;   // material 4 (raíces)\n"
			 "uniform vec4 uPetal2C;   // rgb = Petal Color 2, w = Petal Variation (0 en Line)\n"
			 "float CapHash(float n) { return fract(sin(n * 12.9898 + 4.1414) * 43758.5453); }\n",
			 mark="uniform vec4 uPetal2C;")
replace_once(cp, "	vec4 ic = m1 ? uMatInk : vec4(uInk.rgb * uInk.a, uInk.a);\n"
				 "	vec4 fc = m1 ? uPetalFill : (m2 ? uCenterFill : (m4 ? uRootFill : uStemFill));\n",
			 "	float gk = (m1 && vInfo.x > 1.0001) ? uPetal2C.w * CapHash((vInfo.x - 1.0) / 0.4 * 91.7 + 3.1) : 0.0;\n"
			 "	vec4 ic = m1 ? mix(uMatInk, vec4(uPetal2C.rgb * 0.55, 1.0), gk) : vec4(uInk.rgb * uInk.a, uInk.a);\n"
			 "	vec4 fc = m1 ? mix(uPetalFill, vec4(uPetal2C.rgb, 1.0), gk) : (m2 ? uCenterFill : (m4 ? uRootFill : uStemFill));\n",
			 mark="float gk =")
for name in ('caps_mat', 'caps_depth_mat'):
	m = comp.op(name)
	if m is None:
		print('build7: AVISO, falta', name)
		continue
	set_uniform(m, 'uPetal2C', (P + 'Petalcolor2r', P + 'Petalcolor2g', P + 'Petalcolor2b',
								"(%sPetalvariation if %sStyle.eval() == 'fill' else 0.0)" % (P, P)))

# ---------------------------------------------------------------------------
# 3. Comprobación (Instant para la primera vez en el mismo frame)
# ---------------------------------------------------------------------------
gd.cook(force=True)
comp.op('null_out').cook(force=True)
bad = [(o.name, o.errors()) for o in comp.findChildren() if o.errors()]
print('build7: OK  caps=%s cards=%s' % (comp.op('geo_info')['caps', 1], comp.op('geo_info')['cards', 1]) if not bad
	  else 'build7: ERRORES %s' % bad)
