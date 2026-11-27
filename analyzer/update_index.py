#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
آپدیت data/index.json با پشتیبانی از merge خودکار
"""
import json, sys, hashlib, re
from pathlib import Path
from datetime import datetime, timezone


def link_id(url):
    url = url.split("?")[0].split("#")[0].rstrip("/").lower()
    return hashlib.sha256(url.encode()).hexdigest()[:16]


def _resolve_conflict_text(text):
    """
    اگه فایل index.json به خاطر merge conflict علامت‌گذاری شده بود،
    هر دو نسخه را merge کن (کلیدهای هر دو طرف را بگیر).
    """
    if "<<<<<<<" not in text:
        return text
    # پیدا کردن بلوک‌های conflict
    lines = text.splitlines()
    result = []
    i = 0
    while i < len(lines):
        line = lines[i]
        if line.startswith("<<<<<<<"):
            ours, theirs = [], []
            i += 1
            while i < len(lines) and not lines[i].startswith("======="):
                ours.append(lines[i])
                i += 1
            i += 1  # skip =======
            while i < len(lines) and not lines[i].startswith(">>>>>>>"):
                theirs.append(lines[i])
                i += 1
            i += 1  # skip >>>>>>>
            # merge: سعی کن JSON هر دو رو parse کنی و ادغام کنی
            try:
                our_json = json.loads("\n".join(ours))
                their_json = json.loads("\n".join(theirs))
                if isinstance(our_json, dict) and isinstance(their_json, dict):
                    merged = dict(their_json)
                    merged.update(our_json)
                    result.append(json.dumps(merged, ensure_ascii=False, indent=2))
                else:
                    result.extend(ours)
            except Exception:
                result.extend(ours)
        else:
            result.append(line)
            i += 1
    return "\n".join(result)


def main():
    if len(sys.argv) < 2:
        sys.exit(1)
    ident = sys.argv[1]
    raw = json.loads(Path(f"data/raw/{ident}.json").read_text("utf-8"))
    lid = link_id(raw["url"])
    index_path = Path("data/index.json")

    index = {}
    if index_path.exists():
        text = index_path.read_text("utf-8")
        text = _resolve_conflict_text(text)
        if text.strip():
            try:
                index = json.loads(text)
            except Exception:
                index = {}

    index[lid] = {
        "url": raw["url"],
        "ident": ident,
        "kind": raw["kind"],
        "analyzed_at": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
        "videos": len(raw.get("videos", [])),
        "comments": sum(len(v) for v in raw.get("comments", {}).values()),
        "report_path": f"data/analyzed/{ident}/report.md",
        "json_path": f"data/analyzed/{ident}/result.json",
    }
    index_path.write_text(json.dumps(index, ensure_ascii=False, indent=2), "utf-8")
    print(f"index: {lid}")


if __name__ == "__main__":
    main()
