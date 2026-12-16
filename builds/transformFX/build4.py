# transformFX — build4: preparación para exportar
# Ejecutar DENTRO de una COPIA sin entradas, después de build1 → build2 → build3 → build5. Idempotente.
#
#   - borra DATs acoplados sin uso; coloca los build* y comprueba solapes
#   - default = valor actual (salvo pulsos, solo lectura y expresiones) + defaults fijos
#   - poses vacías, storage, punch, reloj y bucle de motion blur a cero
#   - solo páginas propias, tile en out1
# Después, la firma (tools/sign_tox.py).

comp = me.parent()
TAG = 'build4'

if any(c.connections for c in comp.inputConnectors):
	raise Exception('build4: ejecuta en una copia sin entradas')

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
	if o.isDAT and o.dock is not None and o.path not in refs and \
			o.name.endswith(('_pixel', '_pixel1', '_vertex', '_compute')):
		print('{}: borro {}'.format(TAG, o.name))
		o.destroy()

for i, n in enumerate(('build1', 'build2', 'build3', 'build5', 'build4')):
	b = comp.op(n)
	if b is not None:
		b.nodeX, b.nodeY = -950, 600 - i * 150
vis = [o for o in comp.children if o.dock is None]
over = []
for i, a in enumerate(vis):
	for b in vis[i + 1:]:
		if a.nodeX < b.nodeX + b.nodeWidth and b.nodeX < a.nodeX + a.nodeWidth and \
				a.nodeY < b.nodeY + b.nodeHeight and b.nodeY < a.nodeY + a.nodeHeight:
			over.append((a.name, b.name))
print('{}: solapes visibles: {}'.format(TAG, over if over else 'ninguno'))

about = next(p for p in comp.customPages if p.name == 'About')
for name, label, val in (('Module', 'Module', 'transformFX · Módulo 64 · FX'),
						 ('Docs', 'Docs', 'docs/modulos/transformFX_documentacion.md')):
	p = getattr(comp.par, name, None)
	if p is None:
		p = about.appendStr(name, label=label)[0]
	p.readOnly = False
	p.default = p.val = val
	p.readOnly = True

# defaults fijos: en frío sin audio, efecto entero y resolución del proyecto
FIXED = {'Audio': False, 'Audioctrl': '', 'Bypass': False, 'Drywet': 1.0, 'Outres': 'project', 'Posestore': False}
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
			print('{}: AVISO, {} en modo {} (queda con su default {!r})'.format(TAG, p.name, p.mode, p.default))
			continue
		if p.default != p.val:
			p.default = p.val
			changed.append(p.name)
print('{}: defaults actualizados: {}'.format(TAG, changed))
print('{}: defaults fijos: {}'.format(TAG, FIXED))

# estado: poses, punch, relojes, golpes, bucle del motion blur
t = comp.op('pose_table')
for i in range(t.numRows):
	t[i, 1] = ''
ch = comp.op('choreo').module
ch.STATE.pop(comp.path, None)
ch.status(comp)
st = comp.op('punch_state')
for i in range(3):
	setattr(st.par, 'const%dvalue' % i, 0)
for k in list(comp.storage.keys()):
	comp.unstore(k)
comp.op('audiomod').module.STATE.pop(comp.path, None)
try:
	comp.par.Hits.val = 0
except Exception:
	pass
comp.op('beat_speed').par.resetpulse.pulse()
comp.op('blur_fb').par.resetpulse.pulse()

# sin rutas absolutas ni referencias de fuera
bad = []
for o in [comp] + list(comp.findChildren(depth=None)):
	for p in o.pars():
		try:
			v = p.expr if p.mode == ParMode.EXPRESSION else str(p.val)
		except Exception:
			continue
		if '/project' in v or ':/' in v or ':' + chr(92) in v:
			bad.append((o.path, p.name, v))
print('{}: rutas absolutas: {}'.format(TAG, bad if bad else 'ninguna'))

comp.showCustomOnly = True
comp.par.opviewer = './out1'
print('{}: hecho'.format(TAG))
