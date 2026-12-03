# faceTrackGEN — build1: motor de detección (fase 1)
# Ejecutar DENTRO del COMP (Text DAT build1 → Run Script). Idempotente.
#
# Crea:
#   in1 → fit_detect → stamp_frame → ndiout_detect / spoutout_detect   (vídeo al detector)
#   oscin_data (+ oscin_callbacks) → table_faces → datto_faces → chopto_boxes → null_boxes
#   oscout_ctl                                                         (control al detector)
#   FaceTrackExt (extensión: lanza, vigila y reinicia facetrack.py)
#   exec_detector (frame start / start / exit), param_exec
# Páginas: Detector, Transport, Status.
#
# Textura null_boxes (32-bit float, ancho = nº de caras, 2 filas):
#   fila 0: R=xc  G=yc  B=w  A=h      (0..1, origen ARRIBA-IZQUIERDA)
#   fila 1: R=id  G=conf B=slot A=libre

comp = me.parent()
DEFAULT_FOLDER = ''   # vacío = FACETRACK_HOME (lo guarda tools/facedetect/install.bat)

def setpar(o, name, val):
	p = getattr(o.par, name, None)
	if p is None:
		print('build1: AVISO, {} no tiene par {}'.format(o.path, name))
		return None
	p.val = val
	return p

def setexpr(o, name, expr):
	p = getattr(o.par, name, None)
	if p is None:
		print('build1: AVISO, {} no tiene par {}'.format(o.path, name))
		return
	p.expr = expr
	p.mode = ParMode.EXPRESSION

def make(optype, name, x, y):
	o = comp.op(name)
	if o is not None and o.OPType != optype.__name__:
		o.destroy()
		o = None
	if o is None:
		o = comp.create(optype, name)
	o.nodeX, o.nodeY = x, y
	o.viewer = True
	return o

def text(name, x, y, lang, body):
	d = make(textDAT, name, x, y)
	d.par.language = lang
	d.text = body
	return d

# ---------------------------------------------------------------------------
# 0. Parar un detector previo antes de reconstruir
# ---------------------------------------------------------------------------
try:
	comp.ext.FaceTrackExt.Stop()
except Exception:
	pass

# ---------------------------------------------------------------------------
# 1. Parámetros
# ---------------------------------------------------------------------------

# --- conservar los valores del usuario al reconstruir páginas -----------------
def snapshot(pages, skip=()):
	saved = {}
	for pg in comp.customPages:
		if pg.name in pages:
			for p in pg.pars:
				if p.readOnly or p.style == 'Pulse' or p.name in skip:
					continue
				saved[p.name] = (p.mode, p.expr, p.val)
	return saved

def restore(saved):
	for name, (mode, expr, val) in saved.items():
		p = getattr(comp.par, name, None)
		if p is None:
			continue
		try:
			if mode == ParMode.EXPRESSION:
				p.expr = expr
				p.mode = mode
			elif p.isMenu and str(val) not in p.menuNames:
				print('restore: %s=%r ya no es válido, queda %r' % (name, val, p.val))
			else:
				p.val = val
		except Exception as e:
			print('restore: AVISO', name, e)

saved = snapshot(('Detector', 'Transport', 'Status'), skip=('Run',))
for pg in list(comp.customPages):
	if pg.name in ('Detector', 'Transport', 'Status'):
		pg.destroy()

def menu(page, name, label, names, labels, default):
	p = page.appendMenu(name, label=label)[0]
	p.menuNames, p.menuLabels = names, labels
	p.default = p.val = default
	return p

def num(page, kind, name, label, default, lo, hi, clamp=True):
	p = (page.appendFloat if kind == 'f' else page.appendInt)(name, label=label)[0]
	p.default = p.val = default
	p.normMin, p.normMax = lo, hi
	p.min, p.max = lo, hi
	p.clampMin = p.clampMax = clamp
	return p

