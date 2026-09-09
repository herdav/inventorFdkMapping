// graph.js — turns model.json into a port graph.
//
// Two networks live in the same model: ELECTRICAL (power) and CONTROL.
// They must never touch. An edge is only ever drawn between ports of the
// same systemType — including the internal edge inside a component.

export const POWER = 'ELECTRICAL';

/** Index the model once. Everything else works on this. */
export function buildIndex(model) {
  const elements = new Map(model.elements.map(e => [e.gid, e]));
  const ports = new Map(model.ports.map(p => [p.id, p]));

  const portsOf = new Map();               // gid -> port[]
  for (const p of model.ports) {
    if (!portsOf.has(p.el)) portsOf.set(p.el, []);
    portsOf.get(p.el).push(p);
  }

  const groups = new Map(model.groups.map(g => [g.gid, g]));
  const sectors = model.groups.filter(g => g.kind === 'sector');
  const drives = model.groups.filter(g => g.kind === 'drive');

  return { model, elements, ports, portsOf, groups, sectors, drives };
}

/** The switch positions the model ships with. Anything unnamed is closed. */
export function defaultState(model) {
  return { ...(model.defaultState ?? {}) };
}

export function isOpen(state, gid) {
  return state[gid] === 'open';
}

/**
 * Adjacency for one network.
 *
 * Nodes are port ids plus one synthetic node per element ("el:<gid>").
 * Routing the internal edges through that element node keeps a busbar with
 * four ports at four edges instead of six, and it reads the same way in the
 * debugger as the component does on the drawing.
 */
export function adjacency(index, state, systemType = POWER) {
  const adj = new Map();
  const link = (a, b) => {
    if (!adj.has(a)) adj.set(a, new Set());
    if (!adj.has(b)) adj.set(b, new Set());
    adj.get(a).add(b);
    adj.get(b).add(a);
  };

  // external edges — the wiring from plant.yaml
  for (const c of index.model.connections) {
    if ((c.systemType ?? POWER) !== systemType) continue;
    link(c.a, c.b);
  }

  // internal edges — the component itself
  for (const [gid, ports] of index.portsOf) {
    const el = index.elements.get(gid);
    const own = ports.filter(p => (p.systemType ?? POWER) === systemType);
    if (own.length < 2) continue;
    if (el?.switchable && isOpen(state, gid)) continue;   // open = edge missing
    if (el?.predefined === 'INSULATOR') continue;         // an insulator never conducts
    for (const p of own) link(p.id, 'el:' + gid);
  }

  return adj;
}

/** Breadth-first search from a set of start nodes. */
export function reach(adj, starts) {
  const seen = new Set();
  const queue = [];
  for (const s of starts) {
    if (adj.has(s) && !seen.has(s)) { seen.add(s); queue.push(s); }
  }
  for (let i = 0; i < queue.length; i++) {
    for (const next of adj.get(queue[i]) ?? []) {
      if (seen.has(next)) continue;
      seen.add(next);
      queue.push(next);
    }
  }
  return seen;
}
