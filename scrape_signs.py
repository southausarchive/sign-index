#!/usr/bin/env python3
"""
Scraper and Static Catalog Generator for SA DIT Standard Road Sign Index.
- Scrapes sign indexes, series, and sign records via DIT API.
- Captures Sign Code, Name, Description, Category, Series, Dimensions, Images, and PDFs.
- Supports sample size limits (`--limit N`) and verbose debugging (`--debug`).
- Maintains persistent document records in data/manifest.json.
- Generates:
    - public/data/catalog.json (structured sign catalog & hierarchy)
    - CATALOG.md (formatted Markdown table index)
"""

import os
import sys
import json
import time
import argparse
import hashlib
import urllib.request
import urllib.parse
from datetime import datetime, timezone
from typing import Optional, Dict, Any, List

import signal
signal.signal(signal.SIGTERM, lambda s, f: sys.exit(0))
signal.signal(signal.SIGINT, lambda s, f: sys.exit(0))

API_BASE = "https://d2pagjgnt5.execute-api.ap-southeast-2.amazonaws.com/Production/api/v1"

DEFAULT_HEADERS = {
    'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36',
    'Accept': 'application/json, text/plain, */*',
}

class SignIndexScraper:
    def __init__(self, manifest_path: str = "data/manifest.json",
                 delay: float = 0.2, limit: int = 0, debug: bool = False):
        self.manifest_path = manifest_path
        self.delay = delay
        self.limit = limit
        self.debug = debug
        self.manifest = self._load_manifest()

    def _log(self, msg: str):
        if self.debug:
            print(f"[DEBUG] {msg}", file=sys.stderr)

    def _load_manifest(self) -> Dict[str, Any]:
        if os.path.exists(self.manifest_path):
            try:
                with open(self.manifest_path, 'r', encoding='utf-8') as f:
                    data = json.load(f)
                    self._log(f"Loaded existing manifest with {len(data.get('signs', {}))} records.")
                    return data
            except Exception as e:
                print(f"[WARN] Failed to load manifest: {e}", file=sys.stderr)
        return {"signs": {}, "last_updated": None}

    def save_manifest(self):
        os.makedirs(os.path.dirname(self.manifest_path), exist_ok=True)
        self.manifest["last_updated"] = datetime.now(timezone.utc).isoformat()
        with open(self.manifest_path, 'w', encoding='utf-8') as f:
            json.dump(self.manifest, f, indent=2)
        self._log(f"Manifest saved to {self.manifest_path}")

    def fetch_api(self, endpoint: str) -> Any:
        url = f"{API_BASE}{endpoint}"
        self._log(f"Fetching API: {url}")
        req = urllib.request.Request(url, headers=DEFAULT_HEADERS)
        try:
            with urllib.request.urlopen(req, timeout=30) as resp:
                data = json.loads(resp.read().decode('utf-8'))
                time.sleep(self.delay)
                return data
        except Exception as e:
            print(f"[ERROR] Failed to fetch {url}: {e}", file=sys.stderr)
            return None

    def scrape(self):
        print("Starting DIT Sign Index scrape...")
        
        # 1. Fetch categories (Sign Indexes)
        indexes = self.fetch_api("/signIndexes") or []
        index_map = {item['id']: item for item in indexes}
        print(f"Fetched {len(indexes)} sign categories.")

        # 2. Fetch series
        series_list = self.fetch_api("/series") or []
        series_map = {item['id']: item for item in series_list}
        print(f"Fetched {len(series_list)} sign series.")

        # 3. Fetch all signs
        signs = self.fetch_api("/signs") or []
        print(f"Fetched {len(signs)} total signs from API.")

        if self.limit > 0:
            signs = signs[:self.limit]
            print(f"Sample limit applied: restricted to first {self.limit} signs.")

        catalog_signs = []
        tree_hierarchy = {}

        for idx in indexes:
            cat_name = idx.get('name', 'Uncategorized').strip()
            tree_hierarchy[cat_name] = {
                "id": idx.get('id'),
                "name": cat_name,
                "series": {}
            }

        for sign in signs:
            sign_id = sign.get('id')
            series_id = sign.get('seriesId')
            
            series_obj = series_map.get(series_id, {})
            index_id = series_obj.get('signIndexId')
            index_obj = index_map.get(index_id, {"name": "General"})
            
            cat_name = index_obj.get('name', 'General').strip()
            series_name = series_obj.get('name', 'General Series').strip()

            if cat_name not in tree_hierarchy:
                tree_hierarchy[cat_name] = {"id": index_id, "name": cat_name, "series": {}}
            if series_name not in tree_hierarchy[cat_name]["series"]:
                tree_hierarchy[cat_name]["series"][series_name] = {"id": series_id, "name": series_name, "signs": []}

            sign_record = {
                "id": sign_id,
                "seriesId": series_id,
                "category": cat_name,
                "series": series_name,
                "name": sign.get('name'),
                "description": sign.get('description'),
                "pdfFileOption": sign.get('pdfFileOption'),
                "fundedOption": sign.get('fundedOption'),
                "createdDate": sign.get('createdDate'),
                "updatedDate": sign.get('updatedDate'),
                "detail": sign.get('detail', []),
                "imageUrl": f"https://d2pagjgnt5.execute-api.ap-southeast-2.amazonaws.com/Production/api/v1/signs/normal/{sign_id}.png",
                "thumbUrl": f"https://d2pagjgnt5.execute-api.ap-southeast-2.amazonaws.com/Production/api/v1/signs/thumbs/{sign_id}.png",
                "pdfUrl": f"https://d2pagjgnt5.execute-api.ap-southeast-2.amazonaws.com/Production/api/v1/signs/pdf/{sign_id}" if sign.get('pdfFileOption') == 'Y' else None
            }

            tree_hierarchy[cat_name]["series"][series_name]["signs"].append(sign_record)
            catalog_signs.append(sign_record)

            str_id = str(sign_id)
            if str_id not in self.manifest["signs"]:
                self.manifest["signs"][str_id] = {
                    "first_seen": datetime.now(timezone.utc).isoformat(),
                    "versions": []
                }

        self.save_manifest()
        return catalog_signs, tree_hierarchy

    def generate_outputs(self, catalog_signs: List[Dict[str, Any]], tree_hierarchy: Dict[str, Any],
                         catalog_json_path: str = "public/data/catalog.json",
                         catalog_md_path: str = "CATALOG.md"):
        
        os.makedirs(os.path.dirname(catalog_json_path), exist_ok=True)
        
        catalog_payload = {
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "total_signs": len(catalog_signs),
            "categories": tree_hierarchy,
            "signs": catalog_signs
        }

        with open(catalog_json_path, 'w', encoding='utf-8') as f:
            json.dump(catalog_payload, f, indent=2)
        print(f"Catalog JSON written to {catalog_json_path}")

        md_lines = [
            "# SA DIT Standard Road Sign Index - Catalog",
            f"\n*Generated at: {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M:%S UTC')}*",
            f"\nTotal Signs Cataloged: **{len(catalog_signs)}**\n",
            "| ID | Category | Series | Name / Description | PDF |",
            "|---|---|---|---|---|"
        ]

        for s in catalog_signs:
            pdf_badge = "📄 PDF" if s['pdfUrl'] else "—"
            name_clean = (s['name'] or '').replace('|', '-').replace('\n', ' ')
            md_lines.append(f"| {s['id']} | {s['category']} | {s['series']} | {name_clean} | {pdf_badge} |")

        with open(catalog_md_path, 'w', encoding='utf-8') as f:
            f.write("\n".join(md_lines))
        print(f"Catalog Markdown written to {catalog_md_path}")

def main():
    parser = argparse.ArgumentParser(description="Scrape SA DIT Standard Road Sign Index")
    parser.add_argument("--limit", type=int, default=0, help="Limit number of signs to scrape (0 for all)")
    parser.add_argument("--debug", action="store_true", help="Enable verbose debug logging")
    parser.add_argument("--manifest", default="data/manifest.json", help="Path to manifest JSON")
    parser.add_argument("--catalog-json", default="public/data/catalog.json", help="Path to catalog JSON")
    parser.add_argument("--catalog-md", default="CATALOG.md", help="Path to catalog Markdown")
    args = parser.parse_args()

    scraper = SignIndexScraper(manifest_path=args.manifest, limit=args.limit, debug=args.debug)
    signs, tree = scraper.scrape()
    scraper.generate_outputs(signs, tree, catalog_json_path=args.catalog_json, catalog_md_path=args.catalog_md)
    print("Scraping and catalog generation completed successfully.")

if __name__ == "__main__":
    main()
