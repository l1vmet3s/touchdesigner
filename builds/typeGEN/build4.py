# typeGEN — build4: Grid (rejilla X × Y), Coverage y cambios a beat / con el golpe del audio (in1)
# Ejecutar DENTRO del COMP, DESPUÉS de build1 → build2 → build3.
#
#   Grid: Columns × Rows celdas (Gap X / Y, negativos = solapadas; Margin). Rows Mode (1.2): Divide Canvas = el alto
#   se reparte; Lines = filas como las líneas de un párrafo (Line Distance × tamaño real de la letra; la celda mide
#   columna × alto del lienzo: la letra no cambia) y Fill Canvas pone las que hacen falta para cubrir el lienzo.
#   Alternate Direction: filas alternas con el Travel al revés. El periodo del recorrido va por celda (cell_tex).
#   Repeat = la composición elegida en cada celda (en Path, con Stagger:
#   cada celda más adelante en el recorrido); Distribute = un segmento por celda (en orden o al azar; las celdas que
#   sobran repiten textos o quedan vacías). Cada celda se maqueta con su tamaño (layout_size) y el shader le suma su
#   origen (cell_tex, fila 1). Coverage: cuántas celdas se ven, en un orden (centro, lados, azar, barridos), con
#   Softness; fuente Manual / Audio Level / Beat Build / Beat Pulse, calculada en el shader (sin Python por frame).
#   Change: cada N beats o con el golpe del audio, cambian las celdas que se ven (nueva semilla, origen o sentido)
#   con un fundido en beats, y / o se reparten de nuevo los textos (sin volver a medir: maquetas en caché).
#   Audio (1.1, audio común: Text DAT audiomod = builds/_shared/audiomod_module.py, bloque AUDIOMOD): in1 o un
#   audioCTRL sin cable, 4 bandas, Hit Band; golpes → audiomod.on_hit → util.on_hit_extra (Every N Hits, Change).
#   Coverage Source Audio Level = la banda Full. Modulate (6 slots) solo para lo que no vuelve a maquetar: Coverage
#   (Min / Max / Softness), Path Travel / Spin / Pulse / Rotation / Line Width; con un slot activo el render no se congela.

comp = me.parent()
VERSION = '1.2.1'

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
	base = parent or comp
	o = base.op(name)
	if o is not None and o.OPType != optype.__name__:
		for d in list(o.docked):
			d.dock = None
		o.destroy()
		o = None
	if o is None:
		o = base.create(optype, name)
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
	for x in comp.customPages:
		if x.name == name:
			return x
	return comp.appendCustomPage(name)

def _get(name, create):
	p = getattr(comp.par, name, None)
	if p is not None:
		return p, False
	return create()[0], True

def num(pg, kind, name, label, default, lo, hi, clamp=(True, False)):
	p, new = _get(name, lambda: (pg.appendInt if kind == 'i' else pg.appendFloat)(name, label=label))
	p.label = label
	p.default = default
	p.min = p.normMin = lo
	p.max = p.normMax = hi
	p.clampMin, p.clampMax = clamp
	if new:
		p.val = default
	return p

def menu(pg, name, label, names, labels, default):
	p, new = _get(name, lambda: pg.appendMenu(name, label=label))
	p.label = label
	p.menuNames, p.menuLabels = names, labels
	p.default = default
	if new or str(p.eval()) not in names:
		p.val = default
	return p

def toggle(pg, name, label, default):
	p, new = _get(name, lambda: pg.appendToggle(name, label=label))
	p.label = label
	p.default = default
	if new:
		p.val = default
	return p

def text(pg, name, label, default):
	p, new = _get(name, lambda: pg.appendStr(name, label=label))
	p.label = label
	p.default = default
	if new:
		p.val = default
	return p

def pulse(pg, name, label):
	p, new = _get(name, lambda: pg.appendPulse(name, label=label))
	p.label = label
	return p

def section(p):
	try:
		p.startSection = True
	except Exception:
		pass

def en(p, expr):
	for sp in (p.tuplet if len(p.tuplet) > 1 else [p]):
		sp.enableExpr = expr

def sort_page(pg, names):
	try:
		pg.sort(*[n for n in names if getattr(comp.par, n, None) is not None])
	except Exception as e:
		print('build4: AVISO, no pude ordenar {}: {}'.format(pg.name, e))

BEATS = (['0.25', '0.5', '1', '2', '4', '8', '16', '32'], ['1/4', '1/2', '1', '2', '4', '8', '16', '32'])
FADES = (['0', '0.25', '0.5', '1', '2', '4'], ['Cut', '1/4', '1/2', '1', '2', '4'])
G = 'me.par.Grid'

# ---------------------------------------------------------------------------
# 1. Parámetros: Grid y Audio
# ---------------------------------------------------------------------------
pg = page('Grid')
toggle(pg, 'Grid', 'Grid', False)
en(num(pg, 'i', 'Gridcols', 'Columns', 3, 1, 16, (True, True)), G)
en(num(pg, 'i', 'Gridrows', 'Rows', 3, 1, 64, (True, True)), G + " and not (me.par.Gridrowsmode == 'lines' and me.par.Gridfillcanvas)")
en(num(pg, 'f', 'Gridgap', 'Gap X (× short side)', 0.02, -0.3, 0.3, (False, False)), G)
en(num(pg, 'f', 'Gridmargin', 'Margin (× short side)', 0.04, 0.0, 0.3, (True, False)), G)
LN = " and me.par.Gridrowsmode == 'lines'"
new = getattr(comp.par, 'Gridgapy', None) is None
p = num(pg, 'f', 'Gridgapy', 'Gap Y (× short side)', 0.02, -0.3, 0.3, (False, False))
if new:
	p.val = comp.par.Gridgap.eval()                   # hasta la 1.1, un solo Gap para los dos ejes
