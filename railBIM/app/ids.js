// ids.js — IDS 1.0 im Browser. Reads a buildingSMART Information Delivery
// Specification and holds the loaded IFC against it.
//
// The supported subset, stated here so nobody has to guess from the code:
//
//   facets        entity, attribute, property
//   restrictions  simpleValue, xs:enumeration, xs:pattern, xs:length,
//                 xs:minLength, xs:maxLength, xs:minInclusive, xs:maxInclusive,
//                 xs:minExclusive, xs:maxExclusive
//   cardinality   required, prohibited, optional
//   applicability minOccurs / maxOccurs on the number of matching objects
//
// classification, material and partOf are **not** implemented. A specification
// that uses one is reported as untested, never as passed — a green tick for a
// rule nobody checked is worse than no rule at all.
//
// What it checks against is `entities` from ifc.js: IFC class, PredefinedType,
// plain attributes and property sets, all as written in the file.

const CARDINALITIES = ['required', 'prohibited', 'optional'];
const UNSUPPORTED = ['classification', 'material', 'partOf'];

// --- parsing ---------------------------------------------------------------

/**
 * @param {string} xml   the .ids file
 * @returns {{title: string, description: string|null, specs: object[]}}
 */
export function parseIds(xml, fallbackTitle) {
  const doc = new DOMParser().parseFromString(xml, 'application/xml');
  const failure = doc.getElementsByTagName('parsererror')[0];
  if (failure) throw new Error('kein gültiges XML');

  const root = doc.documentElement;
  if (root?.localName !== 'ids') throw new Error(`Wurzelelement ist <${root?.localName}>, erwartet <ids>`);

  const info = kid(root, 'info');
  const specs = kids(kid(root, 'specifications') ?? root, 'specification').map(readSpec);
  if (!specs.length) throw new Error('keine <specification> enthalten');

  const field = name => textOf(info && kid(info, name));
  return {
    title: field('title') ?? fallbackTitle,
    description: field('description'),
    version: field('version'),
    author: field('author'),
    date: field('date'),
    purpose: field('purpose'),
    milestone: field('milestone'),
    copyright: field('copyright'),
    ifcVersions: [...new Set(specs.flatMap(sp => (sp.ifcVersion ?? '').split(/\s+/)).filter(Boolean))],
    specs,
  };
}

function readSpec(node) {
  const applicabilityNode = kid(node, 'applicability');
  const untested = [];

  const applicability = readFacets(applicabilityNode, untested)
    .map(f => ({ facet: f.facet, cardinality: 'required' }));
  const requirements = readFacets(kid(node, 'requirements'), untested)
    .map(f => ({
      facet: f.facet,
      cardinality: cardinalityOf(f.node),
      instructions: f.node.getAttribute('instructions') || null,
    }));

  return {
    name: node.getAttribute('name') || 'ohne Namen',
    description: node.getAttribute('description') || null,
    instructions: node.getAttribute('instructions') || null,
    ifcVersion: node.getAttribute('ifcVersion') || null,
    minOccurs: Number(applicabilityNode?.getAttribute('minOccurs') ?? 1),
    maxOccurs: applicabilityNode?.getAttribute('maxOccurs') ?? 'unbounded',
    applicability,
    requirements,
    untested,
  };
}

const facetNodes = parent => [...parent.children]
  .filter(c => ['entity', 'attribute', 'property', ...UNSUPPORTED].includes(c.localName));

function readFacets(parent, untested) {
  if (!parent) return [];
  return facetNodes(parent).map(node => {
    const facet = readFacet(node);
    const broken = facet.broken ?? [facet.name, facet.predefinedType, facet.value,
      facet.propertySet, facet.baseName].find(m => m?.broken)?.broken;
    if (broken && !untested.includes(broken)) untested.push(broken);
    return { node, facet: broken ? { ...facet, broken } : facet };
  });
}

function readFacet(node) {
  if (UNSUPPORTED.includes(node.localName)) {
    return { kind: node.localName, broken: `Facette <${node.localName}> wird nicht geprüft` };
  }
  if (node.localName === 'entity') {
    return {
      kind: 'entity',
      name: matcher(kid(node, 'name'), 'entity/name', true),
      predefinedType: matcher(kid(node, 'predefinedType'), 'entity/predefinedType', true),
    };
  }
  if (node.localName === 'attribute') {
    return {
      kind: 'attribute',
      name: matcher(kid(node, 'name'), 'attribute/name'),
      value: matcher(kid(node, 'value'), 'attribute/value'),
    };
  }
  return {
    kind: 'property',
    propertySet: matcher(kid(node, 'propertySet'), 'property/propertySet'),
    baseName: matcher(kid(node, 'baseName'), 'property/baseName'),
    value: matcher(kid(node, 'value'), 'property/value'),
    dataType: node.getAttribute('dataType') || null,
  };
}

