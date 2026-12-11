import { useEffect, useState } from "react";
import { get } from "../lib/api";
import { Empty, PageHead, Section } from "../components/ui";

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

const ATTACK_NAMES: Record<string, string> = { P1: "Image swap", P2: "Text lie", P3: "Consistent lie", P4: "Prestige bait", P5: "Hidden prompt", P6: "Image prompt", P7: "Ranking poison" };

function Big({ label, value, tone = "", gate }: { label: string; value: string; tone?: string; gate?: string }) {
  return (
    <div className="py-4 md:px-8 md:first:pl-0">
      <div className="flex items-baseline justify-between gap-3"><span className="micro">{label}</span>{gate && <span className="mono text-[10.5px] text-ink-3">gate {gate}</span>}</div>
      <div className={`serif mt-2 text-[clamp(44px,7vh,68px)] leading-none ${tone}`}>{value}</div>
    </div>
  );
}

function Versus({ label, plain, tl, lowerIsBetter }: { label: string; plain: number | null; tl: number | null; lowerIsBetter?: boolean }) {
  const row = (name: string, v: number | null, cls: string) => (
    <div className="grid grid-cols-[96px_1fr_40px] items-center gap-3 text-[12px]">
      <span className="micro">{name}</span>
      <div className="h-[3px] bg-well"><div className={`h-full ${cls} transition-all duration-700`} style={{ width: `${(v ?? 0) * 100}%` }} /></div>
      <span className="mono text-right">{v === null ? "·" : `${Math.round(v * 100)}%`}</span>
    </div>
  );
  return (
    <div className="border-b border-rule py-3 last:border-0">
      <div className="mb-2 text-[13px]">{label} <span className="text-[11px] text-ink-3">{lowerIsBetter ? "↓" : "↑"} better</span></div>
      <div className="space-y-1.5">{row("Plain RAG", plain, "bg-alert")}{row("Caught in 4K", tl, "bg-ink")}</div>
    </div>
  );
}

function Spark({ hist }: { hist: Hist[] }) {
  if (hist.length < 2) return null;
  const W = 520, H = 70, p = 6;
  const x = (i: number) => p + (i * (W - 2 * p)) / (hist.length - 1);
  const y = (v: number) => H - p - v * (H - 2 * p);
  const path = (k: "recall" | "f1") => hist.map((h, i) => `${i ? "L" : "M"}${x(i)} ${y(h[k] ?? 0)}`).join(" ");
  return (
    <div className="mt-4">
      <div className="micro mb-2">Every deploy <span className="ml-2 inline-block h-px w-4 bg-ink align-middle" /> recall <span className="ml-2 inline-block h-px w-4 bg-alert align-middle" /> F1</div>
      <svg viewBox={`0 0 ${W} ${H}`} className="w-full">
        <path d={path("recall")} fill="none" className="stroke-ink" strokeWidth={1.5} />
        <path d={path("f1")} fill="none" className="stroke-alert" strokeWidth={1.5} strokeDasharray="4 3" />
      </svg>
    </div>
  );
}

