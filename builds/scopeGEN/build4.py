# scopeGEN — build4: preparación para exportar (1.0.0)
# Ejecutar DENTRO del COMP al final (build1 → build2 → build3 → build4), en una COPIA sin entradas. Idempotente.
#
#   - borra DATs acoplados sin uso; coloca los build* y comprueba solapes
#   - default = valor actual (los valores con los que el autor validó el módulo) + FIXED
#   - estado limpio: storage vacío, golpes de Bars a 0; solo páginas propias; tile = vista previa

comp = me.parent()
VERSION = '1.0.0'
FIXED = {'Freeze': False}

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
for o in list(comp.children):
	if o.isDAT and o.dock is not None and o.path not in refs and o.name.endswith(('_pixel', '_pixel1', '_info', '_callbacks1', '_compute')):
		print('build4: borro', o.name)
		o.destroy()
for owner in comp.children:
	try:
		if [d for d in comp.children if d.dock is owner]:
			owner.showDocked = False
	except Exception as e:
		print('build4: AVISO, showDocked:', e)

for i, n in enumerate(('build1', 'build2', 'build3', 'build4')):
	b = comp.op(n)
	if b is not None:
		b.nodeX, b.nodeY = -700 + i * 175, 800

vis = [o for o in comp.children if o.dock is None or getattr(o.dock, 'showDocked', True)]
over = []
for i, a in enumerate(vis):
	for b in vis[i + 1:]:
		if a.nodeX < b.nodeX + b.nodeWidth and b.nodeX < a.nodeX + a.nodeWidth and \
				a.nodeY < b.nodeY + b.nodeHeight and b.nodeY < a.nodeY + a.nodeHeight:
			over.append((a.name, b.name))
print('build4: solapes visibles:', over if over else 'ninguno')

if getattr(comp.par, 'Version', None) is not None:
	p = comp.par.Version
	p.readOnly = False
	p.default = p.val = VERSION
	p.readOnly = True

changed = []
for pg in comp.customPages:
	for p in pg.pars:
		if p.style in ('Pulse', 'Momentary', 'Header') or p.readOnly or p.mode != ParMode.CONSTANT:
			continue
		if p.name in FIXED:
			p.val = FIXED[p.name]
		if p.default != p.val:
			p.default = p.val
			changed.append(p.name)
print('build4: defaults actualizados:', len(changed))

for o in [comp] + list(comp.findChildren(depth=None)):
	for k in list(o.storage.keys()):
		o.unstore(k)
comp.op('util').module.write_style(comp)
comp.par.opviewer = './null_tile'
comp.showCustomOnly = True
print('build4: hecho')
