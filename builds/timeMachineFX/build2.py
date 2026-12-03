# timeMachineFX — build2: Trails (fase 2)
# Ejecutar DENTRO del COMP después de build1 (build1 → build2). Idempotente; conserva el panel.
#
#   fx_sw → null_time ─┬──────────────────────────────────────────→ trails_sw → null_fx → cross1 …
#                      └→ trails (GLSL, 2 buffers, 16 bits) ─────────┘
#   tr_seed (negro, alpha 0) → tr_fb (Feedback, top = tr_state) → trails in1
#   tr_state (Render Select, buffer 1 = estela pura) ← trails
#   tr_seed / prev_src (Feedback de null_time: el frame anterior) → motion_sw → trails in2 (Source Motion)
#
# La estela pura vuelve por el feedback (buffer 1); la salida (buffer 0) la mezcla con la imagen
# entera. Así Stamp Every puede no grabar un frame sin que deje de verse la imagen, y el Dry/Wet no se
# acumula (#151). Desvanecer por tiempo real: keep = e^(−dt / Length) (#191).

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
	return o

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

def inum(page, name, label, default, lo, hi, clamp=(True, False)):
	p = page.appendInt(name, label=label)[0]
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

def toggle(page, name, label, default):
	p = page.appendToggle(name, label=label)[0]
	p.default = p.val = default
	return p

FREE = (False, False)
BLENDS = ['over', 'add', 'screen', 'lighten', 'average', 'darken', 'difference']
BLEND_LABELS = ['Over', 'Add', 'Screen', 'Lighten (Max)', 'Average (motion blur)', 'Darken (Min)', 'Difference']

# ---------------------------------------------------------------------------
# 1. Parámetros
# ---------------------------------------------------------------------------
PAGES = ('Trails',)
saved = snapshot(PAGES)
for pg in list(comp.customPages):
	if pg.name in PAGES:
		pg.destroy()

pg = comp.appendCustomPage('Trails')
toggle(pg, 'Trenable', 'Enable', False)
num(pg, 'Trlength', 'Length (s)', 1.0, 0.05, 10.0)                  # tiempo real, no por frame
pmenu(pg, 'Trfade', 'Fade Shape', ['multiply', 'subtract'], ['Exponential (soft tail)', 'Linear (clean end)'], 'multiply')
pmenu(pg, 'Trblend', 'Blend', BLENDS, BLEND_LABELS, 'lighten')
pmenu(pg, 'Trorder', 'Over Order', ['behind', 'front'], ['Trail Behind (needs Source key)', 'Trail in Front'], 'behind')
num(pg, 'Trmix', 'Mix', 1.0, 0.0, 1.0, (True, False))
# Soft ↔ Defined
num(pg, 'Trblur', 'Blur (px per frame)', 0.0, 0.0, 4.0)            # estelas difusas
inum(pg, 'Trstamp', 'Stamp Every (frames)', 1, 1, 30)                # >1: copias nítidas y separadas
# qué entra en la estela
pmenu(pg, 'Trsource', 'Source', ['full', 'bright', 'dark', 'motion'],
	  ['Full Image', 'Bright Parts', 'Dark Parts', 'Motion (what changed)'], 'full')
num(pg, 'Trthresh', 'Source Threshold', 0.2, 0.0, 1.0, (True, True))
num(pg, 'Trsoft', 'Source Softness', 0.1, 0.0, 0.5, (True, True))
# movimiento de la estela (por frame, como un feedback clásico)
num(pg, 'Trzoom', 'Zoom (per frame)', 1.0, 0.95, 1.05, (True, False))
num(pg, 'Trrotate', 'Rotate (deg per frame)', 0.0, -5.0, 5.0, FREE)
num(pg, 'Trdriftx', 'Drift X (per frame)', 0.0, -0.01, 0.01, FREE)  # fracción del cuadro
num(pg, 'Trdrifty', 'Drift Y (per frame)', 0.0, -0.01, 0.01, FREE)
num(pg, 'Trcenterx', 'Center X', 0.5, 0.0, 1.0, FREE)
num(pg, 'Trcentery', 'Center Y', 0.5, 0.0, 1.0, FREE)
# color al envejecer
num(pg, 'Trhue', 'Hue Shift (deg per frame)', 0.0, -10.0, 10.0, FREE)
pg.appendRGB('Trtint', label='Tint')
for c, v in zip('rgb', (0.3, 0.6, 1.0)):
	p = comp.par['Trtint' + c]
	p.default = p.val = v
