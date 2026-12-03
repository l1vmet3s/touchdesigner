# analogFX 2.0 — build1: película (con polvo y rayas, stocks y split toning), cinta VHS y tubo CRT (tempo y audio)
# Ejecutar DENTRO del COMP (Text DAT build1 → Run Script). Idempotente; conserva el panel.
#
#   in1 ─┬───────────────────────────────────────────────────────────────┐
#        ├→ soft_down (¼ de res, mipmap) → soft_blur → soft_sw ──────────┤  (Softness y Glow del CRT)
#        │                      └→ halo_pick (brillos) → halo_blur → halo_sw ┤
#        └───────────────────────────────────────────────────────────── analog (GLSL, 1 pasada)
#   analog → null_fx → cross1 (Dry/Wet) → switch1 (Bypass) → out1
#
# 2.0.0: parte de analogFX 1.1 (módulo 26) SIN la impresión (ahora printFX, módulo 37) ni el Light Leak.
# Con VHS y CRT apagados se ve igual que la 1.1 con Print Mode Off. Orden del shader: pantalla abombada →
# weave / tracking / roll → muestreo con canales desplazados → color de cinta (croma, luma) → softness →
# halation → tono → flicker / flash / viñeta → ruido y dropouts de cinta → grano → tubo (glow, scanlines,
# máscara de fósforo, entrelazado, barra de refresco, borde del cristal).
# Con un bloque apagado, su Switch pasa a un Constant de 1 px y su cadena no cocina.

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
			elif p.isMenu and str(val) not in p.menuNames:
				print('restore: %s=%r ya no es válido, queda %r' % (name, val, p.val))
			elif p.isMenu:
				p.val = str(val)
			else:
				p.val = val
		except Exception as e:
			print('restore: AVISO', name, e)

def gate(names, expr):
	for n in names:
		try:
			comp.par[n].enableExpr = expr
		except Exception as e:
			print('build1: AVISO, enableExpr %s:' % n, e)

# ---------------------------------------------------------------------------
# 1. Parámetros
# ---------------------------------------------------------------------------
PAGES = ('Film', 'Optics', 'Tone', 'VHS', 'CRT', 'Tempo', 'FX')        # Audio / Modulate: audiomod (no se destruyen)
OLD_PAGES = ('Print', 'Leak')                  # de la 1.1: ahora printFX / fuera
saved = snapshot(PAGES)
for pg in list(comp.customPages):
	if pg.name in PAGES or pg.name in OLD_PAGES:
		pg.destroy()

def num(page, name, label, default, lo, hi, clamp=(True, False), size=1):
	ps = page.appendFloat(name, label=label, size=size)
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

def pmenu(name, label, names, labels, default):
	# menú en la página actual (pg)
	p = pg.appendMenu(name, label=label)[0]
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

pg = comp.appendCustomPage('Film')
toggle(pg, 'Grain', 'Grain', True)
num(pg, 'Grainamount', 'Grain Amount', 0.12, 0.0, 0.5)
num(pg, 'Grainsize', 'Grain Size (px)', 1.5, 1.0, 6.0, (True, False))
num(pg, 'Grainfps', 'Grain FPS (0 = every frame)', 24.0, 0.0, 60.0, (True, False))
toggle(pg, 'Graincolor', 'Color Grain', False)
num(pg, 'Grainmid', 'Grain on Midtones', 0.7, 0.0, 1.0, (True, True))
toggle(pg, 'Softness', 'Softness', True)
num(pg, 'Softamount', 'Softness Amount', 0.35, 0.0, 1.0, (True, True))
num(pg, 'Softsize', 'Softness Size', 4.0, 1.0, 20.0, (True, False))
num(pg, 'Softedge', 'Soft Edges Only', 0.0, 0.0, 1.0, (True, True))
toggle(pg, 'Halation', 'Halation', True)
num(pg, 'Haloamount', 'Halation Amount', 0.4, 0.0, 2.0)
num(pg, 'Halothreshold', 'Halation Threshold', 0.7, 0.0, 1.0, (True, True))
num(pg, 'Halosize', 'Halation Size', 8.0, 1.0, 30.0, (True, False))
rgb(pg, 'Halotint', 'Halation Tint', (1.0, 0.35, 0.15))
# Polvo y rayas de la película proyectada (0 = apagado): motas oscuras (y alguna clara) y rayas verticales finas
# que a veces duran varios cuadros. Cambian a Dust FPS.
num(pg, 'Dustamount', 'Dust Specks', 0.0, 0.0, 1.0, (True, True))
num(pg, 'Dustsize', 'Speck Size (px)', 2.5, 1.0, 8.0, (True, False))
num(pg, 'Scratches', 'Scratches', 0.0, 0.0, 1.0, (True, True))
num(pg, 'Scratchwidth', 'Scratch Width (px)', 1.5, 0.5, 4.0, (True, False))
num(pg, 'Dustfps', 'Dust FPS', 12.0, 1.0, 30.0, (True, False))
gate(('Dustsize',), 'me.par.Dustamount > 0')
gate(('Scratchwidth',), 'me.par.Scratches > 0')
gate(('Dustfps',), 'me.par.Dustamount > 0 or me.par.Scratches > 0')

pg = comp.appendCustomPage('Optics')
toggle(pg, 'Chanoffset', 'Channel Offset', True)
# Red y Blue se desplazan a lo largo de una dirección (Angle) o, en Radial, desde el centro hacia fuera (como una lente)
pmenu('Chanmode', 'Channel Mode', ['linear', 'radial'], ['Linear (angle)', 'Radial (lens)'], 'linear')
num(pg, 'Chanred', 'Red Shift (px)', 1.5, -10.0, 10.0, (False, False))
num(pg, 'Chanblue', 'Blue Shift (px)', -1.5, -10.0, 10.0, (False, False))
num(pg, 'Chanangle', 'Shift Angle (deg)', 0.0, -180.0, 180.0, (False, False))
gate(('Chanangle',), "me.par.Chanmode == 'linear'")
num(pg, 'Chanjitter', 'Channel Jitter (px)', 0.3, 0.0, 4.0)
toggle(pg, 'Weave', 'Gate Weave', True)
num(pg, 'Weaveamount', 'Weave Amount (px)', 1.0, 0.0, 10.0)
num(pg, 'Weavespeed', 'Weave Speed', 1.0, 0.0, 6.0)
toggle(pg, 'Flicker', 'Flicker', True)
num(pg, 'Flickeramount', 'Flicker Amount', 0.04, 0.0, 0.5)
num(pg, 'Flickerfps', 'Flicker FPS', 12.0, 1.0, 60.0, (True, False))
toggle(pg, 'Vignette', 'Vignette', True)
num(pg, 'Vigamount', 'Vignette Amount', 0.35, 0.0, 1.0, (True, True))
num(pg, 'Vigradius', 'Vignette Radius', 0.75, 0.1, 1.5)
num(pg, 'Vigsoft', 'Vignette Softness', 0.6, 0.01, 1.5)

pg = comp.appendCustomPage('Tone')
# Stock: carga un look de película en los controles de esta página (siguen editables)
pmenu('Stock', 'Load Film Stock', ['pick', 'warm', 'cool', 'bleach', 'cross', 'sepia', 'faded', 'mono'],
	  ['Load Stock…', 'Warm print', 'Cool print', 'Bleach bypass', 'Cross process', 'Sepia', 'Faded old print', 'Black and white'], 'pick')
