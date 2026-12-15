# stickerGEN — build2: contenido (textos con contorno y en anillo / arco, banco de gráficos)
# Ejecutar DENTRO del COMP, después de build1 (Text DAT build2 → Run Script). Idempotente; conserva los valores del panel.
# Si se vuelve a ejecutar build1, hay que volver a ejecutar este.
#
#   Textos: cada uno de los 6 tiene su Layout (Straight / Arch / Ring) y su Style (Solid / Outline / Mixed).
#     Straight = el de siempre (varias líneas). Arch = una línea sobre el arco de arriba. Ring = una línea repetida
#     con puntos que da la vuelta entera a la pegatina. Arch y Ring solo caen en formas redondeadas (CURVEOK).
#   Gráficos: atlas 1280 x 1280 (5 x 5 casillas de 256) que escribe un Script TOP: 8 iconos internos (casillas 0-7,
#     blancos, se tiñen con la tinta) + hasta 17 imágenes de una carpeta (PNG / WebP / JPG, premultiplicadas).
#   El código de texto de cada pegatina (A3.w) lleva: fila + 8 x layout + 32 x estilo + 64 x (casilla de gráfico + 1)
#     + variación decimal. El shader lo descompone con operaciones de bits.
#   Reemplaza en util todo desde la marca '# --- textos' y el pixel shader desde 'void main()'.

import re

comp = me.parent()
VERSION = '0.2.0'


def setpar(o, name, val):
    p = getattr(o.par, name, None)
    if p is None:
        print('build2: AVISO, {} no tiene par {}'.format(o.path, name))
        return None
    try:
        p.val = val
    except Exception as e:
        print('build2: AVISO, {}.{} = {!r}: {}'.format(o.path, name, val, e))
    return p


def setexpr(o, name, expr):
    p = getattr(o.par, name, None)
    if p is None:
        print('build2: AVISO, {} no tiene par {}'.format(o.path, name))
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


def folder(pg, name, label, default):
    p, new = _get(name, lambda: pg.appendFolder(name, label=label))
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


def section(p):
    try:
        p.startSection = True
    except Exception:
        pass


def sort_page(pg, names):
    try:
        pg.sort(*[n for n in names if getattr(comp.par, n, None) is not None])
    except Exception as e:
        print('build2: AVISO, no pude ordenar {}: {}'.format(pg.name, e))


DEFAULT_TEXTS = ['SOMEHOW THINGS WILL WORK OUT', 'YEAR OF THE HORSE', 'THANKS FOR HAVING US!', 'FRESH BAKED GOODS',
                 'BREAD LOVER', 'HOT DROPS']
DEF_LAYOUT = ['straight', 'ring', 'straight', 'arch', 'straight', 'ring']
DEF_STYLE = ['solid', 'solid', 'mixed', 'solid', 'outline', 'outline']

# ---------------------------------------------------------------------------
# 1. Parámetros
# ---------------------------------------------------------------------------
pg = page('Text')
for k in range(1, 7):
    text(pg, 'Text%d' % k, 'Text %d (| = line break)' % k, DEFAULT_TEXTS[k - 1])
    toggle(pg, 'Text%don' % k, 'Text %d On' % k, k <= 4)
    menu(pg, 'Text%dlayout' % k, 'Text %d Layout' % k, ['straight', 'arch', 'ring'], ['Straight', 'Arch', 'Ring'],
         DEF_LAYOUT[k - 1])
    menu(pg, 'Text%dstyle' % k, 'Text %d Style' % k, ['solid', 'outline', 'mixed'], ['Solid', 'Outline', 'Mixed'],
         DEF_STYLE[k - 1])
p = num(pg, 'f', 'Outlinechance', 'Mixed Style: Outline Chance', 0.5, 0.0, 1.0)
section(p)
num(pg, 'f', 'Outlinewidth', 'Outline Width (× font size)', 0.045, 0.01, 0.15)
num(pg, 'f', 'Archspan', 'Arch Max Span (°)', 150.0, 40.0, 240.0)
sort_page(pg, sum([['Text%d' % k, 'Text%don' % k, 'Text%dlayout' % k, 'Text%dstyle' % k] for k in range(1, 7)], []) +
          ['Textchance', 'Outlinechance', 'Outlinewidth', 'Archspan', 'Autowrap', 'Case', 'Font', 'Typeface',
           'Textwidth', 'Textheight'])

