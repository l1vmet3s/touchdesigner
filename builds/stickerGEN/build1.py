# stickerGEN — build1: motor (formas, paletas, textos, modo Random, salida)
# Ejecutar DENTRO del COMP (Text DAT build1 → Run Script). Idempotente; conserva los valores del panel.
#
#   Pegatinas sobre fondo transparente (premultiplicado). Cada pegatina es una instancia de un Rectangle 1 x 1:
#   util.compose (solo al cambiar un par o el lienzo) decide con numpy posición, tamaño, giro, forma, borde,
#   color, tinta y texto de cada una y lo escribe en sticker_chop (una muestra por pegatina, 4 bloques de custom
#   attrib). sticker_mat (GLSL MAT) coloca el quad en px y dibuja en el pixel shader la forma por distancia (SDF),
#   el modificador de borde (Zigzag / Scallop / Wavy) y el texto.
#   Textos: 6 Text TOPs de 640 x 320 (cada uno ajustado a su celda, con '|' = salto de línea) → glsl_textatlas
#   (1280 x 960, 2 x 3 celdas) → un solo sampler en el MAT.
#   Salida: render → cache_out (congelado cuando nada cambia) → null_out → out1.

comp = me.parent()
VERSION = '0.1.0'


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


def make(optype, name, x, y, parent=None):
    base = parent or comp
    o = base.op(name)
    if o is not None and o.OPType != optype.__name__:
        for d in list(o.docked):
            d.dock = None
        o.destroy()
        o = None
    if o is None:
        o = base.create(optype, name)
    o.nodeX, o.nodeY = x, y
    o.viewer = True
    return o


def connect(dst, idx, src):
    ic = dst.inputConnectors[idx]
    if ic.connections and ic.connections[0].owner != src:
        ic.disconnect()
    if not ic.connections:
        ic.connect(src)


# Parámetros: se crean si faltan y se actualizan si existen (sin destruir páginas).
def page(name):
    for x in comp.customPages:
        if x.name == name:
            return x
    return comp.appendCustomPage(name)


def _get(name, create):
    p = getattr(comp.par, name, None)
    if p is not None:
        return p, False
    return create()[0], True


def num(pg, kind, name, label, default, lo, hi, clamp=(True, False)):
    p, new = _get(name, lambda: (pg.appendInt if kind == 'i' else pg.appendFloat)(name, label=label))
    p.label = label
    p.default = default
    p.min = p.normMin = lo
    p.max = p.normMax = hi
    p.clampMin, p.clampMax = clamp
    if new:
        p.val = default
    return p


def menu(pg, name, label, names, labels, default):
    p, new = _get(name, lambda: pg.appendMenu(name, label=label))
    p.label = label
    p.menuNames, p.menuLabels = names, labels
    p.default = default
    if new or str(p.eval()) not in names:
        p.val = default
    return p


def strmenu(pg, name, label, default):
    p, new = _get(name, lambda: pg.appendStrMenu(name, label=label))
    p.label = label
    p.default = default
    if new:
        p.val = default
    return p


def toggle(pg, name, label, default):
    p, new = _get(name, lambda: pg.appendToggle(name, label=label))
    p.label = label
    p.default = default
    if new:
        p.val = default
    return p


def text(pg, name, label, default):
    p, new = _get(name, lambda: pg.appendStr(name, label=label))
    p.label = label
    p.default = default
    if new:
        p.val = default
    return p


def ro_text(pg, name, label, val):
    p = text(pg, name, label, val)
    p.readOnly = False
    p.val = val
    p.readOnly = True
    return p


def pulse(pg, name, label):
    p, new = _get(name, lambda: pg.appendPulse(name, label=label))
    p.label = label
    return p


def color(pg, name, label, vals):
    """RGB (3 valores) o RGBA (4)."""
    p0 = getattr(comp.par, name + 'r', None)
    new = p0 is None
    if new:
        ps = (pg.appendRGBA if len(vals) == 4 else pg.appendRGB)(name, label=label)
    else:
        ps = list(p0.tuplet)
        ps[0].label = label
    for p, v in zip(ps, vals):
        p.default = v
        if new:
            p.val = v
    return ps[0]


def size2(pg, name, label, vals):
    p0 = getattr(comp.par, name + '1', None)
    new = p0 is None
    ps = pg.appendInt(name, label=label, size=2) if new else list(p0.tuplet)
    for sp, v in zip(ps, vals):
        sp.default = v
        sp.min = sp.normMin = 16
        sp.normMax = 1920
        sp.clampMin = True
        if new:
            sp.val = v
    return ps[0]


def section(p):
    try:
        p.startSection = True
    except Exception:
        pass


def sort_page(pg, names):
    try:
        pg.sort(*[n for n in names if getattr(comp.par, n, None) is not None or getattr(comp.par, n + 'r', None) is not None or getattr(comp.par, n + '1', None) is not None])
    except Exception as e:
        print('build1: AVISO, no pude ordenar {}: {}'.format(pg.name, e))


SHAPES = ['ellipse', 'circle', 'rrect', 'pill', 'ticket', 'stamp', 'half', 'tri', 'diamond', 'heart', 'bubble',
          'arrow', 'burst', 'cross', 'ribbon', 'blob']
SHAPE_LABELS = ['Oval', 'Circle', 'Rounded Rect', 'Pill', 'Ticket', 'Stamp', 'Half Circle', 'Triangle', 'Diamond',
                'Heart', 'Speech Bubble', 'Arrow', 'Burst', 'Cross', 'Ribbon', 'Blob']
SETS = (['pick', 'all', 'badges', 'tickets', 'speech', 'burst', 'geometric'],
        ['Load set…', 'All', 'Badges', 'Tickets', 'Speech', 'Burst', 'Geometric'])
PAL_NAMES = ['somehow', 'amnesty', 'bakery', 'market', 'neon', 'purpose', 'trawelt', 'disco']
PAL_LABELS = ['Somehow', 'Amnesty', 'Bakery', 'Market', 'Neon', 'Purpose', 'Trawelt', 'Disco']
DEFAULT_TEXTS = ['SOMEHOW THINGS WILL WORK OUT', 'YEAR OF THE HORSE', 'THANKS FOR HAVING US!', 'FRESH BAKED GOODS',
                 'BREAD LOVER', 'HOT DROPS']

# ---------------------------------------------------------------------------
# 1. Parámetros
# ---------------------------------------------------------------------------
pg = page('Shapes')
menu(pg, 'Shapeset', 'Shape Set', SETS[0], SETS[1], 'pick')
pulse(pg, 'Shrand', 'Randomize Shapes')
for nm, lb in zip(SHAPES, SHAPE_LABELS):
    p = toggle(pg, 'Sh' + nm, lb, True)
    if nm == SHAPES[0]:
        section(p)
p = menu(pg, 'Edge', 'Edge', ['none', 'zigzag', 'scallop', 'wavy'], ['None', 'Zigzag', 'Scallop', 'Wavy'], 'none')
section(p)
num(pg, 'f', 'Edgesize', 'Edge Tooth Size (× short side)', 0.14, 0.05, 0.8)
num(pg, 'f', 'Edgedepth', 'Edge Depth (× tooth)', 0.50, 0.0, 1.0)
num(pg, 'f', 'Edgechance', 'Edge Chance', 1.0, 0.0, 1.0)
num(pg, 'f', 'Burstdepth', 'Burst Depth', 0.55, 0.0, 1.0)
sort_page(pg, ['Shapeset', 'Shrand'] + ['Sh' + n for n in SHAPES] + ['Edge', 'Edgesize', 'Edgedepth', 'Edgechance', 'Burstdepth'])

