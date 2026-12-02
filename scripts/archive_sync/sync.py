#!/usr/bin/env python3
"""Compare the Malfoid Archive API with the Malfoid Index and list candidates for review.

The archive is a bigger, looser collection, so nothing here adds anything. The script only reports:

  * archive works that are not in the index yet and pass the automatic checks
    (English, not mature, creator not on the blocklist), each still to be checked by hand for
    Malfoid, SFW and the link;
  * archive works with no language, which need a language check first;
  * index entries whose link the archive does not have (for information only).

Token: MALFOID_ARCHIVE_TOKEN, read from the environment or from the repo's .env (git-ignored).
The token is never printed or written to a file.

Usage:
    python3 scripts/archive_sync/sync.py            # fetch the four files, then report
    python3 scripts/archive_sync/sync.py --offline  # reuse the files already in data/
"""
import argparse
import datetime
import gzip
import json
import os
import re
import sys
import urllib.request
from urllib.parse import urlparse

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import yaml  # noqa: E402
import blocklist  # noqa: E402

API = "https://malfoid-archive.com/api/v1/"
FILES = ["meta", "creators", "works", "stories"]
DATA = os.path.join(ROOT, "scripts", "archive_sync", "data")
SOURCES = [os.path.join(ROOT, "malfoid-index", "works.yaml"), os.path.join(ROOT, "malfoid-index", "greylist.yaml")]
ENV = os.path.join(ROOT, ".env")
YT = re.compile(r"(?:v=|youtu\.be/|/shorts/|/embed/|/live/)([A-Za-z0-9_-]{11})")
X = re.compile(r"(?:x|twitter)\.com/([A-Za-z0-9_]+)/status/(\d+)")