en(menu(pg, 'Gridrowsmode', 'Rows Mode', ['divide', 'lines'], ['Divide Canvas', 'Lines (text spacing)'], 'divide'), G)
en(p, G + " and me.par.Gridrowsmode != 'lines'")
en(num(pg, 'f', 'Gridline', 'Line Distance (× letter size)', 0.9, 0.2, 2.0, (True, False)), G + LN)
en(toggle(pg, 'Gridfillcanvas', 'Fill Canvas (auto rows)', True), G + LN)
p = menu(pg, 'Gridmode', 'Mode', ['repeat', 'distribute'], ['Repeat Composition', 'Distribute Segments'], 'repeat')
en(p, G)
section(p)
en(menu(pg, 'Gridorder', 'Text Order', ['sequential', 'random'], ['Sequential', 'Random'], 'sequential'), G + " and me.par.Gridmode == 'distribute'")
en(menu(pg, 'Gridfill', 'Extra Cells', ['cycle', 'empty'], ['Repeat Texts', 'Leave Empty'], 'cycle'), G + " and me.par.Gridmode == 'distribute'")
en(num(pg, 'f', 'Gridstagger', 'Path Stagger (× loop per cell)', 0.0, -0.5, 0.5, (False, False)),
   G + " and me.par.Composition == 'path'")
en(toggle(pg, 'Gridalt', 'Alternate Direction (Path Travel)', False), G + " and me.par.Composition == 'path'")
en(num(pg, 'i', 'Gridseed', 'Seed', 1, 0, 100, (True, False)), G)
en(toggle(pg, 'Gridfit', 'Fit Text to Cell', True), G + " and me.par.Composition != 'path'")

p = menu(pg, 'Gridcovsource', 'Coverage Source', ['manual', 'audio', 'build', 'pulse'],
		 ['Manual', 'Audio Level (in1)', 'Beat Build (Min → Max)', 'Beat Pulse (Max → Min)'], 'manual')
en(p, G)
section(p)
en(num(pg, 'f', 'Gridcoverage', 'Coverage', 1.0, 0.0, 1.0, (True, True)), G + " and me.par.Gridcovsource == 'manual'")
en(num(pg, 'f', 'Gridcovmin', 'Coverage Min', 0.0, 0.0, 1.0, (True, True)), G + " and me.par.Gridcovsource != 'manual'")
en(num(pg, 'f', 'Gridcovmax', 'Coverage Max', 1.0, 0.0, 1.0, (True, True)), G + " and me.par.Gridcovsource != 'manual'")
en(menu(pg, 'Gridcovevery', 'Step / Pulse Every (beats)', BEATS[0], BEATS[1], '1'), G + " and me.par.Gridcovsource in ('build', 'pulse')")
en(menu(pg, 'Gridcovcycle', 'Build Cycle (beats)', BEATS[0], BEATS[1], '4'), G + " and me.par.Gridcovsource == 'build'")
en(menu(pg, 'Gridcovorder', 'Coverage Order', ['center', 'edges', 'random', 'lr', 'tb'],
		['From Center', 'From Edges', 'Random', 'Left → Right', 'Top → Bottom'], 'center'), G)
en(num(pg, 'f', 'Gridcovsoft', 'Softness', 0.0, 0.0, 1.0, (True, True)), G)

p = menu(pg, 'Gridchange', 'Change', ['off', 'cells', 'text', 'both'],
		 ['Off', 'Cells Shown', 'Reroll Text (Distribute)', 'Both'], 'off')
en(p, G)
section(p)
en(menu(pg, 'Gridtrigger', 'Change On', ['beat', 'hit', 'both'], ['Beat', 'Audio Hit (in1)', 'Beat + Hit'], 'beat'),
   G + " and me.par.Gridchange != 'off'")
en(menu(pg, 'Gridevery', 'Every (beats)', BEATS[0], BEATS[1], '4'),
   G + " and me.par.Gridchange != 'off' and me.par.Gridtrigger != 'hit'")
en(menu(pg, 'Gridfade', 'Cells Fade (beats)', FADES[0], FADES[1], '0.5'), G)
en(pulse(pg, 'Gridchangenow', 'Change Now'), G)
sort_page(pg, ['Grid', 'Gridcols', 'Gridrowsmode', 'Gridrows', 'Gridline', 'Gridfillcanvas', 'Gridgap', 'Gridgapy', 'Gridmargin',
			   'Gridmode', 'Gridorder', 'Gridfill', 'Gridstagger', 'Gridalt',
			   'Gridseed', 'Gridfit', 'Gridcovsource', 'Gridcoverage', 'Gridcovmin', 'Gridcovmax', 'Gridcovevery', 'Gridcovcycle',
			   'Gridcovorder', 'Gridcovsoft', 'Gridchange', 'Gridtrigger', 'Gridevery', 'Gridfade', 'Gridchangenow'])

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
amd = make(textDAT, 'audiomod', 800, -1150)
amd.par.language = 'python'
amd.text = AUDIOMOD
amd.viewer = False
amod = amd.module
pg = amod._page(comp, 'Audio')                  # la página común (audiomod.install, sección 3); aquí, lo propio
amod._num(pg, 'Hitevery', 'Every N Hits', 1, 1, 32, (True, False), kind='Int')
comp.par.Hitevery.enableExpr = 'me.par.Audio'

v = getattr(comp.par, 'Version', None)
if v is not None:
	v.readOnly = False
	v.val = VERSION
	v.readOnly = True
ORDER = ['Text', 'Style', 'Layout', 'Path', 'Highlight 1', 'Highlight 2', 'Pill', 'Grid', 'Time', 'Audio', 'Modulate', 'Output', 'About']
try:
	comp.sortCustomPages(*[n for n in ORDER if n in [x.name for x in comp.customPages]])
except Exception as e:
	print('build4: AVISO, no pude ordenar páginas:', e)
print('build4: parámetros OK')

