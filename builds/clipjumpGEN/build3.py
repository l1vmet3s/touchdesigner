# clipjumpGEN — build3: 1.1 = varias salidas + saltos Nearby + disparo por audio; 1.2 = pausa en los breaks
# Ejecutar DENTRO del COMP después de build1 (Text DAT build3 → Run Script). Idempotente.
# Si se re-ejecuta build1 (rehace glsl_clip como GLSL TOP de una entrada), volver a ejecutar build3.
#
#   Vía k (1..6) = movie (k = 1, el de build1) o movie{k}; entra al shader por src / src{k} (Switch: blank si
#   la vía está apagada o sin archivo: el GLSL hace cocinar todas sus entradas, #291).
#   UN solo glsl_clip (GLSL Multi) para todas: entradas 0..5 = vías, 6 = rand_tex; un color buffer por vía
#   (numcolorbufs = Outputs) → null_out → out1 (vía 1, como en 1.0.0) y out_sel{k} (Render Select k − 1) →
#   out_sw{k} (Switch: blank si k > Outputs, no cocina) → out{k} (#288).
#   rand_state: filas rot, posx, posy, scale, flip; columnas v1..v6 → rand_chop → rand_tex (6 × 5, 32f) (#289).
#   util (sustituye al de build1; mismos nombres para expresiones y callbacks): clips sin repetir entre vías,
#   cambios Together / Stagger / One at a Time, saltos Together / Independent (Output Jumps).
#   Saltos: Jump Mode Anywhere (al azar en Jump Range) / Nearby (Jump Size s adelante, atrás o ambos desde el
#   frame actual, dando la vuelta dentro de Jump Range).
#   Audio (in1 CHOP, bloque común): Clip Trigger y Jump Trigger = Beats / Audio Hit / ambos; Clip Every N Hits.
#   Con Audio off todo va por beats.
#   1.2 Pause in Breaks (opcional, Off): sin golpes durante Break After s, se paran los saltos / cambios por beats;
#   Fire on Return dispara al primer golpe tras el break.
#   1.3 Audio común (Text DAT audiomod = builds/_shared/audiomod_module.py, bloque AUDIOMOD; solo la página Audio,
#   sin Modulate): in1 o un audioCTRL del proyecto sin cable, golpes en la Hit Band (Low / Mid / High / Full).
#   audiomod cuenta los golpes y llama a util.on_hit_extra (Clip / Jump Trigger, Pause in Breaks). Con Audio on y
#   nada que leer, los golpes vuelven a beats.

comp = me.parent()
VERSION = '1.3.1'
MAXL = 6

def setpar(o, name, val):
	p = getattr(o.par, name, None)
	if p is None:
		print('build3: AVISO, {} no tiene par {}'.format(o.path, name))
		return None
	try:
		p.val = val
	except Exception as e:
		print('build3: AVISO, {}.{} = {!r}: {}'.format(o.path, name, val, e))
	return p

def setexpr(o, name, expr):
	p = getattr(o.par, name, None)
	if p is None:
		print('build3: AVISO, {} no tiene par {}'.format(o.path, name))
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

def connect(dst, idx, src):
	ic = dst.inputConnectors[idx]
	if ic.connections and ic.connections[0].owner != src:
		ic.disconnect()
	if not ic.connections:
		ic.connect(src)

def menu(page, name, label, names, labels, default):
	p = page.appendMenu(name, label=label)[0]
	p.menuNames, p.menuLabels = names, labels
	p.default = p.val = default
	return p

def num(page, kind, name, label, default, lo, hi, clamp=(True, False)):
	p = (page.appendInt if kind == 'i' else page.appendFloat)(name, label=label)[0]
	p.default = p.val = default
	p.min = p.normMin = lo
	p.max = p.normMax = hi
	p.clampMin, p.clampMax = clamp
	return p

# ---------------------------------------------------------------------------
# 1. Parámetros: página Outputs, saltos y disparo en Trigger, página Audio
# ---------------------------------------------------------------------------
TRIG = ('Jumpmode', 'Jumpsize', 'Jumpdir', 'Cliptrigger', 'Cliphits', 'Jumptrigger')
saved = {}
for pg in list(comp.customPages):
	if pg.name == 'Outputs':                    # Audio: la página común de audiomod (no se rehace)
		for p in pg.pars:
			if not p.readOnly and p.style not in ('Pulse', 'Momentary'):
				saved[p.name] = p.val
		pg.destroy()
for n in TRIG:
	p = getattr(comp.par, n, None)
	if p is not None:
		saved[n] = p.val
		p.destroy()
if saved.get('Jumpmode') in ('together', 'independent'):    # la Jump Mode de la fase 1 es ahora Output Jumps
	saved['Jumpsync'] = saved.pop('Jumpmode')

pg = comp.appendCustomPage('Outputs')
num(pg, 'i', 'Outputs', 'Outputs', 1, 1, MAXL, (True, True))
menu(pg, 'Changemode', 'Clip Change Mode', ['together', 'stagger', 'onebyone'],
	 ['Together', 'Stagger (spread over Clip Every)', 'One at a Time (round robin)'], 'together')
