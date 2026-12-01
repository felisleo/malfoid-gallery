#!/usr/bin/env python3
"""Read and check the Malfoid Index blocklist, malfoid-index/blocklist.json.

Used by the site build, the index export and the YouTube check. Run it on its own to check the
file, as CI does on every pull request:

    python3 scripts/blocklist.py

Shape:
  "version": 1
  "accounts": [{"platform", "handle", "reason", "evidence"?}]   platform: x, youtube, tiktok, instagram, rumble or other
  "domains":  [{"host", "reason", "evidence"?}]
  "about": a note for readers (ignored)

Anything else is an error, so a typo cannot silently unblock an account. A handle is blocked on any
platform it is listed under.
"""
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PATH = os.path.join(ROOT, "malfoid-index", "blocklist.json")
PLATFORMS = {"x", "youtube", "tiktok", "instagram", "rumble", "other"}
HANDLE_RE = re.compile(r"^[a-z0-9._]{1,50}$")
HOST_RE = re.compile(r"^[a-z0-9-]+(\.[a-z0-9-]+)+$")
TOP_KEYS = {"about", "version", "accounts", "domains"}


def _fail(path, msg):
    raise ValueError("%s: %s" % (os.path.relpath(path, ROOT), msg))


def _check_entry(path, where, entry, keys, required):
    if not isinstance(entry, dict):
        _fail(path, "%s: each entry must be an object" % where)
    unknown = set(entry) - keys
    if unknown:
        _fail(path, "%s: unknown field(s) %s" % (where, sorted(unknown)))
    for k in required:
        if not str(entry.get(k) or "").strip():
            _fail(path, "%s: missing %s" % (where, k))
    if "evidence" in entry and not str(entry["evidence"]).startswith("https://"):
        _fail(path, "%s: evidence must be an https link" % where)


def load(path=PATH, check=False):
    """(accounts, domains): sets of lower-case handles and hosts from the file.

    With check=True, also verifies the format: platforms and handles or hosts are well formed,
    and nothing is listed twice.
    """
    with open(path, encoding="utf-8") as f:
        try:
            data = json.load(f)
        except json.JSONDecodeError as e:
            _fail(path, "not valid JSON: %s" % e)
    if not isinstance(data, dict) or set(data) - TOP_KEYS:
        _fail(path, "top level may only have %s" % sorted(TOP_KEYS))
    if data.get("version") != 1:
        _fail(path, "version must be 1")
    accounts, domains = set(), set()
    seen = set()
    for i, e in enumerate(data.get("accounts") or [], 1):
        where = "accounts entry %d" % i
        _check_entry(path, where, e, {"platform", "handle", "reason", "evidence"}, ["platform", "handle", "reason"])
        platform = str(e["platform"]).strip()
        h = str(e["handle"]).strip()
        if check and platform not in PLATFORMS:
            _fail(path, "%s: platform %r must be one of %s" % (where, platform, sorted(PLATFORMS)))
        if check and (h != h.lower() or h.startswith("@") or not HANDLE_RE.match(h)):
            _fail(path, "%s: handle %r must be lower case, without @, letters/digits/._ only" % (where, h))
        if (platform, h.lower()) in seen:
            _fail(path, "%s: %s/%s is listed twice" % (where, platform, h))
        seen.add((platform, h.lower()))
        accounts.add(h.lower())
    for i, e in enumerate(data.get("domains") or [], 1):
        where = "domains entry %d" % i
        _check_entry(path, where, e, {"host", "reason", "evidence"}, ["host", "reason"])
        d = str(e["host"]).strip().lower()
        if check and (not HOST_RE.match(d) or d.startswith("www.")):
            _fail(path, "%s: host %r must be a bare host such as example.com (no scheme, path or www.)" % (where, d))
        if d in domains:
            _fail(path, "%s: %r is listed twice" % (where, d))
        domains.add(d)
    return accounts, domains


def main():
    try:
        accounts, domains = load(check=True)
    except (ValueError, OSError) as e:
        print("error: %s" % e, file=sys.stderr)
        return 1
    print("blocklist ok: %d accounts, %d domains" % (len(accounts), len(domains)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