# ---------------------------------------------------------------------------
# 2. util: celdas, reparto, Coverage, cambios, audio (tras la marca: re-ejecutable)
# ---------------------------------------------------------------------------
MARK = chr(10) + '# ---- build4: Grid ----' + chr(10)
UTIL4 = MARK + '''GRID = {}                 # comp.path → celdas, reparto y rangos de Coverage
LINES = {}                # comp.path → Rows Mode Lines: tamaño real de la letra y lo que ocupa una línea (lo, hi) en px
SEGL = {}                 # comp.path → maquetas en caché (Distribute: una por segmento; Repeat: la base)
MAXCELLS = 256
CHANS.append(['cl'])                                # celda de cada letra (el bloque 3 de la instancia: st, cl, sg, ix)


def grid_on(comp):
	return bool(pv(comp, 'Grid', False))


def gstate(comp):
	g = GRID.get(comp.path)
	if g is None:
		g = GRID[comp.path] = {'cov_seed': 0, 'origin': None, 'flip': False, 'text_seed': 0, 'shift': 0,
							   'from': None, 'to': None, 't0': -1e9, 'last_k': None, 'hits': 0, 'hit_t': -1.0}
	return g


def cell_rects(comp):
	"""Celdas (x0, y0, ancho, alto) en px, origen abajo-izquierda; la celda 0 arriba a la izquierda."""
	W, H = canvas(comp)
	if not grid_on(comp):
		return [(0.0, 0.0, float(W), float(H))]
	cols, rows = int(pv(comp, 'Gridcols', 3)), int(pv(comp, 'Gridrows', 3))
	S = float(min(W, H))
	m, gap, gapy = (float(pv(comp, n, 0.0)) * S for n in ('Gridmargin', 'Gridgap', 'Gridgapy'))
	cw = max((W - 2.0 * m - gap * (cols - 1)) / cols, 4.0)
	out = []
	if pv(comp, 'Gridrowsmode', 'divide') == 'lines':
		return [(m + c * (cw + gap), y - H / 2.0, cw, float(H)) for y in line_centers(comp, W, H, rows, cols) for c in range(cols)]
	ch = max((H - 2.0 * m - gapy * (rows - 1)) / rows, 4.0)
	for r in range(rows):
		for c in range(cols):
			out.append((m + c * (cw + gap), H - m - (r + 1) * ch - r * gapy, cw, ch))
	return out[:MAXCELLS]


def line_centers(comp, W, H, rows, cols):
	"""Rows Mode Lines: centro (y, px) de cada fila, de arriba abajo, a Line Distance × tamaño real de la letra.
	Fill Canvas: una fila en el centro del lienzo y todas las que asomen por arriba y por abajo."""
	L = LINES.get(comp.path)
	if L is None:
		s = float(pv(comp, 'Size', 0.1)) * H
		L = {'size': s, 'lo': -s, 'hi': s}
	step = max(float(pv(comp, 'Gridline', 0.9)) * L['size'], 2.0)
	top = max(MAXCELLS // max(cols, 1), 1)
	if pv(comp, 'Gridfillcanvas', True):
		k0 = int(math.ceil((-H / 2.0 - L['hi']) / step))      # fila k en y = H / 2 + k · step: se ve si lo … hi la cruza
		k1 = int(math.floor((H / 2.0 - L['lo']) / step))
		if k1 - k0 + 1 > top:
			k0 = -(top // 2)
			k1 = k0 + top - 1
		if k1 < k0:
			k0 = k1 = 0
		return [H / 2.0 + k * step for k in range(k1, k0 - 1, -1)]
	n = min(rows, top)
	return [H / 2.0 + ((n - 1) / 2.0 - r) * step for r in range(n)]


def line_metrics(comp, out):
	"""Tamaño real de la letra base (tras reducirse si no cabía) y alto que ocupa una línea respecto a su centro."""
	H = layout_size(comp)[1]
	base = [g for g in out if g['st'] == 0 and g.get('seg', 0) >= 0] or out
	if not base:
		LINES.pop(comp.path, None)
		return
	size = max(g['size'] for g in base)
	big = max(g['size'] for g in out)
	cap = max(cap_ratio(comp, g['v']) * g['size'] for g in out)
	y0, y1 = min(g['Y'] for g in out), max(g['Y'] for g in out)
	if out[0].get('P'):
		arr = PATHS[comp.path]['arr']
		d = comp.op('audiomod')
		md = (lambda n: d is not None and getattr(comp.par, 'M1src', None) is not None and d.module.modded(comp, n))
		if float(pv(comp, 'Pathspin', 0.0)) or md('Pathspin') or md('Pathrot'):     # gira: el radio
			r = float(np.hypot(arr[:, 0], arr[:, 1]).max())
			p0, p1 = -r, r
		else:
			a = math.radians(float(pv(comp, 'Pathrot', 0.0)) + float(pv(comp, 'Rotate', 0.0)))
			y = arr[:, 0] * math.sin(a) + arr[:, 1] * math.cos(a)
			p0, p1 = float(y.min()), float(y.max())
		k = 2.0 if md('Pathpulse') else 1.0 + max(float(pv(comp, 'Pathpulse', 0.0)), 0.0)
		off = float(pv(comp, 'Posy', 0.0)) * H
		lo, hi = p0 * k + off + y0 - 0.2 * big, p1 * k + off + y1 + cap
	else:
		lo, hi = y0 - H / 2.0 - 0.2 * big, y1 - H / 2.0 + cap
	LINES[comp.path] = {'size': size, 'lo': lo, 'hi': hi}


def layout_size(comp):
	if grid_on(comp) and pv(comp, 'Gridrowsmode', 'divide') == 'lines':
		W, H = canvas(comp)
		cols, S = int(pv(comp, 'Gridcols', 3)), float(min(W, H))
		m, gap = float(pv(comp, 'Gridmargin', 0.0)) * S, float(pv(comp, 'Gridgap', 0.0)) * S
		return max((W - 2.0 * m - gap * (cols - 1)) / cols, 4.0), float(H)
	r = cell_rects(comp)[0]
	return r[2], r[3]


def path_center(comp):
	W, H = layout_size(comp)
	return W / 2.0 + float(pv(comp, 'Posx', 0.0)) * W, H / 2.0 + float(pv(comp, 'Posy', 0.0)) * H


def assignment(comp, nseg, ncell):
	"""Segmento de cada celda (−1 = vacía)."""
	g = gstate(comp)
	if nseg == 0:
		return [-1] * ncell
	fill = pv(comp, 'Gridfill', 'cycle')
	if pv(comp, 'Gridorder', 'sequential') == 'random':
		rng = np.random.default_rng(int(pv(comp, 'Gridseed', 1)) * 7919 + g['text_seed'])
		if fill == 'empty':
			p = rng.permutation(max(nseg, ncell))
			return [int(x) if x < nseg else -1 for x in p[:ncell]]
		seq = []
		while len(seq) < ncell:                       # vueltas barajadas, sin repetir en la junta
			p = list(rng.permutation(nseg))
			if seq and nseg > 1 and p[0] == seq[-1]:
				p.append(p.pop(0))
			seq.extend(p)
		return [int(x) for x in seq[:ncell]]
	sh = g['shift']
	if fill == 'empty':
		return [(i + sh) % max(nseg, ncell) if (i + sh) % max(nseg, ncell) < nseg else -1 for i in range(ncell)]
	return [(i + sh) % nseg for i in range(ncell)]


_layout_b3 = layout


def layout(comp, segs, W, H):
	"""Con Grid: cada maqueta una sola vez (Repeat: la base; Distribute: una por segmento), en coordenadas de
	celda; las celdas se rellenan después copiando arrays (to_arrays / decorations → tile)."""
	if not grid_on(comp):
		out = _layout_b3(comp, segs, W, H)
		for gl in out:
			gl['cell'] = 0
			gl['unit'] = 0
		return out
	dist = pv(comp, 'Gridmode', 'repeat') == 'distribute'
	units, per = [], []
	for ss in ([[s] for s in segs] if dist else [segs]):
		units.append(fit_cell(comp, _layout_b3(comp, ss, W, H), W, H))
		pd = PATHS.get(comp.path, {})
		per.append((pd.get('P', 1.0), pd.get('off', 0.0)))    # cada texto da la vuelta en su propio periodo
	SEGL[comp.path] = {'mode': 'distribute' if dist else 'repeat', 'nunits': len(units), 'per': per}
	out = []
	for u, L in enumerate(units):
		for gl in L:
			seg = (u if gl.get('seg', 0) >= 0 else gl['seg']) if dist else gl.get('seg', 0)
			out.append(dict(gl, unit=u, cell=u, cp=(gl.get('cp', 0), u), seg=seg))
	return out


def fit_cell(comp, out, W, H):
	"""Fit Text to Cell: si las letras se salen de la celda (menos Margin), se reducen desde su centro."""
	if not out or out[0].get('P') or not pv(comp, 'Gridfit', True):
		return out
	xs, ys = [], []
	for gl in out:
		c, s = math.cos(gl.get('A', 0.0)), math.sin(gl.get('A', 0.0))
		cap = cap_ratio(comp, gl['v']) * gl['size']
		for u, v in ((0.0, 0.0), (gl['adv'], 0.0), (0.0, cap), (gl['adv'], cap)):
			xs.append(gl['X'] + u * c - v * s)
			ys.append(gl['Y'] + u * s + v * c)
	m = float(pv(comp, 'Margin', 0.06)) * min(W, H)
	f = min(1.0, (W - 2.0 * m) / max(max(xs) - min(xs), 1e-3), (H - 2.0 * m) / max(max(ys) - min(ys), 1e-3))
	if f >= 1.0:
		return out
	cx, cy = W / 2.0, H / 2.0
	return [dict(gl, X=cx + (gl['X'] - cx) * f, Y=cy + (gl['Y'] - cy) * f, k=gl['k'] * f, size=gl['size'] * f,
				 adv=gl['adv'] * f) for gl in out]


def cell_units(comp):
	"""Maqueta (unidad) de cada celda: Repeat = todas la 0; Distribute = el reparto (−1 = vacía)."""
	n = len(cell_rects(comp))
	c = SEGL.get(comp.path, {})
	if c.get('mode') == 'distribute':
		return assignment(comp, c.get('nunits', 0), n)
	return [0] * n


def cell_periods(comp, units):
	"""(periodo, desvío) del recorrido de cada celda: los de su texto."""
	per = SEGL.get(comp.path, {}).get('per') or [(1.0, 0.0)]
	return [per[u] if 0 <= u < len(per) else per[0] for u in units]


def _tile(comp, a, unit, xkey, cellkey):
	"""Arrays de las unidades → arrays de todas las celdas (numpy); Stagger suma a la posición en el trazo."""
	units = cell_units(comp)
	where = {}
	I, C = [], []
	for i, u in enumerate(units):
		if u < 0:
			continue
		if u not in where:
			where[u] = np.nonzero(unit == u)[0]
		if len(where[u]):
			I.append(where[u])
			C.append(np.full(len(where[u]), i, dtype=np.float32))
	if not I:
		b = {ch: v[:1].copy() for ch, v in a.items()}
		for ch in ('gk', 'ca', 'ka', 'dl', 'dh'):
			if ch in b:
				b[ch][:] = 0.0
		return b, 0
	I, C = np.concatenate(I), np.concatenate(C)
	b = {ch: v[I] for ch, v in a.items()}
	b[cellkey] = C
	stag = float(pv(comp, 'Gridstagger', 0.0))
	if stag and pv(comp, 'Composition', 'center') == 'path':
		per = cell_periods(comp, units)
		b[xkey] = b[xkey] + C * stag * np.array([q[0] for q in per], dtype=np.float32)[C.astype(np.int64)]
	return b, len(I)


_to_arrays_b1 = to_arrays


def to_arrays(comp, out):
	a = _to_arrays_b1(comp, out)
	a['cl'] = np.zeros_like(a['st'])
	if not grid_on(comp) or not out:
		return a
	line_metrics(comp, out)
	SEGL.setdefault(comp.path, {})['ga'] = (a, np.array([gl.get('unit', 0) for gl in out]))
	b, n = _tile(comp, a, SEGL[comp.path]['ga'][1], 'gx', 'cl')
	SEGL[comp.path]['nglyphs'] = n
	return b


_decorations_b3 = decorations


def decorations(comp, out):
	n = _decorations_b3(comp, out)
	if not grid_on(comp) or not n:
		SEGL.get(comp.path, {}).pop('da', None)       # sin adornos: que un nuevo reparto no traiga los viejos
		return n
	a = DECO[comp.path]
	SEGL.setdefault(comp.path, {})['da'] = (a, a['d1'].astype(np.int64))
	DECO[comp.path], m = _tile(comp, a, SEGL[comp.path]['da'][1], 'dx', 'd1')
	return m


_box_b3 = _box


def _box(comp, grp):
	b = _box_b3(comp, grp)
	b['cell'] = grp[0].get('cell', 0)
	return b


def _emit(D, b, cx, cy, hl, hh, w, rnd, col, kind):
	"""(build3 + la celda en el bloque 3: d1)"""
	if b['P']:
		X, Y, A = cx, cy, 0.0
	else:
		c, s = math.cos(b['a']), math.sin(b['a'])
		X, Y, A = b['ox'] + cx * c - cy * s, b['oy'] + cx * s + cy * c, b['a']
	D.append((X, Y, A, 0.0, max(hl, 0.0), max(hh, 0.0), w, rnd) + tuple(col) + (kind, float(b.get('cell', 0)), 0.0, 0.0))


# ---- Coverage: un rango 0–1 por celda (el shader compara con la cobertura) ----
def ranks(comp):
	rects = cell_rects(comp)
	n = len(rects)
	g = gstate(comp)
	order = pv(comp, 'Gridcovorder', 'center')
	cx = np.array([r[0] + r[2] / 2.0 for r in rects])
	cy = np.array([r[1] + r[3] / 2.0 for r in rects])
	jitter = np.random.default_rng(int(pv(comp, 'Gridseed', 1)) + 17 * g['cov_seed']).random(n) * 1e-3
	if order == 'random':
		key = np.random.default_rng(int(pv(comp, 'Gridseed', 1)) * 7919 + g['cov_seed']).random(n)
	elif order in ('center', 'edges'):
		W, H = canvas(comp)
		o = g['origin']
		ox, oy = (cx[o], cy[o]) if o is not None and o < n else (W / 2.0, H / 2.0)
		key = np.hypot(cx - ox, cy - oy) + jitter
		if order == 'edges':
			key = -key
	elif order == 'lr':
		key = cx * 1e3 - cy
	else:
		key = -cy * 1e3 + cx
	if order in ('lr', 'tb') and g['flip']:
		key = -key
	idx = np.argsort(key, kind='stable')
	r = np.zeros(n, dtype=np.float32)
	r[idx] = (np.arange(n, dtype=np.float32) + 0.5) / float(max(n, 1))   # centro de su tramo: se ven round(Coverage × n)
	return r


def cells_update(comp, t0=None):
	"""Rangos (de → a, desde el beat t0) y orígenes de las celdas → cell_tex."""
	g = gstate(comp)
	new = ranks(comp)
	if t0 is None or g['to'] is None or len(g['to']) != len(new):
		g['from'], g['to'], g['t0'] = new, new, -1e9
	else:
		g['from'], g['to'], g['t0'] = g['to'], new, t0
	ct = comp.op('cell_tex')
	if ct is not None:
		ct.cook(force=True)


def fill_cells(scriptOp):
	"""onCook de cell_tex: fila 0 = (rango de, rango a, beat de inicio, sentido del Travel ±1);
	fila 1 = (origen x0, y0 en px, periodo y desvío del recorrido de su texto)."""
	comp = scriptOp.parent()
	rects = cell_rects(comp)
	n = len(rects)
	g = gstate(comp)
	a = np.zeros((2, max(n, 1), 4), dtype=np.float32)
	if g['to'] is not None and len(g['to']) == n:
		a[0, :n, 0] = g['from']
		a[0, :n, 1] = g['to']
		a[0, :n, 2] = g['t0']
	per = cell_periods(comp, cell_units(comp)) if grid_on(comp) else [(1.0, 0.0)] * n
	cols = max(int(pv(comp, 'Gridcols', 3)), 1)
	alt = bool(pv(comp, 'Gridalt', False))
	for i, r in enumerate(rects):
		a[0, i, 3] = -1.0 if alt and (i // cols) % 2 else 1.0
		a[1, i] = (r[0], r[1], per[i][0], per[i][1])
	scriptOp.copyNumpyArray(a)


def grid_uniforms(comp):
	"""uCov = (fuente, Coverage, Min, Max); uCov2 = (Softness, Every, Cycle, fundido en beats);
	uGrid = (Grid, nº de celdas (CHOP state), segmentos del trazo, ·)."""
	src = ['manual', 'audio', 'build', 'pulse'].index(pv(comp, 'Gridcovsource', 'manual'))
	on = grid_on(comp)
	return ((float(src) if on else 0.0), (float(pv(comp, 'Gridcoverage', 1.0)) if on else 1.0),
			float(pv(comp, 'Gridcovmin', 0.0)), float(pv(comp, 'Gridcovmax', 1.0)),
			float(pv(comp, 'Gridcovsoft', 0.0)), float(pv(comp, 'Gridcovevery', '1')), float(pv(comp, 'Gridcovcycle', '4')),
			float(pv(comp, 'Gridfade', '0.5')), float(on))


# ---- cambios a beat / con el golpe ----
def beats_now(comp):
	nb = comp.op('null_beats')
	return float(nb[0].eval()) if nb is not None and nb.numChans else 0.0


def change(comp, manual=False):
	"""Change: otras celdas (semilla / origen / sentido, con fundido) y / o otro reparto de textos.
	Change Now con Change = Off hace las dos cosas."""
	if not grid_on(comp):
		return
	what = pv(comp, 'Gridchange', 'off')
	if manual and what == 'off':
		what = 'both'
	g = gstate(comp)
	n = len(cell_rects(comp))
	if what in ('cells', 'both'):
		order = pv(comp, 'Gridcovorder', 'center')
		if order == 'random':
			g['cov_seed'] += 1
		elif order in ('center', 'edges'):
			rng = np.random.default_rng(int(pv(comp, 'Gridseed', 1)) * 31 + g['cov_seed'])
			g['cov_seed'] += 1
			cand = [i for i in range(n) if i != g['origin']] or [0]
			g['origin'] = int(rng.choice(cand))
		else:
			g['flip'] = not g['flip']
		cells_update(comp, t0=beats_now(comp))
		fade = float(pv(comp, 'Gridfade', '0.5'))
		frames = int(fade / max(rate(comp), 1e-3) * project.cookRate) + 4
		wake(comp, frames)
	if what in ('text', 'both') and pv(comp, 'Gridmode', 'repeat') == 'distribute':
		if pv(comp, 'Gridorder', 'sequential') == 'random':
			g['text_seed'] += 1
		else:
			g['shift'] += 1
		reassign(comp)


def reassign(comp):
	"""Otro reparto de textos: solo se vuelven a rellenar las celdas desde los arrays de las maquetas."""
	c = SEGL.get(comp.path, {})
	if 'ga' not in c:
		compose(comp)
		return
	DATA[comp.path], n = _tile(comp, c['ga'][0], c['ga'][1], 'gx', 'cl')
	comp.op('glyph_chop').cook(force=True)
	nd = 0
	if 'da' in c:
		DECO[comp.path], nd = _tile(comp, c['da'][0], c['da'][1], 'dx', 'd1')
		comp.op('deco_chop').cook(force=True)
	comp.op('cell_tex').cook(force=True)              # el periodo de cada celda es el de su texto
	st = comp.op('state')
	st.par.const1value = n
	for j in range(st.seq.const.numBlocks):
		if getattr(st.par, 'const%dname' % j).eval() == 'decos':
			getattr(st.par, 'const%dvalue' % j).val = nd
	wake(comp)


def trig_has(comp, kind):
	t = pv(comp, 'Gridtrigger', 'beat')
	return t == kind or t == 'both'


def grid_tick(comp):
	"""Cada frame (µs): ¿ha empezado otro bloque de Every beats?"""
	if not grid_on(comp) or pv(comp, 'Gridchange', 'off') == 'off' or not trig_has(comp, 'beat'):
		return
	g = gstate(comp)
	k = int(beats_now(comp) // max(float(pv(comp, 'Gridevery', '4')), 1e-3))
	if g['last_k'] is None:
		g['last_k'] = k                               # al activar, espera al siguiente
	elif k != g['last_k']:
		g['last_k'] = k
		change(comp)


# ---- audio (1.1: audio común, audiomod) ----
def val(comp, name):
	"""El par o su Modulate: audiomod reescribe las lecturas de los destinos a val()."""
	d = comp.op('audiomod')
	return d.module.val(comp, name) if d is not None else comp.par[name].eval()


def am_moving(comp):
	"""¿Algún slot de Modulate actúa? (entonces el render no se congela)."""
	d = comp.op('audiomod')
	if d is None or getattr(comp.par, 'M1src', None) is None:
		return False
	m = d.module
	return any(comp.par['M%dsrc' % i].eval() != 'off' and m._acts(comp, i) for i in range(1, m.SLOTS + 1))


def on_hit_extra(comp):
	"""Desde audiomod.on_hit (ya ha contado el golpe: CHOP hit, Hits, mínimo 0,12 s); cada Every N Hits, Change."""
	if not pv(comp, 'Audio', False):
		return
	g = gstate(comp)
	g['hits'] += 1
	if grid_on(comp) and pv(comp, 'Gridchange', 'off') != 'off' and trig_has(comp, 'hit'):
		if g['hits'] % max(int(pv(comp, 'Hitevery', 1)), 1) == 0:
			change(comp)


_moving_b2 = moving


def moving(comp):
	if _moving_b2(comp) or am_moving(comp):
		return True
	return grid_on(comp) and pv(comp, 'Gridcovsource', 'manual') != 'manual'


_tick_b1 = tick


def tick(comp):
	_tick_b1(comp)
	grid_tick(comp)


_compose_b3 = compose


def compose(comp):
	out = _compose_b3(comp)
	if grid_on(comp) and 'nglyphs' in SEGL.get(comp.path, {}):
		comp.op('state').par.const1value = SEGL[comp.path]['nglyphs']
	cells_update(comp)
	st = comp.op('state')
	for j in range(st.seq.const.numBlocks):
		if getattr(st.par, 'const%dname' % j).eval() == 'cells':
			getattr(st.par, 'const%dvalue' % j).val = len(cell_rects(comp))
	return out
'''
ut = comp.op('util')
txt = ut.text
if MARK in txt:
	txt = txt[:txt.index(MARK)]
