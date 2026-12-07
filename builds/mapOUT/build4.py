# mapOUT — build4: Chase (fase B de la 1.1). Secuencias de slices que se encienden por pasos: a beat del reloj común,
# con el golpe del audio (in5 o un audioCTRL sin cable) o a mano, con ataque, ecos, caída y nivel de apagado.
# Ejecutar DENTRO del COMP después de build1 y build2 (re-ejecutar build1 obliga a re-ejecutar build2 y este). Idempotente.
#
#   página Sequences (lista Seq: Name, Pattern, Screens, Random Count, Custom Steps) + página Chase
#   util.chase_tick (cada frame, solo con Chase On) / on_hit_extra / pulsos → chase_fire: qué slices se encienden en el paso
#   chase (Script TOP, 1 × n, en orden de dibujo como look): (en la secuencia, beat en que se encendió, beat del último paso
#   encendido, -) → sChase de cada map_mat; chase_clock (beats del reloj común, quieto con Chase Off) → uChase.x
#   map_vertex: nivel = ataque × ecos × caída, mezclado con Off Level, multiplica la opacidad (las máscaras no)
#   in5 (audio) → red am_* de audiomod → audiomod.on_hit → util.on_hit_extra
#   Sin Chase (Off) los materiales no hacen nada distinto: la imagen es la de antes.

comp = me.parent()
VERSION = '1.1.0'
MAXSEQ = 8
NSC = 4
EVERY = ['0.0625', '0.125', '0.25', '0.5', '1', '2', '4', '8', '16']
EVERYL = ['1/16', '1/8', '1/4', '1/2', '1', '2', '4', '8', '16']


def setpar(o, name, val):
	p = getattr(o.par, name, None)
	if p is None:
		print('build4: AVISO, {} no tiene par {}'.format(o.path, name))
		return None
	try:
		p.val = val
		if p.mode != ParMode.CONSTANT:
			p.mode = ParMode.CONSTANT
		if p.style == 'Menu' and isinstance(val, str) and p.eval() != val:
			print('build4: AVISO, {}.{} no acepta {!r}'.format(o.path, name, val))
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


def page(name):
	return next((p for p in comp.customPages if p.name == name), None) or comp.appendCustomPage(name)


def par(pg, kind, name, label, default=None, section=False):
	p = getattr(comp.par, name, None)
	new = p is None
	if new:
		p = getattr(pg, 'append' + kind)(name, label=label)[0]
	p.label = label
	p.startSection = section
	if default is not None:
		p.default = default
		if new:
			p.val = default
	return p


def num(pg, kind, name, label, default, lo, hi, cmin=None, cmax=None, section=False):
	p = par(pg, kind, name, label, default, section)
	p.normMin, p.normMax = lo, hi
	p.clampMin, p.clampMax = cmin is not None, cmax is not None
	if cmin is not None:
		p.min = cmin
	if cmax is not None:
		p.max = cmax
	return p


def menu(pg, name, label, names, labels, default, section=False):
	p = par(pg, 'Menu', name, label, None, section)
	cur = p.eval()
	p.menuNames, p.menuLabels = names, labels
	p.default = default
	p.val = cur if cur in names else default
	return p


# ---------------------------------------------------------------------------
# 1. Parámetros: Sequences (la lista) y Chase (cómo avanza y cómo se ve)
# ---------------------------------------------------------------------------
pg = page('Sequences')
if getattr(comp.seq, 'Seq', None) is None:
	pg.appendSequence('Seq', label='Sequence')
	pg.appendStr('Name', label='Name')
	pg.appendMenu('Pattern', label='Pattern')
	pg.appendMenu('Scope', label='Screens')
	pg.appendInt('Count', label='Random Count')
	pg.appendStr('Steps', label='Custom Steps')
	comp.seq.Seq.blockSize = 5
	comp.par.Seq0name = 'Sequence 1'
	comp.par.Seq0count = 1

pg = page('Chase')
par(pg, 'Toggle', 'Chase', 'Chase', False)
menu(pg, 'Chaseseq', 'Sequence', ['0'], ['Sequence 1'], '0')
for k in range(MAXSEQ):
	par(pg, 'Pulse', 'Chasego%d' % (k + 1), 'Go %d' % (k + 1), section=k == 0)
