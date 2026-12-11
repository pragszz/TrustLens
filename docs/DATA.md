# Real datasets (Laptop 2)

Put raw files under `data/raw/` (git-ignored), then `dvc add data/raw && dvc push`, so Laptop 1 can
`dvc pull data/raw` instead of downloading again.

| Dataset | Get it | Layout expected by `pipeline/data.py` |
|---|---|---|
| Amazon Berkeley Objects (ABO) | listings + small images from the official ABO page (CC BY-NC 4.0) | `data/raw/abo/listings/metadata/listings_*.json.gz`, `data/raw/abo/images/metadata/images.csv.gz`, `data/raw/abo/images/small/…` |
| Fashion Product Images (Myntra), small | Kaggle `paramaggarwal/fashion-product-images-small` (or HF `ashraq/fashion-product-images-small`) | `data/raw/myntra/styles.csv`, `data/raw/myntra/images/<id>.jpg` |
| Shopee – Price Match Guarantee | Kaggle competition data (accept the rules) | `data/raw/shopee/train.csv`, `data/raw/shopee/train_images/` |
| Documents pack | the 18 arXiv papers listed in Lin (2025), arXiv:2507.06185 (use the original versions) + 200 clean papers; render page 1 with `pdf2image` | `data/raw/docs/<id>.pdf` |

Then set `data.source: real` in `params.yaml` and run `dvc repro`. Sizes per laptop are in `params.yaml → data.real`.
