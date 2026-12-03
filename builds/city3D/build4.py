# city3D — build4: movimiento y audio (fase 4). Ejecutar DENTRO del COMP DESPUÉS de build1 → build2 → build3
# (re-ejecutar uno obliga a re-ejecutar los siguientes: build4 parchea los shaders de build2 / build3). Idempotente.
#
#   Grow: a beat (Every) o con el golpe del audio (Every N Hits), una parte de los edificios (Chance) suma o resta
#   plantas (Step, Direction, Min / Max) con Slide (ease con Overshoot), Step (planta a planta) o Pop; Glide y Stagger.
#   Python solo en el evento: por edificio (de, a, t0, duración) en bld_tex; el vertex lo interpola con el reloj
#   en segundos (null_time) y, al terminar, Python reescribe de = a y duración 0 (el reloj deja de leerse, #411).
#   Height: escala de todas las alturas. Band Heights: cada edificio sigue una banda del audio (graves a la
#   izquierda, agudos a la derecha, o al azar): la ciudad como ecualizador.
#   Build-up: Coverage de edificios (0 = solo las plantas en el suelo, 1 = todos), en 5 órdenes, con Softness.
#   Reroll: a beat, con el golpe o con un pulso: los edificios bajan, se sortea otra ciudad (Seed + contador) y suben.
#   Audio + Modulate comunes (audiomod, entrada in2): Source in2 / audioCTRL, 4 bandas, Hit Band; Modulate de 6 slots
#   con destinos que no rehacen el plano (Height, Build-up, Band Heights, Coverage de la noche, Glow, cámara…).

comp = me.parent()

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

def make(optype, name, x, y, parent=None):
	host = parent or comp
	o = host.op(name)
	if o is not None and o.OPType != optype.__name__:
		o.destroy()
		o = None
	if o is None:
		o = host.create(optype, name)
	o.nodeX, o.nodeY = x, y
	return o

def snapshot(pages):
	saved = {}
	for pg in comp.customPages:
		if pg.name in pages:
			for p in pg.pars:
				if p.readOnly or p.style in ('Pulse', 'Momentary'):
					continue
				saved[p.name] = (p.mode, p.expr, p.val)
	return saved

def restore(saved):
	for name, (mode, expr, val) in saved.items():
		p = getattr(comp.par, name, None)
		if p is None:
			continue
		try:
			if mode == ParMode.EXPRESSION:
				p.expr = expr
				p.mode = mode
			elif p.style == 'Menu' and str(val) not in p.menuNames:
				print('restore: %s=%r ya no es válido, queda %r' % (name, val, p.val))
			elif p.isMenu:
				p.val = str(val)
			else:
				p.val = val
		except Exception as e:
			print('restore: AVISO', name, e)

for need in ('util', 'fill_mat_vertex', 'fill_mat_pixel', 'edges_mat_vertex', 'null_time', 'null_beats', 'libclock'):
	assert comp.op(need) is not None, 'build4: falta %s (ejecutar antes build1, build2 y build3)' % need
assert 'noche (fase 3)' in comp.op('fill_mat_pixel').text, 'build4: ejecutar antes build3'

# ---------------------------------------------------------------------------
# 1. Parámetros (Motion; Audio y Modulate los crea audiomod.install al final)
# ---------------------------------------------------------------------------
PAGES = ('Motion',)
saved = snapshot(PAGES)
for pg in list(comp.customPages):
	if pg.name in PAGES:
		pg.destroy()

def num(page, name, label, default, lo, hi, clamp=(True, False)):
	p = page.appendFloat(name, label=label)[0]
	p.default = p.val = default
	p.normMin, p.normMax = lo, hi
	p.clampMin, p.clampMax = clamp
	if clamp[0]:
		p.min = lo
	if clamp[1]:
		p.max = hi
	return p

def inum(page, name, label, default, lo, hi, clamp=(True, False)):
	p = page.appendInt(name, label=label)[0]
	p.default = p.val = default
	p.normMin, p.normMax = lo, hi
	p.clampMin, p.clampMax = clamp
	if clamp[0]:
		p.min = lo
	if clamp[1]:
		p.max = hi
	return p

def pmenu(page, name, label, names, labels, default):
	p = page.appendMenu(name, label=label)[0]
	p.menuNames, p.menuLabels = names, labels
	p.default = p.val = default
	return p

def toggle(page, name, label, default):
	p = page.appendToggle(name, label=label)[0]
	p.default = p.val = default
	return p

EVERY = ['0.25', '0.5', '1', '2', '4', '8', '16', '32']
EVERYL = ['1/4', '1/2', '1', '2', '4', '8', '16', '32']
TRIG = ['off', 'beat', 'hit', 'both']
TRIGL = ['Off', 'Every N Beats', 'Audio Hit', 'Beats + Audio Hit']
BORDERS = ['random', 'center', 'sweep', 'height', 'blocks']
pg = comp.appendCustomPage('Motion')
num(pg, 'Height', 'Height (all buildings)', 1.0, 0.0, 2.0)
num(pg, 'Bandheights', 'Band Heights (audio EQ)', 0.0, 0.0, 1.0, (True, True))
pmenu(pg, 'Bandlayout', 'Band Layout', ['x', 'random'], ['Low → High (left → right)', 'Random'], 'x')
pmenu(pg, 'Heightmode', 'Height Mode', ['floors', 'stretch'], ['Floors (add / remove floors)', 'Stretch (taller floors)'], 'floors')
toggle(pg, 'Floorsnap', 'Whole Floors Only', True)
inum(pg, 'Minvisible', 'Min Visible Floors (0 = can vanish)', 0, 0, 10)
toggle(pg, 'Footprints', 'Show Footprints at 0', False)
pmenu(pg, 'Grow', 'Grow', TRIG, TRIGL, 'off')
pmenu(pg, 'Growevery', 'Grow Every (beats)', EVERY, EVERYL, '2')
inum(pg, 'Growhits', 'Grow Every N Hits', 1, 1, 16)
num(pg, 'Growchance', 'Grow Chance (buildings)', 0.25, 0.0, 1.0, (True, True))
inum(pg, 'Growstep', 'Grow Step (max floors)', 3, 1, 20)
pmenu(pg, 'Growdir', 'Direction', ['both', 'grow', 'shrink', 'pulse'], ['Grow + Shrink', 'Grow', 'Shrink', 'Pulse (grow and come back)'], 'both')
num(pg, 'Growhold', 'Pulse Hold (beats)', 1.0, 0.0, 16.0)
inum(pg, 'Growmin', 'Grow Min Floors', 1, 1, 80)
inum(pg, 'Growmax', 'Grow Max Floors', 40, 1, 120)
pmenu(pg, 'Growanim', 'Animation', ['slide', 'step', 'pop'], ['Slide (the top rises)', 'Step (floor by floor)', 'Pop'], 'step')
num(pg, 'Floortime', 'Floor Time (beats per floor)', 0.25, 0.0, 4.0)
num(pg, 'Glide', 'Glide (beats)', 1.0, 0.0, 8.0)
num(pg, 'Overshoot', 'Overshoot', 0.3, 0.0, 1.0, (True, True))
num(pg, 'Growstagger', 'Stagger', 0.5, 0.0, 1.0, (True, True))
pg.appendPulse('Resetheights', label='Reset Heights')
num(pg, 'Buildup', 'Build-up (buildings shown)', 1.0, 0.0, 1.0, (True, True))
pmenu(pg, 'Buildorder', 'Build-up Order', BORDERS, ['Random', 'From Center', 'Sweep (left → right)', 'Low First', 'By Blocks'], 'random')
num(pg, 'Buildsoft', 'Build-up Softness', 0.25, 0.0, 1.0, (True, True))
pmenu(pg, 'Reroll', 'Reroll City', TRIG, TRIGL, 'off')
pmenu(pg, 'Rerollevery', 'Reroll Every (beats)', EVERY, EVERYL, '16')
inum(pg, 'Rerollhits', 'Reroll Every N Hits', 8, 1, 64)
num(pg, 'Rerollglide', 'Reroll Glide (beats)', 2.0, 0.1, 16.0)
num(pg, 'Rerollstagger', 'Reroll Stagger', 0.6, 0.0, 1.0, (True, True))
pg.appendPulse('Rerollnow', label='Reroll Now')
comp.par.Bandlayout.enableExpr = 'me.par.Bandheights > 0'
comp.par.Floorsnap.enableExpr = "me.par.Heightmode == 'floors'"
for n in ('Growevery',):
	comp.par[n].enableExpr = "me.par.Grow in ('beat', 'both')"
comp.par.Growhits.enableExpr = "me.par.Grow in ('hit', 'both')"
comp.par.Floortime.enableExpr = "me.par.Grow != 'off' and me.par.Growanim == 'step'"
comp.par.Growhold.enableExpr = "me.par.Grow != 'off' and me.par.Growdir == 'pulse'"
for n in ('Growchance', 'Growstep', 'Growdir', 'Growmin', 'Growmax', 'Growanim', 'Glide', 'Overshoot', 'Growstagger'):
	comp.par[n].enableExpr = "me.par.Grow != 'off'"
comp.par.Rerollevery.enableExpr = "me.par.Reroll in ('beat', 'both')"
comp.par.Rerollhits.enableExpr = "me.par.Reroll in ('hit', 'both')"
restore(saved)

