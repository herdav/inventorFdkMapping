/* Schritt 1 (dxfSchema/gui): die Zeichnung, live geschaltet, die Verknüpfungen
   wie die App sie zeigt, der Bericht.  Die Simulation folgt dxfSchema/simulate.py,
   das Zeichnen dxfSchema/gui/canvas.py. */
"use strict";

const S = 10;                      // Zeichnungseinheiten zu Szeneneinheiten
const PT = 4 / 3;                  // Punkt zu Pixel
const SCHEMA_STATUS_WORDS = { ok: "Zeichnung", assumed: "vermutet", edit: "manuell", missing: "offen", error: "Fehler", model: "nicht im Modell" };

/** Wie dxfSchema.simulate.simulate: was von den Einspeisungen aus erreichbar ist. */
function simulateSchema(canvas, states) {
  const w = canvas.wiring;
  const near = new Map();
  const link = (a, b) => {
    if (!near.has(a)) near.set(a, new Set());
    if (!near.has(b)) near.set(b, new Set());
    near.get(a).add(b); near.get(b).add(a);
  };
  for (const [a, b] of w.edges) link(a, b);
  const insulating = new Set(w.insulating);
  for (const [element, ports] of Object.entries(w.portsOf)) {
    if (insulating.has(element)) continue;
    const state = states[element] ?? w.switchable[element] ?? "closed";
    if (element in w.switchable && state === "open") continue;
    for (const other of ports.slice(1)) link(ports[0], other);
  }
  const live = new Set();
  const queue = [...w.feeds];
  while (queue.length) {
    const key = queue.shift();
    if (live.has(key)) continue;
    live.add(key);
    for (const n of near.get(key) || []) if (!live.has(n)) queue.push(n);
  }
  const sectors = {}, switches = {};
  for (const sec of canvas.sectors) sectors[sec.id] = sec.ports.some(p => live.has(p));
  for (const sw of canvas.switches) switches[sw.id] = live.has(sw.out);
  const busLive = w.busbars.map(name => [...live].some(p => p.startsWith(name + ".")));
  return { live, sectors, switches, busLive };
}

const measureCtx = document.createElement("canvas").getContext("2d");
function textWidth(text, px, bold) {
  measureCtx.font = `${bold ? "bold " : ""}${px}px "Segoe UI", system-ui, sans-serif`;
  return measureCtx.measureText(text).width;
}

/** Die Zeichenfläche: zeichnet im Bildschirmraum neu, damit Beschriftungen und
    Strichbreiten bei jedem Zoom ihre Pixelgrösse behalten. */
