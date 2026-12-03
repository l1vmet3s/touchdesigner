# shape3D — build2: animación a tempo y audio (fase 2)
# Ejecutar DENTRO del COMP después de build1 (build1 → build2). Idempotente; conserva el panel.
#
#   - Motion: Rotate Target (objeto o cámara en órbita) con velocidad por eje en grados por beat; Spin
#     Step (gira un ángulo cada N beats con easing, o en el golpe de audio).
#   - Deform (en la función de vértice común: relleno, aristas, puntos y profundidad a la vez):
#     Noise Displace (ruido 3D de valor, hacia fuera: radial, o desde el centro del tubo en el toro) y
#     Twist (giro sobre Y según la altura).
#   - Tempo: reloj común (libclock) / Manual / Free; Pulse cada N beats o en el golpe → Size (+),
#     Zoom (acerca la cámara), Displace (+), Twist (+ grados).
#   - 1.2: Audio y Modulate comunes (Text DAT audiomod = builds/_shared/audiomod_module.py, bloque AUDIOMOD): bandas
#     desde in2 o un audioCTRL y 6 slots de Modulate; los Level → X y los 4 bloques de Modulate de la 1.1 pasan a
#     slots (Level → Zoom → Camera Distance). Golpe → Pulse / Spin.
#   - La luz pasa a estar fija en el mundo: con el objeto girando, la luz recorre la figura; con la
#     cámara en órbita, la iluminación queda pegada a la figura.
#   - Las expresiones solo leen los beats o el audio si la opción que los usa está activa.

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
		o.destroy()
		o = None
	if o is None:
		o = comp.create(optype, name)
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

# ---------------------------------------------------------------------------
# 1. Parámetros
# ---------------------------------------------------------------------------
PAGES = ('Motion', 'Deform', 'Tempo')     # Audio / Modulate: audiomod (no se destruyen)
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

def pmenu(page, name, label, names, labels, default):
	p = page.appendMenu(name, label=label)[0]
	p.menuNames, p.menuLabels = names, labels
	p.default = p.val = default
	return p

def toggle(page, name, label, default):
	p = page.appendToggle(name, label=label)[0]
	p.default = p.val = default
	return p

FREE = (False, False)
EVERY = (['off', '0.25', '0.5', '1', '2', '4', '8', '16', '32'], ['Off', '1/4', '1/2', '1', '2', '4', '8', '16', '32'])
pg = comp.appendCustomPage('Motion')
pmenu(pg, 'Rottarget', 'Rotate Target', ['object', 'camera'], ['Object', 'Camera (orbit)'], 'object')
num(pg, 'Rotspeedx', 'Speed X (deg/beat)', 0.0, -90.0, 90.0, FREE)
num(pg, 'Rotspeedy', 'Speed Y (deg/beat)', 15.0, -90.0, 90.0, FREE)
num(pg, 'Rotspeedz', 'Speed Z (deg/beat)', 0.0, -90.0, 90.0, FREE)
pmenu(pg, 'Spinevery', 'Spin Step Every (beats)', EVERY[0], EVERY[1], 'off')
toggle(pg, 'Spinonhit', 'Spin Step on Audio Hit', False)
pmenu(pg, 'Spinaxis', 'Spin Axis', ['x', 'y', 'z'], ['X', 'Y', 'Z'], 'y')
num(pg, 'Spinangle', 'Spin Angle (deg)', 90.0, -360.0, 360.0, FREE)
num(pg, 'Spinease', 'Spin Ease (of interval)', 0.3, 0.01, 1.0, (True, True))
for n in ('Spinaxis', 'Spinangle', 'Spinease'):
	comp.par[n].enableExpr = "me.par.Spinevery != 'off' or me.par.Spinonhit"
# v1.1: Surface Lines (página Lines de build1) en movimiento: las líneas corren a lo largo del eje y el Warp cambia
# v1.1: Move = la figura por la pantalla (Position en fracción del cuadro: ±1 = el centro en el borde)
pmenu(pg, 'Movemode', 'Move', ['off', 'circle', 'eight', 'wander', 'jump'], ['Off', 'Circle', 'Figure 8', 'Wander', 'Random Jump'], 'off')
num(pg, 'Moveposx', 'Position X', 0.0, -1.0, 1.0, FREE)
num(pg, 'Moveposy', 'Position Y', 0.0, -1.0, 1.0, FREE)
pmenu(pg, 'Moveevery', 'Move Every (beats)', EVERY[0], EVERY[1], '4')
toggle(pg, 'Moveonhit', 'Jump on Audio Hit', False)
num(pg, 'Movesize', 'Move Size', 0.5, 0.0, 1.0)
pmenu(pg, 'Moveaxes', 'Jump Axes', ['xy', 'x', 'y'], ['X + Y', 'X only (Y = Position)', 'Y only (X = Position)'], 'xy')
for c_ in 'xy':
	num(pg, 'Move%smin' % c_, 'Area %s Min' % c_.upper(), -0.6, -1.0, 1.0, FREE)
	num(pg, 'Move%smax' % c_, 'Area %s Max' % c_.upper(), 0.6, -1.0, 1.0, FREE)
