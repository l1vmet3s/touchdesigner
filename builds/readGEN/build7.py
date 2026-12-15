# readGEN — build7: Coverage (quitar palabras al azar y dejar solo los destacados)
# Ejecutar DENTRO de readGEN (1.0.0, ya con build1–6) o de una copia. Idempotente. Sustituye los dos vertex shaders (glifos y adornos),
# parchea el util (adornos con su palabra, Coverage a beat / golpe) y el Parameter Execute, y crea la página Coverage.
#
# Cada palabra tiene un rango por Order (Random / Sentence por hash con Seed, Forward / Reverse por posición) y se ve si su rango
# queda por debajo de Coverage (clamp suave de ancho Softness). Los destacados se saltan el filtro con Keep Highlighted; sin él, su
# adorno (pastilla, subrayado, óvalo) se va con su palabra. Los huecos se quedan en su sitio: no hay maqueta, solo uniforms.
# Quieto, 0 cooks (el render sigue congelado).

comp = me.parent()
VERSION = '1.1.0'
TAG = 'build7'

GV = r'''// glyph_mat: un rectángulo 1 × 1 por glifo = su celda del atlas bitmap, colocada en px, con la vista (centro + zoom)
// y la animación In / Out por unidad (letra, palabra, línea o frase).
// Custom attrib 0 = (x, y de la pluma en px del lienzo, giro, escala), 1 = (celda x0, y0 en el atlas, pluma dentro de la celda,
// atlas: 0 = texto, 1 = destacado), 2 = color RGBA (recto), 3 = (palabra, línea, frase, índice de letra).
uniform vec4 uRes;       // xy = lienzo (px)
uniform vec4 uAtlas0;    // x = celda (px), y = línea base en la celda, zw = tamaño del atlas bitmap del texto
uniform vec4 uFont;      // x = tamaño de letra del atlas del texto, y = letra del SDF (px del atlas SDF), z = celda SDF, w = alcance SDF
uniform vec4 uSdf;       // xy = tamaño del atlas SDF del texto, z = pluma en la celda SDF (x), w = línea base en la celda SDF
uniform vec4 uView;      // xy = centro de la vista (px del lienzo), z = zoom, w = hay SDF del texto (0 / 1)
uniform vec4 uAnim;      // x = modo (0 entero, 1 entra, 2 sale, 3 oculto), y = fase (s), z = duración de cada pieza (s), w = reparto (s)
uniform vec4 uAnim2;     // x = efecto de entrada, y = efecto de salida, z = distancia (px), w = nº de unidades
uniform vec4 uAnim3;     // x = unidad (0 letra, 1 palabra, 2 línea, 3 frase), y = orden, z = semilla
uniform vec4 uAtlas1;    // como uAtlas0, para el atlas del destacado
uniform vec4 uFont1;     // x = tamaño de letra del atlas del destacado
uniform vec4 uSdf1;      // xy = tamaño del atlas SDF del destacado, z = hay SDF del destacado (0 / 1)
uniform vec4 uCov;       // x = Coverage On, y = Coverage, z = Softness, w = Keep Highlighted
uniform vec4 uCov2;      // x = orden (0 Random, 1 Sentence, 2 Forward, 3 Reverse), y = semilla, z = nº de palabras, w = nº de frases

out Vertex {
	vec2 uv;
	vec2 sp;
	flat vec2 so;
	float sk;
	vec4 col;
	flat float vv;
	flat float mx;
} oVert;

float hash1(float n)
{
	return fract(sin(n * 12.9898 + uAnim3.z * 78.233) * 43758.5453);
}

float covHash(float n)
{
	return fract(sin(n * 12.9898 + uCov2.y * 78.233 + 4.1) * 43758.5453);
}

// palabra visible (1) o quitada (0) según su rango: quedan las primeras del orden elegido (clamp suave, como el Coverage del resto)
float covVis(float w, float sn)
{
	float rank = uCov2.x < 0.5 ? covHash(w) : (uCov2.x < 1.5 ? covHash(sn + 977.0) : (uCov2.x < 2.5 ? w / max(uCov2.z - 1.0, 1.0) : 1.0 - w / max(uCov2.z - 1.0, 1.0)));
	float sf = max(uCov.z, 0.0001);
	return clamp((uCov.y * (1.0 + sf) - rank) / sf, 0.0, 1.0);
}

void main()
{
	vec3 p = TDPos();
	vec2 q = p.xy + 0.5;
	vec4 a0 = TDInstanceCustomAttrib0();
	vec4 a1 = TDInstanceCustomAttrib1();
	vec4 a2 = TDInstanceCustomAttrib2();
	vec4 a3 = TDInstanceCustomAttrib3();
	float Z = uView.z;
	float v1 = a1.w > 0.5 ? 1.0 : 0.0;
	float cell = v1 > 0.5 ? uAtlas1.x : uAtlas0.x;
	float bl = v1 > 0.5 ? uAtlas1.y : uAtlas0.y;
	vec2 asz = v1 > 0.5 ? uAtlas1.zw : uAtlas0.zw;
	float fb = v1 > 0.5 ? uFont1.x : uFont.x;
	float sdfok = v1 > 0.5 ? uSdf1.z : uView.w;

	// progreso de este glifo: su unidad, su posición en el orden y la fase global
	float vis = 1.0;
	float fx = 0.0;
	if (uAnim.x > 0.5) {
		if (uAnim.x > 2.5) {
			vis = 0.0;
		} else {
			float u = uAnim3.x < 0.5 ? a3.w : (uAnim3.x < 1.5 ? a3.x : (uAnim3.x < 2.5 ? a3.y : a3.z));
			float pos = u / max(uAnim2.w - 1.0, 1.0);
			if (uAnim3.y > 2.5) pos = hash1(u);
			else if (uAnim3.y > 1.5) pos = abs(pos * 2.0 - 1.0);
			else if (uAnim3.y > 0.5) pos = 1.0 - pos;
			float pr = clamp((uAnim.y - pos * uAnim.w) / max(uAnim.z, 0.0001), 0.0, 1.0);
			if (uAnim.x < 1.5) {
				vis = 1.0 - pow(1.0 - pr, 3.0);
				fx = uAnim2.x;
			} else {
				vis = 1.0 - pr * pr;
				fx = uAnim2.y;
			}
		}
	}
	float am = 1.0 - vis;                                         // cuánto falta para estar entero
	vec2 off = vec2(0.0);
	float sc = 1.0;
	float alpha = 1.0;
	if (uAnim.x > 0.5) {
		if (fx < 0.5) alpha = vis;                                // Fade
		else if (fx < 1.5) { off.y = -am * uAnim2.z; alpha = vis; }   // Rise
		else if (fx < 2.5) { off.y = am * uAnim2.z; alpha = vis; }    // Drop
		else if (fx < 3.5) { off.x = -am * uAnim2.z; alpha = vis; }   // Slide Left
		else if (fx < 4.5) { off.x = am * uAnim2.z; alpha = vis; }    // Slide Right
		else if (fx < 5.5) { sc = vis; alpha = step(0.002, vis); }    // Scale
		else alpha = step(0.002, vis);                                // Cut
	}
	if (uCov.x > 0.5 && !(v1 > 0.5 && uCov.w > 0.5)) alpha *= covVis(a3.x, a3.z);   // Coverage: palabras quitadas (los destacados, si Keep)

	vec2 locA = q * cell - vec2(a1.z, bl);                       // px del atlas respecto a la pluma
	vec2 cc = vec2(0.5 * cell - a1.z, 0.5 * cell - bl);          // centro de la celda
	vec2 loc = (cc + (locA - cc) * sc) * a0.w * Z;
	float c = cos(a0.z);
	float s = sin(a0.z);
	vec2 pen = (a0.xy + off - uView.xy) * Z + uRes.xy * 0.5;
	vec2 pos2 = pen + vec2(c * loc.x - s * loc.y, s * loc.x + c * loc.y);
	oVert.uv = (a1.xy + q * cell) / asz;
	vec2 e = locA / fb;                                          // em respecto a la pluma
	vec2 o = floor(a1.xy / cell + 0.5) * uFont.z;                // celda del mismo carácter en el atlas SDF
	oVert.so = o;
	oVert.sp = o + vec2(uSdf.z, uSdf.w) + e * uFont.y;
	oVert.sk = fb * a0.w * Z * max(sc, 0.0001) / uFont.y;        // px de pantalla por px del atlas SDF
	oVert.mx = smoothstep(1.5, 2.5, Z * a0.w) * sdfok;           // 0 = bitmap, 1 = SDF
	oVert.vv = v1;
	oVert.col = vec4(a2.rgb, a2.a * alpha);
	gl_Position = vec4(pos2 / uRes.xy * 2.0 - 1.0, 0.0, 1.0);
}
'''
DV = r'''// deco_mat: adornos de los destacados (Pill, Underline, Oval), un rectángulo por adorno con su forma por distancia en el pixel shader.
// Custom attrib 0 = (x, y del centro en px del lienzo, semiancho, semialto), 1 = (forma 0 rect. redondeado / 1 elipse en trazo,
// grosor del trazo en px, redondeo 0..1, palabra de su destacado), 2 = color RGBA. La forma va en dt (impar = elipse) + 2 × la frase.
uniform vec4 uRes;       // xy = lienzo (px)
uniform vec4 uView;      // xy = centro de la vista (px del lienzo), z = zoom
uniform vec4 uCov;       // x = Coverage On, y = Coverage, z = Softness, w = Keep Highlighted
uniform vec4 uCov2;      // x = orden (0 Random, 1 Sentence, 2 Forward, 3 Reverse), y = semilla, z = nº de palabras, w = nº de frases

out Vertex {
	vec2 lp;
	flat vec2 hs;
	flat vec4 par;
	flat vec4 col;
} oVert;

float covHash(float n)
{
	return fract(sin(n * 12.9898 + uCov2.y * 78.233 + 4.1) * 43758.5453);
}

// palabra visible (1) o quitada (0) según su rango: quedan las primeras del orden elegido (clamp suave, como el Coverage del resto)
float covVis(float w, float sn)
{
	float rank = uCov2.x < 0.5 ? covHash(w) : (uCov2.x < 1.5 ? covHash(sn + 977.0) : (uCov2.x < 2.5 ? w / max(uCov2.z - 1.0, 1.0) : 1.0 - w / max(uCov2.z - 1.0, 1.0)));
	float sf = max(uCov.z, 0.0001);
	return clamp((uCov.y * (1.0 + sf) - rank) / sf, 0.0, 1.0);
}

void main()
{
	vec3 p = TDPos();
	vec4 a0 = TDInstanceCustomAttrib0();
	vec4 a1 = TDInstanceCustomAttrib1();
	vec4 a2 = TDInstanceCustomAttrib2();
	float Z = uView.z;
	vec2 hs = a0.zw * Z;
	float th = a1.y * Z;
	vec2 ext = hs + vec2(th * 0.5 + 2.0);                        // la forma + el trazo + el borde suave
	vec2 lp = p.xy * 2.0 * ext;
	vec2 c = (a0.xy - uView.xy) * Z + uRes.xy * 0.5;
	oVert.lp = lp;
	oVert.hs = hs;
	float sh = mod(a1.x, 2.0);
	float vis = (uCov.x > 0.5 && uCov.w < 0.5) ? covVis(a1.w, floor(a1.x * 0.5)) : 1.0;   // sin Keep, el adorno se va con su palabra
	oVert.par = vec4(sh, th, a1.z, 0.0);
	oVert.col = vec4(a2.rgb, a2.a * vis);
	gl_Position = vec4((c + lp) / uRes.xy * 2.0 - 1.0, 0.0, 1.0);
}
'''


