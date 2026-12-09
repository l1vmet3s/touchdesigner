# metroGEN — build3: trenes que recorren la red, paran en las estaciones y avisan de cada llegada (out2)
# Ejecutar DENTRO del COMP DESPUÉS de build2 (re-ejecutar build1 o build2 obliga a re-ejecutar build3: reescriben el
# shader y el util). Idempotente; conserva los valores del panel.
#
#   Página Trains:
#   - Trains On, Trains per Line (1–8), Motion Continuous (velocidad en celdas por segundo o por beat) o Hop per Beat
#     (de estación en estación, una cada Hop beats: la llegada cae en el beat).
#   - Dwell: parada en cada estación (Continuous: × el tramo medio; Hop: parte del salto parado).
#   - Direction Both Ways (ida y vuelta; en las líneas circulares, la mitad en cada sentido) / One Way (en las líneas
#     abiertas el tren se desvanece en el final y vuelve a salir del principio). Easing Smooth (frena y arranca) / Linear.
#   - Train Length / Width / Outline, Trail (estela que se alarga con la velocidad) y Trail Opacity,
#     Train Color Fill / Line / Custom.
#   Solo se ven en la parte dibujada de su línea (Draw / Erase).
#
#   Red: tr_rate (celdas/s) → tr_speed → null_tclock (Cook Always) | null_beats → trains_calc (Script CHOP, 8 muestras
#   por línea: s, dir, vis, trail) → trains_tex (CHOP to TOP rgba32f) → draw_glsl entrada 1.
#   trains_calc → train_events (arrive, arrivals, total, line, stop, trains) → null_events → out2.
#   Datos nuevos de pack: comp.storage['metro_lines'] = paradas (longitud de arco) por línea.

comp = me.parent()
TAG = 'build3'

def setpar(o, name, val):
	p = getattr(o.par, name, None)
	if p is None:
		print('{}: AVISO, {} no tiene par {}'.format(TAG, o.path, name))
		return None
	try:
		p.val = val
	except Exception as e:
		print('{}: AVISO, {}.{} = {!r}: {}'.format(TAG, o.path, name, val, e))
	return p

def setexpr(o, name, expr):
	p = getattr(o.par, name, None)
	if p is None:
		print('{}: AVISO, {} no tiene par {}'.format(TAG, o.path, name))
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

def color(pg, name, label, rgb):
	p0 = getattr(comp.par, name + 'r', None)
	new = p0 is None
	ps = pg.appendRGB(name, label=label) if new else list(p0.tuplet)
	if not new:
		ps[0].label = label
	for p, v in zip(ps, rgb):
		p.default = v
		if new:
			p.val = v
	return ps[0]

for need in ('util', 'data', 'draw_glsl', 'draw_shader', 'null_beats', 'null_out', 'parexec'):
	assert comp.op(need) is not None, '{}: falta {} (ejecutar antes build1 y build2)'.format(TAG, need)

