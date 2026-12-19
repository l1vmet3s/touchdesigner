# data_cb de garlandGEN: texturas de datos del render (las escribe ctl.publish solo al cambiar el trazado).
#   bulb_data  1024 × 12 (32f): filas 0-5 = x, y, nx, ny; filas 6-11 = u, tira, nº en la tira, azar
#   cable_data 1024 × 128 (32f): x, y, tipo, empieza
import numpy as np


def onSetupParameters(scriptOp):
	return


def onCook(scriptOp):
	t = scriptOp.parent().op('ctl').module.STATE.get('tex')
	if scriptOp.name == 'bulb_data':
		a = t['bulbs'] if t else np.zeros((12, 1024, 4), np.float32)
	else:
		a = t['cable'] if t else np.zeros((128, 1024, 4), np.float32)
	scriptOp.copyNumpyArray(np.ascontiguousarray(a))
	return
