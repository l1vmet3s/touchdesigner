# fillGEN — build4: export 1.1.0. Ejecutar DENTRO de una copia sin entradas llamada fillGEN (Text DAT build4 → Run Script), tras build5.
# Los valores del autor pasan a ser los de fábrica, más los fijos (FIXED). Vacía el estado de la copia. Después, la firma
# (tools/sign_tox.py), siempre lo último: este build rehace Version y Docs.
comp = me.parent()
VERSION = '1.1.0'

# Pulse On en Beats: apagado, subir Pulse Amount no haría nada. Audio Off, como toda la biblioteca. Lo demás no se ve con los valores
# del autor, pero estropearía otras opciones: con Fill 2 Margin 100 no saldría nada en Grid, y la ola del llenado iría a sacudidas
FIXED = {'Pulseon': 'beat', 'Audio': False, 'Audioctrl': '', 'Outres': 'project', 'F2margin': 0.0, 'Fillwavelength': 220.0,
		 'Fillwaveflow': 0.25}

for n in ('diag_info',):
	if comp.op(n):
		comp.op(n).destroy()
pg = [x for x in comp.customPages if x.name == 'About'][0]
if getattr(comp.par, 'Docs', None) is None:
	pg.appendStr('Docs', label='Docs')
for name, val in (('Version', VERSION), ('Module', 'fillGEN · Módulo 78 · GEN'), ('Docs', 'docs/modulos/fillGEN_documentacion.md')):
	p = getattr(comp.par, name)
	p.readOnly = False
	p.default = p.val = val
	p.readOnly = True

for name, v in FIXED.items():
	p = getattr(comp.par, name)
	p.mode = ParMode.CONSTANT
	p.val = v
n = 0
for p in comp.customPars:
	if p.style in ('Pulse', 'Momentary', 'Sequence', 'Header') or p.readOnly:
		continue
	if p.mode != ParMode.CONSTANT:
		print('build4: {} en modo {}'.format(p.name, p.mode))
		continue
	if p.isFloat:
		p.val = float('%.6g' % p.val)       # sin restos de decimales de los faders
	if p.default != p.val:
		p.default = p.val
		n += 1
print('build4: defaults actualizados:', n)

util = comp.op('util').module
aud = comp.op('audiomod').module
util.SL.val = util._slots(comp)
util.fit_text(comp)
util.ST.clear()
comp.op('beat_speed').par.resetpulse.pulse()
aud.route(comp)
if getattr(comp.par, 'Hits', None) is not None:
	comp.par.Hits.val = 0
if comp.op('hit'):
	comp.op('hit').par.const0value = 0
aud.STATE.pop(comp.path, None)
for k in list(comp.storage.keys()):
	comp.unstore(k)

for i, name in enumerate(('build5', 'build4')):
	comp.op(name).nodeX, comp.op(name).nodeY = -350, 300 - 125 * i
vis = [o for o in comp.children if o.dock is None]
print('build4: solapes:', [(a.name, b.name) for i, a in enumerate(vis) for b in vis[i + 1:]
	if a.nodeX < b.nodeX + b.nodeWidth and b.nodeX < a.nodeX + a.nodeWidth and a.nodeY < b.nodeY + b.nodeHeight and b.nodeY < a.nodeY + a.nodeHeight] or 'ninguno')
comp.showCustomOnly = True
comp.par.opviewer = './out1'
print('build4: hecho', VERSION)
