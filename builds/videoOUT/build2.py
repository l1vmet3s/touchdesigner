# videoOUT — build2: salida a pantalla (fase 2)
# Ejecutar DENTRO del COMP DESPUÉS de build1 (Text DAT build2 → Run Script). Idempotente; conserva los valores.
# Si se vuelve a ejecutar build1, hay que volver a ejecutar build2 (build1 rehace util, parexec y el tile).
#
#   Modos (Screenmode):
#     full    ventana sin bordes que cubre el monitor elegido; la imagen llena el monitor (Fit / Fill / Stretch / Native)
#     area    la misma ventana que cubre el monitor, pero la imagen se dibuja en un RECTÁNGULO (X, Y, Width, Height, en
#             px del monitor desde arriba-izquierda): para paneles cuya zona visible es menor que la que reporta Windows
#             (1024 × 384 en la esquina). Se recoloca EN DIRECTO (es un uniform del shader; no reabre la ventana)
#     window  ventana independiente de Width × Height en (X, Y) del monitor, con o sin bordes (al cambiar se reabre)
#
#   in1 → scr_gate (Switch: Off = vacío) → null_screen → scr_view (Container negro, sizefromwindow; dentro, in1 y scr_area)
#   → scr_win (Window COMP, píxeles nativos: dpiscaling = native)
#   scr_area (Container con la imagen de fondo, topfill = Fit): en full / window llena la ventana (hmode / vmode fill); en
#   area tiene el tamaño y la posición del rectángulo (la escribe util). La imagen se coloca con paneles, no con un TOP
#   del tamaño del monitor: con la licencia no comercial un TOP no pasa de 1280 px por lado (#236) y se estiraría.

comp = me.parent()
VERSION = '0.2.0'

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

def toggle(pg, name, label, default=False):
	p = pg.appendToggle(name, label=label)[0]
	p.default = p.val = default
	return p

# ---------------------------------------------------------------------------
# 1. Parámetros: página Screen (entre Spout y About)
# ---------------------------------------------------------------------------
saved = snapshot(('Screen',))
for pg in list(comp.customPages):
	if pg.name == 'Screen':
		pg.destroy()

pg = comp.appendCustomPage('Screen')
toggle(pg, 'Screen', 'Screen', False)
menu(pg, 'Screenmode', 'Mode', ['full', 'area', 'window'], ['Fullscreen', 'Area (rectangle on the display)', 'Window'], 'full')
p = pg.appendStrMenu('Screendisplay', label='Display')[0]
p.default = p.val = 'primary'                           # el menú (los monitores de la máquina) lo rellena util.sync_displays
menu(pg, 'Screenfit', 'Fit', ['best', 'outside', 'stretch', 'native'], ['Fit (bars)', 'Fill (crop)', 'Stretch', 'Native size'], 'best')
p = num(pg, 'i', 'Screenx', 'X (from left)', 0, -4096, 4096)
p.enableExpr = "me.par.Screenmode != 'full'"
p = num(pg, 'i', 'Screeny', 'Y (from top)', 0, -4096, 4096)
p.enableExpr = "me.par.Screenmode != 'full'"
p = num(pg, 'i', 'Screenwidth', 'Width', 1280, 16, 4096, (True, False), cmin=2)
p.enableExpr = "me.par.Screenmode != 'full'"
p = num(pg, 'i', 'Screenheight', 'Height', 720, 16, 4096, (True, False), cmin=2)
p.enableExpr = "me.par.Screenmode != 'full'"
p = pg.appendPulse('Screenmatch', label='Match Display')[0]
p = pg.appendPulse('Screenremember', label='Remember Window Position')[0]
p = toggle(pg, 'Screenborders', 'Window Borders', True)
p.enableExpr = "me.par.Screenmode == 'window'"
toggle(pg, 'Screentop', 'Always on Top', False)
menu(pg, 'Screencursor', 'Cursor', ['hidden', 'move', 'always'], ['Hidden', 'When moving', 'Always'], 'hidden')
menu(pg, 'Screenvsync', 'V-Sync', ['enabled', 'disabled'], ['Enabled', 'Disabled'], 'enabled')
p = pg.appendStr('Screenstate', label='State')[0]
p.default = p.val = 'Off'
p.readOnly = True
restore(saved)
try:
	comp.sortCustomPages('NDI', 'Spout', 'Screen', 'About')
except Exception as e:
	print('build2: AVISO, orden de páginas:', e)
p = comp.par.Version
p.readOnly = False
p.default = p.val = VERSION
p.readOnly = True
print('build2: parámetros OK')

