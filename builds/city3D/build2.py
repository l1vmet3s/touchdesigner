# city3D — build2: fachadas (fase 2). Ejecutar DENTRO del COMP DESPUÉS de build1 (re-ejecutar build1 obliga a
# re-ejecutar build2: build2 reescribe los shaders del relleno y amplía el util). Idempotente; conserva el panel.
#
#   Fachadas en el shader del relleno, sin geometría: cada edificio sortea (hash de su nº y la Seed, con las Chance
#   del panel como uniforms: cambiarlas no rehace el plano) un tipo de fachada (Grid, Ribbon, Vertical, Curtain
#   Wall, Balcony, Solid) y uno de planta baja (Shop, Arcade, Blank, Same). Las ventanas se reparten en bahías
#   enteras por cara (Window Spacing ± Variation), así cada cara queda simétrica.
#   Detail: Low (volúmenes), Medium (ventanas), High (+ montantes, alféizares, peto en la azotea y objetos de azotea).
#   Azoteas: util.layout (ampliado) añade al final del plano cajas pequeñas sobre el volumen más alto de cada
#   edificio (máquinas de aire, depósito, casetón, antena), tipo 2: su altura va en metros sobre la azotea.
#   Estilos: Line / Shaded / Screen (trama de líneas o puntos en px de pantalla) / Palette (2–6 colores por
#   edificio o por tipo de fachada).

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

for need in ('util', 'fill_mat', 'fill_mat_vertex', 'fill_mat_pixel', 'edges_mat'):
	assert comp.op(need) is not None, 'build2: falta %s (ejecutar antes build1)' % need

# ---------------------------------------------------------------------------
# 1. Parámetros
# ---------------------------------------------------------------------------
PAGES = ('Facades', 'Roofs', 'Colors')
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

def rgba(page, name, label, vals):
	for sub, v in zip(page.appendRGBA(name, label=label), vals):
		sub.default = sub.val = v

def rgb(page, name, label, vals):
	for sub, v in zip(page.appendRGB(name, label=label), vals):
		sub.default = sub.val = v

DETAILS = ['low', 'medium', 'high']
pg = comp.appendCustomPage('Facades')
pmenu(pg, 'Detail', 'Detail', DETAILS, ['Low (volumes)', 'Medium (windows)', 'High (+ frames, roofs)'], 'high')
num(pg, 'Winspacing', 'Window Spacing (m)', 3.0, 1.0, 8.0)
num(pg, 'Winsize', 'Window Size', 1.0, 0.3, 1.6, (True, True))
num(pg, 'Winvariation', 'Spacing Variation', 0.5, 0.0, 1.0, (True, True))
num(pg, 'Winlinewidth', 'Window Line Width (px)', 0.75, 0.25, 3.0)
rgba(pg, 'Glasscolor', 'Glass Color', (1.0, 1.0, 1.0, 1.0))
num(pg, 'Wgrid', 'Chance Grid', 1.0, 0.0, 1.0)
num(pg, 'Wribbon', 'Chance Ribbon', 0.5, 0.0, 1.0)
num(pg, 'Wvertical', 'Chance Vertical', 0.4, 0.0, 1.0)
num(pg, 'Wcurtain', 'Chance Curtain Wall', 0.3, 0.0, 1.0)
num(pg, 'Wbalcony', 'Chance Balcony', 0.5, 0.0, 1.0)
num(pg, 'Wsolid', 'Chance Solid', 0.2, 0.0, 1.0)
num(pg, 'Wshop', 'Ground: Chance Shop', 1.0, 0.0, 1.0)
num(pg, 'Warcade', 'Ground: Chance Arcade', 0.3, 0.0, 1.0)
num(pg, 'Wblank', 'Ground: Chance Blank', 0.2, 0.0, 1.0)
num(pg, 'Wsame', 'Ground: Chance Same', 0.4, 0.0, 1.0)
for n in ('Winspacing', 'Winsize', 'Winvariation', 'Winlinewidth', 'Glasscolorr', 'Wgrid', 'Wribbon', 'Wvertical',
		'Wcurtain', 'Wbalcony', 'Wsolid', 'Wshop', 'Warcade', 'Wblank', 'Wsame'):
	comp.par[n].enableExpr = "me.par.Detail != 'low'"