pg = page('Graphics')
menu(pg, 'Gfxsource', 'Graphics', ['builtin', 'folder', 'both'], ['Built-in Icons', 'Folder', 'Both'], 'builtin')
folder(pg, 'Gfxfolder', 'Folder (PNG / WebP / JPG)', '')
pulse(pg, 'Gfxrefresh', 'Reload Folder')
ro_text(pg, 'Gfxinfo', 'Loaded', '')
p = num(pg, 'f', 'Gfxchance', 'Graphic Chance', 0.35, 0.0, 1.0)
section(p)
num(pg, 'f', 'Gfxsize', 'Graphic Size (× box)', 0.9, 0.2, 1.4)
toggle(pg, 'Gfxtrim', 'Trim Empty Margins', True)
toggle(pg, 'Gfxtint', 'Tint Loaded Graphics with Ink', False)
sort_page(pg, ['Gfxsource', 'Gfxfolder', 'Gfxrefresh', 'Gfxinfo', 'Gfxchance', 'Gfxsize', 'Gfxtrim', 'Gfxtint'])

ro_text(page('About'), 'Version', 'Version', VERSION)
ORDER = ['Shapes', 'Palette', 'Text', 'Graphics', 'Paint', 'Output', 'About']
for x in list(comp.customPages):
    if not x.pars:
        x.destroy()
try:
    comp.sortCustomPages(*[n for n in ORDER if n in [x.name for x in comp.customPages]])
except Exception as e:
    print('build2: AVISO, no pude ordenar páginas:', e)
print('build2: parámetros OK')

