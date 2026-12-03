# perfmonCTRL — build1: medición, parámetros y out1 (fase 1)
# Ejecutar DENTRO del COMP (Text DAT build1 → Run Script). Idempotente; conserva los valores de los pars.
#
#   perform (Perform CHOP: msec, cpumsec, gpu / cpu mem de TouchDesigner) ┐
#   Windows (ctypes: GetSystemTimes, GlobalMemoryStatusEx) · NVIDIA (nvml.dll: uso, VRAM, temperatura) ┴→ util.sample
#   vals (Constant CHOP: un canal por métrica) → null_out → out1 · levels (Constant: nivel por fila, para el tile)
#   util (lógica) · parexec (Active, Reset) · exec (onStart / onCreate → refresh; onFrameStart → watch)

comp = me.parent()
VERSION = '0.1.0'

def setpar(o, name, val):
	p = getattr(o.par, name, None)
	if p is None:
		print('build1: AVISO, {} no tiene par {}'.format(o.path, name))
		return None
	try:
		p.val = val
	except Exception as e:
		print('build1: AVISO, {}.{} = {!r}: {}'.format(o.path, name, val, e))
	return p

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

def connect(dst, idx, src):
	ic = dst.inputConnectors[idx]
	if ic.connections and ic.connections[0].owner != src:
		ic.disconnect()
	if not ic.connections:
		ic.connect(src)

def snapshot(pages):
	saved = {}
	for pg in comp.customPages:
		if pg.name in pages:
			for p in pg.pars:
				if p.readOnly or p.style in ('Pulse', 'Momentary', 'Header'):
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
			elif p.style == 'Menu' and str(val) not in p.menuNames:
				print('restore: %s=%r ya no es válido, queda %r' % (name, val, p.val))
			else:
				p.val = val
		except Exception as e:
			print('restore: AVISO', name, e)

def num(pg, kind, name, label, default, lo, hi, clamp=(False, False), cmin=None, cmax=None):
	p = (pg.appendFloat if kind == 'f' else pg.appendInt)(name, label=label)[0]
	p.normMin, p.normMax = lo, hi
	p.clampMin, p.clampMax = clamp
	if clamp[0]:
		p.min = lo if cmin is None else cmin
	if clamp[1]:
		p.max = hi if cmax is None else cmax
	p.default = p.val = default
	return p

def menu(pg, name, label, names, labels, default):
	p = pg.appendMenu(name, label=label)[0]
	p.menuNames, p.menuLabels = names, labels
	p.default = p.val = default
	return p

def toggle(pg, name, label, default=False):
	p = pg.appendToggle(name, label=label)[0]
	p.default = p.val = default
	return p

def text(pg, name, label, default='', ro=False):
	p = pg.appendStr(name, label=label)[0]
	p.default = p.val = default
	p.readOnly = ro
	return p

# ---------------------------------------------------------------------------
# 1. Parámetros
# ---------------------------------------------------------------------------
PAGES = ('Monitor', 'Alerts', 'Info', 'About')
saved = snapshot(PAGES)
for pg in list(comp.customPages):
	if pg.name in PAGES:
		pg.destroy()

pg = comp.appendCustomPage('Monitor')
toggle(pg, 'Active', 'Active', True)
menu(pg, 'Rate', 'Update Rate', ['1', '2', '4', '10'], ['1 Hz', '2 Hz', '4 Hz', '10 Hz'], '4')
num(pg, 'f', 'Smooth', 'Smooth (s)', 0.5, 0.0, 3.0, (True, False), cmin=0.0)
toggle(pg, 'Showfps', 'Show FPS', True)
toggle(pg, 'Showcpu', 'Show CPU', True)
toggle(pg, 'Showram', 'Show RAM', True)
toggle(pg, 'Showgpu', 'Show GPU', True)
num(pg, 'i', 'History', 'History (s)', 30, 5, 120, (True, True), cmin=5, cmax=300)
pg.appendPulse('Reset', label='Reset Dropped / Peaks')

