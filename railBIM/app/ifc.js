// ifc.js — the IFC reader. Turns the file the user picked into the same
// structure fdkMapping.py writes, plus the meshes that belong to it.
//
// Nothing leaves the browser. web-ifc is a wasm parser, the file is read
// locally, and the result lives in memory for as long as the tab is open.
//
// Where every field comes from. The mapping is the contract between the two
// repositories, so it is written down here and nowhere else:
//
//   elements     IfcElement and IfcSpatialZone, without assemblies and
//                feature elements. The assembly is the plant, not a part of
//                it — its name becomes the model name.
//   gid          GlobalId, and nothing else (rule 1)
//   name         Pset SBB-CFF-FFS_LO.Bezeichnung, else the IFC Name
//   type / fdk   Pset SBB-CFF-FFS.ObjectTypeName / .ObjectTypeID
//   switchable   IfcSwitchingDevice
//   ports        IfcRelNests, element -> IfcDistributionPort
//   connections  IfcRelConnectsPorts
//   feeds        every ELECTRICAL port that no IfcRelConnectsPorts touches.
//                The feed-in is not an object; a port that hangs on nothing
//                inside the model is fed from outside it.
//   groups       IfcSystem, sorted by what its IfcRelAssignsToProduct points
//                at: a port -> Sektor (that port is the originPort), an
//                element -> Schalterantriebssystem (that element is `drives`)
//   serves       IfcRelServicesBuildings, system -> IfcSpatialZone
//   colour       Pset OBJ_FS_86_SPEZ."Darstellungsfarbe Sektor"
//
// Alongside that a second, flat view of the same file goes out as `entities`:
// class, PredefinedType, plain attributes and every property set, unfiltered.
// The simulation does not need it, an IDS check does — see ids.js.
//
// Not in the IFC, and therefore not invented here: switch positions. Every
// switch starts closed — graph.js reads an absent entry that way anyway.

const CDN = 'https://cdn.jsdelivr.net/npm/web-ifc@0.0.77/';

let started = null;

/**
 * web-ifc is five megabytes of parser. Fetch it the first time somebody opens
 * an IFC, never when a ready-made model.json would have done.
 */
function ifcApi() {
  return started ??= (async () => {
    const WebIFC = await import('web-ifc');
    const api = new WebIFC.IfcAPI();
    api.SetWasmPath(wasmBase(), true);
    await api.Init(undefined, true);   // single thread — no COOP/COEP needed
    return { WebIFC, api };
  })();
}

/** The wasm sits next to the module, wherever the import map points. */
function wasmBase() {
  try { return new URL('.', import.meta.resolve('web-ifc')).href; }
  catch { return CDN; }
}

/**
 * @param {ArrayBuffer} bytes  the .ifc file
 * @param {string} fallbackName  used when the file names no assembly
 * @returns {Promise<{model: object, geometry: Map<string, object[]>, warnings: string[]}>}
 */
export async function loadIfc(bytes, fallbackName) {
  const { WebIFC, api } = await ifcApi();
  const m = api.OpenModel(new Uint8Array(bytes), { COORDINATE_TO_ORIGIN: true });
  try {
    return read(WebIFC, api, m, fallbackName);
  } finally {
    api.CloseModel(m);
  }
}

// --- reading ---------------------------------------------------------------

