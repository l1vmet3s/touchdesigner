# core: nucleo de sourceCTRL. Trae un texto de un proveedor (Text DATs prov_*) y lo escribe en Target.par.Text (readGEN).
#
# Contrato de un proveedor (Text DAT prov_<nombre>, usado como modulo):
#   LABEL, ORDER, THREADED (True = descarga en un hilo), QUERY_PAR ('Query' o 'File': el par de Source que usa),
#   MODES = [(nombre, etiqueta)], LICENSE
#   items(mode, query, ctx)                  -> lista de elementos (articulos, archivos...); [''] si el modo no los usa
#   get(mode, item, lang, length, ctx)       -> {'title','text','lang','credit','license','url'}   (en el hilo si THREADED:
#                                               solo Python puro, sin tocar TouchDesigner; ctx es un dict simple)
#
# Estado en comp.storage: sc_index (elemento actual). Trabajos en curso en JOBS (dict del modulo por ruta del COMP).
import json, os, re, time, random, hashlib, threading, glob, ssl
import urllib.request, urllib.error

UA = 'sourceCTRL/1.0 (TouchDesigner module)'    # nombre generico de cliente (sin datos personales)
_NET = {'ctx': None}    # contexto SSL de reserva (ver http_get)
JOBS = {}             # ruta del COMP -> {'id', 'state', 'result', 'err', 't0', 'args'}
TIMEOUT = 45.0          # segundos de espera de un trabajo
HARD_MAX = 20000        # tope duro de caracteres de readGEN
SENT = re.compile(r'[.!?…»”"](?=\s|$)')


# ---------------------------------------------------------------------------
# utilidades
# ---------------------------------------------------------------------------
def status(comp, msg):
	comp.par.Status = msg


def set_state(comp, name, val):
	c = comp.op('const_state')
	if c is None:
		return
	for k in range(c.seq.const.numBlocks):
		if getattr(c.par, 'const%dname' % k).eval() == name:
			p = getattr(c.par, 'const%dvalue' % k)
			if p.eval() != val:
				p.val = val
			return


def providers(comp):
	out = []
	for c in comp.children:
		if c.name.startswith('prov_') and c.family == 'DAT':
			try:
				m = c.module
				out.append((getattr(m, 'ORDER', 50), c.name[5:], getattr(m, 'LABEL', c.name[5:])))
			except Exception as e:
				print('sourceCTRL: %s no compila: %s' % (c.name, e))
	return [(n, l) for _, n, l in sorted(out)]


def pmod(comp):
	d = comp.op('prov_' + str(comp.par.Provider.eval()))
	return d.module if d is not None else None


def refresh_menus(comp):
	"""Provider = los prov_* presentes; Mode = los del proveedor elegido (se conserva el valor si sigue valiendo)."""
	pr = providers(comp)
	names = [n for n, _ in pr] or ['none']
	labels = [l for _, l in pr] or ['(no providers)']
	p = comp.par.Provider
	if list(p.menuNames) != names or list(p.menuLabels) != labels:
		keep = p.eval()
		p.menuNames, p.menuLabels = names, labels
		p.val = keep if keep in names else names[0]
	m = pmod(comp)
	modes = list(getattr(m, 'MODES', [])) or [('none', '(none)')]
	names = [n for n, _ in modes]
	labels = [l for _, l in modes]
	p = comp.par.Mode
	if list(p.menuNames) != names or list(p.menuLabels) != labels:
		keep = p.eval()
		p.menuNames, p.menuLabels = names, labels
		p.val = keep if keep in names else names[0]


def target(comp):
	t = comp.par.Target.eval()
	if t is None:
		status(comp, 'No Target: drag a readGEN onto Target')
		set_state(comp, 'ok', 0)
		return None
	if getattr(t.par, 'Text', None) is None:
		status(comp, '%s has no Text parameter (is it a readGEN?)' % t.name)
		set_state(comp, 'ok', 0)
		return None
	return t


def query(comp, m=None):
	m = m or pmod(comp)
	name = getattr(m, 'QUERY_PARS', {}).get(str(comp.par.Mode.eval())) or getattr(m, 'QUERY_PAR', 'Query')   # un modo puede tener su propio campo (Date)
	p = getattr(comp.par, name, None)
	if p is None:
		p = comp.par.Query
	return str(p.eval())


