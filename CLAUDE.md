# MathML 3 Testsuite

This repo is a local mirror of the W3C MathML 3 Full Testsuite.

## Quick facts

- **11,287 files** — 1,665 `.mml` MathML sources + 8,380 `.xhtml` test pages + 1,238 images
- **1,675 unique test cases**, each available in 5–6 view variants
- **Source**: https://www.w3.org/Math/testsuite/build/main/overview.html
- **43 known broken URLs** on the W3C server (missing `full5` variants, malformed links)

## Running the scraper

```bash
pip install -r requirements.txt
python3 scripts/scrape.py
```

The scraper is idempotent — re-running it skips existing files.

## Directory structure

All files mirror the remote `https://www.w3.org/Math/testsuite/build/main/` path under `Math/testsuite/build/main/` in this repo.
