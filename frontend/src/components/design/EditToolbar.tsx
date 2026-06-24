// Circuit AI — Vertical edit-tool palette for the schematic canvas (KiCad-style).
// Pure presentational; state lives in SchematicEditor. Colors/fonts from theme only.

import React, { useState } from 'react';
import { c, FONT_SANS, FONT_MONO } from '../../theme';

export type Tool = 'select' | 'wire' | 'delete';

interface Props {
  tool: Tool;
  setTool: (t: Tool) => void;
  onRotate: () => void;
  onMirror: () => void;
  onDelete: () => void;
  hasSelection: boolean;
}

const TOOLS: { id: Tool; icon: string; title: string; key: string }[] = [
  { id: 'select', icon: '⬚', title: 'Select / move', key: 'V' },
  { id: 'wire', icon: '╱', title: 'Draw wire — click pin to pin', key: 'W' },
  { id: 'delete', icon: '⌫', title: 'Delete — click a part or wire', key: 'D' },
];

export default function EditToolbar({ tool, setTool, onRotate, onMirror, onDelete, hasSelection }: Props) {
  const [hovered, setHovered] = useState<string | null>(null);

  const btn = (active: boolean): React.CSSProperties => ({
    width: 34, height: 34, borderRadius: 7,
    border: `1px solid ${active ? c.cyan : c.border}`,
    background: active ? c.cyanGlow : c.card2,
    color: active ? c.cyan : c.textMuted,
    fontSize: 15, cursor: 'pointer', display: 'flex', alignItems: 'center',
    justifyContent: 'center', fontFamily: FONT_SANS, lineHeight: 1,
    transition: 'all 0.15s ease',
  });
  const action = (enabled: boolean): React.CSSProperties => ({
    ...btn(false),
    color: enabled ? c.text2 : c.border2,
    cursor: enabled ? 'pointer' : 'default',
    opacity: enabled ? 1 : 0.5,
  });

  return (
    <div style={{
      position: 'absolute', top: 12, left: 12, zIndex: 5,
      display: 'flex', flexDirection: 'column', gap: 4,
      background: 'rgba(6,8,13,0.9)', border: `1px solid ${c.border}`,
      borderRadius: 10, padding: 6, backdropFilter: 'blur(10px)',
      boxShadow: '0 4px 16px rgba(0,0,0,0.3)',
    }}>
      {TOOLS.map((t) => (
        <div key={t.id} style={{ position: 'relative' }}>
          <button
            title={`${t.title} (${t.key})`}
            style={btn(tool === t.id)}
            onClick={() => setTool(t.id)}
            onMouseEnter={() => setHovered(t.id)}
            onMouseLeave={() => setHovered(null)}
          >
            {t.icon}
            <span style={{
              position: 'absolute', left: 40, top: '50%', transform: 'translateY(-50%)',
              background: c.bg2, border: `1px solid ${c.border2}`, borderRadius: 5,
              padding: '3px 8px', fontSize: 10, fontWeight: 600, whiteSpace: 'nowrap',
              color: c.text, pointerEvents: 'none', opacity: hovered === t.id ? 1 : 0,
              transition: 'opacity 0.15s ease', boxShadow: '0 2px 8px rgba(0,0,0,0.3)',
              fontFamily: FONT_SANS,
            }}>
              {t.title}
            </span>
          </button>
        </div>
      ))}
      <div style={{ height: 1, background: c.border, margin: '3px 2px' }} />
      <button title="Rotate 90° (R)" style={action(hasSelection)} onClick={() => hasSelection && onRotate()}>⟳</button>
      <button title="Mirror (F)" style={action(hasSelection)} onClick={() => hasSelection && onMirror()}>⇋</button>
      <button title="Delete selected (Del)" style={action(hasSelection)} onClick={() => hasSelection && onDelete()}>🗑</button>
    </div>
  );
}
