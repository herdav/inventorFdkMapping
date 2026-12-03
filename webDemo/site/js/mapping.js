/* Schritt 2 (fdkMapping/gui): Probelauf oder Lauf, plant.yaml, das IFC aus Revit
   als Baum und die model.json als Graph.  Die Läufe sind vorberechnet; «starten»
   spielt den Bericht ab, wie die App ihn schreibt. */
"use strict";

const MODEL_JSON_INTRO = "Das Ergebnis des letzten Laufs (kein Probelauf): der Graph aus Bauteilen, Ports und " +
  "Verbindungen, den Schritt 3 liest. Der Reiter „Modell (IFC-Eingang)“ zeigt dagegen das IFC aus Revit, " +
  "wie es vor dem Mapping ankommt.";
const MODEL_JSON_BASIS = "Grundlage sind die Verbindungen in connections[] der model.json. Auf der Ebene der Bauteile " +
  "verbindet eine Kante zwei Bauteile, deren Ports verbunden sind. Der Weg durch ein Bauteil " +
  "hindurch, etwa von in nach out eines geschlossenen Schalters, ist keine Verbindung und " +
  "erscheint nicht. Im Steuernetz speist der Schalterschrank den Antrieb.";

function modelTreeTab(mt) {
  const box = h("div.col.pad", { style: { flex: 1, minHeight: 0 } });
  box.appendChild(h("div.muted", "Das IFC aus Revit, wie es vor dem Mapping ankommt: jeder Typ mit seiner Zeile in " +
    "mapping.csv, jedes Vorkommnis mit Bezeichnung und GUID, abgeglichen mit plant.yaml. " +
    "Was ein Lauf daraus macht, zeigt der Reiter „model.json (Ergebnis)“."));
  if (!mt) { box.appendChild(muted("Kein Modell.")); return box; }
  const filter = h("input.line", { placeholder: "Filtern nach Bezeichnung, Typ oder GUID …", style: { flex: 1 } });
  const issues = h("input", { type: "checkbox" });
  const detail = h("div.muted", { style: { minHeight: "1.4em" } });
  const tree = treeTable({
    headers: mt.headers, roots: mt.items, kids: n => n.children, widths: [240, 320, 260, null],
    cells: n => n.cols.map((text, c) => {
      const t = (n.tint || {})[c];
      return h("span", { style: t ? { color: cssColour(t.fg), fontWeight: t.bold ? 600 : null } : null, tip: t && t.tip || null }, text);
    }),
    onselect: n => { detail.innerHTML = n.detail || ""; },
  });
  const apply = () => {
    const needle = filter.value.trim().toLowerCase();
    const only = issues.checked;
    if (!needle && !only) return tree.setFilter(null);
    tree.setFilter(n => {
      const t = (n.tint || {})[2];
      if (only && (!t || t.fg === "step")) return false;
      return !needle || n.cols.some(c => c.toLowerCase().includes(needle));
    });
  };
  filter.oninput = apply;
  issues.onchange = apply;
  box.append(
    h("div.row", filter,
      h("label.row", { style: { gap: "4px" }, tip: "Nur Typen und Vorkommnisse zeigen, die ein Hinweis, eine Warnung oder ein Fehler betrifft" }, issues, "nur Auffälligkeiten"),
      button("Aufklappen", () => tree.expandAll(), { small: true, tip: "Alle Typen öffnen" }),
      button("Zuklappen", () => tree.collapseAll(), { small: true, tip: "Alle Typen schliessen" })),
    h("div.muted", { html: mt.summary || "" }),
    tree, detail);
  return box;
}

function modelJsonTab(data) {
  const box = h("div.col.pad", { style: { flex: 1, minHeight: 0 } });
  const text = data.files.modelJson;
  let where = "model.json gibt es noch nicht; ein Lauf auf „Schreiben“ schreibt sie.";
  if (text) {
    try {
      const m = JSON.parse(text);
      where = `${data.mapping.files.out}/model.json   (${(m.elements || []).length} Bauteile, ` +
        `${(m.ports || []).length} Ports, ${(m.connections || []).length} Verbindungen)`;
    } catch (e) { where = "model.json ist kein gültiges JSON."; }
  }
  box.append(muted(MODEL_JSON_INTRO), h("div.row", h("span.muted", { style: { flex: 1 } }, where)),
    tabs([["Roh", () => h("div.col", { style: { flex: 1, minHeight: 0 } }, codePane(text, "Noch keine model.json. Ein Lauf auf „Schreiben“ schreibt sie."))],
      ["Graph", () => graphView(data.mapping.graph, MODEL_JSON_BASIS)]], { style: { flex: 1, minHeight: 0 } }));
  return box;
}

