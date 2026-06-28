// Circuit AI — dockable right panel hosting AI Assistant, Copilot, and Inspector tabs.

import React, { useState } from 'react';
import { c, FONT_SANS } from '../../theme';

interface RightDockProps {
  chat: React.ReactNode;
  inspector: React.ReactNode;
  copilot?: React.ReactNode;
  ercCount?: number;
  copilotCount?: number;
}

function RightDockInner({ chat, inspector, copilot, ercCount = 0, copilotCount = 0 }: RightDockProps) {
  const tabs: { id: string; label: string; count?: number }[] = [
    { id: 'ai', label: '✨ AI Assistant' },
  ];
  if (copilot) tabs.push({ id: 'copilot', label: '🤖 Copilot', count: copilotCount });
  tabs.push({ id: 'inspector', label: '🔎 Inspector', count: ercCount });

  const [tab, setTab] = useState<string>('ai');

  return (
    <div style={{ height: '100%', display: 'flex', flexDirection: 'column', background: c.dockBg, fontFamily: FONT_SANS, minWidth: 0 }}>
      <div style={{ display: 'flex', borderBottom: `1px solid ${c.border}`, flexShrink: 0 }}>
        {tabs.map((t) => {
          const on = tab === t.id;
          return (
            <div key={t.id} onClick={() => setTab(t.id)}
              style={{ flex: 1, textAlign: 'center', padding: '8px 4px', fontSize: 11, fontWeight: on ? 600 : 500, color: on ? c.cyan : c.textMuted, cursor: 'pointer', borderBottom: on ? `2px solid ${c.cyan}` : '2px solid transparent', whiteSpace: 'nowrap', overflow: 'hidden', textOverflow: 'ellipsis' }}>
              {t.label}{t.count && t.count > 0 ? ` (${t.count})` : ''}
            </div>
          );
        })}
      </div>
      <div style={{ flex: 1, minHeight: 0, display: tab === 'ai' ? 'flex' : 'none', flexDirection: 'column' }}>{chat}</div>
      <div style={{ flex: 1, minHeight: 0, display: tab === 'copilot' ? 'flex' : 'none', flexDirection: 'column' }}>{copilot}</div>
      <div style={{ flex: 1, minHeight: 0, display: tab === 'inspector' ? 'flex' : 'none', flexDirection: 'column' }}>{inspector}</div>
    </div>
  );
}

const RightDock = React.memo(RightDockInner);
export default RightDock;