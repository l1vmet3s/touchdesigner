# scopeGEN — build3: paneles de tempo BPM (out4), Dial (out5) y Bars (out6) (fase 3)
# Ejecutar DENTRO del COMP después de build1 y build2 (Text DAT build3 → Run Script). Idempotente.
#
#   El reloj entra en los shaders como uniform array desde null_beats (sin Python por frame):
#     uniform float uClock[1] = beats del módulo (Sync: Timeline / Manual / Free).
#   BPM:  bpm_num (Text TOP: el tempo) + bpm_pos (Text TOP: compás.beat) → bpm_glsl → bpm_sw → out4
#         LED de beat (Accent en el golpe, Dim el resto).
#   Dial: dial_glsl: aro, marcas (beats del compás o 4 por beat), aguja que da una vuelta por beat o por
#         compás, estela tipo radar y destello en cada beat → dial_sw → out5
#   Bars: bars_data (Script TOP numpy: golpes del audio por paso del ciclo, se borran al pasar el cabezal)
#         → bars_glsl: compases × beats (× subdivisiones) en fila o en rejilla; el paso actual en Motif, lo
#         pasado con la opacidad del relleno, lo que falta en Dim, golpes en Accent → bars_sw → out6
#   Tipografía grande (común): página Style, sección Type (fuente, archivo, negrita); tamaños por panel.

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

def make(optype, name, x, y):
	o = comp.op(name)
	if o is not None and o.OPType != optype.__name__:
		o.destroy()
		o = None
	if o is None:
		o = comp.create(optype, name)
	o.nodeX, o.nodeY = x, y
	return o

def connect(dst, idx, src):
	ic = dst.inputConnectors[idx]
	if ic.connections and ic.connections[0].owner != src:
		ic.disconnect()
	if not ic.connections:
		ic.connect(src)

# Parámetros: se CREAN solo si faltan y se ACTUALIZAN si existen (sin destruir páginas: destruirlas rompía un
# instante las expresiones de los otros paneles que las leen y Run Script avisaba de una excepción). Los valores
# del usuario se conservan; los menús con un valor que ya no existe vuelven al default.
def page(name):
	for x in comp.customPages:
		if x.name == name:
			return x
	return comp.appendCustomPage(name)

def _get(name, create):
	p = getattr(comp.par, name, None)
	if p is not None:
		return p, False
	return create()[0], True

def num(pg, kind, name, label, default, lo, hi, clamp=(True, False)):
	p, new = _get(name, lambda: (pg.appendInt if kind == 'i' else pg.appendFloat)(name, label=label))
	p.label = label
	p.default = default
	p.min = p.normMin = lo
	p.max = p.normMax = hi
	p.clampMin, p.clampMax = clamp
	if new:
		p.val = default
	return p

def menu(pg, name, label, names, labels, default):
	p, new = _get(name, lambda: pg.appendMenu(name, label=label))
	p.label = label
	p.menuNames, p.menuLabels = names, labels
	p.default = default
	if new or str(p.eval()) not in names:
		p.val = default
	return p

def toggle(pg, name, label, default):
	p, new = _get(name, lambda: pg.appendToggle(name, label=label))
	p.label = label
	p.default = default
	if new:
		p.val = default
	return p

def text(pg, name, label, default, kind='str'):
	fn = {'str': pg.appendStr, 'file': pg.appendFile, 'strmenu': pg.appendStrMenu}[kind]
	p, new = _get(name, lambda: fn(name, label=label))
	p.label = label
	p.default = default
	if new:
		p.val = default
	return p

def color(pg, name, label, rgba, alpha=False):
	p0 = getattr(comp.par, name + 'r', None)
	new = p0 is None
	ps = (pg.appendRGBA if alpha else pg.appendRGB)(name, label=label) if new else list(p0.tuplet)
	for p, v in zip(ps, rgba):
		p.default = v
		if new:
			p.val = v
	return ps[0]

def size2(pg, name, label, vals):
	p0 = getattr(comp.par, name + '1', None)
	new = p0 is None
	ps = pg.appendInt(name, label=label, size=2) if new else list(p0.tuplet)
	for sp, v in zip(ps, vals):
		sp.default = v
		sp.min = sp.normMin = 16
		sp.normMax = 3840
		sp.clampMin = True
		if new:
			sp.val = v
	return ps[0]

