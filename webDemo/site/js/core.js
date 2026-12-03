/* Kern der Web-Demo: Namensraum, Bausteine für Elemente, Theme, Tooltips,
   Reiter, Laden der Projektdaten und der Rahmen der App (Menüs, Reiterleiste). */
"use strict";

const DEMO = {
  data: null,              // data/index.js
  projects: {},            // id -> Daten aus data/projects/<id>.js
  waiting: {},             // id -> Rückrufe, bis die Datei geladen ist
  themeListeners: [],
  version: "ifcMapping 1.0.0",
  stand: "Stand 11.12.2026 · David Herren",
  repo: "https://github.com/herdav/inventorFdkMapping",
};

// ── Elemente ─────────────────────────────────────────────────────────────────

/** Ein Element: h("div.card.active", {onclick}, kinder...).  Text wird escaped. */
function h(spec, attrs, ...children) {
  const [tag, ...classes] = spec.split(".");
  const el = document.createElement(tag || "div");
  if (classes.length) el.className = classes.join(" ");
  if (attrs && (typeof attrs !== "object" || attrs instanceof Node || Array.isArray(attrs))) {
    children.unshift(attrs);
    attrs = null;
  }
  for (const [k, v] of Object.entries(attrs || {})) {
    if (v === null || v === undefined || v === false) continue;
    if (k.startsWith("on")) el.addEventListener(k.slice(2), v);
    else if (k === "style" && typeof v === "object") Object.assign(el.style, v);
    else if (k === "html") el.innerHTML = v;
    else if (k === "tip") el.dataset.tip = v;
    else if (k === "tiphtml") el.dataset.tiphtml = v;
    else if (k === "class") el.className += " " + v;
    else el.setAttribute(k, v === true ? "" : v);
  }
  append(el, children);
  return el;
}

function append(el, children) {
  for (const c of children.flat(Infinity)) {
    if (c === null || c === undefined || c === false) continue;
    el.appendChild(c instanceof Node ? c : document.createTextNode(String(c)));
  }
  return el;
}

function svg(tag, attrs, ...children) {
  const el = document.createElementNS("http://www.w3.org/2000/svg", tag);
  for (const [k, v] of Object.entries(attrs || {})) {
    if (v === null || v === undefined) continue;
    if (k.startsWith("on")) el.addEventListener(k.slice(2), v);
    else el.setAttribute(k, v);
  }
  for (const c of children.flat()) if (c) el.appendChild(c instanceof Node ? c : document.createTextNode(String(c)));
  return el;
}

function esc(text) {
  return String(text ?? "").replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
}

/** S_2 vor S_10, wie common.graph.natural. */
function natural(a, b) {
  const split = s => String(s).match(/\d+|\D/g) || [];
  const x = split(a), y = split(b);
  for (let i = 0; i < Math.min(x.length, y.length); i++) {
    const p = x[i], q = y[i];
    const pn = /^\d/.test(p), qn = /^\d/.test(q);
    if (pn && qn) { if (+p !== +q) return +p - +q; continue; }
    if (pn !== qn) return pn ? 1 : -1;
    const pl = p.toLowerCase(), ql = q.toLowerCase();
    if (pl !== ql) return pl < ql ? -1 : 1;
  }
  return x.length - y.length;
}

function button(text, onclick, opts = {}) {
  const cls = ["btn", opts.small ? "small" : "", opts.run ? "run" : ""].filter(Boolean).join(".");
  return h("button." + cls, { onclick, tip: opts.tip, disabled: opts.disabled || null }, text);
}

function heading(text) { return h("div.heading", text); }
function muted(text) { return h("div.muted", text); }

/** Kippschalter ohne Wörter oder mit Beschriftung. */
function toggle(label, on, onchange, tip) {
  const el = h("span.toggle" + (on ? ".on" : ""), { tip }, h("span.track"), label ? h("span", label) : null);
  el.addEventListener("click", () => {
    el.classList.toggle("on");
    onchange(el.classList.contains("on"));
  });
  el.set = value => el.classList.toggle("on", !!value);
  return el;
}

