#!/usr/bin/env python3
"""
Release Archive Sync Engine for SA DIT Sign Index.
- Archives sign images and PDF specification documents to GitHub Releases under tags like 'sign-archive-1'.
- Single-Copy Guarantee: Computes SHA-256 hashes to prevent redundant uploads.
- Version Tracking: If a sign is modified at source, uploads a versioned copy (_v2, _v3).
- No Deletions: Signs removed from source remain preserved in GitHub Releases.
- Audit Log: Appends records to CHANGELOG.md and public/data/changelog.json.
"""

import os
import sys
import json
import hashlib
import subprocess
from datetime import datetime, timezone
from typing import Dict, Any, List, Optional

CHANGELOG_PATH = "CHANGELOG.md"
CHANGELOG_JSON_PATH = "public/data/changelog.json"

def calculate_sha256(filepath: str) -> str:
    h = hashlib.sha256()
    with open(filepath, 'rb') as f:
        while chunk := f.read(65536):
            h.update(chunk)
    return h.hexdigest()

def get_release_status_list(repo_slug: Optional[str] = None) -> List[Dict[str, Any]]:
    cmd = ["gh", "release", "list", "--json", "tagName,assets", "--limit", "100"]
    if repo_slug:
        cmd.extend(["--repo", repo_slug])

    res = subprocess.run(cmd, capture_output=True, text=True)
    if res.returncode != 0:
        return []
    try:
        releases = json.loads(res.stdout)
        valid = []
        for r in releases:
            tag = r.get("tagName", "")
            if tag == "sign-archive" or tag.startswith("sign-archive-"):
                valid.append(r)
        
        def release_sort_key(rel):
            tag = rel["tagName"]
            if tag == "sign-archive":
                return 1
            parts = tag.split("-")
            try:
                return int(parts[-1])
            except ValueError:
                return 999
        valid.sort(key=release_sort_key)
        return valid
    except Exception:
        return []

class ReleaseManager:
    def __init__(self, repo_slug: Optional[str] = None, max_assets: int = 900):
        self.repo_slug = repo_slug
        self.max_assets = max_assets
        self.asset_counts: Dict[str, int] = {}
        self._init_releases()

    def _init_releases(self):
        releases = get_release_status_list(self.repo_slug)
        if not releases:
            self.active_tag = "sign-archive-1"
            self.asset_counts[self.active_tag] = 0
            return

        for r in releases:
            tag = r.get("tagName", "")
            cnt = len(r.get("assets", []))
            self.asset_counts[tag] = cnt

        latest = releases[-1]
        latest_tag = latest.get("tagName", "sign-archive-1")
        if self.asset_counts.get(latest_tag, 0) < self.max_assets:
            self.active_tag = latest_tag
        else:
            self.active_tag = self._get_next_tag(latest_tag)
            self.asset_counts[self.active_tag] = 0

    def _get_next_tag(self, current_tag: str) -> str:
        parts = current_tag.split("-")
        try:
            num = int(parts[-1]) + 1
        except ValueError:
            num = len(self.asset_counts) + 1
        return f"sign-archive-{num}"

    def get_tag_for_upload(self) -> str:
        count = self.asset_counts.get(self.active_tag, 0)
        if count >= self.max_assets:
            self.active_tag = self._get_next_tag(self.active_tag)
            self.asset_counts[self.active_tag] = 0
            sys.stderr.write(f"Rolled over to new release: {self.active_tag} (reached {self.max_assets} assets)\n")
        return self.active_tag

    def record_upload(self, tag: str):
        self.asset_counts[tag] = self.asset_counts.get(tag, 0) + 1

def ensure_release_exists(tag: str, repo_slug: Optional[str] = None):
    check_cmd = ["gh", "release", "view", tag]
    if repo_slug:
        check_cmd.extend(["--repo", repo_slug])

    res = subprocess.run(check_cmd, capture_output=True, text=True)
    if res.returncode != 0:
        sys.stderr.write(f"Creating GitHub Release '{tag}'...\n")
        title = f"SA DIT Sign Index Binary Archive ({tag})"
        create_cmd = [
            "gh", "release", "create", tag,
            "--title", title,
            "--notes", f"Permanent immutable archive of South Australia DIT Standard Road Sign Index assets (Release: {tag}).",
        ]
        if repo_slug:
            create_cmd.extend(["--repo", repo_slug])
        create_res = subprocess.run(create_cmd, capture_output=True, text=True)
        if create_res.returncode != 0:
            sys.stderr.write(f"[ERROR] Failed to create release {tag}: {create_res.stderr}\n")

def upload_release_asset(tag: str, filepath: str, asset_name: str, repo_slug: Optional[str] = None) -> bool:
    ensure_release_exists(tag, repo_slug)
    cmd = [
        "gh", "release", "upload", tag,
        f"{filepath}#{asset_name}",
        "--clobber"
    ]
    if repo_slug:
        cmd.extend(["--repo", repo_slug])

    res = subprocess.run(cmd, capture_output=True, text=True)
    if res.returncode != 0:
        sys.stderr.write(f"[ERROR] Failed to upload asset {asset_name} to {tag}: {res.stderr}\n")
    return res.returncode == 0

def update_changelog(changes: List[Dict[str, Any]]):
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

    md_lines = ["# Changelog - SA DIT Sign Index Archive\n"]
    for record in existing_changelog:
        md_lines.append(f"## Sync Run: {record['timestamp']}\n")
        for c in record['changes']:
            md_lines.append(f"- **{c['type'].upper()}**: Sign #{c['id']} — {c.get('name', '')}")
        md_lines.append("")

    with open(CHANGELOG_PATH, 'w', encoding='utf-8') as f:
        f.write("\n".join(md_lines))

    print(f"Changelog updated with {len(changes)} events.")
