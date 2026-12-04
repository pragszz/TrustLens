import { useEffect, useState } from "react";
import { API, get, type ItemView } from "../lib/api";
import { ListingTile, PageHead, TrustCardView } from "../components/ui";

type Resp = { total: number; items: ItemView[]; sellers: { seller: string; total: number; quarantined: number }[] };
type Job = { id: string; total: number; done: number; stage: string; finished: boolean; rate: number; stats?: Record<string, number> };

export default function CataloguePage() {
  const [verdict, setVerdict] = useState("");
  const [q, setQ] = useState("");
  const [data, setData] = useState<Resp | null>(null);
  const [sel, setSel] = useState<ItemView | null>(null);
  const [job, setJob] = useState<Job | null>(null);

  const load = () => get<Resp>(`/catalogs/default/listings?limit=60${verdict ? `&verdict=${verdict}` : ""}${q ? `&q=${encodeURIComponent(q)}` : ""}`).then(setData);
  useEffect(() => { load(); }, [verdict, q]);

  async function upload(e: React.FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const fd = new FormData(e.currentTarget);
    const r = await fetch(API + "/catalogs", { method: "POST", body: fd }).then((x) => x.json());
    setJob(r);
    const es = new EventSource(API + `/jobs/${r.id}`);
    es.addEventListener("progress", (m) => { const j = JSON.parse((m as MessageEvent).data); setJob(j); if (j.finished) { es.close(); load(); } });
  }

  return (
    <div>
      <PageHead kicker="04 · Catalogue scan" title={<>The whole catalogue, <em className="text-signal">on trial.</em></>}>
        <form onSubmit={upload} className="panel p-3 flex flex-wrap items-center gap-2 text-sm">
          <label className="mono text-[11px]">listings (.csv/.jsonl) <input required name="listings_file" type="file" accept=".csv,.jsonl" className="block text-xs" /></label>
          <label className="mono text-[11px]">images (.zip) <input name="images_zip" type="file" accept=".zip" className="block text-xs" /></label>
          <button className="btn-ink">Scan</button>
        </form>
      </PageHead>

      {job && (
        <div className="panel p-4 mb-5">
          <div className="flex justify-between text-sm"><span>Job <span className="mono">{job.id}</span> · {job.stage}</span><span className="mono">{job.done}/{job.total} · {job.rate}/s</span></div>
          <div className="h-2 bg-paper-2 rounded-full mt-2 overflow-hidden"><div className="h-full bg-signal transition-all" style={{ width: `${(100 * job.done) / Math.max(1, job.total)}%` }} /></div>
          {job.stats && <div className="mt-2 mono text-xs">{JSON.stringify(job.stats)}</div>}
        </div>
      )}

      <div className="flex flex-wrap gap-2 mb-4">
        {["", "trusted", "suspicious", "quarantined"].map((v) => (
          <button key={v} onClick={() => setVerdict(v)} className={`btn !py-1 text-xs ${verdict === v ? "bg-ink text-paper" : "border border-ink/20"}`}>{v || "all"}</button>
        ))}
        <input className="field !w-56 !py-1" placeholder="search title or id" value={q} onChange={(e) => setQ(e.target.value)} />
        {data && <span className="mono text-xs text-ink-3 self-center">{data.total} listings · lowest trust first</span>}
      </div>

      <div className="grid xl:grid-cols-[1fr_420px] gap-6">
        <div className="grid sm:grid-cols-2 2xl:grid-cols-3 gap-2 content-start">
          {data?.items.map((v) => <ListingTile key={v.item.id} v={v} active={sel?.item.id === v.item.id} onClick={() => setSel(v)} />)}
        </div>
        <aside className="space-y-4">
          {sel?.card ? <div className="panel p-5 xl:sticky xl:top-6"><TrustCardView card={sel.card} /></div> : (
            data && (
              <div className="panel p-5">
                <div className="eyebrow mb-2">Sellers by quarantined listings</div>
                {data.sellers.slice(0, 10).map((s) => (
                  <div key={s.seller} className="flex items-center gap-2 py-1 text-sm">
                    <span className="w-28 truncate">{s.seller}</span>
                    <div className="flex-1 h-2 bg-paper-2 rounded-full overflow-hidden"><div className="h-full bg-quarantine" style={{ width: `${(100 * s.quarantined) / Math.max(1, s.total)}%` }} /></div>
                    <span className="mono text-xs w-14 text-right">{s.quarantined}/{s.total}</span>
                  </div>
                ))}
              </div>
            )
          )}
        </aside>
      </div>
    </div>
  );
}
