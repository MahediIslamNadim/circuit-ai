import { useState, useCallback } from 'react';
import { c, FONT_SANS, FONT_MONO } from '../../theme';

const API_URL = process.env.NEXT_PUBLIC_API_URL || 'http://localhost:8000';

interface Props {
  open: boolean;
  onClose: () => void;
  projectId?: string;
  title?: string;
  showToast: (msg: string, kind?: 'info' | 'ok' | 'err') => void;
}

type FabHouse = 'jlcpcb' | 'pcbway';

const FORMATS = [
  { id: 'kicad', icon: '🔧', label: 'KiCad Netlist', desc: 'EDA exchange format — open in KiCad, Altium, or any ECAD tool' },
  { id: 'schematic_svg', icon: '🖼️', label: 'Schematic SVG', desc: 'Vector schematic — paste into documents or share online' },
  { id: 'bom_csv', icon: '📊', label: 'BOM CSV', desc: 'Bill of Materials — component list with quantities and part numbers' },
  { id: 'gerber_zip', icon: '🏭', label: 'Gerber + Drill ZIP', desc: 'PCB manufacturing files — send directly to JLCPCB, PCBWay, etc.' },
  { id: 'schematic_pdf', icon: '📄', label: 'Schematic PDF', desc: 'Print-quality PDF of the schematic diagram' },
];

