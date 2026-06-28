// Circuit AI — Editable schematic document model.
//
// The schematic canvas used to be a pure function of the AI `result`: every render
// it re-derived refs, pins, auto-layout and wires (and threw away user drags). That
// made true manual editing impossible. This module introduces a normalized,
// serializable document (`SchDoc`) that the editor *owns and mutates*, seeded once
// from AI output and round-tripped back so BOM / PCB / JSON / export / save keep
// working against the unchanged data contract in CLAUDE.md.
//
//   resultToDoc(result) → SchDoc      (seed from AI output, or restore saved layout)
//   docToResult(doc, prev) → result   (fold manual edits back into the contract)
//
// Pure & deterministic. No React, no side effects beyond a monotonic id counter.

import { buildSymbol, SymbolDef, SymbolPin } from './symbols';

// ── Types ────────────────────────────────────────────────────────────────────

export type Rot = 0 | 90 | 180 | 270;

export interface SchInstance {
  id: string;            // stable, unique within the doc (NOT the ref — ref is editable)
  ref: string;           // "U1", "R3" — user-editable
  partNumber: string;
  category: string;
  value?: string;
  x: number;             // grid coords of the symbol origin (body top-left), persisted
  y: number;
  rot: Rot;              // rotation in degrees
  mirror?: boolean;
  pinNames: string[];    // frozen at insert; no longer recomputed from nets each render
  comp: any;             // original component payload, preserved for BOM / extra fields
}

export interface PinRef { instId: string; pinKey: string; }

// A net edge drawn as an orthogonal polyline between two pin endpoints. Coordinates
// are computed live from instance positions, so wires follow parts when they move.
export interface SchWire {
  id: string;
  net: string;           // net name / signal, e.g. "SPI1_SCK"
  type: string;          // SPI | I2C | UART | Power | Ground | GPIO | signal | …
  a: PinRef;
  b: PinRef;
}

export interface SchDoc {
  instances: SchInstance[];
  wires: SchWire[];
  // Power/ground edges that aren't user-drawn signal wires, carried so docToResult
  // can reconstruct a faithful connection_graph (stamps still derive from pins).
  powerEdges: any[];
  title: string;
  rev: string;
  date: string;
}

// ── Shared classification (single source of truth for the editor too) ──────────

export const REF_PREFIX: Record<string, string> = {
  led: 'D', diode: 'D', mosfet: 'Q', capacitor: 'C', resistor: 'R',
  crystal: 'Y', connector: 'J', buzzer: 'LS', button: 'SW', switch: 'SW',
};
export function refPrefix(cat: string): string {
  return REF_PREFIX[cat] || 'U';
}

export const LEFT_CATS = ['sensor', 'imu', 'barometer', 'gps', 'magnetometer', 'current_sensor', 'temperature', 'camera'];
export const MCU_CATS = ['mcu'];

export const POWERED = new Set(['mcu', 'ic', 'sensor', 'imu', 'barometer', 'gps', 'magnetometer',
  'current_sensor', 'regulator', 'power', 'radio', 'esc', 'motor_driver', 'storage',
  'level_shifter', 'buzzer', 'temperature', 'camera', 'capacitor', 'connector']);

export const isPwrPinName = (n: string) => /(vcc|vdd|vdda|vin|vbat|3v3|5v|1v8|12v|v\+)/i.test(n || '');
export const isGndPinName = (n: string) => /(gnd|vss|vssa|agnd|dgnd)/i.test(n || '');
export const isGroundNet = (sig: string, type: string) => type === 'Ground' || /\b(gnd|vss|vssa)\b/i.test(sig || '');
export const isPowerNet = (sig: string, type: string) => type === 'Power' || /\b(vcc|vdd|vdda|vin|vbat|3v3|5v|1v8|12v)\b/i.test(sig || '');

export const snap = (v: number, g = 20) => Math.round(v / g) * g;

