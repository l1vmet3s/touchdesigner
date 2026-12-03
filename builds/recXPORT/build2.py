# recXPORT — build2: tile con el estado de la grabadora (fase 2, parte 1). Ejecutar DENTRO del COMP después de
# build1. Idempotente.
#
#   El nodo enseña lo que entra y, encima, el estado de un vistazo:
#     Reposo: marco gris fino, READY · Armado: marco y punto ámbar que parpadean con el beat, ARMED · beats que
#     faltan y una barra que se llena hasta el arranque · Grabando: marco rojo grueso, punto REC que late con el
#     beat, REC 2 / 4 BARS y la barra de progreso (en Free, rayas que avanzan) · Terminado: verde, SAVED nombre.mov
#     (3 s).
#   in1 → tile_src (Resolution, 640 px de ancho con la proporción de la entrada)
#   tile_label (build1) → tile_text (Text TOP: solo cocina cuando cambia el texto, #253)
#   tile_glsl (los dos + null_state + beats) → null_tile (opviewer). Solo cocina cuando el tile se ve.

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
		for d in list(o.docked):
			d.dock = None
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

u = comp.op('util')
MARK = '\n# ---- build2: tile ----\n'
u.text = u.text.split(MARK)[0] + MARK + '''
def tile_res(comp):
	i = comp.op('in1')
	w, h = (i.width, i.height) if i is not None and i.width > 1 else (16, 9)
	return 640, max(120, int(round(640 * h / w)))
'''
U = "op('util').module."

TILE = '''// recXPORT: tile. Entrada 0 = lo que entra (pequeño), 1 = el texto (banda de arriba).
uniform vec4 uS;    // armed, recording, progress, saved
uniform vec4 uA;    // arming (0–1 hasta el arranque), fase del beat, Free, segundos
uniform vec4 uM;    // nivel RMS del audio, ¿se graba audio? (build3)
out vec4 fragColor;
#define BAND 44.0
void main() {
	vec2 res = uTDOutputInfo.res.zw;
	vec2 px = vUV.st * res;
	vec3 c = texture(sTD2DInputs[0], vUV.st).rgb;
	bool armed = uS.x > 0.5, rec = uS.y > 0.5, saved = uS.w > 0.5;
	float ph = uA.y;
	vec3 col = rec ? vec3(0.95, 0.12, 0.1) : armed ? vec3(1.0, 0.68, 0.0) : saved ? vec3(0.2, 0.85, 0.38) : vec3(0.42);
	float blink = armed ? (ph < 0.5 ? 1.0 : 0.3) : 1.0;
	// banda oscura arriba para el texto
	if (px.y > res.y - BAND) c *= 0.3;
	// marco
	float bw = (rec || armed) ? 8.0 : (saved ? 6.0 : 3.0);
	float e = min(min(px.x, res.x - px.x), min(px.y, res.y - px.y));
	if (e < bw) c = mix(c, col, blink);
	// punto: REC late con el beat, ARMED parpadea (aro), reposo / guardado: punto quieto
	float d = length(px - vec2(bw + 20.0, res.y - BAND * 0.5));
	float dotA = clamp(11.0 - d, 0.0, 1.0);
	if (armed) dotA = clamp(1.5 - abs(d - 9.0), 0.0, 1.0) * blink;
	if (rec) dotA *= 0.55 + 0.45 * cos(6.2831853 * ph);
	c = mix(c, col, dotA);
	// barra de abajo: progreso (grabando) o cuenta hasta el arranque (armado)
	if ((rec || armed) && px.y > bw + 2.0 && px.y < bw + 14.0 && px.x > bw + 2.0 && px.x < res.x - bw - 2.0) {
		float x = (px.x - bw - 2.0) / (res.x - 2.0 * bw - 4.0);
		float f = rec ? uS.z : uA.x;
		bool on = x < f;
		if (rec && uA.z > 0.5) on = fract((px.x - uA.w * 60.0) / 24.0) < 0.5;     // Free: rayas que avanzan
		c = mix(c * 0.25, col, on ? 1.0 : 0.0);
	}
	// medidor de audio (arriba a la derecha): solo si la toma lleva audio
	if (uM.y > 0.5 && px.y > res.y - BAND * 0.5 - 5.0 && px.y < res.y - BAND * 0.5 + 5.0 && px.x > res.x - bw - 112.0 && px.x < res.x - bw - 12.0) {
		float x = (px.x - (res.x - bw - 112.0)) / 100.0;
		float lv = clamp((20.0 * log(max(uM.x, 1e-6)) / log(10.0) + 60.0) / 60.0, 0.0, 1.0);
		vec3 mc = x < 0.7 ? vec3(0.2, 0.85, 0.38) : x < 0.9 ? vec3(1.0, 0.68, 0.0) : vec3(0.95, 0.12, 0.1);
		c = x < lv ? mc : vec3(0.12);
	}
	// texto (blanco, premultiplicado)
	if (px.y > res.y - BAND) {
		vec4 tx = texture(sTD2DInputs[1], vec2(vUV.s, (px.y - (res.y - BAND)) / BAND));
		c = c * (1.0 - tx.a) + tx.rgb;
	}
	fragColor = TDOutputSwizzle(vec4(c, 1.0));
}
'''

