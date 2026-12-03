/* Die Startseite (app/startpage.py, app/flow.py): Ablaufdiagramm und Projektliste. */
"use strict";

const STEPS = ["schema", "mapping", "simulation"];
const STEP_TITLES = { schema: "Schema aus DXF", mapping: "FDK-Mapping", simulation: "Simulation und Prüfung" };
const STEP_SUBTITLES = {
  schema: "Topologie aus der Zeichnung, Verknüpfungen setzen, plant.yaml",
  mapping: "IFC nach FDK anreichern, Ports, Sektoren, Baugruppe",
  simulation: "Schaltzustände im 3D-Modell, Prüfung gegen die IDS",
};
const STEP_STATUS_WORDS = { open: "offen", done: "erledigt", stale: "veraltet" };
const VARIANT_FILES = "variant.yaml, mapping.csv, IDS";
const FLOW_INPUTS = { schema: "Anlagenschema als DXF", mapping: "Modell als IFC4X3_ADD2" };
const FLOW_HANDOVER = { schema: ["plant.yaml"], mapping: ["IFC nach FDK", "<Name>_fdk.ifc", "model.json"] };
const FLOW_OUTPUTS = { schema: "schema.json, schema.svg, Bericht", mapping: "Bericht",
  simulation: "Prüfbericht, Szenario, Ansicht als Bild" };

function flowDiagram() {
  const W = 1400, LABEL = 125, ARROW = 40, HEIGHTS = [34, 36, 66, 40], GAP = 24;
  const ys = [];
  let y = 0;
  for (const hgt of HEIGHTS) { ys.push(y); y += hgt + GAP; }
  const total = y - GAP + 2;
  const s = svg("svg", { class: "flow", viewBox: `0 0 ${W} ${total}`, "font-size": "13" });
  const defs = svg("defs", {}, svg("marker", { id: "arrowhead", viewBox: "0 0 10 10", refX: "9", refY: "5",
    markerWidth: "7", markerHeight: "7", orient: "auto-start-reverse" },
    svg("path", { d: "M0,1 L10,5 L0,9 z", fill: "var(--muted)" })));
  s.appendChild(defs);
  ["Konfiguration", "Eingabe", "Schritt", "Ergebnis"].forEach((name, i) =>
    s.appendChild(svg("text", { x: 0, y: ys[i] + HEIGHTS[i] / 2 + 5, fill: "var(--muted)", "font-weight": "600" }, name)));

  const unit = (W - LABEL - 4 * ARROW) / (3 + 2 * 0.58);
  const cols = [];
  let x = LABEL;
  STEPS.forEach((step, i) => {
    cols.push({ step, x, w: unit });
    x += unit + ARROW;
    if (i < 2) { cols.push({ hand: step, x, w: unit * 0.58 }); x += unit * 0.58 + ARROW; }
  });

  const line = (x1, y1, x2, y2) => s.appendChild(svg("line", { x1, y1, x2, y2, stroke: "var(--muted)",
    "stroke-width": 1, "marker-end": "url(#arrowhead)" }));
  const detail = (key, kind, title) => () => {
    const text = DEMO.data.flow.details[key] || "";
    dialog(title, h("div", text.split("\n\n").map(p => h("p", { style: { margin: "0 0 10px" } }, p))),
      { subtitle: DEMO.data.flow.kinds[kind], narrow: false });
  };
  function box(key, kind, title, rx, ry, rw, rh, fill, stroke, lines, opts = {}) {
    const g = svg("g", { class: "box", onclick: detail(key, kind, title) });
    g.appendChild(svg("rect", { x: rx, y: ry, width: rw, height: rh, fill, stroke, "stroke-width": opts.sw || 1 }));
    if (opts.number) {
      g.appendChild(svg("circle", { cx: rx + 26, cy: ry + rh / 2, r: 12, fill: "var(--accent)" }));
      g.appendChild(svg("text", { x: rx + 26, y: ry + rh / 2 + 4.5, "text-anchor": "middle", fill: "var(--on_accent)" }, opts.number));
      g.appendChild(svg("text", { x: rx + 50, y: ry + rh / 2 + 5, fill: "var(--text)", "font-weight": "600", "font-size": "14" }, lines[0]));
    } else {
      lines.forEach((l, i) => g.appendChild(svg("text", { x: rx + rw / 2, y: ry + rh / 2 + 5 + (i - (lines.length - 1) / 2) * 17,
        "text-anchor": "middle", fill: "var(--text)" }, l)));
    }
    s.appendChild(g);
  }
  box("variant", "variant", VARIANT_FILES, LABEL, ys[0], W - LABEL - 2, HEIGHTS[0], "var(--surface)", "var(--border)",
    [`${VARIANT_FILES}: Vorgabe der Variante oder eigene Kopie des Projekts`]);
  cols.forEach((c, i) => {
    const sy = ys[2];
    if (c.step) {
      const n = STEPS.indexOf(c.step) + 1;
      box("step:" + c.step, "step", `Schritt ${n}: ${STEP_TITLES[c.step]}`, c.x, sy, c.w, HEIGHTS[2],
        "var(--surface)", "var(--accent)", [STEP_TITLES[c.step]], { number: n, sw: 1.5 });
      const vx = c.x + c.w * 0.86;
      line(vx, ys[0] + HEIGHTS[0] + 2, vx, sy - 2);
      if (FLOW_INPUTS[c.step]) {
        const iw = c.w * 0.62;
        box("input:" + c.step, "input", FLOW_INPUTS[c.step], c.x, ys[1], iw, HEIGHTS[1],
          "color-mix(in srgb, var(--input) 18%, var(--surface))", "var(--input)", [FLOW_INPUTS[c.step]]);
        line(c.x + iw / 2, ys[1] + HEIGHTS[1] + 2, c.x + iw / 2, sy - 2);
      }
      box("output:" + c.step, "output", FLOW_OUTPUTS[c.step], c.x, ys[3], c.w, HEIGHTS[3], "var(--surface)", "var(--border)", [FLOW_OUTPUTS[c.step]]);
      line(c.x + c.w / 2, sy + HEIGHTS[2] + 2, c.x + c.w / 2, ys[3] - 2);
    } else {
      const hh = 56, hy = sy + (HEIGHTS[2] - hh) / 2;
      box("handover:" + c.hand, "handover", FLOW_HANDOVER[c.hand].join(", "), c.x, hy, c.w, hh,
        "color-mix(in srgb, var(--accent) 22%, var(--surface))", "var(--accent)", FLOW_HANDOVER[c.hand]);
    }
    if (i < cols.length - 1) line(c.x + c.w + 2, sy + HEIGHTS[2] / 2, cols[i + 1].x - 2, sy + HEIGHTS[2] / 2);
  });
  return s;
}

