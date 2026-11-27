#!/usr/bin/env python3
import os, sys, json, re, time, hashlib
from pathlib import Path

try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

import requests

API_KEY = os.getenv("OPENROUTER_API_KEY", "")
MODEL = os.getenv("OPENROUTER_MODEL", "google/gemma-3-27b-it:free")
API_URL = "https://openrouter.ai/api/v1/chat/completions"
CACHE_DIR = Path("data/.ai_cache")
CACHE_DIR.mkdir(parents=True, exist_ok=True)


SYSTEM_PROMPT = """تو یک تحلیلگر OSINT فارسی هستی.
از کامنت‌های داده‌شده، اطلاعات زیر رو استخراج کن:

- نام (اسم واقعی، نام مستعار، اسم قبلی)
- سن
- شهر
- تحصیلات (پایه، رشته)
- شغل
- وضعیت تاهل
- سلامتی
- روابط خانوادگی (با اسم و نسبت)
- دوستان
- موضوعات مورد علاقه

قوانین سخت:
1. فقط چیزی که صریحاً در متن هست
2. برای هر مورد، متن دقیق کامنت رو شاهد ذکر کن
3. هیچ حدسی نزن
4. خروجی: JSON معتبر

فرمت خروجی:
{
  "users": [
    {
      "author": "...",
      "names": ["..."],
      "age": 17,
      "city": "...",
      "education": "...",
      "field": "...",
      "job": "...",
      "marital": "...",
      "health": ["..."],
      "family_relations": [{"name": "...", "relation": "...", "evidence": "..."}],
      "friends": ["..."],
      "topics": ["..."],
      "evidence": {"field": "متن شاهد"}
    }
  ],
  "conversation_summary": "...",
  "notable_insights": ["..."]
}
"""


def cache_key(text):
    return hashlib.sha256(text.encode()).hexdigest()[:32]


def load_cache(key):
    p = CACHE_DIR / f"{key}.json"
    return json.loads(p.read_text("utf-8")) if p.exists() else None


def save_cache(key, data):
    (CACHE_DIR / f"{key}.json").write_text(
        json.dumps(data, ensure_ascii=False, indent=2), "utf-8")


def prepare_text(comments, max_n=300):
    lines = []
    for i, c in enumerate(comments[:max_n], 1):
        text = re.sub(r"\n+", " ", c.get("text", "").strip())
        if not text: continue
        lines.append(f"{i}. [{c.get('author','?')}] {text}")
    return "\n".join(lines)


def call_openrouter(prompt, retries=3):
    if not API_KEY:
        print("OPENROUTER_API_KEY not set"); return None
    headers = {
        "Authorization": f"Bearer {API_KEY}",
        "Content-Type": "application/json",
        "HTTP-Referer": "https://github.com/namasha-osint",
        "X-Title": "Namasha OSINT",
    }
    payload = {
        "model": MODEL,
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": prompt},
        ],
        "temperature": 0.1,
    }
    for attempt in range(retries):
        try:
            r = requests.post(API_URL, headers=headers, json=payload, timeout=120)
            if r.status_code == 429:
                print(f"  rate limit ({attempt+1}/{retries})")
                time.sleep(10 * (attempt + 1))
                continue
            if r.status_code != 200:
                print(f"  status {r.status_code}: {r.text[:300]}")
                return None
            data = r.json()
            content = data["choices"][0]["message"]["content"]
            m = re.search(r"\{[\s\S]*\}", content)
            if not m:
                print(f"  No JSON: {content[:200]}")
                return None
            return json.loads(m.group(0))
        except Exception as e:
            print(f"  attempt {attempt+1}: {e}")
            time.sleep(5)
    return None


def analyze(raw_data, force=False):
    all_comments = []
    for slug, cs in raw_data["comments"].items():
        all_comments.extend(cs)
    if not all_comments:
        return None
    text = prepare_text(all_comments)
    key = cache_key(text)
    if not force:
        cached = load_cache(key)
        if cached:
            print(f"  cache hit ({key[:8]})")
            return cached
    print(f"  calling OpenRouter ({len(text)} chars)...")
    result = call_openrouter(f"Analyze these comments:\n\n{text}")
    if result:
        save_cache(key, result)
    return result


def write_report(out_path, ai, ident, raw):
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with open(out_path, "w", encoding="utf-8") as fp:
        fp.write(f"# Analysis - {ident}\n\n")
        fp.write(f"_Date: {time.strftime('%Y-%m-%d %H:%M:%S')}_\n")
        fp.write(f"_Model: {MODEL}_\n\n")
        if not ai:
            fp.write("Empty result\n"); return
        if ai.get("conversation_summary"):
            fp.write("## Summary\n\n" + ai["conversation_summary"] + "\n\n")
        fp.write(f"## Profiles ({len(ai.get('users', []))})\n\n")
        for u in ai.get("users", []):
            name = (u.get("names") or [u.get("author", "?")])[0]
            fp.write(f"### {name}\n\n")
            for f, label in [("names", "Name"), ("age", "Age"),
                             ("city", "City"), ("education", "Education"),
                             ("field", "Field"), ("job", "Job"),
                             ("marital", "Marital"), ("health", "Health"),
                             ("friends", "Friends"), ("topics", "Topics")]:
                v = u.get(f)
                if v:
                    if isinstance(v, list): v = ", ".join(str(x) for x in v)
                    fp.write(f"- **{label}:** {v}\n")
            if u.get("family_relations"):
                fp.write("- **Family:**\n")
                for r in u["family_relations"]:
                    fp.write(f"  - {r.get('relation','?')}: {r.get('name','?')}\n")
            ev = u.get("evidence", {})
            if ev:
                fp.write("\n**Evidence:**\n")
                for k, v in list(ev.items())[:5]:
                    fp.write(f"  > {k}: {str(v)[:100]}\n")
            fp.write("\n---\n\n")


def main():
    if len(sys.argv) < 2:
        print("Usage: python ai_analyzer.py <ident>"); sys.exit(1)
    ident = sys.argv[1]
    raw_path = Path(f"data/raw/{ident}.json")
    if not raw_path.exists():
        print(f"Missing: {raw_path}"); sys.exit(1)
    raw = json.loads(raw_path.read_text("utf-8"))
    ai = analyze(raw)
    out_dir = Path(f"data/analyzed/{ident}")
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "result.json").write_text(
        json.dumps(ai, ensure_ascii=False, indent=2), "utf-8")
    write_report(out_dir / "report.md", ai, ident, raw)
    print(f"OK: {out_dir}")


if __name__ == "__main__":
    main()
