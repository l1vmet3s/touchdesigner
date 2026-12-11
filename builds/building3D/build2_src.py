# building3D — build2: fachadas y paleta (fase 2). Ejecutar DENTRO del COMP después de build1. Idempotente.
#
#   Facade (página nueva): ventanas por SDF en el shader (7 tipos por Chance, bahía, tamaño, línea), planta baja
#            comercial, balcones de verdad (continuos, sueltos, al tresbolillo; losa + barandilla Solid / Bars /
#            Glass), lamas verticales y bandas de forjado. Cada volumen sortea su fachada con su propio azar.
#   Palette (página nueva): 8 colores por tipo de pieza (muros A / B / C, podio, vidrio, balcones, cubiertas,
#            detalles), Load Palette (Pop, Pastel, Concrete, Brick, Blueprint, Neon), Shuffle Colors, Palette Shade.
#   Style: + Palette y Glass Tone.
#   geo_data: 3.ª fila de vértices (u, ventana, bahía, color); balcones y bandas como plantillas repetidas con numpy.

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
			elif p.isMenu and str(val) not in p.menuNames:
				print('restore: %s=%r ya no es válido, queda %r' % (name, val, p.val))
			elif p.isMenu:
				p.val = str(val)
			else:
				p.val = val
		except Exception as e:
			print('restore: AVISO', name, e)

def page(name):
	for pg in comp.customPages:
		if pg.name == name:
			return pg
	return comp.appendCustomPage(name)

def num(pg, name, label, default, lo, hi, clamp=(True, False), kind='Float'):
	p = (pg.appendInt if kind == 'Int' else pg.appendFloat)(name, label=label)[0]
	p.default = p.val = default
	p.normMin, p.normMax = lo, hi
	p.min, p.max = lo, hi
	p.clampMin, p.clampMax = clamp
	return p

def pmenu(pg, name, label, names, labels, default):
	p = pg.appendMenu(name, label=label)[0]
	p.menuNames, p.menuLabels = names, labels
	p.default = p.val = default
	return p

def toggle(pg, name, label, default):
	p = pg.appendToggle(name, label=label)[0]
	p.default = p.val = default
	return p

def rgb(pg, name, label, vals):
	for p, v in zip(pg.appendRGB(name, label=label), vals):
		p.default = p.val = v

# ---------------------------------------------------------------------------
# 1. Parámetros: Facade y Palette (páginas nuevas, rehechas con los valores guardados); Style ampliado
# ---------------------------------------------------------------------------
NEW = ('Facade', 'Palette')
saved = snapshot(NEW)
for pg in list(comp.customPages):
	if pg.name in NEW:
		pg.destroy()

WINDOWS = ['punched', 'ribbon', 'tall', 'square', 'round', 'arch', 'curtain']
pf = comp.appendCustomPage('Facade')
num(pf, 'Baywidth', 'Bay Width (m)', 3.6, 1.5, 8, (True, False))
num(pf, 'Winwidth', 'Window Width', 0.6, 0.1, 1, (True, True))
num(pf, 'Winheight', 'Window Height', 0.55, 0.1, 0.95, (True, True))
num(pf, 'Windowline', 'Window Line (px)', 1.0, 0, 4, (True, False))
for w, lb, dv in zip(WINDOWS, ('Punched', 'Ribbon', 'Tall Slit', 'Square', 'Round', 'Arch', 'Curtain Wall'),
					 (1.0, 0.5, 0.4, 0.3, 0.1, 0.15, 0.4)):
	num(pf, 'W' + w, lb + ' Chance', dv, 0, 1, (True, True))
num(pf, 'Storefront', 'Shopfront Chance', 0.6, 0, 1, (True, True))
num(pf, 'Balconies', 'Balconies Chance', 0.6, 0, 1, (True, True))
pmenu(pf, 'Balconystyle', 'Balcony Style', ['mixed', 'continuous', 'individual', 'staggered'],
	  ['Mixed', 'Continuous', 'Individual', 'Staggered'], 'mixed')
