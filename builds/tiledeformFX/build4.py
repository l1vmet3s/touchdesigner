# tiledeformFX — build4: borde de las celdas (fase 3b)
# Ejecutar DENTRO del COMP después de build3 (build1 → build2 → build3 → build4 → build5). Idempotente.
#
#   - Página Border: Enable, Width (px), Color (RGBA; alpha = opacidad) y Apply To:
#       All Cells       — toda la rejilla (Width / 2 a cada lado de cada arista; el contorno, Width entero)
#       Affected Cells  — solo las celdas que repiten / amplían / deforman (Width hacia dentro)
#       Region Outline  — solo el contorno de la región (o de cada cara)
#   - En el mismo shader, con antialias de 1 px: sobre el color de la celda (premultiplicado).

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

# ---------------------------------------------------------------------------
# 1. Página Border
# ---------------------------------------------------------------------------
saved = {}
for pg in list(comp.customPages):
	if pg.name == 'Border':
		for p in pg.pars:
			saved[p.name] = p.val
		pg.destroy()

pg = comp.appendCustomPage('Border')
p = pg.appendToggle('Border', label='Enable')[0]
p.default = p.val = False
p = pg.appendFloat('Borderwidth', label='Width (px)')[0]
p.default = p.val = 2.0
p.min, p.clampMin, p.clampMax, p.normMin, p.normMax = 0.0, True, False, 0.0, 20.0
for sub, v in zip(pg.appendRGBA('Bordercolor', label='Color'), (1.0, 1.0, 1.0, 1.0)):
	sub.default = sub.val = v
p = pg.appendMenu('Borderapply', label='Apply To')[0]
p.menuNames = ['all', 'affected', 'region']
p.menuLabels = ['All Cells', 'Affected Cells', 'Region Outline']
p.default = p.val = 'all'
for p in pg.pars:
	if p.name != 'Border':
		p.enableExpr = 'me.par.Border'
for name, val in saved.items():
	q = getattr(comp.par, name, None)
	if q is not None:
		q.val = str(val) if q.isMenu else val
try:
	comp.sortCustomPages(*[n for n in ('Grid', 'Faces', 'Zones', 'Repeat', 'Zoom', 'Deform', 'Border', 'Tempo', 'Audio', 'Modulate', 'FX', 'About') if n in [x.name for x in comp.customPages]])
except Exception as e:
	print('build4: AVISO, no pude ordenar páginas:', e)
print('build4: parámetros OK')

# ---------------------------------------------------------------------------
# 2. Shader: borde al final
# ---------------------------------------------------------------------------
sd = comp.op('tile_shader')
s = sd.text
if 'uniform vec4 uBorder;' not in s:
	k = s.index('uniform vec4 uPulse;')
	k = s.index('\n', k) + 1
	s = s[:k] + ('uniform vec4 uBorder;   // x = ancho px (0 = apagado), y = modo (0 all, 1 affected, 2 region)\n'
				 'uniform vec4 uBorderC;  // color RGBA (alpha = opacidad)\n') + s[k:]
OLD = '\tfragColor = TDOutputSwizzle(texture(sTD2DInputs[0], (org + su * rs) / res));\n}'
NEW = '''	vec4 col = texture(sTD2DInputs[0], (org + su * rs) / res);

	// Border: distancia en px a la arista de la celda / al contorno de la región; antialias de 1 px
	if (uBorder.x > 0.0)
	{
		int bm = int(uBorder.y + 0.5);
		float W = uBorder.x;
		vec2 qr = uv * rs;
		float dr = min(min(qr.x, qr.y), min(rs.x - qr.x, rs.y - qr.y));      // al contorno de la región
		vec2 qc = min(f, 1.0 - f) * (rs / vec2(G));
		float dc = min(qc.x, qc.y);                                           // a la arista de la celda
		float cov = 0.0;
		if (bm == 2)
			cov = clamp(W - dr + 0.5, 0.0, 1.0);
		else if (bm == 1)
			cov = (doR || doZ || doD) ? clamp(W - dc + 0.5, 0.0, 1.0) : 0.0;
		else
			cov = max(clamp(W * 0.5 - dc + 0.5, 0.0, 1.0), clamp(W - dr + 0.5, 0.0, 1.0));
		cov *= uBorderC.a;
		col = vec4(uBorderC.rgb, 1.0) * cov + col * (1.0 - cov);
	}
	fragColor = TDOutputSwizzle(col);
}'''
if OLD in s:
	s = s.replace(OLD, NEW)
elif '// Border:' not in s:
	print('build4: AVISO, no encuentro el final del shader')
sd.text = s

tt = comp.op('tile')
def block(uname):
	for i in range(tt.seq.vec.numBlocks):
		if getattr(tt.par, 'vec%dname' % i).eval() == uname:
			return i
	i = tt.seq.vec.numBlocks
	tt.seq.vec.numBlocks = i + 1
	setpar(tt, 'vec%dname' % i, uname)
	for cn in 'xyzw':
		pv = getattr(tt.par, 'vec%dvalue%s' % (i, cn))
		pv.mode = ParMode.CONSTANT
		pv.val = 0
	return i
P = 'parent().par.'
i = block('uBorder')
setexpr(tt, 'vec%dvaluex' % i, '%sBorderwidth.eval() if %sBorder.eval() else 0' % (P, P))
setexpr(tt, 'vec%dvaluey' % i, "['all', 'affected', 'region'].index(%sBorderapply.eval())" % P)
i = block('uBorderC')
for cn in 'rgba':
	setexpr(tt, 'vec%dvalue%s' % (i, 'xyzw'['rgba'.index(cn)]), P + 'Bordercolor' + cn)
if comp.op('audiomod') is not None:              # expresiones nuevas de este build: por val si un slot las lleva
	comp.op('audiomod').module.relink(comp)
print('build4: hecho')
