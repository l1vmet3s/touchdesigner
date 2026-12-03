# videoinGEN — build3: tile con preview, estado, tipo y nombre (fase 3)
# Ejecutar DENTRO del COMP, DESPUÉS de build1 y build2. Idempotente. Sin parámetros nuevos.
#
#   null_out (la salida ya encajada) ┐
#   tile_spec (x, y, texto; solo cambia con el estado) → tile_text (Text TOP) ┴→ tile_glsl → null_tile (opviewer)
#   tile_badge (Constant CHOP: bordes de la etiqueta del tipo y de la palabra de estado)
#   util += tile_sync() (se llama desde update; solo reescribe tile_spec / tile_badge si cambia algo)
#
#   Tile 640 × 440: banda de arriba (LED de estado, etiqueta CAM / NDI / SPOUT en flúor, nombre de la fuente),
#   preview de la salida en 640 × 360 con su proporción (cuadros = transparente) y banda de abajo
#   (resolución fuente → lienzo, fps, estado). Verde = Live, ámbar parpadeando = conectando / esperando,
#   rojo = señal perdida, gris = sin fuente / Off.

comp = me.parent()
TW, TH = 640, 440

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

# ---------------------------------------------------------------------------
# 1. util: textos del tile (se corta en la marca al re-ejecutar)
# ---------------------------------------------------------------------------
MARK = '# ---- build3: tile ----'
UTIL3 = MARK + '''
TILE_W, TILE_H, HEAD, FOOT = 640, 440, 44, 36
STATUS_WORD = {'off': 'OFF', 'none': 'NO SOURCE', 'waiting': 'WAITING', 'connecting': 'CONNECTING',
			   'live': 'LIVE', 'lost': 'LOST'}
CENTER = {'off': 'OFF', 'none': 'NO SOURCE', 'waiting': 'WAITING FOR SOURCE', 'connecting': 'CONNECTING'}
TEXT_W = {}

def text_w(comp, s):
	# ancho en px de un texto con la fuente del tile (en caché: evalTextSize cuesta)
	if s not in TEXT_W:
		try:
			TEXT_W[s] = float(comp.op('tile_text').evalTextSize(s)[0])
		except Exception:
			TEXT_W[s] = 11.0 * len(s)
	return TEXT_W[s]

def tile_sync(comp):
	s = st(comp)
	state = s.get('state', 'none')
	key = comp.par.Source.eval()
	typ, name = key_type(key)
	sc = comp.op('null_state')
	w, h, fps = int(sc['width'].eval()), int(sc['height'].eval()), int(sc['fps'].eval())
	cw, ch = canvas(comp)
	mode = comp.par.Onloss.eval()
	k = (state, key, w, h, fps, cw, ch, mode)
	if s.get('tile') == k:
		return
	s['tile'] = k
	x = chr(215)
	rows = []
	badge = PREFIX.get(typ, '')
	bx0 = bx1 = 0.0
	hy = TILE_H - HEAD // 2 - 7
	if badge:
		bx0 = 40.0
		rows.append((48, hy, badge))
		bx1 = 48.0 + text_w(comp, badge) + 8.0
		nm = name if len(name) <= 34 else name[:33] + chr(8230)
		rows.append((int(bx1 + 12), hy, nm))
	else:
		rows.append((40, hy, 'videoinGEN'))
	if state in ('live', 'lost') and w > 0:
		left = '%d %s %d  %s  %d %s %d' % (w, x, h, chr(8594), cw, x, ch)
		if state == 'live' and fps > 0:
			left += '  ' + chr(183) + '  %d fps' % fps
	else:
		left = '%s  %d %s %d' % (chr(8594), cw, x, ch)
	rows.append((16, 11, left))
	word = STATUS_WORD.get(state, '')
	if state == 'lost':
		word += {'hold': ' ' + chr(183) + ' HOLD', 'black': ' ' + chr(183) + ' BLACK', 'transparent': ''}[mode]
	sx = TILE_W - 16 - text_w(comp, word)
	rows.append((int(sx), 11, word))
	if state in CENTER:
		msg = CENTER[state]
		rows.append((int((TILE_W - text_w(comp, msg)) / 2), FOOT + (TILE_H - HEAD - FOOT) // 2 - 7, msg))
	d = comp.op('tile_spec')
	d.clear()
	d.appendRow(['x', 'y', 'text'])
	for r in rows:
		d.appendRow([str(r[0]), str(r[1]), r[2]])
	b = comp.op('tile_badge')
	_set(b.par.const0value, bx0)
	_set(b.par.const1value, bx1)
	_set(b.par.const2value, float(int(sx) - 2))

_update_b1 = update

def update(comp, t=None):
	_update_b1(comp, t)
	if comp.op('tile_spec') is not None:
		tile_sync(comp)
'''
u = comp.op('util')
txt = u.text
if MARK in txt:
	txt = txt[:txt.index(MARK)]
u.text = txt.rstrip() + '\n\n' + UTIL3