menu(pg, 'Jumpsync', 'Output Jumps', ['together', 'independent'],
	 ['Together', 'Independent (each its own moment)'], 'together')
p = pg.appendToggle('Unique', label='Different Clips per Output')[0]
p.default = p.val = True
for n in ('Changemode', 'Jumpsync', 'Unique'):
	comp.par[n].enableExpr = 'me.par.Outputs > 1'

pg = [x for x in comp.customPages if x.name == 'Trigger'][0]
menu(pg, 'Jumpmode', 'Jump Mode', ['anywhere', 'nearby'],
	 ['Anywhere (random point in Jump Range)', 'Nearby (from the current frame)'], 'anywhere')
num(pg, 'f', 'Jumpsize', 'Jump Size (s)', 2.0, 0.05, 30.0, (True, False))
menu(pg, 'Jumpdir', 'Direction', ['forward', 'backward', 'both'], ['Forward', 'Backward', 'Both (random)'], 'both')
for n in ('Jumpsize', 'Jumpdir'):
	comp.par[n].enableExpr = "me.par.Jumpmode == 'nearby'"
TRIGM = (['beats', 'hit', 'both'], ['Beats', 'Audio Hit', 'Beats + Audio Hit'])
menu(pg, 'Cliptrigger', 'Clip Trigger', TRIGM[0], TRIGM[1], 'beats')
num(pg, 'i', 'Cliphits', 'Clip Every N Hits', 4, 1, 32, (True, False))
comp.par.Cliphits.enableExpr = "me.par.Cliptrigger != 'beats'"
menu(pg, 'Jumptrigger', 'Jump Trigger', TRIGM[0], TRIGM[1], 'beats')
for n in ('Cliptrigger', 'Jumptrigger'):
	comp.par[n].enableExpr = 'me.par.Audio'

# página Audio común (audiomod.install al final, sección 5); aquí, las opciones propias que van en ella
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
amd = make(textDAT, 'audiomod', 625, 1150)
amd.par.language = 'python'
amd.text = AUDIOMOD
amd.viewer = False
am = amd.module
pg = am._page(comp, 'Audio')
# pausa en los breaks (1.2): opcional; apagada = todo a beat como siempre
am._toggle(pg, 'Breakpause', 'Pause in Breaks', False)
am._num(pg, 'Breaktime', 'Break After (s without hits)', 2.0, 0.25, 16.0, (True, False))
am._menu(pg, 'Breakwhat', 'Pauses', ['jumps', 'clips', 'both'], ['Jumps', 'Clip Changes', 'Jumps + Clip Changes'], 'jumps')
am._toggle(pg, 'Breakdrop', 'Fire on Return', True)
am._readonly(pg, 'Inbreak', 'In Break', 'Toggle')
comp.par.Breakpause.enableExpr = 'me.par.Audio'
for n in ('Breaktime', 'Breakwhat', 'Breakdrop'):
	comp.par[n].enableExpr = 'me.par.Audio and me.par.Breakpause'

for name, val in saved.items():
	p = getattr(comp.par, name, None)
	if p is None or p.readOnly:
		continue
	if p.isMenu and str(val) not in p.menuNames:
		continue
	try:
		p.val = str(val) if p.isMenu else val
	except Exception as e:
		print('restore: AVISO', name, e)
try:
	tp = [x for x in comp.customPages if x.name == 'Trigger'][0]
	tp.sort('Videoevery', 'Cliptrigger', 'Cliphits', 'Jumpevery', 'Jumptrigger', 'Jumpmode', 'Jumpsize', 'Jumpdir',
			'Jumprange', 'Sync', 'Bpm')
except Exception as e:
	print('build3: AVISO, no pude ordenar Trigger:', e)
try:
	order = ['Media', 'Outputs', 'Trigger', 'Transform', 'Motion', 'Audio', 'Output', 'View', 'About']
	comp.sortCustomPages(*[n for n in order if n in [x.name for x in comp.customPages]])
except Exception as e:
	print('build3: AVISO, no pude ordenar páginas:', e)
if getattr(comp.par, 'Version', None) is not None:
	p = comp.par.Version
	p.readOnly = False
	p.default = p.val = VERSION
	p.readOnly = True
print('build3: parámetros OK')

