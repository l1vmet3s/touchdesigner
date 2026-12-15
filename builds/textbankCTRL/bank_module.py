# bank (1.1): banco de textos para liquidtypeGEN / readGEN. Cada bloque de la secuencia Texts (página Texts) es un texto:
#   Name   = nombre que sale en el menú Preset
#   Weight = prioridad en Random (0 = nunca sale en Random, 1 = normal, 3 = el triple de probable)
#   Text   = frases separadas por | (máx. 8, igual que el par Text de liquidtypeGEN)
#   Terms  = (1.1) destacados de ese texto para readGEN, separados por | ; vacio = se calculan con Highlight (Terms Mode) o no se tocan
#   Load   = carga ese bloque
# Cargar = escribir el texto en Target.par.Text. Estado en comp.storage:
#   tb_index (texto cargado) · tb_turn (último turno de Auto) · tb_quiet (evita recargar al mover el menú)
# El índice de un texto es el de su bloque: Next/Prev/Preset recorren los bloques en orden y
# los bloques con Text vacío se saltan. const_state lleva index/count hacia out1.
import random

MAX_PHR = 8


def entries(comp):
	"""Un (name, weight, text, terms) por bloque de Texts; text vacío = bloque que no se carga."""
	out = []
	for k, b in enumerate(comp.seq.Texts.blocks):
		name = b.par.Name.eval().strip()
		text = b.par.Text.eval().strip()
		terms = b.par.Terms.eval().strip() if hasattr(b.par, 'Terms') else ''
		out.append((name or 'text %d' % (k + 1), max(b.par.Weight.eval(), 0.0), text, terms))
	return out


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


def refresh_menu(comp):
	"""Rellena el menú Preset con los nombres de los bloques (desde parexec_bank y exec_auto)."""
	items = entries(comp)
	set_state(comp, 'count', len(items))
	p = comp.par.Preset
	names = ['%d' % k for k in range(len(items))] or ['none']
	labels = [it[0] for it in items] or ['(sin textos)']
	if list(p.menuNames) == names and list(p.menuLabels) == labels:
		return
	keep = p.menuIndex or 0
	comp.store('tb_quiet', True)
	p.menuNames, p.menuLabels = names, labels
	p.menuIndex = min(keep, len(names) - 1)
	if 'tb_quiet' in comp.storage:
		comp.unstore('tb_quiet')


def current(comp):
	return int(comp.fetch('tb_index', comp.par.Preset.menuIndex or 0, search=False))


# ---------------------------------------------------------------------------
# Destinos (página Outputs): cada bloque de la secuencia Outs escribe algo del texto cargado en un campo de un módulo.
#   Dest = módulo (vacío = el Target de la página Bank) · Field = su par de texto · Send = qué parte del bloque
#   (whole / terms / phrase N / random / name) · Join = cómo se unen las frases · On
# ---------------------------------------------------------------------------
SENDS = ('whole', 'terms', 'phrase', 'random', 'name')
JOINS = {'bar': '|', 'sbar': ' | ', 'line': chr(10), 'space': ' '}


def _split(s):
	return [t.strip() for t in str(s).split('|') if t.strip()]


def _outs(comp):
	try:
		return comp.seq.Outs
	except Exception:
		return None


def dests(comp):
	"""Destinos activos: [{k, tgt, field, par, send, join, phrase}]; los que no se pueden escribir quedan en warn."""
	out, warn = [], []
	main = comp.par.Target.eval()
	sq = _outs(comp)
	for k, b in enumerate(sq.blocks if sq is not None else []):
		if not b.par.On.eval():
			continue
		tgt = b.par.Dest.eval() or main
		fname = b.par.Field.eval().strip()
		if tgt is None:
			warn.append('out %d: no target' % (k + 1))
			continue
		par = getattr(tgt.par, fname, None) if fname else None
		if par is None or par.readOnly:
			warn.append('out %d: %s has no field %r' % (k + 1, tgt.name, fname))
			continue
		out.append({'k': k, 'tgt': tgt, 'field': fname, 'par': par, 'send': b.par.Send.eval(), 'join': b.par.Join.eval(),
					'phrase': max(int(b.par.Phrase.eval()), 1)})
	seen = {}
	for d in out:
		key = (d['tgt'].path, d['field'])
		if key in seen:
			warn.append('out %d writes the same field as out %d (the last one wins)' % (d['k'] + 1, seen[key] + 1))
		seen[key] = d['k']
	return out, warn


