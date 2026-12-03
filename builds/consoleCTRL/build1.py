# consoleCTRL — build1: lista de controles, Learn e interfaz apilada (fase 1)
# Ejecutar DENTRO del COMP (Text DAT build1 → Run Script). Idempotente; conserva la lista de controles.
#
#   Lista de controles = secuencia Ctl (página Controls): Label, Target (relativo al padre del módulo), Parameter,
#   Widget (Auto / Slider / Toggle / Button / Segments / Dropdown), Min, Max, Step, Show, Up, Down, Delete.
#   learn_watch (Parameter Execute sobre los COMPs del proyecto, activo solo en Learn) → util.on_par → fila nueva
#   list_exec (Parameter Execute del propio módulo) → util.schedule → util.rebuild (un frame después)
#   ui (Container) ← filas rN generadas: cada una refleja su parámetro por expresión (Value) y escribe por Python
#   panel_exec (Panel Execute sobre las filas y sus hijos) → util.on_press / on_drag / on_release
#   values (Constant: un canal por fila con valor) → null_values → out1 · tile = ui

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

def make(optype, name, x, y):
	o = comp.op(name)
	if o is not None and o.OPType != optype.__name__:
		o.destroy()
		o = None
	if o is None:
		o = comp.create(optype, name)
	o.nodeX, o.nodeY = x, y
	return o

def text_dat(name, x, y, text):
	d = make(textDAT, name, x, y)
	d.text = text
	setpar(d, 'language', 'python')
	return d

CTLF = ['label', 'target', 'par', 'widget', 'min', 'max', 'step', 'show']
WIDGETS = ['auto', 'slider', 'toggle', 'button', 'segments', 'dropdown', 'color']
WIDGET_LABELS = ['Auto (by parameter type)', 'Slider', 'Toggle', 'Button', 'Segments (menu, 2-4 options)',
				 'Dropdown (menu)', 'Color (hue / saturation / brightness)']

# ---------------------------------------------------------------------------
# 1. Parámetros (la lista de controles se conserva aparte: son datos del autor)
# ---------------------------------------------------------------------------
PAGES = ('Console', 'Learn', 'Controls')
saved = {}
for pg in comp.customPages:
	if pg.name in PAGES:
		for p in pg.pars:
			if not p.readOnly and p.style not in ('Pulse', 'Momentary', 'Sequence') and p.sequenceBlock is None:
				saved[p.name] = p.val
ctls = []
seq = getattr(comp.seq, 'Ctl', None)
if seq is not None:
	for b in seq.blocks:
		row = {}
		for f in CTLF:
			p = getattr(b.par, f.capitalize(), None)
			row[f] = p.eval() if p is not None else None
		ctls.append(row)
if seq is not None:
	# la lista completa (también los campos de build2: Type, Height) para que build2 la reponga si se re-ejecuta build1
	full = []
	for k in range(seq.numBlocks):
		pre = 'Ctl%d' % k
		full.append({p.name[len(pre):]: p.eval() for p in comp.pars(pre + '*')
					 if p.style not in ('Pulse', 'Momentary') and p.name[len(pre):].isalpha()})
	comp.store('cc_blocks', full)
for pg in list(comp.customPages):
	if pg.name in PAGES:
		pg.destroy()

pg = comp.appendCustomPage('Console')
p = pg.appendStr('Title', label='Title')[0]
p.default = p.val = 'Console'
p = pg.appendInt('Width', label='Width (px)')[0]
p.default = p.val = 420
p.min, p.max, p.normMin, p.normMax, p.clampMin, p.clampMax = 240, 1600, 240, 1200, True, False
p = pg.appendFloat('Scale', label='Scale (text and rows)')[0]
p.default = p.val = 1.0
p.min, p.normMin, p.normMax, p.clampMin, p.clampMax = 0.6, 0.6, 2.0, True, False
p = pg.appendPulse('Openviewer', label='Open Console Window')[0]
p.startSection = True
pg.appendPulse('Closeviewer', label='Close Console Window')
p = pg.appendInt('Count', label='Controls')[0]
p.readOnly = True

pg = comp.appendCustomPage('Learn')
p = pg.appendToggle('Learn', label='Learn')[0]
p.default = p.val = False
p = pg.appendStr('Learnstatus', label='Status')[0]
p.readOnly = True
p = pg.appendPulse('Clearall', label='Clear All Controls')[0]
p.startSection = True

pg = comp.appendCustomPage('Controls')
pg.appendSequence('Ctl', label='Control')
pg.appendStr('Label', label='Label')
pg.appendStr('Target', label='Target (module)')
pg.appendStr('Par', label='Parameter')
p = pg.appendMenu('Widget', label='Widget')[0]
p.menuNames, p.menuLabels = WIDGETS, WIDGET_LABELS
p = pg.appendFloat('Min', label='Min')[0]
p.default = 0
p = pg.appendFloat('Max', label='Max')[0]
p.default = 1
p = pg.appendFloat('Step', label='Step (0 = continuous)')[0]
p.default, p.min, p.clampMin, p.normMin, p.normMax = 0, 0, True, 0, 1
p = pg.appendToggle('Show', label='Show')[0]
p.default = True
pg.appendPulse('Up', label='Move Up')
pg.appendPulse('Down', label='Move Down')
pg.appendPulse('Delete', label='Delete')
comp.seq.Ctl.blockSize = 11
comp.seq.Ctl.numBlocks = max(len(ctls), 1)        # una secuencia tiene al menos 1 bloque: vacío = sin controles
for k, row in enumerate(ctls):
	for f in CTLF:
		p = getattr(comp.par, 'Ctl%d%s' % (k, f), None)
		if p is not None and row.get(f) is not None:
			try:
				p.val = row[f]
			except Exception as e:
				print('restore: AVISO, control', k, f, e)
if not ctls:
	comp.par.Ctl0show = True

for name, val in saved.items():
	p = getattr(comp.par, name, None)
	if p is None:
		continue
	try:
		if p.style == 'Menu' and str(val) not in p.menuNames:
			print('restore: %s=%r ya no es válido, queda %r' % (name, val, p.val))
		else:
			p.val = val
	except Exception as e:
		print('restore: AVISO', name, e)
