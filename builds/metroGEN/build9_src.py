# metroGEN — build9: buscar y cargar ciudades nuevas de OpenStreetMap (con internet)
# Ejecutar DENTRO del COMP DESPUÉS de build8 (build1 → … → build6 → build8 → build9; build7 = export, el último).
# Re-ejecutar build1–build8 obliga a re-ejecutar build9 (rehacen el util). Idempotente; conserva los valores del panel.
#
#   Network → Search City + Transport + Find: busca la ciudad (Nominatim), descarga sus líneas (Overpass) y calcula el
#   esquema en un proceso aparte (el python.exe de TouchDesigner, sin frenar el directo). La ciudad se guarda en
#   City Folder (vacía = Documentos\l1vmet3s_av\metroGEN) y aparece en el menú City con ★; al terminar queda elegida.
#   Status cuenta cómo va; sin internet lo dice y las 6 de fábrica siguen igual. Refresh List relee la carpeta.
#   Red: city_fetch (el script de la búsqueda, fuente en builds/metroGEN/city_fetch.py) · search_exec (Find, Enter en
#   Search City, Refresh) · search_tick (al arrancar relee la carpeta; durante una búsqueda mira cómo va cada 10 frames).
#   build9.py se monta desde build9_src.py + city_fetch.py (tools: ver la nota al final de build9_src.py).

comp = me.parent()
TAG = 'build9'

for need in ('util', 'data', 'cities'):
	assert comp.op(need) is not None, '{}: falta {} (ejecutar antes build1–build8)'.format(TAG, need)
assert '\n# ---- build8: paradas sobre el trazo y nombres ----\n' in comp.op('util').text, \
	'{}: ejecutar antes build8'.format(TAG)

def make(optype, name, x, y):
	o = comp.op(name)
	if o is not None and o.OPType != optype.__name__:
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

def menu(pg, name, label, names, labels, default):
	p, new = _get(name, lambda: pg.appendMenu(name, label=label))
	p.label = label
	p.menuNames, p.menuLabels = names, labels
	p.default = default
	if new or str(p.eval()) not in names:
		p.val = default
	return p

def text(pg, name, label, default, kind='Str'):
	p, new = _get(name, lambda: getattr(pg, 'append' + kind)(name, label=label))
	p.label = label
	p.default = default
	if new:
		p.val = default
	return p

def pulse(pg, name, label):
	p, new = _get(name, lambda: pg.appendPulse(name, label=label))
	p.label = label
	return p

# ---------------------------------------------------------------------------
# 1. Parámetros (Network)
# ---------------------------------------------------------------------------
pn = page('Network')
text(pn, 'Searchcity', 'Search City', '')
menu(pn, 'Transport', 'Transport', ['metro', 'light', 'tram', 'rail'],
	 ['Metro', 'Metro + Light Rail', 'Metro + Light Rail + Tram', 'Metro + Light Rail + Rail'], 'metro')
pulse(pn, 'Findcity', 'Find')
st, new = _get('Searchstatus', lambda: pn.appendStr('Searchstatus', label='Status'))
st.label = 'Status'
st.readOnly = True
text(pn, 'Cityfolder', 'City Folder', '', kind='Folder')
pulse(pn, 'Refreshcities', 'Refresh List')
GEN = ['Seed', 'Reroll', 'Lines', 'Rings', 'Gridsize', 'Angles', 'Length', 'Turns', 'Centerpull', 'Bundle',
	   'Stationspacing']
try:
	pn.sort('Source', 'City', 'Schematic', 'Citydata', 'Searchcity', 'Transport', 'Findcity', 'Searchstatus',
			'Cityfolder', 'Refreshcities', *[n for n in GEN if hasattr(comp.par, n)])
except Exception as e:
	print('{}: AVISO, no pude ordenar Network: {}'.format(TAG, e))

# ---------------------------------------------------------------------------
# 2. El script de la búsqueda (se ejecuta fuera de TouchDesigner)
# ---------------------------------------------------------------------------
FETCH = r'''__FETCH__'''
cf = make(textDAT, 'city_fetch', -350, 150)
cf.par.language = 'python'
if cf.text != FETCH:
	cf.text = FETCH

