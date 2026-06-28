import { useState, useEffect, useMemo, useCallback, memo } from "react";
import { c, FONT_SANS, FONT_MONO } from "../../theme";

type Wire = {
  from_component: string;
  from_pin: string;
  to_component: string;
  to_pin: string;
  net_name: string;
  wire_type: string;
  color_hex: string;
  color_name: string;
  gauge_awg: number;
  current_a: number;
  connector_from: string;
  connector_to: string;
  length_mm: number;
};

type Connector = {
  connector_id: string;
  name: string;
  pins: number;
  current_a: number;
  voltage_v: number;
  use: string;
  confidence: number;
};

type HarnessData = {
  wires: Wire[];
  connectors: Connector[];
  color_legend: Record<string, { hex: string; name: string; label: string }>;
  summary: {
    total_wires: number;
    wire_types: Record<string, number>;
    total_length_mm: number;
    total_length_cm: number;
    connectors_used: number;
    max_gauge_awg: number;
    min_gauge_awg: number;
  };
  warnings: string[];
};

type Props = {
  components: any[];
  connections: any[];
  systemDesign?: any;
  loading?: boolean;
};

const WIRE_TYPE_ORDER = ["power", "ground", "spi", "i2c", "uart", "usb", "pwm", "analog", "signal"];