ut.text = txt + UTIL4

# ---------------------------------------------------------------------------
# 3. Operadores: celdas, audio, estado
# ---------------------------------------------------------------------------
U = "op('util').module."
ccb = make(textDAT, 'cell_cb', 350, -225)
ccb.par.language = 'python'
ccb.text = '''def onSetupParameters(scriptOp):
	return

def onCook(scriptOp):
	op('util').module.fill_cells(scriptOp)
	return
'''
ct = make(scriptTOP, 'cell_tex', 525, -225)
setpar(ct, 'callbacks', ccb.name)
for d in list(ct.docked):
	if d != ccb:
		d.destroy()

i1 = make(inCHOP, 'in1', -600, -1350)
i1.par.label = 'audio'
OLD_AUDIO = ['audio_select', 'audio_mono', 'audio_lowpass', 'audio_band', 'audio_rms', 'audio_gain', 'null_audio',
			 'audio_level', 'audio_lag', 'null_level', 'hit_sub', 'hit_logic', 'null_hit', 'exec_hit']
MOD_T = [('gridcoverage', 'Grid · Coverage', 'Gridcoverage'), ('gridcovmin', 'Grid · Coverage Min', 'Gridcovmin'),
		 ('gridcovmax', 'Grid · Coverage Max', 'Gridcovmax'), ('gridcovsoft', 'Grid · Coverage Softness', 'Gridcovsoft'),
		 ('pathtravel', 'Path · Travel', 'Pathtravel'), ('pathspin', 'Path · Spin', 'Pathspin'),
		 ('pathpulse', 'Path · Pulse', 'Pathpulse'), ('pathpulsedecay', 'Path · Pulse Decay', 'Pathpulsedecay'),
		 ('pathrot', 'Path · Shape Rotation', 'Pathrot'), ('pathlinew', 'Path · Line Width', 'Pathlinew')]
