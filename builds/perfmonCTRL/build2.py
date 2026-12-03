# perfmonCTRL — build2: tile (fase 2)
# Ejecutar DENTRO del COMP, DESPUÉS de build1 (build1 rehace util: tras re-ejecutarlo, re-ejecutar este). Idempotente.
#
#   util.sample → tile_hook (marca build2): historial en numpy, textos en tile_big / tile_small, uniforms en tile_rows
#   hist_tick (Constant CHOP, cambia en cada muestra) → hist (Script TOP: L × 4 texels, r = valor 0..1, g = nivel, b = válido)
#   tile_big → text_big (Text TOP 34 px) · tile_small → text_small (Text TOP 16 px)
#   hist + text_big + text_small → tile_glsl (filas: textos, gráfica de los últimos History s, barra) → null_tile (opviewer)
#
#   Fila = 96 px: arriba el nombre (FPS, CPU, RAM, GPU), el valor grande en el color del nivel, debajo el dato secundario;
#   a la derecha la gráfica (área + línea coloreadas por el nivel de cada muestra, umbrales en gris) y la barra del valor.

comp = me.parent()

def setpar(o, name, val):
	p = getattr(o.par, name, None)
	if p is None:
		print('build2: AVISO, {} no tiene par {}'.format(o.path, name))
		return None
	try:
		p.val = val
	except Exception as e:
		print('build2: AVISO, {}.{} = {!r}: {}'.format(o.path, name, val, e))
	return p

def setexpr(o, name, expr):
	p = getattr(o.par, name, None)
	if p is None:
		print('build2: AVISO, {} no tiene par {}'.format(o.path, name))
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
	o.viewer = True
	return o

def connect(dst, idx, src):
	ic = dst.inputConnectors[idx]
	if ic.connections and ic.connections[0].owner != src:
		ic.disconnect()
	if not ic.connections:
		ic.connect(src)

