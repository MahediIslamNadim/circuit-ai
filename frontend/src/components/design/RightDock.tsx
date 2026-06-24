// Circuit AI — dockable right panel hosting the AI Assistant (chat) and Inspector as tabs.
// Both children stay mounted (toggled with display) so chat state/scroll survive tab switches.

import React, { useState } from 'react';
import { c, FONT_SANS } from '../../theme';

interface RightDockProps {
  chat: React.ReactNode;
  inspector: React.ReactNode;
  ercCount?: number;
}

export default function RightDock({ chat, inspector, ercCount = 0 }: RightDockProps) {
  const [tab, setTab] = useState<'ai' | 'inspector'>('ai');
  const TABS: { id: 'ai' | 'inspector'; label: string }[] = [
    { id: 'ai', label: '✨ AI Assistant' },
    { id: 'inspector', label: '🔎 Inspector' },
  ];
  return (
    <div style={{ height: '100%', display: 'flex', flexDirection: 'column', background: c.dockBg, fontFamily: FONT_SANS, minWidth: 0 }}>
      <div style={{ display: 'flex', borderBottom: `1px solid ${c.border}`, flexShrink: 0 }}>
        {TABS.map((t) => {
          const on = tab === t.id;
          return (
            <div key={t.id} onClick={() => setTab(t.id)}
              style={{ flex: 1, textAlign: 'center', padding: '8px 6px', fontSize: 11.5, fontWeight: on ? 600 : 500, color: on ? c.cyan : c.textMuted, cursor: 'pointer', borderBottom: on ? `2px solid ${c.cyan}` : '2px solid transparent' }}>
              {t.label}{t.id === 'inspector' && ercCount > 0 ? ` (${ercCount})` : ''}
            </div>
          );
        })}
      </div>
      <div style={{ flex: 1, minHeight: 0, display: tab === 'ai' ? 'flex' : 'none', flexDirection: 'column' }}>{chat}</div>
      <div style={{ flex: 1, minHeight: 0, display: tab === 'inspector' ? 'flex' : 'none', flexDirection: 'column' }}>{inspector}</div>
    </div>
  );
}