num(pg, 'Fade', 'Fade (lift blacks)', 0.06, 0.0, 0.5, (True, True))
rgb(pg, 'Fadecolor', 'Fade Color', (0.12, 0.1, 0.13))
num(pg, 'Contrast', 'Contrast', 0.95, 0.5, 1.5)
num(pg, 'Saturation', 'Saturation', 0.85, 0.0, 2.0)
rgb(pg, 'Tint', 'Tint', (1.0, 0.96, 0.88))
num(pg, 'Tintamount', 'Tint Amount', 0.4, 0.0, 1.0, (True, True))
# Split toning: un tinte para las sombras y otro para las luces (0 = apagado)
rgb(pg, 'Splitshadow', 'Shadow Tint', (0.45, 0.6, 0.9))
rgb(pg, 'Splithigh', 'Highlight Tint', (1.0, 0.82, 0.55))
num(pg, 'Splitamount', 'Split Tone Amount', 0.0, 0.0, 1.0, (True, True))
num(pg, 'Splitbalance', 'Split Balance', 0.0, -1.0, 1.0, (True, True))
gate(('Splitshadowr', 'Splitshadowg', 'Splitshadowb', 'Splithighr', 'Splithighg', 'Splithighb', 'Splitbalance'), 'me.par.Splitamount > 0')

pg = comp.appendCustomPage('VHS')
# Cinta de vídeo. Todo a 0 = apagado. Tracking: bandas que se tuercen (y, abajo, la franja de cabezas);
# Chroma Bleed: el color se arrastra hacia un lado; Luma Smear / Edge Ringing: imagen blanda con halos;
# Dropouts: rayas cortas de cinta dañada; Tape Wobble: la imagen ondula despacio; Tape Noise: nieve en rayas.
num(pg, 'Vhsrate', 'Tape Update Rate (Hz)', 12.0, 1.0, 60.0, (True, False))
num(pg, 'Vhstracking', 'Tracking Error (px)', 0.0, 0.0, 60.0)
num(pg, 'Vhsspeed', 'Tracking Speed', 0.4, 0.0, 4.0)
num(pg, 'Vhsbandsize', 'Tracking Band Size', 1.0, 0.3, 4.0)
num(pg, 'Vhsrandom', 'Tracking Randomness', 0.6, 0.0, 1.0, (True, True))
num(pg, 'Vhsheadswitch', 'Head Switching (height)', 0.0, 0.0, 0.15)
num(pg, 'Vhschroma', 'Chroma Bleed (px)', 0.0, 0.0, 40.0)
num(pg, 'Vhssoft', 'Luma Smear (px)', 0.0, 0.0, 8.0)
num(pg, 'Vhsring', 'Edge Ringing', 0.0, 0.0, 2.0)
num(pg, 'Vhsdropouts', 'Dropouts', 0.0, 0.0, 1.0, (True, True))
num(pg, 'Vhsdroplen', 'Dropout Length (px)', 80.0, 10.0, 300.0, (True, False))
pmenu('Vhsdroptype', 'Dropout Type', ['white', 'dark', 'both'], ['White', 'Dark', 'Both'], 'both')
num(pg, 'Vhswobble', 'Tape Wobble (px)', 0.0, 0.0, 30.0)
num(pg, 'Vhsnoise', 'Tape Noise', 0.0, 0.0, 1.0, (True, True))
num(pg, 'Vhsnoisesize', 'Noise Grain Size (px)', 5.0, 1.0, 24.0, (True, False))
num(pg, 'Vhsnoisevar', 'Noise Variability', 0.6, 0.0, 1.0, (True, True))
num(pg, 'Vhsnoisecolor', 'Noise Color', 0.25, 0.0, 1.0, (True, True))
gate(('Vhsspeed', 'Vhsbandsize', 'Vhsrandom'), 'me.par.Vhstracking > 0 or me.par.Vhsglitchamount > 0')
gate(('Vhsdroplen', 'Vhsdroptype'), 'me.par.Vhsdropouts > 0')
gate(('Vhsnoisesize', 'Vhsnoisevar', 'Vhsnoisecolor'), 'me.par.Vhsnoise > 0')

pg = comp.appendCustomPage('CRT')
# Tubo de rayos catódicos. Todo a 0 = apagado.
num(pg, 'Crtcurve', 'Curvature', 0.0, 0.0, 1.0, (True, True))
num(pg, 'Crtcorner', 'Corner Radius', 0.0, 0.0, 0.3, (True, True))
num(pg, 'Crtbezel', 'Glass Edge Darkening', 0.0, 0.0, 1.0, (True, True))
num(pg, 'Crtglow', 'Phosphor Glow', 0.0, 0.0, 1.5)
num(pg, 'Crtscan', 'Scanlines', 0.0, 0.0, 1.0, (True, True))
num(pg, 'Crtscanpx', 'Scanline Pitch (px)', 3.0, 2.0, 12.0, (True, False))
num(pg, 'Crtmask', 'Phosphor Mask', 0.0, 0.0, 1.0, (True, True))
pmenu('Crtmasktype', 'Mask Type', ['aperture', 'shadow', 'slot'], ['Aperture grille (stripes)', 'Shadow mask (triads)', 'Slot mask'], 'aperture')
num(pg, 'Crtmaskpx', 'Mask Pitch (px)', 3.0, 1.0, 8.0, (True, False))
num(pg, 'Crtconv', 'Convergence Error (px)', 0.0, 0.0, 8.0)
num(pg, 'Crtbar', 'Refresh Bar', 0.0, 0.0, 1.0, (True, True))
num(pg, 'Crtbarspeed', 'Bar Speed (Hz)', 0.2, -2.0, 2.0, (False, False))
num(pg, 'Crtinterlace', 'Interlace Flicker', 0.0, 0.0, 1.0, (True, True))
gate(('Crtscanpx',), 'me.par.Crtscan > 0')
gate(('Crtmasktype', 'Crtmaskpx'), 'me.par.Crtmask > 0')
gate(('Crtbarspeed',), 'me.par.Crtbar > 0')

pg = comp.appendCustomPage('Tempo')
pmenu('Sync', 'Tempo Sync', ['timeline', 'manual', 'free'], ['Timeline Tempo', 'Manual BPM', 'Free (1 beat = 1 s)'], 'timeline')
num(pg, 'Bpm', 'Manual BPM', 124.0, 40.0, 200.0)
pg.appendPulse('Resync', label='Resync (beat = now)')
pmenu('Flashevery', 'Flash Every (beats)', ['off', '0.25', '0.5', '1', '2', '4', '8', '16'],
	  ['Off', '1/4', '1/2', '1', '2', '4', '8', '16'], 'off')
toggle(pg, 'Flashonhit', 'Flash on Audio Hit', False)
num(pg, 'Flashamount', 'Flash Amount', 0.25, 0.0, 2.0)
num(pg, 'Flashdecay', 'Flash Decay (of interval)', 0.4, 0.05, 1.0, (True, True))
pmenu('Vhsglitchevery', 'Tracking Burst Every (beats)', ['off', '0.5', '1', '2', '4', '8', '16', '32'],
	  ['Off', '1/2', '1', '2', '4', '8', '16', '32'], 'off')
toggle(pg, 'Vhsglitchonhit', 'Tracking Burst on Audio Hit', False)
num(pg, 'Vhsglitchamount', 'Burst Amount', 1.0, 0.0, 3.0)
num(pg, 'Vhsglitchdecay', 'Burst Decay (beats)', 0.5, 0.05, 8.0)
pmenu('Vhsrollevery', 'Vertical Roll Every (beats)', ['off', '1', '2', '4', '8', '16', '32'], ['Off', '1', '2', '4', '8', '16', '32'], 'off')
toggle(pg, 'Vhsrollonhit', 'Vertical Roll on Audio Hit', False)
num(pg, 'Vhsrollchance', 'Roll Chance', 0.5, 0.0, 1.0, (True, True))
num(pg, 'Vhsrolldur', 'Roll Duration (beats)', 1.5, 0.25, 8.0)

