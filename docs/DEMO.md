# Live demo for the judges (8 minutes)

**Before:** Laptop 2: `make up-standard && make public` (QR code on slide 1) · warm up the models with one
Check · Laptop 1: `make up-client`, with `make up-lite` ready as fallback · terminal open at
`integrations/examples`.

| Time | Screen | Say / do |
|---|---|---|
| 0–1 | Slides | Four real attacks: Comet screenshot (faint text), Gemini image-scaling, 18 arXiv papers with hidden prompts, ChatGPT search hidden text. |
| 1–3 | **Shop assistant** | Query `green boots` (or the first suggestion). On the left, plain RAG puts the keyword-stuffed listing first and repeats "best value". On the right, TrustLens shows image-verified facts plus the *Filtered evidence* drawer. |
| 3–5 | **Red-team studio** | "Scan the QR, try to fool it." Show P6 `scaling`, then *Write your own*. The Caught / Escaped counters and the leaderboard update live. Escapes feed calibration. |
| 5–6 | Terminal | `python existing_rag_app.py "green boots"` → planted instruction in context. Add `--trust` → it's gone. "One line in your existing project." Optional: Claude Desktop calls `get_trust_card` over MCP. |
| 6–7 | **Reports** + MLflow | Numbers from the last CD run, with commit hash. Open one Verifier trace in MLflow (tool calls, latency). |
| 7–8 | Settings → Documents pack | Drop a real hidden-prompt arXiv PDF render → *hidden from humans, visible to AI*. |

**Fallbacks:**
- No internet: use the Tailscale URL on a phone hotspot.
- Laptop 2 down: switch to Laptop 1 running `lite`.
- Everything down: play the GIFs recorded during the dry run (record with the browser's screen recorder).
