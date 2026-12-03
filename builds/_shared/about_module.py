# about: firma y licencia comunes en la página About de todos los módulos de l1vmet3s.av.
# Se aplica al .tox ya exportado con tools/sign_tox.py (último paso de cualquier export): así no hay que tocar el build
# de cada módulo y la firma es la misma en todos. Idempotente: crea lo que falta y actualiza lo que existe.
#
#   Author       l1vmet3s.av
#   License      CC BY 4.0 · Creative Commons Attribution 4.0 International
#   Attribution  mediaGEN 1.3.0 by l1vmet3s.av, CC BY 4.0      (la línea que hay que citar)
#   License URL  https://creativecommons.org/licenses/by/4.0/

AUTHOR = 'l1vmet3s.av'
LICENSE = 'CC BY 4.0 · Creative Commons Attribution 4.0 International'
URL = 'https://creativecommons.org/licenses/by/4.0/'


def sign(comp, name, version=None, module=None):
	"""Crea / actualiza la firma en About. version y module solo hacen falta si el módulo no los tiene aún."""
	page = next((p for p in comp.customPages if p.name == 'About'), None) or comp.appendCustomPage('About')

	def ro(par, label, val):
		p = getattr(comp.par, par, None)
		if p is None:
			p = page.appendStr(par, label=label)[0]
		p.label = label
		p.readOnly = False
		p.val = p.default = val
		p.readOnly = True
		return p

	if getattr(comp.par, 'Version', None) is None:
		ro('Version', 'Version', version or '1.0.0')
	if module and getattr(comp.par, 'Module', None) is None:
		ro('Module', 'Module', module)
	ver = comp.par.Version.eval()
	a = ro('Author', 'Author', AUTHOR)
	a.startSection = True
	ro('License', 'License', LICENSE)
	ro('Attribution', 'Attribution', '{} {} by {}, CC BY 4.0'.format(name, ver, AUTHOR))
	ro('Licenseurl', 'License URL', URL)
	return ver
