/* Die Dialoge von Schritt 3 (ifcSimulation/gui/dialogs.py): die Regeln der IDS
   und der Prüfbericht; dazu ein Fenster für einen Bericht in Markdown. */
"use strict";

const MARK = { pass: "✓", fail: "✗", untested: "?" };
const MARK_TONE = { pass: "step", fail: "error", untested: "warn" };
const CARDINALITY_TONE = { required: "step", prohibited: "error" };

function chip(text, tone, opts = {}) {
  const el = h(opts.link ? "a.chip" : "span.chip", {
    class: [tone ? "tone-" + tone : "", opts.mono ? "mono" : ""].join(" "),
    href: opts.link || null, target: opts.link ? "_blank" : null, rel: opts.link ? "noopener" : null,
    tip: opts.link ? `${text} in der Dokumentation von buildingSMART` : null,
  }, text);
  return el;
}

function facetColumn(title, entries, withCardinality, note) {
  const col = h("div", h("div.heading", title));
  if (!entries.length) col.appendChild(muted("alle Objekte"));
  for (const e of entries) {
    const subject = h("span", { style: { color: e.type === "broken" ? "var(--warn)" : null } }, e.subject);
    col.appendChild(h("div.facet", h("div.subj", subject,
      withCardinality && e.cardinality ? chip(e.cardinality, CARDINALITY_TONE[e.cardinality] || "muted") : null)));
    const chips = h("div.chips");
    if (e.type === "broken") chips.appendChild(h("span.muted", e.constraint));
    else if (e.type === "exists") chips.appendChild(h("span.muted", "ist gesetzt"));
    else {
      const lead = { enum: "eines von", pattern: "Pattern" }[e.type];
      if (lead) chips.appendChild(h("span.muted", lead));
      if (e.values.length) for (const v of e.values) chips.appendChild(chip(v.text, null, { mono: v.mono, link: v.link }));
      else chips.appendChild(h("span.muted", e.constraint));
      if (e.predefined) {
        chips.appendChild(h("span.muted", "mit PredefinedType"));
        if (e.predefined.values.length) e.predefined.values.forEach(v => chips.appendChild(chip(v)));
        else chips.appendChild(h("span.muted", e.predefined.wanted));
      }
    }
    col.appendChild(chips);
    if (e.instructions) col.appendChild(muted(e.instructions));
  }
  if (note) col.appendChild(muted(note));
  return col;
}

/** Was die IDS verlangt, Regel für Regel.  focus: Nummer einer Regel ab 0. */
function idsRulesDialog(rules, focus) {
  const reading = "Lesart: Applicability nennt die Objekte, auf die eine Regel zutrifft, Requirements, " +
    "was an ihnen stimmen muss. Ein Kästchen ist ein erlaubter Wert, „eines von“ eine Auswahl, Pattern ein " +
    "regulärer Ausdruck, „ist gesetzt“ verlangt nur, dass der Wert da ist. " +
    "<span style='color:var(--step)'>required</span> muss so vorhanden sein, " +
    "<span style='color:var(--error)'>prohibited</span> darf nicht vorhanden sein, " +
    "<span style='color:var(--muted)'>optional</span> gilt, wenn der Wert da ist.";
  const body = h("div.col", { style: { gap: "10px" } },
    h("div.row", h("span.muted", { style: { whiteSpace: "pre-wrap" } }, rules.meta.map(([k, v]) => `${k}: ${v}`).join("   ")), info(reading)));
  const cards = rules.specs.map((s, i) => {
    const card = h("div.card.rule" + (i === focus ? ".active" : ""),
      h("div", { html: `<span style="color:var(--muted)">${i + 1}</span>&nbsp;&nbsp;<b>${esc(s.name)}</b>` }),
      s.description ? muted(s.description) : null,
      h("div.facets", facetColumn("Applicability", s.applicability, false, s.occurrence),
        facetColumn("Requirements", s.requirements, true, null)),
      s.instructions ? muted(s.instructions) : null);
    body.appendChild(card);
    return card;
  });
  dialog(rules.title, body, { wide: true, info: rules.description ? esc(rules.description) : null });
  if (focus !== undefined && cards[focus]) requestAnimationFrame(() => cards[focus].scrollIntoView({ block: "start" }));
}

/** Das Ergebnis, Regel für Regel.  Ein Klick auf ein Objekt wählt es, einer auf die Regel zeigt sie in der IDS. */
function idsReportDialog(sim, data, onselect) {
  const r = sim.result;
  const summary = h("div.row.wrap", chip(`${r.passed} erfüllt`, "step"),
    r.failed ? chip(`${r.failed} verletzt`, "error") : null,
    r.untested ? chip(`${r.untested} ungeprüft`, "warn") : null,
    chip(`${r.total} Regeln, ${r.entities} Objekte`, "muted"));
  const roots = r.specs.map((s, i) => ({ kind: "rule", i, s,
    kids: [].concat(s.note ? [{ kind: "note", text: s.note }] : [],
      s.failures.map(f => ({ kind: "fail", f }))) }));
  const tree = treeTable({
    headers: ["Regel", "Ergebnis"], roots, kids: n => n.kids, widths: [600, null],
    open: n => n.kind === "rule" && n.s.status !== "pass",
    cells: n => {
      if (n.kind === "rule") return [h("span", { style: { color: `var(--${MARK_TONE[n.s.status]})`, cursor: "pointer" }, tip: "Klick zeigt die Regel in der IDS" },
        `${MARK[n.s.status]}  ${n.s.name}`), n.s.status === "untested" ? "ungeprüft" : `${n.s.passed} von ${n.s.applicable}`];
      if (n.kind === "note") return [h("span.muted", n.text), ""];
      return [h("span", { style: { cursor: "pointer" } }, `${n.f.name}: ${n.f.reason}`), ""];
    },
    onselect: n => {
      if (n.kind === "fail") onselect(n.f.gid);
      if (n.kind === "rule" && sim.ids.rules) idsRulesDialog(sim.ids.rules, n.i);
    },
  });
  const buttons = [];
  if (data.reports.checkReport) buttons.push(["pruefbericht.md öffnen", () => markdownDialog("pruefbericht.md", data.reports.checkReport)]);
  buttons.push(["Schliessen", null, true]);
  const overlay = dialog("Prüfbericht", h("div.col", { style: { flex: 1, minHeight: "300px" } }, summary, tree),
    { wide: true, subtitle: `${r.title}, geprüft an ${sim.modelName}`, buttons });
  // Der Bericht bleibt offen und lässt das Modell dahinter sehen
  overlay.style.background = "rgba(0,0,0,.2)";
}

function markdownDialog(title, html) {
  dialog(title, h("div.markdown-body", { html: html || "", style: { padding: "8px 4px", maxWidth: "none" } }), { wide: true });
}
