/* Documentación l1vmet3s.av: idioma, índice, panel, red y demos. Sin dependencias ni fetch: abre desde el disco. */
(function () {
'use strict';
const $ = (s, r) => (r || document).querySelector(s), $$ = (s, r) => Array.from((r || document).querySelectorAll(s));
const esc = s => String(s).replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
const html = document.documentElement;
const norm = s => s.toLowerCase().normalize('NFD').replace(/[̀-ͯ]/g, '');
let lang = 'ca';
const onLang = [];
const T = (ca, es, en) => ({ ca, es, en }[lang]);

/* idioma: ?l=, lo último elegido, el del navegador, catalán */
function setLang(l, save) {
  lang = l; html.lang = l;
  $$('.langs button').forEach(b => b.setAttribute('aria-pressed', b.dataset.lang === l));
  $$('[data-ph-ca]').forEach(i => { i.placeholder = i.getAttribute('data-ph-' + l); });
  if (save) try { localStorage.setItem('l1v-lang', l); } catch (e) {}
  onLang.forEach(f => f());
}
let first = new URLSearchParams(location.search).get('l');
if (!first) try { first = localStorage.getItem('l1v-lang'); } catch (e) {}
if (!first) first = (navigator.language || 'ca').slice(0, 2);
$$('.langs button').forEach(b => b.addEventListener('click', () => setLang(b.dataset.lang, true)));

/* índice de módulos */
const mods = $$('#mods .mod');
if (mods.length) {
  const q = $('#q'), cnt = $('#cnt'); let fam = '';
  const run = () => {
    const w = norm(q.value).split(/\s+/).filter(Boolean); let n = 0;
    mods.forEach(m => { const ok = (!fam || m.dataset.cat === fam) && w.every(x => m.dataset.s.includes(x)); m.hidden = !ok; n += ok; });
    cnt.textContent = n + ' / ' + mods.length; $('#none').hidden = n > 0;
    $$('.fams button').forEach(b => b.setAttribute('aria-pressed', b.dataset.fam === fam));
  };
  q.addEventListener('input', run);
  $$('.fams button').forEach(b => b.addEventListener('click', () => { fam = b.dataset.fam; run(); }));
  $$('[data-go]').forEach(b => b.addEventListener('click', () => { fam = b.dataset.go; q.value = ''; run(); $('#moduls').scrollIntoView(); }));
  const h = /fam=(\w+)/.exec(location.search); if (h) fam = h[1];
  run();
}
/* notas del taller */
if ($('#tips')) {
  const q = $('#tq'), tips = $$('.tip-i').map(e => [e, norm(e.textContent)]), groups = $$('#tips details');
  q.addEventListener('input', () => {
    const w = norm(q.value).split(/\s+/).filter(Boolean); let n = 0;
    tips.forEach(([e, t]) => { const ok = w.every(x => t.includes(x)); e.hidden = !ok; e.style.display = ok ? '' : 'none'; n += ok; });
    groups.forEach(g => { const any = $$('.tip-i', g).some(e => !e.hidden); g.hidden = !any; g.open = w.length > 0 && any; });
    $('#tcnt').textContent = w.length ? String(n) : '';
  });
  if (location.hash.startsWith('#n')) { const e = $(location.hash); if (e) { e.closest('details').open = true; e.scrollIntoView(); } }
}

/* carril de profundidad */
const rail = $$('.rail a');
if (rail.length) {
  const secs = rail.map(a => $(a.getAttribute('href')));
  let was = -1; const upd = () => {
    let k = 0; secs.forEach((s, i) => { if (s.getBoundingClientRect().top < innerHeight * .4) k = i; });
    rail.forEach((a, i) => { a.classList.toggle('on', i === k); a.classList.toggle('past', i < k); });
    if (k !== was) { was = k; const o = rail[k].closest('ol'); if (o.scrollWidth > o.clientWidth) o.scrollLeft = rail[k].offsetLeft - o.offsetLeft - 8; }
  };
  addEventListener('scroll', upd, { passive: true }); addEventListener('resize', upd); upd();
}

/* coloreado ligero del código, al abrirlo */
const KW = { python: /\b(def|return|if|elif|else|for|while|in|not|and|or|import|from|as|try|except|finally|with|lambda|class|None|True|False|pass|break|continue|global|yield|is)\b/g,
  glsl: /\b(uniform|in|out|void|float|int|uint|bool|vec[234]|ivec[234]|uvec[234]|mat[234]|sampler2D|if|else|for|while|return|const|layout|struct|break|continue|discard|shared|flat)\b/g };
function paint(code, lg) {
  const re = lg === 'glsl' ? /(\/\*[\s\S]*?\*\/|\/\/[^\n]*)/ : /(#[^\n]*)/;
  const strs = lg === 'glsl' ? null : /('''[\s\S]*?'''|"""[\s\S]*?"""|'(?:[^'\\\n]|\\.)*'|"(?:[^"\\\n]|\\.)*")/;
  const kw = t => esc(t).replace(KW[lg] || /$^/g, '<span class="k">$&</span>');
  const full = new RegExp((strs ? strs.source + '|' : '($^)|') + re.source, 'g');
  let out = '', i = 0, m;
  while ((m = full.exec(code))) {
    out += kw(code.slice(i, m.index)) + '<span class="' + (m[1] ? 's' : 'c') + '">' + esc(m[0]) + '</span>'; i = m.index + m[0].length;
    if (!m[0].length) full.lastIndex++;
  }
  return out + kw(code.slice(i));
}
$$('details.src').forEach(d => d.addEventListener('toggle', () => {
  const p = $('pre', d); if (!d.open || p.dataset.ok) return; p.dataset.ok = 1; p.innerHTML = paint(p.textContent, p.dataset.lang);
}));

/* datos del módulo */
const dj = $('#mod-data');

function fmt(v) { return typeof v === 'number' ? (Number.isInteger(v) ? String(v) : String(+v.toFixed(4))) : v === true ? 'On' : v === false ? 'Off' : v === '' || v == null ? '' : String(v); }
/* une los componentes de un tuplet (Colorr, Colorg…) en una fila */
function rows(pg) {
  const out = [];
  pg.pars.forEach(p => { const l = out[out.length - 1]; if (l && l.t === p.t && l.s === p.s && p.t !== p.n) l.parts.push(p); else out.push(Object.assign({ parts: [p] }, p)); });
  return out;
}
function panel(D) {
  const root = $('#panel'); if (!root) return;
  let pi = 0, ri = 0;
  const pages = D.pages.map(p => ({ page: p.page, rows: rows(p) }));
  function field(r) {
    const p = r.parts[0], d = p.d;
    if (r.s === 'RGBA') { const c = r.parts.map(x => x.d || 0), h = i => Math.round(Math.max(0, Math.min(1, c[i] || 0)) * 255); return '<div class="sw" style="background:rgb(' + h(0) + ',' + h(1) + ',' + h(2) + ')"></div>'; }
    if (r.s === 'Toggle') return '<div class="tog' + (d ? ' on' : '') + '">' + (d ? '×' : '') + '</div>';
    if (r.s === 'Pulse' || r.s === 'Momentary') return '<span class="pulse">Pulse</span>';
    if (r.s === 'Menu' || r.s === 'StrMenu') { const i = (p.mn || []).indexOf(d); return '<div class="fld menu">' + esc(i >= 0 ? p.m[i] : fmt(d)) + '</div>'; }
    if (r.s === 'Float' || r.s === 'Int') {
      if (r.parts.length > 1) return '<div style="display:flex;gap:4px">' + r.parts.map(x => '<div class="fld" style="flex:1">' + fmt(x.d) + '</div>').join('') + '</div>';
      const g = p.r || [0, 1], k = Math.max(0, Math.min(1, (d - g[0]) / ((g[1] - g[0]) || 1)));
      return '<div class="num"><div class="fld' + (p.ro ? ' ro' : '') + '">' + fmt(d) + '</div><div class="bar"><i style="width:' + (k * 100).toFixed(1) + '%"></i></div></div>';
    }
    return '<div class="fld' + (p.ro ? ' ro' : '') + '">' + (esc(fmt(d)) || '&nbsp;') + '</div>';
  }
  function draw() {
    const pg = pages[pi], r = pg.rows[ri], p = r.parts[0];
    const sc = $('.td-page', root) ? $('.td-page', root).scrollTop : 0, tx = $('.td-tabs', root) ? $('.td-tabs', root).scrollLeft : 0;
    const names = r.parts.map(x => x.n).join(' · ');
    const note = D.notes[p.n] || D.notes[r.t] || '';
    let dl = '';
    const add = (k, v) => { if (v !== '' && v != null) dl += '<dt>' + k + '</dt><dd>' + v + '</dd>'; };
    add(T('Nom', 'Nombre', 'Name'), esc(names));
    add(T('Tipus', 'Tipo', 'Type'), esc(r.s) + (p.ro ? ' · ' + T('només lectura', 'solo lectura', 'read only') : ''));
    if (r.s !== 'Pulse' && r.s !== 'Momentary' && r.s !== 'Sequence' && !p.m) add(T('Per defecte', 'Por defecto', 'Default'), esc(r.parts.map(x => fmt(x.d)).join(' · ')));
    if (p.r && !p.m) add(T('Rang', 'Rango', 'Range'), fmt(p.r[0]) + ' – ' + fmt(p.r[1]));
    let opts = '';
    if (p.m && p.m.length) opts = '<div class="opts">' + p.m.slice(0, 60).map((m, i) => '<span' + (p.mn[i] === p.d ? ' class="def"' : '') + ' title="' + esc(p.mn[i]) + '">' + esc(m) + '</span>').join('') + '</div>';
    root.innerHTML = '<div class="td-win"><div class="td-title"><span>' + esc(D.name) + '</span><span>' + esc(D.ver) + '</span></div><div class="td-tabs" role="tablist">' +
      pages.map((x, i) => '<button role="tab" aria-selected="' + (i === pi) + '" data-p="' + i + '">' + esc(x.page) + '</button>').join('') + '</div><div class="td-page">' +
      pg.rows.map((x, i) => '<button class="prow' + (x.parts[0].ro ? ' ro' : '') + (x.blk ? ' blk' : '') + '" aria-pressed="' + (i === ri) + '" data-r="' + i + '"><span class="lbl">' + esc(x.l) + '</span><span class="w">' + field(x) + '</span></button>').join('') +
      '</div></div><aside class="info" aria-live="polite"><h3>' + esc(r.l) + '</h3>' +
      (note ? '<p class="desc" lang="es">' + note + '</p>' : '') + opts + '<dl>' + dl + '</dl>' +
      '<pre class="code">op(<span class="s">\'' + esc(D.name) + '\'</span>).par.' + esc(p.n) + (r.s === 'Pulse' || r.s === 'Momentary' ? '.pulse()' : '') + '</pre></aside>';
    $('.td-page', root).scrollTop = sc; $('.td-tabs', root).scrollLeft = tx;
    $$('[data-p]', root).forEach(b => b.onclick = () => { pi = +b.dataset.p; ri = 0; draw(); $('.td-page', root).scrollTop = 0; });
    $$('[data-r]', root).forEach(b => b.onclick = () => { ri = +b.dataset.r; draw(); const f = $('[data-r="' + ri + '"]', root); f.focus({ preventScroll: true }); });
  }
  onLang.push(draw); draw();
}

const FC = { TOP: '#a77bff', CHOP: '#4fd46a', DAT: '#b8b8b0', SOP: '#5fa8ff', MAT: '#e8d25a', COMP: '#9a9a94', POP: '#5fd7ff' };
function net(D) {
  const box = $('#net'), info = $('#netinfo'); if (!box) return;
  let shared = false, sel = null, zoom = 0;
  const all = {}; D.net.forEach(n => { all[n.n] = n; });
  const isSh = n => /^am_|^audiomod|^libclock|^hit$|^beat_lib/.test(n.n);
  const hasSh = D.net.some(isSh);
  function draw() {
    const N = D.net.filter(n => !n.dk && (shared || !isSh(n)));
    const vis = new Set(N.map(n => n.n));
    let x0 = 1e9, y0 = 1e9, x1 = -1e9, y1 = -1e9;
    N.forEach(n => { x0 = Math.min(x0, n.x); x1 = Math.max(x1, n.x + n.w); y0 = Math.min(y0, n.y); y1 = Math.max(y1, n.y + n.h); });
    const P = 46, W = x1 - x0 + P * 2, H = y1 - y0 + P * 2, X = n => n.x - x0 + P, Y = n => y1 - n.y - n.h + P;
    const fit = Math.min(1, (box.clientWidth - 4) / W), sc = zoom ? zoom : Math.max(fit, .68);
    const from = sel && all[sel]; let links = '', nodes = '';
    const nb = new Set();
    N.forEach(n => (n.i || []).forEach((s, k) => {
      const a = all[s]; if (!a || !vis.has(s)) return;
      const on = sel && (s === sel || n.n === sel); if (on) nb.add(s === sel ? n.n : s);
      const ax = X(a) + a.w, ay = Y(a) + a.h / 2, bx = X(n), by = Y(n) + n.h * (k + 1) / (n.i.length + 1), dx = Math.max(24, Math.abs(bx - ax) * .45);
      links += '<path class="lk' + (on ? ' on' : '') + '" d="M' + ax + ' ' + ay + 'C' + (ax + dx) + ' ' + ay + ' ' + (bx - dx) + ' ' + by + ' ' + bx + ' ' + by + '"/>';
    }));
    N.forEach(n => (n.rf || []).forEach(s => {
      const a = all[s]; if (!a || !vis.has(s) || !sel || (s !== sel && n.n !== sel)) return; nb.add(s === sel ? n.n : s);
      links += '<path class="lk rf on" d="M' + (X(a) + a.w / 2) + ' ' + (Y(a) + a.h / 2) + 'L' + (X(n) + n.w / 2) + ' ' + (Y(n) + n.h / 2) + '"/>';
    }));
    N.forEach(n => {
      const nm = n.n.length > 13 ? n.n.slice(0, 12) + '…' : n.n;
      nodes += '<g class="nd' + (n.n === sel ? ' sel' : nb.has(n.n) ? ' nb' : '') + '" style="--f:' + (FC[n.f] || '#999') + '" tabindex="0" role="button" aria-label="' + esc(n.n) + '" data-n="' + esc(n.n) + '" transform="translate(' + X(n) + ' ' + Y(n) + ')"><rect class="b" width="' + n.w + '" height="' + n.h + '"/><rect class="fam" width="' + n.w + '" height="7"/><text x="10" y="' + (n.h / 2 + 6) + '">' + esc(nm) + '</text><text class="ty" x="10" y="' + (n.h / 2 + 27) + '">' + esc(n.ty.replace(/(TOP|CHOP|DAT|MAT|COMP|SOP)$/, '')) + '</text></g>';
    });
    const sl = box.scrollLeft, st = box.scrollTop;
    box.innerHTML = '<svg width="' + Math.round(W * sc) + '" height="' + Math.round(H * sc) + '" viewBox="0 0 ' + W + ' ' + H + '">' + links + nodes + '</svg>';
    box.scrollLeft = sl; box.scrollTop = st;
    $$('.nd', box).forEach(g => { const f = () => { sel = g.dataset.n === sel ? null : g.dataset.n; draw(); }; g.onclick = f; g.onkeydown = e => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); f(); } }; });
    const bar = $('#netbar');
    bar.innerHTML = '<span>' + N.length + ' ' + T('operadors', 'operadores', 'operators') + '</span>' +
      Object.keys(FC).filter(f => N.some(n => n.f === f)).map(f => '<span><i style="display:inline-block;width:10px;height:10px;background:' + FC[f] + '"></i> ' + f + '</span>').join('') +
      (hasSh ? '<button aria-pressed="' + shared + '" data-sh>' + T('Rellotge i àudio comuns', 'Reloj y audio comunes', 'Shared clock and audio') + '</button>' : '') +
      '<button data-z="-">−</button><button data-z="+">+</button>';
    const sh = $('[data-sh]', bar); if (sh) sh.onclick = () => { shared = !shared; draw(); };
    $$('[data-z]', bar).forEach(b => b.onclick = () => { zoom = Math.max(.2, Math.min(1.4, sc * (b.dataset.z === '+' ? 1.3 : 1 / 1.3))); draw(); });
    if (!from) { info.innerHTML = '<h3>' + T('Prem un operador', 'Pulsa un operador', 'Press an operator') + '</h3><p class="desc">' + T('Els cables són el recorregut del senyal. En prémer un operador veuràs què fa, qui el llegeix i les seves expressions reals.', 'Los cables son el recorrido de la señal. Al pulsar un operador verás qué hace, quién lo lee y sus expresiones reales.', 'Cables are the signal\'s path. Press an operator to see what it does, who reads it and its real expressions.') + '</p>'; return; }
    const t = D.types[from.ty], outs = D.net.filter(n => (n.i || []).includes(sel)).map(n => n.n), refs = D.net.filter(n => (n.rf || []).includes(sel)).map(n => n.n);
    let dl = '<dt>' + T('Tipus', 'Tipo', 'Type') + '</dt><dd>' + esc(from.ty) + '</dd>';
    const L = (k, a) => { if (a && a.length) dl += '<dt>' + k + '</dt><dd>' + a.map(x => all[x] ? '<a href="#net" data-j="' + esc(x) + '">' + esc(x) + '</a>' : esc(x)).join(', ') + '</dd>'; };
    L(T('Entra', 'Entra', 'In'), from.i); L(T('Surt cap a', 'Sale hacia', 'Out to'), outs); L(T('Llegeix', 'Lee', 'Reads'), from.rf); L(T('El llegeixen', 'Lo leen', 'Read by'), refs);
    const ex = (from.e || []).filter(e => !/^(autoexportroot|rate|autoexport)/.test(e[0]));
    info.innerHTML = '<h3>' + esc(sel) + '</h3>' + (t ? '<p class="desc">' + esc(t[{ ca: 0, es: 1, en: 2 }[lang]]) + '</p>' : '') + '<dl>' + dl + '</dl>' +
      (ex.length ? '<div class="ex">' + ex.map(e => '<div><span>' + esc(e[0]) + '</span><code>' + esc(e[1]) + '</code></div>').join('') + '</div>' : '') +
      ($('#src-' + CSS.escape(sel)) ? '<p><a href="#src-' + esc(sel) + '" data-src>' + T('Veure el codi', 'Ver el código', 'See the code') + '</a></p>' : '');
    $$('[data-j]', info).forEach(a => a.onclick = e => { e.preventDefault(); const n = all[a.dataset.j]; if (isSh(n)) shared = true; sel = a.dataset.j; draw(); });
    const s = $('[data-src]', info); if (s) s.onclick = () => { $('#src-' + CSS.escape(sel)).open = true; };
  }
  onLang.push(draw); draw();
}

