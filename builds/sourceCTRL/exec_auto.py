# exec_auto: Execute DAT con Frame Start encendido solo mientras Auto esta On (lo enciende core.auto_set).
def onStart():
	op('core').module.auto_set(parent())
	return

def onCreate():
	return

def onExit():
	return

def onFrameStart(frame):
	core = op('core').module
	core.auto_tick(parent())
	core.reroll_tick(parent())
	return

def onFrameEnd(frame):
	return

def onPlayStateChange(state):
	return

def onDeviceChange():
	return

def onProjectPreSave():
	return

def onProjectPostSave():
	return
