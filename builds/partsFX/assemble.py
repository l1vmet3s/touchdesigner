"""Monta build2.py = build2_src.py + engine.py + rules.glsl + helpers de build1:  python3 assemble.py
build1.py (fase 1) ya está montado y no se rehace: build2 trae el engine nuevo."""
import os
d = os.path.dirname(os.path.abspath(__file__))
r = lambda n: open(os.path.join(d, n), encoding='utf-8').read()
e, g, s = r('engine.py'), r('rules.glsl'), r('build1_src.py')
assert "'''" not in e + g
h = s[s.index('def setpar('):s.index('# 1. Parámetros')]
out = r('build2_src.py').replace('# @@HELPERS@@', h).replace('@@ENGINE@@', e.replace('\\', '\\\\')).replace('@@GLSL@@', g.replace('\\', '\\\\'))
compile(out, 'build2', 'exec')
open(os.path.join(d, 'build2.py'), 'w', encoding='utf-8', newline='\n').write(out)
print('build2.py', len(out))
