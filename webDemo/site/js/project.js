/* Die Projektansicht (app/projectview.py): Seitenleiste mit Konfiguration,
   Schritten und Arbeitsständen; rechts der gewählte Schritt oder die Konfiguration. */
"use strict";

const NOT_IN_DEMO = "In der Demo nicht verfügbar";

function projectView(data) {
  const page = h("div.project");
  const content = h("div.content");
  const views = {};
  let current = null;

  const cards = {};
  const sidebar = h("div.sidebar",
    h("div.heading", "Projekt"),
    h("div.pname", data.name),
    h("div.muted", `Variante ${data.variantName}`, h("br"), `Ordner ${data.id}`),
    h("div", button("Projektordner öffnen", null, { small: true, disabled: true, tip: NOT_IN_DEMO })));
  cards.config = h("div.card.click", { onclick: () => show("config") },
    h("div.bold", "Konfiguration"),
    h("div.muted", data.ownVariant ? `eigene Kopie, aus ${data.variantName}` : `Vorgabe ${data.variantName}`));
  sidebar.append(cards.config, h("div.heading", { style: { marginTop: "8px" } }, "Schritte"));
  STEPS.forEach((step, i) => {
    const st = data.steps[step];
    const tone = st.status === "done" ? "step" : st.status === "stale" ? "warn" : "muted";
    const word = STEP_STATUS_WORDS[st.status] || st.status;
    const status = h("div.cardstatus", { style: { color: `var(--${tone})` } });
    // «n verletzt» in der Fehlerfarbe, der Rest in der Farbe des Status
    const text = st.summary ? `${word}: ${st.summary}` : word;
    append(status, violated(text));
    cards[step] = h("div.card.click.stepcard", { onclick: () => show(step), tip: STEP_SUBTITLES[step] },
      h("span.num." + (st.status === "done" ? "done" : st.status === "stale" ? "stale" : "open"), String(i + 1)),
      h("div", h("div.bold", STEP_TITLES[step]), status));
    sidebar.appendChild(cards[step]);
  });
  sidebar.append(
    h("div.row", { style: { marginTop: "8px" } }, h("span.heading", { style: { flex: 1 } }, "Arbeitsstände"),
      button("Sichern", null, { small: true, disabled: true, tip: NOT_IN_DEMO }),
      button("Bereinigen", null, { small: true, disabled: true, tip: NOT_IN_DEMO })),
    h("div", { style: { flex: 1, minHeight: "80px", border: "1px solid var(--border)", background: "var(--surface)" } }),
    h("div.row", button("Zurück zu diesem Stand", null, { small: true, disabled: true }),
      button("Löschen", null, { small: true, disabled: true })));
  page.append(sidebar, content);

  function show(key) {
    if (current === key) return;
    if (current && views[current] && views[current].onhide) views[current].onhide();
    current = key;
    for (const [k, c] of Object.entries(cards)) c.classList.toggle("active", k === key);
    if (!views[key]) {
      const build = { schema: schemaStep, mapping: mappingStep, simulation: simulationStep, config: configPage }[key];
      views[key] = build(data, show);
    }
    content.replaceChildren(views[key]);
    if (views[key].onshow) views[key].onshow();
  }
  page.context = () => current;
  page.onshow = () => { if (current && views[current] && views[current].onshow) views[current].onshow(); };
  page.dispose = () => { for (const v of Object.values(views)) if (v.dispose) v.dispose(); };
  show(STEPS.includes(data.currentStep) ? data.currentStep : "schema");
  return page;
}

/** Der Kopf eines Schritts: «1  Schema aus DXF» und ein Untertitel. */
function stepHeader(title, sub) {
  return h("div.header", h("h2", title), sub ? h("div.sub", sub) : null);
}

/** Eine Zeile «Name  Pfad  Wählen» wie FileRow. */
function pathRow(label, path) {
  return h("div.pathrow", h("span", label),
    h("input.line", { value: path || "", readonly: true, placeholder: "keine Datei" }),
    button("Wählen", null, { disabled: true, tip: NOT_IN_DEMO }));
}

/** Die Leiste unten: Status links, Knöpfe rechts. */
function navBar(status, tone, buttons) {
  return h("div.navbar", h("span.status", { style: { color: cssColour(tone) } }, violated(status || "")), buttons);
}

