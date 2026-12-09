import json, sys
import numpy as np, cv2
d = json.load(open(sys.argv[1], encoding='utf-8'))
outdir = sys.argv[2]
for key, c in d['cities'].items():
	N = np.array(c['nodes'], dtype=float)
	imgs = []
	for mode in ('g', 'q'):
		P = N[:, 1:3] if mode == 'g' else N[:, 3:5]
		mn, mx = P.min(0), P.max(0)
		S = 900 / max(mx - mn)
		img = np.full((960, 960, 3), 245, np.uint8)
		def tp(p):
			return (int(30 + (p[0] - mn[0]) * S), int(930 - (p[1] - mn[1]) * S))
		for p in c['paths']:
			col = c['lines'][p['line']]['colour']
			try:
				rgb = tuple(int(col[i:i + 2], 16) for i in (1, 3, 5))
			except Exception:
				rgb = (128, 128, 128)
			pts = np.array([tp(P[i]) for i in p['n']], np.int32)
			cv2.polylines(img, [pts], p['closed'], rgb[::-1], 3, cv2.LINE_AA)
		for i, n in enumerate(c['nodes']):
			if n[0] >= 0:
				cv2.circle(img, tp(P[i]), 3, (20, 20, 20), 1, cv2.LINE_AA)
		cv2.putText(img, c['title'] + ' ' + mode, (20, 30), cv2.FONT_HERSHEY_SIMPLEX, 0.8, (0, 0, 0), 2)
		imgs.append(img)
	cv2.imwrite(outdir + '/prev_' + key + '.png', np.hstack(imgs))
