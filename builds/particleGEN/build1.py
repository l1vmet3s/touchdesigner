# particleGEN v2 — build1: partículas 2D en GPU (fase 1: base y rendimiento)
# Ejecutar DENTRO del COMP (Text DAT build1 → Run Script). Idempotente; conserva el panel.
# Sustituye a particleGEN v1 (en tox/Old/particleGEN_v1.tox).
#
#   simseed → fbsim (Feedback) → sim (GLSL, 2W × W: estado | aux) ─┬→ instpos (GLSL, 2 buffers: pos+giro | escala)
#                                                                   │      └→ instscale (Render Select, buffer 1)
#                                                                   └→ instcol (GLSL: color premultiplicado)
#   sprite_gen (GLSL: Soft / Hard / Ring / Square / Spark) | in1 → sprite_src → sprite_pm (premultiplica) → mat1
#   geo1 (rectángulo instanciado, Count) + cam1 (orto) → render1 → null_out → out1
#   turb_rate → turb_speed (Speed CHOP): tiempo de la turbulencia integrado (sin saltos al cambiar la velocidad)
#
# Estado por partícula (sim): izquierda (pos.xy, vel.xy), derecha (age, rebirth, life, parked).
# Amount: cada partícula tiene un rango fijo al azar; viva si rango < Amount. Las que sobran no renacen
# y terminan su vida en Release; las que vuelven a entrar nacen repartidas en Attack.
#
# v2.1: página Modulate. Amount, Motion Speed, Attr Strength, Attr Swirl, Wind y Direction recorren un
# rango Min → Max con Audio Level / Beat Pulse / Beat Random / LFO / Ramp (Off = el parámetro normal).
# Sustituye a Level → Amount / Speed / Attractor (se convierten solos al reconstruir sobre la 2.0).
# Motion Speed escala solo el movimiento: a 0 las partículas se quedan quietas y siguen envejeciendo.
# Birth → Move y Attractor → Animate: Circle / Figure 8 / Wander o Random Jump (un punto al azar de la
# zona Area X / Y en cada intervalo o en cada disparo de Tempo, en X + Y o en un solo eje, con Glide).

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
	c = parent or comp
	o = c.op(name)
	if o is not None and o.OPType != optype.__name__:
		o.destroy()
		o = None
	if o is None:
		o = c.create(optype, name)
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
			else:
				p.val = val
		except Exception as e:
			print('restore: AVISO', name, e)

# limpieza de la v1 (si se ejecuta sobre el COMP antiguo): sus builds, diags e Info DATs sueltos
V1 = ('resetexec', 'simseed', 'sim_pixel', 'sim_info1', 'instpos_pixel', 'instpos_info1', 'instcol_pixel', 'instcol_info1',
      'defaultsprite', 'defaultsprite_pixel', 'spritesrc', 'spritepremult', 'premult_pixel', 'render1', 'out1')
IS_V1 = getattr(comp.par, 'Capacity', None) is None     # la v2 tiene Capacity; si no, es la v1 (o un COMP vacío)
for o in list(comp.children):
	if o.name.startswith('diag') or (IS_V1 and o.name in ('build1b', 'build1c', 'build2', 'build2b', 'build2c', 'build2e',
			'build2f', 'build2g', 'build3', 'build4', 'build4b', 'build4c', 'build4d', 'build5', 'build6')):
		o.destroy()                                   # (sin IS_V1 borraba también el build2 de la v2)
for n in V1:
	o = comp.op(n)
	if o is not None and IS_V1:
		o.destroy()

# ---------------------------------------------------------------------------
# 1. Parámetros
# ---------------------------------------------------------------------------
PAGES = ('System', 'Birth', 'Forces', 'Look', 'Tempo', 'Attractor', 'Trails', 'Output')   # Audio / Modulate: audiomod
saved = snapshot(PAGES)
for pg in list(comp.customPages):
	if pg.name in PAGES:
		pg.destroy()

def num(page, kind, name, label, default, lo, hi, clamp=(False, False), size=1):
	ps = (page.appendFloat if kind == 'f' else page.appendInt)(name, label=label, size=size)
	vals = default if isinstance(default, (tuple, list)) else [default] * size
	for p, v in zip(ps, vals):
		p.default = p.val = v
		p.normMin, p.normMax = lo, hi
		p.clampMin, p.clampMax = clamp
		if clamp[0]:
			p.min = lo
		if clamp[1]:
			p.max = hi
	return ps[0]

def menu(page, name, label, names, labels, default):
	p = page.appendMenu(name, label=label)[0]
	p.menuNames, p.menuLabels = names, labels
	p.default = p.val = default
	return p

def toggle(page, name, label, default):
	p = page.appendToggle(name, label=label)[0]
	p.default = p.val = default
	return p

def rgb(page, name, label, vals):
	for sub, v in zip(page.appendRGB(name, label=label), vals):
		sub.default = sub.val = v

pg = comp.appendCustomPage('System')
menu(pg, 'Capacity', 'Capacity', ['128', '256', '512'], ['16k (128²)', '65k (256²)', '262k (512²)'], '128')
num(pg, 'i', 'Count', 'Count', 1000, 0, 16384, (True, False))
num(pg, 'f', 'Amount', 'Amount', 1.0, 0.0, 1.0, (True, True))
num(pg, 'f', 'Attack', 'Attack (s)', 0.3, 0.0, 4.0, (True, False))
num(pg, 'f', 'Release', 'Release (s)', 0.5, 0.0, 4.0, (True, False))
toggle(pg, 'Emit', 'Emit', True)
num(pg, 'f', 'Speedmult', 'Speed Mult', 1.0, 0.0, 4.0, (True, False))
num(pg, 'f', 'Motion', 'Motion Speed (0 = still, keep aging)', 1.0, 0.0, 4.0, (True, False))   # 2.2: solo el movimiento
num(pg, 'i', 'Seed', 'Seed', 89, 0, 1000, (True, False))
pg.appendPulse('Reset', label='Reset')

pg = comp.appendCustomPage('Birth')
menu(pg, 'Shape', 'Shape', ['point', 'rect', 'disc', 'ring'], ['Point', 'Rect', 'Disc', 'Ring'], 'point')
num(pg, 'f', 'Birthpos', 'Position', (0.0, 0.0), -1.0, 1.0, size=2)
num(pg, 'f', 'Birthsize', 'Size', (0.5, 0.5), 0.0, 2.0, (True, False), size=2)
num(pg, 'f', 'Direction', 'Direction', 90.0, -360.0, 360.0)
num(pg, 'f', 'Spread', 'Spread', 360.0, 0.0, 360.0, (True, True))
num(pg, 'f', 'Speedmin', 'Speed Min', 0.1, 0.0, 2.0)
num(pg, 'f', 'Speedmax', 'Speed Max', 0.5, 0.0, 2.0)
num(pg, 'f', 'Lifemin', 'Life Min', 2.0, 0.05, 10.0, (True, False))
num(pg, 'f', 'Lifemax', 'Life Max', 5.0, 0.05, 20.0, (True, False))
# v2.1: el punto de nacimiento se mueve (las mismas opciones que el attractor; ver util.move_pos)
MOVEANIM = ['off', 'circle', 'eight', 'wander', 'jump']
MOVEANIM_L = ['Off', 'Circle', 'Figure 8', 'Wander', 'Random Jump']
MOVEEV = ['trigger', '0.25', '0.5', '1', '2', '4', '8', '16', '32']
MOVEEV_L = ['Trigger (Tempo)', '1/4', '1/2', '1', '2', '4', '8', '16', '32']
AXES = ['xy', 'x', 'y']
AXES_L = ['X + Y', 'X only (Y = Position)', 'Y only (X = Position)']

