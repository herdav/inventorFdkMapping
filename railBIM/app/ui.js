// ui.js — the panels and the two dialogs. Reads state, writes nothing; every
// change goes through the callbacks handed in by main.js.
//
// Wording: no dashes, no middle dots, no arrows in what the user reads.
// Separate with a comma or a colon, otherwise write the sentence. A live
// element gets a bolt, a dead one gets nothing.

import { switchesFeeding } from './simulate.js';
import { describeFacet } from './ids.js';

const $ = id => document.getElementById(id);

/** S_2 before S_10, and Sektor A before Sektor B. */
const byName = (a, b) => String(a.name).localeCompare(String(b.name), 'de', { numeric: true });

const CARDINALITY = { required: 'erforderlich', prohibited: 'verboten', optional: 'optional' };
const CARDINALITY_CLASS = { required: 'ok', prohibited: 'fehl', optional: 'neutral' };
const MARK = { pass: '✓', fail: '✗', untested: '?' };

// --- header ----------------------------------------------------------------

export function setHeader(model) {
  document.title = `railbim.net: ${model.model.name}`;
  $('kopf-modell').textContent = model.model.name ?? 'ohne Namen';
}

/** The models that lie under models/, plus whatever the user opens. */
export function renderCatalogue(entries, currentId, onChange) {
  const box = $('modellwahl');
  box.replaceChildren(...entries.map(e => el('option', { value: e.id, selected: e.id === currentId }, e.name)));
  box.hidden = entries.length === 0;
  box.onchange = () => onChange(entries.find(e => e.id === box.value));
}

/** Mark the catalogue as showing none of its entries: a picked file wins. */
export function clearCatalogueSelection() {
  $('modellwahl').selectedIndex = -1;
}

export function onFile(onIfc, onIds) {
  wire('ifc-oeffnen', 'ifc-datei', onIfc);
  wire('ids-laden', 'ids-datei', onIds);
}

function wire(buttonId, inputId, onPick) {
  const input = $(inputId);
  $(buttonId).onclick = () => input.click();
  input.onchange = () => {
    const file = input.files?.[0];
    input.value = '';                 // so the same file can be opened twice
    if (file) onPick(file);
  };
}

export function setBusy(busy) {
  for (const id of ['modellwahl', 'ifc-oeffnen', 'ids-laden', 'reset']) $(id).disabled = busy;
  document.body.style.cursor = busy ? 'progress' : '';
}

export function setHint(s) { $('hinweis').textContent = s; }

// --- columns ---------------------------------------------------------------

const LIMITS = { min: 220, max: 640 };

/**
 * The two grips between the columns and the stage. Drag to resize, the width
 * is remembered per browser. Nothing else in the layout has to know.
 */
export function enableResizing() {
  for (const [asideId, gripId, key, grows] of [
    ['links', 'griff-links', 'railbim.breite.links', 1],
    ['rechts', 'griff-rechts', 'railbim.breite.rechts', -1],
  ]) {
    const aside = $(asideId);
    const grip = $(gripId);
    const saved = Number(remember(key));
    if (saved) aside.style.width = clamp(saved) + 'px';

    grip.onpointerdown = down => {
      down.preventDefault();
      grip.setPointerCapture(down.pointerId);
      grip.classList.add('aktiv');
      const startX = down.clientX;
      const startW = aside.getBoundingClientRect().width;
      const move = ev => { aside.style.width = clamp(startW + grows * (ev.clientX - startX)) + 'px'; };
      const up = () => {
        grip.removeEventListener('pointermove', move);
        grip.removeEventListener('pointerup', up);
        grip.classList.remove('aktiv');
        remember(key, parseInt(aside.style.width, 10));
      };
      grip.addEventListener('pointermove', move);
      grip.addEventListener('pointerup', up);
    };
  }
}

const clamp = w => Math.min(LIMITS.max, Math.max(LIMITS.min, w));

function remember(key, value) {
  try {
    if (value === undefined) return localStorage.getItem(key);
    localStorage.setItem(key, String(value));
  } catch { /* private window, blocked storage: the width just is not kept */ }
  return null;
}

// --- left column -----------------------------------------------------------

/** The colour schemes. In code they are lenses; on screen they are views. */
export function renderViews(lenses, current, onChange) {
  $('ansichten').replaceChildren(...lenses.map(l =>
    el('button', { type: 'button', className: l.id === current ? 'aktiv' : '', onclick: () => onChange(l.id) }, l.label)));
}

