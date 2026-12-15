# stickerGEN — build5: acabado (corte troquelado, sombra, brillo, wiggle)
# Ejecutar DENTRO del COMP, después de build1 … build4 (Text DAT build5 → Run Script). Idempotente; conserva los valores.
# Si se vuelve a ejecutar build3 o build4, hay que volver a ejecutar este.
#
#   Cut Margin: margen blanco por fuera de la forma, como un adhesivo troquelado (Cut Chance = cuántas lo llevan, Cut Color).
#   Shadow: sombra suave que cae sobre lo que hay debajo (Opacity, Distance, Blur, Angle).
#   Gloss: destello diagonal de vinilo brillante, fijo en pantalla (no gira con la pegatina).
#   Wiggle: temblor continuo de giro y escala por pegatina (Amount / Scale / Speed); Python solo recalcula giro y escala.
#   Código de borde (fa): estilo + 8 x color + 256 x (lleva margen de corte).

import re

comp = me.parent()
VERSION = '0.5.0'


def setpar(o, name, val):
    p = getattr(o.par, name, None)
    if p is None:
        print('build5: AVISO, {} no tiene par {}'.format(o.path, name))
        return None
    try:
        p.val = val
    except Exception as e:
        print('build5: AVISO, {}.{} = {!r}: {}'.format(o.path, name, val, e))
    return p


def setexpr(o, name, expr):
    p = getattr(o.par, name, None)
    if p is None:
        print('build5: AVISO, {} no tiene par {}'.format(o.path, name))
        return
    p.expr = expr
    p.mode = ParMode.EXPRESSION


def setconst(o, name, val):
    p = getattr(o.par, name, None)
    if p is None:
        return
    p.expr = ''
    p.mode = ParMode.CONSTANT
    p.val = val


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


def color(pg, name, label, vals):
    p0 = getattr(comp.par, name + 'r', None)
    new = p0 is None
    ps = pg.appendRGB(name, label=label) if new else list(p0.tuplet)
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


# ---------------------------------------------------------------------------
# 1. Parámetros (página Finish)
# ---------------------------------------------------------------------------
pg = page('Finish')
p = num(pg, 'Cutmargin', 'Cut Margin (x short side)', 0.012, 0.0, 0.05)
section(p)
num(pg, 'Cutchance', 'Cut Chance', 0.6, 0.0, 1.0)
color(pg, 'Cutcolor', 'Cut Color', (0.97, 0.97, 0.94))
p = num(pg, 'Shadowopacity', 'Shadow Opacity', 0.35, 0.0, 1.0)
section(p)
num(pg, 'Shadowdist', 'Shadow Distance (x short side)', 0.010, 0.0, 0.05)
num(pg, 'Shadowblur', 'Shadow Blur (x short side)', 0.012, 0.0, 0.05)
num(pg, 'Shadowangle', 'Shadow Angle (deg)', 315.0, 0.0, 360.0)
p = num(pg, 'Gloss', 'Gloss', 0.25, 0.0, 1.0)
section(p)
p = num(pg, 'Wiggleamount', 'Wiggle Rotation (deg)', 0.0, 0.0, 15.0)
section(p)
num(pg, 'Wigglescale', 'Wiggle Scale', 0.0, 0.0, 0.2)
num(pg, 'Wigglespeed', 'Wiggle Speed (Hz)', 0.6, 0.05, 4.0)
try:
    names = [x.name for x in comp.customPages]
    order = [n for n in names if n not in ('Finish', 'About')]
    i = order.index('Paint') + 1 if 'Paint' in order else len(order)
    order.insert(i, 'Finish')
    comp.sortCustomPages(*(order + (['About'] if 'About' in names else [])))
except Exception as e:
    print('build5: AVISO, no pude ordenar las páginas:', e)
p = getattr(comp.par, 'Version', None)
if p is not None:
    p.readOnly = False
    p.val = VERSION
    p.readOnly = True
print('build5: parámetros OK')

# ---------------------------------------------------------------------------
# 2. util: bloque de wiggle + parches (código de corte, publish, tick)
# ---------------------------------------------------------------------------
BLOCK = '''# --- acabado ----------------------------------------------------------------
def wiggle_on(comp):
    return float(pv(comp, 'Wiggleamount', 0.0)) > 0.0 or float(pv(comp, 'Wigglescale', 0.0)) > 0.0


def wiggle_terms(comp, B):
    """(giro extra en rad, factor de escala) por pegatina; fase propia, a Wiggle Speed Hz."""
    n = B['n']
    if not wiggle_on(comp):
        return 0.0, 1.0
    ph = B.get('ph')
    if ph is None or len(ph) != n:
        rr = np.random.default_rng(int(pv(comp, 'Seed', 1)) * 53 + 11)
        ph = B['ph'] = rr.random((2, n))
    t = absTime.seconds * float(pv(comp, 'Wigglespeed', 0.6))
    rot = np.radians(float(pv(comp, 'Wiggleamount', 0.0))) * np.sin(2.0 * np.pi * (t + ph[0]))
    sc = 1.0 + float(pv(comp, 'Wigglescale', 0.0)) * np.sin(2.0 * np.pi * (t * 1.37 + ph[1]))
    return rot, sc
# --- fin acabado ---
'''

