#!/usr/bin/env python3
"""Update TraceDraw packaging metadata from the latest upstream release."""
from __future__ import annotations

import datetime as dt
import json
import os
import re
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
API = "https://api.github.com/repos/tracedraw/tracedraw/releases?per_page=30"


def get_json(url: str):
    headers = {
        "Accept": "application/vnd.github+json",
        "User-Agent": "tracedraw-packaging",
    }
    token = os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN")
    if token:
        headers["Authorization"] = f"Bearer {token}"
    request = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(request, timeout=30) as response:
        return json.load(response)


def version_key(version: str) -> tuple[int, ...]:
    return tuple(int(part) for part in version.split("."))


def current_version() -> str:
    flatpak = (ROOT / "flatpak/io.github.igtoth.tracedraw.yml").read_text()
    snap = (ROOT / "snap/snap/snapcraft.yaml").read_text()
    flatpak_version = re.search(r"releases/download/v([0-9.]+)/", flatpak)
    snap_version = re.search(r"^version:\s*'([^']+)'", snap, re.MULTILINE)
    if not flatpak_version or not snap_version or flatpak_version.group(1) != snap_version.group(1):
        raise SystemExit("Flatpak and Snap versions do not agree")
    return flatpak_version.group(1)


def latest_release():
    releases = get_json(API)
    candidates = []
    for release in releases:
        tag = release.get("tag_name", "")
        version = tag.removeprefix("v")
        if release.get("draft") or release.get("prerelease") or not re.fullmatch(r"\d+\.\d+\.\d+", version):
            continue
        archive = next((asset for asset in release.get("assets", []) if re.fullmatch(rf"tracedraw-{re.escape(version)}-linux-x86_64\.tar\.gz", asset.get("name", ""))), None)
        if archive:
            candidates.append((version_key(version), release, archive))
    if not candidates:
        raise SystemExit("No stable upstream x86_64 Linux release archive found")
    return max(candidates, key=lambda item: item[0])


def replace_once(path: Path, pattern: str, replacement: str) -> None:
    text = path.read_text()
    updated, count = re.subn(pattern, replacement, text, count=1, flags=re.MULTILINE)
    if count != 1:
        raise SystemExit(f"Could not update exactly one match in {path}: {pattern}")
    path.write_text(updated)


def main() -> int:
    version = current_version()
    _, release, archive = latest_release()
    upstream_version = release["tag_name"].removeprefix("v")
    if version_key(upstream_version) <= version_key(version):
        print(f"UP_TO_DATE={version}")
        print(f"UPSTREAM_URL={release['html_url']}")
        print(f"UPSTREAM_TAG={release['tag_name']}")
        return 0

    archive_url = archive["browser_download_url"]
    digest = archive.get("digest", "")
    if not digest.startswith("sha256:"):
        raise SystemExit("Upstream archive has no published SHA-256 digest")
    sha256 = digest.removeprefix("sha256:")
    flatpak = ROOT / "flatpak/io.github.igtoth.tracedraw.yml"
    snap = ROOT / "snap/snap/snapcraft.yaml"
    replace_once(flatpak, r"releases/download/v[0-9.]+/tracedraw-[0-9.]+-linux-x86_64\.tar\.gz", f"releases/download/v{upstream_version}/tracedraw-{upstream_version}-linux-x86_64.tar.gz")
    replace_once(flatpak, r"(?<=sha256: )[0-9a-f]{64}", sha256)
    replace_once(snap, r"^version: '[^']+'$", f"version: '{upstream_version}'")
    replace_once(snap, r"^          sha256=[0-9a-f]{64}$", f"          sha256={sha256}")

    metainfo = ROOT / "flatpak/io.github.igtoth.tracedraw.metainfo.xml"
    metadata = metainfo.read_text()
    release_date = release.get("published_at", "")[:10] or dt.date.today().isoformat()
    if f'version="{upstream_version}"' not in metadata:
        metadata = re.sub(r"(<releases>\n)", rf'\1    <release version="{upstream_version}" date="{release_date}"/>\n', metadata, count=1)
        metainfo.write_text(metadata)

    readme = ROOT / "README.md"
    readme_text = readme.read_text()
    readme_text = re.sub(r"(?<=upstream version \*\*)[0-9.]+(?=\*\*)", upstream_version, readme_text)
    readme_text = re.sub(r"tracedraw-[0-9.]+-x86_64-workdirs\.flatpak", f"tracedraw-{upstream_version}-x86_64-workdirs.flatpak", readme_text)
    readme_text = re.sub(r"tracedraw_[0-9.]+_amd64\.snap", f"tracedraw_{upstream_version}_amd64.snap", readme_text)
    readme.write_text(readme_text)

    print(f"UPDATED={upstream_version}")
    print(f"UPSTREAM_URL={release['html_url']}")
    print(f"UPSTREAM_TAG={release['tag_name']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
