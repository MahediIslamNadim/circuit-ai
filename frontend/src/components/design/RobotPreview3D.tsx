import { useState, useCallback, useRef, useEffect, memo, useMemo } from "react";
import { c, FONT_MONO } from "../../theme";

type Motor = {
  id: string;
  name: string;
  type: string;
  diameter_mm: number;
  length_mm: number;
  shaft_diameter_mm?: number;
  torque_nm?: number;
  rpm?: number;
  position_mm?: { x: number; y: number; z: number };
  rotation?: { roll: number; pitch: number; yaw: number };
};

type Sensor = {
  id: string;
  name: string;
  type: string;
  position_mm?: { x: number; y: number; z: number };
};

type FramePart = {
  id: string;
  shape: "box" | "cylinder" | "sphere" | "wedge";
  position_mm: { x: number; y: number; z: number };
  size_mm: { x: number; y: number; z: number };
  color: string;
  label?: string;
};

type RobotConfig = {
  name: string;
  type: string;
  wheelbase_mm?: number;
  width_mm?: number;
  height_mm?: number;
  depth_mm?: number;
  wheel_diameter_mm?: number;
  motor_count?: number;
  servo_count?: number;
  voltage?: number;
  has_imu?: boolean;
  has_encoders?: boolean;
};

type KinematicsState = {
  timestamp_ms: number;
  motor_positions_rad: number[];
  servo_positions_deg: number[];
  linear_velocity_mps: number;
  angular_velocity_rads: number;
};

type Props = {
  config?: RobotConfig;
  motors?: Motor[];
  sensors?: Sensor[];
  frame?: FramePart[];
  kinematics?: KinematicsState;
  selectedPart?: string;
  onSelectPart?: (id: string) => void;
};

// ── Isometric projection ──────────────────────────────────────────────
const COS30 = Math.cos(Math.PI / 6);
const SIN30 = 0.5;
const SCALE = 2.5;

function isoProject(
  x: number, y: number, z: number,
  pan: { x: number; y: number }, zoom: number, rotDeg: number = 0
): { x: number; y: number } {
  const k = SCALE * zoom;
  // Apply Y-axis rotation
  const rad = (rotDeg * Math.PI) / 180;
  const cosR = Math.cos(rad);
  const sinR = Math.sin(rad);
  const rx = x * cosR - y * sinR;
  const ry = x * sinR + y * cosR;
  return {
    x: (rx - ry) * COS30 * k + pan.x,
    y: ((rx + ry) * SIN30 - z) * k + pan.y,
  };
}

// ── Geometry helpers ──────────────────────────────────────────────────
function isoBox(
  ox: number, oy: number, oz: number,
  sx: number, sy: number, sz: number,
  pan: { x: number; y: number }, zoom: number, rot: number = 0
): string[] {
  const P = (x: number, y: number, z: number) =>
    isoProject(x + ox, y + oy, z + oz, pan, zoom, rot);
  const p = [
    P(0, 0, 0), P(sx, 0, 0), P(sx, sy, 0), P(0, sy, 0),
    P(0, 0, sz), P(sx, 0, sz), P(sx, sy, sz), P(0, sy, sz),
  ];
  return [
    // top
    [p[4], p[5], p[6], p[7]],
    // left
    [p[0], p[4], p[7], p[3]],
    // right
    [p[1], p[2], p[6], p[5]],
  ].map((pts) => pts.map((pt) => `${pt.x},${pt.y}`).join(" "));
}

function isoCylinder(
  cx: number, cy: number, z0: number, z1: number, r: number,
  segs: number, pan: { x: number; y: number }, zoom: number, rot: number = 0
): { top: string; bottom: string; sides: string[] } {
  const circle = (z: number) =>
    Array.from({ length: segs }, (_, i) => {
      const a = (i / segs) * Math.PI * 2;
      return isoProject(cx + Math.cos(a) * r, cy + Math.sin(a) * r, z, pan, zoom, rot);
    });
  const top = circle(z1);
  const bot = circle(z0);
  const topStr = top.map((p) => `${p.x},${p.y}`).join(" ");
  const botStr = bot.map((p) => `${p.x},${p.y}`).join(" ");
  const sides: string[] = [];
  for (let i = 0; i < segs; i++) {
    const j = (i + 1) % segs;
    sides.push(`${top[i].x},${top[i].y} ${top[j].x},${top[j].y} ${bot[j].x},${bot[j].y} ${bot[i].x},${bot[i].y}`);
  }
  return { top: topStr, bottom: botStr, sides };
}

