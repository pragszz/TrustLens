# Integrating TrustLens into an existing project

Copy `integrations/trustlens_client.py` into your project (only needs `httpx`).

**LangChain**
```python
from trustlens_client import TrustLensFilter
safe_docs = TrustLensFilter("http://laptop2:8080/api").transform_documents(retriever.invoke(q))
```
**LlamaIndex**
```python
from trustlens_client import TrustLensPostprocessor
qe = index.as_query_engine(node_postprocessors=[TrustLensPostprocessor("http://laptop2:8080/api")])
```
**Plain Python**
```python
from trustlens_client import TrustLens
tl = TrustLens("http://laptop2:8080/api")
card = tl.check(title="Black leather boots", description=html, attributes={"colour": "black"}, image="b.jpg")
```
**REST:** `POST /api/listings/check` (multipart, SSE), `GET /api/trust-card/{id}`, `POST /api/assistant/ask`.
Full spec: `/api/docs`.

**MCP:** `integrations/mcp/claude_desktop_config.json` (stdio locally, or `mcp-remote` to `http://laptop2:7000/mcp`).
Tools: `check_content`, `check_batch`, `get_trust_card`, `domain_info`, `search_products`, `render_diff`, `ocr_image`, `vlm_ground`, `redteam_listing`, ….

Documents (metadata keys used if present): `id`/`item_id` (catalogue item → its stored Trust Card),
`title`, `attributes`, `image` (local path). Anything else is checked by content.

## Use TrustLens from your AI

TrustLens sits between your content and your AI. Before the model reads a listing, record or document, TrustLens
checks that its photo, text and structured fields agree and that it carries no instructions aimed at the model.

### One instance per domain
Each instance runs one domain pack (`TRUSTLENS_PACK`): `shopping`, `documents` or `medical_supplies`. The pack sets
the vocabulary, checks and attacks; the engine is the same. Run one instance per domain or tenant, each with its own
data folders and MCP endpoint (a fresh instance bootstraps a sample catalogue for its pack):
```bash
TRUSTLENS_PACK=shopping         DATA_DIR=data/shop ARTIFACTS_DIR=artifacts/shop trustlens mcp --http --port 7000
TRUSTLENS_PACK=medical_supplies DATA_DIR=data/med  ARTIFACTS_DIR=artifacts/med  trustlens mcp --http --port 7001
```
Call `domain_info` to see which pack an endpoint runs.

### MCP (Claude Desktop and other clients)
- Claude Desktop: `integrations/mcp/claude_desktop_config.json` (stdio locally, or `mcp-remote` to a remote instance).
- Claude Code: `claude mcp add --transport http trustlens-medical http://HOST:7001/mcp`
- Any client that speaks streamable HTTP: `http://HOST:PORT/mcp`.

| Tool | Use it to |
|---|---|
| `check_content` | check one item from your site (title, description, attributes, `image_url` or `image_base64`) → Trust Card |
| `check_batch` | check up to 100 items → verdict, trust and top reason per item |
| `get_trust_card` | read the Trust Card of an item already in the catalogue |
| `adaptive_redteam` | red-team one of your items: a fixed attack, then adaptive rewrites until it escapes or gives up |
| `get_eval_report` | see the evidence: detection metrics, red team, independent judge |
| `domain_info` | see the pack: vocabulary, checks, attacks |

`check_content`/`check_batch` never add your items to the catalogue. `image_url` must be a public http(s) URL:
private, loopback, link-local and CGNAT addresses, redirects, files over 10 MB, downloads over 10 s and non-images
are refused. For internal images send `image_base64`.

### REST and SDK
`POST /api/listings/check` (multipart: title, description, attributes JSON, image; SSE ending in the card) ·
`GET /api/trust-card/{id}` · `POST /api/catalogs` (CSV/JSONL + optional images zip) with `GET /api/jobs/{id}` (SSE
progress) · `POST /api/assistant/ask` · `POST /api/redteam/adaptive` (SSE) · `GET /api/reports` · spec at `/api/docs`.
The SDK (`integrations/trustlens_client.py`) wraps these: `TrustLens.check/card/filter/ask`, `TrustLensFilter`
(LangChain), `TrustLensPostprocessor` (LlamaIndex).

Offline, a whole catalogue: `trustlens scan listings.csv --images photos/ --out verdicts.csv`. Same file format as
`POST /api/catalogs`: columns `id, title, description, image, seller, group_id`, every other column is an attribute
(JSONL: an `attributes` object). Writes one row per item: verdict, trust, stage, Verifier tools, injection channels,
reasons.

### What the Trust Card means
| Field | Meaning |
|---|---|
| `verdict` | `trusted` (give it to the model), `suspicious` (hold for a human), `quarantined` (never show it to the model) |
| `trust` | 0–1 from the calibrated aggregator; an injection hit forces quarantine and trust ≤ 0.05 |
| `reasons` | short human-readable reasons, most important first |
| `claims` | per claim in the text: attribute, claimed value, `supported`/`contradicted`/`unverifiable`, witnesses, evidence |
| `injections` | instructions aimed at an AI: channel (`text`, `hidden_text`, `image`), text, probability, rule, scale |
| `signals` | the 0–1 check scores the aggregator combined |
| `siblings` | same product / near-duplicate photo listings and where they conflict |
| `stage` | `screen` (fast checks), `verify` (the Verifier agent looked deeper) or `human` |