num(pf, 'Balconydepth', 'Balcony Depth (m)', 1.4, 0.4, 3, (True, False))
pmenu(pf, 'Railing', 'Railing', ['solid', 'bars', 'glass'], ['Solid', 'Bars', 'Glass'], 'bars')
num(pf, 'Fins', 'Fins Chance', 0.3, 0, 1, (True, True))
num(pf, 'Findepth', 'Fin Depth (m)', 0.8, 0.2, 3, (True, False))
num(pf, 'Bands', 'Floor Bands Chance', 0.4, 0, 1, (True, True))
num(pf, 'Banddepth', 'Band Depth (m)', 0.3, 0.05, 1.5, (True, False))

PALETTES = {
	'pop': [(0.62, 0.88, 0.66), (0.70, 0.36, 0.86), (0.22, 0.47, 0.98), (0.66, 0.60, 0.95),
			(0.70, 0.88, 0.97), (0.97, 0.97, 0.95), (0.80, 0.92, 0.15), (1.00, 0.47, 0.20)],
	'pastel': [(0.75, 0.90, 0.82), (0.98, 0.80, 0.70), (0.70, 0.82, 0.95), (0.85, 0.78, 0.95),
			   (0.82, 0.90, 0.95), (0.98, 0.97, 0.94), (0.98, 0.93, 0.65), (0.97, 0.60, 0.55)],
	'concrete': [(0.78, 0.77, 0.74), (0.62, 0.61, 0.59), (0.70, 0.69, 0.67), (0.55, 0.54, 0.52),
				 (0.32, 0.40, 0.46), (0.88, 0.87, 0.84), (0.50, 0.50, 0.48), (0.25, 0.25, 0.25)],
	'brick': [(0.72, 0.36, 0.25), (0.55, 0.30, 0.24), (0.90, 0.84, 0.72), (0.62, 0.42, 0.32),
			  (0.35, 0.45, 0.50), (0.95, 0.92, 0.86), (0.40, 0.42, 0.38), (0.30, 0.45, 0.35)],
	'blueprint': [(0.12, 0.30, 0.70), (0.10, 0.25, 0.60), (0.15, 0.35, 0.78), (0.09, 0.22, 0.55),
				  (0.60, 0.80, 1.00), (0.90, 0.95, 1.00), (0.20, 0.40, 0.85), (0.95, 0.95, 1.00)],
	'neon': [(0.10, 0.10, 0.14), (0.16, 0.12, 0.22), (0.08, 0.12, 0.20), (0.14, 0.14, 0.18),
			 (1.00, 0.85, 0.35), (0.25, 0.25, 0.30), (0.20, 0.20, 0.26), (1.00, 0.30, 0.70)],
}
pp = comp.appendCustomPage('Palette')
pmenu(pp, 'Loadpalette', 'Load Palette', ['pick'] + list(PALETTES),
	  ['Load…', 'Pop', 'Pastel', 'Concrete', 'Brick', 'Blueprint', 'Neon'], 'pick')
toggle(pp, 'Shufflecolors', 'Shuffle Colors', False)
num(pp, 'Paletteshade', 'Palette Shade', 0.3, 0, 1, (True, True))
for i, lb in enumerate(('Walls A', 'Walls B (Cores)', 'Walls C (Towers)', 'Podium', 'Glass', 'Balconies', 'Roofs', 'Details')):
	rgb(pp, 'Color%d' % (i + 1), lb, PALETTES['pop'][i])
restore(saved)

ps = page('Style')
st = comp.par.Style
cur = st.eval()
st.menuNames, st.menuLabels = ['line', 'shaded', 'palette'], ['Line', 'Shaded', 'Palette']
st.default = 'palette'
st.val = cur if cur in st.menuNames else 'palette'
if getattr(comp.par, 'Glasstone', None) is None:
	g = num(ps, 'Glasstone', 'Glass Tone (Shaded)', 0.55, 0, 1, (True, True))
