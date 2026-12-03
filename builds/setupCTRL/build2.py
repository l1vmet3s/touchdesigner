# setupCTRL — build2: entrada de audio del proyecto (fase 2)
# Ejecutar DENTRO del COMP DESPUÉS de build1 (Text DAT build2 → Run Script). Idempotente; conserva los valores de los pars.
# Si se vuelve a ejecutar build1, hay que volver a ejecutar build2 (build1 rehace util y el tile).
#
#   audioIn (Audio Device In, activo solo con Audio On) → chsw (Switch: Channels) → audio_gain (Math, interpolado por
#   muestra: Gain dB / Mute sin clics) → null_audio → out1 (audio)
#       chsw: 0 stereo (tal cual) · 1 mono (media) · 2 left (chan1) · 3 right (chan2)
#   null_audio → lv_rms → lv_rms_m → lv_rms_lag → lv_rms_n ─┐
#   null_audio → lv_sq → lv_max → lv_peak → lv_peak_lag → lv_peak_n ─┼→ lv_all → null_level → out2 (level: rms, peak, clip)
#   lv_peak → lv_clip_m → lv_clip_lim → lv_clip_lag → lv_clip_n ────┘
#   tile: tile_text (a la izquierda) → tile_meter (GLSL: barra dB con RMS + pico + LED de clip) → null_tile

comp = me.parent()
VERSION = '0.2.0'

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
	o.viewer = True
	return o

def connect(dst, idx, src):
	ic = dst.inputConnectors[idx]
	if ic.connections and ic.connections[0].owner != src:
		ic.disconnect()
	if not ic.connections:
		ic.connect(src)

def snapshot(pages):
	saved = {}
	for pg in comp.customPages:
		if pg.name in pages:
			for p in pg.pars:
				if p.readOnly or p.style in ('Pulse', 'Momentary', 'Header'):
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
			else:
				p.val = val
		except Exception as e:
			print('restore: AVISO', name, e)

def num(pg, kind, name, label, default, lo, hi, clamp=(False, False), cmin=None, cmax=None):
	p = (pg.appendFloat if kind == 'f' else pg.appendInt)(name, label=label)[0]
	p.normMin, p.normMax = lo, hi
	p.clampMin, p.clampMax = clamp
	if clamp[0]:
		p.min = lo if cmin is None else cmin
	if clamp[1]:
		p.max = hi if cmax is None else cmax
	p.default = p.val = default
	return p

def menu(pg, name, label, names, labels, default):
	p = pg.appendMenu(name, label=label)[0]
	p.menuNames, p.menuLabels = names, labels
	p.default = p.val = default
	return p

def toggle(pg, name, label, default=False):
	p = pg.appendToggle(name, label=label)[0]
	p.default = p.val = default
	return p

# ---------------------------------------------------------------------------
# 1. Parámetros: página Audio (se coloca entre Project y About)
# ---------------------------------------------------------------------------
saved = snapshot(('Audio',))
for pg in list(comp.customPages):
	if pg.name == 'Audio':
		pg.destroy()

pg = comp.appendCustomPage('Audio')
toggle(pg, 'Audio', 'Audio', False)                      # Off: no ocupa el dispositivo
p = pg.appendStrMenu('Device', label='Device')[0]
p.default = p.val = 'default'                            # el menú (etiquetas) lo rellena sync_devices al final
pg.appendPulse('Refresh', label='Reopen Device')
num(pg, 'f', 'Gain', 'Gain (dB)', 0.0, -60, 24)
toggle(pg, 'Mute', 'Mute', False)
menu(pg, 'Channels', 'Channels', ['stereo', 'mono', 'left', 'right'], ['Stereo', 'Mono Mix', 'Left', 'Right'], 'stereo')
restore(saved)
try:
	comp.sortCustomPages('Resolution', 'Project', 'Audio', 'About')
except Exception as e:
	print('build2: AVISO, orden de páginas:', e)
p = comp.par.Version
p.readOnly = False
p.default = p.val = VERSION
p.readOnly = True
print('build2: parámetros OK')

