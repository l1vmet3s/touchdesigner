# prov_wikisource: Viquitexts / Wikisource (ca / es / en): literatura y textos historicos de dominio publico.
# Modos: page (titulo de una pagina de texto, o varios separados por |), search (busca en el archivo y toma una pagina al azar de los
# resultados) y random (pagina al azar con un minimo de caracteres). Se lee el texto ya montado (action=parse) sin cabeceras ni
# notas de la edicion. Los textos son de dominio publico; la transcripcion es de Wikisource (CC BY-SA 4.0): se muestra el credito.
# Corre en un hilo: Python puro, la red va por ctx['http'].
import json, re, time, random
from html.parser import HTMLParser
from urllib.parse import urlencode

LABEL = 'Viquitexts / Wikisource'
ORDER = 15
THREADED = True
QUERY_PAR = 'Query'
MODES = [('page', 'Page'), ('search', 'Search (random hit)'), ('random', 'Random page')]
LICENSE = 'Public domain · CC BY-SA 4.0'
LANGS = ('ca', 'es', 'en')
NAMES = {'ca': 'Viquitexts', 'es': 'Wikisource', 'en': 'Wikisource'}

SKIP_CLASS = ('noprint', 'ws-noexport', 'mw-editsection', 'reference', 'mw-empty-elt', 'toc', 'navbox', 'metadata', 'ambox',
			  'headertemplate', 'footertemplate', 'wsbox', 'prp-page-qualityheader', 'pagenum', 'ws-pagenum')
SKIP_ID = ('headerContainer', 'footerContainer', 'headertemplate', 'footertemplate', 'toc')
SKIP_TAG = ('style', 'script', 'table', 'sup', 'noscript')
BLOCK = ('p', 'div', 'li', 'h1', 'h2', 'h3', 'h4', 'h5', 'h6', 'dd', 'dt', 'tr', 'blockquote', 'br')


class _Text(HTMLParser):
	def __init__(self):
		super().__init__(convert_charrefs=True)
		self.out = []
		self.stack = []              # (tag, saltado)
		self.skip = 0

	def handle_starttag(self, tag, attrs):
		a = dict(attrs)
		void = tag in ('br', 'hr', 'img', 'meta', 'link', 'input')
		if tag in BLOCK:
			self.out.append('\n')
		if void:
			return
		cls = (a.get('class') or '').split()
		bad = tag in SKIP_TAG or any(c in SKIP_CLASS for c in cls) or a.get('id') in SKIP_ID or 'display:none' in (a.get('style') or '').replace(' ', '')
		self.stack.append((tag, bad))
		if bad:
			self.skip += 1

	def handle_startendtag(self, tag, attrs):
		if tag in BLOCK:
			self.out.append('\n')

	def handle_endtag(self, tag):
		if tag in BLOCK:
			self.out.append('\n')
		for k in range(len(self.stack) - 1, -1, -1):          # cierra hasta la etiqueta que coincide (HTML sin cerrar)
			if self.stack[k][0] == tag:
				for t, bad in self.stack[k:]:
					if bad:
						self.skip -= 1
				del self.stack[k:]
				break

	def handle_data(self, data):
		if not self.skip:
			self.out.append(data)


def clean(html):
	p = _Text()
	p.feed(html)
	s = ''.join(p.out).replace('\xa0', ' ').replace('\u017f', 's')      # la s larga de las ediciones antiguas no esta en la mayoria de fuentes
	lines = [re.sub(r'[ \t]+', ' ', x).strip() for x in s.split('\n')]
	out = []
	for x in lines:
		if not x:
			continue
		if re.match(r'^(Baixa com a|Descargar como|Download as|Obtingut de|Obtenido de|Retrieved from|Categor[iíy]a?s?:|Categories:)', x):
			continue
		out.append(x)
	return '\n'.join(out)


def items(mode, query, ctx):
	if mode == 'page':
		return [t.strip() for t in str(query).split('|') if t.strip()]
	if mode == 'search':
		return [str(query).strip()] if str(query).strip() else []
	return ['']


def _api(http, lang, q):
	q = dict(q, format='json', formatversion=2)
	return json.loads(http('https://%s.wikisource.org/w/api.php?%s' % (lang, urlencode(q)), 15))


def _read(http, lang, title):
	d = _api(http, lang, {'action': 'parse', 'prop': 'text', 'redirects': 1, 'disableeditsection': 1, 'page': title})
	if 'error' in d:
		raise RuntimeError('page not found: %s' % title)
	pg = d.get('parse', {})
	text = clean(pg.get('text', ''))
	t = pg.get('title', title)
	url = 'https://%s.wikisource.org/wiki/%s' % (lang, t.replace(' ', '_'))
	return {'title': t, 'text': text, 'lang': lang, 'credit': '%s: %s' % (NAMES.get(lang, 'Wikisource'), t), 'license': LICENSE, 'url': url}


def get(mode, item, lang, length, ctx):
	lang = lang if lang in LANGS else 'ca'
	http = ctx['http']
	minc = max(1, int(ctx.get('minchars', 0)))
	if mode not in ('page', 'search', 'random'):
		raise RuntimeError('unknown mode: %s' % mode)
	if mode == 'page':
		r = _read(http, lang, item)
		if not r['text'].strip():
			raise RuntimeError('%s has no text (maybe an index page: try one of its chapters)' % r['title'])
		return r
	if mode == 'search':
		d = _api(http, lang, {'action': 'query', 'list': 'search', 'srsearch': item, 'srnamespace': 0, 'srlimit': 20, 'srprop': 'size|wordcount'})
		hits = [h['title'] for h in d.get('query', {}).get('search', []) if h.get('wordcount', 0) * 5 >= minc]
		if not hits:
			raise RuntimeError('no page found for "%s" with enough text (lower Random Min Chars?)' % item)
		cand = random.sample(hits, min(4, len(hits)))
	else:
		cand = []
		d = _api(http, lang, {'action': 'query', 'list': 'random', 'rnnamespace': 0, 'rnlimit': 12})
		cand = [h['title'] for h in d.get('query', {}).get('random', [])]
	last = None
	for k, t in enumerate(cand[:6]):
		if k:
			time.sleep(0.4)
		try:
			r = _read(http, lang, t)
		except RuntimeError as e:
			last = e
			continue
		if len(r['text']) >= minc:
			return r
	raise RuntimeError('no page with at least %d characters found (lower Random Min Chars)' % minc if last is None else str(last))