def move_pars(pg, pre, anim, size, every, ev_default, add_anim):
	"""Move / Animate + tamaño + Every, y para Random Jump: ejes, zona y Glide."""
	if add_anim:
		menu(pg, anim, 'Move', MOVEANIM, MOVEANIM_L, 'off')
		num(pg, 'f', size, 'Move Size', 0.5, 0.0, 1.0, (True, False))
		menu(pg, every, 'Move Every (beats)', MOVEEV, MOVEEV_L, ev_default)
	on, lfo, jump = "me.par.%s != 'off'" % anim, "me.par.%s in ('circle', 'eight', 'wander')" % anim, "me.par.%s == 'jump'" % anim
	enable(getattr(comp.par, size), lfo)
	enable(getattr(comp.par, every), on)
	enable(menu(pg, pre + 'axes', 'Jump Axes', AXES, AXES_L, 'xy'), jump)
	for c_ in 'xy':
		enable(num(pg, 'f', pre + c_ + 'min', 'Area %s Min' % c_.upper(), -1.0, -1.0, 1.0), jump)
		enable(num(pg, 'f', pre + c_ + 'max', 'Area %s Max' % c_.upper(), 1.0, -1.0, 1.0), jump)
	enable(num(pg, 'f', pre + 'glide', 'Jump Glide (of interval)', 0.0, 0.0, 1.0, (True, True)), jump)

def enable(p, expr):
	try:
		p.enableExpr = expr
	except Exception as e:
		print('build1: AVISO, enableExpr %s: %s' % (p.name, e))

move_pars(pg, 'Birth', 'Birthanim', 'Birthanimsize', 'Birthevery', 'trigger', True)

pg = comp.appendCustomPage('Forces')
num(pg, 'f', 'Drag', 'Drag', 0.2, 0.0, 2.0, (True, False))
num(pg, 'f', 'Turbulence', 'Turbulence', 0.5, 0.0, 4.0, (True, False))
num(pg, 'f', 'Turbscale', 'Turb Scale', 1.0, 0.01, 4.0, (True, False))
num(pg, 'f', 'Turbspeed', 'Turb Speed', 0.3, 0.0, 2.0)
menu(pg, 'Bounds', 'Bounds', ['none', 'kill', 'wrap', 'bounce'], ['None', 'Kill', 'Wrap', 'Bounce'], 'none')
num(pg, 'f', 'Gravity', 'Gravity (Y)', 0.0, -2.0, 2.0)
num(pg, 'f', 'Wind', 'Wind (X)', 0.0, -2.0, 2.0)

pg = comp.appendCustomPage('Look')
menu(pg, 'Sprite', 'Sprite', ['soft', 'hard', 'ring', 'square', 'spark', 'input'],
	 ['Soft Circle', 'Hard Circle', 'Ring', 'Square', 'Spark', 'Input (in1)'], 'hard')
num(pg, 'f', 'Sizemin', 'Size Min', 0.01, 0.0, 0.2, (True, False))
num(pg, 'f', 'Sizemax', 'Size Max', 0.03, 0.0, 0.2, (True, False))
num(pg, 'f', 'Sizescale', 'Size Scale (×)', 1.0, 0.0, 4.0, (True, False))      # 2.2: × el tamaño (Pulse encima)
num(pg, 'f', 'Grow', 'Grow (size at death)', 1.0, 0.0, 4.0, (True, False))
num(pg, 'f', 'Stretch', 'Stretch (by speed)', 0.0, 0.0, 10.0, (True, False))
num(pg, 'f', 'Rotmin', 'Rotation Min', 0.0, -360.0, 360.0)
num(pg, 'f', 'Rotmax', 'Rotation Max', 0.0, -360.0, 360.0)
num(pg, 'f', 'Spinmin', 'Spin Min', 0.0, -360.0, 360.0)
num(pg, 'f', 'Spinmax', 'Spin Max', 0.0, -360.0, 360.0)
toggle(pg, 'Align', 'Align to Velocity', False)
menu(pg, 'Colormode', 'Color Mode', ['tint', 'gradient'], ['Tint', 'Gradient'], 'tint')
rgb(pg, 'Partcolor', 'Color', (1.0, 1.0, 1.0))
num(pg, 'f', 'Tintamount', 'Tint Amount', 1.0, 0.0, 1.0, (True, True))
menu(pg, 'Gradsource', 'Gradient Source', ['age', 'speed', 'random'], ['Age', 'Speed', 'Random'], 'age')
num(pg, 'f', 'Gradspeedref', 'Gradient Speed Ref', 1.0, 0.01, 4.0, (True, False))
rgb(pg, 'Gradcol1', 'Gradient Color 1', (0.27, 0.72, 1.0))
rgb(pg, 'Gradcol2', 'Gradient Color 2', (1.0, 0.0, 1.0))
rgb(pg, 'Gradcol3', 'Gradient Color 3', (1.0, 1.0, 0.15))
num(pg, 'f', 'Gradpos2', 'Gradient Mid Pos', 0.5, 0.0, 1.0, (True, True))
num(pg, 'f', 'Opacity', 'Opacity', 1.0, 0.0, 1.0, (True, True))
num(pg, 'f', 'Fadein', 'Fade In', 0.1, 0.0, 1.0, (True, True))
num(pg, 'f', 'Fadeout', 'Fade Out', 0.3, 0.0, 1.0, (True, True))
menu(pg, 'Blendmode', 'Blend Mode', ['normal', 'additive', 'screen'], ['Normal', 'Additive', 'Screen'], 'normal')

pg = comp.appendCustomPage('Tempo')
menu(pg, 'Sync', 'Tempo Sync', ['timeline', 'manual', 'free'], ['Timeline Tempo', 'Manual BPM', 'Free (1 beat = 1 s)'], 'timeline')
num(pg, 'f', 'Bpm', 'Manual BPM', 124.0, 40.0, 200.0, (True, False))
pg.appendPulse('Resync', label='Resync (beat = now)')
menu(pg, 'Trigger', 'Trigger (Burst / Kick / Pulse)', ['beat', 'hit'], ['Beat', 'Audio Hit'], 'beat')
menu(pg, 'Every', 'Every (beats)', ['0.25', '0.5', '1', '2', '4', '8', '16'], ['1/4', '1/2', '1', '2', '4', '8', '16'], '1')
menu(pg, 'Emission', 'Emission', ['continuous', 'burst'], ['Continuous', 'Beat Burst'], 'continuous')
num(pg, 'f', 'Burstamount', 'Burst Amount', 0.5, 0.0, 1.0, (True, True))
num(pg, 'f', 'Kick', 'Kick on Beat', 0.0, 0.0, 2.0)
menu(pg, 'Kickdir', 'Kick Direction', ['out', 'along', 'random'], ['Out (from Position)', 'Along Velocity', 'Random'], 'out')
num(pg, 'f', 'Pulsesize', 'Pulse Size', 0.0, 0.0, 2.0, (True, False))
num(pg, 'f', 'Pulseopacity', 'Pulse Opacity', 0.0, 0.0, 1.0, (True, True))
num(pg, 'f', 'Pulsedecay', 'Pulse Decay (of interval)', 0.5, 0.05, 1.0, (True, True))
toggle(pg, 'Temposcale', 'Speed follows Tempo (120 = 1×)', False)

# Audio y Modulate comunes (2.2): Text DAT audiomod (builds/_shared/audiomod_module.py, bloque AUDIOMOD); install
# (al final) crea / actualiza las páginas Audio y Modulate. Los 6 bloques de Modulate de la 2.1 (Amount, Motion
# Speed, Attr Strength / Swirl, Wind, Direction) pasan a los 6 slots; Level → Size / Turbulence, a slots libres.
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
amd = make(textDAT, 'audiomod', 1150, -1150)
amd.par.language = 'python'
amd.text = AUDIOMOD
am = amd.module
MOD_T = [('amount', 'Amount', 'Amount'), ('motion', 'Motion Speed', 'Motion'), ('attrstrength', 'Attr Strength', 'Attrstrength'), ('attrswirl', 'Attr Swirl', 'Attrswirl'), ('wind', 'Wind', 'Wind'), ('direction', 'Direction', 'Direction'), ('sizescale', 'Size Scale', 'Sizescale'), ('turbulence', 'Turbulence', 'Turbulence'), ('spread', 'Spread', 'Spread'), ('speedmin', 'Speed Min', 'Speedmin'), ('speedmax', 'Speed Max', 'Speedmax'), ('speedmult', 'Speed Mult', 'Speedmult'), ('gravity', 'Gravity', 'Gravity'), ('drag', 'Drag', 'Drag'), ('stretch', 'Stretch', 'Stretch'), ('opacity', 'Opacity', 'Opacity'), ('attrradius', 'Attr Radius', 'Attrradius'), ('burstamount', 'Burst Amount', 'Burstamount')]
MOD_DEF = ['amount', 'motion', 'attrstrength', 'attrswirl', 'wind', 'direction']
OLDMOD = [('Amt', 'amount'), ('Mot', 'motion'), ('Str', 'attrstrength'), ('Swl', 'attrswirl'), ('Wnd', 'wind'), ('Dir', 'direction')]