# ---------------------------------------------------------------------------
# 2. util: se corta en la marca y se añade la fase 2 (re-ejecutable)
# ---------------------------------------------------------------------------
MARK = '# ---- fase 2 ----'
UTIL2 = '''
def audio_line(comp):
	if not comp.par.Audio.eval():
		return 'AUDIO OFF'
	if comp.par.Mute.eval():
		return 'AUDIO MUTED'
	g = ('%+.1f' % comp.par.Gain.eval()).rstrip('0').rstrip('.')
	return 'AUDIO ' + g + ' DB'

def lv(c, name):
	# valor de un canal de nivel; 0 si el CHOP no tiene canales (Audio Off)
	if c.numChans == 0:
		return 0.0
	ch = c.chan(name)
	return float(ch.eval()) if ch is not None else 0.0

DEV_KEY = {}

def dev_name(comp, table_text):
	# nombre interno de TouchDesigner (con el GUID de Windows) del dispositivo elegido en Device, que guarda su
	# ETIQUETA; 'default' si no está en la lista de TD. table_text crea la dependencia con la tabla.
	val = comp.par.Device.eval()
	if val == 'default':
		return 'default'
	d = comp.op('devices')
	for r in range(d.numRows):
		if d[r, 1].val == val:
			return d[r, 0].val
	return 'default'

def sync_devices(comp):
	# Device muestra y guarda la etiqueta legible; la tabla devices (nombre interno, etiqueta) sale de la lista de TD,
	# se vuelve a mirar cada frame (unos µs) y el menú sigue a la lista cuando TD la actualiza.
	ad = comp.op('audioIn')
	d = comp.op('devices')
	if ad is None or d is None:
		return
	names, labels = list(ad.par.device.menuNames), list(ad.par.device.menuLabels)
	key = tuple(names)
	if DEV_KEY.get(comp.path) == key:
		return
	DEV_KEY[comp.path] = key
	d.clear()
	for n, l in zip(names, labels):
		d.appendRow([n, l])
	cur = comp.par.Device
	if list(cur.menuLabels) != labels:
		cur.menuNames = list(labels)
		cur.menuLabels = list(labels)
	v = cur.eval()
	if v not in labels and v in names:      # guardado con el nombre interno (versión anterior): pasa a la etiqueta
		cur.val = labels[names.index(v)]

def refresh_audio(comp):
	# Reopen Device: vuelve a leer la lista de dispositivos y reabre el Audio Device In (Active Off, y On 3 frames
	# después). El par active es una expresión: se cambia a constante y se restaura en reopen.
	ad = comp.op('audioIn')
	if ad is None:
		return
	DEV_KEY.pop(comp.path, None)
	sync_devices(comp)
	if comp.par.Audio.eval():
		ap = ad.par.active
		ap.mode = ParMode.CONSTANT
		ap.val = False
		run("op('" + comp.path + "').op('util').module.reopen('" + comp.path + "')", delayFrames=3)

def reopen(path):
	comp = op(path)
	if comp is None or comp.op('audioIn') is None:
		return
	ap = comp.op('audioIn').par.active
	ap.expr = "parent().par.Audio.eval()"
	ap.mode = ParMode.EXPRESSION

TILE_LINES[:] = [audio_line]
AUDIO_PARS = ('Audio', 'Gain', 'Mute', 'Channels')
_on_par_b1 = on_par
_refresh_b1 = refresh
_watch_b1 = watch

def refresh(comp):
	sync_devices(comp)
	_refresh_b1(comp)

def watch(comp):
	sync_devices(comp)
	_watch_b1(comp)

def on_par(comp, par):
	if par.name == 'Refresh':
		refresh_audio(comp)
	elif par.name in AUDIO_PARS:
		sync(comp)
	else:
		_on_par_b1(comp, par)
'''
u = comp.op('util')
t = u.text
i = t.find(MARK)
if i >= 0:
	t = t[:i]
u.text = t.rstrip(chr(10)) + chr(10) + chr(10) + MARK + chr(10) + UTIL2

# ---------------------------------------------------------------------------
# 3. Audio: dispositivo → canales → ganancia → salida
# ---------------------------------------------------------------------------
P = 'parent().par.'
dv = make(tableDAT, 'devices', 0, -450)         # (nombre interno de TD, etiqueta) de cada dispositivo
ad = make(audiodeviceinCHOP, 'audioIn', 0, -600)
setexpr(ad, 'device', "mod('util').dev_name(parent(), op('devices').text)")
for n, v in (('driver', 'default'), ('inputs', '*')):     # un build anterior los ataba a pars (Driver / Inputs) que ya no existen
	q = getattr(ad.par, n)
	q.mode = ParMode.CONSTANT
	q.val = v