# ---------------------------------------------------------------------------
# 2. util por vías (sustituye al de build1)
# ---------------------------------------------------------------------------
UTIL = '''# util: reloj, lista de clips, cambios y saltos POR VÍA (1..6). Python solo en los eventos.
# Vía k: movie (k = 1) o movie{k}; estado en storage: cj_cur{k} (ruta actual), cj_vframe{k} (frame del último
# cambio de clip); cj_turn (turno de One at a Time). Azar por vía: columna v{k} de rand_state.
import os
import random

MAXL = 6


def sfx(k):
	return '' if k == 1 else str(k)


def nlanes(comp):
	p = getattr(comp.par, 'Outputs', None)
	return max(1, min(MAXL, int(p.eval()))) if p is not None else 1


def movie(comp, k=1):
	return comp.op('movie' + sfx(k))


def size(comp):
	if comp.par.Outres.eval() == 'custom':
		return int(comp.par.Outsize1.eval()), int(comp.par.Outsize2.eval())
	win = op('/perform')
	c = win.par.winop.eval() if win is not None else None
	if c is not None and hasattr(c.par, 'w'):
		return int(c.par.w.eval()), int(c.par.h.eval())
	return 1280, 720


def rate(comp):
	"""Beats por segundo; lo integra beat_speed (sin saltos al cambiar el tempo)."""
	p = comp.par
	mode = p.Sync.eval()
	if mode == 'manual':
		return max(p.Bpm.eval(), 1.0) / 60.0
	if mode == 'free':
		return 1.0
	t = op('/local/time')
	try:
		return float(t.par.tempo.eval()) / 60.0 if t is not None else float(comp.time.tempo) / 60.0
	except Exception:
		return 2.0


def beats(comp):
	n = comp.op('null_beats')
	return float(n[0].eval()) if n is not None and n.numChans else 0.0


def vstep(comp):
	return int(beats(comp) // float(comp.par.Videoevery.eval()))


def jstep(comp):
	j = comp.par.Jumpevery.eval()
	return 0 if j == 'off' else int(beats(comp) // float(j))


def files(comp):
	"""Vídeos de la carpeta (rutas, ordenadas). Carpeta vacía = ninguno."""
	f = comp.op('folder')
	if not comp.par.Folder.eval() or f is None or f.numRows < 2:
		return []
	return sorted(f[r, 'path'].val for r in range(1, f.numRows))


def count(comp):
	return len(files(comp))


def cur(comp, k):
	return comp.fetch('cj_cur' + sfx(k), '', search=False)


def unique(comp):
	p = getattr(comp.par, 'Unique', None)
	return bool(p.eval()) if p is not None else True


def in_use(comp, k):
	"""Clips de las OTRAS vías activas (Different Clips per Output)."""
	if not unique(comp):
		return []
	return [cur(comp, j) for j in range(1, nlanes(comp) + 1) if j != k and cur(comp, j)]


def pick(comp, lst, after, others):
	"""Siguiente clip de una vía. Prioridad: ni el suyo (`after`) ni uno de `others` (otras vías) → si no queda,
	repetir el suyo antes que duplicar el de otra vía → si tampoco, cualquiera. Sequential = el primero de esos
	después de `after`; Random = al azar entre ellos."""
	if not lst:
		return ''
	cand = [f for f in lst if f not in others and f != after] or [f for f in lst if f not in others]
	if not cand:                                # más vías que clips: los menos usados por las otras vías
		use = {f: list(others).count(f) for f in lst}
		low = min(use.values())
		cand = [f for f in lst if use[f] == low and f != after] or [f for f in lst if use[f] == low]
	if comp.par.Order.eval() == 'sequential':
		i = lst.index(after) + 1 if after in lst else 0
		for j in range(len(lst)):
			f = lst[(i + j) % len(lst)]
			if f in cand:
				return f
	return random.choice(cand)


def plan(comp, lanes):
	"""Clips nuevos para varias vías a la vez (Together, Stagger, arranque): sin repetir entre ellas."""
	lst = files(comp)
	out = {}
	taken = [cur(comp, j) for j in range(1, nlanes(comp) + 1) if j not in lanes and cur(comp, j)]  # las que no cambian
	for k in lanes:
		nxt = pick(comp, lst, cur(comp, k), taken if unique(comp) else [])
		out[k] = nxt
		taken.append(nxt)
	return out


def randomize(comp, k=1):
	"""Valores al azar de Motion para la vía k (columna v{k} de rand_state, que es la textura rand_tex)."""
	p = comp.par
	t = comp.op('rand_state')
	col = 'v%d' % k
	if t is None or t[0, col] is None:
		return
	rr, rp, rs = p.Randrotate.eval(), p.Randpos.eval(), p.Randscale.eval()
	vals = {'rot': random.uniform(-rr, rr), 'posx': random.uniform(-rp, rp), 'posy': random.uniform(-rp, rp),
			'scale': random.uniform(-rs, rs), 'flip': float(p.Randflip.eval() and random.random() < 0.5)}
	for key, v in vals.items():
		t[key, col] = round(v, 5)


def pv(comp, name, default):
	p = getattr(comp.par, name, None)
	return p.eval() if p is not None else default


def target(comp, m, from_change=False):
	"""Punto de destino (fracción del clip). Anywhere = al azar en Jump Range. Nearby = Jump Size segundos
	adelante / atrás desde el frame actual, dando la vuelta dentro de Jump Range. Un clip nuevo cae siempre al
	azar en el rango (aún no tiene frame actual)."""
	lo, hi = sorted((comp.par.Jumprange1.eval(), comp.par.Jumprange2.eval()))
	if hi - lo < 1e-4:
		return lo
	if from_change or pv(comp, 'Jumpmode', 'anywhere') != 'nearby':
		return random.uniform(lo, hi)
	secs = max(float(m.numSeconds), 1e-3)
	d = pv(comp, 'Jumpdir', 'both')
	sign = 1.0 if d == 'forward' else -1.0 if d == 'backward' else random.choice((-1.0, 1.0))
	f = float(m.indexFraction) + sign * pv(comp, 'Jumpsize', 2.0) / secs
	return lo + (f - lo) % (hi - lo)


def jump_lane(comp, k, from_change=False):
	"""Salto de la vía k (Anywhere / Nearby, ver target) y, con Random On = Clip + Jump, azar de Motion."""
	if k > nlanes(comp):
		return
	if not from_change and comp.fetch('cj_vframe' + sfx(k), -1, search=False) == absTime.frame:
		return                                  # esa vía acaba de cambiar de clip (ya saltó)
	m = movie(comp, k)
	if m is None or not m.par.file.eval():      # sin archivo: el pulso haría cocinar el Movie File In (aviso)
		return
	m.par.cuepoint = target(comp, m, from_change)
	m.par.cuepulse.pulse()
	if not from_change and comp.par.Randon.eval() == 'jump':
		randomize(comp, k)


def change_lane(comp, k, nxt=None):
	"""Clip nuevo en la vía k (`nxt` ya elegido, o sin repetir el suyo ni, con Different Clips, los de las
	otras) y salto."""
	if k > nlanes(comp):
		return
	m = movie(comp, k)
	if m is None:
		return
	lst = files(comp)
	if not lst:
		m.par.file = ''
		comp.store('cj_cur' + sfx(k), '')
		show_current(comp)
		return
	if nxt is None or nxt not in lst:
		nxt = pick(comp, lst, cur(comp, k), in_use(comp, k))
	m.par.file = nxt
	comp.store('cj_cur' + sfx(k), nxt)
	comp.store('cj_vframe' + sfx(k), absTime.frame)
	randomize(comp, k)
	jump_lane(comp, k, from_change=True)
	show_current(comp)


def clear_lane(comp, k):
	m = movie(comp, k)
	if m is not None and m.par.file.eval():
		m.par.file = ''
	comp.store('cj_cur' + sfx(k), '')


def show_current(comp):
	names = [os.path.basename(cur(comp, k)) for k in range(1, nlanes(comp) + 1)]
	comp.par.Current = ' | '.join(n for n in names if n)


def init(comp):
	"""(Re)arranque: un clip distinto en cada vía activa; las de más, vacías (no cocinan)."""
	n = nlanes(comp)
	for k in range(1, MAXL + 1):
		if k > n:
			clear_lane(comp, k)
	for k, f in plan(comp, list(range(1, n + 1))).items():
		change_lane(comp, k, f)
	comp.store('cj_turn', 0)
	show_current(comp)


def sync(comp):
	"""Al cambiar Outputs / Different Clips: las vías que siguen conservan su clip; las nuevas (o repetidas
	con Different Clips) cogen uno; las que sobran se vacían."""
	n = nlanes(comp)
	for k in range(n + 1, MAXL + 1):
		clear_lane(comp, k)
	seen = set()
	nf = count(comp)
	for k in range(1, n + 1):
		c = cur(comp, k)
		m = movie(comp, k)
		dup = unique(comp) and c in seen and len(seen) < nf     # con más vías que clips, repetir es inevitable
		if not c or (m is not None and not m.par.file.eval()) or dup:
			change_lane(comp, k)
		seen.add(cur(comp, k))
	show_current(comp)


def interval(comp, beats_):
	r = rate(comp)
	return float(beats_) / r if r > 0 else 1.0


def change(comp, span=None):
	"""Un cambio de clip (beat, golpe o Next) según Clip Change Mode. `span` = segundos sobre los que reparte
	Stagger (por defecto, Clip Every)."""
	n = nlanes(comp)
	mode = comp.par.Changemode.eval() if getattr(comp.par, 'Changemode', None) is not None else 'together'
	if mode == 'onebyone' and n > 1:
		t = comp.fetch('cj_turn', 0, search=False)
		comp.store('cj_turn', t + 1)
		change_lane(comp, t % n + 1)
		return
	nxt = plan(comp, list(range(1, n + 1)))     # elegidos juntos: sin repetir entre vías
	if n == 1 or mode == 'together':
		for k in range(1, n + 1):
			change_lane(comp, k, nxt[k])
		return
	if span is None:
		span = interval(comp, comp.par.Videoevery.eval())
	step = span / n                             # stagger: la vía k, (k − 1) / N del intervalo después
	for k in range(1, n + 1):
		fr = int(round((k - 1) * step * float(project.cookRate)))
		if fr <= 0:
			change_lane(comp, k, nxt[k])
		else:
			run('args[0].op("util").module.change_lane(args[0], args[1], args[2])', comp, k, nxt[k], delayFrames=fr)


def jump(comp, from_change=False):
	"""Un salto (beat) según Jump Mode: todas a la vez o cada vía en su propio momento del intervalo."""
	n = nlanes(comp)
	if n == 1 or pv(comp, 'Jumpsync', 'together') == 'together':
		for k in range(1, n + 1):
			jump_lane(comp, k, from_change)
		return
	j = comp.par.Jumpevery.eval()
	span = interval(comp, 1.0 if j == 'off' else float(j)) * float(project.cookRate)
	for k in range(1, n + 1):
		fr = int(random.uniform(0.0, 0.9) * span)
		if fr <= 0:
			jump_lane(comp, k, from_change)
		else:
			run('args[0].op("util").module.jump_lane(args[0], args[1])', comp, k, delayFrames=fr)


def am(comp):
	d = comp.op('audiomod')
	return d.module if d is not None else None


def audio_on(comp):
	"""Audio on y algo que leer (in1 o el audioCTRL): si no, todo va por beats (#331)."""
	a = am(comp)
	return a.hits_live(comp) if a is not None else bool(pv(comp, 'Audio', False))


def by(comp, name, src):
	"""¿Dispara `src` ('beats' / 'hit') el evento `name` (Cliptrigger / Jumptrigger)? Con Audio off, solo beats
	(el módulo nunca se queda parado por apagar el audio)."""
	t = pv(comp, name, 'beats') if audio_on(comp) else 'beats'
	return t == 'both' or t == src


def last_hit_t(comp, key):
	"""Hora del último golpe. absTime vuelve a 0 al abrir el proyecto y el storage viaja en el .toe:
	un golpe "en el futuro" es de otra sesión y cuenta como ninguno (si no, se descartaban todos)."""
	t = comp.fetch(key, -1e9, search=False)
	return t if t <= absTime.seconds else -1e9


def in_break(comp):
	"""Pause in Breaks: Audio on, la opción encendida y Break After segundos sin golpes (o ninguno aún)."""
	if not audio_on(comp) or not pv(comp, 'Breakpause', False):
		return False
	return absTime.seconds - last_hit_t(comp, 'cj_hit_t') > pv(comp, 'Breaktime', 2.0)


def paused(comp, what):
	"""¿Para el break los `what` ('jumps' / 'clips') que van por beats?"""
	return pv(comp, 'Breakwhat', 'jumps') in (what, 'both') and in_break(comp)


def show_break(comp, b=None):
	p = getattr(comp.par, 'Inbreak', None)
	if p is not None:
		b = in_break(comp) if b is None else b
		if bool(p.eval()) != b:
			p.val = b


def on_step(comp, name):
	"""Desde exec_clock: vstep → clip nuevo; jstep → salto (las vías que cambiaron este frame no saltan);
	beat → indicador In Break. En un break (Pause in Breaks) se saltan los eventos por beats que pausa."""
	if name == 'beat':
		show_break(comp)
	elif name == 'vstep':
		if by(comp, 'Cliptrigger', 'beats') and not paused(comp, 'clips'):
			change(comp)
	elif name == 'jstep':
		if comp.par.Jumpevery.eval() == 'off' or not by(comp, 'Jumptrigger', 'beats') or paused(comp, 'jumps'):
			return
		jump(comp)


# ---- audio: audiomod (bandas, Hit Band, audioCTRL sin cable) ----
def hit_span(comp):
	"""Segundos medios entre golpes × Clip Every N Hits (Stagger con golpes)."""
	return comp.fetch('cj_hitdt', 0.5, search=False) * max(int(pv(comp, 'Cliphits', 4)), 1)


def on_hit_extra(comp):
	"""Desde audiomod.on_hit (que cuenta el golpe: CHOP hit, par Hits). Cada N golpes, clip nuevo; si no, salto
	(Output Jumps: Together = todas las salidas; Independent = una salida al azar en cada golpe)."""
	if not audio_on(comp):
		return
	now = absTime.seconds
	last = last_hit_t(comp, 'cj_hit_t')
	if now - last < 0.12:
		return
	was_break = in_break(comp)                  # antes de apuntar este golpe
	if now - last < 4.0:                        # ritmo de golpes (media móvil) para Stagger
		comp.store('cj_hitdt', 0.7 * comp.fetch('cj_hitdt', now - last, search=False) + 0.3 * (now - last))
	comp.store('cj_hit_t', now)
	if was_break:
		show_break(comp, False)
		if pv(comp, 'Breakdrop', True):         # Fire on Return: vuelve el tema → lo que estaba en pausa, ya
			if pv(comp, 'Breakwhat', 'jumps') == 'jumps':
				if comp.par.Jumpevery.eval() != 'off' or by(comp, 'Jumptrigger', 'hit'):   # solo si hay saltos
					jump(comp)
			else:
				change(comp)                        # el cambio de clip ya salta
			return
	if by(comp, 'Cliptrigger', 'hit'):
		c = comp.fetch('cj_hitc', 0, search=False) + 1
		if c >= int(pv(comp, 'Cliphits', 4)):
			comp.store('cj_hitc', 0)
			change(comp, hit_span(comp))
			return
		comp.store('cj_hitc', c)
	if by(comp, 'Jumptrigger', 'hit'):
		k = nlanes(comp)
		if k > 1 and pv(comp, 'Jumpsync', 'together') == 'independent':
			jump_lane(comp, random.randint(1, k))
		else:
			for j in range(1, k + 1):
				jump_lane(comp, j)


def rescan(comp):
	"""Relee la carpeta; el Folder DAT tiene el resultado al frame siguiente."""
	f = comp.op('folder')
	if f is not None and comp.par.Folder.eval():  # sin carpeta no se toca (aviso "folder not found")
		f.par.refreshpulse.pulse()
	run("args[0].op('util').module.init(args[0])", comp, delayFrames=1)


def next_in(comp):
	"""Beats que faltan para el próximo clip."""
	ve = float(comp.par.Videoevery.eval())
	b = beats(comp)
	return int(-(-(ve - (b % ve)) // 1))


def by_hits(comp):
	"""El clip cambia solo por golpes (Clip Trigger = Audio Hit con Audio on)."""
	return audio_on(comp) and pv(comp, 'Cliptrigger', 'beats') == 'hit'


def phase(comp):
	"""0..1 hacia el próximo clip (franja del panel): por beats o por golpes."""
	if by_hits(comp):
		return comp.fetch('cj_hitc', 0, search=False) / float(max(int(pv(comp, 'Cliphits', 4)), 1))
	ve = float(comp.par.Videoevery.eval())
	return (beats(comp) % ve) / ve


def label(comp):
	n = nlanes(comp)
	name = os.path.basename(cur(comp, 1)) or '(no clip: set Folder)'
	extra = ('  (+%d outputs)' % (n - 1)) if n > 1 else ''
	if by_hits(comp):
		left = max(int(pv(comp, 'Cliphits', 4)) - comp.fetch('cj_hitc', 0, search=False), 1)
		nxt = 'next clip in %d hits' % left
	else:
		nxt = 'next clip in %d beats' % next_in(comp)
	if in_break(comp):
		nxt = 'BREAK (paused)  ·  ' + nxt
	return name + extra + chr(10) + nxt + '  ·  %d files' % count(comp)
'''
u = comp.op('util')
u.text = UTIL

