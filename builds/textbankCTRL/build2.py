# textbankCTRL -- build2 (1.1.0): Terms por bloque y saltos entre destacados de readGEN
# Ejecutar DENTRO del COMP (Text DAT build2 -> Run Script), despues de build1. Idempotente; conserva el panel y los textos.
# Se monta con assemble.py (build2_src.py + los modulos) -> build2.py. No editar build2.py a mano.
#
#   Texts: cada bloque gana Terms ( palabra | palabra ): los destacados de ese texto para readGEN
#   Highlight: Terms Mode (Manual = no toca; Most Used, Least Used, Longest, Names, Random) para los bloques sin Terms propios
#   Jump: Term Next / Prev (Camera = pulsos Camnext / Camprev de readGEN en Cammode Tour; Highlight = reescribe Terms con una
#         ventana de Window destacados) y Auto Jump cada N beats del reloj del Target
#   terms (modulo comun builds/_shared/termsmod_module.py), bank / parexec_bank / exec_auto al dia; out1 suma term y terms

comp = me.parent()

BANK = '# bank (1.1): banco de textos para liquidtypeGEN / readGEN. Cada bloque de la secuencia Texts (página Texts) es un texto:\n#   Name   = nombre que sale en el menú Preset\n#   Weight = prioridad en Random (0 = nunca sale en Random, 1 = normal, 3 = el triple de probable)\n#   Text   = frases separadas por | (máx. 8, igual que el par Text de liquidtypeGEN)\n#   Terms  = (1.1) destacados de ese texto para readGEN, separados por | ; vacio = se calculan con Highlight (Terms Mode) o no se tocan\n#   Load   = carga ese bloque\n# Cargar = escribir el texto en Target.par.Text. Estado en comp.storage:\n#   tb_index (texto cargado) · tb_turn (último turno de Auto) · tb_quiet (evita recargar al mover el menú)\n# El índice de un texto es el de su bloque: Next/Prev/Preset recorren los bloques en orden y\n# los bloques con Text vacío se saltan. const_state lleva index/count hacia out1.\nimport random\n\nMAX_PHR = 8\n\n\ndef entries(comp):\n\t"""Un (name, weight, text, terms) por bloque de Texts; text vacío = bloque que no se carga."""\n\tout = []\n\tfor k, b in enumerate(comp.seq.Texts.blocks):\n\t\tname = b.par.Name.eval().strip()\n\t\ttext = b.par.Text.eval().strip()\n\t\tterms = b.par.Terms.eval().strip() if hasattr(b.par, \'Terms\') else \'\'\n\t\tout.append((name or \'text %d\' % (k + 1), max(b.par.Weight.eval(), 0.0), text, terms))\n\treturn out\n\n\ndef set_state(comp, name, val):\n\tc = comp.op(\'const_state\')\n\tif c is None:\n\t\treturn\n\tfor k in range(c.seq.const.numBlocks):\n\t\tif getattr(c.par, \'const%dname\' % k).eval() == name:\n\t\t\tp = getattr(c.par, \'const%dvalue\' % k)\n\t\t\tif p.eval() != val:\n\t\t\t\tp.val = val\n\t\t\treturn\n\n\ndef refresh_menu(comp):\n\t"""Rellena el menú Preset con los nombres de los bloques (desde parexec_bank y exec_auto)."""\n\titems = entries(comp)\n\tset_state(comp, \'count\', len(items))\n\tp = comp.par.Preset\n\tnames = [\'%d\' % k for k in range(len(items))] or [\'none\']\n\tlabels = [it[0] for it in items] or [\'(sin textos)\']\n\tif list(p.menuNames) == names and list(p.menuLabels) == labels:\n\t\treturn\n\tkeep = p.menuIndex or 0\n\tcomp.store(\'tb_quiet\', True)\n\tp.menuNames, p.menuLabels = names, labels\n\tp.menuIndex = min(keep, len(names) - 1)\n\tif \'tb_quiet\' in comp.storage:\n\t\tcomp.unstore(\'tb_quiet\')\n\n\ndef current(comp):\n\treturn int(comp.fetch(\'tb_index\', comp.par.Preset.menuIndex or 0, search=False))\n\n\n# ---------------------------------------------------------------------------\n# Destinos (página Outputs): cada bloque de la secuencia Outs escribe algo del texto cargado en un campo de un módulo.\n#   Dest = módulo (vacío = el Target de la página Bank) · Field = su par de texto · Send = qué parte del bloque\n#   (whole / terms / phrase N / random / name) · Join = cómo se unen las frases · On\n# ---------------------------------------------------------------------------\nSENDS = (\'whole\', \'terms\', \'phrase\', \'random\', \'name\')\nJOINS = {\'bar\': \'|\', \'sbar\': \' | \', \'line\': chr(10), \'space\': \' \'}\n\n\ndef _split(s):\n\treturn [t.strip() for t in str(s).split(\'|\') if t.strip()]\n\n\ndef _outs(comp):\n\ttry:\n\t\treturn comp.seq.Outs\n\texcept Exception:\n\t\treturn None\n\n\ndef dests(comp):\n\t"""Destinos activos: [{k, tgt, field, par, send, join, phrase}]; los que no se pueden escribir quedan en warn."""\n\tout, warn = [], []\n\tmain = comp.par.Target.eval()\n\tsq = _outs(comp)\n\tfor k, b in enumerate(sq.blocks if sq is not None else []):\n\t\tif not b.par.On.eval():\n\t\t\tcontinue\n\t\ttgt = b.par.Dest.eval() or main\n\t\tfname = b.par.Field.eval().strip()\n\t\tif tgt is None:\n\t\t\twarn.append(\'out %d: no target\' % (k + 1))\n\t\t\tcontinue\n\t\tpar = getattr(tgt.par, fname, None) if fname else None\n\t\tif par is None or par.readOnly:\n\t\t\twarn.append(\'out %d: %s has no field %r\' % (k + 1, tgt.name, fname))\n\t\t\tcontinue\n\t\tout.append({\'k\': k, \'tgt\': tgt, \'field\': fname, \'par\': par, \'send\': b.par.Send.eval(), \'join\': b.par.Join.eval(),\n\t\t\t\t\t\'phrase\': max(int(b.par.Phrase.eval()), 1)})\n\tseen = {}\n\tfor d in out:\n\t\tkey = (d[\'tgt\'].path, d[\'field\'])\n\t\tif key in seen:\n\t\t\twarn.append(\'out %d writes the same field as out %d (the last one wins)\' % (d[\'k\'] + 1, seen[key] + 1))\n\t\tseen[key] = d[\'k\']\n\treturn out, warn\n\n\ndef field_menu(comp):\n\t"""Menú del Field (compartido por todos los bloques): los pares de texto propios de los módulos de los destinos."""\n\tclass M:\n\t\tpass\n\tm = M()\n\tnames = []\n\ttry:\n\t\ttg = [comp.par.Target.eval()] + [bl.par.Dest.eval() for bl in _outs(comp).blocks]\n\t\tfor t in tg:\n\t\t\tif t is not None:\n\t\t\t\tfor q in t.customPars:\n\t\t\t\t\tif q.style in (\'Str\', \'StrMenu\') and not q.readOnly and q.page.name not in (\'About\', \'Audio\', \'Modulate\') and q.name not in names:\n\t\t\t\t\t\tnames.append(q.name)\n\texcept Exception:\n\t\tpass\n\tm.menuNames = m.menuLabels = names or [\'Text\']\n\treturn m\n\n\ndef refresh_outs(comp):\n\t"""El menú de Field vivo (el par es el mismo para todos los bloques de la secuencia)."""\n\tsq = _outs(comp)\n\tif sq is None:\n\t\treturn\n\twant = "me.op(\'bank\').module.field_menu(me)"\n\tif sq.blocks and sq.blocks[0].par.Field.menuSource != want:\n\t\tsq.blocks[0].par.Field.menuSource = want\n\n\ndef _value(comp, d, items, i):\n\tname, _, text, terms = items[i]\n\tphr = _split(text)\n\tsep = JOINS.get(d[\'join\'], \'|\')\n\tif d[\'send\'] == \'whole\':\n\t\treturn text if d[\'join\'] == \'bar\' else sep.join(phr)\n\tif d[\'send\'] == \'phrase\':\n\t\treturn phr[(d[\'phrase\'] - 1) % len(phr)] if phr else \'\'\n\tif d[\'send\'] == \'random\':\n\t\treturn random.choice(phr) if phr else \'\'\n\tif d[\'send\'] == \'name\':\n\t\treturn name\n\treturn None\n\n\ndef load(comp, i):\n\t"""Carga el texto i en todos los destinos y deja el menú Preset apuntando a él."""\n\titems = entries(comp)\n\tif not items:\n\t\tprint(\'textbankCTRL: sin textos\')\n\t\treturn\n\ti %= len(items)\n\tname, _, text, terms = items[i]\n\tif not text:\n\t\tprint(\'textbankCTRL: %r está vacío\' % name)\n\t\treturn\n\tif len(_split(text)) > MAX_PHR:\n\t\tprint(\'textbankCTRL: %r tiene más de %d frases; liquidtypeGEN usa las %d primeras\' % (name, MAX_PHR, MAX_PHR))\n\tds, warn = dests(comp)\n\tfor d in ds:\n\t\tif d[\'send\'] == \'terms\':\n\t\t\tcontinue\n\t\tv = _value(comp, d, items, i)\n\t\tif v is None:\n\t\t\tcontinue\n\t\tif d[\'field\'] == \'Text\' and getattr(d[\'tgt\'].par, \'Textdat\', None) is not None and d[\'tgt\'].par.Textdat.eval() is not None:\n\t\t\twarn.append(\'%s has a Text DAT set, which wins over Text\' % d[\'tgt\'].name)\n\t\tif str(d[\'par\'].eval()) != v:\n\t\t\td[\'par\'] = getattr(d[\'tgt\'].par, d[\'field\'])\n\t\t\td[\'par\'].val = v\n\tcomp.store(\'tb_index\', i)\n\tcomp.par.Current = name\n\tset_state(comp, \'index\', i)\n\tif comp.par.Preset.menuIndex != i:\n\t\tcomp.store(\'tb_quiet\', True)\n\t\tcomp.par.Preset.menuIndex = i\n\tapply_terms(comp, i)\n\tcomp.par.Outinfo = (\'%d outputs\' % len(ds) if ds else \'no outputs\') + ((\' · \' + \' · \'.join(warn)) if warn else \'\')\n\tif warn:\n\t\tprint(\'textbankCTRL:\', \' | \'.join(warn))\n\n\ndef reapply(comp):\n\t"""Un destino cambió: vuelve a escribir el texto cargado en todos."""\n\tif \'tb_index\' in comp.storage:\n\t\tload(comp, int(comp.storage[\'tb_index\']))\n\telse:\n\t\trefresh_outs(comp)\n\n\ndef step(comp, d):\n\t"""Siguiente (d=1) o anterior (d=-1) bloque con texto, dando la vuelta."""\n\titems = entries(comp)\n\tn = len(items)\n\tfor k in range(1, n + 1):\n\t\ti = (current(comp) + d * k) % n\n\t\tif items[i][2]:\n\t\t\tload(comp, i)\n\t\t\treturn\n\n\ndef pick_random(comp):\n\t"""Aleatorio ponderado por weight, sin repetir el actual si hay alternativa."""\n\titems = entries(comp)\n\tif not items:\n\t\treturn\n\tcur = current(comp)\n\tw = [it[1] if it[2] and k != cur else 0.0 for k, it in enumerate(items)]\n\tif sum(w) <= 0:\n\t\tw = [it[1] if it[2] else 0.0 for it in items]\n\tif sum(w) <= 0:\n\t\treturn\n\tload(comp, random.choices(range(len(items)), weights=w)[0])\n\n\ndef change(comp):\n\tif comp.par.Automode.eval() == \'random\':\n\t\tpick_random(comp)\n\telse:\n\t\tstep(comp, 1)\n\n\n# ---------------------------------------------------------------------------\n# Reloj y golpes\n# ---------------------------------------------------------------------------\ndef beats_now(comp):\n\t"""Beats del reloj del Target (o del primer destino que lo tenga)."""\n\tcands = [comp.par.Target.eval()] + [d[\'tgt\'] for d in dests(comp)[0]]\n\tfor t in cands:\n\t\tif t is not None:\n\t\t\tb = t.fetch(\'lg_beats\', None, search=False)\n\t\t\tif b is not None:\n\t\t\t\treturn b\n\treturn None\n\n\ndef _hits_live(comp):\n\tam = comp.op(\'audiomod\')\n\treturn am is not None and am.module.hits_live(comp)\n\n\ndef _src_beats(comp, par):\n\treturn par is None or par.eval() in (\'beat\', \'both\') or not _hits_live(comp)\n\n\ndef auto_step(comp):\n\t"""Desde exec_auto cada frame: cambia de texto cada Everybeats beats."""\n\tp = comp.par\n\tif not p.Auto.eval() or not _src_beats(comp, getattr(p, \'Autosource\', None)):\n\t\treturn\n\tbeats = beats_now(comp)\n\tif beats is None:\n\t\treturn\n\tturn = int(beats // max(int(p.Everybeats.eval()), 1))\n\tlast = comp.fetch(\'tb_turn\', None, search=False)\n\tif last == turn:\n\t\treturn\n\tcomp.store(\'tb_turn\', turn)\n\tif last is None:                       # recién activado: espera al siguiente turno\n\t\treturn\n\tchange(comp)\n\n\ndef on_hit(comp):\n\t"""Golpe de audio (lo llama util.on_hit_extra tras contarlo audiomod): cambia de texto cada Autohits golpes y salta de destacado cada Jumphits."""\n\tp = comp.par\n\tif not getattr(p, \'Audio\', None) or not p.Audio.eval() or not _hits_live(comp):\n\t\treturn\n\tn = comp.op(\'audiomod\').module.state(comp).get(\'hits\', 0)\n\tif p.Auto.eval() and p.Autosource.eval() in (\'hit\', \'both\') and n % max(int(p.Autohits.eval()), 1) == 0:\n\t\tchange(comp)\n\tif p.Jumpauto.eval() and p.Jumpsource.eval() in (\'hit\', \'both\') and n % max(int(p.Jumphits.eval()), 1) == 0:\n\t\tjump(comp, 1)\n\n\n# ---------------------------------------------------------------------------\n# Terms: destacados por bloque y saltos entre ellos (destinos con Send = terms)\n# ---------------------------------------------------------------------------\nTERMS_PARS = (\'Termsmode\', \'Termscount\', \'Termsminlen\', \'Termsstop\', \'Termsorder\', \'Termsseed\')\n\n\ndef term_dests(comp):\n\treturn [d for d in dests(comp)[0] if d[\'send\'] == \'terms\']\n\n\ndef apply_terms(comp, i):\n\t"""Calcula (o toma del bloque) los destacados del texto i y los escribe en los destinos Highlights. Sin Terms en el bloque y con\n\tTerms Mode = Manual no toca nada, como la 1.0."""\n\ttd = term_dests(comp)\n\tif not td:\n\t\tcomp.par.Jumpinfo = \'(no Highlights output)\'\n\t\treturn\n\titems = entries(comp)\n\tif not items:\n\t\treturn\n\tname, _, text, terms = items[i % len(items)]\n\tmine = _split(terms)\n\tmode = comp.par.Termsmode.eval()\n\tif mine:\n\t\tlst = mine\n\telif mode != \'manual\' and text:\n\t\tp = comp.par\n\t\tlst, _info = comp.op(\'terms\').module.analyze(text.replace(\'|\', chr(10)), mode, int(p.Termscount.eval()), int(p.Termsminlen.eval()),\n\t\t\t\t\t\t\t\t\t\t\t\t\t p.Termsstop.eval(), p.Termsorder.eval(), int(p.Termsseed.eval()), \'\')\n\telse:\n\t\tcomp.store(\'tb_terms\', _split(td[0][\'par\'].eval()))     # a mano: los saltos usan los que ya tiene el destino\n\t\tcomp.store(\'tb_ti\', 0)\n\t\tinfo(comp)\n\t\treturn\n\tcomp.store(\'tb_terms\', lst)\n\tcomp.store(\'tb_ti\', 0)\n\twrite_terms(comp)\n\n\ndef write_terms(comp):\n\t"""Escribe en cada destino Highlights la lista del bloque (Jump = Camera) o la ventana de Window destacados desde el actual (Jump = Highlight)."""\n\ttd = term_dests(comp)\n\tif not td:\n\t\treturn\n\tlst = list(comp.fetch(\'tb_terms\', [], search=False))\n\tif comp.par.Jumpmode.eval() == \'highlight\' and lst:\n\t\tk = max(1, int(comp.par.Window.eval()))\n\t\ti = int(comp.fetch(\'tb_ti\', 0, search=False)) % len(lst)\n\t\tlst = [lst[(i + j) % len(lst)] for j in range(min(k, len(lst)))]\n\tfor d in td:\n\t\tout = JOINS.get(d[\'join\'], \' | \').join(lst)\n\t\tif str(d[\'par\'].eval()) != out:\n\t\t\td[\'par\'].val = out\n\tcomp.par.Termsout = (JOINS.get(td[0][\'join\'], \' | \')).join(lst)\n\tinfo(comp)\n\n\ndef info(comp):\n\tlst = comp.fetch(\'tb_terms\', [], search=False)\n\ti = int(comp.fetch(\'tb_ti\', 0, search=False))\n\tset_state(comp, \'terms\', len(lst))\n\tset_state(comp, \'term\', i % len(lst) if lst else 0)\n\tcomp.par.Jumpinfo = (\'%d / %d  %s\' % (i % len(lst) + 1, len(lst), lst[i % len(lst)])) if lst else \'(no terms)\'\n\n\ndef jump(comp, d):\n\t"""Termnext / Termprev: Camera = pulso Camnext / Camprev de cada módulo con destino Highlights (readGEN en Cammode Tour); Highlight = reescribe\n\tlos Terms con la ventana desplazada d destacados."""\n\ttd = term_dests(comp)\n\tif not td:\n\t\tcomp.par.Jumpinfo = \'(no Highlights output)\'\n\t\treturn\n\tif comp.par.Jumpmode.eval() == \'camera\':\n\t\tseen, msg = set(), \'camera \' + (\'next\' if d > 0 else \'previous\')\n\t\tfor x in td:\n\t\t\ttgt = x[\'tgt\']\n\t\t\tif tgt.path in seen:\n\t\t\t\tcontinue\n\t\t\tseen.add(tgt.path)\n\t\t\tq = getattr(tgt.par, \'Camnext\' if d > 0 else \'Camprev\', None)\n\t\t\tif q is None:\n\t\t\t\tmsg = \'%s has no camera pulses\' % tgt.name\n\t\t\t\tcontinue\n\t\t\tif getattr(tgt.par, \'Cammode\', None) is not None and tgt.par.Cammode.eval() != \'tour\':\n\t\t\t\tmsg = \'set %s Cammode to Tour (camera does not move in Manual)\' % tgt.name\n\t\t\tq.pulse()\n\t\tcomp.par.Jumpinfo = msg\n\t\treturn\n\tlst = comp.fetch(\'tb_terms\', [], search=False)\n\tif not lst:\n\t\tcomp.store(\'tb_terms\', _split(td[0][\'par\'].eval()))\n\t\tlst = comp.fetch(\'tb_terms\', [], search=False)\n\tif not lst:\n\t\tcomp.par.Jumpinfo = \'(no terms)\'\n\t\treturn\n\tcomp.store(\'tb_ti\', (int(comp.fetch(\'tb_ti\', 0, search=False)) + d) % len(lst))\n\twrite_terms(comp)\n\n\ndef reroll(comp):\n\tcomp.par.Termsseed = int(comp.par.Termsseed.eval()) + 1\n\tapply_terms(comp, current(comp))\n\n\ndef auto_jump(comp):\n\t"""Desde exec_auto: salta de destacado cada Jumpevery beats (turno propio, no el del cambio de texto)."""\n\tp = comp.par\n\tif not p.Jumpauto.eval() or not _src_beats(comp, getattr(p, \'Jumpsource\', None)):\n\t\treturn\n\tbeats = beats_now(comp)\n\tif beats is None:\n\t\treturn\n\tturn = int(beats // max(int(p.Jumpevery.eval()), 1))\n\tlast = comp.fetch(\'tb_jturn\', None, search=False)\n\tif last == turn:\n\t\treturn\n\tcomp.store(\'tb_jturn\', turn)\n\tif last is None:\n\t\treturn\n\tjump(comp, 1)\n'
PAREXEC = "def onValueChange(par, prev):\n\tcomp = par.owner\n\tbank = op('bank').module\n\tsq = par.sequence\n\tif sq is not None and sq.name == 'Outs':               # destinos: añadidos, quitados o editados\n\t\tbank.refresh_outs(comp)\n\t\tbank.reapply(comp)\n\telif par.name == 'Outs':\n\t\tbank.refresh_outs(comp)\n\telif sq is not None or par.name == 'Texts':   # bloques añadidos, quitados o editados\n\t\tbank.refresh_menu(comp)\n\t\tif par.name.endswith('terms') and par.sequenceBlock is not None and par.sequenceBlock.index == bank.current(comp):\n\t\t\tbank.apply_terms(comp, par.sequenceBlock.index)   # editó los Terms del texto cargado\n\telif par.name == 'Preset':\n\t\tif comp.fetch('tb_quiet', False, search=False):\n\t\t\tcomp.unstore('tb_quiet')\n\t\telif comp.par.Loadonselect.eval():\n\t\t\tbank.load(comp, par.menuIndex)\n\telif par.name in ('Auto', 'Everybeats', 'Autosource'):\n\t\tcomp.unstore('tb_turn')\n\telif par.name in ('Jumpauto', 'Jumpevery', 'Jumpsource'):\n\t\tcomp.unstore('tb_jturn')\n\telif par.name in bank.TERMS_PARS:\n\t\tif par.name != 'Termsmode' or par.eval() != 'manual':\n\t\t\tbank.apply_terms(comp, bank.current(comp))\n\telif par.name in ('Jumpmode', 'Window'):\n\t\tbank.write_terms(comp)\n\telif par.name == 'Target':\n\t\tbank.reapply(comp)\n\treturn\n\ndef onPulse(par):\n\tcomp = par.owner\n\tbank = op('bank').module\n\tif par.sequenceBlock is not None:                     # Load de un bloque de Texts\n\t\tbank.load(comp, par.sequenceBlock.index)\n\telif par.name == 'Load':\n\t\tbank.load(comp, comp.par.Preset.menuIndex or 0)\n\telif par.name == 'Next':\n\t\tbank.step(comp, 1)\n\telif par.name == 'Prev':\n\t\tbank.step(comp, -1)\n\telif par.name == 'Random':\n\t\tbank.pick_random(comp)\n\telif par.name == 'Termnext':\n\t\tbank.jump(comp, 1)\n\telif par.name == 'Termprev':\n\t\tbank.jump(comp, -1)\n\telif par.name == 'Reroll':\n\t\tbank.reroll(comp)\n\treturn\n\ndef onValuesChanged(changes):\n\treturn\n\ndef onExpressionChange(par, val, prev):\n\treturn\n\ndef onExportChange(par, val, prev):\n\treturn\n\ndef onEnableChange(par, val, prev):\n\treturn\n\ndef onModeChange(par, val, prev):\n\treturn\n"
EXEC = "def onStart():\n\treturn\n\ndef onCreate():\n\treturn\n\ndef onExit():\n\treturn\n\ndef onFrameStart(frame):\n\tbank = op('bank').module\n\tbank.refresh_menu(parent())\n\tbank.refresh_outs(parent())   # red de seguridad: bloques recién añadidos no siempre avisan a parexec_bank\n\tbank.auto_step(parent())\n\tbank.auto_jump(parent())\n\treturn\n\ndef onFrameEnd(frame):\n\treturn\n\ndef onPlayStateChange(state):\n\treturn\n\ndef onDeviceChange():\n\treturn\n\ndef onProjectPreSave():\n\treturn\n\ndef onProjectPostSave():\n\treturn\n"
TERMS = '# termsmod: analizador de destacados (Terms de readGEN) a partir de un texto. Python puro, sin TouchDesigner: se inserta como Text DAT\n# `terms` en sourceCTRL (y, en la 1.1, en textbankCTRL) y se prueba fuera de TD.\n#\n#   analyze(text, mode, count, minlen, stop, order, seed, manual) -> (lista de terminos, info)\n#\n#   mode   most (las mas usadas) · least (las menos usadas: primero las que salen una vez; entre ellas, al azar segun seed) ·\n#          longest · names (palabras con mayuscula a mitad de frase) · random\n#   stop   auto (idioma por las palabras vacias que mas aparecen) · ca · es · en · none\n#   order  text (como salen en el texto: la camara lee de izquierda a derecha) · score (por puntuacion) · shuffle\n#   manual terminos propios separados por | que van delante, sin repetirse\n#\n# Normaliza como readGEN (sin tildes ni mayusculas, l.l = l·l): lo que se escribe en Terms se encuentra tal cual en el texto.\n# Un apostrofo separa palabras (l\'ordre -> ordre). Sin lematizar: festa y festes cuentan por separado.\nimport re, random, unicodedata\nfrom collections import Counter\n\nTOKEN = re.compile(r\'[^\\W\\d_]+(?:·[^\\W\\d_]+)*\')\nMODES = (\'most\', \'least\', \'longest\', \'names\', \'random\')\n\n_STOP_SRC = {\n\t\'ca\': \'el la els les un una uns unes i o u de del dels al als amb per pel pels que qui com quan on no ni si ja mes molt molta molts \'\n\t\t  \'moltes tot tots tota totes aixo allo aquest aquesta aquests aquestes aquell aquella aquells aquelles es se em et ens us li hi ho en \'\n\t\t  \'mai pero doncs perque fins sobre sota entre cap seu seva seus seves meu meva meus meves teu teva nostre nostra vostre vostra \'\n\t\t  \'son era eren ser estat esta estan va van vaig fer fa fan pot poden pots hi ha han he has hem heu hauria haver havia anar \'\n\t\t  \'tambe sempre mai aqui alli ara abans despres cada altre altra altres mateix mateixa algun alguna alguns algunes ningu res \'\n\t\t  \'des durant vers cap sense segons tan tant tanta tants tantes massa gaire poc poca pocs poques\',\n\t\'es\': \'el la los las un una unos unas y o u de del al a en con por para que quien como cuando donde no ni si ya mas muy mucho mucha \'\n\t\t  \'muchos muchas todo todos toda todas esto eso aquello este esta estos estas ese esa esos esas aquel aquella aquellos aquellas se me \'\n\t\t  \'te nos os le les lo mi tu su sus mis tus nuestro nuestra vuestro vuestra es son era eran ser estado esta estan fue fueron hay ha \'\n\t\t  \'han he has hemos pero porque pues hasta sobre bajo entre sin tambien siempre nunca aqui alli ahora antes despues cada otro otra \'\n\t\t  \'otros otras mismo misma algun alguna algunos algunas nadie nada desde durante hacia segun tan tanto tanta tantos tantas poco poca \'\n\t\t  \'pocos pocas hacer hace puede pueden haber habia ir\',\n\t\'en\': \'the a an and or of to in on at by for with from as is are was were be been being it its this that these those he she they we \'\n\t\t  \'you i his her their our your my me him them us not no but if then so than too very can will would should could may might must \'\n\t\t  \'have has had do does did there here which who whom whose what when where why how all any each every more most other some such \'\n\t\t  \'only own same into over under about after before between through during without within also just now ever never again once \'\n\t\t  \'out up down off both few many much one two\',\n}\n\n\ndef norm(w):\n\t"""Sin tildes ni mayusculas, ŀ -> l·, ligaduras abiertas (como la busqueda de readGEN)."""\n\tw = unicodedata.normalize(\'NFKD\', w.replace(\'ŀ\', \'l·\').replace(\'Ŀ\', \'L·\'))\n\tw = \'\'.join(c for c in w if not unicodedata.combining(c)).casefold()\n\treturn w.replace(\'ß\', \'ss\').replace(\'æ\', \'ae\').replace(\'œ\', \'oe\').replace(\'ø\', \'o\').replace(\'ł\', \'l\')\n\n\nSTOP = {k: frozenset(norm(x) for x in v.split()) for k, v in _STOP_SRC.items()}\n\n\ndef detect_lang(norms):\n\t"""ca / es / en por cuantas palabras vacias de cada lista aparecen; \'none\' si ninguna llega al 4 % de las palabras."""\n\tif not norms:\n\t\treturn \'none\'\n\tbest, hits = \'none\', 0\n\tfor lang, sw in STOP.items():\n\t\th = sum(1 for n in norms if n in sw)\n\t\tif h > hits:\n\t\t\tbest, hits = lang, h\n\treturn best if hits >= max(2, 0.04 * len(norms)) else \'none\'\n\n\ndef _scan(text):\n\t"""Texto -> lista de (superficie, normalizada, empieza frase)."""\n\tout = []\n\tfor para in re.split(r\'[|\\n]+\', str(text)):\n\t\tpara = re.sub(r\'(?<=[lL])\\.(?=[lL])\', \'·\', para)      # il.lusio = il·lusio (como la busqueda de readGEN; misma longitud)\n\t\tlast_end, sent = None, True\n\t\tfor m in TOKEN.finditer(para):\n\t\t\tif last_end is not None and re.search(r\'[.!?…:]\', para[last_end:m.start()]):\n\t\t\t\tsent = True\n\t\t\tout.append((m.group(), norm(m.group()), sent))\n\t\t\tsent = False\n\t\t\tlast_end = m.end()\n\treturn out\n\n\ndef analyze(text, mode=\'most\', count=6, minlen=4, stop=\'auto\', order=\'text\', seed=0, manual=\'\'):\n\ttoks = _scan(text)\n\tlang = detect_lang([t[1] for t in toks]) if stop == \'auto\' else (stop if stop in STOP else \'none\')\n\tsw = STOP.get(lang, frozenset())\n\tstats = {}\n\tfor i, (surf, n, sent) in enumerate(toks):\n\t\tif len(n.replace(\'·\', \'\')) < minlen or n in sw:\n\t\t\tcontinue\n\t\ts = stats.get(n)\n\t\tif s is None:\n\t\t\ts = stats[n] = {\'n\': 0, \'first\': i, \'cap\': 0, \'mid\': 0, \'forms\': Counter()}\n\t\ts[\'n\'] += 1\n\t\ts[\'forms\'][surf.casefold()] += 1\n\t\tif not sent:                       # a mitad de frase: ahi la mayuscula dice algo\n\t\t\ts[\'mid\'] += 1\n\t\t\tif surf[:1].isupper():\n\t\t\t\ts[\'cap\'] += 1\n\tkeys = list(stats)\n\tL = lambda k: len(k.replace(\'·\', \'\'))\n\tif mode == \'most\':\n\t\tkeys.sort(key=lambda k: (-stats[k][\'n\'], -L(k), stats[k][\'first\']))\n\telif mode == \'least\':                   # las mas raras; entre las que empatan (casi todas salen una vez), al azar segun Seed\n\t\trnd = random.Random(int(seed))\n\t\ttie = {k: rnd.random() for k in keys}\n\t\tkeys.sort(key=lambda k: (stats[k][\'n\'], tie[k]))\n\telif mode == \'longest\':\n\t\tkeys.sort(key=lambda k: (-L(k), stats[k][\'first\']))\n\telif mode == \'names\':\n\t\tkeys = [k for k in keys if stats[k][\'cap\'] > 0 and stats[k][\'cap\'] * 2 >= stats[k][\'mid\']]\n\t\tkeys.sort(key=lambda k: (-stats[k][\'cap\'], stats[k][\'first\']))\n\telif mode == \'random\':\n\t\trandom.Random(int(seed)).shuffle(keys)\n\tpicked = keys[:max(0, int(count))]\n\tif order == \'text\':\n\t\tpicked.sort(key=lambda k: stats[k][\'first\'])\n\telif order == \'shuffle\':\n\t\trandom.Random(int(seed) + 7919).shuffle(picked)\n\tmine = [t.strip() for t in str(manual).split(\'|\') if t.strip()]\n\thave = {norm(t) for t in mine}\n\tterms = mine + [stats[k][\'forms\'].most_common(1)[0][0] for k in picked if k not in have]\n\treturn terms, {\'lang\': lang, \'words\': len(toks), \'candidates\': len(stats), \'picked\': len(picked)}\n'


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
	o.viewer = True
	return o

