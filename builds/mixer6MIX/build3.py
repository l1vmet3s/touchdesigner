# mixer6MIX — build3: preparación para exportar (fase 3)
# Ejecutar DENTRO del COMP (Text DAT build3 → Run Script) después de build1 y build2.
# Idempotente. Repetir tras cualquier reconstrucción.
#
#   - borra DATs acoplados que nadie usa
#   - comprueba solapes de nodos
#   - default = valor actual (salvo pulsos, momentáneos y solo lectura)
#   - página About, oculta las páginas nativas, storage limpio

comp = me.parent()
VERSION = '1.1.0'

# Solo pars de tipo operador (evaluar todos hace fallar DAT.run(), checklist 99)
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
	if o.isDAT and o.dock is not None and o.path not in refs and o.name.endswith('_pixel'):
		print('build3: borro', o.name)
		o.destroy()

for owner in comp.children:
	try:
		if [d for d in comp.children if d.dock is owner]:
			owner.showDocked = False
	except Exception as e:
		print('build3: AVISO, showDocked:', e)

# build1/build2 colocan la red; aquí solo los builds y se comprueban solapes
for i, n in enumerate(('build1', 'build2', 'build3')):
	b = comp.op(n)
	if b is not None:
		b.nodeX, b.nodeY = i * 200, 480

vis = [o for o in comp.children if o.dock is None or getattr(o.dock, 'showDocked', True)]
over = []
for i, a in enumerate(vis):
	for b in vis[i + 1:]:
		if a.nodeX < b.nodeX + b.nodeWidth and b.nodeX < a.nodeX + a.nodeWidth and \
				a.nodeY < b.nodeY + b.nodeHeight and b.nodeY < a.nodeY + a.nodeHeight:
			over.append((a.name, b.name))
print('build3: solapes visibles:', over if over else 'ninguno')

# About
for pg in list(comp.customPages):
	if pg.name == 'About':
		pg.destroy()
pg = comp.appendCustomPage('About')
for name, label, val in (('Version', 'Version', VERSION),
                         ('Module', 'Module', 'mixer6MIX · Módulo 14 · MIX'),
                         ('Docs', 'Docs', 'docs/modulos/mixer6MIX_documentacion.md')):
	p = pg.appendStr(name, label=label)[0]
	p.default = p.val = val
	p.readOnly = True
order = ['Mixer', 'Master', 'Modes', 'Names', 'Multiview', 'Output', 'About']
try:
	comp.sortCustomPages(*[n for n in order if n in [pg.name for pg in comp.customPages]])
except Exception as e:
	print('build3: AVISO, no pude ordenar páginas:', e)

# Defaults = valores actuales, salvo los modos: el modo por defecto es SIEMPRE Over
# (requisito del autor); los modos de prueba se quedan como valor, no como default.
MODE_PARS = ['Globalop'] + ['Mode%d' % k for k in range(1, 7)]
changed = []
for pg in comp.customPages:
	for p in pg.pars:
		if p.style in ('Pulse', 'Momentary') or p.readOnly or p.mode != ParMode.CONSTANT or p.name in MODE_PARS:
			continue
		if p.default != p.val:
			p.default = p.val
			changed.append(p.name)
for n in MODE_PARS:
	getattr(comp.par, n).default = 'over'
print('build3: defaults actualizados:', changed if changed else 'ninguno')

comp.showCustomOnly = True
for k in list(comp.storage.keys()):
	comp.unstore(k)
print('build3: hecho')
