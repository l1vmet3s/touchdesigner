# readGEN — build6: preparación para exportar
# Ejecutar DENTRO de una COPIA de la instancia del autor, sin entradas, al final (build1 → … → build5 → build7 → build8 → build6). Idempotente.
#
#   - borra los Info DATs y los DATs acoplados sin uso; coloca los build* y comprueba solapes
#   - default = valor actual (salvo pulsos, solo lectura y expresiones) + defaults fijos
#   - página About (Version, Module, Docs), solo páginas propias
#   - storage, golpes, animación y cámara a cero
# Después, la firma (tools/sign_tox.py): este build rehace About y la borraría.

comp = me.parent()
VERSION = '1.2.1'
TAG = 'build6'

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

for i, n in enumerate(('build1', 'build2', 'build3', 'build4', 'build5', 'build6', 'build7', 'build8', 'build9')):
	b = comp.op(n)
	if b is not None:
		b.nodeX, b.nodeY = -1300, 1100 - i * 150

cm = comp.op('camera')
if cm is not None:
	cm.nodeX, cm.nodeY = -1125, 1100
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
						 ('Module', 'Module', 'readGEN · Módulo 67 · GEN'),
						 ('Docs', 'Docs', 'docs/modulos/readGEN_documentacion.md')):
	p = pg.appendStr(name, label=label)[0]
	p.default = p.val = val
	p.readOnly = True
order = ['Text', 'Layout', 'Style', 'Highlight', 'Coverage', 'Camera', 'Animate', 'Trigger', 'Audio', 'Output', 'About']
have = [x.name for x in comp.customPages]
try:
	comp.sortCustomPages(*([n for n in order if n in have] + [n for n in have if n not in order]))
except Exception as e:
	print('{}: AVISO, no pude ordenar páginas: {}'.format(TAG, e))

# defaults fijos: fuente que hay en cualquier ordenador (Arial Bold, como typeGEN), sin audio (Audio Off, como toda la librería), vista y cámara neutras, nada animándose
FIXED = {'Font': 'Arial', 'Typeface': 'Bold', 'Fontfile': '', 'Audio': False, 'Cammode': 'manual', 'Camauto': False, 'Camaudio': False, 'Audiotrig': False, 'Beattrig': False,
		 'Viewzoom': 1.0, 'Viewx': 0.5, 'Viewy': 0.5,
		 'Covon': False, 'Coverage': 0.5, 'Covkeep': True, 'Covorder': 'random', 'Covseed': 1, 'Covsoft': 0.1, 'Covbeat': False, 'Covevery': '4', 'Covaudio': False, 'Breakpause': False}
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
print('{}: defaults actualizados: {}'.format(TAG, len(changed)))
print('{}: defaults fijos: {}'.format(TAG, FIXED))

# estado: storage, golpes, animación y cámara
for k in list(comp.storage.keys()):
	comp.unstore(k)
comp.op('hit').par.const0value = 0.0
try:
	comp.op('audiomod').module.STATE.pop(comp.path, None)
except Exception:
	pass
try:
	comp.par.Hits.val = 0
except Exception:
	pass
comp.op('util').module.init(comp)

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
