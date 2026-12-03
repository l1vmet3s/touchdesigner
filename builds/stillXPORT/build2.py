# stillXPORT — build2: Burst, Auto y tile (fase 2). Ejecutar DENTRO del COMP después de build1. Idempotente;
# re-ejecutarlo después de build1 (build1 rehace el util entero).
#
#   Burst: N fotos seguidas, cada X beats o segundos, desde el golpe de Start (la 1.ª) con un mismo nombre y sufijos
#   _01, _02… · Auto: una foto en cada inicio de N compases mientras está activo (un diario del show).
#   Tile: lo que entra + destello blanco breve al disparar, la última foto congelada abajo a la derecha (un Cache TOP
#   que solo se activa en el frame de la foto), marco por estado (gris / ámbar armado / verde Auto) y texto.
#   tile_src (Resolution 640) → last_shot (Cache 1, activo solo al disparar) · tile_label → tile_text
#   tile_glsl (vivo, texto, última foto, estado) → null_tile (opviewer)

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

def pulse(pg, name, label):
	p, new = _get(name, lambda: pg.appendPulse(name, label=label))
	p.label = label
	return p

# ---------------------------------------------------------------------------
# 1. Parámetros
# ---------------------------------------------------------------------------
pg = page('Snap')
p = pulse(pg, 'Burst', 'Burst (arm / cancel)')
p.startSection = True
num(pg, 'i', 'Burstcount', 'Burst Shots', 8, 2, 32, (True, False))
menu(pg, 'Burstunit', 'Burst Interval Unit', ['beats', 'seconds'], ['Beats', 'Seconds'], 'beats')
num(pg, 'f', 'Burstinterval', 'Burst Interval', 1.0, 0.05, 8.0, (True, False))
p = toggle(pg, 'Auto', 'Auto (one shot every N bars)', False)
p.startSection = True
menu(pg, 'Autoevery', 'Auto Every (bars)', ['1', '2', '4', '8', '16', '32'], ['1', '2', '4', '8', '16', '32'], '8')
comp.par.Autoevery.enableExpr = 'me.par.Auto'
order = ['Snap', 'Start', 'Burst', 'Burstcount', 'Burstunit', 'Burstinterval', 'Auto', 'Autoevery']
try:
	pg.sort(*[n for n in order if getattr(comp.par, n, None) is not None])
except Exception as e:
	print('build2: AVISO, no pude ordenar Snap:', e)
print('build2: parámetros OK')