setexpr(ad, 'active', P + 'Audio.eval()')
setpar(ad, 'format', 'stereo')
setpar(ad, 'errormissing', False)

cm = make(mathCHOP, 'ch_mono', 175, -750)
connect(cm, 0, ad)
setpar(cm, 'chanop', 'avg')
cl = make(selectCHOP, 'ch_left', 175, -600)
connect(cl, 0, ad)
setpar(cl, 'channames', 'chan1')
cr = make(selectCHOP, 'ch_right', 175, -450)
connect(cr, 0, ad)
setpar(cr, 'channames', 'chan2')

sw = make(switchCHOP, 'chsw', 350, -600)
for k, s in enumerate((ad, cm, cl, cr)):
	connect(sw, k, s)
setexpr(sw, 'index', "['stereo', 'mono', 'left', 'right'].index(parent().par.Channels.eval())")

ag = make(mathCHOP, 'audio_gain', 525, -600)
connect(ag, 0, sw)
setpar(ag, 'interppars', True)        # el Gain se interpola muestra a muestra dentro del bloque: sin clics
setexpr(ag, 'gain', '0.0 if parent().par.Mute.eval() else 10.0 ** (parent().par.Gain.eval() / 20.0)')
na = make(nullCHOP, 'null_audio', 700, -600)
connect(na, 0, ag)
o1 = make(outCHOP, 'out1', 875, -600)
setpar(o1, 'label', 'audio')
connect(o1, 0, na)

# ---------------------------------------------------------------------------
# 4. Nivel: rms, peak (con caída) y clip (0..1, decae ~1 s)
# ---------------------------------------------------------------------------
lr = make(analyzeCHOP, 'lv_rms', 875, -750)
connect(lr, 0, na)
setpar(lr, 'function', 'rmspower')
lm = make(mathCHOP, 'lv_rms_m', 1050, -750)
connect(lm, 0, lr)
setpar(lm, 'chanop', 'avg')
ll = make(lagCHOP, 'lv_rms_lag', 1225, -750)
connect(ll, 0, lm)
setpar(ll, 'lag1', 0.02)
setpar(ll, 'lag2', 0.2)
ln = make(renameCHOP, 'lv_rms_n', 1400, -750)
connect(ln, 0, ll)
setpar(ln, 'renamefrom', '*')
setpar(ln, 'renameto', 'rms')

sq = make(mathCHOP, 'lv_sq', 875, -900)
connect(sq, 0, na)
setpar(sq, 'preop', 'square')
mx = make(analyzeCHOP, 'lv_max', 1050, -900)
connect(mx, 0, sq)
setpar(mx, 'function', 'maximum')
pk = make(mathCHOP, 'lv_peak', 1225, -900)
connect(pk, 0, mx)
setpar(pk, 'chanop', 'max')
setpar(pk, 'postop', 'root')
pl = make(lagCHOP, 'lv_peak_lag', 1400, -900)
connect(pl, 0, pk)
setpar(pl, 'lag1', 0.0)
setpar(pl, 'lag2', 0.3)
pn = make(renameCHOP, 'lv_peak_n', 1575, -900)
connect(pn, 0, pl)
setpar(pn, 'renamefrom', '*')
setpar(pn, 'renameto', 'peak')

cc = make(mathCHOP, 'lv_clip_m', 1400, -1050)
connect(cc, 0, pk)
setpar(cc, 'fromrange1', 0.99)
setpar(cc, 'fromrange2', 1.0)
setpar(cc, 'torange1', 0.0)
setpar(cc, 'torange2', 1.0)
cq = make(limitCHOP, 'lv_clip_lim', 1575, -1050)
connect(cq, 0, cc)
setpar(cq, 'type', 'clamp')
setpar(cq, 'min', 0)
setpar(cq, 'max', 1)
cg = make(lagCHOP, 'lv_clip_lag', 1750, -1050)
connect(cg, 0, cq)
setpar(cg, 'lag1', 0.0)
setpar(cg, 'lag2', 1.0)
cn = make(renameCHOP, 'lv_clip_n', 1925, -1050)
connect(cn, 0, cg)
setpar(cn, 'renamefrom', '*')
setpar(cn, 'renameto', 'clip')

ma = make(mergeCHOP, 'lv_all', 2100, -900)
for k, s in enumerate((ln, pn, cn)):
	connect(ma, k, s)
