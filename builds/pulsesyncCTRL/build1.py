# pulsesyncCTRL — build1: OSC de Pulse → tempo del proyecto (fase 1)
# Ejecutar DENTRO del COMP (Text DAT build1 → Run Script). Idempotente; conserva el panel.
# Sustituye a Sync_BPM_Pulse (en tox/Old/Sync_BPM_Pulse.tox).
#
#   osc_in (OSC In CHOP, Port del panel) → null_osc (Cook Always) → exec_osc (cambia `measure` = llega un mensaje)
#   util.on_msg(): Min Confidence → Fold → Smooth → Round (con histéresis) → /local/time tempo
#   state (lo que escribe on_msg) + live (signal por expresión) → merge_all → null_all
#   null_all → out1 bpm · out2 pulse · out3 confidence · out4 all
#   tile: BPM, los 4 beats de Pulse, estado y puerto
#
# Pulse manda ~30 mensajes/s con: bpm, confidence, beat (0–3) y measure (posición en el compás 0–4).
# Sync_BPM_Pulse escribía el bpm en bruto en cada mensaje (temblor de ±0,07 BPM medido).

comp = me.parent()

def setpar(o, name, val):
	p = getattr(o.par, name, None)
	if p is None:
		print('build1: AVISO, {} no tiene par {}'.format(o.path, name))
		return None
	try:
		p.val = val
	except Exception as e:
		print('build1: AVISO, {}.{} = {!r}: {}'.format(o.path, name, val, e))
	return p

def setexpr(o, name, expr):
	p = getattr(o.par, name, None)
	if p is None:
		print('build1: AVISO, {} no tiene par {}'.format(o.path, name))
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
			else:
				p.val = val
		except Exception as e:
			print('restore: AVISO', name, e)

# limpieza de Sync_BPM_Pulse (si se ejecuta sobre el COMP antiguo)
for n in ('oscin1', 'select1', 'null_tempo', 'chopexec1'):
	o = comp.op(n)
	if o is not None:
		o.destroy()

# ---------------------------------------------------------------------------
# 1. Parámetros
# ---------------------------------------------------------------------------
PAGES = ('Pulse', 'Tempo', 'View')
saved = snapshot(PAGES)
for pg in list(comp.customPages):
	if pg.name in PAGES:
		pg.destroy()

def num(page, kind, name, label, default, lo, hi, clamp=(True, True)):
	p = (page.appendFloat if kind == 'f' else page.appendInt)(name, label=label)[0]
	p.default = p.val = default
	p.normMin, p.normMax = lo, hi
	p.min, p.max = lo, hi
	p.clampMin, p.clampMax = clamp
	return p

def menu(page, name, label, names, labels, default):
	p = page.appendMenu(name, label=label)[0]
	p.menuNames, p.menuLabels = names, labels
	p.default = p.val = default
	return p

def readonly(page, kind, name, label):
	p = (page.appendStr if kind == 's' else page.appendFloat)(name, label=label)[0]
	p.readOnly = True
	return p

pg = comp.appendCustomPage('Pulse')
p = pg.appendToggle('Active', label='Active')[0]; p.default = p.val = True
num(pg, 'i', 'Port', 'OSC Port', 3335, 1024, 65535)
num(pg, 'f', 'Timeout', 'Signal Timeout (s)', 2.0, 0.2, 10.0, (True, False))
readonly(pg, 's', 'Status', 'Status')
readonly(pg, 'f', 'Bpmin', 'BPM (in)')
readonly(pg, 'f', 'Confin', 'Confidence (in)')

