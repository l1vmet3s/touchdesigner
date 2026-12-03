# switcherMIX — build2: tile con indicador (escena activa, nombre de la fuente, entradas, modo)
# Ejecutar DENTRO del COMP después de build1 (build1 → build2 → build3). Idempotente.
#
#   null_out → fit_tile (640×360) ─┐
#   hud_text (Text DAT) → hud (Text TOP, banda oscura) → over_tile → tile_out  (opviewer del COMP)
#
#   Línea 1: "> 2  smearFX"       escena activa y el COMP conectado a esa entrada (+ BREAK, 1.1)
#   Línea 2: "1 [2] 3 · · -"      [activa], · = sin cable, - = fuera de Scenes Used
#   Línea 3: modo                 MANUAL / AUTO 1/2 beat 80% / HIT /4 / AUTO 1 + HIT /4 · orden · Cut / Fade · TRIG
#   (1.1: build2 y build4 se pueden re-ejecutar en cualquier orden: cada uno corta solo su parte del util)
#
# El texto se reescribe solo si cambia: al cambiar de escena (go), al tocar un parámetro (hud_exec) y,
# para los cables (que no avisan a ninguna expresión), cada 30 frames (hud_frame, unos µs).
# El Text TOP solo cocina cuando cambia el DAT; los TOP del tile, solo cuando el tile se ve.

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

def make(optype, name, x, y):
	o = comp.op(name)
	if o is not None and o.OPType != optype.__name__:
		o.destroy()
		o = None
	if o is None:
		o = comp.create(optype, name)
	o.nodeX, o.nodeY = x, y
	return o

# ---------------------------------------------------------------------------
# 1. util: texto del indicador
# ---------------------------------------------------------------------------
MARK = '# ---- build2: tile ----'
HUD = MARK + '''
def source_name(comp, k):
	c = comp.inputConnectors[k - 1].connections
	return c[0].owner.name if c else ''


def hud_text(comp):
	p = comp.par
	cur = current(comp)
	name = source_name(comp, cur) or '(empty)'
	used = int(p.Scenesused.eval())
	cells = []
	for k in range(1, 7):
		if k == cur:
			cells.append('[%d]' % k)
		elif k > used:
			cells.append(' - ')
		elif not comp.inputConnectors[k - 1].connections:
			cells.append(' · ')
		else:
			cells.append(' %d ' % k)
	ev = p.Autoevery.eval()
	if ev == 'off':
		mode = 'MANUAL'
	else:
		lab = p.Autoevery.menuLabels[p.Autoevery.menuIndex]
		beat = 'AUTO ' + lab + (' beat' if ev in ('0.25', '0.5', '1') else ' beats')
		src = p.Autosource.eval() if hasattr(p, 'Autosource') else 'beat'
		audio = audio_on(comp) if 'audio_on' in globals() else False
		hit = 'HIT /%d' % int(p.Hitevery.eval()) if hasattr(p, 'Hitevery') else 'HIT'
		if src == 'hit' and audio:
			mode = hit
		elif src == 'beathit' and audio:
			mode = 'AUTO ' + lab + ' + ' + hit
		elif src != 'beat':
			mode = beat + ' (no audio)'               # sin audio, los golpes van por beats
		else:
			mode = beat
		ch = p.Chance.eval()
		if ch < 1.0:
			mode += ' %d%%' % round(ch * 100)
	if getattr(p, 'Inbreak', None) is not None and p.Inbreak.eval():
		name += '  BREAK'                             # en la línea 1: la 3 ya va justa (~38 caracteres)
	parts = [mode, p.Order.menuLabels[p.Order.menuIndex].split(' (')[0]]
	if p.Transition.eval() == 'fade':
		parts.append('Fade %.2g%s' % (p.Fadetime.eval(), 'b' if p.Fadeunit.eval() == 'beats' else 's'))
	else:
		parts.append('Cut')
	if p.Trigger.eval():
		parts.append('TRIG ' + p.Triggeraction.eval())
	return '> %d  %s\\n%s\\n%s' % (cur, name, ' '.join(cells), ' · '.join(parts))


def refresh_hud(comp):
	d = comp.op('hud_text')
	if d is None:
		return
	t = hud_text(comp)
	if d.text != t:
		d.text = t
'''
ut = comp.op('util')
t = ut.text
if MARK in t:                                  # quita solo lo suyo (hasta la marca siguiente: la de build4 se queda)
	i = t.index(MARK)
	j = t.find('\n# ---- ', i + len(MARK))
	t = t[:i].rstrip() + ('\n\n\n' + t[j + 1:] if j >= 0 else '')
