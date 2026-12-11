# building3D — build5: audio, Modulate, Night y sombras (fase 5). Ejecutar DENTRO del COMP después de build4. Idempotente.
#
#   Audio + Modulate (núcleo común audiomod): página Audio (in2 o audioCTRL sin cable, 4 bandas, golpes) y Modulate de
#        6 slots sobre lo que solo leen los shaders y la cámara (nunca lo que rehace la geometría, #514).
#   Grow: Trigger Audio Hit (cada N golpes empieza un ciclo: crece, se queda y se deshace; sin audio, en bucle a beats).
#   Night (Style): muros oscuros y ventanas encendidas por Coverage, cálidas o frías, con brillo variable; Change a
#        beat o con el golpe cambia una fracción de ventanas (sin estado: el paso sale del reloj); Flicker; Glow
#        (segundo color buffer del render → blur → suma). Plantas bajas comerciales siempre encendidas.
#   Shadows (Style): shadow map propio desde la luz (Light Azimuth / Elevation) con su propia geometría (shadow_geo,
#        mismo molde y mismo crecimiento), tono hacia Shadow Color en el edificio y sombra en un suelo invisible
#        (solo la sombra, sobre transparente). Con Night, sin sombras.

comp = me.parent()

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

def connect(dst, i, src):
	dst.inputConnectors[i].connect(src)

def page(name):
	for pg in comp.customPages:
		if pg.name == name:
			return pg
	return comp.appendCustomPage(name)

def getp(pg, name, kind, label, size=1):
	"""Crea el par si falta (conserva el valor si ya existía) y le pone el label."""
	p = getattr(comp.par, name, None)
	if p is None and kind in ('RGB', 'RGBA'):
		p = getattr(comp.par, name + 'r', None)
	if p is not None and p.style != kind:
		try:
			p.destroy()
		except Exception as e:
			print('build5: AVISO, %s: %s' % (name, e))
		p = None
	new = p is None
	if new:
		f = {'Float': pg.appendFloat, 'Int': pg.appendInt, 'Toggle': pg.appendToggle, 'Menu': pg.appendMenu,
			 'RGB': pg.appendRGB, 'RGBA': pg.appendRGBA}[kind]
		tup = f(name, label=label)
	else:
		tup = p.tuplet
	for q in tup:
		q.label = label
	return tup, new

def num(pg, name, label, default, lo, hi, clamp=(True, False), kind='Float'):
	(p,), new = getp(pg, name, kind, label)
	p.normMin, p.normMax = lo, hi
	p.clampMin, p.clampMax = clamp
	if clamp[0]:
		p.min = lo
	if clamp[1]:
		p.max = hi
	p.default = default
	if new:
		p.val = default
	return p

def pmenu(pg, name, label, names, labels, default):
	(p,), new = getp(pg, name, 'Menu', label)
	old = None if new else str(p.eval())
	p.menuNames, p.menuLabels = names, labels
	p.default = default
	if new or old not in names:
		p.val = default
	else:
		p.val = old
	return p

def toggle(pg, name, label, default):
	(p,), new = getp(pg, name, 'Toggle', label)
	p.default = default
	if new:
		p.val = default
	return p

def color(pg, name, label, rgba):
	tup, new = getp(pg, name, 'RGBA' if len(rgba) == 4 else 'RGB', label)
	for q, v in zip(tup, rgba):
		q.default = v
		if new:
			q.val = v
	return tup

# ---------------------------------------------------------------------------
# 1. Parámetros: Style (Night + sombras), Night (nueva), Grow (Audio Hit)
# ---------------------------------------------------------------------------
P = comp.par
STYLES = ['line', 'shaded', 'palette', 'night']
sty = page('Style')
pmenu(sty, 'Style', 'Style', STYLES, ['Line', 'Shaded', 'Palette', 'Night'], 'line' if P.Style.eval() not in STYLES else str(P.Style.eval()))
toggle(sty, 'Shadows', 'Shadows', False)
num(sty, 'Shadowopacity', 'Shadow Opacity', 0.5, 0.0, 1.0, (True, True))
color(sty, 'Shadowcolor', 'Shadow Color', (0.42, 0.42, 0.6))
num(sty, 'Shadowsoft', 'Shadow Softness', 1.5, 0.0, 4.0, (True, False))
toggle(sty, 'Groundshadow', 'Shadow on Ground', True)
for n in ('Shadowopacity', 'Shadowcolor', 'Shadowsoft', 'Groundshadow'):
	for q in getattr(P, n + ('r' if n == 'Shadowcolor' else '')).tuplet:
		q.enableExpr = "me.par.Shadows and me.par.Style != 'night'"
P.Shadows.enableExpr = "me.par.Style != 'night'"
P.Shadows.startSection = True

ngt = page('Night')
num(ngt, 'Coverage', 'Lit Windows', 0.55, 0.0, 1.0, (True, True))
color(ngt, 'Warmcolor', 'Warm Light', (1.0, 0.78, 0.45))
color(ngt, 'Coolcolor', 'Cool Light', (0.62, 0.84, 1.0))
num(ngt, 'Coolmix', 'Cool Mix', 0.25, 0.0, 1.0, (True, True))
num(ngt, 'Brightvar', 'Brightness Variation', 0.5, 0.0, 1.0, (True, True))
CHG = ['off', 'beat', 'hit', 'both']
pmenu(ngt, 'Change', 'Change', CHG, ['Off', 'Beat', 'Audio Hit', 'Beat + Audio Hit'], 'beat')
EVERY = ['0.25', '0.5', '1', '2', '4', '8', '16', '32']
pmenu(ngt, 'Changeevery', 'Change Every (beats)', EVERY, ['1/4', '1/2', '1', '2', '4', '8', '16', '32'], '4')
num(ngt, 'Changeamount', 'Change Amount', 0.25, 0.0, 1.0, (True, True))
num(ngt, 'Flicker', 'Flicker', 0.03, 0.0, 1.0, (True, True))
num(ngt, 'Glow', 'Glow', 0.6, 0.0, 2.0, (True, False))
num(ngt, 'Glowsize', 'Glow Size (px)', 8.0, 1.0, 40.0, (True, False))
color(ngt, 'Nightwall', 'Wall Color', (0.08, 0.09, 0.15))
color(ngt, 'Nightline', 'Line Color', (0.32, 0.38, 0.58, 1.0))
P.Change.startSection = True
P.Glow.startSection = True
P.Nightwallr.startSection = True
P.Changeevery.enableExpr = "me.par.Change in ('beat', 'both')"
P.Changeamount.enableExpr = "me.par.Change != 'off'"
try:
	ngt.sort('Coverage', 'Warmcolor', 'Coolcolor', 'Coolmix', 'Brightvar', 'Change', 'Changeevery', 'Changeamount', 'Flicker',
			 'Glow', 'Glowsize', 'Nightwall', 'Nightline')
except Exception as e:
	print('build5: AVISO, orden de Night:', e)

grw = page('Grow')
gt = pmenu(grw, 'Growtrigger', 'Trigger', ['manual', 'loop', 'hit'], ['Manual (Build)', 'Loop (beats)', 'Audio Hit'],
		   'manual')
pmenu(grw, 'Growhits', 'Every N Hits', ['1', '2', '4', '8', '16'], ['1', '2', '4', '8', '16'], '1')
P.Growhits.enableExpr = "me.par.Growtrigger == 'hit'"
for n in ('Growtime', 'Growhold', 'Growout', 'Reroll'):
	q = getattr(P, n, None)
	if q is not None:
		q.enableExpr = "me.par.Growtrigger != 'manual'"
try:
	names = [q.tupletName for q in grw.pars]
	names = [n for n in names if n != 'Growhits']
	k = names.index('Growtrigger')
	names = names[:k + 1] + ['Growhits'] + names[k + 1:]
	seen = []
	for n in names:
		if n not in seen:
			seen.append(n)
	grw.sort(*seen)
except Exception as e:
	print('build5: AVISO, orden de Grow:', e)

# las expresiones que indexan la lista vieja de estilos (#243)
OLD = "['line', 'shaded', 'palette'].index("
NEW = repr(STYLES) + '.index('
for o in comp.findChildren():
	for q in o.pars():
		if q.mode == ParMode.EXPRESSION and OLD in q.expr:
			q.expr = q.expr.replace(OLD, NEW)