function schemaCanvas(onToggle) {
  const host = h("div.schemaview");
  const root = svg("svg", {});
  host.appendChild(root);
  const view = { k: 1, ox: 0, oy: 0, user: false };
  let shown = null;                // [canvas, org, raw, states]
  let selected = null;

  const P = (x, y) => [x * S * view.k + view.ox, -y * S * view.k + view.oy];

  function bounds(cv) {
    const pts = [];
    for (const c of cv.conductors) pts.push(c.a, c.b);
    for (const b of cv.busbars) pts.push(b.a, b.b);
    for (const s of cv.sectors) pts.push([s.extent.xmin, s.extent.ymax], [s.extent.xmax, s.extent.ymin]);
    for (const sw of cv.switches) { pts.push(sw.at, [sw.at[0], sw.top]); if (sw.lineEnd) pts.push(sw.lineEnd); }
    for (const sp of cv.separators) pts.push(sp.at);
    const xs = pts.map(p => p[0] * S), ys = pts.map(p => -p[1] * S);
    return [Math.min(...xs) - 60, Math.min(...ys) - 60, Math.max(...xs) + 60, Math.max(...ys) + 60];
  }

  function fit() {
    if (!shown) return;
    const [x0, y0, x1, y1] = bounds(shown[0]);
    // Platz in Pixeln für Beschriftungen, die ihre Grösse bei jedem Zoom behalten
    const W = (host.clientWidth || 600) - 80, H = (host.clientHeight || 300) - 90;
    view.k = Math.max(Math.min(W / (x1 - x0), H / (y1 - y0)), 0.05);
    view.ox = 40 + (W - (x1 - x0) * view.k) / 2 - x0 * view.k;
    view.oy = 55 + (H - (y1 - y0) * view.k) / 2 - y0 * view.k;
  }

  function render(cv, org, raw, states, keepView) {
    shown = [cv, org, raw, states];
    if (!view.user && !keepView) fit();
    draw();
  }

  function draw() {
    if (!shown) return;
    const [cv, org, raw, states] = shown;
    const elementStates = {};
    for (const sw of cv.switches) elementStates[sw.name] = states[sw.id];
    const sim = simulateSchema(cv, elementStates);
    const items = [];
    const add = (z, el) => items.push([z, items.length, el]);
    const line = (a, b, colour, width, opts = {}) => {
      const [x1, y1] = P(...a), [x2, y2] = P(...b);
      return svg("line", { x1, y1, x2, y2, stroke: colour, "stroke-width": width, "stroke-linecap": "round",
        "stroke-dasharray": opts.dashed ? `${width * 3} ${width * 2}` : null, opacity: opts.opacity });
    };
    const path = (pts, colour, width, dashed) => svg("path", {
      d: pts.map((p, i) => (i ? "L" : "M") + P(...p).join(",")).join(" "), fill: "none", stroke: colour,
      "stroke-width": width, "stroke-linecap": "round", "stroke-linejoin": "round",
      "stroke-dasharray": dashed ? `${width * 3} ${width * 2}` : null });
    const label = (anchor, text, colour, size, opts = {}) => {
      const [x, y] = P(...anchor);
      const px = size * PT;
      const anchorSide = opts.align === "right" ? "end" : opts.align === "center" ? "middle" : "start";
      add(8, svg("text", { x: x + (opts.dx || 0), y: y + (opts.dy || 0), fill: colour, "font-size": px,
        "font-weight": opts.bold ? "bold" : null, "dominant-baseline": "middle", "text-anchor": anchorSide,
        stroke: "var(--canvas)", "stroke-width": 5, "stroke-opacity": 0.82, "stroke-linejoin": "round",
        "paint-order": "stroke" }, text));
      return textWidth(text, px, opts.bold);
    };
    const T = "var(--text)", DEAD = "var(--dead)", FEED = "var(--feed)", MUTED = "var(--muted)";
    const sectorById = Object.fromEntries(cv.sectors.map(s => [s.id, s]));
    const supply = {};
    for (const sw of cv.switches) if (sw.supplyRole) supply[sw.id] = sw;
    const anyLive = sim.busLive.some(Boolean);
    const supplyOn = sw => sw.feed || sim.switches[sw.id];

    if (raw) {
      for (const c of cv.conductors) {
        let colour, width;
        if (c.kind === "sector") {
          const sec = sectorById[c.ref];
          colour = sim.sectors[c.ref] ? sec.colour : DEAD; width = 3;
        } else if (c.kind === "supply") {
          colour = supplyOn(supply[c.ref]) ? FEED : DEAD; width = 2.5;
        } else {
          const on = c.ref === null || c.ref === undefined ? anyLive : sim.busLive[c.ref];
          colour = on ? T : DEAD; width = 2;
        }
        add(1, line(c.a, c.b, colour, width, { opacity: 0.9 }));
      }
    }
    cv.busbars.forEach((b, i) => {
      add(2, line(b.a, b.b, sim.busLive[i] ? T : DEAD, 5));
      label([Math.min(b.a[0], b.b[0]), b.a[1]], `${b.name} Sammelschiene`, MUTED, 10, { dy: 12 });
    });
    for (const sec of cv.sectors) {
      const e = sec.extent, live = sim.sectors[sec.id];
      const colour = live ? sec.colour : DEAD;
      if (!raw) add(1, line([e.xmin, e.ymax], [e.xmax, e.ymax], colour, 4));
      const at = [e.xmin, e.ymax];
      label(at, sec.caption, colour, 12, { bold: true, dy: -30 });
      let dx = 0;
      if (!live) dx = label(at, "spannungsfrei", MUTED, 10, { dy: -13 }) + 8;
      if (sec.marker) label(at, sec.marker[0], cssColour(sec.marker[1]), 10, { bold: true, dx, dy: -13 });
      const [x1, y1] = P(e.xmin, e.ymax + 0.3), [x2, y2] = P(e.xmax, e.ymax - 0.6);
      add(5, svg("rect", { x: Math.min(x1, x2), y: Math.min(y1, y2), width: Math.abs(x2 - x1), height: Math.abs(y2 - y1),
        fill: "transparent", "data-tiphtml": sec.tip, onmousedown: ev => { ev.stopPropagation(); select("sector", sec.id); } }));
    }
    for (const sw of cv.switches) drawSwitch(sw);
    for (const sep of cv.separators) drawSeparator(sep);

    function drawSwitch(sw) {
      const [x, y] = sw.at, top = sw.top;
      const closed = states[sw.id] !== "open";
      if (sw.busY !== null && !raw) add(1, line([x, sw.busY], [x, y], sim.busLive[sw.bus] ? T : DEAD, 2));
      for (const ty of [y, top]) {
        const [cx, cy] = P(x, ty);
        add(4, svg("circle", { cx, cy, r: 0.75 * S * view.k, fill: "var(--canvas)", stroke: T, "stroke-width": 2 }));
      }
      if (closed) add(4, line([x, y + 0.75], [x, top - 0.75], T, 3));
      else {
        const a = 35 * Math.PI / 180, len = (top - y) - 1.5;
        add(4, line([x, y + 0.75], [x + len * Math.sin(a), y + 0.75 + len * Math.cos(a)], T, 3));
      }
      const supplyColour = sw.supplyRole ? (supplyOn(sw) ? FEED : DEAD) : null;
      const level = sw.level;
      if (!raw || ["edit", "missing", "error"].includes(level)) {
        const sec = sw.sector ? sectorById[sw.sector] : null;
        if (sw.bay && sec) {
          const colour = sim.sectors[sec.id] ? sec.colour : DEAD;
          const dashed = level === "edit" && !org;
          const ty = sec.extent.ymax;
          let pts;
          if (sec.extent.xmin - 0.5 <= x && x <= sec.extent.xmax + 0.5) pts = [[x, top], [x, ty]];
          else {
            const tx = x < sec.extent.xmin ? sec.extent.xmin : sec.extent.xmax;
            pts = [[x, top], [x, ty - 3], [tx, ty - 3], [tx, ty]];
          }
          add(dashed ? 3 : 1, path(pts, colour, dashed ? 2.5 : 2, dashed));
        } else if (sw.supplyRole && !raw) {
          const [fx, fy] = sw.lineEnd;
          add(1, path([[x, top], [x, fy], [fx, fy]], supplyColour, 2.5));
        } else if (!sw.supplyRole && (!sec || level === "error")) {
          const colour = cssColour(level) || "var(--missing)";
          add(3, line([x, top], [x, top + 6], colour, 2, { dashed: true }));
          const [mx, my] = P(x, top + 6);
          add(8, svg("circle", { cx: mx, cy: my, r: 11, fill: "var(--canvas)", stroke: colour, "stroke-width": 2 }));
          add(8, svg("text", { x: mx, y: my, fill: colour, "font-size": 12 * PT, "font-weight": "bold",
            "text-anchor": "middle", "dominant-baseline": "central" }, "?"));
        }
      }
      if (sw.supplyRole) {
        const [fx, fy, side] = sw.lineEnd;
        const [tip, base] = sw.feed ? [fx - side * 1.6, fx] : [fx, fx - side * 1.6];
        const poly = [P(tip, fy), P(base, fy + 0.7), P(base, fy - 0.7)].map(p => p.join(",")).join(" ");
        add(3, svg("polygon", { points: poly, fill: supplyColour, stroke: supplyColour, "stroke-width": 1 }));
        label([fx, fy], sw.lineLabel, sw.lineAssumed ? "var(--warn)" : supplyColour, 10,
          { dx: side < 0 ? 8 : -8, dy: -14, align: side < 0 ? "left" : "right" });
      }
      label([x, top], sw.name, T, 12, { bold: true, dx: 11, dy: -8 });
      if (sw.word) label([x, top], sw.word, cssColour(level), 10, { bold: sw.wordBold, dx: 11, dy: 9 });
      const [hx1, hy1] = P(x - 1.5, top + 1), [hx2, hy2] = P(x + 1.5, y - 1);
      const r = { x: Math.min(hx1, hx2), y: Math.min(hy1, hy2), width: Math.abs(hx2 - hx1), height: Math.abs(hy2 - hy1) };
      add(6, svg("rect", { ...r, fill: "transparent", class: "hit", "data-tiphtml": sw.tip,
        onmousedown: ev => { ev.stopPropagation(); select("switch", sw.id); onToggle(sw.id); } }));
      if (selected && selected[0] === "switch" && selected[1] === sw.id) highlight(r);
    }

    function drawSeparator(sep) {
      const [x, y] = sep.at;
      const colour = sep.open ? cssColour(sep.level) : T;
      for (const d of [-1.5, 1.5]) add(4, line([x + d, y - 1.3], [x + d, y + 1.3], colour, 2.5));
      label([x, y], sep.name, colour, 11, { bold: true, dy: 16, align: "center" });
      if (sep.word) label([x, y], sep.word, cssColour(sep.level), 10, { bold: sep.open, dy: 32, align: "center" });
      const [hx1, hy1] = P(x - 2.5, y + 2), [hx2, hy2] = P(x + 2.5, y - 2);
      const r = { x: Math.min(hx1, hx2), y: Math.min(hy1, hy2), width: Math.abs(hx2 - hx1), height: Math.abs(hy2 - hy1) };
      add(6, svg("rect", { ...r, fill: "transparent", "data-tiphtml": sep.tip,
        onmousedown: ev => { ev.stopPropagation(); select("separator", sep.id); } }));
      if (selected && selected[0] === "separator" && selected[1] === sep.id) highlight(r);
    }

    function highlight(r) {
      add(7, svg("rect", { x: r.x - 4, y: r.y - 4, width: r.width + 8, height: r.height + 8, fill: "none",
        stroke: "var(--accent)", "stroke-width": 1.5, "stroke-dasharray": "4 3" }));
    }

    items.sort((a, b) => a[0] - b[0] || a[1] - b[1]);
    root.replaceChildren(...items.map(i => i[2]));
    host.sim = sim;
  }

  function select(kind, id) { selected = [kind, id]; draw(); }

  // Zoomen mit dem Mausrad, Verschieben mit gedrückter Maus
  host.addEventListener("wheel", e => {
    e.preventDefault();
    const f = e.deltaY < 0 ? 1.15 : 1 / 1.15;
    const r = host.getBoundingClientRect();
    const mx = e.clientX - r.left, my = e.clientY - r.top;
    view.ox = mx - (mx - view.ox) * f;
    view.oy = my - (my - view.oy) * f;
    view.k *= f;
    view.user = true;
    draw();
  }, { passive: false });
  let drag = null;
  host.addEventListener("mousedown", e => { drag = [e.clientX, e.clientY]; host.style.cursor = "grabbing"; });
  window.addEventListener("mousemove", e => {
    if (!drag) return;
    view.ox += e.clientX - drag[0]; view.oy += e.clientY - drag[1];
    drag = [e.clientX, e.clientY];
    draw();
  });
  window.addEventListener("mouseup", () => { drag = null; host.style.cursor = ""; });
  new ResizeObserver(() => { if (!view.user) fit(); draw(); }).observe(host);

  host.render = render;
  host.resetZoom = () => { view.user = false; fit(); draw(); };
  return host;
}

