# ledOUT — build2: patrones A–D, tempo (reloj común) y audio (fase 2)
# Ejecutar DENTRO del COMP después de build1 (y otra vez si se re-ejecuta build1: build1 reescribe el util).
# Idempotente; conserva los valores de los pars de sus páginas.
#
#   Pattern A–D: Type (Solid, Gradient, Chase, Wave, Pulse, Strobe, Sparkle, Scanner, Meter, Noise), 2–4 colores,
#     Softness, Size, Repeat, Direction, Span (Each Strip / Across Strips), Drive (Free / Beat / Audio Hit),
#     Audio → (Brightness / Speed / Size) con su Audio Band (1.1), Randomize.
#   Tempo: Sync Timeline (reloj común libclock) / Manual BPM, Resync.
#   Audio (1.1, audio común: Text DAT audiomod = builds/_shared/audiomod_module.py, bloque AUDIOMOD): in1 (nivel de
#   audioCTRL o audio en bruto de setupCTRL) o un audioCTRL sin cable; 4 bandas, Gate, Smooth, Hit Band. Golpes y
#   niveles de audiomod (red am_*); Modulate (6 slots) para Size / Softness / Speed / Hit Length de cada patrón.
#   libclock (módulo común de la librería, bloque LIBCLOCK insertado con tools/splice_module.py)
#   util: el texto desde la marca "# ==== fase 2" se sustituye (pattern_rows, on_pulse y tick redefinidos)
#
# Los patrones se calculan en numpy dentro de pack (una vez por frame): son pocos datos y tienen que volver a
# la CPU para el DMX de todas formas.

comp = me.parent()
VERSION = '0.2.0'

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
	o.viewer = True
	return o

def connect(dst, idx, src):
	ic = dst.inputConnectors[idx]
	if ic.connections and ic.connections[0].owner != src:
		ic.disconnect()
	if not ic.connections:
		ic.connect(src)

def num(pg, kind, name, label, default, lo, hi, clamp=(False, False), cmin=None, cmax=None):
	p = (pg.appendFloat if kind == 'f' else pg.appendInt)(name, label=label)[0]
	p.normMin, p.normMax = lo, hi
	p.clampMin, p.clampMax = clamp
	if clamp[0]:
		p.min = lo if cmin is None else cmin
	if clamp[1]:
		p.max = hi if cmax is None else cmax
	p.default = p.val = default
	return p

def menu(pg, name, label, names, labels, default):
	p = pg.appendMenu(name, label=label)[0]
	p.menuNames, p.menuLabels = names, labels
	p.default = p.val = default
	return p

def toggle(pg, name, label, default=False):
	p = pg.appendToggle(name, label=label)[0]
	p.default = p.val = default
	return p

def text(pg, name, label, default='', ro=False):
	p = pg.appendStr(name, label=label)[0]
	p.default = p.val = default
	p.readOnly = ro
	return p

def color(pg, name, label, default):
	t = pg.appendRGB(name, label=label)
	for p, v in zip(t, default):
		p.default = p.val = v
	return t

# ---------------------------------------------------------------------------
# 1. Parámetros
# ---------------------------------------------------------------------------
PAGES = ('Pattern A', 'Pattern B', 'Pattern C', 'Pattern D', 'Tempo')   # Audio: la común de audiomod (no se rehace)
_ab = getattr(comp.par, 'Audioband', None)       # 1.0 → 1.1: la banda del nivel pasa a cada patrón
AB = 'low' if (_ab is not None and _ab.eval() == 'kick') else 'full'
saved = {}
for pg in comp.customPages:
	if pg.name in PAGES:
		for p in pg.pars:
			if p.readOnly or p.style in ('Pulse', 'Momentary', 'Header'):
				continue
			saved[p.name] = p.val
for pg in list(comp.customPages):
	if pg.name in PAGES:
		pg.destroy()

TYPES = (['solid', 'gradient', 'chase', 'wave', 'pulse', 'strobe', 'sparkle', 'scanner', 'meter', 'noise'],
		 ['Solid', 'Gradient', 'Chase', 'Wave', 'Pulse', 'Strobe', 'Sparkle', 'Scanner', 'Meter (audio)', 'Noise'])
