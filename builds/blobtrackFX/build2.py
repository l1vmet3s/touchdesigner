# blobtrackFX — build2: preparación para exportar
# Ejecutar DENTRO del COMP (Text DAT build2 → Run Script) después de build1. Idempotente.
#
#   - borra DATs acoplados sin uso y comprueba solapes
#   - default = valor actual (salvo pulsos, solo lectura y rutas: Text DAT y Font File, vacíos)
#     + defaults fijos (Audio Off, Bypass Off)
#   - página About, solo páginas propias, estado limpio (seguimiento, golpes, etiquetas)

comp = me.parent()
VERSION = '1.1.1'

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
		b.nodeX, b.nodeY = -800 + i * 200, 1500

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
                         ('Module', 'Module', 'blobtrackFX · Módulo 27 · FX'),
                         ('Replaces', 'Replaces', 'blob_tracker_plus_2_4 (tox/Old)'),
                         ('Docs', 'Docs', 'docs/modulos/blobtrackFX_documentacion.md')):
	p = pg.appendStr(name, label=label)[0]
	p.default = p.val = val
	p.readOnly = True
order = ['Detect', 'Track', 'Shape', 'Lines', 'Trails', 'Labels', 'Tempo', 'Audio', 'Modulate', 'View', 'FX', 'About']
try:
	comp.sortCustomPages(*[n for n in order if n in [pg.name for pg in comp.customPages]])
except Exception as e:
	print('build2: AVISO, no pude ordenar páginas:', e)

PATHS = ('Textdat', 'Fontfile')                 # rutas: vacías por defecto (portabilidad)
changed = []
for pg in comp.customPages:
	for p in pg.pars:
		if p.name in PATHS:
			p.default = ''
			p.val = ''
			continue
		if p.style in ('Pulse', 'Momentary') or p.readOnly or p.mode != ParMode.CONSTANT:
			continue
		if p.default != p.val:
			p.default = p.val
			changed.append(p.name)
print('build2: defaults actualizados:', changed if changed else 'ninguno')

# defaults fijos (requisito): en frío sin nada en in2; el efecto activo (sin Bypass)
FIXED = {'Audio': False, 'Bypass': False}
for name, v in FIXED.items():
	p = getattr(comp.par, name)
	p.default = v
	p.val = v
print('build2: defaults fijos:', FIXED)

# estado limpio
for k in list(comp.storage.keys()):
	comp.unstore(k)
comp.op('hit').par.const0value = 0.0
comp.op('audiomod').module.STATE.pop(comp.path, None)
for k in (0, 1):
	comp.op('info').par['const%dvalue' % k] = 0.0
try:
	comp.par.Hits.val = 0
except Exception as e:
	print('build2: AVISO, Hits:', e)
t = comp.op('labels_spec')
t.clear()
t.appendRow(['x', 'y', 'text'])
t = comp.op('pills_spec')
t.clear()
t.appendRow(['x', 'y', 'w', 'h'])
t.appendRow([0, 0, 0, 0])
comp.showCustomOnly = True
print('build2: hecho')
