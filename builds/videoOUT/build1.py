# videoOUT — build1: NDI + Spout (fase 1)
# Ejecutar DENTRO del COMP (Text DAT build1 → Run Script). Idempotente; conserva los valores de los pars.
#
#   in1 → out1 (paso directo)
#   in1 → ndi_gate (Switch: Off = Constant vacío, no cocina) → ndi_size (Fit: Input / Half / Custom, con barras)
#       → ndi_alpha (GLSL: Opaque / Premultiplied / Straight) → ndi_send (NDI Out; audio de in2)
#   in1 → sp_gate → sp_size → sp_alpha → sp_send (Syphon Spout Out; en Windows es Spout)
#   ndi_info (Info CHOP del NDI Out: num_connected, skipped_frames)
#   state (Constant: ndi, spout, screen, receivers, skipped) → null_state → out2
#   led (Constant: estado de las 3 filas del tile) · tile_spec → tile_text → tile_led (GLSL) → null_tile
#   util (lógica) · parexec (pars → sync) · exec (onStart / onCreate → refresh; onFrameStart → watch)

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

def setexpr(o, name, expr):
	p = getattr(o.par, name, None)
	if p is None:
		print('build1: AVISO, {} no tiene par {}'.format(o.path, name))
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

def text(pg, name, label, default='', ro=False):
	p = pg.appendStr(name, label=label)[0]
	p.default = p.val = default
	p.readOnly = ro
	return p

# ---------------------------------------------------------------------------
# 1. Parámetros
# ---------------------------------------------------------------------------
PAGES = ('NDI', 'Spout', 'About')
saved = snapshot(PAGES)
for pg in list(comp.customPages):
	if pg.name in PAGES:
		pg.destroy()

ALPHA = (['opaque', 'premult', 'straight'], ['Opaque', 'Premultiplied', 'Straight'])
SIZE = (['input', 'half', 'custom'], ['Input', 'Half', 'Custom'])

pg = comp.appendCustomPage('NDI')
toggle(pg, 'Ndi', 'NDI', False)
text(pg, 'Ndiname', 'Name (empty = TD <module>)')
menu(pg, 'Ndialpha', 'Alpha', ALPHA[0], ALPHA[1], 'opaque')
menu(pg, 'Ndisize', 'Size', SIZE[0], SIZE[1], 'input')
p = num(pg, 'i', 'Ndiwidth', 'Custom Width', 1920, 16, 4096, (True, False), cmin=2)
p.enableExpr = "me.par.Ndisize == 'custom'"
p = num(pg, 'i', 'Ndiheight', 'Custom Height', 1080, 16, 4096, (True, False), cmin=2)
p.enableExpr = "me.par.Ndisize == 'custom'"
toggle(pg, 'Ndiaudio', 'Audio (in2)', True)
text(pg, 'Ndistate', 'State', 'Off', ro=True)

pg = comp.appendCustomPage('Spout')
toggle(pg, 'Spout', 'Spout', False)
text(pg, 'Spoutname', 'Name (empty = TD <module>)')
menu(pg, 'Spoutalpha', 'Alpha', ALPHA[0], ALPHA[1], 'opaque')
menu(pg, 'Spoutsize', 'Size', SIZE[0], SIZE[1], 'input')
p = num(pg, 'i', 'Spoutwidth', 'Custom Width', 1920, 16, 4096, (True, False), cmin=2)
p.enableExpr = "me.par.Spoutsize == 'custom'"
p = num(pg, 'i', 'Spoutheight', 'Custom Height', 1080, 16, 4096, (True, False), cmin=2)
p.enableExpr = "me.par.Spoutsize == 'custom'"
text(pg, 'Spoutstate', 'State', 'Off', ro=True)

pg = comp.appendCustomPage('About')
for name, label, val in (('Version', 'Version', VERSION),
						 ('Module', 'Module', 'videoOUT · Módulo 46 · OUT'),
						 ('Docs', 'Docs', 'docs/modulos/videoOUT_documentacion.md')):
	text(pg, name, label, val, ro=True)

restore(saved)
print('build1: parámetros OK')