# ---------------------------------------------------------------------------
# 2. util: se rehace desde la marca '# --- textos'
# ---------------------------------------------------------------------------
UTIL_TAIL = '''# --- textos -----------------------------------------------------------------
import os

BUL = chr(8226)
LAYOUTS = ['straight', 'arch', 'ring']
STYLES = ['solid', 'outline', 'mixed']
CURVEOK = ('ellipse', 'circle', 'rrect', 'pill', 'ticket', 'stamp', 'burst', 'blob')   # formas que admiten Arch / Ring
NB = 8                                     # iconos internos = casillas 0-7 del atlas de gráficos
GCELL, GBOX, GCOLS = 256, 240, 5           # casilla, caja del dibujo y casillas por lado
NSLOT = GCOLS * GCOLS
GEXT = ('.png', '.webp', '.jpg', '.jpeg', '.bmp')
GFX = {}                                   # comp.path → {'sig', 'atlas', 'names', 'ver', 'info'}
ICONS = []                                 # iconos internos (alfa), se dibujan una vez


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


def apply_case(comp, s):
    cs = pv(comp, 'Case', 'upper')
    return s.upper() if cs == 'upper' else s.lower() if cs == 'lower' else s


def prep_text(comp, s):
    s = apply_case(comp, (s or '').strip())
    if not s:
        return ''
    if '|' in s:
        return NL.join(x.strip() for x in s.split('|'))
    if pv(comp, 'Autowrap', True):
        n = len(s)
        s = wrap(s, 1 if n <= 10 else 2 if n <= 22 else 3)
    return s


def prep_curved(comp, s, layout):
    """Una sola línea. Ring: el texto se repite con puntos hasta unos 24 caracteres y acaba en punto."""
    s = apply_case(comp, (s or '').replace('|', ' ').replace(NL, ' '))
    s = ' '.join(s.split())
    if not s:
        return ''
    if layout == 2:
        n = int(min(4, max(1, round(24.0 / (len(s) + 3)))))
        s = (' ' + BUL + ' ').join([s] * n) + ' ' + BUL
    return s


def row_layout(comp, k):
    v = pv(comp, 'Text%dlayout' % (k + 1), 'straight')
    return LAYOUTS.index(v) if v in LAYOUTS else 0


def row_style(comp, k):
    v = pv(comp, 'Text%dstyle' % (k + 1), 'solid')
    return STYLES.index(v) if v in STYLES else 0


def measure(comp, s):
    fk = (str(pv(comp, 'Font', '')), str(pv(comp, 'Typeface', '')), s)
    r = MEAS.get(fk)
    if r is None:
        if len(MEAS) > 5000:
            MEAS.clear()
        sz = comp.op('metrics_t').evalTextSize(s)
        r = MEAS[fk] = (float(sz[0]), float(sz[1]))
    return r


CH_STATE = ['stickers', 'withtext', 'withgfx'] + ['tw%d' % k for k in range(6)] + ['th%d' % k for k in range(6)] + \\
           ['fs%d' % k for k in range(6)]


def set_state(comp, nm, v):
    st = comp.op('state')
    if st is None or nm not in CH_STATE:
        return
    p = getattr(st.par, 'const%dvalue' % CH_STATE.index(nm), None)
    if p is not None and p.eval() != v:
        p.val = v


def text_bank(comp):
    """Pone cada Text TOP a su tamaño de ajuste y devuelve [(ancho, alto de tinta en px de celda) o None] por texto."""
    out = []
    for k in range(6):
        t = comp.op('text_%d' % k)
        on = pv(comp, 'Text%don' % (k + 1), False)
        raw = pv(comp, 'Text%d' % (k + 1), '')
        lay = row_layout(comp, k)
        s = (prep_text(comp, raw) if lay == 0 else prep_curved(comp, raw, lay)) if on else ''
        if t.par.text.eval() != s:
            t.par.text = s
        fs = 0.0
        if not s:
            out.append(None)
            wh = (0.0, 0.0)
        else:
            w200, h200 = measure(comp, s)
            f = min(0.90 * CELLW / max(w200, 1.0), 0.90 * CELLH / max(h200, 1.0)) * MSIZE
            f = min(f, 0.45 * CELLH)
            t.par.fontsizex = f
            fs = f
            wh = (w200 * f / MSIZE, h200 * f / MSIZE)
            out.append(wh)
        set_state(comp, 'tw%d' % k, wh[0])
        set_state(comp, 'th%d' % k, wh[1])
        set_state(comp, 'fs%d' % k, fs)
    return out


# --- gráficos ----------------------------------------------------------------
def _grid(n=GBOX):
    c = (np.arange(n, dtype=np.float32) + 0.5) / n * 2.0 - 1.0
    x, y = np.meshgrid(c, -c)
    return x, y


def _sd_box(x, y, hx, hy):
    dx, dy = np.abs(x) - hx, np.abs(y) - hy
    return np.hypot(np.maximum(dx, 0.0), np.maximum(dy, 0.0)) + np.minimum(np.maximum(dx, dy), 0.0)


def _sd_star(x, y, r, n, m):
    an, en = math.pi / n, math.pi / m
    acs, ecs = (math.cos(an), math.sin(an)), (math.cos(en), math.sin(en))
    bn = np.mod(np.arctan2(x, y), 2.0 * an) - an
    L = np.hypot(x, y)
    px = L * np.cos(bn) - r * acs[0]
    py = np.abs(L * np.sin(bn)) - r * acs[1]
    t = np.clip(-(px * ecs[0] + py * ecs[1]), 0.0, r * acs[1] / ecs[1])
    px, py = px + ecs[0] * t, py + ecs[1] * t
    return np.hypot(px, py) * np.sign(px)


def _sd_poly(x, y, pts):
    n = len(pts)
    d = (x - pts[0][0]) ** 2 + (y - pts[0][1]) ** 2
    s = np.ones_like(x)
    j = n - 1
    for i in range(n):
        ex, ey = pts[j][0] - pts[i][0], pts[j][1] - pts[i][1]
        wx, wy = x - pts[i][0], y - pts[i][1]
        t = np.clip((wx * ex + wy * ey) / (ex * ex + ey * ey), 0.0, 1.0)
        bx, by = wx - ex * t, wy - ey * t
        d = np.minimum(d, bx * bx + by * by)
        c1, c2, c3 = y >= pts[i][1], y < pts[j][1], ex * wy > ey * wx
        s = np.where((c1 & c2 & c3) | (~c1 & ~c2 & ~c3), -s, s)
        j = i
    return s * np.sqrt(d)


def builtin_icons():
    """8 iconos de un solo color (alfa 240 x 240): estrella, flor, sol, cara, rayo, espiral, asterisco, destello."""
    if ICONS:
        return ICONS
    x, y = _grid()
    L = np.hypot(x, y)
    ds = []
    ds.append(_sd_star(x, y, 0.84, 5, 3.3) - 0.07)                                   # 0 estrella
    pet = [np.hypot(x - 0.52 * math.cos(a), y - 0.52 * math.sin(a)) - 0.34 for a in np.arange(6) * math.pi / 3.0]
    ds.append(np.maximum(np.minimum.reduce(pet), -(L - 0.17)))                       # 1 flor
    ang = np.arctan2(y, x)
    f = np.mod(ang + math.pi / 12.0, math.pi / 6.0) - math.pi / 12.0
    ray = _sd_box(L * np.cos(f) - 0.74, L * np.sin(f), 0.17, 0.06) - 0.03
    ds.append(np.minimum(L - 0.44, ray))                                             # 2 sol
    eyes = np.minimum(np.hypot(x - 0.33, y - 0.28), np.hypot(x + 0.33, y - 0.28)) - 0.11
    mouth = np.maximum(np.abs(np.hypot(x, y - 0.12) - 0.52) - 0.075, y - 0.02)
    ds.append(np.maximum(L - 0.92, -np.minimum(eyes, mouth)))                        # 3 cara
    bolt = [(0.25, 0.95), (-0.5, -0.08), (-0.06, -0.08), (-0.3, -0.95), (0.5, 0.14), (0.07, 0.14)]
    ds.append(_sd_poly(x, y, bolt) - 0.03)                                           # 4 rayo
    th = np.arctan2(y, x)
    a = 0.9 / (6.0 * math.pi)
    sp = np.minimum.reduce([np.abs(L - a * (th + math.pi + 2.0 * math.pi * n)) for n in range(3)]) - 0.07
    ds.append(np.maximum(sp, L - 0.97))                                              # 5 espiral
    ast = []
    for k in range(3):
        c, s_ = math.cos(k * math.pi / 3.0), math.sin(k * math.pi / 3.0)
        ast.append(_sd_box(x * c + y * s_, -x * s_ + y * c, 0.78, 0.0) - 0.1)
    ds.append(np.minimum.reduce(ast))                                                # 6 asterisco
    ds.append(_sd_star(x, y, 0.93, 4, 2.35))                                         # 7 destello
    for d in ds:
        ICONS.append(np.clip(0.5 - d * (GBOX / 2.0), 0.0, 1.0).astype(np.float32))
    return ICONS


def load_png(path, trim):
    """Imagen → float32 premultiplicada que cabe en GBOX x GBOX, o None."""
    import cv2
    try:
        im = cv2.imdecode(np.fromfile(path, np.uint8), cv2.IMREAD_UNCHANGED)
    except Exception as e:
        print('stickerGEN: AVISO, no pude leer', path, e)
        return None
    if im is None:
        return None
    if im.dtype != np.uint8:
        im = (im.astype(np.float32) / (65535.0 if im.dtype == np.uint16 else 1.0) * 255.0).clip(0, 255).astype(np.uint8)
    if im.ndim == 2:
        im = cv2.cvtColor(im, cv2.COLOR_GRAY2RGBA)
    elif im.shape[2] == 3:
        im = cv2.cvtColor(im, cv2.COLOR_BGR2RGBA)
    else:
        im = cv2.cvtColor(im, cv2.COLOR_BGRA2RGBA)
    if trim:
        ys, xs = np.where(im[..., 3] > 8)
        if len(ys):
            im = im[ys.min():ys.max() + 1, xs.min():xs.max() + 1]
    h, w = im.shape[:2]
    s = GBOX / float(max(h, w))
    nw, nh = max(1, int(round(w * s))), max(1, int(round(h * s)))
    f = im.astype(np.float32) / 255.0
    f[..., :3] *= f[..., 3:4]
    return cv2.resize(f, (nw, nh), interpolation=cv2.INTER_AREA if s < 1.0 else cv2.INTER_CUBIC).clip(0.0, 1.0)


def put_cell(atlas, slot, rgba):
    h, w = rgba.shape[:2]
    cx = (slot % GCOLS) * GCELL + GCELL // 2
    cy = (slot // GCOLS) * GCELL + GCELL // 2
    y0, x0 = cy - h // 2, cx - w // 2
    atlas[y0:y0 + h, x0:x0 + w] = np.clip(rgba * 255.0 + 0.5, 0, 255).astype(np.uint8)


def gfx_listing(comp):
    fd = str(pv(comp, 'Gfxfolder', '') or '').strip()
    if not fd:
        return fd, [], 'no folder'
    full = fd if os.path.isabs(fd) else os.path.join(project.folder, fd)
    if not os.path.isdir(full):
        return full, [], 'folder not found'
    names = sorted(f for f in os.listdir(full) if f.lower().endswith(GEXT))
    return full, names[:NSLOT - NB], ''


def gfx_load(comp):
    """Atlas de gráficos en memoria (se rehace solo si cambia la carpeta, sus archivos o Trim)."""
    full, names, note = gfx_listing(comp)
    trim = bool(pv(comp, 'Gfxtrim', True))
    sig = [full, trim]
    for nm in names:
        try:
            st = os.stat(os.path.join(full, nm))
            sig.append((nm, st.st_mtime, st.st_size))
        except OSError:
            sig.append((nm, 0, 0))
    sig = tuple(sig)
    g = GFX.get(comp.path)
    if g is not None and g['sig'] == sig:
        return g
    atlas = np.zeros((GCELL * GCOLS, GCELL * GCOLS, 4), np.uint8)
    for i, a in enumerate(builtin_icons()):
        put_cell(atlas, i, np.dstack([a, a, a, a]))
    loaded = []
    for nm in names:
        img = load_png(os.path.join(full, nm), trim)
        if img is None:
            print('stickerGEN: AVISO, no pude cargar', nm)
            continue
        put_cell(atlas, NB + len(loaded), img)
        loaded.append(nm)
    info = '%d built-in + %d from folder' % (NB, len(loaded))
    if note and str(pv(comp, 'Gfxsource', 'builtin')) != 'builtin':
        info += ' (%s)' % note
    g = {'sig': sig, 'atlas': np.ascontiguousarray(atlas[::-1]), 'names': loaded, 'info': info,
         'ver': (g['ver'] + 1) if g else 1}
    GFX[comp.path] = g
    return g


def gfx_slots(comp):
    g = gfx_load(comp)
    src = str(pv(comp, 'Gfxsource', 'builtin'))
    out = []
    if src in ('builtin', 'both'):
        out += list(range(NB))
    if src in ('folder', 'both'):
        out += list(range(NB, NB + len(g['names'])))
    return out


def fill_gfx(scriptOp):
    """onCook de gfx_atlas."""
    g = gfx_load(scriptOp.parent())
    scriptOp.copyNumpyArray(g['atlas'])


def gfx_refresh(comp):
    GFX.pop(comp.path, None)
    a = comp.op('gfx_atlas')
    if a is not None:
        a.cook(force=True)
    compose(comp)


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
    slots = gfx_slots(comp)
    # sorteos (mismo orden que la 0.1.0: con los textos y gráficos por defecto apagados, la colocación es la misma)
    sidx = rng.integers(0, len(shapes), n)
    smin, smax = float(pv(comp, 'Sizemin', 0.12)), float(pv(comp, 'Sizemax', 0.28))
    size = rng.uniform(min(smin, smax), max(smin, smax), n) * short
    amin, amax = float(pv(comp, 'Aspectmin', 0.7)), float(pv(comp, 'Aspectmax', 1.5))
    asp = np.exp(rng.uniform(math.log(max(min(amin, amax), 0.05)), math.log(max(amin, amax)), n))
    has_text = (rng.random(n) < float(pv(comp, 'Textchance', 0.8))) if rows else np.zeros(n, bool)
    trow = np.full(n, -1, int)
    if rows:
        trow[has_text] = np.array(rows)[rng.integers(0, len(rows), int(has_text.sum()))]
    jit = rng.uniform(0.9, 1.25, n)
    mg = float(pv(comp, 'Margin', 0.02)) * short
    cx = rng.uniform(mg, max(W - mg, mg + 1.0), n)
    cy = rng.uniform(mg, max(H - mg, mg + 1.0), n)
    rmax = float(pv(comp, 'Rotmax', 25.0))
    rot = rng.uniform(-rmax, rmax, n)
    ech = rng.random(n) < float(pv(comp, 'Edgechance', 1.0))
    nc = int(pv(comp, 'Ncolors', 5))
    ci = rng.integers(0, nc, n)
    if nc > 1:
        for i in range(1, n):
            if ci[i] == ci[i - 1]:
                ci[i] = (ci[i] + 1 + int(rng.integers(0, nc - 1))) % nc
    var = rng.random(n) * 0.99
    sr = rng.random(n)                                   # nuevos en la 0.2.0 (después de todos los anteriores)
    gr = rng.random(n)
    gj = rng.integers(0, 1 << 20, n)
    alt = rng.integers(0, 1 << 20, n)
    # forma: Arch / Ring solo en formas redondeadas
    names = [shapes[i] for i in sidx]
    lay = np.zeros(n, int)
    okc = [s for s in shapes if s in CURVEOK]
    for i in range(n):
        if trow[i] >= 0:
            L = row_layout(comp, trow[i])
            if L > 0 and names[i] not in CURVEOK:
                if okc:
                    names[i] = okc[int(alt[i]) % len(okc)]
                else:
                    trow[i] = -1
                    L = 0
            lay[i] = L
    shp = np.array([SHAPES.index(s) for s in names], dtype=np.float32)
    # gráfico: en Straight + gráfico solo donde cabe una caja alta
    has_g = (gr < float(pv(comp, 'Gfxchance', 0.0))) & (len(slots) > 0)
    gsel = np.array([slots[int(j) % len(slots)] for j in gj], int) if slots else np.zeros(n, int)
    for i in range(n):
        nm = names[i]
        if has_g[i] and trow[i] >= 0 and lay[i] == 0:
            wf, hf = TBOX.get(nm, (0.9, 0.9))
            if hf < 0.48 or wf < 0.5:
                has_g[i] = False
        if nm in UNIT:
            asp[i] = 1.0
        elif trow[i] >= 0:
            if lay[i] > 0:
                asp[i] = 1.0
            elif has_g[i]:
                asp[i] = min(max(asp[i], 0.85), 1.25)
            else:                                                       # el texto manda en el aspecto
                wk, hk = bank[trow[i]]
                wf, hf = TBOX.get(nm, (0.9, 0.9))
                asp[i] = min(max(0.75 * (hf / wf) * (wk / max(hk, 1.0)) * jit[i], 1.0), 3.4)
    w = size * np.sqrt(asp)
    h = size / np.sqrt(asp)
    snap = float(pv(comp, 'Rotsnap', 0.0))
    if snap > 0.0:
        rot = np.round(rot / snap) * snap
    rot = np.radians(rot)
    # borde
    etype = ['none', 'zigzag', 'scallop', 'wavy'].index(pv(comp, 'Edge', 'none'))
    edg = np.zeros(n, np.float32)
    per = perimeter(w / 2.0, h / 2.0)
    tooth = np.maximum(float(pv(comp, 'Edgesize', 0.14)) * np.minimum(w, h), 4.0)
    nt = np.clip(np.round(per / tooth), 6, 120).astype(np.float32)
    for i in range(n):
        if etype and ech[i] and names[i] in EDGEABLE:
            edg[i] = etype
    # color
    pal = np.array([[pv(comp, 'Color%dr' % k, 0.5), pv(comp, 'Color%dg' % k, 0.5), pv(comp, 'Color%db' % k, 0.5)]
                    for k in range(1, nc + 1)], np.float32)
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
    # código de contenido: fila + 8 x layout + 32 x estilo + 64 x (casilla + 1) + variación
    och = float(pv(comp, 'Outlinechance', 0.5))
    sty = np.zeros(n, int)
    for i in range(n):
        if trow[i] >= 0:
            sv = row_style(comp, trow[i])
            sty[i] = 1 if (sv == 1 or (sv == 2 and sr[i] < och)) else 0
    gcode = np.where(has_g, gsel + 1, 0)
    code = (trow + 1) + (lay << 3) + (sty << 5) + (gcode << 6)
    tc = code.astype(np.float64) + var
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
    nt_, ng_ = int((trow >= 0).sum()), int(has_g.sum())
    set_state(comp, 'stickers', n)
    set_state(comp, 'withtext', nt_)
    set_state(comp, 'withgfx', ng_)
    sc = comp.op('sticker_chop')
    if sc is not None:
        sc.cook(force=True)
    set_ro(comp, 'Status', '%d stickers · %d with text · %d with graphic · %d shapes' % (n, nt_, ng_, len(shapes)))
    set_ro(comp, 'Gfxinfo', GFX[comp.path]['info'])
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

ut = comp.op('util')
if ut is None:
    raise RuntimeError('build2: no hay util; ejecuta build1 antes')
MARK = '# --- textos'
i0 = ut.text.find(MARK)
if i0 < 0:
    raise RuntimeError('build2: no encuentro la marca {!r} en util'.format(MARK))
ut.text = ut.text[:i0] + UTIL_TAIL
print('build2: util rehecho desde la marca (', len(ut.text), 'caracteres )')

# ---------------------------------------------------------------------------
# 3. Atlas de gráficos: Script TOP + null
# ---------------------------------------------------------------------------
gcb = make(textDAT, 'gfx_cb', 1275, 50)
gcb.par.language = 'python'
gcb.text = """def onSetupParameters(scriptOp):
    return

def onPulse(par):
    return

def onCook(scriptOp):
    op('util').module.fill_gfx(scriptOp)
    return
"""
gt = make(scriptTOP, 'gfx_atlas', 1275, -100)
setpar(gt, 'callbacks', gcb.name)
for d in list(gt.docked):
    if d != gcb:
        d.destroy()
ngf = make(nullTOP, 'null_gfx', 1450, -100)
connect(ngf, 0, gt)

# ---------------------------------------------------------------------------
# 4. Pixel shader: uniforms nuevos + main nuevo (todo lo anterior a main se conserva)
# ---------------------------------------------------------------------------
U_BLOCK = '''// <b2u>
uniform sampler2D sGfx;  // atlas de gráficos 1280 x 1280 (5 x 5 casillas de 256), premultiplicado
uniform vec4 uTxt3;      // tamaño de fuente (px de celda) de los textos 0..3
uniform vec4 uTxt4;      // x, y = textos 4 y 5; z = abertura máxima del Arch (rad)
uniform vec4 uGfx;       // x = tamaño del gráfico (x caja), y = teñir los cargados, z = nº de iconos internos, w = grosor del contorno (x fuente)
// </b2u>
'''

H_BLOCK = '''// <b2h>
// radio exterior del Ring (x lado corto) por forma
float RingOuter(int id)
{
    if (id == 0) return 0.84;
    if (id == 1) return 0.86;
    if (id == 2) return 0.90;
    if (id == 3) return 0.84;
    if (id == 4) return 0.74;
    if (id == 5) return 0.76;
    if (id == 12) return 0.60;
    if (id == 15) return 0.72;
    return 0.74;
}

