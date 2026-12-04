# mapOUT — build3: preparación para exportar (1.0.0)
# Ejecutar DENTRO del COMP al final (build1 → build2 → build3), en una COPIA montada de cero, y guardar en la misma llamada: la lista
# de salas guardadas es de cada ordenador y se rellena al cargar. Nunca sobre la instancia de un montaje: borra sus slices.
#
#   - un solo slice a pantalla completa, todos los pars a su default (rejilla, líneas del ratón, guías y Test Card apagados)
#   - ventana cerrada y sin enganchar, pestaña Selected, sin deshacer storage vacío
#   - coloca los build*, comprueba solapes, expresiones sueltas y rutas absolutas

comp = me.parent()
VERSION = '1.0.0'
u = comp.op('util').module

for i in range(1, 4):
	b = comp.op('build%d' % i)
	if b is not None:
		b.nodeX, b.nodeY = -900, 400 - (i - 1) * 150

w = comp.op('win')
if w.isOpen:
	w.par.winclose.pulse()
w.par.winop = ''
comp.op('editor/params').par.pagescope = 'Selected'

comp.par.Lock = False
u.write_rows(comp, [u.blank('Slice 1')], 0)
p = comp.par.Setupload
p.menuNames, p.menuLabels = ['pick'], ['Load' + chr(8230)]
p.val = p.default = 'pick'
comp.par.Selname.default = 'Slice 1'
keep = ('Slice0name',)
changed = []
for p in comp.customPars:
	if p.style in ('Pulse', 'Momentary', 'Header', 'Sequence') or p.readOnly or p.name in keep:
		continue
	if p.mode != ParMode.CONSTANT:
		print('build3: AVISO, %s iba por expresión' % p.name)
		p.mode = ParMode.CONSTANT
	if p.val != p.default:
		changed.append(p.name)
		p.val = p.default
print('build3: a default:', changed if changed else 'ya estaban')
for n, v in (('Setupstate', ''), ('Version', VERSION)):
	p = comp.par[n]
	p.default = p.val = v

for n in range(3):
	comp.op('cursor').par['const%dvalue' % n] = 0
u.STATE.pop(comp.path, None)
for o in [comp] + list(comp.findChildren()):
	for k in list(o.storage.keys()):
		o.unstore(k)

vis = [o for o in comp.children if o.dock is None]
over = [(a.name, b.name) for i, a in enumerate(vis) for b in vis[i + 1:] if a.nodeX < b.nodeX + b.nodeWidth and b.nodeX < a.nodeX + a.nodeWidth
		and a.nodeY < b.nodeY + b.nodeHeight and b.nodeY < a.nodeY + a.nodeHeight]
print('build3: solapes visibles:', over if over else 'ninguno')
bad = []
for o in [comp] + list(comp.findChildren()):
	for p in o.pars():
		for s in (p.expr if p.mode == ParMode.EXPRESSION else None, p.val if isinstance(p.val, str) else None):
			if s and not s.startswith('http') and ('/project1' in s or 'test_box' in s or ':/' in s):
				bad.append((o.path, p.name, s[:60]))
	if o.isDAT and not o.name.startswith('build') and any(x in o.text for x in ('/project1', 'test_box', 'C:/Users')):
		bad.append((o.path, 'text'))
print('build3: rutas absolutas:', bad if bad else 'ninguna')

comp.par.opviewer = './null_out'
comp.viewer = True
comp.showCustomOnly = True
comp.clearScriptErrors(recurse=True)
print('build3: hecho (%s)' % VERSION)