# ---------------------------------------------------------------------------
# 2. Audio común (audiomod): el núcleo en su Text DAT; install al final
# ---------------------------------------------------------------------------
AUDIOMOD = '''# audiomod: audio y Modulate comunes de la librería.
# - Audio: 4 bandas (Low / Mid / High / Full) desde la entrada propia del módulo (audio en bruto o niveles) o desde
#   un audioCTRL del proyecto elegido en el panel (sin cable). Gate, Smooth, Trim por banda, golpes en una banda.
# - Modulate: 6 slots (Target, Source, Min / Max, Every, Steps); Source = Audio Low / Mid / High / Full, Beat Pulse,
#   Beat Random, LFO o Ramp. Solo las expresiones de los pars que lleva un slot pasan por val() (route).
# Se inserta en cada módulo con tools/splice_module.py (bloque AUDIOMOD) en un Text DAT 'audiomod'.
# Fuente: builds/_shared/audiomod_module.py. install(comp, cfg) crea / actualiza las páginas Audio y Modulate y la
# red am_* (crece hacia arriba desde cfg['pos']: filtros, niveles a +200, golpes a +350; re-ejecutable, sin destruir páginas: los valores del usuario se conservan). El resto son las funciones
# que leen las expresiones del módulo.
import math
import re
import zlib

VERSION = '1.2'          # 1.1: install(..., {'modulate': False}) = solo la página Audio
                         # 1.2: la búsqueda del audioCTRL no enlaza con los demás módulos y, sin ninguno, va a ~1 por segundo
SLOTS = 6
BANDS = ('low', 'mid', 'high', 'full')
BAND_LABELS = ('Low', 'Mid', 'High', 'Full')
SRC = (['off', 'low', 'mid', 'high', 'full', 'pulse', 'random', 'lfo', 'ramp'],
	   ['Off', 'Audio Low', 'Audio Mid', 'Audio High', 'Audio Full', 'Beat Pulse', 'Beat Random', 'LFO', 'Ramp'])
EV = (['0.25', '0.5', '1', '2', '4', '8', '16', '32'], ['1/4', '1/2', '1', '2', '4', '8', '16', '32'])
# compensación interna en Raw (× Gain): la música tiene menos energía en medios y agudos que en graves.
# Medido con música (p90 del RMS con cortes 200 / 2500 Hz: graves 0,39, medios 0,14, agudos 0,03): con Gain 2 y
# Trim 1 las tres bandas llegan a ~0,6–0,8 en los golpes.
RAW_COMP = [1.0, 2.5, 10.0, 1.0]
HIT_MIN = 0.12            # segundos mínimos entre golpes
RETRY = 1.0               # segundos entre búsquedas del audioCTRL mientras no se encuentra
STATE = {}


def state(comp):
	return STATE.setdefault(comp.path, {})


def pv(comp, name, default=None):
	p = getattr(comp.par, name, None)
	return p.eval() if p is not None else default


def cfg(comp):
	"""{'input': nombre del In CHOP de audio}: Table DAT am_cfg (viaja en el .tox; el storage lo vacía el export)."""
	s = state(comp)
	c = s.get('cfg')
	if c is None:
		c = {'input': 'in2'}
		t = comp.op('am_cfg')
		if t is not None:
			for r in t.rows():
				if len(r) >= 2:
					c[r[0].val] = r[1].val
		s['cfg'] = c
	return c


def targets(comp):
	"""[(key, label, par)] de los destinos de Modulate: el menú de M1 Target; key = par en minúsculas."""
	q = getattr(comp.par, 'M1target', None)
	if q is None:
		return []
	return [(k, l, k.capitalize()) for k, l in zip(q.menuNames, q.menuLabels)]


def _keys(comp):
	s = state(comp)
	k = s.get('keys')
	if k is None:
		t = targets(comp)
		k = ({x[2]: x[0] for x in t}, {x[0]: x[2] for x in t})
		s['keys'] = k
	return k


# ---- reloj ----
def beats(comp):
	n = comp.op('null_beats')
	if n is not None and n.numChans:
		return float(n[0].eval())
	lc = comp.op('libclock')
	return lc.module.beats() if lc is not None else 0.0


def bps(comp):
	u = comp.op('util')
	try:
		return float(u.module.bps(comp))
	except Exception:
		pass
	try:
		return float(op('/local/time').par.tempo.eval()) / 60.0
	except Exception:
		return 2.0


# ---- audioCTRL del proyecto (sin cable) ----
def _is_ctrl(o):
	p = getattr(o.par, 'Module', None)
	return p is not None and str(p.eval()).startswith('audioCTRL')


def _scope(comp):
	"""El COMP de proyecto que contiene al módulo (/project1 o el que sea): ahí se buscan los audioCTRL."""
	r = comp
	while r.parent() is not None and r.parent().parent() is not None:
		r = r.parent()
	return r


def ctrl_list(comp):
	"""audioCTRL del proyecto: primero los hermanos del módulo, después el resto."""
	# el filtro va en key=: mirar el par Module de cada COMP fuera de findChildren deja una dependencia (una línea en la
	# red) con todos los módulos del proyecto; así solo queda con los audioCTRL
	out = comp.parent().findChildren(type=COMP, depth=1, key=_is_ctrl)
	return out + [o for o in _scope(comp).findChildren(type=COMP, key=_is_ctrl) if o not in out]


def ctrl_name(comp, o):
	return o.name if o.parent() == comp.parent() else comp.parent().relativePath(o)


class _Menu:
	def __init__(self, names):
		self.menuNames = names
		self.menuLabels = names


def ctrl_menu(comp):
	"""menuSource del par Audioctrl: se evalúa al abrir el desplegable (lista viva)."""
	try:
		return _Menu([ctrl_name(comp, o) for o in ctrl_list(comp)])
	except Exception:
		return _Menu([])


def ctrl_op(comp):
	"""El audioCTRL elegido (vacío = el primero que se encuentre) o None. Encontrado, no se busca más mientras exista;
	si se pierde, se busca al momento y después cada RETRY s (cada módulo con su ritmo: no todos en el mismo frame)."""
	name = str(pv(comp, 'Audioctrl', '')).strip()
	s = state(comp)
	hit = s.get('ctrl')
	now = absTime.seconds
	if hit is not None and hit[0] == name:
		if hit[1]:
			o = op(hit[1])
			if o is not None and _is_ctrl(o):
				return o
		elif now < hit[2]:
			return None
	o = None
	if name:
		o = comp.parent().op(name)
		if o is not None and not _is_ctrl(o):
			o = None
	if o is None:
		lst = ctrl_list(comp)
		if name:
			lst = [x for x in lst if x.name == name] or []
		o = lst[0] if lst else None
	s['ctrl'] = (name, o.path if o is not None else '', now + RETRY * (1.0 + 0.5 * (zlib.crc32(comp.path.encode()) % 997) / 997.0))
	return o


# ---- niveles (0..1) por banda ----
def _input(comp):
	return comp.op(cfg(comp).get('input', 'in2'))


def mode(comp):
	"""'off', 'ctrl', 'raw' o 'level' (lo que se está usando ahora)."""
	p = comp.par
	if not p.Audio.eval():
		return 'off'
	if p.Audiosource.eval() == 'ctrl':
		return 'ctrl'
	c = _input(comp)
	if c is None or not c.numChans:
		return 'off'
	m = p.Audioinput.eval()
	if m == 'auto':
		m = 'raw' if c.rate > 1000 else 'level'
	return m


def _chan(c, name):
	try:
		ch = c[name]
		return float(ch.eval()) if ch is not None else None
	except Exception:
		return None


def raw_levels(comp):
	"""(low, mid, high, full) antes de Gate, 0..1. Una vez por frame (lo piden 5 expresiones)."""
	s = state(comp)
	f = absTime.frame
	hit = s.get('raw')
	if hit is not None and hit[0] == f:
		return hit[1]
	p = comp.par
	m = mode(comp)
	v = [0.0, 0.0, 0.0, 0.0]
	try:
		if m == 'ctrl':
			o = ctrl_op(comp)
			if o is not None:
				b, l = o.op('bandsOut'), o.op('level_name')
				for k in range(3):
					v[k] = _chan(b, 'band%d' % (k + 1)) or 0.0
				v[3] = _chan(l, 'level') or 0.0
		elif m == 'raw':
			n = comp.op('am_rms')
			if n is not None and n.numChans >= 4:
				g = p.Audiogain.eval()
				v = [float(n[k].eval()) * g * RAW_COMP[k] for k in range(4)]
		elif m == 'level':
			c = _input(comp)
			name = p.Audiochan.eval().strip()
			bands = [_chan(c, 'band%d' % (k + 1)) for k in range(3)]
			full = _chan(c, name) if name else _chan(c, 'level')
			if full is None:
				full = float(c[0].eval())
			v = [b if b is not None else full for b in bands] + [full]
	except Exception:
		v = [0.0, 0.0, 0.0, 0.0]
	if m in ('ctrl', 'raw', 'level'):
		for k, t in enumerate(('Lowtrim', 'Midtrim', 'Hightrim')):
			v[k] *= p[t].eval()
	v = tuple(min(max(x, 0.0), 1.0) for x in v)
	s['raw'] = (f, v)
	return v


def gated(comp, k):
	"""Banda k (0 low … 3 full) tras el Gate. Con Audio Off no lee nada (no crea dependencias)."""
	if not comp.par.Audio.eval():
		return 0.0
	g = comp.par.Audiogate.eval()
	v = raw_levels(comp)[k]
	return 0.0 if v <= g else (v - g) / max(1.0 - g, 1e-4)


def hit_in(comp):
	"""Lo que mira el detector de golpes: la banda Hit Band tras el Gate, menos Hit Level (> 0 = golpe)."""
	if not comp.par.Audio.eval():
		return -1.0
	return gated(comp, BANDS.index(comp.par.Hitband.eval())) - comp.par.Hitlevel.eval()


def band(comp, name):
	"""Nivel final (tras Gate y Smooth) de 'low' / 'mid' / 'high' / 'full'. 0 con Audio Off."""
	if not comp.par.Audio.eval():
		return 0.0
	n = comp.op('am_level')
	return float(n[name].eval()) if n is not None and n.numChans >= 4 else 0.0


def level(comp):
	return band(comp, 'full')


# ---- golpes ----
def on_hit(comp):
	"""Desde am_exec_hit: golpe de audio (mínimo HIT_MIN s entre golpes)."""
	now = absTime.seconds
	s = state(comp)
	if now - s.get('hit_t', -1e9) < HIT_MIN:
		return
	s['hit_t'] = now
	s['hits'] = s.get('hits', 0) + 1
	comp.op('hit').par.const0value = s['hits'] % 65536
	try:
		comp.par.Hits.val = s['hits']
	except Exception:
		pass
	u = comp.op('util')
	f = getattr(u.module, 'on_hit_extra', None) if u is not None else None
	if f is not None:
		f(comp)


def hit_count(comp):
	return int(comp.op('hit')['n'].eval())


def hit_age(comp):
	"""Segundos desde el último golpe (lee absTime: solo llamarla con la opción que la usa activa)."""
	return absTime.seconds - state(comp).get('hit_t', -1e9)


def hits_live(comp):
	"""¿Hay golpes posibles? (Audio On con algo que leer). Si no, lo que va por golpes vuelve a beats."""
	return mode(comp) != 'off'


# ---- Modulate ----
def mod_slot(comp, name):
	"""Primer slot activo cuyo Target es el par (0 = ninguno). Solo lee Target / Source: sin tiempo."""
	key = _keys(comp)[0].get(name)
	if key is None:
		return 0
	p = comp.par
	for i in range(1, SLOTS + 1):
		if p['M%dtarget' % i].eval() == key and p['M%dsrc' % i].eval() != 'off':
			return i
	return 0


def _acts(comp, i):
	"""¿El slot i actúa? (una fuente de audio con Audio Off no: manda el par)."""
	return not (comp.par['M%dsrc' % i].eval() in BANDS and not comp.par.Audio.eval())


def modded(comp, name):
	"""¿Lo lleva un slot ahora? (atenúa el par en su página)."""
	i = mod_slot(comp, name)
	return i > 0 and _acts(comp, i)


def _smooth(x):
	x = min(max(x, 0.0), 1.0)
	return x * x * (3.0 - 2.0 * x)


def _hash01(k, salt, seed):
	h = (int(k) * 374761393 + int(salt) * 668265263 + int(seed) * 2246822519) & 0xFFFFFFFF
	h = ((h ^ (h >> 13)) * 1274126177) & 0xFFFFFFFF
	h ^= h >> 16
	return (h & 0xFFFFFF) / float(0x1000000)


def mod_phase(comp, i):
	"""(nº de ciclo o disparo, fase 0..1). Pulse / Random con Trigger = Audio Hit: el nº de golpe y el tiempo desde
	él en intervalos de Every (sin audio, beats)."""
	p = comp.par
	ev = max(float(p['M%devery' % i].eval()), 0.0625)
	src = p['M%dsrc' % i].eval()
	if src in ('pulse', 'random') and p.Modtrigger.eval() == 'hit' and hits_live(comp):
		since = hit_age(comp) * bps(comp)
		return hit_count(comp), min(max(since / ev, 0.0), 1.0)
	b = beats(comp) / ev
	k = math.floor(b)
	return int(k), b - k


def mod_value(comp, i):
	"""0..1 de la fuente del slot i (antes de Min / Max)."""
	p = comp.par
	src = p['M%dsrc' % i].eval()
	if src in BANDS:
		v = band(comp, src)
	else:
		k, ph = mod_phase(comp, i)
		if src == 'lfo':
			v = 0.5 - 0.5 * math.cos(ph * 2.0 * math.pi)
		elif src == 'ramp':
			v = ph
		elif src == 'pulse':
			v = max(0.0, 1.0 - ph / max(p.Moddecay.eval(), 1e-3)) ** 2
		else:
			seed = pv(comp, 'Seed', 0)
			r1 = _hash01(k, 100 + i, seed)
			g = p.Modglide.eval()
			if g > 0.0:
				r0 = _hash01(k - 1, 100 + i, seed)
				v = r0 + (r1 - r0) * _smooth(ph / g)
			else:
				v = r1
	n = int(p['M%dsteps' % i].eval())
	if n >= 2:
		v = round(v * (n - 1)) / (n - 1)
	return v


def val(comp, name):
	"""El par tal cual, o su Modulate: Min → Max (fuente de audio con Audio Off = el par tal cual), en sus límites."""
	base = comp.par[name]
	i = mod_slot(comp, name)
	if not i or not _acts(comp, i):
		return base.eval()
	# caché por frame: un valor modulado lo piden a menudo varias expresiones (ya depende del tiempo)
	c = state(comp).setdefault('modcache', {})
	f = absTime.frame
	hit = c.get(name)
	if hit is not None and hit[0] == f:
		return hit[1]
	p = comp.par
	lo, hi = p['M%dmin' % i].eval(), p['M%dmax' % i].eval()
	v = lo + (hi - lo) * mod_value(comp, i)
	if base.clampMin:
		v = max(v, base.min)
	if base.clampMax:
		v = min(v, base.max)
	c[name] = (f, v)
	return v


def mod_src(comp, name):
	"""Source del slot que lleva el par ('off' si ninguno actúa)."""
	i = mod_slot(comp, name)
	return comp.par['M%dsrc' % i].eval() if i and _acts(comp, i) else 'off'


def mod_ranges(comp, i=None, reset=False):
	"""Rango de los sliders Min / Max = el de su Target; reset (al cambiar de Target): Min / Max a ese rango."""
	k2p = _keys(comp)[1]
	for j in ((i,) if i else range(1, SLOTS + 1)):
		pn = k2p.get(comp.par['M%dtarget' % j].eval())
		base = getattr(comp.par, pn, None) if pn else None
		if base is None:
			continue
		for suf in ('min', 'max'):
			q = comp.par['M%d%s' % (j, suf)]
			q.normMin, q.normMax = base.normMin, base.normMax
			if reset:
				q.val = base.normMin if suf == 'min' else base.normMax


# route: las expresiones de los pars que lleva un slot leen val(); las demás, el par directo (sin coste)
_RX = {}


def _rx(names):
	key = tuple(names)
	r = _RX.get(key)
	if r is None:
		alt = '(' + '|'.join(re.escape(n) for n in names) + ')'
		e = re.escape
		B = chr(92) + 'b'
		plain = re.compile(e('parent(') + '([0-9]*)' + e(').par.') + alt + B + '(' + e('.eval()') + ')?')
		viaval = re.compile(e('parent(') + '([0-9]*)' + e(").op('audiomod').module.val(parent(") + '[0-9]*' +
							e("), '") + alt + e("')"))
		legacy = re.compile(e("op('util').module.val(parent(), '") + alt + e("')"))
		r = (plain, viaval, legacy)
		_RX[key] = r
	return r


def route(comp):
	"""Reescribe las expresiones del módulo: par modulado → val(); si no, el par directo. Devuelve cuántas van por val."""
	names = [x[2] for x in targets(comp)]
	if not names:
		return 0
	plain, viaval, legacy = _rx(names)
	act = set(n for n in names if mod_slot(comp, n))
	n = 0
	for o in comp.findChildren(depth=None):
		for q in o.pars():
			if q.mode != ParMode.EXPRESSION:
				continue
			e = q.expr
			if '.par.' not in e and '.val(parent(' not in e:
				continue
			e2 = legacy.sub(lambda m: 'parent().par.%s.eval()' % m.group(1), e)
			e2 = viaval.sub(lambda m: 'parent(%s).par.%s.eval()' % (m.group(1), m.group(2)), e2)
			e2 = plain.sub(lambda m: ("parent(%s).op('audiomod').module.val(parent(%s), '%s')" % (m.group(1), m.group(1), m.group(2)))
						   if m.group(2) in act else m.group(0), e2)
			n += e2.count('.val(parent(')
			if e2 != e:
				q.expr = e2
	return n


def on_par(par):
	"""Desde am_param_exec."""
	comp = par.owner
	n = par.name
	if n[:1] == 'M' and n.endswith('target'):
		mod_ranges(comp, int(n[1:-6]), reset=True)
	if n[:1] == 'M' and (n.endswith('target') or n.endswith('src')):
		state(comp).pop('modcache', None)
		route(comp)
	if n in ('Audio', 'Audioctrl', 'Audiosource'):
		state(comp).pop('ctrl', None)


# =====================================================================================================
# install(comp, cfg): páginas Audio y Modulate + red am_* (lo llama el build del módulo)
#   cfg = {'input': 'in2', 'targets': [(key, label, par)...], 'defaults': [key × SLOTS],
#          'audio_extra': [pars del módulo en la página Audio, tras Hit Level], 'pos': (x, y),
#          'legacy_ops': [OPs del bloque de audio anterior], 'legacy_level': [(par viejo, target key, 'add' | 'mul' | 'fade')],
#          'legacy_slots': [{'key', 'src', 'min', 'max', 'every'}] (bloques fijos de Modulate), 'legacy_pars': {par: valor},
#          'legacy_chop': nombre del par OP 'Audio CHOP' de la versión anterior,
#          'modulate': False = solo la página Audio y la red am_* (módulos de solo golpes: targets puede ir vacío)}
# =====================================================================================================
def _warn(msg):
	print('audiomod: AVISO, ' + msg)


def _get(page, name, kind, label):
	"""Crea el par si falta (o si es de otro tipo) y le pone el label; conserva el valor si ya existía."""
	comp = page.owner
	p = getattr(comp.par, name, None)
	if p is not None and p.style != kind:
		try:
			p.destroy()
		except Exception as e:
			_warn('%s: %s' % (name, e))
		p = None
	new = p is None
	if new:
		f = {'Float': page.appendFloat, 'Int': page.appendInt, 'Toggle': page.appendToggle, 'Menu': page.appendMenu,
			 'StrMenu': page.appendStrMenu, 'Str': page.appendStr, 'Pulse': page.appendPulse}[kind]
		p = f(name, label=label)[0]
	p.label = label
	return p, new


def _num(page, name, label, default, lo, hi, clamp=(True, True), kind='Float'):
	p, new = _get(page, name, kind, label)
	p.normMin, p.normMax = lo, hi
	p.clampMin, p.clampMax = clamp
	if clamp[0]:
		p.min = lo
	if clamp[1]:
		p.max = hi
	p.default = default
	if new:
		p.val = default
	return p


def _menu(page, name, label, names, labels, default):
	p, new = _get(page, name, 'Menu', label)
	old = str(p.eval()) if not new else None
	p.menuNames, p.menuLabels = names, labels
	p.default = default
	if new or old not in names:
		p.val = default
	else:
		p.val = old
	return p


def _toggle(page, name, label, default):
	p, new = _get(page, name, 'Toggle', label)
	p.default = default
	if new:
		p.val = default
	return p


def _readonly(page, name, label, kind='Float'):
	p, new = _get(page, name, kind, label)
	p.readOnly = True
	return p


def _page(comp, name):
	for pg in comp.customPages:
		if pg.name == name:
			return pg
	return comp.appendCustomPage(name)


def _make(comp, optype, name, x, y):
	o = comp.op(name)
	if o is not None and o.OPType != optype.__name__:
		o.destroy()
		o = None
	if o is None:
		o = comp.create(optype, name)
	o.nodeX, o.nodeY = x, y
	o.viewer = False                                # con el visor abierto en el editor, cocinaría cada frame
	return o


def _connect(dst, idx, src):
	ic = dst.inputConnectors[idx]
	if ic.connections and ic.connections[0].owner != src:
		ic.disconnect()
	if not ic.connections:
		ic.connect(src)


def _set(o, name, v):
	p = getattr(o.par, name, None)
	if p is None:
		_warn('%s no tiene par %s' % (o.path, name))
		return
	p.val = v


def _expr(o, name, e):
	p = getattr(o.par, name, None)
	if p is None:
		_warn('%s no tiene par %s' % (o.path, name))
		return
	p.expr = e
	p.mode = ParMode.EXPRESSION


def _when(comp, names, e):
	for n in names:
		p = getattr(comp.par, n, None)
		if p is not None:
			p.enableExpr = e


CB = """def onOffToOn(channel, sampleIndex, val, prev):
	op('audiomod').module.on_hit(parent())
	return

def whileOn(channel, sampleIndex, val, prev):
	return

def onOnToOff(channel, sampleIndex, val, prev):
	return

def whileOff(channel, sampleIndex, val, prev):
	return

def onValueChange(channel, sampleIndex, val, prev):
	return
"""

PE = """def onValueChange(par, prev):
	op('audiomod').module.on_par(par)
	return

def onPulse(par):
	return
"""


NO_PAGES = ('Audio', 'Modulate', 'About', 'Tempo', 'Output', 'Presets', 'Looks', 'View')
NO_PARS = ('Bpm', 'Seed', 'Bypass', 'Version')
_RXR = []


def _rx_reads():
	"""Nombres de par leídos en el código Python de un DAT (comp.par.X / p.X / par['X'])."""
	if not _RXR:
		_RXR.append(re.compile("[.]par[.]([A-Z][a-z0-9]*)"))
		_RXR.append(re.compile("par[[]['" + chr(34) + "]([A-Z][a-z0-9]*)['" + chr(34) + "][]]"))
		_RXR.append(re.compile("(?<![A-Za-z0-9_])p[.]([A-Z][a-z0-9]*)[.]eval"))
	return _RXR


def foreign_reads(comp, skip=()):
	"""Pars que lee el Python de otros DATs del módulo (callbacks de Script OPs, motores insertados…): Modulate no los
	alcanza (route solo reescribe expresiones; val solo lo llama el util), así que no se ofrecen como destino."""
	out = set()
	for d in comp.findChildren(type=DAT, depth=None):
		n = d.name
		if n in ('util', 'audiomod', 'libclock') or n in skip or n.startswith(('build', 'diag')) or d.family != 'DAT':
			continue
		try:
			t = d.text
		except Exception:
			continue
		if '.par' not in t and 'p.' not in t:
			continue
		for rx in _rx_reads():
			out.update(rx.findall(t))
	return out


def auto_targets(comp, c):
	"""Todos los Float del módulo (y los Int de c['int_ok']) de sus páginas de contenido, en el orden del panel, con la
	página delante en la etiqueta. Fuera: Audio / Modulate / Tempo / Output…, solo lectura, expresiones, Seed / BPM y
	lo que lee Python fuera del util."""
	no_pages = set(NO_PAGES) | set(c.get('no_pages', ()))
	no_pars = set(NO_PARS) | set(c.get('no_pars', ())) | foreign_reads(comp, tuple(c.get('val_dats', ())))
	ints = set(c.get('int_ok', ()))
	out = []
	for pg in comp.customPages:
		if pg.name in no_pages:
			continue
		for q in pg.pars:
			if q.readOnly or q.name in no_pars or q.mode != ParMode.CONSTANT:
				continue
			if q.style == 'Float' or (q.style == 'Int' and q.name in ints):
				lab = q.label
				if len(q.tuplet) > 1:            # Position X / Y / Z (o 1 / 2 si no es un vector)
					lab += ' ' + ('XYZW' if len(q.tuplet) <= 4 else '1234')[q.vecIndex]
				out.append((q.name.lower(), '%s · %s' % (pg.name, lab), q.name))
	return out


PV_MARK = '# ---- audiomod: pv por val ----'
PV_TXT = chr(10).join([PV_MARK, 'def pv(comp, name, default=None):', chr(9) + 'p = getattr(comp.par, name, None)',
					   chr(9) + 'return default if p is None else val(comp, name)', ''])
_RXD = []


def _rx_dyn():
	if not _RXD:
		e = re.escape
		_RXD.append(re.compile(e('getattr(') + '(?:p|comp[.]par), ([^(),]+?)' + e(').eval()')))
		_RXD.append(re.compile(e('comp.par[') + '([^][,]+?)' + e('].eval()')))
	return _RXD


def util_val(comp, names, dats=()):
	"""En el util (y en los DATs de c['val_dats'], p. ej. callbacks de Script OPs), las lecturas de un par modulable
	(comp.par.X.eval() / p.X.eval() / getattr / comp.par[X], dentro de funciones con comp) pasan por val(): así
	Modulate llega también a lo que se calcula en Python. En el util solo si tiene val; en los otros, por audiomod."""
	n = 0
	for dn in ('util',) + tuple(dats):
		u = comp.op(dn)
		if u is None:
			continue
		if dn == 'util':
			if 'def val(comp, name)' not in u.text:
				continue
			fn = 'val('
		else:
			fn = "op('audiomod').module.val("
		t = u.text
		parts = t.split(chr(10) + 'def ')
		for k in range(1, len(parts)):
			head = parts[k].split(chr(10), 1)[0]
			if '(comp' not in head or head.startswith('val('):
				continue
			body = parts[k]
			for nm in names:
				for pre in ('comp.par.', 'p.'):
					a = pre + nm + '.eval()'
					if a in body:
						c = body.count(a)
						rep_ = fn + "comp, '%s')" % nm
						if pre == 'p.':          # solo el p del par: (?<![A-Za-z0-9_.])
							body = re.sub('(?<![A-Za-z0-9_.])' + re.escape(a), lambda m, r=rep_: r, body)
						else:
							body = body.replace(a, rep_)
						n += c
			# nombres calculados: getattr(p, X).eval() / getattr(comp.par, X).eval() / comp.par[X].eval()
			for rx in _rx_dyn():
				body, c = rx.subn(lambda m: fn + 'comp, %s)' % m.group(1), body)
				n += c
			parts[k] = body
		t2 = (chr(10) + 'def ').join(parts)
		# pv(comp, name, default) de los módulos que leen por nombre (gradientGEN): por val si existe el par
		if dn == 'util' and 'def pv(comp, name' in t2 and PV_MARK not in t2:
			t2 = t2.rstrip() + chr(10) * 3 + PV_TXT
		if t2 != t:
			u.text = t2
	return n


def relink(comp):
	"""Para los builds que se ejecutan después de install y reescriben el util o un DAT de val_dats (o añaden
	expresiones): vuelve a pasar sus lecturas por val() y a enrutar las expresiones."""
	cf = cfg(comp)
	n = 0
	if cf.get('auto') == '1':
		n = util_val(comp, [x[2] for x in targets(comp)], tuple(cf.get('val_dats', '').split()))
	return n, route(comp)


def install(comp, c):
	inp = c.get('input', 'in2')
	MOD = c.get('modulate', True)
	tl = list(c.get('targets', [])) if MOD else []
	if MOD and c.get('auto_targets'):            # la lista elegida primero; después, todos los demás números del panel
		have = set(x[2] for x in tl)
		tl += [x for x in auto_targets(comp, c) if x[2] not in have]
		lab = []                         # con la página delante también en los elegidos (la lista es larga)
		for key, l, pn in tl:
			q = getattr(comp.par, pn, None)
			pgn = q.page.name if q is not None and q.page is not None else ''
			lab.append((key, l if ' · ' in l or not pgn else '%s · %s' % (pgn, l), pn))
		tl = lab
	keys = [x[0] for x in tl]
	k2p = {x[0]: x[2] for x in tl}
	for key, lab, pn in tl:
		assert key == pn.lower(), 'audiomod: la key de %s debe ser %s' % (pn, pn.lower())
	ct = _make(comp, tableDAT, 'am_cfg', c.get('pos', (0, -800))[0] + 700, c.get('pos', (0, -800))[1] + 200)
	ct.clear()
	ct.appendRow(['input', inp])
	ct.appendRow(['auto', '1' if (MOD and c.get('auto_targets')) else '0'])
	ct.appendRow(['val_dats', ' '.join(c.get('val_dats', ()))])
	comp.unstore('am_cfg')
	state(comp).clear()
	P = comp.par

	# ---- 1. lo que hay que convertir, leído antes de tocar menús ----
	ab = getattr(P, 'Audioband', None)
	old_band = 'low' if (ab is not None and ab.eval() == 'kick') else 'full'
	old_src = {}
	for i in range(1, SLOTS + 1):
		q = getattr(P, 'M%dsrc' % i, None)
		if q is not None:
			old_src[i] = q.eval()
	old_chop = None                       # par OP 'Audio CHOP' de los módulos sin entrada de audio (patternGEN, liquid*)
	q = getattr(P, c.get('legacy_chop', ''), None) if c.get('legacy_chop') else None
	if q is not None:
		try:
			old_chop = q.eval()
		except Exception:
			old_chop = None
		q.destroy()
	legacy = []
	for old, key, how in c.get('legacy_level', []):
		q = getattr(P, old, None)
		if q is not None and q.mode == ParMode.CONSTANT and q.eval() and key in k2p:
			legacy.append((old, key, how, q.eval()))

	# ---- 2. página Audio ----
	pg = _page(comp, 'Audio')
	_toggle(pg, 'Audio', 'Enable', False)
	_menu(pg, 'Audiosource', 'Source', ['input', 'ctrl'], ['Input (%s)' % inp, 'audioCTRL (no cable)'], 'input')
	p, new = _get(pg, 'Audioctrl', 'StrMenu', 'audioCTRL (empty = first found)')
	if new:
		p.val = ''
	p.default = ''
	p.menuSource = "me.op('audiomod').module.ctrl_menu(me)"
	_menu(pg, 'Audioinput', 'Input Type', ['auto', 'level', 'raw'], ['Auto', 'Level (0-1)', 'Raw Audio'], 'auto')
	p, new = _get(pg, 'Audiochan', 'Str', 'Channel (empty = all / level)')
	p.default = ''
	_num(pg, 'Lowsplit', 'Low / Mid Split (Hz)', 200.0, 40.0, 1000.0, (True, False))
	_num(pg, 'Highsplit', 'Mid / High Split (Hz)', 2500.0, 500.0, 12000.0, (True, False))
	_num(pg, 'Audiogain', 'Gain (raw)', 2.0, 0.0, 20.0, (True, False))
	_num(pg, 'Lowtrim', 'Low Trim', 1.0, 0.0, 4.0, (True, False))
	_num(pg, 'Midtrim', 'Mid Trim', 1.0, 0.0, 4.0, (True, False))
	_num(pg, 'Hightrim', 'High Trim', 1.0, 0.0, 4.0, (True, False))
	_num(pg, 'Audiogate', 'Gate', 0.02, 0.0, 0.5)
	_num(pg, 'Audiolag', 'Smooth (s)', 0.08, 0.0, 1.0, (True, False))
	hb = _menu(pg, 'Hitband', 'Hit Band', list(BANDS), list(BAND_LABELS), 'low')
	if ab is not None:
		hb.val = old_band
	_num(pg, 'Hitlevel', 'Hit Level', 0.5, 0.0, 1.0)
	for k, b in enumerate(BAND_LABELS):
		_readonly(pg, 'Level' + BANDS[k], 'Level %s' % b)
	_readonly(pg, 'Hits', 'Hits', 'Int')
	for n in ('Audioband', 'Audiolevel'):
		q = getattr(P, n, None)
		if q is not None:
			q.destroy()
	extra = [n for n in c.get('audio_extra', []) if getattr(P, n, None) is not None]
	order = ['Audio', 'Audiosource', 'Audioctrl', 'Audioinput', 'Audiochan', 'Lowsplit', 'Highsplit', 'Audiogain',
			 'Lowtrim', 'Midtrim', 'Hightrim', 'Audiogate', 'Audiolag', 'Hitband', 'Hitlevel'] + extra + [
			'Levellow', 'Levelmid', 'Levelhigh', 'Levelfull', 'Hits']
	try:
		pg.sort(*order)
	except Exception as e:
		_warn('orden de Audio: %s' % e)
	for n in order:
		getattr(P, n).startSection = n in ('Audiosource', 'Lowsplit', 'Lowtrim', 'Hitband', 'Levellow') or bool(
			extra and n == extra[0])
	on = 'me.par.Audio'
	_when(comp, ['Audiosource', 'Lowtrim', 'Midtrim', 'Hightrim', 'Audiogate', 'Audiolag', 'Hitband', 'Hitlevel'], on)
	_when(comp, ['Audioctrl'], on + " and me.par.Audiosource == 'ctrl'")
	_when(comp, ['Audioinput', 'Audiochan'], on + " and me.par.Audiosource == 'input'")
	_when(comp, ['Lowsplit', 'Highsplit', 'Audiogain'], on + " and me.par.Audiosource == 'input' and me.par.Audioinput != 'level'")
	for k, b in enumerate(BANDS):
		q = getattr(P, 'Level' + b)
		q.expr = "me.op('am_level')['%s']" % b
		q.mode = ParMode.EXPRESSION

	# ---- 3. página Modulate ----
	if MOD:
		_modulate_page(comp, c, tl, keys, k2p)
	elif c.get('legacy_level') or c.get('legacy_slots'):
		_warn('modulate False: legacy_level / legacy_slots no se convierten')
	return _install_rest(comp, c, inp, tl, keys, k2p, legacy, old_src, old_band, old_chop, MOD)


def _modulate_page(comp, c, tl, keys, k2p):
	P = comp.par
	pg = _page(comp, 'Modulate')
	defs = list(c.get('defaults', [])) + keys * SLOTS
	order = []
	for i in range(1, SLOTS + 1):
		k = 'M%d' % i
		t = _menu(pg, k + 'target', 'Mod %d Target' % i, keys, [x[1] for x in tl], defs[i - 1])
		t.startSection = i > 1
		_menu(pg, k + 'src', 'Mod %d Source' % i, SRC[0], SRC[1], 'off')
		base = getattr(P, k2p[t.eval()])
		_num(pg, k + 'min', 'Mod %d Min' % i, base.normMin, base.normMin, base.normMax, (False, False))
		_num(pg, k + 'max', 'Mod %d Max' % i, base.normMax, base.normMin, base.normMax, (False, False))
		_menu(pg, k + 'every', 'Mod %d Every (beats)' % i, EV[0], EV[1], '1')
		_num(pg, k + 'steps', 'Mod %d Steps (0 = smooth)' % i, 0, 0, 16, (True, False), kind='Int')
		_when(comp, [k + 'min', k + 'max', k + 'steps'], "me.par.%ssrc != 'off'" % k)
		_when(comp, [k + 'every'], "me.par.%ssrc in ('pulse', 'random', 'lfo', 'ramp')" % k)
		order += [k + s for s in ('target', 'src', 'min', 'max', 'every', 'steps')]
	q = _menu(pg, 'Modtrigger', 'Pulse / Random Trigger', ['beat', 'hit'], ['Beats', 'Audio Hit'], 'beat')
	q.startSection = True
	_num(pg, 'Moddecay', 'Pulse Decay (of interval)', 1.0, 0.05, 1.0)
	_num(pg, 'Modglide', 'Random Glide (of interval)', 0.0, 0.0, 1.0)
	try:
		pg.sort(*(order + ['Modtrigger', 'Moddecay', 'Modglide']))
	except Exception as e:
		_warn('orden de Modulate: %s' % e)


def _install_rest(comp, c, inp, tl, keys, k2p, legacy, old_src, old_band, old_chop, MOD):
	P = comp.par
	# ---- 4. conversiones: Audio Level (1 banda) → la banda que usaba; Level → X viejos → slots libres ----
	for i, v in old_src.items():
		if v == 'level':
			P['M%dsrc' % i].val = old_band
			print('audiomod: Mod %d Audio Level → Audio %s' % (i, old_band.capitalize()))
	# bloques fijos de Modulate de versiones anteriores (particleGEN 2.1, shape3D 1.1, terrain3D): cada uno a un slot
	for d in (c.get('legacy_slots', []) if MOD else []):
		if d.get('src', 'off') == 'off' or d.get('key') not in k2p:
			continue
		free = [i for i in range(1, SLOTS + 1) if P['M%dsrc' % i].eval() == 'off']
		if not free:
			print('audiomod: AVISO, el Modulate de %s no se convierte: no quedan slots libres' % k2p[d['key']])
			continue
		i = free[0]
		src = old_band if d['src'] == 'level' else d['src']
		P['M%dtarget' % i].val = d['key']
		P['M%dsrc' % i].val = src
		P['M%dmin' % i].val = d.get('min', 0.0)
		P['M%dmax' % i].val = d.get('max', 1.0)
		if str(d.get('every')) in EV[0]:
			P['M%devery' % i].val = str(d['every'])
		print('audiomod: Modulate de %s → Mod %d (%s, %g → %g)' % (k2p[d['key']], i, src, d.get('min', 0.0), d.get('max', 1.0)))
	for old, key, how, k in (legacy if MOD else []):
		free = [i for i in range(1, SLOTS + 1) if P['M%dsrc' % i].eval() == 'off']
		pn = k2p[key]
		if any(P['M%dtarget' % i].eval() == key and P['M%dsrc' % i].eval() != 'off' for i in range(1, SLOTS + 1)):
			print('audiomod: AVISO, %s = %g no se convierte: %s ya lo lleva un slot' % (old, k, pn))
		elif not free:
			print('audiomod: AVISO, %s = %g no se convierte: no quedan slots libres' % (old, k))
		else:
			i = free[0]
			b = P[pn].eval()
			P['M%dtarget' % i].val = key
			P['M%dsrc' % i].val = old_band
			if how == 'fade':                       # Level → Opacity: silencio = base × (1 − k), nivel 1 = base
				P['M%dmin' % i].val = b * (1.0 - k)
				P['M%dmax' % i].val = b
			else:
				P['M%dmin' % i].val = b
				P['M%dmax' % i].val = b + k if how == 'add' else b * (1.0 + k)
			print('audiomod: %s %g → Mod %d (%s, Audio %s, %g → %g)' % (old, k, i, pn, old_band.capitalize(), P['M%dmin' % i].eval(), P['M%dmax' % i].eval()))
		q = getattr(P, old, None)
		if q is not None:
			q.destroy()
	for old, key, how in c.get('legacy_level', []):
		q = getattr(P, old, None)
		if q is not None:
			q.destroy()
	if old_chop is not None:              # apuntaba a un audioCTRL (o a algo dentro): Source = audioCTRL con ese nombre
		o, ctrl = old_chop, None
		while o is not None and ctrl is None:
			ctrl = o if (o.isCOMP and _is_ctrl(o)) else None
			o = o.parent()
		if ctrl is not None:
			P.Audiosource.val = 'ctrl'
			P.Audioctrl.val = ctrl_name(comp, ctrl)
			print('audiomod: Audio CHOP (%s) → Source = audioCTRL (%s)' % (old_chop.path, P.Audioctrl.eval()))
		else:
			print('audiomod: AVISO, Audio CHOP (%s): ahora el audio entra por %s (conectar el cable)' % (old_chop.path, inp))
	for n, v in c.get('legacy_pars', {}).items():
		q = getattr(P, n, None)
		if q is not None:
			q.val = v

	# ---- 5. red ----
	for n in c.get('legacy_ops', []):
		o = comp.op(n)
		if o is not None:
			o.destroy()
	x0, y0 = c.get('pos', (0, -800))
	i_in = comp.op(inp)
	if i_in is None:
		i_in = _make(comp, inCHOP, inp, x0, y0)
		i_in.par.label = 'audio'
	sel = _make(comp, selectCHOP, 'am_select', x0 + 175, y0)
	_connect(sel, 0, i_in)
	_expr(sel, 'channames', "parent().par.Audiochan.eval().strip() or '*'")
	mono = _make(comp, mathCHOP, 'am_mono', x0 + 350, y0)
	_connect(mono, 0, sel)
	_set(mono, 'chanop', 'avg')
	flt = []
	for j, (nm, kind, cut, src) in enumerate((('am_low', 'lowpass', 'Lowsplit', mono),
											   ('am_midhp', 'highpass', 'Lowsplit', mono),
											   ('am_high', 'highpass', 'Highsplit', mono))):
		f = _make(comp, audiofilterCHOP, nm, x0 + 525, y0 + 100 - 100 * j)
		_connect(f, 0, src)
		_set(f, 'filter', kind)
		_set(f, 'units', 'frequency')
		_expr(f, 'cutofffrequency', 'parent().par.%s' % cut)
		_set(f, 'rolloff', 24)
		flt.append(f)
	mid = _make(comp, audiofilterCHOP, 'am_mid', x0 + 700, y0)
	_connect(mid, 0, flt[1])
	_set(mid, 'filter', 'lowpass')
	_set(mid, 'units', 'frequency')
	_expr(mid, 'cutofffrequency', 'parent().par.Highsplit')
	_set(mid, 'rolloff', 24)
	mg = _make(comp, mergeCHOP, 'am_merge', x0 + 875, y0)
	for j, src in enumerate((flt[0], mid, flt[2], mono)):
		_connect(mg, j, src)
	_set(mg, 'duplicate', 'unique')
	rms = _make(comp, analyzeCHOP, 'am_rms', x0 + 1050, y0)
	_connect(rms, 0, mg)
	_set(rms, 'function', 'rmspower')
	lv = _make(comp, constantCHOP, 'am_levels', x0, y0 + 200)
	for k, b in enumerate(BANDS):
		_set(lv, 'const%dname' % k, b)
		_expr(lv, 'const%dvalue' % k, "op('audiomod').module.gated(parent(), %d)" % k)
	lg = _make(comp, lagCHOP, 'am_lag', x0 + 175, y0 + 200)
	_connect(lg, 0, lv)
	_set(lg, 'lagunit', 'seconds')
	_expr(lg, 'lag1', 'parent().par.Audiolag')
	_expr(lg, 'lag2', 'parent().par.Audiolag')
	nl = _make(comp, nullCHOP, 'am_level', x0 + 350, y0 + 200)
	_connect(nl, 0, lg)
	hi_ = _make(comp, constantCHOP, 'am_hitin', x0, y0 + 350)
	_set(hi_, 'const0name', 'hit')
	_expr(hi_, 'const0value', "op('audiomod').module.hit_in(parent())")
	hl = _make(comp, logicCHOP, 'am_hitlogic', x0 + 175, y0 + 350)
	_connect(hl, 0, hi_)
	_set(hl, 'convert', 'pos')
	nh = _make(comp, nullCHOP, 'am_hitnull', x0 + 350, y0 + 350)
	_connect(nh, 0, hl)
	_expr(nh, 'cooktype', "'always' if parent().par.Audio else 'selective'")   # el CHOP Execute no tira de su CHOP
	eh = _make(comp, chopexecuteDAT, 'am_exec_hit', x0 + 525, y0 + 350)
	eh.text = CB
	_set(eh, 'chop', 'am_hitnull')
	_set(eh, 'offtoon', True)
	_set(eh, 'valuechange', False)
	ht = _make(comp, constantCHOP, 'hit', x0 + 700, y0 + 350)     # nº de golpes (lo escribe on_hit)
	_set(ht, 'const0name', 'n')
	pe = _make(comp, parameterexecuteDAT, 'am_param_exec', x0 + 525, y0 + 200)
	pe.text = PE
	_set(pe, 'op', '..')
	_set(pe, 'pars', ' '.join(['M%d%s' % (i, s) for i in range(1, SLOTS + 1) for s in ('target', 'src') if MOD] +
						   ['Audio', 'Audioctrl', 'Audiosource']))
	_set(pe, 'valuechange', True)
	_set(pe, 'onpulse', False)

	# ---- 6. los pars que puede llevar Modulate se atenúan cuando un slot los lleva ----
	for key, lab, pn in tl:
		q = P[pn]
		e = _unmod(q.enableExpr or '')
		m = "not me.op('audiomod').module.modded(me, '%s')" % pn
		q.enableExpr = '(%s) and %s' % (e, m) if e else m
	# Modulate justo después de Audio y About al final (el resto de páginas, en su orden)
	names = [x.name for x in comp.customPages if x.name not in ('Modulate', 'About')]
	k = names.index('Audio') + 1 if 'Audio' in names else len(names)
	has_mod = 'Modulate' in [x.name for x in comp.customPages]
	names = names[:k] + (['Modulate'] if has_mod else []) + names[k:] + (['About'] if 'About' in [x.name for x in comp.customPages] else [])
	try:
		comp.sortCustomPages(*names)
	except Exception as e:
		_warn('orden de páginas: %s' % e)
	if MOD:
		mod_ranges(comp)
	nv = util_val(comp, [x[2] for x in tl], tuple(c.get('val_dats', ()))) if (MOD and c.get('auto_targets')) else 0
	n = route(comp)
	pe.cook(force=True)
	if nv:
		print('audiomod: %d lecturas del util por val()' % nv)
	if MOD:
		print('audiomod %s: Audio + Modulate (%d slots, %d destinos), %d expresiones por val' % (VERSION, SLOTS, len(tl), n))
	else:
		print('audiomod %s: solo Audio (sin Modulate)' % VERSION)
	return n


def _unmod(e):
	"""Quita el 'not …modded(me, X)' que añadió una instalación anterior (o el util de decayFX 1.1): el resto es el
	enableExpr propio del par (que se envolvió entre paréntesis)."""
	for mod in ('audiomod', 'util'):
		tag = "not me.op('%s').module.modded(me, '" % mod
		if tag in e:
			e = e[:e.index(tag)].rstrip()
			if e.endswith(' and'):
				e = e[:-4].rstrip()
				if e.startswith('(') and e.endswith(')'):
					e = e[1:-1]
			return e.strip()
	return e
'''
amd = make(textDAT, 'audiomod', -1300, 600)
amd.par.language = 'python'
amd.text = AUDIOMOD

