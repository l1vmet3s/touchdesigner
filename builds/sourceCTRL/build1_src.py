# sourceCTRL -- build1: trae texto de una fuente (Wikipedia, archivo local, portapapeles) y lo escribe en el Text de un readGEN (fase 1)
# Ejecutar DENTRO del COMP (Text DAT build1 -> Run Script). Idempotente; conserva el panel.
# Este archivo se monta con assemble.py (build1_src.py + los modulos) -> build1.py. No editar build1.py a mano.
#
#   core (modulo Python): request / poll / apply, menus, recorte, cache sin conexion
#   prov_wikipedia, prov_local (modulos): un proveedor cada uno (contrato en la cabecera de core)
#   parexec_source (Parameter Execute, OP = ..): pulsos Fetch / Prev / Next / Random y cambios de Provider / Mode / Query / File
#   exec_poll (Execute, Frame Start apagado): lo enciende core mientras hay una descarga en un hilo
#   const_state -> out1 (Out CHOP): busy, ok, chars, count, index

comp = me.parent()

CORE = '@@core_module.py@@'
PROV_WIKI = '@@prov_wikipedia.py@@'
PROV_LOCAL = '@@prov_local.py@@'
PAREXEC = '@@parexec_source.py@@'
EXEC = '@@exec_poll.py@@'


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
				print('restore: %s=%r ya no es valido, queda %r' % (name, val, p.val))
			else:
				p.val = val
		except Exception as e:
			print('restore: AVISO', name, e)

def ro(pg, name, label, default=''):
	p = pg.appendStr(name, label=label)[0]
	p.default = p.val = default
	p.readOnly = True
	return p

# ---------------------------------------------------------------------------
# 1. Parametros
# ---------------------------------------------------------------------------
PAGES = ('Source', 'Result', 'Options', 'About')
saved = snapshot(PAGES)
saved_mode = saved.pop('Mode', None)   # sus opciones dependen del proveedor: se recoloca al final
for pg in list(comp.customPages):
	if pg.name in PAGES:
		pg.destroy()

pg = comp.appendCustomPage('Source')
p = pg.appendCOMP('Target', label='Target (readGEN)')[0]; p.default = p.val = 'readGEN'
p = pg.appendMenu('Provider', label='Provider')[0]; p.startSection = True
p.menuNames, p.menuLabels = ['wikipedia', 'local'], ['Wikipedia / Viquipèdia', 'Local file / Clipboard']
p.default = p.val = 'wikipedia'
p = pg.appendMenu('Mode', label='Mode')[0]
p.menuNames, p.menuLabels = ['article', 'random', 'file', 'clipboard'], ['Article', 'Random article', 'File or folder', 'Clipboard']
p.default = p.val = 'article'
p = pg.appendMenu('Lang', label='Language')[0]
p.menuNames, p.menuLabels = ['ca', 'es', 'en'], ['Català', 'Castellano', 'English']
p.default = p.val = 'ca'
p.enableExpr = "me.par.Provider.eval() == 'wikipedia'"
p = pg.appendStr('Query', label='Article ( title | title )')[0]; p.default = p.val = 'Barcelona'
p.enableExpr = "me.par.Provider.eval() == 'wikipedia' and me.par.Mode.eval() == 'article'"
p = pg.appendFile('File', label='File / Folder ( path | path )')[0]; p.default = p.val = ''
p.enableExpr = "me.par.Provider.eval() == 'local' and me.par.Mode.eval() == 'file'"
p = pg.appendMenu('Length', label='Length')[0]
p.menuNames, p.menuLabels = ['summary', 'full'], ['Summary', 'Full text']
p.default = p.val = 'summary'
p.enableExpr = "me.par.Provider.eval() == 'wikipedia'"
p = pg.appendInt('Minchars', label='Random Min Chars')[0]
p.min, p.clampMin, p.normMin, p.normMax, p.clampMax = 0, True, 0, 3000, False
p.default = p.val = 300
p.enableExpr = "me.par.Provider.eval() == 'wikipedia' and me.par.Mode.eval() == 'random'"
p = pg.appendPulse('Fetch', label='Fetch')[0]; p.startSection = True
pg.appendPulse('Prev', label='Prev')
pg.appendPulse('Next', label='Next')
pg.appendPulse('Random', label='Random (from the list)')
p = ro(pg, 'Status', 'Status'); p.startSection = True

pg = comp.appendCustomPage('Result')
ro(pg, 'Title', 'Title')
ro(pg, 'Item', 'Item')
ro(pg, 'Chars', 'Characters')
ro(pg, 'Credit', 'Credit')
ro(pg, 'Srclicense', 'Text License')
ro(pg, 'Srcurl', 'Source URL')

pg = comp.appendCustomPage('Options')
p = pg.appendToggle('Showcredit', label='Show Credit in the Text')[0]; p.default = p.val = True
p = pg.appendToggle('Trim', label='Trim to Target Max Chars')[0]; p.default = p.val = True
p = pg.appendToggle('Offlinecache', label='Offline Cache')[0]; p.default = p.val = True; p.startSection = True
p = pg.appendFolder('Cachefolder', label='Cache Folder (empty = Documents)')[0]; p.default = p.val = ''

pg = comp.appendCustomPage('About')
p = pg.appendStr('Version', label='Version')[0]; p.default = p.val = '0.1.0'; p.readOnly = True
p = pg.appendStr('Module', label='Module')[0]
p.default = p.val = 'sourceCTRL · Módulo 68 · CTRL'; p.readOnly = True

restore(saved)
print('build1: parametros OK')

# ---------------------------------------------------------------------------
# 2. Logica
# ---------------------------------------------------------------------------
c = make(textDAT, 'core', 175, 0)
setpar(c, 'language', 'python')
c.text = CORE

pw = make(textDAT, 'prov_wikipedia', 175, 175)
setpar(pw, 'language', 'python')
pw.text = PROV_WIKI

pl = make(textDAT, 'prov_local', 350, 175)
setpar(pl, 'language', 'python')
pl.text = PROV_LOCAL

pe = make(parameterexecuteDAT, 'parexec_source', 350, 0)
setpar(pe, 'language', 'python')
setpar(pe, 'op', '..')
setpar(pe, 'pars', '*')
setpar(pe, 'custom', True)
setpar(pe, 'builtin', False)
setpar(pe, 'valuechange', True)
setpar(pe, 'onpulse', True)
pe.text = PAREXEC

ex = make(executeDAT, 'exec_poll', 525, 0)
setpar(ex, 'language', 'python')
setpar(ex, 'framestart', False)
ex.text = EXEC

# ---------------------------------------------------------------------------
# 3. Salida (CTRL): Out CHOP con canales nombrados
# ---------------------------------------------------------------------------
cs = make(constantCHOP, 'const_state', 175, -175)
names = ['busy', 'ok', 'chars', 'count', 'index']
cs.seq.const.numBlocks = len(names)
for k, n in enumerate(names):
	setpar(cs, 'const%dname' % k, n)
o = make(outCHOP, 'out1', 350, -175)
o.inputConnectors[0].connect(cs)
comp.par.opviewer = './out1'

if saved_mode is not None:                    # el Mode guardado, si el proveedor lo ofrece
	c.module.refresh_menus(comp)
	if str(saved_mode[2]) in comp.par.Mode.menuNames:
		comp.par.Mode = saved_mode[2]
c.module.refresh_menus(comp)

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
comp.clearScriptErrors(recurse=True)
comp.showCustomOnly = True
print('build1: hecho')
