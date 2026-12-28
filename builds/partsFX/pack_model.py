"""Prepara parts16.bin, los modelos que partsFX lleva dentro (VFS). Con el Python de TouchDesigner:
   python.exe tools/parts/convert.py <selfie_multiclass_256x256.tflite> <seg.onnx>
   python.exe pack_model.py <seg.onnx> <face_detector.tflite> <face_landmarks_detector.tflite>
Los pesos float32 de la segmentación pasan a float16; el módulo los devuelve a float32 al cargar."""
import sys, os, json, zlib
import numpy as np

def fields(b, i, end):
	def vi(i):
		v = s = 0
		while True:
			c = b[i]; i += 1; v |= (c & 127) << s; s += 7
			if c < 128: return v, i
	while i < end:
		t, i = vi(i); n, k = t >> 3, t & 7
		if k == 0: v, i = vi(i); yield n, v, i, i
		elif k == 2: l, i = vi(i); yield n, None, i, i + l; i += l
		elif k == 5: yield n, None, i, i + 4; i += 4
		else: yield n, None, i, i + 8; i += 8

base = open(sys.argv[1], 'rb').read()
reg = []
for n, _, a, z in fields(base, 0, len(base)):
	if n != 7: continue
	for n2, _, a2, z2 in fields(base, a, z):
		if n2 != 5: continue
		f = list(fields(base, a2, z2))
		if any(x[0] == 2 and x[1] == 1 for x in f):
			reg += [[x[2], x[3] - x[2]] for x in f if x[0] == 9 and x[3] - x[2] >= 64]
rest, w, p = [], [], 0
for a, n in reg:
	rest.append(base[p:a]); w.append(np.frombuffer(base[a:a + n], np.float32).astype(np.float16)); p = a + n
rest.append(base[p:]); w = np.concatenate(w); assert np.isfinite(w).all()
parts = [b''.join(rest), w.tobytes(), open(sys.argv[2], 'rb').read(), open(sys.argv[3], 'rb').read()]
head = json.dumps({'size': len(base), 'reg': reg, 'parts': [len(x) for x in parts]}).encode()
out = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'parts16.bin')
open(out, 'wb').write(len(head).to_bytes(4, 'little') + head + zlib.compress(b''.join(parts), 9))
print(out, os.path.getsize(out) // 1000, 'KB;', len(reg), 'pesos')