# ---------------------------------------------------------------------------
# 1. Parámetros
# ---------------------------------------------------------------------------
pg = page('Trains')
toggle(pg, 'Trainson', 'Trains On', True)
num(pg, 'i', 'Trainsperline', 'Trains per Line', 2, 1, 8, (True, True))
menu(pg, 'Trainmotion', 'Motion', ['speed', 'hop'], ['Continuous', 'Hop per Beat'], 'speed')
num(pg, 'f', 'Trainspeed', 'Speed', 3.0, 0.0, 20.0)
menu(pg, 'Speedunit', 'Speed Unit', ['seconds', 'beats'], ['Cells per Second', 'Cells per Beat'], 'seconds')
HOP = ['0.25', '0.5', '1', '2', '4', '8']
menu(pg, 'Hop', 'Hop (beats)', HOP, ['1/4', '1/2', '1', '2', '4', '8'], '1')
num(pg, 'f', 'Dwell', 'Dwell', 0.5, 0.0, 4.0)
menu(pg, 'Traindirection', 'Direction', ['both', 'oneway'], ['Both Ways', 'One Way'], 'both')
menu(pg, 'Traineasing', 'Easing', ['smooth', 'linear'], ['Smooth', 'Linear'], 'smooth')
num(pg, 'f', 'Trainlength', 'Train Length', 1.2, 0.1, 6.0)
num(pg, 'f', 'Trainwidth', 'Train Width', 1.8, 0.5, 4.0, (True, True))
toggle(pg, 'Trainoutline', 'Train Outline', True)
num(pg, 'f', 'Trail', 'Trail', 2.5, 0.0, 20.0)
num(pg, 'f', 'Trailopacity', 'Trail Opacity', 0.5, 0.0, 1.0, (True, True))
menu(pg, 'Traincolor', 'Train Color', ['fill', 'line', 'custom'], ['Fill Color', 'Line Color', 'Custom'], 'fill')
color(pg, 'Traincustom', 'Custom Color', (1.0, 0.3, 0.2))
on = 'me.par.Trainson'
for n_ in ('Trainsperline', 'Trainmotion', 'Dwell', 'Traindirection', 'Traineasing', 'Trainlength', 'Trainwidth',
		   'Trainoutline', 'Trail', 'Traincolor'):
	getattr(comp.par, n_).enableExpr = on
comp.par.Trainspeed.enableExpr = on + " and me.par.Trainmotion == 'speed'"
comp.par.Speedunit.enableExpr = on + " and me.par.Trainmotion == 'speed'"
comp.par.Hop.enableExpr = on + " and me.par.Trainmotion == 'hop'"
comp.par.Trailopacity.enableExpr = on + ' and me.par.Trail > 0'
for sub in comp.par.Traincustomr.tuplet:
	sub.enableExpr = on + " and me.par.Traincolor == 'custom'"
try:
	pg.sort('Trainson', 'Trainsperline', 'Trainmotion', 'Trainspeed', 'Speedunit', 'Hop', 'Dwell', 'Traindirection',
			'Traineasing', 'Trainlength', 'Trainwidth', 'Trainoutline', 'Trail', 'Trailopacity', 'Traincolor',
			'Traincustom')
except Exception as e:
	print('{}: AVISO, no pude ordenar Trains: {}'.format(TAG, e))
try:
	order = ['Network', 'Lines', 'Stations', 'Draw', 'Trains', 'Camera', 'Look', 'Tempo', 'Audio', 'Modulate', 'Output',
			 'About']
	comp.sortCustomPages(*[n for n in order if n in [x.name for x in comp.customPages]])
except Exception as e:
	print('{}: AVISO, no pude ordenar páginas: {}'.format(TAG, e))
print('{}: parámetros OK'.format(TAG))