pg = comp.appendCustomPage('Roofs')
toggle(pg, 'Parapet', 'Parapet (High)', True)
inum(pg, 'Roofunits', 'Max AC Units', 3, 0, 8, (True, True))
num(pg, 'Rooftank', 'Chance Water Tank', 0.35, 0.0, 1.0, (True, True))
num(pg, 'Roofstair', 'Chance Stair Box', 0.5, 0.0, 1.0, (True, True))
num(pg, 'Roofantenna', 'Chance Antenna (tall ones)', 0.3, 0.0, 1.0, (True, True))
num(pg, 'Roofsolar', 'Chance Solar Panels', 0.35, 0.0, 1.0, (True, True))
for n in ('Parapet', 'Roofunits', 'Rooftank', 'Roofstair', 'Roofantenna', 'Roofsolar'):
	comp.par[n].enableExpr = "me.par.Detail == 'high'"

PAL_DEF = [(0.22, 0.45, 0.95), (0.62, 0.9, 0.72), (1.0, 0.45, 0.2), (0.7, 0.36, 0.8), (0.82, 0.95, 0.2), (0.95, 0.62, 0.75)]
pg = comp.appendCustomPage('Colors')
pmenu(pg, 'Screenpattern', 'Screen Pattern', ['lines', 'dots'], ['Lines', 'Dots'], 'lines')
num(pg, 'Screensize', 'Screen Size (px)', 4.0, 2.0, 16.0)
inum(pg, 'Palcount', 'Palette Colors', 4, 2, 6, (True, True))
pmenu(pg, 'Palby', 'Palette By', ['building', 'facade'], ['Building', 'Facade Type'], 'building')
num(pg, 'Palshade', 'Palette Shade', 0.45, 0.0, 1.0, (True, True))
for i, c in enumerate(PAL_DEF):
	rgb(pg, 'Pal%d' % (i + 1), 'Color %d' % (i + 1), c)
comp.par.Screenpattern.enableExpr = comp.par.Screensize.enableExpr = "me.par.Style == 'screen'"
for n in ['Palcount', 'Palby', 'Palshade'] + ['Pal%dr' % (i + 1) for i in range(6)]:
	comp.par[n].enableExpr = "me.par.Style == 'palette'"
restore(saved)

