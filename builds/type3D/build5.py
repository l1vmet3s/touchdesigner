# type3D — build5: texto compartido que fluye entre caras, paletas y vistas de cámara (fase 5, primera parte). Idempotente.
#   Faces : «Same Text on All Faces» = solo el TEXTO de la cara 1 (cada cara conserva sus colores)
#   Text  : Flow = el texto sigue de una cara a la siguiente (y viaja con Travel de una cara a otra)
#   Palette: 7 paletas de fábrica + las propias (.json en Documentos\l1vmet3s_av\type3D), Save, Next / Prev / Random, Flip Text / Background
#   Camera : View = Isometric / Dimetric / Front / Side / Top con un clic

comp = me.parent()
P = 'parent().par.'
U = "op('util').module."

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

def make(optype, name, x, y):
	o = comp.op(name)
	if o is not None and o.OPType != optype.__name__:
		o.destroy()
		o = None
	if o is None:
		o = comp.create(optype, name)
	o.nodeX, o.nodeY = x, y
	return o

# ---------------------------------------------------------------------------
# 1. Parámetros
# ---------------------------------------------------------------------------
comp.par.Linkfaces.label = 'Same Text on All Faces (uses Face 1)'

def addpar(pagename, kind, name, label, default, **kw):
	pg = [x for x in comp.customPages if x.name == pagename][0]
	old = getattr(comp.par, name, None)
	keep = None
	if old is not None:
		keep = (old.mode, old.expr, old.val)
		old.destroy()
	if kind == 'toggle':
		p = pg.appendToggle(name, label=label)[0]
	elif kind == 'str':
		p = pg.appendStr(name, label=label)[0]
	elif kind == 'pulse':
		p = pg.appendPulse(name, label=label)[0]
		return p
	elif kind == 'menu':
		p = pg.appendMenu(name, label=label)[0]
		p.menuNames, p.menuLabels = kw['names'], kw['labels']
	p.default = p.val = default
	if keep is not None:
		try:
			if keep[0] == ParMode.EXPRESSION:
				p.expr = keep[1]
				p.mode = keep[0]
			else:
				p.val = keep[2]
		except Exception as e:
			print('build5 restore', name, e)
	return p

addpar('Text', 'toggle', 'Flow', 'Text Flows Across Faces', False)

PALPAR = ('Palette', 'Palettename', 'Palettesave', 'Palettenext', 'Paletteprev', 'Paletterand', 'Paletteflip', 'Palettesrefresh', 'Palettefolder')
saved = {}
for pg in comp.customPages:
	if pg.name == 'Palette':
		for q in pg.pars:
			if not q.readOnly and q.style not in ('Pulse', 'Momentary') and q.name != 'Palette':
				saved[q.name] = q.val
		pg.destroy()
pg = comp.appendCustomPage('Palette')
p = pg.appendMenu('Palette', label='Load Palette')[0]
p.menuNames = ['pick']
p.menuLabels = ['Load…']
p.default = p.val = 'pick'
pg.appendPulse('Palettenext', label='Next Palette')
pg.appendPulse('Paletteprev', label='Previous Palette')
pg.appendPulse('Paletterand', label='Random Palette')
pg.appendPulse('Paletteflip', label='Flip Text / Background')
p = pg.appendStr('Palettename', label='Save As')[0]
p.default = p.val = 'my palette'
pg.appendPulse('Palettesave', label='Save Palette')
p = pg.appendStr('Palettefolder', label='Palette Folder (empty = Documents)')[0]
p.default = p.val = ''
pg.appendPulse('Palettesrefresh', label='Refresh List')
for k, v in saved.items():
	try:
		getattr(comp.par, k).val = v
	except Exception:
		pass

cp = [x for x in comp.customPages if x.name == 'Camera'][0]
if getattr(comp.par, 'Cameraview', None) is not None:
	comp.par.Cameraview.destroy()
p = cp.appendMenu('Cameraview', label='Set View')[0]
p.menuNames = ['pick', 'iso', 'dimetric', 'persp34', 'front', 'side', 'top']
p.menuLabels = ['Choose…', 'Isometric', 'Dimetric (30 / 30)', 'Perspective 3/4', 'Front', 'Side', 'Top']
p.default = p.val = 'pick'

