import { useState, useCallback, useEffect, useRef } from 'react';
import { c, FONT_SANS, FONT_MONO } from '../../theme';

const API_URL = process.env.NEXT_PUBLIC_API_URL || 'http://localhost:8000';

export interface CopilotSuggestion {
  id: string;
  category: string;
  severity: string;
  title: string;
  description: string;
  component?: string;
  component_part?: string;
  fix_type?: string;
  fix_data?: any;
  rule_id: string;
}

export interface CopilotFixAction {
  issue_id: string;
  issue_message: string;
  action_type: string;
  label: string;
  description: string;
  auto_fixable: boolean;
  confidence: number;
  add_component?: any;
  change_value?: any;
  swap_part?: any;
  add_wire?: any;
  remove_wire?: any;
}

export interface SubstituteOption {
  original_part: string;
  substitute_part: string;
  manufacturer: string;
  package: string;
  price_estimate: number;
  confidence: number;
  reason: string;
  pin_compatible: boolean;
  requires_pcb_change: boolean;
}

interface Props {
  components: any[];
  connections: any[];
  ercIssues: any[];
  onApplyFix: (fix: CopilotFixAction) => void;
  onSelectRef?: (ref: string) => void;
  onSubstitute?: (oldPart: string, newPart: string) => void;
}

const SEV_ICON: Record<string, string> = { critical: '🔴', warning: '🟡', info: '🔵' };
const SEV_ORDER = { critical: 0, warning: 1, info: 2 };

