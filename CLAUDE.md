# CLAUDE.md — Circuit AI Engineering Guide

> AI Hardware Engineer IDE. Natural-language prompt → schematic / PCB / firmware / BOM.
> Treat this codebase like a shipping EDA product. Match KiCad/Altium professionalism.

## Run & build

```bash
# Backend (FastAPI, port 8000)
cd backend && source venv/bin/activate && PYTHONPATH=. python3 main.py

# Frontend (Next.js 15, React 19, port 3000)
cd frontend && npm run dev          # dev
cd frontend && npm run build        # production build / typecheck gate

# Everything at once
./start_all.sh                       # backend :8000 + frontend :3000

# Backend tests
cd backend && source venv/bin/activate && PYTHONPATH=. pytest -q
```

Logs when started via `start_all.sh`: `/tmp/circuit_ai_backend.log`, `/tmp/circuit_ai_frontend.log`.

## Architecture

```
frontend/src/pages/design.tsx        ← main IDE shell (3-col grid + toolbar + tabs)
  components/design/
    Sidebar / ChatPanel / BottomPanel / StatusBar / ComponentFetcher
    SchematicEditor.tsx   ← schematic canvas (the EDA view)
    PcbView / BomView / CodeView
  theme.ts               ← `c` color tokens, FONT_SANS / FONT_MONO. USE THESE, no hardcoded hex.

backend/app/
  api/generate_v2.py     ← POST /api/v2/generate  (the response the frontend renders)
  services/agents.py     ← OrchestratorAgent.run_full_pipeline (multi-agent)
  services/pipeline.py   ← ConnectionGraphGenerator, NetlistGenerator, SchematicGenerator
  services/circuit_json.py ← rich CircuitJSON standard (Pin/Net/Component dataclasses)
```

## The data contract the frontend renders

`POST /api/v2/generate` → `result` with (fields actually used by the schematic):

- `result.components`: `[{ part_number, category, role, quantity, priority }]`
  - `category` ∈ mcu, ic, sensor, imu, barometer, gps, magnetometer, regulator, power,
    radio, esc, motor_driver, connector, storage, crystal, capacitor, resistor, diode,
    led, mosfet, buzzer, level_shifter, current_sensor, other.
- `result.connection_graph` **and** `result.netlist`: pin-level edges —
  `[{ from, from_pin, to, to_pin, type, signal }]`
  - `from`/`to` are **part_number strings** (NOT ref designators). Match components by part_number.
  - `from_pin`/`to_pin` are pin labels, e.g. `"PA5 (SPI1_SCK)"`, `"VDD"`, `"SCK"`, `"GND"`.
  - `type` ∈ SPI, I2C, UART, USB, Power, Ground, GPIO, PWM, Analog, signal.
  - `signal` is the **net name**, e.g. `"SPI1_SCK"`, `"VCC_3V3"`, `"GND"`. Edges sharing a
    `signal` belong to the same electrical net.
- `result.erc_issues`: `[{ severity, message, component_pin }]`.
- `result.schematic`: `{ title, date, version, symbols, nets, power_nets }` (use title/date/version for the title block).

> The old SchematicEditor ignored pins/nets and drew boxes + dashed beziers. The upgrade
> renders **real symbols, pin labels, and orthogonal pin-to-pin nets** from this contract.

## Conventions

- TypeScript strict. React 19 functional components, inline-style design language already in use.
- **Colors/fonts only from `theme.ts`** (`c.*`, `FONT_SANS`, `FONT_MONO`). Don't invent palettes.
- SVG-based canvas. Keep it dependency-free (no new npm packages) unless explicitly approved.
- Keep components self-contained; no global state library.

---

## EDA upgrade — KiCad/Altium professional views (Altium dark theme)

Status: **Schematic ✅ done** (`SchematicEditor.tsx` + `symbols.tsx`). **PCB ✅ done** (`PcbView.tsx`).
Deferred: firmware view, IDE chrome polish.

