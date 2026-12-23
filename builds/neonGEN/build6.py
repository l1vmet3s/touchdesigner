# neonGEN — build6: preparación para exportar
# Ejecutar DENTRO del COMP al final (build1 → build2 → build3 → build4 → build5; build6 = export). Idempotente.
#
#   - borra DATs acoplados sin uso; coloca los build* y comprueba solapes
#   - los valores del autor pasan a default (salvo pulsos, solo lectura y expresiones) + defaults fijos
#   - página About con Version, Module y Docs
#   - storage, golpes, trazo y reloj a cero
# Exportar desde una COPIA (nunca desde la instancia del autor), sin entradas.
# Después, la firma (tools/sign_tox.py): este build rehace About y la borraría.

comp = me.parent()
VERSION = '1.0.0'
TAG = 'build6'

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
			o.name.endswith(('_pixel', '_pixel1', '_vertex', '_compute', '_callbacks', '_info')):
		print('{}: borro {}'.format(TAG, o.name))
		o.destroy()

for i, n in enumerate(('build1', 'build2', 'build3', 'build4', 'build5', 'build6')):
	b = comp.op(n)
	if b is not None:
		b.nodeX, b.nodeY = -175 + i * 175, -900

if comp.op('data_cb') is not None:
	comp.op('data_cb').nodeX, comp.op('data_cb').nodeY = 350, 500
vis = [o for o in comp.children if o.dock is None]
over = []
for i, a in enumerate(vis):
	for b in vis[i + 1:]:
		if a.nodeX < b.nodeX + b.nodeWidth and b.nodeX < a.nodeX + a.nodeWidth and \
				a.nodeY < b.nodeY + b.nodeHeight and b.nodeY < a.nodeY + a.nodeHeight:
			over.append((a.name, b.name))
print('{}: solapes visibles: {}'.format(TAG, over if over else 'ninguno'))

# página About: solo Version, Module y Docs (la firma la añade tools/sign_tox.py)
for pg in list(comp.customPages):
	if pg.name == 'About':
		pg.destroy()
pg = comp.appendCustomPage('About')
for name, label, val in (('Version', 'Version', VERSION),
						 ('Module', 'Module', 'neonGEN · Módulo 74 · GEN'),
						 ('Docs', 'Docs', 'docs/modulos/neonGEN_documentacion.md')):
	p = pg.appendStr(name, label=label)[0]
	p.default = p.val = val
	p.readOnly = True
order = ['Trace', 'Circuit', 'Tubes', 'Mount', 'Color', 'Glow', 'Wall', 'Animate', 'Hits', 'Audio', 'Modulate', 'Preview', 'About']
have = [x.name for x in comp.customPages]
comp.sortCustomPages(*([n for n in order if n in have] + [n for n in have if n not in order]))

# defaults fijos: en frío sin audio (Audio Off, como toda la librería) y sin audioCTRL elegido
FIXED = {'Audio': False, 'Audioctrl': ''}
for name, v in FIXED.items():
	p = getattr(comp.par, name)
	p.mode = ParMode.CONSTANT
	p.val = v

changed = []
for pg in comp.customPages:
	for p in pg.pars:
		if p.style in ('Pulse', 'Momentary', 'Sequence', 'Header') or p.readOnly:
			continue
		if p.mode != ParMode.CONSTANT:
			print('{}: AVISO, {} en modo {} (queda con su default {!r})'.format(TAG, p.name, p.mode, p.default))
			continue
		if p.style == 'Float' or p.style == 'RGB':
			p.val = round(p.val, 4)          # sin esto, val y default difieren en el último decimal
		if p.default != p.val:
			p.default = p.val
			changed.append(p.name)
print('{}: defaults actualizados: {}'.format(TAG, len(changed)))
print('{}: defaults fijos: {}'.format(TAG, FIXED))

# estado: storage, golpes, trazo, relojes
for k in list(comp.storage.keys()):
	comp.unstore(k)
comp.op('hit_data').par.const0value = 0
comp.op('hit_data').par.const1value = 0
comp.op('audiomod').module.STATE.pop(comp.path, None)
comp.op('anim').module.STATE.pop(comp.path, None)
try:
	comp.par.Hits.val = 0
except Exception:
	pass
comp.op('hit').par.const0value = 0.0
st = comp.op('ctl').module.STATE
st.update(res=None, tex=None, hw=None, tried=False, seen=None, last_s=None, n=0)
if comp.op('ctl').module.has_input(comp):
	print('{}: AVISO, la copia tiene entrada conectada: desconectarla antes de exportar'.format(TAG))
comp.op('ctl').module.retrace(comp)          # sin entrada: 'No input' y texturas de datos vacías
try:
	for n_ in ('clk_speed', 'sec_speed'):
		comp.op(n_).par.resetpulse.pulse()
except Exception as e:
	print('{}: AVISO, reloj: {}'.format(TAG, e))
comp.op('audiomod').module.route(comp)         # sin slots: las expresiones leen el par

# sin rutas absolutas ni referencias de fuera
bad = []
for o in [comp] + list(comp.findChildren(depth=None)):
	for p in o.pars():
		try:
			t = p.expr if p.mode == ParMode.EXPRESSION else str(p.val)
		except Exception:
			continue
		if '/project' in t or ':/' in t or ':' + chr(92) in t:
			bad.append((o.path, p.name, t))
print('{}: rutas absolutas: {}'.format(TAG, bad if bad else 'ninguna'))

comp.showCustomOnly = True
comp.par.opviewer = './out1'
print('{}: hecho'.format(TAG))
