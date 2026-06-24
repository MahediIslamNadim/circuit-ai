// Circuit AI — Pure SVG symbol library for the schematic editor.
// Deterministic, stateless. Consumed by SchematicEditor.tsx through the frozen
// contract in CLAUDE.md. Colors/fonts only from theme; category color from design.

import React from 'react';
import type { ReactNode } from 'react';
import { c, FONT_SANS, FONT_MONO } from '../../theme';
import { getCatColor } from '../../pages/design';

export type PinSide = 'L' | 'R' | 'T' | 'B';

export interface SymbolPin {
  key: string;        // unique within the symbol (use the pin label)
  name: string;       // displayed pin label, e.g. "PA5", "VDD", "SCK", "GND"
  side: PinSide;      // which edge of the body the pin exits
  x: number;          // pin ENDPOINT, in symbol-local coords (body top-left = 0,0)
  y: number;          // wires attach here
  power?: boolean;    // true for VCC/VDD/VIN power pins
  ground?: boolean;   // true for GND/VSS pins
}

export interface SymbolDef {
  w: number;          // body width  (px, symbol-local)
  h: number;          // body height (px, symbol-local)
  pins: SymbolPin[];
  body: ReactNode;    // SVG body drawn in symbol-local coords (NO outer transform)
}

export interface BuildSymbolInput {
  ref: string;
  partNumber: string;
  category: string;
  value?: string;
  pinNames: string[];
  selected?: boolean;
  hovered?: boolean;
}

// ─────────────────────────────────────────────────────────────────────────────
// Constants
// ─────────────────────────────────────────────────────────────────────────────

const STUB = 12;            // pin stub length outside the body
const PITCH = 16;           // pin-to-pin spacing
const DOT_R = 1.5;          // pin connection dot radius
const POWER_COLOR = c.red;  // power flag color
const GND_COLOR = c.blue;   // ground symbol color (muted blue/gray)

// Category sets
const PASSIVE_2PIN = new Set([
  'resistor', 'capacitor', 'crystal', 'led', 'diode', 'mosfet', 'buzzer',
]);

// ─────────────────────────────────────────────────────────────────────────────
// Helpers
// ─────────────────────────────────────────────────────────────────────────────

function strokeWidth(selected?: boolean, hovered?: boolean): number {
  if (selected) return 2.5;
  if (hovered) return 1.8;
  return 1.2;
}

function bodyFilter(selected?: boolean, hovered?: boolean): string | undefined {
  if (selected) return 'url(#glow)';
  if (hovered) return 'url(#glow-sm)';
  return undefined;
}

