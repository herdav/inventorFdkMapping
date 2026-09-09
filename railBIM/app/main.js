// main.js — wiring. Pick a model, read it, run the simulation, paint, repeat.
//
// Two ways in, one result: an .ifc is converted here in the browser by
// ifc.js, a ready-made model.json is taken as it stands. From `apply()`
// downwards nothing knows the difference.
//
// An IDS is a second, independent thing: loaded on request, shown first,
// run only when the user says so. A report belongs to the model it was run
// against and is dropped when the model changes; the IDS itself stays.

import { buildIndex, defaultState } from './graph.js';
import { simulate } from './simulate.js';
import { Viewer } from './viewer.js';
import { lenses } from './lenses/index.js';
import { loadIfc } from './ifc.js';
import { parseIds, runIds } from './ids.js';
import * as ui from './ui.js';

const viewer = new Viewer(document.getElementById('leinwand'));
viewer.onPick = gid => select(gid);

let model = null;
let index = null;
let state = {};
let selected = null;
let lensId = 'schaltzustand';
let entities = null;     // flat view of the IFC, only an IDS check needs it
let ids = null;          // the loaded specification
let report = null;       // its result against the current model

// --- loading ---------------------------------------------------------------

/** The models that ship with the site. No catalogue: file picker only. */
async function readCatalogue() {
  try {
    const res = await fetch('models/index.json');
    if (!res.ok) return [];
    return ((await res.json()).models ?? []).filter(e => e.id && e.file && e.name);
  } catch {
    return [];
  }
}

function fromCatalogue(entry) {
  return { label: entry.name, url: `models/${entry.file}` };
}

async function open(source) {
  ui.setBusy(true);
  ui.setHint(`${source.label} wird gelesen …`);
  try {
    await apply(source.file
      ? await loadIfc(await source.file.arrayBuffer(), stem(source.file.name))
      : await readUrl(source.url));
  } catch (err) {
    ui.setHint(`${source.label} konnte nicht gelesen werden: ${err.message}`);
    console.error(err);
  } finally {
    ui.setBusy(false);
  }
}

async function readUrl(url) {
  const res = await fetch(url);
  if (!res.ok) throw new Error(`HTTP ${res.status}`);
  if (/\.ifc$/i.test(url)) return loadIfc(await res.arrayBuffer(), stem(url));

  const loaded = await res.json();
  const placeholder = loaded.model.geometry === 'placeholder';
  return {
    model: loaded,
    geometry: null,
    glb: placeholder ? null : url.replace(/[^/]+$/, 'model.glb'),
    warnings: placeholder ? ['Platzhaltergeometrie, model.glb fehlt noch'] : [],
  };
}

async function apply(loaded) {
  viewer.clear();
  model = loaded.model;
  index = buildIndex(model);
  state = defaultState(model);
  selected = null;
  entities = loaded.entities ?? null;
  report = null;
  const warnings = [...loaded.warnings];

  ui.setHeader(model);
  ui.renderCheckPanel(ids, report, checkHandlers);
  if (loaded.geometry) {
    viewer.buildIfc(loaded.geometry);
  } else if (loaded.glb) {
    try {
      await viewer.loadGlb(loaded.glb);
    } catch {
      warnings.push(`${loaded.glb} fehlt, es bleibt bei Platzhaltergeometrie`);
      viewer.buildBoxes(model);
    }
  } else {
    viewer.buildBoxes(model);
  }

  ui.setHint(warnings.join('\n'));
  draw();
}

function stem(path) {
  return path.split(/[\\/]/).pop().replace(/\.[^.]+$/, '');
}

// --- checking --------------------------------------------------------------

const checkHandlers = {
  run: () => runCheck(),
  showRules: () => ui.openIdsDialog(ids, runCheck),
  showReport: () => report && ui.openReportDialog(report, model.model.name, select),
};

/** Read the IDS, show what it asks, and wait for the user to start. */
async function loadIds(file) {
  try {
    ids = parseIds(await file.text(), stem(file.name));
    report = null;
    ui.renderCheckPanel(ids, report, checkHandlers);
    ui.openIdsDialog(ids, runCheck);
    ui.setHint('');
  } catch (err) {
    ui.setHint(`${file.name} ist keine lesbare IDS: ${err.message}`);
    console.error(err);
  }
}

function runCheck() {
  if (!ids) return;
  if (!entities) {
    ui.setHint('Für die Prüfung muss ein IFC geladen sein, kein model.json.');
    return;
  }
  report = runIds(ids, entities);
  ui.renderCheckPanel(ids, report, checkHandlers);
  ui.openReportDialog(report, model.model.name, select);
}

// --- drawing ---------------------------------------------------------------

function select(gid) {
  selected = gid;
  draw();
}

function draw() {
  if (!model) return;
  const sim = simulate(index, state);
  const ctx = { index, state, sim };

  viewer.paint(model, lenses.find(l => l.id === lensId), ctx);
  viewer.highlight(selected);

  ui.renderViews(lenses, lensId, id => { lensId = id; draw(); });
  ui.renderSwitches(index, state, sim, (gid, pos) => {
    state = { ...state, [gid]: pos };
    draw();
  });
  ui.renderSectors(index, state, sim);
  ui.renderInspector(index, selected, state, sim);
}

// --- start -----------------------------------------------------------------

document.getElementById('reset').onclick = () => {
  if (!model) return;
  state = defaultState(model);
  draw();
};

ui.enableResizing();
ui.onFile(
  file => {
    ui.clearCatalogueSelection();
    open({ label: file.name, file });
  },
  file => loadIds(file),
);

const catalogue = await readCatalogue();
const wanted = new URLSearchParams(location.search).get('model');
const start = catalogue.find(e => e.id === wanted) ?? catalogue[0];

ui.renderCatalogue(catalogue, start?.id, entry => open(fromCatalogue(entry)));

if (start) await open(fromCatalogue(start));
else ui.setHint('models/index.json fehlt oder ist leer. Ein IFC lässt sich über „IFC öffnen“ wählen.');
