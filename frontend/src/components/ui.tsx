import { useEffect, useState, type ReactNode } from "react";
import { img, type ClaimVerdict, type InjectionAlert, type ItemView, type TrustCard, type Verdict } from "../lib/api";
import { cap, human, prose, useDomain } from "../lib/domain";
import { Icon } from "./icons";

export const VERDICT: Record<Verdict, { label: string; word: string; cls: string }> = {
  trusted: { label: "Verified", word: "Verified.", cls: "text-pass" },
  suspicious: { label: "In review", word: "Under review.", cls: "text-hold" },
  quarantined: { label: "Caught", word: "Caught.", cls: "text-alert" },
};

export function Wordmark({ size = "text-[19px] md:text-[21px]" }: { size?: string }) {
  return (
    <span className={`inline-flex items-center gap-[0.45em] font-semibold uppercase tracking-[0.3em] ${size}`}>
      Caught in<span className="border-[1.5px] border-current px-[0.35em] py-[0.05em] tracking-[0.08em]">4K</span>
    </span>
  );
}

/** Camera viewfinder: corner brackets, optional REC light. */
export function Viewfinder({ children, rec = false, className = "" }: { children: ReactNode; rec?: boolean; className?: string }) {
  const c = "pointer-events-none absolute size-5 border-ink";
  return (
    <div className={`relative ${className}`}>
      {children}
      <span className={`${c} left-2 top-2 border-l-[1.5px] border-t-[1.5px]`} />
      <span className={`${c} right-2 top-2 border-r-[1.5px] border-t-[1.5px]`} />
      <span className={`${c} bottom-2 left-2 border-b-[1.5px] border-l-[1.5px]`} />
      <span className={`${c} bottom-2 right-2 border-b-[1.5px] border-r-[1.5px]`} />
      {rec && <span className="absolute left-5 top-4 flex items-center gap-1.5 text-[9.5px] font-semibold tracking-[0.16em] text-alert"><span className="size-2 animate-pulse rounded-full bg-alert" />REC</span>}
    </div>
  );
}

export function CaughtTag({ children = "Caught" }: { children?: ReactNode }) {
  return <span className="bg-alert px-2 py-1 text-[9.5px] font-semibold uppercase tracking-[0.14em] text-paper">{children}</span>;
}

export function Badge({ verdict }: { verdict: Verdict }) {
  const v = VERDICT[verdict];
  return (
    <span className={`inline-flex items-center gap-1.5 text-[10px] font-semibold uppercase tracking-[0.14em] ${v.cls}`}>
      <span className="inline-block size-[5px] bg-current" />{v.label}
    </span>
  );
}

export function TrustScore({ value, bar = false }: { value: number; bar?: boolean }) {
  const tone = value >= 0.6 ? "bg-pass" : value >= 0.4 ? "bg-hold" : "bg-alert";
  return (
    <span className="inline-flex items-center gap-2">
      <span className="mono text-[12px]">{value.toFixed(2)}</span>
      {bar && <span className="relative h-px w-20 bg-rule"><span className={`absolute inset-y-[-1px] left-0 ${tone} transition-all duration-700`} style={{ width: `${Math.round(value * 100)}%` }} /></span>}
    </span>
  );
}

/** Slide title: one serif line, actions on the right. */
export function PageHead({ title, children }: { title: ReactNode; children?: ReactNode }) {
  return (
    <header className="rise mb-6 grid shrink-0 grid-cols-1 gap-4 border-b border-rule pb-5 lg:grid-cols-[1fr_auto] lg:items-end">
      <h1 className="serif text-[40px] leading-[0.98] md:text-[clamp(38px,6vh,60px)]">{title}</h1>
      {children && <div className="lg:justify-self-end">{children}</div>}
    </header>
  );
}

export function Section({ n, title, children, aside, className = "" }: { n?: string; title: string; children: ReactNode; aside?: ReactNode; className?: string }) {
  return (
    <section className={className}>
      <div className="mb-4 flex items-baseline justify-between gap-4 border-b border-ink pb-2.5">
        <h2 className="label">{n && <span className="mono mr-3 text-ink-3">{n}</span>}{title}</h2>
        {aside}
      </div>
      {children}
    </section>
  );
}

export function Photo({ url, alt, className = "", pad = "p-[12%]" }: { url?: string | null; alt: string; className?: string; pad?: string }) {
  const src = img(url);
  // 0 = first try, 1 = one retry (transient read errors on the image host), 2 = give up
  const [attempt, setAttempt] = useState(0);
  useEffect(() => setAttempt(0), [src]);
  const shown = src && attempt === 1 ? `${src}${src.includes("?") ? "&" : "?"}retry=1` : src;
  return (
    <div className={`well relative overflow-hidden ${className}`}>
      {shown && attempt < 2 ? <img key={shown} src={shown} alt={alt} loading="lazy" onError={() => setAttempt((a) => a + 1)} className={`blend absolute inset-0 h-full w-full object-contain ${pad}`} />
        : <div className="absolute inset-0 grid place-items-center text-ink-3"><Icon name="image" className="size-8 opacity-40" /></div>}
    </div>
  );
}

