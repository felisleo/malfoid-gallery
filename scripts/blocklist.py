#!/usr/bin/env python3
"""Read and check the Malfoid Index blocklist, malfoid-index/blocklist.yaml.

Used by the site build, the index export and the YouTube check. Run it on its own to check the
file, as CI does on every pull request:

    python3 scripts/blocklist.py

Each account has `handle` and `reason`; each domain has `host` and `reason`. `evidence` is an
optional link. Anything else is an error, so a typo cannot silently unblock an account.
"""
import os
import re
import sys

import yaml

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PATH = os.path.join(ROOT, "malfoid-index", "blocklist.yaml")
HANDLE_RE = re.compile(r"^[a-z0-9._]{1,50}$")
HOST_RE = re.compile(r"^[a-z0-9-]+(\.[a-z0-9-]+)+$")


def _fail(path, msg):
    raise ValueError("%s: %s" % (os.path.relpath(path, ROOT), msg))


def _check_entry(path, where, entry, keys, required):
    if not isinstance(entry, dict):
        _fail(path, "%s: each entry must be a mapping" % where)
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

    With check=True, also verifies the format: handles and hosts are well formed, and none is listed twice.
    """
    with open(path, encoding="utf-8") as f:
        data = yaml.safe_load(f) or {}
    if not isinstance(data, dict) or set(data) - {"accounts", "domains"}:
        _fail(path, "top level must have only `accounts` and `domains`")
    accounts, domains = set(), set()
    for i, e in enumerate(data.get("accounts") or [], 1):
        if isinstance(e, dict) and "handle" not in e:
            _fail(path, "accounts entry %d: missing handle" % i)
        _check_entry(path, "accounts entry %d" % i, e, {"handle", "reason", "evidence"}, ["handle", "reason"])
        h = str(e["handle"]).strip()
        if check and (h != h.lower() or h.startswith("@") or not HANDLE_RE.match(h)):
            _fail(path, "accounts entry %d: handle %r must be lower case, without @, letters/digits/._ only" % (i, h))
        if h.lower() in accounts:
            _fail(path, "accounts entry %d: %r is listed twice" % (i, h))
        accounts.add(h.lower())
    for i, e in enumerate(data.get("domains") or [], 1):
        if isinstance(e, dict) and "host" not in e:
            _fail(path, "domains entry %d: missing host" % i)
        _check_entry(path, "domains entry %d" % i, e, {"host", "reason", "evidence"}, ["host", "reason"])
        d = str(e["host"]).strip().lower()
        if check and (not HOST_RE.match(d) or d.startswith("www.")):
            _fail(path, "domains entry %d: host %r must be a bare host such as example.com (no scheme, path or www.)" % (i, d))
        if d in domains:
            _fail(path, "domains entry %d: %r is listed twice" % (i, d))
        domains.add(d)
    return accounts, domains


def main():
    try:
        accounts, domains = load(check=True)
    except (ValueError, yaml.YAMLError, OSError) as e:
        print("error: %s" % e, file=sys.stderr)
        return 1
    print("blocklist ok: %d accounts, %d domains" % (len(accounts), len(domains)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
