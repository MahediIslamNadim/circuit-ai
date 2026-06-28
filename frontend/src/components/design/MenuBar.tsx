// Circuit AI — KiCad-style top menu bar. Pure presentational: every item dispatches an
// action string already understood by design.tsx (dispatch / handleSidebar) plus a few
// new shell actions (undo/redo/toggle:*). Click-outside closes the open menu.

import React, { useState } from 'react';
import { c, FONT_SANS } from '../../theme';

interface MenuItem { label?: string; action?: string; shortcut?: string; sep?: boolean; disabled?: boolean; check?: boolean }
interface Menu { id: string; label: string; items: MenuItem[] }

interface MenuBarProps {
  onAction: (a: string) => void;
  canUndo: boolean;
  canRedo: boolean;
  docks: { left: boolean; right: boolean; bottom: boolean };
}

export default function MenuBar({ onAction, canUndo, canRedo, docks }: MenuBarProps) {
  const [open, setOpen] = useState<string | null>(null);

  const MENUS: Menu[] = [
    { id: 'file', label: 'File', items: [
      { label: 'New Design', action: 'new', shortcut: 'Ctrl+N' },
      { label: 'Open Project…', action: 'projects', shortcut: 'Ctrl+O' },
      { label: 'Templates…', action: 'templates' },
      { sep: true },
      { label: 'Export KiCad', action: 'export:kicad' },
      { label: 'Export Schematic SVG', action: 'export:schematic_svg' },
      { label: 'Export BOM (CSV)', action: 'export:bom_csv' },
      { label: 'Fabrication (Gerber)…', action: 'soon' },
    ] },
    { id: 'edit', label: 'Edit', items: [
      { label: 'Undo', action: 'undo', shortcut: 'Ctrl+Z', disabled: !canUndo },
      { label: 'Redo', action: 'redo', shortcut: 'Ctrl+Shift+Z', disabled: !canRedo },
    ] },
    { id: 'view', label: 'View', items: [
      { label: 'Schematic Editor', action: 'tab:schematic' },
      { label: 'PCB Layout', action: 'tab:pcb' },
      { label: 'Wiring Harness', action: 'tab:wiring' },
      { label: 'Circuit JSON', action: 'tab:json' },
      { label: 'Firmware', action: 'tab:firmware' },
      { label: 'HIL Test', action: 'tab:hil' },
      { label: 'Bill of Materials', action: 'tab:bom' },
      { sep: true },
      { label: 'Left Panel', action: 'toggle:left', check: docks.left },
      { label: 'Right Panel', action: 'toggle:right', check: docks.right },
      { label: 'Bottom Panel', action: 'toggle:bottom', check: docks.bottom },
    ] },
    { id: 'place', label: 'Place', items: [
      { label: 'Fetch / Add Component…', action: 'fetch' },
    ] },
    { id: 'inspect', label: 'Inspect', items: [
      { label: 'Electrical Rules (ERC)', action: 'erc' },
      { label: 'Netlist', action: 'bottom:netlist' },
      { label: 'Bill of Materials', action: 'bottom:bom' },
    ] },
    { id: 'tools', label: 'Tools', items: [
      { label: 'Component Library…', action: 'fetch' },
      { label: 'Export KiCad Project', action: 'export:kicad' },
    ] },
    { id: 'help', label: 'Help', items: [
      { label: 'About Circuit AI', action: 'about' },
    ] },
  ];

  const fire = (it: MenuItem) => {
    if (it.disabled || !it.action) return;
    setOpen(null);
    onAction(it.action);
  };

  return (
    <div style={{ position: 'relative', height: 30, flexShrink: 0, display: 'flex', alignItems: 'center', gap: 2, padding: '0 8px', background: c.menuBg, borderBottom: `1px solid ${c.border}`, fontFamily: FONT_SANS, zIndex: 60 }}>
      <span style={{ display: 'inline-flex', alignItems: 'center', gap: 6, marginRight: 8, fontWeight: 800, fontSize: 12, color: c.cyan, letterSpacing: 0.3 }}>
        <span style={{ width: 16, height: 16, borderRadius: 4, background: `linear-gradient(135deg, ${c.cyan}, ${c.blue})`, color: '#021016', display: 'inline-flex', alignItems: 'center', justifyContent: 'center', fontSize: 11, fontWeight: 900 }}>C</span>
        Circuit AI
      </span>
      {MENUS.map((m) => {
        const isOpen = open === m.id;
        return (
          <div key={m.id} style={{ position: 'relative' }}>
            <button
              onClick={() => setOpen(isOpen ? null : m.id)}
              onMouseEnter={() => setOpen((o) => (o ? m.id : o))}
              style={{ height: 22, padding: '0 9px', borderRadius: 5, border: 'none', cursor: 'pointer', fontSize: 12, color: isOpen ? c.text : c.text2, background: isOpen ? c.card2 : 'transparent', fontFamily: FONT_SANS }}>
              {m.label}
            </button>
            {isOpen && (
              <div style={{ position: 'absolute', top: 26, left: 0, minWidth: 220, background: c.bg3, border: `1px solid ${c.border2}`, borderRadius: 8, boxShadow: '0 14px 40px rgba(0,0,0,0.55)', padding: 4, zIndex: 61 }}>
                {m.items.map((it, i) => it.sep
                  ? <div key={i} style={{ height: 1, background: c.border, margin: '4px 6px' }} />
                  : (
                    <button key={i} disabled={it.disabled} onClick={() => fire(it)}
                      style={{ width: '100%', display: 'flex', alignItems: 'center', gap: 10, padding: '6px 9px', borderRadius: 5, border: 'none', cursor: it.disabled ? 'default' : 'pointer', background: 'transparent', color: it.disabled ? c.textDim : c.text2, fontSize: 12, fontFamily: FONT_SANS, textAlign: 'left' }}
                      onMouseEnter={(e) => { if (!it.disabled) (e.currentTarget.style.background = c.card2); }}
                      onMouseLeave={(e) => (e.currentTarget.style.background = 'transparent')}>
                      <span style={{ width: 12, color: c.cyan }}>{it.check ? '✓' : ''}</span>
                      <span style={{ flex: 1 }}>{it.label}</span>
                      {it.shortcut && <span style={{ fontSize: 10.5, color: c.textDim }}>{it.shortcut}</span>}
                    </button>
                  ))}
              </div>
            )}
          </div>
        );
      })}
      {/* click-outside backdrop */}
      {open && <div onClick={() => setOpen(null)} style={{ position: 'fixed', inset: 0, zIndex: 59 }} />}
    </div>
  );
}
