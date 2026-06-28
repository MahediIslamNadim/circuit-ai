// Circuit AI — KiCad-style Inspector / Properties panel. Read-only summary of the current
// selection plus design stats and ERC issues. (In-canvas popover still does the editing.)

import React from 'react';
import { c, FONT_MONO, FONT_SANS } from '../../theme';
import { getCatColor } from '../../pages/design';

export interface SelInfo { ref: string; partNumber: string; category: string; value?: string; pins: number; role?: string }

interface InspectorProps { sel: SelInfo | null; result: any }

function InspectorInner({ sel, result }: InspectorProps) {
  const comps = result?.components?.length ?? 0;
  const nets = (result?.connection_graph?.length ?? result?.netlist?.length) ?? 0;
  const erc: any[] = result?.erc_issues || [];
  const board = result?.pcb?.board;

  const Row = ({ k, v }: { k: string; v: React.ReactNode }) => (
    <div style={{ display: 'flex', fontSize: 11, padding: '4px 0' }}>
      <span style={{ width: 78, color: c.textMuted, flexShrink: 0 }}>{k}</span>
      <span style={{ color: c.text, fontFamily: FONT_MONO, wordBreak: 'break-all' }}>{v}</span>
    </div>
  );

  return (
    <div style={{ flex: 1, overflow: 'auto', padding: 12, fontFamily: FONT_SANS }}>
      <div style={{ fontSize: 10, fontWeight: 700, textTransform: 'uppercase', letterSpacing: 0.6, color: c.textDim, marginBottom: 6 }}>Properties</div>
      {sel ? (
        <div style={{ border: `1px solid ${c.border}`, borderRadius: 8, padding: '8px 10px', background: c.card, marginBottom: 14 }}>
          <div style={{ fontSize: 12, fontWeight: 700, color: getCatColor(sel.category), marginBottom: 4 }}>{sel.ref} · {sel.partNumber}</div>
          <Row k="Category" v={sel.category} />
          {sel.value && <Row k="Value" v={sel.value} />}
          {sel.role && <Row k="Role" v={sel.role} />}
          <Row k="Pins" v={sel.pins} />
        </div>
      ) : (
        <div style={{ fontSize: 11, color: c.textDim, marginBottom: 14 }}>Select a part on the canvas or in the tree.</div>
      )}

      <div style={{ fontSize: 10, fontWeight: 700, textTransform: 'uppercase', letterSpacing: 0.6, color: c.textDim, marginBottom: 6 }}>Design</div>
      <div style={{ border: `1px solid ${c.border}`, borderRadius: 8, padding: '6px 10px', background: c.card, marginBottom: 14 }}>
        <Row k="Parts" v={comps} />
        <Row k="Nets" v={nets} />
        {board && <Row k="Board" v={`${board.layers || 2}L · ${board.width_mm || 40}×${board.height_mm || 40} mm`} />}
      </div>

      <div style={{ fontSize: 10, fontWeight: 700, textTransform: 'uppercase', letterSpacing: 0.6, color: c.textDim, marginBottom: 6 }}>
        ERC ({erc.length})
      </div>
      {erc.length === 0 ? (
        <div style={{ fontSize: 11, color: c.green }}>✓ No electrical-rule issues</div>
      ) : erc.slice(0, 30).map((e, i) => (
        <div key={i} style={{ fontSize: 10.5, color: c.textMuted, lineHeight: 1.5, marginBottom: 5, display: 'flex', gap: 6 }}>
          <span style={{ color: e.severity === 'error' ? c.red : e.severity === 'warning' ? c.orange : c.textDim }}>●</span>
          <span>{e.message}</span>
        </div>
      ))}
    </div>
  );
}

const Inspector = React.memo(InspectorInner);
export default Inspector;