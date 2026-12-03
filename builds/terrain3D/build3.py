# terrain3D — build3: preparación para exportar
# Ejecutar DENTRO del COMP al final (build1 → build2 → build3). Idempotente.
#
#   - borra DATs acoplados sin uso; coloca los build* y comprueba solapes
#   - default = valor actual (salvo pulsos, solo lectura y expresiones) + defaults fijos
#   - página About, solo páginas propias, storage, golpes y contadores limpios
# Exportar desde una COPIA de la instancia del autor (sus valores pasan a default), sin entradas.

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
		print('build3: borro', o.path)
		o.destroy()

for i, n in enumerate(('build1', 'build2', 'build3')):
	b = comp.op(n)
	if b is not None:
		b.nodeX, b.nodeY = -1300 + i * 175, 700

vis = [o for o in comp.children if o.dock is None]
over = []
for i, a in enumerate(vis):
	for b in vis[i + 1:]:
		if a.nodeX < b.nodeX + b.nodeWidth and b.nodeX < a.nodeX + a.nodeWidth and \
				a.nodeY < b.nodeY + b.nodeHeight and b.nodeY < a.nodeY + a.nodeHeight:
			over.append((a.name, b.name))
print('build3: solapes visibles:', over if over else 'ninguno')

for pg in list(comp.customPages):
	if pg.name == 'About':
		pg.destroy()
pg = comp.appendCustomPage('About')
for name, label, val in (('Version', 'Version', VERSION),
                         ('Module', 'Module', 'terrain3D · Módulo 51 · 3D'),
                         ('Docs', 'Docs', 'docs/modulos/terrain3D_documentacion.md')):
	p = pg.appendStr(name, label=label)[0]
	p.default = p.val = val
	p.readOnly = True
order = ['Terrain', 'Noise', 'Audio', 'Modulate', 'Image', 'Lines', 'Points', 'Fill', 'Camera', 'Motion', 'Tempo', 'Output', 'About']
try:
	comp.sortCustomPages(*[n for n in order if n in [pg.name for pg in comp.customPages]])
except Exception as e:
	print('build3: AVISO, no pude ordenar páginas:', e)

# defaults fijos (requisito): en frío sin nada en in2 / in1; Project como el resto de generadores.
# Height: El autor la lleva con Modulate → Audio Level desde 0; con Audio Off el modulador usa Height (#442),
# así que con su 0 el terreno cargaría plano.
FIXED = {'Audio': False, 'Outres': 'project', 'Height': 1.0}
for name, v in FIXED.items():
	p = getattr(comp.par, name)
	p.mode = ParMode.CONSTANT
	p.val = v

changed = []
for pg in comp.customPages:
	for p in pg.pars:
		if p.style in ('Pulse', 'Momentary', 'Sequence', 'Header') or p.readOnly:
			continue
		if p.mode != ParMode.CONSTANT:
			print('build3: AVISO, %s en modo %s (queda con su default %r)' % (p.name, p.mode, p.default))
			continue
		if p.default != p.val:
			p.default = p.val
			changed.append(p.name)
print('build3: defaults actualizados:', changed if changed else 'ninguno')
print('build3: defaults fijos:', FIXED)

for k in list(comp.storage.keys()):
	comp.unstore(k)                       # golpes
comp.op('hit').par.const0value = 0.0
comp.op('audiomod').module.STATE.pop(comp.path, None)
try:
	comp.par.Hits.val = 0
except Exception as e:
	print('build3: AVISO, Hits:', e)
for n in ('motion_speed', 'beat_speed', 'hist_speed'):
	o = comp.op(n)
	if o is not None:
		o.par.resetpulse.pulse()
fb = comp.op('hist_fb')
if fb is not None:
	fb.par.resetpulse.pulse()

# sin rutas absolutas ni referencias de fuera
bad = []
for o in [comp] + list(comp.findChildren(depth=None)):
	for p in o.pars():
		try:
			t = p.expr if p.mode == ParMode.EXPRESSION else str(p.val)
		except Exception:
			continue
		if '/project' in t or ':/' in t or ':\\' in t:
			bad.append((o.path, p.name, t))
print('build3: rutas absolutas:', bad if bad else 'ninguna')

comp.showCustomOnly = True
comp.par.opviewer = './null_out'
print('build3: hecho')
