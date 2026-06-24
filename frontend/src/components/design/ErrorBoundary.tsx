import React from 'react';
import { c, FONT_SANS } from '../../theme';

interface Props { children: React.ReactNode; label?: string }
interface State { error: Error | null }

export default class ErrorBoundary extends React.Component<Props, State> {
  state: State = { error: null };

  static getDerivedStateFromError(error: Error): State {
    return { error };
  }

  componentDidCatch(error: Error, info: React.ErrorInfo) {
    // eslint-disable-next-line no-console
    console.error('[ErrorBoundary]', this.props.label || '', error, info);
  }

  render() {
    if (this.state.error) {
      return (
        <div style={{ height: '100%', display: 'flex', flexDirection: 'column', alignItems: 'center', justifyContent: 'center', gap: 12, padding: 24, background: c.bg, fontFamily: FONT_SANS, textAlign: 'center' }}>
          <div style={{ fontSize: 40, opacity: 0.4 }}>⚠️</div>
          <div style={{ fontSize: 15, fontWeight: 700, color: c.text }}>This panel hit an error</div>
          <div style={{ fontSize: 12, color: c.textMuted, maxWidth: 380, lineHeight: 1.6 }}>
            {this.props.label ? `The ${this.props.label} couldn't render.` : 'Something went wrong rendering this view.'} The rest of the app is still working.
          </div>
          <div style={{ fontSize: 11, color: c.textDim, fontFamily: 'monospace', maxWidth: 420, wordBreak: 'break-word' }}>{this.state.error.message}</div>
          <button onClick={() => this.setState({ error: null })}
            style={{ marginTop: 6, padding: '7px 16px', border: 'none', borderRadius: 7, background: `linear-gradient(135deg, ${c.cyan}, ${c.blue})`, color: '#fff', fontSize: 12, fontWeight: 600, cursor: 'pointer' }}>
            Try again
          </button>
        </div>
      );
    }
    return this.props.children;
  }
}