def snapshot(pages):
	saved = {}
	for pg in comp.customPages:
		if pg.name in pages:
			for p in pg.pars:
				if p.readOnly or p.style in ('Pulse', 'Momentary', 'Sequence') or p.sequence is not None:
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
			else:
				p.val = val
		except Exception as e:
			print('restore: AVISO', name, e)

if comp.op('bank') is None:
	raise Exception('build2: ejecuta build1 antes')

# ---------------------------------------------------------------------------
# 1. Parametros
# ---------------------------------------------------------------------------
texts = []
for b in comp.seq.Texts.blocks:
	texts.append((b.par.Name.eval(), b.par.Weight.eval(), b.par.Text.eval(), b.par.Terms.eval() if hasattr(b.par, 'Terms') else ''))
saved = snapshot(('Highlight', 'Jump'))
for pg in list(comp.customPages):
	if pg.name in ('Texts', 'Highlight', 'Jump'):
		pg.destroy()

pg = comp.appendCustomPage('Texts')
pg.appendSequence('Texts', label='Texts')
pg.appendStr('Name', label='Name')
p = pg.appendFloat('Weight', label='Weight (Random)')[0]
p.min, p.clampMin, p.normMin, p.normMax, p.clampMax = 0, True, 0, 5, False
p.default = 1
pg.appendStr('Text', label='Text ( frase|frase )')
pg.appendStr('Terms', label='Highlights ( word | word )')
pg.appendPulse('Play', label='Load')
comp.seq.Texts.blockSize = 5
comp.seq.Texts.numBlocks = len(texts)
for k, (n, w, t, tm) in enumerate(texts):
	getattr(comp.par, 'Texts%dname' % k).val = n
	getattr(comp.par, 'Texts%dweight' % k).val = w
	getattr(comp.par, 'Texts%dtext' % k).val = t
	getattr(comp.par, 'Texts%dterms' % k).val = tm

