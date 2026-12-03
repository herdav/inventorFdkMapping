/* Die Hilfe (app/help): alle Dokumente im GitHub-Stil, links der Baum mit den
   Kapiteln.  F1 öffnet sie beim Kapitel der aktuellen Seite. */
"use strict";

function openHelp(target) {
  const docs = DEMO.data.help.documents;
  const overlay = h("div.overlay");
  const box = h("div.dialog.wide", { style: { width: "min(1400px, 96vw)", height: "92vh" } });
  const nav = h("nav");
  const pane = h("div.doc");
  const close = () => overlay.remove();
  overlay.close = close;
  overlay.addEventListener("mousedown", e => { if (e.target === overlay) close(); });
  box.append(h("div.dhead", h("h3", "Hilfe"), h("span.spacer"), button("Schliessen", close, { small: true })),
    h("div.help", { style: { flex: 1, minHeight: 0, borderTop: "1px solid var(--border)" } }, nav, pane));
  overlay.appendChild(box);
  document.body.appendChild(overlay);

  function show(path, anchor) {
    const doc = docs.find(d => d.path === path) || docs[0];
    pane.innerHTML = `<article class="markdown-body">${doc.html}</article>`;
    nav.replaceChildren();
    for (const d of docs) {
      nav.appendChild(h("div" + (d === doc ? ".on" : ""), { onclick: () => show(d.path) }, d.title));
      if (d === doc) {
        pane.querySelectorAll("h2[id]").forEach(hd =>
          nav.appendChild(h("div.sub", { onclick: () => hd.scrollIntoView() }, hd.textContent)));
      }
    }
    const goal = anchor && pane.querySelector(`[id="${CSS.escape(anchor)}"]`);
    if (goal) goal.scrollIntoView(); else pane.scrollTop = 0;
  }

  pane.addEventListener("click", e => {
    const a = e.target.closest("a[href]");
    if (!a) return;
    const href = a.getAttribute("href");
    if (/^[a-z]+:/i.test(href)) { a.target = "_blank"; a.rel = "noopener"; return; }
    e.preventDefault();
    const [path, anchor] = href.split("#");
    if (!path) { const goal = pane.querySelector(`[id="${CSS.escape(anchor)}"]`); if (goal) goal.scrollIntoView(); return; }
    if (docs.some(d => d.path === path)) show(path, anchor);
  });

  const [path, anchor] = (target || "README.md").split("#");
  show(path, anchor);
}