num(pg, 'Trtintamt', 'Tint Amount', 0.0, 0.0, 1.0, (True, True))
pg.appendPulse('Trreset', label='Reset Trails')
for n in ('Trlength', 'Trfade', 'Trblend', 'Trmix', 'Trblur', 'Trstamp', 'Trsource', 'Trzoom', 'Trrotate', 'Trdriftx',
		  'Trdrifty', 'Trcenterx', 'Trcentery', 'Trhue', 'Trtintamt', 'Trreset'):
	comp.par[n].enableExpr = "me.par.Trenable"
comp.par.Trorder.enableExpr = "me.par.Trenable and me.par.Trblend == 'over'"
for n in ('Trthresh', 'Trsoft'):
	comp.par[n].enableExpr = "me.par.Trenable and me.par.Trsource != 'full'"
for c in 'rgb':
	comp.par['Trtint' + c].enableExpr = "me.par.Trenable and me.par.Trtintamt > 0"
comp.par.Trfade.enableExpr = "me.par.Trenable and me.par.Trblend not in ('average', 'darken')"
restore(saved)
print('build2: parámetros OK')

# ---------------------------------------------------------------------------
# 2. util: Trails en el reloj (cortar en la marca y añadir: re-ejecutable)
# ---------------------------------------------------------------------------
MARK = '# ---- fase 2 ----'
UTIL2 = MARK + '''
# Trails: no lee la historia, pero usa el reloj (keep / resta por tiempo real, Stamp por frames)
CHANS += ['keep', 'sub', 'stamp']


def trails_on(comp):
	return bool(comp.par.Trenable.eval())


# accesores (la fase 4 los redefine con beats / audio)
def trail_length(comp):
	return comp.par.Trlength.eval()


def stamp_event(comp, s, now):
	"""¿Graba la estela en este frame? (Stamp Every N frames)"""
	every = max(1, int(comp.par.Trstamp.eval()))
	return (now - s.get('tr0', 0)) % every == 0


def _tick_trails(comp, s, now):
	on = trails_on(comp)
	if on and not s.get('tr_on'):
		comp.op('tr_fb').par.resetpulse.pulse()       # al encender, sin la estela de la última vez
		s['tr0'] = now
	s['tr_on'] = on
	if not on:
		return [1.0, 0.0, 1.0]
	dt = max(absTime.stepSeconds, 1e-4)
	L = max(trail_length(comp), 1e-3)
	stamp = 1.0 if stamp_event(comp, s, now) else 0.0
	return [math.exp(-dt / L), dt / L, stamp]


EXTRA_ACTIVE.append(trails_on)
EXTRA_TICK.append(_tick_trails)
'''
ud = comp.op('util')
t = ud.text
if MARK in t:
	t = t[:t.index(MARK)]
ud.text = t.rstrip('\n') + '\n\n\n' + UTIL2
CHANS = ud.module.CHANS
ts = comp.op('tm_state')
ts.seq.const.numBlocks = len(CHANS)
for i, n in enumerate(CHANS):
	setpar(ts, 'const%dname' % i, n)

PE = '''# param_exec: Reset Trails
def onPulse(par):
	if par.name == 'Trreset':
		op('tr_fb').par.resetpulse.pulse()
	return
'''
pe = make(parameterexecuteDAT, 'param_exec', -75, -450)
pe.text = PE
setpar(pe, 'op', '..')
setpar(pe, 'pars', 'Trreset')
setpar(pe, 'onpulse', True)
setpar(pe, 'valuechange', False)

