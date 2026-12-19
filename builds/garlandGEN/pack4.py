# Monta build4.py (python3 pack3.py).
import os
d = os.path.dirname(os.path.abspath(__file__))
rd = lambda *n: open(os.path.join(d, *n), encoding='utf-8').read()
src = rd('build4_src.py')
for key, f in (('__ENGINE__', ('engine.py',)), ('__CTL__', ('ctl.py',))):
	t = rd(*f)
	assert "'''" not in t, f
	src = src.replace(key, t.rstrip('\n') + '\n')
open(os.path.join(d, 'build4.py'), 'w', encoding='utf-8', newline='\n').write(src)
print('build4.py', len(src), 'bytes')
