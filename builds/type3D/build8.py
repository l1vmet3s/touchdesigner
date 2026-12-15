# type3D — build8: sin tapas se ve también el interior de la pared (fase 5, ajuste). Se ejecuta DENTRO del COMP, después de build7. Idempotente.
# Prisma / cilindro / cono con Caps Off son una pared abierta: el MAT descartaba las caras traseras (cull backfaces) y el interior
# desaparecía. Ahora, solo en ese caso, se dibujan las dos caras y la trasera usa la cara Inside / Back (texto 7 y colores 7;
# con Same Text, el texto 1) leída en sentido contrario para que no salga en espejo; con Flow, sigue el anillo al revés.

comp = me.parent()

# util: ¿pared abierta?
UT = comp.op('util')
MARK = '# ---- build8: pared abierta ----'
t = UT.text
if MARK in t:
	t = t[:t.index(MARK)]
UT.text = t.rstrip() + '\n\n\n' + MARK + '''
def open_wall(comp):
	"""Prisma / cilindro / cono sin tapas: una pared con el interior a la vista."""
	return comp.par.Shape.eval() in ('prism', 'cylinder', 'cone') and not comp.par.Caps.eval()
'''

sm = comp.op('surf_mat')
p = sm.par.cullface
p.expr = "'neither' if op('util').module.open_wall(parent()) else 'backfaces'"
p.mode = ParMode.EXPRESSION

px = comp.op('surf_mat_pixel')
s = px.text
def sub(old, new):
	global s
	if old not in s:
		print('build8: AVISO, no encuentro en el pixel: ' + old[:70])
	s = s.replace(old, new, 1)
if 'bkface' not in s:
	sub('uniform vec4 uLight;', 'uniform vec4 uLight;\nuniform vec4 uShape;    // x = forma, w = tapas')
	sub('	vec2 L = vLen;\n', '''	vec2 L = vLen;
	bool bkface = !gl_FrontFacing && uShape.w < 0.5 && uShape.x > 0.5 && uShape.x < 3.5;    // pared abierta vista por dentro
	if (bkface)
	{
		uv.x = 1.0 - uv.x;                                                                    // leída desde dentro: sin espejo
		cslot = 6;
		if (uText2.z < 0.5) slot = 6;
	}
''')
	sub('	float xt = x + (fl ? vOff.x : 0.0);', '	float offx = bkface ? (vOff.y - vOff.x - L.x) : vOff.x;                              // por dentro el anillo va al revés\n	float xt = x + (fl ? offx : 0.0);')
	px.text = s
print('build8: hecho')