print('build1: parámetros OK (%d controles)' % sum(1 for c in ctls if c.get('par')))

# ---------------------------------------------------------------------------
# 2. util
# ---------------------------------------------------------------------------
UTIL = r'''# util: lista de controles → filas de la interfaz (ui), Learn e interacción. Todo por evento (cambio de la lista,
# clic, arrastre, par movido en Learn); los valores se reflejan por expresión (solo cocinan al cambiar).
import colorsys
import json
import re

STATE = {}                     # por ruta del COMP: rebuild pendiente, learn, fila pulsada
F = ['label', 'target', 'par', 'widget', 'min', 'max', 'step', 'show']
EMPTY = {'label': '', 'target': '', 'par': '', 'widget': 'auto', 'min': 0.0, 'max': 1.0, 'step': 0.0, 'show': True}

# estilo (fase 2: página Style)
BG = (0.07, 0.07, 0.07)
ROW = (0.115, 0.115, 0.115)
PRESS = (0.16, 0.16, 0.16)
BTN = (0.15, 0.15, 0.15)
TRACK = (0.24, 0.24, 0.24)
ACC = (0.863, 1.0, 0.18)       # flúor de la librería (#dcff2e)
TXT = (0.92, 0.92, 0.92)
DIM = (0.55, 0.55, 0.55)
ERR = (1.0, 0.4, 0.33)
INK = (0.05, 0.05, 0.05)
FONT = 'Bahnschrift'


def state(comp):
	return STATE.setdefault(comp.path, {})


def status(comp, msg):
	comp.par.Learnstatus.val = msg


# ---- lista de controles (secuencia Ctl)
def nctl(comp):
	n = comp.seq.Ctl.numBlocks
	if n == 1 and not comp.par.Ctl0par.eval():
		return 0
	return n


def get_ctl(comp, k):
	d = {}
	for f in F:
		p = getattr(comp.par, 'Ctl%d%s' % (k, f), None)
		d[f] = p.eval() if p is not None else None
	return d


def set_ctl(comp, k, d):
	for f, v in d.items():
		p = getattr(comp.par, 'Ctl%d%s' % (k, f), None)
		if p is not None and v is not None:
			p.val = v


def target_op(comp, t):
	if not t:
		return None
	o = comp.parent().op(t)
	return o if o is not None else op(t)


def resolve(comp, d):
	o = target_op(comp, d['target'])
	return getattr(o.par, d['par'], None) if o is not None and d['par'] else None


def kind(par):
	if par.isPulse or par.isMomentary:
		return 'pulse'
	if par.isToggle:
		return 'toggle'
	if par.style in ('RGB', 'RGBA'):
		return 'color'                               # una componente (Colorr…): el control lleva la tupla entera
	if par.isMenu:
		return 'menu'
	if par.isNumber:
		return 'num'
	return None


def same_par(q, par):
	if q.owner.path != par.owner.path:
		return False
	if kind(par) == 'color':
		return q.tupletName == par.tupletName
	return q.name == par.name


OK = {'slider': 'num', 'toggle': 'toggle', 'button': 'pulse', 'segments': 'menu', 'dropdown': 'menu',
	  'color': 'color'}


def widget(d, par):
	k = kind(par)
	if k is None:
		return None
	w = d['widget']
	if w != 'auto' and OK.get(w) == k:
		return w
	if k == 'pulse':
		return 'button'
	if k == 'toggle':
		return 'toggle'
	if k == 'color':
		return 'color'
	if k == 'menu':
		return 'segments' if 2 <= len(par.menuNames) <= 4 else 'dropdown'
	return 'slider'


def rel_path(comp, o):
	base = comp.parent()
	return o.path[len(base.path) + 1:] if o.path.startswith(base.path + '/') else o.path


def learn_label(par):
	"""Etiqueta de la fila: la del parámetro, sin la aclaración entre paréntesis si es larga (en un campo no cabe) y con
	la componente en los pars de varias (Custom Size 1 / 2, Position X / Y: todas comparten etiqueta)."""
	lb = par.label
	if len(lb) > 24:
		lb = re.sub(r'\s*\([^()]*\)\s*$', '', lb) or lb
	if len(par.tuplet) > 1 and kind(par) == 'num':
		lb += ' ' + par.name[len(par.tupletName):].upper()
	return lb


def add_ctl(comp, par):
	for k in range(nctl(comp)):
		d = get_ctl(comp, k)
		q = resolve(comp, d)
		if q is not None and same_par(q, par):
			status(comp, 'already in the console: %s' % (d['label'] or par.label))
			return
	if kind(par) == 'color':
		par = par.tuplet[0]                          # se guarda la 1.ª componente (Colorr): la fila usa la tupla
	k = nctl(comp)
	if k >= comp.seq.Ctl.numBlocks:
		comp.seq.Ctl.numBlocks = k + 1               # si no, reutiliza el bloque vacío
	lo, hi = 0.0, 1.0
	if kind(par) == 'num':
		lo, hi = par.normMin, par.normMax
		if hi <= lo:
			lo, hi = (par.min, par.max) if par.max > par.min else (0.0, 1.0)
	set_ctl(comp, k, {'label': learn_label(par), 'target': rel_path(comp, par.owner), 'par': par.name, 'widget': 'auto',
					  'min': lo, 'max': hi, 'step': 0.0, 'show': True})
	status(comp, 'added: %s (%s.%s)' % (par.label, par.owner.name, par.name))
	comp.par.Count.val = nctl(comp)
	schedule(comp)


def delete_ctl(comp, k):
	n = nctl(comp)
	for j in range(k, n - 1):                        # desplaza los de detrás y quita el último
		set_ctl(comp, j, get_ctl(comp, j + 1))
	if n > 1:
		comp.seq.Ctl.numBlocks = n - 1
	else:
		set_ctl(comp, 0, EMPTY)                      # el último: queda el bloque vacío
	schedule(comp)


def move_ctl(comp, k, dk):
	j = k + dk
	if k >= nctl(comp) or j < 0 or j >= nctl(comp):
		return
	a, b = get_ctl(comp, k), get_ctl(comp, j)
	set_ctl(comp, k, b)
	set_ctl(comp, j, a)
	schedule(comp)


def clear_all(comp):
	comp.seq.Ctl.numBlocks = 1
	set_ctl(comp, 0, EMPTY)
	status(comp, 'console cleared')
	schedule(comp)


def on_block_pulse(comp, par):
	b = par.sequenceBlock
	if b is None:
		return
	k = b.index
	what = par.name[len('Ctl%d' % k):]
	if what == 'delete':
		delete_ctl(comp, k)
	elif what == 'up':
		move_ctl(comp, k, -1)
	elif what == 'down':
		move_ctl(comp, k, 1)


# ---- rebuild de la interfaz (un frame después del último cambio de la lista)
def schedule(comp):
	s = state(comp)
	if s.get('pending'):
		return
	s['pending'] = True
	run("args[0].op('util').module.rebuild(args[0])", comp, delayFrames=1)


def rgb(o, base, c):
	for ch, v in zip('rgb', c):
		setattr(o.par, base + ch, v)


def rgb_expr(o, base, cond, a, b):
	for ch, va, vb in zip('rgb', a, b):
		p = getattr(o.par, base + ch)
		p.expr = '%r if (%s) else %r' % (va, cond, vb)
		p.mode = ParMode.EXPRESSION


def box(parent, name, x, y, w, h, color=None, alpha=1.0):
	c = parent.create(containerCOMP, name)
	c.par.x, c.par.y, c.par.w, c.par.h = int(x), int(y), max(1, int(w)), max(1, int(h))
	if color is not None:
		rgb(c, 'bgcolor', color)
		c.par.bgalpha = alpha
	else:
		c.par.bgalpha = 0
	return c


def text(parent, name, x, y, w, h, txt='', expr=None, color=TXT, size=15, align='left'):
	t = parent.create(textCOMP, name)
	for dd in list(t.docked):                         # el Text COMP crea y acopla su callbacks DAT (#161)
		dd.destroy()
	t.par.callbacks = ''
	t.par.x, t.par.y, t.par.w, t.par.h = int(x), int(y), max(1, int(w)), max(1, int(h))
	if expr:
		t.par.text.expr = expr
		t.par.text.mode = ParMode.EXPRESSION
	else:
		t.par.text = txt
	t.par.font = FONT
	t.par.fontsizeunits = 'panelunits'
	t.par.fontsize = size
	t.par.alignx = align
	t.par.aligny = 'center'
	t.par.textpaddingl = t.par.textpaddingr = 0
	rgb(t, 'fontcolor', color)
	t.par.bgalpha = 0
	t.par.editmode = 'locked'
	return t


def row_pars(r, k, kd, w, d, par, x0, x1):
	pg = r.appendCustomPage('Row')
	for name, val in (('Kind', w), ('Target', d['target']), ('Parname', d['par'])):
		p = pg.appendStr(name)[0]
		p.val = val
	p = pg.appendInt('Idx')[0]
	p.val = k
	p = pg.appendToggle('Pressed')[0]
	p.val = False
	for name, val in (('X0', x0), ('X1', x1)):
		p = pg.appendFloat(name)[0]
		p.val = val
	ref = 'me.parent(3).op(%r).par.%s.eval()' % (d['target'], d['par'])
	if kd == 'num':
		lo, hi, st = float(d['min']), float(d['max']), max(0.0, float(d['step']))
		if par.style == 'Int':
			st = max(1.0, round(st))
		for name, val in (('Lo', lo), ('Hi', hi), ('Step', st)):
			p = pg.appendFloat(name)[0]
			p.val = val
		span = abs(hi - lo)
		dec = 0 if (par.style == 'Int' or (st >= 1 and float(st).is_integer())) else (1 if span >= 10 else (2 if span >= 1 else 3))
		p = pg.appendInt('Dec')[0]
		p.val = dec
		v = pg.appendFloat('Value')[0]
		n = pg.appendFloat('Norm')[0]
		n.expr = 'max(0.0, min(1.0, (me.par.Value - me.par.Lo) / ((me.par.Hi - me.par.Lo) or 1e-9)))'
		n.mode = ParMode.EXPRESSION
	elif kd == 'toggle':
		v = pg.appendToggle('Value')[0]
	elif kd == 'menu':
		v = pg.appendStr('Value')[0]
		seg = w == 'segments'                        # el desplegable lee la lista viva (la de Style cambia con Font)
		p = pg.appendStr('Names')[0]
		p.val = json.dumps(list(par.menuNames) if seg else [])
		p = pg.appendStr('Labels')[0]
		p.val = json.dumps(list(par.menuLabels) if seg else [])
	elif kd == 'color':
		v = None
		comps = [q.name for q in par.tuplet]
		for ch, pn in zip('rgba', comps):
			p = pg.appendFloat('Value' + ch)[0]      # Valuer, Valueg, Valueb (, Valuea)
			p.expr = 'me.parent(3).op(%r).par.%s.eval()' % (d['target'], pn)
			p.mode = ParMode.EXPRESSION
		for i, nm in enumerate(('Hn', 'Sn', 'Vn')):
			p = pg.appendFloat(nm)[0]
			p.expr = "me.parent(2).op('util').module.hsv(me)[%d]" % i
			p.mode = ParMode.EXPRESSION
		p = pg.appendStr('Subs')[0]                  # sub-sliders: [nombre, centro en v (0 abajo, 1 arriba)]
	else:
		v = None
	if v is not None:
		v.expr = ref
		v.mode = ParMode.EXPRESSION
	p = pg.appendStr('Disp')[0]
	p.expr = "me.parent(2).op('util').module.disp(me)"
	p.mode = ParMode.EXPRESSION
	p = pg.appendFloat('Out')[0]
	p.expr = "me.parent(2).op('util').module.outval(me)"
	p.mode = ParMode.EXPRESSION


def menu_of(r):
	"""(nombres, etiquetas) del menú de una fila: fijos en los segmentos, los de ahora en el desplegable."""
	if r.par.Kind.eval() == 'segments':
		return json.loads(r.par.Names.eval()), json.loads(r.par.Labels.eval())
	par = target_of(r.parent(2), r)
	if par is None:
		return [], []
	return list(par.menuNames or []), list(par.menuLabels or [])


def disp(r):
	k = r.par.Kind.eval()
	if k == 'slider':
		return ('%.' + str(int(r.par.Dec.eval())) + 'f') % float(r.par.Value.eval())
	if k in ('segments', 'dropdown'):
		v = r.par.Value.eval()
		names, labels = menu_of(r)
		return labels[names.index(v)] if v in names else str(v)
	if k == 'toggle':
		return 'ON' if r.par.Value.eval() else 'OFF'
	if k == 'color':
		c = [max(0.0, min(1.0, float(getattr(r.par, 'Value' + ch).eval()))) for ch in 'rgb']
		return '#%02X%02X%02X' % tuple(int(round(x * 255)) for x in c)
	return ''


def hsv(r):
	"""Tono, saturación y brillo del color de la fila. Mientras se arrastra se usa el HSV guardado si da el mismo
	color: en un gris el tono no existe y el mando de Hue saltaría a 0."""
	c = tuple(max(0.0, min(1.0, float(getattr(r.par, 'Value' + ch).eval()))) for ch in 'rgb')
	for s in STATE.values():
		h = s.get('hsvc', {}).get(r.path)
		if h is not None and max(abs(a - b) for a, b in zip(colorsys.hsv_to_rgb(*h), c)) < 1e-3:
			return h
	return colorsys.rgb_to_hsv(*c)


def outval(r):
	k = r.par.Kind.eval()
	if k == 'slider':
		return float(r.par.Value.eval())
	if k == 'toggle':
		return 1.0 if r.par.Value.eval() else 0.0
	if k in ('segments', 'dropdown'):
		v = r.par.Value.eval()
		names = menu_of(r)[0]
		return float(names.index(v)) if v in names else -1.0
	if k == 'color':
		return 0.0                                   # el color sale por 3 canales (_r, _g, _b) aparte
	return 1.0 if r.par.Pressed.eval() else 0.0


def chan_name(label, used):
	n = re.sub(r'[^0-9a-zA-Z_]+', '_', (label or 'ctl').strip().lower()).strip('_') or 'ctl'
	if n[0].isdigit():
		n = 'c' + n
	base, i = n, 2
	while n in used:
		n = '%s%d' % (base, i)
		i += 1
	used.add(n)
	return n


def rebuild(comp):
	s = state(comp)
	s['pending'] = False
	s['nb'] = comp.seq.Ctl.numBlocks
	ui = comp.op('ui')
	for c in list(ui.children):
		c.destroy()
	S = max(0.5, float(comp.par.Scale.eval()))
	W = int(comp.par.Width.eval())
	m = int(round(10 * S))                          # margen del ui
	gap = max(1, int(round(3 * S)))
	RW = W - 2 * m                                  # ancho de una fila
	pad = int(round(14 * S))
	fs, fsl = 15 * S, 13 * S
	rows, chans, used, errors = [], [], set(), 0

	def mkrow(name, h, order):
		r = ui.create(containerCOMP, name)
		r.par.w, r.par.h = RW, int(h)
		r.par.alignorder = order
		r.par.bgalpha = 1
		r.nodeX, r.nodeY = 0, -order * 130
		rows.append(r)
		return r

	title = comp.par.Title.eval().strip()
	if title:
		h = int(round(46 * S))
		r = mkrow('title', h, -1)
		rgb(r, 'bgcolor', BG)
		text(r, 'label', pad * 0.4, 6 * S, RW - pad * 0.8, h - 6 * S, title, size=21 * S)
		box(r, 'line', pad * 0.4, 0, RW - pad * 0.8, max(1, round(2 * S)), ACC)

	n = nctl(comp)
	for k in range(n):
		d = get_ctl(comp, k)
		if not d['show'] or not d['par']:
			continue
		par = resolve(comp, d)
		w = widget(d, par) if par is not None else None
		label = d['label'] or (par.label if par is not None else d['par'])
		name = 'r%d' % k
		if w is None:
			errors += 1
			h = int(round(36 * S))
			r = mkrow(name, h, k)
			rgb(r, 'bgcolor', ROW)
			why = 'not found' if par is None else 'type not supported yet'
			text(r, 'label', pad, 0, RW - 2 * pad, h, '!  %s: %s (%s.%s)' % (label, why, d['target'], d['par']),
				 color=ERR, size=fsl)
			continue
		kd = kind(par)
		x0, x1 = pad / RW, (RW - pad) / RW
		subs = []
		if w == 'color':
			subs = ['h', 's', 'v'] + (['a'] if len(par.tuplet) == 4 else [])
			x0 = (pad + 22 * S) / RW                    # letra H / S / B / A a la izquierda de cada pista
			h = int(round((34 + 22 * len(subs) + 8) * S))
		elif w == 'slider':
			h = int(round(58 * S))
		elif w == 'segments':
			h = int(round(66 * S))
		elif w == 'button':
			h = int(round(46 * S))
		else:
			h = int(round(44 * S))
		r = mkrow(name, h, k)
		row_pars(r, k, kd, w, d, par, x0, x1)
		if w == 'button':
			rgb_expr(r, 'bgcolor', 'me.par.Pressed', ACC, BTN)
			t = text(r, 'label', pad, 0, RW - 2 * pad, h, label, size=fs, align='center')
			rgb_expr(t, 'fontcolor', 'me.parent().par.Pressed', INK, TXT)
		else:
			rgb_expr(r, 'bgcolor', 'me.par.Pressed', PRESS, ROW)
		if w == 'slider':
			ly = h - int(round(30 * S))
			text(r, 'label', pad, ly, RW * 0.62 - pad, 22 * S, label, size=fs)
			text(r, 'value', RW * 0.5, ly, RW * 0.5 - pad, 22 * S, expr='me.parent().par.Disp', color=ACC,
				 size=fs, align='right')
			th = max(2, int(round(6 * S)))
			ty = int(round(14 * S))
			tw = RW - 2 * pad
			tr = box(r, 'track', pad, ty, tw, th, TRACK)
			f = box(tr, 'fill', 0, 0, 1, th, ACC)
			f.par.w.expr = 'max(1, int(me.parent().par.w * me.parent(2).par.Norm))'
			f.par.w.mode = ParMode.EXPRESSION
			kw = max(2, int(round(4 * S)))
			kh = int(round(18 * S))
			kn = box(r, 'knob', 0, ty + th / 2 - kh / 2, kw, kh, TXT)
			kn.par.x.expr = 'int(%d + me.parent().par.Norm * %d - %d)' % (pad, tw, kw // 2)
			kn.par.x.mode = ParMode.EXPRESSION
		elif w == 'toggle':
			text(r, 'label', pad, 0, RW * 0.7 - pad, h, label, size=fs)
			bw, bh = int(round(46 * S)), int(round(24 * S))
			bx, by = RW - pad - bw, (h - bh) / 2
			b = box(r, 'switch', bx, by, bw, bh, TRACK)
			rgb_expr(b, 'bgcolor', 'me.parent().par.Value', ACC, TRACK)
			dw = bh - int(round(6 * S))
			dot = box(b, 'dot', 0, (bh - dw) / 2, dw, dw, DIM)
			dot.par.x.expr = '%d if me.parent(2).par.Value else %d' % (bw - dw - int(round(3 * S)), int(round(3 * S)))
			dot.par.x.mode = ParMode.EXPRESSION
			rgb_expr(dot, 'bgcolor', 'me.parent(2).par.Value', INK, DIM)
		elif w == 'dropdown':
			text(r, 'label', pad, 0, RW * 0.45 - pad, h, label, size=fs)
			bw, bh = RW * 0.55 - pad, int(round(28 * S))
			b = box(r, 'field', RW * 0.45, (h - bh) / 2, bw, bh, TRACK)
			text(b, 'value', 10 * S, 0, bw - 34 * S, bh, expr='me.parent(2).par.Disp', color=ACC, size=fs)
			text(b, 'arrow', bw - 24 * S, 0, 16 * S, bh, 'v', color=DIM, size=fsl, align='center')
		elif w == 'segments':
			ly = h - int(round(28 * S))
			text(r, 'label', pad, ly, RW - 2 * pad, 22 * S, label, size=fs)
			names, labels = list(par.menuNames), list(par.menuLabels)
			sh = int(round(26 * S))
			sg = max(1, int(round(3 * S)))
			sw = (RW - 2 * pad - sg * (len(names) - 1)) / max(1, len(names))
			for i, (nm, lb) in enumerate(zip(names, labels)):
				cond = 'me.parent(%%d).par.Value.eval() == %r' % nm
				sb = box(r, 'seg%d' % i, pad + i * (sw + sg), int(round(10 * S)), sw, sh, TRACK)
				rgb_expr(sb, 'bgcolor', cond % 1, ACC, TRACK)
				st = text(sb, 'label', 0, 0, sw, sh, lb, size=fsl, align='center')
				rgb_expr(st, 'fontcolor', cond % 2, INK, TXT)
		elif w == 'color':
			ly = h - int(round(30 * S))
			text(r, 'label', pad, ly, RW * 0.5 - pad, 22 * S, label, size=fs)
			sww, swh = int(round(46 * S)), int(round(18 * S))
			sw_ = box(r, 'swatch', RW - pad - sww, ly + (22 * S - swh) / 2, sww, swh, TXT)
			for ch in 'rgb':
				p = getattr(sw_.par, 'bgcolor' + ch)
				p.expr = 'me.parent().par.Value' + ch
				p.mode = ParMode.EXPRESSION
			text(r, 'value', RW * 0.4, ly, RW * 0.6 - pad - sww - 10 * S, 22 * S, expr='me.parent().par.Disp',
				 color=ACC, size=fsl, align='right')
			tx0 = int(round(pad + 22 * S))
			tw = RW - pad - tx0
			kw, kh = max(2, int(round(4 * S))), int(round(14 * S))
			centers = []
			for i, sname in enumerate(subs):
				cy = h - (34 + 22 * (i + 0.5)) * S
				centers.append([sname, cy / h])
				text(r, 'l' + sname, pad, cy - 9 * S, 18 * S, 18 * S, {'h': 'H', 's': 'S', 'v': 'B', 'a': 'A'}[sname],
					 color=DIM, size=fsl)
				th = max(2, int(round((8 if sname == 'h' else 6) * S)))
				tr = box(r, 't' + sname, tx0, cy - th / 2, tw, th, TRACK)
				norm = {'h': 'Hn', 's': 'Sn', 'v': 'Vn', 'a': 'Valuea'}[sname]
				if sname == 'h':
					n = 24                                   # arcoíris por tramos: sin TOP
					for j in range(n):
						x_a, x_b = int(round(j * tw / n)), int(round((j + 1) * tw / n))
						box(tr, 'hue%d' % j, x_a, 0, x_b - x_a, th, colorsys.hsv_to_rgb((j + 0.5) / n, 1, 1))
				else:
					f = box(tr, 'fill', 0, 0, 1, th, TXT)
					f.par.w.expr = 'max(1, int(me.parent().par.w * me.parent(2).par.%s))' % norm
					f.par.w.mode = ParMode.EXPRESSION
					if sname != 'a':
						for ch in 'rgb':
							p = getattr(f.par, 'bgcolor' + ch)
							p.expr = 'me.parent(2).par.Value' + ch
							p.mode = ParMode.EXPRESSION
				kn = box(r, 'k' + sname, 0, cy - kh / 2, kw, kh, TXT)
				kn.par.x.expr = 'int(%d + me.parent().par.%s * %d - %d)' % (tx0, norm, tw, kw // 2)
				kn.par.x.mode = ParMode.EXPRESSION
			r.par.Subs = json.dumps(centers)
		if w == 'color':
			base = chan_name(label, used)
			for ch in 'rgb':
				chans.append((base + '_' + ch, "op('ui/%s').par.Value%s" % (name, ch)))
		else:
			chans.append((chan_name(label, used), "op('ui/%s').par.Out" % name))   # botón: 1 mientras se pulsa

	if not rows or (len(rows) == 1 and title):
		h = int(round(52 * S))
		r = mkrow('empty', h, 0)
		rgb(r, 'bgcolor', ROW)
		text(r, 'label', pad, 0, RW - 2 * pad, h, 'Empty console: turn Learn on and move a parameter', color=DIM,
			 size=fsl)

	# los hijos no deben quedarse los clics: si no, la fila no se entera (se traduce el u del hijo a la fila)
	for r in rows:
		for c in r.findChildren(type=COMP, depth=None):
			c.par.clickthrough = True
	ui.par.w = W
	ui.par.h = sum(r.par.h.eval() for r in rows) + gap * max(0, len(rows) - 1) + 2 * m
	ui.par.marginl = ui.par.marginr = ui.par.marginb = ui.par.margint = m
	ui.par.spacing = gap
	pe = comp.op('panel_exec')
	# mismas filas = mismo texto: el Panel Execute seguiría enganchado a las destruidas. Vaciar y escribir un frame después
	pe.par.panels = ''
	run("args[0].par.panels = args[1]", pe, ' '.join('ui/' + r.name for r in rows), delayFrames=1)

	v = comp.op('values')
	v.seq.const.numBlocks = max(1, len(chans))
	if chans:
		for i, (cn, ex) in enumerate(chans):
			getattr(v.par, 'const%dname' % i).val = cn
			p = getattr(v.par, 'const%dvalue' % i)
			p.expr = ex
			p.mode = ParMode.EXPRESSION
	else:
		v.par.const0name = 'none'
		v.par.const0value.mode = ParMode.CONSTANT
		v.par.const0value = 0
	comp.par.Count.val = n
	if errors:
		status(comp, '%d control(s) with problems (red rows)' % errors)


# ---- interacción (Panel Execute sobre las filas)
def row_of(o):
	while o is not None and not (o.parent() is not None and o.parent().name == 'ui' and o.name.startswith('r')):
		o = o.parent()
	return o


def write(par, v):
	try:
		if par.eval() != v:
			par.val = v
	except Exception as e:
		print('consoleCTRL: no se pudo escribir %s.%s: %s' % (par.owner.path, par.name, e))


def target_of(comp, r):
	o = target_op(comp, r.par.Target.eval())
	return getattr(o.par, r.par.Parname.eval(), None) if o is not None else None


def set_from_u(comp, r, par, u):
	x0, x1 = r.par.X0.eval(), r.par.X1.eval()
	t = max(0.0, min(1.0, (u - x0) / ((x1 - x0) or 1e-9)))
	lo, hi, st = r.par.Lo.eval(), r.par.Hi.eval(), r.par.Step.eval()
	v = lo + t * (hi - lo)
	if st > 0:
		v = lo + round((v - lo) / st) * st
		v = max(min(lo, hi), min(max(lo, hi), v))
	if par.style == 'Int':
		v = int(round(v))
	write(par, v)


def on_press(comp, o):
	r = row_of(o)
	if r is None or r.name in ('title', 'empty'):
		return
	s = state(comp)
	if s.get('press') == (r.path, absTime.frame):
		return                                       # la fila y un hijo avisan del mismo clic
	s['press'] = (r.path, absTime.frame)
	s['drag'] = r.path
	par = target_of(comp, r)
	r.par.Pressed = True
	if par is None:
		return
	k = r.par.Kind.eval()
	u = r.panel.u.val
	if k == 'slider':
		set_from_u(comp, r, par, u)
	elif k == 'toggle':
		write(par, not par.eval())
	elif k == 'button':
		par.pulse()
	elif k == 'segments':
		names = json.loads(r.par.Names.eval())
		x0, x1 = r.par.X0.eval(), r.par.X1.eval()
		t = (u - x0) / ((x1 - x0) or 1e-9)
		if 0 <= t <= 1 and names:
			write(par, names[min(len(names) - 1, int(t * len(names)))])
	elif k == 'dropdown':
		open_menu(comp, r, par)
	elif k == 'color':
		subs = json.loads(r.par.Subs.eval() or '[]')
		if not subs:
			return
		vv = r.panel.v.val
		s['sub'] = min(range(len(subs)), key=lambda i: abs(subs[i][1] - vv))   # la pista más cercana al clic
		s.setdefault('hsvc', {}).pop(r.path, None)
		set_color(comp, r, par, u)


def set_color(comp, r, par, u):
	s = state(comp)
	subs = json.loads(r.par.Subs.eval() or '[]')
	i = s.get('sub')
	if i is None or i >= len(subs):
		return
	x0, x1 = r.par.X0.eval(), r.par.X1.eval()
	t = max(0.0, min(1.0, (u - x0) / ((x1 - x0) or 1e-9)))
	tup = par.tuplet
	which = subs[i][0]
	if which == 'a':
		if len(tup) > 3:
			write(tup[3], t)
		return
	cache = s.setdefault('hsvc', {})
	h, sat, val = cache.get(r.path) or colorsys.rgb_to_hsv(*[max(0.0, min(1.0, float(p.eval()))) for p in tup[:3]])
	if which == 'h':
		h = min(t, 0.9999)                           # 1 = 0 (rojo): el mando no salta al principio
	elif which == 's':
		sat = t
	else:
		val = t
	cache[r.path] = (h, sat, val)
	for p, x in zip(tup[:3], colorsys.hsv_to_rgb(h, sat, val)):
		write(p, x)


def on_drag(comp, o):
	r = row_of(o)
	if r is None or state(comp).get('drag') != r.path:
		return
	k = r.par.Kind.eval()
	if k not in ('slider', 'color'):
		return
	par = target_of(comp, r)
	if par is None:
		return
	if k == 'slider':
		set_from_u(comp, r, par, r.panel.u.val)
	else:
		set_color(comp, r, par, r.panel.u.val)


def on_release(comp, o):
	r = row_of(o)
	s = state(comp)
	if r is not None and s.get('drag') == r.path:
		s['drag'] = None
		r.par.Pressed = False


LONG = 40                      # a partir de aquí, el menú va en dos pasos (424 fuentes de golpe: 1,2 s de parón)
CHUNK = 24


def open_menu(comp, r, par):
	names, labels = menu_of(r)
	if not names:
		r.par.Pressed = False
		return
	cur = par.eval()
	at = names.index(cur) if cur in names else -1
	if len(names) <= LONG:
		pop_options(r, par, names, labels, at)
		return
	n = (len(names) + CHUNK - 1) // CHUNK            # tramos: 'Arial ... Bahnschrift'
	parts = ['%s ... %s' % (labels[i * CHUNK][:22], labels[min(len(labels), (i + 1) * CHUNK) - 1][:22])
			 for i in range(n)]

	def pick(info):
		i = info.get('index')
		if i is None and info.get('item') in parts:
			i = parts.index(info['item'])
		r.par.Pressed = False
		if i is None or not 0 <= i < n:
			return
		a, b = i * CHUNK, (i + 1) * CHUNK
		# dos frames después: al elegir, este mismo menú se está cerrando
		run('args[0](*args[1:])', pop_options, r, par, names[a:b], labels[a:b], at - a if a <= at < b else -1,
			delayFrames=2)

	op.TDResources.PopMenu.Open(items=parts, callback=pick, checkedItems=[parts[at // CHUNK]] if at >= 0 else [])


def pop_options(r, par, names, labels, at):
	def pick(info):
		i = info.get('index')
		if i is None and info.get('item') in labels:
			i = labels.index(info['item'])
		if i is not None and 0 <= i < len(names):
			write(par, names[i])
		if r.valid:
			r.par.Pressed = False

	op.TDResources.PopMenu.Open(items=labels, callback=pick, checkedItems=[labels[at]] if at >= 0 else [])


# ---- learn
def learn_scope(comp):
	"""COMPs con parámetros propios bajo el padre del módulo (no el propio módulo)."""
	out = []
	consoles = [o.path for o in comp.parent().findChildren(type=COMP, depth=None, tags=['consoleCTRL'])]
	consoles.append(comp.path)
	for o in comp.parent().findChildren(type=COMP, depth=None):
		if any(o.path == p or o.path.startswith(p + '/') for p in consoles):
			continue                                 # esta consola y otras (sus filas tienen pars propios)
		if o.customPars:
			out.append(o.path)
	return out


def set_learn(comp, on):
	s = state(comp)
	s.pop('lastpar', None)
	w = comp.op('learn_watch')                      # su active sigue a Learn por expresión
	s['undosig'] = undo_sig()                        # lo que ya estaba en la lista de deshacer no cuenta como gesto
	if on:
		w.par.op = ' '.join(learn_scope(comp))
		status(comp, 'Learn: move a parameter of any module')
	else:
		w.par.op = ''                                # sin rutas del proyecto guardadas en el módulo
		status(comp, '')


def on_par(comp, par):
	"""Desde learn_watch: un parámetro movido a mano mientras Learn está activo."""
	if not comp.par.Learn.eval() or par.readOnly or par.mode != ParMode.CONSTANT:
		return
	if par.owner.path == comp.path or par.owner.path.startswith(comp.path + '/'):
		return
	if kind(par) is None:
		status(comp, 'type not supported yet: %s.%s' % (par.owner.name, par.name))
		return
	s = state(comp)
	who = (par.owner.path, par.name)
	lp = s.get('lastpar')
	if lp is not None and lp[0] != who and absTime.frame - lp[1] <= 30 and kind(par) != 'pulse':
		return                                       # consecuencia de lo que se acaba de tocar (midiCTRL #309)
	if kind(par) != 'pulse' and not user_change(comp, par, who):
		return                                       # lo cambió un módulo por código, no el autor
	s['lastpar'] = (who, absTime.frame)
	add_ctl(comp, par)


def user_change(comp, par, who):
	"""¿Cambio a mano? Deja 'Parameter Change: <label>' en la lista de deshacer de TD (midiCTRL #310). TD guarda mal
	los caracteres que no son ASCII ('·' llega como dos letras): se comparan sin ellos. Reset, pegar y soltar no llevan el
	nombre: valen si la entrada es nueva (no la que ya había al encender Learn ni la que usó otro parámetro)."""
	try:
		if not ui.undo.globalState:
			return True
		st = ui.undo.undoStack
	except Exception:
		return True
	if not st:
		return False
	pre = 'Parameter Change: '
	if st[0].startswith(pre):
		return plain(st[0][len(pre):]) == plain(par.label)
	if st[0] not in HAND:
		return False
	s = state(comp)
	sig = undo_sig()
	if sig == s.get('undosig') and s.get('undowho') != who:
		return False
	s['undosig'], s['undowho'] = sig, who
	return True


HAND = ('Parameter Change', 'Reset Parameter', 'Paste Parameter', 'Drop Parameter', 'Drop Parameter(s)',
		'Drop Script Parameter')


def plain(t):
	return re.sub(r'[^ -~]+', '', t).strip()


def undo_sig():
	try:
		st = ui.undo.undoStack
		return (len(st), tuple(st[:3]))
	except Exception:
		return None


# ---- ventana (el Window COMP solo apunta a ui mientras está abierta)
def open_window(comp):
	w = comp.op('win')
	w.par.winclose.pulse()                           # tamaño nuevo: cerrar y abrir (videoOUT #401)
	w.par.winop = 'ui'
	run("args[0].par.winopen.pulse()", w, delayFrames=3)


def close_window(comp):
	w = comp.op('win')
	w.par.winclose.pulse()
	run("args[0].par.winop = ''", w, delayFrames=2)


def check(comp):
	"""Red de seguridad (Frame Start, cada 15 frames): bloques añadidos con el + de la secuencia no avisan."""
	s = state(comp)
	w = comp.op('win')
	if w.par.winop.val and not w.isOpen and s.get('winseen'):
		w.par.winop = ''                             # cerrada desde fuera (Esc, la X)
	s['winseen'] = w.isOpen
	if s.get('nb') != comp.seq.Ctl.numBlocks:
		schedule(comp)
	if comp.par.Learn.eval():
		# Learn ya encendido al abrir / soltar el módulo (list_exec no lo vio) y módulos añadidos durante el Learn
		w = comp.op('learn_watch')
		# contador propio: el frame del timeline y absTime.frame no tienen por qué coincidir nunca en un múltiplo
		s['nscope'] = s.get('nscope', 0) + 1
		if not w.par.op.val or s['nscope'] % 4 == 0:
			scope = ' '.join(learn_scope(comp))
			if w.par.op.val != scope:
				w.par.op = scope
				w.cook(force=True)                   # no avisa de cambios anteriores a su primer cook (#315)
			if not comp.par.Learnstatus.eval():
				status(comp, 'Learn: move a parameter of any module')
'''
text_dat('util', -600, 300, UTIL)