# Audio y Modulate comunes (2.1): Text DAT audiomod (builds/_shared/audiomod_module.py, bloque AUDIOMOD); install
# (al final) crea / actualiza las páginas Audio y Modulate sin destruirlas. Level → X de la 2.0 → slots de Modulate.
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
amd = make(textDAT, 'audiomod', -250, 1450)
amd.par.language = 'python'
amd.text = AUDIOMOD
am = amd.module
MOD_T = [('grainamount', 'Grain Amount', 'Grainamount'),
		 ('softamount', 'Softness Amount', 'Softamount'),
		 ('haloamount', 'Halation Amount', 'Haloamount'),
		 ('halothreshold', 'Halation Threshold', 'Halothreshold'),
		 ('dustamount', 'Dust Specks', 'Dustamount'),
		 ('scratches', 'Scratches', 'Scratches'),
		 ('chanred', 'Red Shift', 'Chanred'),
		 ('chanblue', 'Blue Shift', 'Chanblue'),
		 ('chanangle', 'Shift Angle', 'Chanangle'),
		 ('chanjitter', 'Channel Jitter', 'Chanjitter'),
		 ('weaveamount', 'Weave Amount', 'Weaveamount'),
		 ('flickeramount', 'Flicker Amount', 'Flickeramount'),
		 ('vigamount', 'Vignette Amount', 'Vigamount'),
		 ('fade', 'Fade', 'Fade'),
		 ('contrast', 'Contrast', 'Contrast'),
		 ('saturation', 'Saturation', 'Saturation'),
		 ('tintamount', 'Tint Amount', 'Tintamount'),
		 ('splitamount', 'Split Tone Amount', 'Splitamount'),
		 ('vhstracking', 'Tracking Error', 'Vhstracking'),
		 ('vhsheadswitch', 'Head Switching', 'Vhsheadswitch'),
		 ('vhschroma', 'Chroma Bleed', 'Vhschroma'),
		 ('vhssoft', 'Luma Smear', 'Vhssoft'),
		 ('vhsring', 'Edge Ringing', 'Vhsring'),
		 ('vhsdropouts', 'Dropouts', 'Vhsdropouts'),
		 ('vhswobble', 'Tape Wobble', 'Vhswobble'),
		 ('vhsnoise', 'Tape Noise', 'Vhsnoise'),
		 ('crtcurve', 'CRT Curvature', 'Crtcurve'),
		 ('crtglow', 'Phosphor Glow', 'Crtglow'),
		 ('crtscan', 'Scanlines', 'Crtscan'),
		 ('crtmask', 'Phosphor Mask', 'Crtmask'),
		 ('crtconv', 'Convergence Error', 'Crtconv'),
		 ('crtbar', 'Refresh Bar', 'Crtbar'),
		 ('crtinterlace', 'Interlace Flicker', 'Crtinterlace'),
		 ('drywet', 'Dry/Wet', 'Drywet')]
MOD_DEF = ['grainamount', 'flickeramount', 'haloamount', 'vhstracking', 'crtconv', 'dustamount']

pg = comp.appendCustomPage('FX')
num(pg, 'Drywet', 'Dry/Wet', 1.0, 0.0, 1.0, (True, True))
toggle(pg, 'Bypass', 'Bypass', False)

if 'Chanr1' in saved:                                      # 1.1 / 2.0 preliminar: dos campos x / y por canal
	import math
	r1, r2 = saved.pop('Chanr1')[2], saved.pop('Chanr2', (None, None, 0.0))[2]
	b1, b2 = saved.pop('Chanb1', (None, None, 0.0))[2], saved.pop('Chanb2', (None, None, 0.0))[2]
	ang = 0.0 if abs(r2) < 1e-6 else math.atan2(r2, r1)
	saved['Chanred'] = (ParMode.CONSTANT, None, r1 if ang == 0.0 else math.hypot(r1, r2))
	saved['Chanblue'] = (ParMode.CONSTANT, None, b1 * math.cos(ang) + b2 * math.sin(ang))
	saved['Chanangle'] = (ParMode.CONSTANT, None, math.degrees(ang))
restore(saved)
print('build1: parámetros OK')

# ---------------------------------------------------------------------------
# 2. Red
# ---------------------------------------------------------------------------
P = 'parent().par.'

