# preview de garlandGEN: dibuja con cv2 el trazo (guía, Show Trace). Fase 1: también cable y bombillas; desde la fase 2
# eso lo hace el render en GPU. Solo cocina al cambiar el resultado o un par de la página Preview.
import numpy as np


def onSetupParameters(scriptOp):
	return


def onCook(scriptOp):
	comp = scriptOp.parent()
	W = max(int(scriptOp.par.resolutionw.eval()), 16)
	H = max(int(scriptOp.par.resolutionh.eval()), 16)
	p = comp.par
	res = comp.op('ctl').module.get(comp)
	show = (bool(p.Showtrace.eval()), False, False, 6.0)
	if res is None:
		arr = np.zeros((H, W, 4), np.float32)
	else:
		arr = comp.op('engine').module.preview(res, W, H, *show)
	scriptOp.copyNumpyArray(np.ascontiguousarray(np.flipud(arr)))
	return
