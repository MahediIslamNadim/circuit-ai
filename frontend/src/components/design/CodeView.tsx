import React, { useState } from 'react';
import { c, FONT_MONO } from '../../theme';

interface CodeViewProps {
  code: string;
  language: string;
  filename: string;
  meta?: { label: string; value: string }[];
  emptyHint?: string;
}

export default function CodeView({ code, language, filename, meta = [], emptyHint }: CodeViewProps) {
  const [copied, setCopied] = useState(false);
  const isEmpty = !code || !code.trim();

  const copy = async () => {
    try {
      await navigator.clipboard.writeText(code);
      setCopied(true);
      setTimeout(() => setCopied(false), 1500);
    } catch { /* clipboard may be blocked */ }
  };

  const download = () => {
    const blob = new Blob([code], { type: 'text/plain' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url; a.download = filename;
    a.click();
    URL.revokeObjectURL(url);
  };

  const lines = code ? code.split('\n') : [];

  return (
    <div style={{ height: '100%', display: 'flex', flexDirection: 'column', background: c.bg }}>
      {/* Toolbar */}
      <div style={{ display: 'flex', alignItems: 'center', gap: 10, padding: '8px 14px', borderBottom: `1px solid ${c.border}`, background: c.bg2, flexShrink: 0 }}>
        <span style={{ fontFamily: FONT_MONO, fontSize: 11.5, color: c.text2 }}>{filename}</span>
        <span style={{ fontSize: 9.5, fontWeight: 700, textTransform: 'uppercase', letterSpacing: 0.5, color: c.cyan, background: c.cyanGlow, border: `1px solid ${c.cyan}33`, borderRadius: 5, padding: '2px 7px' }}>{language}</span>
        {meta.map((m) => (
          <span key={m.label} style={{ fontSize: 10.5, color: c.textDim }}>{m.label}: <span style={{ color: c.text2 }}>{m.value}</span></span>
        ))}
        <div style={{ marginLeft: 'auto', display: 'flex', gap: 6 }}>
          <button onClick={copy} disabled={isEmpty}
            style={{ padding: '5px 12px', background: c.card2, border: `1px solid ${c.border}`, borderRadius: 6, color: copied ? c.green : c.text2, fontSize: 11, fontWeight: 500, cursor: isEmpty ? 'default' : 'pointer', opacity: isEmpty ? 0.5 : 1 }}>
            {copied ? '✓ Copied' : '⧉ Copy'}
          </button>
          <button onClick={download} disabled={isEmpty}
            style={{ padding: '5px 12px', background: c.card2, border: `1px solid ${c.border}`, borderRadius: 6, color: c.text2, fontSize: 11, fontWeight: 500, cursor: isEmpty ? 'default' : 'pointer', opacity: isEmpty ? 0.5 : 1 }}>
            ↓ Download
          </button>
        </div>
      </div>

      {/* Body */}
      <div style={{ flex: 1, overflow: 'auto' }}>
        {isEmpty ? (
          <div style={{ display: 'flex', flexDirection: 'column', alignItems: 'center', justifyContent: 'center', height: '100%', color: c.textDim, gap: 10 }}>
            <div style={{ fontSize: 36, opacity: 0.3 }}>{language === 'json' ? '{ }' : '</>'}</div>
            <div style={{ fontSize: 13 }}>{emptyHint || 'Nothing to show yet — generate a circuit first.'}</div>
          </div>
        ) : (
          <div style={{ display: 'flex', fontFamily: FONT_MONO, fontSize: 12, lineHeight: 1.6 }}>
            <div style={{ flexShrink: 0, padding: '14px 10px 14px 16px', textAlign: 'right', color: c.textDim, userSelect: 'none', background: c.bg2, borderRight: `1px solid ${c.border}` }}>
              {lines.map((_, i) => <div key={i}>{i + 1}</div>)}
            </div>
            <pre style={{ flex: 1, margin: 0, padding: '14px 16px', color: c.text2, whiteSpace: 'pre', overflowX: 'auto' }}>{code}</pre>
          </div>
        )}
      </div>
    </div>
  );
}