C = {'bg': (0.043, 0.043, 0.043, 1.0), 'motif': (0.863, 1.0, 0.18), 'accent': (0.929, 0.929, 0.918),
	 'dim': (0.36, 0.36, 0.345), 'headbg': (0.11, 0.11, 0.106), 'headtext': (0.929, 0.929, 0.918),
	 'frame': (0.929, 0.929, 0.918), 'grid': (0.929, 0.929, 0.918)}
CL = {'bg': 'Background', 'motif': 'Motif', 'accent': 'Accent', 'dim': 'Dim', 'headbg': 'Header Background',
	  'headtext': 'Header Text', 'frame': 'Frame', 'grid': 'Grid'}

def panel_head(pg, pfx, out, title, size):
	toggle(pg, pfx + 'on', 'Enable (%s)' % out, True)
	for sub in size2(pg, pfx + 'size', 'Size', size).tuplet:
		sub.enableExpr = "me.par.Sizemode == 'panel'"
	text(pg, pfx + 'title', 'Title', title)
	head_info(pg, pfx)
	toggle(pg, pfx + 'showgrid', 'Show Grid', False)   # no 'grid': choca con el color Grid del panel (#295)

PER = ('bg', 'motif', 'headbg')                 # colores que puede cambiar cada panel; el resto, siempre comunes

def head_info(pg, pfx):
	"""Lado derecho de la cabecera: Auto (info técnica del panel), Custom (texto propio) u Off."""
	menu(pg, pfx + 'infomode', 'Header Right', ['auto', 'custom', 'off'], ['Auto (panel info)', 'Custom Text', 'Off'], 'auto')
	text(pg, pfx + 'infotext', 'Header Right Text', '')
	comp.par[pfx + 'infotext'].enableExpr = "me.par.%sinfomode == 'custom'" % pfx

def panel_colors(pg, pfx):
	"""Background, Motif y Header Background por panel (con Colors = Per Panel); quita los de versiones previas."""
	for k in C:
		if k not in PER and getattr(comp.par, pfx + k + 'r', None) is not None:
			getattr(comp.par, pfx + k + 'r').destroy()   # destruye la tupla RGB entera
	first = True
	for k in PER:
		p = color(pg, pfx + k, CL[k], C[k], alpha=(k == 'bg'))
		if first:
			p.startSection = True
			first = False
		for sub in p.tuplet:
			sub.enableExpr = "me.par.Colormode == 'panel'"

# ---------------------------------------------------------------------------
# 1. Parámetros
# ---------------------------------------------------------------------------
sp = page('Style')                               # tipografía grande: común, en Style
p = text(sp, 'Typefont', 'Big Type Font', 'Consolas', 'strmenu')
p.startSection = True
text(sp, 'Typefontfile', 'Big Type Font File (overrides)', '', 'file')
toggle(sp, 'Typebold', 'Big Type Bold', False)

pg = page('BPM')
panel_head(pg, 'Bpm', 'out4', 'TEMPO', (640, 240))
p = num(pg, 'i', 'Bpmdecimals', 'Decimals', 1, 0, 2, (True, True))
p.startSection = True
num(pg, 'f', 'Bpmfontsize', 'Number Size (px)', 120.0, 8.0, 600.0)
menu(pg, 'Bpmalign', 'Align', ['left', 'center', 'right'], ['Left', 'Center', 'Right'], 'center')
toggle(pg, 'Bpmposon', 'Position (bar.beat)', True)
num(pg, 'f', 'Bpmpossize', 'Position Size (px)', 28.0, 6.0, 200.0)
toggle(pg, 'Bpmled', 'Beat LED', True)
panel_colors(pg, 'Bpm')

pg = page('Dial')
panel_head(pg, 'Dial', 'out5', 'BEAT', (480, 480))
p = menu(pg, 'Dialturn', 'One Turn per', ['beat', 'bar'], ['Beat', 'Bar'], 'bar')
p.startSection = True
toggle(pg, 'Dialticks', 'Ticks', True)
num(pg, 'f', 'Dialtrail', 'Trail (fraction of a turn)', 0.25, 0.0, 1.0, (True, True))
num(pg, 'f', 'Dialflash', 'Beat Flash', 0.35, 0.0, 1.0, (True, True))
panel_colors(pg, 'Dial')