function WiringHarnessViewInner({ components, connections, systemDesign, loading }: Props) {
  const [harness, setHarness] = useState<HarnessData | null>(null);
  const [error, setError] = useState("");
  const [selectedWire, setSelectedWire] = useState<string | null>(null);
  const [filterType, setFilterType] = useState<string>("all");
  const [showConnectors, setShowConnectors] = useState(false);
  const [showLegend, setShowLegend] = useState(true);

  const generate = useCallback(async () => {
    if (!connections.length) return;
    try {
      const API = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";
      const resp = await fetch(`${API}/api/v5/robotics/wiring`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ components, connections, system_design: systemDesign || {} }),
      });
      if (!resp.ok) throw new Error(`HTTP ${resp.status}`);
      const data = await resp.json();
      setHarness(data.harness);
    } catch (e: any) {
      setError(e.message || "Failed to generate wiring harness");
    }
  }, [components, connections, systemDesign]);

  useEffect(() => {
    if (connections.length && !harness && !loading) generate();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [connections, loading]);

  const selectedWireData = useMemo(() => {
    if (!harness || !selectedWire) return null;
    return harness.wires.find(w =>
      `${w.from_component}.${w.from_pin}-${w.to_component}.${w.to_pin}` === selectedWire
    ) || null;
  }, [harness, selectedWire]);

  const filteredWires = useMemo(() => {
    if (!harness) return [];
    if (filterType === "all") return harness.wires;
    return harness.wires.filter((w) => w.wire_type === filterType);
  }, [harness, filterType]);

  const typeCounts = useMemo(() => {
    if (!harness) return {};
    return harness.summary.wire_types;
  }, [harness]);

  if (loading) {
    return (
      <div style={containerStyle}>
        <div style={loadingStyle}>Generating wiring harness...</div>
      </div>
    );
  }

  if (error) {
    return (
      <div style={containerStyle}>
        <div style={{ color: c.red, fontSize: 14 }}>{error}</div>
      </div>
    );
  }

  if (!harness) {
    return (
      <div style={containerStyle}>
        <div style={{ color: c.textMuted, fontSize: 14, textAlign: "center", padding: 40 }}>
          {connections.length === 0
            ? "No connections available — generate a schematic first."
            : "Click Generate to create wiring harness."}
          {connections.length > 0 && (
            <button onClick={generate} style={genBtnStyle}>Generate Wiring Harness</button>
          )}
        </div>
      </div>
    );
  }

  return (
    <div style={containerStyle}>
      {/* Header + summary */}
      <div style={headerStyle}>
        <div style={{ flex: 1 }}>
          <h3 style={{ margin: 0, fontSize: 16, fontWeight: 700, color: "#fff" }}>
            ⚡ Wiring Harness
          </h3>
          <p style={{ margin: "4px 0 0", fontSize: 12, color: c.textMuted }}>
            {harness.summary.total_wires} wires · {harness.summary.total_length_cm}cm total · {harness.connectors.length} connectors
          </p>
        </div>
        <div style={{ display: "flex", gap: 8 }}>
          <button onClick={() => setShowLegend(!showLegend)} style={toggleBtnStyle}>
            {showLegend ? "▾" : "▸"} Legend
          </button>
          <button onClick={() => setShowConnectors(!showConnectors)} style={toggleBtnStyle}>
            {showConnectors ? "▾" : "▸"} Connectors
          </button>
        </div>
      </div>

      {/* Warnings */}
      {harness.warnings.length > 0 && (
        <div style={{ background: `${c.orange}15`, border: `1px solid ${c.orange}40`, borderRadius: 8, padding: "10px 14px", marginBottom: 12 }}>
          {harness.warnings.map((w, i) => (
            <div key={i} style={{ fontSize: 12, color: c.orange, lineHeight: 1.5 }}>⚠ {w}</div>
          ))}
        </div>
      )}

      {/* Color Legend */}
      {showLegend && (
        <div style={legendContainerStyle}>
          <div style={{ fontSize: 11, fontWeight: 600, color: c.text2, marginBottom: 6, textTransform: "uppercase", letterSpacing: 1 }}>Wire Colors</div>
          <div style={{ display: "flex", flexWrap: "wrap", gap: 8 }}>
            {Object.entries(harness.color_legend).map(([key, val]) => (
              <div key={key} style={{ display: "flex", alignItems: "center", gap: 6, fontSize: 12 }}>
                <span style={{
                  width: 14, height: 14, borderRadius: 3,
                  background: val.hex, border: "1px solid rgba(255,255,255,0.2)",
                  display: "inline-block", flexShrink: 0,
                }} />
                <span style={{ color: c.text2 }}>{val.label}</span>
                {typeCounts[key] != null && (
                  <span style={{ color: c.textDim, fontSize: 11 }}>({typeCounts[key]})</span>
                )}
              </div>
            ))}
          </div>
        </div>
      )}

      {/* Connector suggestions */}
      {showConnectors && harness.connectors.length > 0 && (
        <div style={connectorContainerStyle}>
          <div style={{ fontSize: 11, fontWeight: 600, color: c.text2, marginBottom: 8, textTransform: "uppercase", letterSpacing: 1 }}>Suggested Connectors</div>
          {harness.connectors.map((conn, i) => (
            <div key={i} style={connectorRowStyle}>
              <span style={{ fontWeight: 600, color: c.cyan, fontSize: 13 }}>{conn.name}</span>
              <span style={{ color: c.textMuted, fontSize: 12 }}>{conn.pins}pin · {conn.current_a}A max</span>
              <span style={{ color: c.textDim, fontSize: 11, marginLeft: "auto" }}>{conn.use}</span>
            </div>
          ))}
        </div>
      )}

      {/* Filter chips */}
      <div style={{ display: "flex", gap: 6, flexWrap: "wrap", marginBottom: 12 }}>
        <FilterChip label="All" count={harness.wires.length} active={filterType === "all"} onClick={() => setFilterType("all")} />
        {WIRE_TYPE_ORDER.filter((t) => typeCounts[t]).map((t) => (
          <FilterChip key={t} label={t} count={typeCounts[t]} active={filterType === t} onClick={() => setFilterType(t)}
            color={harness.color_legend[t]?.hex || c.textDim} />
        ))}
      </div>

      {/* Wire list */}
      <div style={{ display: "flex", flexDirection: "column", gap: 2 }}>
        {filteredWires.map((wire, i) => {
          const wireKey = `${wire.from_component}.${wire.from_pin}-${wire.to_component}.${wire.to_pin}`;
          const sel = selectedWire === wireKey;
          return (
          <div key={wireKey} onClick={() => setSelectedWire(sel ? null : wireKey)}
            style={{
              display: "flex", alignItems: "center", gap: 10, padding: "8px 12px",
              borderRadius: 8, cursor: "pointer",
              background: sel ? `${c.cyan}10` : i % 2 ? `${c.bg3}80` : "transparent",
              border: `1px solid ${sel ? `${c.cyan}40` : "transparent"}`,
              transition: "all 0.15s",
            }}>
            {/* Color dot */}
            <span style={{
              width: 10, height: 10, borderRadius: "50%", flexShrink: 0,
              background: wire.color_hex, border: "1px solid rgba(255,255,255,0.25)",
            }} />
            {/* From → To */}
            <div style={{ flex: 1, minWidth: 0 }}>
              <div style={{ fontSize: 13, color: "#fff", fontWeight: 500, fontFamily: FONT_MONO, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>
                {wire.from_component}.{wire.from_pin} → {wire.to_component}.{wire.to_pin}
              </div>
              {wire.net_name && (
                <div style={{ fontSize: 11, color: wire.color_hex, fontFamily: FONT_MONO, marginTop: 2 }}>
                  {wire.net_name}
                </div>
              )}
            </div>
            {/* Gauge + type badge */}
            <span style={{ fontSize: 11, color: c.textMuted, fontFamily: FONT_MONO }}>{wire.gauge_awg}AWG</span>
            <span style={{
              fontSize: 10, fontWeight: 600, padding: "2px 8px", borderRadius: 6,
              background: `${wire.color_hex}20`, color: wire.color_hex,
              textTransform: "uppercase",
            }}>{wire.wire_type}</span>
          </div>
          );
        })}
      </div>

      {/* Selected wire detail */}
      {selectedWireData && (
        <div style={detailPanelStyle}>
          <div style={{ fontSize: 11, fontWeight: 600, color: c.cyan, marginBottom: 8, textTransform: "uppercase", letterSpacing: 1 }}>Wire Detail</div>
          {Object.entries(selectedWireData).map(([key, val]) => (
            <div key={key} style={{ display: "flex", justifyContent: "space-between", padding: "3px 0", borderBottom: `1px solid ${c.border}` }}>
              <span style={{ fontSize: 12, color: c.textMuted }}>{key}</span>
              <span style={{ fontSize: 12, color: "#fff", fontFamily: FONT_MONO }}>{String(val)}</span>
            </div>
          ))}
        </div>
      )}

      {/* Gauge reference */}
      <div style={{ marginTop: 16, padding: "12px 14px", borderRadius: 8, background: c.bgCard, border: `1px solid ${c.border}` }}>
        <div style={{ fontSize: 11, fontWeight: 600, color: c.text2, marginBottom: 6 }}>Wire Gauge Reference</div>
        <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fill, minmax(160px, 1fr))", gap: 4 }}>
          {[
            { awg: 30, a: "0.5A", use: "Signal" },
            { awg: 26, a: "1A", use: "I2C/UART" },
            { awg: 22, a: "2A", use: "Power" },
            { awg: 18, a: "5A", use: "Motor" },
            { awg: 14, a: "12A", use: "Battery" },
            { awg: 12, a: "18A", use: "Main Lead" },
          ].map((g) => (
            <div key={g.awg} style={{ fontSize: 11, color: c.textDim, fontFamily: FONT_MONO }}>
              {g.awg}AWG ({g.a}) — {g.use}
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}

// Sub-components
function FilterChip({ label, count, active, onClick, color }: { label: string; count: number; active: boolean; onClick: () => void; color?: string }) {
  return (
    <button onClick={onClick} style={{
      padding: "4px 12px", borderRadius: 8, border: `1px solid ${active ? (color || c.cyan) : c.border}`,
      background: active ? `${color || c.cyan}15` : c.bgCard, color: active ? (color || c.cyan) : c.textMuted,
      fontSize: 12, fontWeight: 600, cursor: "pointer", transition: "all 0.15s",
      display: "flex", alignItems: "center", gap: 4,
    }}>
      {color && <span style={{ width: 6, height: 6, borderRadius: "50%", background: color, display: "inline-block" }} />}
      {label}
      <span style={{ fontSize: 10, color: c.textDim }}>({count})</span>
    </button>
  );
}

// Styles
const containerStyle: React.CSSProperties = { padding: "16px 20px", height: "100%", overflow: "auto" };
const loadingStyle: React.CSSProperties = { color: c.textMuted, fontSize: 14, textAlign: "center", padding: 40 };
const headerStyle: React.CSSProperties = { display: "flex", alignItems: "flex-start", marginBottom: 16 };
const genBtnStyle: React.CSSProperties = {
  display: "block", margin: "12px auto 0", padding: "8px 20px", borderRadius: 8,
  border: "none", background: `linear-gradient(135deg, ${c.cyan}, ${c.blue})`,
  color: "#fff", fontSize: 13, fontWeight: 600, cursor: "pointer",
};
const toggleBtnStyle: React.CSSProperties = {
  padding: "4px 10px", borderRadius: 6, border: `1px solid ${c.border}`,
  background: c.bgCard, color: c.textMuted, fontSize: 11, cursor: "pointer",
};
const legendContainerStyle: React.CSSProperties = {
  padding: "12px 14px", borderRadius: 8, background: c.bgCard, border: `1px solid ${c.border}`,
  marginBottom: 12,
};
const connectorContainerStyle: React.CSSProperties = {
  padding: "12px 14px", borderRadius: 8, background: c.bgCard, border: `1px solid ${c.border}`,
  marginBottom: 12,
};
const connectorRowStyle: React.CSSProperties = {
  display: "flex", alignItems: "center", gap: 10, padding: "6px 0",
  borderBottom: `1px solid ${c.border}`,
};
const detailPanelStyle: React.CSSProperties = {
  marginTop: 12, padding: "12px 14px", borderRadius: 8,
  background: `${c.cyan}08`, border: `1px solid ${c.cyan}30`,
};

export const WiringHarnessView = memo(WiringHarnessViewInner);
