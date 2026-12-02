#!/usr/bin/env python3
"""Add the creators approved from the MalfoidLists catalog check to works.yaml.

Input: scripts/archive_sync/data/malfoidlists-missing-creators.json (English, Malfoid-titled,
YouTube videos from creators with no index entry by name). Only the creators named in APPROVED
are added. Each creator gets a new `creator` entry whose url is the creator's YouTube channel
(looked up once with yt-dlp; falls back to the MalfoidLists creator page).

Usage:
    python3 scripts/archive_sync/add_mlists_creators.py --dry-run
    python3 scripts/archive_sync/add_mlists_creators.py
"""
import argparse
import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import sync  # noqa: E402
import add_creators  # noqa: E402
import yaml  # noqa: E402

PY = "/Users/henrik/.venv/bin/python3"
SOURCE = os.path.join(sync.DATA, "malfoidlists-missing-creators.json")
APPROVED = [
    "SillyOppai", "mochamocha", "Fuse Boxx", "Aldendra", "Travie Bear - The Infernoble Knight of Youtube",
    "StorminSlytherin", "Pixel Renegade", "Olha Yavor | MUSIC", "YAV & YOV", "Rowella Cordero",
    "Potterium", "Lama Pajama", "V Arise ",
]


def channel_of(video_url, fallback):
    try:
        out = subprocess.run([PY, "-m", "yt_dlp", "--print", "channel_url", "--skip-download", video_url],
                             capture_output=True, text=True, timeout=90)
        url = (out.stdout or "").strip().splitlines()
        if out.returncode == 0 and url and url[-1].startswith("https://"):
            return url[-1]
    except subprocess.TimeoutExpired:
        pass
    return fallback


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--names", help="JSON list of creator names to add (default: the built-in APPROVED list)")
    args = ap.parse_args(argv)
    global APPROVED
    if args.names:
        with open(args.names, encoding="utf-8") as f:
            APPROVED = json.load(f)

    with open(SOURCE, encoding="utf-8") as f:
        rows = json.load(f)
    wanted = set(APPROVED)
    by = {}
    seen = set()
    for r in rows:
        if r["creator"] not in wanted or r["url"] in seen:
            continue
        seen.add(r["url"])
        by.setdefault(r["creator"], []).append(r)
    missing = wanted - set(by)
    if missing:
        sys.exit("error: no videos found for %s" % ", ".join(sorted(missing)))

    with open(sync.SOURCES[0], encoding="utf-8") as f:
        text = f.read()
    main_yaml = yaml.safe_load(text)
    ids = {w["id"] for w in main_yaml["works"]}
    with open(sync.SOURCES[1], encoding="utf-8") as f:
        ids |= {w["id"] for w in (yaml.safe_load(f) or {}).get("works") or []}

    blocks = []
    for name in APPROVED:
        ws = by[name]
        chan = channel_of(ws[0]["url"], fallback="https://malfoidlists.com/")
        cr = {"name": name.strip(), "channel": chan}
        works = [{"source": r["url"], "title": r["title"], "date": r["created"]} for r in ws]
        eid, lines = add_creators.entry_block("mlists:" + name, cr, works, ids)
        ids.add(eid)
        blocks.append((eid, len(works), chan, lines))
        print("%-42s %4d  %s" % (eid, len(works), chan))

    print("%d new entries, %d videos" % (len(blocks), sum(n for _, n, _, _ in blocks)))
    if args.dry_run:
        return 0

    lines = text.split("\n")
    while lines and lines[-1] == "":
        lines.pop()
    for _, _, _, block in blocks:
        lines += block
    out = "\n".join(lines) + "\n"
    after = yaml.safe_load(out)
    if len(after["works"]) != len(main_yaml["works"]) + len(blocks):
        sys.exit("error: unexpected entry count")
    tmp = sync.SOURCES[0] + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        f.write(out)
    os.replace(tmp, sync.SOURCES[0])
    print("wrote works.yaml: %d new entries" % len(blocks))
    return 0


if __name__ == "__main__":
    sys.exit(main())
