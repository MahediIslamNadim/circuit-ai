import { useState, useEffect, useCallback, memo } from "react";
import { c, FONT_MONO } from "../../theme";

type Props = {
  components: any[];
  connections: any[];
  loading?: boolean;
};

type FirmwareFile = { name: string; code: string };

const LANG_MAP: Record<string, string> = {
  ".ino": "arduino", ".cpp": "cpp", ".h": "c++",
  ".launch.py": "python", ".urdf": "xml", ".proto": "vrml",
};

function FirmwareViewInner({ components, connections, loading }: Props) {
  const [files, setFiles] = useState<FirmwareFile[]>([]);
  const [activeIdx, setActiveIdx] = useState(0);
  const [generating, setGenerating] = useState(false);
  const [error, setError] = useState("");
  const [copied, setCopied] = useState(false);

  const generate = useCallback(async () => {
    setGenerating(true);
    setError("");
    try {
      const API = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";
      const resp = await fetch(`${API}/api/v5/robotics/firmware`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          robotType: "diff_drive",
          motorCount: components.filter(c => c.category === "motor_driver" || c.category === "esc").length || 2,
          hasImu: components.some(c => c.category === "imu"),
          hasEncoders: components.some(c => c.category === "encoder" || c.role?.includes("encoder")),
          sensors: components.filter(c => ["sensor", "barometer", "gps", "lidar"].includes(c.category)).map(c => c.category),
          mcu: components.find(c => c.category === "mcu")?.part_number || "ESP32",
          voltage: 12,
        }),
      });
      if (!resp.ok) throw new Error(`HTTP ${resp.status}`);
      const data = await resp.json();
      const fw = data.firmware || {};
      setFiles(Object.entries(fw).map(([name, code]) => ({ name, code: code as string })));
      setActiveIdx(0);
    } catch (e: any) {
      setError(e.message || "Failed to generate firmware");
    } finally {
      setGenerating(false);
    }
  }, [components]);

  useEffect(() => {
    if (components.length && connections.length && files.length === 0 && !loading && !generating) {
      generate();
    }
  }, [components, connections, loading]);

  const active = files[activeIdx];
  const lines = active ? active.code.split("\n") : [];
  const lang = active ? LANG_MAP[Object.keys(LANG_MAP).find(k => active.name.endsWith(k)) || ""] || "text" : "text";

  const copy = async () => {
    if (!active) return;
    try { await navigator.clipboard.writeText(active.code); setCopied(true); setTimeout(() => setCopied(false), 1500); } catch {}
  };

  const download = () => {
    if (!active) return;
    const blob = new Blob([active.code], { type: "text/plain" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a"); a.href = url; a.download = active.name; a.click();
    URL.revokeObjectURL(url);
  };

  const downloadAll = () => {
    files.forEach((f) => {
      const blob = new Blob([f.code], { type: "text/plain" });
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a"); a.href = url; a.download = f.name; a.click();
      URL.revokeObjectURL(url);
    });
  };

  if (loading || generating) {
    return <div style={{ padding: 40, color: c.textMuted, fontSize: 14, textAlign: "center" }}>{generating ? "Generating firmware..." : "Loading..."}</div>;
  }

  if (error) {
    return <div style={{ padding: 40, color: c.red, fontSize: 14, textAlign: "center" }}>{error}<br /><button onClick={generate} style={{ marginTop: 12, padding: "6px 16px", borderRadius: 6, border: `1px solid ${c.border}`, background: c.bgCard, color: c.text, cursor: "pointer" }}>Retry</button></div>;
  }

  if (!files.length) {
    return (
      <div style={{ padding: 40, color: c.textMuted, fontSize: 14, textAlign: "center" }}>
        {components.length === 0 ? "No components to generate firmware for." : "Click Generate to produce firmware."}
        {components.length > 0 && <button onClick={generate} style={{ display: "block", margin: "12px auto 0", padding: "8px 20px", borderRadius: 8, border: "none", background: `linear-gradient(135deg, ${c.cyan}, ${c.purple})`, color: "#fff", fontSize: 13, fontWeight: 600, cursor: "pointer" }}>Generate Firmware</button>}
      </div>
    );
  }

  return (
    <div style={{ height: "100%", display: "flex", flexDirection: "column", background: c.bg }}>
      {/* Tab bar */}
      <div style={{ display: "flex", alignItems: "center", gap: 2, padding: "6px 10px", borderBottom: `1px solid ${c.border}`, background: c.bg2, flexShrink: 0, overflowX: "auto" }}>
        {files.map((f, i) => (
          <button key={f.name} onClick={() => setActiveIdx(i)} style={{
            padding: "4px 12px", borderRadius: 5, border: `1px solid ${i === activeIdx ? c.cyan : "transparent"}`,
            background: i === activeIdx ? `${c.cyan}15` : "transparent",
            color: i === activeIdx ? c.cyan : c.textMuted, fontSize: 11, fontFamily: FONT_MONO,
            cursor: "pointer", whiteSpace: "nowrap", fontWeight: i === activeIdx ? 600 : 400,
          }}>{f.name}</button>
        ))}
        <div style={{ flex: 1 }} />
        <span style={{ fontSize: 9.5, fontWeight: 700, textTransform: "uppercase", letterSpacing: 0.5, color: c.purple, background: `${c.purple}15`, border: `1px solid ${c.purple}30`, borderRadius: 5, padding: "2px 7px", marginLeft: 4 }}>{lang}</span>
      </div>

      {/* Toolbar */}
      <div style={{ display: "flex", alignItems: "center", gap: 8, padding: "4px 10px", borderBottom: `1px solid ${c.border}`, background: c.bg3, flexShrink: 0 }}>
        <button onClick={copy} style={{ padding: "3px 10px", borderRadius: 4, border: `1px solid ${c.border}`, background: c.bgCard, color: c.textMuted, fontSize: 10, cursor: "pointer" }}>{copied ? "Copied!" : "Copy"}</button>
        <button onClick={download} style={{ padding: "3px 10px", borderRadius: 4, border: `1px solid ${c.border}`, background: c.bgCard, color: c.textMuted, fontSize: 10, cursor: "pointer" }}>Download</button>
        <button onClick={downloadAll} style={{ padding: "3px 10px", borderRadius: 4, border: `1px solid ${c.border}`, background: c.bgCard, color: c.textMuted, fontSize: 10, cursor: "pointer" }}>Download All</button>
        <button onClick={generate} style={{ padding: "3px 10px", borderRadius: 4, border: `1px solid ${c.border}`, background: c.bgCard, color: c.textMuted, fontSize: 10, cursor: "pointer" }}>Regenerate</button>
        <span style={{ marginLeft: "auto", fontSize: 10, color: c.textDim }}>{lines.length} lines · {(active?.code.length || 0) / 1024 > 1 ? `${((active?.code.length || 0) / 1024).toFixed(1)}KB` : `${(active?.code.length || 0)}B`}</span>
      </div>

      {/* Code */}
      <div style={{ flex: 1, overflow: "auto" }}>
        <pre style={{ margin: 0, padding: "10px 14px", fontSize: 11, lineHeight: 1.5, fontFamily: FONT_MONO, color: c.text2, whiteSpace: "pre" }}>
          {lines.map((line, i) => (
            <div key={i} style={{ display: "flex" }}>
              <span style={{ width: 40, textAlign: "right", paddingRight: 12, color: c.textDim, userSelect: "none", flexShrink: 0 }}>{i + 1}</span>
              <span style={{ whiteSpace: "pre" }}>{line}</span>
            </div>
          ))}
        </pre>
      </div>
    </div>
  );
}

export const FirmwareView = memo(FirmwareViewInner);
