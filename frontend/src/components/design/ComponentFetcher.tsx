import { useState, useCallback, useEffect, useRef, useMemo } from "react";
import { c, FONT_SANS, FONT_MONO } from "../../theme";
import { refPrefix } from "./doc";
import { buildSymbol } from "./symbols";

const API_URL = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";

const CAT_COLOR: Record<string, string> = {
  mcu: c.cyan, regulator: c.red, sensor: c.green, imu: c.green,
  barometer: c.purple, gps: c.orange, radio: c.yellow, connector: c.text2,
  crystal: c.textMuted, capacitor: c.textMuted, resistor: c.textMuted,
  diode: c.textMuted, led: c.pink, esc: c.pink, motor_driver: c.pink,
  mosfet: c.orange, magnetometer: c.purple, ic: c.cyan, other: c.text2,
};
const catColor = (cat?: string) => CAT_COLOR[(cat || "").toLowerCase()] || c.text2;

const SOURCE_META: Record<string, { label: string; color: string }> = {
  cache: { label: "● Cached", color: c.green },
  ai: { label: "✦ AI Fetched", color: c.purple },
  online: { label: "🌐 Online", color: c.blue },
  alternative: { label: "⇄ Alternative", color: c.yellow },
  offline: { label: "○ Offline", color: c.orange },
  not_found: { label: "∅ Not Found", color: c.red },
};



interface Pinout { pin?: string; name?: string; type?: string }

interface FetchedComponent {
  part_number: string;
  manufacturer?: string;
  category?: string;
  package?: string;
  footprint?: string;
  value?: string;
  voltage_min?: number | null;
  voltage_max?: number | null;
  current_max?: number | null;
  datasheet_url?: string;
  description?: string;
  specs?: Record<string, any>;
  pinout?: Pinout[];
  alternatives?: string[];
  price?: number;
  found?: boolean;
  source?: string;
}

interface Props {
  open: boolean;
  onClose: () => void;
  onAdd?: (comp: any) => void;
}

const SUGGESTIONS = ["STM32F405RGT6", "ICM-42688-P", "NE555P", "ATMEGA328P-AU", "BMP280", "10k"];

// fetched pinout → distinct named pin labels (if the backend supplied them)
const pinNamesOf = (comp: FetchedComponent): string[] => {
  const po = comp.pinout?.length ? comp.pinout : (comp.specs?.pinout || []);
  return (po as Pinout[]).map((p) => p.name || p.pin).filter(Boolean).map(String);
};

// pin count implied by a package string, e.g. "LQFP-64"→64, "DIP8"→8, "0603"→2
const PASSIVE_PKG = /^(0201|0402|0603|0805|1206|1210|2010|2512|01005)$/;
const pkgPinCount = (pkg: string): number => {
  const p = pkg.toUpperCase().replace(/\s+/g, "");
  if (PASSIVE_PKG.test(p)) return 2;
  if (/^SOT-?23/.test(p)) return 3;
  const m = p.match(/-(\d+)/) || p.match(/(\d+)$/);
  return m ? parseInt(m[1], 10) : 0;
};

// Symbol pins: named pinout if available, else numbered pins derived from the
// package so ICs still render as a real multi-pin symbol (capped for sanity).
const symbolPinNames = (comp: FetchedComponent): string[] => {
  const named = pinNamesOf(comp);
  if (named.length) return named;
  let n = pkgPinCount(comp.footprint || comp.package || "");
  if (n < 2) return [];
  n = Math.min(n, 24);
  return Array.from({ length: n }, (_, i) => String(i + 1));
};

// fetched component → schematic component shape
const toSchematicComp = (comp: FetchedComponent) => ({
  part_number: comp.part_number,
  category: (comp.category || "other").toLowerCase(),
  role: comp.description || comp.manufacturer || "",
  quantity: 1,
  value: comp.value,
  pins: symbolPinNames(comp),
});