pg = comp.appendCustomPage('Alerts')
num(pg, 'f', 'Fpswarn', 'FPS Warn (% of target)', 95.0, 50.0, 100.0, (True, True), cmin=1.0, cmax=100.0)
num(pg, 'f', 'Fpsalert', 'FPS Alert (% of target)', 80.0, 50.0, 100.0, (True, True), cmin=1.0, cmax=100.0)
num(pg, 'f', 'Loadwarn', 'Load Warn (%)', 75.0, 50.0, 100.0, (True, True), cmin=1.0, cmax=100.0)
num(pg, 'f', 'Loadalert', 'Load Alert (%)', 90.0, 50.0, 100.0, (True, True), cmin=1.0, cmax=100.0)
num(pg, 'f', 'Tempwarn', 'GPU Temp Warn (C)', 80.0, 50.0, 100.0, (True, False), cmin=1.0)
num(pg, 'f', 'Tempalert', 'GPU Temp Alert (C)', 90.0, 50.0, 100.0, (True, False), cmin=1.0)

pg = comp.appendCustomPage('Info')
for name, label in (('Cpuname', 'CPU'), ('Cores', 'Logical Cores'), ('Ramtotal', 'RAM'), ('Gpuname', 'GPU'),
					('Gpustatus', 'GPU Readings'), ('Status', 'Status')):
	text(pg, name, label, '', ro=True)

pg = comp.appendCustomPage('About')
for name, label, val in (('Version', 'Version', VERSION),
						 ('Module', 'Module', 'perfmonCTRL · Módulo 50 · CTRL'),
						 ('Docs', 'Docs', 'docs/modulos/perfmonCTRL_documentacion.md')):
	text(pg, name, label, val, ro=True)

restore(saved)
print('build1: parámetros OK')

