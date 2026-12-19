# watch de garlandGEN: Auto = vuelve a trazar cuando la imagen de in1 cambia y se queda quieta. Activo solo con Auto On.
def onFrameStart(frame):
	me.parent().op('ctl').module.watch(me.parent())
	return

def onStart():
	return

def onCreate():
	return

def onExit():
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
