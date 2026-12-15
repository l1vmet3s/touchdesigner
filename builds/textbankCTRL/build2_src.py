# textbankCTRL -- build2 (1.1.0): Terms por bloque y saltos entre destacados de readGEN
# Ejecutar DENTRO del COMP (Text DAT build2 -> Run Script), despues de build1. Idempotente; conserva el panel y los textos.
# Se monta con assemble.py (build2_src.py + los modulos) -> build2.py. No editar build2.py a mano.
#
#   Texts: cada bloque gana Terms ( palabra | palabra ): los destacados de ese texto para readGEN
#   Highlight: Terms Mode (Manual = no toca; Most Used, Least Used, Longest, Names, Random) para los bloques sin Terms propios
#   Jump: Term Next / Prev (Camera = pulsos Camnext / Camprev de readGEN en Cammode Tour; Highlight = reescribe Terms con una
#         ventana de Window destacados) y Auto Jump cada N beats del reloj del Target
#   terms (modulo comun builds/_shared/termsmod_module.py), bank / parexec_bank / exec_auto al dia; out1 suma term y terms

comp = me.parent()

BANK = '@@bank_module.py@@'
PAREXEC = '@@parexec_bank.py@@'
EXEC = '@@exec_auto.py@@'
TERMS = '@@../_shared/termsmod_module.py@@'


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

if comp.op('bank') is None:
	raise Exception('build2: ejecuta build1 antes')

# ---------------------------------------------------------------------------
# 1. Parametros
# ---------------------------------------------------------------------------
texts = []
for b in comp.seq.Texts.blocks:
	texts.append((b.par.Name.eval(), b.par.Weight.eval(), b.par.Text.eval(), b.par.Terms.eval() if hasattr(b.par, 'Terms') else ''))
saved = snapshot(('Highlight', 'Jump'))
for pg in list(comp.customPages):
	if pg.name in ('Texts', 'Highlight', 'Jump'):
		pg.destroy()

pg = comp.appendCustomPage('Texts')
pg.appendSequence('Texts', label='Texts')
pg.appendStr('Name', label='Name')
p = pg.appendFloat('Weight', label='Weight (Random)')[0]
p.min, p.clampMin, p.normMin, p.normMax, p.clampMax = 0, True, 0, 5, False
p.default = 1
pg.appendStr('Text', label='Text ( frase|frase )')
pg.appendStr('Terms', label='Highlights ( word | word )')
pg.appendPulse('Play', label='Load')
comp.seq.Texts.blockSize = 5
comp.seq.Texts.numBlocks = len(texts)
for k, (n, w, t, tm) in enumerate(texts):
	getattr(comp.par, 'Texts%dname' % k).val = n
	getattr(comp.par, 'Texts%dweight' % k).val = w
	getattr(comp.par, 'Texts%dtext' % k).val = t
	getattr(comp.par, 'Texts%dterms' % k).val = tm

NOT_MANUAL = "me.par.Termsmode.eval() != 'manual'"
pg = comp.appendCustomPage('Highlight')
p = pg.appendMenu('Termsmode', label='Terms Mode')[0]
p.menuNames = ['manual', 'most', 'least', 'longest', 'names', 'random']
p.menuLabels = ['Manual (only the Highlights of each text)', 'Most Used', 'Least Used', 'Longest', 'Names (capitalized)', 'Random']
p.default = p.val = 'manual'
p = pg.appendInt('Termscount', label='Count')[0]
p.min, p.clampMin, p.normMin, p.normMax, p.clampMax = 1, True, 1, 24, False
p.default = p.val = 6; p.enableExpr = NOT_MANUAL
p = pg.appendInt('Termsminlen', label='Min Length')[0]
p.min, p.clampMin, p.normMin, p.normMax, p.clampMax = 2, True, 2, 10, False
p.default = p.val = 4; p.enableExpr = NOT_MANUAL
p = pg.appendMenu('Termsstop', label='Skip Common Words')[0]
p.menuNames, p.menuLabels = ['auto', 'ca', 'es', 'en', 'none'], ['Auto (detect language)', 'Catal\u00e0', 'Castellano', 'English', 'None']
p.default = p.val = 'auto'; p.enableExpr = NOT_MANUAL
p = pg.appendMenu('Termsorder', label='Order')[0]
p.menuNames, p.menuLabels = ['text', 'score', 'shuffle'], ['As in the Text (left to right)', 'By Score', 'Shuffle']
p.default = p.val = 'text'; p.enableExpr = NOT_MANUAL
p = pg.appendInt('Termsseed', label='Seed')[0]
p.min, p.clampMin, p.normMin, p.normMax, p.clampMax = 0, True, 0, 100, False
p.default = p.val = 0
p.enableExpr = "me.par.Termsmode.eval() in ('random', 'least') or (me.par.Termsmode.eval() != 'manual' and me.par.Termsorder.eval() == 'shuffle')"
pg.appendPulse('Reroll', label='Reroll (Seed + 1)')
p = pg.appendStr('Termsout', label='Terms Written')[0]; p.default = p.val = ''; p.readOnly = True; p.startSection = True

