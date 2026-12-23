# Monta build8.py (python3 pack8.py).
import os
d = os.path.dirname(os.path.abspath(__file__))
rd = lambda *n: open(os.path.join(d, *n), encoding='utf-8').read()
src = rd('build8_src.py')
for key, f in (('__ENGINE__', ('engine.py',)), ('__CTL__', ('ctl.py',)), ('__ANIM__', ('anim.py',)), ('__DATA_CB__', ('data_cb.py',)),
			   ('__BULB_V__', ('glsl', 'bulb_v.glsl'))):
	t = rd(*f)
	assert "'''" not in t, f
	src = src.replace(key, t.rstrip('\n') + '\n')
open(os.path.join(d, 'build8.py'), 'w', encoding='utf-8', newline='\n').write(src)
compile(src, 'build8', 'exec')
print('build8.py', len(src), 'bytes')