// ── Default robot frame builder ───────────────────────────────────────
function buildDefaultFrame(cfg: RobotConfig, motors: Motor[], sensors: Sensor[]): FramePart[] {
  const parts: FramePart[] = [];
  const wb = cfg.wheelbase_mm || 180;
  const w = cfg.width_mm || 140;
  const h = cfg.height_mm || 40;
  const d = cfg.depth_mm || 100;

  // Base plate
  parts.push({ id: "base", shape: "box", position_mm: { x: -w / 2, y: -d / 2, z: -h }, size_mm: { x: w, y: d, z: h * 0.3 }, color: "#4a5568", label: "Base Plate" });

  // Top plate
  parts.push({ id: "top", shape: "box", position_mm: { x: -w / 2, y: -d / 2, z: 0 }, size_mm: { x: w, y: d, z: h * 0.25 }, color: "#2d3748", label: "Top Plate" });

  // Wheels
  const wheelR = (cfg.wheel_diameter_mm || 60) / 2;
  const wheelW = 20;
  for (let i = 0; i < (cfg.motor_count || 2); i++) {
    const side = i % 2 === 0 ? -1 : 1;
    const yPos = i < 2 ? -wb / 2 : wb / 2;
    parts.push({
      id: `wheel_${i}`, shape: "cylinder",
      position_mm: { x: -wheelR, y: yPos - wheelW / 2, z: -h - wheelR },
      size_mm: { x: wheelR * 2, y: wheelW, z: wheelR * 2 },
      color: "#1a202c", label: `Wheel ${i + 1}`,
    });
  }

  // Motors (attach to wheels)
  motors.forEach((m, i) => {
    const side = i % 2 === 0 ? -1 : 1;
    const yPos = i < 2 ? -wb / 2 : wb / 2;
    const pos = m.position_mm || { x: side * (w / 2 - m.diameter_mm / 2 - 10), y: yPos, z: -h * 0.65 };
    parts.push({
      id: m.id, shape: "cylinder",
      position_mm: { x: pos.x - m.diameter_mm / 2, y: pos.y - m.length_mm / 2, z: pos.z },
      size_mm: { x: m.diameter_mm, y: m.length_mm, z: m.diameter_mm },
      color: i % 2 === 0 ? c.cyan : c.blue, label: m.name,
    });
  });

  // Sensors
  sensors.forEach((s, i) => {
    const pos = s.position_mm || { x: 0, y: -(d / 2 - 10), z: 5 };
    parts.push({
      id: s.id, shape: "box",
      position_mm: { x: pos.x - 8, y: pos.y - 5, z: pos.z - 3 },
      size_mm: { x: 16, y: 10, z: 6 },
      color: s.type === "imu" ? c.green : s.type === "lidar" ? c.orange : c.purple, label: s.name,
    });
  });

  // MCU board
  parts.push({ id: "mcu", shape: "box", position_mm: { x: -20, y: -15, z: h * 0.25 }, size_mm: { x: 40, y: 30, z: h * 0.2 }, color: c.cyan, label: "MCU" });

  return parts;
}