NOT_MANUAL = "me.par.Termsmode.eval() != 'manual'"
pg = comp.appendCustomPage('Highlight')
p = pg.appendMenu('Termsmode', label='Terms Mode')[0]
p.menuNames = ['manual', 'most', 'least', 'longest', 'names', 'random']
p.menuLabels = ['Manual (only the Highlights of each text)', 'Most Used', 'Least Used', 'Longest', 'Names (capitalized)', 'Random']
p.default = p.val = 'manual'
p = pg.appendInt('Termscount', label='Count')[0]
p.min, p.clampMin, p.normMin, p.normMax, p.clampMax = 1, True, 1, 24, False
p.default = p.val = 6; p.enableExpr = NOT_MANUAL
p = pg.appendInt('Termsminlen', label='Min Length')[0]
p.min, p.clampMin, p.normMin, p.normMax, p.clampMax = 2, True, 2, 10, False
p.default = p.val = 4; p.enableExpr = NOT_MANUAL
p = pg.appendMenu('Termsstop', label='Skip Common Words')[0]
p.menuNames, p.menuLabels = ['auto', 'ca', 'es', 'en', 'none'], ['Auto (detect language)', 'Catal\u00e0', 'Castellano', 'English', 'None']
p.default = p.val = 'auto'; p.enableExpr = NOT_MANUAL
p = pg.appendMenu('Termsorder', label='Order')[0]
p.menuNames, p.menuLabels = ['text', 'score', 'shuffle'], ['As in the Text (left to right)', 'By Score', 'Shuffle']
p.default = p.val = 'text'; p.enableExpr = NOT_MANUAL
p = pg.appendInt('Termsseed', label='Seed')[0]
p.min, p.clampMin, p.normMin, p.normMax, p.clampMax = 0, True, 0, 100, False
p.default = p.val = 0
p.enableExpr = "me.par.Termsmode.eval() in ('random', 'least') or (me.par.Termsmode.eval() != 'manual' and me.par.Termsorder.eval() == 'shuffle')"
pg.appendPulse('Reroll', label='Reroll (Seed + 1)')
p = pg.appendStr('Termsout', label='Terms Written')[0]; p.default = p.val = ''; p.readOnly = True; p.startSection = True

