# terrain3D — build1: motor (fase 1). Categoría 3D: superficie de líneas que se levanta según una fuente.
# Ejecutar DENTRO del COMP (Text DAT build1 → Run Script). Idempotente; conserva el panel.
#
#   height_map (GLSL TOP, Cols × Rows, 32f): altura 0..1 de cada vértice de la rejilla (fase 1: Noise fbm /
#              Ridged con Edge Taper). Todo lo demás la lee con texelFetch en el vertex: no hay geometría
#              de rejilla, ni CPU por frame.
#   fill_geo   molde de 256 triángulos sueltos instanciado (como shape3D 1.1) → fill_mat: tapa (Fill None:
#              solo profundidad, para que las líneas de detrás queden ocultas) o Flat
#   edges_geo  strip instanciado, una instancia = un tramo de una fila → edges_mat: ancho exacto en px,
#              profundidad con Hidden = Hide Behind (sesgo hacia la cámara), sin profundidad con X-ray
#   cam_orbit (Null, Orbit) → cam1 (Camera Height, Distance, Tilt) · render1 (fondo transparente) → null_out → out1
# Fase 2:
#   in2 → audio_* → null_audio / audio_level → null_level (nivel) · audio_mono → audio_spectrum → spec_tex
#   hist_rate → hist_speed (filas, en bucle) → null_hist · hist_seed → hist_fb → hist (GLSL: el pasado se aleja,
#   la fila de delante = espectro o onda del nivel) → hist_sw → height_map (entrada 0)
#   in1 → img_sw → img_res (rejilla, mipmap) → img_blur → null_img → height_map (entrada 1)
#   Lines: Rows / Columns / Grid (tramos instanciados) y Contours (en el relleno, por altura)

comp = me.parent()

def setpar(o, name, val):
	p = getattr(o.par, name, None)
	if p is None:
		print('build1: AVISO, {} no tiene par {}'.format(o.path, name))
		return None
	try:
		p.val = val
	except Exception as e:
		print('build1: AVISO, {}.{} = {!r}: {}'.format(o.path, name, val, e))
	return p

def setexpr(o, name, expr):
	p = getattr(o.par, name, None)
	if p is None:
		print('build1: AVISO, {} no tiene par {}'.format(o.path, name))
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

# ---------------------------------------------------------------------------
# 1. Parámetros
# ---------------------------------------------------------------------------
PAGES = ('Terrain', 'Noise', 'Image', 'Lines', 'Points', 'Fill', 'Camera', 'Output')   # Audio: audiomod (no se destruye)
saved = snapshot(PAGES)
for pg in list(comp.customPages):
	if pg.name in PAGES:
		pg.destroy()

FREE = (False, False)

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

def rgba(page, name, label, vals):
	for sub, v in zip(page.appendRGBA(name, label=label), vals):
		sub.default = sub.val = v

pg = comp.appendCustomPage('Terrain')
SOURCES = ['noise', 'audio', 'image', 'noiseaudio']                  # valores nuevos al final
pmenu(pg, 'Source', 'Source', SOURCES, ['Noise', 'Audio (in2)', 'Image (in1)', 'Noise + Audio'], 'noise')
num(pg, 'Noisemix', 'Noise Mix (Noise + Audio)', 0.3, 0.0, 1.0, (True, False))
comp.par.Noisemix.enableExpr = "me.par.Source == 'noiseaudio'"
inum(pg, 'Cols', 'Cols (points per line)', 96, 4, 512, (True, True))
inum(pg, 'Rows', 'Rows (lines)', 48, 2, 256, (True, True))
num(pg, 'Width', 'Width', 4.0, 0.1, 10.0)
num(pg, 'Depth', 'Depth', 4.0, 0.1, 10.0)
num(pg, 'Height', 'Height', 0.6, 0.0, 3.0, FREE)
num(pg, 'Edgetaper', 'Edge Taper (sides → 0)', 0.6, 0.0, 1.0, (True, True))
num(pg, 'Baseoffset', 'Base Offset', 0.0, -2.0, 2.0, FREE)

pg = comp.appendCustomPage('Noise')
num(pg, 'Noisescale', 'Scale', 1.2, 0.05, 8.0)
inum(pg, 'Octaves', 'Octaves', 4, 1, 8, (True, True))
num(pg, 'Roughness', 'Roughness', 0.5, 0.0, 1.0, (True, True))
toggle(pg, 'Ridged', 'Ridged (sharp crests)', False)
num(pg, 'Noisecontrast', 'Contrast', 1.0, 0.1, 4.0)
inum(pg, 'Seed', 'Seed', 1, 0, 9999)

# fase 2: in2 = un CHOP de nivel (audioCTRL level / kick) o audio en bruto (setupCTRL out1). Con audio en bruto, el
# espectro entra por la fila de delante y se aleja (History = segundos que caben); con un nivel, una onda del nivel
# 1.1: la página Audio es la común de la librería (audiomod: Source in2 / audioCTRL, bandas, Gate, Smooth, Hit Band;
# install la completa al final de build2). Aquí, los pars propios del terreno (el historial del espectro, siempre de in2).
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
amd = make(textDAT, 'audiomod', -1300, -1250)
amd.par.language = 'python'
amd.text = AUDIOMOD
am = amd.module
pg = am._page(comp, 'Audio')
am._toggle(pg, 'Audio', 'Enable', False)
am._menu(pg, 'Audioinput', 'Input Type', ['auto', 'level', 'raw'], ['Auto', 'Level (0-1)', 'Raw Audio'], 'auto')
p, new = am._get(pg, 'Audiochan', 'Str', 'Channel (empty = all / level)')
am._num(pg, 'Audiohistory', 'History (s)', 4.0, 0.25, 30.0, (True, False))
am._num(pg, 'Specfmin', 'Freq Min (Hz)', 30.0, 10.0, 2000.0, (True, False))
am._num(pg, 'Specfmax', 'Freq Max (Hz)', 8000.0, 200.0, 20000.0, (True, False))
am._toggle(pg, 'Speclog', 'Log Frequency', True)
am._toggle(pg, 'Specmirror', 'Mirror (low in the center)', True)
am._num(pg, 'Specfloor', 'Floor (dB)', -60.0, -120.0, -10.0, (False, False))
am._num(pg, 'Specgain', 'Gain (dB)', 0.0, -24.0, 48.0, (False, False))
am._num(pg, 'Specsmooth', 'Smooth (s)', 0.06, 0.0, 1.0, (True, False))
for n in ['Audiohistory', 'Specfmin', 'Specfmax', 'Speclog', 'Specmirror', 'Specfloor', 'Specgain', 'Specsmooth']:
	comp.par[n].enableExpr = 'me.par.Audio'

pg = comp.appendCustomPage('Image')
pmenu(pg, 'Imagechan', 'Channel', ['luma', 'r', 'g', 'b', 'a'], ['Luma', 'Red', 'Green', 'Blue', 'Alpha'], 'luma')
toggle(pg, 'Imageinvert', 'Invert', False)
num(pg, 'Imagecontrast', 'Contrast', 1.0, 0.1, 4.0)
inum(pg, 'Imagesmooth', 'Smooth (px)', 0, 0, 32)

pg = comp.appendCustomPage('Lines')
LINES = ['off', 'rows', 'columns', 'grid', 'contours']                # valores nuevos al final
pmenu(pg, 'Lines', 'Lines', LINES, ['Off', 'Rows (crests)', 'Columns', 'Grid (rows + columns)', 'Contours (by height)'], 'rows')
num(pg, 'Contourcount', 'Contours (count)', 16.0, 1.0, 80.0)
pmenu(pg, 'Hidden', 'Hidden Lines', ['hide', 'xray'], ['Hide Behind', 'X-ray (all)'], 'hide')
num(pg, 'Linewidth', 'Width (px)', 1.5, 0.3, 8.0)
rgba(pg, 'Linecolor', 'Color', (1.0, 1.0, 1.0, 1.0))
# fase 3: Color by Height (Color → Color 2 de lo más bajo a lo más alto)
toggle(pg, 'Linegrad', 'Color by Height', False)
rgba(pg, 'Linecolor2', 'Color 2 (high)', (1.0, 0.85, 0.3, 1.0))
for p in pg.pars:
	if p.name != 'Lines':
		p.enableExpr = "me.par.Lines != 'off'"