EVERY = (['0.25', '0.5', '1', '2', '4', '8', '16'], ['1/4', '1/2', '1', '2', '4', '8', '16'])
DEF = {
	'A': dict(type='gradient', colors='2', c=((0.0, 0.35, 1.0), (1.0, 0.0, 0.6), (1.0, 1.0, 1.0), (0.0, 1.0, 0.5)),
			  blend=1.0, size=0.3, count=1, every='4'),
	'B': dict(type='chase', colors='2', c=((1.0, 0.25, 0.0), (0.0, 0.8, 1.0), (1.0, 1.0, 1.0), (1.0, 0.0, 0.4)),
			  blend=0.6, size=0.35, count=3, every='1'),
	'C': dict(type='pulse', colors='2', c=((1.0, 1.0, 1.0), (1.0, 0.0, 0.3), (0.0, 0.4, 1.0), (1.0, 0.6, 0.0)),
			  blend=0.5, size=0.6, count=1, every='1'),
	'D': dict(type='sparkle', colors='3', c=((1.0, 0.6, 0.0), (0.3, 0.0, 1.0), (1.0, 1.0, 1.0), (0.0, 1.0, 0.6)),
			  blend=0.5, size=0.15, count=1, every='1'),
}
for L in 'ABCD':
	d = DEF[L]
	pg = comp.appendCustomPage('Pattern ' + L)
	menu(pg, L + 'type', 'Type', TYPES[0], TYPES[1], d['type'])
	menu(pg, L + 'colors', 'Colors', ['2', '3', '4'], ['2', '3', '4'], d['colors'])
	for i in range(4):
		t = color(pg, L + 'color%d' % (i + 1), 'Color %d' % (i + 1), d['c'][i])
		if i >= 2:
			for p in t:
				p.enableExpr = "int(me.par.%scolors.eval()) >= %d" % (L, i + 1)
	num(pg, 'f', L + 'blend', 'Softness', d['blend'], 0, 1, (True, True))
	num(pg, 'f', L + 'size', 'Size', d['size'], 0, 1, (True, True))
	num(pg, 'i', L + 'count', 'Repeat', d['count'], 1, 16, (True, False), cmin=1)
	menu(pg, L + 'direction', 'Direction', ['forward', 'reverse', 'centerout', 'centerin'],
		 ['Forward', 'Reverse', 'Center Out', 'Center In'], 'forward')
	menu(pg, L + 'span', 'Span', ['each', 'across'], ['Each Strip', 'Across Strips'], 'each')
	menu(pg, L + 'drive', 'Drive', ['free', 'beat', 'hit'], ['Free (Speed)', 'Beat (Every)', 'Audio Hit'], 'beat')
	p = num(pg, 'f', L + 'speed', 'Speed (cycles/s)', 0.5, 0, 4, (True, True), cmin=0, cmax=12)
	p.enableExpr = "me.par.%sdrive == 'free'" % L
	p = menu(pg, L + 'every', 'Every (beats)', EVERY[0], EVERY[1], d['every'])
	p.enableExpr = "me.par.%sdrive == 'beat'" % L
	p = num(pg, 'f', L + 'hitlen', 'Hit Length (s)', 0.4, 0.05, 2, (True, False), cmin=0.02)
	p.enableExpr = "me.par.%sdrive == 'hit'" % L
	menu(pg, L + 'audio', 'Audio', ['off', 'brightness', 'speed', 'size'],
		 ['Off', 'Level -> Brightness', 'Level -> Speed', 'Level -> Size'], 'off')
	p = menu(pg, L + 'audioband', 'Audio Band', ['low', 'mid', 'high', 'full'], ['Low', 'Mid', 'High', 'Full'], AB)
	p.enableExpr = "me.par.%saudio != 'off'" % L
	p = num(pg, 'f', L + 'audioamt', 'Audio Amount', 1.0, 0, 1, (True, True))
	p.enableExpr = "me.par.%saudio != 'off'" % L
	pg.appendPulse(L + 'random', label='Randomize')

