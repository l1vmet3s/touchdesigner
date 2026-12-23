# recXPORT — build5: Length = Cue Sequence (1.1.0)
# Ejecutar DENTRO del COMP después de build1 → build2 → build3. Idempotente; conserva los valores del panel.
# (Re-ejecutar build1 quita la opción del menú y deja Length en Bars: volver a elegirla tras este build.)
#
#   Record graba una pasada por los cues del cueCTRL (1.1.0) de la misma red: los marcados en su página Auto, en
#   orden, cada uno Every beats, y para sola. Al armar se pone ya el primer cue (un morph no sale al principio).
#   Los cambios de cue se cuentan en frames desde el inicio de la toma, con el mismo reloj que la duración.

comp = me.parent()
VERSION = '1.1.0'

ut = comp.op('util')
assert ut is not None and 'def audio_setup' in ut.text and 'def tile_res' in ut.text, \
	'build5: ejecutar antes build1, build2 y build3'

MARK = '# ---- build5: secuencia de cues ----'
UTIL = MARK + '''
def find_cue(comp):
	"""El cueCTRL de la misma red (el primero por nombre) que sepa dar una secuencia."""
	for o in sorted(comp.parent().children, key=lambda o: o.name.lower()):
		p = getattr(o.par, 'Module', None) if o.isCOMP else None
		if p is not None and str(p.eval()).startswith('cueCTRL') and o.op('util') is not None \\
				and hasattr(o.op('util').module, 'seq_plan'):
			return o
	return None


def seq_text(comp):
	c = find_cue(comp)
	if c is None:
		return 'no cueCTRL 1.1 in this network'
	cues, every = c.op('util').module.seq_plan(c)
	if not cues:
		return '%s: no cues stored' % c.name
	b = len(cues) * every
	return '%s: %d cues x %d beats = %d beats (%.1f s)' % (c.name, len(cues), every, b, b / max(rate(comp), 1e-6))


def seq_cue(comp, st):
	"""(util del cueCTRL, cueCTRL) de la toma en curso, o (None, None) si ya no está."""
	c = comp.parent().op(st['seq']['op'])
	return (c.op('util').module, c) if c is not None else (None, None)


def seq_refuse(comp, msg):
	set_ro(comp, 'State', msg)
	label(comp, 'NO CUES')


_arm_1 = arm


def arm(comp):
	st = st_of(comp)
	st.pop('seq', None)
	if comp.par.Length.eval() != 'cues':
		return _arm_1(comp)
	c = find_cue(comp)
	if c is None:
		return seq_refuse(comp, 'Cue Sequence: no cueCTRL 1.1 in this network')
	m = c.op('util').module
	cues, every = m.seq_plan(c)
	if not cues:
		return seq_refuse(comp, 'Cue Sequence: %s has no cues stored' % c.name)
	_arm_1(comp)
	if st['mode'] != 'armed':
		return
	st['seq'] = {'op': c.name, 'cues': list(cues), 'every': every, 'i': 0, 'fpc': 0.0}
	m.seq_hold(c)
	m.seq_fire(c, cues[0])


_begin_1 = begin


def begin(comp, b):
	st = st_of(comp)
	_begin_1(comp, b)
	q = st.get('seq')
	if q is None or st['mode'] != 'recording':
		return
	q['fpc'] = q['every'] / max(rate(comp), 1e-6) * project.cookRate
	q['i'] = 0
	st['nframes'] = int(round(len(q['cues']) * q['fpc']))
	m, c = seq_cue(comp, st)
	if m is not None and m.current(c) != q['cues'][0]:
		m.seq_fire(c, q['cues'][0])


_tick_1 = tick


def tick(comp):
	st = STATE.get(comp.path)
	if st is not None and st['mode'] != 'idle' and st.get('seq') is not None:
		m, c = seq_cue(comp, st)
		if m is not None:
			m.seq_hold(c)
			stopping = st['stopbeat'] is not None and beats(comp) >= st['stopbeat'] - 1e-6
			if st['mode'] == 'recording' and not stopping:
				q = st['seq']
				el = absTime.frame - st['f0']
				i = q['i']
				while i + 1 < len(q['cues']) and el >= int(round((i + 1) * q['fpc'])):
					i += 1
				if i != q['i']:
					q['i'] = i
					m.seq_fire(c, q['cues'][i])
	_tick_1(comp)


_stop_1 = stop


def stop(comp):
	"""En una secuencia, Stop at Bar End también vale: termina el compás en curso."""
	st = st_of(comp)
	if st['mode'] == 'recording' and st.get('seq') is not None and comp.par.Stopatbar.eval():
		u = bpb(comp)
		st['stopbeat'] = (math.floor(beats(comp) / u + 1e-6) + 1) * u
		return
	_stop_1(comp)


_label_1 = label


def label(comp, s):
	st = st_of(comp)
	q = st.get('seq')
	if q is not None and st['mode'] == 'recording' and s.startswith('REC'):
		s = 'REC  CUE %d / %d%s%s' % (q['i'] + 1, len(q['cues']),
									  '  -  STOPPING' if st['stopbeat'] else '', heavy_tag(st))
	_label_1(comp, s)


_set_ro_1 = set_ro


def set_ro(comp, name, v):
	if name == 'State' and str(v).startswith('Recording'):
		st = st_of(comp)
		q = st.get('seq')
		if q is not None:
			v = 'Recording cue %d / %d' % (q['i'] + 1, len(q['cues']))
	_set_ro_1(comp, name, v)


_finish_1 = finish


def finish(comp):
	_finish_1(comp)
	st_of(comp).pop('seq', None)


_cancel_1 = cancel


def cancel(comp):
	_cancel_1(comp)
	st_of(comp).pop('seq', None)


_length_tag_1 = length_tag


def length_tag(comp):
	q = st_of(comp).get('seq')
	if q is not None:
		return '%dcues_%gbpm' % (len(q['cues']), round(rate(comp) * 60.0, 1))
	return _length_tag_1(comp)
'''
t = ut.text
if MARK in t:
	t = t[:t.index(MARK)]
ut.text = t.rstrip() + chr(10) * 3 + UTIL

p = comp.par.Length
p.menuNames = ['free', 'seconds', 'bars', 'cues']
p.menuLabels = ['Free (until Stop)', 'Seconds', 'Bars', 'Cue Sequence (cueCTRL)']
comp.par.Stopatbar.label = 'Stop at Bar End (Free / Cues)'
comp.par.Stopatbar.enableExpr = "me.par.Length in ('free', 'cues')"

info = getattr(comp.par, 'Sequence', None)
if info is None:
	pg = next(x for x in comp.customPages if x.name == 'Record')
	info = pg.appendStr('Sequence', label='Cue Sequence')[0]
info.readOnly = False
info.expr = "me.op('util').module.seq_text(me) if me.par.Length == 'cues' else ''"
info.mode = ParMode.EXPRESSION
info.enableExpr = "me.par.Length == 'cues'"
info.readOnly = True

p = comp.par.Version
p.readOnly = False
p.default = p.val = VERSION
p.readOnly = True
b5 = comp.op('build5')
if b5 is not None:
	b5.nodeX, b5.nodeY = 100, 800
comp.clearScriptErrors(recurse=True)
print('build5: hecho (%s)' % VERSION)