for n, l in (('Chaseprev', 'Prev Sequence'), ('Chasenext', 'Next Sequence'), ('Chaserestart', 'Restart'), ('Chasestep', 'Step')):
	par(pg, 'Pulse', n, l, section=n == 'Chaseprev')
menu(pg, 'Chaseadvance', 'Advance', ['beat', 'hit', 'beathit', 'manual'],
	 ['Beat', 'Audio Hit', 'Beat + Audio Hit', 'Manual (Step)'], 'beat', True)
menu(pg, 'Chaseevery', 'Step (beats)', EVERY, EVERYL, '1')
num(pg, 'Int', 'Chasehitevery', 'Every N Hits', 1, 1, 8, 1, 64)
menu(pg, 'Chaseorder', 'Order', ['forward', 'reverse', 'pingpong', 'random'], ['Forward', 'Reverse', 'Ping-Pong', 'Random'], 'forward')
num(pg, 'Float', 'Chaselength', 'Lit Length (of a step)', 1.0, 0.05, 1.0, 0.01, 1.0, section=True)
menu(pg, 'Chaseenv', 'Fade Curve', ['cut', 'linear', 'smooth', 'exp'], ['Cut', 'Linear', 'Smooth', 'Exponential'], 'linear')
num(pg, 'Float', 'Chaseattack', 'Attack (steps)', 0.0, 0.0, 1.0, 0.0)
num(pg, 'Float', 'Chaserelease', 'Release (steps)', 1.0, 0.0, 8.0, 0.0)
num(pg, 'Int', 'Chaseechoes', 'Echoes', 0, 0, 8, 0, 16)
num(pg, 'Float', 'Chaseoff', 'Off Level', 0.0, 0.0, 1.0, 0.0, 1.0)
menu(pg, 'Chaseothers', 'Not in Sequence', ['off', 'untouched'], ['Off', 'As They Are'], 'off')
p = par(pg, 'Str', 'Chasestate', 'State', section=True)
p.readOnly = True
comp.par.Chasehitevery.enableExpr = "me.par.Chaseadvance in ('hit', 'beathit')"
for n in ('Chaseattack', 'Chaserelease'):
	comp.par[n].enableExpr = "me.par.Chaseenv != 'cut'"
pg.sort(*['Chase', 'Chaseseq'] + ['Chasego%d' % (k + 1) for k in range(MAXSEQ)] +
		['Chaseprev', 'Chasenext', 'Chaserestart', 'Chasestep', 'Chaseadvance', 'Chaseevery', 'Chasehitevery', 'Chaseorder',
		 'Chaselength', 'Chaseenv', 'Chaseattack', 'Chaserelease', 'Chaseechoes', 'Chaseoff', 'Chaseothers', 'Chasestate'])

# el Parameter Execute no avisa de los textos que escribe el propio módulo
pe = comp.op('parexec')
if pe is not None and 'Chasestate' not in pe.par.pars.eval():
	pe.par.pars = pe.par.pars.eval() + ' ^Chasestate'
print('build4: parámetros OK (%d secuencias)' % comp.seq.Seq.numBlocks)

# ---------------------------------------------------------------------------
# 2. Reloj común (libclock) y audio común (audiomod), insertados con tools/splice_module.py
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
lcd = make(textDAT, 'libclock', -1400, -800)
lcd.par.language = 'python'
lcd.text = LIBCLOCK
lcd.viewer = False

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
amd = make(textDAT, 'audiomod', -1225, -800)
amd.par.language = 'python'
amd.text = AUDIOMOD
amd.viewer = False

