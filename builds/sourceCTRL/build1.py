# sourceCTRL -- build1: trae texto de una fuente (Wikipedia, archivo local, portapapeles) y lo escribe en el Text de un readGEN (fase 1)
# Ejecutar DENTRO del COMP (Text DAT build1 -> Run Script). Idempotente; conserva el panel.
# Este archivo se monta con assemble.py (build1_src.py + los modulos) -> build1.py. No editar build1.py a mano.
#
#   core (modulo Python): request / poll / apply, menus, recorte, cache sin conexion
#   prov_wikipedia, prov_local (modulos): un proveedor cada uno (contrato en la cabecera de core)
#   parexec_source (Parameter Execute, OP = ..): pulsos Fetch / Prev / Next / Random y cambios de Provider / Mode / Query / File
#   exec_poll (Execute, Frame Start apagado): lo enciende core mientras hay una descarga en un hilo
#   const_state -> out1 (Out CHOP): busy, ok, chars, count, index

comp = me.parent()

CORE = '# core: nucleo de sourceCTRL. Trae un texto de un proveedor (Text DATs prov_*) y lo escribe en Target.par.Text (readGEN).\n#\n# Contrato de un proveedor (Text DAT prov_<nombre>, usado como modulo):\n#   LABEL, ORDER, THREADED (True = descarga en un hilo), QUERY_PAR (\'Query\' o \'File\': el par de Source que usa),\n#   MODES = [(nombre, etiqueta)], LICENSE\n#   items(mode, query, ctx)                  -> lista de elementos (articulos, archivos...); [\'\'] si el modo no los usa\n#   get(mode, item, lang, length, ctx)       -> {\'title\',\'text\',\'lang\',\'credit\',\'license\',\'url\'}   (en el hilo si THREADED:\n#                                               solo Python puro, sin tocar TouchDesigner; ctx es un dict simple)\n#\n# Estado en comp.storage: sc_index (elemento actual). Trabajos en curso en JOBS (dict del modulo por ruta del COMP).\nimport json, os, re, time, random, hashlib, threading, glob, ssl\nimport urllib.request, urllib.error\n\nUA = \'sourceCTRL/1.0 (TouchDesigner module)\'    # nombre generico de cliente (sin datos personales)\n_NET = {\'ctx\': None}    # contexto SSL de reserva (ver http_get)\nJOBS = {}             # ruta del COMP -> {\'id\', \'state\', \'result\', \'err\', \'t0\', \'args\'}\nTIMEOUT = 45.0          # segundos de espera de un trabajo\nHARD_MAX = 8000         # tope duro de caracteres de readGEN\nSENT = re.compile(r\'[.!?…»”"](?=\\s|$)\')\n\n\n# ---------------------------------------------------------------------------\n# utilidades\n# ---------------------------------------------------------------------------\ndef status(comp, msg):\n\tcomp.par.Status = msg\n\n\ndef set_state(comp, name, val):\n\tc = comp.op(\'const_state\')\n\tif c is None:\n\t\treturn\n\tfor k in range(c.seq.const.numBlocks):\n\t\tif getattr(c.par, \'const%dname\' % k).eval() == name:\n\t\t\tp = getattr(c.par, \'const%dvalue\' % k)\n\t\t\tif p.eval() != val:\n\t\t\t\tp.val = val\n\t\t\treturn\n\n\ndef providers(comp):\n\tout = []\n\tfor c in comp.children:\n\t\tif c.name.startswith(\'prov_\') and c.family == \'DAT\':\n\t\t\ttry:\n\t\t\t\tm = c.module\n\t\t\t\tout.append((getattr(m, \'ORDER\', 50), c.name[5:], getattr(m, \'LABEL\', c.name[5:])))\n\t\t\texcept Exception as e:\n\t\t\t\tprint(\'sourceCTRL: %s no compila: %s\' % (c.name, e))\n\treturn [(n, l) for _, n, l in sorted(out)]\n\n\ndef pmod(comp):\n\td = comp.op(\'prov_\' + str(comp.par.Provider.eval()))\n\treturn d.module if d is not None else None\n\n\ndef refresh_menus(comp):\n\t"""Provider = los prov_* presentes; Mode = los del proveedor elegido (se conserva el valor si sigue valiendo)."""\n\tpr = providers(comp)\n\tnames = [n for n, _ in pr] or [\'none\']\n\tlabels = [l for _, l in pr] or [\'(no providers)\']\n\tp = comp.par.Provider\n\tif list(p.menuNames) != names or list(p.menuLabels) != labels:\n\t\tkeep = p.eval()\n\t\tp.menuNames, p.menuLabels = names, labels\n\t\tp.val = keep if keep in names else names[0]\n\tm = pmod(comp)\n\tmodes = list(getattr(m, \'MODES\', [])) or [(\'none\', \'(none)\')]\n\tnames = [n for n, _ in modes]\n\tlabels = [l for _, l in modes]\n\tp = comp.par.Mode\n\tif list(p.menuNames) != names or list(p.menuLabels) != labels:\n\t\tkeep = p.eval()\n\t\tp.menuNames, p.menuLabels = names, labels\n\t\tp.val = keep if keep in names else names[0]\n\n\ndef target(comp):\n\tt = comp.par.Target.eval()\n\tif t is None:\n\t\tstatus(comp, \'No Target: drag a readGEN onto Target\')\n\t\tset_state(comp, \'ok\', 0)\n\t\treturn None\n\tif getattr(t.par, \'Text\', None) is None:\n\t\tstatus(comp, \'%s has no Text parameter (is it a readGEN?)\' % t.name)\n\t\tset_state(comp, \'ok\', 0)\n\t\treturn None\n\treturn t\n\n\ndef query(comp, m=None):\n\tm = m or pmod(comp)\n\tname = getattr(m, \'QUERY_PARS\', {}).get(str(comp.par.Mode.eval())) or getattr(m, \'QUERY_PAR\', \'Query\')   # un modo puede tener su propio campo (Date)\n\tp = getattr(comp.par, name, None)\n\tif p is None:\n\t\tp = comp.par.Query\n\treturn str(p.eval())\n\n\ndef _roots_only_context():\n\t"""Contexto SSL con solo las raices de confianza de Windows. El de por defecto tambien carga el almacen de intermedios,\n\ty un certificado caducado ahi (medido en este ordenador) rompe cualquier conexion con \'certificate has expired\'."""\n\tc = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)\n\tc.verify_mode = ssl.CERT_REQUIRED\n\tc.check_hostname = True\n\tfor der, enc, _trust in ssl.enum_certificates(\'ROOT\'):\n\t\tif enc == \'x509_asn\':\n\t\t\ttry:\n\t\t\t\tc.load_verify_locations(cadata=ssl.DER_cert_to_PEM_cert(der))\n\t\t\texcept Exception:\n\t\t\t\tpass\n\treturn c\n\n\ndef http_get(url, timeout=10, accept=\'application/json\'):\n\t"""GET -> texto. Segura para llamar desde un hilo. La verificacion del certificado siempre esta activa: si el contexto normal\n\tfalla por un certificado caducado del sistema, se repite con las raices de Windows."""\n\treq = urllib.request.Request(url, headers={\'User-Agent\': UA, \'Accept\': accept})\n\tctx = _NET[\'ctx\']\n\ttry:\n\t\twith urllib.request.urlopen(req, timeout=timeout, context=ctx) as r:\n\t\t\treturn r.read().decode(\'utf-8\')\n\texcept urllib.error.URLError as e:\n\t\tif ctx is None and isinstance(getattr(e, \'reason\', None), ssl.SSLCertVerificationError) and hasattr(ssl, \'enum_certificates\'):\n\t\t\t_NET[\'ctx\'] = _roots_only_context()\n\t\t\twith urllib.request.urlopen(req, timeout=timeout, context=_NET[\'ctx\']) as r:\n\t\t\t\treturn r.read().decode(\'utf-8\')\n\t\traise\n\n\ndef ctx_of(comp):\n\t"""Datos simples para el proveedor (puede correr en un hilo): nada de objetos de TouchDesigner."""\n\tclip = \'\'\n\tif comp.par.Mode.eval() == \'clipboard\':\n\t\ttry:\n\t\t\tclip = ui.clipboard or \'\'\n\t\texcept Exception:\n\t\t\tclip = \'\'\n\treturn {\'clipboard\': clip, \'minchars\': int(comp.par.Minchars.eval()), \'http\': http_get}\n\n\ndef items(comp):\n\tm = pmod(comp)\n\tif m is None:\n\t\treturn []\n\ttry:\n\t\tits = m.items(comp.par.Mode.eval(), query(comp, m), ctx_of(comp))\n\texcept Exception as e:\n\t\tstatus(comp, \'ERROR: \' + str(e))\n\t\treturn []\n\tset_state(comp, \'count\', len(its))\n\treturn its\n\n\ndef cur(comp):\n\treturn int(comp.fetch(\'sc_index\', 0, search=False))\n\n\ndef reset_index(comp):\n\tcomp.store(\'sc_index\', 0)\n\tcomp.par.Item = \'\'\n\n\n# ---------------------------------------------------------------------------\n# texto: parrafos, recorte\n# ---------------------------------------------------------------------------\ndef to_paragraphs(raw):\n\t"""Texto -> lista de parrafos. Cada linea es un parrafo; un | del origen (que en readGEN es salto de parrafo) pasa a /."""\n\ts = str(raw).replace(\'\\r\\n\', \'\\n\').replace(\'\\r\', \'\\n\').replace(\'\\t\', \' \').replace(\'|\', \'/\')\n\tout = []\n\tfor ln in s.split(\'\\n\'):\n\t\tln = re.sub(r\'[ \xa0]+\', \' \', ln).strip()\n\t\tif ln:\n\t\t\tout.append(ln)\n\treturn out\n\n\ndef cut_sentence(s, limit):\n\t"""s cortado en el ultimo fin de frase dentro de limit; sin fin de frase, en la ultima palabra (con ...)."""\n\tif len(s) <= limit:\n\t\treturn s\n\tw = s[:limit + 1]\n\tms = [m for m in SENT.finditer(w) if m.end() <= limit]\n\tif ms and ms[-1].end() > limit * 0.4:\n\t\treturn w[:ms[-1].end()]\n\tk = w[:limit].rfind(\' \')\n\treturn (w[:k] if k > 0 else w[:limit]).rstrip(\' ,;:\') + \'…\'\n\n\ndef fit(paras, budget):\n\t"""Parrafos que caben en budget caracteres (unidos con |); el ultimo, cortado en frase. -> (lista, recortado)"""\n\tout, used = [], 0\n\tfor p in paras:\n\t\tadd = len(p) + (1 if out else 0)\n\t\tif used + add <= budget:\n\t\t\tout.append(p)\n\t\t\tused += add\n\t\t\tcontinue\n\t\troom = budget - used - (1 if out else 0)\n\t\tif room >= 80 or not out:\n\t\t\tout.append(cut_sentence(p, max(room, 20)))\n\t\treturn out, True\n\treturn out, False\n\n\n# ---------------------------------------------------------------------------\n# cache sin conexion (solo proveedores con hilo)\n# ---------------------------------------------------------------------------\ndef cache_dir(comp):\n\td = str(comp.par.Cachefolder.eval()).strip()\n\treturn d or os.path.join(os.path.expanduser(\'~\'), \'Documents\', \'l1vmet3s_av\', \'sourceCTRL\')\n\n\ndef _key(prov, args):\n\tmode, item, lang, length, _ = args\n\tif mode == \'random\':\n\t\treturn None\n\treturn hashlib.sha1(\'|\'.join([prov, mode, item, lang, length]).encode(\'utf-8\')).hexdigest()[:16]\n\n\ndef save_cache(comp, res, args):\n\ttry:\n\t\tprov = str(comp.par.Provider.eval())\n\t\td = cache_dir(comp)\n\t\tos.makedirs(d, exist_ok=True)\n\t\tk = _key(prov, args)\n\t\tif k is None:\n\t\t\tk = \'random_%s_%s\' % (args[2], hashlib.sha1(str(res.get(\'title\', \'\')).encode(\'utf-8\')).hexdigest()[:12])\n\t\twith open(os.path.join(d, \'%s__%s.json\' % (prov, k)), \'w\', encoding=\'utf-8\') as f:\n\t\t\tjson.dump(res, f, ensure_ascii=False)\n\texcept Exception as e:\n\t\tprint(\'sourceCTRL: no se pudo guardar la cache: %s\' % e)\n\n\ndef load_cache(comp, args):\n\ttry:\n\t\tprov = str(comp.par.Provider.eval())\n\t\td = cache_dir(comp)\n\t\tk = _key(prov, args)\n\t\tif k is not None:\n\t\t\tpath = os.path.join(d, \'%s__%s.json\' % (prov, k))\n\t\telse:\n\t\t\tfs = glob.glob(os.path.join(d, \'%s__random_%s_*.json\' % (prov, args[2])))\n\t\t\tif not fs:\n\t\t\t\treturn None\n\t\t\tpath = random.choice(fs)\n\t\twith open(path, encoding=\'utf-8\') as f:\n\t\t\treturn json.load(f)\n\texcept Exception:\n\t\treturn None\n\n\n# ---------------------------------------------------------------------------\n# pedir, esperar, aplicar\n# ---------------------------------------------------------------------------\ndef poll_on(comp, on):\n\te = comp.op(\'exec_poll\')\n\tif e is not None:\n\t\te.par.framestart = bool(on)\n\n\ndef _run(path, jid, getter, args):\n\ttry:\n\t\tres = getter(*args)\n\t\tjob = JOBS.get(path)\n\t\tif job is not None and job[\'id\'] == jid:\n\t\t\tjob[\'result\'] = res\n\t\t\tjob[\'state\'] = \'done\'\n\texcept Exception as e:\n\t\tjob = JOBS.get(path)\n\t\tif job is not None and job[\'id\'] == jid:\n\t\t\tjob[\'err\'] = \'%s\' % (e,) or type(e).__name__\n\t\t\tjob[\'net\'] = isinstance(e, OSError)      # fallo de red (URLError, timeout, SSL...) -> vale la cache sin conexion\n\t\t\tjob[\'state\'] = \'error\'\n\n\ndef request(comp, index=None):\n\tm = pmod(comp)\n\tif m is None:\n\t\tstatus(comp, \'No provider\')\n\t\treturn\n\tif target(comp) is None:\n\t\treturn\n\tjob = JOBS.get(comp.path)\n\tif job is not None and job[\'state\'] == \'running\':\n\t\tstatus(comp, \'Busy: waiting for the current fetch\')\n\t\treturn\n\tits = items(comp)\n\tif not its:\n\t\tstatus(comp, \'Nothing to fetch (empty %s)\' % getattr(m, \'QUERY_PAR\', \'Query\'))\n\t\tset_state(comp, \'ok\', 0)\n\t\treturn\n\ti = (cur(comp) if index is None else index) % len(its)\n\tcomp.store(\'sc_index\', i)\n\tset_state(comp, \'index\', i)\n\tcomp.par.Item = \'%d / %d\' % (i + 1, len(its))\n\targs = (comp.par.Mode.eval(), its[i], str(comp.par.Lang.eval()), str(comp.par.Length.eval()), ctx_of(comp))\n\tif not m.THREADED:\n\t\ttry:\n\t\t\tres = m.get(*args)\n\t\texcept Exception as e:\n\t\t\tfail(comp, e, args, m)\n\t\t\treturn\n\t\tapply(comp, res, args, m)\n\t\treturn\n\tjid = time.time()\n\tJOBS[comp.path] = {\'id\': jid, \'state\': \'running\', \'result\': None, \'err\': \'\', \'t0\': jid, \'args\': args}\n\tthreading.Thread(target=_run, args=(comp.path, jid, m.get, args), daemon=True).start()\n\tset_state(comp, \'busy\', 1)\n\tstatus(comp, \'Fetching…\')\n\tpoll_on(comp, True)\n\n\ndef poll(comp):\n\t"""Desde exec_poll en cada frame (solo encendido mientras hay un trabajo)."""\n\tjob = JOBS.get(comp.path)\n\tif job is None:\n\t\tpoll_on(comp, False)\n\t\tset_state(comp, \'busy\', 0)\n\t\treturn\n\tif job[\'state\'] == \'running\':\n\t\tif time.time() - job[\'t0\'] > TIMEOUT:\n\t\t\tJOBS.pop(comp.path, None)\n\t\t\tset_state(comp, \'busy\', 0)\n\t\t\tpoll_on(comp, False)\n\t\t\tfail(comp, \'timeout (%d s)\' % TIMEOUT, job[\'args\'], pmod(comp))\n\t\treturn\n\tJOBS.pop(comp.path, None)\n\tset_state(comp, \'busy\', 0)\n\tpoll_on(comp, False)\n\tm = pmod(comp)\n\tif job[\'state\'] == \'done\':\n\t\tapply(comp, job[\'result\'], job[\'args\'], m)\n\telse:\n\t\tfail(comp, job[\'err\'], job[\'args\'], m, nocache=not job.get(\'net\', False))\n\n\ndef fail(comp, err, args, m, nocache=False):\n\tmsg = str(err) or \'unknown error\'\n\tif \'HTTP Error 429\' in msg:\n\t\tmsg = \'too many requests (Wikipedia limits fast clients): wait a few seconds\'\n\tif m is not None and getattr(m, \'THREADED\', False) and not nocache and comp.par.Offlinecache.eval():\n\t\tres = load_cache(comp, args)\n\t\tif res:\n\t\t\tapply(comp, res, args, m, offline=msg)\n\t\t\treturn\n\tset_state(comp, \'ok\', 0)\n\tstatus(comp, \'ERROR · \' + msg)\n\n\ndef apply(comp, res, args, m, offline=None):\n\ttgt = target(comp)\n\tif tgt is None:\n\t\treturn\n\tparas = to_paragraphs(res.get(\'text\', \'\'))\n\tif not paras:\n\t\tfail(comp, \'the source returned no text\', args, m, nocache=True)\n\t\treturn\n\tcred = str(res.get(\'credit\', \'\')).replace(\'|\', \'/\')\n\tlic = str(res.get(\'license\', \'\')).replace(\'|\', \'/\')\n\tcredit_par = \'\'\n\tif comp.par.Showcredit.eval() and cred:\n\t\tcredit_par = \'— \' + cred + (\' (%s)\' % lic if lic else \'\')\n\tlim = HARD_MAX\n\tif comp.par.Trim.eval():\n\t\tmx = getattr(tgt.par, \'Maxchars\', None)\n\t\tif mx is not None:\n\t\t\tlim = min(HARD_MAX, max(100, int(mx.eval())))\n\ttotal = len(\'|\'.join(paras))\n\tkept, cut = fit(paras, lim - (len(credit_par) + 1 if credit_par else 0))\n\tbody = \'|\'.join(kept)                       # lo que se analiza para los Terms: sin la linea de credito\n\tif credit_par:\n\t\tkept.append(credit_par)\n\ttext = \'|\'.join(kept)\n\ttgt.par.Text = text\n\ttmsg = update_terms(comp, tgt, body, on_fetch=True)\n\tif getattr(m, \'THREADED\', False) and offline is None and comp.par.Offlinecache.eval():\n\t\tsave_cache(comp, res, args)\n\tp = comp.par\n\tp.Title = str(res.get(\'title\', \'\'))\n\tp.Credit = cred\n\tp.Srclicense = lic\n\tp.Srcurl = str(res.get(\'url\', \'\'))\n\tp.Chars = len(text)\n\tset_state(comp, \'chars\', len(text))\n\tset_state(comp, \'ok\', 1)\n\tmsg = \'OK · %d chars\' % len(text)\n\tif cut:\n\t\tmsg += \' (cut from %d)\' % total\n\tif offline is not None:\n\t\tmsg = \'OFFLINE, cached copy · %d chars (%s)\' % (len(text), offline)\n\tmsg += tmsg\n\tif getattr(getattr(tgt.par, \'Textdat\', None), \'eval\', lambda: None)() is not None:\n\t\tmsg += \' · WARNING: %s has a Text DAT, which overrides Text\' % tgt.name\n\tstatus(comp, msg)\n\n\n# ---------------------------------------------------------------------------\n# Terms de readGEN (modulo `terms`: analizador comun de la libreria)\n# ---------------------------------------------------------------------------\nTERMS_PARS = (\'Termsmode\', \'Termscount\', \'Termsminlen\', \'Termsstop\', \'Termsorder\', \'Termsseed\', \'Manualterms\')\n\n\ndef update_terms(comp, tgt, text=None, on_fetch=False):\n\t"""Calcula los destacados del texto y los escribe en Target.par.Terms. Manual = no toca nada. -> trozo para el Status"""\n\tpm = getattr(comp.par, \'Termsmode\', None)\n\td = comp.op(\'terms\')\n\tif pm is None or d is None or pm.eval() == \'manual\':\n\t\treturn \'\'\n\tif on_fetch and not comp.par.Termsauto.eval():\n\t\treturn \'\'\n\tif getattr(tgt.par, \'Terms\', None) is None:\n\t\treturn \' \\u00b7 %s has no Terms parameter\' % tgt.name\n\tif text is None:\n\t\ttext = str(tgt.par.Text.eval())\n\tparas = [x for x in re.split(r\'[|\\n]+\', text) if x.strip() and not x.lstrip().startswith(\'\\u2014\')]\n\tp = comp.par\n\tterms, info = d.module.analyze(\'\\n\'.join(paras), pm.eval(), int(p.Termscount.eval()), int(p.Termsminlen.eval()),\n\t\t\t\t\t\t\t\t   p.Termsstop.eval(), p.Termsorder.eval(), int(p.Termsseed.eval()), p.Manualterms.eval())\n\tout = \' | \'.join(terms)\n\tif str(tgt.par.Terms.eval()) != out:\n\t\ttgt.par.Terms = out\n\tp.Termsout = out\n\tset_state(comp, \'terms\', len(terms))\n\treturn \' \\u00b7 %d terms (%s)\' % (len(terms), info[\'lang\'])\n\n\ndef analyze_now(comp, reroll=False):\n\t"""Pulso Analyze / Reroll y cambios de los pars de Terms: sobre el Text que tiene ahora el Target (venga de donde venga)."""\n\tif getattr(comp.par, \'Termsmode\', None) is None:\n\t\treturn\n\tif reroll:\n\t\tcomp.par.Termsseed = int(comp.par.Termsseed.eval()) + 1\n\ttgt = target(comp)\n\tif tgt is None:\n\t\treturn\n\tif comp.par.Termsmode.eval() == \'manual\':\n\t\tstatus(comp, \'Terms Mode is Manual: pick a mode to calculate the highlights\')\n\t\treturn\n\tmsg = update_terms(comp, tgt)\n\tstatus(comp, \'Terms\' + (msg[2:] if msg else \': nothing to analyze\'))\n\n\n# ---------------------------------------------------------------------------\n# navegar por la lista de elementos\n# ---------------------------------------------------------------------------\ndef step(comp, d):\n\tits = items(comp)\n\tif not its:\n\t\tstatus(comp, \'Nothing to fetch (empty list)\')\n\t\treturn\n\trequest(comp, (cur(comp) + d) % len(its))\n\n\ndef pick_random(comp):\n\tits = items(comp)\n\tif not its:\n\t\tstatus(comp, \'Nothing to fetch (empty list)\')\n\t\treturn\n\tc = cur(comp) % len(its)\n\trequest(comp, random.choice([k for k in range(len(its)) if k != c]) if len(its) > 1 else 0)\n\n\n# ---------------------------------------------------------------------------\n# Auto: cada N beats del reloj de readGEN (el mismo que usa textbankCTRL)\n# ---------------------------------------------------------------------------\ndef auto_set(comp):\n\t"""Enciende o apaga el vigilante segun el par Auto; al encender, espera al siguiente turno (no dispara al momento)."""\n\te = comp.op(\'exec_auto\')\n\tp = getattr(comp.par, \'Auto\', None)\n\tif e is None or p is None:\n\t\treturn\n\tcomp.store(\'sc_turn\', None)\n\te.par.framestart = bool(p.eval())\n\n\ndef auto_tick(comp):\n\t"""Cada frame con Auto On: un turno nuevo = un cambio. Con una lista de elementos, el siguiente (o uno al azar); con un solo\n\telemento (Random, efemerides del dia), otra descarga."""\n\tp = getattr(comp.par, \'Auto\', None)\n\tif p is None or not p.eval():\n\t\treturn\n\ttgt = comp.par.Target.eval()\n\tif tgt is None:\n\t\treturn\n\tbeats = tgt.fetch(\'lg_beats\', None, search=False)\n\tif beats is None:\n\t\treturn\n\tn = max(1, int(comp.par.Autoevery.eval()))\n\tturn = int(float(beats) // n)\n\tlast = comp.fetch(\'sc_turn\', None, search=False)\n\tcomp.store(\'sc_turn\', turn)\n\tif last is None or turn == last:\n\t\treturn\n\tjob = JOBS.get(comp.path)\n\tif job is not None and job[\'state\'] == \'running\':\n\t\treturn                                        # el turno se pierde: una descarga lenta no apila otra\n\tif comp.par.Autoorder.eval() == \'random\':\n\t\tpick_random(comp)\n\telse:\n\t\tstep(comp, 1)\n'
PROV_WIKI = '# prov_wikipedia: Viquipedia / Wikipedia (ca / es / en) por la API publica (action=query). Texto CC BY-SA 4.0: se muestra el credito.\n# Modos: article (titulo, o varios separados por |), random (articulo al azar con un minimo de caracteres en su introduccion) y\n# events / births / deaths (efemerides del dia: Query vacio = hoy, o MM-DD / DD-MM; una muestra al azar de lineas ordenadas por año).\n# Efemerides: es y en por la API REST (feed/onthisday); ca no la tiene (404) y se lee el articulo del dia ("15 de desembre").\n# Length: summary = la introduccion (antes del primer apartado) · full = el articulo entero sin titulos de apartado.\n# Corre en un hilo: Python puro, sin tocar TouchDesigner; la red va por ctx[\'http\'] (core.http_get).\nimport json, re, time, random\nfrom urllib.parse import urlencode\n\nLABEL = \'Wikipedia / Viquipèdia\'\nORDER = 10\nTHREADED = True\nQUERY_PAR = \'Query\'\nQUERY_PARS = {\'events\': \'Date\', \'births\': \'Date\', \'deaths\': \'Date\'}     # efemerides: campo Date (vacio = hoy)\nMODES = [(\'article\', \'Article\'), (\'random\', \'Random article\'), (\'events\', \'On this day: events\'), (\'births\', \'On this day: births\'), (\'deaths\', \'On this day: deaths\')]\nLICENSE = \'CC BY-SA 4.0\'\nLANGS = (\'ca\', \'es\', \'en\')\nNAMES = {\'ca\': \'Viquipèdia\', \'es\': \'Wikipedia\', \'en\': \'Wikipedia\'}\nPROPS = {\'prop\': \'extracts|info|pageprops\', \'inprop\': \'url\', \'ppprop\': \'disambiguation\', \'exsectionformat\': \'wiki\'}\nHEADING = re.compile(r\'^=+\\s*.*?\\s*=+\\s*$\', re.M)\n\n\nDAY_MODES = (\'events\', \'births\', \'deaths\')\nMONTHS = {\'ca\': [\'gener\', \'febrer\', \'març\', \'abril\', \'maig\', \'juny\', \'juliol\', \'agost\', \'setembre\', \'octubre\', \'novembre\', \'desembre\'],\n\t\t  \'es\': [\'enero\', \'febrero\', \'marzo\', \'abril\', \'mayo\', \'junio\', \'julio\', \'agosto\', \'septiembre\', \'octubre\', \'noviembre\', \'diciembre\'],\n\t\t  \'en\': [\'January\', \'February\', \'March\', \'April\', \'May\', \'June\', \'July\', \'August\', \'September\', \'October\', \'November\', \'December\']}\nSECTION = {\'events\': (\'esdeveniments\', \'acontecimientos\', \'events\'), \'births\': (\'naixements\', \'nacimientos\', \'births\'),\n\t\t   \'deaths\': (\'necrologiques\', \'fallecimientos\', \'deaths\')}\nCHARS = 2400      # lo que se toma de la lista del dia (lineas al azar, luego ordenadas por año)\n\n\ndef items(mode, query, ctx):\n\tif mode == \'article\':\n\t\treturn [t.strip() for t in str(query).split(\'|\') if t.strip()]\n\tif mode in DAY_MODES:\n\t\treturn [t.strip() for t in str(query).split(\'|\') if t.strip()] or [\'\']\n\treturn [\'\']\n\n\ndef _day(q):\n\t"""\'\' -> hoy; \'MM-DD\' o \'DD/MM\' -> (mes, dia)."""\n\tq = str(q).strip()\n\tif not q:\n\t\tt = time.localtime()\n\t\treturn t.tm_mon, t.tm_mday\n\tm = re.match(r\'^(\\d{1,2})[-/. ](\\d{1,2})$\', q)\n\tif not m:\n\t\traise RuntimeError(\'Date must look like MM-DD (e.g. 12-15), or be empty for today\')\n\ta, b = int(m.group(1)), int(m.group(2))\n\tif a > 12 and b <= 12:\n\t\ta, b = b, a\n\tif not (1 <= a <= 12 and 1 <= b <= 31):\n\t\traise RuntimeError(\'not a valid day: %s\' % q)\n\treturn a, b\n\n\ndef _sample(lines, limit):\n\t"""Lineas (año, texto) al azar hasta ~limit caracteres, en orden cronologico."""\n\tpool = list(lines)\n\trandom.shuffle(pool)\n\tout, n = [], 0\n\tfor y, t in pool:\n\t\tif n + len(t) + 8 > limit and out:\n\t\t\tcontinue\n\t\tout.append((y, t))\n\t\tn += len(t) + 8\n\tout.sort(key=lambda x: x[0])\n\treturn [\'%s \\u2014 %s\' % (y, t) for y, t in out]\n\n\ndef _clean(t):\n\treturn re.sub(r\'\\s+\', \' \', re.sub(r\'\\[\\d+\\]\', \'\', str(t))).strip()\n\n\ndef _nomark(s):\n\timport unicodedata\n\treturn \'\'.join(c for c in unicodedata.normalize(\'NFKD\', s) if not unicodedata.combining(c)).casefold()\n\n\ndef _rest_day(http, lang, kind, mm, dd):\n\td = json.loads(http(\'https://%s.wikipedia.org/api/rest_v1/feed/onthisday/%s/%02d/%02d\' % (lang, kind, mm, dd), 15))\n\trows = []\n\tfor e in d.get(kind, []):\n\t\tt = _clean(e.get(\'text\', \'\'))\n\t\ty = e.get(\'year\')\n\t\tif t and isinstance(y, int):\n\t\t\trows.append((y, t))\n\treturn rows\n\n\ndef _page_day(http, lang, kind, mm, dd):\n\t"""Catalan (sin API de efemerides): la seccion del articulo del dia. Lineas \'AAAA - texto\' o \'AAAA, texto\'."""\n\ttitle = \'%d de %s\' % (dd, MONTHS[\'ca\'][mm - 1]) if MONTHS[\'ca\'][mm - 1][0] not in \'aeiou\' else "%d d\'%s" % (dd, MONTHS[\'ca\'][mm - 1])\n\tpages = _query(http, lang, {\'titles\': title, \'redirects\': 1})\n\tif not pages or pages[0].get(\'missing\'):\n\t\traise RuntimeError(\'day page not found: %s\' % title)\n\ttext = pages[0].get(\'extract\', \'\') or \'\'\n\twant = SECTION[kind]\n\tbody, on = [], False\n\tfor ln in text.split(\'\\n\'):\n\t\th = re.match(r\'^=+\\s*(.*?)\\s*=+\\s*$\', ln)\n\t\tif h:\n\t\t\ton = _nomark(h.group(1)) in want\n\t\t\tcontinue\n\t\tif on:\n\t\t\tbody.append(ln)\n\trows = []\n\tfor ln in body:\n\t\tm = re.match(r\'^\\s*(\\d{1,4})\\s*(?:[-\\u2013\\u2014,:])\\s*(.+)$\', ln)\n\t\tif m and m.group(2).strip():\n\t\t\trows.append((int(m.group(1)), _clean(m.group(2))))\n\treturn rows, title\n\n\ndef _day_result(http, lang, kind, query):\n\tmm, dd = _day(query)\n\tif lang == \'ca\':\n\t\trows, title = _page_day(http, lang, kind, mm, dd)\n\telse:\n\t\trows = _rest_day(http, lang, kind, mm, dd)\n\t\ttitle = \'%d %s\' % (dd, MONTHS[lang][mm - 1]) if lang == \'es\' else \'%s %d\' % (MONTHS[lang][mm - 1], dd)\n\t\tif lang == \'es\':\n\t\t\ttitle = \'%d de %s\' % (dd, MONTHS[\'es\'][mm - 1])\n\tif not rows:\n\t\traise RuntimeError(\'no %s found for %s\' % (kind, title))\n\tlines = _sample(rows, CHARS)\n\treturn {\'title\': title, \'text\': \'\\n\'.join(lines), \'lang\': lang, \'credit\': \'%s: %s\' % (NAMES.get(lang, \'Wikipedia\'), title),\n\t\t\t\'license\': LICENSE, \'url\': \'https://%s.wikipedia.org/wiki/%s\' % (lang, title.replace(\' \', \'_\'))}\n\n\ndef _query(http, lang, extra):\n\tq = {\'action\': \'query\', \'explaintext\': 1, \'format\': \'json\', \'formatversion\': 2}\n\tq.update(PROPS)\n\tq.update(extra)\n\td = json.loads(http(\'https://%s.wikipedia.org/w/api.php?%s\' % (lang, urlencode(q))))\n\treturn d.get(\'query\', {}).get(\'pages\', [])\n\n\ndef _page(pg, lang):\n\t"""Pagina de la API -> resultado; RuntimeError si no existe, es de desambiguacion o no tiene texto."""\n\ttitle = pg.get(\'title\', \'\')\n\tif pg.get(\'missing\') or pg.get(\'invalid\'):\n\t\traise RuntimeError(\'article not found: %s\' % title)\n\tif \'disambiguation\' in (pg.get(\'pageprops\') or {}):\n\t\traise RuntimeError(\'%s is a disambiguation page\' % title)\n\ttext = HEADING.sub(\'\', pg.get(\'extract\', \'\') or \'\')\n\tif not text.strip():\n\t\traise RuntimeError(\'%s has no text\' % title)\n\treturn {\'title\': title, \'text\': text, \'lang\': lang, \'credit\': \'%s: %s\' % (NAMES.get(lang, \'Wikipedia\'), title),\n\t\t\t\'license\': LICENSE, \'url\': pg.get(\'fullurl\', \'\')}\n\n\ndef _article(http, lang, title, length):\n\textra = {\'titles\': title, \'redirects\': 1}\n\tif length == \'summary\':\n\t\textra[\'exintro\'] = 1\n\tpages = _query(http, lang, extra)\n\tif not pages:\n\t\traise RuntimeError(\'article not found: %s\' % title)\n\treturn _page(pages[0], lang)\n\n\ndef get(mode, item, lang, length, ctx):\n\tlang = lang if lang in LANGS else \'en\'\n\thttp = ctx[\'http\']\n\tif mode in DAY_MODES:\n\t\treturn _day_result(http, lang, mode, item)\n\tif mode != \'random\':\n\t\treturn _article(http, lang, item, length)\n\tminc = max(0, int(ctx.get(\'minchars\', 0)))\n\tfor k in range(3):\n\t\tif k:\n\t\t\ttime.sleep(0.4)          # sin rafagas: Wikipedia limita a los clientes rapidos (429)\n\t\t# 20 candidatos con su introduccion en UNA peticion; el minimo se mide sobre la introduccion\n\t\tok = []\n\t\tfor pg in _query(http, lang, {\'generator\': \'random\', \'grnnamespace\': 0, \'grnlimit\': 20, \'exlimit\': 20, \'exintro\': 1}):\n\t\t\ttry:\n\t\t\t\tr = _page(pg, lang)\n\t\t\texcept RuntimeError:\n\t\t\t\tcontinue\n\t\t\tif len(r[\'text\']) >= max(minc, 1):\n\t\t\t\tok.append(r)\n\t\tif ok:\n\t\t\tr = random.choice(ok)\n\t\t\treturn r if length == \'summary\' else _article(http, lang, r[\'title\'], \'full\')\n\traise RuntimeError(\'no random article with at least %d characters (lower Random Min Chars)\' % minc)\n'
PROV_LOCAL = '# prov_local: textos propios. Un archivo .txt / .md, una carpeta (cada archivo es un elemento: Next / Prev / Random pasan de uno\n# a otro), varios separados por |, o el portapapeles. Sin credito (es tu texto). Se lee en el hilo principal (es instantaneo).\nimport os, re\n\nLABEL = \'Local file / Clipboard\'\nORDER = 20\nTHREADED = False\nQUERY_PAR = \'File\'\nMODES = [(\'file\', \'File or folder\'), (\'clipboard\', \'Clipboard\')]\nLICENSE = \'\'\nEXTS = (\'.txt\', \'.md\')\n\n\ndef items(mode, query, ctx):\n\tif mode == \'clipboard\':\n\t\treturn [\'\']\n\tout = []\n\tfor part in str(query).split(\'|\'):\n\t\tpart = part.strip().strip(\'"\')\n\t\tif not part:\n\t\t\tcontinue\n\t\tif os.path.isdir(part):\n\t\t\tout += [os.path.join(part, f) for f in sorted(os.listdir(part)) if f.lower().endswith(EXTS)]\n\t\telse:\n\t\t\tout.append(part)\n\treturn out\n\n\ndef _read(path):\n\tfor enc in (\'utf-8-sig\', \'cp1252\'):\n\t\ttry:\n\t\t\twith open(path, encoding=enc) as f:\n\t\t\t\treturn f.read()\n\t\texcept UnicodeDecodeError:\n\t\t\tcontinue\n\twith open(path, encoding=\'latin-1\') as f:\n\t\treturn f.read()\n\n\ndef _clean_md(text):\n\tout = []\n\tfor ln in text.split(\'\\n\'):\n\t\tln = re.sub(r\'^\\s*(#{1,6}\\s+|>\\s?|[-*+]\\s+)\', \'\', ln)\n\t\tln = ln.replace(\'**\', \'\').replace(\'__\', \'\').replace(\'`\', \'\')\n\t\tout.append(ln)\n\treturn \'\\n\'.join(out)\n\n\ndef get(mode, item, lang, length, ctx):\n\tif mode == \'clipboard\':\n\t\tt = ctx.get(\'clipboard\', \'\')\n\t\tif not t.strip():\n\t\t\traise RuntimeError(\'the clipboard is empty\')\n\t\treturn {\'title\': \'clipboard\', \'text\': t, \'lang\': \'\', \'credit\': \'\', \'license\': \'\', \'url\': \'\'}\n\tif not os.path.isfile(item):\n\t\traise RuntimeError(\'file not found: %s\' % item)\n\ttext = _read(item)\n\tif item.lower().endswith(\'.md\'):\n\t\ttext = _clean_md(text)\n\treturn {\'title\': os.path.splitext(os.path.basename(item))[0], \'text\': text, \'lang\': \'\', \'credit\': \'\', \'license\': \'\', \'url\': \'\'}\n'
PAREXEC = "def onValueChange(par, prev):\n\tcomp = par.owner\n\tcore = op('core').module\n\tif par.name == 'Provider':\n\t\tcore.refresh_menus(comp)\n\t\tcore.reset_index(comp)\n\telif par.name in ('Mode', 'Query', 'File', 'Date'):\n\t\tcore.reset_index(comp)\n\telif par.name == 'Auto':\n\t\tcore.auto_set(comp)\n\telif par.name == 'Autoevery':\n\t\tcomp.store('sc_turn', None)\n\telif par.name in core.TERMS_PARS:                       # recalcula los destacados con lo que ya hay en el Target\n\t\tif par.name != 'Termsmode' or par.eval() != 'manual':\n\t\t\tcore.analyze_now(comp)\n\treturn\n\ndef onPulse(par):\n\tcomp = par.owner\n\tcore = op('core').module\n\tif par.name == 'Fetch':\n\t\tcore.request(comp)\n\telif par.name == 'Next':\n\t\tcore.step(comp, 1)\n\telif par.name == 'Prev':\n\t\tcore.step(comp, -1)\n\telif par.name == 'Random':\n\t\tcore.pick_random(comp)\n\telif par.name == 'Analyze':\n\t\tcore.analyze_now(comp)\n\telif par.name == 'Reroll':\n\t\tcore.analyze_now(comp, reroll=True)\n\treturn\n\ndef onValuesChanged(changes):\n\treturn\n\ndef onExpressionChange(par, val, prev):\n\treturn\n\ndef onExportChange(par, val, prev):\n\treturn\n\ndef onEnableChange(par, val, prev):\n\treturn\n\ndef onModeChange(par, val, prev):\n\treturn\n"
EXEC = "def onStart():\n\tcomp = parent()\n\tcomp.op('core').module.refresh_menus(comp)\n\treturn\n\ndef onCreate():\n\tcomp = parent()\n\tcomp.op('core').module.refresh_menus(comp)\n\treturn\n\ndef onExit():\n\treturn\n\ndef onFrameStart(frame):\n\t# encendido solo mientras hay una descarga en curso (core.request lo enciende y core.poll lo apaga)\n\top('core').module.poll(parent())\n\treturn\n\ndef onFrameEnd(frame):\n\treturn\n\ndef onPlayStateChange(state):\n\treturn\n\ndef onDeviceChange():\n\treturn\n\ndef onProjectPreSave():\n\treturn\n\ndef onProjectPostSave():\n\treturn\n"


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
				print('restore: %s=%r ya no es valido, queda %r' % (name, val, p.val))
			else:
				p.val = val
		except Exception as e:
			print('restore: AVISO', name, e)