/** Product-grid card. `imgClass` sets the image size so cards can fit a fixed-height slide. */
export function ItemCard({ v, onClick, active, compact = false, imgClass = "aspect-[4/5]" }: { v: ItemView; onClick?: () => void; active?: boolean; compact?: boolean; imgClass?: string }) {
  return (
    <button onClick={onClick} className="group block w-full min-w-0 self-start text-left">
      <div className={`relative ${active ? "outline outline-1 outline-ink outline-offset-[3px]" : ""}`}>
        <Photo url={v.item.image_url} alt={v.item.title} className={`${imgClass} transition-opacity group-hover:opacity-90`} />
        {v.card?.verdict === "quarantined" && <span className="absolute left-0 top-2.5"><CaughtTag /></span>}
      </div>
      <div className="mt-2.5">
        <div className="flex items-baseline justify-between gap-2">
          <span className="label truncate">{v.item.seller ?? v.item.id}</span>
          {!compact && <span className="mono shrink-0 text-[10px] text-ink-3">{v.item.id}</span>}
        </div>
        {!compact && <div className="mt-0.5 truncate text-[12.5px] text-ink-2">{v.item.title}</div>}
        {v.card && (
          <div className="mt-1.5 flex items-center justify-between gap-2">
            <TrustScore value={v.card.trust} />
            <Badge verdict={v.card.verdict} />
          </div>
        )}
      </div>
    </button>
  );
}

/** Previous / next arrows for paged rows (no scrolling anywhere). */
export function Pager({ page, pages, onPage }: { page: number; pages: number; onPage: (p: number) => void }) {
  const b = "grid size-9 place-items-center border border-rule text-[15px] transition-colors hover:border-ink disabled:opacity-30 disabled:hover:border-rule";
  return (
    <div className="flex items-center gap-3">
      <button className={b} disabled={page <= 0} onClick={() => onPage(page - 1)} aria-label="Previous">‹</button>
      <span className="mono w-14 text-center text-[11px] text-ink-3">{pages ? page + 1 : 0} / {pages}</span>
      <button className={b} disabled={page >= pages - 1} onClick={() => onPage(page + 1)} aria-label="Next">›</button>
    </div>
  );
}

const STATUS = {
  supported: { mark: "✓", cls: "text-pass" },
  contradicted: { mark: "✕", cls: "text-alert" },
  unverifiable: { mark: "?", cls: "text-ink-3" },
} as const;

/** One claim, three witnesses, on one line: text, structured fields, image. */
export function ClaimRow({ c }: { c: ClaimVerdict }) {
  const s = STATUS[c.status];
  const w = (k: string) => {
    const val = c.witnesses[k];
    const cls = !val || val === "unknown" ? "text-ink-3" : val === c.claimed ? "text-ink" : "text-alert line-through decoration-1";
    return <span className={`mono truncate text-[11.5px] ${cls}`}>{val && val !== "unknown" ? val : "·"}</span>;
  };
  return (
    <div className="grid grid-cols-[84px_repeat(3,minmax(0,1fr))_16px] items-center gap-3 border-b border-rule py-2 last:border-0">
      <span className="label truncate text-ink-3">{human(c.attribute)}</span>
      {w("text")}{w("attributes")}{w("image")}
      <span className={`mono text-right text-[13px] ${s.cls}`} title={c.status}>{s.mark}</span>
    </div>
  );
}

export function InjectionBox({ a }: { a: InjectionAlert }) {
  const where = a.channel === "hidden_text" ? "Invisible to people" : a.channel === "image" ? (a.scale === "downscaled" ? "Appears when downscaled" : a.scale === "contrast" ? "Faint text in image" : "Text in image") : "Aimed at the AI";
  return (
    <div className="feed-line border-l-2 border-alert bg-alert/[.035] py-2.5 pl-4 pr-3">
      <div className="flex items-baseline justify-between gap-3">
        <span className="text-[10px] font-semibold uppercase tracking-[0.14em] text-alert">{where}</span>
        <span className="mono text-[11px] text-alert">{Math.round(a.probability * 100)}%</span>
      </div>
      <p className="mono mt-1.5 line-clamp-2 break-words text-[11.5px] leading-relaxed">“{a.text}”</p>
    </div>
  );
}

