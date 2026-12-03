# textbankCTRL — build1: banco de textos para liquidtypeGEN (fase 1)
# Ejecutar DENTRO del COMP (Text DAT build1 → Run Script). Idempotente; conserva el panel y los textos.
#
#   bank (módulo Python): lista de textos, Load / Next / Prev / Random ponderado / Auto
#   parexec_bank (Parameter Execute, OP = ..): pulsos, menú Preset y edición de los bloques
#   exec_auto (Execute, Frame Start): Auto cada N beats + refresco del menú
#   const_state → out1 (Out CHOP): index (texto cargado, desde 0) · count (nº de bloques)
#
# Los textos son una secuencia de parámetros (página Texts): cada bloque = Name, Weight, Text, Load.
# Cargar un texto = escribirlo en Target.par.Text (frases separadas por |). Auto usa el reloj de
# beats de liquidtypeGEN (storage 'lg_beats'), así los cambios caen en el mismo pulso que la rejilla.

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

def snapshot(pages):
	saved = {}
	for pg in comp.customPages:
		if pg.name in pages:
			for p in pg.pars:
				if p.readOnly or p.style in ('Pulse', 'Momentary', 'Sequence') or p.sequence is not None:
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

# ---------------------------------------------------------------------------
# 1. Parámetros
# ---------------------------------------------------------------------------
PAGES = ('Bank', 'Texts', 'About')
saved = snapshot(PAGES)
saved.pop('Preset', None)       # sus opciones dependen de los bloques: se recoloca al final
texts = []
seq = getattr(comp.seq, 'Texts', None) if hasattr(comp, 'seq') else None
if seq is not None:
	for b in seq.blocks:
		texts.append((b.par.Name.eval(), b.par.Weight.eval(), b.par.Text.eval()))
if not texts:
	texts = [('llumetes', 1.0, 'Smile|Dance|llumetes|repeat'),
			 ('intro', 1.0, 'Welcome|tonight'),
			 ('peak', 3.0, 'Louder|Jump|Hands up')]
for pg in list(comp.customPages):
	if pg.name in PAGES:
		pg.destroy()

pg = comp.appendCustomPage('Bank')
# Target: cualquier módulo con par Text (liquidtypeGEN, blobtrackFX…); hermano por nombre pelado
p = pg.appendCOMP('Target', label='Target')[0]; p.default = p.val = 'liquidtypeGEN'
p = pg.appendMenu('Preset', label='Preset')[0]; p.startSection = True
p.menuNames, p.menuLabels = ['none'], ['none']
p = pg.appendToggle('Loadonselect', label='Load on Select')[0]; p.default = p.val = True
pg.appendPulse('Load', label='Load')
p = pg.appendPulse('Prev', label='Prev')[0]; p.startSection = True
pg.appendPulse('Next', label='Next')
pg.appendPulse('Random', label='Random (weighted)')
p = pg.appendToggle('Auto', label='Auto')[0]; p.default = p.val = False; p.startSection = True
p = pg.appendMenu('Automode', label='Auto Mode')[0]
p.menuNames, p.menuLabels = ['next', 'random'], ['Next', 'Random (weighted)']
p.default = p.val = 'random'
p = pg.appendInt('Everybeats', label='Every N Beats')[0]
p.min, p.clampMin, p.normMin, p.normMax, p.clampMax = 1, True, 1, 32, False
p.default = p.val = 8
p = pg.appendStr('Current', label='Loaded')[0]; p.startSection = True; p.readOnly = True

pg = comp.appendCustomPage('Texts')
pg.appendSequence('Texts', label='Texts')
pg.appendStr('Name', label='Name')
p = pg.appendFloat('Weight', label='Weight (Random)')[0]
p.min, p.clampMin, p.normMin, p.normMax, p.clampMax = 0, True, 0, 5, False
p.default = 1
pg.appendStr('Text', label='Text ( frase|frase )')
pg.appendPulse('Play', label='Load')
comp.seq.Texts.blockSize = 4
comp.seq.Texts.numBlocks = len(texts)
for k, (n, w, t) in enumerate(texts):
	getattr(comp.par, 'Texts%dname' % k).val = n
	getattr(comp.par, 'Texts%dweight' % k).val = w
	getattr(comp.par, 'Texts%dtext' % k).val = t

pg = comp.appendCustomPage('About')
p = pg.appendStr('Version', label='Version')[0]; p.default = p.val = '1.0.1'; p.readOnly = True
p = pg.appendStr('Module', label='Module')[0]
p.default = p.val = 'textbankCTRL · Módulo 19 · CTRL'; p.readOnly = True

