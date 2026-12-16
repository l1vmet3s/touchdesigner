# shapemaskFX — build3: preparación para exportar
# Ejecutar DENTRO del COMP al final (build1 → build2 → build3). Idempotente.
# Exportar desde una COPIA sin entradas (nunca desde la instancia del autor). Después, la firma (tools/sign_tox.py).
#
#   - borra DATs acoplados sin uso; coloca los build* y comprueba solapes
#   - default = valor actual (salvo pulsos, solo lectura y expresiones) + defaults fijos
#   - storage, golpes, cambio de figura, reloj y caché de contornos a cero
#   - comprueba rutas absolutas y que todos los pars se evalúan

comp = me.parent()
TAG = 'build3'

for o in list(comp.findChildren(depth=None)):
	if o.isDAT and o.dock is not None and o.name.endswith(('_pixel', '_pixel1', '_vertex', '_compute', '_callbacks')):
		print('{}: borro {}'.format(TAG, o.name))
		o.destroy()

for i, n in enumerate(('build1', 'build2', 'build3')):
	b = comp.op(n)
	if b is not None:
		b.nodeX, b.nodeY = -525 + i * 175, -450

vis = [o for o in comp.children if o.dock is None]
over = []
for i, a in enumerate(vis):
	for b in vis[i + 1:]:
		if a.nodeX < b.nodeX + b.nodeWidth and b.nodeX < a.nodeX + a.nodeWidth and \
				a.nodeY < b.nodeY + b.nodeHeight and b.nodeY < a.nodeY + a.nodeHeight:
			over.append((a.name, b.name))
print('{}: solapes visibles: {}'.format(TAG, over if over else 'ninguno'))

# defaults fijos: en frío sin audio ni bypass y con el efecto entero
FIXED = {'Audio': False, 'Audioctrl': '', 'Bypass': False, 'Drywet': 1.0}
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

# estado: golpes, cambio de figura, relojes, caché de contornos
for k in list(comp.storage.keys()):
	comp.unstore(k)
comp.op('hit').par.const0value = 0.0
comp.op('audiomod').module.STATE.pop(comp.path, None)
comp.op('util').module.STATE.pop(comp.path, None)
comp.op('chg').par.const0value = 0
comp.op('beat_speed').par.resetpulse.pulse()
comp.op('audiomod').module.route(comp)
comp.op('util').module.refresh(comp)
comp.op('geo_script').module.CACHE.clear()
comp.op('geo').cook(force=True)

bad, fail = [], []
for o in [comp] + list(comp.findChildren(depth=None)):
	for p in o.pars():
		try:
			p.eval()
			t = p.expr if p.mode == ParMode.EXPRESSION else str(p.val)
		except Exception as e:
			fail.append((o.path, p.name, str(e)))
			continue
		if '/project' in t or ':/' in t or ':' + chr(92) in t:
			bad.append((o.path, p.name, t))
print('{}: rutas absolutas: {}'.format(TAG, bad if bad else 'ninguna'))
print('{}: pars que fallan: {}'.format(TAG, fail if fail else 'ninguno'))

comp.showCustomOnly = True
comp.par.opviewer = './out1'
print('{}: hecho'.format(TAG))