# ---------------------------------------------------------------------------
# 2. util: Burst, Auto y miniatura (tras una marca; re-ejecutable)
# ---------------------------------------------------------------------------
MARK = '\n# ---- build2: Burst, Auto, tile ----\n'
UTIL2 = MARK + '''
import time

_new_file_b1 = new_file
_tick_b1 = tick
_cancel_b1 = cancel


def new_file(comp, suffix=''):
	"""En una ráfaga todas las fotos comparten nombre (el de la 1.ª) con sufijos _01, _02…"""
	b = st_of(comp).get('burst')
	if not b or not suffix:
		return _new_file_b1(comp, suffix)
	if b.get('stem') is None:
		path = _new_file_b1(comp, suffix)
		d, f = os.path.split(path)
		stem, ext = os.path.splitext(f)
		b['stem'] = os.path.join(d, stem[:len(stem) - len(suffix)] if stem.endswith(suffix) else stem)
		b['ext'] = ext
		return path
	path = b['stem'] + suffix + b['ext']
	k = 2
	while os.path.exists(path):
		path = '%s%s_%d%s' % (b['stem'], suffix, k, b['ext'])
		k += 1
	return path


def after_shot_suffix(comp, st):
	b = st.get('burst')
	if not b:
		return ''
	b['i'] += 1
	return '_%02d' % b['i']


_snap_b1 = snap_pulse


def free_auto(comp):
	"""Con Auto esperando su compás, Snap / Burst disparan igual (Auto se vuelve a armar después)."""
	st = st_of(comp)
	if st.get('auto') and st['mode'] == 'armed':
		st['auto'] = False
		st['mode'] = 'idle'
		st['queue'] = []


def snap_pulse(comp):
	free_auto(comp)
	_snap_b1(comp)


def burst_pulse(comp):
	"""Burst: reposo → arma N fotos (la 1.ª en el golpe de Start, luego cada intervalo); armada → cancela."""
	free_auto(comp)
	st = st_of(comp)
	if st['mode'] != 'idle':
		cancel(comp)
		return
	n = max(2, int(comp.par.Burstcount.eval()))
	iv = float(comp.par.Burstinterval.eval())
	step = iv if comp.par.Burstunit.eval() == 'beats' else iv * rate(comp)
	t0 = next_beat(comp, unit(comp))
	if t0 < -1e11:
		t0 = beats(comp)
	start_queue(comp, [t0 + k * step for k in range(n)], {'n': n, 'i': 0, 'stem': None})


def cancel(comp):
	_cancel_b1(comp)


def auto_target(comp):
	u = int(comp.par.Autoevery.eval()) * bpb(comp)
	return (math.floor(beats(comp) / u + 1e-6) + 1) * u


def tick(comp):
	"""Auto: en reposo, la siguiente foto en el próximo inicio de N compases (se arma sola)."""
	st = STATE.get(comp.path)
	if comp.par.Auto.eval():
		st = st_of(comp)
		if st['mode'] == 'idle':
			st['mode'] = 'armed'
			st['queue'] = [auto_target(comp)]
			st['burst'] = None
			st['auto'] = True
		elif st.get('auto') and st['queue']:
			left = st['queue'][0] - beats(comp)
			label(comp, 'AUTO  ·  NEXT IN %d' % int(math.ceil(left - 1e-6)))
			set_ro(comp, 'State', 'Auto: next shot in %.1f s' % (left / max(rate(comp), 1e-6)))
			if left > 1e-6:
				return
	elif st is not None and st.get('auto'):
		st['auto'] = False
		if st['mode'] == 'armed':
			_cancel_b1(comp)
		return
	_tick_b1(comp)
	st = STATE.get(comp.path)
	if st and st.get('burst') and st['mode'] != 'idle':
		b = st['burst']
		label(comp, 'BURST  %d / %d' % (b['i'], b['n']))
		set_ro(comp, 'State', 'Burst %d / %d' % (b['i'], b['n']))
	elif st and st['mode'] == 'idle':
		st['burst'] = None
		st['auto'] = False


def on_shot(comp, path):
	"""Miniatura de la foto para el tile (Cache de 1 frame, activo solo en este cook) y momento del destello."""
	st_of(comp)['shot_t'] = time.perf_counter()
	c = comp.op('last_shot')
	if c is not None:
		c.par.active = True
		c.cook(force=True)
		c.par.active = False
	comp.op('tile_flash').par.const0value = absTime.seconds


def tile_res(comp):
	i = comp.op('in1')
	w, h = (i.width, i.height) if i is not None and i.width > 1 else (16, 9)
	return 640, max(120, int(round(640 * h / w)))
'''
u = comp.op('util')
u.text = u.text.split(MARK)[0] + UTIL2
U = "op('util').module."