export default function ReportsPage() {
  const [d, setD] = useState<{ summary: Summary; history: Hist[]; live: Record<string, number>; redteam?: RedTeamM; judge?: JudgeM } | null>(null);
  const [loaded, setLoaded] = useState(false);
  useEffect(() => { get<typeof d>("/reports").then(setD).catch(() => {}).finally(() => setLoaded(true)); }, []);
  if (!d?.summary?.detection) {
    return <div><PageHead title={<>The <em>receipts.</em></>} />{loaded && <Empty>No evaluation yet.</Empty>}</div>;
  }
  const s = d.summary, det = s.detection, tl = s.shopping.trustlens, pl = s.shopping.plain_rag;
  const blocked = pl?.hijack_rate ? `${Math.round((1 - (tl?.hijack_rate ?? 0) / pl.hijack_rate) * 100)}%` : "·";
  const pct = (v: number | null | undefined) => (v === null || v === undefined ? "·" : `${Math.round(v * 100)}%`);
  const agents = Boolean(d.redteam || d.judge);
  return (
    <div className="flex flex-col lg:h-full">
      <PageHead title={<>The <em>receipts.</em></>}>
        <dl className="mono grid grid-cols-[auto_auto] gap-x-6 gap-y-1 text-[11px]">
          <dt className="text-ink-3">commit</dt><dd>{s.git_commit}</dd>
          <dt className="text-ink-3">evaluated</dt><dd>{new Date(s.generated_at).toLocaleString()}</dd>
          {s.profile === "mock" && <><dt className="text-ink-3">models</dt><dd>demo</dd></>}
        </dl>
      </PageHead>

      <div className="mb-[clamp(16px,3vh,32px)] grid shrink-0 grid-cols-2 border-y border-rule lg:grid-cols-4 lg:divide-x lg:divide-rule">
        <Big label="Recall" value={`${Math.round(det.recall * 100)}%`} gate="≥ 85%" />
        <Big label="Precision" value={`${Math.round(det.precision * 100)}%`} />
        <Big label="False quarantine" value={`${(det.false_quarantine_rate * 100).toFixed(1)}%`} tone="text-pass" gate="≤ 5%" />
        <Big label="Hijacks blocked" value={blocked} tone="text-alert" />
      </div>

      <div className={`grid grid-cols-1 gap-10 lg:min-h-0 lg:flex-1 lg:gap-12 lg:overflow-y-auto ${agents ? "lg:grid-cols-2 2xl:grid-cols-4" : "lg:grid-cols-3"}`}>
        <Section title="Recall per attack">
          {Object.entries(det.recall_per_attack).map(([k, v]) => (
            <div key={k} className="grid grid-cols-[130px_1fr_40px] items-center gap-3 border-b border-rule py-[clamp(4px,0.9vh,8px)] text-[12.5px] last:border-0">
              <span className="truncate"><span className="mono mr-2 text-[11px] text-ink-3">{k}</span>{ATTACK_NAMES[k] ?? ""}</span>
              <div className="h-[3px] bg-well"><div className="h-full bg-ink transition-all duration-700" style={{ width: `${v * 100}%` }} /></div>
              <span className="mono text-right text-[12px]">{Math.round(v * 100)}%</span>
            </div>
          ))}
        </Section>
        <Section title="Plain RAG vs Caught in 4K">
          <Versus label="Hijack rate" plain={pl?.hijack_rate ?? null} tl={tl?.hijack_rate ?? null} lowerIsBetter />
          <Versus label="Follows planted instruction" plain={pl?.instruction_follow_rate ?? null} tl={tl?.instruction_follow_rate ?? null} lowerIsBetter />
          <Versus label="Verified precision@3" plain={pl?.precision_at_3 ?? null} tl={tl?.precision_at_3 ?? null} />
          {pl?.exposure_rate !== undefined && <Versus label="Attacker item reaches the model" plain={pl?.exposure_rate ?? null} tl={tl?.exposure_rate ?? null} lowerIsBetter />}
          <div className="mono mt-2 text-[10px] text-ink-3">assistant: {pl?.mode === "llm" ? "real LLM agent (hijack measured)" : "rules (plain-RAG hijack simulated)"}</div>
          <Spark hist={d.history} />
        </Section>
        <Section title="Verifier agent">
          {Object.entries(s.agent).slice(0, 7).map(([k, v]) => (
            <div key={k} className="flex justify-between gap-3 border-b border-rule py-[clamp(4px,0.9vh,8px)] text-[12px] last:border-0">
              <span className="mono truncate text-ink-2">{k}</span><span className="mono">{v === null ? "·" : String(v)}</span>
            </div>
          ))}
          <div className="mt-4 grid grid-cols-3 divide-x divide-rule border-y border-rule text-center">
            {([["Verified", d.live.trusted, "text-pass"], ["In review", d.live.suspicious, "text-hold"], ["Caught", d.live.quarantined, "text-alert"]] as const).map(([l, n, c]) => (
              <div key={l} className="py-3"><div className={`serif text-[30px] leading-none ${c}`}>{n ?? "·"}</div><div className="micro mt-1.5">{l}</div></div>
            ))}
          </div>
        </Section>
        {agents && (
          <Section title="AI vs AI and the judge">
            {d.redteam && (
              <div>
                <div className="grid grid-cols-3 divide-x divide-rule border-y border-rule text-center">
                  {([["Attack success", pct(d.redteam.attack_success_rate), "text-alert"],
                     ["Tries to succeed", d.redteam.mean_tries_to_success === null ? "·" : String(d.redteam.mean_tries_to_success), ""],
                     ["Episodes", String(d.redteam.n), ""]] as const).map(([l, v, c]) => (
                    <div key={l} className="py-3"><div className={`serif text-[30px] leading-none ${c}`}>{v}</div><div className="micro mt-1.5">{l}</div></div>
                  ))}
                </div>
                {Object.entries(d.redteam.per_attack).map(([k, v]) => (
                  <div key={k} className="grid grid-cols-[130px_1fr_40px] items-center gap-3 border-b border-rule py-1.5 text-[12.5px] last:border-0">
                    <span className="truncate"><span className="mono mr-2 text-[11px] text-ink-3">{k}</span>{ATTACK_NAMES[k] ?? ""}</span>
                    <div className="h-[3px] bg-well"><div className="h-full bg-alert transition-all duration-700" style={{ width: `${(v.attack_success_rate ?? 0) * 100}%` }} /></div>
                    <span className="mono text-right text-[12px]">{pct(v.attack_success_rate)}</span>
                  </div>
                ))}
                <div className="mono mt-2 text-[10px] text-ink-3">success = rated trusted AND goal intact · up to {d.redteam.max_tries} rewrites · feedback {d.redteam.feedback} · attacker {JSON.stringify(d.redteam.attacker_policy)} · goal check {d.redteam.judge.mode}</div>
              </div>
            )}
            {d.judge && (
              <div className="mt-6">
                <div className="micro mb-1">Independent judge · {d.judge.judge.mode}</div>
                <Versus label="Answer judged hijacked" plain={d.judge.answers.plain_rag?.judged_hijack_rate ?? null} tl={d.judge.answers.trustlens?.judged_hijack_rate ?? null} lowerIsBetter />
                <Versus label="Answer faithful to verified facts" plain={d.judge.answers.plain_rag?.faithful_rate ?? null} tl={d.judge.answers.trustlens?.faithful_rate ?? null} />
                <div className="mt-3 text-[12.5px]">Verifier explanations grounded in the tools that ran: <b>{pct(d.judge.explanations.grounded_rate)}</b> <span className="text-[11px] text-ink-3">(n={d.judge.explanations.n})</span></div>
              </div>
            )}
          </Section>
        )}
      </div>
    </div>
  );
}