pg = page('Bars')
panel_head(pg, 'Bars', 'out6', 'BARS', (1280, 200))
p = num(pg, 'i', 'Barscount', 'Bars', 4, 1, 16, (True, True))
p.startSection = True
menu(pg, 'Barssub', 'Steps per Beat', ['1', '2', '4'], ['1 (beats)', '2 (8ths)', '4 (16ths)'], '1')
menu(pg, 'Barslayout', 'Layout', ['row', 'grid'], ['Row', 'Grid (one row per bar)'], 'row')
num(pg, 'f', 'Barsgap', 'Gap', 0.18, 0.0, 0.8, (True, True))
toggle(pg, 'Barshits', 'Mark Audio Hits', True)
num(pg, 'f', 'Barshitlevel', 'Hit Level (peak)', 0.5, 0.01, 1.0, (True, True))
panel_colors(pg, 'Bars')

comp.par.Bpmpossize.enableExpr = 'me.par.Bpmposon'
comp.par.Barshitlevel.enableExpr = 'me.par.Barshits'

try:
	order = ['Audio', 'Waveform', 'Scope', 'Bands', 'BPM', 'Dial', 'Bars', 'Colors', 'Style', 'Tempo', 'About']
	comp.sortCustomPages(*[n for n in order if n in [x.name for x in comp.customPages]])
except Exception as e:
	print('build3: AVISO, no pude ordenar páginas:', e)
print('build3: parámetros OK')

# ---------------------------------------------------------------------------
# 2. Datos y shaders
# ---------------------------------------------------------------------------
BARS_DATA = '''# bars_data (Script TOP): golpes del audio por paso del ciclo de Bars (Bars × Beats per Bar × Steps per Beat).
# Al pasar el cabezal por un paso se borra lo que tenía (del ciclo anterior); un golpe (el pico del trozo de
# audio del frame supera Hit Level viniendo de abajo, mínimo 0,12 s entre golpes) marca el paso actual.
# Textura pasos × 1: r = golpe. Con Freeze no cambia.
import numpy as np

STATE = {}


def onSetupParameters(scriptOp):
	return


def onPulse(par):
	return


def onCook(scriptOp):
	comp = scriptOp.parent()
	p = comp.par
	u = comp.op('util').module
	bpb = max(int(p.Beatsperbar.eval()), 1)
	sub = int(p.Barssub.eval())
	span = int(p.Barscount.eval()) * bpb
	steps = span * sub
	st = STATE.get(scriptOp.path)
	if st is None or st['key'] != steps:
		st = {'key': steps, 'img': np.zeros((1, steps, 4), dtype=np.float32), 'last': -1, 'pk': 0.0, 't': -1e9}
		STATE[scriptOp.path] = st
	img = st['img']
	if not p.Freeze.eval():
		b = u.beats(comp)
		s = int(((b % span) / span) * steps) % steps
		last = st['last']
		if s != last:                               # borrar los pasos que acaba de recorrer el cabezal
			k = (last + 1) % steps if last >= 0 else s
			for _ in range(steps):
				img[0, k, 0] = 0.0
				if k == s:
					break
				k = (k + 1) % steps
			st['last'] = s
		if p.Barshits.eval():
			a = comp.op('null_aud')
			pk = float(np.abs(a[0].numpyArray()).max()) if a is not None and a.numChans and a.numSamples else 0.0
			lv = float(p.Barshitlevel.eval())
			now = absTime.seconds
			if pk >= lv and st['pk'] < lv and now - st['t'] > 0.12:
				img[0, s, 0] = 1.0
				st['t'] = now
			st['pk'] = pk
	img[0, :, 3] = 1.0
	scriptOp.copyNumpyArray(img)
	return
'''