# ---------------------------------------------------------------------------
# 2. util: sección de la fase 5
# ---------------------------------------------------------------------------
MARK = '# ---- fase 5: audio, noche y sombras ----'
UTIL5 = MARK + '''
_anim4 = anim
_grow_value4 = grow_value


def val(comp, name):
	"""Valor del par con Modulate (audiomod); sin él, el par."""
	a = comp.op('audiomod')
	if a is None:
		return comp.par[name].eval()
	return a.module.val(comp, name)


def bps(comp):
	return tempo_bps(comp)


def am(comp):
	return comp.op('audiomod').module


def hits_live(comp):
	a = comp.op('audiomod')
	return a is not None and a.module.hits_live(comp)


def hit_count(comp):
	try:
		return am(comp).hit_count(comp)
	except Exception:
		return 0


def night(comp):
	return comp.par.Style.eval() == 'night'


def change_mode(comp):
	m = comp.par.Change.eval()
	if m in ('hit', 'both') and not hits_live(comp):
		return 'beat'                                       # sin audio, a beats
	return m


def mod_clock(comp):
	"""¿Algún slot de Modulate con una fuente de tiempo? (#524)"""
	p = comp.par
	for i in range(1, 7):
		q = getattr(p, 'M%dsrc' % i, None)
		if q is not None and q.eval() in ('pulse', 'random', 'lfo', 'ramp'):
			return True
	return False


def grow_loop(comp):
	return comp.par.Growtrigger.eval() in ('loop', 'hit')


def clock_on(comp):
	"""¿Hace falta el reloj de beats? Si no, anim no lee el tiempo y no se recalcula cada frame."""
	p = comp.par
	if grow_loop(comp) or p.Motion.eval() in ('crane', 'flyby', 'tour') or mod_clock(comp):
		return True
	return night(comp) and (change_mode(comp) in ('beat', 'both') or float(p.Flicker.eval()) > 0.0)


def grow_value(comp, beats):
	"""Audio Hit: cada N golpes empieza un ciclo (crece, se queda, sale) desde el beat del golpe; sin audio, Loop."""
	p = comp.par
	if p.Growtrigger.eval() != 'hit' or not hits_live(comp):
		return _grow_value4(comp, beats)
	t = comp.op('grow_hit')
	try:
		st, cyc = float(t[0, 0].val), int(float(t[0, 1].val))
	except Exception:
		return 0.0, 0
	G = float(p.Growtime.eval())
	H = float(p.Growhold.eval())
	O = G if p.Growout.eval() == 'reverse' else 0.0
	ph = beats - st
	if st < -1e8 or ph < 0.0 or ph >= G + H + O:
		return 0.0, cyc
	if ph < G:
		b = ph / G
	elif ph < G + H:
		b = 1.0
	else:
		b = 1.0 - (ph - G - H) / max(O, 1e-6)
	return min(max(b, 0.0), 1.0), cyc


def on_hit_extra(comp):
	"""Golpe de audio (lo llama audiomod): Trigger Audio Hit empieza un ciclo cada Every N Hits contados con el edificio quieto."""
	p = comp.par
	if p.Growtrigger.eval() != 'hit':
		return
	t = comp.op('grow_hit')
	now = chan(comp, 'null_beats')
	try:
		st, cyc = float(t[0, 0].val), int(float(t[0, 1].val))
	except Exception:
		st, cyc = -1e9, 0
	G = float(p.Growtime.eval())
	run_ = G + float(p.Growhold.eval()) + (G if p.Growout.eval() == 'reverse' else 0.0)
	if 0.0 <= now - st < run_:
		return                                              # con un ciclo en marcha, los golpes no cuentan
	s = am(comp).state(comp)
	n = s.get('grow_hits', 0) + 1
	s['grow_hits'] = n
	if n < max(int(p.Growhits.eval()), 1):
		return
	s['grow_hits'] = 0
	t.replaceRow(0, ['%.6f' % now, str(cyc + 1)])


def anim(comp):
	"""Lo de la fase 4 + el paso de Change y el tiempo del Flicker (Night)."""
	d = _anim4(comp)
	p = comp.par
	nst = 0.0
	nt = 0.0
	if night(comp):
		m = change_mode(comp)
		if m in ('beat', 'both'):
			nst += math.floor(chan(comp, 'null_beats') / max(float(p.Changeevery.eval()), 0.0625))
		if m in ('hit', 'both'):
			nst += hit_count(comp)
		if float(p.Flicker.eval()) > 0.0:
			nt = chan(comp, 'null_beats') % 4096.0
	d['nstep'] = nst % 100000.0
	d['ntime'] = nt
	return d


def change_amt(comp):
	return float(comp.par.Changeamount.eval()) if (night(comp) and change_mode(comp) != 'off') else 0.0


def shadows_on(comp):
	return 1 if (comp.par.Shadows.eval() and not night(comp)) else 0


def glow_on(comp):
	return 1 if (night(comp) and float(comp.par.Glow.eval()) > 0.0) else 0


def geos(comp):
	g = 'fill_geo edges_geo'
	if shadows_on(comp) and comp.par.Groundshadow.eval():
		g += ' ground_geo'
	return g


def line_col(comp, i):
	n = 'Nightline' if night(comp) else 'Linecolor'
	return comp.par[n + 'rgba'[i]].eval()


def light_data(comp):
	"""Matriz de la luz (ortográfica que abarca el edificio y lo que se mueve al crecer) y el suelo de la sombra."""
	import numpy as np
	az = math.radians(float(comp.par.Lightaz.eval()))
	el = math.radians(max(float(comp.par.Lightel.eval()), 5.0))
	Ld = np.array([math.cos(el) * math.sin(az), math.sin(el), math.cos(el) * math.cos(az)])
	lo = [info(comp, k, -1.0) for k in ('minx', 'miny', 'minz')]
	hi = [info(comp, k, 1.0) for k in ('maxx', 'maxy', 'maxz')]
	gm = comp.par.Growmode.eval()
	r = 0.5 * math.hypot(hi[0] - lo[0], hi[2] - lo[2])
	if gm == 'drop':
		hi[1] = hi[1] * 2.3 + 10.0
	elif gm == 'assemble':
		for k in (0, 2):
			lo[k] -= r * 2.2
			hi[k] += r * 2.2
		hi[1] += r * 0.4
	pts = np.array([[x, y, z] for x in (lo[0], hi[0]) for y in (min(lo[1], 0.0), hi[1]) for z in (lo[2], hi[2])])
	ctr = pts.mean(axis=0)
	f = -Ld
	up0 = np.array([0.0, 1.0, 0.0]) if abs(Ld[1]) < 0.99 else np.array([0.0, 0.0, 1.0])
	rr = np.cross(f, up0)
	rr /= np.linalg.norm(rr)
	u = np.cross(rr, f)
	R = float(np.linalg.norm(pts - ctr, axis=1).max()) + 5.0
	eye = ctr + Ld * (R * 2.0)
	V = np.eye(4)
	V[0, :3], V[1, :3], V[2, :3] = rr, u, -f
	V[:3, 3] = -V[:3, :3] @ eye
	q = (V @ np.c_[pts, np.ones(len(pts))].T).T
	lx, hx = q[:, 0].min() - 1.0, q[:, 0].max() + 1.0
	ly, hy = q[:, 1].min() - 1.0, q[:, 1].max() + 1.0
	n_, f_ = -q[:, 2].max() - 1.0, -q[:, 2].min() + 1.0
	Pm = np.zeros((4, 4))
	Pm[0, 0], Pm[0, 3] = 2.0 / (hx - lx), -(hx + lx) / (hx - lx)
	Pm[1, 1], Pm[1, 3] = 2.0 / (hy - ly), -(hy + ly) / (hy - ly)
	Pm[2, 2], Pm[2, 3] = -2.0 / (f_ - n_), -(f_ + n_) / (f_ - n_)
	Pm[3, 3] = 1.0
	d = {'lv%d' % k: float(v) for k, v in enumerate((Pm @ V).ravel())}
	h = hi[1] - min(lo[1], 0.0)
	reach = h / max(math.tan(el), 0.08)                     # lo lejos que llega la sombra en el suelo
	d['gx'] = 0.5 * (lo[0] + hi[0])
	d['gz'] = 0.5 * (lo[2] + hi[2])
	d['gr'] = max(r * 1.3 + min(reach, 6.0 * max(r, 10.0)), 10.0)
	return d
'''
ut = comp.op('util')
t = ut.text
if MARK in t:
	i_ = t.index(MARK)
	j_ = t.find(chr(10) + '# ---- fase ', i_ + len(MARK))
	ut.text = t[:i_] + UTIL5.rstrip() + chr(10) * 3 + (t[j_ + 1:] if j_ >= 0 else '')
else:
	ut.text = t.rstrip() + chr(10) * 3 + UTIL5
U = "op('util').module."

gh = make(tableDAT, 'grow_hit', -425, 150)
if gh.numRows < 1 or gh.numCols < 2:
	gh.clear()
	gh.appendRow(['-1e9', '0'])

# ldata: matriz de la luz y suelo (solo cambia con el edificio, la luz o el modo de crecimiento)
LD = '''# ldata: matriz de la luz y suelo de la sombra (util.light_data); se recalcula solo si cambia lo que lee
def onSetupParameters(scriptOp):
	return


def onPulse(par):
	return


def onCook(scriptOp):
	vals = op('util').module.light_data(scriptOp.parent())
	scriptOp.clear()
	scriptOp.isTimeSlice = False
	scriptOp.numSamples = 1
	for k, v in vals.items():
		scriptOp.appendChan(k)[0] = v
	return
'''
lds = make(textDAT, 'ldata_script', 625, 750)
lds.par.language = 'python'
lds.text = LD
ldc = make(scriptCHOP, 'ldata', 800, 750)
setpar(ldc, 'callbacks', 'ldata_script')
for d_ in list(ldc.docked):
	if d_ is not lds:
		d_.destroy()

# ---------------------------------------------------------------------------
# 3. Shaders
# ---------------------------------------------------------------------------
SHADOW = '''// ---- sombras (fase 5) ----
uniform sampler2D sShadow;
uniform vec4 uShadow;   // x = on, y = Opacity, z = Softness (texels), w = sesgo
uniform vec4 uShadowCol;
uniform vec4 uLV0;
uniform vec4 uLV1;
uniform vec4 uLV2;
uniform vec4 uLV3;
// fracción iluminada del punto w del mundo (1 = al sol); ndl <= 0: la cara no mira a la luz
float ShadowLit(vec3 w, float ndl)
{
	if (ndl <= 0.0) return 0.0;
	vec4 p = vec4(w, 1.0);
	vec4 lp = vec4(dot(uLV0, p), dot(uLV1, p), dot(uLV2, p), dot(uLV3, p));
	vec2 uv = lp.xy * 0.5 + 0.5;
	if (uv.x < 0.0 || uv.y < 0.0 || uv.x > 1.0 || uv.y > 1.0) return 1.0;
	float dz = min(lp.z * 0.5 + 0.5, 0.9999) - uShadow.w * (1.0 + 3.0 * (1.0 - ndl));
	vec2 tx = vec2(1.0) / vec2(textureSize(sShadow, 0)) * max(uShadow.z, 0.0);
	float lit = 0.0;
	lit += step(dz, texture(sShadow, uv + vec2(-0.5, -0.5) * tx).r);
	lit += step(dz, texture(sShadow, uv + vec2(0.5, -0.5) * tx).r);
	lit += step(dz, texture(sShadow, uv + vec2(-0.5, 0.5) * tx).r);
	lit += step(dz, texture(sShadow, uv + vec2(0.5, 0.5) * tx).r);
	return lit * 0.25;
}
'''

