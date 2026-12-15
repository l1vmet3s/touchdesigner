# stickerGEN — build3: disposiciones de texto por chance (8) y borde
# Ejecutar DENTRO del COMP, después de build1 y build2 (Text DAT build3 → Run Script). Idempotente; conserva los valores.
# Si se vuelve a ejecutar build1 o build2, hay que volver a ejecutar este.
#
#   Disposiciones: ya no se eligen por texto, cada pegatina con texto sortea la suya entre las 8 con los pesos de la
#   página Text (solo entre las que caben en su forma): Straight, Arch, Ring, Wave (bandera al viento), Arc Bottom
#   (sonrisa), Diagonal, Stacked (una palabra por línea) y Vertical. Un Arch puede llevar además otro texto en Arc Bottom
#   (Pair Chance). Cada texto tiene tres versiones: M (varias líneas), S (palabra por línea) y L (una línea), en tres
#   atlas: glsl_textatlas (M), glsl_stackatlas (S) y glsl_lineatlas (L, 1280 x 768).
#   Borde: Solid / Inset / Double / Dashed (o Mixed) con Chance, Width y color (tinta, blanco, propio o de la paleta).
#   Los datos de texto (ancho, alto, fuente por texto y versión), la paleta y el ancho del borde van en un array de
#   uniforms (uTD[27]) que escribe el Script CHOP textdata.
#   Código por pegatina (A3.w): fila + 8 x disposición + 64 x estilo + 128 x (fila 2 + 1) + 1024 x (casilla + 1) + variación.
#   Código de borde (A2.w, antes la opacidad, que valía 1): estilo (0-4) + 8 x color (0 tinta, 1 blanco, 2 propio, 3+ paleta).

import re

comp = me.parent()
VERSION = '0.3.0'


def setpar(o, name, val):
    p = getattr(o.par, name, None)
    if p is None:
        print('build3: AVISO, {} no tiene par {}'.format(o.path, name))
        return None
    try:
        p.val = val
    except Exception as e:
        print('build3: AVISO, {}.{} = {!r}: {}'.format(o.path, name, val, e))
    return p


def setconst(o, name, val):
    p = getattr(o.par, name, None)
    if p is None:
        print('build3: AVISO, {} no tiene par {}'.format(o.path, name))
        return
    p.expr = ''
    p.mode = ParMode.CONSTANT
    p.val = val


def setexpr(o, name, expr):
    p = getattr(o.par, name, None)
    if p is None:
        print('build3: AVISO, {} no tiene par {}'.format(o.path, name))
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


def color(pg, name, label, vals):
    p0 = getattr(comp.par, name + 'r', None)
    new = p0 is None
    ps = (pg.appendRGBA if len(vals) == 4 else pg.appendRGB)(name, label=label) if new else list(p0.tuplet)
    if not new:
        ps[0].label = label
    for p, v in zip(ps, vals):
        p.default = v
        if new:
            p.val = v
    return ps[0]


def section(p):
    try:
        p.startSection = True
    except Exception:
        pass


def sort_page(pg, names):
    try:
        pg.sort(*[n for n in names if getattr(comp.par, n, None) is not None or getattr(comp.par, n + 'r', None) is not None])
    except Exception as e:
        print('build3: AVISO, no pude ordenar {}: {}'.format(pg.name, e))


LAYNAMES = ['straight', 'arch', 'ring', 'wave', 'bottom', 'diag', 'stack', 'vert']
LAYLABELS = ['Straight', 'Arch', 'Ring', 'Wave (Flag)', 'Arc Bottom', 'Diagonal', 'Stacked', 'Vertical']
LAYDEF = [1.0, 0.5, 0.5, 0.35, 0.3, 0.35, 0.35, 0.2]

# ---------------------------------------------------------------------------
# 1. Parámetros
# ---------------------------------------------------------------------------
pg = page('Text')
for k in range(1, 7):                                      # la disposición ya no es de cada texto
    p = getattr(comp.par, 'Text%dlayout' % k, None)
    if p is not None:
        try:
            p.destroy()
        except Exception as e:
            print('build3: AVISO, no pude quitar Text%dlayout: %s' % (k, e))
for nm, lb, df in zip(LAYNAMES, LAYLABELS, LAYDEF):
    p = num(pg, 'f', 'Lay' + nm, 'Layout Chance: ' + lb, df, 0.0, 1.0)
    if nm == 'straight':
        section(p)
num(pg, 'f', 'Pairchance', 'Arch + Arc Bottom Pair Chance', 0.4, 0.0, 1.0)
sort_page(pg, sum([['Text%d' % k, 'Text%don' % k, 'Text%dstyle' % k] for k in range(1, 7)], []) +
          ['Textchance'] + ['Lay' + n for n in LAYNAMES] + ['Pairchance', 'Outlinechance', 'Outlinewidth', 'Archspan',
                                                            'Autowrap', 'Case', 'Font', 'Typeface', 'Textwidth', 'Textheight'])