pg = page('Palette')
menu(pg, 'Palette', 'Palette', ['pick'] + PAL_NAMES, ['Load palette…'] + PAL_LABELS, 'pick')
pulse(pg, 'Palprev', 'Prev')
pulse(pg, 'Palnext', 'Next')
p = num(pg, 'i', 'Ncolors', 'Colors Used', 5, 1, 8, (True, True))
for k in range(1, 9):
    color(pg, 'Color%d' % k, 'Color %d' % k, (0.5, 0.5, 0.5))
p = menu(pg, 'Inkmode', 'Ink', ['auto', 'black', 'white', 'custom'], ['Auto (contrast)', 'Black', 'White', 'Custom'], 'auto')
section(p)
color(pg, 'Inkcolor', 'Ink Color', (0.04, 0.04, 0.04))
sort_page(pg, ['Palette', 'Palprev', 'Palnext', 'Ncolors'] + ['Color%d' % k for k in range(1, 9)] + ['Inkmode', 'Inkcolor'])

pg = page('Text')
for k in range(1, 7):
    p = text(pg, 'Text%d' % k, 'Text %d (| = line break)' % k, DEFAULT_TEXTS[k - 1])
    toggle(pg, 'Text%don' % k, 'Text %d On' % k, k <= 4)
p = num(pg, 'f', 'Textchance', 'Text Chance', 0.8, 0.0, 1.0)
section(p)
toggle(pg, 'Autowrap', 'Auto Wrap Long Texts', True)
menu(pg, 'Case', 'Case', ['upper', 'astyped', 'lower'], ['UPPERCASE', 'As Typed', 'lowercase'], 'upper')
strmenu(pg, 'Font', 'Font', 'Arial')
strmenu(pg, 'Typeface', 'Style', 'Bold')
num(pg, 'f', 'Textwidth', 'Text Width (× sticker)', 0.80, 0.2, 1.0)
num(pg, 'f', 'Textheight', 'Text Height (× sticker)', 0.60, 0.1, 1.0)
sort_page(pg, sum([['Text%d' % k, 'Text%don' % k] for k in range(1, 7)], []) +
          ['Textchance', 'Autowrap', 'Case', 'Font', 'Typeface', 'Textwidth', 'Textheight'])

pg = page('Paint')
menu(pg, 'Mode', 'Mode', ['random'], ['Random'], 'random')
num(pg, 'i', 'Count', 'Count', 40, 1, 512, (True, True))
num(pg, 'i', 'Seed', 'Seed', 1, 0, 9999, (True, False))
pulse(pg, 'Reroll', 'Reroll')
p = num(pg, 'f', 'Sizemin', 'Size Min (× short side)', 0.12, 0.02, 0.8)
section(p)
num(pg, 'f', 'Sizemax', 'Size Max (× short side)', 0.28, 0.02, 0.8)
num(pg, 'f', 'Aspectmin', 'Aspect Min (w / h)', 0.7, 0.3, 3.0)
num(pg, 'f', 'Aspectmax', 'Aspect Max (w / h)', 1.5, 0.3, 3.0)
p = num(pg, 'f', 'Rotmax', 'Rotation Range (± °)', 25.0, 0.0, 180.0, (True, True))
section(p)
num(pg, 'f', 'Rotsnap', 'Rotation Snap (°, 0 = free)', 0.0, 0.0, 90.0)
num(pg, 'f', 'Margin', 'Margin (× short side, − = spill)', 0.02, -0.3, 0.5, (False, False))
menu(pg, 'Order', 'Overlap Order', ['random', 'smallontop', 'largeontop'], ['As Generated', 'Small on Top', 'Large on Top'], 'random')
p = ro_text(pg, 'Status', 'Status', '')
section(p)
sort_page(pg, ['Mode', 'Count', 'Seed', 'Reroll', 'Sizemin', 'Sizemax', 'Aspectmin', 'Aspectmax', 'Rotmax', 'Rotsnap',
               'Margin', 'Order', 'Status'])

pg = page('Output')
menu(pg, 'Outres', 'Output Resolution', ['project', 'custom'], ['Project', 'Custom'], 'project')
p = size2(pg, 'Outsize', 'Custom Size', (1280, 720))
for sub in p.tuplet:
    sub.enableExpr = "me.par.Outres == 'custom'"
p = color(pg, 'Background', 'Background (alpha 0 = transparent)', (0.0, 0.0, 0.0, 0.0))
section(p)
sort_page(pg, ['Outres', 'Outsize', 'Background'])

pg = page('About')
ro_text(pg, 'Version', 'Version', VERSION)
ro_text(pg, 'Module', 'Module', 'stickerGEN · Módulo 66 · GEN')
ro_text(pg, 'Docs', 'Docs', 'docs/modulos/stickerGEN_documentacion.md')
ORDER = ['Shapes', 'Palette', 'Text', 'Paint', 'Output', 'About']
for x in list(comp.customPages):
    if not x.pars:
        x.destroy()
try:
    comp.sortCustomPages(*[n for n in ORDER if n in [x.name for x in comp.customPages]])
except Exception as e:
    print('build1: AVISO, no pude ordenar páginas:', e)
print('build1: parámetros OK')

