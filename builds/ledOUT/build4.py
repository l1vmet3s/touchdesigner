# ledOUT — build4: guardar / cargar el setup de tiras (fase 4)
# Ejecutar DENTRO del COMP después de build1–3 (y otra vez si se re-ejecutan: corta el util en su marca).
#
# Página Setup: un setup = la lista de tiras + la red (Protocol, Target IP, Interface, Rate, ArtSync, Priority)
# + la calibración (Gamma, Max Level), en <Folder>/<Name>.json, fuera del proyecto (como los looks de printFX, #318).
#   Folder vacía = Documentos/l1vmet3s_av/ledOUT. Mismo nombre = sobrescribe. Escritura atómica (temporal + os.replace).
#   Load: menú con los setups de la carpeta (se relee al arrancar, al guardar, con Refresh y al cambiar la carpeta);
#   aplica y vuelve a "Load…" (mapeable a un pad). Load Network Off = solo las tiras y la calibración.
#   Los patrones, el Override y el audio no van en el setup (son del show, no de la instalación).

comp = me.parent()
VERSION = '0.4.0'

def setpar(o, name, val):
	p = getattr(o.par, name, None)
	if p is None:
		print('build4: AVISO, {} no tiene par {}'.format(o.path, name))
		return None
	try:
		p.val = val
	except Exception as e:
		print('build4: AVISO, {}.{} = {!r}: {}'.format(o.path, name, val, e))
	return p

# ---------------------------------------------------------------------------
# 1. Parámetros
# ---------------------------------------------------------------------------
saved = {}
for pg in list(comp.customPages):
	if pg.name == 'Setup':
		for p in pg.pars:
			if not p.readOnly and p.style not in ('Pulse', 'Momentary', 'Header') and p.name != 'Setupload':
				saved[p.name] = p.val
		pg.destroy()

pg = comp.appendCustomPage('Setup')
p = pg.appendFolder('Setupfolder', label='Folder (empty = Documents)')[0]
p.default = p.val = ''
p = pg.appendStr('Setupname', label='Name')[0]
p.default = p.val = ''
pg.appendPulse('Setupsave', label='Save Setup')
p = pg.appendMenu('Setupload', label='Load Setup')[0]
p.menuNames, p.menuLabels = ['pick'], ['Load…']
p.default = p.val = 'pick'
p = pg.appendToggle('Setuploadnet', label='Load Network')[0]
p.default = p.val = True
pg.appendPulse('Setuprefresh', label='Refresh')
p = pg.appendStr('Setupstate', label='State')[0]
p.default = p.val = ''
p.readOnly = True

for name, val in saved.items():
	p = getattr(comp.par, name, None)
	if p is not None:
		try:
			p.val = val
		except Exception as e:
			print('restore: AVISO', name, e)

try:
	comp.sortCustomPages(*[n for n in ('Network', 'Strips', 'Setup', 'Output', 'Override', 'Pattern A', 'Pattern B', 'Pattern C',
						 'Pattern D', 'Tempo', 'Audio', 'Modulate', 'About') if n in [x.name for x in comp.customPages]])
except Exception as e:
	print('build4: AVISO, orden de páginas:', e)
comp.par.Version.readOnly = False
comp.par.Version = VERSION
comp.par.Version.readOnly = True
print('build4: parámetros OK')

