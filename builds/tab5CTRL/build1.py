# tab5CTRL — build1: conexión serie con la Tab5, lista de controles, Learn y doble sentido, páginas, estilo y configuraciones (fases 1 a 3)
# Ejecutar DENTRO del COMP (Text DAT build1 → Run Script). Idempotente; conserva la lista de controles.
#
#   Lista = secuencia Ctl (página Controls). util.layout la convierte en órdenes para la Tab5 (protocolo: diseno.md).
#   tick (Execute, Frame Start) → util.tick: máx. 30 veces por segundo compara valores y manda solo lo que cambia
#   link (Windows, hilo propio) o serial_tab5 → serial_callbacks (Mac) → util.on_line: lo que toca el dedo se escribe en el parámetro
#   learn_watch → util.on_par (el Learn de consoleCTRL) · list_exec: parámetros propios
#   values → null_values → out1 (un canal por control) · state → null_state → out2 (conexión y dedos)

comp = me.parent()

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
	o.nodeX, o.nodeY, o.viewer = x, y, True
	return o

def expr(o, name, e):
	p = getattr(o.par, name)
	p.expr = e
	p.mode = ParMode.EXPRESSION

CTLF = ['label', 'target', 'par', 'widget', 'page', 'size', 'color', 'min', 'max', 'step', 'pary', 'miny', 'maxy']
SIZES = ['s1', 'w2', 'h2', 's4', 'w4', 'full']      # los de siempre; el resto, en medias casillas
SIZE_LABELS = ['1 x 1 (normal)', '2 x 1', '1 x 2', '2 x 2', '4 x 1 (full row)', '4 x 2 (full page)']
for w in range(1, 9):
	for h in range(1, 5):
		if (w, h) not in ((2, 2), (4, 2), (2, 4), (4, 4), (8, 2), (8, 4)):
			SIZES.append('u%dx%d' % (w, h))
			SIZE_LABELS.append('%g x %g' % (w / 2, h / 2))
COLORS = ['auto', 'family1', 'family2', 'family3', 'accent', 'text', 'red', 'orange', 'yellow', 'green', 'cyan', 'blue', 'purple', 'pink']
WIDGETS = ['auto', 'fader', 'hfader', 'knob', 'toggle', 'button', 'segments', 'stepper', 'pads', 'color', 'text', 'xy', 'tilt', 'meter', 'title', 'preview']
WIDGET_LABELS = ['Auto (by parameter type)', 'Fader', 'Horizontal Fader', 'Knob', 'Toggle', 'Button', 'Segments (menu, 2-4 options)',
				 'Stepper (menu, < >)', 'Pads (menu options, or several buttons)', 'Color', 'Text (keyboard on the Tab5)', 'XY Pad (two parameters)', 'Tilt (hold and tilt the Tab5)', 'Meter (CHOP channel, read only)', 'Title', 'Preview (image)']

# ---------------------------------------------------------------------------
# 1. Parámetros (los valores y la lista se conservan)
# ---------------------------------------------------------------------------
PAGES = ('Device', 'Learn', 'Controls', 'Style', 'Families', 'Setups')
saved, ctls = {}, []
if getattr(comp.par, 'Connect', None) is not None:
	comp.par.Connect = False
for pg in comp.customPages:
	if pg.name in PAGES:
		for p in pg.pars:
			if not p.readOnly and p.style not in ('Pulse', 'Momentary', 'Sequence') and p.sequenceBlock is None:
				saved[p.name] = p.val
