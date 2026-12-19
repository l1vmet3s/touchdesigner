# pexec de garlandGEN: un par de Trace / Circuit / Lights / Cable cambia → traza cuando deje de moverse; Retrace = ya.
def onValueChange(par, prev):
	comp = me.parent()
	ctl = comp.op('ctl').module
	if par.name in ctl.TRACE_PARS:
		ctl.mark_dirty(comp)
	return

def onPulse(par):
	comp = me.parent()
	if par.name == 'Hit':
		comp.op('anim').module.fire(comp)
	if par.name == 'Resync':
		if comp.par.Sync.eval() == 'beat':
			comp.op('libclock').module.resync()
		else:
			comp.op('clk_speed').par.resetpulse.pulse()
	if par.name == 'Retrace':
		comp = me.parent()
		comp.op('ctl').module.retrace(comp)
	return

def onExpressionChange(par, val, prev):
	return

def onExportChange(par, val, prev):
	return

def onEnableChange(par, val, prev):
	return

def onModeChange(par, val, prev):
	return