# ---------------------------------------------------------------------------
# 3. Shader
# ---------------------------------------------------------------------------
TRAILS = '''// trails: estela por feedback (16 bits). in0 = la imagen tras las etapas de tiempo, in1 = la estela
// anterior (tr_fb), in2 = el frame anterior de in0 (Source Motion)
// 1. la estela anterior se mueve (zoom, giro, deriva) y se suaviza (Blur)
// 2. se desvanece (× keep o − resta) y envejece de color (tono, tinte)
// 3. Source decide qué parte de la imagen actual entra · 4. estado (si toca Stamp) y salida
layout(location = 0) out vec4 fragColor;   // salida: imagen entera + estela
layout(location = 1) out vec4 fragState;   // estela pura: vuelve por el feedback
uniform vec4 uTr;       // x = keep (por frame), y = resta (por frame), z = fade (0 ×, 1 −), w = stamp (1 = este frame graba)
uniform vec4 uTr2;      // x = blend, y = orden en Over (0 detrás, 1 delante), z = mix, w = blur (px)
uniform vec4 uTrXf;     // x = zoom por frame, y = giro por frame (rad), z, w = deriva por frame (fracción del cuadro)
uniform vec4 uTrCtr;    // x, y = centro del zoom / giro (0..1)
uniform vec4 uTrSrc;    // x = source (0 todo, 1 claro, 2 oscuro, 3 movimiento), y = umbral, z = suavidad
uniform vec4 uTrCol;    // rgb = tinte, w = cantidad
uniform vec4 uTrHue;    // x = giro de tono por frame (rad)
uniform vec4 uExpo;     // x = energy, z = ghost level, w = ghost saturation
uniform vec4 uExpo2;    // x = rolloff, y = knee

const vec3 LUMA = vec3(0.2126, 0.7152, 0.0722);
float Luma(vec4 c) { return dot(c.rgb, LUMA); }
vec2 Rot(vec2 v, float a) { float c = cos(a), s = sin(a); return vec2(c * v.x - s * v.y, s * v.x + c * v.y); }

vec3 HueRot(vec3 c, float a)
{
	const mat3 toYIQ = mat3(0.299, 0.596, 0.211, 0.587, -0.274, -0.523, 0.114, -0.322, 0.312);
	const mat3 toRGB = mat3(1.0, 1.0, 1.0, 0.956, -0.272, -1.106, 0.621, -0.647, 1.703);
	vec3 y = toYIQ * c;
	y.yz = Rot(y.yz, a);
	return toRGB * y;
}

// estela anterior en q; con Blur, 9 lecturas en un anillo de radio r (el centro pesa doble)
vec4 Prev(vec2 q, vec2 res)
{
	vec4 c = texture(sTD2DInputs[1], q);
	float r = uTr2.w;
	if (r <= 0.0) return c;
	vec2 a = vec2(r, 0.0) / res, b = vec2(0.0, r) / res, d1 = vec2(0.7071 * r, 0.7071 * r) / res, d2 = vec2(0.7071 * r, -0.7071 * r) / res;
	vec4 s = c * 2.0;
	s += texture(sTD2DInputs[1], q + a) + texture(sTD2DInputs[1], q - a);
	s += texture(sTD2DInputs[1], q + b) + texture(sTD2DInputs[1], q - b);
	s += texture(sTD2DInputs[1], q + d1) + texture(sTD2DInputs[1], q - d1);
	s += texture(sTD2DInputs[1], q + d2) + texture(sTD2DInputs[1], q - d2);
	return s / 10.0;
}

float SourceMask(vec4 c)
{
	int m = int(uTrSrc.x + 0.5);
	if (m == 0) return 1.0;
	float v;
	if (m == 3)
		v = length(c.rgb - texture(sTD2DInputs[2], vUV.st).rgb);   // lo que cambió respecto al frame anterior
	else
		v = Luma(c) / max(c.a, 1e-4);
	float k = smoothstep(uTrSrc.y - uTrSrc.z, uTrSrc.y + uTrSrc.z + 1e-4, v);
	return m == 2 ? 1.0 - k : k;
}

vec4 Ghost(vec4 e)
{
	float l = Luma(e);
	e.rgb = max(mix(vec3(l), e.rgb, uExpo.w), 0.0) * uExpo.z;
	e.a *= min(uExpo.z, 1.0);
	return e;
}

// a = lo nuevo, b = la estela ya desvanecida, k = mix de la estela
vec4 Blend(vec4 a, vec4 b, int mode, float k)
{
	vec4 r;
	if (mode == 0)      r = a + b * k * (1.0 - a.a);
	else if (mode == 1) r = a + b * k;
	else if (mode == 2) r = 1.0 - (1.0 - a) * (1.0 - clamp(b * k, 0.0, 1.0));
	else if (mode == 3) r = max(a, b * k);
	else if (mode == 4) r = mix(a, b, uTr.x * k);                  // media móvil: keep = peso de la memoria
	else if (mode == 5) r = min(a, mix(vec4(1.0), b, k));          // la estela oscura se aclara al envejecer
	else                r = vec4(abs(a.rgb - b.rgb * k), max(a.a, b.a * k));
	// Energy: techo de luz = lo que entra × un margen (1 con Energy 1, hasta 4 cerca de 0), o la estela si ya era
	// más clara. Ni una mezcla parcial ni un margen sobre la estela: en el bucle se componen frame a frame y divergen
	if (uExpo.x > 0.0 && (mode <= 3 || mode == 6))
	{
		float L = Luma(r), Lc = max(Luma(a) * (1.0 + (1.0 - uExpo.x) * 3.0), Luma(b * k));
		if (L > Lc && L > 1e-5) r *= Lc / L;
	}
	return r;
}

vec4 Rolloff(vec4 c)
{
	c.a = clamp(c.a, 0.0, 1.0);
	if (uExpo2.x <= 0.0) return c;
	float m = max(c.r, max(c.g, c.b));
	float top = max(c.a, 1e-4);
	float k = uExpo2.y * top;
	if (m <= k) return c;
	float r = top - k;
	float mm = k + r * (1.0 - exp(-(m - k) / max(r, 1e-4)));
	c.rgb *= mix(1.0, mm / m, uExpo2.x);
	return c;
}

void main()
{
	vec2 uv = vUV.st;
	vec2 res = uTD2DInfos[0].res.zw;
	vec4 cur = texture(sTD2DInputs[0], uv);
	int mode = int(uTr2.x + 0.5);

	// 1. estela anterior movida y suavizada
	vec2 C = uTrCtr.xy * res;
	vec2 q = (C + Rot(uv * res - C - uTrXf.zw * res, -uTrXf.y) / max(uTrXf.x, 1e-3)) / res;
	vec4 pd = Prev(q, res);

	// 2. desvanecer y envejecer
	if (mode == 5)      pd = mix(vec4(1.0), pd, uTr.x);           // Darken: hacia blanco
	else if (mode != 4) pd = uTr.z < 0.5 ? pd * uTr.x : max(pd - uTr.y, 0.0);
	float age = 1.0 - uTr.x;                                      // cuánto envejece la estela en este frame
	if (uTrHue.x != 0.0) pd.rgb = max(HueRot(pd.rgb, uTrHue.x), 0.0);
	if (uTrCol.w > 0.0) pd.rgb = mix(pd.rgb, uTrCol.rgb * Luma(pd), clamp(uTrCol.w * age * 3.0, 0.0, 1.0));

	// 3. qué entra
	float m = SourceMask(cur);
	vec4 src = mode == 5 ? mix(vec4(1.0), cur, m) : cur * m;

	// 4. estado (solo en los frames de Stamp) y salida (siempre la imagen entera + la estela)
	vec4 state = uTr.w > 0.5 ? Blend(src, pd, mode, 1.0) : pd;
	state.a = min(state.a, 1.0);
	vec4 tr = Ghost(pd);
	vec4 o;
	if (mode == 0)
	{
		tr *= uTr2.z;
		o = uTr2.y < 0.5 ? src + (tr + cur * (1.0 - tr.a)) * (1.0 - src.a)   // estela entre el fondo y lo que entra
						 : tr + cur * (1.0 - tr.a);
	}
	else
		o = Blend(cur, tr, mode, uTr2.z);
	fragColor = TDOutputSwizzle(Rolloff(o));
	fragState = state;
}
'''