# ---------------------------------------------------------------------------
# 2. util: paradas por línea (en pack) y cálculo de los trenes (tras una marca; re-ejecutable)
# ---------------------------------------------------------------------------
MARK = '\n# ---- build3: trenes ----\n'
UTIL3 = MARK + r'''
TPL = 8           # huecos de tren por línea en la textura (Trains per Line ≤ 8)
_GK = {}
_RC = {}          # tramos y duraciones por (red, línea, sentido, modo, Dwell)

def geom_key(comp):
	"""Los pars que cambian la geometría de las líneas (para saber si las paradas guardadas siguen valiendo)."""
	names = _GK.get(comp.path)
	if names is None:
		names = []
		for pg in comp.customPages:
			if pg.name == 'Network':
				names += [p.name for p in pg.pars if p.style != 'Pulse']
		names += ['Linewidth', 'Cornerradius', 'Bundlegap']
		_GK[comp.path] = names
	return tuple(str(pv(comp, n, '')) for n in names)

def store_lines(comp, net, stations, Llen):
	"""Paradas de cada línea en longitud de arco (estaciones, finales y correspondencias), para los trenes."""
	out = []
	for k in range(len(Llen)):
		L = float(Llen[k])
		closed = bool(net['lines'][k]['closed'])
		st = sorted(float(s['ls'][0][1]) % L if (closed and L > 0) else float(s['ls'][0][1])
					for s in stations if s['kind'] in (0, 2, 3) and s['line'] == k and s.get('ls'))
		pts = []
		for x in st:
			if not pts or x - pts[-1] > 0.3:
				pts.append(x)
		if closed:
			if len(pts) > 1 and pts[0] + L - pts[-1] < 0.3:
				pts.pop()
			if not pts:
				pts = [0.0]
		else:
			if not pts or pts[0] > 0.3:
				pts.insert(0, 0.0)
			pts[0] = 0.0
			if len(pts) < 2 or L - pts[-1] > 0.3:
				pts.append(L)
			pts[-1] = L
		out.append({'L': L, 'closed': closed, 'stops': pts})
	comp.store('metro_lines', {'key': geom_key(comp), 'lines': out})

def _lines_info(comp):
	key = geom_key(comp)
	st = comp.fetch('metro_lines', None, search=False)
	if not isinstance(st, dict) or st.get('key') != key:
		comp.op('data').cook(force=True)
		st = comp.fetch('metro_lines', None, search=False)
	return (st['lines'], key) if isinstance(st, dict) else ([], key)

def train_rate(comp):
	"""Celdas por segundo del reloj de los trenes (0 si están apagados o van a saltos)."""
	if not pv(comp, 'Trainson', False) or pv(comp, 'Trainmotion', 'speed') != 'speed':
		return 0.0
	v = float(pv(comp, 'Trainspeed', 3.0))
	if pv(comp, 'Speedunit', 'seconds') == 'beats':
		v *= rate(comp)
	return v

def _route(ln, rev, oneway):
	"""Tramos de una vuelta: (s0, s1, salto, nº de parada de salida)."""
	pts = ln['stops']
	L = ln['L']
	n = len(pts)
	legs = []
	if ln['closed']:
		seq = pts + [pts[0] + L]
		if rev:
			for j in reversed(range(n)):
				legs.append((seq[j + 1], seq[j], False, (j + 1) % n))
		else:
			for j in range(n):
				legs.append((seq[j], seq[j + 1], False, j))
		return legs
	for j in range(n - 1):
		legs.append((pts[j], pts[j + 1], False, j))
	if oneway:
		legs.append((pts[-1], pts[0], True, n - 1))
	else:
		for j in reversed(range(n - 1)):
			legs.append((pts[j + 1], pts[j], False, j + 1))
	return legs

def _ease_v(x, smooth):
	"""Posición y velocidad relativa (0..1) de un tramo con o sin frenada."""
	x = min(max(x, 0.0), 1.0)
	if smooth:
		return x * x * (3.0 - 2.0 * x), 6.0 * x * (1.0 - x) / 1.5
	return x, 1.0

def trains_cook(sop):
	comp = sop.parent()
	sop.clear()
	sop.isTimeSlice = False
	lines, gkey = _lines_info(comp)
	nl = len(lines)
	n = max(1, nl * TPL)
	sop.numSamples = n
	S = [0.0] * n
	D = [1.0] * n
	V = [0.0] * n
	W = [0.0] * n
	ev = comp.fetch('train_ev', None, search=False)
	if not isinstance(ev, dict):
		ev = {'total': 0, 'line': -1, 'stop': -1}
	ev['arrivals'] = 0
	ev['trains'] = 0
	prev = comp.fetch('train_k', None, search=False)
	if not isinstance(prev, dict):
		prev = {}
	cur = {}
	if pv(comp, 'Trainson', False) and nl:
		tpl = min(max(int(pv(comp, 'Trainsperline', 2)), 1), TPL)
		hop = pv(comp, 'Trainmotion', 'speed') == 'hop'
		oneway = pv(comp, 'Traindirection', 'both') == 'oneway'
		smooth = pv(comp, 'Traineasing', 'smooth') == 'smooth'
		dwell = max(float(pv(comp, 'Dwell', 0.5)), 0.0)
		seed = int(pv(comp, 'Seed', 0))
		if hop:
			clock = float(comp.op('null_beats')['beats'].eval()) / max(float(pv(comp, 'Hop', '1')), 1e-3)
			wf = dwell / (1.0 + dwell)
		else:
			clock = float(comp.op('null_tclock')['d'].eval())
		for k, ln in enumerate(lines):
			L = ln['L']
			if L < 1e-3:
				continue
			rnd = random.Random(seed * 7 + k * 131 + 11).random()
			for i in range(tpl):
				rev = ln['closed'] and not oneway and (i % 2 == 1)
				rk = (comp.path, gkey, k, rev, oneway, hop, dwell)
				cached = _RC.get(rk)
				if cached is None:
					legs = _route(ln, rev, oneway)
					if hop:
						dur = [1.0] * len(legs)
					else:
						gm = [abs(b - a) for a, b, jp, _ in legs if not jp]
						meang = sum(gm) / max(len(gm), 1)
						Dw = dwell * meang
						J = max(2.0 * Dw, 0.6 * meang, 1e-3)
						dur = [J if jp else Dw + max(abs(b - a), 1e-3) for a, b, jp, _ in legs]
					if len(_RC) > 512:
						_RC.clear()
					cached = _RC[rk] = (legs, dur, sum(dur))
				legs, dur, T = cached
				nlg = len(legs)
				if not nlg:
					continue
				if hop:
					ph = float(round(i * nlg / float(tpl)) + int(rnd * nlg))
				if not hop:
					ph = (i / float(tpl) + rnd) * T
				c = clock + ph
				per = math.floor(c / T)
				r = c - per * T
				j = 0
				acc = 0.0
				while j < nlg - 1 and r >= acc + dur[j]:
					acc += dur[j]
					j += 1
				q = r - acc
				s0, s1, jp, stop = legs[j]
				vis, spd = 1.0, 0.0
				if jp:
					f = q / dur[j]
					s = s1 if f >= 0.5 else s0
					vis = abs(2.0 * f - 1.0)
					vis = vis * vis * (3.0 - 2.0 * vis)
				elif hop:
					if q < wf:
						s = s0
					else:
						e, spd = _ease_v((q - wf) / max(1.0 - wf, 1e-6), smooth)
						s = s0 + (s1 - s0) * e
				else:
					Dw = dur[j] - max(abs(s1 - s0), 1e-3)
					if q < Dw:
						s = s0
					else:
						e, spd = _ease_v((q - Dw) / max(abs(s1 - s0), 1e-3), smooth)
						s = s0 + (s1 - s0) * e
				if ln['closed']:
					s = s % L
				idx = k * TPL + i
				S[idx] = s
				D[idx] = 1.0 if (s1 - s0) >= 0 or jp else -1.0
				V[idx] = vis
				W[idx] = spd
				ev['trains'] += 1
				# llegadas: cada tramo empieza en una parada
				K = int(per) * nlg + j
				key = (k, i)
				cur[key] = (K, nlg)
				if key in prev and prev[key][1] == nlg:
					dk = K - prev[key][0]
					if 0 < dk <= nlg:
						ev['arrivals'] += dk
						ev['line'] = k
						ev['stop'] = stop
	ev['total'] += ev['arrivals']
	comp.store('train_k', cur)
	comp.store('train_ev', ev)
	for name, arr in (('s', S), ('dir', D), ('vis', V), ('trail', W)):
		ch = sop.appendChan(name)
		ch.vals = arr
	return

def events_cook(sop):
	comp = sop.parent()
	sop.clear()
	sop.isTimeSlice = False
	sop.numSamples = 1
	ev = comp.fetch('train_ev', None, search=False) or {}
	if not pv(comp, 'Trainson', False):
		ev = dict(ev, arrivals=0, trains=0)
	a = int(ev.get('arrivals', 0))
	for name, v in (('arrive', 1.0 if a > 0 else 0.0), ('arrivals', a), ('total', ev.get('total', 0)),
					('line', ev.get('line', -1)), ('stop', ev.get('stop', -1)), ('trains', ev.get('trains', 0))):
		sop.appendChan(name).vals = [float(v)]
	return
'''
ut = comp.op('util')
txt = ut.text
if MARK in txt:
	txt = txt[:txt.index(MARK)]
