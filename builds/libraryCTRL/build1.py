# libraryCTRL — build1: motor (catálogo local, módulos anticuados, actualizar uno o todos, informe y volver atrás). Fase 1
# Ejecutar DENTRO del COMP (Text DAT build1 → Run Script). Idempotente; conserva los valores del usuario.
#
#   catalog.json (raíz de la librería) → util.check: busca los módulos del proyecto y los compara → items (Table DAT)
#   util.replace: stage (COMP con el cooking apagado) ← .tox nuevo comprobado por sha256 → valores → copia de seguridad del
#   viejo → el viejo se aparta de nombre, se copia el nuevo en su sitio, se pasan los cables y se borra el viejo
#   después: poke (que el módulo se entere de sus valores) y settle (repaso) unos frames más tarde
# No hay nada por frame: todo sale de un pulso. En Perform no hace nada.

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


# ---------------------------------------------------------------------------
# 1. Parámetros: crear o actualizar, sin destruir páginas (checklist #342)
# ---------------------------------------------------------------------------
def page(name):
	for pg in comp.customPages:
		if pg.name == name:
			return pg
	return comp.appendCustomPage(name)


def par(pg, kind, name, label, default=None, **kw):
	p = getattr(comp.par, name, None)
	if p is not None and p.style != kind:
		p.destroy()
		p = None
	new = p is None
	if new:
		p = getattr(pg, 'append' + kind)(name, label=label)[0]
	p.label = label
	for k, v in kw.items():
		setattr(p, k, v)
	if default is not None:
		p.default = default
		if new or kw.get('readOnly'):
			p.val = default
	return p


pg = page('Library')
par(pg, 'Folder', 'Folder', 'Library Folder (empty = the one in your palette)', '')
par(pg, 'Pulse', 'Check', 'Check Now', startSection=True)
par(pg, 'Menu', 'Language', 'News In', menuNames=['ca', 'es', 'en'], menuLabels=['Català', 'Castellano', 'English'])
if comp.par.Language.default != 'ca':
	comp.par.Language.default = 'ca'
par(pg, 'Str', 'Status', 'Status', 'Press Check Now', readOnly=True, startSection=True)

pg = page('Project')
p = par(pg, 'Menu', 'Pick', 'Module', menuNames=['none'], menuLabels=['Press Check Now'])
p.default = p.val = 'none'
par(pg, 'Str', 'Change', 'Version', '', readOnly=True)
par(pg, 'Str', 'News', "What's New", '', readOnly=True)
par(pg, 'Str', 'Note', 'Keep in Mind', '', readOnly=True)
par(pg, 'Str', 'Lost', 'Settings That Will Not Carry Over', '', readOnly=True)
par(pg, 'Pulse', 'Update', 'Update This One', startSection=True)
par(pg, 'Pulse', 'Restore', 'Restore Previous Version')
par(pg, 'Toggle', 'Skip', 'Leave This One Out of Update All', False)
par(pg, 'Pulse', 'Updateall', 'Update All', startSection=True)
par(pg, 'Menu', 'Allwhat', 'Update All Takes', menuNames=['safe', 'lossy'],
	menuLabels=['Only Those That Keep Everything', 'Also Those That Lose Settings'])
if comp.par.Allwhat.default != 'safe':
	comp.par.Allwhat.default = 'safe'
par(pg, 'Str', 'Report', 'Last Result', '', readOnly=True, startSection=True)

pg = page('Backups')
par(pg, 'Folder', 'Backupfolder', 'Folder (empty = Documents)', '')
par(pg, 'Int', 'Keep', 'Copies per Module', 5, normMin=1, normMax=20, min=1, clampMin=True)
par(pg, 'Pulse', 'Openbackups', 'Open Folder')

pg = page('About')
for n, l, v in (('Version', 'Version', VERSION), ('Module', 'Module', 'libraryCTRL · Módulo 57 · CTRL'), ('Docs', 'Docs', 'docs/modulos/libraryCTRL_documentacion.md')):
	par(pg, 'Str', n, l, v, readOnly=True)
comp.sortCustomPages('Library', 'Project', 'Backups', 'About')