# ---------------------------------------------------------------------------
# 2. util
# ---------------------------------------------------------------------------
UTIL = '''# util de stickerGEN: pegatinas (forma, borde, color, tinta, texto) → instancias.
# DATA[comp.path] = arrays por pegatina que lee sticker_chop (Script CHOP) al forzar su cook tras compose.
import math

import numpy as np

SHAPES = %SHAPES%
UNIT = ('circle', 'cross', 'burst', 'heart')                       # aspecto 1
EDGEABLE = ('ellipse', 'circle', 'rrect', 'pill', 'ticket', 'half', 'diamond')
SET_LIST = {
    'all': SHAPES,
    'badges': ['ellipse', 'circle', 'rrect', 'pill', 'stamp', 'burst'],
    'tickets': ['ticket', 'stamp', 'rrect', 'half', 'ribbon'],
    'speech': ['bubble', 'blob', 'ellipse', 'pill', 'heart', 'arrow'],
    'burst': ['burst', 'ellipse', 'cross'],
    'geometric': ['circle', 'rrect', 'tri', 'diamond', 'cross', 'half'],
}
PALETTES = {
    'somehow': ['ff4113', '7ccaff', 'fde8e6', '5e00a0', 'ff85e0'],
    'amnesty': ['ffe600', 'e8182b', '22a58f', 'f08a1c', 'a98fd0', '2fa84f', '1fa8e0', 'f4ecd0'],
    'bakery': ['ff4b26', '18a65a', 'f3ecc4', 'ffe83a', 'b87440', 'ff8fa6', 'ffffff'],
    'market': ['93d38e', 'e1f5a0', '5a32f0', 'ff4f2a', 'c13cf2', '8a8a1f', 'f0ff3a', 'a8d0d6'],
    'neon': ['f2ff3a', 'ff3df0', '2effff', 'ff9a2e', '8a2eff'],
    'purpose': ['ff2d6f', 'ff7a1a', '7be0d4', 'f4ee3a', '9fe86a'],
    'trawelt': ['9b7fd0', '6bc54a', '4d88ff', 'e6b320', 'cdb87a', 'e0861a', '2fa04f'],
    'disco': ['7ccc5a', '8b6fe0', 'f08aa8', 'f4b820', '6bb5e8', 'b8742e'],
}
CHANS = [['cx', 'cy', 'sw', 'sh'], ['rot', 'shp', 'edg', 'nt'], ['fr', 'fg', 'fb', 'fa'], ['ir', 'ig', 'ib', 'tc']]
TBOX = {'ellipse': (0.72, 0.72), 'circle': (0.74, 0.74), 'rrect': (0.92, 0.92), 'pill': (0.84, 0.84),
        'ticket': (0.80, 0.92), 'stamp': (0.84, 0.84), 'half': (0.72, 0.56), 'tri': (0.56, 0.46),
        'diamond': (0.52, 0.52), 'heart': (0.62, 0.52), 'bubble': (0.74, 0.60), 'arrow': (0.78, 0.42),
        'burst': (0.62, 0.62), 'cross': (0.92, 0.34), 'ribbon': (0.74, 0.88), 'blob': (0.80, 0.74)}   # = TextBox del shader
DATA = {}                # comp.path → dict de arrays
MEAS = {}                  # (fuente, estilo, texto) → (ancho, alto) a MSIZE px
MSIZE = 200.0
CELLW, CELLH = 640, 320    # celda de cada texto en el atlas (2 columnas x 3 filas = 1280 x 960)
NL = chr(10)


def pv(comp, name, default):
    p = getattr(comp.par, name, None)
    return p.eval() if p is not None else default


def set_ro(comp, name, val):
    p = getattr(comp.par, name, None)
    if p is None or p.eval() == val:
        return
    p.readOnly = False
    p.val = val
    p.readOnly = True


def canvas(comp):
    if pv(comp, 'Outres', 'project') == 'custom':
        return max(16, int(comp.par.Outsize1.eval())), max(16, int(comp.par.Outsize2.eval()))
    win = op('/perform')
    c = win.par.winop.eval() if win is not None else None
    if c is not None and hasattr(c.par, 'w'):
        return max(16, int(c.par.w.eval())), max(16, int(c.par.h.eval()))
    return 1280, 720


def hex_rgb(h):
    return [int(h[i:i + 2], 16) / 255.0 for i in (0, 2, 4)]


def load_palette(comp, name):
    cols = PALETTES.get(name)
    if not cols:
        return
    for k in range(8):
        r, g, b = hex_rgb(cols[k % len(cols)])
        comp.par['Color%dr' % (k + 1)] = r
        comp.par['Color%dg' % (k + 1)] = g
        comp.par['Color%db' % (k + 1)] = b
    comp.par.Ncolors = len(cols)
    comp.store('st_pal', name)


def step_palette(comp, d):
    names = list(PALETTES)
    cur = comp.fetch('st_pal', names[0], search=False)
    i = (names.index(cur) + d) % len(names) if cur in names else 0
    load_palette(comp, names[i])


def load_shapes(comp, key):
    on = SET_LIST.get(key)
    if on is None:
        return
    for s in SHAPES:
        comp.par['Sh' + s] = s in on


def randomize_shapes(comp):
    r = np.random.default_rng()
    k = int(r.integers(2, 7))
    pick = set(r.choice(SHAPES, size=k, replace=False))
    for s in SHAPES:
        comp.par['Sh' + s] = s in pick


# --- textos -----------------------------------------------------------------
def wrap(s, nl):
    """Reparte las palabras en nl líneas de largo parecido."""
    words = s.split()
    if nl <= 1 or len(words) <= 1:
        return s
    nl = min(nl, len(words))
    target = len(s) / float(nl)
    lines, cur = [], ''
    for i, w in enumerate(words):
        left = len(words) - i
        need = nl - len(lines) - 1
        if cur and (len(cur) + 1 + len(w) > target * 1.12 or left <= need) and len(lines) < nl - 1:
            lines.append(cur)
            cur = w
        else:
            cur = (cur + ' ' + w) if cur else w
    lines.append(cur)
    return NL.join(lines)


def prep_text(comp, s):
    s = (s or '').strip()
    cs = pv(comp, 'Case', 'upper')
    s = s.upper() if cs == 'upper' else s.lower() if cs == 'lower' else s
    if not s:
        return ''
    if '|' in s:
        return NL.join(x.strip() for x in s.split('|'))
    if pv(comp, 'Autowrap', True):
        n = len(s)
        s = wrap(s, 1 if n <= 10 else 2 if n <= 22 else 3)
    return s


def measure(comp, s):
    fk = (str(pv(comp, 'Font', '')), str(pv(comp, 'Typeface', '')), s)
    r = MEAS.get(fk)
    if r is None:
        if len(MEAS) > 5000:
            MEAS.clear()
        sz = comp.op('metrics_t').evalTextSize(s)
        r = MEAS[fk] = (float(sz[0]), float(sz[1]))
    return r


def text_bank(comp):
    """Pone cada Text TOP a su tamaño de ajuste y devuelve [(ancho, alto de tinta en px de celda) o None] por texto."""
    out = []
    st = comp.op('state')
    for k in range(6):
        t = comp.op('text_%d' % k)
        s = prep_text(comp, pv(comp, 'Text%d' % (k + 1), '')) if pv(comp, 'Text%don' % (k + 1), False) else ''
        if t.par.text.eval() != s:
            t.par.text = s
        if not s:
            out.append(None)
            wh = (0.0, 0.0)
        else:
            w200, h200 = measure(comp, s)
            f = min(0.90 * CELLW / max(w200, 1.0), 0.90 * CELLH / max(h200, 1.0)) * MSIZE
            f = min(f, 0.45 * CELLH)
            t.par.fontsizex = f
            wh = (w200 * f / MSIZE, h200 * f / MSIZE)
            out.append(wh)
        if st is not None:
            for nm, v in (('tw%d' % k, wh[0]), ('th%d' % k, wh[1])):
                p = getattr(st.par, 'const%dvalue' % (CH_STATE.index(nm)))
                if p.eval() != v:
                    p.val = v
    return out


CH_STATE = ['stickers', 'withtext'] + ['tw%d' % k for k in range(6)] + ['th%d' % k for k in range(6)]


# --- pegatinas --------------------------------------------------------------
def perimeter(a, b):
    h = 3.0 * (a + b) - np.sqrt((3.0 * a + b) * (a + 3.0 * b))
    return math.pi * h


def compose(comp):
    W, H = canvas(comp)
    short = float(min(W, H))
    n = int(pv(comp, 'Count', 40))
    rng = np.random.default_rng(int(pv(comp, 'Seed', 1)) * 7919 + 13)
    shapes = [s for s in SHAPES if pv(comp, 'Sh' + s, True)] or ['circle']
    bank = text_bank(comp)
    rows = [k for k in range(6) if bank[k] is not None]
    # forma, tamaño, aspecto
    sidx = rng.integers(0, len(shapes), n)
    shp = np.array([SHAPES.index(shapes[i]) for i in sidx], dtype=np.float32)
    names = [shapes[i] for i in sidx]
    smin, smax = float(pv(comp, 'Sizemin', 0.12)), float(pv(comp, 'Sizemax', 0.28))
    size = rng.uniform(min(smin, smax), max(smin, smax), n) * short
    amin, amax = float(pv(comp, 'Aspectmin', 0.7)), float(pv(comp, 'Aspectmax', 1.5))
    asp = np.exp(rng.uniform(math.log(max(min(amin, amax), 0.05)), math.log(max(amin, amax)), n))
    has_text = (rng.random(n) < float(pv(comp, 'Textchance', 0.8))) if rows else np.zeros(n, bool)
    trow = np.full(n, -1, int)
    if rows:
        trow[has_text] = np.array(rows)[rng.integers(0, len(rows), int(has_text.sum()))]
    jit = rng.uniform(0.9, 1.25, n)
    for i in range(n):
        if names[i] in UNIT:
            asp[i] = 1.0
        elif trow[i] >= 0:                                              # el texto manda en el aspecto
            wk, hk = bank[trow[i]]
            wf, hf = TBOX.get(names[i], (0.9, 0.9))
            asp[i] = min(max(0.75 * (hf / wf) * (wk / max(hk, 1.0)) * jit[i], 1.0), 3.4)
    w = size * np.sqrt(asp)
    h = size / np.sqrt(asp)
    # posición, giro
    mg = float(pv(comp, 'Margin', 0.02)) * short
    cx = rng.uniform(mg, max(W - mg, mg + 1.0), n)
    cy = rng.uniform(mg, max(H - mg, mg + 1.0), n)
    rmax = float(pv(comp, 'Rotmax', 25.0))
    rot = rng.uniform(-rmax, rmax, n)
    snap = float(pv(comp, 'Rotsnap', 0.0))
    if snap > 0.0:
        rot = np.round(rot / snap) * snap
    rot = np.radians(rot)
    # borde
    etype = ['none', 'zigzag', 'scallop', 'wavy'].index(pv(comp, 'Edge', 'none'))
    ech = rng.random(n) < float(pv(comp, 'Edgechance', 1.0))
    edg = np.zeros(n, np.float32)
    per = perimeter(w / 2.0, h / 2.0)
    tooth = np.maximum(float(pv(comp, 'Edgesize', 0.14)) * np.minimum(w, h), 4.0)
    nt = np.clip(np.round(per / tooth), 6, 120).astype(np.float32)
    for i in range(n):
        if etype and ech[i] and names[i] in EDGEABLE:
            edg[i] = etype
    # color
    nc = int(pv(comp, 'Ncolors', 5))
    pal = np.array([[pv(comp, 'Color%dr' % k, 0.5), pv(comp, 'Color%dg' % k, 0.5), pv(comp, 'Color%db' % k, 0.5)]
                    for k in range(1, nc + 1)], np.float32)
    ci = rng.integers(0, nc, n)
    if nc > 1:
        for i in range(1, n):
            if ci[i] == ci[i - 1]:
                ci[i] = (ci[i] + 1 + int(rng.integers(0, nc - 1))) % nc
    fill = pal[ci]
    im = pv(comp, 'Inkmode', 'auto')
    if im == 'black':
        ink = np.tile(np.array([0.04, 0.04, 0.04], np.float32), (n, 1))
    elif im == 'white':
        ink = np.tile(np.array([0.97, 0.97, 0.94], np.float32), (n, 1))
    elif im == 'custom':
        ink = np.tile(np.array([pv(comp, 'Inkcolorr', 0.04), pv(comp, 'Inkcolorg', 0.04), pv(comp, 'Inkcolorb', 0.04)], np.float32), (n, 1))
    else:
        lum = fill @ np.array([0.2126, 0.7152, 0.0722], np.float32)
        ink = np.where((lum > 0.45)[:, None], np.array([0.04, 0.04, 0.04], np.float32), np.array([0.97, 0.97, 0.94], np.float32))
    var = rng.random(n) * 0.99
    tc = (trow + 1).astype(np.float64) + var
    # orden de dibujo
    order = np.arange(n)
    od = pv(comp, 'Order', 'random')
    if od == 'smallontop':
        order = np.argsort(-size, kind='stable')
    elif od == 'largeontop':
        order = np.argsort(size, kind='stable')
    cols = {'cx': cx, 'cy': cy, 'sw': w, 'sh': h, 'rot': rot, 'shp': shp, 'edg': edg, 'nt': nt,
            'fr': fill[:, 0], 'fg': fill[:, 1], 'fb': fill[:, 2], 'fa': np.ones(n),
            'ir': ink[:, 0], 'ig': ink[:, 1], 'ib': ink[:, 2], 'tc': tc}
    DATA[comp.path] = {k: np.ascontiguousarray(v[order], np.float32) for k, v in cols.items()}
    # estado y uniforms
    st = comp.op('state')
    if st is not None:
        for nm, v in (('stickers', n), ('withtext', int((trow >= 0).sum()))):
            p = getattr(st.par, 'const%dvalue' % CH_STATE.index(nm))
            if p.eval() != v:
                p.val = v
    sc = comp.op('sticker_chop')
    if sc is not None:
        sc.cook(force=True)
    set_ro(comp, 'Status', '%d stickers · %d with text · %d shapes' % (n, int((trow >= 0).sum()), len(shapes)))
    comp.store('sg_key', watch_key(comp))
    wake(comp)


def fill(scriptOp):
    """onCook de sticker_chop: una muestra por pegatina."""
    comp = scriptOp.parent()
    a = DATA.get(comp.path)
    scriptOp.clear()
    scriptOp.isTimeSlice = False
    if a is None:
        scriptOp.numSamples = 1
        for blk in CHANS:
            for ch in blk:
                scriptOp.appendChan(ch)
        return
    scriptOp.numSamples = len(a['cx'])
    for blk in CHANS:
        for ch in blk:
            scriptOp.appendChan(ch).copyNumpyArray(a[ch])


def moving(comp):
    return False


def wake(comp, frames=4):
    """Render en vivo unos frames (los uniforms del GLSL MAT se evalúan una vez por frame) y luego congelado."""
    c = comp.op('cache_out')
    if c is not None and not c.par.active.eval():
        c.par.active = True
    cur = comp.fetch('sg_live', None, search=False)
    comp.store('sg_live', max(cur or 0, absTime.frame + frames))


def watch_key(comp):
    return (canvas(comp),)


def tick(comp):
    if comp.fetch('sg_key', None, search=False) != watch_key(comp) or comp.path not in DATA:
        compose(comp)
    live = comp.fetch('sg_live', None, search=False)
    c = comp.op('cache_out')
    if moving(comp):
        if c is not None and not c.par.active.eval():
            c.par.active = True
    elif live is not None and absTime.frame >= live and c is not None:
        if c.par.active.eval():
            c.cook(force=True)
            c.par.active = False
        comp.unstore('sg_live')


def init(comp):
    MEAS.clear()
    compose(comp)
'''
UTIL = UTIL.replace('%SHAPES%', repr(SHAPES))
ut = make(textDAT, 'util', 0, 600)
ut.par.language = 'python'
ut.text = UTIL
U = "op('util').module."

