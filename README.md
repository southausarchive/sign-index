# SA Department for Infrastructure and Transport (DIT) - Standard Road Sign Index

An automated, serverless scraper, historical archiver, and interactive catalog running entirely for free on **GitHub Actions** and hosted on **GitHub Pages**.

It crawls and indexes all road signs and specifications from the [SA DIT Standard Road Sign Index](https://signindex.dit.sa.gov.au/), providing direct access to sign images, metadata, and PDF specifications, complete with historical change tracking.

---

## Features

- **Automated Cloud Scraping**: Runs via GitHub Actions daily (`cron`) or on-demand (`workflow_dispatch`).
- **Complete Asset Archiving**: Captures sign codes, categories, series, descriptions, images, and PDF specification sheets.
- **Historical Change Tracking**: Tracks additions, modifications, and deletions across sync runs with SHA-256 integrity hashes and changelog auditing (`CHANGELOG.md`).
- **Fast Client-Side Search**: Filter signs instantaneously by code, category, series, or keywords.
- **Open Data & Markdown Catalog**: Maintains a complete document list in `CATALOG.md` and machine-readable JSON in `public/data/catalog.json`.

---

## Local Development & Testing

### Scrape Catalog Locally (with Sample Limit & Debug)
```bash
# Scrape the first 20 signs with debug logging enabled
python3 scrape_signs.py --limit 20 --debug

# Scrape all signs
python3 scrape_signs.py --limit 0
```

### Preview Static Site Locally
```bash
cd public
python3 -m http.server 8000
# Open http://localhost:8000 in your browser
```
