# typeGEN — build7 (1.3.0): página Animate (Drift, Expand, Wave, Zoom Pulse, Reveal), a tempo
# Ejecutar DENTRO del COMP, DESPUÉS de build1 → 2 → 3 → 4 → 6 (build5 solo exporta).
#
#   Todo se calcula en los vertex shaders de las letras y los adornos con el reloj de beats (uMotion.z): sin Python
#   por frame. Python (compose) solo deja, por letra y por adorno, su distancia al ancla de la línea y su turno en
#   el Reveal (quinto bloque de instancia: e0, e1, eo, en) y escribe los uniforms. Con las cantidades en 0 y Reveal
#   Off la imagen es la de siempre y la salida se congela como antes.

comp = me.parent()
VERSION = '1.3.0'

# ---------------------------------------------------------------------------
# parámetros
# ---------------------------------------------------------------------------
BEATS = ['1', '2', '4', '8', '16', '32']
BEATS_PULSE = ['1/4', '1/2', '1', '2', '4', '8']


def val_of(label):
	return str(eval(label)) if '/' in label else label


pg = None
for x in comp.customPages:
	if x.name == 'Animate':
		pg = x
if pg is None:
	pg = comp.appendCustomPage('Animate')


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


def beats_menu(name, label, items, default):
	menu(name, label, [val_of(i) for i in items], items, default)


num('Driftx', 'Drift X (× width)', 0.0, 0.2)
num('Drifty', 'Drift Y (× height)', 0.0, 0.2)
beats_menu('Driftcycle', 'Drift Cycle (beats)', BEATS, '8')
num('Driftphase', 'Drift Phase Y (turns)', 0.25, 1.0)
num('Expand', 'Expand (× spacing)', 0.0, 1.0, True)
beats_menu('Expandcycle', 'Expand Cycle (beats)', BEATS, '4')
menu('Expandshape', 'Expand Shape', ['breathe', 'hit'], ['Breathe', 'Hit on Beat'], 'breathe')
num('Wave', 'Wave Height (× letter size)', 0.0, 1.0, True)
num('Wavelength', 'Wave Length (× width)', 0.5, 2.0)
beats_menu('Wavecycle', 'Wave Cycle (beats)', BEATS, '2')
num('Zoom', 'Zoom Pulse (scale)', 0.0, 0.3, True)
beats_menu('Zoomevery', 'Zoom Every (beats)', BEATS_PULSE, '1')
num('Zoomdecay', 'Zoom Decay', 0.5, 1.0)
menu('Reveal', 'Reveal', ['off', 'letters', 'words', 'lines'], ['Off', 'Letters', 'Words', 'Lines'], 'off', True)
beats_menu('Revealcycle', 'Reveal Cycle (beats)', BEATS, '8')
num('Revealtime', 'Reveal Time (of cycle)', 0.5, 1.0)
num('Revealfade', 'Reveal Softness (units)', 1.0, 4.0)

for n, e in (('Driftcycle', 'me.par.Driftx > 0 or me.par.Drifty > 0'), ('Driftphase', 'me.par.Drifty > 0'),
			 ('Expandcycle', 'me.par.Expand > 0'), ('Expandshape', 'me.par.Expand > 0'),
			 ('Wavelength', 'me.par.Wave > 0'), ('Wavecycle', 'me.par.Wave > 0'),
			 ('Zoomevery', 'me.par.Zoom > 0'), ('Zoomdecay', 'me.par.Zoom > 0'),
			 ('Revealcycle', "me.par.Reveal != 'off'"), ('Revealtime', "me.par.Reveal != 'off'"),
			 ('Revealfade', "me.par.Reveal != 'off'")):
	getattr(comp.par, n).enableExpr = e

names = [x.name for x in comp.customPages if x.name != 'Animate']
names.insert(names.index('Grid') + 1, 'Animate')
comp.sortCustomPages(*names)