# ---------------------------------------------------------------------------
# 2. util: azoteas en el plano y recuento por Detail (corta su sección y la vuelve a añadir)
# ---------------------------------------------------------------------------
MARK = '# ---- fase 2: azoteas ----'
UTIL2 = MARK + '''
_layout_b1 = layout
ROOF_PARS = ('Roofunits', 'Rooftank', 'Roofstair', 'Roofantenna', 'Roofsolar')


def layout(comp):
	"""El plano de build1 + objetos de azotea al final (tipo 2: f0 = planta de la azotea, f1 = altura en metros)."""
	return roof_of(comp, _layout_b1(comp))


def roof_of(comp, L):
	pp = comp.par                                     # sin val(): no se modulan
	rp = tuple(pp[n].eval() for n in ROOF_PARS)
	key = (L['key'], rp)
	rd = _cache.setdefault(comp.path + '#roofd', {})
	hit = rd.get(key)
	if hit is not None:
		if next(reversed(rd)) != key:                          # LRU: el que se usa va al final
			rd[key] = rd.pop(key)
		return hit
	vol = L['vol']
	ns = L['nslab']
	top = {}
	tch = {}
	bv = vol[ns:]
	if len(bv):                                                # el volumen más alto de cada edificio (numpy)
		order = np.lexsort((-np.arange(len(bv)), bv[:, 5], bv[:, 7]))   # empate: el primero (como antes)
		last = np.r_[bv[order[1:], 7] != bv[order[:-1], 7], True]
		cha = L.get('ch')
		for ii in order[last]:
			top[int(bv[ii, 7])] = bv[ii]
			tch[int(bv[ii, 7])] = tuple(float(c_) for c_ in cha[ns + ii]) if cha is not None else (0.0, 0.0, 0.0, 0.0)
	seed = globals()['seed'](comp)
	units, tank, stair, ant, solar = int(rp[0]), rp[1], rp[2], rp[3], rp[4]
	items = []
	ich = []
	rc = _cache.get(comp.path + '#roofb')                    # por edificio (id estable y medidas), en relativo: con
	if rc is None or rc['key'] != (rp, seed, L.get('maxf0', L['maxf'])):   # Drift solo se sortean los nuevos
		rc = {'key': (rp, seed, L.get('maxf0', L['maxf'])), 'b': {}}
		_cache[comp.path + '#roofb'] = rc
	maxf0 = L.get('maxf0', L['maxf'])
	for b, r in top.items():
		bs = L['bsid'][b] if b < len(L.get('bsid', ())) else b   # id estable del edificio (no cambia con Drift)
		x, z, w, d, f1 = float(r[0]), float(r[1]), float(r[2]), float(r[3]), float(r[5])
		cv = tch.get(b, (0.0, 0.0, 0.0, 0.0))                  # chaflán del volumen: los objetos no se salen del corte
		ck = (bs, round(w, 3), round(d, 3), f1, cv)
		rel = rc['b'].get(ck)
		if rel is None:
			rng = random.Random(seed * 7777 + int(bs) * 31 + 5)
			rel = []

			# objetos (x, z, ancho, fondo, alto, tipo): 0 casetón (puerta), 1 máquina de aire (ventilador, rejilla),
			# 2 depósito octogonal (sobre patas: 3), 4 paneles solares (rejilla), 5 antena
			def place(sw, sd, h, sub):
				m = 0.8
				if w - 2 * m - sw <= 0 or d - 2 * m - sd <= 0:
					return None
				for _ in range(12):
					px = m + rng.random() * (w - 2 * m - sw)
					pz = m + rng.random() * (d - 2 * m - sd)
					if any(cv[k_] > 0.0 and abs((px + sw if k_ & 1 else px) - (w if k_ & 1 else 0.0))
							+ abs((pz + sd if k_ & 2 else pz) - (d if k_ & 2 else 0.0)) < cv[k_] + 0.4 for k_ in range(4)):
						continue
					if all(px + sw + 0.4 <= q_[0] or q_[0] + q_[2] + 0.4 <= px or pz + sd + 0.4 <= q_[1] or q_[1] + q_[3] + 0.4 <= pz
							for q_ in rel):
						rel.append((px, pz, sw, sd, h, sub))
						return (px, pz)
				return None

			if rng.random() < stair:
				place(3.0, 2.4, 2.6, 0)
			if rng.random() < tank:
				ts = 2.2 + rng.random() * 0.8
				at = place(ts, ts, 2.0 + rng.random() * 0.8, 2)
				if at is not None:                               # cuatro patas bajo el depósito
					for (lx, lz) in ((0.25, 0.25), (ts - 0.45, 0.25), (0.25, ts - 0.45), (ts - 0.45, ts - 0.45)):
						rel.append((at[0] + lx, at[1] + lz, 0.2, 0.2, 1.5, 3))
			if rng.random() < solar and min(w, d) > 9.0:
				for _ in range(rng.randint(1, 3)):
					place(min(6.0, w * 0.35), 1.8, 0.45, 4)
			if rng.random() < ant and f1 >= 0.6 * maxf0:
				place(0.18, 0.18, 2.5 + rng.random() * 2.5, 5)
			for _ in range(rng.randint(0, units)):
				place(1.4, 1.1, 0.9, 1)
			rc['b'][ck] = rel
		for (px, pz, sw, sd, h, sub) in rel:
			items.append((x + px, z + pz, sw, sd, f1, h, 2.0 + 0.1 * sub, float(b)))
			ich.append((0.29 * sw,) * 4 if sub == 2 else (0.0, 0.0, 0.0, 0.0))     # depósito: octógono
	if len(rc['b']) > 8 * max(1, len(top)):
		live = set((L['bsid'][b] if b < len(L.get('bsid', ())) else b, round(float(r[2]), 3), round(float(r[3]), 3), float(r[5]), tch.get(b, (0.0, 0.0, 0.0, 0.0))) for b, r in top.items())
		rc['b'] = {k: v for k, v in rc['b'].items() if k in live}
	res = dict(L)
	res['key'] = key
	res['nroof'] = len(items)
	if items:
		res['vol'] = np.concatenate([vol, np.array(items, dtype=np.float32)])
		nbb = int(L['nbuild'])
		bblk = np.zeros(max(nbb, 1), dtype=np.float32)
		bblk[vol[ns:, 7].astype(np.int64)] = L['blk'][ns:]           # manzana de cada edificio
		bsa = np.zeros(max(nbb, 1), dtype=np.float32)
		bsa[:len(L.get('bsid', []))] = L.get('bsid', [])
		ib = res['vol'][len(vol):, 7].astype(np.int64)
		res['blk'] = np.concatenate([L['blk'], bblk[ib]])
		res['sid'] = np.concatenate([L['sid'], bsa[ib]])
		if L.get('ch') is not None:
			res['ch'] = np.concatenate([L['ch'], np.array(ich, dtype=np.float32).reshape(-1, 4)])
	while len(rd) >= 3:
		rd.pop(next(iter(rd)))
	rd[key] = res
	return res


def draw_count(comp):
	"""Las losas van al principio (Streets) y los objetos de azotea al final (Detail High)."""
	L = layout(comp)
	n = len(L['vol']) - first_vol(comp)
	if comp.par.Detail.eval() != 'high':
		n -= L.get('nroof', 0)
	return max(0, n)


def facade_seed(comp):
	return float(seed(comp) % 65536)                    # con Reroll también cambian las fachadas
'''
ut = comp.op('util')
t = ut.text
if MARK in t:                                              # solo su sección y en su sitio (#497): las de las fases
	i_ = t.index(MARK)                                     # siguientes la envuelven y deben seguir detrás
	j_ = t.find(chr(10) + '# ---- fase ', i_ + len(MARK))
	ut.text = t[:i_] + UTIL2.rstrip() + chr(10) * 3 + (t[j_ + 1:] if j_ >= 0 else '')