UTIL = '''# util: tempo, Flash, ráfagas y rodillo de la cinta, barra de refresco y audio. Python en expresiones
# de uniforms (unas pocas funciones por frame) y en los golpes de audio; nada por píxel.
import math
import random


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


def am(comp):
	return comp.op('audiomod').module


def val(comp, name):
	"""El par tal cual, o su Modulate (lo resuelve audiomod)."""
	return am(comp).val(comp, name)


def hits(comp):
	return am(comp).hit_count(comp) if comp.par.Audio.eval() else 0


def last_hit_t(comp, key):
	"""Hora del último golpe. absTime vuelve a 0 al abrir el proyecto y el storage viaja en el .toe:
	un golpe "en el futuro" es de otra sesión y cuenta como ninguno (si no, se descartaban todos)."""
	t = comp.fetch(key, -1e9, search=False)
	return t if t <= absTime.seconds else -1e9


def since_hit(comp):
	# beats (al tempo actual) desde el último golpe de audio
	return am(comp).hit_age(comp) * rate(comp)


def env(ph, decay, attack=0.0):
	# golpe: sube en `attack` beats y baja a 0 en `decay` beats (cuadrático)
	if ph < 0.0:
		return 0.0
	a = min(ph / attack, 1.0) if attack > 0.0 else 1.0
	d = max(0.0, 1.0 - max(ph - attack, 0.0) / max(decay, 1e-3))
	return a * d * d


# ---- Flash ----
def flash(comp):
	p = comp.par
	e = 0.0
	if p.Flashevery.eval() != 'off':
		ev = float(p.Flashevery.eval())
		e = env((beats(comp) / ev) % 1.0, p.Flashdecay.eval())
	if p.Flashonhit.eval() and p.Audio.eval() and hits(comp) > 0:
		ev = float(p.Flashevery.eval()) if p.Flashevery.eval() != 'off' else 1.0
		e = max(e, env(since_hit(comp) / ev, p.Flashdecay.eval()))
	return p.Flashamount.eval() * e


# ---- VHS: ráfaga de tracking y rodillo vertical ----
def glitch(comp):
	"""Ráfaga de tracking 0.. (× Burst Amount): cada N beats o con el golpe de audio. Se apaga en Burst Decay beats."""
	p = comp.par
	e = 0.0
	if p.Vhsglitchevery.eval() != 'off':
		ev = float(p.Vhsglitchevery.eval())
		e = env((beats(comp) / ev) % 1.0 * ev, p.Vhsglitchdecay.eval(), 0.05)
	if p.Vhsglitchonhit.eval() and p.Audio.eval() and hits(comp) > 0:
		e = max(e, env(since_hit(comp), p.Vhsglitchdecay.eval(), 0.05))
	return e * p.Vhsglitchamount.eval()


def roll_state(comp):
	"""(desplazamiento vertical 0..1, hueco negro 0..): una vuelta completa que frena, al ritmo o con el golpe."""
	p = comp.par
	dur = p.Vhsrolldur.eval()
	ph = -1.0
	idx = 0
	if p.Vhsrollevery.eval() != 'off':
		ev = float(p.Vhsrollevery.eval())
		x = beats(comp) / ev
		idx = int(x // 1)
		if random.Random(idx * 6007 + 11).random() < p.Vhsrollchance.eval():
			ph = (x % 1.0) * ev
	if p.Vhsrollonhit.eval() and p.Audio.eval() and hits(comp) > 0:
		hp = since_hit(comp)
		if 0.0 <= hp < dur and (ph < 0.0 or hp < ph):
			ph = hp
	if ph < 0.0 or ph >= dur:
		return 0.0, 0.0
	x = ph / dur
	return 1.0 - (1.0 - x) * (1.0 - x), 0.05 * (1.0 - x)


def roll(comp, i):
	return roll_state(comp)[i]


def vhs_seed(comp):
	"""Semilla del ruido de la cinta: cambia a Tape Update Rate si algo de la cinta se mueve; 0 (sin depender del tiempo) si no."""
	p = comp.par
	on = val(comp, 'Vhstracking') > 0 or val(comp, 'Vhsdropouts') > 0 or val(comp, 'Vhsnoise') > 0 or val(comp, 'Vhsheadswitch') > 0
	if not on and p.Vhsglitchamount.eval() > 0 and (p.Vhsglitchevery.eval() != 'off' or p.Vhsglitchonhit.eval()):
		on = True
	return int(absTime.seconds * p.Vhsrate.eval()) % 100000 + 1 if on else 0


# ---- Optics: desplazamiento de canales ----
def chan(comp, i):
	"""uChan: (rojo x, rojo y, azul x, azul y) en px. Linear: a lo largo del ángulo; Radial: (px en el borde, 0)."""
	p = comp.par
	if not p.Chanoffset.eval():
		return 0.0
	r, b = val(comp, 'Chanred'), val(comp, 'Chanblue')
	if p.Chanmode.eval() == 'radial':
		return (r, 0.0, b, 0.0)[i]
	a = math.radians(val(comp, 'Chanangle'))
	c, s = math.cos(a), math.sin(a)
	return (r * c, r * s, b * c, b * s)[i]


# ---- película: polvo y rayas, stocks ----
def dust_seed(comp):
	"""Semilla del polvo: cambia a Dust FPS si hay polvo o rayas; 0 (sin depender del tiempo) si no."""
	p = comp.par
	if val(comp, 'Dustamount') > 0 or val(comp, 'Scratches') > 0:
		return int(absTime.seconds * p.Dustfps.eval()) % 100000 + 1
	return 0


STOCKS = {
	'warm': dict(Fade=0.04, Contrast=1.05, Saturation=1.1, Tint=(1.0, 0.9, 0.75), Tintamount=0.35, Splitamount=0.0),
	'cool': dict(Fade=0.04, Contrast=1.05, Saturation=1.0, Tint=(0.8, 0.92, 1.0), Tintamount=0.35, Splitamount=0.0),
	'bleach': dict(Fade=0.0, Contrast=1.35, Saturation=0.45, Tintamount=0.0, Splitamount=0.0),
	'cross': dict(Fade=0.04, Contrast=1.2, Saturation=1.25, Tintamount=0.0, Splitamount=0.7,
				  Splitshadow=(0.2, 0.75, 0.65), Splithigh=(1.0, 0.8, 0.35), Splitbalance=0.0),
	'sepia': dict(Fade=0.06, Contrast=1.0, Saturation=0.0, Tint=(1.0, 0.85, 0.6), Tintamount=1.0, Splitamount=0.0),
	'faded': dict(Fade=0.14, Contrast=0.9, Saturation=0.7, Tint=(1.0, 0.96, 0.88), Tintamount=0.25, Splitamount=0.0),
	'mono': dict(Fade=0.04, Contrast=1.2, Saturation=0.0, Tintamount=0.0, Splitamount=0.0),
}


def apply_stock(comp, name):
	d = STOCKS.get(name)
	if d is None:
		return
	for k, v in d.items():
		if isinstance(v, tuple):
			for ch, x in zip('rgb', v):
				getattr(comp.par, k + ch).val = x
		else:
			getattr(comp.par, k).val = v
	comp.par.Stock.val = 'pick'


def params_changed(comp, par):
	if par.name == 'Stock':
		apply_stock(comp, par.eval())


# ---- CRT ----
def bar_phase(comp):
	p = comp.par
	if val(comp, 'Crtbar') <= 0.0:
		return 0.0
	return (absTime.seconds * p.Crtbarspeed.eval()) % 1.0


def parity(comp):
	return int(absTime.frame) % 2 if val(comp, 'Crtinterlace') > 0.0 else 0
'''
ut = make(textDAT, 'util', -600, 450)
ut.par.language = 'python'
ut.text = UTIL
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
lcd = make(textDAT, 'libclock', -400, 450)
lcd.par.language = 'python'
lcd.text = LIBCLOCK
br = make(constantCHOP, 'beat_rate', -600, 760)
setpar(br, 'const0name', 'rate')
setexpr(br, 'const0value', U + 'rate(parent())')
bs = make(speedCHOP, 'beat_speed', -425, 760)
connect(bs, 0, br)
bl = make(constantCHOP, 'beat_lib', -600, 860)
setpar(bl, 'const0name', 'rate')
setexpr(bl, 'const0value', "op('libclock').module.held(parent(), True)")
bw = make(switchCHOP, 'beat_src', -250, 760)
connect(bw, 0, bs)
connect(bw, 1, bl)
setexpr(bw, 'index', "1 if %sSync.eval() == 'timeline' else 0" % P)
nb = make(nullCHOP, 'null_beats', -75, 760)
connect(nb, 0, bw)

pe = make(parameterexecuteDAT, 'param_exec', -200, 450)
setpar(pe, 'op', '..')
setpar(pe, 'pars', 'Resync Stock')
setpar(pe, 'onpulse', True)
setpar(pe, 'valuechange', True)
pe.text = '''def onValueChange(par, prev):
	op('util').module.params_changed(parent(), par)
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
pe.cook(force=True)                              # sin un primer cook no avisa de los cambios hechos justo después

# audio: in2 → red am_* de audiomod (install, al final)
i2 = make(inCHOP, 'in2', -600, 950)
i2.par.label = 'audio'

i1 = make(inTOP, 'in1', -600, 0)

# desenfoques a ¼ de resolución (el shader los reescala con filtro lineal)
sd = make(resolutionTOP, 'soft_down', -425, -200)
connect(sd, 0, i1)
setpar(sd, 'outputresolution', 'quarter')
setpar(sd, 'inputfiltertype', 'mipmap')
setpar(sd, 'format', 'rgba16float')
sb = make(blurTOP, 'soft_blur', -250, -200)
connect(sb, 0, sd)
setpar(sb, 'type', 'gaussian')
setexpr(sb, 'size', P + 'Softsize')
HALO = '''// halo_pick: solo lo que pasa del umbral, teñido (para Halation)
out vec4 fragColor;
uniform vec4 uHalo;    // rgb = Halation Tint, w = Halation Threshold
void main() {
	vec4 c = texture(sTD2DInputs[0], vUV.st);
	vec3 rgb = c.a > 0.0 ? c.rgb / c.a : vec3(0.0);
	float l = dot(rgb, vec3(0.299, 0.587, 0.114));
	float k = max(l - uHalo.w, 0.0) / max(1.0 - uHalo.w, 1e-3);
	fragColor = vec4(rgb * uHalo.rgb * k * c.a, 1.0);
}
'''
hd = make(textDAT, 'halo_shader', -250, -500)
hd.par.language = 'glsl'
hd.text = HALO
hp = make(glslTOP, 'halo_pick', -250, -350)
connect(hp, 0, sd)
setpar(hp, 'pixeldat', 'halo_shader')
setpar(hp, 'computedat', '')
setpar(hp, 'format', 'rgba16float')
hb = make(blurTOP, 'halo_blur', -75, -350)
connect(hb, 0, hp)
setpar(hb, 'type', 'gaussian')
setexpr(hb, 'size', P + 'Halosize')

none = make(constantTOP, 'none_1px', -75, -500)
setpar(none, 'outputresolution', 'custom')
setpar(none, 'resolutionw', 1)
setpar(none, 'resolutionh', 1)
for c_ in ('colorr', 'colorg', 'colorb', 'alpha'):
	setpar(none, c_, 0.0)
ss = make(switchTOP, 'soft_sw', 100, -200)
connect(ss, 0, none)
connect(ss, 1, sb)
setexpr(ss, 'index', "int((%sSoftness.eval() and %sSoftamount.eval() > 0) or %sCrtglow.eval() > 0)" % (P, P, P))
hs = make(switchTOP, 'halo_sw', 100, -350)
connect(hs, 0, none)
connect(hs, 1, hb)
setexpr(hs, 'index', 'int(%sHalation.eval() and %sHaloamount.eval() > 0)' % (P, P))

MAIN = '''// analog: película, cinta VHS y tubo CRT en una pasada. Entradas: 0 = imagen, 1 = suave (¼ res), 2 = halo (¼ res)
out vec4 fragColor;
uniform vec4 uTime;    // x = tiempo (s, envuelto), y = semilla del grano (por Grain FPS), z = semilla del flicker, w = semilla del jitter
uniform vec4 uGrain;   // x = Amount (0 = apagado), y = tamaño px, z = color, w = medios tonos
uniform vec4 uSoft;    // x = Softness Amount (0 = apagado), y = solo bordes, z = Halation Amount (0 = apagado)
uniform vec4 uChan;    // xy = offset rojo px, zw = offset azul px (0 = apagado)
uniform vec4 uChan2;   // x = jitter px
uniform vec4 uWeave;   // x = Weave Amount px, y = Weave Speed, z = Flicker Amount
uniform vec4 uVig;     // x = Vignette Amount, y = radio, z = suavidad
uniform vec4 uTone;    // x = Fade, y = Contrast, z = Saturation, w = Tint Amount
uniform vec4 uFadeCol;
uniform vec4 uTint;
uniform vec4 uFlash;   // x = flash (brillo extra del golpe)
uniform vec4 uVhs;     // x = Tracking px, y = Chroma Bleed px, z = Luma Smear px, w = Edge Ringing
uniform vec4 uVhs2;    // x = Dropouts, y = Tape Wobble px, z = Tape Noise, w = Head Switching (alto)
uniform vec4 uVhs3;    // x = roll (0..1), y = hueco del roll, z = ráfaga de tracking, w = semilla de la cinta (0 = quieta)
uniform vec4 uVhs4;    // x = tamaño de las bandas de tracking, y = velocidad de las bandas, z = aleatoriedad, w = largo de los dropouts px
uniform vec4 uVhs5;    // x = tamaño del grano del ruido px, y = variabilidad del ruido, z = ruido de color, w = tipo de dropout (0 blanco, 1 oscuro, 2 ambos)
uniform vec4 uDust;    // x = polvo, y = tamaño de las motas px, z = rayas, w = ancho de las rayas px
uniform vec4 uDust2;   // x = semilla del polvo (0 = sin polvo ni rayas)
uniform vec4 uSplit;   // x = Split Tone Amount, y = balance
uniform vec4 uSplitS;  // tinte de las sombras
uniform vec4 uSplitH;  // tinte de las luces
uniform vec4 uCrt;     // x = curvatura, y = radio de las esquinas, z = borde del cristal, w = Glow
uniform vec4 uCrt2;    // x = Scanlines, y = paso px, z = máscara de fósforo, w = tipo (0 apertura, 1 sombra, 2 ranura)
uniform vec4 uCrt3;    // x = paso de la máscara px, y = convergencia px, z = barra de refresco, w = entrelazado
uniform vec4 uCrt4;    // x = fase de la barra 0..1, y = paridad del campo