FILL_P = '''// fill_mat (pixel): color por estilo y pieza, ventanas por SDF en metros (u a lo largo del muro, y), barandillas.
// Line = relleno plano; Shaded = un color con tono por orientación; Palette = 8 colores por pieza + tono suave;
// Night = muros oscuros y ventanas encendidas (Coverage, cálidas / frías, Change, Flicker) que también van al
// buffer 1 (Glow). Sombras desde el shadow map (fase 5).
// LOD: con la bahía o la planta por debajo de ~3–6 px, las ventanas se funden con el tono medio de la fachada.
uniform vec4 uStyle;    // x = estilo (0 Line, 1 Shaded, 2 Palette, 3 Night), y = Shade, z = Palette Shade, w = Glass Tone
uniform vec4 uFill;
uniform vec4 uBase;
uniform vec4 uLight;    // xyz = dirección de la luz (fija en el mundo)
uniform vec4 uLine;     // color de línea (rgba)
uniform vec4 uWin;      // x = alto de planta, y = Window Width, z = Window Height, w = línea de ventana (px)
uniform vec4 uWin2;     // x = barandilla (0 Solid, 1 Bars, 2 Glass)
uniform vec4 uC1;
uniform vec4 uC2;
uniform vec4 uC3;
uniform vec4 uC4;
uniform vec4 uC5;
uniform vec4 uC6;
uniform vec4 uC7;
uniform vec4 uC8;
uniform vec4 uGrow;      // x = modo (2 = Emerge: nada bajo el suelo)
uniform vec4 uNight;     // x = Coverage, y = Brightness Variation, z = Cool Mix, w = semilla
uniform vec4 uNight2;    // x = paso de Change, y = Change Amount (0 = sin Change), z = Flicker, w = tiempo (beats)
uniform vec4 uNightWall;
uniform vec4 uWarm;
uniform vec4 uCool;
''' + SHADOW + '''
in vec3 vNrm;
in vec3 vPos;
in vec3 vW;
in float vYw;
in float vU;
flat in vec4 vF;
flat in float vPart;
layout(location = 0) out vec4 oFragColor;
layout(location = 1) out vec4 oGlow;

vec3 Swatch(int s)
{
	if (s == 2) return uC2.rgb;
	if (s == 3) return uC3.rgb;
	if (s == 4) return uC4.rgb;
	return uC1.rgb;
}

float SdBox(vec2 p, vec2 b)
{
	vec2 d = abs(p) - b;
	return length(max(d, 0.0)) + min(max(d.x, d.y), 0.0);
}

uint HashU(uint x)
{
	x ^= x >> 16;
	x *= 0x7feb352dU;
	x ^= x >> 15;
	x *= 0x846ca68bU;
	x ^= x >> 16;
	return x;
}

float Hash4(int a, int b, int c, int d)
{
	uint h = HashU(uint(a) * 73856093U ^ HashU(uint(b) * 19349663U ^ HashU(uint(c) * 83492791U ^ HashU(uint(d)))));
	return float(h & 0xFFFFFFU) / 16777216.0;
}

// ventana (parte, planta, bahía) de noche: color de su luz (0 = apagada). Change: su semilla es el último paso de
// los 24 anteriores en que le tocó cambiar (hash < Amount); así solo cambia una fracción en cada paso (#528)
vec3 Lit(int part, int fl, int bx)
{
	int seed = int(uNight.w + 0.5);
	int S = int(uNight2.x + 0.5);
	int s = 0;
	if (uNight2.y > 0.0)
	{
		s = S - 24;
		for (int k = 0; k < 24; k++)
			if (Hash4(part, fl, bx, (S - k) * 7 + seed) < uNight2.y)
			{
				s = S - k;
				break;
			}
	}
	int key = s * 131 + seed * 17;
	if (Hash4(part, fl, bx, key + 1) >= uNight.x) return vec3(0.0);
	vec3 c = Hash4(part, fl, bx, key + 2) < uNight.z ? uCool.rgb : uWarm.rgb;
	float br = 1.0 - uNight.y * Hash4(part, fl, bx, key + 3);
	if (uNight2.z > 0.0 && Hash4(part, fl, bx, seed + 99) < uNight2.z)
	{
		float tt = floor(uNight2.w * 4.0 + Hash4(part, fl, bx, seed + 98) * 17.0);
		br *= Hash4(part, fl, bx, int(tt) + 5000) < 0.35 ? 0.12 : 1.0;
	}
	return c * br;
}

// ventana t en la celda (q = centro de la ventana a 0,52 de la planta): distancia en m (< 0 dentro),
// fracción de vidrio de la celda (LOD) y distancia a los montantes
float Win(int t, vec2 q, float bay, float fh, out float area, out float mull)
{
	float ww = bay * uWin.y, wh = fh * uWin.z;
	mull = 1e3;
	if (t == 1)
	{
		area = ww * wh / (bay * fh);
		return SdBox(q, vec2(ww, wh) * 0.5);
	}
	if (t == 2)
	{
		area = wh / fh;
		mull = abs(abs(q.x) - bay * 0.5);
		return abs(q.y) - wh * 0.5;
	}
	if (t == 3)
	{
		float w = ww * 0.45, h = fh * 0.8;
		area = w * h / (bay * fh);
		return SdBox(q + vec2(0.0, 0.02 * fh), vec2(w, h) * 0.5);
	}
	if (t == 4)
	{
		float s = min(ww, wh);
		area = s * s / (bay * fh);
		return SdBox(q, vec2(s) * 0.5);
	}
	if (t == 5)
	{
		float r = min(ww, wh) * 0.5;
		area = 3.1416 * r * r / (bay * fh);
		return length(q) - r;
	}
	if (t == 6)
	{
		float r = min(ww * 0.5, wh * 0.4), hb = wh - r;
		float d1 = SdBox(q - vec2(0.0, -wh * 0.5 + hb * 0.5), vec2(r, hb * 0.5));
		float d2 = length(q - vec2(0.0, -wh * 0.5 + hb)) - r;
		area = (2.0 * r * hb + 1.5708 * r * r) / (bay * fh);
		return min(d1, d2);
	}
	area = 1.0;                                                 // muro cortina: todo vidrio, montantes y travesaños
	mull = min(abs(abs(q.x) - bay * 0.5), min(abs(q.y + 0.52 * fh), abs(q.y - 0.28 * fh)));
	return -1e3;
}

void main()
{
	TDCheckDiscard();
	if (int(uGrow.x + 0.5) == 2 && vYw < 0.0) discard;
	vec3 n = normalize(vNrm);
	int elem = int(vF.x + 0.5), wc = int(vF.y + 0.5), slot = int(vF.w + 0.5);
	float bay = max(vF.z, 0.1), fh = max(uWin.x, 0.5);
	float mpp = max(max(fwidth(vU), fwidth(vPos.y)), 1e-5);    // metros por píxel (fuera de las ramas)
	float mppS = max(max(fwidth(vPos.x), fwidth(vPos.z)), 1e-5);   // en superficies horizontales (placas)
	int st = int(uStyle.x + 0.5);
	bool night = st == 3;
	vec3 wallC = st == 0 ? uFill.rgb : (st == 1 ? uBase.rgb : (st == 2 ? Swatch(slot) : uNightWall.rgb));
	vec3 glassC = st == 0 ? uFill.rgb : (st == 1 ? uBase.rgb * uStyle.w : (st == 2 ? uC5.rgb : uNightWall.rgb * 0.55));
	vec3 col = wallC;
	if (st == 2)
	{
		if (elem == 1) col = uC7.rgb;
		else if (elem == 2 || elem == 3) col = uC6.rgb;
		else if (elem == 4 || elem == 5 || elem == 9) col = uC8.rgb;
		else if (elem == 7) col = uC6.rgb;
		else if (elem == 8) col = uC5.rgb;
	}
	else if (elem == 8)
		col = glassC;
	if (night && (elem == 1 || elem == 7 || elem == 2))
		col = uNightWall.rgb * 1.3;                             // cubiertas, losas y objetos, un poco más claros
	vec3 em = vec3(0.0);
	float lw = uWin.w;
	float line = 0.0;
	if (elem == 0 && wc > 0)
	{
		float fl = floor(vPos.y / fh + 1e-4);
		float ly = vPos.y - fl * fh;
		float cx = (fract(vU / bay) - 0.5) * bay;
		int t = wc - 16 * (wc / 16);
		bool store = wc >= 16 && fl < 0.5;
		if (store)
			t = 7;                                              // planta baja comercial
		if (t > 0)
		{
			float area, mull;
			float d = Win(t, vec2(cx, ly - 0.52 * fh), bay, fh, area, mull);
			float lod = smoothstep(3.0, 6.0, min(bay, fh) * 0.5 / mpp);
			float g = clamp(0.5 - d / mpp, 0.0, 1.0);
			col = mix(col, glassC, mix(clamp(area, 0.0, 1.0), g, lod));
			if (night)
			{
				vec3 e = store ? uWarm.rgb * 0.95 : Lit(int(vPart + 0.5), int(fl), int(floor(vU / bay)));
				vec3 mean = store ? e : mix(uWarm.rgb, uCool.rgb, uNight.z) * uNight.x * (1.0 - 0.5 * uNight.y);
				em = mix(mean * clamp(area, 0.0, 1.0), e * g, lod);
			}
			float ol = clamp(lw * 0.5 + 0.5 - abs(d) / mpp, 0.0, 1.0);
			float ml = clamp(lw * 0.5 + 0.5 - mull / mpp, 0.0, 1.0) * g;
			line = max(ol, ml) * lod * step(0.01, lw);
		}
	}
	if (elem == 3 && abs(n.y) < 0.5)
	{
		int rs = int(uWin2.x + 0.5);
		if (rs == 2)
			col = glassC;
		else if (rs == 1)
		{
			float s = 0.14;
			float dd = abs(fract(vU / s) - 0.5) * s;
			float bar = clamp(0.5 - (dd - 0.012) / mpp, 0.0, 1.0);
			line = max(line, mix(0.12, bar, smoothstep(2.0, 4.0, s / mpp)) * step(0.01, lw));
		}
	}
	if (elem == 8 && n.y > 0.3)
	{
		float g = min(abs(fract(vPos.x + 0.5) - 0.5), abs(fract(vPos.z / 0.9 + 0.5) - 0.5) * 0.9);   // celdas de ~1 m
		line = max(line, clamp(lw * 0.5 + 0.5 - g / mppS, 0.0, 1.0) * smoothstep(2.0, 4.0, 1.0 / mppS) * step(0.01, lw));
	}
	float ndl = dot(n, normalize(uLight.xyz));
	float l = 0.3 + 0.7 * max(ndl, 0.0);
	float amt = st == 1 ? uStyle.y : (st == 2 ? uStyle.z : (night ? 0.5 : 0.0));
	col *= mix(1.0, l, amt);
	if (uShadow.x > 0.5)
	{
		float s = (1.0 - ShadowLit(vW, ndl)) * uShadow.y;
		col = mix(col, col * uShadowCol.rgb, s);
	}
	col += em;
	float a = st == 0 ? uFill.a : 1.0;
	vec4 c = vec4(col * a, a);
	float la = line * uLine.a;
	c = vec4(uLine.rgb * la, la) + c * (1.0 - la);
	oFragColor = TDOutputSwizzle(c);
	oGlow = TDOutputSwizzle(vec4(em * a * (1.0 - la), a));
}
'''

fpx = comp.op('fill_mat_pixel')
fpx.text = FILL_P

# vertex del relleno: la parte (clave de las ventanas de noche) y la posición final en el mundo (sombras)
fv = comp.op('fill_mat_vertex')
s = fv.text
REPS = [('flat out vec4 vF;       // elemento, código de ventana, bahía (m), color' + chr(10),
		 'flat out vec4 vF;       // elemento, código de ventana, bahía (m), color' + chr(10) +
		 'flat out float vPart;   // nº de parte (fase 5)' + chr(10) + 'out vec3 vW;            // posición final en el mundo (sombras)' + chr(10),
		 'flat out float vPart;'),
		('		vF = vec4(0.0);' + chr(10), '		vF = vec4(0.0);' + chr(10) + '		vPart = 0.0;' + chr(10) + '		vW = vec3(0.0);' + chr(10), '		vPart = 0.0;'),
		('	vF = vec4(P.w, A.y, A.z, A.w);' + chr(10), '	vF = vec4(P.w, A.y, A.z, A.w);' + chr(10) + '	vPart = N.w;' + chr(10), '	vPart = N.w;'),
		('	vYw = Wp.y;' + chr(10), '	vYw = Wp.y;' + chr(10) + '	vW = Wp;' + chr(10), '	vW = Wp;')]
n_ok = 0
for a_, b_, chk in REPS:
	if chk in s:
		n_ok += 1
	elif s.count(a_) == 1:
		s = s.replace(a_, b_)
		n_ok += 1
fv.text = s
if n_ok != 4:
	print('build5: AVISO, fill_mat_vertex: %d/4 cambios' % n_ok)

# aristas: el buffer 1 (Glow) sin tocar
ep = comp.op('edges_mat_pixel')
s = ep.text
if 'oGlow' not in s:
	s = s.replace('layout(location = 0) out vec4 oFragColor;', 'layout(location = 0) out vec4 oFragColor;' + chr(10) +
				  'layout(location = 1) out vec4 oGlow;', 1)
	s = s.replace('	oFragColor = TDOutputSwizzle(vec4(uLineCol.rgb * a, a));',
				  '	oFragColor = TDOutputSwizzle(vec4(uLineCol.rgb * a, a));' + chr(10) + '	oGlow = vec4(0.0);', 1)
	ep.text = s
if s.count('oGlow') != 2:
	print('build5: AVISO, edges_mat_pixel: glow sin poner')

# material de sombra: el vertex del relleno (mismo crecimiento) proyectado con la matriz de la luz
GLP = '	gl_Position = uTDMats[TDCameraIndex()].proj * (uTDMats[TDCameraIndex()].cam * vec4(Wp, 1.0));'
fvt = fv.text
if fvt.count(GLP) != 1:
	print('build5: AVISO, no encuentro la proyección en fill_mat_vertex')
SH_V = ('// shadow_mat (vertex): el de fill_mat (fill_mat_vertex) con la proyección de la luz; se rehace con build5' + chr(10) +
		'uniform vec4 uLV0;' + chr(10) + 'uniform vec4 uLV1;' + chr(10) + 'uniform vec4 uLV2;' + chr(10) + 'uniform vec4 uLV3;' + chr(10) +
		'out float vZ;' + chr(10) +
		fvt.replace(GLP, '''	vec4 lp = vec4(dot(uLV0, vec4(Wp, 1.0)), dot(uLV1, vec4(Wp, 1.0)), dot(uLV2, vec4(Wp, 1.0)), dot(uLV3, vec4(Wp, 1.0)));
	vZ = lp.z * 0.5 + 0.5;
	gl_Position = vec4(lp.xy, vZ, 1.0);         // el Render TOP recorta z fuera de 0..1 (#520)'''))