# ---------------------------------------------------------------------------
# 3. util: el motor del Chase. Sin comillas triples simples ni barras invertidas dentro.
# ---------------------------------------------------------------------------
MARK = '# ---- build4: chase'
UTIL4 = MARK + ''' ----
# Cada paso elige los slices que se encienden y apunta en la textura chase sus tiempos (beats del reloj común); el vertex de los
# map_mat calcula el nivel en cada frame. Python solo trabaja en cada paso (y en cada frame mira el reloj, con Chase On).
import math
import random as _rnd

PATTERNS = ['onebyone', 'columns', 'rows', 'center', 'mirror', 'random', 'all', 'custom']
PATL = ['One by One (list order)', 'Columns (left to right)', 'Rows (top to bottom)', 'From the Center Out', 'Mirror (edges in)',
		'Random', 'All Together', 'Custom Steps']
SCOPES = ['all'] + [str(k) for k in range(NSC)]
SCOPEL = ['All Screens'] + ['Screen %d' % (k + 1) for k in range(NSC)]
MAXSEQ = <MAXSEQ>
TOL = 0.02                                       # dos slices en la misma columna / fila / anillo si están a menos (del total)
CHASE_PULSES = ('Chaseprev', 'Chasenext', 'Chaserestart', 'Chasestep') + tuple('Chasego%d' % (k + 1) for k in range(MAXSEQ))


def ch(comp):
	s = state(comp)
	if 'ch' not in s:
		s['ch'] = {'on': None, 'seq': None, 'last': None, 'i': None, 'dir': 1, 'bag': [], 'lit': [], 'hits': 0, 'nseq': None,
				   'names': None, 'mem': np.zeros(MAXS, np.float32), 'ton': np.full(MAXS, -1e6, np.float32),
				   'tl': np.full(MAXS, -1e6, np.float32), 'key': None, 'steps': ([], [])}
	return s['ch']


def sqp(comp, k, f):
	return getattr(comp.par, 'Seq%d%s' % (k, f))


def nseq(comp):
	return max(min(comp.seq.Seq.numBlocks, MAXSEQ), 1)


def cur_seq(comp):
	try:
		k = int(comp.par.Chaseseq.eval())
	except Exception:
		k = 0
	return min(max(k, 0), nseq(comp) - 1)


def clock_now(comp):
	lc = comp.op('libclock')
	return float(lc.module.beats()) if lc is not None else 0.0


def hits_live(comp):
	a = comp.op('audiomod')
	return bool(a.module.hits_live(comp)) if a is not None else False


def seq_setup(comp):
	"""Bloques de Sequences: menus (los del bloque 0 no siempre llegan a los nuevos, #592), nombre si sale vacio, atenuar lo que
	no aplica; y el menu Sequence de la pagina Chase con sus nombres. Solo escribe lo que cambia."""
	if comp.seq.Seq.numBlocks > MAXSEQ:
		comp.seq.Seq.numBlocks = MAXSEQ
	for k in range(comp.seq.Seq.numBlocks):
		for f, names, labels, d in (('pattern', PATTERNS, PATL, 'columns'), ('scope', SCOPES, SCOPEL, 'all')):
			p = sqp(comp, k, f)
			if list(p.menuNames) != names or list(p.menuLabels) != labels:
				cur = p.eval()
				p.menuNames, p.menuLabels = names, labels
				p.val = cur if cur in names else d
			p.default = d
		p = sqp(comp, k, 'count')
		if p.normMax != 8:
			p.normMin, p.normMax, p.clampMin, p.clampMax, p.min, p.max, p.default = 1, 8, True, True, 1, MAXS, 1
			if p.eval() < 1:
				p.val = 1
		for f, v in (('count', 'random'), ('steps', 'custom')):
			e_ = "me.par.Seq%dpattern == '%s'" % (k, v)
			if sqp(comp, k, f).enableExpr != e_:
				sqp(comp, k, f).enableExpr = e_
		if not sqp(comp, k, 'name').eval().strip():
			sqp(comp, k, 'name').val = 'Sequence %d' % (k + 1)
	names = [str(k) for k in range(nseq(comp))]
	labels = [sqp(comp, k, 'name').eval().strip() or 'Sequence %d' % (k + 1) for k in range(nseq(comp))]
	m = comp.par.Chaseseq
	if list(m.menuNames) != names or list(m.menuLabels) != labels:
		cur = m.eval()
		m.menuNames, m.menuLabels = names, labels
		if cur not in names:
			m.val = '0'


# ---- los pasos de una secuencia
def seq_members(comp, k):
	"""Slices de la secuencia: los de sus pantallas, sin las mascaras."""
	scope = sqp(comp, k, 'scope').eval()
	ks = []
	for j in range(min(count(comp), MAXS)):
		t = bp(comp, j, 'geo').eval()
		if '"k":1' in t:
			continue
		if scope != 'all' and str(sc_of(t)) != scope:
			continue
		ks.append(j)
	return ks


def parse_steps(txt, n):
	"""'1 2, 3, 4-6' = paso 1 los slices 1 y 2, paso 2 el 3, paso 3 del 4 al 6 (numeros de la lista). '0' = paso vacio (pausa)."""
	out = []
	for part in txt.replace(';', ',').split(','):
		if part.strip() in ('0', '-'):
			out.append([])
			continue
		st = []
		for tok in part.split():
			try:
				if '-' in tok:
					a, b = tok.split('-', 1)
					a, b = int(a), int(b)
					st += list(range(a, b + 1) if a <= b else range(a, b - 1, -1))
				else:
					st.append(int(tok))
			except ValueError:
				continue
		st = [j - 1 for j in st if 1 <= j <= n]
		st = [j for i, j in enumerate(st) if j not in st[:i]]
		if st:
			out.append(st)
	return out


def centers(comp, ks):
	"""Centro de cada slice con las pantallas una al lado de otra (como la vista ALL): px en esa tira y su tamaño."""
	xs, zs, (W, H) = layout(comp)
	out = {}
	for j in ks:
		g = get_geo(comp, j)
		sc = min(int(g.get('sc', 0)), len(xs) - 1)
		cx = sum(p[0] for p in g['q']) / 4.0
		cy = sum(p[1] for p in g['q']) / 4.0
		out[j] = (xs[sc] + cx * zs[sc][0], cy * zs[sc][1], cy)
	return out, float(max(W, 1)), float(max(H, 1))


def groups(key):
	"""Slices ordenados por su clave y juntos los que quedan a menos de TOL."""
	order = sorted(key, key=lambda j: (key[j], j))
	out = []
	for j in order:
		if out and key[j] - key[out[-1][0]] <= TOL:
			out[-1].append(j)
		else:
			out.append([j])
	return out


def seq_steps(comp, k):
	"""(miembros, pasos) de la secuencia k; en cache mientras no cambie nada de lo que la decide."""
	c = ch(comp)
	pat, scope, txt = sqp(comp, k, 'pattern').eval(), sqp(comp, k, 'scope').eval(), sqp(comp, k, 'steps').eval()
	n = min(count(comp), MAXS)
	key = (k, pat, scope, txt, tuple(bp(comp, j, 'geo').eval() for j in range(n)), tuple(sizes(comp)))
	if key == c['key']:
		return c['steps']
	ks = seq_members(comp, k)
	if not ks:
		sts = []
	elif pat == 'custom':
		allowed = set(ks)
		sts = [[j for j in s if j in allowed] for s in parse_steps(txt, n)]
		ks = sorted({j for s in sts for j in s})
		if not ks:
			sts = []
	elif pat == 'all':
		sts = [list(ks)]
	elif pat in ('onebyone', 'random'):
		sts = [[j] for j in ks]
	else:
		cs, W, H = centers(comp, ks)
		M = max(W, H)
		if pat == 'columns':
			key_ = {j: cs[j][0] / W for j in ks}
		elif pat == 'rows':
			key_ = {j: cs[j][2] for j in ks}
		elif pat == 'center':
			key_ = {j: ((cs[j][0] - W / 2) ** 2 + (cs[j][1] - H / 2) ** 2) ** 0.5 / M for j in ks}
		else:
			key_ = {j: -abs(cs[j][0] / W - 0.5) for j in ks}
		sts = groups(key_)
	c['key'], c['steps'] = key, (ks, sts)
	return ks, sts


# ---- pasos
def chase_reset(comp):
	"""Todo apagado y la secuencia desde el principio (el siguiente paso es el primero)."""
	c = ch(comp)
	c['ton'][:] = -1e6
	c['tl'][:] = -1e6
	c['i'], c['dir'], c['bag'], c['lit'], c['hits'] = None, 1, [], [], 0


def next_index(comp, n):
	c, o, i = ch(comp), comp.par.Chaseorder.eval(), ch(comp)['i']
	if i is not None and i >= n:
		i = None
	if o == 'random':
		if n < 2:
			return 0
		return _rnd.choice([j for j in range(n) if j != i])
	if i is None:
		c['dir'] = 1
		return n - 1 if o == 'reverse' else 0
	if o == 'reverse':
		return (i - 1) % n
	if o == 'pingpong' and n > 1:
		j = i + c['dir']
		if j >= n or j < 0:
			c['dir'] = -c['dir']
			j = i + c['dir']
		return j
	return (i + 1) % n


def draw_random(comp, ks, nn):
	"""Random: nn slices de una bolsa sin repetir (al rellenarla, los que acaban de salir van al final)."""
	c = ch(comp)
	bag, lit, prev = [j for j in c['bag'] if j in ks], [], set(c['lit'])
	while len(lit) < min(nn, len(ks)):
		if not bag:
			bag = [j for j in ks if j not in lit]
			_rnd.shuffle(bag)
			bag.sort(key=lambda j: j in prev)
		lit.append(bag.pop(0))
	c['bag'] = bag
	return lit


def chase_fire(comp, t):
	"""Un paso en el beat t: los slices que se encienden y sus tiempos -> textura chase."""
	c, k = ch(comp), cur_seq(comp)
	ks, sts = seq_steps(comp, k)
	c['mem'][:] = 0.0
	if ks:
		c['mem'][ks] = 1.0
	name = sqp(comp, k, 'name').eval().strip() or 'Sequence %d' % (k + 1)
	if not sts:
		lit, msg = [], '%s · no slices' % name
	elif sqp(comp, k, 'pattern').eval() == 'random':
		lit = draw_random(comp, ks, max(int(sqp(comp, k, 'count').eval()), 1))
		c['i'] = 0
		msg = '%s · random %d of %d' % (name, len(lit), len(ks))
	else:
		c['i'] = next_index(comp, len(sts))
		lit = sts[c['i']]
		msg = '%s · step %d / %d' % (name, c['i'] + 1, len(sts))
	keep = float(comp.par.Chaselength.eval()) >= 0.999       # encendido sin hueco: el que sigue en el paso no vuelve a entrar
	for j in lit:
		if not (keep and j in c['lit']):
			c['ton'][j] = t
		c['tl'][j] = t
	c['lit'] = list(lit)
	put(comp.par.Chasestate, msg)
	comp.op('chase').cook(force=True)


def chase_restart(comp, fire=True):
	c = ch(comp)
	chase_reset(comp)
	c['seq'] = cur_seq(comp)
	if fire and comp.par.Chase.eval():
		t = clock_now(comp)
		every = float(comp.par.Chaseevery.eval())
		c['last'] = int(math.floor(t / every))
		chase_fire(comp, t)
	else:
		comp.op('chase').cook(force=True)


def chase_tick(comp):
	"""Cada frame: lista de secuencias (nº de bloques), Chase On / Off, cambio de secuencia y el paso a beat."""
	c = ch(comp)
	labels = tuple(sqp(comp, k, 'name').eval() for k in range(nseq(comp)))
	if comp.seq.Seq.numBlocks != c['nseq'] or labels != c['names']:
		c['nseq'], c['names'] = comp.seq.Seq.numBlocks, labels
		seq_setup(comp)
	on = bool(comp.par.Chase.eval())
	if on != c['on']:
		c['on'], c['last'] = on, None
		chase_reset(comp)
		c['seq'] = cur_seq(comp)
		put(comp.par.Chasestate, '' if on else 'Off')
		comp.op('chase').cook(force=True)
	if not on:
		return
	k = cur_seq(comp)
	if k != c['seq']:                                    # otra secuencia en el menu (a mano o mapeado): desde el principio, ya
		return chase_restart(comp)
	adv = comp.par.Chaseadvance.eval()
	if adv == 'manual' or (adv == 'hit' and hits_live(comp)):
		return
	every = float(comp.par.Chaseevery.eval())
	nb = int(math.floor(clock_now(comp) / every))
	if nb != c['last']:
		c['last'] = nb
		chase_fire(comp, nb * every)


def on_hit_extra(comp):
	"""Desde audiomod.on_hit: con Advance Audio Hit (o Beat + Audio Hit), un paso cada Every N Hits."""
	if not comp.par.Chase.eval() or comp.par.Chaseadvance.eval() not in ('hit', 'beathit'):
		return
	c = ch(comp)
	c['hits'] += 1
	if c['hits'] >= max(int(comp.par.Chasehitevery.eval()), 1):
		c['hits'] = 0
		chase_fire(comp, clock_now(comp))


def chase_pulse(comp, name):
	n = nseq(comp)
	if name.startswith('Chasego'):
		k = int(name[7:]) - 1
		if k >= n:
			return
		put(comp.par.Chaseseq, str(k))
		chase_restart(comp)
	elif name in ('Chasenext', 'Chaseprev'):
		put(comp.par.Chaseseq, str((cur_seq(comp) + (1 if name == 'Chasenext' else -1)) % n))
		chase_restart(comp)
	elif name == 'Chaserestart':
		chase_restart(comp)
	elif name == 'Chasestep' and comp.par.Chase.eval():
		chase_fire(comp, clock_now(comp))


def chase_tex(comp):
	"""Un texel por slice en orden de dibujo (como look): en la secuencia, beat en que se encendio, beat del ultimo paso encendido."""
	n = int(comp.op('state')['slices'].eval())
	c = ch(comp)
	out = np.zeros((1, max(n, 1), 4), dtype=np.float32)
	m = min(n, MAXS)
	if m:
		out[0, :m, 0] = c['mem'][:m][::-1]
		out[0, :m, 1] = c['ton'][:m][::-1]
		out[0, :m, 2] = c['tl'][:m][::-1]
	return out


_tick_b2, _on_pulse_b2, _on_changed_b2 = tick, on_pulse, on_changed


def tick(comp):
	_tick_b2(comp)
	chase_tick(comp)


def on_pulse(comp, name):
	if name in CHASE_PULSES:
		return chase_pulse(comp, name)
	return _on_pulse_b2(comp, name)


def on_changed(comp, names):
	_on_changed_b2(comp, names)
	if any(n.startswith('Seq') for n in names):
		ch(comp)['names'] = None                     # el tick vuelve a mirar nombres y menus
'''.replace('<MAXSEQ>', str(MAXSEQ))