num(pg, 'Moveglide', 'Jump Glide (of interval)', 0.0, 0.0, 1.0, (True, True))
num(pg, 'Moverot', 'Jump Rotate (± deg)', 0.0, 0.0, 180.0, (True, True))
pg.appendInt('Moveseed', label='Jump Seed')[0].default = 1
comp.par.Moveseed.val = 1
MJUMP = "me.par.Movemode == 'jump'"
for n in ('Moveaxes', 'Movexmin', 'Movexmax', 'Moveymin', 'Moveymax', 'Moveglide', 'Moverot', 'Moveseed', 'Moveonhit'):
	comp.par[n].enableExpr = MJUMP
comp.par.Moveevery.enableExpr = "me.par.Movemode != 'off'"
comp.par.Movesize.enableExpr = "me.par.Movemode in ('circle', 'eight', 'wander')"
num(pg, 'Patternflow', 'Surface Lines Flow (lines/beat)', 0.0, -4.0, 4.0, FREE)
num(pg, 'Patternwarpspeed', 'Surface Lines Warp Speed (per beat)', 0.0, 0.0, 2.0)
for n in ('Patternflow', 'Patternwarpspeed'):
	comp.par[n].enableExpr = "me.par.Pattern in ('contours', 'meridians', 'grid')"
# v1.1: el Gradient corre a lo largo de su eje (en repeticiones por beat)
num(pg, 'Gradflow', 'Gradient Flow (per beat)', 0.0, -2.0, 2.0, FREE)
comp.par.Gradflow.enableExpr = "me.par.Fill == 'gradient'"

pg = comp.appendCustomPage('Deform')
num(pg, 'Noiseamount', 'Noise Displace', 0.0, 0.0, 1.0)
num(pg, 'Noisescale', 'Noise Scale', 1.5, 0.1, 8.0)
num(pg, 'Noisespeed', 'Noise Speed (per beat)', 0.25, 0.0, 2.0)
num(pg, 'Twist', 'Twist (deg)', 0.0, -360.0, 360.0, FREE)
for n in ('Noisescale', 'Noisespeed'):
	comp.par[n].enableExpr = "me.par.Noiseamount > 0 or me.par.Pulsedisplace > 0 or me.op('audiomod').module.modded(me, 'Noiseamount')"

pg = comp.appendCustomPage('Tempo')
pmenu(pg, 'Sync', 'Tempo Sync', ['timeline', 'manual', 'free'], ['Timeline Tempo', 'Manual BPM', 'Free (1 beat = 1 s)'], 'timeline')
num(pg, 'Bpm', 'Manual BPM', 124.0, 40.0, 200.0)
pg.appendPulse('Resync', label='Resync (beat = now)')
pmenu(pg, 'Pulseevery', 'Pulse Every (beats)', EVERY[0], EVERY[1], 'off')
toggle(pg, 'Pulseonhit', 'Pulse on Audio Hit', False)
num(pg, 'Pulsedecay', 'Pulse Decay (of interval)', 0.4, 0.05, 1.0, (True, True))
num(pg, 'Pulsesize', 'Pulse → Size (+)', 0.2, 0.0, 2.0)
num(pg, 'Pulsezoom', 'Pulse → Zoom (+)', 0.0, 0.0, 0.8)
num(pg, 'Pulsedisplace', 'Pulse → Displace (+)', 0.0, 0.0, 1.0)
num(pg, 'Pulsetwist', 'Pulse → Twist (+ deg)', 0.0, -360.0, 360.0, FREE)
num(pg, 'Pulseheight', 'Pulse → Height (+)', 0.0, -4.0, 4.0, FREE)
num(pg, 'Pulseradius', 'Pulse → Torus Radius (+)', 0.0, -1.0, 1.0, FREE)
num(pg, 'Pulsethick', 'Pulse → Torus Thickness (+)', 0.0, -0.5, 0.5, FREE)
num(pg, 'Pulsepoint', 'Pulse → Point Size (+ px)', 0.0, -20.0, 20.0, FREE)
num(pg, 'Pulsecover', 'Pulse → Point Coverage (+)', 0.0, -1.0, 1.0, FREE)
num(pg, 'Pulsewarp', 'Pulse → Surface Warp (+)', 0.0, 0.0, 1.0)
num(pg, 'Pulsepatwidth', 'Pulse → Surface Width (+ px)', 0.0, -4.0, 8.0, FREE)
# Swing: oscilación suave a tempo (seno, un ciclo cada N beats) para que las dimensiones respiren
pmenu(pg, 'Swingevery', 'Swing Every (beats)', EVERY[0], EVERY[1], 'off')
num(pg, 'Swingheight', 'Swing → Height (±)', 0.0, 0.0, 4.0)
num(pg, 'Swingradius', 'Swing → Torus Radius (±)', 0.0, 0.0, 1.0)
num(pg, 'Swingthick', 'Swing → Torus Thickness (±)', 0.0, 0.0, 0.5)
num(pg, 'Swingpoint', 'Swing → Point Size (± px)', 0.0, 0.0, 20.0)
num(pg, 'Swingcover', 'Swing → Point Coverage (±)', 0.0, 0.0, 1.0)
comp.par.Bpm.enableExpr = "me.par.Sync == 'manual'"
for n in ('Pulsedecay', 'Pulsesize', 'Pulsezoom', 'Pulsedisplace', 'Pulsetwist', 'Pulseheight', 'Pulseradius', 'Pulsethick', 'Pulsepoint', 'Pulsecover', 'Pulsewarp', 'Pulsepatwidth'):
	comp.par[n].enableExpr = "me.par.Pulseevery != 'off' or me.par.Pulseonhit"
for n in ('Swingheight', 'Swingradius', 'Swingthick', 'Swingpoint', 'Swingcover'):
	comp.par[n].enableExpr = "me.par.Swingevery != 'off'"

