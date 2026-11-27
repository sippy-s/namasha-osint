#!/usr/bin/env python3
import json, sys, hashlib
from pathlib import Path
from datetime import datetime


def link_id(url):
    url = url.split("?")[0].split("#")[0].rstrip("/").lower()
    return hashlib.sha256(url.encode()).hexdigest()[:16]


def main():
    if len(sys.argv) < 2: sys.exit(1)
    ident = sys.argv[1]
    raw = json.loads(Path(f"data/raw/{ident}.json").read_text("utf-8"))
    lid = link_id(raw["url"])
    index_path = Path("data/index.json")
    index = json.loads(index_path.read_text("utf-8")) if index_path.exists() else {}
    index[lid] = {
        "url": raw["url"],
        "ident": ident,
        "kind": raw["kind"],
        "analyzed_at": datetime.utcnow().isoformat() + "Z",
        "videos": len(raw.get("videos", [])),
        "comments": sum(len(v) for v in raw.get("comments", {}).values()),
        "report_path": f"data/analyzed/{ident}/report.md",
        "json_path": f"data/analyzed/{ident}/result.json",
    }
    index_path.write_text(json.dumps(index, ensure_ascii=False, indent=2), "utf-8")
    print(f"index: {lid}")


if __name__ == "__main__":
    main()
