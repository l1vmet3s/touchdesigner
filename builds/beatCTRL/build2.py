# beatCTRL — build2: preparación para exportar (fase 3)
# Ejecutar DENTRO del COMP (Text DAT build2 → Run Script) después de build1. Idempotente.
#
#   - borra DATs acoplados sin uso y comprueba solapes
#   - default = valor actual (salvo pulsos y solo lectura)
#   - página About, solo páginas propias, estado limpio (count a 0, beats a 0, sin storage)

comp = me.parent()
VERSION = '1.0.0'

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
		b.nodeX, b.nodeY = -400 + i * 200, 600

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
                         ('Module', 'Module', 'beatCTRL · Módulo 23 · CTRL'),
                         ('Replaces', 'Replaces', 'Beat, RandomNum, RandomNumFloat'),
                         ('Docs', 'Docs', 'docs/modulos/beatCTRL_documentacion.md')):
	p = pg.appendStr(name, label=label)[0]
	p.default = p.val = val
	p.readOnly = True
order = ['Clock', 'Shape', 'Random', 'View', 'About']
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

# defaults de requisito (el autor): 1 beat y una sola salida Random, aunque al exportar se esté
# usando otra cosa. Al guardar el .tox también se ponen como valor (ver export en diseno.md).
FIXED = {'Every': '1', 'Randchannels': 1}
for name, v in FIXED.items():
	getattr(comp.par, name).default = v
print('build2: defaults fijos:', FIXED)

for k in list(comp.storage.keys()):
	comp.unstore(k)                             # count, aleatorios, origen de fase, taps
try:
	comp.op('beat_speed').par.resetpulse.pulse()
	comp.op('util').module.configure(comp)
except Exception as e:
	print('build2: AVISO, estado limpio:', e)
comp.showCustomOnly = True
print('build2: hecho')