pg = page('Shapes')
p = menu(pg, 'Border', 'Border', ['none', 'solid', 'inset', 'double', 'dashed', 'mixed'],
         ['None', 'Solid', 'Inset Line', 'Double', 'Dashed', 'Mixed'], 'none')
section(p)
num(pg, 'f', 'Borderchance', 'Border Chance', 0.7, 0.0, 1.0)
num(pg, 'f', 'Borderwidth', 'Border Width (× short side)', 0.05, 0.01, 0.2)
menu(pg, 'Bordercolor', 'Border Color', ['ink', 'white', 'custom', 'palette'],
     ['Ink', 'White', 'Custom', 'Palette (other color)'], 'ink')
color(pg, 'Bordercustom', 'Custom Border Color', (1.0, 1.0, 1.0))
sort_page(pg, ['Shapeset', 'Shrand'] + ['Sh' + n for n in ['ellipse', 'circle', 'rrect', 'pill', 'ticket', 'stamp', 'half', 'tri', 'diamond', 'heart', 'bubble', 'arrow', 'burst', 'cross', 'ribbon', 'blob']] +
          ['Edge', 'Edgesize', 'Edgedepth', 'Edgechance', 'Burstdepth', 'Border', 'Borderchance', 'Borderwidth',
           'Bordercolor', 'Bordercustom'])
for x in list(comp.customPages):
    if not x.pars:
        x.destroy()
p = getattr(comp.par, 'Version', None)
if p is not None:
    p.readOnly = False
    p.val = VERSION
    p.readOnly = True
print('build3: parámetros OK')