export default function ComponentFetcher({ open, onClose, onAdd }: Props) {
  const [mode, setMode] = useState<"single" | "batch">("single");
  const [query, setQuery] = useState("");
  const [force, setForce] = useState(false);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [comp, setComp] = useState<FetchedComponent | null>(null);
  const inputRef = useRef<HTMLInputElement>(null);
  const [recents, setRecents] = useState<string[]>([]);

  // batch state
  const [batchText, setBatchText] = useState("");
  const [batchLoading, setBatchLoading] = useState(false);
  const [batchError, setBatchError] = useState("");
  const [batchResults, setBatchResults] = useState<FetchedComponent[]>([]);

  useEffect(() => {
    if (open && mode === "single") setTimeout(() => inputRef.current?.focus(), 80);
  }, [open, mode]);

  const fetchPart = useCallback(async (partNumber: string) => {
    const pn = partNumber.trim();
    if (!pn) return;
    setLoading(true); setError(""); setComp(null);
    try {
      const res = await fetch(`${API_URL}/api/v2/components/${encodeURIComponent(pn)}/fetch${force ? "?force=true" : ""}`);
      const text = await res.text();
      let data: any;
      try { data = JSON.parse(text); } catch { throw new Error(`Server error: ${res.status}`); }
      if (!res.ok) throw new Error(data.detail || `Server error: ${res.status}`);
      if (!data.success || !data.component) throw new Error("No component data returned");
      setComp({ ...data.component, source: data.source || data.component.source });
      // Add to recents (dedup, max 8)
      setRecents((prev) => {
        const filtered = prev.filter((r) => r.toLowerCase() !== pn.toLowerCase());
        return [pn, ...filtered].slice(0, 8);
      });
    } catch (err: any) {
      setError(err.message || "Connection error");
    } finally {
      setLoading(false);
    }
  }, [force]);

  const fetchBatch = useCallback(async () => {
    const parts = batchText.split(/[\n,;]+/).map((s) => s.trim()).filter(Boolean).slice(0, 20);
    if (parts.length === 0) return;
    setBatchLoading(true); setBatchError(""); setBatchResults([]);
    try {
      const res = await fetch(`${API_URL}/api/v2/components/fetch${force ? "?force=true" : ""}`, {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ part_numbers: parts }),
      });
      const text = await res.text();
      let data: any;
      try { data = JSON.parse(text); } catch { throw new Error(`Server error: ${res.status}`); }
      if (!res.ok) throw new Error(data.detail || `Server error: ${res.status}`);
      setBatchResults(data.components || []);
    } catch (err: any) {
      setBatchError(err.message || "Connection error");
    } finally {
      setBatchLoading(false);
    }
  }, [batchText, force]);

  const pinout: Pinout[] = comp?.pinout?.length ? comp.pinout : (comp?.specs?.pinout || []);
  const alternatives: string[] = comp?.alternatives?.length ? comp.alternatives : (comp?.specs?.alternatives || []);
  const specEntries = Object.entries(comp?.specs || {}).filter(([k]) => k !== "pinout" && k !== "alternatives");

  const voltage = comp && (comp.voltage_min != null || comp.voltage_max != null)
    ? `${comp.voltage_min ?? "?"} – ${comp.voltage_max ?? "?"} V` : "—";
  const current = comp?.current_max != null ? `${comp.current_max} mA` : "—";
  const price = comp?.price != null && comp.price > 0 ? `$${comp.price.toFixed(2)}` : "—";
  const src = comp?.source ? SOURCE_META[comp.source] : null;

  const [onlineFetching, setOnlineFetching] = useState(false);
  const [onlineResult, setOnlineResult] = useState<FetchedComponent | null>(null);

  const tryOnlineFetch = useCallback(async (pn: string) => {
    setOnlineFetching(true);
    setOnlineResult(null);
    try {
      const res = await fetch(`${API_URL}/api/v2/components/${encodeURIComponent(pn)}/resolve`);
      const data = await res.json();
      if (data.component && data.component.found) {
        setOnlineResult(data.component);
      }
    } catch { /* ignore */ } finally {
      setOnlineFetching(false);
    }
  }, []);

  const addSingle = useCallback(() => {
    const target = onlineResult || comp;
    if (target && onAdd) onAdd(toSchematicComp(target));
  }, [comp, onlineResult, onAdd]);

  return (
    <>
      <style>{`
        @keyframes spin { from { transform: rotate(0deg); } to { transform: rotate(360deg); } }
        @keyframes pulse { 0%, 100% { opacity: 0.4; } 50% { opacity: 1; } }
      `}</style>
      <div onClick={onClose} style={{ position: "fixed", inset: 0, background: "rgba(0,0,0,0.55)", opacity: open ? 1 : 0, pointerEvents: open ? "auto" : "none", transition: "opacity 0.2s", zIndex: 90 }} />
      <div style={{ position: "fixed", top: 0, right: 0, height: "100vh", width: 460, maxWidth: "94vw", background: c.bg2, borderLeft: `1px solid ${c.border}`, boxShadow: "-12px 0 40px rgba(0,0,0,0.5)", transform: open ? "translateX(0)" : "translateX(100%)", transition: "transform 0.25s ease", zIndex: 91, display: "flex", flexDirection: "column", fontFamily: FONT_SANS, color: c.text }}>
        {/* Header */}
        <div style={{ padding: "16px 18px 0", borderBottom: `1px solid ${c.border}`, flexShrink: 0 }}>
          <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
            <span style={{ fontSize: 16 }}>🔍</span>
            <div style={{ flex: 1 }}>
              <div style={{ fontSize: 14, fontWeight: 700 }}>Component Fetcher <span style={{ fontSize: 9, fontWeight: 700, color: c.cyan, background: c.cyanGlow, border: `1px solid ${c.cyan}55`, borderRadius: 4, padding: "1px 5px", marginLeft: 4, verticalAlign: "middle" }}>PRO</span></div>
              <div style={{ fontSize: 11, color: c.textDim }}>AI part lookup · symbol preview · add to schematic</div>
            </div>
            <button onClick={onClose} aria-label="Close" style={{ background: "transparent", border: "none", color: c.textMuted, fontSize: 18, cursor: "pointer", lineHeight: 1 }}>×</button>
          </div>
          {/* mode tabs */}
          <div style={{ display: "flex", gap: 2, marginTop: 12 }}>
            {(["single", "batch"] as const).map((m) => (
              <button key={m} onClick={() => setMode(m)} style={{ padding: "8px 14px", background: "transparent", border: "none", borderBottom: mode === m ? `2px solid ${c.cyan}` : "2px solid transparent", color: mode === m ? c.cyan : c.textMuted, fontSize: 12, fontWeight: mode === m ? 700 : 500, cursor: "pointer", textTransform: "capitalize" }}>
                {m === "single" ? "🔎 Single" : "📚 Batch"}
              </button>
            ))}
            <label style={{ marginLeft: "auto", display: "flex", alignItems: "center", gap: 6, fontSize: 11, color: c.textMuted, cursor: "pointer", paddingBottom: 6 }}>
              <input type="checkbox" checked={force} onChange={(e) => setForce(e.target.checked)} style={{ accentColor: c.cyan }} /> Force re-fetch
            </label>
          </div>
        </div>

        {/* SINGLE MODE */}
        {mode === "single" && (
          <>
            <div style={{ padding: "14px 18px", borderBottom: `1px solid ${c.border}`, flexShrink: 0 }}>
              <div style={{ display: "flex", gap: 8 }}>
                <input ref={inputRef} value={query} onChange={(e) => setQuery(e.target.value)} onKeyDown={(e) => e.key === "Enter" && fetchPart(query)} placeholder="Part number  e.g. STM32F405RGT6"
                  style={{ flex: 1, background: c.bg3, border: `1px solid ${c.border2}`, borderRadius: 8, padding: "9px 12px", color: c.text, fontSize: 13, fontFamily: FONT_MONO, outline: "none" }} />
                <button onClick={() => fetchPart(query)} disabled={loading || !query.trim()}
                  style={{ padding: "0 16px", border: "none", borderRadius: 8, background: loading || !query.trim() ? c.border2 : `linear-gradient(135deg, ${c.cyan}, ${c.blue})`, color: "#fff", fontSize: 12.5, fontWeight: 600, cursor: loading || !query.trim() ? "default" : "pointer", whiteSpace: "nowrap" }}>{loading ? "…" : "Fetch"}</button>
              </div>
              <div style={{ display: "flex", flexWrap: "wrap", gap: 6, marginTop: 12 }}>
                {SUGGESTIONS.map((s) => (
                  <button key={s} onClick={() => { setQuery(s); fetchPart(s); }} style={{ background: c.bg3, border: `1px solid ${c.border2}`, borderRadius: 20, padding: "3px 10px", color: c.text2, fontSize: 10.5, fontFamily: FONT_MONO, cursor: "pointer" }}>{s}</button>
                ))}
              </div>
            </div>

            <div style={{ flex: 1, overflowY: "auto", padding: 18 }}>
              {loading && (
                <div style={{ display: "flex", flexDirection: "column", gap: 16, paddingTop: 20 }}>
                  {/* Skeleton header */}
                  <div style={{ display: "flex", alignItems: "center", gap: 12 }}>
                    <div style={{ width: 40, height: 40, borderRadius: 8, background: c.bg3, animation: "pulse 1.5s ease-in-out infinite" }} />
                    <div style={{ flex: 1, display: "flex", flexDirection: "column", gap: 6 }}>
                      <div style={{ height: 14, width: "60%", borderRadius: 4, background: c.bg3, animation: "pulse 1.5s ease-in-out infinite" }} />
                      <div style={{ height: 10, width: "40%", borderRadius: 4, background: c.bg3, animation: "pulse 1.5s ease-in-out infinite 0.2s" }} />
                    </div>
                  </div>
                  {/* Skeleton symbol preview */}
                  <div style={{ height: 120, borderRadius: 8, background: c.bg3, animation: "pulse 1.5s ease-in-out infinite 0.1s", display: "flex", alignItems: "center", justifyContent: "center" }}>
                    <svg width="80" height="60" viewBox="0 0 80 60" opacity="0.3">
                      <rect x="15" y="10" width="50" height="40" rx="3" fill="none" stroke={c.border} strokeWidth="1" />
                      {[0,1,2].map(i => <line key={i} x1="15" y1={20 + i * 10} x2="5" y2={20 + i * 10} stroke={c.border} strokeWidth="0.8" />)}
                      {[0,1,2].map(i => <line key={i} x1="65" y1={20 + i * 10} x2="75" y2={20 + i * 10} stroke={c.border} strokeWidth="0.8" />)}
                    </svg>
                  </div>
                  {/* Skeleton specs */}
                  {[0,1,2,3].map(i => (
                    <div key={i} style={{ display: "flex", gap: 12, animation: `pulse 1.5s ease-in-out infinite ${i * 0.15}s` }}>
                      <div style={{ height: 10, width: 80, borderRadius: 4, background: c.bg3 }} />
                      <div style={{ height: 10, flex: 1, borderRadius: 4, background: c.bg3 }} />
                    </div>
                  ))}
                  <div style={{ textAlign: "center", fontSize: 11, color: c.textDim, marginTop: 8 }}>
                    <span style={{ display: "inline-flex", alignItems: "center", gap: 6 }}>
                      <span style={{ width: 14, height: 14, border: `2px solid ${c.border2}`, borderTopColor: c.cyan, borderRadius: "50%", animation: "spin 0.8s linear infinite", display: "inline-block" }} />
                      Fetching {query}…
                    </span>
                  </div>
                </div>
              )}
              {!loading && error && <div style={{ background: c.redGlow, border: `1px solid ${c.red}`, borderRadius: 8, padding: "12px 14px", fontSize: 12.5, color: c.red }}>⚠ {error}</div>}
              {!loading && !error && !comp && (
                <div style={{ textAlign: "center", paddingTop: 70, color: c.textDim }}>
                  <div style={{ fontSize: 40, marginBottom: 12 }}>🔎</div>
                  <div style={{ fontSize: 13 }}>Search any part number for specs,<br />schematic symbol, pinout &amp; datasheet.</div>
                  {recents.length > 0 && (
                    <div style={{ marginTop: 18, display: "flex", flexWrap: "wrap", gap: 6, justifyContent: "center" }}>
                      <div style={{ width: "100%", fontSize: 10, fontWeight: 600, textTransform: "uppercase", letterSpacing: 0.5, color: c.textDim, marginBottom: 4 }}>Recent</div>
                      {recents.map((r) => (
                        <button key={r} onClick={() => { setQuery(r); fetchPart(r); }} style={{ background: c.bg3, border: `1px solid ${c.border2}`, borderRadius: 20, padding: "3px 10px", color: c.text2, fontSize: 10.5, fontFamily: FONT_MONO, cursor: "pointer", display: "inline-flex", alignItems: "center", gap: 4 }}>
                          <span style={{ color: c.textDim, fontSize: 9 }}>↺</span> {r}
                        </button>
                      ))}
                    </div>
                  )}
                </div>
              )}

              {!loading && !error && comp && (
                <div style={{ display: "flex", flexDirection: "column", gap: 16 }}>
                  {/* Title */}
                  <div>
                    <div style={{ display: "flex", alignItems: "center", gap: 8, flexWrap: "wrap" }}>
                      <span style={{ fontSize: 17, fontWeight: 800, fontFamily: FONT_MONO, color: c.text }}>{comp.part_number}</span>
                      {comp.category && <span style={{ fontSize: 10, fontWeight: 700, textTransform: "uppercase", color: catColor(comp.category), background: `${catColor(comp.category)}1a`, border: `1px solid ${catColor(comp.category)}55`, borderRadius: 5, padding: "2px 7px" }}>{comp.category}</span>}
                      {src && <span style={{ marginLeft: "auto", fontSize: 10, fontWeight: 600, color: src.color }}>{src.label}</span>}
                    </div>
                    {comp.manufacturer && <div style={{ fontSize: 12, color: c.textMuted, marginTop: 3 }}>{comp.manufacturer}</div>}
                    {comp.description && <div style={{ fontSize: 12.5, color: c.text2, marginTop: 8, lineHeight: 1.5 }}>{comp.description}</div>}
                  </div>

                  {/* Not Found: try online download */}
                  {comp.source === "not_found" && (
                    <div style={{ background: c.redGlow, border: `1px solid ${c.red}55`, borderRadius: 10, padding: "14px 16px" }}>
                      <div style={{ fontSize: 12.5, fontWeight: 600, color: c.red, marginBottom: 8 }}>⚠ Component not found in any local source</div>
                      <div style={{ fontSize: 11.5, color: c.textMuted, marginBottom: 10, lineHeight: 1.5 }}>
                        This part is not in our database, AI catalog, or offline cache. Try downloading it from online distributors.
                      </div>
                      <button
                        onClick={() => tryOnlineFetch(comp.part_number)}
                        disabled={onlineFetching}
                        style={{ display: "flex", alignItems: "center", justifyContent: "center", gap: 8, border: "none", borderRadius: 8, padding: "10px", background: `linear-gradient(135deg, ${c.blue}, ${c.cyan})`, color: "#fff", fontSize: 12.5, fontWeight: 700, cursor: onlineFetching ? "default" : "pointer", width: "100%" }}
                      >
                        {onlineFetching ? (
                          <><span style={{ width: 14, height: 14, border: "2px solid rgba(255,255,255,0.3)", borderTopColor: "#fff", borderRadius: "50%", animation: "spin 0.8s linear infinite", display: "inline-block" }} /> Downloading…</>
                        ) : (
                          <>🌐 Download from Online (Octopart / LCSC)</>
                        )}
                      </button>
                      {onlineResult && (
                        <div style={{ marginTop: 10, background: c.bg3, border: `1px solid ${c.green}55`, borderRadius: 8, padding: "10px 12px" }}>
                          <div style={{ fontSize: 11, fontWeight: 700, color: c.green, marginBottom: 4 }}>✓ Found: {onlineResult.part_number}</div>
                          <div style={{ fontSize: 11, color: c.text2, lineHeight: 1.4 }}>{onlineResult.description || "—"}</div>
                          {onlineResult.manufacturer && <div style={{ fontSize: 10.5, color: c.textMuted, marginTop: 3 }}>by {onlineResult.manufacturer}</div>}
                          {onAdd && (
                            <button onClick={() => onAdd(toSchematicComp(onlineResult))} style={{ marginTop: 8, padding: "6px 14px", border: `1px solid ${c.green}55`, borderRadius: 6, background: c.greenGlow, color: c.green, fontSize: 11.5, fontWeight: 700, cursor: "pointer" }}>
                              ＋ Add {onlineResult.part_number} to Schematic
                            </button>
                          )}
                        </div>
                      )}
                    </div>
                  )}

                  {/* Alternative suggestion (when source is "alternative") */}
                  {comp.source === "alternative" && alternatives.length > 0 && (
                    <div style={{ background: `${c.yellow}10`, border: `1px solid ${c.yellow}55`, borderRadius: 10, padding: "14px 16px" }}>
                      <div style={{ fontSize: 12, fontWeight: 600, color: c.yellow, marginBottom: 8 }}>⇄ Showing best alternative — original part not available</div>
                      <div style={{ display: "flex", flexWrap: "wrap", gap: 6, marginTop: 6 }}>
                        {alternatives.slice(0, 5).map((a) => (
                          <button key={a} onClick={() => { setQuery(a); fetchPart(a); }} style={{ background: c.purpleGlow, border: `1px solid ${c.purple}55`, borderRadius: 6, padding: "4px 10px", color: c.purple, fontSize: 11, fontFamily: FONT_MONO, cursor: "pointer" }}>{a} ↗</button>
                        ))}
                      </div>
                    </div>
                  )}

                  {/* Schematic symbol preview */}
                  <Section title="Schematic Symbol">
                    <div style={{ background: `radial-gradient(circle at 50% 45%, rgba(0,210,255,0.04), transparent 70%), ${c.bg}`, border: `1px solid ${c.border2}`, borderRadius: 10, padding: 10 }}>
                      <SymbolPreview comp={comp} />
                    </div>
                  </Section>

                  {/* Add to schematic */}
                  {onAdd && (
                    <button onClick={addSingle} style={{ display: "flex", alignItems: "center", justifyContent: "center", gap: 8, border: "none", borderRadius: 8, padding: "11px", background: `linear-gradient(135deg, ${c.green}, ${c.cyan})`, color: "#04121a", fontSize: 13, fontWeight: 700, cursor: "pointer" }}>
                      ＋ Add to Schematic
                    </button>
                  )}

                  {/* Key spec grid */}
                  <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 8 }}>
                    {[["Voltage", voltage], ["Max Current", current], ["Package", comp.package || "—"], ["Footprint", comp.footprint || "—"], ["Est. Price", price], ["Category", comp.category || "—"]].map(([label, val]) => (
                      <div key={label as string} style={{ background: c.bg3, border: `1px solid ${c.border2}`, borderRadius: 8, padding: "8px 10px" }}>
                        <div style={{ fontSize: 9.5, textTransform: "uppercase", letterSpacing: 0.5, color: c.textDim }}>{label}</div>
                        <div style={{ fontSize: 12.5, fontWeight: 600, color: c.text, marginTop: 2, fontFamily: FONT_MONO }}>{val}</div>
                      </div>
                    ))}
                  </div>

                  {comp.datasheet_url && (
                    <a href={comp.datasheet_url} target="_blank" rel="noopener noreferrer" style={{ display: "flex", alignItems: "center", justifyContent: "center", gap: 8, textDecoration: "none", background: c.blueGlow, border: `1px solid ${c.blue}55`, borderRadius: 8, padding: "9px", color: c.blue, fontSize: 12.5, fontWeight: 600 }}>📄 Open Datasheet</a>
                  )}

                  {specEntries.length > 0 && (
                    <Section title="Specifications">
                      <div style={{ border: `1px solid ${c.border2}`, borderRadius: 8, overflow: "hidden" }}>
                        {specEntries.map(([k, v], i) => (
                          <div key={k} style={{ display: "flex", fontSize: 12, background: i % 2 ? c.bg3 : "transparent" }}>
                            <div style={{ flex: "0 0 42%", padding: "7px 10px", color: c.textMuted, textTransform: "capitalize" }}>{k.replace(/_/g, " ")}</div>
                            <div style={{ flex: 1, padding: "7px 10px", color: c.text, fontFamily: FONT_MONO, wordBreak: "break-word" }}>{typeof v === "object" ? JSON.stringify(v) : String(v)}</div>
                          </div>
                        ))}
                      </div>
                    </Section>
                  )}

                  {pinout.length > 0 && (
                    <Section title={`Pinout (${pinout.length})`}>
                      <div style={{ border: `1px solid ${c.border2}`, borderRadius: 8, overflow: "hidden" }}>
                        {pinout.map((p, i) => (
                          <div key={i} style={{ display: "flex", fontSize: 11.5, background: i % 2 ? c.bg3 : "transparent" }}>
                            <div style={{ flex: "0 0 50px", padding: "6px 10px", color: c.cyan, fontFamily: FONT_MONO, fontWeight: 600 }}>{p.pin ?? i + 1}</div>
                            <div style={{ flex: 1, padding: "6px 10px", color: c.text, fontFamily: FONT_MONO }}>{p.name || "—"}</div>
                            {p.type && <div style={{ flex: "0 0 70px", padding: "6px 10px", color: c.textMuted, fontSize: 10.5 }}>{p.type}</div>}
                          </div>
                        ))}
                      </div>
                    </Section>
                  )}

                  {alternatives.length > 0 && (
                    <Section title="Alternatives">
                      <div style={{ display: "flex", flexWrap: "wrap", gap: 6 }}>
                        {alternatives.map((a) => (
                          <button key={a} onClick={() => { setQuery(a); fetchPart(a); }} style={{ background: c.purpleGlow, border: `1px solid ${c.purple}55`, borderRadius: 6, padding: "4px 10px", color: c.purple, fontSize: 11, fontFamily: FONT_MONO, cursor: "pointer" }}>{a} ↗</button>
                        ))}
                      </div>
                    </Section>
                  )}
                </div>
              )}
            </div>
          </>
        )}

        {/* BATCH MODE */}
        {mode === "batch" && (
          <>
            <div style={{ padding: "14px 18px", borderBottom: `1px solid ${c.border}`, flexShrink: 0 }}>
              <textarea value={batchText} onChange={(e) => setBatchText(e.target.value)} onKeyDown={(e) => { if (e.key === 'Enter' && (e.ctrlKey || e.metaKey)) { e.preventDefault(); fetchBatch(); } }} placeholder={"Paste part numbers — one per line or comma-separated\nSTM32F405RGT6\nBMP280, NEO-M8N\n10k, 100nF"}
                style={{ width: "100%", minHeight: 90, resize: "vertical", background: c.bg3, border: `1px solid ${c.border2}`, borderRadius: 8, padding: "9px 12px", color: c.text, fontSize: 12.5, fontFamily: FONT_MONO, outline: "none", lineHeight: 1.5 }} />
              <div style={{ display: "flex", alignItems: "center", gap: 10, marginTop: 10 }}>
                <button onClick={fetchBatch} disabled={batchLoading || !batchText.trim()} style={{ padding: "8px 18px", border: "none", borderRadius: 8, background: batchLoading || !batchText.trim() ? c.border2 : `linear-gradient(135deg, ${c.cyan}, ${c.blue})`, color: "#fff", fontSize: 12.5, fontWeight: 600, cursor: batchLoading || !batchText.trim() ? "default" : "pointer" }}>{batchLoading ? "Fetching…" : "Fetch All"}</button>
                <span style={{ fontSize: 10.5, color: c.textDim }}>up to 20 parts · Ctrl+Enter to fetch</span>
                {batchResults.length > 0 && onAdd && (
                  <button onClick={() => batchResults.forEach((b) => b.found !== false && onAdd(toSchematicComp(b)))} style={{ marginLeft: "auto", padding: "8px 14px", border: `1px solid ${c.green}55`, borderRadius: 8, background: c.greenGlow, color: c.green, fontSize: 12, fontWeight: 700, cursor: "pointer" }}>＋ Add all</button>
                )}
              </div>
            </div>

            <div style={{ flex: 1, overflowY: "auto", padding: 18 }}>
              {batchLoading && (
                <div style={{ display: "flex", flexDirection: "column", alignItems: "center", gap: 12, paddingTop: 50, color: c.textMuted }}>
                  <div style={{ width: 28, height: 28, border: `3px solid ${c.border2}`, borderTopColor: c.cyan, borderRadius: "50%", animation: "spin 0.8s linear infinite" }} />
                  <span style={{ fontSize: 12 }}>Fetching parts…</span>
                </div>
              )}
              {!batchLoading && batchError && <div style={{ background: c.redGlow, border: `1px solid ${c.red}`, borderRadius: 8, padding: "12px 14px", fontSize: 12.5, color: c.red }}>⚠ {batchError}</div>}
              {!batchLoading && !batchError && batchResults.length === 0 && (
                <div style={{ textAlign: "center", paddingTop: 60, color: c.textDim }}>
                  <div style={{ fontSize: 40, marginBottom: 12 }}>📚</div>
                  <div style={{ fontSize: 13 }}>Paste a list of parts to enrich<br />and bulk-add to your schematic.</div>
                </div>
              )}
              {!batchLoading && batchResults.length > 0 && (
                <div style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
                  <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
                    <span style={{ fontSize: 11, color: c.textMuted }}>{batchResults.length} result{batchResults.length > 1 ? 's' : ''}</span>
                    <span style={{ fontSize: 10, color: c.green }}>✓ {batchResults.filter((b) => b.found !== false).length} found</span>
                    {batchResults.some((b) => b.found === false) && (
                      <span style={{ fontSize: 10, color: c.red }}>✗ {batchResults.filter((b) => b.found === false).length} missing</span>
                    )}
                  </div>
                  {batchResults.map((b, i) => {
                    const bsrc = b.source ? SOURCE_META[b.source] : null;
                    const found = b.found !== false;
                    return (
                      <div key={`${b.part_number}-${i}`} style={{ border: `1px solid ${c.border2}`, borderRadius: 10, padding: "11px 13px", background: c.bg3, opacity: found ? 1 : 0.6 }}>
                        <div style={{ display: "flex", alignItems: "center", gap: 8, flexWrap: "wrap" }}>
                          <span style={{ fontSize: 13.5, fontWeight: 700, fontFamily: FONT_MONO }}>{b.part_number}</span>
                          {b.category && <span style={{ fontSize: 9, fontWeight: 700, textTransform: "uppercase", color: catColor(b.category), background: `${catColor(b.category)}1a`, border: `1px solid ${catColor(b.category)}44`, borderRadius: 4, padding: "1px 6px" }}>{b.category}</span>}
                          {bsrc && <span style={{ fontSize: 9.5, color: bsrc.color }}>{bsrc.label}</span>}
                          {onAdd && found && (
                            <button onClick={() => onAdd(toSchematicComp(b))} style={{ marginLeft: "auto", padding: "4px 10px", border: `1px solid ${c.green}55`, borderRadius: 6, background: c.greenGlow, color: c.green, fontSize: 11, fontWeight: 700, cursor: "pointer" }}>＋ Add</button>
                          )}
                        </div>
                        {b.description && <div style={{ fontSize: 11.5, color: c.textMuted, marginTop: 5, lineHeight: 1.45 }}>{b.description}</div>}
                        <div style={{ display: "flex", flexWrap: "wrap", gap: 12, marginTop: 7, fontSize: 10.5, color: c.textDim, fontFamily: FONT_MONO }}>
                          {b.package && <span>📦 {b.package}</span>}
                          {(b.voltage_min != null || b.voltage_max != null) && <span>⚡ {b.voltage_min ?? "?"}–{b.voltage_max ?? "?"}V</span>}
                          {b.manufacturer && <span>🏭 {b.manufacturer}</span>}
                          {b.datasheet_url && <a href={b.datasheet_url} target="_blank" rel="noopener noreferrer" style={{ color: c.blue, textDecoration: "none" }}>📄 datasheet</a>}
                        </div>
                      </div>
                    );
                  })}
                </div>
              )}
            </div>
          </>
        )}
      </div>
    </>
  );
}

