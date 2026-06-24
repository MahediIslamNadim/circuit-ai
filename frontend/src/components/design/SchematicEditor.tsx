// Circuit AI — Interactive, document-backed schematic editor.
//
// Previously a read-only renderer that re-derived everything from `result` each
// render. It now owns nothing: the editable `SchDoc` is passed in and every manual
// edit (move / rotate / mirror / delete / draw-wire / edit-properties) is committed
// up via `onDocChange` so undo/redo + persistence work uniformly. Symbol drawing is
// still delegated to the pure `symbols.tsx` library (FROZEN CONTRACT untouched).

import React, { useState, useCallback, useRef, useEffect, useMemo } from 'react';
import { c, FONT_MONO, FONT_SANS } from '../../theme';
import { getCatColor } from '../../pages/design';
import { powerFlagSymbol, gndSymbol, SymbolDef, SymbolPin } from './symbols';
import {
  SchDoc, SchInstance, SchWire, PinRef, Rot,
  instSymbol, pinWorld, snap, isPwrPinName, isGndPinName,
} from './doc';
import EditToolbar, { Tool } from './EditToolbar';
import type { SelInfo } from './Inspector';

interface SchematicEditorProps {
  doc: SchDoc;
  onDocChange: (next: SchDoc) => void;
  result: any;
  loading: boolean;
  onCursor?: (p: { x: number; y: number; unit: string } | null) => void;
  onSelect?: (info: SelInfo | null) => void;
  focusRef?: { id: string; n: number } | null;
}

type Sel = { kind: 'inst' | 'wire'; id: string } | null;