pg = comp.appendCustomPage('Detector')
p = pg.appendToggle('Run', label='Run Detector')[0]; p.default = p.val = False
pg.appendPulse('Restart', label='Restart')
menu(pg, 'Target', 'Target', ['face', 'body', 'head'], ['Face', 'Body', 'Head (pose)'], 'face')
num(pg, 'f', 'Conf', 'Confidence', 0.35, 0.05, 0.95)
menu(pg, 'Imgsz', 'Inference Size', ['320', '416', '512', '640', '800', '960'],
     ['320', '416', '512', '640', '800', '960'], '640')
num(pg, 'i', 'Maxfaces', 'Max Detections', 64, 1, 128)
menu(pg, 'Device', 'Device', ['0', 'cpu'], ['GPU', 'CPU'], '0')
num(pg, 'f', 'Hold', 'Hold (s)', 0.5, 0.0, 5.0)
num(pg, 'f', 'Minsize', 'Min Size', 0.0, 0.0, 0.5)   # alto mínimo, fracción de la imagen

pg = comp.appendCustomPage('Transport')
menu(pg, 'Transport', 'Transport', ['spout', 'ndi'], ['Spout', 'NDI'], 'spout')
p = pg.appendStr('Sourcename', label='Source Name')[0]; p.default = p.val = 'TD-DETECT'
menu(pg, 'Detectres', 'Detect Size', ['640', '960', '1280'],
     ['640 px', '960 px', '1280 px'], '960')   # lado largo; el otro mantiene el aspecto de in1
num(pg, 'i', 'Dataport', 'Data Port (in)', 7000, 1024, 65535)
num(pg, 'i', 'Ctlport', 'Control Port (out)', 7001, 1024, 65535)
p = pg.appendFolder('Detectorfolder', label='Detector Folder')[0]; p.default = p.val = DEFAULT_FOLDER
pg.appendPulse('Check', label='Check Installation')

pg = comp.appendCustomPage('Status')
for name, label, kind in (('Status', 'Status', 's'), ('Install', 'Installation Check', 's'), ('Fps', 'Detector FPS', 'f'),
                          ('Inferms', 'Inference (ms)', 'f'), ('Latency', 'Latency (frames)', 'i'),
                          ('Count', 'Detections', 'i')):
	p = (pg.appendStr if kind == 's' else pg.appendFloat if kind == 'f' else pg.appendInt)(name, label=label)[0]
	p.readOnly = True
restore(saved)
print('build1: parámetros OK')

# ---------------------------------------------------------------------------
# 2. Vídeo hacia el detector (con sello de frame)
# ---------------------------------------------------------------------------
inp = make(inTOP, 'in1', 0, 0)

fit = make(fitTOP, 'fit_detect', 175, 0)
fit.inputConnectors[0].connect(inp)
# Mismo aspecto que in1: las coordenadas normalizadas del detector valen tal cual
# sobre la imagen original (con Fit Best y otro aspecto habría bandas y desfase).
setpar(fit, 'fit', 'fill')
setpar(fit, 'outputresolution', 'custom')
SIDE = "int(parent().par.Detectres.eval()) / max(op('in1').width, op('in1').height, 1)"
setexpr(fit, 'resolutionw', "max(128, int(round(op('in1').width * %s / 2.0)) * 2)" % SIDE)
setexpr(fit, 'resolutionh', "max(8, int(round(op('in1').height * %s / 2.0)) * 2)" % SIDE)

