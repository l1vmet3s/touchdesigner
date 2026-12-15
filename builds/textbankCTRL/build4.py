# textbankCTRL -- build4: EXPORT (1.1.0). Ejecutar en una COPIA sin conexiones, nunca en la instancia del autor.
# Sale como el 1.0.1 (Target liquidtypeGEN, 3 textos, Auto Off) mas lo nuevo en neutro: Terms Mode Manual, Jump Camera / Auto Jump Off,
# Audio Off, y destinos Text (Whole) + Terms (Highlights, apagado porque liquidtypeGEN no tiene Terms; encenderlo con readGEN).
comp = me.parent()
core = comp.op('bank').module
for k in list(comp.storage.keys()):
	comp.unstore(k)
am = comp.op('audiomod').module
am.STATE.pop(comp.path, None)
comp.op('exec_auto').par.framestart = True
comp.par.Target = 'liquidtypeGEN'
comp.par.Target.default = 'liquidtypeGEN'
for n in ('Auto', 'Jumpauto', 'Audio'):
	comp.par[n] = False
comp.par.Termsmode = 'manual'
comp.par.Jumpmode = 'camera'
comp.par.Autosource = 'beat'
comp.par.Jumpsource = 'beat'
for n in ('Current', 'Jumpinfo', 'Termsout', 'Outinfo'):
	q = comp.par[n]
	ro = q.readOnly
	q.readOnly = False
	q.val = ''
	q.readOnly = ro
comp.par.Hits.val = 0
comp.op('hit').par.const0value = 0
cs = comp.op('const_state')
for k in range(cs.seq.const.numBlocks):
	getattr(cs.par, 'const%dvalue' % k).val = 0
B = comp.seq.Outs.blocks
for b_ in B:
	b_.par.Phrase = 1
B[0].par.Dest = ''
B[0].par.Field, B[0].par.Send, B[0].par.Join, B[0].par.On = 'Text', 'whole', 'bar', True
B[1].par.Dest = ''
B[1].par.Field, B[1].par.Send, B[1].par.Join, B[1].par.On = 'Terms', 'terms', 'sbar', False
comp.par.Preset.menuIndex = 0
changed = []
for pg in comp.customPages:
	for p in pg.pars:
		if p.style in ('Pulse', 'Momentary', 'Sequence') or p.readOnly or p.mode != ParMode.CONSTANT or p.isOP:
			continue
		if p.default != p.val:
			p.default = p.val
			changed.append(p.name)
comp.clearScriptErrors(recurse=True)
comp.showCustomOnly = True
print('build4: listo para guardar; defaults:', changed)