pe = comp.op('param_exec')
setpar(pe, 'pars', 'Folder Next Rescan Outputs Unique')
pe.text = '''def onValueChange(par, prev):
	u = op('util').module
	if par.name == 'Folder':
		u.rescan(parent())
	elif par.name in ('Outputs', 'Unique'):
		u.sync(parent())
	return

def onValuesChanged(changes):
	return

def onPulse(par):
	u = op('util').module
	if par.name == 'Next':
		u.change(parent())
	elif par.name == 'Rescan':
		u.rescan(parent())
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
pe.cook(force=True)                              # sin un primer cook no avisa de los cambios hechos justo después
setpar(comp.op('exec_clock'), 'channel', 'vstep jstep beat')   # beat: indicador In Break (Python 1 vez por beat)

# ---------------------------------------------------------------------------
# 3. Vías: Movie File In y Switch a vacío
# ---------------------------------------------------------------------------
P = 'parent().par.'
bl = comp.op('blank')
for k in range(1, MAXL + 1):
	mn = 'movie' + ('' if k == 1 else str(k))
	if k > 1:
		m = make(moviefileinTOP, mn, -175 * (k - 1), -300)
		setpar(m, 'play', True)
		setexpr(m, 'speed', P + 'Playspeed')
		setpar(m, 'cuepointunit', 'fraction')
	sn = 'src' + ('' if k == 1 else str(k))
	sw = comp.op('src') if k == 1 else make(switchTOP, sn, -175 * (k - 1), -600)
	connect(sw, 0, comp.op(mn))
	connect(sw, 1, bl)
	setexpr(sw, 'index', "0 if (%sOutputs >= %d and op('%s').par.file.eval()) else 1" % (P, k, mn))

rs = comp.op('rand_state')
cols = ['name'] + ['v%d' % k for k in range(1, MAXL + 1)]
if [rs[0, c].val for c in range(rs.numCols)] != cols:
	old = {}
	for r in range(1, rs.numRows):
		old[rs[r, 0].val] = rs[r, 1].val if rs.numCols > 1 else 0          # columna 'v' de la 1.0 → v1
	rs.clear()
	rs.appendRow(cols)
	for key in ('rot', 'posx', 'posy', 'scale', 'flip'):
		rs.appendRow([key, old.get(key, 0)] + [0] * (MAXL - 1))
rd = make(dattoCHOP, 'rand_chop', 200, -750)
setpar(rd, 'dat', 'rand_state')
setpar(rd, 'output', 'chanperrow')
setpar(rd, 'firstrow', 'names')
setpar(rd, 'firstcolumn', 'names')
rt = make(choptoTOP, 'rand_tex', 400, -750)
setpar(rt, 'chop', 'rand_chop')
setpar(rt, 'dataformat', 'r')
setpar(rt, 'format', 'rgba32float')

# ---------------------------------------------------------------------------
# 4. Un GLSL para todas las vías
# ---------------------------------------------------------------------------
SHADER = '''// clipjumpGEN: encaje al lienzo + transform + extend del clip de cada vía, sobre el fondo (como mediaGEN).
// Vía k (0..5): entrada k; color buffer k (vía 0 = out1, como en 1.0.0). Entrada 6 = azar por vía (rand_tex
// 6 × 5: columna = vía, filas = giro (grados), posición x, y, escala (suma), flip X).
uniform vec4 uA;      // scale, giro (rad), posición x, y (normalizado: 0 = centro, 1 = borde)
uniform vec4 uB;      // fit (0 fill, 1 fit, 2 fit outside, 3 native), extend (0 zero, 1 hold, 2 repeat, 3 mirror), flip x, flip y
uniform vec4 uBg;     // fondo RGBA (recto)
uniform vec4 uAnim;   // spin (rad), scroll x, y (imágenes), pulso de escala (suma)
uniform vec4 uN;      // x = nº de vías activas