LIST_EXEC = '''# list_exec: pars del propio consoleCTRL → rebuild / Learn / pulsos
def u():
	return op('util').module

def onValueChange(par, prev):
	comp = me.parent()
	n = par.name
	if n == 'Learn':
		u().set_learn(comp, par.eval())
	elif n.startswith('Ctl') or n in ('Title', 'Width', 'Scale'):
		u().schedule(comp)
	return

def onPulse(par):
	comp = me.parent()
	n = par.name
	if n == 'Clearall':
		u().clear_all(comp)
	elif n == 'Openviewer':
		u().open_window(comp)
	elif n == 'Closeviewer':
		u().close_window(comp)
	elif par.sequenceBlock is not None:
		u().on_block_pulse(comp, par)
	return
'''
le = make(parameterexecuteDAT, 'list_exec', -600, 150)
le.text = LIST_EXEC
setpar(le, 'op', '..')
setpar(le, 'pars', '*')
setpar(le, 'custom', True)
setpar(le, 'builtin', False)
setpar(le, 'valuechange', True)
setpar(le, 'onpulse', True)
setpar(le, 'active', True)

LEARN_WATCH = '''# learn_watch: pars de los módulos del proyecto (activo solo con Learn On)
def onValueChange(par, prev):
	op('util').module.on_par(me.parent(), par)
	return

def onPulse(par):
	op('util').module.on_par(me.parent(), par)
	return
'''
lw = make(parameterexecuteDAT, 'learn_watch', -600, 0)
lw.text = LEARN_WATCH
setpar(lw, 'pars', '*')                         # vacío = no vigila ningún par
setpar(lw, 'custom', True)
setpar(lw, 'builtin', False)
setpar(lw, 'valuechange', True)
setpar(lw, 'onpulse', True)
lw.par.active.expr = 'parent().par.Learn'
lw.par.active.mode = ParMode.EXPRESSION
if not comp.par.Learn.eval():
	setpar(lw, 'op', '')

