def onStart():
	return

def onCreate():
	return

def onExit():
	return

def onFrameStart(frame):
	bank = op('bank').module
	bank.refresh_menu(parent())
	bank.refresh_outs(parent())   # red de seguridad: bloques recién añadidos no siempre avisan a parexec_bank
	bank.auto_step(parent())
	bank.auto_jump(parent())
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