else:
	ut.text = t.rstrip() + chr(10) * 3 + UTIL2

# ---------------------------------------------------------------------------
# 3. Shaders del relleno (sustituyen a los de build1)
# ---------------------------------------------------------------------------
COMMON = '''
uniform sampler2D sVol;
uniform vec4 uCity;     // x = primer volumen, y = Floor Height, z = bordillo (Curb, 0 sin calles), w = nº a dibujar
const int TEXW = 1024;
// volumen i: caja lo..hi en el mundo; info = (planta inicial, planta final, tipo 0 edificio / 1 losa / 2 azotea, base y)
void VolBox(int i, out vec3 lo, out vec3 hi, out vec4 info, out float bid)
{
	ivec2 t = ivec2(i % TEXW, (i / TEXW) * 5);
	vec4 a = texelFetch(sVol, t, 0);
	vec4 b = texelFetch(sVol, t + ivec2(0, 1), 0);
	float kind = b.z;
	float base = kind > 0.5 && kind < 1.5 ? 0.0 : uCity.z;
	float y0, y1;
	if (kind > 1.5)                         // objeto de azotea: f0 = planta de la azotea, f1 = altura (m)
	{
		y0 = base + b.x * uCity.y;
		y1 = y0 + b.y;
	}
	else if (kind > 0.5)                    // losa de la manzana
	{
		y0 = 0.0;
		y1 = uCity.z;
	}
	else
	{
		y0 = base + b.x * uCity.y;
		y1 = base + b.y * uCity.y;
	}
	lo = vec3(a.x, y0, a.y);
	hi = vec3(a.x + a.z, max(y1, y0 + 0.001), a.y + a.w);
	info = vec4(b.x, b.y, kind, base);
	bid = b.w;
}
'''
FILL_V = '''// fill_mat (vertex): una instancia = un volumen; la caja 0..1 del molde se estira a su sitio
out vec3 vW;
flat out vec4 vInfo;
flat out vec3 vLo;
flat out vec3 vHi;
flat out float vBid;
''' + COMMON + '''
void main()
{
	int i = TDInstanceID() + int(uCity.x + 0.5);
	vec3 lo, hi;
	vec4 info;
	float bid;
	VolBox(i, lo, hi, info, bid);
	vLo = lo;
	vHi = hi;
	vInfo = info;
	vBid = bid;
	if (TDInstanceID() >= int(uCity.w + 0.5))
	{
		gl_Position = vec4(2.0, 2.0, 2.0, 1.0);
		vW = vec3(0.0);
		return;
	}
	vec3 p = mix(lo, hi, TDPos());
	vW = p;
	gl_Position = uTDMats[TDCameraIndex()].proj * (uTDMats[TDCameraIndex()].cam * vec4(p, 1.0));
}
'''
FILL_P = '''// fill_mat (pixel): estilo (Line / Shaded / Screen / Palette) + fachadas por edificio + líneas de planta, ventanas
// y peto en px; premultiplicado
uniform vec4 uCity;
uniform vec4 uStyle;    // x = estilo (0 line, 1 shaded, 2 screen, 3 palette), y = Floor Lines, z = ancho (px), w = Detail
uniform vec4 uPaper;
uniform vec4 uShade;
uniform vec4 uLineCol;
uniform vec4 uGlass;
uniform vec4 uLight;    // xyz = hacia la luz (mundo)
uniform vec4 uCamFwd;   // xyz = dirección de la cámara (mundo)
uniform vec4 uWin;      // x = Window Spacing (m), y = Window Size, z = Spacing Variation, w = ancho de las ventanas (px)
uniform vec4 uFacW1;    // Chance Grid, Ribbon, Vertical, Curtain
uniform vec4 uFacW2;    // x = Chance Balcony, y = Chance Solid, z = Seed, w = Parapet
uniform vec4 uGndW;     // Chance Shop, Arcade, Blank, Same
uniform vec4 uScreen;   // x = tamaño (px), y = patrón (0 líneas, 1 puntos)
uniform vec4 uPal;      // x = nº de colores, y = por (0 edificio, 1 fachada), z = Palette Shade
uniform vec4 uPal0;
uniform vec4 uPal1;
uniform vec4 uPal2;
uniform vec4 uPal3;
uniform vec4 uPal4;
uniform vec4 uPal5;
in vec3 vW;
flat in vec4 vInfo;
flat in vec3 vLo;
flat in vec3 vHi;
flat in float vBid;
out vec4 fragColor;

uint Hash(uint x)
{
	x ^= x >> 16; x *= 0x7feb352du;
	x ^= x >> 15; x *= 0x846ca68bu;
	x ^= x >> 16; return x;
}
float Rand(float id, float salt) { return float(Hash(uint(id + 1.0) * 2654435761u ^ uint(salt) * 40503u ^ uint(uFacW2.z) * 97u) & 0xFFFFFFu) / 16777216.0; }
int Pick4(float r, vec4 w)
{
	float s = w.x + w.y + w.z + w.w;
	if (s <= 0.0) return 0;
	r *= s;
	if (r < w.x) return 0;
	if (r < w.x + w.y) return 1;
	if (r < w.x + w.y + w.z) return 2;
	return 3;
}
int Pick6(float r, vec4 a, vec2 b)
{
	float s = a.x + a.y + a.z + a.w + b.x + b.y;
	if (s <= 0.0) return 0;
	r *= s;
	float acc = a.x;
	if (r < acc) return 0;
	acc += a.y; if (r < acc) return 1;
	acc += a.z; if (r < acc) return 2;
	acc += a.w; if (r < acc) return 3;
	acc += b.x; if (r < acc) return 4;
	return 5;
}
float SdBox(vec2 p, vec2 h) { vec2 q = abs(p) - h; return length(max(q, 0.0)) + min(max(q.x, q.y), 0.0); }
float Cov(float d, float px) { return clamp(0.5 - d / px, 0.0, 1.0); }                       // relleno
float Ln(float d, float px, float w) { return clamp(w * 0.5 + 0.5 - abs(d) / px, 0.0, 1.0); } // línea de w px
vec3 PalColor(int k)
{
	int n = max(int(uPal.x + 0.5), 1);
	k = k % n;
	return k == 0 ? uPal0.rgb : k == 1 ? uPal1.rgb : k == 2 ? uPal2.rgb : k == 3 ? uPal3.rgb : k == 4 ? uPal4.rgb : uPal5.rgb;
}
// trama de impresión en px de pantalla: cobertura de tinta para un tono (1 = papel)
float Screen(float tone)
{
	float cov = clamp(1.0 - tone, 0.0, 1.0);
	float P = max(uScreen.x, 2.0);
	if (uScreen.y > 0.5)
	{
		vec2 q = (fract(gl_FragCoord.xy / P) - 0.5) * P;
		float r = mix(sqrt(cov / 3.14159), 0.7072, smoothstep(0.75, 1.0, cov)) * P;
		return cov <= 0.0 ? 0.0 : clamp(r - length(q) + 0.5, 0.0, 1.0);
	}
	float d = abs(fract((gl_FragCoord.x + gl_FragCoord.y) / (P * 1.41421)) - 0.5) * P;
	return cov <= 0.0 ? 0.0 : clamp(cov * P * 0.5 - d + 0.5, 0.0, 1.0);
}
void main()
{
	TDCheckDiscard();
	// ---- derivadas, fuera de ramas ----
	vec3 N = normalize(cross(dFdx(vW), dFdy(vW)));
	if (dot(N, uCamFwd.xyz) > 0.0) N = -N;
	float fH = max(uCity.y, 1e-4);
	float fy = (vW.y - vInfo.w) / fH;                        // planta (continua) desde la base
	float fwF = fwidth(fy);
	float fwX = fwidth(vW.x), fwY = fwidth(vW.y), fwZ = fwidth(vW.z);

	int style = int(uStyle.x + 0.5);
	int detail = int(uStyle.w + 0.5);
	float kind = vInfo.z;
	bool top = abs(N.y) > 0.5;
	bool alongZ = abs(N.x) > 0.5;                            // cara perpendicular a X: se recorre en Z
	float light = top ? 1.0 : clamp(dot(N, normalize(uLight.xyz)) * 0.5 + 0.5, 0.0, 1.0);
	if (style == 0) light = 1.0;

	// ---- sorteos del edificio ----
	int fac = Pick6(Rand(vBid, 1.0), uFacW1, uFacW2.xy);
	int gnd = Pick4(Rand(vBid, 2.0), uGndW);
	float rv = Rand(vBid, 3.0);
	int palk = int(uPal.y + 0.5) == 1 ? fac : int(Rand(vBid, 4.0) * 64.0);
	vec3 wallB = style == 3 && kind < 0.5 || style == 3 && kind > 1.5 ? PalColor(palk) : uPaper.rgb;

	// ---- fachada: glass (cobertura de vidrio), feat (macizos: toldo, barandilla, soportal), lines (marcos) ----
	float glass = 0.0, feat = 0.0, lines = 0.0;
	float wl = uWin.w;
	if (!top && kind < 0.5 && detail >= 1)
	{
		float lo = alongZ ? vLo.z : vLo.x;
		float len = alongZ ? vHi.z - vLo.z : vHi.x - vLo.x;
		float ua = alongZ ? vW.z : vW.x;
		float pxm = max(alongZ ? fwZ : fwX, fwY);            // metros por px en la cara
		float bay = uWin.x * mix(1.0, 0.75 + 0.5 * rv, uWin.z);
		float nb = max(1.0, floor(len / bay + 0.5));
		float bw = len / nb;
		float ub = (ua - lo) / bw;
		float cell = floor(ub);
		float fu = (fract(ub) - 0.5) * bw;                   // metros desde el centro de la bahía
		float fl = floor(fy);
		float fv = fract(fy) * fH;                           // metros desde el suelo de la planta
		float hs = uWin.y;
		bool ground = fl < 0.5 && vInfo.x < 0.5 && gnd != 3;
		if (len >= 1.5 && fy > vInfo.x && fy < vInfo.y)
		{
			if (ground)
			{
				if (gnd == 0)                                // Shop: escaparate + toldo
				{
					vec2 h = vec2(0.42 * bw, 0.34 * fH * min(hs, 1.2));
					float d = SdBox(vec2(fu, fv - 0.06 * fH - h.y), h);
					glass = Cov(d, pxm);
					lines = Ln(d, pxm, wl);
					float da = SdBox(vec2(fu, fv - 0.86 * fH), vec2(0.48 * bw, 0.07 * fH));
					feat = Cov(da, pxm);
					lines = max(lines, Ln(da, pxm, wl));
				}
				else if (gnd == 1)                           // Arcade: soportal (hueco oscuro) entre pilares
				{
					float d = SdBox(vec2(fu, fv - 0.42 * fH), vec2(0.38 * bw, 0.42 * fH));
					feat = Cov(d, pxm);
					lines = Ln(d, pxm, wl);
				}
			}
			else
			{
				float d = 1e3;
				if (fac == 0)                                // Grid: ventanas sueltas
					d = SdBox(vec2(fu, fv - 0.55 * fH), vec2(min(0.25 * bw, 0.9) * hs, 0.26 * fH * hs));
				else if (fac == 1)                           // Ribbon: banda corrida con montantes
				{
					d = SdBox(vec2(ua - lo - len * 0.5, fv - 0.55 * fH), vec2(len * 0.5 - 0.5, 0.21 * fH * hs));
					float dm = (0.5 * bw - abs(fu)) / pxm;
					lines = max(lines, clamp(wl * 0.5 + 0.5 - dm, 0.0, 1.0) * step(d, 0.0));
				}
				else if (fac == 2)                           // Vertical: ranuras altas y estrechas
					d = SdBox(vec2(fu, fv - 0.5 * fH), vec2(min(0.12 * bw, 0.45) * hs, 0.38 * fH * min(hs, 1.25)));
				else if (fac == 3)                           // Curtain Wall: todo vidrio, montantes cada media bahía
				{
					glass = 1.0;
					float dm = (0.25 * bw - abs(abs(fu) - 0.25 * bw)) / pxm;
					lines = max(lines, clamp(wl * 0.5 + 0.5 - dm, 0.0, 1.0));
				}
				else if (fac == 4)                           // Balcony: ventanal + barandilla delante
				{
					d = SdBox(vec2(fu, fv - 0.6 * fH), vec2(0.33 * bw * hs, 0.3 * fH * min(hs, 1.2)));
					float dr = SdBox(vec2(fu, fv - 0.17 * fH), vec2(0.46 * bw, 0.17 * fH));
					feat = Cov(dr, pxm);
					lines = max(lines, Ln(dr, pxm, wl));
				}
				else                                         // Solid: macizo, ventanas pequeñas cada dos bahías
				{
					if (mod(cell, 2.0) < 0.5)
						d = SdBox(vec2(fu, fv - 0.55 * fH), vec2(0.17 * bw * hs, 0.17 * fH * hs));
				}
				if (fac != 3)
				{
					glass = max(glass, Cov(d, pxm));
					lines = max(lines, Ln(d, pxm, wl));
				}
				if (detail >= 2 && (fac == 0 || fac == 2))   // High: montante central y alféizar
				{
					vec2 hh = fac == 0 ? vec2(min(0.25 * bw, 0.9) * hs, 0.26 * fH * hs) : vec2(min(0.12 * bw, 0.45) * hs, 0.38 * fH * min(hs, 1.25));
					float cy = fac == 0 ? 0.55 * fH : 0.5 * fH;
					float inside = step(abs(fv - cy), hh.y) * step(abs(fu), hh.x);
					lines = max(lines, clamp(wl * 0.5 + 0.5 - abs(fu) / pxm, 0.0, 1.0) * inside);
					float ds = SdBox(vec2(fu, fv - (cy - hh.y) + 0.06), vec2(hh.x + 0.15, 0.06));
					lines = max(lines, Ln(ds, pxm, wl));
				}
			}
			// nivel de detalle: de lejos (bahía o planta de pocos px) las ventanas se funden con el muro, que toma
			// el tono medio de la fachada (la fracción de vidrio): de noche la ciudad lejana sigue encendida
			float lod = smoothstep(2.5, 5.0, min(bw, fH) / max(pxm, 1e-5));
			float afrac = ground ? (gnd == 0 ? 0.55 : 0.0)
				: fac == 0 ? 0.25 : fac == 1 ? 0.4 : fac == 2 ? 0.2 : fac == 3 ? 1.0 : fac == 4 ? 0.35 : 0.06;
			glass = mix(min(afrac * hs * hs, 1.0), glass, lod);
			feat *= lod;
			lines *= lod;
		}
	}
	// High: peto (línea interior) en la azotea de cada volumen
	if (top && kind < 0.5 && detail >= 2 && uFacW2.w > 0.5 && vW.y > vHi.y - 0.01)
	{
		vec2 c = (vLo.xz + vHi.xz) * 0.5, h = (vHi.xz - vLo.xz) * 0.5 - 0.5;
		if (min(h.x, h.y) > 0.3)
			lines = max(lines, Ln(SdBox(vW.xz - c, h), max(fwX, fwZ), wl));
	}

	// ---- color según el estilo ----
	vec4 c;
	if (style == 2)                                          // Screen: trama de tinta según el tono
	{
		// tonos acotados: la cara en sombra es una trama media, no negro (papel arriba, vidrio y macizos más oscuros)
		float tone = kind > 0.5 && kind < 1.5 || top ? 1.0 : mix(0.5, 0.97, light);
		float ink = Screen(tone);
		float inkG = Screen(mix(0.3, 0.62, light));
		float inkF = Screen(mix(0.2, 0.45, light));
		ink = mix(ink, inkG, glass);
		ink = mix(ink, inkF, feat);
		c = vec4(mix(uPaper.rgb, uLineCol.rgb, ink), 1.0);
	}
	else
	{
		vec3 shadeC = style == 3 ? wallB * (1.0 - uPal.z) : uShade.rgb;
		vec3 wall = style == 0 ? wallB : mix(shadeC, wallB, light);
		vec3 glB = style == 3 ? mix(uGlass.rgb, wallB, 0.35) : uGlass.rgb;   // Palette: el vidrio toma algo del color
		vec3 gl = style == 0 ? uGlass.rgb : glB * mix(0.45, 0.9, light);
		vec3 ft = style == 0 ? mix(uPaper.rgb, uShade.rgb, 0.35) : mix(shadeC, wallB, light * 0.45);
		vec3 col = mix(wall, gl, glass * uGlass.a);
		col = mix(col, ft, feat);
		c = vec4(col, 1.0);
	}
	c = vec4(c.rgb * uPaper.a, uPaper.a);

	// ---- líneas de planta (no en las azoteas ni en el borde de cada volumen) ----
	if (uStyle.y > 0.5 && !top && kind < 0.5 && fwF > 1e-6 && fy > vInfo.x + 0.3 && fy < vInfo.y - 0.3)
	{
		float dd = abs(fract(fy + 0.5) - 0.5) / fwF;
		lines = max(lines, clamp(uStyle.z * 0.5 - dd + 0.5, 0.0, 1.0) * smoothstep(2.5, 6.0, 1.0 / fwF));
	}
	float a = lines * uLineCol.a;
	c = vec4(uLineCol.rgb * a, a) + c * (1.0 - a);
	fragColor = TDOutputSwizzle(c);
}
'''
EDGE_COMMON_FIX = ('	vec4 info;\n	VolBox(i, lo, hi, info);', '	vec4 info;\n	float bid;\n	VolBox(i, lo, hi, info, bid);')

