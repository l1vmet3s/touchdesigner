# garlandGEN — build8: variedad en las animaciones (orígenes, grupos, final de Draw On, Comet). Ejecutar DENTRO del COMP
# tras build7. Idempotente; respeta los valores. Con los valores de fábrica se ve igual que antes.

comp = me.parent()
VERSION = '1.2.0'

ENGINE = r'''__ENGINE__'''
CTL = r'''__CTL__'''
ANIM = r'''__ANIM__'''
DATA_CB = r'''__DATA_CB__'''
BULB_V = r'''__BULB_V__'''

ORIGINS = [('cable', 'Along Cable'), ('strand', 'Each Strand'), ('left', 'From Left'), ('right', 'From Right'),
		   ('top', 'From Top'), ('bottom', 'From Bottom'), ('centerout', 'Center Out'), ('edgesin', 'Edges In'),
		   ('spots', 'Random Spots'), ('random', 'One by One (random)')]
WAYS = [('forward', 'Forward'), ('backward', 'Backward'), ('both', 'Both Ways')]
ENDS = [('reset', 'Hold, then Off'), ('erase', 'Erase (same way)'), ('rewind', 'Rewind')]
BYS = [('cable', 'Along Cable'), ('area', 'Area'), ('strand', 'Whole Strand')]
P = 'parent().par.'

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

def menu(pg, name, label, items, default):
	p, new = _get(name, lambda: pg.appendMenu(name, label=label))
	p.menuNames = [i[0] for i in items]
	p.menuLabels = [i[1] for i in items]
	p.default = default
	if new:
		p.val = default

def num(pg, kind, name, label, default, lo, hi, clamp=(True, True)):
	p, new = _get(name, lambda: (pg.appendInt if kind == 'i' else pg.appendFloat)(name, label=label))
	p.default = default
	p.min = p.normMin = lo
	p.max = p.normMax = hi
	p.clampMin, p.clampMax = clamp
	if new:
		p.val = default

pg = page('Animate')
a = comp.par.Anim
cur = a.eval()
if 'comet' not in a.menuNames:
	a.menuNames = list(a.menuNames) + ['comet']
	a.menuLabels = list(a.menuLabels) + ['Comet']
	a.val = cur
menu(pg, 'Origin', 'Origin', ORIGINS, 'cable')
menu(pg, 'Way', 'Direction', WAYS, 'forward')
num(pg, 'i', 'Points', 'Start Points', 1, 1, 16)
num(pg, 'f', 'Originpos', 'Start Position', 0.0, 0.0, 1.0, (False, False))
p, new = _get('Shuffle', lambda: pg.appendToggle('Shuffle', label='New Start Each Cycle'))
p.default = False
menu(pg, 'Drawend', 'Draw On End', ENDS, 'reset')
num(pg, 'i', 'Cluster', 'Group Size (bulbs)', 1, 1, 60, (True, False))
menu(pg, 'Clusterby', 'Group By', BYS, 'cable')
comp.par.Group.label = 'Chase Length (groups)'

USES = "(me.par.Anim in ('wave', 'drawon', 'breathe', 'comet') or me.par.Hitaction == 'burst')"
comp.par.Origin.enableExpr = USES
comp.par.Way.enableExpr = USES
comp.par.Points.enableExpr = USES + " and me.par.Origin in ('cable', 'strand', 'spots')"
comp.par.Originpos.enableExpr = USES + " and me.par.Origin in ('cable', 'strand')"
comp.par.Shuffle.enableExpr = "me.par.Anim == 'drawon' and me.par.Origin in ('cable', 'strand', 'centerout', 'edgesin', 'spots', 'random')"
comp.par.Drawend.enableExpr = "me.par.Anim == 'drawon'"
GRP = "(me.par.Anim in ('twinkle', 'alternate', 'chase', 'sparkle') or me.par.Hitaction == 'pop' or me.par.Origin == 'random')"
comp.par.Cluster.enableExpr = GRP + " and me.par.Clusterby != 'strand'"
comp.par.Clusterby.enableExpr = GRP
pg.sort('Anim', 'Sync', 'Speed', 'Every', 'Reverse', 'Origin', 'Way', 'Points', 'Originpos', 'Shuffle', 'Drawend',
		'Cluster', 'Clusterby', 'Spread', 'Ontime', 'Softness', 'Minlevel', 'Flicker', 'Group', 'Resync')
comp.par.Version.readOnly = False
comp.par.Version.val = comp.par.Version.default = VERSION
comp.par.Version.readOnly = True

comp.op('engine').text = ENGINE
comp.op('anim').text = ANIM
comp.op('data_cb').text = DATA_CB
comp.op('bulb_vertex').text = BULB_V
comp.op('bulb_data').par.resolutionh = 18
nd = comp.op('n_data')
nd.seq.const.numBlocks = 6
for k, (name, v) in enumerate((('bx0', 0), ('by0', 0), ('bx1', 1), ('by1', 1))):
	nd.par['const%dname' % (k + 2)] = name
	nd.par['const%dvalue' % (k + 2)] = v
comp.op('ctl').text = CTL

def idx(par, table):
	return '{!r}.index({}{}.eval())'.format([t[0] for t in table], P, par)

m = comp.op('bulb_mat')
def add_vec(name, exprs):
	names = [m.par['vec%dname' % i].eval() for i in range(m.seq.vec.numBlocks)]
	if name in names:
		i = names.index(name)
	else:
		i = len(names)
		m.seq.vec.numBlocks = i + 1
		m.par['vec%dname' % i] = name
	for cn, e in zip('xyzw', exprs):
		p = m.par['vec%dvalue%s' % (i, cn)]
		p.expr = e
		p.mode = ParMode.EXPRESSION

add_vec('uOr', (idx('Origin', ORIGINS), idx('Way', WAYS), P + 'Points', P + 'Originpos'))
add_vec('uOr2', ('int(' + P + 'Shuffle)', idx('Drawend', ENDS), P + 'Cluster', idx('Clusterby', BYS)))
add_vec('uBox', ["op('n_data')['%s']" % n for n in ('bx0', 'by0', 'bx1', 'by1')])
add_vec('uSp', (P + 'Spacing',))

comp.op('audiomod').module.route(comp)
mod = comp.op('ctl').module
mod.STATE.update(res=None, tex=None, tried=False)
mod.retrace(comp)
print('build8: hecho')