# ---------------------------------------------------------------------------
# 3. util (corta su sección y la vuelve a añadir)
# ---------------------------------------------------------------------------
MARK = '# ---- fase 4: movimiento ----'
UTIL4 = MARK + '''
_ANIM = {}         # por COMP: animación de plantas por edificio (se rehace con el plano)
_RR = {}           # por COMP: Reroll en curso y pasos (sobrevive al cambio de plano)


def val(comp, name):
	"""El par o su Modulate (audiomod)."""
	return op('audiomod').module.val(comp, name)


def am():
	return op('audiomod').module


def now(comp):
	n = comp.op('null_time')
	return float(n[0].eval()) if n is not None and n.numChans else 0.0


def beats_now(comp):
	n = comp.op('null_beats')
	return float(n[0].eval()) if n is not None and n.numChans else 0.0


def trig(comp, name):
	"""Modo de un disparador (Grow / Reroll); sin golpes posibles, lo de golpe vuelve a beats (#331)."""
	pp = comp.par                                     # sin val(): los menús no se modulan
	m = pp[name].eval()
	if m in ('hit', 'both') and not am().hits_live(comp):
		return 'beat'
	return m


_clock_on_b3 = clock_on


def clock_on(comp):
	pp = comp.par                                     # sin val(): no se modulan
	return (_clock_on_b3(comp) or trig(comp, 'Grow') in ('beat', 'both') or trig(comp, 'Reroll') in ('beat', 'both')
		or float(pp['Orbitswing'].eval()) > 0.0
		or any(pp['M%dsrc' % i].eval() in ('pulse', 'random', 'lfo', 'ramp') for i in range(1, 7) if pp['M%dsrc' % i] is not None))


def _st(comp):
	"""Estado de la animación de plantas: (de, a, t0, duración) por edificio; plantas de arriba y mínimo."""
	L = layout(comp)
	s = _ANIM.get(comp.path)
	if s is not None and s['key'] == L['key']:
		return s
	v = L['vol']
	nb = int(L['nbuild'])
	ex = vol_extra(L)
	ftop = np.ones(nb)
	dmin = np.full(nb, -1e9)
	m_ = (v[:, 6] == 0.0) & (v[:, 7] >= 0) & (ex[:, 0] > 0.5)
	if m_.any() and nb > 0:
		b_ = v[m_, 7].astype(np.int64)
		np.maximum.at(ftop, b_, v[m_, 5])
		np.maximum.at(dmin, b_, v[m_, 4] + 1.0 - v[m_, 5])     # cada volumen de arriba conserva al menos 1 planta
	arr = np.zeros((max(nb, 1), 4), dtype=np.float32)
	bsid = list(L.get('bsid', []))
	old = _ANIM.get(comp.path)
	keep = {}
	if old is not None and old.get('bsid') and old.get('salt') == salt(comp):
		# el plano cambió (Drift avanza, otro par): los edificios que siguen conservan su animación por su id estable
		pos = {sd: k for k, sd in enumerate(old['bsid'])}
		for k, sd in enumerate(bsid):
			j = pos.get(sd)
			if j is not None and j < len(old['arr']):
				arr[k] = old['arr'][j]
		keep = {'gstep': old['gstep'], 'gcount': old['gcount']}
	s = {'key': L['key'], 'arr': arr, 'nb': nb, 'ftop': ftop, 'dmin': dmin, 'bsid': bsid, 'salt': salt(comp),
		'gstep': keep.get('gstep'), 'gcount': keep.get('gcount', 0), 'dirty': True, 'inflight': bool((arr[:, 3] > 0).any())}
	_ANIM[comp.path] = s
	return s


def _ease(p, ov):
	q = p - 1.0
	return 1.0 + (ov + 1.0) * q * q * q + ov * q * q


def _delta(a, t, mode, ov):
	f, to, t0, du = float(a[0]), float(a[1]), float(a[2]), float(a[3])
	p = 1.0 if du <= 0.0 else min(max((t - t0) / du, 0.0), 1.0)
	if mode == 'step':
		d = to - f
		return f + math.copysign(math.floor(abs(d) * p + 1e-4), d)
	return f + (to - f) * _ease(p, ov)


def _set_inflight(comp, s, on):
	s['inflight'] = on
	c = comp.op('anim_on')
	if c is not None and bool(c.par.const0value.eval()) != on:
		c.par.const0value = 1.0 if on else 0.0


def _dur(comp, mode, df):
	"""Duración de una animación de df plantas: Step = Floor Time por planta, Slide = Glide, Pop = 0 (segundos)."""
	p = comp.par
	bps = max(rate(comp), 1e-3)
	if mode == 'pop':
		return 0.0
	if mode == 'step':
		return abs(df) * float(p.Floortime.eval()) / bps
	return float(p.Glide.eval()) / bps


def grow_event(comp):
	s = _st(comp)
	nb = s['nb']
	if nb <= 0:
		return
	p = comp.par
	t = now(comp)
	mode = p.Growanim.eval()
	ov = float(p.Overshoot.eval()) * 2.5
	rng = random.Random(seed(comp) * 31 + s['gcount'] * 7 + 3)
	s['gcount'] += 1
	ch = float(val(comp, 'Growchance'))
	k = int(ch * nb)
	if rng.random() < ch * nb - k:
		k += 1
	if k <= 0:
		return
	stg = float(p.Growstagger.eval())
	step_max = max(1, int(p.Growstep.eval()))
	dirm = p.Growdir.eval()
	gmin, gmax = int(p.Growmin.eval()), int(p.Growmax.eval())
	hold = float(p.Growhold.eval()) / max(rate(comp), 1e-3)
	arr = s['arr']
	ret = s.setdefault('ret', {})
	fly = False
	for b in rng.sample(range(nb), min(k, nb)):
		cur = _delta(arr[b], t, mode, ov)
		total = s['ftop'][b] + float(arr[b][1])              # hacia donde iba
		lo = max(float(gmin), s['ftop'][b] + s['dmin'][b])
		hi = max(lo, float(gmax))
		st = rng.randint(1, step_max)
		if dirm == 'pulse':                                  # crece desde su altura y vuelve tras Pulse Hold
			new = min(s['ftop'][b] + st, hi)
		else:
			d = 1 if dirm == 'grow' else -1 if dirm == 'shrink' else rng.choice((-1, 1))
			new = total + d * st
			if new > hi or new < lo:                         # en el tope: rebota (Both) o se queda en el límite
				new = total - d * st if dirm == 'both' else new
			new = min(max(new, lo), hi)
		dlt = new - s['ftop'][b]
		dur = _dur(comp, mode, dlt - cur)
		t0 = t + rng.random() * stg * max(dur, 0.25 / max(rate(comp), 1e-3))
		arr[b] = (cur, dlt, t0, dur)
		if dirm == 'pulse':
			ret[b] = t0 + dur + hold
		fly = fly or dur > 0.0 or dirm == 'pulse'
	s['dirty'] = True
	_set_inflight(comp, s, fly or bool(ret))


def reset_heights(comp):
	s = _st(comp)
	p = comp.par
	t = now(comp)
	mode, ov = p.Growanim.eval(), float(p.Overshoot.eval()) * 2.5
	fly = False
	for b in range(s['nb']):
		cur = _delta(s['arr'][b], t, mode, ov)
		dur = _dur(comp, mode, cur)
		s['arr'][b] = (cur, 0.0, t, dur)
		fly = fly or dur > 0.0
	s.get('ret', {}).clear()
	s['dirty'] = True
	_set_inflight(comp, s, fly)


def reroll_start(comp):
	r = _RR.setdefault(comp.path, {})
	if r.get('phase'):
		return
	r['phase'] = 'out'
	r['t0'] = now(comp)
	r['dur'] = max(float(comp.par.Rerollglide.eval()) / max(rate(comp), 1e-3), 0.05) * 0.5


def _reroll_p(comp, v):
	c = comp.op('reroll_p')
	if c is not None and abs(float(c.par.const0value.eval()) - v) > 1e-6:
		c.par.const0value = v


def on_hit_extra(comp):
	"""Golpe del audio (lo llama audiomod tras contarlo)."""
	n = am().hit_count(comp)
	if trig(comp, 'Grow') in ('hit', 'both') and n % max(1, int(comp.par.Growhits.eval())) == 0:
		grow_event(comp)
	if trig(comp, 'Reroll') in ('hit', 'both') and n % max(1, int(comp.par.Rerollhits.eval())) == 0:
		reroll_start(comp)


def tick(comp):
	"""Execute onFrameStart: pasos a beat, fin de las animaciones, Reroll. Casi nada si todo está quieto."""
	g, rr = trig(comp, 'Grow'), trig(comp, 'Reroll')
	r = _RR.setdefault(comp.path, {})
	if g in ('beat', 'both') or rr in ('beat', 'both'):
		b = beats_now(comp)
		if g in ('beat', 'both'):
			s = _st(comp)
			k = math.floor(b / max(float(comp.par.Growevery.eval()), 1e-3))
			if s['gstep'] is not None and k != s['gstep']:
				grow_event(comp)
			s['gstep'] = k
		if rr in ('beat', 'both'):
			k = math.floor(b / max(float(comp.par.Rerollevery.eval()), 1e-3))
			if r.get('step') is not None and k != r['step']:
				reroll_start(comp)
			r['step'] = k
	# Reroll: baja (out), otra ciudad, sube (in)
	if r.get('phase'):
		t = now(comp)
		pr = (t - r['t0']) / max(r['dur'], 1e-3)
		if r['phase'] == 'out':
			if pr >= 1.0:
				n = comp.op('reroll_n')
				n.par.const0value = int(n.par.const0value.eval()) + 1
				comp.op('vol_tex').cook(force=True)
				r['phase'], r['t0'] = 'in', t
				_reroll_p(comp, 0.0)
			else:
				_reroll_p(comp, 1.0 - pr)
		else:
			if pr >= 1.0:
				r['phase'] = None
				_reroll_p(comp, 1.0)
			else:
				_reroll_p(comp, pr)
	s = _ANIM.get(comp.path)
	if s is not None and s['key'] != layout(comp)['key']:
		s = _st(comp)
	if s is not None:
		a = s['arr']
		if s['inflight']:
			t = now(comp)
			ret = s.get('ret')
			if ret:                                          # Pulse: vuelve a su altura tras Pulse Hold
				mode, ov = comp.par.Growanim.eval(), float(comp.par.Overshoot.eval()) * 2.5
				for b_ in [b_ for b_, tr in ret.items() if t >= tr]:
					if b_ < len(a):
						cur = _delta(a[b_], t, mode, ov)
						a[b_] = (cur, 0.0, t, _dur(comp, mode, cur))
					del ret[b_]
					s['dirty'] = True
			fly = a[:, 3] > 0.0
			done = fly & (t >= a[:, 2] + a[:, 3])
			if done.any():
				a[done, 0] = a[done, 1]
				a[done, 2] = 0.0
				a[done, 3] = 0.0
				s['dirty'] = True
			if not (a[:, 3] > 0.0).any() and not s.get('ret'):
				_set_inflight(comp, s, False)
		if s['dirty']:
			s['dirty'] = False
			comp.op('bld_tex').cook(force=True)


def cook_bld(scriptOp):
	"""bld_tex: un texel por edificio (de, a, t0, duración) en plantas y segundos."""
	comp = scriptOp.parent()
	s = _st(comp)
	a = s['arr']
	n = max(1, len(a))
	rows = -(-n // TEXW)
	out = np.zeros((rows * TEXW, 4), dtype=np.float32)
	out[:len(a)] = a
	scriptOp.copyNumpyArray(out.reshape(rows, TEXW, 4))


def anim_t(comp):
	"""Segundos para el vertex solo con animaciones en curso (anim_on crea la dependencia siempre)."""
	c = comp.op('anim_on')
	return now(comp) if c is not None and c['on'].eval() > 0.5 else 0.0


CDATA_HOOKS = []   # build5: funciones (comp, d) que añaden canales a cdata


def cdata_build(comp):
	"""Canales de cdata: plano (en un solo cook; la cámara va aparte, en camdata, y puede girar cada frame)."""
	d = {'first': first_vol(comp), 'count': draw_count(comp), 'half': city_half(comp), 'maxf': maxf(comp)}
	for f in CDATA_HOOKS:
		f(comp, d)
	return d


def cook_camdata(scriptOp):
	"""camdata: posición, giro y encuadre de la cámara (con Orbit / Swing se recalcula cada frame, ~0,3 ms)."""
	comp = scriptOp.parent()
	C = cam(comp)
	d = {}
	for k, a in enumerate('xyz'):
		d['pos' + a] = C['pos'][k]
		d['fwd' + a] = C['fwd'][k]
	d.update({'rx': C['rx'], 'ry': C['ry'], 'ow': C['ow'], 'near': C['near'], 'far': C['far'],
		'persp': float(C['persp']), 'bias': bias(comp)})
	scriptOp.clear()
	scriptOp.isTimeSlice = False
	scriptOp.numSamples = 1
	for n, v in d.items():
		ch = scriptOp.appendChan(n)
		ch[0] = float(v)


def orbit_rate(comp):
	"""Orbit Speed en grados por segundo (al tempo)."""
	if am().modded(comp, 'Orbitspeed'):
		absTime.frame                                      # modulado: depende del tiempo (val guarda en caché por frame, #487)
	return float(val(comp, 'Orbitspeed')) * rate(comp)


def cook_cdata(scriptOp):
	comp = scriptOp.parent()
	d = cdata_build(comp)
	scriptOp.clear()
	scriptOp.isTimeSlice = False
	scriptOp.numSamples = 1
	for n, v in d.items():
		ch = scriptOp.appendChan(n)
		ch[0] = float(v)


def anim_mode(comp):
	return float(['slide', 'step', 'pop'].index(comp.par.Growanim.eval()))


def reroll_amount(comp):
	c = comp.op('reroll_p')
	return float(c['p'].eval()) if c is not None and c.numChans else 1.0


def bands(comp, i):
	"""Niveles de las bandas para Band Heights (0 sin la opción: sin dependencia del audio)."""
	if val(comp, 'Bandheights') <= 0.0:
		return 0.0
	return am().band(comp, ('low', 'mid', 'high', 'full')[i])


def maxf(comp):
	L = layout(comp)
	return float(L.get('maxf0', L['maxf']))


_change_pos_b3 = change_pos
_change_fade_b3 = change_fade


def change_pos(comp):
	"""Night Change = Audio Hit: nº de cambio + progreso del fundido desde el último golpe (sin audio, beats)."""
	if night(comp) and comp.par.Litchange.eval() == 'hit':
		if not am().hits_live(comp):
			return beats_now(comp) / max(float(comp.par.Litevery.eval()), 1e-3)
		k = am().hit_count(comp) // max(1, int(comp.par.Lithits.eval()))
		age = am().hit_age(comp) * rate(comp)
		return k + min(age / max(float(comp.par.Litchangefade.eval()), 1e-3), 0.999)
	return _change_pos_b3(comp)


def change_fade(comp):
	if night(comp) and comp.par.Litchange.eval() == 'hit' and am().hits_live(comp):
		return 1.0
	return _change_fade_b3(comp)


_clock_on_b4 = clock_on


def clock_on(comp):
	return _clock_on_b4(comp) or (night(comp) and comp.par.Litchange.eval() == 'hit' and not am().hits_live(comp))
'''
ut = comp.op('util')
t = ut.text
if MARK in t:                                              # solo su sección y en su sitio (#497): las de las fases
	i_ = t.index(MARK)                                     # siguientes la envuelven y deben seguir detrás
	j_ = t.find(chr(10) + '# ---- fase ', i_ + len(MARK))
	ut.text = t[:i_] + UTIL4.rstrip() + chr(10) * 3 + (t[j_ + 1:] if j_ >= 0 else '')