pg = comp.appendCustomPage('Jump')
p = pg.appendMenu('Jumpmode', label='Jump Mode')[0]
p.menuNames, p.menuLabels = ['camera', 'highlight'], ['Camera (Next / Previous of the Target)', 'Highlight (Terms window)']
p.default = p.val = 'camera'
p = pg.appendInt('Window', label='Window (terms shown)')[0]
p.min, p.clampMin, p.normMin, p.normMax, p.clampMax = 1, True, 1, 8, False
p.default = p.val = 1
p.enableExpr = "me.par.Jumpmode.eval() == 'highlight'"
p = pg.appendPulse('Termprev', label='Term Prev')[0]; p.startSection = True
pg.appendPulse('Termnext', label='Term Next')
p = pg.appendToggle('Jumpauto', label='Auto Jump')[0]; p.default = p.val = False; p.startSection = True
p = pg.appendInt('Jumpevery', label='Every N Beats')[0]
p.min, p.clampMin, p.normMin, p.normMax, p.clampMax = 1, True, 1, 32, False
p.default = p.val = 4
p.enableExpr = 'me.par.Jumpauto.eval()'
p = pg.appendStr('Jumpinfo', label='Term')[0]; p.default = p.val = ''; p.readOnly = True; p.startSection = True
restore(saved)
try:
	comp.sortCustomPages('Bank', 'Texts', 'Highlight', 'Jump', 'About')
except Exception as e:
	print('build2: AVISO, no se pudo ordenar las paginas:', e)
if getattr(comp.par, 'Version', None) is not None:
	comp.par.Version.readOnly = False
	comp.par.Version.default = comp.par.Version.val = '1.1.0'
	comp.par.Version.readOnly = True
print('build2: parametros OK (%d textos)' % len(texts))

# ---------------------------------------------------------------------------
# 2. Logica
# ---------------------------------------------------------------------------
t = make(textDAT, 'terms', 700, 0)
setpar(t, 'language', 'python')
t.text = TERMS
comp.op('bank').text = BANK
comp.op('parexec_bank').text = PAREXEC
comp.op('exec_auto').text = EXEC
cs = comp.op('const_state')
names = [getattr(cs.par, 'const%dname' % k).eval() for k in range(cs.seq.const.numBlocks)]
for n in ('term', 'terms'):
	if n not in names:
		cs.seq.const.numBlocks = len(names) + 1
		setpar(cs, 'const%dname' % len(names), n)
		names.append(n)
comp.op('bank').module.refresh_menu(comp)

# ---------------------------------------------------------------------------
# 3. Listo para exportar
# ---------------------------------------------------------------------------
changed = []
for pg in comp.customPages:
	for p in pg.pars:
		if p.style in ('Pulse', 'Momentary', 'Sequence') or p.readOnly or p.mode != ParMode.CONSTANT:
			continue
		if p.default != p.val:
			p.default = p.val
			changed.append(p.name)
print('build2: defaults actualizados:', changed if changed else 'ninguno')
comp.clearScriptErrors(recurse=True)
comp.showCustomOnly = True
print('build2: hecho')