# ---------------------------------------------------------------------------
# util
# ---------------------------------------------------------------------------
MARK = chr(10) + '# ---- build7: Animate ----' + chr(10)
UTIL7 = MARK + '''ABLOCK = ['e0', 'e1', 'eo', 'en']                  # distancia al ancla (letra: e0 = e1), turno y total del Reveal
UNIFORMS = ('uDrift', 'uExpand', 'uWave', 'uZoom', 'uReveal', 'uView')


def anim_on(comp):
	return (any(float(pv(comp, n, 0.0)) > 0.0 for n in ('Driftx', 'Drifty', 'Expand', 'Wave', 'Zoom'))
			or pv(comp, 'Reveal', 'off') != 'off')


def annotate(comp, out):
	"""A cada letra: distancia horizontal (en su línea) al ancla de la expansión y turno en el Reveal."""
	W = layout_size(comp)[0]
	m = float(pv(comp, 'Margin', 0.06)) * min(layout_size(comp))
	ox = float(pv(comp, 'Posx', 0.0)) * W
	mode = pv(comp, 'Reveal', 'off')
	lines, centers = {}, []
	for i, g in enumerate(out):
		a = g.get('A', 0.0)
		if g.get('P'):
			uc = g['X']                                  # ya es el centro a lo largo del trazo
			key = (g.get('unit', 0), str(g.get('cp', 0)))
		else:
			uc = g['X'] * math.cos(a) + g['Y'] * math.sin(a) + g['adv'] / 2.0
			key = (g.get('unit', 0), g.get('lid', 0))
		centers.append(uc)
		lines.setdefault(key, []).append(i)
	for idx in lines.values():
		x0 = min(centers[i] - out[i]['adv'] / 2.0 for i in idx)
		x1 = max(centers[i] + out[i]['adv'] / 2.0 for i in idx)
		anchor = (x0 + x1) / 2.0
		g0 = out[idx[0]]
		if not g0.get('P') and abs(g0.get('A', 0.0)) < 1e-4:     # línea horizontal pegada a un margen: crece hacia dentro
			left, right = x0 - ox <= m + 2.0, x1 - ox >= W - m - 2.0
			if left and not right:
				anchor = x0
			elif right and not left:
				anchor = x1
		for i in idx:
			out[i]['ex'] = centers[i] - anchor
	count, last = {}, {}
	for g in out:
		u = g.get('unit', 0)
		key = (g.get('lid', 0), str(g.get('cp', 0)), g['word'] if mode == 'words' else None)
		if mode in ('words', 'lines'):
			if last.get(u) != key:
				last[u] = key
				count[u] = count.get(u, 0) + 1
			g['eo'] = float(count[u] - 1)
		else:
			g['eo'] = float(count.get(u, 0))
			count[u] = count.get(u, 0) + 1
	for g in out:
		g['en'] = float(count.get(g.get('unit', 0), 1))


if ABLOCK not in CHANS:
	CHANS.append(ABLOCK)
if ABLOCK not in DCHANS:
	DCHANS.append(ABLOCK)

if '_to_arrays_base7' not in globals():
	_to_arrays_base7 = _to_arrays_b1                     # antes de las copias por celda (build4)
	_box_base7 = _box
	_emit_base7 = _emit
	_compose_base7 = compose
	_moving_base7 = moving
	_line_metrics_base7 = line_metrics


def _to_arrays_b1(comp, out):
	annotate(comp, out)
	a = _to_arrays_base7(comp, out)
	for i, g in enumerate(out):
		a['e0'][i] = a['e1'][i] = g['ex']
		a['eo'][i], a['en'][i] = g['eo'], g['en']
	return a


def _box(comp, grp):
	b = _box_base7(comp, grp)
	b['anim'] = (min(g.get('ex', 0.0) for g in grp), max(g.get('ex', 0.0) for g in grp),
				 min(g.get('eo', 0.0) for g in grp), grp[0].get('en', 1.0))
	return b


def _emit(D, b, cx, cy, hl, hh, w, rnd, col, kind):
	_emit_base7(D, b, cx, cy, hl, hh, w, rnd, col, kind)
	D[-1] = D[-1] + tuple(b.get('anim', (0.0, 0.0, 0.0, 1.0)))


def line_metrics(comp, out):
	"""Fill Canvas: Drift Y y Wave mueven las filas, así que cada una ocupa más."""
	_line_metrics_base7(comp, out)
	L = LINES.get(comp.path)
	if L is not None:
		extra = float(pv(comp, 'Drifty', 0.0)) * canvas(comp)[1] + float(pv(comp, 'Wave', 0.0)) * L['size']
		L['lo'] -= extra
		L['hi'] += extra


def anim_values(comp):
	W, H = canvas(comp)
	vw, vh = layout_size(comp)
	lines = grid_on(comp) and pv(comp, 'Gridrowsmode', 'divide') == 'lines'
	reveal = pv(comp, 'Reveal', 'off') != 'off'
	# en un trazado con Fit / Repeat no hay sitio para expandir: las copias se pisarían
	full = pv(comp, 'Composition', 'center') == 'path' and pv(comp, 'Pathfill', 'natural') != 'natural'
	return {
		'uDrift': (float(pv(comp, 'Driftx', 0.0)) * W, float(pv(comp, 'Drifty', 0.0)) * H,
				   float(pv(comp, 'Driftcycle', '8')), float(pv(comp, 'Driftphase', 0.25))),
		'uExpand': (0.0 if full else float(pv(comp, 'Expand', 0.0)),float(pv(comp, 'Expandcycle', '4')),
					float(pv(comp, 'Expandshape', 'breathe') == 'hit'), 0.0),
		'uWave': (float(pv(comp, 'Wave', 0.0)) * float(pv(comp, 'Size', 0.1)) * vh,
				  float(pv(comp, 'Wavelength', 0.5)) * W, float(pv(comp, 'Wavecycle', '2')), 0.0),
		'uZoom': (float(pv(comp, 'Zoom', 0.0)), float(pv(comp, 'Zoomevery', '1')),
				  float(pv(comp, 'Zoomdecay', 0.5)), 0.0),
		'uReveal': (float(reveal), float(pv(comp, 'Revealcycle', '8')), float(pv(comp, 'Revealtime', 0.5)),
					float(pv(comp, 'Revealfade', 1.0))),
		'uView': (vw, vh, float(lines), 0.0),
	}


def anim_uniforms(comp):
	vals = anim_values(comp)
	for mn in ('glyph_mat', 'deco_mat'):
		mat = comp.op(mn)
		for b in range(mat.seq.vec.numBlocks):
			v = vals.get(mat.par['vec%dname' % b].eval())
			if v is None:
				continue
			for c, x in zip('xyzw', v):
				p = mat.par['vec%dvalue%s' % (b, c)]
				if abs(p.eval() - x) > 1e-6:
					p.val = x


def compose(comp):
	out = _compose_base7(comp)
	anim_uniforms(comp)
	return out


def moving(comp):
	return anim_on(comp) or _moving_base7(comp)
'''