// ── Verknüpfungen ────────────────────────────────────────────────────────────

/** Eine Tabelle aus table_json mit ihren Eingabefeldern, nur zum Ansehen. */
function scrapedTable(t) {
  const table = h("table.grid", { style: { tableLayout: "fixed", width: "max-content" } });
  table.appendChild(h("colgroup", t.widths.map(w => h("col", { style: { width: Math.max(w, 60) + "px" } }))));
  table.appendChild(h("thead", h("tr", t.headers.map(x => h("th", x)))));
  const body = h("tbody");
  for (const row of t.rows) {
    body.appendChild(h("tr", row.map(cell => {
      const td = h("td", { tip: cell.tip || null });
      if (cell.w) td.appendChild(cellWidget(cell.w));
      else {
        td.textContent = cell.t;
        if (cell.fg) td.style.color = cssColour(cell.fg);
        if (cell.bold) td.style.fontWeight = 600;
      }
      return td;
    })));
  }
  table.appendChild(body);
  return h("div.tablewrap", { style: { border: "none" } }, table);
}

function cellWidget(w) {
  const tone = w.tone ? ".tone-" + w.tone : "";
  if (w.kind === "line") {
    return h("input.line" + tone, { value: w.text, placeholder: w.placeholder, readonly: true,
      disabled: !w.enabled || null, tip: w.tip, style: { width: "100%" } });
  }
  if (w.kind === "combo") return h("span.combo" + tone + (w.enabled ? "" : ".disabled"), { tip: w.tip }, w.text);
  if (w.kind === "swatch") return h("span.swatch" + (w.edited ? ".edited" : ""), { tip: w.tip, style: { background: w.text } }, w.text);
  return h("span");
}

