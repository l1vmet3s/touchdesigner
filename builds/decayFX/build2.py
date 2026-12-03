# decayFX — build2: Dust, Glitch, tempo y audio (fase 2)
# Ejecutar DENTRO del COMP después de build1 (Text DAT build2 → Run Script). Idempotente; conserva el panel.
#
#   decay → dust (granos de dust_grains que derivan aguas abajo y dejan huecos) → dust_sw
#         → glitch (separación RGB + líneas desplazadas, por zonas rotas) → glitch_sw → null_fx
#   Decay efectivo (util.decay_eff) = Decay (o su Modulate) + ráfaga del golpe → todos los shaders
#   1.2: Audio y Modulate comunes de la librería (Text DAT audiomod = builds/_shared/audiomod_module.py, bloque
#        AUDIOMOD): bandas Low / Mid / High / Full desde in2 o desde un audioCTRL del proyecto, 6 slots de Modulate;
#        los pars modulados se leen por audiomod.val() solo mientras un slot los lleva (route)
#   Reroll (util.salt): nueva colocación de chorreones / bloques / polvo cada N beats o en cada golpe
#   Reloj: libclock (Sync = Timeline) / beat_speed (Manual / Free) → null_beats · audio: audiomod (red am_*)
#   1.1: Show Mask (mask_view → mask_sw) y dirección libre: in1 → warp_in (lienzo de línea: Angle / Radial / Circular)
#        → line_src (Switch: in1 con Down / Up / Left / Right) → todo el motor → glitch_sw → unwarp → unwarp_sw → mask_sw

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

def connect(dst, idx, src):
	ic = dst.inputConnectors[idx]
	if ic.connections and ic.connections[0].owner != src:
		ic.disconnect()
	if not ic.connections:
		ic.connect(src)

def num(page, name, label, default, lo, hi, clamp=(True, True)):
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

def when(names, expr):
	for n in names:
		try:
			comp.par[n].enableExpr = expr
		except Exception as e:
			print('build2: AVISO, enableExpr %s:' % n, e)

FREE = (False, False)
EVERY = (['0', '0.25', '0.5', '1', '2', '4', '8', '16'], ['Off', '1/4', '1/2', '1', '2', '4', '8', '16'])

# ---------------------------------------------------------------------------
# 1. Parámetros
# ---------------------------------------------------------------------------
PAGES = ('Dust', 'Glitch', 'Tempo')              # Audio y Modulate: audiomod.install (no destruye páginas)
saved = {}
for pg in comp.customPages:
	if pg.name in PAGES:
		for p in pg.pars:
			if not p.readOnly and p.style not in ('Pulse', 'Momentary'):
				saved[p.name] = (p.mode, p.expr, p.val)
for pg in list(comp.customPages):
	if pg.name in PAGES:
		pg.destroy()

pg = comp.appendCustomPage('Dust')
num(pg, 'Dustamount', 'Dust Amount', 0.6, 0.0, 1.0)
num(pg, 'Dustsize', 'Grain Size (px)', 3.0, 1.0, 16.0, (True, False))
num(pg, 'Dustdrift', 'Drift (px)', 80.0, 0.0, 300.0, (True, False))
num(pg, 'Dustspread', 'Spread', 0.35, 0.0, 1.0)
num(pg, 'Dustfade', 'Fade / Shrink', 0.5, 0.0, 1.0)
pmenu(pg, 'Dusthole', 'Holes Show', ['transparent', 'black', 'dim'], ['Transparent', 'Black', 'Original (dim)'], 'transparent')
num(pg, 'Dustdim', 'Dim', 0.2, 0.0, 1.0)
when(('Dustdim',), "me.par.Dusthole == 'dim'")

pg = comp.appendCustomPage('Glitch')
num(pg, 'Glitchamount', 'Glitch Amount', 0.3, 0.0, 1.0)
num(pg, 'Rgbsplit', 'RGB Split (px)', 6.0, 0.0, 40.0, (True, False))
num(pg, 'Jitter', 'Line Jitter (px)', 24.0, 0.0, 200.0, (True, False))
num(pg, 'Jitterlines', 'Line Chance', 0.3, 0.0, 1.0)
num(pg, 'Lineheight', 'Line Height (px)', 4.0, 1.0, 64.0, (True, False))

pg = comp.appendCustomPage('Tempo')
pmenu(pg, 'Sync', 'Tempo Sync', ['timeline', 'manual', 'free'], ['Timeline Tempo', 'Manual BPM', 'Free (1 beat = 1 s)'], 'timeline')
num(pg, 'Bpm', 'Manual BPM', 124.0, 40.0, 200.0, (True, False))
pg.appendPulse('Resync', label='Resync (beat = now)')
p = pmenu(pg, 'Rerollevery', 'Reroll Every (beats)', EVERY[0], EVERY[1], '0')
p.startSection = True
pg.appendPulse('Reroll', label='Reroll')
when(('Bpm',), "me.par.Sync == 'manual'")