def ro(pg, name, label, default=''):
	p = pg.appendStr(name, label=label)[0]
	p.default = p.val = default
	p.readOnly = True
	return p

# ---------------------------------------------------------------------------
# 1. Parametros
# ---------------------------------------------------------------------------
PAGES = ('Source', 'Result', 'Options', 'About')
saved = snapshot(PAGES)
saved_mode = saved.pop('Mode', None)   # sus opciones dependen del proveedor: se recoloca al final
for pg in list(comp.customPages):
	if pg.name in PAGES:
		pg.destroy()

pg = comp.appendCustomPage('Source')
p = pg.appendCOMP('Target', label='Target (readGEN)')[0]; p.default = p.val = 'readGEN'
p = pg.appendMenu('Provider', label='Provider')[0]; p.startSection = True
p.menuNames, p.menuLabels = ['wikipedia', 'local'], ['Wikipedia / Viquipèdia', 'Local file / Clipboard']
p.default = p.val = 'wikipedia'
p = pg.appendMenu('Mode', label='Mode')[0]
p.menuNames, p.menuLabels = ['article', 'random', 'file', 'clipboard'], ['Article', 'Random article', 'File or folder', 'Clipboard']
p.default = p.val = 'article'
p = pg.appendMenu('Lang', label='Language')[0]
p.menuNames, p.menuLabels = ['ca', 'es', 'en'], ['Català', 'Castellano', 'English']
p.default = p.val = 'ca'
p.enableExpr = "me.par.Provider.eval() == 'wikipedia'"
p = pg.appendStr('Query', label='Article ( title | title )')[0]; p.default = p.val = 'Barcelona'
p.enableExpr = "me.par.Provider.eval() == 'wikipedia' and me.par.Mode.eval() == 'article'"
p = pg.appendFile('File', label='File / Folder ( path | path )')[0]; p.default = p.val = ''
p.enableExpr = "me.par.Provider.eval() == 'local' and me.par.Mode.eval() == 'file'"
p = pg.appendMenu('Length', label='Length')[0]
p.menuNames, p.menuLabels = ['summary', 'full'], ['Summary', 'Full text']
p.default = p.val = 'summary'
p.enableExpr = "me.par.Provider.eval() == 'wikipedia'"
p = pg.appendInt('Minchars', label='Random Min Chars')[0]
p.min, p.clampMin, p.normMin, p.normMax, p.clampMax = 0, True, 0, 3000, False
p.default = p.val = 300
p.enableExpr = "me.par.Provider.eval() == 'wikipedia' and me.par.Mode.eval() == 'random'"
p = pg.appendPulse('Fetch', label='Fetch')[0]; p.startSection = True
pg.appendPulse('Prev', label='Prev')
pg.appendPulse('Next', label='Next')
pg.appendPulse('Random', label='Random (from the list)')
p = ro(pg, 'Status', 'Status'); p.startSection = True