# ---------------------------------------------------------------------------
# 2. Lógica (util). Sin comillas triples ni barras invertidas dentro.
# ---------------------------------------------------------------------------
UTIL = '''# videoOUT util — fase 1: NDI + Spout
STATE = {}
TILE_ROWS = []      # enganche de las fases siguientes: f(comp) -> (etiqueta, led, detalle); led -1 oculta la fila

def base_name(comp):
	return 'TD ' + comp.name

def ndi_name(comp):
	n = comp.par.Ndiname.eval().strip()
	return n if n else base_name(comp)

def spout_name(comp):
	n = comp.par.Spoutname.eval().strip()
	return n if n else base_name(comp)

def screen_on(comp):
	return 0

def ndi_stats(comp):
	# (receptores conectados, frames perdidos) del NDI Out; (0, 0) si está apagado
	if not comp.par.Ndi.eval():
		return 0, 0
	i = comp.op('ndi_info')
	try:
		return int(i['num_connected'].eval()), int(i['skipped_frames'].eval())
	except Exception:
		return 0, 0

def _set(p, v):
	if p.eval() != v:
		p.val = v

def _ro(p, v):
	if p.eval() != v:
		p.readOnly = False
		p.val = v
		p.readOnly = True

def rows(comp, rx):
	ndi_on = bool(comp.par.Ndi.eval())
	sp_on = bool(comp.par.Spout.eval())
	if ndi_on:
		ndi = ('NDI', 2 if rx == 0 else 1, ndi_name(comp) + ' ' + chr(183) + ' %d rx' % rx)
	else:
		ndi = ('NDI', 0, 'off')
	sp = ('SPOUT', 1, spout_name(comp)) if sp_on else ('SPOUT', 0, 'off')
	out = [ndi, sp]
	for f in TILE_ROWS:
		out.append(f(comp))
	return out

def sync(comp, rx=None, skipped=None):
	# refleja el estado en out2, el tile y los pars de solo lectura (solo escribe lo que cambia)
	if rx is None:
		rx, skipped = ndi_stats(comp)
	ndi_on = bool(comp.par.Ndi.eval())
	sp_on = bool(comp.par.Spout.eval())
	rate = float(project.cookRate)
	snd = comp.op('ndi_send')
	if snd is not None and abs(snd.par.fps.eval() - rate) > 1e-6:
		snd.par.fps = rate
	st = comp.op('state')
	for i, v in enumerate((1 if ndi_on else 0, 1 if sp_on else 0, screen_on(comp), rx, skipped)):
		_set(getattr(st.par, 'const%dvalue' % i), v)
	rs = rows(comp, rx)
	lc = comp.op('led')
	for i in range(3):
		_set(getattr(lc.par, 'const%dvalue' % i), rs[i][1] if i < len(rs) else -1)
	spec = []
	for k, (label, led, detail) in enumerate(rs[:3]):
		if led >= 0:
			y = 135 - 50 * k
			spec.append((46, y, label))
			spec.append((160, y, detail))
	d = comp.op('tile_spec')
	key = tuple(spec)
	s = STATE.setdefault(comp.path, {})
	if s.get('spec') != key:
		s['spec'] = key
		d.clear()
		d.appendRow(['x', 'y', 'text'])
		for x, y, t in spec:
			d.appendRow([str(x), str(y), t])
	if ndi_on:
		_ro(comp.par.Ndistate, 'Sending ' + chr(183) + ' ' + ('waiting for receivers' if rx == 0 else '%d receiver%s' % (rx, '' if rx == 1 else 's')))
	else:
		_ro(comp.par.Ndistate, 'Off')
	_ro(comp.par.Spoutstate, 'Sending' if sp_on else 'Off')
	s['key'] = (ndi_on, sp_on, rx, rate)
	s['skipped'] = skipped

def refresh(comp):
	sync(comp)

def watch(comp):
	rx, sk = ndi_stats(comp)
	s = STATE.get(comp.path) or {}
	key = (bool(comp.par.Ndi.eval()), bool(comp.par.Spout.eval()), rx, float(project.cookRate))
	if s.get('key') != key:
		sync(comp, rx, sk)
	elif sk != s.get('skipped'):
		_set(comp.op('state').par.const4value, sk)
		s['skipped'] = sk

def on_par(comp, par):
	sync(comp)
'''
u = make(textDAT, 'util', 0, -600)
u.par.language = 'python'
u.text = UTIL