# pack (de build2): guarda las paradas y deja sitio en la rejilla para el ancho del tren
A_OLD = "\tcomp.store('metro_stats',"
A_NEW = "\tstore_lines(comp, net, stations, Llen)\n\tcomp.store('metro_stats',"
B_OLD = "\tpad_l = w * 0.5 + 0.12\n"
B_NEW = "\tpad_l = max(w * 0.5, float(pv(comp, 'Trainwidth', 1.8)) * w * 0.5) + 0.12\n"
MARK2 = '\n# ---- build2: draw, tempo, estilos ----\n'
assert MARK2 in txt, '{}: falta la sección de build2 en util'.format(TAG)
head, b2 = txt.split(MARK2, 1)          # solo el pack de build2 (el de build1 queda redefinido)
if A_NEW not in b2:
	assert b2.count(A_OLD) == 1, '{}: no encuentro metro_stats en el pack de build2'.format(TAG)
	b2 = b2.replace(A_OLD, A_NEW)
if B_NEW not in b2:
	assert b2.count(B_OLD) == 1, '{}: no encuentro pad_l en el pack de build2'.format(TAG)
	b2 = b2.replace(B_OLD, B_NEW)
txt = head + MARK2 + b2
ut.text = txt.rstrip('\n') + '\n' + UTIL3