pg = comp.appendCustomPage('Result')
ro(pg, 'Title', 'Title')
ro(pg, 'Item', 'Item')
ro(pg, 'Chars', 'Characters')
ro(pg, 'Credit', 'Credit')
ro(pg, 'Srclicense', 'Text License')
ro(pg, 'Srcurl', 'Source URL')

pg = comp.appendCustomPage('Options')
p = pg.appendToggle('Showcredit', label='Show Credit in the Text')[0]; p.default = p.val = True
p = pg.appendToggle('Trim', label='Trim to Target Max Chars')[0]; p.default = p.val = True
p = pg.appendToggle('Offlinecache', label='Offline Cache')[0]; p.default = p.val = True; p.startSection = True
p = pg.appendFolder('Cachefolder', label='Cache Folder (empty = Documents)')[0]; p.default = p.val = ''

pg = comp.appendCustomPage('About')
p = pg.appendStr('Version', label='Version')[0]; p.default = p.val = '0.1.0'; p.readOnly = True
p = pg.appendStr('Module', label='Module')[0]
p.default = p.val = 'sourceCTRL · Módulo 68 · CTRL'; p.readOnly = True

restore(saved)
print('build1: parametros OK')

# ---------------------------------------------------------------------------
# 2. Logica
# ---------------------------------------------------------------------------
c = make(textDAT, 'core', 175, 0)
setpar(c, 'language', 'python')
c.text = CORE

