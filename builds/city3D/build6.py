# city3D — build6: preparación para exportar
# Ejecutar DENTRO del COMP al final (build1 → build5 → build7 → build10 → build11 → build12 → build6). Idempotente.
#
#   - borra DATs acoplados sin uso; coloca los build* y comprueba solapes
#   - default = valor actual (salvo pulsos, solo lectura y expresiones) + defaults fijos
#   - página About, solo páginas propias, storage, golpes, relojes y Drift limpios
# Exportar desde una COPIA de la instancia del autor (sus valores pasan a default), sin entradas.

comp = me.parent()
VERSION = '1.2.0'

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
		print('build6: borro', o.path)
		o.destroy()
for o in list(comp.findChildren(type=infoDAT, depth=1)):
	print('build6: borro', o.path)
	o.destroy()

for i, n in enumerate(('build1', 'build2', 'build3', 'build4', 'build5', 'build7', 'build8', 'build9', 'build10', 'build6')):
	b = comp.op(n)
	if b is not None:
		b.nodeX, b.nodeY = -1300 + i * 175, 1350
for i, n in enumerate(('build11', 'build12')):              # 1.2: una fila encima
	b = comp.op(n)
	if b is not None:
		b.nodeX, b.nodeY = -1300 + i * 175, 1500

# 1.1: lo que añaden las fases 6-9, en filas propias debajo de la red (1.2: y los uniforms y pasadas de la fase 10)
NEW = ('shape_', 'curve_', 'park_', 'diag_', 'blk_', ('ustat', 'udyn', 'ucam', 'uni_'), ('vbox_', 'ring_'))
FLAT = tuple(x for pre in NEW for x in ((pre,) if isinstance(pre, str) else pre))
low = min(o.nodeY for o in comp.children if not o.name.startswith(FLAT))
for r, pre in enumerate(NEW):
	for i, o in enumerate(sorted((o for o in comp.children if o.dock is None and o.name.startswith(pre)), key=lambda o: o.name)):
		o.nodeX, o.nodeY = -1300 + i * 200, low - 250 - r * 200

vis = [o for o in comp.children if o.dock is None]
over = []
for i, a in enumerate(vis):
	for b in vis[i + 1:]:
		if a.nodeX < b.nodeX + b.nodeWidth and b.nodeX < a.nodeX + a.nodeWidth and \
				a.nodeY < b.nodeY + b.nodeHeight and b.nodeY < a.nodeY + a.nodeHeight:
			over.append((a.name, b.name))
print('build6: solapes visibles:', over if over else 'ninguno')

for pg in list(comp.customPages):
	if pg.name == 'About':
		pg.destroy()
pg = comp.appendCustomPage('About')
for name, label, val in (('Version', 'Version', VERSION),
                         ('Module', 'Module', 'city3D · Módulo 55 · 3D'),
                         ('Docs', 'Docs', 'docs/modulos/city3D_documentacion.md')):
	p = pg.appendStr(name, label=label)[0]
	p.default = p.val = val
	p.readOnly = True
order = ['City', 'Buildings', 'Facades', 'Walls', 'Roofs', 'Parks', 'Streets', 'Look', 'Colors', 'Night', 'Motion', 'Drift', 'Map', 'Shadows',
	'Camera', 'Time', 'Audio', 'Modulate', 'Output', 'About']
try:
	comp.sortCustomPages(*[n for n in order if n in [pg.name for pg in comp.customPages]])
except Exception as e:
	print('build6: AVISO, no pude ordenar páginas:', e)

# defaults fijos (requisito): en frío sin audio; Project como el resto de generadores. Band Heights sigue al audio:
# con Audio Off las bandas valen 0 y la ciudad cargaría plana (como #442), así que va a 0.
FIXED = {'Audio': False, 'Outres': 'project', 'Bandheights': 0.0}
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
			print('build6: AVISO, %s en modo %s (queda con su default %r)' % (p.name, p.mode, p.default))
			continue
		if p.default != p.val:
			p.default = p.val
			changed.append(p.name)
print('build6: defaults actualizados:', len(changed))
print('build6: defaults fijos:', FIXED)

# estado: golpes, relojes, Drift (vuelve al origen), animaciones (viven en el módulo util: no viajan)
for k in list(comp.storage.keys()):
	comp.unstore(k)
comp.op('hit').par.const0value = 0.0
comp.op('audiomod').module.STATE.pop(comp.path, None)
try:
	comp.par.Hits.val = 0
except Exception as e:
	print('build6: AVISO, Hits:', e)
for n in ('beat_speed', 'time_speed', 'drift_speed', 'orbit_speed'):
	o = comp.op(n)
	if o is not None:
		o.par.resetpulse.pulse()
di = comp.op('drift_i')
for k in range(4):
	setattr(di.par, 'const%dvalue' % k, 0)
comp.op('anim_on').par.const0value = 0.0
comp.op('reroll_p').par.const0value = 1.0
u = comp.op('util').module
for d_ in (u._ANIM, u._RR):
	d_.pop(comp.path, None)

# sin rutas absolutas ni referencias de fuera
bad = []
for o in [comp] + list(comp.findChildren(depth=None)):
	for p in o.pars():
		try:
			t = p.expr if p.mode == ParMode.EXPRESSION else str(p.val)
		except Exception:
			continue
		if '/project' in t or ':/' in t or ':\\' in t:
			bad.append((o.path, p.name, t))
print('build6: rutas absolutas:', bad if bad else 'ninguna')

comp.showCustomOnly = True
comp.par.opviewer = './null_out'
comp.clearScriptErrors(recurse=True)
print('build6: hecho')