function read(WebIFC, api, m, fallbackName) {
  const warnings = [];
  const psets = readPsets(WebIFC, api, m);
  const prop = (eid, set, name) => psets.get(eid)?.get(set)?.get(name) ?? null;

  // Elements. Assemblies group, feature elements cut — neither is a part.
  const assemblies = new Set(typeIds(api, m, WebIFC.IFCELEMENTASSEMBLY, true));
  const features = new Set(typeIds(api, m, WebIFC.IFCFEATUREELEMENT, true));
  const candidates = new Set([
    ...typeIds(api, m, WebIFC.IFCELEMENT, true),
    ...typeIds(api, m, WebIFC.IFCSPATIALZONE, true),
  ]);

  const elements = [];
  const gidOf = new Map();      // expressID -> gid
  const nameOf = new Map();     // gid -> name

  for (const eid of candidates) {
    if (assemblies.has(eid) || features.has(eid)) continue;
    const el = line(api, m, eid);
    const gid = text(el?.GlobalId);
    if (!gid) continue;
    const cls = className(api, el);
    const name = prop(eid, 'SBB-CFF-FFS_LO', 'Bezeichnung')
      ?? text(el.Name) ?? `${cls} ${eid}`;
    const predefined = text(el.PredefinedType);
    gidOf.set(eid, gid);
    nameOf.set(gid, name);
    elements.push({
      gid, name,
      type: prop(eid, 'SBB-CFF-FFS', 'ObjectTypeName') ?? cls,
      fdk: prop(eid, 'SBB-CFF-FFS', 'ObjectTypeID'),
      class: cls,
      predefined: predefined === 'NOTDEFINED' ? null : predefined,
      switchable: el.type === WebIFC.IFCSWITCHINGDEVICE,
    });
  }
  if (!elements.length) throw new Error('keine Bauteile im IFC gefunden');

  // Ports hang under their element by IfcRelNests.
  const ports = [];
  const portGid = new Map();    // expressID -> gid
  for (const rid of typeIds(api, m, WebIFC.IFCRELNESTS)) {
    const rel = line(api, m, rid);
    const owner = gidOf.get(handle(rel?.RelatingObject));
    if (!owner) continue;
    for (const h of many(rel.RelatedObjects)) {
      const pid = handle(h);
      const p = line(api, m, pid);
      if (p?.type !== WebIFC.IFCDISTRIBUTIONPORT) continue;
      const gid = text(p.GlobalId);
      if (!gid) continue;
      portGid.set(pid, gid);
      ports.push({
        id: gid,
        name: `${nameOf.get(owner)}.${text(p.Name) ?? gid.slice(0, 6)}`,
        el: owner,
        flow: text(p.FlowDirection),
        systemType: text(p.SystemType),
      });
    }
  }
  const byPort = new Map(ports.map(p => [p.id, p]));
  const blind = ports.filter(p => !p.systemType);
  if (blind.length) {
    warnings.push(`${blind.length} Port(s) ohne SystemType, als Leistungsnetz gelesen: `
      + blind.map(p => p.name).join(', '));
  }

  // Connections, and from their absence the feed-in.
  const connections = [];
  const wired = new Set();
  for (const rid of typeIds(api, m, WebIFC.IFCRELCONNECTSPORTS)) {
    const rel = line(api, m, rid);
    const a = portGid.get(handle(rel?.RelatingPort));
    const b = portGid.get(handle(rel?.RelatedPort));
    if (!a || !b) continue;
    wired.add(a);
    wired.add(b);
    const sa = byPort.get(a).systemType, sb = byPort.get(b).systemType;
    if (sa && sb && sa !== sb) {
      warnings.push(`${byPort.get(a).name} und ${byPort.get(b).name} sind verbunden, `
        + `führen aber verschiedene Netze (${sa} / ${sb})`);
    }
    connections.push({ a, b, systemType: sa ?? sb ?? 'ELECTRICAL' });
  }
  const feeds = ports
    .filter(p => (p.systemType ?? 'ELECTRICAL') === 'ELECTRICAL' && !wired.has(p.id))
    .map(p => p.id);
  if (!feeds.length) {
    warnings.push('Kein offener Leistungsport, ohne Einspeisung bleibt die Anlage spannungsfrei');
  }

  // Systems: sectors and switch drives, told apart by what they point at.
  const origin = new Map();     // system expressID -> product expressID
  for (const rid of typeIds(api, m, WebIFC.IFCRELASSIGNSTOPRODUCT)) {
    const rel = line(api, m, rid);
    const product = handle(rel?.RelatingProduct);
    if (product == null) continue;
    for (const h of many(rel.RelatedObjects)) origin.set(handle(h), product);
  }
  const members = collect(api, m, typeIds(api, m, WebIFC.IFCRELASSIGNSTOGROUP),
    rel => handle(rel.RelatingGroup), rel => many(rel.RelatedObjects));
  const serves = collect(api, m, typeIds(api, m, WebIFC.IFCRELSERVICESBUILDINGS),
    rel => handle(rel.RelatingSystem), rel => many(rel.RelatedBuildings));

  const groups = [];
  for (const sid of typeIds(api, m, WebIFC.IFCSYSTEM, true)) {
    const sys = line(api, m, sid);
    if (!sys) continue;
    const label = prop(sid, 'SBB-CFF-FFS_LO', 'Bezeichnung') ?? text(sys.Name) ?? `System ${sid}`;
    const gids = ids => (ids ?? []).map(x => gidOf.get(x)).filter(Boolean);
    const target = origin.get(sid);
    const common = {
      gid: text(sys.GlobalId), name: label, class: className(api, sys),
      fdk: prop(sid, 'SBB-CFF-FFS', 'ObjectTypeID'),
    };
    if (portGid.has(target)) {
      groups.push({
        ...common, kind: 'sector',
        colour: prop(sid, 'OBJ_FS_86_SPEZ', 'Darstellungsfarbe Sektor'),
        originPort: portGid.get(target),
        members: gids(members.get(sid)),
        serves: gids(serves.get(sid)),
      });
    } else if (gidOf.has(target)) {
      groups.push({
        ...common, kind: 'drive', colour: null,
        drives: gidOf.get(target),
        members: gids(members.get(sid)),
      });
    } else {
      warnings.push(`„${label}“ hat kein IfcRelAssignsToProduct, `
        + 'also weder Sektor noch Antrieb, übersprungen');
    }
  }
  if (!groups.some(g => g.kind === 'sector')) {
    warnings.push('Keine Sektoren im Modell, ohne originPort bleibt es eine Farbtabelle');
  }

  // The flat view for ids.js: everything the file names, not just what the
  // simulation uses.
  const checked = [
    ...gidOf.keys(),
    ...typeIds(api, m, WebIFC.IFCSYSTEM, true),
    ...assemblies,
    ...portGid.keys(),
  ];
  const portName = new Map(ports.map(p => [p.id, p.name]));
  const entities = checked
    .map(eid => entityRecord(api, m, eid, prop, psets))
    .filter(Boolean)
    .map(e => (portName.has(e.gid) ? { ...e, name: portName.get(e.gid) } : e));

  const geometry = readGeometry(api, m, gidOf);
  const ohne = elements.filter(e => !geometry.has(e.gid)).map(e => e.name);
  if (ohne.length) warnings.push(`Ohne Geometrie: ${ohne.join(', ')}`);

  return {
    model: {
      schema: 'railbim-model/1',
      model: {
        id: null,
        name: plantName(WebIFC, api, m, assemblies, prop) ?? fallbackName,
        units: 'm',
        geometry: 'ifc',
        source: 'Im Browser aus dem IFC gelesen (web-ifc)',
      },
      elements, ports, connections, feeds,
      defaultState: {},          // no switch position in the IFC — all closed
      groups,
    },
    geometry,
    entities,
    warnings,
  };
}

