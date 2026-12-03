# clipjumpGEN — build2: preparación para exportar (1.3.0)
# Ejecutar DENTRO del COMP (Text DAT build2 → Run Script) después de build1 y build3, en una COPIA. Idempotente.
#
#   - borra DATs acoplados sin uso y comprueba solapes
#   - copia LIMPIA (1.2.0): todos los parámetros a su default de los builds + FIXED (vídeo sin cambios de tamaño
#     ni movimiento, sin saltos, audio apagado); luego default = valor (Folder vacío por defecto)
#   - página About, solo páginas propias, estado limpio (sin archivos, storage vacío, azar a 0)

comp = me.parent()
VERSION = '1.3.1'
MAXL = 6

# lo que debe salir así en la copia exportada aunque los builds cambien de default
FIXED = {'Fit': 'fitoutside', 'Scale': 1.0, 'Rotate': 0.0, 'Posx': 0.0, 'Posy': 0.0, 'Flipx': False, 'Flipy': False,
		 'Extend': 'zero', 'Spin': 0.0, 'Scrollx': 0.0, 'Scrolly': 0.0, 'Pulse': 0.0, 'Randrotate': 0.0,
		 'Randpos': 0.0, 'Randscale': 0.0, 'Randflip': False, 'Videoevery': '32', 'Jumpevery': 'off',
		 'Jumpmode': 'anywhere', 'Cliptrigger': 'beats', 'Jumptrigger': 'beats', 'Audio': False, 'Breakpause': False, 'Outputs': 1,
		 'Changemode': 'together', 'Jumpsync': 'together', 'Unique': True, 'Playspeed': 1.0}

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
	if o.isDAT and o.dock is not None and o.path not in refs and o.name.endswith(('_pixel', '_pixel1', '_callbacks', '_info')):
		print('build2: borro', o.name)
		o.destroy()
for owner in comp.children:
	try:
		if [d for d in comp.children if d.dock is owner]:
			owner.showDocked = False
	except Exception as e:
		print('build2: AVISO, showDocked:', e)

for i, n in enumerate(('build1', 'build2', 'build3')):
	b = comp.op(n)
	if b is not None:
		b.nodeX, b.nodeY = -400 + i * 200, 700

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
						 ('Module', 'Module', 'clipjumpGEN · Módulo 24 · GEN'),
						 ('Replaces', 'Replaces', 'clipmixer'),
						 ('Docs', 'Docs', 'docs/modulos/clipjumpGEN_documentacion.md')):
	p = pg.appendStr(name, label=label)[0]
	p.default = p.val = val
	p.readOnly = True
order = ['Media', 'Outputs', 'Trigger', 'Transform', 'Motion', 'Audio', 'Output', 'View', 'About']
try:
	comp.sortCustomPages(*[n for n in order if n in [pg.name for pg in comp.customPages]])
except Exception as e:
	print('build2: AVISO, no pude ordenar páginas:', e)

# copia limpia: todo a default, FIXED encima, y eso pasa a ser el default
PATHS = ('Folder',)                             # ruta: vacía por defecto (portabilidad)
changed = []
for pg in comp.customPages:
	for p in pg.pars:
		if p.style in ('Pulse', 'Momentary') or p.readOnly or p.mode != ParMode.CONSTANT:
			continue
		if p.name in PATHS:
			p.default = p.val = ''
			continue
		v = FIXED.get(p.name, p.default)
		if p.val != v:
			changed.append(p.name)
		p.val = v
		p.default = v
print('build2: valores llevados a la copia limpia:', changed if changed else 'ninguno')
missing = [n for n in FIXED if getattr(comp.par, n, None) is None]
if missing:
	print('build2: AVISO, FIXED sin parámetro:', missing)

for k in range(1, MAXL + 1):
	m = comp.op('movie' + ('' if k == 1 else str(k)))
	if m is not None and m.par.file.eval():
		m.par.file = ''
for k in list(comp.storage.keys()):
	comp.unstore(k)
try:
	comp.par.Current = ''
	comp.op('beat_speed').par.resetpulse.pulse()
	t = comp.op('rand_state')
	for r in range(1, t.numRows):
		for c in range(1, t.numCols):
			t[r, c] = 0
	comp.op('hit').par.const0value = 0
except Exception as e:
	print('build2: AVISO, estado limpio:', e)
comp.showCustomOnly = True
print('build2: hecho')