/** Umschalter aus Segmenten: [[key, text, tip]], current, onchange. */
function segments(items, current, onchange) {
  const box = h("span.segments");
  const buttons = {};
  for (const [key, text, tip] of items) {
    buttons[key] = h("button" + (key === current ? ".on" : ""), {
      tip, onclick: () => { box.set(key); onchange(key); },
    }, text);
    box.appendChild(buttons[key]);
  }
  box.set = key => { for (const [k, b] of Object.entries(buttons)) b.classList.toggle("on", k === key); };
  return box;
}

/** Reiter: [[titel, inhalt (Element oder Funktion)]].  Eine Funktion baut erst beim ersten Zeigen. */
function tabs(items, opts = {}) {
  const box = h("div.tabs", { style: opts.style });
  const heads = h("div.tabheads");
  const body = h("div.tabbody");
  box.append(heads, body);
  const pages = [];
  items.forEach(([title, content], i) => {
    const head = h("div", title);
    const page = h("div.tabpage");
    head.addEventListener("click", () => box.show(i));
    heads.appendChild(head);
    body.appendChild(page);
    pages.push({ head, page, content, built: false });
  });
  box.show = i => {
    pages.forEach((p, j) => {
      p.head.classList.toggle("on", i === j);
      p.page.classList.toggle("on", i === j);
      if (i === j && !p.built) {
        p.built = true;
        const c = typeof p.content === "function" ? p.content() : p.content;
        if (c) p.page.appendChild(c);
      }
    });
    box.current = i;
    if (opts.onshow) opts.onshow(i);
  };
  box.setTitle = (i, t) => { pages[i].head.textContent = t; };
  box.pages = pages;
  box.show(opts.start || 0);
  return box;
}

// ── Theme ────────────────────────────────────────────────────────────────────

function theme() { return document.documentElement.dataset.theme || "dark"; }

function setTheme(name) {
  document.documentElement.dataset.theme = name;
  try { localStorage.setItem("ifcMapping.theme", name); } catch (e) { /* file:// ohne Speicher */ }
  for (const f of DEMO.themeListeners) f(name);
}

/** Der Wert einer Theme-Farbe (Name ohne --). */
function colour(name) {
  return getComputedStyle(document.documentElement).getPropertyValue("--" + name).trim();
}

/** Mischt zwei Hexfarben: t = 0 gibt a, 1 gibt b. */
function blend(a, b, t) {
  const p = x => [1, 3, 5].map(i => parseInt(x.slice(i, i + 2), 16));
  const [x, y] = [p(a), p(b)];
  return "#" + x.map((v, i) => Math.round(v + (y[i] - v) * t).toString(16).padStart(2, "0")).join("");
}

const STATUS_TONES = { ok: "step", assumed: "warn", edit: "accent", missing: "missing", error: "error",
  model: "error", done: "step", open: "muted", stale: "warn", pending: "muted" };
const LEVEL_TONES = { step: "step", note: "note", warn: "warn", error: "error", info: "text", "": "text" };
const PREFIX = { step: "  ", note: "  . ", warn: "  ! ", error: "  x ", info: "" };

/** Ein Name einer Theme-Farbe oder ein Hexwert als CSS-Farbe. */
function cssColour(tone) {
  if (!tone) return null;
  if (tone.startsWith("#")) return tone;
  if (colourNames.has(tone)) return `var(--${tone})`;
  return `var(--${STATUS_TONES[tone] || "text"})`;
}
const colourNames = new Set(["window", "surface", "raised", "border", "text", "muted", "accent", "accent_hover",
  "on_accent", "step", "note", "warn", "warn_ground", "error", "canvas", "dead", "feed", "missing", "live",
  "input", "track", "knob", "ink"]);

// ── Tooltips ─────────────────────────────────────────────────────────────────

