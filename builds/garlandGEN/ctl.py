# ctl de garlandGEN: lee los pares, lanza el trazado (engine) y guarda el resultado. Solo se ejecuta al cambiar algo
# (Retrace, un par de las páginas Trace / Circuit / Lights / Cable, o la imagen de in1 si Auto está On): nada por frame.
import time
import zlib
import numpy as np

STATE = {'res': None, 'tex': None, 'tried': False, 'seen': None, 'seen_t': 0.0, 'pending': False, 'dirty_t': 0.0, 'n': 0}

TRACE_PARS = ('Mode', 'Source', 'Threshold', 'Invert', 'Blur', 'Edgelow', 'Edgehigh', 'Minlen', 'Simplify', 'Smooth',
			  'Cornerangle', 'Levels', 'Rings', 'Ringstep', 'Traceres', 'Join', 'Start', 'Direction', 'Seed', 'Spacing', 'Jitter', 'Snapcorners',
			  'Maxbulbs', 'Sag', 'Sagvar', 'Gravity', 'Follow', 'Linksag', 'Segments')


def eng(comp):
	return comp.op('engine').module


def params(comp):
	P = {}
	for n in TRACE_PARS:
		p = comp.par[n]
		if p is None:                      # par de una fase posterior (build1 sin build4): usa el del motor
			continue
		v = p.eval()
		P[n.lower().replace('traceres', 'res')] = (bool(v) if p.style == 'Toggle' else v)
	P['res'] = int(P['res'])
	P['smooth'] = int(P['smooth'])
	P['segments'] = int(P['segments'])
	P['maxbulbs'] = int(P['maxbulbs'])
	P['seed'] = int(P['seed'])
	return P


def has_input(comp):
	return len(comp.inputConnectors[0].connections) > 0


def source_array(comp, delayed=False):
	if not has_input(comp):
		return None
	a = comp.op('in1').numpyArray(delayed=delayed)
	if a is None or a.ndim != 3 or a.shape[0] < 8:
		return None
	return np.ascontiguousarray(np.flipud(a).astype(np.float32))      # TD: fila 0 abajo → el motor quiere la fila 0 arriba


def set_status(comp, text):
	p = comp.par.Status
	p.readOnly = False
	p.val = text
	p.readOnly = True


def retrace(comp):
	"""Traza ahora (aunque Freeze esté On: Retrace es explícito)."""
	STATE['tried'] = True
	STATE['pending'] = False
	arr = source_array(comp)
	if arr is None:
		STATE['res'] = None
		set_status(comp, 'No input')
	else:
		try:
			res = eng(comp).trace(arr, params(comp))
		except Exception as e:
			STATE['res'] = None
			set_status(comp, 'Error: {}'.format(e))
			print('garlandGEN:', repr(e))
			raise
		STATE['res'] = res
		i = res['info']
		set_status(comp, '{} strands · {} bulbs · {} links · {:.0f} ms{}'.format(
			i['strands'], i['bulbs'], i['links'], i['ms'], ' · CAPPED' if i['capped'] else ''))
		sample = comp.op('in1').numpyArray(delayed=False)
		STATE['seen'] = sig(sample)
	publish(comp)


def publish(comp):
	"""Resultado → texturas de datos del render y nº de instancias (solo al cambiar el trazado)."""
	c = comp.op('n_data')
	if c is None:                    # fase 1 (build1) sin render: solo la vista previa
		comp.op('preview').cook(force=True)
		return
	tex = eng(comp).pack(STATE['res'])
	STATE['tex'] = tex
	c.par.const0value = tex['nbulbs']
	c.par.const1value = tex['ncable']
	if c.seq.const.numBlocks >= 6:           # caja de las bombillas (orígenes por posición)
		for k, v in enumerate(tex['box']):
			c.par['const%dvalue' % (k + 2)] = v
	comp.op('bulb_data').cook(force=True)
	comp.op('cable_data').cook(force=True)
	comp.op('preview').cook(force=True)
	if tex['truncated']:
		set_status(comp, comp.par.Status.eval() + ' · TRUNCATED')


def sig(a):
	if a is None:
		return None
	h, w = a.shape[:2]
	return zlib.crc32(np.ascontiguousarray(a[::max(h // 48, 1), ::max(w // 48, 1)]).tobytes())


def get(comp):
	"""Resultado actual; el primer cook sin resultado traza una vez (carga en frío)."""
	if STATE['res'] is None and not STATE['tried'] and has_input(comp):
		retrace(comp)
	return STATE['res']


def mark_dirty(comp):
	"""Un par cambió: traza cuando deje de moverse (≈ 0,2 s)."""
	if comp.par.Freeze.eval():
		return
	STATE['dirty_t'] = time.time()
	run("op({!r}).module.flush({!r})".format(comp.op('ctl').path, comp.path), delayMilliSeconds=220)


def flush(path):
	comp = op(path)
	if comp is None or time.time() - STATE['dirty_t'] < 0.2:
		return
	if STATE['dirty_t'] > 0:
		STATE['dirty_t'] = 0.0
		retrace(comp)


def watch(comp):
	"""Cada ~15 frames mira si la imagen de in1 cambió; si lleva 0,5 s quieta, traza otra vez."""
	STATE['n'] += 1
	if STATE['n'] % 15 or comp.par.Freeze.eval() or not comp.par.Auto.eval():
		return
	a = comp.op('in1').numpyArray(delayed=True) if has_input(comp) else None
	s = sig(a)
	now = time.time()
	if s != STATE['seen']:
		if s != STATE.get('last_s'):
			STATE['last_s'] = s
			STATE['seen_t'] = now
		elif now - STATE['seen_t'] > 0.5:
			retrace(comp)
	else:
		STATE['last_s'] = s