let _uid = 0;
function uid(prefix = 'n'): string { return `${prefix}${(++_uid).toString(36)}${Date.now().toString(36).slice(-3)}`; }

// ── Geometry: pin endpoint in world coords, accounting for rotation ────────────

// A symbol's pins are in symbol-local coords (body top-left = 0,0). When the symbol
// is rotated about the body centre, the pin endpoint rotates with it. Returns the
// world position where a wire attaches.
export function pinWorld(inst: SchInstance, sym: SymbolDef, pin: SymbolPin): { x: number; y: number } {
  const cx = sym.w / 2, cy = sym.h / 2;
  let lx = pin.x - cx, ly = pin.y - cy;
  if (inst.mirror) lx = -lx;
  switch (inst.rot) {
    case 90:  [lx, ly] = [-ly, lx]; break;
    case 180: [lx, ly] = [-lx, -ly]; break;
    case 270: [lx, ly] = [ly, -lx]; break;
  }
  return { x: inst.x + cx + lx, y: inst.y + cy + ly };
}

// Symbol for an instance (memo-friendly: callers cache on inst identity).
export function instSymbol(inst: SchInstance, opts?: { selected?: boolean; hovered?: boolean }): SymbolDef {
  return buildSymbol({
    ref: inst.ref,
    partNumber: inst.partNumber,
    category: inst.category,
    value: inst.value,
    pinNames: inst.pinNames,
    selected: opts?.selected,
    hovered: opts?.hovered,
  });
}

// ── resultToDoc: seed a document from AI output (or restore a saved layout) ─────

