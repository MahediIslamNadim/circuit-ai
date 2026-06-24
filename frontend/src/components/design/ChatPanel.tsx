import React, { useRef, useEffect, useState } from 'react';
import { c, FONT_MONO } from '../../theme';
import styles from '../../pages/design.module.css';

const fmtTime = (ts: number) =>
  new Date(ts).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' });

const EXAMPLES = [
  { label: 'Drone FC', icon: '🎮', prompt: 'Build an STM32 drone flight controller with MPU6000, BMP280, GPS, 6 PWM outputs' },
  { label: 'IoT Sensor', icon: '📡', prompt: 'ESP32 weather station with BMP280, humidity sensor, LoRa' },
  { label: 'Robot Arm', icon: '🤖', prompt: '4-DOF robot arm with STM32, 4 servos, UART' },
  { label: 'LED Matrix', icon: '💡', prompt: 'ESP32 16x16 LED matrix with WS2812B and WiFi' },
];

const AGENT_SUGGESTIONS = ['add a buzzer', 'remove the GPS', 'change MCU to STM32H743', 'make it 4-layer', 'add decoupling capacitors'];
const ASK_SUGGESTIONS = ['Review this design for issues', "What's missing?", 'Explain the power architecture', 'Is the MCU a good choice?'];

type Mode = 'agent' | 'ask';
interface ChatMessage { role: 'user' | 'assistant'; content: string }

interface ChatPanelProps {
  prompt: string;
  setPrompt: (p: string) => void;
  onSend: () => void;
  loading: boolean;
  result: any;
  error: string;
  messages: ChatMessage[];
  chatMode: Mode;
  setChatMode: (m: Mode) => void;
}