# audio y Modulate comunes (1.2): el módulo audiomod va en su Text DAT antes de crear los pars propios de Audio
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
amd = make(textDAT, 'audiomod', -100, 300)
amd.par.language = 'python'
amd.text = AUDIOMOD
am = amd.module
# pars propios de decayFX en la página Audio (las acciones del golpe); install los coloca tras Hit Level
pg = am._page(comp, 'Audio')
am._num(pg, 'Hitburst', 'Hit → Decay Burst', 0.0, 0.0, 1.0)
am._num(pg, 'Burstlength', 'Burst Length (s)', 0.4, 0.02, 4.0, (True, False))
am._toggle(pg, 'Rerollonhit', 'Reroll on Hit', False)
when(('Hitburst', 'Burstlength', 'Rerollonhit'), 'me.par.Audio')

# Modulate: destinos (key = nombre del par en minúsculas) y Target por defecto de los 6 slots
MOD_T = [('decay', 'Decay', 'Decay'), ('flowangle', 'Flow Angle', 'Flowangle'), ('edge', 'Edge Width', 'Edge'),
		 ('sortamount', 'Sort Amount', 'Sortamount'), ('sortlow', 'Sort Range Low', 'Sortlow'),
		 ('sorthigh', 'Sort Range High', 'Sorthigh'), ('affectlow', 'Affect Luma Low', 'Affectlow'),
		 ('affecthigh', 'Affect Luma High', 'Affecthigh'), ('tolerance', 'Affect Hue Tolerance', 'Tolerance'),
		 ('dripamount', 'Drip Amount', 'Dripamount'), ('driplength', 'Drip Max Length', 'Driplength'),
		 ('blockamount', 'Block Amount', 'Blockamount'), ('blocksize', 'Block Size', 'Blocksize'),
		 ('dustamount', 'Dust Amount', 'Dustamount'), ('dustdrift', 'Dust Drift', 'Dustdrift'),
		 ('glitchamount', 'Glitch Amount', 'Glitchamount'), ('rgbsplit', 'RGB Split', 'Rgbsplit')]
MOD_DEF = ['decay', 'flowangle', 'sortlow', 'glitchamount', 'dripamount', 'dustamount']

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

try:
	comp.sortCustomPages(*[n for n in ('Decay', 'Affect', 'Sort', 'Drip', 'Blocks', 'Dust', 'Glitch', 'Tempo', 'Audio', 'Modulate', 'FX', 'About')
						   if n in [x.name for x in comp.customPages]])
except Exception as e:
	print('build2: AVISO, no pude ordenar páginas:', e)
print('build2: parámetros OK')