# ---------------------------------------------------------------------------
# 3. Atlas de textos: 6 Text TOPs (640 x 320) + metrics → glsl_textatlas (1280 x 960)
# ---------------------------------------------------------------------------
mt = make(textTOP, 'metrics_t', 0, 150)                # solo para medir (evalTextSize a 200 px); no se procesa
setpar(mt, 'text', '')
setpar(mt, 'outputresolution', 'custom')
setpar(mt, 'resolutionw', 16)
setpar(mt, 'resolutionh', 16)
setpar(mt, 'fontsizexunit', 'pixels')
setpar(mt, 'fontsizex', 200)
setpar(mt, 'keepfontratio', True)
setexpr(mt, 'font', 'parent().par.Font')
if getattr(mt.par, 'typeface', None) is not None:
    setexpr(mt, 'typeface', 'parent().par.Typeface')

for k in range(6):
    t = make(textTOP, 'text_%d' % k, 175 + k * 0, 0 - k * 125 + 300)
    setpar(t, 'text', '')
    setpar(t, 'outputresolution', 'custom')
    setpar(t, 'resolutionw', 640)
    setpar(t, 'resolutionh', 320)
    setpar(t, 'fontsizexunit', 'pixels')
    setpar(t, 'fontsizex', 60)
    setpar(t, 'keepfontratio', True)
    setpar(t, 'fontautosize', 'nofit')
    setpar(t, 'alignx', 'center')
    setpar(t, 'aligny', 'center')
    setpar(t, 'wordwrap', False)
    setpar(t, 'bgalpha', 0)
    setpar(t, 'fontalpha', 1)
    for n_ in ('fontcolorr', 'fontcolorg', 'fontcolorb'):
        setpar(t, n_, 1)
    setpar(t, 'format', 'rgba8fixed')
    setexpr(t, 'font', 'parent().par.Font')
    if getattr(t.par, 'typeface', None) is not None:
        setexpr(t, 'typeface', 'parent().par.Typeface')