# ---------------------------------------------------------------------------
# 3. Tile
# ---------------------------------------------------------------------------
TILE = '''// stillXPORT: tile. Entradas: 0 = lo que entra (pequeño), 1 = texto (banda de arriba), 2 = última foto.
uniform vec4 uS;    // armed, segundos desde la última foto, hay foto, Auto
out vec4 fragColor;
#define BAND 44.0
void main() {
	vec2 res = uTDOutputInfo.res.zw;
	vec2 px = vUV.st * res;
	vec3 c = texture(sTD2DInputs[0], vUV.st).rgb;
	bool armed = uS.x > 0.5, auto_ = uS.w > 0.5;
	float age = uS.y;
	// destello al disparar (0,25 s)
	float fl = uS.z > 0.5 ? clamp(1.0 - age / 0.25, 0.0, 1.0) : 0.0;
	c = mix(c, vec3(1.0), fl * 0.85);
	// última foto abajo a la derecha (30 %), con marco blanco
	if (uS.z > 0.5) {
		vec2 sz = res * 0.3, lo = vec2(res.x - sz.x - 10.0, 10.0);
		vec2 q = (px - lo) / sz;
		if (all(greaterThanEqual(q, vec2(-2.0) / sz)) && all(lessThanEqual(q, vec2(1.0) + vec2(2.0) / sz))) {
			bool inner = all(greaterThanEqual(q, vec2(0.0))) && all(lessThanEqual(q, vec2(1.0)));
			c = inner ? texture(sTD2DInputs[2], q).rgb : vec3(1.0);
		}
	}
	// banda oscura arriba para el texto
	if (px.y > res.y - BAND) c *= 0.3;
	vec3 col = armed && !auto_ ? vec3(1.0, 0.68, 0.0) : auto_ ? vec3(0.2, 0.85, 0.38) : vec3(0.42);
	float bw = armed || auto_ ? 6.0 : 3.0;
	float e = min(min(px.x, res.x - px.x), min(px.y, res.y - px.y));
	if (e < bw) c = col;
	// punto: aro de cámara
	float d = length(px - vec2(bw + 20.0, res.y - BAND * 0.5));
	c = mix(c, col, clamp(1.5 - abs(d - 9.0), 0.0, 1.0));
	c = mix(c, vec3(1.0), clamp(4.5 - d, 0.0, 1.0) * max(fl, armed ? 0.0 : 0.0));
	// texto (blanco, premultiplicado)
	if (px.y > res.y - BAND) {
		vec4 tx = texture(sTD2DInputs[1], vec2(vUV.s, (px.y - (res.y - BAND)) / BAND));
		c = c * (1.0 - tx.a) + tx.rgb;
	}
	fragColor = TDOutputSwizzle(vec4(c, 1.0));
}
'''
src = make(resolutionTOP, 'tile_src', 1050, 0)
connect(src, 0, comp.op('in1'))
setpar(src, 'outputresolution', 'custom')
setexpr(src, 'resolutionw', U + 'tile_res(parent())[0]')
setexpr(src, 'resolutionh', U + 'tile_res(parent())[1]')
ls = make(cacheTOP, 'last_shot', 1050, -150)
connect(ls, 0, src)
setpar(ls, 'cachesize', 1)
setpar(ls, 'active', False)
fl = make(constantCHOP, 'tile_flash', 1050, -450)
setpar(fl, 'const0name', 't')
setpar(fl, 'const0value', -100.0)
tt = make(textTOP, 'tile_text', 1050, -300)
setpar(tt, 'outputresolution', 'custom')
setexpr(tt, 'resolutionw', U + 'tile_res(parent())[0]')
setpar(tt, 'resolutionh', 44)
setpar(tt, 'dat', 'tile_label')
setpar(tt, 'text', '')
setpar(tt, 'fontsizexunit', 'pixels')
setpar(tt, 'fontsizex', 22)
setpar(tt, 'bold', True)
setpar(tt, 'alignx', 'left')
setpar(tt, 'aligny', 'center')
setpar(tt, 'positionunit', 'pixels')
setpar(tt, 'positionx', 50)
setpar(tt, 'positiony', 0)
for ch, v in (('fontcolorr', 1), ('fontcolorg', 1), ('fontcolorb', 1), ('fontalpha', 1), ('bgalpha', 0)):
	setpar(tt, ch, v)
tg = make(glslTOP, 'tile_glsl', 1225, 0)
connect(tg, 0, src)
connect(tg, 1, tt)
connect(tg, 2, ls)
tsh = make(textDAT, 'tile_shader', 1225, 150)
tsh.par.language = 'glsl'
tsh.text = TILE
tsh.dock = tg
setpar(tg, 'pixeldat', 'tile_shader')
setpar(tg, 'format', 'rgba8fixed')
tg.seq.vec.numBlocks = 1
setpar(tg, 'vec0name', 'uS')
setexpr(tg, 'vec0valuex', "op('null_state')['armed']")
setexpr(tg, 'vec0valuey', "absTime.seconds - op('tile_flash')['t']")
setexpr(tg, 'vec0valuez', "float(parent().par.Shots > 0)")
setexpr(tg, 'vec0valuew', "float(parent().par.Auto)")
for d in list(tg.docked):
	if d is not tsh:
		d.destroy()
nt = make(nullTOP, 'null_tile', 1400, 0)
connect(nt, 0, tg)
comp.par.opviewer = './null_tile'

# ---------------------------------------------------------------------------
# 4. Estado (Auto en out2) y pulsos
# ---------------------------------------------------------------------------
sc = comp.op('state')
setpar(sc, 'const3name', 'auto')
setexpr(sc, 'const3value', 'float(parent().par.Auto)')
pe = comp.op('snap_exec')
setpar(pe, 'pars', 'Snap Burst Openfolder')
pe.text = '''def onPulse(par):
	u = op('util').module
	if par.name == 'Snap':
		u.snap_pulse(parent())
	elif par.name == 'Burst':
		u.burst_pulse(parent())
	elif par.name == 'Openfolder':
		u.open_folder(parent())
	return

def onValueChange(par, prev):
	return

def onValuesChanged(changes):
	return

def onExpressionChange(par, val, prev):
	return

def onExportChange(par, val, prev):
	return

def onEnableChange(par, val, prev):
	return

def onModeChange(par, val, prev):
	return
'''
pe.cook(force=True)
print('build2: hecho')
