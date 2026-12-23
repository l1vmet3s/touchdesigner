# typeGEN — build8 (1.3.0): Marquee y Jitter (página Animate)
# Ejecutar DENTRO del COMP, DESPUÉS de build1 → 2 → 3 → 4 → 6 → 7 (build5 solo exporta).
#
#   Marquee: cada fila de texto corre como un rótulo. Repeat = copias seguidas sin fin (compose las duplica, con
#   sus adornos); Single = el texto cruza, sale por un lado y vuelve por el otro. Dirección alterna, izquierda o
#   derecha. Sigue el giro de la composición; en Grid con varias columnas cada celda recorta lo suyo. En Path no
#   actúa (para eso está Travel).
#   Jitter: temblor de las letras en cada beat (o en cada golpe de audio), que decae. Pastillas y subrayados
#   se quedan quietos.

comp = me.parent()
VERSION = '1.3.0'

pg = [x for x in comp.customPages if x.name == 'Animate'][0]


def num(name, label, default, hi, section=False):
	p = getattr(comp.par, name, None)
	if p is None:
		p = pg.appendFloat(name, label=label)[0]
		p.default = default
		p.min, p.clampMin = 0.0, True
		p.normMin, p.normMax = 0.0, hi
		p.val = default
	p.label = label
	p.startSection = section


def menu(name, label, names, labels, default, section=False):
	p = getattr(comp.par, name, None)
	if p is None:
		p = pg.appendMenu(name, label=label)[0]
		p.menuNames = names
		p.menuLabels = labels
		p.default = default
		p.val = default
	p.label = label
	p.startSection = section


num('Marquee', 'Marquee Speed (widths / bar)', 0.0, 1.0, True)
menu('Marqueedir', 'Marquee Direction', ['alternate', 'left', 'right'], ['Alternate Rows', 'Left', 'Right'], 'alternate')
menu('Marqueefill', 'Marquee Fill', ['repeat', 'single'], ['Repeat (ticker)', 'Single (in and out)'], 'repeat')
num('Marqueegap', 'Marquee Gap (× letter size)', 1.0, 4.0)
num('Jitter', 'Jitter (× letter size)', 0.0, 0.5, True)
menu('Jittersource', 'Jitter On', ['beat', 'hit'], ['Beat', 'Audio Hit'], 'beat')
menu('Jitterevery', 'Jitter Every (beats)', ['0.25', '0.5', '1', '2', '4', '8'], ['1/4', '1/2', '1', '2', '4', '8'], '1')
num('Jitterdecay', 'Jitter Decay', 0.5, 1.0)

for n, e in (('Marqueedir', 'me.par.Marquee > 0'), ('Marqueefill', 'me.par.Marquee > 0'),
			 ('Marqueegap', "me.par.Marquee > 0 and me.par.Marqueefill == 'repeat'"),
			 ('Jittersource', 'me.par.Jitter > 0'), ('Jitterevery', 'me.par.Jitter > 0'),
			 ('Jitterdecay', 'me.par.Jitter > 0')):
	getattr(comp.par, n).enableExpr = e