function mappingStep(data, show) {
  const page = h("div.col", { style: { flex: 1, minHeight: 0, gap: "10px" } });
  const mp = data.mapping;
  page.append(stepHeader("2  FDK-Mapping",
    "Reichert den IFC-Export nach dem Fachdatenkatalog an: Klassen, Property Sets, Ports, Sektoren, " +
    "Antriebssysteme, Baugruppe. Erst als Probelauf prüfen, dann schreiben."));
  if (!mp) { page.appendChild(muted("Kein IFC-Modell im Projekt.")); return page; }
  page.appendChild(h("fieldset.group.col", h("legend", "Dateien"),
    pathRow("IFC-Modell", mp.files.ifc), pathRow("plant.yaml", mp.files.plant), pathRow("mapping.csv", mp.files.mapping)));

  let dry = true, timer = null;
  const log = h("div.log");
  log.appendChild(h("span.muted", "Noch kein Lauf. Ein Probelauf zeigt, was geschähe, ohne Dateien zu schreiben."));
  const st = data.steps.mapping;
  const status = h("span.status");
  const setStatus = (text, tone) => { status.textContent = text; status.style.color = cssColour(tone); };
  if (st.status === "done") setStatus(`Erledigt: ${st.summary}`, "step");
  const bar = h("div", { style: { background: "var(--warn_ground)", color: "var(--warn)", padding: "6px 10px" } },
    "Probelauf: Es wird nichts geschrieben.");
  const run = h("button.btn.run");
  const modeSwitch = segments([
    ["dry", "Probelauf", "Rechnet alles durch und prüft die Konfiguration gegen das Modell, schreibt aber keine Datei"],
    ["write", "Schreiben", "Schreibt das angereicherte IFC, die model.json und den Bericht in den Ausgabeordner"]],
    "dry", key => { dry = key === "dry"; mode(); });
  const mode = () => {
    run.textContent = dry ? "Probelauf starten" : "Ausführen und schreiben";
    bar.classList.toggle("hidden", !dry);
  };
  run.onclick = () => {
    clearInterval(timer);
    const r = mp.runs[dry ? "dry" : "write"];
    log.replaceChildren();
    t.show(0);
    let i = 0;
    run.disabled = true;
    setStatus("Läuft …", "muted");
    timer = setInterval(() => {
      // Zeilen in kleinen Schüben, wie sie aus dem Lauf kommen
      for (let k = 0; k < 6 && i < r.lines.length; k++, i++) {
        const [level, text] = r.lines[i];
        log.appendChild(logPane([[level, text]]).firstChild);
      }
      log.scrollTop = log.scrollHeight;
      if (i >= r.lines.length) {
        clearInterval(timer);
        run.disabled = false;
        setStatus(r.summary, r.level);
      }
    }, 30);
  };
  mode();
  const t = tabs([
    ["Bericht", () => h("div.col", { style: { flex: 1, minHeight: 0 } }, log)],
    ["plant.yaml", () => h("div.col.pad", { style: { flex: 1, minHeight: 0 } }, codePane(data.files.plantYaml))],
    ["Modell (IFC-Eingang)", () => modelTreeTab(mp.modelTree)],
    ["model.json (Ergebnis)", () => modelJsonTab(data)],
  ], { style: { flex: 1, minHeight: 0 } });
  t.pages[2].head.dataset.tip = "Vorher: das IFC aus Revit, wie es ankommt, mit Typen, Vorkommnissen, Bezeichnungen, und was plant.yaml nennt, das es im Modell nicht gibt";
  t.pages[3].head.dataset.tip = "Nachher: die model.json des letzten Laufs, roh, als Adjazenzliste und als Adjazenzmatrix";
  page.append(h("div.row", modeSwitch, h("span.spacer"), run), bar, t);
  page.appendChild(h("div.navbar", status,
    button("Bericht öffnen", () => markdownDialog("bericht.md", data.reports.mappingReport), { disabled: !data.reports.mappingReport }),
    button("Ausgabeordner", null, { disabled: true, tip: NOT_IN_DEMO }),
    button("Zurück zu Schritt 1", () => show("schema")),
    button("Weiter zur Simulation", () => show("simulation"), { run: true })));
  page.dispose = () => clearInterval(timer);
  return page;
}