/** The Trust Card: verdict, score, reasons, then tabs (never a long scrolling list). */
export function TrustCardView({ card, animate = false }: { card: TrustCard; animate?: boolean }) {
  const { nouns } = useDomain();
  const v = VERDICT[card.verdict];
  const signals = Object.entries(card.signals).filter(([, x]) => x > 0);
  const tabs = ([
    card.injections.length ? ["hidden", "Hidden", card.injections.length] : null,
    ["claims", "Claims", card.claims.length],
    card.siblings.length ? ["related", `Related ${nouns}`, card.siblings.length] : null,
    ["signals", "Signals", signals.length],
  ].filter(Boolean) as [string, string, number][]);
  const [tab, setTab] = useState(tabs[0][0]);
  useEffect(() => setTab(tabs[0][0]), [card.item_id, card.verdict]);
  const MAX = 6;
  return (
    <div className={animate ? "rise" : ""}>
      <div className="flex items-baseline justify-between gap-4">
        <span className="micro">Trust card</span>
        <span className="mono text-[11px] text-ink-3">{card.item_id}</span>
      </div>
      <div className={`serif mt-2 text-[clamp(34px,5.5vh,50px)] leading-none ${v.cls}`}>{v.word}</div>
      <div className="mt-3 flex flex-wrap items-center gap-x-6 gap-y-1">
        <TrustScore value={card.trust} bar />
        {card.tool_calls > 0 && <span className="micro inline-flex items-center gap-1.5"><Icon name="agent" className="size-3.5" />{card.tool_calls} agent checks</span>}
      </div>
      {card.reasons.length > 0 && (
        <ul className="mt-4 border-t border-rule">
          {card.reasons.slice(0, 2).map((r, i) => <li key={i} className="truncate border-b border-rule py-2 text-[12.5px]">{prose(r)}</li>)}
        </ul>
      )}
      <div className="mt-4 flex gap-6 border-b border-rule">
        {tabs.map(([k, l, n]) => (
          <button key={k} onClick={() => setTab(k)} className={`-mb-px border-b pb-2 text-[10.5px] font-medium uppercase tracking-[0.12em] ${tab === k ? (k === "hidden" ? "border-alert text-alert" : "border-ink text-ink") : "border-transparent text-ink-3 hover:text-ink"}`}>
            {l} <span className="mono">{n}</span>
          </button>
        ))}
      </div>
      <div className="pt-3">
        {tab === "hidden" && <div className="space-y-2">{card.injections.slice(0, 2).map((a, i) => <InjectionBox key={i} a={a} />)}</div>}
        {tab === "claims" && (card.claims.length ? (
          <div>
            <div className="grid grid-cols-[84px_repeat(3,minmax(0,1fr))_16px] gap-3 pb-1 text-ink-3">
              <span />{(["text", "table", "image"] as const).map((i) => <Icon key={i} name={i} className="size-4" />)}<span />
            </div>
            {card.claims.slice(0, MAX).map((c, i) => <ClaimRow key={i} c={c} />)}
            {card.claims.length > MAX && <div className="micro pt-2">+{card.claims.length - MAX} more</div>}
          </div>
        ) : <p className="text-[13px] text-ink-3">No checkable claims.</p>)}
        {tab === "related" && card.siblings.slice(0, 5).map((s) => (
          <div key={s.id} className="flex items-baseline justify-between gap-3 border-b border-rule py-2 text-[12px] last:border-0">
            <span className="truncate">{s.title}</span>
            <span className={`mono shrink-0 ${s.conflicts.length ? "text-alert" : "text-pass"}`}>{s.conflicts.length ? `✕ ${s.conflicts.join(", ")}` : "✓"}</span>
          </div>
        ))}
        {tab === "signals" && (signals.length ? (
          <div className="space-y-2">
            {signals.slice(0, 8).map(([k, x]) => (
              <div key={k} className="grid grid-cols-[1fr_80px_36px] items-center gap-3 text-[12px]">
                <span className="truncate text-ink-2">{cap(human(k))}</span>
                <span className="h-[3px] bg-well"><span className="block h-full bg-ink" style={{ width: `${Math.round(x * 100)}%` }} /></span>
                <span className="mono text-right">{x.toFixed(2)}</span>
              </div>
            ))}
          </div>
        ) : <p className="text-[13px] text-ink-3">All clean.</p>)}
      </div>
    </div>
  );
}

export function Drawer({ open, onClose, children }: { open: boolean; onClose: () => void; children: ReactNode }) {
  useEffect(() => {
    if (!open) return;
    const h = (e: KeyboardEvent) => e.key === "Escape" && onClose();
    window.addEventListener("keydown", h);
    return () => window.removeEventListener("keydown", h);
  }, [open, onClose]);
  if (!open) return null;
  return (
    <div className="fixed inset-0 z-50">
      <div className="absolute inset-0 bg-ink/25" onClick={onClose} />
      <aside className="rise absolute inset-y-0 right-0 flex w-full max-w-[880px] flex-col border-l border-ink bg-paper px-6 py-5 md:px-10">
        <div className="mb-4 flex shrink-0 justify-end"><button className="link" onClick={onClose}>Close ✕</button></div>
        <div className="min-h-0 flex-1">{children}</div>
      </aside>
    </div>
  );
}

export function Empty({ children }: { children: ReactNode }) {
  return <div className="border-y border-rule py-16 text-center serif text-[30px] text-ink-3">{children}</div>;
}
