// Circuit AI — Shared theme constants (import from any page/component)

export const c = {
  bg: "#06080d", bg2: "#0a0e17", bg3: "#0d1220",
  card: "rgba(12,16,24,0.8)", card2: "rgba(17,24,39,0.6)",
  bgCard: "rgba(12,16,24,0.8)", bgCard2: "rgba(17,24,39,0.6)",
  border: "rgba(26,34,54,0.8)", border2: "rgba(56,72,100,0.3)",
  text: "#e8ecf1", text2: "#b0bdd0", textMuted: "#7a8ba3", textDim: "#4a5a6e",
  cyan: "#00d2ff", cyanGlow: "rgba(0,210,255,0.12)",
  blue: "#3b82f6", blue2: "#2563eb", blueGlow: "rgba(59,130,246,0.12)",
  purple: "#a855f7", purple2: "#7c3aed", purpleGlow: "rgba(168,85,247,0.12)",
  accent: "#6c5ce7", accent2: "#8b5cf6", accentGlow: "rgba(108,92,231,0.15)",
  green: "#00d2a0", greenGlow: "rgba(0,210,160,0.12)",
  red: "#ff4757", redGlow: "rgba(255,71,87,0.12)",
  orange: "#ffa502", orangeGlow: "rgba(255,165,2,0.12)",
  yellow: "#ffd32a", pink: "#ff6b9d",
  // Chrome / window tokens (KiCad-style shell)
  menuBg: "#0d1220", dockBg: "#0a0e17", splitter: "rgba(56,72,100,0.45)",
  splitterHover: "#00d2ff",
} as const;

export const FONT_SANS = "'Inter', -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif";
export const FONT_MONO = "'JetBrains Mono', 'Fira Code', 'Source Code Pro', monospace";

// Layout constants
export const SIDEBAR_W = 220;
export const CHAT_W = 320;
export const BOTTOM_H = 180;
export const TOOLBAR_H = 48;
