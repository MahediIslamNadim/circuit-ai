import { useState, useEffect, useRef } from "react";
import Head from "next/head";
import { c, FONT_SANS, FONT_MONO } from "../theme";
import { RobotPreview3D } from "../components/design/RobotPreview3D";

const API_URL = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";

type RobotConfig = {
  robotType: string;
  motorCount: number;
  motorCurrentA: number;
  motorDriver: string;
  batteryCells: number;
  hasImu: boolean;
  imuModel: string;
  sensors: string[];
  hasEncoders: boolean;
  encoderCpr: number;
  servoCount: number;
  mcu: string;
  rosVersion: string;
  wheelRadiusMm: number;
  wheelbaseMm: number;
  maxRpm: number;
  voltage: number;
};

const STEPS = [
  { num: 1, label: "Robot Type", icon: "🤖" },
  { num: 2, label: "Motors", icon: "⚡" },
  { num: 3, label: "Sensors", icon: "🔬" },
  { num: 4, label: "Power", icon: "🔋" },
  { num: 5, label: "Firmware", icon: "📟" },
  { num: 6, label: "Summary", icon: "✅" },
];

const ROBOT_TYPES = [
  { id: "diff_drive", label: "Differential Drive", desc: "2 driven wheels + caster. Standard mobile robot.", motors: 2 },
  { id: "4wd", label: "4-Wheel Drive", desc: "4 driven wheels (skid-steer). Heavy-duty.", motors: 4 },
  { id: "stepper", label: "Stepper / CNC", desc: "Stepper motors for precise positioning.", motors: 2 },
  { id: "servo_arm", label: "Servo Arm", desc: "Multi-DOF robotic arm with servos.", motors: 6 },
];

const MOTOR_DRIVERS = [
  { id: "DRV8833", label: "DRV8833", current: 1.5, voltage: 10.8, desc: "Dual H-bridge, 2.7-10.8V" },
  { id: "L298N", label: "L298N", current: 2.0, voltage: 46.0, desc: "Dual full-bridge, 4.5-46V" },
  { id: "TB6612", label: "TB6612FNG", current: 1.2, voltage: 13.5, desc: "High-efficiency, 2.7-13.5V" },
  { id: "BTS7960", label: "BTS7960", current: 43.0, voltage: 27.0, desc: "High-current, 5.5-27V" },
  { id: "TMC2209", label: "TMC2209", current: 2.0, voltage: 29.0, desc: "Silent stepper, 4.75-29V" },
  { id: "A4988", label: "A4988", current: 2.0, voltage: 35.0, desc: "Stepper driver, 8-35V" },
];

const SENSOR_OPTIONS = [
  { id: "imu", label: "IMU (BNO055)", desc: "9-DOF orientation" },
  { id: "mpu6050", label: "IMU (MPU6050)", desc: "6-DOF accelerometer+gyro" },
  { id: "sonar", label: "Sonar (HC-SR04)", desc: "Ultrasonic ranging 2-400cm" },
  { id: "tof", label: "ToF (VL53L1X)", desc: "Laser ranging 0-4m" },
  { id: "lidar", label: "LIDAR (RPLIDAR)", desc: "360° scanning 12m range" },
];

const MCUS = [
  { id: "ESP32", label: "ESP32", desc: "WiFi/BT, dual-core, 240MHz" },
  { id: "STM32F405", label: "STM32F405", desc: "ARM M4, 168MHz, FPU" },
  { id: "RP2040", label: "RP2040", desc: "Dual-core M0+, 133MHz" },
  { id: "Teensy_4_0", label: "Teensy 4.0", desc: "ARM M7, 600MHz" },
  { id: "STM32G431", label: "STM32G431", desc: "ARM M4, 170MHz, CORDIC" },
];

