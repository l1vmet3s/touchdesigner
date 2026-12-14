# floraGEN — build6: audio y Modulate (fase 6). Ejecutar DENTRO del COMP después de build5. Idempotente.
# build6.py se monta desde build6_src.py + _shared/audiomod_module.py (bloque AUDIOMOD) con assemble.py.
#
#   Audio + Modulate (núcleo común audiomod): página Audio (in1 o audioCTRL sin cable, 4 bandas, golpes) y Modulate de
#        6 slots sobre lo que solo leen los shaders, la animación y la cámara (nunca lo que rehace la planta, #514).
#   Grow: Trigger Audio Hit (cada N golpes la planta crece, se queda y sale; sin audio, en bucle a beats).
#   Motion: Gust y Bloom Pulse a beat, con el golpe del audio o los dos (sin audio, a beat).

comp = me.parent()

def setpar(o, name, val):
	p = getattr(o.par, name, None)
	if p is None:
		print('build6: AVISO, {} no tiene par {}'.format(o.path, name))
		return None
	try:
		p.val = val
	except Exception as e:
		print('build6: AVISO, {}.{} = {!r}: {}'.format(o.path, name, val, e))
	return p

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
	for pg in comp.customPages:
		if pg.name == name:
			return pg
	return comp.appendCustomPage(name)

def pmenu(pg, name, label, names, labels, default):
	"""Crea el menú si falta o le pone las opciones nuevas conservando el valor (si sigue siendo válido)."""
	p = getattr(comp.par, name, None)
	old = None
	if p is None:
		p = pg.appendMenu(name, label=label)[0]
	else:
		old = str(p.eval())
	p.menuNames, p.menuLabels = names, labels
	p.label = label
	p.default = default
	p.val = old if old in names else default
	return p

def place_after(pg, name, after):
	names = []
	for q in pg.pars:
		n = q.tupletName
		if n not in names:
			names.append(n)
	if name not in names or after not in names:
		return
	names.remove(name)
	names.insert(names.index(after) + 1, name)
	try:
		pg.sort(*names)
	except Exception as e:
		print('build6: AVISO, orden de', pg.name, e)

P = comp.par

# ---------------------------------------------------------------------------
# 1. Parámetros: Trigger Audio Hit (Grow), Gust / Bloom Trigger (Motion)
# ---------------------------------------------------------------------------
pg = page('Grow')
pmenu(pg, 'Growtrigger', 'Trigger', ['manual', 'loop', 'hit'], ['Manual (Grow)', 'Loop (Beats)', 'Audio Hit'], 'loop')
pmenu(pg, 'Growhits', 'Every N Hits', ['1', '2', '4', '8', '16'], ['1', '2', '4', '8', '16'], '1')
place_after(pg, 'Growhits', 'Growtrigger')
P.Growhits.enableExpr = "me.par.Growtrigger.eval() == 'hit'"
for n in ('Growtime', 'Growstep', 'Growhold', 'Growout', 'Reroll'):
	P[n].enableExpr = "me.par.Growtrigger.eval() in ('loop', 'hit')"
P.Outtime.enableExpr = "me.par.Growtrigger.eval() in ('loop', 'hit') and me.par.Growout.eval() != 'cut'"

TRG = (['beat', 'hit', 'both'], ['Beat', 'Audio Hit', 'Beat + Audio Hit'])
pm = page('Motion')
pmenu(pm, 'Gusttrigger', 'Gust On', TRG[0], TRG[1], 'beat')
pmenu(pm, 'Bloomtrigger', 'Bloom On', TRG[0], TRG[1], 'beat')
place_after(pm, 'Gusttrigger', 'Gust')
place_after(pm, 'Bloomtrigger', 'Bloompulse')
P.Gusttrigger.enableExpr = "me.par.Gust.eval() > 0"
P.Bloomtrigger.enableExpr = "me.par.Bloompulse.eval() > 0"
P.Gustevery.enableExpr = "me.par.Gust.eval() > 0"
P.Bloomevery.enableExpr = "me.par.Bloompulse.eval() > 0"
P.Gustevery.label = 'Gust Every / Length (beats)'
P.Bloomevery.label = 'Bloom Every / Length (beats)'