comp.par.Contourcount.enableExpr = "me.par.Lines == 'contours'"
for n in ('Linecolor2r', 'Linecolor2g', 'Linecolor2b', 'Linecolor2a'):
	comp.par[n].enableExpr = "me.par.Lines != 'off' and me.par.Linegrad"

# fase 3: puntos en los vértices (cada Step vértices), tapados como las líneas con Hide Behind
pg = comp.appendCustomPage('Points')
toggle(pg, 'Points', 'Points (vertices)', False)
pmenu(pg, 'Pointshape', 'Shape', ['circle', 'square', 'diamond', 'cross'], ['Circle', 'Square', 'Diamond', 'Cross'], 'circle')
num(pg, 'Pointsize', 'Size (px)', 4.0, 0.5, 24.0)
inum(pg, 'Pointstep', 'Step (every N vertices)', 2, 1, 16, (True, False))
rgba(pg, 'Pointcolor', 'Color', (1.0, 1.0, 1.0, 1.0))
toggle(pg, 'Pointgrad', 'Color by Height', False)
rgba(pg, 'Pointcolor2', 'Color 2 (high)', (1.0, 0.85, 0.3, 1.0))
for p in pg.pars:
	if p.name != 'Points':
		p.enableExpr = 'me.par.Points'
for n in ('Pointcolor2r', 'Pointcolor2g', 'Pointcolor2b', 'Pointcolor2a'):
	comp.par[n].enableExpr = 'me.par.Points and me.par.Pointgrad'

pg = comp.appendCustomPage('Fill')
FILLS = ['none', 'flat', 'gradient', 'lit']                          # valores nuevos al final
pmenu(pg, 'Fill', 'Fill', FILLS, ['None (transparent)', 'Flat', 'Gradient (by height)', 'Lit (shaded)'], 'none')
rgba(pg, 'Fillcolor', 'Color 1 (flat / low / shadow)', (0.0, 0.0, 0.0, 1.0))
rgba(pg, 'Fillcolor2', 'Color 2 (high / lit)', (0.32, 0.12, 0.3, 1.0))
inum(pg, 'Gradbands', 'Gradient Bands (0 = smooth)', 0, 0, 16, (True, False))
toggle(pg, 'Faceted', 'Faceted', False)
num(pg, 'Litambient', 'Lit Ambient', 0.2, 0.0, 1.0, (True, True))
num(pg, 'Litspec', 'Lit Specular', 0.3, 0.0, 2.0)
num(pg, 'Litgloss', 'Lit Gloss', 32.0, 1.0, 256.0)
num(pg, 'Lightaz', 'Light Azimuth (deg)', 35.0, -180.0, 180.0, FREE)
num(pg, 'Lightel', 'Light Elevation (deg)', 40.0, -90.0, 90.0, (True, True))
# Far Fade: la parte de atrás del terreno se funde a transparente (fracción del fondo); afecta a todo
num(pg, 'Farfade', 'Far Fade (of depth)', 0.25, 0.0, 1.0, (True, True))
for n in ('Fillcolorr', 'Fillcolorg', 'Fillcolorb', 'Fillcolora'):
	comp.par[n].enableExpr = "me.par.Fill != 'none'"
for n in ('Fillcolor2r', 'Fillcolor2g', 'Fillcolor2b', 'Fillcolor2a', 'Faceted'):
	comp.par[n].enableExpr = "me.par.Fill in ('gradient', 'lit')"
comp.par.Gradbands.enableExpr = "me.par.Fill == 'gradient'"
for n in ('Litambient', 'Litspec', 'Litgloss', 'Lightaz', 'Lightel'):
	comp.par[n].enableExpr = "me.par.Fill == 'lit'"

pg = comp.appendCustomPage('Camera')
pmenu(pg, 'Projection', 'Projection', ['perspective', 'ortho'], ['Perspective', 'Orthographic'], 'perspective')
num(pg, 'Fov', 'FOV (deg)', 40.0, 5.0, 120.0, (True, True))
num(pg, 'Orthosize', 'Ortho Size', 5.0, 0.5, 20.0)
num(pg, 'Camheight', 'Camera Height', 1.4, -5.0, 10.0, FREE)
num(pg, 'Camdist', 'Distance', 4.5, 0.5, 20.0)
num(pg, 'Camtilt', 'Tilt Down (deg)', 18.0, -90.0, 90.0, FREE)
num(pg, 'Camazim', 'Orbit (deg)', 0.0, -180.0, 180.0, FREE)
comp.par.Fov.enableExpr = "me.par.Projection == 'perspective'"
comp.par.Orthosize.enableExpr = "me.par.Projection == 'ortho'"

pg = comp.appendCustomPage('Output')
pmenu(pg, 'Outres', 'Output Resolution', ['project', 'custom'], ['Project', 'Custom'], 'project')
for sub, v in zip(pg.appendInt('Outsize', label='Custom Size', size=2), (1920, 1080)):
	sub.default = sub.val = v
	sub.min = sub.normMin = 16
	sub.clampMin = True
	sub.normMax = 3840
	sub.enableExpr = "me.par.Outres == 'custom'"
pmenu(pg, 'Antialias', 'Antialias', ['aa1', 'aa2', 'aa4', 'aa8'], ['Off', '2×', '4×', '8×'], 'aa4')
restore(saved)
print('build1: parámetros OK')

