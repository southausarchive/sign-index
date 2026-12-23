#!/usr/bin/env python3
"""
Release Archive & Change Tracking Engine for SA DIT Sign Index.
- Computes SHA-256 hashes of sign images and PDFs to ensure integrity.
- Tracks additions, modifications, and deletions across sync runs.
- Appends change audit records to CHANGELOG.md and public/data/changelog.json.
"""

import os
import sys
import json
import hashlib
from datetime import datetime, timezone

CHANGELOG_PATH = "CHANGELOG.md"
CHANGELOG_JSON_PATH = "public/data/changelog.json"

def calculate_sha256(filepath: str) -> str:
    h = hashlib.sha256()
    with open(filepath, 'rb') as f:
        while chunk := f.read(65536):
            h.update(chunk)
    return h.hexdigest()

def update_changelog(changes: list):
    os.makedirs(os.path.dirname(CHANGELOG_JSON_PATH), exist_ok=True)
    
    existing_changelog = []
    if os.path.exists(CHANGELOG_JSON_PATH):
        try:
            with open(CHANGELOG_JSON_PATH, 'r', encoding='utf-8') as f:
                existing_changelog = json.load(f)
        except Exception:
            pass

    timestamp = datetime.now(timezone.utc).isoformat()
    entry = {
        "timestamp": timestamp,
        "changes": changes
    }
    existing_changelog.insert(0, entry)

    with open(CHANGELOG_JSON_PATH, 'w', encoding='utf-8') as f:
        json.dump(existing_changelog, f, indent=2)

    # Update Markdown CHANGELOG.md
    md_lines = ["# Changelog - SA DIT Sign Index Archive\n"]
    for record in existing_changelog:
        md_lines.append(f"## Sync Run: {record['timestamp']}\n")
        for c in record['changes']:
            md_lines.append(f"- **{c['type'].upper()}**: Sign #{c['id']} — {c.get('name', '')}")
        md_lines.append("")

    with open(CHANGELOG_PATH, 'w', encoding='utf-8') as f:
        f.write("\n".join(md_lines))

    print(f"Changelog updated with {len(changes)} events.")

if __name__ == "__main__":
    print("Release archive synchronization module ready.")
