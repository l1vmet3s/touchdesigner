# sceneCTRL — build4: preparación para exportar (1.0.0)
# Ejecutar DENTRO del COMP al final (build1 → build2 → build3 → build4), en una COPIA montada de cero, y guardar después.
#
#   - el .tox sale VACÍO: sin Target, sin escenas ni miniaturas (son de cada proyecto) y todos los pars a su default
#     (Cut, Auto Off, Audio Off, Skip Setup On); una excepción vacía en el filtro
#   - menú Load Bank solo con "Load…" (se rellena al cargar); sin storage ni estado
#   - coloca los build*, comprueba solapes, expresiones sueltas y rutas absolutas

comp = me.parent()
VERSION = '1.0.1'
u = comp.op('util').module

for i in range(1, 5):
	b = comp.op('build%d' % i)
	if b is not None:
		b.nodeX, b.nodeY = -900, 300 - (i - 1) * 150

comp.seq.Exc.numBlocks = 1
changed = []
for pg in comp.customPages:
	for p in pg.pars:
		if p.style in ('Pulse', 'Momentary', 'Header', 'Sequence') or p.readOnly:
			continue
		if p.mode != ParMode.CONSTANT:
			print('build4: AVISO, %s iba por expresión' % p.name)
			p.mode = ParMode.CONSTANT
		if p.val != p.default:
			changed.append(p.name)
			p.val = p.default
print('build4: a default:', changed if changed else 'ya estaban')
comp.par.Loadbank.menuNames, comp.par.Loadbank.menuLabels = ['pick'], ['Load' + chr(8230)]
comp.par.Loadbank.val = 'pick'

# ---- sin escenas ni estado
u.STATE.pop(comp.path, None)
u.bank(comp)['scenes'] = {}
u.bank(comp)['module'] = ''
u.write_bank(comp, keep_undo=False)
u.STATE.pop(comp.path, None)
for o in [comp] + list(comp.findChildren(depth=None)):
	for k in list(o.storage.keys()):
		o.unstore(k)
for i in range(comp.op('state').seq.const.numBlocks):
	setattr(comp.op('state').par, 'const%dvalue' % i, 0)
u.review(comp)                                   # Info y el tile vacío
u.draw(comp)
for o in [comp] + list(comp.findChildren(depth=None)):
	for k in list(o.storage.keys()):
		o.unstore(k)

def ro(name, val):
	p = getattr(comp.par, name)
	p.readOnly = False
	p.default = p.val = val
	p.readOnly = True

ro('Version', VERSION)
ro('Bankinfo', '')
ro('Info', comp.par.Info.eval())

vis = [o for o in comp.children if o.dock is None]
over = []
for i, a in enumerate(vis):
	for b in vis[i + 1:]:
		if a.nodeX < b.nodeX + b.nodeWidth and b.nodeX < a.nodeX + a.nodeWidth and \
				a.nodeY < b.nodeY + b.nodeHeight and b.nodeY < a.nodeY + a.nodeHeight:
			over.append((a.name, b.name))
print('build4: solapes visibles:', over if over else 'ninguno')

bad = []
for o in [comp] + list(comp.findChildren(depth=None)):
	for p in o.pars():
		for s in (p.expr if p.mode == ParMode.EXPRESSION else None, p.val if isinstance(p.val, str) else None):
			if s and ('/project1' in s or 'test_box' in s or ':/' in s):
				bad.append((o.path, p.name, s[:60]))
	if o.isDAT and not o.name.startswith('build') and hasattr(o, 'text'):
		if '/project1' in o.text or 'test_box' in o.text or 'Users' in o.text:
			bad.append((o.path, 'text', ''))
print('build4: rutas absolutas:', bad if bad else 'ninguna')

comp.par.opviewer = './tile'
comp.viewer = True
comp.showCustomOnly = True
comp.clearScriptErrors(recurse=True)
print('build4: hecho (%s)' % VERSION)