# Audio y Modulate comunes (1.2): el módulo audiomod en su Text DAT; install (al final) crea / actualiza las páginas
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
amd = make(textDAT, 'audiomod', -775, 2200)
amd.par.language = 'python'
amd.text = AUDIOMOD
am = amd.module
MOD_T = [('size', 'Size', 'Size'), ('height', 'Height', 'Height'), ('torusradius', 'Torus Radius', 'Torusradius'), ('torusthick', 'Torus Thickness', 'Torusthick'), ('camdist', 'Camera Distance', 'Camdist'), ('noiseamount', 'Noise Displace', 'Noiseamount'), ('twist', 'Twist', 'Twist'), ('pointsize', 'Point Size', 'Pointsize'), ('pointcover', 'Point Coverage', 'Pointcover'), ('patternwarp', 'Surface Warp', 'Patternwarp'), ('patternwidth', 'Surface Width', 'Patternwidth')]
MOD_DEF = ['size', 'height', 'torusradius', 'torusthick', 'pointsize', 'pointcover']
restore(saved)
# 1.1 → 1.2: los 4 bloques de Modulate y Level → Zoom se leen aquí y se quitan; install los pasa a slots (al final)
legacy_slots = []
for k, key in (('Msz', 'size'), ('Mht', 'height'), ('Mtr', 'torusradius'), ('Mtt', 'torusthick')):
	q = getattr(comp.par, k + 'src', None)
	if q is None:
		continue
	legacy_slots.append({'key': key, 'src': q.eval(), 'min': comp.par[k + 'min'].eval(), 'max': comp.par[k + 'max'].eval(),
						 'every': comp.par[k + 'every'].eval()})
	for suf in ('src', 'min', 'max', 'every'):
		comp.par[k + suf].destroy()
q = getattr(comp.par, 'Tozoom', None)
if q is not None:                         # zoom = 1 − k × nivel sobre la distancia: Camera Distance de D a D × (1 − k)
	if q.mode == ParMode.CONSTANT and q.eval():
		d = comp.par.Camdist.eval()
		legacy_slots.append({'key': 'camdist', 'src': 'level', 'min': d, 'max': d * max(0.1, 1.0 - q.eval())})
	q.destroy()
q = getattr(comp.par, 'Tocover', None)
if q is not None:                         # Coverage + k × nivel, recortado a 1: con Coverage 1 (fijo del export para que cargue
	if q.mode == ParMode.CONSTANT and q.eval():          # con puntos sin audio) el slot va de 0 a k, como se usaba
		b, k = comp.par.Pointcover.eval(), q.eval()
		lo = 0.0 if b + k > 1.0 else b
		legacy_slots.append({'key': 'pointcover', 'src': 'level', 'min': lo, 'max': min(1.0, lo + k)})
	q.destroy()
legacy_pars = {}
if legacy_slots:
	legacy_pars = {'Moddecay': comp.par.Pulsedecay.eval(), 'Modtrigger': 'hit' if comp.par.Pulseonhit.eval() else 'beat'}
# con la condición de forma de build1 (install añade la de Modulate)
comp.par.Size.enableExpr = ''
comp.par.Height.enableExpr = "me.par.Shape in ('prism', 'prism4', 'cylinder', 'pyramid')"
comp.par.Torusradius.enableExpr = "me.par.Shape == 'torus'"
comp.par.Torusthick.enableExpr = "me.par.Shape == 'torus'"
try:
	comp.sortCustomPages(*[n for n in ('Shape', 'Fill', 'Lines', 'Points', 'Camera', 'Motion', 'Deform', 'Tempo', 'Audio', 'Modulate', 'Output', 'About') if n in [x.name for x in comp.customPages]])
except Exception as e:
	print('build2: AVISO, no pude ordenar páginas:', e)
print('build2: parámetros OK')

