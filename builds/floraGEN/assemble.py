# Monta build1.py y build3.py (build1_src.py + geo_script.py, marcador __GEO_SCRIPT__) y build2.py (build2_src.py + libclock,
# marcador __LIBCLOCK__). Ejecutar con el Python de TouchDesigner.
import os
here = os.path.dirname(os.path.abspath(__file__))
rd = lambda *p: open(os.path.join(here, *p), encoding='utf-8').read()
for name, marker, part in (('build1', '__GEO_SCRIPT__', rd('geo_script.py')),
						   ('build2', '__LIBCLOCK__', rd('..', '_shared', 'libclock_module.py')),
						   ('build3', '__GEO_SCRIPT__', rd('geo_script.py')),
						   ('build4', '__GEO_SCRIPT__', rd('geo_script.py')),
						   ('build5', '__GEO_SCRIPT__', rd('geo_script.py')),
						   ('build6', '__AUDIOMOD__', rd('..', '_shared', 'audiomod_module.py')),
						   ('build7', '__GEO_SCRIPT__', rd('geo_script.py')),
						   ('build8', '__GEO_SCRIPT__', rd('geo_script.py'))):
	assert "'''" not in part and '\\' not in part
	out = rd(name + '_src.py').replace(marker, part)
	open(os.path.join(here, name + '.py'), 'w', encoding='utf-8', newline='\n').write(out)
	print(name + '.py', len(out.splitlines()), 'lines')