pg = comp.appendCustomPage('Tempo')
p = pg.appendToggle('Apply', label='Apply to Project Tempo')[0]; p.default = p.val = True
num(pg, 'f', 'Minconf', 'Min Confidence', 0.0, 0.0, 5.0, (True, False))
num(pg, 'f', 'Smooth', 'Smooth (s)', 0.5, 0.0, 5.0, (True, False))
menu(pg, 'Round', 'Round (BPM)', ['0', '0.01', '0.1', '0.5', '1'], ['Off', '0.01', '0.1', '0.5', '1'], '0.1')
p = pg.appendToggle('Fold', label='Fold Half / Double')[0]; p.default = p.val = True
for sub, v in zip(pg.appendFloat('Range', label='Range (BPM)', size=2), (80.0, 170.0)):
	sub.default = sub.val = v
	sub.normMin, sub.normMax = 40.0, 240.0
	sub.min, sub.max = 20.0, 400.0
	sub.clampMin = sub.clampMax = True
readonly(pg, 'f', 'Tempoout', 'Project Tempo')

pg = comp.appendCustomPage('View')
p = pg.appendToggle('Panel', label='Panel in Node Tile')[0]; p.default = p.val = True

restore(saved)
print('build1: parámetros OK')

# ---------------------------------------------------------------------------
# 2. Lógica
# ---------------------------------------------------------------------------
UTIL = '''# util: OSC de Pulse → tempo del proyecto. Python solo al llegar un mensaje (~30 por segundo).
# Estado en comp.storage: ps_t (segundos del último mensaje), ps_smooth (BPM suavizado),
# ps_beat (beat del mensaje anterior).
import math

STATE = ('t', 'raw', 'bpm', 'confidence', 'beat', 'measure', 'pulse', 'downbeat', 'phase_err')
JUMP = 0.08        # cambio de más del 8 %: se salta al valor nuevo (una rampa pasaría por tempos falsos)


def chan(comp, name, default=0.0):
	o = comp.op('null_osc')
	c = o.chan(name) if o is not None else None
	return float(c.eval()) if c is not None else default


def put(comp, **vals):
	st = comp.op('state')
	for k, v in vals.items():
		setattr(st.par, 'const%dvalue' % STATE.index(k), v)


def get(comp, name):
	c = comp.op('state').chan(name)
	return float(c.eval()) if c is not None else 0.0


def fold(comp, bpm):
	"""Pulse a veces detecta la mitad o el doble: se lleva al Range doblando o partiendo por 2.
	Con un rango de menos de una octava no se puede plegar sin oscilar: se deja como llega."""
	p = comp.par
	lo, hi = sorted((p.Range1.eval(), p.Range2.eval()))
	if not p.Fold.eval() or bpm <= 0 or hi < lo * 2.0:
		return bpm
	while bpm < lo:
		bpm *= 2.0
	while bpm > hi:
		bpm /= 2.0
	return bpm


def rounded(comp, v):
	"""Round con histéresis: solo cambia si se aleja 0,75 pasos del valor actual (no alterna
	entre dos valores cuando el suavizado queda justo en medio)."""
	step = float(comp.par.Round.eval())
	cur = get(comp, 'bpm')
	if step <= 0:
		return round(v, 3)
	if cur > 0 and abs(v - cur) < step * 0.75:
		return cur
	return round(round(v / step) * step, 3)


def on_msg(comp):
	"""Desde exec_osc: cambió `measure` → llegó un mensaje de Pulse."""
	p = comp.par
	if not p.Active.eval():
		return
	now = absTime.seconds
	raw, conf = chan(comp, 'bpm'), chan(comp, 'confidence')
	beat, meas = int(chan(comp, 'beat')), chan(comp, 'measure')
	last = comp.fetch('ps_t', None, search=False)
	dt = now - last if last is not None and last <= now else 1.0     # ps_t de otra sesión: como el primero
	comp.store('ps_t', now)
	put(comp, t=now, raw=raw, confidence=conf, beat=beat, measure=meas)

	prev = comp.fetch('ps_beat', None, search=False)
	comp.store('ps_beat', beat)
	if prev is not None and beat != prev:
		put(comp, pulse=1.0, downbeat=1.0 if beat == 0 else 0.0)
		run("args[0].op('util').module.put(args[0], pulse=0.0, downbeat=0.0)", comp, delayFrames=1)

	if raw <= 0 or conf < p.Minconf.eval():
		return                                    # poca confianza: se mantiene el tempo
	target = fold(comp, raw)
	sm = comp.fetch('ps_smooth', None, search=False)
	tau = p.Smooth.eval()
	if sm is None or tau <= 0 or dt > p.Timeout.eval() or abs(target - sm) > sm * JUMP:
		sm = target                               # primer mensaje, vuelta de la señal o salto (tema nuevo, Fold): sin rampa
	else:
		sm += (target - sm) * (1.0 - math.exp(-dt / tau))
	comp.store('ps_smooth', sm)
	bpm = rounded(comp, sm)
	if bpm != get(comp, 'bpm'):
		put(comp, bpm=bpm)
		refresh(comp)
	apply(comp)
	if 'lock' in globals():                       # Phase Lock (build2)
		lock(comp, meas, dt)


def apply(comp):
	bpm = get(comp, 'bpm')
	if not comp.par.Apply.eval() or bpm <= 0:
		return
	t = op('/local/time')
	if t is not None and abs(float(t.par.tempo.eval()) - bpm) > 1e-6:
		t.par.tempo = bpm


def signal(comp):
	p = comp.par
	return 1.0 if p.Active.eval() and 0.0 <= absTime.seconds - get(comp, 't') < p.Timeout.eval() else 0.0


def status(comp, sig=None):
	p = comp.par
	if sig is None:
		sig = signal(comp)
	if not p.Active.eval():
		return 'Off'
	if sig < 0.5:
		return 'No signal (port %d)' % p.Port.eval()
	return 'Receiving' + ('' if p.Apply.eval() else ' (Apply off)')


def refresh(comp):
	"""Lo que muestra el texto del tile (disp): solo cambia con el BPM, la señal o el panel."""
	d = comp.op('disp')
	if d is None:
		return
	d.par.const0value = get(comp, 'bpm')
	d.par.const1value = signal(comp)


def label(comp):
	b = comp.op('disp')['bpm'].eval()
	return '%.1f' % b if b > 0 else '---'


def info(comp):
	"""Lee la señal de disp, no signal(): absTime en la expresión haría cocinar el Text TOP cada frame."""
	sig = comp.op('disp')['signal'].eval()
	extra = lock_text(comp) if 'lock_text' in globals() else ''   # Phase Lock (build2)
	return 'Pulse  ·  :%d  ·  %s%s' % (comp.par.Port.eval(), status(comp, sig).split(' (port')[0], extra)
'''
ut = make(textDAT, 'util', 0, 400)
ut.par.language = 'python'
ut.text = UTIL
U = "op('util').module."
P = 'parent().par.'

