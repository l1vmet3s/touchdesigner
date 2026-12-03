# mediaGEN — build2: Motion (fase 2): Spin, Scroll, Zoom Pulse a tempo y Random on Change
# Ejecutar DENTRO del COMP (Text DAT build2 → Run Script), después de build1. Idempotente.
#
#   null_beats (reloj de build1) → uAnim: spin, scroll x/y, pulso de escala (todo por expresión)
#   rand_state (Table DAT: columnas a / b) → uRand0 / uRand1 / uRandF
#       util.randomize() la escribe en cada cambio para la fuente que entra (build1); las
#       expresiones leen celdas de tabla porque comp.fetch() no crea dependencia (#120).
# Ángulos y desplazamientos se envuelven (% 360, % 2) antes de llegar al shader: los beats
# crecen sin límite y en float32 perderían precisión.

comp = me.parent()

def setpar(o, name, val):
	p = getattr(o.par, name, None)
	if p is None:
		print('build2: AVISO, {} no tiene par {}'.format(o.path, name))
		return None
	try:
		p.val = val
	except Exception as e:
		print('build2: AVISO, {}.{} = {!r}: {}'.format(o.path, name, val, e))
	return p

def setexpr(o, name, expr):
	p = getattr(o.par, name, None)
	if p is None:
		print('build2: AVISO, {} no tiene par {}'.format(o.path, name))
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
	o.viewer = True
	return o

def slider(p, default, lo, hi, clamp_lo=None, clamp_hi=None):
	p.default = p.val = default
	p.normMin, p.normMax = lo, hi
	p.clampMin = clamp_lo is not None
	p.clampMax = clamp_hi is not None
	if clamp_lo is not None:
		p.min = clamp_lo
	if clamp_hi is not None:
		p.max = clamp_hi
	return p

# ---------------------------------------------------------------------------
# 1. Parámetros (página Motion)
# ---------------------------------------------------------------------------
saved = {}
for pg in list(comp.customPages):
	if pg.name == 'Motion':
		for p in pg.pars:
			if p.style not in ('Pulse', 'Momentary'):
				saved[p.name] = p.val
		pg.destroy()

pg = comp.appendCustomPage('Motion')
slider(pg.appendFloat('Spin', label='Spin (deg/beat)')[0], 0.0, -90, 90)
p = slider(pg.appendFloat('Scrollx', label='Scroll X (images/beat)')[0], 0.0, -1, 1); p.startSection = True
slider(pg.appendFloat('Scrolly', label='Scroll Y (images/beat)')[0], 0.0, -1, 1)
p = slider(pg.appendFloat('Pulse', label='Zoom Pulse (amount)')[0], 0.0, 0, 1, 0); p.startSection = True
slider(pg.appendFloat('Pulserate', label='Pulse Rate (per beat)')[0], 1.0, 0.25, 4, 0.0625)
p = slider(pg.appendFloat('Randrotate', label='Random Rotate ± (deg, on change)')[0], 0.0, 0, 180, 0); p.startSection = True
slider(pg.appendFloat('Randpos', label='Random Position ± (on change)')[0], 0.0, 0, 1, 0)
slider(pg.appendFloat('Randscale', label='Random Scale ± (on change)')[0], 0.0, 0, 1, 0)
p = pg.appendToggle('Randflip', label='Random Flip X (on change)')[0]; p.default = p.val = False

for name, val in saved.items():
	p = getattr(comp.par, name, None)
	if p is not None:
		try:
			p.val = val
		except Exception as e:
			print('restore: AVISO', name, e)
try:
	order = ['Media', 'Trigger', 'Transform', 'Motion', 'Output', 'About']
	comp.sortCustomPages(*[n for n in order if n in [x.name for x in comp.customPages]])
except Exception as e:
	print('build2: AVISO, no pude ordenar páginas:', e)
print('build2: parámetros OK')

# ---------------------------------------------------------------------------
# 2. Estado del azar y uniforms
# ---------------------------------------------------------------------------
rs = make(tableDAT, 'rand_state', 700, -650)
rows = ['rot', 'posx', 'posy', 'scale', 'flip']
if rs.numRows != len(rows) + 1 or rs.numCols != 3:
	rs.clear()
	rs.appendRow(['name', 'a', 'b'])
	for r in rows:
		rs.appendRow([r, 0, 0])

g = comp.op('glsl_media')

def set_uniform(uname, exprs):
	"""Sustituye (o añade) el bloque de uniform `uname` en la página Vectors."""
	names = [getattr(g.par, 'vec%dname' % n).eval() for n in range(g.seq.vec.numBlocks)]
	if uname in names:
		n = names.index(uname)
	else:
		n = g.seq.vec.numBlocks
		g.seq.vec.numBlocks = n + 1
		setpar(g, 'vec%dname' % n, uname)
	for cn, e in zip('xyzw', exprs):
		pv = getattr(g.par, 'vec%dvalue%s' % (n, cn))
		if e is None:
			pv.mode = ParMode.CONSTANT
			pv.val = 0
		else:
			setexpr(g, 'vec%dvalue%s' % (n, cn), e)

P = 'parent().par.'
B = "op('null_beats')[0].eval()"
set_uniform('uAnim', ("((%sSpin * %s) %% 360) * 0.01745329" % (P, B),
					  "(%sScrollx * %s) %% 2" % (P, B),
					  "(%sScrolly * %s) %% 2" % (P, B),
					  "%sPulse * (1 - (%s * %sPulserate) %% 1) ** 2" % (P, B, P)))   # golpe en el beat y cae

def cell(r, c):
	return "float(op('rand_state')['%s', '%s'].val)" % (r, c)

for k, col in (('uRand0', 'a'), ('uRand1', 'b')):
	set_uniform(k, (cell('rot', col) + ' * 0.01745329', cell('posx', col), cell('posy', col), cell('scale', col)))
set_uniform('uRandF', (cell('flip', 'a'), cell('flip', 'b'), None, None))

u = comp.op('util').module
u.randomize(comp, 'a')
u.randomize(comp, 'b')
print('build2: hecho')
