#!/usr/bin/env python3
"""Add the candidates from sync.py to malfoid-index/works.yaml.

Reads scripts/archive_sync/data/archive-sync-candidates.json (written by sync.py) and adds each
video to the `videos:` list of its index entry. The entries are edited as text, so the rest of
the file keeps its layout. After the edit the YAML is parsed again and every entry must have
gained exactly the videos that were added.

Usage:
    python3 scripts/archive_sync/apply.py --dry-run   # show what would change
    python3 scripts/archive_sync/apply.py             # write works.yaml
"""
import argparse
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
WORKS = os.path.join(ROOT, "malfoid-index", "works.yaml")
CANDIDATES = os.path.join(ROOT, "scripts", "archive_sync", "data", "archive-sync-candidates.json")
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import yaml  # noqa: E402


def video_line(row):
    return "      - {url: %s, label: %s}" % (
        json.dumps(row["url"], ensure_ascii=False), json.dumps(row["title"], ensure_ascii=False))


def add_to_entry(lines, entry_id, new):
    """Insert the video lines for one entry. Returns the new list of lines."""
    start = next(i for i, l in enumerate(lines) if l.startswith('  - id: "%s"' % entry_id)
                 or l.startswith("  - id: %s" % entry_id))
    end = next((i for i in range(start + 1, len(lines)) if lines[i].startswith("  - id:")), len(lines))
    block = lines[start:end]
    new_lines = [video_line(r) for r in new]
    vid = next((i for i, l in enumerate(block) if l == "    videos:"), None)
    if vid is not None:
        # last line of the videos list: the item lines that follow `videos:`
        last = vid
        for j in range(vid + 1, len(block)):
            if block[j].startswith("      - "):
                last = j
            else:
                break
        block = block[:last + 1] + new_lines + block[last + 1:]
    else:
        # before `tags:` if the entry has one, else after its last non-blank line
        tags = next((j for j, l in enumerate(block) if l.startswith("    tags:")), None)
        if tags is None:
            tags = max(j for j, l in enumerate(block) if l.strip()) + 1
        block = block[:tags] + ["    videos:"] + new_lines + block[tags:]
    return lines[:start] + block + lines[end:]


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args(argv)

    with open(CANDIDATES, encoding="utf-8") as f:
        rows = json.load(f)
    with open(WORKS, encoding="utf-8") as f:
        text = f.read()
    before = yaml.safe_load(text)
    have = {w["id"]: {(v["url"] if isinstance(v, dict) else v) for v in (w.get("videos") or [])}
            for w in before["works"]}

    by_entry = {}
    seen = set()
    for r in rows:
        if r["url"] in seen:
            continue
        seen.add(r["url"])
        if r["url"] in have.get(r["entry"], set()):
            continue
        by_entry.setdefault(r["entry"], []).append(r)
    total = sum(len(v) for v in by_entry.values())
    print("%d videos for %d entries" % (total, len(by_entry)))
    if args.dry_run:
        return 0

    lines = text.split("\n")
    for entry_id, new in by_entry.items():
        lines = add_to_entry(lines, entry_id, new)
    out = "\n".join(lines)

    after = yaml.safe_load(out)
    got = {w["id"]: len(w.get("videos") or []) for w in after["works"]}
    was = {w["id"]: len(w.get("videos") or []) for w in before["works"]}
    for entry_id, new in by_entry.items():
        if got.get(entry_id) != was.get(entry_id, 0) + len(new):
            sys.exit("error: %s has %d videos, expected %d" % (entry_id, got.get(entry_id),
                                                              was.get(entry_id, 0) + len(new)))
    if len(after["works"]) != len(before["works"]):
        sys.exit("error: entry count changed")

    tmp = WORKS + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        f.write(out)
    os.replace(tmp, WORKS)
    print("wrote %s: %d videos added" % (os.path.relpath(WORKS, ROOT), total))
    return 0


if __name__ == "__main__":
    sys.exit(main())
