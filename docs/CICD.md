# CI/CD setup (one time)

1. Push the repo to GitHub. `ci.yml` runs immediately on GitHub's free runners.
2. **GHCR:** Settings → Actions → General → Workflow permissions → *Read and write*. Images go to
   `ghcr.io/<owner>/trustlens-app` and `trustlens-ui`. Set `REGISTRY=ghcr.io/<owner>` in Laptop 2's `.env`.
3. **Self-hosted runner on Laptop 2:** Settings → Actions → Runners → *New self-hosted runner*, follow the
   commands, add the label `trustlens-laptop2`, install it as a service. Check out the repo in the runner's work
   dir once and copy `.env`, `models/` and `data/raw/` there. The workflows use `clean: false`, so they survive.
4. **Branch protection:** require `ci / backend`, `ci / frontend` and `ci / images` before merging to `main`.
5. Optional backup link: create a Hugging Face Space (Docker SDK). Add the repo variable `HF_SPACE=<user>/<space>`
   and the secret `HF_TOKEN`. Tags `v*` deploy it.

**What "deployed" means:** after `cd.yml`, Laptop 2 runs the new images, the smoke test has passed,
`dvc repro evaluate` has written `artifacts/metrics/summary.json` (logged to MLflow), and the **Reports**
page shows those numbers with the commit hash. `history.jsonl` keeps one line per evaluated deploy.
