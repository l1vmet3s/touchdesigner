# stackGEN — build3: preparación para exportar (1.1.0)
# Ejecutar DENTRO del COMP al final (build1 → build2 → build3), en una COPIA sin entradas. Idempotente.
#
#   - borra DATs acoplados sin uso; coloca los build* y comprueba solapes
#   - default = valor actual (los valores con los que el autor validó el módulo) + FIXED (Audio off)
#   - estado limpio: storage vacío, tabla de piezas vacía; solo páginas propias

comp = me.parent()
VERSION = '1.1.1'
FIXED = {'Audio': False}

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
for o in list(comp.findChildren(depth=None)):
	if o.isDAT and o.dock is not None and o.path not in refs and o.name.endswith(('_pixel', '_vertex', '_info', '_callbacks')) \
			and o.name not in ('piece_pixel', 'piece_vertex'):
		print('build3: borro', o.path)
		o.destroy()

for i, n in enumerate(('build1', 'build2', 'build3')):
	b = comp.op(n)
	if b is not None:
		b.nodeX, b.nodeY = -600 + i * 175, 800

vis = [o for o in comp.children if o.dock is None]
over = []
for i, a in enumerate(vis):
	for b in vis[i + 1:]:
		if a.nodeX < b.nodeX + b.nodeWidth and b.nodeX < a.nodeX + a.nodeWidth and \
				a.nodeY < b.nodeY + b.nodeHeight and b.nodeY < a.nodeY + a.nodeHeight:
			over.append((a.name, b.name))
print('build3: solapes visibles:', over if over else 'ninguno')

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
print('build3: defaults actualizados:', changed if changed else 'ninguno')

for o in [comp] + list(comp.findChildren(depth=None)):
	for k in list(o.storage.keys()):
		o.unstore(k)
comp.op('util').module.STATE.pop(comp.path, None)
t = comp.op('pieces')
t.clear()
t.appendRow(['idx', 't0', 'dur', 'fx', 'fy', 'fw', 'fh', 'tx', 'ty', 'tw', 'th', 'vf', 'vt', 'tv0', 'fd'])
t.appendRow([-1, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0])
comp.op('hit').par.const0value = 0
if getattr(comp.par, 'Hits', None) is not None:
	comp.par.Hits.val = 0
if comp.op('audiomod') is not None:
	comp.op('audiomod').module.STATE.pop(comp.path, None)
comp.par.opviewer = './out1'
comp.showCustomOnly = True
print('build3: hecho')
