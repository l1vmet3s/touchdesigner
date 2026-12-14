# floraGEN — build9: preparación para exportar
# Ejecutar DENTRO del COMP al final (build1 → … → build8 → build9). Idempotente.
#
#   - borra DATs acoplados sin uso; coloca los build* y comprueba solapes
#   - default = valor actual (salvo pulsos, solo lectura y expresiones) + defaults fijos
#   - página About, solo páginas propias
#   - storage, golpes, ciclos de Grow, relojes, cámara y caché de la geometría a cero
# Exportar desde una COPIA de la instancia del autor (sus valores pasan a default), sin entradas.
# Después, la firma (tools/sign_tox.py): este build rehace About y la borraría.

import sys

comp = me.parent()
VERSION = '1.0.0'
TAG = 'build9'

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
			o.name.endswith(('_pixel', '_pixel1', '_vertex', '_vertex1', '_callbacks', '_compute', '_info')):
		print('{}: borro {}'.format(TAG, o.path))
		o.destroy()

for i, n in enumerate(['build%d' % k for k in range(1, 10)]):
	b = comp.op(n)
	if b is not None:
		b.nodeX, b.nodeY = -1300, 1100 - i * 150

def hits(a, b):
	return a.nodeX < b.nodeX + b.nodeWidth and b.nodeX < a.nodeX + a.nodeWidth and \
		a.nodeY < b.nodeY + b.nodeHeight and b.nodeY < a.nodeY + a.nodeHeight


vis = [o for o in comp.children if o.dock is None]
for name in ('geo_poll', 'palette_exec'):                   # añadidos en fases posteriores: a un hueco libre debajo
	o = comp.op(name)
	for _ in range(40):
		if o is None or not any(x is not o and hits(o, x) for x in vis):
			break
		o.nodeY -= 75
over = []
for i, a in enumerate(vis):
	for b in vis[i + 1:]:
		if a.nodeX < b.nodeX + b.nodeWidth and b.nodeX < a.nodeX + a.nodeWidth and \
				a.nodeY < b.nodeY + b.nodeHeight and b.nodeY < a.nodeY + a.nodeHeight:
			over.append((a.name, b.name))
print('{}: solapes visibles: {}'.format(TAG, over if over else 'ninguno'))

for pg in list(comp.customPages):
	if pg.name == 'About':
		pg.destroy()
pg = comp.appendCustomPage('About')
for name, label, val in (('Version', 'Version', VERSION),
						 ('Module', 'Module', 'floraGEN · Módulo 62 · GEN'),
						 ('Docs', 'Docs', 'docs/modulos/floraGEN_documentacion.md')):
	p = pg.appendStr(name, label=label)[0]
	p.default = p.val = val
	p.readOnly = True
order = ['Plant', 'Leaves', 'Flowers', 'Ground', 'Roots', 'Extras', 'Garden', 'Style', 'Color', 'Camera', 'Grow', 'Motion',
		 'Audio', 'Modulate', 'Output', 'About']
have = [x.name for x in comp.customPages]
try:
	comp.sortCustomPages(*([n for n in order if n in have] + [n for n in have if n not in order]))
except Exception as e:
	print('{}: AVISO, no pude ordenar páginas: {}'.format(TAG, e))

# defaults fijos: en frío sin audio (Audio Off, como toda la librería); Project como el resto de módulos de imagen
FIXED = {'Audio': False, 'Outres': 'project'}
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
		if p.default != p.val:
			p.default = p.val
			changed.append(p.name)
print('{}: defaults actualizados: {}'.format(TAG, changed if changed else 'ninguno'))
print('{}: defaults fijos: {}'.format(TAG, FIXED))

# estado: golpes, ciclos de Grow, relojes, cámara, caché de la geometría (dict del módulo por ruta)
for k in list(comp.storage.keys()):
	comp.unstore(k)
comp.op('hit').par.const0value = 0.0
comp.op('audiomod').module.STATE.pop(comp.path, None)
try:
	comp.par.Hits.val = 0
except Exception:
	pass
for name, row in (('grow_state', ['0']), ('grow_hit', ['-1e9', '0']), ('hit_state', ['-1e9'])):
	t = comp.op(name)
	t.clear()
	t.appendRow(row)
for n in ('beat_speed', 'spin_speed'):
	o = comp.op(n)
	if o is not None:
		o.par.resetpulse.pulse()
getattr(sys, '_floragen_geo', {}).pop(comp.path, None)
try:
	comp.op('util').module._CAM.pop(comp.path, None)
except Exception:
	pass
comp.op('geo_poll').par.active = False
comp.op('geo_data').cook(force=True)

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
comp.par.opviewer = './null_out'
print('{}: hecho'.format(TAG))