# ---------------------------------------------------------------------------
# 2. util
# ---------------------------------------------------------------------------
P = 'parent().par.'
UTIL = '''# util: valores para uniforms y listas del render (Python solo en expresiones baratas).
import math


def project_size():
	win = op('/perform')
	c = win.par.winop.eval() if win is not None else None
	if c is not None and hasattr(c.par, 'w'):
		return int(c.par.w.eval()), int(c.par.h.eval())
	return 1280, 720


def out_size(comp):
	"""Resolución de salida: la del proyecto (ventana de Perform) o Custom Size."""
	if comp.par.Outres.eval() == 'custom':
		return int(comp.par.Outsize1.eval()), int(comp.par.Outsize2.eval())
	return project_size()


def cols(comp):
	return max(2, int(comp.par.Cols.eval()))


def rows(comp):
	return max(2, int(comp.par.Rows.eval()))


def tris(comp):
	return (cols(comp) - 1) * (rows(comp) - 1) * 2


def row_segs(comp):
	return rows(comp) * (cols(comp) - 1)


def segs(comp):
	"""Tramos de las líneas: Rows = una línea por fila, Columns = una por columna, Grid = las dos (filas primero)."""
	ln = comp.par.Lines.eval()
	if ln == 'rows':
		return row_segs(comp)
	if ln == 'columns':
		return cols(comp) * (rows(comp) - 1)
	if ln == 'grid':
		return row_segs(comp) + cols(comp) * (rows(comp) - 1)
	return 0


def line_mode(comp):
	return {'rows': 0, 'columns': 1, 'grid': 2}.get(comp.par.Lines.eval(), 0)


def geos(comp):
	p = comp.par
	g = []
	ln = p.Lines.eval()
	# la superficie tapa lo de detrás también con Fill None (Hide Behind); Contours se dibujan en ella
	if p.Fill.eval() != 'none' or ln == 'contours' or ((ln != 'off' or p.Points.eval()) and p.Hidden.eval() == 'hide'):
		g.append('fill_geo')
	if segs(comp) > 0:
		g.append('edges_geo')
	if p.Points.eval():
		g.append('points_geo')
	return ' '.join(g)


def pt_step(comp):
	return max(1, int(comp.par.Pointstep.eval()))


def pt_dims(comp):
	"""Puntos por fila y por columna con Step (siempre el primero y el último incluidos si caen)."""
	s = pt_step(comp)
	return (cols(comp) - 1) // s + 1, (rows(comp) - 1) // s + 1


def pt_count(comp):
	a, b = pt_dims(comp)
	return a * b


# ---- valores animables: build2 (Motion, Tempo, Modulate) redefine estas funciones al final del módulo ----
def height(comp):
	return val(comp, 'Height')


def line_width(comp):
	return val(comp, 'Linewidth')


def cam_azim(comp):
	return comp.par.Camazim.eval()


def cam_dist(comp):
	return val(comp, 'Camdist')


def cam_height(comp):
	return val(comp, 'Camheight')


def noise_off(comp, i):
	"""Desplazamiento del ruido en X (0) / Z (1): Fly en build2."""
	return 0.0


def noise_time(comp):
	"""Tiempo del ruido (Evolve en build2)."""
	return 0.0


def cam_frame(comp):
	"""Posición y dirección de la cámara en el mundo: Null de la órbita (ry = Orbit) → cámara en
	(0, Camera Height, Distance) con rx = −Tilt."""
	p = comp.par
	az = math.radians(cam_azim(comp))
	t = math.radians(val(comp, 'Camtilt'))
	ca, sa = math.cos(az), math.sin(az)
	def ry(x, y, z):
		return (x * ca + z * sa, y, -x * sa + z * ca)
	return ry(0.0, cam_height(comp), cam_dist(comp)), ry(0.0, -math.sin(t), -math.cos(t))


def corner_depths(comp):
	"""Profundidad (a lo largo de la vista) de las 4 esquinas del terreno a altura 0."""
	p = comp.par
	(cx, cy, cz), (fx, fy, fz) = cam_frame(comp)
	w, d = p.Width.eval() * 0.5, p.Depth.eval() * 0.5
	return [(x - cx) * fx + (0.0 - cy) * fy + (z - cz) * fz for x in (-w, w) for z in (-d, d)]


def fade_far(comp):
	return max(corner_depths(comp))


def fade_band(comp):
	"""Far Fade = fracción del recorrido de lo más cercano a lo más lejano (1 = se funde todo el terreno)."""
	ds = corner_depths(comp)
	return val(comp, 'Farfade') * max(max(ds) - max(min(ds), 0.0), 1e-3)


def light(comp, i):
	az = math.radians(comp.par.Lightaz.eval())
	el = math.radians(comp.par.Lightel.eval())
	return (math.cos(el) * math.sin(az), math.sin(el), math.cos(el) * math.cos(az))[i]


# ---- fuentes (fase 2) ----
def audio_mode(comp):
	"""'raw' (audio en bruto: espectro), 'level' (un nivel 0..1) o '' (Audio off o sin nada en in2)."""
	p = comp.par
	c = comp.op('in2')
	if not p.Audio.eval() or c is None or not c.numChans:
		return ''
	m = p.Audioinput.eval()
	if m == 'auto':
		m = 'raw' if c.rate > 1000 else 'level'
	return m


def audio_rate(comp):
	c = comp.op('in2')
	return float(c.rate) if c is not None and c.numChans else 44100.0


def val(comp, name):
	"""El par tal cual, o su Modulate (audiomod; build2 la vuelve a definir igual)."""
	a = comp.op('audiomod')
	return a.module.val(comp, name) if a is not None else comp.par[name].eval()


def level(comp):
	"""Nivel (banda Full) del audio común (audiomod): la onda del nivel con Input = Level y Modulate."""
	a = comp.op('audiomod')
	return a.module.band(comp, 'full') if a is not None else 0.0


def has_image(comp, frame=0):
	"""¿Hay algo en in1? Los cables no avisan a las expresiones: quien lo llama pasa absTime.frame (solo con Image)."""
	return len(comp.inputConnectors[0].connections) > 0


def src_index(comp):
	"""Fuente efectiva: sin audio (Audio off o in2 vacío) o sin imagen, Noise; así nunca queda plano en frío."""
	s = comp.par.Source.eval()
	if s in ('audio', 'noiseaudio') and not audio_mode(comp):
		return 0
	if s == 'image' and not has_image(comp, absTime.frame):
		return 0
	return ['noise', 'audio', 'image', 'noiseaudio'].index(s)


def uses_hist(comp):
	return src_index(comp) in (1, 3)


def hist_rate(comp):
	"""Filas por segundo del historial: todas las filas en History segundos."""
	return rows(comp) / max(comp.par.Audiohistory.eval(), 0.05) if uses_hist(comp) else 0.0


def hist_pos(comp):
	n = comp.op('null_hist')
	return float(n[0].eval()) if n is not None and n.numChans else 0.0


def hist_count(comp):
	return float(math.floor(hist_pos(comp)))


def hist_frac(comp):
	"""Fracción de fila ya avanzada: las líneas se desplazan suaves entre un paso y el siguiente."""
	if not uses_hist(comp):
		return 0.0
	v = hist_pos(comp)
	return v - math.floor(v)


def hist_mode(comp):
	return {'raw': 1, 'level': 2}.get(audio_mode(comp), 0) if uses_hist(comp) else 0


def smooth_k(comp):
	s = comp.par.Specsmooth.eval()
	return 1.0 if s <= 0.0 else 1.0 - math.exp(-absTime.stepSeconds / s)


def far(comp):
	p = comp.par
	return cam_dist(comp) + abs(cam_height(comp)) + 1.5 * max(p.Width.eval(), p.Depth.eval()) + 2.0 + 2.0 * abs(height(comp))
'''
ut = make(textDAT, 'util', -775, 600)
ut.par.language = 'python'
ut.text = UTIL
U = "op('util').module."

