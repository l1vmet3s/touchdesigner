# Monta build1.py y build2.py desde sus *_src.py + geometría y Shape() de shapeGEN + libclock y audiomod.
# Uso: python assemble.py   (los builds resultantes son autocontenidos)
import os

here = os.path.dirname(os.path.abspath(__file__))
read = lambda *p: open(os.path.join(here, *p), encoding='utf-8').read()

def save(name, txt):
	compile(txt, name, 'exec')
	open(os.path.join(here, name), 'w', encoding='utf-8', newline='\n').write(txt)
	print(name, len(txt))

gen = read('..', 'shapeGEN', 'build1.py')

def cut(text, start, end):
	a = text.index(start)
	return text[a:text.index(end, a)].rstrip() + '\n'

def swap(text, old, new):
	assert old in text, old
	return text.replace(old, new)

geo = gen[gen.index("\nGEO = '''"):]
geom = cut(geo, 'def arr(pts):', 'def from_top(p):')
morph = cut(geo, 'def from_top(p):', 'def write(tex')
shape = cut(gen, 'const int CH = 16;', 'float Cov(float dpx, float soft)')
# las cajas de los tramos van en las filas 8..15 (shapeGEN: 5..8) y la textura es la 2.ª entrada
shape = swap(shape, 'G(j, 5 + row + k)', 'G(j, 8 + row + k)')
shape = swap(shape, 'texelFetch(sTD2DInputs[0]', 'texelFetch(sTD2DInputs[1]')

b1 = read('build1_src.py').replace('__GEOM__', geom).replace('__SHAPE__', shape)
save('build1.py', b1)

# fase 2: el mismo shader con la textura de 33 filas y mezcla A → B por distancia
sh = cut(b1, "SHADER = '''", "def code(name")[len("SHADER = '''"):]
sh = sh[:sh.rindex("'''")]
sh = swap(sh, 'G(j, 8 + row + k)', 'G(j, 16 + row + k)')
sh = swap(sh, 'vec4 info = G(i, 16);', 'vec4 info = G(i, 32);')
sh = swap(sh, 'Shape(2 * i, p, cap, sdF, sdS, s, len);', '''Shape(4 * i, p, cap, sdF, sdS, s, len);
				if (info.z > 0.0) {
					float sdF2, sdS2, s2, len2;
					Shape(4 * i + 2, p, cap, sdF2, sdS2, s2, len2);
					sdF = mix(sdF, sdF2, info.z);
				}''')
# mezclando abierta y cerrada hace falta la distancia exacta en todo el interior
sh = swap(sh, 'float cap = margin / unit;', 'float cap = info.z > 0.0 ? 1e5 : margin / unit;')

lib = read('..', '_shared', 'libclock_module.py')
amod = read('..', '_shared', 'audiomod_module.py')
for src in (lib, amod, sh):
	assert "'''" not in src
b2 = read('build2_src.py').replace('__GEOM__', geom + '\n' + morph)
# el shader va sin barras invertidas y los módulos comunes también (van dentro de ''')
b2 = b2.replace('__SHADER__', sh).replace('__LIBCLOCK__', lib).replace('__AUDIOMOD__', amod)
save('build2.py', b2)
