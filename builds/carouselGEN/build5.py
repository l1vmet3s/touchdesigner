# carouselGEN — build5: preparación para exportar (1.0.0)
# Ejecutar DENTRO del COMP al final (build1 → 2 → 3 → 4 → 5), en una COPIA sin entradas. Idempotente.
#
#   - default = valor actual (los de la instancia validada del autor) + FIXED: Folder vacío (ruta de la máquina);
#     fuentes de los textos que no vienen con Windows → Arial (en otra máquina avisaría "font not found");
#     Hold Off; In Mode Off (sin entrada no hace nada, pero así el .tox no espera nada al cargar)
#   - estado limpio: sin storage, sin logos cargados (tab_logos, Movie File In sin archivo, Texture 3D a 1 capa),
#     capas A / B vacías, estado de out3 a 0, Status vacíos; DATs acoplados sin uso fuera; páginas nativas ocultas
#   - comprueba solapes y rutas absolutas

import os

comp = me.parent()
VERSION = '1.0.0'
SAFE_FONTS = ('Arial', 'Arial Black', 'Bahnschrift', 'Calibri', 'Cambria', 'Consolas', 'Courier New', 'Georgia',
			  'Impact', 'Segoe UI', 'Tahoma', 'Times New Roman', 'Trebuchet MS', 'Verdana')
FIXED = {'Folder': '', 'Hold': False, 'Inmode': 'off'}
for k in (1, 2, 3):
	f = comp.par['T%dfont' % k].eval()
	if f not in SAFE_FONTS or comp.par['T%dfontfile' % k].eval():
		FIXED['T%dfont' % k] = 'Arial'
		FIXED['T%dfontfile' % k] = ''
		print('build5: T%d Font %r → Arial (no viene con Windows)' % (k, f))

# DATs acoplados sin uso (info, callbacks… que crean los OPs)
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
	if o.isDAT and o.dock is not None and o.path not in refs \
			and o.name.endswith(('_pixel', '_vertex', '_info', '_callbacks', '_compute', '_grouptable')):
		print('build5: borro', o.path)
		o.destroy()

for i, n in enumerate(('build1', 'build2', 'build3', 'build4', 'build5')):
	b = comp.op(n)
	if b is not None:
		b.nodeX, b.nodeY = -300 - (i % 2) * 175, 500 - 125 * i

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
ro('Status', '')
ro('Instatus', '')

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
print('build5: defaults actualizados:', changed if changed else 'ninguno')

# estado limpio
for o in [comp] + list(comp.findChildren(depth=None)):
	for k in list(o.storage.keys()):
		o.unstore(k)
tab = comp.op('tab_logos')
tab.clear()
tab.appendRow(['name', 'path', 'w', 'h', 'aspect', 'layer', 'ink', 'scale'])
comp.op('mv_load').par.file = ''
tex = comp.op('tex_logos')
tex.par.cachesize = 1
tex.par.resetpulse.pulse()
for n in ('spec1', 'spec2', 'spec3'):
	t = comp.op(n)
	t.clear()
	t.appendRow(['x', 'y', 'text'])
for n, head in (('seg_rects', ['x0', 'y0', 'x1', 'y1']), ('mon_items', ['type', 'index', 'aspect', 'scale'])):
	t = comp.op(n)
	t.clear()
	t.appendRow(head)
for n in ('slot_a', 'slot_b', 'slot_t', 'slot_s', 'state_out', 'clock_frozen'):
	c = comp.op(n)
	for i in range(c.seq.const.numBlocks):
		p = c.par['const%dvalue' % i]
		if p.mode == ParMode.CONSTANT:
			p.val = 0
comp.op('slot_a').par.const2value = comp.op('slot_b').par.const2value = 1
comp.op('slot_a').par.const3value = comp.op('slot_b').par.const3value = 1
comp.showCustomOnly = True
comp.clearScriptErrors(recurse=True)

# sin rutas absolutas
bad = []
for o in [comp] + list(comp.findChildren(depth=None)):
	for p in o.pars():
		for s in (p.expr if p.mode == ParMode.EXPRESSION else None, p.val if isinstance(p.val, str) else None):
			if s and ('/project1' in s or 'test_box' in s or ':/' in s or ':\\' in s):
				bad.append((o.path, p.name, s[:60]))
	if o.isDAT and not o.name.startswith('build') and hasattr(o, 'text'):
		try:
			if '/project1' in o.text or 'test_box' in o.text or 'C:/' in o.text:
				bad.append((o.path, 'text', ''))
		except Exception:
			pass
print('build5: rutas absolutas:', bad if bad else 'ninguna')
print('build5: hecho', VERSION)
