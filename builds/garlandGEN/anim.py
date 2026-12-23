# anim de garlandGEN (fase 3): reloj y golpes de las luces. Sin Python por frame: el nivel de cada bombilla se calcula en el
# vertex shader a partir de los ciclos (null_clk), los segundos (null_sec) y el último golpe (hit_data).
MODES = ['steady', 'twinkle', 'blink', 'alternate', 'chase', 'wave', 'sparkle', 'drawon', 'breathe', 'comet']
HITS = ['off', 'flash', 'step', 'pop', 'burst']


def mode(comp):
	return MODES.index(comp.par.Anim.eval())


def running(comp):
	return comp.par.Anim.eval() != 'steady'


def need_sec(comp):
	return comp.par.Anim.eval() != 'steady' or comp.par.Hitaction.eval() != 'off'


def sign(comp):
	return -1.0 if comp.par.Reverse.eval() else 1.0


def fire(comp):
	"""Un golpe (el pulso Hit, y desde la fase 5 el golpe del audio): cuenta y hora para el shader."""
	h = comp.op('hit_data')
	h.par.const0value = h.par.const0value.eval() + 1
	h.par.const1value = float(comp.op('null_sec')['s'].eval())
	comp.op('null_sec').cook(force=True)


# ---- Hit Trigger: Manual (solo el pulso), Beat (cada Hit Every beats del reloj común), Audio Hit o Both ----
STATE = {}


def audio_live(comp):
	am = comp.op('audiomod')
	return am is not None and am.module.hits_live(comp)


def beat_on(comp):
	"""¿Hay que vigilar el reloj? Beat / Both, o Audio Hit sin audio que leer (vuelve a beats, como en el resto de la librería)."""
	t = comp.par.Hittrigger.eval()
	return t in ('beat', 'both') or (t == 'audio' and not audio_live(comp))


def audio_hit(comp):
	"""Desde util.on_hit_extra (golpe de audiomod)."""
	if comp.par.Hittrigger.eval() in ('audio', 'both'):
		fire(comp)


def tick(comp):
	"""Frame Start (solo activo con beat_on): un golpe cada vez que cambia el nº de intervalo del reloj común."""
	k = int(comp.op('libclock').module.beats() // float(comp.par.Hitevery.eval()))
	s = STATE.setdefault(comp.path, {})
	prev = s.get('k')
	s['k'] = k
	if prev is not None and k != prev:
		fire(comp)