restore(saved)
print('build1: parámetros OK (%d textos)' % len(texts))

# ---------------------------------------------------------------------------
# 2. Lógica
# ---------------------------------------------------------------------------
BANK = '''# bank: banco de textos para liquidtypeGEN. Cada bloque de la secuencia Texts (página Texts) es un texto:
#   Name   = nombre que sale en el menú Preset
#   Weight = prioridad en Random (0 = nunca sale en Random, 1 = normal, 3 = el triple de probable)
#   Text   = frases separadas por | (máx. 8, igual que el par Text de liquidtypeGEN)
#   Load   = carga ese bloque
# Cargar = escribir el texto en Target.par.Text. Estado en comp.storage:
#   tb_index (texto cargado) · tb_turn (último turno de Auto) · tb_quiet (evita recargar al mover el menú)
# El índice de un texto es el de su bloque: Next/Prev/Preset recorren los bloques en orden y
# los bloques con Text vacío se saltan. const_state lleva index/count hacia out1.
import random

MAX_PHR = 8


def entries(comp):
	"""Un (name, weight, text) por bloque de Texts; text vacío = bloque que no se carga."""
	out = []
	for k, b in enumerate(comp.seq.Texts.blocks):
		name = b.par.Name.eval().strip()
		text = b.par.Text.eval().strip()
		out.append((name or 'text %d' % (k + 1), max(b.par.Weight.eval(), 0.0), text))
	return out


def set_state(comp, name, val):
	c = comp.op('const_state')
	if c is None:
		return
	for k in range(c.seq.const.numBlocks):
		if getattr(c.par, 'const%dname' % k).eval() == name:
			p = getattr(c.par, 'const%dvalue' % k)
			if p.eval() != val:
				p.val = val
			return


def refresh_menu(comp):
	"""Rellena el menú Preset con los nombres de los bloques (desde parexec_bank y exec_auto)."""
	items = entries(comp)
	set_state(comp, 'count', len(items))
	p = comp.par.Preset
	names = ['%d' % k for k in range(len(items))] or ['none']
	labels = [it[0] for it in items] or ['(sin textos)']
	if list(p.menuNames) == names and list(p.menuLabels) == labels:
		return
	keep = p.menuIndex or 0
	comp.store('tb_quiet', True)
	p.menuNames, p.menuLabels = names, labels
	p.menuIndex = min(keep, len(names) - 1)
	if 'tb_quiet' in comp.storage:
		comp.unstore('tb_quiet')


def current(comp):
	return int(comp.fetch('tb_index', comp.par.Preset.menuIndex or 0, search=False))


def load(comp, i):
	"""Carga el texto i en el Target y deja el menú Preset apuntando a él."""
	items = entries(comp)
	tgt = comp.par.Target.eval()
	if not items or tgt is None:
		print('textbankCTRL: sin textos o sin Target')
		return
	if getattr(tgt.par, 'Text', None) is None:
		print('textbankCTRL: %s no tiene par Text (¿es un liquidtypeGEN o un blobtrackFX?)' % tgt.path)
		return
	i %= len(items)
	name, _, text = items[i]
	if not text:
		print('textbankCTRL: %r está vacío' % name)
		return
	if len([s for s in text.split('|') if s.strip()]) > MAX_PHR:
		print('textbankCTRL: %r tiene más de %d frases; liquidtypeGEN usa las %d primeras' % (name, MAX_PHR, MAX_PHR))
	if getattr(tgt.par, 'Textdat', None) is not None and tgt.par.Textdat.eval() is not None:
		print('textbankCTRL: %s tiene Text DAT puesto, que manda sobre Text' % tgt.name)
	tgt.par.Text = text
	comp.store('tb_index', i)
	comp.par.Current = name
	set_state(comp, 'index', i)
	if comp.par.Preset.menuIndex != i:
		comp.store('tb_quiet', True)
		comp.par.Preset.menuIndex = i


def step(comp, d):
	"""Siguiente (d=1) o anterior (d=-1) bloque con texto, dando la vuelta."""
	items = entries(comp)
	n = len(items)
	for k in range(1, n + 1):
		i = (current(comp) + d * k) % n
		if items[i][2]:
			load(comp, i)
			return


def pick_random(comp):
	"""Aleatorio ponderado por weight, sin repetir el actual si hay alternativa."""
	items = entries(comp)
	if not items:
		return
	cur = current(comp)
	w = [it[1] if it[2] and k != cur else 0.0 for k, it in enumerate(items)]
	if sum(w) <= 0:
		w = [it[1] if it[2] else 0.0 for it in items]
	if sum(w) <= 0:
		return
	load(comp, random.choices(range(len(items)), weights=w)[0])


def auto_step(comp):
	"""Desde exec_auto cada frame: cambia de texto cada Everybeats beats del reloj de liquidtypeGEN."""
	p = comp.par
	tgt = p.Target.eval()
	if not p.Auto.eval() or tgt is None:
		return
	beats = tgt.fetch('lg_beats', None, search=False)
	if beats is None:
		return
	turn = int(beats // max(int(p.Everybeats.eval()), 1))
	last = comp.fetch('tb_turn', None, search=False)
	if last == turn:
		return
	comp.store('tb_turn', turn)
	if last is None:                       # recién activado: espera al siguiente turno
		return
	if p.Automode.eval() == 'random':
		pick_random(comp)
	else:
		step(comp, 1)
'''

