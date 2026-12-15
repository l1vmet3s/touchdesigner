# stickerGEN — build4: pintado (Grid, Pack, From Center, Pile), Coverage y Slap
# Ejecutar DENTRO del COMP, después de build1, build2 y build3 (Text DAT build4 → Run Script). Idempotente; conserva los valores.
# Si se vuelve a ejecutar build3 (o antes), hay que volver a ejecutar este.
#
#   Mode: Random (como antes) / Grid (celdas lado a lado) / Pack (llena huecos sin solapar, Overlap las deja pisarse) /
#         From Center (espiral hacia fuera) / Pile (montón alrededor de un punto).
#   Coverage 0-1: cuántas pegatinas se ven (en el orden de Coverage Order); cada una entra con Slap (Pop o Slap) y Slap Spin.
#   Auto Paint: Coverage sube solo (Once / Loop) en Paint Seconds. Con Coverage 1 y Auto Paint Off la imagen es la de siempre.
#   La colocación (cara) se hace en compose; Coverage / Slap / Order / Auto Paint solo recalculan escala, giro y orden (publish).

import re

comp = me.parent()
VERSION = '0.4.0'


def setpar(o, name, val):
    p = getattr(o.par, name, None)
    if p is None:
        print('build4: AVISO, {} no tiene par {}'.format(o.path, name))
        return None
    try:
        p.val = val
    except Exception as e:
        print('build4: AVISO, {}.{} = {!r}: {}'.format(o.path, name, val, e))
    return p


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
        pg.sort(*[n for n in names if getattr(comp.par, n, None) is not None or getattr(comp.par, n + 'r', None) is not None])
    except Exception as e:
        print('build4: AVISO, no pude ordenar {}: {}'.format(pg.name, e))


# ---------------------------------------------------------------------------
# 1. Parámetros (página Paint)
# ---------------------------------------------------------------------------
pg = page('Paint')
menu(pg, 'Mode', 'Mode', ['random', 'grid', 'pack', 'center', 'pile'],
     ['Random', 'Grid', 'Pack (Fill Gaps)', 'From Center', 'Pile'], 'random')
p = num(pg, 'f', 'Overlap', 'Overlap (Grid / Pack / Center)', 0.1, -0.4, 0.8, (True, True))
section(p)
num(pg, 'f', 'Layoutjitter', 'Jitter (Grid / Center)', 0.2, 0.0, 1.0)
num(pg, 'f', 'Gridvary', 'Size Variation (Grid)', 0.5, 0.0, 1.0)
num(pg, 'f', 'Centersize', 'Size Falloff (From Center)', 0.4, -1.0, 1.0, (True, True))
num(pg, 'f', 'Pilex', 'Pile Center X', 0.0, -1.0, 1.0, (True, True))
num(pg, 'f', 'Piley', 'Pile Center Y', 0.0, -1.0, 1.0, (True, True))
num(pg, 'f', 'Pilespread', 'Pile Spread', 0.18, 0.02, 0.6)
p = num(pg, 'f', 'Coverage', 'Coverage', 1.0, 0.0, 1.0, (True, True))
section(p)
menu(pg, 'Coverageorder', 'Coverage Order',
     ['placed', 'center', 'edges', 'left', 'right', 'top', 'bottom', 'random', 'large', 'small'],
     ['As Placed', 'From Center', 'From Edges', 'Left to Right', 'Right to Left', 'Top to Bottom', 'Bottom to Top',
      'Random', 'Large First', 'Small First'], 'placed')
menu(pg, 'Slapstyle', 'Slap Style', ['pop', 'slap'], ['Pop (grows with overshoot)', 'Slap (lands from big)'], 'pop')
num(pg, 'f', 'Slapovershoot', 'Pop Overshoot', 0.1, 0.0, 0.6)
num(pg, 'f', 'Slapsize', 'Slap Start Size', 1.8, 1.1, 3.0)
num(pg, 'f', 'Slapwindow', 'Slap Window', 0.08, 0.01, 0.5)
num(pg, 'f', 'Slapspin', 'Slap Spin (deg)', 25.0, 0.0, 90.0)
p = menu(pg, 'Autopaint', 'Auto Paint', ['off', 'once', 'loop'], ['Off', 'Once', 'Loop'], 'off')
section(p)
num(pg, 'f', 'Paintseconds', 'Paint Seconds', 6.0, 0.5, 60.0)
num(pg, 'f', 'Painthold', 'Hold Seconds (Loop)', 1.5, 0.0, 30.0)
pulse(pg, 'Paintrestart', 'Restart Paint')
menu(pg, 'Order', 'Order', ['placed', 'random', 'smallontop', 'largeontop'],
     ['As Placed (last on top)', 'Random', 'Small on Top', 'Large on Top'], 'placed')
