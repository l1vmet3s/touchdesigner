# libraryCTRL — build4: la librería desde la web y la paleta de quien la usa (fase 4)
# Ejecutar DENTRO del COMP, DESPUÉS de build1, build2 y build3 (rehacen util: tras re-ejecutarlos, re-ejecutar este). Idempotente.
#
#   Source: Auto (carpeta elegida o paleta enlazada → Local Folder; si no, Web). La dirección es un parámetro: ADDRESS es su default.
#   CHECK NOW → catalog.json de la web → los .tox de los módulos anticuados del proyecto → check de siempre. Solo se conecta al pulsar.
#   worker: un hilo sin nada de TouchDesigner; poll_net mira cómo va 10 veces por segundo y solo mientras baja algo
#   Documentos/l1vmet3s_av/libraryCTRL/web/<dirección>/ = copia de lo bajado, con la misma forma que la librería
#   Paleta: Palette/l1vmet3s/<CAT>/ + su catalog.json (lo que puso libraryCTRL); con la paleta enlazada no escribe nada

comp = me.parent()
VERSION = '0.4.0'
ADDRESS = 'https://llumetes.pages.dev/'     # docs/web/site.json


def par(pg, kind, name, label, default=None, **kw):
	p = getattr(comp.par, name, None)
	new = p is None
	if new:
		p = getattr(pg, 'append' + kind)(name, label=label)[0]
	p.label = label
	for k, v in kw.items():
		setattr(p, k, v)
	if default is not None:
		p.default = default
		if new:
			p.val = default
	return p


pg = next(p for p in comp.customPages if p.name == 'Library')
par(pg, 'Menu', 'Source', 'Source', 'auto', menuNames=['auto', 'local', 'web'], menuLabels=['Auto', 'Local Folder', 'Web'])
par(pg, 'Str', 'Webaddress', 'Web Address', ADDRESS)
pg.sort('Source', 'Folder', 'Webaddress', 'Check', 'Openwindow', 'Language', 'Status')
pg = next((p for p in comp.customPages if p.name == 'Palette'), None) or comp.appendCustomPage('Palette')
par(pg, 'Str', 'Paletteinfo', 'Now', '', readOnly=True)
par(pg, 'Pulse', 'Updatepalette', 'Update My Palette')
comp.sortCustomPages('Library', 'Project', 'Add', 'Palette', 'Backups', 'About')
comp.par.Version.default = comp.par.Version.val = VERSION
comp.op('list_exec').par.pars = ('Pick Language Skip Allwhat Check Update Updateall Restore Openbackups Openwindow Category Addmodule Add '
								 'Source Folder Webaddress Updatepalette')

