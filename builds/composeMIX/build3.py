# composeMIX — build3: preparación para exportar
# Ejecutar DENTRO del COMP al final (build1 → build2 → build3). Idempotente.
#
#   - borra DATs acoplados sin uso; coloca los build* y comprueba solapes
#   - todos los custom pars a su default: son el estado neutro al que vuelve Reset Transform,
#     así que aquí NO se copian los valores a default (al revés que en otros módulos)
#   - About, solo páginas propias, visor en out1
# Exportar desde una COPIA sin entradas.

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
for o in list(comp.findChildren(depth=None)):
	if o.isDAT and o.dock is not None and o.path not in refs and o.name.endswith(('_pixel1', '_vertex', '_callbacks', '_compute')):
		print('build3: borro', o.path)
		o.destroy()

for i, n in enumerate(('build1', 'build2', 'build3')):
	b = comp.op(n)
	if b is not None:
		b.nodeX, b.nodeY = i * 175, 475

vis = [o for o in comp.children if o.dock is None]
over = []
for i, a in enumerate(vis):
	for b in vis[i + 1:]:
		if a.nodeX < b.nodeX + b.nodeWidth and b.nodeX < a.nodeX + a.nodeWidth and \
				a.nodeY < b.nodeY + b.nodeHeight and b.nodeY < a.nodeY + a.nodeHeight:
			over.append((a.name, b.name))
print('build3: solapes visibles:', over if over else 'ninguno')

for name, val in (('Version', VERSION), ('Module', 'composeMIX · Módulo 20 · MIX'),
				  ('Docs', 'docs/modulos/composeMIX_documentacion.md')):
	p = getattr(comp.par, name)
	p.readOnly = False
	p.default = p.val = val
	p.readOnly = True

changed = []
for pg in comp.customPages:
	for p in pg.pars:
		if p.style in ('Pulse', 'Momentary') or p.readOnly:
			continue
		if p.mode != ParMode.CONSTANT:
			p.mode = ParMode.CONSTANT
		if p.val != p.default:
			changed.append('%s %r → %r' % (p.name, p.val, p.default))
			p.val = p.default
print('build3: a default:', changed if changed else 'ya estaban')

for k in list(comp.storage.keys()):
	comp.unstore(k)
comp.showCustomOnly = True
print('build3: hecho')
