"""Inserta un módulo Python legible dentro de un build, en su bloque VAR = '''…'''.

Uso: python -I tools/splice_module.py <build.py> <VAR> <modulo.py>
Ej.: python -I tools/splice_module.py builds/liquidtypeGEN/build1.py LAYOUT builds/liquidgridGEN/layout_module.py

El build lleva el código dentro (el .tox no depende de archivos externos); el .py del repo
es la fuente que se edita. El módulo no puede contener triple comilla simple ni barras
invertidas (dentro de ''' se interpretarían).
"""
import sys
from pathlib import Path

build, var, module = Path(sys.argv[1]), sys.argv[2], Path(sys.argv[3])
s = build.read_text(encoding='utf-8')
mod = module.read_text(encoding='utf-8')
assert "'''" not in mod, 'el módulo contiene triple comilla simple'
assert '\\' not in mod, 'el módulo contiene barras invertidas'
head = var + " = '''"
start = s.index(head) + len(head)
end = s.index("'''", start)
build.write_text(s[:start] + mod + s[end:], encoding='utf-8')
print('ok', build.name, var, len(mod))