if str(comp.par.Order.eval()) == 'random' and str(comp.par.Mode.eval()) == 'random':
    comp.par.Order = 'placed'                                  # en Random es lo mismo
sort_page(pg, ['Mode', 'Count', 'Seed', 'Reroll', 'Sizemin', 'Sizemax', 'Aspectmin', 'Aspectmax', 'Rotmax', 'Rotsnap',
               'Margin', 'Order', 'Overlap', 'Layoutjitter', 'Gridvary', 'Centersize', 'Pilex', 'Piley', 'Pilespread',
               'Coverage', 'Coverageorder', 'Slapstyle', 'Slapovershoot', 'Slapsize', 'Slapwindow', 'Slapspin',
               'Autopaint', 'Paintseconds', 'Painthold', 'Paintrestart', 'Status'])
p = getattr(comp.par, 'Version', None)
if p is not None:
    p.readOnly = False
    p.val = VERSION
    p.readOnly = True
print('build4: parámetros OK')

# ---------------------------------------------------------------------------
# 2. util: bloque de pintado + parches a compose / tick / moving
# ---------------------------------------------------------------------------
BLOCK = '''# --- pintado ----------------------------------------------------------------
BASE = {}          # comp.path → {'cols', 'size', 'seq', 'keep', 'n', 'sgn', 'info'} (antes de Coverage / Slap / orden)


def _bbox(w, h, rot):
    c, s = np.abs(np.cos(rot)), np.abs(np.sin(rot))
    return w * c + h * s, w * s + h * c


def place(comp, W, H, cx, cy, w, h, rot, size):
    """Coloca las pegatinas según Mode. Devuelve cx, cy, w, h, size, seq (orden de colocación), keep, info."""
    n = len(cx)
    seq = np.arange(n)
    keep = np.ones(n, bool)
    mode = str(pv(comp, 'Mode', 'random'))
    if mode == 'random' or n == 0:
        return cx, cy, w, h, size, seq, keep, ''
    r2 = np.random.default_rng(int(pv(comp, 'Seed', 1)) * 104729 + 7)
    ov = float(pv(comp, 'Overlap', 0.1))
    jit = float(pv(comp, 'Layoutjitter', 0.2))
    short = float(min(W, H))
    bw, bh = _bbox(w, h, rot)
    info = ''
    if mode == 'grid':
        cols = max(1, int(round(math.sqrt(n * W / H))))
        rows = int(math.ceil(n / float(cols)))
        cw, chh = W / float(cols), H / float(rows)
        k = np.arange(n)
        row, col = k // cols, k % cols
        inrow = np.minimum(cols, n - row * cols)
        xs = (col + 0.5) * cw + (cols - inrow) * cw * 0.5
        ys = H - (row + 0.5) * chh
        f = np.clip(1.0 + float(pv(comp, 'Gridvary', 0.5)) * (size / max(size.mean(), 1e-6) - 1.0), 0.5, 1.7)
        s = (1.0 + ov) * np.minimum(cw / bw, chh / bh) * f
        cx = xs + (r2.random(n) - 0.5) * cw * jit
        cy = ys + (r2.random(n) - 0.5) * chh * jit
        w, h, size = w * s, h * s, size * s
    elif mode == 'pack':
        r = 0.5 * np.sqrt(bw * bh) * 1.0
        ordr = np.argsort(-(bw * bh), kind='stable')
        px, py, pr = np.zeros(n), np.zeros(n), np.zeros(n)
        sc = np.ones(n)
        keep = np.zeros(n, bool)
        seq = np.full(n, n - 1)
        cxo, cyo = np.zeros(n), np.zeros(n)
        m = 0
        K = 128
        for i in ordr:
            ri = float(r[i])
            for attempt in range(7):
                lo_x, hi_x = min(ri * 0.6, W / 2.0), max(W - ri * 0.6, W / 2.0)
                lo_y, hi_y = min(ri * 0.6, H / 2.0), max(H - ri * 0.6, H / 2.0)
                ux, uy = r2.uniform(lo_x, hi_x, K), r2.uniform(lo_y, hi_y, K)
                if m == 0:
                    j, ok = 0, True
                else:
                    d = np.hypot(ux[:, None] - px[None, :m], uy[:, None] - py[None, :m])
                    marg = (d - (ri + pr[None, :m]) * (1.0 - ov)).min(axis=1)
                    j = int(marg.argmax())
                    ok = marg[j] >= 0.0
                if ok:
                    px[m], py[m], pr[m] = ux[j], uy[j], ri
                    cxo[i], cyo[i] = ux[j], uy[j]
                    sc[i] = ri / float(r[i])
                    keep[i] = True
                    seq[i] = m
                    m += 1
                    break
                ri *= 0.85
        cx, cy = np.where(keep, cxo, cx), np.where(keep, cyo, cy)
        w, h, size = w * sc, h * sc, size * sc
        info = ' · %d placed' % int(keep.sum())
    elif mode == 'center':
        k = np.arange(n)
        rf = np.sqrt((k + 0.5) / float(n))
        ang = k * 2.39996323 + (r2.random(n) - 0.5) * jit
        ext = float(np.clip(0.96 * (1.0 - ov * 0.6), 0.2, 1.3))
        cx = W / 2.0 + rf * np.cos(ang) * W / 2.0 * ext + (r2.random(n) - 0.5) * jit * short * 0.08
        cy = H / 2.0 + rf * np.sin(ang) * H / 2.0 * ext + (r2.random(n) - 0.5) * jit * short * 0.08
        s = np.clip(1.0 + float(pv(comp, 'Centersize', 0.4)) * (1.0 - 2.0 * rf) * 0.8, 0.3, 2.2)
        w, h, size = w * s, h * s, size * s
    elif mode == 'pile':
        sp = float(pv(comp, 'Pilespread', 0.18)) * short
        x0 = W * (0.5 + 0.5 * float(pv(comp, 'Pilex', 0.0)))
        y0 = H * (0.5 + 0.5 * float(pv(comp, 'Piley', 0.0)))
        cx = np.clip(x0 + r2.normal(size=n) * sp, 0.02 * W, 0.98 * W)
        cy = np.clip(y0 + r2.normal(size=n) * sp, 0.02 * H, 0.98 * H)
        dist = np.hypot(cx - x0, cy - y0)
        seq = np.argsort(np.argsort(-dist, kind='stable'), kind='stable')       # lo de fuera primero, el centro encima
    return cx, cy, w, h, size, seq, keep, info


def _rank(comp, B):
    cols, n, keep = B['cols'], B['n'], B['keep']
    W, H = canvas(comp)
    m = str(pv(comp, 'Coverageorder', 'placed'))
    cx, cy, sz = cols['cx'], cols['cy'], B['size']
    if m == 'center':
        key = np.hypot(cx - W / 2.0, cy - H / 2.0)
    elif m == 'edges':
        key = -np.hypot(cx - W / 2.0, cy - H / 2.0)
    elif m == 'left':
        key = cx
    elif m == 'right':
        key = -cx
    elif m == 'top':
        key = -cy
    elif m == 'bottom':
        key = cy
    elif m == 'large':
        key = -sz
    elif m == 'small':
        key = sz
    elif m == 'random':
        key = np.random.default_rng(int(pv(comp, 'Seed', 1)) * 31 + 5).random(n)
    else:
        key = B['seq'].astype(np.float64)
    key = np.where(keep, key, np.inf)
    idx = np.argsort(key, kind='stable')
    rank = np.empty(n)
    rank[idx] = np.arange(n)
    return rank / float(max(1, int(keep.sum())))


def auto_eff(comp):
    am = str(pv(comp, 'Autopaint', 'off'))
    if am == 'off':
        return 1.0
    now = absTime.seconds
    t0 = comp.fetch('sg_t0', None, search=False)
    if t0 is None or t0 > now:
        t0 = now
        comp.store('sg_t0', t0)
    dur = max(0.2, float(pv(comp, 'Paintseconds', 6.0)))
    el = now - t0
    if am == 'once':
        return min(1.0, el / dur)
    ph = el % (dur + max(0.0, float(pv(comp, 'Painthold', 1.5))))
    return min(1.0, ph / dur)


def paint_running(comp):
    am = str(pv(comp, 'Autopaint', 'off'))
    if am == 'off':
        return False
    return True if am == 'loop' else auto_eff(comp) < 1.0


def paint_tick(comp):
    if comp.path not in BASE:
        return
    if str(pv(comp, 'Autopaint', 'off')) == 'off':
        if comp.fetch('sg_auto', 0, search=False):
            comp.store('sg_auto', 0)
            publish(comp)
        return
    e = auto_eff(comp)
    comp.store('sg_auto', 1)
    if comp.fetch('sg_e', -1.0, search=False) != e:
        comp.store('sg_e', e)
        publish(comp)


def paint_restart(comp):
    comp.store('sg_t0', absTime.seconds)
    comp.store('sg_e', -1.0)
    publish(comp)


def publish(comp, cook=True):
    """Coverage + Slap + orden de dibujo sobre lo colocado → DATA (lo que lee sticker_chop)."""
    B = BASE.get(comp.path)
    if B is None:
        return
    n, cols = B['n'], B['cols']
    eff = min(1.0, max(0.0, float(pv(comp, 'Coverage', 1.0)))) * auto_eff(comp)
    win = max(0.005, float(pv(comp, 'Slapwindow', 0.08)))
    rank = _rank(comp, B)
    t = np.clip((eff * (1.0 + win) - rank) / win, 0.0, 1.0)
    t = np.where(B['keep'], t, 0.0)
    if str(pv(comp, 'Slapstyle', 'pop')) == 'slap':
        sc = np.where(t > 1e-3, 1.0 + (float(pv(comp, 'Slapsize', 1.8)) - 1.0) * (1.0 - t) ** 3, 0.0)
    else:
        c1 = 1.70158 * float(pv(comp, 'Slapovershoot', 0.1)) / 0.1
        u = t - 1.0
        sc = np.where(t > 0.0, np.maximum(1.0 + (c1 + 1.0) * u ** 3 + c1 * u ** 2, 0.0), 0.0)
    sc = np.maximum(sc, 1e-3)
    spin = np.radians(float(pv(comp, 'Slapspin', 25.0))) * (1.0 - t) ** 2 * B['sgn'] * (t > 0.0)
    od = str(pv(comp, 'Order', 'placed'))
    if od == 'smallontop':
        order = np.argsort(-B['size'], kind='stable')
    elif od == 'largeontop':
        order = np.argsort(B['size'], kind='stable')
    elif od == 'random' and str(pv(comp, 'Mode', 'random')) != 'random':
        order = np.random.default_rng(int(pv(comp, 'Seed', 1)) * 17 + 3).permutation(n)
    else:
        order = np.argsort(B['seq'], kind='stable')
    out = dict(cols)
    out['sw'] = cols['sw'] * sc
    out['sh'] = cols['sh'] * sc
    out['rot'] = cols['rot'] + spin
    DATA[comp.path] = {k: np.ascontiguousarray(v[order], np.float32) for k, v in out.items()}
    if cook:
        sc_ = comp.op('sticker_chop')
        if sc_ is not None:
            sc_.cook(force=True)
        wake(comp)
# --- fin pintado ---
'''