PANEL_EXEC = '''# panel_exec: clics y arrastres en las filas de ui (y sus hijos: util.row_of sube hasta la fila)
# Al reconstruir la interfaz las filas se destruyen y llegan avisos de paneles que ya no existen: se ignoran.
def _get(panelValue):
	try:
		return panelValue.name, panelValue.owner
	except Exception:
		return None, None

def onOffToOn(panelValue):
	n, o = _get(panelValue)
	if n == 'lselect':
		op('util').module.on_press(me.parent(), o)
	return

def whileOn(panelValue):
	return

def onOnToOff(panelValue):
	n, o = _get(panelValue)
	if n == 'lselect':
		op('util').module.on_release(me.parent(), o)
	return

def whileOff(panelValue):
	return

def onValueChange(panelValue, prev):
	n, o = _get(panelValue)
	if n == 'u':
		op('util').module.on_drag(me.parent(), o)
	return
'''
pe = make(panelexecuteDAT, 'panel_exec', -600, -150)
pe.text = PANEL_EXEC
setpar(pe, 'panelvalue', '*')
setpar(pe, 'offtoon', True)
setpar(pe, 'ontooff', True)
setpar(pe, 'valuechange', True)
setpar(pe, 'whileon', False)
setpar(pe, 'whileoff', False)
setpar(pe, 'active', True)

