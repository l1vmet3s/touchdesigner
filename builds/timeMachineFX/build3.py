# timeMachineFX — build3: Stutter / Rewind y Time Grid (fase 3)
# Ejecutar DENTRO del COMP después de build2 (build1 → build2 → build3). Idempotente; conserva el panel.
#
#   Stutter (beat repeat): al disparar (Trigger, Hold o Auto) repite los últimos Length frames durante
#     Duration: Loop / Ping-Pong / Reverse / Rewind (rebobina sin parar) / Freeze. Es un remapeo del
#     tiempo en util (EXTRA_MAP, antes de Stop Motion): los ecos y el RGB Delay lo siguen.
#   Time Grid (sustituye al primer Time Displace de mapas continuos, que con vídeo daba "cortinillas"):
#     una rejilla (Columns × Rows + Subdivide) donde cada celda muestra su propio momento del pasado:
#     patrón de retrasos (Random, Cascade X / Y, Radial, Checker, Zones), Reroll con Stagger, Glide (la
#     celda acelera / frena hasta su nuevo retraso), Scan, Freeze por celda y borde. Sustituye la región
#     <<frame … frame>> del shader de timefx: Frame() suma la edad de la celda a todas las lecturas
#     (frame principal, RGB Delay, ecos) y PostFrame() pinta el borde.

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
PATTERNS = ['random', 'cascadex', 'cascadey', 'radial', 'checker', 'zones']

# ---------------------------------------------------------------------------
# 1. Parámetros
# ---------------------------------------------------------------------------
PAGES = ('Stutter', 'Time Displace', 'Time Grid')        # Time Displace: la página de la primera versión, se borra
saved = snapshot(PAGES)
for pg in list(comp.customPages):
	if pg.name in PAGES:
		pg.destroy()

pg = comp.appendCustomPage('Stutter')
toggle(pg, 'Stenable', 'Enable', False)
pmenu(pg, 'Stmode', 'Mode', ['loop', 'pingpong', 'reverse', 'rewind', 'freeze'],
	  ['Loop', 'Ping-Pong', 'Reverse Loop', 'Rewind (tape)', 'Freeze'], 'loop')
inum(pg, 'Stlength', 'Length (frames)', 8, 1, 60)                    # lo que se repite: los últimos N frames
num(pg, 'Stspeed', 'Speed', 1.0, 0.25, 4.0)                          # 2 = repite al doble de velocidad
inum(pg, 'Stduration', 'Duration (frames)', 32, 1, 240)              # cuánto dura la repetición
pg.appendPulse('Sttrigger', label='Trigger')
pg.appendMomentary('Sthold', label='Hold (while pressed)')            # para un pad MIDI: repite mientras se pulsa
inum(pg, 'Stauto', 'Auto Every (frames, 0 = off)', 0, 0, 240)
num(pg, 'Stchance', 'Auto Chance', 1.0, 0.0, 1.0, (True, True))
inum(pg, 'Stseed', 'Seed', 1, 0, 9999)
for n in ('Stmode', 'Stlength', 'Stspeed', 'Stduration', 'Sttrigger', 'Sthold', 'Stauto'):
	comp.par[n].enableExpr = "me.par.Stenable"
comp.par.Stlength.enableExpr = "me.par.Stenable and me.par.Stmode not in ('rewind', 'freeze')"
comp.par.Stspeed.enableExpr = "me.par.Stenable and me.par.Stmode != 'freeze'"
for n in ('Stchance', 'Stseed'):
	comp.par[n].enableExpr = "me.par.Stenable and me.par.Stauto > 0"

pg = comp.appendCustomPage('Time Grid')
toggle(pg, 'Tgenable', 'Enable', False)
inum(pg, 'Tgcols', 'Columns', 6, 1, 32)
inum(pg, 'Tgrows', 'Rows', 4, 1, 32)
num(pg, 'Tgsubdiv', 'Subdivide Chance', 0.0, 0.0, 1.0, (True, True))   # partir una celda en 2×2, por nivel
inum(pg, 'Tgsublevels', 'Subdivide Levels', 1, 0, 3, (True, True))
pmenu(pg, 'Tgpattern', 'Pattern', PATTERNS, ['Random', 'Cascade X (columns)', 'Cascade Y (rows)',
											 'Radial (center out)', 'Checker', 'Zones'], 'random')
