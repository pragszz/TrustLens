import { useCallback, useEffect, useState } from "react";
import { API, get, type ItemView } from "../lib/api";
import { cap, useDomain } from "../lib/domain";
import { pickExhibits, type Exhibit } from "../components/exhibits";
import { CaughtTag, Drawer, ItemCard, Pager, Photo, TrustCardView } from "../components/ui";

type Resp = { total: number; items: ItemView[] };
type Job = { id: string; total: number; done: number; stage: string; finished: boolean; rate: number; stats?: Record<string, number> };

const FILTERS = [["", "All"], ["trusted", "Verified"], ["suspicious", "In review"], ["quarantined", "Caught"]] as const;
const PER = 6;

export default function CataloguePage() {
  const { nouns, stats } = useDomain();
  const [verdict, setVerdict] = useState("");
  const [q, setQ] = useState("");
  const [page, setPage] = useState(0);
  const [data, setData] = useState<Resp | null>(null);
  const [ex, setEx] = useState<Exhibit[]>([]);
  const [sel, setSel] = useState<ItemView | null>(null);
  const [upload, setUpload] = useState(false);
  const [job, setJob] = useState<Job | null>(null);

  const load = () => get<Resp>(`/catalogs/default/listings?limit=${PER}&offset=${page * PER}${verdict ? `&verdict=${verdict}` : ""}${q ? `&q=${encodeURIComponent(q)}` : ""}`).then(setData).catch(() => {});
  useEffect(() => { load(); }, [verdict, q, page]);
  useEffect(() => { setPage(0); }, [verdict, q]);
  useEffect(() => { get<Resp>("/catalogs/default/listings?verdict=quarantined&limit=200").then((r) => setEx(pickExhibits(r.items))).catch(() => {}); }, []);
  const close = useCallback(() => { setSel(null); setUpload(false); }, []);

  async function send(e: React.FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const fd = new FormData(e.currentTarget);
    const r = await fetch(API + "/catalogs", { method: "POST", body: fd }).then((x) => x.json());
    setJob(r);
    const es = new EventSource(API + `/jobs/${r.id}`);
    es.addEventListener("progress", (m) => { const j = JSON.parse((m as MessageEvent).data); setJob(j); if (j.finished) { es.close(); load(); } });
  }

  const count = (v: string) => (!stats ? "" : v === "" ? stats.total : stats[v]);
  const pages = data ? Math.ceil(data.total / PER) : 0;

  return (
    <div className="flex flex-col gap-[clamp(20px,3.5vh,40px)] lg:h-full">
      {/* caught: one real example per threat */}
      <section className="grid shrink-0 grid-cols-1 items-center gap-8 lg:grid-cols-[260px_minmax(0,1fr)] lg:gap-12">
        <div>
          <div className="text-[13px] uppercase tracking-[0.2em] text-ink-2">{stats ? `${stats.quarantined} caught` : " "}</div>
          <h1 className="serif mt-2 text-[48px] leading-none md:text-[clamp(40px,6.4vh,62px)]">Caught</h1>
          <p className="serif mt-3 text-[18px] leading-snug text-ink-2">Lies and hidden instructions, stopped before the model reads them.</p>
          <button className="btn mt-5 h-11" onClick={() => setVerdict("quarantined")}>Show all caught</button>
        </div>
        <div className="grid grid-cols-2 gap-5 md:grid-cols-4">
          {ex.map((e) => (
            <button key={e.key} onClick={() => setSel(e.v)} className="group block text-center">
              <div className="relative">
                <Photo url={e.v.item.image_url} alt={e.v.item.title} className="h-[clamp(140px,24vh,240px)]" />
                <span className="absolute left-0 top-2.5"><CaughtTag /></span>
                <div className="absolute inset-x-0 bottom-0 bg-paper/95 p-2.5 text-left opacity-100 transition-opacity lg:opacity-0 lg:group-hover:opacity-100">
                  <p className="mono line-clamp-3 text-[10.5px] leading-relaxed text-alert">{e.lie ? e.detail : `“${e.detail}”`}</p>
                </div>
              </div>
              <div className="mt-3 text-[12.5px] font-semibold uppercase tracking-[0.06em]">{e.title}</div>
            </button>
          ))}
        </div>
      </section>

      {/* the catalogue, paged like a carousel */}
      <section className="grid grid-cols-1 gap-8 border-t border-rule pt-[clamp(16px,3vh,32px)] lg:min-h-0 lg:flex-1 lg:grid-cols-[260px_minmax(0,1fr)] lg:gap-12">
        <div>
          <div className="text-[13px] uppercase tracking-[0.2em] text-ink-2">{data ? `${data.total} ${nouns}` : " "}</div>
          <ul className="mt-4 space-y-2">
            {FILTERS.map(([v, l]) => (
              <li key={v}>
                <button onClick={() => setVerdict(v)} className={`flex w-full items-baseline justify-between text-[13px] ${verdict === v ? "font-semibold text-ink underline underline-offset-4" : "text-ink-2 hover:text-ink"}`}>
                  <span>{l}</span><span className="mono text-[11px] text-ink-3">{count(v)}</span>
                </button>
              </li>
            ))}
          </ul>
          <input className="field-line mt-5 text-[13px]" placeholder="Search" value={q} onChange={(e) => setQ(e.target.value)} />
          <button className="link mt-5" onClick={() => setUpload(true)}>Upload a catalogue →</button>
        </div>
        <div className="min-w-0">
          <div className="mb-4 flex items-center justify-between">
            <span className="micro">Lowest trust first</span>
            <Pager page={page} pages={pages} onPage={setPage} />
          </div>
          <div className="grid grid-cols-2 gap-x-4 gap-y-6 md:grid-cols-3 xl:grid-cols-6">
            {data?.items.map((v) => <ItemCard key={v.item.id} v={v} imgClass="h-[clamp(130px,20vh,210px)]" active={sel?.item.id === v.item.id} onClick={() => setSel(v)} />)}
          </div>
        </div>
      </section>

      <Drawer open={!!sel || upload} onClose={close}>
        {sel && (
          <div className="grid h-full grid-cols-1 gap-8 md:grid-cols-[0.8fr_1fr]">
            <div>
              <Photo url={sel.item.image_url} alt={sel.item.title} className="h-[clamp(200px,40vh,420px)]" pad="p-[10%]" />
              <div className="label mt-4">{sel.item.seller ?? sel.item.id}</div>
              <div className="serif mt-1 line-clamp-3 text-[26px] leading-tight">{sel.item.title}</div>
            </div>
            <div>{sel.card ? <TrustCardView card={sel.card} /> : <p className="text-[13px] text-ink-3">Not screened</p>}</div>
          </div>
        )}
        {upload && !sel && (
          <div className="max-w-md">
            <div className="serif text-[34px] leading-tight">Scan a catalogue</div>
            <form onSubmit={send} className="mt-6 space-y-5 text-[12px]">
              <label className="block"><span className="micro">{cap(nouns)} · csv or jsonl</span><input required name="listings_file" type="file" accept=".csv,.jsonl" className="mt-1.5 block w-full text-[11px]" /></label>
              <label className="block"><span className="micro">Images · zip</span><input name="images_zip" type="file" accept=".zip" className="mt-1.5 block w-full text-[11px]" /></label>
              <button className="btn w-full">Scan</button>
            </form>
            {job && (
              <div className="rise mt-8 border border-ink p-4">
                <div className="flex justify-between text-[13px]"><span>{job.stage}</span><span className="mono">{job.done}/{job.total}</span></div>
                <div className="mt-3 h-px bg-rule"><div className="h-px bg-ink transition-all" style={{ width: `${(100 * job.done) / Math.max(1, job.total)}%` }} /></div>
              </div>
            )}
          </div>
        )}
      </Drawer>
    </div>
  );
}