# ---------------------------------------------------------------------------
# 2. util: Flow, paletas y vistas
# ---------------------------------------------------------------------------
UT = comp.op('util')
MARK = '# ---- build5: paletas y vistas ----'
t = UT.text
TAIL = ''                                              # bloques de util de builds posteriores (si se repite este build, se conservan)
if MARK in t:
	j = t.find('\n# ---- build', t.index(MARK) + len(MARK))
	TAIL = t[j:] if j >= 0 else ''
	t = t[:t.index(MARK)]
UT.text = t.rstrip() + '\n\n\n' + MARK + r'''
import json
import os
import random
import re


def _c(*v):
	return list(v) if len(v) == 4 else list(v) + [1.0]


CREAM = (0.96, 0.94, 0.88)
INK = (0.06, 0.06, 0.06)
# (clave, nombre, [texto de las 7 caras], [fondo de las 7 caras])  — caras: Side 1–4, Top, Bottom, Inside / Back
PAL_DEF = [
	('bigenergy', 'Big Energy',
	 [_c(1.0, 0.05, 0.30), _c(0.05, 0.05, 0.05), _c(*CREAM), _c(1, 1, 1), _c(0.05, 0.05, 0.05), _c(1, 1, 1), _c(1, 1, 1)],
	 [_c(0.92, 0.90, 0.0), _c(*CREAM), _c(0.07, 0.07, 0.07), _c(0.0, 0.40, 0.75), _c(1.0, 0.35, 0.10), _c(0.18, 0.18, 0.18), _c(0.0, 0.40, 0.75)]),
	('abra', 'Abra (cream / black / orange)',
	 [_c(*INK), _c(*CREAM), _c(*INK), _c(*CREAM), _c(*INK), _c(*INK), _c(*CREAM)],
	 [_c(*CREAM), _c(*INK), _c(*CREAM), _c(*INK), _c(1.0, 0.40, 0.05), _c(*CREAM), _c(*INK)]),
	('mono', 'Mono',
	 [_c(0, 0, 0), _c(1, 1, 1), _c(0, 0, 0), _c(1, 1, 1), _c(1, 1, 1), _c(0, 0, 0), _c(1, 1, 1)],
	 [_c(1, 1, 1), _c(0, 0, 0), _c(0.85, 0.85, 0.85), _c(0.15, 0.15, 0.15), _c(0, 0, 0), _c(1, 1, 1), _c(0, 0, 0)]),
	('neon', 'Neon night',
	 [_c(0.86, 1.0, 0.18), _c(1.0, 0.36, 0.96), _c(0.18, 0.95, 1.0), _c(1.0, 0.60, 0.18), _c(0, 0, 0), _c(0.86, 1.0, 0.18), _c(1, 1, 1)],
	 [_c(0.02, 0.02, 0.02), _c(0.02, 0.02, 0.02), _c(0.02, 0.02, 0.02), _c(0.02, 0.02, 0.02), _c(0.86, 1.0, 0.18), _c(0.02, 0.02, 0.02), _c(0.06, 0.06, 0.10)]),
	('sunset', 'Sunset',
	 [_c(1.0, 0.95, 0.85), _c(0.25, 0.05, 0.20), _c(1.0, 0.95, 0.85), _c(0.25, 0.05, 0.20), _c(0.25, 0.05, 0.20), _c(1, 1, 1), _c(1.0, 0.95, 0.85)],
	 [_c(0.95, 0.30, 0.20), _c(1.0, 0.65, 0.20), _c(0.65, 0.12, 0.35), _c(1.0, 0.82, 0.35), _c(1.0, 0.82, 0.35), _c(0.35, 0.05, 0.30), _c(0.65, 0.12, 0.35)]),
	('ice', 'Ice',
	 [_c(0.02, 0.12, 0.30), _c(1, 1, 1), _c(0.02, 0.12, 0.30), _c(1, 1, 1), _c(0.02, 0.12, 0.30), _c(1, 1, 1), _c(0.02, 0.12, 0.30)],
	 [_c(0.80, 0.92, 1.0), _c(0.10, 0.35, 0.75), _c(0.55, 0.78, 0.98), _c(0.02, 0.18, 0.50), _c(0.92, 0.97, 1.0), _c(0.02, 0.18, 0.50), _c(0.80, 0.92, 1.0)]),
	('riso', 'Riso',
	 [_c(0.0, 0.25, 0.65), _c(1.0, 0.95, 0.80), _c(1.0, 0.30, 0.25), _c(0.05, 0.05, 0.05), _c(0.05, 0.05, 0.05), _c(1, 1, 1), _c(1.0, 0.95, 0.80)],
	 [_c(1.0, 0.85, 0.20), _c(1.0, 0.30, 0.25), _c(0.96, 0.92, 0.82), _c(0.20, 0.70, 0.55), _c(1.0, 0.85, 0.20), _c(0.0, 0.25, 0.65), _c(0.0, 0.25, 0.65)]),
]


def pal_dir(comp):
	d = str(comp.par.Palettefolder.eval()).strip()
	return d if d else os.path.join(os.path.expanduser('~'), 'Documents', 'l1vmet3s_av', 'type3D')


def pal_user(comp):
	try:
		return sorted(f[:-5] for f in os.listdir(pal_dir(comp)) if f.lower().endswith('.json'))
	except Exception:
		return []


def pal_keys(comp):
	return [x[0] for x in PAL_DEF] + ['u_' + n for n in pal_user(comp)]


def pal_menu(comp):
	"""Rellena el menú Load Palette: las de fábrica y, con ★, las del usuario."""
	user = pal_user(comp)
	p = comp.par.Palette
	cur = p.eval()
	p.menuNames = ['pick'] + [x[0] for x in PAL_DEF] + ['u_' + n for n in user]
	p.menuLabels = ['Load…'] + [x[1] for x in PAL_DEF] + ['★ ' + n for n in user]
	if cur not in p.menuNames:
		p.val = 'pick'
	return len(user)


def pal_get(comp, key):
	if key.startswith('u_'):
		with open(os.path.join(pal_dir(comp), key[2:] + '.json'), 'r', encoding='utf-8') as f:
			d = json.load(f)
		return d['text'], d['back']
	for k, l, tx, bg in PAL_DEF:
		if k == key:
			return tx, bg
	raise KeyError(key)


def pal_apply(comp, key):
	tx, bg = pal_get(comp, key)
	for i in range(7):
		for pre, cols in (('Color', tx), ('Back', bg)):
			for ch, v in zip('rgba', cols[i]):
				q = getattr(comp.par, '%s%d%s' % (pre, i + 1, ch), None)
				if q is not None:
					q.val = float(v)
	comp.store('pal_cur', key)


def pal_load(comp, key):
	"""Desde el menú: aplica y devuelve el menú a Load…"""
	try:
		pal_apply(comp, key)
	except Exception as e:
		print('type3D: no se pudo cargar la paleta %s: %s' % (key, e))
	comp.par.Palette.val = 'pick'


def pal_save(comp):
	name = re.sub('[^A-Za-z0-9 _-]', '', str(comp.par.Palettename.eval())).strip()
	if not name:
		print('type3D: Save As está vacío')
		return
	tx, bg = [], []
	for i in range(7):
		tx.append([float(getattr(comp.par, 'Color%d%s' % (i + 1, ch)).eval()) for ch in 'rgba'])
		bg.append([float(getattr(comp.par, 'Back%d%s' % (i + 1, ch)).eval()) for ch in 'rgba'])
	d = pal_dir(comp)
	os.makedirs(d, exist_ok=True)
	with open(os.path.join(d, name + '.json'), 'w', encoding='utf-8') as f:
		json.dump({'name': name, 'text': tx, 'back': bg}, f)
	pal_menu(comp)
	comp.store('pal_cur', 'u_' + name)
	print('type3D: paleta guardada en %s' % os.path.join(d, name + '.json'))


def pal_step(comp, step):
	keys = pal_keys(comp)
	cur = comp.fetch('pal_cur', keys[0], search=False)
	i = keys.index(cur) if cur in keys else -1
	pal_apply(comp, keys[(i + step) % len(keys)])


def pal_random(comp):
	keys = pal_keys(comp)
	cur = comp.fetch('pal_cur', '', search=False)
	pal_apply(comp, random.choice([k for k in keys if k != cur] or keys))


def pal_flip(comp):
	for i in range(7):
		for ch in 'rgba':
			a = getattr(comp.par, 'Color%d%s' % (i + 1, ch))
			b = getattr(comp.par, 'Back%d%s' % (i + 1, ch))
			a.val, b.val = b.eval(), a.eval()


VIEWS = {'iso': ('ortho', 45.0, 35.264), 'dimetric': ('ortho', 30.0, 30.0), 'persp34': ('perspective', 30.0, 22.0),
         'front': ('ortho', 0.0, 0.0), 'side': ('ortho', 90.0, 0.0), 'top': ('ortho', 0.0, 89.0)}


def view_apply(comp, key):
	if key in VIEWS:
		pr, az, el = VIEWS[key]
		comp.par.Projection = pr
		comp.par.Camazim = az
		comp.par.Camelev = el
	comp.par.Cameraview.val = 'pick'
''' + TAIL

