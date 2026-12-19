# Monta build1.py a partir de build1_src.py + engine.py, ctl.py, preview_cb.py, watch.py y pexec.py (python3 pack1.py).
import os
d = os.path.dirname(os.path.abspath(__file__))
rd = lambda n: open(os.path.join(d, n), encoding='utf-8').read()
src = rd('build1_src.py')
for key, f in (('__ENGINE__', 'engine.py'), ('__CTL__', 'ctl.py'), ('__PREVIEW__', 'preview_cb.py'),
			   ('__WATCH__', 'watch.py'), ('__PEXEC__', 'pexec.py')):
	t = rd(f)
	assert "'''" not in t, f
	src = src.replace(key, t.rstrip('\n') + '\n')
open(os.path.join(d, 'build1.py'), 'w', encoding='utf-8', newline='\n').write(src)
print('build1.py', len(src), 'bytes')