# ---------------------------------------------------------------------------
# 3. Altura (GLSL TOP: un texel por vértice de la rejilla)
# ---------------------------------------------------------------------------
NOISE = '''
uint HHash(uvec3 q)
{
	uint h = q.x * 73856093u ^ q.y * 19349663u ^ q.z * 83492791u;
	h ^= h >> 16; h *= 0x7feb352du;
	h ^= h >> 15; h *= 0x846ca68bu;
	h ^= h >> 16; return h;
}
float HCorner(ivec3 i) { return float(HHash(uvec3(i + 65536)) & 0xFFFFu) / 32767.5 - 1.0; }
float HNoise(vec3 p)                            // ruido de valor 3D suave en [−1, 1]
{
	ivec3 i = ivec3(floor(p));
	vec3 f = fract(p);
	f = f * f * f * (f * (f * 6.0 - 15.0) + 10.0);
	float x00 = mix(HCorner(i), HCorner(i + ivec3(1, 0, 0)), f.x);
	float x10 = mix(HCorner(i + ivec3(0, 1, 0)), HCorner(i + ivec3(1, 1, 0)), f.x);
	float x01 = mix(HCorner(i + ivec3(0, 0, 1)), HCorner(i + ivec3(1, 0, 1)), f.x);
	float x11 = mix(HCorner(i + ivec3(0, 1, 1)), HCorner(i + ivec3(1, 1, 1)), f.x);
	return mix(mix(x00, x10, f.y), mix(x01, x11, f.y), f.z);
}
'''
HEIGHT = '''// height_map: altura 0..1 de cada vértice (x = columna, y = fila): Noise, Audio (historial), Image o Noise + Audio
out vec4 fragColor;
uniform vec4 uGrid;     // x = Cols, y = Rows, z = Width, w = Depth
uniform vec4 uNoise;    // x = escala, y = octavas, z = Roughness, w = Ridged
uniform vec4 uNoise2;   // x = Seed, y = desplazamiento X, z = desplazamiento Z (Fly), w = tiempo (Evolve)
uniform vec4 uShapeT;   // x = Edge Taper, y = Contrast
uniform vec4 uSrc;      // x = fuente (0 noise, 1 audio, 2 image, 3 noise + audio), y = Noise Mix
uniform vec4 uImg;      // x = canal (0 luma, 1 r, 2 g, 3 b, 4 a), y = Invert, z = Contrast
''' + NOISE + '''
float NoiseHeight(vec2 xz)
{
	vec3 q = vec3(xz * uNoise.x + uNoise2.yz, uNoise2.w) + vec3(uNoise2.x * 17.13, uNoise2.x * 31.71, uNoise2.x * 7.3);
	int oct = int(uNoise.y + 0.5);
	float amp = 1.0, sum = 0.0, wsum = 0.0;
	for (int k = 0; k < 8; k++)
	{
		if (k >= oct) break;
		float n = HNoise(q);
		if (uNoise.w > 0.5) n = 1.0 - abs(n);         // Ridged: crestas afiladas (0..1)
		else n = n * 0.5 + 0.5;
		sum += n * amp;
		wsum += amp;
		amp *= uNoise.z;
		q = q * 2.03 + vec3(11.7, 3.1, 5.9);
	}
	float h = sum / max(wsum, 1e-4);
	if (uNoise.w > 0.5) h = h * h;
	return clamp(pow(h, uShapeT.y), 0.0, 1.0);         // Contrast > 1: picos más aislados
}
// ---- fuentes (fase 2): entrada 0 = historial del audio (hist), 1 = imagen a la resolución de la rejilla ----
float ImageHeight(ivec2 px)
{
	vec4 c = texelFetch(sTD2DInputs[1], px, 0);
	int ch = int(uImg.x + 0.5);
	float v = ch == 0 ? dot(c.rgb, vec3(0.2126, 0.7152, 0.0722)) : ch == 1 ? c.r : ch == 2 ? c.g : ch == 3 ? c.b : c.a;
	v = clamp(v, 0.0, 1.0);
	if (uImg.y > 0.5) v = 1.0 - v;
	return pow(v, uImg.z);
}
float SourceHeight(vec2 uv, vec2 xz, ivec2 px)
{
	int s = int(uSrc.x + 0.5);
	if (s == 1) return texelFetch(sTD2DInputs[0], px, 0).r;
	if (s == 2) return ImageHeight(px);
	if (s == 3) return clamp(texelFetch(sTD2DInputs[0], px, 0).r + NoiseHeight(xz) * uSrc.y, 0.0, 1.0);
	return NoiseHeight(xz);
}
// ---- fin fuentes ----
void main()
{
	ivec2 px = ivec2(gl_FragCoord.xy);
	vec2 uv = vec2(px) / max(uGrid.xy - 1.0, vec2(1.0));          // 0..1 de lado a lado
	vec2 xz = (uv - 0.5) * uGrid.zw;
	float h = SourceHeight(uv, xz, px);
	float t = uShapeT.x * 0.5;                                     // Edge Taper: los lados bajan a 0
	if (t > 0.0)
		h *= smoothstep(0.0, t, uv.x) * smoothstep(0.0, t, 1.0 - uv.x);
	fragColor = vec4(h, 0.0, 0.0, 1.0);
}
'''

def shader(name, text, x, y):
	d = make(textDAT, name, x, y)
	d.par.language = 'glsl'
	d.text = text
	return d

def uniforms(g, items):
	g.seq.vec.numBlocks = len(items)
	for i, (uname, exprs) in enumerate(items):
		setpar(g, 'vec%dname' % i, uname)
		for cn in 'xyzw':
			pv = getattr(g.par, 'vec%dvalue%s' % (i, cn))
			pv.mode = ParMode.CONSTANT
			pv.val = 0
		for cn, e in zip('xyzw', exprs):
			if e is not None:
				setexpr(g, 'vec%dvalue%s' % (i, cn), e)

GRID = (U + 'cols(parent())', U + 'rows(parent())', P + 'Width', P + 'Depth')

# ---- audio (fase 2): in2 → nivel (como particleGEN / shape3D) y espectro → textura ----
i2 = make(inCHOP, 'in2', -1300, -400)
i2.par.label = 'audio'
sa = make(selectCHOP, 'audio_select', -1125, -400)
sa.inputConnectors[0].connect(i2)
setexpr(sa, 'channames', "%sAudiochan.eval().strip() or '*'" % P)
am = make(mathCHOP, 'audio_mono', -950, -400)
am.inputConnectors[0].connect(sa)
setpar(am, 'chanop', 'avg')
# 1.1: el nivel y los golpes son de audiomod (red am_*, build2); aquí solo el espectro
# espectro: bins lineales (frequencylog 0, #63; el reparto log va en el shader) → 1 fila de textura
asp = make(audiospectrumCHOP, 'audio_spectrum', -775, -475)
asp.inputConnectors[0].connect(am)
setpar(asp, 'fftsize', '2048')
setpar(asp, 'frequencylog', 0.0)
setpar(asp, 'highfreqboost', 0.0)
setpar(asp, 'outputmenu', 'setmanually')                  # Match to Frequency daba sr / 2 = 22 050 muestras por frame
setpar(asp, 'outlength', 1024)
spt = make(choptoTOP, 'spec_tex', -600, -250)
setpar(spt, 'chop', 'audio_spectrum')
setpar(spt, 'dataformat', 'r')
setpar(spt, 'format', 'mono32float')
spz = make(constantTOP, 'spec_none', -600, -150)       # sin audio en bruto: no cocina el espectro
for c_, v in (('colorr', 0), ('colorg', 0), ('colorb', 0), ('alpha', 0)):
	setpar(spz, c_, v)
