# readGEN — build8: textos largos (tope 20 000 caracteres, Size mínimo 0.005) y espaciado exacto al hacer zoom
# Ejecutar DENTRO de readGEN (1.1.0, ya con build1–7) o de una copia. Idempotente.
#
# Hasta la 1.1 la X de cada letra se redondeaba al píxel en el util: nítido a tamaño real, pero con letra pequeña el zoom ampliaba
# el error (huecos desiguales dentro de las palabras). Ahora el util entrega la X exacta y la redondea el vertex shader solo a
# escala 1; entre ×1 y ×2 pasa a la exacta. Sin zoom la imagen es la de antes.

comp = me.parent()
VERSION = '1.2.0'
TAG = 'build8'
HARD_MAX = 20000
SIZE_MIN = 0.005

GX_OLD = "a['gx'] = np.round(out['X'][m]).astype(np.float32)           # horizontal y a escala 1: cada texel en su píxel"
GX_NEW = "a['gx'] = out['X'][m].astype(np.float32)                     # X exacta: la redondea el vertex a escala 1"
PEN_OLD = "vec2 pen = (a0.xy + off - uView.xy) * Z + uRes.xy * 0.5;"
PEN_NEW = ("float ax = mix(floor(a0.x + 0.5), a0.x, clamp(Z * a0.w - 1.0, 0.0, 1.0));   // a escala 1, en su píxel; al acercarse, exacta\n"
		   "\tvec2 pen = (vec2(ax, a0.y) + off - uView.xy) * Z + uRes.xy * 0.5;")


def patch(dat, old, new, what):
	"""Sustituye old por new en un DAT (a prueba de repetir). Avisa si no lo encuentra."""
	t = dat.text.replace('\r\n', '\n')
	if new in t:
		return
	if t.count(old) != 1:
		print('{}: AVISO, no encontré {} en {}'.format(TAG, what, dat.name))
		return
	dat.text = t.replace(old, new)


ut = comp.op('util')
patch(ut, 'HARD_MAX = 8000 ', 'HARD_MAX = %d ' % HARD_MAX, 'el tope')
patch(ut, GX_OLD, GX_NEW, 'la X de las letras')
patch(comp.op('glyph_vertex'), PEN_OLD, PEN_NEW, 'la pluma')

p = comp.par.Maxchars
p.label = 'Max Chars (hard limit %d)' % HARD_MAX
p.max = HARD_MAX
p.normMax = HARD_MAX

p = comp.par.Size
p.min = SIZE_MIN
p.normMin = SIZE_MIN

vp = comp.par.Version
vp.readOnly = False
vp.val = VERSION
vp.readOnly = True

ut.module.init(comp)
ut.module.compose(comp)
print('{}: OK {}'.format(TAG, VERSION))
