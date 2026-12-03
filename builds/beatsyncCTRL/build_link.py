# beatsyncCTRL — build_link: Ableton Link, TD como master de tempo
# Ejecutar DENTRO del COMP (Text DAT build_link → Run Script) después de build2 y ANTES de build3 (export).
# Idempotente. Si se vuelve a ejecutar build2, ejecutar este otra vez (build2 corta el util en su marca y se lleva
# el bloque de Link).
#
#   Sync: Ableton Link (toggle). Con Link On, el módulo es un peer de la sesión Link de la red / del ordenador y
#   publica su BPM como tempo de la sesión: los demás peers (Daslight, Live, ...) lo toman como tempo master.
#   El Ableton Link CHOP de TD no puede hacerlo (solo sigue a la sesión), así que se usa la librería
#   LinkPython-extern (wheel de 385 KB, cp311 win_amd64): NO viaja con el .tox. Se instala una sola vez por
#   ordenador con tools/install_link.bat en  Documentos\l1vmet3s_av\pylibs  (o la carpeta del par Link Library
#   Folder). Sin la librería el módulo sigue funcionando: Link Status = "Library missing".
#
#   · Cada vez que el BPM cambia (apply) se envía a la sesión, y una vez por segundo se comprueba que la sesión
#     sigue en nuestro tempo (si otro peer lo cambia, se vuelve a imponer el de TD: TD es master).
#   · Solo tempo. No se envía fase de beats ni Start / Stop.
#   · Python solo en cada cambio de BPM y 1 vez por segundo mientras Link está On (µs).
#
#   Pars (página Sync): Link, Linklib, Linkstatus (solo lectura), Linkpeers (solo lectura).
#   exec_link (Execute DAT): arranca Link al abrir el proyecto o cargar el .tox con Link On.

comp = me.parent()

def setpar(o, name, val):
	p = getattr(o.par, name, None)
	if p is None:
		print('build_link: AVISO, {} no tiene par {}'.format(o.path, name))
		return None
	try:
		p.val = val
	except Exception as e:
		print('build_link: AVISO, {}.{} = {!r}: {}'.format(o.path, name, val, e))
	return p

def make(optype, name, x, y):
	o = comp.op(name)
	if o is not None and o.OPType != optype.__name__:
		for d in list(o.docked):
			d.dock = None
		o.destroy()
		o = None
	if o is None:
		o = comp.create(optype, name)
	o.nodeX, o.nodeY = x, y
	return o

def page(name):
	for x in comp.customPages:
		if x.name == name:
			return x
	return comp.appendCustomPage(name)

def _get(name, create):
	p = getattr(comp.par, name, None)
	if p is not None:
		return p, False
	return create()[0], True

def toggle(pg, name, label, default):
	p, new = _get(name, lambda: pg.appendToggle(name, label=label))
	p.label = label
	p.default = default
	if new:
		p.val = default
	return p

def folder(pg, name, label):
	p, new = _get(name, lambda: pg.appendFolder(name, label=label))
	p.label = label
	p.default = ''
	if new:
		p.val = ''
	return p

def text(pg, name, label, default):
	p, new = _get(name, lambda: pg.appendStr(name, label=label))
	p.label = label
	p.default = default
	if new:
		p.val = default
	return p

def integer(pg, name, label, default, lo, hi):
	p, new = _get(name, lambda: pg.appendInt(name, label=label))
	p.label = label
	p.default = default
	p.min = p.normMin = lo
	p.max = p.normMax = hi
	p.clampMin = p.clampMax = False
	if new:
		p.val = default
	return p

def readonly(p):
	p.readOnly = True
	return p

# ---------------------------------------------------------------------------
# 1. Parámetros (página Sync)
# ---------------------------------------------------------------------------
pg = page('Sync')
toggle(pg, 'Link', 'Ableton Link', False)
folder(pg, 'Linklib', 'Link Library Folder')
readonly(text(pg, 'Linkstatus', 'Link Status', 'Off'))
readonly(integer(pg, 'Linkpeers', 'Link Peers', 0, 0, 64))
print('build_link: parámetros OK')

