def onStart():
	comp = parent()
	comp.op('core').module.refresh_menus(comp)
	return

def onCreate():
	comp = parent()
	comp.op('core').module.refresh_menus(comp)
	return

def onExit():
	return

def onFrameStart(frame):
	# encendido solo mientras hay una descarga en curso (core.request lo enciende y core.poll lo apaga)
	op('core').module.poll(parent())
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