(function tooltips() {
  let tip = null, owner = null, timer = null;
  function hide() { if (tip) tip.remove(); tip = null; owner = null; clearTimeout(timer); }
  document.addEventListener("mouseover", e => {
    const t = e.target.closest && e.target.closest("[data-tip],[data-tiphtml]");
    if (t === owner) return;
    hide();
    if (!t) return;
    owner = t;
    const x = e.clientX, y = e.clientY;
    timer = setTimeout(() => {
      tip = h("div.tip" + (t.dataset.tiphtml ? ".html" : ""));
      if (t.dataset.tiphtml) tip.innerHTML = t.dataset.tiphtml; else tip.textContent = t.dataset.tip;
      document.body.appendChild(tip);
      const r = tip.getBoundingClientRect();
      tip.style.left = Math.min(x + 12, innerWidth - r.width - 6) + "px";
      tip.style.top = (y + 18 + r.height > innerHeight ? y - r.height - 8 : y + 18) + "px";
    }, 450);
  });
  document.addEventListener("mousedown", hide);
  DEMO.hideTip = hide;
})();

// ── Daten laden ──────────────────────────────────────────────────────────────

DEMO.index = function (data) {
  DEMO.data = data;
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", boot);
  else boot();
};

DEMO.project = function (data) {
  DEMO.projects[data.id] = data;
  for (const f of DEMO.waiting[data.id] || []) f(data);
  delete DEMO.waiting[data.id];
};

/** Lädt data/projects/<id>.js über ein Script-Tag; so geht es auch per file://. */
function loadProject(id) {
  return new Promise(resolve => {
    if (DEMO.projects[id]) return resolve(DEMO.projects[id]);
    (DEMO.waiting[id] = DEMO.waiting[id] || []).push(resolve);
    if (DEMO.waiting[id].length > 1) return;
    const s = document.createElement("script");
    s.src = `data/projects/${encodeURIComponent(id)}.js`;
    document.body.appendChild(s);
  });
}

// ── Rahmen der App ───────────────────────────────────────────────────────────

const shell = { tabs: [], current: null };

function menu(title, items) {
  const box = h("div.menu");
  const list = h("div.menu-list");
  for (const it of items) {
    if (it === "-") { list.appendChild(h("div.menu-sep")); continue; }
    list.appendChild(h("div.menu-item" + (it.disabled ? ".disabled" : ""), {
      onclick: () => { closeMenus(); it.action && it.action(); }, tip: it.tip,
    }, h("span", it.text), it.key ? h("span.key", it.key) : null));
  }
  const head = h("button", title);
  head.addEventListener("mousedown", e => {
    e.stopPropagation();
    const open = box.classList.contains("open");
    closeMenus();
    if (!open) box.classList.add("open");
  });
  head.addEventListener("mouseenter", () => {
    if (document.querySelector(".menu.open") && !box.classList.contains("open")) { closeMenus(); box.classList.add("open"); }
  });
  box.append(head, list);
  return box;
}

function closeMenus() { document.querySelectorAll(".menu.open").forEach(m => m.classList.remove("open")); }
document.addEventListener("mousedown", e => { if (!e.target.closest(".menu")) closeMenus(); });

function boot() {
  const app = document.getElementById("app");
  const notInDemo = "In der Demo nicht verfügbar";
  const menurow = h("div.menurow",
    menu("Projekt", [
      { text: "Neues Projekt", disabled: true, tip: notInDemo },
      { text: "Ordner öffnen", disabled: true, tip: notInDemo },
      "-",
      { text: "Startseite", action: () => showTab("start") },
      { text: "Projekt schliessen", action: () => shell.current !== "start" && closeTab(shell.current) },
    ]),
    menu("Hilfe", [
      { text: "Hilfe", key: "F1", action: () => openHelp() },
      { text: "Über ifcMapping", action: about },
    ]),
    h("span.demo-badge", "Web-Demo: vorberechnete Projekte, Schalten live"),
    h("span.spacer"),
    toggle(null, theme() === "dark", on => setTheme(on ? "dark" : "light"), "Dunkel oder hell"));
  menurow.lastChild.classList.add("themetoggle");
  shell.tabbar = h("div.tabbar");
  shell.pages = h("div", { id: "pages" });
  app.append(menurow, shell.tabbar, shell.pages);
  addTab("start", "Start", startPage(), false);
  showTab("start");
  document.addEventListener("keydown", e => {
    if (e.key === "F1") { e.preventDefault(); openHelp(helpContext()); }
    if (e.key === "Escape") { const o = document.querySelector(".overlay:last-of-type"); if (o) o.close(); }
  });
}

