import React, { useState, useMemo, useRef, useCallback, useEffect } from 'react';
import { c, FONT_MONO } from '../../theme';

import type { SelInfo } from './Inspector';

interface PcbViewProps {
  result: any;
  onDelete?: (partNumber: string) => void;
  onCursor?: (p: { x: number; y: number; unit: string } | null) => void;
  onSelect?: (info: SelInfo | null) => void;
  focusPart?: { part: string; n: number } | null;
}

// ── Layer palette (Altium-ish copper colours) ───────────────────────────
const LAYER_COLOR: Record<string, string> = {
  signal: '#c8742a', ground: '#2ac86c', power: '#c82a2a', mixed: '#9b59b6',
};
const TOP_CU = '#d08438';
const BOT_CU = '#3f7fd0';
const PAD = '#e3b44a';
const SILK = 'rgba(238,242,248,0.82)';
const VIA = '#9aa3ad';
const COURTYARD = 'rgba(214,122,255,0.45)';

// Solder-mask colour presets (EasyEDA / LCEDA "real board" look). Each: top sheen,
// mid body, dark edge, pour-dot tint, and silkscreen ink colour.
const MASK: Record<string, { top: string; mid: string; edge: string; pour: string; silk: string; sub3dTop: string }> = {
  blue:   { top: '#2a63d8', mid: '#1c4cb0', edge: '#0f2d6e', pour: '#3f74e0', silk: '#eef2f8', sub3dTop: '#2a63d8' },
  green:  { top: '#15a052', mid: '#0a6c36', edge: '#053a1f', pour: '#1f8a4d', silk: '#eef2f8', sub3dTop: '#15a052' },
  red:    { top: '#cf3a36', mid: '#9c1f1d', edge: '#5c0f0e', pour: '#df5e5a', silk: '#ffffff', sub3dTop: '#cf3a36' },
  black:  { top: '#2b2f37', mid: '#191c22', edge: '#0a0b0e', pour: '#3b414c', silk: '#eef2f8', sub3dTop: '#2b2f37' },
  purple: { top: '#7a45c4', mid: '#522e8e', edge: '#2c1858', pour: '#9560d6', silk: '#ffffff', sub3dTop: '#7a45c4' },
  white:  { top: '#e9ebef', mid: '#cdd2da', edge: '#9aa1ad', pour: '#dfe3ea', silk: '#3a4250', sub3dTop: '#e9ebef' },
};
const MASK_KEYS = ['blue', 'green', 'red', 'black', 'purple', 'white'] as const;

// Realistic 2D component body fill per category (silver metal / white module / black IC)
const BODY_STYLE = (cat: string): { fill: string; metal?: boolean } => {
  if (['connector'].includes(cat)) return { fill: '#c6cbd3', metal: true };       // USB/SD — metal
  if (['button', 'switch'].includes(cat)) return { fill: '#c6cbd3', metal: true }; // tactile / slide — metal
  if (['radio', 'gps', 'esc', 'storage'].includes(cat)) return { fill: '#f3f3ee' }; // modules — white
  if (['crystal'].includes(cat)) return { fill: '#cfd4da', metal: true };           // can — metal
  if (['led'].includes(cat)) return { fill: '#e7e7e2' };
  if (['resistor', 'capacitor', 'diode'].includes(cat)) return { fill: '#1c1c22' }; // chips — black
  return { fill: '#17171d' };                                                        // ICs — black
};

const FALLBACK_STACK: Record<number, { name: string; type: string }[]> = {
  2: [{ name: 'F.Cu', type: 'signal' }, { name: 'B.Cu', type: 'ground' }],
  4: [{ name: 'F.Cu', type: 'signal' }, { name: 'In1.Cu', type: 'ground' }, { name: 'In2.Cu', type: 'power' }, { name: 'B.Cu', type: 'signal' }],
  6: [{ name: 'F.Cu', type: 'signal' }, { name: 'In1.Cu', type: 'ground' }, { name: 'In2.Cu', type: 'signal' }, { name: 'In3.Cu', type: 'power' }, { name: 'In4.Cu', type: 'ground' }, { name: 'B.Cu', type: 'signal' }],
};

// ── Reference designators (match the schematic scheme) ──────────────────
const REF_PREFIX: Record<string, string> = {
  led: 'D', diode: 'D', mosfet: 'Q', capacitor: 'C', resistor: 'R',
  crystal: 'Y', connector: 'J', buzzer: 'LS', button: 'SW', switch: 'SW',
};
const refPrefix = (cat: string) => REF_PREFIX[cat] || 'U';

// Short silkscreen label for a header pin's net (matches reference: G, 3v3, TX…).
function shortNet(s: string): string {
  const u = (s || '').toUpperCase();
  if (/\bGND\b|VSS/.test(u)) return 'G';
  if (/3V3|3\.3V|VCC_?3/.test(u)) return '3v3';
  if (/\b5V\b|VCC_?5/.test(u)) return '5V';
  if (/VIN|VBAT|BATT|\bBAT\b/.test(u)) return 'Bat';
  const tok = (s || '').replace(/\s*\(.*\)\s*/g, '').split(/[_\s/]+/).filter(Boolean).pop() || s;
  return tok.slice(0, 5);
}

// ── Footprint geometry (all dimensions in mm, pads relative to centre) ──
interface Pad { x: number; y: number; w: number; h: number; round?: boolean }
interface Fp { bw: number; bh: number; pads: Pad[]; shape: 'qfp' | 'chip' | 'sot' | 'module' | 'header' | 'circle' }

function qfpPads(bw: number, bh: number, perSide: number, padL: number, padW: number): Pad[] {
  const pads: Pad[] = [];
  const pitchY = bh / (perSide + 1);
  const pitchX = bw / (perSide + 1);
  for (let i = 0; i < perSide; i++) {
    const y = -bh / 2 + pitchY * (i + 1);
    pads.push({ x: -bw / 2 - padL / 2 + 0.1, y, w: padL, h: padW }); // left
    pads.push({ x: bw / 2 + padL / 2 - 0.1, y, w: padL, h: padW });  // right
    const x = -bw / 2 + pitchX * (i + 1);
    pads.push({ x, y: -bh / 2 - padL / 2 + 0.1, w: padW, h: padL }); // top
    pads.push({ x, y: bh / 2 + padL / 2 - 0.1, w: padW, h: padL });  // bottom
  }
  return pads;
}
function rowPads(n: number, pitch: number, edgeY: number, padW: number, padH: number): Pad[] {
  const pads: Pad[] = [];
  const total = (n - 1) * pitch;
  for (let i = 0; i < n; i++) pads.push({ x: -total / 2 + i * pitch, y: edgeY, w: padW, h: padH });
  return pads;
}
function chipPads(gap: number, padW: number, padH: number): Pad[] {
  return [{ x: -gap / 2, y: 0, w: padW, h: padH }, { x: gap / 2, y: 0, w: padW, h: padH }];
}

function buildFp(category: string, qty: number): Fp {
  switch (category) {
    case 'mcu': return { bw: 9, bh: 9, shape: 'qfp', pads: qfpPads(9, 9, 8, 1.5, 0.4) };
    case 'esc': case 'motor_driver': return { bw: 7, bh: 7, shape: 'qfp', pads: qfpPads(7, 7, 5, 1.4, 0.4) };
    case 'storage': case 'level_shifter': return { bw: 5, bh: 4, shape: 'qfp', pads: qfpPads(5, 4, 4, 1.2, 0.35) };
    case 'imu': case 'barometer': case 'magnetometer': case 'sensor': case 'current_sensor':
      return { bw: 3, bh: 3, shape: 'qfp', pads: qfpPads(3, 3, 3, 0.9, 0.3) };
    case 'gps': return { bw: 16, bh: 12, shape: 'module', pads: rowPads(7, 1.8, 6.6, 0.9, 1.6) };
    case 'radio': return { bw: 17, bh: 10, shape: 'module', pads: rowPads(8, 1.7, 5.6, 0.8, 1.4) };
    case 'regulator': case 'mosfet': return { bw: 2.9, bh: 1.6, shape: 'sot', pads: [{ x: -1.1, y: -0.95, w: 0.9, h: 0.9 }, { x: 1.1, y: -0.95, w: 0.9, h: 0.9 }, { x: 0, y: 0.95, w: 0.9, h: 0.9 }] };
    case 'power': return { bw: 4, bh: 3.5, shape: 'qfp', pads: qfpPads(4, 3.5, 3, 1, 0.35) };
    case 'connector': return { bw: Math.max(2.6, Math.min(qty || 4, 8) * 2.54), bh: 2.54, shape: 'header', pads: rowPads(Math.max(2, Math.min(qty || 4, 8)), 2.54, 0, 1.1, 1.7) };
    case 'crystal': return { bw: 3.2, bh: 2.5, shape: 'chip', pads: chipPads(2.4, 1.2, 1.4) };
    case 'capacitor': case 'resistor': case 'led': case 'diode':
      return { bw: 1.6, bh: 0.8, shape: 'chip', pads: chipPads(1.5, 0.7, 0.9) };
    case 'buzzer': return { bw: 12, bh: 12, shape: 'circle', pads: chipPads(7, 1.6, 1.6) };
    case 'button': return { bw: 4.8, bh: 3.4, shape: 'chip', pads: [
      { x: -2.5, y: -1.15, w: 1.1, h: 0.95 }, { x: 2.5, y: -1.15, w: 1.1, h: 0.95 },
      { x: -2.5, y: 1.15, w: 1.1, h: 0.95 }, { x: 2.5, y: 1.15, w: 1.1, h: 0.95 }] };
    case 'switch': return { bw: 6.7, bh: 3.5, shape: 'chip', pads: [
      { x: -2, y: 1.5, w: 0.85, h: 0.9 }, { x: 0, y: 1.5, w: 0.85, h: 0.9 }, { x: 2, y: 1.5, w: 0.85, h: 0.9 },
      { x: -2.9, y: -1.5, w: 0.9, h: 0.9 }, { x: 2.9, y: -1.5, w: 0.9, h: 0.9 }] };
    default: return { bw: 2.4, bh: 1.4, shape: 'chip', pads: chipPads(2, 0.8, 1) };
  }
}

