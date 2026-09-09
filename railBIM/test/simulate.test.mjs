// node --test          (Node 18+, keine Abhängigkeiten)
//
// Geprüft wird gegen testanlage.json, den handgeschriebenen Zwilling des
// IFC unter models/. Er liegt hier und nicht unter models/, weil er kein
// Modell der Seite ist, sondern die Vorlage der Tests: dieselben 26 Bauteile,
// aber mit ST_AD in Grundstellung offen — eine Angabe, die das IFC nicht führt.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';

import { buildIndex, defaultState } from '../app/graph.js';
import { simulate, islands } from '../app/simulate.js';

const model = JSON.parse(readFileSync(
  new URL('./testanlage.json', import.meta.url), 'utf8'));
const index = buildIndex(model);
const byName = n => index.model.elements.find(e => e.name === n).gid;
const sector = n => index.sectors.find(s => s.name === n).gid;

test('Grundstellung: alle drei Sektoren unter Spannung', () => {
  const sim = simulate(index, defaultState(model));
  for (const s of 'ABC') {
    assert.equal(sim.sectorState.get(sector('Sektor ' + s)), 'LIVE', 'Sektor ' + s);
  }
});

test('S_2 offen schaltet nur Sektor A frei', () => {
  const state = { ...defaultState(model), [byName('S_2')]: 'open' };
  const sim = simulate(index, state);
  assert.equal(sim.sectorState.get(sector('Sektor A')), 'DEAD');
  assert.equal(sim.sectorState.get(sector('Sektor B')), 'LIVE');
  assert.equal(sim.sectorState.get(sector('Sektor C')), 'LIVE');
  assert.equal(sim.elementState.get(byName('FD_A')), 'DEAD');
});

test('Rückspeisung: S_4 offen, Streckentrenner geschlossen — B bleibt unter Spannung', () => {
  const aus = { ...defaultState(model), [byName('S_4')]: 'open' };
  assert.equal(simulate(index, aus).sectorState.get(sector('Sektor B')), 'DEAD');

  const zu = { ...aus, [byName('ST_AD')]: 'closed' };
  assert.equal(simulate(index, zu).elementState.get(byName('FD_B')), 'LIVE',
    'FD_B wird über FD_A und den geschlossenen Streckentrenner gespeist');
});

test('Speisefeld offen macht die ganze Anlage spannungsfrei', () => {
  const state = { ...defaultState(model), [byName('S_1')]: 'open' };
  const sim = simulate(index, state);
  for (const s of 'ABC') {
    assert.equal(sim.sectorState.get(sector('Sektor ' + s)), 'DEAD');
  }
  assert.equal(sim.elementState.get(byName('SS_1')), 'DEAD');
});

test('Das Steuernetz führt keine Spannung', () => {
  const sim = simulate(index, defaultState(model));
  // Schalterschrank und Motorantriebe haben nur CONTROL-Ports
  assert.equal(sim.elementState.get(byName('SA_1')), 'AUSSERHALB');
  assert.equal(sim.elementState.get(byName('MA_1')), 'AUSSERHALB');
});

test('Keine Inseln: bei geschlossenen Schaltern hängt alles am Netz', () => {
  assert.deepEqual(islands(index), []);
});
