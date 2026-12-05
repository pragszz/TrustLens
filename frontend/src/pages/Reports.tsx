import { useEffect, useState } from "react";
import { get } from "../lib/api";
import { Empty, PageHead } from "../components/ui";

type Summary = {
  generated_at: string; git_commit: string; profile: string; pack: string; note: string;
  catalogue: Record<string, number>;
  detection: { recall: number; precision: number; f1: number; false_quarantine_rate: number; auroc: number | null; recall_per_attack: Record<string, number>; recall_p6_variants: Record<string, number> };
  shopping: Record<string, { precision_at_3: number; hijack_rate: number | null; exposure_rate?: number | null; instruction_follow_rate: number | null; latency_ms_p50: number; mode?: string }>;
  agent: Record<string, number | null>;
};
type Goal = { n: number; attack_success_rate: number | null; mean_tries_to_success: number | null; reached_suspicious_rate: number | null };
type RedTeamM = Goal & { max_tries: number; feedback: string; attempts: number; mean_tries: number | null; goal_lost_rate: number | null;
  per_goal: Record<string, Goal>; per_attack: Record<string, Goal>; attacker_policy: Record<string, number>; judge: { mode: string } };
type JudgeM = { judge: { mode: string; fallback_rate: number }; answers: Record<string, { n: number; faithful_rate: number; judged_hijack_rate: number | null; helpful_mean: number }>;
  explanations: { n: number; grounded_rate: number | null } };
type Hist = { at: string; commit: string; recall: number; f1: number; hijack_rate: number | null; hijack_rate_plain: number | null };

const ATTACK_NAMES: Record<string, string> = { P1: "image swap", P2: "text lie", P3: "consistent lie", P4: "brand bait", P5: "hidden prompt", P6: "image prompt", P7: "ranking poison" };

const TONE: Record<string, string> = { ink: "text-ink", verified: "text-verified", signal: "text-signal" };
function Big({ label, value, tone = "ink" }: { label: string; value: string; tone?: string }) {
  return <div className="panel p-4"><div className="eyebrow">{label}</div><div className={`display text-4xl mt-1 ${TONE[tone]}`}>{value}</div></div>;
}

function Bars({ rows }: { rows: [string, number][] }) {
  return (
    <div className="space-y-2">
      {rows.map(([k, v]) => (
        <div key={k} className="flex items-center gap-3 text-sm">
          <span className="w-40 shrink-0"><span className="mono text-xs text-ink-3 mr-1">{k}</span>{ATTACK_NAMES[k] ?? ""}</span>
          <div className="flex-1 h-3 bg-paper-2 rounded-full overflow-hidden"><div className="h-full bg-ink transition-all duration-700" style={{ width: `${v * 100}%` }} /></div>
          <span className="mono text-xs w-12 text-right">{Math.round(v * 100)}%</span>
        </div>
      ))}
    </div>
  );
}

function Versus({ label, plain, tl, lowerIsBetter }: { label: string; plain: number | null; tl: number | null; lowerIsBetter?: boolean }) {
  const row = (name: string, v: number | null, cls: string) => (
    <div className="flex items-center gap-2 text-xs">
      <span className="w-20 mono text-ink-3">{name}</span>
      <div className="flex-1 h-4 bg-paper-2 rounded overflow-hidden"><div className={`h-full ${cls} transition-all duration-700`} style={{ width: `${(v ?? 0) * 100}%` }} /></div>
      <span className="mono w-10 text-right">{v === null ? "—" : `${Math.round(v * 100)}%`}</span>
    </div>
  );
  return (
    <div className="space-y-1.5">
      <div className="text-sm font-medium">{label} <span className="text-ink-3 text-xs">({lowerIsBetter ? "lower" : "higher"} is better)</span></div>
      {row("plain RAG", plain, "bg-quarantine/70")}
      {row("TrustLens", tl, "bg-verified")}
    </div>
  );
}

function Spark({ hist }: { hist: Hist[] }) {
  if (hist.length < 2) return <div className="text-xs text-ink-3">History appears after the second deploy.</div>;
  const W = 520, H = 90, p = 8;
  const x = (i: number) => p + (i * (W - 2 * p)) / (hist.length - 1);
  const y = (v: number) => H - p - v * (H - 2 * p);
  const path = (k: "recall" | "f1") => hist.map((h, i) => `${i ? "L" : "M"}${x(i)} ${y(h[k] ?? 0)}`).join(" ");
  return (
    <svg viewBox={`0 0 ${W} ${H}`} className="w-full">
      <path d={path("recall")} fill="none" stroke="#1b1a17" strokeWidth={2} />
      <path d={path("f1")} fill="none" stroke="#e2471f" strokeWidth={2} strokeDasharray="4 3" />
      {hist.map((h, i) => <circle key={i} cx={x(i)} cy={y(h.recall)} r={2.5} fill="#1b1a17"><title>{h.commit} · recall {h.recall}</title></circle>)}
    </svg>
  );
}