export default function CopilotPanel({ components, connections, ercIssues, onApplyFix, onSelectRef, onSubstitute }: Props) {
  const [tab, setTab] = useState<'suggestions' | 'erc-fixes' | 'substitution'>('suggestions');
  const [suggestions, setSuggestions] = useState<CopilotSuggestion[]>([]);
  const [fixes, setFixes] = useState<CopilotFixAction[]>([]);
  const [substitutes, setSubstitutes] = useState<SubstituteOption[]>([]);
  const [loading, setLoading] = useState<string | null>(null);
  const [subPart, setSubPart] = useState('');
  const [liveMode, setLiveMode] = useState(true);
  const pollingRef = useRef<ReturnType<typeof setTimeout> | null>(null);

  const trackFeedback = useCallback(async (action: string, suggestionType: string, component?: string) => {
    try {
      await fetch(`${API_URL}/v5/agents/track`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ action, suggestion_type: suggestionType, component }),
      });
    } catch { /* fire-and-forget */ }
  }, []);

  const fetchSuggestions = useCallback(async () => {
    if (!components.length) return;
    setLoading('suggestions');
    try {
      const res = await fetch(`${API_URL}/api/v2/copilot/live-suggest`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ components, connections }),
      });
      if (!res.ok) throw new Error('Fetch failed');
      const data = await res.json();
      if (data.success && data.suggestions) {
        data.suggestions.sort((a: CopilotSuggestion, b: CopilotSuggestion) =>
          (SEV_ORDER as any)[a.severity] - (SEV_ORDER as any)[b.severity]
        );
        setSuggestions(data.suggestions);
      }
    } catch { /* ignore polling errors */ }
    finally { setLoading(null); }
  }, [components, connections]);

  const fetchFixes = useCallback(async () => {
    if (!ercIssues.length) return;
    setLoading('erc-fixes');
    try {
      const res = await fetch(`${API_URL}/api/v2/copilot/auto-fix-erc`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ erc_issues: ercIssues.slice(0, 20), components, connections }),
      });
      if (!res.ok) throw new Error('Fetch failed');
      const data = await res.json();
      if (data.success && data.fixes) setFixes(data.fixes);
    } catch { /* ignore */ }
    finally { setLoading(null); }
  }, [ercIssues, components, connections]);

  const fetchSubstitutes = useCallback(async () => {
    if (!subPart.trim()) return;
    setLoading('substitution');
    try {
      const res = await fetch(`${API_URL}/api/v2/copilot/suggest-substitute`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ part_number: subPart.trim(), components }),
      });
      if (!res.ok) throw new Error('Fetch failed');
      const data = await res.json();
      if (data.success && data.options) setSubstitutes(data.options);
    } catch { /* ignore */ }
    finally { setLoading(null); }
  }, [subPart, components]);

  // Live polling: refresh suggestions every 5s when liveMode is on
  useEffect(() => {
    if (!liveMode || !components.length) return;
    fetchSuggestions();
    const poll = () => {
      fetchSuggestions().finally(() => {
        pollingRef.current = setTimeout(poll, 5000);
      });
    };
    pollingRef.current = setTimeout(poll, 5000);
    return () => { if (pollingRef.current) clearTimeout(pollingRef.current); };
  }, [liveMode, components, connections, fetchSuggestions]);

  // Auto-fetch fixes when ERC issues change
  useEffect(() => {
    if (ercIssues.length > 0) fetchFixes();
  }, [ercIssues, fetchFixes]);

  const TAB_ICONS: Record<string, string> = {
    suggestions: '💡',
    'erc-fixes': '🛠',
    substitution: '🔄',
  };

  return (
    <div style={{ height: '100%', display: 'flex', flexDirection: 'column', fontSize: 11, fontFamily: FONT_SANS, color: c.text, background: c.dockBg }}>
      {/* Tab bar */}
      <div style={{ display: 'flex', borderBottom: `1px solid ${c.border}`, flexShrink: 0 }}>
        {(['suggestions', 'erc-fixes', 'substitution'] as const).map((t) => {
          const on = tab === t;
          const count = t === 'suggestions' ? suggestions.length : t === 'erc-fixes' ? fixes.length : substitutes.length;
          return (
            <div key={t} onClick={() => setTab(t)}
              style={{ flex: 1, textAlign: 'center', padding: '7px 4px', fontSize: 11, fontWeight: on ? 600 : 500, color: on ? c.cyan : c.textMuted, cursor: 'pointer', borderBottom: on ? `2px solid ${c.cyan}` : '2px solid transparent', whiteSpace: 'nowrap', overflow: 'hidden', textOverflow: 'ellipsis' }}>
              {TAB_ICONS[t]} {t === 'suggestions' ? 'Suggestions' : t === 'erc-fixes' ? 'ERC Fixes' : 'Swap Part'}
              {count > 0 ? ` (${count})` : ''}
            </div>
          );
        })}
      </div>

      {/* Content */}
      <div style={{ flex: 1, overflowY: 'auto', padding: '8px 10px' }}>

        {/* ─── Suggestions Tab ─── */}
        {tab === 'suggestions' && (
          <>
            <div style={{ display: 'flex', alignItems: 'center', gap: 8, marginBottom: 8 }}>
              <span style={{ fontSize: 10.5, color: c.textDim, flex: 1 }}>
                {liveMode ? '🟢 Live' : '⏸ Paused'} — {suggestions.length} suggestion{suggestions.length !== 1 ? 's' : ''}
              </span>
              <button onClick={() => { setLiveMode(!liveMode); if (liveMode) fetchSuggestions(); }}
                style={{ padding: '3px 8px', background: c.card2, border: `1px solid ${c.border}`, borderRadius: 4, color: c.textMuted, fontSize: 9.5, cursor: 'pointer' }}>
                {liveMode ? '⏸ Pause' : '▶ Resume'}
              </button>
              <button onClick={fetchSuggestions} disabled={loading === 'suggestions'}
                style={{ padding: '3px 8px', background: c.card2, border: `1px solid ${c.border}`, borderRadius: 4, color: c.textMuted, fontSize: 9.5, cursor: loading === 'suggestions' ? 'default' : 'pointer' }}>
                {loading === 'suggestions' ? '⏳' : '🔄'}
              </button>
            </div>

            {suggestions.length === 0 && !loading && (
              <div style={{ padding: '16px 8px', textAlign: 'center', color: c.textDim, fontSize: 10.5 }}>
                {components.length > 0 ? 'No suggestions — design looks good!' : 'Generate a circuit to see suggestions.'}
              </div>
            )}

            {suggestions.map((s) => (
              <div key={s.id} style={{ marginBottom: 6, padding: '8px 10px', background: c.card, border: `1px solid ${c.border}`, borderRadius: 8 }}>
                <div style={{ display: 'flex', alignItems: 'flex-start', gap: 6 }}>
                  <span style={{ fontSize: 12, flexShrink: 0, marginTop: 1 }}>{SEV_ICON[s.severity]}</span>
                  <div style={{ flex: 1, minWidth: 0 }}>
                    <div style={{ fontSize: 11.5, fontWeight: 600, color: s.severity === 'critical' ? '#ff6b6b' : s.severity === 'warning' ? '#ffd93d' : c.text }}>{s.title}</div>
                    <div style={{ fontSize: 10, color: c.textDim, marginTop: 3, lineHeight: 1.4 }}>{s.description}</div>
                    {s.fix_type && s.fix_data && (
                      <div style={{ marginTop: 6, display: 'flex', gap: 4 }}>
                        <span style={{ padding: '2px 6px', background: c.cyanGlow, borderRadius: 4, fontSize: 9, color: c.cyan, fontWeight: 600 }}>{s.fix_type}</span>
                        {s.component && (
                          <span onClick={() => onSelectRef?.(s.component!)}
                            style={{ padding: '2px 6px', background: c.card2, borderRadius: 4, fontSize: 9, color: c.textMuted, cursor: 'pointer' }}>
                            {s.component}
                          </span>
                        )}
                      </div>
                    )}
                  </div>
                  <span style={{ fontSize: 9, color: c.textDim, flexShrink: 0 }}>{s.rule_id}</span>
                </div>
              </div>
            ))}
          </>
        )}

        {/* ─── ERC Fixes Tab ─── */}
        {tab === 'erc-fixes' && (
          <>
            <div style={{ display: 'flex', alignItems: 'center', gap: 8, marginBottom: 8 }}>
              <span style={{ fontSize: 10.5, color: c.textDim, flex: 1 }}>
                {ercIssues.length} issue{ercIssues.length !== 1 ? 's' : ''} · {fixes.length} fix{fixes.length !== 1 ? 'es' : ''} available
              </span>
              <button onClick={fetchFixes} disabled={loading === 'erc-fixes'}
                style={{ padding: '3px 8px', background: c.card2, border: `1px solid ${c.border}`, borderRadius: 4, color: c.textMuted, fontSize: 9.5, cursor: loading === 'erc-fixes' ? 'default' : 'pointer' }}>
                {loading === 'erc-fixes' ? '⏳' : '🔄'}
              </button>
            </div>

            {ercIssues.length === 0 && (
              <div style={{ padding: '16px 8px', textAlign: 'center', color: c.textDim, fontSize: 10.5 }}>
                ✅ No ERC issues detected.
              </div>
            )}

            {ercIssues.slice(0, 15).map((issue, idx) => {
              const fix = fixes.find(f => f.issue_id === String(idx));
              const sev = issue.severity || 'info';
              return (
                <div key={idx} style={{ marginBottom: 6, padding: '8px 10px', background: c.card, border: `1px solid ${c.border}`, borderRadius: 8 }}>
                  <div style={{ display: 'flex', alignItems: 'flex-start', gap: 6 }}>
                    <span style={{ fontSize: 12, flexShrink: 0, marginTop: 1 }}>{SEV_ICON[sev]}</span>
                    <div style={{ flex: 1, minWidth: 0 }}>
                      <div style={{ fontSize: 10.5, color: sev === 'critical' ? '#ff6b6b' : sev === 'warning' ? '#ffd93d' : c.text }}>{issue.message || issue.description || `Issue #${idx + 1}`}</div>
                      {issue.component && (
                        <div style={{ fontSize: 9.5, color: c.textDim, marginTop: 2 }}>Component: {issue.component}</div>
                      )}
                      {fix && fix.auto_fixable && (
                        <button onClick={() => { trackFeedback('accept', 'auto_fix', fix.issue_id); onApplyFix(fix); }}
                          style={{ marginTop: 6, padding: '4px 12px', background: c.cyanGlow, border: `1px solid ${c.cyan}55`, borderRadius: 6, color: c.cyan, fontSize: 10, cursor: 'pointer', fontWeight: 600 }}>
                          {fix.label}
                        </button>
                      )}
                      {fix && (
                        <div style={{ marginTop: 4, fontSize: 9, color: c.textDim }}>
                          Confidence: {Math.round(fix.confidence * 100)}% · {fix.action_type}
                        </div>
                      )}
                    </div>
                  </div>
                </div>
              );
            })}
            {ercIssues.length > 15 && (
              <div style={{ padding: '4px 8px', textAlign: 'center', fontSize: 9.5, color: c.textDim }}>
                +{ercIssues.length - 15} more issues in Inspector panel
              </div>
            )}
          </>
        )}

        {/* ─── Substitution Tab ─── */}
        {tab === 'substitution' && (
          <>
            <div style={{ marginBottom: 8, display: 'flex', gap: 6 }}>
              <input value={subPart} onChange={(e) => setSubPart(e.target.value)}
                onKeyDown={(e) => { if (e.key === 'Enter') fetchSubstitutes(); }}
                placeholder="Part number (e.g. STM32F405RGT6)"
                style={{ flex: 1, padding: '6px 8px', background: c.card2, border: `1px solid ${c.border}`, borderRadius: 6, color: c.text, fontSize: 10.5, fontFamily: FONT_MONO, outline: 'none' }} />
              <button onClick={fetchSubstitutes} disabled={loading === 'substitution' || !subPart.trim()}
                style={{ padding: '6px 12px', background: c.cyanGlow, border: `1px solid ${c.cyan}55`, borderRadius: 6, color: c.cyan, fontSize: 10.5, cursor: loading === 'substitution' || !subPart.trim() ? 'default' : 'pointer', fontWeight: 600, whiteSpace: 'nowrap' }}>
                {loading === 'substitution' ? '⏳' : 'Find'}
              </button>
            </div>

            {substitutes.length === 0 && !loading && (
              <div style={{ padding: '16px 8px', textAlign: 'center', color: c.textDim, fontSize: 10.5 }}>
                Enter a part number to find alternatives.
              </div>
            )}

            {substitutes.map((s, idx) => (
              <div key={idx} style={{ marginBottom: 6, padding: '8px 10px', background: c.card, border: `1px solid ${c.border}`, borderRadius: 8 }}>
                <div style={{ display: 'flex', alignItems: 'flex-start', gap: 6 }}>
                  <span style={{ fontSize: 12, flexShrink: 0, marginTop: 1 }}>{s.pin_compatible ? '✅' : '⚠️'}</span>
                  <div style={{ flex: 1, minWidth: 0 }}>
                    <div style={{ fontSize: 11.5, fontWeight: 600, color: c.text }}>{s.substitute_part}</div>
                    <div style={{ fontSize: 10, color: c.textDim, marginTop: 2 }}>{s.manufacturer} · {s.package}</div>
                    <div style={{ fontSize: 9.5, color: c.textMuted, marginTop: 2 }}>${s.price_estimate.toFixed(2)} · Confidence: {Math.round(s.confidence * 100)}%</div>
                    <div style={{ fontSize: 9.5, color: c.textMuted, marginTop: 1 }}>{s.reason}</div>
                    <div style={{ display: 'flex', gap: 4, marginTop: 6 }}>
                      <span style={{ padding: '2px 6px', background: s.pin_compatible ? '#00b89420' : '#ffd93d20', borderRadius: 4, fontSize: 9, color: s.pin_compatible ? '#00b894' : '#ffd93d', fontWeight: 600 }}>
                        {s.pin_compatible ? 'Pin-compatible' : 'PCB change needed'}
                      </span>
                    </div>
                    {onSubstitute && (
                      <button onClick={() => { trackFeedback('accept', 'substitute', s.original_part); onSubstitute(s.original_part, s.substitute_part); }}
                        style={{ marginTop: 6, padding: '3px 10px', background: c.cyanGlow, border: `1px solid ${c.cyan}55`, borderRadius: 6, color: c.cyan, fontSize: 10, cursor: 'pointer', fontWeight: 600 }}>
                        Use this part
                      </button>
                    )}
                  </div>
                </div>
              </div>
            ))}
          </>
        )}
      </div>
    </div>
  );
}