u = comp.op('util')
t = u.text
i = t.find(MARK)
j = t.find('# ---- build', i + 10) if i >= 0 else -1
u.text = (t[:i] if i >= 0 else t).rstrip() + chr(10) * 3 + UTIL4.rstrip() + chr(10) + (chr(10) * 2 + t[j:] if j >= 0 else '')

# ---------------------------------------------------------------------------
# 4. Red: reloj del Chase, textura chase, entrada de audio
# ---------------------------------------------------------------------------
cc = make(constantCHOP, 'chase_clock', -200, 530)
setpar(cc, 'const0name', 'beats')
setexpr(cc, 'const0value', "op('libclock').module.held(parent(), parent().par.Chase.eval())")

cb = make(textDAT, 'chase_callbacks', -25, 650)
cb.par.language = 'python'
cb.text = '''# chase (Script TOP): solo cocina en cada paso (lo fuerza util) o al cambiar el nº de slices.
def onSetupParameters(scriptOp):
	return

def onPulse(par):
	return

def onCook(scriptOp):
	comp = scriptOp.parent()
	scriptOp.copyNumpyArray(comp.op('util').module.chase_tex(comp))
	return
'''
ct = make(scriptTOP, 'chase', -25, 530)
setpar(ct, 'callbacks', 'chase_callbacks')
for d in list(ct.docked):
	if d.name != 'chase_callbacks':
		d.destroy()
