# readGEN — build2: animación In / Out por letra / palabra / línea / frase y disparadores (Beat del reloj común, botones)
# Ejecutar DENTRO del COMP, después de build1 (Text DAT build2 → Run Script). Idempotente.
#
#   Páginas nuevas Animate y Trigger. El módulo anim lleva la máquina de estados (static / in / shown / out / hidden); el vertex
#   shader calcula por glifo su progreso (unidad, orden, reparto y fase) y aplica Fade / Rise / Drop / Slide / Scale / Cut.
#   Python solo corre al disparar y, mientras algo entra o sale, para escribir la fase; quieto, el render se congela.
#   Audio Hit llega en build5 con el núcleo audiomod.

comp = me.parent()
VERSION = '0.1.0'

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

# Parámetros: se crean si faltan y se actualizan si existen (sin destruir páginas, #342).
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

def strmenu(pg, name, label, default):
	p, new = _get(name, lambda: pg.appendStrMenu(name, label=label))
	p.label = label
	p.default = default
	if new:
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

def ro_text(pg, name, label, val):
	p = text(pg, name, label, val)
	p.readOnly = False
	p.val = val
	p.readOnly = True
	return p

def pathpar(pg, kind, name, label):
	mk = {'folder': pg.appendFolder, 'file': pg.appendFile, 'dat': pg.appendDAT}[kind]
	p, new = _get(name, lambda: mk(name, label=label))
	p.label = label
	p.default = ''
	return p

def color(pg, name, label, vals):
	"""RGB (3 valores) o RGBA (4)."""
	p0 = getattr(comp.par, name + 'r', None)
	new = p0 is None
	if new:
		ps = (pg.appendRGBA if len(vals) == 4 else pg.appendRGB)(name, label=label)
	else:
		ps = list(p0.tuplet)
		ps[0].label = label
	for p, v in zip(ps, vals):
		p.default = v
		if new:
			p.val = v
	return ps[0]

def size2(pg, name, label, vals):
	p0 = getattr(comp.par, name + '1', None)
	new = p0 is None
	ps = pg.appendInt(name, label=label, size=2) if new else list(p0.tuplet)
	for sp, v in zip(ps, vals):
		sp.default = v
		sp.min = sp.normMin = 16
		sp.normMax = 1920
		sp.clampMin = True
		if new:
			sp.val = v
	return ps[0]

def section(p):
	try:
		p.startSection = True
	except Exception:
		pass

def sort_page(pg, names):
	try:
		pg.sort(*[n for n in names if getattr(comp.par, n, None) is not None or getattr(comp.par, n + 'r', None) is not None or getattr(comp.par, n + '1', None) is not None])
	except Exception as e:
		print('build1: AVISO, no pude ordenar {}: {}'.format(pg.name, e))


def pulse(pg, name, label):
	p, new = _get(name, lambda: pg.appendPulse(name, label=label))
	p.label = label
	return p

VERSION = '0.2.0'

# ---------------------------------------------------------------------------
# 1. Parámetros: páginas Animate y Trigger
# ---------------------------------------------------------------------------
UNIT_N = ['letter', 'word', 'line', 'sentence']
UNIT_L = ['Letter', 'Word', 'Line', 'Sentence']
FX_N = ['fade', 'rise', 'drop', 'slideleft', 'slideright', 'scale', 'cut']
FX_L = ['Fade', 'Rise', 'Drop', 'Slide Left', 'Slide Right', 'Scale', 'Cut']

pg = page('Animate')
p = toggle(pg, 'Animate', 'Animate (In / Out)', False)
menu(pg, 'Inunit', 'In Unit', UNIT_N, UNIT_L, 'word')
menu(pg, 'Ineffect', 'In Effect', FX_N, FX_L, 'rise')
p = menu(pg, 'Outunit', 'Out Unit', UNIT_N, UNIT_L, 'word')
section(p)
menu(pg, 'Outeffect', 'Out Effect', FX_N, FX_L, 'fade')
p = num(pg, 'f', 'Animduration', 'Duration of Each Piece (s)', 0.6, 0.02, 10.0, (True, False))
section(p)
num(pg, 'f', 'Animspread', 'Spread Across the Text (s)', 1.0, 0.0, 20.0, (True, False))
menu(pg, 'Animorder', 'Order', ['forward', 'reverse', 'center', 'random'], ['Forward', 'Reverse', 'Center Out', 'Random'], 'forward')
num(pg, 'i', 'Animseed', 'Seed (Random)', 1, 0, 999, (True, False))
num(pg, 'f', 'Animdist', 'Distance (× size)', 1.0, 0.0, 8.0, (True, False))
p = ro_text(pg, 'Animstate', 'State', 'Off')
section(p)
sort_page(pg, ['Animate', 'Inunit', 'Ineffect', 'Outunit', 'Outeffect', 'Animduration', 'Animspread', 'Animorder', 'Animseed', 'Animdist', 'Animstate'])

pg = page('Trigger')
p = pulse(pg, 'Playin', 'Play In')
pulse(pg, 'Playout', 'Play Out')
pulse(pg, 'Toggle', 'Toggle In / Out')
p = toggle(pg, 'Beattrig', 'Beat Trigger', False)
section(p)
menu(pg, 'Beatevery', 'Every (beats)', ['0.25', '0.5', '1', '2', '4', '8', '16', '32'],
	 ['1/4', '1/2', '1', '2', '4', '8', '16', '32'], '4')
menu(pg, 'Beataction', 'On Beat', ['toggle', 'replay'], ['Toggle In / Out', 'Replay In'], 'toggle')
sort_page(pg, ['Playin', 'Playout', 'Toggle', 'Beattrig', 'Beatevery', 'Beataction'])

ORDER = ['Text', 'Layout', 'Style', 'Highlight', 'Camera', 'Animate', 'Trigger', 'Audio', 'Modulate', 'Output', 'About']
try:
	comp.sortCustomPages(*[n for n in ORDER if n in [x.name for x in comp.customPages]])
