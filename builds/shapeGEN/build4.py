# shapeGEN — build4: preparación para exportar
# Ejecutar DENTRO del COMP al final (build1 → build2 → build3 → build4). Idempotente.
#
#   - borra DATs acoplados sin uso; coloca los build* y comprueba solapes
#   - arranque limpio: cada par vuelve al default del build (círculo relleno, sin ecos, copias ni Modulate)
#   - default = valor actual (salvo pulsos, solo lectura y expresiones) + defaults fijos
#   - página About, solo páginas propias
#   - storage, golpes, cambio de figura, reloj y caché de contornos a cero
# Exportar desde una COPIA (nunca desde la instancia del autor: la devuelve a cero), sin entradas.
# Después, la firma (tools/sign_tox.py): este build rehace About y la borraría.

comp = me.parent()
VERSION = '1.0.0'
TAG = 'build4'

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
			o.name.endswith(('_pixel', '_pixel1', '_vertex', '_compute', '_callbacks')):
		print('{}: borro {}'.format(TAG, o.name))
		o.destroy()

for i, n in enumerate(('build1', 'build2', 'build3', 'build4')):
	b = comp.op(n)
	if b is not None:
		b.nodeX, b.nodeY = -175 + i * 175, -450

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
						 ('Module', 'Module', 'shapeGEN · Módulo 63 · GEN'),
						 ('Docs', 'Docs', 'docs/modulos/shapeGEN_documentacion.md')):
	p = pg.appendStr(name, label=label)[0]
	p.default = p.val = val
	p.readOnly = True
order = ['Shape', 'Fill', 'Stroke', 'Echo', 'Repeat', 'Motion', 'Change', 'Tempo', 'Audio', 'Modulate', 'Output', 'About']
have = [x.name for x in comp.customPages]
comp.sortCustomPages(*([n for n in order if n in have] + [n for n in have if n not in order]))

# arranque limpio (decisión del autor): fuera los ajustes de la copia
for pg in comp.customPages:
	if pg.name == 'About':
		continue
	for p in pg.pars:
		if p.style not in ('Pulse', 'Momentary', 'Sequence', 'Header') and not p.readOnly and p.mode == ParMode.CONSTANT:
			p.val = p.default

# defaults fijos: en frío sin audio (Audio Off, como toda la librería); Project como el resto de módulos de imagen
FIXED = {'Audio': False, 'Audioctrl': '', 'Outres': 'project'}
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
print('{}: defaults actualizados: {}'.format(TAG, len(changed)))
print('{}: defaults fijos: {}'.format(TAG, FIXED))

# estado: golpes, cambio de figura, relojes, caché de contornos
for k in list(comp.storage.keys()):
	comp.unstore(k)
comp.op('hit').par.const0value = 0.0
comp.op('audiomod').module.STATE.pop(comp.path, None)
comp.op('util').module.STATE.pop(comp.path, None)
try:
	comp.par.Hits.val = 0
except Exception:
	pass
chg = comp.op('chg')
for i in range(5):
	getattr(chg.par, 'const%dvalue' % i).val = 0
comp.op('beat_speed').par.resetpulse.pulse()
comp.op('audiomod').module.route(comp)         # sin slots: las expresiones leen el par
comp.op('util').module.refresh(comp)          # anim_exec encendido solo si los valores lo piden
comp.op('geo_script').module.CACHE.clear()
comp.op('geo').cook(force=True)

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
comp.par.opviewer = './out1'
print('{}: hecho'.format(TAG))