comp.op('fill_mat_vertex').text = FILL_V
comp.op('fill_mat_pixel').text = FILL_P
# las aristas usan el mismo COMMON (azoteas en metros)
ev = comp.op('edges_mat_vertex')
et = ev.text
c0, c1 = et.index('uniform sampler2D sVol;'), et.index('vec2 toPx')
et = et[:c0] + COMMON.strip() + '\n' + et[c1:]
if EDGE_COMMON_FIX[0] in et:
	et = et.replace(EDGE_COMMON_FIX[0], EDGE_COMMON_FIX[1])
assert 'VolBox(i, lo, hi, info, bid);' in et, 'build2: no encuentro la llamada a VolBox en edges_mat_vertex'
ev.text = et

# ---------------------------------------------------------------------------
# 4. Uniforms del relleno (todos: build1 + build2)
# ---------------------------------------------------------------------------
P = 'parent().par.'
U = "op('util').module."
STYLES = ['line', 'shaded', 'screen', 'palette', 'night']

def uniforms(g, items):
	g.seq.vec.numBlocks = len(items)
	for i, (uname, exprs) in enumerate(items):
		setpar(g, 'vec%dname' % i, uname)
		for cn in 'xyzw':
			pv = getattr(g.par, 'vec%dvalue%s' % (i, cn))
			pv.mode = ParMode.CONSTANT
			pv.val = 0
		for cn, e in zip('xyzw', exprs):
			if e is not None:
				setexpr(g, 'vec%dvalue%s' % (i, cn), e)