def token():
    if os.environ.get("MALFOID_ARCHIVE_TOKEN"):
        return os.environ["MALFOID_ARCHIVE_TOKEN"]
    if os.path.exists(ENV):
        with open(ENV, encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if line.startswith("MALFOID_ARCHIVE_TOKEN="):
                    return line.split("=", 1)[1].strip().strip("'\"")
    sys.exit("error: MALFOID_ARCHIVE_TOKEN is not set (environment or .env)")


def fetch_all():
    os.makedirs(DATA, exist_ok=True)
    tok = token()
    for name in FILES:
        req = urllib.request.Request(API + name + ".json", headers={
            "Authorization": "Bearer " + tok, "Accept-Encoding": "gzip"})
        with urllib.request.urlopen(req, timeout=120) as resp:
            raw = resp.read()
            if resp.headers.get("Content-Encoding") == "gzip":
                raw = gzip.decompress(raw)
        tmp = os.path.join(DATA, name + ".json.tmp")
        with open(tmp, "wb") as f:
            f.write(raw)
        os.replace(tmp, os.path.join(DATA, name + ".json"))
        print("fetched %s.json (%d bytes)" % (name, len(raw)))


def load(name):
    with open(os.path.join(DATA, name + ".json"), encoding="utf-8") as f:
        return json.load(f)


COVERED = os.path.join(os.path.dirname(os.path.abspath(__file__)), "covered_by_playlist.json")


def covered_keys():
    """Videos that an index playlist embed already covers, so they are not raised as missing.

    covered_by_playlist.json is a JSON list of video URLs (or keys) that a playlist in the index
    contains. Keep one URL per video; add to it when a playlist is checked.
    """
    if not os.path.exists(COVERED):
        return set()
    with open(COVERED, encoding="utf-8") as f:
        return {key_of(u) or u for u in json.load(f)}


def key_of(url):
    """A comparable key for a link: YouTube video id, X status id, or the normalised URL."""
    url = (url or "").strip()
    if not url:
        return None
    m = YT.search(url)
    if m and ("youtube.com" in url or "youtu.be" in url):
        return "yt:" + m.group(1)
    m = X.search(url)
    if m:
        return "x:" + m.group(2)
    p = urlparse(url)
    host = (p.hostname or "").lower().removeprefix("www.")
    return host + p.path.rstrip("/").lower() if host else None


def index_keys():
    """Keys for every link in works.yaml and greylist.yaml, with the entry id they belong to."""
    keys = {}
    for path, grey in [(SOURCES[0], False), (SOURCES[1], True)]:
        if not os.path.exists(path):
            continue
        with open(path, encoding="utf-8") as f:
            data = yaml.safe_load(f) or {}
        for w in data.get("works") or []:
            if not isinstance(w, dict):
                continue
            urls = [w.get("url")] + list(w.get("also") or [])
            for v in w.get("videos") or []:
                urls += [v.get("url") if isinstance(v, dict) else v]
                if isinstance(v, dict):
                    urls += list(v.get("also") or [])
            for it in w.get("items") or []:
                if isinstance(it, dict):
                    urls += [it.get("url")] + list(it.get("also") or [])
            for u in urls:
                k = key_of(str(u or ""))
                if k:
                    keys.setdefault(k, (w.get("id"), grey))
    return keys


def blocked(creator, work, creators_by_id):
    names = []
    c = creators_by_id.get(work.get("creator"))
    if c:
        names += c.get("handles") or []
        names.append(c.get("name") or "")
    m = X.search(work.get("source") or "")
    if m:
        names.append(m.group(1))
    accounts = blocklist.load()[0]
    return [n for n in names if n and n.lower().lstrip("@") in accounts]


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--offline", action="store_true", help="reuse the files in scripts/archive_sync/data/")
    args = ap.parse_args(argv)
    if not args.offline:
        fetch_all()

    works = load("works")["works"]
    creators = load("creators")["creators"]
    creators_by_id = {c["id"]: c for c in creators}
    idx = index_keys()
    today = datetime.date.today().isoformat()

    listed, english_unknown, candidates, blocked_rows, skipped_lang = [], [], [], [], 0
    archive_keys = set()
    for w in works:
        k = key_of(w.get("source"))
        if k:
            archive_keys.add(k)
        if k and k in idx:
            listed.append(w)
            continue
        bl = blocked(w.get("creator"), w, creators_by_id)
        if bl:
            blocked_rows.append((w, bl))
            continue
        if w.get("mature"):
            continue
        lang = w.get("language")
        if lang == "English":
            candidates.append(w)
        elif lang in (None, "", "No speech"):
            english_unknown.append(w)
        else:
            skipped_lang += 1

    known = [w for w in candidates if (creators_by_id.get(w.get("creator")) or {}).get("index_ids")]
    about = [w for w in candidates if re.search(r"malfoid|malfoy", w.get("title") or "", re.I)]
    known_about = [w for w in known if w in about]

    missing = []
    for k, (wid, grey) in idx.items():
        if k not in archive_keys:
            missing.append((wid, k, grey))

    def row(w):
        c = creators_by_id.get(w.get("creator")) or {}
        return "| %s | %s | %s | %s | %s |" % (
            w.get("date") or "", w.get("platform") or "", w.get("kind") or "",
            (w.get("title") or "").replace("|", "/")[:110],
            (w.get("source") or "") + ("  (" + c.get("name", "") + ")" if c.get("name") else ""))

    lines = [
        "# Archive sync, %s" % today,
        "",
        "Archive: %s (built %s). Index: %d unique link keys." % (
            API, load("meta").get("built", "?"), len(idx)),
        "",
        "| check | count |", "|---|---|",
        "| archive works | %d |" % len(works),
        "| already in the index (same link) | %d |" % len(listed),
        "| blocked creator (skipped) | %d |" % len(blocked_rows),
        "| not English (skipped) | %d |" % skipped_lang,
        "| no language set: check the language first | %d |" % len(english_unknown),
        "| English, not listed: candidates to check | %d |" % len(candidates),
        "| index links the archive does not have | %d |" % len(missing),
        "| candidates whose creator is already in the index | %d |" % len(known),
        "| candidates whose title mentions Malfoid or Malfoy | %d |" % len(about),
        "| both of the above | %d |" % len(known_about),
        "",
        "Candidates still need: Malfoid check, SFW check (the archive's mature flag is only from its source), "
        "and a check that the link is the creator's own work.",
        "",
        "## Candidates (English, not mature, not in the index)",
        "",
        "| date | platform | kind | title | source (creator) |", "|---|---|---|---|---|",
    ]
    lines += [row(w) for w in sorted(candidates, key=lambda x: x.get("date") or "", reverse=True)]
    lines += ["", "## Candidates from creators already in the index, title mentions Malfoid", "",
              "| date | platform | kind | title | source (creator) |", "|---|---|---|---|---|"]
    lines += [row(w) for w in sorted(known_about, key=lambda x: x.get("date") or "", reverse=True)]
    by_entry = {}
    ambiguous = {}
    for w in known_about:
        ids = creators_by_id[w["creator"]]["index_ids"]
        if len(ids) == 1:
            by_entry.setdefault(ids[0], []).append(w)
        else:
            ambiguous.setdefault(creators_by_id[w["creator"]]["name"], []).append(w)
    lines += ["", "## Known-creator candidates by index entry", "",
              "| index entry | new archive works | example titles |", "|---|---|---|"]
    for eid, ws in sorted(by_entry.items(), key=lambda kv: -len(kv[1])):
        ex = "; ".join((x.get("title") or "")[:60] for x in ws[:2]).replace("|", "/")
        lines.append("| %s | %d | %s |" % (eid, len(ws), ex))
    lines += ["", "Archive creators linked to more than one index entry (check which entry each video belongs to):", ""]
    lines += ["- %s: %d works" % (name, len(ws)) for name, ws in sorted(ambiguous.items())]
    lines += ["", "## No language set (check first)", "", "| date | platform | kind | title | source (creator) |",
              "|---|---|---|---|---|"]
    lines += [row(w) for w in sorted(english_unknown, key=lambda x: x.get("date") or "", reverse=True)]
    lines += ["", "## Blocked creators (skipped)", ""]
    lines += ["- %s: %s (%s)" % (w.get("title"), ", ".join(bl), w.get("source")) for w, bl in blocked_rows]
    lines += ["", "## Index links the archive does not have (information only)", ""]
    lines += ["- %s (%s)" % (wid, "greylisted" if grey else "listed") for wid, k, grey in sorted(missing, key=lambda x: str(x[0]))[:300]]
    # Step 2: English, not mature, not listed, creator not in the index, not blocked, Malfoid in the title.
    new_creator_rows = []
    for w in works:
        if w.get("language") != "English" or w.get("mature"):
            continue
        k = key_of(w.get("source"))
        if k and k in idx:
            continue
        if (creators_by_id.get(w.get("creator")) or {}).get("index_ids"):
            continue
        if blocked(w.get("creator"), w, creators_by_id):
            continue
        if re.search(r"malfoid|malfoy", w.get("title") or "", re.I):
            new_creator_rows.append(w)
    by_creator = {}
    for w in new_creator_rows:
        by_creator.setdefault(w.get("creator"), []).append(w)
    ranked = sorted(by_creator.items(), key=lambda kv: -len(kv[1]))
    nlines = [
        "# Archive: English, unlisted, creators not yet in the index (%s)" % today,
        "",
        "%d works from %d creators. Each creator still needs a decision and a check of its own work and SFW."
        % (len(new_creator_rows), len(by_creator)),
        "",
        "| works | verified works | creator | platform(s) | archive creator id |",
        "|---|---|---|---|---|",
    ]
    for cid, ws in ranked:
        c = creators_by_id.get(cid) or {}
        ver = sum(1 for x in ws if x.get("verified"))
        plats = ", ".join(sorted({x.get("platform") or "" for x in ws}))
        nlines.append("| %d | %d | %s | %s | %s |" % (len(ws), ver, (c.get("name") or "?").replace("|", "/"), plats, cid))
    nout = os.path.join(DATA, "archive-new-creators-%s.md" % today)
    with open(nout + ".tmp", "w", encoding="utf-8") as f:
        f.write("\n".join(nlines) + "\n")
    os.replace(nout + ".tmp", nout)
    print("wrote %s: %d works from %d creators" % (os.path.relpath(nout, ROOT), len(new_creator_rows), len(by_creator)))

    # Machine-readable list for apply.py: known-creator candidates on YouTube, one index entry each.
    apply_rows = []
    for w in known_about:
        ids = creators_by_id[w["creator"]]["index_ids"]
        if len(ids) == 1 and w.get("platform") == "youtube" and key_of(w.get("source")):
            apply_rows.append({"entry": ids[0], "url": w["source"], "title": w.get("title") or "",
                               "date": w.get("date") or "", "archive_id": w["id"]})
    jout = os.path.join(DATA, "archive-sync-candidates.json")
    with open(jout + ".tmp", "w", encoding="utf-8") as f:
        json.dump(apply_rows, f, ensure_ascii=False, indent=1)
    os.replace(jout + ".tmp", jout)

    out = os.path.join(DATA, "archive-sync-%s.md" % today)
    tmp = out + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    os.replace(tmp, out)
    print("wrote %s: %d candidates, %d no language, %d blocked, %d already listed" % (
        os.path.relpath(out, ROOT), len(candidates), len(english_unknown), len(blocked_rows), len(listed)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