# ---------------------------------------------------------------------------
# 3. util: ciudades propias en el menú y la búsqueda (tras una marca; re-ejecutable)
# ---------------------------------------------------------------------------
MARK = '\n# ---- build9: buscar ciudades ----\n'
UTIL9 = MARK + r'''
import os as _os
import subprocess as _sp
import time as _time
_city_data_b8 = city_data
_UDATA = {}           # archivo -> (mtime, datos)
_UMERGED = {}         # comp -> (clave, mtime, id de la base, datos juntos)
_JOB = {}             # comp -> búsqueda en curso

def city_folder(comp):
	p = getattr(comp.par, 'Cityfolder', None)
	f = str(p.eval()).strip() if p is not None else ''
	if not f:
		f = _os.path.join(_os.path.expanduser('~'), 'Documents', 'l1vmet3s_av', 'metroGEN')
	return f

def _ufile(comp, key):
	return _os.path.join(city_folder(comp), key[2:] + '.json')

def _uload(path):
	try:
		mt = _os.path.getmtime(path)
	except OSError:
		return None, 0.0
	c = _UDATA.get(path)
	if c is None or c[0] != mt:
		try:
			with open(path, encoding='utf-8') as f:
				d = _json.load(f)
			ok = isinstance(d.get('city'), dict) and d['city'].get('nodes')
		except Exception:
			d, ok = None, False
		c = (mt, d if ok else None)
		_UDATA[path] = c
	return c[1], c[0]

def user_cities(comp):
	"""[(clave del menú, título)] de las ciudades guardadas en City Folder."""
	f = city_folder(comp)
	try:
		names = sorted(n for n in _os.listdir(f) if n.endswith('.json'))
	except OSError:
		names = []
	out = []
	for n in names:
		d, mt = _uload(_os.path.join(f, n))
		if d is not None:
			out.append(('u_' + n[:-5], d['city'].get('title') or n[:-5]))
	return out

def city_data(comp):
	"""Las de fábrica (DAT cities) y, si City es una buscada (u_…), también esa, leída de su archivo."""
	base = _city_data_b8(comp)
	key = str(pv(comp, 'City', 'barcelona'))
	if not key.startswith('u_'):
		return base
	d, mt = _uload(_ufile(comp, key))
	if d is None:
		return base
	m = _UMERGED.get(comp.path)
	if m is None or m[0] != key or m[1] != mt or m[2] != id(base):
		cities = dict(base.get('cities', {}))
		cities[key] = d['city']
		m = (key, mt, id(base), dict(base, cities=cities))
		_UMERGED[comp.path] = m
	return m[3]

def refresh_cities(comp, user=True):
	"""Menú City = las de fábrica + las de la carpeta (★). La elegida no se pierde aunque falte su archivo."""
	base = _city_data_b8(comp).get('cities', {})
	names = list(base.keys())
	labels = [base[k].get('title', k) for k in names]
	if user:
		for k, t in user_cities(comp):
			names.append(k)
			labels.append(chr(9733) + ' ' + t)
	p = comp.par.City
	cur = str(p.eval())
	if cur not in names and cur.startswith('u_') and user:
		names.append(cur)
		labels.append(chr(9733) + ' ' + cur[2:] + ' (missing)')
	if list(p.menuNames) != names or list(p.menuLabels) != labels:
		p.menuNames, p.menuLabels = names, labels
		if cur in names and str(p.eval()) != cur:
			p.val = cur
	return names

def set_search_status(comp, msg):
	p = getattr(comp.par, 'Searchstatus', None)
	if p is not None and p.eval() != msg:
		p.readOnly = False
		p.val = msg
		p.readOnly = True

def _tick_on(comp, on):
	t = comp.op('search_tick')
	if t is not None and bool(t.par.framestart.eval()) != on:
		t.par.framestart = on

def find_city(comp):
	"""Lanza la búsqueda en un proceso aparte (python.exe de TouchDesigner); search_tick la sigue."""
	q = str(comp.par.Searchcity.eval()).strip()
	if not q:
		set_search_status(comp, 'Type a city in Search City, then Find')
		return
	j = _JOB.get(comp.path)
	if j is not None and j['proc'].poll() is None:
		set_search_status(comp, 'Still searching "{}"...'.format(j['q']))
		return
	exe = _os.path.join(app.binFolder, 'python.exe')
	if not _os.path.isfile(exe):
		set_search_status(comp, "Search needs TouchDesigner's python.exe (not found)")
		return
	folder = city_folder(comp)
	work = _os.path.join(folder, '_search')
	try:
		_os.makedirs(work, exist_ok=True)
		script = _os.path.join(work, 'city_fetch.py')
		src = comp.op('city_fetch').text
		old = None
		if _os.path.isfile(script):
			with open(script, encoding='utf-8') as f:
				old = f.read()
		if old != src:
			with open(script, 'w', encoding='utf-8') as f:
				f.write(src)
		stp = _os.path.join(work, 'status.json')
		if _os.path.isfile(stp):
			_os.remove(stp)
		log = open(_os.path.join(work, 'log.txt'), 'w', encoding='utf-8')
		proc = _sp.Popen([exe, '-I', script, q, str(pv(comp, 'Transport', 'metro')), folder, stp],
						 stdout=log, stderr=_sp.STDOUT, stdin=_sp.DEVNULL, cwd=work,
						 creationflags=getattr(_sp, 'CREATE_NO_WINDOW', 0))
	except Exception as ex:
		set_search_status(comp, 'Cannot start the search: {}'.format(str(ex)[:100]))
		return
	_JOB[comp.path] = {'proc': proc, 'st': stp, 'log': log, 'q': q, 't0': _time.time(), 'n': 0,
					   'logpath': _os.path.join(work, 'log.txt')}
	set_search_status(comp, 'Searching "{}"...'.format(q))
	_tick_on(comp, True)

def search_tick(comp):
	"""Cada 10 frames durante una búsqueda: copia su estado a Status y, al terminar, elige la ciudad nueva."""
	j = _JOB.get(comp.path)
	if j is None:
		_tick_on(comp, False)
		return
	j['n'] += 1
	if j['n'] % 10:
		return
	s = {}
	try:
		with open(j['st'], encoding='utf-8') as f:
			s = _json.load(f)
	except Exception:
		pass
	done = j['proc'].poll() is not None
	if not done and _time.time() - j['t0'] > 420:
		j['proc'].kill()
		done, s = True, {'state': 'error', 'msg': 'The search took too long: try again later'}
	if not done:
		if s.get('msg'):
			set_search_status(comp, s['msg'])
		return
	try:
		j['log'].close()
	except Exception:
		pass
	_JOB.pop(comp.path, None)
	_tick_on(comp, False)
	if s.get('state') == 'done' and s.get('key'):
		key = 'u_' + s['key']
		_UDATA.pop(_ufile(comp, key), None)
		refresh_cities(comp)
		comp.par.Source = 'city'
		comp.par.City = key
		comp.op('data').cook(force=True)
		set_search_status(comp, s.get('msg', 'Done'))
	elif s.get('state') == 'error':
		set_search_status(comp, s.get('msg', 'Search failed'))
	else:
		set_search_status(comp, 'Search failed (see {})'.format(j['logpath']))
'''

