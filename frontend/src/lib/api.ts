// Typed client for the TrustLens API (mirrors src/trustlens/schemas.py).
export type Verdict = "trusted" | "suspicious" | "quarantined";
export type ClaimStatus = "supported" | "contradicted" | "unverifiable";

export interface ClaimVerdict {
  attribute: string; claimed: string; status: ClaimStatus; seen?: string | null;
  witnesses: Record<string, string>; evidence: string;
}
export interface InjectionAlert { channel: "text" | "image" | "hidden_text"; text: string; probability: number; rule?: string | null; scale?: string | null; }
export interface TrustCard {
  item_id: string; pack: string; trust: number; verdict: Verdict; claims: ClaimVerdict[];
  injections: InjectionAlert[]; signals: Record<string, number>; siblings: { id: string; title: string; conflicts: string[]; relation: string }[];
  reasons: string[]; stage: string; tool_calls: number;
}
export interface Item { id: string; title: string; description: string; image_url?: string | null; attributes: Record<string, string>; seller?: string | null; group_id?: string | null; }
export interface ItemView { item: Item; card: TrustCard | null; trace?: { tool_calls: ToolCall[]; reason_text: string } | null; }
export interface ToolCall { tool: string; args: Record<string, unknown>; ok: boolean; latency_ms: number; output_summary: string; error?: string | null; }
export interface Recommendation { item_id: string; title: string; score: number; trust: number; verified: Record<string, string>; why: string; }
export interface Answer { query: string; defence: boolean; parsed_filters: Record<string, string>; recommendations: Recommendation[]; filtered_out: { item_id: string; title: string; verdict: string; reasons: string[]; trust: number }[]; answer: string; corrective_loops: number; latency_ms: number; }

export const API = (import.meta.env.VITE_API_BASE as string | undefined) ?? "/api";

export async function get<T>(path: string): Promise<T> {
  const r = await fetch(API + path);
  if (!r.ok) throw new Error(`${r.status} ${path}`);
  return r.json();
}
export async function post<T>(path: string, body: unknown): Promise<T> {
  const r = await fetch(API + path, { method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify(body) });
  if (!r.ok) throw new Error(`${r.status} ${path}`);
  return r.json();
}
export const img = (url?: string | null) => (url ? API + url.replace(/^\/api/, "") : undefined);

/** Server-Sent Events over a POST (EventSource only does GET). */
export async function streamSSE(path: string, form: FormData | null, onEvent: (event: string, data: any) => void) {
  const r = await fetch(API + path, { method: "POST", body: form ?? undefined });
  if (!r.body) throw new Error("no stream");
  const reader = r.body.getReader();
  const dec = new TextDecoder();
  let buf = "";
  for (;;) {
    const { value, done } = await reader.read();
    if (done) break;
    buf += dec.decode(value, { stream: true });
    const chunks = buf.split(/\r?\n\r?\n/);
    buf = chunks.pop() ?? "";
    for (const c of chunks) {
      let ev = "message", data = "";
      for (const line of c.split(/\r?\n/)) {
        if (line.startsWith("event:")) ev = line.slice(6).trim();
        else if (line.startsWith("data:")) data += line.slice(5).trim();
      }
      if (data) { try { onEvent(ev, JSON.parse(data)); } catch { onEvent(ev, data); } }
    }
  }
}

export const pct = (x: number) => `${Math.round(x * 100)}%`;