except Exception as e:
	print('build2: AVISO, no pude ordenar páginas:', e)
for n_, v_ in (('Version', VERSION),):
	q_ = getattr(comp.par, n_, None)
	if q_ is not None:
		q_.readOnly = False
		q_.val = v_
		q_.readOnly = True
print('build2: parámetros OK')

# ---------------------------------------------------------------------------
# 2. Módulos: anim (estados y disparadores) y libclock (reloj común de la librería)
# ---------------------------------------------------------------------------
ANIM = '''# anim de readGEN (build2): máquina de estados de la animación In / Out y sus disparadores (Beat del reloj común, botones).
# Estados: 'static' (Animate Off: el texto se ve entero), 'in' (entrando), 'shown', 'out' (saliendo), 'hidden'.
# Python solo corre en el cambio de estado y, mientras algo entra o sale, escribe la fase (segundos) en el Constant CHOP
# `state`; el vertex shader calcula por glifo su progreso con esa fase (uAnim) y su unidad (letra / palabra / línea / frase).
# Quieto (static / shown / hidden): no escribe nada y el render se congela (Cache TOP).
import math

MODE = {'static': 0.0, 'in': 1.0, 'out': 2.0, 'hidden': 3.0, 'shown': 0.0}
UNITS = ('letter', 'word', 'line', 'sentence')
FX = ('fade', 'rise', 'drop', 'slideleft', 'slideright', 'scale', 'cut')
ORDERS = ('forward', 'reverse', 'center', 'random')
PULSES = ('Playin', 'Playout', 'Toggle')


def pv(comp, name, default):
	p = getattr(comp.par, name, None)
	return p.eval() if p is not None else default


def setch(comp, name, val):
	st = comp.op('state')
	if st is None:
		return
	for j in range(st.seq.const.numBlocks):
		if getattr(st.par, 'const%dname' % j).eval() == name:
			p = getattr(st.par, 'const%dvalue' % j)
			if abs(float(p.eval()) - float(val)) > 1e-9:
				p.val = float(val)
			return


def mode(comp):
	return comp.fetch('rg_mode', 'static', search=False)


def set_mode(comp, m, ui=True):
	comp.store('rg_mode', m)
	setch(comp, 'amode', MODE[m])
	if m != 'in' and m != 'out':
		setch(comp, 'aphase', 0.0)
	names = {'static': 'Off', 'in': 'Entering', 'shown': 'Shown', 'out': 'Leaving', 'hidden': 'Hidden'}
	set_ro(comp, 'Animstate', names[m])
	comp.op('util').module.wake(comp, 6)


def set_ro(comp, name, val):
	p = getattr(comp.par, name, None)
	if p is None or p.eval() == val:
		return
	p.readOnly = False
	p.val = val
	p.readOnly = True


def total(comp):
	return max(0.01, float(pv(comp, 'Animduration', 0.6)) + float(pv(comp, 'Animspread', 1.0)))


def start(comp, m):
	"""Empieza In u Out ahora (desde el principio de la animación)."""
	comp.store('rg_t0', absTime.seconds)
	set_mode(comp, m)
	setch(comp, 'aphase', 0.0)


def fire(comp, what):
	"""Una acción de disparo: 'in', 'out' o 'toggle'."""
	if not pv(comp, 'Animate', False):
		return
	m = mode(comp)
	if what == 'toggle':
		what = 'out' if m in ('in', 'shown') else 'in'
	if what == 'out' and m == 'hidden':
		return
	start(comp, what)


def refresh(comp):
	"""Tras una maqueta: nº de unidades (letras, palabras, líneas, frases) a state."""
	d = comp.op('util').module.DATA.get(comp.path)
	if d is None:
		return
	a = d['arr']
	n = len(a['wd'])
	empty = (n == 1 and a['ca'][0] == 0.0)
	vals = {'nlet': 0 if empty else n, 'nword': 0 if empty else int(a['wd'].max()) + 1,
			'nline': 0 if empty else int(a['ln'].max()) + 1, 'nsent': 0 if empty else int(a['sn'].max()) + 1}
	for k, v in vals.items():
		setch(comp, k, v)


def on_param(comp, par):
	"""Un par de Animate / Trigger cambió (sin rehacer la maqueta)."""
	n = par.name
	if n == 'Animate':
		if par.eval():
			start(comp, 'in')
		else:
			set_mode(comp, 'static')
	elif n in PULSES:
		fire(comp, {'Playin': 'in', 'Playout': 'out', 'Toggle': 'toggle'}[n])
	elif n in ('Beattrig', 'Beatevery'):
		comp.unstore('rg_k')
	comp.op('util').module.wake(comp, 6)


def active(comp):
	"""¿Algo entra o sale? (mantiene vivo el render)."""
	return mode(comp) in ('in', 'out')


def tick(comp):
	"""Cada frame (desde util.tick): Beat y avance de la fase. Solo hace algo con Animate On."""
	if not pv(comp, 'Animate', False):
		if mode(comp) != 'static':
			set_mode(comp, 'static')
		return
	if mode(comp) == 'static':
		start(comp, 'in')
	if pv(comp, 'Beattrig', False):
		lc = comp.op('libclock')
		if lc is not None:
			ev = float(pv(comp, 'Beatevery', '4'))
			k = int(math.floor(lc.module.beats() / ev))
			last = comp.fetch('rg_k', None, search=False)
			comp.store('rg_k', k)
			if last is not None and k != last:
				fire(comp, 'toggle' if pv(comp, 'Beataction', 'toggle') == 'toggle' else 'in')
	m = mode(comp)
	if m in ('in', 'out'):
		ph = absTime.seconds - comp.fetch('rg_t0', absTime.seconds, search=False)
		if ph >= total(comp):
			set_mode(comp, 'shown' if m == 'in' else 'hidden')
		else:
			setch(comp, 'aphase', ph)


def init(comp):
	comp.unstore('rg_k')
	set_mode(comp, 'static')
	refresh(comp)
	if pv(comp, 'Animate', False):
		start(comp, 'in')
'''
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
UTIL = '''# util de readGEN: texto largo → palabras → maqueta (marco, columnas, alineación) → atlas bitmap + SDF → instancias.
# DATA[comp.path] = arrays por glifo que lee glyph_chop (Script CHOP) al forzar su cook tras compose.
# Medidas: ancho de cada carácter y kerning de cada par, medidos una vez con evalTextSize de metrics0 a 200 px (en caché):
# cualquier cadena = suma de avances + kerning de sus pares (error < 0,002 px a 200 px, medido en el spike 2).
import math
import unicodedata

import numpy as np

try:
	import cv2
except Exception:
	cv2 = None

DATA = {}                 # comp.path → dict de arrays (un valor por glifo) + tablas de palabras
ATLAS = {}                # comp.path → info del atlas bitmap (celda, tamaño de fuente, mapa de caracteres)
SDF = {}                  # comp.path → {'key', 'arr', 'ok'}: atlas de distancias (Script TOP sdf_atlas)
LAST = {}                 # comp.path → resumen de la última maqueta
ADV = {}                  # (fuente, estilo, archivo) → {carácter: avance a MSIZE}
KRN = {}                  # (fuente, estilo, archivo) → {(a, b): kerning a MSIZE}
WORDS = {}                # (fuente, estilo, archivo, palabra) → (x de cada letra a MSIZE, ancho a MSIZE)
CAP = {}                  # altura de mayúsculas / tamaño por fuente
ATLAS_MAX = 1280          # licencia no comercial: ningún TOP pasa de 1280 px por lado
FONT_K = 0.6              # tamaño de la fuente en el atlas = 0,6 × celda
BASE_K = 0.3              # línea base a 0,3 × celda desde abajo
MSIZE = 200.0             # tamaño fijo de medida
SDF_SRC = 128             # celda del atlas fuente del SDF (px), tamaño de letra 0,6 × celda
SDF_CELL = 64            # celda del atlas SDF
SDF_MARGIN = 0.1          # pluma a 0,1 × celda desde la izquierda
SDF_SPREAD = 6.0         # alcance de la distancia (px del atlas SDF)
SDF_MAXCOLS = 10          # 10 × 128 = 1280: más de 100 caracteres distintos → sin SDF (solo bitmap)
ZOOM0 = 1.5               # con zoom ≤ ZOOM0, solo bitmap; con zoom ≥ ZOOM1, solo SDF; en medio, fundido
ZOOM1 = 2.5
HARD_MAX = 8000           # tope duro de Max Chars (spike 3)
NL = chr(10)
SENT = '.!?' + chr(8230)  # fin de frase: . ! ? …
CHANS = [['gx', 'gy', 'ga', 'gk'], ['ux', 'uy', 'up', 'uv'], ['cr', 'cg', 'cb', 'ca'], ['wd', 'ln', 'sn', 'ix']]


def pv(comp, name, default):
	p = getattr(comp.par, name, None)
	return p.eval() if p is not None else default


def set_ro(comp, name, val):
	p = getattr(comp.par, name, None)
	if p is None or p.eval() == val:
		return
	p.readOnly = False
	p.val = val
	p.readOnly = True


def canvas(comp):
	if pv(comp, 'Outres', 'project') == 'custom':
		return max(16, int(comp.par.Outsize1.eval())), max(16, int(comp.par.Outsize2.eval()))
	win = op('/perform')
	c = win.par.winop.eval() if win is not None else None
	if c is not None and hasattr(c.par, 'w'):
		return max(16, int(c.par.w.eval())), max(16, int(c.par.h.eval()))
	return 1280, 720


def sdf_mix(zoom):
	"""Cuánto SDF (0 = solo bitmap, 1 = solo SDF) según el zoom de la vista."""
	t = (float(zoom) - ZOOM0) / (ZOOM1 - ZOOM0)
	t = min(max(t, 0.0), 1.0)
	return t * t * (3.0 - 2.0 * t)


# ---- texto ----
def source_text(comp):
	"""Text DAT (todo su texto) si está; si no, el par Text."""
	d = pv(comp, 'Textdat', None)
	if d is not None and hasattr(d, 'text'):
		return d.text
	return str(pv(comp, 'Text', ''))


def clean_text(s):
	"""NFC, sin retornos de carro ni tabuladores; cada línea del origen es un párrafo."""
	s = unicodedata.normalize('NFC', s).replace(chr(13), '').replace(chr(9), ' ')
	return s


def clip_text(s, mx, mode):
	"""Recorta a mx caracteres: 'sentence' en la última frase completa, 'hard' justo en mx; añade …"""
	if len(s) <= mx:
		return s, False
	t = s[:mx]
	if mode == 'sentence':
		cut = max(t.rfind(e) for e in SENT)
		if cut > 0.3 * mx:
			return t[:cut + 1] + ' ' + chr(8230), True
		cut = t.rfind(' ')
		if cut > 0.3 * mx:
			return t[:cut].rstrip() + chr(8230), True
	return t.rstrip() + chr(8230), True


def paragraphs(s):
	"""Texto → lista de párrafos (listas de palabras). Una línea vacía es un párrafo vacío."""
	return [p.split() for p in s.split(NL)]


# ---- fuente y medidas ----
def _font_to(t, comp):
	ff = str(pv(comp, 'Fontfile', '')).strip()
	if t.par.fontfile.eval() != ff:
		t.par.fontfile = ff
	font = str(pv(comp, 'Font', 'Arial')).strip() or 'Arial'
	if t.par.font.eval() != font:
		t.par.font = font
	tf = str(pv(comp, 'Typeface', 'Regular'))
	names = list(t.par.typeface.menuNames)
	if names and tf not in names:
		tf = 'Regular' if 'Regular' in names else names[0]
	if t.par.typeface.eval() != tf:
		t.par.typeface = tf


def font_key(comp):
	"""Pone la fuente en metrics0 y en el atlas y devuelve su clave (fuente, estilo, archivo)."""
	mt = comp.op('metrics0')
	_font_to(comp.op('atlas0'), comp)
	_font_to(mt, comp)
	if mt.par.fontsizex.eval() != MSIZE:
		mt.par.fontsizex = MSIZE
	return (mt.par.font.eval(), mt.par.typeface.eval(), mt.par.fontfile.eval())


def adv(comp, fk, c):
	d = ADV.setdefault(fk, {})
	v = d.get(c)
	if v is None:
		v = d[c] = float(comp.op('metrics0').evalTextSize(c)[0])
	return v


def kern(comp, fk, a, b):
	d = KRN.setdefault(fk, {})
	v = d.get((a, b))
	if v is None:
		v = d[(a, b)] = float(comp.op('metrics0').evalTextSize(a + b)[0]) - adv(comp, fk, a) - adv(comp, fk, b)
	return v


def word_entry(comp, fk, w):
	"""(x de la pluma de cada letra, ancho) de una palabra a MSIZE, kerning incluido."""
	key = fk + (w,)
	e = WORDS.get(key)
	if e is None:
		if len(WORDS) > 60000:
			WORDS.clear()
		xs = np.zeros(len(w))
		x = 0.0
		for j, c in enumerate(w):
			xs[j] = x
			x += adv(comp, fk, c) + (kern(comp, fk, c, w[j + 1]) if j + 1 < len(w) else 0.0)
		e = WORDS[key] = (xs, x)
	return e


def cap_ratio(comp, fk):
	"""Altura de las mayúsculas / tamaño de la fuente, medida con una H (una vez por fuente)."""
	if fk in CAP:
		return CAP[fk]
	m = comp.op('text_measure')
	m.par.fontfile = fk[2]
	m.par.font = fk[0]
	if fk[1] in list(m.par.typeface.menuNames):
		m.par.typeface = fk[1]
	r = 0.72
	try:
		m.cook(force=True)
		a = m.numpyArray(delayed=False)[..., 3]
		rows = np.nonzero((a > 0.5).any(axis=1))[0]
		if len(rows):
			r = (rows.max() - 40 + 1) / 160.0
	except Exception as e:
		print('readGEN: medida de fuente', e)
	r = r if 0.3 < r < 1.2 else 0.72
	CAP[fk] = r
	return r


# ---- atlas bitmap (cada carácter distinto una vez, al tamaño en pantalla: 1 texel = 1 px) ----
def build_atlas(comp, fk, chars, f_want):
	t, sp = comp.op('atlas0'), comp.op('spec_atlas0')
	chars = sorted(set(c for c in chars if not c.isspace()))
	n = len(chars)
	cols = max(1, int(math.ceil(math.sqrt(max(n, 1)))))
	rows = max(1, int(math.ceil(max(n, 1) / float(cols))))
	cell = int(ATLAS_MAX // cols) if n else 16
	cell = max(16, min(cell, int(math.ceil(f_want / FONT_K)) + 2))
	f = min(f_want, cell * FONT_K)
	advm = {c: adv(comp, fk, c) for c in chars}
	mx = max(advm.values()) * f / MSIZE if advm else 0.0
	if mx > 0.92 * cell:                            # fuentes muy anchas: que la letra quepa en su celda
		f *= 0.92 * cell / mx
	if t.par.fontsizex.eval() != f:
		t.par.fontsizex = f
	a_px = {c: a * f / MSIZE for c, a in advm.items()}
	bl = float(round(BASE_K * cell))
	cmap = {}
	new = [['x', 'y', 'text']]
	for i, c in enumerate(chars):
		x0, y0 = (i % cols) * cell, (i // cols) * cell
		px = float(round((cell - a_px[c]) / 2.0))
		cmap[c] = (x0, y0, px)
		new.append(['%.2f' % (x0 + px), '%.2f' % (y0 + bl), c])
	w, h = cols * cell, rows * cell
	if t.par.resolutionw.eval() != w:
		t.par.resolutionw = w
	if t.par.resolutionh.eval() != h:
		t.par.resolutionh = h
	old = [[c.val for c in sp.row(r)] for r in range(sp.numRows)]
	if new != old:
		sp.clear()
		for r in new:
			sp.appendRow(r)
	ATLAS[comp.path] = {'cell': cell, 'f': f, 'bl': bl, 'w': w, 'h': h, 'map': cmap, 'n': n, 'cols': cols, 'rows': rows,
						'chars': chars, 'fkey': fk}
	if t.errors():
		print('readGEN: atlas0', t.errors())
	return ATLAS[comp.path]


# ---- atlas SDF (celda de 48 px, letra de 0,6 × celda, pluma a la izquierda; independiente del tamaño en pantalla) ----
def build_sdf(comp, fk, chars):
	"""Distancia con signo de cada carácter (Script TOP sdf_atlas). Solo se rehace si cambia la fuente o el juego de
	caracteres (0,24 ms por carácter en numpy + una pasada del Text TOP). Devuelve True si hay SDF."""
	chars = sorted(set(c for c in chars if not c.isspace()))
	n = len(chars)
	cols = max(1, int(math.ceil(math.sqrt(max(n, 1)))))
	key = (fk, tuple(chars))
	cur = SDF.get(comp.path)
	if cur is not None and cur['key'] == key:
		return cur['ok']
	if cv2 is None or n == 0 or cols > SDF_MAXCOLS:
		SDF[comp.path] = {'key': key, 'arr': None, 'ok': False, 'cols': cols}
		comp.op('sdf_atlas').cook(force=True)
		return False
	rows = int(math.ceil(n / float(cols)))
	src = comp.op('atlas_sdfsrc')
	sp = comp.op('spec_sdfsrc')
	_font_to(src, comp)
	fs = SDF_SRC * FONT_K
	if src.par.fontsizex.eval() != fs:
		src.par.fontsizex = fs
	if src.par.resolutionw.eval() != cols * SDF_SRC:
		src.par.resolutionw = cols * SDF_SRC
	if src.par.resolutionh.eval() != rows * SDF_SRC:
		src.par.resolutionh = rows * SDF_SRC
	bl = float(round(BASE_K * SDF_SRC))
	mg = SDF_MARGIN * SDF_SRC
	sp.clear()
	sp.appendRow(['x', 'y', 'text'])
	for i, c in enumerate(chars):
		sp.appendRow(['%.2f' % ((i % cols) * SDF_SRC + mg), '%.2f' % ((i // cols) * SDF_SRC + bl), c])
	src.cook(force=True)
	a = src.numpyArray(delayed=False)[..., 3]
	k = float(SDF_CELL) / SDF_SRC
	out = np.zeros((rows * SDF_CELL, cols * SDF_CELL, 4), dtype=np.float32)
	out[..., 3] = 1.0
	out[..., 0:3] = 0.0                              # 0 = muy fuera
	for i in range(n):
		x0, y0 = (i % cols) * SDF_SRC, (i // cols) * SDF_SRC
		cellp = a[y0:y0 + SDF_SRC, x0:x0 + SDF_SRC]
		m = (cellp > 0.5).astype(np.uint8)
		if m.any():
			din = cv2.distanceTransform(m, cv2.DIST_L2, cv2.DIST_MASK_PRECISE)
			dout = cv2.distanceTransform(1 - m, cv2.DIST_L2, cv2.DIST_MASK_PRECISE)
			d = np.where(m > 0, din - 0.5, -(dout - 0.5)).astype(np.float32)
			edge = (cellp > 0.03) & (cellp < 0.97)          # borde: el alfa da la posicion exacta dentro del pixel
			d[edge] = cellp[edge] - 0.5
			d = cv2.resize(d * k, (SDF_CELL, SDF_CELL), interpolation=cv2.INTER_AREA)
			v = np.clip(d / (2.0 * SDF_SPREAD) + 0.5, 0.0, 1.0)
		else:
			v = np.zeros((SDF_CELL, SDF_CELL), dtype=np.float32)
		xs, ys = (i % cols) * SDF_CELL, (i // cols) * SDF_CELL
		out[ys:ys + SDF_CELL, xs:xs + SDF_CELL, 0] = v
		out[ys:ys + SDF_CELL, xs:xs + SDF_CELL, 1] = v
		out[ys:ys + SDF_CELL, xs:xs + SDF_CELL, 2] = v
	SDF[comp.path] = {'key': key, 'arr': out, 'ok': True, 'cols': cols}
	comp.op('sdf_atlas').cook(force=True)
	return True


def fill_sdf(scriptOp):
	"""onCook de sdf_atlas: el atlas de distancias (rgba32f; sin SDF, un texel mínimo)."""
	d = SDF.get(scriptOp.parent().path)
	arr = d['arr'] if d is not None and d['arr'] is not None else np.zeros((8, 8, 4), dtype=np.float32)
	scriptOp.copyNumpyArray(arr.astype(np.float32))


# ---- maqueta ----
def layout(comp, fk, paras, W, H):
	"""Párrafos → glifos colocados. Devuelve (dict de arrays por glifo, resumen)."""
	f = max(4.0, float(pv(comp, 'Size', 0.035)) * H)
	k = f / MSIZE
	lead = float(pv(comp, 'Leading', 1.35)) * f
	t200 = float(pv(comp, 'Tracking', 0.0)) * MSIZE
	pad = 0.0 if pv(comp, 'Frame', 'padding') == 'full' else float(pv(comp, 'Padding', 0.06)) * min(W, H)
	fx0, fy0 = pad, pad
	fw, fh = max(f, W - 2.0 * pad), max(f, H - 2.0 * pad)
	ncol = max(1, int(pv(comp, 'Columns', 1)))
	gpx = float(pv(comp, 'Gutter', 2.0)) * f
	colw = max(f, (fw - gpx * (ncol - 1)) / ncol)
	colw200 = colw / k
	S = adv(comp, fk, ' ') + t200
	align = pv(comp, 'Align', 'left')
	jmax = float(pv(comp, 'Justifymax', 2.0))
	cap = cap_ratio(comp, fk) * f

	# palabras (global): texto, x de sus letras, ancho con tracking
	wtxt, ww, wlen = [], [], []
	xs_list = []
	for words in paras:
		for w in words:
			xs, wd = word_entry(comp, fk, w)
			n = len(w)
			wtxt.append(w)
			xs_list.append(xs)
			wlen.append(n)
			ww.append(wd + t200 * n)
	nw = len(wtxt)

	# líneas: [(primera palabra, última + 1, ¿última de su párrafo?)], voraz; un párrafo vacío = una línea en blanco (-1)
	lines = []
	i = 0
	for words in paras:
		if not words:
			lines.append((-1, -1, True))
			continue
		end = i + len(words)
		while i < end:
			j = i + 1
			tot = ww[i]
			while j < end and tot + S + ww[j] <= colw200:
				tot += S + ww[j]
				j += 1
			lines.append((i, j, j >= end))
			i = j
	nl = len(lines)

	# columnas y filas
	cap_rows = max(1, int((fh - cap) / lead) + 1) if fh > cap else 1
	if pv(comp, 'Colfill', 'balance') == 'balance':
		lpc = max(1, min(cap_rows, int(math.ceil(nl / float(ncol)))))
	else:
		lpc = cap_rows
	line_col = np.arange(nl) // lpc
	line_row = np.arange(nl) % lpc
	shown = int(min(nl, lpc * ncol))
	used_rows = min(lpc, nl)
	block = cap + (used_rows - 1) * lead
	va = pv(comp, 'Valign', 'top')
	voff = 0.0 if va == 'top' else ((fh - block) / 2.0 if va == 'center' else fh - block)

	# x de cada palabra dentro de su línea (a MSIZE)
	wx = np.zeros(nw)
	for li, (a, b, lastp) in enumerate(lines):
		if a < 0:
			continue
		n = b - a
		tot = sum(ww[a:b])
		nat = tot + S * (n - 1)
		gap = S
		x0 = 0.0
		if align == 'justify':
			if n > 1 and not lastp:
				g = (colw200 - tot) / (n - 1)
				if g <= S * jmax:
					gap = g
		elif align == 'center':
			x0 = (colw200 - nat) / 2.0
		elif align == 'right':
			x0 = colw200 - nat
		x = x0
		for q in range(a, b):
			wx[q] = x
			x += ww[q] + gap

	# glifos
	if nw == 0:
		return None, {'lines': 0, 'cols': ncol, 'shown': 0, 'glyphs': 0, 'f': f}
	lens = np.array(wlen)
	N = int(lens.sum())
	starts = np.concatenate(([0], np.cumsum(lens)[:-1]))
	loc = np.arange(N) - np.repeat(starts, lens)
	gx200 = np.concatenate(xs_list) + np.repeat(wx, lens) + t200 * loc
	wline = np.zeros(nw, dtype=np.int64)
	for li, (a, b, lastp) in enumerate(lines):
		if a >= 0:
			wline[a:b] = li
	gline = np.repeat(wline, lens)
	gcol = line_col[gline]
	grow = line_row[gline]
	keep = gcol < ncol
	X = fx0 + gcol * (colw + gpx) + gx200 * k
	Yd = fy0 + voff + cap + grow * lead
	chars = ''.join(wtxt)
	codes = np.frombuffer(chars.encode('utf-32-le'), dtype=np.uint32)
	# frase: una más tras una palabra que termina en . ! ? …
	ends = np.array([1 if (len(w) and w[-1] in SENT) else 0 for w in wtxt])
	sn_w = np.concatenate(([0], np.cumsum(ends)[:-1]))
	out = {'X': X, 'Y': H - Yd, 'codes': codes, 'wd': np.repeat(np.arange(nw), lens), 'ln': gline, 'sn': np.repeat(sn_w, lens),
		   'keep': keep, 'chars': chars}
	info = {'lines': nl, 'cols': ncol, 'shown': shown, 'glyphs': int(keep.sum()), 'f': f, 'words': nw, 'lpc': lpc,
			'wordspan': np.stack([starts, starts + lens], axis=1), 'wordline': wline}
	return out, info


def to_arrays(comp, out, at):
	"""Glifos colocados → arrays por canal (CHANS) para glyph_chop."""
	if out is None or not out['keep'].any():
		a = {ch: np.zeros(1, dtype=np.float32) for blk in CHANS for ch in blk}
		a['ca'][0] = 0.0
		return a
	m = out['keep']
	n = int(m.sum())
	codes = out['codes'][m]
	uniq = np.unique(codes)
	mp = at['map']
	x0 = np.zeros(len(uniq)); y0 = np.zeros(len(uniq)); px = np.zeros(len(uniq))
	for i, cd in enumerate(uniq):
		x0[i], y0[i], px[i] = mp.get(chr(int(cd)), (0.0, 0.0, 0.0))
	idx = np.searchsorted(uniq, codes)
	a = {ch: np.zeros(n, dtype=np.float32) for blk in CHANS for ch in blk}
	a['gx'] = np.round(out['X'][m]).astype(np.float32)           # horizontal y a escala 1: cada texel en su píxel
	a['gy'] = np.round(out['Y'][m]).astype(np.float32)
	a['gk'][:] = 1.0
	a['ux'], a['uy'], a['up'] = x0[idx].astype(np.float32), y0[idx].astype(np.float32), px[idx].astype(np.float32)
	col = (float(pv(comp, 'Colorr', 1.0)), float(pv(comp, 'Colorg', 1.0)), float(pv(comp, 'Colorb', 1.0)), float(pv(comp, 'Colora', 1.0)))
	for ch, v in zip(('cr', 'cg', 'cb', 'ca'), col):
		a[ch][:] = v
	a['wd'], a['ln'], a['sn'] = out['wd'][m].astype(np.float32), out['ln'][m].astype(np.float32), out['sn'][m].astype(np.float32)
	a['ix'] = np.arange(n, dtype=np.float32)
	return a


def fill(scriptOp):
	"""onCook de glyph_chop: una muestra por glifo."""
	comp = scriptOp.parent()
	a = DATA.get(comp.path)
	scriptOp.clear()
	scriptOp.isTimeSlice = False
	if a is None:
		scriptOp.numSamples = 1
		for blk in CHANS:
			for ch in blk:
				scriptOp.appendChan(ch)
		return
	arr = a['arr']
	scriptOp.numSamples = len(arr['gx'])
	for blk in CHANS:
		for ch in blk:
			scriptOp.appendChan(ch).copyNumpyArray(arr[ch])


def status(comp, info, cut, nchars, sdf_ok, at):
	msg = '%d chars%s · %d words · %d lines · %d columns' % (nchars, ' (cut)' if cut else '', info.get('words', 0), info['lines'], info['cols'])
	if info['shown'] < info['lines']:
		msg += ' · %d lines do not fit (reduce Size or add columns)' % (info['lines'] - info['shown'])
	if not sdf_ok and at['n'] > 0:
		msg += ' · no SDF (too many distinct characters): blurry when zoomed'
	set_ro(comp, 'Status', msg)


def compose(comp):
	W, H = canvas(comp)
	fk = font_key(comp)
	mx = min(HARD_MAX, max(1, int(pv(comp, 'Maxchars', 3000))))
	raw = clean_text(source_text(comp))
	txt, cut = clip_text(raw, mx, pv(comp, 'Overflow', 'sentence'))
	paras = paragraphs(txt)
	out, info = layout(comp, fk, paras, W, H)
	chars = out['chars'] if out is not None else ''
	at = build_atlas(comp, fk, chars, info['f'])
	sdf_ok = build_sdf(comp, fk, chars)
	arr = to_arrays(comp, out, at)
	DATA[comp.path] = {'arr': arr, 'info': info, 'text': txt, 'paras': paras, 'out': out}
	gc = comp.op('glyph_chop')
	if gc is not None:
		gc.cook(force=True)
	st = comp.op('state')
	if st is not None:
		vals = (len(txt), info['glyphs'], info['lines'], info['cols'], at['cell'], at['bl'], float(sdf_ok), float(cut), at['f'])
		for j, v in enumerate(vals):
			p = getattr(st.par, 'const%dvalue' % j)
			if p.eval() != v:
				p.val = v
	LAST[comp.path] = info
	status(comp, info, cut, len(txt), sdf_ok, at)
	comp.store('rg_key', watch_key(comp))
	an = comp.op('anim')
	if an is not None:
		an.module.refresh(comp)                    # nº de letras / palabras / líneas / frases para la animación
	wake(comp)
	return out


def moving(comp):
	"""¿Algo se anima? (entra o sale texto)."""
	an = comp.op('anim')
	return an is not None and an.module.active(comp)


def wake(comp, frames=4):
	"""Render en vivo unos frames (los uniforms del GLSL MAT se evalúan una vez por frame) y luego congelado."""
	c = comp.op('cache_out')
	if c is not None and not c.par.active.eval():
		c.par.active = True
	cur = comp.fetch('rg_live', None, search=False)
	comp.store('rg_live', max(cur or 0, absTime.frame + frames))


def watch_key(comp):
	"""Lo que no avisa al Parameter Execute: el contenido del Text DAT y el lienzo del proyecto."""
	d = pv(comp, 'Textdat', None)
	return (d.text if d is not None and hasattr(d, 'text') else None, canvas(comp))


def tick(comp):
	if comp.fetch('rg_key', None, search=False) != watch_key(comp) or comp.path not in DATA:
		compose(comp)
	an = comp.op('anim')
	if an is not None:
		an.module.tick(comp)                       # Beat y fase de la animación (solo con Animate On)
	live = comp.fetch('rg_live', None, search=False)
	c = comp.op('cache_out')
	if moving(comp):
		if c is not None and not c.par.active.eval():
			c.par.active = True
	elif live is not None and absTime.frame >= live and c is not None:
		if c.par.active.eval():
			c.cook(force=True)                      # guarda la última imagen aunque nadie mire la salida
			c.par.active = False
		comp.unstore('rg_live')


def init(comp):
	CAP.clear()
	compose(comp)
	an = comp.op('anim')
	if an is not None:
		an.module.init(comp)
'''
ut0 = make(textDAT, 'util', 0, 600)
ut0.par.language = 'python'
ut0.text = UTIL
am = make(textDAT, 'anim', 175, 600)
am.par.language = 'python'
am.text = ANIM
lcd = make(textDAT, 'libclock', 350, 600)
lcd.par.language = 'python'
lcd.text = LIBCLOCK
ut = comp.op('util')
if ut is None:
	print('build2: ERROR, falta util (ejecuta build1 primero)')
	raise SystemExit
