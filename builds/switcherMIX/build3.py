# switcherMIX — build3: preparación para exportar
# Ejecutar DENTRO del COMP al final (build1 → build2 → build4 → build3). Idempotente.
#
#   - borra DATs acoplados sin uso; coloca los build* y comprueba solapes
#   - default = valor actual (salvo pulsos, solo lectura, expresiones y la lista Bands) + defaults fijos
#   - página About, solo páginas propias, storage y estado limpios (escena 1)
# Exportar desde una COPIA de la instancia del autor (sus valores pasan a default), sin entradas.

comp = me.parent()
VERSION = '1.2.1'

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
		print('build3: borro', o.path)
		o.destroy()

for i, n in enumerate(('build1', 'build2', 'build3', 'build4')):
	b = comp.op(n)
	if b is not None:
		b.nodeX, b.nodeY = -775 + i * 175, 1550

vis = [o for o in comp.children if o.dock is None]
over = []
for i, a in enumerate(vis):
	for b in vis[i + 1:]:
		if a.nodeX < b.nodeX + b.nodeWidth and b.nodeX < a.nodeX + a.nodeWidth and \
				a.nodeY < b.nodeY + b.nodeHeight and b.nodeY < a.nodeY + a.nodeHeight:
			over.append((a.name, b.name))
print('build3: solapes visibles:', over if over else 'ninguno')

for pg in list(comp.customPages):
	if pg.name == 'About':
		pg.destroy()
pg = comp.appendCustomPage('About')
for name, label, val in (('Version', 'Version', VERSION),
                         ('Module', 'Module', 'switcherMIX · Módulo 30 · MIX'),
                         ('Docs', 'Docs', 'docs/modulos/switcherMIX_documentacion.md')):
	p = pg.appendStr(name, label=label)[0]
	p.default = p.val = val
	p.readOnly = True
order = ['Scenes', 'Transition', 'Tempo', 'Trigger', 'Audio', 'Output', 'About']
try:
	comp.sortCustomPages(*[n for n in order if n in [pg.name for pg in comp.customPages]])
except Exception as e:
	print('build3: AVISO, no pude ordenar páginas:', e)

changed = []
for pg in comp.customPages:
	for p in pg.pars:
		if p.style in ('Pulse', 'Momentary', 'Sequence') or p.readOnly or p.mode != ParMode.CONSTANT:
			continue
		if p.default != p.val:
			p.default = p.val
			changed.append(p.name)
print('build3: defaults actualizados:', changed if changed else 'ninguno')

# defaults fijos (requisito): arranca en la escena 1; Audio Off (carga en frío sin depender del audio)
FIXED = {'Scene': 1, 'Audio': False}
for name, v in FIXED.items():
	p = getattr(comp.par, name)
	p.default = v
	p.val = v
print('build3: defaults fijos:', FIXED)

for k in list(comp.storage.keys()):
	comp.unstore(k)                       # sw_dir, lib_hold, sw_hit_t, sw_hits, sw_hitc
st = comp.op('state').par                     # escena 1, sin fade pendiente
st.const0value = 1
st.const1value = 1
st.const2value = 0
st.const3value = 0
if comp.op('hit') is not None:                # golpes (1.2, audiomod)
	comp.op('hit').par.const0value = 0
for name, v in (('Hits', 0), ('Inbreak', False)):    # lecturas de solo lectura a cero
	p = getattr(comp.par, name, None)
	if p is not None:
		p.readOnly = False
		p.default = p.val = v
		p.readOnly = True
comp.op('util').module.refresh_hud(comp)
comp.showCustomOnly = True
comp.par.opviewer = './tile_out'
print('build3: hecho')
