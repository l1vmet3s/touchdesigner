# setupCTRL — build1: resolución del proyecto + FPS (fase 1)
# Ejecutar DENTRO del COMP (Text DAT build1 → Run Script). Idempotente; conserva los valores de los pars.
#
#   Resolution: Ratio (16:9 · 9:16 · 1:1 · 4:5 · 4:3 · 21:9 · Free) + Size (lado corto: 480 … 2160) → Width / Height
#               escritos en el Container al que apunta /perform (única ruta absoluta del módulo, deliberada,
#               como el size() de mediaGEN). Con licencia no comercial se recorta a 1280 px por el lado largo
#               conservando el ratio (límite medido con un TOP temporal).
#   Project:    Fps → project.cookRate
#
#   const_project → null_project → out3 (project: width, height, aspect, fps; valores REALES del proyecto)
#   tile_dat → tile_text → null_tile (tile del nodo)
#   util (lógica) · parexec (pars → apply) · exec (onStart / onCreate → refresh; onFrameStart → watch)
#
#   Los cambios solo se aplican al tocar un par. Al crear / cargar el módulo NO se toca el proyecto:
#   se lee su resolución y, si los pars no la reproducen, se ajustan los menús a ella.

comp = me.parent()
VERSION = '0.1.0'

def setpar(o, name, val):
	p = getattr(o.par, name, None)
	if p is None:
		print('build1: AVISO, {} no tiene par {}'.format(o.path, name))
		return None
	try:
		p.val = val
	except Exception as e:
		print('build1: AVISO, {}.{} = {!r}: {}'.format(o.path, name, val, e))
	return p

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

def connect(dst, idx, src):
	ic = dst.inputConnectors[idx]
	if ic.connections and ic.connections[0].owner != src:
		ic.disconnect()
	if not ic.connections:
		ic.connect(src)

def snapshot(pages):
	saved = {}
	for pg in comp.customPages:
		if pg.name in pages:
			for p in pg.pars:
				if p.readOnly or p.style in ('Pulse', 'Momentary', 'Header'):
					continue
				saved[p.name] = (p.mode, p.expr, p.val)
	return saved

def restore(saved):
	for name, (mode, expr, val) in saved.items():
		p = getattr(comp.par, name, None)
		if p is None:
			continue
		try:
			if mode == ParMode.EXPRESSION:
				p.expr = expr
				p.mode = mode
			elif p.style == 'Menu' and str(val) not in p.menuNames:
				print('restore: %s=%r ya no es válido, queda %r' % (name, val, p.val))
			else:
				p.val = val
		except Exception as e:
			print('restore: AVISO', name, e)

def num(pg, kind, name, label, default, lo, hi, clamp=(False, False), cmin=None, cmax=None):
	p = (pg.appendFloat if kind == 'f' else pg.appendInt)(name, label=label)[0]
	p.normMin, p.normMax = lo, hi
	p.clampMin, p.clampMax = clamp
	if clamp[0]:
		p.min = lo if cmin is None else cmin
	if clamp[1]:
		p.max = hi if cmax is None else cmax
	p.default = p.val = default
	return p

def menu(pg, name, label, names, labels, default):
	p = pg.appendMenu(name, label=label)[0]
	p.menuNames, p.menuLabels = names, labels
	p.default = p.val = default
	return p

# ---------------------------------------------------------------------------
# 1. Parámetros
# ---------------------------------------------------------------------------
PAGES = ('Resolution', 'Project', 'About')
saved = snapshot(PAGES)
for pg in list(comp.customPages):
	if pg.name in PAGES:
		pg.destroy()

pg = comp.appendCustomPage('Resolution')
menu(pg, 'Ratio', 'Ratio', ['16_9', '9_16', '1_1', '4_5', '4_3', '21_9', 'free'],
	 ['16:9', '9:16', '1:1', '4:5', '4:3', '21:9', 'Free'], '16_9')
menu(pg, 'Size', 'Size (short side)', ['480', '720', '1080', '1440', '2160'],
	 ['480', '720 (HD)', '1080 (Full HD)', '1440 (QHD)', '2160 (4K)'], '720')