src = make(resolutionTOP, 'tile_src', 1050, 0)
connect(src, 0, comp.op('in1'))
setpar(src, 'outputresolution', 'custom')
setexpr(src, 'resolutionw', U + 'tile_res(parent())[0]')
setexpr(src, 'resolutionh', U + 'tile_res(parent())[1]')

tt = make(textTOP, 'tile_text', 1050, -150)
setpar(tt, 'outputresolution', 'custom')
setexpr(tt, 'resolutionw', U + 'tile_res(parent())[0]')
setpar(tt, 'resolutionh', 44)
setpar(tt, 'dat', 'tile_label')
setpar(tt, 'text', '')
setpar(tt, 'fontsizexunit', 'pixels')
setpar(tt, 'fontsizex', 22)
setpar(tt, 'bold', True)
setpar(tt, 'alignx', 'left')
setpar(tt, 'aligny', 'center')
setpar(tt, 'positionunit', 'pixels')
setpar(tt, 'positionx', 56)
setpar(tt, 'positiony', 0)
for ch, v in (('fontcolorr', 1), ('fontcolorg', 1), ('fontcolorb', 1), ('fontalpha', 1), ('bgalpha', 0)):
	setpar(tt, ch, v)

tg = make(glslTOP, 'tile_glsl', 1225, 0)
connect(tg, 0, src)
connect(tg, 1, tt)
tsh = make(textDAT, 'tile_shader', 1225, 150)
tsh.par.language = 'glsl'
tsh.text = TILE
tsh.dock = tg
setpar(tg, 'pixeldat', 'tile_shader')
setpar(tg, 'format', 'rgba8fixed')
tg.seq.vec.numBlocks = 3
S = "op('null_state')['%s']"
for i, (n, ex) in enumerate((('uS', [S % 'armed', S % 'recording', S % 'progress', S % 'saved']),
							 ('uA', [S % 'arming', "op('null_beats')[0] % 1",
									 "float(parent().par.Length.eval() == 'free')", 'absTime.seconds % 1000']))):
	setpar(tg, 'vec%dname' % i, n)
	for cn, e in zip('xyzw', ex):
		setexpr(tg, 'vec%dvalue%s' % (i, cn), e)
setpar(tg, 'vec2name', 'uM')                      # build3 pone el nivel y si hay audio
if tg.par.vec2valuex.mode != ParMode.EXPRESSION:
	for cn in 'xyzw':
		setpar(tg, 'vec2value' + cn, 0)
for d in list(tg.docked):
	if d is not tsh:
		d.destroy()
nt = make(nullTOP, 'null_tile', 1400, 0)
connect(nt, 0, tg)
comp.par.opviewer = './null_tile'
print('build2: hecho')