/**
 * One toggle per switching device, grouped by object type once there is more
 * than one type. Twenty switches stay a list, not a wall.
 */
export function renderSwitches(index, state, sim, onToggle) {
  const devices = index.model.elements.filter(e => e.switchable).sort(byName);
  const types = [...new Set(devices.map(d => d.type))].sort();
  const out = [];

  for (const type of types) {
    if (types.length > 1) out.push(el('div', { className: 'gruppe-titel' }, type));
    for (const d of devices.filter(x => x.type === type)) {
      const closed = state[d.gid] !== 'open';
      const toggle = el('input', { type: 'checkbox', role: 'switch', className: 'kippe', checked: closed });
      toggle.onchange = () => onToggle(d.gid, toggle.checked ? 'closed' : 'open');
      out.push(el('label', { className: 'geraet' },
        toggle,
        el('span', { className: 'name', title: d.name }, d.name),
        live(sim.elementState.get(d.gid) === 'LIVE'),
        el('span', { className: 'stellung' }, closed ? 'geschlossen' : 'offen')));
    }
  }
  $('schalter').replaceChildren(...(out.length ? out : [muted('Keine Schaltgeräte.')]));
}

export function renderSectors(index, state, sim) {
  const rows = [...index.sectors].sort(byName).map(s => {
    const on = sim.sectorState.get(s.gid) === 'LIVE';
    const feeders = switchesFeeding(index, state, s.gid)
      .map(g => index.elements.get(g)?.name).sort().join(', ');
    const dot = el('span', { className: 'punkt' });
    dot.style.background = s.colour ?? '#8c8f93';
    return el('div', { className: 'zeile' }, dot,
      el('span', { className: 'text' }, s.name + (on && feeders ? `, hängt an ${feeders}` : '')),
      live(on));
  });
  $('sektoren').replaceChildren(...(rows.length ? rows : [muted('Keine Sektoren.')]));
}

// --- check panel and dialogs -----------------------------------------------

/**
 * The small card in the left column. Three states: nothing loaded (hidden),
 * an IDS loaded but not run, and a report at hand.
 */
export function renderCheckPanel(ids, report, on) {
  const section = $('pruefung');
  const box = $('pruefung-inhalt');
  if (!ids) {
    section.hidden = true;
    box.replaceChildren();
    return;
  }
  const card = el('div', { className: 'ids-karte' },
    el('div', { className: 'titel' }, ids.title),
    muted(`${ids.specs.length} Regeln`));

  if (report) {
    const { total, passed, failed, untested } = report.summary;
    const bar = el('div', { className: 'balken' });
    for (const [cls, n] of [['pass', passed], ['fail', failed], ['untested', untested]]) {
      if (!n) continue;
      const part = el('div', { className: cls });
      part.style.flex = String(n);
      bar.append(part);
    }
    card.append(bar, el('div', {},
      `${passed} von ${total} Regeln erfüllt`
      + (failed ? `, ${failed} verletzt` : '')
      + (untested ? `, ${untested} ungeprüft` : '')));
    card.append(el('div', { className: 'knoepfe' },
      el('button', { type: 'button', className: 'primaer', onclick: on.showReport }, 'Bericht'),
      el('button', { type: 'button', onclick: on.showRules }, 'Regeln'),
      el('button', { type: 'button', className: 'leise', onclick: on.run }, 'Erneut prüfen')));
  } else {
    card.append(el('div', { className: 'knoepfe' },
      el('button', { type: 'button', className: 'primaer', onclick: on.run }, 'Prüfung starten'),
      el('button', { type: 'button', onclick: on.showRules }, 'Regeln')));
  }
  box.replaceChildren(card);
  section.hidden = false;
}