# ---------------------------------------------------------------------------
# 2. util: Decay efectivo, Reroll, reloj y audio
# ---------------------------------------------------------------------------
UTIL = '''# util: Decay efectivo (fader o su Modulate + ráfaga), Modulate, sal del Reroll, reloj y golpes de audio.
import math
import re
STATE = {}


def state(comp):
	return STATE.setdefault(comp.path, {})


def tempo(comp):
	p = comp.par
	mode = p.Sync.eval()
	if mode == 'manual':
		return max(p.Bpm.eval(), 1.0)
	if mode == 'free':
		return 60.0
	try:
		return float(op('/local/time').par.tempo.eval())
	except Exception:
		return 120.0


def bps(comp):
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


# ---- audio y Modulate (1.2): el módulo común audiomod (builds/_shared/audiomod_module.py) ----
def am(comp):
	return comp.op('audiomod').module


def val(comp, name):
	"""El par tal cual, o su Modulate (lo resuelve audiomod)."""
	return am(comp).val(comp, name)


def angle_moving(comp):
	"""Flow Angle modulado de forma continua: el lienzo de Angle se fija (la diagonal) como con Spin."""
	src = am(comp).mod_src(comp, 'Flowangle')
	return src in ('low', 'mid', 'high', 'full', 'lfo', 'ramp', 'pulse') or (src == 'random' and comp.par.Modglide.eval() > 0.0)


def burst(comp):
	p = comp.par
	a = p.Hitburst.eval() if p.Audio.eval() else 0.0
	if a <= 0.0:
		return 0.0
	t = am(comp).hit_age(comp)
	return a * max(0.0, 1.0 - t / max(p.Burstlength.eval(), 0.01))


def decay_eff(comp):
	"""El fader (o su Modulate) + ráfaga del golpe (0..1). Lo leen todos los shaders."""
	return min(max(val(comp, 'Decay') + burst(comp), 0.0), 1.0)


def salt(comp):
	"""Reroll: cambia la colocación de chorreones, bloques, polvo y líneas (no el Pattern)."""
	p = comp.par
	s = int(comp.op('reroll')['n'].eval())
	ev = float(p.Rerollevery.eval())
	if ev > 0:
		s += int(beats(comp) // ev)
	if p.Audio.eval() and p.Rerollonhit.eval():
		s += int(comp.op('hit')['n'].eval())
	return float(s % 100000)


# ---- dirección libre (1.1): lienzo de línea para Angle / Radial / Circular ----
WARP_MODES = {'angle': 1, 'radial': 2, 'radialin': 2, 'circular': 3, 'circularcw': 3}


def warp_mode(comp):
	"""0 = Down / Up / Left / Right (sin lienzo), 1 Angle, 2 Radial, 3 Circular."""
	return WARP_MODES.get(comp.par.Direction.eval(), 0)


def warp_rev(comp):
	return 1.0 if comp.par.Direction.eval() in ('radialin', 'circularcw') else 0.0


def _hash01(k, salt, seed):
	x = (int(k) * 2654435761 + salt * 2246822519 + int(seed) * 3266489917 + 374761393) & 0xffffffff
	x ^= x >> 16
	x = (x * 0x7feb352d) & 0xffffffff
	x ^= x >> 15
	x = (x * 0x846ca68b) & 0xffffffff
	x ^= x >> 16
	return x / 4294967296.0


def jump_index(comp):
	"""Nº de salto: beats // Every (Beat), golpes del audio (Audio Hit) o los dos sumados. Audio Hit sin audio
	(Audio Off) va por beats para que nunca se quede quieto. None = sin saltos."""
	p = comp.par
	mode = p.Flowjump.eval()
	if mode == 'off' or not warp_mode(comp):
		return None
	hit = mode in ('hit', 'both') and p.Audio.eval()
	k = 0
	if mode in ('beat', 'both') or not hit:
		k += int(beats(comp) // max(float(p.Flowjumpevery.eval()), 0.0625))
	if hit:
		k += int(comp.op('hit')['n'].eval())
	return k


def jump_offset(comp):
	"""Grados que suma el salto actual. Cycle 4 / 8: en orden (+90 / +45 cada salto); Any / 4 / 8 Directions: al
	azar (con No Repeat, nunca la misma dirección dos veces seguidas: en Any, al menos 30° de diferencia)."""
	k = jump_index(comp)
	if k is None:
		return 0.0
	p = comp.par
	to = p.Flowjumpto.eval()
	if to in ('cycle4', 'cycle8'):
		n = 4 if to == 'cycle4' else 8
		return (k % n) * 360.0 / n
	s = state(comp)
	nr = bool(p.Flownorepeat.eval())
	key = (k, to, int(p.Seed.eval()), nr)
	if s.get('jump_key') == key:
		return s['jump_ang']
	prev = s.get('jump_ang')
	r = _hash01(k, 83, p.Seed.eval())
	if to == 'any':
		a = (prev + 30.0 + r * 300.0) % 360.0 if (nr and prev is not None) else r * 360.0
	else:
		n = 4 if to == 'four' else 8
		step = 360.0 / n
		if nr and prev is not None:
			c = (int(round(prev / step)) + 1 + int(r * (n - 1))) % n
		else:
			c = int(r * n) % n
		a = c * step
	s['jump_key'] = key
	s['jump_ang'] = a
	return a


def flow_angle(comp):
	"""Grados: Flow Angle + salto (Jump) + Spin × beats (envuelto; los beats y los golpes solo se leen con la
	opción activa y un modo libre)."""
	p = comp.par
	a = val(comp, 'Flowangle') + jump_offset(comp)
	sp = p.Flowspin.eval()
	if sp and warp_mode(comp):
		a += sp * beats(comp)
	return a % 360.0


def img_size(comp):
	i = comp.op('in1')
	return (max(i.width, 1), max(i.height, 1)) if i is not None else (1280, 720)


def warp_geom(comp):
	"""(radio máx. px, centro x, y px, lienzo ideal Lw, Lh). Angle girando: lienzo fijo (la diagonal) para que
	la textura no cambie de tamaño cada frame; quieto, la caja exacta de la imagen girada."""
	m = warp_mode(comp)
	W, H = img_size(comp)
	p = comp.par
	cx, cy = p.Flowcenter1.eval() * W, p.Flowcenter2.eval() * H
	R = max(math.hypot(x - cx, y - cy) for x in (0, W) for y in (0, H))
	if m == 1:
		if p.Flowspin.eval() or angle_moving(comp):
			D = math.hypot(W, H)
			L = (D, D)
		else:
			a = math.radians(flow_angle(comp))
			c, s = abs(math.cos(a)), abs(math.sin(a))
			L = (W * c + H * s, W * s + H * c)
	elif m == 2:
		L = (R, 2.0 * math.pi * R)
	elif m == 3:
		L = (2.0 * math.pi * R, R)
	else:
		L = (W, H)
	return R, cx, cy, max(1, math.ceil(L[0] - 1e-3)), max(1, math.ceil(L[1] - 1e-3))


def line_size(comp, axis):
	"""Tamaño real del lienzo: el ideal, como mucho max(1280, lado de la imagen) por eje (licencia no comercial:
	ningún TOP pasa de 1280) y 2048 de largo (las líneas del sort caben en su memoria compartida)."""
	g = warp_geom(comp)
	cap = max(1280, *img_size(comp))
	if axis == 0:
		return int(min(g[3], cap, 2048))
	return int(min(g[4], cap))


def warp_u(comp, k):
	"""Componentes de uWarp / uWarp2 / uWarp3 (k = 0..9)."""
	m = warp_mode(comp)
	if m == 0:
		return 0.0
	if k == 0:
		return float(m)
	if k == 1:
		return math.radians(flow_angle(comp))
	if k == 2:
		return warp_rev(comp)
	if k == 8:
		return float(img_size(comp)[0])
	if k == 9:
		return float(img_size(comp)[1])
	g = warp_geom(comp)
	return float({3: g[0], 4: g[1], 5: g[2], 6: g[3], 7: g[4]}[k])


def grain_res(comp, axis):
	"""Tamaño de la textura de granos: (a lo largo, a través) del flujo en granos (en el lienzo de línea)."""
	i = comp.op('line_src') or comp.op('in1')
	w, h = (i.width, i.height) if i is not None else (1280, 720)
	along, across = (h, w) if comp.par.Direction.eval() in ('down', 'up') else (w, h)
	g = max(int(comp.par.Dustsize.eval()), 1)
	return max(1, -(-(along if axis == 0 else across) // g))


def reroll(comp):
	c = comp.op('reroll')                          # Constant CHOP: la expresión de los uniforms depende de él
	c.par.const0value = (int(c.par.const0value.eval()) + 1) % 100000
'''
u = make(textDAT, 'util', -625, 300)
u.par.language = 'python'
u.text = UTIL