pg = comp.appendCustomPage('Jump')
p = pg.appendMenu('Jumpmode', label='Jump Mode')[0]
p.menuNames, p.menuLabels = ['camera', 'highlight'], ['Camera (Next / Previous of the Target)', 'Highlight (Terms window)']
p.default = p.val = 'camera'
p = pg.appendInt('Window', label='Window (terms shown)')[0]
p.min, p.clampMin, p.normMin, p.normMax, p.clampMax = 1, True, 1, 8, False
p.default = p.val = 1
p.enableExpr = "me.par.Jumpmode.eval() == 'highlight'"
p = pg.appendPulse('Termprev', label='Term Prev')[0]; p.startSection = True
pg.appendPulse('Termnext', label='Term Next')
p = pg.appendToggle('Jumpauto', label='Auto Jump')[0]; p.default = p.val = False; p.startSection = True
p = pg.appendInt('Jumpevery', label='Every N Beats')[0]
p.min, p.clampMin, p.normMin, p.normMax, p.clampMax = 1, True, 1, 32, False
p.default = p.val = 4
p.enableExpr = 'me.par.Jumpauto.eval()'
p = pg.appendStr('Jumpinfo', label='Term')[0]; p.default = p.val = ''; p.readOnly = True; p.startSection = True
restore(saved)
try:
	comp.sortCustomPages('Bank', 'Texts', 'Highlight', 'Jump', 'About')