setpar(spz, 'outputresolution', 'custom')
setpar(spz, 'resolutionw', 4)
setpar(spz, 'resolutionh', 1)
sps = make(switchTOP, 'spec_sw', -425, -200)
sps.inputConnectors[0].connect(spz)
sps.inputConnectors[1].connect(spt)
setexpr(sps, 'index', "1 if %shist_mode(parent()) == 1 else 0" % U)
# historial: contador de filas (Speed CHOP en bucle) → hist (GLSL con feedback): cada paso de fila desplaza el
# pasado hacia el fondo y la fila de delante recibe el espectro (o la onda del nivel) del momento
hr = make(constantCHOP, 'hist_rate', -1300, -700)
setpar(hr, 'const0name', 'rows')
setexpr(hr, 'const0value', U + 'hist_rate(parent())')
hsp = make(speedCHOP, 'hist_speed', -1125, -700)
hsp.inputConnectors[0].connect(hr)
setpar(hsp, 'limittype', 'loop')
setpar(hsp, 'min', 0.0)
setpar(hsp, 'max', 4096.0)                                  # envuelto: precisión de float32 en la fracción
nhs = make(nullCHOP, 'null_hist', -950, -700)
nhs.inputConnectors[0].connect(hsp)
setpar(nhs, 'cooktype', 'always')                           # lo leen uniforms de TOPs que pueden no cocinar (#357)
HIST = '''// hist: historial del audio (x = columna, y = fila; la fila Rows − 1 es la de delante). R = altura 0..1, G = contador
out vec4 fragColor;
uniform vec4 uGrid;     // x = Cols, y = Rows
uniform vec4 uHist;     // x = contador de filas (0..4095), y = modo (0 nada, 1 espectro, 2 nivel), z = suavizado (0..1), w = nivel
uniform vec4 uHist2;    // x = Freq Min, y = Freq Max, z = Log, w = Mirror
uniform vec4 uHist3;    // x = Floor (dB), y = Gain (dB), z = frecuencia de muestreo, w = Seed
uniform vec4 uNoise;    // x = escala (perfil de la onda de nivel)
''' + NOISE + '''
float Bin(float u, float n)
{
	float f = uHist2.z > 0.5 ? uHist2.x * pow(uHist2.y / max(uHist2.x, 1.0), u) : mix(uHist2.x, uHist2.y, u);
	return f / max(uHist3.z * 0.5, 1.0) * (n - 1.0);
}
float Current(float u)
{
	int m = int(uHist.y + 0.5);
	if (m == 0) return 0.0;
	float du = 1.0 / max(uGrid.x - 1.0, 1.0);
	if (uHist2.w > 0.5)                                         // Mirror: graves en el centro
	{
		u = abs(u - 0.5) * 2.0;
		du *= 2.0;
	}
	if (m == 2)                                                 // onda del nivel con un perfil de ruido por fila
		return uHist.w * (0.35 + 0.65 * (HNoise(vec3(u * 6.0 * uNoise.x, uHist.x * 0.37, uHist3.w)) * 0.5 + 0.5));
	// el máximo de los bins que cubre la columna: en agudos una columna son muchos bins y un tono puro caía
	// entre dos lecturas (5000 Hz no aparecía); en graves, menos de un bin: se interpola
	float n = float(textureSize(sTD2DInputs[1], 0).x);
	float b0 = max(Bin(max(u - du * 0.5, 0.0), n), 0.0), b1 = min(Bin(min(u + du * 0.5, 1.0), n), n - 1.0);
	float mag;
	if (b1 - b0 <= 1.0)
		mag = texture(sTD2DInputs[1], vec2((0.5 * (b0 + b1) + 0.5) / n, 0.5)).r;
	else
	{
		mag = 0.0;
		int steps = min(int(b1 - b0) + 1, 64);
		for (int s = 0; s <= steps; s++)
			mag = max(mag, texelFetch(sTD2DInputs[1], ivec2(int(mix(b0, b1, float(s) / float(steps)) + 0.5), 0), 0).r);
	}
	float db = 20.0 * log(max(mag, 1e-9)) / log(10.0) + uHist3.y;
	return clamp((db - uHist3.x) / max(-uHist3.x, 1.0), 0.0, 1.0);
}
void main()
{
	ivec2 px = ivec2(gl_FragCoord.xy);
	int R = int(uGrid.y + 0.5), front = R - 1;
	float prevCount = texelFetch(sTD2DInputs[0], ivec2(0, 0), 0).g;
	int k = int(mod(uHist.x - prevCount + 4096.0, 4096.0) + 0.5);   // filas avanzadas desde el frame anterior
	k = min(k, R);
	float h;
	if (px.y + k < front)
		h = texelFetch(sTD2DInputs[0], ivec2(px.x, px.y + k), 0).r;   // el pasado se aleja
	else
	{
		float cur = Current(float(px.x) / max(uGrid.x - 1.0, 1.0));
		float last = texelFetch(sTD2DInputs[0], ivec2(px.x, front), 0).r;
		h = px.y + k == front && k > 0 ? last : mix(last, cur, uHist.z);   // la de delante, en vivo (Smooth)
	}
	fragColor = vec4(h, uHist.x, 0.0, 1.0);
}
'''
hsd = shader('hist_shader', HIST, -425, -550)
hseed = make(constantTOP, 'hist_seed', -775, -700)
for c_, v in (('colorr', 0), ('colorg', 0), ('colorb', 0), ('alpha', 0)):
	setpar(hseed, c_, v)
setpar(hseed, 'outputresolution', 'custom')
setexpr(hseed, 'resolutionw', U + 'cols(parent())')
setexpr(hseed, 'resolutionh', U + 'rows(parent())')
setpar(hseed, 'format', 'rgba32float')
hfb = make(feedbackTOP, 'hist_fb', -600, -700)
hfb.inputConnectors[0].connect(hseed)
setpar(hfb, 'top', 'hist')
hst = make(glslTOP, 'hist', -425, -700)
hst.inputConnectors[0].connect(hfb)
hst.inputConnectors[1].connect(sps)
setpar(hst, 'pixeldat', hsd.name)
setpar(hst, 'computedat', '')
setpar(hst, 'outputresolution', 'custom')
setexpr(hst, 'resolutionw', U + 'cols(parent())')
setexpr(hst, 'resolutionh', U + 'rows(parent())')
setpar(hst, 'format', 'rgba32float')
uniforms(hst, [
	('uGrid', GRID),
	('uHist', (U + 'hist_count(parent())', U + 'hist_mode(parent())', U + 'smooth_k(parent())', U + 'level(parent())')),
	('uHist2', (P + 'Specfmin', P + 'Specfmax', 'float(%sSpeclog)' % P, 'float(%sSpecmirror)' % P)),
	('uHist3', (P + 'Specfloor', P + 'Specgain', U + 'audio_rate(parent())', P + 'Seed')),
	('uNoise', (P + 'Noisescale',)),
])
for d in list(hst.docked):
	if d is not hsd:
		d.destroy()
hnone = make(constantTOP, 'hist_none', -250, -850)          # sin historial (Noise / Image): no cocina el feedback
for c_, v in (('colorr', 0), ('colorg', 0), ('colorb', 0), ('alpha', 0)):
	setpar(hnone, c_, v)
setpar(hnone, 'outputresolution', 'custom')
setpar(hnone, 'resolutionw', 4)
setpar(hnone, 'resolutionh', 4)
hsw = make(switchTOP, 'hist_sw', -250, -700)
hsw.inputConnectors[0].connect(hnone)
hsw.inputConnectors[1].connect(hst)
setexpr(hsw, 'index', "1 if %suses_hist(parent()) else 0" % U)

# ---- imagen (fase 2): in1 → la resolución de la rejilla (media por mipmap) → Smooth ----
i1 = make(inTOP, 'in1', -1300, -1000)
i1.par.label = 'image'
inone = make(constantTOP, 'img_none', -1300, -1150)
for c_, v in (('colorr', 0), ('colorg', 0), ('colorb', 0), ('alpha', 0)):
	setpar(inone, c_, v)
setpar(inone, 'outputresolution', 'custom')
setpar(inone, 'resolutionw', 4)
setpar(inone, 'resolutionh', 4)
isw = make(switchTOP, 'img_sw', -1125, -1050)
isw.inputConnectors[0].connect(inone)
isw.inputConnectors[1].connect(i1)
setexpr(isw, 'index', "1 if %ssrc_index(parent()) == 2 else 0" % U)
ires = make(resolutionTOP, 'img_res', -950, -1050)
ires.inputConnectors[0].connect(isw)
setpar(ires, 'outputresolution', 'custom')
setexpr(ires, 'resolutionw', U + 'cols(parent())')
setexpr(ires, 'resolutionh', U + 'rows(parent())')
setpar(ires, 'inputfiltertype', 'mipmap')
setpar(ires, 'format', 'rgba16float')
ibl = make(blurTOP, 'img_blur', -775, -1050)
ibl.inputConnectors[0].connect(ires)
setexpr(ibl, 'size', P + 'Imagesmooth')
setpar(ibl, 'extend', 'hold')
nim = make(nullTOP, 'null_img', -600, -1050)
nim.inputConnectors[0].connect(ibl)

hd = shader('height_shader', HEIGHT, -775, 150)
hm = make(glslTOP, 'height_map', -600, 0)
if not hm.inputConnectors[0].connections:
	hm.inputConnectors[0].connect(hsw)
if not hm.inputConnectors[1].connections:
	hm.inputConnectors[1].connect(nim)