PE = '''# param_exec: Resync y Reroll (Modulate y audioCTRL: am_param_exec de audiomod)
def onPulse(par):
	u = op('util').module
	if par.name == 'Resync':
		u.resync(par.owner)
	elif par.name == 'Reroll':
		u.reroll(par.owner)
	return

def onValueChange(par, prev):
	return
'''
pe = make(parameterexecuteDAT, 'param_exec', -450, 300)
pe.text = PE
setpar(pe, 'op', '..')
setpar(pe, 'pars', 'Resync Reroll')
setpar(pe, 'onpulse', True)
setpar(pe, 'valuechange', False)

# ---------------------------------------------------------------------------
# 3. Reloj (libclock / Speed CHOP) y audio (in2)
# ---------------------------------------------------------------------------
P = 'parent().par.'
U = "op('util').module."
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
lcd = make(textDAT, 'libclock', -275, 300)
lcd.par.language = 'python'
lcd.text = LIBCLOCK
br = make(constantCHOP, 'beat_rate', -800, 600)
setpar(br, 'const0name', 'rate')
setexpr(br, 'const0value', U + 'bps(parent())')
bs = make(speedCHOP, 'beat_speed', -625, 600)
connect(bs, 0, br)
bl = make(constantCHOP, 'beat_lib', -800, 500)
setpar(bl, 'const0name', 'rate')
setexpr(bl, 'const0value', "op('libclock').module.held(parent(), True)")
bw = make(switchCHOP, 'beat_src', -450, 600)
connect(bw, 0, bs)
connect(bw, 1, bl)
setexpr(bw, 'index', "1 if %sSync.eval() == 'timeline' else 0" % P)
nb = make(nullCHOP, 'null_beats', -275, 600)
connect(nb, 0, bw)

i2 = make(inCHOP, 'in2', -800, 800)             # audio (in2): lo lee la red am_* de audiomod
i2.par.label = 'audio'
rr = make(constantCHOP, 'reroll', 75, 1300)       # nº de Reroll manuales (lo escribe util.reroll)
setpar(rr, 'const0name', 'n')

# ---------------------------------------------------------------------------
# 4. Shader principal: la sal del Reroll (re-ejecutable: vuelve al texto de build1 antes de cambiarlo)
# ---------------------------------------------------------------------------
B0, B1 = '// <<fase2', '// fase2>>'
SEED1 = 'uint seed = uint(uSeed.x);'
SEED2 = 'uint seed = uint(uSeed.x) + uint(uSeed.z) * 7919u;   // fase 2: Reroll'
dp = comp.op('decay_pixel')
t = dp.text
if B0 in t:                                       # versión de prueba anterior con el polvo dentro
	t = t[:t.index(B0)] + t[t.index(B1) + len(B1) + 1:]
	t = t.replace('\tcol = DustLayer(l, col, seed);                     // fase 2\n', '')
t = t.replace(SEED2, SEED1)
assert SEED1 in t, 'build2: el shader de build1 no tiene el punto de enganche'
dp.text = t.replace(SEED1, SEED2)
COMMON = t[t.index('\n') + 1:t.index('// decay: Blocks')]    # el texto común de build1
# solo el lienzo de línea (1.1): uniforms uWarp* y sus funciones, para warp_in / unwarp / dust
c0 = COMMON
WARPTXT = (''.join(l + chr(10) for l in c0.split(chr(10)) if l.startswith('uniform vec4 uWarp') or l.startswith('                       //   y'))
		   + c0[c0.index('// Lienzo de línea (1.1)'):c0.index('bool InImg')])

LINE = '''ivec2 RES;
int DIR;
// coordenadas de línea (como en decay): s a lo largo del flujo, c a través
ivec2 ToLine(ivec2 p)
{
	if (DIR == 0) return ivec2(RES.y - 1 - p.y, p.x);
	if (DIR == 1) return ivec2(p.y, p.x);
	if (DIR == 2) return ivec2(RES.x - 1 - p.x, p.y);
	return ivec2(p.x, p.y);
}
ivec2 FromLine(ivec2 l)
{
	if (DIR == 0) return ivec2(l.y, RES.y - 1 - l.x);
	if (DIR == 1) return ivec2(l.y, l.x);
	if (DIR == 2) return ivec2(RES.x - 1 - l.x, l.y);
	return l;
}
'''

