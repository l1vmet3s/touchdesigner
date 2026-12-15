# anim de readGEN (build2): máquina de estados de la animación In / Out y sus disparadores (Beat del reloj común, botones).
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