MOD_T = [x for x in MOD_T if getattr(comp.par, x[2], None) is not None]
MOD_DEF = ['gridcoverage', 'pathtravel', 'pathspin', 'pathpulse', 'pathrot', 'gridcovsoft']
NOP = [x.name for x in comp.customPages if x.name not in ('Audio', 'Modulate')]   # solo los destinos elegidos
amod.install(comp, {'auto_targets': True, 'input': 'in1', 'targets': MOD_T, 'defaults': MOD_DEF, 'pos': (-600, -1350),
					'legacy_ops': OLD_AUDIO, 'audio_extra': ['Hitevery'], 'no_pages': NOP})
# nivel del audio en el 4.º canal del reloj de los shaders (uMotion.w)
mg = comp.op('motion')
setpar(mg, 'const3name', 'level')
setexpr(mg, 'const3value', "op('am_level')['full'] if parent().par.Audio else 0")   # Coverage Source Audio Level

# ---------------------------------------------------------------------------
# 4. Shaders: origen de la celda + visibilidad por Coverage (parches idempotentes)
# ---------------------------------------------------------------------------
GRID_GLSL = '''uniform vec4 uCov;       // fuente (0 Manual, 1 Audio, 2 Build, 3 Pulse), Coverage, Min, Max
uniform vec4 uCov2;      // Softness, Every (beats), Cycle (beats), fundido de las celdas (beats)
uniform vec4 uGrid;      // Grid (1), nº de celdas, segmentos del trazo, ·
uniform sampler2D sCells; // fila 0: rango de, rango a, beat de inicio, sentido; fila 1: origen (px), periodo, desvío

float covAmount()
{
	float src = uCov.x;
	if (src < 0.5) return uCov.y;
	if (src < 1.5) return mix(uCov.z, uCov.w, clamp(uMotion[0].w, 0.0, 1.0));
	float b = uMotion[0].z;
	float ev = max(uCov2.y, 1e-3);
	if (src < 2.5) {
		float cyc = max(uCov2.z, ev);
		float n = max(floor(cyc / ev + 0.5), 1.0);
		float k = floor(mod(b, cyc) / ev);
		return mix(uCov.z, uCov.w, min(k + 1.0, n) / n);
	}
	float k = max(1.0 - fract(b / ev), 0.0);
	return mix(uCov.z, uCov.w, k * k);
}

float cellVis(int ci)
{
	if (uGrid.x < 0.5) return 1.0;
	vec4 r = texelFetch(sCells, ivec2(ci, 0), 0);
	float c = covAmount();
	float s = max(uCov2.x, 1e-3);
	float vf = clamp((c * (1.0 + s) - r.x) / s, 0.0, 1.0);
	float vt = clamp((c * (1.0 + s) - r.y) / s, 0.0, 1.0);
	float f = uCov2.w <= 0.0 ? 1.0 : clamp((uMotion[0].z - r.z) / uCov2.w, 0.0, 1.0);
	return mix(vf, vt, f);
}

// posición a lo largo del trazo con el Travel: periodo, desvío y sentido son los de la celda
float cellPath(int ci, float x)
{
	float P = uPathA.z;
	float o = uPathC.w;
	float d = 1.0;
	if (uGrid.x > 0.5) {
		vec4 c = texelFetch(sCells, ivec2(ci, 1), 0);
		P = c.z;
		o = c.w;
		d = texelFetch(sCells, ivec2(ci, 0), 0).w;
	}
	P = max(P, 1e-3);
	return mod(x + o + d * uMotion[0].x * P, P) - o;
}

vec2 cellOrigin(int ci)
{
	return uGrid.x > 0.5 ? texelFetch(sCells, ivec2(ci, 1), 0).xy : vec2(0.0);
}

'''
NL, TB = chr(10), chr(9)