# ---------------------------------------------------------------------------
# 5. Dust: granos (un texel por grano, en coordenadas de línea) y la pasada que los dibuja
# ---------------------------------------------------------------------------
GRAINS = '#define PATTEX sTD2DInputs[1]' + chr(10) + COMMON + '''
// dust_grains: un texel por grano (G × G px, coordenadas de línea). Entradas: 0 = in1, 1 = mapa del Pattern.
// Suelto si su cantidad local supera su sorteo; entonces x = deriva (px, a lo largo), y = deriva a través,
// z = radio (encoge al soltarse), w = brillo. Quieto: x = −1.
uniform vec4 uDust;    // x peso, y tamaño del grano (px), z deriva máx. (px), w dispersión
uniform vec4 uDust2;   // x desvanecer / encoger
out vec4 fragColor;
''' + LINE + '''
void main()
{
	RES = ivec2(uTD2DInfos[0].res.zw);
	DIR = int(uSeed.y + 0.5);
	uint seed = uint(uSeed.x) + uint(uSeed.z) * 7919u;
	int G = max(int(uDust.y), 1);
	ivec2 q = ivec2(gl_FragCoord.xy);
	ivec2 p = clamp(FromLine(q * G + G / 2), ivec2(0), RES - 1);
	vec2 uv = (vec2(p) + 0.5) / vec2(RES);
	vec4 c0 = texelFetch(sTD2DInputs[0], p, 0);
	float a = Amount(PatternD(uv, vec2(RES), Luma(c0), H2(q, seed + 211u)), uDust.x) * MaskV(c0);
	if (a <= H2(q, seed + 201u))
	{
		fragColor = vec4(-1.0, 0.0, 0.0, 0.0);
		return;
	}
	float dist = a * uDust.z * (0.3 + 0.7 * H2(q, seed + 203u));
	float across = (H2(q, seed + 207u) - 0.5) * 2.0 * uDust.w * dist;
	fragColor = vec4(dist, across, float(G) * 0.5 * (1.0 - uDust2.x * a * 0.8), 1.0 - uDust2.x * a * 0.7);
}
'''
DUST = WARPTXT + '''// dust: la imagen se deshace en granos que derivan en el sentido del flujo; donde estaba un grano suelto
// queda un hueco. Busca qué grano de aguas arriba aterriza en el píxel. Entradas: 0 = resultado de decay,
// 1 = dust_grains, 2 = in1 (huecos "Original (dim)").
uniform vec4 uSeed;
uniform vec4 uDust;    // x peso, y tamaño del grano (px), z deriva máx. (px), w dispersión
uniform vec4 uDust2;   // x cantidad máx. de la capa (acota la búsqueda), y hueco (0 transparente, 1 negro, 2 original atenuado), z atenuado
out vec4 fragColor;
''' + LINE + '''
void main()
{
	RES = ivec2(uTDOutputInfo.res.zw);
	DIR = int(uSeed.y + 0.5);
	ivec2 p = ivec2(gl_FragCoord.xy);
	if (OffImg(gl_FragCoord.xy / vec2(RES)))                      // esquinas del lienzo que no se ven
	{
		fragColor = TDOutputSwizzle(texelFetch(sTD2DInputs[0], p, 0));
		return;
	}
	ivec2 l = ToLine(p);
	int G = max(int(uDust.y), 1);
	ivec2 gc = l / G;
	ivec2 GR = ivec2(uTD2DInfos[1].res.zw);
	vec4 col = texelFetch(sTD2DInputs[0], p, 0);
	if (texelFetch(sTD2DInputs[1], min(gc, GR - 1), 0).x >= 0.0)      // su grano ya se fue: hueco
	{
		int hm = int(uDust2.y + 0.5);
		col = hm == 0 ? vec4(0.0) : (hm == 1 ? vec4(0.0, 0.0, 0.0, col.a) : texelFetch(sTD2DInputs[2], p, 0) * uDust2.z);
	}
	int K = min(int(uDust2.x * uDust.z / float(G)) + 1, 64);          // deriva máx. = cantidad máx. × Drift
	int DC = uDust.w > 0.0 ? 1 : 0;                                 // sin dispersión, solo su propia fila
	bool WRAP = int(uWarp.x + 0.5) == 3;
	for (int k = 0; k <= K; k++)
	{
		for (int dc = -DC; dc <= DC; dc++)
		{
			ivec2 q = gc - ivec2(k, dc);
			ivec2 qf = q;                                           // el grano que se lee (en Circular, de la vuelta anterior)
			if (WRAP)
				qf.x = q.x - GR.x * int(floor(float(q.x) / float(GR.x)));   // mod con negativos (% no vale)
			else if (q.x < 0)
				continue;
			if (q.y < 0 || q.y >= GR.y)
				continue;
			vec4 g = texelFetch(sTD2DInputs[1], qf, 0);
			if (g.x < 0.0)
				continue;                                           // aún en su sitio
			vec2 dd = abs(vec2(l) - (vec2(q * G + G / 2) + g.xy));
			if (g.z > 0.25 && dd.x <= g.z && dd.y <= g.z)
			{
				ivec2 o = clamp(FromLine(qf * G + G / 2), ivec2(0), RES - 1);
				fragColor = TDOutputSwizzle(texelFetch(sTD2DInputs[0], o, 0) * g.w);   // se apaga al derivar
				return;
			}
		}
	}
	fragColor = TDOutputSwizzle(col);
}
'''

