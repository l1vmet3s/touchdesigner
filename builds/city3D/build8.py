# city3D — build8: formas de ventana (1.1, fase 7). Ejecutar DENTRO del COMP DESPUÉS de build1 → build5 → build7
# (re-ejecutar build2, build3, build5 o build7 obliga a re-ejecutar build8: parchea el pixel del relleno).
# Idempotente; conserva el panel.
#
#   Seis formas de ventana con su Chance (página Facades): Rect (la de siempre), Arched (arco de medio punto), Round
#   (ojo de buey), Pointed (ojival), Cross (con parteluz en cruz) y Diamond (rombo); por edificio o por fachada.
#   Valen para las fachadas de ventanas sueltas (Grid, Vertical, Balcony, Solid); Ribbon, Curtain Wall y las plantas
#   bajas no cambian. La forma es una SDF en metros en la bahía, así que el antialias, el LOD lejano (tono medio con su
#   área), la noche (se enciende la forma) y las fachadas curvas de la fase 6 la siguen sin más.
#   Con Rect = 1 y el resto a 0 (por defecto) el relleno es el mismo que antes (diferencia 0).

comp = me.parent()

def setpar(o, name, val):
	p = getattr(o.par, name, None)
	if p is None:
		print('build8: AVISO, {} no tiene par {}'.format(o.path, name))
		return None
	try:
		p.val = val
	except Exception as e:
		print('build8: AVISO, {}.{} = {!r}: {}'.format(o.path, name, val, e))
	return p

def setexpr(o, name, expr):
	p = getattr(o.par, name, None)
	if p is None:
		print('build8: AVISO, {} no tiene par {}'.format(o.path, name))
		return
	p.expr = expr
	p.mode = ParMode.EXPRESSION

def rep_(dat, a, b, done):
	t_ = dat.text
	if done in t_:
		return
	assert t_.count(a) == 1, 'build8: no encuentro en %s: %r' % (dat.name, a[:70])
	dat.text = t_.replace(a, b)

for need in ('util', 'fill_mat', 'fill_mat_pixel', 'shape_tex'):
	assert comp.op(need) is not None, 'build8: falta %s (ejecutar antes build1 → build5 → build7)' % need

# ---------------------------------------------------------------------------
# 1. Parámetros (página Facades, detrás de las Chances de fachada; se crean si faltan, #342)
# ---------------------------------------------------------------------------
fp = [pg for pg in comp.customPages if pg.name == 'Facades'][0]

def fnum(name, label, default):
	p = getattr(comp.par, name, None)
	if p is None:
		p = fp.appendFloat(name, label=label)[0]
		p.val = default
	p.label = label
	p.default = default
	p.normMin, p.normMax = 0.0, 1.0
	p.clampMin = True
	p.min = 0.0
	p.clampMax = False
	return p

fnum('Wwrect', 'Window Shape: Rect', 1.0)
fnum('Wwarch', 'Window Shape: Arched', 0.0)
fnum('Wwround', 'Window Shape: Round', 0.0)
fnum('Wwpointed', 'Window Shape: Pointed', 0.0)
fnum('Wwcross', 'Window Shape: Cross', 0.0)
fnum('Wwdiamond', 'Window Shape: Diamond', 0.0)
p = getattr(comp.par, 'Winshapeby', None)
if p is None:
	p = fp.appendMenu('Winshapeby', label='Window Shape By')[0]
	p.val = 'building'
p.menuNames = ['building', 'facade']
p.menuLabels = ['Building', 'Facade']
p.default = 'building'
NEW = ['Wwrect', 'Wwarch', 'Wwround', 'Wwpointed', 'Wwcross', 'Wwdiamond', 'Winshapeby']
seen = []
for pp in fp.pars:
	if pp.tupletName not in seen:
		seen.append(pp.tupletName)
order = [n for n in seen if n not in NEW]
k_ = order.index('Wsolid') + 1 if 'Wsolid' in order else len(order)
try:
	fp.sort(*(order[:k_] + NEW + order[k_:]))
except Exception as e:
	print('build8: AVISO, no pude ordenar Facades:', e)