U = "op('util').module."

# ---------------------------------------------------------------------------
# 3. Estado: canales nuevos (modo, fase, nº de unidades)
# ---------------------------------------------------------------------------
stc = comp.op('state')
have = [getattr(stc.par, 'const%dname' % j).eval() for j in range(stc.seq.const.numBlocks)]
for ch in ('amode', 'aphase', 'nlet', 'nword', 'nline', 'nsent'):
	if ch not in have:
		stc.seq.const.numBlocks = stc.seq.const.numBlocks + 1
		setpar(stc, 'const%dname' % (stc.seq.const.numBlocks - 1), ch)

# ---------------------------------------------------------------------------
# 4. Vertex shader con animación (sustituye al de build1; mismos uniforms + uAnim, uAnim2, uAnim3)
# ---------------------------------------------------------------------------
VERT = '''// glyph_mat: un rectángulo 1 × 1 por glifo = su celda del atlas bitmap, colocada en px, con la vista (centro + zoom)
// y la animación In / Out por unidad (letra, palabra, línea o frase).
// Custom attrib 0 = (x, y de la pluma en px del lienzo, giro, escala), 1 = (celda x0, y0 en el atlas, pluma dentro de la celda, variante),
// 2 = color RGBA (recto), 3 = (palabra, línea, frase, índice de letra).
uniform vec4 uRes;       // xy = lienzo (px)
uniform vec4 uAtlas0;    // x = celda (px), y = línea base en la celda, zw = tamaño del atlas bitmap
uniform vec4 uFont;      // x = tamaño de letra del atlas bitmap, y = letra del SDF (px del atlas SDF), z = celda SDF, w = alcance SDF
uniform vec4 uSdf;       // xy = tamaño del atlas SDF, z = pluma en la celda SDF (x), w = línea base en la celda SDF
uniform vec4 uView;      // xy = centro de la vista (px del lienzo), z = zoom, w = mezcla SDF (0 = bitmap, 1 = SDF)
uniform vec4 uAnim;      // x = modo (0 entero, 1 entra, 2 sale, 3 oculto), y = fase (s), z = duración de cada pieza (s), w = reparto (s)
uniform vec4 uAnim2;     // x = efecto de entrada, y = efecto de salida, z = distancia (px), w = nº de unidades
uniform vec4 uAnim3;     // x = unidad (0 letra, 1 palabra, 2 línea, 3 frase), y = orden, z = semilla

out Vertex {
	vec2 uv;
	vec2 sp;
	flat vec2 so;
	float sk;
	vec4 col;
} oVert;

float hash1(float n)
{
	return fract(sin(n * 12.9898 + uAnim3.z * 78.233) * 43758.5453);
}

void main()
{
	vec3 p = TDPos();
	vec2 q = p.xy + 0.5;
	vec4 a0 = TDInstanceCustomAttrib0();
	vec4 a1 = TDInstanceCustomAttrib1();
	vec4 a2 = TDInstanceCustomAttrib2();
	vec4 a3 = TDInstanceCustomAttrib3();
	float Z = uView.z;

	// progreso de este glifo: su unidad, su posición en el orden y la fase global
	float vis = 1.0;
	float fx = 0.0;
	if (uAnim.x > 0.5) {
		if (uAnim.x > 2.5) {
			vis = 0.0;
		} else {
			float u = uAnim3.x < 0.5 ? a3.w : (uAnim3.x < 1.5 ? a3.x : (uAnim3.x < 2.5 ? a3.y : a3.z));
			float pos = u / max(uAnim2.w - 1.0, 1.0);
			if (uAnim3.y > 2.5) pos = hash1(u);
			else if (uAnim3.y > 1.5) pos = abs(pos * 2.0 - 1.0);
			else if (uAnim3.y > 0.5) pos = 1.0 - pos;
			float pr = clamp((uAnim.y - pos * uAnim.w) / max(uAnim.z, 0.0001), 0.0, 1.0);
			if (uAnim.x < 1.5) {
				vis = 1.0 - pow(1.0 - pr, 3.0);
				fx = uAnim2.x;
			} else {
				vis = 1.0 - pr * pr;
				fx = uAnim2.y;
			}
		}
	}
	float am = 1.0 - vis;                                         // cuánto falta para estar entero
	vec2 off = vec2(0.0);
	float sc = 1.0;
	float alpha = 1.0;
	if (uAnim.x > 0.5) {
		if (fx < 0.5) alpha = vis;                                // Fade
		else if (fx < 1.5) { off.y = -am * uAnim2.z; alpha = vis; }   // Rise
		else if (fx < 2.5) { off.y = am * uAnim2.z; alpha = vis; }    // Drop
		else if (fx < 3.5) { off.x = -am * uAnim2.z; alpha = vis; }   // Slide Left
		else if (fx < 4.5) { off.x = am * uAnim2.z; alpha = vis; }    // Slide Right
		else if (fx < 5.5) { sc = vis; alpha = step(0.002, vis); }    // Scale
		else alpha = step(0.002, vis);                                // Cut
	}

	vec2 locA = q * uAtlas0.x - vec2(a1.z, uAtlas0.y);          // px del atlas respecto a la pluma
	vec2 cc = vec2(0.5 * uAtlas0.x - a1.z, 0.5 * uAtlas0.x - uAtlas0.y);   // centro de la celda
	vec2 loc = (cc + (locA - cc) * sc) * a0.w * Z;
	float c = cos(a0.z);
	float s = sin(a0.z);
	vec2 pen = (a0.xy + off - uView.xy) * Z + uRes.xy * 0.5;
	vec2 pos2 = pen + vec2(c * loc.x - s * loc.y, s * loc.x + c * loc.y);
	oVert.uv = (a1.xy + q * uAtlas0.x) / uAtlas0.zw;
	vec2 e = locA / uFont.x;                                    // em respecto a la pluma
	vec2 o = floor(a1.xy / uAtlas0.x + 0.5) * uFont.z;          // celda del mismo carácter en el atlas SDF
	oVert.so = o;
	oVert.sp = o + vec2(uSdf.z, uSdf.w) + e * uFont.y;
	oVert.sk = uFont.x * a0.w * Z * max(sc, 0.0001) / uFont.y;  // px de pantalla por px del atlas SDF
	oVert.col = vec4(a2.rgb, a2.a * alpha);
	gl_Position = vec4(pos2 / uRes.xy * 2.0 - 1.0, 0.0, 1.0);
}
'''
vd = comp.op('glyph_vertex')
vd.text = VERT
mat = comp.op('glyph_mat')
mat.seq.vec.numBlocks = max(mat.seq.vec.numBlocks, 8)
KIND = "['letter', 'word', 'line', 'sentence'].index((parent().par.Outunit if op('state')['amode'] == 2 else parent().par.Inunit).eval())"
setpar(mat, 'vec5name', 'uAnim')
setexpr(mat, 'vec5valuex', "op('state')['amode']")
setexpr(mat, 'vec5valuey', "op('state')['aphase']")
setexpr(mat, 'vec5valuez', 'parent().par.Animduration')
setexpr(mat, 'vec5valuew', 'parent().par.Animspread')
setpar(mat, 'vec6name', 'uAnim2')
setexpr(mat, 'vec6valuex', "%r.index(parent().par.Ineffect.eval())" % (FX_N,))
setexpr(mat, 'vec6valuey', "%r.index(parent().par.Outeffect.eval())" % (FX_N,))
setexpr(mat, 'vec6valuez', 'parent().par.Animdist * parent().par.Size * ' + U + 'canvas(parent())[1]')
setexpr(mat, 'vec6valuew', "[op('state')[n_].eval() for n_ in ('nlet', 'nword', 'nline', 'nsent')][" + KIND + "]")
setpar(mat, 'vec7name', 'uAnim3')
setexpr(mat, 'vec7valuex', KIND)
setexpr(mat, 'vec7valuey', "['forward', 'reverse', 'center', 'random'].index(parent().par.Animorder.eval())")
setexpr(mat, 'vec7valuez', 'parent().par.Animseed')