p = num(pg, 'i', 'Width', 'Width', 1280, 2, 4096, (True, False), cmin=2)
p.enableExpr = "me.par.Ratio == 'free'"
p = num(pg, 'i', 'Height', 'Height', 720, 2, 4096, (True, False), cmin=2)
p.enableExpr = "me.par.Ratio == 'free'"
pg.appendPulse('Swap', label='Swap W/H')
p = pg.appendStr('Status', label='Status')[0]
p.default = p.val = ''
p.readOnly = True

pg = comp.appendCustomPage('Project')
menu(pg, 'Fps', 'FPS', ['24', '25', '30', '50', '60'], ['24', '25', '30', '50', '60'], '60')

pg = comp.appendCustomPage('About')
for name, label, val in (('Version', 'Version', VERSION),
						 ('Module', 'Module', 'setupCTRL · Módulo 45 · CTRL'),
						 ('Docs', 'Docs', 'docs/modulos/setupCTRL_documentacion.md')):
	p = pg.appendStr(name, label=label)[0]
	p.default = p.val = val
	p.readOnly = True

restore(saved)
print('build1: parámetros OK')

# ---------------------------------------------------------------------------
# 2. Lógica (util). Sin comillas triples ni barras invertidas dentro.
# ---------------------------------------------------------------------------
UTIL = '''# setupCTRL util — fase 1: resolución + FPS
from math import gcd

RATIOS = (('16_9', 16, 9), ('9_16', 9, 16), ('1_1', 1, 1), ('4_5', 4, 5), ('4_3', 4, 3), ('21_9', 21, 9))
SIZES = (480, 720, 1080, 1440, 2160)
FPS_MENU = (24, 25, 30, 50, 60)
LIMIT = {}      # límite de la licencia (px por el lado largo), medido una vez
STATE = {}      # comp.path -> (resolución, fps) vista por última vez
TILE_LINES = [] # enganche: funciones f(comp) -> línea de texto extra del tile (las añade la fase 2)

def even(x):
	return max(2, int(round(x / 2.0)) * 2)

def target_op():
	win = op('/perform')
	c = win.par.winop.eval() if win is not None else None
	if c is not None and hasattr(c.par, 'w') and hasattr(c.par, 'h'):
		return c
	return None

def project_size():
	c = target_op()
	if c is None:
		return 1280, 720
	return int(c.par.w.eval()), int(c.par.h.eval())

def max_side(comp):
	if 'v' not in LIMIT:
		v = 4096
		t = None
		try:
			t = comp.create(constantTOP, '_probe')
			t.par.outputresolution = 'custom'
			t.par.resolutionw = 4096
			t.par.resolutionh = 64
			t.cook(force=True)
			v = int(t.width)
		except Exception as e:
			print('setupCTRL: no pude medir el límite de resolución:', e)
		finally:
			if t is not None:
				t.destroy()
		LIMIT['v'] = v
	return LIMIT['v']

def size_for(rw, rh, s):
	if rw >= rh:
		return even(s * rw / float(rh)), s
	return s, even(s * rh / float(rw))

def compute(comp):
	# (ancho, alto, recortado) que corresponden a los pars
	ratio = comp.par.Ratio.eval()
	if ratio == 'free':
		w, h = int(comp.par.Width.eval()), int(comp.par.Height.eval())
	else:
		rw, rh = [(a, b) for k, a, b in RATIOS if k == ratio][0]
		w, h = size_for(rw, rh, int(comp.par.Size.eval()))
	w, h = max(2, w), max(2, h)
	lim = max_side(comp)
	m = max(w, h)
	clamped = m > lim
	if clamped:
		k = lim / float(m)
		w, h = min(even(w * k), lim), min(even(h * k), lim)
	return w, h, clamped

def ratio_text(w, h):
	if h <= 0:
		return '-'
	for key, rw, rh in RATIOS:
		if abs(w / float(h) - rw / float(rh)) < 0.01:
			return '%d:%d' % (rw, rh)
	g = gcd(w, h)
	a, b = w // g, h // g
	if max(a, b) <= 32:
		return '%d:%d' % (a, b)
	return '%.2f:1' % (w / float(h))

def _set(p, v):
	if p.eval() != v:
		p.val = v

def _wh_pars(comp, w, h):
	# fuera de Free, Width / Height muestran la resolución calculada (para que Free parta de ella)
	if comp.par.Ratio.eval() != 'free':
		_set(comp.par.Width, w)
		_set(comp.par.Height, h)

def status_of(comp):
	w, h = project_size()
	tw, th, clamped = compute(comp)
	if (w, h) != (tw, th):
		return 'outside', 'Project is %d x %d (changed outside)' % (w, h), 'SET OUTSIDE'
	if clamped:
		lim = max_side(comp)
		return 'limit', 'Limited to %d px (license)' % lim, 'MAX %d PX' % lim
	return 'ok', 'OK', 'OK'

def sync(comp):
	# refleja el estado REAL del proyecto: out3, Status y tile (solo escribe lo que cambia)
	w, h = project_size()
	fps = float(project.cookRate)
	cc = comp.op('const_project')
	for i, v in enumerate((w, h, w / float(h), fps)):
		_set(getattr(cc.par, 'const%dvalue' % i), v)
	kind, status, short = status_of(comp)
	st = comp.par.Status
	if st.eval() != status:
		st.readOnly = False
		st.val = status
		st.readOnly = True
	txt = '%d x %d' % (w, h)
	txt = txt.replace(' x ', ' ' + chr(215) + ' ')
	txt += chr(10) + '%s %s %g FPS' % (ratio_text(w, h), chr(183), fps) + chr(10) + short
	for f in TILE_LINES:
		try:
			txt += chr(10) + f(comp)
		except Exception as e:
			print('setupCTRL: línea del tile:', e)
	d = comp.op('tile_dat')
	if d.text != txt:
		d.text = txt
	STATE[comp.path] = ((w, h), fps)

def apply(comp):
	c = target_op()
	if c is None:
		print('setupCTRL: /perform no apunta a un Container con Width / Height')
		return
	w, h, clamped = compute(comp)
	if (int(c.par.w.eval()), int(c.par.h.eval())) != (w, h):
		if c.par.w.mode == ParMode.CONSTANT and c.par.h.mode == ParMode.CONSTANT:
			c.par.w = w
			c.par.h = h
		else:
			print('setupCTRL: Width / Height de %s están en modo expresión: no se escriben' % c.path)
	fps = int(comp.par.Fps.eval())
	if abs(float(project.cookRate) - fps) > 1e-6:
		project.cookRate = fps
	_wh_pars(comp, w, h)
	sync(comp)

def swap(comp):
	r = comp.par.Ratio.eval()
	pair = {'16_9': '9_16', '9_16': '16_9'}
	if r in pair:
		comp.par.Ratio = pair[r]
	else:
		w, h, c = compute(comp)
		comp.par.Width = h
		comp.par.Height = w
		comp.par.Ratio = 'free'
	apply(comp)

def detect(comp):
	# ajusta los menús al proyecto real SOLO si los pars no reproducen su resolución
	w, h = project_size()
	tw, th, c = compute(comp)
	if (tw, th) != (w, h):
		found = None
		for key, rw, rh in RATIOS:
			for s in SIZES:
				if size_for(rw, rh, s) == (w, h):
					found = (key, s)
					break
			if found:
				break
		if found:
			comp.par.Ratio = found[0]
			comp.par.Size = str(found[1])
		else:
			comp.par.Width = w
			comp.par.Height = h
			comp.par.Ratio = 'free'
	_wh_pars(comp, w, h)
	fps = int(round(float(project.cookRate)))
	if fps in FPS_MENU and abs(float(project.cookRate) - fps) < 1e-6 and int(comp.par.Fps.eval()) != fps:
		comp.par.Fps = str(fps)

def refresh(comp):
	detect(comp)
	sync(comp)

def watch(comp):
	key = (project_size(), float(project.cookRate))
	if STATE.get(comp.path) != key:
		sync(comp)

def on_par(comp, par):
	n = par.name
	if n == 'Swap':
		swap(comp)
	elif n in ('Ratio', 'Size', 'Width', 'Height', 'Fps'):
		apply(comp)
'''
u = make(textDAT, 'util', 0, 250)
setpar(u, 'language', 'python')
u.text = UTIL