# ---------------------------------------------------------------------------
# 2. Relleno: SDF de la ventana con forma
# ---------------------------------------------------------------------------
WIN_GLSL = '''uniform vec4 uWinS1;   // fase 7 (1.1): Chance Rect, Arched, Round, Pointed
uniform vec4 uWinS2;   // x = Chance Cross, y = Chance Diamond, z = por (0 edificio, 1 fachada)
// ventana con forma, centrada en p, semiejes h (m): 0 rect, 1 arco de medio punto, 2 redonda, 3 ojival,
// 4 cruz (rect: el parteluz va en las líneas), 5 rombo
float WinSD(vec2 p, vec2 h, int k)
{
	if (k == 1)
	{
		float r = min(h.x, 0.65 * h.y), yc = h.y - r;
		return min(SdBox(p - vec2(0.0, (yc - h.y) * 0.5), vec2(r, (yc + h.y) * 0.5)), length(p - vec2(0.0, yc)) - r);
	}
	if (k == 2)
		return length(p) - min(h.x, h.y) * 0.9;
	if (k == 3)
	{
		float r = min(h.x, 0.57 * h.y), yb = h.y - 1.7320508 * r;
		float ar = max(length(p - vec2(r, yb)) - 2.0 * r, length(p + vec2(r, -yb)) - 2.0 * r);
		return min(SdBox(p - vec2(0.0, (yb - h.y) * 0.5), vec2(r, (yb + h.y) * 0.5)), ar);
	}
	if (k == 5)
	{
		vec2 q = vec2(min(h.x, h.y) * 1.1, h.y);
		return (abs(p.x) * q.y + abs(p.y) * q.x - q.x * q.y) / length(q);
	}
	return SdBox(p, h);
}
// área de la ventana con forma frente al rectángulo h (tono medio de la fachada lejana)
float WinArea(int k, vec2 h)
{
	float A = 4.0 * h.x * h.y;
	if (k == 1)
	{
		float r = min(h.x, 0.65 * h.y);
		return (2.0 * r * (2.0 * h.y - r) + 1.5707963 * r * r) / A;
	}
	if (k == 2)
	{
		float r = min(h.x, h.y) * 0.9;
		return 3.14159265 * r * r / A;
	}
	if (k == 3)
	{
		float r = min(h.x, 0.57 * h.y);   // < 1 / raíz de 3: la ojiva no asoma bajo el alféizar
		return (2.0 * r * (2.0 * h.y - 1.7320508 * r) + 1.23 * r * r) / A;
	}
	if (k == 4)
		return 0.9;
	if (k == 5)
		return 2.0 * min(h.x, h.y) * 1.1 * h.y / A;
	return 1.0;
}
'''
fpx = comp.op('fill_mat_pixel')
rep_(fpx, 'void main()\n{\n	TDCheckDiscard();', WIN_GLSL + 'void main()\n{\n	TDCheckDiscard();', 'float WinSD(')
rep_(fpx, '	if (!top && kind < 0.5 && detail >= 1)\n	{\n',
	'	int wsh = Pick6(Rand(vBid, 11.0 + (uWinS2.z > 0.5 ? fFace * 7.0 : 0.0)), uWinS1, uWinS2.xy);   // forma de ventana\n'
	'	vec2 wh = vec2(0.0);                                     // semiejes y altura del centro de la ventana con forma\n'
	'	float wc = 0.0;\n'
	'	if (!top && kind < 0.5 && detail >= 1)\n	{\n', 'int wsh = Pick6(')
rep_(fpx, '					d = SdBox(vec2(fu, fv - 0.55 * fH), vec2(min(0.25 * bw, 0.9) * hs, 0.26 * fH * hs));\n',
	'				{\n					wh = vec2(min(0.25 * bw, 0.9) * hs, 0.26 * fH * hs);\n					wc = 0.55 * fH;\n'
	'					d = WinSD(vec2(fu, fv - wc), wh, wsh);\n				}\n', 'wc = 0.55 * fH;\n					d = WinSD')
