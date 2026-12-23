# typeGEN — build5: preparación para exportar (1.3.0)
# Ejecutar DENTRO del COMP al final (build1 → 2 → 3 → 4 → 6 → 7 → 8 → 5), en una COPIA montada de cero sin entradas y en una
# llamada aparte de la que la monta (el onCreate del Execute DAT corre en la misma llamada, #433). Idempotente.
#
#   - default = valor actual (los de la instancia validada del autor) + FIXED: Audio Off; Text DAT y Font File vacíos
#     (rutas de la máquina); fuentes que no vienen con Windows → Arial con un estilo que exista (en otra máquina
#     avisaría "font not found"); Coverage Source Audio Level → Manual (sin audio cargaría vacío, #264 / #442)
#   - estado limpio: sin storage, Status vacío, specs de los atlas vacías; DATs acoplados sin uso fuera
#   - comprueba solapes y rutas absolutas

comp = me.parent()
VERSION = '1.3.0'
SAFE_FONTS = ('Arial', 'Arial Black', 'Bahnschrift', 'Calibri', 'Cambria', 'Consolas', 'Courier New', 'Georgia',
			  'Impact', 'Segoe UI', 'Tahoma', 'Times New Roman', 'Trebuchet MS', 'Verdana')
ARIAL_STYLES = ('Regular', 'Bold', 'Italic', 'Bold Italic')

FIXED = {'Audio': False, 'Textdat': '', 'Fontfile': '', 'H1fontfile': '', 'H2fontfile': ''}
for fp, tp in (('Font', 'Typeface'), ('H1font', 'H1typeface'), ('H2font', 'H2typeface')):
	f, t = comp.par[fp].eval(), comp.par[tp].eval()
	if f not in SAFE_FONTS:
		FIXED[fp] = 'Arial'
		tl = t.lower()
		FIXED[tp] = ('Bold Italic' if 'italic' in tl else 'Bold') if any(w in tl for w in ('bold', 'black', 'heavy', 'semi', 'extra')) \
			else ('Italic' if 'italic' in tl else 'Regular')
		print('build5: %s %r %r → Arial %r (no viene con Windows)' % (fp, f, t, FIXED[tp]))
if comp.par.Gridcovsource.eval() == 'audio':
	FIXED['Gridcovsource'] = 'manual'
	print('build5: Coverage Source Audio Level → Manual (Audio sale Off)')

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
			and o.name.endswith(('_pixel', '_vertex', '_info', '_callbacks', '_compute', '_grouptable')) \
			and not o.name.startswith(('glyph_', 'path_', 'deco_')):
		print('build5: borro', o.path)
		o.destroy()

for i, n in enumerate(('build1', 'build2', 'build3', 'build4', 'build5', 'build6', 'build7', 'build8')):
	b = comp.op(n)
	if b is not None:
		b.nodeX, b.nodeY = -200, 750 - 120 * i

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
expr = [p.name for p in comp.customPars if p.mode == ParMode.EXPRESSION and not p.readOnly]   # Level* de audiomod: lecturas
print('build5: pars en expresión (deberían ser ninguno):', expr if expr else 'ninguno')

# estado limpio
for o in [comp] + list(comp.findChildren(depth=None)):
	for k in list(o.storage.keys()):
		o.unstore(k)
for k in (0, 1, 2):
	t = comp.op('spec_atlas%d' % k)
	if t is not None:
		t.clear()
		t.appendRow(['x', 'y', 'text'])
if comp.op('hit') is not None:
	comp.op('hit').par.const0value = 0
if getattr(comp.par, 'Hits', None) is not None:
	comp.par.Hits.val = 0
if comp.op('audiomod') is not None:
	comp.op('audiomod').module.STATE.pop(comp.path, None)
comp.op('cache_out').par.active = True            # al cargar, compose lo vuelve a congelar tras unos frames
comp.showCustomOnly = True
comp.clearScriptErrors(recurse=True)

# sin rutas absolutas
bad = []
for o in [comp] + list(comp.findChildren(depth=None)):
	for p in o.pars():
		for s in (p.expr if p.mode == ParMode.EXPRESSION else None, p.val if isinstance(p.val, str) else None):
			if s and ('/project1' in s or 'test_box' in s or ':/' in s or ':' + chr(92) in s):
				bad.append((o.path, p.name, s[:60]))
	if o.isDAT and not o.name.startswith('build') and o.name != 'audiomod' and hasattr(o, 'text'):   # audiomod: comentarios
		try:
			if '/project1' in o.text or 'test_box' in o.text or 'C:/' in o.text:
				bad.append((o.path, 'text', ''))
		except Exception:
			pass
print('build5: rutas absolutas:', bad if bad else 'ninguna')
print('build5: hecho', VERSION)
