# sourceCTRL -- build2: control de los Terms de readGEN (fase 2)
# Ejecutar DENTRO del COMP (Text DAT build2 -> Run Script), despues de build1. Idempotente; conserva el panel.
# Se monta con assemble.py (build2_src.py + los modulos) -> build2.py. No editar build2.py a mano.
#
#   terms (modulo Python, builds/_shared/termsmod_module.py): analizador de destacados (Most Used, Least Used, Longest, Names, Random)
#   core / parexec_source: se ponen al dia (update_terms / analyze_now; pulsos Analyze y Reroll; los pars de Terms recalculan en vivo)
#   pagina Highlight: Termsmode (Manual = no toca los Terms de readGEN), Count, Min Length, Stopwords, Order, Seed, Manual Terms
#   const_state: canal nuevo `terms` (nº de destacados escritos)

comp = me.parent()

CORE = '@@core_module.py@@'
PAREXEC = '@@parexec_source.py@@'
TERMS = '@@../_shared/termsmod_module.py@@'


def setpar(o, name, val):
	p = getattr(o.par, name, None)
	if p is None:
		print('build2: AVISO, {} no tiene par {}'.format(o.path, name))
		return None
	try:
		p.val = val
	except Exception as e:
		print('build2: AVISO, {}.{} = {!r}: {}'.format(o.path, name, val, e))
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
				print('restore: %s=%r ya no es valido, queda %r' % (name, val, p.val))
			else:
				p.val = val
		except Exception as e:
			print('restore: AVISO', name, e)

if comp.op('core') is None:
	raise Exception('build2: ejecuta build1 antes')

# ---------------------------------------------------------------------------
# 1. Parametros: pagina Highlight
# ---------------------------------------------------------------------------
saved = snapshot(('Highlight',))
for pg in list(comp.customPages):
	if pg.name == 'Highlight':
		pg.destroy()

NOT_MANUAL = "me.par.Termsmode.eval() != 'manual'"
pg = comp.appendCustomPage('Highlight')
p = pg.appendMenu('Termsmode', label='Terms Mode')[0]
p.menuNames = ['manual', 'most', 'least', 'longest', 'names', 'random']
p.menuLabels = ['Manual (do not touch Terms)', 'Most Used', 'Least Used', 'Longest', 'Names (capitalized)', 'Random']
p.default = p.val = 'manual'
p = pg.appendInt('Termscount', label='Count')[0]
p.min, p.clampMin, p.normMin, p.normMax, p.clampMax = 1, True, 1, 24, False
p.default = p.val = 6
p.enableExpr = NOT_MANUAL
p = pg.appendInt('Termsminlen', label='Min Length')[0]
p.min, p.clampMin, p.normMin, p.normMax, p.clampMax = 2, True, 2, 10, False
p.default = p.val = 4
p.enableExpr = NOT_MANUAL
p = pg.appendMenu('Termsstop', label='Skip Common Words')[0]
p.menuNames, p.menuLabels = ['auto', 'ca', 'es', 'en', 'none'], ['Auto (detect language)', 'Català', 'Castellano', 'English', 'None']
p.default = p.val = 'auto'
p.enableExpr = NOT_MANUAL
p = pg.appendMenu('Termsorder', label='Order')[0]
p.menuNames, p.menuLabels = ['text', 'score', 'shuffle'], ['As in the Text (left to right)', 'By Score', 'Shuffle']
p.default = p.val = 'text'
p.enableExpr = NOT_MANUAL
p = pg.appendInt('Termsseed', label='Seed')[0]
p.min, p.clampMin, p.normMin, p.normMax, p.clampMax = 0, True, 0, 100, False
p.default = p.val = 0
p.enableExpr = "me.par.Termsmode.eval() in ('random', 'least') or (me.par.Termsmode.eval() != 'manual' and me.par.Termsorder.eval() == 'shuffle')"
pg.appendPulse('Reroll', label='Reroll (Seed + 1)')
p = pg.appendStr('Manualterms', label='Manual Terms ( word | word ), first')[0]; p.default = p.val = ''; p.startSection = True
p.enableExpr = NOT_MANUAL
p = pg.appendToggle('Termsauto', label='Update on Fetch')[0]; p.default = p.val = True
p.enableExpr = NOT_MANUAL
pg.appendPulse('Analyze', label='Analyze Target Text Now')
p = pg.appendStr('Termsout', label='Terms Written')[0]; p.default = p.val = ''; p.readOnly = True; p.startSection = True

restore(saved)
try:
	comp.sortCustomPages('Source', 'Highlight', 'Result', 'Options', 'About')
except Exception as e:
	print('build2: AVISO, no se pudo ordenar las paginas:', e)
if getattr(comp.par, 'Version', None) is not None:
	comp.par.Version.readOnly = False
	comp.par.Version.default = comp.par.Version.val = '0.2.0'
	comp.par.Version.readOnly = True
print('build2: parametros OK')

# ---------------------------------------------------------------------------
# 2. Logica
# ---------------------------------------------------------------------------
t = make(textDAT, 'terms', 525, 175)
setpar(t, 'language', 'python')
t.text = TERMS
comp.op('core').text = CORE
comp.op('parexec_source').text = PAREXEC

cs = comp.op('const_state')
if cs is not None:
	names = [getattr(cs.par, 'const%dname' % k).eval() for k in range(cs.seq.const.numBlocks)]
	if 'terms' not in names:
		cs.seq.const.numBlocks = len(names) + 1
		setpar(cs, 'const%dname' % len(names), 'terms')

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
