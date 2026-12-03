# smearFX — build5: Anchor a tempo (fase 4b)
# Ejecutar DENTRO del COMP después de build4 (build1 → … → build4 → build5). Idempotente.
#
#   - Stretch: Anchor Motion Off / Sweep / Ping-Pong / Sine / Random Jump, un ciclo cada Anchor Every
#     beats, Range alrededor del Anchor y Band Spread (desfase por banda: no se mueven todas a la vez).
#   - Pulse → Anchor (Tempo) se suma al Anchor (1.1: Level → Anchor pasó a un slot de Modulate).
#   - El movimiento se calcula en el shader por banda (fase = beats / Every desde util); el Anchor base
#     con Pulse / Level, en util.anchor.

comp = me.parent()

def setpar(o, name, val):
	p = getattr(o.par, name, None)
	if p is None:
		print('build5: AVISO, {} no tiene par {}'.format(o.path, name))
		return None
	try:
		p.val = val
	except Exception as e:
		print('build5: AVISO, {}.{} = {!r}: {}'.format(o.path, name, val, e))
	return p

def setexpr(o, name, expr):
	p = getattr(o.par, name, None)
	if p is None:
		print('build5: AVISO, {} no tiene par {}'.format(o.path, name))
		return
	p.expr = expr
	p.mode = ParMode.EXPRESSION

# ---------------------------------------------------------------------------
# 1. Parámetros (se añaden a Stretch / Tempo / Audio; si ya existen, se rehacen conservando el valor)
# ---------------------------------------------------------------------------
NEW = ('Anchormotion', 'Anchorevery', 'Anchorrange', 'Anchorspread', 'Pulseanchor')
saved = {}
for n in NEW:
	p = getattr(comp.par, n, None)
	if p is not None:
		saved[n] = p.val
		p.destroy()

def page(name):
	for pg in comp.customPages:
		if pg.name == name:
			return pg
	raise RuntimeError('build5: falta la página %s (ejecutar antes build1–build4)' % name)

def num(pg, name, label, default, lo, hi, clamp=(True, False)):
	p = pg.appendFloat(name, label=label)[0]
	p.default = p.val = default
	p.normMin, p.normMax = lo, hi
	p.clampMin, p.clampMax = clamp
	if clamp[0]:
		p.min = lo
	if clamp[1]:
		p.max = hi
	return p

def pmenu(pg, name, label, names, labels, default):
	p = pg.appendMenu(name, label=label)[0]
	p.menuNames, p.menuLabels = names, labels
	p.default = p.val = default
	return p

pg = page('Stretch')
pmenu(pg, 'Anchormotion', 'Anchor Motion', ['off', 'sweep', 'pingpong', 'sine', 'random'],
	  ['Off', 'Sweep', 'Ping-Pong', 'Sine', 'Random Jump'], 'off')
pmenu(pg, 'Anchorevery', 'Anchor Every (beats)', ['0.25', '0.5', '1', '2', '4', '8', '16', '32'],
	  ['1/4', '1/2', '1', '2', '4', '8', '16', '32'], '4')
num(pg, 'Anchorrange', 'Anchor Range (around Anchor)', 1.0, 0.0, 2.0)
num(pg, 'Anchorspread', 'Band Spread', 0.0, 0.0, 1.0, (True, True))
for n in ('Anchorevery', 'Anchorrange', 'Anchorspread'):
	comp.par[n].enableExpr = "me.par.Anchormotion != 'off'"
num(page('Tempo'), 'Pulseanchor', 'Pulse → Anchor (+)', 0.0, -2.0, 2.0, (False, False))
comp.par.Pulseanchor.enableExpr = "me.par.Pulseevery != 'off' or me.par.Pulseonhit"
for n, v in comp.fetch('sm_pending', {}, search=False).items():   # los que build3 no pudo restaurar
	if n in NEW and n not in saved:
		saved[n] = v
