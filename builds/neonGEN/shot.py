# Hoja de contacto de neonGEN (dentro de TD): shot(comp, [(etiqueta, {par: valor})], ruta.png)
import numpy as np, cv2

def shot(c, sets, path):
	tiles = []
	for label, pars in sets:
		for k, v in pars.items():
			setattr(c.par, k, v)
		c.op('ctl').module.retrace(c)
		for n in ('render1', 'glow_near', 'glow_wide', 'glow_spill', 'render_hw', 'comp', 'over1', 'out1'):
			c.op(n).cook(force=True)
		a = np.flipud(c.op('out1').numpyArray(delayed=False))
		if a.dtype != np.uint8:
			a = (np.clip(a, 0, 1) * 255).astype(np.uint8)
		im = a[..., [2, 1, 0]].copy()
		cv2.putText(im, label, (30, 60), 0, 1.5, (255, 255, 255), 2)
		tiles.append(cv2.resize(im, (640, 360)))
	if len(tiles) % 2:
		tiles.append(np.zeros_like(tiles[0]))
	cv2.imwrite(path, np.vstack([np.hstack(tiles[i:i + 2]) for i in range(0, len(tiles), 2)]))
