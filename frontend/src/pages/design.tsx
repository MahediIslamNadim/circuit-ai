import { useState, useCallback, useEffect, useMemo, useRef, memo } from "react";
import Head from "next/head";
import dynamic from "next/dynamic";
import { c, FONT_SANS, FONT_MONO } from "../theme";
import FluxAIPanel from "../components/design/FluxAIPanel";
import SchematicEditor from "../components/design/SchematicEditor";
import ErrorBoundary from "../components/design/ErrorBoundary";
import StatusBar from "../components/design/StatusBar";
import MenuBar from "../components/design/MenuBar";
import LeftDock from "../components/design/LeftDock";
import RightDock from "../components/design/RightDock";
import Inspector, { SelInfo } from "../components/design/Inspector";
import CopilotPanel, { CopilotFixAction } from "../components/design/CopilotPanel";
import { useResizable } from "../components/design/useResizable";
import { SchDoc, resultToDoc, docToResult, addInstance } from "../components/design/doc";
import { buildSymbol } from "../components/design/symbols";

// Lazy-loaded heavy views (code-split at module level)
const PcbView = dynamic(() => import("../components/design/PcbView"), { ssr: false });
const CodeView = dynamic(() => import("../components/design/CodeView"), { ssr: false });
const BomView = dynamic(() => import("../components/design/BomView"), { ssr: false });
const WiringHarnessView = dynamic(() => import("../components/design/WiringHarnessView").then(m => ({ default: m.WiringHarnessView })), { ssr: false });
const WaveformViewer = dynamic(() => import("../components/design/WaveformViewer").then(m => ({ default: m.WaveformViewer })), { ssr: false });
const FirmwareView = dynamic(() => import("../components/design/FirmwareView").then(m => ({ default: m.FirmwareView })), { ssr: false });
const HilTestView = dynamic(() => import("../components/design/HilTestView").then(m => ({ default: m.HilTestView })), { ssr: false });
const ComponentFetcher = dynamic(() => import("../components/design/ComponentFetcher"), { ssr: false });
const ProjectsModal = dynamic(() => import("../components/design/ProjectsModal"), { ssr: false });
const ExportDialog = dynamic(() => import("../components/design/ExportDialog"), { ssr: false });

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
  { icon: "\uD83D\uDE81", label: "Drone FC", prompt: "STM32F405 drone flight controller with ICM-42688 IMU, BMP280 barometer, NEO-M8N GPS and 6 PWM ESC outputs" },
  { icon: "\uD83D\uDCE1", label: "IoT Weather", prompt: "ESP32 weather station with BME280, light sensor, OLED display and WiFi" },
  { icon: "\uD83E\uDD16", label: "Robot Arm", prompt: "STM32 4-DOF robot arm controller with 4 servo outputs and UART" },
  { icon: "\uD83D\uDCA1", label: "LED Driver", prompt: "ESP32 WS2812B addressable LED controller with 5V power and a button" },
  { icon: "\uD83D\uDD0B", label: "Power Monitor", prompt: "STM32 battery monitor with INA219 current sensor and SSD1306 OLED" },
  { icon: "\uD83D\uDCCB", label: "Data Logger", prompt: "RP2040 data logger with microSD card, DS3231 RTC and BMP280" },
];

const CANVAS_TABS = [
  { id: "schematic", label: "📐 Schematic" },
  { id: "pcb", label: "🔲 PCB Layout" },
  { id: "wiring", label: "⚡ Wiring" },
  { id: "sim", label: "📈 Sim" },
  { id: "firmware", label: "💻 Firmware" },
  { id: "hil", label: "🧪 HIL Test" },
  { id: "json", label: "📋 Circuit JSON" },
  { id: "bom", label: "📊 BOM" },
];

type Snap = { result: any; doc: SchDoc; label: string; ts: number };

