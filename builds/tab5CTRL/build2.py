# tab5CTRL — build2: preparación para exportar
# Ejecutar DENTRO de una COPIA montada de cero, después de build1, y guardar el .tox EN LA MISMA LLAMADA
# (si pasa un frame, el módulo vuelve a llenar los menús con los puertos y las fuentes de esta máquina).
#
#   - el .tox sale VACÍO: sin controles, sin setups, sin puerto, desconectado y con todo a su default
#   - página About, solo páginas propias, nodos sin solapes

comp = me.parent()
VERSION = '1.4.0'

for i, n in enumerate(('build1', 'build2')):
	b = comp.op(n)
	if b is not None:
		b.nodeX, b.nodeY = -900, 300 + i * 125

u = comp.op('util').module
comp.par.Connect = False
comp.par.Learn = False
u.set_connect(comp)
comp.seq.Ctl.numBlocks = 1                           # un bloque vacío = ningún control
u.set_ctl(comp, 0, dict(u.EMPTY))

for pg in list(comp.customPages):
	if pg.name == 'About':
		pg.destroy()
pg = comp.appendCustomPage('About')
for name, label, val in (('Version', 'Version', VERSION),
						 ('Module', 'Module', 'tab5CTRL · Módulo 75 · CTRL'),
						 ('Docs', 'Docs', 'docs/modulos/tab5CTRL_documentacion.md')):
	p = pg.appendStr(name, label=label)[0]
	p.default = p.val = val
	p.readOnly = True

changed = []
for pg in comp.customPages:
	if pg.name == 'About':
		continue
	for p in pg.pars:
		if p.style in ('Pulse', 'Momentary', 'Header', 'Sequence') or p.sequenceBlock is not None:
			continue
		if p.mode != ParMode.CONSTANT:
			p.mode = ParMode.CONSTANT
		if p.val != p.default:
			changed.append(p.name)
			p.val = p.default
print('build2: a default:', changed if changed else 'ya estaban')

# nada de esta máquina: puertos, setups, fuentes y mensajes del puerto serie
for n, row in (('ports', ['auto', 'Auto (find the Tab5)']), ('setups', ['-', '(none saved yet)']), ('looks', ['-', '(none saved yet)']), ('fonts', ['builtin', 'Built-in']),
			   ('valuefonts', ['same', 'Same as Label Font'])):
	d = comp.op(n)
	d.clear()
	d.appendRow(row)
s = comp.op('serial_tab5')
s.par.active = False
s.par.port = ''
comp.op('learn_watch').par.op = ''
comp.op('pv_select').par.top = ''
comp.par.Previewsource = ''
comp.par.Metersource = ''
for k in ('values', 'state'):
	for j in range(comp.op(k).seq.const.numBlocks):
		q = comp.op(k).par['const%dvalue' % j]
		if q.mode == ParMode.CONSTANT:
			q.val = 0
for o in [comp] + list(comp.findChildren(depth=None)):
	for k in list(o.storage.keys()):
		o.unstore(k)

vis = [o for o in comp.children if o.dock is None]
over = [(a.name, b.name) for i, a in enumerate(vis) for b in vis[i + 1:]
		if a.nodeX < b.nodeX + b.nodeWidth and b.nodeX < a.nodeX + a.nodeWidth
		and a.nodeY < b.nodeY + b.nodeHeight and b.nodeY < a.nodeY + a.nodeHeight]
print('build2: solapes:', over if over else 'ninguno')
comp.showCustomOnly = True
print('build2: hecho (%s)' % VERSION)
