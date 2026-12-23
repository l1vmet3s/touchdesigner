# Monta build4.py (python3 pack4.py): build4_src.py + engine.py, ctl.py, watch.py, pexec.py, data_cb.py y glsl/*.
import os
d = os.path.dirname(os.path.abspath(__file__))
rd = lambda n: open(os.path.join(d, n), encoding='utf-8').read()
src = rd('build4_src.py')
for key, f in (('__ENGINE__', 'engine.py'), ('__CTL__', 'ctl.py'), ('__WATCH__', 'watch.py'), ('__PEXEC__', 'pexec.py'),
			   ('__DATA_CB__', 'data_cb.py'), ('__TUBE_V__', 'glsl/tube_v.glsl'), ('__TUBE_P__', 'glsl/tube_p.glsl'), ('__COMP_P__', 'glsl/comp_p.glsl'), ('__DATA_CB__', 'data_cb.py'), ('__HW_V__', 'glsl/hw_v.glsl'),
			   ('__HW_P__', 'glsl/hw_p.glsl'), ('__ANIM__', 'anim.py'), ('__LIBCLOCK__', '../_shared/libclock_module.py'),
			   ('__GLASS_P__', 'glsl/glass_p.glsl')):
	t = rd(f)
	assert "'''" not in t, f
	src = src.replace(key, t.rstrip('\n') + '\n')
open(os.path.join(d, 'build4.py'), 'w', encoding='utf-8', newline='\n').write(src)
print('build4.py', len(src), 'bytes')