SH_P = '''// shadow_mat (pixel): profundidad 0..1 en R (Emerge: nada bajo el suelo)
uniform vec4 uGrow;
in float vZ;
in float vYw;
out vec4 fragColor;
void main()
{
	if (int(uGrow.x + 0.5) == 2 && vYw < 0.0) discard;
	fragColor = vec4(vZ, 0.0, 0.0, 1.0);
}
'''
GR_V = '''// ground_mat (vertex): un quad en y = 0 alrededor del edificio (solo la sombra)
uniform vec4 uGround;   // x, z del centro, w = semilado
out vec3 vW;
void main()
{
	vec3 t = TDPos();
	vW = vec3(uGround.x + t.x * 2.0 * uGround.w, 0.0, uGround.z + t.y * 2.0 * uGround.w);
	gl_Position = uTDMats[TDCameraIndex()].proj * (uTDMats[TDCameraIndex()].cam * vec4(vW, 1.0));
}
'''
GR_P = '''// ground_mat (pixel): solo la sombra del edificio en el suelo, sobre transparente (premultiplicado)
''' + SHADOW + '''in vec3 vW;
layout(location = 0) out vec4 oFragColor;
layout(location = 1) out vec4 oGlow;
void main()
{
	TDCheckDiscard();
	float s = (1.0 - ShadowLit(vW, 1.0)) * uShadow.y;
	if (s < 0.003) discard;
	oFragColor = TDOutputSwizzle(vec4(uShadowCol.rgb * 0.3 * s, s));
	oGlow = vec4(0.0);
}
'''
GLOW_P = '''// glow_comp: el render + el glow (blur del buffer 1) sumado, premultiplicado
uniform vec4 uGlowAmt;
out vec4 fragColor;
void main()
{
	vec4 b = texture(sTD2DInputs[0], vUV.st);
	vec3 g = texture(sTD2DInputs[1], vUV.st).rgb * uGlowAmt.x;
	float ga = clamp(max(g.r, max(g.g, g.b)), 0.0, 1.0);
	fragColor = TDOutputSwizzle(vec4(b.rgb + g, b.a + ga * (1.0 - b.a)));
}
'''

fm = comp.op('fill_mat')
def material(name, vtxt, ptxt, x, y, blend=True):
	vd = make(textDAT, name + '_vertex', x - 175, y)
	vd.par.language = 'glsl'
	vd.text = vtxt
	pd = make(textDAT, name + '_pixel', x - 175, y - 125)
	pd.par.language = 'glsl'
	pd.text = ptxt
	m = make(glslMAT, name, x, y)
	setpar(m, 'vdat', vd.name)
	setpar(m, 'pdat', pd.name)
	setpar(m, 'glslversion', fm.par.glslversion.eval())
	setpar(m, 'blending', blend)
	if blend:
		setpar(m, 'srcblend', 'one')
		setpar(m, 'destblend', 'omsa')
	setpar(m, 'cullface', 'neither')
	return m

smat = material('shadow_mat', SH_V, SH_P, 975, 450, blend=False)
gmat = material('ground_mat', GR_V, GR_P, 975, 150)

def set_uniform(m, uname, exprs):
	"""Crea o actualiza un bloque de la página Vectors por nombre (sin tocar los demás)."""
	idx = None
	for i in range(m.seq.vec.numBlocks):
		if getattr(m.par, 'vec%dname' % i).eval() == uname:
			idx = i
			break
	if idx is None:
		idx = m.seq.vec.numBlocks
		m.seq.vec.numBlocks = idx + 1
		setpar(m, 'vec%dname' % idx, uname)
	for cn, e in zip('xyzw', tuple(exprs) + (None,) * (4 - len(exprs))):
		pv = getattr(m.par, 'vec%dvalue%s' % (idx, cn))
		if e is None:
			pv.mode = ParMode.CONSTANT
			pv.val = 0
		else:
			pv.expr = e
			pv.mode = ParMode.EXPRESSION

def set_sampler(m, sname, top):
	idx = None
	for i in range(m.seq.sampler.numBlocks):
		if getattr(m.par, 'sampler%dname' % i).eval() == sname:
			idx = i
			break
	if idx is None:
		idx = m.seq.sampler.numBlocks
		m.seq.sampler.numBlocks = idx + 1
		setpar(m, 'sampler%dname' % idx, sname)
	setpar(m, 'sampler%dtop' % idx, top)

def copy_uniform(src, dst, uname):
	for i in range(src.seq.vec.numBlocks):
		if getattr(src.par, 'vec%dname' % i).eval() == uname:
			set_uniform(dst, uname, tuple(getattr(src.par, 'vec%dvalue%s' % (i, cn)).expr or None for cn in 'xyzw'))
			return
	print('build5: AVISO, %s no tiene %s' % (src.name, uname))

P_ = 'parent().par.'
L_ = "op('ldata')['%s']"
A_ = "op('anim')['%s']"
LV = [('uLV%d' % r, tuple(L_ % ('lv%d' % (r * 4 + c)) for c in range(4))) for r in range(4)]
SHU = [('uShadow', (U + 'shadows_on(parent())', P_ + 'Shadowopacity', P_ + 'Shadowsoft', '0.0015')),
	   ('uShadowCol', tuple(P_ + 'Shadowcolor' + c for c in 'rgb'))] + LV
for uname, ex in [('uNight', (P_ + 'Coverage', P_ + 'Brightvar', P_ + 'Coolmix', P_ + 'Seed.eval() % 9973')),
				  ('uNight2', (A_ % 'nstep', U + 'change_amt(parent())', P_ + 'Flicker', A_ % 'ntime')),
				  ('uNightWall', tuple(P_ + 'Nightwall' + c for c in 'rgb')),
				  ('uWarm', tuple(P_ + 'Warmcolor' + c for c in 'rgb')),
				  ('uCool', tuple(P_ + 'Coolcolor' + c for c in 'rgb')),
				  ('uLine', tuple(U + 'line_col(parent(), %d)' % i for i in range(4)))] + SHU:
	set_uniform(fm, uname, ex)
set_uniform(comp.op('edges_mat'), 'uLineCol', tuple(U + 'line_col(parent(), %d)' % i for i in range(4)))
for uname in ('uGeo', 'uGrow', 'uGrow2', 'uGrow3'):
	copy_uniform(fm, smat, uname)
for uname, ex in LV:
	set_uniform(smat, uname, ex)
for uname, ex in SHU + [('uGround', (L_ % 'gx', None, L_ % 'gz', L_ % 'gr'))]:
	set_uniform(gmat, uname, ex)
set_sampler(smat, 'sGeo', 'geo_data')

# ---------------------------------------------------------------------------
# 4. Red: sombra (geometría propia), suelo, glow
# ---------------------------------------------------------------------------
fg = comp.op('fill_geo')
old = comp.op('shadow_geo')
if old is not None:
	old.destroy()
shg = comp.copy(fg, name='shadow_geo')
shg.nodeX, shg.nodeY = 1150, 450
setpar(shg, 'material', 'shadow_mat')
setexpr(shg, 'numinstances', fg.par.numinstances.expr)
setpar(shg, 'drawpriority', 0)

sr = make(renderTOP, 'shadow_render', 1325, 450)
setpar(sr, 'geometry', 'shadow_geo')
setpar(sr, 'camera', 'cam1')
setpar(sr, 'lights', '')
setpar(sr, 'outputresolution', 'custom')
setpar(sr, 'resolutionw', 1280)                          # 1280: límite de la licencia no comercial
setpar(sr, 'resolutionh', 1280)
setpar(sr, 'format', 'mono32float')
setpar(sr, 'antialias', 'aa1')
for c_ in ('bgcolorr', 'bgcolorg', 'bgcolorb', 'bgcolora'):
	setpar(sr, c_, 1.0)
setpar(sr, 'cullface', 'neither')
sn = make(constantTOP, 'shadow_none', 1325, 300)
for c_, v in (('colorr', 1), ('colorg', 1), ('colorb', 1), ('alpha', 1)):
	setpar(sn, c_, v)
setpar(sn, 'outputresolution', 'custom')
setpar(sn, 'resolutionw', 4)
setpar(sn, 'resolutionh', 4)
setpar(sn, 'format', 'mono32float')
ssw = make(switchTOP, 'shadow_sw', 1500, 375)
connect(ssw, 0, sn)
connect(ssw, 1, sr)
setexpr(ssw, 'index', U + 'shadows_on(parent())')
set_sampler(fm, 'sShadow', 'shadow_sw')
set_sampler(gmat, 'sShadow', 'shadow_sw')

gg = make(geometryCOMP, 'ground_geo', 1150, 150)
for o_ in list(gg.children):
	if o_.name != 'quad':
		o_.destroy()
qd = make(rectangleSOP, 'quad', 0, 0, gg)
qd.render = qd.display = True
setpar(gg, 'material', 'ground_mat')
setpar(gg, 'drawpriority', 0)

r1 = comp.op('render1')
setexpr(r1, 'geometry', U + 'geos(parent())')
setexpr(r1, 'numcolorbufs', "2 if %snight(parent()) else 1" % U)

# glow: buffer 1 del render → blur → suma (Switch: con Glow 0 o sin Night no cocina)
rs = make(renderselectTOP, 'glow_sel', 1150, -150)
setpar(rs, 'top', 'render1')
setpar(rs, 'bufferindex', 1)
gb = make(blurTOP, 'glow_blur', 1325, -150)
connect(gb, 0, rs)
setexpr(gb, 'size', P_ + 'Glowsize')
setpar(gb, 'extend', 'zero')
gpd = make(textDAT, 'glow_pixel', 1325, -300)
gpd.par.language = 'glsl'
gpd.text = GLOW_P
gc = make(glslTOP, 'glow_comp', 1500, -150)
connect(gc, 0, r1)
connect(gc, 1, gb)
setpar(gc, 'pixeldat', 'glow_pixel')
setpar(gc, 'format', 'rgba16float')
for d_ in list(gc.docked):
	if d_ is not gpd:
		d_.destroy()
set_uniform(gc, 'uGlowAmt', (P_ + 'Glow',))
osw = make(switchTOP, 'out_sw', 1675, -50)
connect(osw, 0, r1)
connect(osw, 1, gc)
setexpr(osw, 'index', U + 'glow_on(parent())')
nu = comp.op('null_out')
connect(nu, 0, osw)

