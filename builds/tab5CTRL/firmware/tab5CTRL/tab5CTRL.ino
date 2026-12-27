// tab5CTRL: superficie de control para TouchDesigner en la M5Stack Tab5.
// Protocolo en builds/tab5CTRL/diseno.md
#include <M5Unified.h>
#include <vector>
#include <mbedtls/base64.h>
#include <esp_rom_crc.h>
#include <driver/jpeg_decode.h>
#include <driver/ppa.h>
#include <lgfx/v1/platforms/esp32p4/Panel_DSI.hpp>
#include "usb_link.h"

#define FW_VERSION "0.12"
static const int W = 1280, H = 720, HEAD = 72, TABX = 320, MAXFINGER = 10;
static const uint32_t PIC_MAX = 98304;             // JPEG más grande que se acepta
static const uint32_t TAP_MS = 250, TAPS_MS = 300; // toque corto; hueco máximo entre los dos toques
static const int SLIDE = 8;                        // px antes de contar como arrastre
static const uint32_t HOLD_MS = 150, LINK_MS = 3500, SEND_MS = 12;
static const uint32_t LOCK_MS = 1000;              // candado: cuánto hay que mantenerlo
static const int LOCKX = W - 76, SWIPE = 120;       // centro del candado; recorrido para cambiar de página
#define FONT &fonts::efontJA_24_b

// Colores: los manda TD con STYLE
static uint32_t C_BG = 0x000000, C_CELL = 0x1B1B1B, C_TRACK = 0x333333, C_TXT = 0xEBEBEB, C_DIM = 0x8C8C8C, C_ACC = 0xDCFF2E;
static uint32_t C_LINE = 0x8C8C8C, C_VAL = 0xEBEBEB, C_EDGE = 0x555555;       // líneas, valores y borde
static int edgeW = 0, lineW = 3, alignL = 1, alignV = 1;                        // alineación: 0 izquierda, 1 centro, 2 derecha
static bool btnLine = false, hollow = false;       // contorno del botón con C_LINE; zona interior sin relleno, solo contorno
static float scale0 = 1, scale1 = 1.5;             // tamaño de la letra de serie (pequeña, grande)
static const uint32_t C_ERR = 0xFF6655;

struct Widget {
  int id; char type; int page, x, y, w, h; uint32_t col;
  String label; std::vector<String> opt;
  float val = 0, target = 0, val2 = 0, target2 = 0;   // val2: la Y del pad
  float val3 = 0, target3 = 0;                    // Color: val tono, val2 saturación, val3 brillo
  bool shown = false;                             // control pequeño: se ve el número en vez del nombre
  String txt, drawnTxt;
  uint8_t mark = 0;                               // al editar: 1 = el que se arrastra, 2 = donde caería
  bool cell = false;                              // repintar el control entero
  bool held = false, down = false, dirty = true;   // dirty: hay que repintar el valor
  uint32_t holdUntil = 0;
  int drawnH = -1, drawnX = 0, drawnY = 0, side = 0;
  float a0 = 0, b0 = 0, v0 = 0, w0 = 0;            // Tilt: ángulos y valores al empezar a pulsar
  bool rel = false, fine = false;                  // rel: avanza desde donde estaba; fine: segundo dedo encima, 10 veces más lento
  int ix = 0, iy = 0, iw = 0, ih = 0;              // Preview: dónde está la imagen
  float ang = 135;                                 // Knob: ángulo dibujado
  uint32_t tapAt = 0; int tapX = 0, tapY = 0;      // último toque corto, para el doble toque
};
struct R { int x, y, w, h; };
struct Dial { int x, y, r, t; };                   // Knob: centro, radio y grosor del arco
struct Finger { bool on = false, seen = false, sim = false; int x = 0, y = 0, w = -1; uint32_t sent = 0; bool pend = false;
  int px = 0, py = 0, x0 = 0, y0 = 0, help = -1;   // posición anterior y de inicio; help: control que afina
  uint32_t t0 = 0; bool slid = false;
  bool head = false, lock = false, swiped = false, mute = false; };   // en la barra de arriba, en el candado; mute: pantalla bloqueada

std::vector<Widget> ws, incoming;
Finger fingers[MAXFINGER];
String title, inTitle;
std::vector<String> tabs, inTabs;
int page = 1;
int radius = 0;                                   // esquinas (STYLE)
bool relFader = false;                            // STYLE: los faders avanzan en vez de saltar al dedo
bool editing = false;
int grab = -1, over = -1, overTab = 0;            // control que se arrastra, destino, pestaña de destino
int grabFinger = -1;
int sizing = -1, sizeW = 0, sizeH = 0;            // control que cambia de tamaño, en medias casillas
struct Grid { int cw = 142, ch = 146, gap = 16; };
Grid grid[10], inGrid[10];                        // medias casillas de cada página
bool locked = false;
uint32_t lockFlash = 0;

// Teclado en pantalla
enum { K_CHAR, K_SHIFT, K_BACK, K_SYM, K_ACC, K_ENTER, K_CANCEL, K_CLEAR, K_OK, K_LEFT, K_RIGHT };
struct Line { size_t a, b; };                       // línea de un texto: de a hasta b, sin el salto
struct Key { R r; String s; int code; bool dirty; };
struct Keyboard { bool on = false, all = false, text = false; int id = 0, set = 0, shift = 0; size_t cur = 0;   // set: 0 letras, 1 signos, 2 acentos; shift: 2 = fijo
  uint32_t shiftAt = 0; String label, s; std::vector<Key> keys; int hot[MAXFINGER]; uint32_t next[MAXFINGER]; };
Keyboard kb;
static const size_t TEXT_MAX = 600;                // bytes

// Tipografía que manda TD (VLW): [0] pequeña, [1] grande. Sin ella, la de serie.
struct Face { lgfx::VLWfont *font = nullptr; lgfx::PointerWrapper data; uint8_t *buf = nullptr; int px = 24; };
Face faces[2];
uint8_t *rxBuf = nullptr;
uint32_t rxLen[2] = {0, 0}, rxPos = 0, fontId = 0;
long seq = 0, inSeq = 0;
bool full = true, headDirty = true, linked = false;
uint32_t lastRx = 0;
char line[2400]; size_t len = 0; bool overflow = false;

uint32_t c888(uint32_t c) { return M5.Display.color888(c >> 16, (c >> 8) & 255, c & 255); }

uint32_t inkOn(uint32_t c) {                         // texto legible encima de un color
  return (c >> 16) * 299 + ((c >> 8) & 255) * 587 + (c & 255) * 114 > 110000 ? 0x0A0A0A : 0xFFFFFF;
}
bool wide(const Widget &k) { return k.w > k.h * 1.4f || (k.type == 'F' && k.opt.size() && k.opt[0] == "h") ||
  (k.type == 'S' && k.opt.size() && (k.h - 68) / (int)k.opt.size() < 34); }
bool small(const Widget &k) { return k.h < 220; }   // media altura: el número va en la línea del nombre
bool touchPic(const Widget &k) { return k.type == 'P' && k.opt.size(); }        // imagen que mueve dos parámetros
bool drags(const Widget &k) { return k.type == 'F' || k.type == 'X' || k.type == 'K' || k.type == 'C' || touchPic(k); }
bool numbered(const Widget &k) { return k.type == 'F' || k.type == 'X' || k.type == 'K' || k.type == 'M' || k.type == 'G'; }

// ---------------------------------------------------------------- dibujo
void useFont(bool big) {
  auto &d = M5.Display;
  Face &f = faces[big];
  if (f.font) { d.setFont(f.font); d.setTextSize(1); }
  else { d.setFont(FONT); d.setTextSize(big ? scale1 : scale0); }
}

int fontPx(bool big) { return faces[big].font ? faces[big].px : (int)(24 * (big ? scale1 : scale0)); }

// Texto en una franja de ancho w centrada en cx. Si no cabe, encoge hasta la mitad; más, se corta.
void label(const String &s, int cx, int cy, int w, uint32_t fg, uint32_t bg, bool big = false, int align = 1) {
  auto &d = M5.Display;
  useFont(big);
  int hh = max(fontPx(big), 24) / 2 + 2, tw = d.textWidth(s);
  if (tw > w && tw > 0) { d.setTextSize((faces[big].font ? 1.0f : big ? scale1 : scale0) * max(0.5f, (w - 1) / (float)tw)); tw = d.textWidth(s); }
  if (tw > w) align = 0;
  d.setClipRect(cx - w / 2, cy - hh, w, 2 * hh);
  d.fillRect(cx - w / 2, cy - hh, w, 2 * hh, c888(bg));
  d.setTextDatum(align == 0 ? middle_left : align == 2 ? middle_right : middle_center);
  d.setTextColor(c888(fg), c888(bg));
  d.drawString(s, align == 0 ? cx - w / 2 : align == 2 ? cx - w / 2 + w - 1 : cx, cy);
  d.clearClipRect();
}

void box(int x, int y, int w, int h, uint32_t c) { M5.Display.fillRect(x, y, w, h, c888(c)); }

int inR(int w, int h) { return min(radius * 6 / 10, min(w, h) / 2); }

void rbox(int x, int y, int w, int h, uint32_t c, int rad = -1) {
  if (rad < 0) rad = inR(w, h);
  if (rad > 0) M5.Display.fillSmoothRoundRect(x, y, w, h, rad, c888(c));
  else box(x, y, w, h, c);
}

// Trozo (x, y, w, h) de una pieza redondeada (px, py, pw, ph): así las barras respetan las esquinas
void part(int x, int y, int w, int h, int px, int py, int pw, int ph, uint32_t c) {
  if (w <= 0 || h <= 0) return;
  M5.Display.setClipRect(x, y, w, h);
  rbox(px, py, pw, ph, c);
  M5.Display.clearClipRect();
}

// Zona interior: rellena, o solo su contorno
void ibox(int x, int y, int w, int h) {
  if (!hollow) { rbox(x, y, w, h, C_TRACK); return; }
  int rad = inR(w, h);
  rbox(x, y, w, h, C_LINE, rad);
  rbox(x + 2, y + 2, w - 4, h - 4, C_TRACK, max(0, rad - 2));
}

void ipart(int x, int y, int w, int h, const int *p) {
  if (w <= 0 || h <= 0) return;
  M5.Display.setClipRect(x, y, w, h);
  ibox(p[0], p[1], p[2], p[3]);
  M5.Display.clearClipRect();
}

int footH(const Widget &k) { return min(max(60, fontPx(true) + 20), k.h * 2 / 5); }