uint hashu(uint x){
	x ^= x >> 16; x *= 0x7feb352du;
	x ^= x >> 15; x *= 0x846ca68bu;
	x ^= x >> 16; return x;
}
float h1(uint a, uint b){ return float(hashu(a * 747796405u + b * 2891336453u + 1u) & 0x00ffffffu) / 16777216.0; }
float vnoise(float t, uint s){                 // ruido 1D suave (para weave / flicker / cinta)
	float i = floor(t), f = fract(t);
	float u = f * f * (3.0 - 2.0 * f);
	return mix(h1(uint(int(i) + 100000), s), h1(uint(int(i) + 100001), s), u) * 2.0 - 1.0;
}

vec4 Unpre(vec4 c) { return vec4(c.a > 0.0 ? c.rgb / c.a : vec3(0.0), c.a); }
float Luma(vec3 c) { return dot(c, vec3(0.299, 0.587, 0.114)); }
// YIQ (el color de la cinta: luma nítida, croma arrastrada)
vec3 ToYIQ(vec3 c) { return vec3(dot(c, vec3(0.299, 0.587, 0.114)), dot(c, vec3(0.596, -0.274, -0.322)), dot(c, vec3(0.211, -0.523, 0.312))); }
vec3 FromYIQ(vec3 y) { return vec3(y.x + 0.956 * y.y + 0.621 * y.z, y.x - 0.272 * y.y - 0.647 * y.z, y.x - 1.106 * y.y + 1.703 * y.z); }

// máscara de fósforo: 0 rejilla de apertura (franjas), 1 máscara de sombra (tríadas en filas desplazadas), 2 ranura
vec3 PhosphorMask(vec2 fc, float pitch, int type) {
	float x = fc.x / pitch;
	vec3 lo = vec3(0.25);
	float g = 1.0;
	if (type == 1) {
		x += mod(floor(fc.y / (pitch * 2.0)), 2.0) * 1.5;
		float gy = fract(fc.y / (pitch * 2.0));
		g = 0.55 + 0.45 * smoothstep(0.0, 0.25, gy) * (1.0 - smoothstep(0.65, 0.9, gy));
	} else if (type == 2) {
		float row = floor(fc.y / (pitch * 4.0));
		x += mod(row, 2.0) * 1.5;
		g = 1.0 - 0.7 * smoothstep(0.78, 0.86, fract(fc.y / (pitch * 4.0)));
	}
	float i = mod(floor(x), 3.0);
	vec3 m = i < 0.5 ? vec3(1.0, 0.25, 0.25) : i < 1.5 ? vec3(0.25, 1.0, 0.25) : vec3(0.25, 0.25, 1.0);
	m *= g;
	return m * (3.0 / (m.r + m.g + m.b + 1e-3)) * (type == 0 ? 1.0 : 0.9);
}

// dropout: raya corta de cinta dañada (1-3 líneas, cabeza brillante que se apaga en cola). Devuelve su intensidad
// en este píxel, cuánto se desplaza la imagen debajo (px) y si es clara (1) u oscura (0)
float Dropout(vec2 fc, uint sd, float resx, out float shiftpx, out float kind) {
	float best = 0.0;
	shiftpx = 0.0;
	kind = 1.0;
	uint row = uint(fc.y);
	for (int dy = 0; dy < 3; dy++) {
		uint rs = row - uint(dy);
		if (uint(dy) > row || h1(rs, sd + 17u) >= uVhs2.x * 0.035) continue;
		float hgt = 1.0 + floor(h1(rs, sd + 31u) * 3.0);
		if (float(dy) >= hgt) continue;
		float x0 = h1(rs, sd + 19u) * resx;
		float len = uVhs4.w * (0.4 + 1.3 * h1(rs, sd + 23u));
		float t = (fc.x - x0) / len;
		if (t < 0.0 || t > 1.0) continue;
		float prof = smoothstep(0.0, 0.05, t) * (1.0 - smoothstep(0.45, 1.0, t));          // cabeza brillante, cola que se apaga
		float vf = 1.0 - 0.3 * float(dy);                                                 // las líneas de abajo, más flojas
		float k = h1(rs, sd + 37u);
		float typ = uVhs5.w < 0.5 ? 1.0 : uVhs5.w < 1.5 ? 0.0 : (k < 0.5 ? 1.0 : 0.0);
		if (prof * vf > best) {
			best = prof * vf;
			kind = typ;
			shiftpx = (h1(rs, sd + 41u) - 0.5) * 14.0 * best;
		}
	}
	return best;
}