function addTab(id, title, page, closable = true) {
  const head = h("div.tab", { onclick: () => showTab(id) }, h("span", title));
  if (closable) head.appendChild(h("span.close", { onclick: e => { e.stopPropagation(); closeTab(id); } }, "✕"));
  // Der Inhalt liegt in einer Hülle, die den Platz unter der Reiterleiste füllt
  const holder = h("div.page", page);
  page.style.flex = "1";
  page.style.minHeight = "0";
  holder.onshow = () => page.onshow && page.onshow();
  holder.dispose = () => page.dispose && page.dispose();
  holder.context = () => (page.context ? page.context() : "start");
  shell.tabbar.appendChild(head);
  shell.pages.appendChild(holder);
  shell.tabs.push({ id, head, page: holder });
}

function showTab(id) {
  shell.current = id;
  for (const t of shell.tabs) {
    t.head.classList.toggle("active", t.id === id);
    t.page.classList.toggle("hidden", t.id !== id);
    if (t.id === id && t.page.onshow) t.page.onshow();
  }
}

function closeTab(id) {
  const i = shell.tabs.findIndex(t => t.id === id);
  if (i < 0) return;
  const [t] = shell.tabs.splice(i, 1);
  if (t.page.dispose) t.page.dispose();
  t.head.remove();
  t.page.remove();
  if (shell.current === id) showTab(shell.tabs[Math.max(0, i - 1)].id);
}

/** Öffnet ein Projekt in einem eigenen Reiter oder zeigt den vorhandenen. */
async function openProject(id) {
  if (shell.tabs.some(t => t.id === id)) return showTab(id);
  document.body.style.cursor = "progress";
  const data = await loadProject(id);
  document.body.style.cursor = "";
  addTab(id, data.name, projectView(data));
  showTab(id);
}

function helpContext() {
  const t = shell.tabs.find(x => x.id === shell.current);
  const key = t && t.page.context ? t.page.context() : "start";
  return DEMO.data.help.contexts[key] || "README.md";
}

function about() {
  dialog("Über ifcMapping", h("div",
    h("div", { style: { fontSize: "16px", fontWeight: 600 } }, DEMO.version),
    h("div.muted", { style: { margin: "6px 0 10px" } }, DEMO.stand),
    h("a", { href: DEMO.repo, target: "_blank", rel: "noopener" }, DEMO.repo.replace("https://", ""))),
  { narrow: true });
}

/** Ein modaler Dialog: Titel, Inhalt, Knöpfe [[text, handler, primary]]. */
function dialog(title, body, opts = {}) {
  const overlay = h("div.overlay");
  const box = h("div.dialog" + (opts.wide ? ".wide" : ""), { style: opts.narrow ? { width: "420px" } : null });
  const close = () => { overlay.remove(); if (opts.onclose) opts.onclose(); };
  overlay.close = close;
  overlay.addEventListener("mousedown", e => { if (e.target === overlay) close(); });
  const head = h("div.dhead", h("h3", title), opts.info ? info(opts.info) : null);
  const foot = h("div.dfoot");
  for (const [text, handler, primary] of opts.buttons || [["Schliessen", null, true]]) {
    foot.appendChild(button(text, () => { if (handler) handler(close); else close(); }, { run: primary }));
  }
  append(box, [head, opts.subtitle ? h("div.dsub", opts.subtitle) : null, h("div.dbody", body), foot]);
  overlay.appendChild(box);
  document.body.appendChild(overlay);
  return overlay;
}

/** Das eckige «i»: der Text als Tooltip, ein Klick zeigt ihn sofort. */
function info(html) {
  const el = h("i.info", { tiphtml: html }, "i");
  el.addEventListener("click", () => {
    DEMO.hideTip();
    el.dispatchEvent(new MouseEvent("mouseover", { bubbles: true, clientX: el.getBoundingClientRect().right, clientY: el.getBoundingClientRect().bottom }));
  });
  return el;
}

/** Ein Berichtsbereich: [[Stufe, Text]], gefärbt wie append_log. */
function logPane(lines, raw = false) {
  const pane = h("div.log");
  for (const [level, text] of lines || []) {
    const shown = raw ? text : (text ? (PREFIX[level] ?? "") + text.replace(/\*\*/g, "") : "");
    pane.appendChild(h("div.lv-" + (level || "info") + (level === "warn" || level === "error" ? ".bold" : ""), shown || " "));
  }
  return pane;
}