layout(location = 0) out vec4 fragColor;
layout(location = 1) out vec4 fragColor1;
layout(location = 2) out vec4 fragColor2;
layout(location = 3) out vec4 fragColor3;
layout(location = 4) out vec4 fragColor4;
layout(location = 5) out vec4 fragColor5;

vec2 InRes(int i)
{
	if (i == 0) return uTD2DInfos[0].res.zw;
	if (i == 1) return uTD2DInfos[1].res.zw;
	if (i == 2) return uTD2DInfos[2].res.zw;
	if (i == 3) return uTD2DInfos[3].res.zw;
	if (i == 4) return uTD2DInfos[4].res.zw;
	return uTD2DInfos[5].res.zw;
}
vec4 InTex(int i, vec2 uv)
{
	if (i == 0) return texture(sTD2DInputs[0], uv);
	if (i == 1) return texture(sTD2DInputs[1], uv);
	if (i == 2) return texture(sTD2DInputs[2], uv);
	if (i == 3) return texture(sTD2DInputs[3], uv);
	if (i == 4) return texture(sTD2DInputs[4], uv);
	return texture(sTD2DInputs[5], uv);
}
float R(int i, int row) { return texelFetch(sTD2DInputs[6], ivec2(i, row), 0).r; }

vec4 Clip(int i, vec2 pc, vec2 res)
{
	vec2 I = max(InRes(i), vec2(1.0));
	int fit = int(uB.x + 0.5);
	vec2 S;                                                  // tamaño encajado en el lienzo (px)
	if (fit == 0)      S = res;
	else if (fit == 1) S = I * min(res.x / I.x, res.y / I.y);
	else if (fit == 2) S = I * max(res.x / I.x, res.y / I.y);
	else               S = I;
	float sc = max((uA.x + R(i, 3)) * (1.0 + uAnim.w), 0.001);
	float rot = uA.y + R(i, 0) * 0.01745329 + uAnim.x;
	vec2 q = pc - (uA.zw + vec2(R(i, 1), R(i, 2))) * 0.5 * res;
	float cs = cos(rot), sn = sin(rot);
	vec2 local = vec2(cs * q.x + sn * q.y, -sn * q.x + cs * q.y) / sc;   // transform inverso
	vec2 uv = local / S + 0.5 - uAnim.yz;
	if ((uB.z > 0.5) != (R(i, 4) > 0.5)) uv.x = 1.0 - uv.x;
	if (uB.w > 0.5) uv.y = 1.0 - uv.y;
	int ext = int(uB.y + 0.5);
	float m = 1.0;
	if (ext == 0) {                                          // fuera = fondo, borde antialiasado (½ px)
		vec2 d = min(uv, 1.0 - uv) * S * sc;
		m = clamp(min(d.x, d.y) + 0.5, 0.0, 1.0);
		if (m <= 0.0) return vec4(0.0);
		uv = clamp(uv, 0.0, 1.0);
	}
	else if (ext == 1) uv = clamp(uv, 0.0, 1.0);
	else if (ext == 2) uv = fract(uv);
	else               uv = 1.0 - abs(mod(uv, 2.0) - 1.0);
	return InTex(i, uv) * m;
}