pg = comp.appendCustomPage('Tempo')
menu(pg, 'Sync', 'Sync', ['timeline', 'manual'], ['Timeline (common clock)', 'Manual BPM'], 'timeline')
p = num(pg, 'f', 'Bpm', 'BPM', 120.0, 60, 200, (True, True), cmin=20, cmax=300)
p.enableExpr = "me.par.Sync == 'manual'"
pg.appendPulse('Resync', label='Resync')
text(pg, 'Tempo', 'Tempo', '', ro=True)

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
amd = make(textDAT, 'audiomod', 750, 400)
amd.par.language = 'python'
amd.text = AUDIOMOD
amd.viewer = False
amod = amd.module
amod._page(comp, 'Audio')                        # la página común (audiomod.install, al final)

for name, val in saved.items():
	p = getattr(comp.par, name, None)
	if p is None:
		continue
	try:
		if p.style == 'Menu' and str(val) not in p.menuNames:
			print('restore: %s=%r ya no es válido, queda %r' % (name, val, p.val))
			continue
		p.val = val
	except Exception as e:
		print('restore: AVISO', name, e)

try:
	comp.sortCustomPages(*[n for n in ('Network', 'Strips', 'Output', 'Override', 'Pattern A', 'Pattern B', 'Pattern C',
						 'Pattern D', 'Tempo', 'Audio', 'Modulate', 'About') if n in [x.name for x in comp.customPages]])
except Exception as e:
	print('build2: AVISO, orden de páginas:', e)
comp.par.Version.readOnly = False
comp.par.Version = VERSION
comp.par.Version.readOnly = True
print('build2: parámetros OK')

# ---------------------------------------------------------------------------
# 2. Reloj común (fuente: builds/_shared/libclock_module.py, insertado con tools/splice_module.py)
# ---------------------------------------------------------------------------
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

lc = make(textDAT, 'libclock', 600, 400)
lc.text = LIBCLOCK
setpar(lc, 'language', 'python')

# ---------------------------------------------------------------------------
# 3. Audio: in1 → nivel (como terrain3D / particleGEN); los golpes y el suavizado, en Python por frame
# ---------------------------------------------------------------------------
i1 = make(inCHOP, 'in1', -900, -900)
i1.par.label = 'audio'
OLD_AUDIO = ['audio_select', 'audio_mono', 'audio_lowpass', 'audio_band', 'audio_rms', 'audio_gain', 'null_audio']
# (install va al final: después de escribir el util, para que sus lecturas pasen por val)

