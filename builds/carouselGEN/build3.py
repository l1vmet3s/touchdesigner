# carouselGEN — build3: entrada externa In (in1 TOP) en mitad del carrusel
# Ejecutar DENTRO del COMP (Text DAT build3 → Run Script) DESPUÉS de build1 y build2. Idempotente; conserva los
# valores. Si se re-ejecuta build1 o build2, re-ejecutar después los siguientes (build2 → build3).
#
#   in1 (In TOP) → sw_in (Switch: vacío salvo con la In en pantalla o en preroll) → glsl_carousel (entrada 4).
#   In Mode: Off · Every N Slots (cada N logos / textos) · In Order (un item más de la lista) · Manual (solo con
#   Trigger In). Trigger In arma la In en cualquier modo (salvo Off): entra en el siguiente cambio de slot.
#   Mientras está, sustituye al slot (con su duración y la transición elegida); al terminar, el carrusel sigue
#   por donde iba. Sin cable en in1 la In no entra nunca.
#   Preroll: la entrada empieza a procesarse N beats antes de verse (contenido con estado, p. ej. liquidtypeGEN,
#   entra "caliente"). Fit: Fit / Fill / Stretch / Native (encaje por su resolución).

comp = me.parent()
VERSION = '0.3.0'

def setpar(o, name, val):
	p = getattr(o.par, name, None)
	if p is None:
		print('build3: AVISO, {} no tiene par {}'.format(o.path, name))
		return None
	try:
		p.val = val
	except Exception as e:
		print('build3: AVISO, {}.{} = {!r}: {}'.format(o.path, name, val, e))
	return p

def setexpr(o, name, expr):
	p = getattr(o.par, name, None)
	if p is None:
		print('build3: AVISO, {} no tiene par {}'.format(o.path, name))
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

def text(pg, name, label, default):
	p, new = _get(name, lambda: pg.appendStr(name, label=label))
	p.label = label
	p.default = default
	if new:
		p.val = default
	return p

def pulse(pg, name, label):
	p, new = _get(name, lambda: pg.appendPulse(name, label=label))
	p.label = label
	return p

def section(p):
	try:
		p.startSection = True
	except Exception:
		pass

UNITS = (['beats', 'seconds'], ['Beats', 'Seconds'])
BEATS = (['0.25', '0.5', '1', '2', '4', '8', '16', '32'], ['1/4', '1/2', '1', '2', '4', '8', '16', '32'])

# ---------------------------------------------------------------------------
# 1. Parámetros (página Input)
# ---------------------------------------------------------------------------
pg = page('Input')
menu(pg, 'Inmode', 'In Mode', ['off', 'every', 'order', 'manual'],
	 ['Off', 'Every N Slots', 'In Order (one more item)', 'Manual (Trigger In only)'], 'off')
p = num(pg, 'i', 'Inevery', 'Every N Slots', 4, 1, 32, (True, False))
p.enableExpr = "me.par.Inmode == 'every'"
p = pulse(pg, 'Intrigger', 'Trigger In (next change)')
p.enableExpr = "me.par.Inmode != 'off'"
p = menu(pg, 'Inunit', 'In Unit', UNITS[0], UNITS[1], 'beats')
section(p)
b = menu(pg, 'Inbeats', 'In Duration (beats)', BEATS[0], BEATS[1], '8')
s = num(pg, 'f', 'Insecs', 'In Duration (s)', 4.0, 0.05, 60.0, (True, False))
b.enableExpr = "me.par.Inmode != 'off' and me.par.Inunit == 'beats'"
s.enableExpr = "me.par.Inmode != 'off' and me.par.Inunit == 'seconds'"
comp.par.Inunit.enableExpr = "me.par.Inmode != 'off'"
p = menu(pg, 'Infit', 'In Fit', ['fit', 'fill', 'stretch', 'native'],
		 ['Fit (whole image)', 'Fill (crop)', 'Stretch', 'Native (pixels)'], 'fit')
section(p)
menu(pg, 'Inpreroll', 'Preroll (beats)', ['0', '0.5', '1', '2', '4'], ['Off', '1/2', '1', '2', '4'], '1')
p = text(pg, 'Instatus', 'In Status', '')
p.readOnly = True
try:
	pg.sort('Inmode', 'Inevery', 'Intrigger', 'Inunit', 'Inbeats', 'Insecs', 'Infit', 'Inpreroll', 'Instatus')
except Exception as e:
	print('build3: AVISO, no pude ordenar Input:', e)

comp.par.Version.readOnly = False
comp.par.Version.val = VERSION
comp.par.Version.readOnly = True
ORDER = ['Content', 'Logos', 'Text', 'Time', 'Animation', 'Color', 'Input', 'Output', 'About']
try:
	comp.sortCustomPages(*[n for n in ORDER if n in [x.name for x in comp.customPages]])
