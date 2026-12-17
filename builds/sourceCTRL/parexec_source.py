def onValueChange(par, prev):
	comp = par.owner
	core = op('core').module
	if par.name == 'Provider':
		core.refresh_menus(comp)
		core.reset_index(comp)
	elif par.name in ('Mode', 'Query', 'File', 'Date'):
		core.reset_index(comp)
	elif par.name in ('Auto', 'Rerollbeat'):
		core.auto_set(comp)
	elif par.name == 'Autoevery':
		comp.store('sc_turn', None)
	elif par.name == 'Rerollevery':
		comp.store('sc_rturn', None)
	elif par.name in core.TERMS_PARS:                       # recalcula los destacados con lo que ya hay en el Target
		if par.name != 'Termsmode' or par.eval() != 'manual':
			core.analyze_now(comp)
	return

def onPulse(par):
	comp = par.owner
	core = op('core').module
	if par.name == 'Fetch':
		core.request(comp)
	elif par.name == 'Next':
		core.step(comp, 1)
	elif par.name == 'Prev':
		core.step(comp, -1)
	elif par.name == 'Random':
		core.pick_random(comp)
	elif par.name == 'Analyze':
		core.analyze_now(comp)
	elif par.name == 'Reroll':
		core.analyze_now(comp, reroll=True)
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
