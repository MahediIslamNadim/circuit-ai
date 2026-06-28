// Circuit AI — Centralized API client.
// All backend calls go through this module. Single source of truth for URL construction,
// error handling, and the AbortController timeout pattern.

const API_URL = process.env.NEXT_PUBLIC_API_URL || 'http://localhost:8000';
export { API_URL };

// ── Helpers ────────────────────────────────────────────────────────────────

interface ApiOptions {
  signal?: AbortSignal;
  timeout?: number; // ms, default 75000
}

async function request<T = any>(url: string, body: unknown, opts?: ApiOptions): Promise<T> {
  const ctrl = new AbortController();
  const timer = setTimeout(() => ctrl.abort(), opts?.timeout ?? 75000);
  try {
    const res = await fetch(url, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body),
      signal: opts?.signal ?? ctrl.signal,
    });
    if (!res.ok) {
      const text = await res.text();
      let msg: string;
      try { msg = JSON.parse(text).detail || (text ? text : `Server error: ${res.status}`); }
      catch { msg = text || `Server error: ${res.status}`; }
      throw new Error(msg);
    }
    const text = await res.text();
    if (!text.trim()) throw new Error('Empty response — the AI may have timed out. Please try again.');
    let data: T;
    try { data = JSON.parse(text); } catch { throw new Error('Invalid response from server. Please try again.'); }
    return data;
  } finally {
    clearTimeout(timer);
  }
}

// ── API methods ────────────────────────────────────────────────────────────

export interface GenerateInput {
  prompt: string;
  project_name?: string;
}

export interface RefineInput {
  instruction: string;
  components: any[];
  connections: any[];
  intent: any;
  title?: string;
  project_id?: number;
  history: any[];
}

export interface AskInput {
  question: string;
  components: any[];
  connections: any[];
  intent: any;
  history: any[];
}

export function fetchGenerate(input: GenerateInput, opts?: ApiOptions) {
  return request<any>(`${API_URL}/api/v2/generate`, input, opts);
}

export function fetchRefine(input: RefineInput, opts?: ApiOptions) {
  return request<any>(`${API_URL}/api/v2/refine`, input, opts);
}

export function fetchAsk(input: AskInput, opts?: ApiOptions) {
  return request<any>(`${API_URL}/api/v2/ask`, input, opts);
}

export function fetchComponent(pn: string, opts?: ApiOptions) {
  return request<any>(`${API_URL}/api/v2/components/${encodeURIComponent(pn)}/fetch`, {}, opts);
}

export function fetchComponentsBatch(pns: string[], opts?: ApiOptions) {
  return request<any>(`${API_URL}/api/v2/components/fetch`, { parts: pns }, opts);
}

export function fetchProjects(opts?: ApiOptions) {
  return request<any[]>(`${API_URL}/api/v2/projects`, {}, opts);
}

export function triggerExport(kind: string, projectId: number) {
  return `${API_URL}/api/v2/export/${kind}?project_id=${projectId}`;
}

export default {
  API_URL,
  fetchGenerate,
  fetchRefine,
  fetchAsk,
  fetchComponent,
  fetchComponentsBatch,
  fetchProjects,
  triggerExport,
};