setpar(ct, 'format', 'rgba32float')

i5 = make(inCHOP, 'in5', -1400, -1300)
i5.par.label = 'audio'

# ---------------------------------------------------------------------------
# 5. Materiales: sChase + uChase / uChase2 / uChase3 en los cuatro map_mat; el vertex lo usa
# ---------------------------------------------------------------------------
VEC4 = [('uChase', ("op('chase_clock')['beats']", "float(parent().par.Chaseevery.eval())",
					"parent().par.Chaseattack * float(parent().par.Chaseevery.eval())",
					"parent().par.Chaserelease * float(parent().par.Chaseevery.eval())")),
		('uChase2', ('parent().par.Chaseechoes', "['cut', 'linear', 'smooth', 'exp'].index(parent().par.Chaseenv.eval())",
					 'parent().par.Chaseoff',
					 "((2 if parent().par.Chaseothers.eval() == 'untouched' else 1) if parent().par.Chase else 0)")),
		('uChase3', ('parent().par.Chaselength', '0', '0', '0'))]
for k in range(NSC):
	m = comp.op('map_mat' + ('' if k == 0 else str(k + 1)))
	if m is None:
		print('build4: AVISO, falta map_mat de la pantalla', k + 1)
		continue
	names = [getattr(m.par, 'sampler%dname' % j).eval() for j in range(m.seq.sampler.numBlocks)]
	j = names.index('sChase') if 'sChase' in names else m.seq.sampler.numBlocks
	if j == m.seq.sampler.numBlocks:
		m.seq.sampler.numBlocks = j + 1
	for a_, v in (('name', 'sChase'), ('top', 'chase'), ('filter', 'nearest'), ('anisotropy', 'off'), ('extendu', 'hold'), ('extendv', 'hold')):
		setpar(m, 'sampler%d%s' % (j, a_), v)
	for n, es in VEC4:
		names = [getattr(m.par, 'vec%dname' % j).eval() for j in range(m.seq.vec.numBlocks)]
		j = names.index(n) if n in names else m.seq.vec.numBlocks
		if j == m.seq.vec.numBlocks:
			m.seq.vec.numBlocks = j + 1
		setpar(m, 'vec%dname' % j, n)
		for a, e_ in zip('xyzw', es):
			if e_ == '0':
				setpar(m, 'vec%dvalue%s' % (j, a), 0)
			else:
				setexpr(m, 'vec%dvalue%s' % (j, a), e_)