ut = comp.op('util')
txt = ut.text
if MARK in txt:
	txt = txt[:txt.index(MARK)]
ut.text = txt + UTIL7

# ---------------------------------------------------------------------------
# instancias y uniforms
# ---------------------------------------------------------------------------
for gn, src in (('glyph_geo', 'null_glyphs'), ('deco_geo', 'null_deco')):
	g = comp.op(gn)
	if g.seq.instance.numBlocks < 5:
		g.seq.instance.numBlocks = 5
	g.par.instance4customop = src
	for c, ch in zip('xyzw', ('e0', 'e1', 'eo', 'en')):
		g.par['instance4custom%s' % c] = ch

for mn in ('glyph_mat', 'deco_mat'):
	mat = comp.op(mn)
	for name in ('uDrift', 'uExpand', 'uWave', 'uZoom', 'uReveal', 'uView'):
		if name not in [mat.par['vec%dname' % b].eval() for b in range(mat.seq.vec.numBlocks)]:
			b = mat.seq.vec.numBlocks
			mat.seq.vec.numBlocks = b + 1
			mat.par['vec%dname' % b] = name

# ---------------------------------------------------------------------------
# shaders (parche sobre build2 → 4)
# ---------------------------------------------------------------------------
FUNCS = '''uniform vec4 uDrift;     // amplitud x, y (px), ciclo (beats), fase de y (vueltas)
uniform vec4 uExpand;    // cantidad, ciclo (beats), golpe (1)
uniform vec4 uWave;      // altura (px), longitud (px), ciclo (beats)
uniform vec4 uZoom;      // escala, cada (beats), caída
uniform vec4 uReveal;    // activo (1), ciclo (beats), parte del ciclo que tarda, suavidad (turnos)
uniform vec4 uView;      // celda ancho, alto (px), Rows Mode Lines (1)

float expandK()
{
	if (uExpand.x <= 0.0) return 0.0;
	float ph = fract(uMotion[0].z / max(uExpand.y, 1e-3));
	return uExpand.x * (uExpand.z > 0.5 ? (1.0 - ph) * (1.0 - ph) : 0.5 - 0.5 * cos(6.28318530718 * ph));
}

float waveY(float u)
{
	if (uWave.x <= 0.0) return 0.0;
	return uWave.x * sin(6.28318530718 * (u / max(uWave.y, 1.0) - fract(uMotion[0].z / max(uWave.z, 1e-3))));
}

// Zoom Pulse alrededor del centro de la celda (o del lienzo) y Drift de todo el texto
vec2 animPos(int ci, vec2 pos)
{
	if (uZoom.x > 0.0) {
		vec2 c = cellOrigin(ci) + 0.5 * uView.xy;
		if (uView.z > 0.5) c.y = 0.5 * uRes.y;
		float k = max(1.0 - fract(uMotion[0].z / max(uZoom.y, 1e-3)) / max(uZoom.z, 1e-3), 0.0);
		pos = c + (pos - c) * (1.0 + uZoom.x * k * k);
	}
	float a = fract(uMotion[0].z / max(uDrift.z, 1e-3));
	return pos + uDrift.xy * sin(6.28318530718 * vec2(a, a + uDrift.w));
}

float revealVis(float order, float total)
{
	if (uReveal.x < 0.5) return 1.0;
	float s = max(uReveal.w, 1e-3);
	float t = clamp(fract(uMotion[0].z / max(uReveal.y, 1e-3)) / max(uReveal.z, 1e-3), 0.0, 1.0);
	return clamp((t * (total - 1.0 + s) - order) / s, 0.0, 1.0);
}

'''