// Infer button/switch from part number or role when the backend tags it generically.
function inferCat(comp: any): string {
  const cat = comp.category || 'other';
  if (cat === 'button' || cat === 'switch') return cat;
  const s = `${comp.part_number || comp.part || ''} ${comp.role || ''}`.toLowerCase();
  if (/slide[\s_-]*switch|spdt|sp3t|\bslide\b/.test(s)) return 'switch';
  if (/tact|tactile|push[\s_-]*button|momentary|\bbutton\b|reset|\bboot\b|\bkey\b/.test(s)) return 'button';
  if (/\bswitch\b|\bsw\d/.test(s)) return 'switch';
  return cat;
}

interface PlacedFp { ref: string; comp: any; fp: Fp; cat: string }

const PXMM = 6;          // base px per mm
const clamp = (v: number, lo: number, hi: number) => Math.max(lo, Math.min(hi, v));

// ── 3D (isometric) constants ────────────────────────────────────────────
const COS30 = Math.cos(Math.PI / 6), SIN30 = 0.5;
const COMP_H: Record<string, number> = {
  mcu: 1.4, esc: 1.6, motor_driver: 1.6, gps: 3, radio: 2.6, regulator: 1.1, mosfet: 1.1,
  power: 1.4, storage: 1, level_shifter: 1, imu: 0.9, barometer: 0.9, magnetometer: 0.9,
  sensor: 0.9, current_sensor: 0.9, connector: 6, crystal: 3.6, capacitor: 0.9,
  resistor: 0.5, led: 0.9, diode: 0.5, buzzer: 9, button: 2.6, switch: 1.9,
};
const compH = (cat: string) => COMP_H[cat] ?? 1;
const BODY_COL: Record<string, string> = {
  resistor: '#1a1a1a', capacitor: '#caa46b', crystal: '#b9bcc2', buzzer: '#101014',
  led: '#d7443f', diode: '#15151a', connector: '#101014', button: '#b9bcc2', switch: '#b9bcc2',
};
const bodyCol = (cat: string) => BODY_COL[cat] || '#1b1b24';
function shade(hex: string, f: number): string {
  const n = hex.replace('#', '');
  const r = parseInt(n.slice(0, 2), 16), g = parseInt(n.slice(2, 4), 16), b = parseInt(n.slice(4, 6), 16);
  const cl = (v: number) => Math.max(0, Math.min(255, Math.round(v * f)));
  return `rgb(${cl(r)},${cl(g)},${cl(b)})`;
}

// Category-specific footprint detailing drawn on top of the generic body —
// pushes the board toward a real LCEDA/EasyEDA look (antennas, cans, sockets).
function FpDetail({ cat, fp, silkOn }: { cat: string; fp: Fp; silkOn: boolean }) {
  const w = fp.bw, h = fp.bh;
  const COPPER = '#c4863a';
  const f2 = (n: number) => n.toFixed(2);
  if (cat === 'radio') {
    // WiFi/BT module: meander PCB-antenna across the top + shield seam + brand dot
    const ax = -w / 2 + 1.2, ay = -h / 2 + 1.1, span = w - 2.4, n = 7, seg = span / n, amp = 1.4;
    let d = `M ${f2(ax)} ${f2(ay + amp)}`;
    for (let i = 0; i < n; i++) {
      const x0 = ax + i * seg, x1 = x0 + seg / 2;
      d += ` L ${f2(x0)} ${f2(ay)} L ${f2(x1)} ${f2(ay)} L ${f2(x1)} ${f2(ay + amp)} L ${f2(x0 + seg)} ${f2(ay + amp)}`;
    }
    return (
      <g style={{ pointerEvents: 'none' }}>
        <rect x={-w / 2 + 0.5} y={-h / 2 + 0.5} width={w - 1} height={h - 1} rx={0.4} fill="none" stroke="rgba(120,128,86,0.55)" strokeWidth={0.12} />
        <path d={d} fill="none" stroke={COPPER} strokeWidth={0.3} />
        <circle cx={w / 2 - 1.3} cy={h / 2 - 1.3} r={0.5} fill="#141414" />
      </g>
    );
  }
  if (cat === 'gps') {
    // GPS module with metal patch-antenna can
    return <rect x={-w / 2 + 1.2} y={-h / 2 + 1.2} width={w - 2.4} height={h - 2.4} rx={0.6} fill="url(#metal)" stroke="rgba(0,0,0,0.3)" strokeWidth={0.12} style={{ pointerEvents: 'none' }} />;
  }
  if (cat === 'connector') {
    if (fp.pads.length > 3) return null; // pin header — let the gold pins show, no shell
    // USB-C / power-jack shell mouth
    return (
      <g style={{ pointerEvents: 'none' }}>
        <rect x={-w / 2 + 0.4} y={-h / 2 + 0.4} width={w - 0.8} height={h - 0.8} rx={Math.min(h, 2.4) / 2} fill="url(#metal)" stroke="rgba(0,0,0,0.4)" strokeWidth={0.12} />
        <rect x={-w / 2 + 1.1} y={-0.55} width={w - 2.2} height={1.1} rx={0.55} fill="#0c0c0c" opacity={0.55} />
      </g>
    );
  }
  if (cat === 'storage') {
    // microSD socket — metal cover + card-slot seam
    return (
      <g style={{ pointerEvents: 'none' }}>
        <rect x={-w / 2 + 0.3} y={-h / 2 + 0.3} width={w - 0.6} height={h - 0.6} rx={0.4} fill="url(#metal)" stroke="rgba(0,0,0,0.3)" strokeWidth={0.12} />
        <line x1={-w / 2 + 1} y1={h / 2 - 0.7} x2={w / 2 - 1} y2={h / 2 - 0.7} stroke="rgba(0,0,0,0.35)" strokeWidth={0.18} />
      </g>
    );
  }
  if (cat === 'crystal') {
    return <rect x={-w / 2 + 0.25} y={-h / 2 + 0.25} width={w - 0.5} height={h - 0.5} rx={Math.min(w, h) * 0.45} fill="url(#metal)" stroke="rgba(0,0,0,0.3)" strokeWidth={0.1} style={{ pointerEvents: 'none' }} />;
  }
  if (cat === 'button') {
    // tactile switch: metal can + round actuator cap
    const r = Math.min(w, h) * 0.34;
    return (
      <g style={{ pointerEvents: 'none' }}>
        <rect x={-w / 2 + 0.3} y={-h / 2 + 0.3} width={w - 0.6} height={h - 0.6} rx={0.35} fill="url(#metal)" stroke="rgba(0,0,0,0.3)" strokeWidth={0.1} />
        <circle cx={0} cy={0} r={r} fill="#26262b" stroke="rgba(255,255,255,0.28)" strokeWidth={0.12} />
        <circle cx={0} cy={0} r={r * 0.5} fill="#3a3a42" />
      </g>
    );
  }
  if (cat === 'switch') {
    // slide switch: metal can + slot + amber slider nub
    return (
      <g style={{ pointerEvents: 'none' }}>
        <rect x={-w / 2 + 0.3} y={-h / 2 + 0.3} width={w - 0.6} height={h - 0.6} rx={0.35} fill="url(#metal)" stroke="rgba(0,0,0,0.3)" strokeWidth={0.1} />
        <rect x={-w / 2 + 1} y={-0.5} width={w - 2} height={1.0} rx={0.4} fill="#18181c" opacity={0.7} />
        <rect x={-1.0} y={-0.7} width={1.4} height={1.4} rx={0.2} fill="#d7b15a" stroke="rgba(0,0,0,0.4)" strokeWidth={0.1} />
      </g>
    );
  }
  if ((cat === 'regulator' || cat === 'mosfet') && silkOn) {
    return <line x1={-w / 2 + 0.5} y1={-h / 4} x2={w / 2 - 0.5} y2={-h / 4} stroke="rgba(255,255,255,0.22)" strokeWidth={0.1} style={{ pointerEvents: 'none' }} />;
  }
  return null;
}