# ---------------------------------------------------------------------------
# 2. util: bloque de Link (al final, tras la fase 2)
# ---------------------------------------------------------------------------
LINK = '''# ---- link ----
# Ableton Link: este módulo es un peer de la sesión y publica su BPM como tempo (TD = master).
# Librería: LinkPython-extern (módulo `link`), instalada con tools/install_link.bat en la carpeta de Link Library
# Folder (vacía = Documentos/l1vmet3s_av/pylibs). Sin ella, Link Status = "Library missing" y el resto sigue igual.
import os
import sys

LNK = {}
LINK_MIN, LINK_MAX = 20.0, 999.0   # límites de tempo de Link
LINK_EPS = 0.01                    # BPM: Link guarda el tempo como µs por beat (error ~1e-4); por debajo no se reenvía
LINK_EVERY = 1000                  # ms entre comprobaciones (peers y tempo impuesto por otro peer)


def lk(comp):
	return LNK.setdefault(comp.path, {'obj': None, 'mod': None, 'err': '', 'token': 0, 'ticking': False})


def link_folder(comp):
	f = comp.par.Linklib.eval().strip()
	return f or os.path.join(os.path.expanduser('~'), 'Documents', 'l1vmet3s_av', 'pylibs')


def link_module(comp):
	"""Importa `link` (la primera vez, añadiendo la carpeta al path). None si no está instalada."""
	L = lk(comp)
	if L['mod'] is not None:
		return L['mod']
	f = link_folder(comp)
	if os.path.isdir(f) and f not in sys.path:
		sys.path.insert(0, f)
	try:
		import link as m
		if not hasattr(m, 'Link'):
			raise ImportError("el módulo 'link' encontrado no es LinkPython-extern")
		L['mod'] = m
		L['err'] = ''
	except Exception as e:
		if L['err'] != str(e):                        # un aviso por error distinto, no uno por segundo
			print('beatsyncCTRL %s: Ableton Link no disponible (%s). Ejecuta tools/install_link.bat (carpeta: %s)'
				  % (comp.name, e, f))
		L['err'] = str(e)
	return L['mod']


def link_obj(comp):
	L = lk(comp)
	if L['obj'] is not None:
		return L['obj']
	m = link_module(comp)
	if m is None:
		return None
	bpm = get(comp, 'bpm')
	try:
		o = m.Link(min(max(bpm, LINK_MIN), LINK_MAX) if bpm > 0 else 120.0)
		o.enabled = True
	except Exception as e:
		print('beatsyncCTRL %s: no pude crear el peer de Link: %s' % (comp.name, e))
		return None
	L['obj'] = o
	return o


def link_status(comp):
	"""Link Status y Link Peers (solo escribe si cambian)."""
	L = lk(comp)
	if not comp.par.Link.eval():
		txt, n = 'Off', 0
	elif L['obj'] is None:
		txt, n = 'Library missing', 0
	else:
		n = int(L['obj'].numPeers())
		txt = 'On  ·  %d peer%s' % (n, '' if n == 1 else 's')
	for name, v in (('Linkstatus', txt), ('Linkpeers', n)):
		p = getattr(comp.par, name, None)
		if p is not None and p.eval() != v:
			p.readOnly = False
			p.val = v
			p.readOnly = True


def link_push(comp):
	"""Publica el BPM del módulo como tempo de la sesión (solo si difiere) y refresca el estado."""
	if not comp.par.Link.eval():
		return
	o = link_obj(comp)
	if o is not None:
		bpm = get(comp, 'bpm')
		if bpm > 0:
			t = min(max(bpm, LINK_MIN), LINK_MAX)
			s = o.captureSessionState()
			if abs(s.tempo() - t) > LINK_EPS:
				s.setTempo(t, o.clock().micros())
				o.commitSessionState(s)
	link_status(comp)
	link_start_tick(comp)


def link_start_tick(comp):
	L = lk(comp)
	if L['ticking']:
		return
	L['ticking'] = True
	L['token'] += 1
	run("args[0].op('util').module.link_tick(args[0], args[1])", comp, L['token'], delayMilliSeconds=LINK_EVERY)


def link_tick(comp, token):
	"""Cada LINK_EVERY ms con Link On: peers, y si otro peer cambió el tempo, se vuelve a imponer el de TD."""
	if comp is None or not comp.valid:
		return
	L = lk(comp)
	if token != L['token']:
		return                                        # cadena de antes de un apagado / recarga del módulo
	L['ticking'] = False
	if comp.par.Link.eval():
		link_push(comp)


def link_sync(comp):
	"""Link On / Off, o cambio de carpeta: arranca o cierra el peer."""
	L = lk(comp)
	if comp.par.Link.eval():
		link_push(comp)
		return
	L['token'] += 1                                   # corta la cadena de comprobaciones
	L['ticking'] = False
	o = L['obj']
	L['obj'] = None
	if o is not None:
		try:
			o.enabled = False
		except Exception:
			pass
	link_status(comp)


_apply_b2 = apply


def apply(comp):
	_apply_b2(comp)
	link_push(comp)


_on_par_b2 = on_par


def on_par(comp, par):
	_on_par_b2(comp, par)
	if par.name in ('Link', 'Linklib'):
		link_sync(comp)
'''
ut = comp.op('util')
txt = ut.text
mark = txt.find('# ---- link ----')
if mark >= 0:
	txt = txt[:mark].rstrip() + '\n'
if 'def apply(' not in txt or 'def on_par(' not in txt:
	raise RuntimeError('build_link: falta build2 (apply / on_par) en util; ejecútalo antes')
ut.text = txt + '\n\n' + LINK

# ---------------------------------------------------------------------------
# 3. Parameter Execute: avisa de Link y Linklib
# ---------------------------------------------------------------------------
pe = comp.op('param_exec')
names = set(pe.par.pars.eval().split()) | {'Link', 'Linklib'}
pe.par.pars = ' '.join(sorted(names))

# ---------------------------------------------------------------------------
# 4. exec_link: arranca Link al abrir el proyecto / cargar el .tox
# ---------------------------------------------------------------------------
EXEC = '''def onStart():
	op('util').module.link_sync(parent())
	return

def onCreate():
	op('util').module.link_sync(parent())
	return

def onExit():
	return

def onFrameStart(frame):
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
ex = make(executeDAT, 'exec_link', 700, 200)
ex.text = EXEC
setpar(ex, 'language', 'python')
for n, v in (('start', True), ('create', True), ('exit', False), ('framestart', False), ('frameend', False),
			 ('playstatechange', False), ('devicechange', False)):
	setpar(ex, n, v)
setpar(ex, 'active', True)
for d in list(ex.docked):
	d.destroy()

u = ut.module
u.link_sync(comp)
print('build_link: hecho · Link Status =', comp.par.Linkstatus.eval())