# ---------------------------------------------------------------------------
# 2. util: se rehace desde la marca '# --- textos'
# ---------------------------------------------------------------------------
UTIL_TAIL = '''# --- textos -----------------------------------------------------------------
import os

LAYOUTS = ['straight', 'arch', 'ring', 'wave', 'bottom', 'diag', 'stack', 'vert']
LAYPAR = ['Lay' + n for n in LAYOUTS]
LAYDEF = [1.0, 0.5, 0.5, 0.35, 0.3, 0.35, 0.35, 0.2]
STYLES = ['solid', 'outline', 'mixed']
CURVEOK = ('ellipse', 'circle', 'rrect', 'pill', 'ticket', 'stamp', 'burst', 'blob')       # Arch / Ring / Arc Bottom
WAVEOK = ('ellipse', 'rrect', 'pill', 'ticket', 'stamp', 'ribbon', 'blob', 'bubble', 'arrow', 'half')
VERTOK = ('rrect', 'pill', 'ticket', 'ribbon', 'ellipse', 'stamp', 'blob')
DIAGOK = ('ellipse', 'circle', 'rrect', 'pill', 'ticket', 'stamp', 'burst', 'blob', 'bubble', 'heart', 'diamond', 'half', 'ribbon')
STACKOK = ('ellipse', 'circle', 'rrect', 'pill', 'ticket', 'stamp', 'half', 'diamond', 'heart', 'bubble', 'burst', 'blob', 'tri')
COMPAT = {0: None, 1: CURVEOK, 2: CURVEOK, 3: WAVEOK, 4: CURVEOK, 5: DIAGOK, 6: STACKOK, 7: VERTOK}
VAR_OF = [0, 2, 2, 2, 2, 0, 1, 2]          # versión del texto por disposición: 0 = M (varias líneas), 1 = S (palabra por línea), 2 = L (una línea)
LCW, LCH = 1280, 128                       # celda de la versión L
NB = 8                                     # iconos internos = casillas 0-7 del atlas de gráficos
GCELL, GBOX, GCOLS = 256, 240, 5           # casilla, caja del dibujo y casillas por lado
NSLOT = GCOLS * GCOLS
GEXT = ('.png', '.webp', '.jpg', '.jpeg', '.bmp')
GFX = {}                                   # comp.path → {'sig', 'atlas', 'names', 'ver', 'info'}
ICONS = []                                 # iconos internos (alfa), se dibujan una vez
TDARR = {}                                 # comp.path → array (27, 4) para uTD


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
    """M: varias líneas (con | = salto de línea, o repartido solo)."""
    s = apply_case(comp, (s or '').strip())
    if not s:
        return ''
    if '|' in s:
        return NL.join(x.strip() for x in s.split('|'))
    if pv(comp, 'Autowrap', True):
        n = len(s)
        s = wrap(s, 1 if n <= 10 else 2 if n <= 22 else 3)
    return s


def prep_line(comp, s):
    """L: una sola línea."""
    s = apply_case(comp, (s or '').replace('|', ' ').replace(NL, ' '))
    return ' '.join(s.split())


def prep_stack(comp, s):
    """S: una palabra por línea."""
    s = prep_line(comp, s)
    return NL.join(s.split(' ')) if s else ''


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


CH_STATE = ['stickers', 'withtext', 'withgfx']


def set_state(comp, nm, v):
    st = comp.op('state')
    if st is None or nm not in CH_STATE:
        return
    p = getattr(st.par, 'const%dvalue' % CH_STATE.index(nm), None)
    if p is not None and p.eval() != v:
        p.val = v


def text_bank(comp):
    """Pone los 18 Text TOPs (M, S, L de cada texto) a su tamaño de ajuste.
    Devuelve {'M': [...], 'S': [...], 'L': [...], 'data': array (18, 4)}; cada lista, (ancho, alto de tinta en px de celda) o None."""
    out = {'M': [], 'S': [], 'L': []}
    data = np.zeros((18, 4), np.float32)
    for k in range(6):
        on = pv(comp, 'Text%don' % (k + 1), False)
        raw = pv(comp, 'Text%d' % (k + 1), '')
        txt = {'M': prep_text(comp, raw) if on else '', 'S': prep_stack(comp, raw) if on else '',
               'L': prep_line(comp, raw) if on else ''}
        for vi, key in enumerate(('M', 'S', 'L')):
            t = comp.op({'M': 'text_%d', 'S': 'stext_%d', 'L': 'ltext_%d'}[key] % k)
            s = txt[key]
            if t.par.text.eval() != s:
                t.par.text = s
            if not s:
                out[key].append(None)
                continue
            w200, h200 = measure(comp, s)
            if key == 'L':
                f = min(0.94 * LCW / max(w200, 1.0), 0.76 * LCH / max(h200, 1.0)) * MSIZE
            else:
                f = min(0.90 * CELLW / max(w200, 1.0), 0.90 * CELLH / max(h200, 1.0)) * MSIZE
                f = min(f, 0.45 * CELLH)
            t.par.fontsizex = f
            wh = (w200 * f / MSIZE, h200 * f / MSIZE)
            out[key].append(wh)
            data[vi * 6 + k] = (wh[0], wh[1], f, 0.0)
    out['data'] = data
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


def fill_textdata(scriptOp):
    """onCook de textdata: 27 muestras (uTD)."""
    a = TDARR.get(scriptOp.parent().path)
    if a is None:
        a = np.zeros((27, 4), np.float32)
    scriptOp.clear()
    scriptOp.isTimeSlice = False
    scriptOp.numSamples = len(a)
    for i, nm in enumerate(('a', 'b', 'c', 'd')):
        scriptOp.appendChan(nm).copyNumpyArray(np.ascontiguousarray(a[:, i], np.float32))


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
    rows = [k for k in range(6) if bank['M'][k] is not None]
    slots = gfx_slots(comp)
    # sorteos (mismo orden que la 0.1.0 y la 0.2.0; los nuevos, al final)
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
    sr = rng.random(n)                                   # 0.2.0
    gr = rng.random(n)
    gj = rng.integers(0, 1 << 20, n)
    alt = rng.integers(0, 1 << 20, n)
    lr = rng.random(n)                                   # 0.3.0: disposición, pareja Arch + Arc Bottom, borde
    pr = rng.random(n)
    pj = rng.integers(0, 1 << 20, n)
    br = rng.random(n)
    bs = rng.integers(0, 1 << 20, n)
    bk = rng.integers(0, 1 << 20, n)
    names = [shapes[i] for i in sidx]
    shp = np.array([SHAPES.index(s) for s in names], dtype=np.float32)
    # disposición de cada pegatina con texto: sorteo con los pesos entre las que caben en su forma
    wts = [max(0.0, float(pv(comp, LAYPAR[l], LAYDEF[l]))) for l in range(8)]
    pair = float(pv(comp, 'Pairchance', 0.4))
    lay = np.zeros(n, int)
    row2 = np.full(n, -1, int)
    for i in range(n):
        if trow[i] < 0:
            continue
        cand = [l for l in range(8) if wts[l] > 0.0 and (COMPAT[l] is None or names[i] in COMPAT[l])]
        tot = sum(wts[l] for l in cand)
        pick = 0
        if tot > 0.0:
            u, acc = lr[i] * tot, 0.0
            pick = cand[-1]
            for l in cand:
                acc += wts[l]
                if u < acc:
                    pick = l
                    break
        lay[i] = pick
        if pick == 1 and pr[i] < pair:
            row2[i] = rows[int(pj[i]) % len(rows)]
    # gráfico: no con Wave / Diagonal / Stacked / Vertical; en Straight solo donde cabe una caja alta
    has_g = (gr < float(pv(comp, 'Gfxchance', 0.0))) & (len(slots) > 0)
    gsel = np.array([slots[int(j) % len(slots)] for j in gj], int) if slots else np.zeros(n, int)
    for i in range(n):
        nm = names[i]
        wf, hf = TBOX.get(nm, (0.9, 0.9))
        if has_g[i] and trow[i] >= 0:
            if lay[i] in (3, 5, 6, 7) or (lay[i] == 0 and (hf < 0.48 or wf < 0.5)):
                has_g[i] = False
        if nm in UNIT:
            asp[i] = 1.0
        elif trow[i] >= 0:
            k = trow[i]
            if lay[i] in (1, 2, 4):
                asp[i] = 1.0
            elif lay[i] == 3:                                           # ondeando: apaisada
                wk, hk = bank['L'][k]
                asp[i] = min(max((wk / hk) / 2.2 * (hf / wf) * jit[i], 1.2), 3.2)
            elif lay[i] == 7:                                           # vertical: alta
                wk, hk = bank['L'][k]
                asp[i] = min(max(2.0 * hk / wk * (hf / wf) * jit[i], 0.33), 0.75)
            elif lay[i] == 6:
                wk, hk = bank['S'][k]
                asp[i] = min(max(0.75 * (hf / wf) * (wk / max(hk, 1.0)) * jit[i], 0.55), 1.5)
            elif lay[i] == 5:
                wk, hk = bank['M'][k]
                asp[i] = min(max(0.5 * (hf / wf) * (wk / max(hk, 1.0)) * jit[i], 0.9), 1.6)
            elif has_g[i]:
                asp[i] = min(max(asp[i], 0.85), 1.25)
            else:                                                       # el texto manda en el aspecto
                wk, hk = bank['M'][k]
                asp[i] = min(max(0.75 * (hf / wf) * (wk / max(hk, 1.0)) * jit[i], 1.0), 3.4)
    w = size * np.sqrt(asp)
    h = size / np.sqrt(asp)
    snap = float(pv(comp, 'Rotsnap', 0.0))
    if snap > 0.0:
        rot = np.round(rot / snap) * snap
    rot = np.radians(rot)
    # borde de la forma (dientes)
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
    # borde de la pegatina: estilo + 8 x color
    bmode = str(pv(comp, 'Border', 'none'))
    bcode = np.zeros(n, int)
    if bmode != 'none':
        on = br < float(pv(comp, 'Borderchance', 0.7))
        if bmode == 'mixed':
            bst = 1 + (bs % 4)
        else:
            bst = np.full(n, ['solid', 'inset', 'double', 'dashed'].index(bmode) + 1)
        cmode = str(pv(comp, 'Bordercolor', 'ink'))
        if cmode == 'palette' and nc > 1:
            bcl = 3 + (ci + 1 + (bk % (nc - 1))) % nc
        elif cmode == 'palette':
            bcl = np.zeros(n, int)
        else:
            bcl = np.full(n, {'ink': 0, 'white': 1, 'custom': 2}.get(cmode, 0))
        bcode = np.where(on, bst + 8 * bcl, 0)
    # código de contenido: fila + 8 x disposición + 64 x estilo + 128 x (fila 2 + 1) + 1024 x (casilla + 1) + variación
    och = float(pv(comp, 'Outlinechance', 0.5))
    sty = np.zeros(n, int)
    for i in range(n):
        if trow[i] >= 0:
            sv = row_style(comp, trow[i])
            sty[i] = 1 if (sv == 1 or (sv == 2 and sr[i] < och)) else 0
    gcode = np.where(has_g, gsel + 1, 0)
    code = (trow + 1) + (lay << 3) + (sty << 6) + ((row2 + 1) << 7) + (gcode << 10)
    tc = code.astype(np.float64) + var
    # orden de dibujo
    order = np.arange(n)
    od = pv(comp, 'Order', 'random')
    if od == 'smallontop':
        order = np.argsort(-size, kind='stable')
    elif od == 'largeontop':
        order = np.argsort(size, kind='stable')
    cols = {'cx': cx, 'cy': cy, 'sw': w, 'sh': h, 'rot': rot, 'shp': shp, 'edg': edg, 'nt': nt,
            'fr': fill[:, 0], 'fg': fill[:, 1], 'fb': fill[:, 2], 'fa': bcode,
            'ir': ink[:, 0], 'ig': ink[:, 1], 'ib': ink[:, 2], 'tc': tc}
    DATA[comp.path] = {k: np.ascontiguousarray(v[order], np.float32) for k, v in cols.items()}
    # uTD: textos (18), paleta (8), borde (1)
    td = np.zeros((27, 4), np.float32)
    td[:18] = bank['data']
    for j in range(8):
        td[18 + j, :3] = (pv(comp, 'Color%dr' % (j + 1), 0.5), pv(comp, 'Color%dg' % (j + 1), 0.5), pv(comp, 'Color%db' % (j + 1), 0.5))
    td[26] = (float(pv(comp, 'Borderwidth', 0.05)), pv(comp, 'Bordercustomr', 1.0), pv(comp, 'Bordercustomg', 1.0), pv(comp, 'Bordercustomb', 1.0))
    TDARR[comp.path] = td
    nt_, ng_, nb_ = int((trow >= 0).sum()), int(has_g.sum()), int((bcode > 0).sum())
    set_state(comp, 'stickers', n)
    set_state(comp, 'withtext', nt_)
    set_state(comp, 'withgfx', ng_)
    tdc = comp.op('textdata')
    if tdc is not None:
        tdc.cook(force=True)
    sc = comp.op('sticker_chop')
    if sc is not None:
        sc.cook(force=True)
    set_ro(comp, 'Status', '%d stickers · %d text · %d graphic · %d border · %d shapes' % (n, nt_, ng_, nb_, len(shapes)))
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
    raise RuntimeError('build3: no hay util; ejecuta build1 y build2 antes')
MARK = '# --- textos'
i0 = ut.text.find(MARK)
if i0 < 0:
    raise RuntimeError('build3: no encuentro la marca {!r} en util'.format(MARK))
if 'def fill_gfx' not in ut.text:
    raise RuntimeError('build3: falta build2 (no hay fill_gfx en util)')
ut.text = ut.text[:i0] + UTIL_TAIL
print('build3: util rehecho desde la marca (', len(ut.text), 'caracteres )')

# ---------------------------------------------------------------------------
# 3. Versiones S y L de los textos + atlas
# ---------------------------------------------------------------------------
def mk_text(name, x, y, w, h):
    t = make(textTOP, name, x, y)
    setpar(t, 'text', '')
    setpar(t, 'outputresolution', 'custom')
    setpar(t, 'resolutionw', w)
    setpar(t, 'resolutionh', h)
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
    return t


ATLAS_GRID = '''// atlas: 6 textos de 640 x 320 en 2 columnas x 3 filas (1280 x 960). Celda k: col = k % 2, fila desde arriba = k / 2.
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
ATLAS_LINE = '''// atlas de una línea: 6 textos de 1280 x 128 apilados (1280 x 768). Texto k: fila desde arriba = k.
out vec4 fragColor;

void main()
{
    ivec2 px = ivec2(gl_FragCoord.xy);
    int k = 5 - px.y / 128;
    ivec2 lp = ivec2(px.x, px.y % 128);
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


def mk_atlas(name, null_name, x, y, w, h, pix, prefix):
    for k in range(6):
        pass
    ga = make(glslmultiTOP, name, x, y)
    setpar(ga, 'outputresolution', 'custom')
    setpar(ga, 'resolutionw', w)
    setpar(ga, 'resolutionh', h)
    setpar(ga, 'format', 'rgba8fixed')
    for k in range(6):
        connect(ga, k, comp.op('%s%d' % (prefix, k)))
    gpd = comp.op(name + '_pixel')
    if gpd is None:
        gpd = ga.par.pixeldat.eval()
    if gpd is not None:
        gpd.text = pix
        gpd.par.language = 'glsl'
    else:
        print('build3: AVISO, no encuentro el DAT de pixel de', name)
    for d_ in list(ga.docked):
        if d_.name.endswith('_compute'):
            d_.destroy()
    for d_ in ga.docked:
        if d_.name.endswith('_pixel'):
            d_.nodeX, d_.nodeY = ga.nodeX - 175, ga.nodeY - 150
        elif d_.name.endswith('_info'):
            d_.nodeX, d_.nodeY = ga.nodeX, ga.nodeY - 150
    nl_ = make(nullTOP, null_name, x + 175, y)
    connect(nl_, 0, ga)
    return ga


for k in range(6):
    mk_text('stext_%d' % k, -200, 300 - k * 125, 640, 320)
    mk_text('ltext_%d' % k, -375, 300 - k * 125, LCW if False else 1280, 128)
mk_atlas('glsl_stackatlas', 'null_stack', -200, -500, 1280, 960, ATLAS_GRID, 'stext_')
mk_atlas('glsl_lineatlas', 'null_line', -800, -500, 1280, 768, ATLAS_LINE, 'ltext_')

# ---------------------------------------------------------------------------
# 4. Datos de texto: Script CHOP textdata
# ---------------------------------------------------------------------------
tcb = make(textDAT, 'textdata_cb', 1625, 300)
tcb.par.language = 'python'
tcb.text = """def onSetupParameters(scriptOp):
    return

def onPulse(par):
    return

def onCook(scriptOp):
    op('util').module.fill_textdata(scriptOp)
    return
"""
tdc = make(scriptCHOP, 'textdata', 1625, 150)
setpar(tdc, 'callbacks', tcb.name)
for d in list(tdc.docked):
    if d != tcb:
        d.destroy()

# ---------------------------------------------------------------------------
# 5. Pixel shader
# ---------------------------------------------------------------------------
U_BLOCK = '''// <b3u>
uniform sampler2D sGfx;    // atlas de gráficos 1280 x 1280 (5 x 5 casillas de 256), premultiplicado
uniform sampler2D sStack;  // textos S (palabra por línea), 2 x 3 celdas de 640 x 320
uniform sampler2D sLine;   // textos L (una línea), 6 celdas de 1280 x 128 apiladas
uniform vec4 uTD[27];      // [versión * 6 + fila] = (ancho, alto de tinta, tamaño de fuente en px de celda, 0), versión 0 = M, 1 = S, 2 = L;
                           // 18..25 = paleta; 26 = (ancho del borde x lado corto, color propio RGB)
