# particleGEN v2 — build2: preparación para exportar
# Ejecutar DENTRO del COMP (Text DAT build2 → Run Script) después de build1. Idempotente.
#
#   - borra DATs acoplados sin uso y comprueba solapes
#   - default = valor actual (salvo pulsos y solo lectura)
#   - página About, solo páginas propias, estado limpio (golpes, feedbacks)

comp = me.parent()
VERSION = '2.2.1'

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
	if o.isDAT and o.dock is not None and o.path not in refs and o.name.endswith(('_pixel', '_pixel1', '_callbacks', '_compute', '_info')):
		print('build2: borro', o.path)
		o.destroy()

for i, n in enumerate(('build1', 'build2')):
	b = comp.op(n)
	if b is not None:
		b.nodeX, b.nodeY = -600 + i * 200, 800

vis = [o for o in comp.children if o.dock is None]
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
                         ('Module', 'Module', 'particleGEN v2 · Módulo 12 · GEN'),
                         ('Replaces', 'Replaces', 'particleGEN v1'),
                         ('Docs', 'Docs', 'docs/modulos/particleGEN_documentacion.md')):
	p = pg.appendStr(name, label=label)[0]
	p.default = p.val = val
	p.readOnly = True
order = ['System', 'Birth', 'Forces', 'Look', 'Tempo', 'Audio', 'Modulate', 'Attractor', 'Trails', 'Output', 'About']
try:
	comp.sortCustomPages(*[n for n in order if n in [pg.name for pg in comp.customPages]])
except Exception as e:
	print('build2: AVISO, no pude ordenar páginas:', e)

changed = []
for pg in comp.customPages:
	for p in pg.pars:
		if p.style in ('Pulse', 'Momentary') or p.readOnly or p.mode != ParMode.CONSTANT:
			continue
		if p.default != p.val:
			p.default = p.val
			changed.append(p.name)
print('build2: defaults actualizados:', changed if changed else 'ninguno')

# defaults fijos (requisito, no se copian del valor en uso): en frío tiene que verse sin audio en in2,
# y Capacity 128 basta para el Count por defecto (la simulación procesa todas las celdas de la capacidad)
FIXED = {'Audio': False, 'Capacity': '128'}
for name, v in FIXED.items():
	p = getattr(comp.par, name)
	p.default = v
	p.val = v
print('build2: defaults fijos:', FIXED)

# estado limpio
for k in list(comp.storage.keys()):
	comp.unstore(k)
comp.op('hit').par.const0value = 0.0                # nº de golpes (audiomod)
h = comp.op('pg_hit')                                 # pulso e índice del golpe para el disparo
h.par.const0value = 0.0
h.par.const1value = 0.0
comp.op('audiomod').module.STATE.pop(comp.path, None)
try:
	comp.par.Hits.val = 0
except Exception as e:
	print('build2: AVISO, Hits:', e)
for n in ('fbsim', 'fb_trail'):
	comp.op(n).par.resetpulse.pulse(1, frames=2)
comp.showCustomOnly = True
print('build2: hecho')