vec4 Lane(int k, vec2 pc, vec2 res)
{
	vec4 c = Clip(k, pc, res);
	vec4 bg = vec4(uBg.rgb * uBg.a, uBg.a);
	return TDOutputSwizzle(c + bg * (1.0 - c.a));
}

void main()
{
	vec2 res = uTDOutputInfo.res.zw;
	vec2 pc = (vUV.st - 0.5) * res;
	int n = int(uN.x + 0.5);
	fragColor = Lane(0, pc, res);
	if (n > 1) fragColor1 = Lane(1, pc, res);
	if (n > 2) fragColor2 = Lane(2, pc, res);
	if (n > 3) fragColor3 = Lane(3, pc, res);
	if (n > 4) fragColor4 = Lane(4, pc, res);
	if (n > 5) fragColor5 = Lane(5, pc, res);
}
'''
gd = make(textDAT, 'glsl_clip_shader', 200, -205)
gd.par.language = 'glsl'
gd.text = SHADER
og = comp.op('glsl_clip')
if og is not None and og.OPType != 'glslmultiTOP':
	gd.dock = None                                # que no se lleve el shader al destruir el GLSL TOP de build1
g = make(glslmultiTOP, 'glsl_clip', 200, -300)   # GLSL Multi: 7 entradas (el GLSL TOP admite 3)
gd.dock = g
for d in list(g.docked):
	if d is not gd:
		d.destroy()
setpar(g, 'pixeldat', 'glsl_clip_shader')
setpar(g, 'computedat', '')
setpar(g, 'outputresolution', 'custom')
setexpr(g, 'resolutionw', "op('util').module.size(parent())[0]")
setexpr(g, 'resolutionh', "op('util').module.size(parent())[1]")
setpar(g, 'format', 'rgba8fixed')
setexpr(g, 'numcolorbufs', P + 'Outputs')
srcs = [comp.op('src' + ('' if k == 1 else str(k))) for k in range(1, MAXL + 1)] + [rt]
if [ic.connections[0].owner if ic.connections else None for ic in g.inputConnectors][:len(srcs)] != srcs:
	for ic in reversed(list(g.inputConnectors)):     # entradas en orden (#290)
		ic.disconnect()
	for i, s in enumerate(srcs):
		g.inputConnectors[i].connect(s)

def ix(names, par):
	return '%r.index(%s%s.eval())' % (names, P, par)    # menús por .eval() + índice

B = "op('null_beats')[0].eval()"
unis = [('uA', (P + 'Scale', P + 'Rotate * 0.01745329', P + 'Posx', P + 'Posy')),
		('uB', (ix(['fill', 'fit', 'fitoutside', 'native'], 'Fit'), ix(['zero', 'hold', 'repeat', 'mirror'], 'Extend'),
				'float(%sFlipx)' % P, 'float(%sFlipy)' % P)),
		('uBg', (P + 'Backgroundr', P + 'Backgroundg', P + 'Backgroundb', P + 'Backgrounda')),
		# beats envueltos antes del shader (float32 pierde precisión con beats grandes, #169)
		('uAnim', ("((%sSpin * %s) %% 360) * 0.01745329" % (P, B), "(%sScrollx * %s) %% 2" % (P, B),
				   "(%sScrolly * %s) %% 2" % (P, B), "%sPulse * (1 - (%s * %sPulserate) %% 1) ** 2" % (P, B, P))),
		('uN', (P + 'Outputs',))]
g.seq.vec.numBlocks = len(unis)
for n, (uname, exprs) in enumerate(unis):
	setpar(g, 'vec%dname' % n, uname)
	for cn in 'xyzw':
		pv = getattr(g.par, 'vec%dvalue%s' % (n, cn))
		pv.mode = ParMode.CONSTANT
		pv.val = 0
	for cn, e in zip('xyzw', exprs):
		setexpr(g, 'vec%dvalue%s' % (n, cn), e)
connect(comp.op('null_out'), 0, g)

# salidas 2..6: Render Select del buffer k − 1 detrás de un Switch (blank si la vía no está activa: no cocina)
ob = make(constantTOP, 'out_blank', 1400, -150)
setpar(ob, 'outputresolution', 'custom')
setpar(ob, 'resolutionw', 16)
setpar(ob, 'resolutionh', 16)
for ch in ('colorr', 'colorg', 'colorb', 'alpha'):
	setpar(ob, ch, 0)
for k in range(2, MAXL + 1):
	y = -300 - (k - 1) * 150
	rsel = make(renderselectTOP, 'out_sel%d' % k, 1225, y)
	setpar(rsel, 'top', 'glsl_clip')
	if getattr(rsel.par, 'bufferindex', None) is not None:
		setpar(rsel, 'bufferindex', k - 1)
	else:
		setpar(rsel, 'colorbufindex', k - 1)
	sw = make(switchTOP, 'out_sw%d' % k, 1400, y)
	connect(sw, 0, ob)
	connect(sw, 1, rsel)
	setexpr(sw, 'index', '1 if %sOutputs >= %d else 0' % (P, k))
	o = make(outTOP, 'out%d' % k, 1575, y)
	connect(o, 0, sw)
	o.par.label = 'Clip %d' % k

# ---------------------------------------------------------------------------
# 5. Audio común (audiomod.install, solo la página Audio): in1 (o un audioCTRL sin cable) → red am_* → golpes
#    → audiomod.on_hit → util.on_hit_extra
# ---------------------------------------------------------------------------
U = "op('util').module."
i1 = make(inCHOP, 'in1', -600, 950)
i1.par.label = 'audio'
OLD_AUDIO = ['audio_select', 'audio_mono', 'audio_lowpass', 'audio_band', 'audio_rms', 'audio_gain', 'null_audio',
			 'audio_level', 'audio_lag', 'null_level', 'hit_sub', 'hit_logic', 'null_hit', 'exec_hit']
am.install(comp, {'modulate': False, 'input': 'in1', 'pos': (-600, 950), 'legacy_ops': OLD_AUDIO,
				  'audio_extra': ['Breakpause', 'Breaktime', 'Breakwhat', 'Breakdrop', 'Inbreak']})
comp.unstore('cj_hits')                       # golpes de la 1.2 (ahora los cuenta audiomod)

# panel: la franja naranja avanza por beats o por golpes
pb = comp.op('panel_bg')
if pb is not None:
	setexpr(pb, 'vec0valuey', U + 'phase(parent())')

u.module.init(comp)
print('build3: hecho')