ATLAS_PIX = '''// glsl_textatlas: 6 textos de 640 x 320 en una rejilla de 2 columnas x 3 filas (1280 x 960). Celda k: col = k % 2,
// fila desde arriba = k / 2.
out vec4 fragColor;

void main()
{
    ivec2 px = ivec2(gl_FragCoord.xy);
    int col = px.x / 640;
    int rowTop = 2 - px.y / 320;
    int k = rowTop * 2 + col;
    ivec2 lp = ivec2(px.x % 640, px.y % 320);
    vec4 c = vec4(0.0);
    if (k == 0) c = texelFetch(sTD2DInputs[0], lp, 0);
    else if (k == 1) c = texelFetch(sTD2DInputs[1], lp, 0);
    else if (k == 2) c = texelFetch(sTD2DInputs[2], lp, 0);
    else if (k == 3) c = texelFetch(sTD2DInputs[3], lp, 0);
    else if (k == 4) c = texelFetch(sTD2DInputs[4], lp, 0);
    else if (k == 5) c = texelFetch(sTD2DInputs[5], lp, 0);
    fragColor = TDOutputSwizzle(c);
}
'''
ga = make(glslmultiTOP, 'glsl_textatlas', 500, -100)
setpar(ga, 'outputresolution', 'custom')
setpar(ga, 'resolutionw', 1280)
setpar(ga, 'resolutionh', 960)
setpar(ga, 'format', 'rgba8fixed')
for k in range(6):
    connect(ga, k, comp.op('text_%d' % k))
gpd = comp.op('glsl_textatlas_pixel')
if gpd is None:
    gpd = ga.par.pixeldat.eval()
if gpd is not None:
    gpd.text = ATLAS_PIX
    gpd.par.language = 'glsl'
else:
    print('build1: AVISO, no encuentro el DAT de pixel de glsl_textatlas')
for d_ in list(ga.docked):                                  # el shader es de píxel: fuera el dock de compute
    if d_.name.endswith('_compute'):
        d_.destroy()
for d_ in ga.docked:                                        # los DATs acoplados, bajo el TOP y sin pisar nada
    if d_.name.endswith('_pixel'):
        d_.nodeX, d_.nodeY = ga.nodeX - 175, ga.nodeY - 150
    elif d_.name.endswith('_info'):
        d_.nodeX, d_.nodeY = ga.nodeX + 0, ga.nodeY - 150
nt_ = make(nullTOP, 'null_text', 750, -100)
connect(nt_, 0, ga)

# ---------------------------------------------------------------------------
# 4. Instancias: una muestra por pegatina
# ---------------------------------------------------------------------------
gcb = make(textDAT, 'sticker_cb', 350, 450)
gcb.par.language = 'python'
gcb.text = """def onSetupParameters(scriptOp):
    return

def onPulse(par):
    return

def onCook(scriptOp):
    op('util').module.fill(scriptOp)
    return
"""
gc = make(scriptCHOP, 'sticker_chop', 350, 300)
setpar(gc, 'callbacks', gcb.name)
for d in list(gc.docked):
    if d != gcb:
        d.destroy()
ng = make(nullCHOP, 'null_stickers', 525, 300)
connect(ng, 0, gc)