pg = comp.appendCustomPage('Attractor')
toggle(pg, 'Attractor', 'Enable', False)
num(pg, 'f', 'Attrpos', 'Position', (0.0, 0.0), -1.0, 1.0, size=2)
num(pg, 'f', 'Attrstrength', 'Strength (− = repel)', 1.0, -4.0, 4.0)
num(pg, 'f', 'Attrswirl', 'Swirl (vortex)', 0.0, -4.0, 4.0)
num(pg, 'f', 'Attrradius', 'Radius', 0.5, 0.01, 2.0, (True, False))
menu(pg, 'Attranim', 'Animate', MOVEANIM, MOVEANIM_L, 'off')
num(pg, 'f', 'Attrsize', 'Animate Size', 0.5, 0.0, 1.0, (True, False))
menu(pg, 'Attrevery', 'Animate Every (beats)', MOVEEV, MOVEEV_L, '8')
move_pars(pg, 'Attr', 'Attranim', 'Attrsize', 'Attrevery', '8', False)

pg = comp.appendCustomPage('Trails')
toggle(pg, 'Trails', 'Enable', False)
num(pg, 'f', 'Traillength', 'Trail Length (s)', 0.5, 0.02, 4.0, (True, False))
num(pg, 'f', 'Trailfade', 'Trail Opacity', 1.0, 0.0, 1.0, (True, True))

pg = comp.appendCustomPage('Output')
menu(pg, 'Outres', 'Output Resolution', ['project', 'custom'], ['Project', 'Custom'], 'project')
for sub, v in zip(pg.appendInt('Outsize', label='Custom Size', size=2), (1920, 1080)):
	sub.default = sub.val = v
	sub.min = sub.normMin = 1
	sub.clampMin = True
	sub.normMax = 3840
	try:
		sub.enableExpr = "me.par.Outres == 'custom'"
	except Exception as e:
		print('build1: AVISO, enableExpr:', e)
menu(pg, 'Antialias', 'Antialias', ['aa1', 'aa2', 'aa4', 'aa8'], ['Off', '2x', '4x', '8x'], 'aa1')

restore(saved)

# 2.1 → 2.2: los bloques de Modulate por destino se leen aquí y se quitan; install los pasa a slots (al final)
legacy_slots = []
for k, key in OLDMOD:
	q = getattr(comp.par, k + 'src', None)
	if q is None:
		continue
	legacy_slots.append({'key': key, 'src': q.eval(), 'min': comp.par[k + 'min'].eval(), 'max': comp.par[k + 'max'].eval(),
						 'every': comp.par[k + 'every'].eval()})
	for suf in ('src', 'min', 'max', 'every'):
		comp.par[k + suf].destroy()
legacy_pars = {}
if legacy_slots:
	legacy_pars = {'Moddecay': comp.par.Pulsedecay.eval(), 'Modtrigger': comp.par.Trigger.eval()}
for n in ('Amount', 'Direction', 'Wind', 'Attrstrength', 'Attrswirl'):     # el enableExpr de la 2.1 (me.par.Amtsrc…)
	if 'src ==' in (comp.par[n].enableExpr or ''):
		comp.par[n].enableExpr = ''
print('build1: parámetros OK')

