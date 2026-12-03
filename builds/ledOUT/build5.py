# ledOUT — build5: preparación para exportar (1.1.0)
# Ejecutar DENTRO del COMP al final (build1 → build2 → build3 → build4 → build5), en una COPIA montada de cero y
# en otra llamada distinta de la que la monta (el onCreate del Execute DAT corre en la misma llamada, #433). Idempotente.
#
#   - la lista de tiras es de la instalación: sale con una sola tira de ejemplo (U0, dirección 1, 60 píxeles RGB);
#     la de cada sala se guarda y se carga con Save / Load Setup
#   - default = valor actual (los copiados de la instancia validada del autor) + FIXED: Send Off (no manda nada al
#     cargar), Audio Off, Test Off, Override Off, Blackout Off, Interface vacía (las IPs son de cada máquina),
#     carpeta y nombre de setup vacíos, menú Load Setup sin archivos
#   - estado limpio: sin storage, tabla de rutas vacía, textos de estado a cero, errores de script borrados
#   - comprueba DATs acoplados sin uso, solapes de nodos y rutas absolutas

comp = me.parent()
VERSION = '1.1.1'
FIXED = {'Send': False, 'Audio': False, 'Test': 'off', 'Ovmode': 'off', 'Blackout': False, 'Interface': '',
		 'Setupfolder': '', 'Setupname': '', 'Setupload': 'pick'}
SF = ('name', 'enable', 'ip', 'universe', 'address', 'channels', 'order', 'pattern', 'offset', 'reverse',
	  'brightness', 'override')
STRIP0 = {'name': '', 'enable': True, 'ip': '', 'universe': 0, 'address': 1, 'channels': 180, 'order': 'rgb',
		  'pattern': 'a', 'offset': 0.0, 'reverse': False, 'brightness': 1.0, 'override': True}

# nada enviando mientras se prepara
comp.par.Send = False
comp.op('dmx_out').par.active = False

# una sola tira de ejemplo
comp.seq.Strip.numBlocks = 1
for f in SF:
	getattr(comp.par, 'Strip0' + f).val = STRIP0[f]

# DATs acoplados sin uso (los que crean el Script CHOP / TOP, el GLSL TOP y el DMX Out al crearse)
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
KEEP = ('tile_draw_pixel', 'route')
for o in list(comp.findChildren(depth=None)):
	if o.isDAT and o.dock is not None and o.path not in refs and o.name not in KEEP \
			and o.name.endswith(('_pixel', '_vertex', '_info', '_callbacks', '_compute', '_routingtable', '_pixel1')):
		print('build5: borro', o.path)
		o.destroy()

BUILDS = ('build1', 'build2', 'build3', 'build4', 'build5')
for i, n in enumerate(BUILDS):
	b = comp.op(n)
	if b is not None:
		b.nodeX, b.nodeY = -900 + i * 175, 650

vis = [o for o in comp.children if o.dock is None]
over = []
for i, a in enumerate(vis):
	for b in vis[i + 1:]:
		if a.nodeX < b.nodeX + b.nodeWidth and b.nodeX < a.nodeX + a.nodeWidth and \
				a.nodeY < b.nodeY + b.nodeHeight and b.nodeY < a.nodeY + a.nodeHeight:
			over.append((a.name, b.name))
print('build5: solapes visibles:', over if over else 'ninguno')

def ro(name, val):
	p = getattr(comp.par, name)
	p.readOnly = False
	p.default = p.val = val
	p.readOnly = True

ro('Version', VERSION)
for n, v in (('Status', 'Off'), ('Ovstate', 'Off'), ('Setupstate', ''), ('Tempo', ''), ('Hits', 0)):
	ro(n, v)
if comp.op('hit') is not None:
	comp.op('hit').par.const0value = 0
if comp.op('audiomod') is not None:
	comp.op('audiomod').module.STATE.pop(comp.path, None)

# el menú de Load Setup solo con "Load…": se rellena al cargar con la carpeta de cada máquina
sl = comp.par.Setupload
sl.menuNames = ['pick']
sl.menuLabels = ['Load' + chr(8230)]

changed = []
for pg in comp.customPages:
	for p in pg.pars:
		if p.style in ('Pulse', 'Momentary', 'Header', 'Sequence') or p.readOnly or p.mode != ParMode.CONSTANT:
			continue
		if p.name in FIXED:
			p.val = FIXED[p.name]
		if p.default != p.val:
			p.default = p.val
			changed.append(p.name)
print('build5: defaults actualizados:', changed if changed else 'ninguno')
expr = [p.name for p in comp.customPars if p.mode != ParMode.CONSTANT and not p.readOnly]
print('build5: pars en expresión (no viajan):', expr if expr else 'ninguno')

# estado limpio
m = comp.op('util').module
m.STATE.pop(comp.path, None)
for o in [comp] + list(comp.findChildren(depth=None)):
	for k in list(o.storage.keys()):
		o.unstore(k)
rt = comp.op('route')
rt.clear()
rt.appendRow(['channel', 'net', 'subnet', 'universe', 'netaddress'])
sp = comp.op('tile_spec')
sp.clear()
sp.appendRow(['x', 'y', 'text'])
comp.op('tick').par.const0value = 0
st_ = comp.op('state')
for i in range(6):
	getattr(st_.par, 'const%dvalue' % i).val = 0
comp.par.opviewer = './null_tile'
comp.showCustomOnly = True
comp.clearScriptErrors(recurse=True)

# sin rutas absolutas ni nombres de la máquina
bad = []
for o in [comp] + list(comp.findChildren(depth=None)):
	for p in o.pars():
		for s in (p.expr if p.mode == ParMode.EXPRESSION else None, p.val if isinstance(p.val, str) else None):
			if s and ('/project1' in s or 'test_box' in s or ':/' in s or ':' + chr(92) in s):
				bad.append((o.path, p.name, s[:60]))
	if o.isDAT and o.name not in BUILDS + ('audiomod',) and hasattr(o, 'text'):   # audiomod: comentarios
		try:
			if '/project1' in o.text or 'test_box' in o.text:
				bad.append((o.path, 'text', ''))
		except Exception:
			pass
print('build5: rutas absolutas:', bad if bad else 'ninguna')
print('build5: hecho (v%s)' % VERSION)