ut = comp.op('util')
if ut is None or 'def compose' not in ut.text:
    raise RuntimeError('build4: no hay util con compose; ejecuta build1, build2 y build3 antes')
t = ut.text
if '    ci = rng.integers(0, nc, n)' not in t or 'lr = rng.random(n)' not in t:
    raise RuntimeError('build4: falta build3 (no encuentro el compose de la 0.3.0)')
t = re.sub(r'# --- pintado -+\n.*?# --- fin pintado ---\n', '', t, flags=re.S)
MK = '# --- pegatinas'
i0 = t.find(MK)
if i0 < 0:
    raise RuntimeError('build4: no encuentro la marca {!r}'.format(MK))
t = t[:i0] + BLOCK + '\n\n' + t[i0:]


def patch(t, old, new, tag, check):
    if check in t:
        return t
    if old not in t:
        print('build4: AVISO, no encuentro el punto de parche', tag)
        return t
    return t.replace(old, new, 1)


t = patch(t, '    rot = np.radians(rot)\n    # borde de la forma (dientes)\n',
          '    rot = np.radians(rot)\n    cx, cy, w, h, size, seq, keep, pinfo = place(comp, W, H, cx, cy, w, h, rot, size)\n'
          '    # borde de la forma (dientes)\n', 'place', 'pinfo = place(')