def glsl(name, dat_name, text, x, y, inputs):
	d = make(textDAT, dat_name, x, y + 150)
	d.par.language = 'glsl'
	d.text = text
	top = make(glslTOP, name, x, y)
	cur = [ic.connections[0].owner if ic.connections else None for ic in top.inputConnectors]
	if [c for c in cur if c is not None] and cur[:len(inputs)] != inputs:
		for ic in reversed(list(top.inputConnectors)):     # desconectar todas y conectar en orden (#290)
			ic.disconnect()
	for i, src in enumerate(inputs):
		connect(top, i, src)
	for dd in list(top.docked):
		if dd is not d and dd.name != name + '_info':
			dd.destroy()
	setpar(top, 'pixeldat', dat_name)
	setpar(top, 'computedat', '')
	d.dock = top
	inf = make(infoDAT, name + '_info', x + 175, y + 150)
	setpar(inf, 'op', name)
	inf.dock = top
	return top

dec, inp, npt = comp.op('decay'), comp.op('in1'), comp.op('null_pattern')

# Lienzo de línea (1.1): con Angle / Radial / Circular, la imagen pasa a un lienzo donde el flujo va hacia +x y
# todo el motor trabaja ahí (como con Right); unwarp la devuelve. Down / Up / Left / Right: line_src = in1 (como la 1.0)
WARPIN = WARPTXT + '''
// warp_in: la imagen en el lienzo de línea (lectura del píxel más cercano; fuera de la imagen, el borde repetido
// para que bloques y chorreones junto al borde no arrastren transparente). Entrada: 0 = in1.
out vec4 fragColor;
void main()
{
	vec2 L = uTDOutputInfo.res.zw;
	vec2 lp = (floor(gl_FragCoord.xy) + 0.5) / L * uWarp2.zw;
	ivec2 R = ivec2(uTD2DInfos[0].res.zw);
	ivec2 q = clamp(ivec2(floor(LineToImgPx(lp))), ivec2(0), R - 1);
	fragColor = TDOutputSwizzle(texelFetch(sTD2DInputs[0], q, 0));
}
'''
UNWARP = WARPTXT + '''
// unwarp: del lienzo de línea a la imagen. Donde el lienzo no cambió (igual que warp_in), la imagen original
// exacta: con Decay 0 la salida es la entrada. Entradas: 0 = resultado en el lienzo, 1 = warp_in, 2 = in1.
out vec4 fragColor;
void main()
{
	ivec2 p = ivec2(gl_FragCoord.xy);
	vec2 L = uTD2DInfos[0].res.zw;
	ivec2 q = clamp(ivec2(floor(ImgToLinePx(vec2(p) + 0.5) / uWarp2.zw * L)), ivec2(0), ivec2(L) - 1);
	vec4 a = texelFetch(sTD2DInputs[0], q, 0);
	vec4 b = texelFetch(sTD2DInputs[1], q, 0);
	fragColor = TDOutputSwizzle(all(equal(a, b)) ? texelFetch(sTD2DInputs[2], p, 0) : a);
}
'''
wi = glsl('warp_in', 'warp_in_pixel', WARPIN, -975, -200, [inp])
setpar(wi, 'outputresolution', 'custom')
setexpr(wi, 'resolutionw', U + 'line_size(parent(), 0)')
setexpr(wi, 'resolutionh', U + 'line_size(parent(), 1)')
ls = make(switchTOP, 'line_src', -800, -200)
connect(ls, 0, inp)
connect(ls, 1, wi)
setexpr(ls, 'index', '1 if %swarp_mode(parent()) else 0' % U)

def rewire(top, inputs):
	cur = [ic.connections[0].owner if ic.connections else None for ic in top.inputConnectors]
	if cur[:len(inputs)] != inputs:
		for ic in reversed(list(top.inputConnectors)):     # desconectar todas y conectar en orden (#290)
			ic.disconnect()
		for i, s in enumerate(inputs):
			connect(top, i, s)

rewire(comp.op('sort_in'), [ls])
rewire(comp.op('sort_sw'), [ls, comp.op('null_sort')])
rewire(dec, [ls, comp.op('sort_sw'), npt])
si = comp.op('sort_in')
setexpr(si, 'resolutionw', "max(1, op('line_src').width // int(%sSortres.eval()))" % P)
setexpr(si, 'resolutionh', "max(1, op('line_src').height // int(%sSortres.eval()))" % P)
pt = comp.op('pattern')
setexpr(pt, 'resolutionw', "max(4, op('line_src').width // 4)")
setexpr(pt, 'resolutionh', "max(4, op('line_src').height // 4)")
gr = glsl('dust_grains', 'dust_grains_pixel', GRAINS, 75, -400, [ls, npt])
setpar(gr, 'outputresolution', 'custom')
setexpr(gr, 'resolutionw', U + 'grain_res(parent(), 0)')
setexpr(gr, 'resolutionh', U + 'grain_res(parent(), 1)')
setpar(gr, 'format', 'rgba16float')
du = glsl('dust', 'dust_pixel', DUST, 250, -200, [dec, gr, ls])
dsw = make(switchTOP, 'dust_sw', 425, -200)
connect(dsw, 0, dec)
connect(dsw, 1, du)
setexpr(dsw, 'index', "1 if %sDustamount > 0 and %sdecay_eff(parent()) > 0 else 0" % (P, U))