# ---------------------------------------------------------------------------
# 2. Red del tile
# ---------------------------------------------------------------------------
TILE = '''// videoinGEN: tile. Entrada 0 = la salida (null_out), 1 = los textos (Text TOP, blanco sobre transparente).
uniform vec4 uS;    // x: estado (0 off / sin fuente, 2 conectando / esperando, 3 live, 4 perdida), y: fase del parpadeo
uniform vec4 uB;    // x, y: bordes de la etiqueta del tipo (px); z: x donde empieza la palabra de estado
out vec4 fragColor;
#define HEAD 44.0
#define FOOT 36.0
void main() {
	vec2 R = uTDOutputInfo.res.zw;
	vec2 p = vUV.st * R;
	float st = uS.x;
	vec3 col = st > 3.5 ? vec3(0.95, 0.12, 0.1) : st > 2.5 ? vec3(0.2, 0.85, 0.38) : st > 1.5 ? vec3(1.0, 0.68, 0.0) : vec3(0.42);
	vec3 c = vec3(0.0);
	// preview de la salida, encajada entera en la zona del medio; cuadros donde es transparente
	if (p.y >= FOOT && p.y < R.y - HEAD) {
		vec2 b0 = vec2(0.0, FOOT), bs = vec2(R.x, R.y - HEAD - FOOT);
		vec2 S = uTD2DInfos[0].res.zw;
		vec2 D = S * min(bs.x / S.x, bs.y / S.y);
		vec2 q = (p - (b0 + bs * 0.5)) / D + 0.5;
		vec2 e = (0.5 - abs(q - 0.5)) * D;
		float inside = clamp(min(e.x, e.y) + 0.5, 0.0, 1.0);
		vec2 cell = floor(p / 12.0);
		float chk = mod(cell.x + cell.y, 2.0) < 0.5 ? 0.16 : 0.24;
		vec4 img = texture(sTD2DInputs[0], clamp(q, 0.0, 1.0));
		c = mix(vec3(0.05), vec3(chk) * (1.0 - img.a) + img.rgb, inside);
	}
	// LED (parpadea mientras conecta o espera)
	float blink = (st > 1.5 && st < 2.5) ? (uS.y < 0.5 ? 1.0 : 0.25) : 1.0;
	float d = length(p - vec2(22.0, R.y - HEAD * 0.5));
	c = mix(c, col * blink, clamp(8.0 - d, 0.0, 1.0));
	// etiqueta del tipo en flúor
	bool badge = p.y > R.y - HEAD + 10.0 && p.y < R.y - 10.0 && p.x > uB.x && p.x < uB.y;
	if (badge) c = vec3(0.8627, 1.0, 0.1804);
	// textos: negro en la etiqueta, blanco arriba, gris abajo, la palabra de estado en su color
	vec4 tx = texture(sTD2DInputs[1], vUV.st);
	vec3 ink = vec3(1.0);
	if (badge) ink = vec3(0.0);
	else if (p.y < FOOT) ink = p.x >= uB.z ? col : vec3(0.62);
	else if (p.y < R.y - HEAD) ink = vec3(0.85);
	c = mix(c, ink, tx.a);
	fragColor = TDOutputSwizzle(vec4(c, 1.0));
}
'''
spec = make(tableDAT, 'tile_spec', 875, -150)
spec.clear()
spec.appendRow(['x', 'y', 'text'])

bd = make(constantCHOP, 'tile_badge', 1050, -150)
for i, n in enumerate(('badge0', 'badge1', 'status0')):
	setpar(bd, 'const%dname' % i, n)

tt = make(textTOP, 'tile_text', 875, 0)
setpar(tt, 'specdat', 'tile_spec')
setpar(tt, 'text', '')
setpar(tt, 'outputresolution', 'custom')
setpar(tt, 'resolutionw', TW)
setpar(tt, 'resolutionh', TH)
setpar(tt, 'format', 'rgba8fixed')
setpar(tt, 'font', 'Arial')
setpar(tt, 'bold', True)
setpar(tt, 'fontsizexunit', 'pixels')
setpar(tt, 'fontsizex', 20)
setpar(tt, 'keepfontratio', True)
for n, v in (('fontcolorr', 1.0), ('fontcolorg', 1.0), ('fontcolorb', 1.0), ('fontalpha', 1.0),
			 ('bgcolorr', 0.0), ('bgcolorg', 0.0), ('bgcolorb', 0.0), ('bgalpha', 0.0)):
	setpar(tt, n, v)

tg = make(glslTOP, 'tile_glsl', 1050, 0)
connect(tg, 0, comp.op('null_out'))
connect(tg, 1, tt)
tsh = make(textDAT, 'tile_shader', 1225, 150)
tsh.par.language = 'glsl'
tsh.text = TILE
tsh.dock = tg
setpar(tg, 'pixeldat', 'tile_shader')
for d in list(tg.docked):
	if d is not tsh:
		d.destroy()
setpar(tg, 'pixeldat', 'tile_shader')
setpar(tg, 'format', 'rgba8fixed')
setpar(tg, 'outputresolution', 'custom')
setpar(tg, 'resolutionw', TW)
setpar(tg, 'resolutionh', TH)
setpar(tg, 'inputfiltertype', 'linear')
tg.seq.vec.numBlocks = 2
S = "op('null_state')['%s']"
B = "op('tile_badge')['%s']"
for i, (n, ex) in enumerate((('uS', ['3 * ' + S % 'live' + ' + 4 * ' + S % 'lost' + ' + 2 * ' + S % 'connecting',
									 '(absTime.frame % 40) / 40.0', '0', '0']),
							 ('uB', [B % 'badge0', B % 'badge1', B % 'status0', '0']))):
	setpar(tg, 'vec%dname' % i, n)
	for cn, e in zip('xyzw', ex):
		setexpr(tg, 'vec%dvalue%s' % (i, cn), e)

nt = make(nullTOP, 'null_tile', 1225, 0)
connect(nt, 0, tg)
comp.par.opviewer = './null_tile'

comp.clearScriptErrors(recurse=True)
u.module.STATE.get(comp.path, {}).pop('tile', None)
u.module.update(comp)
print('build3: hecho')
