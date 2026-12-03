# recXPORT — build3: audio en la toma (fase 2, parte 2). Ejecutar DENTRO del COMP después de build1 → build2.
# Idempotente; re-ejecutarlo después de build1 / build2.
#
#   in2 (audio en bruto, CHOP a frecuencia de audio; p. ej. el Audio Thru de audioCTRL) → aud_sel (Channels) →
#   null_aud → audio del Movie File Out (solo con Record Audio y si in2 trae audio de verdad).
#   Medidor: null_aud → aud_rms (Analyze RMS) → null_audlevel → tile (solo cocina cuando se ve).
#   Sincronía comprobada: con frames lentos el Movie File Out repite el anterior; vídeo y audio duran lo mismo
#   (180 frames y 3,000 s de audio con 18 frames lentos forzados).

comp = me.parent()

def setpar(o, name, val):
	p = getattr(o.par, name, None)
	if p is None:
		print('build3: AVISO, {} no tiene par {}'.format(o.path, name))
		return None
	try:
		p.val = val
	except Exception as e:
		print('build3: AVISO, {}.{} = {!r}: {}'.format(o.path, name, val, e))
	return p

def setexpr(o, name, expr):
	p = getattr(o.par, name, None)
	if p is None:
		print('build3: AVISO, {} no tiene par {}'.format(o.path, name))
		return
	p.expr = expr
	p.mode = ParMode.EXPRESSION

def make(optype, name, x, y):
	o = comp.op(name)
	if o is not None and o.OPType != optype.__name__:
		o.destroy()
		o = None
	if o is None:
		o = comp.create(optype, name)
	o.nodeX, o.nodeY = x, y
	return o

def connect(dst, idx, src):
	ic = dst.inputConnectors[idx]
	if ic.connections and ic.connections[0].owner != src:
		ic.disconnect()
	if not ic.connections:
		ic.connect(src)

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

def toggle(pg, name, label, default):
	p, new = _get(name, lambda: pg.appendToggle(name, label=label))
	p.label = label
	p.default = default
	if new:
		p.val = default
	return p

def text(pg, name, label, default):
	p, new = _get(name, lambda: pg.appendStr(name, label=label))
	p.label = label
	p.default = default
	if new:
		p.val = default
	return p

# ---------------------------------------------------------------------------
# 1. Parámetros
# ---------------------------------------------------------------------------
pg = page('Audio')
toggle(pg, 'Recordaudio', 'Record Audio (in2)', True)
text(pg, 'Audiochan', 'Channels (empty = all)', '')
menu(pg, 'Audiocodec', 'Audio Codec', ['pcm24', 'pcm16', 'aac'], ['PCM 24 bit (lossless)', 'PCM 16 bit', 'AAC (light)'], 'pcm24')
p = text(pg, 'Audioinfo', 'Audio In', '')
p.readOnly = False
p.expr = "me.op('util').module.audio_info(me)"
p.mode = ParMode.EXPRESSION
p.readOnly = True
for n in ('Audiochan', 'Audiocodec'):
	comp.par[n].enableExpr = 'me.par.Recordaudio'
try:
	order = ['Record', 'File', 'Format', 'Audio', 'Tempo', 'Status', 'About']
	comp.sortCustomPages(*[n for n in order if n in [x.name for x in comp.customPages]])
except Exception as e:
	print('build3: AVISO, no pude ordenar páginas:', e)
print('build3: parámetros OK')

# ---------------------------------------------------------------------------
# 2. util: audio (tras una marca; redefine audio_setup de build1)
# ---------------------------------------------------------------------------
u = comp.op('util')
MARK = '\n# ---- build3: audio ----\n'
u.text = u.text.split(MARK)[0] + MARK + '''
def audio_ok(comp):
	"""¿Hay audio de verdad en in2? (CHOP a frecuencia de audio con canales)."""
	n = comp.op('null_aud')
	return n is not None and n.numChans > 0 and n.rate >= 8000


def audio_on(comp):
	return bool(comp.par.Recordaudio.eval()) and audio_ok(comp)


def audio_info(comp):
	i = comp.op('in2')
	if i is None or not i.numChans:
		return 'No audio on in2'
	if i.rate < 8000:
		return 'in2 is not audio (%g Hz): connect raw audio' % i.rate
	n = comp.op('null_aud')
	return '%d ch · %g Hz' % (n.numChans if n is not None else i.numChans, i.rate)


def audio_setup(comp, m):
	"""Al empezar una toma: el audio de in2 al Movie File Out, si se graba audio y lo hay."""
	if audio_on(comp):
		m.par.audiochop = 'null_aud'
		m.par.audiocodec = comp.par.Audiocodec.eval()
	else:
		m.par.audiochop = ''
'''

# ---------------------------------------------------------------------------
# 3. Red de audio
# ---------------------------------------------------------------------------
i2 = make(inCHOP, 'in2', 0, -1000)
i2.par.label = 'audio'
sel = make(selectCHOP, 'aud_sel', 175, -1000)
connect(sel, 0, i2)
setexpr(sel, 'channames', "parent().par.Audiochan.eval().strip() or '*'")
na = make(nullCHOP, 'null_aud', 350, -1000)
connect(na, 0, sel)
an = make(analyzeCHOP, 'aud_rms', 525, -1000)
connect(an, 0, na)
setpar(an, 'function', 'rmspower')
nl = make(nullCHOP, 'null_audlevel', 700, -1000)
connect(nl, 0, an)

tg = comp.op('tile_glsl')
if tg is not None:
	setexpr(tg, 'vec2valuex', "op('null_audlevel')[0] if op('null_audlevel').numChans else 0")
	setexpr(tg, 'vec2valuey', "float(op('util').module.audio_on(parent()))")
print('build3: hecho')
