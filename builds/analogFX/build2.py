# analogFX 2.0 — build2: preparación para exportar
# Ejecutar DENTRO del COMP al final (build1 → build2). Idempotente.
#
#   - borra los DATs acoplados sin uso y los Info DAT; coloca los build* y comprueba solapes
#   - default = valor actual (salvo pulsos, solo lectura y expresiones) + defaults fijos
#   - página About, solo páginas propias, storage y estado limpios
# Exportar desde una copia NUEVA (build1 recién ejecutado) a la que se le han puesto los defaults del .tox
# anterior (tox/Old/analogFX_1.1.tox) en los parámetros que ya existían; sin entradas.

comp = me.parent()
VERSION = '2.1.1'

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
	if o.isDAT and o.path not in refs and (o.name.endswith('_info') or (o.dock is not None and o.name.endswith(('_pixel', '_pixel1', '_vertex', '_callbacks', '_compute')))):
		print('build2: borro', o.path)
		o.destroy()

for i, n in enumerate(('build1', 'build2')):
	b = comp.op(n)
	if b is not None:
		b.nodeX, b.nodeY = -800 + i * 175, 1450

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
						 ('Module', 'Module', 'analogFX · Módulo 26 · FX'),
						 ('Docs', 'Docs', 'docs/modulos/analogFX_documentacion.md')):
	p = pg.appendStr(name, label=label)[0]
	p.default = p.val = val
	p.readOnly = True
order = ['Film', 'Optics', 'Tone', 'VHS', 'CRT', 'Tempo', 'Audio', 'Modulate', 'FX', 'About']
try:
	comp.sortCustomPages(*[n for n in order if n in [pg.name for pg in comp.customPages]])
except Exception as e:
	print('build2: AVISO, no pude ordenar páginas:', e)

# defaults fijos (requisito): en frío sin nada en in2, el efecto activo y el menú de stocks en reposo
FIXED = {'Audio': False, 'Bypass': False, 'Stock': 'pick'}
for name, v in FIXED.items():
	getattr(comp.par, name).val = v

changed = []
for pg in comp.customPages:
	for p in pg.pars:
		if p.style in ('Pulse', 'Momentary') or p.readOnly or p.mode != ParMode.CONSTANT:
			continue
		if p.default != p.val:
			p.default = p.val
			changed.append(p.name)
print('build2: defaults actualizados:', changed if changed else 'ninguno')
for name, v in FIXED.items():
	p = getattr(comp.par, name)
	p.default = v
	p.val = v
print('build2: defaults fijos:', FIXED)

# estado limpio
for o in [comp] + list(comp.findChildren(depth=None)):
	for k in list(o.storage.keys()):
		o.unstore(k)
comp.op('hit').par.const0value = 0.0
comp.op('audiomod').module.STATE.pop(comp.path, None)
try:
	comp.par.Hits.val = 0
except Exception as e:
	print('build2: AVISO, Hits:', e)
comp.showCustomOnly = True
comp.par.opviewer = './out1'
print('build2: hecho')
