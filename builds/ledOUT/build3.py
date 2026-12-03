# ledOUT — build3: tile del nodo (fase 3)
# Ejecutar DENTRO del COMP después de build1 y build2 (y otra vez si se re-ejecutan: corta el util en su marca).
#
#   Cabecera: LEDOUT · estado (SENDING / OFF) · protocolo → IP · Hz, LED (flúor = enviando, ámbar = aviso, gris = off)
#   Una fila por tira: nombre · sus LEDs (lo que sale, con un hueco entre LEDs si caben) · U.dirección · píxeles · orden
#   Pie: tempo y compás · Override / Test · nivel del audio
#
#   tick → tile_leds (Script TOP: una fila por tira remuestreada a 360 columnas)
#   tile_spec (Table DAT, solo se reescribe si cambia un texto) → tile_text (Text TOP, blanco sobre transparente)
#   tile_leds + tile_text → tile_draw (GLSL: fondo, barras, LEDs, textos teñidos por zona, LED de estado, nivel) → null_tile
#   opviewer = null_tile

comp = me.parent()
VERSION = '0.3.0'
W, H = 640, 360
HEAD, FOOT = 30, 30
LX0, LX1 = 150, 510               # zona de los LEDs (px)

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
	o.viewer = True
	return o

def connect(dst, idx, src):
	ic = dst.inputConnectors[idx]
	if ic.connections and ic.connections[0].owner != src:
		ic.disconnect()
	if not ic.connections:
		ic.connect(src)

def textdat(name, x, y, txt, lang='python'):
	d = make(textDAT, name, x, y)
	d.text = txt
	setpar(d, 'language', lang)
	return d

# ---------------------------------------------------------------------------
# 1. Lógica del tile (se añade al util desde su marca)
# ---------------------------------------------------------------------------
MARK = '# ==== fase 3'
PHASE3 = '''# ==== fase 3: tile ====
TW, TH, THEAD, TFOOT, TLX0, TLX1 = @GEOM@
TLW = TLX1 - TLX0


def tile_geom(comp):
	# (nº de filas, alto de fila en px, tamaño de letra; 0 = sin etiquetas)
	n = max(len(st(comp)['strips']), 1)
	rh = min(36.0, (TH - THEAD - TFOOT) / n)
	fs = 12 if rh >= 15 else 0
	return n, rh, fs


def cook_tile_leds(comp, sop):
	# fila = tira (la 1 arriba), TLW columnas: cada LED ocupa su tramo y, si cabe, deja 1 px de hueco (alfa 0)
	s = st(comp)
	rows = s.get('frame') or []
	h = max(len(rows), 1)
	img = np.zeros((h, TLW, 4), dtype=np.float32)
	c = np.arange(TLW)
	for i, r in enumerate(rows):
		n = len(r)
		if n == 0:
			continue
		led = np.minimum((c * n) // TLW, n - 1)
		y = h - 1 - i
		img[y, :, :3] = np.clip(r[led], 0.0, 1.0)
		a = np.ones(TLW, dtype=np.float32)
		if TLW / n >= 3.0:
			a[np.minimum(((c + 1) * n) // TLW, n - 1) != led] = 0.0
		img[y, :, 3] = a
	sop.copyNumpyArray(img)


def tile_rows_text(comp):
	s = st(comp)
	n, rh, fs = tile_geom(comp)
	out = [['x', 'y', 'text']]
	sending = bool(P(comp, 'Send')) and len(s['unis']) > 0
	proto = 'ART-NET' if P(comp, 'Protocol') == 'artnet' else 'SACN'
	ips = sorted(set(ip for ip, u in s['unis']))
	head = ('SENDING' if sending else 'OFF') + '   ' + proto + ' > ' + (', '.join(ips) or '-') + '   %d HZ' % int(P(comp, 'Rate'))
	out.append(['10', str(TH - 20), 'LEDOUT'])
	if s['warn']:
		head += '   ! ' + s['warn'][0].upper() + ('  (+%d)' % (len(s['warn']) - 1) if len(s['warn']) > 1 else '')
	out.append(['92', str(TH - 20), head])
	if fs:
		two = rh >= 28                      # filas altas: el patrón en una 2.ª línea (en flúor); si no, junto a la dirección
		for i, sp in enumerate(s['strips']):
			yc = TH - THEAD - (i + 0.5) * rh
			y = str(int(yc - fs * 0.35))
			out.append(['10', y, sp['name'][:18]])
			L = sp['pattern']
			pat = 'NO PATTERN' if L == 'off' else L.upper() + ' ' + chr(183) + ' ' + P(comp, L.upper() + 'type').upper()
			x = str(TLX1 + 10)
			if not sp['enable']:
				out.append([x, str(int(yc + 3)) if two else y, 'OFF'])      # mitad de arriba: en gris
			elif two:
				out.append([x, str(int(yc + 3)), 'U%d.%d  %d  %s' % (sp['uni'], sp['addr'], sp['npix'], sp['order'].upper())])
				out.append([x, str(int(yc - 12)), pat])
			else:
				out.append([x, y, 'U%d.%d  %s' % (sp['uni'], sp['addr'], pat.replace(' ' + chr(183), ''))])
	b = s.get('beats', 0.0)
	foot = '%.1f BPM  %d.%d' % (s.get('bpm', 0.0), int(b // 4) + 1, int(b % 4) + 1)
	ident = bool(s.get('ident'))
	test = P(comp, 'Test')
	if ident:
		foot += '   IDENTIFY'
	elif test != 'off':
		foot += '   TEST ' + test.upper()
	if s['target'] != 'off' or s.get('ovk', 1.0) < 1.0:
		foot += '   ' + P(comp, 'Ovstate').upper()
	if P(comp, 'Blackout'):
		foot += '   BLACKOUT'
	out.append(['10', '11', foot])
	if s.get('amode'):
		out.append([str(TW - 150), '11', 'AUDIO'])
	return out


def tile_update(comp):
	rows = tile_rows_text(comp)
	s = st(comp)
	if rows != s.get('tile_rows'):
		s['tile_rows'] = rows
		d = comp.op('tile_spec')
		d.clear()
		for r in rows:
			d.appendRow(r)


def tile_u(comp, k):
	# uniforms del tile: uRows = (filas, alto de fila, x0, x1), uState = (led, nivel, audio, 0)
	s = st(comp)
	n, rh, fs = tile_geom(comp)
	if k == 0:
		return (float(n), rh, float(TLX0), float(TLX1))[0:4]
	sending = bool(P(comp, 'Send')) and len(s['unis']) > 0
	led = 0.0 if not sending else (2.0 if s['warn'] else 1.0)
	return (led, float(s.get('lvl', 0.0)), 1.0 if s.get('amode') else 0.0, 0.0)


_tick_b2 = tick


def tick(comp):
	_tick_b2(comp)
	s = st(comp)
	ov, k = ov_now(comp)
	s['ovk'] = k
	tile_update(comp)
'''.replace('@GEOM@', '%d, %d, %d, %d, %d, %d' % (W, H, HEAD, FOOT, LX0, LX1))

