import React from 'react';
import { c, FONT_MONO } from '../../theme';

interface BottomPanelProps {
  bottomTab: string;
  setBottomTab: (t: string) => void;
  result: any;
}

const TABS = [
  { id: 'netlist', label: '📋 Netlist' },
  { id: 'erc', label: '✅ ERC' },
  { id: 'pcb', label: '🔲 PCB' },
  { id: 'bom', label: '📦 BOM' },
];

const REF_PREFIX: Record<string, string> = {
  led: 'D', diode: 'D', mosfet: 'Q', capacitor: 'C', resistor: 'R',
  crystal: 'Y', connector: 'J', buzzer: 'LS',
};

export default function BottomPanel({ bottomTab, setBottomTab, result }: BottomPanelProps) {
  return (
    <div style={{ height: '100%', background: c.bg2, display: 'flex', flexDirection: 'column', flexShrink: 0 }}>
      <div style={{ display: 'flex', gap: 0, padding: '0 12px', borderBottom: `1px solid ${c.border}`, flexShrink: 0 }}>
        {TABS.map((tab) => (
          <div key={tab.id} onClick={() => setBottomTab(tab.id)}
            style={{ padding: '8px 14px', fontSize: 11.5, fontWeight: 500, color: bottomTab === tab.id ? c.cyan : c.textMuted, cursor: 'pointer', borderBottom: bottomTab === tab.id ? `2px solid ${c.cyan}` : '2px solid transparent', transition: 'all 0.15s' }}
          >{tab.label}</div>
        ))}
      </div>
      <div style={{ flex: 1, overflow: 'auto', padding: 12 }}>
        {bottomTab === 'netlist' && <NetlistTab result={result} />}
        {bottomTab === 'erc' && <ERCTab result={result} />}
        {bottomTab === 'pcb' && <PCBTtab result={result} />}
        {bottomTab === 'bom' && <BOMTab result={result} />}
      </div>
    </div>
  );
}

function NetlistTab({ result }: { result: any }) {
  const nets = result?.netlist || result?.connection_graph || [];
  return (
    <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: 11 }}>
      <thead><tr style={{ borderBottom: `1px solid ${c.border}` }}>
        {['Net', 'From', 'Pin', 'To', 'Pin', 'Type'].map((h) => <th key={h} style={{ padding: '6px 10px', textAlign: 'left', color: c.textDim, fontWeight: 500, fontSize: 10, textTransform: 'uppercase' }}>{h}</th>)}
      </tr></thead>
      <tbody>
        {nets.length === 0 ? (
          <tr><td colSpan={6} style={{ padding: 20, textAlign: 'center', color: c.textDim }}>No netlist data — generate a circuit first</td></tr>
        ) : nets.map((net: any, i: number) => (
          <tr key={i} style={{ borderBottom: `1px solid ${c.border}` }}>
            <td style={{ padding: '6px 10px', fontFamily: FONT_MONO, fontSize: 11, color: c.cyan }}>{net.net_name || net.signal || '—'}</td>
            <td style={{ padding: '6px 10px', fontFamily: FONT_MONO, fontSize: 11, color: c.text2 }}>{net.from_component || net.from || '—'}</td>
            <td style={{ padding: '6px 10px', fontFamily: FONT_MONO, fontSize: 11, color: c.text2 }}>{net.from_pin || '—'}</td>
            <td style={{ padding: '6px 10px', fontFamily: FONT_MONO, fontSize: 11, color: c.text2 }}>{net.to_component || net.to || '—'}</td>
            <td style={{ padding: '6px 10px', fontFamily: FONT_MONO, fontSize: 11, color: c.text2 }}>{net.to_pin || '—'}</td>
            <td style={{ padding: '6px 10px', fontSize: 11, color: c.cyan }}>{net.net_type || net.type || '—'}</td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

function ERCTab({ result }: { result: any }) {
  const issues = result?.erc_issues || [];
  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 6 }}>
      {issues.length === 0 ? (
        <div style={{ display: 'flex', alignItems: 'center', gap: 10, padding: '10px 14px', background: c.card, borderRadius: 8, border: `1px solid ${c.border}`, fontSize: 12 }}>
          <div style={{ width: 20, height: 20, borderRadius: 5, display: 'flex', alignItems: 'center', justifyContent: 'center', fontSize: 11, background: c.greenGlow, color: c.green }}>✓</div>
          <span style={{ color: c.text2 }}>No ERC issues — design is clean</span>
        </div>
      ) : issues.map((item: any, i: number) => {
        const isOk = item.severity !== 'error';
        return (
          <div key={i} style={{ display: 'flex', alignItems: 'center', gap: 10, padding: '6px 10px', background: c.card, borderRadius: 8, border: `1px solid ${c.border}`, fontSize: 12 }}>
            <div style={{ width: 20, height: 20, borderRadius: 5, display: 'flex', alignItems: 'center', justifyContent: 'center', fontSize: 11, background: isOk ? c.greenGlow : c.redGlow, color: isOk ? c.green : c.red }}>{isOk ? '✓' : '✗'}</div>
            <span style={{ color: c.text2 }}>{item.message}</span>
            <span style={{ marginLeft: 'auto', fontSize: 10, padding: '2px 6px', borderRadius: 4, fontWeight: 600, background: isOk ? c.greenGlow : c.redGlow, color: isOk ? c.green : c.red }}>{item.severity.toUpperCase()}</span>
          </div>
        );
      })}
    </div>
  );
}