nl = make(nullCHOP, 'null_level', 2275, -900)
connect(nl, 0, ma)
o2 = make(outCHOP, 'out2', 2450, -900)
setpar(o2, 'label', 'level')
connect(o2, 0, nl)

# ---------------------------------------------------------------------------
# 5. Tile: texto a la izquierda + medidor (barra en dB con RMS y pico, LED de clip)
# ---------------------------------------------------------------------------
METER = '''// setupCTRL: medidor del tile. Barra de -60 a 0 dB (RMS relleno, pico en línea) y LED de clip, a la derecha del texto.
uniform vec4 uLevel;    // rms, peak, clip (0..1), audio on (0 / 1)
out vec4 fragColor;

float db01(float v) {
	return clamp((20.0 * log(max(v, 1e-5)) / log(10.0) + 60.0) / 60.0, 0.0, 1.0);
}
float box(vec2 p, vec2 lo, vec2 hi) {
	return step(lo.x, p.x) * step(p.x, hi.x) * step(lo.y, p.y) * step(p.y, hi.y);
}
void main() {
	vec4 base = texture(sTD2DInputs[0], vUV.st);
	vec2 res = uTD2DInfos[0].res.zw;
	vec2 p = floor(vUV.st * res) + 0.5;
	vec3 flu = vec3(0.8627, 1.0, 0.1804);
	float on = uLevel.w;
	float dim = mix(0.35, 1.0, on);
	vec2 b0 = vec2(res.x - 64.0, 14.0), b1 = vec2(res.x - 24.0, 164.0);
	vec2 l0 = vec2(res.x - 64.0, 174.0), l1 = vec2(res.x - 24.0, 190.0);
	float line = box(p, b0, b1) - box(p, b0 + 1.0, b1 - 1.0);
	float inner = box(p, b0 + 1.0, b1 - 1.0);
	float h = b1.y - b0.y - 2.0;
	float yr = b0.y + 1.0 + h * db01(uLevel.x);
	float yp = b0.y + 1.0 + h * db01(uLevel.y);
	float fill = inner * step(p.y, yr) * on;
	float pk = inner * step(abs(p.y - yp), 1.0) * on;
	float led = box(p, l0 + 1.0, l1 - 1.0) * step(0.5, uLevel.z) * on;
	float ledLine = box(p, l0, l1) - box(p, l0 + 1.0, l1 - 1.0);
	vec3 c = base.rgb;
	c = mix(c, flu * dim, clamp(line + ledLine, 0.0, 1.0));
	c = mix(c, flu, max(max(fill, pk), led));
	fragColor = TDOutputSwizzle(vec4(c, 1.0));
}
'''
tt = comp.op('tile_text')
setpar(tt, 'alignx', 'left')
setpar(tt, 'fontsizex', 30)
setpar(tt, 'borderspace1', 18)
setpar(tt, 'borderspace2', 0)
gm = make(glslTOP, 'tile_meter', 350, -250)
connect(gm, 0, tt)
msh = make(textDAT, 'tile_meter_shader', 350, -400)
msh.par.language = 'glsl'
msh.text = METER
msh.dock = gm
setpar(gm, 'pixeldat', 'tile_meter_shader')
setpar(gm, 'format', 'rgba8fixed')
gm.seq.vec.numBlocks = 1
setpar(gm, 'vec0name', 'uLevel')
setexpr(gm, 'vec0valuex', "mod('util').lv(op('null_level'), 'rms')")
setexpr(gm, 'vec0valuey', "mod('util').lv(op('null_level'), 'peak')")
setexpr(gm, 'vec0valuez', "mod('util').lv(op('null_level'), 'clip')")
setexpr(gm, 'vec0valuew', '1.0 if parent().par.Audio.eval() else 0.0')
for d in list(gm.docked):
	if d is not msh:
		d.destroy()
nt = comp.op('null_tile')
nt.nodeX, nt.nodeY = 525, -250
connect(nt, 0, gm)

# ---------------------------------------------------------------------------
# 6. Puesta en marcha
# ---------------------------------------------------------------------------
pe = comp.op('parexec')
setpar(pe, 'pars', 'Ratio Size Width Height Swap Fps Audio Refresh Gain Mute Channels')
u.module.DEV_KEY.pop(comp.path, None)
u.module.sync_devices(comp)                                  # al final: audioIn ya existe; rellena la tabla y el menú
comp.clearScriptErrors(recurse=True)
pe.cook(force=True)
u.module.sync(comp)
print('build2: hecho')
