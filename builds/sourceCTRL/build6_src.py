# sourceCTRL -- build6 (0.4.0): destacados automaticos a beat y textos de hasta 20 000 caracteres
# Ejecutar DENTRO del COMP (Text DAT build6 -> Run Script), despues de build1-4. Idempotente.
#   Highlight: Reroll on Beat + Reroll Every (beats): Seed + 1 cada N beats del reloj de readGEN (Random, Least Used u Order Shuffle).
#   Count: el slider llega a 100 (antes 24; escribiendo ya se podia pasar).
#   core: recorta a 20 000 caracteres como mucho (antes 8000), segun el Max Chars del Target.

comp = me.parent()

CORE = '@@core_module.py@@'
PAREXEC = '@@parexec_source.py@@'
EXEC_AUTO = '@@exec_auto.py@@'

if comp.op('core') is None or comp.op('exec_auto') is None or getattr(comp.par, 'Reroll', None) is None:
	raise Exception('build6: ejecuta build1-4 antes')

pg = next(x for x in comp.customPages if x.name == 'Highlight')
if getattr(comp.par, 'Rerollbeat', None) is None:
	p = pg.appendToggle('Rerollbeat', label='Reroll on Beat')[0]
	p.default = p.val = False
if getattr(comp.par, 'Rerollevery', None) is None:
	p = pg.appendMenu('Rerollevery', label='Reroll Every (beats)')[0]
	p.menuNames = ['1', '2', '4', '8', '16', '32', '64']
	p.menuLabels = ['1', '2', '4', '8', '16', '32', '64']
	p.default = p.val = '4'
comp.par.Rerollbeat.enableExpr = comp.par.Termsseed.enableExpr
comp.par.Rerollevery.enableExpr = 'me.par.Rerollbeat'
names = [q.name for q in pg.pars if q.name not in ('Rerollbeat', 'Rerollevery')]
i = names.index('Reroll') + 1
names[i:i] = ['Rerollbeat', 'Rerollevery']
try:
	pg.sort(*names)
except Exception as e:
	print('build6: AVISO, no se pudo ordenar Highlight:', e)

comp.par.Termscount.normMax = 100

comp.op('core').text = CORE
comp.op('parexec_source').text = PAREXEC
comp.op('exec_auto').text = EXEC_AUTO
comp.par.Version.readOnly = False
comp.par.Version.default = comp.par.Version.val = '0.4.0'
comp.par.Version.readOnly = True
comp.clearScriptErrors(recurse=True)
comp.op('core').module.auto_set(comp)
print('build6: hecho')