float TextAlpha(vec2 cc, vec2 qc, float lod)
{
    if (abs(qc.x) > 318.0 || abs(qc.y) > 158.0) return 0.0;
    return textureLod(sText, (cc + qc) / vec2(1280.0, 960.0), lod).a;
}
// </b2h>
'''

MAIN2 = '''void main()
{
    TDCheckDiscard();
    vec2 p = iVert.loc;
    vec2 hs = iVert.hs;
    int id = int(iVert.shp.x + 0.5);
    float edge = iVert.shp.y;
    float nt = iVert.shp.z;
    float code = iVert.shp.w;
    float v = fract(code);
    int ci = int(floor(code));
    int krow = (ci & 7) - 1;               // fila de texto (-1 = sin texto)
    int lay = (ci >> 3) & 3;               // 0 Straight, 1 Arch, 2 Ring
    int sty = (ci >> 5) & 1;               // 1 = contorno
    int gi = (ci >> 6) - 1;                // casilla del gráfico (-1 = sin gráfico)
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
    float a = cov * iVert.fill.a;
    if (a <= 0.002) discard;

    float mn = min(hs.x, hs.y);
    vec4 tb = TextBox(id);
    vec2 tcen = tb.xy * hs;                                              // caja útil de la forma
    vec2 tdim = vec2(tb.z * hs.x * 2.0, tb.w * hs.y * 2.0);
    bool hasT = krow >= 0;
    bool hasG = gi >= 0;
    vec2 tC = tcen;
    vec2 tD = tdim;
    vec2 gC = tcen;
    float gS = min(tdim.x, tdim.y) * uGfx.x;
    vec2 wh = vec2(1.0);
    float fs = 1.0;
    vec2 cc = vec2(0.0);
    float sc = 1.0;
    vec2 qc = vec2(1.0e4);
    if (hasT) {
        wh = krow < 2 ? uTxt0.xy : krow < 4 ? uTxt1.xy : uTxt2.xy;
        if (krow == 1) wh = uTxt0.zw;
        if (krow == 3) wh = uTxt1.zw;
        if (krow == 5) wh = uTxt2.zw;
        fs = krow == 0 ? uTxt3.x : krow == 1 ? uTxt3.y : krow == 2 ? uTxt3.z : krow == 3 ? uTxt3.w : krow == 4 ? uTxt4.x : uTxt4.y;
        cc = vec2(float(krow % 2) * 640.0 + 320.0, 960.0 - (float(krow / 2) * 320.0 + 160.0));
        if (lay > 0) {
            float outer = RingOuter(id) * mn;
            float R;
            if (lay == 2) {                                              // anillo: da la vuelta entera
                float gap = 0.30 * wh.y;
                R = outer / (1.0 + PI * wh.y / (wh.x + gap));
                sc = 2.0 * PI * R / (wh.x + gap);
                if (hasG) {
                    gC = vec2(0.0);
                    gS = 1.30 * (R - 0.5 * wh.y * sc) * uGfx.x;
                }
            } else {                                                     // arco: arriba, con la abertura acotada
                float hl = 0.30 * mn;
                R = outer - 0.5 * hl;
                sc = hl / wh.y;
                float phi = wh.x * sc / R;
                if (phi > uTxt4.z) sc *= uTxt4.z / phi;
                if (hasG) {
                    gC = vec2(0.0, -0.10 * mn);
                    gS = 0.80 * mn * uGfx.x;
                }
            }
            float ang = atan(p.x, p.y);                                  // 0 arriba, horario +
            qc = vec2(ang * R / sc, (length(p) - R) / sc);
        } else {
            if (hasG) {                                                  // gráfico arriba, texto debajo
                float E = tdim.y;
                gC = tcen + vec2(0.0, 0.21 * E);
                gS = min(0.58 * E, tdim.x) * uGfx.x;
                tC = tcen + vec2(0.0, -0.31 * E);
                tD = vec2(tdim.x, 0.38 * E);
            }
            sc = min(uFit.x * tD.x / max(wh.x, 1.0), uFit.y * tD.y / max(wh.y, 1.0));
            qc = (p - tC) / sc;
        }
    }
    vec3 col = iVert.fill.rgb;
    if (hasG) {
        vec2 gcell = vec2(float(gi % 5) * 256.0 + 128.0, 1280.0 - (float(gi / 5) * 256.0 + 128.0));
        float gsz = max(gS, 1.0);
        vec2 qg = (p - gC) / gsz * 240.0;
        vec4 gs = vec4(0.0);
        if (abs(qg.x) <= 120.0 && abs(qg.y) <= 120.0)
            gs = textureLod(sGfx, (gcell + qg) / 1280.0, max(log2(240.0 / gsz), 0.0));
        bool tint = gi < int(uGfx.z + 0.5) || uGfx.y > 0.5;
        if (tint) col = mix(col, iVert.ink.rgb, gs.a);
        else col = gs.rgb + col * (1.0 - gs.a);
    }
    if (hasT) {
        float lod = max(log2(1.0 / max(sc, 1.0e-3)), 0.0);
        float tcov = TextAlpha(cc, qc, lod);
        if (sty == 1) {                                                  // contorno: borde interior del trazo
            float rc = max(uGfx.w * fs, 1.2);
            float mi = tcov;
            for (int i = 0; i < 8; i++) {
                float t = float(i) * 0.785398;
                mi = min(mi, TextAlpha(cc, qc + rc * vec2(cos(t), sin(t)), lod));
            }
            tcov = tcov - mi;
        }
        col = mix(col, iVert.ink.rgb, tcov);
    }
    oFragColor = TDOutputSwizzle(vec4(col * a, a));
}
'''

pd = comp.op('sticker_pixel')
if pd is None:
    raise RuntimeError('build2: no hay sticker_pixel; ejecuta build1 antes')
px = pd.text
px = re.sub(r'// <b2u>.*?// </b2u>\n', '', px, flags=re.S)
px = re.sub(r'// <b2h>.*?// </b2h>\n', '', px, flags=re.S)
im_ = px.find('void main()')
if im_ < 0:
    raise RuntimeError('build2: no encuentro void main() en sticker_pixel')
head = px[:im_]
iu = head.find('uniform vec4 uTxt2;')
if iu < 0:
    raise RuntimeError('build2: no encuentro uTxt2 en sticker_pixel')
eol = head.index('\n', iu)
head = head[:eol + 1] + U_BLOCK + head[eol + 1:]
pd.text = head + H_BLOCK + MAIN2

# ---------------------------------------------------------------------------
# 5. Material: sampler del atlas y uniforms nuevos
# ---------------------------------------------------------------------------
mat = comp.op('sticker_mat')
mat.seq.sampler.numBlocks = 2
setpar(mat, 'sampler1name', 'sGfx')
setpar(mat, 'sampler1top', 'null_gfx')
setpar(mat, 'sampler1filter', 'mipmaplinear')
for ax_ in 'uvw':
    setpar(mat, 'sampler1extend%s' % ax_, 'zero')
mat.seq.vec.numBlocks = 9
setpar(mat, 'vec6name', 'uTxt3')
for cn_, ch_ in zip('xyzw', ('fs0', 'fs1', 'fs2', 'fs3')):
    setexpr(mat, 'vec6value%s' % cn_, "op('state')['%s']" % ch_)
setpar(mat, 'vec7name', 'uTxt4')
setexpr(mat, 'vec7valuex', "op('state')['fs4']")
setexpr(mat, 'vec7valuey', "op('state')['fs5']")
setexpr(mat, 'vec7valuez', 'parent().par.Archspan * 0.0174533')
setpar(mat, 'vec7valuew', 0)
setpar(mat, 'vec8name', 'uGfx')
setexpr(mat, 'vec8valuex', 'parent().par.Gfxsize')
setexpr(mat, 'vec8valuey', 'float(parent().par.Gfxtint)')
setpar(mat, 'vec8valuez', 8)
setexpr(mat, 'vec8valuew', 'parent().par.Outlinewidth')

# ---------------------------------------------------------------------------
# 6. Estado: canales nuevos (withgfx, fs0..fs5)
# ---------------------------------------------------------------------------
CH_STATE = ['stickers', 'withtext', 'withgfx'] + ['tw%d' % k for k in range(6)] + ['th%d' % k for k in range(6)] + \
           ['fs%d' % k for k in range(6)]
stc = comp.op('state')
old = {}
for j in range(stc.seq.const.numBlocks):
    nm = getattr(stc.par, 'const%dname' % j).eval()
    old[nm] = getattr(stc.par, 'const%dvalue' % j).eval()
stc.seq.const.numBlocks = len(CH_STATE)
for j, ch in enumerate(CH_STATE):
    setpar(stc, 'const%dname' % j, ch)
    setpar(stc, 'const%dvalue' % j, old.get(ch, 0.0))

# ---------------------------------------------------------------------------
# 7. Ejecutor de parámetros: Reload Folder
# ---------------------------------------------------------------------------
pe = comp.op('param_exec')
if 'Gfxrefresh' not in pe.text:
    old_ = "    elif par.name == 'Shrand':"
    if old_ in pe.text:
        pe.text = pe.text.replace(old_, "    elif par.name == 'Gfxrefresh':\n        u.gfx_refresh(c)\n" + old_)
    else:
        print('build2: AVISO, no encuentro dónde añadir Gfxrefresh en param_exec')

try:
    comp.clearScriptErrors(recurse=True)
except Exception:
    pass
pe.cook(force=True)
ut.module.init(comp)
print('build2: OK', VERSION)