def patch(dat, reps, mark='cellPath'):
	t = dat.text
	if mark in t:
		return
	for a, b in reps:
		if t.count(a) != 1:
			print('build4: AVISO, {} no tiene {!r} (¿se corrieron build2 y build3?)'.format(dat.name, a[:40]))
			continue
		t = t.replace(a, b, 1)
	dat.text = t

patch(comp.op('glyph_vertex'), [
	('mat2 rot2(float a)', GRID_GLSL + 'mat2 rot2(float a)'),
	(TB + 'vec4 a2 = TDInstanceCustomAttrib2();', TB + 'vec4 a2 = TDInstanceCustomAttrib2();' + NL + TB + 'vec4 a3 = TDInstanceCustomAttrib3();' + NL + TB + 'int ci = int(a3.y + 0.5);'),
	(TB * 2 + 'float P = max(uPathA.z, 1e-3);' + NL + TB * 2 + 'float s = mod(a0.x + uPathC.w + uMotion[0].x * P, P) - uPathC.w;',
	 TB * 2 + 'float s = cellPath(ci, a0.x);'),
	(TB + 'oVert.uv = (a1.xy', TB + 'pos += cellOrigin(ci);' + NL + TB + 'vis *= cellVis(ci);' + NL + TB + 'oVert.uv = (a1.xy'),
])
patch(comp.op('deco_vertex'), [
	('mat2 rot2(float a)', GRID_GLSL + 'mat2 rot2(float a)'),
	(TB + 'float m = 0.5 * a1.z + 1.5;', TB + 'int ci = int(a3.y + 0.5);' + NL + TB + 'float m = 0.5 * a1.z + 1.5;'),
	(TB * 2 + 'float Pp = max(uPathA.z, 1e-3);' + NL + TB * 2 + 'float sc = mod(a0.x + uPathC.w + uMotion[0].x * Pp, Pp) - uPathC.w;',
	 TB * 2 + 'float sc = cellPath(ci, a0.x);'),
	(TB + 'oVert.p = l;', TB + 'pos += cellOrigin(ci);' + NL + TB + 'vis *= cellVis(ci);' + NL + TB + 'oVert.p = l;'),
])
patch(comp.op('path_vertex'), [
	('mat2 rot2(float a)', GRID_GLSL + 'mat2 rot2(float a)'),
	('out Vertex {' + NL + TB + 'float d;' + NL + '} oVert;', 'out Vertex {' + NL + TB + 'float d;' + NL + TB + 'float v;' + NL + '} oVert;'),
	(TB + 'int i = TDInstanceID();', TB + 'int segN = max(int(uGrid.z + 0.5), 1);' + NL + TB + 'int ci = TDInstanceID() / segN;' + NL + TB + 'int i = TDInstanceID() % segN;'),
	(TB + 'vec2 pos = mix(a, b, q.x) + n * oVert.d;', TB + 'vec2 pos = mix(a, b, q.x) + n * oVert.d + cellOrigin(ci);' + NL + TB + 'oVert.v = cellVis(ci);'),
])
pp = comp.op('path_pixel')
t = pp.text
if 'iVert.v' not in t:
	t = t.replace('in Vertex {' + NL + TB + 'float d;' + NL + '} iVert;', 'in Vertex {' + NL + TB + 'float d;' + NL + TB + 'float v;' + NL + '} iVert;', 1)
	t = t.replace('* uLineCol.a;', '* uLineCol.a * iVert.v;', 1)
	pp.text = t

