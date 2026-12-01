"""Read the Malfoid Index blocklist from malfoid-index/blocklist.txt.

The file is plain text so anyone can check it or propose a change by pull request. Format:
one entry per line in an [accounts] or [domains] section; the text after "#" is the reason.
Blank lines and lines starting with "#" are ignored.
"""
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PATH = os.path.join(ROOT, "malfoid-index", "blocklist.txt")


def load(path=PATH):
    """(accounts, domains): sets of lower-case entries from the file."""
    sections = {"accounts": set(), "domains": set()}
    current = None
    with open(path, encoding="utf-8") as f:
        for raw in f:
            line = raw.split("#", 1)[0].strip() if not raw.lstrip().startswith("[") else raw.strip()
            if not line:
                continue
            if line.startswith("[") and line.endswith("]"):
                name = line[1:-1].strip().lower()
                if name not in sections:
                    raise ValueError("%s: unknown section [%s]" % (path, name))
                current = name
                continue
            if current is None:
                raise ValueError("%s: entry before any [accounts] or [domains] section: %r" % (path, line))
            entry = line.lstrip("@").lower() if current == "accounts" else line.lower()
            sections[current].add(entry)
    return sections["accounts"], sections["domains"]
