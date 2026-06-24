// Circuit AI — KiCad-style left dock: project header + quick actions + the design tree.
// (The old feature-launcher sidebar's items now live in the top MenuBar.)

import React from 'react';
import { c, FONT_SANS } from '../../theme';
import { SchDoc } from './doc';
import DesignTree from './DesignTree';

interface LeftDockProps {
  doc: SchDoc;
  activeTab: string;
  selectedId: string | null;
  onSelectRef: (id: string) => void;
  onAction: (a: string) => void;
}

const QUICK: { icon: string; title: string; action: string }[] = [
  { icon: '⚡', title: 'New design', action: 'new' },
  { icon: '📁', title: 'Open project', action: 'projects' },
  { icon: '⭐', title: 'Templates', action: 'templates' },
  { icon: '🔍', title: 'Fetch / add part', action: 'fetch' },
];

export default function LeftDock({ doc, activeTab, selectedId, onSelectRef, onAction }: LeftDockProps) {
  return (
    <div style={{ height: '100%', display: 'flex', flexDirection: 'column', background: c.dockBg, fontFamily: FONT_SANS }}>
      <div style={{ display: 'flex', alignItems: 'center', gap: 4, padding: '7px 8px', borderBottom: `1px solid ${c.border}`, flexShrink: 0 }}>
        <span style={{ fontSize: 10.5, fontWeight: 700, textTransform: 'uppercase', letterSpacing: 0.6, color: c.text2, marginRight: 'auto', paddingLeft: 2 }}>Project</span>
        {QUICK.map((q) => (
          <button key={q.action} title={q.title} onClick={() => onAction(q.action)}
            style={{ width: 24, height: 24, borderRadius: 5, border: `1px solid ${c.border}`, background: c.card2, color: c.textMuted, fontSize: 12, cursor: 'pointer', display: 'flex', alignItems: 'center', justifyContent: 'center' }}>
            {q.icon}
          </button>
        ))}
      </div>
      <DesignTree doc={doc} activeTab={activeTab} selectedId={selectedId} onSelectRef={onSelectRef} />
    </div>
  );
}