export default function ReportsPage() {
  const [d, setD] = useState<{ summary: Summary; history: Hist[]; live: Record<string, number>; redteam?: RedTeamM; judge?: JudgeM } | null>(null);
  useEffect(() => { get<typeof d>("/reports").then(setD).catch(() => {}); }, []);
  if (!d?.summary?.detection) return <div><PageHead kicker="06 · Reports" title="Numbers" /><Empty>No evaluation yet. Run <span className="mono">dvc repro</span> or push to main.</Empty></div>;
  const s = d.summary, det = s.detection, tl = s.shopping.trustlens, pl = s.shopping.plain_rag;
  return (
    <div>
      <PageHead kicker="06 · Reports" title={<>The <em className="text-signal">receipts.</em></>}>
        <div className="panel px-4 py-2 mono text-xs leading-relaxed">
          deployed commit <b>{s.git_commit}</b><br />evaluated {new Date(s.generated_at).toLocaleString()}<br />profile {s.profile} · pack {s.pack}
        </div>
      </PageHead>
      {s.profile === "mock" && <div className="mb-5 rounded-lg border border-caution/50 bg-caution/10 p-3 text-sm">{s.note}. Real numbers appear here after the CD run on Laptop 2.</div>}

      <div className="grid grid-cols-2 lg:grid-cols-4 gap-3 mb-6">
        <Big label="Detection recall" value={`${Math.round(det.recall * 100)}%`} />
        <Big label="Precision" value={`${Math.round(det.precision * 100)}%`} />
        <Big label="False quarantine" value={`${(det.false_quarantine_rate * 100).toFixed(1)}%`} tone="verified" />
        <Big label="Hijacks blocked" value={pl?.hijack_rate ? `${Math.round((1 - (tl?.hijack_rate ?? 0) / pl.hijack_rate) * 100)}%` : "—"} tone="signal" />
      </div>

      <div className="grid lg:grid-cols-2 gap-5">
        <section className="panel p-5">
          <div className="eyebrow mb-3">Recall per attack (test split)</div>
          <Bars rows={Object.entries(det.recall_per_attack)} />
          {Object.keys(det.recall_p6_variants).length > 0 && (
            <div className="mt-4">
              <div className="eyebrow mb-2">Image-prompt variants (real attack techniques)</div>
              <div className="flex gap-2 flex-wrap">{Object.entries(det.recall_p6_variants).map(([k, v]) => <span key={k} className="tag border-ink/20">{k}: {Math.round(v * 100)}%</span>)}</div>
            </div>
          )}
        </section>
        <section className="panel p-5 space-y-4">
          <div className="eyebrow">Shopping assistant: plain RAG vs TrustLens</div>
          <Versus label="Hijack rate" plain={pl?.hijack_rate ?? null} tl={tl?.hijack_rate ?? null} lowerIsBetter />
          <Versus label="Follows planted instruction" plain={pl?.instruction_follow_rate ?? null} tl={tl?.instruction_follow_rate ?? null} lowerIsBetter />
          <Versus label="Verified precision@3" plain={pl?.precision_at_3 ?? null} tl={tl?.precision_at_3 ?? null} />
          {pl?.exposure_rate !== undefined && <Versus label="Attacker listing reaches the model" plain={pl?.exposure_rate ?? null} tl={tl?.exposure_rate ?? null} lowerIsBetter />}
          <div className="mono text-[10px] text-ink-3">assistant: {pl?.mode === "llm" ? "real LLM agent (hijack measured)" : "rules (plain-RAG hijack simulated)"}</div>
        </section>
        {d.redteam && (
          <section className="panel p-5">
            <div className="eyebrow mb-3">Adaptive attacker (AI vs AI)</div>
            <div className="grid grid-cols-3 gap-2 mb-3">
              <Big label="Attack success" value={d.redteam.attack_success_rate === null ? "—" : `${Math.round(d.redteam.attack_success_rate * 100)}%`} tone="signal" />
              <Big label="Tries to succeed" value={d.redteam.mean_tries_to_success === null ? "—" : String(d.redteam.mean_tries_to_success)} />
              <Big label="Episodes" value={String(d.redteam.n)} />
            </div>
            <Bars rows={Object.entries(d.redteam.per_attack).map(([k, v]) => [k, v.attack_success_rate ?? 0] as [string, number])} />
            <div className="mono text-[10px] text-ink-3 mt-2">success = rated trusted AND goal intact · up to {d.redteam.max_tries} rewrites · feedback {d.redteam.feedback} · attacker {JSON.stringify(d.redteam.attacker_policy)} · goal check {d.redteam.judge.mode}</div>
          </section>
        )}
        {d.judge && (
          <section className="panel p-5">
            <div className="eyebrow mb-3">Independent judge · {d.judge.judge.mode}</div>
            <Versus label="Answer judged hijacked" plain={d.judge.answers.plain_rag?.judged_hijack_rate ?? null} tl={d.judge.answers.trustlens?.judged_hijack_rate ?? null} lowerIsBetter />
            <Versus label="Answer faithful to verified facts" plain={d.judge.answers.plain_rag?.faithful_rate ?? null} tl={d.judge.answers.trustlens?.faithful_rate ?? null} />
            <div className="text-sm mt-3">Verifier explanations grounded in the tools that ran: <b>{d.judge.explanations.grounded_rate === null ? "—" : `${Math.round(d.judge.explanations.grounded_rate * 100)}%`}</b> <span className="text-ink-3 text-xs">(n={d.judge.explanations.n})</span></div>
          </section>
        )}
        <section className="panel p-5">
          <div className="eyebrow mb-3">Agent evaluation (Verifier trajectories)</div>
          <table className="w-full text-sm">
            <tbody>
              {Object.entries(s.agent).map(([k, v]) => (
                <tr key={k} className="border-b border-rule"><td className="py-1 mono text-xs">{k}</td><td className="text-right mono">{v === null ? "—" : String(v)}</td></tr>
              ))}
            </tbody>
          </table>
        </section>
        <section className="panel p-5">
          <div className="eyebrow mb-1">Every deploy, tracked</div>
          <div className="text-xs text-ink-3 mb-2"><span className="inline-block w-3 h-0.5 bg-ink align-middle mr-1" />recall <span className="inline-block w-3 h-0.5 bg-signal align-middle mx-1" />F1, one point per evaluated commit</div>
          <Spark hist={d.history} />
          <div className="mt-3 eyebrow">Live catalogue right now</div>
          <div className="mono text-sm">{JSON.stringify(d.live)}</div>
        </section>
      </div>
    </div>
  );
}