# ---------------------------------------------------------------------------
# 2. Lógica (se añade al util desde su marca)
# ---------------------------------------------------------------------------
MARK = '# ==== fase 4'
PHASE4 = '''# ==== fase 4: guardar / cargar el setup de tiras ====
import os
import json

SETUP_NET = ('Protocol', 'Targetip', 'Interface', 'Rate', 'Artsync', 'Priority')
SETUP_OUT = ('Gamma', 'Maxlevel')


def setup_dir(comp):
	d = P(comp, 'Setupfolder').strip()
	if not d:
		d = os.path.join(os.path.expanduser('~'), 'Documents', 'l1vmet3s_av', 'ledOUT')
	return d


def setup_clean(name):
	keep = ''.join(ch if (ch.isalnum() or ch in ' -_') else '_' for ch in name.strip())
	return keep.strip(' .')[:64]


def setup_list(comp):
	d = setup_dir(comp)
	try:
		names = sorted(f[:-5] for f in os.listdir(d) if f.lower().endswith('.json'))
	except Exception:
		names = []
	p = comp.par.Setupload
	if list(p.menuNames) != ['pick'] + names:
		p.menuNames = ['pick'] + names
		p.menuLabels = ['Load' + chr(8230)] + names
	return names


def setup_state(comp, txt):
	_ro(comp.par.Setupstate, txt)


def setup_data(comp):
	strips = []
	for k in range(comp.seq.Strip.numBlocks):
		row = {}
		for f in SF:
			row[f] = getattr(comp.par, 'Strip%d%s' % (k, f)).eval()
		strips.append(row)
	return {'module': 'ledOUT', 'version': P(comp, 'Version'), 'strips': strips,
			'network': {n: P(comp, n) for n in SETUP_NET}, 'output': {n: P(comp, n) for n in SETUP_OUT}}


def setup_save(comp):
	name = setup_clean(P(comp, 'Setupname'))
	if not name:
		setup_state(comp, 'Write a Name first')
		return
	d = setup_dir(comp)
	try:
		os.makedirs(d, exist_ok=True)
		path = os.path.join(d, name + '.json')
		tmp = path + '.tmp'
		with open(tmp, 'w', encoding='utf-8') as fh:
			json.dump(setup_data(comp), fh, indent=1, ensure_ascii=False)
		os.replace(tmp, path)
	except Exception as e:
		setup_state(comp, 'Save failed: %s' % e)
		return
	setup_list(comp)
	setup_state(comp, 'Saved %s (%d strips)' % (name, comp.seq.Strip.numBlocks))


def setup_load(comp, name):
	path = os.path.join(setup_dir(comp), name + '.json')
	try:
		with open(path, 'r', encoding='utf-8') as fh:
			data = json.load(fh)
		strips = list(data.get('strips') or [])
	except Exception as e:
		setup_state(comp, 'Load failed: %s' % e)
		return
	skipped = 0
	comp.seq.Strip.numBlocks = max(len(strips), 1)
	for k, row in enumerate(strips or [{}]):
		for f in SF:
			p = getattr(comp.par, 'Strip%d%s' % (k, f))
			v = row.get(f, p.default)
			try:
				if p.isMenu and str(v) not in p.menuNames:
					skipped += 1
					v = p.default
				p.val = v
			except Exception:
				skipped += 1
	groups = [data.get('output') or {}]
	if P(comp, 'Setuploadnet'):
		groups.append(data.get('network') or {})
	for g in groups:
		for n, v in g.items():
			p = getattr(comp.par, n, None)
			if p is None or n not in SETUP_NET + SETUP_OUT:
				skipped += 1
				continue
			try:
				if p.style == 'Menu' and str(v) not in p.menuNames:
					skipped += 1
					continue
				p.val = v
			except Exception:
				skipped += 1
	st(comp)['dirty'] = True
	setup_state(comp, 'Loaded %s (%d strips%s)' % (name, len(strips), ', %d skipped' % skipped if skipped else ''))
	comp.par.Setupload = 'pick'


_on_par_b3 = on_par


def on_par(comp, par):
	n = par.name
	if n == 'Setupload':
		v = par.eval()
		if v != 'pick':
			setup_load(comp, v)
		return
	if n == 'Setupfolder':
		setup_list(comp)
	_on_par_b3(comp, par)


_on_pulse_b3 = on_pulse


def on_pulse(comp, par):
	n = par.name
	if n == 'Setupsave':
		setup_save(comp)
	elif n == 'Setuprefresh':
		names = setup_list(comp)
		setup_state(comp, '%d setups in folder' % len(names))
	else:
		_on_pulse_b3(comp, par)


_init_b3 = init


def init(comp):
	_init_b3(comp)
	try:
		setup_list(comp)
	except Exception:
		pass
'''

util = comp.op('util')
txt = util.text
k = txt.find(MARK)
if k >= 0:
	txt = txt[:k]
util.text = txt.rstrip() + '\n\n\n' + PHASE4
util.module.init(comp)
if comp.op('audiomod') is not None:              # 1.1: lecturas del texto nuevo por val()
	comp.op('audiomod').module.relink(comp)
comp.op('parexec').cook(force=True)
print('build4: OK (v%s)' % VERSION)
