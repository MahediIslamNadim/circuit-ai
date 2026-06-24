// Circuit AI — KiCad-style hierarchy / objects tree built from the editable doc.
// Click a part to select + centre it on the active canvas (via onSelectRef).

import React, { useMemo, useState } from 'react';
import { c, FONT_MONO, FONT_SANS } from '../../theme';
import { getCatColor } from '../../pages/design';
import { SchDoc } from './doc';

interface DesignTreeProps {
  doc: SchDoc;
  activeTab: string;
  selectedId: string | null;
  onSelectRef: (id: string) => void;
}

export default function DesignTree({ doc, activeTab, selectedId, onSelectRef }: DesignTreeProps) {
  const [collapsed, setCollapsed] = useState<Record<string, boolean>>({});
  const isPcb = activeTab === 'pcb';

  const groups = useMemo(() => {
    const m: Record<string, typeof doc.instances> = {};
    doc.instances.forEach((i) => { (m[i.category] ||= []).push(i); });
    return Object.entries(m).sort((a, b) => a[0].localeCompare(b[0]));
  }, [doc.instances]);

  const nets = useMemo(() => {
    const s = new Set<string>();
    doc.wires.forEach((w) => s.add(w.net));
    return Array.from(s).sort();
  }, [doc.wires]);

  const toggle = (k: string) => setCollapsed((c) => ({ ...c, [k]: !c[k] }));

  const SectionTitle = ({ children }: { children: React.ReactNode }) => (
    <div style={{ fontSize: 9.5, fontWeight: 700, textTransform: 'uppercase', letterSpacing: 0.6, color: c.textDim, padding: '8px 10px 4px' }}>{children}</div>
  );

  if (doc.instances.length === 0) {
    return <div style={{ padding: 14, fontSize: 11, color: c.textDim, fontFamily: FONT_SANS }}>No design yet — generate or add a part.</div>;
  }

  return (
    <div style={{ flex: 1, overflow: 'auto', fontFamily: FONT_SANS }}>
      <SectionTitle>{isPcb ? 'Board · Parts' : 'Schematic Hierarchy'} ({doc.instances.length})</SectionTitle>
      {groups.map(([cat, items]) => {
        const open = !collapsed[cat];
        const col = getCatColor(cat);
        return (
          <div key={cat}>
            <div onClick={() => toggle(cat)} style={{ display: 'flex', alignItems: 'center', gap: 6, padding: '4px 10px', cursor: 'pointer', fontSize: 11, color: c.text2 }}>
              <span style={{ color: c.textDim, width: 8, fontSize: 9 }}>{open ? '▾' : '▸'}</span>
              <span style={{ width: 8, height: 8, borderRadius: 2, background: col, flexShrink: 0 }} />
              <span style={{ textTransform: 'capitalize', fontWeight: 600 }}>{cat}</span>
              <span style={{ marginLeft: 'auto', fontSize: 10, color: c.textDim }}>{items.length}</span>
            </div>
            {open && items.map((it) => {
              const sel = it.id === selectedId;
              return (
                <div key={it.id} onClick={() => onSelectRef(it.id)}
                  style={{ display: 'flex', alignItems: 'center', gap: 8, padding: '3px 10px 3px 28px', cursor: 'pointer', fontSize: 11, color: sel ? c.cyan : c.textMuted, background: sel ? c.cyanGlow : 'transparent' }}>
                  <span style={{ fontFamily: FONT_MONO, fontWeight: 700, color: sel ? c.cyan : col, minWidth: 26 }}>{it.ref}</span>
                  <span style={{ flex: 1, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>{it.partNumber}</span>
                </div>
              );
            })}
          </div>
        );
      })}

      {nets.length > 0 && (
        <>
          <SectionTitle>Nets ({nets.length})</SectionTitle>
          <div style={{ paddingBottom: 8 }}>
            {nets.map((n) => (
              <div key={n} style={{ display: 'flex', alignItems: 'center', gap: 8, padding: '2px 10px 2px 18px', fontSize: 10.5, color: c.textMuted, fontFamily: FONT_MONO }}>
                <span style={{ width: 10, height: 2, borderRadius: 2, background: c.cyan, opacity: 0.7 }} />{n}
              </div>
            ))}
          </div>
        </>
      )}
    </div>
  );
}