### PCB view (`PcbView.tsx`) — done
**Full connectivity + beginner-friendly**: `traces` builds signal nets from `connection_graph` PLUS
auto VCC/GND nets that greedy-nearest-neighbour daisy-chain **every** component (no floating parts —
17/17 wired). Traces are net-coloured (`netColor`: power=red, ground=blue, signals by layer),
optional net labels (`vis.labels`), a net legend panel, and **hover-a-part-to-highlight** its wires
(`hover`/`focusRef`/`focusNets`) which dims the rest, rings connected parts green, and lists the
part's nets as chips. Works in 2D and 3D.

Net-driven Altium-style board: real per-category footprints with copper pads (QFP/QFN/SOT/chip/
module/header/circle), traces routed from `connection_graph` between nearest pads and coloured by
layer (top `#d08438` / bottom `#3f7fd0`) with vias on bottom-layer nets, ground-pour hatch + via
stitching (gated on `pcb.ground_pour`/`pcb.via_stitching`), mounting holes, courtyards, silkscreen
refs. Uses real `pcb.layer_stackup` + `pcb.design_rules` + `pcb.board` (mm). Layer-visibility
toggles (top/bottom/pads/silk/vias/pour/traces/courtyard), board flip (top/bottom), **left-drag
pan + ⛶ Fullscreen toggle (Esc to exit)**, zoom, footprint drag. Coords are mm; `PXMM=6` px/mm base
scale, `transform=translate(pan) scale(PXMM*zoom)`. **Realistic board look**: glossy solder-mask
radial gradient (`#sub`, green top / teal bottom) with FR4 edge bevel + sheen overlay (`#sheen`),
ENIG gold pads (`#pad` gradient) with solder-mask relief, white silkscreen footprint outlines,
two-tone tinned copper traces (dark core + bright highlight), gold annular mounting/via rings.
**3D preview**: a `mode` `2d`/`3d` toggle (🧊 button) renders a dependency-free **isometric**
scene. Drag rotates (azimuth `rot`), scroll zooms, painter-sorted by `depth()`. No three.js/WebGL —
projection `P(x,y,z)` in screen-space px (iso, `COS30`/`SIN30`). **Realistic**: FR4 tan substrate
sides showing exposed copper layer edges (`layerLines`, count = `layers`), glossy mask top
(`#board3d` + `#lit` specular overlay), components extruded to per-category heights (`COMP_H`) with
lit top faces + pin-1 markers + soft contact shadows (`#sh` blur), two-tone tinned copper traces,
ENIG gold pads (`#pad`), ring+drill mounting holes, silkscreen outlines + refs.

**EasyEDA/LCEDA "real board" look**: solder-mask colour switcher (`MASK` presets blue/green/red/
black/purple/white, default **blue**; `maskColor`/`pal` state, swatch buttons in 2D toolbar). Board =
palette radial gradient + **dotted copper ground pour** (`#pour` dot pattern — the signature look) +
sheen + FR4 edge. Components get realistic 2D bodies via `BODY_STYLE`: metal (`#metal` gradient) for
connectors/cans, white for modules (radio/gps/storage), black for ICs/chips; white silkscreen ink
(`pal.silk`) for outlines + refs. Palette also drives the 3D top (`#board3d`).

### Advanced Component Fetcher (`ComponentFetcher.tsx`) — done
Drawer with **Single** + **Batch** (up to 20 parts, `POST /api/v2/components/fetch`) modes. Single
shows a **live schematic-symbol preview** (reuses `buildSymbol` from `symbols.tsx`) + specs + pinout
+ datasheet + alternatives. **＋ Add to Schematic** (`onAdd` prop → `design.tsx addComponent`) merges
the part into `result.components` and switches to the schematic tab. Symbol pins come from the named
pinout, else numbered pins derived from the package (`symbolPinNames`/`pkgPinCount`, e.g. LQFP-64→24
capped, DIP-8→8) so ICs render as real multi-pin symbols even when the backend pinout is empty.
`SchematicEditor` seeds symbol pins from `comp.pins`/`comp.pinout` (not just netlist edges), so
fetcher-added parts draw labeled symbols with no nets yet.

