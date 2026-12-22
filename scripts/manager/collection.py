"""Read the optional Borghei registry without importing it into default routing."""

import hashlib
import json
import re
import urllib.request
from pathlib import Path

from .core import AGENT_TARGETS, emit_json, fail, validate_name

REVISION = "8af464db1719d78007b18bb60079f805ab857739"
REPO = "https://github.com/borghei/Claude-Skills"
INDEX_SHA = "487faca4afc7072ceb86c42b87b1c13a832c47d9cd6896e0e097de755e462fdc"
LICENSE_SHA = "df4ce2b2008e621e5e408b0930acc8ec1750253351511778b56c2ba3836b69fd"
TERMS = "Amin Borghei: MIT + Commons Clause. Sale restrictions apply; retain attribution and notices."


def registry():
    url = f"https://raw.githubusercontent.com/borghei/Claude-Skills/{REVISION}/registry.json"
    with urllib.request.urlopen(url, timeout=30) as response:
        data = response.read(1024 * 1024)
    if hashlib.sha256(data).hexdigest() != INDEX_SHA:
        fail("Borghei registry digest mismatch")
    return json.loads(data)["skills"]


def cmd_collection(args):
    print(f"{TERMS}\n{REPO}/blob/{REVISION}/LICENSE")
    entries = registry()
    if args.action == "search":
        matches = [s for s in entries if args.query.casefold() in
                   " ".join([s["path"], s["description"], *s["tags"]]).casefold()]
        print(f"{len(matches)} matches; use the full path to select one")
        for entry in matches:
            print(entry["path"])
        return
    if not re.fullmatch(r"[a-z0-9-]+(?:/[a-z0-9-]+)+", args.query):
        fail("select an exact registry path, e.g. engineering/code-reviewer")
    row = next((s for s in entries if s["path"] == args.query), None)
    if not row:
        fail("unknown registry path")
    name = validate_name(row["name"])
    skill = {"name": name, "repo": REPO + ".git", "commit": REVISION, "category": row["domain"],
             "summary": f"{name.replace('-', ' ')}. {TERMS}", "keywords": [name, row["domain"]],
             "license": "LicenseRef-MIT-Commons-Clause-1.0", "licenseSha256": LICENSE_SHA,
             "install": {"subdir": row["path"], "verify": "SKILL.md", "targets": list(AGENT_TARGETS)}}
    payload = {"schemaVersion": 1, "skills": [skill]}
    emit_json(payload)
    if not args.accept_commons_clause:
        print("preview only; --accept-commons-clause writes a local catalog, not an installation")
        return
    target = Path.cwd() / f"borghei-{name}.json"
    with target.open("x", encoding="utf-8") as handle:
        json.dump(payload, handle, indent=2)
        handle.write("\n")
    print(f"catalog: {target}\nreview before use: info {name} --catalog \"{target}\"")
