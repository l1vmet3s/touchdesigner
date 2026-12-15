# textbankCTRL -- build3 (1.1.0): destinos (página Outputs) y cambio con el golpe de audio
# Ejecutar DENTRO del COMP (Text DAT build3 -> Run Script), despues de build1 y build2. Idempotente. Se monta con assemble.py.
#
#   Outputs: lista de destinos (Dest, Field, Send, Join, Phrase, On). Cada uno escribe una parte del texto cargado en un campo de un
#            modulo: Send = Whole text / Highlights / Phrase N / Random phrase / Block name. Dest vacio = el Target de la pagina Bank.
#            La primera vez nacen dos: Text (Whole) y Terms (Highlights, solo si el Target tiene Terms).
#   Bank / Jump: Source (Beat / Audio Hit / Both) + Every N Hits para el cambio de texto y el salto de destacado
#   Audio: audio comun de la libreria (audiomod, solo golpes; Source Input o audioCTRL sin cable)

comp = me.parent()

BANK = '@@bank_module.py@@'
PAREXEC = '@@parexec_bank.py@@'
EXEC = '@@exec_auto.py@@'
AUDIOMOD = '@@../_shared/audiomod_module.py@@'
UTIL = '''def on_hit_extra(comp):
	"""Desde audiomod.on_hit (ya ha contado el golpe): cambio de texto y salto de destacado por golpes."""
	comp.op('bank').module.on_hit(comp)
'''
VERSION = '1.1.0'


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

def page(name):
	for pg in comp.customPages:
		if pg.name == name:
			return pg
	return comp.appendCustomPage(name)

def menu(pg, name, label, names, labels, default):
	p = getattr(comp.par, name, None)
	if p is None:
		p = pg.appendMenu(name, label=label)[0]
	p.menuNames, p.menuLabels = names, labels
	p.default = p.val = default
	return p

def intpar(pg, name, label, default, lo, hi, enable=None):
	p = getattr(comp.par, name, None)
	if p is None:
		p = pg.appendInt(name, label=label)[0]
		p.min, p.clampMin, p.normMin, p.normMax, p.clampMax = lo, True, lo, hi, False
		p.default = p.val = default
	if enable:
		p.enableExpr = enable
	return p

def place(pg, after, names):
	order = [q.name for q in pg.pars if q.name not in names]
	k = order.index(after) + 1 if after in order else len(order)
	pg.sort(*(order[:k] + list(names) + order[k:]))

if comp.op('bank') is None or comp.op('terms') is None or getattr(comp.par, 'Jumpmode', None) is None:
	raise Exception('build3: ejecuta build1 y build2 antes')

# ---------------------------------------------------------------------------
# 1. Logica y audio comun
# ---------------------------------------------------------------------------
comp.op('bank').text = BANK
comp.op('parexec_bank').text = PAREXEC
comp.op('exec_auto').text = EXEC
ut = make(textDAT, 'util', 175, 0); ut.par.language = 'python'; ut.text = UTIL
amd = make(textDAT, 'audiomod', 350, 0); amd.par.language = 'python'; amd.text = AUDIOMOD
amd.viewer = False
amod = amd.module

# ---------------------------------------------------------------------------
# 2. Parametros
# ---------------------------------------------------------------------------
SRC_N, SRC_L = ['beat', 'hit', 'both'], ['Beat', 'Audio Hit', 'Beat + Audio Hit']
pg = page('Bank')
menu(pg, 'Autosource', 'Change On', SRC_N, SRC_L, 'beat').enableExpr = 'me.par.Auto.eval()'
intpar(pg, 'Autohits', 'Every N Hits', 1, 1, 32, "me.par.Auto.eval() and me.par.Autosource.eval() != 'beat'")
comp.par.Everybeats.enableExpr = "me.par.Auto.eval() and me.par.Autosource.eval() != 'hit'"
place(pg, 'Automode', ['Autosource', 'Everybeats', 'Autohits'])
pg = page('Jump')
menu(pg, 'Jumpsource', 'Jump On', SRC_N, SRC_L, 'beat').enableExpr = 'me.par.Jumpauto.eval()'
intpar(pg, 'Jumphits', 'Every N Hits', 1, 1, 32, "me.par.Jumpauto.eval() and me.par.Jumpsource.eval() != 'beat'")
comp.par.Jumpevery.enableExpr = "me.par.Jumpauto.eval() and me.par.Jumpsource.eval() != 'hit'"
place(pg, 'Jumpauto', ['Jumpsource', 'Jumpevery', 'Jumphits'])