util = comp.op('util')
txt = util.text
k = txt.find(MARK)
if k >= 0:
	txt = txt[:k]
util.text = txt.rstrip() + '\n\n\n' + PHASE3

# ---------------------------------------------------------------------------
# 2. Operadores del tile
# ---------------------------------------------------------------------------
LEDS_CB = '''# ledOUT tile_leds: una fila por tira, remuestreada a la zona de LEDs del tile
def onSetupParameters(scriptOp):
	return

def onPulse(par):
	return

def onCook(scriptOp):
	scriptOp.parent().op('tick')['n']
	scriptOp.parent().op('util').module.cook_tile_leds(scriptOp.parent(), scriptOp)
	return
'''

TILE_GLSL = '''// ledOUT tile: fondo, barras de las tiras, LEDs, textos teñidos por zona, LED de estado y nivel de audio
// sTD2DInputs[0] = tile_leds (fila = tira, la 1 arriba; alfa = dentro de un LED), [1] = textos (blanco sobre transparente)
uniform vec4 uRows;    // filas, alto de fila (px), x0, x1 de la zona de LEDs
uniform vec4 uState;   // LED (0 off, 1 enviando, 2 aviso), nivel 0..1, audio activo, -
out vec4 fragColor;

const vec3 PAPER = vec3(0.043);
const vec3 SOFT = vec3(0.11);
const vec3 INK = vec3(0.93);
const vec3 MUTED = vec3(0.6);
const vec3 FLU = vec3(0.863, 1.0, 0.18);
const vec3 AMBER = vec3(1.0, 0.62, 0.1);
const float HEAD = %d.0;
const float FOOT = %d.0;

void main()
{
	vec2 res = vec2(%d.0, %d.0);
	vec2 p = gl_FragCoord.xy;
	vec3 c = PAPER;
	float n = max(uRows.x, 1.0);
	float rh = uRows.y;
	float top = res.y - HEAD;
	// filas
	if (p.y < top && p.y > top - n * rh) {
		float fi = (top - p.y) / rh;
		float i = floor(fi);
		float fy = fract(fi);
		float bar = step(0.2, fy) * step(fy, 0.8);
		if (p.x >= uRows.z && p.x < uRows.w && bar > 0.0) {
			c = SOFT;
			vec2 uv = vec2((p.x - uRows.z) / (uRows.w - uRows.z), 1.0 - (i + 0.5) / n);
			vec4 led = texture(sTD2DInputs[0], uv);
			c = mix(c, led.rgb, led.a);
		}
		// raya fina entre filas
		if (rh >= 15.0 && fy < 1.0 / rh) c = mix(c, SOFT, 0.6);
	}
	// rayas de cabecera y pie
	if (abs(p.y - top) < 0.5 || abs(p.y - FOOT) < 0.5) c = vec3(0.25);
	// textos: cabecera en flúor, info de la derecha en gris, el resto en blanco
	vec4 tx = texture(sTD2DInputs[1], p / res);
	vec3 tint = INK;
	if (p.y > top) tint = (p.x < 86.0) ? FLU : INK;
	else if (p.y > FOOT && p.x > uRows.w) {
		// columna derecha: dirección en gris; con filas altas, el patrón (mitad de abajo de la fila) en flúor
		tint = MUTED;
		if (rh >= 28.0 && fract((top - p.y) / rh) > 0.5) tint = FLU;
	}
	else if (p.y <= FOOT) tint = MUTED;
	c = mix(c, tint, tx.a);
	// LED de estado (cabecera, a la derecha)
	vec2 lc = vec2(res.x - 18.0, res.y - HEAD * 0.5);
	float d = length(p - lc);
	vec3 lcol = uState.x > 1.5 ? AMBER : (uState.x > 0.5 ? FLU : vec3(0.3));
	c = mix(c, lcol, clamp(6.0 - d, 0.0, 1.0));
	// nivel del audio (pie, a la derecha)
	if (uState.z > 0.5) {
		float x0 = res.x - 100.0, x1 = res.x - 14.0;
		if (p.x > x0 && p.x < x1 && p.y > 11.0 && p.y < 19.0) {
			float f = (p.x - x0) / (x1 - x0);
			c = f < uState.y ? FLU : vec3(0.2);
		}
	}
	fragColor = TDOutputSwizzle(vec4(c, 1.0));
}
''' % (HEAD, FOOT, W, H)