# ---------------------------------------------------------------------------
# 2. Lógica (util). Sin comillas triples ni barras invertidas dentro.
# ---------------------------------------------------------------------------
UTIL = '''# perfmonCTRL util — fase 1: medición y out1
import time, os, math, ctypes
from ctypes import wintypes

CHANS = ('fps', 'fps_target', 'frame_ms', 'frame_max_ms', 'td_cpu_ms', 'dropped', 'dropped_10s',
		 'cpu', 'ram', 'ram_used_gb', 'td_ram_gb', 'gpu', 'vram', 'vram_used_gb', 'td_vram_gb', 'gpu_temp', 'level')
ROWS = ('fps', 'cpu', 'ram', 'gpu')
NA = -1.0
STATE = {}
SYS = {}           # recursos del sistema compartidos por todas las instancias (kernel32, NVML)

def st(comp):
	return STATE.setdefault(comp.path, {})

def _set(p, v):
	if p.eval() != v:
		p.val = v

def _ro(p, v):
	if p.eval() != v:
		p.readOnly = False
		p.val = v
		p.readOnly = True

# ---------- Windows ----------
class _FT(ctypes.Structure):
	_fields_ = [('lo', wintypes.DWORD), ('hi', wintypes.DWORD)]

class _MEM(ctypes.Structure):
	_fields_ = [('dwLength', wintypes.DWORD), ('dwMemoryLoad', wintypes.DWORD),
				('ullTotalPhys', ctypes.c_ulonglong), ('ullAvailPhys', ctypes.c_ulonglong),
				('ullTotalPageFile', ctypes.c_ulonglong), ('ullAvailPageFile', ctypes.c_ulonglong),
				('ullTotalVirtual', ctypes.c_ulonglong), ('ullAvailVirtual', ctypes.c_ulonglong),
				('ullAvailExtendedVirtual', ctypes.c_ulonglong)]

def _k32():
	if 'k32' not in SYS:
		try:
			SYS['k32'] = ctypes.windll.kernel32
		except Exception as e:
			print('perfmonCTRL: sin kernel32', e)
			SYS['k32'] = None
	return SYS['k32']

def cpu_times():
	# (idle, total) del sistema en unidades de 100 ns; None si no se puede leer
	k = _k32()
	if k is None:
		return None
	i, kk, u = _FT(), _FT(), _FT()
	if not k.GetSystemTimes(ctypes.byref(i), ctypes.byref(kk), ctypes.byref(u)):
		return None
	f = lambda x: (x.hi << 32) | x.lo
	return f(i), f(kk) + f(u)

def ram():
	# (% en uso, usada GB, total GB)
	k = _k32()
	if k is None:
		return NA, NA, NA
	m = _MEM()
	m.dwLength = ctypes.sizeof(_MEM)
	if not k.GlobalMemoryStatusEx(ctypes.byref(m)):
		return NA, NA, NA
	g = float(2 ** 30)
	return float(m.dwMemoryLoad), (m.ullTotalPhys - m.ullAvailPhys) / g, m.ullTotalPhys / g

def cpu_name():
	try:
		import winreg
		key = chr(92).join(('HARDWARE', 'DESCRIPTION', 'System', 'CentralProcessor', '0'))
		k = winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, key)
		return str(winreg.QueryValueEx(k, 'ProcessorNameString')[0]).strip()
	except Exception:
		return 'unknown'

# ---------- NVIDIA (nvml.dll, viene con el driver) ----------
class _UTIL(ctypes.Structure):
	_fields_ = [('gpu', ctypes.c_uint), ('memory', ctypes.c_uint)]

class _VMEM(ctypes.Structure):
	_fields_ = [('total', ctypes.c_ulonglong), ('free', ctypes.c_ulonglong), ('used', ctypes.c_ulonglong)]

class _VMEM2(ctypes.Structure):
	# la v2 separa la memoria reservada por el driver (la v1 la cuenta como usada: ~150 MB de más frente a nvidia-smi)
	_fields_ = [('version', ctypes.c_uint), ('total', ctypes.c_ulonglong), ('reserved', ctypes.c_ulonglong),
				('free', ctypes.c_ulonglong), ('used', ctypes.c_ulonglong)]

def vmem(d, h):
	# (usada, total) en bytes; v2 si el driver la tiene, si no v1; None si falla
	try:
		m = _VMEM2()
		m.version = ctypes.sizeof(_VMEM2) | (2 << 24)
		if d.nvmlDeviceGetMemoryInfo_v2(h, ctypes.byref(m)) == 0 and m.total > 0:
			return m.used, m.total
	except Exception:
		pass
	m = _VMEM()
	if d.nvmlDeviceGetMemoryInfo(h, ctypes.byref(m)) == 0 and m.total > 0:
		return m.used, m.total
	return None

def nvml(retry=False):
	# {'dll', 'h', 'name'} o None (GPU no NVIDIA o sin driver); se intenta una vez (o con Reset)
	if 'nv' in SYS and not retry:
		return SYS['nv']
	SYS['nv'] = None
	paths = [os.path.join(os.environ.get('SystemRoot', 'C:' + chr(92) + 'Windows'), 'System32', 'nvml.dll'),
			 os.path.join(os.environ.get('ProgramFiles', ''), 'NVIDIA Corporation', 'NVSMI', 'nvml.dll')]
	for p in paths:
		if not os.path.exists(p):
			continue
		try:
			d = ctypes.WinDLL(p)
			if d.nvmlInit_v2() != 0:
				continue
			h = ctypes.c_void_p()
			if d.nvmlDeviceGetHandleByIndex_v2(0, ctypes.byref(h)) != 0:
				continue
			nb = ctypes.create_string_buffer(96)
			d.nvmlDeviceGetName(h, nb, 96)
			SYS['nv'] = {'dll': d, 'h': h, 'name': nb.value.decode('utf-8', 'replace')}
			break
		except Exception as e:
			print('perfmonCTRL: NVML', p, e)
	return SYS['nv']

def gpu():
	# (% uso, VRAM %, VRAM usada GB, total GB, temperatura C); NA lo que no se pueda leer
	nv = nvml()
	if nv is None:
		return NA, NA, NA, NA, NA
	d, h = nv['dll'], nv['h']
	u, t = _UTIL(), ctypes.c_uint()
	g = float(2 ** 30)
	use = float(u.gpu) if d.nvmlDeviceGetUtilizationRates(h, ctypes.byref(u)) == 0 else NA
	mm = vmem(d, h)
	if mm is not None:
		vp, vu, vt = 100.0 * mm[0] / mm[1], mm[0] / g, mm[1] / g
	else:
		vp = vu = vt = NA
	temp = float(t.value) if d.nvmlDeviceGetTemperature(h, 0, ctypes.byref(t)) == 0 else NA
	return use, vp, vu, vt, temp

# ---------- muestreo ----------
def level_hi(v, warn, alert):
	# nivel para algo que es peor cuanto más alto (carga, temperatura); NA = 0
	if v < 0:
		return 0
	return 2 if v >= alert else (1 if v >= warn else 0)

def levels(comp, v):
	p = comp.par
	tgt = v['fps_target'] if v['fps_target'] > 0 else 60.0
	r = 100.0 * v['fps'] / tgt
	lf = 2 if r < p.Fpsalert.eval() else (1 if r < p.Fpswarn.eval() else 0)
	lw, la = p.Loadwarn.eval(), p.Loadalert.eval()
	lc = level_hi(v['cpu'], lw, la)
	lr = level_hi(v['ram'], lw, la)
	lg = max(level_hi(v['gpu'], lw, la), level_hi(v['vram'], lw, la),
			 level_hi(v['gpu_temp'], p.Tempwarn.eval(), p.Tempalert.eval()))
	return {'fps': lf, 'cpu': lc, 'ram': lr, 'gpu': lg}

def smooth(s, name, val, dt, tau):
	# media exponencial con el dt real; NA pasa tal cual (y reinicia)
	prev = s['sm'].get(name)
	if val < 0 or prev is None or prev < 0 or tau <= 0:
		s['sm'][name] = val
		return val
	a = 1.0 - math.exp(-dt / tau)
	s['sm'][name] = prev + (val - prev) * a
	return s['sm'][name]

def sample(comp, t):
	s = st(comp)
	dt = max(1e-3, t - s['t_sample'])
	s['t_sample'] = t
	tau = float(comp.par.Smooth.eval())
	v = {}
	# FPS: frames de verdad desde la última muestra; tiempo de frame (cook) medio y máximo del Perform CHOP
	fr = max(1, s['acc_n'])
	v['fps'] = smooth(s, 'fps', s['acc_n'] / dt, dt, tau)
	v['fps_target'] = float(project.cookRate)
	v['frame_ms'] = smooth(s, 'frame_ms', s['acc_ms'] / fr, dt, tau)
	# el peor frame de los últimos 2 s (sin suavizar: con la media suavizada, un máximo de una sola muestra salía menor)
	mx = s.setdefault('maxes', [])
	mx.append((t, s['acc_max']))
	while mx and t - mx[0][0] > 2.0:
		mx.pop(0)
	v['frame_max_ms'] = max(m for _, m in mx)
	v['td_cpu_ms'] = smooth(s, 'td_cpu_ms', s['acc_cpu'] / fr, dt, tau)
	s['acc_n'] = 0
	s['acc_ms'] = s['acc_cpu'] = s['acc_max'] = 0.0
	# frames perdidos: total desde Reset y en los últimos 10 s
	drops = s['drops']
	while drops and t - drops[0][0] > 10.0:
		drops.pop(0)
	v['dropped'] = float(s['dropped'])
	v['dropped_10s'] = float(sum(n for _, n in drops))
	# CPU del sistema
	ct = cpu_times()
	cpu = NA
	if ct is not None and s.get('ct') is not None:
		di, dtot = ct[0] - s['ct'][0], ct[1] - s['ct'][1]
		if dtot > 0:
			cpu = max(0.0, min(100.0, 100.0 * (1.0 - di / dtot)))
	s['ct'] = ct
	v['cpu'] = smooth(s, 'cpu', cpu, dt, tau)
	# RAM
	rp, ru, rt = ram()
	v['ram'], v['ram_used_gb'] = rp, ru
	pf = comp.op('perform')
	def pv(name):
		c = pf.chan(name)
		return float(c.eval()) if c is not None else NA
	tr = pv('cpu_mem_used')
	v['td_ram_gb'] = tr / 1024.0 if tr >= 0 else NA
	# GPU
	gu, vp, vu, vt, temp = gpu()
	v['gpu'] = smooth(s, 'gpu', gu, dt, tau)
	v['vram'], v['vram_used_gb'] = vp, vu
	tv = pv('gpu_mem_used')
	v['td_vram_gb'] = tv / 1024.0 if tv >= 0 else NA
	v['gpu_temp'] = temp
	# niveles: el peor de las filas que se muestran
	lv = levels(comp, v)
	show = {'fps': comp.par.Showfps.eval(), 'cpu': comp.par.Showcpu.eval(),
			'ram': comp.par.Showram.eval(), 'gpu': comp.par.Showgpu.eval()}
	v['level'] = float(max([lv[k] for k in ROWS if show[k]] or [0]))
	s['v'], s['lv'], s['rt'], s['vt'] = v, lv, rt, vt
	write(comp, v, lv)
	for f in SAMPLE_HOOKS:
		f(comp, v, lv)

SAMPLE_HOOKS = []    # enganche de la fase 2 (historial y tile): f(comp, valores, niveles)

def write(comp, v, lv):
	vc = comp.op('vals')
	for i, n in enumerate(CHANS):
		x = v.get(n, NA)
		x = round(x, 3) if x >= 0 else NA
		_set(getattr(vc.par, 'const%dvalue' % i), x)
	lc = comp.op('levels')
	for i, n in enumerate(ROWS):
		_set(getattr(lc.par, 'const%dvalue' % i), float(lv[n]))

def info(comp):
	s = st(comp)
	_ro(comp.par.Cpuname, cpu_name())
	_ro(comp.par.Cores, str(os.cpu_count() or ''))
	rp, ru, rt = ram()
	_ro(comp.par.Ramtotal, '%.1f GB' % rt if rt > 0 else 'unknown')
	nv = nvml()
	_ro(comp.par.Gpuname, nv['name'] if nv else 'unknown (not NVIDIA)')
	_ro(comp.par.Gpustatus, 'NVIDIA (usage, VRAM, temperature)' if nv else 'GPU usage not available: only NVIDIA')

def reset(comp):
	s = st(comp)
	s['dropped'] = 0
	s['drops'] = []
	s['sm'] = {}
	nvml(retry=True)
	info(comp)

def refresh(comp):
	STATE.pop(comp.path, None)
	s = st(comp)
	t = time.perf_counter()
	s.update({'t_sample': t, 't_frame': None, 'f_last': absTime.frame, 'acc_n': 0, 'acc_ms': 0.0, 'acc_cpu': 0.0,
			  'acc_max': 0.0, 'dropped': 0, 'drops': [], 'sm': {}, 'ct': cpu_times()})
	info(comp)
	status(comp)

def status(comp):
	_ro(comp.par.Status, 'Monitoring' if comp.par.Active.eval() else 'Off')

def watch(comp):
	# cada frame: cuenta frames, frames perdidos y el tiempo de cook; cada 1 / Rate s, una muestra
	s = st(comp)
	if 'acc_n' not in s:
		refresh(comp)
		return
	if not comp.par.Active.eval():
		return
	f = absTime.frame
	gap = f - s['f_last']
	s['f_last'] = f
	if gap > 1:
		s['dropped'] += gap - 1
		s['drops'].append((time.perf_counter(), gap - 1))
	pf = comp.op('perform')
	c1, c2 = pf.chan('msec'), pf.chan('cpumsec')
	ms = float(c1.eval()) if c1 is not None else 0.0
	s['acc_n'] += 1
	s['acc_ms'] += ms
	s['acc_cpu'] += float(c2.eval()) if c2 is not None else 0.0
	if ms > s['acc_max']:
		s['acc_max'] = ms
	t = time.perf_counter()
	if t - s['t_sample'] >= 1.0 / float(comp.par.Rate.eval()):
		sample(comp, t)

def on_par(comp, par):
	if par.name == 'Active':
		s = st(comp)
		s['t_sample'] = time.perf_counter()
		s['acc_n'] = 0
		s['acc_ms'] = s['acc_cpu'] = s['acc_max'] = 0.0
		s['f_last'] = absTime.frame
		s['ct'] = cpu_times()
		status(comp)

def on_pulse(comp, par):
	if par.name == 'Reset':
		reset(comp)
'''
u = make(textDAT, 'util', 0, -300)
u.par.language = 'python'
u.text = UTIL

