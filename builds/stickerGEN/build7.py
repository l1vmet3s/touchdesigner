# stickerGEN — build7 (0.6.1): arreglos de la fase 5
#   - Cut Margin / Shadow con Coverage < 1: las pegatinas aún ocultas (o a medio crecer) dejaban un punto blanco:
#     el margen y la sombra ahora crecen con la pegatina (se desvanecen por debajo de ~20 px).
#   - Line Spacing: interlineado de los textos de varias líneas (Straight, Diagonal y Stacked).
#   - Pipe Mode: qué hace "|" en un texto: Line Break (como hasta ahora), Two Arcs (la parte de antes arriba y la de después
#     abajo, en dos arcos) o Mixed (cada pegatina por sorteo, Pipe Arc Chance).
# Ejecutar DENTRO del COMP, después de build1 … build6. Idempotente. Si se vuelve a ejecutar build3, 4, 5 o 6, volver a ejecutar este.
import re

comp = me.parent()
VERSION = '0.6.1'


def setpar(o, name, val):
    p = getattr(o.par, name, None)
    if p is None:
        print('build7: AVISO, {} no tiene par {}'.format(o.path, name))
        return None
    try:
        p.val = val
    except Exception as e:
        print('build7: AVISO, {}.{} = {!r}: {}'.format(o.path, name, val, e))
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


def num(pg, name, label, default, lo, hi, clamp=(True, False)):
    p, new = _get(name, lambda: pg.appendFloat(name, label=label))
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
    old = str(p.eval()) if not new else None
    p.label = label
    p.menuNames, p.menuLabels = names, labels
    p.default = default
    p.val = old if (old in names) else default
    return p


# ---------------------------------------------------------------------------
# 1. Parámetros (página Text)
# ---------------------------------------------------------------------------
pg = page('Text')
num(pg, 'Linespacing', 'Line Spacing (x font size)', 0.0, -0.4, 1.0, (True, False))
menu(pg, 'Pipemode', '"|" Does', ['lines', 'arcs', 'mixed'], ['Line Break', 'Two Arcs (top + bottom)', 'Mixed (by chance)'], 'lines')
num(pg, 'Pipearcchance', 'Pipe Arc Chance', 0.5, 0.0, 1.0, (True, True))
try:
    comp.par.Pipearcchance.enableExpr = "me.par.Pipemode == 'mixed'"
except Exception as e:
    print('build7: AVISO enableExpr', e)
for k in range(1, 7):
    p = getattr(comp.par, 'Text%d' % k, None)
    if p is not None:
        p.label = 'Text %d (| = break / two arcs)' % k
try:
    names = [p.name for p in pg.pars]
    base = [n for n in names if n not in ('Linespacing', 'Pipemode', 'Pipearcchance')]
    i = base.index('Textchance') if 'Textchance' in base else len(base)
    pg.sort(*(base[:i] + ['Pipemode', 'Pipearcchance', 'Linespacing'] + base[i:]))
except Exception as e:
    print('build7: AVISO, no pude ordenar la página Text:', e)
p = getattr(comp.par, 'Version', None)
if p is not None:
    p.readOnly = False
    p.val = VERSION
    p.readOnly = True
print('build7: parámetros OK')

# ---------------------------------------------------------------------------
# 2. Text TOPs de las mitades (A y B, 640 x 80) y atlas de línea ampliado (1280 x 1248)
# ---------------------------------------------------------------------------
src = comp.op('ltext_0')
for k in range(6):
    for tag, x in (('a', -550), ('b', -725)):
        nm = 'htext_%s_%d' % (tag, k)
        o = comp.op(nm)
        if o is None:
            o = comp.copy(src, name=nm)
        o.nodeX, o.nodeY = x, 300 - 125 * k
        setpar(o, 'resolutionw', 640)
        setpar(o, 'resolutionh', 80)
        setpar(o, 'text', '')