/**
 * One object as an IDS check sees it: the IFC class, the plain attributes and
 * every property set as written. No interpretation, no defaults.
 */
function entityRecord(api, m, eid, prop, psets) {
  const el = line(api, m, eid);
  const gid = text(el?.GlobalId);
  if (!gid) return null;
  const cls = className(api, el);

  const attributes = {};
  for (const key of ['GlobalId', 'Name', 'Description', 'ObjectType', 'Tag',
                     'LongName', 'PredefinedType', 'FlowDirection', 'SystemType']) {
    const v = text(el[key]);
    if (v != null) attributes[key] = v;
  }
  const sets = {};
  for (const [setName, props] of psets.get(eid) ?? []) {
    sets[setName] = Object.fromEntries(props);
  }
  return {
    gid,
    name: prop(eid, 'SBB-CFF-FFS_LO', 'Bezeichnung') ?? text(el.Name) ?? `${cls} ${eid}`,
    class: cls,
    predefined: text(el.PredefinedType),
    attributes,
    psets: sets,
  };
}

/** The name in the header: the assembly, else the project, else the file. */
function plantName(WebIFC, api, m, assemblies, prop) {
  for (const eid of assemblies) {
    const name = prop(eid, 'SBB-CFF-FFS_LO', 'Bezeichnung') ?? text(line(api, m, eid)?.Name);
    if (name) return name;
  }
  const [pid] = typeIds(api, m, WebIFC.IFCPROJECT);
  const proj = pid == null ? null : line(api, m, pid);
  return text(proj?.LongName) ?? text(proj?.Name);
}

/** product expressID -> Map(psetName -> Map(propName -> value)) */
function readPsets(WebIFC, api, m) {
  const byProduct = new Map();
  for (const rid of typeIds(api, m, WebIFC.IFCRELDEFINESBYPROPERTIES)) {
    const rel = line(api, m, rid);
    const def = line(api, m, handle(rel?.RelatingPropertyDefinition));
    if (!def?.HasProperties) continue;          // quantity sets and types: not ours
    const name = text(def.Name);
    const props = new Map();
    for (const h of many(def.HasProperties)) {
      const p = line(api, m, handle(h));
      if (p?.NominalValue != null) props.set(text(p.Name), text(p.NominalValue));
    }
    for (const h of many(rel.RelatedObjects)) {
      const pid = handle(h);
      if (pid == null) continue;
      if (!byProduct.has(pid)) byProduct.set(pid, new Map());
      byProduct.get(pid).set(name, props);
    }
  }
  return byProduct;
}

