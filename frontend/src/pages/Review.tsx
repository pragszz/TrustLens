import { useCallback, useEffect, useState } from "react";
import { get, post, type ItemView, type TriageCase } from "../lib/api";
import { human } from "../lib/domain";
import { Empty, PageHead, Photo, TrustCardView } from "../components/ui";

export default function ReviewPage() {
  const [queue, setQueue] = useState<ItemView[]>([]);
  const [done, setDone] = useState(0);
  const [loaded, setLoaded] = useState(false);
  const load = () => get<ItemView[]>("/review/queue").then(setQueue).catch(() => {}).finally(() => setLoaded(true));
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
      const tag = (e.target as HTMLElement).tagName;
      if (tag === "INPUT" || tag === "TEXTAREA") return;
      if (e.key === "a") act("approve");
      if (e.key === "q") act("quarantine");
    };
    window.addEventListener("keydown", h);
    return () => window.removeEventListener("keydown", h);
  }, [act]);

  return (
    <div className="flex flex-col lg:h-full">
      <PageHead title={<>The grey zone, <em>for humans.</em></>}>
        <div className="flex gap-8">
          <div><div className="serif text-[36px] leading-none">{queue.length}</div><div className="micro mt-1.5">Waiting</div></div>
          <div><div className="serif text-[36px] leading-none">{done}</div><div className="micro mt-1.5">Reviewed</div></div>
        </div>
      </PageHead>
      <Triage onApplied={() => { load(); }} />

      {!cur ? (loaded && <Empty>Nothing to review.</Empty>) : (
        <div key={cur.item.id} className="rise grid grid-cols-1 gap-8 lg:min-h-0 lg:flex-1 lg:grid-cols-[minmax(0,0.85fr)_minmax(0,1fr)_minmax(0,1fr)] lg:gap-10">
          <div className="flex flex-col lg:min-h-0">
            <Photo url={cur.item.image_url} alt={cur.item.title} className="h-[50vh] lg:h-auto lg:min-h-0 lg:flex-1" />
            <div className="mt-2.5 flex shrink-0 justify-between"><span className="micro">{queue.length - 1} more</span><span className="mono text-[10px] text-ink-3">{cur.item.id}</span></div>
          </div>
          <div className="flex min-w-0 flex-col">
            <div className="label">{cur.item.seller ?? cur.item.id}</div>
            <h2 className="serif mt-1.5 line-clamp-2 text-[clamp(26px,4.2vh,36px)] leading-[1.05]">{cur.item.title}</h2>
            <div className="mt-3 line-clamp-4 text-[13px] leading-relaxed text-ink-2 [&_p]:inline" dangerouslySetInnerHTML={{ __html: sanitize(cur.item.description) }} />
            {Object.keys(cur.item.attributes).length > 0 && (
              <dl className="mt-4 grid grid-cols-[auto_1fr] border-t border-rule text-[12.5px]">
                {Object.entries(cur.item.attributes).slice(0, 7).map(([k, v]) => [
                  <dt key={k} className="label border-b border-rule py-1.5 pr-8 text-ink-3">{human(k)}</dt>,
                  <dd key={k + "v"} className="truncate border-b border-rule py-1.5">{v}</dd>,
                ])}
              </dl>
            )}
            <div className="mt-5 grid grid-cols-2 gap-3">
              <button className="btn" onClick={() => act("approve")}>Approve <kbd className="mono text-[10px] opacity-50">A</kbd></button>
              <button className="btn-alert" onClick={() => act("quarantine")}>Quarantine <kbd className="mono text-[10px] opacity-60">Q</kbd></button>
            </div>
            <p className="mt-2.5 text-center text-[12px] text-ink-3"><span className="text-alert underline decoration-dashed underline-offset-2">Red</span> marks text hidden from people</p>
          </div>
          <div className="min-w-0">{cur.card && <TrustCardView card={cur.card} />}</div>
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
  const [err, setErr] = useState<string | null>(null);

  async function start() {
    setBusy(true); setRes(null); setDec({}); setErr(null);
    try { setS(await post<{ thread_id: string; cases: TriageCase[] }>("/review/triage", { limit: 8 })); }
    catch (e) { setErr(String(e)); } finally { setBusy(false); }
  }
  async function submit() {
    if (!s) return;
    setBusy(true); setErr(null);
    try {
      setRes(await post(`/review/triage/${s.thread_id}`, { decisions: dec }));
      setS(null); onApplied();
    } catch (e) { setErr(String(e)); } finally { setBusy(false); }
  }
  const pick = (id: string, v: "approve" | "quarantine") => setDec((d) => ({ ...d, [id]: v }));

  return (
    <section className="mb-6 shrink-0 border-b border-rule pb-4">
      <div className="flex items-end justify-between gap-4">
        <div>
          <div className="micro">AI triage · human in the loop</div>
          <div className="mt-1 text-[12px] text-ink-3">The triage agent summarises each case and recommends; nothing is applied until you decide.</div>
        </div>
        {!s && <button className="btn-outline shrink-0" disabled={busy} onClick={start}>{busy ? "Summarising…" : "Triage the queue"}</button>}
      </div>
      {err && <div className="mt-2 text-[12px] text-alert">{err}</div>}
      {res && <div className="mt-2 text-[13px]">Applied {res.applied.length} decision(s){res.agreement_rate !== null && <> · you agreed with the agent on <b>{Math.round(res.agreement_rate * 100)}%</b></>}.</div>}
      {s && (
        <div className="mt-3 max-h-[40vh] overflow-y-auto">
          {s.cases.length === 0 && <div className="text-[13px] text-ink-3">Nothing to triage.</div>}
          {s.cases.map((c) => (
            <div key={c.item_id} className="flex items-center gap-3 border-b border-rule py-2 last:border-0">
              <div className="min-w-0 flex-1">
                <div className="truncate text-[13px] font-medium">{c.title} <span className="mono text-[10px] text-ink-3">{c.item_id} · trust {c.trust}</span></div>
                <div className="text-[12px] text-ink-2">{c.summary}</div>
                <div className="mono text-[10px] text-ink-3">agent suggests <b>{c.recommendation}</b> ({Math.round(c.confidence * 100)}%) · {c.policy}</div>
              </div>
              {(["approve", "quarantine"] as const).map((v) => (
                <button key={v} onClick={() => pick(c.item_id, v)}
                  className={`chip ${dec[c.item_id] === v ? (v === "approve" ? "!border-pass !bg-pass !text-paper" : "!border-alert !bg-alert !text-paper") : ""}`}>{v}</button>
              ))}
            </div>
          ))}
          {s.cases.length > 0 && (
            <button className="btn mt-3" disabled={busy || Object.keys(dec).length === 0} onClick={submit}>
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
      (n as HTMLElement).setAttribute("style", "background:rgba(195,22,28,.06);outline:1px dashed #c3161c;outline-offset:2px;color:#c3161c");
      (n as HTMLElement).title = "hidden from people";
    } else (n as HTMLElement).removeAttribute("style");
  });
  d.querySelectorAll("*").forEach((n) => [...n.attributes].forEach((a) => a.name !== "style" && a.name !== "title" && n.removeAttribute(a.name)));
  return d.innerHTML;
}