uniform vec4 uArch;        // x = abertura máxima del Arch (rad)
uniform vec4 uGfx;         // x = tamaño del gráfico (x caja), y = teñir los cargados, z = nº de iconos internos, w = grosor del contorno (x fuente)
// </b3u>
'''

H_BLOCK = '''// <b3h>
// radio exterior del Ring / Arch (x lado corto) por forma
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

vec2 CellC(int var, int k)
{
    if (var == 2) return vec2(640.0, 768.0 - (float(k) * 128.0 + 64.0));
    return vec2(float(k % 2) * 640.0 + 320.0, 960.0 - (float(k / 2) * 320.0 + 160.0));
}

// alfa del texto k (versión var) en la coordenada qc (px de celda desde su centro, y arriba)
float CellA(int var, int k, vec2 qc, float lod)
{
    vec2 cc = CellC(var, k);
    if (var == 2) {
        if (abs(qc.x) > 638.0 || abs(qc.y) > 62.0) return 0.0;
        return textureLod(sLine, (cc + qc) / vec2(1280.0, 768.0), lod).a;
    }
    if (abs(qc.x) > 318.0 || abs(qc.y) > 158.0) return 0.0;
    vec2 uv = (cc + qc) / vec2(1280.0, 960.0);
    if (var == 1) return textureLod(sStack, uv, lod).a;
    return textureLod(sText, uv, lod).a;
}