def vec_block(mat, name):
	"""Bloque vec con ese nombre (lo crea al final si no existe)."""
	for b in range(mat.seq.vec.numBlocks):
		if mat.par['vec%dname' % b].eval() == name:
			return b
	b = mat.seq.vec.numBlocks
	mat.seq.vec.numBlocks = b + 1
	setpar(mat, 'vec%dname' % b, name)
	return b

def sampler_block(mat, name):
	for b in range(mat.seq.sampler.numBlocks):
		if mat.par['sampler%dname' % b].eval() == name:
			return b
	b = mat.seq.sampler.numBlocks
	mat.seq.sampler.numBlocks = b + 1
	setpar(mat, 'sampler%dname' % b, name)
	return b

stc = comp.op('state')
if 'cells' not in [getattr(stc.par, 'const%dname' % j).eval() for j in range(stc.seq.const.numBlocks)]:
	j = stc.seq.const.numBlocks                       # al final: build3 añade los suyos por nombre
	stc.seq.const.numBlocks = j + 1
	setpar(stc, 'const%dname' % j, 'cells')
	setpar(stc, 'const%dvalue' % j, 1)

GU = U + 'grid_uniforms(parent())[%d]'
for mname in ('glyph_mat', 'deco_mat', 'path_mat'):
	m_ = comp.op(mname)
	for name, idx in (('uCov', (0, 1, 2, 3)), ('uCov2', (4, 5, 6, 7)), ('uGrid', (8, None, None, None))):
		b = vec_block(m_, name)
		for cn, k in zip('xyzw', idx):
			if k is not None:
				setexpr(m_, 'vec%dvalue%s' % (b, cn), GU % k)
			elif name == 'uGrid' and cn == 'z':
				setexpr(m_, 'vec%dvalue%s' % (b, cn), "op('state')['pathsegs']")
			elif name == 'uGrid' and cn == 'y':
				setexpr(m_, 'vec%dvalue%s' % (b, cn), "op('state')['cells']")
			else:
				setpar(m_, 'vec%dvalue%s' % (b, cn), 0)
	b = sampler_block(m_, 'sCells')
	setpar(m_, 'sampler%dtop' % b, 'cell_tex')
	setpar(m_, 'sampler%dfilter' % b, 'nearest')