void main() {
	vec2 res = uTDOutputInfo.res.zw;
	vec2 uv = vUV.st;
	vec2 sp = vUV.st * 2.0 - 1.0;                  // posición en la pantalla, −1..1
	float scr = 1.0;                                // 1 dentro del cristal
	// CRT: pantalla abombada (el centro de cada lado queda en su sitio) y esquinas redondeadas
	if (uCrt.x > 0.0) {
		vec2 p = sp * (1.0 + uCrt.x * 0.22 * dot(sp, sp)) / (1.0 + uCrt.x * 0.22);
		uv = p * 0.5 + 0.5;
		if (any(lessThan(uv, vec2(0.0))) || any(greaterThan(uv, vec2(1.0)))) scr = 0.0;
	}
	if (uCrt.y > 0.0) {
		vec2 d = abs(sp) - (1.0 - uCrt.y);
		float sd = length(max(d, 0.0)) + min(max(d.x, d.y), 0.0) - uCrt.y;
		scr *= clamp(0.5 - sd * res.y * 0.5, 0.0, 1.0);
	}
	// gate weave: el cuadro baila (ruido suave en el tiempo, px)
	if (uWeave.x > 0.0)
		uv += vec2(vnoise(uTime.x * uWeave.y, 11u), vnoise(uTime.x * uWeave.y, 23u)) * uWeave.x / res;
	// cinta: ondulación, tracking (bandas que se tuercen), franja de cabezas y rodillo vertical
	float dxpx = 0.0;
	if (uVhs.x > 0.0 || uVhs3.z > 0.0) {
		uint sd = uint(uVhs3.w);
		// bandas que derivan despacio por la imagen (Tracking Speed) y de tamaño ajustable
		float bn = vnoise(vUV.t * 14.0 / max(uVhs4.x, 0.1) + uTime.x * uVhs4.y, 71u);
		float band = smoothstep(0.45, 1.0, abs(bn)) * bn;
		// intermitencia: el error sube y baja con el tiempo, a rachas (Tracking Randomness)
		float act = mix(1.0, smoothstep(0.15, 0.8, 0.5 + 0.5 * vnoise(uTime.x * 0.4, 97u)), uVhs4.z);
		// temblor fino por línea, a la velocidad de la cinta
		float jit = 1.0 + (h1(uint(gl_FragCoord.y / 3.0), sd + 7u) - 0.5) * 0.7 * uVhs4.z;
		dxpx += band * jit * (act * uVhs.x * (1.0 + uVhs3.z * 2.0) + uVhs3.z * 40.0);
	}
	if (uVhs2.x > 0.0) {
		float sh, kd;
		Dropout(gl_FragCoord.xy, uint(uVhs3.w), res.x, sh, kd);
		dxpx += sh;
	}
	if (uVhs2.y > 0.0)
		dxpx += vnoise(vUV.t * 3.0 + uTime.x * 0.6, 83u) * uVhs2.y;
	if (uVhs2.w > 0.0 && vUV.t < uVhs2.w) {
		float k = 1.0 - vUV.t / uVhs2.w;
		dxpx += (h1(uint(gl_FragCoord.y), uint(uVhs3.w) + 3u) - 0.5) * 2.0 * 60.0 * k * k;
	}
	uv.x += dxpx / res.x;
	float rollmask = 1.0;
	if (uVhs3.x > 0.0 || uVhs3.y > 0.0) {
		float f = fract(uv.y + uVhs3.x);
		rollmask = step(uVhs3.y, f);
		uv.y = f;
	}
	// desplazamiento de canales (+ jitter por frame del grano) y convergencia del tubo (crece hacia los bordes)
	vec2 oR = uChan.xy / res, oB = uChan.zw / res;
	if (uChan2.y > 0.5) {                          // Radial: como la aberración de una lente (crece hacia los bordes)
		oR = sp * uChan.x / res;
		oB = sp * uChan.z / res;
	}
	if (uChan2.x > 0.0) {
		uint s = uint(uTime.w);
		oR += (vec2(h1(s, 1u), h1(s, 2u)) - 0.5) * 2.0 * uChan2.x / res;
		oB += (vec2(h1(s, 3u), h1(s, 4u)) - 0.5) * 2.0 * uChan2.x / res;
	}
	if (uCrt3.y > 0.0) {
		vec2 cv = sp * uCrt3.y / res;
		oR += cv;
		oB -= cv;
	}
	vec4 c = texture(sTD2DInputs[0], uv);
	c.r = texture(sTD2DInputs[0], uv + oR).r;
	c.b = texture(sTD2DInputs[0], uv + oB).b;
	// color de cinta: luma algo blanda con halos, croma arrastrada hacia la derecha
	if (uVhs.y > 0.0 || uVhs.z > 0.0 || uVhs.w > 0.0) {
		vec2 px = vec2(1.0 / res.x, 0.0);
		vec3 y0 = ToYIQ(c.rgb);
		float ys = y0.x;
		if (uVhs.z > 0.0 || uVhs.w > 0.0) {
			float lw = uVhs.z > 0.0 ? uVhs.z : 1.5;
			vec3 sn = vec3(0.0), sw = vec3(0.0);
			for (int i = -2; i <= 2; i++) {
				sn += texture(sTD2DInputs[0], uv + px * float(i) * lw * 0.5).rgb;
				sw += texture(sTD2DInputs[0], uv + px * float(i) * lw * 1.5).rgb;
			}
			float yn = Luma(sn / 5.0), yw = Luma(sw / 5.0);
			ys = uVhs.z > 0.0 ? yn : y0.x;
			ys += uVhs.w * (ys - yw);                // halos: lo que pasa de la media ancha rebota
		}
		vec3 iq = y0;
		if (uVhs.y > 0.0) {
			vec3 cs = vec3(0.0);
			for (int i = 0; i < 8; i++) cs += texture(sTD2DInputs[0], uv - px * (float(i) / 7.0) * uVhs.y).rgb;
			iq = ToYIQ(cs / 8.0);
		}
		c.rgb = FromYIQ(vec3(ys, iq.y, iq.z));
	}
	// softness: mezcla con la versión desenfocada (¼ res), opcionalmente solo hacia los bordes
	if (uSoft.x > 0.0) {
		vec4 b = texture(sTD2DInputs[1], uv);
		b.r = texture(sTD2DInputs[1], uv + oR).r;
		b.b = texture(sTD2DInputs[1], uv + oB).b;
		float e = smoothstep(0.15, 1.0, length((vUV.st - 0.5) * 2.0));
		c = mix(c, b, uSoft.x * mix(1.0, e, uSoft.y));
	}
	vec4 u = Unpre(c);
	vec3 rgb = u.rgb;
	// halation: halo de los brillos (ya teñido y premultiplicado por su alpha)
	if (uSoft.z > 0.0) rgb += texture(sTD2DInputs[2], uv).rgb * uSoft.z;
	// tono: contraste, saturación, tinte, negros levantados
	rgb = (rgb - 0.5) * uTone.y + 0.5;
	float l = Luma(rgb);
	rgb = mix(vec3(l), rgb, uTone.z);
	rgb = mix(rgb, rgb * uTint.rgb, uTone.w);
	if (uSplit.x > 0.0) {                          // sombras y luces con su tinte (se suma, para que también tiña los negros)
		float sw = smoothstep(0.0, 1.0, clamp(Luma(rgb) + uSplit.y * 0.35, 0.0, 1.0));
		rgb += ((uSplitS.rgb - 0.5) * (1.0 - sw) + (uSplitH.rgb - 0.5) * sw) * 0.4 * uSplit.x;
	}
	rgb = mix(uFadeCol.rgb, vec3(1.0), clamp(rgb, 0.0, 1.0)) * uTone.x + rgb * (1.0 - uTone.x);
	// flicker: brillo que parpadea a Flicker FPS · flash: brillo extra en el golpe
	if (uWeave.z > 0.0) rgb *= 1.0 + (h1(uint(uTime.z), 7u) * 2.0 - 1.0) * uWeave.z;
	if (uFlash.x > 0.0) rgb *= 1.0 + uFlash.x;
	// viñeta: oscurece hacia las esquinas (radio en fracción de la media diagonal)
	if (uVig.x > 0.0) {
		float r = length((vUV.st - 0.5) * 2.0);
		rgb *= 1.0 - uVig.x * smoothstep(uVig.y, uVig.y + uVig.z, r);
	}
	// película proyectada: polvo (motas oscuras y alguna clara) y rayas verticales finas, que cambian a Dust FPS
	if (uDust2.x > 0.0 && (uDust.x > 0.0 || uDust.z > 0.0)) {
		uint ds = uint(uDust2.x);
		if (uDust.x > 0.0) {
			float cell = max(uDust.y * 7.0, 8.0);
			vec2 q = gl_FragCoord.xy / cell;
			ivec2 gi = ivec2(floor(q));
			vec2 f = fract(q);
			uint kk = uint(gi.x + 4000) * 73856093u ^ uint(gi.y + 4000) * 19349663u;
			if (h1(kk, ds + 3u) < uDust.x * 0.12) {
				vec2 cc = vec2(0.2 + 0.6 * h1(kk, ds + 4u), 0.2 + 0.6 * h1(kk, ds + 5u));
				float r = uDust.y * (0.3 + 0.7 * h1(kk, ds + 6u));
				float cov = clamp((r - length((f - cc) * cell)) * 0.9 + 0.5, 0.0, 1.0);
				rgb = mix(rgb, h1(kk, ds + 7u) < 0.8 ? vec3(0.03) : vec3(0.95), cov * 0.85);
			}
		}
		if (uDust.z > 0.0) {
			for (int i = 0; i < 3; i++) {
				uint si = (ds / uint(1 + 2 * i)) * 3u + uint(i);           // la 2.ª y la 3.ª duran 3 y 5 cuadros
				if (h1(si, 41u) > uDust.z) continue;
				float x0 = h1(si, 43u) * res.x + 3.0 * sin(gl_FragCoord.y * 0.04 + float(i) * 2.1);
				float y0 = h1(si, 47u) * res.y * 0.6;
				float y1 = y0 + (0.3 + 0.7 * h1(si, 53u)) * res.y * 0.6;
				float ends = smoothstep(y0, y0 + 20.0, gl_FragCoord.y) * (1.0 - smoothstep(y1 - 30.0, y1, gl_FragCoord.y));
				float line = clamp(1.0 - abs(gl_FragCoord.x - x0) / uDust.w, 0.0, 1.0);
				rgb += line * ends * (0.2 + 0.35 * h1(si, 59u));
			}
		}
	}
	// cinta: nieve orgánica en rayas, franja de cabezas con ruido y dropouts
	if (uVhs2.z > 0.0 || uVhs2.x > 0.0 || uVhs2.w > 0.0) {
		uint sd = uint(uVhs3.w);
		uint row = uint(gl_FragCoord.y);
		if (uVhs2.z > 0.0) {
			// cada línea con su ancho de grano (rayas cortas y largas) y su nivel
			float cw = max(1.0, uVhs5.x * mix(1.0, mix(0.4, 2.8, h1(row, sd + 6u)), uVhs5.y));
			uint cx = uint(gl_FragCoord.x / cw);
			float n = h1(cx * 73856093u ^ row * 19349663u, sd + 9u) - 0.5;
			float rj = h1(row, sd + 5u) - 0.5;
			// zonas más cargadas que derivan y cambian despacio, y algún renglón entero que sube
			float mv = mix(1.0, 0.2 + 1.7 * smoothstep(0.15, 0.9, 0.5 + 0.5 * vnoise(vUV.t * 5.0 + uTime.x * 0.35, 131u)), uVhs5.y);
			float streak = h1(row / 2u, sd + 11u) < 0.05 * uVhs5.y ? (h1(row, sd + 12u) - 0.25) : 0.0;
			float low = 1.0 - smoothstep(0.0, 0.12, vUV.t);
			float amtn = uVhs2.z * mv * (0.6 + 1.4 * low);
			rgb += (n * 0.55 + rj * 0.3 * (0.4 + h1(row / 3u, sd + 13u)) + streak * 0.5) * amtn;
			if (uVhs5.z > 0.0)                                                             // ruido de color suave
			{
				uint ck = cx * 73856093u ^ row * 19349663u;
				rgb += vec3(h1(ck, sd + 14u) - 0.5, h1(ck, sd + 15u) - 0.5, h1(ck, sd + 16u) - 0.5) * 0.35 * uVhs5.z * amtn;
			}
		}
		if (uVhs2.w > 0.0 && vUV.t < uVhs2.w) {
			float n = h1(uint(gl_FragCoord.x / 3.0) * 73856093u ^ row * 19349663u, sd + 43u);
			rgb = mix(rgb, vec3(n * 0.9), (1.0 - vUV.t / uVhs2.w) * 0.8);
		}
		if (uVhs2.x > 0.0) {
			float sh, kd;
			float di = Dropout(gl_FragCoord.xy, sd, res.x, sh, kd);
			if (di > 0.0) {
				float n = h1(uint(gl_FragCoord.x / 2.0), row * 7u + sd);
				float lv = kd > 0.5 ? 0.7 + 0.3 * n : 0.06 * n;
				vec3 tn = vec3(0.14 * (h1(uint(gl_FragCoord.x / 3.0), row + sd + 3u) - 0.5), -0.05 * n, 0.18 * (h1(uint(gl_FragCoord.x / 4.0), row + sd + 5u) - 0.5));
				rgb = mix(rgb, vec3(lv) + tn, di * 0.88);
			}
		}
	}
	// grano: por bloques de Grain Size px, nuevo a Grain FPS, más fuerte en los medios tonos
	if (uGrain.x > 0.0) {
		uvec2 g = uvec2(floor(gl_FragCoord.xy / max(uGrain.y, 1.0)));
		uint s = uint(uTime.y);
		uint k = g.x * 73856093u ^ g.y * 19349663u;
		float lm = clamp(Luma(rgb), 0.0, 1.0);
		float w = mix(1.0, 4.0 * lm * (1.0 - lm), uGrain.w);
		float n = (h1(k, s) + h1(k, s + 7919u)) - 1.0;                     // ~ triangular, −1..1
		if (uGrain.z > 0.5)
			rgb += vec3(n, (h1(k, s + 31u) + h1(k, s + 37u)) - 1.0, (h1(k, s + 41u) + h1(k, s + 43u)) - 1.0) * uGrain.x * w;
		else
			rgb += n * uGrain.x * w;
	}
	// tubo: brillo del fósforo, scanlines, máscara, entrelazado, barra de refresco y borde del cristal
	if (uCrt.w > 0.0) {                              // solo lo claro sangra (en pantalla: no quema los fondos claros)
		vec3 gl = max(texture(sTD2DInputs[1], uv).rgb - 0.35, 0.0) / 0.65;
		rgb = 1.0 - (1.0 - rgb) * (1.0 - clamp(gl * uCrt.w * 0.5, 0.0, 0.95));
	}
	if (uCrt2.x > 0.0) {
		float s = 0.5 + 0.5 * cos(6.2831853 * gl_FragCoord.y / max(uCrt2.y, 1.0));
		float k = uCrt2.x * (1.0 - 0.35 * clamp(Luma(rgb), 0.0, 1.0));
		rgb *= mix(1.0, s, k) / (1.0 - 0.5 * k);
	}
	if (uCrt2.z > 0.0)
		rgb *= mix(vec3(1.0), PhosphorMask(gl_FragCoord.xy, max(uCrt3.x, 1.0), int(uCrt2.w + 0.5)), uCrt2.z);
	if (uCrt3.w > 0.0)
		rgb *= 1.0 - uCrt3.w * 0.5 * step(0.5, mod(floor(gl_FragCoord.y) + uCrt4.y, 2.0));
	if (uCrt3.z > 0.0) {
		float d = abs(fract(vUV.t - uCrt4.x + 0.5) - 0.5);
		rgb *= 1.0 + uCrt3.z * 0.4 * exp(-d * d / 0.012);
	}
	if (uCrt.z > 0.0)
		rgb *= 1.0 - uCrt.z * smoothstep(0.7, 1.0, length(sp) * 0.7071);
	rgb = clamp(rgb, 0.0, 1.0) * scr * rollmask;
	// fuera del cristal (o en el hueco del rodillo): negro opaco; dentro, el alpha de la imagen
	float a = (uCrt.x > 0.0 || uCrt.y > 0.0 || uVhs3.y > 0.0) ? mix(1.0, u.a, scr * rollmask) : u.a;
	fragColor = TDOutputSwizzle(vec4(rgb * a, a));
}
'''
md = make(textDAT, 'analog_shader', 300, 175)
md.par.language = 'glsl'
md.text = MAIN
g = make(glslTOP, 'analog', 300, 0)
connect(g, 0, i1)
connect(g, 1, ss)
connect(g, 2, hs)
setpar(g, 'inputextenduv', 'hold')               # bordes: repite el borde (con weave / convergencia no entra negro)
setpar(g, 'pixeldat', 'analog_shader')
setpar(g, 'computedat', '')

def uniforms(top, items):
	top.seq.vec.numBlocks = len(items)
	for i, (uname, exprs) in enumerate(items):
		setpar(top, 'vec%dname' % i, uname)
		for cn in 'xyzw':
			pv = getattr(top.par, 'vec%dvalue%s' % (i, cn))
			pv.mode = ParMode.CONSTANT
			pv.val = 0
		for cn, e in zip('xyzw', exprs):
			if e is not None:
				setexpr(top, 'vec%dvalue%s' % (i, cn), e)

ON = lambda flag, val: "(%s if %s%s.eval() else 0)" % (val, P, flag)
uniforms(hp, [('uHalo', (P + 'Halotintr', P + 'Halotintg', P + 'Halotintb', P + 'Halothreshold'))])
uniforms(g, [
	('uTime', ('absTime.seconds % 10000',
			   "int(absTime.seconds * %sGrainfps.eval()) if %sGrainfps.eval() > 0 else absTime.frame" % (P, P),
			   'int(absTime.seconds * %sFlickerfps.eval())' % P,
			   "int(absTime.seconds * %sGrainfps.eval()) if %sGrainfps.eval() > 0 else absTime.frame" % (P, P))),
	('uGrain', (ON('Grain', P + "Grainamount.eval()"), P + 'Grainsize', 'float(%sGraincolor)' % P, P + 'Grainmid')),
	('uSoft', (ON('Softness', P + 'Softamount.eval()'), P + 'Softedge', ON('Halation', P + "Haloamount.eval()"))),
	('uChan', tuple(U + 'chan(parent(), %d)' % i for i in range(4))),
	('uChan2', (ON('Chanoffset', P + 'Chanjitter.eval()'), "float(%sChanmode.eval() == 'radial')" % P)),
	('uWeave', (ON('Weave', P + 'Weaveamount.eval()'), P + 'Weavespeed', ON('Flicker', P + "Flickeramount.eval()"))),
	('uVig', (ON('Vignette', P + 'Vigamount.eval()'), P + 'Vigradius', P + 'Vigsoft')),
	('uTone', (P + 'Fade', P + 'Contrast', P + 'Saturation', P + 'Tintamount')),
	('uFadeCol', (P + 'Fadecolorr', P + 'Fadecolorg', P + 'Fadecolorb')),
	('uTint', (P + 'Tintr', P + 'Tintg', P + 'Tintb')),
	('uFlash', (U + 'flash(parent())',)),
	('uDust', (P + "Dustamount.eval()", P + 'Dustsize', P + "Scratches.eval()", P + 'Scratchwidth')),
	('uDust2', (U + 'dust_seed(parent())',)),
	('uSplit', (P + 'Splitamount', P + 'Splitbalance')),
	('uSplitS', (P + 'Splitshadowr', P + 'Splitshadowg', P + 'Splitshadowb')),
	('uSplitH', (P + 'Splithighr', P + 'Splithighg', P + 'Splithighb')),
	('uVhs', (P + "Vhstracking.eval()", P + 'Vhschroma', P + 'Vhssoft', P + 'Vhsring')),
	('uVhs2', (P + 'Vhsdropouts', P + 'Vhswobble', P + 'Vhsnoise', P + 'Vhsheadswitch')),
	('uVhs3', (U + 'roll(parent(), 0)', U + 'roll(parent(), 1)', U + 'glitch(parent())', U + 'vhs_seed(parent())')),
	('uVhs4', (P + 'Vhsbandsize', P + 'Vhsspeed', P + 'Vhsrandom', P + 'Vhsdroplen')),
	('uVhs5', (P + 'Vhsnoisesize', P + 'Vhsnoisevar', P + 'Vhsnoisecolor', "['white', 'dark', 'both'].index(%sVhsdroptype.eval())" % P)),
	('uCrt', (P + 'Crtcurve', P + 'Crtcorner', P + 'Crtbezel', P + 'Crtglow')),
	('uCrt2', (P + 'Crtscan', P + 'Crtscanpx', P + 'Crtmask', "['aperture', 'shadow', 'slot'].index(%sCrtmasktype.eval())" % P)),
	('uCrt3', (P + 'Crtmaskpx', P + "Crtconv.eval()", P + 'Crtbar', P + 'Crtinterlace')),
	('uCrt4', (U + 'bar_phase(parent())', U + 'parity(parent())')),
])
for top, keep in ((g, md), (hp, hd)):
	for d in list(top.docked):
		if d is not keep:
			d.destroy()
info = make(infoDAT, 'analog_info', 450, 175)
setpar(info, 'op', 'analog')

nf = make(nullTOP, 'null_fx', 475, 0)
connect(nf, 0, g)
# Dry/Wet: input 0 = seco, input 1 = efecto · Bypass: input 1 = seco
cr = make(crossTOP, 'cross1', 650, 0)
connect(cr, 0, i1)
connect(cr, 1, nf)
setexpr(cr, 'cross', P + 'Drywet')
sw = make(switchTOP, 'switch1', 825, 0)
connect(sw, 0, cr)
connect(sw, 1, i1)
setexpr(sw, 'index', 'int(%sBypass)' % P)
o = make(outTOP, 'out1', 1000, 0)
connect(o, 0, sw)
o.par.label = 'analog'
for old in ('noise_tex', 'noise_shader'):             # de la 1.1 (la impresión usaba el ruido; la película no)
	if comp.op(old) is not None:
		comp.op(old).destroy()
comp.par.opviewer = './out1'

# Audio + Modulate comunes (audiomod.install): páginas, red am_*, conversión de la 2.0 y route
ORDER = ['Film', 'Optics', 'Tone', 'VHS', 'CRT', 'Tempo', 'Audio', 'FX', 'About']
try:
	comp.sortCustomPages(*[n for n in ORDER if n in [x.name for x in comp.customPages]])
except Exception as e:
	print('build1: AVISO, no pude ordenar páginas:', e)
OLD_AUDIO = ['audio_select', 'audio_mono', 'audio_lowpass', 'audio_band', 'audio_rms', 'audio_gain', 'null_audio',
			 'audio_level', 'audio_lag', 'null_level', 'hit_sub', 'hit_logic', 'null_hit', 'exec_hit']
am.install(comp, {'auto_targets': True, 'input': 'in2', 'targets': MOD_T, 'defaults': MOD_DEF, 'pos': (-600, 950), 'legacy_ops': OLD_AUDIO,
				  'legacy_level': [('Tograin', 'grainamount', 'mul'), ('Toflicker', 'flickeramount', 'mul'),
								   ('Tohalo', 'haloamount', 'mul'), ('Totrack', 'vhstracking', 'mul'),
								   ('Toconv', 'crtconv', 'mul'), ('Todust', 'dustamount', 'mul')]})
print('build1: hecho')