// R: zona interior de un control (debajo de la etiqueta)
R inner(const Widget &k) {
  if (k.type == 'P') return {k.ix, k.iy, k.iw, k.ih};
  if (small(k)) return {k.x + 12, k.y + 42, k.w - 24, k.h - 54};
  int foot = drags(k) || k.type == 'M' || k.type == 'G' ? footH(k) : 16;
  return {k.x + 16, k.y + 52, k.w - 32, k.h - 52 - foot};
}

// Ancho libre para el número de abajo: con esquinas grandes, la curva se come los lados
int valueW(const Widget &k, int w) {
  int gap = max(0, footH(k) / 2 - max(fontPx(true), 24) / 2 - 2);
  if (gap >= radius) return w;
  float d = radius - gap;
  return min(w, k.w - 2 * (int)ceilf(radius - sqrtf((float)radius * radius - d * d)) - 4);
}

void num(Widget &k, const R &r, bool all) {
  uint32_t c = k.fine ? k.col : C_VAL;
  bool fresh = all || k.txt != k.drawnTxt;
  if (!small(k)) {
    if (fresh) label(k.txt, k.x + k.w / 2, k.y + k.h - footH(k) / 2, valueW(k, r.w), c, C_CELL, true, alignV);
  } else if (k.w >= 220) {
    int w = k.w / 2 - 20 - radius / 2;
    if (fresh) label(k.txt, k.x + k.w - 14 - radius / 2 - w / 2, k.y + 22, w, c, C_CELL, false, 2);
  } else if (all || k.held != k.shown || (k.held && fresh)) {   // estrecho: el número, solo mientras se toca
    label(k.held ? k.txt : k.label, k.x + k.w / 2, k.y + 22, k.w - 16 - radius / 2, k.held ? c : C_TXT, C_CELL, false, alignL);
    k.shown = k.held;
  }
}

// ---- color: campo de tono (ancho) y saturación (alto), y barra de brillo
void hsv(float h, float s, float v, float *c) {
  for (int i = 0; i < 3; i++) {
    float q = fmodf(h * 6 + (i == 0 ? 0 : i == 1 ? 4 : 2), 6);
    c[i] = v * (1 - s * (1 - constrain(fabsf(q - 3) - 1, 0.0f, 1.0f)));
  }
}

uint32_t hsv888(float h, float s, float v) {
  float c[3]; hsv(h, s, v, c);
  return (uint32_t)lroundf(c[0] * 255) << 16 | (uint32_t)lroundf(c[1] * 255) << 8 | (uint32_t)lroundf(c[2] * 255);
}

void colorAreas(const Widget &k, R &a, R &b) {
  R r = inner(k);
  int w = constrain(r.w / 6, 36, 90);
  a = {r.x, r.y, r.w - w - 12, r.h}; b = {r.x + r.w - w, r.y, w, r.h};
}

int cornerIn(const R &r, int y) {                    // lo que se come la esquina redondeada en la fila y
  int q = inR(r.w, r.h), e = min(y, r.h - 1 - y);
  if (e >= q) return 0;
  float d = q - e - 0.5f;
  return ceilf(q - sqrtf(max(0.0f, (float)q * q - d * d)));
}

void field(const R &a, int x0, int y0, int x1, int y1) {
  static lgfx::rgb565_t row[W];
  static float hue[W][3];
  x0 = max(x0, a.x); y0 = max(y0, a.y); x1 = min(x1, a.x + a.w); y1 = min(y1, a.y + a.h);
  if (x1 <= x0) return;
  for (int x = x0; x < x1; x++) hsv((x - a.x) / (float)max(1, a.w - 1), 1, 255, hue[x - x0]);
  for (int y = y0; y < y1; y++) {
    float s = 1 - (y - a.y) / (float)max(1, a.h - 1), t = 255 * (1 - s);
    int in = cornerIn(a, y - a.y), p = max(x0, a.x + in), q = min(x1, a.x + a.w - in);
    if (p > x0) box(x0, y, min(p, x1) - x0, 1, C_CELL);           // la esquina, por si el cursor pasó por ella
    if (q < x1) box(max(q, x0), y, x1 - max(q, x0), 1, C_CELL);
    if (q <= p) continue;
    for (int x = p; x < q; x++) { float *c = hue[x - x0]; row[x - p] = lgfx::rgb565_t(c[0] * s + t, c[1] * s + t, c[2] * s + t); }
    M5.Display.pushImage(p, y, q - p, 1, row);
  }
}

void drawColor(Widget &k, bool all) {
  const int rad = 16;
  R a, b;
  colorAreas(k, a, b);
  auto &d = M5.Display;
  int x = a.x + lroundf(k.val * (a.w - 1)), y = a.y + a.h - 1 - lroundf(k.val2 * (a.h - 1));
  if (all || k.drawnH < 0) field(a, a.x, a.y, a.x + a.w, a.y + a.h);
  else if (x != k.drawnX || y != k.drawnY) field(a, k.drawnX - rad, k.drawnY - rad, k.drawnX + rad + 1, k.drawnY + rad + 1);
  uint32_t now = hsv888(k.val, k.val2, k.val3);
  d.setClipRect(a.x, a.y, a.w, a.h);
  d.fillCircle(x, y, rad, c888(0)); d.fillCircle(x, y, rad - 2, c888(0xFFFFFF)); d.fillCircle(x, y, rad - 6, c888(now));
  d.clearClipRect();
  for (int i = 0; i < b.h; i++) {
    int in = cornerIn(b, i);
    if (in) box(b.x, b.y + i, in, 1, C_CELL), box(b.x + b.w - in, b.y + i, in, 1, C_CELL);
    d.fillRect(b.x + in, b.y + i, b.w - 2 * in, 1, c888(hsv888(k.val, k.val2, 1 - i / (float)max(1, b.h - 1))));
  }
  int m = constrain(b.y + b.h - 1 - (int)lroundf(k.val3 * (b.h - 1)), b.y + 5, b.y + b.h - 6);
  box(b.x - 3, m - 5, b.w + 6, 10, 0); box(b.x - 3, m - 3, b.w + 6, 6, 0xFFFFFF);
  if (m - 5 > b.y) box(b.x - 3, b.y, 3, m - 5 - b.y, C_CELL), box(b.x + b.w, b.y, 3, m - 5 - b.y, C_CELL);     // lo que sobresalía antes
  if (m + 5 < b.y + b.h) box(b.x - 3, m + 5, 3, b.y + b.h - m - 5, C_CELL), box(b.x + b.w, m + 5, 3, b.y + b.h - m - 5, C_CELL);
  if (!small(k)) {                                   // muestra, con el color escrito
    int q = footH(k), h = q - 20, w = a.w + 12 + b.w;
    char s[8]; snprintf(s, sizeof s, "%06lX", (unsigned long)now);
    rbox(a.x, k.y + k.h - q + 6, w, h, now);
    label(s, a.x + w / 2, k.y + k.h - q + 6 + h / 2, w - 16 - radius, inkOn(now), now);
  }
  k.drawnX = x; k.drawnY = y; k.drawnH = 0;
}

// ---- texto
size_t u8next(const String &s, size_t i) { i++; while (i < s.length() && (s[i] & 0xC0) == 0x80) i++; return i; }
size_t u8prev(const String &s, size_t i) { if (i) i--; while (i && (s[i] & 0xC0) == 0x80) i--; return i; }

void wrapText(const String &s, int w, std::vector<Line> &out) {   // con la letra puesta antes con useFont
  auto &d = M5.Display;
  size_t a = 0, sp = 0, i = 0;                       // sp: detrás del último espacio de la línea
  int x = 0, xsp = 0;
  while (i < s.length()) {
    if (s[i] == '\n') { out.push_back({a, i}); a = sp = ++i; x = xsp = 0; continue; }
    size_t n = u8next(s, i);
    int cw = d.textWidth(s.substring(i, n));
    if (x + cw > w && i > a) {
      size_t cut = sp > a ? sp : i;
      out.push_back({a, cut});
      x = cut == i ? 0 : x - xsp;
      a = sp = cut; xsp = 0;
    }
    x += cw; i = n;
    if (s[i - 1] == ' ') { sp = i; xsp = x; }
  }
  out.push_back({a, s.length()});
}

void drawText(Widget &k) {
  R r = inner(k);
  auto &d = M5.Display;
  ibox(r.x, r.y, r.w, r.h);
  int pad = 12 + inR(r.w, r.h) / 3, w = r.w - 2 * pad, h = r.h - 12;
  bool big = true;
  std::vector<Line> ls;
  useFont(true); wrapText(k.txt, w, ls);
  int lh = max(24, fontPx(true)) + 4;
  if ((int)ls.size() * lh > h) { big = false; ls.clear(); useFont(false); wrapText(k.txt, w, ls); lh = max(24, fontPx(false)) + 4; }
  int n = min((int)ls.size(), max(1, h / lh)), y = r.y + r.h / 2 - (n - 1) * lh / 2;
  d.setClipRect(r.x + pad, r.y + 4, w, r.h - 8);
  d.setTextColor(c888(k.val > 0.5f ? C_DIM : C_VAL), c888(C_TRACK));
  d.setTextDatum(alignV == 0 ? middle_left : alignV == 2 ? middle_right : middle_center);
  int x = alignV == 0 ? r.x + pad : alignV == 2 ? r.x + pad + w - 1 : r.x + r.w / 2;
  for (int i = 0; i < n; i++) {
    String s = k.txt.substring(ls[i].a, ls[i].b);
    s.trim();
    if (i == n - 1 && n < (int)ls.size()) s += "...";
    d.drawString(s, x, y + i * lh);
  }
  d.clearClipRect();
}

// ---- teclado
static const char *ROWS3[3][3][10] = {
  {{"q","w","e","r","t","y","u","i","o","p"}, {"a","s","d","f","g","h","j","k","l","ñ"}, {"z","x","c","v","b","n","m"}},
  {{"@","#","€","&","%","+","-","*","/","="}, {"(",")","\"","'",":",";","!","?","¿","¡"}, {"_","~","<",">","[","]","|"}},
  {{"á","é","í","ó","ú","à","è","ò","ï","ü"}, {"ä","ë","ö","ç","·","ì","ù","â","ê","ô"}, {"ã","õ","å","æ","ø","î","û"}}};

String upper(String s) {
  if (s.length() == 1) { s.toUpperCase(); return s; }
  if (s.length() == 2 && (uint8_t)s[0] == 0xC3 && (uint8_t)s[1] >= 0xA0 && (uint8_t)s[1] != 0xB7) s.setCharAt(1, s[1] - 0x20);
  return s;
}

