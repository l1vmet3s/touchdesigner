# gradientGEN — build3: paletas (de fábrica + propias en .json) y Randomize por salida (fase 3).
# Ejecutar DENTRO del COMP después de build1 → build2. Idempotente; re-ejecutarlo después de build1 / build2.
#
#   Presets: menú Palette (Load Palette… → aplica Colors y Color 1–4 y vuelve a Load…: se puede lanzar desde un pad
#   con midiCTRL), Prev / Next Palette (pads: recorren fábrica + propias), Palette Name + Save (en
#   <carpeta>/<nombre>.json; carpeta vacía = Documentos/gradientGEN_palettes), Open Folder, Refresh.
#   Out k → Randomize: sortea forma, ángulo, layout, celdas, repeticiones, chirp, desfase y variación de esa salida
#   (no toca la paleta, Enable, Flow, Palette Shift ni Invert).
#   param_presets (Parameter Execute) → util.presets_changed / util.presets_pulse; start_exec (onStart / onCreate)
#   relee las paletas propias.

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
	for x in comp.customPages:
		if x.name == name:
			return x
	return comp.appendCustomPage(name)

def _get(name, create):
	p = getattr(comp.par, name, None)
	if p is not None:
		return p, False
	return create()[0], True

def text(pg, name, label, default, kind='str'):
	fn = {'str': pg.appendStr, 'folder': pg.appendFolder}[kind]
	p, new = _get(name, lambda: fn(name, label=label))
	p.label = label
	p.default = default
	if new:
		p.val = default
	return p

def pulse(pg, name, label):
	p, new = _get(name, lambda: pg.appendPulse(name, label=label))
	p.label = label
	return p

def menu_raw(pg, name, label):
	p, new = _get(name, lambda: pg.appendMenu(name, label=label))
	p.label = label
	return p

# ---------------------------------------------------------------------------
# 1. Parámetros
# ---------------------------------------------------------------------------
pg = page('Presets')
p = menu_raw(pg, 'Palette', 'Palette')
if 'pick' not in p.menuNames:
	p.menuNames, p.menuLabels = ['pick'], ['Load Palette…']
p.default = 'pick'
pulse(pg, 'Prevpalette', 'Prev Palette')
pulse(pg, 'Nextpalette', 'Next Palette')
p = text(pg, 'Palettename', 'Palette Name', '')
p.startSection = True
pulse(pg, 'Savepalette', 'Save Palette')
text(pg, 'Palettefolder', 'Palettes Folder (empty = Documents/gradientGEN_palettes)', '', 'folder')
pulse(pg, 'Openfolder', 'Open Folder')
pulse(pg, 'Refreshpalettes', 'Refresh List')
p = text(pg, 'Paletteinfo', 'Info', '')
p.readOnly = True

for k in range(1, 7):
	pg = page('Out %d' % k)
	pulse(pg, 'O%drandomize' % k, 'Randomize')
	names = [q.name for q in pg.pars]
	want = ['O%denable' % k, 'O%drandomize' % k]
	try:
		pg.sort(*(want + [n for n in names if n not in want]))
	except Exception as e:
		print('build3: AVISO, no pude ordenar Out %d: %s' % (k, e))

try:
	order = ['Palette', 'Presets'] + ['Out %d' % k for k in range(1, 7)] + ['Motion', 'Audio', 'Tempo', 'Finish', 'Output', 'About']
	comp.sortCustomPages(*[n for n in order if n in [x.name for x in comp.customPages]])
except Exception as e:
	print('build3: AVISO, no pude ordenar páginas:', e)
print('build3: parámetros OK')