### Schematic upgrade — done. Scope: schematic only, deep.
**Full connection + net labels**: `POWERED` categories get synthetic VCC/GND pins so every
powered part ties to rails via global power-flag/GND symbols (`stamps`); a safety-net pass GND-ties
any still-unconnected part → 17/17 wired, nothing floats. Signal wires carry net-name labels
(category-coloured, chip background) toggled by 🏷 **Net labels** (default on). `isPwrPinName`/
`isGndPinName` classify pins; `powerNameByPin` carries real rail names (VCC_3V3…) from power edges.


### Interactive editing — editable document model (done)

The schematic + PCB are no longer read-only renderers of `result`. A normalized,
serializable **editable document** (`frontend/src/components/design/doc.ts`) is the
canvas source of truth:
- `SchDoc` = `{ instances[], wires[], powerEdges[], title, rev, date }`. `SchInstance`
  carries `id`, editable `ref`, `partNumber`, `category`, `value`, `x/y`, `rot`, `mirror`,
  frozen `pinNames`. `SchWire` connects two pin endpoints (`{instId,pinKey}`) by net.
- `resultToDoc(result)` seeds a doc from AI output (lifts the old ref/pin/layout/wire
  derivation), or **restores `result.circuit_json.layout`** verbatim when reopening a
  saved project. `docToResult(doc, prev)` folds edits back into `components` +
  `connection_graph`/`netlist` (unchanged contract) and writes the `layout` blob.
- `design.tsx` owns `doc`; `commit`/`undo`/`redo` snapshot `{result, doc}` together so
  manual + AI edits share one 40-deep history. AI generate/refine strips the stale layout
  so all parts re-auto-layout (layout-preservation-on-refine is a deferred follow-up).