export default function DesignPage() {
  const [prompt, setPrompt] = useState("");
  const [loading, setLoading] = useState(false);
  const [result, setResult] = useState<any>(null);
  const [error, setError] = useState("");

  const [fetcherOpen, setFetcherOpen] = useState(false);
  const [projectsOpen, setProjectsOpen] = useState(false);
  const [templatesOpen, setTemplatesOpen] = useState(false);
  const [exportOpen, setExportOpen] = useState(false);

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

  // ---- Editable schematic document (canvas source of truth) ----
  const [doc, setDoc] = useState<SchDoc>(() => resultToDoc(null));

  // ---- Undo / redo history (flat index-based, enables goto) ----
  // history[historyIdx] is the *current* state. commit() appends + advances.
  const [history, setHistory] = useState<Snap[]>([]);
  const [historyIdx, setHistoryIdx] = useState(-1);
  const historyIdxRef = useRef(-1);
  // Keep ref in sync
  useEffect(() => { historyIdxRef.current = historyIdx; }, [historyIdx]);
  const canUndo = historyIdx > 0;
  const canRedo = historyIdx >= 0 && historyIdx < history.length - 1;

  // Sync result/doc with history position when historyIdx changes.
  const gotoIndex = useCallback((idx: number) => {
    if (idx < 0 || idx >= history.length) return;
    setHistoryIdx(idx);
    setResult(history[idx].result);
    setDoc(history[idx].doc);
  }, [history]);

  const commit = useCallback((next: any, nextDoc?: SchDoc, label = '') => {
    const snap: Snap = { result, doc, label, ts: Date.now() };
    setHistory((h) => {
      const idx = Math.max(0, historyIdxRef.current + 1);
      return [...h.slice(0, idx), snap].slice(-50);
    });
    setHistoryIdx((i) => Math.min(i + 1, 48));
    setResult(next);
    setDoc(nextDoc ?? resultToDoc(next));
  }, [result, doc]);

  const undo = useCallback(() => {
    if (canUndo) gotoIndex(historyIdx - 1);
  }, [canUndo, historyIdx, gotoIndex]);

  const redo = useCallback(() => {
    if (canRedo) gotoIndex(historyIdx + 1);
  }, [canRedo, historyIdx, gotoIndex]);

  // Seed history with initial state on first render if doc has data.
  const seededRef = useRef(false);
  useEffect(() => {
    if (!seededRef.current && doc.instances.length > 0) {
      seededRef.current = true;
      setHistory([{ result, doc, label: 'Initial', ts: Date.now() }]);
      setHistoryIdx(0);
    }
  }, [doc.instances.length, result, doc]);

  // A manual canvas edit: fold the doc back into `result` and snapshot both.
  const handleDocChange = useCallback((nextDoc: SchDoc) => {
    commit(docToResult(nextDoc, result), nextDoc, 'Manual edit');
  }, [commit, result]);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      const tag = (e.target as HTMLElement)?.tagName;
      if (tag === "TEXTAREA" || tag === "INPUT") return;
      const k = e.key.toLowerCase();
      if ((e.ctrlKey || e.metaKey) && k === "z") { e.preventDefault(); e.shiftKey ? redo() : undo(); }
      else if ((e.ctrlKey || e.metaKey) && k === "y") { e.preventDefault(); redo(); }
      else if (e.key === "Escape") setCanvasTab("schematic");
      else if (e.key === "w" && !e.ctrlKey && !e.metaKey) setCanvasTab("pcb");
      else if (e.key === "e" && !e.ctrlKey && !e.metaKey) setCanvasTab("wiring");
      else if (e.key === "f" && !e.ctrlKey && !e.metaKey) setCanvasTab("firmware");
      else if (e.key === "h" && !e.ctrlKey && !e.metaKey) setCanvasTab("hil");
      else if (e.key === "m" && !e.ctrlKey && !e.metaKey) setCanvasTab("sim");
      else if (e.key === "j" && !e.ctrlKey && !e.metaKey) setCanvasTab("json");
      else if (e.key === "b" && !e.ctrlKey && !e.metaKey) setCanvasTab("bom");
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [undo, redo]);

  // ---- LocalStorage auto-save (debounced) ----
  useEffect(() => {
    const key = 'circuit_ai_workspace';
    if (result || doc.instances.length > 0) {
      const timer = setTimeout(() => {
        try {
          const snap = { result, doc, messages: messages.slice(-20) };
          localStorage.setItem(key, JSON.stringify(snap));
        } catch { /* storage full or private mode */ }
      }, 5000);
      return () => clearTimeout(timer);
    }
  }, [result, doc, messages]);

  // Restore previous session on mount
  useEffect(() => {
    const key = 'circuit_ai_workspace';
    try {
      const raw = localStorage.getItem(key);
      if (raw) {
        const saved = JSON.parse(raw);
        if (saved?.doc?.instances?.length > 0) {
          setResult(saved.result || null);
          setDoc(saved.doc);
          if (saved.messages?.length) setMessages(saved.messages);
        }
      }
    } catch { /* ignore corrupt save */ }
  }, []);

  // Delete a component from the design (e.g. from the PCB view) --- via the doc.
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

  // Two-mode AI agent
  const isNewDesignRequest = useCallback((text: string): boolean => {
    if (!result) return true;
    const lower = text.toLowerCase();
    const newKeywords = ['new', 'another', 'different', 'start over', 'from scratch', 'other'];
    if (newKeywords.some(k => lower.includes(k))) return true;
    const currentDomains = result?.intent ? [result.intent.domain, result.intent.mcu] : [];
    const domainKeywords: Record<string, string[]> = {
      'drone': ['drone', 'flight controller', 'quadcopter'],
      'robot': ['robot', 'arm', 'servo'],
      'iot': ['iot', 'sensor', 'weather', 'temperature'],
      'led': ['led', 'light'],
      'audio': ['audio', 'amplifier', 'speaker'],
      'power': ['power supply', 'battery', 'charger'],
      'wifi': ['wifi', 'esp', 'wireless'],
    };
    for (const [domain, keywords] of Object.entries(domainKeywords)) {
      if (keywords.some(k => lower.includes(k))) {
        const currentIsThisDomain = currentDomains.some(d => d && keywords.some(k => d.toLowerCase().includes(k)));
        if (!currentIsThisDomain) return true;
      }
    }
    return false;
  }, [result]);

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
      const isNew = isNewDesignRequest(text);
      const firstTime = !result || isNew;
      if (firstTime && result && isNew) {
        setResult(null); setDoc(resultToDoc(null));
      }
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
        const merged = firstTime ? { ...data } : { ...result, ...data };
        if (merged.circuit_json) merged.circuit_json = { ...merged.circuit_json, layout: undefined };
        commit(merged);
        setCanvasTab("schematic");
        const compN = data.components?.length || 0;
        const connN = data.connection_graph?.length || 0;

        // Build a rich Flux AI–style chat reply from the response data.
        const lines: string[] = [];
        lines.push(`## ✅ Design ${firstTime ? 'Generated' : 'Updated'}`);
        lines.push(`**${compN} components** · **${connN} connections** · ${(data.schematic?.nets?.length || 0)} nets\n`);

        // Architecture summary
        const arch = data.ai_analysis?.architecture;
        if (arch?.blocks?.length) {
          lines.push('### Architecture');
          for (const b of arch.blocks) {
            const parts = (b.components || []).join(', ');
            lines.push(`• **${b.name}**${b.notes ? ` — ${b.notes}` : ''}${parts ? `\n  ${parts}` : ''}`);
          }
          lines.push('');
        }

        // Component table
        if (data.components?.length) {
          lines.push('### Components');
          const rows: string[] = [];
          const catEmoji: Record<string, string> = { mcu: '🧠', ic: '🔩', sensor: '📡', imu: '🧭', barometer: '🌡️', gps: '🛰️', magnetometer: '🧲', regulator: '⚡', power: '🔋', radio: '📶', esc: '🔄', motor_driver: '⚙️', connector: '🔌', storage: '💾', crystal: '⏱️', capacitor: '〰️', resistor: '♾️', diode: '▶️', led: '💡', mosfet: '🔲', buzzer: '🔊', level_shifter: '⇅', current_sensor: '📊', button: '🔘', other: '📦' };
          for (const c of data.components) {
            const emoji = catEmoji[c.category] || '📦';
            const qty = c.quantity || 1;
            rows.push(`| ${emoji} ${c.part_number} | ${c.role || ''} | ${c.category} | ${qty} |`);
          }
          if (rows.length) {
            lines.push('| Part | Role | Category | Qty |');
            lines.push('|------|------|----------|-----|');
            lines.push(...rows);
            lines.push('');
          }
        }

        // AI analysis explanations
        const exps = data.ai_analysis?.explanations;
        if (exps?.length) {
          lines.push('### AI Reasoning');
          for (const e of exps) lines.push(`• ${e.replace(/\*\*/g, '').replace(/\*/g, '')}`);
          lines.push('');
        }

        // ERC/DRC warnings (top 8)
        const allIssues = [...(data.erc_issues || []), ...(data.warnings || [])];
        if (allIssues.length) {
          const sev = (i: any) => i.severity === 'error' || i.severity === 'high' ? '🔴' : i.severity === 'warning' ? '⚠️' : 'ℹ️';
          lines.push(`### Issues (${allIssues.length})`);
          for (const w of allIssues.slice(0, 8)) {
            lines.push(`• ${sev(w)} **${w.severity || 'warning'}**: ${w.message}`);
          }
          if (allIssues.length > 8) lines.push(`• … and ${allIssues.length - 8} more`);
          lines.push('');
        }

        // Power / score
        const erc = data.erc_drc_report;
        if (erc?.overall_score != null) {
          const g = erc.overall_score >= 90 ? 'A' : erc.overall_score >= 75 ? 'B' : erc.overall_score >= 60 ? 'C' : 'D';
          lines.push(`**Design Score**: ${g} (${erc.overall_score}/100)`);
        }
        if (erc?.power_budget?.total_power_mw != null) {
          lines.push(`**Power**: ~${(erc.power_budget.total_power_mw / 1000).toFixed(2)}W total`);
        }

        const reply = lines.join('\n') || (firstTime
          ? `Generated your design — **${compN} components**, ${connN} connections.`
          : `Updated the design — **${compN} components**, ${connN} connections.`);
        setMessages((m) => [...m, { role: "assistant", content: reply, type: "design" }]);
        showToast(firstTime ? `Design generated · ${compN} components` : "Design updated", "ok");
      }
    } catch (err: any) {
      const msg = err?.name === "AbortError"
        ? "Request timed out after 75s. The backend or AI model may be slow — please try again."
        : (err?.message?.includes("Failed to fetch") || err?.message?.includes("NetworkError"))
          ? `Cannot reach the backend at ${API_URL}. Is it running on port 8000?`
          : (err?.message || "Connection error");
      setError(msg);
      setMessages((m) => [...m, { role: "assistant", content: `\u26A0 ${msg}` }]);
      showToast(msg, "err");
    } finally {
      clearTimeout(timer);
      setLoading(false);
    }
  }, [prompt, loading, result, chatMode, messages, commit, showToast]);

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

  // Apply an AI Copilot auto-fix action to the design
  const handleApplyFix = useCallback((fix: CopilotFixAction) => {
    if (!doc) { showToast('No design to fix', 'err'); return; }
    const nextDoc: SchDoc = JSON.parse(JSON.stringify(doc));
    const base = result || { success: true, title: "Manual Design", components: [], connection_graph: [], netlist: [], schematic: {} };

    if (fix.action_type === 'add_component' && fix.add_component) {
      const ac = fix.add_component;
      const comp = { part_number: ac.part_number, category: ac.category, role: ac.role, value: ac.value };
      if (nextDoc.instances.some((i) => i.partNumber === ac.part_number)) {
        showToast(`${ac.part_number} already present`, 'info'); return;
      }
      const newDoc = addInstance(nextDoc, comp);
      // If the fix specifies a target connection, add a wire
      if (ac.connected_to) {
        const targetInst = newDoc.instances.find((i) => i.ref === ac.connected_to.ref);
        const newInst = newDoc.instances.find((i) => i.partNumber === ac.part_number);
        if (targetInst && newInst) {
          const tSym = buildSymbol({ ref: targetInst.ref, partNumber: targetInst.partNumber, category: targetInst.category, pinNames: targetInst.pinNames });
          const nSym = buildSymbol({ ref: newInst.ref, partNumber: newInst.partNumber, category: newInst.category, pinNames: newInst.pinNames });
          const tPin = tSym.pins.find((p: any) => p.name.toLowerCase().includes((ac.connected_to.pin || '').toLowerCase()));
          const nPin = nSym.pins.find((p: any) => !p.ground && !p.power);
          if (tPin && nPin) {
            newDoc.wires.push({
              id: `w${Date.now()}`,
              net: `${ac.connected_to.ref}_${ac.connected_to.pin}`,
              type: 'Power',
              a: { instId: targetInst.id, pinKey: tPin.key },
              b: { instId: newInst.id, pinKey: nPin.key },
            });
          }
          // Add GND wire if also_gnd
          if (ac.connected_to.also_gnd) {
            const gndPin = nSym.pins.find((p: any) => p.ground);
            if (gndPin) {
              newDoc.wires.push({
                id: `w${Date.now() + 1}`,
                net: 'GND',
                type: 'Ground',
                a: { instId: newInst.id, pinKey: gndPin.key },
                b: { instId: '__gnd__', pinKey: 'GND' },
              });
            }
          }
        }
      }
      commit(docToResult(newDoc, base), newDoc, `Auto-fix: ${fix.label}`);
      showToast(`Fixed: ${fix.label}`, 'ok');
    } else if (fix.action_type === 'add_wire' && fix.add_wire) {
      const aw = fix.add_wire;
      const fromInst = nextDoc.instances.find((i) => i.ref === aw.from_ref);
      const toInst = nextDoc.instances.find((i) => i.ref === aw.to_ref);
      if (fromInst && toInst) {
        const fSym = buildSymbol({ ref: fromInst.ref, partNumber: fromInst.partNumber, category: fromInst.category, pinNames: fromInst.pinNames });
        const tSym = buildSymbol({ ref: toInst.ref, partNumber: toInst.partNumber, category: toInst.category, pinNames: toInst.pinNames });
        const fPin = fSym.pins.find((p: any) => p.name.toLowerCase().includes((aw.from_pin || '').toLowerCase()));
        const tPin = tSym.pins.find((p: any) => p.name.toLowerCase().includes((aw.to_pin || '').toLowerCase()));
        if (fPin && tPin) {
          nextDoc.wires.push({
            id: `w${Date.now()}`,
            net: aw.signal || 'NET',
            type: 'signal',
            a: { instId: fromInst.id, pinKey: fPin.key },
            b: { instId: toInst.id, pinKey: tPin.key },
          });
          commit(docToResult(nextDoc, base), nextDoc, `Auto-fix: ${fix.label}`);
          showToast(`Fixed: ${fix.label}`, 'ok');
        } else {
          showToast('Could not find matching pins', 'err');
        }
      } else {
        showToast('Could not find components to connect', 'err');
      }
    } else if (fix.action_type === 'swap_part' && fix.swap_part) {
      const sp = fix.swap_part;
      const inst = nextDoc.instances.find((i) => i.partNumber === sp.old_part);
      if (inst) {
        inst.partNumber = sp.new_part;
        inst.value = sp.new_value || inst.value;
        commit(docToResult(nextDoc, base), nextDoc, `Auto-fix: ${fix.label}`);
        showToast(`Swapped ${sp.old_part} → ${sp.new_part}`, 'ok');
      } else {
        showToast(`Part ${sp.old_part} not found`, 'err');
      }
    } else {
      showToast(`Fix type "${fix.action_type}" not yet supported`, 'info');
    }
  }, [doc, result, commit, showToast]);

  // Swap a component part number via Copilot substitution
  const handleSubstitute = useCallback((oldPart: string, newPart: string) => {
    if (!doc) return;
    const nextDoc: SchDoc = JSON.parse(JSON.stringify(doc));
    const inst = nextDoc.instances.find((i) => i.partNumber === oldPart);
    if (inst) {
      inst.partNumber = newPart;
      const base = result || { success: true, title: "Manual Design", components: [], connection_graph: [], netlist: [], schematic: {} };
      commit(docToResult(nextDoc, base), nextDoc, `Swap: ${oldPart} → ${newPart}`);
      showToast(`Replaced ${oldPart} with ${newPart}`, 'ok');
    } else {
      showToast(`Part ${oldPart} not found in design`, 'err');
    }
  }, [doc, result, commit, showToast]);

  const loadProject = useCallback((r: any) => {
    commit(r);
    setMessages([{ role: "assistant", content: `Loaded "${r.title}" — ${r.components?.length || 0} components. Continue editing in chat.` }]);
    setCanvasTab("schematic");
    showToast(`Opened ${r.title}`, "ok");
  }, [commit, showToast]);

  const newDesign = useCallback(() => {
    setResult(null); setDoc(resultToDoc(null)); setMessages([]); setPrompt(""); setError("");
    setHistory([]); setHistoryIdx(-1); seededRef.current = false;
    showToast("New design — describe your circuit", "info");
  }, [showToast]);

  const exportFile = useCallback((kind: string, label: string) => {
    if (typeof window === "undefined" || typeof document === "undefined") return;
    if (!result?.project_id) { showToast("Generate a circuit first", "err"); return; }
    const url = `${API_URL}/api/v2/export/${kind}?project_id=${result.project_id}`;
    const a = document.createElement("a");
    a.href = url; a.target = "_blank"; a.rel = "noopener";
    document.body.appendChild(a); a.click(); a.remove();
    showToast(`Exporting ${label}...`, "info");
  }, [result, showToast]);

  const handleCursor = useCallback((p: { x: number; y: number; unit: string } | null) => setCursor(p), []);
  const handleSelect = useCallback((info: SelInfo | null) => setSelInfo(info), []);

  const onSelectRef = useCallback((id: string) => {
    const inst = doc.instances.find((i) => i.id === id);
    setFocus({ id, part: inst?.partNumber || "", n: Date.now() });
  }, [doc]);

  const handleAction = useCallback((act?: string) => {
    if (!act) return;
    switch (act) {
      case "generate": return handleSend();
      case "fetch": return setFetcherOpen(true);
      case "export": return setExportOpen(true);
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
    { label: "Generate", primary: true, act: "generate" },
    { label: "Fetch Part", act: "fetch" },
    { sep: true },
    { label: "Schematic", act: "tab:schematic" },
    { label: "PCB", act: "tab:pcb" },
    { label: "Firmware", act: "tab:firmware" },
    { label: "ERC", act: "erc" },
    { sep: true },
    { label: "Export", act: "export" },
    { label: "KiCad", act: "export:kicad", hide: true },
    { label: "SVG", act: "export:schematic_svg", hide: true },
    { label: "BOM", act: "export:bom_csv", hide: true },
    { label: "Gerber", hide: true },
  ];

  const cjForView = useMemo(() =>
    result?.circuit_json ? { ...result.circuit_json, layout: undefined } : null,
    [result]
  );
  const circuitJsonStr = useMemo(() =>
    result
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
      : "",
    [result, cjForView]
  );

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
        <MenuBar onAction={handleAction} canUndo={canUndo} canRedo={canRedo} docks={{ left: showLeft, right: showRight, bottom: false }} />

        {/* Full-width toolbar */}
        <div style={{ height: 44, borderBottom: `1px solid ${c.border}`, display: "flex", alignItems: "center", padding: "0 6px", gap: 2, background: c.bg2, flexShrink: 0 }}>
          {([["toggle:left", "\u228F", showLeft, "Left panel"], ["toggle:right", "\u2290", showRight, "Right panel"]] as const).map(([act, icon, on, title]) => (
            <button key={act} onClick={() => handleAction(act)} title={title} className="tbtn" style={{ height: 30, width: 30, borderRadius: 6, border: "1px solid transparent", background: "transparent", color: on ? c.cyan : c.textMuted, fontSize: 14, cursor: "pointer", flexShrink: 0 }}>{icon}</button>
          ))}
          <div style={{ width: 1, height: 20, background: c.border, margin: "0 4px" }} />
          <button onClick={undo} disabled={!canUndo} title="Undo (Ctrl+Z)" className="tbtn" style={{ height: 30, width: 30, borderRadius: 6, border: "1px solid transparent", background: "transparent", color: canUndo ? c.textMuted : c.border2, fontSize: 14, cursor: canUndo ? "pointer" : "default", flexShrink: 0 }}>\u21B6</button>
          <button onClick={redo} disabled={!canRedo} title="Redo (Ctrl+Shift+Z)" className="tbtn" style={{ height: 30, width: 30, borderRadius: 6, border: "1px solid transparent", background: "transparent", color: canRedo ? c.textMuted : c.border2, fontSize: 14, cursor: canRedo ? "pointer" : "default", flexShrink: 0, marginRight: 4 }}>\u21B7</button>
          {history.length > 0 && (
            <HistoryDropdown history={history} historyIdx={historyIdx} gotoIndex={gotoIndex} />
          )}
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

        {/* Main row: left dock | center | right dock */}
        <div style={{ flex: 1, minHeight: 0, display: "flex", overflow: "hidden" }}>

          {showLeft && (
            <>
              <ErrorBoundary label="left dock">
                <div style={{ width: left.size, flexShrink: 0, borderRight: `1px solid ${c.border}`, overflow: "hidden" }}>
                  <LeftDock doc={doc} activeTab={canvasTab} selectedId={selectedId} onSelectRef={onSelectRef} onAction={handleAction} />
                </div>
              </ErrorBoundary>
              <div onMouseDown={left.onHandleDown} className="splitter-x" style={{ width: 4, cursor: "col-resize", background: c.splitter, flexShrink: 0 }} />
            </>
          )}

          {/* Center: canvas tabs + canvas */}
          <div style={{ flex: 1, display: "flex", flexDirection: "column", overflow: "hidden", background: c.bg, minWidth: 0, minHeight: 0 }}>
            <div style={{ display: "flex", gap: 2, padding: "0 10px", borderBottom: `1px solid ${c.border}`, background: c.bg2, flexShrink: 0 }}>
              {CANVAS_TABS.map((tab) => {
                const on = canvasTab === tab.id;
                const shortcut = { schematic: "Esc", pcb: "W", wiring: "E", sim: "M", firmware: "F", hil: "H", json: "J", bom: "B" }[tab.id];
                return (
                  <div key={tab.id} onClick={() => setCanvasTab(tab.id)}
                    title={shortcut ? `Keyboard: ${shortcut}` : undefined}
                    style={{ padding: "10px 16px", fontSize: 12, fontWeight: on ? 600 : 500, color: on ? c.cyan : c.textMuted, cursor: "pointer", borderBottom: on ? `2px solid ${c.cyan}` : "2px solid transparent", transition: "all 0.15s" }}>
                    {tab.label}
                    {shortcut && <span style={{ marginLeft: 5, fontSize: 9, color: c.textDim, background: c.bg3, padding: "1px 4px", borderRadius: 3, fontFamily: FONT_MONO }}>{shortcut}</span>}
                  </div>
                );
              })}
            </div>

            <div style={{ flex: 1, overflow: "hidden", position: "relative" }}>
              <ErrorBoundary label={canvasTab + " view"} key={canvasTab}>
              {canvasTab === "schematic" && <SchematicEditor doc={doc} onDocChange={handleDocChange} result={result} loading={loading} onCursor={handleCursor} onSelect={handleSelect} focusRef={focus ? { id: focus.id, n: focus.n } : null} />}
              {canvasTab === "pcb" && <PcbView result={result} onDelete={deleteComponent} onCursor={handleCursor} onSelect={handleSelect} focusPart={focus ? { part: focus.part, n: focus.n } : null} />}
              {canvasTab === "wiring" && <WiringHarnessView components={result?.components || []} connections={result?.connection_graph || []} systemDesign={result?.schematic || {}} loading={loading} />}
              {canvasTab === "sim" && <WaveformViewer components={result?.components || []} connections={result?.connection_graph || []} loading={loading} />}
              {canvasTab === "firmware" && <FirmwareView components={result?.components || []} connections={result?.connection_graph || []} loading={loading} />}
              {canvasTab === "hil" && <HilTestView components={result?.components || []} connections={result?.connection_graph || []} config={result?.intent || {}} loading={loading} />}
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
              <ErrorBoundary label="right dock">
                <div style={{ width: right.size, flexShrink: 0, borderLeft: `1px solid ${c.border}`, overflow: "hidden" }}>
                  <RightDock
                    ercCount={result?.erc_issues?.length || 0}
                    copilotCount={result?.erc_issues?.length || 0}
                    chat={<FluxAIPanel prompt={prompt} setPrompt={setPrompt} onSend={handleSend} loading={loading} result={result} error={error} messages={messages} onMessagesChange={setMessages} currentDesign={result} backendUrl={API_URL} />}
                    inspector={<Inspector sel={selInfo} result={result} />}
                    copilot={<CopilotPanel
                      components={result?.components || []}
                      connections={(result?.connection_graph || result?.connections || [])}
                      ercIssues={result?.erc_issues || []}
                      onApplyFix={handleApplyFix}
                      onSelectRef={(ref) => setSelInfo({ ref, partNumber: ref, category: '', pins: 0, role: '' })}
                      onSubstitute={handleSubstitute}
                    />}
                  />
                </div>
              </ErrorBoundary>
            </>
          )}
        </div>

        {/* Status bar spans full width */}
        <StatusBar result={result} loading={loading} error={error} activeTab={activeTabLabel} cursor={cursor} />

        <ComponentFetcher open={fetcherOpen} onClose={() => setFetcherOpen(false)} onAdd={addComponent} />

        <ProjectsModal open={projectsOpen} onClose={() => setProjectsOpen(false)} onLoad={loadProject} showToast={showToast} />

        <ExportDialog open={exportOpen} onClose={() => setExportOpen(false)} projectId={result?.project_id} title={result?.title} showToast={showToast} />

        {/* Templates picker */}
        {templatesOpen && (
          <>
            <div onClick={() => setTemplatesOpen(false)} style={{ position: "fixed", inset: 0, background: "rgba(0,0,0,0.6)", zIndex: 120 }} />
            <div style={{ position: "fixed", top: "50%", left: "50%", transform: "translate(-50%,-50%)", width: 520, maxWidth: "94vw", background: c.bg2, border: `1px solid ${c.border}`, borderRadius: 14, boxShadow: "0 20px 60px rgba(0,0,0,0.6)", zIndex: 121, padding: 20, fontFamily: FONT_SANS, color: c.text }}>
              <div style={{ display: "flex", alignItems: "center", gap: 10, marginBottom: 14 }}>
                <span style={{ fontSize: 16 }}>\u2B50</span>
                <div style={{ flex: 1 }}>
                  <div style={{ fontSize: 14, fontWeight: 700 }}>Templates</div>
                  <div style={{ fontSize: 11, color: c.textDim }}>Pick a starting point — it fills the chat prompt</div>
                </div>
                <button onClick={() => setTemplatesOpen(false)} style={{ background: "transparent", border: "none", color: c.textMuted, fontSize: 20, cursor: "pointer", lineHeight: 1 }}>\u00D7</button>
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
            {toast.kind === "ok" ? "\u2713 " : toast.kind === "err" ? "\u26A0 " : "\u2139 "}{toast.msg}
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

// Small version-history popup shown near the undo/redo buttons.
const HistoryDropdown = memo(function HistoryDropdown({ history, historyIdx, gotoIndex }: { history: Snap[]; historyIdx: number; gotoIndex: (i: number) => void }) {
  const [open, setOpen] = useState(false);
  const ref = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (!open) return;
    const onClick = (e: MouseEvent) => { if (ref.current && !ref.current.contains(e.target as Node)) setOpen(false); };
    document.addEventListener('mousedown', onClick);
    return () => document.removeEventListener('mousedown', onClick);
  }, [open]);
  return (
    <div ref={ref} style={{ position: 'relative', display: 'inline-block' }}>
      <button onClick={() => setOpen((v) => !v)} title="Version history"
        style={{ height: 30, padding: '0 8px', borderRadius: 6, border: `1px solid ${c.border}`, background: c.card2, color: c.textMuted, fontSize: 10, cursor: 'pointer', fontFamily: FONT_MONO, whiteSpace: 'nowrap', display: 'flex', alignItems: 'center', gap: 4 }}>
        <span style={{ color: c.cyan, fontWeight: 700 }}>{historyIdx + 1}</span>/<span style={{ color: c.textDim }}>{history.length}</span>
      </button>
      {open && (
        <div style={{ position: 'absolute', top: 36, left: 0, minWidth: 260, maxHeight: 320, overflow: 'auto', background: c.bg2, border: `1px solid ${c.border}`, borderRadius: 8, boxShadow: '0 6px 28px rgba(0,0,0,0.45)', backdropFilter: 'blur(8px)', padding: '4px', zIndex: 999 }}>
          {history.map((snap, i) => {
            const isCurrent = i === historyIdx;
            const rel = i === historyIdx ? '← current' : i < historyIdx ? `← undo ${historyIdx - i}` : `→ redo ${i - historyIdx}`;
            return (
              <button key={i} onClick={() => { gotoIndex(i); setOpen(false); }}
                style={{ display: 'flex', flexDirection: 'column', width: '100%', background: isCurrent ? c.cyanGlow : 'transparent', border: `1px solid ${isCurrent ? c.cyan + '55' : 'transparent'}`, borderRadius: 6, padding: '6px 10px', cursor: 'pointer', textAlign: 'left', gap: 2 }}
                onMouseEnter={(e) => { if (!isCurrent) e.currentTarget.style.background = c.card2; }} onMouseLeave={(e) => { if (!isCurrent) e.currentTarget.style.background = 'transparent'; }}>
                <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                  <span style={{ fontSize: 11, fontWeight: 600, color: isCurrent ? c.cyan : c.text }}>{snap.label || `State ${i + 1}`}</span>
                  <span style={{ fontSize: 9, color: c.textDim, fontFamily: FONT_MONO }}>{rel}</span>
                </div>
                <div style={{ display: 'flex', gap: 6, fontSize: 9, color: c.textMuted }}>
                  <span>{snap.doc?.instances?.length || 0} parts</span>
                  <span>·</span>
                  <span>{snap.doc?.wires?.length || 0} nets</span>
                  <span>·</span>
                  <span>{new Date(snap.ts).toLocaleTimeString()}</span>
                </div>
              </button>
            );
          })}
        </div>
      )}
    </div>
  );
});