// ── Lightweight markdown renderer (safe — builds React nodes, no innerHTML) ──
function inline(text: string): React.ReactNode[] {
  return text.split(/(\*\*[^*]+\*\*|`[^`]+`|\*[^*\n]+\*)/g).map((tok, i) => {
    if (/^\*\*[^*]+\*\*$/.test(tok)) return <strong key={i}>{tok.slice(2, -2)}</strong>;
    if (/^`[^`]+`$/.test(tok)) return <code key={i} style={{ background: c.bg3, padding: '1px 4px', borderRadius: 3, fontFamily: FONT_MONO, fontSize: '0.9em', color: c.cyan }}>{tok.slice(1, -1)}</code>;
    if (/^\*[^*]+\*$/.test(tok)) return <em key={i}>{tok.slice(1, -1)}</em>;
    return <React.Fragment key={i}>{tok}</React.Fragment>;
  });
}
function Markdown({ text }: { text: string }) {
  const out: React.ReactNode[] = [];
  let list: React.ReactNode[] = [];
  const flush = () => { if (list.length) { out.push(<ul key={`ul${out.length}`} style={{ margin: '4px 0', paddingLeft: 18 }}>{list}</ul>); list = []; } };
  text.split('\n').forEach((ln, i) => {
    const t = ln.trim();
    const bullet = t.match(/^[-*•]\s+(.*)/);
    const numbered = t.match(/^\d+\.\s+(.*)/);
    if (bullet) { list.push(<li key={i} style={{ marginBottom: 2 }}>{inline(bullet[1])}</li>); return; }
    if (numbered) { list.push(<li key={i} style={{ marginBottom: 2 }}>{inline(numbered[1])}</li>); return; }
    flush();
    if (/^#{1,4}\s+/.test(t)) { out.push(<div key={i} style={{ fontWeight: 700, marginTop: out.length ? 7 : 0, marginBottom: 2, color: c.text }}>{inline(t.replace(/^#{1,4}\s+/, ''))}</div>); return; }
    if (t === '') { out.push(<div key={i} style={{ height: 6 }} />); return; }
    out.push(<div key={i} style={{ marginBottom: 2 }}>{inline(t)}</div>);
  });
  flush();
  return <>{out}</>;
}

export default function ChatPanel({ prompt, setPrompt, onSend, loading, result, messages, chatMode, setChatMode }: ChatPanelProps) {
  const endRef = useRef<HTMLDivElement>(null);
  const scrollRef = useRef<HTMLDivElement>(null);
  const [atBottom, setAtBottom] = useState(true);

  // Capture an arrival time per message index (kept local so the parent data model is untouched).
  const timesRef = useRef<number[]>([]);
  if (timesRef.current.length < messages.length) {
    for (let i = timesRef.current.length; i < messages.length; i++) timesRef.current[i] = Date.now();
  }

  const scrollToBottom = (behavior: ScrollBehavior = 'smooth') => endRef.current?.scrollIntoView({ behavior });
  useEffect(() => { if (atBottom) scrollToBottom(); }, [messages, loading, atBottom]);

  const onScroll = () => {
    const el = scrollRef.current;
    if (!el) return;
    setAtBottom(el.scrollHeight - el.scrollTop - el.clientHeight < 48);
  };

  const onKey = (e: React.KeyboardEvent) => {
    if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); onSend(); }
  };

  const ask = chatMode === 'ask';
  const empty = messages.length === 0 && !loading;
  const suggestions = ask ? ASK_SUGGESTIONS : AGENT_SUGGESTIONS;

  return (
    <div className={styles.chatPanel}>
      <div className={styles.chatHeader}>
        <div className={styles.chatHeaderTitle}>
          <span style={{ color: c.cyan }}>🤖</span> AI Hardware Engineer
        </div>
        <div style={{ marginLeft: 'auto', fontSize: 10, fontWeight: 600, color: result ? c.green : c.textDim }}>
          {result ? `● ${result.components?.length || 0} parts` : '○ idle'}
        </div>
      </div>

      {/* Mode switch */}
      <div style={{ display: 'flex', gap: 4, padding: '8px 12px', borderBottom: `1px solid ${c.border}`, flexShrink: 0 }}>
        {([['agent', '⚡ Agent', 'Builds & edits the design'], ['ask', '💬 Ask', 'Answers questions, no edits']] as [Mode, string, string][]).map(([m, label, desc]) => (
          <button key={m} onClick={() => setChatMode(m)} title={desc}
            style={{ flex: 1, padding: '7px 8px', borderRadius: 8, cursor: 'pointer', fontSize: 11.5, fontWeight: 700, lineHeight: 1.2,
              background: chatMode === m ? (m === 'agent' ? `linear-gradient(135deg, ${c.cyan}, ${c.blue})` : `linear-gradient(135deg, ${c.purple2}, ${c.blue2})`) : c.bg3,
              border: `1px solid ${chatMode === m ? 'transparent' : c.border}`, color: chatMode === m ? '#fff' : c.textMuted }}>
            <div>{label}</div>
            <div style={{ fontSize: 8.5, fontWeight: 500, opacity: 0.85, marginTop: 1 }}>{desc}</div>
          </button>
        ))}
      </div>

      <div className={styles.chatMessages} ref={scrollRef} onScroll={onScroll} style={{ position: 'relative' }}>
        {empty && (
          <div className={styles.chatEmpty}>
            <div className={styles.chatEmptyIcon}>{ask ? '💬' : '🔧'}</div>
            <div className={styles.chatEmptyTitle}>{ask ? 'Ask anything' : 'Describe your circuit'}</div>
            <div className={styles.chatEmptyDesc}>
              {ask
                ? 'Ask about your design or hardware in general — "what\'s missing?", "explain the power rails", "is this safe?". I won\'t change anything. Switch to ⚡ Agent to build or edit.'
                : "I'll design it, then keep chatting to refine it — add/remove parts, swap the MCU, fix issues. Switch to 💬 Ask to ask questions."}
            </div>
            {!ask && (
              <div className={styles.chatExamples}>
                <div className={styles.chatExamplesLabel}>Try an example</div>
                {EXAMPLES.map((ex) => (
                  <button key={ex.label} className={styles.chatExampleBtn} onClick={() => setPrompt(ex.prompt)}>
                    <span>{ex.icon}</span>
                    <span className={styles.chatExampleLabel}>{ex.label}</span>
                    <span className={styles.chatExamplePrompt}>{ex.prompt}</span>
                  </button>
                ))}
              </div>
            )}
          </div>
        )}

        {messages.map((m, i) => (m.role === 'user' ? (
          <div key={i} style={{ display: 'flex', justifyContent: 'flex-end', gap: 8, marginBottom: 8 }}>
            <div style={{ display: 'flex', flexDirection: 'column', alignItems: 'flex-end', maxWidth: '84%' }}>
              <div style={{ background: `linear-gradient(135deg, ${c.blue2}, ${c.purple2})`, color: '#fff', padding: '8px 12px', borderRadius: '12px 12px 4px 12px', fontSize: 12.5, lineHeight: 1.5, whiteSpace: 'pre-wrap', boxShadow: '0 1px 3px rgba(0,0,0,0.35)' }}>{m.content}</div>
              <div style={{ fontSize: 9, color: c.textDim, marginTop: 3, marginRight: 2 }}>{fmtTime(timesRef.current[i])}</div>
            </div>
            <div style={{ width: 28, height: 28, borderRadius: 8, background: c.bg3, border: `1px solid ${c.border2}`, display: 'flex', alignItems: 'center', justifyContent: 'center', fontSize: 10, fontWeight: 700, color: c.text2, flexShrink: 0 }}>You</div>
          </div>
        ) : (
          <div key={i} style={{ display: 'flex', gap: 8, marginBottom: 8 }}>
            <div style={{ width: 28, height: 28, borderRadius: 8, background: `linear-gradient(135deg, ${c.cyan}, ${c.green})`, display: 'flex', alignItems: 'center', justifyContent: 'center', fontSize: 11, fontWeight: 700, color: '#000', flexShrink: 0 }}>AI</div>
            <div style={{ display: 'flex', flexDirection: 'column', flex: 1, minWidth: 0 }}>
              <div style={{ background: c.card, border: `1px solid ${c.border}`, padding: '8px 12px', borderRadius: '12px 12px 12px 4px', fontSize: 12.5, lineHeight: 1.6, color: c.text2, boxShadow: '0 1px 3px rgba(0,0,0,0.25)' }}>
                <Markdown text={m.content} />
              </div>
              <div style={{ fontSize: 9, color: c.textDim, marginTop: 3, marginLeft: 2 }}>{fmtTime(timesRef.current[i])}</div>
            </div>
          </div>
        )))}

        {loading && (
          <div style={{ display: 'flex', gap: 8, marginBottom: 8 }}>
            <div style={{ width: 28, height: 28, borderRadius: 8, background: `linear-gradient(135deg, ${c.cyan}, ${c.green})`, display: 'flex', alignItems: 'center', justifyContent: 'center', fontSize: 11, fontWeight: 700, color: '#000', flexShrink: 0 }}>AI</div>
            <div style={{ flex: 1 }}>
              <div style={{ fontSize: 11, fontWeight: 600, color: c.cyan, marginBottom: 4 }}>{ask ? 'Thinking…' : result ? 'Updating the design…' : 'Designing your circuit…'}</div>
              <div style={{ background: c.card, border: `1px solid ${c.border}`, padding: '10px 14px', borderRadius: '12px 12px 12px 4px' }}>
                <div style={{ display: 'flex', gap: 5, alignItems: 'center' }}>
                  {[0, 1, 2].map((d) => (
                    <span key={d} style={{ width: 6, height: 6, borderRadius: '50%', background: c.cyan, opacity: 0.4, animation: `pulse 1.2s ${d * 0.2}s infinite` }} />
                  ))}
                </div>
              </div>
            </div>
          </div>
        )}
        <div ref={endRef} />

        {!atBottom && messages.length > 0 && (
          <button
            onClick={() => scrollToBottom()}
            title="Scroll to latest"
            style={{ position: 'sticky', bottom: 6, alignSelf: 'center', marginTop: 'auto',
              width: 30, height: 30, borderRadius: '50%', cursor: 'pointer',
              background: c.bg3, border: `1px solid ${c.border2}`, color: c.text2,
              boxShadow: '0 2px 8px rgba(0,0,0,0.4)', fontSize: 14, lineHeight: 1,
              display: 'flex', alignItems: 'center', justifyContent: 'center' }}>
            ↓
          </button>
        )}
      </div>

      <div className={styles.chatInput}>
        {!loading && (
          <div style={{ display: 'flex', flexWrap: 'wrap', gap: 5, marginBottom: 8 }}>
            {suggestions.map((s) => (
              <button key={s} onClick={() => setPrompt(s)} style={{ background: c.bg3, border: `1px solid ${c.border2}`, borderRadius: 20, padding: '3px 9px', color: c.text2, fontSize: 10, cursor: 'pointer' }}>{s}</button>
            ))}
          </div>
        )}
        <div className={styles.chatInputBox}>
          <textarea
            value={prompt}
            onChange={(e) => setPrompt(e.target.value)}
            placeholder={ask ? 'Ask about your design…  (e.g. "what\'s missing?")' : result ? 'Tell me what to change…  (e.g. "add a buzzer")' : 'Describe your hardware project…'}
            onKeyDown={onKey}
          />
          <button className={styles.chatSendBtn} onClick={onSend} disabled={loading || !prompt.trim()}>➤</button>
        </div>
        <div style={{ fontSize: 9.5, color: c.textDim, marginTop: 5, textAlign: 'center' }}>
          {ask ? '💬 Ask mode — I answer questions and won\'t change the design' : '⚡ Agent mode — I build and edit the design'}
        </div>
      </div>

      <style>{`@keyframes pulse{0%,100%{opacity:0.25;transform:scale(0.8)}50%{opacity:1;transform:scale(1.1)}}`}</style>
    </div>
  );
}