inum(pg, 'Tgdepth', 'Depth (frames)', 30, 0, 120)                      # retraso máximo de una celda
inum(pg, 'Tgoffset', 'Offset (frames)', 0, 0, 60)                      # retraso base de todas
toggle(pg, 'Tginvert', 'Invert', False)
inum(pg, 'Tgzonesize', 'Zone Size (cells)', 3, 1, 16)
num(pg, 'Tgcluster', 'Clustering', 0.7, 0.0, 1.0, (True, True))       # prob. de que una celda siga a su zona
inum(pg, 'Tgreroll', 'Reroll Every (frames, 0 = never)', 30, 0, 240)   # retrasos nuevos
num(pg, 'Tgstagger', 'Stagger', 0.0, 0.0, 1.0, (True, True))          # 0 = todas a la vez, 1 = repartidas
inum(pg, 'Tgglide', 'Glide (frames)', 0, 0, 120)                       # 0 = salto; > 0 = el vídeo de la celda acelera / frena
num(pg, 'Tgscan', 'Scan Speed (cycles/s)', 0.0, -2.0, 2.0, FREE)      # el patrón avanza solo
num(pg, 'Tgfreeze', 'Freeze Chance', 0.0, 0.0, 1.0, (True, True))     # la celda se queda en el frame del cambio
inum(pg, 'Tgseed', 'Seed', 1, 0, 9999)
num(pg, 'Tgborderw', 'Border Width (px, 0 = off)', 0.0, 0.0, 10.0)
pg.appendRGBA('Tgbordercolor', label='Border Color')
for c, v in zip('rgba', (1.0, 1.0, 1.0, 1.0)):
	p = comp.par['Tgbordercolor' + c]
	p.default = p.val = v
pmenu(pg, 'Tgborderapply', 'Border Apply To', ['all', 'delayed'], ['All Cells', 'Delayed Cells'], 'all')
for n in ('Tgcols', 'Tgrows', 'Tgsubdiv', 'Tgpattern', 'Tgdepth', 'Tgoffset', 'Tginvert', 'Tgreroll', 'Tgglide',
		  'Tgscan', 'Tgfreeze', 'Tgseed', 'Tgborderw'):
	comp.par[n].enableExpr = "me.par.Tgenable"
comp.par.Tgsublevels.enableExpr = "me.par.Tgenable and me.par.Tgsubdiv > 0"
for n in ('Tgzonesize', 'Tgcluster'):
	comp.par[n].enableExpr = "me.par.Tgenable and me.par.Tgpattern == 'zones'"
comp.par.Tgstagger.enableExpr = "me.par.Tgenable and me.par.Tgreroll > 0"
for n in ['Tgbordercolor' + c for c in 'rgba'] + ['Tgborderapply']:
	comp.par[n].enableExpr = "me.par.Tgenable and me.par.Tgborderw > 0"
restore(saved)
print('build3: parámetros OK')

