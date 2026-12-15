# prov_local: textos propios. Un archivo .txt / .md, una carpeta (cada archivo es un elemento: Next / Prev / Random pasan de uno
# a otro), varios separados por |, o el portapapeles. Sin credito (es tu texto). Se lee en el hilo principal (es instantaneo).
import os, re

LABEL = 'Local file / Clipboard'
ORDER = 20
THREADED = False
QUERY_PAR = 'File'
MODES = [('file', 'File or folder'), ('clipboard', 'Clipboard')]
LICENSE = ''
EXTS = ('.txt', '.md')


def items(mode, query, ctx):
	if mode == 'clipboard':
		return ['']
	out = []
	for part in str(query).split('|'):
		part = part.strip().strip('"')
		if not part:
			continue
		if os.path.isdir(part):
			out += [os.path.join(part, f) for f in sorted(os.listdir(part)) if f.lower().endswith(EXTS)]
		else:
			out.append(part)
	return out


def _read(path):
	for enc in ('utf-8-sig', 'cp1252'):
		try:
			with open(path, encoding=enc) as f:
				return f.read()
		except UnicodeDecodeError:
			continue
	with open(path, encoding='latin-1') as f:
		return f.read()


def _clean_md(text):
	out = []
	for ln in text.split('\n'):
		ln = re.sub(r'^\s*(#{1,6}\s+|>\s?|[-*+]\s+)', '', ln)
		ln = ln.replace('**', '').replace('__', '').replace('`', '')
		out.append(ln)
	return '\n'.join(out)


def get(mode, item, lang, length, ctx):
	if mode == 'clipboard':
		t = ctx.get('clipboard', '')
		if not t.strip():
			raise RuntimeError('the clipboard is empty')
		return {'title': 'clipboard', 'text': t, 'lang': '', 'credit': '', 'license': '', 'url': ''}
	if not os.path.isfile(item):
		raise RuntimeError('file not found: %s' % item)
	text = _read(item)
	if item.lower().endswith('.md'):
		text = _clean_md(text)
	return {'title': os.path.splitext(os.path.basename(item))[0], 'text': text, 'lang': '', 'credit': '', 'license': '', 'url': ''}