# ---------------------------------------------------------------------------
# 2. util: golpes, crecimiento por golpe y pulsos por golpe
# ---------------------------------------------------------------------------
MARK = '# ---- fase 6: audio ----'
UTIL6 = MARK + '''
_anim2 = anim
_grow_value2 = grow_value
_clock_on2 = clock_on


def val(comp, name):
	"""Valor del par con Modulate (audiomod); sin él, el par."""
	a = comp.op('audiomod')
	if a is None:
		return comp.par[name].eval()
	return a.module.val(comp, name)


def hits_live(comp):
	a = comp.op('audiomod')
	return a is not None and a.module.hits_live(comp)


def trig(comp, name):
	"""Beat / Audio Hit / los dos; sin audio, a beat."""
	m = comp.par[name].eval()
	if m in ('hit', 'both') and not hits_live(comp):
		return 'beat'
	return m


def mod_clock(comp):
	"""¿Algún slot de Modulate con una fuente de tiempo? (#524)"""
	p = comp.par
	for i in range(1, 7):
		q = getattr(p, 'M%dsrc' % i, None)
		if q is not None and q.eval() in ('pulse', 'random', 'lfo', 'ramp'):
			return True
	return False


def grow_loop(comp):
	return comp.par.Growtrigger.eval() in ('loop', 'hit')


def clock_on(comp):
	return _clock_on2(comp) or mod_clock(comp)


def hit_beats(comp):
	"""Beat del último golpe (o muy atrás)."""
	t = comp.op('hit_state')
	try:
		return float(t[0, 0].val)
	except Exception:
		return -1e9


def grow_value(comp, beats):
	"""Audio Hit: cada N golpes empieza un ciclo (crece, se queda, sale) desde el beat del golpe; sin audio, Loop."""
	p = comp.par
	if p.Growtrigger.eval() != 'hit' or not hits_live(comp):
		return _grow_value2(comp, beats)
	t = comp.op('grow_hit')
	try:
		st, cyc = float(t[0, 0].val), int(float(t[0, 1].val))
	except Exception:
		return 0.0, 0.0, 1.0, 0
	G = float(p.Growtime.eval())
	H = float(p.Growhold.eval())
	out = p.Growout.eval()
	O = 0.0 if out == 'cut' else float(p.Outtime.eval())
	ph = beats - st
	if st < -1e8 or ph < 0.0 or ph >= G + H + O:
		return 0.0, 0.0, 1.0, cyc                          # esperando el golpe: no se ve
	g, w, fade = 1.0, 0.0, 1.0
	if ph < G:
		g = ph / G
	elif ph >= G + H:
		o = (ph - G - H) / max(O, 1e-6)
		if out == 'reverse':
			g = 1.0 - o
		elif out == 'wither':
			w = o
		elif out == 'fade':
			fade = 1.0 - o
	return min(max(g, 0.0), 1.0), min(max(w, 0.0), 1.0), min(max(fade, 0.0), 1.0), cyc


def on_hit_extra(comp):
	"""Golpe de audio (lo llama audiomod): apunta su beat (Gust / Bloom) y, con Trigger Audio Hit, empieza un ciclo
	cada Every N Hits contados con la planta quieta."""
	p = comp.par
	now = chan(comp, 'null_beats')
	comp.op('hit_state').replaceRow(0, ['%.6f' % now])
	if p.Growtrigger.eval() != 'hit':
		return
	t = comp.op('grow_hit')
	try:
		st, cyc = float(t[0, 0].val), int(float(t[0, 1].val))
	except Exception:
		st, cyc = -1e9, 0
	O = 0.0 if p.Growout.eval() == 'cut' else float(p.Outtime.eval())
	run_ = float(p.Growtime.eval()) + float(p.Growhold.eval()) + O
	if 0.0 <= now - st < run_:
		return                                              # con un ciclo en marcha, los golpes no cuentan
	s = comp.op('audiomod').module.state(comp)
	n = s.get('grow_hits', 0) + 1
	s['grow_hits'] = n
	if n < max(int(p.Growhits.eval()), 1):
		return
	s['grow_hits'] = 0
	t.replaceRow(0, ['%.6f' % now, str(cyc + 1)])


def hit_pulse(beats, last, length, power):
	"""Pulso que cae desde el último golpe en Length beats."""
	d = beats - last
	if d < 0.0 or d >= length:
		return 0.0
	return (1.0 - d / max(length, 1e-3)) ** power


def anim(comp):
	"""Lo de la fase 2 con Gust / Bloom a beat, con el golpe o los dos."""
	d = _anim2(comp)
	p = comp.par
	gm, bm = trig(comp, 'Gusttrigger'), trig(comp, 'Bloomtrigger')
	if gm == 'beat' and bm == 'beat':
		return d
	beats = chan(comp, 'null_beats')
	last = hit_beats(comp)
	ga, ba = float(p.Gust.eval()), float(p.Bloompulse.eval())
	if ga > 0 and gm != 'beat':
		h = ga * hit_pulse(beats, last, float(p.Gustevery.eval()), 2.0)
		d['gust'] = h if gm == 'hit' else max(d['gust'], h)
	if ba > 0 and bm != 'beat':
		h = ba * hit_pulse(beats, last, float(p.Bloomevery.eval()), 3.0)
		d['bloom'] = h if bm == 'hit' else max(d['bloom'], h)
	return d
'''
ut = comp.op('util')
t = ut.text
if MARK in t:
	i_ = t.index(MARK)
	j_ = t.find(chr(10) + '# ---- fase ', i_ + len(MARK))
	ut.text = t[:i_] + UTIL6.rstrip() + chr(10) * 3 + (t[j_ + 1:] if j_ >= 0 else '')
