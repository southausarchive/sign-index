#!/usr/bin/env python3
"""
SEO & Sitemap Generator for SA DIT Sign Index Archive.
"""

import os
import json
from datetime import datetime, timezone

def generate_sitemap():
    catalog_path = "public/data/catalog.json"
    if not os.path.exists(catalog_path):
        print("Catalog JSON not found, skipping sitemap generation.")
        return

    with open(catalog_path, 'r', encoding='utf-8') as f:
        data = json.load(f)

    base_url = "https://southausarchive.github.io/sign-index/"
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")

    sitemap_xml = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">',
        f'  <url><loc>{base_url}</loc><lastmod>{today}</lastmod><changefreq>daily</changefreq><priority>1.0</priority></url>'
    ]

    for sign in data.get("signs", []):
        # Add sign entry
        sitemap_xml.append(f'  <url><loc>{base_url}#sign-{sign["id"]}</loc><lastmod>{today}</lastmod><changefreq>monthly</changefreq><priority>0.6</priority></url>')

    sitemap_xml.append('</urlset>')

    sitemap_path = "public/sitemap.xml"
    with open(sitemap_path, 'w', encoding='utf-8') as f:
        f.write("\n".join(sitemap_xml))
    print(f"Sitemap written to {sitemap_path} with {len(data.get('signs', []))} sign entries.")

if __name__ == "__main__":
    generate_sitemap()
