# carouselGEN — build4: Monitor (out2 + tile del nodo) y estado (out3)
# Ejecutar DENTRO del COMP (Text DAT build4 → Run Script) DESPUÉS de build1–3. Idempotente; conserva los valores.
# Orden al reconstruir: build1 → build2 → build3 → build4.
#
#   Monitor: miniaturas de todo lo que está en rotación (logos, textos, In) tal como salen en el lienzo
#     (mismo tamaño, posición y Normalize que el carrusel); el actual con marco flúor y barra de progreso, el
#     siguiente con contorno flúor; la In con rayas mientras está cerrada (no se procesa para el monitor).
#     mon_items (Table DAT: una fila por celda) → mon_chop → mon_tex (32f) + state_out → glsl_monitor →
#     null_monitor → out2. Solo se procesa cuando alguien lo mira (tile u out2 cableado).
#   out3 (CHOP): item (celda actual, −1 en blank), next (celda siguiente), progress (0–1 del estado), kind (0 slot,
#     1 blank), type (0 nada, 1 logo, 2 texto, 3 In), slot (pulso de un frame en cada slot nuevo), count.
#   Tile (Output): el nodo enseña el Monitor o la salida.

comp = me.parent()
VERSION = '0.4.0'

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
	o.viewer = True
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

def section(p):
	try:
		p.startSection = True
	except Exception:
		pass

# ---------------------------------------------------------------------------
# 1. Parámetros (página Output)
# ---------------------------------------------------------------------------
pg = page('Output')
p = menu(pg, 'Tile', 'Node Tile', ['monitor', 'output'], ['Monitor', 'Output'], 'monitor')
section(p)
num(pg, 'i', 'Monitorw', 'Monitor Width (px)', 640, 160, 1280, (True, True))
num(pg, 'i', 'Moncols', 'Monitor Columns (0 = auto)', 0, 0, 12, (True, True))
try:
	pg.sort('Outres', 'Outsize', 'Tile', 'Monitorw', 'Moncols')
except Exception as e:
	print('build4: AVISO, no pude ordenar Output:', e)
comp.par.Version.readOnly = False
comp.par.Version.val = VERSION
comp.par.Version.readOnly = True
print('build4: parámetros OK')