# ---------------------------------------------------------------------------
# 2. util: tempo, Pulse, audio y animación (se añade al util de build1)
# ---------------------------------------------------------------------------
P = 'parent().par.'
MARK = '# ---- build2: tempo, audio y animación ----'
ANIM = MARK + '''
import math


def tempo(comp):
	p = comp.par
	mode = p.Sync.eval()
	if mode == 'manual':
		return max(p.Bpm.eval(), 1.0)
	if mode == 'free':
		return 60.0
	t = op('/local/time')
	try:
		return float(t.par.tempo.eval())
	except Exception:
		return 120.0


def rate(comp):
	return tempo(comp) / 60.0


def beats(comp):
	n = comp.op('null_beats')
	return float(n[0].eval()) if n is not None and n.numChans else 0.0


def resync(comp):
	lc = comp.op('libclock')
	if comp.par.Sync.eval() == 'timeline' and lc is not None:
		lc.module.resync()
	else:
		comp.op('beat_speed').par.resetpulse.pulse()


def env(ph, decay):
	# golpe: 1 en el beat y baja a 0 en `decay` (fracción del intervalo), cuadrático
	if ph < 0.0:
		return 0.0
	d = max(0.0, 1.0 - ph / max(decay, 1e-3))
	return d * d


def am(comp):
	return comp.op('audiomod').module


def val(comp, name):
	"""El par tal cual, o su Modulate (lo resuelve audiomod)."""
	return am(comp).val(comp, name)


def hits(comp):
	return am(comp).hit_count(comp) if comp.par.Audio.eval() else 0


def since_hit(comp):
	# beats (al tempo actual) desde el último golpe de audio
	return am(comp).hit_age(comp) * rate(comp)


def pulse(comp):
	p = comp.par
	e = 0.0
	ev = p.Pulseevery.eval()
	if ev != 'off':
		e = env((beats(comp) / float(ev)) % 1.0, p.Pulsedecay.eval())
	if p.Pulseonhit.eval() and p.Audio.eval() and hits(comp) > 0:
		iv = float(ev) if ev != 'off' else 1.0
		e = max(e, env(since_hit(comp) / iv, p.Pulsedecay.eval()))
	return e


def boost(comp, pulse_par, level_par):
	"""Pulse → X × golpe (0 sin pulso). level_par: ya no se usa (Level → X pasó a Modulate en la 1.2)."""
	b = 0.0
	k = getattr(comp.par, pulse_par).eval()
	if k and (comp.par.Pulseevery.eval() != 'off' or comp.par.Pulseonhit.eval()):
		b += k * pulse(comp)
	return b


# ---- animación ----
def smooth(x):
	x = min(max(x, 0.0), 1.0)
	return x * x * (3.0 - 2.0 * x)


def rot_anim(comp, i):
	"""Grados que añade la animación en el eje i: velocidad × beats + Spin Step (con easing)."""
	p = comp.par
	a = 0.0
	sp = (p.Rotspeedx, p.Rotspeedy, p.Rotspeedz)[i].eval()
	if sp:
		a += beats(comp) * sp
	if ['x', 'y', 'z'].index(p.Spinaxis.eval()) == i:
		ang = p.Spinangle.eval()
		ease = p.Spinease.eval()
		ev = p.Spinevery.eval()
		if ev != 'off':
			x = beats(comp) / float(ev)
			k = math.floor(x)
			a += (k + smooth((x - k) / ease)) * ang
		if p.Spinonhit.eval() and p.Audio.eval():
			n = hits(comp)
			if n > 0:
				a += (n - 1 + smooth(since_hit(comp) / ease)) * ang
	return a % 360.0


def obj_rot(comp, i):
	p = comp.par
	base = (p.Rotx, p.Roty, p.Rotz)[i].eval()
	if p.Rottarget.eval() == 'object':
		base += rot_anim(comp, i)
	return math.radians(base + jump_rot(comp, i))


# ---- Move (v1.1): la figura por la pantalla; sin estado (el salto k sale de un hash de k, eje y Seed) ----
def _rnd(k, salt, seed):
	x = (int(k) * 2654435761 + salt * 2246822519 + int(seed) * 3266489917 + 374761393) & 0xffffffff
	x ^= x >> 16
	x = (x * 0x7feb352d) & 0xffffffff
	x ^= x >> 15
	x = (x * 0x846ca68b) & 0xffffffff
	x ^= x >> 16
	return x / 4294967296.0


def _move_clock(comp, cyclic):
	"""(nº de salto, fase 0..1): cada Move Every beats, o en cada golpe con Jump on Audio Hit (fase en
	Every beats al tempo actual). Los ciclos (Circle…) sin Every, uno cada 8 beats."""
	p = comp.par
	ev = p.Moveevery.eval()
	if not cyclic and p.Moveonhit.eval() and p.Audio.eval() and hits(comp) > 0:
		iv = float(ev) if ev != 'off' else 1.0
		return hits(comp), min(since_hit(comp) / iv, 1.0)
	if ev == 'off':
		if not cyclic:
			return 0, 1.0
		ev = '8'
	b = beats(comp) / float(ev)
	k = math.floor(b)
	return k, b - k


def _glide(comp, ph):
	g = comp.par.Moveglide.eval()
	return 1.0 if g <= 0.0 else smooth(ph / g)


def move_xy(comp):
	"""Centro de la figura en el cuadro (−1..1 por eje). Off = Position; Circle / 8 / Wander alrededor de
	Position; Random Jump: un punto al azar del Area en cada salto (en los ejes de Jump Axes) con Glide."""
	p = comp.par
	x, y = p.Moveposx.eval(), p.Moveposy.eval()
	mode = p.Movemode.eval()
	if mode == 'off':
		return x, y
	if mode == 'jump':
		k, ph = _move_clock(comp, False)
		t = _glide(comp, ph)
		ax = p.Moveaxes.eval()
		seed = p.Moveseed.eval()
		out = [x, y]
		for a, c in enumerate('xy'):
			if ax != 'xy' and ax != c:
				continue
			lo, hi = getattr(p, 'Move%smin' % c).eval(), getattr(p, 'Move%smax' % c).eval()
			v1 = lo + (hi - lo) * _rnd(k, 31 + a, seed)
			v0 = lo + (hi - lo) * _rnd(k - 1, 31 + a, seed)
			out[a] = v0 + (v1 - v0) * t
		return out[0], out[1]
	k, ph = _move_clock(comp, True)
	ph *= 2.0 * math.pi
	r = p.Movesize.eval()
	if mode == 'circle':
		return x + r * math.cos(ph), y + r * math.sin(ph)
	if mode == 'eight':
		return x + r * math.sin(ph), y + r * 0.5 * math.sin(2.0 * ph)
	return (x + r * 0.5 * (math.sin(ph + 1.3) + math.sin(ph * 2.0 + 4.1) * 0.6 + math.sin(ph * 3.0 + 0.7) * 0.4),
			y + r * 0.5 * (math.sin(ph + 2.9) * 0.8 + math.sin(ph * 2.0 + 0.4) * 0.7 + math.sin(ph * 4.0 + 5.2) * 0.3))


def jump_rot(comp, i):
	"""Giro al azar (± Jump Rotate) en cada salto, con el mismo Glide."""
	p = comp.par
	amt = p.Moverot.eval()
	if not amt or p.Movemode.eval() != 'jump':
		return 0.0
	k, ph = _move_clock(comp, False)
	seed = p.Moveseed.eval()
	v1 = (_rnd(k, 41 + i, seed) * 2.0 - 1.0) * amt
	v0 = (_rnd(k - 1, 41 + i, seed) * 2.0 - 1.0) * amt
	return v0 + (v1 - v0) * _glide(comp, ph)


def move_world(comp, i):
	"""Desplazamiento en el mundo para que el centro de la figura caiga en move_xy del cuadro: en el plano de la
	cámara (sigue a la órbita), a la distancia de la figura (perspectiva: semiancho = d · tan(FOV / 2), FOV
	horizontal; orto: Ortho Size / 2)."""
	x, y = move_xy(comp)
	if x == 0.0 and y == 0.0:
		return 0.0
	p = comp.par
	w, h = out_size(comp)
	if p.Projection.eval() == 'ortho':
		hw = p.Orthosize.eval() * zoom(comp) * 0.5
	else:
		hw = cam_dist(comp) * math.tan(math.radians(p.Fov.eval()) * 0.5)
	hh = hw * h / max(w, 1)
	# ejes de la cámara: Null de la órbita girado X → Y → Z (rord xyz) con cam_rot en grados
	ax, ay, az = (math.radians(cam_rot(comp, j)) for j in range(3))
	def rot(v):
		vx, vy, vz = v
		vy, vz = vy * math.cos(ax) - vz * math.sin(ax), vy * math.sin(ax) + vz * math.cos(ax)
		vx, vz = vx * math.cos(ay) + vz * math.sin(ay), -vx * math.sin(ay) + vz * math.cos(ay)
		vx, vy = vx * math.cos(az) - vy * math.sin(az), vx * math.sin(az) + vy * math.cos(az)
		return vx, vy, vz
	r, u = rot((1.0, 0.0, 0.0)), rot((0.0, 1.0, 0.0))
	return r[i] * x * hw + u[i] * y * hh


def cam_rot(comp, i):
	"""Giro del Null de la órbita: X = −elevación, Y = azimut, Z = 0, + animación con Rotate Target = Camera."""
	p = comp.par
	base = (-p.Camelev.eval(), p.Camazim.eval(), 0.0)[i]
	if p.Rottarget.eval() == 'camera':
		base += rot_anim(comp, i)
	return base


def size(comp):
	return max(0.0, val(comp, 'Size')) * (1.0 + boost(comp, 'Pulsesize', 'Tosize'))


def zoom(comp):
	"""Multiplicador de la distancia (u ortho) de la cámara: < 1 acerca."""
	return max(0.1, 1.0 - boost(comp, 'Pulsezoom', 'Tozoom'))


def cam_dist(comp):
	return val(comp, 'Camdist') * zoom(comp)


def displace(comp):
	return val(comp, 'Noiseamount') + boost(comp, 'Pulsedisplace', 'Todisplace')


def noise_time(comp):
	p = comp.par
	if not p.Noisespeed.eval() or displace(comp) <= 0.0:
		return 0.0
	return (beats(comp) * p.Noisespeed.eval()) % 1000.0


def twist(comp):
	return math.radians(val(comp, 'Twist') + boost(comp, 'Pulsetwist', 'Totwist'))


# ---- dimensiones animadas: Pulse / Level (+) y Swing (seno a tempo, ±) ----
def swing(comp, amount_par):
	"""Swing → X × sin(2π · beats / Every); 0 (sin leer los beats) si está apagado o la cantidad es 0."""
	p = comp.par
	k = getattr(p, amount_par).eval()
	ev = p.Swingevery.eval()
	if not k or ev == 'off':
		return 0.0
	return k * math.sin(2.0 * math.pi * beats(comp) / float(ev))


def dim(comp, base_par, pulse_par, level_par, swing_par, mod_key=None):
	base = val(comp, base_par)                  # el par o su Modulate (mod_key: de la 1.1, ya no se usa)
	return base + boost(comp, pulse_par, level_par) + swing(comp, swing_par)


def height_scale(comp):
	"""Escala Y de la geometría en reposo (alto ±1). v1.1: puede llegar casi a 0 (Modulate)."""
	return max(0.001, dim(comp, 'Height', 'Pulseheight', 'Toheight', 'Swingheight', 'Mht')) / 2.0


def torus_radius(comp):
	return max(0.001, dim(comp, 'Torusradius', 'Pulseradius', 'Toradius', 'Swingradius', 'Mtr'))


def torus_thick(comp):
	"""Grosor del tubo relativo al de reposo (0,35)."""
	return max(0.001, dim(comp, 'Torusthick', 'Pulsethick', 'Tothick', 'Swingthick', 'Mtt')) / 0.35


def point_size(comp):
	return max(0.5, dim(comp, 'Pointsize', 'Pulsepoint', 'Topoint', 'Swingpoint'))


def coverage(comp):
	return min(1.0, max(0.0, dim(comp, 'Pointcover', 'Pulsecover', 'Tocover', 'Swingcover')))


# ---- Surface Lines (v1.1): solo leen beats / audio si la opción está activa ----
def pat_on(comp):
	return comp.par.Pattern.eval() != 'off'


def pat_warp(comp):
	if not pat_on(comp):
		return 0.0
	return max(0.0, val(comp, 'Patternwarp') + boost(comp, 'Pulsewarp', 'Towarp'))


def pat_time(comp):
	sp = comp.par.Patternwarpspeed.eval()
	if not sp or pat_warp(comp) <= 0.0:
		return 0.0
	return (beats(comp) * sp) % 1000.0


def pat_flow(comp):
	"""Desplazamiento de las líneas (en líneas): envuelto a 1, una línea entera más es la misma imagen."""
	sp = comp.par.Patternflow.eval()
	if not sp or not pat_on(comp):
		return 0.0
	return (beats(comp) * sp) % 1.0


def grad_flow(comp):
	"""Desplazamiento del Gradient (en repeticiones): envuelto a 2 (con Mirror, una ida y vuelta)."""
	sp = comp.par.Gradflow.eval()
	if not sp or comp.par.Fill.eval() != 'gradient':
		return 0.0
	return (beats(comp) * sp) % 2.0


def pat_width(comp):
	if not pat_on(comp):
		return comp.par.Patternwidth.eval()
	return max(0.1, val(comp, 'Patternwidth') + boost(comp, 'Pulsepatwidth', 'Topatwidth'))
'''
ut = comp.op('util')
t = ut.text
if MARK in t:
	t = t[:t.index(MARK)].rstrip() + '\n\n\n'
