# consoleCTRL — build4: preparación para exportar
# Ejecutar DENTRO del COMP al final (build1 → build2 → build3 → build5 → build6 → build7 → build4). Idempotente. Exportar desde una COPIA limpia.
#
#   - el .tox sale VACÍO: sin controles ni filas de información (la consola es de cada proyecto, no del módulo),
#     sin valores de instalación, sin archivo de persistencia ni estado
#   - todos los custom pars a su default; ventana cerrada (winop vacío); Learn apagado; menú Display solo Primary
#     (se rellena con los monitores de cada máquina al cargar / abrir)
#   - borra DATs acoplados sin uso, coloca los build* y comprueba solapes; página About; solo páginas propias

comp = me.parent()
VERSION = '1.2.0'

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
for o in list(comp.findChildren(depth=None)):
	if o.isDAT and o.dock is not None and o.path not in refs and \
			o.name.endswith(('_pixel1', '_vertex', '_callbacks', '_compute', '_info')):
		print('build4: borro', o.path)
		o.destroy()

for i, n in enumerate(('build1', 'build2', 'build3', 'build5', 'build6', 'build7', 'build4')):
	b = comp.op(n)
	if b is not None:
		b.nodeX, b.nodeY = -1250 + i * 175, 650

# ---- vaciar la consola y llevar todo a default
u = comp.op('util').module
w = comp.op('win')
if w.isOpen:
	w.par.winclose.pulse()
w.par.winop = ''
comp.par.Learn = False
u.set_learn(comp, False)
comp.seq.Ctl.numBlocks = 1                           # un bloque vacío = ninguna fila
u.set_ctl(comp, 0, dict(u.EMPTY))

for pg in list(comp.customPages):
	if pg.name == 'About':
		pg.destroy()
pg = comp.appendCustomPage('About')
for name, label, val in (('Version', 'Version', VERSION),
						 ('Module', 'Module', 'consoleCTRL · Módulo 48 · CTRL'),
						 ('Docs', 'Docs', 'docs/modulos/consoleCTRL_documentacion.md')):
	p = pg.appendStr(name, label=label)[0]
	p.default = p.val = val
	p.readOnly = True
try:
	comp.sortCustomPages(*[n for n in ('Console', 'Learn', 'Controls', 'Layout', 'Style', 'Window', 'Persist', 'About')
						   if n in [x.name for x in comp.customPages]])
except Exception as e:
	print('build4: AVISO, no pude ordenar páginas:', e)

changed = []
for pg in comp.customPages:
	for p in pg.pars:
		if p.style in ('Pulse', 'Momentary', 'Header', 'Sequence') or p.readOnly or p.sequenceBlock is not None:
			continue
		if p.mode != ParMode.CONSTANT:
			p.mode = ParMode.CONSTANT
		if p.val != p.default:
			changed.append(p.name)
			p.val = p.default
print('build4: a default:', changed if changed else 'ya estaban')
comp.par.Display.menuNames = ['primary']             # los monitores de esta máquina no viajan en el .tox
comp.par.Display.menuLabels = ['Primary display']
for n, v in (('Learnstatus', ''), ('Count', 0), ('Savefile', ''), ('Persiststatus', ''), ('Installinfo', '')):
	p = getattr(comp.par, n, None)
	if p is not None:
		p.val = v
comp.op('learn_watch').par.op = ''

u.STATE.pop(comp.path, None)
for o in [comp] + list(comp.findChildren(depth=None)):
	for k in list(o.storage.keys()):
		o.unstore(k)
u.rebuild(comp)                                      # título + "Empty console…"

vis = [o for o in comp.children if o.dock is None]
over = []
for i, a in enumerate(vis):
	for b in vis[i + 1:]:
		if a.nodeX < b.nodeX + b.nodeWidth and b.nodeX < a.nodeX + a.nodeWidth and \
				a.nodeY < b.nodeY + b.nodeHeight and b.nodeY < a.nodeY + a.nodeHeight:
			over.append((a.name, b.name))
print('build4: solapes visibles:', over if over else 'ninguno')

comp.par.opviewer = './ui'
comp.showCustomOnly = True
print('build4: hecho (%s)' % VERSION)