GLYPH = [
	('out Vertex {', FUNCS + 'out Vertex {'),
	('\tvec2 pos;\n\tfloat vis = 1.0;\n',
	 '\tvec2 pos;\n\tfloat vis = 1.0;\n\tvec4 a4 = TDInstanceCustomAttrib4();\n\tfloat ex = a4.x * expandK();\n'),
	('float s = cellPath(ci, a0.x);', 'float s = cellPath(ci, a0.x + ex);'),
	('pos = pathToCanvas(pt.xy) + n * a0.y + ', 'pos = pathToCanvas(pt.xy) + n * (a0.y + waveY(a0.x)) + '),
	('pos = a0.xy + rot2(a0.z) * loc;',
	 'vec2 dir = vec2(cos(a0.z), sin(a0.z));\n\t\tfloat u = dot(a0.xy, dir) + (0.5 * at.x - a1.z) * a0.w;\n'
	 '\t\tpos = a0.xy + rot2(a0.z) * (loc + vec2(ex, waveY(u)));'),
	('\tpos += cellOrigin(ci);\n\tvis *= cellVis(ci);\n',
	 '\tpos = animPos(ci, pos + cellOrigin(ci));\n\tvis *= cellVis(ci) * revealVis(a4.z, a4.w);\n'),
]
DECOV = [
	('out Vertex {', FUNCS + 'out Vertex {'),
	('\tfloat m = 0.5 * a1.z + 1.5;\n\tvec2 l = (q * 2.0 - 1.0) * (a1.xy + m);\n',
	 '\tfloat m = 0.5 * a1.z + 1.5;\n\tvec4 a4 = TDInstanceCustomAttrib4();\n\tfloat k = expandK();\n'
	 '\tfloat rest = a1.x;\n\ta1.x += 0.5 * (a4.y - a4.x) * k;\n\tfloat shift = 0.5 * (a4.x + a4.y) * k;\n'
	 '\tvec2 l = (q * 2.0 - 1.0) * (a1.xy + m);\n\tfloat lu = l.x * (rest + m) / (a1.x + m);      // para que la ola siga a las letras\n'),
	('float sc = cellPath(ci, a0.x);', 'float sc = cellPath(ci, a0.x + shift);'),
	('pos = pathToCanvas(pt.xy) + n * (a0.y + l.y);', 'pos = pathToCanvas(pt.xy) + n * (a0.y + l.y + waveY(a0.x + lu));'),
	('pos = a0.xy + rot2(a0.z) * l;',
	 'float u = dot(a0.xy, vec2(cos(a0.z), sin(a0.z))) + lu;\n\t\tpos = a0.xy + rot2(a0.z) * (l + vec2(shift, waveY(u)));'),
	('\tpos += cellOrigin(ci);\n\tvis *= cellVis(ci);\n',
	 '\tpos = animPos(ci, pos + cellOrigin(ci));\n\tvis *= cellVis(ci) * revealVis(a4.z, a4.w);\n'),
]

for dn, reps in (('glyph_vertex', GLYPH), ('deco_vertex', DECOV)):
	dat = comp.op(dn)
	t = dat.text.replace(chr(13), '')
	if 'uDrift' in t:
		continue
	for old, new in reps:
		if t.count(old) != 1:
			print('build7: AVISO, {}: no encuentro una sola vez {!r}'.format(dn, old))
			continue
		t = t.replace(old, new)
	dat.text = t

ut.module.compose(comp)
print('build7: OK', VERSION)