# ---------------------------------------------------------------------------
# 3. Parameter Execute y Execute DAT de las paletas
# ---------------------------------------------------------------------------
PEX = '''# pexec_pal: paletas y vistas de cámara
def onValueChange(par, prev):
	if par.name == 'Palette' and par.eval() != 'pick':
		mod('util').pal_load(me.parent(), par.eval())
	elif par.name == 'Cameraview' and par.eval() != 'pick':
		mod('util').view_apply(me.parent(), par.eval())
	return

def onValuesChanged(changes):
	return

def onPulse(par):
	u = mod('util')
	c = me.parent()
	n = par.name
	if n == 'Palettesave':
		u.pal_save(c)
	elif n == 'Palettenext':
		u.pal_step(c, 1)
	elif n == 'Paletteprev':
		u.pal_step(c, -1)
	elif n == 'Paletterand':
		u.pal_random(c)
	elif n == 'Paletteflip':
		u.pal_flip(c)
	elif n == 'Palettesrefresh':
		u.pal_menu(c)
	return

def onExpressionChange(par, val, prev):
	return

def onExportChange(par, val, prev):
	return

def onEnableChange(par, val, prev):
	return

def onModeChange(par, val, prev):
	return
'''
pe = make(parameterexecuteDAT, 'pexec_pal', 1100, 300)
setpar(pe, 'op', '..')
setpar(pe, 'pars', 'Palette Palettesave Palettenext Paletteprev Paletterand Paletteflip Palettesrefresh Cameraview')
setpar(pe, 'valuechange', True)
setpar(pe, 'onpulse', True)
setpar(pe, 'custom', True)
setpar(pe, 'builtin', False)
pe.text = PEX