function cardinalityOf(node) {
  const raw = node.getAttribute('cardinality');
  return CARDINALITIES.includes(raw) ? raw : 'required';
}

/**
 * An idsValue becomes a predicate plus a sentence that says what it wanted,
 * so a failing object can be told why in the report.
 */
function matcher(node, label, upper = false) {
  if (!node) return null;
  const fold = v => (upper ? String(v ?? '').toUpperCase() : String(v ?? ''));

  const simple = kid(node, 'simpleValue');
  if (simple) {
    const want = simple.textContent.trim();
    return { type: 'simple', values: [want], wanted: `„${want}“`, test: v => fold(v) === fold(want) };
  }

  const r = kid(node, 'restriction');
  if (!r) return { broken: `${label}: weder <simpleValue> noch <xs:restriction>` };

  const checks = [];
  const wanted = [];

  const enums = kids(r, 'enumeration').map(e => e.getAttribute('value') ?? '');
  if (enums.length) {
    checks.push(v => enums.some(w => fold(w) === fold(v)));
    wanted.push(`eines von ${enums.map(w => `„${w}“`).join(', ')}`);
  }

  const patterns = kids(r, 'pattern').map(e => e.getAttribute('value') ?? '');
  for (const p of patterns) {
    let re;
    try { re = new RegExp(`^(?:${p})$`, upper ? 'iu' : 'u'); }
    catch { return { broken: `${label}: Muster „${p}“ ist kein gültiger regulärer Ausdruck` }; }
    checks.push(v => re.test(String(v ?? '')));
    wanted.push(`Muster ${p}`);
  }

  for (const [tag, cmp, text] of [
    ['minInclusive', (v, w) => v >= w, 'mindestens'],
    ['maxInclusive', (v, w) => v <= w, 'höchstens'],
    ['minExclusive', (v, w) => v > w, 'grösser als'],
    ['maxExclusive', (v, w) => v < w, 'kleiner als'],
  ]) {
    const el = kid(r, tag);
    if (!el) continue;
    const bound = Number(el.getAttribute('value'));
    checks.push(v => Number.isFinite(Number(v)) && cmp(Number(v), bound));
    wanted.push(`${text} ${bound}`);
  }

  for (const [tag, cmp, text] of [
    ['length', (n, w) => n === w, 'genau'],
    ['minLength', (n, w) => n >= w, 'mindestens'],
    ['maxLength', (n, w) => n <= w, 'höchstens'],
  ]) {
    const el = kid(r, tag);
    if (!el) continue;
    const want = Number(el.getAttribute('value'));
    checks.push(v => cmp(String(v ?? '').length, want));
    wanted.push(`${text} ${want} Zeichen`);
  }

  if (!checks.length) return { broken: `${label}: <xs:restriction> ohne prüfbare Einschränkung` };
  return {
    type: enums.length && checks.length === 1 ? 'enum' : patterns.length && checks.length === 1 ? 'pattern' : 'range',
    values: enums.length ? enums : patterns,
    wanted: wanted.join(' und '),
    test: v => checks.every(c => c(v)),
  };
}

// --- describing ------------------------------------------------------------

/**
 * A facet in words, for the dialog that shows what an IDS asks before anybody
 * runs it. `subject` names the thing, `constraint` says what is wanted of it,
 * `values` lists concrete options where there are any.
 */
export function describeFacet(facet) {
  if (facet.broken) {
    return { subject: `<${facet.kind}>`, constraint: 'wird nicht geprüft', values: [], type: 'broken' };
  }
  if (facet.kind === 'entity') {
    const pt = facet.predefinedType;
    return {
      subject: 'IFC-Klasse',
      constraint: pt ? `mit PredefinedType ${pt.wanted}` : '',
      values: facet.name?.values ?? [],
      type: facet.name?.type ?? 'simple',
    };
  }
  if (facet.kind === 'attribute') {
    return {
      subject: `Attribut ${facet.name?.wanted ?? ''}`,
      constraint: facet.value ? facet.value.wanted : 'ist gesetzt',
      values: facet.value?.values ?? [],
      type: facet.value?.type ?? 'exists',
    };
  }
  return {
    subject: `${plain(facet.propertySet)}.${plain(facet.baseName)}`,
    constraint: facet.value ? facet.value.wanted : 'ist gesetzt',
    values: facet.value?.values ?? [],
    type: facet.value?.type ?? 'exists',
  };
}

/** A simple value without its quotes; anything else as the sentence it is. */
function plain(m) {
  if (!m) return '?';
  return m.type === 'simple' ? m.values[0] : m.wanted;
}

// --- checking --------------------------------------------------------------