ut.text = t.rstrip() + '\n\n\n' + HUD
# go() refresca el indicador en el mismo frame del cambio
t = ut.text
HOOK = "\tcomp.op('fade_speed').par.resetpulse.pulse()\n"
CALL = HOOK + "\tif 'refresh_hud' in globals():\n\t\trefresh_hud(comp)\n"
if CALL not in t and HOOK in t:
	ut.text = t.replace(HOOK, CALL, 1)
elif CALL not in t:
	print('build2: AVISO, no encuentro go() en util')

# ---------------------------------------------------------------------------
# 2. Red del tile
# ---------------------------------------------------------------------------
ht = make(textDAT, 'hud_text', 275, -400)
ht.par.language = 'plain'
ft = make(fitTOP, 'fit_tile', 275, -250)
ft.inputConnectors[0].connect(comp.op('null_out'))
setpar(ft, 'fit', 'fitbest')
setpar(ft, 'outputresolution', 'custom')
setpar(ft, 'resolutionw', 640)
setpar(ft, 'resolutionh', 360)
setpar(ft, 'bgcolora', 1.0)
hd = comp.op('hud')
if hd is not None:
	hd.destroy()                               # Text TOP recreado (fuente fija, #224)
hd = make(textTOP, 'hud', 450, -400)
setpar(hd, 'text', '')                     # si no, antepone su texto por defecto ('derivative') al del DAT
setpar(hd, 'dat', 'hud_text')
setpar(hd, 'outputresolution', 'custom')
setpar(hd, 'resolutionw', 640)
setpar(hd, 'resolutionh', 120)
setpar(hd, 'font', 'Consolas')
setpar(hd, 'fontsizex', 22.0)
setpar(hd, 'alignx', 'left')
setpar(hd, 'aligny', 'center')
setpar(hd, 'borderspace1', 16.0)
setpar(hd, 'linespacing', 0.0)
setpar(hd, 'bgcolorr', 0.0)
setpar(hd, 'bgcolorg', 0.0)
setpar(hd, 'bgcolorb', 0.0)
setpar(hd, 'bgalpha', 0.7)
ov = make(overTOP, 'over_tile', 450, -250)
ov.inputConnectors[0].connect(hd)
ov.inputConnectors[1].connect(ft)
setpar(ov, 'size', 'input2')
setpar(ov, 'prefit', 'nativeres')
setpar(ov, 'justifyv', 'bottom')
nt = make(nullTOP, 'tile_out', 625, -250)
nt.inputConnectors[0].connect(ov)

# ---------------------------------------------------------------------------
# 3. Refresco: parámetros (cualquiera del panel) y cables (cada 30 frames)
# ---------------------------------------------------------------------------
he = make(parameterexecuteDAT, 'hud_exec', 100, -400)
setpar(he, 'op', '..')
setpar(he, 'pars', '*')
setpar(he, 'custom', True)
setpar(he, 'builtin', False)
setpar(he, 'valuechange', True)
he.text = '''def onValueChange(par, prev):
	if par.name in ('Audiolevel', 'Current', 'Levellow', 'Levelmid', 'Levelhigh', 'Levelfull', 'Hits'):  # lecturas
		return
	op('util').module.refresh_hud(parent())
	return

def onValuesChanged(changes):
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
'''
hf = make(executeDAT, 'hud_frame', 100, -550)
setpar(hf, 'framestart', True)
hf.text = '''# los cables no avisan a ninguna expresión: cada 30 frames, comparar y reescribir si cambió
def onStart():
	return

def onCreate():
	return

def onExit():
	return

def onFrameStart(frame):
	if frame % 30 == 0:
		op('util').module.refresh_hud(parent())
	return

def onFrameEnd(frame):
	return

def onPlayStateChange(state):
	return

def onDeviceChange():
	return

def onProjectPreSave():
	return

def onProjectPostSave():
	return
'''
comp.op('util').module.refresh_hud(comp)
comp.par.opviewer = './tile_out'
print('build2: hecho')