U = "op('util').module."
P = 'parent().par.'

# ---------------------------------------------------------------------------
# 3. Reloj de los trenes y cálculo
# ---------------------------------------------------------------------------
tr = make(constantCHOP, 'tr_rate', 0, -750)
setpar(tr, 'const0name', 'd')
setexpr(tr, 'const0value', U + 'train_rate(parent())')
ts = make(speedCHOP, 'tr_speed', 175, -750)
connect(ts, 0, tr)
nt = make(nullCHOP, 'null_tclock', 350, -750)
connect(nt, 0, ts)
setpar(nt, 'cooktype', 'always')

CB = '''# trains_calc: posición de cada tren (util.trains_cook)
def onSetupParameters(scriptOp):
	return
def onPulse(par):
	return
def onCook(scriptOp):
	op('util').module.trains_cook(scriptOp)
	return
'''
CBE = '''# train_events: llegadas a estación del último frame (util.events_cook)
def onSetupParameters(scriptOp):
	return
def onPulse(par):
	return
def onCook(scriptOp):
	op('util').module.events_cook(scriptOp)
	return
'''
def script_chop(name, cbname, cbtext, x, y):
	d = make(textDAT, cbname, x, y - 125)
	d.par.language = 'python'
	d.text = cbtext
	o = make(scriptCHOP, name, x, y)
	for dd in list(o.docked):
		if dd is not d:
			dd.destroy()
	setpar(o, 'callbacks', cbname)
	return o

tc = script_chop('trains_calc', 'trains_callbacks', CB, 525, -750)
tt = make(choptoTOP, 'trains_tex', 700, -750)
setpar(tt, 'chop', 'trains_calc')
setpar(tt, 'dataformat', 'rgba')
setpar(tt, 'format', 'rgba32float')
setpar(tt, 'inputfiltertype', 'nearest')
te = script_chop('train_events', 'events_callbacks', CBE, 700, -950)
connect(te, 0, tc)
ne = make(nullCHOP, 'null_events', 875, -950)
connect(ne, 0, te)
o2 = make(outCHOP, 'out2', 1050, -950)
connect(o2, 0, ne)
try:
	o2.par.label = 'Arrivals'
except Exception:
	pass

dg = comp.op('draw_glsl')
connect(dg, 1, tt)

