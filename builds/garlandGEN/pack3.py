# Monta build3.py (python3 pack3.py).
import os
d = os.path.dirname(os.path.abspath(__file__))
rd = lambda *n: open(os.path.join(d, *n), encoding='utf-8').read()
src = rd('build3_src.py')
for key, f in (('__ANIM__', ('anim.py',)), ('__LIBCLOCK__', ('..', '_shared', 'libclock_module.py')),
			   ('__BULB_V__', ('glsl', 'bulb_v.glsl')), ('__PEXEC__', ('pexec.py',))):
	t = rd(*f)
	assert "'''" not in t, f
	src = src.replace(key, t.rstrip('\n') + '\n')
open(os.path.join(d, 'build3.py'), 'w', encoding='utf-8', newline='\n').write(src)
print('build3.py', len(src), 'bytes')
