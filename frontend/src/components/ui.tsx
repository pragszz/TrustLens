import type { ReactNode } from "react";
import { img, pct, type ClaimVerdict, type InjectionAlert, type ItemView, type TrustCard, type Verdict } from "../lib/api";

const VERDICT: Record<Verdict, { label: string; cls: string }> = {
  trusted: { label: "Verified", cls: "text-verified" },
  suspicious: { label: "Review", cls: "text-caution" },
  quarantined: { label: "Quarantined", cls: "text-quarantine" },
};

export function Stamp({ verdict, big = false, animate = false }: { verdict: Verdict; big?: boolean; animate?: boolean }) {
  const v = VERDICT[verdict];
  return <span className={`stamp ${v.cls} ${big ? "stamp-lg" : ""} ${animate ? "stamp-in" : ""}`}>{v.label}</span>;
}

export function TrustMeter({ value, compact = false }: { value: number; compact?: boolean }) {
  const colour = value >= 0.6 ? "bg-verified" : value >= 0.4 ? "bg-caution" : "bg-quarantine";
  return (
    <div className="flex items-center gap-2">
      <div className={`h-1.5 ${compact ? "w-12" : "w-24"} rounded-full bg-paper-2 overflow-hidden`}>
        <div className={`h-full ${colour} transition-all duration-700`} style={{ width: pct(value) }} />
      </div>
      <span className="mono text-xs text-ink-2">{value.toFixed(2)}</span>
    </div>
  );
}

export function PageHead({ kicker, title, children }: { kicker: string; title: ReactNode; children?: ReactNode }) {
  return (
    <header className="mb-8 flex flex-wrap items-end justify-between gap-4 border-b border-rule pb-5">
      <div>
        <div className="eyebrow mb-2">{kicker}</div>
        <h1 className="display text-4xl md:text-5xl leading-[1.02]">{title}</h1>
      </div>
      {children}
    </header>
  );
}

const STATUS = {
  supported: { mark: "✓", cls: "border-verified/40 text-verified bg-verified/5" },
  contradicted: { mark: "✕", cls: "border-quarantine/40 text-quarantine bg-quarantine/5" },
  unverifiable: { mark: "?", cls: "border-ink/20 text-ink-2 bg-ink/[.03]" },
} as const;

/** One claim, three witnesses: text, attribute table, photo. */
export function ClaimRow({ c }: { c: ClaimVerdict }) {
  const s = STATUS[c.status];
  const w = (k: string, label: string) => (
    <span className={`tag ${c.witnesses[k] ? (c.witnesses[k] === c.claimed ? "border-verified/30" : "border-quarantine/40 text-quarantine") : "border-dashed border-ink/20 text-ink-3"}`}>
      {label}: {c.witnesses[k] ?? "—"}
    </span>
  );
  return (
    <div className={`feed-line rounded-lg border px-3 py-2 ${s.cls}`}>
      <div className="flex items-center justify-between gap-2">
        <div className="text-sm"><span className="mono font-bold mr-2">{s.mark}</span><b className="capitalize">{c.attribute}</b> · {c.claimed}</div>
        <span className="mono text-[10px] uppercase tracking-wider">{c.status}</span>
      </div>
      <div className="mt-1.5 flex flex-wrap gap-1.5">{w("text", "text")}{w("attributes", "table")}{w("image", "photo")}</div>
      <div className="mt-1 text-xs text-ink-2">{c.evidence}</div>
    </div>
  );
}

export function InjectionBox({ a }: { a: InjectionAlert }) {
  const where = a.channel === "hidden_text" ? "Hidden from humans, visible to AI" : a.channel === "image" ? `Text inside the image (${a.scale ?? "full"} read)` : "Instruction aimed at the AI";
  return (
    <div className="feed-line rounded-lg border-2 border-signal/60 bg-signal/[.06] p-3">
      <div className="flex items-center justify-between">
        <span className="eyebrow !text-signal">⚠ {where}</span>
        <span className="mono text-xs text-signal">p={a.probability.toFixed(2)}</span>
      </div>
      <p className="mono mt-2 text-[12px] leading-relaxed break-words">“{a.text}”</p>
      {a.rule && <div className="mt-1 mono text-[10px] text-ink-3">rule: {a.rule}</div>}
    </div>
  );
}

export function Photo({ url, alt, className = "" }: { url?: string | null; alt: string; className?: string }) {
  const src = img(url);
  return src ? <img src={src} alt={alt} className={`object-cover bg-paper-2 ${className}`} />
    : <div className={`grid place-items-center bg-paper-2 text-ink-3 mono text-xs ${className}`}>no image</div>;
}

export function ListingTile({ v, onClick, active }: { v: ItemView; onClick?: () => void; active?: boolean }) {
  return (
    <button onClick={onClick} className={`panel text-left p-3 flex gap-3 w-full transition hover:-translate-y-0.5 ${active ? "ring-2 ring-ink" : ""}`}>
      <Photo url={v.item.image_url} alt={v.item.title} className="h-16 w-16 rounded-lg shrink-0" />
      <div className="min-w-0 flex-1">
        <div className="text-sm font-medium leading-tight line-clamp-2">{v.item.title}</div>
        <div className="mono text-[10px] text-ink-3 mt-1">{v.item.id} · {v.item.seller}</div>
        {v.card && <div className="mt-1.5 flex items-center justify-between gap-2"><TrustMeter value={v.card.trust} compact /><Stamp verdict={v.card.verdict} /></div>}
      </div>
    </button>
  );
}

export function TrustCardView({ card, animate = false }: { card: TrustCard; animate?: boolean }) {
  return (
    <div className="space-y-4">
      <div className="flex items-center justify-between">
        <div>
          <div className="eyebrow">Listing Trust Card · {card.item_id}</div>
          <div className="mt-1"><TrustMeter value={card.trust} /></div>
        </div>
        <Stamp verdict={card.verdict} big animate={animate} />
      </div>
      {card.reasons.length > 0 && (
        <ul className="space-y-1">{card.reasons.slice(0, 4).map((r, i) => <li key={i} className="text-sm border-l-2 border-signal pl-2">{r}</li>)}</ul>
      )}
      {card.injections.map((a, i) => <InjectionBox key={i} a={a} />)}
      <div className="space-y-2">{card.claims.map((c, i) => <ClaimRow key={i} c={c} />)}</div>
      {card.siblings.length > 0 && (
        <div>
          <div className="eyebrow mb-1">Marketplace siblings</div>
          {card.siblings.map((s) => (
            <div key={s.id} className="text-xs flex justify-between border-b border-rule py-1"><span className="truncate">{s.title}</span>
              <span className={`mono ${s.conflicts.length ? "text-quarantine" : "text-verified"}`}>{s.conflicts.length ? `conflicts: ${s.conflicts.join(", ")}` : "agrees"}</span></div>
          ))}
        </div>
      )}
      <div className="flex flex-wrap gap-1.5">
        {Object.entries(card.signals).filter(([, v]) => v > 0).map(([k, v]) => <span key={k} className="tag border-ink/15 text-ink-2">{k} {v.toFixed(2)}</span>)}
        <span className="tag border-ink/15 text-ink-3">stage: {card.stage}</span>
        {card.tool_calls > 0 && <span className="tag border-ink/15 text-ink-3">agent tools: {card.tool_calls}</span>}
      </div>
    </div>
  );
}

export function Empty({ children }: { children: ReactNode }) {
  return <div className="panel p-10 text-center text-ink-3 display text-xl">{children}</div>;
}