# ---------------------------------------------------------------------------
# 4. Shader: trenes encima de líneas y estaciones (parche sobre el de build2)
# ---------------------------------------------------------------------------
sh = comp.op('draw_shader')
s = sh.text
PATCHES = [
	('uniform vec4 uDraw2;  // line fade, -, -, -\n',
	 'uniform vec4 uDraw2;  // line fade, -, -, -\n'
	 'uniform vec4 uTrain;  // trenes por línea (0 = apagados), largo, semiancho, estela (mundo)\n'
	 'uniform vec4 uTrain2; // color (0 fill, 1 línea, 2 propio), opacidad de la estela, contorno, -\n'
	 'uniform vec4 uTrainCol;\n'),
	('vec4 gGlow;\n',
	 'vec4 gGlow;\n'
	 'int gRn;                  // líneas cerca del píxel (para los trenes)\n'
	 'int gRl[12];\n'
	 'float gRd[12], gRs[12], gRL[12];\n'
	 'vec4 gRi[12];\n'),
	('void main()\n',
	 '''// guarda una línea cercana: distancia y posición a lo largo de la línea entera, y sus tramos dibujados
void Rec(int ln, float d, float s, float L, vec4 iv)
{
	if (uTrain.x < 0.5 || gRn >= 12 || d > uTrain.z + 2.0 * gPx)
		return;
	gRl[gRn] = ln; gRd[gRn] = d; gRs[gRn] = s; gRL[gRn] = L; gRi[gRn] = iv;
	gRn++;
}

bool InIv(float s, vec4 iv)
{
	return (s >= iv.x && s <= iv.y) || (iv.w > iv.z && s >= iv.z && s <= iv.w);
}

// trenes: cápsulas a lo largo de su línea (entrada 1: un texel por tren = posición, sentido, visible, velocidad)
// pass 0 = estelas (antes de las estaciones), pass 1 = trenes (encima de todo)
void Trains(int pass)
{
	int tpl = int(uTrain.x + 0.5);
	float hl = uTrain.y * 0.5, hwt = uTrain.z, trl = uTrain.w, ow = uTrain2.z;
	int mode = int(uTrain2.x + 0.5);
	bool full = uDraw.x >= 1.0 && uDraw.y <= 0.0;
	float hw0 = F(4).z * 0.5;                       // semiancho de la línea
	if (pass == 0 && (trl <= 0.0 || uTrain2.y <= 0.0))
		return;
	for (int r = 0; r < gRn; r++) {
		int ln = gRl[r];
		float L = gRL[r], dl = gRd[r];
		bool closed = F(gL0 + ln * 2 + 1).w > 0.5;
		vec3 lc = F(gL0 + ln * 2).rgb;
		vec3 fc = mode == 0 ? uFill.rgb : (mode == 1 ? lc : uTrainCol.rgb);
		for (int i = 0; i < tpl; i++) {
			vec4 t = texelFetch(sTD2DInputs[1], ivec2(ln * 8 + i, 0), 0);
			if (t.z <= 0.0)
				continue;
			if (!full && !InIv(t.x, gRi[r]))
				continue;
			float u = gRs[r] - t.x;
			if (closed)
				u -= L * floor(u / L + 0.5);
			u *= t.y;                               // > 0 = por delante
			if (pass == 0) {
				if (trl > 0.0 && t.w > 0.01 && uTrain2.y > 0.0 && u < hl) {
					float tl = trl * t.w;
					float a = clamp((u + hl + tl) / max(tl, 1e-4), 0.0, 1.0);
					vec3 tc = mode == 1 ? mix(lc, uFill.rgb, 0.55) : fc;   // sobre su línea: más clara
					Comp(tc, Cov(dl - hw0 * mix(0.3, 0.75, a)) * a * a * uTrain2.y * t.z, 0.0);
				}
				continue;
			}
			float d = length(vec2(max(abs(u) - hl, 0.0), dl)) - hwt;
			if (d > 2.0 * gPx)
				continue;
			if (ow > 0.0)
				Comp(uOutl.rgb, Cov(d) * t.z, 0.0);
			Comp(fc, Cov(d + ow) * t.z, 0.0);
		}
	}
}

void main()
'''),
	('\tgGlow = vec4(0.0);\n', '\tgGlow = vec4(0.0);\n\tgRn = 0;\n'),
	('\t\tfloat dmin = 1e9, sb = 0.0, Lc = 1.0;\n',
	 '\t\tfloat dmin = 1e9, sb = 0.0, Lc = 1.0;\n\t\tfloat dfl = 1e9, sfl = 0.0;\n'),
	('''				if (cur >= 0)
					LineComp(cur, dmin, sb, he, Lc, hw);
				cur = ln;
				dmin = 1e9;
''', '''				if (cur >= 0) {
					LineComp(cur, dmin, sb, he, Lc, hw);
					Rec(cur, dfl, sfl, Lc, iv);
				}
				cur = ln;
				dmin = 1e9;
				dfl = 1e9;
'''),
	('''			if (d < dmin) { dmin = d; sb = sn; }
			if (iv.w > iv.z) {''', '''			if (d < dmin) { dmin = d; sb = sn; }
			if (uTrain.x > 0.5) {              // línea entera (los trenes no dependen de lo dibujado)
				float sn2;
				float d2 = ClipDist(a, b, sw, -1.0, 1e9, p, sn2);
				if (d2 < dfl) { dfl = d2; sfl = sn2; }
			}
			if (iv.w > iv.z) {'''),
	('''		if (cur >= 0)
			LineComp(cur, dmin, sb, he, Lc, hw);
''', '''		if (cur >= 0) {
			LineComp(cur, dmin, sb, he, Lc, hw);
			Rec(cur, dfl, sfl, Lc, iv);
		}
'''),
	('\t\t// estaciones, finales', '\t\tTrains(0);\n\n\t\t// estaciones, finales'),
	('\t}\n\tfragColor = TDOutputSwizzle(gAcc);', '\t\tTrains(1);\n\t}\n\tfragColor = TDOutputSwizzle(gAcc);'),
]
if 'void Trains()' in s:
	print('{}: el shader ya tenía los trenes (re-ejecutar build2 antes para reaplicar el parche)'.format(TAG))