VDECL = '''uniform sampler2D sChase;
uniform vec4 uChase;       // chase: beats del reloj, beats por paso, ataque y caida en beats
uniform vec4 uChase2;      // ecos, curva (0 corte, 1 lineal, 2 suave, 3 exponencial), nivel de apagado, modo (0 sin chase, 1 fuera apagado, 2 fuera igual)
uniform vec4 uChase3;      // x = parte del paso encendida
float ChaseCurve(float x, float c) {
	x = clamp(x, 0.0, 1.0);
	if (c > 2.5) return (1.0 - exp(-5.0 * x)) / (1.0 - exp(-5.0));
	if (c > 1.5) return x * x * (3.0 - 2.0 * x);
	return x;
}
// Nivel del slice s: encendido el tramo del paso, luego un eco por paso (cada uno mas bajo), luego la caida; el ataque desde que entro.
float Chase(int s) {
	if (uChase2.w < 0.5) return 1.0;
	vec4 c = texelFetch(sChase, ivec2(s, 0), 0);
	if (c.x < 0.5) return uChase2.w > 1.5 ? 1.0 : 0.0;
	bool cut = uChase2.y < 0.5;
	float L = max(uChase.y, 1e-4), E = uChase2.x;
	float A = cut ? 0.0 : uChase.z, R = cut ? 0.0 : uChase.w;
	float D = max(uChase3.x, 0.01) * L, H = D + E * L;
	float age = max(uChase.x - c.z, 0.0);
	float j = age < D ? 0.0 : min(1.0 + floor((age - D) / L), E);
	float lv = 1.0 - j / (E + 1.0);
	if (age >= H) lv *= R > 0.0 ? 1.0 - ChaseCurve((age - H) / R, uChase2.y) : 0.0;
	if (A > 0.0) lv *= ChaseCurve((uChase.x - c.y) / A, uChase2.y);
	return mix(uChase2.z, 1.0, lv);
}
'''
VUSE = '	if ((int(vHead.w + 0.5) & 1) == 0) vLook.x *= Chase(s);      // chase (las mascaras siempre tapan)'
vd = comp.op('map_vertex')
vt = vd.text
if 'float Chase(int s)' in vt:                   # quita lo de una pasada anterior
	a = vt.index('uniform sampler2D sChase;')
	b = vt.index('void main() {')
	vt = vt[:a] + vt[b:]
	vt = chr(10).join(l for l in vt.split(chr(10)) if 'Chase(s)' not in l)
vt = vt.replace('void main() {', VDECL + 'void main() {', 1)
key = '	vBlend = texelFetch(sShape, ivec2(4 * s + 3, 0), 0);'
if key in vt:
	vt = vt.replace(key, key + chr(10) + VUSE, 1)
else:
	print('build4: AVISO, no encuentro la línea de vBlend en map_vertex')
vd.text = vt

# ---------------------------------------------------------------------------
# 6. Audio común (solo la página Audio): in5 o un audioCTRL sin cable → golpes → util.on_hit_extra
# ---------------------------------------------------------------------------
am = comp.op('audiomod').module
am.install(comp, {'modulate': False, 'input': 'in5', 'pos': (-1400, -1300)})

have = [q.name for q in comp.customPages]
comp.sortCustomPages(*[n for n in ('Map', 'Slices', 'Selected', 'Color', 'Screens', 'Output', 'Chase', 'Sequences', 'Audio', 'View',
								   'Setup', 'About') if n in have])
u.module.seq_setup(comp)
u.module.ch(comp)['on'] = None
comp.op('chase').cook(force=True)
comp.op('parexec').cook(force=True)
print('build4: hecho')
