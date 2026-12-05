import { useCallback, useEffect, useState } from "react";
import { get, post, type ItemView } from "../lib/api";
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
