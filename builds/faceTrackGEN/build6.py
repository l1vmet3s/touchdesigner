# faceTrackGEN — build6: preparación para exportar (v2.2)
# Ejecutar DENTRO del COMP (Text DAT build6 → Run Script) al final:
#   build1 → build2 → build3 → build4 → build5 → build7 → build8 → build9 → build10 → build6
# Idempotente. Se puede repetir tras cualquier reconstrucción.
#
#   - borra DATs acoplados que nadie usa (*_pixel1, callbacks duplicados)
#   - coloca los build* y comprueba solapes (cada build ya coloca sus nodos)
#   - default = valor actual (salvo Run, pulsos, solo lectura y rutas) + defaults fijos
#   - página About, solo páginas propias, storage y estado limpios

comp = me.parent()
VERSION = '2.2.1'

# ---------------------------------------------------------------------------
# 1. DATs acoplados sin uso
# ---------------------------------------------------------------------------
# Solo pars de tipo operador: evaluar TODOS los pars deja errores registrados que
# hacen fallar DAT.run() aunque Python los capture.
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
			(o.name.endswith(('_pixel1', '_callbacks1', '_compute', '_vertex1')) or o.name in ('oscin_data_callbacks',)):
		print('build6: borro', o.path)
		o.destroy()

# ---------------------------------------------------------------------------
# 2. Red: build* en fila; acoplados ocultos; solapes
# ---------------------------------------------------------------------------
for i, n in enumerate(('build1', 'build2', 'build3', 'build4', 'build5', 'build7', 'build8', 'build9', 'build10', 'build6')):
	b = comp.op(n)
	if b is not None:
		b.nodeX, b.nodeY = -800 + i * 200, 2700
for owner in comp.children:
	docked = [d for d in comp.children if d.dock is owner]
	for d in docked:
		d.nodeX = owner.nodeX + 140
		d.nodeY = owner.nodeY - 50
	try:
		owner.showDocked = False      # acoplados ocultos: no estorban en la red
	except Exception as e:
		if docked:
			print('build6: AVISO, showDocked:', e)

vis = [o for o in comp.children if o.dock is None]
over = []
for i, a in enumerate(vis):
	for b in vis[i + 1:]:
		if a.nodeX < b.nodeX + b.nodeWidth and b.nodeX < a.nodeX + a.nodeWidth and \
				a.nodeY < b.nodeY + b.nodeHeight and b.nodeY < a.nodeY + a.nodeHeight:
			over.append((a.name, b.name))
print('build6: solapes visibles:', over if over else 'ninguno')

# ---------------------------------------------------------------------------
# 3. Página About y orden del panel
# ---------------------------------------------------------------------------
for pg in list(comp.customPages):
	if pg.name == 'About':
		pg.destroy()
pg = comp.appendCustomPage('About')
for name, label, val in (('Version', 'Version', VERSION),
                         ('Module', 'Module', 'faceTrackGEN · Módulo 13 · GEN'),
                         ('Docs', 'Docs', 'docs/modulos/faceTrackGEN_documentacion.md')):
	p = pg.appendStr(name, label=label)[0]
	p.default = p.val = val
	p.readOnly = True
order = ['Detector', 'Output', 'Shape', 'Borders', 'Lines', 'Labels', 'Overlay', 'Augment', 'Grid',
		 'Tempo', 'Audio', 'Modulate', 'Transport', 'Status', 'About']
try:
	comp.sortCustomPages(*[n for n in order if n in [pg.name for pg in comp.customPages]])
except Exception as e:
	print('build6: AVISO, no pude ordenar páginas:', e)

# ---------------------------------------------------------------------------
# 4. Defaults = valores actuales; Run siempre arranca apagado
# ---------------------------------------------------------------------------
# Las rutas nunca pasan a default: vacío = FACETRACK_HOME (carpetas) o nada (Font File, Text DAT).
PATHS = ('Detectorfolder', 'Overlayfolder', 'Fontfile', 'Textdat')
changed = []
for pg in comp.customPages:
	for p in pg.pars:
		if p.style in ('Pulse', 'Momentary') or p.readOnly or p.name == 'Run' or p.name in PATHS or p.mode != ParMode.CONSTANT:
			continue
		if p.default != p.val:
			p.default = p.val
			changed.append(p.name)
for n in PATHS:
	p = getattr(comp.par, n, None)
	if p is not None:
		p.default = ''
		p.val = ''
print('build6: defaults actualizados:', changed if changed else 'ninguno')

# defaults fijos (requisito): en frío sin detector corriendo, sin nada en in2, vista normal
FIXED = {'Run': False, 'Audio': False, 'View': 'composite'}
for name, v in FIXED.items():
	p = getattr(comp.par, name)
	p.default = v
	p.val = v
print('build6: defaults fijos:', FIXED)

# ---------------------------------------------------------------------------
# 5. Panel, storage y estado
# ---------------------------------------------------------------------------
comp.showCustomOnly = True
if comp.op('ov_loader') is not None:
	comp.op('ov_loader').par.file = ''    # la última imagen cargada dejaría una ruta absoluta
for k in list(comp.storage.keys()):
	if k != 'ov_job':
		comp.unstore(k)                   # pid del detector, golpes, lg_beats…
if comp.op('hit') is not None:
	comp.op('hit').par.const0value = 0.0
try:
	comp.par.Hits.val = 0
except Exception as e:
	print('build6: AVISO, Hits:', e)
for name, head, dummy in (('labels_spec', ['x', 'y', 'text'], None), ('pills_spec', ['x', 'y', 'w', 'h'], [0, 0, 0, 0]),
						  ('table_faces', ['xc', 'yc', 'w', 'h', 'id', 'conf', 'slot', 'spare'], [0, 0, 0, 0, -1, 0, -1, 0]),
						  ('table_grid', ['col', 'cell', 'vis', 'copy'], [-1, -1, 0, 0]),                       # build10
						  ('labmask_spec', ['x', 'y', 'w', 'h', 'a', 's1', 's2', 's3'], [0] * 8)):
	t = comp.op(name)
	if t is not None:
		t.clear()
		t.appendRow(head)
		if dummy is not None:
			t.appendRow(dummy)
print('build6: storage', list(comp.storage.keys()))
print('build6: hecho')