# ---------------------------------------------------------------------------
# util
# ---------------------------------------------------------------------------
MARK = chr(10) + '# ---- build8: Marquee y Jitter ----' + chr(10)
UTIL8 = MARK + '''MBLOCK = ['mo', 'mp', 'md', 'mz']                 # rótulo: inicio del recorrido, periodo, sentido
MAXCOPY = 40

if MBLOCK not in CHANS:
	CHANS.append(MBLOCK)
if MBLOCK not in DCHANS:
	DCHANS.append(MBLOCK)

if '_layout_base8' not in globals():                 # antes de redefinirlas
	_layout_base8 = layout                           # después de Fit Text to Cell: las copias no encogen nada
	_annotate_base8 = annotate
	_anim_on_base8 = anim_on
	_anim_values_base8 = anim_values
	_box_base8 = _box
	_emit_base8 = _emit
	_to_arrays_base8 = _to_arrays_b1


def marquee_on(comp):
	return float(pv(comp, 'Marquee', 0.0)) > 0.0 and pv(comp, 'Composition', 'center') != 'path'


def anim_on(comp):
	return _anim_on_base8(comp) or marquee_on(comp) or float(pv(comp, 'Jitter', 0.0)) > 0.0


def _along(g):
	a = g.get('A', 0.0)
	return g['X'] * math.cos(a) + g['Y'] * math.sin(a), -g['X'] * math.sin(a) + g['Y'] * math.cos(a)


def marquee(comp, out, W, H):
	"""Filas (misma línea base) → periodo y sentido de cada una; en Repeat, copias hasta cubrir el recorrido."""
	rows = {}
	for g in out:
		a = g.get('A', 0.0)
		rows.setdefault((g.get('unit', 0), round(a, 3), round(_along(g)[1] / 2.0)), []).append(g)
	turned = abs(float(pv(comp, 'Rotate', 0.0))) > 1e-3
	mode, gapk = pv(comp, 'Marqueefill', 'repeat'), float(pv(comp, 'Marqueegap', 1.0))
	way = pv(comp, 'Marqueedir', 'alternate')
	order, count = sorted(rows, key=lambda k: (k[0], k[1], -k[2])), {}
	new = []
	for key in order:
		row = rows[key]
		i = count[key[0]] = count.get(key[0], -1) + 1
		d = -1.0 if way == 'left' or (way == 'alternate' and i % 2 == 0) else 1.0
		x0 = min(_along(g)[0] for g in row)
		unit = max(_along(g)[0] + g['adv'] for g in row) - x0
		span = math.hypot(W, H) if turned or abs(key[1]) > 1e-3 else float(W)
		need = span + 2.0 * unit
		if mode == 'repeat':
			step = max(unit + gapk * max(g['size'] for g in row), 8.0)
			k = max(1, min(int(math.ceil(need / step)), MAXCOPY))
		else:
			step, k = need, 1
		for j in range(k):
			for g in row:
				c, s = math.cos(g.get('A', 0.0)), math.sin(g.get('A', 0.0))
				new.append(dict(g, X=g['X'] + j * step * c, Y=g['Y'] + j * step * s,
								lid=(g.get('lid', 0), j), cp=(g.get('cp', 0), j),
								mq=(_along(g)[0] - x0 + j * step, unit, k * step, d)))
	return new


def annotate(comp, out):
	"""+ inicio del recorrido de cada letra: un ancho de fila antes del borde (el salto queda fuera de cuadro)."""
	_annotate_base8(comp, out)
	W, H = layout_size(comp)
	for g in out:
		mq = g.get('mq')
		if mq is None:
			g['mo'], g['mp'], g['md'] = 0.0, 0.0, 0.0
			continue
		a = g.get('A', 0.0)
		lo = min(x * math.cos(a) + y * math.sin(a) for x in (0.0, W) for y in (0.0, H))
		g['mo'], g['mp'], g['md'] = lo - mq[1], mq[2], mq[3]


def to_marquee_arrays(a, out):
	for i, g in enumerate(out):
		a['mo'][i], a['mp'][i], a['md'][i] = g['mo'], g['mp'], g['md']
	return a


def hit_uniform(comp):
	"""(beats desde el último golpe, hay golpes). Solo se lee el reloj con Jitter On = Audio Hit."""
	d = comp.op('audiomod')
	if (d is None or float(pv(comp, 'Jitter', 0.0)) <= 0.0 or pv(comp, 'Jittersource', 'beat') != 'hit'
			or not d.module.hits_live(comp)):
		return (0.0, 0.0)
	return (min(d.module.hit_age(comp), 1000.0) * rate(comp), 1.0)


def anim_values(comp):
	vals = _anim_values_base8(comp)
	W = layout_size(comp)[0]
	clip = marquee_on(comp) and grid_on(comp) and int(pv(comp, 'Gridcols', 1)) > 1
	vals['uMarquee'] = (float(pv(comp, 'Marquee', 0.0)) * canvas(comp)[0] / 4.0 if marquee_on(comp) else 0.0,
						float(clip), float(W), 0.0)
	size = float(pv(comp, 'Size', 0.1)) * layout_size(comp)[1]
	vals['uJitter'] = (float(pv(comp, 'Jitter', 0.0)) * size, float(pv(comp, 'Jitterevery', '1')),
					   float(pv(comp, 'Jitterdecay', 0.5)), 0.0)
	return vals


def layout(comp, segs, W, H):
	out = _layout_base8(comp, segs, W, H)
	if marquee_on(comp) and out:
		out = marquee(comp, out, W, H)
	return out


def _to_arrays_b1(comp, out):
	return to_marquee_arrays(_to_arrays_base8(comp, out), out)


def _box(comp, grp):
	b = _box_base8(comp, grp)
	g = grp[0]
	b['mq'] = (g.get('mo', 0.0), g.get('mp', 0.0), g.get('md', 0.0), 0.0)
	return b


def _emit(D, b, cx, cy, hl, hh, w, rnd, col, kind):
	_emit_base8(D, b, cx, cy, hl, hh, w, rnd, col, kind)
	D[-1] = D[-1] + tuple(b.get('mq', (0.0, 0.0, 0.0, 0.0)))
'''

ut = comp.op('util')
txt = ut.text
if MARK in txt:
	txt = txt[:txt.index(MARK)]
ut.text = txt + UTIL8

# ---------------------------------------------------------------------------
# instancias y uniforms
# ---------------------------------------------------------------------------
for gn, src in (('glyph_geo', 'null_glyphs'), ('deco_geo', 'null_deco')):
	g = comp.op(gn)
	if g.seq.instance.numBlocks < 6:
		g.seq.instance.numBlocks = 6
	g.par.instance5customop = src
	for c, ch in zip('xyzw', ('mo', 'mp', 'md', 'mz')):
		g.par['instance5custom%s' % c] = ch

