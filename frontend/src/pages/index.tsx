import Head from "next/head";
import { useState, useEffect, useRef } from "react";
import { c, FONT_SANS, FONT_MONO } from "../theme";

const PHASES = [
  { num: 1, title: "Core Engine", desc: "Intent parsing, component selection, connection graph, netlist generation", done: true },
  { num: 2, title: "Schematic Output", desc: "KiCad schematic, SVG renderer, ERC engine", done: true },
  { num: 3, title: "PCB Design", desc: "Board spec, layer stackup, placement strategy, auto-routing preview", done: true },
  { num: 4, title: "Web Platform", desc: "Next.js app, schematic viewer, AI chat, dark theme", done: true },
  { num: 5, title: "KiCad Export & Sim", desc: "Download .kicad_sch, BOM CSV, SPICE simulation, Gerber export", done: false, current: true },
  { num: 6, title: "Manufacturing", desc: "JLCPCB/PCBWay integration, BOM cost estimation, assembly package", done: false },
  { num: 7, title: "AI Copilot", desc: "Real-time design suggestions, auto-fix ERC, intelligent component substitution", done: false },
];

const FEATURES = [
  { icon: "🧠", title: "AI Hardware Engineer", desc: "6 specialized AI agents collaborate to design your circuit — from intent analysis to production-ready output.", color: c.accent },
  { icon: "⚡", title: "Instant Schematic", desc: "Generate complete circuit schematics with proper symbols, nets, and power rails in seconds.", color: c.cyan },
  { icon: "🔧", title: "KiCad Export", desc: "Download production-ready .kicad_sch files with footprints, symbols, and netlist.", color: c.green },
  { icon: "📊", title: "SPICE Simulation", desc: "Built-in waveform viewer with transient analysis, frequency response, and signal integrity.", color: c.purple },
  { icon: "🔲", title: "PCB Auto-Layout", desc: "AI-powered component placement, ground pour, via stitching, and design rule checking.", color: c.orange },
  { icon: "🏭", title: "Manufacturing", desc: "JLCPCB/PCBWay integration, BOM cost estimation, and a complete assembly package — from design to doorstep.", color: c.blue },
];

const PIPELINE = [
  { step: 1, icon: "💬", title: "Your Prompt", desc: "Describe your circuit in natural language", example: '"Build an STM32 drone flight controller with IMU, GPS, and 6 PWM outputs"', color: c.accent },
  { step: 2, icon: "🧠", title: "Circuit JSON", desc: "AI agents parse intent, select components, build connections", example: "Structured design: MCU, sensors, power, comms, outputs", color: c.cyan },
  { step: 3, icon: "⚡", title: "Schematic + ERC", desc: "KiCad-compatible schematic with symbols, netlist, and electrical rules check", example: "SVG preview + .kicad_sch + ERC report", color: c.green },
  { step: 4, icon: "📦", title: "PCB + Manufacturing", desc: "Auto-layout PCB, then export Gerbers, BOM, and the full manufacturing package", example: "Gerber + drill + BOM CSV", color: c.purple },
];

const SPOTLIGHT_R = 260;

const BG_IMAGE_1 =
  "https://images.higgs.ai/?default=1&output=webp&url=https%3A%2F%2Fd8j0ntlcm91z4.cloudfront.net%2Fuser_38xzZboKViGWJOttwIXH07lWA1P%2Fhf_20260609_195923_b0ba8ace-1d1d-4f2c-9a28-1ab84b330680.png&w=1280&q=85";
const BG_IMAGE_2 =
  "https://images.higgs.ai/?default=1&output=webp&url=https%3A%2F%2Fd8j0ntlcm91z4.cloudfront.net%2Fuser_38xzZboKViGWJOttwIXH07lWA1P%2Fhf_20260609_201152_bba90a12-bf12-459f-91f0-51f237dbaf3b.png&w=1280&q=85";

