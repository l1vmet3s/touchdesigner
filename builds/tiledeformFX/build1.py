# tiledeformFX — build1: motor (fase 1)
# Ejecutar DENTRO del COMP (Text DAT build1 → Run Script). Idempotente; conserva el panel.
#
#   in1 → tile (GLSL: por píxel, celda → decisiones por hash → de dónde leer; 1 lectura) → null_fx
#   null_fx → cross1 (Dry/Wet) → switch1 (Bypass) → out1
#
# Por píxel, en la región (Full / Band):
#   1. Celda: rejilla Columns × Rows; Subdivide parte celdas en 2×2 (hasta 3 niveles).
#   2. Zona: bloques de Zone Size celdas base (filas de zonas desplazadas al azar). Con Clustering, la
#      celda usa las decisiones de su zona (misma operación, misma fuente) → repeticiones por zonas.
#   3. Operaciones (One per Cell: una según las Chances; Stack: cada una por su cuenta):
#      Repeat — la celda copia otra (Anywhere / Same Row / Same Column / Nearby / Shuffle)
#      Zoom   — amplía su trozo (Cell) o la zona entera como una sola imagen (Zone)
#      Deform — Stretch (arrastre hacia un ancla; 1 = una línea) / Echo (tiras que repiten una ventana)
#   4. Jitter desplaza el contenido de cada celda.
# Sin estado: todo sale de hashes (celda o zona, Seed).

comp = me.parent()

def setpar(o, name, val):
	p = getattr(o.par, name, None)
	if p is None:
		print('build1: AVISO, {} no tiene par {}'.format(o.path, name))
		return None
	try:
		p.val = val
	except Exception as e:
		print('build1: AVISO, {}.{} = {!r}: {}'.format(o.path, name, val, e))
	return p

def setexpr(o, name, expr):
	p = getattr(o.par, name, None)
	if p is None:
		print('build1: AVISO, {} no tiene par {}'.format(o.path, name))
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
	return o

def snapshot(pages):
	saved = {}
	for pg in comp.customPages:
		if pg.name in pages:
			for p in pg.pars:
				if p.readOnly or p.style in ('Pulse', 'Momentary'):
					continue
				saved[p.name] = (p.mode, p.expr, p.val)
	return saved

def restore(saved):
	for name, (mode, expr, val) in saved.items():
		p = getattr(comp.par, name, None)
		if p is None:
			continue
		try:
			if mode == ParMode.EXPRESSION:
				p.expr = expr
				p.mode = mode
			elif p.style == 'Menu' and str(val) not in p.menuNames:
				print('restore: %s=%r ya no es válido, queda %r' % (name, val, p.val))
			elif p.isMenu:
				p.val = str(val)
			else:
				p.val = val
		except Exception as e:
			print('restore: AVISO', name, e)

# ---------------------------------------------------------------------------
# 1. Parámetros
# ---------------------------------------------------------------------------
PAGES = ('Grid', 'Zones', 'Repeat', 'Zoom', 'Deform', 'FX')
saved = snapshot(PAGES)
for pg in list(comp.customPages):
	if pg.name in PAGES:
		pg.destroy()

def num(page, name, label, default, lo, hi, clamp=(True, False)):
	p = page.appendFloat(name, label=label)[0]
	p.default = p.val = default
	p.normMin, p.normMax = lo, hi
	p.clampMin, p.clampMax = clamp
	if clamp[0]:
		p.min = lo
	if clamp[1]:
		p.max = hi
	return p

def inum(page, name, label, default, lo, hi, clamp=(True, False)):
	p = page.appendInt(name, label=label)[0]
	p.default = p.val = default
	p.normMin, p.normMax = lo, hi
	p.clampMin, p.clampMax = clamp
	if clamp[0]:
		p.min = lo
	if clamp[1]:
		p.max = hi
	return p

def pmenu(page, name, label, names, labels, default):
	p = page.appendMenu(name, label=label)[0]
	p.menuNames, p.menuLabels = names, labels
	p.default = p.val = default
	return p

def toggle(page, name, label, default):
	p = page.appendToggle(name, label=label)[0]
	p.default = p.val = default
	return p