EXE = '''# exec_pal: la lista de paletas propias se lee al abrir el proyecto
def onStart():
	mod('util').pal_menu(me.parent())
	return

def onCreate():
	mod('util').pal_menu(me.parent())
	return

def onExit():
	return

def onFrameStart(frame):
	return

def onFrameEnd(frame):
	return

def onPlayStateChange(state):
	return

def onDeviceChange():
	return

def onProjectPreSave():
	return

def onProjectPostSave():
	return
'''
ex = make(executeDAT, 'exec_pal', 1100, 150)
ex.text = EXE
setpar(ex, 'start', True)
setpar(ex, 'create', True)
setpar(ex, 'framestart', False)
setpar(ex, 'active', True)

# ---------------------------------------------------------------------------
# 4. Shaders: texto solo de la cara 1 (colores propios) y Flow
# ---------------------------------------------------------------------------
vx = comp.op('surf_mat_vertex')
s = vx.text
def sub(old, new):
	global s
	if old not in s:
		print('build5: AVISO, no encuentro en el shader: ' + old[:60])
	s = s.replace(old, new, 1)

if 'Flow(' not in s:
	sub('out vec2 vLen;', 'out vec2 vLen;\nout vec2 vOff;')
	sub('mat3 Rot(vec3 a)', '''// Flow: dónde empieza cada parche (en el mundo) dentro del anillo de caras que recorre el texto, y el largo del anillo
vec2 Flow(int pat, vec2 L)
{
	int shape = int(uShape.x + 0.5);
	int nS = int(uShape.y + 0.5);
	bool inner = uShape.z > 0.5;
	if (shape == 0)
	{
		if (pat > 3) return vec2(0.0, L.x);
		float w0 = uDim.x, w1 = uDim.z;
		float o = pat == 0 ? 0.0 : (pat == 1 ? w0 : (pat == 2 ? w0 + w1 : 2.0 * w0 + w1));
		return vec2(o, 2.0 * (w0 + w1));
	}
	if (shape == 5 || shape == 6) return vec2(float(pat) * L.x, float(nS) * L.x);
	if (shape == 7) return vec2((pat >= nS ? float(2 * nS - 1 - pat) : float(pat)) * L.x, float(nS) * L.x);
	int nWall = inner ? 2 * nS : nS;
	if (pat >= nWall) return vec2(0.0, L.x);
	if (pat >= nS) return vec2(float(nS - 1 - (pat - nS)) * L.x, float(nS) * L.x);
	return vec2(float(pat) * L.x, float(nS) * L.x);
}

mat3 Rot(vec3 a)''')
	sub('	vLen = L * uXf.w;', '	vLen = L * uXf.w;\n	vOff = Flow(pat, L) * uXf.w;')
	vx.text = s

