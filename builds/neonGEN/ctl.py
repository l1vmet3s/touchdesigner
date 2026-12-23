# ctl de neonGEN: lee los pares, lanza el trazado (engine) y guarda el resultado. Solo trabaja al cambiar algo
# (Retrace, un par de Trace / Circuit, o la imagen de in1 con Auto On).
import time
import zlib
import numpy as np

STATE = {'res': None, 'tex': None, 'tried': False, 'seen': None, 'last_s': None, 'seen_t': 0.0, 'dirty_t': 0.0, 'n': 0}

TRACE_PARS = ('Mode', 'Source', 'Threshold', 'Invert', 'Blur', 'Levels', 'Rings', 'Ringstep', 'Edgelow', 'Edgehigh',
			  'Minlen', 'Simplify', 'Smooth', 'Cornerangle', 'Traceres', 'Start', 'Direction', 'Seed', 'Width',
			  'Tubelength', 'Gap', 'Openloops', 'Cutstyle', 'Double', 'Doublegap', 'Caps', 'Jumps', 'Maxjump', 'Supports',
			  'Supportspacing', 'Cables', 'Cablesag')


def params(comp):
	P = {}
	for n in TRACE_PARS:
		p = comp.par[n]
		if p is None:                      # par de una fase posterior: usa el del motor
			continue
		v = p.eval()
		P['res' if n == 'Traceres' else n.lower()] = bool(v) if p.style == 'Toggle' else v
	for k in ('res', 'smooth', 'seed', 'levels', 'rings'):
		P[k] = int(P[k])
	return P


def has_input(comp):
	return len(comp.inputConnectors[0].connections) > 0


def set_status(comp, text):
	p = comp.par.Status
	p.readOnly = False
	p.val = text
	p.readOnly = True


def sig(a):
	if a is None:
		return None
	h, w = a.shape[:2]
	return zlib.crc32(np.ascontiguousarray(a[::max(h // 48, 1), ::max(w // 48, 1)]).tobytes())


def retrace(comp):
	"""Traza ahora (aunque Freeze esté On: Retrace es explícito)."""
	STATE['tried'] = True
	STATE['dirty_t'] = 0.0
	a = comp.op('in1').numpyArray(delayed=False) if has_input(comp) else None
	if a is None or a.ndim != 3 or a.shape[0] < 8:
		STATE['res'] = None
		set_status(comp, 'No input')
	else:
		STATE['seen'] = STATE['last_s'] = sig(a)
		arr = np.ascontiguousarray(np.flipud(a).astype(np.float32))      # TD: fila 0 abajo → el motor la quiere arriba
		try:
			STATE['res'] = comp.op('engine').module.trace(arr, params(comp))
		except Exception as e:
			STATE['res'] = None
			set_status(comp, 'Error: {}'.format(e))
			raise
		i = STATE['res']['info']
		set_status(comp, '{} tubes · {} shapes · {} points · {:.0f} ms'.format(i['tubes'], i['groups'], i['points'], i['ms']))
	publish(comp)


def publish(comp):
	"""Resultado → textura de datos y nº de tramos (solo al cambiar el trazado)."""
	inp = comp.op('in1')
	tex = comp.op('engine').module.pack(STATE['res'], inp.width, inp.height)
	STATE['tex'] = tex
	comp.op('n_data').par.const0value = tex['npts']
	comp.op('tube_data').cook(force=True)
	res = STATE['res']
	nd = comp.op('n_data')
	setattr(nd.par, 'const2name', 'ngroups')
	setattr(nd.par, 'const3name', 'ntubes')
	nd.par.const2value = res['info']['groups'] if res else 0
	nd.par.const3value = res['info']['tubes'] if res else 0
	if comp.op('hw_data') is not None:
		hw = comp.op('engine').module.pack_hw(STATE['res'])
		STATE['hw'] = hw
		comp.op('n_data').par.const1value = hw['n']
		comp.op('hw_data').cook(force=True)
	if tex['truncated']:
		set_status(comp, comp.par.Status.eval() + ' · TRUNCATED')


def mark_dirty(comp):
	"""Un par cambió: traza cuando deje de moverse (≈ 0,2 s)."""
	if comp.par.Freeze.eval():
		return
	STATE['dirty_t'] = time.time()
	run("op({!r}).module.flush({!r})".format(comp.op('ctl').path, comp.path), delayMilliSeconds=220)


def flush(path):
	comp = op(path)
	if comp is None or STATE['dirty_t'] == 0 or time.time() - STATE['dirty_t'] < 0.2:
		return
	retrace(comp)


def watch(comp):
	"""Carga en frío: traza una vez. Después, con Auto, cada 15 frames mira si in1 cambió y lleva 0,5 s quieta."""
	STATE['n'] += 1
	if not STATE['tried']:
		if STATE['n'] > 2:
			retrace(comp)
		return
	if STATE['n'] % 15 or comp.par.Freeze.eval() or not comp.par.Auto.eval():
		return
	s = sig(comp.op('in1').numpyArray(delayed=True) if has_input(comp) else None)
	now = time.time()
	if s == STATE['seen']:
		STATE['last_s'] = s
	elif s != STATE['last_s']:
		STATE['last_s'] = s
		STATE['seen_t'] = now
	elif now - STATE['seen_t'] > 0.5:
		retrace(comp)