STAMP = '''// stamp_frame: graba el nº de frame (16 bits) en la fila superior izquierda.
// Celdas de 8x8 px, blanco = 1, negro = 0, bit 0 a la izquierda.
// Lo lee facetrack.py para medir la latencia real del detector.
uniform vec4 uFrame;   // x = frame % 65536
out vec4 fragColor;
void main()
{
	vec4 c = texture(sTD2DInputs[0], vUV.st);
	vec2 res = uTD2DInfos[0].res.zw;
	vec2 px = vec2(vUV.s * res.x, (1.0 - vUV.t) * res.y);
	if (px.y < 8.0 && px.x < 128.0)
	{
		int b = int(px.x / 8.0);
		int f = int(uFrame.x + 0.5);
		float bit = float((f >> b) & 1);
		c = vec4(vec3(bit), 1.0);
	}
	fragColor = TDOutputSwizzle(c);
}
'''
text('stamp_frame_pixel', 350, 150, 'glsl', STAMP)
st = make(glslTOP, 'stamp_frame', 350, 0)
st.inputConnectors[0].connect(fit)
setpar(st, 'pixeldat', 'stamp_frame_pixel')
setpar(st, 'vec0name', 'uFrame')
setexpr(st, 'vec0valuex', 'absTime.frame % 65536')

ndi = make(ndioutTOP, 'ndiout_detect', 525, 75)
ndi.inputConnectors[0].connect(st)
setexpr(ndi, 'name', 'parent().par.Sourcename.eval()')
setexpr(ndi, 'active', "parent().par.Run.eval() and parent().par.Transport.eval() == 'ndi'")

spo = make(syphonspoutoutTOP, 'spoutout_detect', 525, -75)
spo.inputConnectors[0].connect(st)
setexpr(spo, 'sendername', 'parent().par.Sourcename.eval()')
setexpr(spo, 'active', "parent().par.Run.eval() and parent().par.Transport.eval() == 'spout'")

# ---------------------------------------------------------------------------
# 3. Datos desde el detector → tabla → textura de cajas
# ---------------------------------------------------------------------------
text('oscin_callbacks', 0, -400, 'python', '''# Reenvía cada mensaje del detector a la extensión.
def onReceiveOSC(dat, rowIndex, message, byteData, timeStamp, address, args, peer):
	parent().OnOSC(address, args)
	return
''')
oi = make(oscinDAT, 'oscin_data', 0, -250)
setexpr(oi, 'port', 'parent().par.Dataport.eval()')
setpar(oi, 'callbacks', 'oscin_callbacks')
setpar(oi, 'clamp', True)       # la tabla no crece sin fin: los datos van por callback
setpar(oi, 'maxlines', 4)

tf = make(tableDAT, 'table_faces', 175, -250)
tf.clear()
tf.appendRow(['xc', 'yc', 'w', 'h', 'id', 'conf', 'slot', 'spare'])
tf.appendRow([0, 0, 0, 0, -1, 0, -1, 0])

# v2: filas de menor a mayor alto → en todo lo instanciado (overlay, Augment…) las caras más grandes
# (más cerca) quedan encima. Las columnas de null_boxes siguen este orden (script_lines también).
sf = make(sortDAT, 'sort_faces', 350, -100)
sf.inputConnectors[0].connect(tf)
setpar(sf, 'sortmethod', 'colname')
setpar(sf, 'name', 'h')
setpar(sf, 'order', 'nums')
setpar(sf, 'preservefirst', True)

dc = make(dattoCHOP, 'datto_faces', 350, -250)
setpar(dc, 'dat', 'sort_faces')
setpar(dc, 'output', 'chanpercol')
setpar(dc, 'firstrow', 'names')
setpar(dc, 'firstcolumn', 'values')

ct = make(choptoTOP, 'chopto_boxes', 525, -250)
setpar(ct, 'chop', 'datto_faces')
setpar(ct, 'dataformat', 'rgba')
setpar(ct, 'format', 'rgba32float')

nb = make(nullTOP, 'null_boxes', 700, -250)
nb.inputConnectors[0].connect(ct)

oo = make(oscoutDAT, 'oscout_ctl', 0, -550)
setpar(oo, 'address', '127.0.0.1')
setexpr(oo, 'port', 'parent().par.Ctlport.eval()')