function startPage() {
  const page = h("div.start");
  page.context = () => "start";
  const top = h("div.top", h("h1", "ifcMapping"), flowDiagram());
  const list = h("div.projects");
  let selected = null;
  const open = h("button.btn", { onclick: () => selected && openProject(selected) }, "Öffnen");
  for (const p of DEMO.data.projects) {
    const states = STEPS.map((s, i) => `${i + 1} ${STEP_STATUS_WORDS[p.steps[s].status] || p.steps[s].status}`).join(" · ");
    const config = p.ownVariant ? `eigene Konfiguration, aus ${p.variantName}` : `Vorgabe ${p.variantName}`;
    const done = STEPS.every(s => p.steps[s].status === "done");
    const tone = done ? "var(--step)" : "var(--text)";
    const row = h("div.prow", { tip: `projects/${p.id}` },
      p.preview ? h("img", { src: p.preview, alt: "" }) : h("div.noimg"),
      h("div",
        h("div.pname", { style: { color: tone } }, p.name),
        h("div.pmeta", { style: { color: tone } }, `${states} · ${config} · projects/${p.id}`)));
    row.addEventListener("click", () => {
      list.querySelectorAll(".prow").forEach(r => r.classList.remove("sel"));
      row.classList.add("sel");
      selected = p.id;
    });
    row.addEventListener("dblclick", () => openProject(p.id));
    list.appendChild(row);
  }
  const notInDemo = "In der Demo nicht verfügbar";
  const zone = h("div.zone",
    h("div.row", h("span.heading", "Projekte"), h("span.spacer"),
      button("Neues Projekt", null, { run: true, disabled: true, tip: notInDemo }),
      button("Ordner öffnen", null, { disabled: true, tip: notInDemo })),
    list,
    h("div.row",
      h("span.muted", { style: { flex: 1 } }, "Projekte unter projects/ erscheinen von selbst, andere über „Ordner öffnen“. " +
        "Die Vorgaben unter variants/ verändert die App nie; ein Projekt passt sie in einer eigenen Kopie an."),
      button("Aus der Liste entfernen", null, { disabled: true, tip: notInDemo }),
      button("Projekt löschen", null, { disabled: true, tip: notInDemo }),
      open));
  page.append(top, zone);
  return page;
}
