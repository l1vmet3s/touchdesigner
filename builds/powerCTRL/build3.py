# powerCTRL — build3: preparación para exportar (1.1.0)
# Ejecutar DENTRO del COMP al final (build1 → build2 → build4 → build3), en una COPIA montada de cero, y guardar después.
#
#   - el .tox sale VACÍO: sin módulos en la lista (la lista es de cada proyecto), Scene Manual, todos los pars a su
#     default (3 escenas con su nombre de serie, Enable On, On Start Restore), sin storage (pw_managed, pw_cost)
#   - menú Add Module solo con "Add…" (se rellena con los COMPs del proyecto al cargar)
#   - borra DATs acoplados sin uso, coloca los build* y comprueba solapes y rutas absolutas

comp = me.parent()
VERSION = '1.1.0'

OP_STYLES = ('OP', 'TOP', 'CHOP', 'SOP', 'DAT', 'COMP', 'MAT', 'POP', 'Object', 'PanelCOMP')
refs = set()
for o in comp.findChildren(depth=None):
	for p in o.pars():
		if p.style not in OP_STYLES:
			continue
		try:
			v = p.eval()
		except Exception:
			continue
		if isinstance(v, td.OP):
			refs.add(v.path)
KEEP = ('tile_shader', 'tile_data_callbacks')
for o in list(comp.findChildren(depth=None)):
	if o.isDAT and o.dock is not None and o.path not in refs and o.name not in KEEP \
			and o.name.endswith(('_pixel', '_pixel1', '_vertex', '_info', '_callbacks', '_compute')):
		print('build3: borro', o.path)
		o.destroy()

for i, n in enumerate(('build1', 'build2', 'build3', 'build4')):
	b = comp.op(n)
	if b is not None:
		b.nodeX, b.nodeY = -900, 300 - i * 150

# ---- lista vacía y todo a default
u = comp.op('util').module
for k in range(u.nrows(comp)):                   # nada dormido por esta copia (por si acaso)
	o = u.target_of(comp, getattr(comp.par, 'Mod%dtarget' % k).eval())
	if o is not None and not o.allowCooking:
		o.allowCooking = True
comp.seq.Mod.numBlocks = 1                       # un bloque vacío = ninguna fila
u.set_row(comp, 0, u.empty_row())

def ro(name, val):
	p = getattr(comp.par, name)
	p.readOnly = False
	p.default = p.val = val
	p.readOnly = True

ro('Version', VERSION)
for n in ('Info', 'Mod0status'):
	ro(n, '')
p = comp.par.Count
p.readOnly = False
p.default = p.val = 0
p.readOnly = True

changed = []
for pg in comp.customPages:
	for p in pg.pars:
		if p.style in ('Pulse', 'Momentary', 'Header', 'Sequence') or p.readOnly:
			continue
		if p.mode != ParMode.CONSTANT:
			p.mode = ParMode.CONSTANT
		if p.name == 'Scene' or p.name == 'Addmodule':
			continue
		if p.val != p.default:
			changed.append(p.name)
			p.val = p.default
print('build3: a default:', changed if changed else 'ya estaban')
comp.par.Addmodule.menuNames, comp.par.Addmodule.menuLabels = ['add'], ['Add' + chr(8230)]
comp.par.Addmodule.val = 'add'
u.labels(comp)
comp.par.Scene.val = 'manual'

u.STATE.pop(comp.path, None)
for o in [comp] + list(comp.findChildren(depth=None)):
	for k in list(o.storage.keys()):
		o.unstore(k)
u.apply(comp)                                    # Status, Info, out1 (scene 0) y el tile vacío
ro('Info', '')

vis = [o for o in comp.children if o.dock is None]
over = []
for i, a in enumerate(vis):
	for b in vis[i + 1:]:
		if a.nodeX < b.nodeX + b.nodeWidth and b.nodeX < a.nodeX + a.nodeWidth and \
				a.nodeY < b.nodeY + b.nodeHeight and b.nodeY < a.nodeY + a.nodeHeight:
			over.append((a.name, b.name))
print('build3: solapes visibles:', over if over else 'ninguno')

bad = []
for o in [comp] + list(comp.findChildren(depth=None)):
	for p in o.pars():
		for s in (p.expr if p.mode == ParMode.EXPRESSION else None, p.val if isinstance(p.val, str) else None):
			if s and ('/project1' in s or 'test_box' in s or ':/' in s):
				bad.append((o.path, p.name, s[:60]))
	if o.isDAT and o.name not in ('build1', 'build2', 'build3', 'build4') and hasattr(o, 'text'):
		try:
			if '/project1' in o.text or 'test_box' in o.text:
				bad.append((o.path, 'text', ''))
		except Exception:
			pass
print('build3: rutas absolutas:', bad if bad else 'ninguna')

comp.par.opviewer = './tile'
comp.showCustomOnly = True
comp.clearScriptErrors(recurse=True)
print('build3: hecho (%s)' % VERSION)