void kbKeys() {
  kb.keys.clear();
  const int X = 16, Y = 252, G = 8, rh = (H - Y - 4) / 5;
  const float u = (W - 2 * X + G) / 10.0f;
  auto add = [&](float c, int row, float w, const char *s, int code) {
    int x0 = X + lroundf(c * u), x1 = X + lroundf((c + w) * u) - G;
    String t = code == K_CHAR && kb.shift ? upper(s) : String(s);
    kb.keys.push_back({{x0, Y + row * rh, x1 - x0, rh - G}, t, code, true});
  };
  for (int i = 0; i < 10; i++) { char n[2] = {(char)('0' + (i + 1) % 10), 0}; add(i, 0, 1, n, K_CHAR); }
  for (int q = 0; q < 3; q++)
    for (int i = 0; i < (q == 2 ? 7 : 10); i++) add(i + (q == 2 ? 1.5f : 0), q + 1, 1, ROWS3[kb.set][q][i], K_CHAR);
  add(0, 3, 1.5f, "", K_SHIFT); add(8.5f, 3, 1.5f, "", K_BACK);
  add(0, 4, 1.2f, kb.set == 1 ? "abc" : "?!#", K_SYM); add(1.2f, 4, 1.2f, kb.set == 2 ? "abc" : "áç", K_ACC);
  add(2.4f, 4, 0.8f, ",", K_CHAR); add(3.2f, 4, 3.2f, " ", K_CHAR); add(6.4f, 4, 0.8f, ".", K_CHAR);
  add(7.2f, 4, 0.8f, "", K_LEFT); add(8, 4, 0.8f, "", K_RIGHT); add(8.8f, 4, 1.2f, "", K_ENTER);
  kb.keys.push_back({{16, 10, 180, HEAD - 14}, "Cancel", K_CANCEL, true});
  kb.keys.push_back({{W - 396, 10, 180, HEAD - 14}, "Clear", K_CLEAR, true});
  kb.keys.push_back({{W - 206, 10, 190, HEAD - 14}, "OK", K_OK, true});
}

void kbBox(const R &r, uint32_t c) {                 // si la caja es del color del fondo, con contorno
  if (c == C_BG) { rbox(r.x, r.y, r.w, r.h, C_LINE); rbox(r.x + 2, r.y + 2, r.w - 4, r.h - 4, c, max(0, inR(r.w, r.h) - 2)); }
  else rbox(r.x, r.y, r.w, r.h, c);
}

void kbKey(int i) {
  Key &q = kb.keys[i];
  const R &r = q.r;
  bool hot = false;
  for (int f = 0; f < MAXFINGER; f++) hot |= kb.hot[f] == i;
  bool lit = hot || q.code == K_OK || (q.code == K_SHIFT && kb.shift) || (q.code == K_SYM && kb.set == 1) || (q.code == K_ACC && kb.set == 2);
  uint32_t bg = hot && q.code == K_OK ? C_TXT : lit ? C_ACC : q.code == K_CHAR ? C_CELL : C_TRACK, fg = lit ? inkOn(bg) : C_TXT;
  if (r.y < HEAD || radius) box(r.x, r.y, r.w, r.h, C_BG);
  kbBox(r, bg);
  auto &d = M5.Display;
  int x = r.x + r.w / 2, y = r.y + r.h / 2;
  uint32_t c = c888(fg);
  switch (q.code) {
    case K_SHIFT: d.fillTriangle(x - 18, y, x + 18, y, x, y - 20, c); d.fillRect(x - 8, y, 17, 14, c);
      if (kb.shift == 2) d.fillRect(x - 18, y + 19, 37, 5, c);
      break;
    case K_BACK: d.fillTriangle(x - 26, y, x - 6, y - 17, x - 6, y + 17, c); d.fillRect(x - 6, y - 6, 32, 13, c); break;
    case K_LEFT: d.fillTriangle(x - 12, y, x + 10, y - 16, x + 10, y + 16, c); break;
    case K_RIGHT: d.fillTriangle(x + 12, y, x - 10, y - 16, x - 10, y + 16, c); break;
    case K_ENTER: d.fillTriangle(x - 26, y + 8, x - 8, y - 6, x - 8, y + 22, c); d.fillRect(x - 8, y + 4, 32, 8, c); d.fillRect(x + 16, y - 16, 8, 24, c); break;
    default: if (q.s != " ") label(q.s, x, y, r.w - 10, fg, bg, q.code == K_CHAR);
  }
  q.dirty = false;
}

void kbDraw() {
  if (full) { kb.all = true; full = false; }
  bool any = kb.all || kb.text;
  for (auto &q : kb.keys) any |= q.dirty;
  if (!any) { delay(1); return; }
  auto &d = M5.Display;
  d.startWrite();
  if (kb.all) {
    d.fillScreen(c888(C_BG));
    label(kb.label, 542, HEAD / 2, 640, C_TXT, C_BG);
    for (auto &q : kb.keys) q.dirty = true;
  }
  if (kb.all || kb.text) {
    R r = {16, 82, W - 32, 160};
    kbBox(r, C_TRACK);
    int pad = 20, lh, rows;
    std::vector<Line> ls;
    useFont(true);
    lh = max(28, fontPx(true)) + 6; rows = max(1, (r.h - 12) / lh);
    wrapText(kb.s, r.w - 2 * pad, ls);
    int at = 0;
    while (at + 1 < (int)ls.size() && kb.cur >= ls[at + 1].a) at++;
    int first = max(0, at - rows + 1);
    d.setClipRect(r.x + 4, r.y + 4, r.w - 8, r.h - 8);
    d.setTextDatum(middle_left); d.setTextColor(c888(C_VAL), c888(C_TRACK));
    for (int i = first; i < min((int)ls.size(), first + rows); i++) {
      int y = r.y + 6 + (i - first) * lh + lh / 2;
      d.drawString(kb.s.substring(ls[i].a, ls[i].b), r.x + pad, y);
      if (i == at) d.fillRect(r.x + pad + d.textWidth(kb.s.substring(ls[i].a, kb.cur)), y - lh / 2 + 2, 4, lh - 4, c888(C_ACC));
    }
    d.clearClipRect();
  }
  for (size_t i = 0; i < kb.keys.size(); i++) if (kb.keys[i].dirty) kbKey(i);
  kb.all = kb.text = false;
  d.endWrite();
}

void kbOpen(const Widget &k) {
  kb.on = kb.all = true; kb.id = k.id; kb.label = k.label; kb.s = k.txt; kb.cur = kb.s.length(); kb.set = kb.shift = 0;
  for (int &h : kb.hot) h = -1;
  kbKeys();
}

void kbClose() { if (kb.on) { kb.on = false; full = true; } }

void kbHit(int code, const String &s) {
  if (code == K_CHAR || code == K_ENTER) {
    String t = code == K_ENTER ? String("\n") : s;
    if (kb.s.length() + t.length() > TEXT_MAX) return;
    kb.s = kb.s.substring(0, kb.cur) + t + kb.s.substring(kb.cur);
    kb.cur += t.length(); kb.text = true;
    if (kb.shift == 1) { kb.shift = 0; kbKeys(); }
  } else if (code == K_BACK) {
    size_t a = u8prev(kb.s, kb.cur);
    kb.s = kb.s.substring(0, a) + kb.s.substring(kb.cur); kb.cur = a; kb.text = true;
  } else if (code == K_LEFT) { kb.cur = u8prev(kb.s, kb.cur); kb.text = true; }
  else if (code == K_RIGHT) { if (kb.cur < kb.s.length()) kb.cur = u8next(kb.s, kb.cur); kb.text = true; }
  else if (code == K_CLEAR) { kb.s = ""; kb.cur = 0; kb.text = true; }
  else if (code == K_SHIFT) {                        // dos toques seguidos: fijo
    bool twice = kb.shift == 1 && millis() - kb.shiftAt < 400;
    kb.shift = twice ? 2 : kb.shift ? 0 : 1; kb.shiftAt = millis(); kbKeys();
  } else if (code == K_SYM || code == K_ACC) { int t = code == K_SYM ? 1 : 2; kb.set = kb.set == t ? 0 : t; kbKeys(); }
}

void kbPress(int i) {
  Finger &f = fingers[i];
  kb.hot[i] = -1;
  if (f.y >= 82 && f.y < 242) {                      // tocar el texto lleva ahí el cursor
    std::vector<Line> ls;
    useFont(true);
    int lh = max(28, fontPx(true)) + 6, rows = max(1, 148 / lh), at = 0;
    wrapText(kb.s, W - 72, ls);
    while (at + 1 < (int)ls.size() && kb.cur >= ls[at + 1].a) at++;
    Line l = ls[constrain(max(0, at - rows + 1) + (f.y - 88) / lh, 0, (int)ls.size() - 1)];
    size_t p = l.a;
    while (p < l.b) {
      size_t n = u8next(kb.s, p);
      if (36 + M5.Display.textWidth(kb.s.substring(l.a, p)) + M5.Display.textWidth(kb.s.substring(p, n)) / 2 > f.x) break;
      p = n;
    }
    kb.cur = p; kb.text = true;
    return;
  }
  for (size_t j = 0; j < kb.keys.size(); j++) {
    const R &r = kb.keys[j].r;
    if (f.x < r.x - 4 || f.x >= r.x + r.w + 4 || f.y < r.y - 4 || f.y >= r.y + r.h + 4) continue;
    kb.hot[i] = j; kb.keys[j].dirty = true; kb.next[i] = millis() + 450;
    int c = kb.keys[j].code;
    if (c != K_OK && c != K_CANCEL) { String s = kb.keys[j].s; kbHit(c, s); }
    return;
  }
}

void kbRelease(int i) {
  int j = kb.hot[i];
  kb.hot[i] = -1;
  if (j < 0 || j >= (int)kb.keys.size()) return;
  kb.keys[j].dirty = true;
  int c = kb.keys[j].code;
  if (c == K_CANCEL) kbClose();
  else if (c == K_OK) {                              // el texto entero, en base64
    static unsigned char out[TEXT_MAX * 4 / 3 + 8];
    size_t n = 0;
    mbedtls_base64_encode(out, sizeof out, &n, (const uint8_t *)kb.s.c_str(), kb.s.length());
    out[n] = 0;
    Usb.printf("TXT\t%d\t", kb.id);                  // printf corta a 255: el texto va aparte
    if (n) Usb.write(out, n); else Usb.printf("-");
    Usb.printf("\n");
    for (auto &k : ws) if (k.id == kb.id && k.type == 'E') k.txt = kb.s;
    kbClose();
  }
}