# ---------------------------------------------------------------------------
# 2. util
# ---------------------------------------------------------------------------
UTIL = '''# util: resolución, capacidad, reset, tempo, audio (audiomod), attractor. Python en expresiones de uniforms
# (unas pocas funciones por frame) y en los golpes de audio; nada por partícula.
import math


def project_size():
	win = op('/perform')
	c = win.par.winop.eval() if win is not None else None
	if c is not None and hasattr(c.par, 'w'):
		return int(c.par.w.eval()), int(c.par.h.eval())
	return 1280, 720


def size(comp):
	if comp.par.Outres.eval() == 'custom':
		return int(comp.par.Outsize1.eval()), int(comp.par.Outsize2.eval())
	return project_size()


def aspect(comp):
	w, h = size(comp)
	return w / float(max(h, 1))


def cap(comp):
	"""Lado de la textura de estado: W × W partículas como máximo."""
	return int(comp.par.Capacity.eval())


def count(comp):
	w = cap(comp)
	return max(0, min(int(comp.par.Count.eval()), w * w))


def reset(comp):
	"""Siembra el feedback a negro: el shader reinicia todas las partículas (rebirth = 0)."""
	for n in ('fbsim', 'fb_trail'):
		fb = comp.op(n)
		if fb is not None:
			fb.par.resetpulse.pulse(1, frames=2)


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
	"""Beats por segundo del contador propio (Manual / Free); en Timeline manda libclock."""
	return tempo(comp) / 60.0


def timescale(comp):
	"""Speed Mult × (tempo / 120 con Speed follows Tempo): escala todo el tiempo de la simulación
	(movimiento y edad). Motion Speed (Modulate) escala solo el movimiento."""
	p = comp.par
	k = tempo(comp) / 120.0 if p.Temposcale.eval() else 1.0
	return val(comp, 'Speedmult') * k


# ---- audio y Modulate: audiomod (builds/_shared/audiomod_module.py) ----
def am(comp):
	return comp.op('audiomod').module


def val(comp, name):
	"""El par tal cual, o su Modulate (lo resuelve audiomod)."""
	return am(comp).val(comp, name)


def amount(comp):
	"""Fracción viva: Amount (o su Modulate)."""
	return min(max(val(comp, 'Amount'), 0.0), 1.0)


def turb(comp):
	return val(comp, 'Turbulence')


def sizek(comp):
	return val(comp, 'Sizescale')


# ---- movimiento del punto de nacimiento y del attractor (v2.1) ----
# pars: Position, Move / Animate, tamaño, Every, ejes del salto, prefijo de la zona, Glide, sal del sorteo
MOVE = {'Birth': ('Birthpos', 'Birthanim', 'Birthanimsize', 'Birthevery', 'Birthaxes', 'Birth', 'Birthglide', 101),
		'Attr': ('Attrpos', 'Attranim', 'Attrsize', 'Attrevery', 'Attraxes', 'Attr', 'Attrglide', 107)}


def last_hit_t(comp, key):
	"""Hora del último golpe. absTime vuelve a 0 al abrir el proyecto y el storage viaja en el .toe:
	un golpe "en el futuro" es de otra sesión y cuenta como ninguno (si no, se descartaban todos)."""
	t = comp.fetch(key, -1e9, search=False)
	return t if t <= absTime.seconds else -1e9


def _move_clock(comp, ev_name, cyclic):
	"""(nº de intervalo, fase 0..1). Every en beats, o Trigger: el disparo de la página Tempo (beat cada
	su Every, o golpe de audio), así un Beat Burst nace ya en el sitio nuevo. Los ciclos (Circle…) con
	Trigger usan el Every de Tempo en beats."""
	p = comp.par
	ev = getattr(p, ev_name).eval()
	if ev == 'trigger':
		if not cyclic:
			if p.Trigger.eval() == 'hit':
				dt = am(comp).hit_age(comp)
				return int(comp.op('pg_hit')['idx'].eval()), min(dt / max(every(comp) * 60.0 / tempo(comp), 1e-3), 1.0)
			return int(round(comp.op('limit_every')[0].eval() / every(comp))), phase(comp)
		ev = every(comp)
	b = comp.op('null_beats')[0].eval() / max(float(ev), 1e-3)
	k = math.floor(b)
	return k, b - k


def move_pos(comp, key, axis):
	"""Posición (−1..1 en cada eje; el shader escala X por el aspecto). Off = Position. Circle /
	Figure 8 / Wander alrededor de Position. Random Jump: un punto al azar de la zona en cada
	intervalo, solo en los ejes de Jump Axes (el otro, Position); Glide = se desliza desde el anterior."""
	pos, anim, size, ev, axes, area, glide, salt = MOVE[key]
	p = comp.par
	x, y = getattr(p, pos + '1').eval(), getattr(p, pos + '2').eval()
	mode = getattr(p, anim).eval()
	if mode == 'off':
		return x if axis == 0 else y
	if mode == 'jump':
		ax = getattr(p, axes).eval()
		if ax != 'xy' and ax != 'xy'[axis]:
			return x if axis == 0 else y
		c = 'xy'[axis]
		lo, hi = getattr(p, area + c + 'min').eval(), getattr(p, area + c + 'max').eval()
		k, ph = _move_clock(comp, ev, False)
		seed, s = p.Seed.eval(), salt + axis
		v1 = lo + (hi - lo) * _rnd(k, s, seed)
		g = getattr(p, glide).eval()
		if g <= 0.0:
			return v1
		v0 = lo + (hi - lo) * _rnd(k - 1, s, seed)
		t = min(ph / g, 1.0)
		return v0 + (v1 - v0) * t * t * (3.0 - 2.0 * t)
	k, ph = _move_clock(comp, ev, True)
	ph *= TAU
	r = getattr(p, size).eval()
	if mode == 'circle':
		x, y = x + r * math.cos(ph), y + r * math.sin(ph)
	elif mode == 'eight':
		x, y = x + r * math.sin(ph), y + r * 0.5 * math.sin(2.0 * ph)
	else:                                             # wander: suma de senos sin relación entera
		x += r * 0.5 * (math.sin(ph + 1.3) + math.sin(ph * 2.0 + 4.1) * 0.6 + math.sin(ph * 3.0 + 0.7) * 0.4)
		y += r * 0.5 * (math.sin(ph + 2.9) * 0.8 + math.sin(ph * 2.0 + 0.4) * 0.7 + math.sin(ph * 4.0 + 5.2) * 0.3)
	return x if axis == 0 else y


def birth_pos(comp, axis):
	return move_pos(comp, 'Birth', axis)


def attr_pos(comp, axis):
	return move_pos(comp, 'Attr', axis)


def strength(comp):
	"""Strength del attractor (0 con Enable off), con su modulador."""
	p = comp.par
	return val(comp, 'Attrstrength') if p.Attractor.eval() else 0.0


def swirl(comp):
	p = comp.par
	return val(comp, 'Attrswirl') if p.Attractor.eval() else 0.0


# ---- moduladores (página Modulate) ----
TAU = 6.28318530718
SALT = {'Amt': 11, 'Mot': 23, 'Str': 37, 'Swl': 41, 'Wnd': 53, 'Dir': 67}   # un sorteo distinto por destino


def _rnd(k, salt, seed):
	"""0..1 por (disparo, destino, Seed): hash entero, el mismo valor cada vez que se pide."""
	x = (int(k) * 2654435761 + salt * 2246822519 + int(seed) * 3266489917 + 374761393) & 0xffffffff
	x ^= x >> 16
	x = (x * 0x7feb352d) & 0xffffffff
	x ^= x >> 15
	x = (x * 0x846ca68b) & 0xffffffff
	x ^= x >> 16
	return x / 4294967296.0


def motion(comp):
	"""Escala del movimiento (no de la edad): 0 = quietas en su sitio mientras envejecen."""
	return max(val(comp, 'Motion'), 0.0)


def wind(comp):
	return val(comp, 'Wind')


def direction(comp):
	return val(comp, 'Direction')


def trail_keep(comp):
	"""Lo que queda del frame anterior: e^(−dt / Trail Length), igual a cualquier fps."""
	return math.exp(-absTime.stepSeconds / max(comp.par.Traillength.eval(), 0.01))


def on_hit_extra(comp):
	"""audiomod.on_hit lo llama en cada golpe: pulso de un frame + índice para Burst / Kick / Pulse (Trigger = Audio Hit)."""
	h = comp.op('pg_hit')
	h.par.const0value = 1.0
	h.par.const1value = am(comp).hit_count(comp) % 4096
	run("args[0].op('pg_hit').par.const0value = 0.0", comp, delayFrames=1)


# ---- disparo (Burst / Kick / Pulse): beat o golpe de audio ----
def flag(comp):
	if comp.par.Trigger.eval() == 'hit':
		return comp.op('pg_hit')['hit'].eval()
	return 1.0 if abs(comp.op('slope_every')[0].eval()) > 1e-6 else 0.0


def index(comp):
	if comp.par.Trigger.eval() == 'hit':
		return comp.op('pg_hit')['idx'].eval()
	return (comp.op('limit_every')[0].eval() / every(comp)) % 4096


def every(comp):
	return float(comp.par.Every.eval())


def phase(comp):
	"""0 → 1 dentro de cada intervalo de Every (beats del reloj − el último múltiplo)."""
	b = comp.op('null_beats')[0].eval()
	q = comp.op('limit_every')[0].eval()
	return min(max((b - q) / every(comp), 0.0), 1.0)


def env(comp):
	"""Golpe 1 → 0 tras cada disparo, en Pulse Decay × intervalo de Every, curva cuadrática.
	Con Trigger = Audio Hit, desde el último golpe (el intervalo en segundos al tempo actual)."""
	if comp.par.Trigger.eval() == 'hit':
		dt = am(comp).hit_age(comp)
		ph = dt / max(every(comp) * 60.0 / tempo(comp), 1e-3)
	else:
		ph = phase(comp)
	d = max(comp.par.Pulsedecay.eval(), 0.01)
	x = max(0.0, 1.0 - ph / d)
	return x * x


def resync(comp):
	"""Timeline: Resync global del reloj común (todos los módulos). Manual / Free: el contador propio."""
	lc = comp.op('libclock')
	if comp.par.Sync.eval() == 'timeline' and lc is not None:
		lc.module.resync()
	else:
		comp.op('beat_speed').par.resetpulse.pulse()
'''
ut = make(textDAT, 'util', -600, 600)
ut.par.language = 'python'
ut.text = UTIL
U = "op('util').module."
P = 'parent().par.'

