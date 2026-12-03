# libraryCTRL — build5: preparación para exportar (1.0.0)
# Ejecutar DENTRO del COMP al final (build1 → build2 → build3 → build4 → build5), en una COPIA montada de cero, y guardar en la
# misma llamada: las lecturas (paleta, estado) son de cada ordenador y se rellenan al cargar.
#
#   - todos los pars a su default (Source Auto, la dirección de la web, catalán); menús de módulos vacíos; sin lista, informe ni storage
#   - ventana cerrada y sin enganchar; panel en su pantalla de inicio
#   - coloca los build*, comprueba solapes, expresiones sueltas y rutas absolutas

comp = me.parent()
VERSION = '1.0.0'
u = comp.op('util').module

for i in range(1, 6):
	b = comp.op('build%d' % i)
	if b is not None:
		b.nodeX, b.nodeY = -900, 300 - (i - 1) * 150

w = comp.op('win')
if w.isOpen:
	w.par.winclose.pulse()
w.par.winop = ''
for n in ('Pick', 'Addmodule'):
	p = comp.par[n]
	p.menuNames, p.menuLabels = ['none'], ['Press Check Now']
	p.val = p.default = 'none'
changed = []
for p in comp.customPars:
	if p.style in ('Pulse', 'Momentary', 'Header', 'Sequence') or p.readOnly:
		continue
	if p.mode != ParMode.CONSTANT:
		print('build5: AVISO, %s iba por expresión' % p.name)
		p.mode = ParMode.CONSTANT
	if p.val != p.default:
		changed.append(p.name)
		p.val = p.default
print('build5: a default:', changed if changed else 'ya estaban')


def ro(name, val):
	p = comp.par[name]
	p.default = p.val = val


for n in ('Change', 'News', 'Note', 'Lost', 'Report', 'What', 'Paletteinfo'):
	ro(n, '')
ro('Status', 'Press Check Now')
ro('Version', VERSION)

# ---- sin lista ni estado
u.STATE.pop(comp.path, None)
t = comp.op('items')
t.clear()
t.appendRow(u.HEAD)
comp.op('report').text = ''
for c in list(comp.op('stage').children):
	c.destroy()
for i in range(3):
	comp.op('state').par['const%dvalue' % i].val = 0
u.tile_draw(comp)
u.STATE.pop(comp.path, None)
for o in [comp] + list(comp.findChildren()):
	for k in list(o.storage.keys()):
		o.unstore(k)

vis = [o for o in comp.children if o.dock is None]
over = [(a.name, b.name) for i, a in enumerate(vis) for b in vis[i + 1:] if a.nodeX < b.nodeX + b.nodeWidth and b.nodeX < a.nodeX + a.nodeWidth
		and a.nodeY < b.nodeY + b.nodeHeight and b.nodeY < a.nodeY + a.nodeHeight]
print('build5: solapes visibles:', over if over else 'ninguno')
bad = []
for o in [comp] + list(comp.findChildren()):
	for p in o.pars():
		for s in (p.expr if p.mode == ParMode.EXPRESSION else None, p.val if isinstance(p.val, str) else None):
			if s and not s.startswith('http') and ('/project1' in s or 'test_box' in s or ':/' in s):
				bad.append((o.path, p.name, s[:60]))
	if o.isDAT and not o.name.startswith('build') and any(x in o.text for x in ('/project1', 'test_box', 'Users')):
		bad.append((o.path, 'text'))
print('build5: rutas absolutas:', bad if bad else 'ninguna')

comp.par.opviewer = './tile'
comp.viewer = True
comp.showCustomOnly = True
comp.clearScriptErrors(recurse=True)
print('build5: hecho (%s)' % VERSION)
