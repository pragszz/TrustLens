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
Tools: `get_trust_card`, `check_item`, `search_products`, `render_diff`, `ocr_image`, `vlm_ground`, `redteam_listing`, ….

Documents (metadata keys used if present): `id`/`item_id` (catalogue item → its stored Trust Card),
`title`, `attributes`, `image` (local path). Anything else is checked by content.
