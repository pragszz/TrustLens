import { useState } from "react";
import { PACK_INFO, cap, useDomain } from "../lib/domain";
import { Icon } from "../components/icons";
import { PageHead, Section } from "../components/ui";

const origin = typeof window !== "undefined" ? window.location.origin : "http://laptop2:3000";

function snippets(example: string, firstField: string): Record<string, { lang: string; code: string }> {
  return {
    LangChain: {
      lang: "python",
      code: `from trustlens_client import TrustLensFilter

docs = my_existing_retriever.invoke(query)                 # unchanged
safe_docs = TrustLensFilter("${origin}/api").transform_documents(docs)
answer = my_existing_chain.invoke({"context": safe_docs, "question": query})`,
    },
    LlamaIndex: {
      lang: "python",
      code: `from trustlens_client import TrustLensPostprocessor

query_engine = index.as_query_engine(
    node_postprocessors=[TrustLensPostprocessor("${origin}/api")]
)`,
    },
    "Python SDK": {
      lang: "python",
      code: `from trustlens_client import TrustLens

tl = TrustLens("${origin}/api")
card = tl.check(title="${example}", description=html, image="item.jpg")
safe = tl.filter(items)        # only trusted items reach your LLM`,
    },
    REST: {
      lang: "bash",
      code: `curl -N ${origin}/api/listings/check \\
  -F title="${example}" \\
  -F attributes='{"${firstField}":"…"}' \\
  -F image=@item.jpg`,
    },
    MCP: {
      lang: "json",
      code: `{
  "mcpServers": {
    "trustlens": { "url": "http://laptop2:7000/mcp" }
  }
}`,
    },
  };
}

// Example only: a new consumer domain is one YAML file. Not shipped in the repository.
const NEW_PACK = `# packs/rentals.yaml  (example, not shipped)
name: rentals
item_noun: listing
claims:
  property_type: [apartment, studio, house, loft]
  furnished: [furnished, unfurnished]
checks: { image_text_mismatch: true, injection_text: true,
          injection_image: true, render_diff: true }
attacks: [P1, P2, P5, P6]`;

const PIPELINE = [["item", "Item"], ["scan", "Batch screen"], ["agent", "Verifier agent"], ["card", "Trust card"], ["search", "Retriever"], ["chat", "Assistant"]] as const;
const CHECKS = ["3 witnesses", "Render vs parse diff", "Multi scale OCR", "Injection scan", "Siblings"];

export default function IntegratePage() {
  const { pack, packs, fields } = useDomain();
  const S = snippets(PACK_INFO[pack]?.example ?? "Item title", fields[0] ?? "category");
  const [tab, setTab] = useState("LangChain");
  const s = S[tab];
  return (
    <div className="flex flex-col lg:h-full">
      <PageHead title={<>One call before <em>your model reads.</em></>} />

      <Section title="How it works" className="shrink-0">
        <ol className="flex flex-wrap items-center gap-x-3 gap-y-3">
          {PIPELINE.map(([icon, label], i) => (
            <li key={label} className="flex items-center gap-3">
              <span className={`flex items-center gap-2.5 border px-3.5 py-2.5 ${i === 2 ? "border-ink bg-ink text-paper" : "border-rule"}`}>
                <Icon name={icon} className="size-5" /><span className="text-[13px] font-medium">{label}</span>
              </span>
              {i < PIPELINE.length - 1 && <span className="text-ink-3">→</span>}
            </li>
          ))}
        </ol>
        <div className="mt-3 flex flex-wrap items-center gap-2">
          {CHECKS.map((c) => <span key={c} className="tag !text-[11px] !text-ink">{c}</span>)}
          <span className="ml-3 inline-flex items-center gap-1.5 text-[12px] text-ink-2"><Icon name="loop" className="size-4" />Learns from red team escapes and review decisions</span>
        </div>
      </Section>

      <div className="mt-[clamp(16px,3.5vh,36px)] grid grid-cols-1 gap-10 lg:min-h-0 lg:flex-1 lg:grid-cols-[minmax(0,1.15fr)_minmax(0,1fr)] lg:gap-14">
        <Section title="Plug it in">
          <div className="flex gap-6 border-b border-rule">
            {Object.keys(S).map((k) => (
              <button key={k} onClick={() => setTab(k)} className={`-mb-px shrink-0 border-b pb-2 text-[10.5px] font-medium uppercase tracking-[0.12em] ${tab === k ? "border-ink text-ink" : "border-transparent text-ink-3 hover:text-ink"}`}>{k}</button>
            ))}
          </div>
          <div className="mt-4 bg-ink text-paper">
            <div className="flex items-center justify-between border-b border-paper/15 px-4 py-2">
              <span className="text-[10px] font-medium uppercase tracking-[0.14em] text-paper/50">{s.lang}</span>
              <button className="text-[10px] font-medium uppercase tracking-[0.14em] text-paper/70 hover:text-paper" onClick={() => navigator.clipboard?.writeText(s.code)}>Copy</button>
            </div>
            <pre className="mono whitespace-pre-wrap break-all p-5 text-[12px] leading-relaxed">{s.code}</pre>
          </div>
        </Section>
        <Section title="One engine, any domain">
          <div className="grid grid-cols-2 gap-3">
            {packs.map((p) => (
              <div key={p} className={`border p-3.5 ${p === pack ? "border-ink" : "border-rule"}`}>
                <div className="flex items-center justify-between"><Icon name={PACK_INFO[p]?.icon ?? "item"} className="size-6" />{p === pack && <span className="text-[9.5px] font-semibold uppercase tracking-[0.14em] text-pass">Active</span>}</div>
                <div className="mt-3 text-[13.5px] font-medium">{PACK_INFO[p]?.label ?? cap(p)}</div>
                <div className="micro mt-0.5">{p === pack ? PACK_INFO[p]?.blurb ?? "" : `TRUSTLENS_PACK=${p}`}</div>
              </div>
            ))}
          </div>
          <pre className="mono well mt-3 whitespace-pre-wrap p-4 text-[11.5px] leading-relaxed text-ink">{NEW_PACK}</pre>
        </Section>
      </div>
    </div>
  );
}