# ---------------------------------------------------------------------------
# 1. util: historial, textos y uniforms del tile (se corta en la marca al re-ejecutar)
# ---------------------------------------------------------------------------
MARK = '# ---- build2: tile ----'
UTIL2 = MARK + '''
import numpy as np
TILE_W, ROW_H, LMAX = 640, 96, 1200
LABEL = {'fps': 'FPS', 'cpu': 'CPU', 'ram': 'RAM', 'gpu': 'GPU'}
SHOW = {'fps': 'Showfps', 'cpu': 'Showcpu', 'ram': 'Showram', 'gpu': 'Showgpu'}

def shown(comp):
	return [k for k in ROWS if getattr(comp.par, SHOW[k]).eval()]

def tile_h(comp):
	return ROW_H * max(1, len(shown(comp)))

def hist_len(comp):
	return int(max(8, min(LMAX, round(float(comp.par.History.eval()) * float(comp.par.Rate.eval())))))

def norm(k, v):
	# valor 0..1 de la gráfica y la barra (FPS frente al objetivo; el resto en %); -1 = no disponible
	if k == 'fps':
		return min(1.0, v['fps'] / v['fps_target']) if v['fps_target'] > 0 else -1.0
	x = v[k]
	return min(1.0, x / 100.0) if x >= 0 else -1.0

def hist_push(comp, v, lv):
	s = st(comp)
	L = hist_len(comp)
	h = s.get('hist')
	if h is None or h.shape[1] != L:
		h = np.zeros((4, L, 4), dtype=np.float32)
		s['hist'] = h
		s['hfill'] = 0
	h[:, :-1, :] = h[:, 1:, :]
	for m, k in enumerate(ROWS):
		x = norm(k, v)
		h[m, -1, 0] = max(0.0, x)
		h[m, -1, 1] = float(lv[k])
		h[m, -1, 2] = 1.0 if x >= 0 else 0.0
		h[m, -1, 3] = 1.0
	s['hfill'] = min(L, s.get('hfill', 0) + 1)

def hist_array(comp):
	# lo que escribe el Script TOP hist (fila m = métrica m, columna = de la más vieja a la más nueva)
	h = st(comp).get('hist')
	if h is None:
		return np.zeros((4, 8, 4), dtype=np.float32)
	return h

def fmt(x, nd=1):
	return '%.*f' % (nd, x) if x >= 0 else chr(8212)

def row_texts(k, v, budget):
	dot = '  ' + chr(183) + '  '
	if k == 'fps':
		big = '%d' % round(v['fps'])
		sub = fmt(v['frame_ms']) + ' ms' + dot + 'max ' + fmt(v['frame_max_ms']) + dot + '%d drop' % v['dropped_10s']
	elif k == 'cpu':
		big = fmt(v['cpu'], 0) + ' %'
		sub = 'TD ' + fmt(v['td_cpu_ms']) + ' / ' + fmt(budget) + ' ms per frame'
	elif k == 'ram':
		big = fmt(v['ram'], 0) + ' %'
		sub = fmt(v['ram_used_gb']) + ' / ' + fmt(st_rt[0]) + ' GB' + dot + 'TD ' + fmt(v['td_ram_gb'])
	else:
		big = fmt(v['gpu'], 0) + ' %' if v['gpu'] >= 0 else chr(8212)
		sub = 'VRAM ' + fmt(v['vram_used_gb']) + ' / ' + fmt(st_vt[0]) + ' GB'
		if v['gpu_temp'] >= 0:
			sub += dot + '%d ' % v['gpu_temp'] + chr(176) + 'C'
		sub += dot + 'TD ' + fmt(v['td_vram_gb'], 2)
	return big, sub

st_rt, st_vt = [-1.0], [-1.0]

def tile_hook(comp, v, lv):
	hist_push(comp, v, lv)
	tile_draw(comp, v, lv)

def tile_refresh(comp):
	# redibuja con la última muestra (Active, Show, History, Rate cambian sin que llegue una muestra nueva)
	s = st(comp)
	if s.get('v') is not None:
		if s.get('hist') is not None and s['hist'].shape[1] != hist_len(comp):
			s['hist'] = None
			hist_push(comp, s['v'], s['lv'])
		tile_draw(comp, s['v'], s['lv'])

_on_par_b1 = on_par

def on_par(comp, par):
	_on_par_b1(comp, par)
	if par.name in ('Active', 'Showfps', 'Showcpu', 'Showram', 'Showgpu', 'History', 'Rate'):
		tile_refresh(comp)

def tile_draw(comp, v, lv):
	s = st(comp)
	st_rt[0], st_vt[0] = s.get('rt', -1.0), s.get('vt', -1.0)
	rows = shown(comp)
	H = tile_h(comp)
	budget = 1000.0 / v['fps_target'] if v['fps_target'] > 0 else 0.0
	big, small = [], []
	for i, k in enumerate(rows):
		y0 = H - (i + 1) * ROW_H
		b, sb = row_texts(k, v, budget)
		small.append((16, y0 + 72, LABEL[k]))
		big.append((16, y0 + 34, b))
		small.append((16, y0 + 10, sb))
	if not rows:
		small.append((16, 40, 'no rows shown'))
	for name, rr in (('tile_big', big), ('tile_small', small)):
		d = comp.op(name)
		key = tuple(rr)
		if s.get(name) != key:
			s[name] = key
			d.clear()
			d.appendRow(['x', 'y', 'text'])
			for r in rr:
				d.appendRow([str(r[0]), str(r[1]), r[2]])
	# uniforms (Constant CHOP tile_rows): métrica, nivel, barra, umbrales de cada fila visible
	tr = comp.op('tile_rows')
	p = comp.par
	vals = []
	for i in range(4):
		if i < len(rows):
			k = rows[i]
			m = ROWS.index(k)
			lvl = float(lv[k]) if p.Active.eval() else -1.0
			bar = max(0.0, norm(k, v))
			if k == 'fps':
				w, a = p.Fpswarn.eval() / 100.0, p.Fpsalert.eval() / 100.0
			else:
				w, a = p.Loadwarn.eval() / 100.0, p.Loadalert.eval() / 100.0
			vals.append((float(m), lvl, bar, w, a))
		else:
			vals.append((-1.0, -1.0, 0.0, 0.0, 0.0))
	for i, row in enumerate(vals):
		for j, x in enumerate(row):
			_set(getattr(tr.par, 'const%dvalue' % (i * 5 + j)), round(x, 4))
	_set(tr.par.const20value, float(len(rows)))
	_set(tr.par.const21value, float(s.get('hfill', 0)))
	t = comp.op('hist_tick')
	t.par.const0value = (t.par.const0value.eval() + 1) % 100000

if tile_hook not in SAMPLE_HOOKS:
	SAMPLE_HOOKS.append(tile_hook)
'''
u = comp.op('util')
txt = u.text
if MARK in txt:
	txt = txt[:txt.index(MARK)]
