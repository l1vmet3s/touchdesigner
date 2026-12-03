# perfmonCTRL — build3: preparación para exportar (1.0.0)
# Ejecutar DENTRO del COMP al final (build1 → build2 → build3), en una COPIA montada de cero, en una llamada APARTE de la
# que crea el COMP (su onCreate mide y rellena dentro de esa llamada, #433), y GUARDAR EN LA MISMA LLAMADA que build3.
#
#   - borra DATs acoplados sin uso; coloca los build* y comprueba solapes
#   - default = valor actual (los de la instancia validada del autor); sin FIXED (no abre nada ni toca el proyecto)
#   - estado limpio: valores y niveles a 0, historial vacío, textos del tile vacíos, Info vacía (nombre de la CPU / GPU de
#     esta máquina: se rellena al cargar), sin storage, errores de script borrados

comp = me.parent()
VERSION = '1.0.0'
FIXED = {}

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
KEEP = ('tile_shader', 'hist_callbacks')
for o in list(comp.findChildren(depth=None)):
	if o.isDAT and o.dock is not None and o.path not in refs and o.name not in KEEP \
			and o.name.endswith(('_pixel', '_pixel1', '_vertex', '_info', '_callbacks', '_compute')):
		print('build3: borro', o.path)
		o.destroy()

for i, n in enumerate(('build1', 'build2', 'build3')):
	b = comp.op(n)
	if b is not None:
		b.nodeX, b.nodeY = -700 + i * 175, -600

vis = [o for o in comp.children if o.dock is None]
over = []
for i, a in enumerate(vis):
	for b in vis[i + 1:]:
		if a.nodeX < b.nodeX + b.nodeWidth and b.nodeX < a.nodeX + a.nodeWidth and \
				a.nodeY < b.nodeY + b.nodeHeight and b.nodeY < a.nodeY + a.nodeHeight:
			over.append((a.name, b.name))
print('build3: solapes visibles:', over if over else 'ninguno')

def ro(name, val):
	p = getattr(comp.par, name)
	p.readOnly = False
	p.default = p.val = val
	p.readOnly = True

ro('Version', VERSION)
for n in ('Cpuname', 'Cores', 'Ramtotal', 'Gpuname', 'Gpustatus', 'Status'):
	ro(n, '')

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
for name, nb in (('vals', 17), ('levels', 4), ('tile_rows', 22), ('hist_tick', 1)):
	c = comp.op(name)
	for i in range(nb):
		getattr(c.par, 'const%dvalue' % i).val = 0
for t in ('tile_big', 'tile_small'):
	d = comp.op(t)
	d.clear()
	d.appendRow(['x', 'y', 'text'])
m = comp.op('util').module
m.STATE.pop(comp.path, None)
for o in [comp] + list(comp.findChildren(depth=None)):
	for k in list(o.storage.keys()):
		o.unstore(k)
comp.par.opviewer = './null_tile'
comp.showCustomOnly = True
comp.clearScriptErrors(recurse=True)

# sin rutas absolutas del proyecto ni datos de esta máquina
bad = []
mach = [s for s in ('i7-', 'RTX', 'GeForce', 'Intel(R)') if s]
for o in [comp] + list(comp.findChildren(depth=None)):
	for p in o.pars():
		for s in (p.expr if p.mode == ParMode.EXPRESSION else None, p.val if isinstance(p.val, str) else None):
			if s and ('/project1' in s or 'test_box' in s or ':/' in s or any(x in s for x in mach)):
				bad.append((o.path, p.name, s[:60]))
	if o.isDAT and o.name not in ('build1', 'build2', 'build3') and hasattr(o, 'text'):
		try:
			if '/project1' in o.text or 'test_box' in o.text or any(x in o.text for x in mach):
				bad.append((o.path, 'text', ''))
		except Exception:
			pass
print('build3: rutas absolutas / datos de la máquina:', bad if bad else 'ninguno')
print('build3: hecho')