`SchematicEditor` now takes `{ doc, onDocChange, result, loading }` (was `{result, loading,
onDelete}`). Tool palette in `EditToolbar.tsx`: select/move, draw-wire (pin→pin), delete;
plus rotate (R), mirror (F), and an editable properties panel (ref/value/part#). `PcbView`
adds a 2D **Route** tool (pad-snapped hand traces, F.Cu/B.Cu, double-click/Enter to finish),
footprint **rotate** (R), and a live **DRC** overlay (courtyard-clearance + under-width
traces). Backend `services/rules.py` `structural_erc` adds floating-part / missing-GND /
missing-rail checks over the hand-edited netlist (called from `ERCChecker.check`).

### KiCad-style GUI shell (done)

`design.tsx` is now a windowed app shell, not a fixed grid: **MenuBar** (File/Edit/View/Place/
Inspect/Tools/Help, dropdowns dispatch the existing action strings via one `handleAction`) →
full-width **toolbar** (dock toggles + undo/redo + actions) → **resizable main row**
(`LeftDock | center | RightDock`) → **StatusBar** with live cursor X/Y + grid + units.
- `LeftDock.tsx` + `DesignTree.tsx` — project panel: quick actions + hierarchy/objects tree from
  `doc.instances`/`doc.wires`; clicking a part fires `onSelectRef(id)` → selects + centres it.
- `RightDock.tsx` — dockable tabbed panel: **AI Assistant** (`ChatPanel`, unchanged) + **Inspector**
  (`Inspector.tsx`: selection props + design stats + ERC list). The AI chat is no longer a fixed
  column.
- `MenuBar.tsx`, `useResizable.ts` (drag-resize hook for left/right/bottom), chrome tokens in
  `theme.ts` (`menuBg/dockBg/splitter/splitterHover`).
- Editors expose **additive optional props**: `onCursor(p|null)` (status-bar coords; px schematic /
  mm PCB), `onSelect(SelInfo|null)` (Inspector), and external focus — `SchematicEditor` `focusRef`
  `{id,n}`, `PcbView` `focusPart` `{part,n}` (PcbView already has an internal `focusRef`). Nothing
  breaks if the props are omitted.

### Module split & FROZEN CONTRACT

Two files implement the schematic. They communicate **only** through the interface below.
Do not change these signatures without updating this section.

**`frontend/src/components/design/symbols.tsx`** — pure SVG symbol library.

```ts
import type { ReactNode } from 'react';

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
  body: ReactNode;    // SVG body drawn in symbol-local coords (NO outer transform).
                      // Origin (0,0) = body top-left. Include ref/value text inside.
}

export interface BuildSymbolInput {
  ref: string;            // assigned designator, e.g. "U1", "R3"
  partNumber: string;
  category: string;       // see category list above
  value?: string;         // e.g. "100nF", "10k"
  pinNames: string[];     // distinct pin labels this instance actually uses (from nets);
                          // already de-duplicated. May be empty.
  selected?: boolean;
  hovered?: boolean;
}

// Lay out pins onto sides, size the body to fit, draw the category-appropriate symbol.
// Multi-pin actives (mcu/ic/sensor/regulator/connector/radio/...) → labeled IC box,
//   signal pins split L/R, power pins top, ground pins bottom.
// 2-pin passives (resistor/capacitor/led/diode/crystal/mosfet/buzzer) → iconic symbol,
//   pins on L/R (or T/B for caps/leds), value shown.
export function buildSymbol(input: BuildSymbolInput): SymbolDef;

// Small standalone net symbols the editor drops at power/ground pins.
// Returned body is drawn so that the connection point is at local (0,0).
export function powerFlagSymbol(netName: string): { body: ReactNode; w: number; h: number };
export function gndSymbol(): { body: ReactNode; w: number; h: number };
```

Symbol library rules:
- Dark Altium aesthetic. Use `c` tokens: bodies `c.bg2`/`c.bg3` fill, `getCatColor` stroke,
  pin stubs in category color, pin labels `c.textMuted` (`FONT_MONO`, ~7–8px), ref in category
  color bold (~11px) above body, value in `c.text2` below body.
- Pin stub length ~12px; endpoint (x,y) is the OUTER tip where a wire connects.
- `selected` → 2.5px stroke + `url(#glow)`; `hovered` → brighter stroke. (Filters defined by editor.)
- Pure & deterministic. No state, no side effects. Import `c`, `FONT_MONO` from `../../theme`
  and `getCatColor` from `../../pages/design`.

**`frontend/src/components/design/SchematicEditor.tsx`** — owned by lead. Consumes the above:
1. Identify components by `part_number`, assign refs (U1.., R1.., C1.. by category prefix).
2. For each component, collect distinct `pinNames` from every net edge touching it
   (match `from`/`to` to part_number), plus implicit power/ground pins from Power/Ground nets.
3. `buildSymbol()` per component; grid-snap placement (MCU central, sensors left, power/IO right).
4. Group net edges by `signal`; route **orthogonal (Manhattan)** wires between resolved pin
   endpoints; junction dots where ≥3 segments meet; net-name labels on signal nets.
5. Drop `powerFlagSymbol`/`gndSymbol` at power/ground pins instead of drawing long rails.
6. Title block (bottom-right) from `result.schematic` title/date/version.
7. Keep existing pan (Alt/middle-drag), wheel-zoom, component drag, selection, loading & empty
   states, ERC overlay from `result.erc_issues`.

### Definition of done
- `cd frontend && npm run build` passes (typecheck gate).
- A generated design renders as a readable schematic: labeled symbols, pin names, right-angle
  nets pin-to-pin, GND/VCC symbols, junctions, title block — no center-to-center dashed beziers.
- Only `theme.ts` colors; no new npm deps.
