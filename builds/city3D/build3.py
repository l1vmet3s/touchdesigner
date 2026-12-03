# city3D — build3: noche (fase 3). Ejecutar DENTRO del COMP DESPUÉS de build1 y build2 (orden build1 → build2 →
# build3; re-ejecutar uno obliga a re-ejecutar los siguientes: build3 parchea el shader de build2 y los uniforms de
# las aristas de build1). Idempotente; conserva el panel.
#
#   Style = Night: muros oscuros, líneas tenues y solo las ventanas encendidas. Cada unidad (ventana, planta o
#   edificio entero: Group) tiene un rango 0..1 (al azar, de abajo arriba, de arriba abajo, desde el centro o en
#   barrido, con Jitter) y Coverage decide cuántas están encendidas, con un borde suave (Fade) como el Coverage de
#   shape3D: 0 = ninguna, 1 = todas. Sin estado: todo en el shader.
#   Change (Beat): cada Every beats se sortean otras (semilla = nº de paso, con Stagger por unidad) y las de antes
#   se funden con las nuevas en Change Fade beats. Reloj común de la librería (libclock) con Sync = Timeline.
#   Flicker: algunas unidades (Chance) parpadean como una tele a Flicker Rate Hz. Cálidas / frías (Cool Mix) y
#   brillo variable por unidad. Glow: un halo (blur a media resolución sumado) solo en Night.
#   Los relojes solo se leen con la opción que los usa activa: con Night quieto el shader no cocina cada frame.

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

def make(optype, name, x, y, parent=None):
	host = parent or comp
	o = host.op(name)
	if o is not None and o.OPType != optype.__name__:
		o.destroy()
		o = None
	if o is None:
		o = host.create(optype, name)
	o.nodeX, o.nodeY = x, y
	return o

def connect(dst, idx, src):
	ic = dst.inputConnectors[idx]
	cur = ic.connections[0].owner if ic.connections else None
	if cur is None or cur.path != src.path:
		ic.disconnect()
		ic.connect(src)

def snapshot(pages):
	saved = {}
	for pg in comp.customPages:
		if pg.name in pages:
			for p in pg.pars:
				if p.readOnly or p.style in ('Pulse', 'Momentary'):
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
			elif p.isMenu:
				p.val = str(val)
			else:
				p.val = val
		except Exception as e:
			print('restore: AVISO', name, e)

for need in ('util', 'fill_mat', 'fill_mat_pixel', 'edges_mat', 'render1', 'null_out'):
	assert comp.op(need) is not None, 'build3: falta %s (ejecutar antes build1 y build2)' % need
assert 'uPal5' in comp.op('fill_mat_pixel').text, 'build3: el shader no es el de build2 (ejecutar antes build2)'

# ---------------------------------------------------------------------------
# 1. Parámetros
# ---------------------------------------------------------------------------
PAGES = ('Night', 'Time')
saved = snapshot(PAGES)
for pg in list(comp.customPages):
	if pg.name in PAGES:
		pg.destroy()

FREE = (False, False)

def num(page, name, label, default, lo, hi, clamp=(True, False)):
	p = page.appendFloat(name, label=label)[0]
	p.default = p.val = default
	p.normMin, p.normMax = lo, hi
	p.clampMin, p.clampMax = clamp
	if clamp[0]:
		p.min = lo
	if clamp[1]:
		p.max = hi
	return p

def pmenu(page, name, label, names, labels, default):
	p = page.appendMenu(name, label=label)[0]
	p.menuNames, p.menuLabels = names, labels
	p.default = p.val = default
	return p

def rgba(page, name, label, vals):
	for sub, v in zip(page.appendRGBA(name, label=label), vals):
		sub.default = sub.val = v

def rgb(page, name, label, vals):
	for sub, v in zip(page.appendRGB(name, label=label), vals):
		sub.default = sub.val = v

