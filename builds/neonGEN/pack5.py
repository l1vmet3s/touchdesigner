# Monta build5.py (python3 pack5.py): build5_src.py + anim.py y el núcleo común audiomod.
import os
d = os.path.dirname(os.path.abspath(__file__))
rd = lambda n: open(os.path.join(d, n), encoding='utf-8').read()
src = rd('build5_src.py')
for key, f in (('__AUDIOMOD__', '../_shared/audiomod_module.py'), ('__ANIM__', 'anim.py')):
	t = rd(f)
	assert "'''" not in t, f
	src = src.replace(key, t.rstrip('\n') + '\n')
open(os.path.join(d, 'build5.py'), 'w', encoding='utf-8', newline='\n').write(src)
print('build5.py', len(src), 'bytes')