# ---------------------------------------------------------------------------
# 5. Parameter Execute: pulsos y pares de Animate / Trigger van al módulo anim; el resto rehace la maqueta
# ---------------------------------------------------------------------------
pe = comp.op('param_exec')
pe.text = '''SKIP = ('Status', 'Version', 'Module', 'Docs', 'Animstate')
VIEW = ('Viewzoom', 'Viewx', 'Viewy')
ANIM = ('Animate', 'Inunit', 'Ineffect', 'Outunit', 'Outeffect', 'Animduration', 'Animspread', 'Animorder',
		'Animseed', 'Animdist', 'Playin', 'Playout', 'Toggle', 'Beattrig', 'Beatevery', 'Beataction')

def route(par):
	if par.name in SKIP or par.readOnly:
		return
	if par.name in ANIM:
		op('anim').module.on_param(parent(), par)
		return
	if par.name in VIEW:                       # solo la vista: los uniforms, sin rehacer la maqueta
		op('util').module.wake(parent())
		return
	op('util').module.compose(parent())

def onValueChange(par, prev):
	route(par)
	return

def onPulse(par):
	route(par)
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

try:
	comp.clearScriptErrors(recurse=True)
except Exception:
	pass
pe.cook(force=True)
comp.op('util').module.init(comp)
print('build2: OK', VERSION)