for mn in ('glyph_mat', 'deco_mat'):
	mat = comp.op(mn)
	for name in ('uMarquee', 'uJitter', 'uHit'):
		if name not in [mat.par['vec%dname' % b].eval() for b in range(mat.seq.vec.numBlocks)]:
			b = mat.seq.vec.numBlocks
			mat.seq.vec.numBlocks = b + 1
			mat.par['vec%dname' % b] = name
	for b in range(mat.seq.vec.numBlocks):
		if mat.par['vec%dname' % b].eval() == 'uHit':
			for i, c in enumerate('xy'):
				p = mat.par['vec%dvalue%s' % (b, c)]
				p.expr = "op('util').module.hit_uniform(parent())[%d]" % i
				p.mode = ParMode.EXPRESSION

# ---------------------------------------------------------------------------
# shaders (parche sobre build7)
# ---------------------------------------------------------------------------
FUNCS = '''uniform vec4 uMarquee;   // px por beat, recortar a la celda (1), ancho de la celda
uniform vec4 uJitter;    // amplitud (px), cada (beats), caída
uniform vec4 uHit;       // beats desde el último golpe, hay golpes (1)
out vec2 vClip;

// desplazamiento del rótulo para un punto u (a lo largo de la línea); m = inicio, periodo, sentido
float marqueeShift(vec4 m, float u)
{
	if (uMarquee.x <= 0.0 || m.y <= 0.0) return 0.0;
	return mod(u - m.x + m.z * mod(uMotion[0].z * uMarquee.x, m.y), m.y) + m.x - u;
}

vec2 jitter(int id)
{
	if (uJitter.x <= 0.0) return vec2(0.0);
	float ev = max(uJitter.y, 1e-3);
	float ph = uHit.y > 0.5 ? uHit.x / ev : fract(uMotion[0].z / ev);
	float k = max(1.0 - ph / max(uJitter.z, 1e-3), 0.0);
	float step_ = floor(uMotion[0].z * 16.0);           // posición nueva cada 1/16 de beat
	vec2 h = fract(sin(vec2(float(id) * 12.9898 + step_ * 78.233, float(id) * 39.3468 + step_ * 11.135)) * 43758.5453);
	return (h - 0.5) * 2.0 * uJitter.x * k * k;
}

'''

GLYPH = [
	('out Vertex {', FUNCS + 'out Vertex {'),
	('pos = a0.xy + rot2(a0.z) * (loc + vec2(ex, waveY(u)));',
	 'float mq = marqueeShift(TDInstanceCustomAttrib5(), u + ex);\n'
	 '\t\tpos = a0.xy + rot2(a0.z) * (loc + vec2(ex + mq, waveY(u + mq)));'),
	('\tpos = animPos(ci, pos + cellOrigin(ci));\n',
	 '\tvClip = uMarquee.y > 0.5 ? vec2(pos.x, uMarquee.z - pos.x) : vec2(1.0);\n'
	 '\tpos = animPos(ci, pos + cellOrigin(ci)) + jitter(TDInstanceID());\n'),
]
DECOV = [
	('out Vertex {', FUNCS + 'out Vertex {'),
	('pos = a0.xy + rot2(a0.z) * (l + vec2(shift, waveY(u)));',
	 'float mq = marqueeShift(TDInstanceCustomAttrib5(), u - lu + shift);      // el centro de la caja\n'
	 '\t\tpos = a0.xy + rot2(a0.z) * (l + vec2(shift + mq, waveY(u + mq)));'),
	('\tpos = animPos(ci, pos + cellOrigin(ci));\n',
	 '\tvClip = uMarquee.y > 0.5 ? vec2(pos.x, uMarquee.z - pos.x) : vec2(1.0);\n'
	 '\tpos = animPos(ci, pos + cellOrigin(ci));\n'),
]
PIX = [
	('out vec4 oFragColor;', 'in vec2 vClip;\nout vec4 oFragColor;'),
	('\tTDCheckDiscard();\n', '\tTDCheckDiscard();\n\tif (min(vClip.x, vClip.y) < 0.0) discard;\n'),
]

for dn, reps in (('glyph_vertex', GLYPH), ('deco_vertex', DECOV), ('glyph_pixel', PIX), ('deco_pixel', PIX)):
	dat = comp.op(dn)
	t = dat.text.replace(chr(13), '')
	if 'vClip' in t:
		continue
	for old, new in reps:
		if t.count(old) != 1:
			print('build8: AVISO, {}: no encuentro una sola vez {!r}'.format(dn, old))
			continue
		t = t.replace(old, new)
	dat.text = t

ut.module.compose(comp)
print('build8: OK', VERSION)
