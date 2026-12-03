# midiCTRL — build3: preparación para exportar
# Ejecutar DENTRO del COMP al final (build1 → build2 → build3). Idempotente.
#
#   - borra DATs acoplados sin uso; coloca los build* y comprueba solapes
#   - página About
#   - el .tox sale vacío: sin mapeos, sin dispositivo (Device none), sin pad de Learn ni preset; los
#     mapeos y el dispositivo son datos de cada proyecto, no defaults del módulo
#   - todos los custom pars a su default, MIDI In / Out y vigilantes apagados, storage y estado limpios
# Exportar desde una COPIA. Al cargarlo, onCreate rellena el menú Device con las entradas de esa máquina.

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
	if o.isDAT and o.dock is not None and o.path not in refs and o.name.endswith(('_pixel1', '_vertex', '_callbacks', '_compute', '_info')):
		print('build3: borro', o.path)
		o.destroy()

for i, n in enumerate(('build1', 'build2', 'build3')):
	b = comp.op(n)
	if b is not None:
		b.nodeX, b.nodeY = -775 + i * 175, 450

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
						 ('Module', 'Module', 'midiCTRL · Módulo 35 · CTRL'),
						 ('Docs', 'Docs', 'docs/modulos/midiCTRL_documentacion.md')):
	p = pg.appendStr(name, label=label)[0]
	p.default = p.val = val
	p.readOnly = True
try:
	comp.sortCustomPages(*[n for n in ('MIDI', 'Learn', 'Mappings', 'Banks', 'Quick Map', 'Feedback', 'Presets', 'About')
						   if n in [x.name for x in comp.customPages]])
except Exception as e:
	print('build3: AVISO, no pude ordenar páginas:', e)

u = comp.op('util').module
u.clear_all(comp)                                     # un bloque vacío = ningún mapeo
changed = []
for pg in comp.customPages:
	for p in pg.pars:
		if p.style in ('Pulse', 'Momentary', 'Header', 'Sequence') or p.readOnly or p.sequenceBlock is not None:
			continue
		if p.mode != ParMode.CONSTANT:
			p.mode = ParMode.CONSTANT
		if p.val != p.default:
			changed.append(p.name)
			p.val = p.default
print('build3: a default:', changed if changed else 'ya estaban')
comp.par.Device.menuNames = ['none']                  # los dispositivos de esta máquina no viajan en el .tox
comp.par.Device.menuLabels = ['(none)']
comp.par.Outdevice.menuNames = ['same']
comp.par.Outdevice.menuLabels = ['Same as Input']
for n, v in (('Learnpad', ''), ('Lastmsg', ''), ('Status', 'Ready'), ('Presetinfo', ''), ('Count', 0), ('Deviceid', 0)):
	p = getattr(comp.par, n, None)
	if p is not None:
		p.val = v
mi = comp.op('midi_in')
mi.par.active = False
mi.par.id = 1
comp.op('midi_out').par.active = False
comp.op('exec_start').par.framestart = False
for w in ('learn_watch', 'fb_watch'):
	o = comp.op(w)
	o.par.active = False
	o.par.op = ''
for i in range(4):
	comp.op('last').par['const%dvalue' % i] = 0
u.STATE.pop(comp.path, None)
for o in [comp] + list(comp.findChildren(depth=None)):
	for k in list(o.storage.keys()):
		o.unstore(k)
u.status(comp)
comp.par.opviewer = './panel'
comp.showCustomOnly = True
print('build3: hecho')