ORDERS = ['random', 'bottomup', 'topdown', 'center', 'sweep']
GROUPS = ['window', 'floor', 'building']
EVERY = ['0.25', '0.5', '1', '2', '4', '8', '16', '32']
CHANGES = ['off', 'beat', 'hit']          # Audio Hit: build4 (sin audio, por beats)
pg = comp.appendCustomPage('Night')
num(pg, 'Coverage', 'Coverage (lit windows)', 0.45, 0.0, 1.0, (True, True))
num(pg, 'Litfade', 'Coverage Softness', 0.15, 0.0, 1.0, (True, True))
pmenu(pg, 'Litorder', 'Order', ORDERS, ['Random', 'Bottom Up', 'Top Down', 'From Center', 'Sweep (left → right)'], 'random')
num(pg, 'Litjitter', 'Order Jitter', 0.3, 0.0, 1.0, (True, True))
pmenu(pg, 'Litgroup', 'Group', GROUPS, ['Window', 'Whole Floor', 'Whole Building'], 'window')
pmenu(pg, 'Litchange', 'Change', CHANGES, ['Off', 'Every N Beats', 'Audio Hit'], 'off')
pmenu(pg, 'Litevery', 'Change Every (beats)', EVERY, ['1/4', '1/2', '1', '2', '4', '8', '16', '32'], '4')
p = pg.appendInt('Lithits', label='Change Every N Hits')[0]
p.default = p.val = 1
p.normMin, p.normMax, p.clampMin, p.min = 1, 16, True, 1
p.enableExpr = "me.par.Litchange == 'hit'"
num(pg, 'Litchangeamount', 'Change Amount (buildings per change)', 0.25, 0.0, 1.0, (True, True))
num(pg, 'Litstagger', 'Change Stagger', 0.5, 0.0, 1.0, (True, True))
num(pg, 'Litchangefade', 'Change Fade (beats)', 1.0, 0.0, 8.0)
num(pg, 'Flicker', 'Flicker Chance', 0.06, 0.0, 1.0, (True, True))
num(pg, 'Flickerrate', 'Flicker Rate (Hz)', 6.0, 0.5, 20.0)
rgb(pg, 'Warmcolor', 'Warm Light', (1.0, 0.78, 0.42))
rgb(pg, 'Coolcolor', 'Cool Light', (0.68, 0.86, 1.0))
num(pg, 'Coolmix', 'Cool Mix', 0.25, 0.0, 1.0, (True, True))
num(pg, 'Brightvar', 'Brightness Variation', 0.35, 0.0, 1.0, (True, True))
rgb(pg, 'Nightwall', 'Wall Color', (0.035, 0.035, 0.05))
rgb(pg, 'Unlitcolor', 'Unlit Window', (0.075, 0.08, 0.1))
rgba(pg, 'Nightline', 'Line Color', (0.3, 0.3, 0.36, 0.4))
num(pg, 'Glow', 'Glow', 1.0, 0.0, 2.0)
num(pg, 'Glowsize', 'Glow Size (px)', 12.0, 1.0, 60.0)
comp.par.Litjitter.enableExpr = "me.par.Litorder != 'random'"
for n in ('Litevery', 'Litstagger'):
	comp.par[n].enableExpr = "me.par.Litchange == 'beat'"
comp.par.Litchangefade.enableExpr = "me.par.Litchange != 'off'"
comp.par.Litchangeamount.enableExpr = "me.par.Litchange != 'off'"
comp.par.Flickerrate.enableExpr = 'me.par.Flicker > 0'
comp.par.Glowsize.enableExpr = 'me.par.Glow > 0'

pg = comp.appendCustomPage('Time')
pmenu(pg, 'Sync', 'Tempo Sync', ['timeline', 'manual', 'free'], ['Timeline Tempo', 'Manual BPM', 'Free (1 beat = 1 s)'], 'timeline')
p = num(pg, 'Bpm', 'Manual BPM', 120.0, 40.0, 200.0)
p.enableExpr = "me.par.Sync == 'manual'"
pg.appendPulse('Resync', label='Resync (Timeline: all modules)')
restore(saved)