ps.sort('Style', 'Fillcolor', 'Basecolor', 'Glasstone', 'Shade', 'Lightaz', 'Lightel', 'Linecolor', 'Linewidth')
comp.par.Glasstone.enableExpr = "me.par.Style.eval() == 'shaded'"
comp.par.Shade.enableExpr = "me.par.Style.eval() == 'shaded'"
comp.par.Paletteshade.enableExpr = "me.par.Style.eval() == 'palette'"
comp.par.Findepth.enableExpr = 'me.par.Fins > 0'
comp.par.Banddepth.enableExpr = 'me.par.Bands > 0'
for n in ('Balconystyle', 'Balconydepth', 'Railing'):
	comp.par[n].enableExpr = 'me.par.Balconies > 0'

PE = '''# palette_exec: Load Palette escribe los 8 colores (siguen editables) y vuelve a "Load…" (se puede lanzar desde un pad)
PALETTES = %r


def onValueChange(par, prev):
	if par.name == 'Loadpalette' and par.eval() in PALETTES:
		c = par.owner
		for i, col in enumerate(PALETTES[par.eval()]):
			for ch, v in zip('rgb', col):
				setattr(c.par, 'Color%%d%%s' %% (i + 1, ch), v)
		run("op(args[0]).par.Loadpalette = 'pick'", c.path, delayFrames=1)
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
''' % PALETTES
pe = make(parameterexecuteDAT, 'palette_exec', -775, 750)
pe.text = PE
setpar(pe, 'op', '..')
setpar(pe, 'pars', 'Loadpalette')
setpar(pe, 'valuechange', True)
setpar(pe, 'active', True)

# ---------------------------------------------------------------------------
# 2. Geometría v2
# ---------------------------------------------------------------------------
GEO = '''__GEO__'''
comp.op('geo_script').text = GEO

