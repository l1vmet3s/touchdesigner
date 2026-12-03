# pulsesyncCTRL — build3: preparación para exportar
# Ejecutar DENTRO del COMP (Text DAT build3 → Run Script) después de build1 y build2. Idempotente.
#
#   - borra DATs acoplados sin uso y comprueba solapes
#   - default = valor actual (salvo pulsos y solo lectura)
#   - página About, solo páginas propias, estado limpio (sin el último BPM recibido)

comp = me.parent()
VERSION = '1.0.1'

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
	if o.isDAT and o.dock is not None and o.path not in refs and o.name.endswith(('_pixel', '_pixel1', '_callbacks')):
		print('build3: borro', o.name)
		o.destroy()

for i, n in enumerate(('build1', 'build2', 'build3')):
	b = comp.op(n)
	if b is not None:
		b.nodeX, b.nodeY = -400 + i * 200, 600

vis = [o for o in comp.children if o.dock is None or getattr(o.dock, 'showDocked', True)]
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
                         ('Module', 'Module', 'pulsesyncCTRL · Módulo 25 · CTRL'),
                         ('Replaces', 'Replaces', 'Sync_BPM_Pulse'),
                         ('Docs', 'Docs', 'docs/modulos/pulsesyncCTRL_documentacion.md')):
	p = pg.appendStr(name, label=label)[0]
	p.default = p.val = val
	p.readOnly = True
order = ['Pulse', 'Tempo', 'Phase', 'View', 'About']
try:
	comp.sortCustomPages(*[n for n in order if n in [pg.name for pg in comp.customPages]])
except Exception as e:
	print('build3: AVISO, no pude ordenar páginas:', e)

changed = []
for pg in comp.customPages:
	for p in pg.pars:
		if p.style in ('Pulse', 'Momentary') or p.readOnly or p.mode != ParMode.CONSTANT:
			continue
		if p.default != p.val:
			p.default = p.val
			changed.append(p.name)
print('build3: defaults actualizados:', changed if changed else 'ninguno')

# estado limpio: sin el último mensaje (el .tox carga en "No signal" hasta que llegue uno)
for k in list(comp.storage.keys()):
	comp.unstore(k)
st = comp.op('state')
for i in range(st.numChans):
	setattr(st.par, 'const%dvalue' % i, 0.0)
d = comp.op('disp')
for i in range(3):
	setattr(d.par, 'const%dvalue' % i, 0.0)
comp.showCustomOnly = True
print('build3: hecho')
