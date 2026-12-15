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

GV = r'''__GV__'''
DV = r'''__DV__'''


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


if __name__ == '__main__' or True:
	ut = comp.op('util')
	if ut is not None and hasattr(ut, 'text'):
		pass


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
