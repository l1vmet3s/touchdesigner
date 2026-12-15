# type3D — build7: texto de las tapas en proyección plana (fase 5, ajuste). Se ejecuta DENTRO del COMP, después de build6. Idempotente.
# Las tapas de prisma / cilindro / cono / tubo se dibujan con una malla que se deforma de cuadrado a disco; el texto seguía esa
# deformación (letras curvadas y apretadas hacia el borde). Ahora la UV de la tapa es la posición real (como proyectar el texto
# desde arriba): filas rectas recortadas por la forma de la tapa.

comp = me.parent()

def patch(dat, old, new, mark):
	s = dat.text
	if mark in s:
		return
	if old not in s:
		print('build7: AVISO, no encuentro en {}: {}'.format(dat.name, old[:70]))
		return
	dat.text = s.replace(old, new, 1)

CAP = '''	vec2 uvt = uv;
	{	// tapas de prisma / cilindro / cono / tubo: UV plana (posición real), no la de la malla deformada
		int cshp = int(uShape.x + 0.5);
		int cnS = int(uShape.y + 0.5);
		int cnW = cnS + (uShape.z > 0.5 ? cnS : 0);
		if (cshp >= 1 && cshp <= 4 && pat >= cnW)
		{
			float cr = (cshp == 4) ? gDim.w : ((pat == cnW && cshp == 3) ? uDim2.x : gDim.w);   // radio de la tapa (cono: el de arriba)
			L = vec2(max(2.0 * cr, 1e-3));
			float sg = (pat == cnW) ? -1.0 : 1.0;                                                // arriba: v hacia -z; abajo: hacia +z
			uvt = vec2(0.5 + p0.x / L.x, 0.5 + sg * p0.z / L.y);
		}
	}
'''
vx = comp.op('surf_mat_vertex')
patch(vx, '	vec2 L2; int s2;', CAP + '	vec2 L2; int s2;', 'vec2 uvt')
patch(vx, '	vUV = uv;', '	vUV = uvt;', 'vUV = uvt;')
print('build7: hecho')