MARK = '# ---- build4: web y paleta ----'
UTIL4 = MARK + r'''
# ---- dos orígenes: una carpeta o la web. La web se guarda en una carpeta con la misma forma; lo demás no nota la diferencia
import shutil, ssl, threading, time, urllib.error, urllib.request

AGENT = {'User-Agent': 'libraryCTRL'}
FILE_OK = re.compile('tox/[A-Za-z0-9]+/[A-Za-z0-9_]+[.]tox')
PACK = 'l1vmet3s'                                # carpeta dentro de la paleta


def palette():
	return app.userPaletteFolder.replace(chr(92), '/')


def linked():
	"""¿La paleta ya es la librería (enlaces de carpeta)? El ordenador donde se hacen los módulos."""
	p = palette()
	return os.path.isdir(p + '/CTRL') and os.path.normcase(os.path.realpath(p + '/CTRL')) != os.path.normcase(os.path.join(os.path.realpath(p), 'CTRL'))


def source(comp):
	v = comp.par.Source.eval()
	return v if v != 'auto' else 'local' if comp.par.Folder.eval() or linked() else 'web'


def address(comp):
	a = comp.par.Webaddress.eval().strip()
	if not re.match('https://[^/]+|http://(localhost|127[.]0[.]0[.]1)(:|/|$)', a):
		return None
	return a.rstrip('/') + '/'


def web_root(comp):
	return (documents() + '/l1vmet3s_av/libraryCTRL/web/' + re.sub('[^A-Za-z0-9.-]+', '_', (address(comp) or 'none').split('//')[-1].strip('/'))).replace(chr(92), '/')


_library_b1, _fetch_b1 = library, fetch


def library(comp):
	if source(comp) == 'local':
		return _library_b1(comp)
	r = web_root(comp)
	return r if os.path.isfile(r + '/catalog.json') else None


def fetch(comp, m):
	f, why = _fetch_b1(comp, m)
	if f is None and source(comp) == 'web':
		why = state(comp).get('neterrs', {}).get(m['name']) or state(comp).get('neterr') or m['name'] + ': not downloaded yet, press CHECK NOW'
	return f, why


def have(comp, m):
	return _fetch_b1(comp, m)[0] is not None


# ---- descargas: en un hilo que no toca nada de TouchDesigner
def good_catalog(b):
	d = json.loads(b.decode('utf-8'))
	for m in d['modules']:
		if not (FILE_OK.fullmatch(m['file']) and re.fullmatch('[0-9a-f]{64}', m['sha256']) and re.fullmatch('[A-Za-z0-9_]+', m['name']) and m['cat'] and m['version']):
			raise ValueError('wrong entry in the list')
	return True


def trust():
	"""Control de certificados completo, con las raíces que trae TouchDesigner (certifi) y las de Windows que no han caducado: el
	contexto por defecto carga también las caducadas y rechaza webs buenas (una copia vieja de ISRG Root X2, en la de la librería)."""
	c = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
	try:
		import certifi
		c.load_verify_locations(certifi.where())
	except (ImportError, OSError):
		pass
	if not hasattr(ssl, 'enum_certificates'):
		c.set_default_verify_paths()
		return c
	for der, kind, use in ssl.enum_certificates('ROOT'):
		if kind != 'x509_asn' or not (use is True or '1.3.6.1.5.5.7.3.1' in use):
			continue
		try:
			one = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
			one.load_verify_locations(cadata=der)
			if all(ssl.cert_time_to_seconds(x['notAfter']) > time.time() for x in one.get_ca_certs()):
				c.load_verify_locations(cadata=der)
		except ssl.SSLError:
			pass
	return c


def worker(job):
	ctx = trust()
	for url, dst, name, size, sha in job['items']:
		if job['stop']:
			break
		try:
			with urllib.request.urlopen(urllib.request.Request(url, headers=AGENT), timeout=15, context=ctx) as r:
				b = r.read(size + 1)
			if len(b) > size:
				raise ValueError('bigger than it should be')
			if sha is None:
				good_catalog(b)
			elif hashlib.sha256(b).hexdigest() != sha:
				raise ValueError('it does not match the list yet, try again later')
			os.makedirs(os.path.dirname(dst), exist_ok=True)
			with open(dst + '.tmp', 'wb') as h:
				h.write(b)
			os.replace(dst + '.tmp', dst)
		except urllib.error.HTTPError as e:
			job['errs'][name] = '%s: the web answers %d' % (name, e.code)
		except (urllib.error.URLError, TimeoutError, ConnectionError) as e:
			bad = isinstance(getattr(e, 'reason', None), ssl.SSLError)
			job['err'] = 'The certificate of the web is not valid on this computer' if bad else 'No connection with the web'
			break
		except Exception as e:
			job['errs'][name] = '%s: %s' % (name, e)
		job['done'] += 1


def download(comp, items, then, *args):
	s = state(comp)
	s['neterr'], s['neterrs'] = '', {}
	if not items:
		return then(comp, *args)
	job = {'items': items, 'done': 0, 'err': '', 'errs': {}, 'was': comp.par.Status.eval(), 'stop': False, 'then': then, 'args': args}
	s['busy'], s['net'] = True, job
	out(comp, busy=1)
	job['thread'] = threading.Thread(target=worker, args=(job,), daemon=True)
	job['thread'].start()
	poll_net(comp)


def poll_net(comp):
	s = state(comp)
	job = s.get('net')
	if not job:
		return
	n = len(job['items'])
	if job['thread'].is_alive():
		s['total'], s['queue'] = n, [0] * (n - job['done'])     # la barra de arriba
		say(comp, 'Connecting' + DOTS if job['items'][0][4] is None else 'Downloading %d / %d' % (min(n, job['done'] + 1), n))
		redraw(comp)
		return run("args[0].valid and args[0].op('util').module.poll_net(args[0])", comp, delayMilliSeconds=100, delayRef=op.TDResources)
	s['net'], s['busy'], s['queue'] = None, False, []
	s['neterr'], s['neterrs'] = job['err'] or next(iter(job['errs'].values()), ''), job['errs']
	say(comp, job['was'])
	out(comp, busy=0)
	job['then'](comp, *job['args'])
	redraw(comp)


def items_of(comp, mods):
	a, r = address(comp), web_root(comp)
	return [(a + m['file'], r + '/' + m['file'], m['name'], int(m['size']), m['sha256']) for m in mods if not have(comp, m)]


# ---- CHECK NOW
def check_now(comp):
	s = state(comp)
	s['warn'] = ''
	if source(comp) == 'local':
		check(comp)
		return own_news(comp)
	a = address(comp)
	if a is None:
		s['warn'] = 'The Web Address has to start with https://'
		say(comp, s['warn'])
		return redraw(comp)
	download(comp, [(a + 'catalog.json', web_root(comp) + '/catalog.json', 'catalog.json', 8000000, None)], got_list)


def got_list(comp):
	s = state(comp)
	err = s['neterr']
	if library(comp) is None:
		s['warn'] = err or 'No list on that web'
		return say(comp, s['warn'])
	if err:
		err += ': using the list of ' + list_date(comp)
	else:
		os.utime(web_root(comp) + '/catalog.json')
	try:
		load_catalog(comp)
	except Exception as e:
		s['warn'] = 'catalog.json cannot be read: %s' % e
		return say(comp, s['warn'])
	late = {n: s['cat'][n] for o, n, v, ren in walk(comp) if vtuple(v) < vtuple(s['cat'][n]['version'])}
	if s['neterr']:
		return got_files(comp, err)                  # sin conexión: con lo que haya
	download(comp, items_of(comp, late.values()), got_files, err)


def got_files(comp, err):
	s = state(comp)
	e2 = s['neterr']
	check(comp)
	s['warn'] = err or e2
	if not s['warn']:
		own_news(comp)
	redraw(comp)


def own_news(comp):
	m = state(comp).get('cat', {}).get('libraryCTRL')
	if m and vtuple(m['version']) > vtuple(comp.par.Version.eval()):
		state(comp)['warn'] = 'Newer libraryCTRL (%s) in LIBRARY: add it, delete this one' % m['version']
		redraw(comp)


def list_date(comp):
	r = library(comp)
	return time.strftime('%Y-%m-%d', time.localtime(os.path.getmtime(r + '/catalog.json'))) if r else ''


def foot_tag(comp):
	if not state(comp).get('cat'):
		return ''
	return 'from the web, ' + list_date(comp) if source(comp) == 'web' else 'from a folder'


# ---- actualizar y añadir: lo que falte se baja antes
_start_b1, _add_b3, _lib_open_b3 = start, add, lib_open


def start(comp, jobs):
	s = state(comp)
	if source(comp) == 'local' or not s.get('cat'):
		return _start_b1(comp, jobs)
	mods = {r['module']: s['cat'][r['module']] for p, w in jobs if w == 'update' for r in [row(comp, p)] if r}
	download(comp, items_of(comp, mods.values()), _start_b1, jobs)


def add(comp, name):
	s = state(comp)
	m = s.get('cat', {}).get(name)
	if m is None or source(comp) == 'local':
		return _add_b3(comp, name)
	return download(comp, items_of(comp, [m]), _add_b3, name)


# ---- la paleta de quien usa la librería: Palette/l1vmet3s/<CAT>, solo lo que es de la librería
def pal_have(comp):
	"""Lo que puso libraryCTRL en la paleta: {nombre: ficha}"""
	try:
		with open(palette() + '/' + PACK + '/catalog.json', encoding='utf-8') as f:
			return {m['name']: m for m in json.load(f)['modules']}
	except (OSError, ValueError, KeyError):
		return {}


def pal_todo(comp):
	old, cat = pal_have(comp), state(comp).get('cat', {})
	return [m for n, m in cat.items() if n not in old or old[n]['sha256'] != m['sha256'] or old[n]['file'] != m['file']
			or not os.path.isfile(pal_path(m))], [m for n, m in old.items() if n not in cat]


def pal_path(m):
	return palette() + '/' + PACK + '/' + m['file'][4:]


def pal_info(comp):
	s = state(comp)
	if linked():
		t, k = 'Your palette is linked to the library', 'linked'
	elif not s.get('cat'):
		t, k = 'Press Check Now', 'none'
	else:
		new, gone = pal_todo(comp)
		if not pal_have(comp):
			t, k = 'Not in your palette yet', 'new'
		elif new or gone:
			t, k = '%d to update in your palette' % (len(new) + len(gone)), 'late'
		else:
			t, k = 'Your palette is up to date', 'ok'
	s['pal'] = k
	say(comp, t, 'Paletteinfo')


def pal_update(comp):
	s = state(comp)
	s['warn'] = ''
	pal_info(comp)
	if s['pal'] in ('linked', 'ok'):
		return say(comp, comp.par.Paletteinfo.eval(), 'Report')
	if s['pal'] == 'none':
		s['warn'] = 'Press CHECK NOW first'
		return
	new = pal_todo(comp)[0]
	if source(comp) == 'local':
		return pal_write(comp)
	download(comp, items_of(comp, new), pal_write)


def sha_of(f):
	with open(f, 'rb') as h:
		return hashlib.sha256(h.read()).hexdigest()


def pal_write(comp):
	s = state(comp)
	old, root = pal_have(comp), palette() + '/' + PACK
	new, gone = pal_todo(comp)
	safe = backups(comp) + '/palette_' + time.strftime('%Y%m%d_%H%M%S')
	done, kept, bad = 0, 0, []

	def aside(f, m):
		"""Lo que ha guardado encima el usuario no se pierde: va a la carpeta de copias."""
		if not os.path.isfile(f) or (m is not None and sha_of(f) in (m['sha256'], old.get(m['name'], {}).get('sha256'))):
			return 0
		d = safe + '/' + f[len(root) + 1:]
		os.makedirs(os.path.dirname(d), exist_ok=True)
		shutil.copy2(f, d)
		return 1
	try:
		for m in new:
			f, why = fetch(comp, m)
			if f is None:
				bad.append(why)
				continue
			d = pal_path(m)
			kept += aside(d, m)
			os.makedirs(os.path.dirname(d), exist_ok=True)
			shutil.copyfile(f, d + '.tmp')
			os.replace(d + '.tmp', d)
			o = old.get(m['name'])
			if o and o['file'] != m['file']:
				gone.append(o)
			old[m['name']] = m
			done += 1
		for m in gone:                               # ya no está en la librería (o ha cambiado de categoría)
			d = pal_path(m)
			kept += aside(d, m)
			if os.path.isfile(d):
				os.remove(d)
			if old.get(m['name']) is m:
				del old[m['name']]
		os.makedirs(root, exist_ok=True)
		with open(root + '/catalog.json.tmp', 'w', encoding='utf-8') as h:
			json.dump({'modules': list(old.values())}, h, ensure_ascii=False, indent=1)
		os.replace(root + '/catalog.json.tmp', root + '/catalog.json')
		pal_list()
	except Exception as e:
		bad.append(str(e))
	pal_info(comp)
	say(comp, '%d module%s put in your palette (My Components / %s)' % (done, '' if done == 1 else 's', PACK) + (', %d of yours saved in Backups' % kept if kept else ''), 'Report')
	if bad:
		s['warn'] = 'Palette: ' + bad[0] + (' (and %d more)' % (len(bad) - 1) if len(bad) > 1 else '')
	redraw(comp)


def pal_list():
	"""La lista que enseña el Palette Browser es un archivo: se pone al día nuestra carpeta y no se toca lo demás."""
	p = palette()

	def tree(d, i):
		k = [x for x in sorted(os.listdir(d), key=str.lower) if os.path.isdir(d + '/' + x) or x.endswith('.tox')]
		r = {'name': os.path.basename(d), 'path': d[len(p):].replace('/', chr(92)), 'id': i, 'type': 'directory', 'children': []}
		for n, x in enumerate(k):
			q, j = d + '/' + x, '%s.%d' % (i, n + 1)
			r['children'].append(tree(q, j) if os.path.isdir(q) else {'name': x, 'path': q[len(p):].replace('/', chr(92)), 'id': j, 'type': 'file'})
		return r
	f = p + '/paletteData.json'
	try:
		with open(f, encoding='utf-8') as h:
			d = json.load(h)
		ch = d['children']
	except (OSError, ValueError, KeyError):
		d = {'id': '2', 'localRoot': 'app.userPaletteFolder', 'name': 'My Components', 'palette': 'My Components', 'path': 'app.userPaletteFolder', 'type': 'directory'}
		ch = [c for c in tree(p, '2')['children'] if c['name'] != PACK]
	mine = next((c for c in ch if c['name'] == PACK), None)
	i = mine['id'] if mine else '2.%d' % (1 + max([int(c['id'].split('.')[-1]) for c in ch] or [0]))
	ch = [c for c in ch if c is not mine] + [tree(p + '/' + PACK, i)]
	d['children'] = sorted(ch, key=lambda c: int(c['id'].split('.')[-1]))
	t = json.dumps(d, sort_keys=True, indent=4)
	with open(f + '.tmp', 'w', encoding='utf-8') as h:
		h.write(t)
	os.replace(f + '.tmp', f)
	live = op('/ui/dialogs/palette/palette/cusPalette')
	if live is not None and p == app.userPaletteFolder.replace(chr(92), '/'):
		live.text = t                                # el Palette Browser abierto la enseña ya


# ---- panel
_library_view_b3 = VIEWS['library']


def library_view4(comp, s, busy, rect, label, button, hits):
	if not s.get('cat'):
		web = source(comp) == 'web'
		label(PAD, Y_ROWS + 24, 'Downloads the list, and the new version of the modules in this project.' if web else 'No library found.', C_TXT)
		label(PAD, Y_ROWS + 48, cut(comp, comp.par.Webaddress.eval(), TW - 2 * PAD) if web else
			'Choose its folder (the one with catalog.json) or Source = Web on the Library page.', C_DIM)
		if web:
			button(PAD, Y_TOOL + 9, 150, 30, 'GET THE LIST', 'check', on=not busy, fill=C_ACC, ink=C_INK)
		return
	_library_view_b3(comp, s, busy, rect, label, button, hits)
	k, x = s.get('pal', 'none'), PAD + 278
	if k in ('linked', 'ok'):
		label(x + 10, Y_BTN + 15, comp.par.Paletteinfo.eval(), C_DIM)
	else:
		button(x, Y_BTN, 270, 30, 'PUT THEM ALL IN MY PALETTE' if k == 'new' else 'UPDATE MY PALETTE', 'palette', on=not busy)


VIEWS['library'] = library_view4

_do_click_b3, _on_change_b3, _on_pulse_b3, _check_b3, _on_start_b3 = do_click, on_change, on_pulse, check, on_start


def lib_open(comp):
	s = state(comp)
	if s.get('cat') or library(comp) is not None:
		_lib_open_b3(comp)
		pal_info(comp)


def do_click(comp, kind, arg):
	if kind not in ('check', 'palette'):
		return _do_click_b3(comp, kind, arg)
	redraw(comp)
	if locked(comp):
		if ui.performMode:
			state(comp)['warn'] = 'Not in Perform Mode'
	elif kind == 'check':
		check_now(comp)
	else:
		pal_update(comp)


def on_change(comp, par, prev):
	_on_change_b3(comp, par, prev)
	if par.name in ('Source', 'Folder', 'Webaddress'):
		s = state(comp)
		if s.get('busy'):
			return
		s['cat'], s['armed'], s['warn'] = {}, None, ''       # otra librería: hay que volver a mirar
		t = comp.op('items')
		t.clear()
		t.appendRow(HEAD)
		fill_menu(comp)
		lib_menu(comp)
		pal_info(comp)
		out(comp, modules=0, outdated=0)
		say(comp, 'Press Check Now')


def on_pulse(comp, par):
	if par.name in ('Check', 'Updatepalette'):
		if not locked(comp):
			check_now(comp) if par.name == 'Check' else pal_update(comp)
		return redraw(comp)
	_on_pulse_b3(comp, par)


def check(comp):
	_check_b3(comp)
	pal_info(comp)


def on_start(comp):
	_on_start_b3(comp)
	pal_info(comp)
'''
u = comp.op('util')
t = u.text
i = t.find(MARK)
j = t.find('# ---- build', i + 10) if i >= 0 else -1
u.text = (t[:i] if i >= 0 else t).rstrip() + chr(10) * 3 + UTIL4.rstrip() + chr(10) + (chr(10) * 2 + t[j:] if j >= 0 else '')     # en su sitio

b = comp.op('build4')
if b is not None:
	b.nodeX, b.nodeY = -900, -150
comp.clearScriptErrors(recurse=True)
M = u.module
M.on_start(comp)
M.tile_draw(comp)
comp.op('list_exec').cook(force=True)
print('build4: hecho (%s)' % VERSION)