# ---------------------------------------------------------------------------
# 2. util: Stutter (remapeo del tiempo) y reloj del Time Grid
# ---------------------------------------------------------------------------
MARK = '# ---- fase 3 ----'
UTIL3 = MARK + '''
# Stutter: ventanas de repetición; Time Grid: reloj de frames y fase del Scan
CHANS += ['tgt', 'tgscan', 'tgint', 'tgfpu', 'tghits', 'tgsince']
PENDING = {}                   # disparos del pulso Trigger (param_exec), se consumen en el siguiente tick


def stutter_on(comp):
	return bool(comp.par.Stenable.eval())


def grid_on(comp):
	return bool(comp.par.Tgenable.eval())


def trigger_stutter(comp):
	PENDING[comp.path] = True


# accesores (la fase 4 los redefine con beats / audio)
def stutter_auto(comp, s, now):
	"""¿Dispara solo en este frame? (Auto Every N frames con Chance)"""
	every = int(comp.par.Stauto.eval())
	return every > 0 and now % every == 0 and \
		random.Random(int(comp.par.Stseed.eval()) * 7919 + now).random() < comp.par.Stchance.eval()


def stutter_len(comp):
	"""(Length, Duration) en frames."""
	return max(1, int(comp.par.Stlength.eval())), max(1, int(comp.par.Stduration.eval()))


def grid_clock(comp, now):
	"""Reloj del Reroll del Time Grid: (tiempo, intervalo en esas unidades (0 = nunca), frames por unidad,
	golpes, frames desde el último golpe)."""
	return float(now % 1000000), float(comp.par.Tgreroll.eval()), 1.0, 0.0, 1e6


def grid_depth(comp):
	return comp.par.Tgdepth.eval()


def _stutter_map(comp, s, now):
	wins = s.setdefault('stw', [])
	if not stutter_on(comp):
		wins.clear()
		PENDING.pop(comp.path, None)
		return None
	hold = bool(comp.par.Sthold.eval())
	fire = PENDING.pop(comp.path, False)
	if stutter_auto(comp, s, now):
		fire = True
	rise = hold and not s.get('st_hold')
	s['st_hold'] = hold
	if fire or rise:
		# lo que se repite son los frames de la entrada justo antes del disparo (también al redisparar)
		L, D = stutter_len(comp)
		wins.append({'t0': now, 'end': now + D, 'held': rise, 'L': L, 'mode': comp.par.Stmode.eval(),
					 'speed': max(0.05, comp.par.Stspeed.eval())})
		del wins[:-4]
	if wins and wins[-1]['held']:
		w = wins[-1]
		w['end'] = now + 1 if hold else min(w['end'], now)   # Hold: dura lo que dura la pulsación
	if not wins:
		return None

	def m(t):
		for w in reversed(wins):
			if w['t0'] <= t < w['end']:
				k = (t - w['t0']) * w['speed']
				L, md = w['L'], w['mode']
				base = w['t0'] - L
				if md == 'loop':
					return base + int(k % L)
				if md == 'pingpong':
					x = int(k % (2 * L))
					return base + (x if x < L else 2 * L - 1 - x)
				if md == 'reverse':
					return w['t0'] - 1 - int(k % L)
				if md == 'rewind':
					return w['t0'] - int(k)             # rebobina mientras dure (hasta el fondo de la historia)
				return w['t0']                          # freeze
		return t
	return m


def _tick_grid(comp, s, now):
	if not grid_on(comp):
		return [0.0, 0.0, 0.0, 1.0, 0.0, 1e6]
	s['tgscan'] = (s.get('tgscan', 0.0) + absTime.stepSeconds * comp.par.Tgscan.eval()) % 1.0
	t, I, fpu, nh, since = grid_clock(comp, now)       # el shader saca de ahí el Reroll de cada celda
	return [t, s['tgscan'], I, fpu, nh, since]


EXTRA_TIME += [stutter_on, grid_on]
EXTRA_MAP.append(_stutter_map)
EXTRA_TICK.append(_tick_grid)
'''
ud = comp.op('util')
t = ud.text
if MARK in t:
	t = t[:t.index(MARK)]
ud.text = t.rstrip('\n') + '\n\n\n' + UTIL3
CHANS = ud.module.CHANS
ts = comp.op('tm_state')
ts.seq.const.numBlocks = len(CHANS)
for i, n in enumerate(CHANS):
	setpar(ts, 'const%dname' % i, n)

PE = '''# param_exec: Reset Trails y Trigger del Stutter
def onPulse(par):
	if par.name == 'Trreset':
		op('tr_fb').par.resetpulse.pulse()
	elif par.name == 'Sttrigger':
		op('util').module.trigger_stutter(me.parent())
	return
'''
pe = comp.op('param_exec')
pe.text = PE
setpar(pe, 'pars', 'Trreset Sttrigger')

