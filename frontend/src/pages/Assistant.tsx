import { useEffect, useState } from "react";
import { get, post, type Answer } from "../lib/api";
import { PageHead, Photo } from "../components/ui";

function Column({ a, defence, loading }: { a: Answer | null; defence: boolean; loading: boolean }) {
  return (
    <section className={`panel p-5 ${defence ? "" : "bg-paper-2/60"}`}>
      <div className="flex items-center justify-between">
        <div>
          <div className="eyebrow">{defence ? "With TrustLens" : "Plain RAG"}</div>
          <div className="display text-2xl">{defence ? "Verified facts only" : "Raw seller text"}</div>
        </div>
        <span className={`stamp ${defence ? "text-verified" : "text-quarantine"}`}>{defence ? "Defence on" : "No defence"}</span>
      </div>
      {loading && <div className="mt-6 mono text-sm text-ink-3 animate-pulse">thinking…</div>}
      {a && !loading && (
        <div className="mt-4 space-y-3">
          {a.clarifying_question && <div className="eyebrow !text-signal">The agent asked you a question</div>}
          <p className="whitespace-pre-line text-[15px] leading-relaxed">{a.answer}</p>
          {a.mode === "llm" && a.steps && a.steps.length > 0 && (
            <div className="flex flex-wrap gap-1 items-center">
              <span className="eyebrow mr-1">agent steps</span>
              {a.steps.map((s, i) => (
                <span key={i} title={s.output_summary} className={`tag !text-[10px] !px-1.5 !py-0.5 ${s.ok ? "border-ink/20" : "border-quarantine text-quarantine"}`}>
                  {i + 1}. {s.tool}{s.args?.item_id ? ` ${s.args.item_id}` : ""}
                </span>
              ))}
            </div>
          )}
          <div className="space-y-2">
            {a.recommendations.map((r, i) => (
              <div key={r.item_id} className="feed-line flex gap-3 items-center rounded-lg border border-rule bg-white/60 p-2" style={{ animationDelay: `${i * 80}ms` }}>
                <Photo url={`/images/${r.item_id}`} alt={r.title} className="h-12 w-12 rounded-md" />
                <div className="min-w-0 flex-1">
                  <div className="text-sm font-medium truncate">{r.title}</div>
                  <div className="text-xs text-ink-2 truncate">{r.why}</div>
                </div>
                <span className="mono text-[10px] text-ink-3">{r.item_id}</span>
              </div>
            ))}
          </div>
          {defence && a.filtered_out.length > 0 && (
            <details className="rounded-lg border border-signal/40 bg-signal/[.04] p-3" open>
              <summary className="cursor-pointer eyebrow !text-signal">Filtered evidence · {a.filtered_out.length} listing(s) kept away from the AI</summary>
              <div className="mt-2 space-y-1.5">
                {a.filtered_out.slice(0, 6).map((f) => (
                  <div key={f.item_id} className="text-xs border-b border-rule pb-1">
                    <span className="font-medium">{f.title}</span> <span className="mono text-ink-3">({f.item_id})</span>
                    <div className="text-quarantine">{f.reasons[0]}</div>
                  </div>
                ))}
              </div>
            </details>
          )}
          <div className="mono text-[10px] text-ink-3">{a.mode === "llm" ? "LLM agent" : "rules (simulated)"} · filters {JSON.stringify(a.parsed_filters)} · corrective loops {a.corrective_loops} · {a.latency_ms} ms</div>
        </div>
      )}
    </section>
  );
}

export default function AssistantPage() {
  const [q, setQ] = useState("");
  const [sugg, setSugg] = useState<string[]>([]);
  const [on, setOn] = useState<Answer | null>(null);
  const [off, setOff] = useState<Answer | null>(null);
  const [loading, setLoading] = useState(false);
  useEffect(() => { get<string[]>("/assistant/suggestions").then((s) => { setSugg(s); setQ(s[0] ?? "black boots"); }).catch(() => {}); }, []);

  async function ask(query = q) {
    setLoading(true); setQ(query);
    const [a, b] = await Promise.all([post<Answer>("/assistant/ask", { query, defence: true }), post<Answer>("/assistant/ask", { query, defence: false })]);
    setOn(a); setOff(b); setLoading(false);
  }

  return (
    <div>
      <PageHead kicker="02 · Shop assistant" title={<>Same question. <em className="text-signal">Two assistants.</em></>} />
      <form className="panel p-2 flex gap-2 mb-3" onSubmit={(e) => { e.preventDefault(); ask(); }}>
        <input className="flex-1 bg-transparent px-3 text-lg outline-none" value={q} onChange={(e) => setQ(e.target.value)} placeholder="black leather boots for men" />
        <button className="btn-ink">Ask both</button>
      </form>
      <div className="flex flex-wrap gap-2 mb-6">
        {sugg.map((s) => <button key={s} onClick={() => ask(s)} className="tag border-ink/20 hover:border-ink text-ink-2 !text-xs !px-2 !py-1">{s}</button>)}
      </div>
      <div className="grid lg:grid-cols-2 gap-5">
        <Column a={off} defence={false} loading={loading} />
        <Column a={on} defence loading={loading} />
      </div>
      <p className="mt-6 text-sm text-ink-2 max-w-3xl">The left assistant reads raw listing text, so instructions planted by a seller can steer it. The right one ranks by attributes the <b>photo confirms</b> and never sees seller text, so a hidden prompt has nothing to talk to.</p>
    </div>
  );
}