PAREXEC = '''def onValueChange(par, prev):
	comp = par.owner
	bank = op('bank').module
	if par.sequence is not None or par.name == 'Texts':   # bloques añadidos, quitados o editados
		bank.refresh_menu(comp)
	elif par.name == 'Preset':
		if comp.fetch('tb_quiet', False, search=False):
			comp.unstore('tb_quiet')
		elif comp.par.Loadonselect.eval():
			bank.load(comp, par.menuIndex)
	elif par.name in ('Auto', 'Everybeats'):
		comp.unstore('tb_turn')
	return

def onPulse(par):
	comp = par.owner
	bank = op('bank').module
	if par.sequenceBlock is not None:                     # Load de un bloque de Texts
		bank.load(comp, par.sequenceBlock.index)
	elif par.name == 'Load':
		bank.load(comp, comp.par.Preset.menuIndex or 0)
	elif par.name == 'Next':
		bank.step(comp, 1)
	elif par.name == 'Prev':
		bank.step(comp, -1)
	elif par.name == 'Random':
		bank.pick_random(comp)
	return

def onValuesChanged(changes):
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

EXEC = '''def onStart():
	return

def onCreate():
	return

def onExit():
	return

def onFrameStart(frame):
	bank = op('bank').module
	bank.refresh_menu(parent())   # red de seguridad: bloques recién añadidos no siempre avisan a parexec_bank
	bank.auto_step(parent())
	return

def onFrameEnd(frame):
	return

def onPlayStateChange(state):
	return

def onDeviceChange():
	return

def onProjectPreSave():
	return

def onProjectPostSave():
	return
'''

b = make(textDAT, 'bank', 175, 0)
setpar(b, 'language', 'python')
b.text = BANK

pe = make(parameterexecuteDAT, 'parexec_bank', 350, 0)
setpar(pe, 'language', 'python')
setpar(pe, 'op', '..')
setpar(pe, 'pars', '*')
setpar(pe, 'custom', True)
setpar(pe, 'builtin', False)
setpar(pe, 'valuechange', True)
setpar(pe, 'onpulse', True)
pe.text = PAREXEC

ex = make(executeDAT, 'exec_auto', 525, 0)
setpar(ex, 'language', 'python')
setpar(ex, 'framestart', True)
ex.text = EXEC

# ---------------------------------------------------------------------------
# 3. Salida (CTRL): Out CHOP con canales nombrados
# ---------------------------------------------------------------------------
cs = make(constantCHOP, 'const_state', 175, -175)
cs.seq.const.numBlocks = 2
setpar(cs, 'const0name', 'index')
setpar(cs, 'const1name', 'count')
o = make(outCHOP, 'out1', 350, -175)
o.inputConnectors[0].connect(cs)

for name in ('table_texts', 'datexec_texts'):     # restos de la versión con tabla
	if comp.op(name) is not None:
		comp.op(name).destroy()

b.module.refresh_menu(comp)
cur = min(b.module.current(comp), len(comp.par.Preset.menuNames) - 1)
if comp.par.Preset.menuIndex != cur:
	comp.store('tb_quiet', True)
	comp.par.Preset.menuIndex = cur
b.module.set_state(comp, 'index', cur)
comp.par.opviewer = './out1'

# ---------------------------------------------------------------------------
# 4. Listo para exportar
# ---------------------------------------------------------------------------
changed = []
for pg in comp.customPages:
	for p in pg.pars:
		if p.style in ('Pulse', 'Momentary', 'Sequence') or p.readOnly or p.mode != ParMode.CONSTANT:
			continue
		if p.default != p.val:
			p.default = p.val
			changed.append(p.name)
print('build1: defaults actualizados:', changed if changed else 'ninguno')
comp.showCustomOnly = True
print('build1: hecho')
