import { useState } from "react";
import { PageHead } from "../components/ui";

const origin = typeof window !== "undefined" ? window.location.origin : "http://laptop2:3000";

const SNIPPETS: Record<string, { lang: string; code: string; note: string }> = {
  "REST": {
    lang: "bash",
    note: "Any language. Streams evidence as Server-Sent Events, ends with the Trust Card.",
    code: `curl -N ${origin}/api/listings/check \\
  -F title="Black leather boots" \\
  -F description="<p>Genuine leather.</p>" \\
  -F attributes='{"colour":"black","material":"leather"}' \\
  -F image=@boots.jpg

curl ${origin}/api/trust-card/L0042        # Trust Card of a catalogue item`,
  },
  "Python SDK": {
    lang: "python",
    note: "integrations/trustlens_client.py — zero dependencies beyond httpx.",
    code: `from trustlens_client import TrustLens

tl = TrustLens("${origin}/api")
card = tl.check(title="Black leather boots", description=html, image="boots.jpg")
print(card["verdict"], card["reasons"])

safe = tl.filter(items)        # keep only trusted items before your LLM sees them`,
  },
  "LangChain": {
    lang: "python",
    note: "Drop-in document transformer after ANY existing retriever. Your RAG code stays the same.",
    code: `from trustlens_client import TrustLensFilter

docs = my_existing_retriever.invoke(query)                 # unchanged
safe_docs = TrustLensFilter("${origin}/api").transform_documents(docs)
answer = my_existing_chain.invoke({"context": safe_docs, "question": query})`,
  },
  "LlamaIndex": {
    lang: "python",
    note: "Node post-processor: quarantined nodes never reach the response synthesizer.",
    code: `from trustlens_client import TrustLensPostprocessor

query_engine = index.as_query_engine(
    node_postprocessors=[TrustLensPostprocessor("${origin}/api")]
)`,
  },
  "MCP": {
    lang: "json",
    note: "Claude Desktop / any MCP client. Ask: “check listing L0042 with TrustLens before recommending it”.",
    code: `{
  "mcpServers": {
    "trustlens": { "url": "http://laptop2:7000/mcp" }
  }
}

// or run locally over stdio:
// { "command": "python", "args": ["-m", "trustlens.mcp_server"] }`,
  },
};

export default function IntegratePage() {
  const [tab, setTab] = useState("LangChain");
  const s = SNIPPETS[tab];
  return (
    <div>
      <PageHead kicker="07 · Integrate" title={<>One call before <em className="text-signal">your model reads.</em></>} />
      <p className="max-w-2xl text-ink-2 mb-6">TrustLens is a layer, not a rewrite. Put it between your retriever (or crawler, or upload form) and your LLM. Everything below talks to this same running server.</p>
      <div className="flex flex-wrap gap-2 mb-3">
        {Object.keys(SNIPPETS).map((k) => (
          <button key={k} onClick={() => setTab(k)} className={`btn !py-1.5 text-sm ${tab === k ? "bg-ink text-paper" : "border border-ink/20"}`}>{k}</button>
        ))}
      </div>
      <div className="panel overflow-hidden">
        <div className="flex justify-between items-center px-4 py-2 border-b border-rule bg-paper-2/60">
          <span className="eyebrow">{s.lang}</span>
          <button className="mono text-xs hover:text-signal" onClick={() => navigator.clipboard?.writeText(s.code)}>copy</button>
        </div>
        <pre className="mono text-[13px] leading-relaxed p-5 overflow-auto bg-ink text-paper">{s.code}</pre>
      </div>
      <p className="mt-3 text-sm text-ink-2">{s.note}</p>

      <div className="grid md:grid-cols-3 gap-4 mt-8">
        {[
          ["Retrieval apps", "Filter retrieved chunks, images or products before generation. Works with LangChain, LlamaIndex or plain Python."],
          ["Agents & browsers", "Give your agent the MCP tools. It can call get_trust_card before it trusts a page, a document or a product."],
          ["Upload pipelines", "Run the batch screen on new listings, resumes or papers as they arrive. Quarantine before they are indexed."],
        ].map(([t, d]) => (
          <div key={t} className="panel p-5"><div className="display text-xl">{t}</div><p className="text-sm text-ink-2 mt-1">{d}</p></div>
        ))}
      </div>
    </div>
  );
}