def field_menu(comp):
	"""Menú del Field (compartido por todos los bloques): los pares de texto propios de los módulos de los destinos."""
	class M:
		pass
	m = M()
	names = []
	try:
		tg = [comp.par.Target.eval()] + [bl.par.Dest.eval() for bl in _outs(comp).blocks]
		for t in tg:
			if t is not None:
				for q in t.customPars:
					if q.style in ('Str', 'StrMenu') and not q.readOnly and q.page.name not in ('About', 'Audio', 'Modulate') and q.name not in names:
						names.append(q.name)
	except Exception:
		pass
	m.menuNames = m.menuLabels = names or ['Text']
	return m


def refresh_outs(comp):
	"""El menú de Field vivo (el par es el mismo para todos los bloques de la secuencia)."""
	sq = _outs(comp)
	if sq is None:
		return
	want = "me.op('bank').module.field_menu(me)"
	if sq.blocks and sq.blocks[0].par.Field.menuSource != want:
		sq.blocks[0].par.Field.menuSource = want


def _value(comp, d, items, i):
	name, _, text, terms = items[i]
	phr = _split(text)
	sep = JOINS.get(d['join'], '|')
	if d['send'] == 'whole':
		return text if d['join'] == 'bar' else sep.join(phr)
	if d['send'] == 'phrase':
		return phr[(d['phrase'] - 1) % len(phr)] if phr else ''
	if d['send'] == 'random':
		return random.choice(phr) if phr else ''
	if d['send'] == 'name':
		return name
	return None


def load(comp, i):
	"""Carga el texto i en todos los destinos y deja el menú Preset apuntando a él."""
	items = entries(comp)
	if not items:
		print('textbankCTRL: sin textos')
		return
	i %= len(items)
	name, _, text, terms = items[i]
	if not text:
		print('textbankCTRL: %r está vacío' % name)
		return
	if len(_split(text)) > MAX_PHR:
		print('textbankCTRL: %r tiene más de %d frases; liquidtypeGEN usa las %d primeras' % (name, MAX_PHR, MAX_PHR))
	ds, warn = dests(comp)
	for d in ds:
		if d['send'] == 'terms':
			continue
		v = _value(comp, d, items, i)
		if v is None:
			continue
		if d['field'] == 'Text' and getattr(d['tgt'].par, 'Textdat', None) is not None and d['tgt'].par.Textdat.eval() is not None:
			warn.append('%s has a Text DAT set, which wins over Text' % d['tgt'].name)
		if str(d['par'].eval()) != v:
			d['par'] = getattr(d['tgt'].par, d['field'])
			d['par'].val = v
	comp.store('tb_index', i)
	comp.par.Current = name
	set_state(comp, 'index', i)
	if comp.par.Preset.menuIndex != i:
		comp.store('tb_quiet', True)
		comp.par.Preset.menuIndex = i
	apply_terms(comp, i)
	comp.par.Outinfo = ('%d outputs' % len(ds) if ds else 'no outputs') + ((' · ' + ' · '.join(warn)) if warn else '')
	if warn:
		print('textbankCTRL:', ' | '.join(warn))


def reapply(comp):
	"""Un destino cambió: vuelve a escribir el texto cargado en todos."""
	if 'tb_index' in comp.storage:
		load(comp, int(comp.storage['tb_index']))
	else:
		refresh_outs(comp)