# ---------------------------------------------------------------------------
# 4. Extensión de supervisión
# ---------------------------------------------------------------------------
EXT = '''# FaceTrackExt — lanza, vigila y controla tools/facedetect/facetrack.py
import os
import subprocess
import time


class FaceTrackExt:
	CTL_PARS = ('Target', 'Conf', 'Imgsz', 'Maxfaces', 'Device')
	RESTART_PARS = ('Transport', 'Sourcename', 'Dataport', 'Ctlport', 'Detectorfolder')

	def __init__(self, ownerComp):
		self.owner = ownerComp
		self.proc = None
		self.started_t = 0.0
		self.last_faces_t = 0.0
		self.last_status_t = 0.0
		self.last_tick = 0.0
		self.next_restart = 0.0
		self.fails = 0
		self.lat = []
		self.slots = {}
		self.seen = {}
		self._kill_stale()

	# ---- rutas ------------------------------------------------------------
	# Detector Folder vacío → FACETRACK_HOME. Se lee del registro (HKCU\Environment)
	# además de os.environ: así vale justo después de instalar, sin reiniciar TD.
	def _home(self):
		v = os.environ.get('FACETRACK_HOME', '')
		try:
			import winreg
			with winreg.OpenKey(winreg.HKEY_CURRENT_USER, 'Environment') as k:
				v = winreg.QueryValueEx(k, 'FACETRACK_HOME')[0] or v
		except OSError:
			pass
		return v

	def _folder(self):
		v = self.owner.par.Detectorfolder.eval().strip()
		return v if v else self._home()

	def OverlayFolder(self):
		p = getattr(self.owner.par, 'Overlayfolder', None)
		v = p.eval().strip() if p is not None else ''
		if v:
			return v
		h = self._folder()
		return os.path.join(h, 'overlays_demo').replace(os.sep, '/') if h else ''

	def _python(self):
		return os.path.join(self._folder(), '.venv', 'Scripts', 'python.exe')

	def _script(self):
		return os.path.join(self._folder(), 'facetrack.py')

	# ---- proceso ----------------------------------------------------------
	def IsRunning(self):
		return self.proc is not None and self.proc.poll() is None

	def Start(self):
		if self.IsRunning():
			return
		if not self._folder():
			self._status('sin Detector Folder: ejecuta tools/facedetect/install.bat')
			return
		py, sc = self._python(), self._script()
		for path in (py, sc):
			if not os.path.isfile(path):
				self._status('falta %s (ejecuta install.bat)' % path)
				return
		p = self.owner.par
		args = [py, '-u', sc,
				'--transport', p.Transport.eval(),
				'--source-name', p.Sourcename.eval(),
				'--target', p.Target.eval(),
				'--conf', str(p.Conf.eval()),
				'--imgsz', p.Imgsz.eval(),
				'--max', str(p.Maxfaces.eval()),
				'--device', p.Device.eval(),
				'--data-port', str(p.Dataport.eval()),
				'--ctl-port', str(p.Ctlport.eval())]
		log = open(os.path.join(self._folder(), 'facetrack.log'), 'a', encoding='utf-8')
		log.write('\\n==== arranque desde TD %s ====\\n' % time.strftime('%Y-%m-%d %H:%M:%S'))
		log.flush()
		self.proc = subprocess.Popen(args, cwd=self._folder(), stdout=log, stderr=subprocess.STDOUT,
									 creationflags=subprocess.CREATE_NO_WINDOW)
		log.close()
		self.owner.store('detector_pid', self.proc.pid)
		self.owner.store('detector_owner', self.owner.path)    # una copia del COMP hereda el storage
		self.started_t = time.time()
		self.last_status_t = 0.0
		self._status('arrancando (cargando modelo)')

	def Stop(self):
		if self.proc is None:
			return
		try:
			self.SendOSC('/ft/ctl/quit', [1])
			self.proc.wait(timeout=2.0)
		except Exception:
			try:
				self.proc.kill()
			except Exception:
				pass
		self.proc = None
		self.owner.unstore('detector_pid')
		self._clear_faces()
		self._status('detenido')

	def Restart(self):
		self.Stop()
		self.fails = 0
		self.next_restart = 0.0
		if self.owner.par.Run.eval():
			self.Start()

	def _kill_stale(self):
		# Si la extensión se reinicia, el Popen anterior se pierde: matamos el huérfano.
		pid = self.owner.fetch('detector_pid', None, search=False)
		if not pid:
			return
		if self.owner.fetch('detector_owner', self.owner.path, search=False) != self.owner.path:
			# storage heredado al copiar el COMP: ese proceso es de la instancia original, no se toca
			self.owner.unstore('detector_pid')
			self.owner.unstore('detector_owner')
			return
		try:
			out = subprocess.run(['tasklist', '/FI', 'PID eq %d' % pid, '/FO', 'CSV', '/NH'],
								 capture_output=True, text=True,
								 creationflags=subprocess.CREATE_NO_WINDOW).stdout
			if 'python' in out.lower():
				subprocess.run(['taskkill', '/F', '/T', '/PID', str(pid)], capture_output=True,
							   creationflags=subprocess.CREATE_NO_WINDOW)
				print('faceTrackGEN: detector huérfano %d detenido' % pid)
		except Exception as e:
			print('faceTrackGEN: no pude comprobar pid', pid, e)
		self.owner.unstore('detector_pid')

	# ---- control ----------------------------------------------------------
	def SendOSC(self, address, values):
		self.owner.op('oscout_ctl').sendOSC(address, values)

	def SendControl(self):
		p = self.owner.par
		self.SendOSC('/ft/ctl/target', [p.Target.eval()])
		self.SendOSC('/ft/ctl/conf', [float(p.Conf.eval())])
		self.SendOSC('/ft/ctl/imgsz', [int(p.Imgsz.eval())])
		self.SendOSC('/ft/ctl/max', [int(p.Maxfaces.eval())])
		self.SendOSC('/ft/ctl/device', [p.Device.eval()])

	def OnParChange(self, par):
		if par.name == 'Run':
			if par.eval():
				self.fails = 0
				self.next_restart = 0.0
				self.Start()
			else:
				self.Stop()
		elif par.name in self.CTL_PARS and self.IsRunning():
			self.SendControl()
		elif par.name in self.RESTART_PARS and self.IsRunning():
			self.restart_at = time.time() + 0.7     # agrupa varios cambios en un solo reinicio
		elif par.name in ('Overlayfolder', 'Overlayres'):
			self.LoadOverlays()

	def OnPulse(self, par):
		if par.name == 'Restart':
			self.Restart()
		elif par.name == 'Reloadoverlays':
			self.LoadOverlays()
		elif par.name == 'Check':
			self.Check()

	# ---- diagnóstico (check_env.py) sin bloquear el render ---------------
	def Check(self):
		py = self._python()
		sc = os.path.join(self._folder(), 'check_env.py')
		if not (self._folder() and os.path.isfile(py) and os.path.isfile(sc)):
			self._install('check: falta el entorno, ejecuta tools/facedetect/install.bat')
			return
		if getattr(self, 'check_proc', None) is not None and self.check_proc.poll() is None:
			return
		self.check_out = os.path.join(self._folder(), 'check.log')
		with open(self.check_out, 'w', encoding='utf-8') as f:
			self.check_proc = subprocess.Popen([py, '-u', sc], cwd=self._folder(), stdout=f,
											   stderr=subprocess.STDOUT, creationflags=subprocess.CREATE_NO_WINDOW)
		self._install('check: comprobando GPU, modelos y Spout…')

	def _check_poll(self):
		p = getattr(self, 'check_proc', None)
		if p is None or p.poll() is None:
			return
		self.check_proc = None
		import json
		res = None
		try:
			for ln in open(self.check_out, encoding='utf-8', errors='replace'):
				if ln.startswith('RESULT '):
					res = json.loads(ln[7:])
		except Exception as e:
			print('faceTrackGEN: check sin resultado', e)
		if res is None:
			self._install('check: falló, mira %s' % self.check_out)
			return
		gpu = ('GPU ' + res.get('gpu', '')) if res.get('cuda') else 'SIN GPU (CPU)'
		parts = [gpu, '%d/3 modelos' % len(res.get('models', [])),
				 'Spout' if res.get('spout') else 'sin Spout', 'NDI' if res.get('ndi') else 'sin NDI']
		self._install(('check OK · ' if res.get('ok') else 'check con FALLOS · ') + ' · '.join(parts))

	def OnTDStart(self):
		if self.owner.par.Run.eval():
			self.Start()

	# ---- datos del detector ------------------------------------------------
	def OnOSC(self, address, args):
		if address == '/ft/faces':
			self._on_faces(args)
		elif address == '/ft/status':
			self._on_status(args)

	def _on_faces(self, args):
		if len(args) < 2:
			return
		frame, n = int(args[0]), int(args[1])
		minh = self.owner.par.Minsize.eval()
		faces = []
		for i in range(n):
			g = args[2 + i * 6: 8 + i * 6]
			if len(g) < 6:
				break
			fid, xc, yc, w, h, cf = g
			if h < minh:                       # Min Size: fracción de la altura de la imagen
				continue
			faces.append((int(fid), xc, yc, w, h, cf))
		slots = self._assign_slots([f[0] for f in faces])
		t = self.owner.op('table_faces')
		# fila entera de una vez y como texto (clear + appendRow con floats: ~0,5 ms con 50 caras)
		rows = [['%.5f' % xc, '%.5f' % yc, '%.5f' % w, '%.5f' % h, str(fid), '%.3f' % cf, str(slots.get(fid, -1)), '0']
				for fid, xc, yc, w, h, cf in faces] or [['0', '0', '0', '0', '-1', '0', '-1', '0']]
		if t.numRows != len(rows) + 1 or t.numCols != 8:
			t.setSize(len(rows) + 1, 8)
			t.replaceRow(0, ['xc', 'yc', 'w', 'h', 'id', 'conf', 'slot', 'spare'])
		for r, row in enumerate(rows):
			t.replaceRow(r + 1, row)
		self.owner.par.Count.val = len(faces)
		self.last_faces_t = time.time()
		if frame >= 0:
			self.lat.append((absTime.frame - frame) % 65536)
			self.lat = self.lat[-30:]
			self.owner.par.Latency.val = sorted(self.lat)[len(self.lat) // 2]

	def _assign_slots(self, ids):
		# Celda del grid para cada id.
		#   packed: por orden de id (se recolocan al entrar/salir gente)
		#   fixed : cada id conserva su celda mientras exista; la libera tras
		#           Hold + 1 s sin verse (un parpadeo del detector no la pierde)
		p = self.owner.par
		cols = getattr(p, 'Columns', None)
		rows = getattr(p, 'Rows', None)
		cap = (cols.eval() if cols is not None else 5) * (rows.eval() if rows is not None else 4)
		mode = p.Slots.eval() if getattr(p, 'Slots', None) is not None else 'fixed'
		now = time.time()
		if mode == 'packed':
			self.slots = {}
			return {fid: (k if k < cap else -1) for k, fid in enumerate(sorted(i for i in ids if i >= 0))}
		grace = p.Hold.eval() + 1.0
		for fid in ids:
			self.seen[fid] = now
		for fid in list(self.slots):
			if self.slots[fid] >= cap or (fid not in ids and now - self.seen.get(fid, 0) > grace):
				del self.slots[fid]
				self.seen.pop(fid, None)
		used = set(self.slots.values())
		free = (s for s in range(cap) if s not in used)
		for fid in sorted(ids):
			if fid >= 0 and fid not in self.slots:
				s = next(free, None)
				if s is None:
					break
				self.slots[fid] = s
		return self.slots

	# ---- overlay: carga de la carpeta de imágenes en la textura array -----
	# Folder DAT → ov_loader (una imagen cada vez) → ov_fit → tex_overlay (2D array).
	# Una imagen por frame para no bloquear el render; el contenido de la textura
	# no se guarda en el .tox, así que se recarga al arrancar (Tick).
	# Texture 3D TOP: con Replace Single APAGADO es un búfer circular (cada cook
	# mete la entrada en la siguiente capa); ENCENDIDO escribe en replaceindex en
	# cada cook. Por eso: Replace Single on + replaceindex = i antes de cargar la
	# imagen i, y al terminar Active = off para congelar la textura.
	OV_MAX = 64

	def LoadOverlays(self):
		f = self.owner.op('folder_overlay')
		if f is None:
			return
		# El testigo vive en el COMP (no en la instancia): si la extensión se
		# reinicia a mitad de carga, la cadena vieja ve otro testigo y se para.
		job = self.owner.fetch('ov_job', 0, search=False) + 1
		self.owner.store('ov_job', job)
		self.ov_loaded = True
		f.par.refreshpulse.pulse()
		run('args[0]._ov_start(args[1])', self, job, delayFrames=2)

	def _ov_alive(self, job):
		return job == self.owner.fetch('ov_job', 0, search=False)

	def _ov_start(self, job):
		if not self._ov_alive(job):
			return
		f = self.owner.op('folder_overlay')
		paths = [f[r, 'path'].val for r in range(1, f.numRows)][:self.OV_MAX]
		self.owner.par.Overlaycount.val = 0
		if not paths:
			self.owner.par.Overlaystatus.val = 'sin imágenes en la carpeta'
			return
		t = self.owner.op('tex_overlay')
		t.par.active = True
		t.par.replacesingle = True
		t.par.replaceindex = 0
		wait = 1
		if t.par.cachesize.eval() != len(paths):
			# Cambiar el tamaño reasigna la textura unos frames después y borraría
			# las primeras capas: se espera antes de empezar. (Sin Reset: cada capa
			# se sobrescribe igualmente.)
			t.par.cachesize = len(paths)
			t.cook(force=True)
			wait = 6
		self.ov_paths = paths
		run('args[0]._ov_step(args[1], 0, 0)', self, job, delayFrames=wait)

	def _ov_step(self, job, i, tries):
		# Una imagen por llamada: abrir → comprobar → copiar a la capa i → siguiente.
		if not self._ov_alive(job):
			return
		n = len(self.ov_paths)
		path = self.ov_paths[i]
		t = self.owner.op('tex_overlay')
		ld = self.owner.op('ov_loader')
		if tries == 0:
			# replaceindex se aplica con UN cook de retraso: se fija y se cocina con
			# la imagen anterior aún cargada (reescribe la capa anterior consigo misma);
			# solo después se cambia la imagen. Sin esto todo queda una capa desplazado.
			t.par.replaceindex = i
			t.cook(force=True)
		if ld.par.file.eval() != path:
			ld.par.file = path
		ld.cook(force=True)
		# (ld.filePath es la ruta del .toe, no la de la imagen)
		if not (ld.isOpen and not ld.isOpening and not ld.isFileOpening):
			if tries < 60:                      # el Movie File In abre en segundo plano
				run('args[0]._ov_step(args[1], args[2], args[3])', self, job, i, tries + 1, delayFrames=1)
				return
			print('faceTrackGEN: no pude abrir', path)
		self.owner.op('ov_fit').cook(force=True)
		t.cook(force=True)                   # Replace Single: escribe la capa i
		self.owner.par.Overlaycount.val = i + 1
		if i + 1 < n:
			self.owner.par.Overlaystatus.val = 'cargando %d / %d' % (i + 1, n)
			run('args[0]._ov_step(args[1], args[2], 0)', self, job, i + 1, delayFrames=1)
		else:
			t.par.active = False             # congelada: ya no se escribe nada más
			self.owner.par.Overlaystatus.val = '%d imágenes' % n

	def _on_status(self, args):
		if len(args) < 5:
			return
		self.last_status_t = time.time()
		self.owner.par.Fps.val = round(float(args[0]), 1)
		self.owner.par.Inferms.val = round(float(args[1]), 1)
		if int(args[4]):
			self._status('ok · %s · %s' % (args[2], args[3]))
		else:
			self._status('esperando vídeo (%s "%s")' % (args[3], self.owner.par.Sourcename.eval()))
		if self.fails and time.time() - self.started_t > 10:
			self.fails = 0

	def _clear_faces(self):
		t = self.owner.op('table_faces')
		if t.numRows > 2 or (t.numRows == 2 and t[1, 'w'].val not in ('0', '0.0')):
			t.clear()
			t.appendRow(['xc', 'yc', 'w', 'h', 'id', 'conf', 'slot', 'spare'])
			t.appendRow([0, 0, 0, 0, -1, 0, -1, 0])
			self.owner.par.Count.val = 0

	def _install(self, s):
		if getattr(self.owner.par, 'Install', None) is not None:
			self.owner.par.Install.val = s

	def _status(self, s):
		if self.owner.par.Status.eval() != s:
			self.owner.par.Status.val = s

	# ---- cada frame -------------------------------------------------------
	def Tick(self):
		now = time.time()
		self._check_poll()
		if getattr(self, 'restart_at', 0.0) and now >= self.restart_at:
			self.restart_at = 0.0
			self.Restart()
		if not getattr(self, 'ov_loaded', False) and self.owner.op('tex_overlay') is not None:
			self.LoadOverlays()
		if self.last_faces_t and now - self.last_faces_t > self.owner.par.Hold.eval():
			self._clear_faces()
			self.last_faces_t = 0.0
		if now - self.last_tick < 0.5:
			return
		self.last_tick = now

		want = self.owner.par.Run.eval()
		if not want:
			return
		if not self.IsRunning():
			if self.proc is not None:                       # se ha caído
				code = self.proc.returncode
				self.proc = None
				self.fails += 1
				self.next_restart = now + min(2 ** self.fails, 30)
				self._status('caído (código %s), reinicio en %d s' % (code, self.next_restart - now))
			elif now >= self.next_restart:
				self.Start()
			return
		if self.last_status_t == 0.0:
			if now - self.started_t > 60:
				self._status('sin respuesta al arrancar, reiniciando')
				self.Restart()
		elif now - self.last_status_t > 5.0:
			self._status('sin respuesta, reiniciando')
			self.Restart()
'''
text('FaceTrackExt', 400, -550, 'python', EXT)
comp.par.ext0object = "op('./FaceTrackExt').module.FaceTrackExt(me)"
comp.par.ext0promote = True

ed = make(executeDAT, 'exec_detector', 600, -550)
for n in ('active', 'start', 'exit', 'framestart'):
	setpar(ed, n, True)
ed.text = '''def onStart():
	parent().OnTDStart()
	return

def onCreate():
	return

def onExit():
	parent().Stop()
	return

def onFrameStart(frame):
	parent().Tick()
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
'''

pe = make(parameterexecuteDAT, 'param_exec', 800, -550)
setpar(pe, 'op', '..')
setpar(pe, 'pars', 'Run Restart Target Conf Imgsz Maxfaces Device Transport Sourcename Dataport Ctlport '
                   'Detectorfolder Overlayfolder Overlayres Reloadoverlays Check')
setpar(pe, 'valuechange', True)
setpar(pe, 'onpulse', True)
pe.text = '''def onValueChange(par, prev):
	parent().OnParChange(par)
	return

def onValuesChanged(changes):
	return

def onPulse(par):
	parent().OnPulse(par)
	return

def onExpressionChange(par, val, prev):
	return

def onExportChange(par, val, prev):
	return

def onEnableChange(par, val, prev):
	return

def onModeChange(par, val, prev):
	return
'''

comp.par.reinitextensions.pulse()
print('build1: hecho')