function plantForm(rows) {
  const box = h("div.pad", { style: { display: "grid", gridTemplateColumns: "auto 1fr", gap: "8px 12px", alignItems: "center", alignContent: "start" } });
  for (const r of rows) {
    box.append(h("span", r.label), h("div.row",
      h("input.line" + (r.tone ? ".tone-" + r.tone : ""), { value: r.text, placeholder: r.placeholder, readonly: true,
        disabled: !r.enabled || null, tip: r.tip, style: { flex: 1 } }),
      h("span", { style: { color: cssColour(r.badgeTone) } }, r.badge)));
  }
  box.appendChild(h("div.muted", { style: { gridColumn: "1 / 3" } },
    "Leer lassen heisst: was die Zeichnung sagt. Der Name kommt aus dem Text auf dem Schaltposten-Layer."));
  return box;
}

function linkTabs(view) {
  return tabs(view.tabs.map(t => [t.title, () =>
    t.table ? scrapedTable(t.table) : t.plant ? plantForm(t.plant) : graphView(t.graph, t.basis)]),
    { style: { flex: 1, minHeight: 0 } });
}

// ── Schritt 1 ────────────────────────────────────────────────────────────────

function legendHtml() {
  return '<span style="color:var(--dead)">━━</span> spannungsfrei &nbsp; ' +
    '<span style="color:var(--feed)">━━</span> Einspeisung &nbsp; ' +
    '<span style="color:var(--accent)">┅┅</span> manuell gesetzt &nbsp; ' +
    '<span style="color:var(--missing)">?</span> Verknüpfung offen &nbsp; ' +
    '<span style="color:var(--error)">≠</span> Name nicht im Modell &nbsp; ' +
    '<span style="color:var(--warn)">vermutet</span> vom Skript angenommen';
}

