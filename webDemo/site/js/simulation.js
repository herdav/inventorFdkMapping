/* Schritt 3 (ifcSimulation): das angereicherte Modell in 3D, live geschaltet.
   Simulation wie ifcSimulation/simulate.py und graph.py, Farben wie lenses.py,
   Listen wie gui/controls.py, Inspektor wie gui/inspector.py. */
"use strict";

const POWER = "ELECTRICAL";
const LIVE = "LIVE", DEAD = "DEAD", OUTSIDE = "AUSSERHALB";
const MAX_COMBINED = 12;
const GREY = "#8c8f93";
const SHADE = 0.45;
const EXPANDED = ["spatial", "assembly", "group", "system"];
const QUIET = ["port", "spatial", "group"];

/** Das Modell einmal indexiert, wie ifcSimulation.model.Index. */
function indexModel(model) {
  const ix = { model, elements: {}, ports: {}, portsOf: {}, groups: {} };
  for (const e of model.elements || []) ix.elements[e.gid] = e;
  for (const p of model.ports || []) { ix.ports[p.id] = p; (ix.portsOf[p.el] = ix.portsOf[p.el] || []).push(p); }
  for (const g of model.groups || []) ix.groups[g.gid] = g;
  ix.sectors = (model.groups || []).filter(g => g.kind === "sector");
  ix.drives = (model.groups || []).filter(g => g.kind === "drive");
  ix.switchable = (model.elements || []).filter(e => e.switchable);
  ix.name = gid => (ix.elements[gid] ? ix.elements[gid].name : gid);
  ix.sectorOfMember = gid => ix.sectors.find(s => (s.members || []).includes(gid) || (s.serves || []).includes(gid)) || null;
  ix.driveOf = gid => ix.drives.find(d => d.drives === gid) || null;
  return ix;
}

const originPorts = s => (s.originPorts && s.originPorts.length ? s.originPorts : s.originPort ? [s.originPort] : []);
const isOpen = (state, gid) => state[gid] === "open";

function simulate3(ix, state) {
  const adj = new Map();
  const link = (a, b) => {
    if (!adj.has(a)) adj.set(a, []);
    if (!adj.has(b)) adj.set(b, []);
    adj.get(a).push(b); adj.get(b).push(a);
  };
  for (const c of ix.model.connections || []) if ((c.systemType || POWER) === POWER) link(c.a, c.b);
  for (const [gid, ports] of Object.entries(ix.portsOf)) {
    const el = ix.elements[gid];
    const own = ports.filter(p => (p.systemType || POWER) === POWER);
    if (own.length < 2) continue;
    if (el && (el.insulating || el.predefined === "INSULATOR")) continue;
    if (el && el.switchable && isOpen(state, gid)) continue;
    for (const p of own) link(p.id, "el:" + gid);
  }
  const live = new Set();
  const queue = [];
  for (const s of ix.model.feeds || []) if (adj.has(s) && !live.has(s)) { live.add(s); queue.push(s); }
  for (let i = 0; i < queue.length; i++) {
    for (const n of adj.get(queue[i]) || []) if (!live.has(n)) { live.add(n); queue.push(n); }
  }
  const elementState = {};
  for (const el of ix.model.elements || []) {
    const own = (ix.portsOf[el.gid] || []).filter(p => (p.systemType || POWER) === POWER);
    elementState[el.gid] = !own.length ? OUTSIDE : own.some(p => live.has(p.id)) ? LIVE : DEAD;
  }
  const sectorState = {};
  for (const s of ix.sectors) {
    const on = originPorts(s).some(p => live.has(p));
    sectorState[s.gid] = on ? LIVE : DEAD;
    for (const gid of s.members || []) if ((elementState[gid] || OUTSIDE) === OUTSIDE) elementState[gid] = on ? LIVE : DEAD;
    for (const gid of s.serves || []) elementState[gid] = on ? LIVE : DEAD;
  }
  return { live, elementState, sectorState };
}