// Cursor-following spotlight: reveals `image` through a soft circular mask trailing the cursor.
function RevealLayer({ image, cursorX, cursorY }: { image: string; cursorX: number; cursorY: number }) {
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const [mask, setMask] = useState("");

  useEffect(() => {
    const resize = () => {
      const cv = canvasRef.current;
      if (!cv) return;
      cv.width = window.innerWidth;
      cv.height = window.innerHeight;
    };
    resize();
    window.addEventListener("resize", resize);
    return () => window.removeEventListener("resize", resize);
  }, []);

  useEffect(() => {
    const cv = canvasRef.current;
    if (!cv) return;
    const ctx = cv.getContext("2d");
    if (!ctx) return;
    ctx.clearRect(0, 0, cv.width, cv.height);
    const g = ctx.createRadialGradient(cursorX, cursorY, 0, cursorX, cursorY, SPOTLIGHT_R);
    g.addColorStop(0, "rgba(255,255,255,1)");
    g.addColorStop(0.4, "rgba(255,255,255,1)");
    g.addColorStop(0.6, "rgba(255,255,255,0.75)");
    g.addColorStop(0.75, "rgba(255,255,255,0.4)");
    g.addColorStop(0.88, "rgba(255,255,255,0.12)");
    g.addColorStop(1, "rgba(255,255,255,0)");
    ctx.fillStyle = g;
    ctx.beginPath();
    ctx.arc(cursorX, cursorY, SPOTLIGHT_R, 0, Math.PI * 2);
    ctx.fill();
    setMask(cv.toDataURL());
  }, [cursorX, cursorY]);

  return (
    <>
      <canvas ref={canvasRef} style={{ position: "absolute", inset: 0, pointerEvents: "none", display: "none" }} />
      <div style={{
        position: "absolute", inset: 0, zIndex: 30, pointerEvents: "none",
        backgroundImage: `url(${image})`,
        backgroundPosition: "center", backgroundSize: "cover", backgroundRepeat: "no-repeat",
        maskImage: mask ? `url(${mask})` : undefined,
        WebkitMaskImage: mask ? `url(${mask})` : undefined,
        maskSize: "100% 100%", WebkitMaskSize: "100% 100%",
      }} />
    </>
  );
}

// Unique brand mark: a microchip whose internal traces form an "A" (AI) over node dots.
function Logo({ size = 28 }: { size?: number }) {
  return (
    <svg width={size} height={size} viewBox="0 0 32 32" fill="none" xmlns="http://www.w3.org/2000/svg" style={{ flexShrink: 0 }}>
      <defs>
        <linearGradient id="ca-logo" x1="3" y1="3" x2="29" y2="29" gradientUnits="userSpaceOnUse">
          <stop stopColor={c.cyan} />
          <stop offset="0.5" stopColor={c.blue} />
          <stop offset="1" stopColor={c.green} />
        </linearGradient>
      </defs>
      {/* chip pins */}
      <g stroke="url(#ca-logo)" strokeWidth="2" strokeLinecap="round">
        <path d="M12 6V2.5" /><path d="M20 6V2.5" />
        <path d="M12 29.5V26" /><path d="M20 29.5V26" />
        <path d="M6 12H2.5" /><path d="M6 20H2.5" />
        <path d="M29.5 12H26" /><path d="M29.5 20H26" />
      </g>
      {/* chip body */}
      <rect x="6" y="6" width="20" height="20" rx="5.5" stroke="url(#ca-logo)" strokeWidth="2" />
      {/* internal "A" trace */}
      <g stroke="url(#ca-logo)" strokeWidth="1.9" strokeLinecap="round" strokeLinejoin="round">
        <path d="M11 21.5 L16 10.5 L21 21.5" />
        <path d="M13 17.2 H19" />
      </g>
      {/* nodes */}
      <g fill="url(#ca-logo)">
        <circle cx="16" cy="10.5" r="2.3" />
        <circle cx="11" cy="21.5" r="1.9" />
        <circle cx="21" cy="21.5" r="1.9" />
      </g>
    </svg>
  );
}