ut = comp.op('util')
if ut is None or 'def publish' not in ut.text:
    raise RuntimeError('build5: no hay publish en util; ejecuta build1 … build4 antes')
t = ut.text
t = re.sub(r'# --- acabado -+\n.*?# --- fin acabado ---\n', '', t, flags=re.S)
MK = '# --- pegatinas'
i0 = t.find(MK)
if i0 < 0:
    raise RuntimeError('build5: no encuentro la marca ' + MK)
t = t[:i0] + BLOCK + '\n\n' + t[i0:]


def patch(t, old, new, tag, check):
    if check in t:
        return t
    if old not in t:
        print('build5: AVISO, no encuentro el punto de parche', tag)
        return t
    return t.replace(old, new, 1)


t = patch(t, '    # código de contenido: fila + 8 x disposición',
          "    cutm = np.zeros(n, int)\n"
          "    if float(pv(comp, 'Cutmargin', 0.0)) > 0.0:\n"
          "        cutm = (np.random.default_rng(int(pv(comp, 'Seed', 1)) * 61 + 9).random(n) < float(pv(comp, 'Cutchance', 1.0))).astype(int)\n"
          "    bcode = bcode + 256 * cutm\n"
          '    # código de contenido: fila + 8 x disposición', 'cut', 'bcode = bcode + 256 * cutm')
t = t.replace('int((bcode > 0).sum())', 'int(((bcode % 256) > 0).sum())')
t = patch(t, "    out['sw'] = cols['sw'] * sc\n    out['sh'] = cols['sh'] * sc\n    out['rot'] = cols['rot'] + spin\n",
          "    wr, ws = wiggle_terms(comp, B)\n    out['sw'] = cols['sw'] * sc * ws\n    out['sh'] = cols['sh'] * sc * ws\n    out['rot'] = cols['rot'] + spin + wr\n",
          'wiggle', 'wr, ws = wiggle_terms')
t = patch(t, 'def paint_running(comp):\n', 'def paint_running(comp):\n    if wiggle_on(comp):\n        return True\n', 'running', 'if wiggle_on(comp):\n        return True')
t = patch(t, 'def paint_tick(comp):\n    if comp.path not in BASE:\n        return\n',
          "def paint_tick(comp):\n    if comp.path not in BASE:\n        return\n    if wiggle_on(comp):\n        comp.store('sg_wig', 1)\n        publish(comp)\n        return\n    if comp.fetch('sg_wig', 0, search=False):\n        comp.store('sg_wig', 0)\n        publish(comp)\n",
          'tick', "comp.store('sg_wig', 1)")
ut.text = t
print('build5: util rehecho (', len(t), 'caracteres )')

# ---------------------------------------------------------------------------
# 3. param_exec: lo que solo es uniform no recoloca; Wiggle solo recalcula
# ---------------------------------------------------------------------------
pe = comp.op('param_exec')
s = pe.text
if 'UNI =' not in s:
    s = s.replace("LIGHT = (", "UNI = ('Cutcolorr', 'Cutcolorg', 'Cutcolorb', 'Shadowopacity', 'Shadowdist', 'Shadowblur', 'Shadowangle', 'Gloss')\nLIGHT = (", 1)
    a = "    if par.name in LIGHT:\n"
    if a not in s:
        print('build5: AVISO, no encuentro el punto de parche de param_exec (falta build4)')
    else:
        s = s.replace(a, "    if par.name in UNI:\n        u.wake(c)\n        return\n" + a, 1)
if "'Wiggleamount'" not in s:
    s = s.replace("'Autopaint', 'Paintseconds', 'Painthold', 'Order')", "'Autopaint', 'Paintseconds', 'Painthold', 'Order',\n         'Wiggleamount', 'Wigglescale', 'Wigglespeed')", 1)
pe.text = s

# ---------------------------------------------------------------------------
# 4. Shaders
# ---------------------------------------------------------------------------
vd = comp.op('sticker_vertex')
v = vd.text
if 'oVert.rot' not in v:
    v = v.replace('    flat vec4 ink;\n} oVert;', '    flat vec4 ink;\n    flat float rot;\n} oVert;', 1)
    v = v.replace('    oVert.ink = a3;\n', '    oVert.ink = a3;\n    oVert.rot = a1.x;\n', 1)
if 'uFin' not in v:
    v = v.replace('uniform vec4 uRes;', 'uniform vec4 uRes;       // xy = lienzo (px)\nuniform vec4 uFin;       // x = margen de corte (px), y = distancia de la sombra, z = desenfoque, w = opacidad', 1)
    v = v.replace('vec2 ext = a0.zw * 1.3 + 12.0;', 'vec2 ext = a0.zw * 1.3 + 12.0 + 2.0 * (uFin.x + uFin.y + uFin.z);', 1)
vd.text = v

