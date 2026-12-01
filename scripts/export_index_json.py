#!/usr/bin/env python3
"""Export every Malfoid Index entry to one JSON file, for people and their agents to read.

Input:  malfoid-index/works.yaml (the listed works) and malfoid-index/greylist.yaml (the unverified
        ones, kept in the file with "greylisted": true so they can be filtered out).
Output: malfoid-index/index.json, committed to git. Rerun this after every change to the index.

The output is sorted in the order the works appear in the YAML files, and it contains no
timestamp, so a rerun with no index change makes no diff. The same blocklist as the site build
applies: a blocked account stops the export.

Usage:
    python3 scripts/export_index_json.py            # writes malfoid-index/index.json
    python3 scripts/export_index_json.py --out other.json
"""
import argparse
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import yaml  # noqa: E402

import build_site  # noqa: E402  (the blocklist and the kind rules live there, so the export matches the site)

SOURCE = os.path.join(ROOT, "malfoid-index", "works.yaml")
GREYLIST = os.path.join(ROOT, "malfoid-index", "greylist.yaml")
DEFAULT_OUT = os.path.join(ROOT, "malfoid-index", "index.json")
SITE = "https://malfoid-index.com/"


def text(v):
    return "" if v is None else str(v).strip()


def urls(value):
    """A list of http(s) links, from a list, a single string or nothing."""
    if value is None:
        return []
    if not isinstance(value, list):
        value = [value]
    return [text(u) for u in value if text(u).startswith(("http://", "https://"))]


def videos_of(w):
    out = []
    for v in w.get("videos") or []:
        if isinstance(v, dict):
            url = text(v.get("url"))
            if url.startswith(("http://", "https://")):
                out.append({"url": url, "label": text(v.get("label")), "also": urls(v.get("also"))})
        elif text(v).startswith(("http://", "https://")):
            out.append({"url": text(v), "label": "", "also": []})
    return out


def items_of(w):
    out = []
    for it in w.get("items") or []:
        if isinstance(it, dict) and text(it.get("title")):
            out.append({"title": text(it.get("title")), "url": text(it.get("url")),
                        "added": text(it.get("added")), "summary": text(it.get("summary")),
                        "also": urls(it.get("also"))})
    return out


def record(w, greylisted):
    tags = w.get("tags") or []
    return {
        "id": text(w.get("id")),
        "title": text(w.get("title")),
        "kinds": build_site.kinds_of(w.get("kind")),
        "creator": text(w.get("creator")),
        "first_name": text(w.get("first_name")),
        "url": text(w.get("url")),
        "also": urls(w.get("also")),
        "language": text(w.get("language")),
        "added": text(w.get("added")),
        "summary": text(w.get("summary")),
        "tags": [text(t) for t in (tags if isinstance(tags, list) else [tags]) if text(t)],
        "length": build_site.length_of(w.get("length")),
        "format": build_site.format_of(w.get("format")),
        "videos": videos_of(w),
        "items": items_of(w),
        "greylisted": greylisted,
    }


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--out", default=DEFAULT_OUT, help="output file (default: malfoid-index/index.json)")
    args = ap.parse_args(argv)

    works = []
    for path, grey in [(SOURCE, False), (GREYLIST, True)]:
        if not os.path.exists(path):
            continue
        with open(path, encoding="utf-8") as f:
            data = yaml.safe_load(f) or {}
        for w in data.get("works") or []:
            if not isinstance(w, dict) or not text(w.get("title")):
                continue
            bad = build_site.blocked_handle(w)
            if bad:
                sys.exit("error: %r links to a blocked account or site %r (see BLOCKED_ACCOUNTS in scripts/build_site.py)"
                         % (text(w.get("title")), bad))
            works.append(record(w, grey))

    dates = [w["added"] for w in works if w["added"]]
    doc = {
        "about": "All entries in the Malfoid Index (malfoid-index.com): fan works about Malfoid, "
                 "Draco Malfoy genderbent, by other people. Generated from malfoid-index/works.yaml "
                 "and greylist.yaml by scripts/export_index_json.py. Do not edit by hand.",
        "site": SITE,
        "latest_added": max(dates) if dates else "",
        "count": len(works),
        "greylisted_count": sum(1 for w in works if w["greylisted"]),
        "works": works,
    }
    out = os.path.abspath(args.out)
    os.makedirs(os.path.dirname(out), exist_ok=True)
    with open(out, "w", encoding="utf-8") as f:
        json.dump(doc, f, ensure_ascii=False, indent=2)
        f.write("\n")
    print("wrote %s: %d works (%d greylisted)" % (os.path.relpath(out, ROOT), doc["count"], doc["greylisted_count"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
