# sourceCTRL -- build3: Viquitexts / Wikisource, efemerides y Auto (fase 3)
# Ejecutar DENTRO del COMP (Text DAT build3 -> Run Script), despues de build1 y build2. Idempotente; conserva el panel.
# Se monta con assemble.py (build3_src.py + los modulos) -> build3.py. No editar build3.py a mano.
#
#   prov_wikisource (nuevo): Page / Search (random hit) / Random page, ca / es / en, texto de dominio publico sin cabeceras
#   prov_wikipedia: modos nuevos events / births / deaths (efemerides del dia; ca por el articulo del dia, es / en por la API REST)
#   core / parexec_source: Auto (cada N beats del reloj del Target) y su vigilante exec_auto (solo encendido con Auto On)
#   pagina Auto: Auto, Every (beats), Order (Next / Random)

comp = me.parent()

CORE = '@@core_module.py@@'
PAREXEC = '@@parexec_source.py@@'
EXECAUTO = '@@exec_auto.py@@'
WIKIPEDIA = '@@prov_wikipedia.py@@'
WIKISOURCE = '@@prov_wikisource.py@@'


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

if comp.op('core') is None or comp.op('terms') is None:
	raise Exception('build3: ejecuta build1 y build2 antes')

# ---------------------------------------------------------------------------
# 1. Parametros: pagina Auto
# ---------------------------------------------------------------------------
saved = snapshot(('Auto',))
for pg in list(comp.customPages):
	if pg.name == 'Auto':
		pg.destroy()
pg = comp.appendCustomPage('Auto')
p = pg.appendToggle('Auto', label='Auto Change')[0]; p.default = p.val = False
p = pg.appendMenu('Autoevery', label='Every (beats)')[0]
p.menuNames = ['1', '2', '4', '8', '16', '32', '64']
p.menuLabels = ['1', '2', '4', '8', '16', '32', '64']
p.default = p.val = '16'
p.enableExpr = 'me.par.Auto.eval()'
p = pg.appendMenu('Autoorder', label='Order')[0]
p.menuNames, p.menuLabels = ['next', 'random'], ['Next (the list in order)', 'Random (from the list)']
p.default = p.val = 'next'
p.enableExpr = 'me.par.Auto.eval()'
restore(saved)
try:
	comp.sortCustomPages('Source', 'Auto', 'Highlight', 'Result', 'Options', 'About')
except Exception as e:
	print('build3: AVISO, no se pudo ordenar las paginas:', e)
if getattr(comp.par, 'Version', None) is not None:
	comp.par.Version.readOnly = False
	comp.par.Version.default = comp.par.Version.val = '0.3.0'
	comp.par.Version.readOnly = True
print('build3: parametros OK')

# ---------------------------------------------------------------------------
# 2. Logica
# ---------------------------------------------------------------------------
comp.op('core').text = CORE
comp.op('parexec_source').text = PAREXEC
for name, text, x, y in (('prov_wikipedia', WIKIPEDIA, 525, 0), ('prov_wikisource', WIKISOURCE, 525, -125)):
	d = make(textDAT, name, x, y)
	setpar(d, 'language', 'python')
	d.text = text
e = make(executeDAT, 'exec_auto', 350, -125)
setpar(e, 'language', 'python')
e.text = EXECAUTO
setpar(e, 'start', True)
setpar(e, 'framestart', False)
comp.op('core').module.refresh_menus(comp)
comp.op('core').module.auto_set(comp)
print('build3: proveedores:', [n for n, _ in comp.op('core').module.providers(comp)])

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
print('build3: defaults actualizados:', changed if changed else 'ninguno')
comp.clearScriptErrors(recurse=True)
comp.showCustomOnly = True
print('build3: hecho')
