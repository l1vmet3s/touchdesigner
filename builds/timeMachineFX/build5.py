# timeMachineFX — build5: preparación para exportar
# Ejecutar DENTRO del COMP al final (build1 → build2 → build3 → build4 → build5). Idempotente.
#
#   - borra DATs acoplados sin uso; coloca los build* y comprueba solapes
#   - default = valor actual (salvo pulsos, solo lectura y expresiones) + defaults fijos
#   - página About, solo páginas propias, storage, golpes y el reloj interno limpios
# Exportar desde una COPIA de la instancia del autor (sus valores pasan a default), sin entradas.

comp = me.parent()
VERSION = '1.1.1'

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
	if o.isDAT and o.dock is not None and o.path not in refs and o.name.endswith(('_pixel', '_pixel1', '_vertex', '_callbacks', '_compute', '_info')):
		print('build5: borro', o.path)
		o.destroy()

for i, n in enumerate(('build1', 'build2', 'build3', 'build4', 'build5')):
	b = comp.op(n)
	if b is not None:
		b.nodeX, b.nodeY = -775 + i * 175, 600

vis = [o for o in comp.children if o.dock is None]
over = []
for i, a in enumerate(vis):
	for b in vis[i + 1:]:
		if a.nodeX < b.nodeX + b.nodeWidth and b.nodeX < a.nodeX + a.nodeWidth and \
				a.nodeY < b.nodeY + b.nodeHeight and b.nodeY < a.nodeY + a.nodeHeight:
			over.append((a.name, b.name))
print('build5: solapes visibles:', over if over else 'ninguno')

for pg in list(comp.customPages):
	if pg.name == 'About':
		pg.destroy()
pg = comp.appendCustomPage('About')
for name, label, val in (('Version', 'Version', VERSION),
						 ('Module', 'Module', 'timeMachineFX · Módulo 32 · FX'),
						 ('Docs', 'Docs', 'docs/modulos/timeMachineFX_documentacion.md')):
	p = pg.appendStr(name, label=label)[0]
	p.default = p.val = val
	p.readOnly = True
order = ['Stop Motion', 'Stutter', 'Time Grid', 'Echo', 'Trails', 'Exposure', 'Tempo', 'Audio', 'Modulate', 'History', 'FX', 'About']
try:
	comp.sortCustomPages(*[n for n in order if n in [pg.name for pg in comp.customPages]])
except Exception as e:
	print('build5: AVISO, no pude ordenar páginas:', e)

changed = []
for pg in comp.customPages:
	for p in pg.pars:
		if p.style in ('Pulse', 'Momentary', 'Sequence') or p.readOnly or p.mode != ParMode.CONSTANT:
			continue
		if p.default != p.val:
			p.default = p.val
			changed.append(p.name)
print('build5: defaults actualizados:', changed if changed else 'ninguno')

# defaults fijos (requisito): en frío sin nada en in2 y sin Bypass
FIXED = {'Audio': False, 'Bypass': False}
for name, v in FIXED.items():
	p = getattr(comp.par, name)
	p.default = v
	p.val = v
print('build5: defaults fijos:', FIXED)

for k in list(comp.storage.keys()):
	comp.unstore(k)                       # golpes (tm_hit_t, tm_hits), lib_hold
comp.op('hit').par.const0value = 0.0
comp.op('audiomod').module.STATE.pop(comp.path, None)
try:
	comp.par.Hits.val = 0
except Exception as e:
	print('build5: AVISO, Hits:', e)
comp.op('util').module.STATE.pop(comp.path, None)   # el reloj interno vuelve a empezar
comp.showCustomOnly = True
comp.par.opviewer = './out1'
print('build5: hecho')