// Truncate a long pin label for in-body display, keeping the readable head.
// e.g. "PA5 (SPI1_SCK)" -> "PA5".  `name` (full) is kept for net matching.
function shortLabel(label: string): string {
  const head = label.split(/[\s(]/)[0].trim();
  return head || label;
}

function isGroundLabel(label: string): boolean {
  return /\b(GND|VSS|AGND|DGND)\b/i.test(label) || /^GND/i.test(label) || /^VSS/i.test(label);
}

function isPowerLabel(label: string): boolean {
  return /\b(VCC|VDD|VIN|VBAT|3V3|5V|3\.3V|VBUS|VREF|AVDD)\b/i.test(label) ||
    /^(VCC|VDD|VIN|VBAT|VBUS)/i.test(label);
}

type PinClass = 'power' | 'ground' | 'signal';
function classifyPin(label: string): PinClass {
  if (isGroundLabel(label)) return 'ground';
  if (isPowerLabel(label)) return 'power';
  return 'signal';
}

// ─────────────────────────────────────────────────────────────────────────────
// Pin rendering primitives (in symbol-local coordinates)
// ─────────────────────────────────────────────────────────────────────────────

function pinStub(pin: SymbolPin, bodyX: number, bodyY: number, color: string): ReactNode {
  // bodyX/bodyY is the point on the body edge; pin.x/pin.y is the outer tip.
  return (
    <g key={`stub-${pin.key}`}>
      <line
        x1={bodyX} y1={bodyY} x2={pin.x} y2={pin.y}
        stroke={color} strokeWidth={1.2} strokeLinecap="round"
      />
      <circle cx={pin.x} cy={pin.y} r={DOT_R} fill={color} />
    </g>
  );
}

function pinLabel(pin: SymbolPin, lx: number, ly: number, anchor: 'start' | 'end' | 'middle'): ReactNode {
  return (
    <text
      key={`lbl-${pin.key}`}
      x={lx} y={ly}
      fontSize={7.5}
      fontFamily={FONT_MONO}
      fill={c.textMuted}
      textAnchor={anchor}
      dominantBaseline="middle"
    >
      {shortLabel(pin.name)}
    </text>
  );
}

function refText(ref: string, w: number, color: string): ReactNode {
  return (
    <text
      x={w / 2} y={-6}
      fontSize={11} fontFamily={FONT_SANS} fontWeight={700}
      fill={color} textAnchor="middle" dominantBaseline="auto"
    >
      {ref}
    </text>
  );
}

function valueText(value: string, w: number, h: number): ReactNode {
  return (
    <text
      x={w / 2} y={h + 10}
      fontSize={8} fontFamily={FONT_MONO}
      fill={c.text2} textAnchor="middle" dominantBaseline="auto"
    >
      {value}
    </text>
  );
}

// ─────────────────────────────────────────────────────────────────────────────
// Multi-pin IC box
// ─────────────────────────────────────────────────────────────────────────────

function buildIcBox(input: BuildSymbolInput): SymbolDef {
  const { ref, category, value, pinNames, selected, hovered } = input;
  const color = getCatColor(category);
  const sw = strokeWidth(selected, hovered);
  const filter = bodyFilter(selected, hovered);

  // Classify pins.
  const powers: string[] = [];
  const grounds: string[] = [];
  const signals: string[] = [];
  for (const label of pinNames) {
    const klass = classifyPin(label);
    if (klass === 'power') powers.push(label);
    else if (klass === 'ground') grounds.push(label);
    else signals.push(label);
  }

  // Empty part → generic 1-stub-per-side box.
  if (pinNames.length === 0) {
    return genericBox(input, color, sw, filter);
  }

  // Split signals between left and right (first half left, second half right).
  const leftCount = Math.ceil(signals.length / 2);
  const leftSignals = signals.slice(0, leftCount);
  const rightSignals = signals.slice(leftCount);

  // Size the body.
  const maxSide = Math.max(leftSignals.length, rightSignals.length, 1);
  const topBottom = Math.max(powers.length, grounds.length, 0);
  // Width: room for top/bottom pins + label legibility.
  const widthForTB = (topBottom + 1) * PITCH + 24;
  const w = Math.max(70, widthForTB);
  // Height: room for left/right signal pins.
  const h = Math.max(60, maxSide * PITCH + 18);

  const pins: SymbolPin[] = [];

  // Left / right signal pins.
  const placeVertical = (labels: string[], side: 'L' | 'R') => {
    const n = labels.length;
    if (n === 0) return;
    const span = (n - 1) * PITCH;
    const startY = (h - span) / 2;
    labels.forEach((label, i) => {
      const y = startY + i * PITCH;
      pins.push({
        key: label, name: label, side,
        x: side === 'L' ? -STUB : w + STUB,
        y,
      });
    });
  };
  placeVertical(leftSignals, 'L');
  placeVertical(rightSignals, 'R');

  // Power pins on top.
  const placeHorizontal = (labels: string[], side: 'T' | 'B', klass: PinClass) => {
    const n = labels.length;
    if (n === 0) return;
    const span = (n - 1) * PITCH;
    const startX = (w - span) / 2;
    labels.forEach((label, i) => {
      const x = startX + i * PITCH;
      pins.push({
        key: label, name: label, side,
        x,
        y: side === 'T' ? -STUB : h + STUB,
        power: klass === 'power' || undefined,
        ground: klass === 'ground' || undefined,
      });
    });
  };
  placeHorizontal(powers, 'T', 'power');
  placeHorizontal(grounds, 'B', 'ground');

  // Build SVG.
  const stubs: ReactNode[] = [];
  const labels: ReactNode[] = [];
  for (const pin of pins) {
    if (pin.side === 'L') {
      stubs.push(pinStub(pin, 0, pin.y, color));
      labels.push(pinLabel(pin, 4, pin.y, 'start'));
    } else if (pin.side === 'R') {
      stubs.push(pinStub(pin, w, pin.y, color));
      labels.push(pinLabel(pin, w - 4, pin.y, 'end'));
    } else if (pin.side === 'T') {
      stubs.push(pinStub(pin, pin.x, 0, color));
      labels.push(
        <text key={`lbl-${pin.key}`} x={pin.x} y={10} fontSize={7.5}
          fontFamily={FONT_MONO} fill={c.textMuted} textAnchor="middle"
          dominantBaseline="middle">{shortLabel(pin.name)}</text>,
      );
    } else {
      stubs.push(pinStub(pin, pin.x, h, color));
      labels.push(
        <text key={`lbl-${pin.key}`} x={pin.x} y={h - 8} fontSize={7.5}
          fontFamily={FONT_MONO} fill={c.textMuted} textAnchor="middle"
          dominantBaseline="middle">{shortLabel(pin.name)}</text>,
      );
    }
  }

  // Connectors get a header-style pin column on the right.
  if (category === 'connector') {
    return buildConnector(input, color, sw, filter);
  }

  const body: ReactNode = (
    <g>
      <rect x={0} y={0} width={w} height={h} rx={3}
        fill={c.bg2} stroke={color} strokeWidth={sw} filter={filter} />
      {stubs}
      {labels}
      {refText(ref, w, color)}
      {value ? valueText(value, w, h) : null}
    </g>
  );

  return { w, h, pins, body };
}

function genericBox(
  input: BuildSymbolInput, color: string, sw: number, filter: string | undefined,
): SymbolDef {
  const { ref, value } = input;
  const w = 70, h = 60;
  const pins: SymbolPin[] = [
    { key: 'L1', name: '1', side: 'L', x: -STUB, y: h / 2 },
    { key: 'R1', name: '2', side: 'R', x: w + STUB, y: h / 2 },
    { key: 'T1', name: '3', side: 'T', x: w / 2, y: -STUB },
    { key: 'B1', name: '4', side: 'B', x: w / 2, y: h + STUB },
  ];
  const body: ReactNode = (
    <g>
      <rect x={0} y={0} width={w} height={h} rx={3}
        fill={c.bg2} stroke={color} strokeWidth={sw} filter={filter} />
      {pinStub(pins[0], 0, h / 2, color)}
      {pinStub(pins[1], w, h / 2, color)}
      {pinStub(pins[2], w / 2, 0, color)}
      {pinStub(pins[3], w / 2, h, color)}
      {refText(ref, w, color)}
      {value ? valueText(value, w, h) : null}
    </g>
  );
  return { w, h, pins, body };
}

function buildConnector(
  input: BuildSymbolInput, color: string, sw: number, filter: string | undefined,
): SymbolDef {
  const { ref, value, pinNames } = input;
  const labels = pinNames.length > 0 ? pinNames : ['1', '2'];
  const n = labels.length;
  const w = 56;
  const h = Math.max(60, n * PITCH + 14);
  const startY = (h - (n - 1) * PITCH) / 2;

  const pins: SymbolPin[] = [];
  const squares: ReactNode[] = [];
  const txt: ReactNode[] = [];

  labels.forEach((label, i) => {
    const y = startY + i * PITCH;
    pins.push({ key: label, name: label, side: 'R', x: w + STUB, y });
    // pin square on the right edge
    squares.push(
      <rect key={`sq-${label}`} x={w - 9} y={y - 4} width={7} height={7}
        fill={c.bg3} stroke={color} strokeWidth={1} />,
    );
    squares.push(pinStub({ key: label, name: label, side: 'R', x: w + STUB, y }, w, y, color));
    txt.push(
      <text key={`pn-${label}`} x={w - 14} y={y} fontSize={7.5}
        fontFamily={FONT_MONO} fill={c.textMuted} textAnchor="end"
        dominantBaseline="middle">{shortLabel(label)}</text>,
    );
  });

  const body: ReactNode = (
    <g>
      <rect x={0} y={0} width={w} height={h} rx={2}
        fill={c.bg2} stroke={color} strokeWidth={sw} filter={filter} />
      {squares}
      {txt}
      {refText(ref, w, color)}
      {value ? valueText(value, w, h) : null}
    </g>
  );
  return { w, h, pins, body };
}

// ─────────────────────────────────────────────────────────────────────────────
// 2-pin passives / discretes
// ─────────────────────────────────────────────────────────────────────────────

function passiveLabels(pinNames: string[], def: [string, string]): [string, string] {
  const a = pinNames[0] ?? def[0];
  const b = pinNames[1] ?? def[1];
  return [a, b];
}

function buildPassive(input: BuildSymbolInput): SymbolDef {
  const { ref, category, value, partNumber, pinNames, selected, hovered } = input;
  const color = getCatColor(category);
  const sw = strokeWidth(selected, hovered);
  const filter = bodyFilter(selected, hovered);
  const shownValue = value || partNumber;

  // Common horizontal 2-pin layout: body width 36, pins on L/R at vertical center.
  const w = 36;
  const h = 24;
  const cy = h / 2;
  const [la, lb] = passiveLabels(pinNames, ['1', '2']);

  const pinL: SymbolPin = { key: la, name: la, side: 'L', x: -STUB, y: cy };
  const pinR: SymbolPin = { key: lb, name: lb, side: 'R', x: w + STUB, y: cy };
  const pins = [pinL, pinR];

  let glyph: ReactNode;

  switch (category) {
    case 'resistor': {
      // IEC box resistor
      glyph = (
        <rect x={6} y={cy - 6} width={w - 12} height={12} rx={1.5}
          fill={c.bg2} stroke={color} strokeWidth={sw} filter={filter} />
      );
      break;
    }
    case 'capacitor': {
      // two parallel plates
      const px = w / 2;
      glyph = (
        <g filter={filter}>
          <line x1={px - 3} y1={cy - 8} x2={px - 3} y2={cy + 8} stroke={color} strokeWidth={sw} />
          <line x1={px + 3} y1={cy - 8} x2={px + 3} y2={cy + 8} stroke={color} strokeWidth={sw} />
        </g>
      );
      break;
    }
    case 'crystal': {
      // two plates with a rectangle between
      const px = w / 2;
      glyph = (
        <g filter={filter}>
          <line x1={px - 6} y1={cy - 8} x2={px - 6} y2={cy + 8} stroke={color} strokeWidth={sw} />
          <rect x={px - 3} y={cy - 6} width={6} height={12} fill={c.bg2}
            stroke={color} strokeWidth={sw} />
          <line x1={px + 6} y1={cy - 8} x2={px + 6} y2={cy + 8} stroke={color} strokeWidth={sw} />
        </g>
      );
      break;
    }
    case 'diode': {
      // triangle + cathode bar
      const px = w / 2;
      glyph = (
        <g filter={filter}>
          <path d={`M${px - 6},${cy - 7} L${px + 4},${cy} L${px - 6},${cy + 7} Z`}
            fill={c.bg2} stroke={color} strokeWidth={sw} />
          <line x1={px + 4} y1={cy - 7} x2={px + 4} y2={cy + 7} stroke={color} strokeWidth={sw} />
        </g>
      );
      break;
    }
    case 'led': {
      // diode + two emission arrows
      const px = w / 2;
      const ledColor = c.pink;
      glyph = (
        <g filter={filter}>
          <path d={`M${px - 6},${cy - 7} L${px + 4},${cy} L${px - 6},${cy + 7} Z`}
            fill={c.bg2} stroke={ledColor} strokeWidth={sw} />
          <line x1={px + 4} y1={cy - 7} x2={px + 4} y2={cy + 7} stroke={ledColor} strokeWidth={sw} />
          {/* emission arrows */}
          <line x1={px + 2} y1={cy - 9} x2={px + 8} y2={cy - 14} stroke={ledColor} strokeWidth={1} />
          <path d={`M${px + 8},${cy - 14} l-3,0 l1.5,2.6 z`} fill={ledColor} />
          <line x1={px + 6} y1={cy - 8} x2={px + 12} y2={cy - 13} stroke={ledColor} strokeWidth={1} />
          <path d={`M${px + 12},${cy - 13} l-3,0 l1.5,2.6 z`} fill={ledColor} />
        </g>
      );
      break;
    }
    case 'buzzer': {
      // arc / circle symbol
      const px = w / 2;
      glyph = (
        <g filter={filter}>
          <circle cx={px} cy={cy} r={9} fill={c.bg2} stroke={color} strokeWidth={sw} />
          <path d={`M${px - 4},${cy} A4,4 0 0 1 ${px + 4},${cy}`}
            fill="none" stroke={color} strokeWidth={1.2} />
        </g>
      );
      break;
    }
    case 'mosfet': {
      // 3-terminal FET: gate on L, drain top, source bottom. Custom geometry below.
      return buildMosfet(input, color, sw, filter);
    }
    default: {
      glyph = (
        <rect x={6} y={cy - 6} width={w - 12} height={12} rx={1.5}
          fill={c.bg2} stroke={color} strokeWidth={sw} filter={filter} />
      );
    }
  }

  const labelColor = category === 'led' ? c.pink : color;

  const body: ReactNode = (
    <g>
      {/* lead lines from pin tip to glyph edge handled by stubs at body edge */}
      <line x1={0} y1={cy} x2={6} y2={cy} stroke={color} strokeWidth={1.2} />
      <line x1={w - 6} y1={cy} x2={w} y2={cy} stroke={color} strokeWidth={1.2} />
      {glyph}
      {pinStub(pinL, 0, cy, color)}
      {pinStub(pinR, w, cy, color)}
      {refText(ref, w, labelColor)}
      {valueText(shownValue, w, h)}
    </g>
  );

  return { w, h, pins, body };
}

function buildMosfet(
  input: BuildSymbolInput, color: string, sw: number, filter: string | undefined,
): SymbolDef {
  const { ref, value, partNumber, pinNames } = input;
  const shownValue = value || partNumber;
  const w = 44;
  const h = 48;
  // gate on left center, drain top, source bottom.
  const gateY = h / 2;
  const chanX = 24;          // vertical channel x
  const [gL, dL, sL] = [
    pinNames[0] ?? 'G',
    pinNames[1] ?? 'D',
    pinNames[2] ?? 'S',
  ];

  const gate: SymbolPin = { key: gL, name: gL, side: 'L', x: -STUB, y: gateY };
  const drain: SymbolPin = { key: dL, name: dL, side: 'T', x: chanX + 8, y: -STUB };
  const source: SymbolPin = { key: sL, name: sL, side: 'B', x: chanX + 8, y: h + STUB };
  const pins = [gate, drain, source];

  const body: ReactNode = (
    <g>
      {/* gate lead + gate bar */}
      <line x1={0} y1={gateY} x2={chanX - 8} y2={gateY} stroke={color} strokeWidth={1.2} />
      <line x1={chanX - 8} y1={gateY - 9} x2={chanX - 8} y2={gateY + 9}
        stroke={color} strokeWidth={sw} filter={filter} />
      {/* channel bar */}
      <line x1={chanX - 3} y1={gateY - 11} x2={chanX - 3} y2={gateY + 11}
        stroke={color} strokeWidth={sw} />
      {/* drain (top) */}
      <line x1={chanX - 3} y1={gateY - 8} x2={chanX + 8} y2={gateY - 8} stroke={color} strokeWidth={1.2} />
      <line x1={chanX + 8} y1={gateY - 8} x2={chanX + 8} y2={0} stroke={color} strokeWidth={1.2} />
      {/* source (bottom) */}
      <line x1={chanX - 3} y1={gateY + 8} x2={chanX + 8} y2={gateY + 8} stroke={color} strokeWidth={1.2} />
      <line x1={chanX + 8} y1={gateY + 8} x2={chanX + 8} y2={h} stroke={color} strokeWidth={1.2} />
      {pinStub(gate, 0, gateY, color)}
      {pinStub(drain, chanX + 8, 0, color)}
      {pinStub(source, chanX + 8, h, color)}
      {refText(ref, w, color)}
      {valueText(shownValue, w, h)}
    </g>
  );

  return { w, h, pins, body };
}

// ─────────────────────────────────────────────────────────────────────────────
// Public: buildSymbol
// ─────────────────────────────────────────────────────────────────────────────

export function buildSymbol(input: BuildSymbolInput): SymbolDef {
  if (PASSIVE_2PIN.has(input.category)) {
    return buildPassive(input);
  }
  return buildIcBox(input);
}

// ─────────────────────────────────────────────────────────────────────────────
// Public: net symbols (connection point at local (0,0))
// ─────────────────────────────────────────────────────────────────────────────

export function powerFlagSymbol(netName: string): { body: ReactNode; w: number; h: number } {
  // Connection point at (0,0); drawn upward (negative y).
  const stubLen = 12;
  const barTop = -(stubLen + 6);
  const halfBar = 9;
  const w = Math.max(40, netName.length * 5.4 + 8);
  const h = stubLen + 22;

  const body: ReactNode = (
    <g>
      {/* vertical stub up */}
      <line x1={0} y1={0} x2={0} y2={-stubLen} stroke={POWER_COLOR} strokeWidth={1.2} />
      {/* horizontal bar (T) */}
      <line x1={-halfBar} y1={-stubLen} x2={halfBar} y2={-stubLen}
        stroke={POWER_COLOR} strokeWidth={1.4} />
      {/* up arrow tick */}
      <path d={`M0,${barTop} l-3,5 l6,0 z`} fill={POWER_COLOR} />
      {/* connection dot */}
      <circle cx={0} cy={0} r={DOT_R} fill={POWER_COLOR} />
      <text x={0} y={barTop - 4} fontSize={8} fontFamily={FONT_MONO}
        fill={POWER_COLOR} textAnchor="middle" dominantBaseline="auto">
        {netName}
      </text>
    </g>
  );

  return { body, w, h };
}

export function gndSymbol(): { body: ReactNode; w: number; h: number } {
  // Connection point at (0,0); drawn downward (positive y).
  const stubLen = 8;
  const y0 = stubLen;
  const body: ReactNode = (
    <g>
      <line x1={0} y1={0} x2={0} y2={y0} stroke={GND_COLOR} strokeWidth={1.2} />
      <circle cx={0} cy={0} r={DOT_R} fill={GND_COLOR} />
      {/* three decreasing horizontal bars */}
      <line x1={-8} y1={y0} x2={8} y2={y0} stroke={GND_COLOR} strokeWidth={1.4} />
      <line x1={-5} y1={y0 + 4} x2={5} y2={y0 + 4} stroke={GND_COLOR} strokeWidth={1.4} />
      <line x1={-2.5} y1={y0 + 8} x2={2.5} y2={y0 + 8} stroke={GND_COLOR} strokeWidth={1.4} />
    </g>
  );
  return { body, w: 16, h: stubLen + 8 };
}