/** What the IDS asks, rule by rule, before anything is checked. */
export function openIdsDialog(ids, onRun) {
  const dialog = $('ids-dialog');
  const meta = [
    ids.version ? ['Version', ids.version] : null,
    ids.date ? ['Datum', ids.date] : null,
    ids.author ? ['Autor', ids.author] : null,
    ids.purpose ? ['Zweck', ids.purpose] : null,
    ids.milestone ? ['Meilenstein', ids.milestone] : null,
    ids.ifcVersions.length ? ['IFC', ids.ifcVersions.join(', ')] : null,
    ['Regeln', String(ids.specs.length)],
  ].filter(Boolean);

  const rules = ids.specs.map((spec, i) => el('div', { className: 'regel-karte' },
    el('div', { className: 'regel-titel' },
      el('span', { className: 'nummer' }, String(i + 1)),
      el('span', {}, spec.name)),
    spec.description ? el('div', { className: 'regel-text' }, spec.description) : null,
    el('div', { className: 'regel-fluss' },
      facetColumn('Gilt für', spec.applicability, false, occurrence(spec)),
      facetColumn('Verlangt', spec.requirements, true, null)),
    spec.instructions ? el('div', { className: 'regel-text' }, spec.instructions) : null));

  dialog.replaceChildren(
    el('div', { className: 'fenster-kopf' },
      el('div', {}, el('h3', {}, ids.title), ids.description ? el('p', {}, ids.description) : null),
      el('button', { type: 'button', className: 'schliessen', 'aria-label': 'Schliessen', onclick: () => dialog.close() }, '×')),
    el('div', { className: 'fenster-inhalt' },
      el('div', { className: 'meta' }, ...meta.map(([k, v]) => el('div', {}, el('span', {}, k + ': '), el('b', {}, v)))),
      el('div', { className: 'regeln' }, ...rules)),
    el('div', { className: 'fenster-fuss' },
      el('button', { type: 'button', className: 'leise', onclick: () => dialog.close() }, 'Schliessen'),
      el('button', { type: 'button', className: 'primaer', onclick: () => { dialog.close(); onRun(); } }, 'Prüfung starten')));
  dialog.showModal();
}

/** Only say something about the count when the IDS actually limits it. */
function occurrence(spec) {
  const parts = [];
  if (spec.minOccurs > 0) parts.push(`mindestens ${spec.minOccurs}`);
  if (spec.maxOccurs !== 'unbounded') parts.push(`höchstens ${spec.maxOccurs}`);
  return parts.length ? `Anzahl: ${parts.join(', ')}` : null;
}

function facetColumn(heading, facets, withCardinality, note) {
  const items = facets.length
    ? facets.map(f => facetView(f, withCardinality))
    : [muted('alle Objekte')];
  return el('div', { className: 'facetten' }, el('h4', {}, heading), ...items,
    note ? muted(note) : null);
}

function facetView(entry, withCardinality) {
  const d = describeFacet(entry.facet);
  const chips = d.values.map(v => el('span', { className: 'chip' + (d.type === 'pattern' ? ' code' : '') }, v));
  return el('div', { className: 'facette' + (d.type === 'broken' ? ' kaputt' : '') },
    withCardinality && entry.cardinality
      ? el('span', { className: 'chip kardinalitaet ' + CARDINALITY_CLASS[entry.cardinality] }, CARDINALITY[entry.cardinality])
      : null,
    el('div', { className: 'subjekt' }, d.subject),
    d.constraint ? el('div', { className: 'bedingung' }, d.constraint) : null,
    chips.length ? el('div', { className: 'chips' }, ...chips) : null,
    entry.instructions ? el('div', { className: 'bedingung' }, entry.instructions) : null);
}

/** The result, rule by rule. A click on a name selects the object in 3D. */
export function openReportDialog(report, modelName, onSelect) {
  const dialog = $('bericht-dialog');
  const { total, passed, failed, untested } = report.summary;

  const rules = report.specs.map(spec => {
    const inner = [];
    if (spec.description) inner.push(el('p', {}, spec.description));
    if (spec.note) inner.push(el('p', {}, spec.note));
    if (spec.failures.length) {
      inner.push(el('ul', { className: 'verstoesse' }, ...spec.failures.map(bad =>
        el('li', {},
          el('button', { type: 'button', className: 'ziel', onclick: () => { dialog.close(); onSelect(bad.gid); } }, bad.name),
          ': ' + bad.reason))));
    }
    const counts = spec.status === 'untested' ? 'ungeprüft' : `${spec.passed} von ${spec.applicable}`;
    return el('details', { className: 'regel ' + spec.status, open: spec.status !== 'pass' },
      el('summary', {},
        el('span', { className: 'marke' }, MARK[spec.status]),
        el('span', { className: 'name' }, spec.name),
        el('span', { className: 'zahlen' }, counts)),
      inner.length ? el('div', { className: 'inhalt' }, ...inner) : null);
  });

  dialog.replaceChildren(
    el('div', { className: 'fenster-kopf' },
      el('div', {}, el('h3', {}, 'Prüfbericht'), el('p', {}, `${report.title}, geprüft an ${modelName}`)),
      el('button', { type: 'button', className: 'schliessen', 'aria-label': 'Schliessen', onclick: () => dialog.close() }, '×')),
    el('div', { className: 'fenster-inhalt' },
      el('div', { className: 'bilanz' },
        el('span', { className: 'chip ok' }, `${passed} erfüllt`),
        failed ? el('span', { className: 'chip fehl' }, `${failed} verletzt`) : null,
        untested ? el('span', { className: 'chip warn' }, `${untested} ungeprüft`) : null,
        el('span', { className: 'chip neutral' }, `${total} Regeln, ${report.entities} Objekte`)),
      ...rules),
    el('div', { className: 'fenster-fuss' },
      el('button', { type: 'button', className: 'primaer', onclick: () => dialog.close() }, 'Schliessen')));
  dialog.showModal();
}

