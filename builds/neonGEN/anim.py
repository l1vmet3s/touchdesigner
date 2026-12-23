# anim de neonGEN: reloj y golpes. Sin Python por frame: el nivel de cada tubo se calcula en el vertex shader.
MODES = ['steady', 'ignite', 'chase', 'alternate', 'blink', 'drawon', 'breathe']
HITS = ['off', 'flash', 'blackout', 'step', 'random', 'reignite']


def running(comp):
	return comp.par.Anim.eval() != 'steady'


def used(comp, name):
	"""¿El efecto puede estar activo? Valor > 0 o un slot de Modulate moviéndolo."""
	am = comp.op('audiomod')
	return comp.par[name].eval() > 0 or (am is not None and am.module.mod_src(comp, name) != 'off')


def need_sec(comp):
	"""¿Hay algo que mire los segundos? Zumbido, parpadeo, averías o golpes."""
	return (used(comp, 'Buzz') or used(comp, 'Flicker') or used(comp, 'Broken')
			or comp.par.Hitaction.eval() != 'off')


def sign(comp):
	return -1.0 if comp.par.Reverse.eval() else 1.0


def fire(comp):
	"""Un golpe (pulso Hit, beat y, en la fase 5, audio): cuenta y hora para el shader."""
	h = comp.op('hit_data')
	comp.op('null_sec').cook(force=True)
	h.par.const1value = float(comp.op('null_sec')['s'].eval())
	h.par.const0value = h.par.const0value.eval() + 1


STATE = {}


def audio_live(comp):
	am = comp.op('audiomod')
	return am is not None and am.module.hits_live(comp)


def beat_on(comp):
	"""¿Hay que vigilar el reloj? Beat / Both, o Audio Hit sin audio que leer (vuelve a beats, como en la librería)."""
	t = comp.par.Hittrigger.eval()
	return t in ('beat', 'both') or (t == 'audio' and not audio_live(comp))


def audio_hit(comp):
	"""Desde util.on_hit_extra (golpe de audiomod)."""
	if comp.par.Hittrigger.eval() in ('audio', 'both'):
		fire(comp)


def tick(comp):
	"""Frame Start (solo con Hit Trigger Beat): un golpe cada vez que cambia el intervalo del reloj común."""
	k = int(comp.op('libclock').module.beats() // float(comp.par.Hitevery.eval()))
	s = STATE.setdefault(comp.path, {})
	prev = s.get('k')
	s['k'] = k
	if prev is not None and k != prev:
		fire(comp)