else:
	ut.text = t.rstrip() + chr(10) * 3 + UTIL4
U = "op('util').module."
P = 'parent().par.'

# ---------------------------------------------------------------------------
# 4. Operadores: estado de la animación y del Reroll, textura por edificio, ejecutores
# ---------------------------------------------------------------------------
setexpr(comp.op('time_rate'), 'const0value', '1.0')         # el reloj en segundos corre siempre (lo leen solo si hace falta)
tsp = comp.op('time_speed')
setpar(tsp, 'max', 100000.0)                                # t0 de las animaciones: que no se envuelva en una sesión
ao = make(constantCHOP, 'anim_on', 1525, -675)
setpar(ao, 'const0name', 'on')
rn = make(constantCHOP, 'reroll_n', 1000, -800)
setpar(rn, 'const0name', 'n')
rp = make(constantCHOP, 'reroll_p', 1175, -800)
setpar(rp, 'const0name', 'p')
_r = comp.op('util').module._RR.get(comp.path)
if not (_r and _r.get('phase')):                           # sin Reroll en curso: la ciudad entera
	rp.par.const0value = 1.0
bcb = make(textDAT, 'bld_script', -775, 150)
bcb.par.language = 'python'
bcb.text = '''# bld_tex: animación de plantas por edificio (la calcula util)
def onSetupParameters(scriptOp):
	return


def onPulse(par):
	return


def onCook(scriptOp):
	op('util').module.cook_bld(scriptOp)
	return
'''
bt = make(scriptTOP, 'bld_tex', -600, 150)
setpar(bt, 'callbacks', bcb.name)
setpar(bt, 'format', 'rgba32float')
setpar(bt, 'filtertype', 'nearest')
for d in list(bt.docked):
	if d is not bcb:
		d.destroy()

