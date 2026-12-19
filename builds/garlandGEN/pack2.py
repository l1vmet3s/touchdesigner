# Monta build2.py (python3 pack2.py): build2_src.py + engine.py, ctl.py, preview_cb.py, data_cb.py y glsl/*.
import os
d = os.path.dirname(os.path.abspath(__file__))
rd = lambda n: open(os.path.join(d, n), encoding='utf-8').read()
src = rd('build2_src.py')
for key, f in (('__ENGINE__', 'engine.py'), ('__CTL__', 'ctl.py'), ('__PREVIEW__', 'preview_cb.py'), ('__DATA_CB__', 'data_cb.py'),
			   ('__CABLE_V__', 'glsl/cable_v.glsl'), ('__CABLE_P__', 'glsl/cable_p.glsl'),
			   ('__BULB_V__', 'glsl/bulb_v.glsl'), ('__BULB_P__', 'glsl/bulb_p.glsl')):
	t = rd(f)
	assert "'''" not in t, f
	src = src.replace(key, t.rstrip('\n') + '\n')
open(os.path.join(d, 'build2.py'), 'w', encoding='utf-8', newline='\n').write(src)
print('build2.py', len(src), 'bytes')