# ---------------------------------------------------------------------------
# 4. Red: null_time → trails → trails_sw → null_fx (el resto de la cadena se corre a la derecha)
# ---------------------------------------------------------------------------
P = 'parent().par.'
U = "op('util').module."
S = "op('null_state')['%s']"
fs = comp.op('fx_sw')
nt = make(nullTOP, 'null_time', -75, 0)
nt.inputConnectors[0].connect(fs)

seed = make(constantTOP, 'tr_seed', -75, -300)
for n, v in (('colorr', 0.0), ('colorg', 0.0), ('colorb', 0.0), ('alpha', 0.0)):
	setpar(seed, n, v)
setpar(seed, 'outputresolution', 'custom')
setexpr(seed, 'resolutionw', "op('null_time').width")
setexpr(seed, 'resolutionh', "op('null_time').height")
setpar(seed, 'format', 'rgba16float')
fb = make(feedbackTOP, 'tr_fb', 100, -300)
fb.inputConnectors[0].connect(seed)
setpar(fb, 'top', 'tr_state')
pv = make(feedbackTOP, 'prev_src', 100, 300)
pv.inputConnectors[0].connect(seed)
setpar(pv, 'top', 'null_time')
ms = make(switchTOP, 'motion_sw', 275, 300)
ms.inputConnectors[0].connect(seed)
ms.inputConnectors[1].connect(pv)
setexpr(ms, 'index', "int(%sTrsource.eval() == 'motion')" % P)   # el frame anterior solo se copia con Source Motion