setpar(hm, 'pixeldat', hd.name)
setpar(hm, 'computedat', '')
setpar(hm, 'outputresolution', 'custom')
setexpr(hm, 'resolutionw', U + 'cols(parent())')
setexpr(hm, 'resolutionh', U + 'rows(parent())')
setpar(hm, 'format', 'rgba32float')
setpar(hm, 'filtertype', 'nearest')
uniforms(hm, [
	('uGrid', GRID),
	('uNoise', (P + 'Noisescale', P + 'Octaves', P + 'Roughness', 'float(%sRidged)' % P)),
	('uNoise2', (P + 'Seed', U + 'noise_off(parent(), 0)', U + 'noise_off(parent(), 1)', U + 'noise_time(parent())')),
	('uShapeT', (P + 'Edgetaper', P + 'Noisecontrast')),
	('uSrc', (U + 'src_index(parent())', P + 'Noisemix')),
	('uImg', ("['luma', 'r', 'g', 'b', 'a'].index(%sImagechan.eval())" % P, 'float(%sImageinvert)' % P, P + 'Imagecontrast')),
])
for d in list(hm.docked):
	if d is not hd:
		d.destroy()

# ---------------------------------------------------------------------------
# 4. Materiales
# ---------------------------------------------------------------------------
COMMON = '''
uniform sampler2D sHeight;
uniform vec4 uGrid;     // x = Cols, y = Rows, z = Width, w = Depth
uniform vec4 uTer;      // x = Height, y = Base Offset, z = fracción de fila del historial (las filas se alejan suaves)
ivec2 GridClamp(ivec2 c) { return clamp(c, ivec2(0), ivec2(uGrid.xy) - 1); }
float GridH(ivec2 c) { return texelFetch(sHeight, GridClamp(c), 0).r; }
// v de la rejilla (0 = fondo, 1 = delante) con el avance del historial
float GridV(ivec2 c) { return float(GridClamp(c).y) / max(uGrid.y - 1.0, 1.0) - uTer.z / max(uGrid.y - 1.0, 1.0); }
// posición en el mundo del vértice (columna, fila): altura de height_map
vec3 GridPos(ivec2 c)
{
	c = GridClamp(c);
	float u = float(c.x) / max(uGrid.x - 1.0, 1.0);
	return vec3((u - 0.5) * uGrid.z, GridH(c) * uTer.x + uTer.y, (GridV(c) - 0.5) * uGrid.w);
}
// normal por diferencias centrales (para Lit)
vec3 GridNrm(ivec2 c)
{
	vec3 dx = GridPos(c + ivec2(1, 0)) - GridPos(c - ivec2(1, 0));
	vec3 dz = GridPos(c + ivec2(0, 1)) - GridPos(c - ivec2(0, 1));
	vec3 n = cross(dz, dx);
	return dot(n, n) > 1e-12 ? normalize(n) : vec3(0.0, 1.0, 0.0);
}
// Far Fade por distancia a la cámara (vale con cualquier Orbit): lo más lejano se funde a transparente
uniform vec4 uFadeD;    // x = distancia de lo más lejano, y = ancho del fundido (0 = sin Far Fade)
float FadeD(float d) { return uFadeD.y <= 0.0 ? 1.0 : 1.0 - smoothstep(uFadeD.x - uFadeD.y, uFadeD.x, d); }
'''
FILL_V = '''// fill_mat (vertex): una instancia = un lote de triángulos de la rejilla; la esquina y el nº en el lote salen del molde
uniform vec4 uTris;     // x = nº de triángulos, y = triángulos por lote
uniform vec4 uLight;    // xyz = luz (mundo)
out vec3 vView;
out vec3 vNrm;          // normal (cámara)
out vec3 vLightV;       // luz (cámara)
out float vH;
out float vV;
''' + COMMON + '''
void main()
{
	vec3 t = TDPos();                                          // molde: (esquina, nº en el lote, 0)
	int k = int(t.x + 0.5);
	int i = TDInstanceID() * int(uTris.y + 0.5) + int(t.y + 0.5);
	if (i >= int(uTris.x + 0.5))
	{
		gl_Position = vec4(2.0, 2.0, 2.0, 1.0);                // lote incompleto: fuera
		vView = vNrm = vLightV = vec3(0.0);
		vH = vV = 0.0;
		return;
	}
	int ncx = int(uGrid.x + 0.5) - 1;
	int cell = i / 2;
	ivec2 c0 = ivec2(cell % ncx, cell / ncx);
	// quad (0,0) (1,0) (1,1) (0,1): triángulo 0 = 00 10 11, triángulo 1 = 00 11 01
	ivec2 off = (i % 2) == 0 ? (k == 0 ? ivec2(0, 0) : k == 1 ? ivec2(1, 0) : ivec2(1, 1))
	                         : (k == 0 ? ivec2(0, 0) : k == 1 ? ivec2(1, 1) : ivec2(0, 1));
	ivec2 c = c0 + off;
	vec3 p = GridPos(c);
	vH = GridH(c);
	mat4 C = uTDMats[TDCameraIndex()].cam;
	vec4 view = C * vec4(p, 1.0);
	vV = FadeD(-view.z);                                       // factor de Far Fade
	vView = view.xyz;
	vNrm = mat3(C) * GridNrm(c);
	vLightV = mat3(C) * uLight.xyz;
	gl_Position = uTDMats[TDCameraIndex()].proj * view;
}
'''
FILL_P = '''// fill_mat (pixel): None (solo tapa) / Flat / Gradient (por altura) / Lit + Contours; Far Fade; premultiplicado
uniform vec4 uFillM;    // x = modo (0 none, 1 flat, 2 gradient, 3 lit), y = Bands, z = facetado
uniform vec4 uFillCol;  // color 1 (flat / bajo / sombra)
uniform vec4 uFillCol2; // color 2 (alto / luz)
uniform vec4 uLit;      // x = Ambient, y = Specular, z = Gloss
uniform vec4 uCont;     // x = Contours on, y = nº de curvas, z = ancho (px), w = Color by Height
uniform vec4 uLineCol;
uniform vec4 uLineCol2;
in vec3 vView;
in vec3 vNrm;
in vec3 vLightV;
in float vH;
in float vV;
out vec4 fragColor;
void main()
{
	TDCheckDiscard();
	int mode = int(uFillM.x + 0.5);
	vec3 V = normalize(-vView);
	vec3 N = uFillM.z > 0.5 ? normalize(cross(dFdx(vView), dFdy(vView))) : normalize(vNrm);   // derivadas fuera de ramas
	if (dot(N, V) < 0.0) N = -N;
	float f = vH * uCont.y;
	float fw = fwidth(f);
	vec4 c = vec4(0.0);
	if (mode == 1)
		c = uFillCol;
	else if (mode == 2)
	{
		float t = clamp(vH, 0.0, 1.0);
		float nb = floor(uFillM.y + 0.5);
		if (nb >= 2.0) t = min(floor(t * nb), nb - 1.0) / (nb - 1.0);
		c = mix(uFillCol, uFillCol2, t);
	}
	else if (mode == 3)
	{
		vec3 L = normalize(vLightV);
		float d = max(dot(N, L), 0.0);
		c = mix(uFillCol, uFillCol2, clamp(uLit.x + (1.0 - uLit.x) * d, 0.0, 1.0));
		c.rgb += uFillCol2.rgb * pow(max(dot(N, normalize(L + V)), 0.0), max(uLit.z, 1.0)) * uLit.y;
	}
	c = vec4(c.rgb * c.a, c.a);
	if (uCont.x > 0.5 && fw > 1e-5)                            // Contours; zonas planas (Edge Taper a 0): sin curva
	{
		float dd = abs(fract(f + 0.5) - 0.5) / fw;
		vec4 lc = uCont.w > 0.5 ? mix(uLineCol, uLineCol2, clamp(vH, 0.0, 1.0)) : uLineCol;
		float a = clamp(uCont.z * 0.5 - dd + 0.5, 0.0, 1.0) * lc.a * step(0.5 / max(uCont.y, 1.0), vH);
		c = vec4(lc.rgb * a, a) + c * (1.0 - a);
	}
	fragColor = TDOutputSwizzle(c * vV);
}
'''
EDGE_V = '''// edges_mat (vertex): una instancia = un tramo de una línea de la rejilla; la tira se ensancha en px de pantalla
uniform vec4 uEdge;     // x = ancho (px), y = sesgo hacia la cámara (mundo), z = modo (0 filas, 1 columnas, 2 rejilla)
uniform vec4 uRes;
out vec2 vData;         // x = px de través (con signo), y = medio ancho
out float vH;
out float vV;
''' + COMMON + '''
vec2 toPx(vec4 c) { return c.xy / c.w * uRes.xy * 0.5; }
void main()
{
	int i = TDInstanceID();
	int nc = int(uGrid.x + 0.5), nr = int(uGrid.y + 0.5);
	int mode = int(uEdge.z + 0.5);
	int nrow = nr * (nc - 1);                                  // tramos de las filas (Grid: primero las filas)
	ivec2 ia, ib;
	if (mode == 0 || (mode == 2 && i < nrow))
	{
		ia = ivec2(i % (nc - 1), i / (nc - 1));                // fila: de la columna c a la c + 1
		ib = ia + ivec2(1, 0);
	}
	else
	{
		int j = mode == 2 ? i - nrow : i;
		ia = ivec2(j % nc, j / nc);                            // columna: de la fila r a la r + 1
		ib = ia + ivec2(0, 1);
	}
	vec3 a = GridPos(ia);
	vec3 b = GridPos(ib);
	mat4 C = uTDMats[TDCameraIndex()].cam, Pm = uTDMats[TDCameraIndex()].proj;
	vec4 va = C * vec4(a, 1.0);
	vec4 vb = C * vec4(b, 1.0);
	va.xyz += normalize(-va.xyz) * uEdge.y;                    // sesgo en el espacio de la cámara (shape3D)
	vb.xyz += normalize(-vb.xyz) * uEdge.y;
	vec4 ca = Pm * va;
	vec4 cb = Pm * vb;
	vec3 P0 = TDPos();
	float u = clamp(P0.x + 0.5, 0.0, 1.0);
	float side = P0.y > 0.0 ? 1.0 : -1.0;
	vec2 dir = toPx(cb) - toPx(ca);
	dir = dot(dir, dir) > 1e-8 ? normalize(dir) : vec2(1.0, 0.0);
	float hw = uEdge.x * 0.5 + 1.0;                            // +1 px de borde suave
	vec4 c0 = mix(ca, cb, u);
	vec2 off = vec2(-dir.y, dir.x) * side * hw + dir * (u * 2.0 - 1.0) * hw * 0.5;   // ancho + media tapa en los extremos
	c0.xy += off / (uRes.xy * 0.5) * c0.w;
	gl_Position = c0;
	vData = vec2(side * hw, hw);
	vH = mix(GridH(ia), GridH(ib), u);
	vV = FadeD(-mix(va.z, vb.z, u));
}
'''
EDGE_P = '''// edges_mat (pixel): borde suave de 1 px, Color by Height y Far Fade; premultiplicado
uniform vec4 uLineCol;
uniform vec4 uLineCol2;
uniform vec4 uEdge2;    // x = Color by Height
in vec2 vData;
in float vH;
in float vV;
out vec4 fragColor;
void main()
{
	TDCheckDiscard();
	vec4 lc = uEdge2.x > 0.5 ? mix(uLineCol, uLineCol2, clamp(vH, 0.0, 1.0)) : uLineCol;
	float a = clamp(vData.y - abs(vData.x), 0.0, 1.0) * lc.a * vV;
	if (a < 0.002) discard;
	fragColor = TDOutputSwizzle(vec4(lc.rgb * a, a));
}
'''
PT_V = '''// points_mat (vertex): un quad en px por vértice de la rejilla (cada Step), con sesgo hacia la cámara
uniform vec4 uPt;       // x = tamaño (px), y = sesgo (mundo), z = Step, w = puntos por fila
uniform vec4 uRes;
out vec2 vLocal;        // px desde el centro
out float vH;
out float vV;
''' + COMMON + '''
void main()
{
	int i = TDInstanceID();
	int s = int(uPt.z + 0.5), npr = int(uPt.w + 0.5);
	ivec2 c = ivec2(i % npr, i / npr) * s;
	vec3 p = GridPos(c);
	vH = GridH(c);
	mat4 C = uTDMats[TDCameraIndex()].cam, Pm = uTDMats[TDCameraIndex()].proj;
	vec4 v = C * vec4(p, 1.0);
	vV = FadeD(-v.z);
	float r = uPt.x * 0.5 + 1.0;
	// el punto entero delante de la ladera: se acerca a la cámara su propio radio (px → mundo a su profundidad)
	float wpp = 2.0 * (Pm * v).w / (Pm[1][1] * uRes.y);
	v.xyz += normalize(-v.xyz) * max(uPt.y, r * wpp * 1.5);
	vec4 cc = Pm * v;
	vLocal = TDPos().xy * 2.0 * r;
	cc.xy += vLocal / (uRes.xy * 0.5) * cc.w;
	gl_Position = cc;
}
'''
PT_P = '''// points_mat (pixel): Circle / Square / Diamond / Cross con borde suave, Color by Height y Far Fade; premultiplicado
uniform vec4 uPt;       // x = tamaño (px)
uniform vec4 uPt2;      // x = forma (0 circle, 1 square, 2 diamond, 3 cross), y = Color by Height
uniform vec4 uPtCol;
uniform vec4 uPtCol2;
in vec2 vLocal;
in float vH;
in float vV;
out vec4 fragColor;
void main()
{
	TDCheckDiscard();
	float R = uPt.x * 0.5;
	vec2 q = abs(vLocal);
	int sh = int(uPt2.x + 0.5);
	float d = sh == 0 ? length(vLocal) - R
			: sh == 1 ? max(q.x, q.y) - R
			: sh == 2 ? (q.x + q.y) * 0.7071 - R * 0.7071
			: min(max(q.x - R, q.y - R * 0.3), max(q.x - R * 0.3, q.y - R));
	vec4 col = uPt2.y > 0.5 ? mix(uPtCol, uPtCol2, clamp(vH, 0.0, 1.0)) : uPtCol;
	float a = clamp(0.5 - d, 0.0, 1.0) * col.a * vV;
	if (a < 0.002) discard;
	fragColor = TDOutputSwizzle(vec4(col.rgb * a, a));
}
'''

