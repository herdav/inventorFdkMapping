/* Der Reiter «Graph» (common/graphview.py): Adjazenzliste und Adjazenzmatrix
   einer Kantenmenge, pro Ebene (Bauteile, Ports) und Netz, auf Wunsch gerichtet. */
"use strict";

const GRAPH_LEVELS = { element: "Bauteile", port: "Ports" };
const GRAPH_SINGULAR = { element: "Bauteil", port: "Port" };
const NETWORK_WORDS = { ELECTRICAL: "Leistung", CONTROL: "Steuerung" };
const READING = {
  false: "Lesart ungerichtet: jede Verbindung gilt in beide Richtungen. Die Liste nennt je Knoten, " +
    "mit wie vielen und mit welchen anderen Knoten er direkt verbunden ist (in der " +
    "Graphentheorie der Grad). In der Matrix steht 1, wo Zeile und Spalte verbunden sind; " +
    "sie ist symmetrisch.",
  true: "Lesart in Speiserichtung: eine Verbindung zeigt von der speisenden zur gespeisten Seite, " +
    "so wie sie geschrieben ist (der erste Port speist den zweiten). Die Liste nennt je Knoten, " +
    "was er speist und wovon er gespeist wird. In der Matrix steht 1, wo die Zeile die Spalte " +
    "speist.",
};
const DIRECTED_TIP = "Aus: jede Verbindung gilt in beide Richtungen, es zählt nur, wer mit wem verbunden ist.\n" +
  "An: nur von der speisenden zur gespeisten Seite, so wie die Verbindung geschrieben ist.";

/** Wie common.graph.adjacency_of: Knoten in natürlicher Reihenfolge, Nachbarn je Knoten. */
function adjacencyOf(edges, network, directed) {
  const pairs = new Set();
  for (const [a, b, n] of edges) {
    if (network && n !== network) continue;
    if (a === b) continue;
    pairs.add(a + "\u0000" + b);
    if (!directed) pairs.add(b + "\u0000" + a);
  }
  const near = {};
  for (const p of pairs) {
    const [a, b] = p.split("\u0000");
    (near[a] = near[a] || []).push(b);
    near[b] = near[b] || [];
  }
  const nodes = Object.keys(near).sort(natural);
  for (const n of nodes) near[n].sort(natural);
  const incoming = {};
  for (const n of nodes) incoming[n] = [];
  for (const n of nodes) for (const o of near[n]) incoming[o].push(n);
  for (const n of nodes) incoming[n].sort(natural);
  const total = nodes.reduce((s, n) => s + near[n].length, 0);
  return { nodes, near, incoming, edgeCount: directed ? total : total / 2 };
}

function graphView(edges, basis) {
  const box = h("div.col.pad", { style: { flex: 1, minHeight: 0 } });
  if (!edges) { box.appendChild(muted("Keine Verbindungen.")); return box; }
  const found = new Set();
  for (const level of Object.values(edges)) for (const e of level) if (e[2]) found.add(e[2]);
  const networks = Object.keys(NETWORK_WORDS).filter(n => found.has(n))
    .concat([...found].filter(n => !(n in NETWORK_WORDS)).sort());
  const state = { level: "element", network: networks[0] || null, directed: false };

  const level = h("select.line", ...Object.entries(GRAPH_LEVELS).map(([k, w]) => h("option", { value: k }, w)));
  level.onchange = () => { state.level = level.value; render(); };
  const network = h("select.line", { style: { minWidth: "210px" } },
    ...networks.map(n => h("option", { value: n }, `${NETWORK_WORDS[n] || n} (${n})`)),
    networks.length > 1 ? h("option", { value: "*" }, "alle Netze") : null);
  network.onchange = () => { state.network = network.value === "*" ? null : network.value; render(); };
  const several = networks.length > 1;
  const directed = toggle("Speiserichtung beachten (von → nach)", false, on => { state.directed = on; render(); }, DIRECTED_TIP);
  const summary = h("span.muted");
  box.appendChild(h("div.row", h("span", "Ebene"), level,
    several ? h("span", { style: { marginLeft: "8px" } }, "Netz") : null, several ? network : null,
    h("span", { style: { width: "8px" } }), directed, h("span.spacer"), summary));
  const listWrap = h("div.tablewrap");
  const matrixWrap = h("div.tablewrap");
  const t = tabs([["Adjazenzliste", listWrap], ["Adjazenzmatrix", matrixWrap]], { style: { flex: 1, minHeight: 0 } });
  const note = h("div.muted");
  box.append(t, note);

  function render() {
    const adj = adjacencyOf(edges[state.level] || [], state.network, state.directed);
    summary.textContent = `${adj.nodes.length} ${GRAPH_LEVELS[state.level]}, ${adj.edgeCount} Kanten`;
    note.textContent = `${READING[state.directed]}  ${basis || ""}`.trim();
    const what = GRAPH_SINGULAR[state.level];
    const titles = state.directed ? [what, "speist", "wird gespeist von"] : [what, "Anzahl Nachbarn", "verbunden mit"];
    const list = h("table.grid", h("thead", h("tr", titles.map(x => h("th", x)))));
    const body = h("tbody");
    for (const n of adj.nodes) {
      const cells = state.directed ? [n, adj.near[n].join(", "), adj.incoming[n].join(", ")]
        : [n, String(adj.near[n].length), adj.near[n].join(", ")];
      body.appendChild(h("tr", cells.map((c, i) => h("td" + (i === 1 && !state.directed ? ".center" : ""), c))));
    }
    list.appendChild(body);
    listWrap.replaceChildren(list);

    const relation = state.directed ? "speist" : "verbunden mit";
    const m = h("table.grid", { style: { width: "auto" } });
    m.appendChild(h("thead", h("tr", h("th"), adj.nodes.map(n =>
      h("th", { style: { writingMode: "vertical-rl", transform: "rotate(180deg)", padding: "8px 2px", textAlign: "left" } }, n)))));
    const mb = h("tbody");
    adj.nodes.forEach((a, i) => {
      const set = new Set(adj.near[a]);
      mb.appendChild(h("tr", h("th", { style: { position: "sticky", left: 0 } }, a), adj.nodes.map((b, j) => {
        const on = set.has(b);
        return h("td.center", {
          tip: `${a} ${relation} ${b}: ${on ? "ja" : "nein"}`,
          style: on ? { background: "color-mix(in srgb, var(--accent) 43%, transparent)" }
            : { color: "var(--muted)", background: i === j ? "var(--raised)" : "var(--surface)" },
        }, on ? "1" : "0");
      })));
    });
    m.appendChild(mb);
    matrixWrap.replaceChildren(m);
  }
  render();
  return box;
}
