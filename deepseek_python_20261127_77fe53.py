#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
نسخه Hybrid تحلیلگر OSINT:
- اگر کامنت‌ها <= 5000: یک درخواست AI (سریع)
- اگر > 5000: تکه‌تکه با CHUNK_SIZE=5000 + merge
- فیلدهای تکمیلی کامل
- مقادیر نمونه null
"""
from pathlib import Path
import sys

NEW_AI_ANALYZER = r'''#!/usr/bin/env python3
# -*- coding: utf-8 -*-
import os, sys, json, re, time, hashlib
from pathlib import Path

try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

import requests

API_KEY = os.getenv("TOKENHARBOR_API_KEY", "")
MODEL = os.getenv("TOKENHARBOR_MODEL", "deepseek-v4.1-flash:free")
API_URL = "https://tokenharbor.ai/v1/chat/completions"
CACHE_DIR = Path("data/.ai_cache")
CACHE_DIR.mkdir(parents=True, exist_ok=True)

CHUNK_SIZE = 5000  # اگر کامنت‌ها بیشتر از این بود، تکه‌تکه می‌شه


SYSTEM_PROMPT = """تو یک تحلیلگر OSINT فارسی هستی. از کامنت‌های یک کانال/ویدیوی نماشا، پروفایل کامل **صاحب کانال** و افراد مهم اطرافش را استخراج کن.

## ساختار خروجی (مقادیر نمونه فقط فرمت را نشان می‌دهند، آن‌ها را کپی نکن):

{
  "main_subject": {
    "author": null,
    "channel_url": null,
    "names": [],
    "age": null,
    "birth_date": null,
    "grade": null,
    "field": null,
    "education": null,
    "city": null,
    "height": null,
    "weight": null,
    "mbti": null,
    "job": null,
    "relationship_status": null,
    "physical": {"hair": null, "phone": null, "wanted_phone": null},
    "family": [
      {"relation": null, "name": null, "age": null, "job": null, "detail": null}
    ],
    "family_context": null,
    "friends": [
      {"name": null, "aliases": [], "relation": null, "city": null, "age": null, "job": null, "family": null, "detail": null}
    ],
    "interests": {
      "colors": [],
      "objects": [],
      "music": null,
      "instruments": [],
      "anime": [],
      "hobbies": [],
      "social_media": [],
      "other": []
    },
    "health": [
      {"issue": null, "detail": null}
    ],
    "emotional_state": null,
    "smoking": null,
    "plans": null,
    "internet": null,
    "device": null,
    "evidence": {
      "field_name": "متن شاهد دقیق از کامنت"
    }
  },
  "important_people": [
    {
      "name": null,
      "aliases": [],
      "relation_to_main": null,
      "known_info": null,
      "quotes": []
    }
  ],
  "tensions_and_conflicts": [
    {
      "with": null,
      "issue": null,
      "detail": null,
      "outcome": null,
      "quotes": []
    }
  ],
  "channel_owner_voice": null,
  "conversation_summary": null,
  "notable_insights": [],
  "data_quality_notes": null
}

## قوانین سخت
0. مقادیر نمونه (مثل "معلم ریاضی" یا 12) فقط فرمت هستند. اگر در کامنت‌ها پیدا نشدند، null بذار. هیچ چیزی از خودت نساز.
1. فقط چیزی که صریحاً در کامنت‌ها هست.
2. برای فیلدهای مهم، شاهد دقیق در evidence ذکر کن.
3. صاحب کانال را از نام کاربری و کامنت‌هایش تشخیص بده.
4. افراد مهم و تنش‌ها را جدا لیست کن.
5. خروجی: JSON معتبر فارسی.
"""


MERGE_PROMPT = """تو یک ادغام‌کننده اطلاعات OSINT هستی. چند نتیجه تحلیل از تکه‌های مختلف کامنت‌های یک کانال را دریافت می‌کنی. آن‌ها را به یک پروفایل نهایی منسجم ادغام کن.

## قوانین
1. همه اطلاعات از همه تکه‌ها را جمع کن — هیچ چیز را حذف نکن.
2. اگر فیلدی در چند تکه مقدار متفاوت داشت، همه مقادیر را نگه دار.
3. لیست‌ها (دوستان، خانواده، علایق...) را ادغام کن و تکراری‌ها را حذف کن.
4. مقادیر نمونه را کپی نکن.
5. ساختار خروجی دقیقاً مثل ساختار ورودی باشد.