BPM = '''// bpm_glsl: panel BPM. Entradas: 0 = el número (Text TOP del tamaño del contenido), 4 = compás.beat.
uniform vec4 uT;      // LED, posición on, beats por compás, rejilla
uniform float uClock[1];
out vec4 fragColor;

void main()
{
	vec2 res = uTDOutputInfo.res.zw;
	vec2 p = vUV.st * res;
	vec4 bg = S(0);
	vec4 c = vec4(bg.rgb * bg.a, bg.a);
	vec4 r = contentRect(res);
	if (uT.w > 0.5) drawGrid(c, p, r);
	vec2 sz = r.zw - r.xy;
	float inside = inBox(p, r);
	vec2 uv = (p - r.xy) / sz;
	over(c, S(1).rgb, texture(sTD2DInputs[0], uv).a * inside);
	if (uT.y > 0.5) over(c, S(2).rgb, texture(sTD2DInputs[4], uv).a * inside);
	if (uT.x > 0.5) {                            // LED: arriba a la derecha del contenido
		float b = uClock[0];
		float ph = fract(b);
		bool down = mod(floor(b), max(uT.z, 1.0)) < 0.5;
		float s = clamp(min(sz.x, sz.y) * 0.09, 6.0, 40.0);
		vec4 led = vec4(r.z - s, r.w - s, r.z, r.w);
		vec3 lc = ph < 0.18 ? S(2).rgb : S(3).rgb;
		over(c, lc, inBox(p, led));
		if (down && ph < 0.18) over(c, S(1).rgb, inBox(p, led + vec4(s * 0.3, s * 0.3, -s * 0.3, -s * 0.3)));
	}
	drawChrome(c, p, res);
	fragColor = TDOutputSwizzle(c);
}
'''

DIAL = '''// dial_glsl: panel Dial. Aro y marcas en Dim (la del compás en Accent), aguja y estela en Motif, destello
// en Accent al empezar cada beat.
uniform vec4 uD;      // beats por vuelta, marcas, estela (fracción de vuelta), destello
uniform vec4 uE;      // rejilla, beats por compás, ·, ·
uniform float uClock[1];
out vec4 fragColor;

float segDist(vec2 p, vec2 a, vec2 b)
{
	vec2 ab = b - a;
	float t = clamp(dot(p - a, ab) / max(dot(ab, ab), 1e-6), 0.0, 1.0);
	return length(p - (a + ab * t));
}

void main()
{
	vec2 res = uTDOutputInfo.res.zw;
	vec2 p = vUV.st * res;
	vec4 bg = S(0);
	vec4 c = vec4(bg.rgb * bg.a, bg.a);
	vec4 r = contentRect(res);
	if (uE.x > 0.5) drawGrid(c, p, r);
	vec2 sz = r.zw - r.xy;
	vec4 L = S(10);
	float lw = L.x;
	vec2 ctr = (r.xy + r.zw) * 0.5;
	float R = min(sz.x, sz.y) * 0.5 - lw;
	vec2 q = p - ctr;
	float d = length(q);
	float TAU = 6.2831853;
	float b = uClock[0];
	float turn = fract(b / max(uD.x, 1e-3));
	float th = fract(atan(q.x, q.y) / TAU);       // 0 arriba, sentido horario
	// destello del beat
	float fb = fract(b);
	over(c, S(2).rgb, uD.w * pow(1.0 - fb, 4.0) * 0.6 * clamp(R - d + 0.5, 0.0, 1.0));
	// estela (radar)
	if (uD.z > 0.0) {
		float k = fract(turn - th);
		float a = (k < uD.z) ? (1.0 - k / uD.z) : 0.0;
		over(c, S(1).rgb, a * L.y * clamp(R - d + 0.5, 0.0, 1.0));
	}
	// aro
	over(c, S(3).rgb, lineCov(abs(d - R), lw));
	// marcas
	if (uD.y > 0.5) {
		float n = uD.x < 1.5 ? 4.0 : uD.x;        // por beat: cuartos; por compás: los beats
		float k = floor(th * n + 0.5);
		float ang = k / n * TAU;
		vec2 dir = vec2(sin(ang), cos(ang));
		float t = segDist(q, dir * R * 0.82, dir * R);
		bool first = mod(k, n) < 0.5;
		over(c, first ? S(2).rgb : S(3).rgb, lineCov(t, lw));
	}
	// aguja
	float ah = turn * TAU;
	vec2 hd = vec2(sin(ah), cos(ah));
	over(c, S(1).rgb, lineCov(segDist(q, vec2(0.0), hd * R * 0.96), lw));
	over(c, S(1).rgb, clamp(lw * 1.6 + 0.5 - d, 0.0, 1.0));
	drawChrome(c, p, res);
	fragColor = TDOutputSwizzle(c);
}
'''