# ---------------------------------------------------------------------------
# 2. util: se añade tras una marca (re-ejecutable)
# ---------------------------------------------------------------------------
MARK = '\n# ---- build4: monitor y estado ----\n'
UTIL4 = MARK + '''
def mon_list(comp):
	"""Celdas del monitor: lo que está en rotación (Mix, In Order) y la In si su modo no es Off."""
	mix, L, T = groups(comp)
	lst = [tuple(x) for x in L + T]
	if pv(comp, 'Inmode', 'off') != 'off' and (IN, 0) not in lst:
		lst.append((IN, 0))
	return lst


def mon_refresh(comp, force=False):
	"""Reescribe mon_items solo si cambió la lista o los datos de los logos."""
	lst = mon_list(comp)
	rows = [['type', 'index', 'aspect', 'scale']]
	for it in lst:
		L = layer_of(comp, list(it)) if it[0] != IN else [IN, 0, 1.0, 1.0]
		rows.append([str(L[0]), str(L[1]), '%.5f' % L[2], '%.4f' % L[3]])
	t = comp.op('mon_items')
	old = [[c.val for c in t.row(r)] for r in range(t.numRows)]
	if rows != old or force:
		t.clear()
		for r in rows:
			t.appendRow(r)
		comp.store('cg_mon', lst)
		seq(comp)['mon_sig'] = None


def mon_grid(comp):
	"""Columnas y filas: Monitor Columns, o las que dan miniaturas más grandes."""
	n = max(1, comp.op('mon_items').numRows - 1)
	W, H = canvas(comp)
	mw = float(pv(comp, 'Monitorw', 640))
	mh = round(mw * H / float(W))
	a = W / float(H)
	cols = int(pv(comp, 'Moncols', 0))
	if cols <= 0:
		best = 0.0
		for c in range(1, n + 1):
			r = int(math.ceil(n / float(c)))
			w = min(mw / c, (mh / r) * a)
			if w > best + 1e-6:
				best, cols = w, c
	cols = max(1, min(cols, n))
	return cols, int(math.ceil(n / float(cols)))


def mon_size(comp):
	W, H = canvas(comp)
	mw = int(pv(comp, 'Monitorw', 640))
	return mw, max(16, int(round(mw * H / float(W))))


def mon_index(comp, item):
	if item is None:
		return -1
	lst = comp.fetch('cg_mon', [], search=False)
	t = tuple(item)
	return lst.index(t) if t in lst else -1


def progress(comp):
	"""0–1 del estado actual (para out3 y la barra del monitor)."""
	s = seq(comp)
	cur = s.get('cur')
	if not cur:
		return 0.0
	d = float(cur['end']) - float(cur['t0'])
	if d <= 0:
		return 1.0
	return max(0.0, min(1.0, (now(comp, cur['unit']) - float(cur['t0'])) / d))


_tick_b3 = tick


def tick(comp):
	"""Además: celdas del monitor y canales de out3, escritos solo cuando cambian."""
	_tick_b3(comp)
	s = seq(comp)
	cur = s.get('cur')
	if not cur:
		return
	if absTime.frame % 30 == 7:                  # ~100 µs: dos veces por segundo basta (contenido que cambia)
		mon_refresh(comp)
	nxt, special = upcoming(comp, s)
	item = tuple(cur['item']) if cur['kind'] == 'slot' and cur['item'] else None
	sig = (cur['kind'], item, float(cur['t0']), tuple(nxt), len(comp.fetch('cg_mon', [], search=False)))
	c = comp.op('state_out')
	old = s.get('mon_sig')
	if sig != old:
		s['mon_sig'] = sig
		c.par.const0value = mon_index(comp, item)
		c.par.const1value = mon_index(comp, nxt)
		c.par.const3value = 0 if cur['kind'] == 'slot' else 1
		c.par.const4value = item[0] if item else 0
		c.par.const6value = len(comp.fetch('cg_mon', [], search=False))
		if item and (old is None or old[:3] != sig[:3]):
			c.par.const5value = 1                   # pulso de un frame: slot nuevo
			s['pulse_f'] = absTime.frame
	elif c.par.const5value.eval() and absTime.frame != s.get('pulse_f'):
		c.par.const5value = 0
'''
ut = comp.op('util')
txt = ut.text
if MARK in txt:
	txt = txt[:txt.index(MARK)]
ut.text = txt + UTIL4

# ---------------------------------------------------------------------------
# 3. Operadores
# ---------------------------------------------------------------------------
U = "op('util').module."
mi = make(tableDAT, 'mon_items', 0, -1500)
if mi.numRows == 0:
	mi.appendRow(['type', 'index', 'aspect', 'scale'])
mc = make(dattoCHOP, 'mon_chop', 175, -1500)
setpar(mc, 'dat', mi.name)
setpar(mc, 'output', 'chanpercol')
setpar(mc, 'firstrow', 'names')
setpar(mc, 'firstcolumn', 'values')
mt = make(choptoTOP, 'mon_tex', 350, -1500)
setpar(mt, 'chop', mc.name)
setpar(mt, 'dataformat', 'rgba')
setpar(mt, 'format', 'rgba32float')

so = make(constantCHOP, 'state_out', 350, -1650)
CH = ['item', 'next', 'progress', 'kind', 'type', 'slot', 'count']
so.seq.const.numBlocks = len(CH)
for j, ch in enumerate(CH):
	setpar(so, 'const%dname' % j, ch)
setexpr(so, 'const2value', U + 'progress(parent())')
ns = make(nullCHOP, 'null_state', 525, -1650)
connect(ns, 0, so)
o3 = make(outCHOP, 'out3', 700, -1650)
connect(o3, 0, ns)
o3.par.label = 'state'