osc = make(oscinCHOP, 'osc_in', 0, 200)
setexpr(osc, 'port', P + 'Port')
setexpr(osc, 'active', P + 'Active')
no = make(nullCHOP, 'null_osc', 175, 200)
no.inputConnectors[0].connect(osc)
setpar(no, 'cooktype', 'always')                # el CHOP Execute no tira de su CHOP
STUBS = '''def onOffToOn(channel, sampleIndex, val, prev):
	return

def whileOn(channel, sampleIndex, val, prev):
	return

def onOnToOff(channel, sampleIndex, val, prev):
	return

def whileOff(channel, sampleIndex, val, prev):
	return

def onValueChange(channel, sampleIndex, val, prev):
	op('util').module.%s(parent())
	return
'''
eo = make(chopexecuteDAT, 'exec_osc', 350, 200)
setpar(eo, 'chop', 'null_osc')
setpar(eo, 'channel', 'measure')
setpar(eo, 'valuechange', True)
setpar(eo, 'offtoon', False)
eo.text = STUBS % 'on_msg'

pe = make(parameterexecuteDAT, 'param_exec', 525, 200)
setpar(pe, 'op', '..')
setpar(pe, 'pars', 'Apply Active Port Panel Lock Align')
setpar(pe, 'valuechange', True)
setpar(pe, 'onpulse', True)
pe.text = '''def onValueChange(par, prev):
	u = op('util').module
	if par.name == 'Apply':
		u.apply(parent())
	u.refresh(parent())
	return

def onValuesChanged(changes):
	return

def onPulse(par):
	u = op('util').module
	if par.name == 'Align' and hasattr(u, 'align'):   # Phase Lock (build2)
		u.align(parent())
	return

def onExpressionChange(par, val, prev):
	return

def onExportChange(par, val, prev):
	return

def onEnableChange(par, val, prev):
	return

def onModeChange(par, val, prev):
	return
'''