function codePane(text, placeholder) {
  return h("pre.code", text || h("span.muted", placeholder || ""));
}

/** Ein Baum mit Spalten wie QTreeWidget.
    opts: headers, roots, kids(n), cells(n) -> [Inhalt je Spalte], open(n) (Anfang),
    onselect(n), filter(n) -> bool (nur diese mit Vorfahren), widths. */
function treeTable(opts) {
  const box = h("div.tree");
  const state = new Map();          // Knoten -> aufgeklappt
  let selected = null, predicate = null;
  const walk = (nodes, f, depth = 0, parent = null) => {
    for (const n of nodes) { f(n, depth, parent); walk(opts.kids(n) || [], f, depth + 1, n); }
  };
  walk(opts.roots, n => state.set(n, !!(opts.open && opts.open(n))));
  const parents = new Map();
  walk(opts.roots, (n, d, p) => parents.set(n, p));

  function visibleSet() {
    if (!predicate) return null;
    const keep = new Set();
    const visit = n => {
      let shown = false;
      for (const c of opts.kids(n) || []) if (visit(c)) shown = true;
      if (predicate(n)) shown = true;
      if (shown) keep.add(n);
      return shown;
    };
    opts.roots.forEach(visit);
    return keep;
  }

  function render() {
    const keep = visibleSet();
    const table = h("table");
    if (opts.widths) table.appendChild(h("colgroup", opts.widths.map(w => h("col", { style: { width: w ? w + "px" : null } }))));
    table.appendChild(h("thead", h("tr", opts.headers.map(x => h("th", x)))));
    const body = h("tbody");
    let i = 0;
    const add = (nodes, depth) => {
      for (const n of nodes) {
        if (keep && !keep.has(n)) continue;
        const kids = (opts.kids(n) || []).filter(c => !keep || keep.has(c));
        const open = state.get(n);
        const twisty = h("span.twisty", kids.length ? (open ? "▼" : "▶") : "");
        twisty.addEventListener("click", e => { e.stopPropagation(); state.set(n, !open); render(); });
        const cells = opts.cells(n);
        const first = h("td", { style: { paddingLeft: 4 + depth * 16 + "px" } }, twisty, cells[0]);
        const tr = h("tr.trow" + (n === selected ? ".sel" : ""), { "data-i": i++ }, first,
          cells.slice(1).map(c => c instanceof Node ? h("td", c) : h("td", c)));
        if (opts.rowtip) { const t = opts.rowtip(n); if (t) first.dataset.tip = t; }
        tr.addEventListener("click", () => { selected = n; render(); if (opts.onselect) opts.onselect(n); });
        tr.addEventListener("dblclick", () => { if (kids.length) { state.set(n, !open); render(); } if (opts.ondouble) opts.ondouble(n); });
        tr.node = n;
        body.appendChild(tr);
        if (open && kids.length) add(kids, depth + 1);
      }
    };
    add(opts.roots, 0);
    table.appendChild(body);
    const top = box.scrollTop;
    box.replaceChildren(table);
    box.scrollTop = top;
  }
  box.expandAll = () => { walk(opts.roots, n => state.set(n, true)); render(); };
  box.collapseAll = (keepRoots) => { walk(opts.roots, n => state.set(n, false)); if (keepRoots) opts.roots.forEach(r => state.set(r, true)); render(); };
  box.setFilter = f => { predicate = f; if (f) walk(opts.roots, n => state.set(n, true)); render(); };
  box.select = (match, quiet) => {
    let found = null;
    walk(opts.roots, n => { if (!found && match(n)) found = n; });
    selected = found;
    for (let p = found && parents.get(found); p; p = parents.get(p)) state.set(p, true);
    render();
    if (found) {
      const tr = [...box.querySelectorAll("tr.trow")].find(r => r.node === found);
      if (tr) tr.scrollIntoView({ block: "nearest" });
    }
    if (found && !quiet && opts.onselect) opts.onselect(found);
    return found;
  };
  box.render = render;
  render();
  return box;
}
