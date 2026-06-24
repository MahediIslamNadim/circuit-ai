import { useState, useCallback, useEffect } from "react";
import Head from "next/head";
import { c, FONT_SANS, FONT_MONO } from "../theme";
import FluxAIPanel from "../components/design/FluxAIPanel";
import SchematicEditor from "../components/design/SchematicEditor";
import ComponentFetcher from "../components/design/ComponentFetcher";
import ProjectsModal from "../components/design/ProjectsModal";
import ErrorBoundary from "../components/design/ErrorBoundary";
import PcbView from "../components/design/PcbView";
import CodeView from "../components/design/CodeView";
import BomView from "../components/design/BomView";
import StatusBar from "../components/design/StatusBar";
import MenuBar from "../components/design/MenuBar";
import LeftDock from "../components/design/LeftDock";
import RightDock from "../components/design/RightDock";
import Inspector, { SelInfo } from "../components/design/Inspector";
import { useResizable } from "../components/design/useResizable";
import { SchDoc, resultToDoc, docToResult, addInstance } from "../components/design/doc";

const API_URL = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";

const CAT_COLOR: Record<string, string> = {
  mcu: c.cyan, regulator: c.red, sensor: c.green, imu: c.green,
  barometer: c.purple, gps: c.orange, radio: c.yellow, connector: c.text2,
  crystal: c.textMuted, capacitor: c.textMuted, resistor: c.textMuted,
  diode: c.textMuted, led: c.pink, esc: c.pink, motor_driver: c.pink,
  mosfet: c.orange, buzzer: c.yellow, storage: c.text2, power: c.red,
  ic: c.cyan, level_shifter: c.text2, other: c.text2,
};

export function getCatColor(cat: string): string {
  return CAT_COLOR[cat] || c.text2;
}

const TEMPLATES = [
  { icon: "🚁", label: "Drone FC", prompt: "STM32F405 drone flight controller with ICM-42688 IMU, BMP280 barometer, NEO-M8N GPS and 6 PWM ESC outputs" },
  { icon: "📡", label: "IoT Weather", prompt: "ESP32 weather station with BME280, light sensor, OLED display and WiFi" },
  { icon: "🤖", label: "Robot Arm", prompt: "STM32 4-DOF robot arm controller with 4 servo outputs and UART" },
  { icon: "💡", label: "LED Driver", prompt: "ESP32 WS2812B addressable LED controller with 5V power and a button" },
  { icon: "🔋", label: "Power Monitor", prompt: "STM32 battery monitor with INA219 current sensor and SSD1306 OLED" },
  { icon: "📟", label: "Data Logger", prompt: "RP2040 data logger with microSD card, DS3231 RTC and BMP280" },
];

const CANVAS_TABS = [
  { id: "schematic", label: "📐 Schematic" },
  { id: "pcb", label: "🔲 PCB Layout" },
  { id: "json", label: "📋 Circuit JSON" },
  { id: "bom", label: "📊 BOM" },
];