# ---------------------------------------------------------------------------
# 4. Lógica: se sustituye el util desde la marca de la fase 2
# ---------------------------------------------------------------------------
MARK = '# ==== fase 2'
PHASE2 = '''# ==== fase 2: patrones A-D, tempo y audio ====
import math
import random

TWO_PI = 2.0 * math.pi
RTYPES = (('gradient', 3), ('chase', 3), ('pulse', 2), ('sparkle', 2), ('wave', 2), ('scanner', 2),
		  ('noise', 2), ('solid', 1), ('strobe', 1))


def clock(comp):
	return comp.op('libclock').module


# ---- audio (1.1: audio común, audiomod) ----
def val(comp, name):
	"""El par o su Modulate: audiomod reescribe las lecturas de los destinos a val()."""
	d = comp.op('audiomod')
	return d.module.val(comp, name) if d is not None else getattr(comp.par, name).eval()


def am(comp):
	d = comp.op('audiomod')
	return d.module if d is not None else None


def audio_update(comp, s, dt, t):
	"""Una vez por tick (fuera del cook): niveles por banda (Gate y Smooth de audiomod) y golpes (su contador)."""
	a = am(comp)
	live = a is not None and a.hits_live(comp)
	s['amode'] = 'on' if live else ''
	s['lvls'] = {b: (float(a.band(comp, b)) if live else 0.0) for b in ('low', 'mid', 'high', 'full')}
	s['lvl'] = s['lvls']['full']
	n = a.hit_count(comp) if live else s.get('hits', 0)
	if 'hits' not in s:
		s['hits'], s['hit_t'] = n, -1e9
	elif n != s['hits']:
		s['hits'], s['hit_t'] = n, t


def am_moving(comp):
	"""Patrones con algún par en un slot de Modulate activo (su caché se rehace cada tick)."""
	a = am(comp)
	if a is None or getattr(comp.par, 'M1src', None) is None:
		return ()
	k2p = a._keys(comp)[1]
	out = set()
	for i in range(1, a.SLOTS + 1):
		if comp.par['M%dsrc' % i].eval() != 'off' and a._acts(comp, i):
			pn = k2p.get(comp.par['M%dtarget' % i].eval())
			if pn and pn[0] in 'ABCD':
				out.add(pn[0].lower())
	return out


# ---- tempo ----
def beats_now(comp, s, dt):
	if P(comp, 'Sync') == 'timeline':
		lib = clock(comp)
		return lib.beats(), lib.tempo()
	bpm = float(P(comp, 'Bpm'))
	s['mb'] = s.get('mb', 0.0) + dt * bpm / 60.0
	return s['mb'], bpm


def resync(comp):
	if P(comp, 'Sync') == 'timeline':
		clock(comp).resync()
	else:
		st(comp)['mb'] = 0.0


# ---- colores y ruido ----
def pal(v, cols, soft):
	# paleta cíclica: v en unidades de color (1 = el siguiente); Softness = parte del tramo que funde al siguiente
	n = len(cols)
	i0 = np.floor(v)
	f = v - i0
	i0 = i0.astype(np.int64)
	if soft > 0:
		w = np.clip((f - (1.0 - soft)) / soft, 0.0, 1.0)
		w = w * w * (3.0 - 2.0 * w)
	else:
		w = np.zeros_like(f)
	a = cols[i0 % n]
	b = cols[(i0 + 1) % n]
	return a + (b - a) * w[:, None]


def ramp(u, cols, soft):
	# del color 1 al último (no cíclico): u 0..1
	n = len(cols)
	v = np.clip(u, 0.0, 1.0) * (n - 1)
	i0 = np.minimum(np.floor(v), n - 2).astype(np.int64)
	f = v - i0
	if soft < 1:
		w = np.clip((f - 0.5 * (1.0 - soft)) / max(soft, 1e-4), 0.0, 1.0)
	else:
		w = f
	w = w * w * (3.0 - 2.0 * w)
	a = cols[i0]
	b = cols[i0 + 1]
	return a + (b - a) * w[:, None]


def hash01(a, b):
	h = (np.asarray(a).astype(np.int64).astype(np.uint64) * np.uint64(2654435761)
		 + np.asarray(b).astype(np.int64).astype(np.uint64) * np.uint64(40503) + np.uint64(12345)) & np.uint64(0xFFFFFFFF)
	h = h ^ (h >> np.uint64(15))
	h = (h * np.uint64(2246822519)) & np.uint64(0xFFFFFFFF)
	h = h ^ (h >> np.uint64(13))
	h = (h * np.uint64(3266489917)) & np.uint64(0xFFFFFFFF)
	h = h ^ (h >> np.uint64(16))
	return h.astype(np.float64) / 4294967296.0


def noise1d(z, seed):
	i = np.floor(z)
	f = z - i
	a = hash01(i, seed)
	b = hash01(i + 1, seed)
	u = f * f * (3.0 - 2.0 * f)
	return a + (b - a) * u


def frac(v):
	return v - np.floor(v)


# ---- patrones ----
def pat_params(comp, L):
	U = L.upper()
	g = lambda n: getattr(comp.par, U + n).eval()
	nc = int(g('colors'))
	cols = np.array([[float(getattr(comp.par, U + 'color%d%s' % (i + 1, c)).eval()) for c in 'rgb']
					 for i in range(nc)], dtype=np.float64)
	return {'type': g('type'), 'cols': cols, 'soft': float(g('blend')), 'size': float(g('size')),
			'count': max(int(g('count')), 1), 'dir': g('direction'), 'span': g('span'), 'drive': g('drive'),
			'speed': float(g('speed')), 'every': float(g('every')), 'hitlen': float(g('hitlen')),
			'audio': g('audio'), 'amt': float(g('audioamt')), 'seed': 'abcd'.index(L) * 101 + 7,
			'aband': g('audioband') if hasattr(comp.par, U + 'audioband') else 'full'}


def phase(comp, s, L, pp, dt, t, bps):
	# sin audio (Audio Off o in1 vacío) Audio Hit sigue al beat y Level -> X no actúa: nunca se queda parado ni a oscuras
	has_audio = bool(s.get('amode'))
	lv = s.get('lvls', {}).get(pp['aband'], 0.0) if has_audio else 0.0
	mult = 1.0 + 3.0 * pp['amt'] * lv if (pp['audio'] == 'speed' and has_audio) else 1.0
	acc = s.setdefault('acc', {})
	drive = pp['drive'] if (pp['drive'] != 'hit' or has_audio) else 'beat'
	if drive == 'free':
		acc[L + 'f'] = acc.get(L + 'f', 0.0) + dt * pp['speed'] * mult
		return acc[L + 'f']
	if drive == 'beat':
		ev = max(pp['every'], 1e-3)
		if mult != 1.0:
			acc[L + 'x'] = acc.get(L + 'x', 0.0) + dt * bps / ev * (mult - 1.0)
		return s['beats'] / ev + acc.get(L + 'x', 0.0)
	# Audio Hit: un ciclo por golpe; dentro del ciclo avanza en Hit Length segundos
	if s.get('hits', 0) <= 0:
		return 0.999
	return s['hits'] + min((t - s['hit_t']) / max(pp['hitlen'], 0.02), 0.999)


def shade(comp, s, L, pp, x, idx, p, total, newcyc=False):
	# todo por píxel (arrays de la misma longitud; escalares también valen): x = posición 0..1 en su línea,
	# idx = nº de píxel (para el azar), p = fase en ciclos (con el Offset de su tira), total = píxeles de su línea,
	# newcyc = su ciclo ha cambiado desde el frame anterior (el destello del Strobe se ve al menos un frame)
	# → (n, 3) en luz 0..1. Un solo cálculo por patrón para todas sus tiras.
	n = len(x)
	p = np.broadcast_to(np.asarray(p, dtype=np.float64), (n,))
	newcyc = np.broadcast_to(np.asarray(newcyc, dtype=bool), (n,))
	cols, soft, size, c = pp['cols'], pp['soft'], pp['size'], pp['count']
	nc = len(cols)
	has_audio = bool(s.get('amode'))
	lv = s.get('lvls', {}).get(pp['aband'], 0.0) if has_audio else 0.0
	if pp['audio'] == 'size' and has_audio:
		size = size * ((1.0 - pp['amt']) + pp['amt'] * lv)
	d = pp['dir']
	if d == 'reverse':
		x = 1.0 - x
	elif d == 'centerout':
		x = np.abs(2.0 * x - 1.0)
	elif d == 'centerin':
		x = 1.0 - np.abs(2.0 * x - 1.0)
	ones = np.ones(n)
	cyc = np.floor(p)
	typ = pp['type']
	px = 1.0 / np.maximum(np.asarray(total, dtype=np.float64), 1.0)
	if typ == 'solid':
		col = pal(p, cols, soft)
		inten = ones
	elif typ == 'gradient':
		col = pal((x * c - p) * nc, cols, soft)
		inten = ones
	elif typ == 'chase':
		q = x * c - p
		seg = np.floor(q)
		f = q - seg
		sz = max(size, 1e-4)
		lit = f < sz
		if soft > 0:
			inten = np.where(lit, np.clip(f / (soft * sz), 0.0, 1.0), 0.0)
		else:
			inten = lit.astype(np.float64)
		col = pal(seg, cols, 0.0)
	elif typ == 'wave':
		w = 0.5 + 0.5 * np.sin(TWO_PI * (x * c - p))
		col = ramp(w, cols, soft)
		inten = 1.0 - size * (1.0 - w)
	elif typ == 'pulse':
		f = p - cyc
		inten = np.clip(1.0 - f / max(size, 0.02), 0.0, 1.0) ** (1.0 + 3.0 * (1.0 - soft))
		col = pal(cyc, cols, 0.0)
	elif typ == 'strobe':
		f = p - cyc
		inten = ((f < max(size * 0.5, 0.01)) | newcyc).astype(np.float64)
		col = pal(cyc, cols, 0.0)
	elif typ == 'sparkle':
		z = p + hash01(idx, pp['seed'])
		k = np.floor(z)
		f = z - k
		lit = hash01(idx * 3 + 1, k) < size
		inten = np.where(lit, (1.0 - f) ** (1.0 + 3.0 * (1.0 - soft)), 0.0)
		col = pal(np.floor(hash01(idx * 7 + 5, k) * nc), cols, 0.0)
	elif typ == 'scanner':
		xx = frac(x * c)
		f = p - cyc
		pos = 1.0 - np.abs(2.0 * f - 1.0)
		hw = np.maximum(size * 0.5, px * c)
		e = np.clip(1.0 - np.abs(xx - pos) / hw, 0.0, 1.0)
		inten = e ** (1.0 + 3.0 * (1.0 - soft))
		col = pal(cyc, cols, 0.0)
	elif typ == 'meter':
		fill = lv if s.get('amode') else 0.5 + 0.5 * np.sin(TWO_PI * p)
		edge = np.maximum(soft * 0.15, px)
		inten = np.clip((fill - x) / edge + 0.5, 0.0, 1.0)
		col = ramp(x, cols, soft)
	else:  # noise
		u = noise1d(x * c * 4.0 + p, pp['seed'])
		col = ramp(u, cols, soft)
		inten = 1.0 - size * (1.0 - noise1d(x * c * 6.0 - p * 1.3 + 31.7, pp['seed'] + 7))
	if pp['audio'] == 'brightness' and has_audio:
		inten = inten * ((1.0 - pp['amt']) + pp['amt'] * lv)
	return (col * np.asarray(inten)[:, None]).astype(np.float32)


def pre_pack(comp):
	# desde el tick, antes de calcular: reloj común, audio y caché de pars. Así pack no lee absTime ni CHOPs que
	# cambian cada frame y solo se recalcula cuando el tick lo pide (a Rate Hz)
	s = st(comp)
	t = now()
	dt = min(max(t - s.get('pt', t), 0.0), 0.25)
	s['pt'] = t
	s['pdt'] = dt
	audio_update(comp, s, dt, t)
	s['beats'], s['bpm'] = beats_now(comp, s, dt)
	pc = s.setdefault('pcache', {})            # pars de cada patrón: se vacía al cambiar uno (on_par) y cada 30 frames
	if absTime.frame - s.get('pc_f', -999) >= 30:
		pc.clear()
		s['pc_f'] = absTime.frame
	for L in am_moving(comp):                   # Modulate: los patrones con un slot activo, cada tick
		pc.pop(L, None)


def pattern_rows(comp, strips, t):
	s = st(comp)
	if 'pdt' not in s:
		pre_pack(comp)
	dt = s['pdt']
	bpm = s['bpm']
	out = [None] * len(strips)
	prev = s.setdefault('pprev', {})
	pc = s.setdefault('pcache', {})
	for L in 'abcd':
		members = [i for i, sp in enumerate(strips) if sp['pattern'] == L and sp['npix'] > 0 and sp['enable']]
		if not members:
			continue
		pp = pc.get(L)
		if pp is None:
			pp = pc[L] = pat_params(comp, L)
		p = phase(comp, s, L, pp, dt, t, bpm / 60.0)
		p0 = prev.get(L)
		prev[L] = p
		across = pp['span'] == 'across'
		line = sum(strips[i]['npix'] for i in members)
		xs, ids, ps, ts, ns, sizes = [], [], [], [], [], []
		cum = 0
		for i in members:
			n = strips[i]['npix']
			off = strips[i]['offset']
			j = np.arange(n)
			if across:
				xs.append((cum + j + 0.5) / line)
				ids.append(cum + j)
				ts.append(np.full(n, float(line)))
			else:
				xs.append((j + 0.5) / n)
				ids.append(j + 7919 * strips[i]['k'])
				ts.append(np.full(n, float(n)))
			ps.append(np.full(n, p + off))
			ns.append(np.full(n, p0 is not None and math.floor(p + off) != math.floor(p0 + off)))
			sizes.append(n)
			cum += n
		res = shade(comp, s, L, pp, np.concatenate(xs), np.concatenate(ids), np.concatenate(ps),
					np.concatenate(ts), np.concatenate(ns))
		for i, part in zip(members, np.split(res, np.cumsum(sizes)[:-1])):
			out[i] = part
	for i, sp in enumerate(strips):
		if out[i] is None:
			out[i] = np.zeros((max(sp['npix'], 0), 3), dtype=np.float32)
	return out


def randomize(comp, L):
	# sortea la forma (tipo, repeticiones, tamaño, dirección, suavidad); no toca colores, Drive, tempo ni audio
	U = L.upper()
	r = random.Random()
	names, weights = zip(*RTYPES)
	getattr(comp.par, U + 'type').val = r.choices(names, weights)[0]
	getattr(comp.par, U + 'count').val = r.choice((1, 1, 2, 3, 4))
	getattr(comp.par, U + 'size').val = round(r.uniform(0.15, 0.6), 2)
	getattr(comp.par, U + 'direction').val = r.choices(('forward', 'reverse', 'centerout', 'centerin'), (3, 1, 2, 1))[0]
	getattr(comp.par, U + 'blend').val = round(r.uniform(0.0, 1.0), 2)


_on_par_b1 = on_par


def on_par(comp, par):
	if par.name[:1] in 'ABCD':
		st(comp).setdefault('pcache', {}).pop(par.name[0].lower(), None)
	_on_par_b1(comp, par)


_on_pulse_b1 = on_pulse


def on_pulse(comp, par):
	n = par.name
	if n == 'Resync':
		resync(comp)
	elif len(n) == 7 and n[0] in 'ABCD' and n.endswith('random'):
		randomize(comp, n[0].lower())
	else:
		_on_pulse_b1(comp, par)


_tick_b1 = tick


def tick(comp):
	_tick_b1(comp)
	s = st(comp)
	b = s.get('beats', 0.0)
	_ro(comp.par.Tempo, '%.1f BPM ' % s.get('bpm', 0.0) + chr(183) + ' bar %d beat %d' % (int(b // 4) + 1, int(b % 4) + 1))
'''