at = comp.op('glsl_lineatlas')
conn = []
for k in range(6):
    conn.append(comp.op('ltext_%d' % k))
for k in range(6):
    conn += [comp.op('htext_a_%d' % k), comp.op('htext_b_%d' % k)]
for i, s in enumerate(conn):
    try:
        cur = at.inputConnectors[i].connections
        if not cur or cur[0].owner != s:
            at.inputConnectors[i].connect(s)
    except Exception as e:
        print('build7: AVISO, entrada %d del atlas de línea: %s' % (i, e))
setpar(at, 'resolutionh', 1248)
LINE = '''// atlas de una linea: 6 textos de 1280 x 128 arriba + 6 filas de 1280 x 80 abajo (mitad A | mitad B, 640 x 80 cada una).
out vec4 fragColor;

vec4 Pick(int i, ivec2 lp)
{
    vec4 c = vec4(0.0);
    for (int j = 0; j < 18; j++) {
        if (j == i) c = texelFetch(sTD2DInputs[j], lp, 0);
    }
    return c;
}

void main()
{
    ivec2 px = ivec2(gl_FragCoord.xy);
    vec4 c;
    if (px.y >= 480) {
        int yy = px.y - 480;
        c = Pick(5 - yy / 128, ivec2(px.x, yy % 128));
    } else {
        c = Pick(6 + 2 * (5 - px.y / 80) + px.x / 640, ivec2(px.x % 640, px.y % 80));
    }
    fragColor = TDOutputSwizzle(c);
}
'''
comp.op('glsl_lineatlas_pixel').text = LINE
print('build7: atlas OK, entradas:', len(at.inputConnectors))

# ---------------------------------------------------------------------------
# 3. util
# ---------------------------------------------------------------------------
BLOCK = '''# --- mitades ----------------------------------------------------------------
HCW, HCH = 640, 80                             # celda de cada mitad (Two Arcs)
# --- fin mitades ---
'''
ut = comp.op('util')
t = ut.text
if 'def text_bank' not in t:
    raise RuntimeError('build7: ejecuta antes build1 … build6')
t = re.sub(r'# --- mitades -+\n.*?# --- fin mitades ---\n', '', t, flags=re.S)
i0 = t.find('# --- pegatinas')
if i0 < 0:
    raise RuntimeError('build7: no encuentro la marca # --- pegatinas')
t = t[:i0] + BLOCK + '\n\n' + t[i0:]


def patch(t, old, new, tag, check):
    if check in t:
        return t
    if old not in t:
        print('build7: AVISO, no encuentro el punto de parche', tag)
        return t
    return t.replace(old, new, 1)


t = patch(t, "    fk = (str(pv(comp, 'Font', '')), str(pv(comp, 'Typeface', '')), s)\n",
          "    ls = round(float(pv(comp, 'Linespacing', 0.0)), 4)\n    fk = (str(pv(comp, 'Font', '')), str(pv(comp, 'Typeface', '')), s, ls)\n", 'measure', 'ls = round(float(pv(comp')
t = patch(t, "        sz = comp.op('metrics_t').evalTextSize(s)\n",
          "        mt = comp.op('metrics_t')\n        mt.par.linespacing = ls * 200.0\n        sz = mt.evalTextSize(s)\n", 'measure2', 'mt.par.linespacing')
t = patch(t, "    out = {'M': [], 'S': [], 'L': []}\n    data = np.zeros((18, 4), np.float32)\n",
          "    out = {'M': [], 'S': [], 'L': [], 'H': []}\n    data = np.zeros((30, 4), np.float32)\n", 'bank0', "'H': []}")
t = patch(t, "            t.par.fontsizex = f\n            wh = (w200 * f / MSIZE, h200 * f / MSIZE)\n            out[key].append(wh)\n",
          "            t.par.fontsizex = f\n            t.par.linespacing = float(pv(comp, 'Linespacing', 0.0)) * f if key != 'L' else 0.0\n"
          "            wh = (w200 * f / MSIZE, h200 * f / MSIZE)\n            out[key].append(wh)\n", 'bank1', 't.par.linespacing = float(pv')