export default function DesignPage() {
  const [prompt, setPrompt] = useState("");
  const [loading, setLoading] = useState(false);
  const [result, setResult] = useState<any>(null);
  const [error, setError] = useState("");

  const [fetcherOpen, setFetcherOpen] = useState(false);
  const [projectsOpen, setProjectsOpen] = useState(false);
  const [templatesOpen, setTemplatesOpen] = useState(false);

  // KiCad-style dockable panels: visibility + drag-resizable sizes.
  const [showLeft, setShowLeft] = useState(true);
  const [showRight, setShowRight] = useState(true);
  const left = useResizable(244, { min: 180, max: 440 });
  const right = useResizable(340, { min: 250, max: 580, invert: true });


  // Live cursor coords + current selection (reported by the editors), and an
  // external-focus token used by the design tree to select/centre a part.
  const [cursor, setCursor] = useState<{ x: number; y: number; unit: string } | null>(null);
  const [selInfo, setSelInfo] = useState<SelInfo | null>(null);
  const [focus, setFocus] = useState<{ id: string; part: string; n: number } | null>(null);

  // Responsive: auto-collapse side docks on narrow viewports.
  useEffect(() => {
    const onResize = () => {
      const w = window.innerWidth;
      if (w < 820) { setShowLeft(false); setShowRight(false); }
      else if (w < 1100) { setShowLeft(false); setShowRight(true); }
      else { setShowLeft(true); setShowRight(true); }
    };
    onResize();
    window.addEventListener("resize", onResize);
    return () => window.removeEventListener("resize", onResize);
  }, []);
  const [canvasTab, setCanvasTab] = useState(() => {
    if (typeof window !== "undefined") {
      const t = new URLSearchParams(window.location.search).get("tab");
      if (t && CANVAS_TABS.some((x) => x.id === t)) return t;
    }
    return "schematic";
  });
  const [toast, setToast] = useState<{ msg: string; kind: "info" | "ok" | "err" } | null>(null);
  const [messages, setMessages] = useState<any[]>([]);
  const [chatMode, setChatMode] = useState<"agent" | "ask">("agent");

  const showToast = useCallback((msg: string, kind: "info" | "ok" | "err" = "info") => {
    setToast({ msg, kind });
    setTimeout(() => setToast(null), 2600);
  }, []);

  // ── Editable schematic document (canvas source of truth) ──
  const [doc, setDoc] = useState<SchDoc>(() => resultToDoc(null));

  // ── Undo / redo history (snapshots of {result, doc} together) ──
  type Snap = { result: any; doc: SchDoc };
  const [past, setPast] = useState<Snap[]>([]);
  const [future, setFuture] = useState<Snap[]>([]);
  // commit(nextResult) reseeds the doc by auto-layout; pass nextDoc to keep manual edits.
  const commit = useCallback((next: any, nextDoc?: SchDoc) => {
    setPast((p) => [...p, { result, doc }].slice(-40));
    setFuture([]);
    setResult(next);
    setDoc(nextDoc ?? resultToDoc(next));
  }, [result, doc]);
  const undo = useCallback(() => {
    setPast((p) => {
      if (!p.length) return p;
      const prev = p[p.length - 1];
      setFuture((f) => [{ result, doc }, ...f]);
      setResult(prev.result); setDoc(prev.doc);
      return p.slice(0, -1);
    });
  }, [result, doc]);
  const redo = useCallback(() => {
    setFuture((f) => {
      if (!f.length) return f;
      setPast((p) => [...p, { result, doc }]);
      setResult(f[0].result); setDoc(f[0].doc);
      return f.slice(1);
    });
  }, [result, doc]);

  // A manual canvas edit: fold the doc back into `result` and snapshot both.
  const handleDocChange = useCallback((nextDoc: SchDoc) => {
    commit(docToResult(nextDoc, result), nextDoc);
  }, [commit, result]);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      const tag = (e.target as HTMLElement)?.tagName;
      if (tag === "TEXTAREA" || tag === "INPUT") return;
      const k = e.key.toLowerCase();
      if ((e.ctrlKey || e.metaKey) && k === "z") { e.preventDefault(); e.shiftKey ? redo() : undo(); }
      else if ((e.ctrlKey || e.metaKey) && k === "y") { e.preventDefault(); redo(); }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [undo, redo]);

  // Delete a component from the design (e.g. from the PCB view) — via the doc.
  const deleteComponent = useCallback((partNumber: string) => {
    if (!partNumber) return;
    const removed = new Set(doc.instances.filter((i) => i.partNumber === partNumber).map((i) => i.id));
    if (!removed.size) return;
    const nextDoc: SchDoc = {
      ...doc,
      instances: doc.instances.filter((i) => !removed.has(i.id)),
      wires: doc.wires.filter((w) => !removed.has(w.a.instId) && !removed.has(w.b.instId)),
    };
    commit(docToResult(nextDoc, result), nextDoc);
    showToast(`Removed ${partNumber}`, "ok");
  }, [doc, result, commit, showToast]);

  // Two-mode AI agent:
  //  • Ask mode   → conversational Q&A about the design (never edits)
  //  • Agent mode → takes action: first message generates, follow-ups refine
  const handleSend = useCallback(async () => {
    const text = prompt.trim();
    if (!text || loading) return;
    const history = messages.slice(-8);
    setMessages((m) => [...m, { role: "user", content: text }]);
    setPrompt("");
    setLoading(true);
    setError("");
    const ctrl = new AbortController();
    const timer = setTimeout(() => ctrl.abort(), 75000);
    try {
      const askMode = chatMode === "ask";
      const firstTime = !result;
      const url = askMode ? `${API_URL}/api/v2/ask`
        : firstTime ? `${API_URL}/api/v2/generate` : `${API_URL}/api/v2/refine`;
      const body = askMode
        ? { question: text, components: result?.components || [], connections: result?.connection_graph || result?.netlist || [], intent: result?.intent || {}, history }
        : firstTime
          ? { prompt: text, project_name: `Circuit_${Date.now()}` }
          : { instruction: text, components: result.components, connections: result.connection_graph || result.netlist || [], intent: result.intent, title: result.title, project_id: result.project_id, history };
      const res = await fetch(url, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(body),
        signal: ctrl.signal,
      });
      if (!res.ok) {
        const t = await res.text();
        let msg: string;
        try { msg = JSON.parse(t).detail || `Server error: ${res.status}`; } catch { msg = `Server error: ${res.status}`; }
        throw new Error(msg);
      }
      const t = await res.text();
      if (!t.trim()) throw new Error("Empty response — the AI may have timed out. Please try again.");
      let data: any;
      try { data = JSON.parse(t); } catch { throw new Error("Invalid response from server. Please try again."); }

      if (askMode) {
        setMessages((m) => [...m, { role: "assistant", content: data.answer || "(no answer)" }]);
      } else {
        if (!data.success) throw new Error(data.detail || data.error || "Generation failed");
        // AI output reseeds the canvas: drop any stale saved layout so all parts
        // (including new ones) get a fresh auto-layout.
        const merged = firstTime ? { ...data } : { ...result, ...data };
        if (merged.circuit_json) merged.circuit_json = { ...merged.circuit_json, layout: undefined };
        commit(merged);
        setCanvasTab("schematic");
        const compN = data.components?.length || 0;
        const connN = data.connection_graph?.length || 0;
        const reply = firstTime
          ? `✅ Generated your design — **${compN} components**, ${connN} connections.\nNow tell me what to change (e.g. _"add a buzzer"_, _"change MCU to STM32H743"_), or switch to **Ask** mode to ask questions about it.`
          : `🔧 ${data.change_summary || "Updated the design."}  →  **${compN} components**, ${connN} connections.`;
        setMessages((m) => [...m, { role: "assistant", content: reply }]);
        showToast(firstTime ? `Design generated · ${compN} components` : "Design updated", "ok");
      }
    } catch (err: any) {
      const msg = err?.name === "AbortError"
        ? "Request timed out after 75s. The backend or AI model may be slow — please try again."
        : (err?.message?.includes("Failed to fetch") || err?.message?.includes("NetworkError"))
          ? `Cannot reach the backend at ${API_URL}. Is it running on port 8000?`
          : (err?.message || "Connection error");
      setError(msg);
      setMessages((m) => [...m, { role: "assistant", content: `⚠ ${msg}` }]);
      showToast(msg, "err");
    } finally {
      clearTimeout(timer);
      setLoading(false);
    }
  }, [prompt, loading, result, chatMode, messages, commit, showToast]);

  // Add a fetched part straight onto the schematic (creates a manual design if none yet).
  const addComponent = useCallback((comp: any) => {
    if (doc.instances.some((i) => i.partNumber === comp.part_number)) {
      showToast(`${comp.part_number} already in design`, "info"); return;
    }
    const base = result || { success: true, title: "Manual Design", components: [], connection_graph: [], netlist: [], schematic: {} };
    const nextDoc = addInstance(doc, comp);
    commit(docToResult(nextDoc, base), nextDoc);
    setCanvasTab("schematic");
    showToast(`Added ${comp.part_number} to schematic`, "ok");
  }, [doc, result, commit, showToast]);

  // Load a saved project into the workspace
  const loadProject = useCallback((r: any) => {
    commit(r);
    setMessages([{ role: "assistant", content: `📂 Loaded "${r.title}" — ${r.components?.length || 0} components. Continue editing in chat.` }]);
    setCanvasTab("schematic");
    showToast(`Opened ${r.title}`, "ok");
  }, [commit, showToast]);

  // Start a fresh design
  const newDesign = useCallback(() => {
    setResult(null); setDoc(resultToDoc(null)); setMessages([]); setPrompt(""); setError("");
    setPast([]); setFuture([]);
    showToast("New design — describe your circuit", "info");
  }, [showToast]);

  const exportFile = useCallback((kind: string, label: string) => {
    if (typeof window === "undefined" || typeof document === "undefined") return;
    if (!result?.project_id) { showToast("Generate a circuit first", "err"); return; }
    const url = `${API_URL}/api/v2/export/${kind}?project_id=${result.project_id}`;
    const a = document.createElement("a");
    a.href = url; a.target = "_blank"; a.rel = "noopener";
    document.body.appendChild(a); a.click(); a.remove();
    showToast(`Exporting ${label}…`, "info");
  }, [result, showToast]);

  // Live cursor + selection reporting from the editors (stable identities).
  const handleCursor = useCallback((p: { x: number; y: number; unit: string } | null) => setCursor(p), []);
  const handleSelect = useCallback((info: SelInfo | null) => setSelInfo(info), []);

  // Design-tree click → select + centre that part on the active canvas.
  const onSelectRef = useCallback((id: string) => {
    const inst = doc.instances.find((i) => i.id === id);
    setFocus({ id, part: inst?.partNumber || "", n: Date.now() });
  }, [doc]);

  // Unified action dispatch for the menu bar, left dock and toolbar.
  const handleAction = useCallback((act?: string) => {
    if (!act) return;
    switch (act) {
      case "generate": return handleSend();
      case "fetch": return setFetcherOpen(true);
      case "new": return newDesign();
      case "projects": return setProjectsOpen(true);
      case "templates": return setTemplatesOpen(true);
      case "undo": return undo();
      case "redo": return redo();
      case "delete": if (selInfo) deleteComponent(selInfo.partNumber); return;
      case "erc": return;
      case "toggle:left": return setShowLeft((v) => !v);
      case "toggle:right": return setShowRight((v) => !v);
      case "about": return showToast("Circuit AI — AI Hardware Engineer IDE", "info");
      case "soon": return showToast("This feature is coming soon", "info");
    }
    if (act.startsWith("tab:")) return setCanvasTab(act.slice(4) === "pcb3d" ? "pcb" : act.slice(4));

    if (act.startsWith("export:")) {
      const k = act.slice(7);
      const labels: Record<string, string> = { kicad: "KiCad", schematic_svg: "SVG", bom_csv: "BOM CSV" };
      return exportFile(k, labels[k] || k);
    }
  }, [handleSend, newDesign, undo, redo, exportFile, showToast, selInfo, deleteComponent]);

  const TOOLBAR: any[] = [
    { label: "⚡ Generate", primary: true, act: "generate" },
    { label: "🔍 Fetch Part", act: "fetch" },
    { sep: true },
    { label: "📐 Schematic", act: "tab:schematic" },
    { label: "🔲 PCB", act: "tab:pcb" },
    { label: "✅ ERC", act: "erc" },
    { sep: true },
    { label: "📥 KiCad", act: "export:kicad" },
    { label: "📥 SVG", act: "export:schematic_svg" },
    { label: "📥 BOM", act: "export:bom_csv" },
    { sep: true },
    { label: "🏭 Gerber", act: "soon" },
  ];

  // Build pretty Circuit JSON (hide the internal layout blob from the view)
  const cjForView = result?.circuit_json ? { ...result.circuit_json, layout: undefined } : null;
  const circuitJsonStr = result
    ? JSON.stringify(
        cjForView || {
          title: result.title,
          intent: result.intent,
          components: result.components,
          connection_graph: result.connection_graph,
          netlist: result.netlist,
          power_nets: result.schematic?.power_nets,
        },
        null,
        2
      )
    : "";

  const activeTabLabel = CANVAS_TABS.find((t) => t.id === canvasTab)?.label || "";
  const selectedId = selInfo ? (doc.instances.find((i) => i.ref === selInfo.ref)?.id ?? null) : null;

  return (
    <>
      <Head>
        <title>Circuit AI — AI Hardware Engineer IDE</title>
        <meta name="viewport" content="width=device-width, initial-scale=1" />
      </Head>

      <div style={{ height: "100vh", display: "flex", flexDirection: "column", background: c.bg, color: c.text, fontFamily: FONT_SANS, fontSize: 13, lineHeight: 1.4, overflow: "hidden" }}>

        {/* KiCad-style top menu bar */}
        <MenuBar onAction={handleAction} canUndo={!!past.length} canRedo={!!future.length} docks={{ left: showLeft, right: showRight, bottom: false }} />

        {/* Full-width toolbar */}
        <div style={{ height: 44, borderBottom: `1px solid ${c.border}`, display: "flex", alignItems: "center", padding: "0 6px", gap: 2, background: c.bg2, flexShrink: 0 }}>
          {([["toggle:left", "⊏", showLeft, "Left panel"], ["toggle:right", "⊐", showRight, "Right panel"]] as const).map(([act, icon, on, title]) => (
            <button key={act} onClick={() => handleAction(act)} title={title} className="tbtn" style={{ height: 30, width: 30, borderRadius: 6, border: "1px solid transparent", background: "transparent", color: on ? c.cyan : c.textMuted, fontSize: 14, cursor: "pointer", flexShrink: 0 }}>{icon}</button>
          ))}
          <div style={{ width: 1, height: 20, background: c.border, margin: "0 4px" }} />
          <button onClick={undo} disabled={!past.length} title="Undo (Ctrl+Z)" className="tbtn" style={{ height: 30, width: 30, borderRadius: 6, border: "1px solid transparent", background: "transparent", color: past.length ? c.textMuted : c.border2, fontSize: 14, cursor: past.length ? "pointer" : "default", flexShrink: 0 }}>↶</button>
          <button onClick={redo} disabled={!future.length} title="Redo (Ctrl+Shift+Z)" className="tbtn" style={{ height: 30, width: 30, borderRadius: 6, border: "1px solid transparent", background: "transparent", color: future.length ? c.textMuted : c.border2, fontSize: 14, cursor: future.length ? "pointer" : "default", flexShrink: 0, marginRight: 4 }}>↷</button>
          <div style={{ width: 1, height: 20, background: c.border, margin: "0 4px" }} />
          {TOOLBAR.map((btn, i) =>
            btn.sep
              ? <div key={i} style={{ width: 1, height: 20, background: c.border, margin: "0 6px" }} />
              : <button key={i} onClick={() => handleAction(btn.act)} className={btn.primary ? "tbtn-primary" : "tbtn"}
                  style={{ height: 32, padding: "0 12px", borderRadius: 7, border: btn.primary ? "none" : `1px solid transparent`, background: btn.primary ? `linear-gradient(135deg, ${c.cyan}, ${c.blue})` : "transparent", color: btn.primary ? "#fff" : c.textMuted, fontSize: 11.5, fontWeight: btn.primary ? 600 : 500, cursor: "pointer", transition: "all 0.15s", whiteSpace: "nowrap" }}
                >{btn.label}</button>
          )}
          <div style={{ marginLeft: "auto", display: "flex", alignItems: "center", gap: 6, paddingRight: 10 }}>
            <div style={{ width: 6, height: 6, borderRadius: "50%", background: loading ? c.cyan : c.green, boxShadow: `0 0 6px ${loading ? c.cyan : c.green}` }} />
            <span style={{ fontSize: 11, color: c.textDim }}>{loading ? "Working" : "Operational"}</span>
          </div>
        </div>

        {/* Main row: left dock | center | right dock (all dockable + resizable) */}
        <div style={{ flex: 1, minHeight: 0, display: "flex", overflow: "hidden" }}>

          {showLeft && (
            <>
              <div style={{ width: left.size, flexShrink: 0, borderRight: `1px solid ${c.border}`, overflow: "hidden" }}>
                <LeftDock doc={doc} activeTab={canvasTab} selectedId={selectedId} onSelectRef={onSelectRef} onAction={handleAction} />
              </div>
              <div onMouseDown={left.onHandleDown} className="splitter-x" style={{ width: 4, cursor: "col-resize", background: c.splitter, flexShrink: 0 }} />
            </>
          )}

          {/* Center: canvas tabs + canvas */}
          <div style={{ flex: 1, display: "flex", flexDirection: "column", overflow: "hidden", background: c.bg, minWidth: 0, minHeight: 0 }}>
            <div style={{ display: "flex", gap: 2, padding: "0 10px", borderBottom: `1px solid ${c.border}`, background: c.bg2, flexShrink: 0 }}>
              {CANVAS_TABS.map((tab) => {
                const on = canvasTab === tab.id;
                return (
                  <div key={tab.id} onClick={() => setCanvasTab(tab.id)}
                    style={{ padding: "10px 16px", fontSize: 12, fontWeight: on ? 600 : 500, color: on ? c.cyan : c.textMuted, cursor: "pointer", borderBottom: on ? `2px solid ${c.cyan}` : "2px solid transparent", transition: "all 0.15s" }}>
                    {tab.label}
                  </div>
                );
              })}
            </div>

            <div style={{ flex: 1, overflow: "hidden", position: "relative" }}>
              <ErrorBoundary label={canvasTab + " view"} key={canvasTab}>
              {canvasTab === "schematic" && <SchematicEditor doc={doc} onDocChange={handleDocChange} result={result} loading={loading} onCursor={handleCursor} onSelect={handleSelect} focusRef={focus ? { id: focus.id, n: focus.n } : null} />}
              {canvasTab === "pcb" && <PcbView result={result} onDelete={deleteComponent} onCursor={handleCursor} onSelect={handleSelect} focusPart={focus ? { part: focus.part, n: focus.n } : null} />}
              {canvasTab === "json" && (
                <CodeView code={circuitJsonStr} language="json" filename="circuit.json"
                  meta={result ? [{ label: "components", value: String(result.components?.length || 0) }] : []}
                  emptyHint="Generate a circuit to view its JSON." />
              )}
              {canvasTab === "bom" && <BomView result={result} onExportCsv={() => exportFile("bom_csv", "BOM CSV")} />}
              </ErrorBoundary>
            </div>

          </div>

          {showRight && (
            <>
              <div onMouseDown={right.onHandleDown} className="splitter-x" style={{ width: 4, cursor: "col-resize", background: c.splitter, flexShrink: 0 }} />
              <div style={{ width: right.size, flexShrink: 0, borderLeft: `1px solid ${c.border}`, overflow: "hidden" }}>
                <RightDock
                  ercCount={result?.erc_issues?.length || 0}
                  chat={<FluxAIPanel prompt={prompt} setPrompt={setPrompt} onSend={handleSend} loading={loading} result={result} error={error} messages={messages} currentDesign={result} backendUrl={API_URL} />}
                  inspector={<Inspector sel={selInfo} result={result} />}
                />
              </div>
            </>
          )}
        </div>

        {/* Status bar spans full width */}
        <StatusBar result={result} loading={loading} error={error} activeTab={activeTabLabel} cursor={cursor} />

        <ComponentFetcher open={fetcherOpen} onClose={() => setFetcherOpen(false)} onAdd={addComponent} />

        <ProjectsModal open={projectsOpen} onClose={() => setProjectsOpen(false)} onLoad={loadProject} showToast={showToast} />

        {/* Templates picker */}
        {templatesOpen && (
          <>
            <div onClick={() => setTemplatesOpen(false)} style={{ position: "fixed", inset: 0, background: "rgba(0,0,0,0.6)", zIndex: 120 }} />
            <div style={{ position: "fixed", top: "50%", left: "50%", transform: "translate(-50%,-50%)", width: 520, maxWidth: "94vw", background: c.bg2, border: `1px solid ${c.border}`, borderRadius: 14, boxShadow: "0 20px 60px rgba(0,0,0,0.6)", zIndex: 121, padding: 20, fontFamily: FONT_SANS, color: c.text }}>
              <div style={{ display: "flex", alignItems: "center", gap: 10, marginBottom: 14 }}>
                <span style={{ fontSize: 16 }}>⭐</span>
                <div style={{ flex: 1 }}>
                  <div style={{ fontSize: 14, fontWeight: 700 }}>Templates</div>
                  <div style={{ fontSize: 11, color: c.textDim }}>Pick a starting point — it fills the chat prompt</div>
                </div>
                <button onClick={() => setTemplatesOpen(false)} style={{ background: "transparent", border: "none", color: c.textMuted, fontSize: 20, cursor: "pointer", lineHeight: 1 }}>×</button>
              </div>
              <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 8 }}>
                {TEMPLATES.map((t) => (
                  <button key={t.label} onClick={() => { setPrompt(t.prompt); setTemplatesOpen(false); showToast(`Template loaded — press Generate`, "ok"); }}
                    style={{ textAlign: "left", background: c.card, border: `1px solid ${c.border}`, borderRadius: 10, padding: "11px 13px", cursor: "pointer", color: c.text }}>
                    <div style={{ fontSize: 12.5, fontWeight: 600, marginBottom: 4 }}>{t.icon} {t.label}</div>
                    <div style={{ fontSize: 10.5, color: c.textMuted, lineHeight: 1.45 }}>{t.prompt}</div>
                  </button>
                ))}
              </div>
            </div>
          </>
        )}

        {/* Toast */}
        {toast && (
          <div style={{
            position: "fixed", bottom: 40, left: "50%", transform: "translateX(-50%)",
            background: c.bg3, border: `1px solid ${toast.kind === "err" ? c.red : toast.kind === "ok" ? c.green : c.border2}`,
            color: toast.kind === "err" ? c.red : toast.kind === "ok" ? c.green : c.text,
            padding: "10px 18px", borderRadius: 10, fontSize: 12.5, fontWeight: 500, zIndex: 200,
            boxShadow: "0 8px 30px rgba(0,0,0,0.5)", animation: "fadeIn 0.2s",
          }}>
            {toast.kind === "ok" ? "✓ " : toast.kind === "err" ? "⚠ " : "ℹ "}{toast.msg}
          </div>
        )}
      </div>

      <style>{`
        ::-webkit-scrollbar{width:6px;height:6px}
        ::-webkit-scrollbar-track{background:transparent}
        ::-webkit-scrollbar-thumb{background:${c.border2};border-radius:4px}
        ::-webkit-scrollbar-thumb:hover{background:${c.textDim}}
        *{scroll-behavior:smooth}
        @keyframes spin{from{transform:rotate(0deg)}to{transform:rotate(360deg)}}
        @keyframes fadeIn{from{opacity:0;transform:translate(-50%,8px)}to{opacity:1;transform:translate(-50%,0)}}
        .tbtn:hover{background:${c.card2}!important;color:${c.text}!important;border-color:${c.border}!important}
        .tbtn-primary:hover{filter:brightness(1.1);box-shadow:0 0 14px ${c.cyanGlow}}
        .splitter-x:hover,.splitter-y:hover{background:${c.splitterHover}!important}
      `}</style>
    </>
  );
}