px = comp.op('surf_mat_pixel')
s = px.text
if 'uFlow' not in s:
	sub('uniform vec4 uLight;\n', 'uniform vec4 uLight;\nuniform vec4 uFlow;    // x = el texto fluye de una cara a la siguiente\n')
	sub('in vec2 vLen;', 'in vec2 vLen;\nin vec2 vOff;')
	sub('	int slot = uText2.z > 0.5 ? 0 : vSlot;', '	int cslot = vSlot;                                                   // colores de la propia cara\n	int slot = uText2.z > 0.5 ? 0 : vSlot;                                // texto: el de la cara 1 si Same Text')
	sub('	vec4 tc = PickTc(slot);\n	vec4 bg = PickBg(slot);', '	vec4 tc = PickTc(cslot);\n	vec4 bg = PickBg(cslot);')
	a = s.index('	float xp;\n')
	b = s.index('	xp0 = xp;')
	s = s[:a] + '''	bool fl = uFlow.x > 0.5 && !rot && uText2.y < 0.5;
	float xt = x + (fl ? vOff.x : 0.0);
	float Lt = fl ? vOff.y : L.x;
	float xp;
	float xp0;
	if (rot || fillm == 0) xp = xt / Pw;
	else if (fillm == 1) { float nf = floor(Lt / Pw + 0.5); xp = nf >= 1.0 ? xt / Lt * nf : xt / Pw; }
	else xp = xt / Lt;
''' + s[b:]
	px.text = s

sm = comp.op('surf_mat')
names = {sm.par['vec%dname' % i].eval(): i for i in range(sm.seq.vec.numBlocks)}
if 'uFlow' not in names:
	sm.seq.vec.numBlocks += 1
	i = sm.seq.vec.numBlocks - 1
	names['uFlow'] = i
	setpar(sm, 'vec%dname' % i, 'uFlow')
	for cn in 'xyzw':
		q = getattr(sm.par, 'vec%dvalue%s' % (i, cn))
		q.mode = ParMode.CONSTANT
		q.val = 0
setexpr(sm, 'vec%dvaluex' % names['uFlow'], 'float(%sFlow)' % P)

try:
	comp.sortCustomPages('Shape', 'Deform', 'Text', 'Faces', 'Palette', 'Look', 'Motion', 'Tempo', 'Camera', 'Audio', 'Modulate', 'Output')
except Exception as e:
	print('build5: AVISO sortCustomPages', e)
mod('util').pal_menu(comp)
print('build5: hecho')