# bloque 3 de las letras: (estilo, celda, segmento, índice)
gg_ = comp.op('glyph_geo')
for cn, ch in zip('xyzw', ('st', 'cl', 'sg', 'ix')):
	setpar(gg_, 'instance3custom%s' % cn, ch)
# Show Path: un trazo por celda
setexpr(comp.op('path_geo'), 'numinstances', "int(op('state')['pathsegs']) * int(op('state')['cells'])")

pe4 = make(parameterexecuteDAT, 'param_exec4', 700, 600)
setpar(pe4, 'op', '..')
setpar(pe4, 'pars', 'Gridchangenow')
setpar(pe4, 'onpulse', True)
setpar(pe4, 'valuechange', False)
pe4.text = '''def onValueChange(par, prev):
	return

def onPulse(par):
	op('util').module.change(parent(), manual=True)
	return

def onValuesChanged(changes):
	return

def onExpressionChange(par, val, prev):
	return

def onExportChange(par, val, prev):
	return

def onEnableChange(par, val, prev):
	return
'''
pe4.cook(force=True)

# ---------------------------------------------------------------------------
# 5. Arranque
# ---------------------------------------------------------------------------
try:
	comp.clearScriptErrors(recurse=True)
except Exception:
	pass
ut.module.init(comp)
print('build4: OK', VERSION)