// ── Main Component ────────────────────────────────────────────────────
function RobotPreview3DInner({
  config, motors = [], sensors = [], frame, kinematics,
  selectedPart, onSelectPart,
}: Props) {
  const [pan, setPan] = useState({ x: 300, y: 250 });
  const [zoom, setZoom] = useState(1);
  const [dragging, setDragging] = useState(false);
  const [rotating, setRotating] = useState(false);
  const [rot, setRot] = useState(0);
  const dragRef = useRef({ sx: 0, sy: 0, px: 0, py: 0, rot: 0 });
  const svgRef = useRef<SVGSVGElement>(null);

  const cfg: RobotConfig = config || { name: "Robot", type: "diff_drive" };
  const parts = useMemo(
    () => frame || buildDefaultFrame(cfg, motors, sensors),
    [frame, cfg, motors, sensors]
  );

  // Apply kinematics: wheel rotation → wheel parts
  const animatedParts = useMemo(() => {
    if (!kinematics) return parts;
    const t = kinematics.timestamp_ms / 1000;
    return parts.map((p) => {
      if (p.id.startsWith("wheel_")) {
        // Spin animation via color shift
        const angle = (kinematics.motor_positions_rad?.[0] || 0) * (180 / Math.PI);
        return { ...p, color: `hsl(${210 + angle % 360}, 70%, 30%)` };
      }
      return p;
    });
  }, [parts, kinematics]);

  // Sort by depth (painter's algorithm)
  const sorted = useMemo(() => {
    const P = (p: FramePart) => {
      const cx = p.position_mm.x + p.size_mm.x / 2;
      const cy = p.position_mm.y + p.size_mm.y / 2;
      const cz = p.position_mm.z + p.size_mm.z / 2;
      return isoProject(cx, cy, cz, { x: 0, y: 0 }, 1, rot);
    };
    return [...animatedParts].sort((a, b) => P(a).y - P(b).y);
  }, [animatedParts, rot]);

  const P = useCallback(
    (x: number, y: number, z: number) => isoProject(x, y, z, pan, zoom, rot),
    [pan, zoom]
  );

  // Mouse handlers
  const onMouseDown = useCallback((e: React.MouseEvent) => {
    if (e.button === 1 || e.altKey) {
      setRotating(true);
      dragRef.current = { sx: e.clientX, sy: e.clientY, px: pan.x, py: pan.y, rot };
    } else if (e.button === 0) {
      setDragging(true);
      dragRef.current = { sx: e.clientX, sy: e.clientY, px: pan.x, py: pan.y, rot };
    }
  }, [pan, rot]);

  const onMouseMove = useCallback((e: React.MouseEvent) => {
    const dx = e.clientX - dragRef.current.sx;
    const dy = e.clientY - dragRef.current.sy;
    if (rotating) {
      setRot(dragRef.current.rot + dx * 0.5);
      setPan({ x: dragRef.current.px, y: dragRef.current.py + dy });
    } else if (dragging) {
      setPan({ x: dragRef.current.px + dx, y: dragRef.current.py + dy });
    }
  }, [rotating, dragging]);

  const onMouseUp = useCallback(() => { setDragging(false); setRotating(false); }, []);

  const onWheel = useCallback((e: React.WheelEvent) => {
    setZoom((z) => Math.max(0.3, Math.min(3, z - e.deltaY * 0.001)));
  }, []);

  return (
    <div style={{ width: "100%", height: "100%", background: c.bg, position: "relative", userSelect: "none" }}>
      {/* Toolbar */}
      <div style={{ position: "absolute", top: 12, left: 12, zIndex: 10, display: "flex", gap: 6 }}>
        <button onClick={() => setZoom((z) => Math.min(3, z + 0.2))} style={tbBtn}>+</button>
        <button onClick={() => setZoom((z) => Math.max(0.3, z - 0.2))} style={tbBtn}>−</button>
        <button onClick={() => { setZoom(1); setPan({ x: 300, y: 250 }); }} style={tbBtn}>Fit</button>
        <span style={{ color: c.textDim, fontSize: 11, alignSelf: "center" }}>
          zoom {(zoom * 100).toFixed(0)}%
        </span>
      </div>

      {/* Info panel */}
      <div style={{ position: "absolute", top: 12, right: 12, zIndex: 10, background: `${c.bgCard}ee`, border: `1px solid ${c.border}`, borderRadius: 8, padding: "10px 14px", minWidth: 160 }}>
        <div style={{ fontSize: 13, fontWeight: 700, color: "#fff", marginBottom: 6 }}>{cfg.name}</div>
        <InfoRow label="Type" value={cfg.type.replace("_", " ")} />
        <InfoRow label="Wheelbase" value={cfg.wheelbase_mm ? `${cfg.wheelbase_mm}mm` : "—"} />
        <InfoRow label="Motors" value={String(motors.length || cfg.motor_count || 0)} />
        <InfoRow label="Sensors" value={String(sensors.length)} />
        <InfoRow label="Voltage" value={cfg.voltage ? `${cfg.voltage}V` : "—"} />
        {kinematics && (
          <>
            <div style={{ height: 1, background: c.border, margin: "6px 0" }} />
            <InfoRow label="Velocity" value={`${(kinematics.linear_velocity_mps * 100).toFixed(0)} cm/s`} />
            <InfoRow label="Angular" value={`${(kinematics.angular_velocity_rads * 180 / Math.PI).toFixed(0)} °/s`} />
          </>
        )}
      </div>

      {/* SVG Canvas */}
      <svg
        ref={svgRef}
        width="100%" height="100%"
        style={{ cursor: dragging ? "grabbing" : rotating ? "move" : "grab" }}
        onMouseDown={onMouseDown}
        onMouseMove={onMouseMove}
        onMouseUp={onMouseUp}
        onMouseLeave={onMouseUp}
        onWheel={onWheel}
      >
        <defs>
          <radialGradient id="r3d-lit" cx="40%" cy="35%" r="70%">
            <stop offset="0%" stopColor="rgba(255,255,255,0.25)" />
            <stop offset="100%" stopColor="rgba(255,255,255,0)" />
          </radialGradient>
          <filter id="r3d-shadow" x="-20%" y="-20%" width="140%" height="140%">
            <feDropShadow dx="2" dy="4" stdDeviation="3" floodOpacity="0.35" />
          </filter>
        </defs>

        {/* Ground grid */}
        {(() => {
          const gridSize = 200;
          const step = 20;
          const lines: string[] = [];
          for (let i = -gridSize; i <= gridSize; i += step) {
            const a = P(i, -gridSize, 0), b = P(i, gridSize, 0);
            lines.push(`${a.x},${a.y} ${b.x},${b.y}`);
            const c2 = P(-gridSize, i, 0), d = P(gridSize, i, 0);
            lines.push(`${c2.x},${c2.y} ${d.x},${d.y}`);
          }
          return lines.map((pts, i) => (
            <polyline key={`grid-${i}`} points={pts} stroke={c.border} strokeWidth={0.5} opacity={0.3} fill="none" />
          ));
        })()}

        {/* Axes */}
        {(() => {
          const o = P(0, 0, 0);
          const x = P(50, 0, 0), y = P(0, 50, 0), z = P(0, 0, 50);
          return (
            <>
              <line x1={o.x} y1={o.y} x2={x.x} y2={x.y} stroke={c.red} strokeWidth={2} />
              <text x={x.x + 5} y={x.y} fill={c.red} fontSize={10} fontFamily={FONT_MONO}>X</text>
              <line x1={o.x} y1={o.y} x2={y.x} y2={y.y} stroke={c.green} strokeWidth={2} />
              <text x={y.x + 5} y={y.y} fill={c.green} fontSize={10} fontFamily={FONT_MONO}>Y</text>
              <line x1={o.x} y1={o.y} x2={z.x} y2={z.y} stroke={c.blue} strokeWidth={2} />
              <text x={z.x + 5} y={z.y} fill={c.blue} fontSize={10} fontFamily={FONT_MONO}>Z</text>
            </>
          );
        })()}

        {/* Robot parts */}
        {sorted.map((part) => {
          const ox = part.position_mm.x;
          const oy = part.position_mm.y;
          const oz = part.position_mm.z;
          const sx = part.size_mm.x;
          const sy = part.size_mm.y;
          const sz = part.size_mm.z;
          const sel = selectedPart === part.id;
          const highlight = sel ? 1 : 0;

          if (part.shape === "cylinder") {
            const cx = ox + sx / 2;
            const cy = oy + sy / 2;
            const r = sx / 2;
            const cyl = isoCylinder(cx, cy, oz, oz + sz, r, 16, pan, zoom, rot);
            return (
              <g key={part.id} onClick={() => onSelectPart?.(part.id)} style={{ cursor: "pointer" }}>
                {cyl.sides.map((s, i) => (
                  <polygon key={i} points={s} fill={part.color} stroke={sel ? "#fff" : "rgba(0,0,0,0.3)"} strokeWidth={sel ? 1.5 : 0.5} />
                ))}
                <polygon points={cyl.top} fill={part.color} stroke={sel ? "#fff" : "rgba(0,0,0,0.2)"} strokeWidth={sel ? 1.5 : 0.5} />
                <polygon points={cyl.top} fill="url(#r3d-lit)" opacity={0.5 + highlight * 0.5} />
              </g>
            );
          }

          // Box
          const faces = isoBox(ox, oy, oz, sx, sy, sz, pan, zoom, rot);
          const topColor = part.color;
          const leftColor = `color-mix(in srgb, ${part.color} 70%, black)`;
          const rightColor = `color-mix(in srgb, ${part.color} 85%, black)`;
          return (
            <g key={part.id} onClick={() => onSelectPart?.(part.id)} style={{ cursor: "pointer" }} filter="url(#r3d-shadow)">
              <polygon points={faces[0]} fill={topColor} stroke={sel ? "#fff" : "rgba(0,0,0,0.2)"} strokeWidth={sel ? 1.5 : 0.5} />
              <polygon points={faces[1]} fill={leftColor} stroke={sel ? "#fff" : "rgba(0,0,0,0.15)"} strokeWidth={sel ? 1.5 : 0.3} />
              <polygon points={faces[2]} fill={rightColor} stroke={sel ? "#fff" : "rgba(0,0,0,0.25)"} strokeWidth={sel ? 1.5 : 0.3} />
              <polygon points={faces[0]} fill="url(#r3d-lit)" opacity={0.4 + highlight * 0.4} />
              {part.label && (() => {
                const mid = isoProject(ox + sx / 2, oy + sy / 2, oz + sz + 8, pan, zoom, rot);
                return <text x={mid.x} y={mid.y} textAnchor="middle" fill={c.textMuted} fontSize={9} fontFamily={FONT_MONO}>{part.label}</text>;
              })()}
            </g>
          );
        })}

        {/* Motor arrows (torque visualization) */}
        {motors.map((m, i) => {
          const pos = m.position_mm || { x: 0, y: 0, z: 0 };
          const tip = P(pos.x, pos.y, pos.z + 30);
          const base = P(pos.x, pos.y, pos.z);
          return (
            <g key={`arrow-${m.id}`}>
              <line x1={base.x} y1={base.y} x2={tip.x} y2={tip.y} stroke={c.yellow} strokeWidth={1.5} strokeDasharray="4 2" opacity={0.7} />
              <circle cx={tip.x} cy={tip.y} r={3} fill={c.yellow} opacity={0.7} />
            </g>
          );
        })}

        {/* Velocity arrow */}
        {kinematics && kinematics.linear_velocity_mps > 0.01 && (() => {
          const base = P(0, 0, 0);
          const tip = P(kinematics.linear_velocity_mps * 500, 0, 0);
          return (
            <g>
              <line x1={base.x} y1={base.y} x2={tip.x} y2={tip.y} stroke={c.green} strokeWidth={2.5} />
              <polygon points={`${tip.x},${tip.y} ${tip.x - 6},${tip.y - 3} ${tip.x - 6},${tip.y + 3}`} fill={c.green} />
            </g>
          );
        })()}

        {/* Angular velocity arc */}
        {kinematics && Math.abs(kinematics.angular_velocity_rads) > 0.01 && (() => {
          const center = P(0, 0, 0);
          const radius = 25;
          const dir = kinematics.angular_velocity_rads > 0 ? 1 : -1;
          const sweep = Math.min(Math.abs(kinematics.angular_velocity_rads) * 30, 90) * dir;
          const endAngle = (sweep * Math.PI) / 180;
          const ex = center.x + Math.cos(endAngle) * radius;
          const ey = center.y + Math.sin(endAngle) * radius;
          const largeArc = Math.abs(sweep) > 180 ? 1 : 0;
          return (
            <path d={`M ${center.x + radius},${center.y} A ${radius},${radius} 0 ${largeArc} ${dir > 0 ? 1 : 0} ${ex},${ey}`}
              fill="none" stroke={c.purple} strokeWidth={2} markerEnd="url(#arrowhead)" />
          );
        })()}

        {/* Arrow marker */}
        <defs>
          <marker id="arrowhead" markerWidth="8" markerHeight="6" refX="7" refY="3" orient="auto">
            <polygon points="0 0, 8 3, 0 6" fill={c.purple} />
          </marker>
        </defs>
      </svg>

      {/* Part legend */}
      <div style={{ position: "absolute", bottom: 12, left: 12, zIndex: 10, background: `${c.bgCard}ee`, border: `1px solid ${c.border}`, borderRadius: 8, padding: "8px 12px", maxHeight: 180, overflow: "auto" }}>
        <div style={{ fontSize: 10, fontWeight: 600, color: c.text2, marginBottom: 4, textTransform: "uppercase", letterSpacing: 1 }}>Parts ({parts.length})</div>
        {parts.map((p) => (
          <div key={p.id} onClick={() => onSelectPart?.(p.id)} style={{
            display: "flex", alignItems: "center", gap: 6, padding: "2px 0", cursor: "pointer",
            opacity: selectedPart && selectedPart !== p.id ? 0.5 : 1,
          }}>
            <span style={{ width: 8, height: 8, borderRadius: 2, background: p.color, flexShrink: 0 }} />
            <span style={{ fontSize: 11, color: c.text2, fontFamily: FONT_MONO }}>{p.label || p.id}</span>
          </div>
        ))}
      </div>
    </div>
  );
}

function InfoRow({ label, value }: { label: string; value: string }) {
  return (
    <div style={{ display: "flex", justifyContent: "space-between", fontSize: 11, padding: "1px 0" }}>
      <span style={{ color: c.textDim }}>{label}</span>
      <span style={{ color: c.text2, fontFamily: FONT_MONO }}>{value}</span>
    </div>
  );
}

const tbBtn: React.CSSProperties = {
  padding: "4px 10px", borderRadius: 6, border: `1px solid ${c.border}`,
  background: c.bgCard, color: c.textMuted, fontSize: 13, fontWeight: 600, cursor: "pointer",
};

export const RobotPreview3D = memo(RobotPreview3DInner);