function schemaStep(data, show) {
  const page = h("div.col", { style: { flex: 1, minHeight: 0, gap: "10px" } });
  const sc = data.schema;
  page.append(stepHeader("1  Schema aus DXF",
    "Liest das einpolige Schema, leitet die Topologie ab, prüft Schaltzustände und schreibt plant.yaml in den Projektordner."));
  if (!sc || sc.error) {
    page.append(logPane(sc ? sc.log : [["error", "Keine Zeichnung im Projekt."]], true));
    return page;
  }
  page.appendChild(h("fieldset.group", h("legend", "Dateien des Projekts"),
    h("div.row", { style: { alignItems: "center" } },
      h("div.col", { style: { flex: 1 } }, pathRow("Schema (DXF)", sc.files.dxf), pathRow("IFC-Modell", sc.files.ifc)),
      button("Einlesen", null, { run: true, disabled: true, tip: NOT_IN_DEMO }))));

  // Stellungen je Schalter-id, gemeinsam für beide Ansichten
  const states = {};
  for (const sw of sc.views.edit.canvas.switches) states[sw.id] = sw.state;
  let mode = "edit", raw = true;

  const canvas = schemaCanvas(id => { states[id] = states[id] === "open" ? "closed" : "open"; redraw(true); });
  const simLine = h("div.simline", { style: { flex: 1 } });
  const setAll = state => { for (const id in states) states[id] = state; redraw(true); };
  const editRadio = h("input", { type: "radio", name: "mode-" + data.id, checked: true });
  const orgRadio = h("input", { type: "radio", name: "mode-" + data.id });
  editRadio.onchange = () => { mode = "edit"; refresh(); };
  orgRadio.onchange = () => { mode = "org"; refresh(); };
  const rawBox = h("input", { type: "checkbox", checked: true });
  rawBox.onchange = () => { raw = rawBox.checked; redraw(true); };
  const schemaBox = h("fieldset.group.col", { style: { flex: "1.1", minHeight: 0 } }, h("legend", "Schema"),
    h("div.row", { style: { gap: "14px" } },
      h("label.row", { tip: "Zeichnung plus manuelle Setzungen", style: { gap: "4px" } }, editRadio, "Bearbeitet (edit)"),
      h("label.row", { tip: "Nur, was die Zeichnung selbst sagt", style: { gap: "4px" } }, orgRadio, "Original (org)"),
      h("label.row", { tip: "Zeichnet die Leiter aus dem DXF statt des abgeleiteten Schemas", style: { gap: "4px", marginLeft: "12px" } }, rawBox, "Leiter der Zeichnung")),
    canvas,
    h("div.row", { style: { alignItems: "flex-start" } }, simLine,
      button("Grundstellung", () => setAll("closed"), { small: true, tip: "Jeden Schalter schliessen" }),
      button("Alle zu", () => setAll("closed"), { small: true, tip: "Jeden Schalter schliessen" }),
      button("Alle auf", () => setAll("open"), { small: true, tip: "Jeden Schalter öffnen" }),
      button("Ansicht", () => canvas.resetZoom(), { small: true, tip: "Ansicht einpassen" })),
    h("div.legend", { html: legendHtml() }));

  const linksHost = h("div.col", { style: { flex: 1, minHeight: 0 } });
  const openLabel = h("div");
  const linksBox = h("fieldset.group.col", { style: { flex: 1, minHeight: 0 } },
    h("legend", "Verknüpfungen: was die Zeichnung nicht sagt, hier setzen"),
    linksHost, openLabel,
    h("div.row", button("↶ Rückgängig", null, { small: true, disabled: true }), button("↷", null, { small: true, disabled: true }),
      h("span.spacer"),
      button("Setzungen verwerfen", null, { small: true, disabled: true, tip: NOT_IN_DEMO }),
      button("Setzungen speichern", null, { small: true, disabled: true, tip: NOT_IN_DEMO })));

  page.appendChild(h("div.split", { style: { flex: 3 } }, schemaBox, linksBox));
  page.appendChild(h("fieldset.group.col", { style: { flex: 1, minHeight: "110px" } }, h("legend", "Bericht"), logPane(sc.log, true)));
  const [statusText, statusTone] = sc.status || ["", "muted"];
  page.appendChild(navBar(statusText, statusTone, [
    button("plant.yaml erzeugen", null, { disabled: true, tip: NOT_IN_DEMO }),
    button("Weiter zu Schritt 2", () => show("mapping"), { run: true }),
  ]));

  function refresh() {
    const v = sc.views[mode];
    linksHost.replaceChildren(linkTabs(v));
    openLabel.innerHTML = v.openLabel || "";
    redraw(false);
  }
  function redraw(keep) {
    const v = sc.views[mode];
    canvas.render(v.canvas, mode === "org", raw, states, keep);
    const sim = canvas.sim;
    const live = v.canvas.sectors.filter(s => sim.sectors[s.id]).map(s => s.longName);
    const dead = v.canvas.sectors.filter(s => !sim.sectors[s.id]).map(s => s.longName);
    const open = v.canvas.switches.filter(s => states[s.id] === "open").map(s => s.name);
    const parts = [];
    if (live.length) parts.push(`<span style="color:var(--step)">unter Spannung:</span> ${esc(live.join(", "))}`);
    if (dead.length) parts.push(`<span style="color:var(--dead)">spannungsfrei:</span> ${esc(dead.join(", "))}`);
    parts.push(`<span style="color:var(--muted)">offen:</span> ${esc(open.join(", ") || "nichts")}`);
    simLine.innerHTML = parts.join(" &nbsp; &nbsp; ");
  }
  page.onshow = () => requestAnimationFrame(() => canvas.resetZoom());
  refresh();
  return page;
}