# ---------------------------------------------------------------------------
# 5. Audio + Modulate comunes (audiomod.install): solo lo que leen shaders y cámara (#514)
# ---------------------------------------------------------------------------
AUDIOMOD = '''# audiomod: audio y Modulate comunes de la librería.
# - Audio: 4 bandas (Low / Mid / High / Full) desde la entrada propia del módulo (audio en bruto o niveles) o desde
#   un audioCTRL del proyecto elegido en el panel (sin cable). Gate, Smooth, Trim por banda, golpes en una banda.
# - Modulate: 6 slots (Target, Source, Min / Max, Every, Steps); Source = Audio Low / Mid / High / Full, Beat Pulse,
#   Beat Random, LFO o Ramp. Solo las expresiones de los pars que lleva un slot pasan por val() (route).
# Se inserta en cada módulo con tools/splice_module.py (bloque AUDIOMOD) en un Text DAT 'audiomod'.
# Fuente: builds/_shared/audiomod_module.py. install(comp, cfg) crea / actualiza las páginas Audio y Modulate y la
# red am_* (crece hacia arriba desde cfg['pos']: filtros, niveles a +200, golpes a +350; re-ejecutable, sin destruir páginas: los valores del usuario se conservan). El resto son las funciones
# que leen las expresiones del módulo.
import math
import re
import zlib

VERSION = '1.2'          # 1.1: install(..., {'modulate': False}) = solo la página Audio
                         # 1.2: la búsqueda del audioCTRL no enlaza con los demás módulos y, sin ninguno, va a ~1 por segundo
SLOTS = 6
BANDS = ('low', 'mid', 'high', 'full')
BAND_LABELS = ('Low', 'Mid', 'High', 'Full')
SRC = (['off', 'low', 'mid', 'high', 'full', 'pulse', 'random', 'lfo', 'ramp'],
	   ['Off', 'Audio Low', 'Audio Mid', 'Audio High', 'Audio Full', 'Beat Pulse', 'Beat Random', 'LFO', 'Ramp'])
EV = (['0.25', '0.5', '1', '2', '4', '8', '16', '32'], ['1/4', '1/2', '1', '2', '4', '8', '16', '32'])
# compensación interna en Raw (× Gain): la música tiene menos energía en medios y agudos que en graves.
# Medido con música (p90 del RMS con cortes 200 / 2500 Hz: graves 0,39, medios 0,14, agudos 0,03): con Gain 2 y
# Trim 1 las tres bandas llegan a ~0,6–0,8 en los golpes.
RAW_COMP = [1.0, 2.5, 10.0, 1.0]
HIT_MIN = 0.12            # segundos mínimos entre golpes
RETRY = 1.0               # segundos entre búsquedas del audioCTRL mientras no se encuentra
STATE = {}


def state(comp):
	return STATE.setdefault(comp.path, {})


def pv(comp, name, default=None):
	p = getattr(comp.par, name, None)
	return p.eval() if p is not None else default


def cfg(comp):
	"""{'input': nombre del In CHOP de audio}: Table DAT am_cfg (viaja en el .tox; el storage lo vacía el export)."""
	s = state(comp)
	c = s.get('cfg')
	if c is None:
		c = {'input': 'in2'}
		t = comp.op('am_cfg')
		if t is not None:
			for r in t.rows():
				if len(r) >= 2:
					c[r[0].val] = r[1].val
		s['cfg'] = c
	return c


def targets(comp):
	"""[(key, label, par)] de los destinos de Modulate: el menú de M1 Target; key = par en minúsculas."""
	q = getattr(comp.par, 'M1target', None)
	if q is None:
		return []
	return [(k, l, k.capitalize()) for k, l in zip(q.menuNames, q.menuLabels)]


def _keys(comp):
	s = state(comp)
	k = s.get('keys')
	if k is None:
		t = targets(comp)
		k = ({x[2]: x[0] for x in t}, {x[0]: x[2] for x in t})
		s['keys'] = k
	return k


# ---- reloj ----
def beats(comp):
	n = comp.op('null_beats')
	if n is not None and n.numChans:
		return float(n[0].eval())
	lc = comp.op('libclock')
	return lc.module.beats() if lc is not None else 0.0


def bps(comp):
	u = comp.op('util')
	try:
		return float(u.module.bps(comp))
	except Exception:
		pass
	try:
		return float(op('/local/time').par.tempo.eval()) / 60.0
	except Exception:
		return 2.0


# ---- audioCTRL del proyecto (sin cable) ----
def _is_ctrl(o):
	p = getattr(o.par, 'Module', None)
	return p is not None and str(p.eval()).startswith('audioCTRL')


def _scope(comp):
	"""El COMP de proyecto que contiene al módulo (/project1 o el que sea): ahí se buscan los audioCTRL."""
	r = comp
	while r.parent() is not None and r.parent().parent() is not None:
		r = r.parent()
	return r


def ctrl_list(comp):
	"""audioCTRL del proyecto: primero los hermanos del módulo, después el resto."""
	# el filtro va en key=: mirar el par Module de cada COMP fuera de findChildren deja una dependencia (una línea en la
	# red) con todos los módulos del proyecto; así solo queda con los audioCTRL
	out = comp.parent().findChildren(type=COMP, depth=1, key=_is_ctrl)
	return out + [o for o in _scope(comp).findChildren(type=COMP, key=_is_ctrl) if o not in out]


def ctrl_name(comp, o):
	return o.name if o.parent() == comp.parent() else comp.parent().relativePath(o)


class _Menu:
	def __init__(self, names):
		self.menuNames = names
		self.menuLabels = names


def ctrl_menu(comp):
	"""menuSource del par Audioctrl: se evalúa al abrir el desplegable (lista viva)."""
	try:
		return _Menu([ctrl_name(comp, o) for o in ctrl_list(comp)])
	except Exception:
		return _Menu([])


def ctrl_op(comp):
	"""El audioCTRL elegido (vacío = el primero que se encuentre) o None. Encontrado, no se busca más mientras exista;
	si se pierde, se busca al momento y después cada RETRY s (cada módulo con su ritmo: no todos en el mismo frame)."""
	name = str(pv(comp, 'Audioctrl', '')).strip()
	s = state(comp)
	hit = s.get('ctrl')
	now = absTime.seconds
	if hit is not None and hit[0] == name:
		if hit[1]:
			o = op(hit[1])
			if o is not None and _is_ctrl(o):
				return o
		elif now < hit[2]:
			return None
	o = None
	if name:
		o = comp.parent().op(name)
		if o is not None and not _is_ctrl(o):
			o = None
	if o is None:
		lst = ctrl_list(comp)
		if name:
			lst = [x for x in lst if x.name == name] or []
		o = lst[0] if lst else None
	s['ctrl'] = (name, o.path if o is not None else '', now + RETRY * (1.0 + 0.5 * (zlib.crc32(comp.path.encode()) % 997) / 997.0))
	return o


# ---- niveles (0..1) por banda ----
def _input(comp):
	return comp.op(cfg(comp).get('input', 'in2'))


def mode(comp):
	"""'off', 'ctrl', 'raw' o 'level' (lo que se está usando ahora)."""
	p = comp.par
	if not p.Audio.eval():
		return 'off'
	if p.Audiosource.eval() == 'ctrl':
		return 'ctrl'
	c = _input(comp)
	if c is None or not c.numChans:
		return 'off'
	m = p.Audioinput.eval()
	if m == 'auto':
		m = 'raw' if c.rate > 1000 else 'level'
	return m


def _chan(c, name):
	try:
		ch = c[name]
		return float(ch.eval()) if ch is not None else None
	except Exception:
		return None


def raw_levels(comp):
	"""(low, mid, high, full) antes de Gate, 0..1. Una vez por frame (lo piden 5 expresiones)."""
	s = state(comp)
	f = absTime.frame
	hit = s.get('raw')
	if hit is not None and hit[0] == f:
		return hit[1]
	p = comp.par
	m = mode(comp)
	v = [0.0, 0.0, 0.0, 0.0]
	try:
		if m == 'ctrl':
			o = ctrl_op(comp)
			if o is not None:
				b, l = o.op('bandsOut'), o.op('level_name')
				for k in range(3):
					v[k] = _chan(b, 'band%d' % (k + 1)) or 0.0
				v[3] = _chan(l, 'level') or 0.0
		elif m == 'raw':
			n = comp.op('am_rms')
			if n is not None and n.numChans >= 4:
				g = p.Audiogain.eval()
				v = [float(n[k].eval()) * g * RAW_COMP[k] for k in range(4)]
		elif m == 'level':
			c = _input(comp)
			name = p.Audiochan.eval().strip()
			bands = [_chan(c, 'band%d' % (k + 1)) for k in range(3)]
			full = _chan(c, name) if name else _chan(c, 'level')
			if full is None:
				full = float(c[0].eval())
			v = [b if b is not None else full for b in bands] + [full]
	except Exception:
		v = [0.0, 0.0, 0.0, 0.0]
	if m in ('ctrl', 'raw', 'level'):
		for k, t in enumerate(('Lowtrim', 'Midtrim', 'Hightrim')):
			v[k] *= p[t].eval()
	v = tuple(min(max(x, 0.0), 1.0) for x in v)
	s['raw'] = (f, v)
	return v


def gated(comp, k):
	"""Banda k (0 low … 3 full) tras el Gate. Con Audio Off no lee nada (no crea dependencias)."""
	if not comp.par.Audio.eval():
		return 0.0
	g = comp.par.Audiogate.eval()
	v = raw_levels(comp)[k]
	return 0.0 if v <= g else (v - g) / max(1.0 - g, 1e-4)


def hit_in(comp):
	"""Lo que mira el detector de golpes: la banda Hit Band tras el Gate, menos Hit Level (> 0 = golpe)."""
	if not comp.par.Audio.eval():
		return -1.0
	return gated(comp, BANDS.index(comp.par.Hitband.eval())) - comp.par.Hitlevel.eval()


def band(comp, name):
	"""Nivel final (tras Gate y Smooth) de 'low' / 'mid' / 'high' / 'full'. 0 con Audio Off."""
	if not comp.par.Audio.eval():
		return 0.0
	n = comp.op('am_level')
	return float(n[name].eval()) if n is not None and n.numChans >= 4 else 0.0


def level(comp):
	return band(comp, 'full')


# ---- golpes ----
def on_hit(comp):
	"""Desde am_exec_hit: golpe de audio (mínimo HIT_MIN s entre golpes)."""
	now = absTime.seconds
	s = state(comp)
	if now - s.get('hit_t', -1e9) < HIT_MIN:
		return
	s['hit_t'] = now
	s['hits'] = s.get('hits', 0) + 1
	comp.op('hit').par.const0value = s['hits'] % 65536
	try:
		comp.par.Hits.val = s['hits']
	except Exception:
		pass
	u = comp.op('util')
	f = getattr(u.module, 'on_hit_extra', None) if u is not None else None
	if f is not None:
		f(comp)


def hit_count(comp):
	return int(comp.op('hit')['n'].eval())


def hit_age(comp):
	"""Segundos desde el último golpe (lee absTime: solo llamarla con la opción que la usa activa)."""
	return absTime.seconds - state(comp).get('hit_t', -1e9)


def hits_live(comp):
	"""¿Hay golpes posibles? (Audio On con algo que leer). Si no, lo que va por golpes vuelve a beats."""
	return mode(comp) != 'off'


# ---- Modulate ----
def mod_slot(comp, name):
	"""Primer slot activo cuyo Target es el par (0 = ninguno). Solo lee Target / Source: sin tiempo."""
	key = _keys(comp)[0].get(name)
	if key is None:
		return 0
	p = comp.par
	for i in range(1, SLOTS + 1):
		if p['M%dtarget' % i].eval() == key and p['M%dsrc' % i].eval() != 'off':
			return i
	return 0


def _acts(comp, i):
	"""¿El slot i actúa? (una fuente de audio con Audio Off no: manda el par)."""
	return not (comp.par['M%dsrc' % i].eval() in BANDS and not comp.par.Audio.eval())


def modded(comp, name):
	"""¿Lo lleva un slot ahora? (atenúa el par en su página)."""
	i = mod_slot(comp, name)
	return i > 0 and _acts(comp, i)


def _smooth(x):
	x = min(max(x, 0.0), 1.0)
	return x * x * (3.0 - 2.0 * x)


def _hash01(k, salt, seed):
	h = (int(k) * 374761393 + int(salt) * 668265263 + int(seed) * 2246822519) & 0xFFFFFFFF
	h = ((h ^ (h >> 13)) * 1274126177) & 0xFFFFFFFF
	h ^= h >> 16
	return (h & 0xFFFFFF) / float(0x1000000)


def mod_phase(comp, i):
	"""(nº de ciclo o disparo, fase 0..1). Pulse / Random con Trigger = Audio Hit: el nº de golpe y el tiempo desde
	él en intervalos de Every (sin audio, beats)."""
	p = comp.par
	ev = max(float(p['M%devery' % i].eval()), 0.0625)
	src = p['M%dsrc' % i].eval()
	if src in ('pulse', 'random') and p.Modtrigger.eval() == 'hit' and hits_live(comp):
		since = hit_age(comp) * bps(comp)
		return hit_count(comp), min(max(since / ev, 0.0), 1.0)
	b = beats(comp) / ev
	k = math.floor(b)
	return int(k), b - k


def mod_value(comp, i):
	"""0..1 de la fuente del slot i (antes de Min / Max)."""
	p = comp.par
	src = p['M%dsrc' % i].eval()
	if src in BANDS:
		v = band(comp, src)
	else:
		k, ph = mod_phase(comp, i)
		if src == 'lfo':
			v = 0.5 - 0.5 * math.cos(ph * 2.0 * math.pi)
		elif src == 'ramp':
			v = ph
		elif src == 'pulse':
			v = max(0.0, 1.0 - ph / max(p.Moddecay.eval(), 1e-3)) ** 2
		else:
			seed = pv(comp, 'Seed', 0)
			r1 = _hash01(k, 100 + i, seed)
			g = p.Modglide.eval()
			if g > 0.0:
				r0 = _hash01(k - 1, 100 + i, seed)
				v = r0 + (r1 - r0) * _smooth(ph / g)
			else:
				v = r1
	n = int(p['M%dsteps' % i].eval())
	if n >= 2:
		v = round(v * (n - 1)) / (n - 1)
	return v


def val(comp, name):
	"""El par tal cual, o su Modulate: Min → Max (fuente de audio con Audio Off = el par tal cual), en sus límites."""
	base = comp.par[name]
	i = mod_slot(comp, name)
	if not i or not _acts(comp, i):
		return base.eval()
	# caché por frame: un valor modulado lo piden a menudo varias expresiones (ya depende del tiempo)
	c = state(comp).setdefault('modcache', {})
	f = absTime.frame
	hit = c.get(name)
	if hit is not None and hit[0] == f:
		return hit[1]
	p = comp.par
	lo, hi = p['M%dmin' % i].eval(), p['M%dmax' % i].eval()
	v = lo + (hi - lo) * mod_value(comp, i)
	if base.clampMin:
		v = max(v, base.min)
	if base.clampMax:
		v = min(v, base.max)
	c[name] = (f, v)
	return v


def mod_src(comp, name):
	"""Source del slot que lleva el par ('off' si ninguno actúa)."""
	i = mod_slot(comp, name)
	return comp.par['M%dsrc' % i].eval() if i and _acts(comp, i) else 'off'


def mod_ranges(comp, i=None, reset=False):
	"""Rango de los sliders Min / Max = el de su Target; reset (al cambiar de Target): Min / Max a ese rango."""
	k2p = _keys(comp)[1]
	for j in ((i,) if i else range(1, SLOTS + 1)):
		pn = k2p.get(comp.par['M%dtarget' % j].eval())
		base = getattr(comp.par, pn, None) if pn else None
		if base is None:
			continue
		for suf in ('min', 'max'):
			q = comp.par['M%d%s' % (j, suf)]
			q.normMin, q.normMax = base.normMin, base.normMax
			if reset:
				q.val = base.normMin if suf == 'min' else base.normMax


# route: las expresiones de los pars que lleva un slot leen val(); las demás, el par directo (sin coste)
_RX = {}


def _rx(names):
	key = tuple(names)
	r = _RX.get(key)
	if r is None:
		alt = '(' + '|'.join(re.escape(n) for n in names) + ')'
		e = re.escape
		B = chr(92) + 'b'
		plain = re.compile(e('parent(') + '([0-9]*)' + e(').par.') + alt + B + '(' + e('.eval()') + ')?')
		viaval = re.compile(e('parent(') + '([0-9]*)' + e(").op('audiomod').module.val(parent(") + '[0-9]*' +
							e("), '") + alt + e("')"))
		legacy = re.compile(e("op('util').module.val(parent(), '") + alt + e("')"))
		r = (plain, viaval, legacy)
		_RX[key] = r
	return r


def route(comp):
	"""Reescribe las expresiones del módulo: par modulado → val(); si no, el par directo. Devuelve cuántas van por val."""
	names = [x[2] for x in targets(comp)]
	if not names:
		return 0
	plain, viaval, legacy = _rx(names)
	act = set(n for n in names if mod_slot(comp, n))
	n = 0
	for o in comp.findChildren(depth=None):
		for q in o.pars():
			if q.mode != ParMode.EXPRESSION:
				continue
			e = q.expr
			if '.par.' not in e and '.val(parent(' not in e:
				continue
			e2 = legacy.sub(lambda m: 'parent().par.%s.eval()' % m.group(1), e)
			e2 = viaval.sub(lambda m: 'parent(%s).par.%s.eval()' % (m.group(1), m.group(2)), e2)
			e2 = plain.sub(lambda m: ("parent(%s).op('audiomod').module.val(parent(%s), '%s')" % (m.group(1), m.group(1), m.group(2)))
						   if m.group(2) in act else m.group(0), e2)
			n += e2.count('.val(parent(')
			if e2 != e:
				q.expr = e2
	return n


def on_par(par):
	"""Desde am_param_exec."""
	comp = par.owner
	n = par.name
	if n[:1] == 'M' and n.endswith('target'):
		mod_ranges(comp, int(n[1:-6]), reset=True)
	if n[:1] == 'M' and (n.endswith('target') or n.endswith('src')):
		state(comp).pop('modcache', None)
		route(comp)
	if n in ('Audio', 'Audioctrl', 'Audiosource'):
		state(comp).pop('ctrl', None)


# =====================================================================================================
# install(comp, cfg): páginas Audio y Modulate + red am_* (lo llama el build del módulo)
#   cfg = {'input': 'in2', 'targets': [(key, label, par)...], 'defaults': [key × SLOTS],
#          'audio_extra': [pars del módulo en la página Audio, tras Hit Level], 'pos': (x, y),
#          'legacy_ops': [OPs del bloque de audio anterior], 'legacy_level': [(par viejo, target key, 'add' | 'mul' | 'fade')],
#          'legacy_slots': [{'key', 'src', 'min', 'max', 'every'}] (bloques fijos de Modulate), 'legacy_pars': {par: valor},
#          'legacy_chop': nombre del par OP 'Audio CHOP' de la versión anterior,
#          'modulate': False = solo la página Audio y la red am_* (módulos de solo golpes: targets puede ir vacío)}
# =====================================================================================================
def _warn(msg):
	print('audiomod: AVISO, ' + msg)


def _get(page, name, kind, label):
	"""Crea el par si falta (o si es de otro tipo) y le pone el label; conserva el valor si ya existía."""
	comp = page.owner
	p = getattr(comp.par, name, None)
	if p is not None and p.style != kind:
		try:
			p.destroy()
		except Exception as e:
			_warn('%s: %s' % (name, e))
		p = None
	new = p is None
	if new:
		f = {'Float': page.appendFloat, 'Int': page.appendInt, 'Toggle': page.appendToggle, 'Menu': page.appendMenu,
			 'StrMenu': page.appendStrMenu, 'Str': page.appendStr, 'Pulse': page.appendPulse}[kind]
		p = f(name, label=label)[0]
	p.label = label
	return p, new


def _num(page, name, label, default, lo, hi, clamp=(True, True), kind='Float'):
	p, new = _get(page, name, kind, label)
	p.normMin, p.normMax = lo, hi
	p.clampMin, p.clampMax = clamp
	if clamp[0]:
		p.min = lo
	if clamp[1]:
		p.max = hi
	p.default = default
	if new:
		p.val = default
	return p


def _menu(page, name, label, names, labels, default):
	p, new = _get(page, name, 'Menu', label)
	old = str(p.eval()) if not new else None
	p.menuNames, p.menuLabels = names, labels
	p.default = default
	if new or old not in names:
		p.val = default
	else:
		p.val = old
	return p


def _toggle(page, name, label, default):
	p, new = _get(page, name, 'Toggle', label)
	p.default = default
	if new:
		p.val = default
	return p


def _readonly(page, name, label, kind='Float'):
	p, new = _get(page, name, kind, label)
	p.readOnly = True
	return p


def _page(comp, name):
	for pg in comp.customPages:
		if pg.name == name:
			return pg
	return comp.appendCustomPage(name)


def _make(comp, optype, name, x, y):
	o = comp.op(name)
	if o is not None and o.OPType != optype.__name__:
		o.destroy()
		o = None
	if o is None:
		o = comp.create(optype, name)
	o.nodeX, o.nodeY = x, y
	o.viewer = False                                # con el visor abierto en el editor, cocinaría cada frame
	return o


def _connect(dst, idx, src):
	ic = dst.inputConnectors[idx]
	if ic.connections and ic.connections[0].owner != src:
		ic.disconnect()
	if not ic.connections:
		ic.connect(src)


def _set(o, name, v):
	p = getattr(o.par, name, None)
	if p is None:
		_warn('%s no tiene par %s' % (o.path, name))
		return
	p.val = v


def _expr(o, name, e):
	p = getattr(o.par, name, None)
	if p is None:
		_warn('%s no tiene par %s' % (o.path, name))
		return
	p.expr = e
	p.mode = ParMode.EXPRESSION


def _when(comp, names, e):
	for n in names:
		p = getattr(comp.par, n, None)
		if p is not None:
			p.enableExpr = e


CB = """def onOffToOn(channel, sampleIndex, val, prev):
	op('audiomod').module.on_hit(parent())
	return

def whileOn(channel, sampleIndex, val, prev):
	return

def onOnToOff(channel, sampleIndex, val, prev):
	return

def whileOff(channel, sampleIndex, val, prev):
	return

def onValueChange(channel, sampleIndex, val, prev):
	return
"""

PE = """def onValueChange(par, prev):
	op('audiomod').module.on_par(par)
	return

def onPulse(par):
	return
"""


NO_PAGES = ('Audio', 'Modulate', 'About', 'Tempo', 'Output', 'Presets', 'Looks', 'View')
NO_PARS = ('Bpm', 'Seed', 'Bypass', 'Version')
_RXR = []


def _rx_reads():
	"""Nombres de par leídos en el código Python de un DAT (comp.par.X / p.X / par['X'])."""
	if not _RXR:
		_RXR.append(re.compile("[.]par[.]([A-Z][a-z0-9]*)"))
		_RXR.append(re.compile("par[[]['" + chr(34) + "]([A-Z][a-z0-9]*)['" + chr(34) + "][]]"))
		_RXR.append(re.compile("(?<![A-Za-z0-9_])p[.]([A-Z][a-z0-9]*)[.]eval"))
	return _RXR


def foreign_reads(comp, skip=()):
	"""Pars que lee el Python de otros DATs del módulo (callbacks de Script OPs, motores insertados…): Modulate no los
	alcanza (route solo reescribe expresiones; val solo lo llama el util), así que no se ofrecen como destino."""
	out = set()
	for d in comp.findChildren(type=DAT, depth=None):
		n = d.name
		if n in ('util', 'audiomod', 'libclock') or n in skip or n.startswith(('build', 'diag')) or d.family != 'DAT':
			continue
		try:
			t = d.text
		except Exception:
			continue
		if '.par' not in t and 'p.' not in t:
			continue
		for rx in _rx_reads():
			out.update(rx.findall(t))
	return out


def auto_targets(comp, c):
	"""Todos los Float del módulo (y los Int de c['int_ok']) de sus páginas de contenido, en el orden del panel, con la
	página delante en la etiqueta. Fuera: Audio / Modulate / Tempo / Output…, solo lectura, expresiones, Seed / BPM y
	lo que lee Python fuera del util."""
	no_pages = set(NO_PAGES) | set(c.get('no_pages', ()))
	no_pars = set(NO_PARS) | set(c.get('no_pars', ())) | foreign_reads(comp, tuple(c.get('val_dats', ())))
	ints = set(c.get('int_ok', ()))
	out = []
	for pg in comp.customPages:
		if pg.name in no_pages:
			continue
		for q in pg.pars:
			if q.readOnly or q.name in no_pars or q.mode != ParMode.CONSTANT:
				continue
			if q.style == 'Float' or (q.style == 'Int' and q.name in ints):
				lab = q.label
				if len(q.tuplet) > 1:            # Position X / Y / Z (o 1 / 2 si no es un vector)
					lab += ' ' + ('XYZW' if len(q.tuplet) <= 4 else '1234')[q.vecIndex]
				out.append((q.name.lower(), '%s · %s' % (pg.name, lab), q.name))
	return out


PV_MARK = '# ---- audiomod: pv por val ----'
PV_TXT = chr(10).join([PV_MARK, 'def pv(comp, name, default=None):', chr(9) + 'p = getattr(comp.par, name, None)',
					   chr(9) + 'return default if p is None else val(comp, name)', ''])
_RXD = []


def _rx_dyn():
	if not _RXD:
		e = re.escape
		_RXD.append(re.compile(e('getattr(') + '(?:p|comp[.]par), ([^(),]+?)' + e(').eval()')))
		_RXD.append(re.compile(e('comp.par[') + '([^][,]+?)' + e('].eval()')))
	return _RXD


def util_val(comp, names, dats=()):
	"""En el util (y en los DATs de c['val_dats'], p. ej. callbacks de Script OPs), las lecturas de un par modulable
	(comp.par.X.eval() / p.X.eval() / getattr / comp.par[X], dentro de funciones con comp) pasan por val(): así
	Modulate llega también a lo que se calcula en Python. En el util solo si tiene val; en los otros, por audiomod."""
	n = 0
	for dn in ('util',) + tuple(dats):
		u = comp.op(dn)
		if u is None:
			continue
		if dn == 'util':
			if 'def val(comp, name)' not in u.text:
				continue
			fn = 'val('
		else:
			fn = "op('audiomod').module.val("
		t = u.text
		parts = t.split(chr(10) + 'def ')
		for k in range(1, len(parts)):
			head = parts[k].split(chr(10), 1)[0]
			if '(comp' not in head or head.startswith('val('):
				continue
			body = parts[k]
			for nm in names:
				for pre in ('comp.par.', 'p.'):
					a = pre + nm + '.eval()'
					if a in body:
						c = body.count(a)
						rep_ = fn + "comp, '%s')" % nm
						if pre == 'p.':          # solo el p del par: (?<![A-Za-z0-9_.])
							body = re.sub('(?<![A-Za-z0-9_.])' + re.escape(a), lambda m, r=rep_: r, body)
						else:
							body = body.replace(a, rep_)
						n += c
			# nombres calculados: getattr(p, X).eval() / getattr(comp.par, X).eval() / comp.par[X].eval()
			for rx in _rx_dyn():
				body, c = rx.subn(lambda m: fn + 'comp, %s)' % m.group(1), body)
				n += c
			parts[k] = body
		t2 = (chr(10) + 'def ').join(parts)
		# pv(comp, name, default) de los módulos que leen por nombre (gradientGEN): por val si existe el par
		if dn == 'util' and 'def pv(comp, name' in t2 and PV_MARK not in t2:
			t2 = t2.rstrip() + chr(10) * 3 + PV_TXT
		if t2 != t:
			u.text = t2
	return n


def relink(comp):
	"""Para los builds que se ejecutan después de install y reescriben el util o un DAT de val_dats (o añaden
	expresiones): vuelve a pasar sus lecturas por val() y a enrutar las expresiones."""
	cf = cfg(comp)
	n = 0
	if cf.get('auto') == '1':
		n = util_val(comp, [x[2] for x in targets(comp)], tuple(cf.get('val_dats', '').split()))
	return n, route(comp)


def install(comp, c):
	inp = c.get('input', 'in2')
	MOD = c.get('modulate', True)
	tl = list(c.get('targets', [])) if MOD else []
	if MOD and c.get('auto_targets'):            # la lista elegida primero; después, todos los demás números del panel
		have = set(x[2] for x in tl)
		tl += [x for x in auto_targets(comp, c) if x[2] not in have]
		lab = []                         # con la página delante también en los elegidos (la lista es larga)
		for key, l, pn in tl:
			q = getattr(comp.par, pn, None)
			pgn = q.page.name if q is not None and q.page is not None else ''
			lab.append((key, l if ' · ' in l or not pgn else '%s · %s' % (pgn, l), pn))
		tl = lab
	keys = [x[0] for x in tl]
	k2p = {x[0]: x[2] for x in tl}
	for key, lab, pn in tl:
		assert key == pn.lower(), 'audiomod: la key de %s debe ser %s' % (pn, pn.lower())
	ct = _make(comp, tableDAT, 'am_cfg', c.get('pos', (0, -800))[0] + 700, c.get('pos', (0, -800))[1] + 200)
	ct.clear()
	ct.appendRow(['input', inp])
	ct.appendRow(['auto', '1' if (MOD and c.get('auto_targets')) else '0'])
	ct.appendRow(['val_dats', ' '.join(c.get('val_dats', ()))])
	comp.unstore('am_cfg')
	state(comp).clear()
	P = comp.par

	# ---- 1. lo que hay que convertir, leído antes de tocar menús ----
	ab = getattr(P, 'Audioband', None)
	old_band = 'low' if (ab is not None and ab.eval() == 'kick') else 'full'
	old_src = {}
	for i in range(1, SLOTS + 1):
		q = getattr(P, 'M%dsrc' % i, None)
		if q is not None:
			old_src[i] = q.eval()
	old_chop = None                       # par OP 'Audio CHOP' de los módulos sin entrada de audio (patternGEN, liquid*)
	q = getattr(P, c.get('legacy_chop', ''), None) if c.get('legacy_chop') else None
	if q is not None:
		try:
			old_chop = q.eval()
		except Exception:
			old_chop = None
		q.destroy()
	legacy = []
	for old, key, how in c.get('legacy_level', []):
		q = getattr(P, old, None)
		if q is not None and q.mode == ParMode.CONSTANT and q.eval() and key in k2p:
			legacy.append((old, key, how, q.eval()))

	# ---- 2. página Audio ----
	pg = _page(comp, 'Audio')
	_toggle(pg, 'Audio', 'Enable', False)
	_menu(pg, 'Audiosource', 'Source', ['input', 'ctrl'], ['Input (%s)' % inp, 'audioCTRL (no cable)'], 'input')
	p, new = _get(pg, 'Audioctrl', 'StrMenu', 'audioCTRL (empty = first found)')
	if new:
		p.val = ''
	p.default = ''
	p.menuSource = "me.op('audiomod').module.ctrl_menu(me)"
	_menu(pg, 'Audioinput', 'Input Type', ['auto', 'level', 'raw'], ['Auto', 'Level (0-1)', 'Raw Audio'], 'auto')
	p, new = _get(pg, 'Audiochan', 'Str', 'Channel (empty = all / level)')
	p.default = ''
	_num(pg, 'Lowsplit', 'Low / Mid Split (Hz)', 200.0, 40.0, 1000.0, (True, False))
	_num(pg, 'Highsplit', 'Mid / High Split (Hz)', 2500.0, 500.0, 12000.0, (True, False))
	_num(pg, 'Audiogain', 'Gain (raw)', 2.0, 0.0, 20.0, (True, False))
	_num(pg, 'Lowtrim', 'Low Trim', 1.0, 0.0, 4.0, (True, False))
	_num(pg, 'Midtrim', 'Mid Trim', 1.0, 0.0, 4.0, (True, False))
	_num(pg, 'Hightrim', 'High Trim', 1.0, 0.0, 4.0, (True, False))
	_num(pg, 'Audiogate', 'Gate', 0.02, 0.0, 0.5)
	_num(pg, 'Audiolag', 'Smooth (s)', 0.08, 0.0, 1.0, (True, False))
	hb = _menu(pg, 'Hitband', 'Hit Band', list(BANDS), list(BAND_LABELS), 'low')
	if ab is not None:
		hb.val = old_band
	_num(pg, 'Hitlevel', 'Hit Level', 0.5, 0.0, 1.0)
	for k, b in enumerate(BAND_LABELS):
		_readonly(pg, 'Level' + BANDS[k], 'Level %s' % b)
	_readonly(pg, 'Hits', 'Hits', 'Int')
	for n in ('Audioband', 'Audiolevel'):
		q = getattr(P, n, None)
		if q is not None:
			q.destroy()
	extra = [n for n in c.get('audio_extra', []) if getattr(P, n, None) is not None]
	order = ['Audio', 'Audiosource', 'Audioctrl', 'Audioinput', 'Audiochan', 'Lowsplit', 'Highsplit', 'Audiogain',
			 'Lowtrim', 'Midtrim', 'Hightrim', 'Audiogate', 'Audiolag', 'Hitband', 'Hitlevel'] + extra + [
			'Levellow', 'Levelmid', 'Levelhigh', 'Levelfull', 'Hits']
	try:
		pg.sort(*order)
	except Exception as e:
		_warn('orden de Audio: %s' % e)
	for n in order:
		getattr(P, n).startSection = n in ('Audiosource', 'Lowsplit', 'Lowtrim', 'Hitband', 'Levellow') or bool(
			extra and n == extra[0])
	on = 'me.par.Audio'
	_when(comp, ['Audiosource', 'Lowtrim', 'Midtrim', 'Hightrim', 'Audiogate', 'Audiolag', 'Hitband', 'Hitlevel'], on)
	_when(comp, ['Audioctrl'], on + " and me.par.Audiosource == 'ctrl'")
	_when(comp, ['Audioinput', 'Audiochan'], on + " and me.par.Audiosource == 'input'")
	_when(comp, ['Lowsplit', 'Highsplit', 'Audiogain'], on + " and me.par.Audiosource == 'input' and me.par.Audioinput != 'level'")
	for k, b in enumerate(BANDS):
		q = getattr(P, 'Level' + b)
		q.expr = "me.op('am_level')['%s']" % b
		q.mode = ParMode.EXPRESSION

	# ---- 3. página Modulate ----
	if MOD:
		_modulate_page(comp, c, tl, keys, k2p)
	elif c.get('legacy_level') or c.get('legacy_slots'):
		_warn('modulate False: legacy_level / legacy_slots no se convierten')
	return _install_rest(comp, c, inp, tl, keys, k2p, legacy, old_src, old_band, old_chop, MOD)


def _modulate_page(comp, c, tl, keys, k2p):
	P = comp.par
	pg = _page(comp, 'Modulate')
	defs = list(c.get('defaults', [])) + keys * SLOTS
	order = []
	for i in range(1, SLOTS + 1):
		k = 'M%d' % i
		t = _menu(pg, k + 'target', 'Mod %d Target' % i, keys, [x[1] for x in tl], defs[i - 1])
		t.startSection = i > 1
		_menu(pg, k + 'src', 'Mod %d Source' % i, SRC[0], SRC[1], 'off')
		base = getattr(P, k2p[t.eval()])
		_num(pg, k + 'min', 'Mod %d Min' % i, base.normMin, base.normMin, base.normMax, (False, False))
		_num(pg, k + 'max', 'Mod %d Max' % i, base.normMax, base.normMin, base.normMax, (False, False))
		_menu(pg, k + 'every', 'Mod %d Every (beats)' % i, EV[0], EV[1], '1')
		_num(pg, k + 'steps', 'Mod %d Steps (0 = smooth)' % i, 0, 0, 16, (True, False), kind='Int')
		_when(comp, [k + 'min', k + 'max', k + 'steps'], "me.par.%ssrc != 'off'" % k)
		_when(comp, [k + 'every'], "me.par.%ssrc in ('pulse', 'random', 'lfo', 'ramp')" % k)
		order += [k + s for s in ('target', 'src', 'min', 'max', 'every', 'steps')]
	q = _menu(pg, 'Modtrigger', 'Pulse / Random Trigger', ['beat', 'hit'], ['Beats', 'Audio Hit'], 'beat')
	q.startSection = True
	_num(pg, 'Moddecay', 'Pulse Decay (of interval)', 1.0, 0.05, 1.0)
	_num(pg, 'Modglide', 'Random Glide (of interval)', 0.0, 0.0, 1.0)
	try:
		pg.sort(*(order + ['Modtrigger', 'Moddecay', 'Modglide']))
	except Exception as e:
		_warn('orden de Modulate: %s' % e)


def _install_rest(comp, c, inp, tl, keys, k2p, legacy, old_src, old_band, old_chop, MOD):
	P = comp.par
	# ---- 4. conversiones: Audio Level (1 banda) → la banda que usaba; Level → X viejos → slots libres ----
	for i, v in old_src.items():
		if v == 'level':
			P['M%dsrc' % i].val = old_band
			print('audiomod: Mod %d Audio Level → Audio %s' % (i, old_band.capitalize()))
	# bloques fijos de Modulate de versiones anteriores (particleGEN 2.1, shape3D 1.1, terrain3D): cada uno a un slot
	for d in (c.get('legacy_slots', []) if MOD else []):
		if d.get('src', 'off') == 'off' or d.get('key') not in k2p:
			continue
		free = [i for i in range(1, SLOTS + 1) if P['M%dsrc' % i].eval() == 'off']
		if not free:
			print('audiomod: AVISO, el Modulate de %s no se convierte: no quedan slots libres' % k2p[d['key']])
			continue
		i = free[0]
		src = old_band if d['src'] == 'level' else d['src']
		P['M%dtarget' % i].val = d['key']
		P['M%dsrc' % i].val = src
		P['M%dmin' % i].val = d.get('min', 0.0)
		P['M%dmax' % i].val = d.get('max', 1.0)
		if str(d.get('every')) in EV[0]:
			P['M%devery' % i].val = str(d['every'])
		print('audiomod: Modulate de %s → Mod %d (%s, %g → %g)' % (k2p[d['key']], i, src, d.get('min', 0.0), d.get('max', 1.0)))
	for old, key, how, k in (legacy if MOD else []):
		free = [i for i in range(1, SLOTS + 1) if P['M%dsrc' % i].eval() == 'off']
		pn = k2p[key]
		if any(P['M%dtarget' % i].eval() == key and P['M%dsrc' % i].eval() != 'off' for i in range(1, SLOTS + 1)):
			print('audiomod: AVISO, %s = %g no se convierte: %s ya lo lleva un slot' % (old, k, pn))
		elif not free:
			print('audiomod: AVISO, %s = %g no se convierte: no quedan slots libres' % (old, k))
		else:
			i = free[0]
			b = P[pn].eval()
			P['M%dtarget' % i].val = key
			P['M%dsrc' % i].val = old_band
			if how == 'fade':                       # Level → Opacity: silencio = base × (1 − k), nivel 1 = base
				P['M%dmin' % i].val = b * (1.0 - k)
				P['M%dmax' % i].val = b
			else:
				P['M%dmin' % i].val = b
				P['M%dmax' % i].val = b + k if how == 'add' else b * (1.0 + k)
			print('audiomod: %s %g → Mod %d (%s, Audio %s, %g → %g)' % (old, k, i, pn, old_band.capitalize(), P['M%dmin' % i].eval(), P['M%dmax' % i].eval()))
		q = getattr(P, old, None)
		if q is not None:
			q.destroy()
	for old, key, how in c.get('legacy_level', []):
		q = getattr(P, old, None)
		if q is not None:
			q.destroy()
	if old_chop is not None:              # apuntaba a un audioCTRL (o a algo dentro): Source = audioCTRL con ese nombre
		o, ctrl = old_chop, None
		while o is not None and ctrl is None:
			ctrl = o if (o.isCOMP and _is_ctrl(o)) else None
			o = o.parent()
		if ctrl is not None:
			P.Audiosource.val = 'ctrl'
			P.Audioctrl.val = ctrl_name(comp, ctrl)
			print('audiomod: Audio CHOP (%s) → Source = audioCTRL (%s)' % (old_chop.path, P.Audioctrl.eval()))
		else:
			print('audiomod: AVISO, Audio CHOP (%s): ahora el audio entra por %s (conectar el cable)' % (old_chop.path, inp))
	for n, v in c.get('legacy_pars', {}).items():
		q = getattr(P, n, None)
		if q is not None:
			q.val = v

	# ---- 5. red ----
	for n in c.get('legacy_ops', []):
		o = comp.op(n)
		if o is not None:
			o.destroy()
	x0, y0 = c.get('pos', (0, -800))
	i_in = comp.op(inp)
	if i_in is None:
		i_in = _make(comp, inCHOP, inp, x0, y0)
		i_in.par.label = 'audio'
	sel = _make(comp, selectCHOP, 'am_select', x0 + 175, y0)
	_connect(sel, 0, i_in)
	_expr(sel, 'channames', "parent().par.Audiochan.eval().strip() or '*'")
	mono = _make(comp, mathCHOP, 'am_mono', x0 + 350, y0)
	_connect(mono, 0, sel)
	_set(mono, 'chanop', 'avg')
	flt = []
	for j, (nm, kind, cut, src) in enumerate((('am_low', 'lowpass', 'Lowsplit', mono),
											   ('am_midhp', 'highpass', 'Lowsplit', mono),
											   ('am_high', 'highpass', 'Highsplit', mono))):
		f = _make(comp, audiofilterCHOP, nm, x0 + 525, y0 + 100 - 100 * j)
		_connect(f, 0, src)
		_set(f, 'filter', kind)
		_set(f, 'units', 'frequency')
		_expr(f, 'cutofffrequency', 'parent().par.%s' % cut)
		_set(f, 'rolloff', 24)
		flt.append(f)
	mid = _make(comp, audiofilterCHOP, 'am_mid', x0 + 700, y0)
	_connect(mid, 0, flt[1])
	_set(mid, 'filter', 'lowpass')
	_set(mid, 'units', 'frequency')
	_expr(mid, 'cutofffrequency', 'parent().par.Highsplit')
	_set(mid, 'rolloff', 24)
	mg = _make(comp, mergeCHOP, 'am_merge', x0 + 875, y0)
	for j, src in enumerate((flt[0], mid, flt[2], mono)):
		_connect(mg, j, src)
	_set(mg, 'duplicate', 'unique')
	rms = _make(comp, analyzeCHOP, 'am_rms', x0 + 1050, y0)
	_connect(rms, 0, mg)
	_set(rms, 'function', 'rmspower')
	lv = _make(comp, constantCHOP, 'am_levels', x0, y0 + 200)
	for k, b in enumerate(BANDS):
		_set(lv, 'const%dname' % k, b)
		_expr(lv, 'const%dvalue' % k, "op('audiomod').module.gated(parent(), %d)" % k)
	lg = _make(comp, lagCHOP, 'am_lag', x0 + 175, y0 + 200)
	_connect(lg, 0, lv)
	_set(lg, 'lagunit', 'seconds')
	_expr(lg, 'lag1', 'parent().par.Audiolag')
	_expr(lg, 'lag2', 'parent().par.Audiolag')
	nl = _make(comp, nullCHOP, 'am_level', x0 + 350, y0 + 200)
	_connect(nl, 0, lg)
	hi_ = _make(comp, constantCHOP, 'am_hitin', x0, y0 + 350)
	_set(hi_, 'const0name', 'hit')
	_expr(hi_, 'const0value', "op('audiomod').module.hit_in(parent())")
	hl = _make(comp, logicCHOP, 'am_hitlogic', x0 + 175, y0 + 350)
	_connect(hl, 0, hi_)
	_set(hl, 'convert', 'pos')
	nh = _make(comp, nullCHOP, 'am_hitnull', x0 + 350, y0 + 350)
	_connect(nh, 0, hl)
	_expr(nh, 'cooktype', "'always' if parent().par.Audio else 'selective'")   # el CHOP Execute no tira de su CHOP
	eh = _make(comp, chopexecuteDAT, 'am_exec_hit', x0 + 525, y0 + 350)
	eh.text = CB
	_set(eh, 'chop', 'am_hitnull')
	_set(eh, 'offtoon', True)
	_set(eh, 'valuechange', False)
	ht = _make(comp, constantCHOP, 'hit', x0 + 700, y0 + 350)     # nº de golpes (lo escribe on_hit)
	_set(ht, 'const0name', 'n')
	pe = _make(comp, parameterexecuteDAT, 'am_param_exec', x0 + 525, y0 + 200)
	pe.text = PE
	_set(pe, 'op', '..')
	_set(pe, 'pars', ' '.join(['M%d%s' % (i, s) for i in range(1, SLOTS + 1) for s in ('target', 'src') if MOD] +
						   ['Audio', 'Audioctrl', 'Audiosource']))
	_set(pe, 'valuechange', True)
	_set(pe, 'onpulse', False)

	# ---- 6. los pars que puede llevar Modulate se atenúan cuando un slot los lleva ----
	for key, lab, pn in tl:
		q = P[pn]
		e = _unmod(q.enableExpr or '')
		m = "not me.op('audiomod').module.modded(me, '%s')" % pn
		q.enableExpr = '(%s) and %s' % (e, m) if e else m
	# Modulate justo después de Audio y About al final (el resto de páginas, en su orden)
	names = [x.name for x in comp.customPages if x.name not in ('Modulate', 'About')]
	k = names.index('Audio') + 1 if 'Audio' in names else len(names)
	has_mod = 'Modulate' in [x.name for x in comp.customPages]
	names = names[:k] + (['Modulate'] if has_mod else []) + names[k:] + (['About'] if 'About' in [x.name for x in comp.customPages] else [])
	try:
		comp.sortCustomPages(*names)
	except Exception as e:
		_warn('orden de páginas: %s' % e)
	if MOD:
		mod_ranges(comp)
	nv = util_val(comp, [x[2] for x in tl], tuple(c.get('val_dats', ()))) if (MOD and c.get('auto_targets')) else 0
	n = route(comp)
	pe.cook(force=True)
	if nv:
		print('audiomod: %d lecturas del util por val()' % nv)
	if MOD:
		print('audiomod %s: Audio + Modulate (%d slots, %d destinos), %d expresiones por val' % (VERSION, SLOTS, len(tl), n))
	else:
		print('audiomod %s: solo Audio (sin Modulate)' % VERSION)
	return n


def _unmod(e):
	"""Quita el 'not …modded(me, X)' que añadió una instalación anterior (o el util de decayFX 1.1): el resto es el
	enableExpr propio del par (que se envolvió entre paréntesis)."""
	for mod in ('audiomod', 'util'):
		tag = "not me.op('%s').module.modded(me, '" % mod
		if tag in e:
			e = e[:e.index(tag)].rstrip()
			if e.endswith(' and'):
				e = e[:-4].rstrip()
				if e.startswith('(') and e.endswith(')'):
					e = e[1:-1]
			return e.strip()
	return e
'''
amd = make(textDAT, 'audiomod', -1300, -800)
amd.par.language = 'python'
amd.text = AUDIOMOD
amod = amd.module
MOD_T = [('build', 'Grow · Build', 'Build'), ('stagger', 'Grow · Stagger', 'Stagger'),
		 ('overshoot', 'Grow · Overshoot', 'Overshoot'),
		 ('zoom', 'Camera · Zoom', 'Zoom'), ('azimuth', 'Camera · Azimuth', 'Azimuth'),
		 ('elevation', 'Camera · Elevation', 'Elevation'), ('panx', 'Camera · Pan X', 'Panx'),
		 ('pany', 'Camera · Pan Y', 'Pany'), ('fov', 'Camera · FOV', 'Fov'), ('speed', 'Camera · Speed', 'Speed'),
		 ('tourzoom', 'Camera · Tour Zoom', 'Tourzoom'),
		 ('linewidth', 'Style · Line Width', 'Linewidth'), ('shade', 'Style · Shade', 'Shade'),
		 ('glasstone', 'Style · Glass Tone', 'Glasstone'), ('lightaz', 'Style · Light Azimuth', 'Lightaz'),
		 ('lightel', 'Style · Light Elevation', 'Lightel'), ('shadowopacity', 'Style · Shadow Opacity', 'Shadowopacity'),
		 ('paletteshade', 'Palette · Palette Shade', 'Paletteshade'),
		 ('coverage', 'Night · Lit Windows', 'Coverage'), ('coolmix', 'Night · Cool Mix', 'Coolmix'),
		 ('brightvar', 'Night · Brightness Variation', 'Brightvar'), ('changeamount', 'Night · Change Amount', 'Changeamount'),
		 ('flicker', 'Night · Flicker', 'Flicker'), ('glow', 'Night · Glow', 'Glow'), ('glowsize', 'Night · Glow Size', 'Glowsize')]
MOD_T = [x for x in MOD_T if getattr(comp.par, x[2], None) is not None]
MOD_DEF = ['build', 'zoom', 'coverage', 'glow', 'azimuth', 'linewidth']
NOP = [x.name for x in comp.customPages if x.name not in ('Audio', 'Modulate')]   # solo los destinos elegidos
amod.install(comp, {'auto_targets': True, 'input': 'in2', 'targets': MOD_T, 'defaults': MOD_DEF, 'pos': (-1300, -1300),
					'no_pages': NOP})

# ---------------------------------------------------------------------------
# 6. Comprobación
# ---------------------------------------------------------------------------
ldc.cook(force=True)
comp.op('anim').cook(force=True)
nu.cook(force=True)
bad = [(o.name, o.errors()) for o in comp.findChildren() if o.errors()]
print('build5: OK' if not bad else 'build5: ERRORES %s' % bad)