pd = comp.op('sticker_pixel')
x = pd.text
x = re.sub(r'// <b5u>.*?// </b5u>\n', '', x, flags=re.S)
if 'flat float rot;' not in x:
    x = x.replace('    flat vec4 ink;\n} iVert;', '    flat vec4 ink;\n    flat float rot;\n} iVert;', 1)
U5 = ('// <b5u>\nuniform vec4 uFin;       // x = margen de corte (px), y = distancia de la sombra (px), z = desenfoque (px), w = opacidad\n'
      'uniform vec4 uFin2;      // x = ángulo de la sombra (rad), y = brillo\nuniform vec4 uCut;       // color del corte\n// </b5u>\n')
x = x.replace('// <b3u>', U5 + '// <b3u>', 1)
if 'float mcut' not in x:
    for a, b in (
        ('    int bcode = int(iVert.fill.a + 0.5);   // borde: estilo + 8 x color\n',
         '    int bcode = int(iVert.fill.a + 0.5);   // borde: estilo + 8 x color + 256 x corte\n'
         '    bool cutOn = ((bcode >> 8) & 1) == 1;\n    float rcs = cos(iVert.rot);\n    float rsn = sin(iVert.rot);\n'),
        ('        int bcl = bcode >> 3;\n', '        int bcl = (bcode >> 3) & 31;\n'),
        ('    float g = max(length(vec2(dFdx(d), dFdy(d))), 0.5);\n    float a = clamp(0.5 - d / g, 0.0, 1.0);\n    if (a <= 0.002) discard;\n',
         '    float g = max(length(vec2(dFdx(d), dFdy(d))), 0.5);\n'
         '    float mcut = cutOn ? uFin.x : 0.0;\n'
         '    float a = clamp(0.5 - (d - mcut) / g, 0.0, 1.0);\n'
         '    float bodyA = mcut > 0.0 ? clamp(0.5 - d / g, 0.0, 1.0) : a;\n'
         '    float sa = 0.0;\n'
         '    if (uFin.w > 0.0) {\n'
         '        vec2 so = uFin.y * vec2(cos(uFin2.x), sin(uFin2.x));\n'
         '        vec2 sl = vec2(rcs * so.x + rsn * so.y, -rsn * so.x + rcs * so.y);\n'
         '        float ds = Shape(id, p - sl, hs, nt, v) - mcut;\n'
         '        sa = uFin.w * (1.0 - smoothstep(-uFin.z, uFin.z, ds));\n'
         '    }\n'
         '    if (a <= 0.002 && sa <= 0.002) discard;\n'),
        ('    oFragColor = TDOutputSwizzle(vec4(col * a, a));\n',
         '    if (uFin2.y > 0.0) {                                                // destello diagonal fijo en pantalla\n'
         '        vec2 qs = vec2(rcs * p.x - rsn * p.y, rsn * p.x + rcs * p.y) / max(mn, 1.0);\n'
         '        float sd = dot(qs, vec2(0.7071, -0.7071));\n'
         '        float t1 = (sd + 0.30) / 0.10;\n'
         '        float t2 = (sd + 0.62) / 0.035;\n'
         '        float gl = 0.55 * exp(-t1 * t1) + 0.30 * exp(-t2 * t2);\n'
         '        col = mix(col, vec3(1.0), clamp(uFin2.y * gl * bodyA, 0.0, 0.8));\n'
         '    }\n'
         '    if (mcut > 0.0) col = mix(uCut.rgb, col, bodyA);                    // margen de corte por fuera de la forma\n'
         '    oFragColor = TDOutputSwizzle(vec4(col * a, a + sa * (1.0 - a)));\n')):
        if a not in x:
            print('build5: AVISO, no encuentro en el pixel shader:', a[:50].strip())
        else:
            x = x.replace(a, b, 1)
pd.text = x

mat = comp.op('sticker_mat')
mat.seq.vec.numBlocks = 8
cv = "min(op('util').module.canvas(parent()))"
setpar(mat, 'vec5name', 'uFin')
setexpr(mat, 'vec5valuex', cv + ' * parent().par.Cutmargin')
setexpr(mat, 'vec5valuey', cv + ' * parent().par.Shadowdist')
setexpr(mat, 'vec5valuez', 'max(0.5, ' + cv + ' * parent().par.Shadowblur)')
setexpr(mat, 'vec5valuew', 'parent().par.Shadowopacity')
setpar(mat, 'vec6name', 'uFin2')
setexpr(mat, 'vec6valuex', 'parent().par.Shadowangle * 0.0174533')
setexpr(mat, 'vec6valuey', 'parent().par.Gloss')
setconst(mat, 'vec6valuez', 0)
setconst(mat, 'vec6valuew', 0)
setpar(mat, 'vec7name', 'uCut')
setexpr(mat, 'vec7valuex', 'parent().par.Cutcolorr')
setexpr(mat, 'vec7valuey', 'parent().par.Cutcolorg')
setexpr(mat, 'vec7valuez', 'parent().par.Cutcolorb')
setconst(mat, 'vec7valuew', 0)

try:
    comp.clearScriptErrors(recurse=True)
except Exception:
    pass
op(comp.path + '/param_exec').cook(force=True)
ut.module.init(comp)
print('build5: OK', VERSION)
