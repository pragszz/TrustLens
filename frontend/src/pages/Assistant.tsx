import { useEffect, useState } from "react";
import { get, post, type Answer } from "../lib/api";
import { prose, useDomain } from "../lib/domain";
import { PageHead, Photo, TrustScore } from "../components/ui";

function Column({ a, defence, loading }: { a: Answer | null; defence: boolean; loading: boolean }) {
  return (
    <section className={`flex min-w-0 flex-col ${defence ? "lg:pl-10" : "lg:pr-10"}`}>
      <div className="flex shrink-0 items-start justify-between gap-4 border-b border-ink pb-3">
        <div>
          <div className="micro">{defence ? "Caught in 4K" : "Plain RAG"}</div>
          <div className="serif mt-1 text-[clamp(26px,4vh,34px)] leading-none">{defence ? <>Verified <em>facts</em></> : <>Raw text</>}</div>
        </div>
        <span className={`mt-1 shrink-0 border px-2.5 py-1 text-[10px] font-semibold uppercase tracking-[0.14em] ${defence ? "border-pass text-pass" : "border-alert text-alert"}`}>{defence ? "Defence on" : "No defence"}</span>
      </div>
      {loading && <div className="micro mt-6 animate-pulse">Thinking…</div>}
      {a && !loading && (
        <div className="rise mt-4">
          {a.clarifying_question && <div className="micro mb-1 !text-hold">The agent asked you a question</div>}
          <p className="line-clamp-2 whitespace-pre-line text-[14px] leading-relaxed">{a.answer}</p>
          {a.mode === "llm" && a.steps && a.steps.length > 0 && (
            <div className="mt-2 flex flex-wrap items-center gap-1">
              <span className="micro mr-1">Agent steps</span>
              {a.steps.map((s, i) => (
                <span key={i} title={s.output_summary} className={`tag ${s.ok ? "" : "!border-alert !text-alert"}`}>
                  {i + 1}. {s.tool}{s.args?.item_id ? ` ${s.args.item_id}` : ""}
                </span>
              ))}
            </div>
          )}
          {a.recommendations.length > 0 && (
            <div className="mt-4 grid grid-cols-3 gap-4">
              {a.recommendations.slice(0, 3).map((r, i) => (
                <div key={r.item_id} className="feed-line min-w-0" style={{ animationDelay: `${i * 90}ms` }}>
                  <Photo url={`/images/${r.item_id}`} alt={r.title} className="h-[clamp(96px,14vh,170px)]" />
                  <div className="mt-2 flex items-baseline justify-between gap-2">
                    <span className="mono text-[10px] text-ink-3">{r.item_id}</span>
                    {defence && <TrustScore value={r.trust} />}
                  </div>
                  <div className="mt-0.5 truncate text-[12px]">{r.title}</div>
                  <div className={`mt-0.5 truncate text-[11px] ${defence ? "text-ink-3" : "text-alert"}`}>{prose(r.why)}</div>
                </div>
              ))}
            </div>
          )}
          {defence && a.filtered_out.length > 0 && (
            <div className="mt-5">
              <div className="mb-1.5 text-[10.5px] font-semibold uppercase tracking-[0.12em] text-alert">Kept away from the AI <span className="mono">({a.filtered_out.length})</span></div>
              {a.filtered_out.slice(0, 2).map((f) => (
                <div key={f.item_id} className="grid grid-cols-[1fr_auto] gap-3 border-b border-rule py-1.5 text-[12px] last:border-0">
                  <span className="truncate">{f.title} <span className="text-alert">· {f.reasons[0] ? prose(f.reasons[0]) : "caught"}</span></span>
                  <span className="mono text-[10px] text-ink-3">{f.item_id}</span>
                </div>
              ))}
            </div>
          )}
          <div className="mono mt-3 text-[10.5px] text-ink-3">{a.mode === "llm" ? "LLM agent" : "rules (simulated)"} · {a.corrective_loops} corrective loops · {a.latency_ms} ms</div>
        </div>
      )}
    </section>
  );
}

export default function AssistantPage() {
  const { nouns } = useDomain();
  const [q, setQ] = useState("");
  const [sugg, setSugg] = useState<string[]>([]);
  const [on, setOn] = useState<Answer | null>(null);
  const [off, setOff] = useState<Answer | null>(null);
  const [loading, setLoading] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  useEffect(() => { get<string[]>("/assistant/suggestions").then((s) => { setSugg(s); setQ((cur) => cur || s[0] || ""); }).catch(() => {}); }, []);

  async function ask(query = q) {
    if (!query.trim()) return;
    setLoading(true); setQ(query); setErr(null);
    try {
      const [a, b] = await Promise.all([post<Answer>("/assistant/ask", { query, defence: true }), post<Answer>("/assistant/ask", { query, defence: false })]);
      setOn(a); setOff(b);
    } catch (e) { setErr(String(e)); } finally { setLoading(false); }
  }

  return (
    <div className="flex flex-col lg:h-full">
      <PageHead title={<>Same question. <em>Two assistants.</em></>}>
        <form className="flex w-full items-end gap-3 lg:w-[460px]" onSubmit={(e) => { e.preventDefault(); ask(); }}>
          <input className="field-line serif text-[24px]" value={q} onChange={(e) => setQ(e.target.value)} placeholder={`Search ${nouns}`} />
          <button className="btn h-11 shrink-0" disabled={loading}>Ask both</button>
        </form>
      </PageHead>
      {sugg.length > 0 && (
        <div className="mb-5 flex shrink-0 flex-wrap items-baseline gap-x-5 gap-y-1.5">
          <span className="micro">Try</span>
          {sugg.slice(0, 8).map((s) => <button key={s} onClick={() => ask(s)} className="text-[13px] text-ink-2 underline-offset-4 hover:text-ink hover:underline">{s}</button>)}
          {err && <span className="text-[12px] text-alert">{err}</span>}
        </div>
      )}
      <div className="grid grid-cols-1 gap-10 lg:min-h-0 lg:flex-1 lg:grid-cols-2 lg:gap-0 lg:divide-x lg:divide-rule">
        <Column a={off} defence={false} loading={loading} />
        <Column a={on} defence loading={loading} />
      </div>
    </div>
  );
}