# ---------------------------------------------------------------------------
# 5. Render
# ---------------------------------------------------------------------------
VERT = '''// sticker_mat: un rectángulo 1 x 1 por pegatina, ampliado a la caja + margen, colocado en px y girado.
// Custom attrib 0 = (cx, cy, ancho, alto en px), 1 = (giro, forma, borde, nº de dientes), 2 = relleno RGBA,
// 3 = (tinta RGB, código de texto = (fila + 1) + variación).
uniform vec4 uRes;       // xy = lienzo (px)

out Vertex {
    vec2 loc;
    flat vec2 hs;
    flat vec4 shp;
    flat vec4 fill;
    flat vec4 ink;
} oVert;

void main()
{
    vec3 p = TDPos();
    vec4 a0 = TDInstanceCustomAttrib0();
    vec4 a1 = TDInstanceCustomAttrib1();
    vec4 a2 = TDInstanceCustomAttrib2();
    vec4 a3 = TDInstanceCustomAttrib3();
    vec2 ext = a0.zw * 1.3 + 12.0;
    vec2 loc = p.xy * ext;
    float c = cos(a1.x);
    float s = sin(a1.x);
    vec2 pos = a0.xy + vec2(c * loc.x - s * loc.y, s * loc.x + c * loc.y);
    oVert.loc = loc;
    oVert.hs = a0.zw * 0.5;
    oVert.shp = vec4(a1.yzw, a3.w);
    oVert.fill = a2;
    oVert.ink = a3;
    gl_Position = vec4(pos / uRes.xy * 2.0 - 1.0, 0.0, 1.0);
}
'''
PIX = '''// sticker_mat: forma por distancia (px) + modificador de borde + texto del atlas; salida premultiplicada.
uniform sampler2D sText;
uniform vec4 uEdge;      // x = profundidad del borde (x diente), y = profundidad del Burst (0..1)
uniform vec4 uFit;       // x = ancho del texto (x pegatina), y = alto
uniform vec4 uTxt0;      // (ancho, alto de tinta en px de celda) de los textos 0 y 1
uniform vec4 uTxt1;      // textos 2 y 3
uniform vec4 uTxt2;      // textos 4 y 5

in Vertex {
    vec2 loc;
    flat vec2 hs;
    flat vec4 shp;       // forma, borde, dientes, código de texto
    flat vec4 fill;
    flat vec4 ink;
} iVert;

out vec4 oFragColor;

const float PI = 3.14159265;

float dot2(vec2 v) { return dot(v, v); }
float ndot(vec2 a, vec2 b) { return a.x * b.x - a.y * b.y; }

float sdBox(vec2 p, vec2 b)
{
    vec2 d = abs(p) - b;
    return length(max(d, 0.0)) + min(max(d.x, d.y), 0.0);
}

float sdRBox(vec2 p, vec2 b, float r)
{
    r = min(r, min(b.x, b.y));
    return sdBox(p, b - r) - r;
}

float sdEll(vec2 p, vec2 ab)
{
    float k0 = length(p / ab);
    float k1 = length(p / (ab * ab));
    return k0 * (k0 - 1.0) / max(k1, 1e-5);
}

float sdTri(vec2 p, vec2 p0, vec2 p1, vec2 p2)
{
    vec2 e0 = p1 - p0, e1 = p2 - p1, e2 = p0 - p2;
    vec2 v0 = p - p0, v1 = p - p1, v2 = p - p2;
    vec2 pq0 = v0 - e0 * clamp(dot(v0, e0) / dot(e0, e0), 0.0, 1.0);
    vec2 pq1 = v1 - e1 * clamp(dot(v1, e1) / dot(e1, e1), 0.0, 1.0);
    vec2 pq2 = v2 - e2 * clamp(dot(v2, e2) / dot(e2, e2), 0.0, 1.0);
    float s = sign(e0.x * e2.y - e0.y * e2.x);
    vec2 d = min(min(vec2(dot(pq0, pq0), s * (v0.x * e0.y - v0.y * e0.x)),
                     vec2(dot(pq1, pq1), s * (v1.x * e1.y - v1.y * e1.x))),
                 vec2(dot(pq2, pq2), s * (v2.x * e2.y - v2.y * e2.x)));
    return -sqrt(d.x) * sign(d.y);
}

float sdRhombus(vec2 p, vec2 b)
{
    p = abs(p);
    float h = clamp(ndot(b - 2.0 * p, b) / dot(b, b), -1.0, 1.0);
    float d = length(p - 0.5 * b * vec2(1.0 - h, 1.0 + h));
    return d * sign(p.x * b.y + p.y * b.x - b.x * b.y);
}

float sdHeart(vec2 p)
{
    p.x = abs(p.x);
    if (p.y + p.x > 1.0)
        return sqrt(dot2(p - vec2(0.25, 0.75))) - sqrt(2.0) / 4.0;
    return sqrt(min(dot2(p - vec2(0.0, 1.0)), dot2(p - 0.5 * max(p.x + p.y, 0.0)))) * sign(p.x - p.y);
}

float sdStar(vec2 p, float r, int n, float m)
{
    float an = PI / float(n);
    float en = PI / m;
    vec2 acs = vec2(cos(an), sin(an));
    vec2 ecs = vec2(cos(en), sin(en));
    float bn = mod(atan(p.x, p.y), 2.0 * an) - an;
    p = length(p) * vec2(cos(bn), abs(sin(bn)));
    p -= r * acs;
    p += ecs * clamp(-dot(p, ecs), 0.0, r * acs.y / ecs.y);
    return length(p) * sign(p.x);
}

// forma id → distancia con signo en px (negativa dentro), caja de medios lados hs
float Shape(int id, vec2 p, vec2 hs, float nt, float v)
{
    float mn = min(hs.x, hs.y);
    if (id == 0) return sdEll(p, hs);
    if (id == 1) return length(p) - mn;
    if (id == 2) return sdRBox(p, hs, 0.22 * mn);
    if (id == 3) return sdRBox(p, hs, mn);
    if (id == 4) {                                             // ticket: muescas a los lados
        float d = sdRBox(p, hs, 0.10 * mn);
        float rn = 0.22 * mn;
        return max(d, -(length(vec2(abs(p.x) - hs.x, p.y)) - rn));
    }
    if (id == 5) {                                             // sello: agujeros en el perímetro
        float s = max(4.0 * (hs.x + hs.y) / max(nt, 6.0), 4.0);
        float r = 0.30 * s;
        vec2 q = abs(p);
        float kx = clamp(floor(q.x / s + 0.5), 0.0, max(floor(hs.x / s - 0.2), 0.0));
        float ky = clamp(floor(q.y / s + 0.5), 0.0, max(floor(hs.y / s - 0.2), 0.0));
        float h1 = length(vec2(q.x - kx * s, q.y - hs.y));
        float h2 = length(vec2(q.x - hs.x, q.y - ky * s));
        return max(sdBox(p, hs), -(min(h1, h2) - r));
    }
    if (id == 6) {                                             // medio círculo / arco
        float dE = sdEll(p - vec2(0.0, -hs.y), vec2(hs.x, 2.0 * hs.y));
        return max(dE, -(p.y + hs.y));
    }
    if (id == 7) {                                             // triángulo con la punta abajo, redondeado
        float r = 0.10 * mn;
        vec2 a = vec2(-hs.x + 1.6 * r, hs.y - 1.2 * r);
        vec2 b = vec2(hs.x - 1.6 * r, hs.y - 1.2 * r);
        vec2 c = vec2(0.0, -hs.y + 2.0 * r);
        return sdTri(p, a, b, c) - r;
    }
    if (id == 8) {
        float r = 0.06 * mn;
        return sdRhombus(p, hs - vec2(1.5 * r)) - r;
    }
    if (id == 9) {                                             // corazón normalizado a la caja
        vec2 q = vec2(p.x / hs.x * 0.604, (p.y + hs.y) / (2.0 * hs.y) * 1.104);
        return sdHeart(q) * min(hs.x / 0.604, hs.y / 1.104);
    }
    if (id == 10) {                                            // bocadillo: óvalo + cola
        float f = v < 0.5 ? -1.0 : 1.0;
        vec2 q = vec2(p.x * f, p.y);
        float body = sdEll(q - vec2(0.0, 0.22 * hs.y), vec2(hs.x, 0.78 * hs.y));
        float tail = sdTri(q, vec2(0.10 * hs.x, -0.35 * hs.y), vec2(0.62 * hs.x, -0.25 * hs.y), vec2(0.58 * hs.x, -hs.y));
        return min(body, tail);
    }
    if (id == 11) {                                            // flecha hacia la derecha
        float body = sdRBox(p - vec2(-0.25 * hs.x, 0.0), vec2(0.75 * hs.x, 0.42 * hs.y), 0.08 * mn);
        float head = sdTri(p, vec2(0.30 * hs.x, hs.y), vec2(hs.x, 0.0), vec2(0.30 * hs.x, -hs.y));
        return min(body, head);
    }
    if (id == 12) {                                            // estallido
        int n = int(clamp(nt * 0.5, 8.0, 24.0));
        float m = mix(float(n), 2.4, uEdge.y);
        return sdStar(p / hs, 0.96, n, m) * mn;
    }
    if (id == 13) {                                            // cruz
        float r = 0.08 * mn;
        return min(sdRBox(p, vec2(hs.x, 0.34 * hs.y), r), sdRBox(p, vec2(0.34 * hs.x, hs.y), r));
    }
    if (id == 14) {                                            // cinta con la cola en V
        float d = sdRBox(p, hs, 0.06 * mn);
        float dn = sdTri(p, vec2(0.62 * hs.x, 0.0), vec2(hs.x + 0.6 * hs.y, 1.3 * hs.y), vec2(hs.x + 0.6 * hs.y, -1.3 * hs.y));
        return max(d, -dn);
    }
    // 15: mancha
    float ang = atan(p.y / hs.y, p.x / hs.x);
    float r = 1.0 + 0.10 * sin(3.0 * ang + v * 40.0) + 0.07 * sin(5.0 * ang + v * 17.0 + 1.3) + 0.05 * sin(2.0 * ang + v * 9.0);
    return (length(p / hs) - r) * mn;
}

// longitud de arco de la elipse de semiejes ab desde t = 0 hasta t (Simpson, 4 tramos)
float ArcSpeed(float t, vec2 ab)
{
    return sqrt(ab.x * ab.x * sin(t) * sin(t) + ab.y * ab.y * cos(t) * cos(t));
}

float ArcS(float t, vec2 ab)
{
    float h = t / 4.0;
    float s = ArcSpeed(0.0, ab) + 4.0 * ArcSpeed(h, ab) + 2.0 * ArcSpeed(2.0 * h, ab)
            + 4.0 * ArcSpeed(3.0 * h, ab) + ArcSpeed(t, ab);
    return s * h / 3.0;
}

// caja útil para el texto por forma: (desplazamiento x, y en medios lados, ancho y alto relativos a la caja)
vec4 TextBox(int id)
{
    if (id == 0) return vec4(0.0, 0.0, 0.72, 0.72);
    if (id == 1) return vec4(0.0, 0.0, 0.74, 0.74);
    if (id == 2) return vec4(0.0, 0.0, 0.92, 0.92);
    if (id == 3) return vec4(0.0, 0.0, 0.84, 0.84);
    if (id == 4) return vec4(0.0, 0.0, 0.80, 0.92);
    if (id == 5) return vec4(0.0, 0.0, 0.84, 0.84);
    if (id == 6) return vec4(0.0, -0.28, 0.72, 0.56);
    if (id == 7) return vec4(0.0, 0.28, 0.56, 0.46);
    if (id == 8) return vec4(0.0, 0.0, 0.52, 0.52);
    if (id == 9) return vec4(0.0, 0.12, 0.62, 0.52);
    if (id == 10) return vec4(0.0, 0.22, 0.74, 0.60);
    if (id == 11) return vec4(-0.28, 0.0, 0.78, 0.42);
    if (id == 12) return vec4(0.0, 0.0, 0.62, 0.62);
    if (id == 13) return vec4(0.0, 0.0, 0.92, 0.34);
    if (id == 14) return vec4(-0.12, 0.0, 0.74, 0.88);
    return vec4(0.0, 0.0, 0.80, 0.74);
}

void main()
{
    TDCheckDiscard();
    vec2 p = iVert.loc;
    vec2 hs = iVert.hs;
    int id = int(iVert.shp.x + 0.5);
    float edge = iVert.shp.y;
    float nt = iVert.shp.z;
    float code = iVert.shp.w;
    float v = fract(code);
    float d = Shape(id, p, hs, nt, v);
    if (edge > 0.5 && id != 12 && id != 15) {
        float tt = atan(p.y / hs.y, p.x / hs.x);                         // ángulo paramétrico de la elipse de la caja
        float per = 2.0 * ArcS(PI, hs);
        float x = nt * ArcS(tt, hs) / per + v * 7.0;                     // dientes repartidos por longitud de arco
        float tooth = per / max(nt, 1.0);
        float depth = uEdge.x * tooth;
        float w;
        if (edge < 1.5) w = abs(fract(x) * 2.0 - 1.0);                  // zigzag: punta en 0
        else if (edge < 2.5) w = 1.0 - abs(sin(PI * x));                // scallop: bultos redondos
        else w = 0.5 - 0.5 * cos(2.0 * PI * x);                         // wavy
        d += depth * w;
    }
    float g = max(length(vec2(dFdx(d), dFdy(d))), 0.5);
    float cov = clamp(0.5 - d / g, 0.0, 1.0);
    // texto
    float tcov = 0.0;
    int k = int(floor(code)) - 1;
    if (k >= 0 && cov > 0.0) {
        vec2 wh = k < 2 ? uTxt0.xy : k < 4 ? uTxt1.xy : uTxt2.xy;
        if (k == 1) wh = uTxt0.zw;
        if (k == 3) wh = uTxt1.zw;
        if (k == 5) wh = uTxt2.zw;
        vec4 tb = TextBox(id);
        float sc = min(uFit.x * tb.z * hs.x * 2.0 / max(wh.x, 1.0), uFit.y * tb.w * hs.y * 2.0 / max(wh.y, 1.0));
        vec2 q = (p - tb.xy * hs) / sc;                                 // px de celda desde su centro (y arriba)
        if (abs(q.x) <= 320.0 && abs(q.y) <= 160.0) {
            vec2 cc = vec2(float(k % 2) * 640.0 + 320.0, 960.0 - (float(k / 2) * 320.0 + 160.0));
            tcov = texture(sText, (cc + q) / vec2(1280.0, 960.0)).a;
        }
    }
    float a = cov * iVert.fill.a;
    if (a <= 0.002) discard;
    vec3 col = mix(iVert.fill.rgb, iVert.ink.rgb, tcov);
    oFragColor = TDOutputSwizzle(vec4(col * a, a));
}
'''
mat = make(glslMAT, 'sticker_mat', 700, 450)
vd = make(textDAT, 'sticker_vertex', 700, 600)
vd.par.language = 'glsl'
vd.text = VERT
pd = make(textDAT, 'sticker_pixel', 875, 600)
pd.par.language = 'glsl'
pd.text = PIX
for d in list(mat.docked):
    if d not in (vd, pd):
        d.destroy()
