# faceTrackGEN — build2: Preview y datos de estado (fase 1)
# Ejecutar DENTRO del COMP (Text DAT build2 → Run Script). Idempotente.
#
#   preview     (TOP)  vídeo de in1 con las cajas detectadas, color por id
#   null_data   (CHOP) Count, Fps, Latency
# Las salidas out* las crea build3.

comp = me.parent()

def setpar(o, name, val):
	p = getattr(o.par, name, None)
	if p is None:
		print('build2: AVISO, {} no tiene par {}'.format(o.path, name))
		return
	p.val = val

def setexpr(o, name, expr):
	p = getattr(o.par, name, None)
	if p is None:
		print('build2: AVISO, {} no tiene par {}'.format(o.path, name))
		return
	p.expr = expr
	p.mode = ParMode.EXPRESSION

def make(optype, name, x, y):
	o = comp.op(name)
	if o is not None and o.OPType != optype.__name__:
		o.destroy()
		o = None
	if o is None:
		o = comp.create(optype, name)
	o.nodeX, o.nodeY = x, y
	o.viewer = True
	return o

PREVIEW = '''// preview: in1 con el contorno de cada caja (color estable por id).
// Input 0 = in1, Input 1 = null_boxes (fila 0: xc yc w h, fila 1: id conf slot -)
uniform vec4 uParams;   // x = grosor en px
out vec4 fragColor;

vec3 idColor(float id)
{
	if (id < 0.0) return vec3(1.0);
	float h = fract(id * 0.61803398875);
	return clamp(abs(fract(h + vec3(0.0, 2.0, 1.0) / 3.0) * 6.0 - 3.0) - 1.0, 0.0, 1.0);
}

void main()
{
	vec2 res = uTD2DInfos[0].res.zw;
	vec2 p = vec2(vUV.s, 1.0 - vUV.t);          // arriba-izquierda, como el detector
	vec4 col = texture(sTD2DInputs[0], vUV.st);
	vec2 th = vec2(max(uParams.x, 1.0)) / res;
	int n = min(textureSize(sTD2DInputs[1], 0).x, 128);
	for (int i = 0; i < n; i++)
	{
		vec4 b = texelFetch(sTD2DInputs[1], ivec2(i, 0), 0);
		if (b.z <= 0.0 || b.w <= 0.0) continue;
		vec2 lo = b.xy - b.zw * 0.5;
		vec2 hi = b.xy + b.zw * 0.5;
		bool inX = p.x >= lo.x - th.x && p.x <= hi.x + th.x;
		bool inY = p.y >= lo.y - th.y && p.y <= hi.y + th.y;
		bool inner = p.x > lo.x && p.x < hi.x && p.y > lo.y && p.y < hi.y;
		if (inX && inY && !inner)
		{
			float id = texelFetch(sTD2DInputs[1], ivec2(i, 1), 0).x;
			col = vec4(idColor(id), 1.0);
		}
	}
	fragColor = TDOutputSwizzle(col);
}
'''

px = make(textDAT, 'preview_pixel', 875, 150)
px.par.language = 'glsl'
px.text = PREVIEW

pv = make(glslTOP, 'preview', 875, 0)
pv.inputConnectors[0].connect(comp.op('in1'))
pv.inputConnectors[1].connect(comp.op('null_boxes'))
setpar(pv, 'pixeldat', 'preview_pixel')
setpar(pv, 'vec0name', 'uParams')
setpar(pv, 'vec0valuex', 3)

pc = make(parameterCHOP, 'param_status', 875, -550)
setpar(pc, 'ops', '..')
setpar(pc, 'parameter', 'Count Fps Latency')
setpar(pc, 'custom', True)
setpar(pc, 'builtin', False)
nd = make(nullCHOP, 'null_data', 1050, -550)
nd.inputConnectors[0].connect(pc)

# Las salidas (out*) las crea build3: Preview = out7, Boxes = out8,
# tabla = out9, Data = out10.
print('build2: hecho')
