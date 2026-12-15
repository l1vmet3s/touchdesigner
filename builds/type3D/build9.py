# type3D — build9: preparación para exportar
# Ejecutar DENTRO del COMP al final (build1 → build2 → build3 → build4 → build5 → build6 → build7 → build8 → build9). Idempotente.
#
#   - borra DATs acoplados sin uso y Info DATs; coloca los build* y comprueba solapes
#   - default = valor actual (salvo pulsos, solo lectura y expresiones) + defaults fijos
#   - página About (Version, Module, Docs), solo páginas propias
#   - storage, golpes y relojes a cero; menú de paletas solo con las de fábrica
# Exportar desde una COPIA de la instancia del autor (sus valores pasan a default), sin entradas.
# Después, la firma (tools/sign_tox.py): este build rehace About y la borraría.

comp = me.parent()
VERSION = '1.0.0'
TAG = 'build9'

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
	if o.isDAT and (o.OPType == 'infoDAT' or (o.dock is not None and o.path not in refs and o.name.endswith(('_info', '_callbacks')))):
		print('{}: borro {}'.format(TAG, o.path))
		o.destroy()
for n in ('le', 'cap', 'inf'):                       # restos de pruebas
	o = comp.op(n)
	if o is not None:
		print('{}: borro {}'.format(TAG, o.path))
		o.destroy()

for i, n in enumerate(('build1', 'build2', 'build3', 'build4', 'build5', 'build6', 'build7', 'build8', 'build9')):
	b = comp.op(n)
	if b is not None:
		b.nodeX, b.nodeY = -1300, 1100 - i * 150

vis = [o for o in comp.children if o.dock is None]
over = []
for i, a in enumerate(vis):
	for b in vis[i + 1:]:
		if a.nodeX < b.nodeX + b.nodeWidth and b.nodeX < a.nodeX + a.nodeWidth and \
				a.nodeY < b.nodeY + b.nodeHeight and b.nodeY < a.nodeY + a.nodeHeight:
			over.append((a.name, b.name))
print('{}: solapes visibles: {}'.format(TAG, over if over else 'ninguno'))

for pg in list(comp.customPages):
	if pg.name == 'About':
		pg.destroy()
pg = comp.appendCustomPage('About')
for name, label, val in (('Version', 'Version', VERSION),
						 ('Module', 'Module', 'type3D · Módulo 65 · 3D'),
						 ('Docs', 'Docs', 'docs/modulos/type3D_documentacion.md')):
	p = pg.appendStr(name, label=label)[0]
	p.default = p.val = val
	p.readOnly = True
order = ['Shape', 'Deform', 'Text', 'Faces', 'Palette', 'Look', 'Copies', 'Motion', 'Tempo', 'Camera', 'Audio', 'Modulate', 'Output', 'About']
have = [x.name for x in comp.customPages]
try:
	comp.sortCustomPages(*([n for n in order if n in have] + [n for n in have if n not in order]))
except Exception as e:
	print('{}: AVISO, no pude ordenar páginas: {}'.format(TAG, e))

# menú de paletas: solo las de fábrica (las propias se leen al abrir, exec_pal)
try:
	P = comp.par.Palette
	f = comp.op('util').module
	P.menuNames = ['pick'] + [x[0] for x in f.PAL_DEF]
	P.menuLabels = ['Load…'] + [x[1] for x in f.PAL_DEF]
	P.val = 'pick'
except Exception as e:
	print('{}: AVISO, menú de paletas: {}'.format(TAG, e))

# defaults fijos: en frío sin nada en in2 (Audio Off, como toda la librería); Output como el resto de módulos de imagen
FIXED = {'Audio': False, 'Outres': 'project', 'Autoframe': False, 'Palette': 'pick', 'Cameraview': 'pick'}
for name, v in FIXED.items():
	p = getattr(comp.par, name, None)
	if p is None:
		print('{}: AVISO, no existe {}'.format(TAG, name))
		continue
	p.mode = ParMode.CONSTANT
	p.val = v

changed = []
for pg in comp.customPages:
	for p in pg.pars:
		if p.style in ('Pulse', 'Momentary', 'Sequence', 'Header') or p.readOnly:
			continue
		if p.mode != ParMode.CONSTANT:
			print('{}: AVISO, {} en modo {} (queda con su default {!r})'.format(TAG, p.name, p.mode, p.default))
			continue
		if p.default != p.val:
			p.default = p.val
			changed.append(p.name)
print('{}: defaults actualizados: {}'.format(TAG, changed if changed else 'ninguno'))
print('{}: defaults fijos: {}'.format(TAG, FIXED))

# estado: storage, golpes, relojes
for k in list(comp.storage.keys()):
	comp.unstore(k)
comp.op('hit').par.const0value = 0.0
comp.op('audiomod').module.STATE.pop(comp.path, None)
try:
	comp.par.Hits.val = 0
except Exception:
	pass
for n in ('beat_speed', 'sp_move', 'sp_spin'):
	o = comp.op(n)
	if o is not None and hasattr(o.par, 'resetpulse'):
		o.par.resetpulse.pulse()

# sin rutas absolutas ni referencias de fuera
bad = []
for o in [comp] + list(comp.findChildren(depth=None)):
	for p in o.pars():
		try:
			t = p.expr if p.mode == ParMode.EXPRESSION else str(p.val)
		except Exception:
			continue
		if '/project' in t or ':/' in t or ':' + chr(92) in t:
			bad.append((o.path, p.name, t))
print('{}: rutas absolutas: {}'.format(TAG, bad if bad else 'ninguna'))

comp.showCustomOnly = True
comp.par.opviewer = './null_out'
print('{}: hecho'.format(TAG))
