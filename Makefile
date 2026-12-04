# Shortcuts. `make help` lists them.
.PHONY: help install demo test pipeline up-mock up-lite up-standard up-client public down logs models-lite models-standard ui

help:            ## show targets
	@grep -E '^[a-z-]+:.*##' Makefile | sed 's/:.*##/\t/'
install:         ## python env (mock) + frontend deps
	pip install -e ".[dev]" && cd frontend && npm install
demo:            ## one process: sample data + API + built UI on :8080 (no Docker, no models)
	cd frontend && npm run build && cd .. && TRUSTLENS_PROFILE=mock trustlens demo
test:            ## tests incl. quality gate
	TRUSTLENS_PROFILE=mock pytest -q
pipeline:        ## dvc repro (respects params.yaml / TRUSTLENS_PROFILE)
	dvc repro
up-mock:         ## docker: mock profile (any machine)
	docker compose --profile mock up -d --build
up-lite:         ## docker: Laptop 1 standalone
	docker compose --profile lite up -d
up-standard:     ## docker: Laptop 2 server
	docker compose --profile standard up -d
up-client:       ## docker: Laptop 1 using Laptop 2 over Tailscale
	docker compose --profile client up -d
public:          ## public HTTPS link + QR for judges
	docker compose --profile standard --profile public up -d && bash scripts/public_link.sh
down:            ## stop everything
	docker compose --profile mock --profile lite --profile standard --profile client --profile public --profile eval down
logs:            ## follow logs
	docker compose logs -f --tail=50
models-lite:     ## download GGUFs for Laptop 1
	bash scripts/download_models.sh lite
models-standard: ## download GGUFs for Laptop 2 (+ judge)
	bash scripts/download_models.sh standard --judge
ui:              ## frontend dev server on :5173 (proxies /api to :8080)
	cd frontend && npm run dev
