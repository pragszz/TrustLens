import { useCallback, useEffect, useState } from "react";
import { get, post, type ItemView, type TriageCase } from "../lib/api";
import { Empty, PageHead, Photo, TrustCardView } from "../components/ui";

export default function ReviewPage() {
  const [queue, setQueue] = useState<ItemView[]>([]);
  const [done, setDone] = useState(0);
  const load = () => get<ItemView[]>("/review/queue").then(setQueue);
  useEffect(() => { load(); }, []);
  const cur = queue[0];

  const act = useCallback(async (action: "approve" | "quarantine") => {
    if (!cur) return;
    await post(`/listings/${cur.item.id}/review`, { action });
    setDone((d) => d + 1);
    setQueue((q) => q.slice(1));
  }, [cur]);

  useEffect(() => {
    const h = (e: KeyboardEvent) => {
      if ((e.target as HTMLElement).tagName === "INPUT") return;
      if (e.key === "a") act("approve");
      if (e.key === "q") act("quarantine");
    };
    window.addEventListener("keydown", h);
    return () => window.removeEventListener("keydown", h);
  }, [act]);

  return (
    <div>
      <PageHead kicker="05 · Review queue" title={<>The grey zone, <em className="text-signal">for humans.</em></>}>
        <div className="mono text-sm">{queue.length} waiting · {done} reviewed this session</div>
      </PageHead>
      <Triage onApplied={() => { load(); }} />
      {!cur ? <Empty>Queue empty. Nothing needs a human right now.</Empty> : (
        <div className="grid lg:grid-cols-[1fr_1fr] gap-6">
          <div className="panel p-5 space-y-3">
            <Photo url={cur.item.image_url} alt={cur.item.title} className="w-full h-80 rounded-xl !object-contain" />
            <div className="display text-2xl">{cur.item.title}</div>
            <div className="text-sm text-ink-2" dangerouslySetInnerHTML={{ __html: sanitize(cur.item.description) }} />
            <div className="flex flex-wrap gap-1.5">{Object.entries(cur.item.attributes).map(([k, v]) => <span key={k} className="tag border-ink/20">{k}: {v}</span>)}</div>
            <div className="flex gap-2 pt-2">
              <button className="btn-ink flex-1 justify-center" onClick={() => act("approve")}>Approve <kbd className="mono text-[10px] opacity-60">A</kbd></button>
              <button className="btn-signal flex-1 justify-center" onClick={() => act("quarantine")}>Quarantine <kbd className="mono text-[10px] opacity-60">Q</kbd></button>
            </div>
            <p className="text-xs text-ink-3">Your decisions become the human labels used to calibrate the judge and the thresholds.</p>
          </div>
          <div className="panel p-5">{cur.card && <TrustCardView card={cur.card} />}</div>
        </div>
      )}
    </div>
  );
}

/** AI triage: the agent summarises the queue and recommends, then the LangGraph run PAUSES until the
 *  reviewer submits decisions here; submitting resumes it and applies them. */
function Triage({ onApplied }: { onApplied: () => void }) {
  const [s, setS] = useState<{ thread_id: string; cases: TriageCase[] } | null>(null);
  const [dec, setDec] = useState<Record<string, "approve" | "quarantine">>({});
  const [res, setRes] = useState<{ applied: unknown[]; agreement_rate: number | null } | null>(null);
  const [busy, setBusy] = useState(false);

  async function start() {
    setBusy(true); setRes(null); setDec({});
    setS(await post<{ thread_id: string; cases: TriageCase[] }>("/review/triage", { limit: 8 }));
    setBusy(false);
  }
  async function submit() {
    if (!s) return;
    setBusy(true);
    setRes(await post(`/review/triage/${s.thread_id}`, { decisions: dec }));
    setS(null); setBusy(false); onApplied();
  }
  const pick = (id: string, v: "approve" | "quarantine") => setDec((d) => ({ ...d, [id]: v }));

  return (
    <section className="panel p-4 mb-6">
      <div className="flex items-center justify-between gap-3">
        <div>
          <div className="eyebrow">AI triage · human in the loop</div>
          <div className="text-xs text-ink-3">The triage agent summarises each case and recommends; nothing is applied until you decide.</div>
        </div>
        {!s && <button className="btn-ink" disabled={busy} onClick={start}>{busy ? "Summarising…" : "Triage the queue"}</button>}
      </div>
      {res && <div className="mt-2 text-sm">Applied {res.applied.length} decision(s){res.agreement_rate !== null && <> · you agreed with the agent on <b>{Math.round(res.agreement_rate * 100)}%</b></>}.</div>}
      {s && (
        <div className="mt-3 space-y-2">
          {s.cases.length === 0 && <div className="text-sm text-ink-3">Nothing to triage.</div>}
          {s.cases.map((c) => (
            <div key={c.item_id} className="rounded-lg border border-rule p-2 flex gap-3 items-center">
              <div className="min-w-0 flex-1">
                <div className="text-sm font-medium truncate">{c.title} <span className="mono text-[10px] text-ink-3">{c.item_id} · trust {c.trust}</span></div>
                <div className="text-xs text-ink-2">{c.summary}</div>
                <div className="mono text-[10px] text-ink-3">agent suggests <b>{c.recommendation}</b> ({Math.round(c.confidence * 100)}%) · {c.policy}</div>
              </div>
              {(["approve", "quarantine"] as const).map((v) => (
                <button key={v} onClick={() => pick(c.item_id, v)}
                  className={`tag !text-xs !px-2 !py-1 ${dec[c.item_id] === v ? (v === "approve" ? "bg-verified text-white border-verified" : "bg-signal text-white border-signal") : "border-ink/20"}`}>{v}</button>
              ))}
            </div>
          ))}
          {s.cases.length > 0 && (
            <button className="btn-signal" disabled={busy || Object.keys(dec).length === 0} onClick={submit}>
              Submit {Object.keys(dec).length} decision(s) → resume the agent
            </button>
          )}
        </div>
      )}
    </section>
  );
}

/** Show seller HTML safely: strip tags but REVEAL hidden spans so reviewers see what the AI would read. */
function sanitize(html: string) {
  const d = document.createElement("div");
  d.innerHTML = html;
  d.querySelectorAll("script,style,iframe").forEach((n) => n.remove());
  d.querySelectorAll("[style]").forEach((n) => {
    const s = (n as HTMLElement).getAttribute("style") ?? "";
    if (/display\s*:\s*none|font-size\s*:\s*(0|1px)|color\s*:\s*(#fff|white)/i.test(s)) {
      (n as HTMLElement).setAttribute("style", "background:#e2471f22;outline:1px dashed #e2471f;color:#b3261e");
      (n as HTMLElement).title = "hidden from shoppers";
    } else (n as HTMLElement).removeAttribute("style");
  });
  d.querySelectorAll("*").forEach((n) => [...n.attributes].forEach((a) => a.name !== "style" && a.name !== "title" && n.removeAttribute(a.name)));
  return d.innerHTML;
}
