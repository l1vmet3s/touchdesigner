# sourceCTRL -- build4 (0.3.1): campo Date para las efemerides
# Ejecutar DENTRO del COMP (Text DAT build4 -> Run Script), despues de build1-3. Idempotente.
#   Date (pagina Source, tras Query): dia de las efemerides, MM-DD (12-15) o DD/MM; vacio = hoy. Solo se usa en los modos
#   On this day (events / births / deaths); antes leian Query ("Barcelona") y daban error de fecha.
#   core / parexec_source / prov_wikipedia al dia (los proveedores pueden declarar QUERY_PARS = {modo: par}).

comp = me.parent()

CORE = '@@core_module.py@@'
PAREXEC = '@@parexec_source.py@@'
WIKIPEDIA = '@@prov_wikipedia.py@@'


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

if comp.op('core') is None or comp.op('prov_wikipedia') is None:
	raise Exception('build4: ejecuta build1, build2 y build3 antes')

src_pg = [pg for pg in comp.customPages if pg.name == 'Source'][0]
if getattr(comp.par, 'Date', None) is None:
	p = src_pg.appendStr('Date', label='Date ( MM-DD, empty = today )')[0]
	p.default = p.val = ''
names = [q.name for q in src_pg.pars if q.name != 'Date']
names.insert(names.index('Query') + 1, 'Date')
try:
	src_pg.sort(*names)
except Exception as e:
	print('build4: AVISO, no se pudo ordenar Source:', e)
comp.par.Date.enableExpr = "me.par.Mode.eval() in ('events', 'births', 'deaths')"
comp.par.Query.enableExpr = "me.par.Mode.eval() not in ('events', 'births', 'deaths', 'random', 'clipboard')"

comp.op('core').text = CORE
comp.op('parexec_source').text = PAREXEC
comp.op('prov_wikipedia').text = WIKIPEDIA
if getattr(comp.par, 'Version', None) is not None:
	comp.par.Version.readOnly = False
	comp.par.Version.default = comp.par.Version.val = '0.3.1'
	comp.par.Version.readOnly = True
comp.clearScriptErrors(recurse=True)
print('build4: hecho')