float DrawText(int var, int k, vec2 qc, float lod, int sty, float fs)
{
    float a0 = CellA(var, k, qc, lod);
    if (sty == 1) {                                                      // contorno: borde interior del trazo
        float rc = max(uGfx.w * fs, 1.2);
        float mi = a0;
        for (int i = 0; i < 8; i++) {
            float t = float(i) * 0.785398;
            mi = min(mi, CellA(var, k, qc + rc * vec2(cos(t), sin(t)), lod));
        }
        a0 -= mi;
    }
    return a0;
}
// </b3h>
'''

MAIN3 = '''void main()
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
    int lay = (ci >> 3) & 7;               // 0 Straight, 1 Arch, 2 Ring, 3 Wave, 4 Arc Bottom, 5 Diagonal, 6 Stacked, 7 Vertical
    int sty = (ci >> 6) & 1;               // 1 = contorno
    int krow2 = ((ci >> 7) & 7) - 1;       // segundo texto (Arc Bottom bajo un Arch)
    int gi = (ci >> 10) - 1;               // casilla del gráfico (-1 = sin gráfico)
    int bcode = int(iVert.fill.a + 0.5);   // borde: estilo + 8 x color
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
    float a = clamp(0.5 - d / g, 0.0, 1.0);
    if (a <= 0.002) discard;
    float mn = min(hs.x, hs.y);
    vec3 col = iVert.fill.rgb;

    // borde de la pegatina (sigue la forma y el modificador de borde)
    int bst = bcode & 7;
    if (bst > 0) {
        int bcl = bcode >> 3;
        float bw = max(uTD[26].x * mn, 1.5);
        float e = -d;
        float bc = 0.0;
        if (bst == 1) {
            bc = clamp(0.5 + (bw - e) / g, 0.0, 1.0);
        } else if (bst == 2) {
            bc = clamp(0.5 - (abs(e - 1.3 * bw) - 0.28 * bw) / g, 0.0, 1.0);
        } else if (bst == 3) {
            float b1 = clamp(0.5 + (0.45 * bw - e) / g, 0.0, 1.0);
            float b2 = clamp(0.5 - (abs(e - 1.15 * bw) - 0.225 * bw) / g, 0.0, 1.0);
            bc = max(b1, b2);
        } else {
            float tt2 = atan(p.y / hs.y, p.x / hs.x);
            float per2 = 2.0 * ArcS(PI, hs);
            float nd = 2.0 * max(floor(per2 / (6.8 * bw)), 3.0);
            float dash = step(fract(nd * ArcS(tt2, hs) / per2), 0.6);
            bc = clamp(0.5 - (abs(e - 1.3 * bw) - 0.28 * bw) / g, 0.0, 1.0) * dash;
        }
        vec3 bcol = bcl == 0 ? iVert.ink.rgb : bcl == 1 ? vec3(0.97, 0.97, 0.94) : bcl == 2 ? uTD[26].yzw : uTD[18 + min(bcl - 3, 7)].xyz;
        col = mix(col, bcol, bc);
    }

    // disposición del texto y del gráfico
    vec4 tb = TextBox(id);
    vec2 tcen = tb.xy * hs;
    vec2 tdim = vec2(tb.z * hs.x * 2.0, tb.w * hs.y * 2.0);
    bool hasT = krow >= 0;
    bool hasG = gi >= 0;
    vec2 gC = tcen;
    float gS = min(tdim.x, tdim.y) * uGfx.x;
    float tcov = 0.0;
    if (hasT) {
        int tvar = lay == 6 ? 1 : (lay == 0 || lay == 5) ? 0 : 2;
        vec4 td = uTD[tvar * 6 + krow];
        vec2 wh = td.xy;
        float fs = td.z;
        float sc = 1.0;
        vec2 qc = vec2(1.0e4);
        float bul = 0.0;
        if (lay == 1 || lay == 2 || lay == 4) {
            float outer = RingOuter(id) * mn;
            float R;
            if (lay == 2) {                                              // anillo: da la vuelta entera, repetido con puntos
                float U = wh.x + wh.y;
                float nch = wh.x / (0.55 * wh.y);
                float nrep = clamp(floor(24.0 / (nch + 3.0) + 0.5), 1.0, 4.0);
                float Lt = nrep * U;
                R = outer / (1.0 + PI * wh.y / Lt);
                sc = 2.0 * PI * R / Lt;
                float xm = mod(atan(p.x, p.y) * R / sc + 0.5 * Lt, U) - 0.5 * U;
                qc = vec2(xm, (length(p) - R) / sc);
                bul = clamp(0.5 - (length(vec2(0.5 * U - abs(xm), qc.y)) - 0.11 * wh.y) * sc, 0.0, 1.0);
                gC = vec2(0.0);
                gS = 1.30 * (R - 0.5 * wh.y * sc) * uGfx.x;
            } else {                                                     // arco arriba (1) o abajo (4), con la abertura acotada
                float hl = 0.30 * mn;
                R = outer - 0.5 * hl;
                sc = hl / wh.y;
                float phi = wh.x * sc / R;
                if (phi > uArch.x) sc *= uArch.x / phi;
                if (lay == 1) qc = vec2(atan(p.x, p.y) * R / sc, (length(p) - R) / sc);
                else qc = vec2(atan(p.x, -p.y) * R / sc, (R - length(p)) / sc);
                if (krow2 >= 0) {
                    gC = vec2(0.0);
                    gS = 1.30 * (R - 0.5 * wh.y * sc) * uGfx.x;
                } else {
                    gC = vec2(0.0, (lay == 1 ? -0.10 : 0.10) * mn);
                    gS = 0.80 * mn * uGfx.x;
                }
            }
        } else if (lay == 3) {                                           // bandera al viento
            sc = min(0.95 * tdim.x / wh.x, 0.95 * tdim.y / (2.6 * wh.y));
            vec2 q0 = (p - tcen) / sc;
            float u = q0.x / wh.x + 0.5;
            float amp = 0.95 * wh.y * (0.3 + 0.7 * clamp(u, 0.0, 1.0));
            qc = vec2(q0.x, q0.y - amp * sin(6.2832 * (1.15 * u + v)));
        } else if (lay == 7) {                                           // vertical, de abajo arriba
            sc = min(0.92 * tdim.y / wh.x, 0.80 * tdim.x / wh.y);
            vec2 q0 = p - tcen;
            qc = vec2(q0.y, -q0.x) / sc;
        } else if (lay == 5) {                                           // diagonal
            float th = (v < 0.5 ? -1.0 : 1.0) * (0.30 + 0.30 * fract(v * 7.0));
            float c_ = cos(th);
            float s_ = sin(th);
            sc = min(uFit.x * tdim.x / (wh.x * abs(c_) + wh.y * abs(s_)), uFit.x * tdim.y / (wh.x * abs(s_) + wh.y * abs(c_)));
            vec2 q0 = p - tcen;
            qc = vec2(c_ * q0.x + s_ * q0.y, -s_ * q0.x + c_ * q0.y) / sc;
        } else {                                                         // recto (0) y apilado (6)
            vec2 tC = tcen;
            vec2 tD = tdim;
            if (hasG && lay == 0) {                                      // gráfico arriba, texto debajo
                float E = tdim.y;
                gC = tcen + vec2(0.0, 0.21 * E);
                gS = min(0.58 * E, tdim.x) * uGfx.x;
                tC = tcen + vec2(0.0, -0.31 * E);
                tD = vec2(tdim.x, 0.38 * E);
            }
            sc = min(uFit.x * tD.x / max(wh.x, 1.0), uFit.y * tD.y / max(wh.y, 1.0));
            qc = (p - tC) / sc;
        }
        float lod = max(log2(1.0 / max(sc, 1.0e-3)), 0.0);
        tcov = DrawText(tvar, krow, qc, lod, sty, fs);
        tcov = max(tcov, bul);
        if (lay == 1 && krow2 >= 0) {                                    // segundo texto: Arc Bottom bajo el Arch
            vec4 td2 = uTD[12 + krow2];
            float outer2 = RingOuter(id) * mn;
            float hl2 = 0.30 * mn;
            float R2 = outer2 - 0.5 * hl2;
            float sc2 = hl2 / td2.y;
            float phi2 = td2.x * sc2 / R2;
            if (phi2 > uArch.x) sc2 *= uArch.x / phi2;
            vec2 qc2 = vec2(atan(p.x, -p.y) * R2 / sc2, (R2 - length(p)) / sc2);
            tcov = max(tcov, DrawText(2, krow2, qc2, max(log2(1.0 / max(sc2, 1.0e-3)), 0.0), sty, td2.z));
        }
    }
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
    col = mix(col, iVert.ink.rgb, tcov);
    oFragColor = TDOutputSwizzle(vec4(col * a, a));
}
'''

pd = comp.op('sticker_pixel')
if pd is None:
    raise RuntimeError('build3: no hay sticker_pixel; ejecuta build1 antes')
px = pd.text
for tag in ('b2u', 'b2h', 'b3u', 'b3h'):
    px = re.sub(r'// <%s>.*?// </%s>\n' % (tag, tag), '', px, flags=re.S)
px = re.sub(r'uniform vec4 uTxt[0-2];[^\n]*\n', '', px)
im_ = px.find('void main()')
if im_ < 0:
    raise RuntimeError('build3: no encuentro void main() en sticker_pixel')
head = px[:im_]
iu = head.find('uniform vec4 uFit;')
if iu < 0:
    raise RuntimeError('build3: no encuentro uFit en sticker_pixel')
eol = head.index('\n', iu)
head = head[:eol + 1] + U_BLOCK + head[eol + 1:]
pd.text = head + H_BLOCK + MAIN3

# ---------------------------------------------------------------------------
# 6. Material: samplers, array uTD y uniforms
# ---------------------------------------------------------------------------
mat = comp.op('sticker_mat')
mat.seq.sampler.numBlocks = 4
for j_, (nm_, top_) in enumerate((('sText', 'null_text'), ('sGfx', 'null_gfx'), ('sStack', 'null_stack'), ('sLine', 'null_line'))):
    setpar(mat, 'sampler%dname' % j_, nm_)
    setpar(mat, 'sampler%dtop' % j_, top_)
    setpar(mat, 'sampler%dfilter' % j_, 'mipmaplinear')
    for ax_ in 'uvw':
        setpar(mat, 'sampler%dextend%s' % (j_, ax_), 'zero')
mat.seq.vec.numBlocks = 5
for j_ in (3, 4):                                           # bloques viejos (uTxt0, uTxt1 / uGfx): se reescriben enteros
    for cn_ in 'xyzw':
        setconst(mat, 'vec%dvalue%s' % (j_, cn_), 0)
setpar(mat, 'vec3name', 'uArch')
setexpr(mat, 'vec3valuex', 'parent().par.Archspan * 0.0174533')
setpar(mat, 'vec4name', 'uGfx')
setexpr(mat, 'vec4valuex', 'parent().par.Gfxsize')
setexpr(mat, 'vec4valuey', 'float(parent().par.Gfxtint)')
setconst(mat, 'vec4valuez', 8)
setexpr(mat, 'vec4valuew', 'parent().par.Outlinewidth')
mat.seq.array.numBlocks = 1
setpar(mat, 'array0name', 'uTD')
setpar(mat, 'array0type', 'vec4')
setpar(mat, 'array0arraytype', 'uniformarray')
setpar(mat, 'array0chop', 'textdata')

# ---------------------------------------------------------------------------
# 7. Estado: solo stickers / withtext / withgfx
# ---------------------------------------------------------------------------
stc = comp.op('state')
old = {}
for j in range(stc.seq.const.numBlocks):
    old[getattr(stc.par, 'const%dname' % j).eval()] = getattr(stc.par, 'const%dvalue' % j).eval()
stc.seq.const.numBlocks = len(['stickers', 'withtext', 'withgfx'])
for j, ch in enumerate(['stickers', 'withtext', 'withgfx']):
    setpar(stc, 'const%dname' % j, ch)
    setpar(stc, 'const%dvalue' % j, old.get(ch, 0.0))

try:
    comp.clearScriptErrors(recurse=True)
except Exception:
    pass
op(comp.path + '/param_exec').cook(force=True)
ut.module.init(comp)
print('build3: OK', VERSION)
