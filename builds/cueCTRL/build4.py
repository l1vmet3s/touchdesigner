# cueCTRL — build4: preparación para exportar (1.1.0)
# Ejecutar DENTRO del COMP al final (build1 → build2 → build3 → build5 → build4), en una copia montada de cero y SIN ningún
# sceneCTRL a su lado, y guardar después.
#
#   - el .tox sale VACÍO: sin cues, nombres ni alias, y todos los pars a su default (Auto Off, Audio Off)
#   - menú Load List solo con "Load…"; sin storage ni estado
#   - coloca los build*, comprueba solapes

comp = me.parent()
VERSION = '1.1.0'
u = comp.op('util').module
assert not u.ctrls(comp), 'build4: la copia tiene sceneCTRL al lado; exportar desde una caja vacía'

for i in range(1, 6):
	b = comp.op('build%d' % i)
	if b is not None:
		b.nodeX, b.nodeY = -900, 450 - (i - 1) * 150

comp.seq.Deck.numBlocks = 1
changed = []
for pg in comp.customPages:
	for p in pg.pars:
		if p.style in ('Pulse', 'Momentary', 'Header', 'Sequence') or p.readOnly:
			continue
		if p.mode != ParMode.CONSTANT:
			print('build4: AVISO, %s iba por expresión' % p.name)
			p.mode = ParMode.CONSTANT
		if p.val != p.default:
			changed.append(p.name)
			p.val = p.default
print('build4: a default:', changed if changed else 'ya estaban')
comp.par.Loadbank.menuNames, comp.par.Loadbank.menuLabels = ['pick'], ['Load' + chr(8230)]
comp.par.Loadbank.val = 'pick'

# ---- sin cues ni estado
u.STATE.pop(comp.path, None)
comp.op('bank').text = ''
for o in [comp] + list(comp.findChildren(depth=None)):
	for k in list(o.storage.keys()):
		o.unstore(k)
for i in range(comp.op('state').seq.const.numBlocks):
	setattr(comp.op('state').par, 'const%dvalue' % i, 0)
comp.op('hit').par.const0value = 0
u.on_start(comp)                                 # Status, página Modules y tile vacíos
comp.op('bank').text = ''
u.STATE.pop(comp.path, None)
for o in [comp] + list(comp.findChildren(depth=None)):
	for k in list(o.storage.keys()):
		o.unstore(k)

def ro(name, val):
	p = getattr(comp.par, name)
	p.readOnly = False
	p.default = p.val = val
	p.readOnly = True

ro('Version', VERSION)
ro('Bankinfo', '')
ro('Info', comp.par.Info.eval())
ro('Hits', 0)
ro('Inbreak', False)

vis = [o for o in comp.children if o.dock is None]
over = []
for i, a in enumerate(vis):
	for b in vis[i + 1:]:
		if a.nodeX < b.nodeX + b.nodeWidth and b.nodeX < a.nodeX + a.nodeWidth and \
				a.nodeY < b.nodeY + b.nodeHeight and b.nodeY < a.nodeY + a.nodeHeight:
			over.append((a.name, b.name))
print('build4: solapes visibles:', over if over else 'ninguno')

comp.par.opviewer = './tile'
comp.viewer = True
comp.showCustomOnly = True
comp.clearScriptErrors(recurse=True)
print('build4: hecho (%s)' % VERSION)