ut = comp.op('util')
txt = ut.text
if MARK in txt:
	txt = txt[:txt.index(MARK)]
ut.text = txt.rstrip('\n') + '\n' + UTIL9

# ---------------------------------------------------------------------------
# 4. search_exec (Find, Enter, Refresh) y search_tick (arranque y seguimiento)
# ---------------------------------------------------------------------------
SE = """# search_exec: Find / Enter en Search City → buscar; Refresh List / City Folder → releer la carpeta.
def onValueChange(par, prev):
	u = par.owner.op('util').module
	if par.name == 'Searchcity' and str(par.eval()).strip():
		u.find_city(par.owner)
	elif par.name == 'Cityfolder':
		u.refresh_cities(par.owner)
	return

def onPulse(par):
	u = par.owner.op('util').module
	if par.name == 'Findcity':
		u.find_city(par.owner)
	elif par.name == 'Refreshcities':
		u.refresh_cities(par.owner)
		u.set_search_status(par.owner, '{} cities in the folder'.format(len(u.user_cities(par.owner))))
	return

def onValuesChanged(changes):
	return

def onExpressionChange(par, val, prev):
	return

def onExportChange(par, val, prev):
	return

def onEnableChange(par, val, prev):
	return

def onModeChange(par, val, prev):
	return
"""
se = make(parameterexecuteDAT, 'search_exec', -175, 150)
se.text = SE
se.par.op = '..'
se.par.pars = 'Findcity Searchcity Refreshcities Cityfolder'
se.par.valuechange = True
se.par.onpulse = True
se.par.active = True

ST = """# search_tick: al arrancar o crear, el menú City con las ciudades de la carpeta; durante una búsqueda
# (framestart lo enciende find_city y lo apaga al terminar), su seguimiento cada 10 frames.
def onStart():
	me.parent().op('util').module.refresh_cities(me.parent())
	return

def onCreate():
	me.parent().op('util').module.refresh_cities(me.parent())
	return

def onFrameStart(frame):
	me.parent().op('util').module.search_tick(me.parent())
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
"""
tk = make(executeDAT, 'search_tick', -175, 0)
tk.text = ST
tk.par.start = True
tk.par.create = True
tk.par.framestart = False
tk.par.active = True

# ---------------------------------------------------------------------------
# 5. Comprobación
# ---------------------------------------------------------------------------
um = comp.op('util').module
names = um.refresh_cities(comp)
comp.op('data').cook(force=True)
print('{}: carpeta {} · ciudades propias {}'.format(TAG, um.city_folder(comp), len(um.user_cities(comp))))
print('{}: hecho'.format(TAG))

# Montaje de build9.py (en el repo): build9_src.py con __FETCH__ sustituido por el texto de city_fetch.py.