void kbRepeat(int i) {                               // borrar y mover el cursor se repiten al mantener
  int j = kb.hot[i];
  if (j < 0 || j >= (int)kb.keys.size() || (int32_t)(millis() - kb.next[i]) < 0) return;
  int c = kb.keys[j].code;
  if (c == K_BACK || c == K_LEFT || c == K_RIGHT) { kbHit(c, ""); kb.next[i] = millis() + 70; }
}

// Rejilla de pads: las columnas que dejan las casillas más grandes. El primer campo dice si son de un menú (m) o sueltos (p)
int padCount(const Widget &k) { return max(0, (int)k.opt.size() - 1); }
bool padMenu(const Widget &k) { return k.opt.size() && k.opt[0] == "m"; }

void padGrid(const Widget &k, int &cols, int &rows) {
  R r = inner(k);
  int n = max(1, padCount(k));
  float best = -1;
  for (int c = 1; c <= n; c++) {
    int q = (n + c - 1) / c;
    float cw = (r.w - 8 * (c - 1)) / (float)c, ch = (r.h - 8 * (q - 1)) / (float)q, m = min(cw / 1.4f, ch) - (c * q - n) * 0.5f;
    if (m > best) { best = m; cols = c; rows = q; }
  }
}

R padRect(const Widget &k, int i, int cols, int rows) {
  R r = inner(k);
  int c = i % cols, q = i / cols;
  int x0 = c * (r.w + 8) / cols, x1 = (c + 1) * (r.w + 8) / cols - 8, y0 = q * (r.h + 8) / rows, y1 = (q + 1) * (r.h + 8) / rows - 8;
  return {r.x + x0, r.y + y0, x1 - x0, y1 - y0};
}

Dial dial(const Widget &k) {
  R r = inner(k);
  int q = min(r.w / 2, (int)(r.h / 1.71f));
  return {r.x + r.w / 2, r.y + (r.h - (int)(q * 1.71f)) / 2 + q, q, max(10, q / 5)};
}

void arc(const Dial &d, float a, float b, uint32_t c, int in = 0) {
  if (b - a > 0.05f) M5.Display.fillArc(d.x, d.y, d.r - in, d.r - d.t + in, a, b, c888(c));
}

void needle(const Dial &d, float a, uint32_t c, int more) {
  float x = cosf(a * DEG_TO_RAD), y = sinf(a * DEG_TO_RAD), q = d.r - d.t - 10, p = q * 0.45f;
  M5.Display.drawWideLine(d.x + x * p, d.y + y * p, d.x + x * q, d.y + y * q, 3 + more, c888(c));
}

void drawValue(Widget &k, bool all) {
  R r = inner(k);
  const int ir[4] = {r.x, r.y, r.w, r.h};
  if (k.type == 'P') {
    if (all) rbox(k.x + 8, k.y + (k.label == "-" ? 8 : 48), k.w - 16, k.h - (k.label == "-" ? 16 : 56), C_TRACK);   // la imagen lo tapa
  } else if (k.type == 'F') {
    bool hz = wide(k);
    int h = lroundf(k.val * (hz ? r.w : r.h)), old = all || k.drawnH < 0 ? 0 : k.drawnH;
    if (all || k.drawnH < 0) ibox(r.x, r.y, r.w, r.h);
    if (hz) {
      if (h > old) part(r.x + old, r.y, h - old, r.h, r.x, r.y, r.w, r.h, k.col);
      else if (h < old) ipart(r.x + h, r.y, old - h, r.h, ir);
    } else {
      if (h > old) part(r.x, r.y + r.h - h, r.w, h - old, r.x, r.y, r.w, r.h, k.col);
      else if (h < old) ipart(r.x, r.y + r.h - old, r.w, old - h, ir);
    }
    k.drawnH = h;
    num(k, r, all);
  } else if (k.type == 'E') {
    if (all || k.txt != k.drawnTxt || k.val != k.v0) { drawText(k); k.v0 = k.val; }
  } else if (k.type == 'C') {
    drawColor(k, all);
  } else if (k.type == 'K') {
    Dial d = dial(k);
    float a = 135 + 270 * k.val;
    bool first = all || k.drawnH < 0;
    if (first) k.ang = 135;
    if (first || a < k.ang) {                        // pista: entera, o el trozo que se vacía
      float b = first ? 405 : min(405.0f, k.ang + 1);
      if (hollow) { arc(d, a, b, C_LINE); arc(d, a, b, C_TRACK, 2); }
      else arc(d, a, b, C_TRACK);
    }
    if (first || a > k.ang) arc(d, first ? 135 : max(135.0f, k.ang - 1), a, k.col);
    if (first || a != k.ang) {
      if (!first) needle(d, k.ang, C_CELL, 2);
      needle(d, a, C_VAL, 0);
    }
    k.ang = a; k.drawnH = 0;
    num(k, r, all);
  } else if (k.type == 'G') {                        // medidor: lámparas
    bool hz = wide(k), first = all || k.drawnH < 0;
    int len = hz ? r.w : r.h, n = max(4, (len + 4) / 16), on = lroundf(k.val * n);
    for (int i = 0; i < n; i++) {
      bool lit = i < on;
      if (!first && lit == (i < k.drawnH)) continue;
      int p = i * (len + 4) / n, t = (i + 1) * (len + 4) / n - 4 - p;
      int x = hz ? r.x + p : r.x, y = hz ? r.y : r.y + r.h - p - t, w = hz ? t : r.w, h = hz ? r.h : t;
      box(x, y, w, h, lit ? k.col : C_TRACK);
      if (hollow && !lit) box(hz ? x + w / 2 - 1 : x, hz ? y : y + h / 2 - 1, hz ? 2 : w, hz ? h : 2, C_LINE);
    }
    k.drawnH = on;
    num(k, r, all);
  } else if (k.type == 'D') {
    int n = padCount(k), cols = 1, rows = 1;
    padGrid(k, cols, rows);
    uint32_t lit = (uint32_t)k.val | (k.down ? 1u << k.side : 0);
    for (int i = 0; i < n; i++) {
      bool on = lit >> i & 1;
      if (!all && k.drawnH >= 0 && on == (bool)((uint32_t)k.drawnX >> i & 1)) continue;
      R q = padRect(k, i, cols, rows);
      if (on) rbox(q.x, q.y, q.w, q.h, k.col); else ibox(q.x, q.y, q.w, q.h);
      if (q.h > max(fontPx(false), 24) + 4) label(k.opt[i + 1], q.x + q.w / 2, q.y + q.h / 2, q.w - 8 - inR(q.w, q.h), on ? inkOn(k.col) : C_VAL, on ? k.col : C_TRACK);
    }
    k.drawnX = lit; k.drawnH = 0;
  } else if (k.type == 'X' || k.type == 'M') {
    const int rad = 22, lw = lineW, lh = lineW / 2;
    int x = r.x + rad + lroundf(k.val * (r.w - 2 * rad)), y = r.y + r.h - rad - lroundf(k.val2 * (r.h - 2 * rad));
    if (all || k.drawnH < 0) ibox(r.x, r.y, r.w, r.h);
    else if (x != k.drawnX || y != k.drawnY) {
      ipart(k.drawnX - rad, k.drawnY - rad, 2 * rad + 1, 2 * rad + 1, ir);
      ipart(k.drawnX - lh, r.y, lw, r.h, ir);
      ipart(r.x, k.drawnY - lh, r.w, lw, ir);
    }
    box(x - lh, r.y, lw, r.h, C_LINE);
    box(r.x, y - lh, r.w, lw, C_LINE);
    M5.Display.fillCircle(x, y, rad - 1, c888(k.col));
    if (k.type == 'M' && !k.held) M5.Display.fillCircle(x, y, rad - 7, c888(C_TRACK));   // aro: en reposo
    k.drawnX = x; k.drawnY = y; k.drawnH = 0;
    num(k, r, all);
  } else if (k.type == 'T') {
    bool on = k.val > 0.5f;
    if (on) rbox(r.x, r.y, r.w, r.h, k.col); else ibox(r.x, r.y, r.w, r.h);
    label(on ? "ON" : "OFF", r.x + r.w / 2, r.y + r.h / 2, r.w - 8 - inR(r.w, r.h), on ? inkOn(k.col) : C_DIM, on ? k.col : C_TRACK, true);
  } else if (k.type == 'B') {
    int b = lineW + 1;
    rbox(r.x, r.y, r.w, r.h, btnLine && !k.down ? C_LINE : k.col);
    if (!k.down) rbox(r.x + b, r.y + b, r.w - 2 * b, r.h - 2 * b, C_CELL, max(0, inR(r.w, r.h) - b));
  } else if (k.type == 'S') {
    int n = k.opt.size(), sel = lroundf(k.val), gap = 8;
    bool hz = wide(k);
    int full = hz ? r.w : r.h, h = n ? (full - gap * (n - 1)) / n : full;
    for (int i = 0; i < n; i++) {
      int x = hz ? r.x + i * (h + gap) : r.x, y = hz ? r.y : r.y + i * (h + gap);
      int w = hz ? h : r.w, t = hz ? r.h : h;
      uint32_t bg = i == sel ? k.col : C_TRACK;
      if (i == sel) rbox(x, y, w, t, bg); else ibox(x, y, w, t);
      label(k.opt[i], x + w / 2, y + t / 2, w - 8 - inR(w, t), i == sel ? inkOn(k.col) : C_VAL, bg);
    }
  } else if (k.type == 'N') {
    int half = r.h / 2, bw = (r.w - 8) / 2;
    if (all || k.txt != k.drawnTxt) label(k.txt, r.x + r.w / 2, r.y + half / 2, r.w, C_VAL, C_CELL, true, alignV);
    for (int i = 0; i < 2; i++) {
      bool on = k.down && k.side == (i ? 1 : -1);
      int x = r.x + i * (bw + 8), y = r.y + half, h = r.h - half, cx = x + bw / 2, cy = y + h / 2, t = min(22, h / 2 - 6), s = (i ? 14 : -14) * t / 22;
      if (on) rbox(x, y, bw, h, k.col); else ibox(x, y, bw, h);
      M5.Display.fillTriangle(cx + s, cy, cx - s, cy - t, cx - s, cy + t, c888(on ? inkOn(k.col) : C_VAL));
    }
  }
  k.drawnTxt = k.txt;
  k.dirty = false;
}