except Exception as e:
	print('build3: AVISO, no pude ordenar páginas:', e)
print('build3: parámetros OK')

# ---------------------------------------------------------------------------
# 2. util: se añade tras una marca (re-ejecutable)
# ---------------------------------------------------------------------------
MARK = '\n# ---- build3: entrada In ----\n'
UTIL3 = MARK + '''
def in_ready(comp):
	"""¿Hay algo cableado en in1 y la In no está en Off?"""
	if pv(comp, 'Inmode', 'off') == 'off':
		return False
	try:
		return len(comp.inputConnectors[0].connections) > 0
	except Exception:
		return False


_groups_b2 = groups


def groups(comp):
	"""In Order: la In es un item más (con los textos; con Logos Only, con los logos)."""
	mix, L, T = _groups_b2(comp)
	if pv(comp, 'Inmode', 'off') == 'order' and in_ready(comp):
		if mix == 'logos':
			L = L + [(IN, 0)]
		else:
			T = T + [(IN, 0)]
	return mix, L, T


_valid_b2 = valid


def valid(comp, item):
	if item is not None and item[0] == IN:
		return in_ready(comp)
	return _valid_b2(comp, item)


_layer_of_b2 = layer_of


def layer_of(comp, item):
	if item is not None and item[0] == IN:
		return [IN, 0, 1.0, 1.0]
	return _layer_of_b2(comp, item)


_item_dur_b2 = item_dur


def item_dur(comp, kind, item):
	if kind == 'slot' and item is not None and item[0] == IN:
		return dur_of(comp, 'In', '8', 4.0)
	return _item_dur_b2(comp, kind, item)


_begin_b2 = begin


def begin(comp, s, kind, item, t0=None):
	_begin_b2(comp, s, kind, item, t0)
	if kind == 'slot' and item is not None:
		if item[0] == IN:
			s['since'] = 0
		elif item[0] in (LOGO, TEXT):
			s['since'] = int(s.get('since', 0)) + 1


def upcoming(comp, s):
	"""Lo que entrará en el próximo cambio de slot (con la In de Every N / Trigger)."""
	if in_ready(comp):
		if s.get('armed'):
			return [IN, 0], True
		if pv(comp, 'Inmode', 'off') == 'every' and int(s.get('since', 0)) >= int(pv(comp, 'Inevery', 4)):
			return [IN, 0], True
	return peek_next(comp, s), False


def advance(comp, s, skip_blank=False):
	"""Como el de build1, con la In: Every N / Trigger la meten sin gastar el siguiente sorteado."""
	cur = s['cur']
	special = False
	if cur['kind'] == 'slot' and pv(comp, 'Blank', False) and not skip_blank:
		kind, item = 'blank', None
	else:
		kind = 'slot'
		item, special = upcoming(comp, s)
	dval, unit = item_dur(comp, kind, item)
	if (pv(comp, 'Quantize', True) and unit == 'beats' and cur['unit'] == 'seconds'
			and not cur.get('waited') and not skip_blank):
		cur['unit'] = 'beats'
		cur['end'] = math.ceil(now(comp, 'beats') - 1e-6)
		cur['waited'] = True
		return
	t0 = None
	if unit == cur['unit'] and not skip_blank:
		late = now(comp, unit) - cur['end']
		if late < min(0.25 * dval, 0.5):
			t0 = cur['end']
	begin(comp, s, kind, item, t0)
	if kind == 'slot':
		if special:
			s['armed'] = False
		else:
			s['next'] = draw_item(comp, s)


def arm_in(comp):
	s = seq(comp)
	if in_ready(comp):
		s['armed'] = True


def _in_layer(comp, name):
	try:
		return int(comp.op(name)['type'].eval()) == IN
	except Exception:
		return False


_tick_b2 = tick


def tick(comp):
	"""Además: sw_in abierto con la In en pantalla (A o B) o en preroll; estado de la entrada."""
	_tick_b2(comp)
	s = seq(comp)
	cur = s.get('cur')
	if not cur:
		return
	on = _in_layer(comp, 'slot_b') or (_in_layer(comp, 'slot_a') and comp.op('slot_t')['moving'].eval() >= 0.5)
	pre = float(pv(comp, 'Inpreroll', '1'))
	if not on and pre > 0 and in_ready(comp):
		up, special = upcoming(comp, s)
		if up[0] == IN:
			left = convert(cur['end'] - now(comp, cur['unit']), cur['unit'], 'beats', comp)
			if cur['kind'] == 'slot' and pv(comp, 'Blank', False):
				left += convert(*dur_of(comp, 'Blank', '1', 0.5), 'beats', comp)
			on = left <= pre
	c = comp.op('slot_s')
	v = 1 if on else 0
	if int(c.par.const2value.eval()) != v:
		c.par.const2value = v
		in_status(comp)
	elif absTime.frame % 30 == 0:
		in_status(comp)


def in_status(comp):
	"""Leer la resolución hace procesar la entrada: solo con la In abierta (en pantalla o en preroll)."""
	if not len(comp.inputConnectors[0].connections):
		msg = 'No input'
	elif comp.op('slot_s')['in_on'].eval() >= 0.5:
		t = comp.op('in1')
		msg = 'On air · %d x %d' % (t.width, t.height)
	else:
		msg = 'Connected · waiting' if pv(comp, 'Inmode', 'off') != 'off' else 'Connected · In Mode Off'
	set_ro(comp, 'Instatus', msg)
'''
ut = comp.op('util')
txt = ut.text
if MARK in txt:
	txt = txt[:txt.index(MARK)]