# el orden de dibujo pasa a publish
t, n1 = re.subn(r"    order = np\.arange\(n\)\n    od = pv\(comp, 'Order', 'random'\)\n.*?        order = np\.argsort\(size, kind='stable'\)\n", '', t, flags=re.S)
t = patch(t, "    DATA[comp.path] = {k: np.ascontiguousarray(v[order], np.float32) for k, v in cols.items()}\n",
          "    BASE[comp.path] = {'cols': cols, 'size': size, 'seq': seq, 'keep': keep, 'n': n, 'info': pinfo,\n"
          "                       'sgn': np.where(np.random.default_rng(int(pv(comp, 'Seed', 1)) * 7 + 1).random(n) < 0.5, -1.0, 1.0)}\n"
          "    publish(comp, False)\n", 'base', "BASE[comp.path] = {'cols'")
t = patch(t, '% (n, nt_, ng_, nb_, len(shapes)))', "% (n, nt_, ng_, nb_, len(shapes)) + pinfo)", 'status', '+ pinfo)')
t = patch(t, 'def tick(comp):\n    if comp.fetch', 'def tick(comp):\n    paint_tick(comp)\n    if comp.fetch', 'tick', 'paint_tick(comp)\n    if comp.fetch')
t = patch(t, 'def moving(comp):\n    return False', 'def moving(comp):\n    return paint_running(comp)', 'moving', 'return paint_running(comp)')
if "order = np.arange(n)\n    od = pv(comp, 'Order'" in t:
    print('build4: AVISO, el orden viejo sigue en compose')