int tabW() { return min(200, (W - 120 - TABX) / max(1, (int)tabs.size())); }

void drawHead() {
  auto &d = M5.Display;
  box(0, 0, W, HEAD, C_BG);
  useFont(false);
  d.setTextColor(c888(editing ? C_ACC : C_TXT)); d.setTextDatum(middle_left);
  d.setClipRect(0, 0, TABX - 12, HEAD);
  d.drawString(editing ? String("Move / resize") : title.length() ? title : String("tab5CTRL"), 18, HEAD / 2);
  d.clearClipRect();
  if (tabs.size() > 1)
    for (int i = 0; i < (int)tabs.size(); i++) {
      bool on = i + 1 == page && !(editing && grab >= 0 && overTab == i + 1);
      int w = tabW();
      rbox(TABX + i * w, 10, w - 8, HEAD - 20, editing && grab >= 0 && overTab == i + 1 ? C_ERR : on ? C_ACC : C_CELL);
      label(tabs[i], TABX + i * w + (w - 8) / 2, HEAD / 2, w - 20 - inR(w, HEAD - 20), on ? inkOn(C_ACC) : C_TXT,
            editing && grab >= 0 && overTab == i + 1 ? C_ERR : on ? C_ACC : C_CELL);
    }
  if (!linked && tabs.size() < 2) {
    useFont(false);
    d.setTextColor(c888(C_ERR)); d.setTextDatum(middle_right);
    d.drawString("Sin conexión", W - 116, HEAD / 2);
  }
  if (!editing) {                                    // candado
    uint32_t c = c888(lockFlash ? C_ERR : locked ? C_ACC : C_DIM);
    int x = LOCKX, y = HEAD / 2, up = locked ? 0 : 5;
    d.fillArc(x, y - 4 - up, 9, 6, 180, 360, c);
    d.fillRect(x - 9, y - 4 - up, 4, 6 + up, c);
    d.fillRect(x + 6, y - 4 - up, 4, locked ? 6 : 3, c);
    d.fillRect(x - 13, y + 1, 27, 17, c);
  }
  d.fillCircle(W - 26, HEAD / 2, 8, c888(linked ? C_ACC : C_ERR));
  headDirty = false;
}

void draw() {
  if (kb.on) { kbDraw(); return; }
  bool any = full || headDirty;
  uint32_t now = millis();
  if (lockFlash && now - lockFlash > 250) { lockFlash = 0; headDirty = any = true; }
  for (auto &k : ws) {
    if (!k.held && (int32_t)(now - k.holdUntil) >= 0 && (k.val != k.target || k.val2 != k.target2 || k.val3 != k.target3)) {
      k.val = k.target; k.val2 = k.target2; k.val3 = k.target3; k.dirty = true;
    }
    any |= (k.dirty || k.cell) && k.page == page;
  }
  if (!any) { delay(1); return; }
  M5.Display.startWrite();
  if (full) {
    M5.Display.fillScreen(c888(C_BG));
    if (ws.empty())
      label(seq ? "Añade controles con Learn en tab5CTRL" : "Activa Connect en tab5CTRL", W / 2, H / 2, W - 40, C_DIM, C_BG, true);
  }
  if (full || headDirty) drawHead();
  if (full)                                          // marcos de los grupos, detrás de todo
    for (auto &k : ws)
      if (k.page == page && k.type == 'L' && k.opt.size()) {
        int gap = grid[page].gap, t = min(max(2, edgeW), max(1, gap / 2 - 1)), g = max(1, gap / 2 - t), h = atoi(k.opt[0].c_str());
        int up = max(HEAD - 8, k.y - g - t), low = k.y + h + g + t;   // sin rozar las pestañas
        rbox(k.x - g - t, up, k.w + 2 * (g + t), low - up, C_EDGE, radius ? radius + g + t : 0);
        rbox(k.x - g, up + t, k.w + 2 * g, low - up - 2 * t, C_BG, radius ? radius + g : 0);
      }
  for (auto &k : ws) {
    if (k.page != page) continue;
    bool all = full || k.cell;
    auto &d = M5.Display;
    if (k.type == 'L') {
      if (all) {
        box(k.x, k.y, k.w, k.h, C_BG);
        useFont(false);
        d.setTextDatum(middle_left); d.setTextColor(c888(k.mark ? k.col : C_TXT), c888(C_BG));
        d.setClipRect(k.x, k.y, k.w, k.h);
        int tw = d.drawString(k.label, k.x + 2, k.y + k.h / 2);
        if (k.opt.empty() || k.mark) d.fillRect(k.x + tw + 16, k.y + k.h / 2 - (k.mark ? 3 : 1), max(0, k.w - tw - 16), k.mark ? 6 : 2, c888(k.col));
        d.clearClipRect();
      }
    } else {
      if (all) {
        if (radius) box(k.x, k.y, k.w, k.h, C_BG);
        int e = k.mark ? 5 : edgeW;
        if (e) rbox(k.x, k.y, k.w, k.h, k.mark ? (k.mark == 1 ? C_TXT : k.col) : C_EDGE, radius);
        rbox(k.x + e, k.y + e, k.w - 2 * e, k.h - 2 * e, C_CELL, max(0, radius - e));
        if (small(k) && numbered(k) && k.w >= 220) {   // nombre a la izquierda, número a la derecha
          int w = k.w / 2 - 8 - radius / 2;
          label(k.label, k.x + 14 + radius / 2 + w / 2, k.y + 22, w, C_TXT, C_CELL, false, 0);
        } else if (small(k) && k.type != 'P') label(k.label, k.x + k.w / 2, k.y + 22, k.w - 16 - radius / 2, C_TXT, C_CELL, false, alignL);
        else if (k.type != 'P' || k.label != "-") label(k.label, k.x + k.w / 2, k.y + 28, k.w - 32 - radius, C_TXT, C_CELL, false, alignL);
      }
      if (all || k.dirty) {
        drawValue(k, all);
        if (editing) {                               // asa para cambiar el tamaño
          int x = k.x + k.w - 10 - radius / 4, y = k.y + k.h - 10 - radius / 4;
          d.fillTriangle(x, y, x - 34, y, x, y - 34, c888(C_BG)); d.fillTriangle(x, y, x - 28, y, x, y - 28, c888(C_TXT));
        }
      }
    }
    k.dirty = k.cell = false;
  }
  if (sizing >= 0 && full) {
    Widget &k = ws[sizing];
    Grid &g = grid[page];
    int w = sizeW * (g.cw + g.gap) - g.gap, h = sizeH * (g.ch + g.gap) - g.gap;
    box(k.x, k.y, w, 6, C_ACC); box(k.x, k.y + h - 6, w, 6, C_ACC); box(k.x, k.y, 6, h, C_ACC); box(k.x + w - 6, k.y, 6, h, C_ACC);
    label(String(sizeW / 2.0f, sizeW % 2) + " x " + String(sizeH / 2.0f, sizeH % 2), k.x + w / 2, k.y + h / 2, min(w - 20, 120), inkOn(C_ACC), C_ACC);
  }
  full = false;
  M5.Display.endWrite();
}

// ---------------------------------------------------------------- dedos
void sendS(const Widget &k, float v, int phase) {
  if (k.type == 'C') Usb.printf("C\t%d\t%.4f\t%.4f\t%.4f\t%d\n", k.id, k.val, k.val2, k.val3, phase);
  else Usb.printf("S\t%d\t%.5f\t%d\t%.5f\n", k.id, v, phase, k.val2); }

void moveTo(Widget &k, const Finger &f) {
  R r = inner(k);
  int x = f.x, y = f.y;
  if (k.type == 'C') {                               // side: 0 campo, 1 brillo
    R q, b;
    colorAreas(k, q, b);
    float g = k.fine ? 0.1f : 1.0f, dx = (x - f.px) * g, dy = (f.py - y) * g, h = k.val, s = k.val2, v = k.val3;
    if (k.side) v = k.rel ? v + dy / b.h : (b.y + b.h - 8 - y) / (float)(b.h - 16);   // 8 px de margen: negro y puro, a un toque
    else { h = k.rel ? h + dx / q.w : (x - q.x) / (float)q.w; s = k.rel ? s + dy / q.h : (q.y + q.h - 8 - y) / (float)(q.h - 16); }
    k.val = constrain(h, 0.0f, 1.0f); k.val2 = constrain(s, 0.0f, 1.0f); k.val3 = constrain(v, 0.0f, 1.0f);
    k.dirty = true;
    return;
  }
  float v, v2 = 0;
  if (k.rel) {
    float g = k.fine ? 0.1f : 1.0f, dx = (x - f.px) * g, dy = (f.py - y) * g;
    int m = k.type == 'X' ? 44 : 0;
    if (k.type == 'X' || k.type == 'P') { v = k.val + dx / max(1, r.w - m); v2 = constrain(k.val2 + dy / max(1, r.h - m), 0.0f, 1.0f); }
    else if (k.type == 'K') v = k.val + (dx + dy) / 360;   // arriba o a la derecha sube
    else v = k.val + (wide(k) ? dx / r.w : dy / r.h);
    v = constrain(v, 0.0f, 1.0f);
  } else
  if (k.type == 'X') {
    v = constrain((x - r.x - 22) / float(r.w - 44), 0.0f, 1.0f);
    v2 = constrain((r.y + r.h - 22 - y) / float(r.h - 44), 0.0f, 1.0f);
  } else if (k.type == 'P') {
    v = constrain((x - r.x) / float(max(1, r.w)), 0.0f, 1.0f);
    v2 = constrain((r.y + r.h - y) / float(max(1, r.h)), 0.0f, 1.0f);
  } else if (k.type == 'K') {                        // Jump: el ángulo del dedo; el hueco de abajo no cuenta
    Dial d = dial(k);
    if (hypotf(x - d.x, y - d.y) < 20) return;
    float a = atan2f(y - d.y, x - d.x) * RAD_TO_DEG - 135;
    if (a < 0) a += 360;
    v = a > 315 ? 0 : min(1.0f, a / 270);
    if (f.slid && fabsf(v - k.val) > 0.5f) v = k.val > 0.5f ? 1 : 0;
  } else if (wide(k)) v = constrain((x - r.x) / float(r.w), 0.0f, 1.0f);
  else v = constrain((r.y + r.h - y) / float(r.h), 0.0f, 1.0f);
  if (v != k.val || v2 != k.val2) { k.val = v; k.val2 = v2; k.dirty = true; }
}

void editEnd(bool drop, int x, int y);

