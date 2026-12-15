# prov_wikipedia: Viquipedia / Wikipedia (ca / es / en) por la API publica (action=query). Texto CC BY-SA 4.0: se muestra el credito.
# Modos: article (titulo, o varios separados por |), random (articulo al azar con un minimo de caracteres en su introduccion) y
# events / births / deaths (efemerides del dia: Query vacio = hoy, o MM-DD / DD-MM; una muestra al azar de lineas ordenadas por año).
# Efemerides: es y en por la API REST (feed/onthisday); ca no la tiene (404) y se lee el articulo del dia ("15 de desembre").
# Length: summary = la introduccion (antes del primer apartado) · full = el articulo entero sin titulos de apartado.
# Corre en un hilo: Python puro, sin tocar TouchDesigner; la red va por ctx['http'] (core.http_get).
import json, re, time, random
from urllib.parse import urlencode

LABEL = 'Wikipedia / Viquipèdia'
ORDER = 10
THREADED = True
QUERY_PAR = 'Query'
QUERY_PARS = {'events': 'Date', 'births': 'Date', 'deaths': 'Date'}     # efemerides: campo Date (vacio = hoy)
MODES = [('article', 'Article'), ('random', 'Random article'), ('events', 'On this day: events'), ('births', 'On this day: births'), ('deaths', 'On this day: deaths')]
LICENSE = 'CC BY-SA 4.0'
LANGS = ('ca', 'es', 'en')
NAMES = {'ca': 'Viquipèdia', 'es': 'Wikipedia', 'en': 'Wikipedia'}
PROPS = {'prop': 'extracts|info|pageprops', 'inprop': 'url', 'ppprop': 'disambiguation', 'exsectionformat': 'wiki'}
HEADING = re.compile(r'^=+\s*.*?\s*=+\s*$', re.M)


DAY_MODES = ('events', 'births', 'deaths')
MONTHS = {'ca': ['gener', 'febrer', 'març', 'abril', 'maig', 'juny', 'juliol', 'agost', 'setembre', 'octubre', 'novembre', 'desembre'],
		  'es': ['enero', 'febrero', 'marzo', 'abril', 'mayo', 'junio', 'julio', 'agosto', 'septiembre', 'octubre', 'noviembre', 'diciembre'],
		  'en': ['January', 'February', 'March', 'April', 'May', 'June', 'July', 'August', 'September', 'October', 'November', 'December']}
SECTION = {'events': ('esdeveniments', 'acontecimientos', 'events'), 'births': ('naixements', 'nacimientos', 'births'),
		   'deaths': ('necrologiques', 'fallecimientos', 'deaths')}
CHARS = 2400      # lo que se toma de la lista del dia (lineas al azar, luego ordenadas por año)


def items(mode, query, ctx):
	if mode == 'article':
		return [t.strip() for t in str(query).split('|') if t.strip()]
	if mode in DAY_MODES:
		return [t.strip() for t in str(query).split('|') if t.strip()] or ['']
	return ['']


def _day(q):
	"""'' -> hoy; 'MM-DD' o 'DD/MM' -> (mes, dia)."""
	q = str(q).strip()
	if not q:
		t = time.localtime()
		return t.tm_mon, t.tm_mday
	m = re.match(r'^(\d{1,2})[-/. ](\d{1,2})$', q)
	if not m:
		raise RuntimeError('Date must look like MM-DD (e.g. 12-15), or be empty for today')
	a, b = int(m.group(1)), int(m.group(2))
	if a > 12 and b <= 12:
		a, b = b, a
	if not (1 <= a <= 12 and 1 <= b <= 31):
		raise RuntimeError('not a valid day: %s' % q)
	return a, b


def _sample(lines, limit):
	"""Lineas (año, texto) al azar hasta ~limit caracteres, en orden cronologico."""
	pool = list(lines)
	random.shuffle(pool)
	out, n = [], 0
	for y, t in pool:
		if n + len(t) + 8 > limit and out:
			continue
		out.append((y, t))
		n += len(t) + 8
	out.sort(key=lambda x: x[0])
	return ['%s \u2014 %s' % (y, t) for y, t in out]


def _clean(t):
	return re.sub(r'\s+', ' ', re.sub(r'\[\d+\]', '', str(t))).strip()


def _nomark(s):
	import unicodedata
	return ''.join(c for c in unicodedata.normalize('NFKD', s) if not unicodedata.combining(c)).casefold()


def _rest_day(http, lang, kind, mm, dd):
	d = json.loads(http('https://%s.wikipedia.org/api/rest_v1/feed/onthisday/%s/%02d/%02d' % (lang, kind, mm, dd), 15))
	rows = []
	for e in d.get(kind, []):
		t = _clean(e.get('text', ''))
		y = e.get('year')
		if t and isinstance(y, int):
			rows.append((y, t))
	return rows