// --- right column ----------------------------------------------------------

export function renderInspector(index, gid, state, sim) {
  const box = $('inspektor');
  if (!gid || !index.elements.has(gid)) {
    box.className = 'leer';
    box.textContent = 'Nichts ausgewählt.';
    return;
  }
  const item = index.elements.get(gid);
  const sector = index.sectors.find(s =>
    (s.members ?? []).includes(gid) || (s.serves ?? []).includes(gid));
  const drive = index.drives.find(d => d.drives === gid);
  const own = index.portsOf.get(gid) ?? [];

  const fromIfc = [
    ['Bezeichnung', item.name],
    ['Objekttyp', item.type],
    ['FDK', item.fdk ?? 'keine'],
    ['IFC-Klasse', item.predefined ? `${item.class}, ${item.predefined}` : item.class],
    sector ? ['Sektor', sector.name] : null,
    drive ? ['Antriebssystem', (drive.members ?? [])
      .map(g => index.elements.get(g)?.name).join(', ')] : null,
    own.length ? ['Ports', lines(own
      .map(p => `${p.name ?? p.id}: ${p.flow ?? 'ohne Richtung'}, ${p.systemType ?? 'ELECTRICAL'}`))] : null,
    ['GlobalId', gid],
  ];

  const power = own.filter(p => (p.systemType ?? 'ELECTRICAL') === 'ELECTRICAL');
  const zustand = sim.elementState.get(gid);
  const computed = [
    item.switchable ? ['Stellung', state[gid] === 'open' ? 'offen' : 'geschlossen'] : null,
    ['Zustand', zustand === 'LIVE' ? live(true) : zustand === 'DEAD' ? 'spannungsfrei' : 'ohne Leistungsports'],
    power.length ? ['Spannung', lines(power
      .map(p => el('span', {}, p.name ?? p.id, live(sim.live.has(p.id)))))] : null,
    item.note ? ['Hinweis', item.note] : null,
  ];

  const table = el('table', { className: 'eigenschaften' });
  group(table, 'Aus dem IFC', fromIfc);
  group(table, 'Aus Simulation und Bedienung', computed);
  box.className = '';
  box.replaceChildren(table);
}

function group(table, heading, rows) {
  const present = rows.filter(Boolean);
  if (!present.length) return;
  const head = table.insertRow();
  head.append(el('th', { colSpan: 2, className: 'gruppe' }, heading));
  for (const [k, v] of present) {
    const tr = table.insertRow();
    tr.append(el('th', {}, k));
    tr.insertCell().append(v);
  }
}

/** Several values under one label, one per line. */
function lines(items) {
  return el('div', { className: 'zeilen' }, ...items.map(i => el('div', {}, i)));
}

// --- helpers ---------------------------------------------------------------

/** A bolt for a live element, nothing at all for a dead one. */
function live(on) {
  if (!on) return el('span', { className: 'blitz-platz' });
  const svg = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
  svg.setAttribute('viewBox', '0 0 24 24');
  svg.setAttribute('class', 'blitz');
  svg.setAttribute('role', 'img');
  svg.setAttribute('aria-label', 'unter Spannung');
  const path = document.createElementNS('http://www.w3.org/2000/svg', 'path');
  path.setAttribute('d', 'M13 2 4 14h6l-1 8 9-12h-6z');
  svg.append(path);
  return svg;
}

/** document.createElement with props and children; null children are skipped. */
function el(tag, props = {}, ...children) {
  const node = document.createElement(tag);
  for (const [k, v] of Object.entries(props)) {
    if (k.startsWith('aria-') || k === 'role') node.setAttribute(k, v);
    else if (k === 'open' && !v) continue;
    else node[k] = v;
  }
  for (const c of children) {
    if (c == null || c === false) continue;
    node.append(c);
  }
  return node;
}

function muted(s) {
  return el('div', { className: 'leer' }, s);
}