# ---------------------------------------------------------------------------
# 2. util
# ---------------------------------------------------------------------------
UTIL = r'''# libraryCTRL util — fase 1: catálogo, módulos del proyecto, actualizar, informe y volver atrás. Todo por pulso.
import hashlib, json, os, re, time

STATE = {}                                       # por ruta del COMP: catálogo, filas, cola, fichas de cada .tox
HEAD = ['path', 'module', 'cat', 'from', 'to', 'state', 'lost', 'losttext', 'skip']
NL = chr(10)
ARROW = ' ' + chr(8594) + ' '


def state(comp):
	return STATE.setdefault(comp.path, {})


def say(comp, msg, name='Status'):
	p = comp.par[name]
	if p.eval() != msg:
		p.val = msg


def out(comp, **kw):
	st = comp.op('state')
	for i, n in enumerate(('modules', 'outdated', 'busy')):
		if n in kw and st.par['const%dvalue' % i].eval() != kw[n]:
			st.par['const%dvalue' % i].val = kw[n]


def locked(comp):
	if ui.performMode:
		say(comp, 'Not in Perform Mode')
		return True
	if state(comp).get('busy'):
		say(comp, 'Still working, wait')
		return True
	return False


# ---- la librería: una carpeta con catalog.json y tox/<CAT>/
def documents():
	return os.path.dirname(os.path.dirname(app.userPaletteFolder))


def library(comp):
	"""Carpeta de la librería. Vacía: la de la paleta (l1vmet3s dentro de ella, o el sitio al que apuntan sus enlaces)."""
	f = comp.par.Folder.eval()
	if f:
		try:
			f = tdu.expandPath(f)
		except Exception:
			pass
		tries = [f, os.path.dirname(f.rstrip('/'))]
	else:
		pal = app.userPaletteFolder
		tries = [os.path.join(pal, 'l1vmet3s'), os.path.dirname(os.path.dirname(os.path.realpath(os.path.join(pal, 'CTRL'))))]
	for t in tries:
		if os.path.isfile(os.path.join(t, 'catalog.json')):
			return t.replace(chr(92), '/')
	return None


def load_catalog(comp):
	s = state(comp)
	root = library(comp)
	s['root'], s['cat'], s['was'] = root, {}, {}
	if root is None:
		return False
	with open(root + '/catalog.json', encoding='utf-8') as f:
		d = json.load(f)
	for m in d['modules']:
		s['cat'][m['name']] = m
		for w in m.get('was', ()):
			s['was'][w] = m['name']
	return True


def fetch(comp, m):
	"""Ruta del .tox comprobado con su sha256, o un texto con el problema."""
	f = state(comp)['root'] + '/' + m['file']
	if not os.path.isfile(f):
		return None, 'file missing: ' + m['file']
	with open(f, 'rb') as h:
		if hashlib.sha256(h.read()).hexdigest() != m['sha256']:
			return None, m['name'] + ': the file does not match the catalog'
	return f, ''


def clear(box):
	for c in list(box.children):
		c.destroy()


def load(comp, f):
	"""Carga un .tox sin que arranque nada: stage tiene el cooking apagado."""
	box = comp.op('stage')
	box.allowCooking = False
	clear(box)
	return box.loadTox(f)


# ---- los módulos del proyecto
def vtuple(v):
	return tuple(int(x) for x in re.findall('[0-9]+', v)[:3])


def identity(comp, o):
	"""(nombre en el catálogo, versión) o None. Sin página About, solo los FX sueltos antiguos, por su nombre."""
	s = state(comp)
	p = getattr(o.par, 'Module', None)
	if p is not None and p.readOnly and getattr(o.par, 'Version', None) is not None:
		w = re.match('[A-Za-z0-9]*', str(p.eval())).group(0)
		n = s['was'].get(w, w)
		return (n, str(o.par.Version.eval()), n != w) if n in s['cat'] else None
	n = re.sub('[0-9]+$', '', o.name)
	if p is None and n in s['cat'] and o.customPages and s['cat'][n]['cat'] == 'FX' and getattr(o.par, 'Bypass', None) is not None:
		return n, '', False
	return None


def walk(comp):
	"""Todos los módulos del proyecto, sin entrar dentro de ellos, de las interfaces de TD ni de los clones."""
	found, todo = [], [c for c in op('/').children if c.isCOMP and c.name not in ('ui', 'sys', 'local', 'perform')]
	while todo:
		o = todo.pop(0)
		if o == comp:
			continue
		k = identity(comp, o)
		if k:
			found.append((o,) + k)
		elif 'libraryCTRL' not in o.tags:
			todo += [c for c in o.children if c.isCOMP]
	return found


def pages(c):
	return [p for p in c.customPars if p.page is not None and p.page.name != 'About']


def spec(comp, m):
	"""Ficha del .tox nuevo (tipo, menú y secuencia de cada parámetro y sus entradas), para avisar antes de cambiar nada."""
	c = state(comp).setdefault('specs', {})
	if m['sha256'] not in c:
		f, why = fetch(comp, m)
		if f is None:
			return None, why
		o = load(comp, f)
		c[m['sha256']] = {'pars': {p.name: (p.style, list(p.menuNames) if p.style == 'Menu' else None) for p in pages(o)},
						  'seqs': [q.name for q in seqs(o)],
						  'ins': [k.inOP.name if k.inOP else '' for k in o.inputConnectors],
						  'outs': [k.outOP.name if k.outOP else '' for k in o.outputConnectors]}
		o.destroy()
	return c[m['sha256']], ''


def seqs(o):
	d = {}
	for p in pages(o):
		if p.sequence is not None:
			d[p.sequence.name] = p.sequence
	return list(d.values())


def touched(p):
	"""¿Lo ha movido alguien? (por expresión, bind o export, o un valor distinto del de fábrica)"""
	if p.isOP and p.mode == ParMode.CONSTANT:
		return bool(p.val)                       # vacío se lee None y de fábrica es ''
	return p.mode != ParMode.CONSTANT or p.eval() != p.default


def matters(p):
	"""¿Se nota si no pasa? Lo tocado, y lo que el audio está moviendo aunque siga con su valor de fábrica (To…, Level…)."""
	if touched(p):
		return True
	a = getattr(p.owner.par, 'Audio', None)
	return bool(p.name.startswith(('To', 'Level')) and p.isNumber and p.eval() and a is not None and a.eval())


def old_audio(p, names):
	"""Nombres de antes del audio común: Band → Hit Band y la fuente Audio Level de Modulate → su banda. (parámetro, valor) o None."""
	band = {'kick': 'low', 'full': 'full'}
	b = getattr(p.owner.par, 'Audioband', None)
	if p.name == 'Audioband' and 'Hitband' in names and p.eval() in band:
		return 'Hitband', band[p.eval()]
	if re.match('M[0-9]src$', p.name) and p.eval() == 'level' and p.name in names:
		return p.name, band.get(b.eval() if b is not None else 'kick', 'low')
	return None


def neutral(old, new, m):
	"""Lo que estrena la versión nueva, en el valor que deja la imagen como estaba (el .tox sale con un ejemplo puesto)."""
	d = {p.name: 'off' for p in pages(new) if re.match('M[0-9]src$', p.name)}
	d.update(m.get('neutral', {}) if m else {})
	r = {}
	for n, v in d.items():
		if getattr(new.par, n, None) is None or getattr(old.par, n, None) is not None:
			continue
		if isinstance(v, dict):
			q = getattr(old.par, v['from'], None)
			if q is None:
				continue
			v = min(v.get('max', 1e9), max(v.get('min', -1e9), q.eval() * v['mul']))
			if new.par[n].style == 'Int':
				v = int(v + 1e-6)
		r[n] = v
	return r


def menu_ok(v, new, old):
	"""La opción existe, o el menú es de los que el módulo rellena solo (el nuevo trae un trozo del viejo)."""
	return v in new or (set(new) < set(old) and v in old)


def kind_ok(p, style):
	return p.style == style or (p.style in ('Str', 'StrMenu', 'File', 'Folder') and style in ('Str', 'StrMenu', 'File', 'Folder')) or \
		(p.style in ('Float', 'Int') and style in ('Float', 'Int'))


def text_of(p):
	if p.mode == ParMode.EXPRESSION:
		return p.expr
	if p.mode == ParMode.BIND:
		return 'bind ' + p.bindExpr
	v = p.eval()
	return ('%.4g' % v) if isinstance(v, float) else str(v)


def losses(o, sp):
	"""Lo que no pasa a la versión nueva: solo lo que se ha tocado."""
	out_, base = [], lambda p: re.sub('[0-9]+', '0', p.name, count=1)
	for p in pages(o):
		if p.style in ('Pulse', 'Momentary', 'Header', 'Sequence') or p.readOnly or not matters(p) or old_audio(p, sp['pars']):
			continue
		n = p.name if p.name in sp['pars'] or p.sequence is None else base(p)
		q = sp['pars'].get(n)
		if q is None or not kind_ok(p, q[0]):
			out_.append('%s = %s' % (p.label, text_of(p)))
		elif p.style == 'Menu' and p.mode == ParMode.CONSTANT and q[1] is not None and not menu_ok(p.eval(), q[1], p.menuNames):
			out_.append('%s = %s' % (p.label, text_of(p)))
	for k, ic in enumerate(o.inputConnectors):
		if ic.connections and end(ic, 'inOP', k, sp['ins']) is None:
			out_.append('cable into input %d' % (k + 1))
	for k, oc in enumerate(o.outputConnectors):
		if oc.connections and end(oc, 'outOP', k, sp['outs']) is None:
			out_.append('cable from output %d' % (k + 1))
	return out_


def end(conn, attr, k, names):
	"""Índice del conector equivalente: por el nombre del In / Out de dentro; si no, el mismo sitio."""
	o = getattr(conn, attr)
	if o is not None and o.name in names:
		return names.index(o.name)
	return k if k < len(names) and not (o is not None and names[k]) else None


def skips(comp):
	return set(comp.fetch('lb_skip', [], search=False))


def check(comp):
	"""Lee el catálogo, mira el proyecto y rellena items, el menú y el estado."""
	s = state(comp)
	t = comp.op('items')
	try:
		ok = load_catalog(comp)
	except Exception as e:
		ok = False
		say(comp, 'catalog.json cannot be read: %s' % e)
	if not ok:
		t.clear()
		t.appendRow(HEAD)
		if s.get('root') is None:
			say(comp, 'No library found: choose the folder that has catalog.json')
		fill_menu(comp)
		out(comp, modules=0, outdated=0)
		return
	rows, bad, sk = [], [], skips(comp)
	for o, n, v, renamed in walk(comp):
		m = s['cat'][n]
		a, b = vtuple(v), vtuple(m['version'])
		st, lost = 'ok', []
		if not a:
			st = 'unknown'
		elif a > b:
			st = 'newer'
		elif a < b:
			st = 'update' if a[0] == b[0] and not renamed else 'major'
		if st in ('update', 'major', 'unknown'):
			sp, why = spec(comp, m)
			if sp is None:
				st = 'blocked'
				bad.append(why)
			else:
				lost = losses(o, sp)
		rows.append([o.path, n, m['cat'], v, m['version'], st, len(lost), ' · '.join(lost), int(o.path in sk)])
	rank = {'update': 0, 'major': 1, 'unknown': 1, 'blocked': 2, 'newer': 3, 'ok': 4}
	rows.sort(key=lambda r: (rank[r[5]], r[0].lower()))
	t.clear()
	t.appendRow(HEAD)
	for r in rows:
		t.appendRow(r)
	clear(comp.op('stage'))
	old = sum(r[5] in ('update', 'major', 'unknown') for r in rows)
	fill_menu(comp)
	out(comp, modules=len(rows), outdated=old)
	say(comp, '%d modules, %s' % (len(rows), 'all up to date' if not old else '%d with a newer version' % old) +
		(' · ' + bad[0] if bad else ''))


def rows(comp):
	t = comp.op('items')
	return [dict(zip(HEAD, [c.val for c in t.row(i)])) for i in range(1, t.numRows)]


def row(comp, path=None):
	path = path or comp.par.Pick.eval()
	return next((r for r in rows(comp) if r['path'] == path), None)


def short(comp, path):
	base = comp.parent().path.rstrip('/') + '/'
	return path[len(base):] if path.startswith(base) else path


def fill_menu(comp):
	p, rr = comp.par.Pick, rows(comp)
	names = [r['path'] for r in rr] or ['none']
	labels = []
	for r in rr:
		l = short(comp, r['path'])
		if r['state'] in ('update', 'major', 'unknown', 'blocked'):
			l += '   %s%s%s' % (r['from'] or '?', ARROW, r['to'])
			if int(r['lost']):
				l += '   (%s lost)' % r['lost']
		elif r['state'] == 'newer':
			l += '   %s, newer than the library' % r['from']
		labels.append(l)
	cur = p.eval()
	p.menuNames, p.menuLabels = names, labels or ['Press Check Now']
	p.val = cur if cur in names else names[0]
	show(comp)


def show(comp):
	"""La ficha del módulo elegido."""
	s, r = state(comp), row(comp)
	m = s.get('cat', {}).get(r['module']) if r else None
	la = comp.par.Language.eval()
	ch = ''
	if r:
		ch = r['from'] or 'before versions'
		if r['state'] in ('update', 'major', 'unknown', 'blocked'):
			ch += ARROW + r['to']
		else:
			ch += ' · up to date' if r['state'] == 'ok' else ' · newer than the library (%s)' % r['to']
		if r['state'] in ('major', 'unknown'):
			ch += ' · big change: only one by one'
	say(comp, ch, 'Change')
	late = bool(r) and r['state'] in ('update', 'major', 'unknown')
	say(comp, m.get('news', {}).get(la, '').replace('`', '') if m and late else '', 'News')
	nt = m.get('note', {}).get(la, '') if m and late else ''
	care = m.get('care') if m and late else None
	if care and vtuple(r['from']) < vtuple(care['before']):
		nt = care[la] + (' ' + nt if nt else '')
	say(comp, nt.replace('`', ''), 'Note')
	say(comp, r['losttext'] if r else '', 'Lost')
	v = bool(r) and r['skip'] == '1'
	if comp.par.Skip.eval() != v:
		comp.par.Skip.val = v


def set_skip(comp, on):
	r = row(comp)
	if r is None or (r['skip'] == '1') == on:
		return
	sk = skips(comp)
	(sk.add if on else sk.discard)(r['path'])
	comp.store('lb_skip', sorted(sk))
	t = comp.op('items')
	for i in range(1, t.numRows):
		if t[i, 'path'].val == r['path']:
			t[i, 'skip'] = int(on)


# ---- pasar lo de uno a otro
def raw(p, base):
	v = p.val
	if isinstance(v, td.OP):
		return base.relativePath(v)
	return v


def transfer(old, new, m):
	"""Valores, expresiones, binds, secuencias y lo que el módulo guarda aparte. Devuelve (lo que debe quedar, lo perdido)."""
	want, lost = {}, []
	names = set(p.name for p in pages(new))
	for n, v in neutral(old, new, m).items():
		new.par[n].val = v
		want[n] = (ParMode.CONSTANT, new.par[n].eval(), '')
	nseq = {q.name: q for q in seqs(new)}
	for q in seqs(old):
		if q.name in nseq and nseq[q.name].numBlocks != q.numBlocks:
			nseq[q.name].numBlocks = q.numBlocks
	for p in pages(old):
		if p.style in ('Pulse', 'Momentary', 'Header', 'Sequence'):
			continue
		ro = p.readOnly
		if ro and p.mode != ParMode.CONSTANT:
			continue                             # lecturas del propio módulo
		al = None if ro else old_audio(p, names)
		if al:
			new.par[al[0]].val = al[1]
			want[al[0]] = (ParMode.CONSTANT, al[1], '')
			continue
		q = getattr(new.par, p.name, None)
		if q is None or not kind_ok(p, q.style) or q.readOnly != ro:
			if not ro and matters(p):
				lost.append('%s = %s' % (p.label, text_of(p)))
			continue
		try:
			if ro:
				q.readOnly = False
				q.val = raw(p, old.parent())
				q.readOnly = True
				continue
			if p.style == 'Menu' and p.eval() not in q.menuNames:
				if p.mode == ParMode.CONSTANT and not menu_ok(p.eval(), q.menuNames, p.menuNames):
					if touched(p):
						lost.append('%s = %s' % (p.label, text_of(p)))
					continue
				q.menuNames, q.menuLabels = p.menuNames, p.menuLabels
			v = p.eval() if p.style == 'Menu' else raw(p, old.parent())
			if p.mode != ParMode.EXPORT:
				q.val = v
			if p.mode == ParMode.EXPRESSION:
				q.expr = p.expr
				q.mode = ParMode.EXPRESSION
			elif p.mode == ParMode.BIND:
				q.bindExpr = p.bindExpr
				q.mode = ParMode.BIND
			want[p.name] = (p.mode, v, p.expr if p.mode == ParMode.EXPRESSION else p.bindExpr if p.mode == ParMode.BIND else '')
		except Exception as e:
			lost.append('%s = %s (%s)' % (p.label, text_of(p), e))
	k = m.get('keep', {}) if m else {}
	for n in k.get('dats', ()):
		if old.op(n) is not None and new.op(n) is not None:
			new.op(n).text = old.op(n).text
	for n in k.get('storage', ()):
		if n in old.storage:
			new.store(n, old.storage[n])
	for n in ('parentshortcut', 'opshortcut'):
		a, b = getattr(old.par, n, None), getattr(new.par, n, None)
		if a is not None and b is not None and a.eval() and a.eval() != b.eval():
			b.val = a.eval()
	return want, lost


def rewire(old, new):
	"""Los cables, conectando el nuevo sobre el sitio del viejo: borrar antes el viejo corre las entradas de un Composite."""
	lost = []
	ins = [k.inOP.name if k.inOP else '' for k in new.inputConnectors]
	outs = [k.outOP.name if k.outOP else '' for k in new.outputConnectors]
	for k, ic in enumerate(old.inputConnectors):
		for src in list(ic.connections):
			i = end(ic, 'inOP', k, ins)
			try:
				new.inputConnectors[i].connect(new.outputConnectors[src.index] if src.owner == old else src)
			except Exception:
				lost.append('cable from %s' % src.owner.name)
	for k, oc in enumerate(old.outputConnectors):
		for dst in list(oc.connections):
			if dst.owner in (old, new):
				continue
			i = end(oc, 'outOP', k, outs)
			try:
				dst.connect(new.outputConnectors[i])
			except Exception:
				lost.append('cable into %s' % dst.owner.name)
	return lost


# ---- copias de seguridad
def backups(comp):
	f = comp.par.Backupfolder.eval()
	return (f or os.path.join(documents(), 'l1vmet3s_av', 'libraryCTRL', 'backups')).replace(chr(92), '/')


def project_name():
	return re.sub('([.][0-9]+)?[.]toe$', '', project.name)


def read_index(comp):
	f = backups(comp) + '/index.json'
	try:
		with open(f, encoding='utf-8') as h:
			return json.load(h)
	except FileNotFoundError:
		return []


def write_index(comp, d):
	f = backups(comp) + '/index.json'
	with open(f + '.tmp', 'w', encoding='utf-8') as h:
		json.dump(d, h, ensure_ascii=False, indent=1)
	os.replace(f + '.tmp', f)


def copies(comp, path):
	return [e for e in read_index(comp) if e['project'] == project_name() and e['path'] == path and os.path.isfile(backups(comp) + '/' + e['file'])]


def backup(comp, o, name, ver):
	root, pj = backups(comp), project_name()
	safe = re.sub('[^A-Za-z0-9_-]+', '_', pj)
	os.makedirs(root + '/' + safe, exist_ok=True)
	idx = read_index(comp)
	stem = '%s/%s_%s_%s' % (safe, re.sub('[^A-Za-z0-9_-]+', '_', o.path.strip('/')), ver or '0', time.strftime('%Y%m%d_%H%M%S'))
	f, k = stem + '.tox', 1
	while os.path.exists(root + '/' + f):
		k += 1
		f = '%s_%d.tox' % (stem, k)
	o.save(root + '/' + f)
	if not os.path.isfile(root + '/' + f):
		raise IOError('the backup was not written')
	idx.append({'project': pj, 'path': o.path, 'module': name, 'version': ver, 'file': f, 'time': time.strftime('%Y-%m-%d %H:%M:%S')})
	mine = [e for e in idx if e['project'] == pj and e['path'] == o.path]
	for e in mine[:-max(1, int(comp.par.Keep.eval()))]:
		idx.remove(e)
		if os.path.isfile(root + '/' + e['file']):
			os.remove(root + '/' + e['file'])
	write_index(comp, idx)


# ---- el cambio
LOOK = ('nodeX', 'nodeY', 'nodeWidth', 'nodeHeight', 'color', 'comment', 'viewer')


def replace(comp, path, f, m, ver, keepvals=True):
	"""Cambia el módulo de path por el del archivo f. Devuelve un dict con lo que hay que repasar después."""
	old = op(path)
	box = old.parent()
	new = load(comp, f)
	want, lost = transfer(old, new, m) if keepvals else ({}, [])
	backup(comp, old, m['name'], ver)
	name, look, tags, cook = old.name, {k: getattr(old, k) for k in LOOK}, set(old.tags), old.allowCooking
	sel = old.selected
	stop = m.get('stop')
	if stop and hasattr(old, stop):
		try:
			getattr(old, stop)()
		except Exception as e:
			print('libraryCTRL: %s de %s: %s' % (stop, name, e))
	docked = list(old.docked)
	for d in docked:
		d.dock = None                            # si no, se irían con el viejo
	new.name = name
	old.name = name + '_libold'
	c = None
	try:
		c = box.copy(new, name=name)             # aquí arranca: ya con sus valores y su nombre
		lost += rewire(old, c)
	except Exception:
		if c is not None:
			c.destroy()
		old.name = name
		for d in docked:
			d.dock = old
		raise
	old.destroy()
	clear(comp.op('stage'))
	for k, v in look.items():
		try:
			setattr(c, k, v)
		except Exception as e:
			print('libraryCTRL: %s.%s: %s' % (name, k, e))
	for t in tags:
		c.tags.add(t)
	for d in docked:
		d.dock = c
	c.selected = sel
	c.allowCooking = True
	return {'path': path, 'want': want, 'lost': lost, 'cook': cook, 'cat': m['cat'], 'new': c.id}


def pool(o):
	"""Parameter Execute del módulo que vigilan sus propios parámetros."""
	r = []
	for d in o.findChildren(type=parameterexecuteDAT, depth=1):
		if d.par.active.eval() and d.par.valuechange.eval():
			w = d.par.op.eval()
			if w == o or (isinstance(w, (list, tuple)) and o in w):
				r.append(d)
	return r


def poke(job):
	"""Los valores llegaron con el módulo parado: se le avisa de cada uno como si se hubiera movido a mano. Hay módulos que
	guardan tablas o texturas calculadas a partir de sus parámetros. Los CTRL y XPORT lo hacen solos al cargarse."""
	o = op(job['path'])
	if o is None or job['cat'] in ('CTRL', 'XPORT'):
		return
	ch = [n for n, w in job['want'].items() if getattr(o.par, n, None) is not None and (w[0] != ParMode.CONSTANT or o.par[n].eval() != o.par[n].default)]
	for d in pool(o):
		pat = d.par.pars.eval()
		t = d.text
		i = t.find('def onValueChange')
		j = t.find('def ', i + 5)
		one = re.findall("op[(]'util'[)][.]module[.]([a-z_]+)[(]parent[(][)][)]", t[i:j if j > 0 else len(t)])
		try:
			if len(one) == 1 and pat.strip() == '*':
				getattr(o.op('util').module, one[0])(o)
				continue
			for n in tdu.match(pat, ch):
				d.module.onValueChange(o.par[n], o.par[n].default)
		except Exception as e:
			print('libraryCTRL: %s de %s: %s' % (d.name, o.name, e))


def differs(p, w):
	if p.mode != w[0]:
		return True
	if w[0] == ParMode.EXPRESSION:
		return p.expr != w[2]
	if w[0] == ParMode.BIND:
		return p.bindExpr != w[2]
	if w[0] != ParMode.CONSTANT:
		return False
	a, b = p.eval() if p.style == 'Menu' else raw(p, p.owner.parent()), w[1]
	if isinstance(b, float) or isinstance(a, float):
		return abs(float(a) - float(b)) > 1e-6 * max(1.0, abs(float(b)))
	return a != b


def settle(job, fix=True):
	"""Repaso: un módulo puede tocar sus propios pars al avisarle de otro (Modulate: Target → Min / Max)."""
	o, bad = op(job['path']), []
	if o is None:
		return ['?']
	for n, w in job['want'].items():
		p = getattr(o.par, n, None)
		if p is None or not differs(p, w):
			continue
		if not fix:
			bad.append('%s = %s' % (p.label, w[2] or w[1]))
			continue
		try:
			if w[0] == ParMode.EXPRESSION:
				p.expr = w[2]
				p.mode = w[0]
			elif w[0] == ParMode.BIND:
				p.bindExpr = w[2]
				p.mode = w[0]
			elif w[0] == ParMode.CONSTANT:
				p.val = w[1]
		except Exception as e:
			print('libraryCTRL: %s: %s' % (n, e))
	return bad


# ---- la cola: un módulo detrás de otro, con unos frames para que cada uno se asiente
def recording(comp):
	for r in rows(comp):
		if r['module'] == 'recXPORT' and op(r['path']) is not None:
			c = op(r['path']).op('out2')
			if c is not None and c['recording'] is not None and c['recording'].eval() > 0:
				return True
	return False


def learn_off(comp):
	"""Un midiCTRL o un consoleCTRL con Learn encendido aprendería de la propia actualización."""
	l = []
	for r in rows(comp):
		o = op(r['path'])
		p = getattr(o.par, 'Learn', None) if o is not None else None
		if p is not None and p.style == 'Toggle' and p.mode == ParMode.CONSTANT and p.eval():
			p.val = False
			l.append(r['path'])
	return l


def start(comp, jobs):
	"""jobs: [(ruta, 'update' o archivo de una copia)]"""
	s = state(comp)
	if not jobs:
		return
	if recording(comp):
		say(comp, 'recXPORT is recording: stop it first')
		return
	s['busy'], s['queue'], s['done'], s['log'] = True, list(jobs), 0, []
	s['total'] = len(jobs)
	s['learn'] = learn_off(comp)
	out(comp, busy=1)
	say(comp, 'Updating 1 / %d' % len(jobs))
	later(comp, 'step', 3 if s['learn'] else 1)


def later(comp, fn, frames):
	run("args[0].valid and getattr(args[0].op('util').module, args[1])(args[0])", comp, fn, delayRef=op.TDResources, delayFrames=frames)


def step(comp):
	s = state(comp)
	if not s.get('queue'):
		return finish(comp)
	path, what = s['queue'].pop(0)
	r = row(comp, path)
	s['job'] = None
	say(comp, 'Updating %d / %d: %s' % (s['total'] - len(s['queue']), s['total'], short(comp, path)))
	try:
		if r is None or op(path) is None:
			raise IOError('it is no longer there')
		m = s['cat'][r['module']]
		if ui.performMode:
			raise IOError('not in Perform Mode')
		k = identity(comp, op(path))
		if not k or k[0] != r['module']:
			raise IOError('it is not the same module any more: press Check Now')
		if what == 'update':
			f, why = fetch(comp, m)
			if f is None:
				raise IOError(why)
			j = replace(comp, path, f, m, k[1])
		else:
			j = replace(comp, path, what['file'], m, k[1], False)
		j['from'], j['to'] = k[1] or '?', str(op(path).par.Version.eval()) if getattr(op(path).par, 'Version', None) is not None else '?'
		s['job'] = j
	except Exception as e:
		s['log'].append({'path': path, 'error': str(e)})
		clear(comp.op('stage'))
		return later(comp, 'step', 1)
	later(comp, 'do_poke', 4)


def do_poke(comp):
	j = state(comp)['job']
	if j['want']:
		poke(j)
	for k in (3, 6, 10):
		later(comp, 'do_settle', k)
	later(comp, 'do_close', 14)


def do_settle(comp):
	settle(state(comp)['job'])


def alive(o):
	"""Errores de verdad: los que quedan al volver a procesar lo que se quejó mientras se cargaba."""
	for p in o.customPars:
		if p.readOnly and p.mode == ParMode.EXPRESSION:
			try:
				p.eval()
			except Exception:
				pass
	if o.errors(recurse=True):
		o.clearScriptErrors(recurse=True)
		for c in o.findChildren(key=lambda c: bool(c.errors())):
			c.cook(force=True)
	return o.errors(recurse=True)


def do_close(comp):
	s = state(comp)
	j = s['job']
	j['lost'] += settle(j, fix=False)
	o = op(j['path'])
	if o is not None:
		e = alive(o)
		o.allowCooking = j['cook']
		j['errors'] = e.strip().split(NL)[0][:200] if e else ''
	s['log'].append(j)
	step(comp)


def finish(comp):
	s = state(comp)
	for p in s.get('learn', ()):
		if op(p) is not None:
			op(p).par.Learn.val = True
	log = s['log']
	lines = [time.strftime('%Y-%m-%d %H:%M')]
	good = [j for j in log if 'error' not in j]
	for j in log:
		if 'error' in j:
			lines.append('%s  NOT CHANGED: %s' % (short(comp, j['path']), j['error']))
			continue
		lines.append('%s  %s%s%s  %s' % (short(comp, j['path']), j['from'], ARROW, j['to'], 'nothing lost' if not j['lost'] else 'not carried over:'))
		lines += ['    ' + x for x in j['lost']]
		if j['errors']:
			lines.append('    error: ' + j['errors'])
	comp.op('report').text = NL.join(lines)
	n = sum(len(j['lost']) for j in good)
	s['busy'] = False
	s['job'] = None
	out(comp, busy=0)
	check(comp)
	msg = '%d changed' % len(good)
	if len(good) < len(log):
		msg += ', %d not changed' % (len(log) - len(good))
	msg += ', nothing lost' if not n else ', %d setting%s not carried over' % (n, '' if n == 1 else 's')
	if any(j['errors'] for j in good):
		msg += ', with errors'
	say(comp, msg + ' (details in the report DAT)', 'Report')


# ---- los pulsos
def on_update(comp):
	s, r = state(comp), row(comp)
	if r is None or 'cat' not in s:
		say(comp, 'Press Check Now first')
		return
	if r['state'] not in ('update', 'major', 'unknown'):
		say(comp, short(comp, r['path']) + ': nothing to update')
		return
	if int(r['lost']) or r['state'] != 'update':
		a = s.get('armed')
		if not a or a[0] != r['path'] or time.time() - a[1] > 10:
			s['armed'] = (r['path'], time.time())
			say(comp, ('%s setting%s will be lost' % (r['lost'], '' if r['lost'] == '1' else 's') if int(r['lost']) else 'Big change') + ': press Update again within 10 s')
			return
	s['armed'] = None
	start(comp, [(r['path'], 'update')])


def takes(comp):
	"""Lo que cogería Update All: (los anticuados, los que de verdad cambiaría)"""
	lossy = comp.par.Allwhat.eval() == 'lossy'
	late = [r for r in rows(comp) if r['state'] == 'update' and r['skip'] != '1']
	return late, [(r['path'], 'update') for r in late if lossy or not int(r['lost'])]


def on_update_all(comp):
	if 'cat' not in state(comp):
		say(comp, 'Press Check Now first')
		return
	late, jobs = takes(comp)
	if not jobs:
		say(comp, 'Nothing to update' if not late else '%d would lose settings: one by one, or Update All Takes' % len(late))
		return
	start(comp, jobs)


def on_restore(comp):
	s, r = state(comp), row(comp)
	if r is None or 'cat' not in s:
		say(comp, 'Press Check Now first')
		return
	c = copies(comp, r['path'])
	if not c:
		say(comp, short(comp, r['path']) + ': no previous version saved')
		return
	start(comp, [(r['path'], {'file': backups(comp) + '/' + c[-1]['file']})])


def on_change(comp, par, prev):
	if par.name == 'Pick' or par.name == 'Language':
		a = state(comp).get('armed')
		if a and a[0] != comp.par.Pick.eval():
			state(comp)['armed'] = None
		show(comp)
	elif par.name == 'Skip':
		set_skip(comp, bool(par.eval()))


def on_pulse(comp, par):
	if par.name == 'Openbackups':
		os.makedirs(backups(comp), exist_ok=True)
		ui.viewFile(backups(comp))
	elif par.name in ('Check', 'Update', 'Updateall', 'Restore'):
		if not locked(comp):
			{'Check': check, 'Update': on_update, 'Updateall': on_update_all, 'Restore': on_restore}[par.name](comp)


def on_start(comp):
	"""Al abrir el proyecto o soltar el .tox: en blanco. No mira nada hasta que se pulsa Check Now."""
	STATE.pop(comp.path, None)
	t = comp.op('items')
	t.clear()
	t.appendRow(HEAD)
	clear(comp.op('stage'))
	fill_menu(comp)
	out(comp, modules=0, outdated=0, busy=0)
	say(comp, 'Press Check Now')
'''

