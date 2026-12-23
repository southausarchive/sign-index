#!/usr/bin/env python3
"""
Scraper, Binary Archiver, and Static Catalog Generator for SA DIT Standard Road Sign Index.
- Scrapes sign indexes, series, and sign records via DIT API.
- Downloads sign images and PDFs temporarily and uploads them to GitHub Releases.
- Links catalog entries directly to permanent GitHub Release asset download URLs.
- Supports sample size limits (`--limit N`) and verbose debugging (`--debug`).
"""

import os
import sys
import json
import time
import argparse
import tempfile
import urllib.request
import urllib.parse
from datetime import datetime, timezone
from typing import Optional, Dict, Any, List

import signal
signal.signal(signal.SIGTERM, lambda s, f: sys.exit(0))
signal.signal(signal.SIGINT, lambda s, f: sys.exit(0))

from release_archive import ReleaseManager, upload_release_asset, update_changelog, calculate_sha256

API_BASE = "https://d2pagjgnt5.execute-api.ap-southeast-2.amazonaws.com/Production/api/v1"
ASSET_BASE = "https://signindex.dit.sa.gov.au/assets"
GITHUB_REPO = os.environ.get("GITHUB_REPOSITORY", "southausarchive/sign-index")

DEFAULT_HEADERS = {
    'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36',
    'Accept': 'application/json, text/plain, */*',
}

class SignIndexScraper:
    def __init__(self, manifest_path: str = "data/manifest.json",
                 delay: float = 0.05, limit: int = 0, debug: bool = False):
        self.manifest_path = manifest_path
        self.delay = delay
        self.limit = limit
        self.debug = debug
        self.manifest = self._load_manifest()
        self.release_manager = ReleaseManager(repo_slug=GITHUB_REPO)

    def _log(self, msg: str):
        if self.debug:
            print(f"[DEBUG] {msg}", file=sys.stderr)

    def _load_manifest(self) -> Dict[str, Any]:
        if os.path.exists(self.manifest_path):
            try:
                with open(self.manifest_path, 'r', encoding='utf-8') as f:
                    return json.load(f)
            except Exception as e:
                print(f"[WARN] Failed to load manifest: {e}", file=sys.stderr)
        return {"signs": {}, "last_updated": None}

    def save_manifest(self):
        os.makedirs(os.path.dirname(self.manifest_path), exist_ok=True)
        self.manifest["last_updated"] = datetime.now(timezone.utc).isoformat()
        with open(self.manifest_path, 'w', encoding='utf-8') as f:
            json.dump(self.manifest, f, indent=2)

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

    def download_to_temp(self, url: str, temp_filepath: str) -> bool:
        try:
            req = urllib.request.Request(url, headers=DEFAULT_HEADERS)
            with urllib.request.urlopen(req, timeout=30) as resp, open(temp_filepath, 'wb') as out:
                out.write(resp.read())
            return True
        except Exception as e:
            print(f"[ERROR] Failed to download {url}: {e}", file=sys.stderr)
            return False

    def scrape(self):
        print("Starting DIT Sign Index scrape & GitHub Release archiving...")
        
        indexes = self.fetch_api("/signIndexes") or []
        index_map = {item['id']: item for item in indexes}
        print(f"Fetched {len(indexes)} sign categories.")

        series_list = self.fetch_api("/series") or []
        series_map = {item['id']: item for item in series_list}
        print(f"Fetched {len(series_list)} sign series.")

        signs = self.fetch_api("/signs") or []
        print(f"Fetched {len(signs)} total signs from API.")

        if self.limit > 0:
            signs = signs[:self.limit]
            print(f"Sample limit applied: restricted to first {self.limit} signs.")

        catalog_signs = []
        tree_hierarchy = {}
        changelog_events = []

        for idx in indexes:
            cat_name = idx.get('name', 'Uncategorized').strip()
            tree_hierarchy[cat_name] = {
                "id": idx.get('id'),
                "name": cat_name,
                "series": {}
            }

        for i, sign in enumerate(signs):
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

            # Archive assets to GitHub Releases
            tag = self.release_manager.get_tag_for_upload()
            
            thumb_filename = f"thumb_{sign_id}.png"
            normal_filename = f"sign_{sign_id}.png"
            
            thumb_url_source = f"{ASSET_BASE}/signs/thumbs/{sign_id}.png"
            normal_url_source = f"{ASSET_BASE}/signs/normal/{sign_id}.png"

            pdf_url_source = f"{API_BASE}/signs/pdf/{sign_id}" if sign.get('pdfFileOption') == 'Y' else None
            pdf_filename = f"spec_{sign_id}.pdf" if pdf_url_source else None

            # Download & upload thumbnail
            thumb_release_url = f"https://github.com/{GITHUB_REPO}/releases/download/{tag}/{thumb_filename}"
            normal_release_url = f"https://github.com/{GITHUB_REPO}/releases/download/{tag}/{normal_filename}"
            pdf_release_url = f"https://github.com/{GITHUB_REPO}/releases/download/{tag}/{pdf_filename}" if pdf_filename else None

            with tempfile.TemporaryDirectory() as tmpdir:
                # Thumbnail
                t_path = os.path.join(tmpdir, thumb_filename)
                if self.download_to_temp(thumb_url_source, t_path):
                    if upload_release_asset(tag, t_path, thumb_filename, repo_slug=GITHUB_REPO):
                        self.release_manager.record_upload(tag)

                # Normal Image
                n_path = os.path.join(tmpdir, normal_filename)
                if self.download_to_temp(normal_url_source, n_path):
                    if upload_release_asset(tag, n_path, normal_filename, repo_slug=GITHUB_REPO):
                        self.release_manager.record_upload(tag)

                # PDF Spec
                if pdf_url_source and pdf_filename:
                    p_path = os.path.join(tmpdir, pdf_filename)
                    if self.download_to_temp(pdf_url_source, p_path):
                        if upload_release_asset(tag, p_path, pdf_filename, repo_slug=GITHUB_REPO):
                            self.release_manager.record_upload(tag)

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
                "imageUrl": normal_release_url,
                "thumbUrl": thumb_release_url,
                "pdfUrl": pdf_release_url
            }

            tree_hierarchy[cat_name]["series"][series_name]["signs"].append(sign_record)
            catalog_signs.append(sign_record)

            str_id = str(sign_id)
            if str_id not in self.manifest["signs"]:
                self.manifest["signs"][str_id] = {"first_seen": datetime.now(timezone.utc).isoformat()}
                changelog_events.append({"type": "add", "id": sign_id, "name": sign.get('name')})

            if (i + 1) % 50 == 0:
                print(f"Processed and archived {i + 1}/{len(signs)} signs...")

        self.save_manifest()
        if changelog_events:
            update_changelog(changelog_events)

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
            pdf_badge = f"[📄 PDF]({s['pdfUrl']})" if s['pdfUrl'] else "—"
            name_clean = (s['name'] or '').replace('|', '-').replace('\n', ' ')
            md_lines.append(f"| {s['id']} | {s['category']} | {s['series']} | [{name_clean}]({s['imageUrl']}) | {pdf_badge} |")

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
    print("Scraping, GitHub Release archiving, and catalog generation completed successfully.")

if __name__ == "__main__":
    main()
