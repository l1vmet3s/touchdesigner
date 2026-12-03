# clipmixer — build1: carga de carpeta fiable + botón Refresh
# Ejecutar DENTRO del COMP (Text DAT build1 → Run Script). Idempotente.
#
# Problemas que corrige:
#  - param_exec tenía OP vacío → nunca se disparaba → folder1 no se refrescaba.
#  - Folder DAT solo relee la carpeta con refreshpulse (no al cambiar rootfolder).
#  - Tras cambiar de carpeta el clip viejo seguía hasta el siguiente cambio de vídeo.
#  - folder1 listaba carpetas y archivos de cualquier tipo → "Failed to open file".

comp = me.parent()

def setpar(o, name, val):
	p = getattr(o.par, name, None)
	if p is None:
		print('build1: AVISO, {} no tiene par {}'.format(o.path, name))
		return
	p.val = val

# --- 1. Parámetro Pulse "Refresh" en la página Controls --------------------
page = next((pg for pg in comp.customPages if pg.name == 'Controls'), None)
if page is None:
	page = comp.appendCustomPage('Controls')
if getattr(comp.par, 'Refresh', None) is None:
	page.appendPulse('Refresh', label='Refresh Folder')
print('build1: par Refresh OK')

# --- 2. folder1: solo archivos de vídeo, sin subcarpetas -------------------
f = comp.op('folder1')
setpar(f, 'type', 'files')
setpar(f, 'allextensions', False)
setpar(f, 'movieextensions', True)
setpar(f, 'subfolders', False)

# --- 3. beat_exec: lógica de carga compartida -------------------------------
comp.op('beat_exec').text = '''import random

MAX_START_FRAC = 0.85   # deja cola al final del clip para que el trozo tenga vídeo
BEATS_PER_BAR  = 4

def pick_new_video():
	folder = op('folder1')
	player = op('moviePlayer')
	n = folder.numRows - 1          # -1 por la fila de cabecera
	if n < 1:
		player.par.file = ''        # carpeta vacía/inexistente: no dejar el clip viejo
		print('clipmixer: carpeta sin vídeos ->', parent().par.Videofolder.eval())
		return
	current = player.par.file.eval()
	rows = [r for r in range(1, n + 1) if folder[r, 'path'].val != current] or [1]
	player.par.file = folder[random.choice(rows), 'path'].val

def jump_random():
	m = op('moviePlayer')
	m.par.cuepoint = random.uniform(0.0, MAX_START_FRAC)
	m.par.cuepulse.pulse()

def reload_folder():
	# El Folder DAT solo relee la carpeta con refreshpulse; el resultado
	# está disponible al frame siguiente, así que el clip se elige con 1 frame de retraso.
	op('folder1').par.refreshpulse.pulse()
	run("args[0].module.pick_new_video(); args[0].module.jump_random()", me, delayFrames=1)

def onOffToOn(channel, sampleIndex, val, prev):
	return

def whileOn(channel, sampleIndex, val, prev):
	return

def onOnToOff(channel, sampleIndex, val, prev):
	return

def whileOff(channel, sampleIndex, val, prev):
	return

def onValueChange(channel, sampleIndex, val, prev):
	beat = int(val)

	video_period = int(parent().par.Videobars.eval()) * BEATS_PER_BAR
	jump_period  = int(parent().par.Jumpbeats.eval())

	if beat % video_period == 0:
		pick_new_video()
	if beat % jump_period == 0:
		jump_random()
	return
'''

# --- 4. param_exec: vigilar Videofolder y Refresh del propio COMP ------------
pe = comp.op('param_exec')
setpar(pe, 'op', '..')
setpar(pe, 'pars', 'Videofolder Refresh')
setpar(pe, 'valuechange', True)
setpar(pe, 'onpulse', True)
pe.text = '''def onValueChange(par, prev):
	if par.name == 'Videofolder':
		op('beat_exec').module.reload_folder()
	return

def onValuesChanged(changes):
	return

def onPulse(par):
	if par.name == 'Refresh':
		op('beat_exec').module.reload_folder()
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

# --- 5. Carga inicial con la carpeta actual ---------------------------------
comp.op('beat_exec').module.reload_folder()
print('build1: hecho')
