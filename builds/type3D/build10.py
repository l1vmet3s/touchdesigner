# type3D — build10: selector de fuentes completo
# Ejecutar DENTRO del COMP (después de build1…build8 y antes de build9 al exportar). Idempotente.
#
#   - Font: desplegable con todas las fuentes del sistema (lista viva del Text TOP `metrics`)
#   - Style: las variantes reales de la fuente elegida

comp = me.parent()
TAG = 'build10'

for name, src in (('Font', 'font'), ('Typeface', 'typeface')):
	comp.par[name].menuSource = "me.op('metrics').par.{}".format(src)

# metrics con la fuente actual, para que Style liste sus variantes desde ya
comp.op('util').module.rebuild(comp)

for name in ('Font', 'Typeface'):
	p = comp.par[name]
	print('{}: {} = {!r}, {} opciones'.format(TAG, name, p.eval(), len(p.menuNames)))