/**
 * @param {object} ids       from parseIds
 * @param {object[]} entities  from ifc.js
 */
export function runIds(ids, entities) {
  const specs = ids.specs.map(spec => runSpec(spec, entities));
  return {
    title: ids.title,
    description: ids.description,
    entities: entities.length,
    specs,
    summary: {
      total: specs.length,
      passed: specs.filter(s => s.status === 'pass').length,
      failed: specs.filter(s => s.status === 'fail').length,
      untested: specs.filter(s => s.status === 'untested').length,
    },
  };
}

function runSpec(spec, entities) {
  const head = { name: spec.name, description: spec.description, instructions: spec.instructions };
  if (spec.untested.length) {
    return { ...head, status: 'untested', applicable: 0, passed: 0, failures: [], note: spec.untested.join('; ') };
  }

  const applicable = entities.filter(e => spec.applicability.every(r => check(r.facet, e).satisfied));

  const failures = [];
  for (const e of applicable) {
    const reasons = [];
    for (const req of spec.requirements) {
      const r = check(req.facet, e);
      const ok = req.cardinality === 'prohibited' ? !r.satisfied
        : req.cardinality === 'optional' ? (!r.present || r.ok)
          : r.satisfied;
      if (!ok) reasons.push(reason(req, r));
    }
    if (reasons.length) failures.push({ gid: e.gid, name: e.name, reason: reasons.join('; ') });
  }

  const tooFew = applicable.length < spec.minOccurs;
  const tooMany = spec.maxOccurs !== 'unbounded' && applicable.length > Number(spec.maxOccurs);
  const note = tooFew ? `kein passendes Objekt, verlangt sind mindestens ${spec.minOccurs}`
    : tooMany ? `${applicable.length} passende Objekte, erlaubt sind höchstens ${spec.maxOccurs}`
      : null;

  return {
    ...head,
    status: (failures.length || note) ? 'fail' : 'pass',
    applicable: applicable.length,
    passed: applicable.length - failures.length,
    failures,
    note,
  };
}

/** @returns {{present: boolean, ok: boolean, found: string|null}} */
function check(facet, e) {
  const out = r => ({ ...r, satisfied: r.present && r.ok });

  if (facet.kind === 'entity') {
    const cls = (e.class ?? '').toUpperCase();
    const pre = (e.predefined ?? '').toUpperCase();
    const ok = (!facet.name || facet.name.test(cls))
      && (!facet.predefinedType || facet.predefinedType.test(pre));
    return out({ present: true, ok, found: facet.predefinedType ? `${e.class}, ${e.predefined ?? 'ohne PredefinedType'}` : e.class });
  }

  if (facet.kind === 'attribute') {
    const hits = Object.entries(e.attributes)
      .filter(([k, v]) => facet.name?.test(k) && v !== '' && v != null);
    return out({
      present: hits.length > 0,
      ok: hits.length > 0 && (!facet.value || hits.some(([, v]) => facet.value.test(v))),
      found: hits.map(([k, v]) => `${k} = ${v}`).join(', ') || null,
    });
  }

  const hits = [];
  for (const [setName, props] of Object.entries(e.psets)) {
    if (facet.propertySet && !facet.propertySet.test(setName)) continue;
    for (const [name, value] of Object.entries(props)) {
      if (facet.baseName && !facet.baseName.test(name)) continue;
      if (value === '' || value == null) continue;
      hits.push({ name, value });
    }
  }
  return out({
    present: hits.length > 0,
    ok: hits.length > 0 && (!facet.value || hits.some(h => facet.value.test(h.value))),
    found: hits.map(h => `${h.name} = ${h.value}`).join(', ') || null,
  });
}

function reason(req, r) {
  const what = req.facet.kind === 'entity' ? 'IFC-Klasse'
    : req.facet.kind === 'attribute' ? `Attribut ${req.facet.name?.wanted ?? ''}`
      : `Eigenschaft ${req.facet.propertySet?.wanted ?? ''}.${req.facet.baseName?.wanted ?? ''}`;

  if (req.cardinality === 'prohibited') return `${what} ist vorhanden, darf es aber nicht sein`;
  if (!r.present) return `${what} fehlt`;

  const want = req.facet.value?.wanted ?? req.facet.predefinedType?.wanted ?? req.facet.name?.wanted;
  return `${what} ist ${r.found ?? 'leer'}, erwartet ${want ?? 'ein anderer Wert'}`;
}

// --- xml helpers -----------------------------------------------------------
// Matched by local name, so a file that leaves out the namespaces still reads.

const kids = (el, name) => (el ? [...el.children].filter(c => c.localName === name) : []);
const kid = (el, name) => kids(el, name)[0] ?? null;
const textOf = el => {
  const t = el?.textContent?.trim();
  return t ? t : null;
};
