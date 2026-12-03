# videoinGEN — build4: preparación para exportar (1.0.0)
# Ejecutar DENTRO del COMP al final (build1 → build2 → build3 → build4), en una COPIA montada de cero, y GUARDAR EN LA
# MISMA LLAMADA (si pasa un frame, el Execute vuelve a escanear y rellena los menús con las fuentes de esta máquina).
# build4 en una llamada APARTE de la que crea el COMP: el onCreate del Execute recién creado se dispara dentro de esa
# llamada y escanea después (la tabla sources salía con los dispositivos de esta máquina). Lo comprueba al final.
#
#   - borra DATs acoplados sin uso; coloca los build* y comprueba solapes
#   - default = valor actual (los de la instancia validada del autor) + FIXED: Source = None (las fuentes son de cada
#     máquina), Signal Format = Auto
#   - estado limpio: entradas apagadas y sin nombre, menús Source / Signal Format vacíos (se rellenan al cargar),
#     tablas vacías, sin storage, Status "No source", errores de script borrados

comp = me.parent()
VERSION = '1.0.0'
FIXED = {'Source': 'none', 'Format': 'auto'}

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
KEEP = ('fit_shader', 'tile_shader')
for o in list(comp.findChildren(depth=None)):
	if o.isDAT and o.dock is not None and o.path not in refs and o.name not in KEEP \
			and o.name.endswith(('_pixel', '_pixel1', '_vertex', '_info', '_callbacks', '_compute')):
		print('build4: borro', o.path)
		o.destroy()

for i, n in enumerate(('build1', 'build2', 'build3', 'build4')):
	b = comp.op(n)
	if b is not None:
		b.nodeX, b.nodeY = -700 + i * 175, -900

vis = [o for o in comp.children if o.dock is None]
over = []
for i, a in enumerate(vis):
	for b in vis[i + 1:]:
		if a.nodeX < b.nodeX + b.nodeWidth and b.nodeX < a.nodeX + a.nodeWidth and \
				a.nodeY < b.nodeY + b.nodeHeight and b.nodeY < a.nodeY + a.nodeHeight:
			over.append((a.name, b.name))
print('build4: solapes visibles:', over if over else 'ninguno')

def ro(name, val):
	p = getattr(comp.par, name)
	p.readOnly = False
	p.default = p.val = val
	p.readOnly = True

ro('Version', VERSION)
ro('Status', 'No source')
ro('Sourceinfo', '')

# menús dinámicos: solo lo portable (util.sync_menu / sync_format los rellenan al cargar)
comp.par.Source.menuNames, comp.par.Source.menuLabels = ['none'], ['None']
comp.par.Format.menuNames, comp.par.Format.menuLabels = ['auto'], ['Auto (best)']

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

# entradas apagadas y sin nada de esta máquina
for name in ('dev_in', 'scan_dev'):
	d = comp.op(name)
	d.par.active = False
	d.par.device.val = d.par.device.default
	d.par.signalformat.val = d.par.signalformat.default
	d.par.driver = 'directshow'
nd = comp.op('ndi_in')
nd.par.active = False
nd.par.name = ''
comp.op('sp_in').par.sendername = ''
comp.op('src').par.index = 3
comp.op('outmode').par.const0value = 2
sc = comp.op('state')
for i in range(7):
	getattr(sc.par, 'const%dvalue' % i).val = 0
for i in range(3):
	getattr(comp.op('tile_badge').par, 'const%dvalue' % i).val = 0
comp.op('hold').par.resetpulse.pulse()
for t in ('sources', 'tile_spec'):
	d = comp.op(t)
	d.clear()
	d.appendRow(['type', 'key', 'internal'] if t == 'sources' else ['x', 'y', 'text'])

# estado limpio
m = comp.op('util').module
m.STATE.pop(comp.path, None)
m.TEXT_W.clear()
for o in [comp] + list(comp.findChildren(depth=None)):
	for k in list(o.storage.keys()):
		o.unstore(k)
comp.par.opviewer = './null_tile'
comp.showCustomOnly = True
comp.clearScriptErrors(recurse=True)

# sin rutas absolutas del proyecto ni nombres de dispositivos de esta máquina
bad = []
for o in [comp] + list(comp.findChildren(depth=None)):
	for p in o.pars():
		for s in (p.expr if p.mode == ParMode.EXPRESSION else None, p.val if isinstance(p.val, str) else None):
			if s and ('/project1' in s or 'test_box' in s or ':/' in s or '|||' in s):
				bad.append((o.path, p.name, s[:60]))
	if o.isDAT and o.name not in ('build1', 'build2', 'build3', 'build4') and hasattr(o, 'text'):
		try:
			if '/project1' in o.text or 'test_box' in o.text or '|||' in o.text:
				bad.append((o.path, 'text', ''))
		except Exception:
			pass
print('build4: rutas absolutas / dispositivos:', bad if bad else 'ninguno')
print('build4: hecho')
