import { useState, useCallback, memo } from "react";
import { c, FONT_MONO } from "../../theme";

type Props = {
  components: any[];
  connections: any[];
  config?: any;
  loading?: boolean;
};

type TestStep = {
  name: string;
  description: string;
  category: string;
  command: string;
  expected: string;
  timeout_ms: number;
  severity: string;
  pass_criteria: string;
  status: string;
};

const SEV_COLOR: Record<string, string> = { critical: c.red, warning: c.yellow || "#ffd93d", info: c.cyan };
const CAT_ICON: Record<string, string> = { power: "⚡", motor: "⚙️", sensor: "📡", comm: "🔗" };

function HilTestViewInner({ components, connections, config, loading }: Props) {
  const [steps, setSteps] = useState<TestStep[]>([]);
  const [report, setReport] = useState("");
  const [generating, setGenerating] = useState(false);
  const [running, setRunning] = useState(false);
  const [error, setError] = useState("");
  const [activeStep, setActiveStep] = useState(-1);

  const generate = useCallback(async () => {
    setGenerating(true);
    setError("");
    try {
      const API = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";
      const resp = await fetch(`${API}/v5/robotics/hil-test`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ components, connections, config: config || {} }),
      });
      if (!resp.ok) throw new Error(`HTTP ${resp.status}`);
      const data = await resp.json();
      setSteps(data.sequence.steps || []);
      setReport(data.report || "");
    } catch (e: any) {
      setError(e.message || "Failed to generate test sequence");
    } finally {
      setGenerating(false);
    }
  }, [components, connections, config]);

  const simulateRun = useCallback(async () => {
    setRunning(true);
    setActiveStep(0);
    const updated = [...steps];
    for (let i = 0; i < updated.length; i++) {
      setActiveStep(i);
      updated[i] = { ...updated[i], status: "running" };
      setSteps([...updated]);
      await new Promise(r => setTimeout(r, 150));
      const pass = Math.random() > (updated[i].severity === "critical" ? 0.05 : 0.15);
      updated[i] = { ...updated[i], status: pass ? "pass" : "fail" };
      setSteps([...updated]);
    }
    setActiveStep(-1);
    setRunning(false);
  }, [steps]);

  const passCount = steps.filter(s => s.status === "pass").length;
  const failCount = steps.filter(s => s.status === "fail").length;
  const totalMs = steps.reduce((sum, s) => sum + s.timeout_ms, 0);

  if (loading || generating) {
    return <div style={{ padding: 40, color: c.textMuted, fontSize: 14, textAlign: "center" }}>{generating ? "Generating test sequence..." : "Loading..."}</div>;
  }

  if (steps.length === 0 && !error) {
    return (
      <div style={{ padding: 40, color: c.textMuted, fontSize: 14, textAlign: "center" }}>
        {components.length === 0 ? "No components to test." : "Generate a hardware test sequence from your design."}
        {components.length > 0 && (
          <button onClick={generate} style={{ display: "block", margin: "12px auto 0", padding: "8px 20px", borderRadius: 8, border: "none", background: `linear-gradient(135deg, ${c.cyan}, ${c.purple})`, color: "#fff", fontSize: 13, fontWeight: 600, cursor: "pointer" }}>
            Generate Test Sequence
          </button>
        )}
      </div>
    );
  }

  return (
    <div style={{ height: "100%", display: "flex", flexDirection: "column", background: c.bg }}>
      {/* Toolbar */}
      <div style={{ display: "flex", alignItems: "center", gap: 8, padding: "8px 14px", borderBottom: `1px solid ${c.border}`, background: c.bg2, flexShrink: 0 }}>
        <span style={{ fontSize: 13, fontWeight: 600, color: c.text2 }}>HIL Test Sequence</span>
        <span style={{ fontSize: 10, color: c.textDim, fontFamily: FONT_MONO }}>{steps.length} steps · {(totalMs / 1000).toFixed(1)}s</span>
        {steps.length > 0 && (
          <>
            <button onClick={simulateRun} disabled={running} style={{ marginLeft: "auto", padding: "4px 14px", borderRadius: 5, border: `1px solid ${c.border}`, background: running ? c.bg3 : c.bgCard, color: running ? c.textDim : c.green, fontSize: 11, fontWeight: 600, cursor: running ? "default" : "pointer" }}>
              {running ? "Running..." : "▶ Run Tests"}
            </button>
            <button onClick={generate} style={{ padding: "4px 14px", borderRadius: 5, border: `1px solid ${c.border}`, background: c.bgCard, color: c.textMuted, fontSize: 11, cursor: "pointer" }}>Regenerate</button>
          </>
        )}
      </div>

      {error && <div style={{ padding: "8px 14px", color: c.red, fontSize: 12, background: `${c.red}10` }}>{error}</div>}

      {/* Results summary */}
      {steps.some(s => s.status !== "pending") && (
        <div style={{ display: "flex", gap: 16, padding: "8px 14px", borderBottom: `1px solid ${c.border}`, background: c.bg3, flexShrink: 0, fontSize: 12 }}>
          <span style={{ color: c.green }}>✅ {passCount} passed</span>
          {failCount > 0 && <span style={{ color: c.red }}>❌ {failCount} failed</span>}
          <span style={{ color: c.textDim }}>{steps.length - passCount - failCount} pending</span>
          {failCount === 0 && passCount === steps.length && <span style={{ color: c.green, fontWeight: 700 }}>ALL TESTS PASSED</span>}
        </div>
      )}

      {/* Test steps */}
      <div style={{ flex: 1, overflow: "auto", padding: "8px 14px" }}>
        {steps.map((step, i) => {
          const isActive = i === activeStep;
          const statusColor = step.status === "pass" ? c.green : step.status === "fail" ? c.red : step.status === "running" ? c.yellow || "#ffd93d" : c.textDim;
          return (
            <div key={i} style={{
              display: "flex", alignItems: "flex-start", gap: 10, padding: "8px 10px", marginBottom: 4,
              borderRadius: 6, border: `1px solid ${isActive ? c.cyan : "transparent"}`,
              background: isActive ? `${c.cyan}10` : step.status === "fail" ? `${c.red}08` : "transparent",
              transition: "all 0.2s",
            }}>
              <span style={{ fontSize: 14, marginTop: 1 }}>{CAT_ICON[step.category] || "🔧"}</span>
              <div style={{ flex: 1, minWidth: 0 }}>
                <div style={{ display: "flex", alignItems: "center", gap: 6 }}>
                  <span style={{ fontSize: 12, fontWeight: 600, color: c.text2 }}>{step.name}</span>
                  <span style={{ fontSize: 9, padding: "1px 5px", borderRadius: 3, background: `${SEV_COLOR[step.severity] || c.textDim}20`, color: SEV_COLOR[step.severity] || c.textDim }}>{step.severity}</span>
                  {step.timeout_ms > 0 && <span style={{ fontSize: 9, color: c.textDim }}>{step.timeout_ms}ms</span>}
                </div>
                <div style={{ fontSize: 11, color: c.textMuted, marginTop: 2 }}>{step.description}</div>
                <div style={{ fontSize: 10, fontFamily: FONT_MONO, color: c.textDim, marginTop: 3, background: c.bg3, padding: "3px 6px", borderRadius: 3, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>{step.command}</div>
              </div>
              <div style={{ width: 20, textAlign: "center", color: statusColor, fontSize: 14, fontWeight: 700, flexShrink: 0, marginTop: 2 }}>
                {step.status === "pass" ? "✓" : step.status === "fail" ? "✗" : step.status === "running" ? "⟳" : "·"}
              </div>
            </div>
          );
        })}
      </div>

      {/* Report */}
      {report && (
        <div style={{ borderTop: `1px solid ${c.border}`, padding: "8px 14px", maxHeight: 200, overflow: "auto" }}>
          <div style={{ fontSize: 10, fontWeight: 600, color: c.textDim, marginBottom: 4 }}>ARDUINO TEST CODE</div>
          <pre style={{ margin: 0, fontSize: 10, lineHeight: 1.4, fontFamily: FONT_MONO, color: c.text2, whiteSpace: "pre-wrap" }}>
            {report.split("```cpp")[1]?.split("```")[0]?.trim() || ""}
          </pre>
        </div>
      )}
    </div>
  );
}

export const HilTestView = memo(HilTestViewInner);
