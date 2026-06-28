import { useState, useEffect, useCallback, useMemo, useRef, memo } from "react";
import { c, FONT_SANS, FONT_MONO } from "../../theme";

type WaveformPoint = { time: number; voltage: number; current: number };
type ProbeResult = {
  node: string;
  points: WaveformPoint[];
  min_v: number;
  max_v: number;
  rms_v: number;
  freq_hz: number;
  waveform_type: string;
};
type SimResult = {
  netlist: string;
  analysis_type: string;
  duration_s: number;
  time_step_s: number;
  probes: ProbeResult[];
  power_summary: Record<string, number>;
  warnings: string[];
};
type Props = {
  components: any[];
  connections: any[];
  loading?: boolean;
};

const PROBE_COLORS = [c.cyan, c.green, c.orange, c.purple, c.red, c.yellow, c.blue, "#ff69b4"];

function WaveformViewerInner({ components, connections, loading }: Props) {
  const [simResult, setSimResult] = useState<SimResult | null>(null);
  const [analysis, setAnalysis] = useState<"dc" | "transient" | "ac">("dc");
  const [error, setError] = useState("");
  const [visibleProbes, setVisibleProbes] = useState<Set<number>>(new Set());
  const [cursorPos, setCursorPos] = useState<{ x: number; probe: number } | null>(null);
  const [netlistOpen, setNetlistOpen] = useState(false);
  const svgRef = useRef<SVGSVGElement>(null);

  const PLOT = { w: 700, h: 280, pad: { t: 30, r: 20, b: 40, l: 60 } };

  const runSim = useCallback(async () => {
    if (!connections.length) return;
    try {
      const API = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";
      const resp = await fetch(`${API}/api/v5/robotics/simulate`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ components, connections, analysis }),
      });
      if (!resp.ok) throw new Error(`HTTP ${resp.status}`);
      const data = await resp.json();
      setSimResult(data.simulation);
      setVisibleProbes(new Set(data.simulation.probes.map((_: any, i: number) => i)));
      setError("");
    } catch (e: any) {
      setError(e.message || "Simulation failed");
    }
  }, [components, connections, analysis]);

  useEffect(() => {
    if (connections.length && !simResult && !loading) runSim();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [connections, loading, analysis]);

  const toggleProbe = useCallback((i: number) => {
    setVisibleProbes((prev) => {
      const next = new Set(prev);
      if (next.has(i)) next.delete(i);
      else next.add(i);
      return next;
    });
  }, []);

  // Compute plot bounds
  const bounds = useMemo(() => {
    if (!simResult) return { xMin: 0, xMax: 1, yMin: 0, yMax: 3.3 };
    let xMin = Infinity, xMax = -Infinity, yMin = Infinity, yMax = -Infinity;
    for (const probe of simResult.probes) {
      if (!visibleProbes.has(simResult.probes.indexOf(probe))) continue;
      for (const pt of probe.points) {
        if (analysis === "ac") {
          xMin = Math.min(xMin, Math.log10(Math.max(pt.time, 1)));
          xMax = Math.max(xMax, Math.log10(Math.max(pt.time, 1)));
        } else {
          xMin = Math.min(xMin, pt.time);
          xMax = Math.max(xMax, pt.time);
        }
        yMin = Math.min(yMin, pt.voltage);
        yMax = Math.max(yMax, pt.voltage);
      }
    }
    if (yMin === yMax) { yMin -= 1; yMax += 1; }
    const yPad = (yMax - yMin) * 0.1;
    return { xMin, xMax, yMin: yMin - yPad, yMax: yMax + yPad };
  }, [simResult, visibleProbes, analysis]);

  const mapToSvg = useCallback(
    (x: number, y: number) => {
      const { w, h, pad } = PLOT;
      const plotW = w - pad.l - pad.r;
      const plotH = h - pad.t - pad.b;
      const xNorm = bounds.xMax > bounds.xMin ? (x - bounds.xMin) / (bounds.xMax - bounds.xMin) : 0.5;
      const yNorm = bounds.yMax > bounds.yMin ? (y - bounds.yMin) / (bounds.yMax - bounds.yMin) : 0.5;
      return { x: pad.l + xNorm * plotW, y: pad.t + (1 - yNorm) * plotH };
    },
    [bounds]
  );

  const handleSvgMouse = useCallback(
    (e: React.MouseEvent<SVGSVGElement>) => {
      if (!simResult || !svgRef.current) { setCursorPos(null); return; }
      const rect = svgRef.current.getBoundingClientRect();
      const svgWidth = svgRef.current.clientWidth || 1;
      const mx = (e.clientX - rect.left) * (PLOT.w / svgWidth);
      const { w, pad } = PLOT;
      const plotW = w - pad.l - pad.r;
      const xFrac = Math.max(0, Math.min(1, (mx - pad.l) / plotW));

      // Find closest probe
      let closest = 0, closestDist = Infinity;
      simResult.probes.forEach((probe, i) => {
        if (!visibleProbes.has(i)) return;
        const idx = Math.round(xFrac * (probe.points.length - 1));
        const svgPt = mapToSvg(
          analysis === "ac" ? Math.log10(Math.max(probe.points[idx]?.time || 1, 1)) : probe.points[idx]?.time || 0,
          probe.points[idx]?.voltage || 0
        );
        const dist = Math.abs(svgPt.x - mx);
        if (dist < closestDist) { closestDist = dist; closest = i; }
      });
      setCursorPos({ x: xFrac, probe: closest });
    },
    [simResult, visibleProbes, analysis, mapToSvg]
  );

  if (loading) {
    return <div style={containerStyle}><div style={{ color: c.textMuted, fontSize: 14, textAlign: "center", padding: 40 }}>Running simulation...</div></div>;
  }

  if (error) {
    return <div style={containerStyle}><div style={{ color: c.red, fontSize: 14 }}>{error}</div></div>;
  }

  if (!simResult) {
    return (
      <div style={containerStyle}>
        <div style={{ color: c.textMuted, fontSize: 14, textAlign: "center", padding: 40 }}>
          {connections.length === 0
            ? "No circuit to simulate — generate a schematic first."
            : "Click Run Simulation to analyze the circuit."}
          {connections.length > 0 && (
            <button onClick={runSim} style={runBtnStyle}>▶ Run Simulation</button>
          )}
        </div>
      </div>
    );
  }

  const formatTime = (t: number) => {
    if (t < 1e-6) return `${(t * 1e9).toFixed(1)}ns`;
    if (t < 1e-3) return `${(t * 1e6).toFixed(1)}µs`;
    if (t < 1) return `${(t * 1e3).toFixed(1)}ms`;
    return `${t.toFixed(2)}s`;
  };

  const formatFreq = (f: number) => {
    if (f > 1e6) return `${(f / 1e6).toFixed(1)}MHz`;
    if (f > 1e3) return `${(f / 1e3).toFixed(1)}kHz`;
    return `${f.toFixed(0)}Hz`;
  };

  return (
    <div style={containerStyle}>
      {/* Header */}
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 12 }}>
        <h3 style={{ fontSize: 16, fontWeight: 700, color: "#fff", margin: 0 }}>📈 Waveform Viewer</h3>
        <div style={{ display: "flex", gap: 6 }}>
          {(["dc", "transient", "ac"] as const).map((a) => (
            <button key={a} onClick={() => { setAnalysis(a); setSimResult(null); }} style={{
              padding: "5px 12px", borderRadius: 6, border: `1px solid ${analysis === a ? c.cyan : c.border}`,
              background: analysis === a ? `${c.cyan}15` : c.bgCard, color: analysis === a ? c.cyan : c.textMuted,
              fontSize: 11, fontWeight: 600, cursor: "pointer", textTransform: "uppercase",
            }}>{a}</button>
          ))}
          <button onClick={runSim} style={runBtnStyle}>▶ Run</button>
        </div>
      </div>

      {/* Warnings */}
      {simResult.warnings.length > 0 && (
        <div style={{ background: `${c.orange}15`, border: `1px solid ${c.orange}40`, borderRadius: 8, padding: "8px 14px", marginBottom: 12 }}>
          {simResult.warnings.map((w, i) => <div key={i} style={{ fontSize: 12, color: c.orange }}>⚠ {w}</div>)}
        </div>
      )}

      {/* Waveform plot */}
      <div style={{ background: c.bg3, borderRadius: 8, border: `1px solid ${c.border}`, padding: 12, marginBottom: 12, overflow: "hidden" }}>
        <svg ref={svgRef} width={PLOT.w} height={PLOT.h} viewBox={`0 0 ${PLOT.w} ${PLOT.h}`} style={{ width: "100%", height: "auto" }}
          onMouseMove={handleSvgMouse} onMouseLeave={() => setCursorPos(null)}>

          {/* Grid */}
          {Array.from({ length: 6 }, (_, i) => {
            const y = PLOT.pad.t + (i / 5) * (PLOT.h - PLOT.pad.t - PLOT.pad.b);
            const val = bounds.yMax - (i / 5) * (bounds.yMax - bounds.yMin);
            return (
              <g key={i}>
                <line x1={PLOT.pad.l} y1={y} x2={PLOT.w - PLOT.pad.r} y2={y} stroke={c.border} strokeWidth={0.5} />
                <text x={PLOT.pad.l - 8} y={y + 4} textAnchor="end" fill={c.textDim} fontSize={9} fontFamily={FONT_MONO}>
                  {val.toFixed(2)}
                </text>
              </g>
            );
          })}
          {Array.from({ length: 8 }, (_, i) => {
            const x = PLOT.pad.l + (i / 7) * (PLOT.w - PLOT.pad.l - PLOT.pad.r);
            const val = bounds.xMin + (i / 7) * (bounds.xMax - bounds.xMin);
            return (
              <g key={i}>
                <line x1={x} y1={PLOT.pad.t} x2={x} y2={PLOT.h - PLOT.pad.b} stroke={c.border} strokeWidth={0.5} />
                <text x={x} y={PLOT.h - PLOT.pad.b + 14} textAnchor="middle" fill={c.textDim} fontSize={9} fontFamily={FONT_MONO}>
                  {analysis === "ac" ? `${(10 ** val).toFixed(0)}Hz` : formatTime(val)}
                </text>
              </g>
            );
          })}

          {/* Waveforms */}
          {simResult.probes.map((probe, pi) => {
            if (!visibleProbes.has(pi)) return null;
            if (probe.points.length === 0) return null;
            const color = PROBE_COLORS[pi % PROBE_COLORS.length];

            // Build path
            const pathParts = probe.points.map((pt, i) => {
              const xVal = analysis === "ac" ? Math.log10(Math.max(pt.time, 1)) : pt.time;
              const pt2 = mapToSvg(xVal, pt.voltage);
              return `${i === 0 ? "M" : "L"}${pt2.x.toFixed(2)},${pt2.y.toFixed(2)}`;
            });

            return (
              <g key={pi}>
                <path d={pathParts.join(" ")} fill="none" stroke={color} strokeWidth={1.5} opacity={0.9} />
                {/* Glow */}
                <path d={pathParts.join(" ")} fill="none" stroke={color} strokeWidth={3} opacity={0.15} />
              </g>
            );
          })}

          {/* Cursor line */}
          {cursorPos !== null && (
            <line
              x1={PLOT.pad.l + cursorPos.x * (PLOT.w - PLOT.pad.l - PLOT.pad.r)}
              y1={PLOT.pad.t}
              x2={PLOT.pad.l + cursorPos.x * (PLOT.w - PLOT.pad.l - PLOT.pad.r)}
              y2={PLOT.h - PLOT.pad.b}
              stroke={c.text2} strokeWidth={1} strokeDasharray="3 3" opacity={0.6}
            />
          )}

          {/* Axis labels */}
          <text x={PLOT.w / 2} y={PLOT.h - 4} textAnchor="middle" fill={c.textDim} fontSize={10}>
            {analysis === "ac" ? "Frequency (Hz)" : "Time"}
          </text>
          <text x={12} y={PLOT.h / 2} textAnchor="middle" fill={c.textDim} fontSize={10} transform={`rotate(-90, 12, ${PLOT.h / 2})`}>
            Voltage (V)
          </text>
        </svg>
      </div>

      {/* Probe legend */}
      <div style={{ display: "flex", flexWrap: "wrap", gap: 6, marginBottom: 12 }}>
        {simResult.probes.map((probe, i) => {
          const color = PROBE_COLORS[i % PROBE_COLORS.length];
          const active = visibleProbes.has(i);
          return (
            <button key={i} onClick={() => toggleProbe(i)} style={{
              display: "flex", alignItems: "center", gap: 6, padding: "4px 12px", borderRadius: 6,
              border: `1px solid ${active ? color : c.border}`, background: active ? `${color}15` : c.bgCard,
              opacity: active ? 1 : 0.5, cursor: "pointer", transition: "all 0.15s",
            }}>
              <span style={{ width: 8, height: 8, borderRadius: "50%", background: color, flexShrink: 0 }} />
              <span style={{ fontSize: 11, color: active ? "#fff" : c.textDim, fontFamily: FONT_MONO }}>{probe.node}</span>
            </button>
          );
        })}
      </div>

      {/* Probe stats table */}
      <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fill, minmax(180px, 1fr))", gap: 8, marginBottom: 12 }}>
        {simResult.probes.map((probe, i) => {
          const color = PROBE_COLORS[i % PROBE_COLORS.length];
          return (
            <div key={i} style={{ background: c.bgCard, border: `1px solid ${c.border}`, borderRadius: 8, padding: "8px 12px" }}>
              <div style={{ display: "flex", alignItems: "center", gap: 6, marginBottom: 4 }}>
                <span style={{ width: 8, height: 8, borderRadius: "50%", background: color }} />
                <span style={{ fontSize: 12, fontWeight: 600, color: "#fff", fontFamily: FONT_MONO }}>{probe.node}</span>
              </div>
              <StatRow label="Min" value={`${probe.min_v.toFixed(3)}V`} />
              <StatRow label="Max" value={`${probe.max_v.toFixed(3)}V`} />
              <StatRow label="RMS" value={`${probe.rms_v.toFixed(3)}V`} />
              {probe.freq_hz > 0 && <StatRow label="Freq" value={formatFreq(probe.freq_hz)} />}
              <StatRow label="Type" value={probe.waveform_type} />
            </div>
          );
        })}
      </div>

      {/* Power summary */}
      <div style={{ background: c.bgCard, border: `1px solid ${c.border}`, borderRadius: 8, padding: "12px 14px", marginBottom: 12 }}>
        <div style={{ fontSize: 11, fontWeight: 600, color: c.text2, marginBottom: 6, textTransform: "uppercase", letterSpacing: 1 }}>Power Summary</div>
        <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fill, minmax(140px, 1fr))", gap: 4 }}>
          {Object.entries(simResult.power_summary).map(([key, val]) => (
            <div key={key} style={{ display: "flex", justifyContent: "space-between", fontSize: 11, padding: "2px 0" }}>
              <span style={{ color: c.textDim }}>{key.replace(/_/g, " ")}</span>
              <span style={{ color: c.text2, fontFamily: FONT_MONO }}>{String(val)}</span>
            </div>
          ))}
        </div>
      </div>

      {/* Netlist */}
      <div>
        <button onClick={() => setNetlistOpen(!netlistOpen)} style={{
          padding: "6px 12px", borderRadius: 6, border: `1px solid ${c.border}`,
          background: c.bgCard, color: c.textMuted, fontSize: 11, cursor: "pointer", fontWeight: 600,
        }}>
          {netlistOpen ? "▾" : "▸"} SPICE Netlist ({simResult.netlist.split("\n").length} lines)
        </button>
        {netlistOpen && (
          <pre style={{
            marginTop: 8, padding: "12px 14px", borderRadius: 8, background: c.bg3,
            border: `1px solid ${c.border}`, fontSize: 11, fontFamily: FONT_MONO,
            color: c.text2, overflow: "auto", maxHeight: 200, whiteSpace: "pre-wrap",
          }}>{simResult.netlist}</pre>
        )}
      </div>
    </div>
  );
}

function StatRow({ label, value }: { label: string; value: string }) {
  return (
    <div style={{ display: "flex", justifyContent: "space-between", fontSize: 11, padding: "1px 0" }}>
      <span style={{ color: c.textDim }}>{label}</span>
      <span style={{ color: c.text2, fontFamily: FONT_MONO }}>{value}</span>
    </div>
  );
}

const containerStyle: React.CSSProperties = { padding: "16px 20px", height: "100%", overflow: "auto" };
const runBtnStyle: React.CSSProperties = {
  padding: "6px 16px", borderRadius: 6, border: "none",
  background: `linear-gradient(135deg, ${c.green}, ${c.cyan})`,
  color: "#fff", fontSize: 12, fontWeight: 600, cursor: "pointer",
};

export const WaveformViewer = memo(WaveformViewerInner);