# ---------------------------------------------------------------------------
# 6. Glitch (pasada aparte, sobre el resultado)
# ---------------------------------------------------------------------------
GLITCH = '#define PATTEX sTD2DInputs[1]' + chr(10) + COMMON + '''
// glitch: separación RGB y líneas desplazadas a lo largo del flujo, solo donde el fader ya rompió.
// Entradas: 0 = resultado (decay + dust), 1 = mapa del Pattern.
uniform vec4 uGlitch;  // x peso, y RGB split (px), z desplazamiento de líneas (px), w prob. de línea
uniform vec4 uGlitch2; // x alto de línea (px)
out vec4 fragColor;

void main()
{
	ivec2 res = ivec2(uTDOutputInfo.res.zw);
	bool vert = int(uSeed.y + 0.5) < 2;
	ivec2 p = ivec2(gl_FragCoord.xy);
	vec2 uv = (vec2(p) + 0.5) / vec2(res);
	uint seed = uint(uSeed.x) + uint(uSeed.z) * 7919u;
	vec4 c0 = texelFetch(sTD2DInputs[0], p, 0);
	float a = OffImg(uv) ? 0.0 : Amount(PatternD(uv, vec2(res), Luma(c0), H2(p / 8, seed + 301u)), uGlitch.x) * MaskV(c0);
	if (a <= 0.0)
	{
		fragColor = TDOutputSwizzle(c0);
		return;
	}
	ivec2 along = vert ? ivec2(0, 1) : ivec2(1, 0);
	ivec2 acrossv = vert ? ivec2(1, 0) : ivec2(0, 1);
	int band = (vert ? p.x : p.y) / max(int(uGlitch2.x), 1);
	int sh = 0;
	if (H2(ivec2(band, 0), seed + 307u) < uGlitch.w * a)
		sh = int((H2(ivec2(band, 1), seed + 311u) - 0.5) * 2.0 * uGlitch.z * a);
	ivec2 q = clamp(p + along * sh, ivec2(0), res - 1);
	if (int(uWarp.x + 0.5) == 3)                      // Circular: la banda da la vuelta al anillo
		q.x = Wrap(p.x + sh, res.x);
	int sp = int(uGlitch.y * a);
	vec4 c = texelFetch(sTD2DInputs[0], q, 0);
	c.r = texelFetch(sTD2DInputs[0], clamp(q + acrossv * sp, ivec2(0), res - 1), 0).r;
	c.b = texelFetch(sTD2DInputs[0], clamp(q - acrossv * sp, ivec2(0), res - 1), 0).b;
	fragColor = TDOutputSwizzle(c);
}
'''
gt = glsl('glitch', 'glitch_pixel', GLITCH, 600, -200, [dsw, npt])
gsw = make(switchTOP, 'glitch_sw', 775, -200)
connect(gsw, 0, dsw)
connect(gsw, 1, gt)
setexpr(gsw, 'index', "1 if %sGlitchamount > 0 and %sdecay_eff(parent()) > 0 else 0" % (P, U))
# Show Mask (1.1): la zona de Affect en color sobre el resto atenuado en gris (para ajustar la máscara)
MASKVIEW = COMMON + '''
// mask_view: la zona que afecta Affect, en color; el resto, gris oscuro. Entrada: 0 = in1.
out vec4 fragColor;
void main()
{
	vec4 o = texture(sTD2DInputs[0], vUV.st);
	float m = MaskV(o);
	vec3 g = vec3(Luma(o) * 0.25);
	fragColor = TDOutputSwizzle(vec4(mix(g, o.rgb, m), 1.0));
}
'''
uw = glsl('unwarp', 'unwarp_pixel', UNWARP, 950, -400, [gsw, wi, inp])
setpar(uw, 'outputresolution', 'custom')
setexpr(uw, 'resolutionw', "op('in1').width")
setexpr(uw, 'resolutionh', "op('in1').height")
usw = make(switchTOP, 'unwarp_sw', 950, -200)
connect(usw, 0, gsw)
connect(usw, 1, uw)
setexpr(usw, 'index', '1 if %swarp_mode(parent()) else 0' % U)
mv = glsl('mask_view', 'mask_view_pixel', MASKVIEW, 1125, -400, [inp])
msw = make(switchTOP, 'mask_sw', 1125, -200)
rewire(msw, [usw, mv])
setexpr(msw, 'index', "1 if %sShowmask and %sAffect.eval() != 'all' else 0" % (P, P))
nf = comp.op('null_fx')
connect(nf, 0, msw)
nf.nodeX, nf.nodeY = 1300, -200