export function resultToDoc(result: any): SchDoc {
  const components: any[] = result?.components || [];
  const connections: any[] = result?.connection_graph || result?.netlist || [];
  const meta = result?.schematic || {};
  const title = meta.title || result?.title || 'Circuit AI Schematic';
  const rev = meta.version || '1.0';
  const date = meta.date || '';

  if (components.length === 0) {
    return { instances: [], wires: [], powerEdges: [], title, rev, date };
  }

  // If a previously-saved layout exists, restore it verbatim (positions, rotations,
  // manual wires) so reopening a project is exact.
  const saved = result?.circuit_json?.layout;
  if (saved && Array.isArray(saved.instances) && saved.instances.length) {
    return {
      instances: saved.instances,
      wires: saved.wires || [],
      powerEdges: saved.powerEdges || [],
      title, rev, date,
    };
  }

  // 1) Assign reference designators (R1, C1, U1…) by category prefix.
  const counters: Record<string, number> = {};
  const partToInst: Record<string, string> = {}; // partNumber → first instance id
  const instOf: Record<string, SchInstance> = {};

  const instances: SchInstance[] = components.map((comp) => {
    const cat = comp.category || 'other';
    const pfx = refPrefix(cat);
    counters[pfx] = (counters[pfx] || 0) + 1;
    const ref = `${pfx}${counters[pfx]}`;
    const pn = comp.part_number || comp.part || ref;
    const id = uid('i');
    if (!(pn in partToInst)) partToInst[pn] = id;
    const inst: SchInstance = {
      id, ref, partNumber: pn, category: cat,
      value: comp.value || (typeof comp.quantity === 'string' ? comp.quantity : undefined),
      x: 0, y: 0, rot: 0, pinNames: [], comp,
    };
    instOf[id] = inst;
    return inst;
  });

  // 2) Collect distinct pin labels each instance touches (from nets + its own pinout).
  const pinsById: Record<string, string[]> = {};
  const pushPin = (id: string | undefined, pin: string) => {
    if (!id || !pin) return;
    (pinsById[id] ||= []);
    if (!pinsById[id].includes(pin)) pinsById[id].push(pin);
  };
  connections.forEach((conn) => {
    pushPin(partToInst[conn.from ?? conn.from_component], conn.from_pin);
    pushPin(partToInst[conn.to ?? conn.to_component], conn.to_pin);
  });
  components.forEach((comp, idx) => {
    const raw = comp.pins || comp.pinout;
    if (!Array.isArray(raw)) return;
    const id = instances[idx].id;
    raw.forEach((p: any) => {
      const name = typeof p === 'string' ? p : (p?.name || p?.pin);
      if (name) pushPin(id, String(name));
    });
  });

  // 3) Inject synthetic VCC/GND so powered parts can tie to rails (nothing floats).
  instances.forEach((inst) => {
    const names = (pinsById[inst.id] || []).slice();
    if (POWERED.has(inst.category)) {
      if (!names.some(isPwrPinName)) names.push('VCC');
      if (!names.some(isGndPinName)) names.push('GND');
    }
    inst.pinNames = names;
  });

  // 4) Auto-layout: sensors left, MCU centre, the rest right.
  const symOf: Record<string, SymbolDef> = {};
  instances.forEach((inst) => { symOf[inst.id] = instSymbol(inst); });
  const left: SchInstance[] = [], center: SchInstance[] = [], right: SchInstance[] = [];
  instances.forEach((inst) => {
    if (MCU_CATS.includes(inst.category) && center.length === 0) center.push(inst);
    else if (LEFT_CATS.includes(inst.category)) left.push(inst);
    else right.push(inst);
  });
  const colW = (col: SchInstance[]) => col.reduce((m, i) => Math.max(m, symOf[i.id].w), 0);
  const layoutCol = (col: SchInstance[], x: number) => {
    let y = 100;
    col.forEach((inst) => {
      inst.x = snap(x); inst.y = snap(y);
      y += symOf[inst.id].h + 96;
    });
  };
  const leftW = colW(left), centerW = colW(center);
  const leftX = 60;
  const centerX = leftX + (left.length ? leftW + 210 : 0);
  const rightX = centerX + (center.length ? centerW + 210 : leftW + 210);
  layoutCol(left, leftX);
  layoutCol(center, centerX);
  layoutCol(right, rightX);

  // 5) Build wires for signal nets; stash power/ground edges for round-trip.
  const wires: SchWire[] = [];
  const powerEdges: any[] = [];
  const pinKeyOf = (id: string, pinLabel: string): string | null => {
    const sym = symOf[id];
    const pin = sym?.pins.find((p) => p.name === pinLabel);
    return pin ? pin.key : null;
  };
  connections.forEach((conn) => {
    const sig = conn.signal || conn.net_name || '';
    const type = conn.type || conn.net_type || 'signal';
    if (isGroundNet(sig, type) || isPowerNet(sig, type)) { powerEdges.push(conn); return; }
    const aId = partToInst[conn.from ?? conn.from_component];
    const bId = partToInst[conn.to ?? conn.to_component];
    if (!aId || !bId) return;
    const aKey = pinKeyOf(aId, conn.from_pin);
    const bKey = pinKeyOf(bId, conn.to_pin);
    if (!aKey || !bKey) return;
    wires.push({ id: uid('w'), net: sig || 'NET', type, a: { instId: aId, pinKey: aKey }, b: { instId: bId, pinKey: bKey } });
  });

  return { instances, wires, powerEdges, title, rev, date };
}