# ---------------------------------------------------------------------------
# 2. Reloj común (libclock) y relojes
# ---------------------------------------------------------------------------
LIBCLOCK = '''# libclock: reloj común de la librería para Sync = Timeline.
# Un solo contador de beats en op('/').storage['lib_clock'] = {'frame', 'beats'}: lo avanza el
# primer módulo que lo lee en cada frame (beats += frames / cookRate × tempo / 60) y todos los
# módulos en Timeline leen el mismo valor → sus golpes coinciden. Integra el tempo: no salta al
# cambiarlo (beats = absTime × tempo saltaba 16,8 beats con +0,1 BPM tras horas abiertas).
# Se inserta en cada módulo con tools/splice_module.py (bloque LIBCLOCK); fuente: este archivo.
import math

BAR = 16.0         # Resync global: la fase 0 cae en un múltiplo de 16 beats (sirve a cualquier Every)


def tempo():
	t = op('/local/time')
	try:
		return float(t.par.tempo.eval())
	except Exception:
		return 120.0


def beats():
	"""Beats del reloj común. Lee absTime.frame siempre: la expresión que lo use se recalcula cada frame."""
	f = absTime.frame
	root = op('/')
	st = root.fetch('lib_clock', None, search=False)
	bpm = tempo()
	if not isinstance(st, dict) or 'frame' not in st or 'beats' not in st:
		st = {'frame': f, 'beats': 0.0}  # desde 0: los CHOPs guardan float32 (a 23 000 beats, pasos de 0,002)
	elif st['frame'] != f:
		df = f - st['frame']
		if df < 0 or df > 600:                   # reinicio del proyecto o salto raro: un frame
			df = 1
		st['beats'] += df / max(project.cookRate, 1.0) * bpm / 60.0
		st['frame'] = f
	root.store('lib_clock', st)
	return st['beats']


def held(comp, running):
	"""Para un Constant CHOP 'beat_lib': el reloj común mientras el módulo corre; con la animación
	parada (Animate / Play off) se queda en el último valor (guardado en el storage del módulo)."""
	if running:
		b = beats()
		comp.store('lib_hold', b)
		return b
	return comp.fetch('lib_hold', 0.0, search=False)


def resync():
	"""Fase 0 AHORA para todos los módulos en Timeline (salta al siguiente múltiplo de BAR)."""
	b = beats()
	st = op('/').fetch('lib_clock', None, search=False)
	st['beats'] = (math.floor(b / BAR) + 1.0) * BAR
	op('/').store('lib_clock', st)
'''
lcd = make(textDAT, 'libclock', 1000, 600)
lcd.par.language = 'python'
lcd.text = LIBCLOCK

MARK = '# ---- fase 3: noche ----'
UTIL3 = MARK + '''
def night(comp):
	return comp.par.Style.eval() == 'night'


def rate(comp):
	"""Beats por segundo del reloj propio (Manual / Free; Timeline usa libclock)."""
	mode = comp.par.Sync.eval()
	if mode == 'manual':
		return max(float(comp.par.Bpm.eval()), 1.0) / 60.0
	if mode == 'free':
		return 1.0
	t = op('/local/time')
	try:
		return float(t.par.tempo.eval()) / 60.0
	except Exception:
		return 2.0


def night_change(comp):
	return night(comp) and comp.par.Litchange.eval() != 'off'


def clock_on(comp):
	"""¿Hace falta el reloj de beats? (build4 lo amplía con Grow / Reroll)."""
	return night(comp) and comp.par.Litchange.eval() == 'beat'


def lit_stagger(comp):
	return float(comp.par.Litstagger.eval()) if night(comp) and comp.par.Litchange.eval() == 'beat' else 0.0


def change_pos(comp):
	"""Beats / Every (solo con Change activo: si no, 0 y el shader no depende del reloj)."""
	if not (night(comp) and comp.par.Litchange.eval() == 'beat'):
		return 0.0
	n = comp.op('null_beats')
	b = float(n[0].eval()) if n is not None and n.numChans else 0.0
	return b / max(float(comp.par.Litevery.eval()), 1e-3)


def change_fade(comp):
	return float(comp.par.Litchangefade.eval()) / max(float(comp.par.Litevery.eval()), 1e-3)


def flicker_t(comp):
	if not night(comp) or comp.par.Flicker.eval() <= 0.0:
		return 0.0
	n = comp.op('null_time')
	t = float(n[0].eval()) if n is not None and n.numChans else 0.0
	return t * float(comp.par.Flickerrate.eval())


def city_half(comp):
	x0, x1, z0, z1 = layout(comp)['bbox']
	return max(x1 - x0, z1 - z0) * 0.5


def line_col(comp, i):
	"""Color de línea (Night: el tenue de la página Night)."""
	n = 'Nightline' if night(comp) else 'Linecolor'
	pp = comp.par
	return pp[n + 'rgba'[i]].eval()


def glow_on(comp):
	return 1 if night(comp) and comp.par.Glow.eval() > 0.0 else 0
'''
ut = comp.op('util')
t = ut.text
if MARK in t:                                              # solo su sección y en su sitio (#497): las de las fases
	i_ = t.index(MARK)                                     # siguientes la envuelven y deben seguir detrás
	j_ = t.find(chr(10) + '# ---- fase ', i_ + len(MARK))
	ut.text = t[:i_] + UTIL3.rstrip() + chr(10) * 3 + (t[j_ + 1:] if j_ >= 0 else '')