def _roots_only_context():
	"""Contexto SSL con solo las raices de confianza de Windows. El de por defecto tambien carga el almacen de intermedios,
	y un certificado caducado ahi (medido en este ordenador) rompe cualquier conexion con 'certificate has expired'."""
	c = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
	c.verify_mode = ssl.CERT_REQUIRED
	c.check_hostname = True
	for der, enc, _trust in ssl.enum_certificates('ROOT'):
		if enc == 'x509_asn':
			try:
				c.load_verify_locations(cadata=ssl.DER_cert_to_PEM_cert(der))
			except Exception:
				pass
	return c


def http_get(url, timeout=10, accept='application/json'):
	"""GET -> texto. Segura para llamar desde un hilo. La verificacion del certificado siempre esta activa: si el contexto normal
	falla por un certificado caducado del sistema, se repite con las raices de Windows."""
	req = urllib.request.Request(url, headers={'User-Agent': UA, 'Accept': accept})
	ctx = _NET['ctx']
	try:
		with urllib.request.urlopen(req, timeout=timeout, context=ctx) as r:
			return r.read().decode('utf-8')
	except urllib.error.URLError as e:
		if ctx is None and isinstance(getattr(e, 'reason', None), ssl.SSLCertVerificationError) and hasattr(ssl, 'enum_certificates'):
			_NET['ctx'] = _roots_only_context()
			with urllib.request.urlopen(req, timeout=timeout, context=_NET['ctx']) as r:
				return r.read().decode('utf-8')
		raise


def ctx_of(comp):
	"""Datos simples para el proveedor (puede correr en un hilo): nada de objetos de TouchDesigner."""
	clip = ''
	if comp.par.Mode.eval() == 'clipboard':
		try:
			clip = ui.clipboard or ''
		except Exception:
			clip = ''
	return {'clipboard': clip, 'minchars': int(comp.par.Minchars.eval()), 'http': http_get}


def items(comp):
	m = pmod(comp)
	if m is None:
		return []
	try:
		its = m.items(comp.par.Mode.eval(), query(comp, m), ctx_of(comp))
	except Exception as e:
		status(comp, 'ERROR: ' + str(e))
		return []
	set_state(comp, 'count', len(its))
	return its


def cur(comp):
	return int(comp.fetch('sc_index', 0, search=False))


def reset_index(comp):
	comp.store('sc_index', 0)
	comp.par.Item = ''


# ---------------------------------------------------------------------------
# texto: parrafos, recorte
# ---------------------------------------------------------------------------
def to_paragraphs(raw):
	"""Texto -> lista de parrafos. Cada linea es un parrafo; un | del origen (que en readGEN es salto de parrafo) pasa a /."""
	s = str(raw).replace('\r\n', '\n').replace('\r', '\n').replace('\t', ' ').replace('|', '/')
	out = []
	for ln in s.split('\n'):
		ln = re.sub(r'[  ]+', ' ', ln).strip()
		if ln:
			out.append(ln)
	return out


def cut_sentence(s, limit):
	"""s cortado en el ultimo fin de frase dentro de limit; sin fin de frase, en la ultima palabra (con ...)."""
	if len(s) <= limit:
		return s
	w = s[:limit + 1]
	ms = [m for m in SENT.finditer(w) if m.end() <= limit]
	if ms and ms[-1].end() > limit * 0.4:
		return w[:ms[-1].end()]
	k = w[:limit].rfind(' ')
	return (w[:k] if k > 0 else w[:limit]).rstrip(' ,;:') + '…'


def fit(paras, budget):
	"""Parrafos que caben en budget caracteres (unidos con |); el ultimo, cortado en frase. -> (lista, recortado)"""
	out, used = [], 0
	for p in paras:
		add = len(p) + (1 if out else 0)
		if used + add <= budget:
			out.append(p)
			used += add
			continue
		room = budget - used - (1 if out else 0)
		if room >= 80 or not out:
			out.append(cut_sentence(p, max(room, 20)))
		return out, True
	return out, False


# ---------------------------------------------------------------------------
# cache sin conexion (solo proveedores con hilo)
# ---------------------------------------------------------------------------
def cache_dir(comp):
	d = str(comp.par.Cachefolder.eval()).strip()
	return d or os.path.join(os.path.expanduser('~'), 'Documents', 'l1vmet3s_av', 'sourceCTRL')