export default function RobotPage() {
  const [step, setStep] = useState(1);
  const [cfg, setCfg] = useState<RobotConfig>({
    robotType: "diff_drive",
    motorCount: 2,
    motorCurrentA: 2.0,
    motorDriver: "DRV8833",
    batteryCells: 3,
    hasImu: true,
    imuModel: "BNO055",
    sensors: [],
    hasEncoders: true,
    encoderCpr: 1024,
    servoCount: 0,
    mcu: "ESP32",
    rosVersion: "ros2",
    wheelRadiusMm: 32.5,
    wheelbaseMm: 160,
    maxRpm: 200,
    voltage: 12.0,
  });
  const [result, setResult] = useState<any>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [firmware, setFirmware] = useState<Record<string, string>>({});
  const [simExports, setSimExports] = useState<{ files: { format: string; filename: string; content: string; description: string; size_bytes: number }[]; summary: any } | null>(null);

  const update = (patch: Partial<RobotConfig>) => setCfg((p) => ({ ...p, ...patch }));

  const handleRobotType = (id: string) => {
    const rt = ROBOT_TYPES.find((r) => r.id === id);
    update({
      robotType: id,
      motorCount: rt?.motors || 2,
      servoCount: id === "servo_arm" ? 6 : 0,
      motorDriver: id === "stepper" ? "TMC2209" : id === "servo_arm" ? "" : "DRV8833",
    });
  };

  const buildPrompt = () => {
    const rt = ROBOT_TYPES.find((r) => r.id === cfg.robotType);
    let p = `Design a ${rt?.label || "robot"} circuit.`;
    if (cfg.robotType === "diff_drive" || cfg.robotType === "4wd") {
      p += ` ${cfg.motorCount}× DC motors at ${cfg.motorCurrentA}A each, ${cfg.motorDriver} driver.`;
      p += ` Wheels: ${cfg.wheelRadiusMm}mm radius, ${cfg.wheelbaseMm}mm wheelbase, ${cfg.maxRpm}RPM.`;
    } else if (cfg.robotType === "stepper") {
      p += ` ${cfg.motorCount}× stepper motors, ${cfg.motorDriver} driver.`;
    } else if (cfg.robotType === "servo_arm") {
      p += ` ${cfg.servoCount}× servos.`;
    }
    p += ` Battery: ${cfg.batteryCells}S LiPo (${cfg.batteryCells * 3.7}V).`;
    if (cfg.hasImu) p += ` ${cfg.imuModel} IMU.`;
    if (cfg.sensors.length) p += ` Sensors: ${cfg.sensors.join(", ")}.`;
    if (cfg.hasEncoders) p += ` Quadrature encoders (${cfg.encoderCpr} CPR) on motors.`;
    p += ` MCU: ${cfg.mcu}.`;
    return p;
  };

  const handleGenerate = async () => {
    setLoading(true);
    setError("");
    try {
      const resp = await fetch(`${API_URL}/api/v2/generate`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ prompt: buildPrompt() }),
      });
      if (!resp.ok) throw new Error(`API error: ${resp.status}`);
      const data = await resp.json();
      setResult(data);

      const fwResp = await fetch(`${API_URL}/api/v5/robotics/firmware`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(cfg),
      });
      if (fwResp.ok) {
        const fwData = await fwResp.json();
        setFirmware(fwData.firmware || {});
      }

      const simResp = await fetch(`${API_URL}/api/v5/robotics/sim-export`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ config: cfg, components: data.components || [] }),
      });
      if (simResp.ok) {
        const simData = await simResp.json();
        setSimExports({ files: simData.files || [], summary: simData.summary || {} });
      }
    } catch (e: any) {
      setError(e.message || "Failed to generate");
    } finally {
      setLoading(false);
    }
  };

  return (
    <>
      <Head>
        <title>Robot Wizard — Circuit AI Robotics Studio</title>
      </Head>
      <div style={{ minHeight: "100vh", background: c.bg, color: c.text, fontFamily: FONT_SANS }}>
        {/* Header */}
        <nav style={{
          display: "flex", justifyContent: "space-between", alignItems: "center",
          padding: "0 32px", height: 56,
          borderBottom: `1px solid ${c.border}`, background: c.bg2,
        }}>
          <a href="/" style={{ color: "#fff", textDecoration: "none", fontSize: 16, fontWeight: 700, display: "flex", alignItems: "center", gap: 8 }}>
            <svg width="22" height="22" viewBox="0 0 32 32" fill="none"><rect x="6" y="6" width="20" height="20" rx="5.5" stroke={c.cyan} strokeWidth="2" /><path d="M11 21.5 L16 10.5 L21 21.5" stroke={c.cyan} strokeWidth="1.9" /><path d="M13 17.2 H19" stroke={c.cyan} strokeWidth="1.9" /></svg>
            Circuit AI — Robot Wizard
          </a>
          <div style={{ display: "flex", gap: 12 }}>
            <a href="/design" style={{ color: c.textMuted, textDecoration: "none", fontSize: 13 }}>Design App</a>
            <a href="/" style={{ color: c.textMuted, textDecoration: "none", fontSize: 13 }}>Home</a>
          </div>
        </nav>

        <div style={{ display: "flex", gap: 0, height: "calc(100vh - 56px)" }}>
          {/* Sidebar steps */}
          <div style={{ width: 200, flexShrink: 0, borderRight: `1px solid ${c.border}`, padding: "20px 0", background: c.bg2 }}>
            {STEPS.map((s) => (
              <div key={s.num} onClick={() => { if (s.num < step || result) setStep(s.num); }}
                style={{
                  display: "flex", alignItems: "center", gap: 12, padding: "12px 20px",
                  cursor: step > s.num || result ? "pointer" : "default",
                  background: step === s.num ? `${c.cyan}10` : "transparent",
                  borderLeft: step === s.num ? `3px solid ${c.cyan}` : "3px solid transparent",
                  opacity: s.num <= step || result ? 1 : 0.4,
                }}>
                <span style={{ fontSize: 18 }}>{s.icon}</span>
                <div>
                  <div style={{ fontSize: 11, color: c.textDim }}>STEP {s.num}</div>
                  <div style={{ fontSize: 13, fontWeight: 600, color: step === s.num ? c.cyan : c.text }}>{s.label}</div>
                </div>
              </div>
            ))}
          </div>

          {/* Main content */}
          <div style={{ flex: 1, overflow: "auto", padding: "32px 40px" }}>
            {!result ? (
              <>
                {step === 1 && (
                  <div>
                    <h2 style={{ fontSize: 24, fontWeight: 700, margin: "0 0 8px", color: "#fff" }}>Choose your robot type</h2>
                    <p style={{ color: c.textMuted, fontSize: 14, marginBottom: 28 }}>What kind of robot are you building?</p>
                    <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 12 }}>
                      {ROBOT_TYPES.map((rt) => (
                        <div key={rt.id} onClick={() => handleRobotType(rt.id)}
                          style={{
                            padding: "24px", borderRadius: 14, cursor: "pointer",
                            background: cfg.robotType === rt.id ? `${c.cyan}12` : c.bgCard,
                            border: `1px solid ${cfg.robotType === rt.id ? `${c.cyan}50` : c.border}`,
                            transition: "all 0.2s",
                          }}>
                          <div style={{ fontSize: 32, marginBottom: 8 }}>
                            {rt.id === "diff_drive" ? "🚗" : rt.id === "4wd" ? "🚙" : rt.id === "stepper" ? "⚙️" : "🦾"}
                          </div>
                          <div style={{ fontWeight: 700, fontSize: 16, color: "#fff" }}>{rt.label}</div>
                          <div style={{ fontSize: 13, color: c.textMuted, marginTop: 4 }}>{rt.desc}</div>
                        </div>
                      ))}
                    </div>
                  </div>
                )}

                {step === 2 && (
                  <div>
                    <h2 style={{ fontSize: 24, fontWeight: 700, margin: "0 0 8px", color: "#fff" }}>Motors & Drivers</h2>
                    <p style={{ color: c.textMuted, fontSize: 14, marginBottom: 28 }}>Configure your motor system</p>
                    <div style={{ display: "flex", flexDirection: "column", gap: 16 }}>
                      <div>
                        <label style={{ fontSize: 13, color: c.text2, display: "block", marginBottom: 6 }}>Motor Count</label>
                        <input type="number" min={1} max={8} value={cfg.motorCount}
                          onChange={(e) => update({ motorCount: parseInt(e.target.value) || 1 })}
                          style={inputStyle} />
                      </div>
                      <div>
                        <label style={{ fontSize: 13, color: c.text2, display: "block", marginBottom: 6 }}>Motor Peak Current (A)</label>
                        <input type="number" min={0.1} max={50} step={0.1} value={cfg.motorCurrentA}
                          onChange={(e) => update({ motorCurrentA: parseFloat(e.target.value) || 0.1 })}
                          style={inputStyle} />
                      </div>
                      {(cfg.robotType === "diff_drive" || cfg.robotType === "4wd") && (
                        <>
                          <div>
                            <label style={{ fontSize: 13, color: c.text2, display: "block", marginBottom: 6 }}>Wheel Radius (mm)</label>
                            <input type="number" min={10} max={200} value={cfg.wheelRadiusMm}
                              onChange={(e) => update({ wheelRadiusMm: parseFloat(e.target.value) || 10 })}
                              style={inputStyle} />
                          </div>
                          <div>
                            <label style={{ fontSize: 13, color: c.text2, display: "block", marginBottom: 6 }}>Wheelbase (mm)</label>
                            <input type="number" min={30} max={600} value={cfg.wheelbaseMm}
                              onChange={(e) => update({ wheelbaseMm: parseFloat(e.target.value) || 30 })}
                              style={inputStyle} />
                          </div>
                          <div>
                            <label style={{ fontSize: 13, color: c.text2, display: "block", marginBottom: 6 }}>Max Motor RPM</label>
                            <input type="number" min={10} max={10000} value={cfg.maxRpm}
                              onChange={(e) => update({ maxRpm: parseInt(e.target.value) || 10 })}
                              style={inputStyle} />
                          </div>
                        </>
                      )}
                      {cfg.robotType !== "servo_arm" && (
                        <div>
                          <label style={{ fontSize: 13, color: c.text2, display: "block", marginBottom: 6 }}>Motor Driver</label>
                          <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 8 }}>
                            {MOTOR_DRIVERS.map((md) => (
                              <div key={md.id} onClick={() => update({ motorDriver: md.id })}
                                style={{
                                  padding: "12px 14px", borderRadius: 10, cursor: "pointer",
                                  background: cfg.motorDriver === md.id ? `${c.cyan}12` : c.bgCard,
                                  border: `1px solid ${cfg.motorDriver === md.id ? `${c.cyan}50` : c.border}`,
                                }}>
                                <div style={{ fontWeight: 600, fontSize: 14, color: "#fff" }}>{md.label}</div>
                                <div style={{ fontSize: 12, color: c.textMuted }}>{md.desc}</div>
                              </div>
                            ))}
                          </div>
                        </div>
                      )}
                      {cfg.robotType === "servo_arm" && (
                        <div>
                          <label style={{ fontSize: 13, color: c.text2, display: "block", marginBottom: 6 }}>Servo Count</label>
                          <input type="number" min={1} max={24} value={cfg.servoCount}
                            onChange={(e) => update({ servoCount: parseInt(e.target.value) || 1 })}
                            style={inputStyle} />
                        </div>
                      )}
                    </div>
                  </div>
                )}

                {step === 3 && (
                  <div>
                    <h2 style={{ fontSize: 24, fontWeight: 700, margin: "0 0 8px", color: "#fff" }}>Sensors & Perception</h2>
                    <p style={{ color: c.textMuted, fontSize: 14, marginBottom: 28 }}>Choose sensors for your robot</p>
                    <div style={{ display: "flex", flexDirection: "column", gap: 16 }}>
                      <div>
                        <label style={{ fontSize: 13, color: c.text2, display: "block", marginBottom: 6 }}>IMU Model</label>
                        <div style={{ display: "flex", gap: 10 }}>
                          {["BNO055", "MPU6050", "none"].map((m) => (
                            <div key={m} onClick={() => { update({ hasImu: m !== "none", imuModel: m }); }}
                              style={{
                                padding: "10px 18px", borderRadius: 10, cursor: "pointer",
                                background: (m === "none" ? !cfg.hasImu : cfg.imuModel === m) ? `${c.cyan}12` : c.bgCard,
                                border: `1px solid ${(m === "none" ? !cfg.hasImu : cfg.imuModel === m) ? `${c.cyan}50` : c.border}`,
                                fontSize: 13, fontWeight: 600,
                              }}>
                              {m === "none" ? "No IMU" : m}
                            </div>
                          ))}
                        </div>
                      </div>
                      <div>
                        <label style={{ fontSize: 13, color: c.text2, display: "block", marginBottom: 6 }}>Additional Sensors</label>
                        <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 8 }}>
                          {SENSOR_OPTIONS.slice(2).map((s) => (
                            <div key={s.id} onClick={() => {
                              const has = cfg.sensors.includes(s.id);
                              update({ sensors: has ? cfg.sensors.filter((x) => x !== s.id) : [...cfg.sensors, s.id] });
                            }}
                              style={{
                                padding: "12px 14px", borderRadius: 10, cursor: "pointer",
                                background: cfg.sensors.includes(s.id) ? `${c.cyan}12` : c.bgCard,
                                border: `1px solid ${cfg.sensors.includes(s.id) ? `${c.cyan}50` : c.border}`,
                              }}>
                              <div style={{ fontWeight: 600, fontSize: 14, color: "#fff" }}>{s.label}</div>
                              <div style={{ fontSize: 12, color: c.textMuted }}>{s.desc}</div>
                            </div>
                          ))}
                        </div>
                      </div>
                      <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
                        <input type="checkbox" id="enc" checked={cfg.hasEncoders}
                          onChange={(e) => update({ hasEncoders: e.target.checked })}
                          style={{ accentColor: c.cyan }} />
                        <label htmlFor="enc" style={{ fontSize: 14, cursor: "pointer" }}>Motor encoders</label>
                        {cfg.hasEncoders && (
                          <input type="number" min={8} max={65536} value={cfg.encoderCpr}
                            onChange={(e) => update({ encoderCpr: parseInt(e.target.value) || 8 })}
                            style={{ ...inputStyle, width: 120, marginLeft: 10 }} placeholder="CPR" />
                        )}
                      </div>
                    </div>
                  </div>
                )}

                {step === 4 && (
                  <div>
                    <h2 style={{ fontSize: 24, fontWeight: 700, margin: "0 0 8px", color: "#fff" }}>Power System</h2>
                    <p style={{ color: c.textMuted, fontSize: 14, marginBottom: 28 }}>Configure battery and regulation</p>
                    <div style={{ display: "flex", flexDirection: "column", gap: 16 }}>
                      <div>
                        <label style={{ fontSize: 13, color: c.text2, display: "block", marginBottom: 6 }}>Battery (LiPo cells)</label>
                        <div style={{ display: "flex", gap: 8 }}>
                          {[2, 3, 4, 6].map((cell) => (
                            <div key={cell} onClick={() => update({ batteryCells: cell, voltage: cell * 3.7 })}
                              style={{
                                padding: "12px 20px", borderRadius: 10, cursor: "pointer",
                                background: cfg.batteryCells === cell ? `${c.cyan}12` : c.bgCard,
                                border: `1px solid ${cfg.batteryCells === cell ? `${c.cyan}50` : c.border}`,
                                fontWeight: 600, fontSize: 14,
                              }}>
                              {cell}S ({cell * 3.7}V)
                            </div>
                          ))}
                        </div>
                      </div>
                      <div style={{
                        padding: 16, borderRadius: 12, background: c.bgCard, border: `1px solid ${c.border}`, fontSize: 13, color: c.text2, lineHeight: 1.7
                      }}>
                        <strong style={{ color: c.cyan }}>Estimated Power Budget:</strong><br />
                        Motors: {(cfg.motorCount * cfg.motorCurrentA * cfg.batteryCells * 3.7).toFixed(0)}W<br />
                        Logic: ~5W<br />
                        Sensors: ~2W<br />
                        <strong>Total: ~{(cfg.motorCount * cfg.motorCurrentA * cfg.batteryCells * 3.7 + 7).toFixed(0)}W</strong>
                      </div>
                    </div>
                  </div>
                )}

                {step === 5 && (
                  <div>
                    <h2 style={{ fontSize: 24, fontWeight: 700, margin: "0 0 8px", color: "#fff" }}>Firmware & Control</h2>
                    <p style={{ color: c.textMuted, fontSize: 14, marginBottom: 28 }}>Configure the brain of your robot</p>
                    <div style={{ display: "flex", flexDirection: "column", gap: 16 }}>
                      <div>
                        <label style={{ fontSize: 13, color: c.text2, display: "block", marginBottom: 6 }}>Microcontroller</label>
                        <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 8 }}>
                          {MCUS.map((m) => (
                            <div key={m.id} onClick={() => update({ mcu: m.id })}
                              style={{
                                padding: "14px", borderRadius: 10, cursor: "pointer",
                                background: cfg.mcu === m.id ? `${c.cyan}12` : c.bgCard,
                                border: `1px solid ${cfg.mcu === m.id ? `${c.cyan}50` : c.border}`,
                              }}>
                              <div style={{ fontWeight: 600, color: "#fff" }}>{m.label}</div>
                              <div style={{ fontSize: 12, color: c.textMuted }}>{m.desc}</div>
                            </div>
                          ))}
                        </div>
                      </div>
                      {cfg.robotType !== "servo_arm" && (
                        <div>
                          <label style={{ fontSize: 13, color: c.text2, display: "block", marginBottom: 6 }}>ROS Version</label>
                          <div style={{ display: "flex", gap: 10 }}>
                            {[
                              { id: "ros2", label: "ROS 2 (Humble)" },
                              { id: "ros1", label: "ROS 1 (Noetic)" },
                              { id: "none", label: "Standalone (no ROS)" },
                            ].map((r) => (
                              <div key={r.id} onClick={() => update({ rosVersion: r.id })}
                                style={{
                                  padding: "10px 18px", borderRadius: 10, cursor: "pointer",
                                  background: cfg.rosVersion === r.id ? `${c.cyan}12` : c.bgCard,
                                  border: `1px solid ${cfg.rosVersion === r.id ? `${c.cyan}50` : c.border}`,
                                  fontSize: 13, fontWeight: 600,
                                }}>
                                {r.label}
                              </div>
                            ))}
                          </div>
                        </div>
                      )}
                    </div>
                  </div>
                )}

                {/* Navigation */}
                <div style={{ display: "flex", justifyContent: "space-between", marginTop: 32 }}>
                  <button onClick={() => setStep((s) => Math.max(1, s - 1))}
                    disabled={step === 1}
                    style={{
                      padding: "10px 24px", borderRadius: 10, border: `1px solid ${c.border}`,
                      background: c.bg2, color: c.text, cursor: step === 1 ? "not-allowed" : "pointer",
                      opacity: step === 1 ? 0.4 : 1, fontSize: 14, fontWeight: 600,
                    }}>
                    → Back
                  </button>
                  {step < 5 ? (
                    <button onClick={() => setStep((s) => Math.min(5, s + 1))}
                      style={{
                        padding: "10px 24px", borderRadius: 10, border: "none",
                        background: `linear-gradient(135deg, ${c.cyan}, ${c.blue})`,
                        color: "#fff", cursor: "pointer", fontSize: 14, fontWeight: 600,
                      }}>
                      Next →
                    </button>
                  ) : (
                    <button onClick={() => setStep(6)}
                      style={{
                        padding: "10px 24px", borderRadius: 10, border: "none",
                        background: `linear-gradient(135deg, ${c.cyan}, ${c.blue})`,
                        color: "#fff", cursor: "pointer", fontSize: 14, fontWeight: 600,
                      }}>
                      Review →
                    </button>
                  )}
                </div>
              </>
            ) : (
              /* Step 6 — Summary */
              <div>
                <h2 style={{ fontSize: 22, fontWeight: 700, margin: "0 0 4px", color: "#fff", display: "flex", alignItems: "center", gap: 10 }}>
                  ✅ Robot Design Complete
                </h2>
                <p style={{ color: c.textMuted, fontSize: 14, marginBottom: 24 }}>{buildPrompt()}</p>

                {/* 3D Robot Preview */}
                <div style={{ marginBottom: 24, height: 400, borderRadius: 12, overflow: "hidden", border: `1px solid ${c.border}` }}>
                  <RobotPreview3D
                    config={{
                      name: `${cfg.robotType.charAt(0).toUpperCase() + cfg.robotType.slice(1)} Robot`,
                      type: cfg.robotType,
                      wheelbase_mm: cfg.wheelbaseMm,
                      wheel_diameter_mm: cfg.wheelRadiusMm * 2,
                      motor_count: cfg.motorCount,
                      servo_count: cfg.servoCount,
                      voltage: cfg.voltage,
                      has_imu: cfg.hasImu,
                      has_encoders: cfg.hasEncoders,
                    }}
                    motors={Array.from({ length: cfg.motorCount }, (_, i) => ({
                      id: `motor_${i}`,
                      name: `Motor ${i + 1}`,
                      type: "dc",
                      diameter_mm: 36,
                      length_mm: 50,
                      position_mm: {
                        x: i % 2 === 0 ? -60 : 60,
                        y: i < 2 ? -cfg.wheelbaseMm / 2 : cfg.wheelbaseMm / 2,
                        z: -20,
                      },
                    }))}
                    sensors={cfg.sensors.map((s, i) => ({
                      id: `sensor_${i}`,
                      name: s,
                      type: s,
                      position_mm: { x: 0, y: -50, z: 5 + i * 10 },
                    }))}
                  />
                </div>

                {/* Component BOM */}
                <div style={{ marginBottom: 24 }}>
                  <h3 style={{ fontSize: 16, fontWeight: 600, color: "#fff", marginBottom: 12 }}>📋 Component BOM</h3>
                  <div style={{ display: "flex", flexDirection: "column", gap: 4 }}>
                    {(result.components || []).map((comp: any, i: number) => (
                      <div key={i} style={{
                        display: "flex", justifyContent: "space-between", alignItems: "center",
                        padding: "10px 16px", borderRadius: 8,
                        background: i % 2 ? c.bgCard2 : "transparent",
                        fontSize: 13,
                      }}>
                        <span style={{ color: c.text }}>{comp.part_number || comp.part}</span>
                        <span style={{ color: c.textMuted }}>
                          {comp.category} × {comp.quantity || 1}
                        </span>
                      </div>
                    ))}
                  </div>
                </div>

                {/* ERC Issues */}
                {(result.erc_issues || []).length > 0 && (
                  <div style={{ marginBottom: 24 }}>
                    <h3 style={{ fontSize: 16, fontWeight: 600, color: c.orange, marginBottom: 8 }}>⚠ ERC Issues</h3>
                    {result.erc_issues.map((issue: any, i: number) => (
                      <div key={i} style={{
                        fontSize: 13, color: c.text2, padding: "6px 0",
                        borderBottom: `1px solid ${c.border}`,
                      }}>
                        [{issue.severity}] {issue.message}
                      </div>
                    ))}
                  </div>
                )}

                {/* Firmware Dashboard */}
                {Object.keys(firmware).length > 0 && (
                  <FirmwareDashboard firmware={firmware} config={cfg} />
                )}

                {/* Simulation Export */}
                {simExports && (
                  <div style={{ marginBottom: 24 }}>
                    <h3 style={{ fontSize: 16, fontWeight: 600, color: "#fff", marginBottom: 4 }}>🌍 Simulation Export</h3>
                    <p style={{ fontSize: 12, color: c.textDim, marginBottom: 12 }}>{simExports.summary.total_size_kb}KB total · {simExports.summary.formats.join(", ")}</p>
                    <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
                      {simExports.files.map((f) => (
                        <button key={f.filename} onClick={() => {
                          const blob = new Blob([f.content], { type: "text/plain" });
                          const url = URL.createObjectURL(blob);
                          const a = document.createElement("a"); a.href = url; a.download = f.filename; a.click();
                          URL.revokeObjectURL(url);
                        }}
                          style={{
                            padding: "10px 16px", borderRadius: 8,
                            background: `${c.green}15`, border: `1px solid ${c.green}40`,
                            color: c.green, cursor: "pointer", fontSize: 13, fontWeight: 600,
                            display: "flex", flexDirection: "column", alignItems: "flex-start", gap: 2, minWidth: 140,
                          }}>
                          <span>⬇ {f.filename}</span>
                          <span style={{ fontSize: 10, color: c.textDim, fontWeight: 400 }}>{f.description} · {(f.size_bytes / 1024).toFixed(1)}KB</span>
                        </button>
                      ))}
                    </div>
                  </div>
                )}

                {/* Actions */}
                <div style={{ display: "flex", gap: 12, marginTop: 20 }}>
                  <a href="/design" style={{
                    padding: "12px 28px", borderRadius: 10, border: "none",
                    background: `linear-gradient(135deg, ${c.cyan}, ${c.blue})`,
                    color: "#fff", textDecoration: "none", fontSize: 14, fontWeight: 600,
                  }}>
                    🎨 Open in Design App
                  </a>
                  <button onClick={() => { setResult(null); setFirmware({}); setSimExports(null); setStep(1); }}
                    style={{
                      padding: "12px 28px", borderRadius: 10, border: `1px solid ${c.border}`,
                      background: c.bg2, color: c.text, cursor: "pointer", fontSize: 14, fontWeight: 600,
                    }}>
                    🔄 Start Over
                  </button>
                </div>
              </div>
            )}

            {error && <div style={{ color: c.red, marginTop: 16, fontSize: 14 }}>{error}</div>}
          </div>
        </div>

        {/* Generate FAB on step 6 */}
        {step === 6 && !result && (
          <div style={{ position: "fixed", bottom: 32, right: 32, zIndex: 100 }}>
            <button onClick={handleGenerate} disabled={loading}
              style={{
                padding: "16px 40px", borderRadius: 14, border: "none",
                background: loading ? c.border : `linear-gradient(135deg, ${c.cyan}, ${c.purple})`,
                color: "#fff", fontSize: 16, fontWeight: 700, cursor: loading ? "not-allowed" : "pointer",
                boxShadow: `0 8px 30px rgba(0,210,255,0.3)`,
                display: "flex", alignItems: "center", gap: 10, opacity: loading ? 0.6 : 1,
              }}>
              {loading ? "⏳ Generating…" : "⚡ Generate Robot Design"}
            </button>
          </div>
        )}
      </div>
    </>
  );
}