rep_(fpx, '					d = SdBox(vec2(fu, fv - 0.5 * fH), vec2(min(0.12 * bw, 0.45) * hs, 0.38 * fH * min(hs, 1.25)));\n',
	'				{\n					wh = vec2(min(0.12 * bw, 0.45) * hs, 0.38 * fH * min(hs, 1.25));\n					wc = 0.5 * fH;\n'
	'					d = WinSD(vec2(fu, fv - wc), wh, wsh);\n				}\n', 'wc = 0.5 * fH;')
rep_(fpx, '					d = SdBox(vec2(fu, fv - 0.6 * fH), vec2(0.33 * bw * hs, 0.3 * fH * min(hs, 1.2)));\n',
	'					wh = vec2(0.33 * bw * hs, 0.3 * fH * min(hs, 1.2));\n					wc = 0.6 * fH;\n'
	'					d = WinSD(vec2(fu, fv - wc), wh, wsh);\n', 'wc = 0.6 * fH;')
rep_(fpx, '						d = SdBox(vec2(fu, fv - 0.55 * fH), vec2(0.17 * bw * hs, 0.17 * fH * hs));\n',
	'					{\n						wh = vec2(0.17 * bw * hs, 0.17 * fH * hs);\n						wc = 0.55 * fH;\n'
	'						d = WinSD(vec2(fu, fv - wc), wh, wsh);\n					}\n', 'wh = vec2(0.17 * bw * hs')
# Cross: parteluz en cruz dentro de la ventana
rep_(fpx, '					glass = max(glass, Cov(d, pxm));\n					lines = max(lines, Ln(d, pxm, wl));\n				}\n',
	'					glass = max(glass, Cov(d, pxm));\n					lines = max(lines, Ln(d, pxm, wl));\n				}\n'
	'				if (wsh == 4 && wh.x > 0.0 && d < 0.0)               // Cross: parteluz y travesaño\n'
	'					lines = max(lines, max(clamp(wl * 0.5 + 0.5 - abs(fu) / pxm, 0.0, 1.0),\n'
	'						clamp(wl * 0.5 + 0.5 - abs(fv - wc - 0.25 * wh.y) / pxm, 0.0, 1.0)));\n', 'Cross: parteluz y travesaño')
# High: montante y alféizar solo en las rectangulares (la cruz ya lleva los suyos)
rep_(fpx, '				if (detail >= 2 && (fac == 0 || fac == 2))', '				if (detail >= 2 && (fac == 0 || fac == 2) && wsh == 0)',
	'(fac == 0 || fac == 2) && wsh == 0)')
rep_(fpx, '			glass = mix(min(afrac * hs * hs, 1.0), glass, lod);',
	'			if (!ground && wh.x > 0.0)\n				afrac *= WinArea(wsh, wh);\n			glass = mix(min(afrac * hs * hs, 1.0), glass, lod);',
	'afrac *= WinArea(wsh, wh);')

# ---------------------------------------------------------------------------
# 3. Uniforms
# ---------------------------------------------------------------------------
def set_uniforms(g, items):
	names = [getattr(g.par, 'vec%dname' % i).eval() for i in range(g.seq.vec.numBlocks)]
	for uname, exprs in items:
		if uname in names:
			i = names.index(uname)
		else:
			i = g.seq.vec.numBlocks
			g.seq.vec.numBlocks = i + 1
			names.append(uname)
			setpar(g, 'vec%dname' % i, uname)
		for cn in 'xyzw':
			pv = getattr(g.par, 'vec%dvalue%s' % (i, cn))
			pv.mode = ParMode.CONSTANT
			pv.val = 0
		for cn, e in zip('xyzw', exprs):
			if e is not None:
				setexpr(g, 'vec%dvalue%s' % (i, cn), e)

P = 'parent().par.'
set_uniforms(comp.op('fill_mat'), [
	('uWinS1', (P + 'Wwrect', P + 'Wwarch', P + 'Wwround', P + 'Wwpointed')),
	('uWinS2', (P + 'Wwcross', P + 'Wwdiamond', "float(%sWinshapeby.eval() == 'facade')" % P)),
])
comp.clearScriptErrors(recurse=True)
print('build8: hecho')