U = "parent().op('util').module."

lcb = textdat('tile_leds_cb', 525, -75, LEDS_CB)
leds = make(scriptTOP, 'tile_leds', 525, -350)
for d in list(leds.docked):
	d.destroy()
leds.par.callbacks = 'tile_leds_cb'
setpar(leds, 'format', 'rgba16float')
setpar(leds, 'filtertype', 'nearest')

spec = make(tableDAT, 'tile_spec', 700, -225)
spec.clear()
spec.appendRow(['x', 'y', 'text'])
tt = make(textTOP, 'tile_text', 700, -350)
setpar(tt, 'outputresolution', 'custom')
setpar(tt, 'resolutionw', W)
setpar(tt, 'resolutionh', H)
setpar(tt, 'text', '')
tt.par.specdat = 'tile_spec'
setpar(tt, 'font', 'Arial')
setpar(tt, 'fontsizex', 12)
setpar(tt, 'fontsizexunit', 'pixels')
setpar(tt, 'alignx', 'left')
setpar(tt, 'aligny', 'bottom')
for ch in 'rgb':
	setpar(tt, 'fontcolor' + ch, 1.0)
	setpar(tt, 'bgcolor' + ch, 0.0)
setpar(tt, 'bgalpha', 0.0)

gl = make(glslTOP, 'tile_draw', 875, -350)
pix = textdat('tile_draw_pixel', 875, -225, TILE_GLSL, 'glsl')
for d in list(gl.docked):
	if d != pix:
		d.destroy()
gl.par.pixeldat = 'tile_draw_pixel'
setpar(gl, 'computedat', '')
pix.dock = gl
connect(gl, 0, leds)
connect(gl, 1, tt)
setpar(gl, 'outputresolution', 'custom')
setpar(gl, 'resolutionw', W)
setpar(gl, 'resolutionh', H)
setpar(gl, 'format', 'rgba8fixed')
gl.seq.vec.numBlocks = 2
for i, (name, k) in enumerate((('uRows', 0), ('uState', 1))):
	getattr(gl.par, 'vec%dname' % i).val = name
	for j, comp_ in enumerate('xyzw'):
		setexpr(gl, 'vec%dvalue%s' % (i, comp_), U + 'tile_u(parent(), %d)[%d]' % (k, j))
nt = make(nullTOP, 'null_tile', 1050, -350)
connect(nt, 0, gl)

comp.par.opviewer = './null_tile'
comp.par.Version.readOnly = False
comp.par.Version = VERSION
comp.par.Version.readOnly = True

util.module.init(comp)
if comp.op('audiomod') is not None:              # 1.1: lecturas del texto nuevo por val()
	comp.op('audiomod').module.relink(comp)
print('build3: OK (v%s)' % VERSION)