FREE = (False, False)
ONE = (True, True)
pg = comp.appendCustomPage('Grid')
pmenu(pg, 'Shape', 'Region', ['full', 'band'], ['Full Frame', 'Band'], 'band')
num(pg, 'Centerx', 'Center X', 0.5, 0.0, 1.0, FREE)
num(pg, 'Centery', 'Center Y', 0.5, 0.0, 1.0, FREE)
num(pg, 'Width', 'Width', 0.6, 0.0, 1.0)
num(pg, 'Height', 'Height', 0.8, 0.0, 1.0)
inum(pg, 'Columns', 'Columns', 6, 1, 32)
inum(pg, 'Rows', 'Rows', 6, 1, 32)
num(pg, 'Subdivide', 'Subdivide Chance', 0.3, 0.0, 1.0, ONE)
inum(pg, 'Sublevels', 'Subdivide Levels', 1, 0, 3, ONE)
num(pg, 'Jitter', 'Jitter (cells)', 0.0, 0.0, 0.5)              # desplaza el contenido de cada celda
pmenu(pg, 'Combine', 'Combine', ['one', 'stack'], ['One per Cell', 'Stack'], 'one')
inum(pg, 'Seed', 'Seed', 1, 0, 9999)
for n in ('Centerx', 'Centery', 'Width', 'Height'):
	comp.par[n].enableExpr = "me.par.Shape == 'band'"
comp.par.Sublevels.enableExpr = "me.par.Subdivide > 0"

pg = comp.appendCustomPage('Zones')
inum(pg, 'Zonesize', 'Zone Size (cells)', 2, 1, 8)
num(pg, 'Clustering', 'Clustering', 0.7, 0.0, 1.0, ONE)          # 0 = cada celda decide sola

pg = comp.appendCustomPage('Repeat')
toggle(pg, 'Repeat', 'Enable', True)
num(pg, 'Repeatchance', 'Chance', 0.4, 0.0, 1.0, ONE)
pmenu(pg, 'Repeatsource', 'Source', ['anywhere', 'row', 'column', 'nearby', 'shuffle'],
	  ['Anywhere', 'Same Row', 'Same Column', 'Nearby', 'Shuffle (no repeat)'], 'anywhere')
inum(pg, 'Repeatdistance', 'Distance (cells)', 2, 1, 8)
comp.par.Repeatdistance.enableExpr = "me.par.Repeatsource == 'nearby'"

pg = comp.appendCustomPage('Zoom')
toggle(pg, 'Zoom', 'Enable', True)
num(pg, 'Zoomchance', 'Chance', 0.25, 0.0, 1.0, ONE)
num(pg, 'Zoommin', 'Zoom Min', 1.5, 1.0, 6.0)
num(pg, 'Zoommax', 'Zoom Max', 3.0, 1.0, 6.0)
pmenu(pg, 'Zoomscope', 'Scope', ['cell', 'zone'], ['Cell', 'Zone (one image)'], 'cell')

pg = comp.appendCustomPage('Deform')
toggle(pg, 'Deform', 'Enable', True)
num(pg, 'Deformchance', 'Chance', 0.25, 0.0, 1.0, ONE)
pmenu(pg, 'Deformtype', 'Type', ['stretch', 'echo', 'mix'], ['Stretch / Drag', 'Echo', 'Mix'], 'mix')
pmenu(pg, 'Deformaxis', 'Axis', ['h', 'v', 'random'], ['Horizontal', 'Vertical', 'Random'], 'random')
num(pg, 'Deformamount', 'Amount', 1.0, 0.0, 1.0, ONE)            # 1 = arrastre de una línea / eco puro
num(pg, 'Deformvar', 'Amount Variation', 0.3, 0.0, 1.0, ONE)
inum(pg, 'Echosteps', 'Echo Steps', 4, 2, 12)
for n in ('Repeatchance', 'Repeatsource'):
	comp.par[n].enableExpr = "me.par.Repeat"
for n in ('Zoomchance', 'Zoommin', 'Zoommax', 'Zoomscope'):
	comp.par[n].enableExpr = "me.par.Zoom"
