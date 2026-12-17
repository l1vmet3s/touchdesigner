# sourceCTRL -- build5: EXPORT (0.4.0, despues de build6). Ejecutar en una COPIA sin conexiones (p. ej. /project1/test_box/sourceCTRL), nunca en la instancia del autor.
# Deja el modulo como sale del .tox: todo a su default de diseno (Provider Wikipedia, Article, ca, Query Barcelona, Terms Mode Manual,
# Auto y Reroll on Beat Off), sin estado (storage, trabajos, textos de resultado), vigilantes apagados y Target = readGEN por nombre pelado.
# Despues: comp.save(.../tox/CTRL/sourceCTRL.tox), tools/sign_tox.py (sign_all(root, only=['sourceCTRL'])) y carga en frio para comprobar.
comp = me.parent()
core = comp.op('core').module
core.JOBS.pop(comp.path, None)
for k in list(comp.storage.keys()):
	comp.unstore(k)
for e in ('exec_poll', 'exec_auto'):
	if comp.op(e) is not None:
		comp.op(e).par.framestart = False
cs = comp.op('const_state')
for k in range(cs.seq.const.numBlocks):
	getattr(cs.par, 'const%dvalue' % k).val = 0
RO_CLEAR = ('Status', 'Title', 'Item', 'Credit', 'Srclicense', 'Srcurl', 'Chars', 'Termsout')
for pg in comp.customPages:
	if pg.name == 'About':
		continue
	for p in pg.pars:
		if p.name == 'Target' or p.style in ('Pulse', 'Momentary', 'Sequence'):
			continue
		ro = p.readOnly
		if ro:
			p.readOnly = False
		if p.mode == ParMode.CONSTANT:
			p.val = p.default
		if ro:
			p.readOnly = True
comp.par.Target = 'readGEN'
comp.par.Target.default = 'readGEN'
core.refresh_menus(comp)
comp.par.Mode = 'article'
comp.clearScriptErrors(recurse=True)
comp.showCustomOnly = True
print('build5: listo para guardar')
