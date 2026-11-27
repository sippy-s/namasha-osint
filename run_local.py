#!/usr/bin/env python3
import sys, os, json
from pathlib import Path
from dotenv import load_dotenv

load_dotenv()

if len(sys.argv) < 2:
    print("Usage: python run_local.py <url>")
    sys.exit(1)

url = sys.argv[1]

print("=" * 60)
print("Step 1: Scrape")
print("=" * 60)
from scraper.namasha import scrape, classify_url

kind, ident = classify_url(url)
if not kind:
    print("Invalid URL"); sys.exit(1)

result = scrape(url)
if not result:
    print("Scrape failed"); sys.exit(1)

raw_path = Path(f"data/raw/{ident}.json")
raw_path.parent.mkdir(parents=True, exist_ok=True)
raw_path.write_text(json.dumps(result, ensure_ascii=False, indent=2), "utf-8")
print(f"Saved: {raw_path}")

print("\n" + "=" * 60)
print("Step 2: AI Analysis")
print("=" * 60)
from analyzer.ai_analyzer import analyze, write_report

ai = analyze(result)
out_dir = Path(f"data/analyzed/{ident}")
out_dir.mkdir(parents=True, exist_ok=True)
(out_dir / "result.json").write_text(
    json.dumps(ai, ensure_ascii=False, indent=2), "utf-8")
write_report(out_dir / "report.md", ai, ident, result)

from analyzer.update_index import main as update_index
sys.argv = ["update_index.py", ident]
update_index()

print("\n" + "=" * 60)
print(f"Done! Result: {out_dir.resolve()}")
print("=" * 60)