# ---------------------------------------------------------------------------
# 3. Shaders
# ---------------------------------------------------------------------------
FILL_V = '''// fill_mat (vertex): una instancia = un lote de 256 triángulos; el molde da (esquina, nº en el lote)
uniform sampler2D sGeo;
uniform vec4 uGeo;      // x = filas de vértices (Rv), y = nº de triángulos, z = triángulos por lote
out vec3 vNrm;          // normal en el mundo
out vec3 vPos;          // posición en el mundo
out float vU;           // metros a lo largo del muro
flat out vec4 vF;       // elemento, código de ventana, bahía (m), color
void main()
{
	vec3 t = TDPos();
	int k = int(t.x + 0.5);
	int i = TDInstanceID() * int(uGeo.z + 0.5) + int(t.y + 0.5);
	if (i >= int(uGeo.y + 0.5))
	{
		gl_Position = vec4(2.0, 2.0, 2.0, 1.0);
		vNrm = vPos = vec3(0.0);
		vU = 0.0;
		vF = vec4(0.0);
		return;
	}
	int Rv = int(uGeo.x + 0.5);
	int vi = 3 * i + k;
	ivec2 c = ivec2(vi % 1024, vi / 1024);
	vec4 P = texelFetch(sGeo, c, 0);
	vec4 N = texelFetch(sGeo, c + ivec2(0, Rv), 0);
	vec4 A = texelFetch(sGeo, c + ivec2(0, 2 * Rv), 0);
	vNrm = N.xyz;
	vPos = P.xyz;
	vU = A.x;
	vF = vec4(P.w, A.y, A.z, A.w);
	gl_Position = uTDMats[TDCameraIndex()].proj * (uTDMats[TDCameraIndex()].cam * vec4(P.xyz, 1.0));
}
'''
FILL_P = '''// fill_mat (pixel): color por estilo y pieza, ventanas por SDF en metros (u a lo largo del muro, y), barandillas.
// Line = relleno plano; Shaded = un color con tono por orientación; Palette = 8 colores por pieza + tono suave.
// LOD: con la bahía o la planta por debajo de ~3–6 px, las ventanas se funden con el tono medio de la fachada.
uniform vec4 uStyle;    // x = estilo (0 Line, 1 Shaded, 2 Palette), y = Shade, z = Palette Shade, w = Glass Tone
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
in vec3 vNrm;
in vec3 vPos;
in float vU;
flat in vec4 vF;
layout(location = 0) out vec4 oFragColor;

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
	vec3 n = normalize(vNrm);
	int elem = int(vF.x + 0.5), wc = int(vF.y + 0.5), slot = int(vF.w + 0.5);
	float bay = max(vF.z, 0.1), fh = max(uWin.x, 0.5);
	float mpp = max(max(fwidth(vU), fwidth(vPos.y)), 1e-5);    // metros por píxel (fuera de las ramas)
	int st = int(uStyle.x + 0.5);
	vec3 wallC = st == 0 ? uFill.rgb : (st == 1 ? uBase.rgb : Swatch(slot));
	vec3 glassC = st == 0 ? uFill.rgb : (st == 1 ? uBase.rgb * uStyle.w : uC5.rgb);
	vec3 col = wallC;
	if (st == 2)
	{
		if (elem == 1) col = uC7.rgb;
		else if (elem == 2 || elem == 3) col = uC6.rgb;
		else if (elem == 4 || elem == 5) col = uC8.rgb;
	}
	float lw = uWin.w;
	float line = 0.0;
	if (elem == 0 && wc > 0)
	{
		float fl = floor(vPos.y / fh + 1e-4);
		float ly = vPos.y - fl * fh;
		float cx = (fract(vU / bay) - 0.5) * bay;
		int t = wc - 16 * (wc / 16);
		if (wc >= 16 && fl < 0.5)
			t = 7;                                              // planta baja comercial
		if (t > 0)
		{
			float area, mull;
			float d = Win(t, vec2(cx, ly - 0.52 * fh), bay, fh, area, mull);
			float lod = smoothstep(3.0, 6.0, min(bay, fh) * 0.5 / mpp);
			float g = clamp(0.5 - d / mpp, 0.0, 1.0);
			col = mix(col, glassC, mix(clamp(area, 0.0, 1.0), g, lod));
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
	float l = 0.3 + 0.7 * max(dot(n, normalize(uLight.xyz)), 0.0);
	float amt = st == 1 ? uStyle.y : (st == 2 ? uStyle.z : 0.0);
	col *= mix(1.0, l, amt);
	float a = st == 0 ? uFill.a : 1.0;
	vec4 c = vec4(col * a, a);
	float la = line * uLine.a;
	c = vec4(uLine.rgb * la, la) + c * (1.0 - la);
	oFragColor = TDOutputSwizzle(c);
}
'''
fm = comp.op('fill_mat')
comp.op('fill_mat_vertex').text = FILL_V
comp.op('fill_mat_pixel').text = FILL_P
ev = comp.op('edges_mat_vertex')
ev.text = ev.text.replace('ivec2(i % 1024, 2 * Rv + i / 1024)', 'ivec2(i % 1024, 3 * Rv + i / 1024)')
if '3 * Rv + i / 1024' not in ev.text:
	print('build2: AVISO, edges_mat_vertex no tiene el desplazamiento de las aristas')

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

U = "op('util').module."
P = 'parent().par.'
items = [('uGeo', (U + 'info(parent(), "rv")', U + 'info(parent(), "tris")', '256')),
		 ('uStyle', ("['line', 'shaded', 'palette'].index(%sStyle.eval())" % P, P + 'Shade', P + 'Paletteshade', P + 'Glasstone')),
		 ('uFill', tuple(P + 'Fillcolor' + c for c in 'rgba')),
		 ('uBase', tuple(P + 'Basecolor' + c for c in 'rgb')),
		 ('uLight', tuple(U + 'light(parent(), %d)' % i for i in range(3))),
		 ('uLine', tuple(P + 'Linecolor' + c for c in 'rgba')),
		 ('uWin', (P + 'Floorheight', P + 'Winwidth', P + 'Winheight', P + 'Windowline')),
		 ('uWin2', ("['solid', 'bars', 'glass'].index(%sRailing.eval())" % P,))]
items += [('uC%d' % i, tuple(P + 'Color%d%s' % (i, c) for c in 'rgb')) for i in range(1, 9)]
uniforms(fm, items)

gt = comp.op('geo_data')
gt.cook(force=True)
gi = comp.op('geo_info')
print('build2: OK  tris=%s edges=%s preset=%s' % (gi['tris', 1], gi['edges', 1], gi['preset', 1]))
