"""Prepara modnet16.bin, el modelo que cutoutFX lleva dentro (VFS). Con el Python de TouchDesigner:
   python.exe pack_model.py <modnet.onnx original> <carpeta con onnxruntime>
1. onnxruntime fija la entrada a 672x512 y pliega las formas dinámicas (sin eso cv2.dnn no lo carga: falla un Concat).
2. Los pesos pasan a float16 (la mitad de peso); el módulo los devuelve a float32 al cargar.
3. Guarda dónde van alto y ancho en el archivo: el módulo cambia esos bytes para cualquier tamaño múltiplo de 32."""
import sys, os, json, zlib, tempfile
sys.path.insert(0, sys.argv[2])
import numpy as np, onnxruntime as ort

def fixed(h, w):
	o = ort.SessionOptions(); o.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_BASIC
	o.log_severity_level = 3
	for d, v in (('batch_size', 1), ('height', h), ('width', w)): o.add_free_dimension_override_by_name(d, v)
	p = os.path.join(tempfile.gettempdir(), f'cutout_{os.getpid()}.onnx'); o.optimized_model_filepath = p
	ort.InferenceSession(sys.argv[1], o, providers=['CPUExecutionProvider'])
	b = open(p, 'rb').read(); os.remove(p); return b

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

base = fixed(672, 512); H = fixed(704, 512); W = fixed(672, 544)
assert len(base) == len(H) == len(W)
dif = lambda x: np.flatnonzero(np.frombuffer(base, np.uint8) != np.frombuffer(x, np.uint8)).tolist()
pat = []
for ax, idx, v in (('h', dif(H), 672), ('w', dif(W), 512)):
	for i in idx:
		if base[i] == v // 32: pat.append([ax, 'div32', i])                       # int64 (alto o ancho / 32), byte bajo
		elif base[i] == (v & 127 | 128) and base[i + 1] == v >> 7: pat.append([ax, 'varint', i])   # dimensión en 2 bytes
		else: assert base[i] == v >> 7, i
reg = []   # pesos float32 en raw_data: ModelProto.graph(7).initializer(5).{data_type(2)=1, raw_data(9)}
for n, _, a, z in fields(base, 0, len(base)):
	if n != 7: continue
	for n2, _, a2, z2 in fields(base, a, z):
		if n2 != 5: continue
		f = list(fields(base, a2, z2))
		if any(x[0] == 2 and x[1] == 1 for x in f):
			reg += [[x[2], x[3] - x[2]] for x in f if x[0] == 9 and x[3] - x[2] >= 256]
rest, w16, p = [], [], 0
for a, n in reg:
	rest.append(base[p:a]); w16.append(np.frombuffer(base[a:a + n], np.float32).astype(np.float16)); p = a + n
rest.append(base[p:])
w16 = np.concatenate(w16); assert np.isfinite(w16).all()
blob = zlib.compress(b''.join(rest) + w16.tobytes(), 9)
head = json.dumps({'size': len(base), 'reg': reg, 'patch': pat}).encode()
out = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'modnet16.bin')
open(out, 'wb').write(len(head).to_bytes(4, 'little') + head + blob)
print(out, os.path.getsize(out) // 1000, 'KB;', len(reg), 'pesos;', pat)