function switchesFeeding(ix, state, sectorGid) {
  const out = [];
  for (const el of ix.switchable) {
    if (isOpen(state, el.gid)) continue;
    if (simulate3(ix, { ...state, [el.gid]: "open" }).sectorState[sectorGid] === DEAD) out.push(el.gid);
  }
  return out;
}

function simulationStep(data, show) {
  const page = h("div.col", { style: { flex: 1, minHeight: 0, gap: "10px" } });
  const sim = data.simulation;
  page.appendChild(stepHeader("3  Simulation und Prüfung"));
  if (!sim) { page.appendChild(muted("Noch kein angereichertes Modell. Schritt 2 auf „Schreiben“ erzeugt es.")); return page; }
  const ix = indexModel(sim.model);
  const defaultState = () => ({ ...(sim.model.defaultState || {}) });
  let state = defaultState();
  let current = simulate3(ix, state);
  let lens = "schaltzustand", paletteId = "okabe-ito", focus = null, selected = null;
  const palettes = DEMO.data.palettes;
  const schema = sim.schema;

  const sectorFor = gid => (sim.sectorOf[gid] ? ix.groups[sim.sectorOf[gid]] : null);
  function stateColour(el) {
    const s = current.elementState[el.gid];
    if (s === LIVE) {
      const sector = sectorFor(el.gid);
      if (sector && current.sectorState[sector.gid] === LIVE) return [sector.colour || sim.colours.live, 1];
      return [sim.colours.live, 1];
    }
    if (s === DEAD) return [sim.colours.dead, 1];
    return [sim.colours.outside, 0.25];
  }
  const typeKey = el => el.fdk || el.type || null;
  function typeColour(key) {
    const colours = palettes[paletteId].colours;
    const i = sim.types.indexOf(key);
    return i < 0 ? null : colours[i % colours.length];
  }
  function paintOf(el) {
    if (lens === "schaltzustand") return stateColour(el);
    const key = typeKey(el);
    if (focus && key !== focus) return [sim.colours.dead, 0.3];
    const c = typeColour(key);
    return c ? [c, 1] : [sim.colours.outside, 0.35];
  }

  // ── Kopfzeilen ─────────────────────────────────────────────────────────────
  const idsWord = sim.ids.own ? "eigene IDS des Projekts" : "Vorgabe der Variante";
  page.appendChild(h("div", { style: { display: "grid", gridTemplateColumns: "90px 1fr auto", gap: "8px 10px", alignItems: "center" } },
    h("span", "Modell"), h("span", `${sim.modelName}   (${sim.file})`),
    h("div.row", button("Aus Schritt 2 laden", () => { state = defaultState(); refresh(); viewer.frameAll(); }, { run: true, tip: "Das Modell aus Schritt 2 neu laden" }),
      button("IFC öffnen", null, { disabled: true, tip: NOT_IN_DEMO }), button("model.json öffnen", null, { disabled: true, tip: NOT_IN_DEMO })),
    h("span", "IDS"), h("span", sim.ids.file ? `${sim.ids.file}   (${idsWord})` : "keine"),
    h("div.row", button("Wählen", null, { disabled: true, tip: NOT_IN_DEMO }), button("Neu", null, { disabled: true, tip: NOT_IN_DEMO }),
      button("Bearbeiten", null, { disabled: true, tip: NOT_IN_DEMO }))));

  // ── Linke Spalte ───────────────────────────────────────────────────────────
  const paletteBox = h("div.col.hidden", { style: { gap: "4px" } });
  const lensBar = segments([["schaltzustand", "Schaltzustand", "Unter Spannung in der Farbe des Sektors, spannungslos grau"],
    ["objekttyp", "Objekttyp", "Jeder FDK-Objekttyp in einer eigenen Farbe; die Legende zeigt einen Typ allein"]],
  lens, key => { lens = key; paletteBox.classList.toggle("hidden", key !== "objekttyp"); refresh(); });
  const paletteSelect = h("select.line", { style: { flex: 1 } },
    Object.entries(palettes).map(([id, p]) => h("option", { value: id }, p.name)));
  paletteSelect.onchange = () => { paletteId = paletteSelect.value; refresh(); };
  const legend = h("div.col", { style: { gap: "2px" } });
  paletteBox.append(h("div.row", h("span.muted", "Farben"), paletteSelect), legend);
  const switchList = h("div.col", { style: { gap: "2px" } });
  const sectorList = h("div.col", { style: { gap: "2px" } });
  const checkCard = h("div.card.col", { style: { gap: "6px" } });
  const left = h("div.left", heading("Ansicht"), h("div", lensBar), paletteBox,
    heading("Schaltgeräte"), switchList, heading("Sektoren"), sectorList, heading("Prüfung"), checkCard);

  const devices = [...ix.switchable].sort((a, b) => natural(a.name, b.name));
  const rows = {};
  (function buildSwitches() {
    if (!devices.length) { switchList.appendChild(muted("Keine Schaltgeräte.")); return; }
    const types = [...new Set(devices.map(d => d.type || ""))].sort();
    for (const t of types) {
      if (types.length > 1) switchList.appendChild(muted(t));
      for (const d of devices.filter(x => (x.type || "") === t)) {
        const sw = toggle(d.name, !isOpen(state, d.gid), on => { state[d.gid] = on ? "closed" : "open"; refresh(); });
        const dot = h("span.dot");
        const word = h("span.word");
        rows[d.gid] = { sw, dot, word };
        switchList.appendChild(h("div.switchrow", sw, dot, word));
      }
    }
    switchList.appendChild(h("div.row", { style: { marginTop: "6px" } },
      button("Grundstellung", () => { state = defaultState(); refresh(); }, { small: true, tip: "Jedes Schaltgerät zurück in die Stellung, die das Modell vorgibt" }),
      button("Logiktabelle", () => logic.open(), { small: true, tip: "Alle Kombinationen der Stellungen als Tabelle; eine Zeile wählen stellt sie hier ein" })));
  })();

  // ── Mitte und rechts ───────────────────────────────────────────────────────
  const names = {};
  for (const e of sim.model.elements) names[e.gid] = e.name;
  const viewer = viewer3d(sim.geometry, names, gid => select(gid));
  const hint = h("div.hint", sim.warnings.join("\n"));
  const dock = h("div.logic.hidden");
  const centre = h("div.centre", viewer, sim.warnings.length ? hint : null, dock);

  const tree = treeTable({
    headers: ["Bezeichnung", "Entity"], roots: sim.structure, kids: n => n.c, widths: [250, null],
    open: n => EXPANDED.includes(n.k),
    cells: n => {
      const paint = n.g && ix.elements[n.g] ? paintOf(ix.elements[n.g]) : null;
      const sq = paint ? h("span.sq", { style: squareStyle(paint) }) : null;
      return [h("span", { style: { color: QUIET.includes(n.k) ? "var(--muted)" : null, fontWeight: n.k === "group" ? 600 : null } }, sq, n.n),
        h("span.muted", n.l)];
    },
    rowtip: n => (n.g ? `${n.l}\n${n.g}` : n.l),
    onselect: n => select(n.g || "", true),
    ondouble: n => n.g && viewer.frameElement(n.g),
  });
  const filter = h("input.line", { placeholder: "Filtern nach Bezeichnung oder Entity …", style: { flex: 1 } });
  filter.oninput = () => {
    const needle = filter.value.trim().toLowerCase();
    tree.setFilter(needle ? n => n.n.toLowerCase().includes(needle) || (n.l || "").toLowerCase().includes(needle) : null);
  };
  const inspector = h("div.inspector");
  const right = h("div.right",
    heading("Struktur"),
    h("div.row", filter, button("Aufklappen", () => tree.expandAll(), { small: true, tip: "Alle Äste öffnen" }),
      button("Zuklappen", () => tree.collapseAll(true), { small: true, tip: "Alle Äste schliessen, die obersten bleiben offen" })),
    h("div.col", { style: { flex: 1.2, minHeight: 0 } }, tree),
    heading("Auswahl"), inspector);
  page.appendChild(h("div.sim3", left, centre, right));

  const st = data.steps.simulation;
  page.appendChild(navBar(st.status === "done" ? `Erledigt: ${st.summary}` : "", "step", [
    button("Ansicht als Bild", () => {
      const a = h("a", { href: viewer.snapshot(), download: `${data.id}_ansicht.png` });
      document.body.appendChild(a); a.click(); a.remove();
    }),
    button("Zurück zu Schritt 2", () => show("mapping")),
  ]));

  function squareStyle([hex, opacity]) {
    const alpha = Math.max(0.35, Math.min(1, opacity));
    const rim = blend(hex, "#000000", 0.26);
    return { background: `color-mix(in srgb, ${hex} ${Math.round(alpha * 100)}%, transparent)`,
      outline: `1px solid color-mix(in srgb, ${rim} ${Math.round(Math.min(1, 2 * alpha) * 100)}%, transparent)`, outlineOffset: "-1px" };
  }

  // ── Auswahl und Inspektor ──────────────────────────────────────────────────
  function select(gid, fromTree) {
    selected = gid || null;
    viewer.highlight(selected);
    if (!fromTree) tree.select(n => n.g === selected, true);
    renderInspector();
  }

  function pathTo(gid) {
    for (const root of sim.structure) {
      const stack = [[root, [root]]];
      while (stack.length) {
        const [node, chain] = stack.pop();
        if (node.g === gid) return chain;
        for (const c of [...(node.c || [])].reverse()) stack.push([c, chain.concat([c])]);
      }
    }
    return [];
  }

  function renderInspector() {
    const el = selected && ix.elements[selected];
    if (!el) {
      inspector.replaceChildren(h("div.muted", "Nichts ausgewählt. Klick auf ein Bauteil in der 3D-Ansicht oder in der Struktur."));
      return;
    }
    const gid = el.gid;
    const sector = ix.sectorOfMember(gid);
    const drive = ix.driveOf(gid);
    const own = ix.portsOf[gid] || [];
    const power = own.filter(p => (p.systemType || POWER) === POWER);
    const es = current.elementState[gid];
    const liveColour = paintOf(el)[0] || "var(--live)";
    const flash = on => (on ? `<span style="color:${liveColour}">●</span> unter Spannung` : "spannungsfrei");
    const rows = [];
    const group = t => rows.push(`<tr><td class="g" colspan="2">${esc(t)}</td></tr>`);
    const row = (k, v, raw) => rows.push(`<tr><td class="k">${esc(k)}</td><td>${raw ? v : esc(v)}</td></tr>`);
    group("Aus dem IFC");
    row("Bezeichnung", el.name);
    row("Objekttyp", el.type || "");
    row("FDK", el.fdk || "keine");
    row("Entity", el.predefined ? `${el.class}, ${el.predefined}` : el.class);
    const chain = pathTo(gid);
    if (chain.length > 1) row("Struktur", chain.slice(0, -1).map(n => n.n).join(" › "));
    if (sector) row("Sektor", sector.name);
    if (el.insulating) row("Trennstelle", "ohne Trennmesser, keine Stellung, leitet nie");
    if (drive) row("Antriebssystem", (drive.members || []).map(ix.name).join(", "));
    if (own.length) row("Ports", own.map(p => esc(`${p.name}: ${p.flow || "ohne Richtung"}, ${p.systemType || POWER}`)).join("<br>"), true);
    row("GUID", gid);
    group("Aus Simulation und Bedienung");
    if (el.switchable) row("Stellung", isOpen(state, gid) ? "offen" : "geschlossen");
    row("Zustand", es === LIVE ? flash(true) : es === DEAD ? "spannungsfrei" : "ohne Leistungsports", true);
    if (power.length) row("Spannung", power.map(p => `${esc(p.name)} ${flash(current.live.has(p.id))}`).join("<br>"), true);
    inspector.innerHTML = `<table>${rows.join("")}</table>`;
  }

  // ── Prüfkarte ──────────────────────────────────────────────────────────────
  function renderCheck(flashIt) {
    const rules = sim.ids.rules, r = sim.result;
    checkCard.replaceChildren();
    if (!rules) { checkCard.append(muted("Keine IDS geladen.")); return; }
    checkCard.append(h("div", { style: { fontWeight: 600 } }, rules.title), muted(`${rules.specs.length} Regeln`));
    if (r) {
      const bar = h("div.resultbar");
      for (const [tone, n] of [["step", r.passed], ["error", r.failed], ["warn", r.untested]]) {
        if (n) bar.appendChild(h("span", { style: { flex: n, background: `var(--${tone})` } }));
      }
      checkCard.append(bar, h("div", `${r.passed} von ${r.total} Regeln erfüllt` +
        (r.failed ? `, ${r.failed} verletzt` : "") + (r.untested ? `, ${r.untested} ungeprüft` : "")));
    }
    checkCard.append(h("div.row",
      r ? button("Bericht", () => idsReportDialog(sim, data, gid => select(gid)), { run: true, small: true }) : null,
      button("IDS", () => idsRulesDialog(rules), { small: true, tip: "Die Regeln der IDS ansehen" }),
      r ? button("Erneut prüfen", () => renderCheck(true), { small: true, tip: "Die Prüfung ist vorberechnet, das Ergebnis bleibt gleich" }) : null));
    if (flashIt) { checkCard.style.borderColor = "var(--accent)"; setTimeout(() => { checkCard.style.borderColor = ""; }, 400); }
  }

  // ── Neu zeichnen ───────────────────────────────────────────────────────────
  function refresh() {
    current = simulate3(ix, state);
    const colours = {};
    for (const el of sim.model.elements) colours[el.gid] = paintOf(el);
    viewer.paint(colours);
    for (const d of devices) {
      const closed = !isOpen(state, d.gid);
      const { sw, dot, word } = rows[d.gid];
      sw.set(closed);
      sw.dataset.tip = closed ? "geschlossen, Klick öffnet" : "offen, Klick schliesst";
      const live = current.elementState[d.gid] === LIVE;
      dot.classList.toggle("on", live);
      dot.style.background = live ? stateColour(d)[0] : "transparent";
      dot.dataset.tip = live ? "unter Spannung" : "spannungsfrei";
      word.textContent = closed ? "geschlossen" : "offen";
    }
    sectorList.replaceChildren();
    if (!ix.sectors.length) sectorList.appendChild(muted("Keine Sektoren."));
    for (const s of [...ix.sectors].sort((a, b) => natural(a.name, b.name))) {
      const on = current.sectorState[s.gid] === LIVE;
      const feeders = on ? switchesFeeding(ix, state, s.gid).map(ix.name).sort() : [];
      const dot = h("span.dot" + (on ? ".on" : ""), { tip: on ? "unter Spannung" : "spannungsfrei",
        style: on ? { background: s.colour || GREY } : { borderColor: s.colour || GREY } });
      const text = s.name + (on && feeders.length ? `, hängt an ${feeders.join(", ")}` : !on ? ", spannungsfrei" : "");
      sectorList.appendChild(h("div.sectorrow", dot, h("span", { class: on ? "" : "muted" }, text)));
    }
    legend.replaceChildren();
    if (lens === "objekttyp") {
      for (const key of sim.types) {
        legend.appendChild(h("div.legendrow" + (focus === key ? ".chosen" : focus ? ".dim" : ""), {
          tip: `${key}: ein Klick zeigt diesen Objekttyp im Modell in Farbe und alle anderen grau; ein zweiter Klick zeigt wieder alle`,
          onclick: () => { focus = focus === key ? null : key; refresh(); },
        }, h("span.sq", { style: { background: typeColour(key) } }), `${sim.typeNames[key] || key}  (${sim.typeCounts[key] || 0})`));
      }
    }
    tree.render();
    renderInspector();
    logic.follow();
  }

  // ── Logiktabelle ───────────────────────────────────────────────────────────
  const logic = (function () {
    let built = null, floating = null;
    function build() {
      if (devices.length > MAX_COMBINED) {
        return { problem: `${devices.length} Schaltgeräte ergeben ${2 ** devices.length} Kombinationen; die Logiktabelle zeigt höchstens ${MAX_COMBINED} Schaltgeräte.` };
      }
      const n = devices.length;
      const sectors = [...ix.sectors].sort((a, b) => natural(a.name, b.name));
      const rowsLive = [];
      for (let number = 0; number < 2 ** n; number++) {
        const s = {};
        devices.forEach((d, i) => { s[d.gid] = (number >> (n - 1 - i)) & 1 ? "closed" : "open"; });
        const r = simulate3(ix, s);
        rowsLive.push(sectors.map(sec => r.sectorState[sec.gid] === LIVE));
      }
      return { n, sectors, rowsLive };
    }
    const rowOf = s => devices.reduce((acc, d) => acc * 2 + (isOpen(s, d.gid) ? 0 : 1), 0);
    function table() {
      built = built || build();
      const box = h("div.col", { style: { flex: 1, minHeight: 0 } });
      if (built.problem) { box.appendChild(muted(built.problem)); return box; }
      const { n, sectors, rowsLive } = built;
      const defaultRow = rowOf(defaultState());
      const ground = blend(colour("surface"), colour("text"), 0.16);
      const t = h("table.grid", { style: { width: "auto" } });
      t.appendChild(h("thead", h("tr", h("th", ""), h("th", ""),
        devices.map(d => h("th", { tip: `${d.name}: 1 geschlossen, 0 offen` }, d.name)),
        sectors.map(s => h("th", { tip: `${s.name}: 1 unter Spannung, 0 spannungsfrei` }, s.name)))));
      const body = h("tbody");
      rowsLive.forEach((live, r) => {
        const tr = h("tr", { "data-row": r },
          h("th", { style: { color: "var(--muted)", fontWeight: "normal" } }, String(r + 1)),
          h("td", { style: { color: "var(--muted)" } }, r === defaultRow ? "Grundstellung" : ""),
          devices.map((d, i) => {
            const on = (r >> (n - 1 - i)) & 1;
            return h("td" + (on ? ".on" : ""), { style: on ? { background: ground } : { color: "var(--muted)" } }, on ? "1" : "0");
          }),
          live.map((on, i) => h("td" + (on ? ".on" : ""), {
            style: on ? { background: blend(sectors[i].colour || GREY, "#ffffff", SHADE), color: colour("ink") } : { color: "var(--muted)" },
          }, on ? "1" : "0")));
        tr.addEventListener("click", () => {
          devices.forEach((d, i) => { state[d.gid] = (r >> (n - 1 - i)) & 1 ? "closed" : "open"; });
          refresh();
        });
        body.appendChild(tr);
      });
      t.appendChild(body);
      box.appendChild(h("div.tablewrap", t));
      return box;
    }
    function follow() {
      const row = rowOf(state);
      for (const host of [dock, floating && floating.querySelector(".dbody")]) {
        if (!host) continue;
        host.querySelectorAll("tr.sel").forEach(tr => tr.classList.remove("sel"));
        const tr = host.querySelector(`tr[data-row="${row}"]`);
        if (tr) { tr.classList.add("sel"); tr.scrollIntoView({ block: "nearest" }); }
      }
    }
    function docked() {
      dock.replaceChildren(h("div.row", h("span.heading", { style: { flex: 1 } }, "Logiktabelle"),
        button("Als Fenster lösen", () => { dock.classList.add("hidden"); windowed(); }, { small: true, tip: "Die Logiktabelle in ein eigenes Fenster nehmen" }),
        button("Schliessen", () => dock.classList.add("hidden"), { small: true })), table());
      dock.classList.remove("hidden");
      follow();
    }
    function windowed() {
      floating = dialog("Logiktabelle", table(), { wide: true, onclose: () => { floating = null; },
        buttons: [["Im Hauptfenster anzeigen", close => { close(); docked(); }], ["Schliessen", null, true]] });
      follow();
    }
    return { open: windowed, follow };
  })();

  page.onshow = () => requestAnimationFrame(() => viewer.start());
  page.dispose = () => viewer.dispose();
  renderCheck(false);
  refresh();
  return page;
}
