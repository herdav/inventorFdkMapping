// simulate.js — two-valued reachability over the power network.
//
// LIVE / DEAD is a statement about the *sector concept*, not about a work
// site. Earthing happens in the field with earthing rods and is deliberately
// not modelled.

import { POWER, adjacency, reach, isOpen } from './graph.js';

export const LIVE = 'LIVE';
export const DEAD = 'DEAD';
export const OUTSIDE = 'AUSSERHALB';   // no power ports at all — masts, footings

export function simulate(index, state) {
  const adj = adjacency(index, state, POWER);
  const live = reach(adj, index.model.feeds);

  const elementState = new Map();
  for (const el of index.model.elements) {
    const own = (index.portsOf.get(el.gid) ?? [])
      .filter(p => (p.systemType ?? POWER) === POWER);
    if (own.length === 0) { elementState.set(el.gid, OUTSIDE); continue; }
    elementState.set(el.gid, own.some(p => live.has(p.id)) ? LIVE : DEAD);
  }

  // A sector is live exactly when its origin port is live. That port is the
  // IfcRelAssignsToProduct target — the one relation the whole thing rests on.
  const sectorState = new Map();
  for (const s of index.sectors) {
    const on = s.originPort ? live.has(s.originPort) : false;
    sectorState.set(s.gid, on ? LIVE : DEAD);
    for (const gid of s.members ?? []) elementState.set(gid, on ? LIVE : DEAD);
    for (const gid of s.serves ?? []) elementState.set(gid, on ? LIVE : DEAD);
  }

  return { live, elementState, sectorState };
}

/** Which single switches take this sector off tension? */
export function switchesFeeding(index, state, sectorGid) {
  const out = [];
  for (const el of index.model.elements) {
    if (!el.switchable || isOpen(state, el.gid)) continue;
    const probe = { ...state, [el.gid]: 'open' };
    if (simulate(index, probe).sectorState.get(sectorGid) === DEAD) out.push(el.gid);
  }
  return out;
}

/**
 * Islands: with every switch closed, what is still not reachable from the
 * feed? Those elements hang on nothing — a modelling error, not a state.
 */
export function islands(index) {
  const allClosed = {};
  const { elementState } = simulate(index, allClosed);
  return index.model.elements
    .filter(e => elementState.get(e.gid) === 'DEAD')
    .map(e => e.gid);
}
