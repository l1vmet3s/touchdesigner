def onValueChange(par, prev):
	comp = par.owner
	bank = op('bank').module
	sq = par.sequence
	if sq is not None and sq.name == 'Outs':               # destinos: añadidos, quitados o editados
		bank.refresh_outs(comp)
		bank.reapply(comp)
	elif par.name == 'Outs':
		bank.refresh_outs(comp)
	elif sq is not None or par.name == 'Texts':   # bloques añadidos, quitados o editados
		bank.refresh_menu(comp)
		if par.name.endswith('terms') and par.sequenceBlock is not None and par.sequenceBlock.index == bank.current(comp):
			bank.apply_terms(comp, par.sequenceBlock.index)   # editó los Terms del texto cargado
	elif par.name == 'Preset':
		if comp.fetch('tb_quiet', False, search=False):
			comp.unstore('tb_quiet')
		elif comp.par.Loadonselect.eval():
			bank.load(comp, par.menuIndex)
	elif par.name in ('Auto', 'Everybeats', 'Autosource'):
		comp.unstore('tb_turn')
	elif par.name in ('Jumpauto', 'Jumpevery', 'Jumpsource'):
		comp.unstore('tb_jturn')
	elif par.name in bank.TERMS_PARS:
		if par.name != 'Termsmode' or par.eval() != 'manual':
			bank.apply_terms(comp, bank.current(comp))
	elif par.name in ('Jumpmode', 'Window'):
		bank.write_terms(comp)
	elif par.name == 'Target':
		bank.reapply(comp)
	return

def onPulse(par):
	comp = par.owner
	bank = op('bank').module
	if par.sequenceBlock is not None:                     # Load de un bloque de Texts
		bank.load(comp, par.sequenceBlock.index)
	elif par.name == 'Load':
		bank.load(comp, comp.par.Preset.menuIndex or 0)
	elif par.name == 'Next':
		bank.step(comp, 1)
	elif par.name == 'Prev':
		bank.step(comp, -1)
	elif par.name == 'Random':
		bank.pick_random(comp)
	elif par.name == 'Termnext':
		bank.jump(comp, 1)
	elif par.name == 'Termprev':
		bank.jump(comp, -1)
	elif par.name == 'Reroll':
		bank.reroll(comp)
	return

def onValuesChanged(changes):
	return

def onExpressionChange(par, val, prev):
	return

def onExportChange(par, val, prev):
	return

def onEnableChange(par, val, prev):
	return

def onModeChange(par, val, prev):
	return