void setPage(int p, bool tell) {
  p = constrain(p, 1, max(1, (int)tabs.size()));
  if (p != page) { editEnd(false, 0, 0); page = p; full = true; }
  if (tell) Usb.printf("PAGE\t%d\n", page);
}

void sendTouch(int i, int on) {
  if (fingers[i].mute) return;
  Usb.printf("TOUCH\t%d\t%.4f\t%.4f\t%d\n", i, fingers[i].x / float(W - 1), 1.0f - fingers[i].y / float(H - 1), on);
}

int widgetAt(int x, int y) {
  for (size_t j = 0; j < ws.size(); j++) {
    Widget &k = ws[j];
    if (k.page == page && x >= k.x && x < k.x + k.w && y >= k.y && y < k.y + k.h) return j;
  }
  return -1;
}

int tabAt(int x, int y) {
  return y < HEAD && tabs.size() > 1 && x >= TABX && x < TABX + tabW() * (int)tabs.size() ? 1 + (x - TABX) / tabW() : 0;
}

void setMark(int j, int m) {
  if (j >= 0 && j < (int)ws.size() && ws[j].mark != m) { ws[j].mark = m; ws[j].cell = true; }
}

void editDrag(int x, int y) {
  if (sizing >= 0) {
    Widget &k = ws[sizing];
    Grid &g = grid[page];
    int w = constrain((int)lroundf((x - k.x + g.gap) / float(g.cw + g.gap)), 1, 8), h = constrain((int)lroundf((y - k.y + g.gap) / float(g.ch + g.gap)), 1, 4);
    while (w > 1 && k.x + w * (g.cw + g.gap) - g.gap > W) w--;
    while (h > 1 && k.y + h * (g.ch + g.gap) - g.gap > H) h--;
    if (w != sizeW || h != sizeH) { sizeW = w; sizeH = h; full = true; }
    return;
  }
  int o = widgetAt(x, y), t = tabAt(x, y);
  if (o == grab) o = -1;
  if (o != over) { setMark(over, 0); setMark(o, 2); over = o; }
  if (t == page) t = 0;
  if (t != overTab) { overTab = t; headDirty = true; }
}

void editEnd(bool drop, int x, int y) {
  if (sizing >= 0) {
    if (drop) Usb.printf("SIZE\t%d\t%d\t%d\n", ws[sizing].id, sizeW, sizeH);
    sizing = grabFinger = -1; full = true;
  }
  if (grab < 0) return;
  int id = ws[grab].id;
  if (drop && overTab) Usb.printf("MOVE\t%d\t%d\t-1\n", id, overTab);
  else if (drop && over >= 0) Usb.printf("MOVE\t%d\t%d\t%d\n", id, page, ws[over].id);
  else if (drop && y >= HEAD && widgetAt(x, y) < 0) Usb.printf("MOVE\t%d\t%d\t-1\n", id, page);
  setMark(grab, 0); setMark(over, 0);
  grab = over = grabFinger = -1; overTab = 0; headDirty = true;
}

// ---------------------------------------------------------------- inclinación (BMI270)
// Ángulos de la pantalla tal como se ve: tiltA > 0 = lado derecho abajo; tiltB > 0 = borde de arriba abajo (hacia delante)
// El sensor va por detrás: con la pantalla en rotación 1, X = -y, Y = -x, Z = -z (deducido de la demo de fábrica de M5Stack)
#define SCREEN_X(g) (-g[1])
#define SCREEN_Y(g) (-g[0])
#define SCREEN_Z(g) (-g[2])
float tiltA = 0, tiltB = 0, simA = 0, simB = 0, gv[3] = {0, 0, 0};
bool simTilt = false;
uint32_t tiltAt = 0;

void readTilt(bool fresh) {
  if (simTilt) { tiltA = simA; tiltB = simB; return; }
  uint32_t now = micros();
  if (!fresh && now - tiltAt < 8000) return;
  float a[3];
  if (!M5.Imu.isEnabled()) return;
  if (!M5.Imu.getAccel(&a[0], &a[1], &a[2]) && !fresh) return;   // ya actualiza solo: pedirlo dos veces da siempre "nada nuevo"
  float t = fresh ? 1 : 1 - expf((now - tiltAt) / -90000.0f);   // 90 ms: quita el temblor de la mano
  tiltAt = now;
  for (int i = 0; i < 3; i++) gv[i] += (a[i] - gv[i]) * t;
  float n = sqrtf(gv[0] * gv[0] + gv[1] * gv[1] + gv[2] * gv[2]);
  if (n < 0.2f) return;
  float sx = SCREEN_X(gv) / n, sy = SCREEN_Y(gv) / n;            // lo que apunta hacia arriba, en ejes de pantalla
  if (M5.Display.getRotation() == 3) { sx = -sx; sy = -sy; }
  tiltA = -asinf(constrain(sx, -1.0f, 1.0f)) * 57.2958f;
  tiltB = -atan2f(sy, SCREEN_Z(gv) / n) * 57.2958f;
}

void moveTilt(Widget &k) {
  float range = k.opt.size() ? max(5.0f, (float)atof(k.opt[0].c_str())) : 60;
  float db = tiltB - k.b0;
  if (db > 180) db -= 360; else if (db < -180) db += 360;
  float v = constrain(k.v0 + (tiltA - k.a0) / range, 0.0f, 1.0f);
  float v2 = k.opt.size() > 1 ? 0.5f : constrain(k.w0 + db / range, 0.0f, 1.0f);   // segunda opción: solo un eje
  if (fabsf(v - k.val) > 0.0004f || fabsf(v2 - k.val2) > 0.0004f) { k.val = v; k.val2 = v2; k.dirty = true; }
}

void setFine(Widget &k, bool on) {
  if (k.fine != on) { k.fine = on; k.drawnTxt = "\x01"; k.dirty = true; }   // el número cambia de color
}

void press(int i) {
  Finger &f = fingers[i];
  f.w = -1;
  if (kb.on) { f.mute = true; kbPress(i); return; }
  bool onLock = !editing && f.y < HEAD && abs(f.x - LOCKX) < 34;
  if (locked && !onLock) { f.mute = true; lockFlash = max(1UL, millis()); headDirty = true; return; }
  if (onLock) { f.lock = f.mute = true; return; }
  sendTouch(i, 1);
  if (f.y < HEAD) { f.head = true; return; }         // se decide al deslizar o al soltar
  if (editing) {
    int j = widgetAt(f.x, f.y);
    if (grab < 0 && sizing < 0 && j >= 0 && ws[j].type != 'L' && f.x > ws[j].x + ws[j].w - 54 && f.y > ws[j].y + ws[j].h - 54) {
      sizing = j; sizeW = sizeH = 0; grabFinger = i;
      editDrag(ws[j].x + ws[j].w, ws[j].y + ws[j].h);
    } else if (sizing < 0 && grab < 0 && (grab = widgetAt(f.x, f.y)) >= 0) { grabFinger = i; setMark(grab, 1); }
    return;
  }
  for (size_t j = 0; j < ws.size(); j++) {
    Widget &k = ws[j];
    if (k.page != page || k.type == 'L' || k.type == 'G' || (k.type == 'P' && !(touchPic(k) && k.iw))) continue;
    if (f.x < k.x || f.x >= k.x + k.w || f.y < k.y || f.y >= k.y + k.h) continue;
    if (k.type == 'P' && (f.x < k.ix || f.x >= k.ix + k.iw || f.y < k.iy || f.y >= k.iy + k.ih)) return;
    if (k.held) {                                    // ya lo lleva otro dedo: este lo afina
      if (drags(k)) { f.help = j; k.rel = true; setFine(k, true); }
      return;
    }
    if ((drags(k) || k.type == 'M') && k.tapAt && millis() - k.tapAt < TAPS_MS && abs(f.x - k.tapX) < 50 && abs(f.y - k.tapY) < 50) {
      k.tapAt = 0; k.holdUntil = millis();           // doble toque: TD pone el valor por defecto
      Usb.printf("D\t%d\n", k.id);
      return;
    }
    k.tapAt = 0;
    if (k.type == 'E') { if (k.val < 0.5f) f.w = j; return; }   // se abre al soltar; val 1 = solo lectura
    if (k.type == 'C') {
      R a, b;
      colorAreas(k, a, b);
      if (f.y < a.y - 12 || f.y > a.y + a.h + 12) return;
      k.side = f.x >= b.x - 6;
    }
    if (k.type == 'D') {                             // entre pads no hay nada
      int cols = 1, rows = 1, i = 0, n = padCount(k);
      padGrid(k, cols, rows);
      for (; i < n; i++) { R q = padRect(k, i, cols, rows); if (f.x >= q.x && f.x < q.x + q.w && f.y >= q.y && f.y < q.y + q.h) break; }
      if (i == n) return;
      k.side = i;
      if (padMenu(k)) k.val = 1u << i;
    }
    f.w = j; k.held = k.down = true; k.dirty = true;
    k.rel = k.fine || ((k.type == 'F' || k.type == 'K') && relFader);
    if (k.rel) return;                               // no cambia nada hasta que el dedo se mueve
    R r = inner(k);
    float v = 1;
    if (k.type == 'M') { readTilt(true); k.a0 = tiltA; k.b0 = tiltB; k.v0 = k.val; k.w0 = k.val2; v = k.val; }
    else if (drags(k)) { moveTo(k, f); v = k.val; }
    else if (k.type == 'T') { k.val = k.val > 0.5f ? 0 : 1; v = k.val; }
    else if (k.type == 'D') v = k.side;
    else if (k.type == 'S') {
      int n = k.opt.size();
      k.val = n ? constrain(wide(k) ? (f.x - r.x) * n / r.w : (f.y - r.y) * n / r.h, 0, n - 1) : 0;
      v = k.val;
    } else if (k.type == 'N') { k.side = f.x < k.x + k.w / 2 ? -1 : 1; v = k.side; }
    sendS(k, v, 0);
    f.sent = millis();
    return;
  }
}

void drag(int i) {
  Finger &f = fingers[i];
  f.pend = true;
  if (f.head && !f.swiped && !editing && abs(f.x - f.x0) >= SWIPE) { f.swiped = true; setPage(page + (f.x < f.x0 ? 1 : -1), true); }
  if (editing && i == grabFinger) editDrag(f.x, f.y);
  if (!f.slid && max(abs(f.x - f.x0), abs(f.y - f.y0)) >= SLIDE) { f.slid = true; f.px = f.x; f.py = f.y; }
  if (f.w >= 0 && drags(ws[f.w]) && (f.slid || !ws[f.w].rel)) moveTo(ws[f.w], f);
  f.px = f.x; f.py = f.y;
}