# ---------------------------------------------------------------------------
# 7. Uniforms: Decay efectivo y sal del Reroll; los de Dust y Glitch
# ---------------------------------------------------------------------------
def set_uniform(top, uname, exprs):
	names = [getattr(top.par, 'vec%dname' % n).eval() for n in range(top.seq.vec.numBlocks)]
	if uname in names:
		n = names.index(uname)
	elif len(names) == 1 and not names[0]:            # secuencia nueva: el bloque vacío
		n = 0
		setpar(top, 'vec0name', uname)
	else:
		n = top.seq.vec.numBlocks
		top.seq.vec.numBlocks = n + 1
		setpar(top, 'vec%dname' % n, uname)
	for i, cn in enumerate('xyzw'):
		e = exprs[i] if i < len(exprs) else None
		pv = getattr(top.par, 'vec%dvalue%s' % (n, cn))
		if e is None:
			pv.mode = ParMode.CONSTANT
			pv.val = 0
		else:
			setexpr(top, 'vec%dvalue%s' % (n, cn), e)

PATTERNS = ['noise', 'direction', 'radial', 'luma', 'random']
DIRS = ['down', 'up', 'left', 'right', 'angle', 'radial', 'radialin', 'circular', 'circularcw']   # como en build1
UDECAY = (U + 'decay_eff(parent())', P + 'Edge', "%r.index(%sPattern.eval())" % (PATTERNS, P), 'float(%sInvert)' % P)
USEED = (P + 'Seed', "min(%r.index(%sDirection.eval()), 3)" % (DIRS, P), U + 'salt(parent())')
UDUST = (P + 'Dustamount', P + 'Dustsize', P + 'Dustdrift', P + 'Dustspread')
AFFECT = ['all', 'highlights', 'midtones', 'shadows', 'luma', 'color', 'both']     # como en build1
AFFECT_MODE = [0, 1, 1, 1, 1, 2, 3]
AFFECT_LO = {'highlights': 0.6, 'midtones': 0.3, 'shadows': 0.0}
AFFECT_HI = {'highlights': 1.0, 'midtones': 0.7, 'shadows': 0.35}
UMASK = ("%r[%r.index(%sAffect.eval())]" % (AFFECT_MODE, AFFECT, P),
		 "%r.get(%sAffect.eval(), %sAffectlow.eval())" % (AFFECT_LO, P, P),
		 "%r.get(%sAffect.eval(), %sAffecthigh.eval())" % (AFFECT_HI, P, P),
		 P + 'Softness')
for top in (comp.op('sort'), dec, gr, gt, mv):
	set_uniform(top, 'uDecay', UDECAY)
	set_uniform(top, 'uSeed', USEED)
	set_uniform(top, 'uPat', (P + 'Angle * 0.0174532925', P + 'Center1', P + 'Center2', P + 'Noisescale'))
	set_uniform(top, 'uSort', (P + 'Sortlow', P + 'Sorthigh', P + 'Sortamount', "1.0 if %sSortorder.eval() == 'light' else 0.0" % P))
	set_uniform(top, 'uMask', UMASK)
	set_uniform(top, 'uMask2', (P + 'Keycolorr', P + 'Keycolorg', P + 'Keycolorb', P + 'Tolerance'))
	set_uniform(top, 'uMask3', (P + 'Satmin', 'float(%sAffectinvert)' % P))
for top in (comp.op('sort'), dec, gr, gt, mv, comp.op('pattern'), wi, uw, du):
	set_uniform(top, 'uWarp', tuple(U + 'warp_u(parent(), %d)' % k for k in range(4)))
	set_uniform(top, 'uWarp2', tuple(U + 'warp_u(parent(), %d)' % k for k in range(4, 8)))
	set_uniform(top, 'uWarp3', tuple(U + 'warp_u(parent(), %d)' % k for k in range(8, 10)))
set_uniform(gr, 'uDust', UDUST)
set_uniform(gr, 'uDust2', (P + 'Dustfade',))
set_uniform(du, 'uSeed', USEED)
set_uniform(du, 'uDust', UDUST)
set_uniform(du, 'uDust2', ('min(1.0, %sdecay_eff(parent()) * %sDustamount * (1 + %sEdge) / max(%sEdge, 0.001))' % (U, P, P, P), "['transparent', 'black', 'dim'].index(%sDusthole.eval())" % P, P + 'Dustdim'))
set_uniform(gt, 'uGlitch', (P + 'Glitchamount', P + 'Rgbsplit', P + 'Jitter', P + 'Jitterlines'))
set_uniform(gt, 'uGlitch2', (P + 'Lineheight',))
setexpr(comp.op('sort_sw'), 'index', "1 if %sSortamount > 0 and %sdecay_eff(parent()) > 0 else 0" % (P, U))

# ---------------------------------------------------------------------------
# 8. Audio + Modulate comunes (audiomod.install): páginas, red am_*, conversión de la 1.1 y route
# ---------------------------------------------------------------------------
OLD_AUDIO = ['audio_select', 'audio_mono', 'audio_lowpass', 'audio_band', 'audio_rms', 'audio_gain', 'null_audio',
			 'audio_level', 'audio_lag', 'null_level', 'hit_sub', 'hit_logic', 'null_hit', 'exec_hit']
am.install(comp, {'auto_targets': True, 'input': 'in2', 'targets': MOD_T, 'defaults': MOD_DEF, 'pos': (-800, 800),
				  'audio_extra': ['Hitburst', 'Burstlength', 'Rerollonhit'], 'legacy_ops': OLD_AUDIO,
				  'legacy_level': [('Leveldecay', 'decay', 'add')]})
print('build2: hecho')