# ---------------------------------------------------------------------------
# 2. util: se corta en la marca y se añade la fase 2 (re-ejecutable)
# ---------------------------------------------------------------------------
MARK = '# ---- fase 2 ----'
UTIL2 = '''
FITMAP = {'best': 'best', 'outside': 'outside', 'stretch': 'off', 'native': 'native'}      # Fit → TOP Fill del Container
CURSOR = {'hidden': 'nocursor', 'move': 'cursoronmove', 'always': 'alwaysvisible'}
SCREEN_PARS = ('Screen', 'Screenmode', 'Screendisplay', 'Screenfit', 'Screenx', 'Screeny', 'Screenwidth', 'Screenheight',
               'Screenborders', 'Screentop', 'Screencursor', 'Screenvsync')

def mon_label(m):
	return 'Display %d %s %s%s' % (m.index + 1, chr(183), m.description, ' (primary)' if m.isPrimary else '')

def mon_sig():
	return tuple((m.index, m.left, m.top, m.width, m.height, m.isPrimary, m.description) for m in monitors)

def sync_displays(comp):
	# Display: Primary + los monitores de la máquina (por su etiqueta; un monitor que no está no se sustituye por otro)
	labels = [mon_label(m) for m in monitors]
	names = ['primary'] + labels
	cur = comp.par.Screendisplay
	if list(cur.menuNames) != names:
		cur.menuNames = names
		cur.menuLabels = ['Primary display'] + labels

def resolve(comp):
	v = comp.par.Screendisplay.eval()
	for m in monitors:
		if v == 'primary':
			if m.isPrimary:
				return m
		elif v == mon_label(m):
			return m
	return None

def screen_cfg(comp, m):
	# (lienzo ancho, alto, rectángulo (x, y, w, h) desde arriba-izquierda) del modo actual
	mode = comp.par.Screenmode.eval()
	x, y = int(comp.par.Screenx.eval()), int(comp.par.Screeny.eval())
	w, h = max(2, int(comp.par.Screenwidth.eval())), max(2, int(comp.par.Screenheight.eval()))
	dw, dh = (m.width, m.height) if m is not None else (1920, 1080)
	if mode == 'window':
		return w, h, (0, 0, w, h)
	if mode == 'area':
		return dw, dh, (x, y, w, h)
	return dw, dh, (0, 0, dw, dh)

def _setp(o, name, v):
	p = getattr(o.par, name)
	if p.eval() != v:
		p.val = v

def write_cfg(comp, m):
	# scr_area: en area, el rectángulo (y se cuenta desde abajo en los paneles); en full / window llena la ventana
	ar = comp.op('scr_view').op('scr_area')
	cw, ch, r = screen_cfg(comp, m)
	if comp.par.Screenmode.eval() == 'area':
		_setp(ar, 'hmode', 'fixed')
		_setp(ar, 'vmode', 'fixed')
		_setp(ar, 'x', r[0])
		_setp(ar, 'y', ch - r[1] - r[3])
		_setp(ar, 'w', r[2])
		_setp(ar, 'h', r[3])
	else:
		_setp(ar, 'hmode', 'fill')
		_setp(ar, 'vmode', 'fill')
	_setp(ar, 'topfill', FITMAP[comp.par.Screenfit.eval()])

def win_params(comp, m):
	# parámetros del Window COMP: en full / area la ventana cubre el monitor (fill); en window, su tamaño y posición
	mode = comp.par.Screenmode.eval()
	p = {'display': m.index, 'borders': False, 'size': 'fill', 'winoffsetx': 0, 'winoffsety': 0}
	if mode == 'window':
		w, h = max(2, int(comp.par.Screenwidth.eval())), max(2, int(comp.par.Screenheight.eval()))
		p.update({'borders': bool(comp.par.Screenborders.eval()), 'size': 'custom', 'winw': w, 'winh': h,
		          'winoffsetx': int(comp.par.Screenx.eval()), 'winoffsety': -int(comp.par.Screeny.eval())})
	p.update({'alwaysontop': bool(comp.par.Screentop.eval()), 'cursorvisible': CURSOR[comp.par.Screencursor.eval()],
	          'vsyncmode': comp.par.Screenvsync.eval()})
	return p

def apply_win(comp, params):
	win = comp.op('scr_win')
	win.par.title = 'TD ' + comp.name
	win.par.justifyoffsetto = 'specifydisplay'
	win.par.justifyh = 'left'
	win.par.justifyv = 'top'
	win.par.dpiscaling = 'native'          # px reales (con usedpiscale una ventana de 1024 px a 125 % mide 1280)
	win.par.closeescape = False
	win.par.allowminimize = False
	win.par.bordersinsize = False
	for k, v in params.items():
		setattr(win.par, k, v)

def screen_apply(comp):
	s = STATE.setdefault(comp.path, {})
	want = bool(comp.par.Screen.eval())
	win = comp.op('scr_win')
	m = resolve(comp)
	write_cfg(comp, m)
	if not want or m is None:
		s['tok'] = s.get('tok', 0) + 1          # cancela una apertura pendiente
		s['pending'] = False
		s['was_open'] = False
		s.pop('cfg', None)
		if win.isOpen:
			win.par.winclose.pulse()
		return
	params = win_params(comp, m)
	sig = tuple(sorted(params.items())) + (m.index, m.left, m.top, m.width, m.height)
	if win.isOpen and s.get('cfg') == sig:
		return                                   # nada estructural: area / Fit / X Y se mueven por uniforms, sin reabrir
	s['cfg'] = sig
	s['tok'] = s.get('tok', 0) + 1
	s['pending'] = True
	s['was_open'] = False
	delay = 1
	if win.isOpen:
		win.par.winclose.pulse()
		delay = 3
	apply_win(comp, params)
	run("op('" + comp.path + "').op('util').module.do_open('" + comp.path + "', " + str(s['tok']) + ")", delayFrames=delay)

def do_open(path, tok):
	comp = op(path)
	if comp is None:
		return
	s = STATE.setdefault(comp.path, {})
	if s.get('tok') != tok or not comp.par.Screen.eval():
		return
	win = comp.op('scr_win')
	if not win.isOpen:
		win.par.winopen.pulse()
	s['pending'] = False

def screen_open(comp):
	win = comp.op('scr_win')
	return bool(win is not None and win.isOpen)

def match_display(comp):
	m = resolve(comp)
	if m is None:
		return
	comp.par.Screenx = 0
	comp.par.Screeny = 0
	comp.par.Screenwidth = m.width
	comp.par.Screenheight = m.height

def remember(comp):
	# Remember Window Position: lee dónde está la ventana (la haya movido o redimensionado el usuario) y lo guarda en X, Y, Width, Height
	win = comp.op('scr_win')
	m = resolve(comp)
	if comp.par.Screenmode.eval() != 'window' or m is None or not win.isOpen:
		return
	x = win.x - m.left                          # X, Y: esquina del borde exterior (como se coloca al abrir)
	y = (m.top + 1) - win.y - win.height
	comp.par.Screenx = x
	comp.par.Screeny = y
	comp.par.Screenwidth = win.contentWidth
	comp.par.Screenheight = win.contentHeight
	s = STATE.setdefault(comp.path, {})
	params = win_params(comp, m)
	s['cfg'] = tuple(sorted(params.items())) + (m.index, m.left, m.top, m.width, m.height)    # no reabrir por haberlo guardado

def screen_status(comp):
	if not comp.par.Screen.eval():
		return 'Off'
	m = resolve(comp)
	if m is None:
		return 'Waiting for display (' + comp.par.Screendisplay.eval() + ')'
	if not screen_open(comp):
		return 'Opening ' + chr(183) + ' Display %d' % (m.index + 1)
	cw, ch, r = screen_cfg(comp, m)
	mode = comp.par.Screenmode.eval()
	t = 'Open ' + chr(183) + ' Display %d (%d x %d)' % (m.index + 1, m.width, m.height)
	if mode == 'full':
		return t + ' ' + chr(183) + ' fullscreen'
	if mode == 'area':
		return t + ' ' + chr(183) + ' area %d x %d at %d, %d' % (r[2], r[3], r[0], r[1])
	return t + ' ' + chr(183) + ' window %d x %d' % (cw, ch)

def screen_row(comp):
	if not comp.par.Screen.eval():
		return ('SCREEN', 0, 'off')
	m = resolve(comp)
	if m is None:
		return ('SCREEN', 2, 'waiting display')
	if not screen_open(comp):
		return ('SCREEN', 2, 'opening')
	cw, ch, r = screen_cfg(comp, m)
	mode = comp.par.Screenmode.eval()
	if mode == 'full':
		return ('SCREEN', 1, 'D%d full' % (m.index + 1))
	if mode == 'area':
		return ('SCREEN', 1, 'D%d area %dx%d' % (m.index + 1, r[2], r[3]))
	return ('SCREEN', 1, 'D%d win %dx%d' % (m.index + 1, cw, ch))

def screen_on(comp):
	return 1 if screen_open(comp) else 0

TILE_ROWS[:] = [screen_row]
_on_par_b1 = on_par
_refresh_b1 = refresh
_watch_b1 = watch
_sync_b1 = sync

def sync(comp, rx=None, skipped=None):
	_sync_b1(comp, rx, skipped)
	_ro(comp.par.Screenstate, screen_status(comp))

def on_par(comp, par):
	n = par.name
	if n in SCREEN_PARS:
		screen_apply(comp)
		sync(comp)
	elif n == 'Screenmatch':
		match_display(comp)
	elif n == 'Screenremember':
		remember(comp)
	else:
		_on_par_b1(comp, par)

def refresh(comp):
	sync_displays(comp)
	screen_apply(comp)
	_refresh_b1(comp)

def watch(comp):
	_watch_b1(comp)
	s = STATE.setdefault(comp.path, {})
	s['n'] = s.get('n', 0) + 1
	opened = screen_open(comp)
	want = bool(comp.par.Screen.eval())
	if want and opened:
		s['was_open'] = True
	elif want and s.get('was_open') and not s.get('pending'):
		s['was_open'] = False                    # la ventana se cerró desde fuera (Alt + F4...): el interruptor se apaga
		comp.par.Screen = False
	if s['n'] % 15 == 0:
		sig = mon_sig()
		if sig != s.get('mons'):
			s['mons'] = sig
			sync_displays(comp)
			screen_apply(comp)                   # un monitor que aparece abre la ventana; uno que desaparece la cierra
			sync(comp)
	if opened != s.get('open'):
		s['open'] = opened
		sync(comp)
'''
u = comp.op('util')
t = u.text
i = t.find(MARK)
if i >= 0:
	t = t[:i]
