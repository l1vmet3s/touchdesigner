# logoGEN — build2: preparación para exportar (1.0.0)
# Ejecutar DENTRO de una COPIA del COMP (build1 → build2). Idempotente.
#
#   - default = valor actual (los de la instancia validada del autor); FIXED: File vacío (ruta de la máquina)
#   - estado limpio: sin logo cargado, tab_logo a cero, Status vacío, sin DATs acoplados de sobra
#   - About: Module y Docs (la firma la pone tools/sign_tox.py después de guardar)

comp = me.parent()
FIXED = {'File': ''}

for n, v in FIXED.items():
	comp.par[n].val = v

changed = []
for pg in comp.customPages:
	for p in pg.pars:
		if p.style in ('Pulse', 'Momentary', 'Header') or p.readOnly or p.mode != ParMode.CONSTANT:
			continue
		if p.default != p.val:
			p.default = p.val
			changed.append(p.name)
print('build2: defaults actualizados:', changed or 'ninguno')

comp.op('mv_load').par.file = ''
comp.op('util').module.write(comp, 0)

about = next(p for p in comp.customPages if p.name == 'About')
for n, label, val in (('Module', 'Module', 'logoGEN · Módulo 73 · GEN'),
		('Docs', 'Docs', 'docs/modulos/logoGEN_documentacion.md')):
	p = comp.par[n] if comp.pars(n) else about.appendStr(n, label=label)[0]
	p.readOnly = False
	p.default = p.val = val
	p.readOnly = True

for n in ('glsl_tint_info', 'glsl_tint_compute'):
	if comp.op(n) is not None:
		comp.op(n).destroy()

comp.showCustomOnly = True
comp.clearScriptErrors(recurse=True)
print('build2: hecho')
