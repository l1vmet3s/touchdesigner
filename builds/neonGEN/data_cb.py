# data_cb de neonGEN: textura de datos del render (la escribe ctl.publish solo al cambiar el trazado).
import numpy as np


def onSetupParameters(scriptOp):
	return


def onCook(scriptOp):
	hw = scriptOp.name == 'hw_data'
	t = scriptOp.parent().op('ctl').module.STATE.get('hw' if hw else 'tex')
	a = t['data'] if t else np.zeros((32 if hw else 128, 1024, 4), np.float32)
	scriptOp.copyNumpyArray(np.ascontiguousarray(a))
	return