ut.text = t
print('build4: util rehecho (', len(t), 'caracteres )')

# ---------------------------------------------------------------------------
# 3. param_exec: Coverage / Slap / Order / Auto Paint solo recalculan lo ligero
# ---------------------------------------------------------------------------
pe = comp.op('param_exec')
s = pe.text
if 'LIGHT' not in s:
    a = '    u.compose(c)\n    return\n\ndef onPulse'
    b = ("    if par.name in LIGHT:\n"
         "        if par.name == 'Autopaint':\n"
         "            u.paint_restart(c)\n"
         "        else:\n"
         "            u.publish(c)\n"
         "        return\n"
         "    u.compose(c)\n    return\n\ndef onPulse")
    if a not in s:
        print('build4: AVISO, no encuentro el punto de parche de param_exec (valores)')
    else:
        s = s.replace(a, b, 1)
        s = s.replace("SKIP = (", "LIGHT = ('Coverage', 'Coverageorder', 'Slapstyle', 'Slapovershoot', 'Slapsize', 'Slapwindow',\n         'Slapspin', 'Autopaint', 'Paintseconds', 'Painthold', 'Order')\nSKIP = (", 1)
if "'Paintrestart'" not in s:
    a = "    elif par.name == 'Shrand':\n        u.randomize_shapes(c)\n"
    if a not in s:
        print('build4: AVISO, no encuentro el punto de parche de param_exec (pulsos)')
    else:
        s = s.replace(a, a + "    elif par.name == 'Paintrestart':\n        u.paint_restart(c)\n", 1)
pe.text = s

try:
    comp.clearScriptErrors(recurse=True)
except Exception:
    pass
op(comp.path + '/param_exec').cook(force=True)
ut.module.init(comp)
print('build4: OK', VERSION)
