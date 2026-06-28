import React from 'react';
import { c, FONT_MONO, FONT_SANS } from '../../theme';

interface StatusBarProps {
  result: any;
  loading: boolean;
  error: string;
  activeTab: string;
  cursor?: { x: number; y: number; unit: string } | null;
}

function StatusBarInner({ result, loading, error, activeTab, cursor }: StatusBarProps) {
  const formatTime = (t: number) => {
    if (t < 60) return `${t.toFixed(1)}s`;
    const m = Math.floor(t / 60);
    const s = Math.round(t % 60);
    return `${m}m ${s}s`;
  };
  const state = loading ? { label: 'Generating\u2026', color: c.cyan }
    : error ? { label: 'Error', color: c.red }
    : result ? { label: 'Ready', color: c.green }
    : { label: 'Idle', color: c.textDim };

  const comps = result?.components?.length ?? 0;
  const nets = (result?.connection_graph?.length ?? result?.netlist?.length) ?? 0;
  const ercCount = result?.erc_issues?.length ?? 0;
  const ercErrors = (result?.erc_issues || []).filter((i: any) => i.severity === 'error').length;
  const board = result?.pcb?.board;
  const time = result?.generation_time;

  const Item = ({ icon, children, color }: { icon?: string; children: React.ReactNode; color?: string }) => (
    <span style={{ display: 'inline-flex', alignItems: 'center', gap: 5, fontSize: 11, color: color || c.textMuted, fontFamily: FONT_MONO }}>
      {icon && <span>{icon}</span>}{children}
    </span>
  );

  const unit = cursor?.unit || (activeTab === 'pcb' ? 'mm' : 'px');
  const fx = cursor ? cursor.x.toFixed(unit === 'mm' ? 2 : 0) : '\u2014';
  const fy = cursor ? cursor.y.toFixed(unit === 'mm' ? 2 : 0) : '\u2014';
  const grid = activeTab === 'pcb' ? '0.5 mm' : '20 px';

  const Kbd = ({ children }: { children: React.ReactNode }) => (
    <kbd style={{
      background: 'linear-gradient(180deg, rgba(20,28,44,0.9) 0%, rgba(13,18,32,0.9) 100%)',
      border: `1px solid ${c.border2}`,
      borderBottom: `1px solid ${c.border}`,
      borderRadius: 4,
      padding: '1px 5px',
      fontSize: 9,
      fontWeight: 700,
      fontFamily: FONT_MONO,
      color: c.textMuted,
      minWidth: 18,
      textAlign: 'center',
      display: 'inline-block',
      boxShadow: '0 1px 2px rgba(0,0,0,0.3)',
    }}>{children}</kbd>
  );

  return (
    <>
    <style dangerouslySetInnerHTML={{ __html: '@keyframes pulse { 0%, 100% { opacity: 1; } 50% { opacity: 0.4; } }' }} />
    <div style={{
      height: 26, flexShrink: 0, display: 'flex', alignItems: 'center', gap: 14,
      padding: '0 14px', background: c.bg3, borderTop: `1px solid ${c.border}`,
      fontSize: 11, fontFamily: FONT_SANS,
    }}>
      <span style={{ display: 'inline-flex', alignItems: 'center', gap: 6, color: state.color, fontWeight: 600 }}>
        <span style={{
          width: 7, height: 7, borderRadius: '50%', background: state.color,
          boxShadow: `0 0 6px ${state.color}`,
          animation: loading ? 'pulse 1.2s ease-in-out infinite' : 'none',
        }} />
        {state.label}
      </span>

      <div style={{ width: 1, height: 12, background: c.border }} />

      <Item icon="\u271B">
        <span style={{ color: c.text2 }}>X</span> {fx}&nbsp;&nbsp;
        <span style={{ color: c.text2 }}>Y</span> {fy} {unit}
      </Item>
      <Item>grid {grid}</Item>

      <div style={{ width: 1, height: 12, background: c.border }} />

      <Item icon="\uD83D\uDD27">{comps} parts</Item>
      <Item icon="\uD83D\uDD17">{nets} nets</Item>
      <Item icon={ercErrors ? '\u26D4' : '\u2705'} color={ercErrors ? c.red : ercCount ? c.orange : c.textMuted}>
        {ercCount} ERC{ercErrors ? ` (${ercErrors} err)` : ''}
      </Item>
      {board && <Item icon="\uD83D\uDD32">{board.layers}L · {board.width_mm}\u00D7{board.height_mm}mm</Item>}

      <div style={{ marginLeft: 'auto', display: 'flex', alignItems: 'center', gap: 14 }}>
        {time != null && <Item icon="\u23F1">{formatTime(time)}</Item>}

        <div style={{ display: 'inline-flex', alignItems: 'center', gap: 3, fontSize: 10, color: c.textDim }}>
          <Kbd>Esc</Kbd> schematic
          <Kbd>W</Kbd> pcb
          <Kbd>E</Kbd> wiring
          <Kbd>M</Kbd> sim
          <Kbd>F</Kbd> firmware
          <Kbd>H</Kbd> hil
          <Kbd>J</Kbd> json
          <Kbd>B</Kbd> bom
        </div>

        <div style={{ width: 1, height: 12, background: c.border }} />

        <Item color={c.text2}><span style={{ textTransform: 'capitalize' }}>{activeTab}</span></Item>
        <Item color={c.textDim}>Circuit AI v2.1</Item>
      </div>
    </div>
    </>
  );
}

const StatusBar = React.memo(StatusBarInner);
export default StatusBar;