sd = make(textDAT, 'trails_shader', 275, 150)
sd.par.language = 'glsl'
sd.text = TRAILS
tr = make(glslTOP, 'trails', 275, 0)
tr.inputConnectors[0].connect(nt)
tr.inputConnectors[1].connect(fb)
tr.inputConnectors[2].connect(ms)
setpar(tr, 'pixeldat', 'trails_shader')
setpar(tr, 'computedat', '')
setpar(tr, 'outputresolution', 'useinput')
setpar(tr, 'format', 'rgba16float')                # el bucle a 16 bits: sin banding ni residuos (#40)
setpar(tr, 'numcolorbufs', 2)
setpar(tr, 'inputextenduv', 'zero')               # lo que entra por el borde con zoom / deriva, vacío (#41)
rs = make(renderselectTOP, 'tr_state', 275, -150)
setpar(rs, 'top', 'trails')
setpar(rs, 'bufferindex', 1)

def uniforms(top, items):
	top.seq.vec.numBlocks = len(items)
	for i, (uname, exprs) in enumerate(items):
		setpar(top, 'vec%dname' % i, uname)
		for cn in 'xyzw':
			pv_ = getattr(top.par, 'vec%dvalue%s' % (i, cn))
			pv_.mode = ParMode.CONSTANT
			pv_.val = 0
		for cn, e in zip('xyzw', exprs):
			if e is not None:
				setexpr(top, 'vec%dvalue%s' % (i, cn), e)

uniforms(tr, [
	('uTr', (S % 'keep', S % 'sub', "['multiply', 'subtract'].index(%sTrfade.eval())" % P, S % 'stamp')),
	('uTr2', ("%r.index(%sTrblend.eval())" % (BLENDS, P), "['behind', 'front'].index(%sTrorder.eval())" % P, P + 'Trmix', P + 'Trblur')),
	('uTrXf', (P + 'Trzoom', 'math.radians(%sTrrotate.eval())' % P, P + 'Trdriftx', P + 'Trdrifty')),
	('uTrCtr', (P + 'Trcenterx', P + 'Trcentery')),
	('uTrSrc', ("['full', 'bright', 'dark', 'motion'].index(%sTrsource.eval())" % P, P + 'Trthresh', P + 'Trsoft')),
	('uTrCol', (P + 'Trtintr', P + 'Trtintg', P + 'Trtintb', P + 'Trtintamt')),
	('uTrHue', ('math.radians(%sTrhue.eval())' % P,)),
	('uExpo', (P + 'Energy', None, P + 'Ghostlevel', P + 'Ghostsat')),
	('uExpo2', (P + 'Rolloff', P + 'Knee')),
])
for d in list(tr.docked):
	if d is not sd:
		d.destroy()
info = make(infoDAT, 'trails_info', 450, 150)
setpar(info, 'op', 'trails')

# timefx deja el Rolloff para el final si hay Trails
tf = comp.op('timefx')
for i in range(tf.seq.vec.numBlocks):
	if tf.par['vec%dname' % i].eval() == 'uExpo2':
		setexpr(tf, 'vec%dvaluez' % i, 'float(%sTrenable)' % P)

tsw = make(switchTOP, 'trails_sw', 450, 0)
tsw.inputConnectors[0].connect(nt)
tsw.inputConnectors[1].connect(tr)
setexpr(tsw, 'index', 'int(%sTrenable)' % P)
nf = make(nullTOP, 'null_fx', 625, 0)
nf.inputConnectors[0].connect(tsw)
for name, x in (('cross1', 800), ('switch1', 975), ('out1', 1150)):
	comp.op(name).nodeX = x
order = ['Stop Motion', 'Echo', 'Trails', 'Exposure', 'History', 'FX']
try:
	comp.sortCustomPages(*[n for n in order if n in [p.name for p in comp.customPages]])
except Exception as e:
	print('build2: AVISO, no pude ordenar páginas:', e)
print('build2: hecho')
