# garlandGEN — build5: audio común (audiomod) y Modulate (fase 5). Ejecutar DENTRO del COMP tras build4. Idempotente.
#
#   in2 (audio) → am_* (audiomod): página Audio (4 bandas, golpes) y Modulate de 6 slots sobre Size, Glow, Speed…
#   Un golpe de audio llama a util.on_hit_extra → anim.fire (la acción de la página Hits).

comp = me.parent()
VERSION = '0.5.0'

AUDIOMOD = r'''__AUDIOMOD__'''

def setpar(o, name, val):
	p = getattr(o.par, name, None)
	if p is None:
		print('build5: AVISO, {} no tiene par {}'.format(o.path, name))
		return None
	try:
		p.val = val
	except Exception as e:
		print('build5: AVISO, {}.{} = {!r}: {}'.format(o.path, name, val, e))
	return p

def setexpr(o, name, expr):
	p = getattr(o.par, name, None)
	if p is None:
		print('build5: AVISO, {} no tiene par {}'.format(o.path, name))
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

def num(pg, kind, name, label, default, lo, hi, clamp=(False, False)):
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

def pulse(pg, name, label):
	p, new = _get(name, lambda: pg.appendPulse(name, label=label))
	p.label = label
	return p

def code(name, txt, x, y, lang='python'):
	d = make(textDAT, name, x, y)
	d.par.language = lang
	d.text = txt
	return d

# ---------------------------------------------------------------------------------------------------------------
# 1. Parámetros
# ---------------------------------------------------------------------------------------------------------------

UTIL = '''# util de garlandGEN: lo que pide audiomod (golpe → la acción de Hits; tempo para Beat Pulse / Random)
def val(comp, name):
	return comp.op('audiomod').module.val(comp, name)


def bps(comp):
	try:
		return float(op('/local/time').par.tempo.eval()) / 60.0
	except Exception:
		return 2.0


def on_hit_extra(comp):
	comp.op('anim').module.audio_hit(comp)
'''

if comp.op('anim') is None or comp.op('bulb_mat') is None:
	raise Exception('build5: ejecuta antes build3')
code('util', UTIL, 175, 650)
amd = code('audiomod', AUDIOMOD, 1050, 650)

TGT = [(n.lower(), lab, n) for n, lab in (
	('Size', 'Lights · Size'), ('Glowamount', 'Glow · Amount'), ('Glowsize', 'Glow · Size'), ('Brightness', 'Color · Brightness'),
	('Speed', 'Animate · Speed'), ('Minlevel', 'Animate · Min Level'), ('Spread', 'Animate · Spread'),
	('Ontime', 'Animate · On Time'), ('Softness', 'Animate · Softness'), ('Flicker', 'Animate · Flicker'),
	('Corewhite', 'Glow · Core White'), ('Glass', 'Glow · Glass Highlight'), ('Sizevar', 'Lights · Size Variation'),
	('Saturation', 'Color · Saturation'), ('Cablewidth', 'Cable · Width'), ('Cableopacity', 'Cable · Opacity'))]
amd.module.install(comp, {
	'input': 'in2', 'targets': TGT, 'auto_targets': False,
	'defaults': ['size', 'glowamount', 'brightness', 'speed', 'minlevel', 'spread'], 'pos': (1000, 900)})
try:
	order = ['Trace', 'Circuit', 'Lights', 'Color', 'Glow', 'Cable', 'Animate', 'Hits', 'Audio', 'Modulate', 'Preview', 'About']
	comp.sortCustomPages(*[n for n in order if n in [x.name for x in comp.customPages]])
except Exception as e:
	print('build5: AVISO, no pude ordenar páginas:', e)
comp.par.Version.readOnly = False
comp.par.Version.val = VERSION
comp.par.Version.readOnly = True
print('build5: hecho')
