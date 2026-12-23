# recXPORT — build4: preparación para exportar (1.1.0)
# Ejecutar DENTRO del COMP al final (build1 → build2 → build3 → build5 → build4), en una COPIA sin entradas. Idempotente.
#
#   - borra DATs acoplados sin uso; coloca los build* y comprueba solapes
#   - default = valor actual (los de la instancia validada) + FIXED (carpeta vacía = Documentos/recXPORT)
#   - estado limpio: sin toma en curso, Movie File Out parado y sin archivo ni audio, Status a cero, tile en READY

comp = me.parent()
VERSION = '1.1.0'
FIXED = {'Folder': ''}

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
	if o.isDAT and o.dock is not None and o.path not in refs and o.name != 'tile_shader' \
			and o.name.endswith(('_pixel', '_vertex', '_info', '_callbacks', '_compute')):
		print('build4: borro', o.path)
		o.destroy()

for i, n in enumerate(('build1', 'build2', 'build3', 'build4', 'build5')):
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
print('build4: solapes visibles:', over if over else 'ninguno')

def ro(name, val):
	p = getattr(comp.par, name)
	p.readOnly = False
	p.default = p.val = val
	p.readOnly = True

ro('Version', VERSION)
for n, v in (('State', 'Idle'), ('Lastfile', ''), ('Diskfree', ''), ('Measuredrate', ''), ('Progress', 0.0),
			 ('Elapsed', 0.0), ('Dropped', 0), ('Takes', 0)):
	ro(n, v)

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
print('build4: defaults actualizados:', changed if changed else 'ninguno')

comp.op('util').module.STATE.pop(comp.path, None)
m = comp.op('mfo')
m.par.record = False
m.par.file = ''
m.par.audiochop = ''
s = comp.op('state')
for i in range(6):
	getattr(s.par, 'const%dvalue' % i).val = 0
comp.op('tile_label')[0, 0] = 'READY'
for o in [comp] + list(comp.findChildren(depth=None)):
	for k in list(o.storage.keys()):
		o.unstore(k)
comp.par.opviewer = './null_tile'
comp.showCustomOnly = True
print('build4: hecho')