START = '''# start: reconstruye la interfaz al abrir el proyecto o al soltar el .tox; red de seguridad de la lista
def onStart():
	op('util').module.schedule(me.parent())
	return

def onCreate():
	op('util').module.schedule(me.parent())
	return

def onFrameStart(frame):
	if frame % 15 == 0:
		op('util').module.check(me.parent())
	return
'''
st = make(executeDAT, 'start', -600, -300)
st.text = START
setpar(st, 'start', True)
setpar(st, 'create', True)
setpar(st, 'framestart', True)
setpar(st, 'active', True)

# ---------------------------------------------------------------------------
# 3. ui, salida y tile
# ---------------------------------------------------------------------------
ui = make(containerCOMP, 'ui', -300, 150)
setpar(ui, 'align', 'verttb')
setpar(ui, 'bgalpha', 1)
for ch, v in zip('rgb', (0.07, 0.07, 0.07)):
	setpar(ui, 'bgcolor' + ch, v)
setpar(ui, 'pvscrollbar', 'auto')

# Ventana de la consola (el visor flotante de TD no deja interactuar con los paneles). Fase 3: monitor, pantalla
# completa, abrir al arrancar, sin Esc.
win = make(windowCOMP, 'win', -300, 0)
setpar(win, 'winop', '')                         # 'ui' solo mientras está abierta (util.open_window)
win.par.title.expr = "me.parent().par.Title.eval() or 'Console'"
win.par.title.mode = ParMode.EXPRESSION
setpar(win, 'size', 'custom')
for a, b in (('winw', 'w'), ('winh', 'h')):
	p = getattr(win.par, a)
	p.expr = "op('ui').par.%s" % b
	p.mode = ParMode.EXPRESSION
setpar(win, 'borders', True)
setpar(win, 'dpiscaling', 'native')              # si no, con el 125 % de Windows sale más grande (#401)
setpar(win, 'justifyh', 'center')
setpar(win, 'justifyv', 'center')
setpar(win, 'closeescape', True)

vals = make(constantCHOP, 'values', -300, -150)
nv = make(nullCHOP, 'null_values', -125, -150)
nv.inputConnectors[0].connect(vals) if not nv.inputs else None
o1 = make(outCHOP, 'out1', 50, -150)
o1.inputConnectors[0].connect(nv) if not o1.inputs else None

comp.tags.add('consoleCTRL')                    # Learn de otras consolas las salta
comp.par.opviewer = './ui'
setpar(comp, 'nodeview', 'opviewer') if getattr(comp.par, 'nodeview', None) is not None else None

for d in ('build1',):
	b = comp.op(d)
	if b is not None:
		b.nodeX, b.nodeY = -900, 300

comp.op('util').module.rebuild(comp)
print('build1: OK, %d filas' % len(comp.op('ui').children))