MON = '''// carouselGEN — Monitor: miniaturas de lo que está en rotación; barra verde = en pantalla (con progreso),
// barra ámbar = siguiente; Blank: miniaturas atenuadas y una barra en medio con su duración.
uniform vec4 uRes;       // lienzo del carrusel (px)
uniform vec4 uLogo;      // como en el carrusel: tamaño, posición, Normalize
uniform vec4 uLogo2;     // Max Width / Max Height
uniform vec4 uMon;       // x = columnas, y = filas, z = nº de celdas
uniform vec4 uM[1];      // x = celda actual (−1 = blank), y = siguiente, z = progreso, w = kind
uniform vec4 uIn;        // x = In abierta
out vec4 fragColor;

const vec3 GREEN = vec3(0.20, 0.88, 0.35);    // en pantalla
const vec3 AMBER = vec3(1.00, 0.62, 0.10);    // siguiente

vec2 logoSize(float aspect, float scale) {
	float a = max(aspect, 0.01);
	vec2 wh;
	if (uLogo.w < 0.5) {
		vec2 box = max(uLogo.x, 0.001) * uRes.xy;
		wh = (a > box.x / box.y) ? vec2(box.x, box.x / a) : vec2(box.y * a, box.y);
	} else {
		float q = sqrt(a);
		wh = max(uLogo.x, 0.001) * min(uRes.x, uRes.y) * vec2(q, 1.0 / q);
	}
	wh *= max(scale, 0.01);
	vec2 cap = max(uLogo2.xy, 0.01) * uRes.xy;
	return wh * min(1.0, min(cap.x / wh.x, cap.y / wh.y));
}

vec4 thumb(vec4 it, vec2 q, float k) {       // q = uv del lienzo; k = px de lienzo por px de monitor
	int t = int(it.x + 0.5);
	vec2 px = q * uRes.xy;
	if (t == 1) {
		vec2 wh = logoSize(it.z, it.w);
		float side = max(wh.x, wh.y);
		vec2 uv = (px - uRes.xy * (0.5 + uLogo.yz)) / side + 0.5;
		if (uv.x < 0.0 || uv.y < 0.0 || uv.x > 1.0 || uv.y > 1.0) return vec4(0.0);
		float g = k / side;
		return textureGrad(sTD2DArrayInputs[0], vec3(uv, it.y), vec2(g, 0.0), vec2(0.0, g));
	}
	vec2 g2 = vec2(k / uRes.x, 0.0);
	if (t == 2) {
		int f = int(it.y + 0.5);
		if (f == 1) return textureGrad(sTD2DInputs[0], q, g2, g2.yx);
		if (f == 2) return textureGrad(sTD2DInputs[1], q, g2, g2.yx);
		return textureGrad(sTD2DInputs[2], q, g2, g2.yx);
	}
	if (t == 3) {
		if (uIn.x > 0.5) return texture(sTD2DInputs[3], q);
		float st = step(0.5, fract((px.x + px.y) / (uRes.y * 0.08)));
		return vec4(vec3(0.22 * st), 0.22 * st);   // rayas: In cerrada
	}
	return vec4(0.0);
}

void main() {
	vec2 MR = uTDOutputInfo.res.zw;
	vec2 px = vUV.st * MR;
	float cols = max(uMon.x, 1.0), rows = max(uMon.y, 1.0);
	vec2 cs = MR / vec2(cols, rows);
	vec2 cell = min(floor(px / cs), vec2(cols - 1.0, rows - 1.0));
	int i = int((rows - 1.0 - cell.y) * cols + cell.x);
	vec3 col = vec3(0.043);
	if (i < int(uMon.z + 0.5)) {
		vec2 lp = px - cell * cs;
		float pad = max(3.0, 0.06 * min(cs.x, cs.y));
		vec2 inner = cs - 2.0 * pad;
		float a = uRes.x / uRes.y;
		vec2 th = (inner.x / inner.y > a) ? vec2(inner.y * a, inner.y) : vec2(inner.x, inner.x / a);
		vec2 o = 0.5 * (cs - th);
		vec2 q = (lp - o) / th;
		col = vec3(0.075);
		if (q.x >= 0.0 && q.y >= 0.0 && q.x <= 1.0 && q.y <= 1.0) {
			vec2 ck = floor(lp / 6.0);
			vec3 bg = vec3(mod(ck.x + ck.y, 2.0) < 1.0 ? 0.13 : 0.16);
			vec4 c = thumb(texelFetch(sTD2DInputs[4], ivec2(i, 0), 0), q, uRes.x / th.x);
			col = c.rgb + bg * (1.0 - c.a);
		}
		bool blank = uM[0].w > 0.5;
		if (blank) col *= 0.5;                    // Blank: la salida está vacía
		// barra bajo la miniatura: verde = en pantalla (se llena con el progreso), ámbar = siguiente
		float bh = min(4.0, max(2.0, pad - 2.0));
		bool inbar = lp.y >= o.y - bh - 1.5 && lp.y < o.y - 1.5 && lp.x >= o.x && lp.x <= o.x + th.x;
		float f = (lp.x - o.x) / th.x;
		if (inbar && i == int(uM[0].x + 0.5) && uM[0].x > -0.5)
			col = (f <= uM[0].z) ? GREEN : vec3(0.2);
		else if (inbar && i == int(uM[0].y + 0.5) && uM[0].y > -0.5)
			col = AMBER;
	}
	if (uM[0].w > 0.5) {                          // Blank: barra en medio del monitor con su duración
		float m = max(8.0, 0.05 * MR.x);
		float dy = abs(px.y - 0.5 * MR.y);
		if (dy < 8.0 && px.x >= m - 6.0 && px.x <= MR.x - m + 6.0) col = vec3(0.02);
		if (dy < 3.0 && px.x >= m && px.x <= MR.x - m)
			col = ((px.x - m) / (MR.x - 2.0 * m) <= uM[0].z) ? vec3(0.9) : vec3(0.22);
	}
	fragColor = TDOutputSwizzle(vec4(col, 1.0));
}
'''
gm = make(glslmultiTOP, 'glsl_monitor', 525, -1500)
mp = make(textDAT, 'monitor_px', 525, -1350)
mp.par.language = 'glsl'
mp.text = MON
for d in list(gm.docked):
	if d.name != mp.name:
		d.destroy()
