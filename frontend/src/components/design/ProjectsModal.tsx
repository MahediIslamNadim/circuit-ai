import { useState, useEffect, useCallback } from 'react';
import { c, FONT_SANS, FONT_MONO } from '../../theme';

const API_URL = process.env.NEXT_PUBLIC_API_URL || 'http://localhost:8000';

interface Props {
  open: boolean;
  onClose: () => void;
  onLoad: (result: any) => void;
  showToast: (msg: string, kind?: 'info' | 'ok' | 'err') => void;
}

const parse = (s: any, fallback: any) => {
  try { return typeof s === 'string' ? JSON.parse(s) : (s ?? fallback); } catch { return fallback; }
};

export default function ProjectsModal({ open, onClose, onLoad, showToast }: Props) {
  const [projects, setProjects] = useState<any[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');

  const load = useCallback(async () => {
    setLoading(true); setError('');
    try {
      const r = await fetch(`${API_URL}/api/v2/projects?limit=50&sort=created_at&order=desc`);
      const d = await r.json();
      setProjects(d.projects || []);
    } catch { setError('Could not load projects — is the backend running?'); }
    finally { setLoading(false); }
  }, []);

  useEffect(() => { if (open) load(); }, [open, load]);

  const openProject = useCallback(async (id: number, name: string) => {
    try {
      const r = await fetch(`${API_URL}/api/v2/projects/${id}`);
      if (!r.ok) throw new Error();
      const d = await r.json();
      const ld = d.latest_design || {};
      const cj = parse(ld.circuit_json, {});
      const sys = parse(ld.system_architecture, {});
      let components = (cj.components || []).map((x: any) => ({
        part_number: x.part || x.part_number || x.ref,
        category: x.category || 'other',
        role: x.description || x.role || '',
        quantity: 1,
      })).filter((x: any) => x.part_number);
      if (components.length === 0 && Array.isArray(d.bom)) {
        components = d.bom.map((b: any) => ({ part_number: b.part_number, category: 'other', role: b.role || '', quantity: b.quantity || 1 }));
      }
      const result = {
        success: true,
        title: (d.project && d.project.name) || name,
        project_id: id,
        components,
        connection_graph: parse(ld.connection_graph, []),
        netlist: d.netlist || parse(ld.netlist, []),
        schematic: parse(ld.schematic_json, {}),
        bom: d.bom || [],
        erc_issues: d.erc_issues || [],
        firmware: d.firmware || {},
        intent: { mcu: sys.mcu || 'generic', domain: sys.domain || 'general' },
        pcb: {},
      };
      onLoad(result);
      onClose();
    } catch { showToast('Could not open project', 'err'); }
  }, [onLoad, onClose, showToast]);

  const del = useCallback(async (id: number, e: React.MouseEvent) => {
    e.stopPropagation();
    if (typeof window !== 'undefined' && !window.confirm('Delete this project permanently?')) return;
    try {
      const r = await fetch(`${API_URL}/api/v2/projects/${id}`, { method: 'DELETE' });
      if (!r.ok) throw new Error();
      setProjects((p) => p.filter((x) => x.id !== id));
      showToast('Project deleted', 'ok');
    } catch { showToast('Delete failed', 'err'); }
  }, [showToast]);

  if (!open) return null;

  return (
    <>
      <div onClick={onClose} style={{ position: 'fixed', inset: 0, background: 'rgba(0,0,0,0.6)', zIndex: 120 }} />
      <div style={{ position: 'fixed', top: '50%', left: '50%', transform: 'translate(-50%,-50%)', width: 560, maxWidth: '94vw', maxHeight: '80vh', background: c.bg2, border: `1px solid ${c.border}`, borderRadius: 14, boxShadow: '0 20px 60px rgba(0,0,0,0.6)', zIndex: 121, display: 'flex', flexDirection: 'column', fontFamily: FONT_SANS, color: c.text }}>
        <div style={{ padding: '16px 20px', borderBottom: `1px solid ${c.border}`, display: 'flex', alignItems: 'center', gap: 10 }}>
          <span style={{ fontSize: 16 }}>📁</span>
          <div style={{ flex: 1 }}>
            <div style={{ fontSize: 14, fontWeight: 700 }}>My Projects</div>
            <div style={{ fontSize: 11, color: c.textDim }}>Open or delete a saved design</div>
          </div>
          <button onClick={load} style={{ background: c.card2, border: `1px solid ${c.border}`, borderRadius: 6, color: c.textMuted, fontSize: 11, padding: '4px 10px', cursor: 'pointer' }}>↻ Refresh</button>
          <button onClick={onClose} style={{ background: 'transparent', border: 'none', color: c.textMuted, fontSize: 20, cursor: 'pointer', lineHeight: 1 }}>×</button>
        </div>

        <div style={{ flex: 1, overflowY: 'auto', padding: 16 }}>
          {loading && <div style={{ textAlign: 'center', padding: 40, color: c.textMuted, fontSize: 12 }}>Loading projects…</div>}
          {!loading && error && <div style={{ background: c.redGlow, border: `1px solid ${c.red}`, borderRadius: 8, padding: '12px 14px', fontSize: 12.5, color: c.red }}>⚠ {error}</div>}
          {!loading && !error && projects.length === 0 && (
            <div style={{ textAlign: 'center', padding: 50, color: c.textDim }}>
              <div style={{ fontSize: 40, marginBottom: 12 }}>🗂️</div>
              <div style={{ fontSize: 13 }}>No saved projects yet.<br />Generate a circuit and it'll be saved here.</div>
            </div>
          )}
          {!loading && !error && projects.map((p) => (
            <div key={p.id} onClick={() => openProject(p.id, p.name)}
              style={{ display: 'flex', alignItems: 'center', gap: 12, padding: '11px 13px', marginBottom: 7, background: c.card, border: `1px solid ${c.border}`, borderRadius: 10, cursor: 'pointer' }}
              onMouseEnter={(e) => (e.currentTarget.style.borderColor = c.cyan)}
              onMouseLeave={(e) => (e.currentTarget.style.borderColor = c.border)}>
              <div style={{ width: 34, height: 34, borderRadius: 8, background: c.bg3, display: 'flex', alignItems: 'center', justifyContent: 'center', fontSize: 15, flexShrink: 0 }}>🔧</div>
              <div style={{ flex: 1, minWidth: 0 }}>
                <div style={{ fontSize: 12.5, fontWeight: 600, color: c.text, whiteSpace: 'nowrap', overflow: 'hidden', textOverflow: 'ellipsis' }}>{p.name}</div>
                <div style={{ fontSize: 10.5, color: c.textDim, fontFamily: FONT_MONO, marginTop: 2 }}>
                  {p.mcu && p.mcu !== 'unknown' ? `${p.mcu} · ` : ''}{p.category ? `${p.category} · ` : ''}{(p.created_at || '').toString().slice(0, 16).replace('T', ' ')}
                </div>
              </div>
              <button onClick={(e) => del(p.id, e)} title="Delete"
                style={{ background: 'transparent', border: `1px solid ${c.border}`, borderRadius: 6, color: c.textDim, fontSize: 12, padding: '4px 9px', cursor: 'pointer' }}
                onMouseEnter={(e) => { e.currentTarget.style.color = c.red; e.currentTarget.style.borderColor = c.red; }}
                onMouseLeave={(e) => { e.currentTarget.style.color = c.textDim; e.currentTarget.style.borderColor = c.border; }}>🗑</button>
            </div>
          ))}
        </div>
      </div>
    </>
  );
}