st = make(constantCHOP, 'state', 0, 0)
STATE = ('t', 'raw', 'bpm', 'confidence', 'beat', 'measure', 'pulse', 'downbeat', 'phase_err')
for k, n in enumerate(STATE):
	setpar(st, 'const%dname' % k, n)
lv = make(constantCHOP, 'live', 0, -150)
setpar(lv, 'const0name', 'signal')
setexpr(lv, 'const0value', U + 'signal(parent())')
mg = make(mergeCHOP, 'merge_all', 175, -75)
mg.inputConnectors[0].connect(st)
mg.inputConnectors[1].connect(lv)
na = make(nullCHOP, 'null_all', 350, -75)
na.inputConnectors[0].connect(mg)
setpar(na, 'cooktype', 'always')
es = make(chopexecuteDAT, 'exec_signal', 525, -75)
setpar(es, 'chop', 'null_all')
setpar(es, 'channel', 'signal')
setpar(es, 'valuechange', True)
setpar(es, 'offtoon', False)
es.text = STUBS % 'refresh'

# salidas limpias: bpm, pulse, confidence, all (sin `t`)
for k, n in enumerate(('bpm', 'pulse', 'confidence')):
	s = make(selectCHOP, 'sel_' + n, 700, -200 - k * 120)
	s.inputConnectors[0].connect(na)
	setpar(s, 'channames', n)
	o = make(outCHOP, 'out%d' % (k + 1), 875, -200 - k * 120)
	o.inputConnectors[0].connect(s)
	o.par.label = n
sa = make(selectCHOP, 'sel_all', 700, -200 - 3 * 120)
sa.inputConnectors[0].connect(na)
setpar(sa, 'channames', '* ^t')
oa = make(outCHOP, 'out4', 875, -200 - 3 * 120)
oa.inputConnectors[0].connect(sa)
oa.par.label = 'all'