ut.text = txt + UTIL3

# ---------------------------------------------------------------------------
# 3. Operadores: in1 → sw_in → GLSL (entrada 4)
# ---------------------------------------------------------------------------
i1 = make(inTOP, 'in1', 0, -500)
i1.par.label = 'in (liquidtype…)'
ss = comp.op('slot_s')
ss.seq.const.numBlocks = 3
setpar(ss, 'const2name', 'in_on')
sw = make(switchTOP, 'sw_in', 350, -250)
connect(sw, 0, comp.op('in_empty'))
connect(sw, 1, i1)
setexpr(sw, 'index', "int(op('slot_s')['in_on'].eval())")
gl = comp.op('glsl_carousel')
want = [comp.op(n) for n in ('tex_logos', 'text1', 'text2', 'text3', 'sw_in', 'seg_tex')]
have = [ic.connections[0].owner.name if ic.connections else None for ic in gl.inputConnectors]
if have[:len(want)] != [w.name for w in want]:         # desconectar desplaza las siguientes (#290): todas en orden
	for ic in reversed(list(gl.inputConnectors)):
		if ic.connections:
			ic.disconnect()
	for i, w in enumerate(want):
		gl.inputConnectors[i].connect(w)

V = gl.seq.vec.numBlocks
idx = None
for i in range(V):
	if gl.par['vec%dname' % i].eval() == 'uIn':
		idx = i
if idx is None:
	gl.seq.vec.numBlocks = V + 1
	idx = V
setpar(gl, 'vec%dname' % idx, 'uIn')
setexpr(gl, 'vec%dvaluex' % idx, "['fit', 'fill', 'stretch', 'native'].index(parent().par.Infit.eval())")

INPUTS = '''// <<inputs
uniform vec4 uIn;        // x = Fit (0 Fit, 1 Fill, 2 Stretch, 3 Native)
vec4 inAt(vec2 px) {
	vec2 R = uRes.xy;
	vec2 S = uTD2DInfos[3].res.zw;
	int m = int(uIn.x + 0.5);
	if (m == 2) return texture(sTD2DInputs[3], px / R);
	float k = (m == 0) ? min(R.x / S.x, R.y / S.y) : (m == 1) ? max(R.x / S.x, R.y / S.y) : 1.0;
	vec2 uv = (px - 0.5 * R) / (S * k) + 0.5;
	if (uv.x < 0.0 || uv.y < 0.0 || uv.x > 1.0 || uv.y > 1.0) return vec4(0.0);
	return texture(sTD2DInputs[3], uv);
}
// inputs>>'''
px = comp.op('carousel_px')
sh = px.text
a, b = sh.index('// <<inputs'), sh.index('// inputs>>') + len('// inputs>>')
px.text = sh[:a] + INPUTS + sh[b:]

# Pulsos y menús de la In (un Parameter Execute propio: no toca el de build1)
pe = make(parameterexecuteDAT, 'param_exec3', 350, 625)
setpar(pe, 'op', '..')
setpar(pe, 'pars', 'Intrigger Inmode')
setpar(pe, 'onpulse', True)
setpar(pe, 'valuechange', True)
pe.text = '''def onValueChange(par, prev):
	u = op('util').module
	u.invalidate(parent())
	u.in_status(parent())
	return

def onPulse(par):
	if par.name == 'Intrigger':
		op('util').module.arm_in(parent())
	return

def onValuesChanged(changes):
	return

def onExpressionChange(par, val, prev):
	return

def onExportChange(par, val, prev):
	return

def onEnableChange(par, val, prev):
	return
'''
pe.cook(force=True)
ut.module.in_status(comp)
print('build3: OK', VERSION)