pw = make(textDAT, 'prov_wikipedia', 175, 175)
setpar(pw, 'language', 'python')
pw.text = PROV_WIKI

pl = make(textDAT, 'prov_local', 350, 175)
setpar(pl, 'language', 'python')
pl.text = PROV_LOCAL

pe = make(parameterexecuteDAT, 'parexec_source', 350, 0)
setpar(pe, 'language', 'python')
setpar(pe, 'op', '..')
setpar(pe, 'pars', '*')
setpar(pe, 'custom', True)
setpar(pe, 'builtin', False)
setpar(pe, 'valuechange', True)
setpar(pe, 'onpulse', True)
pe.text = PAREXEC

ex = make(executeDAT, 'exec_poll', 525, 0)
setpar(ex, 'language', 'python')
setpar(ex, 'framestart', False)
ex.text = EXEC

# ---------------------------------------------------------------------------
# 3. Salida (CTRL): Out CHOP con canales nombrados
# ---------------------------------------------------------------------------
cs = make(constantCHOP, 'const_state', 175, -175)
names = ['busy', 'ok', 'chars', 'count', 'index']
cs.seq.const.numBlocks = len(names)
for k, n in enumerate(names):
	setpar(cs, 'const%dname' % k, n)
o = make(outCHOP, 'out1', 350, -175)
o.inputConnectors[0].connect(cs)
comp.par.opviewer = './out1'

if saved_mode is not None:                    # el Mode guardado, si el proveedor lo ofrece
	c.module.refresh_menus(comp)
	if str(saved_mode[2]) in comp.par.Mode.menuNames:
		comp.par.Mode = saved_mode[2]
c.module.refresh_menus(comp)

# ---------------------------------------------------------------------------
# 4. Listo para exportar
# ---------------------------------------------------------------------------
changed = []
for pg in comp.customPages:
	for p in pg.pars:
		if p.style in ('Pulse', 'Momentary', 'Sequence') or p.readOnly or p.mode != ParMode.CONSTANT:
			continue
		if p.default != p.val:
			p.default = p.val
			changed.append(p.name)
print('build1: defaults actualizados:', changed if changed else 'ninguno')
comp.clearScriptErrors(recurse=True)
comp.showCustomOnly = True
print('build1: hecho')