PAREXEC = '''def onValueChange(par, prev):
	op('util').module.on_par(parent(), par)
	return

def onPulse(par):
	op('util').module.on_pulse(parent(), par)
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
pe = make(parameterexecuteDAT, 'parexec', 175, -300)
pe.par.language = 'python'
pe.text = PAREXEC
setpar(pe, 'op', '..')
setpar(pe, 'pars', 'Active Reset')
setpar(pe, 'custom', True)
setpar(pe, 'builtin', False)
setpar(pe, 'valuechange', True)
setpar(pe, 'onpulse', True)
for n in ('expressionchange', 'exportchange', 'enablechange', 'modechange'):
	setpar(pe, n, False)

EXEC = '''def onStart():
	op('util').module.refresh(parent())
	return

def onCreate():
	op('util').module.refresh(parent())
	return

def onExit():
	return

def onFrameStart(frame):
	op('util').module.watch(parent())
	return

def onFrameEnd(frame):
	return
'''
ex = make(executeDAT, 'exec', 350, -300)
ex.par.language = 'python'
ex.text = EXEC
for n, v in (('start', True), ('create', True), ('exit', False), ('framestart', True), ('frameend', False)):
	setpar(ex, n, v)

# ---------------------------------------------------------------------------
# 3. Fuentes y salida
# ---------------------------------------------------------------------------
pf = make(performCHOP, 'perform', 0, 0)
for n in ('fps', 'msec', 'cpumsec', 'gpumemused', 'cpumemused'):
	setpar(pf, n, True)
for n in ('droppedframes', 'totalgpumem', 'gputemp', 'cook', 'mvreadahead', 'activeops', 'deactivatedops', 'totalops',
		  'cookstate', 'cookrealtime', 'cookrate', 'timeslicestep', 'timeslicemsec', 'performmode', 'performfocus',
		  'aclinestatus', 'batterycharging', 'batterylife', 'batterytime', 'activeexpressions', 'optimizedexpression',
		  'cachedexpressions'):
	if getattr(pf.par, n, None) is not None:
		setpar(pf, n, False)

CHANS = ('fps', 'fps_target', 'frame_ms', 'frame_max_ms', 'td_cpu_ms', 'dropped', 'dropped_10s',
		 'cpu', 'ram', 'ram_used_gb', 'td_ram_gb', 'gpu', 'vram', 'vram_used_gb', 'td_vram_gb', 'gpu_temp', 'level')
vc = make(constantCHOP, 'vals', 175, 0)
try:
	vc.seq.const.numBlocks = len(CHANS)
except Exception as e:
	print('build1: AVISO, numBlocks de vals:', e)
for i, n in enumerate(CHANS):
	setpar(vc, 'const%dname' % i, n)
no = make(nullCHOP, 'null_out', 350, 0)
connect(no, 0, vc)
o1 = make(outCHOP, 'out1', 525, 0)
o1.par.label = 'performance'
connect(o1, 0, no)

lc = make(constantCHOP, 'levels', 175, -150)    # 0 bien, 1 aviso, 2 alerta por fila (lo lee el tile de la fase 2)
try:
	lc.seq.const.numBlocks = 4
except Exception as e:
	print('build1: AVISO, numBlocks de levels:', e)
for i, n in enumerate(('fps', 'cpu', 'ram', 'gpu')):
	setpar(lc, 'const%dname' % i, n)

comp.par.opviewer = './null_out'          # fase 2: el tile
comp.showCustomOnly = True

# ---------------------------------------------------------------------------
# 4. Puesta en marcha
# ---------------------------------------------------------------------------
comp.clearScriptErrors(recurse=True)
pe.cook(force=True)
u.module.refresh(comp)
print('build1: hecho')