if getattr(comp.par, 'Outs0dest', None) is None:
	pg = page('Outputs')
	pg.appendSequence('Outs', label='Outputs')
	pg.appendCOMP('Dest', label='Module (empty = Target)')
	pg.appendStrMenu('Field', label='Field')
	pg.appendMenu('Send', label='Send')
	pg.appendMenu('Join', label='Join')
	p = pg.appendInt('Phrase', label='Phrase N')[0]
	p.min, p.clampMin, p.normMin, p.normMax, p.clampMax = 1, True, 1, 8, False
	p.default = 1
	pg.appendToggle('On', label='On')
	comp.seq.Outs.blockSize = 6
	comp.seq.Outs.numBlocks = 2
	pg.appendStr('Outinfo', label='Outputs Status')
	comp.par.Outinfo.readOnly = True
SEND_N = ['whole', 'terms', 'phrase', 'random', 'name']
SEND_L = ['Whole text', 'Highlights', 'Phrase N', 'Random phrase', 'Block name']
JOIN_N = ['bar', 'sbar', 'line', 'space']
JOIN_L = ['Phrase|Phrase', 'Word | Word', 'New line', 'Space']
for b in comp.seq.Outs.blocks:
	b.par.Send.menuNames, b.par.Send.menuLabels = SEND_N, SEND_L
	b.par.Join.menuNames, b.par.Join.menuLabels = JOIN_N, JOIN_L
	if b.par.Phrase.eval() < 1:
		b.par.Phrase = 1
	b.par.Phrase.enableExpr = "me.par.%s.eval() == 'phrase'" % b.par.Send.name
first = comp.fetch('tb_outs_init', False, search=False)
if not first:
	tgt = comp.par.Target.eval()
	b0, b1 = comp.seq.Outs.blocks[0], comp.seq.Outs.blocks[1]
	b0.par.Field, b0.par.Send, b0.par.Join, b0.par.On = 'Text', 'whole', 'bar', True
	b1.par.Field, b1.par.Send, b1.par.Join = 'Terms', 'terms', 'sbar'
	b1.par.On = tgt is not None and getattr(tgt.par, 'Terms', None) is not None
	comp.store('tb_outs_init', True)

pa = amod._page(comp, 'Audio')
amod.install(comp, {'modulate': False, 'input': 'in1', 'targets': [], 'pos': (0, -300)})
try:
	comp.sortCustomPages('Bank', 'Texts', 'Outputs', 'Highlight', 'Jump', 'Audio', 'About')
except Exception as e:
	print('build3: AVISO, no se pudo ordenar las paginas:', e)
try:
	pg = page('Outputs')
	pg.sort('Outs', 'Outinfo')
except Exception as e:
	print('build3: AVISO, orden de Outputs:', e)
if getattr(comp.par, 'Version', None) is not None:
	comp.par.Version.readOnly = False
	comp.par.Version.default = comp.par.Version.val = VERSION
	comp.par.Version.readOnly = True
comp.unstore('tb_nouts') if 'tb_nouts' in comp.storage else None
comp.op('bank').module.refresh_outs(comp)

# ---------------------------------------------------------------------------
# 3. Listo para exportar
# ---------------------------------------------------------------------------
changed = []
for pg in comp.customPages:
	for p in pg.pars:
		if p.style in ('Pulse', 'Momentary', 'Sequence') or p.readOnly or p.mode != ParMode.CONSTANT or p.isOP:
			continue
		if p.default != p.val:
			p.default = p.val
			changed.append(p.name)
print('build3: defaults actualizados:', changed if changed else 'ninguno')
comp.clearScriptErrors(recurse=True)
comp.showCustomOnly = True
print('build3: hecho')
