# termsmod: analizador de destacados (Terms de readGEN) a partir de un texto. Python puro, sin TouchDesigner: se inserta como Text DAT
# `terms` en sourceCTRL (y, en la 1.1, en textbankCTRL) y se prueba fuera de TD.
#
#   analyze(text, mode, count, minlen, stop, order, seed, manual) -> (lista de terminos, info)
#
#   mode   most (las mas usadas) · least (las menos usadas: primero las que salen una vez; entre ellas, al azar segun seed) ·
#          longest · names (palabras con mayuscula a mitad de frase) · random
#   stop   auto (idioma por las palabras vacias que mas aparecen) · ca · es · en · none
#   order  text (como salen en el texto: la camara lee de izquierda a derecha) · score (por puntuacion) · shuffle
#   manual terminos propios separados por | que van delante, sin repetirse
#
# Normaliza como readGEN (sin tildes ni mayusculas, l.l = l·l): lo que se escribe en Terms se encuentra tal cual en el texto.
# Un apostrofo separa palabras (l'ordre -> ordre). Sin lematizar: festa y festes cuentan por separado.
import re, random, unicodedata
from collections import Counter

TOKEN = re.compile(r'[^\W\d_]+(?:·[^\W\d_]+)*')
MODES = ('most', 'least', 'longest', 'names', 'random')

_STOP_SRC = {
	'ca': 'el la els les un una uns unes i o u de del dels al als amb per pel pels que qui com quan on no ni si ja mes molt molta molts '
		  'moltes tot tots tota totes aixo allo aquest aquesta aquests aquestes aquell aquella aquells aquelles es se em et ens us li hi ho en '
		  'mai pero doncs perque fins sobre sota entre cap seu seva seus seves meu meva meus meves teu teva nostre nostra vostre vostra '
		  'son era eren ser estat esta estan va van vaig fer fa fan pot poden pots hi ha han he has hem heu hauria haver havia anar '
		  'tambe sempre mai aqui alli ara abans despres cada altre altra altres mateix mateixa algun alguna alguns algunes ningu res '
		  'des durant vers cap sense segons tan tant tanta tants tantes massa gaire poc poca pocs poques',
	'es': 'el la los las un una unos unas y o u de del al a en con por para que quien como cuando donde no ni si ya mas muy mucho mucha '
		  'muchos muchas todo todos toda todas esto eso aquello este esta estos estas ese esa esos esas aquel aquella aquellos aquellas se me '
		  'te nos os le les lo mi tu su sus mis tus nuestro nuestra vuestro vuestra es son era eran ser estado esta estan fue fueron hay ha '
		  'han he has hemos pero porque pues hasta sobre bajo entre sin tambien siempre nunca aqui alli ahora antes despues cada otro otra '
		  'otros otras mismo misma algun alguna algunos algunas nadie nada desde durante hacia segun tan tanto tanta tantos tantas poco poca '
		  'pocos pocas hacer hace puede pueden haber habia ir',
	'en': 'the a an and or of to in on at by for with from as is are was were be been being it its this that these those he she they we '
		  'you i his her their our your my me him them us not no but if then so than too very can will would should could may might must '
		  'have has had do does did there here which who whom whose what when where why how all any each every more most other some such '
		  'only own same into over under about after before between through during without within also just now ever never again once '
		  'out up down off both few many much one two',
}


def norm(w):
	"""Sin tildes ni mayusculas, ŀ -> l·, ligaduras abiertas (como la busqueda de readGEN)."""
	w = unicodedata.normalize('NFKD', w.replace('ŀ', 'l·').replace('Ŀ', 'L·'))
	w = ''.join(c for c in w if not unicodedata.combining(c)).casefold()
	return w.replace('ß', 'ss').replace('æ', 'ae').replace('œ', 'oe').replace('ø', 'o').replace('ł', 'l')


STOP = {k: frozenset(norm(x) for x in v.split()) for k, v in _STOP_SRC.items()}


def detect_lang(norms):
	"""ca / es / en por cuantas palabras vacias de cada lista aparecen; 'none' si ninguna llega al 4 % de las palabras."""
	if not norms:
		return 'none'
	best, hits = 'none', 0
	for lang, sw in STOP.items():
		h = sum(1 for n in norms if n in sw)
		if h > hits:
			best, hits = lang, h
	return best if hits >= max(2, 0.04 * len(norms)) else 'none'


def _scan(text):
	"""Texto -> lista de (superficie, normalizada, empieza frase)."""
	out = []
	for para in re.split(r'[|\n]+', str(text)):
		para = re.sub(r'(?<=[lL])\.(?=[lL])', '·', para)      # il.lusio = il·lusio (como la busqueda de readGEN; misma longitud)
		last_end, sent = None, True
		for m in TOKEN.finditer(para):
			if last_end is not None and re.search(r'[.!?…:]', para[last_end:m.start()]):
				sent = True
			out.append((m.group(), norm(m.group()), sent))
			sent = False
			last_end = m.end()
	return out


def analyze(text, mode='most', count=6, minlen=4, stop='auto', order='text', seed=0, manual=''):
	toks = _scan(text)
	lang = detect_lang([t[1] for t in toks]) if stop == 'auto' else (stop if stop in STOP else 'none')
	sw = STOP.get(lang, frozenset())
	stats = {}
	for i, (surf, n, sent) in enumerate(toks):
		if len(n.replace('·', '')) < minlen or n in sw:
			continue
		s = stats.get(n)
		if s is None:
			s = stats[n] = {'n': 0, 'first': i, 'cap': 0, 'mid': 0, 'forms': Counter()}
		s['n'] += 1
		s['forms'][surf.casefold()] += 1
		if not sent:                       # a mitad de frase: ahi la mayuscula dice algo
			s['mid'] += 1
			if surf[:1].isupper():
				s['cap'] += 1
	keys = list(stats)
	L = lambda k: len(k.replace('·', ''))
	if mode == 'most':
		keys.sort(key=lambda k: (-stats[k]['n'], -L(k), stats[k]['first']))
	elif mode == 'least':                   # las mas raras; entre las que empatan (casi todas salen una vez), al azar segun Seed
		rnd = random.Random(int(seed))
		tie = {k: rnd.random() for k in keys}
		keys.sort(key=lambda k: (stats[k]['n'], tie[k]))
	elif mode == 'longest':
		keys.sort(key=lambda k: (-L(k), stats[k]['first']))
	elif mode == 'names':
		keys = [k for k in keys if stats[k]['cap'] > 0 and stats[k]['cap'] * 2 >= stats[k]['mid']]
		keys.sort(key=lambda k: (-stats[k]['cap'], stats[k]['first']))
	elif mode == 'random':
		random.Random(int(seed)).shuffle(keys)
	picked = keys[:max(0, int(count))]
	if order == 'text':
		picked.sort(key=lambda k: stats[k]['first'])
	elif order == 'shuffle':
		random.Random(int(seed) + 7919).shuffle(picked)
	mine = [t.strip() for t in str(manual).split('|') if t.strip()]
	have = {norm(t) for t in mine}
	terms = mine + [stats[k]['forms'].most_common(1)[0][0] for k in picked if k not in have]
	return terms, {'lang': lang, 'words': len(toks), 'candidates': len(stats), 'picked': len(picked)}
