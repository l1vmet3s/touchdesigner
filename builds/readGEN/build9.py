# readGEN — build9: Pause in Breaks para la cámara a beat (como mediaGEN 1.2 / clipjumpGEN)
# Ejecutar DENTRO de readGEN (con build1–8) o de una copia. Idempotente.
#
# Con Camera Auto (Auto Next a beat) y Pause in Breaks On, si pasan Break After segundos sin golpes de audio la cámara se
# queda donde está; cuando vuelve el golpe (el drop) sigue, y con Fire on Return salta al siguiente destacado en ese golpe.
# Necesita Audio On con algo que leer; sin audio no hace nada. Solo la cámara: Coverage a beat y la animación no se paran.

comp = me.parent()
TAG = 'build9'

am = comp.op('audiomod').module
pg = [p for p in comp.customPages if p.name == 'Audio'][0]
if getattr(comp.par, 'Breakpause', None) is None:
	am._toggle(pg, 'Breakpause', 'Pause Camera in Breaks', False)
	am._num(pg, 'Breaktime', 'Break After (s without hits)', 2.0, 0.25, 16.0, (True, False))
	am._toggle(pg, 'Breakdrop', 'Fire on Return', True)
	am._readonly(pg, 'Inbreak', 'In Break', 'Toggle')
comp.par.Breakpause.enableExpr = 'me.par.Audio'
for n in ('Breaktime', 'Breakdrop'):
	comp.par[n].enableExpr = 'me.par.Audio and me.par.Breakpause'

UTIL_ADD = '''

# ---- build9: Pause in Breaks de la cámara ----
def break_on(comp):
	"""Pause in Breaks: Audio On con algo que leer, la opción encendida y Break After s sin golpes (o ninguno aún)."""
	if not (pv(comp, 'Audio', False) and pv(comp, 'Breakpause', False)):
		return False
	am = comp.op('audiomod')
	if am is None or not am.module.hits_live(comp):
		return False
	t = am.module.state(comp).get('hit_t', -1e9)
	now = absTime.seconds
	if t > now:                                   # tiempo guardado de otra sesión (checklist #510)
		t = -1e9
	return now - t > float(pv(comp, 'Breaktime', 2.0))


def show_break(comp, b):
	comp.store('rg_brk', b)
	p = getattr(comp.par, 'Inbreak', None)
	if p is not None and bool(p.eval()) != b:
		p.readOnly = False
		p.val = b
		p.readOnly = True
'''

ON_HIT_OLD = "\tif not pv(comp, 'Audio', False):\n\t\treturn\n\tam = comp.op('audiomod')\n\tn = am.module.state(comp).get('hits', 0) if am is not None else 0\n"
ON_HIT_NEW = ("\tif not pv(comp, 'Audio', False):\n\t\treturn\n"
			  "\tif comp.fetch('rg_brk', False, search=False):                # vuelve el golpe tras un break\n"
			  "\t\tshow_break(comp, False)\n"
			  "\t\tcm0 = comp.op('camera')\n"
			  "\t\tif cm0 is not None and pv(comp, 'Breakdrop', True) and pv(comp, 'Camauto', False):\n"
			  "\t\t\tcm0.module.fire(comp, 'next')\n"
			  "\tam = comp.op('audiomod')\n\tn = am.module.state(comp).get('hits', 0) if am is not None else 0\n")
TICK_OLD = "\tcov_tick(comp)\n\tan = comp.op('anim')\n"
TICK_NEW = "\tshow_break(comp, break_on(comp)) if (pv(comp, 'Breakpause', False) or comp.fetch('rg_brk', False, search=False)) else None\n\tcov_tick(comp)\n\tan = comp.op('anim')\n"
CAM_OLD = "\t\t\tif last is not None and k != last:\n\t\t\t\tfire(comp, 'next')\n"
CAM_NEW = "\t\t\tif last is not None and k != last and not comp.fetch('rg_brk', False, search=False):   # en un break, quieta\n\t\t\t\tfire(comp, 'next')\n"


def patch(dat, old, new, what):
	t = dat.text.replace('\r\n', '\n')
	if new in t:
		return
	if t.count(old) != 1:
		print('{}: AVISO, no encontré {} en {}'.format(TAG, what, dat.name))
		return
	dat.text = t.replace(old, new)


ut = comp.op('util')
if 'def break_on' not in ut.text:
	ut.text = ut.text.rstrip('\n') + '\n' + UTIL_ADD
patch(ut, ON_HIT_OLD, ON_HIT_NEW, 'on_hit_extra')
patch(ut, TICK_OLD, TICK_NEW, 'tick')
patch(comp.op('camera'), CAM_OLD, CAM_NEW, 'el disparo a beat')
comp.unstore('rg_brk')
ut.module.init(comp)
print('{}: OK'.format(TAG))
