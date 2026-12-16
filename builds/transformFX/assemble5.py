# monta build5.py = build5_src.py con transform.glsl dentro
import io, os
here = os.path.dirname(os.path.abspath(__file__))
read = lambda n: io.open(os.path.join(here, n), encoding='utf-8').read()
src, glsl = read('build5_src.py'), read('transform.glsl')
assert "'''" not in glsl and '\\' not in glsl
io.open(os.path.join(here, 'build5.py'), 'w', encoding='utf-8', newline='\n').write(src.replace('@@SHADER@@', glsl))
print('build5.py montado')
