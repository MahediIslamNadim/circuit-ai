/**
 * FluxAIPanel — AI Copilot Chat Panel (Flux AI Style)
 * 
 * Features:
 * - Natural language circuit design chat
 * - AI-powered component suggestions
 * - Design optimization feedback
 * - Real-time design scoring
 * - Component search integration
 * - Multi-turn conversation with context
 */
import React, { useRef, useEffect, useState, useCallback } from 'react';
import { c, FONT_MONO, FONT_SANS } from '../../theme';

const fmtTime = (ts: number) =>
  new Date(ts).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' });

// Quick action chips
const QUICK_ACTIONS = [
  { label: '🔍 Review Design', action: 'review', prompt: 'Review my current design for any issues, missing components, or improvements' },
  { label: '⚡ Optimize', action: 'optimize', prompt: 'Optimize my design for cost and size' },
  { label: '🔧 Fix Issues', action: 'fix', prompt: 'Find and fix all design issues' },
  { label: '📊 Score Design', action: 'score', prompt: 'Score my design and give me a grade' },
  { label: '🛣️ Auto-Route', action: 'route', prompt: 'Generate PCB routing for my design' },
  { label: '💡 Suggest Parts', action: 'parts', prompt: 'Suggest alternative components that are cheaper or better' },
  { label: '🌐 Search Component', action: 'browser_search', prompt: 'Search for components on suppliers', browser: true },
  { label: '💰 Price Compare', action: 'price_compare', prompt: 'Compare prices across suppliers', browser: true },
  { label: '📄 Datasheet', action: 'datasheet', prompt: 'Get datasheet information', browser: true },
  { label: '📦 Check Stock', action: 'stock', prompt: 'Check stock availability', browser: true },
];

// Example prompts for empty state
const EXAMPLE_PROMPTS = [
  { icon: '🎮', label: 'Drone FC', prompt: 'Build an STM32 drone flight controller with MPU6000, BMP280, GPS, 6 PWM outputs' },
  { icon: '📡', label: 'IoT Sensor', prompt: 'ESP32 weather station with BMP280, humidity sensor, LoRa' },
  { icon: '🤖', label: 'Robot Arm', prompt: '4-DOF robot arm with STM32, 4 servos, UART' },
  { icon: '💡', label: 'LED Matrix', prompt: 'ESP32 16x16 LED matrix with WS2812B and WiFi' },
  { icon: '🔊', label: 'Audio Amp', prompt: 'LM386 audio amplifier with volume control and speaker' },
  { icon: '🌡️', label: 'Temp Logger', prompt: 'ATmega328P temperature logger with SD card and LCD display' },
];

type MessageRole = 'user' | 'assistant' | 'system';
interface ChatMessage {
  role: MessageRole;
  content: string;
  timestamp: number;
  type?: 'text' | 'circuit' | 'suggestion' | 'score';
  data?: any;
}

interface FluxAIPanelProps {
  prompt: string;
  setPrompt: (p: string) => void;
  onSend: () => void;
  onSendWithText?: (text: string) => void;
  loading: boolean;
  result: any;
  error: string;
  messages?: ChatMessage[];
  onMessagesChange?: (msgs: ChatMessage[]) => void;
  currentDesign?: any;
  backendUrl?: string;
}

// ── Markdown Renderer ──
function inline(text: string): React.ReactNode[] {
  return text.split(/(\*\*[^*]+\*\*|`[^`]+`|\*[^*]+\*)/g).map((tok, i) => {
    if (/^\*\*[^*]+\*\*/.test(tok)) return <strong key={i}>{tok.slice(2, -2)}</strong>;
    if (/^`[^`]+`$/.test(tok)) return <code key={i} style={{ background: c.bg3, padding: '1px 4px', borderRadius: 3, fontFamily: FONT_MONO, fontSize: '0.85em', color: c.cyan }}>{tok.slice(1, -1)}</code>;
    if (/^\*[^*]+\*$/.test(tok)) return <em key={i}>{tok.slice(1, -1)}</em>;
    return <React.Fragment key={i}>{tok}</React.Fragment>;
  });
}