function PCBTtab({ result }: { result: any }) {
  const pcb = result?.pcb || {};
  const board = pcb.board || {};
  const dr = pcb.design_rules || {};
  if (!result?.components?.length) {
    return <div style={{ padding: 20, textAlign: 'center', color: c.textDim, fontSize: 12 }}>No PCB data — generate a circuit first. Open the 🔲 PCB Layout tab for the full board.</div>;
  }
  const specs: [string, string][] = [
    ['Dimensions', `${board.width_mm || 50} × ${board.height_mm || 50} mm`],
    ['Layers', `${board.layers || (pcb.layer_stackup?.length) || 2}`],
    ['Thickness', `${board.thickness_mm || 1.6} mm`],
    ['Copper', `${board.copper_weight_oz || 1} oz`],
    ['Min trace', `${dr.min_trace_mm || board.min_trace_width_mm || 0.2} mm`],
    ['Min clearance', `${dr.min_clearance_mm || 0.2} mm`],
    ['Ground pour', pcb.ground_pour ? 'Yes' : 'No'],
    ['Via stitching', pcb.via_stitching ? 'Yes' : 'No'],
    ['Components', `${pcb.component_count || result?.components?.length || 0}`],
    ['Difficulty', `${pcb.estimated_difficulty || '—'}`],
  ];
  return (
    <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fill, minmax(150px, 1fr))', gap: 8 }}>
      {specs.map(([k, v]) => (
        <div key={k} style={{ background: c.card, border: `1px solid ${c.border}`, borderRadius: 8, padding: '8px 11px' }}>
          <div style={{ fontSize: 9.5, textTransform: 'uppercase', letterSpacing: 0.5, color: c.textDim }}>{k}</div>
          <div style={{ fontSize: 12.5, fontWeight: 600, color: c.text, marginTop: 2, fontFamily: FONT_MONO, textTransform: 'capitalize' }}>{v}</div>
        </div>
      ))}
    </div>
  );
}

function BOMTab({ result }: { result: any }) {
  const bom = result?.bom || [];
  // Reference designators by category (R1, C1, U1…) — matches schematic/PCB
  const comps: any[] = result?.components || [];
  const refByPart: Record<string, string> = {};
  const cnt: Record<string, number> = {};
  comps.forEach((cp) => {
    const pfx = REF_PREFIX[(cp.category || 'other')] || 'U';
    cnt[pfx] = (cnt[pfx] || 0) + 1;
    const pn = cp.part_number || cp.part;
    if (pn && !(pn in refByPart)) refByPart[pn] = `${pfx}${cnt[pfx]}`;
  });
  const bomCnt: Record<string, number> = {};
  const refFor = (item: any, i: number) => {
    const pn = item.part_number;
    if (pn && refByPart[pn]) return refByPart[pn];
    const cat = item.category || 'other';
    const pfx = REF_PREFIX[cat] || 'U';
    bomCnt[pfx] = (bomCnt[pfx] || 0) + 1;
    return `${pfx}${bomCnt[pfx]}`;
  };
  return (
    <div>
      <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: 11 }}>
        <thead><tr style={{ borderBottom: `1px solid ${c.border}` }}>
          {['Ref', 'Part', 'Role', 'Qty', 'Priority'].map((h) => <th key={h} style={{ padding: '6px 8px', textAlign: 'left', color: c.textDim, fontWeight: 500, fontSize: 10, textTransform: 'uppercase' }}>{h}</th>)}
        </tr></thead>
        <tbody>
          {bom.length === 0 ? (
            <tr><td colSpan={5} style={{ padding: 20, textAlign: 'center', color: c.textDim }}>No BOM data — generate a circuit first</td></tr>
          ) : bom.map((item: any, i: number) => (
            <tr key={i} style={{ borderBottom: `1px solid ${c.border}` }}>
              <td style={{ padding: '6px 8px', fontFamily: FONT_MONO, fontSize: 11, color: c.cyan }}>{refFor(item, i)}</td>
              <td style={{ padding: '6px 8px', fontFamily: FONT_MONO, fontSize: 11, color: c.text2 }}>{item.part_number || '—'}</td>
              <td style={{ padding: '6px 8px', fontSize: 11, color: c.text2 }}>{item.role || '—'}</td>
              <td style={{ padding: '6px 8px', fontSize: 11, color: c.text2 }}>{item.quantity ?? '—'}</td>
              <td style={{ padding: '6px 8px', fontSize: 11, color: item.priority === 'critical' ? c.red : item.priority === 'high' ? c.orange : c.textDim }}>{item.priority || '—'}</td>
            </tr>
          ))}
        </tbody>
      </table>
      {bom.length > 0 && (
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', padding: '8px 12px', background: c.card, borderRadius: 8, marginTop: 8, fontSize: 12 }}>
          <span style={{ color: c.textMuted }}>{bom.length} line items</span>
          <span style={{ fontSize: 16, fontWeight: 700, color: c.green }}>{bom.length} parts</span>
        </div>
      )}
    </div>
  );
}
