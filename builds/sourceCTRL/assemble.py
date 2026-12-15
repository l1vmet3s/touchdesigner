# assemble.py: monta buildN.py = buildN_src.py con los modulos incrustados ('@@ruta@@' -> repr del texto del archivo, ruta relativa a esta carpeta).
# Uso: python assemble.py   (desde cualquier carpeta; sin dependencias)
import glob, os, re

here = os.path.dirname(os.path.abspath(__file__))


def sub(m):
	with open(os.path.normpath(os.path.join(here, m.group(1))), encoding='utf-8') as f:
		return repr(f.read())


for path in sorted(glob.glob(os.path.join(here, 'build*_src.py'))):
	src = open(path, encoding='utf-8').read()
	out = re.sub(r"'@@([\w./-]+)@@'", sub, src)
	dst = path.replace('_src.py', '.py')
	with open(dst, 'w', encoding='utf-8', newline='\n') as f:
		f.write(out)
	print('%s montado (%d bytes)' % (os.path.basename(dst), len(out.encode('utf-8'))))