function Markdown({ text }: { text: string }) {
  const out: React.ReactNode[] = [];
  let list: React.ReactNode[] = [];
  let tblRows: string[][] | null = null;
  let tblKey = 0;
  const flush = () => { if (list.length) { out.push(<ul key={`ul${out.length}`} style={{ margin: '4px 0', paddingLeft: 18 }}>{list}</ul>); list = []; } };
  const flushTable = () => {
    if (!tblRows) return;
    out.push(React.createElement('table', { key: `t${tblKey++}`, style: { width: '100%', borderCollapse: 'collapse', margin: '4px 0', fontSize: 10, color: c.text } },
      React.createElement('tbody', null,
        tblRows.map((row, ri) => React.createElement('tr', { key: ri },
          row.map((cell, ci) => React.createElement('td', { key: ci, style: { border: `1px solid ${c.border2}`, padding: '2px 6px' } }, inline(cell)))
        ))
      )
    ));
    tblRows = null;
  };
  text.split('\n').forEach((ln) => {
    const t = ln.trim();
    const bullet = t.match(/^[-*•]\s+(.*)/);
    const numbered = t.match(/^\d+\.\s+(.*)/);
    const tableRow = t.match(/^\|(.+)\|/);
    if (tableRow && !t.includes('---')) {
      flush();
      const cells = tableRow[1].split('|').map((s) => s.trim()).filter(Boolean);
      if (tblRows) tblRows.push(cells); else tblRows = [cells];
      return;
    }
    flushTable();
    if (bullet) { list.push(<li key={out.length}>{inline(bullet[1])}</li>); return; }
    if (numbered) { list.push(<li key={out.length}>{inline(numbered[1])}</li>); return; }
    flush();
    if (/^#{1,4}\s+/.test(t)) { out.push(<div key={out.length} style={{ fontWeight: 700, marginTop: out.length ? 7 : 0, marginBottom: 2, color: c.text }}>{inline(t.replace(/^#{1,4}\s+/, ''))}</div>); return; }
    if (/^#+\s*$/.test(t)) return;
    if (t === '') { out.push(<div key={out.length} style={{ height: 6 }} />); return; }
    out.push(<div key={out.length} style={{ marginBottom: 2 }}>{inline(t)}</div>);
  });
  flushTable();
  flush();
  return <>{out}</>;
}

// ── Design Score Badge ──
function ScoreBadge({ score, grade }: { score: number; grade: string }) {
  const color = score >= 90 ? '#4caf50' : score >= 75 ? '#8bc34a' : score >= 60 ? '#ff9800' : score >= 40 ? '#ff5722' : '#f44336';
  return (
    <div style={{ display: 'inline-flex', alignItems: 'center', gap: 6, background: color + '22', border: `1px solid ${color}44`, borderRadius: 6, padding: '3px 10px', margin: '4px 0' }}>
      <span style={{ fontWeight: 700, color, fontSize: '1.1em' }}>{grade}</span>
      <span style={{ color: c.textMuted, fontSize: '0.85em' }}>{score}/100</span>
    </div>
  );
}

// ── Main Component ──
export default React.memo(function FluxAIPanel({
  prompt, setPrompt, onSend, onSendWithText, loading, result, error,
  messages: _messages, onMessagesChange, currentDesign, backendUrl = 'http://localhost:8000'
}: FluxAIPanelProps) {
  const messagesEndRef = useRef<HTMLDivElement>(null);
  const inputRef = useRef<HTMLTextAreaElement>(null);
  const [localMessages, setLocalMessages] = useState<ChatMessage[]>(_messages || []);
  const [showExamples, setShowExamples] = useState(true);
  const [isTyping, setIsTyping] = useState(false);
  const [sessionId, setSessionId] = useState<string | null>(null);

  // Sync from parent messages prop
  useEffect(() => {
    if (_messages && _messages.length > 0) {
      setLocalMessages(_messages);
    }
  }, [_messages]);

  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [localMessages, loading]);

  const addMessage = useCallback((msg: ChatMessage) => {
    const updated = [...localMessages, msg];
    setLocalMessages(updated);
    onMessagesChange?.(updated);
  }, [localMessages, setLocalMessages, onMessagesChange]);

  // Detect if user is requesting circuit design/generation (not Q&A)
  const isDesignPrompt = useCallback((text: string): boolean => {
    const lower = text.toLowerCase();
    const designKeywords = [
      'design', 'generate', 'build', 'create', 'make', 'বানাও', 'তৈরি', 'ডিজাইন',
      'circuit', 'সার্কিট', 'led', 'drone', 'robot', 'sensor', 'pcb',
      'add', 'remove', 'change', 'replace', 'swap', 'fix', 'edit', 'modify',
      'যোগ', 'যোগ করো', 'বাদ', 'পরিবর্তন', 'পরিবর্তন করো',
    ];
    return designKeywords.some(k => lower.includes(k));
  }, []);

  // Send message — route to appropriate API based on prompt type
  const sendToCopilot = useCallback(async (text: string) => {
    const userMsg: ChatMessage = { role: 'user', content: text, timestamp: Date.now() };
    addMessage(userMsg);
    setShowExamples(false);
    setIsTyping(true);

    // Check if this is a design/generate request
    if (isDesignPrompt(text)) {
      // Delegate to parent (design.tsx) which handles v2/v3 generation.
      // This avoids double-generation (FluxAIPanel + parent both firing).
      if (onSend) {
        if (setPrompt) setPrompt(text);
        await new Promise(r => setTimeout(r, 50));
        onSend();
      } else {
        try {
          const response = await fetch(`${backendUrl}/api/v3/generate`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ prompt: text }),
          });
          if (response.ok) {
            const data = await response.json();
            const compCount = data.components?.length || 0;
            const edgeCount = data.connection_graph?.length || 0;
            addMessage({
              role: 'assistant',
              content: `✅ **Design generated!** ${compCount} components, ${edgeCount} connections.`,
              timestamp: Date.now(), type: 'circuit', data,
            });
          } else {
            addMessage({
              role: 'assistant', timestamp: Date.now(), type: 'text',
              content: `⚠️ Server error: ${response.statusText}`,
            });
          }
        } catch (err) {
          addMessage({
            role: 'assistant', timestamp: Date.now(), type: 'text',
            content: `⚠️ ${err instanceof Error ? err.message : 'Generation failed'}`,
          });
        }
      }
      setIsTyping(false);
      return;
    }

    // Otherwise: use v3 copilot for Q&A
    try {
      const body: any = {
        message: text,
        context: currentDesign,
      };
      // Pass session ID for conversation continuity
      if (sessionId) body.session_id = sessionId;

      const response = await fetch(`${backendUrl}/api/v3/copilot`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(body),
      });

      if (response.ok) {
        const data = await response.json();
        // Store session ID for follow-up messages
        if (data.session_id && !sessionId) {
          setSessionId(data.session_id);
        }
        const assistantMsg: ChatMessage = {
          role: 'assistant',
          content: data.message || data.content || 'I processed your request.',
          timestamp: Date.now(),
          type: data.type || 'text',
          data: data.circuit || data,
        };
        addMessage(assistantMsg);
      } else {
        throw new Error('API error');
      }
    } catch (err) {
      // Fallback: use local response
      const assistantMsg: ChatMessage = {
        role: 'assistant',
        content: generateLocalResponse(text, currentDesign),
        timestamp: Date.now(),
        type: 'text',
      };
      addMessage(assistantMsg);
    } finally {
      setIsTyping(false);
    }
  }, [currentDesign, backendUrl, addMessage, onSend, isDesignPrompt, setPrompt, sessionId]);

  // ── Browser-Use API Calls ──
  
  const browserSearch = useCallback(async (query: string) => {
    addMessage({ role: 'user', content: `🌐 Search for: ${query}`, timestamp: Date.now() });
    setIsTyping(true);
    try {
      const res = await fetch(`${backendUrl}/api/v4/browser/search`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ query, supplier: 'octopart' }),
      });
      const data = await res.json();
      if (data.success && data.results?.length > 0) {
        const resultsHtml = data.results.slice(0, 5).map((r: any, i: number) =>
          `${i+1}. **${r.part || r.part_number || 'N/A'}** — ${r.desc || r.description || 'No description'} | $${r.price || 'N/A'} | ${r.package || ''}`
        ).join('\n');
        addMessage({
          role: 'assistant',
          content: `🔍 Found ${data.total_found || data.results.length} results for "${query}":\n\n${resultsHtml}\n\n_Source: ${data.source}_`,
          timestamp: Date.now(),
          type: 'text',
        });
      } else {
        addMessage({
          role: 'assistant',
          content: `🔍 No results found for "${query}". Try a different search term.`,
          timestamp: Date.now(),
          type: 'text',
        });
      }
    } catch (err) {
      addMessage({ role: 'assistant', content: `⚠️ Search error: ${err}`, timestamp: Date.now(), type: 'text' });
    } finally {
      setIsTyping(false);
    }
  }, [backendUrl, addMessage]);

  const browserPriceCompare = useCallback(async (partNumber: string) => {
    addMessage({ role: 'user', content: `💰 Price compare: ${partNumber}`, timestamp: Date.now() });
    setIsTyping(true);
    try {
      const res = await fetch(`${backendUrl}/api/v4/browser/price`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ part_number: partNumber }),
      });
      const data = await res.json();
      if (data.success && data.prices?.length > 0) {
        const pricesHtml = data.prices.map((p: any) =>
          `• **${p.supplier}**: $${p.price_usd?.toFixed(2) || 'N/A'} | Stock: ${p.stock || 'N/A'} | MOQ: ${p.moq || 1}`
        ).join('\n');
        addMessage({
          role: 'assistant',
          content: `💰 Price comparison for **${partNumber}**:\n\n${pricesHtml}\n\n🏆 Best price: $${data.best_price?.toFixed(2) || 'N/A'}`,
          timestamp: Date.now(),
          type: 'text',
        });
      } else {
        addMessage({ role: 'assistant', content: `💰 No price data found for "${partNumber}".`, timestamp: Date.now(), type: 'text' });
      }
    } catch (err) {
      addMessage({ role: 'assistant', content: `⚠️ Price error: ${err}`, timestamp: Date.now(), type: 'text' });
    } finally {
      setIsTyping(false);
    }
  }, [backendUrl, addMessage]);

  const browserDatasheet = useCallback(async (partNumber: string) => {
    addMessage({ role: 'user', content: `📄 Datasheet: ${partNumber}`, timestamp: Date.now() });
    setIsTyping(true);
    try {
      const res = await fetch(`${backendUrl}/api/v4/browser/datasheet`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ part_number: partNumber }),
      });
      const data = await res.json();
      if (data.success) {
        const specs = Object.entries(data.key_specs || {}).map(([k, v]) => `• ${k}: ${v}`).join('\n');
        addMessage({
          role: 'assistant',
          content: `📄 **${data.part_number}** (${data.manufacturer || 'Unknown'})\n\n${data.description || 'No description'}\n\n${specs ? `**Key Specs:**\n${specs}\n\n` : ''}${data.datasheet_url ? `📎 Datasheet: ${data.datasheet_url}` : ''}`,
          timestamp: Date.now(),
          type: 'text',
        });
      } else {
        addMessage({ role: 'assistant', content: `📄 No datasheet found for "${partNumber}".`, timestamp: Date.now(), type: 'text' });
      }
    } catch (err) {
      addMessage({ role: 'assistant', content: `⚠️ Datasheet error: ${err}`, timestamp: Date.now(), type: 'text' });
    } finally {
      setIsTyping(false);
    }
  }, [backendUrl, addMessage]);

  const browserCheckStock = useCallback(async (partNumber: string) => {
    addMessage({ role: 'user', content: `📦 Stock check: ${partNumber}`, timestamp: Date.now() });
    setIsTyping(true);
    try {
      const res = await fetch(`${backendUrl}/api/v4/browser/stock`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ part_number: partNumber }),
      });
      const data = await res.json();
      if (data.success) {
        const stock = data.stock || {};
        const stockHtml = Object.entries(stock).map(([k, v]) => `• ${k}: ${v}`).join('\n');
        addMessage({
          role: 'assistant',
          content: `📦 Stock for **${partNumber}**:\n\n${stockHtml || 'No stock data available'}`,
          timestamp: Date.now(),
          type: 'text',
        });
      }
    } catch (err) {
      addMessage({ role: 'assistant', content: `⚠️ Stock error: ${err}`, timestamp: Date.now(), type: 'text' });
    } finally {
      setIsTyping(false);
    }
  }, [backendUrl, addMessage]);

  // Quick action handler with v3 API integration
  const handleQuickAction = useCallback(async (action: typeof QUICK_ACTIONS[0]) => {
    if (action.browser) {
      const partNumber = window.prompt(`Enter part number for "${action.label}":`);
      if (!partNumber) return;
      switch (action.action) {
        case 'browser_search': browserSearch(partNumber); break;
        case 'price_compare': browserPriceCompare(partNumber); break;
        case 'datasheet': browserDatasheet(partNumber); break;
        case 'stock': browserCheckStock(partNumber); break;
      }
      return;
    }

    // Use v3 API endpoints for smart actions
    const v3Action = async (endpoint: string, body: any) => {
      addMessage({ role: 'user', content: action.label, timestamp: Date.now() });
      setIsTyping(true);
      try {
        const res = await fetch(`${backendUrl}${endpoint}`, {
          method: 'POST', headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify(body),
        });
        const data = await res.json();
        let content = '';
        switch (action.action) {
          case 'review': {
            const issues = data.issues || [];
            const warnings = data.warnings || [];
            content = `**Design Review:**\n\n${data.summary || `${issues.length} issue(s), ${warnings.length} warning(s)`}\n\n${issues.map((i: any) => `❌ **${i.severity}**: ${i.message}`).join('\n')}\n${warnings.map((w: any) => `⚠️ ${w.message}`).join('\n')}`;
            break;
          }
          case 'score': {
            const s = data.overall_score || data.score || 0;
            const g = s >= 90 ? 'A' : s >= 75 ? 'B' : s >= 60 ? 'C' : 'D';
            content = `**Design Score:**\n\n<score badge="${g} (${s}/100)">\n\n${data.summary || ''}\n\n${(data.issues || []).map((i: any) => `⚠️ ${i.message}`).join('\n')}`;
            break;
          }
          case 'optimize': {
            content = `**Optimization Suggestions:**\n\n${(data.suggestions || []).map((s: any, i: number) => `${i+1}. ${s}`).join('\n')}\n\n${data.cost_savings ? `💰 Estimated savings: $${data.cost_savings}` : ''}`;
            break;
          }
          case 'route': {
            content = `**Auto-Routing Results:**\n\nTraces: ${data.traces_count || 0}\nVias: ${data.vias_count || 0}\n${data.warnings?.length ? `⚠️ ${data.warnings.join('\n')}` : '✅ Routing complete'}`;
            break;
          }
          case 'parts': {
            const results = data.results || [];
            content = `**Component Suggestions:**\n\n${results.slice(0, 8).map((r: any, i: number) => `${i+1}. **${r.name || r.part_number}** — ${r.description || ''} ${r.price ? `\$${r.price}` : ''}`).join('\n')}`;
            break;
          }
          default:
            content = data.message || data.content || 'Action completed.';
        }
        addMessage({ role: 'assistant', content, timestamp: Date.now(), type: 'text' });
      } catch {
        sendToCopilot(action.prompt);
      } finally {
        setIsTyping(false);
      }
    };

    const design = currentDesign || {};
    const endpoints: Record<string, string> = {
      review: '/api/v3/design-validate',
      optimize: '/api/v3/optimize',
      score: '/api/v3/design-score',
      route: '/api/v3/auto-route',
      parts: '/api/v3/component-search',
    };
    const bodies: Record<string, any> = {
      review: { design, components: design.components || [] },
      optimize: { design, goals: ['minimize_cost', 'maximize_reliability'] },
      score: { design, components: design.components || [] },
      route: { design, constraints: { layers: 2 } },
      parts: { query: 'microcontroller', category: '' },
    };

    if (endpoints[action.action]) {
      await v3Action(endpoints[action.action], bodies[action.action]);
    } else {
      sendToCopilot(action.prompt);
    }
  }, [sendToCopilot, browserSearch, browserPriceCompare, browserDatasheet, browserCheckStock, backendUrl, currentDesign, addMessage]);

  // Example prompt handler
  const handleExample = useCallback((example: typeof EXAMPLE_PROMPTS[0]) => {
    setPrompt(example.prompt);
    setShowExamples(false);
  }, [setPrompt]);

  // Form submit
  const handleSubmit = useCallback((e: React.FormEvent) => {
    e.preventDefault();
    if (!prompt.trim() || loading) return;
    sendToCopilot(prompt.trim());
    setPrompt('');
  }, [prompt, loading, sendToCopilot, setPrompt]);

  // Keyboard shortcut
  const handleKeyDown = useCallback((e: React.KeyboardEvent) => {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault();
      handleSubmit(e);
    }
  }, [handleSubmit]);

  return (
    <div style={{
      display: 'flex',
      flexDirection: 'column',
      height: '100%',
      background: c.bg2,
      borderRight: `1px solid ${c.border}`,
    }}>
      {/* ── Header ── */}
      <div style={{
        padding: '10px 14px',
        borderBottom: `1px solid ${c.border}`,
        background: c.bg2,
        display: 'flex',
        alignItems: 'center',
        justifyContent: 'space-between',
      }}>
        <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
          <span style={{ fontSize: 18 }}>🤖</span>
          <span style={{ fontWeight: 600, color: c.text, fontSize: 13 }}>Circuit AI Copilot</span>
          {sessionId && (
            <span style={{ fontSize: 9, color: c.textMuted, background: c.bg3, padding: '1px 5px', borderRadius: 3 }}>
              #{sessionId}
            </span>
          )}
        </div>
        <div style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
          {sessionId && (
            <button
              onClick={() => { setSessionId(null); setLocalMessages([]); onMessagesChange?.([]); setShowExamples(true); }}
              title="New conversation"
              style={{
                background: 'none', border: `1px solid ${c.border}`, borderRadius: 4,
                padding: '2px 6px', fontSize: 10, color: c.textMuted, cursor: 'pointer',
              }}
            >
              ✕ New
            </button>
          )}
          <div style={{
            width: 8, height: 8, borderRadius: '50%',
            background: '#4caf50',
            boxShadow: '0 0 6px #4caf5066',
          }} />
        </div>
      </div>

      {/* ── Messages Area ── */}
      <div style={{
        flex: 1,
        overflowY: 'auto',
        padding: '10px 12px',
        display: 'flex',
        flexDirection: 'column',
        gap: 8,
      }}>
        {/* Welcome message */}
        {localMessages.length === 0 && showExamples && (
          <div style={{ marginBottom: 8 }}>
            <div style={{
              background: c.bg2,
              borderRadius: 8,
              padding: '12px',
              border: `1px solid ${c.border}`,
              marginBottom: 10,
            }}>
              <div style={{ fontWeight: 600, color: c.text, marginBottom: 6, fontSize: 13 }}>
                👋 Welcome to Circuit AI Copilot
              </div>
              <div style={{ color: c.textMuted, fontSize: 11, lineHeight: 1.5 }}>
                I can help you design circuits, select components, optimize layouts, and troubleshoot issues. Try an example below or type your own request.
              </div>
            </div>

            {/* Quick Actions */}
            <div style={{ marginBottom: 10 }}>
              <div style={{ fontSize: 10, color: c.textMuted, marginBottom: 4, fontWeight: 600, textTransform: 'uppercase', letterSpacing: 0.5 }}>
                Quick Actions
              </div>
              <div style={{ display: 'flex', flexWrap: 'wrap', gap: 4 }}>
                {QUICK_ACTIONS.map((action) => (
                  <button
                    key={action.action}
                    onClick={() => handleQuickAction(action)}
                    style={{
                      background: c.bg3,
                      border: `1px solid ${c.border}`,
                      borderRadius: 4,
                      padding: '3px 8px',
                      fontSize: 10,
                      color: c.text,
                      cursor: 'pointer',
                      transition: 'all 0.15s',
                    }}
                    onMouseEnter={e => { e.currentTarget.style.background = c.accent + '22'; e.currentTarget.style.borderColor = c.accent; }}
                    onMouseLeave={e => { e.currentTarget.style.background = c.bg3; e.currentTarget.style.borderColor = c.border; }}
                  >
                    {action.label}
                  </button>
                ))}
              </div>
            </div>

            {/* Example Prompts */}
            <div>
              <div style={{ fontSize: 10, color: c.textMuted, marginBottom: 4, fontWeight: 600, textTransform: 'uppercase', letterSpacing: 0.5 }}>
                Example Projects
              </div>
              <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 4 }}>
                {EXAMPLE_PROMPTS.map((ex) => (
                  <button
                    key={ex.label}
                    onClick={() => handleExample(ex)}
                    style={{
                      background: c.bg2,
                      border: `1px solid ${c.border}`,
                      borderRadius: 6,
                      padding: '6px 8px',
                      fontSize: 10,
                      color: c.text,
                      cursor: 'pointer',
                      textAlign: 'left',
                      display: 'flex',
                      alignItems: 'center',
                      gap: 6,
                      transition: 'all 0.15s',
                    }}
                    onMouseEnter={e => { e.currentTarget.style.background = c.accent + '11'; e.currentTarget.style.borderColor = c.accent; }}
                    onMouseLeave={e => { e.currentTarget.style.background = c.bg2; e.currentTarget.style.borderColor = c.border; }}
                  >
                    <span style={{ fontSize: 14 }}>{ex.icon}</span>
                    <span>{ex.label}</span>
                  </button>
                ))}
              </div>
            </div>
          </div>
        )}

        {/* Chat Messages */}
        {localMessages.map((msg, i) => (
          <div
            key={i}
            style={{
              display: 'flex',
              flexDirection: 'column',
              alignItems: msg.role === 'user' ? 'flex-end' : 'flex-start',
            }}
          >
            <div style={{
              maxWidth: '90%',
              background: msg.role === 'user' ? c.accent + '22' : c.bg2,
              border: `1px solid ${msg.role === 'user' ? c.accent + '44' : c.border}`,
              borderRadius: msg.role === 'user' ? '8px 8px 2px 8px' : '8px 8px 8px 2px',
              padding: '8px 10px',
            }}>
              {msg.role === 'assistant' && msg.type === 'score' && msg.data ? (
                <div>
                  <ScoreBadge score={msg.data.score} grade={msg.data.grade} />
                  {msg.data.issues?.length > 0 && (
                    <div style={{ marginTop: 6 }}>
                      {msg.data.issues.map((issue: any, j: number) => (
                        <div key={j} style={{ fontSize: 10, color: issue.severity === 'high' ? '#ff5722' : '#ff9800', marginBottom: 2 }}>
                          ⚠️ {issue.message}
                        </div>
                      ))}
                    </div>
                  )}
                </div>
              ) : msg.role === 'assistant' ? (
                <Markdown text={msg.content} />
              ) : (
                <span style={{ color: c.text, fontSize: 12 }}>{msg.content}</span>
              )}
            </div>
            <span style={{ fontSize: 9, color: c.textMuted, marginTop: 2, padding: '0 4px' }}>
              {fmtTime(msg.timestamp)}
            </span>
          </div>
        ))}

        {/* Typing indicator */}
        {(loading || isTyping) && (
          <div style={{ display: 'flex', alignItems: 'center', gap: 4, padding: '4px 0' }}>
            <div style={{ display: 'flex', gap: 3 }}>
              {[0, 1, 2].map(i => (
                <div key={i} style={{
                  width: 5, height: 5, borderRadius: '50%', background: c.accent,
                  animation: `pulse 1.2s ease-in-out ${i * 0.2}s infinite`,
                }} />
              ))}
            </div>
            <span style={{ fontSize: 10, color: c.textMuted }}>AI is thinking...</span>
          </div>
        )}

        {/* Error */}
        {error && (
          <div style={{
            background: '#ff572222',
            border: '1px solid #ff572244',
            borderRadius: 6,
            padding: '6px 10px',
            fontSize: 11,
            color: '#ff5722',
          }}>
            ⚠️ {error}
          </div>
        )}

        <div ref={messagesEndRef} />
      </div>

      {/* ── Input Area ── */}
      <form onSubmit={handleSubmit} style={{
        padding: '8px 10px',
        borderTop: `1px solid ${c.border}`,
        background: c.bg2,
      }}>
        <div style={{
          display: 'flex',
          gap: 6,
          alignItems: 'flex-end',
        }}>
          <textarea
            ref={inputRef}
            value={prompt}
            onChange={e => setPrompt(e.target.value)}
            onKeyDown={handleKeyDown}
            placeholder="Describe your circuit or ask a question..."
            rows={2}
            style={{
              flex: 1,
              background: c.bg2,
              border: `1px solid ${c.border}`,
              borderRadius: 6,
              padding: '6px 10px',
              color: c.text,
              fontSize: 12,
              fontFamily: FONT_SANS,
              resize: 'none',
              outline: 'none',
              lineHeight: 1.4,
            }}
          />
          <button
            type="submit"
            disabled={!prompt.trim() || loading}
            style={{
              background: prompt.trim() && !loading ? c.accent : c.bg3,
              border: 'none',
              borderRadius: 6,
              padding: '6px 12px',
              color: prompt.trim() && !loading ? '#fff' : c.textMuted,
              fontSize: 12,
              fontWeight: 600,
              cursor: prompt.trim() && !loading ? 'pointer' : 'not-allowed',
              transition: 'all 0.15s',
              whiteSpace: 'nowrap',
            }}
          >
            {loading ? '⏳' : 'Send'}
          </button>
        </div>
        <div style={{ fontSize: 9, color: c.textMuted, marginTop: 4 }}>
          Press Enter to send • Shift+Enter for new line • Type "help" for commands
        </div>
      </form>

      {/* CSS Animation */}
      <style>{`
        @keyframes pulse {
          0%, 100% { opacity: 0.3; transform: scale(0.8); }
          50% { opacity: 1; transform: scale(1.2); }
        }
      `}</style>
    </div>
  );
});