خروجی: یک JSON معتبر.
"""


def cache_key(text):
    return hashlib.sha256(text.encode()).hexdigest()[:32]


def load_cache(key):
    p = CACHE_DIR / f"{key}.json"
    return json.loads(p.read_text("utf-8")) if p.exists() else None


def save_cache(key, data):
    (CACHE_DIR / f"{key}.json").write_text(
        json.dumps(data, ensure_ascii=False, indent=2), "utf-8")


def _collect_comments(raw_data):
    """همه کامنت‌ها را با metadata ویدیو جمع می‌کند."""
    comments = []
    for slug, cs in raw_data.get("comments", {}).items():
        video_title = ""
        for v in raw_data.get("videos", []):
            if v.get("slug") == slug:
                video_title = v.get("title", "")
                break
        for c in cs:
            text = re.sub(r"\n+", " ", c.get("text", "").strip())
            if not text:
                continue
            comments.append({
                "author": c.get("author", "?"),
                "reply": bool(c.get("reply")),
                "text": text,
                "video": video_title or slug,
            })
    return comments


def prepare_text(raw_data, comments_slice, chunk_idx=None, total_chunks=None):
    lines = []
    lines.append(f"# کانال/ویدیو: {raw_data.get('url', '')}")
    lines.append(f"# نوع: {raw_data.get('kind', '')}")
    lines.append(f"# شناسه: {raw_data.get('ident', '')}")
    if chunk_idx is not None:
        lines.append(f"# تکه {chunk_idx} از {total_chunks}")
    lines.append("")

    current_video = None
    for c in comments_slice:
        if c["video"] != current_video:
            current_video = c["video"]
            lines.append(f"\n## ویدیو: {current_video}")
        reply = " [پاسخ]" if c["reply"] else ""
        lines.append(f"- [{c['author']}]{reply} {c['text']}")
    return "\n".join(lines)


def call_api(messages, retries=3, max_tokens=6000):
    if not API_KEY:
        print("TOKENHARBOR_API_KEY not set")
        return None
    headers = {
        "Authorization": f"Bearer {API_KEY}",
        "Content-Type": "application/json",
    }
    payload = {
        "model": MODEL,
        "messages": messages,
        "temperature": 0.1,
        "max_tokens": max_tokens,
    }
    for attempt in range(retries):
        try:
            r = requests.post(API_URL, headers=headers, json=payload, timeout=240)
            if r.status_code == 429:
                print(f"  rate limit ({attempt+1}/{retries})")
                time.sleep(15 * (attempt + 1))
                continue
            if r.status_code != 200:
                print(f"  status {r.status_code}: {r.text[:300]}")
                return None
            data = r.json()
            content = data["choices"][0]["message"]["content"]
            m = re.search(r"\{[\s\S]*\}", content)
            if not m:
                print(f"  No JSON: {content[:300]}")
                return None
            return json.loads(m.group(0))
        except Exception as e:
            print(f"  attempt {attempt+1}: {e}")
            time.sleep(8)
    return None


def analyze(raw_data, force=False):
    comments = _collect_comments(raw_data)
    if not comments:
        return None

    total = len(comments)
    print(f"  {total} comments total")

    if total <= CHUNK_SIZE:
        # حالت سریع: یک درخواست
        text = prepare_text(raw_data, comments)
        key = cache_key(text)
        if not force:
            cached = load_cache(key)
            if cached:
                print(f"  cache hit ({key[:8]})")
                return cached
        print(f"  calling AI (single request, {len(text)} chars)...")
        result = call_api([
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": f"این کامنت‌ها را تحلیل کن:\n\n{text}"},
        ])
        if result:
            save_cache(key, result)
        return result

    # حالت تکه‌تکه: فقط اگر بیش از CHUNK_SIZE کامنت باشد
    print(f"  > {CHUNK_SIZE}, chunking into {(total + CHUNK_SIZE - 1) // CHUNK_SIZE} pieces")
    results = []
    for i in range(0, total, CHUNK_SIZE):
        chunk = comments[i:i + CHUNK_SIZE]
        chunk_idx = i // CHUNK_SIZE + 1
        total_chunks = (total + CHUNK_SIZE - 1) // CHUNK_SIZE
        text = prepare_text(raw_data, chunk, chunk_idx, total_chunks)
        key = cache_key("chunk:" + text)
        cached = load_cache(key) if not force else None
        if cached:
            print(f"  [تکه {chunk_idx}/{total_chunks}] cache hit")
            results.append(cached)
            continue
        print(f"  [تکه {chunk_idx}/{total_chunks}] calling AI ({len(text)} chars)...")
        r = call_api([
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": f"این کامنت‌ها را تحلیل کن:\n\n{text}"},
        ])
        if r:
            save_cache(key, r)
            results.append(r)
        time.sleep(2)

    if not results:
        return None
    if len(results) == 1:
        return results[0]

    # Merge
    combined = {"channel_url": raw_data.get("url", ""), "chunks": results}
    combined_text = json.dumps(combined, ensure_ascii=False)
    print(f"  merging {len(results)} chunks ({len(combined_text)} chars)...")
    merged = call_api([
        {"role": "system", "content": MERGE_PROMPT},
        {"role": "user", "content": f"این تکه‌ها را ادغام کن:\n\n{combined_text}"},
    ], max_tokens=6000)

    if not merged:
        print("  [!] merge failed, using first chunk")
        return results[0]
    return merged


def _fmt(v):
    if v is None:
        return ""
    if isinstance(v, list):
        return ", ".join(str(x) for x in v if x)
    if isinstance(v, dict):
        return "; ".join(f"{k}: {_fmt(val)}" for k, val in v.items() if val)
    return str(v)


def _has(v):
    if v is None:
        return False
    if isinstance(v, (list, dict)):
        return len(v) > 0
    if isinstance(v, str):
        return v.strip() != ""
    return True


def write_report(out_path, ai, ident, raw):
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with open(out_path, "w", encoding="utf-8") as fp:
        fp.write(f"# Analysis - {ident}\n\n")
        fp.write(f"_Date: {time.strftime('%Y-%m-%d %H:%M:%S')}_\n")
        fp.write(f"_Model: {MODEL}_\n\n")
        if not ai:
            fp.write("Empty result\n")
            return

        ms = ai.get("main_subject") or {}
        if ms:
            author = _fmt(ms.get("author")) or ident
            fp.write(f"## صاحب کانال: {author}\n\n")
            if ms.get("channel_url"):
                fp.write(f"**لینک:** {ms['channel_url']}\n\n")

            fp.write("### اطلاعات شخصی\n\n")
            fields = [
                ("names", "اسم‌ها"),
                ("age", "سن"),
                ("birth_date", "متولد"),
                ("grade", "پایه"),
                ("field", "رشته"),
                ("education", "تحصیلات"),
                ("city", "شهر"),
                ("height", "قد"),
                ("weight", "وزن"),
                ("mbti", "MBTI"),
                ("job", "شغل"),
                ("relationship_status", "وضعیت رابطه"),
                ("smoking", "سیگار"),
                ("internet", "اینترنت"),
                ("device", "دستگاه"),
                ("plans", "برنامه‌ها"),
                ("emotional_state", "وضعیت روحی"),
            ]
            for key, label in fields:
                v = ms.get(key)
                if _has(v):
                    fp.write(f"- **{label}:** {_fmt(v)}\n")

            phys = ms.get("physical")
            if phys and isinstance(phys, dict):
                fp.write("\n### ظاهر\n\n")
                for k, v in phys.items():
                    if _has(v):
                        fp.write(f"- {k}: {_fmt(v)}\n")

            family = ms.get("family") or []
            if family:
                fp.write("\n### خانواده\n\n")
                for f in family:
                    parts = []
                    if f.get("relation"):
                        parts.append(f["relation"])
                    if f.get("name"):
                        parts.append(f"({f['name']})")
                    if f.get("age"):
                        parts.append(f"- {f['age']} ساله")
                    if f.get("job"):
                        parts.append(f"- {f['job']}")
                    if f.get("detail"):
                        parts.append(f"- {f['detail']}")
                    if parts:
                        fp.write(f"- {' '.join(parts)}\n")
            if ms.get("family_context"):
                fp.write(f"\n**زمینه خانوادگی:** {ms['family_context']}\n")

            friends = ms.get("friends") or []
            if friends:
                fp.write("\n### دوستان\n\n")
                for f in friends:
                    parts = []
                    if f.get("name"):
                        parts.append(f["name"])
                    if f.get("aliases"):
                        parts.append(f"(معروف به {_fmt(f['aliases'])})")
                    if f.get("relation"):
                        parts.append(f"- {f['relation']}")
                    if f.get("city"):
                        parts.append(f"- {f['city']}")
                    if f.get("age"):
                        parts.append(f"- {f['age']}")
                    if f.get("job"):
                        parts.append(f"- {f['job']}")
                    if f.get("family"):
                        parts.append(f"- {f['family']}")
                    if f.get("detail"):
                        parts.append(f"- {f['detail']}")
                    if parts:
                        fp.write(f"- {' '.join(parts)}\n")

            interests = ms.get("interests")
            if interests and isinstance(interests, dict):
                fp.write("\n### علایق\n\n")
                for k, v in interests.items():
                    if _has(v):
                        fp.write(f"- **{k}:** {_fmt(v)}\n")

            health = ms.get("health") or []
            if health:
                fp.write("\n### سلامتی\n\n")
                for h in health:
                    if not h.get("issue"):
                        continue
                    detail = f" — {h['detail']}" if h.get("detail") else ""
                    fp.write(f"- {h['issue']}{detail}\n")

            ev = ms.get("evidence") or {}
            if ev:
                fp.write("\n### شواهد اصلی\n\n")
                for k, v in ev.items():
                    if v:
                        fp.write(f"> **{k}:** «{_fmt(v)}»\n\n")

        people = ai.get("important_people") or []
        if people:
            fp.write(f"\n## افراد مهم ({len(people)})\n\n")
            for p in people:
                fp.write(f"### {p.get('name', '?')}\n\n")
                for key, label in [
                    ("aliases", "نام‌های دیگر"),
                    ("relation_to_main", "نسبت"),
                    ("known_info", "اطلاعات"),
                ]:
                    v = p.get(key)
                    if _has(v):
                        fp.write(f"- **{label}:** {_fmt(v)}\n")
                for q in p.get("quotes") or []:
                    fp.write(f"> {q}\n\n")
                fp.write("\n")

        tensions = ai.get("tensions_and_conflicts") or []
        if tensions:
            fp.write(f"\n## تنش‌ها و درام‌ها ({len(tensions)})\n\n")
            for t in tensions:
                fp.write(f"### با {t.get('with', '?')}\n\n")
                for key, label in [
                    ("issue", "موضوع"),
                    ("detail", "جزئیات"),
                    ("outcome", "نتیجه"),
                ]:
                    v = t.get(key)
                    if _has(v):
                        fp.write(f"- **{label}:** {_fmt(v)}\n")
                for q in t.get("quotes") or []:
                    fp.write(f"> {q}\n\n")
                fp.write("\n")

        if ai.get("channel_owner_voice"):
            fp.write(f"\n## صدای صاحب کانال\n\n{ai['channel_owner_voice']}\n\n")

        if ai.get("conversation_summary"):
            fp.write(f"\n## خلاصه مکالمات\n\n{ai['conversation_summary']}\n\n")

        insights = ai.get("notable_insights") or []
        if insights:
            fp.write("\n## نکات قابل توجه\n\n")
            for i in insights:
                fp.write(f"- {i}\n")

        if ai.get("data_quality_notes"):
            fp.write(f"\n## کمبودهای داده\n\n{ai['data_quality_notes']}\n")


def main():
    if len(sys.argv) < 2:
        print("Usage: python ai_analyzer.py <ident>")
        sys.exit(1)
    ident = sys.argv[1]
    raw_path = Path(f"data/raw/{ident}.json")
    if not raw_path.exists():
        print(f"Missing: {raw_path}")
        sys.exit(1)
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
'''


def main():
    p = Path("analyzer/ai_analyzer.py")
    if not p.exists():
        print("ERROR: analyzer/ai_analyzer.py not found")
        sys.exit(1)

    backup = p.with_suffix(".py.bak3")
    if not backup.exists():
        backup.write_text(p.read_text(encoding="utf-8"), encoding="utf-8")
        print(f"Backup: {backup}")

    p.write_text(NEW_AI_ANALYZER, encoding="utf-8")
    print(f"Updated: {p}")

    cache_dir = Path("data/.ai_cache")
    if cache_dir.exists():
        count = 0
        for f in cache_dir.glob("*.json"):
            f.unlink()
            count += 1
        print(f"Cleared {count} cache files")

    print("\nDone. Now:")
    print("  git add .")
    print('  git commit -m "hybrid: single-shot if <=5000 comments, chunked only if larger"')
    print("  git pull --rebase origin main")
    print("  git push")


if __name__ == "__main__":
    main()