/** Ein Text, in dem «n verletzt» in der Fehlerfarbe steht. */
function violated(text) {
  return text.split(/(\d+ verletzt)/).map(p =>
    (/^\d+ verletzt$/.test(p) ? h("span", { style: { color: "var(--error)" } }, p) : p));
}

// ── Konfiguration ────────────────────────────────────────────────────────────

/** mapping.csv als Tabelle (Trennzeichen «;»). */
function csvTable(text) {
  const rows = (text || "").split(/\r?\n/).filter(l => l.trim()).map(l => l.split(";"));
  if (!rows.length) return muted("Keine mapping.csv.");
  const [head, ...body] = rows;
  return h("div.tablewrap", h("table.grid",
    h("thead", h("tr", head.map(c => h("th", c)))),
    h("tbody", body.map(r => h("tr", head.map((_, i) => h("td", { tip: r[i] || null }, r[i] || "")))))));
}

function configPage(data, show) {
  const c = data.config;
  const box = h("div.col", { style: { flex: 1, minHeight: 0, gap: "10px" } });
  box.context = "config";
  const own = c.own;
  const card = h("div.card",
    h("div", { style: { fontSize: "15px", fontWeight: 600, color: own ? "var(--accent)" : null } },
      own ? "Eigene Konfiguration des Projekts" : `Vorgabe ${c.name}`),
    h("div.muted", { style: { margin: "4px 0 8px" } }, own
      ? `Abgeleitet von der Vorgabe ${c.basedOn || c.name}, abgelegt unter config/variant/ und mit jedem Arbeitsstand gesichert. ` +
        "Die drei Dateien unten sind hier veränderbar; eine gespeicherte Änderung setzt die betroffenen Schritte auf veraltet."
      : `Unverändert aus variants/${c.id}/. Die App schreibt dort nie hinein. Um etwas anzupassen, legt „Im Projekt anpassen“ ` +
        "eine Kopie unter config/variant/ an; das Projekt läuft dann auf dieser Kopie."),
    h("div.row", own ? [button("Zurück zur Vorgabe", null, { small: true, disabled: true, tip: NOT_IN_DEMO }),
      button("Als neue Vorgabe ablegen", null, { small: true, disabled: true, tip: NOT_IN_DEMO })]
      : button("Im Projekt anpassen", null, { run: true, disabled: true, tip: NOT_IN_DEMO }),
    h("span.spacer"), button("Ordner öffnen", null, { small: true, disabled: true, tip: NOT_IN_DEMO })));
  const sim = data.simulation;
  const idsTab = () => h("div.col.pad", { style: { flex: 1, minHeight: 0 } },
    h("div.row", h("span.muted", { style: { flex: 1 } }, c.ids ? `${c.ids.name}, buildingSMART IDS 1.0` : "Die Variante nennt keine IDS (simulation.ids)."),
      button("Regeln anzeigen", () => sim && sim.ids.rules && idsRulesDialog(sim.ids.rules), { small: true, tip: "Die Regeln der IDS, wie Schritt 3 sie liest" })),
    codePane(c.ids && c.ids.text));
  const fileColumn = (title, hint, text, step, label) => h("div.col", { style: { flex: 1, minHeight: 0 } },
    h("div.row", h("span.bold", { style: { flex: 1 } }, title), button(label, () => show(step), { small: true })),
    muted(hint), codePane(text, "Noch nicht geschrieben."));
  const projectTab = () => h("div.row.pad", { style: { flex: 1, minHeight: 0, alignItems: "stretch", gap: "12px" } },
    fileColumn("config/edits.json", "Die Setzungen aus Schritt 1: Rollen, Sektoren, Schlüssel, alles von Hand Gesetzte.",
      data.files.editsJson, "schema", "In Schritt 1 bearbeiten"),
    fileColumn("config/plant.yaml", "Die Anlagenkonfiguration für Schritt 2, von Schritt 1 geschrieben.",
      data.files.plantYaml, "mapping", "In Schritt 2 bearbeiten"));
  box.append(card, tabs([
    ["variant.yaml", () => h("div.col.pad", { style: { flex: 1, minHeight: 0 } }, codePane(c.variant && c.variant.text))],
    ["mapping.csv", () => h("div.col.pad", { style: { flex: 1, minHeight: 0 } }, csvTable(c.mapping && c.mapping.text))],
    ["IDS", idsTab],
    ["Projektdateien", projectTab],
  ], { style: { flex: 1, minHeight: 0 } }));
  return box;
}