export default function SchematicEditor({ doc, onDocChange, result, loading, onCursor, onSelect, focusRef }: SchematicEditorProps) {
  const svgRef = useRef<SVGSVGElement>(null);
  const [zoom, setZoom] = useState(1);
  const [pan, setPan] = useState({ x: 40, y: 40 });
  const [panning, setPanning] = useState(false);
  const [hovered, setHovered] = useState<string | null>(null);
  const [hoveredWire, setHoveredWire] = useState<string | null>(null);
  const [selected, setSelected] = useState<Sel>(null);
  const [showErc, setShowErc] = useState(true);
  const [maximized, setMaximized] = useState(false);
  const [showLabels, setShowLabels] = useState(true);
  const [tool, setTool] = useState<Tool>('select');

  // Live drag preview (avoids one undo step per pixel).
  const [dragPreview, setDragPreview] = useState<{ id: string; x: number; y: number } | null>(null);
  const dragId = useRef<string | null>(null);
  const dragLast = useRef({ x: 0, y: 0 });
  const panStart = useRef({ x: 0, y: 0 });

  // Wire drawing: first picked pin + current cursor position (world coords).
  const [pendingPin, setPendingPin] = useState<PinRef | null>(null);
  const [cursorWorld, setCursorWorld] = useState<{ x: number; y: number } | null>(null);

  const ercIssues: any[] = result?.erc_issues || [];
  const instances = doc.instances;
  const hasResult = !loading && instances.length > 0;

  // ── Symbols (rebuilt when instances change) ──
  const symMap = useMemo(() => {
    const m: Record<string, SymbolDef> = {};
    instances.forEach((inst) => { m[inst.id] = instSymbol(inst); });
    return m;
  }, [instances]);

  const instById = useMemo(() => {
    const m: Record<string, SchInstance> = {};
    instances.forEach((i) => { m[i.id] = i; });
    return m;
  }, [instances]);

  // Effective position (drag preview overrides committed position).
  const posOf = useCallback((inst: SchInstance) => {
    if (dragPreview && dragPreview.id === inst.id) return { x: dragPreview.x, y: dragPreview.y };
    return { x: inst.x, y: inst.y };
  }, [dragPreview]);

  // World endpoint of a pin (respects rotation + live drag position).
  const pinPos = useCallback((ref: PinRef) => {
    const inst = instById[ref.instId];
    const sym = symMap[ref.instId];
    if (!inst || !sym) return null;
    const pin = sym.pins.find((p) => p.key === ref.pinKey);
    if (!pin) return null;
    const o = posOf(inst);
    return pinWorld({ ...inst, x: o.x, y: o.y }, sym, pin);
  }, [instById, symMap, posOf]);

  // ── Build wire paths + power/ground stamps + junctions from the doc ──
  const { wirePaths, stamps, junctions } = useMemo(() => {
    const wirePaths: { id: string; d: string; color: string; net: string; mx: number; my: number }[] = [];
    const endpointCount: Record<string, number> = {};
    const wiredPins = new Set<string>();

    doc.wires.forEach((w) => {
      const a = pinPos(w.a), b = pinPos(w.b);
      if (!a || !b) return;
      wiredPins.add(`${w.a.instId}|${w.a.pinKey}`);
      wiredPins.add(`${w.b.instId}|${w.b.pinKey}`);
      const midX = snap((a.x + b.x) / 2);
      const d = `M ${a.x} ${a.y} L ${midX} ${a.y} L ${midX} ${b.y} L ${b.x} ${b.y}`;
      const color = getCatColor(instById[w.a.instId]?.category || 'other');
      wirePaths.push({ id: w.id, d, color, net: w.net, mx: midX, my: snap((a.y + b.y) / 2) });
      [`${a.x},${a.y}`, `${b.x},${b.y}`, `${midX},${a.y}`, `${midX},${b.y}`].forEach((k) => {
        endpointCount[k] = (endpointCount[k] || 0) + 1;
      });
    });

    // Power/ground stamps for power pins only — ground stamps removed for cleaner schematics.
    // Ground connections are implicit (all GND pins share the same net by name).
    const stamps: { instId: string; pinKey: string; kind: 'pwr'; net: string }[] = [];
    instances.forEach((inst) => {
      const sym = symMap[inst.id];
      if (!sym) return;
      sym.pins.forEach((pin) => {
        const tag = `${inst.id}|${pin.key}`;
        if (wiredPins.has(tag)) return;
        if (pin.power || isPwrPinName(pin.name)) stamps.push({ instId: inst.id, pinKey: pin.key, kind: 'pwr', net: 'VCC' });
      });
    });

    const junctions = Object.entries(endpointCount)
      .filter(([, n]) => n >= 3)
      .map(([k]) => { const [x, y] = k.split(',').map(Number); return { x, y }; });

    return { wirePaths, stamps, junctions };
  }, [doc.wires, instances, symMap, pinPos, instById]);

  // Net currently highlighted (hover/select a wire dims the rest).
  const focusNet = useMemo(() => {
    if (selected?.kind === 'wire') return doc.wires.find((w) => w.id === selected.id)?.net || null;
    return null;
  }, [selected, doc.wires]);

  // ── Coordinate helpers ──
  const toWorld = useCallback((clientX: number, clientY: number) => {
    const r = svgRef.current?.getBoundingClientRect();
    if (!r) return { x: 0, y: 0 };
    return { x: (clientX - r.left - pan.x) / zoom, y: (clientY - r.top - pan.y) / zoom };
  }, [pan, zoom]);

  // ── Doc mutation helpers ──
  const updateInst = useCallback((id: string, patch: Partial<SchInstance>) => {
    onDocChange({ ...doc, instances: doc.instances.map((i) => (i.id === id ? { ...i, ...patch } : i)) });
  }, [doc, onDocChange]);

  const rotateSel = useCallback(() => {
    if (selected?.kind !== 'inst') return;
    const inst = instById[selected.id];
    if (!inst) return;
    updateInst(inst.id, { rot: (((inst.rot + 90) % 360) as Rot) });
  }, [selected, instById, updateInst]);

  const mirrorSel = useCallback(() => {
    if (selected?.kind !== 'inst') return;
    const inst = instById[selected.id];
    if (!inst) return;
    updateInst(inst.id, { mirror: !inst.mirror });
  }, [selected, instById, updateInst]);

  const deleteSel = useCallback(() => {
    if (!selected) return;
    if (selected.kind === 'inst') {
      onDocChange({
        ...doc,
        instances: doc.instances.filter((i) => i.id !== selected.id),
        wires: doc.wires.filter((w) => w.a.instId !== selected.id && w.b.instId !== selected.id),
      });
    } else {
      onDocChange({ ...doc, wires: doc.wires.filter((w) => w.id !== selected.id) });
    }
    setSelected(null);
  }, [selected, doc, onDocChange]);

  // ── Wire drawing ──
  const inferNet = useCallback((a: PinRef, b: PinRef): { net: string; type: string } => {
    // Inherit a net if either pin already sits on one; else mint a fresh name.
    const touching = doc.wires.find((w) =>
      (w.a.instId === a.instId && w.a.pinKey === a.pinKey) || (w.b.instId === a.instId && w.b.pinKey === a.pinKey) ||
      (w.a.instId === b.instId && w.a.pinKey === b.pinKey) || (w.b.instId === b.instId && w.b.pinKey === b.pinKey)
    );
    if (touching) return { net: touching.net, type: touching.type };
    const pinName = symMap[a.instId]?.pins.find((p) => p.key === a.pinKey)?.name || '';
    const n = doc.wires.length + 1;
    return { net: pinName ? pinName.split(/[\s(]/)[0] : `Net${n}`, type: 'signal' };
  }, [doc.wires, symMap]);

  const onPinClick = useCallback((ref: PinRef) => {
    if (tool !== 'wire') return;
    if (!pendingPin) { setPendingPin(ref); return; }
    if (pendingPin.instId === ref.instId && pendingPin.pinKey === ref.pinKey) { setPendingPin(null); return; }
    const { net, type } = inferNet(pendingPin, ref);
    onDocChange({ ...doc, wires: [...doc.wires, { id: `w${Date.now().toString(36)}`, net, type, a: pendingPin, b: ref }] });
    setPendingPin(null);
  }, [tool, pendingPin, inferNet, doc, onDocChange]);

  // Esc cancels a pending wire / fullscreen.
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      const tag = (e.target as HTMLElement)?.tagName;
      if (tag === 'TEXTAREA' || tag === 'INPUT') return;
      if (e.key === 'Escape') { setPendingPin(null); if (maximized) setMaximized(false); }
      else if (e.key === 'Delete' || e.key === 'Backspace') { e.preventDefault(); deleteSel(); }
      else if (e.key.toLowerCase() === 'r') rotateSel();
      else if (e.key.toLowerCase() === 'f') mirrorSel();
      else if (e.key.toLowerCase() === 'v') setTool('select');
      else if (e.key.toLowerCase() === 'w') setTool('wire');
      else if (e.key.toLowerCase() === 'd') setTool('delete');
      else if (e.key.toLowerCase() === 'l') setShowLabels((v) => !v);
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [maximized, deleteSel, rotateSel, mirrorSel]);

  // ── Pan / zoom / drag interaction ──
  const onWheel = useCallback((e: React.WheelEvent) => {
    e.preventDefault();
    const delta = e.deltaY > 0 ? 0.9 : 1.1;
    setZoom((z) => Math.max(0.25, Math.min(3.5, z * delta)));
  }, []);

  const onMouseDown = useCallback((e: React.MouseEvent) => {
    if (e.button === 1 || e.button === 0) {
      if (e.button === 0 && !e.altKey) { setSelected(null); setPendingPin((p) => (tool === 'wire' ? p : null)); }
      setPanning(true);
      panStart.current = { x: e.clientX - pan.x, y: e.clientY - pan.y };
      e.preventDefault();
    }
  }, [pan, tool]);

  const onMouseMove = useCallback((e: React.MouseEvent) => {
    if (onCursor) { const w = toWorld(e.clientX, e.clientY); onCursor({ x: w.x, y: w.y, unit: 'px' }); }
    if (tool === 'wire' && pendingPin) setCursorWorld(toWorld(e.clientX, e.clientY));
    if (panning) {
      setPan({ x: e.clientX - panStart.current.x, y: e.clientY - panStart.current.y });
    } else if (dragId.current) {
      const dx = (e.clientX - dragLast.current.x) / zoom;
      const dy = (e.clientY - dragLast.current.y) / zoom;
      dragLast.current = { x: e.clientX, y: e.clientY };
      setDragPreview((prev) => {
        const inst = instById[dragId.current!];
        const base = prev || { id: inst.id, x: inst.x, y: inst.y };
        return { id: inst.id, x: base.x + dx, y: base.y + dy };
      });
    }
  }, [panning, zoom, instById, tool, pendingPin, toWorld, onCursor]);

  // Report selection to the shell Inspector.
  useEffect(() => {
    if (!onSelect) return;
    if (selected?.kind === 'inst') {
      const inst = instById[selected.id];
      if (inst) { onSelect({ ref: inst.ref, partNumber: inst.partNumber, category: inst.category, value: inst.value, pins: symMap[inst.id]?.pins.length || 0, role: inst.comp?.role }); return; }
    }
    onSelect(null);
  }, [selected, instById, symMap, onSelect]);

  // External selection from the design tree: select + bring into view.
  useEffect(() => {
    if (!focusRef) return;
    const inst = instById[focusRef.id];
    if (!inst) return;
    setSelected({ kind: 'inst', id: inst.id });
    setPan({ x: 160 - inst.x * zoom, y: 140 - inst.y * zoom });
  }, [focusRef, instById, zoom]);

  const endInteraction = useCallback(() => {
    setPanning(false);
    if (dragId.current && dragPreview) {
      updateInst(dragId.current, { x: snap(dragPreview.x), y: snap(dragPreview.y) });
    }
    dragId.current = null;
    setDragPreview(null);
  }, [dragPreview, updateInst]);

  const startDrag = useCallback((e: React.MouseEvent, inst: SchInstance) => {
    e.stopPropagation();
    if (e.altKey) return; // alt = pan
    setSelected({ kind: 'inst', id: inst.id });
    if (tool === 'delete') { setSelected({ kind: 'inst', id: inst.id }); return; }
    if (tool !== 'select') return;
    dragId.current = inst.id;
    dragLast.current = { x: e.clientX, y: e.clientY };
  }, [tool]);

  const fitView = useCallback(() => { setZoom(1); setPan({ x: 40, y: 40 }); }, []);
  const selectedInst = selected?.kind === 'inst' ? instById[selected.id] : null;

  // ── Render ──
  return (
    <div
      style={maximized
        ? { position: 'fixed', inset: 0, zIndex: 1000, display: 'flex', flexDirection: 'column', background: c.bg }
        : { flex: 1, height: '100%', overflow: 'hidden', position: 'relative', display: 'flex', flexDirection: 'column', background: c.bg }}
      onWheel={onWheel} onMouseDown={onMouseDown} onMouseMove={onMouseMove}
      onMouseUp={endInteraction} onMouseLeave={() => { endInteraction(); onCursor?.(null); }}
    >
      {/* Keyframe animations */}
      <style>{`
        @keyframes spin { from { transform: rotate(0deg); } to { transform: rotate(360deg); } }
        @keyframes pulse { 0%, 100% { opacity: 1; } 50% { opacity: 0.4; } }
      `}</style>

      {/* Top toolbar */}
      <div style={{ display: 'flex', alignItems: 'center', gap: 4, padding: '5px 10px', borderBottom: `1px solid ${c.border}`, background: c.bg2, flexShrink: 0 }}>
        <span style={{ fontSize: 11, fontWeight: 700, color: c.text2, marginRight: 8, letterSpacing: 0.3 }}>SCHEMATIC</span>
        {[
          { label: '⊡', title: 'Fit to view', action: fitView },
          { label: '＋', title: 'Zoom in', action: () => setZoom((z) => Math.min(3.5, z * 1.2)) },
          { label: '－', title: 'Zoom out', action: () => setZoom((z) => Math.max(0.25, z / 1.2)) },
        ].map((b) => (
          <button key={b.label} onClick={b.action} title={b.title} style={{ padding: '3px 9px', background: c.card2, border: `1px solid ${c.border}`, borderRadius: 5, color: c.textMuted, fontSize: 13, cursor: 'pointer', lineHeight: 1, fontWeight: 700 }}>{b.label}</button>
        ))}
        <span style={{ padding: '2px 8px', background: c.bg3, border: `1px solid ${c.border2}`, borderRadius: 4, color: c.cyan, fontSize: 10, fontFamily: FONT_MONO, minWidth: 40, textAlign: 'center' }}>{Math.round(zoom * 100)}%</span>
        <button onClick={() => setMaximized((m) => !m)} title={maximized ? 'Exit fullscreen (Esc)' : 'Fullscreen canvas'}
          style={{ padding: '3px 9px', background: maximized ? c.cyanGlow : c.card2, border: `1px solid ${maximized ? c.cyan + '55' : c.border}`, borderRadius: 5, color: maximized ? c.cyan : c.textMuted, fontSize: 12, cursor: 'pointer' }}>
          {maximized ? '✕' : '⛶'}
        </button>
        <button onClick={() => setShowLabels((v) => !v)} title="Toggle net labels (L)"
          style={{ padding: '3px 9px', background: showLabels ? c.cyanGlow : c.card2, border: `1px solid ${showLabels ? c.cyan + '55' : c.border}`, borderRadius: 5, color: showLabels ? c.cyan : c.textMuted, fontSize: 12, cursor: 'pointer' }}>
          🏷
        </button>
        {ercIssues.length > 0 && (
          <button onClick={() => setShowErc((v) => !v)} title="Toggle ERC panel"
            style={{ padding: '3px 9px', background: showErc ? c.redGlow : c.card2, border: `1px solid ${showErc ? c.red + '55' : c.border}`, borderRadius: 5, color: c.red, fontSize: 12, cursor: 'pointer' }}>
            ⚠ {ercIssues.length}
          </button>
        )}
        <div style={{ marginLeft: 'auto', display: 'flex', gap: 12, alignItems: 'center' }}>
          <span style={{ padding: '2px 8px', background: c.bg3, border: `1px solid ${c.border2}`, borderRadius: 4, color: c.textDim, fontSize: 9, fontFamily: FONT_MONO }}>snap 20px</span>
          <span style={{ fontSize: 10, color: c.cyan }}>
            {tool === 'wire' ? (pendingPin ? '▸ click a pin to finish wire · Esc to cancel' : '▸ click a pin to start a wire') : tool === 'delete' ? '▸ click a part/wire to delete' : '▸ drag to move · R rotate · F mirror'}
          </span>
          {instances.length > 0 && <span style={{ fontSize: 10, color: c.textDim }}>{instances.length} parts · {doc.wires.length} nets</span>}
          {hoveredWire && (() => {
            const hw = wirePaths.find((w) => w.id === hoveredWire);
            return hw ? <span style={{ fontSize: 10, color: hw.color, fontWeight: 600 }}>· {hw.net}</span> : null;
          })()}
        </div>
      </div>

      {/* Canvas */}
      <div style={{
        flex: 1, minHeight: 0, overflow: 'hidden', position: 'relative',
        background: `radial-gradient(circle at 50% 40%, rgba(0,210,255,0.018) 0%, transparent 70%), ${c.bg}`,
        cursor: panning ? 'grabbing' : tool === 'wire' ? 'crosshair' : 'grab',
      }}>
        {hasResult && (
          <EditToolbar tool={tool} setTool={setTool} onRotate={rotateSel} onMirror={mirrorSel} onDelete={deleteSel} hasSelection={!!selected} />
        )}

        <svg ref={svgRef} style={{ width: '100%', height: '100%', display: 'block' }}>
          <defs>
            <filter id="glow"><feGaussianBlur stdDeviation="2.5" result="g" /><feMerge><feMergeNode in="g" /><feMergeNode in="SourceGraphic" /></feMerge></filter>
            <filter id="glow-sm"><feGaussianBlur stdDeviation="1.2" result="g" /><feMerge><feMergeNode in="g" /><feMergeNode in="SourceGraphic" /></feMerge></filter>
            <pattern id="sch-grid" width="20" height="20" patternUnits="userSpaceOnUse">
              <path d="M 20 0 L 0 0 0 20" fill="none" stroke="rgba(56,72,100,0.16)" strokeWidth="0.5" />
            </pattern>
            <pattern id="sch-grid-lg" width="100" height="100" patternUnits="userSpaceOnUse">
              <path d="M 100 0 L 0 0 0 100" fill="none" stroke="rgba(56,72,100,0.28)" strokeWidth="0.6" />
            </pattern>
          </defs>

          <g transform={`translate(${pan.x} ${pan.y}) scale(${zoom})`}>
            <rect x="-2000" y="-2000" width="6000" height="6000" fill="url(#sch-grid)" />
            <rect x="-2000" y="-2000" width="6000" height="6000" fill="url(#sch-grid-lg)" />

            {/* wires */}
            {hasResult && wirePaths.map((w) => {
              const dim = focusNet != null && w.net !== focusNet;
              const isSel = selected?.kind === 'wire' && selected.id === w.id;
              const isHov = hoveredWire === w.id;
              return (
                <g key={w.id} opacity={dim ? 0.18 : 1} style={{ cursor: tool === 'delete' ? 'pointer' : 'default' }}
                  onMouseEnter={() => setHoveredWire(w.id)} onMouseLeave={() => setHoveredWire(null)}
                  onClick={(e) => { e.stopPropagation(); if (tool === 'delete') { onDocChange({ ...doc, wires: doc.wires.filter((x) => x.id !== w.id) }); } else setSelected({ kind: 'wire', id: w.id }); }}>
                  <path d={w.d} fill="none" stroke="transparent" strokeWidth={10} />
                  <path d={w.d} fill="none" stroke={isSel ? c.cyan : isHov ? c.text : w.color} strokeWidth={isSel ? 2.4 : isHov ? 2 : 1.6} strokeLinejoin="round" opacity={0.9} filter={isSel ? 'url(#glow-sm)' : isHov ? 'url(#glow-sm)' : undefined} />
                  {showLabels && w.net && (() => {
                    const nw = w.net.length * 4.6 + 8;
                    return (
                      <g>
                        <rect x={w.mx - nw / 2} y={w.my - 12} width={nw} height={11} rx={3} fill={c.bg2} stroke={c.border2} strokeWidth={0.4} opacity={0.92} />
                        <text x={w.mx} y={w.my - 4.5} fill={w.color} fontSize={7.5} fontWeight={600} fontFamily={FONT_MONO} textAnchor="middle" style={{ userSelect: 'none' }}>{w.net}</text>
                      </g>
                    );
                  })()}
                </g>
              );
            })}

            {/* rubber-band wire preview */}
            {tool === 'wire' && pendingPin && cursorWorld && (() => {
              const a = pinPos(pendingPin);
              if (!a) return null;
              const midX = snap((a.x + cursorWorld.x) / 2);
              return <path d={`M ${a.x} ${a.y} L ${midX} ${a.y} L ${midX} ${cursorWorld.y} L ${cursorWorld.x} ${cursorWorld.y}`} fill="none" stroke={c.cyan} strokeWidth={1.4} strokeDasharray="4 3" opacity={0.8} />;
            })()}

            {/* junctions */}
            {hasResult && junctions.map((j, i) => (
              <circle key={`j${i}`} cx={j.x} cy={j.y} r={2.6} fill={c.text2} />
            ))}

            {/* power stamps only — ground connections are implicit */}
            {hasResult && stamps.map((s, i) => {
              const inst = instById[s.instId];
              const sym = symMap[s.instId];
              const pin = sym?.pins.find((p) => p.key === s.pinKey);
              if (!inst || !sym || !pin) return null;
              const w = pinWorld({ ...inst, ...posOf(inst) }, sym, pin);
              const symEl = powerFlagSymbol(s.net);
              return <g key={`s${i}`} transform={`translate(${w.x} ${w.y})`}>{symEl.body}</g>;
            })}

            {/* component symbols */}
            {hasResult && instances.map((inst) => {
              const sym = symMap[inst.id];
              if (!sym) return null;
              const o = posOf(inst);
              const isSel = selected?.kind === 'inst' && selected.id === inst.id;
              const isHov = hovered === inst.id;
              const drawn = (isSel || isHov) ? instSymbol(inst, { selected: isSel, hovered: isHov }) : sym;
              const cx = sym.w / 2, cy = sym.h / 2;
              const tf = `translate(${o.x} ${o.y}) rotate(${inst.rot} ${cx} ${cy})${inst.mirror ? ` translate(${sym.w} 0) scale(-1 1)` : ''}`;
              return (
                <g key={inst.id} transform={tf} style={{ cursor: tool === 'select' ? 'move' : 'pointer' }}
                  onMouseDown={(e) => startDrag(e, inst)}
                  onMouseEnter={() => setHovered(inst.id)} onMouseLeave={() => setHovered(null)}
                  onClick={(e) => {
                    e.stopPropagation();
                    if (tool === 'delete') { onDocChange({ ...doc, instances: doc.instances.filter((i) => i.id !== inst.id), wires: doc.wires.filter((w) => w.a.instId !== inst.id && w.b.instId !== inst.id) }); setSelected(null); }
                    else setSelected({ kind: 'inst', id: inst.id });
                  }}
                >
                  {drawn.body}
                </g>
              );
            })}

            {/* pin hit-targets (wire tool) */}
            {hasResult && tool === 'wire' && instances.map((inst) => {
              const sym = symMap[inst.id];
              if (!sym) return null;
              return sym.pins.map((pin) => {
                const w = pinWorld({ ...inst, ...posOf(inst) }, sym, pin);
                const isPending = pendingPin?.instId === inst.id && pendingPin?.pinKey === pin.key;
                return (
                  <circle key={`${inst.id}-${pin.key}`} cx={w.x} cy={w.y} r={5}
                    fill={isPending ? c.cyan : 'rgba(0,210,255,0.25)'} stroke={c.cyan} strokeWidth={isPending ? 1.5 : 0.8}
                    style={{ cursor: 'crosshair' }}
                    onMouseDown={(e) => { e.stopPropagation(); }}
                    onClick={(e) => { e.stopPropagation(); onPinClick({ instId: inst.id, pinKey: pin.key }); }} />
                );
              });
            })}

            {/* title block */}
            {hasResult && (() => {
              const maxX = Math.max(...instances.map((i) => posOf(i).x + symMap[i.id].w));
              const maxY = Math.max(...instances.map((i) => posOf(i).y + symMap[i.id].h));
              const tbX = maxX - 200, tbY = maxY + 70;
              return (
                <g transform={`translate(${tbX} ${tbY})`} fontFamily={FONT_MONO}>
                  <rect x={0} y={0} width={220} height={64} fill={c.bg3} stroke={c.border2} strokeWidth={1} rx={2} />
                  <line x1={0} y1={22} x2={220} y2={22} stroke={c.border2} strokeWidth={0.6} />
                  <line x1={0} y1={43} x2={220} y2={43} stroke={c.border2} strokeWidth={0.6} />
                  <text x={8} y={15} fill={c.text} fontSize={9} fontWeight={700}>{doc.title}</text>
                  <text x={8} y={36} fill={c.textMuted} fontSize={7.5}>Rev {doc.rev} · {doc.date}</text>
                  <text x={8} y={57} fill={c.textDim} fontSize={7}>Circuit AI · {instances.length} parts · {doc.wires.length} nets</text>
                  <text x={212} y={57} fill={c.cyan} fontSize={7} textAnchor="end">⚡ Editable</text>
                </g>
              );
            })()}
          </g>
        </svg>

        {/* wire info tooltip on hover */}
        {hoveredWire && (() => {
          const hw = wirePaths.find((w) => w.id === hoveredWire);
          if (!hw) return null;
          const r = svgRef.current?.getBoundingClientRect();
          if (!r) return null;
          const midSvgX = (hw.mx + pan.x) * zoom;
          const midSvgY = (hw.my + pan.y) * zoom;
          return (
            <div style={{ position: 'absolute', left: midSvgX + 12, top: midSvgY - 18, background: 'rgba(6,8,13,0.92)', border: `1px solid ${c.border}`, borderRadius: 6, padding: '4px 9px', fontSize: 10, color: c.text2, fontFamily: FONT_MONO, pointerEvents: 'none', whiteSpace: 'nowrap', backdropFilter: 'blur(6px)', boxShadow: '0 2px 10px rgba(0,0,0,0.4)', zIndex: 50 }}>
              <span style={{ color: hw.color }}>●</span> {hw.net}
            </div>
          );
        })()}

        {/* Loading overlay */}
        {loading && (
          <div style={{ position: 'absolute', inset: 0, display: 'flex', alignItems: 'center', justifyContent: 'center', background: 'rgba(6,8,13,0.7)', backdropFilter: 'blur(4px)', flexDirection: 'column', gap: 12 }}>
            <div style={{ width: 40, height: 40, border: `3px solid ${c.border}`, borderTopColor: c.cyan, borderRadius: '50%', animation: 'spin 0.8s linear infinite' }} />
            <div style={{ color: c.cyan, fontSize: 13, fontWeight: 600 }}>Generating schematic…</div>
            <div style={{ color: c.textDim, fontSize: 11 }}>AI agents are placing symbols & routing nets</div>
          </div>
        )}

        {/* ERC panel */}
        {showErc && ercIssues.length > 0 && hasResult && (
          <div style={{ position: 'absolute', top: 12, right: 12, background: 'rgba(6,8,13,0.94)', border: `1px solid ${c.border}`, borderRadius: 10, padding: '10px 12px', backdropFilter: 'blur(10px)', maxWidth: 280, maxHeight: 200, overflow: 'auto', boxShadow: '0 4px 20px rgba(0,0,0,0.4)' }}>
            <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', marginBottom: 8 }}>
              <div style={{ fontSize: 10, fontWeight: 700, color: c.red }}>⚠ ERC · {ercIssues.length} issue{ercIssues.length > 1 ? 's' : ''}</div>
              <button onClick={() => setShowErc(false)} title="Close ERC panel" style={{ background: 'transparent', border: 'none', color: c.textMuted, fontSize: 13, cursor: 'pointer', lineHeight: 1, padding: 2 }}>×</button>
            </div>
            {ercIssues.slice(0, 10).map((e, i) => (
              <div key={i} style={{ fontSize: 9.5, color: c.textMuted, lineHeight: 1.5, marginBottom: 4, padding: '3px 6px', borderRadius: 4, background: i % 2 === 0 ? 'rgba(13,16,32,0.5)' : 'transparent' }}>
                <span style={{ color: e.severity === 'error' ? c.red : e.severity === 'warning' ? c.orange : c.textDim, marginRight: 4 }}>●</span>
                {e.message}
              </div>
            ))}
            {ercIssues.length > 10 && <div style={{ fontSize: 9, color: c.textDim, marginTop: 4, textAlign: 'center' }}>+{ercIssues.length - 10} more</div>}
          </div>
        )}

        {/* Editable properties panel */}
        {selectedInst && (
          <div style={{ position: 'absolute', bottom: 12, right: 12, background: 'rgba(6,8,13,0.94)', border: `1px solid ${c.border}`, borderRadius: 10, padding: '12px 14px', backdropFilter: 'blur(10px)', minWidth: 260, fontFamily: FONT_SANS }}>
            <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', marginBottom: 10 }}>
              <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
                <div style={{ fontSize: 11, fontWeight: 700, color: getCatColor(selectedInst.category) }}>◆ Properties</div>
                {selectedInst.category && (
                  <span style={{ fontSize: 9, fontWeight: 700, textTransform: 'uppercase', color: getCatColor(selectedInst.category), background: `${getCatColor(selectedInst.category)}1a`, border: `1px solid ${getCatColor(selectedInst.category)}44`, borderRadius: 4, padding: '1px 5px' }}>{selectedInst.category}</span>
                )}
              </div>
              <button onClick={() => { setSelected(null); }} title="Close (Esc)" style={{ background: 'transparent', border: 'none', color: c.textMuted, fontSize: 14, cursor: 'pointer', lineHeight: 1, padding: 2 }}>×</button>
            </div>
            <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 6, marginBottom: 6 }}>
              <div style={{ gridColumn: 'span 2' }}>
                <label style={{ fontSize: 9, color: c.textDim, display: 'block', marginBottom: 2, textTransform: 'uppercase', letterSpacing: 0.4 }}>Ref</label>
                <input
                  value={selectedInst.ref || ''}
                  onChange={(e) => updateInst(selectedInst.id, { ref: e.target.value })}
                  style={{ width: '100%', background: c.bg2, border: `1px solid ${c.border}`, borderRadius: 5, color: c.text, fontSize: 11, padding: '4px 7px', fontFamily: FONT_MONO, outline: 'none', boxSizing: 'border-box' }} />
              </div>
              <div>
                <label style={{ fontSize: 9, color: c.textDim, display: 'block', marginBottom: 2, textTransform: 'uppercase', letterSpacing: 0.4 }}>Value</label>
                <input
                  value={selectedInst.value || ''}
                  onChange={(e) => updateInst(selectedInst.id, { value: e.target.value })}
                  style={{ width: '100%', background: c.bg2, border: `1px solid ${c.border}`, borderRadius: 5, color: c.text, fontSize: 11, padding: '4px 7px', fontFamily: FONT_MONO, outline: 'none', boxSizing: 'border-box' }} />
              </div>
              <div>
                <label style={{ fontSize: 9, color: c.textDim, display: 'block', marginBottom: 2, textTransform: 'uppercase', letterSpacing: 0.4 }}>Part #</label>
                <input
                  value={selectedInst.partNumber || ''}
                  onChange={(e) => updateInst(selectedInst.id, { partNumber: e.target.value })}
                  style={{ width: '100%', background: c.bg2, border: `1px solid ${c.border}`, borderRadius: 5, color: c.text, fontSize: 11, padding: '4px 7px', fontFamily: FONT_MONO, outline: 'none', boxSizing: 'border-box' }} />
              </div>
            </div>
            {/* Position + rotation */}
            <div style={{ borderTop: `1px solid ${c.border}`, paddingTop: 8, marginBottom: 6 }}>
              <div style={{ fontSize: 9, color: c.textDim, textTransform: 'uppercase', letterSpacing: 0.4, marginBottom: 5 }}>Transform</div>
              <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr 1fr', gap: 6 }}>
                <div>
                  <label style={{ fontSize: 9, color: c.textDim, display: 'block', marginBottom: 2 }}>X</label>
                  <input
                    type="number"
                    value={Math.round(posOf(selectedInst).x)}
                    onChange={(e) => updateInst(selectedInst.id, { x: snap(Number(e.target.value) || 0) })}
                    style={{ width: '100%', background: c.bg2, border: `1px solid ${c.border}`, borderRadius: 5, color: c.text, fontSize: 11, padding: '4px 7px', fontFamily: FONT_MONO, outline: 'none', boxSizing: 'border-box' }} />
                </div>
                <div>
                  <label style={{ fontSize: 9, color: c.textDim, display: 'block', marginBottom: 2 }}>Y</label>
                  <input
                    type="number"
                    value={Math.round(posOf(selectedInst).y)}
                    onChange={(e) => updateInst(selectedInst.id, { y: snap(Number(e.target.value) || 0) })}
                    style={{ width: '100%', background: c.bg2, border: `1px solid ${c.border}`, borderRadius: 5, color: c.text, fontSize: 11, padding: '4px 7px', fontFamily: FONT_MONO, outline: 'none', boxSizing: 'border-box' }} />
                </div>
                <div>
                  <label style={{ fontSize: 9, color: c.textDim, display: 'block', marginBottom: 2 }}>Rot</label>
                  <select
                    value={selectedInst.rot}
                    onChange={(e) => updateInst(selectedInst.id, { rot: Number(e.target.value) as Rot })}
                    style={{ width: '100%', background: c.bg2, border: `1px solid ${c.border}`, borderRadius: 5, color: c.text, fontSize: 11, padding: '4px 7px', fontFamily: FONT_MONO, outline: 'none', boxSizing: 'border-box' }}
                  >
                    {[0, 90, 180, 270].map((r) => <option key={r} value={r}>{r}°</option>)}
                  </select>
                </div>
              </div>
              <div style={{ display: 'flex', gap: 4, marginTop: 6 }}>
                <button onClick={rotateSel} title="Rotate 90° (R)" style={{ flex: 1, padding: '4px', background: c.card2, border: `1px solid ${c.border}`, borderRadius: 5, color: c.text2, fontSize: 10, cursor: 'pointer', fontWeight: 600 }}>⟳ R</button>
                <button onClick={mirrorSel} title="Mirror (F)" style={{ flex: 1, padding: '4px', background: c.card2, border: `1px solid ${c.border}`, borderRadius: 5, color: c.text2, fontSize: 10, cursor: 'pointer', fontWeight: 600 }}>{selectedInst.mirror ? '⇌' : '⇋'} F</button>
                <button onClick={deleteSel} title="Delete (Del)" style={{ flex: 1, padding: '4px', background: c.redGlow, border: `1px solid ${c.red}44`, borderRadius: 5, color: c.red, fontSize: 10, cursor: 'pointer', fontWeight: 600 }}>🗑 Del</button>
              </div>
            </div>
            <div style={{ fontSize: 9, color: c.textDim, borderTop: `1px solid ${c.border}`, paddingTop: 6, display: 'flex', justifyContent: 'space-between' }}>
              <span>{symMap[selectedInst.id]?.pins.length || 0} pins</span>
              <span>{selectedInst.mirror ? 'mirrored' : 'normal'}</span>
            </div>
          </div>
        )}

        {/* Empty state */}
        {!hasResult && !loading && (
          <div style={{ position: 'absolute', inset: 0, display: 'flex', alignItems: 'center', justifyContent: 'center', pointerEvents: 'none', padding: 24 }}>
            <div style={{ textAlign: 'center', maxWidth: 560 }}>
              {/* Animated circuit SVG illustration */}
              <svg width="180" height="120" viewBox="0 0 180 120" style={{ margin: '0 auto 16px', opacity: 0.35 }}>
                <defs>
                  <linearGradient id="emptyGrad" x1="0%" y1="0%" x2="100%" y2="100%">
                    <stop offset="0%" stopColor={c.cyan} stopOpacity="0.6" />
                    <stop offset="100%" stopColor={c.purple} stopOpacity="0.4" />
                  </linearGradient>
                </defs>
                {/* chip */}
                <rect x="60" y="35" width="60" height="50" rx="4" fill="none" stroke="url(#emptyGrad)" strokeWidth="1.5" />
                <rect x="68" y="43" width="44" height="34" rx="2" fill={c.bg2} fillOpacity="0.5" stroke={c.border} strokeWidth="0.5" />
                {/* pins left */}
                {[0,1,2,3].map(i => <g key={`l${i}`}><line x1="60" y1={48 + i * 9} x2="44" y2={48 + i * 9} stroke={c.cyan} strokeWidth="1" strokeOpacity="0.6" /><circle cx="42" cy={48 + i * 9} r="2" fill={c.cyan} fillOpacity="0.5" /></g>)}
                {/* pins right */}
                {[0,1,2,3].map(i => <g key={`r${i}`}><line x1="120" y1={48 + i * 9} x2="136" y2={48 + i * 9} stroke={c.purple} strokeWidth="1" strokeOpacity="0.6" /><circle cx="138" cy={48 + i * 9} r="2" fill={c.purple} fillOpacity="0.5" /></g>)}
                {/* animated traces */}
                <path d="M 44 57 L 20 57 L 20 80 L 44 80" fill="none" stroke={c.green} strokeWidth="1" strokeOpacity="0.5" strokeDasharray="4 3">
                  <animate attributeName="stroke-dashoffset" values="0;-14" dur="2s" repeatCount="indefinite" />
                </path>
                <path d="M 136 48 L 160 48 L 160 20 L 136 20" fill="none" stroke={c.orange} strokeWidth="1" strokeOpacity="0.5" strokeDasharray="4 3">
                  <animate attributeName="stroke-dashoffset" values="0;-14" dur="2.5s" repeatCount="indefinite" />
                </path>
                <path d="M 136 66 L 150 66 L 150 95 L 130 95" fill="none" stroke={c.cyan} strokeWidth="1" strokeOpacity="0.5" strokeDasharray="4 3">
                  <animate attributeName="stroke-dashoffset" values="0;-14" dur="3s" repeatCount="indefinite" />
                </path>
                {/* animated dots */}
                <circle r="2.5" fill={c.cyan} fillOpacity="0.8">
                  <animateMotion dur="3s" repeatCount="indefinite" path="M 44 57 L 20 57 L 20 80 L 44 80" />
                </circle>
                <circle r="2" fill={c.green} fillOpacity="0.6">
                  <animateMotion dur="3s" repeatCount="indefinite" path="M 44 80 L 20 80 L 20 57 L 44 57" begin="1.5s" />
                </circle>
                {/* ground symbol */}
                <g transform="translate(90,100)">
                  <line x1="0" y1="0" x2="0" y2="-8" stroke={c.textMuted} strokeWidth="1" />
                  <line x1="-6" y1="-8" x2="6" y2="-8" stroke={c.textMuted} strokeWidth="1" />
                  <line x1="-4" y1="-11" x2="4" y2="-11" stroke={c.textMuted} strokeWidth="0.8" />
                  <line x1="-2" y1="-14" x2="2" y2="-14" stroke={c.textMuted} strokeWidth="0.6" />
                </g>
              </svg>
              <div style={{ color: c.text2, fontSize: 22, fontWeight: 700, marginBottom: 10, fontFamily: FONT_SANS, letterSpacing: 0.3 }}>Schematic Editor</div>
              <div style={{ color: c.textMuted, fontSize: 13, lineHeight: 1.7, marginBottom: 28, maxWidth: 460, marginLeft: 'auto', marginRight: 'auto' }}>
                Describe your circuit in the AI chat panel and click <span style={{ color: c.cyan, fontWeight: 600 }}>Generate</span>, or fetch a part and <span style={{ color: c.green, fontWeight: 600 }}>Add to Schematic</span>. Then move, rotate, wire and edit parts by hand.
              </div>
              <div style={{ display: 'inline-flex', gap: 8, flexWrap: 'wrap', justifyContent: 'center' }}>
                {[
                  { key: 'V', label: 'Select' },
                  { key: 'W', label: 'Wire' },
                  { key: 'R', label: 'Rotate' },
                  { key: 'F', label: 'Mirror' },
                  { key: 'L', label: 'Net Labels' },
                  { key: 'Del', label: 'Delete' },
                ].map((s) => (
                  <div key={s.key} style={{ display: 'flex', alignItems: 'center', gap: 6, background: c.bg2, border: `1px solid ${c.border}`, borderRadius: 8, padding: '6px 12px' }}>
                    <kbd style={{ background: 'linear-gradient(180deg, rgba(20,28,44,0.9), rgba(13,18,32,0.9))', border: `1px solid ${c.border2}`, borderBottom: `1px solid ${c.border}`, borderRadius: 4, padding: '1px 6px', fontSize: 10, fontWeight: 700, fontFamily: FONT_MONO, color: c.cyan, minWidth: 20, textAlign: 'center', boxShadow: '0 1px 2px rgba(0,0,0,0.3)' }}>{s.key}</kbd>
                    <span style={{ fontSize: 11, color: c.text2, fontWeight: 500 }}>{s.label}</span>
                  </div>
                ))}
              </div>
              <div style={{ marginTop: 20, fontSize: 10, color: c.textDim, opacity: 0.5 }}>
                💡 Tip: Use the chat panel on the right to describe your circuit in plain English
              </div>
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