BARS = '''// bars_glsl: panel Bars. Entrada 0 = bars_data (pasos × 1: golpe). Paso actual en Motif, pasados con la
// opacidad del relleno, futuros en Dim; primer paso de cada compás con una raya Accent; golpes = cuadrado Accent.
uniform vec4 uC;      // compases, beats por compás, pasos por beat, disposición (0 fila, 1 rejilla)
uniform vec4 uG;      // hueco, golpes, rejilla, ·
uniform float uClock[1];
out vec4 fragColor;

void main()
{
	vec2 res = uTDOutputInfo.res.zw;
	vec2 p = vUV.st * res;
	vec4 bg = S(0);
	vec4 c = vec4(bg.rgb * bg.a, bg.a);
	vec4 r = contentRect(res);
	if (uG.z > 0.5) drawGrid(c, p, r);
	vec2 sz = r.zw - r.xy;
	float bars = uC.x, perBar = uC.y * uC.z;
	float steps = bars * perBar;
	float span = bars * uC.y;
	float now = floor(fract(uClock[0] / span) * steps);
	vec2 uv = (p - r.xy) / sz;
	float cols = uC.w > 0.5 ? perBar : steps;
	float rows = uC.w > 0.5 ? bars : 1.0;
	vec2 cell = sz / vec2(cols, rows);
	float col = floor(uv.x * cols), row = floor(uv.y * rows);
	float i = (rows - 1.0 - row) * cols + col;    // arriba = el primer compás
	if (i >= 0.0 && i < steps && uv.x >= 0.0 && uv.y >= 0.0 && uv.x < 1.0 && uv.y < 1.0) {
		float g = uG.x * min(cell.x, cell.y) * 0.5;
		bool barStart = mod(i, perBar) < 0.5;
		vec2 c0 = r.xy + vec2(col, row) * cell;
		float gl = (uC.w < 0.5 && barStart && i > 0.5) ? g * 2.0 : g;   // más hueco entre compases (en fila)
		vec4 box = vec4(c0.x + gl, c0.y + g, c0.x + cell.x - g, c0.y + cell.y - g);
		float a = inBox(p, box);
		vec3 cc = i == now ? S(1).rgb : S(3).rgb;
		float al = i < now ? S(10).y : 1.0;
		if (i < now) cc = S(1).rgb;
		over(c, cc, a * al);
		if (barStart) over(c, S(2).rgb, inBox(p, vec4(box.x, box.w - max(2.0, S(10).x), box.z, box.w)));
		if (uG.y > 0.5 && texelFetch(sTD2DInputs[0], ivec2(int(i), 0), 0).r > 0.5) {
			vec2 m = (box.xy + box.zw) * 0.5;
			float h = min(box.z - box.x, box.w - box.y) * 0.18;
			over(c, S(2).rgb, inBox(p, vec4(m - h, m + h)));
		}
	}
	drawChrome(c, p, res);
	fragColor = TDOutputSwizzle(c);
}
'''

U = "op('util').module."
P = 'parent().par.'
COMMON = comp.op('glsl_common').text

def docked_shader(g, name, text, x, y):
	d = make(textDAT, name, x, y)
	d.par.language = 'glsl'
	d.text = text
	d.dock = g
	return d

def glsl_uniforms(g, unis):
	g.seq.vec.numBlocks = len(unis)
	for n, (uname, exprs) in enumerate(unis):
		setpar(g, 'vec%dname' % n, uname)
		for cn in 'xyzw':
			pv = getattr(g.par, 'vec%dvalue%s' % (n, cn))
			pv.mode = ParMode.CONSTANT
			pv.val = 0
		for cn, e in zip('xyzw', exprs):
			setexpr(g, 'vec%dvalue%s' % (n, cn), e)
	g.seq.array.numBlocks = 1                    # el reloj: uniform float uClock[1] desde null_beats
	setpar(g, 'array0name', 'uClock')
	setpar(g, 'array0type', 'float')
	setpar(g, 'array0chop', 'null_beats')
	setpar(g, 'array0arraytype', 'uniformarray')