else:
	ut.text = t.rstrip() + chr(10) * 3 + UTIL6

gh = make(tableDAT, 'grow_hit', -600, 25)
if gh.numRows < 1 or gh.numCols < 2:
	gh.clear()
	gh.appendRow(['-1e9', '0'])
hs = make(tableDAT, 'hit_state', -425, 25)
if hs.numRows < 1:
	hs.appendRow(['-1e9'])

# ---------------------------------------------------------------------------
# 3. Audio + Modulate comunes (audiomod.install): solo lo que leen shaders, animación y cámara (#514)
# ---------------------------------------------------------------------------
AUDIOMOD = '''__AUDIOMOD__'''
amd = make(textDAT, 'audiomod', -1300, -800)
amd.par.language = 'python'
amd.text = AUDIOMOD
amod = amd.module
MOD_T = [('grow', 'Grow · Grow (Manual)', 'Grow'),
		 ('sway', 'Motion · Sway', 'Sway'), ('gust', 'Motion · Gust', 'Gust'), ('bloompulse', 'Motion · Bloom Pulse', 'Bloompulse'),
		 ('zoom', 'Camera · Zoom', 'Zoom'), ('azimuth', 'Camera · Azimuth', 'Azimuth'), ('elevation', 'Camera · Elevation', 'Elevation'),
		 ('panx', 'Camera · Pan X', 'Panx'), ('pany', 'Camera · Pan Y', 'Pany'), ('fov', 'Camera · FOV', 'Fov'),
		 ('spin', 'Camera · Spin', 'Spin'),
		 ('linewidth', 'Style · Line Width', 'Linewidth'), ('detailwidth', 'Style · Detail Width', 'Detailwidth'),
		 ('fillamount', 'Color · Fill Amount', 'Fillamount'), ('petalvariation', 'Color · Petal Variation', 'Petalvariation'),
		 ('leaftint', 'Color · Leaf Variation', 'Leaftint'), ('patternamount', 'Color · Pattern Amount', 'Patternamount')]
MOD_T = [x for x in MOD_T if getattr(comp.par, x[2], None) is not None]
MOD_DEF = ['bloompulse', 'gust', 'zoom', 'sway', 'linewidth', 'azimuth']
NOP = [x.name for x in comp.customPages if x.name not in ('Audio', 'Modulate')]   # solo los destinos elegidos
amod.install(comp, {'auto_targets': True, 'input': 'in1', 'targets': MOD_T, 'defaults': MOD_DEF, 'pos': (-1300, -1300),
					'no_pages': NOP})

# ---------------------------------------------------------------------------
# 4. Comprobación
# ---------------------------------------------------------------------------
comp.op('anim').cook(force=True)
comp.op('null_out').cook(force=True)
bad = [(o.name, o.errors()) for o in comp.findChildren() if o.errors()]
print('build6: OK' if not bad else 'build6: ERRORES %s' % bad)