export default function PcbView({ result, onDelete, onCursor, onSelect, focusPart }: PcbViewProps) {
  const pcb = result?.pcb || {};
  const board = pcb.board || {};
  const W = board.width_mm || 50;
  const H = board.height_mm || 50;
  const layers = board.layers || (pcb.layer_stackup?.length) || 2;
  const stack = (pcb.layer_stackup && pcb.layer_stackup.length)
    ? pcb.layer_stackup.map((l: any) => ({ name: l.name, type: l.type }))
    : (FALLBACK_STACK[layers] || FALLBACK_STACK[2]);
  const dr = pcb.design_rules || {};
  const comps: any[] = result?.components || [];
  const conns: any[] = result?.connection_graph || result?.netlist || [];

  const [zoom, setZoom] = useState(1);
  const [pan, setPan] = useState({ x: 70, y: 50 });
  const [panning, setPanning] = useState(false);
  const [drag, setDrag] = useState<string | null>(null);
  const [sel, setSel] = useState<string | null>(null);
  const [flip, setFlip] = useState(false);
  const [mode, setMode] = useState<'2d' | '3d'>('2d');
  const [rot, setRot] = useState(0.5);
  const panStart = useRef({ x: 0, y: 0 });
  const last = useRef({ x: 0, y: 0 });
  const rotating = useRef(false);
  const rotStart = useRef({ x: 0, rot: 0 });
  const [vis, setVis] = useState({ top: true, bottom: true, pads: true, silk: true, vias: true, pour: true, ratsnest: true, labels: false, courtyard: false });
  const [maximized, setMaximized] = useState(false);
  const [hover, setHover] = useState<string | null>(null);
  const [maskColor, setMaskColor] = useState<string>('blue');
  const pal = MASK[maskColor] || MASK.blue;

  // ── Manual editing: route tool, hand-drawn traces, footprint rotation, DRC ──
  const [tool, setTool] = useState<'select' | 'route'>('select');
  const [routeLayer, setRouteLayer] = useState<'top' | 'bottom'>('top');
  const [userTraces, setUserTraces] = useState<{ id: string; layer: 'top' | 'bottom'; width: number; pts: { x: number; y: number }[] }[]>([]);
  const [routing, setRouting] = useState<{ x: number; y: number }[] | null>(null);
  const [cursorMM, setCursorMM] = useState<{ x: number; y: number } | null>(null);
  const [rotMap, setRotMap] = useState<Record<string, number>>({});
  const [showDrc, setShowDrc] = useState(true);
  const boardRef = useRef<HTMLDivElement>(null);
  const routeWidth = Math.max(0.2, dr.min_trace_mm || board.min_trace_width_mm || 0.2);

  // Esc exits fullscreen
  useEffect(() => {
    if (!maximized) return;
    const onKey = (e: KeyboardEvent) => { if (e.key === 'Escape') setMaximized(false); };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [maximized]);

  // ── refs + footprints + part→ref map ──
  const placed = useMemo<PlacedFp[]>(() => {
    const cnt: Record<string, number> = {};
    return comps.map((comp) => {
      const cat = inferCat(comp);
      const p = refPrefix(cat);
      cnt[p] = (cnt[p] || 0) + 1;
      return { ref: `${p}${cnt[p]}`, comp, fp: buildFp(cat, comp.quantity), cat };
    });
  }, [comps]);

  const partToRef = useMemo(() => {
    const m: Record<string, string> = {};
    placed.forEach(({ ref, comp }) => { const pn = comp.part_number || comp.part || ref; if (!(pn in m)) m[pn] = ref; });
    return m;
  }, [placed]);

  // Per-pin net labels for header/connector footprints (silkscreen, like the reference).
  const headerNets = useMemo<Record<string, string[]>>(() => {
    const conns = result?.connection_graph || result?.netlist || [];
    const m: Record<string, string[]> = {};
    placed.forEach(({ ref, comp, fp }) => {
      if (fp.shape !== 'header') return;
      const pn = comp.part_number || comp.part || ref;
      const labels: string[] = [];
      const seen = new Set<string>();
      conns.forEach((e: any) => {
        const lbl = e.from === pn ? (e.from_pin || e.signal) : e.to === pn ? (e.to_pin || e.signal) : '';
        if (!lbl) return;
        const s = shortNet(lbl);
        if (!seen.has(s)) { seen.add(s); labels.push(s); }
      });
      if (labels.length) m[ref] = labels.slice(0, fp.pads.length);
    });
    return m;
  }, [placed, result]);

  // ── grid placement (MCU centre, functional grouping), in mm ──
  const autoPos = useMemo<Record<string, { x: number; y: number }>>(() => {
    const pos: Record<string, { x: number; y: number }> = {};
    if (placed.length === 0) return pos;
    const margin = 6;
    const cell = Math.max(...placed.map((p) => Math.max(p.fp.bw, p.fp.bh))) + 5;
    const cols = Math.max(1, Math.floor((W - margin * 2) / cell));
    const order = [...placed].sort((a, b) => {
      const rank = (x: PlacedFp) => (x.comp.category === 'mcu' ? 0 : ['regulator', 'power', 'connector'].includes(x.comp.category) ? 2 : 1);
      return rank(a) - rank(b);
    });
    const rows = Math.ceil(order.length / cols);
    const gridW = cols * cell, gridH = rows * cell;
    const ox = (W - gridW) / 2 + cell / 2;
    const oy = (H - gridH) / 2 + cell / 2;
    // central slot for the MCU
    const centerIdx = Math.floor(rows / 2) * cols + Math.floor(cols / 2);
    const mcu = order.findIndex((p) => p.comp.category === 'mcu');
    if (mcu > 0) { const t = order[centerIdx]; order[centerIdx] = order[mcu]; order[mcu] = t; }
    order.forEach((p, i) => {
      const r = Math.floor(i / cols), col = i % cols;
      pos[p.ref] = {
        x: clamp(ox + col * cell, margin + p.fp.bw / 2, W - margin - p.fp.bw / 2),
        y: clamp(oy + r * cell, margin + p.fp.bh / 2, H - margin - p.fp.bh / 2),
      };
    });
    return pos;
  }, [placed, W, H]);

  const [pos, setPos] = useState<Record<string, { x: number; y: number }>>({});
  useEffect(() => { setPos({ ...autoPos }); setSel(null); setUserTraces([]); setRouting(null); setRotMap({}); }, [autoPos]);

  // Board-mm coordinate from a mouse event (inverts pan/zoom/flip).
  const boardXY = useCallback((e: React.MouseEvent | { clientX: number; clientY: number }) => {
    const r = boardRef.current?.getBoundingClientRect();
    if (!r) return { x: 0, y: 0 };
    let x = (e.clientX - r.left - pan.x) / (PXMM * zoom);
    let y = (e.clientY - r.top - pan.y) / (PXMM * zoom);
    if (flip) x = W - x;
    return { x, y };
  }, [pan, zoom, flip, W]);

  // Pad centres (mm) for snapping hand-drawn traces to real copper.
  const padCenters = useMemo(() => {
    const out: { x: number; y: number }[] = [];
    placed.forEach((p) => { const o = pos[p.ref]; if (!o) return; p.fp.pads.forEach((pd) => out.push({ x: o.x + pd.x, y: o.y + pd.y })); });
    return out;
  }, [placed, pos]);
  const snapPt = useCallback((pt: { x: number; y: number }) => {
    let best = pt, bd = 1.3 * 1.3;
    padCenters.forEach((pc) => { const dd = (pc.x - pt.x) ** 2 + (pc.y - pt.y) ** 2; if (dd < bd) { bd = dd; best = pc; } });
    return best;
  }, [padCenters]);
  const finishRoute = useCallback(() => {
    setRouting((r) => {
      if (r && r.length >= 2) setUserTraces((t) => [...t, { id: `ut${Date.now().toString(36)}`, layer: routeLayer, width: routeWidth, pts: r }]);
      return null;
    });
  }, [routeLayer, routeWidth]);

  // ── full netlist: signal nets + auto power/ground so every part is wired ──
  const traces = useMemo(() => {
    type Tr = { key: string; d: string; pts: { x: number; y: number }[]; layer: 'top' | 'bottom'; kind: 'signal' | 'power' | 'ground'; net: string; a: string; b: string; via?: { x: number; y: number }[] };
    const out: Tr[] = [];
    const padAt = (ref: string, which: 'first' | 'last' | 'near', target?: { x: number; y: number }) => {
      const pf = placed.find((p) => p.ref === ref); const o = pos[ref];
      if (!pf || !o || !pf.fp.pads.length) return null;
      let pd = pf.fp.pads[0];
      if (which === 'last') pd = pf.fp.pads[pf.fp.pads.length - 1];
      else if (which === 'near' && target) pd = pf.fp.pads.reduce((m, p) =>
        ((o.x + p.x - target.x) ** 2 + (o.y + p.y - target.y) ** 2 < (o.x + m.x - target.x) ** 2 + (o.y + m.y - target.y) ** 2) ? p : m, pf.fp.pads[0]);
      return { x: o.x + pd.x, y: o.y + pd.y };
    };
    const route = (s: { x: number; y: number }, e: { x: number; y: number }) => {
      const mx = (s.x + e.x) / 2;
      return { pts: [s, { x: mx, y: s.y }, { x: mx, y: e.y }, e], d: `M ${s.x} ${s.y} L ${mx} ${s.y} L ${mx} ${e.y} L ${e.x} ${e.y}` };
    };

    // signal nets from the connection graph (power/ground handled comprehensively below)
    let li = 0;
    conns.forEach((conn, i) => {
      const type = (conn.type || conn.net_type || '').toLowerCase();
      if (type === 'power' || type === 'ground') return;
      const ar = partToRef[conn.from ?? conn.from_component];
      const br = partToRef[conn.to ?? conn.to_component];
      if (!ar || !br || ar === br || !pos[ar] || !pos[br]) return;
      const s = padAt(ar, 'near', pos[br]), e = padAt(br, 'near', pos[ar]);
      if (!s || !e) return;
      const layer: 'top' | 'bottom' = li++ % 3 === 2 ? 'bottom' : 'top';
      out.push({ key: `s${i}`, ...route(s, e), layer, kind: 'signal', net: conn.signal || conn.net_name || 'NET', a: ar, b: br, via: layer === 'bottom' ? [s, e] : undefined });
    });

    // full power + ground nets — greedy nearest-neighbour daisy chain visiting every part
    const refs = placed.map((p) => p.ref).filter((r) => pos[r]);
    const chain = (start: string) => {
      const rem = new Set(refs); const ord = [start]; rem.delete(start); let cur = start;
      while (rem.size) { let best = ''; let bd = Infinity; rem.forEach((r) => { const a = pos[cur], b = pos[r]; const dd = (a.x - b.x) ** 2 + (a.y - b.y) ** 2; if (dd < bd) { bd = dd; best = r; } }); ord.push(best); rem.delete(best); cur = best; }
      return ord;
    };
    if (refs.length > 1) {
      const src = placed.find((p) => p.comp.category === 'regulator')?.ref || placed.find((p) => p.comp.category === 'mcu')?.ref || refs[0];
      const vcc = chain(src);
      for (let i = 0; i < vcc.length - 1; i++) { const s = padAt(vcc[i], 'first'), e = padAt(vcc[i + 1], 'first'); if (s && e) out.push({ key: `v${i}`, ...route(s, e), layer: 'top', kind: 'power', net: 'VCC', a: vcc[i], b: vcc[i + 1] }); }
      const gnd = chain(refs[refs.length - 1]);
      for (let i = 0; i < gnd.length - 1; i++) { const s = padAt(gnd[i], 'last'), e = padAt(gnd[i + 1], 'last'); if (s && e) out.push({ key: `g${i}`, ...route(s, e), layer: 'bottom', kind: 'ground', net: 'GND', a: gnd[i], b: gnd[i + 1], via: [s, e] }); }
    }
    return out;
  }, [conns, placed, pos, partToRef]);

  // net colour (beginner-friendly: power=red, ground=blue, signals by layer)
  const netColor = (t: { kind: string; layer: string }) => t.kind === 'power' ? '#e0524d' : t.kind === 'ground' ? '#37a8c4' : (t.layer === 'top' ? TOP_CU : BOT_CU);

  // ── via stitching grid (over ground pour) ──
  const stitch = useMemo(() => {
    if (!pcb.via_stitching) return [] as { x: number; y: number }[];
    const pts: { x: number; y: number }[] = [];
    const step = Math.max(6, Math.min(W, H) / 8);
    for (let x = step; x < W - 3; x += step)
      for (let y = step; y < H - 3; y += step) {
        const occupied = placed.some((p) => { const o = pos[p.ref]; return o && Math.abs(o.x - x) < p.fp.bw / 2 + 2 && Math.abs(o.y - y) < p.fp.bh / 2 + 2; });
        if (!occupied) pts.push({ x, y });
      }
    return pts;
  }, [pcb.via_stitching, W, H, placed, pos]);

  // ── interaction ──
  const onWheel = useCallback((e: React.WheelEvent) => { e.preventDefault(); setZoom((z) => clamp(z * (e.deltaY > 0 ? 0.9 : 1.1), 0.3, 6)); }, []);
  const onDown = useCallback((e: React.MouseEvent) => {
    // Route tool: each left-click drops a (pad-snapped) trace vertex.
    if (mode === '2d' && tool === 'route' && e.button === 0 && !e.altKey) {
      const pt = snapPt(boardXY(e));
      setRouting((r) => (r ? [...r, pt] : [pt]));
      e.preventDefault(); return;
    }
    if (e.button === 1 || (e.button === 0 && e.altKey)) { setPanning(true); panStart.current = { x: e.clientX - pan.x, y: e.clientY - pan.y }; e.preventDefault(); }
    else if (e.button === 0) {
      if (mode === '3d') { rotating.current = true; rotStart.current = { x: e.clientX, rot }; }
      else {
        // Left-drag on empty board pans (footprint drags stop propagation first).
        setSel(null);
        setPanning(true);
        panStart.current = { x: e.clientX - pan.x, y: e.clientY - pan.y };
      }
    }
  }, [pan, mode, rot, tool, snapPt, boardXY]);
  const onMove = useCallback((e: React.MouseEvent) => {
    if (onCursor && mode === '2d') { const p = boardXY(e); onCursor({ x: p.x, y: p.y, unit: 'mm' }); }
    if (mode === '2d' && tool === 'route' && routing) setCursorMM(snapPt(boardXY(e)));
    if (panning) setPan({ x: e.clientX - panStart.current.x, y: e.clientY - panStart.current.y });
    else if (rotating.current) setRot(rotStart.current.rot + (e.clientX - rotStart.current.x) * 0.008);
    else if (drag) {
      const dx = (e.clientX - last.current.x) / (PXMM * zoom);
      const dy = (e.clientY - last.current.y) / (PXMM * zoom);
      last.current = { x: e.clientX, y: e.clientY };
      setPos((pv) => { const o = pv[drag]; return o ? { ...pv, [drag]: { x: o.x + dx, y: o.y + dy } } : pv; });
    }
  }, [panning, drag, zoom, mode, tool, routing, snapPt, boardXY, onCursor]);

  // Report selection to the shell Inspector.
  useEffect(() => {
    if (!onSelect) return;
    const p = placed.find((x) => x.ref === sel);
    if (p) onSelect({ ref: p.ref, partNumber: p.comp.part_number || p.comp.part, category: p.cat, value: p.comp.value, pins: p.fp.pads.length, role: p.comp.role });
    else onSelect(null);
  }, [sel, placed, onSelect]);

  // External selection from the design tree (by part number): select + centre.
  useEffect(() => {
    if (!focusPart) return;
    const p = placed.find((x) => (x.comp.part_number || x.comp.part) === focusPart.part);
    if (!p) return;
    setSel(p.ref);
    const o = pos[p.ref];
    if (o) setPan({ x: 240 - o.x * PXMM * zoom, y: 170 - o.y * PXMM * zoom });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [focusPart]);
  const onUp = useCallback(() => { setPanning(false); setDrag(null); rotating.current = false; }, []);
  const startDrag = useCallback((e: React.MouseEvent, ref: string) => {
    if (mode === '2d' && tool === 'route') { return; } // let the click reach the board to route
    e.stopPropagation();
    if (e.altKey || mode === '3d') { setSel(ref); return; }
    setDrag(ref); setSel(ref); last.current = { x: e.clientX, y: e.clientY };
  }, [mode, tool]);
  const fit = useCallback(() => { setZoom(1); setPan(mode === '3d' ? { x: 330, y: 200 } : { x: 70, y: 50 }); }, [mode]);
  const toggleMode = useCallback(() => {
    setMode((m) => {
      const next = m === '2d' ? '3d' : '2d';
      setZoom(1); setPan(next === '3d' ? { x: 330, y: 200 } : { x: 70, y: 50 });
      return next;
    });
  }, []);

  const hasData = comps.length > 0;
  const selPlaced = placed.find((p) => p.ref === sel);

  // Delete the selected footprint with Del / Backspace
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      const tag = (e.target as HTMLElement)?.tagName;
      if (tag === 'TEXTAREA' || tag === 'INPUT') return;
      if ((e.key === 'Delete' || e.key === 'Backspace') && selPlaced && onDelete) {
        e.preventDefault();
        onDelete(selPlaced.comp.part_number || selPlaced.comp.part);
        setSel(null);
      }
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [selPlaced, onDelete]);

  const specs: [string, string][] = [
    ['Dimensions', `${W} × ${H} mm`],
    ['Layers', `${layers}`],
    ['Thickness', `${board.thickness_mm || 1.6} mm`],
    ['Copper', `${board.copper_weight_oz || 1} oz`],
    ['Components', `${comps.length}`],
    ['Difficulty', `${pcb.estimated_difficulty || '—'}`],
  ];
  const rules: [string, string][] = [
    ['Min trace', `${dr.min_trace_mm || board.min_trace_width_mm || 0.2} mm`],
    ['Min clearance', `${dr.min_clearance_mm || 0.2} mm`],
    ['Min via drill', `${dr.min_via_drill_mm || board.min_via_size_mm || 0.3} mm`],
    ['Max current', `${dr.max_current_per_mm || 1} A/mm`],
  ];

  const TOGGLES: [keyof typeof vis, string, string][] = [
    ['top', 'Top Cu', TOP_CU], ['bottom', 'Bot Cu', BOT_CU], ['pads', 'Pads', PAD],
    ['silk', 'Silk', SILK], ['vias', 'Vias', VIA], ['pour', 'Pour', '#1f7a4d'],
    ['ratsnest', 'Traces', '#7a8ba3'], ['labels', 'Net labels', c.cyan], ['courtyard', 'Courtyard', COURTYARD],
  ];

  // nets touching the hovered/selected part (for the beginner-friendly highlight)
  const focusRef = hover || sel;
  const focusNets = focusRef ? traces.filter((t) => t.a === focusRef || t.b === focusRef) : [];

  // ── Live DRC: footprint courtyard overlaps + under-width hand traces ──
  const drc = useMemo(() => {
    const v: { x: number; y: number; msg: string }[] = [];
    const arr = placed.filter((p) => pos[p.ref]);
    for (let i = 0; i < arr.length; i++) for (let j = i + 1; j < arr.length; j++) {
      const a = arr[i], b = arr[j], oa = pos[a.ref], ob = pos[b.ref];
      const cl = (dr.min_clearance_mm || 0.2);
      const ox = Math.min(oa.x + a.fp.bw / 2, ob.x + b.fp.bw / 2) - Math.max(oa.x - a.fp.bw / 2, ob.x - b.fp.bw / 2);
      const oy = Math.min(oa.y + a.fp.bh / 2, ob.y + b.fp.bh / 2) - Math.max(oa.y - a.fp.bh / 2, ob.y - b.fp.bh / 2);
      if (ox > -cl && oy > -cl) v.push({ x: (oa.x + ob.x) / 2, y: (oa.y + ob.y) / 2, msg: `${a.ref} ↔ ${b.ref} clearance` });
    }
    const minT = dr.min_trace_mm || board.min_trace_width_mm || 0.2;
    userTraces.forEach((t) => { if (t.width < minT && t.pts.length) v.push({ x: t.pts[0].x, y: t.pts[0].y, msg: `trace < ${minT}mm` }); });
    return v;
  }, [placed, pos, userTraces, dr, board]);

  // Route-tool keys: Enter/double-click finishes a trace, Esc cancels; R rotates the
  // selected footprint 90°.
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      const tag = (e.target as HTMLElement)?.tagName;
      if (tag === 'TEXTAREA' || tag === 'INPUT') return;
      if (e.key === 'Escape' && routing) { e.preventDefault(); setRouting(null); }
      else if (e.key === 'Enter' && routing) { e.preventDefault(); finishRoute(); }
      else if (e.key.toLowerCase() === 'r' && sel) { e.preventDefault(); setRotMap((m) => ({ ...m, [sel]: ((m[sel] || 0) + 90) % 360 })); }
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [routing, finishRoute, sel]);

  return (
    <div style={maximized
      ? { position: 'fixed', inset: 0, zIndex: 1000, display: 'flex', flexDirection: 'column', background: c.bg }
      : { height: '100%', display: 'flex', flexDirection: 'column', background: c.bg }}>
      {/* toolbar */}
      <div style={{ display: 'flex', alignItems: 'center', gap: 6, padding: '6px 12px', borderBottom: `1px solid ${c.border}`, background: c.bg2, flexShrink: 0 }}>
        <span style={{ fontSize: 11, fontWeight: 700, color: c.text2, letterSpacing: 0.3 }}>PCB</span>
        <span style={{ fontSize: 10.5, color: c.green }}>{layers}L · {W}×{H}mm</span>
        {[{ l: '⊡ Fit', a: fit }, { l: '＋', a: () => setZoom((z) => clamp(z * 1.2, 0.3, 6)) }, { l: '－', a: () => setZoom((z) => clamp(z / 1.2, 0.3, 6)) }].map((b) => (
          <button key={b.l} onClick={b.a} style={{ padding: '4px 9px', background: c.card2, border: `1px solid ${c.border}`, borderRadius: 5, color: c.textMuted, fontSize: 11, cursor: 'pointer' }}>{b.l}</button>
        ))}
        <button onClick={() => setFlip((f) => !f)} style={{ padding: '4px 9px', background: flip ? c.cyanGlow : c.card2, border: `1px solid ${c.border}`, borderRadius: 5, color: flip ? c.cyan : c.textMuted, fontSize: 11, cursor: 'pointer' }}>⇄ {flip ? 'Bottom' : 'Top'}</button>
        <button onClick={toggleMode} style={{ padding: '4px 11px', background: mode === '3d' ? `linear-gradient(135deg, ${c.cyan}, ${c.blue})` : c.card2, border: `1px solid ${mode === '3d' ? 'transparent' : c.border}`, borderRadius: 5, color: mode === '3d' ? '#fff' : c.textMuted, fontSize: 11, fontWeight: 600, cursor: 'pointer' }}>🧊 {mode === '3d' ? '3D' : '2D'}</button>
        <button onClick={() => setMaximized((m) => !m)} title={maximized ? 'Exit fullscreen (Esc)' : 'Fullscreen board'} style={{ padding: '4px 10px', background: maximized ? c.cyanGlow : c.card2, border: `1px solid ${c.border}`, borderRadius: 5, color: maximized ? c.cyan : c.textMuted, fontSize: 11, cursor: 'pointer' }}>{maximized ? '✕ Exit' : '⛶ Fullscreen'}</button>
        {mode === '2d' && (
          <div style={{ display: 'flex', alignItems: 'center', gap: 3, marginLeft: 2 }} title="Solder-mask colour">
            {MASK_KEYS.map((m) => (
              <button key={m} onClick={() => setMaskColor(m)} aria-label={m}
                style={{ width: 16, height: 16, borderRadius: '50%', cursor: 'pointer', background: MASK[m].mid, border: maskColor === m ? `2px solid ${c.cyan}` : `1px solid ${c.border2}`, padding: 0 }} />
            ))}
          </div>
        )}
        {mode === '2d' && (
          <>
            <div style={{ width: 1, height: 18, background: c.border, margin: '0 2px' }} />
            <button onClick={() => { setTool((t) => (t === 'route' ? 'select' : 'route')); setRouting(null); }} title="Route trace (click pad→pad, double-click/Enter to finish, Esc cancels)"
              style={{ padding: '4px 9px', background: tool === 'route' ? `linear-gradient(135deg, ${c.cyan}, ${c.blue})` : c.card2, border: `1px solid ${tool === 'route' ? 'transparent' : c.border}`, borderRadius: 5, color: tool === 'route' ? '#fff' : c.textMuted, fontSize: 11, fontWeight: 600, cursor: 'pointer' }}>╱ Route</button>
            {tool === 'route' && (
              <button onClick={() => setRouteLayer((l) => (l === 'top' ? 'bottom' : 'top'))} title="Active routing layer"
                style={{ padding: '4px 9px', background: c.card2, border: `1px solid ${c.border}`, borderRadius: 5, color: routeLayer === 'top' ? TOP_CU : BOT_CU, fontSize: 11, fontWeight: 600, cursor: 'pointer' }}>
                {routeLayer === 'top' ? 'F.Cu' : 'B.Cu'}
              </button>
            )}
            <button onClick={() => setShowDrc((v) => !v)} title="Toggle DRC overlay"
              style={{ padding: '4px 9px', background: showDrc && drc.length ? c.redGlow : c.card2, border: `1px solid ${c.border}`, borderRadius: 5, color: drc.length ? c.red : c.textMuted, fontSize: 11, cursor: 'pointer' }}>
              ⚠ DRC {drc.length}
            </button>
          </>
        )}
        <div style={{ marginLeft: 'auto', display: 'flex', gap: 12, alignItems: 'center' }}>
          <span style={{ fontSize: 10, color: c.textDim }}>{Math.round(zoom * 100)}%</span>
          {comps.length > 0 && <span style={{ fontSize: 10, color: c.textDim }}>{comps.length} fp · {traces.length + userTraces.length} traces</span>}
          {tool === 'route' && <span style={{ fontSize: 10, color: c.cyan }}>{routing ? 'click pads · ⏎ finish · Esc cancel' : 'click a pad to start'}</span>}
          {sel && <span style={{ fontSize: 10, color: c.green }}>{sel}{rotMap[sel] ? ` · ${rotMap[sel]}°` : ''}</span>}
          <span style={{ fontSize: 9, color: c.textDim, marginLeft: 4 }}>V=pan · R=rotate</span>
        </div>
      </div>

      {!hasData ? (
        <div style={{ flex: 1, display: 'flex', flexDirection: 'column', alignItems: 'center', justifyContent: 'center', color: c.textDim, gap: 10 }}>
          <div style={{ fontSize: 44, opacity: 0.3 }}>🔲</div>
          <div style={{ fontSize: 13 }}>No PCB data — generate a circuit first.</div>
        </div>
      ) : (
        <div style={{ flex: 1, display: 'flex', overflow: 'hidden' }}>
          {/* board canvas */}
          <div ref={boardRef} style={{ flex: 1, position: 'relative', overflow: 'hidden', background: `radial-gradient(120% 90% at 50% -10%, rgba(255,255,255,0.05), transparent 45%), radial-gradient(circle at 50% 40%, rgba(0,210,160,0.05), transparent 70%), ${c.bg}`, cursor: panning ? 'grabbing' : (mode === '2d' && tool === 'route') ? 'crosshair' : 'grab' }}
            onWheel={onWheel} onMouseDown={onDown} onMouseMove={onMove} onMouseUp={onUp} onMouseLeave={() => { onUp(); onCursor?.(null); }} onDoubleClick={() => { if (tool === 'route') finishRoute(); }}>
            <svg style={{ width: '100%', height: '100%', display: 'block' }}>
              <defs>
                {/* glossy solder-mask substrate (palette-driven) */}
                <radialGradient id="sub" cx="0.4" cy="0.3" r="0.95">
                  <stop offset="0" stopColor={pal.top} />
                  <stop offset="0.55" stopColor={pal.mid} />
                  <stop offset="1" stopColor={pal.edge} />
                </radialGradient>
                {/* ENIG gold pad finish */}
                <radialGradient id="pad" cx="0.38" cy="0.32" r="0.85">
                  <stop offset="0" stopColor="#ffeaa6" /><stop offset="0.5" stopColor={PAD} /><stop offset="1" stopColor="#a47f24" />
                </radialGradient>
                {/* brushed-metal finish for connectors / cans */}
                <linearGradient id="metal" x1="0" y1="0" x2="0" y2="1">
                  <stop offset="0" stopColor="#eef1f5" /><stop offset="0.5" stopColor="#bcc2cc" /><stop offset="1" stopColor="#8b929d" />
                </linearGradient>
                {/* mask sheen sweep across the board */}
                <linearGradient id="sheen" x1="0" y1="0" x2="0.6" y2="1">
                  <stop offset="0" stopColor="rgba(255,255,255,0.12)" /><stop offset="0.3" stopColor="rgba(255,255,255,0.02)" /><stop offset="1" stopColor="rgba(0,0,0,0.18)" />
                </linearGradient>
                {/* dotted copper ground pour — the signature EasyEDA look */}
                <pattern id="pour" width="1.5" height="1.5" patternUnits="userSpaceOnUse">
                  <circle cx="0.75" cy="0.75" r="0.42" fill={pal.pour} opacity="0.55" />
                </pattern>
                <filter id="psel"><feGaussianBlur stdDeviation="0.6" result="g" /><feMerge><feMergeNode in="g" /><feMergeNode in="SourceGraphic" /></feMerge></filter>
                {/* 3D: directional specular highlight overlaid on lit top faces */}
                <linearGradient id="lit" x1="0" y1="0" x2="0.7" y2="1">
                  <stop offset="0" stopColor="rgba(255,255,255,0.24)" /><stop offset="0.45" stopColor="rgba(255,255,255,0.04)" /><stop offset="1" stopColor="rgba(0,0,0,0.14)" />
                </linearGradient>
                {/* 3D: glossy solder-mask top (palette-driven) */}
                <linearGradient id="board3d" x1="0" y1="0" x2="0.5" y2="1">
                  <stop offset="0" stopColor={pal.top} /><stop offset="0.5" stopColor={pal.mid} /><stop offset="1" stopColor={pal.edge} />
                </linearGradient>
                <filter id="sh" x="-50%" y="-50%" width="200%" height="200%"><feGaussianBlur stdDeviation="1.6" /></filter>
              </defs>

              {mode === '2d' && (
              <g transform={`translate(${pan.x} ${pan.y}) scale(${PXMM * zoom})${flip ? ` translate(${W} 0) scale(-1 1)` : ''}`}>
                {/* substrate: FR4 edge bevel + glossy solder mask + dotted pour + sheen */}
                <rect x={-0.4} y={-0.4} width={W + 0.8} height={H + 0.8} rx={2.2} fill="#caa46b" />
                <rect x={0} y={0} width={W} height={H} rx={2} fill="url(#sub)" stroke={pal.edge} strokeWidth={0.3} />
                {vis.pour && <rect x={1} y={1} width={W - 2} height={H - 2} rx={1.5} fill="url(#pour)" style={{ pointerEvents: 'none' }} />}
                <rect x={0} y={0} width={W} height={H} rx={2} fill="url(#sheen)" style={{ pointerEvents: 'none' }} />
                <rect x={0.5} y={0.5} width={W - 1} height={H - 1} rx={1.8} fill="none" stroke="rgba(255,255,255,0.10)" strokeWidth={0.15} />
                <rect x={1.4} y={1.4} width={W - 2.8} height={H - 2.8} rx={1.5} fill="none" stroke="rgba(227,180,74,0.22)" strokeWidth={0.18} strokeDasharray="0.8,0.8" />
                {/* board-edge silkscreen: project label + repo URL (real-board cue) */}
                {vis.silk && (
                  <g style={{ pointerEvents: 'none' }} fill={pal.silk} fontFamily={FONT_MONO} fontWeight={700}>
                    <text x={2.6} y={H - 1.5} fontSize={1.5} textAnchor="start" opacity={0.82}>{String(result?.schematic?.title || result?.title || 'CIRCUIT AI').toUpperCase().slice(0, 26)}</text>
                    <text transform={`translate(${W - 1.3} 2.6) rotate(90)`} fontSize={1.2} textAnchor="start" opacity={0.6}>github.com/circuit-ai</text>
                    <text x={2.6} y={2.8} fontSize={1.1} textAnchor="start" opacity={0.55}>{`${board.width_mm || W}×${board.height_mm || H}mm · ${layers}L`}</text>
                  </g>
                )}

                {/* mounting holes: gold annular ring + plated drill */}
                {[[4, 4], [W - 4, 4], [4, H - 4], [W - 4, H - 4]].map(([mx, my], i) => (
                  <g key={`m${i}`}>
                    <circle cx={mx} cy={my} r={1.7} fill="url(#pad)" />
                    <circle cx={mx} cy={my} r={1.0} fill="#1a1310" />
                    <circle cx={mx} cy={my} r={1.0} fill="none" stroke="rgba(0,0,0,0.5)" strokeWidth={0.15} />
                  </g>
                ))}

                {/* via stitching: gold annular ring + drill */}
                {vis.vias && stitch.map((v, i) => (<g key={`vs${i}`}><circle cx={v.x} cy={v.y} r={0.55} fill="url(#pad)" /><circle cx={v.x} cy={v.y} r={0.2} fill="#15100c" /></g>))}

                {/* traces: net-coloured copper tracks (power=red, ground=blue, signal by layer) */}
                {(() => { const tw = Math.max(0.2, dr.min_trace_mm || 0.2); return vis.ratsnest && traces.filter((t) => (t.layer === 'top' ? vis.top : vis.bottom)).map((t) => {
                  const active = !focusRef || t.a === focusRef || t.b === focusRef;
                  const col = netColor(t);
                  const base = t.kind === 'power' ? '#7a241f' : t.kind === 'ground' ? '#1b4a59' : (t.layer === 'top' ? '#8a4e1d' : '#1e4f86');
                  const w = active && focusRef ? tw + 0.3 : tw;
                  const mid = t.pts[2] || t.pts[0];
                  return (
                    <g key={t.key} opacity={active ? 1 : 0.1}>
                      <path d={t.d} fill="none" stroke={base} strokeWidth={w + 0.14} strokeLinejoin="round" strokeLinecap="round" />
                      <path d={t.d} fill="none" stroke={col} strokeWidth={w * 0.55} strokeLinejoin="round" strokeLinecap="round" opacity={0.92} />
                      {vis.vias && t.via?.map((vp, k) => (<g key={k}><circle cx={vp.x} cy={vp.y} r={0.6} fill="url(#pad)" /><circle cx={vp.x} cy={vp.y} r={0.22} fill="#15100c" /></g>))}
                      {(vis.labels || (focusRef && active)) && t.net && (
                        <text x={mid.x} y={mid.y - 0.6} fontSize={1.2} fill={col} textAnchor="middle" fontFamily={FONT_MONO} fontWeight={600} style={{ pointerEvents: 'none' }}>{t.net}</text>
                      )}
                    </g>
                  );
                }); })()}

                {/* hand-drawn traces (manual routing) */}
                {userTraces.map((t) => {
                  const d = t.pts.map((p, i) => `${i ? 'L' : 'M'} ${p.x} ${p.y}`).join(' ');
                  const col = t.layer === 'top' ? TOP_CU : BOT_CU;
                  const base = t.layer === 'top' ? '#8a4e1d' : '#1e4f86';
                  return (
                    <g key={t.id}>
                      <path d={d} fill="none" stroke={base} strokeWidth={t.width + 0.14} strokeLinejoin="round" strokeLinecap="round" />
                      <path d={d} fill="none" stroke={col} strokeWidth={t.width * 0.6} strokeLinejoin="round" strokeLinecap="round" opacity={0.95} />
                    </g>
                  );
                })}

                {/* in-progress route + rubber-band to the cursor */}
                {routing && routing.length > 0 && (() => {
                  const pts = cursorMM ? [...routing, cursorMM] : routing;
                  const d = pts.map((p, i) => `${i ? 'L' : 'M'} ${p.x} ${p.y}`).join(' ');
                  return (
                    <g style={{ pointerEvents: 'none' }}>
                      <path d={d} fill="none" stroke={routeLayer === 'top' ? TOP_CU : BOT_CU} strokeWidth={routeWidth * 0.7} strokeDasharray="0.8 0.6" opacity={0.9} />
                      {routing.map((p, i) => <circle key={i} cx={p.x} cy={p.y} r={0.45} fill={c.cyan} />)}
                    </g>
                  );
                })()}

                {/* footprints */}
                {(() => { const connectedRefs = new Set(focusNets.flatMap((t) => [t.a, t.b])); return placed.map((p) => {
                  const o = pos[p.ref]; if (!o) return null;
                  const isFocus = focusRef === p.ref;
                  const isConn = !isFocus && connectedRefs.has(p.ref);
                  const isSel = isFocus;
                  const bs = BODY_STYLE(p.cat);
                  const bodyFill = bs.metal ? 'url(#metal)' : bs.fill;
                  const bodyStroke = isFocus ? c.cyan : isConn ? c.green : 'rgba(0,0,0,0.5)';
                  const bodyW = isFocus ? 0.5 : isConn ? 0.35 : 0.12;
                  const rg = rotMap[p.ref] || 0;
                  return (
                    <g key={p.ref} transform={`translate(${o.x} ${o.y})${rg ? ` rotate(${rg})` : ''}`} style={{ cursor: tool === 'route' ? 'crosshair' : 'move' }}
                      onMouseEnter={() => setHover(p.ref)} onMouseLeave={() => setHover((h) => (h === p.ref ? null : h))}
                      onMouseDown={(e) => startDrag(e, p.ref)} onClick={(e) => { if (tool === 'route') return; e.stopPropagation(); setSel(p.ref); }}>
                      {/* courtyard */}
                      {vis.courtyard && <rect x={-p.fp.bw / 2 - 0.6} y={-p.fp.bh / 2 - 0.6} width={p.fp.bw + 1.2} height={p.fp.bh + 1.2} fill="none" stroke={COURTYARD} strokeWidth={0.12} strokeDasharray="0.6,0.4" />}
                      {/* silkscreen footprint outline */}
                      {vis.silk && p.fp.shape !== 'circle' && <rect x={-p.fp.bw / 2 - 0.35} y={-p.fp.bh / 2 - 0.35} width={p.fp.bw + 0.7} height={p.fp.bh + 0.7} rx={0.3} fill="none" stroke={pal.silk} strokeWidth={0.14} opacity={0.7} />}
                      {/* pads: ENIG gold with solder-mask relief + finish gradient */}
                      {vis.pads && p.fp.pads.map((pd, k) => (
                        <g key={k}>
                          <rect x={pd.x - pd.w / 2 - 0.12} y={pd.y - pd.h / 2 - 0.12} width={pd.w + 0.24} height={pd.h + 0.24} rx={Math.min(pd.w, pd.h) * 0.3} fill={pal.edge} opacity={0.6} />
                          <rect x={pd.x - pd.w / 2} y={pd.y - pd.h / 2} width={pd.w} height={pd.h} rx={Math.min(pd.w, pd.h) * 0.25} fill="url(#pad)" stroke="rgba(0,0,0,0.25)" strokeWidth={0.05} />
                        </g>
                      ))}
                      {/* realistic component body (metal / white module / black IC) */}
                      {p.fp.shape === 'circle'
                        ? <circle cx={0} cy={0} r={p.fp.bw / 2} fill={bodyFill} stroke={bodyStroke} strokeWidth={bodyW} filter={isSel ? 'url(#psel)' : undefined} />
                        : <rect x={-p.fp.bw / 2} y={-p.fp.bh / 2} width={p.fp.bw} height={p.fp.bh} rx={0.3} fill={bodyFill} stroke={bodyStroke} strokeWidth={bodyW} filter={isSel ? 'url(#psel)' : undefined} />}
                      {/* category-specific detailing (antenna / can / socket / mouth) */}
                      <FpDetail cat={p.cat} fp={p.fp} silkOn={vis.silk} />
                      {/* pin-1 marker (white dot for dark ICs) */}
                      {(p.fp.shape === 'qfp' || p.fp.shape === 'module') && <circle cx={-p.fp.bw / 2 + 0.7} cy={-p.fp.bh / 2 + 0.7} r={0.32} fill={bs.metal || bs.fill[1] === 'f' ? '#444' : 'rgba(255,255,255,0.85)'} />}
                      {/* ref designator on silkscreen */}
                      {vis.silk && (
                        <g transform={flip ? 'scale(-1 1)' : undefined}>
                          <text x={0} y={p.fp.bh / 2 + 1.8} fontSize={1.5} fill={pal.silk} textAnchor="middle" fontFamily={FONT_MONO} fontWeight={700}>{p.ref}</text>
                        </g>
                      )}
                      {/* per-pin header net labels (silkscreen, vertical — like the reference) */}
                      {vis.silk && headerNets[p.ref] && p.fp.pads.map((pd, k) => {
                        const lbl = headerNets[p.ref][k];
                        if (!lbl) return null;
                        return (
                          <text key={`hn${k}`} transform={`translate(${pd.x.toFixed(2)} ${(-p.fp.bh / 2 - 0.45).toFixed(2)}) rotate(-90)`}
                            fontSize={1.0} fill={pal.silk} textAnchor="start" fontFamily={FONT_MONO} fontWeight={600} style={{ pointerEvents: 'none' }}>{lbl}</text>
                        );
                      })}
                    </g>
                  );
                }); })()}

                {/* DRC violation markers */}
                {showDrc && drc.map((v, i) => (
                  <g key={`drc${i}`} style={{ pointerEvents: 'none' }}>
                    <circle cx={v.x} cy={v.y} r={1.8} fill="none" stroke={c.red} strokeWidth={0.3} strokeDasharray="0.6 0.4" />
                    <circle cx={v.x} cy={v.y} r={0.4} fill={c.red} />
                  </g>
                ))}
              </g>
              )}

              {mode === '3d' && (() => {
                const cx = W / 2, cy = H / 2, k = PXMM * zoom;
                const cosR = Math.cos(rot), sinR = Math.sin(rot);
                const th = board.thickness_mm || 1.6;
                const P = (x: number, y: number, z = 0) => {
                  const dx = x - cx, dy = y - cy;
                  const rx = dx * cosR - dy * sinR, ry = dx * sinR + dy * cosR;
                  return { x: (rx - ry) * COS30 * k + pan.x, y: ((rx + ry) * SIN30 - z) * k + pan.y };
                };
                const depth = (x: number, y: number) => { const dx = x - cx, dy = y - cy; return (dx * cosR - dy * sinR) + (dx * sinR + dy * cosR); };
                const poly = (ps: { x: number; y: number }[]) => ps.map((p) => `${p.x.toFixed(1)},${p.y.toFixed(1)}`).join(' ');
                const avgY = (ps: { x: number; y: number }[]) => ps.reduce((s, p) => s + p.y, 0) / ps.length;
                const box = (x0: number, y0: number, x1: number, y1: number, zLo: number, zHi: number, topCol: string, key: string, selOutline = false, lit = true) => {
                  const b00 = P(x0, y0, zLo), b10 = P(x1, y0, zLo), b11 = P(x1, y1, zLo), b01 = P(x0, y1, zLo);
                  const t00 = P(x0, y0, zHi), t10 = P(x1, y0, zHi), t11 = P(x1, y1, zHi), t01 = P(x0, y1, zHi);
                  const faces = [
                    { p: [b00, b10, t10, t00], c: shade(topCol, 0.5) },
                    { p: [b10, b11, t11, t10], c: shade(topCol, 0.78) },
                    { p: [b11, b01, t01, t11], c: shade(topCol, 0.62) },
                    { p: [b01, b00, t00, t01], c: shade(topCol, 0.46) },
                  ].sort((a, b) => avgY(a.p) - avgY(b.p));
                  const top = [t00, t10, t11, t01];
                  return (
                    <g key={key}>
                      {faces.map((f, i) => <polygon key={i} points={poly(f.p)} fill={f.c} stroke="rgba(0,0,0,0.32)" strokeWidth={0.4} />)}
                      <polygon points={poly(top)} fill={topCol} stroke={selOutline ? c.cyan : 'rgba(0,0,0,0.32)'} strokeWidth={selOutline ? 1.5 : 0.4} />
                      {lit && <polygon points={poly(top)} fill="url(#lit)" />}
                    </g>
                  );
                };
                const ordered = [...placed].filter((p) => pos[p.ref]).sort((a, b) =>
                  depth(pos[a.ref].x, pos[a.ref].y) - depth(pos[b.ref].x, pos[b.ref].y));
                const rectPts = (x0: number, y0: number, x1: number, y1: number, z = 0) =>
                  [P(x0, y0, z), P(x1, y0, z), P(x1, y1, z), P(x0, y1, z)];

                // FR4 substrate with exposed copper layer edges + glossy mask top
                const fr4 = '#b99a66';
                const c000 = P(0, 0, 0), c100 = P(W, 0, 0), c110 = P(W, H, 0), c010 = P(0, H, 0);
                const c001 = P(0, 0, -th), c101 = P(W, 0, -th), c111 = P(W, H, -th), c011 = P(0, H, -th);
                const sides = [
                  { p: [c000, c100, c101, c001], c: shade(fr4, 0.6) },
                  { p: [c100, c110, c111, c101], c: shade(fr4, 0.86) },
                  { p: [c110, c010, c011, c111], c: shade(fr4, 0.72) },
                  { p: [c010, c000, c001, c011], c: shade(fr4, 0.52) },
                ].sort((a, b) => avgY(a.p) - avgY(b.p));
                const layerLines = (a: any, b: any, aB: any, bB: any, key: string) =>
                  Array.from({ length: layers }, (_, i) => {
                    const f = (i + 1) / (layers + 1);
                    return <line key={`${key}${i}`} x1={a.x + (aB.x - a.x) * f} y1={a.y + (aB.y - a.y) * f} x2={b.x + (bB.x - b.x) * f} y2={b.y + (bB.y - b.y) * f} stroke="rgba(196,120,42,0.55)" strokeWidth={0.4} />;
                  });

                return (
                  <g>
                    {/* board: FR4 sides + copper layer edges + glossy mask top */}
                    {sides.map((f, i) => <polygon key={`bs${i}`} points={poly(f.p)} fill={f.c} stroke="rgba(0,0,0,0.32)" strokeWidth={0.4} />)}
                    {layerLines(c100, c110, c101, c111, 'lx')}
                    {layerLines(c110, c010, c111, c011, 'ly')}
                    <polygon points={poly([c000, c100, c110, c010])} fill="url(#board3d)" stroke="rgba(0,0,0,0.4)" strokeWidth={0.5} />
                    {vis.pour && pcb.ground_pour && <polygon points={poly([c000, c100, c110, c010])} fill="url(#pour)" opacity={0.5} />}
                    <polygon points={poly([c000, c100, c110, c010])} fill="url(#lit)" style={{ pointerEvents: 'none' }} />

                    {/* silkscreen outlines on the board top */}
                    {vis.silk && placed.map((p) => { const o = pos[p.ref]; if (!o || p.fp.shape === 'circle') return null;
                      return <polygon key={`sk${p.ref}`} points={poly(rectPts(o.x - p.fp.bw / 2 - 0.35, o.y - p.fp.bh / 2 - 0.35, o.x + p.fp.bw / 2 + 0.35, o.y + p.fp.bh / 2 + 0.35))} fill="none" stroke="rgba(236,239,245,0.42)" strokeWidth={0.4} />;
                    })}

                    {/* top-layer traces (net-coloured tinned copper) */}
                    {vis.ratsnest && vis.top && traces.filter((t) => t.layer === 'top').map((t) => {
                      const pts = poly(t.pts.map((p) => P(p.x, p.y, 0)));
                      const active = !focusRef || t.a === focusRef || t.b === focusRef;
                      const base = t.kind === 'power' ? '#7a241f' : '#8a4e1d';
                      return <g key={t.key} opacity={active ? 1 : 0.12}>
                        <polyline points={pts} fill="none" stroke={base} strokeWidth={1.6} strokeLinejoin="round" strokeLinecap="round" />
                        <polyline points={pts} fill="none" stroke={netColor(t)} strokeWidth={0.85} strokeLinejoin="round" strokeLinecap="round" opacity={0.9} />
                      </g>;
                    })}

                    {/* ENIG gold pads */}
                    {vis.pads && placed.map((p) => { const o = pos[p.ref]; if (!o) return null; return (
                      <g key={`pad${p.ref}`}>{p.fp.pads.map((pd, i) => (
                        <polygon key={i} points={poly(rectPts(o.x + pd.x - pd.w / 2, o.y + pd.y - pd.h / 2, o.x + pd.x + pd.w / 2, o.y + pd.y + pd.h / 2))} fill="url(#pad)" stroke="rgba(70,44,0,0.45)" strokeWidth={0.2} />
                      ))}</g>
                    ); })}

                    {/* mounting holes: gold annular ring + drill */}
                    {[[4, 4], [W - 4, 4], [4, H - 4], [W - 4, H - 4]].map(([mx, my], i) => { const cp = P(mx, my, 0); return (
                      <g key={`h${i}`}><circle cx={cp.x} cy={cp.y} r={1.7 * k} fill="url(#pad)" /><circle cx={cp.x} cy={cp.y} r={1.0 * k} fill="#15100c" /></g>
                    ); })}

                    {/* soft contact shadows under components */}
                    {ordered.map((p) => { const o = pos[p.ref]; const q = rectPts(o.x - p.fp.bw / 2, o.y - p.fp.bh / 2, o.x + p.fp.bw / 2, o.y + p.fp.bh / 2).map((pt) => ({ x: pt.x + 3.5, y: pt.y + 4.5 }));
                      return <polygon key={`sh${p.ref}`} points={poly(q)} fill="rgba(0,0,0,0.32)" filter="url(#sh)" />;
                    })}

                    {/* components (painter-sorted, lit) */}
                    {ordered.map((p) => {
                      const o = pos[p.ref]; const hz = compH(p.cat);
                      const node = box(o.x - p.fp.bw / 2, o.y - p.fp.bh / 2, o.x + p.fp.bw / 2, o.y + p.fp.bh / 2, 0, hz, bodyCol(p.cat), `c3_${p.ref}`, sel === p.ref);
                      const lp = P(o.x, o.y, hz + 0.6);
                      const showPin1 = p.fp.shape === 'qfp' || p.fp.shape === 'module';
                      const p1 = showPin1 ? P(o.x - p.fp.bw / 2 + 0.9, o.y - p.fp.bh / 2 + 0.9, hz) : null;
                      return (
                        <g key={`g3_${p.ref}`} style={{ cursor: 'pointer' }} onMouseDown={(e) => startDrag(e, p.ref)} onClick={(e) => { e.stopPropagation(); setSel(p.ref); }}>
                          {node}
                          {p1 && <circle cx={p1.x} cy={p1.y} r={0.5 * k} fill="rgba(255,255,255,0.6)" />}
                          {vis.silk && <text x={lp.x} y={lp.y} fontSize={9} fill={SILK} textAnchor="middle" fontFamily={FONT_MONO} fontWeight={700} style={{ pointerEvents: 'none' }}>{p.ref}</text>}
                        </g>
                      );
                    })}
                  </g>
                );
              })()}

              {/* board title (screen-space, bottom) */}
            </svg>
            <div style={{ position: 'absolute', bottom: 8, left: 12, display: 'flex', alignItems: 'center', gap: 10, fontFamily: FONT_MONO, fontSize: 10, color: c.textDim }}>
              <span style={{ color: c.cyan, fontWeight: 600 }}>CIRCUIT-AI</span>
              <span>·</span>
              <span>{layers}L</span>
              <span>·</span>
              <span>{W}×{H}mm</span>
              {mode === '3d' && <span style={{ color: c.purple }}>· 3D</span>}
              {tool === 'route' && <span style={{ color: c.orange }}>· ROUTE {routeLayer.toUpperCase()}</span>}
              {tool === 'select' && <span>· SELECT</span>}
              {pcb.ground_pour && <span>· GND pour</span>}
              {pcb.via_stitching && <span>· via-stitch</span>}
              {cursorMM && mode === '2d' && <span style={{ color: c.textDim, fontFamily: FONT_MONO }}>({cursorMM.x.toFixed(1)}, {cursorMM.y.toFixed(1)})mm</span>}
            </div>

            {/* focused part info + its connections (hover or select) */}
            {focusRef && (() => { const fp = placed.find((p) => p.ref === focusRef); if (!fp) return null;
              const nets = Array.from(new Set(focusNets.map((t) => t.net)));
              const chipCol = (net: string) => { const t = focusNets.find((x) => x.net === net); return t ? netColor(t) : c.textMuted; };
              return (
                <div style={{ position: 'absolute', bottom: 12, right: 12, background: 'rgba(6,8,13,0.93)', border: `1px solid ${c.border}`, borderRadius: 10, padding: '10px 14px', backdropFilter: 'blur(10px)', minWidth: 200, maxWidth: 270 }}>
                  <div style={{ fontSize: 11.5, fontWeight: 700, color: c.cyan, marginBottom: 4 }}>{fp.ref} · {fp.comp.part_number}</div>
                  <div style={{ fontSize: 10, color: c.textMuted }}>{fp.cat} · {fp.fp.pads.length} pads · {fp.fp.bw}×{fp.fp.bh} mm</div>
                  <div style={{ marginTop: 8, fontSize: 9.5, fontWeight: 700, textTransform: 'uppercase', letterSpacing: 0.5, color: c.textDim }}>Connections ({focusNets.length})</div>
                  <div style={{ display: 'flex', flexWrap: 'wrap', gap: 4, marginTop: 5 }}>
                    {nets.length === 0 ? <span style={{ fontSize: 10, color: c.textDim }}>none</span> : nets.slice(0, 12).map((n) => (
                      <span key={n} style={{ fontSize: 9.5, fontFamily: FONT_MONO, color: chipCol(n), background: `${chipCol(n)}1e`, border: `1px solid ${chipCol(n)}55`, borderRadius: 4, padding: '1px 6px' }}>{n}</span>
                    ))}
                  </div>
                  <div style={{ marginTop: 8, fontSize: 9, color: c.textDim, borderTop: `1px solid ${c.border}`, paddingTop: 5 }}>Hover to trace wires · drag to move · Del removes</div>
                </div>
              );
            })()}

            {/* beginner-friendly net legend */}
            <div style={{ position: 'absolute', top: 8, right: 12, background: 'rgba(6,8,13,0.88)', border: `1px solid ${c.border}`, borderRadius: 8, padding: '8px 10px', backdropFilter: 'blur(8px)' }}>
              <div style={{ fontSize: 9, fontWeight: 700, textTransform: 'uppercase', letterSpacing: 0.5, color: c.textDim, marginBottom: 5 }}>Net Legend</div>
              {[['VCC power', '#e0524d'], ['GND ground', '#37a8c4'], ['Top signal', TOP_CU], ['Bottom signal', BOT_CU]].map(([label, col]) => (
                <div key={label} style={{ display: 'flex', alignItems: 'center', gap: 6, fontSize: 10, color: c.text2, marginBottom: 2 }}>
                  <span style={{ width: 14, height: 3, borderRadius: 2, background: col as string }} />{label}
                </div>
              ))}
              <div style={{ fontSize: 8.5, color: c.textDim, marginTop: 4, maxWidth: 130, lineHeight: 1.4 }}>Hover a part to highlight its wires</div>
            </div>

            {/* layer toggles (Altium-style bottom tabs) */}
            <div style={{ position: 'absolute', top: 8, left: 12, display: 'flex', flexWrap: 'wrap', gap: 4, maxWidth: 'calc(100% - 24px)' }}>
              {TOGGLES.map(([k, label, col]) => (
                <button key={k} onClick={() => setVis((v) => ({ ...v, [k]: !v[k] }))}
                  style={{ display: 'flex', alignItems: 'center', gap: 5, padding: '3px 8px', borderRadius: 5, fontSize: 10, cursor: 'pointer', fontFamily: FONT_MONO,
                    background: vis[k] ? 'rgba(13,18,32,0.85)' : 'rgba(13,18,32,0.4)', border: `1px solid ${vis[k] ? c.border2 : c.border}`, color: vis[k] ? c.text2 : c.textDim }}>
                  <span style={{ width: 9, height: 9, borderRadius: 2, background: col, opacity: vis[k] ? 1 : 0.3 }} />{label}
                </button>
              ))}
            </div>
          </div>

          {/* right rail */}
          <div style={{ width: 230, flexShrink: 0, borderLeft: `1px solid ${c.border}`, background: c.bg2, overflow: 'auto', padding: 14 }}>
            <div style={{ fontSize: 10.5, fontWeight: 700, textTransform: 'uppercase', letterSpacing: 0.6, color: c.textDim, marginBottom: 8 }}>Layer Stackup</div>
            <div style={{ display: 'flex', flexDirection: 'column', gap: 3, marginBottom: 18 }}>
              {stack.map((l: any, i: number) => (
                <div key={i} style={{ display: 'flex', alignItems: 'center', gap: 8, padding: '6px 8px', background: c.card, borderRadius: 6, border: `1px solid ${c.border}` }}>
                  <div style={{ width: 10, height: 10, borderRadius: 2, background: LAYER_COLOR[l.type] || c.textMuted, flexShrink: 0 }} />
                  <span style={{ fontFamily: FONT_MONO, fontSize: 11, color: c.text, fontWeight: 600 }}>{l.name}</span>
                  <span style={{ marginLeft: 'auto', fontSize: 10, color: c.textMuted, textTransform: 'capitalize' }}>{l.type}</span>
                </div>
              ))}
            </div>

            <div style={{ fontSize: 10.5, fontWeight: 700, textTransform: 'uppercase', letterSpacing: 0.6, color: c.textDim, marginBottom: 8 }}>Board Specs</div>
            <div style={{ border: `1px solid ${c.border}`, borderRadius: 8, overflow: 'hidden', marginBottom: 18 }}>
              {specs.map(([k, v], i) => (
                <div key={k} style={{ display: 'flex', fontSize: 11.5, background: i % 2 ? c.card : 'transparent' }}>
                  <div style={{ flex: 1, padding: '7px 10px', color: c.textMuted }}>{k}</div>
                  <div style={{ padding: '7px 10px', color: c.text, fontFamily: FONT_MONO, fontWeight: 600, textTransform: 'capitalize' }}>{v}</div>
                </div>
              ))}
            </div>

            <div style={{ fontSize: 10.5, fontWeight: 700, textTransform: 'uppercase', letterSpacing: 0.6, color: c.textDim, marginBottom: 8 }}>Design Rules</div>
            <div style={{ border: `1px solid ${c.border}`, borderRadius: 8, overflow: 'hidden' }}>
              {rules.map(([k, v], i) => (
                <div key={k} style={{ display: 'flex', fontSize: 11.5, background: i % 2 ? c.card : 'transparent' }}>
                  <div style={{ flex: 1, padding: '7px 10px', color: c.textMuted }}>{k}</div>
                  <div style={{ padding: '7px 10px', color: c.text, fontFamily: FONT_MONO, fontWeight: 600 }}>{v}</div>
                </div>
              ))}
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