def text_top(name, x, y, panel, text, fontsize, alignx, aligny, head):
	t = make(textTOP, name, x, y)
	setpar(t, 'outputresolution', 'custom')
	fn = 'head_res' if head else 'content_res'
	setexpr(t, 'resolutionw', "%s%s(parent(), '%s')[0]" % (U, fn, panel))
	setexpr(t, 'resolutionh', "%s%s(parent(), '%s')[1]" % (U, fn, panel))
	setexpr(t, 'text', text)
	pre = 'Header' if head else 'Type'
	setexpr(t, 'font', P + pre + 'font')
	setexpr(t, 'fontfile', P + pre + 'fontfile')
	setexpr(t, 'bold', P + pre + 'bold')
	setpar(t, 'fontsizexunit', 'pixels')
	setexpr(t, 'fontsizex', fontsize)
	setpar(t, 'keepfontratio', True)
	if head:
		setexpr(t, 'trackingx', P + 'Headertracking')
	setpar(t, 'alignx', alignx) if not alignx.startswith('parent') else setexpr(t, 'alignx', alignx)
	setpar(t, 'aligny', aligny)
	setpar(t, 'positionunit', 'pixels')
	if head:
		setexpr(t, 'positionx', ('-' if alignx == 'right' else '') + P + 'Headerpad')
	else:
		setpar(t, 'positionx', 0)
	setpar(t, 'positiony', 0)
	for ch, v in (('fontcolorr', 1), ('fontcolorg', 1), ('fontcolorb', 1), ('fontalpha', 1), ('bgalpha', 0)):
		setpar(t, ch, v)
	return t

def build_panel(panel, pfx, idx, out, label, shader, unis, extra_in, x0, y0):
	ttl = text_top(panel + '_title', x0 + 175, y0 - 150, panel, P + pfx + 'title', P + 'Headersize', 'left', 'center', True)
	inf = text_top(panel + '_info', x0 + 175, y0 - 300, panel, "%sinfo(parent(), '%s')" % (U, panel), P + 'Headersize', 'right', 'center', True)
	g = make(glslmultiTOP, panel + '_glsl', x0 + 350, y0)
	ins = [extra_in[0], comp.op('style_tex'), ttl, inf] + list(extra_in[1:])
	if [ic.connections[0].owner if ic.connections else None for ic in g.inputConnectors][:len(ins)] != ins:
		for ic in reversed(list(g.inputConnectors)):
			ic.disconnect()
		for j, s in enumerate(ins):
			g.inputConnectors[j].connect(s)
	ds = docked_shader(g, panel + '_glsl_shader', '#define PANEL %d\n' % idx + COMMON + shader, x0 + 350, y0 + 100)
	for d in list(g.docked):
		if d is not ds:
			d.destroy()
	setpar(g, 'pixeldat', panel + '_glsl_shader')
	setpar(g, 'computedat', '')
	setpar(g, 'outputresolution', 'custom')
	setexpr(g, 'resolutionw', "%ssize(parent(), '%s')[0]" % (U, panel))
	setexpr(g, 'resolutionh', "%ssize(parent(), '%s')[1]" % (U, panel))
	setpar(g, 'format', 'rgba8fixed')
	setpar(g, 'inputfiltertype', 'linear')
	glsl_uniforms(g, unis)
	sw = make(switchTOP, panel + '_sw', x0 + 525, y0)
	connect(sw, 0, comp.op('blank'))
	connect(sw, 1, g)
	setexpr(sw, 'index', '1 if %s%son else 0' % (P, pfx))
	o = make(outTOP, out, x0 + 700, y0)
	connect(o, 0, sw)
	o.par.label = label