/* ---- demos de "ideas comunes" ---- */
const FLU = '#dcff2e', PINK = '#ff5cf4', CYAN = '#2ef2ff', ORG = '#ff9a2e', INK = '#f6f6f0', DIM = '#3a3a36';
const still = matchMedia('(prefers-reduced-motion: reduce)').matches;
const hash = (a, b) => { let h = (a * 374761393 + b * 668265263) | 0; h = Math.imul(h ^ (h >>> 13), 1274126177); return ((h ^ (h >>> 16)) >>> 0) / 4294967296; };
const TOYS = {
  clock(g, W, H, v, t, S, dt) {
    S.b = (S.b || 0) + dt * v.bpm / 60; const ev = [1, 4, 16], col = [FLU, CYAN, PINK], off = [0, .37, .81];
    ev.forEach((e, k) => {
      const y = 26 + k * 74, b = S.b + (v.own ? off[k] * e : 0), ph = (b % e) / e;
      g.fillStyle = DIM; g.fillRect(120, y, W - 130, 40); g.fillStyle = col[k]; g.fillRect(120, y, (W - 130) * ph, 40);
      g.globalAlpha = Math.pow(1 - Math.min(1, (b % e) * 1.6), 2); g.fillRect(10, y, 40, 40); g.globalAlpha = 1; g.strokeStyle = col[k]; g.strokeRect(10.5, y + .5, 39, 39);
      g.fillStyle = INK; g.font = '600 15px Datatype, monospace'; g.fillText('/ ' + e, 62, y + 26);
    });
  },
  mod(g, W, H, v, t, S) {
    const raw = Math.pow(1 - (t * 2 % 1), 3) * .85 + .12 * Math.abs(Math.sin(t * 7)) * hash(Math.floor(t * 12), 3);
    S.l = (S.l || 0) * v.sm + raw * (1 - v.sm); (S.h = S.h || []).push([raw, S.l]); if (S.h.length > 300) S.h.shift();
    const out = v.min + (v.max - v.min) * S.l, X = i => 10 + i, Y = q => H - 20 - q * (H - 40);
    g.strokeStyle = DIM; g.setLineDash([4, 4]); [v.min, v.max].forEach(q => { g.beginPath(); g.moveTo(10, Y(q)); g.lineTo(320, Y(q)); g.stroke(); }); g.setLineDash([]);
    [[0, '#77776e'], [1, CYAN]].forEach(([k, c]) => { g.strokeStyle = c; g.beginPath(); S.h.forEach((p, i) => g.lineTo(X(i), Y(p[k]))); g.stroke(); });
    g.strokeStyle = FLU; g.lineWidth = 2; g.beginPath(); S.h.forEach((p, i) => g.lineTo(X(i), Y(v.min + (v.max - v.min) * p[1]))); g.stroke(); g.lineWidth = 1;
    g.fillStyle = FLU; g.beginPath(); g.arc(445, H / 2, 10 + out * 100, 0, 7); g.fill();
  },
  alpha(g, W, H, v) {
    const img = g.createImageData(W, H), d = img.data;
    for (let y = 0; y < H; y++) for (let x = 0; x < W; x++) {
      const half = W / 2, r = x < half, cx = r ? half / 2 : half * 1.5, q = Math.hypot(x - cx, y - H / 2), a = Math.max(0, Math.min(1, (78 - q) / v.soft + .5));
      const bg = [40, 60, 255], c = [255, 92, 244];
      for (let k = 0; k < 3; k++) d[(y * W + x) * 4 + k] = r ? c[k] * a + bg[k] * (1 - a) : (a > 0 ? Math.min(255, c[k] + bg[k] * (1 - a)) : bg[k]);
      d[(y * W + x) * 4 + 3] = 255;
    }
    g.putImageData(img, 0, 0);
    g.fillStyle = INK; g.font = '600 14px Datatype, monospace'; g.fillText(T('premultiplicat', 'premultiplicado', 'premultiplied'), 12, 24); g.fillText(T('sense premultiplicar', 'sin premultiplicar', 'not premultiplied'), W / 2 + 12, 24);
  },
  tex(g, W, H, v, t) {
    const n = 10, c = 22;
    for (let j = 0; j < n; j++) for (let i = 0; i < n; i++) {
      const a = hash(i, j) * 6.28 + t * .4, r = .25 + .7 * hash(j, i + 50), x = .5 + .5 * r * Math.cos(a), y = .5 + .5 * r * Math.sin(a), z = hash(i + 9, j + 7);
      g.fillStyle = 'rgb(' + (x * 255 | 0) + ',' + (y * 255 | 0) + ',' + (z * 255 | 0) + ')'; g.fillRect(14 + i * c, 15 + j * c, c - 1, c - 1);
      g.fillStyle = FLU; g.beginPath(); g.arc(300 + x * 240, 20 + y * 210, 1.5 + z * 6, 0, 7); g.fill();
    }
  },
  sdf(g, W, H, v, t) {
    const img = g.createImageData(W, H), d = img.data, cx = W / 2 - 90 + Math.sin(t) * 20, c2 = W / 2 + 90 - Math.sin(t) * 20, b = v.r * .8;
    for (let y = 0; y < H; y++) for (let x = 0; x < W; x++) {
      const d1 = Math.hypot(x - cx, y - H / 2) - v.r, qx = Math.abs(x - c2) - b, qy = Math.abs(y - H / 2) - b, d2 = Math.hypot(Math.max(qx, 0), Math.max(qy, 0)) + Math.min(Math.max(qx, qy), 0);
      let q = Math.min(d1, d2); const e = v.w > 0 ? Math.abs(q) - v.w / 2 : q, a = Math.max(0, Math.min(1, .5 - e));
      let R = 6, G = 6, B = 6; if (v.field) { const s = .5 + .5 * Math.cos(q * .35), k = Math.exp(-Math.abs(q) * .012) * s; if (q < 0) { R = 60 * k; G = 130 * k; B = 160 * k; } else { R = 150 * k; G = 60 * k; B = 140 * k; } }
      const i = (y * W + x) * 4; d[i] = R + (220 - R) * a; d[i + 1] = G + (255 - G) * a; d[i + 2] = B + (46 - B) * a; d[i + 3] = 255;
    }
    g.putImageData(img, 0, 0);
  },
  hash(g, W, H, v) {
    const c = 31; for (let j = 0; j < 8; j++) for (let i = 0; i < 18; i++) {
      const h = hash(i + v.seed * 101, j + v.seed * 37), k = hash(j + v.seed * 11, i + v.seed * 71); g.fillStyle = h < .35 ? DIM : h < .7 ? INK : h < .9 ? FLU : PINK;
      const s = (c - 3) * (.35 + .65 * k); g.fillRect(1 + i * c + (c - s) / 2, 1 + j * c + (c - s) / 2, s, s);
    }
  },
  trail(g, W, H, v, t, S, dt) {
    if (!S.c) { S.c = document.createElement('canvas'); S.c.width = W; S.c.height = H; }
    const q = S.c.getContext('2d'); q.globalCompositeOperation = 'source-over'; q.fillStyle = 'rgba(6,6,6,' + (1 - v.keep) + ')'; q.fillRect(0, 0, W, H);
    for (let k = 0; k < 3; k++) { q.fillStyle = [FLU, CYAN, PINK][k]; const a = t * (1.3 + k * .4) + k * 2; q.beginPath(); q.arc(W / 2 + Math.cos(a) * (W * .38 - k * 40), H / 2 + Math.sin(a * 1.7) * 85, 13, 0, 7); q.fill(); }
    g.drawImage(S.c, 0, 0);
  },
  liquid(g, W, H, v, t, S, dt) {
    S.cut = S.cut || {}; const step = Math.floor(t / 1.1); const C = [INK, FLU, '#1d1d1b', CYAN, DIM, PINK];
    const go = (x, y, w, h, n, id) => {
      if (n < 2) { g.fillStyle = C[Math.floor(hash(id, 5) * C.length)]; g.fillRect(x + 1.5, y + 1.5, Math.max(0, w - 3), Math.max(0, h - 3)); return; }
      const s = S.cut[id] = S.cut[id] || { p: .5, v: 0 }, tg = .22 + .56 * hash(id, step), k = 60, c = 2 * Math.sqrt(k) * (1 - v.el);
      s.v += ((tg - s.p) * k - s.v * c) * dt; s.p = Math.max(.08, Math.min(.92, s.p + s.v * dt));
      const a = Math.ceil(n / 2), ver = hash(id, 99) < .5 ? w > h * .6 : w > h * 1.6;
      if (ver) { go(x, y, w * s.p, h, a, id * 2); go(x + w * s.p, y, w * (1 - s.p), h, n - a, id * 2 + 1); } else { go(x, y, w, h * s.p, a, id * 2); go(x, y + h * s.p, w, h * (1 - s.p), n - a, id * 2 + 1); }
    };
    go(4, 4, W - 8, H - 8, v.n, 1);
  }
};
const LIVE = { clock: 1, mod: 1, tex: 1, sdf: 1, trail: 1, liquid: 1 };
$$('.toy').forEach(el => {
  const c = $('canvas', el), g = c.getContext('2d'), f = TOYS[el.dataset.toy], S = {}, v = {}; let vis = false, last = 0, t = 0;
  const read = () => $$('[data-k]', el).forEach(i => { v[i.dataset.k] = i.type === 'checkbox' ? i.checked : +i.value; const o = i.parentElement.querySelector('output'); if (o) o.textContent = i.value; });
  const one = dt => { t += dt; g.fillStyle = '#060606'; g.fillRect(0, 0, c.width, c.height); f(g, c.width, c.height, v, t, S, dt); };
  const loop = n => { if (!vis) return; const dt = Math.min(.05, (n - last) / 1000 || .016); last = n; one(dt); requestAnimationFrame(loop); };
  el.addEventListener('input', () => { read(); if (!LIVE[el.dataset.toy] || still) one(.016); });
  read(); for (let i = 0; i < 40; i++) if (LIVE[el.dataset.toy]) one(.03); if (!LIVE[el.dataset.toy]) one(0);
  onLang.push(() => one(0));
  if (LIVE[el.dataset.toy] && !still) new IntersectionObserver(e => { const was = vis; vis = e[0].isIntersecting; if (vis && !was) { last = performance.now(); requestAnimationFrame(loop); } }).observe(c);
});
if (dj) { const D = JSON.parse(dj.textContent); panel(D); net(D); }
setLang(['ca', 'es', 'en'].includes(first) ? first : 'ca', false);
})();