# ---------------------------------------------------------------------------
# 3. Tile: BPM, los 4 beats de Pulse, estado
# ---------------------------------------------------------------------------
W, H = 320, 120
PANEL = '''// panel: 4 beats de Pulse (el actual encendido, el 1 en naranja), LED de señal, fase en el compás
uniform vec4 uB;     // x = beat (0..3), y = measure (0..4), z = señal (0/1), w = pulso de downbeat
out vec4 fragColor;
void main() {
	vec2 uv = vUV.st;
	vec2 px = uv * uTDOutputInfo.res.zw;
	vec3 col = vec3(0.06);
	bool on = uB.z > 0.5;
	// 4 beats arriba a la derecha
	for (int k = 0; k < 4; k++) {
		vec2 c = vec2(uTDOutputInfo.res.z - 110.0 + float(k) * 26.0, uTDOutputInfo.res.w - 22.0);
		float d = length(px - c);
		if (d < 9.0) {
			bool cur = on && k == int(uB.x + 0.5);
			vec3 lit = (k == 0) ? vec3(1.0, 0.55, 0.15) : vec3(0.95);
			col = cur ? lit : vec3(0.2);
		}
	}
	// LED de señal
	if (length(px - vec2(14.0, uTDOutputInfo.res.w - 22.0)) < 6.0) col = on ? vec3(0.3, 0.9, 0.45) : vec3(0.85, 0.2, 0.2);
	// fase en el compás, abajo
	if (uv.y < 0.06) {
		col = vec3(0.16);
		if (on && uv.x < uB.y / 4.0) col = vec3(0.3, 0.8, 0.45);
	}
	fragColor = TDOutputSwizzle(vec4(col, 1.0));
}
'''
pd = make(textDAT, 'panel_shader', 1050, 200)
pd.par.language = 'glsl'
pd.text = PANEL
pb = make(glslTOP, 'panel_bg', 1050, 0)
setpar(pb, 'pixeldat', 'panel_shader')
setpar(pb, 'outputresolution', 'custom')
setpar(pb, 'resolutionw', W)
setpar(pb, 'resolutionh', H)
pb.seq.vec.numBlocks = 1
setpar(pb, 'vec0name', 'uB')
for cn, e in zip('xyzw', ("op('null_all')['beat']", "op('null_all')['measure']", "op('null_all')['signal']",
						  "op('null_all')['downbeat']")):
	setexpr(pb, 'vec0value' + cn, e)
for d in list(pb.docked):
	if d is not pd:
		d.destroy()

dp = make(constantCHOP, 'disp', 1050, -450)
setpar(dp, 'const0name', 'bpm')
setpar(dp, 'const1name', 'signal')
setpar(dp, 'const2name', 'lock')                 # Phase Lock (build2): 0 off · 1 ajustando · 2 en fase

def text(name, x, size, align, expr):
	t = make(textTOP, name, x, -300)
	setpar(t, 'outputresolution', 'custom')
	setpar(t, 'resolutionw', W)
	setpar(t, 'resolutionh', H)
	setpar(t, 'bgalpha', 0.0)
	setpar(t, 'alignx', align[0])
	setpar(t, 'aligny', align[1])
	setpar(t, 'borderspace1', 8)
	setpar(t, 'borderspace2', 8)
	setpar(t, 'fontsizexunit', 'pixels')
	setpar(t, 'fontsizex', size)
	setpar(t, 'fontautosize', 'fitiffat')
	setexpr(t, 'text', expr)
	return t

tb = text('panel_bpm', 1050, 44, ('left', 'center'), U + 'label(parent())')
ti = text('panel_info', 1225, 12, ('left', 'bottom'), U + 'info(parent())')
setpar(ti, 'borderspace2', 14)
pc = make(compositeTOP, 'panel_comp', 1225, 0)
pc.inputConnectors[0].connect(tb)
pc.inputConnectors[1].connect(ti)
pc.inputConnectors[2].connect(pb)                 # último input = fondo
setpar(pc, 'operand', 'over')
npn = make(nullTOP, 'null_panel', 1400, 0)
npn.inputConnectors[0].connect(pc)
comp.par.opviewer.expr = "'./null_panel' if me.par.Panel.eval() else './out4'"
comp.par.opviewer.mode = ParMode.EXPRESSION

try:
	comp.par.Status.expr = "me.op('util').module.status(me)"            # me = el COMP
	comp.par.Status.mode = ParMode.EXPRESSION
	comp.par.Bpmin.expr = "me.op('null_all')['raw']"
	comp.par.Bpmin.mode = ParMode.EXPRESSION
	comp.par.Confin.expr = "me.op('null_all')['confidence']"
	comp.par.Confin.mode = ParMode.EXPRESSION
	comp.par.Tempoout.expr = "op('/local/time').par.tempo"
	comp.par.Tempoout.mode = ParMode.EXPRESSION
except Exception as e:
	print('build1: AVISO, pars de lectura:', e)
ut.module.refresh(comp)
print('build1: hecho')