comp.unstore('sm_pending')
for n, v in saved.items():
	try:
		comp.par[n].val = str(v) if comp.par[n].isMenu else v
	except Exception as e:
		print('restore: AVISO', n, e)
print('build5: parámetros OK')

# ---------------------------------------------------------------------------
# 2. util: Anchor base (Pulse / Level) y fase del movimiento
# ---------------------------------------------------------------------------
MARK = '# ---- build5: Anchor ----'
ANCHOR = MARK + '''
def anchor(comp):
	return val(comp, 'Anchor') + boost(comp, 'Pulseanchor', 'Toanchor')


def anchor_phase(comp):
	# ciclos del movimiento del ancla (beats / Every); 0 sin movimiento (no lee los beats)
	p = comp.par
	if p.Anchormotion.eval() == 'off':
		return 0.0
	return (beats(comp) / float(p.Anchorevery.eval())) % 10000.0
'''
ut = comp.op('util')
t = ut.text
if MARK in t:
	t = t[:t.index(MARK)].rstrip() + '\n\n\n'
ut.text = t + ANCHOR

# ---------------------------------------------------------------------------
# 3. Shader: ancla por banda con movimiento
# ---------------------------------------------------------------------------
sd = comp.op('smear_shader')
s = sd.text
DECL = 'uniform vec4 uAnchor;     // x = movimiento (0 off, 1 sweep, 2 ping-pong, 3 sine, 4 random), y = fase (ciclos), z = rango, w = desfase por banda\n'
if 'uniform vec4 uAnchor;' not in s:
	k = s.index('uniform vec4 uStretch;')
	k = s.index('\n', k) + 1
	s = s[:k] + DECL + s[k:]
OLD = '\t\tfloat a0 = uStretch.y * hs[ax];\n'
NEWC = '''\t\tfloat anc = uStretch.y;
\t\tint amo = int(uAnchor.x + 0.5);
\t\tif (amo > 0)
\t\t{
\t\t\tfloat ph = uAnchor.y + uAnchor.w * H1(int(e.y), 21u);       // desfase por banda (id)
\t\t\tfloat v = amo == 1 ? fract(ph) * 2.0 - 1.0                       // sweep −1 → 1
\t\t\t        : amo == 2 ? 1.0 - 4.0 * abs(fract(ph + 0.25) - 0.5)     // ping-pong
\t\t\t        : amo == 3 ? sin(TAU * ph)
\t\t\t        : H1(int(floor(ph)) * 7 + int(e.y) * 131, 23u) * 2.0 - 1.0;   // salto al azar por ciclo
\t\t\tanc += uAnchor.z * v;
\t\t}
\t\tfloat a0 = clamp(anc, -1.0, 1.0) * hs[ax];
'''
if OLD in s:
	s = s.replace(OLD, NEWC)
elif 'float anc = uStretch.y;' not in s:
	print('build5: AVISO, no encuentro el Stretch en el shader')
sd.text = s

sm = comp.op('smear')
def block(uname):
	for i in range(sm.seq.vec.numBlocks):
		if getattr(sm.par, 'vec%dname' % i).eval() == uname:
			return i
	return None
U = "op('util').module."
P = 'parent().par.'
i = block('uAnchor')
if i is None:
	i = sm.seq.vec.numBlocks
	sm.seq.vec.numBlocks = i + 1
	setpar(sm, 'vec%dname' % i, 'uAnchor')
for cn, e in zip('xyzw', ("['off', 'sweep', 'pingpong', 'sine', 'random'].index(%sAnchormotion.eval())" % P,
						  U + 'anchor_phase(parent())', P + 'Anchorrange', P + 'Anchorspread')):
	setexpr(sm, 'vec%dvalue%s' % (i, cn), e)
j = block('uStretch')
setexpr(sm, 'vec%dvaluey' % j, U + 'anchor(parent())')
op('audiomod').module.relink(comp)                 # las expresiones nuevas de este build, por val si un slot las lleva
print('build5: hecho')