except Exception as e:
	print('build2: AVISO, no se pudo ordenar las paginas:', e)
if getattr(comp.par, 'Version', None) is not None:
	comp.par.Version.readOnly = False
	comp.par.Version.default = comp.par.Version.val = '1.1.0'
	comp.par.Version.readOnly = True
print('build2: parametros OK (%d textos)' % len(texts))

# ---------------------------------------------------------------------------
# 2. Logica
# ---------------------------------------------------------------------------
t = make(textDAT, 'terms', 700, 0)
setpar(t, 'language', 'python')
t.text = TERMS
comp.op('bank').text = BANK
comp.op('parexec_bank').text = PAREXEC
comp.op('exec_auto').text = EXEC
cs = comp.op('const_state')
names = [getattr(cs.par, 'const%dname' % k).eval() for k in range(cs.seq.const.numBlocks)]
for n in ('term', 'terms'):
	if n not in names:
		cs.seq.const.numBlocks = len(names) + 1
		setpar(cs, 'const%dname' % len(names), n)
		names.append(n)
comp.op('bank').module.refresh_menu(comp)

# ---------------------------------------------------------------------------
# 3. Listo para exportar
# ---------------------------------------------------------------------------
changed = []
for pg in comp.customPages:
	for p in pg.pars:
		if p.style in ('Pulse', 'Momentary', 'Sequence') or p.readOnly or p.mode != ParMode.CONSTANT:
			continue
		if p.default != p.val:
			p.default = p.val
			changed.append(p.name)
print('build2: defaults actualizados:', changed if changed else 'ninguno')
comp.clearScriptErrors(recurse=True)
comp.showCustomOnly = True
print('build2: hecho')