/**
 * Geometry, one entry per element. web-ifc hands out triangles in the model's
 * own coordinates — IFC is Z-up and web-ifc has already applied the unit
 * scale, so nothing is rotated or scaled on this side.
 */
function readGeometry(api, m, gidOf) {
  const out = new Map();
  for (const [eid, gid] of gidOf) {
    let flat;
    try { flat = api.GetFlatMesh(m, eid); } catch { continue; }
    const parts = [];
    for (const placed of vector(flat.geometries)) {
      let geo;
      try { geo = api.GetGeometry(m, placed.geometryExpressID); } catch { continue; }
      const raw = api.GetVertexArray(geo.GetVertexData(), geo.GetVertexDataSize());
      const idx = api.GetIndexArray(geo.GetIndexData(), geo.GetIndexDataSize());
      const count = raw.length / 6;
      const position = new Float32Array(count * 3);
      const normal = new Float32Array(count * 3);
      for (let i = 0; i < count; i++) {
        position[i * 3] = raw[i * 6];
        position[i * 3 + 1] = raw[i * 6 + 1];
        position[i * 3 + 2] = raw[i * 6 + 2];
        normal[i * 3] = raw[i * 6 + 3];
        normal[i * 3 + 1] = raw[i * 6 + 4];
        normal[i * 3 + 2] = raw[i * 6 + 5];
      }
      parts.push({
        position, normal,
        index: new Uint32Array(idx),
        matrix: vector(placed.flatTransformation),
      });
      free(geo);
    }
    free(flat);
    if (parts.length) out.set(gid, parts);
  }
  return out;
}

// --- small helpers ---------------------------------------------------------
// web-ifc wraps every attribute as { type, value }; a reference carries the
// express id in the same place. Everything below unwraps that, and returns
// null rather than throwing when a line is broken — warn, do not fail.

const text = a => {
  const v = (a && typeof a === 'object' && 'value' in a) ? a.value : a;
  return (typeof v === 'string' && v !== '') ? v : (typeof v === 'number' ? String(v) : null);
};

const handle = a => (a && typeof a === 'object' && 'value' in a && typeof a.value === 'number')
  ? a.value : null;

const many = a => Array.isArray(a) ? a : (a == null ? [] : [a]);

function line(api, m, eid) {
  if (eid == null) return null;
  try { return api.GetLine(m, eid); } catch { return null; }
}

function typeIds(api, m, type, inherited = false) {
  try { return vector(api.GetLineIDsWithType(m, type, inherited)); }
  catch { return []; }
}

/**
 * Hand wasm memory back where web-ifc hands out a handle. Some results come
 * across as plain value objects and have no delete() at all, so asking is the
 * only portable way.
 */
function free(x) {
  if (typeof x?.delete === 'function') x.delete();
}

/**
 * web-ifc returns collections either as an embind vector or, where the result
 * crosses by value, as a plain array. Read both the same way.
 */
function vector(v) {
  if (!v) return [];
  if (Array.isArray(v)) return v;
  if (typeof v.size !== 'function' || typeof v.get !== 'function') {
    return typeof v[Symbol.iterator] === 'function' ? [...v] : [];
  }
  const out = [];
  for (let i = 0; i < v.size(); i++) out.push(v.get(i));
  return out;
}

/** Group relationship lines by their key into one Map(key -> expressID[]). */
function collect(api, m, ids, keyOf, valuesOf) {
  const out = new Map();
  for (const rid of ids) {
    const rel = line(api, m, rid);
    const key = rel && keyOf(rel);
    if (key == null) continue;
    if (!out.has(key)) out.set(key, []);
    out.get(key).push(...valuesOf(rel).map(handle).filter(x => x != null));
  }
  return out;
}

/** The IFC class as it is spelled in the schema, e.g. IfcSwitchingDevice. */
function className(api, el) {
  const name = el?.constructor?.name;
  if (typeof name === 'string' && name.startsWith('Ifc')) return name;
  try { return api.GetNameFromTypeCode(el.type); } catch { return 'IfcProduct'; }
}