def patch_util(t):
	"""Texto del util con los cambios de build7 (a prueba de repetir: si ya están, no toca nada). Devuelve (texto, avisos)."""
	warn = []
	t = t.replace("\r\n", "\n")

	def rep(t, a, b, key):
		if key in t:
			return t
		if t.count(a) != 1:
			warn.append(a[:48])
			return t
		return t.replace(a, b)

	# la frase de cada palabra, para los adornos
	t = rep(t, "'cap': cap, 'capr': cap / f}", "'cap': cap, 'capr': cap / f, 'wsent': sn_w}", "'wsent': sn_w")
	# adornos: palabra y frase de su destacado
	a = t.find('def build_deco(comp, info):')
	b = t.find('def fill_deco(scriptOp):')
	if a < 0 or b < 0:
		warn.append('build_deco')
	elif "'dw'" not in t[a:b + 400]:
		new = '''def build_deco(comp, info):
	"""Adornos de los destacados (Pill, Underline, Oval): una instancia por trozo y adorno, en px del lienzo.
	dt = forma (0 rectángulo redondeado, 1 elipse) + 2 × la frase de su palabra; dw = su palabra (Coverage sin Keep)."""
	rows = []
	if info.get('hits'):
		cr = info.get('capr', 0.72)
		pill, ul, ov = pv(comp, 'Hlpill', False), pv(comp, 'Hlunder', False), pv(comp, 'Hloval', False)
		f = info['f']
		ws = info.get('wsent')
		pc = (pv(comp, 'Pillcolorr', 1), pv(comp, 'Pillcolorg', 1), pv(comp, 'Pillcolorb', 1), pv(comp, 'Pillcolora', 1))
		oc = (pv(comp, 'Orncolorr', 1), pv(comp, 'Orncolorg', 1), pv(comp, 'Orncolorb', 1), pv(comp, 'Orncolora', 1))
		for h in info['hits']:
			w0 = int(h['w0'])
			sn = 2 * int(ws[w0]) if ws is not None and w0 < len(ws) else 0
			for sg in h['segs']:
				em = f * sg['sv']
				cx, hx = (sg['x0'] + sg['x1']) / 2.0, (sg['x1'] - sg['x0']) / 2.0
				cy = sg['base'] + cr * em / 2.0
				if pill:
					rows.append((cx, cy, hx + float(pv(comp, 'Pillpadx', 0.3)) * em, cr * em / 2.0 + float(pv(comp, 'Pillpady', 0.2)) * em,
								 0 + sn, 0, float(pv(comp, 'Pillround', 1.0)), w0) + pc)
				if ul:
					th = max(1.0, float(pv(comp, 'Ulthick', 0.07)) * em)
					rows.append((cx, sg['base'] - float(pv(comp, 'Uloffset', 0.14)) * em - th / 2.0, hx, th / 2.0, 0 + sn, 0, 1.0, w0) + oc)
				if ov:
					pd = float(pv(comp, 'Ovalpad', 0.25)) * em
					rows.append((cx, cy, hx * 1.1 + pd * 1.3, cr * em / 2.0 * 1.15 + pd * 0.9, 1 + sn, max(1.0, float(pv(comp, 'Ovalthick', 0.06)) * em), 1.0, w0) + oc)
	if not rows:
		rows = [(0, 0, 1, 1, 0, 0, 0, 0, 0, 0, 0, 0)]
	return np.array(rows, dtype=np.float32)


DECOCH = ('dx', 'dy', 'dhx', 'dhy', 'dt', 'dth', 'drd', 'dw', 'dr', 'dg', 'db', 'da')


'''
		t = t[:a] + new + t[b:]
	# Coverage a beat y con el golpe
	t = rep(t, "\tan = comp.op('anim')\n\tif an is not None and pv(comp, 'Audiotrig', False):",
			"\tif pv(comp, 'Covaudio', False) and pv(comp, 'Covon', False):\n\t\tcov_reroll(comp)\n"
			"\tan = comp.op('anim')\n\tif an is not None and pv(comp, 'Audiotrig', False):", 'cov_reroll(comp)\n\tan = comp')
	t = rep(t, "\tif comp.fetch('rg_key', None, search=False) != watch_key(comp) or comp.path not in DATA:\n\t\tcompose(comp)\n",
			"\tif comp.fetch('rg_key', None, search=False) != watch_key(comp) or comp.path not in DATA:\n\t\tcompose(comp)\n\tcov_tick(comp)\n",
			'cov_tick(comp)\n')
	if 'def cov_reroll' not in t:
		t = t.replace('def on_hit_extra(comp):', '''def cov_reroll(comp):
	"""Otras palabras quitadas: Seed + 1 (solo cambia un uniform: sin maqueta)."""
	p = getattr(comp.par, 'Covseed', None)
	if p is not None:
		p.val = int(p.eval()) + 1
	wake(comp)


def cov_tick(comp):
	"""Cada frame: Coverage a beat (Every N beats del reloj común). Sin Coverage On + Beat, no lee el reloj."""
	if not (pv(comp, 'Covon', False) and pv(comp, 'Covbeat', False)):
		return
	lc = comp.op('libclock')
	if lc is None:
		return
	k = int(math.floor(lc.module.beats() / float(pv(comp, 'Covevery', '4'))))
	last = comp.fetch('rg_ck', None, search=False)
	comp.store('rg_ck', k)
	if last is not None and k != last:
		cov_reroll(comp)


def on_hit_extra(comp):''', 1)
	return t, warn