// Append a freshly-fetched/placed component to the doc as a new instance.
// Smart placement: put the new part to the right of all existing content,
// or below if there's no room on the right, avoiding overlap.
export function addInstance(doc: SchDoc, comp: any, pos?: { x: number; y: number }): SchDoc {
  const cat = comp.category || 'other';
  const pfx = refPrefix(cat);
  let n = 0;
  doc.instances.forEach((i) => {
    if (i.ref.startsWith(pfx)) { const num = parseInt(i.ref.slice(pfx.length), 10); if (!isNaN(num)) n = Math.max(n, num); }
  });
  const ref = `${pfx}${n + 1}`;
  const pn = comp.part_number || comp.part || ref;
  const names: string[] = [];
  const raw = comp.pins || comp.pinout;
  if (Array.isArray(raw)) raw.forEach((p: any) => { const nm = typeof p === 'string' ? p : (p?.name || p?.pin); if (nm && !names.includes(String(nm))) names.push(String(nm)); });
  if (POWERED.has(cat)) {
    if (!names.some(isPwrPinName)) names.push('VCC');
    if (!names.some(isGndPinName)) names.push('GND');
  }
  // Compute a non-overlapping position if none provided.
  let x = pos ? snap(pos.x) : 60;
  let y = pos ? snap(pos.y) : 100;
  if (!pos && doc.instances.length > 0) {
    const newSym = buildSymbol({ ref, partNumber: pn, category: cat, value: comp.value, pinNames: names });
    const maxX = Math.max(...doc.instances.map((i) => {
      const s = buildSymbol({ ref: i.ref, partNumber: i.partNumber, category: i.category, value: i.value, pinNames: i.pinNames });
      return i.x + s.w;
    }));
    const maxY = Math.max(...doc.instances.map((i) => i.y));
    // Place to the right with gap; wrap below if off a reasonable canvas.
    if (maxX + newSym.w + 120 < 1800) {
      x = maxX + 120;
      y = 60;
    } else {
      x = 60;
      y = maxY + 140;
    }
  }
  const inst: SchInstance = {
    id: uid('i'), ref, partNumber: pn, category: cat, value: comp.value,
    x, y, rot: 0, pinNames: names, comp,
  };
  return { ...doc, instances: [...doc.instances, inst] };
}

// ── docToResult: fold manual edits back into the `result` contract ─────────────

export function docToResult(doc: SchDoc, prev: any): any {
  const byId: Record<string, SchInstance> = {};
  doc.instances.forEach((i) => { byId[i.id] = i; });

  // Components: emit one per instance, preserving the original payload + edits.
  const components = doc.instances.map((inst) => ({
    ...(inst.comp || {}),
    part_number: inst.partNumber,
    category: inst.category,
    value: inst.value,
    __ref: inst.ref,
  }));
  const presentParts = new Set(components.map((c) => c.part_number));

  // Signal edges from user-editable wires.
  const sym: Record<string, SymbolDef> = {};
  const symFor = (inst: SchInstance) => (sym[inst.id] ||= instSymbol(inst));
  const pinNameOf = (pr: PinRef): string => {
    const inst = byId[pr.instId];
    if (!inst) return pr.pinKey;
    const p = symFor(inst).pins.find((pp) => pp.key === pr.pinKey);
    return p ? p.name : pr.pinKey;
  };
  const signalEdges = doc.wires
    .filter((w) => byId[w.a.instId] && byId[w.b.instId])
    .map((w) => ({
      from: byId[w.a.instId].partNumber,
      from_pin: pinNameOf(w.a),
      to: byId[w.b.instId].partNumber,
      to_pin: pinNameOf(w.b),
      type: w.type || 'signal',
      signal: w.net,
    }));

  // Carry forward power/ground edges for parts that still exist.
  const powerEdges = (doc.powerEdges || []).filter(
    (e) => presentParts.has(e.from ?? e.from_component) && presentParts.has(e.to ?? e.to_component)
  );

  const connection_graph = [...signalEdges, ...powerEdges];

  // Filter BOM to surviving parts.
  const bom = (prev?.bom || []).filter((b: any) => presentParts.has(b.part_number));

  // Persist the exact layout so reopening is lossless.
  const layout = {
    instances: doc.instances,
    wires: doc.wires,
    powerEdges: doc.powerEdges,
  };
  const circuit_json = { ...(prev?.circuit_json || {}), layout };

  return {
    ...prev,
    components,
    connection_graph,
    netlist: connection_graph,
    bom,
    circuit_json,
    schematic: { ...(prev?.schematic || {}), title: doc.title, version: doc.rev, date: doc.date },
  };
}