void flushDrag(int i) {
  Finger &f = fingers[i];
  if (!f.pend || millis() - f.sent < SEND_MS) return;
  f.pend = false; f.sent = millis();
  sendTouch(i, 1);
  if (f.w >= 0 && ((drags(ws[f.w]) && (f.slid || !ws[f.w].rel)) || ws[f.w].type == 'M')) sendS(ws[f.w], ws[f.w].val, 1);
}

void release(int i) {
  Finger &f = fingers[i];
  sendTouch(i, 0);
  f.pend = false;
  if (kb.on && f.mute) { kbRelease(i); return; }
  if (f.w >= 0 && ws[f.w].type == 'E') {
    int j = f.w;
    f.w = -1;
    if (!f.slid && !f.on) kbOpen(ws[j]);             // f.on: lo suelta un cambio de maqueta, no el dedo
    return;
  }
  if (f.head && !f.swiped && grab < 0 && sizing < 0) { int t = tabAt(f.x0, f.y0); if (t) setPage(t, true); }
  f.head = false;
  if (i == grabFinger) editEnd(true, f.x, f.y);
  if (f.help >= 0 && f.help < (int)ws.size()) setFine(ws[f.help], false);
  f.help = -1;
  if (f.w < 0) return;
  Widget &k = ws[f.w];
  if (!f.slid && millis() - f.t0 < TAP_MS) { k.tapAt = max(1UL, millis()); k.tapX = f.x; k.tapY = f.y; }
  k.held = k.down = false; k.dirty = true; k.holdUntil = millis() + (k.type == 'D' && !padMenu(k) ? 0 : HOLD_MS);
  if (f.slid || !k.rel) sendS(k, k.type == 'B' || k.type == 'N' ? 0 : k.type == 'D' ? k.side : k.val, 2);
  f.w = -1;
}

void feed(int i, int x, int y) {
  Finger &f = fingers[i];
  x = constrain(x, 0, W - 1); y = constrain(y, 0, H - 1);
  f.seen = true;
  if (!f.on) { f.on = true; f.x = f.px = f.x0 = x; f.y = f.py = f.y0 = y; f.t0 = millis(); f.slid = f.head = f.lock = f.swiped = f.mute = false; f.help = -1; press(i); }
  else if (f.x != x || f.y != y) { f.x = x; f.y = y; drag(i); }
}

void readTouch() {
  for (auto &f : fingers) f.seen = f.sim;
  for (int i = 0, n = M5.Touch.getCount(); i < n; i++) {
    auto t = M5.Touch.getDetail(i);
    if (t.isPressed() && t.id < MAXFINGER) feed(t.id, t.x, t.y);
  }
  for (int i = 0; i < MAXFINGER; i++) {
    if (fingers[i].on && !fingers[i].seen) { fingers[i].on = false; release(i); }
    if (fingers[i].on && fingers[i].w >= 0 && ws[fingers[i].w].type == 'M') {
      Widget &k = ws[fingers[i].w];
      float a = k.val, b = k.val2;
      readTilt(false); moveTilt(k);
      if (a != k.val || b != k.val2) fingers[i].pend = true;
    }
    if (fingers[i].on && fingers[i].lock && millis() - fingers[i].t0 >= LOCK_MS) {
      fingers[i].lock = false; locked = !locked; headDirty = true;
      if (locked) for (int j = 0; j < MAXFINGER; j++) if (j != i && fingers[j].on) { release(j); fingers[j].mute = true; }
    }
    if (kb.on && fingers[i].on && fingers[i].mute) kbRepeat(i);
    if (fingers[i].on) flushDrag(i);
  }
}

// ---------------------------------------------------------------- órdenes
void shot() {
  static uint8_t row[W * 3], half[W / 2 * 3];
  Usb.setTxTimeoutMs(1000);
  Usb.printf("SHOT\t%d\t%d\n", W / 2, H / 2);
  for (int y = 0; y < H; y += 2) {
    M5.Display.readRectRGB(0, y, W, 1, row);
    for (int x = 0; x < W / 2; x++) memcpy(half + x * 3, row + x * 6, 3);
    size_t done = 0;
    while (done < sizeof(half)) {
      size_t n = Usb.write(half + done, sizeof(half) - done);
      if (!n) { Usb.setTxTimeoutMs(10); return; }
      done += n;
    }
  }
  Usb.setTxTimeoutMs(10);
}

void fontDrop() {
  M5.Display.setFont(FONT);
  for (auto &f : faces) { delete f.font; f.font = nullptr; }
  free(faces[0].buf); faces[0].buf = nullptr;
  fontId = 0;
}

// Fin de la tipografía: solo se usa si ha llegado entera (id = CRC). id 0 = volver a la de serie
void fontEnd(uint32_t id, int px0, int px1) {
  uint32_t t = rxLen[0] + rxLen[1];
  if (id == 0) fontDrop();
  else if (rxBuf && rxPos == t && esp_rom_crc32_le(0, rxBuf, t) == id) {
    fontDrop();
    faces[0].buf = rxBuf; rxBuf = nullptr;
    faces[0].px = px0; faces[1].px = px1;
    bool ok = true;
    for (int i = 0; i < 2; i++) {
      if (!rxLen[i]) continue;                       // esta se queda con la de serie
      faces[i].data.set(faces[0].buf + (i ? rxLen[0] : 0), rxLen[i]);
      faces[i].font = new lgfx::VLWfont();
      ok &= faces[i].font->loadFont(&faces[i].data);
    }
    if (ok) fontId = id; else fontDrop();
  }
  free(rxBuf); rxBuf = nullptr; rxPos = 0;
  full = true;
  Usb.printf("FONT\t%lu\n", (unsigned long)fontId);
}

// ---------------------------------------------------------------- preview de imagen
// "J id x y ancho alto escala bytes crc" y detrás los bytes del JPEG tal cual. La placa contesta "JA id ok ms"; TD no manda otra hasta
// entonces. JPEG y escala + giro van por hardware (PPA), directos a la memoria de pantalla.
struct Pic { int id = 0, x = 0, y = 0, w = 0, h = 0, scale = 1; uint32_t len = 0, crc = 0, pos = 0, at = 0, t0 = 0; bool on = false; } pic;
uint8_t *picIn = nullptr, *picOut = nullptr;
size_t picInLen = 0, picOutLen = 0;
jpeg_decoder_handle_t jpegDec = nullptr;
ppa_client_handle_t ppaCli = nullptr;

bool picInit() {
  if (jpegDec && ppaCli && picIn && picOut) return true;
  jpeg_decode_engine_cfg_t ec = {}; ec.timeout_ms = 60;
  if (!jpegDec && jpeg_new_decoder_engine(&ec, &jpegDec) != ESP_OK) return false;
  jpeg_decode_memory_alloc_cfg_t mi = {}, mo = {};
  mi.buffer_direction = JPEG_DEC_ALLOC_INPUT_BUFFER; mo.buffer_direction = JPEG_DEC_ALLOC_OUTPUT_BUFFER;
  if (!picIn) picIn = (uint8_t *)jpeg_alloc_decoder_mem(PIC_MAX, &mi, &picInLen);
  if (!picOut) picOut = (uint8_t *)jpeg_alloc_decoder_mem(W * (H + 16) * 2, &mo, &picOutLen);
  ppa_client_config_t pc = {}; pc.oper_type = PPA_OPERATION_SRM; pc.max_pending_trans_num = 1;
  if (!ppaCli && ppa_register_client(&pc, &ppaCli) != ESP_OK) return false;
  return picIn && picOut;
}

// 1 = dibujada; 0 = no toca (otra página); -1 = datos rotos; -2 = no se pudo descomprimir o dibujar
int picShow() {
  if (esp_rom_crc32_le(0, picIn, pic.len) != pic.crc) return -1;
  Widget *k = nullptr;
  for (auto &q : ws) if (q.id == pic.id && q.type == 'P') k = &q;
  if (!k || k->page != page || full || k->cell || editing || kb.on) return 0;
  jpeg_decode_picture_info_t in = {};
  if (jpeg_decoder_get_info(picIn, pic.len, &in) != ESP_OK) return -2;
  uint32_t aw = (in.width + 15) & ~15u, ah = (in.height + 15) & ~15u, got = 0;
  if (aw * ah * 2 > picOutLen || !in.width || !in.height) return -2;
  if (pic.x < k->x || pic.y < k->y || pic.x + (int)in.width * pic.scale > k->x + k->w || pic.y + (int)in.height * pic.scale > k->y + k->h) return 0;
  jpeg_decode_cfg_t dc = {};
  dc.output_format = JPEG_DECODE_OUT_FORMAT_RGB565; dc.rgb_order = JPEG_DEC_RGB_ELEMENT_ORDER_BGR; dc.conv_std = JPEG_YUV_RGB_CONV_STD_BT601;
  if (jpeg_decoder_process(jpegDec, &dc, picIn, pic.len, picOut, picOutLen, &got) != ESP_OK) return -2;
  auto panel = (lgfx::Panel_DSI *)M5.Display.getPanel();
  M5.Display.display();                              // lo dibujado por el procesador, a la memoria antes de que escriba el PPA
  bool flip = M5.Display.getRotation() == 3;
  int w = in.width * pic.scale, h = in.height * pic.scale;
  ppa_srm_oper_config_t op = {};
  op.in.buffer = picOut; op.in.pic_w = aw; op.in.pic_h = ah; op.in.block_w = in.width; op.in.block_h = in.height;
  op.in.srm_cm = PPA_SRM_COLOR_MODE_RGB565;
  op.out.buffer = panel->config_detail().buffer; op.out.buffer_size = W * H * 2; op.out.pic_w = H; op.out.pic_h = W;
  op.out.block_offset_x = flip ? pic.y : H - pic.y - h; op.out.block_offset_y = flip ? W - pic.x - w : pic.x;
  op.out.srm_cm = PPA_SRM_COLOR_MODE_RGB565;
  op.rotation_angle = flip ? PPA_SRM_ROTATION_ANGLE_90 : PPA_SRM_ROTATION_ANGLE_270;
  op.scale_x = op.scale_y = pic.scale; op.mode = PPA_TRANS_MODE_BLOCKING;
  if (ppa_do_scale_rotate_mirror(ppaCli, &op) != ESP_OK) return -2;
  k->ix = pic.x; k->iy = pic.y; k->iw = w; k->ih = h;
  return 1;
}

void picEnd(int st) {
  pic.on = false;
  Usb.printf("JA\t%d\t%d\t%lu\n", pic.id, st, (unsigned long)(millis() - pic.t0));
}