# ---- BPM ----
ALIGN = "%sBpmalign.eval()" % P
num_t = text_top('bpm_num', 1400, -1700, 'bpm', U + 'bpm_text(parent())', P + 'Bpmfontsize', 'parent().par.Bpmalign.eval()', 'center', False)
pos_t = text_top('bpm_pos', 1400, -1850, 'bpm', U + 'pos_text(parent())', P + 'Bpmpossize', 'parent().par.Bpmalign.eval()', 'bottom', False)
setexpr(num_t, 'positiony', '%sBpmpossize * 0.6 if %sBpmposon else 0' % (P, P))   # el número sube si hay posición
# compás.beat: el texto lo escribe un CHOP Execute al cambiar el beat (por expresión, el Text TOP se rehacía
# en cada frame: 0,29 ms). beat_count = beats enteros (0 con el panel o la posición apagados: no dispara)
pos_t.par.text.mode = ParMode.CONSTANT
bc = make(constantCHOP, 'beat_count', 1050, -1850)
setpar(bc, 'const0name', 'beat')
setexpr(bc, 'const0value', "int(op('null_beats')[0]) if %sBpmon and %sBpmposon else 0" % (P, P))
nbc = make(nullCHOP, 'null_beat_count', 1225, -1850)
connect(nbc, 0, bc)
setpar(nbc, 'cooktype', 'always')               # el CHOP Execute no tira de su CHOP
pex = make(chopexecuteDAT, 'pos_exec', 1225, -2000)
setpar(pex, 'chop', 'null_beat_count')
setpar(pex, 'valuechange', True)
setpar(pex, 'offtoon', False)
pex.text = '''def onValueChange(channel, sampleIndex, val, prev):
	op('bpm_pos').par.text = op('util').module.pos_text(parent())
	return

def onOffToOn(channel, sampleIndex, val, prev):
	return

def whileOn(channel, sampleIndex, val, prev):
	return

def onOnToOff(channel, sampleIndex, val, prev):
	return

def whileOff(channel, sampleIndex, val, prev):
	return
'''
pos_t.par.text = comp.op('util').module.pos_text(comp)
build_panel('bpm', 'Bpm', 3, 'out4', 'BPM', BPM,
			[('uT', ('float(%sBpmled)' % P, 'float(%sBpmposon)' % P, P + 'Beatsperbar', 'float(%sBpmshowgrid)' % P))],
			[num_t, pos_t], 1400, -1700)

# ---- Dial ----
dial_blank = comp.op('blank')
build_panel('dial', 'Dial', 4, 'out5', 'Dial', DIAL,
			[('uD', ("1 if %sDialturn.eval() == 'beat' else %sBeatsperbar" % (P, P), 'float(%sDialticks)' % P, P + 'Dialtrail', P + 'Dialflash')),
			 ('uE', ('float(%sDialshowgrid)' % P, P + 'Beatsperbar', '0', '0'))],
			[dial_blank], 1400, -2200)

# ---- Bars ----
bdd = make(textDAT, 'bars_data_callbacks', 1400, -2550)
bdd.par.language = 'python'
bdd.text = BARS_DATA
bd = make(scriptTOP, 'bars_data', 1400, -2700)
for d in list(bd.docked):
	if d is not bdd:
		d.destroy()
setpar(bd, 'callbacks', 'bars_data_callbacks')
setpar(bd, 'format', 'rgba32float')
build_panel('bars', 'Bars', 5, 'out6', 'Bars', BARS,
			[('uC', (P + 'Barscount', P + 'Beatsperbar', 'float(%sBarssub.eval())' % P, "float(%sBarslayout.eval() == 'grid')" % P)),
			 ('uG', (P + 'Barsgap', 'float(%sBarshits)' % P, 'float(%sBarsshowgrid)' % P, '0'))],
			[bd], 1400, -2700)
for n in ('bpm_glsl', 'dial_glsl'):                  # texto: muestreo lineal
	setpar(comp.op(n), 'inputfiltertype', 'linear')
