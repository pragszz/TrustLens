import { useCallback, useEffect, useState } from "react";
import { get, post, type ItemView } from "../lib/api";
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
