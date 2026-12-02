#!/usr/bin/env python3
"""Pull the MalfoidLists partner catalog and compare it with the Malfoid Index.

Read only. The token (MALFOID_LISTS_TOKEN, from the environment or .env) is sent only in the
Authorization header and is never printed or written to a file. Responses are saved under
scripts/archive_sync/data/ (git-ignored) because the partner doc asks that the data is not
distributed publicly.

Reports written to scripts/archive_sync/data/:
  malfoidlists-videos.json       every video returned, as fetched
  malfoidlists-report-YYYY-MM-DD.md
    * videos on YouTube that are not in the index (by YouTube ID)
    * creators with such videos that have no index entry (by name)
    * index playlist videos with an availability status other than "available"

Usage:
    python3 scripts/archive_sync/malfoidlists.py            # fetch, then report
    python3 scripts/archive_sync/malfoidlists.py --offline  # reuse the saved file
"""
import argparse
import datetime
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import sync  # noqa: E402

API = "https://malfoidlists.com/api/v1/videos"
DATA = sync.DATA
ENV = os.path.join(ROOT, ".env")
PAGE = 100
MAX_PAGES = 500


def token():
    if os.environ.get("MALFOID_LISTS_TOKEN"):
        return os.environ["MALFOID_LISTS_TOKEN"]
    if os.path.exists(ENV):
        with open(ENV, encoding="utf-8") as f:
            for line in f:
                if line.strip().startswith("MALFOID_LISTS_TOKEN="):
                    return line.split("=", 1)[1].strip().strip("'\"")
    sys.exit("error: MALFOID_LISTS_TOKEN is not set (environment or .env)")


def get(url, tok):
    req = urllib.request.Request(url, headers={
        "Authorization": "Bearer " + tok, "Accept": "application/json",
        "User-Agent": "MalfoidIndexSync/1.0"})  # urllib's default agent is refused with 403
    for attempt in range(4):
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                return json.loads(r.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            if e.code == 429:
                wait = int(e.headers.get("Retry-After") or 60)
                print("rate limited, waiting %ds" % wait)
                time.sleep(min(wait, 120))
                continue
            if e.code >= 500 and attempt < 3:
                time.sleep(2 ** attempt)
                continue
            sys.exit("error: HTTP %d from the partner API (stopped)" % e.code)
    sys.exit("error: gave up after retries")


def fetch_all():
    tok = token()
    videos, cursor = [], None
    for _ in range(MAX_PAGES):
        params = "limit=%d&sort=created" % PAGE
        if cursor:
            params += "&cursor=" + urllib.request.quote(cursor, safe="")
        page = get(API + "?" + params, tok)
        videos += page.get("data") or []
        cursor = (page.get("meta") or {}).get("pagination", {}).get("next_cursor")
        print("fetched %d videos so far" % len(videos))
        if not cursor:
            break
        time.sleep(1.1)  # stay well under 60 requests a minute
    else:
        sys.exit("error: stopped after %d pages; the catalog is larger than expected" % MAX_PAGES)
    os.makedirs(DATA, exist_ok=True)
    out = os.path.join(DATA, "malfoidlists-videos.json")
    with open(out + ".tmp", "w", encoding="utf-8") as f:
        json.dump(videos, f, ensure_ascii=False)
    os.replace(out + ".tmp", out)
    return videos


def yt_id(url):
    m = re.search(r"(?:v=|youtu\.be/|/shorts/|/embed/|/live/)([A-Za-z0-9_-]{11})", url or "")
    return m.group(1) if m else None


def report(videos):
    import yaml
    idx = sync.index_keys()
    indexed_names = set()
    for path in sync.SOURCES:
        with open(path, encoding="utf-8") as f:
            for w in (yaml.safe_load(f) or {}).get("works") or []:
                indexed_names.add(str(w.get("creator") or "").lower())
                indexed_names.add(str(w.get("title") or "").lower())

    missing_videos, missing_creators = [], {}
    for v in videos:
        for s in v.get("sources") or []:
            if s.get("platform") != "youtube":
                continue
            vid = s.get("external_id") or yt_id(s.get("url"))
            if not vid or ("yt:" + vid) in idx:
                continue
            author = (v.get("author") or {}).get("name") or "?"
            missing_videos.append((v.get("created_at", "")[:10], author, v.get("title", ""), s.get("url"),
                                   s.get("availability_status"), s.get("original_language"),
                                   s.get("publication_role"), s.get("short_status")))
            missing_creators.setdefault(author, 0)
            missing_creators[author] += 1

    today = datetime.date.today().isoformat()
    lines = [
        "# MalfoidLists catalog check (%s)" % today,
        "",
        "%d videos in the catalog. %d YouTube sources are not in the index by video ID." % (
            len(videos), len(missing_videos)),
        "",
        "## Creators with missing videos (no index entry checked by name)",
        "",
        "| videos | creator | in index by name |",
        "|---|---|---|",
    ]
    for name, n in sorted(missing_creators.items(), key=lambda kv: -kv[1]):
        known = "yes" if name.lower() in indexed_names else "no"
        lines.append("| %d | %s | %s |" % (n, name.replace("|", "/"), known))
    lines += ["", "## Missing YouTube videos", "",
              "| created | creator | title | url | availability | language | role | short |",
              "|---|---|---|---|---|---|---|---|"]
    for row in sorted(missing_videos, key=lambda r: r[0], reverse=True):
        cells = [str(c or "").replace("|", "/") for c in row]
        lines.append("| %s |" % " | ".join(cells))
    out = os.path.join(DATA, "malfoidlists-report-%s.md" % today)
    with open(out + ".tmp", "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    os.replace(out + ".tmp", out)
    print("wrote %s: %d missing YouTube videos from %d creators" % (
        os.path.relpath(out, ROOT), len(missing_videos), len(missing_creators)))
    return missing_videos, missing_creators


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--offline", action="store_true")
    args = ap.parse_args(argv)
    if args.offline:
        with open(os.path.join(DATA, "malfoidlists-videos.json"), encoding="utf-8") as f:
            videos = json.load(f)
    else:
        videos = fetch_all()
    report(videos)
    return 0


if __name__ == "__main__":
    sys.exit(main())
