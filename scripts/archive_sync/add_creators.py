#!/usr/bin/env python3
"""Add the verified archive creators (20+ unlisted English Malfoid works) to the index.

Two kinds of target:
  * a creator whose channel is already an index entry: the videos go into that entry
    (apply.py's text edit);
  * any other creator: a new `creator` entry is appended to works.yaml.

Creators listed in HOLD are skipped until their playlist overlap is checked (see the notes in
the commit message). Only YouTube sources are used.

Usage:
    python3 scripts/archive_sync/add_creators.py --dry-run
    python3 scripts/archive_sync/add_creators.py
"""
import argparse
import datetime
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import sync  # noqa: E402
import apply  # noqa: E402
import yaml  # noqa: E402

# Archive creator ids that are not added this time.
HOLD = {"cr:926": "Moonquill Theater: its videos are inside our playlist embeds; check the overlap first"}
# Archive creators whose channel is already an index entry: add to that entry instead.
EXISTING = {"cr:230": "creator-blackrecap", "cr:716": "creator-kkuljaem-lab"}
MIN_WORKS = 20
TODAY = datetime.date.today().isoformat()


def selection(works, creators_by_id, idx, covered):
    rows = []
    for w in works:
        if w.get("language") != "English" or w.get("mature"):
            continue
        k = sync.key_of(w.get("source"))
        if k and (k in idx or k in covered):
            continue
        if (creators_by_id.get(w.get("creator")) or {}).get("index_ids") and w.get("creator") not in EXISTING:
            continue
        if sync.blocked(w.get("creator"), w, creators_by_id):
            continue
        if w.get("platform") != "youtube" or not sync.key_of(w.get("source")):
            continue
        if not re.search(r"malfoid|malfoy", w.get("title") or "", re.I):
            continue
        rows.append(w)
    by = {}
    for w in rows:
        by.setdefault(w["creator"], []).append(w)
    chosen = {}
    for cid, ws in by.items():
        cr = creators_by_id.get(cid) or {}
        if cid in HOLD or len(ws) < MIN_WORKS or not cr.get("verified"):
            continue
        chosen[cid] = ws
    return chosen


def slug(name, cid):
    s = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")
    return ("creator-" + s) if s else ("creator-" + cid.replace(":", ""))


def entry_block(cid, cr, ws, ids):
    name = cr.get("name") or cid
    base = slug(name, cid)
    eid = base
    n = 2
    while eid in ids:
        eid = "%s-%d" % (base, n)
        n += 1
    url = cr.get("channel") or ""
    lines = [
        '  - id: "%s"' % eid,
        "    title: %s" % json.dumps(name, ensure_ascii=False),
        '    first_name: ""',
        "    kind: [creator, video]",
        "    creator: %s" % json.dumps(name, ensure_ascii=False),
        "    url: %s" % json.dumps(url, ensure_ascii=False),
        '    language: "English"',
        "    added: %s" % TODAY,
        "    summary: %s" % json.dumps(
            "Malfoid videos on YouTube by %s (archive import, %d videos)." % (name, len(ws)), ensure_ascii=False),
        "    videos:",
    ]
    for w in sorted(ws, key=lambda x: x.get("date") or ""):
        lines.append("      - {url: %s, label: %s}" % (
            json.dumps(w["source"], ensure_ascii=False), json.dumps(w["title"], ensure_ascii=False)))
    lines.append("    tags: [video, youtube]")
    return eid, lines


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args(argv)

    d = sync.DATA
    works = sync.load("works")["works"]
    creators = sync.load("creators")["creators"]
    creators_by_id = {c["id"]: c for c in creators}
    idx = sync.index_keys()
    chosen = selection(works, creators_by_id, idx, sync.covered_keys())

    with open(sync.SOURCES[0], encoding="utf-8") as f:
        text = f.read()
    main_yaml = yaml.safe_load(text)
    ids = {w["id"] for w in main_yaml["works"]}
    with open(sync.SOURCES[1], encoding="utf-8") as f:
        ids |= {w["id"] for w in (yaml.safe_load(f) or {}).get("works") or []}

    existing_rows = []
    new_blocks = []
    for cid, ws in sorted(chosen.items(), key=lambda kv: -len(kv[1])):
        if cid in EXISTING:
            entry = EXISTING[cid]
            for w in ws:
                existing_rows.append({"entry": entry, "url": w["source"], "title": w["title"],
                                      "date": w.get("date") or "", "archive_id": w["id"]})
        else:
            eid, lines = entry_block(cid, creators_by_id[cid], ws, ids)
            ids.add(eid)
            new_blocks.append((cid, eid, lines, len(ws)))

    print("selected %d creators: %d new entries, %d videos into %d existing entries" % (
        len(chosen), len(new_blocks), len(existing_rows), len({r["entry"] for r in existing_rows})))
    for cid, eid, _, n in new_blocks:
        print("  new  %-32s %4d  %s" % (eid, n, creators_by_id[cid].get("name")))
    for r in sorted({r["entry"] for r in existing_rows}):
        print("  add  %-32s %4d" % (r, sum(1 for x in existing_rows if x["entry"] == r)))
    for cid, why in HOLD.items():
        print("  hold %s: %s" % (cid, why))
    if args.dry_run:
        return 0

    # 1. videos into existing entries (same text edit as apply.py; skips URLs already listed)
    lines = text.split("\n")
    seen = set()
    by_entry = {}
    for r in existing_rows:
        if r["url"] in seen:
            continue
        seen.add(r["url"])
        by_entry.setdefault(r["entry"], []).append(r)
    for entry, new in by_entry.items():
        lines = apply.add_to_entry(lines, entry, new)

    # 2. new entries at the end of the works list (before the file's trailing newline)
    while lines and lines[-1] == "":
        lines.pop()
    for _, _, block, _ in new_blocks:
        lines += block
    out = "\n".join(lines) + "\n"

    after = yaml.safe_load(out)
    if len(after["works"]) != len(main_yaml["works"]) + len(new_blocks):
        sys.exit("error: unexpected entry count")
    tmp = sync.SOURCES[0] + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        f.write(out)
    os.replace(tmp, sync.SOURCES[0])
    print("wrote works.yaml: %d new entries, %d videos added to existing entries" % (
        len(new_blocks), len(existing_rows)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
