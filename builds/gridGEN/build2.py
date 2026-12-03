# gridGEN v2 — build2: preparación para exportar
# Ejecutar DENTRO del COMP (Text DAT build2 → Run Script) después de build1. Idempotente.
#
#   - borra DATs acoplados sin uso y comprueba solapes
#   - default = valor actual (salvo pulsos y solo lectura) + defaults fijos
#   - vacía la ruta del Audio CHOP (no viaja en el .tox)
#   - página About, solo páginas propias, estado limpio

comp = me.parent()
VERSION = '2.1.1'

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
	if o.isDAT and o.dock is not None and o.path not in refs and o.name.endswith(('_pixel', '_pixel1', '_vertex', '_callbacks', '_compute', '_info')):
		print('build2: borro', o.path)
		o.destroy()

for i, n in enumerate(('build1', 'build2')):
	b = comp.op(n)
	if b is not None:
		b.nodeX, b.nodeY = -400 + i * 200, 800

vis = [o for o in comp.children if o.dock is None]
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
                         ('Module', 'Module', 'gridGEN v2 · Módulo 10 · GEN'),
                         ('Replaces', 'Replaces', 'gridGEN v1 (densidad / sectores)'),
                         ('Docs', 'Docs', 'docs/modulos/gridGEN_documentacion.md')):
	p = pg.appendStr(name, label=label)[0]
	p.default = p.val = val
	p.readOnly = True
order = ['Layout', 'Motion', 'Pattern', 'Palette', 'Attractor', 'Coverage', 'Audio', 'Modulate', 'Output', 'About']
try:
	comp.sortCustomPages(*[n for n in order if n in [pg.name for pg in comp.customPages]])
except Exception as e:
	print('build2: AVISO, no pude ordenar páginas:', e)

changed = []
for pg in comp.customPages:
	for p in pg.pars:
		if p.style in ('Pulse', 'Momentary') or p.readOnly or p.mode != ParMode.CONSTANT:
			continue
		if p.default != p.val:
			p.default = p.val
			changed.append(p.name)
print('build2: defaults actualizados:', changed if changed else 'ninguno')
# defaults fijos (2.1): en frío, sin audio (Source audioCTRL buscaría uno que en otro proyecto no existe)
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

# estado limpio: el motor regenera la estructura al arrancar (firma vacía)
for k in list(comp.storage.keys()):
	comp.unstore(k)
comp.showCustomOnly = True
print('build2: hecho')