def _page_day(http, lang, kind, mm, dd):
	"""Catalan (sin API de efemerides): la seccion del articulo del dia. Lineas 'AAAA - texto' o 'AAAA, texto'."""
	title = '%d de %s' % (dd, MONTHS['ca'][mm - 1]) if MONTHS['ca'][mm - 1][0] not in 'aeiou' else "%d d'%s" % (dd, MONTHS['ca'][mm - 1])
	pages = _query(http, lang, {'titles': title, 'redirects': 1})
	if not pages or pages[0].get('missing'):
		raise RuntimeError('day page not found: %s' % title)
	text = pages[0].get('extract', '') or ''
	want = SECTION[kind]
	body, on = [], False
	for ln in text.split('\n'):
		h = re.match(r'^=+\s*(.*?)\s*=+\s*$', ln)
		if h:
			on = _nomark(h.group(1)) in want
			continue
		if on:
			body.append(ln)
	rows = []
	for ln in body:
		m = re.match(r'^\s*(\d{1,4})\s*(?:[-\u2013\u2014,:])\s*(.+)$', ln)
		if m and m.group(2).strip():
			rows.append((int(m.group(1)), _clean(m.group(2))))
	return rows, title


def _day_result(http, lang, kind, query):
	mm, dd = _day(query)
	if lang == 'ca':
		rows, title = _page_day(http, lang, kind, mm, dd)
	else:
		rows = _rest_day(http, lang, kind, mm, dd)
		title = '%d %s' % (dd, MONTHS[lang][mm - 1]) if lang == 'es' else '%s %d' % (MONTHS[lang][mm - 1], dd)
		if lang == 'es':
			title = '%d de %s' % (dd, MONTHS['es'][mm - 1])
	if not rows:
		raise RuntimeError('no %s found for %s' % (kind, title))
	lines = _sample(rows, CHARS)
	return {'title': title, 'text': '\n'.join(lines), 'lang': lang, 'credit': '%s: %s' % (NAMES.get(lang, 'Wikipedia'), title),
			'license': LICENSE, 'url': 'https://%s.wikipedia.org/wiki/%s' % (lang, title.replace(' ', '_'))}


def _query(http, lang, extra):
	q = {'action': 'query', 'explaintext': 1, 'format': 'json', 'formatversion': 2}
	q.update(PROPS)
	q.update(extra)
	d = json.loads(http('https://%s.wikipedia.org/w/api.php?%s' % (lang, urlencode(q))))
	return d.get('query', {}).get('pages', [])


def _page(pg, lang):
	"""Pagina de la API -> resultado; RuntimeError si no existe, es de desambiguacion o no tiene texto."""
	title = pg.get('title', '')
	if pg.get('missing') or pg.get('invalid'):
		raise RuntimeError('article not found: %s' % title)
	if 'disambiguation' in (pg.get('pageprops') or {}):
		raise RuntimeError('%s is a disambiguation page' % title)
	text = HEADING.sub('', pg.get('extract', '') or '')
	if not text.strip():
		raise RuntimeError('%s has no text' % title)
	return {'title': title, 'text': text, 'lang': lang, 'credit': '%s: %s' % (NAMES.get(lang, 'Wikipedia'), title),
			'license': LICENSE, 'url': pg.get('fullurl', '')}


def _article(http, lang, title, length):
	extra = {'titles': title, 'redirects': 1}
	if length == 'summary':
		extra['exintro'] = 1
	pages = _query(http, lang, extra)
	if not pages:
		raise RuntimeError('article not found: %s' % title)
	return _page(pages[0], lang)


def get(mode, item, lang, length, ctx):
	lang = lang if lang in LANGS else 'en'
	http = ctx['http']
	if mode in DAY_MODES:
		return _day_result(http, lang, mode, item)
	if mode != 'random':
		return _article(http, lang, item, length)
	minc = max(0, int(ctx.get('minchars', 0)))
	for k in range(3):
		if k:
			time.sleep(0.4)          # sin rafagas: Wikipedia limita a los clientes rapidos (429)
		# 20 candidatos con su introduccion en UNA peticion; el minimo se mide sobre la introduccion
		ok = []
		for pg in _query(http, lang, {'generator': 'random', 'grnnamespace': 0, 'grnlimit': 20, 'exlimit': 20, 'exintro': 1}):
			try:
				r = _page(pg, lang)
			except RuntimeError:
				continue
			if len(r['text']) >= max(minc, 1):
				ok.append(r)
		if ok:
			r = random.choice(ok)
			return r if length == 'summary' else _article(http, lang, r['title'], 'full')
	raise RuntimeError('no random article with at least %d characters (lower Random Min Chars)' % minc)