u.text = txt.rstrip() + '\n\n' + UTIL2

# ---------------------------------------------------------------------------
# 2. Red del tile
# ---------------------------------------------------------------------------
U = "op('util').module."
hk = make(constantCHOP, 'hist_tick', 700, 300)
setpar(hk, 'const0name', 'tick')

HCB = '''# perfmonCTRL: el historial (util.hist_array) a la textura; solo cocina cuando cambia hist_tick (una vez por muestra)
def onSetupParameters(scriptOp):
	return

def onPulse(par):
	return

def onCook(scriptOp):
	scriptOp.parent().op('hist_tick')['tick'].eval()
	scriptOp.copyNumpyArray(scriptOp.parent().op('util').module.hist_array(scriptOp.parent()))
	return
'''
hcb = make(textDAT, 'hist_callbacks', 875, 450)
hcb.par.language = 'python'
hcb.text = HCB
hs = make(scriptTOP, 'hist', 875, 300)
setpar(hs, 'callbacks', 'hist_callbacks')
for d in list(hs.docked):
	if d is not hcb:
		d.destroy()
hcb.dock = hs
setpar(hs, 'format', 'rgba32float')

def text_top(name, spec, x, y, size):
	tt = make(textTOP, name, x, y)
	setpar(tt, 'specdat', spec)
	setpar(tt, 'text', '')
	setpar(tt, 'outputresolution', 'custom')
	setpar(tt, 'resolutionw', 640)
	setexpr(tt, 'resolutionh', U + 'tile_h(parent())')
	setpar(tt, 'format', 'rgba8fixed')
	setpar(tt, 'font', 'Arial')
	setpar(tt, 'bold', True)
	setpar(tt, 'fontsizexunit', 'pixels')
	setpar(tt, 'fontsizex', size)
	setpar(tt, 'keepfontratio', True)
	for n, v in (('fontcolorr', 1.0), ('fontcolorg', 1.0), ('fontcolorb', 1.0), ('fontalpha', 1.0),
				 ('bgcolorr', 0.0), ('bgcolorg', 0.0), ('bgcolorb', 0.0), ('bgalpha', 0.0)):
		setpar(tt, n, v)
	return tt

for name, y in (('tile_big', 150), ('tile_small', 0)):
	d = make(tableDAT, name, 700, y)
	d.clear()
	d.appendRow(['x', 'y', 'text'])
tb_ = text_top('text_big', 'tile_big', 875, 150, 34)
ts_ = text_top('text_small', 'tile_small', 875, 0, 16)

trc = make(constantCHOP, 'tile_rows', 700, -150)     # por fila visible: métrica, nivel, barra, aviso, alerta; + filas, llenado
try:
	trc.seq.const.numBlocks = 22
except Exception as e:
	print('build2: AVISO, numBlocks de tile_rows:', e)
for i in range(4):
	for j, n in enumerate(('m', 'lv', 'bar', 'w', 'a')):
		setpar(trc, 'const%dname' % (i * 5 + j), 'r%d%s' % (i, n))
setpar(trc, 'const20name', 'rows')
setpar(trc, 'const21name', 'fill')