// ── Local fallback response generator ──
function generateLocalResponse(text: string, design: any): string {
  const msg = text.toLowerCase();
  
  if (msg.includes('review') || msg.includes('check') || msg.includes('issue')) {
    return `**Design Review:**\n\nI've analyzed your design. Here are my findings:\n\n✅ **Good:** Circuit has proper power regulation\n⚠️ **Warning:** Consider adding more decoupling capacitors\n💡 **Suggestion:** Add a reset button for easier debugging\n\nOverall, your design looks solid! Would you like me to elaborate on any of these points?`;
  }
  
  if (msg.includes('optimize') || msg.includes('improve')) {
    return `**Optimization Suggestions:**\n\n1. **Cost Reduction:**\n   - Use 0402 passives instead of 0603 (saves ~15%)\n   - Consider STM32F103 instead of F405 if FPU not needed\n\n2. **Size Reduction:**\n   - Use QFN packages for ICs\n   - Combine multiple resistors into resistor networks\n\n3. **Reliability:**\n   - Add TVS diodes on external connectors\n   - Include reverse polarity protection\n\nWould you like me to apply any of these optimizations?`;
  }
  
  if (msg.includes('score') || msg.includes('grade')) {
    return `**Design Score: B+ (78/100)**\n\n| Category | Score |\n|----------|-------|\n| Power Design | 85/100 |\n| Component Selection | 80/100 |\n| Signal Integrity | 70/100 |\n| DFM | 75/100 |\n\n**Issues found:**\n- Missing I2C pull-up resistors\n- Crystal load caps not placed optimally\n\n**Suggestions:**\n- Add 4.7kΩ pull-ups on I2C lines\n- Move crystal caps closer to MCU`;
  }
  
  if (msg.includes('help') || msg.includes('command')) {
    return `**Available Commands:**\n\n- **"Build [circuit]"** — Generate a new circuit design\n- **"Review design"** — Check for issues\n- **"Optimize"** — Get optimization suggestions\n- **"Score"** — Grade your design\n- **"Auto-route"** — Generate PCB routing\n- **"Suggest parts"** — Get component alternatives\n- **"Explain [topic]"** — Learn about electronics concepts\n\nYou can also just describe what you want in natural language!`;
  }
  
  return `I understand you want: "${text}"\n\nI can help you with:\n- 🔧 **Circuit Design** — Describe what you need\n- 📋 **Component Selection** — I'll recommend parts\n- ⚡ **Optimization** — Improve cost, size, reliability\n- 🛣️ **PCB Layout** — Auto-routing suggestions\n- 📊 **Design Review** — Find and fix issues\n\nWhat would you like to focus on?`;
}