# ---------------------------------------------------------------------------
# 2. util: paletas y Randomize (tras una marca; re-ejecutable)
# ---------------------------------------------------------------------------
MARK = '\n# ---- build3: paletas y Randomize ----\n'
UTIL3 = MARK + '''
import json
import os
import random

# Paletas de fábrica (sRGB en hex): nombre, etiqueta, nº de colores, colores (los de más se guardan igual).
PALETTES = [
	('roseforest', 'Rose Forest', 3, ['ff3d99', '096b2e', '130a3d', 'faeddb']),
	('mintberry', 'Mint Berry', 4, ['032417', '0f7a24', 'ff94c8', '6a2052']),
	('sunsetstripe', 'Sunset Stripe', 4, ['1e3cff', '22051a', 'ff7a00', 'a8bdea']),
	('risopop', 'Riso Pop', 4, ['3d0a7a', 'ff1040', 'ff62b2', 'ffc400']),
	('bluefire', 'Blue Fire', 4, ['f0ece4', '1a6ee0', 'ff3a10', '0b0b0b']),
	('electric', 'Electric Blue', 3, ['2414ff', 'ff2ee6', 'ffffff', '6a20ff']),
	('limelagoon', 'Lime Lagoon', 4, ['eaff62', '1282d2', '0a5a2a', '101810']),
	('peachfuzz', 'Peach Fuzz', 4, ['ff5a10', 'ff42ff', 'ff9a70', 'c870f0']),
	('neonnight', 'Neon Night', 4, ['200a22', '6020c0', 'ff90ff', 'ff6020']),
	('desert', 'Desert', 4, ['4a0000', 'f06010', 'e0b020', 'c8b0e8']),
	('redlilac', 'Red Lilac', 2, ['e22424', '9c82f2', 'ffffff', '000000']),
	('mono', 'Mono', 2, ['0b0b0b', 'f2f2ee', '808080', 'ffffff']),
]
PST = {}


def ps(comp):
	return PST.setdefault(comp.path, {'pi': -1})


def rgb01(h):
	return [int(h[i:i + 2], 16) / 255.0 for i in (0, 2, 4)]


def info(comp, msg):
	p = comp.par.Paletteinfo
	p.readOnly = False
	p.val = msg
	p.readOnly = True


def pal_dir(comp):
	d = comp.par.Palettefolder.eval().strip()
	return d if d else os.path.join(os.path.expanduser('~'), 'Documents', 'gradientGEN_palettes')


def user_palettes(comp):
	d = pal_dir(comp)
	if not os.path.isdir(d):
		return []
	return sorted(os.path.splitext(f)[0] for f in os.listdir(d) if f.lower().endswith('.json'))


def refresh_palettes(comp):
	"""Palette = Load… + las de fábrica + las .json de la carpeta (token u_<nombre>, etiqueta con ★)."""
	p = comp.par.Palette
	us = user_palettes(comp)
	p.menuNames = ['pick'] + [n for n, _, _, _ in PALETTES] + ['u_' + s for s in us]
	p.menuLabels = ['Load Palette…'] + [l for _, l, _, _ in PALETTES] + ['★ ' + s for s in us]
	if p.eval() != 'pick':
		p.val = 'pick'
	return len(us)


def all_palettes(comp):
	return [n for n, _, _, _ in PALETTES] + ['u_' + s for s in user_palettes(comp)]


def set_colors(comp, n, cols):
	comp.par.Colors.val = str(max(2, min(4, int(n))))
	for i, c in enumerate(cols[:4]):
		for ch, v in zip('rgb', c):
			getattr(comp.par, 'Color%d%s' % (i + 1, ch)).val = float(v)


def apply_palette(comp, token):
	"""Aplica una paleta (de fábrica o u_<nombre>) a Colors y Color 1–4; los pars siguen editables."""
	if token.startswith('u_'):
		path = os.path.join(pal_dir(comp), token[2:] + '.json')
		try:
			with open(path, 'r', encoding='utf-8') as f:
				data = json.load(f)
			cols = data['colors']
			set_colors(comp, data.get('count', len(cols)), cols + [cols[-1]] * (4 - len(cols)))
		except Exception as e:
			info(comp, 'Load error: %s' % e)
			return False
		info(comp, 'Palette: ★ ' + token[2:])
	else:
		for n, label, cnt, hx in PALETTES:
			if n == token:
				set_colors(comp, cnt, [rgb01(h) for h in hx])
				info(comp, 'Palette: ' + label)
				break
		else:
			return False
	lst = all_palettes(comp)
	if token in lst:
		ps(comp)['pi'] = lst.index(token)
	return True


def step_palette(comp, d):
	lst = all_palettes(comp)
	if not lst:
		return
	st = ps(comp)
	st['pi'] = (st['pi'] + d) % len(lst) if st['pi'] >= 0 else (0 if d > 0 else len(lst) - 1)
	apply_palette(comp, lst[st['pi']])


def save_palette(comp):
	name = ''.join(ch for ch in comp.par.Palettename.eval() if ch.isalnum() or ch in ' -_').strip()
	if not name:
		info(comp, 'Type a Palette Name first')
		return
	d = pal_dir(comp)
	n = int(comp.par.Colors.eval())
	cols = [[round(getattr(comp.par, 'Color%d%s' % (i, ch)).eval(), 5) for ch in 'rgb'] for i in range(1, 5)]
	try:
		os.makedirs(d, exist_ok=True)
		path = os.path.join(d, name + '.json')
		existed = os.path.exists(path)
		with open(path, 'w', encoding='utf-8') as f:
			json.dump({'module': 'gradientGEN', 'version': 1, 'name': name, 'count': n, 'colors': cols}, f, indent=1)
	except Exception as e:
		info(comp, 'Save error: %s' % e)
		return
	k = refresh_palettes(comp)
	info(comp, '%s %s (%d own palettes)' % ('Overwrote' if existed else 'Saved', name, k))


def open_folder(comp):
	d = pal_dir(comp)
	try:
		os.makedirs(d, exist_ok=True)
		os.startfile(d)
	except Exception as e:
		info(comp, 'Cannot open the folder: %s' % e)


def presets_changed(comp, par):
	if par.name == 'Palette':
		v = par.eval()
		if v != 'pick':
			apply_palette(comp, v)
			run("args[0].par.Palette.val = 'pick'", comp, delayFrames=1)


def presets_pulse(comp, par):
	n = par.name
	if n == 'Prevpalette':
		step_palette(comp, -1)
	elif n == 'Nextpalette':
		step_palette(comp, 1)
	elif n == 'Savepalette':
		save_palette(comp)
	elif n == 'Openfolder':
		open_folder(comp)
	elif n == 'Refreshpalettes':
		info(comp, '%d own palettes' % refresh_palettes(comp))
	elif n.startswith('O') and n.endswith('randomize'):
		randomize(comp, int(n[1:-len('randomize')]))


def _pick(r, items):
	"""Elección con pesos: items = [(valor, peso)]."""
	tot = sum(w for _, w in items)
	x = r.random() * tot
	for v, w in items:
		x -= w
		if x <= 0:
			return v
	return items[-1][0]


def randomize(comp, k):
	"""Sortea el patrón de la salida k (forma, layout, celdas, repeticiones, variación) con pesos que dan
	resultados en la línea de las referencias. No toca la paleta, Enable, Flow, Palette Shift ni Invert."""
	r = random.Random()
	P = 'O%d' % k
	v = {}
	shape = _pick(r, [('linear', 5), ('wave', 1), ('radial', 1), ('halfcircle', 1), ('capsule', 1), ('box', 1),
					  ('diamond', 0.6), ('angular', 0.4)])
	v['shape'] = shape
	if shape in ('linear', 'wave'):
		v['angle'] = _pick(r, [(90.0, 4), (0.0, 2), (45.0, 1), (-45.0, 1), (30.0, 0.5), (60.0, 0.5)])
	elif shape == 'halfcircle':
		v['angle'] = r.choice([90.0, -90.0, 0.0, 180.0])
	else:
		v['angle'] = 90.0
	lay = _pick(r, [('columns', 4), ('rows', 2), ('grid', 1.5), ('blocks', 2), ('full', 1)])
	v['layout'] = lay
	v['cellsx'] = r.randint(3, 16) if lay == 'columns' else r.randint(2, 7)
	v['cellsy'] = r.randint(2, 8) if lay == 'rows' else r.randint(2, 5)
	v['depth'] = r.randint(3, 6)
	v['seed'] = r.randint(0, 999)
	v['repeat'] = _pick(r, [(1.0, 4), (2.0, 2), (3.0, 1), (4.0, 1), (6.0, 0.5)])
	v['chirp'] = 0.0 if r.random() < 0.6 else round(r.choice([-1, 1]) * r.uniform(0.3, 0.8), 2)
	v['offset'] = 0.0 if (lay == 'full' or r.random() < 0.2) else round(r.choice([-1, 1]) * r.uniform(0.04, 0.35), 3)
	v['offsetmode'] = _pick(r, [('step', 3), ('mirror', 3), ('random', 1), ('wave', 1)])
	v['repeatvar'] = 0.0 if r.random() < 0.7 else round(r.uniform(0.3, 0.8), 2)
	v['softsweep'] = 0.0 if r.random() < 0.75 else round(r.choice([-1, 1]) * r.uniform(0.5, 1.0), 2)
	v['flip'] = r.random() < 0.2
	v['mirrorx'] = r.random() < 0.2
	v['mirrory'] = r.random() < 0.15
	v['extend'] = 'hold' if shape in ('radial', 'halfcircle', 'capsule') and r.random() < 0.5 else 'repeat'
	v['scale'] = round(r.uniform(0.8, 1.6), 2) if shape in ('radial', 'halfcircle') else 1.0
	v['centerx'] = 0.0
	v['centery'] = 0.0
	v['waveamount'] = round(r.uniform(0.3, 0.8), 2)
	v['wavefreq'] = round(r.uniform(1.0, 4.0), 1)
	for n, x in v.items():
		q = getattr(comp.par, P + n, None)
		if q is not None:
			q.val = x
'''
u = comp.op('util')
u.text = u.text.split(MARK)[0] + UTIL3

# ---------------------------------------------------------------------------
# 3. Ejecutores
# ---------------------------------------------------------------------------
pe = make(parameterexecuteDAT, 'param_presets', 1225, -950)
setpar(pe, 'op', '..')
setpar(pe, 'pars', 'Palette Prevpalette Nextpalette Savepalette Openfolder Refreshpalettes ' +
	   ' '.join('O%drandomize' % k for k in range(1, 7)))
setpar(pe, 'onpulse', True)
setpar(pe, 'valuechange', True)
pe.text = '''def onValueChange(par, prev):
	op('util').module.presets_changed(parent(), par)
	return

def onPulse(par):
	op('util').module.presets_pulse(parent(), par)
	return

def onValuesChanged(changes):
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
pe.cook(force=True)
se = make(executeDAT, 'start_exec', 1050, -950)
setpar(se, 'start', True)
setpar(se, 'create', True)
se.text = '''def onStart():
	op('util').module.refresh_palettes(parent())
	return

def onCreate():
	op('util').module.refresh_palettes(parent())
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
n = u.module.refresh_palettes(comp)
print('build3: hecho (%d paletas propias en %s)' % (n, u.module.pal_dir(comp)))