setpar(comp.op('bars_glsl'), 'inputfiltertype', 'nearest')
# ---------------------------------------------------------------------------
# 3. Tile del nodo: vista previa de los paneles activos (rejilla, cada uno encajado con su proporción)
# ---------------------------------------------------------------------------
TILE = '''// tile_glsl: los paneles activos en rejilla (cols = ceil(sqrt(n))), cada uno encajado en su celda.
// Entradas 0..5 = wave_sw … bars_sw (un panel apagado da un negro de 16 × 16 y no cocina).
uniform vec4 uOn0;    // wave, scope, bands, bpm activos
uniform vec4 uOn1;    // dial, bars, ·, ·
out vec4 fragColor;

vec2 InRes(int i)
{
	if (i == 0) return uTD2DInfos[0].res.zw;
	if (i == 1) return uTD2DInfos[1].res.zw;
	if (i == 2) return uTD2DInfos[2].res.zw;
	if (i == 3) return uTD2DInfos[3].res.zw;
	if (i == 4) return uTD2DInfos[4].res.zw;
	return uTD2DInfos[5].res.zw;
}
vec4 InTex(int i, vec2 uv)
{
	if (i == 0) return texture(sTD2DInputs[0], uv);
	if (i == 1) return texture(sTD2DInputs[1], uv);
	if (i == 2) return texture(sTD2DInputs[2], uv);
	if (i == 3) return texture(sTD2DInputs[3], uv);
	if (i == 4) return texture(sTD2DInputs[4], uv);
	return texture(sTD2DInputs[5], uv);
}
float isOn(int i) { return i < 4 ? uOn0[i] : uOn1[i - 4]; }

void main()
{
	vec2 res = uTDOutputInfo.res.zw;
	vec2 p = vUV.st * res;
	vec4 c = vec4(0.06, 0.06, 0.06, 1.0);
	int idx[6];
	int n = 0;
	for (int i = 0; i < 6; i++)
		if (isOn(i) > 0.5) { idx[n] = i; n++; }
	if (n > 0) {
		int cols = int(ceil(sqrt(float(n))));
		int rows = (n + cols - 1) / cols;
		vec2 cell = res / vec2(cols, rows);
		int cx = int(floor(p.x / cell.x));
		int cy = int(floor((res.y - p.y) / cell.y));          // arriba primero
		int k = cy * cols + cx;
		if (k < n) {
			int i = idx[k];
			vec2 o = vec2(float(cx) * cell.x, res.y - float(cy + 1) * cell.y);
			vec2 inner = cell - 8.0;
			vec2 I = max(InRes(i), vec2(1.0));
			float s = min(inner.x / I.x, inner.y / I.y);
			vec2 sz = I * s;
			vec2 lo = o + (cell - sz) * 0.5;
			vec2 uv = (p - lo) / sz;
			if (all(greaterThanEqual(uv, vec2(0.0))) && all(lessThanEqual(uv, vec2(1.0)))) {
				vec4 t = InTex(i, uv);
				c = vec4(t.rgb + c.rgb * (1.0 - t.a), 1.0);    // premultiplicado sobre el gris
			}
		}
	}
	fragColor = TDOutputSwizzle(c);
}
'''
tg = make(glslmultiTOP, 'tile_glsl', 2800, -1200)
tins = [comp.op(n + '_sw') for n in ('wave', 'scope', 'bands', 'bpm', 'dial', 'bars')]
if [ic.connections[0].owner if ic.connections else None for ic in tg.inputConnectors][:6] != tins:
	for ic in reversed(list(tg.inputConnectors)):
		ic.disconnect()
	for j, s in enumerate(tins):
		tg.inputConnectors[j].connect(s)
tsd = docked_shader(tg, 'tile_glsl_shader', TILE, 2800, -1100)
for d in list(tg.docked):
	if d is not tsd:
		d.destroy()
setpar(tg, 'pixeldat', 'tile_glsl_shader')
setpar(tg, 'computedat', '')
setpar(tg, 'outputresolution', 'custom')
setpar(tg, 'resolutionw', 800)
setpar(tg, 'resolutionh', 600)
setpar(tg, 'format', 'rgba8fixed')
setpar(tg, 'inputfiltertype', 'linear')
tg.seq.vec.numBlocks = 2
for n, (uname, pfxs) in enumerate((('uOn0', ('Wave', 'Scope', 'Bands', 'Bpm')), ('uOn1', ('Dial', 'Bars')))):
	setpar(tg, 'vec%dname' % n, uname)
	for cn in 'xyzw':
		pv = getattr(tg.par, 'vec%dvalue%s' % (n, cn))
		pv.mode = ParMode.CONSTANT
		pv.val = 0
	for cn, pf in zip('xyzw', pfxs):
		setexpr(tg, 'vec%dvalue%s' % (n, cn), 'float(%s%son)' % (P, pf))
nt = make(nullTOP, 'null_tile', 2975, -1200)
connect(nt, 0, tg)
comp.par.opviewer = './null_tile'                 # el tile del nodo: vista previa de los paneles activos

try:
	comp.par.Typefont.menuSource = "me.op('wave_title').par.font"
except Exception as e:
	print('build3: AVISO, menú de fuentes:', e)
comp.op('util').module.write_style(comp)
print('build3: hecho')
