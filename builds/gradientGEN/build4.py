# gradientGEN — build4: preparación para exportar (1.0.0)
# Ejecutar DENTRO del COMP al final (build1 → build2 → build3 → build4), en una COPIA sin entradas. Idempotente.
#
#   - borra DATs acoplados sin uso; coloca los build* y comprueba solapes
#   - default = valor actual (los valores con los que el autor validó el módulo) + FIXED (Audio off, menú Palette en
#     Load…, carpeta y nombre de paleta vacíos)
#   - estado limpio: storage, estado del util y contadores de golpes a 0; menú Palette solo con las de fábrica

comp = me.parent()
VERSION = '1.1.1'
FIXED = {'Audio': False, 'Palette': 'pick', 'Palettefolder': '', 'Palettename': ''}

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
KEEP = ('grad_glsl_shader', 'tile_shader')
for o in list(comp.findChildren(depth=None)):
	if o.isDAT and o.dock is not None and o.path not in refs and o.name not in KEEP \
			and o.name.endswith(('_pixel', '_vertex', '_info', '_callbacks', '_compute')):
		print('build4: borro', o.path)
		o.destroy()

for i, n in enumerate(('build1', 'build2', 'build3', 'build4')):
	b = comp.op(n)
	if b is not None:
		b.nodeX, b.nodeY = -600 + i * 175, 800

vis = [o for o in comp.children if o.dock is None]
over = []
for i, a in enumerate(vis):
	for b in vis[i + 1:]:
		if a.nodeX < b.nodeX + b.nodeWidth and b.nodeX < a.nodeX + a.nodeWidth and \
				a.nodeY < b.nodeY + b.nodeHeight and b.nodeY < a.nodeY + a.nodeHeight:
			over.append((a.name, b.name))
print('build4: solapes visibles:', over if over else 'ninguno')

p = comp.par.Version
p.readOnly = False
p.default = p.val = VERSION
p.readOnly = True
p = comp.par.Paletteinfo
p.readOnly = False
p.default = p.val = ''
p.readOnly = True

u = comp.op('util').module
u.PST.pop(comp.path, None)
u.STATE.pop(comp.path, None)
p = comp.par.Palette
p.menuNames = ['pick'] + [n for n, _, _, _ in u.PALETTES]
p.menuLabels = ['Load Palette…'] + [l for _, l, _, _ in u.PALETTES]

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
print('build4: defaults actualizados:', changed if changed else 'ninguno')

for o in [comp] + list(comp.findChildren(depth=None)):
	for k in list(o.storage.keys()):
		o.unstore(k)
comp.op('hit').par.const0value = 0                  # nº de golpes (audiomod)
comp.op('audiomod').module.STATE.pop(comp.path, None)
h = comp.op('gg_hit')
h.par.const0value = 0
h.par.const1value = 0
h.par.const2value = -1e6
for n in ('Hits',):
	q = getattr(comp.par, n)
	q.readOnly = False
	q.val = 0
	q.readOnly = True
comp.par.opviewer = './null_tile'
comp.showCustomOnly = True
comp.op('params').cook(force=True)
print('build4: hecho')
