# cueCTRL — build5: secuencia para una grabadora (1.1.0)
# Ejecutar DENTRO del COMP después de build1 → build2 → build3. Idempotente; conserva valores y cues.
# (Re-ejecutar build1, 2 o 3 obliga a re-ejecutar este.)
#
#   Lo usa recXPORT con Length = Cue Sequence. La grabadora marca los tiempos en frames; cueCTRL solo dice qué cues
#   tocan y cada cuántos beats (seq_plan), lanza el que le piden (seq_fire) y aguanta su Auto mientras tanto
#   (seq_hold: caduca solo a los 3 frames sin renovarse, así no se queda parado si la grabadora desaparece).

comp = me.parent()
VERSION = '1.1.0'

ut = comp.op('util')
assert ut is not None and 'def rotation' in ut.text, 'build5: ejecutar antes build1, build2 y build3'

MARK = '# ---- build5: secuencia ----'
UTIL = MARK + '''
def seq_plan(comp):
	"""(cues marcados en la página Auto, en orden; beats por cue = Every)."""
	return rotation(comp), int(comp.par.Every.eval())


def seq_hold(comp):
	state(comp)['hold'] = 3


def seq_fire(comp, n):
	cancel_wait(comp)
	comp.par.Store.val = False
	return fire(comp, n)


_auto_step_4 = auto_step


def auto_step(comp):
	if state(comp).get('hold', 0) > 0:
		return
	_auto_step_4(comp)


_tick_4 = tick


def tick(comp, frame):
	_tick_4(comp, frame)
	s = state(comp)
	if s.get('hold', 0) > 0:
		s['hold'] -= 1
'''
t = ut.text
if MARK in t:
	t = t[:t.index(MARK)]
ut.text = t.rstrip() + chr(10) * 3 + UTIL

p = comp.par.Version
p.readOnly = False
p.default = p.val = VERSION
p.readOnly = True
b5 = comp.op('build5')
if b5 is not None:
	b5.nodeX, b5.nodeY = -900, -150
comp.clearScriptErrors(recurse=True)
ut.module.on_start(comp)
print('build5: hecho,', comp.par.Info.eval())