PAREXEC = '''def onValueChange(par, prev):
	op('util').module.on_par(parent(), par)
	return

def onPulse(par):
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
pe = make(parameterexecuteDAT, 'parexec', 175, -600)
pe.par.language = 'python'
pe.text = PAREXEC
setpar(pe, 'op', '..')
setpar(pe, 'pars', 'Ndi Spout Ndiname Spoutname')
setpar(pe, 'custom', True)
setpar(pe, 'builtin', False)
setpar(pe, 'valuechange', True)
setpar(pe, 'onpulse', False)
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
ex = make(executeDAT, 'exec', 350, -600)
ex.par.language = 'python'
ex.text = EXEC
for n, v in (('start', True), ('create', True), ('exit', False), ('framestart', True), ('frameend', False)):
	setpar(ex, n, v)

# ---------------------------------------------------------------------------
# 3. Entradas y salida directa
# ---------------------------------------------------------------------------
P = 'parent().par.'
i1 = make(inTOP, 'in1', 0, 125)
i1.par.label = 'image'
i2 = make(inCHOP, 'in2', 0, -375)
i2.par.label = 'audio (NDI)'
o1 = make(outTOP, 'out1', 175, 375)
o1.par.label = 'image (thru)'
connect(o1, 0, i1)
em = make(constantTOP, 'empty', 175, 0)         # lo que ve una rama apagada: 16 × 16 transparente
setpar(em, 'outputresolution', 'custom')
setpar(em, 'resolutionw', 16)
setpar(em, 'resolutionh', 16)
for n in ('colorr', 'colorg', 'colorb', 'alpha'):
	setpar(em, n, 0)

# ---------------------------------------------------------------------------
# 4. Ramas NDI y Spout: gate → size → alpha → envío
# ---------------------------------------------------------------------------
ALPHA_GLSL = '''// videoOUT: alfa de lo que se envía. Entrada premultiplicada (como sale de los módulos de la librería).
//   Opaque: el color sobre negro, alfa 1 · Premultiplied: tal cual · Straight: alfa recta (rgb / a)
uniform vec4 uA;    // modo: 0 opaque, 1 premultiplied, 2 straight
out vec4 fragColor;
void main() {
	vec4 c = texture(sTD2DInputs[0], vUV.st);
	vec4 o = c;
	if (uA.x < 0.5) o = vec4(c.rgb, 1.0);
	else if (uA.x > 1.5) o = c.a > 1e-5 ? vec4(c.rgb / c.a, c.a) : vec4(0.0);
	fragColor = TDOutputSwizzle(o);
}
'''
ash = make(textDAT, 'alpha_shader', 700, 400)
ash.par.language = 'glsl'
ash.text = ALPHA_GLSL

def branch(prefix, y, pn, send_type):
	# pn = prefijo de los pars del COMP: 'Ndi' / 'Spout'
	g = make(switchTOP, prefix + '_gate', 350, y)
	connect(g, 0, i1)
	connect(g, 1, em)
	setexpr(g, 'index', '0 if ' + P + pn + '.eval() else 1')
	z = make(fitTOP, prefix + '_size', 525, y)
	connect(z, 0, g)
	setpar(z, 'fit', 'fitbest')
	setpar(z, 'format', 'rgba8fixed')
	setexpr(z, 'outputresolution', "{'input': 'useinput', 'half': 'half', 'custom': 'custom'}[" + P + pn + 'size.eval()]')
	setexpr(z, 'resolutionw', P + pn + 'width')
	setexpr(z, 'resolutionh', P + pn + 'height')
	a = make(glslTOP, prefix + '_alpha', 700, y)
	connect(a, 0, z)
	setpar(a, 'pixeldat', 'alpha_shader')
	setpar(a, 'format', 'rgba8fixed')
	a.seq.vec.numBlocks = 1
	setpar(a, 'vec0name', 'uA')
	setexpr(a, 'vec0valuex', "['opaque', 'premult', 'straight'].index(" + P + pn + 'alpha.eval())')
	s = make(send_type, prefix + '_send', 875, y)
	connect(s, 0, a)
	return a, s

na, ns = branch('ndi', 250, 'Ndi', ndioutTOP)
sa, ss = branch('sp', 0, 'Spout', syphonspoutoutTOP)
# el GLSL crea y acopla sus propios DATs aunque pixeldat apunte a otro: se borran los que no se usan
ash.dock = na
for g_ in (na, sa):
	for d in list(g_.docked):
		if d is not ash:
			d.destroy()
setpar(na, 'pixeldat', 'alpha_shader')
setpar(sa, 'pixeldat', 'alpha_shader')

setexpr(ns, 'active', P + 'Ndi.eval()')
setexpr(ns, 'name', "mod('util').ndi_name(parent())")
setexpr(ns, 'includealpha', P + "Ndialpha.eval() != 'opaque'")
setexpr(ns, 'audiochop', "'in2' if parent().par.Ndiaudio.eval() and op('in2').numChans > 0 else ''")
setpar(ns, 'lowperformancebehavior', 'skipframes')       # una red lenta no debe frenar el show
setexpr(ss, 'active', P + 'Spout.eval()')
setexpr(ss, 'sendername', "mod('util').spout_name(parent())")

ni = make(infoCHOP, 'ndi_info', 1050, 250)
setpar(ni, 'op', 'ndi_send')

# ---------------------------------------------------------------------------
# 5. Estado (out2) y tile
# ---------------------------------------------------------------------------
stc = make(constantCHOP, 'state', 350, -250)
try:
	stc.seq.const.numBlocks = 5
except Exception as e:
	print('build1: AVISO, numBlocks de state:', e)
for i, n in enumerate(('ndi', 'spout', 'screen', 'receivers', 'skipped')):
	setpar(stc, 'const%dname' % i, n)
ns2 = make(nullCHOP, 'null_state', 525, -250)
connect(ns2, 0, stc)
o2 = make(outCHOP, 'out2', 700, -250)
o2.par.label = 'state'
connect(o2, 0, ns2)

ledc = make(constantCHOP, 'led', 350, -400)       # estado de las 3 filas del tile: -1 oculta, 0 off, 1 enviando, 2 esperando
try:
	ledc.seq.const.numBlocks = 3
except Exception as e:
	print('build1: AVISO, numBlocks de led:', e)
for i in range(3):
	setpar(ledc, 'const%dname' % i, 'led%d' % i)
	setpar(ledc, 'const%dvalue' % i, -1)

LED = '''// videoOUT: tile. LEDs de las filas (apagado gris, enviando verde, esperando receptores ámbar) sobre el texto.
uniform vec4 uS;    // estado de las 3 filas: -1 sin fila, 0 apagado, 1 enviando, 2 esperando
out vec4 fragColor;
void main() {
	vec4 base = texture(sTD2DInputs[0], vUV.st);
	vec2 res = uTD2DInfos[0].res.zw;
	vec2 p = floor(vUV.st * res) + 0.5;
	vec3 c = base.rgb;
	float ys[3] = float[3](144.0, 94.0, 44.0);
	float st[3] = float[3](uS.x, uS.y, uS.z);
	for (int i = 0; i < 3; i++) {
		if (st[i] < -0.5) continue;
		float d = length(p - vec2(22.0, ys[i]));
		float ring = clamp(1.5 - abs(d - 8.0), 0.0, 1.0);
		float fill = clamp(8.0 - d, 0.0, 1.0);
		vec3 col = st[i] > 1.5 ? vec3(1.0, 0.68, 0.0) : (st[i] > 0.5 ? vec3(0.2, 0.85, 0.38) : vec3(0.42));
		c = mix(c, col, ring);
		if (st[i] > 0.5) c = mix(c, col, fill);
	}
	fragColor = TDOutputSwizzle(vec4(c, 1.0));
}
'''
spec = make(tableDAT, 'tile_spec', 1225, 250)
spec.clear()
spec.appendRow(['x', 'y', 'text'])
tt = make(textTOP, 'tile_text', 1400, 250)
setpar(tt, 'specdat', 'tile_spec')
setpar(tt, 'text', '')
setpar(tt, 'outputresolution', 'custom')
setpar(tt, 'resolutionw', 400)
setpar(tt, 'resolutionh', 200)
setpar(tt, 'format', 'rgba8fixed')
setpar(tt, 'fontsizex', 22)
setpar(tt, 'fontsizexunit', 'pixels')
setpar(tt, 'keepfontratio', True)
for n, v in (('fontcolorr', 0.8627), ('fontcolorg', 1.0), ('fontcolorb', 0.1804), ('fontalpha', 1.0),
			 ('bgcolorr', 0.0), ('bgcolorg', 0.0), ('bgcolorb', 0.0), ('bgalpha', 1.0)):
	setpar(tt, n, v)
tl = make(glslTOP, 'tile_led', 1575, 250)
connect(tl, 0, tt)
lsh = make(textDAT, 'tile_led_shader', 1575, 400)
lsh.par.language = 'glsl'
lsh.text = LED
lsh.dock = tl
setpar(tl, 'pixeldat', 'tile_led_shader')
setpar(tl, 'format', 'rgba8fixed')
tl.seq.vec.numBlocks = 1
setpar(tl, 'vec0name', 'uS')
for cn, i in zip('xyz', range(3)):
	setexpr(tl, 'vec0value' + cn, "op('led')['led%d']" % i)
for d in list(tl.docked):
	if d is not lsh:
		d.destroy()
nt = make(nullTOP, 'null_tile', 1750, 250)
connect(nt, 0, tl)

comp.par.opviewer = './null_tile'
comp.showCustomOnly = True

# ---------------------------------------------------------------------------
# 6. Puesta en marcha (lee el estado; no enciende nada)
# ---------------------------------------------------------------------------
comp.clearScriptErrors(recurse=True)
pe.cook(force=True)
u.module.STATE.pop(comp.path, None)
u.module.sync(comp)
print('build1: hecho')