def patch_pe(t):
	t = t.replace("\r\n", "\n")
	if 'COV = (' in t:
		return t
	t = t.replace("VIEW = ('Viewzoom', 'Viewx', 'Viewy')\n",
				  "VIEW = ('Viewzoom', 'Viewx', 'Viewy')\nCOV = ('Covon', 'Coverage', 'Covkeep', 'Covorder', 'Covseed', 'Covsoft', 'Covreroll', 'Covbeat', 'Covevery', 'Covaudio')\n", 1)
	t = t.replace("\tif par.name in VIEW:",
				  "\tif par.name in COV:                        # solo uniforms: los huecos se quedan donde están\n"
				  "\t\tif par.name == 'Covreroll':\n\t\t\top('util').module.cov_reroll(parent())\n\t\telse:\n\t\t\top('util').module.wake(parent())\n"
				  "\t\treturn\n\tif par.name in VIEW:", 1)
	return t


def run_build():
	def setpar(o, name, val):
		p = getattr(o.par, name, None)
		if p is None:
			print('{}: AVISO, {} no tiene {}'.format(TAG, o.name, name))
			return
		p.val = val

	def setexpr(o, name, expr):
		p = getattr(o.par, name, None)
		if p is None:
			print('{}: AVISO, {} no tiene {}'.format(TAG, o.name, name))
			return
		p.expr = expr

	# ---- 1. parámetros: página Coverage
	pg = next((x for x in comp.customPages if x.name == 'Coverage'), None) or comp.appendCustomPage('Coverage')

	def have(n):
		return getattr(comp.par, n, None) is not None

	def pset(p, default, lo=None, hi=None, clamp=(False, False), nlo=None, nhi=None):
		if lo is not None:
			p.min, p.clampMin = lo, clamp[0]
		if hi is not None:
			p.max, p.clampMax = hi, clamp[1]
		p.normMin = lo if nlo is None else nlo
		p.normMax = hi if nhi is None else nhi
		p.default = default
		p.val = default

	if not have('Covon'):
		p = pg.appendToggle('Covon', label='Coverage On')[0]
		p.default = False
		p.val = False
	if not have('Coverage'):
		p = pg.appendFloat('Coverage', label='Coverage')[0]
		pset(p, 0.5, 0.0, 1.0, (True, True))
	if not have('Covkeep'):
		p = pg.appendToggle('Covkeep', label='Keep Highlighted')[0]
		p.default = True
		p.val = True
	if not have('Covorder'):
		p = pg.appendMenu('Covorder', label='Order')[0]
		p.menuNames = ['random', 'sentence', 'forward', 'reverse']
		p.menuLabels = ['Random', 'Sentence by Sentence', 'Reading Order', 'Reverse Order']
		p.default = 'random'
		p.val = 'random'
	if not have('Covseed'):
		p = pg.appendInt('Covseed', label='Seed')[0]
		pset(p, 1, 0, 9999, (True, False), 0, 100)
	if not have('Covsoft'):
		p = pg.appendFloat('Covsoft', label='Softness')[0]
		pset(p, 0.1, 0.0, 1.0, (True, True))
	if not have('Covreroll'):
		pg.appendPulse('Covreroll', label='Reroll')
	if not have('Covbeat'):
		p = pg.appendToggle('Covbeat', label='Reroll on Beat')[0]
		p.default = False
		p.val = False
	if not have('Covevery'):
		p = pg.appendMenu('Covevery', label='Reroll Every')[0]
		p.menuNames = ['0.5', '1', '2', '4', '8', '16']
		p.menuLabels = ['1/2 beat', '1 beat', '2 beats', '4 beats', '8 beats', '16 beats']
		p.default = '4'
		p.val = '4'
	if not have('Covaudio'):
		p = pg.appendToggle('Covaudio', label='Reroll on Audio Hit')[0]
		p.default = False
		p.val = False
	pg.sort('Covon', 'Coverage', 'Covkeep', 'Covorder', 'Covseed', 'Covsoft', 'Covreroll', 'Covbeat', 'Covevery', 'Covaudio')
	comp.par.Covevery.enableExpr = 'me.par.Covbeat'
	comp.par.Covaudio.enableExpr = 'me.par.Audio'
	order = ['Text', 'Layout', 'Style', 'Highlight', 'Coverage', 'Camera', 'Animate', 'Trigger', 'Audio', 'Output', 'About']
	try:
		comp.sortCustomPages(*[n for n in order if n in [x.name for x in comp.customPages]])
	except Exception as e:
		print('{}: AVISO, no pude ordenar páginas: {}'.format(TAG, e))
	vp = comp.par.Version
	vp.readOnly = False
	vp.val = VERSION
	vp.readOnly = True

	# ---- 2. shaders y uniforms
	gv, dv = comp.op('glyph_vertex'), comp.op('deco_vertex')
	gv.text = GV
	dv.text = DV
	KIND = "['random', 'sentence', 'forward', 'reverse'].index(parent().par.Covorder.eval())"
	for mat in (comp.op('glyph_mat'), comp.op('deco_mat')):
		have_n = [getattr(mat.par, 'vec%dname' % i).eval() for i in range(mat.seq.vec.numBlocks)]
		if 'uCov' not in have_n:
			mat.seq.vec.numBlocks = mat.seq.vec.numBlocks + 2
		have_n = [getattr(mat.par, 'vec%dname' % i).eval() for i in range(mat.seq.vec.numBlocks)]
		i1 = have_n.index('uCov') if 'uCov' in have_n else mat.seq.vec.numBlocks - 2
		i2 = i1 + 1
		setpar(mat, 'vec%dname' % i1, 'uCov')
		setexpr(mat, 'vec%dvaluex' % i1, 'float(parent().par.Covon.eval())')
		setexpr(mat, 'vec%dvaluey' % i1, 'parent().par.Coverage')
		setexpr(mat, 'vec%dvaluez' % i1, 'parent().par.Covsoft')
		setexpr(mat, 'vec%dvaluew' % i1, 'float(parent().par.Covkeep.eval())')
		setpar(mat, 'vec%dname' % i2, 'uCov2')
		setexpr(mat, 'vec%dvaluex' % i2, KIND)
		setexpr(mat, 'vec%dvaluey' % i2, 'parent().par.Covseed')
		setexpr(mat, 'vec%dvaluez' % i2, "op('state')['nword']")
		setexpr(mat, 'vec%dvaluew' % i2, "op('state')['nsent']")

	# ---- 3. adornos: canal dw en el 4.º del bloque 1
	dg = comp.op('deco_geo')
	setpar(dg, 'instance1customw', 'dw')

	# ---- 4. util y Parameter Execute
	ut = comp.op('util')
	ut.text, warn = patch_util(ut.text)
	for w in warn:
		print('{}: AVISO, no encontré en el util: {}'.format(TAG, w))
	pe = comp.op('param_exec')
	pe.text = patch_pe(pe.text)
	if 'COV = (' not in pe.text:
		print('{}: AVISO, param_exec no se pudo parchear'.format(TAG))
	try:
		comp.clearScriptErrors(recurse=True)
	except Exception:
		pass
	pe.cook(force=True)
	ut.module.init(comp)
	print('{}: OK {}'.format(TAG, VERSION))


if 'ASSEMBLE' not in globals():
	run_build()