# ---------------------------------------------------------------------------
# 3. Shader: región <<frame … frame>> de timefx
# ---------------------------------------------------------------------------
FRAME = '''// <<frame (fase 3: Time Grid — cada celda muestra su propio momento del pasado)
uniform vec4 uTg;       // x = on, y = columnas, z = filas, w = depth (frames)
uniform vec4 uTg2;      // x = offset (frames), y = patrón (0 random, 1 cascade x, 2 cascade y, 3 radial, 4 checker, 5 zonas), z = invert, w = semilla
uniform vec4 uTg3;      // x = prob. de subdividir, y = niveles, z = tamaño de zona (celdas), w = clustering
uniform vec4 uTg4;      // x = tiempo del Reroll (frames o beats), y = Reroll cada (mismas unidades, 0 = nunca), z = stagger, w = glide (frames)
uniform vec4 uTg5;      // x = fase del Scan (0..1), y = prob. de Freeze, z = ancho del borde (px), w = borde en (0 todas, 1 retrasadas)
uniform vec4 uTgCol;    // color del borde (alpha = opacidad)
uniform vec4 uTg6;      // x = frames por unidad del reloj, y = golpes de audio (Reroll on Hit), z = frames desde el último
float gDisp = 0.0;      // retraso de la celda de este píxel (frames), el mismo para todas sus lecturas
float gBorder = 0.0;    // cobertura del borde en este píxel

uint DHash(uvec3 q)
{
	uint h = q.x * 73856093u ^ q.y * 19349663u ^ q.z * 83492791u;
	h ^= h >> 16; h *= 0x7feb352du;
	h ^= h >> 15; h *= 0x846ca68bu;
	h ^= h >> 16; return h;
}
// sorteo fijo por celda y concepto (s)
float H(ivec3 i, int s)
{
	uint u = uint(s);
	return float(DHash(uvec3(i + 65536) + uvec3(u * 2654435761u, u * 40503u, u)) & 0xFFFFu) / 65535.0;
}

// celda del píxel: rejilla Columns × Rows y subdivisión 2×2 por niveles (estructura fija por semilla)
void Cell(vec2 uv, out ivec3 id, out vec2 c0, out vec2 c1)
{
	vec2 n = max(uTg.yz, vec2(1.0));
	ivec2 ic = clamp(ivec2(floor(uv * n)), ivec2(0), ivec2(n) - 1);
	vec2 sz = 1.0 / n;
	vec2 lo = vec2(ic) * sz;
	int lev = 0;
	int seed = int(uTg2.w);
	for (int l = 0; l < 3; l++)
	{
		if (l >= int(uTg3.y + 0.5) || H(ivec3(ic, lev), seed * 7 + 11) >= uTg3.x) break;
		sz *= 0.5;
		ivec2 h = ivec2(step(lo + sz, uv));
		ic = ic * 2 + h;
		lo += vec2(h) * sz;
		lev++;
	}
	id = ivec3(ic, lev);
	c0 = lo;
	c1 = lo + sz;
}

// retraso de la celda en 0..1 según el patrón; k = su nº de Reroll
float Pattern(ivec3 id, vec2 ctr, int k)
{
	int p = int(uTg2.y + 0.5);
	int sk = int(uTg2.w) * 31 + k;
	float v;
	if (p == 0) v = H(id, sk);
	else if (p == 1) v = ctr.x;
	else if (p == 2) v = ctr.y;
	else if (p == 3)
	{
		vec2 res = uTD2DInfos[0].res.zw;
		vec2 a = res / res.y;
		v = length((ctr - 0.5) * a) / (0.5 * length(a));
	}
	else if (p == 4) v = float((id.x + id.y) & 1);
	else
	{
		// zonas: bloques de celdas base que comparten retraso; Clustering = prob. de seguir a la zona
		ivec2 z = (id.xy >> id.z) / max(int(uTg3.z + 0.5), 1);
		v = H(id, sk + 5) < uTg3.w ? H(ivec3(z, 99), sk) : H(id, sk);
	}
	if (uTg5.x != 0.0) v = fract(v + uTg5.x);          // Scan: el patrón avanza (en diente de sierra)
	v = clamp(v, 0.0, 1.0);
	return uTg2.z > 0.5 ? 1.0 - v : v;
}

void PrepFrame(vec2 uv)
{
	gDisp = 0.0;
	gBorder = 0.0;
	if (uTg.x < 0.5) return;
	ivec3 id;
	vec2 c0, c1;
	Cell(uv, id, c0, c1);
	vec2 ctr = (c0 + c1) * 0.5;
	// Reroll: cada celda cambia en su momento del intervalo (Stagger) y / o con cada golpe de audio;
	// k = su nº de cambio, f = frames desde el último
	float I = uTg4.y;
	int kb = 0;
	float fb = 1e6;
	if (I > 0.0)
	{
		float t = uTg4.x - H(id, 1234) * uTg4.z * I;
		float kk = floor(t / I);
		kb = int(kk);
		fb = (t - kk * I) * uTg6.x;
	}
	bool hit = uTg6.y > 0.5;
	float fh = hit ? uTg6.z : 1e6;
	int k = kb + int(uTg6.y + 0.5) * 101;
	float f = min(fb, fh);
	int kp = fh < fb ? k - 101 : k - 1;                // el estado de antes del último cambio
	bool rer = I > 0.0 || hit;
	float d = uTg2.x + Pattern(id, ctr, k) * uTg.w;
	if (uTg4.w > 0.0 && rer)                           // Glide: del retraso anterior al nuevo (el vídeo acelera / frena)
		d = mix(uTg2.x + Pattern(id, ctr, kp) * uTg.w, d, smoothstep(0.0, uTg4.w, f));
	else
		d = floor(d + 0.5);                             // sin Glide, frames enteros: un retraso fraccionario mezcla dos (doble)
	if (rer && H(id, int(uTg2.w) * 31 + k + 77) < uTg5.y)
		d += f;                                         // Freeze: se queda en el frame del cambio
	gDisp = d;
	if (uTg5.z > 0.0 && (uTg5.w < 0.5 || d > 0.5))
	{
		vec2 res = uTD2DInfos[0].res.zw;
		vec2 p = uv * res;
		vec2 e = min(p - c0 * res, c1 * res - p);
		gBorder = clamp(uTg5.z * 0.5 - min(e.x, e.y) + 0.5, 0.0, 1.0) * uTgCol.a;
	}
}
vec4 Frame(vec2 uv, float age)
{
	float a = clamp(age + gDisp, 0.0, uHist.y - 1.0);
	float f = fract(a);
	if (f < 1e-3) return Hist(uv, floor(a + 0.5));
	return mix(Hist(uv, floor(a)), Hist(uv, floor(a) + 1.0), f);   // retraso fraccionario (Glide): sin escalones
}
vec4 PostFrame(vec4 c)
{
	vec4 b = vec4(uTgCol.rgb, 1.0) * gBorder;
	return b + c * (1.0 - gBorder);
}
// frame>>'''
sd = comp.op('time_shader')
t = sd.text
a, b = t.index('// <<frame'), t.index('// frame>>') + len('// frame>>')
sd.text = t[:a] + FRAME + t[b:]