# ---------------------------------------------------------------------------
# 3. Callbacks
# ---------------------------------------------------------------------------
PAREXEC = '''def onValueChange(par, prev):
	op('util').module.on_par(parent(), par)
	return

def onPulse(par):
	op('util').module.on_par(parent(), par)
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
pe = make(parameterexecuteDAT, 'parexec', 175, 250)
pe.text = PAREXEC
setpar(pe, 'language', 'python')
setpar(pe, 'op', '..')
setpar(pe, 'pars', 'Ratio Size Width Height Swap Fps')
setpar(pe, 'custom', True)
setpar(pe, 'builtin', False)
setpar(pe, 'valuechange', True)
setpar(pe, 'onpulse', True)
for n in ('expressionchange', 'exportchange', 'enablechange', 'modechange'):
	setpar(pe, n, False)

EXEC = '''def onStart():
	op('util').module.refresh(parent())
	return

def onCreate():
	op('util').module.refresh(parent())
	return

def onExit():
	return

def onFrameStart(frame):
	op('util').module.watch(parent())
	return

def onFrameEnd(frame):
	return
'''
ex = make(executeDAT, 'exec', 350, 250)
ex.text = EXEC
setpar(ex, 'language', 'python')
for n, v in (('start', True), ('create', True), ('exit', False), ('framestart', True), ('frameend', False)):
	setpar(ex, n, v)

# ---------------------------------------------------------------------------
# 4. Salida project (out3) y tile
# ---------------------------------------------------------------------------
cc = make(constantCHOP, 'const_project', 0, 0)
try:
	cc.seq.const.numBlocks = 4
except Exception as e:
	print('build1: AVISO, numBlocks de const_project:', e)
for i, n in enumerate(('width', 'height', 'aspect', 'fps')):
	setpar(cc, 'const%dname' % i, n)
nl = make(nullCHOP, 'null_project', 175, 0)
connect(nl, 0, cc)
o3 = make(outCHOP, 'out3', 350, 0)
setpar(o3, 'label', 'project')
connect(o3, 0, nl)

td_ = make(textDAT, 'tile_dat', 0, -250)
setpar(td_, 'language', 'text')
tt = make(textTOP, 'tile_text', 175, -250)
setpar(tt, 'dat', 'tile_dat')
setpar(tt, 'text', '')
setpar(tt, 'outputresolution', 'custom')
setpar(tt, 'resolutionw', 400)
setpar(tt, 'resolutionh', 200)
setpar(tt, 'format', 'rgba8fixed')
setpar(tt, 'fontsizex', 34)
setpar(tt, 'fontsizexunit', 'pixels')
setpar(tt, 'keepfontratio', True)
setpar(tt, 'alignx', 'center')
setpar(tt, 'aligny', 'center')
setpar(tt, 'borderspace1', 0)
setpar(tt, 'borderspace2', 0)
for n, v in (('fontcolorr', 0.8627), ('fontcolorg', 1.0), ('fontcolorb', 0.1804), ('fontalpha', 1.0),
			 ('bgcolorr', 0.0), ('bgcolorg', 0.0), ('bgcolorb', 0.0), ('bgalpha', 1.0)):
	setpar(tt, n, v)
nt = make(nullTOP, 'null_tile', 350, -250)
connect(nt, 0, tt)

comp.par.opviewer = './null_tile'
comp.showCustomOnly = True

# ---------------------------------------------------------------------------
# 5. Puesta en marcha (lee el proyecto; no lo modifica)
# ---------------------------------------------------------------------------
pe.cook(force=True)
u.module.refresh(comp)
print('build1: hecho')
