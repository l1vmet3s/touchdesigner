"""Monta build1.py = build1_src.py + engine.py:  python3 assemble.py"""
import os
d = os.path.dirname(os.path.abspath(__file__))
r = lambda n: open(os.path.join(d, n), encoding='utf-8').read()
e = r('engine.py')
assert "'''" not in e
out = r('build1_src.py').replace('@@ENGINE@@', e.replace('\\', '\\\\'))
compile(out, 'build1', 'exec')
open(os.path.join(d, 'build1.py'), 'w', encoding='utf-8', newline='\n').write(out)
print('build1.py', len(out))