// ── Live schematic-symbol preview (reuses the schematic symbol engine) ──
function SymbolPreview({ comp }: { comp: FetchedComponent }) {
  const { body, w, h } = useMemo(() => {
    const cat = (comp.category || "other").toLowerCase();
    const pins = symbolPinNames(comp);
    const sym = buildSymbol({
      ref: `${refPrefix(cat)}1`,
      partNumber: comp.part_number,
      category: cat,
      value: comp.value || comp.part_number,
      pinNames: pins,
    });
    return { body: sym.body, w: sym.w, h: sym.h };
  }, [comp]);

  const padX = 52, padY = 46;
  return (
    <svg viewBox={`${-padX} ${-padY} ${w + padX * 2} ${h + padY * 2}`} style={{ width: "100%", height: "auto", maxHeight: 220, display: "block" }} preserveAspectRatio="xMidYMid meet">
      <defs>
        <filter id="glow"><feGaussianBlur stdDeviation="2.5" result="g" /><feMerge><feMergeNode in="g" /><feMergeNode in="SourceGraphic" /></feMerge></filter>
        <filter id="glow-sm"><feGaussianBlur stdDeviation="1.2" result="g" /><feMerge><feMergeNode in="g" /><feMergeNode in="SourceGraphic" /></feMerge></filter>
      </defs>
      {body}
    </svg>
  );
}

function Section({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <div>
      <div style={{ fontSize: 10.5, fontWeight: 700, textTransform: "uppercase", letterSpacing: 0.6, color: c.textDim, marginBottom: 8 }}>{title}</div>
      {children}
    </div>
  );
}