HALF = '''    for k in range(6):                                                  # mitades de "|" (Two Arcs)
        on = pv(comp, 'Text%don' % (k + 1), False)
        raw = str(pv(comp, 'Text%d' % (k + 1), '') or '')
        sa = sb = ''
        if on and '|' in raw:
            parts = raw.split('|')
            sa, sb = prep_line(comp, parts[0]), prep_line(comp, ' '.join(parts[1:]))
            if not (sa and sb):
                sa = sb = ''
        res = []
        for j, s in enumerate((sa, sb)):
            t = comp.op('htext_%s_%d' % ('ab'[j], k))
            if t is None:
                res.append(None)
                continue
            if t.par.text.eval() != s:
                t.par.text = s
            if not s:
                res.append(None)
                continue
            w200, h200 = measure(comp, s)
            f = min(0.94 * HCW / max(w200, 1.0), 0.76 * HCH / max(h200, 1.0)) * MSIZE
            t.par.fontsizex = f
            wh = (w200 * f / MSIZE, h200 * f / MSIZE)
            res.append(wh)
            data[18 + j * 6 + k] = (wh[0], wh[1], f, 0.0)
        out['H'].append((res[0], res[1]) if (res[0] and res[1]) else None)
'''
t = patch(t, "    out['data'] = data\n    return out\n", HALF + "    out['data'] = data\n    return out\n", 'bank2', "# mitades de")
t = patch(t, "    # gráfico: no con Wave / Diagonal / Stacked / Vertical",
          "    split = np.zeros(n, bool)                                          # \"|\" como dos arcos (0.6.1)\n"
          "    pm = str(pv(comp, 'Pipemode', 'lines'))\n    if pm != 'lines':\n"
          "        sr2 = np.random.default_rng(int(pv(comp, 'Seed', 1)) * 71 + 3).random(n)\n"
          "        pc = 1.0 if pm == 'arcs' else float(pv(comp, 'Pipearcchance', 0.5))\n"
          "        for i in range(n):\n            k = trow[i]\n"
          "            if k >= 0 and bank['H'][k] is not None and sr2[i] < pc and (COMPAT[1] is None or names[i] in COMPAT[1]):\n"
          "                split[i] = True\n                lay[i] = 1\n                row2[i] = -1\n"
          "    # gráfico: no con Wave / Diagonal / Stacked / Vertical", 'split', 'split = np.zeros(n, bool)')
t = patch(t, "((row2 + 1) << 7) + (gcode << 10)\n", "((row2 + 1) << 7) + (gcode << 10) + (split.astype(int) << 15)\n", 'code', 'split.astype(int) << 15')
t = patch(t, "    td = np.zeros((27, 4), np.float32)\n    td[:18] = bank['data']\n",
          "    td = np.zeros((39, 4), np.float32)\n    td[:18] = bank['data'][:18]\n    td[27:39] = bank['data'][18:30]\n", 'td', 'td = np.zeros((39, 4)')
t = patch(t, "        a = np.zeros((27, 4), np.float32)\n", "        a = np.zeros((39, 4), np.float32)\n", 'td0', 'a = np.zeros((39, 4)')
ut.text = t
print('build7: util rehecho (', len(t), 'caracteres )')

