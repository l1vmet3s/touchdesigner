# videoOUT — build3: preparación para exportar (1.0.1)
# Ejecutar DENTRO del COMP al final (build1 → build2 → build3), en una COPIA sin entradas. Idempotente.
#
#   - cierra la ventana (si estuviera abierta), borra DATs acoplados sin uso; coloca los build* y comprueba solapes
#   - default = valor actual (los de la instancia validada del autor) + FIXED: NDI, Spout y Screen Off (no sacan nada al cargar);
#     Name vacío (= TD <módulo>); Display = Primary (los monitores son de cada máquina; el menú se rellena al cargar);
#     Always on Top Off (borderless + encima + sin Esc sería una ventana difícil de quitar)
#   - estado limpio: sin storage, estados a Off, menú de Display solo con Primary, errores de script borrados

comp = me.parent()
VERSION = '1.0.1'
FIXED = {'Ndi': False, 'Spout': False, 'Screen': False, 'Ndiname': '', 'Spoutname': '',
         'Screendisplay': 'primary', 'Screentop': False}

# nada abierto al exportar
if comp.par.Screen.eval():
	comp.par.Screen = False
w = comp.op('scr_win')
if w is not None and w.isOpen:
	w.par.winclose.pulse()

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
KEEP = ('alpha_shader', 'tile_led_shader')
for o in list(comp.findChildren(depth=None)):
	if o.isDAT and o.dock is not None and o.path not in refs and o.name not in KEEP \
			and o.name.endswith(('_pixel', '_vertex', '_info', '_callbacks', '_compute', '_grouptable')):
		print('build3: borro', o.path)
		o.destroy()

for i, n in enumerate(('build1', 'build2', 'build3')):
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
print('build3: solapes visibles:', over if over else 'ninguno')

def ro(name, val):
	p = getattr(comp.par, name)
	p.readOnly = False
	p.default = p.val = val
	p.readOnly = True

ro('Version', VERSION)
for n in ('Ndistate', 'Spoutstate', 'Screenstate'):
	ro(n, 'Off')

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

# el menú de Display solo con Primary: lo rellena util.sync_displays con los monitores de cada máquina al cargar
sd = comp.par.Screendisplay
sd.menuNames = ['primary']
sd.menuLabels = ['Primary display']

# estado limpio
m = comp.op('util').module
m.STATE.pop(comp.path, None)
for o in [comp] + list(comp.findChildren(depth=None)):
	for k in list(o.storage.keys()):
		o.unstore(k)
comp.par.opviewer = './null_tile'
comp.showCustomOnly = True
comp.clearScriptErrors(recurse=True)
m.sync(comp)

# sin rutas absolutas del proyecto
bad = []
for o in [comp] + list(comp.findChildren(depth=None)):
	for p in o.pars():
		for s in (p.expr if p.mode == ParMode.EXPRESSION else None, p.val if isinstance(p.val, str) else None):
			if s and ('/project1' in s or 'test_box' in s or ':/' in s):
				bad.append((o.path, p.name, s[:60]))
	if o.isDAT and o.name not in ('build1', 'build2', 'build3') and hasattr(o, 'text'):
		try:
			if '/project1' in o.text or 'test_box' in o.text:
				bad.append((o.path, 'text', ''))
		except Exception:
			pass
print('build3: rutas absolutas:', bad if bad else 'ninguna')
print('build3: hecho')