export default function ExportDialog({ open, onClose, projectId, title, showToast }: Props) {
  const [busy, setBusy] = useState<string | null>(null);
  const [shareUrl, setShareUrl] = useState('');
  const [fabHouse, setFabHouse] = useState<FabHouse>('jlcpcb');
  const [showCost, setShowCost] = useState(false);
  const [costData, setCostData] = useState<any>(null);
  const [costLoading, setCostLoading] = useState(false);

  const doExport = useCallback(async (format: string, label: string) => {
    if (!projectId) { showToast('Generate a circuit first', 'err'); return; }
    setBusy(format);
    try {
      let url = `${API_URL}/api/v2/export/${format}?project_id=${projectId}`;
      // Add fab house param for manufacturing endpoints
      if (['cpl', 'assembly_bom', 'manufacturing_zip'].includes(format)) {
        url += `&fmt=${fabHouse}`;
      }
      const res = await fetch(url);
      if (!res.ok) throw new Error(await res.text().catch(() => 'Export failed'));

      const isZip = format === 'gerber_zip' || format === 'manufacturing_zip';
      if (isZip) {
        const blob = await res.blob();
        const a = document.createElement('a');
        a.href = URL.createObjectURL(blob);
        const suffix = format === 'manufacturing_zip' ? `_manufacturing_${fabHouse}` : '_gerber';
        a.download = `${title || 'circuit'}${suffix}.zip`;
        a.click();
        URL.revokeObjectURL(a.href);
      } else {
        const text = await res.text();
        const blob = new Blob([text], { type: 'text/plain' });
        const a = document.createElement('a');
        a.href = URL.createObjectURL(blob);
        const ext = format === 'bom_csv' || format === 'cpl' || format === 'assembly_bom' ? 'csv' : format === 'kicad' ? 'xml' : 'svg';
        a.download = `${title || 'circuit'}.${ext}`;
        a.click();
        URL.revokeObjectURL(a.href);
      }
      showToast(`${label} downloaded`, 'ok');
    } catch (err: any) {
      showToast(err?.message || 'Export failed', 'err');
    } finally {
      setBusy(null);
    }
  }, [projectId, title, showToast, fabHouse]);

  const fetchCost = useCallback(async () => {
    if (!projectId) { showToast('Generate a circuit first', 'err'); return; }
    setCostLoading(true);
    try {
      const res = await fetch(`${API_URL}/api/v2/export/bom_cost?project_id=${projectId}`);
      if (!res.ok) throw new Error('Failed to fetch cost');
      const data = await res.json();
      setCostData(data);
      setShowCost(true);
    } catch (err: any) {
      showToast(err?.message || 'Failed to load cost estimate', 'err');
    } finally {
      setCostLoading(false);
    }
  }, [projectId, showToast]);

  const copyShareLink = useCallback(() => {
    if (!projectId) { showToast('Generate a circuit first', 'err'); return; }
    const url = `${window.location.origin}/design?project=${projectId}`;
    navigator.clipboard.writeText(url).then(
      () => { showToast('Share link copied!', 'ok'); setShareUrl(url); },
      () => { showToast('Could not copy link', 'err'); },
    );
  }, [projectId, showToast]);

  if (!open) return null;

  const MANUFACTURING_FORMATS = [
    { id: 'cpl', icon: '🤖', label: 'Pick & Place', desc: 'Component placement file for automated assembly machines' },
    { id: 'assembly_bom', icon: '🔩', label: 'Assembly BOM', desc: 'BOM matched to fab-house part numbers (LCSC #, etc.)' },
    { id: 'manufacturing_zip', icon: '📦', label: 'Full Manufacturing ZIP', desc: 'Gerbers + Drill + CPL + Assy BOM + Cost + README — all in one' },
  ];

  return (
    <>
      <div onClick={onClose} style={{ position: 'fixed', inset: 0, background: 'rgba(0,0,0,0.6)', zIndex: 120 }} />
      <div style={{ position: 'fixed', top: '50%', left: '50%', transform: 'translate(-50%,-50%)', width: 580, maxWidth: '94vw', maxHeight: '85vh', background: c.bg2, border: `1px solid ${c.border}`, borderRadius: 14, boxShadow: '0 20px 60px rgba(0,0,0,0.6)', zIndex: 121, display: 'flex', flexDirection: 'column', fontFamily: FONT_SANS, color: c.text }}>
        {/* Header */}
        <div style={{ padding: '16px 20px', borderBottom: `1px solid ${c.border}`, display: 'flex', alignItems: 'center', gap: 10 }}>
          <span style={{ fontSize: 16 }}>📦</span>
          <div style={{ flex: 1 }}>
            <div style={{ fontSize: 14, fontWeight: 700 }}>Export / Share</div>
            <div style={{ fontSize: 11, color: c.textDim }}>Download your design in various formats</div>
          </div>
          <button onClick={onClose} style={{ background: 'transparent', border: 'none', color: c.textMuted, fontSize: 20, cursor: 'pointer', lineHeight: 1 }}>×</button>
        </div>

        {/* Content */}
        <div style={{ flex: 1, overflowY: 'auto', padding: 16 }}>

          {/* Standard formats */}
          {FORMATS.map((fmt) => {
            const isBusy = busy === fmt.id;
            return (
              <div key={fmt.id}
                style={{ display: 'flex', alignItems: 'center', gap: 12, padding: '12px 14px', marginBottom: 8, background: c.card, border: `1px solid ${c.border}`, borderRadius: 10 }}>
                <div style={{ fontSize: 18, flexShrink: 0 }}>{fmt.icon}</div>
                <div style={{ flex: 1, minWidth: 0 }}>
                  <div style={{ fontSize: 12.5, fontWeight: 600, color: c.text }}>{fmt.label}</div>
                  <div style={{ fontSize: 10.5, color: c.textDim, marginTop: 2 }}>{fmt.desc}</div>
                </div>
                <button onClick={() => doExport(fmt.id, fmt.label)} disabled={isBusy}
                  style={{ flexShrink: 0, padding: '6px 14px', background: isBusy ? c.card2 : c.cyanGlow, border: `1px solid ${isBusy ? c.border : c.cyan + '55'}`, borderRadius: 6, color: isBusy ? c.textDim : c.cyan, fontSize: 11, cursor: isBusy ? 'default' : 'pointer', fontWeight: 600, whiteSpace: 'nowrap', minWidth: 70 }}>
                  {isBusy ? '⏳' : '⬇ Download'}
                </button>
              </div>
            );
          })}

          {/* Manufacturing Section */}
          <div style={{ marginTop: 20, marginBottom: 8, display: 'flex', alignItems: 'center', gap: 8 }}>
            <span style={{ fontSize: 13, fontWeight: 700, color: c.text }}>🏭 Manufacturing</span>
            <div style={{ flex: 1, height: 1, background: c.border }} />
          </div>

          {/* Fab house selector */}
          <div style={{ display: 'flex', gap: 8, marginBottom: 12 }}>
            {(['jlcpcb', 'pcbway'] as FabHouse[]).map((fh) => (
              <button key={fh} onClick={() => setFabHouse(fh)}
                style={{ flex: 1, padding: '8px 12px', background: fabHouse === fh ? c.cyanGlow : c.card2, border: `1px solid ${fabHouse === fh ? c.cyan + '55' : c.border}`, borderRadius: 8, color: fabHouse === fh ? c.cyan : c.textMuted, fontSize: 11, fontWeight: fabHouse === fh ? 700 : 500, cursor: 'pointer' }}>
                {fh === 'jlcpcb' ? 'JLCPCB' : 'PCBWay'}
              </button>
            ))}
          </div>

          {/* BOM Cost Estimate button */}
          <div style={{ display: 'flex', gap: 8, marginBottom: 12 }}>
            <button onClick={fetchCost} disabled={costLoading}
              style={{ flex: 1, padding: '8px 12px', background: costLoading ? c.card2 : c.card, border: `1px solid ${c.border}`, borderRadius: 8, color: c.textMuted, fontSize: 11, cursor: costLoading ? 'default' : 'pointer', fontWeight: 500 }}>
              {costLoading ? '⏳ Loading...' : '💰 View BOM Cost Estimate'}
            </button>
          </div>

          {/* Cost estimate panel */}
          {showCost && costData && (
            <div style={{ marginBottom: 12, padding: '12px 14px', background: c.card2, border: `1px solid ${c.border}`, borderRadius: 10 }}>
              <div style={{ fontSize: 12, fontWeight: 700, color: c.text, marginBottom: 8 }}>BOM Cost Estimate</div>
              <div style={{ display: 'grid', gridTemplateColumns: '1fr auto auto', gap: '4px 12px', fontSize: 10.5 }}>
                <div style={{ color: c.textDim }}>Component cost:</div>
                <div style={{ color: c.text, fontWeight: 600, textAlign: 'right' }}>${costData.total_cost}</div>
                <div />
                <div style={{ color: c.textDim }}>Assembly (~$2 + $0.50/part):</div>
                <div style={{ color: c.text, fontWeight: 600, textAlign: 'right' }}>${costData.estimated_assembly_cost}</div>
                <div />
                <div style={{ borderTop: `1px solid ${c.border}`, paddingTop: 4, color: c.text, fontWeight: 700 }}>Estimated total:</div>
                <div style={{ borderTop: `1px solid ${c.border}`, paddingTop: 4, color: c.cyan, fontWeight: 700, textAlign: 'right' }}>${costData.estimated_total}</div>
                <div />
              </div>
              {costData.breakdown && costData.breakdown.length > 0 && (
                <button onClick={() => { navigator.clipboard.writeText(JSON.stringify(costData.breakdown, null, 2)); showToast('Breakdown copied!', 'ok'); }}
                  style={{ marginTop: 8, padding: '4px 10px', background: 'transparent', border: `1px solid ${c.border}`, borderRadius: 4, color: c.textMuted, fontSize: 9.5, cursor: 'pointer' }}>
                  📋 Copy breakdown JSON
                </button>
              )}
            </div>
          )}

          {/* Manufacturing format buttons */}
          {MANUFACTURING_FORMATS.map((fmt) => {
            const isBusy = busy === fmt.id;
            return (
              <div key={fmt.id}
                style={{ display: 'flex', alignItems: 'center', gap: 12, padding: '12px 14px', marginBottom: 8, background: c.card, border: `1px solid ${c.border}`, borderRadius: 10 }}>
                <div style={{ fontSize: 18, flexShrink: 0 }}>{fmt.icon}</div>
                <div style={{ flex: 1, minWidth: 0 }}>
                  <div style={{ fontSize: 12.5, fontWeight: 600, color: c.text }}>{fmt.label}</div>
                  <div style={{ fontSize: 10.5, color: c.textDim, marginTop: 2 }}>{fmt.desc}</div>
                </div>
                <button onClick={() => doExport(fmt.id, fmt.label)} disabled={isBusy}
                  style={{ flexShrink: 0, padding: '6px 14px', background: isBusy ? c.card2 : c.cyanGlow, border: `1px solid ${isBusy ? c.border : c.cyan + '55'}`, borderRadius: 6, color: isBusy ? c.textDim : c.cyan, fontSize: 11, cursor: isBusy ? 'default' : 'pointer', fontWeight: 600, whiteSpace: 'nowrap', minWidth: 70 }}>
                  {isBusy ? '⏳' : '⬇ Download'}
                </button>
              </div>
            );
          })}
        </div>

        {/* Share section */}
        <div style={{ padding: '14px 20px', borderTop: `1px solid ${c.border}`, display: 'flex', alignItems: 'center', gap: 10 }}>
          <span style={{ fontSize: 14 }}>🔗</span>
          <div style={{ flex: 1, minWidth: 0 }}>
            <div style={{ fontSize: 11, fontWeight: 600, color: c.text }}>Share this design</div>
            {shareUrl && (
              <div style={{ fontSize: 9.5, color: c.textDim, fontFamily: FONT_MONO, marginTop: 2, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>{shareUrl}</div>
            )}
          </div>
          <button onClick={copyShareLink} title="Copy share link to clipboard"
            style={{ padding: '6px 14px', background: c.card2, border: `1px solid ${c.border}`, borderRadius: 6, color: c.textMuted, fontSize: 11, cursor: 'pointer', fontWeight: 600, whiteSpace: 'nowrap' }}>
            📋 Copy Link
          </button>
        </div>
      </div>
    </>
  );
}