CITY = (U + 'first_vol(parent())', P + 'Floorheight', "%sCurb.eval() if %sStreets.eval() else 0.0" % (P, P),
	U + 'draw_count(parent())')
pal = [('uPal%d' % i, tuple(P + 'Pal%d%s' % (i + 1, c) for c in 'rgb')) for i in range(6)]
uniforms(comp.op('fill_mat'), [
	('uCity', CITY),
	('uStyle', ("%r.index(%sStyle.eval())" % (STYLES, P), 'float(%sFloorlines)' % P, P + 'Floorlinewidth',
		"%r.index(%sDetail.eval())" % (DETAILS, P))),
	('uPaper', tuple(P + 'Papercolor' + c for c in 'rgba')),
	('uShade', tuple(P + 'Shadecolor' + c for c in 'rgba')),
	('uLineCol', tuple(P + 'Linecolor' + c for c in 'rgba')),
	('uGlass', tuple(P + 'Glasscolor' + c for c in 'rgba')),
	('uLight', tuple(U + 'light(parent(), %d)' % k for k in range(3))),
	('uCamFwd', tuple(U + "cam(parent())['fwd'][%d]" % k for k in range(3))),
	('uWin', (P + 'Winspacing', P + 'Winsize', P + 'Winvariation', P + 'Winlinewidth')),
	('uFacW1', (P + 'Wgrid', P + 'Wribbon', P + 'Wvertical', P + 'Wcurtain')),
	('uFacW2', (P + 'Wbalcony', P + 'Wsolid', U + 'facade_seed(parent())', 'float(%sParapet)' % P)),
	('uGndW', (P + 'Wshop', P + 'Warcade', P + 'Wblank', P + 'Wsame')),
	('uScreen', (P + 'Screensize', "['lines', 'dots'].index(%sScreenpattern.eval())" % P)),
	('uPal', (P + 'Palcount', "['building', 'facade'].index(%sPalby.eval())" % P, P + 'Palshade')),
] + pal)
print('build2: hecho')
