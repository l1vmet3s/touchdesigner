# mediaGEN — build4: preparación para exportar (1.3.0)
# Ejecutar DENTRO del COMP al final (build1 → build2 → build3 → build5 → build4). Idempotente.
#
#   - borra DATs acoplados sin uso; coloca los build* y comprueba solapes
#   - todos los custom pars a su default (Folder vacío: portable; Outputs 1)
#   - archivos de todas las vías vacíos, rand_state y mix_target a 0, storage limpio (también el de los hijos)
# Exportar desde una COPIA sin entradas. Al cargar, onCreate vuelve a escribir el storage: vaciarlo en la
# carga limpia y guardar desde ella (ver la doc, Exportar).

comp = me.parent()
MAXL = 6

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
	if o.isDAT and o.dock is not None and o.path not in refs and o.name.endswith(('_pixel1', '_vertex', '_callbacks', '_compute')):
		print('build4: borro', o.path)
		o.destroy()

for i, n in enumerate(('build1', 'build2', 'build3', 'build4', 'build5')):
	b = comp.op(n)
	if b is not None:
		b.nodeX, b.nodeY = 525 + i * 175, 400

vis = [o for o in comp.children if o.dock is None]
over = []
for i, a in enumerate(vis):
	for b in vis[i + 1:]:
		if a.nodeX < b.nodeX + b.nodeWidth and b.nodeX < a.nodeX + a.nodeWidth and \
				a.nodeY < b.nodeY + b.nodeHeight and b.nodeY < a.nodeY + a.nodeHeight:
			over.append((a.name, b.name))
print('build4: solapes visibles:', over if over else 'ninguno')

changed = []
for pg in comp.customPages:
	for p in pg.pars:
		if p.style in ('Pulse', 'Momentary', 'Header') or p.readOnly:
			continue
		if p.mode != ParMode.CONSTANT:
			continue                              # Files (expresión)
		if p.val != p.default:
			changed.append(p.name)
			p.val = p.default
print('build4: a default:', changed if changed else 'ya estaban')

for k in range(1, MAXL + 1):
	for w in ('a', 'b'):
		m = comp.op('movie_%s%s' % (w, '' if k == 1 else k))
		if m is not None:
			m.par.file = ''
rs = comp.op('rand_state')
if rs is not None:
	for r in range(1, rs.numRows):
		for c in range(1, rs.numCols):
			rs[r, c] = 0
mt = comp.op('mix_target')
for i in range(mt.seq.const.numBlocks):
	mt.par['const%dvalue' % i] = 0
for o in [comp] + list(comp.findChildren(depth=None)):
	for k in list(o.storage.keys()):
		o.unstore(k)
for n in ('Current', 'Warning'):
	p = getattr(comp.par, n)
	p.readOnly = False
	p.val = ''
	p.readOnly = True
# golpes (1.3, audiomod): contador e indicador de break a cero
if comp.op('hit') is not None:
	comp.op('hit').par.const0value = 0
for n, v in (('Hits', 0), ('Inbreak', False)):
	p = getattr(comp.par, n, None)
	if p is not None:
		p.val = v
comp.par.opviewer = './out1'
comp.showCustomOnly = True
print('build4: hecho')