def step(comp, d):
	"""Siguiente (d=1) o anterior (d=-1) bloque con texto, dando la vuelta."""
	items = entries(comp)
	n = len(items)
	for k in range(1, n + 1):
		i = (current(comp) + d * k) % n
		if items[i][2]:
			load(comp, i)
			return


def pick_random(comp):
	"""Aleatorio ponderado por weight, sin repetir el actual si hay alternativa."""
	items = entries(comp)
	if not items:
		return
	cur = current(comp)
	w = [it[1] if it[2] and k != cur else 0.0 for k, it in enumerate(items)]
	if sum(w) <= 0:
		w = [it[1] if it[2] else 0.0 for it in items]
	if sum(w) <= 0:
		return
	load(comp, random.choices(range(len(items)), weights=w)[0])


def change(comp):
	if comp.par.Automode.eval() == 'random':
		pick_random(comp)
	else:
		step(comp, 1)


# ---------------------------------------------------------------------------
# Reloj y golpes
# ---------------------------------------------------------------------------
def beats_now(comp):
	"""Beats del reloj del Target (o del primer destino que lo tenga)."""
	cands = [comp.par.Target.eval()] + [d['tgt'] for d in dests(comp)[0]]
	for t in cands:
		if t is not None:
			b = t.fetch('lg_beats', None, search=False)
			if b is not None:
				return b
	return None


def _hits_live(comp):
	am = comp.op('audiomod')
	return am is not None and am.module.hits_live(comp)


def _src_beats(comp, par):
	return par is None or par.eval() in ('beat', 'both') or not _hits_live(comp)