ut.text = t + ANIM
U = "op('util').module."

# ---------------------------------------------------------------------------
# 3. Reloj (libclock / Speed CHOP) y audio (in2), como smearFX
# ---------------------------------------------------------------------------
# reloj común de la librería (Sync = Timeline): builds/_shared/libclock_module.py
LIBCLOCK = '''# libclock: reloj común de la librería para Sync = Timeline.
# Un solo contador de beats en op('/').storage['lib_clock'] = {'frame', 'beats'}: lo avanza el
# primer módulo que lo lee en cada frame (beats += frames / cookRate × tempo / 60) y todos los
# módulos en Timeline leen el mismo valor → sus golpes coinciden. Integra el tempo: no salta al
# cambiarlo (beats = absTime × tempo saltaba 16,8 beats con +0,1 BPM tras horas abiertas).
# Se inserta en cada módulo con tools/splice_module.py (bloque LIBCLOCK); fuente: este archivo.
import math

BAR = 16.0         # Resync global: la fase 0 cae en un múltiplo de 16 beats (sirve a cualquier Every)


def tempo():
	t = op('/local/time')
	try:
		return float(t.par.tempo.eval())
	except Exception:
		return 120.0


def beats():
	"""Beats del reloj común. Lee absTime.frame siempre: la expresión que lo use se recalcula cada frame."""
	f = absTime.frame
	root = op('/')
	st = root.fetch('lib_clock', None, search=False)
	bpm = tempo()
	if not isinstance(st, dict) or 'frame' not in st or 'beats' not in st:
		st = {'frame': f, 'beats': 0.0}  # desde 0: los CHOPs guardan float32 (a 23 000 beats, pasos de 0,002)
	elif st['frame'] != f:
		df = f - st['frame']
		if df < 0 or df > 600:                   # reinicio del proyecto o salto raro: un frame
			df = 1
		st['beats'] += df / max(project.cookRate, 1.0) * bpm / 60.0
		st['frame'] = f
	root.store('lib_clock', st)
	return st['beats']


def held(comp, running):
	"""Para un Constant CHOP 'beat_lib': el reloj común mientras el módulo corre; con la animación
	parada (Animate / Play off) se queda en el último valor (guardado en el storage del módulo)."""
	if running:
		b = beats()
		comp.store('lib_hold', b)
		return b
	return comp.fetch('lib_hold', 0.0, search=False)


def resync():
	"""Fase 0 AHORA para todos los módulos en Timeline (salta al siguiente múltiplo de BAR)."""
	b = beats()
	st = op('/').fetch('lib_clock', None, search=False)
	st['beats'] = (math.floor(b / BAR) + 1.0) * BAR
	op('/').store('lib_clock', st)
'''
lcd = make(textDAT, 'libclock', -600, 450)
lcd.par.language = 'python'
lcd.text = LIBCLOCK