pe = make(parameterexecuteDAT, 'param_exec', -400, 600)
setpar(pe, 'op', '..')
setpar(pe, 'pars', 'Reset Capacity Resync Trails')
setpar(pe, 'valuechange', True)
setpar(pe, 'onpulse', True)
pe.text = '''def onValueChange(par, prev):
	if par.name == 'Capacity':                    # la textura de estado cambia de tamaño: se reinicia
		run("args[0].op('util').module.reset(args[0])", parent(), delayFrames=1)
	elif par.name == 'Trails' and par.eval():      # la estela parada guardaba el último frame
		op('fb_trail').par.resetpulse.pulse(1, frames=2)
	return

def onValuesChanged(changes):
	return

def onPulse(par):
	if par.name == 'Reset':
		op('util').module.reset(parent())
	elif par.name == 'Resync':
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

# tiempo de la turbulencia integrado (cambiar Turb Speed no hace saltar el campo)
tr = make(constantCHOP, 'turb_rate', -600, -250)
setpar(tr, 'const0name', 't')
setexpr(tr, 'const0value', P + 'Turbspeed.eval() * ' + U + 'timescale(parent())')
ts = make(speedCHOP, 'turb_speed', -425, -250)
ts.inputConnectors[0].connect(tr)
nt = make(nullCHOP, 'null_turb', -250, -250)
nt.inputConnectors[0].connect(ts)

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
lcd = make(textDAT, 'libclock', -200, 600)
lcd.par.language = 'python'
lcd.text = LIBCLOCK

# beats: contador propio (Manual / Free) o reloj común (Timeline) → intervalo de Every → disparo y fase
br = make(constantCHOP, 'beat_rate', 100, -400)
setpar(br, 'const0name', 'rate')
setexpr(br, 'const0value', U + 'rate(parent())')
bs = make(speedCHOP, 'beat_speed', 275, -400)
bs.inputConnectors[0].connect(br)
bl = make(constantCHOP, 'beat_lib', 275, -525)
setpar(bl, 'const0name', 'rate')
setexpr(bl, 'const0value', "op('libclock').module.held(parent(), True)")
bw = make(switchCHOP, 'beat_src', 450, -400)
bw.inputConnectors[0].connect(bs)
bw.inputConnectors[1].connect(bl)
setexpr(bw, 'index', "1 if %sSync.eval() == 'timeline' else 0" % P)
nb = make(nullCHOP, 'null_beats', 625, -400)
nb.inputConnectors[0].connect(bw)
le = make(limitCHOP, 'limit_every', 800, -400)
le.inputConnectors[0].connect(nb)
setpar(le, 'type', 'off')
setpar(le, 'quantvalue', 'floor')
setexpr(le, 'vstep', U + 'every(parent())')
se = make(slopeCHOP, 'slope_every', 975, -400)
se.inputConnectors[0].connect(le)
bf = make(constantCHOP, 'beat_fx', 1150, -400)     # lo que leen los shaders
for k, (n, e) in enumerate((('flag', U + 'flag(parent())'), ('idx', U + 'index(parent())'),
							('env', U + 'env(parent())'))):
	setpar(bf, 'const%dname' % k, n)
	setexpr(bf, 'const%dvalue' % k, e)

# audio: in2 → (Raw) select → mono → paso bajo → RMS → gain → null_audio; nivel con Gate → lag → null_level
i2 = make(inCHOP, 'in2', 100, -700)
i2.par.label = 'audio'
ph = make(constantCHOP, 'pg_hit', 975, -975)      # pulso de un frame + índice del golpe (lo escribe util.on_hit_extra)
setpar(ph, 'const0name', 'hit')
setpar(ph, 'const1name', 'idx')

# ---------------------------------------------------------------------------
# 3. Simulación
# ---------------------------------------------------------------------------
HASH = '''uint hashu(uint x){
	x ^= x >> 16; x *= 0x7feb352du;
	x ^= x >> 15; x *= 0x846ca68bu;
	x ^= x >> 16; return x;
}
float rndu(uint s){ return float(hashu(s) & 0x00ffffffu) / 16777216.0; }
float rk(uint base, uint k){ return rndu(base + k * 0x9e3779b9u); }
uint pbase(int id, float rebirth, float seed){
	return hashu(uint(id) * 747796405u + uint(rebirth) * 2891336453u + uint(seed) * 1013904223u);
}
'''
SIM = '''// sim: una partícula por celda. Izquierda (pos.xy, vel.xy), derecha (age, rebirth, life, parked).
out vec4 fragColor;
uniform vec4 uTime;        // x = dt (s × Speed Mult), y = tiempo de la turbulencia, z = frame, w = Speed Mult
uniform vec4 uSys;         // x = Count, y = Amount, z = Attack (s), w = Release (s)
uniform vec4 uMisc;        // x = Seed, y = Emit, z = Shape, w = aspecto
uniform vec4 uBirth;       // xy = Position, zw = Size
uniform vec4 uDirSpeed;    // x = Direction, y = Spread, z = Speed Min, w = Speed Max
uniform vec4 uLife;        // xy = Life Min / Max, zw = fuerza constante (Wind, Gravity)
uniform vec4 uTurb;        // x = Turbulence, y = Turb Scale, z = Drag, w = Bounds
uniform vec4 uBeat;        // x = 1 el frame del beat (Every), y = índice del beat, z = Emission (1 = Beat Burst), w = Burst Amount
uniform vec4 uKick;        // x = Kick on Beat, y = dirección (0 out, 1 along, 2 random)
uniform vec4 uAttr;        // xy = posición del attractor (−1..1), z = Strength, w = Swirl (ya × enable / audio)
uniform vec4 uAttr2;       // x = Radius
uniform vec4 uMod;         // x = Motion Speed (escala el movimiento; la edad avanza igual)
const float TAU = 6.28318530718;
''' + HASH + '''
float hash21(vec2 p){
	p = fract(p * vec2(123.34, 456.21));
	p += dot(p, p + 45.32);
	return fract(p.x * p.y);
}
vec2 grad(vec2 ip){ float a = hash21(ip) * TAU; return vec2(cos(a), sin(a)); }
float gnoise(vec2 p){
	vec2 ip = floor(p), fp = fract(p);
	vec2 u = fp * fp * (3.0 - 2.0 * fp);
	float a = dot(grad(ip), fp);
	float b = dot(grad(ip + vec2(1, 0)), fp - vec2(1, 0));
	float c = dot(grad(ip + vec2(0, 1)), fp - vec2(0, 1));
	float d = dot(grad(ip + vec2(1, 1)), fp - vec2(1, 1));
	return mix(mix(a, b, u.x), mix(c, d, u.x), u.y);
}
vec2 curl(vec2 pos, float t){
	// curl del ruido: perpendicular al gradiente → remolinos sin fuentes ni sumideros
	vec2 q = pos * uTurb.y + vec2(0.0, t) + vec2(uMisc.x * 13.13, uMisc.x * 7.77);
	float e = 0.06;
	float n1 = gnoise(q + vec2(e, 0.0)), n2 = gnoise(q - vec2(e, 0.0));
	float n3 = gnoise(q + vec2(0.0, e)), n4 = gnoise(q - vec2(0.0, e));
	return vec2(n3 - n4, -(n1 - n2)) / (2.0 * e);
}