fx = make(executeDAT, 'frame_exec', 1175, 400)
setpar(fx, 'framestart', True)
fx.text = '''def onStart():
	return

def onCreate():
	return

def onExit():
	return

def onFrameStart(frame):
	op('util').module.tick(parent())
	return

def onFrameEnd(frame):
	return

def onPlayStateChange(state):
	return

def onDeviceChange():
	return

def onProjectPreSave():
	return

def onProjectPostSave():
	return
'''
me_ = make(parameterexecuteDAT, 'motion_exec', 1350, 400)
setpar(me_, 'op', '..')
setpar(me_, 'pars', 'Resetheights Rerollnow')
setpar(me_, 'onpulse', True)
setpar(me_, 'valuechange', False)
me_.text = '''def onPulse(par):
	u = op('util').module
	if par.name == 'Resetheights':
		u.reset_heights(parent())
	elif par.name == 'Rerollnow':
		u.reroll_start(parent())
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

# ---------------------------------------------------------------------------
# 5. Shaders: VolBox con Grow / Height / Build-up / Reroll / Band Heights (los dos vertex) y escala de planta
# ---------------------------------------------------------------------------
END = '// ---- fin VolBox (fase 4) ----'
COMMON4 = '''uniform sampler2D sVol;
uniform sampler2D sBld;
uniform vec4 uCity;     // x = primer volumen, y = Floor Height, z = bordillo (Curb, 0 sin calles), w = nº a dibujar
uniform vec4 uAnim;     // x = tiempo (s; 0 sin animaciones en curso), y = Overshoot, z = modo (0 slide, 1 step, 2 pop), w = Height
uniform vec4 uBuild;    // x = Build-up, y = Softness, z = Order, w = media ciudad (m)
uniform vec4 uBuild2;   // x = Reroll (0..1), y = Reroll Stagger, z = Band Heights, w = reparto (0 por X, 1 al azar)
uniform vec4 uBands;    // niveles Low, Mid, High, Full
uniform vec4 uMaxF;     // x = Max Floors del plano (orden Low First)
const int TEXW = 1024;
float gScale = 1.0;     // escala de altura del último VolBox (la planta mide Floor Height × gScale)
float gSid = 0.0;       // id estable del edificio (manzana virtual × 1024 + nº): azar de fachadas, ventanas, Build-up
bool gHide = false;     // objeto de azotea encogido del todo: no se dibuja (ni su punto de arista)
uint CHash(uint x)
{
	x ^= x >> 16; x *= 0x7feb352du;
	x ^= x >> 15; x *= 0x846ca68bu;
	x ^= x >> 16; return x;
}
float CRand(float id, float salt) { return float(CHash(uint(id + 1.0) * 2654435761u ^ uint(salt) * 40503u) & 0xFFFFFFu) / 16777216.0; }
float CEase(float p, float s) { float q = p - 1.0; return 1.0 + (s + 1.0) * q * q * q + s * q * q; }
// plantas que suma o resta Grow ahora (de, a, t0, duración en bld_tex)
float GrowDelta(float bid)
{
	if (bid < 0.0) return 0.0;
	int ib = int(bid + 0.5);
	vec4 an = texelFetch(sBld, ivec2(ib % TEXW, ib / TEXW), 0);
	float p = an.w <= 0.0 ? 1.0 : clamp((uAnim.x - an.z) / an.w, 0.0, 1.0);
	if (uAnim.z > 0.5 && uAnim.z < 1.5)
	{
		float dd = an.y - an.x;
		return an.x + sign(dd) * floor(abs(dd) * p + 1e-4);
	}
	return mix(an.x, an.y, CEase(p, uAnim.y));
}
// escala de altura del edificio: Height × Build-up × Reroll × Band Heights
float BScale(float bid, vec2 bc, float blk, float f1)
{
	float hc = max(uBuild.w, 1.0);
	int ord = int(uBuild.z + 0.5);
	float r = ord == 1 ? clamp(length(bc) / hc, 0.0, 1.0) : ord == 2 ? clamp(bc.x / hc * 0.5 + 0.5, 0.0, 1.0)
		: ord == 3 ? clamp(f1 / max(uMaxF.x, 1.0), 0.0, 1.0) : ord == 4 ? CRand(blk, 7.0) : CRand(bid, 5.0);
	float E = max(uBuild.y, 0.002);
	float aB = clamp((uBuild.x * (1.0 + E) - r) / E, 0.0, 1.0);
	aB = aB * aB * (3.0 - 2.0 * aB);
	float St = uBuild2.y;
	float aR = clamp(uBuild2.x * (1.0 + St) - CRand(bid, 6.0) * St, 0.0, 1.0);
	aR = aR * aR * (3.0 - 2.0 * aR);
	float lv = 1.0;
	if (uBuild2.z > 0.0)
	{
		float u = uBuild2.w > 0.5 ? CRand(bid, 8.0) : clamp(bc.x / hc * 0.5 + 0.5, 0.0, 1.0);
		float k = u * 2.0;
		float l = k < 1.0 ? mix(uBands.x, uBands.y, k) : mix(uBands.y, uBands.z, k - 1.0);
		lv = mix(1.0, l * 1.5, uBuild2.z);
	}
	return max(uAnim.w, 0.0) * aB * aR * lv;
}
// volumen i: caja lo..hi en el mundo; info = (planta inicial, planta final, tipo 0 edificio / 1 losa / 2 azotea, base y)
void VolBox(int i, out vec3 lo, out vec3 hi, out vec4 info, out float bid)
{
	ivec2 t = ivec2(i % TEXW, (i / TEXW) * 5);
	vec4 a = texelFetch(sVol, t, 0);
	vec4 b = texelFetch(sVol, t + ivec2(0, 1), 0);
	vec4 e = texelFetch(sVol, t + ivec2(0, 2), 0);
	gSid = texelFetch(sVol, t + ivec2(0, 3), 0).x;
	gHide = false;
	float kind = b.z;
	bid = b.w;
	float f0 = b.x, f1 = b.y;
	float S = 1.0;
	bool slab = kind > 0.5 && kind < 1.5;
	if (!slab)
	{
		float d = e.x > 0.5 ? GrowDelta(bid) : 0.0;      // crecen los volúmenes de arriba y lo que hay en su azotea
		if (kind > 1.5)
			f0 += d;
		else
			f1 = max(f1 + d, f0 + 0.05);
		S = BScale(gSid, e.zw, e.y, b.y);
	}
	gScale = max(S, 1e-4);
	float base = slab ? 0.0 : uCity.z;
	float fh = uCity.y * S;
	float y0, y1;
	if (kind > 1.5)                         // objeto de azotea: f0 = planta de la azotea, b.y = altura (m)
	{
		y0 = base + f0 * fh;
		y1 = y0 + b.y * S;
	}
	else if (slab)
	{
		y0 = 0.0;
		y1 = uCity.z;
	}
	else
	{
		y0 = base + f0 * fh;
		y1 = base + f1 * fh;
	}
	lo = vec3(a.x, y0, a.y);
	hi = vec3(a.x + a.z, max(y1, y0 + 0.001), a.y + a.w);
	if (kind > 1.5)                         // los objetos de azotea se encogen con el edificio (Build-up 0 = plano limpio)
	{
		vec3 c = (lo + hi) * 0.5;
		float k = clamp(S / 0.25, 0.0, 1.0);
		gHide = k <= 0.001;
		lo.xz = mix(c.xz, lo.xz, k);
		hi.xz = mix(c.xz, hi.xz, k);
	}
	info = vec4(f0, f1, kind, base);
}
''' + END + '\n'

def swap_common(dat):
	s = dat.text
	a = s.index('uniform sampler2D sVol;')
	if END in s:
		b = s.index(END) + len(END) + 1
	elif '// ---- fin VolBox (fase 5) ----' in s:                 # sobre build5: vuelve al de build4 (re-ejecutar build5)
		b = s.index('// ---- fin VolBox (fase 5) ----') + len('// ---- fin VolBox (fase 5) ----') + 1
	else:
		k = s.index('	bid = b.w;\n}\n', a)
		b = k + len('	bid = b.w;\n}\n')
	dat.text = s[:a] + COMMON4 + s[b:]

swap_common(comp.op('fill_mat_vertex'))
swap_common(comp.op('edges_mat_vertex'))

def rep(dat, a, b, done):
	s = dat.text
	if done in s:
		return
	assert s.count(a) == 1, 'build4: no encuentro en %s: %r' % (dat.name, a[:60])
	dat.text = s.replace(a, b)

fv = comp.op('fill_mat_vertex')
rep(fv, 'flat out float vBid;\n', 'flat out float vBid;\nflat out float vScale;\n', 'flat out float vScale;')
rep(fv, '	vBid = bid;\n', '	vBid = gSid;                                         // id estable (azar de fachadas y ventanas)\n	vScale = gScale;\n', 'vScale = gScale;')
rep(fv, '	if (TDInstanceID() >= int(uCity.w + 0.5))\n', '	if (TDInstanceID() >= int(uCity.w + 0.5) || gHide)\n', '|| gHide)')
ev4 = comp.op('edges_mat_vertex')
rep(ev4, '	VolBox(i, lo, hi, info, bid);\n', '	VolBox(i, lo, hi, info, bid);\n	if (gHide)\n	{\n		gl_Position = vec4(2.0, 2.0, 2.0, 1.0);\n		vData = vec2(0.0);\n		return;\n	}\n', 'if (gHide)')
fpx = comp.op('fill_mat_pixel')
rep(fpx, 'flat in float vBid;\n', 'flat in float vBid;\nflat in float vScale;\n', 'flat in float vScale;')
rep(fpx, '	float fH = max(uCity.y, 1e-4);\n', '	float fH = max(uCity.y * vScale, 1e-4);              // la planta escala con Height / Build-up\n',
	'uCity.y * vScale')

# ---------------------------------------------------------------------------
# 6. Uniforms y samplers (por nombre: se añaden o se actualizan)
# ---------------------------------------------------------------------------
def set_uniforms(g, items):
	names = [getattr(g.par, 'vec%dname' % i).eval() for i in range(g.seq.vec.numBlocks)]
	for uname, exprs in items:
		if uname in names:
			i = names.index(uname)
		else:
			i = g.seq.vec.numBlocks
			g.seq.vec.numBlocks = i + 1
			names.append(uname)
			setpar(g, 'vec%dname' % i, uname)
		for cn in 'xyzw':
			pv = getattr(g.par, 'vec%dvalue%s' % (i, cn))
			pv.mode = ParMode.CONSTANT
			pv.val = 0
		for cn, e in zip('xyzw', exprs):
			if e is not None:
				setexpr(g, 'vec%dvalue%s' % (i, cn), e)

def set_sampler(m, sname, top):
	names = [getattr(m.par, 'sampler%dname' % i).eval() for i in range(m.seq.sampler.numBlocks)]
	if sname in names:
		i = names.index(sname)
	else:
		i = m.seq.sampler.numBlocks
		m.seq.sampler.numBlocks = i + 1
	setpar(m, 'sampler%dname' % i, sname)
	setpar(m, 'sampler%dtop' % i, top)

UNI = [
	('uAnim', (U + 'anim_t(parent())', '%sOvershoot.eval() * 2.5' % P, U + 'anim_mode(parent())', P + 'Height')),
	('uBuild', (P + 'Buildup', P + 'Buildsoft', "%r.index(%sBuildorder.eval())" % (BORDERS, P), U + 'city_half(parent())')),
	('uBuild2', (U + 'reroll_amount(parent())', P + 'Rerollstagger', P + 'Bandheights',
		"['x', 'random'].index(%sBandlayout.eval())" % P)),
	('uBands', tuple(U + 'bands(parent(), %d)' % k for k in range(4))),
	('uMaxF', (U + 'maxf(parent())',)),
]
for mname in ('fill_mat', 'edges_mat'):
	m = comp.op(mname)
	set_sampler(m, 'sBld', 'bld_tex')
	set_uniforms(m, UNI)
set_uniforms(comp.op('fill_mat'), [('uNight2', ("['window', 'floor', 'building'].index(%sLitgroup.eval())" % P,
	P + 'Litjitter', U + 'change_pos(parent())', U + 'lit_stagger(parent())'))])
setexpr(comp.op('beat_lib'), 'const0value', "op('libclock').module.held(parent(), %sclock_on(parent()))" % U)

# datos de la cámara y del plano en un Script CHOP: un solo cook (plano y cámara leídos una vez) y solo cuando
# cambian (no en cada cook del material: con una animación en curso el material se evalúa cada frame; con una
# expresión por canal, ~40 consultas al plano costaban 12 ms en cada paso de Drift)
ccb = make(textDAT, 'cdata_script', 100, 300)
ccb.par.language = 'python'
ccb.text = """# cdata: cámara y plano (los calcula util.cdata_build)
def onSetupParameters(scriptOp):
	return


def onPulse(par):
	return


def onCook(scriptOp):
	op('util').module.cook_cdata(scriptOp)
	return
"""
cd = make(scriptCHOP, 'cdata', 275, 300)
setpar(cd, 'callbacks', ccb.name)
for d_ in list(cd.docked):
	if d_ is not ccb:
		d_.destroy()
cd.cook(force=True)
D = "op('cdata')['%s']"
# cámara aparte (Orbit / Swing la recalculan cada frame sin rehacer cdata)
kcb = make(textDAT, 'camdata_script', 100, 450)
kcb.par.language = 'python'
kcb.text = ccb.text.replace('cdata: cámara y plano (los calcula util.cdata_build)', 'camdata: la cámara (la calcula util.cook_camdata)').replace('cook_cdata', 'cook_camdata')
kd = make(scriptCHOP, 'camdata', 275, 450)
setpar(kd, 'callbacks', kcb.name)
for d_ in list(kd.docked):
	if d_ is not kcb:
		d_.destroy()
orr = make(constantCHOP, 'orbit_rate', 1000, -1175)
setpar(orr, 'const0name', 'deg')
setexpr(orr, 'const0value', U + 'orbit_rate(parent())')
osp = make(speedCHOP, 'orbit_speed', 1175, -1175)
osp.inputConnectors[0].disconnect()
osp.inputConnectors[0].connect(orr)
setpar(osp, 'limittype', 'loop')
setpar(osp, 'min', 0.0)
setpar(osp, 'max', 360.0)
nob = make(nullCHOP, 'null_orbit', 1350, -1175)
nob.inputConnectors[0].disconnect()
nob.inputConnectors[0].connect(osp)
setpar(nob, 'cooktype', 'always')
kd.cook(force=True)
K = "op('camdata')['%s']"
cam = comp.op('cam1')
for k, a in enumerate('xyz'):
	setexpr(cam, 't' + a, K % ('pos' + a))
setexpr(cam, 'rx', K % 'rx')
setexpr(cam, 'ry', K % 'ry')
setexpr(cam, 'orthowidth', K % 'ow')
setexpr(cam, 'near', K % 'near')
setexpr(cam, 'far', K % 'far')
setexpr(cam, 'projection', "'perspective' if %s > 0.5 else 'ortho'" % (K % 'persp'))
for g in ('fill_geo', 'edges_geo'):
	setexpr(comp.op(g), 'numinstances', ('max(1, %s)' if g == 'fill_geo' else 'max(1, 12 * %s)') % ("int(%s)" % (D % 'count')))
CITY4 = (D % 'first', P + 'Floorheight', "%sCurb.eval() if %sStreets.eval() else 0.0" % (P, P), D % 'count')
for mname in ('fill_mat', 'edges_mat'):
	set_uniforms(comp.op(mname), [('uCity', CITY4),
		('uBuild', (P + 'Buildup', P + 'Buildsoft', "%r.index(%sBuildorder.eval())" % (BORDERS, P), D % 'half')),
		('uMaxF', (D % 'maxf',))])
set_uniforms(comp.op('fill_mat'), [('uCamFwd', tuple(K % ('fwd' + a) for a in 'xyz')),
	('uNight4', (P + 'Coolmix', P + 'Brightvar', D % 'half', D % 'maxf'))])
set_uniforms(comp.op('edges_mat'), [('uEdge', (P + 'Linewidth', K % 'bias'))])

# ---------------------------------------------------------------------------
# 7. Audio + Modulate comunes (audiomod.install): solo destinos que no rehacen el plano (#514)
# ---------------------------------------------------------------------------
amod = comp.op('audiomod').module
MOD_T = [('height', 'Motion · Height', 'Height'), ('buildup', 'Motion · Build-up', 'Buildup'),
		 ('bandheights', 'Motion · Band Heights', 'Bandheights'), ('buildsoft', 'Motion · Build-up Softness', 'Buildsoft'),
		 ('growchance', 'Motion · Grow Chance', 'Growchance'),
		 ('coverage', 'Night · Coverage', 'Coverage'), ('litfade', 'Night · Coverage Softness', 'Litfade'),
		 ('glow', 'Night · Glow', 'Glow'), ('brightvar', 'Night · Brightness Variation', 'Brightvar'),
		 ('coolmix', 'Night · Cool Mix', 'Coolmix'), ('flicker', 'Night · Flicker Chance', 'Flicker'),
		 ('zoom', 'Camera · Zoom', 'Zoom'), ('panx', 'Camera · Pan X', 'Panx'), ('pany', 'Camera · Pan Y', 'Pany'),
		 ('azimuth', 'Camera · Azimuth', 'Azimuth'), ('elevation', 'Camera · Elevation', 'Elevation'),
		 ('orbitspeed', 'Camera · Orbit Speed', 'Orbitspeed'), ('orbitswing', 'Camera · Orbit Swing', 'Orbitswing'),
		 ('linewidth', 'Look · Line Width', 'Linewidth'), ('floorlinewidth', 'Look · Floor Line Width', 'Floorlinewidth'),
		 ('lightazimuth', 'Look · Light Azimuth', 'Lightazimuth'), ('winsize', 'Facades · Window Size', 'Winsize'),
		 ('palshade', 'Colors · Palette Shade', 'Palshade')]
MOD_T = [x for x in MOD_T if getattr(comp.par, x[2], None) is not None]
MOD_DEF = ['height', 'buildup', 'coverage', 'bandheights', 'glow', 'zoom']
NOP = [x.name for x in comp.customPages if x.name not in ('Audio', 'Modulate')]   # solo los destinos elegidos
amod.install(comp, {'auto_targets': True, 'input': 'in2', 'targets': MOD_T, 'defaults': MOD_DEF, 'pos': (-1300, -1300),
					'no_pages': NOP})
comp.op('bld_tex').cook(force=True)
print('build4: hecho')