vd.dock = mat
pd.dock = mat
setpar(mat, 'vdat', vd.name)
setpar(mat, 'pdat', pd.name)
mat.seq.sampler.numBlocks = 1
setpar(mat, 'sampler0name', 'sText')
setpar(mat, 'sampler0top', 'null_text')
setpar(mat, 'sampler0filter', 'mipmaplinear')
for ax_ in 'uvw':
    setpar(mat, 'sampler0extend%s' % ax_, 'zero')
mat.seq.vec.numBlocks = 6
setpar(mat, 'vec0name', 'uRes')
setexpr(mat, 'vec0valuex', U + 'canvas(parent())[0]')
setexpr(mat, 'vec0valuey', U + 'canvas(parent())[1]')
setpar(mat, 'vec1name', 'uEdge')
setexpr(mat, 'vec1valuex', 'parent().par.Edgedepth')
setexpr(mat, 'vec1valuey', 'parent().par.Burstdepth')
setpar(mat, 'vec2name', 'uFit')
setexpr(mat, 'vec2valuex', 'parent().par.Textwidth')
setexpr(mat, 'vec2valuey', 'parent().par.Textheight')
for j_, (a_, b_, c_, d_) in enumerate((('tw0', 'th0', 'tw1', 'th1'), ('tw2', 'th2', 'tw3', 'th3'), ('tw4', 'th4', 'tw5', 'th5'))):
    setpar(mat, 'vec%dname' % (3 + j_), 'uTxt%d' % j_)
    for cn_, ch_ in zip('xyzw', (a_, b_, c_, d_)):
        setexpr(mat, 'vec%dvalue%s' % (3 + j_, cn_), "op('state')['%s']" % ch_)
