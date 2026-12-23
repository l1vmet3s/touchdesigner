# Monta build3.py (python3 pack3.py): build3_src.py + engine.py, ctl.py, watch.py, pexec.py, data_cb.py y glsl/*.
import os
d = os.path.dirname(os.path.abspath(__file__))
rd = lambda n: open(os.path.join(d, n), encoding='utf-8').read()
src = rd('build3_src.py')
for key, f in (('__ENGINE__', 'engine.py'), ('__CTL__', 'ctl.py'), ('__WATCH__', 'watch.py'), ('__PEXEC__', 'pexec.py'),
			   ('__DATA_CB__', 'data_cb.py'), ('__TUBE_V__', 'glsl/tube_v.glsl'), ('__TUBE_P__', 'glsl/tube_p.glsl'), ('__COMP_P__', 'glsl/comp_p.glsl'), ('__DATA_CB__', 'data_cb.py'), ('__HW_V__', 'glsl/hw_v.glsl'),
			   ('__HW_P__', 'glsl/hw_p.glsl')):
	t = rd(f)
	assert "'''" not in t, f
	src = src.replace(key, t.rstrip('\n') + '\n')
open(os.path.join(d, 'build3.py'), 'w', encoding='utf-8', newline='\n').write(src)
print('build3.py', len(src), 'bytes')