def _key(prov, args):
	mode, item, lang, length, _ = args
	if mode == 'random':
		return None
	return hashlib.sha1('|'.join([prov, mode, item, lang, length]).encode('utf-8')).hexdigest()[:16]


def save_cache(comp, res, args):
	try:
		prov = str(comp.par.Provider.eval())
		d = cache_dir(comp)
		os.makedirs(d, exist_ok=True)
		k = _key(prov, args)
		if k is None:
			k = 'random_%s_%s' % (args[2], hashlib.sha1(str(res.get('title', '')).encode('utf-8')).hexdigest()[:12])
		with open(os.path.join(d, '%s__%s.json' % (prov, k)), 'w', encoding='utf-8') as f:
			json.dump(res, f, ensure_ascii=False)
	except Exception as e:
		print('sourceCTRL: no se pudo guardar la cache: %s' % e)


def load_cache(comp, args):
	try:
		prov = str(comp.par.Provider.eval())
		d = cache_dir(comp)
		k = _key(prov, args)
		if k is not None:
			path = os.path.join(d, '%s__%s.json' % (prov, k))
		else:
			fs = glob.glob(os.path.join(d, '%s__random_%s_*.json' % (prov, args[2])))
			if not fs:
				return None
			path = random.choice(fs)
		with open(path, encoding='utf-8') as f:
			return json.load(f)
	except Exception:
		return None


# ---------------------------------------------------------------------------
# pedir, esperar, aplicar
# ---------------------------------------------------------------------------
def poll_on(comp, on):
	e = comp.op('exec_poll')
	if e is not None:
		e.par.framestart = bool(on)


def _run(path, jid, getter, args):
	try:
		res = getter(*args)
		job = JOBS.get(path)
		if job is not None and job['id'] == jid:
			job['result'] = res
			job['state'] = 'done'
	except Exception as e:
		job = JOBS.get(path)
		if job is not None and job['id'] == jid:
			job['err'] = '%s' % (e,) or type(e).__name__
			job['net'] = isinstance(e, OSError)      # fallo de red (URLError, timeout, SSL...) -> vale la cache sin conexion
			job['state'] = 'error'


def request(comp, index=None):
	m = pmod(comp)
	if m is None:
		status(comp, 'No provider')
		return
	if target(comp) is None:
		return
	job = JOBS.get(comp.path)
	if job is not None and job['state'] == 'running':
		status(comp, 'Busy: waiting for the current fetch')
		return
	its = items(comp)
	if not its:
		status(comp, 'Nothing to fetch (empty %s)' % getattr(m, 'QUERY_PAR', 'Query'))
		set_state(comp, 'ok', 0)
		return
	i = (cur(comp) if index is None else index) % len(its)
	comp.store('sc_index', i)
	set_state(comp, 'index', i)
	comp.par.Item = '%d / %d' % (i + 1, len(its))
	args = (comp.par.Mode.eval(), its[i], str(comp.par.Lang.eval()), str(comp.par.Length.eval()), ctx_of(comp))
	if not m.THREADED:
		try:
			res = m.get(*args)
		except Exception as e:
			fail(comp, e, args, m)
			return
		apply(comp, res, args, m)
		return
	jid = time.time()
	JOBS[comp.path] = {'id': jid, 'state': 'running', 'result': None, 'err': '', 't0': jid, 'args': args}
	threading.Thread(target=_run, args=(comp.path, jid, m.get, args), daemon=True).start()
	set_state(comp, 'busy', 1)
	status(comp, 'Fetching…')
	poll_on(comp, True)


def poll(comp):
	"""Desde exec_poll en cada frame (solo encendido mientras hay un trabajo)."""
	job = JOBS.get(comp.path)
	if job is None:
		poll_on(comp, False)
		set_state(comp, 'busy', 0)
		return
	if job['state'] == 'running':
		if time.time() - job['t0'] > TIMEOUT:
			JOBS.pop(comp.path, None)
			set_state(comp, 'busy', 0)
			poll_on(comp, False)
			fail(comp, 'timeout (%d s)' % TIMEOUT, job['args'], pmod(comp))
		return
	JOBS.pop(comp.path, None)
	set_state(comp, 'busy', 0)
	poll_on(comp, False)
	m = pmod(comp)
	if job['state'] == 'done':
		apply(comp, job['result'], job['args'], m)
	else:
		fail(comp, job['err'], job['args'], m, nocache=not job.get('net', False))