void main() {
	int W = int(uTD2DInfos[0].res.z) / 2;
	ivec2 px = ivec2(gl_FragCoord.xy);
	bool isAux = px.x >= W;
	ivec2 cell = ivec2(isAux ? px.x - W : px.x, px.y);
	int id = cell.y * W + cell.x;
	vec4 st = texelFetch(sTD2DInputs[0], cell, 0);
	vec4 aux = texelFetch(sTD2DInputs[0], ivec2(cell.x + W, cell.y), 0);
	vec2 pos = st.xy, vel = st.zw;
	float age = aux.x, rebirth = aux.y, life = aux.z, parked = aux.w;
	float dt = max(uTime.x, 0.0);
	float dtr = uTime.w > 1e-4 ? dt / uTime.w : 0.0;   // segundos reales: Attack / Release no dependen de Speed Mult
	vec2 lim = vec2(uMisc.w, 1.0);

	// ¿le toca existir? (dentro de Count y de Amount: rango fijo al azar por partícula)
	float rank = rndu(hashu(uint(id) * 2654435761u + uint(uMisc.x) * 40503u + 17u));
	bool allowed = float(id) < uSys.x && rank < uSys.y;
	bool canBirth = allowed && uMisc.y > 0.5;
	bool burst = uBeat.z > 0.5, beat = uBeat.x > 0.5;

	bool born = false, first = rebirth < 0.5;
	if (first) {
		rebirth = 1.0;
		if (canBirth && !burst) born = true;
		else { life = 1.0; age = 1.0; parked = 1.0; }
	} else if (age >= life) {
		// ya estaba muerta al empezar el frame: aparcada (Amount / Emit / Burst) o recién eliminada (Kill)
		if (canBirth) {
			if (burst) {
				// Beat Burst: solo nacen en el beat, Burst Amount de las que esperan (sorteo nuevo cada beat)
				if (beat && rndu(hashu(uint(id) * 7919u + uint(uBeat.y) * 104729u + 3u)) < uBeat.w) born = true;
			} else if (parked < 0.5) born = true;
			else {
				// vuelve a entrar: nacimientos repartidos en Attack
				float p = uSys.z <= 0.0 ? 1.0 : 1.0 - exp(-dtr / uSys.z);
				if (rndu(hashu(uint(id) * 9781u + uint(uTime.z) * 6271u)) < p) born = true;
			}
		}
	} else {
		age += dt;
		if (!allowed)                                  // sobra: termina su vida en Release
			age += uSys.w <= 0.0 ? life : dtr * life / uSys.w;
		if (age >= life) {
			if (canBirth && !burst) born = true;
			else { age = life; parked = 1.0; }
		}
	}

	if (born) {
		rebirth += 1.0;
		parked = 0.0;
		uint base = pbase(id, rebirth, uMisc.x);
		float r0 = rk(base, 0u), r1 = rk(base, 1u), r2 = rk(base, 2u);
		float r3 = rk(base, 3u), r4 = rk(base, 4u), r5 = rk(base, 5u);
		life = max(mix(uLife.x, uLife.y, r4), 0.05);
		age = first ? r5 * life : 0.0;              // primer frame: edades escalonadas
		vec2 p = uBirth.xy * lim;
		int shape = int(uMisc.z + 0.5);
		if (shape == 1) p += (vec2(r0, r1) - 0.5) * uBirth.zw;
		else if (shape == 2) { float a = r0 * TAU; p += vec2(cos(a), sin(a)) * uBirth.zw * 0.5 * sqrt(r1); }
		else if (shape == 3) { float a = r0 * TAU; p += vec2(cos(a), sin(a)) * uBirth.zw * 0.5 * mix(0.8, 1.0, r1); }
		pos = p;
		float ang = radians(uDirSpeed.x + (r2 - 0.5) * uDirSpeed.y);
		vel = vec2(cos(ang), sin(ang)) * mix(uDirSpeed.z, uDirSpeed.w, r3);
	} else if (age < life) {
		float mv = max(uMod.x, 0.0);
		float dtm = dt * mv;                          // Motion Speed: a 0, quietas (la edad ya avanzó arriba)
		if (beat && uKick.x != 0.0) {
			// Kick on Beat: impulso en el beat
			int m = int(uKick.y + 0.5);
			vec2 d = m == 0 ? pos - uBirth.xy * lim : m == 1 ? vel
				   : vec2(cos(rndu(hashu(uint(id) * 31u + uint(uBeat.y) * 977u)) * TAU),
						  sin(rndu(hashu(uint(id) * 31u + uint(uBeat.y) * 977u)) * TAU));
			float l = length(d);
			if (l > 1e-5) vel += d / l * uKick.x * min(mv, 1.0);   // quietas: el Kick no se acumula
		}
		vec2 acc = uLife.zw;
		if (uTurb.x > 0.0) acc += curl(pos, uTime.y) * uTurb.x;
		if (uAttr.z != 0.0 || uAttr.w != 0.0) {
			// Attractor / Vortex: hacia el punto (Strength) y alrededor (Swirl), con caída 1 / (1 + (r / Radius)²)
			vec2 d = uAttr.xy * lim - pos;
			float r = length(d) + 1e-4;
			vec2 n = d / r;
			float f = 1.0 / (1.0 + (r * r) / max(uAttr2.x * uAttr2.x, 1e-4));
			acc += (n * uAttr.z + vec2(n.y, -n.x) * uAttr.w) * f;   // Swirl > 0: antihorario
		}
		vel += acc * dtm;
		vel *= exp(-uTurb.z * 6.0 * dtm);
		pos += vel * dtm;
		int b = int(uTurb.w + 0.5);
		if (b == 1) {
			if (abs(pos.x) > lim.x || abs(pos.y) > lim.y) { age = life; parked = 0.0; }   // renace el frame siguiente
		} else if (b == 2) {
			if (pos.x > lim.x) pos.x -= 2.0 * lim.x;
			if (pos.x < -lim.x) pos.x += 2.0 * lim.x;
			if (pos.y > lim.y) pos.y -= 2.0 * lim.y;
			if (pos.y < -lim.y) pos.y += 2.0 * lim.y;
		} else if (b == 3) {
			if (abs(pos.x) > lim.x) { pos.x = sign(pos.x) * lim.x; vel.x = -vel.x * 0.8; }
			if (abs(pos.y) > lim.y) { pos.y = sign(pos.y) * lim.y; vel.y = -vel.y * 0.8; }
		}
	}
	fragColor = isAux ? vec4(age, rebirth, life, parked) : vec4(pos, vel);
}
'''
INSTPOS = '''// instpos: buffer 0 = (x, y, giro en grados, 0); buffer 1 = (escala X, escala Y, 0, 0)
layout(location = 0) out vec4 fragPos;
layout(location = 1) out vec4 fragScale;
uniform vec4 uSize;        // x = Size Min, y = Size Max, z = Grow, w = Stretch
uniform vec4 uRot;         // x = Rotation Min, y = Max, z = Spin Min, w = Spin Max
uniform vec4 uMode;        // x = Seed, y = Align
uniform vec4 uPulse;       // x = golpe del beat (1 → 0), y = Pulse Size, z = Level → Size (factor)
''' + HASH + '''
void main() {
	int W = int(uTD2DInfos[0].res.z) / 2;
	ivec2 cell = ivec2(gl_FragCoord.xy);
	int id = cell.y * W + cell.x;
	vec4 st = texelFetch(sTD2DInputs[0], cell, 0);
	vec4 aux = texelFetch(sTD2DInputs[0], ivec2(cell.x + W, cell.y), 0);
	float age = aux.x, life = max(aux.z, 1e-4);
	bool alive = aux.y > 0.5 && age < life;
	float t = clamp(age / life, 0.0, 1.0);
	uint base = pbase(id, aux.y, uMode.x);
	float size = mix(uSize.x, uSize.y, rk(base, 10u)) * mix(1.0, uSize.z, t) * (1.0 + uPulse.y * uPulse.x) * uPulse.z;
	float rot0 = mix(uRot.x, uRot.y, rk(base, 11u));
	float rot = rot0 + mix(uRot.z, uRot.w, rk(base, 12u)) * age;
	float spd = length(st.zw);
	if ((uMode.y > 0.5 || uSize.w > 0.0) && spd > 1e-5)
		rot = degrees(atan(st.w, st.z)) + (uSize.w > 0.0 ? 0.0 : rot0);
	float sx = size * (1.0 + uSize.w * spd);
	if (!alive) { size = 0.0; sx = 0.0; }
	fragPos = vec4(st.xy, rot, 0.0);
	fragScale = vec4(sx, size, 0.0, 0.0);
}
'''
INSTCOL = '''// instcol: color de la instancia, premultiplicado (rgb × a, a)
out vec4 fragColor;
uniform vec4 uTint;        // rgb = Color, w = Tint Amount
uniform vec4 uFade;        // x = Fade In, y = Fade Out, z = Opacity, w = Color Mode (0 tint, 1 gradient)
uniform vec4 uGrad;        // x = fuente (0 age, 1 speed, 2 random), y = Speed Ref, z = Mid, w = Seed
uniform vec4 uG1;
uniform vec4 uG2;
uniform vec4 uG3;
uniform vec4 uPulse;       // x = golpe del beat (1 → 0), y = Pulse Opacity
''' + HASH + '''
vec3 ramp3(float g){
	g = clamp(g, 0.0, 1.0);
	float mid = clamp(uGrad.z, 0.001, 0.999);
	return g < mid ? mix(uG1.rgb, uG2.rgb, g / mid) : mix(uG2.rgb, uG3.rgb, (g - mid) / (1.0 - mid));
}
void main() {
	int W = int(uTD2DInfos[0].res.z) / 2;
	ivec2 cell = ivec2(gl_FragCoord.xy);
	int id = cell.y * W + cell.x;
	vec4 st = texelFetch(sTD2DInputs[0], cell, 0);
	vec4 aux = texelFetch(sTD2DInputs[0], ivec2(cell.x + W, cell.y), 0);
	float life = max(aux.z, 1e-4);
	bool alive = aux.y > 0.5 && aux.x < life;
	float t = clamp(aux.x / life, 0.0, 1.0);
	float a = smoothstep(0.0, max(uFade.x, 1e-4), t) * (1.0 - smoothstep(1.0 - max(uFade.y, 1e-4), 1.0, t));
	vec3 col;
	if (uFade.w < 0.5) col = mix(vec3(1.0), uTint.rgb, uTint.w);
	else {
		int src = int(uGrad.x + 0.5);
		float g = src == 1 ? length(st.zw) / max(uGrad.y, 1e-3)
				: src == 2 ? rk(pbase(id, aux.y, uGrad.w), 20u) : t;
		col = ramp3(g);
	}
	a = alive ? a * uFade.z * mix(1.0, uPulse.x, uPulse.y) : 0.0;   // Pulse Opacity: en el beat a tope, después baja
	fragColor = vec4(col * a, a);
}
'''
SPRITE = '''// sprite_gen: sprites internos en blanco con alpha (se premultiplican después)
out vec4 fragColor;
uniform vec4 uSprite;      // x = 0 soft, 1 hard, 2 ring, 3 square, 4 spark
void main() {
	vec2 p = vUV.st * 2.0 - 1.0;
	float r = length(p);
	float aa = 2.0 / uTDOutputInfo.res.z;
	int k = int(uSprite.x + 0.5);
	float a;
	if (k == 0) a = exp(-r * r * 4.0) * (1.0 - smoothstep(0.85, 1.0, r));
	else if (k == 1) a = 1.0 - smoothstep(1.0 - aa, 1.0, r);
	else if (k == 2) a = smoothstep(0.62 - aa, 0.62, r) * (1.0 - smoothstep(1.0 - aa, 1.0, r));
	else if (k == 3) a = 1.0 - smoothstep(1.0 - aa, 1.0, max(abs(p.x), abs(p.y)));
	else a = exp(-(p.x * p.x * 1.5 + p.y * p.y * 30.0)) * (1.0 - smoothstep(0.85, 1.0, r));
	fragColor = TDOutputSwizzle(vec4(1.0, 1.0, 1.0, a));
}
'''
PREMULT = '''out vec4 fragColor;
void main() {
	vec4 c = texture(sTD2DInputs[0], vUV.st);
	fragColor = TDOutputSwizzle(vec4(c.rgb * c.a, c.a));
}
'''

def shader(name, text, x, y):
	d = make(textDAT, name, x, y)
	d.par.language = 'glsl'
	d.text = text
	return d

def glsl(name, dat, x, y, w_expr, h_expr, fmt='rgba32float'):
	g = make(glslTOP, name, x, y)
	setpar(g, 'pixeldat', dat.name)
	setpar(g, 'computedat', '')
	setpar(g, 'outputresolution', 'custom')
	setexpr(g, 'resolutionw', w_expr)
	setexpr(g, 'resolutionh', h_expr)
	setpar(g, 'format', fmt)
	return g

def uniforms(g, items):
	g.seq.vec.numBlocks = len(items)
	for i, (uname, exprs) in enumerate(items):
		setpar(g, 'vec%dname' % i, uname)
		for cn in 'xyzw':
			pv = getattr(g.par, 'vec%dvalue%s' % (i, cn))
			pv.mode = ParMode.CONSTANT
			pv.val = 0
		for cn, e in zip('xyzw', exprs):
			setexpr(g, 'vec%dvalue%s' % (i, cn), e)

def undock(g, keep):
	for d in list(g.docked):
		if d is not keep:
			d.destroy()

W = U + 'cap(parent())'
W2 = '2 * ' + W
ss = make(constantTOP, 'simseed', -600, 0)
for c_, v in (('colorr', 0), ('colorg', 0), ('colorb', 0), ('alpha', 0)):
	setpar(ss, c_, v)
setpar(ss, 'outputresolution', 'custom')
setexpr(ss, 'resolutionw', W2)
setexpr(ss, 'resolutionh', W)
setpar(ss, 'format', 'rgba32float')
fb = make(feedbackTOP, 'fbsim', -425, 0)
fb.inputConnectors[0].connect(ss)
setpar(fb, 'top', 'sim')

sd = shader('sim_shader', SIM, -250, 175)
sim = glsl('sim', sd, -250, 0, W2, W)
sim.inputConnectors[0].connect(fb)
menuidx = lambda par, names: "%s.index(%s%s.eval())" % (names, P, par)
uniforms(sim, [
	('uTime', ('absTime.stepSeconds * %stimescale(parent())' % U, "op('null_turb')['t']", 'absTime.frame', U + 'timescale(parent())')),
	('uSys', (U + 'count(parent())', U + 'amount(parent())', P + 'Attack', P + 'Release')),
	('uMisc', (P + 'Seed', P + 'Emit', menuidx('Shape', "['point', 'rect', 'disc', 'ring']"), U + 'aspect(parent())')),
	('uBirth', (U + 'birth_pos(parent(), 0)', U + 'birth_pos(parent(), 1)', P + 'Birthsize1', P + 'Birthsize2')),
	('uDirSpeed', (U + 'direction(parent())', P + 'Spread', P + 'Speedmin', P + 'Speedmax')),
	('uLife', (P + 'Lifemin', P + 'Lifemax', U + 'wind(parent())', P + 'Gravity')),
	('uTurb', (U + 'turb(parent())', P + 'Turbscale', P + 'Drag', menuidx('Bounds', "['none', 'kill', 'wrap', 'bounce']"))),
	('uBeat', ("op('beat_fx')['flag']", "op('beat_fx')['idx']", menuidx('Emission', "['continuous', 'burst']"), P + 'Burstamount')),
	('uKick', (P + 'Kick', menuidx('Kickdir', "['out', 'along', 'random']"))),
	('uAttr', (U + 'attr_pos(parent(), 0)', U + 'attr_pos(parent(), 1)',
			   U + 'strength(parent())', U + 'swirl(parent())')),
	('uAttr2', (P + 'Attrradius',)),
	('uMod', (U + 'motion(parent())',)),
])
undock(sim, sd)

pd = shader('instpos_shader', INSTPOS, -75, 175)
ip = glsl('instpos', pd, -75, 0, W, W)
ip.inputConnectors[0].connect(sim)
setpar(ip, 'numcolorbufs', 2)
uniforms(ip, [
	('uSize', (P + 'Sizemin', P + 'Sizemax', P + 'Grow', P + 'Stretch')),
	('uRot', (P + 'Rotmin', P + 'Rotmax', P + 'Spinmin', P + 'Spinmax')),
	('uMode', (P + 'Seed', P + 'Align')),
	('uPulse', ("op('beat_fx')['env']", P + 'Pulsesize', U + 'sizek(parent())')),
])
undock(ip, pd)
isc = make(renderselectTOP, 'instscale', -75, -150)
setpar(isc, 'top', 'instpos')
setpar(isc, 'bufferindex', 1)

cd = shader('instcol_shader', INSTCOL, 100, 175)
ic = glsl('instcol', cd, 100, 0, W, W)
ic.inputConnectors[0].connect(sim)
uniforms(ic, [
	('uTint', (P + 'Partcolorr', P + 'Partcolorg', P + 'Partcolorb', P + 'Tintamount')),
	('uFade', (P + 'Fadein', P + 'Fadeout', P + 'Opacity', menuidx('Colormode', "['tint', 'gradient']"))),
	('uGrad', (menuidx('Gradsource', "['age', 'speed', 'random']"), P + 'Gradspeedref', P + 'Gradpos2', P + 'Seed')),
	('uG1', (P + 'Gradcol1r', P + 'Gradcol1g', P + 'Gradcol1b')),
	('uG2', (P + 'Gradcol2r', P + 'Gradcol2g', P + 'Gradcol2b')),
	('uG3', (P + 'Gradcol3r', P + 'Gradcol3g', P + 'Gradcol3b')),
	('uPulse', ("op('beat_fx')['env']", P + 'Pulseopacity')),
])
undock(ic, cd)

# sprite
spd = shader('sprite_shader', SPRITE, -600, -575)
sg = glsl('sprite_gen', spd, -600, -425, '256', '256', 'rgba16float')
uniforms(sg, [('uSprite', (menuidx('Sprite', "['soft', 'hard', 'ring', 'square', 'spark', 'input']"),))])
undock(sg, spd)
i1 = make(inTOP, 'in1', -600, -700)
i1.par.label = 'sprite'
sw = make(switchTOP, 'sprite_src', -425, -500)
sw.inputConnectors[0].connect(sg)
sw.inputConnectors[1].connect(i1)
setexpr(sw, 'index', "1 if %sSprite.eval() == 'input' else 0" % P)
pmd = shader('premult_shader', PREMULT, -250, -650)
pm = make(glslTOP, 'sprite_pm', -250, -500)
setpar(pm, 'pixeldat', pmd.name)
setpar(pm, 'computedat', '')
setpar(pm, 'format', 'rgba16float')
pm.inputConnectors[0].connect(sw)
undock(pm, pmd)

# ---------------------------------------------------------------------------
# 4. Render
# ---------------------------------------------------------------------------
mat = make(constantMAT, 'mat1', 275, -175)
setpar(mat, 'colormap', 'sprite_pm')
for n in ('colormapextendu', 'colormapextendv'):
	setpar(mat, n, 'zero')
setpar(mat, 'colormapcoordattrib', 'uv')
setpar(mat, 'blending', True)
setexpr(mat, 'srcblend', "{'normal': 'one', 'additive': 'one', 'screen': 'omdcol'}[%sBlendmode.eval()]" % P)
setexpr(mat, 'destblend', "{'normal': 'omsa', 'additive': 'one', 'screen': 'one'}[%sBlendmode.eval()]" % P)
setpar(mat, 'depthtest', False)                  # 2D: todo en z = 0; sin profundidad no hay cortes entre partículas
setpar(mat, 'depthwriting', False)
setpar(mat, 'alphatest', True)                   # descarta los texels transparentes (esquinas): ~15 % menos de render
setpar(mat, 'alphafunc', 'greater')
setpar(mat, 'alphathreshold', 0.004)

geo = make(geometryCOMP, 'geo1', 275, 0)
for o in list(geo.children):
	if o.name != 'sprite':
		o.destroy()
rect = make(rectangleSOP, 'sprite', 0, 0, parent=geo)
setpar(rect, 'sizex', 1.0)
setpar(rect, 'sizey', 1.0)
rect.render = True
rect.display = True
setpar(geo, 'material', 'mat1')
setpar(geo, 'instancing', True)
setpar(geo, 'instancecountmode', 'manual')
setexpr(geo, 'numinstances', U + 'count(parent())')
setpar(geo, 'instanceop', 'instpos')
setpar(geo, 'instancetx', 'r')
setpar(geo, 'instancety', 'g')
setpar(geo, 'instancerop', 'instpos')
setpar(geo, 'instancerz', 'b')
setpar(geo, 'instancesop', 'instscale')
setpar(geo, 'instancesx', 'r')
setpar(geo, 'instancesy', 'g')
setpar(geo, 'instancecolormode', 'multiply')
setpar(geo, 'instancecolorop', 'instcol')
for c_ in 'rgba':
	setpar(geo, 'instance' + c_, c_)
setpar(geo, 'instancecolorpremult', False)       # instcol ya sale premultiplicado

cam = make(cameraCOMP, 'cam1', 275, 175)
setpar(cam, 'tz', 5.0)
setpar(cam, 'projection', 'ortho')
setexpr(cam, 'orthowidth', '2.0 * ' + U + 'aspect(parent())')

rd = make(renderTOP, 'render1', 450, 0)
setpar(rd, 'geometry', 'geo1')
setpar(rd, 'camera', 'cam1')
setpar(rd, 'lights', '')
setpar(rd, 'bgcolora', 0.0)
setpar(rd, 'outputresolution', 'custom')
setexpr(rd, 'resolutionw', U + 'size(parent())[0]')
setexpr(rd, 'resolutionh', U + 'size(parent())[1]')
setexpr(rd, 'antialias', P + 'Antialias')

# Trails: estela por feedback. trail (GLSL, 2 buffers): 0 = salida (actual + estela × Trail Opacity),
# 1 = estela pura (actual + anterior × keep × (1 − alpha actual)), que es lo que vuelve por el feedback
# (si volviera la salida, Trail Opacity se acumularía cada frame). Con Trails off, el Switch no pide
# la cadena y no cocina.
TRAIL = '''out vec4 fragColor;
layout(location = 1) out vec4 fragState;
uniform vec4 uTrail;       // x = lo que queda del frame anterior, y = Trail Opacity
void main() {
	vec4 cur = texture(sTD2DInputs[0], vUV.st);
	vec4 prev = texture(sTD2DInputs[1], vUV.st);
	vec4 tail = prev * uTrail.x * (1.0 - cur.a);
	fragColor = TDOutputSwizzle(cur + tail * uTrail.y);
	fragState = cur + tail;
}
'''
tsd = shader('trail_shader', TRAIL, 625, 325)
ftr = make(feedbackTOP, 'fb_trail', 450, 175)
ftr.inputConnectors[0].connect(rd)
setpar(ftr, 'top', 'trail_state')
tg = make(glslTOP, 'trail', 625, 175)
setpar(tg, 'pixeldat', tsd.name)
setpar(tg, 'computedat', '')
setpar(tg, 'format', 'rgba16float')             # 8 bits: la estela nunca llega a negro (residuos)
setpar(tg, 'numcolorbufs', 2)
tg.inputConnectors[0].connect(rd)
tg.inputConnectors[1].connect(ftr)
uniforms(tg, [('uTrail', (U + 'trail_keep(parent())', P + 'Trailfade'))])
undock(tg, tsd)
tst = make(renderselectTOP, 'trail_state', 800, 175)
setpar(tst, 'top', 'trail')
setpar(tst, 'bufferindex', 1)
osw = make(switchTOP, 'out_sw', 800, 0)
osw.inputConnectors[0].connect(rd)
osw.inputConnectors[1].connect(tg)
setexpr(osw, 'index', '1 if %sTrails.eval() else 0' % P)
no = make(nullTOP, 'null_out', 975, 0)
no.inputConnectors[0].connect(osw)
o1 = make(outTOP, 'out1', 1150, 0)
o1.inputConnectors[0].connect(no)
o1.par.label = 'particles'
comp.par.opviewer = './null_out'

# Audio + Modulate comunes (audiomod.install): páginas, red am_*, conversión de la 2.1 y route
ORDER = ['System', 'Birth', 'Forces', 'Look', 'Tempo', 'Audio', 'Attractor', 'Trails', 'Output', 'About']
try:
	comp.sortCustomPages(*[n for n in ORDER if n in [x.name for x in comp.customPages]])
except Exception as e:
	print('build1: AVISO, no pude ordenar páginas:', e)
OLD_AUDIO = ['audio_select', 'audio_mono', 'audio_lowpass', 'audio_band', 'audio_rms', 'audio_gain', 'null_audio',
			 'audio_level', 'audio_lag', 'null_level', 'hit_sub', 'hit_logic', 'null_hit', 'exec_hit', 'hit']
am.install(comp, {'auto_targets': True, 'input': 'in2', 'targets': MOD_T, 'defaults': MOD_DEF, 'pos': (100, -1400), 'legacy_ops': OLD_AUDIO,
				  'legacy_level': [('Tosize', 'sizescale', 'mul'), ('Toturb', 'turbulence', 'add')],
				  'legacy_slots': legacy_slots, 'legacy_pars': legacy_pars})
print('build1: hecho')