# ---------------------------------------------------------------------------
# 4. Pixel shader
# ---------------------------------------------------------------------------
pd = comp.op('sticker_pixel')
x = pd.text
for tag, old, new, chk in (
    ('uTD', 'uniform vec4 uTD[27];', 'uniform vec4 uTD[39];', 'uTD[39]'),
    ('CellC', '    if (var == 2) return vec2(640.0, 768.0 - (float(k) * 128.0 + 64.0));\n',
     '    if (var == 2) return vec2(640.0, 1248.0 - (float(k) * 128.0 + 64.0));\n'
     '    if (var >= 3) return vec2(var == 3 ? 320.0 : 960.0, 480.0 - (float(k) * 80.0 + 40.0));\n', 'var >= 3) return'),
    ('CellA', '    if (var == 2) {\n        if (abs(qc.x) > 638.0 || abs(qc.y) > 62.0) return 0.0;\n        return textureLod(sLine, (cc + qc) / vec2(1280.0, 768.0), lod).a;\n    }\n',
     '    if (var >= 3) {\n        if (abs(qc.x) > 318.0 || abs(qc.y) > 38.0) return 0.0;\n        return textureLod(sLine, (cc + qc) / vec2(1280.0, 1248.0), lod).a;\n    }\n'
     '    if (var == 2) {\n        if (abs(qc.x) > 638.0 || abs(qc.y) > 62.0) return 0.0;\n        return textureLod(sLine, (cc + qc) / vec2(1280.0, 1248.0), lod).a;\n    }\n', 'var >= 3) {'),
    ('gi', '    int gi = (ci >> 10) - 1;', '    int gi = ((ci >> 10) & 31) - 1;\n    bool split = ((ci >> 15) & 1) == 1;      // "|" como dos arcos: mitad A arriba, mitad B abajo', 'bool split ='),
    ('td', '        vec4 td = uTD[tvar * 6 + krow];\n', '        vec4 td = uTD[tvar * 6 + krow];\n        if (split) {\n            tvar = 3;\n            td = uTD[27 + krow];\n        }\n', 'td = uTD[27 + krow]'),
    ('gC', '                if (krow2 >= 0) {\n                    gC = vec2(0.0);', '                if (krow2 >= 0 || split) {\n                    gC = vec2(0.0);', 'krow2 >= 0 || split'),
    ('two', '        if (lay == 1 && krow2 >= 0) {                                    // segundo texto: Arc Bottom bajo el Arch\n            vec4 td2 = uTD[12 + krow2];\n',
     '        if (lay == 1 && (krow2 >= 0 || split)) {                         // segundo texto: Arc Bottom bajo el Arch\n            vec4 td2 = split ? uTD[33 + krow] : uTD[12 + krow2];\n', 'split ? uTD[33'),
    ('two2', 'tcov = max(tcov, DrawText(2, krow2, qc2,', 'tcov = max(tcov, DrawText(split ? 4 : 2, split ? krow : krow2, qc2,', 'split ? 4 : 2'),
    ('kf', '    float mcut = cutOn ? uFin.x : 0.0;\n', '    float kf = clamp(min(hs.x, hs.y) / 10.0, 0.0, 1.0);          // margen y sombra crecen con la pegatina\n    float mcut = cutOn ? uFin.x * kf : 0.0;\n', 'float kf ='),
    ('kf2', '    if (uFin.w > 0.0) {\n        vec2 so = uFin.y * vec2(cos(uFin2.x), sin(uFin2.x));', '    if (uFin.w * kf > 0.002) {\n        vec2 so = kf * uFin.y * vec2(cos(uFin2.x), sin(uFin2.x));', 'uFin.w * kf > 0.002'),
    ('kf3', '        sa = uFin.w * (1.0 - smoothstep(-uFin.z, uFin.z, ds));', '        sa = uFin.w * kf * (1.0 - smoothstep(-uFin.z, uFin.z, ds));', 'uFin.w * kf * (1.0'),
):
    if chk in x:
        continue
    if old not in x:
        print('build7: AVISO, no encuentro en el pixel shader:', tag)
        continue
    x = x.replace(old, new, 1)
pd.text = x

try:
    comp.clearScriptErrors(recurse=True)
except Exception:
    pass
comp.op('param_exec').cook(force=True)
ut.module.init(comp)
print('build7: OK', VERSION)