ut = make(textDAT, 'util', -600, 300)
ut.text = UTIL
setpar(ut, 'language', 'python')

box = make(baseCOMP, 'stage', -125, 300)
box.allowCooking = False
box.viewer = False
for c in list(box.children):
	c.destroy()
make(tableDAT, 'items', -425, 300)
rp = make(textDAT, 'report', -275, 300)

pe = make(parameterexecuteDAT, 'list_exec', -600, 150)
pe.text = '''# list_exec: pars del propio libraryCTRL → util
def onValueChange(par, prev):
	op('util').module.on_change(me.parent(), par, prev)
	return

def onPulse(par):
	op('util').module.on_pulse(me.parent(), par)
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
setpar(pe, 'op', '..')
setpar(pe, 'pars', 'Pick Language Skip Check Update Updateall Restore Openbackups')
for k, v in (('custom', True), ('builtin', False), ('valuechange', True), ('onpulse', True), ('active', True)):
	setpar(pe, k, v)

st = make(executeDAT, 'start', -600, 0)
st.text = '''# start: al abrir el proyecto o soltar el .tox. Nada por frame.
def onStart():
	op('util').module.on_start(me.parent())
	return

def onCreate():
	op('util').module.on_start(me.parent())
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
setpar(st, 'start', True)
setpar(st, 'create', True)
setpar(st, 'framestart', False)
setpar(st, 'active', True)

# ---------------------------------------------------------------------------
# 3. Salida
# ---------------------------------------------------------------------------
sc = make(constantCHOP, 'state', -300, 0)
if sc.seq.const.numBlocks < 3:
	sc.seq.const.numBlocks = 3
for i, n in enumerate(('modules', 'outdated', 'busy')):
	setpar(sc, 'const%dname' % i, n)
no = make(nullCHOP, 'null_out', -125, 0)
connect(no, 0, sc)
o1 = make(outCHOP, 'out1', 50, 0)
setpar(o1, 'label', 'state')
connect(o1, 0, no)
if comp.op('tile') is None:
	comp.par.opviewer = './report'
comp.tags.add('libraryCTRL')
comp.showCustomOnly = True
comp.viewer = True
b1 = comp.op('build1')
if b1 is not None:
	b1.nodeX, b1.nodeY = -900, 300
ut.module.on_start(comp)
pe.cook(force=True)
print('build1: hecho (%s)' % VERSION)