def fail(comp, err, args, m, nocache=False):
	msg = str(err) or 'unknown error'
	if 'HTTP Error 429' in msg:
		msg = 'too many requests (Wikipedia limits fast clients): wait a few seconds'
	if m is not None and getattr(m, 'THREADED', False) and not nocache and comp.par.Offlinecache.eval():
		res = load_cache(comp, args)
		if res:
			apply(comp, res, args, m, offline=msg)
			return
	set_state(comp, 'ok', 0)
	status(comp, 'ERROR · ' + msg)


def apply(comp, res, args, m, offline=None):
	tgt = target(comp)
	if tgt is None:
		return
	paras = to_paragraphs(res.get('text', ''))
	if not paras:
		fail(comp, 'the source returned no text', args, m, nocache=True)
		return
	cred = str(res.get('credit', '')).replace('|', '/')
	lic = str(res.get('license', '')).replace('|', '/')
	credit_par = ''
	if comp.par.Showcredit.eval() and cred:
		credit_par = '— ' + cred + (' (%s)' % lic if lic else '')
	lim = HARD_MAX
	if comp.par.Trim.eval():
		mx = getattr(tgt.par, 'Maxchars', None)
		if mx is not None:
			lim = min(HARD_MAX, max(100, int(mx.eval())))
	total = len('|'.join(paras))
	kept, cut = fit(paras, lim - (len(credit_par) + 1 if credit_par else 0))
	body = '|'.join(kept)                       # lo que se analiza para los Terms: sin la linea de credito
	if credit_par:
		kept.append(credit_par)
	text = '|'.join(kept)
	tgt.par.Text = text
	tmsg = update_terms(comp, tgt, body, on_fetch=True)
	if getattr(m, 'THREADED', False) and offline is None and comp.par.Offlinecache.eval():
		save_cache(comp, res, args)
	p = comp.par
	p.Title = str(res.get('title', ''))
	p.Credit = cred
	p.Srclicense = lic
	p.Srcurl = str(res.get('url', ''))
	p.Chars = len(text)
	set_state(comp, 'chars', len(text))
	set_state(comp, 'ok', 1)
	msg = 'OK · %d chars' % len(text)
	if cut:
		msg += ' (cut from %d)' % total
	if offline is not None:
		msg = 'OFFLINE, cached copy · %d chars (%s)' % (len(text), offline)
	msg += tmsg
	if getattr(getattr(tgt.par, 'Textdat', None), 'eval', lambda: None)() is not None:
		msg += ' · WARNING: %s has a Text DAT, which overrides Text' % tgt.name
	status(comp, msg)


# ---------------------------------------------------------------------------
# Terms de readGEN (modulo `terms`: analizador comun de la libreria)
# ---------------------------------------------------------------------------
TERMS_PARS = ('Termsmode', 'Termscount', 'Termsminlen', 'Termsstop', 'Termsorder', 'Termsseed', 'Manualterms')


def update_terms(comp, tgt, text=None, on_fetch=False):
	"""Calcula los destacados del texto y los escribe en Target.par.Terms. Manual = no toca nada. -> trozo para el Status"""
	pm = getattr(comp.par, 'Termsmode', None)
	d = comp.op('terms')
	if pm is None or d is None or pm.eval() == 'manual':
		return ''
	if on_fetch and not comp.par.Termsauto.eval():
		return ''
	if getattr(tgt.par, 'Terms', None) is None:
		return ' \u00b7 %s has no Terms parameter' % tgt.name
	if text is None:
		text = str(tgt.par.Text.eval())
	paras = [x for x in re.split(r'[|\n]+', text) if x.strip() and not x.lstrip().startswith('\u2014')]
	p = comp.par
	terms, info = d.module.analyze('\n'.join(paras), pm.eval(), int(p.Termscount.eval()), int(p.Termsminlen.eval()),
								   p.Termsstop.eval(), p.Termsorder.eval(), int(p.Termsseed.eval()), p.Manualterms.eval())
	out = ' | '.join(terms)
	if str(tgt.par.Terms.eval()) != out:
		tgt.par.Terms = out
	p.Termsout = out
	set_state(comp, 'terms', len(terms))
	return ' \u00b7 %d terms (%s)' % (len(terms), info['lang'])