else:
	ut.text = t.rstrip() + chr(10) * 3 + UTIL3
U = "op('util').module."
P = 'parent().par.'

# beats: Speed CHOP (Manual / Free) o el reloj común (Timeline) → null_beats; segundos → null_time (Flicker)
br = make(constantCHOP, 'beat_rate', 1000, -300)
setpar(br, 'const0name', 'rate')
setexpr(br, 'const0value', "%srate(parent()) if %sclock_on(parent()) else 0.0" % (U, U))
bs = make(speedCHOP, 'beat_speed', 1175, -300)
connect(bs, 0, br)
bl = make(constantCHOP, 'beat_lib', 1175, -425)
setpar(bl, 'const0name', 'rate')
setexpr(bl, 'const0value', "op('libclock').module.held(parent(), %sclock_on(parent()))" % U)
bw = make(switchCHOP, 'beat_src', 1350, -300)
connect(bw, 0, bs)
connect(bw, 1, bl)
setexpr(bw, 'index', "1 if parent().par.Sync.eval() == 'timeline' else 0")
nb = make(nullCHOP, 'null_beats', 1525, -300)
connect(nb, 0, bw)
setpar(nb, 'cooktype', 'always')                            # lo leen uniforms (#357)
tr = make(constantCHOP, 'time_rate', 1000, -550)
setpar(tr, 'const0name', 'seconds')
setexpr(tr, 'const0value', "1.0 if %snight(parent()) and parent().par.Flicker.eval() > 0 else 0.0" % U)
tsp = make(speedCHOP, 'time_speed', 1175, -550)
connect(tsp, 0, tr)
setpar(tsp, 'limittype', 'loop')
setpar(tsp, 'min', 0.0)
setpar(tsp, 'max', 3600.0)                                  # envuelto: precisión de float32
nt = make(nullCHOP, 'null_time', 1350, -550)
connect(nt, 0, tsp)
setpar(nt, 'cooktype', 'always')

pe = make(parameterexecuteDAT, 'param_exec', 1000, 400)
setpar(pe, 'op', '..')
setpar(pe, 'pars', 'Resync')
setpar(pe, 'onpulse', True)
setpar(pe, 'valuechange', False)
pe.text = '''def onPulse(par):
	if par.name == 'Resync':
		if parent().par.Sync.eval() == 'timeline':
			op('libclock').module.resync()
		else:
			op('beat_speed').par.resetpulse.pulse()
	return

def onValueChange(par, prev):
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

# ---------------------------------------------------------------------------
# 3. Parche del shader del relleno (sobre el texto de build2; marca para no repetirlo)
# ---------------------------------------------------------------------------
NMARK = '// ---- noche (fase 3) ----'
fp = comp.op('fill_mat_pixel')
s = fp.text
if NMARK not in s:
	def rep(a, b):
		global s
		assert s.count(a) == 1, 'build3: no encuentro en el shader: %r' % a[:60]
		s = s.replace(a, b)
	rep('uniform vec4 uPal5;\n', '''uniform vec4 uPal5;