util = comp.op('util')
txt = util.text
k = txt.find(MARK)
if k >= 0:
	txt = txt[:k]
util.text = txt.rstrip() + '\n\n\n' + PHASE2
util.module.init(comp)
# audio común: página Audio + Modulate y red am_* (después del util: sus lecturas de los destinos pasan por val)
MOD_T = []
for L in 'ABCD':
	MOD_T += [(L.lower() + 'size', 'Pattern %s · Size' % L, L + 'size'), (L.lower() + 'blend', 'Pattern %s · Softness' % L, L + 'blend'),
			  (L.lower() + 'speed', 'Pattern %s · Speed' % L, L + 'speed'), (L.lower() + 'hitlen', 'Pattern %s · Hit Length' % L, L + 'hitlen')]
MOD_DEF = ['asize', 'aspeed', 'bsize', 'bspeed', 'csize', 'dsize']
amod.install(comp, {'auto_targets': True, 'input': 'in1', 'targets': MOD_T, 'defaults': MOD_DEF, 'pos': (-900, -900),
					'legacy_ops': OLD_AUDIO,
					'no_pages': [x.name for x in comp.customPages if x.name not in ('Audio', 'Modulate')],
					'no_pars': ['Audiolevel']})
for n in ('Audiolevel',):
	q = getattr(comp.par, n, None)
	if q is not None:
		q.destroy()
comp.op('parexec').cook(force=True)
print('build2: OK (v%s)' % VERSION)