export default function HomePage() {
  const [scrolled, setScrolled] = useState(false);
  const [pipelineActive, setPipelineActive] = useState(-1);
  const heroRef = useRef<HTMLDivElement>(null);

  // Cursor spotlight (smoothed)
  const mouse = useRef({ x: -999, y: -999 });
  const smooth = useRef({ x: -999, y: -999 });
  const rafRef = useRef<number | undefined>(undefined);
  const [cursorPos, setCursorPos] = useState({ x: -999, y: -999 });

  useEffect(() => {
    const onMove = (e: MouseEvent) => { mouse.current = { x: e.clientX, y: e.clientY }; };
    window.addEventListener("mousemove", onMove);
    const loop = () => {
      smooth.current.x += (mouse.current.x - smooth.current.x) * 0.1;
      smooth.current.y += (mouse.current.y - smooth.current.y) * 0.1;
      setCursorPos({ x: smooth.current.x, y: smooth.current.y });
      rafRef.current = requestAnimationFrame(loop);
    };
    rafRef.current = requestAnimationFrame(loop);
    return () => {
      window.removeEventListener("mousemove", onMove);
      if (rafRef.current) cancelAnimationFrame(rafRef.current);
    };
  }, []);

  useEffect(() => {
    const handleScroll = () => setScrolled(window.scrollY > 20);
    window.addEventListener("scroll", handleScroll);

    // Pipeline animation
    let step = 0;
    let loopRef: ReturnType<typeof setInterval> | null = null;
    const pipelineInterval = setInterval(() => {
      setPipelineActive(step);
      step++;
      if (step > 3) {
        clearInterval(pipelineInterval);
        setTimeout(() => {
          step = 0;
          loopRef = setInterval(() => {
            setPipelineActive(step);
            step++;
            if (step > 3 && loopRef) { clearInterval(loopRef); loopRef = null; }
          }, 2500);
        }, 3000);
      }
    }, 1200);

    return () => {
      window.removeEventListener("scroll", handleScroll);
      clearInterval(pipelineInterval);
      if (loopRef) clearInterval(loopRef);
    };
  }, []);

  return (
    <>
      <Head>
        <title>Circuit AI — AI-Powered Electronic Circuit Design Platform</title>
        <meta name="viewport" content="width=device-width, initial-scale=1" />
        <link rel="icon" type="image/svg+xml" href="/favicon.svg" />
      </Head>

      <div style={{ minHeight: "100vh", background: c.bg, color: c.text, fontFamily: FONT_SANS, overflow: "hidden" }}>

        {/* ═══ Animated Background ═══ */}
        <div style={{ position: "fixed", inset: 0, pointerEvents: "none", zIndex: 0, overflow: "hidden" }}>
          {/* Grid */}
          <div style={{
            position: "absolute", inset: 0,
            backgroundImage: `linear-gradient(${c.border} 1px, transparent 1px), linear-gradient(90deg, ${c.border} 1px, transparent 1px)`,
            backgroundSize: "60px 60px", opacity: 0.3,
          }} />
          {/* Glow orbs */}
          <div style={{ position: "absolute", top: "10%", left: "15%", width: 400, height: 400, background: `radial-gradient(circle, ${c.accentGlow}, transparent 70%)`, filter: "blur(80px)", opacity: 0.5, animation: "float 8s ease-in-out infinite" }} />
          <div style={{ position: "absolute", top: "50%", right: "10%", width: 300, height: 300, background: `radial-gradient(circle, ${c.cyanGlow}, transparent 70%)`, filter: "blur(60px)", opacity: 0.4, animation: "float 10s ease-in-out infinite reverse" }} />
          <div style={{ position: "absolute", bottom: "10%", left: "40%", width: 350, height: 350, background: `radial-gradient(circle, ${c.greenGlow}, transparent 70%)`, filter: "blur(70px)", opacity: 0.3, animation: "float 12s ease-in-out infinite" }} />
          {/* Circuit trace lines */}
          <svg style={{ position: "absolute", inset: 0, width: "100%", height: "100%", opacity: 0.08 }} xmlns="http://www.w3.org/2000/svg">
            <line x1="0" y1="20%" x2="30%" y2="20%" stroke={c.cyan} strokeWidth="1" />
            <line x1="30%" y1="20%" x2="30%" y2="60%" stroke={c.cyan} strokeWidth="1" />
            <line x1="70%" y1="40%" x2="100%" y2="40%" stroke={c.green} strokeWidth="1" />
            <line x1="70%" y1="40%" x2="70%" y2="80%" stroke={c.green} strokeWidth="1" />
            <line x1="10%" y1="70%" x2="50%" y2="90%" stroke={c.accent} strokeWidth="1" />
            <circle cx="30%" cy="20%" r="3" fill={c.cyan} />
            <circle cx="30%" cy="60%" r="3" fill={c.cyan} />
            <circle cx="70%" cy="40%" r="3" fill={c.green} />
            <circle cx="50%" cy="90%" r="3" fill={c.accent} />
          </svg>
        </div>

        {/* ═══ Nav ═══ */}
        <nav style={{
          display: "flex", justifyContent: "space-between", alignItems: "center",
          padding: "0 40px", height: 64,
          background: scrolled ? "rgba(6,8,13,0.95)" : "rgba(6,8,13,0.7)",
          backdropFilter: "blur(20px)",
          borderBottom: `1px solid ${scrolled ? c.border : "transparent"}`,
          position: "fixed", top: 0, left: 0, right: 0, zIndex: 100,
          transition: "all 0.3s",
        }}>
          <a href="/" style={{ fontSize: 18, fontWeight: 800, color: "#fff", textDecoration: "none", display: "flex", alignItems: "center", gap: 8, letterSpacing: "-0.5px" }}>
            <Logo size={28} /> Circuit AI
          </a>
          <div style={{ display: "flex", gap: "28px", alignItems: "center" }}>
            <a href="#features" style={{ color: c.textMuted, textDecoration: "none", fontSize: 14, fontWeight: 500, transition: "color 0.2s" }}>Features</a>
            <a href="#pipeline" style={{ color: c.textMuted, textDecoration: "none", fontSize: 14, fontWeight: 500 }}>Pipeline</a>
            <a href="#roadmap" style={{ color: c.textMuted, textDecoration: "none", fontSize: 14, fontWeight: 500 }}>Roadmap</a>
            <a href="/design" style={{
              padding: "9px 22px",
              background: `linear-gradient(135deg, ${c.cyan}, ${c.blue})`,
              color: "#fff", textDecoration: "none", borderRadius: 10,
              fontSize: 14, fontWeight: 600,
              boxShadow: `0 0 20px rgba(0,210,255,0.25)`,
              transition: "all 0.2s",
            }}>Open App →</a>
          </div>
        </nav>

        {/* ═══ Hero — cursor-spotlight reveal (peel the PCB back to its schematic) ═══ */}
        <section ref={heroRef} style={{ position: "relative", width: "100%", overflow: "hidden", height: "100vh", background: "#000", zIndex: 1 }}>
          <div style={{ position: "absolute", inset: 0, height: "100dvh" }}>
            {/* Base PCB */}
            <div className="hero-zoom" style={{ position: "absolute", inset: 0, zIndex: 10, backgroundImage: `url(${BG_IMAGE_1})`, backgroundPosition: "center", backgroundSize: "cover", backgroundRepeat: "no-repeat" }} />

            {/* Reveal the second image through the spotlight */}
            <RevealLayer image={BG_IMAGE_2} cursorX={cursorPos.x} cursorY={cursorPos.y} />

            {/* Heading */}
            <div style={{ position: "absolute", top: "15%", left: 0, right: 0, zIndex: 50, display: "flex", flexDirection: "column", alignItems: "center", textAlign: "center", padding: "0 20px", pointerEvents: "none" }}>
              <div style={{ display: "inline-flex", alignItems: "center", gap: 8, padding: "8px 18px", borderRadius: 20, background: "rgba(0,210,255,0.10)", border: `1px solid ${c.border2}`, marginBottom: 26, backdropFilter: "blur(8px)" }}>
                <span style={{ width: 8, height: 8, borderRadius: "50%", background: c.green, display: "inline-block", animation: "pulse 2s infinite" }} />
                <span style={{ fontSize: 13, fontWeight: 600, color: c.cyan }}>Move your cursor to reveal what lies beneath</span>
              </div>
              <h1 style={{ color: "#fff", lineHeight: 0.95, margin: 0 }}>
                <span className="hero-anim hero-reveal" style={{ display: "block", fontFamily: "'Playfair Display', serif", fontStyle: "italic", fontWeight: 400, fontSize: "clamp(2.75rem, 8vw, 6rem)", letterSpacing: "-0.05em", animationDelay: "0.25s" }}>
                  From prompt
                </span>
                <span className="hero-anim hero-reveal" style={{ display: "block", fontWeight: 400, fontSize: "clamp(2.75rem, 8vw, 6rem)", letterSpacing: "-0.08em", marginTop: "-0.25rem", animationDelay: "0.42s" }}>
                  to printed circuit
                </span>
              </h1>
            </div>

            {/* Bottom-left paragraph */}
            <div className="hero-anim hero-fade hero-bl" style={{ position: "absolute", bottom: 56, left: 40, maxWidth: 280, zIndex: 50, animationDelay: "0.7s" }}>
              <p style={{ fontSize: 14, color: "rgba(255,255,255,0.8)", lineHeight: 1.7, margin: 0 }}>
                Six specialized AI agents read your intent and assemble the whole stack — schematic, netlist, PCB, and BOM — in seconds.
              </p>
            </div>

            {/* Bottom-right block */}
            <div className="hero-anim hero-fade" style={{ position: "absolute", bottom: 48, left: 20, right: 20, zIndex: 50, display: "flex", flexDirection: "column", alignItems: "flex-start", gap: 18, animationDelay: "0.85s", marginLeft: "auto", maxWidth: 320 }}>
              <p style={{ fontSize: 14, color: "rgba(255,255,255,0.8)", lineHeight: 1.7, margin: 0 }}>
                Describe your hardware in plain English and watch it become a production-ready design you can export straight to KiCad.
              </p>
              <a href="/design" style={{
                background: `linear-gradient(135deg, ${c.cyan}, ${c.blue})`,
                color: "#fff", textDecoration: "none", fontSize: 15, fontWeight: 600,
                padding: "14px 30px", borderRadius: 999,
                boxShadow: `0 8px 30px rgba(0,210,255,0.3)`,
                display: "inline-flex", alignItems: "center", gap: 8,
              }}>
                ⚡ Start Designing
              </a>
            </div>
          </div>
        </section>

        {/* ═══ Features ═══ */}
        <section id="features" style={{ padding: "100px 40px", position: "relative", zIndex: 1 }}>
          <div style={{ textAlign: "center", marginBottom: "64px" }}>
            <span style={{ fontSize: 13, fontWeight: 600, color: c.cyan, textTransform: "uppercase", letterSpacing: 2 }}>Core Features</span>
            <h2 style={{ fontSize: 42, fontWeight: 800, color: "#fff", margin: "12px 0 0", letterSpacing: "-1px" }}>Everything you need to design hardware</h2>
          </div>
          <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(280px, 360px))", justifyContent: "center", gap: "18px", maxWidth: 1200, margin: "0 auto" }}>
            {FEATURES.map((f, i) => (
              <div key={i} style={{
                background: c.bgCard, borderRadius: 20, padding: "36px 32px",
                border: `1px solid ${c.border}`, position: "relative", overflow: "hidden",
                transition: "all 0.3s", cursor: "default",
              }}
              onMouseEnter={(e) => { e.currentTarget.style.borderColor = f.color; e.currentTarget.style.transform = "translateY(-4px)"; }}
              onMouseLeave={(e) => { e.currentTarget.style.borderColor = c.border; e.currentTarget.style.transform = "translateY(0)"; }}
              >
                <div style={{ position: "absolute", top: 0, left: 0, right: 0, height: 3, background: `linear-gradient(90deg, ${f.color}, transparent)` }} />
                <span style={{ fontSize: 40, display: "block", marginBottom: 16 }}>{f.icon}</span>
                <h4 style={{ margin: "0 0 8px", fontSize: 18, fontWeight: 700, color: "#fff" }}>{f.title}</h4>
                <p style={{ margin: 0, fontSize: 14, color: c.textMuted, lineHeight: 1.7 }}>{f.desc}</p>
              </div>
            ))}
          </div>
        </section>

        {/* ═══ Interactive Pipeline ═══ */}
        <section id="pipeline" style={{ padding: "100px 40px", position: "relative", zIndex: 1 }}>
          <div style={{ textAlign: "center", marginBottom: "64px" }}>
            <span style={{ fontSize: 13, fontWeight: 600, color: c.cyan, textTransform: "uppercase", letterSpacing: 2 }}>How It Works</span>
            <h2 style={{ fontSize: 42, fontWeight: 800, color: "#fff", margin: "12px 0 0", letterSpacing: "-1px" }}>From prompt to production in 4 steps</h2>
          </div>

          <div style={{ maxWidth: 900, margin: "0 auto" }}>
            {PIPELINE.map((s, i) => (
              <div key={i}>
                <div style={{
                  display: "flex", gap: 24, alignItems: "flex-start",
                  background: pipelineActive >= i ? `${s.color}08` : c.bgCard,
                  borderRadius: 16, padding: "28px 32px",
                  border: `1px solid ${pipelineActive >= i ? `${s.color}40` : c.border}`,
                  transition: "all 0.5s",
                  boxShadow: pipelineActive >= i ? `0 0 30px ${s.color}15` : "none",
                }}>
                  <div style={{
                    width: 56, height: 56, borderRadius: 14,
                    background: pipelineActive >= i ? `${s.color}20` : `${c.border}`,
                    border: `1px solid ${pipelineActive >= i ? `${s.color}40` : c.border}`,
                    display: "flex", alignItems: "center", justifyContent: "center",
                    fontSize: 24, flexShrink: 0,
                    transition: "all 0.5s",
                  }}>
                    {s.icon}
                  </div>
                  <div style={{ flex: 1 }}>
                    <div style={{ display: "flex", alignItems: "center", gap: 10, marginBottom: 4 }}>
                      <span style={{
                        fontSize: 11, fontWeight: 700, color: pipelineActive >= i ? s.color : c.textDim,
                        padding: "2px 8px", borderRadius: 6,
                        background: pipelineActive >= i ? `${s.color}20` : c.bgCard2,
                      }}>STEP {s.step}</span>
                      <h4 style={{ margin: 0, fontSize: 18, fontWeight: 700, color: pipelineActive >= i ? "#fff" : c.text }}>{s.title}</h4>
                      {pipelineActive === i && (
                        <div style={{ width: 8, height: 8, borderRadius: "50%", background: s.color, animation: "pulse 1s infinite", marginLeft: "auto" }} />
                      )}
                    </div>
                    <p style={{ margin: "0 0 8px", fontSize: 14, color: c.textMuted, lineHeight: 1.6 }}>{s.desc}</p>
                    <code style={{ fontSize: 12, color: pipelineActive >= i ? s.color : c.textDim, fontFamily: FONT_MONO }}>{s.example}</code>
                  </div>
                </div>
                {i < 3 && (
                  <div style={{ display: "flex", justifyContent: "flex-start", padding: "8px 0 8px 54px" }}>
                    <div style={{
                      width: 2, height: 24,
                      background: pipelineActive > i ? `linear-gradient(to bottom, ${s.color}, ${PIPELINE[i+1].color})` : c.border2,
                      transition: "all 0.5s",
                    }} />
                  </div>
                )}
              </div>
            ))}
          </div>
        </section>

        {/* ═══ Roadmap ═══ */}
        <section id="roadmap" style={{ padding: "100px 40px", position: "relative", zIndex: 1 }}>
          <div style={{ textAlign: "center", marginBottom: "64px" }}>
            <span style={{ fontSize: 13, fontWeight: 600, color: c.cyan, textTransform: "uppercase", letterSpacing: 2 }}>Development Roadmap</span>
            <h2 style={{ fontSize: 42, fontWeight: 800, color: "#fff", margin: "12px 0 0", letterSpacing: "-1px" }}>Where we are</h2>
          </div>
          <div style={{ maxWidth: 800, margin: "0 auto", display: "flex", flexDirection: "column", gap: 10 }}>
            {PHASES.map((p) => (
              <div key={p.num} style={{
                display: "flex", alignItems: "center", gap: 20,
                padding: "18px 24px",
                background: p.current ? `${c.cyanGlow}` : c.bgCard,
                borderRadius: 14,
                border: `1px solid ${p.current ? `${c.cyan}40` : c.border}`,
                boxShadow: p.current ? `0 0 20px ${c.cyanGlow}` : "none",
                transition: "all 0.3s",
              }}>
                <div style={{
                  width: 44, height: 44, borderRadius: 10,
                  background: p.done ? `${c.green}15` : p.current ? `${c.cyan}20` : c.bgCard2,
                  border: `1px solid ${p.done ? `${c.green}30` : p.current ? `${c.cyan}40` : c.border}`,
                  display: "flex", alignItems: "center", justifyContent: "center",
                  fontSize: 16, fontWeight: 800,
                  color: p.done ? c.green : p.current ? c.cyan : c.textDim,
                  flexShrink: 0,
                }}>
                  {p.done ? "✓" : p.num}
                </div>
                <div style={{ flex: 1 }}>
                  <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
                    <span style={{ fontWeight: 700, fontSize: 15, color: p.current ? "#fff" : c.text }}>{p.title}</span>
                    <span style={{
                      fontSize: 11, fontWeight: 600, padding: "3px 10px", borderRadius: 8,
                      background: p.done ? c.greenGlow : p.current ? c.cyanGlow : c.bgCard2,
                      color: p.done ? c.green : p.current ? c.cyan : c.textDim,
                    }}>
                      {p.done ? "✓ Done" : p.current ? "● Current" : "○ Upcoming"}
                    </span>
                  </div>
                  <p style={{ margin: "4px 0 0", fontSize: 13, color: c.textMuted, lineHeight: 1.5 }}>{p.desc}</p>
                </div>
              </div>
            ))}
          </div>
        </section>

        {/* ═══ CTA ═══ */}
        <section style={{ padding: "100px 40px", textAlign: "center", position: "relative", zIndex: 1 }}>
          <div style={{
            maxWidth: 700, margin: "0 auto", padding: "64px 48px",
            background: `linear-gradient(135deg, rgba(0,210,255,0.06), rgba(108,92,231,0.08))`,
            borderRadius: 24, border: `1px solid ${c.border}`,
            position: "relative", overflow: "hidden",
          }}>
            <div style={{ position: "absolute", top: "-50%", left: "50%", transform: "translateX(-50%)", width: 400, height: 400, background: `radial-gradient(circle, ${c.cyanGlow}, transparent 70%)`, filter: "blur(60px)", pointerEvents: "none" }} />
            <div style={{ position: "relative", zIndex: 1 }}>
              <h2 style={{ fontSize: 36, fontWeight: 800, color: "#fff", marginBottom: 12, letterSpacing: "-0.5px" }}>Ready to build?</h2>
              <p style={{ color: c.textMuted, marginBottom: "36px", fontSize: 17, lineHeight: 1.7 }}>From prompt to production-ready PCB design in minutes. No schematic capture required.</p>
              <a href="/design" style={{
                padding: "18px 48px",
                background: `linear-gradient(135deg, ${c.cyan}, ${c.blue})`,
                color: "#fff", textDecoration: "none", borderRadius: 14,
                fontSize: 17, fontWeight: 700,
                boxShadow: `0 8px 30px rgba(0,210,255,0.3)`,
                display: "inline-flex", alignItems: "center", gap: 10,
              }}>
                ⚡ Start Designing →
              </a>
            </div>
          </div>
        </section>

        {/* ═══ Footer ═══ */}
        <footer style={{ display: "flex", justifyContent: "space-between", alignItems: "center", padding: "24px 40px", borderTop: `1px solid ${c.border}`, position: "relative", zIndex: 1 }}>
          <span style={{ color: c.textDim, fontSize: 13, display: "flex", alignItems: "center", gap: 8 }}>
            <Logo size={18} /> Circuit AI v2.1
          </span>
          <div style={{ display: "flex", gap: "24px" }}>
            <a href="#features" style={{ color: c.textDim, textDecoration: "none", fontSize: 13 }}>Features</a>
            <a href="#pipeline" style={{ color: c.textDim, textDecoration: "none", fontSize: 13 }}>Pipeline</a>
            <a href="#roadmap" style={{ color: c.textDim, textDecoration: "none", fontSize: 13 }}>Roadmap</a>
            <a href="/design" style={{ color: c.textDim, textDecoration: "none", fontSize: 13 }}>App</a>
          </div>
        </footer>

        {/* ═══ Global Animations ═══ */}
        <style>{`
          @keyframes float {
            0%, 100% { transform: translateY(0) translateX(0); }
            25% { transform: translateY(-20px) translateX(10px); }
            50% { transform: translateY(0) translateX(20px); }
            75% { transform: translateY(20px) translateX(10px); }
          }
          @keyframes pulse {
            0%, 100% { opacity: 1; }
            50% { opacity: 0.5; }
          }
          @keyframes blink {
            0%, 100% { opacity: 1; }
            50% { opacity: 0; }
          }
          @keyframes heroReveal { 0%{opacity:0;transform:translateY(28px);filter:blur(12px)} 100%{opacity:1;transform:translateY(0);filter:blur(0)} }
          @keyframes heroFadeUp { 0%{opacity:0;transform:translateY(20px)} 100%{opacity:1;transform:translateY(0)} }
          @keyframes heroZoom { 0%{transform:scale(1.12)} 100%{transform:scale(1)} }
          .hero-anim { opacity:0; animation-fill-mode:forwards; animation-timing-function:cubic-bezier(0.16,1,0.3,1); }
          .hero-reveal { animation-name:heroReveal; animation-duration:1.1s; }
          .hero-fade { animation-name:heroFadeUp; animation-duration:1s; }
          .hero-zoom { animation:heroZoom 1.8s cubic-bezier(0.16,1,0.3,1) forwards; }
          @media (prefers-reduced-motion: reduce){ .hero-anim,.hero-zoom{ animation:none; opacity:1; } }
          @media (max-width: 640px){ .hero-bl{ display:none !important; } }
          nav a:hover { color: ${c.cyan} !important; }
          section { scroll-margin-top: 80px; }
          * { scroll-behavior: smooth; }
          ::-webkit-scrollbar { width: 6px; }
          ::-webkit-scrollbar-track { background: ${c.bg}; }
          ::-webkit-scrollbar-thumb { background: ${c.border2}; border-radius: 3px; }
          ::selection { background: rgba(0,210,255,0.2); color: #fff; }
        `}</style>
      </div>
    </>
  );
}