# beats: Speed CHOP del tempo (Manual / Free) o el reloj común (Timeline)
br = make(constantCHOP, 'beat_rate', -775, 760)
setpar(br, 'const0name', 'rate')
setexpr(br, 'const0value', U + 'rate(parent())')
bs = make(speedCHOP, 'beat_speed', -600, 760)
bs.inputConnectors[0].connect(br)
bl = make(constantCHOP, 'beat_lib', -775, 860)
setpar(bl, 'const0name', 'rate')
setexpr(bl, 'const0value', "op('libclock').module.held(parent(), True)")
bw = make(switchCHOP, 'beat_src', -425, 760)
bw.inputConnectors[0].connect(bs)
bw.inputConnectors[1].connect(bl)
setexpr(bw, 'index', "1 if %sSync.eval() == 'timeline' else 0" % P)
nb = make(nullCHOP, 'null_beats', -250, 760)
nb.inputConnectors[0].connect(bw)

pe = make(parameterexecuteDAT, 'param_exec', -425, 450)
setpar(pe, 'op', '..')
setpar(pe, 'pars', 'Resync')
setpar(pe, 'onpulse', True)
pe.text = '''def onValueChange(par, prev):
	return

def onValuesChanged(changes):
	return

def onPulse(par):
	if par.name == 'Resync':
		op('util').module.resync(parent())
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

# audio: in2 → (Raw) select → mono → paso bajo → RMS → gain → null_audio; nivel con Gate → lag → null_level
i2 = make(inCHOP, 'in2', -775, 1000)
i2.par.label = 'audio'

# ---------------------------------------------------------------------------
# 4. Deform en la función de vértice común (relleno, aristas, puntos)
# ---------------------------------------------------------------------------
OLD_DEF = 'vec3 Deform(vec3 p) { return p; }\n'
NEW_DEF = '''uniform vec4 uDeform;   // x = Noise Displace (+ Pulse / Level), y = escala del ruido, z = tiempo, w = Twist (rad por unidad de alto)
uint DHash(uvec3 q)
{
	uint h = q.x * 73856093u ^ q.y * 19349663u ^ q.z * 83492791u;
	h ^= h >> 16; h *= 0x7feb352du;
	h ^= h >> 15; h *= 0x846ca68bu;
	h ^= h >> 16; return h;
}
float DCorner(ivec3 i) { return float(DHash(uvec3(i + 4096)) & 0xFFFFu) / 32767.5 - 1.0; }
// ruido de valor 3D suave en [−1, 1]
float VNoise(vec3 p)
{
	ivec3 i = ivec3(floor(p));
	vec3 f = fract(p);
	f = f * f * (3.0 - 2.0 * f);
	float x00 = mix(DCorner(i), DCorner(i + ivec3(1, 0, 0)), f.x);
	float x10 = mix(DCorner(i + ivec3(0, 1, 0)), DCorner(i + ivec3(1, 1, 0)), f.x);
	float x01 = mix(DCorner(i + ivec3(0, 0, 1)), DCorner(i + ivec3(1, 0, 1)), f.x);
	float x11 = mix(DCorner(i + ivec3(0, 1, 1)), DCorner(i + ivec3(1, 1, 1)), f.x);
	return mix(mix(x00, x10, f.y), mix(x01, x11, f.y), f.z);
}
// hacia fuera: desde el centro (o desde el centro del tubo en el toro)
vec3 DeformDir(vec3 p)
{
	if (int(uShape.x + 0.5) == 4)
	{
		float l = length(p.xz);
		vec3 d = l > 1e-6 ? vec3(p.x / l, 0.0, p.z / l) : vec3(1.0, 0.0, 0.0);
		p -= d * uShape.z;
	}
	float l = length(p);
	return l > 1e-6 ? p / l : vec3(0.0, 1.0, 0.0);
}
vec3 Deform(vec3 p)
{
	if (uDeform.w != 0.0)
	{
		float a = uDeform.w * p.y;                               // Twist: giro sobre Y según la altura
		float c = cos(a), s = sin(a);
		p.xz = mat2(c, s, -s, c) * p.xz;
	}
	if (uDeform.x != 0.0)
		p += DeformDir(p) * VNoise(p * uDeform.y + vec3(0.0, uDeform.z, uDeform.z * 0.7)) * uDeform.x;
	return p;
}
'''
for n in ('fill_mat_vertex', 'edges_mat_vertex', 'points_mat_vertex', 'pattern_mat_vertex'):
	d = comp.op(n)
	if d is None:
		print('build2: AVISO, falta', n, '(re-ejecutar build1)')
		continue
	s = d.text
	if OLD_DEF in s:
		s = s.replace(OLD_DEF, NEW_DEF)
	elif 'uniform vec4 uDeform;' not in s:
		print('build2: AVISO, no encuentro Deform en', n)
	d.text = s

# ---- luz fija en el mundo (antes, en el espacio de la cámara): se pasa a cámara en el vertex
# (TDCameraIndex() no existe en el shader de píxel)
fv = comp.op('fill_mat_vertex')
if 'vLightV' not in fv.text:
	fv.text = fv.text.replace('out vec3 vRest;\n',
		'out vec3 vRest;\nout vec3 vLightV;       // luz (fija en el mundo) en el espacio de la cámara\nuniform vec4 uLight;\n', 1)
	fv.text = fv.text.replace('\tvNrm = mat3(C) * NrmToWorld(TDNormal());\n',
		'\tvNrm = mat3(C) * NrmToWorld(TDNormal());\n\tvLightV = mat3(C) * uLight.xyz;\n', 1)
fp = comp.op('fill_mat_pixel')
if 'vLightV' not in fp.text:
	fp.text = fp.text.replace('in vec3 vRest;\n', 'in vec3 vRest;\nin vec3 vLightV;\n', 1)
	fp.text = fp.text.replace('float d = dot(N, normalize(uLight.xyz)) * 0.5 + 0.5;', 'float d = dot(N, normalize(vLightV)) * 0.5 + 0.5;   // luz fija en el mundo', 1)
	fp.text = fp.text.replace('uniform vec4 uLight;    // xyz = luz (espacio de la cámara)', 'uniform vec4 uLight;    // xyz = luz (mundo)', 1)

def setuni(top, uname, idx, expr):
	for i in range(top.seq.vec.numBlocks):
		if getattr(top.par, 'vec%dname' % i).eval() == uname:
			break
	else:
		i = top.seq.vec.numBlocks
		top.seq.vec.numBlocks = i + 1
		setpar(top, 'vec%dname' % i, uname)
		for cn in 'xyzw':
			pv = getattr(top.par, 'vec%dvalue%s' % (i, cn))
			pv.mode = ParMode.CONSTANT
			pv.val = 0
	setexpr(top, 'vec%dvalue%s' % (i, 'xyzw'[idx]), expr)

for m in ('fill_mat', 'pattern_mat'):                   # Surface Lines animadas
	mt = comp.op(m)
	setuni(mt, 'uPat', 3, U + 'pat_width(parent())')
	setuni(mt, 'uPat2', 0, U + 'pat_warp(parent())')
	setuni(mt, 'uPat2', 2, U + 'pat_time(parent())')
	setuni(mt, 'uPat2', 3, U + 'pat_flow(parent())')
for m in ('fill_mat', 'edges_mat', 'points_mat', 'pattern_mat'):
	mt = comp.op(m)
	for i in range(3):
		setuni(mt, 'uMove', i, U + 'move_world(parent(), %d)' % i)
	for i in range(3):
		setuni(mt, 'uXf', i, U + 'obj_rot(parent(), %d)' % i)
	setuni(mt, 'uXf', 3, U + 'size(parent())')
	setuni(mt, 'uDeform', 0, U + 'displace(parent())')
	setuni(mt, 'uDeform', 1, P + 'Noisescale')
	setuni(mt, 'uDeform', 2, U + 'noise_time(parent())')
	setuni(mt, 'uDeform', 3, U + 'twist(parent())')
	setuni(mt, 'uShape', 1, U + 'height_scale(parent())')
	setuni(mt, 'uShape', 2, U + 'torus_radius(parent())')
	setuni(mt, 'uShape', 3, U + 'torus_thick(parent())')
setuni(comp.op('points_mat'), 'uPt', 1, U + 'point_size(parent())')
setuni(comp.op('points_mat'), 'uCover', 0, U + 'coverage(parent())')
fm = comp.op('fill_mat')
setuni(fm, 'uGrad2', 2, U + 'grad_flow(parent())')
setuni(fm, 'uDepth', 0, U + 'cam_dist(parent())')
setuni(fm, 'uDepth', 1, '1.2 * %ssize(parent())' % U)
setuni(comp.op('edges_mat'), 'uEdge', 2, '0.012 * %ssize(parent())' % U)
setuni(comp.op('points_mat'), 'uPt', 2, '0.012 * %ssize(parent())' % U)
setuni(comp.op('points_mat'), 'uPt2', 3, '0.03 * %ssize(parent())' % U)

# ---------------------------------------------------------------------------
# 5. Cámara en órbita: Null en el origen que gira (padre de la cámara) y la cámara a Distance en Z
# ---------------------------------------------------------------------------
orb = make(nullCOMP, 'cam_orbit', 625, 150)
for i, a in enumerate('xyz'):
	setexpr(orb, 'r' + a, U + 'cam_rot(parent(), %d)' % i)
cam = comp.op('cam1')
orb.outputCOMPConnectors[0].connect(cam)                # parentesco 3D: la cámara cuelga del Null
setpar(cam, 'lookat', '')
for a in 'xy':
	pv = getattr(cam.par, 't' + a)
	pv.mode = ParMode.CONSTANT
	pv.val = 0.0
setexpr(cam, 'tz', U + 'cam_dist(parent())')
setexpr(cam, 'orthowidth', '%sOrthosize.eval() * %szoom(parent())' % (P, U))
setexpr(cam, 'near', 'max(0.05, %scam_dist(parent()) - 6 * %ssize(parent()))' % (U, U))
setexpr(cam, 'far', '%scam_dist(parent()) + 6 * %ssize(parent())' % (U, U))
if comp.op('cam_target') is not None:
	comp.op('cam_target').destroy()
# el bloque de reloj y audio (común con smearFX) va debajo de los materiales: sin solapes
for n in ('libclock', 'param_exec', 'beat_rate', 'beat_speed', 'beat_lib', 'beat_src', 'null_beats', 'in2',
		  'audio_select', 'audio_mono', 'audio_lowpass', 'audio_band', 'audio_rms', 'audio_gain', 'null_audio',
		  'audio_level', 'audio_lag', 'null_level', 'hit_sub', 'hit_logic', 'null_hit', 'exec_hit'):
	o = comp.op(n)
	if o is not None:
		o.nodeY += 700

# Audio + Modulate comunes (audiomod.install): páginas, red am_* (debajo de los materiales, junto a in2), conversión de
# la 1.1 y route
OLD_AUDIO = ['audio_select', 'audio_mono', 'audio_lowpass', 'audio_band', 'audio_rms', 'audio_gain', 'null_audio',
			 'audio_level', 'audio_lag', 'null_level', 'hit_sub', 'hit_logic', 'null_hit', 'exec_hit']
am.install(comp, {'auto_targets': True, 'input': 'in2', 'targets': MOD_T, 'defaults': MOD_DEF, 'pos': (-775, 1700), 'legacy_ops': OLD_AUDIO,
				  'legacy_level': [('Tosize', 'size', 'add'), ('Todisplace', 'noiseamount', 'add'), ('Totwist', 'twist', 'add'),
								   ('Toheight', 'height', 'add'), ('Toradius', 'torusradius', 'add'), ('Tothick', 'torusthick', 'add'),
								   ('Topoint', 'pointsize', 'add'), ('Towarp', 'patternwarp', 'add'),
								   ('Topatwidth', 'patternwidth', 'add')],
				  'legacy_slots': legacy_slots, 'legacy_pars': legacy_pars})
print('build2: hecho')