mp.dock = gm
setpar(gm, 'pixeldat', mp.name)
want = [comp.op(n) for n in ('tex_logos', 'text1', 'text2', 'text3', 'sw_in')] + [mt]
have = [ic.connections[0].owner.name if ic.connections else None for ic in gm.inputConnectors]
if have[:len(want)] != [w.name for w in want]:
	for ic in reversed(list(gm.inputConnectors)):
		if ic.connections:
			ic.disconnect()
	for i, w in enumerate(want):
		gm.inputConnectors[i].connect(w)
setpar(gm, 'outputresolution', 'custom')
setexpr(gm, 'resolutionw', U + 'mon_size(parent())[0]')
setexpr(gm, 'resolutionh', U + 'mon_size(parent())[1]')
setpar(gm, 'format', 'rgba8fixed')
setpar(gm, 'inputfiltertype', 'mipmap')
setpar(gm, 'inputextenduv', 'zero')
VM = [('uRes', (U + 'canvas(parent())[0]', U + 'canvas(parent())[1]', '0', '0')),
	  ('uLogo', ('parent().par.Logosize', 'parent().par.Logox', 'parent().par.Logoy',
				 "['fit', 'area', 'ink'].index(parent().par.Normalize.eval())")),
	  ('uLogo2', ('parent().par.Maxw', 'parent().par.Maxh', '0', '0')),
	  ('uMon', (U + 'mon_grid(parent())[0]', U + 'mon_grid(parent())[1]', "op('mon_items').numRows - 1", '0')),
	  ('uIn', ("op('slot_s')['in_on'].eval()", '0', '0', '0'))]
gm.seq.vec.numBlocks = len(VM)
for i, (name, exprs) in enumerate(VM):
	setpar(gm, 'vec%dname' % i, name)
	for c_, e in zip('xyzw', exprs):
		setexpr(gm, 'vec%dvalue%s' % (i, c_), e)
gm.seq.array.numBlocks = 1
setpar(gm, 'array0name', 'uM')
setpar(gm, 'array0type', 'vec4')
setpar(gm, 'array0arraytype', 'uniformarray')
setpar(gm, 'array0chop', so.name)
nm = make(nullTOP, 'null_monitor', 700, -1500)
connect(nm, 0, gm)
o2 = make(outTOP, 'out2', 875, -1500)
connect(o2, 0, nm)
o2.par.label = 'monitor'

comp.par.opviewer.expr = "'./out2' if me.par.Tile == 'monitor' else './out1'"
comp.par.opviewer.mode = ParMode.EXPRESSION

ut.module.mon_refresh(comp, force=True)
print('build4: OK', VERSION)