def analyze_now(comp, reroll=False):
	"""Pulso Analyze / Reroll y cambios de los pars de Terms: sobre el Text que tiene ahora el Target (venga de donde venga)."""
	if getattr(comp.par, 'Termsmode', None) is None:
		return
	if reroll:
		comp.par.Termsseed = int(comp.par.Termsseed.eval()) + 1
	tgt = target(comp)
	if tgt is None:
		return
	if comp.par.Termsmode.eval() == 'manual':
		status(comp, 'Terms Mode is Manual: pick a mode to calculate the highlights')
		return
	msg = update_terms(comp, tgt)
	status(comp, 'Terms' + (msg[2:] if msg else ': nothing to analyze'))


# ---------------------------------------------------------------------------
# navegar por la lista de elementos
# ---------------------------------------------------------------------------
def step(comp, d):
	its = items(comp)
	if not its:
		status(comp, 'Nothing to fetch (empty list)')
		return
	request(comp, (cur(comp) + d) % len(its))


def pick_random(comp):
	its = items(comp)
	if not its:
		status(comp, 'Nothing to fetch (empty list)')
		return
	c = cur(comp) % len(its)
	request(comp, random.choice([k for k in range(len(its)) if k != c]) if len(its) > 1 else 0)


# ---------------------------------------------------------------------------
# Auto: cada N beats del reloj de readGEN (el mismo que usa textbankCTRL)
# ---------------------------------------------------------------------------
def auto_set(comp):
	"""Enciende o apaga el vigilante segun el par Auto; al encender, espera al siguiente turno (no dispara al momento)."""
	e = comp.op('exec_auto')
	p = getattr(comp.par, 'Auto', None)
	if e is None or p is None:
		return
	comp.store('sc_turn', None)
	comp.store('sc_rturn', None)
	r = getattr(comp.par, 'Rerollbeat', None)
	e.par.framestart = bool(p.eval()) or bool(r is not None and r.eval())


def new_turn(comp, key, every):
	"""True en el frame en que el reloj de readGEN entra en un turno nuevo de `every` beats (nunca en el primero)."""
	tgt = comp.par.Target.eval()
	beats = tgt.fetch('lg_beats', None, search=False) if tgt is not None else None
	if beats is None:
		return False
	turn = int(float(beats) // max(1, int(every)))
	last = comp.fetch(key, None, search=False)
	comp.store(key, turn)
	return last is not None and turn != last


def reroll_tick(comp):
	"""Cada frame con Reroll on Beat: un turno nuevo = Seed + 1 (el Parameter Execute recalcula los destacados). Solo cuando
	la semilla cambia algo (Random, Least Used u Order Shuffle) y sin una descarga en marcha."""
	p = getattr(comp.par, 'Rerollbeat', None)
	if p is None or not p.eval() or not new_turn(comp, 'sc_rturn', comp.par.Rerollevery.eval()):
		return
	mode = comp.par.Termsmode.eval()
	if mode == 'manual' or not (mode in ('random', 'least') or comp.par.Termsorder.eval() == 'shuffle'):
		return
	job = JOBS.get(comp.path)
	if job is not None and job['state'] == 'running':
		return
	comp.par.Termsseed = int(comp.par.Termsseed.eval()) + 1


def auto_tick(comp):
	"""Cada frame con Auto On: un turno nuevo = un cambio. Con una lista de elementos, el siguiente (o uno al azar); con un solo
	elemento (Random, efemerides del dia), otra descarga."""
	p = getattr(comp.par, 'Auto', None)
	if p is None or not p.eval() or not new_turn(comp, 'sc_turn', comp.par.Autoevery.eval()):
		return
	job = JOBS.get(comp.path)
	if job is not None and job['state'] == 'running':
		return                                        # el turno se pierde: una descarga lenta no apila otra
	if comp.par.Autoorder.eval() == 'random':
		pick_random(comp)
	else:
		step(comp, 1)
