import React, { useState } from 'react';
import { c, FONT_MONO, FONT_SANS } from '../../theme';

interface BomViewProps {
  result: any;
  onExportCsv?: () => void;
}

const PRIORITY_COLOR: Record<string, { bg: string; fg: string }> = {
  critical: { bg: `${c.red}18`, fg: c.red },
  high: { bg: `${c.orange}18`, fg: c.orange },
  medium: { bg: `${c.yellow}18`, fg: c.yellow },
  low: { bg: `${c.textDim}18`, fg: c.textDim },
};

export default function BomView({ result, onExportCsv }: BomViewProps) {
  const bom: any[] = result?.bom || [];
  const hasData = bom.length > 0;
  const [hoveredRow, setHoveredRow] = useState<number | null>(null);

  const totalQty = bom.reduce((s, it) => s + (Number(it.quantity) || 1), 0);
  const totalCost = bom.reduce((s, it) => {
    const unit = Number(it.unit_price ?? it.price ?? 0);
    return s + unit * (Number(it.quantity) || 1);
  }, 0);
  const hasCost = totalCost > 0;

  const cols = ['Ref', 'Part Number', 'Role', 'Category', 'Qty', 'Unit $', 'Total $', 'Priority'];

  return (
    <div style={{ height: '100%', display: 'flex', flexDirection: 'column', background: c.bg }}>
      {/* Toolbar */}
      <div style={{ display: 'flex', alignItems: 'center', gap: 10, padding: '8px 14px', borderBottom: `1px solid ${c.border}`, background: c.bg2, flexShrink: 0 }}>
        <span style={{ fontSize: 11, fontWeight: 600, color: c.textMuted }}>Bill of Materials</span>
        {hasData && <span style={{ fontSize: 10.5, color: c.cyan }}>{bom.length} line items · {totalQty} parts</span>}
        <button onClick={onExportCsv} disabled={!hasData}
          style={{ marginLeft: 'auto', padding: '5px 12px', background: c.card2, border: `1px solid ${c.border}`, borderRadius: 6, color: c.text2, fontSize: 11, fontWeight: 500, cursor: hasData ? 'pointer' : 'default', opacity: hasData ? 1 : 0.5 }}>
          ↓ Export CSV
        </button>
      </div>

      <div style={{ flex: 1, overflow: 'auto' }}>
        {!hasData ? (
          <div style={{ display: 'flex', flexDirection: 'column', alignItems: 'center', justifyContent: 'center', height: '100%', color: c.textDim, gap: 10 }}>
            <div style={{ fontSize: 44, opacity: 0.3 }}>📦</div>
            <div style={{ fontSize: 13 }}>No BOM data — generate a circuit first.</div>
          </div>
        ) : (
          <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: 12 }}>
            <thead>
              <tr style={{ position: 'sticky', top: 0, background: c.bg2, zIndex: 1 }}>
                {cols.map((h) => (
                  <th key={h} style={{ padding: '9px 12px', textAlign: h.includes('$') || h === 'Qty' ? 'right' : 'left', color: c.textDim, fontWeight: 600, fontSize: 10, textTransform: 'uppercase', letterSpacing: 0.4, borderBottom: `1px solid ${c.border}` }}>{h}</th>
                ))}
              </tr>
            </thead>
            <tbody>
              {bom.map((item, i) => {
                const unit = Number(item.unit_price ?? item.price ?? 0);
                const qty = Number(item.quantity) || 1;
                const pr = item.priority;
                const pColor = PRIORITY_COLOR[pr] || PRIORITY_COLOR.low;
                const isHovered = hoveredRow === i;
                const ref = item.ref || item.designator || `U${i + 1}`;
                return (
                  <tr key={i}
                    onMouseEnter={() => setHoveredRow(i)}
                    onMouseLeave={() => setHoveredRow(null)}
                    style={{
                      borderBottom: `1px solid ${c.border}`,
                      background: isHovered ? 'rgba(0,210,255,0.04)' : i % 2 === 0 ? 'transparent' : 'rgba(13,16,32,0.4)',
                      transition: 'background 0.12s',
                    }}>
                    <td style={{ padding: '8px 12px', fontFamily: FONT_MONO, color: c.cyan, fontWeight: 600 }}>{ref}</td>
                    <td style={{ padding: '8px 12px', fontFamily: FONT_MONO, color: c.text }}>{item.part_number || '—'}</td>
                    <td style={{ padding: '8px 12px', color: c.text2, maxWidth: 180, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>{item.role || '—'}</td>
                    <td style={{ padding: '8px 12px', color: c.textMuted, textTransform: 'capitalize' }}>{item.category || '—'}</td>
                    <td style={{ padding: '8px 12px', textAlign: 'right', fontFamily: FONT_MONO, color: c.text2 }}>{qty}</td>
                    <td style={{ padding: '8px 12px', textAlign: 'right', fontFamily: FONT_MONO, color: c.textMuted }}>{unit ? `$${unit.toFixed(2)}` : '—'}</td>
                    <td style={{ padding: '8px 12px', textAlign: 'right', fontFamily: FONT_MONO, color: c.text2 }}>{unit ? `$${(unit * qty).toFixed(2)}` : '—'}</td>
                    <td style={{ padding: '8px 12px' }}>
                      {pr ? (
                        <span style={{
                          display: 'inline-block', fontSize: 9, fontWeight: 700, textTransform: 'uppercase',
                          color: pColor.fg, background: pColor.bg,
                          border: `1px solid ${pColor.fg}33`, borderRadius: 4, padding: '1px 6px',
                        }}>{pr}</span>
                      ) : '—'}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        )}
      </div>

      {hasData && (
        <div style={{ display: 'flex', justifyContent: 'flex-end', alignItems: 'center', gap: 24, padding: '10px 16px', borderTop: `1px solid ${c.border}`, background: c.bg2, flexShrink: 0 }}>
          <span style={{ fontSize: 11, color: c.textMuted }}>Total parts: <span style={{ color: c.text, fontWeight: 600 }}>{totalQty}</span></span>
          {hasCost && <span style={{ fontSize: 13, color: c.textMuted }}>Est. cost: <span style={{ color: c.green, fontWeight: 800, fontSize: 16 }}>${totalCost.toFixed(2)}</span></span>}
        </div>
      )}
    </div>
  );
}