P = 'parent().par.'
S = "op('null_state')['%s']"
tf = comp.op('timefx')

def setuni(top, uname, exprs):
	"""Bloque de uniforms por nombre (lo añade si no está): re-ejecutable."""
	names = [top.par['vec%dname' % i].eval() for i in range(top.seq.vec.numBlocks)]
	if uname in names:
		i = names.index(uname)
	else:
		i = top.seq.vec.numBlocks
		top.seq.vec.numBlocks = i + 1
		setpar(top, 'vec%dname' % i, uname)
	for cn, e in zip('xyzw', exprs):
		pv = top.par['vec%dvalue%s' % (i, cn)]
		if e is None:
			pv.mode = ParMode.CONSTANT
			pv.val = 0
		else:
			setexpr(top, 'vec%dvalue%s' % (i, cn), e)

setuni(tf, 'uTg', ('float(%sTgenable)' % P, P + 'Tgcols', P + 'Tgrows', "op('util').module.grid_depth(parent())"))
setuni(tf, 'uTg2', (P + 'Tgoffset', "%r.index(%sTgpattern.eval())" % (PATTERNS, P), 'float(%sTginvert)' % P, P + 'Tgseed'))
setuni(tf, 'uTg3', (P + 'Tgsubdiv', P + 'Tgsublevels', P + 'Tgzonesize', P + 'Tgcluster'))
setuni(tf, 'uTg4', (S % 'tgt', S % 'tgint', P + 'Tgstagger', P + 'Tgglide'))
setuni(tf, 'uTg5', (S % 'tgscan', P + 'Tgfreeze', P + 'Tgborderw', "['all', 'delayed'].index(%sTgborderapply.eval())" % P))
setuni(tf, 'uTgCol', tuple(P + 'Tgbordercolor' + c for c in 'rgba'))
setuni(tf, 'uTg6', (S % 'tgfpu', S % 'tghits', S % 'tgsince'))

order = ['Stop Motion', 'Stutter', 'Time Grid', 'Echo', 'Trails', 'Exposure', 'History', 'FX']
try:
	comp.sortCustomPages(*[n for n in order if n in [p.name for p in comp.customPages]])
except Exception as e:
	print('build3: AVISO, no pude ordenar páginas:', e)
print('build3: hecho')