seq = getattr(comp.seq, 'Ctl', None)
if seq is not None:
	for k in range(seq.numBlocks):
		ctls.append({f: getattr(comp.par, 'Ctl%d%s' % (k, f)).eval() for f in CTLF
					 if getattr(comp.par, 'Ctl%d%s' % (k, f), None) is not None})
		if 'page' not in ctls[-1]:                   # lista de la fase 1
			ctls[-1]['page'] = min(8, k // 8 + 1)
for pg in list(comp.customPages):
	if pg.name in PAGES:
		pg.destroy()

pg = comp.appendCustomPage('Device')
p = pg.appendToggle('Connect', label='Connect')[0]
p.default = p.val = False
p = pg.appendStrMenu('Port', label='Port')[0]
p.default = p.val = 'auto'
p = pg.appendStr('Status', label='Status')[0]
p.readOnly = True
p = pg.appendStr('Title', label='Title')[0]
p.default = p.val = 'tab5CTRL'
p.startSection = True
p = pg.appendFloat('Brightness', label='Brightness')[0]
p.default = p.val = 0.7
p.min, p.max, p.clampMin, p.clampMax = 0.02, 1, True, True
p = pg.appendToggle('Flip', label='Rotate 180')[0]
p.default = p.val = False

pg = comp.appendCustomPage('Learn')
p = pg.appendToggle('Learn', label='Learn')[0]
p.default = p.val = False
p = pg.appendMenu('Learncolor', label='Colors Enter As')[0]
p.menuNames, p.menuLabels = ['color', 'faders'], ['One Color Control', 'Three Faders (R G B)']
p.default = p.val = 'color'
p = pg.appendStr('Learnstatus', label='Status')[0]
p.readOnly = True
p = pg.appendPulse('Clearall', label='Clear All Controls')[0]
p.startSection = True

pg = comp.appendCustomPage('Controls')
p = pg.appendInt('Screenpage', label='Page on Screen')[0]
p.default = p.val = 1
p.min, p.max, p.normMin, p.normMax, p.clampMin, p.clampMax = 1, 8, 1, 8, True, True
p = pg.appendStr('Pagenames', label='Page Names (comma separated)')[0]
p.default = ''
p = pg.appendInt('Tiltrange', label='Tilt Range (degrees)')[0]
p.default = p.val = 60
p.min, p.max, p.normMin, p.normMax, p.clampMin, p.clampMax = 10, 180, 10, 180, True, True
p = pg.appendMenu('Fadermode', label='Fader Mode')[0]
p.menuNames, p.menuLabels = ['relative', 'jump'], ['Relative (moves from where it was)', 'Jump to Finger']
p.default = p.val = 'relative'
p = pg.appendToggle('Editlayout', label='Edit Layout (drag on the Tab5)')[0]
p.default = p.val = False
pg.appendPulse('Addtitle', label='Add Title')
p = pg.appendOP('Previewsource', label='Preview Source (TOP or module)')[0]
p.startSection = True
pg.appendPulse('Addpreview', label='Add Preview Page')
p = pg.appendInt('Previewfps', label='Preview Max FPS')[0]
p.default = p.val = 30
p.min, p.max, p.normMin, p.normMax, p.clampMin, p.clampMax = 1, 60, 1, 60, True, True
p = pg.appendOP('Metersource', label='Meter Source (CHOP or module)')[0]
p.startSection = True
pg.appendStr('Meterchan', label='Channels (empty = first, * = all)')
pg.appendPulse('Addmeter', label='Add Meters')
p = pg.appendStr('Fitinfo', label='Fit')[0]
p.startSection = True
p.readOnly = True
pg.appendSequence('Ctl', label='Control')
pg.appendStr('Label', label='Label')
pg.appendStr('Target', label='Target (module)')
pg.appendStr('Par', label='Parameter')
p = pg.appendMenu('Widget', label='Widget')[0]
p.menuNames, p.menuLabels = WIDGETS, WIDGET_LABELS
p = pg.appendInt('Page', label='Page')[0]
p.default, p.min, p.max, p.normMin, p.normMax, p.clampMin, p.clampMax = 1, 1, 8, 1, 8, True, True
p = pg.appendMenu('Size', label='Size')[0]
p.menuNames, p.menuLabels = SIZES, SIZE_LABELS
p = pg.appendMenu('Color', label='Color')[0]
p.menuNames, p.menuLabels = COLORS, ['Auto (by family)', 'Family 1', 'Family 2', 'Family 3'] + [c.capitalize() for c in COLORS[4:]]
p = pg.appendFloat('Min', label='Min')[0]
p.default = 0
p = pg.appendFloat('Max', label='Max')[0]
p.default = 1
p = pg.appendFloat('Step', label='Step (0 = continuous)')[0]
p.default, p.min, p.clampMin, p.normMin, p.normMax = 0, 0, True, 0, 1
pg.appendStr('Pary', label='Parameter Y (XY, image)')
p = pg.appendFloat('Miny', label='Min Y')[0]
p.default = 0
p = pg.appendFloat('Maxy', label='Max Y')[0]
p.default = 1
pg.appendPulse('Joinxy', label='Join with Next (XY, pads, image, color)')
pg.appendPulse('Up', label='Move Up')
pg.appendPulse('Down', label='Move Down')
pg.appendPulse('Delete', label='Delete')
comp.seq.Ctl.blockSize = 17
comp.seq.Ctl.numBlocks = max(len(ctls), 1)
for k in range(comp.seq.Ctl.numBlocks):           # TD puede devolver a un bloque su menú antiguo (#592-595)
	for f in ('widget', 'size', 'color'):
		p, p0 = getattr(comp.par, 'Ctl%d%s' % (k, f)), getattr(comp.par, 'Ctl0' + f)
		p.menuNames, p.menuLabels = list(p0.menuNames), list(p0.menuLabels)
DEF = {'widget': 'auto', 'page': 1, 'size': 's1', 'color': 'accent', 'min': 0, 'max': 1, 'step': 0, 'miny': 0, 'maxy': 1}
for k, row in enumerate(ctls or [{}]):
	row = {**DEF, **row}
	for f, v in row.items():
		setpar(comp, 'Ctl%d%s' % (k, f), v)
pg = comp.appendCustomPage('Style')
def color(nm, lb, v, sec=False):
	ps = pg.appendRGB(nm, label=lb)
	for q, x in zip(ps, v):
		q.default = q.val = x
	ps[0].startSection = sec

def number(nm, lb, v, lo, hi, isint=False):
	p = (pg.appendInt if isint else pg.appendFloat)(nm, label=lb)[0]
	p.default = p.val = v
	p.min, p.max, p.normMin, p.normMax, p.clampMin, p.clampMax = lo, hi, lo, hi, True, True
	return p

def toggle(nm, lb, v):
	p = pg.appendToggle(nm, label=lb)[0]
	p.default = p.val = v
	return p

def menu(nm, lb, names, labels, v):
	p = pg.appendMenu(nm, label=lb)[0]
	p.menuNames, p.menuLabels = names, labels
	p.default = p.val = v
	return p

ALIGN = (['left', 'center', 'right'], ['Left', 'Center', 'Right'], 'center')
p = pg.appendStrMenu('Look', label='Look')[0]
p.default = p.val = ''
pg.appendPulse('Loadlook', label='Load Look')
pg.appendPulse('Undolook', label='Undo Load')
p = pg.appendStr('Lookname', label='Save As')[0]
p.default = p.val = ''
pg.appendPulse('Savelook', label='Save Look')
p = pg.appendStr('Lookinfo', label='Info')[0]
p.readOnly = True
color('Bg', 'Background', (0, 0, 0), True)
color('Accent', 'Accent', (0.863, 1.0, 0.18))
toggle('Boxfill', 'Box Fill', True).startSection = True
color('Box', 'Box Color', (0.106, 0.106, 0.106))
number('Borderwidth', 'Border Width', 0, 0, 8, True)
color('Border', 'Border Color', (0.35, 0.35, 0.35))
number('Radius', 'Corner Radius', 0, 0, 60, True)
number('Gap', 'Spacing', 16, 2, 40, True)
toggle('Innerfill', 'Inner Fill (off = outline)', True).startSection = True
color('Inner', 'Inner Color', (0.198, 0.198, 0.198))
toggle('Groupframe', 'Group Frame (Titles)', False)
color('Lines', 'Line Color (XY cross, outlines)', (0.552, 0.552, 0.552))
number('Linewidth', 'Line Width', 3, 1, 10, True)
menu('Buttonline', 'Button Outline', ['control', 'lines'], ['Control Color', 'Line Color'], 'control')
color('Text', 'Label Color', (0.92, 0.92, 0.92), True)
p = pg.appendStrMenu('Font', label='Label Font')[0]
p.default = p.val = 'builtin'   # un nombre vacío rompe el menú
toggle('Bold', 'Label Bold', False)
number('Textsize', 'Text Size', 1, 0.6, 1.4)
menu('Labelalign', 'Label Align', *ALIGN)
toggle('Uppercase', 'Uppercase Labels', False)
color('Value', 'Value Color', (0.92, 0.92, 0.92), True)
p = pg.appendStrMenu('Valuefont', label='Value Font')[0]
p.default = p.val = 'same'
menu('Valueweight', 'Value Weight', ['same', 'regular', 'bold'], ['Same as Label', 'Regular', 'Bold'], 'same')
number('Valuesize', 'Value Size (x Text Size)', 1, 0.5, 1.8)
menu('Valuealign', 'Value Align', *ALIGN)

pg = comp.appendCustomPage('Families')
for i, (nm, v, m) in enumerate((('Effects', (0.863, 1.0, 0.18), '*FX'), ('Generators', (0.251, 0.878, 1.0), '*GEN *3D'),
								('Control', (1.0, 0.584, 0.0), '*CTRL *MIX *OUT *XPORT')), 1):
	p = pg.appendStr('Fam%dname' % i, label='Family %d Name' % i)[0]
	p.default = p.val = nm
	p.startSection = i > 1
	color('Fam%dcol' % i, 'Family %d Color' % i, v)
	p = pg.appendStr('Fam%dmatch' % i, label='Family %d Modules' % i)[0]
	p.default = p.val = m
pg.appendPulse('Allauto', label='Use Families on All Controls')[0].startSection = True
pg = comp.appendCustomPage('Setups')
p = pg.appendStrMenu('Setup', label='Setup')[0]
p.default = p.val = ''
pg.appendPulse('Loadsetup', label='Load')
pg.appendPulse('Undoload', label='Undo Load')
p = pg.appendStr('Setupname', label='Save As')[0]
p.default = p.val = ''
p.startSection = True
pg.appendPulse('Savesetup', label='Save')
p = pg.appendStr('Setupinfo', label='Info')[0]
p.readOnly = True
p = pg.appendFolder('Folder', label='Folder (empty = Documents)')[0]
p.default = p.val = ''
p.startSection = True
if saved and 'Boxr' not in saved and 'Bgr' in saved:  # lista de la 1.2: los grises salían de mezclar fondo y texto
	for nm, k in (('Box', 0.115), ('Inner', 0.215), ('Lines', 0.6), ('Value', 1)):
		for c in 'rgb':
			saved[nm + c] = saved['Bg' + c] + (saved['Text' + c] - saved['Bg' + c]) * k
for name, val in saved.items():
	if name not in ('Connect', 'Learn', 'Editlayout') and getattr(comp.par, name, None) is not None:
		setpar(comp, name, val)

# ---------------------------------------------------------------------------
# 2. util
# ---------------------------------------------------------------------------
LINK = r'''# link: habla con la Tab5 desde un hilo propio (Windows). TouchDesigner solo deja y recoge datos: nunca espera al USB.
# El aparato se abre por su ruta USB, no por su COM, que puede coincidir con el de un Bluetooth.
import collections
import ctypes as C
import threading
import time

K = C.WinDLL('kernel32', use_last_error=True)
H, U = C.c_void_p, C.c_uint32


class OV(C.Structure):
	_fields_ = [('a', C.c_size_t), ('b', C.c_size_t), ('o', U), ('p', U), ('h', H)]


for name, res, args in (('CreateFileW', H, [C.c_wchar_p, U, U, H, U, U, H]), ('CreateEventW', H, [H, C.c_int, C.c_int, H]),
						('WriteFile', C.c_int, [H, H, U, H, H]), ('ReadFile', C.c_int, [H, H, U, H, H]),
						('GetOverlappedResult', C.c_int, [H, H, H, C.c_int]), ('CancelIoEx', C.c_int, [H, H]),
						('WaitForMultipleObjects', U, [U, H, C.c_int, U]), ('SetEvent', C.c_int, [H]),
						('SetCommTimeouts', C.c_int, [H, H]), ('EscapeCommFunction', C.c_int, [H, U]), ('CloseHandle', C.c_int, [H])):
	getattr(K, name).restype, getattr(K, name).argtypes = res, args

CHUNK, FLY = 4096, 8     # trozos más pequeños corren más fuera de TD, pero dentro sus miles de llamadas compiten por Python (12 img/s frente a 28)
STUCK = 2.0              # s sin que la Tab5 acepte nada: se cierra
ALONE = 15.0             # s sin noticias de TouchDesigner (módulo borrado, proyecto cerrado): el hilo termina


class Link:
	def __init__(self, path):
		self.path, self.state, self.error = path, 'opening', ''
		self.tx, self.rx, self.cmd = collections.deque(), collections.deque(), collections.deque()
		self.pending = 0                                 # bytes sin entregar
		self.alive = time.perf_counter()
		self.stop = False
		self.kick = K.CreateEventW(None, 0, 0, None)
		threading.Thread(target=self._run, name='tab5CTRL', daemon=True).start()

	# ---- desde TouchDesigner: todo vuelve al momento
	def write(self, b):
		if self.state in ('opening', 'open'):
			self.pending += len(b)
			self.tx.append(b)
			K.SetEvent(self.kick)

	def lines(self):
		self.alive = time.perf_counter()
		out = []
		while self.rx:
			out.append(self.rx.popleft())
		return out

	def rts(self, on):
		self.cmd.extend((3 if on else 4, 6))         # Windows no envía RTS hasta que después se toca DTR
		K.SetEvent(self.kick)

	def close(self):
		self.stop = True
		K.SetEvent(self.kick)

	# ---- el hilo
	def _run(self):
		h, slots, r = None, [], None
		try:
			h = K.CreateFileW(self.path, 0xC0000000, 0, None, 3, 0x40000000, None)
			if h in (None, H(-1).value):
				h = None
				raise OSError('in use by another program' if C.get_last_error() == 5 else 'cannot open it (%d)' % C.get_last_error())
			K.EscapeCommFunction(h, 6)                   # DTR y RTS apagados: así no se reinicia
			K.EscapeCommFunction(h, 4)
			K.SetCommTimeouts(h, C.byref((U * 5)(0xffffffff, 0xffffffff, 1000, 0, 0)))     # leer: en cuanto llega algo
			self.state = 'open'
			self._loop(h, slots)
		except Exception as e:
			self.error = str(e)
		finally:
			self.state = 'closed'
			if h is not None:
				K.CancelIoEx(h, None)
				n = U()
				for o, _, _ in slots:                    # los búferes no se sueltan hasta que Windows termina con ellos
					K.GetOverlappedResult(h, C.byref(o), C.byref(n), 1)
				K.CloseHandle(h)
			for o, _, _ in slots:
				K.CloseHandle(o.h)

	def _loop(self, h, slots):
		def slot():
			o = OV()
			o.h = K.CreateEventW(None, 1, 0, None)
			return o

		def start(f, o, addr, n):
			if not f(h, addr, n, None, C.byref(o)) and C.get_last_error() != 997:
				raise OSError('disconnected')

		def done(o, n):
			if K.GetOverlappedResult(h, C.byref(o), C.byref(n), 0):
				return True
			if C.get_last_error() in (996, 997):
				return False
			raise OSError('disconnected')

		n, rbuf, ro, text = U(), C.create_string_buffer(4096), slot(), b''
		slots.append((ro, rbuf, 0))                      # slots[0] = lectura; el resto, escrituras en orden
		start(K.ReadFile, ro, C.addressof(rbuf), 4096)
		free, buf, off, moved = [], None, 0, time.perf_counter()
		while not self.stop:
			t = time.perf_counter()
			if t - self.alive > ALONE:
				return
			while self.cmd:
				K.EscapeCommFunction(h, self.cmd.popleft())
			while done(ro, n):
				if n.value:
					text += rbuf.raw[:n.value]
					*full, text = text.split(b'\n')
					self.rx.extend(x.decode('utf-8', 'replace').strip('\r') for x in full)
					text = text[-4096:]
				start(K.ReadFile, ro, C.addressof(rbuf), 4096)
			while len(slots) > 1 and done(slots[1][0], n):
				o, _, size = slots.pop(1)
				free.append(o)
				self.pending -= size
				moved = t
			while len(slots) <= FLY:
				if buf is None:
					if not self.tx:
						break
					data = self.tx.popleft()
					buf, off = C.create_string_buffer(data, len(data)), 0
				size = min(CHUNK, len(buf) - off)
				if len(slots) == 1:
					moved = t
				o = free.pop() if free else slot()
				slots.append((o, buf, size))
				start(K.WriteFile, o, C.addressof(buf) + off, size)
				off += size
				if off >= len(buf):
					buf = None
			if len(slots) > 1 and t - moved > STUCK:
				raise OSError('the Tab5 stopped listening')
			ev = [ro.h, self.kick]
			if len(slots) > 1:                           # despertar cuando vaya por la mitad, no en cada paquete
				ev.append(slots[max(1, (len(slots) - 1) // 2)][0].h)
			K.WaitForMultipleObjects(len(ev), (H * len(ev))(*ev), 0, 250)
		for o in free:
			K.CloseHandle(o.h)
'''

UTIL = r'''# util: lista de controles ↔ Tab5. Protocolo en builds/tab5CTRL/diseno.md
import base64
import colorsys
import ctypes
import fnmatch
import glob
import json
import os
import random
import re
import struct
import time
import zlib

import cv2
import numpy as np

try:
	import winreg
except ImportError:
	winreg = None                                    # Mac

STATE = {}
FW = '0.12'                     # versión del firmware que entiende este protocolo
F = ['label', 'target', 'par', 'widget', 'page', 'size', 'color', 'min', 'max', 'step', 'pary', 'miny', 'maxy']
EMPTY = {'label': '', 'target': '', 'par': '', 'widget': 'auto', 'page': 1, 'size': 's1', 'color': 'auto',
		 'min': 0.0, 'max': 1.0, 'step': 0.0, 'pary': '', 'miny': 0.0, 'maxy': 1.0}
COLS, ROWS, HEAD, BAND, MAXPAGE = 8, 4, 72, 40, 8      # la rejilla va en medias casillas
PV_SHARE = 0.85                # parte del USB para el preview; el resto, para los controles
PX = (26, 40)                  # alto de la letra pequeña y la grande con Text Size 1
SPAN = {'s1': (2, 2), 'w2': (4, 2), 'h2': (2, 4), 's4': (4, 4), 'w4': (8, 2), 'full': (8, 4)}
SPAN.update({'u%dx%d' % (w, h): (w, h) for w in range(1, 9) for h in range(1, 5) if (w, h) not in SPAN.values()})
COLORS = {'red': 'FF3B30', 'orange': 'FF9500', 'yellow': 'FFD60A', 'green': '32D74B', 'cyan': '40E0FF',
		  'blue': '4C7DFF', 'purple': 'B45CFF', 'pink': 'FF0080'}


def state(comp):
	return STATE.setdefault(comp.path, {})


def status(comp, msg):
	comp.par.Learnstatus.val = msg


def link_status(comp, msg):
	if comp.par.Status.val != msg:
		comp.par.Status.val = msg


def nctl(comp):
	n = comp.seq.Ctl.numBlocks
	return 0 if n == 1 and not comp.par.Ctl0par.eval() and comp.par.Ctl0widget.eval() not in ('title', 'preview', 'meter') else n


def schedule(comp):
	state(comp)['tcheck'] = 0


def kind(par):
	if par.isPulse or par.isMomentary:
		return 'pulse'
	if par.isToggle:
		return 'toggle'
	if par.isMenu:
		return 'menu'
	if par.style in ('Str', 'File', 'Filesave', 'Folder'):
		return 'str'
	return 'num' if par.isNumber else None           # color: cada componente es un número


MAXPADS = 24
MAXTEXT = 600                        # bytes de un texto (TEXT_MAX en el firmware)
OK = {'text': 'str', 'fader': 'num', 'hfader': 'num', 'knob': 'num', 'toggle': 'toggle', 'button': 'pulse', 'segments': 'menu', 'stepper': 'menu'}


def find_pars(comp, d, names):
	"""Los parámetros de un campo: 'Speed', 'Cue1 Cue2', 'Cue*', o de otro módulo, 'colorFX/Speed'."""
	out = []
	for n in (names or '').split():
		path, _, n = n.rpartition('/')
		o = target_op(comp, path or d['target'])
		if o is not None:
			out += [q for q in o.pars(n) if not any(q is x or (q.owner is x.owner and q.name == x.name) for x in out)]
	return out


def resolve(comp, d):
	return next(iter(find_pars(comp, d, d['par'])), None)


def widget(d, par):
	if d['widget'] in ('title', 'preview', 'meter'):
		return d['widget']
	if par is None:
		return None
	k = kind(par)
	w = d['widget']
	if w == 'text' and par.style == 'StrMenu' or w == 'color' and par.style in ('RGB', 'RGBA') or w in ('xy', 'tilt') and k == 'num' or w == 'pads' and k in ('menu', 'pulse', 'toggle'):
		return w
	if k is None or OK.get(w) == k and not (w == 'segments' and len(par.menuNames) > 4):
		return w if k else None
	return {'str': 'text', 'pulse': 'button', 'toggle': 'toggle', 'num': 'fader',
			'menu': 'segments' if 2 <= len(par.menuNames or []) <= 4 else 'stepper'}[k]


def get_ctl(comp, k):
	d = {}
	for f in F:
		p = getattr(comp.par, 'Ctl%d%s' % (k, f), None)
		d[f] = p.eval() if p is not None else None
	return d


def set_ctl(comp, k, d):
	for f, v in d.items():
		p = getattr(comp.par, 'Ctl%d%s' % (k, f), None)
		if p is not None and v is not None:
			p.val = v


def target_op(comp, t):
	if not t:
		return None
	o = comp.parent().op(t)
	return o if o is not None else op(t)


def rel_path(comp, o):
	base = comp.parent()
	return o.path[len(base.path) + 1:] if o.path.startswith(base.path + '/') else o.path


def learn_label(par):
	"""Etiqueta de la fila: la del parámetro, sin la aclaración entre paréntesis si es larga (en un campo no cabe) y con
	la componente en los pars de varias (Custom Size 1 / 2, Position X / Y: todas comparten etiqueta)."""
	lb = par.label
	if len(lb) > 24:
		lb = re.sub(r'\s*\([^()]*\)\s*$', '', lb) or lb
	if len(par.tuplet) > 1 and kind(par) == 'num':
		lb += ' ' + par.name[len(par.tupletName):].upper()
	return lb


def delete_ctl(comp, k):
	n = nctl(comp)
	for j in range(k, n - 1):                        # desplaza los de detrás y quita el último
		set_ctl(comp, j, get_ctl(comp, j + 1))
	if n > 1:
		comp.seq.Ctl.numBlocks = n - 1
	else:
		set_ctl(comp, 0, EMPTY)                      # el último: queda el bloque vacío
	schedule(comp)


def move_ctl(comp, k, dk):
	j = k + dk
	if k >= nctl(comp) or j < 0 or j >= nctl(comp):
		return
	a, b = get_ctl(comp, k), get_ctl(comp, j)
	set_ctl(comp, k, b)
	set_ctl(comp, j, a)
	schedule(comp)


def on_block_pulse(comp, par):
	b = par.sequenceBlock
	if b is None:
		return
	k = b.index
	what = par.name[len('Ctl%d' % k):]
	if what == 'delete':
		delete_ctl(comp, k)
	elif what == 'up':
		move_ctl(comp, k, -1)
	elif what == 'down':
		move_ctl(comp, k, 1)


def chan_name(label, used):
	n = re.sub(r'[^0-9a-zA-Z_]+', '_', (label or 'ctl').strip().lower()).strip('_') or 'ctl'
	if n[0].isdigit():
		n = 'c' + n
	base, i = n, 2
	while n in used:
		n = '%s%d' % (base, i)
		i += 1
	used.add(n)
	return n


def user_change(comp, par, who):
	"""¿Cambio a mano? Deja 'Parameter Change: <label>' en la lista de deshacer de TD (midiCTRL #310). TD guarda mal
	los caracteres que no son ASCII ('·' llega como dos letras): se comparan sin ellos. Reset, pegar y soltar no llevan el
	nombre: valen si la entrada es nueva (no la que ya había al encender Learn ni la que usó otro parámetro)."""
	try:
		if not ui.undo.globalState:
			return True
		st = ui.undo.undoStack
	except Exception:
		return True
	if not st:
		return False
	pre = 'Parameter Change: '
	if st[0].startswith(pre):
		return plain(st[0][len(pre):]) == plain(par.label)
	if st[0] not in HAND:
		return False
	s = state(comp)
	sig = undo_sig()
	if sig == s.get('undosig') and s.get('undowho') != who:
		return False
	s['undosig'], s['undowho'] = sig, who
	return True


HAND = ('Parameter Change', 'Reset Parameter', 'Paste Parameter', 'Drop Parameter', 'Drop Parameter(s)',
		'Drop Script Parameter')


def plain(t):
	return re.sub(r'[^ -~]+', '', t).strip()


def undo_sig():
	try:
		st = ui.undo.undoStack
		return (len(st), tuple(st[:3]))
	except Exception:
		return None


def pack(items):
	"""Coloca los controles de una página en la rejilla de 8 x 4 medias casillas, en orden y en el primer hueco.
	items = [(id, tamaño, es título)]. Un título abre un grupo con lo que le sigue: de toda la fila (1 x 1) o del ancho de
	su tamaño, y entonces el grupo siguiente se pone al lado si cabe. Devuelve ({id: (fila, col, ancho, alto)},
	{id del título: [fila, col, ancho, fila final]}, [los que no caben])."""
	occ, pos, titles, out = set(), {}, {}, []
	cur, x0, wide, floor = None, 0, COLS, 0
	for k, size, title in items:
		w, h = SPAN.get(size, (2, 2))
		if title:
			w = COLS if size == 's1' else w
			if cur is not None and x0 + wide + w <= COLS:
				row, x = floor, x0 + wide
			else:
				row, x = max([y + 1 for y, _ in occ] + [q[0] + 1 for q in titles.values()] + [0]), 0
			if row >= ROWS:
				out.append(k)
				continue
			cur, x0, wide, floor = k, x, w, row
			titles[k] = [row, x, w, row]
			continue
		w = min(w, wide)
		spot = next(((y, x) for y in range(floor, ROWS - h + 1) for x in range(x0, x0 + wide - w + 1)
					 if not any((y + j, x + i) in occ for j in range(h) for i in range(w))), None)
		if spot is None:
			out.append(k)
			continue
		occ |= {(spot[0] + j, spot[1] + i) for j in range(h) for i in range(w)}
		pos[k] = spot + (w, h)
		if cur is not None:
			titles[cur][3] = max(titles[cur][3], spot[0] + h)
	return pos, titles, out


def page_items(comp, page):
	ds = [(k, get_ctl(comp, k)) for k in range(nctl(comp))]
	return [(k, d['size'], d['widget'] == 'title') for k, d in ds if d['page'] == page]


def free_page(comp, title=False, size='s1'):
	"""Página donde cabe uno más: la que se ve en la Tab5 o la siguiente con hueco."""
	for p in range(int(comp.par.Screenpage.eval()), MAXPAGE + 1):
		if not pack(page_items(comp, p) + [(-1, size, title)])[2]:
			return p
	return MAXPAGE


def new_block(comp, d):
	k = nctl(comp)
	if k >= comp.seq.Ctl.numBlocks:
		comp.seq.Ctl.numBlocks = k + 1
		for f in ('widget', 'size', 'color'):
			p, p0 = comp.par['Ctl%d%s' % (k, f)], comp.par['Ctl0' + f]
			p.menuNames, p.menuLabels = list(p0.menuNames), list(p0.menuLabels)
	set_ctl(comp, k, {**EMPTY, **d})
	schedule(comp)
	return k


def show_page(comp, p):
	if comp.par.Screenpage.eval() != p:
		comp.par.Screenpage = p


def add_title(comp):
	p = free_page(comp, True)
	new_block(comp, {'label': 'Title', 'widget': 'title', 'page': p})
	show_page(comp, p)


def chops(comp, path):
	"""El CHOP de esa ruta o, si es un módulo, los de sus salidas."""
	o = target_op(comp, path) if path else None
	if o is None or o.isCHOP:
		return [o] if o is not None else []
	return [c.outOP for c in o.outputConnectors if c.outOP is not None and c.outOP.isCHOP] if o.isCOMP else []


def meter_chop(comp, d):
	return next((o for o in chops(comp, d['target']) if (o.chan(d['par']) if d['par'] else o.numChans)), None)


def meter_read(c):
	"""Valor de un medidor: el canal o, si no lo hay, un parámetro con ese nombre. None si ya no está."""
	o = c['chop']
	if o is not None:
		ch = (o.chan(c['name']) if c['name'] else o.chan(0) if o.numChans else None) if o.valid else None
		return ch.eval() if ch is not None else None
	return c['par'].eval() if c['par'] is not None and c['par'].valid and c['par'].isNumber else None


def add_meters(comp):
	o = comp.par.Metersource.eval()
	path = rel_path(comp, o) if o is not None else ''
	names = [ch.name for q in chops(comp, path) for ch in q.chans()]
	if not names:
		status(comp, 'Meter Source: choose a CHOP, or a module with a CHOP output')
		return
	want = comp.par.Meterchan.eval().split()
	names = [n for n in names if any(fnmatch.fnmatchcase(n, w) for w in want)] if want else names[:1]
	if not names:
		status(comp, 'Meters: %s has no channel like that' % o.name)
		return
	for n in names[:16]:
		page = free_page(comp)
		new_block(comp, {'label': n, 'target': path, 'par': n, 'widget': 'meter', 'page': page})
	show_page(comp, page)
	status(comp, 'added: %d meter%s of %s' % (min(16, len(names)), 's' if len(names) > 1 else '', o.name))


def add_preview(comp):
	"""Una página nueva con la imagen de Preview Source a pantalla completa."""
	o = comp.par.Previewsource.eval()
	if o is None or preview_top(comp, rel_path(comp, o)) is None:
		status(comp, 'Preview Source: choose a TOP, or a module with an image output')
		return
	used = [d['page'] for d in (get_ctl(comp, k) for k in range(nctl(comp)))]
	p = max(used, default=0) + 1
	if p > MAXPAGE:
		status(comp, 'Preview: there is no free page')
		return
	new_block(comp, {'label': o.name, 'target': rel_path(comp, o), 'widget': 'preview', 'size': 'full', 'page': p})
	show_page(comp, p)
	status(comp, 'added: preview of %s, page %d' % (o.name, p))


def num_range(par):
	lo, hi = par.normMin, par.normMax
	return (lo, hi) if hi > lo else (par.min, par.max) if par.max > par.min else (0.0, 1.0)


def join(comp, k):
	"""Une este control y el siguiente: dos números = XY; botones o toggles = pads; una imagen y un XY = imagen táctil."""
	if k + 1 >= nctl(comp):
		status(comp, 'Join: there is no next control')
		return
	a, b = get_ctl(comp, k), get_ctl(comp, k + 1)
	pa, pb = resolve(comp, a), resolve(comp, b)
	wa, wb = widget(a, pa), widget(b, pb)
	if {wa, wb} == {'preview', 'xy'}:
		i, j, pic, xy = (k, k + 1, a, b) if wa == 'preview' else (k + 1, k, b, a)
		set_ctl(comp, i, {**{f: xy[f] for f in ('min', 'max', 'miny', 'maxy')}, 'par': far(xy, xy['par'], pic), 'pary': far(xy, xy['pary'], pic)})
		delete_ctl(comp, j)
		return
	kinds = [kind(p) for d in (a, b) for p in find_pars(comp, d, d['par'])]
	if kinds and pa is not None and pb is not None and set(kinds) <= {'pulse', 'toggle'} and {wa, wb} <= {'button', 'toggle', 'pads'}:
		if len(kinds) > MAXPADS:
			status(comp, 'Pads: %d at most' % MAXPADS)
			return
		set_ctl(comp, k, {'widget': 'pads', 'par': a['par'] + ' ' + far(b, b['par'], a)})
		delete_ctl(comp, k + 1)
		return
	nums = ('fader', 'hfader', 'knob')
	if wa in nums and wb in nums and pa.style in ('RGB', 'RGBA') and pa.owner is pb.owner and pa.tupletName == pb.tupletName:
		while k + 1 < nctl(comp):                    # los faders R, G y B seguidos pasan a ser un solo control de color
			d = get_ctl(comp, k + 1)
			q = resolve(comp, d)
			if q is None or q.owner is not pa.owner or q.tupletName != pa.tupletName or widget(d, q) not in nums:
				break
			delete_ctl(comp, k + 1)
		set_ctl(comp, k, {'label': pa.label, 'widget': 'color', 'par': pa.tuplet[0].name})
		return
	if wa not in nums or wb not in nums or a['target'] != b['target'] or '/' in a['par'] + b['par']:
		status(comp, 'Join: two numbers of the same module, buttons or toggles, or a preview and an XY pad')
		return
	name = re.sub(r'\s+X$', '', a['label']) or a['label']
	set_ctl(comp, k, {'label': name, 'widget': 'xy', 'pary': b['par'], 'miny': b['min'], 'maxy': b['max'], 'step': 0.0})
	delete_ctl(comp, k + 1)


def far(d, names, to):
	"""Los parámetros de un control, escritos para otro: con la ruta del módulo si no es el mismo."""
	return ' '.join(n if '/' in n or d['target'] == to['target'] else d['target'] + '/' + n for n in names.split())


def fill_y(comp, k):
	"""Widget = XY Pad a mano: si el parámetro es de una pareja (X, Y), la Y se rellena sola."""
	d = get_ctl(comp, k)
	par = resolve(comp, d)
	if d['pary'] or par is None or kind(par) != 'num' or par.style in ('RGB', 'RGBA'):
		return
	t = list(par.tuplet)
	i = [q.name for q in t].index(par.name)
	if i + 1 < len(t):
		lo, hi = num_range(t[i + 1])
		set_ctl(comp, k, {'pary': t[i + 1].name, 'miny': lo, 'maxy': hi})


def on_block(comp, par):
	b = par.sequenceBlock
	if par.name == 'Ctl%djoinxy' % b.index:
		join(comp, b.index)
	else:
		on_block_pulse(comp, par)


def clear_all(comp):
	comp.seq.Ctl.numBlocks = 1
	set_ctl(comp, 0, EMPTY)
	status(comp, 'list cleared')
	schedule(comp)


def add_ctl(comp, par):
	if par.style in ('RGB', 'RGBA'):
		pars = list(par.tuplet)[:3 if comp.par.Learncolor.eval() == 'faders' else 1]
	else:
		pars = [par]
	done, one = [], par.style in ('RGB', 'RGBA') and len(pars) == 1
	for par in pars:
		if any(d['target'] == rel_path(comp, par.owner) and ({q.name for q in par.tuplet} if one else {par.name}) & {d['par'], d['pary']}
			   for d in (get_ctl(comp, k) for k in range(nctl(comp)))):
			continue
		lo, hi = num_range(par) if kind(par) == 'num' else (0.0, 1.0)
		size = 'u4x1' if kind(par) == 'str' else 's1'
		page = free_page(comp, size=size)
		new_block(comp, {'size': size, 'widget': 'color' if one else 'auto', 'label': par.label if one else learn_label(par), 'target': rel_path(comp, par.owner), 'par': par.name,
						 'page': page, 'min': lo, 'max': hi})
		show_page(comp, page)
		done.append(par.label)
	if not done:
		status(comp, 'already on the Tab5: %s' % par.label)
	else:
		status(comp, 'added: %s (%s), page %d' % (done[0], par.owner.name, comp.par.Screenpage.eval()))
	schedule(comp)


# ---- learn (como consoleCTRL)
def learn_scope(comp):
	root = comp.parent()
	skip = [comp.path] + [o.path for o in root.findChildren(type=COMP, tags=['consoleCTRL', 'tab5CTRL'])]
	return [o.path for o in root.findChildren(type=COMP)
			if o.customPars and not any(o.path == p or o.path.startswith(p + '/') for p in skip)]


def set_learn(comp, on):
	s = state(comp)
	s.pop('lastpar', None)
	s['undosig'] = undo_sig()
	comp.op('learn_watch').par.op = ' '.join(learn_scope(comp)) if on else ''
	status(comp, 'Learn: move a parameter of any module' if on else '')


def on_par(comp, par):
	if not comp.par.Learn.eval() or par.readOnly or par.mode != ParMode.CONSTANT:
		return
	if par.owner.path == comp.path or par.owner.path.startswith(comp.path + '/'):
		return
	s = state(comp)
	if time.perf_counter() - s.get('twrite', -9) < 0.25:
		return                                       # lo acaba de mover la propia Tab5
	if kind(par) is None:
		status(comp, 'type not supported: %s.%s' % (par.owner.name, par.name))
		return
	who = (par.owner.path, par.name)
	lp = s.get('lastpar')
	if lp is not None and lp[0] != who and absTime.frame - lp[1] <= 30 and kind(par) != 'pulse':
		return
	if kind(par) != 'pulse' and not user_change(comp, par, who):
		return
	s['lastpar'] = (who, absTime.frame)
	add_ctl(comp, par)


# ---- maqueta
def clean(t):
	return re.sub(r'[\t\r\n]+', ' ', str(t)).strip()[:60]


def hexc(r, g, b):
	return '%02X%02X%02X' % tuple(int(round(max(0, min(1, x)) * 255)) for x in (r, g, b))


def rgb(comp, n):
	return [getattr(comp.par, n + c).eval() for c in 'rgb']


def style_line(comp):
	"""Orden de los campos: ver STYLE en el firmware. Sin relleno, la caja toma el color del fondo, y lo de dentro el de la caja."""
	p = comp.par
	bg, tx = rgb(comp, 'Bg'), rgb(comp, 'Text')
	box = rgb(comp, 'Box') if p.Boxfill.eval() else bg
	inner = rgb(comp, 'Inner') if p.Innerfill.eval() else box
	side = {'left': 0, 'center': 1, 'right': 2}
	return 'STYLE\t' + '\t'.join(str(x) for x in (
		hexc(*bg), hexc(*box), hexc(*inner), hexc(*tx), hexc(*[a + (b - a) * 0.6 for a, b in zip(bg, tx)]), hexc(*rgb(comp, 'Accent')),
		p.Radius.eval(), int(p.Fadermode.eval() == 'relative'), hexc(*rgb(comp, 'Lines')), hexc(*rgb(comp, 'Value')), hexc(*rgb(comp, 'Border')),
		p.Borderwidth.eval(), p.Linewidth.eval(), int(p.Buttonline.eval() == 'lines'), side[p.Labelalign.eval()], side[p.Valuealign.eval()],
		int(not p.Innerfill.eval()), round(p.Textsize.eval(), 2), round(1.5 * p.Textsize.eval() * p.Valuesize.eval(), 2)))


def ctl_color(comp, d):
	"""Color de un control: fijo, de una familia, o Auto = la primera familia cuyo patrón coincide con el nombre del módulo."""
	c = d['color']
	if c in COLORS:
		return COLORS[c]
	if c == 'auto':
		for i in (1, 2, 3):
			pats = comp.par['Fam%dmatch' % i].eval().replace(',', ' ').split()
			if any(fnmatch.fnmatch(n, q) for n in d['target'].split('/') if n for q in pats):
				c = 'family%d' % i
				break
	if c.startswith('family'):
		return hexc(*rgb(comp, 'Fam%scol' % c[-1]))
	return hexc(*rgb(comp, 'Text' if c == 'text' else 'Accent'))


def family_names(comp):
	"""El menú Color enseña los nombres de las familias."""
	new = ['Family %d%s' % (i, ' (%s)' % n if n else '') for i, n in ((i, comp.par['Fam%dname' % i].eval().strip()) for i in (1, 2, 3))]
	for k in range(comp.seq.Ctl.numBlocks):
		p = comp.par['Ctl%dcolor' % k]
		labels = list(p.menuLabels)
		if labels[1:4] != new:
			p.menuLabels = labels[:1] + new + labels[4:]


def all_auto(comp):
	for k in range(nctl(comp)):
		set_ctl(comp, k, {'color': 'auto'})
	schedule(comp)


def layout(comp):
	"""(controles resueltos, texto de la maqueta con todas las páginas)."""
	cs, lines, used, lost = [], [], set(), []
	pages = {}
	for k in range(nctl(comp)):
		d = get_ctl(comp, k)
		par = resolve(comp, d)
		w = widget(d, par)
		c = {'id': k, 'par': par, 'w': w, 'lo': d['min'], 'hi': d['max'], 'step': d['step'], 'names': [], 'labels': [], 'pads': [],
			 'down': 0, 'chans': [], 'pary': None, 'loy': d['miny'], 'hiy': d['maxy'], 'on': False,
			 'label': (clean(d['label']).upper() if comp.par.Uppercase.eval() else clean(d['label'])) or '-', 'color': ctl_color(comp, d)}
		if w in ('xy', 'tilt') or w == 'preview' and d['par']:
			q = next(iter(find_pars(comp, d, d['pary'])), None)
			c['pary'] = q if q is not None and kind(q) == 'num' else None
			c['chans'] = [chan_name(d['label'] + '_x', used), chan_name(d['label'] + '_y', used)]
		elif w == 'color':
			c['chans'] = [chan_name(d['label'] + x, used) for x in ('_r', '_g', '_b')]
		elif w not in ('title', 'preview', 'text'):
			c['chans'] = [chan_name(d['label'], used)]
		if w in ('segments', 'stepper'):
			c['names'], c['labels'] = list(par.menuNames or []), [clean(x) for x in (par.menuLabels or [])]
		if w == 'preview':
			c['top'] = preview_top(comp, d['target'])
			c['touch'] = kind(par) == 'num' and c['pary'] is not None if par is not None else False
		elif w == 'meter':
			c['chop'], c['name'] = meter_chop(comp, d), d['par']
		elif w == 'color':
			c['rgb'] = list(par.tuplet)[:3]
		elif w == 'pads':
			if kind(par) == 'menu':
				c['names'], c['labels'] = list(par.menuNames or [])[:MAXPADS], [clean(x) for x in (par.menuLabels or [])][:MAXPADS]
			else:
				c['pads'] = [q for q in find_pars(comp, d, d['par']) if kind(q) in ('pulse', 'toggle')][:MAXPADS]
				c['labels'] = [clean(learn_label(q)) for q in c['pads']]
		cs.append(c)
		pages.setdefault(int(d['page']), []).append((k, d['size'], w == 'title'))
	names = [clean(x)[:16] for x in comp.par.Pagenames.eval().split(',')] if comp.par.Pagenames.eval().strip() else []
	npages = min(MAXPAGE, max(list(pages) + [len(names), 1]))
	GAP = int(comp.par.Gap.eval())
	cw = (1280 - GAP * (COLS + 1)) // COLS
	for p in sorted(pages):
		pos, titles, out = pack(pages[p])
		lost += out
		bands = {q[0] for q in titles.values()}
		ch = (720 - HEAD - GAP * ROWS - BAND * len(bands)) // ROWS
		top, y = [], HEAD
		for row in range(ROWS):
			y += BAND if row in bands else 0
			top.append(y)
			y += ch + GAP
		lines.append('GRID\t%d\t%d\t%d\t%d' % (p, cw, ch, GAP))
		for k, (row, col, w, end) in titles.items():
			c = cs[k]
			f = ['W', k, 'L', p, GAP + col * (cw + GAP), top[row] - BAND, cw * w + GAP * (w - 1), BAND - 8, c['color'], c['label']]
			if comp.par.Groupframe.eval() and end > row:
				f.append(top[end - 1] + ch - top[row] + BAND)
			lines.append('\t'.join(str(v) for v in f))
		for k, (row, col, w, h) in pos.items():
			c = cs[k]
			c['on'] = True
			t = {'fader': 'F', 'hfader': 'F', 'knob': 'K', 'pads': 'D', 'meter': 'G', 'color': 'C', 'text': 'E', 'toggle': 'T', 'button': 'B', 'segments': 'S', 'stepper': 'N', 'xy': 'X', 'tilt': 'M', 'preview': 'P'}.get(c['w'], 'N')
			c['page'], c['rect'] = p, (GAP + col * (cw + GAP), top[row], cw * w + GAP * (w - 1), ch * h + GAP * (h - 1))
			f = ['W', k, t, p, GAP + col * (cw + GAP), top[row], cw * w + GAP * (w - 1), ch * h + GAP * (h - 1),
				 c['color'], c['label']]
			more = c['labels'] if t == 'S' else ['p' if c['pads'] else 'm'] + [x[:20] for x in c['labels']] if t == 'D' else \
				[comp.par.Tiltrange.eval()] + ([] if c['pary'] is not None else ['1']) if t == 'M' else \
				['h'] if c['w'] == 'hfader' else ['1'] if c.get('touch') else []
			lines.append('\t'.join(str(v) for v in f + more))
	info = 'all fit (%d page%s)' % (npages, 's' if npages > 1 else '') if not lost else \
		"don't fit on their page: " + ', '.join(cs[k]['label'] for k in lost)
	if comp.par.Fitinfo.val != info:
		comp.par.Fitinfo.val = info
	tabs = 'TABS\t' + '\t'.join((names[i] if i < len(names) and names[i] else str(i + 1)) for i in range(npages))
	return cs, clean(comp.par.Title.eval()) + '\n' + '\n'.join([style_line(comp), tabs] + lines)


def span(c):
	return (c['hi'] - c['lo']) or 1e-9


def fmt(v, c, par, rng=None):
	if par is not None and par.style == 'Int':
		return '%d' % round(v)
	r = abs(rng if rng is not None else span(c))
	return ('%.0f' if r >= 500 else '%.1f' if r >= 50 else '%.2f') % v


SLIDES = ('fader', 'hfader', 'knob')


def read_color(c):
	"""Tono, saturación y brillo. Negro, blanco y grises no tienen tono: se guarda el último, para que el cursor no salte."""
	raw = tuple(float(q.eval()) for q in c['rgb'])
	x = [max(0.0, min(1.0, a)) for a in raw]
	h, s, v = colorsys.rgb_to_hsv(*x)
	last = c.get('hs') or (h, s)
	if max(abs(a - b) for a, b in zip(colorsys.hsv_to_rgb(last[0], last[1], v), x)) < 0.003:
		h, s = last
	elif s == 0:
		h = last[0]
	c['hs'] = (h, s)
	c['v3'] = v
	return h, '', raw, s


def reading(c):
	"""(valor para la Tab5, texto, valores para out1, segundo valor) de un control ahora mismo."""
	par, w = c['par'], c['w']
	if w == 'title' or w == 'preview' and not c['touch']:
		return 0.0, '', (0.0,) * len(c['chans']), 0.0
	if w == 'meter':
		v = meter_read(c)
		if v is None:
			return 0.0, 'missing', (0.0,), 0.0
		return max(0.0, min(1.0, (v - c['lo']) / span(c))), fmt(v, c, None), (float(v),), 0.0
	if w is None or not par.valid:
		return 0.0, 'missing', (0.0,) * len(c['chans']), 0.0
	if w == 'color':
		return read_color(c)
	if w == 'text':                                  # largo de más, o con expresión: se ve, pero no se edita
		x = str(par.eval() or '').replace('\r', '').replace('\t', ' ')
		b = x.encode('utf-8')
		fixed = len(b) > MAXTEXT or par.readOnly or par.mode not in (ParMode.CONSTANT, ParMode.BIND)
		return float(fixed), b[:MAXTEXT].decode('utf-8', 'ignore').replace('\\', '\\s').replace('\n', '\\n'), (), 0.0
	v = par.eval()
	if w == 'tilt' and c['pary'] is None:
		return max(0.0, min(1.0, (v - c['lo']) / span(c))), fmt(v, c, par), (float(v), 0.0), 0.5
	if w in ('xy', 'tilt', 'preview'):
		q = c['pary']
		if q is None or not q.valid:
			return 0.0, 'set Parameter Y', (float(v), 0.0), 0.0
		y, ry = q.eval(), (c['hiy'] - c['loy']) or 1e-9
		return (max(0.0, min(1.0, (v - c['lo']) / span(c))), fmt(v, c, par) + '  ' + fmt(y, c, q, ry), (float(v), float(y)),
				max(0.0, min(1.0, (y - c['loy']) / ry)))
	if w in SLIDES:
		return max(0.0, min(1.0, (v - c['lo']) / span(c))), fmt(v, c, par), (float(v),), 0.0
	if w == 'toggle':
		return (1.0, '', (1.0,), 0.0) if v else (0.0, '', (0.0,), 0.0)
	if w == 'button':
		return 0.0, '', (float(c['down']),), 0.0
	if c['pads']:
		m = sum(1 << i for i, q in enumerate(c['pads']) if q.valid and q.isToggle and q.eval())
		return float(m), '', (float(c['down']),), 0.0
	i = c['names'].index(v) if v in c['names'] else -1
	if w == 'pads':
		return float(1 << i) if i >= 0 else 0.0, '', (float(i),), 0.0
	return float(i), (c['labels'][i] if 0 <= i < len(c['labels']) else clean(v)), (float(i),), 0.0


# ---- tipografía: cualquier fuente de Windows, dibujada con GDI y enviada a la Tab5 en formato VLW
CHARS = list(range(0x21, 0x7F)) + list(range(0xA1, 0x100)) + [0x2013, 0x2014, 0x2018, 0x2019, 0x201C, 0x201D, 0x2022,
														   0x2026, 0x20AC]


def gdi():
	if not hasattr(ctypes, 'windll'):
		return None
	g = ctypes.WinDLL('gdi32')
	v, i, u = ctypes.c_void_p, ctypes.c_int, ctypes.c_uint
	for name, res, args in (('CreateCompatibleDC', v, [v]), ('DeleteDC', i, [v]), ('SelectObject', v, [v, v]),
							('DeleteObject', i, [v]), ('CreateFontW', v, [i] * 5 + [ctypes.c_uint32] * 8 + [ctypes.c_wchar_p]),
							('GetTextFaceW', i, [v, i, ctypes.c_wchar_p]), ('GetTextMetricsW', i, [v, v]),
							('GetGlyphIndicesW', ctypes.c_uint32, [v, ctypes.c_wchar_p, i, v, ctypes.c_uint32]),
							('GetGlyphOutlineW', ctypes.c_uint32, [v, u, u, v, ctypes.c_uint32, v, v])):
		f = getattr(g, name)
		f.restype, f.argtypes = res, args
	return g


def font_names():
	"""Familias instaladas (sin las verticales, que empiezan por @)."""
	g = gdi()
	if g is None:
		return []
	out = set()
	PROC = ctypes.WINFUNCTYPE(ctypes.c_int, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_uint32, ctypes.c_void_p)

	def each(lf, tm, kind, _):
		if kind & 4 or kind == 0:                    # TrueType / OpenType; las de mapa de bits no sirven
			out.add(ctypes.wstring_at(lf + 28))
		return 1
	g.EnumFontFamiliesExW.argtypes = [ctypes.c_void_p, ctypes.c_void_p, PROC, ctypes.c_void_p, ctypes.c_uint32]
	lf = (ctypes.c_byte * 92)()
	lf[23] = 1                                       # DEFAULT_CHARSET
	dc = g.CreateCompatibleDC(None)
	g.EnumFontFamiliesExW(dc, lf, PROC(each), None, 0)
	g.DeleteDC(dc)
	return sorted((n for n in out if n and n[0] != '@'), key=str.lower)


def make_vlw(name, bold, px):
	"""Fuente de px píxeles de alto (línea entera) en formato VLW, o None si no se puede."""
	g = gdi()
	if g is None:
		return None
	dc = g.CreateCompatibleDC(None)
	font = g.CreateFontW(int(px), 0, 0, 0, 700 if bold else 400, 0, 0, 0, 1, 0, 0, 4, 0, name)
	old = g.SelectObject(dc, font)
	try:
		face = ctypes.create_unicode_buffer(64)
		g.GetTextFaceW(dc, 64, face)
		if not face.value.lower().startswith(name[:31].lower()):
			return None                              # no está: Windows pondría otra
		tm = (ctypes.c_long * 16)()
		g.GetTextMetricsW(dc, tm)
		asc, desc = tm[1], tm[2]
		mat = (ctypes.c_short * 8)(0, 1, 0, 0, 0, 0, 0, 1)   # identidad (FIXED: fracción, entero)
		heads, bits = [], []
		for c in CHARS:
			idx = ctypes.c_uint16()
			g.GetGlyphIndicesW(dc, chr(c), 1, ctypes.byref(idx), 1)
			if idx.value == 0xFFFF:
				continue
			gm = (ctypes.c_byte * 20)()
			n = g.GetGlyphOutlineW(dc, c, 6, gm, 0, None, mat)
			if n == 0xFFFFFFFF:
				continue
			w, h, x, y, adv, _ = struct.unpack('IIiihh', bytes(gm))
			if n == 0:
				w = h = 0
				data = b''
			else:
				buf = (ctypes.c_ubyte * n)()
				g.GetGlyphOutlineW(dc, c, 6, gm, n, buf, mat)
				row, raw = (w + 3) & ~3, bytes(buf)
				data = b''.join(raw[r * row:r * row + w] for r in range(h)).translate(GRAY)
			if w > 255 or not 0 <= adv <= 255 or not -128 <= x <= 127:
				continue
			heads.append(struct.pack('>IIIIiiI', c, h, w, adv, y, x, 0))
			bits.append(data)
		if len(heads) < 20:
			return None
		return struct.pack('>IIIIII', len(heads), 11, int(px), 0, asc, desc) + b''.join(heads) + b''.join(bits)
	finally:
		g.SelectObject(dc, old)
		g.DeleteObject(font)
		g.DeleteDC(dc)


GRAY = bytes(min(255, round(i * 255 / 64)) for i in range(256))


def update_font(comp, s):
	"""Prepara las dos tipografías (títulos y valores) cuando cambian: s['font'] = (id, órdenes para la Tab5)."""
	p = comp.par
	name, size = p.Font.eval(), p.Textsize.eval()
	name2 = p.Valuefont.eval()
	bold, w = bool(p.Bold.eval()), p.Valueweight.eval()
	want = [(name, bold, max(12, round(PX[0] * size))),
			(name if name2 == 'same' else name2, bold if w == 'same' else w == 'bold', max(12, round(PX[1] * size * p.Valuesize.eval())))]
	want = [None if x[0] in ('', 'builtin') else x for x in want]
	if s.get('fontkey', 0) == want:
		return
	s.update(fontkey=want, font=(0, '', b'', 'FE\t0\t0\t0'), fontpos=None, fonttry=0)
	if want == [None, None]:
		return
	data = [make_vlw(*x) if x else b'' for x in want]
	if None in data:
		status(comp, 'font not available here: %s' % want[data.index(None)][0])
		return
	raw = b''.join(data)
	i = zlib.crc32(raw) or 1
	s['font'] = (i, 'FB\t%d\t%d' % (len(data[0]), len(data[1])), raw, 'FE\t%d\t%d\t%d' % ((i,) + tuple(x[2] if x else 24 for x in want)))


def send_font(comp, s, t):
	"""Un paso del envío de la tipografía. La Tab5 confirma cada tanda (FA): si algo se pierde, se repite desde ahí."""
	i, head, raw, tail = s['font']
	if s.get('fontscr') is None or s['fontscr'] == i or s.get('fonttry', 0) >= 3:
		return []
	pos = s.get('fontpos')
	if pos is None:                                  # empezar
		s.pop('fontack', None)
		s.update(fontpos=-1, tfont=t, tfq=t, fq=s.get('fq', 0) + 1, fonttry=s.get('fonttry', 0) + 1)
		return [head, 'FQ\t%d' % s['fq']] if raw else [tail]
	ask = lambda: s.update(tfq=t, fq=s.get('fq', 0) + 1) or 'FQ\t%d' % s['fq']
	ack = s.pop('fontack', None)
	if ack is None:
		if t - s['tfont'] > 5:
			s['fontpos'] = None                      # sin respuesta: desde el principio (tres intentos)
		elif t - s['tfq'] > 1 and raw:
			return [ask()]
		return []
	s['tfont'] = t
	if ack >= len(raw):
		return [tail]
	return ['FD\t%d\t%s' % (k, base64.b64encode(raw[k:k + 780]).decode())
			for k in range(ack, min(ack + 780 * 4, len(raw)), 780)] + [ask()]


# ---- preview de imagen: JPEG por USB, una imagen cada vez (la Tab5 avisa con JA cuando la ha dibujado)
def preview_top(comp, path):
	o = target_op(comp, path) if path else None
	if o is None or o.isTOP:
		return o
	if o.isCOMP:
		return next((c.outOP for c in o.outputConnectors if c.outOP is not None and c.outOP.isTOP), None)
	return None


def fit_preview(rect, label, src):
	"""(x, y, ancho y alto del JPEG, escala) para que la imagen quepa entera. El descompresor pide anchos múltiplos de 8."""
	x, y, w, h = rect
	top = 8 if label == '-' else 48
	x, y, w, h = x + 8, y + top, w - 16, h - top - 8
	k = 2 if w > 400 else 1                          # en grande, a la mitad: la Tab5 la dobla
	a = src.width / max(1, src.height)
	jw = int(min(w, h * a) / k) // 8 * 8
	jh = min(h // k, round(jw / a)) // 2 * 2
	if jw < 64 or jh < 64:
		return None
	return x + (w - jw * k) // 2, y + (h - jh * k) // 2, jw, jh, k


def send_preview(comp, s, t):
	if not (s.get('linked') and s.get('screenseq') == s.get('seq')) or comp.par.Editlayout.eval() or s.get('fontpos') is not None:
		return
	fly = s.setdefault('pvfly', [])                  # imágenes en camino: (hora, bytes). Dos, para no esperar entre una y otra
	if fly and t - fly[0][0] > 1.5:
		fly.clear()                                  # la Tab5 no contestó
	if len(fly) > 1:
		return
	if t - s.get('pvt', 0) < 1.0 / comp.par.Previewfps.eval() - 0.004:
		return
	page = comp.par.Screenpage.eval()
	where = (page, s['seq'], s.get('shown'))
	if s.get('pvwhere') != where:                    # la pantalla se ha repintado: hay que volver a mandarla
		s['pvwhere'], s['pvlast'] = where, None
	cs = [c for c in s.get('cs', []) if c['w'] == 'preview' and c['on'] and c['page'] == page
		  and c.get('top') is not None and c['top'].valid]
	if not cs:
		return
	s['pvn'] = s.get('pvn', -1) + 1                  # con varias, por turnos
	c = cs[s['pvn'] % len(cs)]
	f = fit_preview(c['rect'], c['label'], c['top'])
	if f is None:
		return
	x, y, w, h, k = f
	sel, res = comp.op('pv_select'), comp.op('pv_size')
	key = (c['top'].path, w, h)
	if s.get('pvkey') != key:
		s['pvkey'] = key
		sel.par.top = c['top'].path
		res.par.resolutionw, res.par.resolutionh = w, h
	one = len(cs) == 1
	a = res.numpyArray(delayed=one)                  # con una sola, sin esperar a la tarjeta gráfica (va un frame por detrás)
	if a is None or a.shape[:2] != (h, w):
		return
	if a.dtype != np.uint8:
		a = (np.clip(np.nan_to_num(a), 0, 1) * 255).astype(np.uint8)
	a = np.ascontiguousarray(a[::-1, :, 2::-1])
	q = s.get('pvq', 60)
	ok, b = cv2.imencode('.jpg', a, [cv2.IMWRITE_JPEG_QUALITY, q])
	if not ok:
		return
	b = b.tobytes()
	goal = 600000 * PV_SHARE / min(35, comp.par.Previewfps.eval())     # lo que cabe por el USB; más de 35 no las pinta la Tab5
	s['pvq'] = max(25, min(85, q + (-6 if len(b) > goal * 1.1 else 3 if len(b) < goal * 0.85 else 0)))
	if len(b) > 90000:
		return
	s['pvt'] = t
	crc = zlib.crc32(b)
	last = s.get('pvlast') or {}
	if one and last.get('key') == (c['id'], f, crc) and t - last['t'] < 1:
		return                                       # no ha cambiado: se repite una vez por segundo, por si acaso
	s['pvlast'] = {'key': (c['id'], f, crc), 't': t}
	fly.append((t, len(b)))
	send(comp, ('J\t%d\t%d\t%d\t%d\t%d\t%d\t%d\t%d\n' % (c['id'], x, y, w * k, h * k, k, len(b), crc)).encode() + b)


# ---- reordenar arrastrando en la Tab5
def move_to(comp, i, page, target):
	"""Lleva el control i a la página y al sitio de target (-1 = al final). Si algo deja de caber, no se mueve."""
	n = nctl(comp)
	if not (0 <= i < n and target < n and 1 <= page <= MAXPAGE):
		return
	rows = [get_ctl(comp, k) for k in range(n)]
	lost = lambda q, p: len(pack([(k, d['size'], d['widget'] == 'title') for k, d in enumerate(q) if d['page'] == p])[2])
	new = [dict(d) for d in rows]
	row = new.pop(i)
	old, row['page'] = row['page'], page
	new.insert(target if target >= 0 else len(new), row)
	if lost(new, page) > lost(rows, page) or (old != page and lost(new, old) > lost(rows, old)):
		status(comp, '%s: no room there' % row['label'])
		return
	for k, d in enumerate(new):
		if d != rows[k]:
			set_ctl(comp, k, d)
	status(comp, 'moved: %s' % row['label'])
	show_page(comp, page)
	schedule(comp)


def resize(comp, i, w, h):
	"""Tamaño nuevo desde la Tab5, en medias casillas. Si algo de la página deja de caber, se queda como estaba."""
	if not 0 <= i < nctl(comp):
		return
	d = get_ctl(comp, i)
	name = next(n for n, q in SPAN.items() if q == (max(1, min(COLS, w)), max(1, min(ROWS, h))))
	if name == d['size'] or d['widget'] == 'title':
		return
	items = page_items(comp, d['page'])
	if len(pack([(k, name if k == i else z, q) for k, z, q in items])[2]) > len(pack(items)[2]):
		status(comp, '%s: no room for that size' % d['label'])
		return
	set_ctl(comp, i, {'size': name})
	status(comp, 'resized: %s, %g x %g' % (d['label'], w / 2, h / 2))
	schedule(comp)


# ---- configuraciones (.json: lista, páginas, título y estilo; ni el puerto ni los valores de los módulos)
LOOK = [n + c for n in ('Box', 'Border', 'Inner', 'Lines', 'Value', 'Fam1col', 'Fam2col', 'Fam3col') for c in 'rgb'] + \
	['Groupframe', 'Boxfill', 'Borderwidth', 'Innerfill', 'Linewidth', 'Buttonline', 'Labelalign', 'Valuefont', 'Valueweight', 'Valuesize', 'Valuealign'] + \
	['Fam%d%s' % (i, x) for i in (1, 2, 3) for x in ('name', 'match')]
SETUP_PARS = ['Title', 'Pagenames'] + [n + c for n in ('Bg', 'Accent', 'Text') for c in 'rgb'] + \
	['Font', 'Bold', 'Textsize', 'Uppercase', 'Radius', 'Gap', 'Tiltrange', 'Fadermode'] + LOOK


def setup_dir(comp):
	return comp.par.Folder.eval() or os.path.join(os.path.expanduser('~'), 'Documents', 'l1vmet3s_av', 'tab5CTRL')


def info(comp, msg):
	comp.par.Setupinfo.val = msg


def table(d, rows):
	if [[c.val for c in d.row(i)] for i in range(d.numRows)] != rows:
		d.clear()
		for q in rows:
			d.appendRow(q)


def list_setups(comp):
	for tab, d in (('setups', setup_dir(comp)), ('looks', look_dir(comp))):
		names = sorted((os.path.basename(p)[:-5] for p in glob.glob(os.path.join(glob.escape(d), '*.json'))), key=str.lower)
		table(comp.op(tab), [[n, n] for n in names] or [['-', '(none saved yet)']])


def get_setup(comp):
	return {'module': 'tab5CTRL', 'format': 1, 'pars': {n: comp.par[n].eval() for n in SETUP_PARS},
			'controls': [get_ctl(comp, k) for k in range(nctl(comp))]}


def put_setup(comp, data):
	"""Pone una configuración entera. Se comprueba antes de tocar nada; devuelve los módulos que faltan."""
	if not isinstance(data, dict) or data.get('module') != 'tab5CTRL' or not isinstance(data.get('controls'), list):
		raise ValueError('not a tab5CTRL setup')
	rows = []
	for c in data['controls']:
		d = {k: type(v)(c.get(k, v)) for k, v in EMPTY.items()}
		for k in ('widget', 'size', 'color'):
			if d[k] not in comp.par['Ctl0' + k].menuNames:
				d[k] = EMPTY[k]
		d['page'] = max(1, min(MAXPAGE, d['page']))
		rows.append(d)
	pars = {n: type(comp.par[n].eval())(v) for n, v in data.get('pars', {}).items() if n in SETUP_PARS}
	if 'Bgr' in pars and 'Boxr' not in pars:         # guardada con la 1.2: mismo aspecto que tenía
		old = {n: comp.par[n].default for n in LOOK}
		for nm, k in (('Box', 0.115), ('Inner', 0.215), ('Lines', 0.6), ('Value', 1)):
			for c in 'rgb':
				old[nm + c] = pars['Bg' + c] + (pars['Text' + c] - pars['Bg' + c]) * k
		pars = {**old, **pars}
	release_all(comp)
	comp.seq.Ctl.numBlocks = 1
	set_ctl(comp, 0, EMPTY)
	for d in rows:
		new_block(comp, d)
	for n, v in pars.items():
		comp.par[n] = v
	comp.par.Screenpage = 1
	schedule(comp)
	there = {'title': lambda d: True, 'preview': lambda d: preview_top(comp, d['target']),
			 'meter': lambda d: meter_chop(comp, d) or resolve(comp, d)}
	return sorted({d['target'] for d in rows if there.get(d['widget'], lambda d: resolve(comp, d))(d) is None})


def chosen_setup(comp):
	n = comp.par.Setup.eval()
	return '' if n == '-' else n


def save_json(comp, folder, name, data, say):
	"""Guarda en folder; si ya existe, pide pulsar otra vez. Devuelve el nombre, o None si no se ha guardado."""
	name = re.sub(r'[<>:"/\\|?*\x00-\x1f]+', '_', name).strip(' .')
	if not name:
		say(comp, 'write a name in Save As')
		return None
	path = os.path.join(folder, name + '.json')
	s, t = state(comp), time.perf_counter()
	if os.path.exists(path) and not (s.get('over') == path and t - s.get('tover', 0) < 5):
		s.update(over=path, tover=t)
		say(comp, '"%s" already exists: press Save again to replace it' % name)
		return None
	s.pop('over', None)
	try:
		os.makedirs(folder, exist_ok=True)
		with open(path + '.tmp', 'w', encoding='utf-8') as fh:
			json.dump(data, fh, ensure_ascii=False, indent=1)
		os.replace(path + '.tmp', path)
	except OSError as e:
		say(comp, 'save error: %s' % e)
		return None
	list_setups(comp)
	return name


def save_setup(comp):
	name = save_json(comp, setup_dir(comp), comp.par.Setupname.eval() or chosen_setup(comp), get_setup(comp), info)
	if name:
		comp.par.Setup = name
		info(comp, 'saved: %s (%d controls)' % (name, nctl(comp)))


# ---- estéticas (.json en la carpeta looks): colores, letra y formas; ni controles, ni páginas, ni a qué familia va cada módulo
LOOK_PARS = [n for n in SETUP_PARS if n not in ('Title', 'Pagenames', 'Tiltrange', 'Fadermode') and not n.endswith(('name', 'match'))]


def look_dir(comp):
	return os.path.join(setup_dir(comp), 'looks')


def look_info(comp, msg):
	comp.par.Lookinfo.val = msg


def get_look(comp):
	return {'module': 'tab5CTRL', 'format': 1, 'look': {n: comp.par[n].eval() for n in LOOK_PARS}}


def put_look(comp, data):
	"""Pone una estética. Se comprueba entera antes de tocar nada; lo que no traiga se queda como está."""
	if not isinstance(data, dict) or data.get('module') != 'tab5CTRL' or not isinstance(data.get('look'), dict):
		raise ValueError('not a tab5CTRL look')
	new = {}
	for n, v in data['look'].items():
		if n in LOOK_PARS:
			p = comp.par[n]
			v = type(p.eval())(v)
			if p.style != 'Menu' or v in p.menuNames:
				new[n] = v
	for n, v in new.items():
		comp.par[n] = v
	schedule(comp)


def chosen_look(comp):
	n = comp.par.Look.eval()
	return '' if n == '-' else n


def save_look(comp):
	name = save_json(comp, look_dir(comp), comp.par.Lookname.eval() or chosen_look(comp), get_look(comp), look_info)
	if name:
		comp.par.Look = name
		look_info(comp, 'saved: %s' % name)


def load_look(comp):
	name = chosen_look(comp)
	if not name:
		look_info(comp, 'choose a Look')
		return
	before = get_look(comp)
	try:
		with open(os.path.join(look_dir(comp), name + '.json'), encoding='utf-8') as fh:
			put_look(comp, json.load(fh))
	except (OSError, ValueError, TypeError) as e:
		look_info(comp, 'load error: %s' % e)
		return
	state(comp)['undolook'] = before
	look_info(comp, 'loaded: %s' % name)


def undo_look(comp):
	s = state(comp)
	if s.get('undolook') is None:
		look_info(comp, 'nothing to undo')
		return
	before = get_look(comp)
	put_look(comp, s['undolook'])
	s['undolook'] = before                           # otra vez = rehacer
	look_info(comp, 'back to the look before Load')


def load_setup(comp, name=None):
	name = name or chosen_setup(comp)
	if not name:
		info(comp, 'choose a Setup')
		return
	before = get_setup(comp)
	try:
		with open(os.path.join(setup_dir(comp), name + '.json'), encoding='utf-8') as fh:
			missing = put_setup(comp, json.load(fh))
	except (OSError, ValueError, TypeError) as e:
		info(comp, 'load error: %s' % e)
		return
	state(comp)['undo'] = before
	info(comp, 'loaded: %s (%d controls)%s' % (name, nctl(comp), '; missing: ' + ', '.join(missing) if missing else ''))


def undo_load(comp):
	s = state(comp)
	if s.get('undo') is None:
		info(comp, 'nothing to undo')
		return
	before = get_setup(comp)
	put_setup(comp, s['undo'])
	s['undo'] = before                               # otra vez = rehacer
	info(comp, 'back to the list before Load')


# ---- puerto
def live_ports():
	"""Puertos serie que hay ahora mismo."""
	if winreg is None:
		return sorted(glob.glob('/dev/cu.usbmodem*'))
	try:
		with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r'HARDWARE\DEVICEMAP\SERIALCOMM') as k:
			found = [winreg.EnumValue(k, i)[:2] for i in range(winreg.QueryInfoKey(k)[1])]
	except OSError:
		return []                                    # sin ningún puerto, la clave no existe
	# fuera los de Bluetooth (escribir en uno sin nadie al otro lado congela TouchDesigner) y los que comparten
	# nombre COM con otro aparato y no son los que Windows abre al pedir ese nombre
	return sorted({p for dev, p in found if 'bth' not in dev.lower() and dos_device(p).lower() == dev.lower()})


def dos_device(port):
	b = ctypes.create_unicode_buffer(1024)
	return b.value if ctypes.windll.kernel32.QueryDosDeviceW(port, b, 1024) else ''


def tab5_ports():
	"""[(COM, ruta USB)] de los ESP32 enchufados ahora mismo por su USB nativo (el de la Tab5)."""
	if winreg is None:
		return [(p, p) for p in live_ports()]
	out = []
	try:
		with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r'SYSTEM\CurrentControlSet\Services\usbser\Enum') as k:
			ids = [str(winreg.EnumValue(k, i)[1]) for i in range(winreg.QueryInfoKey(k)[1])]
	except OSError:
		return out
	for i in ids:
		if 'VID_303A&PID_1001' in i.upper():
			try:
				with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r'SYSTEM\CurrentControlSet\Enum' + '\\' + i + r'\Device Parameters') as d:
					com = str(winreg.QueryValueEx(d, 'PortName')[0])
			except OSError:
				com = 'USB'
			out.append((com, '\\\\?\\' + i.replace('\\', '#') + '#{86e0d1e0-8089-11d0-9ce4-08003e301f73}'))
	return out


def find_port(comp):
	"""(nombre, lo que hay que abrir) o None."""
	want, mine = comp.par.Port.eval().lower(), tab5_ports()
	if want in ('', 'auto'):
		return mine[0] if mine else None
	other = [(p, p if winreg is None else '\\\\.\\' + p) for p in live_ports()]
	return next((x for x in mine + other if x[0].lower() == want), None)


def release_all(comp):
	"""Suelta lo que se estuviera tocando: un botón Momentary no puede quedarse pulsado."""
	for c in state(comp).get('cs', []):
		if c['down']:
			c['down'] = 0
			q = c['downpar'] if c['pads'] else c['par']
			if q is not None and q.valid and q.isMomentary:
				write(comp, q, 0)


def unlink(comp, s):
	s.update(linked=False, screenseq=None, shown=None, sent={}, slots={}, fontscr=None, fontpos=None, fonttry=0, pvfly=[], pvlast=None)
	release_all(comp)
	set_state(comp, 'connected', 0)
	for i in range(1, 6):
		set_state(comp, 't%d_on' % i, 0)


# ---- enlace
def send(comp, text):
	if comp.par.Connect.eval() and text:
		b = text if isinstance(text, bytes) else text.encode('utf-8')
		if winreg is not None:
			k = state(comp).get('link')
			if k is not None:
				k.write(b)
			return
		try:
			comp.op('serial_tab5').sendBytes(b)
		except Exception as e:
			link_status(comp, 'cannot send: %s' % e)


def port_open(comp, s):
	"""En Windows abre el hilo de link; en Mac, el Serial DAT."""
	port_close(comp, s)
	if winreg is not None:
		s['link'] = comp.op('link').module.Link(s['port'][1])
	else:
		d = comp.op('serial_tab5')
		d.par.port, d.par.rts = s['port'][1], 'disable'
		d.par.active = True


def port_close(comp, s):
	k = s.pop('link', None)
	if k is not None:
		k.close()
	comp.op('serial_tab5').par.active = False


def port_rts(comp, s, on):
	if s.get('link') is not None:
		s['link'].rts(on)
	elif winreg is None:
		comp.op('serial_tab5').par.rts = 'enable' if on else 'disable'


def set_connect(comp):
	fonts = [['builtin', 'Built-in']] + [[n, n] for n in font_names()]
	table(comp.op('fonts'), fonts)
	table(comp.op('valuefonts'), [['same', 'Same as Label Font']] + fonts)
	family_names(comp)
	s = state(comp)
	on = comp.par.Connect.eval()
	port_close(comp, s)
	unlink(comp, s)
	s.update(topen=time.perf_counter(), step='noport', tport=0, tany=0, tping=0, trx=0)
	link_status(comp, 'connecting...' if on else 'off')


def set_state(comp, name, v):
	k = comp.op('state')
	i = state(comp).setdefault('chans', {}).get(name)
	if i is None:
		for j in range(k.seq.const.numBlocks):
			state(comp)['chans'][k.par['const%dname' % j].eval()] = j
		i = state(comp)['chans'][name]
	k.par['const%dvalue' % i] = v


def check(comp, s, t):
	"""Una vez por segundo, o en cuanto cambia la lista: maqueta nueva, Learn, ping."""
	cs, txt = layout(comp)
	old = {c['id']: c for c in s.get('cs', [])}
	for c in cs:
		o = old.get(c['id'])
		if o and o['par'] is c['par']:
			c['down'], c['downpar'], c['hs'] = o['down'], o.get('downpar'), o.get('hs')
	s['cs'] = cs
	if txt != s.get('layout'):
		s['layout'] = txt
		s['seq'] = random.randint(1, 999999)
	update_font(comp, s)
	table(comp.op('ports'), [['auto', 'Auto (find the Tab5)']] + [[p, p] for p in sorted({x[0] for x in tab5_ports()} | set(live_ports()))])
	list_setups(comp)
	k = comp.op('values')
	names = [n for c in cs for n in c['chans']] or ['none']
	if s.get('names') != names:
		s['names'] = names
		k.seq.const.numBlocks = len(names)
		for i, n in enumerate(names):
			k.par['const%dname' % i] = n
			k.par['const%dvalue' % i] = 0
		s['outv'] = {}
	if comp.par.Learn.eval():
		w = comp.op('learn_watch')
		scope = ' '.join(learn_scope(comp))
		if w.par.op.val != scope:
			w.par.op = scope
			w.cook(force=True)
		if not comp.par.Learnstatus.eval():
			status(comp, 'Learn: move a parameter of any module')


def keep_open(comp, s, t):
	"""Sin respuesta en 4 s: cerrar, reabrir y reiniciar la placa con un pulso de RTS con DTR apagado. Es lo único que la
	saca del modo descarga (muda), donde puede quedar según cómo dejara el puerto otro programa."""
	step, dt = s.get('step', 'noport'), t - s.get('topen', 0)
	if t - s.get('tport', 0) > 1:                    # cable quitado o puesto (quizá en otro USB, con otro COM)
		s['tport'] = t
		port = find_port(comp)
		if port is None or (step != 'noport' and port != s.get('port')):
			if step != 'noport':
				port_close(comp, s)
				unlink(comp, s)
				s['step'] = 'noport'
			link_status(comp, 'Tab5 not found: plug in its USB cable')
			return
		if step == 'noport':
			s['port'] = port
			port_open(comp, s)
			s.update(step='wait', topen=t, tping=0)
			link_status(comp, 'connecting to %s...' % port[0])
			return
	if step == 'noport':
		return
	k = s.get('link')
	if k is not None and k.state == 'closed' and step != 'closed':     # desenchufada, ocupada o sin escuchar
		link_status(comp, '%s: %s, trying again...' % (s['port'][0], k.error or 'closed'))
		port_close(comp, s)
		unlink(comp, s)
		s.update(step='closed', topen=t + 0.6)
		return
	if step == 'wait':
		if s.get('linked') or min(dt, t - s.get('tany', 0)) < 4:
			return
		port_close(comp, s)
		step = 'closed'
		link_status(comp, 'no answer on %s, trying again...' % s['port'][0])
	elif step == 'closed' and dt > 0.4:
		port_open(comp, s)
		step = 'open'
	elif step == 'open' and dt > 0.3:
		port_rts(comp, s, True)
		step = 'pulse'
	elif step == 'pulse' and dt > 0.25:
		port_rts(comp, s, False)
		step = 'wait'
		s.update(screenseq=None, shown=None)
	else:
		return
	s.update(step=step, topen=t)


def tick(comp):
	s = state(comp)
	t = time.perf_counter()
	k = s.get('link')
	if k is not None:
		for x in k.lines():
			on_line(comp, x)
	send_preview(comp, s, t)
	if t - s.get('t', 0) < 0.03:
		return
	s['t'] = t
	if t - s.get('tcheck', 0) > 1:
		s['tcheck'] = t
		check(comp, s, t)
	on = comp.par.Connect.eval()
	out = []
	if on:
		keep_open(comp, s, t)
	if on and s.get('step') == 'wait' and t - s.get('tping', 0) > 1:
		s['tping'] = t
		out.append('PING')
		if s.get('linked') and t - s.get('trx', 0) > 3.5:
			unlink(comp, s)
			s['topen'] = t - 4
	ready = on and s.get('linked')
	if ready and s.get('screenseq') != s['seq'] and (s.get('screenseq') == s.get('sentseq') or t - s.get('tlayout', 0) > 1):
		s['sentseq'] = s['seq']
		s['shown'] = None
		s['tlayout'] = t
		s['sent'] = {}
		title, _, rows = s['layout'].partition('\n')
		out.append('BEGIN\t%d\t%s' % (s['seq'], title))
		if rows:
			out.append(rows)
		out.append('END\t%d' % zlib.crc32((rows + '\n').encode() if rows else b''))
	if ready:
		show = 'BRI\t%d\nROT\t%d\nPAGE\t%d\nEDIT\t%d' % (round(comp.par.Brightness.eval() * 255),
												3 if comp.par.Flip.eval() else 1, comp.par.Screenpage.eval(), comp.par.Editlayout.eval())
		if s.get('shown') != show:
			s['shown'] = show
			out.append(show)
	sent, outv, vals = s.setdefault('sent', {}), s.setdefault('outv', {}), comp.op('values')
	j = 0
	for c in s['cs']:
		i = c['id']
		v, txt, os_, v2 = reading(c)
		for o in os_:
			if outv.get(j) != o:
				outv[j] = o
				vals.par['const%dvalue' % j] = o
			j += 1
		if ready and c['on'] and (c['w'] != 'preview' or c['touch']):
			if c['w'] == 'meter':
				if t - c.get('tm', 0) < 0.045:       # unas 20 veces por segundo
					continue
				c['tm'] = t
			m = '%.4f\t%s\t%.4f' % (v, txt, v2) + ('\t%.4f' % c['v3'] if c['w'] == 'color' else '')
			if sent.get(i) != m:
				sent[i] = m
				out.append('V\t%d\t%s' % (i, m))
	if ready and s.get('screenseq') == s['seq']:
		out += send_font(comp, s, t)
	if out:
		send(comp, '\n'.join(out) + '\n')


def write(comp, par, v):
	"""Escribe sin romper nada: un parámetro con expresión o export no se toca."""
	if par.readOnly or par.mode not in (ParMode.CONSTANT, ParMode.BIND):
		link_status(comp, '%s.%s is driven by an expression' % (par.owner.name, par.name))
		return
	state(comp)['twrite'] = time.perf_counter()
	if par.eval() != v:
		par.val = v


def on_touch(comp, s, i, v, phase, v2=0.0):
	c = next((c for c in s.get('cs', []) if c['id'] == i), None)
	if c is None or c['w'] in (None, 'title', 'meter', 'text') or c['w'] == 'preview' and not c['touch'] or not c['par'].valid:
		return
	par, w = c['par'], c['w']
	if w in SLIDES:
		x = c['lo'] + v * (c['hi'] - c['lo'])
		if c['step'] > 0:
			x = c['lo'] + round((x - c['lo']) / c['step']) * c['step']
			x = max(min(c['lo'], c['hi']), min(max(c['lo'], c['hi']), x))
		write(comp, par, int(round(x)) if par.style == 'Int' else x)
	elif w in ('xy', 'tilt', 'preview'):
		if w == 'tilt' and phase == 0:
			return                                   # apoyar el dedo no mueve nada: manda la inclinación
		for q, x, lo, hi in ((par, v, c['lo'], c['hi']), (c['pary'], v2, c['loy'], c['hiy'])):
			if q is not None and q.valid:
				x = lo + x * (hi - lo)
				write(comp, q, int(round(x)) if q.style == 'Int' else x)
	elif w == 'button':
		c['down'] = 0 if phase == 2 else 1
		if par.isMomentary:
			write(comp, par, c['down'])
		elif phase == 0:
			state(comp)['twrite'] = time.perf_counter()
			par.pulse()
	elif c['pads']:
		j = max(0, min(len(c['pads']) - 1, int(round(v))))
		q = c['pads'][j]
		c['down'], c['downpar'] = (0 if phase == 2 else j + 1), q
		if not q.valid:
			return
		if q.isMomentary:
			write(comp, q, 0 if phase == 2 else 1)
		elif phase == 0 and q.isToggle:
			write(comp, q, not q.eval())
		elif phase == 0:
			state(comp)['twrite'] = time.perf_counter()
			q.pulse()
	elif phase == 0:
		if w == 'toggle':
			write(comp, par, v > 0.5)
		elif c['names']:
			n = len(c['names'])
			if w == 'stepper':
				cur = par.eval()
				i0 = c['names'].index(cur) if cur in c['names'] else (-1 if v > 0 else 0)
				j = (i0 + (1 if v > 0 else -1)) % n
			else:
				j = max(0, min(n - 1, int(round(v))))
			write(comp, par, c['names'][j])
	if phase == 2:
		s.setdefault('sent', {}).pop(i, None)        # al soltar, la Tab5 recibe el valor real


def on_color(comp, s, i, h, sat, v, phase):
	c = next((c for c in s.get('cs', []) if c['id'] == i), None)
	if c is None or c['w'] != 'color' or not c['par'].valid:
		return
	c['hs'] = (h, sat)
	for q, x in zip(c['rgb'], colorsys.hsv_to_rgb(h, sat, v)):
		write(comp, q, x)
	if phase == 2:
		s.setdefault('sent', {}).pop(i, None)


def on_text(comp, s, i, x):
	c = next((c for c in s.get('cs', []) if c['id'] == i), None)
	if c is not None and c['w'] == 'text' and c['par'].valid:
		write(comp, c['par'], base64.b64decode(x).decode('utf-8', 'ignore') if x != '-' else '')
	s.setdefault('sent', {}).pop(i, None)


def on_default(comp, s, i):
	"""Doble toque: el valor por defecto del parámetro, sin salirse del Min y Max del control."""
	c = next((c for c in s.get('cs', []) if c['id'] == i), None)
	if c is None or c['w'] not in SLIDES + ('xy', 'tilt', 'color') and not c.get('touch') or not c['par'].valid:
		return
	for q, lo, hi in [(q, 0, 1) for q in c['rgb']] if c['w'] == 'color' else ((c['par'], c['lo'], c['hi']), (c['pary'], c['loy'], c['hiy'])):
		if q is not None and q.valid:
			v = max(min(lo, hi), min(max(lo, hi), q.default))
			write(comp, q, int(round(v)) if q.style == 'Int' else v)
	s.setdefault('sent', {}).pop(i, None)


def on_line(comp, line):
	s = state(comp)
	a = line.split()                                 # el Serial DAT cambia los tabuladores por espacios
	try:
		if a[0] == 'S':
			on_touch(comp, s, int(a[1]), float(a[2]), int(a[3]), float(a[4]) if len(a) > 4 else 0.0)
		elif a[0] == 'C':
			on_color(comp, s, int(a[1]), float(a[2]), float(a[3]), float(a[4]), int(a[5]))
		elif a[0] == 'TXT':
			on_text(comp, s, int(a[1]), a[2])
		elif a[0] == 'D':
			on_default(comp, s, int(a[1]))
		elif a[0] == 'JA':
			fly = s.get('pvfly') or []
			s['pvstat'] = (int(a[2]), int(a[3]))
			if fly:
				fly.pop(0)
			if a[2] != '1':
				s['pvlast'] = None
		elif a[0] == 'FONT':
			s.update(fontscr=int(a[1]), fontpos=None)
			if s['fontscr'] == s['font'][0]:
				s['fonttry'] = 0
		elif a[0] == 'FA':
			if int(a[2]) == s.get('fq'):                 # solo la última pregunta: nunca dos tandas a la vez
				s['fontack'] = int(a[1])
		elif a[0] == 'MOVE':
			if comp.par.Editlayout.eval() and s.get('screenseq') == s.get('seq'):
				move_to(comp, int(a[1]), int(a[2]), int(a[3]))
		elif a[0] == 'SIZE':
			if comp.par.Editlayout.eval() and s.get('screenseq') == s.get('seq'):
				resize(comp, int(a[1]), int(a[2]), int(a[3]))
		elif a[0] == 'PAGE':
			comp.par.Screenpage = int(a[1])
		elif a[0] == 'TOUCH':
			slots = s.setdefault('slots', {})
			f, on = int(a[1]), int(a[4])
			if f not in slots:
				free = [n for n in range(1, 6) if n not in slots.values()]
				if not on or not free:
					return
				slots[f] = free[0]
			n = slots[f]
			for ch, v in (('x', float(a[2])), ('y', float(a[3])), ('on', on)):
				set_state(comp, 't%d_%s' % (n, ch), v)
			if not on:
				del slots[f]
		elif a[0] in ('PONG', 'LAYOUT'):
			s['screenseq'] = int(a[1])
			s['trx'] = time.perf_counter()
			s['tany'] = time.perf_counter()
			if a[0] == 'PONG':
				s['fw'] = a[2]
				s['fontscr'] = int(a[4]) if len(a) > 4 else None
				if len(a) > 5 and a[5] == '0' and any(c['w'] == 'tilt' for c in s.get('cs', [])):
					status(comp, 'Tilt: the motion sensor does not answer; unplug the Tab5 for 5 s')
				if a[2] != FW:
					link_status(comp, 'the Tab5 has firmware %s, this module needs %s' % (a[2], FW))
					return
			if not s.get('linked'):
				s.update(linked=True, sent={}, shown=None)
				set_state(comp, 'connected', 1)
				link_status(comp, 'connected (firmware %s)' % s.get('fw', '?'))
	except (IndexError, ValueError):
		pass                                         # línea cortada o mensaje de arranque del ESP32
'''
d = make(textDAT, 'util', -600, 300)
d.text = UTIL
setpar(d, 'language', 'python')

# ---------------------------------------------------------------------------
# 3. Red
# ---------------------------------------------------------------------------
d = make(textDAT, 'link', -425, -300)
d.text = LINK
setpar(d, 'language', 'python')
cb = make(textDAT, 'serial_callbacks', -425, -150)
setpar(cb, 'language', 'python')
cb.text = '''def onReceive(dat, rowIndex, message, byteData):
	op('util').module.on_line(parent(), message)
	return
'''
s = comp.op('serial_tab5')
if s is not None:
	s.destroy()
s = make(serialDAT, 'serial_tab5', -600, -150)
for name, val in (('active', False), ('format', 'perline'), ('baudrate', '115200'), ('databits', '8'),
				  ('parity', 'none'), ('stopbits', '1'), ('clamp', True), ('maxlines', 10),
				  ('dtr', 'disable'), ('rts', 'disable')):  # DTR sin RTS (default) deja la Tab5 en modo descarga
	setpar(s, name, val)
for o in list(s.docked):
	if o.name != 'serial_callbacks':
		o.destroy()
setpar(s, 'callbacks', 'serial_callbacks')
# port y active los lleva util (set_connect / keep_open): reabrir y reiniciar desbloquea la Tab5
for nm, y in (('ports', -300), ('setups', -425), ('fonts', -550), ('valuefonts', -675), ('looks', -800)):
	d = make(tableDAT, nm, -600, y)
	d.clear()
	d.appendRow(['auto', 'Auto (find the Tab5)'] if nm == 'ports' else ['same', 'Same as Label Font'] if nm == 'valuefonts' else ['-', '(none saved yet)'] if nm in ('setups', 'looks') else ['builtin', 'Built-in'])
comp.par.Port.menuSource = "tdu.TableMenu(op('./ports'), nameCol=0, labelCol=1, includeFirstRow=True)"
comp.par.Font.menuSource = "tdu.TableMenu(op('./fonts'), nameCol=0, labelCol=1, includeFirstRow=True)"
comp.par.Valuefont.menuSource = "tdu.TableMenu(op('./valuefonts'), nameCol=0, labelCol=1, includeFirstRow=True)"
comp.par.Setup.menuSource = "tdu.TableMenu(op('./setups'), nameCol=0, labelCol=1, includeFirstRow=True)"
comp.par.Look.menuSource = "tdu.TableMenu(op('./looks'), nameCol=0, labelCol=1, includeFirstRow=True)"

le = make(parameterexecuteDAT, 'list_exec', -600, 150)
le.text = '''def u():
	return op('util').module

def onValueChange(par, prev):
	comp = me.parent()
	if par.name == 'Learn':
		u().set_learn(comp, par.eval())
	elif par.name in ('Connect', 'Port'):
		u().set_connect(comp)
	elif par.name.startswith('Fam') and par.name.endswith('name'):
		u().family_names(comp)
	elif par.name.endswith('widget') and par.eval() in ('xy', 'tilt') and par.sequenceBlock is not None:
		u().fill_y(comp, par.sequenceBlock.index)
		u().schedule(comp)
	elif par.name not in ('Status', 'Learnstatus', 'Fitinfo', 'Screenpage', 'Brightness', 'Flip', 'Setup', 'Setupname', 'Look', 'Lookname', 'Lookinfo', 'Editlayout',
							  'Setupinfo'):
		u().schedule(comp)
	return

def onPulse(par):
	if par.name == 'Clearall':
		u().clear_all(me.parent())
	elif par.name == 'Savesetup':
		u().save_setup(me.parent())
	elif par.name == 'Loadsetup':
		u().load_setup(me.parent())
	elif par.name == 'Savelook':
		u().save_look(me.parent())
	elif par.name == 'Loadlook':
		u().load_look(me.parent())
	elif par.name == 'Undolook':
		u().undo_look(me.parent())
	elif par.name == 'Undoload':
		u().undo_load(me.parent())
	elif par.name == 'Addpreview':
		u().add_preview(me.parent())
	elif par.name == 'Addmeter':
		u().add_meters(me.parent())
	elif par.name == 'Allauto':
		u().all_auto(me.parent())
	elif par.name == 'Addtitle':
		u().add_title(me.parent())
	elif par.sequenceBlock is not None:
		u().on_block(me.parent(), par)
	return
'''
for name, val in (('op', '..'), ('pars', '*'), ('custom', True), ('builtin', False), ('valuechange', True),
				  ('onpulse', True), ('active', True)):
	setpar(le, name, val)

lw = make(parameterexecuteDAT, 'learn_watch', -600, 0)
lw.text = '''def onValueChange(par, prev):
	op('util').module.on_par(me.parent(), par)
	return

def onPulse(par):
	op('util').module.on_par(me.parent(), par)
	return
'''
for name, val in (('op', ''), ('pars', '*'), ('custom', True), ('builtin', False), ('valuechange', True),
				  ('onpulse', True)):
	setpar(lw, name, val)
expr(lw, 'active', 'parent().par.Learn')

ex = make(executeDAT, 'tick', -425, 300)
ex.text = '''GO = None                                            # en memoria, no en storage: al abrir el proyecto empieza de cero


def onFrameStart(frame):
	"""TouchDesigner ya llama aquí mientras carga (absTime.frame = 0). Tocar nodos entonces lo deja colgado: se espera."""
	global GO
	if GO is None:
		GO = absTime.frame + 60
	if absTime.frame < GO:
		return
	u = op('util').module
	if GO:
		GO = 0
		u.set_connect(me.parent())
	u.tick(me.parent())
	return
'''
for name, val in (('start', False), ('create', False), ('framestart', True), ('active', True)):
	setpar(ex, name, val)

vals = make(constantCHOP, 'values', -200, 150)
st = make(constantCHOP, 'state', -200, 0)
names = ['connected', 'page'] + ['t%d_%s' % (i, c) for i in range(1, 6) for c in ('x', 'y', 'on')]
st.seq.const.numBlocks = len(names)
for i, n in enumerate(names):
	st.par['const%dname' % i] = n
	st.par['const%dvalue' % i] = 0
for src, null, out, y in ((vals, 'null_values', 'out1', 150), (st, 'null_state', 'out2', 0)):
	nu = make(nullCHOP, null, -25, y)
	nu.inputConnectors[0].connect(src)
	ou = make(outCHOP, out, 150, y)
	ou.inputConnectors[0].connect(nu)

for nm, x, kind_ in (('pv_select', -200, selectTOP), ('pv_size', -25, resolutionTOP)):
	d = make(kind_, nm, x, -300)
d.inputConnectors[0].connect(comp.op('pv_select'))
for name, val in (('outputresolution', 'custom'), ('resolutionw', 616), ('resolutionh', 346), ('format', 'rgba8fixed')):
	setpar(d, name, val)
setpar(comp.op('pv_select'), 'top', '')
tile = make(textTOP, 'tile', -200, -150)
for name, val in (('resolutionw', 480), ('resolutionh', 270), ('outputresolution', 'custom'), ('fontsizex', 26),
				  ('wordwrap', True), ('bgalpha', 1), ('bgcolorr', 0), ('bgcolorg', 0), ('bgcolorb', 0),
				  ('fontcolorr', 0.863), ('fontcolorg', 1), ('fontcolorb', 0.18)):
	setpar(tile, name, val)
expr(st, 'const1value', 'parent().par.Screenpage')
expr(tile, 'text', "'tab5CTRL\\n' + (parent().par.Status.eval() or 'off')")
comp.par.opviewer = './tile'
comp.viewer = True

comp.tags.add('tab5CTRL')
b = comp.op('build1')
if b is not None:
	b.nodeX, b.nodeY = -900, 300
comp.op('util').module.set_connect(comp)
comp.op('util').module.schedule(comp)
print('build1: OK, %d controles' % comp.op('util').module.nctl(comp))