else:
	for old, new in PATCHES:
		assert s.count(old) == 1, '{}: el shader de build2 no tiene (o repite): {!r}'.format(TAG, old[:60])
		s = s.replace(old, new)
	sh.text = s

def uniform(g, uname, exprs):
	seq = g.seq.vec
	idx = None
	for n in range(seq.numBlocks):
		if getattr(g.par, 'vec%dname' % n).eval() == uname:
			idx = n
			break
	if idx is None:
		idx = seq.numBlocks
		seq.numBlocks = idx + 1
	setpar(g, 'vec%dname' % idx, uname)
	for cn, e in zip('xyzw', exprs):
		setexpr(g, 'vec%dvalue%s' % (idx, cn), e)

uniform(dg, 'uTrain', ('(' + P + 'Trainsperline.eval() if ' + P + 'Trainson.eval() else 0)', P + 'Trainlength',
					   P + 'Trainwidth * ' + P + 'Linewidth * 0.5', P + 'Trail'))
uniform(dg, 'uTrain2', ("['fill', 'line', 'custom'].index(" + P + 'Traincolor.eval())', P + 'Trailopacity',
						'(' + P + 'Outlinewidth * ' + P + 'Linewidth if ' + P + 'Trainoutline.eval() else 0)', '0'))
uniform(dg, 'uTrainCol', (P + 'Traincustomr', P + 'Traincustomg', P + 'Traincustomb', '1'))

comp.op('data').cook(force=True)
tc.cook(force=True)
print('{}: hecho'.format(TAG), comp.fetch('metro_stats', None), 'trenes:', comp.fetch('train_ev', None))