uint32_t layCrc = 0;                              // suma de lo recibido entre BEGIN y END

void handle(char *s) {
  uint32_t crcBefore = layCrc;
  layCrc = esp_rom_crc32_le(layCrc, (const uint8_t *)s, strlen(s));
  layCrc = esp_rom_crc32_le(layCrc, (const uint8_t *)"\n", 1);
  std::vector<char *> a;
  for (char *p = s;;) {
    a.push_back(p);
    p = strchr(p, '\t');
    if (!p) break;
    *p++ = 0;
  }
  String c = a[0];
  size_t n = a.size();
  lastRx = millis();
  if (!linked) { linked = true; headDirty = true; }
  if (c == "PING") Usb.printf("PONG\t%ld\t%s\t%lu\t%lu\t%d\n", seq, FW_VERSION, (unsigned long)millis(), (unsigned long)fontId, M5.Imu.isEnabled());
  else if (c == "V" && n >= 3) {
    int id = atoi(a[1]);
    for (auto &k : ws)
      if (k.id == id) {
        float v = atof(a[2]);
        k.target = !isfinite(v) ? 0 : drags(k) || k.type == 'T' || k.type == 'G' ? constrain(v, 0.0f, 1.0f) : v;
        k.target2 = n > 4 ? constrain((float)atof(a[4]), 0.0f, 1.0f) : 0;
        k.target3 = n > 5 ? constrain((float)atof(a[5]), 0.0f, 1.0f) : 0;
        String t = n > 3 ? a[3] : "";
        if (k.type == 'E') { t.replace("\\n", "\n"); t.replace("\\s", "\\"); }   // salto de línea y barra invertida
        if (t != k.txt) { k.txt = t; k.dirty = true; }
        break;
      }
  } else if (c == "BEGIN" && n >= 2) { inSeq = atol(a[1]); inTitle = n > 2 ? a[2] : ""; incoming.clear(); inTabs.clear(); layCrc = 0; }
  else if (c == "GRID" && n >= 5) { int p = constrain(atoi(a[1]), 0, 9); inGrid[p].cw = atoi(a[2]); inGrid[p].ch = atoi(a[3]); inGrid[p].gap = atoi(a[4]); }
  else if (c == "TABS") { for (size_t i = 1; i < n && i <= 8; i++) inTabs.push_back(a[i]); }
  else if (c == "STYLE" && n >= 7) {
    uint32_t *to[] = {&C_BG, &C_CELL, &C_TRACK, &C_TXT, &C_DIM, &C_ACC};
    for (int i = 0; i < 6; i++) *to[i] = strtoul(a[i + 1], nullptr, 16) & 0xFFFFFF;
    radius = n > 7 ? constrain(atoi(a[7]), 0, 60) : 0;
    relFader = n > 8 && atoi(a[8]);
    if (n > 19) {
      C_LINE = strtoul(a[9], nullptr, 16) & 0xFFFFFF; C_VAL = strtoul(a[10], nullptr, 16) & 0xFFFFFF; C_EDGE = strtoul(a[11], nullptr, 16) & 0xFFFFFF;
      edgeW = constrain(atoi(a[12]), 0, 8); lineW = constrain(atoi(a[13]), 1, 10); btnLine = atoi(a[14]);
      alignL = constrain(atoi(a[15]), 0, 2); alignV = constrain(atoi(a[16]), 0, 2); hollow = atoi(a[17]);
      scale0 = constrain((float)atof(a[18]), 0.5f, 3.0f); scale1 = constrain((float)atof(a[19]), 0.5f, 3.0f);
    }
    full = true;
  } else if (c == "PAGE" && n >= 2) setPage(atoi(a[1]), false);
  else if (c == "EDIT" && n >= 2) {
    bool e = atoi(a[1]);
    if (e != editing) {
      for (int i = 0; i < MAXFINGER; i++) if (fingers[i].w >= 0 || fingers[i].help >= 0) release(i);
      editEnd(false, 0, 0);
      editing = e; full = true;
      if (e) { locked = false; kbClose(); }
    }
  } else if (c == "FB" && n >= 3) {                    // empieza una tipografía: bytes de la pequeña y de la grande
    rxLen[0] = strtoul(a[1], nullptr, 10); rxLen[1] = strtoul(a[2], nullptr, 10); rxPos = 0;
    free(rxBuf); rxBuf = nullptr;
    uint32_t t = rxLen[0] + rxLen[1];
    if (rxLen[0] < 4000000 && rxLen[1] < 4000000 && t) rxBuf = (uint8_t *)heap_caps_malloc(t, MALLOC_CAP_SPIRAM);
  } else if (c == "FD" && n >= 3) {
    size_t got = 0;
    uint32_t t = rxLen[0] + rxLen[1];
    if (rxBuf && strtoul(a[1], nullptr, 10) == rxPos &&
        !mbedtls_base64_decode(rxBuf + rxPos, t - rxPos, &got, (const uint8_t *)a[2], strlen(a[2]))) rxPos += got;
  } else if (c == "FQ") Usb.printf("FA\t%lu\t%s\n", (unsigned long)rxPos, n > 1 ? a[1] : "0");   // hasta dónde ha llegado bien
  else if (c == "FE" && n >= 4) fontEnd(strtoul(a[1], nullptr, 10), atoi(a[2]), atoi(a[3]));
  else if (c == "W" && n >= 10 && incoming.size() < 200) {
    Widget k;
    k.id = atoi(a[1]); k.type = a[2][0];
    k.page = atoi(a[3]);
    k.x = constrain(atoi(a[4]), 0, W - 100); k.y = constrain(atoi(a[5]), 0, H - 30);
    k.w = constrain(atoi(a[6]), 100, W - k.x);
    k.h = constrain(atoi(a[7]), k.type == 'L' ? 24 : 80, max(k.type == 'L' ? 24 : 80, H - k.y));
    k.col = strtoul(a[8], nullptr, 16) & 0xFFFFFF; k.label = a[9];
    for (size_t i = 10; i < n && k.opt.size() < 25; i++) k.opt.push_back(a[i]);
    incoming.push_back(k);
  } else if (c == "END" && n > 1 && strtoul(a[1], nullptr, 10) != crcBefore) {
    incoming.clear();                              // ha llegado rota: se descarta y TD la repite
    Usb.printf("LAYOUT\t%ld\t-1\n", seq);
  } else if (c == "END") {
    editEnd(false, 0, 0);
    for (int i = 0; i < MAXFINGER; i++)              // lo que se estaba tocando se suelta antes de cambiar
      if (fingers[i].w >= 0 || fingers[i].help >= 0) release(i);
    for (auto &k : incoming)                         // conserva el valor de los que siguen: sin parpadeo a cero
      for (auto &o : ws)
        if (o.type == k.type && o.label == k.label) {
          k.val = k.target = o.target; k.val2 = k.target2 = o.target2; k.val3 = k.target3 = o.target3; k.txt = o.txt;
        }
    for (int i = 0; i < 10; i++) grid[i] = inGrid[i];
    if (kb.on) {                                     // el control que se escribía ya no está: se cierra
      bool there = false;
      for (auto &k : incoming) there |= k.id == kb.id && k.type == 'E' && k.label == kb.label;
      if (!there) kbClose();
    }
    ws.swap(incoming); incoming.clear();
    seq = inSeq; title = inTitle; tabs = inTabs; full = true;
    setPage(page, false);
    Usb.printf("LAYOUT\t%ld\t%d\n", seq, (int)ws.size());
  } else if (c == "BRI" && n >= 2) M5.Display.setBrightness(constrain(atoi(a[1]), 5, 255));
  else if (c == "ROT" && n >= 2) {
    int r = atoi(a[1]) == 3 ? 3 : 1;
    if (r != M5.Display.getRotation()) { M5.Display.setRotation(r); full = true; }
  } else if (c == "SIM" && n >= 5) {
    int i = constrain(atoi(a[1]), 0, MAXFINGER - 1);
    if (atoi(a[4])) { fingers[i].sim = true; feed(i, atoi(a[2]), atoi(a[3])); }
    else fingers[i].sim = false;
  } else if (c == "TILT") {                            // pruebas: TILT a b simula ángulos; TILT solo, los lee
    simTilt = n > 2;
    if (simTilt) { simA = atof(a[1]); simB = atof(a[2]); }
    if (n != 2) readTilt(true);                      // TILT x: la lectura filtrada, tal como va
    Usb.printf("TILT\t%.2f\t%.2f\t%.3f\t%.3f\t%.3f\n", tiltA, tiltB, gv[0], gv[1], gv[2]);
  } else if (c == "J" && n >= 9) {
    pic.id = atoi(a[1]); pic.x = atoi(a[2]); pic.y = atoi(a[3]); pic.w = atoi(a[4]); pic.h = atoi(a[5]);
    pic.scale = constrain(atoi(a[6]), 1, 8); pic.len = strtoul(a[7], nullptr, 10); pic.crc = strtoul(a[8], nullptr, 10);
    pic.pos = 0; pic.t0 = pic.at = millis();
    if (picInit() && pic.len && pic.len <= PIC_MAX) pic.on = true; else picEnd(-2);
  } else if (c == "SHOT") { draw(); shot(); }
}

void readSerial() {
  int budget = 32768;
  while (budget-- > 0 && Usb.available()) {
    if (pic.on) {                                    // bytes del JPEG, sin mirar qué son
      size_t got = Usb.read(picIn + pic.pos, min((uint32_t)4096, pic.len - pic.pos));
      pic.pos += got; pic.at = millis(); budget -= got;
      if (pic.pos >= pic.len) { lastRx = millis(); picEnd(picShow()); }
      continue;
    }
    char c = Usb.read();
    if (c == '\n' || c == '\r') {
      if (!overflow && len) { line[len] = 0; handle(line); }
      len = 0; overflow = false;
    } else if (len < sizeof(line) - 1) line[len++] = c;
    else overflow = true;
  }
  if (pic.on && millis() - pic.at > 200) picEnd(-1);  // se cortó a medias
  if (linked && millis() - lastRx > LINK_MS) { linked = false; headDirty = true; }
}

void setup() {
  Usb.begin();
  auto cfg = M5.config();
  cfg.serial_baudrate = 0;                         // el puerto ya está abierto con nuestros búferes
  M5.begin(cfg);
  M5.Display.setRotation(1);
  M5.Display.setBrightness(180);
}

void loop() {
  M5.update();
  readSerial();
  readTouch();
  draw();
}
