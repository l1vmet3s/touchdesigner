# liquidgridGEN — build2: preparación para exportar (fase 4)
# Ejecutar DENTRO del COMP (Text DAT build2 → Run Script) después de build1. Idempotente.
#
#   - borra DATs acoplados sin uso y comprueba solapes
#   - default = valor actual (salvo pulsos y solo lectura)
#   - página About, solo páginas propias, estado de animación limpio (se regenera solo)

comp = me.parent()
VERSION = '1.2.2'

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
		print('build2: borro', o.name)
		o.destroy()
for owner in comp.children:
	try:
		if [d for d in comp.children if d.dock is owner]:
			owner.showDocked = False
	except Exception as e:
		print('build2: AVISO, showDocked:', e)

for i, n in enumerate(('build1', 'build2')):
	b = comp.op(n)
	if b is not None:
		b.nodeX, b.nodeY = i * 200, 800

vis = [o for o in comp.children if o.dock is None or getattr(o.dock, 'showDocked', True)]
over = []
for i, a in enumerate(vis):
	for b in vis[i + 1:]:
		if a.nodeX < b.nodeX + b.nodeWidth and b.nodeX < a.nodeX + a.nodeWidth and \
				a.nodeY < b.nodeY + b.nodeHeight and b.nodeY < a.nodeY + a.nodeHeight:
			over.append((a.name, b.name))
print('build2: solapes visibles:', over if over else 'ninguno')

for pg in list(comp.customPages):
	if pg.name == 'About':
		pg.destroy()
pg = comp.appendCustomPage('About')
for name, label, val in (('Version', 'Version', VERSION),
                         ('Module', 'Module', 'liquidgridGEN · Módulo 15 · GEN'),
                         ('Credit', 'Inspired by', 'TYPOPLUGIN303 by 303.mtl (own implementation)'),
                         ('Docs', 'Docs', 'docs/modulos/liquidgridGEN_documentacion.md')):
	p = pg.appendStr(name, label=label)[0]
	p.default = p.val = val
	p.readOnly = True
order = ['Layout', 'Motion', 'Media', 'Color', 'Coverage', 'Audio', 'Modulate', 'Output', 'About']
try:
	comp.sortCustomPages(*[n for n in order if n in [pg.name for pg in comp.customPages]])
except Exception as e:
	print('build2: AVISO, no pude ordenar páginas:', e)

changed = []
for pg in comp.customPages:
	for p in pg.pars:
		if p.style in ('Pulse', 'Momentary', 'CHOP') or p.readOnly or p.mode != ParMode.CONSTANT:
			continue
		if p.default != p.val:
			p.default = p.val
			changed.append(p.name)
print('build2: defaults actualizados:', changed if changed else 'ninguno')
# defaults fijos (1.2): en frío, sin audio (Source audioCTRL buscaría uno que en otro proyecto no existe)
FIXED = {'Audio': False}
for name, v in FIXED.items():
	p = getattr(comp.par, name, None)
	if p is not None:
		p.default = p.val = v
print('build2: defaults fijos:', FIXED)
if comp.op('hit') is not None:
	comp.op('hit').par.const0value = 0.0
if getattr(comp.par, 'Hits', None) is not None:
	comp.par.Hits.val = 0

comp.showCustomOnly = True
for k in list(comp.storage.keys()):
	comp.unstore(k)               # exec_layout regenera el layout desde la semilla
print('build2: hecho')