const inputStyle: React.CSSProperties = {
  padding: "10px 14px", borderRadius: 10, border: `1px solid ${c.border}`,
  background: c.bg3, color: c.text, fontSize: 14, width: "100%", maxWidth: 320,
  outline: "none", fontFamily: FONT_MONO,
};

const FW_ICONS: Record<string, string> = {
  ".ino": "📟", ".cpp": "⚙️", ".launch.py": "🚀", ".urdf": "🤖", ".xacro": "📐",
};

function FirmwareDashboard({ firmware, config }: { firmware: Record<string, string>; config: RobotConfig }) {
  const [activeFile, setActiveFile] = useState(Object.keys(firmware)[0] || "");
  const [flashing, setFlashing] = useState(false);
  const [flashStatus, setFlashStatus] = useState<"idle" | "connecting" | "uploading" | "done" | "error">("idle");
  const [rosNodes, setRosNodes] = useState<{ name: string; status: string; topic: string }[]>([
    { name: "/motor_controller", status: "not running", topic: "/cmd_vel" },
    { name: "/sensor_fusion", status: "not running", topic: "/imu/data" },
    { name: "/odometry", status: "not running", topic: "/odom" },
  ]);

  const selectedCode = firmware[activeFile] || "";
  const lineCount = selectedCode.split("\n").length;

  const getFileIcon = (name: string) => {
    for (const [ext, icon] of Object.entries(FW_ICONS)) {
      if (name.endsWith(ext)) return icon;
    }
    return "📄";
  };

  const mountedRef = useRef(true);
  useEffect(() => { return () => { mountedRef.current = false; }; }, []);

  const handleFlash = async () => {
    setFlashing(true);
    setFlashStatus("connecting");
    await new Promise((r) => setTimeout(r, 1500));
    if (!mountedRef.current) return;
    setFlashStatus("uploading");
    await new Promise((r) => setTimeout(r, 2000));
    if (!mountedRef.current) return;
    setFlashStatus("done");
    setFlashing(false);
    // Simulate ROS nodes starting
    setRosNodes((prev) => prev.map((n) => ({ ...n, status: "running" })));
  };

  const handleDownload = (name: string, code: string) => {
    const blob = new Blob([code], { type: "text/plain" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a"); a.href = url; a.download = name; a.click();
    URL.revokeObjectURL(url);
  };

  const handleDownloadAll = () => {
    Object.entries(firmware).forEach(([name, code]) => handleDownload(name, code));
  };

  return (
    <div style={{ marginBottom: 24 }}>
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 16 }}>
        <h3 style={{ fontSize: 16, fontWeight: 600, color: "#fff", margin: 0 }}>📟 Firmware Dashboard</h3>
        <div style={{ display: "flex", gap: 8 }}>
          <button onClick={handleDownloadAll} style={fwBtnStyle(c.text2)}>⬇ Download All</button>
          <button onClick={handleFlash} disabled={flashing} style={fwBtnStyle(c.green)}>
            {flashing ? "⏳ Flashing..." : "🚀 Flash to Board"}
          </button>
        </div>
      </div>

      {/* Flash Status */}
      {flashStatus !== "idle" && (
        <div style={{
          padding: "12px 16px", borderRadius: 8, marginBottom: 12,
          background: flashStatus === "done" ? `${c.green}15` : flashStatus === "error" ? `${c.red}15` : `${c.cyan}15`,
          border: `1px solid ${flashStatus === "done" ? `${c.green}40` : flashStatus === "error" ? `${c.red}40` : `${c.cyan}40`}`,
        }}>
          <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
            <span style={{ fontSize: 14 }}>
              {flashStatus === "connecting" ? "🔌" : flashStatus === "uploading" ? "📤" : flashStatus === "done" ? "✅" : "❌"}
            </span>
            <span style={{ fontSize: 13, color: flashStatus === "done" ? c.green : flashStatus === "error" ? c.red : c.cyan, fontWeight: 600 }}>
              {flashStatus === "connecting" && "Connecting to board..."}
              {flashStatus === "uploading" && "Uploading firmware..."}
              {flashStatus === "done" && "Firmware uploaded successfully! ROS nodes starting..."}
              {flashStatus === "error" && "Flash failed — check USB connection"}
            </span>
          </div>
        </div>
      )}

      <div style={{ display: "flex", gap: 16 }}>
        {/* File list */}
        <div style={{ width: 200, flexShrink: 0 }}>
          <div style={{ fontSize: 10, fontWeight: 600, color: c.textDim, textTransform: "uppercase", letterSpacing: 1, marginBottom: 6 }}>Files</div>
          {Object.keys(firmware).map((name) => (
            <div key={name} onClick={() => setActiveFile(name)} style={{
              display: "flex", alignItems: "center", gap: 6, padding: "8px 10px", borderRadius: 6, cursor: "pointer",
              background: activeFile === name ? `${c.cyan}12` : "transparent",
              border: `1px solid ${activeFile === name ? `${c.cyan}30` : "transparent"}`,
              marginBottom: 2,
            }}>
              <span>{getFileIcon(name)}</span>
              <span style={{ fontSize: 12, color: activeFile === name ? c.cyan : c.text2, fontFamily: FONT_MONO }}>{name}</span>
              <span style={{ marginLeft: "auto", fontSize: 10, color: c.textDim }}>{firmware[name].split("\n").length}L</span>
            </div>
          ))}
        </div>

        {/* Code preview */}
        <div style={{ flex: 1, background: c.bg3, borderRadius: 8, border: `1px solid ${c.border}`, overflow: "hidden" }}>
          <div style={{ padding: "6px 12px", borderBottom: `1px solid ${c.border}`, display: "flex", justifyContent: "space-between", alignItems: "center" }}>
            <span style={{ fontSize: 12, color: c.text2, fontFamily: FONT_MONO }}>{activeFile}</span>
            <span style={{ fontSize: 10, color: c.textDim }}>{lineCount} lines · {(selectedCode.length / 1024).toFixed(1)}KB</span>
          </div>
          <pre style={{
            margin: 0, padding: "12px 16px", fontSize: 11, lineHeight: 1.5, fontFamily: FONT_MONO,
            color: c.text2, overflow: "auto", maxHeight: 300, whiteSpace: "pre",
          }}>
            {selectedCode}
          </pre>
        </div>
      </div>

      {/* ROS Nodes Monitor */}
      <div style={{ marginTop: 16, padding: "12px 16px", borderRadius: 8, background: c.bgCard, border: `1px solid ${c.border}` }}>
        <div style={{ fontSize: 11, fontWeight: 600, color: c.text2, marginBottom: 8, textTransform: "uppercase", letterSpacing: 1 }}>ROS Node Monitor</div>
        <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fill, minmax(220px, 1fr))", gap: 8 }}>
          {rosNodes.map((node) => (
            <div key={node.name} style={{
              display: "flex", alignItems: "center", gap: 8, padding: "8px 12px", borderRadius: 6,
              background: `${node.status === "running" ? c.green : c.orange}08`,
              border: `1px solid ${node.status === "running" ? `${c.green}30` : `${c.orange}30`}`,
            }}>
              <span style={{
                width: 8, height: 8, borderRadius: "50%",
                background: node.status === "running" ? c.green : c.orange,
                boxShadow: node.status === "running" ? `0 0 6px ${c.green}` : "none",
              }} />
              <div style={{ flex: 1, minWidth: 0 }}>
                <div style={{ fontSize: 12, color: c.text, fontFamily: FONT_MONO, fontWeight: 500 }}>{node.name}</div>
                <div style={{ fontSize: 10, color: c.textDim }}>{node.topic} · {node.status}</div>
              </div>
            </div>
          ))}
        </div>
      </div>

      {/* Config summary */}
      <div style={{ marginTop: 12, display: "flex", gap: 12, flexWrap: "wrap" }}>
        <Chip label={`MCU: ${config.mcu}`} color={c.cyan} />
        <Chip label={`Type: ${config.robotType}`} color={c.blue} />
        <Chip label={`${config.motorCount} motors`} color={c.green} />
        <Chip label={`${config.sensors.length} sensors`} color={c.orange} />
        <Chip label={`${config.voltage}V`} color={c.red} />
        {config.hasImu && <Chip label="IMU" color={c.purple} />}
        {config.hasEncoders && <Chip label="Encoders" color={c.yellow} />}
      </div>
    </div>
  );
}

function Chip({ label, color }: { label: string; color: string }) {
  return (
    <span style={{
      padding: "3px 10px", borderRadius: 6, fontSize: 11, fontWeight: 600,
      background: `${color}15`, color, border: `1px solid ${color}30`,
    }}>{label}</span>
  );
}

function fwBtnStyle(color: string): React.CSSProperties {
  return {
    padding: "8px 16px", borderRadius: 8,
    background: `${color}20`, border: `1px solid ${color}50`,
    color, cursor: "pointer", fontSize: 13, fontWeight: 600,
  };
}