''' + NMARK + '''
uniform vec4 uNight;    // x = —, y = Coverage, z = Softness, w = Order (0 random, 1 abajo-arriba, 2 arriba-abajo, 3 centro, 4 barrido)
uniform vec4 uNight2;   // x = Group (0 ventana, 1 planta, 2 edificio), y = Jitter, z = beats / Every, w = Stagger
uniform vec4 uNight3;   // x = Change Fade (en pasos), y = Change on, z = Flicker Chance, w = tiempo × Flicker Rate
uniform vec4 uNight4;   // x = Cool Mix, y = Brightness Variation, z = media ciudad (m), w = Max Floors
uniform vec4 uNight5;   // x = Change Amount (parte de los edificios que cambia en cada cambio)
uniform vec4 uNWarm;
uniform vec4 uNCool;
uniform vec4 uNWall;
uniform vec4 uNUnlit;
''')
	rep('	float glass = 0.0, feat = 0.0, lines = 0.0;\n', '	float glass = 0.0, feat = 0.0, lines = 0.0;\n	float wCell = 0.0, wFloor = 0.0;                         // unidad de la ventana (noche)\n')
	rep('		float fl = floor(fy);\n', '		float fl = floor(fy);\n		wCell = cell;\n		wFloor = fl;\n')
	rep('	// ---- color según el estilo ----\n	vec4 c;\n	if (style == 2)', '''	// ---- color según el estilo ----
	vec4 c;
	if (style == 4)                                          // Night: solo las ventanas encendidas
	{
		vec3 ctr = (vLo + vHi) * 0.5;
		float face = alongZ ? (N.x > 0.0 ? 1.0 : 2.0) : (N.z > 0.0 ? 3.0 : 4.0);
		float vkey = mod(floor(abs(vLo.x) * 7.0 + abs(vLo.z) * 13.0), 65536.0);
		int grp = int(uNight2.x + 0.5);
		uint u = Hash(uint(vBid + 1.0) * 2654435761u);
		if (grp <= 1) u = Hash(u ^ uint(wFloor + 1.0) * 40503u);
		if (grp == 0) u = Hash(u ^ uint(face) * 9973u ^ uint(vkey) * 7919u ^ uint(wCell + 4096.0) * 104729u);
		int ord = int(uNight.w + 0.5);
		float mf = max(uNight4.w, 1.0), hc = max(uNight4.z, 1.0);
		float key = ord == 1 ? wFloor / mf : ord == 2 ? 1.0 - wFloor / mf
			: ord == 3 ? clamp(length(ctr.xz) / hc, 0.0, 1.0) : ord == 4 ? clamp(ctr.x / hc * 0.5 + 0.5, 0.0, 1.0) : 0.0;
		float jit = ord == 0 ? 1.0 : uNight2.y;
		float E = max(uNight.z, 0.002);
		// Change: en cada cambio solo cambia una parte de los edificios (Change Amount); cada uno busca su último
		// cambio (y el anterior) entre los 24 pasos previos: sin estado, los demás conservan sus ventanas
		uint ub = Hash(uint(vBid + 1.0) * 2654435761u);
		float B = uNight2.z + uNight2.w * NRand(ub, 9.0);
		float st = floor(B);
		float sc = -1.0, sp = -1.0;
		if (uNight3.y > 0.5)
		{
			for (int k = 0; k < 24; k++)
			{
				float s_ = st - float(k);
				if (uNight5.x >= 0.999 || NRand(ub, 50.0 + s_) < uNight5.x)
				{
					if (sc < -0.5) sc = s_;
					else { sp = s_; break; }
				}
			}
		}
		float seedC = sc < -0.5 ? 3.0 : 10.0 + sc;
		float seedP = sp < -0.5 ? 3.0 : 10.0 + sp;
		float lit = clamp((uNight.y * (1.0 + E) - mix(key, NRand(u, seedC), jit)) / E, 0.0, 1.0);
		if (uNight3.y > 0.5 && sc == st)                     // las de antes se funden con las nuevas
		{
			float l0 = clamp((uNight.y * (1.0 + E) - mix(key, NRand(u, seedP), jit)) / E, 0.0, 1.0);
			lit = mix(l0, lit, clamp(fract(B) / max(uNight3.x, 1e-3), 0.0, 1.0));
		}
		if (NRand(u, 21.0) < uNight3.z)                      // Flicker: ruido de valor a Flicker Rate
		{
			float tt = uNight3.w + NRand(u, 22.0) * 100.0;
			float i0 = floor(tt);
			float nz = mix(NRand(u, 30.0 + i0), NRand(u, 31.0 + i0), smoothstep(0.0, 1.0, fract(tt)));
			lit *= mix(0.2, 1.0, nz);
		}
		vec3 lc = NRand(u, 41.0) < uNight4.x ? uNCool.rgb : uNWarm.rgb;
		lc *= 1.0 - uNight4.y * NRand(u, 42.0);
		vec3 col = kind > 0.5 && kind < 1.5 ? uNWall.rgb * 0.7 : uNWall.rgb;
		col = mix(col, uNWall.rgb * 1.8, feat);
		col = mix(col, uNUnlit.rgb, glass);
		col = mix(col, lc, glass * lit);
		c = vec4(col, 1.0);
	}
	else if (style == 2)''')
	rep('float Cov(float d, float px)', '''float NRand(uint u, float salt) { return float(Hash(u ^ uint(salt) * 2246822519u ^ uint(uFacW2.z) * 97u) & 0xFFFFFFu) / 16777216.0; }