u.text = t.rstrip(chr(10)) + chr(10) + chr(10) + MARK + chr(10) + UTIL2

# parexec: ahora también los pares de Screen y los pulsos (Match Display, Remember Window Position)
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
pe = comp.op('parexec')
pe.text = PAREXEC
setpar(pe, 'pars', 'Ndi Spout Ndiname Spoutname Screen Screenmode Screendisplay Screenfit Screenx Screeny Screenwidth Screenheight '
                   'Screenmatch Screenremember Screenborders Screentop Screencursor Screenvsync')
setpar(pe, 'onpulse', True)

# ---------------------------------------------------------------------------
# 3. Cadena de la pantalla
# ---------------------------------------------------------------------------
for old in ('scr_canvas', 'scr_cfg', 'scr_shader'):          # restos de una versión anterior (lienzo GLSL)
	o_ = comp.op(old)
	if o_ is not None:
		if o_.isDAT:
			o_.dock = None
		o_.destroy()
i1 = comp.op('in1')
em = comp.op('empty')
g = make(switchTOP, 'scr_gate', 350, -750)
connect(g, 0, i1)
connect(g, 1, em)
setexpr(g, 'index', '0 if parent().par.Screen.eval() else 1')
ns = make(nullTOP, 'null_screen', 525, -750)
connect(ns, 0, g)
vw = make(containerCOMP, 'scr_view', 700, -750)
for n_, v_ in (('bgcolorr', 0.0), ('bgcolorg', 0.0), ('bgcolorb', 0.0), ('bgalpha', 1.0)):
	setpar(vw, n_, v_)
setpar(vw, 'sizefromwindow', True)
setpar(vw, 'top', '')                  # el fondo del Container exterior es negro liso (una versión anterior tenía aquí la imagen)
vi = vw.op('in1') or vw.create(inTOP, 'in1')                  # la imagen entra al Container por su conector
connect(vw, 0, ns)
ar = vw.op('scr_area') or vw.create(containerCOMP, 'scr_area')
setpar(ar, 'top', 'in1')
setpar(ar, 'topfill', 'best')
setpar(ar, 'hmode', 'fill')
setpar(ar, 'vmode', 'fill')
wn = make(windowCOMP, 'scr_win', 875, -750)
setpar(wn, 'winop', 'scr_view')
setpar(wn, 'closeescape', False)
setpar(wn, 'dpiscaling', 'native')

# ---------------------------------------------------------------------------
# 4. Puesta en marcha (lee el estado; no abre nada)
# ---------------------------------------------------------------------------
comp.clearScriptErrors(recurse=True)
comp.op('parexec').cook(force=True)
u.module.STATE.pop(comp.path, None)
u.module.sync_displays(comp)
u.module.sync(comp)
print('build2: hecho')