def auto_step(comp):
	"""Desde exec_auto cada frame: cambia de texto cada Everybeats beats."""
	p = comp.par
	if not p.Auto.eval() or not _src_beats(comp, getattr(p, 'Autosource', None)):
		return
	beats = beats_now(comp)
	if beats is None:
		return
	turn = int(beats // max(int(p.Everybeats.eval()), 1))
	last = comp.fetch('tb_turn', None, search=False)
	if last == turn:
		return
	comp.store('tb_turn', turn)
	if last is None:                       # recién activado: espera al siguiente turno
		return
	change(comp)


def on_hit(comp):
	"""Golpe de audio (lo llama util.on_hit_extra tras contarlo audiomod): cambia de texto cada Autohits golpes y salta de destacado cada Jumphits."""
	p = comp.par
	if not getattr(p, 'Audio', None) or not p.Audio.eval() or not _hits_live(comp):
		return
	n = comp.op('audiomod').module.state(comp).get('hits', 0)
	if p.Auto.eval() and p.Autosource.eval() in ('hit', 'both') and n % max(int(p.Autohits.eval()), 1) == 0:
		change(comp)
	if p.Jumpauto.eval() and p.Jumpsource.eval() in ('hit', 'both') and n % max(int(p.Jumphits.eval()), 1) == 0:
		jump(comp, 1)


# ---------------------------------------------------------------------------
# Terms: destacados por bloque y saltos entre ellos (destinos con Send = terms)
# ---------------------------------------------------------------------------
TERMS_PARS = ('Termsmode', 'Termscount', 'Termsminlen', 'Termsstop', 'Termsorder', 'Termsseed')


def term_dests(comp):
	return [d for d in dests(comp)[0] if d['send'] == 'terms']


def apply_terms(comp, i):
	"""Calcula (o toma del bloque) los destacados del texto i y los escribe en los destinos Highlights. Sin Terms en el bloque y con
	Terms Mode = Manual no toca nada, como la 1.0."""
	td = term_dests(comp)
	if not td:
		comp.par.Jumpinfo = '(no Highlights output)'
		return
	items = entries(comp)
	if not items:
		return
	name, _, text, terms = items[i % len(items)]
	mine = _split(terms)
	mode = comp.par.Termsmode.eval()
	if mine:
		lst = mine
	elif mode != 'manual' and text:
		p = comp.par
		lst, _info = comp.op('terms').module.analyze(text.replace('|', chr(10)), mode, int(p.Termscount.eval()), int(p.Termsminlen.eval()),
													 p.Termsstop.eval(), p.Termsorder.eval(), int(p.Termsseed.eval()), '')
	else:
		comp.store('tb_terms', _split(td[0]['par'].eval()))     # a mano: los saltos usan los que ya tiene el destino
		comp.store('tb_ti', 0)
		info(comp)
		return
	comp.store('tb_terms', lst)
	comp.store('tb_ti', 0)
	write_terms(comp)


def write_terms(comp):
	"""Escribe en cada destino Highlights la lista del bloque (Jump = Camera) o la ventana de Window destacados desde el actual (Jump = Highlight)."""
	td = term_dests(comp)
	if not td:
		return
	lst = list(comp.fetch('tb_terms', [], search=False))
	if comp.par.Jumpmode.eval() == 'highlight' and lst:
		k = max(1, int(comp.par.Window.eval()))
		i = int(comp.fetch('tb_ti', 0, search=False)) % len(lst)
		lst = [lst[(i + j) % len(lst)] for j in range(min(k, len(lst)))]
	for d in td:
		out = JOINS.get(d['join'], ' | ').join(lst)
		if str(d['par'].eval()) != out:
			d['par'].val = out
	comp.par.Termsout = (JOINS.get(td[0]['join'], ' | ')).join(lst)
	info(comp)


def info(comp):
	lst = comp.fetch('tb_terms', [], search=False)
	i = int(comp.fetch('tb_ti', 0, search=False))
	set_state(comp, 'terms', len(lst))
	set_state(comp, 'term', i % len(lst) if lst else 0)
	comp.par.Jumpinfo = ('%d / %d  %s' % (i % len(lst) + 1, len(lst), lst[i % len(lst)])) if lst else '(no terms)'


def jump(comp, d):
	"""Termnext / Termprev: Camera = pulso Camnext / Camprev de cada módulo con destino Highlights (readGEN en Cammode Tour); Highlight = reescribe
	los Terms con la ventana desplazada d destacados."""
	td = term_dests(comp)
	if not td:
		comp.par.Jumpinfo = '(no Highlights output)'
		return
	if comp.par.Jumpmode.eval() == 'camera':
		seen, msg = set(), 'camera ' + ('next' if d > 0 else 'previous')
		for x in td:
			tgt = x['tgt']
			if tgt.path in seen:
				continue
			seen.add(tgt.path)
			q = getattr(tgt.par, 'Camnext' if d > 0 else 'Camprev', None)
			if q is None:
				msg = '%s has no camera pulses' % tgt.name
				continue
			if getattr(tgt.par, 'Cammode', None) is not None and tgt.par.Cammode.eval() != 'tour':
				msg = 'set %s Cammode to Tour (camera does not move in Manual)' % tgt.name
			q.pulse()
		comp.par.Jumpinfo = msg
		return
	lst = comp.fetch('tb_terms', [], search=False)
	if not lst:
		comp.store('tb_terms', _split(td[0]['par'].eval()))
		lst = comp.fetch('tb_terms', [], search=False)
	if not lst:
		comp.par.Jumpinfo = '(no terms)'
		return
	comp.store('tb_ti', (int(comp.fetch('tb_ti', 0, search=False)) + d) % len(lst))
	write_terms(comp)


def reroll(comp):
	comp.par.Termsseed = int(comp.par.Termsseed.eval()) + 1
	apply_terms(comp, current(comp))


def auto_jump(comp):
	"""Desde exec_auto: salta de destacado cada Jumpevery beats (turno propio, no el del cambio de texto)."""
	p = comp.par
	if not p.Jumpauto.eval() or not _src_beats(comp, getattr(p, 'Jumpsource', None)):
		return
	beats = beats_now(comp)
	if beats is None:
		return
	turn = int(beats // max(int(p.Jumpevery.eval()), 1))
	last = comp.fetch('tb_jturn', None, search=False)
	if last == turn:
		return
	comp.store('tb_jturn', turn)
	if last is None:
		return
	jump(comp, 1)