for n in ('Deformchance', 'Deformtype', 'Deformaxis', 'Deformamount', 'Deformvar', 'Echosteps'):
	comp.par[n].enableExpr = "me.par.Deform"

pg = comp.appendCustomPage('FX')
num(pg, 'Drywet', 'Dry/Wet', 1.0, 0.0, 1.0, ONE)
toggle(pg, 'Bypass', 'Bypass', False)
restore(saved)
print('build1: parámetros OK')

# ---------------------------------------------------------------------------
# 2. Shader
# ---------------------------------------------------------------------------
TILE = '''// tile: por píxel, celda (rejilla + subdivisión) → zona → operaciones por hash → de dónde leer.
// Entrada 0 = imagen (Extend Hold).
out vec4 fragColor;
uniform vec4 uRegion;   // x, y = centro, z, w = ancho, alto (fracción del cuadro)
uniform vec4 uGrid;     // x = columnas, y = filas, z = prob. de subdividir, w = niveles
uniform vec4 uZone;     // x = tamaño de zona (celdas base), y = clustering, z = jitter (celdas), w = semilla
uniform vec4 uRepeat;   // x = prob. (0 = apagado), y = fuente (0 anywhere, 1 row, 2 column, 3 nearby, 4 shuffle), z = distancia
uniform vec4 uZoom;     // x = prob., y = mín, z = máx, w = scope (0 cell, 1 zone)
uniform vec4 uDeform;   // x = prob., y = tipo (0 stretch, 1 echo, 2 mix), z = eje (0 h, 1 v, 2 random), w = amount
uniform vec4 uDeform2;  // x = pasos del eco, y = variación, z = combine (0 one, 1 stack), w = región (0 full, 1 band)

uint Hash(uint x)
{
	x ^= x >> 16; x *= 0x7feb352du;
	x ^= x >> 15; x *= 0x846ca68bu;
	x ^= x >> 16; return x;
}
// azar 0..1 por clave entera 2D y canal
float Hk(ivec2 k, uint s)
{
	uvec2 u = uvec2(k + 1048576);
	return float(Hash(u.x * 1973u + Hash(u.y * 9277u + s * 26699u)) & 0xFFFFFFu) / 16777216.0;
}

void main()
{
	vec2 res = uTD2DInfos[0].res.zw;
	vec2 p = gl_FragCoord.xy;
	bool full = uDeform2.w < 0.5;
	vec2 org = full ? vec2(0.0) : (uRegion.xy - uRegion.zw * 0.5) * res;
	vec2 rs = full ? res : max(uRegion.zw * res, vec2(1.0));
	vec2 uv = (p - org) / rs;                                   // 0..1 en la región
	if (any(lessThan(uv, vec2(0.0))) || any(greaterThanEqual(uv, vec2(1.0))))
	{
		fragColor = TDOutputSwizzle(texture(sTD2DInputs[0], p / res));
		return;
	}
	uint seed = uint(uZone.w) * 64u;

	// 1. Celda: rejilla base y subdivisión 2×2 por niveles
	ivec2 G0 = max(ivec2(uGrid.xy + 0.5), ivec2(1));
	ivec2 base = clamp(ivec2(floor(uv * vec2(G0))), ivec2(0), G0 - 1);
	ivec2 id = base;
	int lvl = 0;
	int L = int(uGrid.w + 0.5);
	for (int k = 1; k <= 3; k++)
	{
		if (k > L) break;
		if (Hk(ivec2(id.x, id.y + (k - 1) * 65536), seed + 1u) >= uGrid.z) break;
		lvl = k;
		id = clamp(ivec2(floor(uv * vec2(G0 << k))), ivec2(0), (G0 << k) - 1);
	}
	ivec2 G = G0 << lvl;
	vec2 f = uv * vec2(G) - vec2(id);                           // 0..1 dentro de la celda
	ivec2 cellKey = ivec2(id.x, id.y + lvl * 65536);

	// 2. Zona (filas de zonas desplazadas al azar) y Clustering
	int Z = max(int(uZone.x + 0.5), 1);
	int zrow = base.y / Z;
	int zshift = int(Hk(ivec2(zrow, 7), seed + 2u) * float(Z));
	ivec2 zone = ivec2((base.x + zshift) / Z, zrow);
	bool clustered = Hk(cellKey, seed + 3u) < uZone.y;
	ivec2 key = clustered ? ivec2(zone.x, zone.y + 4 * 65536) : cellKey;

	// 3. Qué operaciones
	float pr = uRepeat.x, pz = uZoom.x, pd = uDeform.x;
	bool doR, doZ, doD;
	if (uDeform2.z < 0.5)
	{
		float tot = pr + pz + pd;
		float r = Hk(key, seed + 4u) * max(tot, 1.0);
		doR = r < pr;
		doZ = !doR && r < pr + pz;
		doD = !doR && !doZ && r < tot;
	}
	else
	{
		doR = Hk(key, seed + 5u) < pr;
		doZ = Hk(key, seed + 6u) < pz;
		doD = Hk(key, seed + 7u) < pd;
	}

	// Repeat: celda fuente
	ivec2 src = id;
	if (doR)
	{
		int mode = int(uRepeat.y + 0.5);
		vec2 rr = vec2(Hk(key, seed + 8u), Hk(key, seed + 9u));
		ivec2 sub = id - (base << lvl);                         // sub-celda dentro de su celda base
		if (mode == 4 && !clustered)
		{
			// Shuffle sin repetir: permutación afín de las celdas de este nivel
			int N = G.x * G.y;
			int n = id.y * G.x + id.x;
			uint b = uint(Hk(ivec2(lvl, 3), seed + 10u) * float(N));
			int n2 = int((uint(n) * 7919u + b) % uint(N));
			src = ivec2(n2 % G.x, n2 / G.x);
		}
		else
		{
			// con zona: la celda base fuente (la misma para toda la zona) y la misma sub-celda
			ivec2 b0 = clustered ? base : id;
			ivec2 Gk = clustered ? G0 : G;
			ivec2 s0;
			if (mode == 0)      s0 = ivec2(rr * vec2(Gk));
			else if (mode == 1) s0 = ivec2(int(rr.x * float(Gk.x)), b0.y);
			else if (mode == 2) s0 = ivec2(b0.x, int(rr.y * float(Gk.y)));
			else if (mode == 3)
			{
				int D = max(int(uRepeat.z + 0.5), 1);
				s0 = b0 + ivec2(floor(rr * float(2 * D + 1))) - D;
			}
			else
				s0 = (b0 + ivec2(rr * vec2(Gk))) % Gk;          // Shuffle con zona: la zona trae un trozo contiguo de otro sitio
			s0 = clamp(s0, ivec2(0), Gk - 1);
			src = clustered ? (s0 << lvl) + sub : s0;
		}
		src = clamp(src, ivec2(0), G - 1);
	}

	// 4. Jitter y coordenadas dentro de la celda
	vec2 g = f + (vec2(Hk(key, seed + 11u), Hk(key, seed + 12u)) * 2.0 - 1.0) * uZone.z;

	// Deform
	if (doD)
	{
		int ty = int(uDeform.y + 0.5);
		if (ty == 2) ty = Hk(key, seed + 13u) < 0.5 ? 0 : 1;
		int ax = int(uDeform.z + 0.5);
		if (ax == 2) ax = Hk(key, seed + 14u) < 0.5 ? 0 : 1;
		float amt = uDeform.w * (1.0 - uDeform2.y * Hk(key, seed + 15u));
		float anc = Hk(key, seed + 16u);
		if (ty == 0)
			g[ax] = anc + (g[ax] - anc) * (1.0 - amt);          // arrastre hacia el ancla
		else
		{
			float N = max(uDeform2.x, 2.0);                      // eco: N tiras; amt 1 = todas la misma ventana
			float k = floor(g[ax] * N), t = fract(g[ax] * N);
			anc = mix(0.5 / N, 1.0 - 0.5 / N, anc);
			g[ax] = anc + (t - 0.5) / N + (k - (N - 1.0) * 0.5) * (1.0 - amt) / N;
		}
	}

	// Zoom
	float zf = mix(uZoom.y, uZoom.z, Hk(key, seed + 17u));
	bool zoneZoom = doZ && clustered && !doR && uZoom.w > 0.5;
	if (doZ && !zoneZoom)
	{
		vec2 focus = 0.5 + (vec2(Hk(key, seed + 18u), Hk(key, seed + 19u)) - 0.5) * 0.5;
		g = focus + (g - 0.5) / max(zf, 1.0);
	}
	vec2 su = (vec2(src) + g) / vec2(G);                       // de dónde leer, 0..1 en la región
	if (zoneZoom)
	{
		vec2 zc = (vec2(float(zone.x * Z - zshift), float(zone.y * Z)) + float(Z) * 0.5) / vec2(G0);
		su = zc + (su - zc) / max(zf, 1.0);
	}
	fragColor = TDOutputSwizzle(texture(sTD2DInputs[0], (org + su * rs) / res));
}
'''
i1 = make(inTOP, 'in1', -600, 0)
sd = make(textDAT, 'tile_shader', -425, 150)
sd.par.language = 'glsl'
sd.text = TILE
tt = make(glslTOP, 'tile', -425, 0)
tt.inputConnectors[0].connect(i1)
setpar(tt, 'pixeldat', 'tile_shader')
setpar(tt, 'computedat', '')
setpar(tt, 'outputresolution', 'useinput')
setpar(tt, 'format', 'useinput')
setpar(tt, 'inputextenduv', 'hold')