setpar(mat, 'blending', True)
setpar(mat, 'srcblend', 'one')
setpar(mat, 'destblend', 'omsa')
setpar(mat, 'srcblenda', 'one')
setpar(mat, 'destblenda', 'omsa')
setpar(mat, 'depthtest', False)
setpar(mat, 'depthwriting', False)
setpar(mat, 'cullface', 'neither')

geo = make(geometryCOMP, 'sticker_geo', 700, 300)
for o in list(geo.children):
    if o.name != 'rect':
        o.destroy()
rc = make(rectangleSOP, 'rect', 0, 0, parent=geo)
setpar(rc, 'sizex', 1)
setpar(rc, 'sizey', 1)
rc.render = True
rc.display = True
setpar(geo, 'material', 'sticker_mat')           # pars de un COMP: rutas desde su padre (el hermano por nombre)
setpar(geo, 'instancing', True)
setpar(geo, 'instancecountmode', 'oplength')
setpar(geo, 'instanceop', 'null_stickers')
for a_ in ('instancetx', 'instancety', 'instancetz', 'instancesx', 'instancesy', 'instancesz'):
    setpar(geo, a_, '')
geo.seq.instance.numBlocks = 4
for k_, chs in enumerate(CH_ for CH_ in (('cx', 'cy', 'sw', 'sh'), ('rot', 'shp', 'edg', 'nt'), ('fr', 'fg', 'fb', 'fa'), ('ir', 'ig', 'ib', 'tc'))):
    setpar(geo, 'instance%dcustomop' % k_, 'null_stickers')
    for cn, ch in zip('xyzw', chs):
        setpar(geo, 'instance%dcustom%s' % (k_, cn), ch)

cam = make(cameraCOMP, 'cam', 700, 150)
setpar(cam, 'projection', 'ortho')
setpar(cam, 'tz', 10)
setpar(cam, 'far', 100)

rd = make(renderTOP, 'render', 875, 300)
setpar(rd, 'camera', 'cam')
setpar(rd, 'geometry', 'sticker_geo')
setpar(rd, 'lights', '')
setpar(rd, 'outputresolution', 'custom')
setexpr(rd, 'resolutionw', U + 'canvas(parent())[0]')
setexpr(rd, 'resolutionh', U + 'canvas(parent())[1]')
setpar(rd, 'format', 'rgba8fixed')
for ch, n in (('bgcolorr', 'Backgroundr'), ('bgcolorg', 'Backgroundg'), ('bgcolorb', 'Backgroundb')):
    setexpr(rd, ch, 'parent().par.%s * parent().par.Backgrounda' % n)   # fondo premultiplicado
setexpr(rd, 'bgcolora', 'parent().par.Backgrounda')
cch = make(cacheTOP, 'cache_out', 1050, 300)
connect(cch, 0, rd)
setpar(cch, 'cachesize', 1)
setpar(cch, 'outputindex', 0)
setpar(cch, 'alwayscook', False)
no = make(nullTOP, 'null_out', 1225, 300)
connect(no, 0, cch)
o1 = make(outTOP, 'out1', 1400, 300)
connect(o1, 0, no)
o1.par.label = 'sticker'

# ---------------------------------------------------------------------------
# 6. Estado
# ---------------------------------------------------------------------------
CH_STATE = ['stickers', 'withtext'] + ['tw%d' % k for k in range(6)] + ['th%d' % k for k in range(6)]
stc = make(constantCHOP, 'state', 925, -100)
stc.seq.const.numBlocks = len(CH_STATE)
for j, ch in enumerate(CH_STATE):
    setpar(stc, 'const%dname' % j, ch)
o2 = make(outCHOP, 'out2', 1100, -100)
connect(o2, 0, stc)
o2.par.label = 'state'

# ---------------------------------------------------------------------------
# 7. Ejecutores
# ---------------------------------------------------------------------------
pe = make(parameterexecuteDAT, 'param_exec', 350, 600)
setpar(pe, 'op', '..')
setpar(pe, 'pars', '*')
setpar(pe, 'onpulse', True)
setpar(pe, 'valuechange', True)
pe.text = '''SKIP = ('Status', 'Version', 'Module', 'Docs')

def onValueChange(par, prev):
    if par.name in SKIP or par.readOnly:
        return
    u = op('util').module
    c = parent()
    if par.name == 'Palette':
        if par.eval() != 'pick':
            u.load_palette(c, par.eval())
            par.val = 'pick'
        return
    if par.name == 'Shapeset':
        if par.eval() != 'pick':
            u.load_shapes(c, par.eval())
            par.val = 'pick'
        return
    u.compose(c)
    return

def onPulse(par):
    u = op('util').module
    c = parent()
    if par.name == 'Reroll':
        c.par.Seed = c.par.Seed.eval() + 1
    elif par.name == 'Palprev':
        u.step_palette(c, -1)
    elif par.name == 'Palnext':
        u.step_palette(c, 1)
    elif par.name == 'Shrand':
        u.randomize_shapes(c)
    return

def onValuesChanged(changes):
    return

def onExpressionChange(par, val, prev):
    return

def onExportChange(par, val, prev):
    return

def onEnableChange(par, val, prev):
    return
'''
ex = make(executeDAT, 'exec_frame', 525, 600)
setpar(ex, 'start', True)
setpar(ex, 'create', True)
setpar(ex, 'framestart', True)
ex.text = '''def onStart():
    op('util').module.init(parent())
    return

def onCreate():
    op('util').module.init(parent())
    return

def onExit():
    return

def onFrameStart(frame):
    op('util').module.tick(parent())
    return

def onFrameEnd(frame):
    return

def onPlayStateChange(state):
    return

def onDeviceChange():
    return

def onProjectPreSave():
    return

def onProjectPostSave():
    return
'''

# ---------------------------------------------------------------------------
# 8. Menús de fuente (al final: necesitan el Text TOP), paleta inicial y arranque
# ---------------------------------------------------------------------------
comp.par.Font.menuSource = "me.op('text_0').par.font"
if getattr(comp.par, 'Typeface', None) is not None and getattr(op(comp.path + '/text_0').par, 'typeface', None) is not None:
    comp.par.Typeface.menuSource = "me.op('text_0').par.typeface"
if comp.fetch('st_pal', None, search=False) is None:
    ut.module.load_palette(comp, 'somehow')
if comp.par.opviewer.mode != ParMode.EXPRESSION:
    comp.par.opviewer = './out1'
comp.showCustomOnly = True
try:
    comp.clearScriptErrors(recurse=True)
except Exception:
    pass
pe.cook(force=True)
ut.module.init(comp)
print('build1: OK', VERSION)