float Cov(float d, float px)''')
	fp.text = s

# ---------------------------------------------------------------------------
# 4. Uniforms (por nombre: se añaden o se actualizan)
# ---------------------------------------------------------------------------
def set_uniforms(g, items):
	names = [getattr(g.par, 'vec%dname' % i).eval() for i in range(g.seq.vec.numBlocks)]
	for uname, exprs in items:
		if uname in names:
			i = names.index(uname)
		else:
			i = g.seq.vec.numBlocks
			g.seq.vec.numBlocks = i + 1
			names.append(uname)
			setpar(g, 'vec%dname' % i, uname)
		for cn in 'xyzw':
			pv = getattr(g.par, 'vec%dvalue%s' % (i, cn))
			pv.mode = ParMode.CONSTANT
			pv.val = 0
		for cn, e in zip('xyzw', exprs):
			if e is not None:
				setexpr(g, 'vec%dvalue%s' % (i, cn), e)

LCOL = tuple(U + 'line_col(parent(), %d)' % k for k in range(4))
set_uniforms(comp.op('fill_mat'), [
	('uLineCol', LCOL),
	('uNight', ('0', P + 'Coverage', P + 'Litfade', "%r.index(%sLitorder.eval())" % (ORDERS, P))),
	('uNight2', ("%r.index(%sLitgroup.eval())" % (GROUPS, P), P + 'Litjitter', U + 'change_pos(parent())',
		U + 'lit_stagger(parent())')),
	('uNight3', (U + 'change_fade(parent())', "float(%snight_change(parent()))" % U, P + 'Flicker', U + 'flicker_t(parent())')),
	('uNight4', (P + 'Coolmix', P + 'Brightvar', U + 'city_half(parent())', "float(%slayout(parent())['maxf'])" % U)),
	('uNight5', ("%sLitchangeamount.eval() if parent().par.Litchange.eval() != 'off' else 1.0" % P,)),
	('uNWarm', tuple(P + 'Warmcolor' + c for c in 'rgb')),
	('uNCool', tuple(P + 'Coolcolor' + c for c in 'rgb')),
	('uNWall', tuple(P + 'Nightwall' + c for c in 'rgb')),
	('uNUnlit', tuple(P + 'Unlitcolor' + c for c in 'rgb')),
])
set_uniforms(comp.op('edges_mat'), [('uLineCol', LCOL)])

# ---------------------------------------------------------------------------
# 5. Glow: render1 → blur a media resolución → × Glow → sumado; solo en Night (Switch: apagado no cocina)
# ---------------------------------------------------------------------------
rd = comp.op('render1')
gb = make(blurTOP, 'glow_blur', 450, -200)
connect(gb, 0, rd)
setpar(gb, 'preshrink', 1)
setexpr(gb, 'size', P + 'Glowsize')
setpar(gb, 'extend', 'zero')
gl = make(levelTOP, 'glow_level', 625, -200)
connect(gl, 0, gb)
setexpr(gl, 'brightness1', P + 'Glow')
ga = make(compositeTOP, 'glow_add', 800, -125)
connect(ga, 0, rd)
connect(ga, 1, gl)
setpar(ga, 'operand', 'add')
gs = make(switchTOP, 'glow_sw', 975, 0)
connect(gs, 0, rd)
connect(gs, 1, ga)
setexpr(gs, 'index', U + 'glow_on(parent())')
no = comp.op('null_out')
no.nodeX = 1150
connect(no, 0, gs)
o1 = comp.op('out1')
if o1 is not None:
	o1.nodeX = 1325
print('build3: hecho')