def samplers(m, items):
	m.seq.sampler.numBlocks = len(items)
	for i, (sname, top) in enumerate(items):
		setpar(m, 'sampler%dname' % i, sname)
		setpar(m, 'sampler%dtop' % i, top)

def material(name, vtext, ptext, x, y):
	v = shader(name + '_vertex', vtext, x, y + 150)
	p = shader(name + '_pixel', ptext, x + 175, y + 150)
	m = make(glslMAT, name, x, y)
	setpar(m, 'vdat', v.name)
	setpar(m, 'pdat', p.name)
	setpar(m, 'blending', True)
	setpar(m, 'srcblend', 'one')
	setpar(m, 'destblend', 'omsa')
	setpar(m, 'cullface', 'neither')
	for d in list(m.docked):
		if d not in (v, p):
			d.destroy()
	return m

TRI_BATCH = 256
TER = (U + 'height(parent())', P + 'Baseoffset', U + 'hist_frac(parent())')
FADE = (U + 'fade_far(parent())', U + 'fade_band(parent())')
LCOL = tuple(P + 'Linecolor' + c for c in 'rgba')
LCOL2 = tuple(P + 'Linecolor2' + c for c in 'rgba')
RES = (U + 'out_size(parent())[0]', U + 'out_size(parent())[1]')
BIAS = '0.004 * max(%sWidth.eval(), %sDepth.eval())' % (P, P)
fm = material('fill_mat', FILL_V, FILL_P, -425, 600)
samplers(fm, [('sHeight', 'height_map')])
uniforms(fm, [
	('uGrid', GRID),
	('uTer', TER),
	('uTris', (U + 'tris(parent())', str(TRI_BATCH))),
	('uFadeD', FADE),
	('uLight', (U + 'light(parent(), 0)', U + 'light(parent(), 1)', U + 'light(parent(), 2)')),
	('uFillM', ("%r.index(%sFill.eval())" % (FILLS, P), P + 'Gradbands', 'float(%sFaceted)' % P)),
	('uFillCol', tuple(P + 'Fillcolor' + c for c in 'rgba')),
	('uFillCol2', tuple(P + 'Fillcolor2' + c for c in 'rgba')),
	('uLit', (P + 'Litambient', P + 'Litspec', P + 'Litgloss')),
	('uCont', ("float(%sLines.eval() == 'contours')" % P, P + 'Contourcount', U + 'line_width(parent())', 'float(%sLinegrad)' % P)),
	('uLineCol', LCOL),
	('uLineCol2', LCOL2),
])
# Contours con X-ray: la superficie sin profundidad (se ven también las curvas de detrás)
setexpr(fm, 'depthtest', "not (%sLines.eval() == 'contours' and %sHidden.eval() == 'xray')" % (P, P))
setexpr(fm, 'depthwriting', "not (%sLines.eval() == 'contours' and %sHidden.eval() == 'xray')" % (P, P))
em = material('edges_mat', EDGE_V, EDGE_P, -75, 600)
samplers(em, [('sHeight', 'height_map')])
uniforms(em, [
	('uGrid', GRID),
	('uTer', TER),
	('uEdge', (U + 'line_width(parent())', BIAS, U + 'line_mode(parent())')),
	('uEdge2', ('float(%sLinegrad)' % P,)),
	('uFadeD', FADE),
	('uRes', RES),
	('uLineCol', LCOL),
	('uLineCol2', LCOL2),
])
setpar(em, 'depthwriting', False)
setexpr(em, 'depthtest', "%sHidden.eval() == 'hide'" % P)
pm = material('points_mat', PT_V, PT_P, 275, 600)
samplers(pm, [('sHeight', 'height_map')])
uniforms(pm, [
	('uGrid', GRID),
	('uTer', TER),
	('uPt', (P + 'Pointsize', BIAS, U + 'pt_step(parent())', U + 'pt_dims(parent())[0]')),
	('uPt2', ("['circle', 'square', 'diamond', 'cross'].index(%sPointshape.eval())" % P, 'float(%sPointgrad)' % P)),
	('uFadeD', FADE),
	('uPtCol', tuple(P + 'Pointcolor' + c for c in 'rgba')),
	('uPtCol2', tuple(P + 'Pointcolor2' + c for c in 'rgba')),
	('uRes', RES),
])
setpar(pm, 'depthwriting', False)
setexpr(pm, 'depthtest', "%sHidden.eval() == 'hide'" % P)