TILE = '''// perfmonCTRL: tile. Entrada 0 = historial (L x 4: r valor 0..1, g nivel, b válido), 1 = números grandes, 2 = textos pequeños.
uniform vec4 uM;    // métrica de cada fila visible (0 fps, 1 cpu, 2 ram, 3 gpu; -1 sin fila)
uniform vec4 uL;    // nivel de cada fila (0 bien, 1 aviso, 2 alerta, -1 apagado)
uniform vec4 uB;    // barra 0..1 de cada fila
uniform vec4 uW;    // umbral de aviso (0..1) de cada fila
uniform vec4 uA;    // umbral de alerta (0..1) de cada fila
uniform vec4 uN;    // x: filas, y: muestras con datos
out vec4 fragColor;
#define ROW 96.0
#define GX0 300.0
#define GX1 624.0
vec3 lcol(float l) {
	return l > 1.5 ? vec3(0.95, 0.15, 0.12) : l > 0.5 ? vec3(1.0, 0.68, 0.0) : l > -0.5 ? vec3(0.2, 0.85, 0.38) : vec3(0.42);
}
float pick(vec4 v, int i) { return i == 0 ? v.x : i == 1 ? v.y : i == 2 ? v.z : v.w; }
void main() {
	vec2 R = uTDOutputInfo.res.zw;
	vec2 p = vUV.st * R;
	vec3 c = vec3(0.0);
	int i = int(floor((R.y - p.y) / ROW));
	float y = p.y - (R.y - float(i + 1) * ROW);        // 0..96 dentro de la fila, desde abajo
	float m = pick(uM, i);
	float lv = pick(uL, i);
	vec3 col = lcol(lv);
	if (m > -0.5) {
		// separación entre filas
		if (i > 0 && y > ROW - 1.0) c = vec3(0.16);
		// gráfica: últimos L valores, de izquierda (viejo) a derecha (nuevo)
		float gy0 = 26.0, gy1 = 86.0;
		if (p.x >= GX0 && p.x < GX1 && y >= gy0 && y < gy1) {
			c = vec3(0.07);
			float L = uTD2DInfos[0].res.z;
			float t = (p.x - GX0) / (GX1 - GX0);
			float k = min(L - 1.0, floor(t * L));
			vec4 h = texelFetch(sTD2DInputs[0], ivec2(int(k), int(m + 0.5)), 0);
			bool ok = h.b > 0.5 && k >= L - uN.y;
			float yy = (y - gy0) / (gy1 - gy0);
			float px = 1.0 / (gy1 - gy0);
			// umbrales
			float w = pick(uW, i), a = pick(uA, i);
			if (abs(yy - w) < px * 0.5 || abs(yy - a) < px * 0.5) c = vec3(0.22);
			if (ok) {
				vec3 sc = lcol(lv < -0.5 ? -1.0 : h.g);
				if (yy <= h.r) c = mix(c, sc, 0.25);
				if (abs(yy - h.r) < px * 1.2) c = sc;
			}
		}
		// barra del valor actual
		if (p.x >= GX0 && p.x < GX1 && y >= 12.0 && y < 18.0) {
			float f = (p.x - GX0) / (GX1 - GX0);
			c = f < pick(uB, i) ? col : vec3(0.14);
		}
	}
	vec4 tb = texture(sTD2DInputs[1], vUV.st);
	vec4 ts = texture(sTD2DInputs[2], vUV.st);
	vec3 ink = y > 60.0 ? vec3(1.0) : vec3(0.62);    // nombre de la fila en blanco, dato secundario en gris
	c = mix(c, ink, ts.a);
	c = mix(c, col, tb.a);                            // el valor grande en el color del nivel
	fragColor = TDOutputSwizzle(vec4(c, 1.0));
}
'''
tg = make(glslTOP, 'tile_glsl', 1050, 150)
connect(tg, 0, hs)
connect(tg, 1, tb_)
connect(tg, 2, ts_)
tsh = make(textDAT, 'tile_shader', 1050, 300)
tsh.par.language = 'glsl'
tsh.text = TILE
tsh.dock = tg
setpar(tg, 'pixeldat', 'tile_shader')
for d in list(tg.docked):
	if d is not tsh:
		d.destroy()
setpar(tg, 'pixeldat', 'tile_shader')
setpar(tg, 'format', 'rgba8fixed')
setpar(tg, 'outputresolution', 'custom')
setpar(tg, 'resolutionw', 640)
setexpr(tg, 'resolutionh', U + 'tile_h(parent())')
setpar(tg, 'inputfiltertype', 'nearest')
tg.seq.vec.numBlocks = 6
R = "op('tile_rows')['r%d%s']"
for b, (name, field) in enumerate((('uM', 'm'), ('uL', 'lv'), ('uB', 'bar'), ('uW', 'w'), ('uA', 'a'))):
	setpar(tg, 'vec%dname' % b, name)
	for i, cn in enumerate('xyzw'):
		setexpr(tg, 'vec%dvalue%s' % (b, cn), R % (i, field))
setpar(tg, 'vec5name', 'uN')
setexpr(tg, 'vec5valuex', "op('tile_rows')['rows']")
setexpr(tg, 'vec5valuey', "op('tile_rows')['fill']")
setpar(tg, 'vec5valuez', 0)
setpar(tg, 'vec5valuew', 0)

pe = comp.op('parexec')                        # build1 lo deja en 'Active Reset': el tile también sigue Show / History / Rate
setpar(pe, 'pars', 'Active Reset Showfps Showcpu Showram Showgpu History Rate')

nt = make(nullTOP, 'null_tile', 1225, 150)
connect(nt, 0, tg)
comp.par.opviewer = './null_tile'

comp.clearScriptErrors(recurse=True)
print('build2: hecho')
