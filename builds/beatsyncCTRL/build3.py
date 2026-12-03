# beatsyncCTRL — build3: preparación para exportar (1.1.0)
# Ejecutar DENTRO del COMP al final (build1 → build2 → build_link → build3), en una COPIA sin entradas. Idempotente.
#
#   - borra DATs acoplados sin uso; coloca los build* y comprueba solapes
#   - default = valor actual (los de la instancia validada del autor) + FIXED (Active On, Lock Off: al cargar debe
#     escuchar y seguir el tempo, no quedarse congelado; Link Off y Link Library Folder vacía: la librería de
#     Link no viaja en el .tox, así que carga sin depender de ella)
#   - estado limpio: memoria del util (incluido el peer de Link), Constant CHOPs de estado, tile y storage a cero

comp = me.parent()
VERSION = '1.1.0'
FIXED = {'Active': True, 'Lock': False, 'Link': False, 'Linklib': ''}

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
KEEP = ('panel_shader',)
for o in list(comp.findChildren(depth=None)):
	if o.isDAT and o.dock is not None and o.path not in refs and o.name not in KEEP \
			and o.name.endswith(('_pixel', '_vertex', '_info', '_callbacks', '_compute')):
		print('build3: borro', o.path)
		o.destroy()

for i, n in enumerate(('build1', 'build2', 'build_link', 'build3')):
	b = comp.op(n)
	if b is not None:
		b.nodeX, b.nodeY = -700 + i * 175, 800

vis = [o for o in comp.children if o.dock is None]
over = []
for i, a in enumerate(vis):
	for b in vis[i + 1:]:
		if a.nodeX < b.nodeX + b.nodeWidth and b.nodeX < a.nodeX + a.nodeWidth and \
				a.nodeY < b.nodeY + b.nodeHeight and b.nodeY < a.nodeY + a.nodeHeight:
			over.append((a.name, b.name))
print('build3: solapes visibles:', over if over else 'ninguno')

p = comp.par.Version
p.readOnly = False
p.default = p.val = VERSION
p.readOnly = True

changed = []
for pg in comp.customPages:
	for p in pg.pars:
		if p.style in ('Pulse', 'Momentary', 'Header') or p.readOnly or p.mode != ParMode.CONSTANT:
			continue
		if p.name in FIXED:
			p.val = FIXED[p.name]
		if p.default != p.val:
			p.default = p.val
			changed.append(p.name)
print('build3: defaults actualizados:', changed if changed else 'ninguno')

# estado limpio
u = comp.op('util').module
if hasattr(u, 'link_sync'):                       # build_link: cierra el peer de Link (Link = Off) y borra su memoria
	u.link_sync(comp)
	u.LNK.pop(comp.path, None)
u.MEM.pop(comp.path, None)
for name in ('state', 'state2', 'disp'):
	s = comp.op(name)
	if s is None:
		continue
	k = 0
	while getattr(s.par, 'const%dname' % k, None) is not None:
		cname = getattr(s.par, 'const%dname' % k).eval()
		getattr(s.par, 'const%dvalue' % k).val = 1.0 if cname == 'mult' else 0.0     # ×1 = sin corrección
		k += 1
for o in [comp] + list(comp.findChildren(depth=None)):
	for key in list(o.storage.keys()):
		o.unstore(key)
u.refresh_state(comp)                             # estado real (sin cable: NO AUDIO), no OFF en el tile
for key in list(comp.storage.keys()):
	comp.unstore(key)
comp.showCustomOnly = True
print('build3: hecho')