# ---------------------------------------------------------------------------
# 5. Geometría instanciada (moldes que solo cocinan una vez)
# ---------------------------------------------------------------------------
TRIS = '''# tris: molde del relleno, %d triángulos sueltos: punto = (esquina 0..2, nº en el lote, 0)
def onSetupParameters(scriptOp):
	return


def onPulse(par):
	return


def onCook(scriptOp):
	scriptOp.clear()
	for j in range(%d):
		poly = scriptOp.appendPoly(3, closed=True, addPoints=True)
		for k in range(3):
			poly[k].point.P = (float(k), float(j), 0.0)
	return
''' % (TRI_BATCH, TRI_BATCH)
fg = make(geometryCOMP, 'fill_geo', -425, 0)
for o in list(fg.children):
	if o.name not in ('tris', 'tris_script'):
		o.destroy()
tsd = make(textDAT, 'tris_script', -175, 0, fg)
tsd.par.language = 'python'
tsd.text = TRIS
tso = make(scriptSOP, 'tris', 0, 0, fg)
setpar(tso, 'callbacks', 'tris_script')
for d in list(tso.docked):
	if d is not tsd:
		d.destroy()
tso.render = tso.display = True
setpar(fg, 'material', 'fill_mat')
setpar(fg, 'instancing', True)
setpar(fg, 'instancecountmode', 'manual')
setexpr(fg, 'numinstances', 'max(1, -(-%stris(parent()) // %d))' % (U, TRI_BATCH))
setpar(fg, 'drawpriority', 3)                              # el número más alto se dibuja antes

eg = make(geometryCOMP, 'edges_geo', -75, 0)
for o in list(eg.children):
	if o.name != 'strip':
		o.destroy()
st = make(rectangleSOP, 'strip', 0, 0, eg)
setpar(st, 'sizex', 1.0)
setpar(st, 'sizey', 1.0)
st.render = st.display = True
setpar(eg, 'material', 'edges_mat')
setpar(eg, 'instancing', True)
setpar(eg, 'instancecountmode', 'manual')
setexpr(eg, 'numinstances', 'max(1, %ssegs(parent()))' % U)
setpar(eg, 'drawpriority', 1)

pgo = make(geometryCOMP, 'points_geo', 275, 0)
for o in list(pgo.children):
	if o.name != 'quad':
		o.destroy()
qd = make(rectangleSOP, 'quad', 0, 0, pgo)
setpar(qd, 'sizex', 1.0)
setpar(qd, 'sizey', 1.0)
qd.render = qd.display = True
setpar(pgo, 'material', 'points_mat')
setpar(pgo, 'instancing', True)
setpar(pgo, 'instancecountmode', 'manual')
setexpr(pgo, 'numinstances', 'max(1, %spt_count(parent()))' % U)
setpar(pgo, 'drawpriority', 0)

# ---------------------------------------------------------------------------
# 6. Cámara y render
# ---------------------------------------------------------------------------
orb = make(nullCOMP, 'cam_orbit', 275, 150)
setexpr(orb, 'ry', U + 'cam_azim(parent())')
cam = make(cameraCOMP, 'cam1', 450, 150)
if not cam.inputCOMPConnectors[0].connections:
	orb.outputCOMPConnectors[0].connect(cam)                # parentesco 3D: la cámara cuelga del Null
setpar(cam, 'tx', 0.0)
setexpr(cam, 'ty', U + 'cam_height(parent())')
setexpr(cam, 'tz', U + 'cam_dist(parent())')
setexpr(cam, 'rx', '-%sCamtilt.eval()' % P)                # rx < 0: mira hacia abajo
setexpr(cam, 'projection', P + 'Projection')
setexpr(cam, 'fov', P + 'Fov')
setexpr(cam, 'orthowidth', P + 'Orthosize')
setpar(cam, 'near', 0.05)
setexpr(cam, 'far', U + 'far(parent())')
rd = make(renderTOP, 'render1', 625, 0)
setexpr(rd, 'geometry', U + 'geos(parent())')
setpar(rd, 'camera', 'cam1')
setpar(rd, 'lights', '')
setpar(rd, 'bgcolora', 0.0)
setpar(rd, 'outputresolution', 'custom')
setexpr(rd, 'resolutionw', RES[0])
setexpr(rd, 'resolutionh', RES[1])
setexpr(rd, 'antialias', P + 'Antialias')
setpar(rd, 'format', 'rgba16float')
no = make(nullTOP, 'null_out', 800, 0)
no.inputConnectors[0].connect(rd)
o1 = make(outTOP, 'out1', 975, 0)
o1.inputConnectors[0].connect(no)
o1.par.label = 'terrain'
comp.par.opviewer = './null_out'
print('build1: hecho')