def uniforms(top, items):
	top.seq.vec.numBlocks = len(items)
	for i, (uname, exprs) in enumerate(items):
		setpar(top, 'vec%dname' % i, uname)
		for cn in 'xyzw':
			pv = getattr(top.par, 'vec%dvalue%s' % (i, cn))
			pv.mode = ParMode.CONSTANT
			pv.val = 0
		for cn, e in zip('xyzw', exprs):
			if e is not None:
				setexpr(top, 'vec%dvalue%s' % (i, cn), e)

P = 'parent().par.'
uniforms(tt, [
	('uRegion', (P + 'Centerx', P + 'Centery', P + 'Width', P + 'Height')),
	('uGrid', (P + 'Columns', P + 'Rows', P + 'Subdivide', P + 'Sublevels')),
	('uZone', (P + 'Zonesize', P + 'Clustering', P + 'Jitter', P + 'Seed')),
	('uRepeat', ('%sRepeatchance.eval() if %sRepeat.eval() else 0' % (P, P),
				 "['anywhere', 'row', 'column', 'nearby', 'shuffle'].index(%sRepeatsource.eval())" % P, P + 'Repeatdistance')),
	('uZoom', ('%sZoomchance.eval() if %sZoom.eval() else 0' % (P, P), P + 'Zoommin', P + 'Zoommax',
			   "['cell', 'zone'].index(%sZoomscope.eval())" % P)),
	('uDeform', ('%sDeformchance.eval() if %sDeform.eval() else 0' % (P, P),
				 "['stretch', 'echo', 'mix'].index(%sDeformtype.eval())" % P,
				 "['h', 'v', 'random'].index(%sDeformaxis.eval())" % P, P + 'Deformamount')),
	('uDeform2', (P + 'Echosteps', P + 'Deformvar', "['one', 'stack'].index(%sCombine.eval())" % P,
				  "['full', 'band'].index(%sShape.eval())" % P)),
])
for d in list(tt.docked):
	if d is not sd:
		d.destroy()
info = make(infoDAT, 'tile_info', -250, 150)
setpar(info, 'op', 'tile')

nf = make(nullTOP, 'null_fx', -250, 0)
nf.inputConnectors[0].connect(tt)
cr = make(crossTOP, 'cross1', -75, 0)
cr.inputConnectors[0].connect(i1)
cr.inputConnectors[1].connect(nf)
setexpr(cr, 'cross', P + 'Drywet')
sw = make(switchTOP, 'switch1', 100, 0)
sw.inputConnectors[0].connect(cr)
sw.inputConnectors[1].connect(i1)
setexpr(sw, 'index', 'int(%sBypass)' % P)
o = make(outTOP, 'out1', 275, 0)
o.inputConnectors[0].connect(sw)
o.par.label = 'tiledeform'
comp.par.opviewer = './out1'
print('build1: hecho')
