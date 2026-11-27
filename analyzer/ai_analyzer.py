#!/usr/bin/env python3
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

CHUNK_SIZE = 250      # کامنت در هر تکه
MAX_TOKENS = 8000     # حداکثر توکن خروجی هر تکه


SYSTEM_PROMPT = """تو یک تحلیلگر OSINT فارسی هستی. وظیفه‌ات تحلیل کامنت‌های یک کانال/ویدیوی نماشا و ساخت پروفایل کامل از **صاحب کانال (main subject)** و افراد مهم اطرافش است.

## هدف
اطلاعات پراکنده در کامنت‌ها را به یک پروفایل منسجم، کامل و مستند تبدیل کن.

## خروجی باید این ساختار را داشته باشد (مقادیر نمونه فقط فرمت را نشان می‌دهند، آن‌ها را کپی نکن):

{
  "main_subject": {
    "author": null,
    "channel_url": null,
    "names": [],
    "nicknames": [],
    "age": null,
    "birth_date": null,
    "birth_sign": null,
    "education": null,
    "grade": null,
    "field": null,
    "study_status": null,
    "school": null,
    "city": null,
    "province": null,
    "neighborhood": null,
    "height": null,
    "weight": null,
    "mbti": null,
    "physical": {
      "hair": null,
      "eyes": null,
      "skin": null,
      "phone": null,
      "wanted_phone": null,
      "style": null
    },
    "family": [
      {"relation": null, "name": null, "age": null, "job": null, "detail": null}
    ],
    "family_context": null,
    "friends": [
      {"name": null, "aliases": [], "relation": null, "city": null, "age": null, "job": null, "family": null, "detail": null}
    ],
    "enemies_or_tensions": [
      {"name": null, "issue": null, "outcome": null}
    ],
    "interests": {
      "colors": [],
      "objects": [],
      "music": null,
      "instruments": [],
      "instruments_wish": [],
      "anime": [],
      "movies": [],
      "games": [],
      "books": [],
      "hobbies": [],
      "sports": [],
      "social_media": [],
      "food": [],
      "places": [],
      "other": []
    },
    "health": [
      {"issue": null, "detail": null}
    ],
    "mental_health": null,
    "emotional_state": null,
    "smoking": null,
    "alcohol": null,
    "relationship_status": null,
    "plans": [],
    "dreams": [],
    "fears": [],
    "internet": null,
    "device": null,
    "daily_routine": null,
    "job": null,
    "income": null,
    "language": null,
    "religion": null,
    "politics": null,
    "education_history": [],
    "travel": [],
    "pets": [],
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
      "age": null,
      "city": null,
      "job": null,
      "family": null,
      "health": null,
      "quotes": []
    }
  ],
  "tensions_and_conflicts": [
    {
      "with": null,
      "issue": null,
      "detail": null,
      "outcome": null,
      "dates": null,
      "quotes": []
    }
  ],
  "events_and_timeline": [
    {
      "date": null,
      "event": null,
      "people": [],
      "detail": null,
      "quotes": []
    }
  ],
  "inside_jokes": [],
  "recurring_themes": [],
  "channel_owner_voice": null,
  "conversation_summary": null,
  "notable_insights": [],
  "data_quality_notes": null
}

## قوانین سخت
0. مقادیر نمونه در ساختار بالا (مثل "معلم ریاضی" یا 12 یا "تهران") فقط برای نشان دادن فرمت هستند. اگر در کامنت‌ها پیدا نشدند، null بذار. هیچ چیزی را از خودت نساز.
1. فقط چیزی که صریحاً در کامنت‌ها هست — هیچ حدسی نزن.
2. برای هر فیلد مهم، متن دقیق کامنت شاهد را در evidence ذکر کن.
3. اگر اطلاعاتی نبود، null بذار.
4. صاحب کانال را از نام کاربری کانال، کامنت‌های خودش و اشاره دیگران تشخیص بده.
5. افراد مهم را جدا از صاحب کانال لیست کن.
6. تنش‌ها/درام‌ها را دقیق ثبت کن.
7. خروجی: JSON معتبر فارسی.
"""


MERGE_PROMPT = """تو یک ادغام‌کننده اطلاعات OSINT هستی. چند نتیجه تحلیل از تکه‌های مختلف کامنت‌های یک کانال را دریافت می‌کنی. وظیفه‌ات ادغام آن‌ها به **یک پروفایل نهایی منسجم** است.

## قوانین ادغام
1. **همه اطلاعات** از همه تکه‌ها را جمع کن — هیچ چیز را حذف نکن.
2. اگر یک فیلد در چند تکه مقدار متفاوت داشت، **همه مقادیر** را نگه دار (در لیست) یا کامل‌ترین را انتخاب کن.
3. اگر یک فیلد در یک تکه null بود و در تکه دیگر مقدار داشت، مقدار را بردار.
4. لیست‌ها (دوستان، خانواده، علایق، ...) را **ادغام کن و تکراری‌ها را حذف کن**.
5. شواهد (evidence) را کامل نگه دار.
6. ساختار خروجی دقیقاً مثل ساختار ورودی باشد.
7. مقادیر نمونه را کپی نکن.

خروجی: یک JSON معتبر با همان ساختار.
"""


def cache_key(text):
    return hashlib.sha256(text.encode()).hexdigest()[:32]


def load_cache(key):
    p = CACHE_DIR / f"{key}.json"
    return json.loads(p.read_text("utf-8")) if p.exists() else None


def save_cache(key, data):
    (CACHE_DIR / f"{key}.json").write_text(
        json.dumps(data, ensure_ascii=False, indent=2), "utf-8")


def prepare_chunks(raw_data):
    """کامنت‌ها را به تکه‌های CHUNK_SIZEتایی تقسیم می‌کند."""
    lines = []
    lines.append(f"# کانال/ویدیو: {raw_data.get('url', '')}")
    lines.append(f"# نوع: {raw_data.get('kind', '')}")
    lines.append(f"# شناسه: {raw_data.get('ident', '')}")
    lines.append("")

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

    header = "\n".join(lines)
    chunks = []
    for i in range(0, len(comments), CHUNK_SIZE):
        chunk_comments = comments[i:i + CHUNK_SIZE]
        chunk_lines = [header, f"\n# تکه {i // CHUNK_SIZE + 1} از {(len(comments) + CHUNK_SIZE - 1) // CHUNK_SIZE}"]
        current_video = None
        for c in chunk_comments:
            if c["video"] != current_video:
                current_video = c["video"]
                chunk_lines.append(f"\n## ویدیو: {current_video}")
            reply = " [پاسخ]" if c["reply"] else ""
            chunk_lines.append(f"- [{c['author']}]{reply} {c['text']}")
        chunks.append("\n".join(chunk_lines))

    return chunks, len(comments)


def call_api(messages, retries=3, max_tokens=MAX_TOKENS):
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
                time.sleep(20 * (attempt + 1))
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
            time.sleep(10)
    return None


def analyze_chunk(chunk_text, chunk_idx, total_chunks):
    key = cache_key("chunk:" + chunk_text)
    cached = load_cache(key)
    if cached:
        print(f"  [تکه {chunk_idx}/{total_chunks}] cache hit")
        return cached
    print(f"  [تکه {chunk_idx}/{total_chunks}] calling AI ({len(chunk_text)} chars)...")
    result = call_api([
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": f"این کامنت‌ها را تحلیل کن و پروفایل کامل OSINT بساز:\n\n{chunk_text}"},
    ])
    if result:
        save_cache(key, result)
    return result


def merge_chunks(results, raw_data):
    """نتایج تکه‌ها را با AI ادغام می‌کند. اگر تکه‌ها زیاد باشند، در چند مرحله."""
    if len(results) == 1:
        return results[0]

    combined = {"channel_url": raw_data.get("url", ""), "chunks": results}
    combined_text = json.dumps(combined, ensure_ascii=False)
    print(f"  merging {len(results)} chunks ({len(combined_text)} chars)...")
    merged = call_api([
        {"role": "system", "content": MERGE_PROMPT},
        {"role": "user", "content": f"این تکه‌ها را ادغام کن:\n\n{combined_text}"},
    ], max_tokens=MAX_TOKENS)

    if not merged:
        print("  [!] merge failed, using first chunk only")
        return results[0]
    return merged


def analyze(raw_data, force=False):
    chunks, total_comments = prepare_chunks(raw_data)
    if not chunks:
        return None
    print(f"  {total_comments} comments in {len(chunks)} chunk(s)")

    results = []
    for i, chunk in enumerate(chunks, 1):
        r = analyze_chunk(chunk, i, len(chunks))
        if r:
            results.append(r)
        time.sleep(2)

    if not results:
        return None

    if len(results) == 1:
        final = results[0]
    else:
        final = merge_chunks(results, raw_data)

    if final and not final.get("main_subject", {}).get("channel_url"):
        final.setdefault("main_subject", {})["channel_url"] = raw_data.get("url", "")
    return final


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
        fp.write(f"_Model: {MODEL}_\n")
        total_c = sum(len(v) for v in raw.get("comments", {}).values())
        fp.write(f"_Videos: {len(raw.get('videos', []))}, Comments: {total_c}_\n\n")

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
                ("nicknames", "لقب‌ها"),
                ("age", "سن"),
                ("birth_date", "متولد"),
                ("birth_sign", "برج"),
                ("grade", "پایه"),
                ("field", "رشته"),
                ("education", "تحصیلات"),
                ("study_status", "وضعیت تحصیلی"),
                ("school", "مدرسه"),
                ("city", "شهر"),
                ("province", "استان"),
                ("neighborhood", "محله"),
                ("height", "قد"),
                ("weight", "وزن"),
                ("mbti", "MBTI"),
                ("job", "شغل"),
                ("income", "درآمد"),
                ("language", "زبان"),
                ("religion", "مذهب"),
                ("politics", "سیاست"),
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

            enemies = ms.get("enemies_or_tensions") or []
            if enemies:
                fp.write("\n### دشمنان/تنش‌ها (خلاصه)\n\n")
                for e in enemies:
                    fp.write(f"- {e.get('name', '?')}: {e.get('issue', '')}")
                    if e.get("outcome"):
                        fp.write(f" → {e['outcome']}")
                    fp.write("\n")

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

            for key, label in [
                ("mental_health", "سلامت روان"),
                ("emotional_state", "وضعیت روحی"),
                ("smoking", "سیگار"),
                ("alcohol", "الکل"),
                ("relationship_status", "وضعیت رابطه"),
                ("internet", "اینترنت"),
                ("device", "دستگاه"),
                ("daily_routine", "روتین روزانه"),
            ]:
                v = ms.get(key)
                if _has(v):
                    fp.write(f"- **{label}:** {_fmt(v)}\n")

            for key, label in [
                ("plans", "برنامه‌ها"),
                ("dreams", "آرزوها"),
                ("fears", "ترس‌ها"),
                ("education_history", "سابقه تحصیلی"),
                ("travel", "سفرها"),
                ("pets", "حیوانات خانگی"),
            ]:
                v = ms.get(key)
                if _has(v):
                    fp.write(f"- **{label}:** {_fmt(v)}\n")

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
                    ("age", "سن"),
                    ("city", "شهر"),
                    ("job", "شغل"),
                    ("family", "خانواده"),
                    ("health", "سلامتی"),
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
                    ("dates", "تاریخ"),
                ]:
                    v = t.get(key)
                    if _has(v):
                        fp.write(f"- **{label}:** {_fmt(v)}\n")
                for q in t.get("quotes") or []:
                    fp.write(f"> {q}\n\n")
                fp.write("\n")

        events = ai.get("events_and_timeline") or []
        if events:
            fp.write(f"\n## رویدادها و جدول زمانی ({len(events)})\n\n")
            for e in events:
                fp.write(f"- **{e.get('date', '?')}:** {e.get('event', '?')}")
                if e.get("people"):
                    fp.write(f" (افراد: {_fmt(e['people'])})")
                fp.write("\n")
                if e.get("detail"):
                    fp.write(f"  - {e['detail']}\n")
                for q in e.get("quotes") or []:
                    fp.write(f"  > {q}\n")

        jokes = ai.get("inside_jokes") or []
        if jokes:
            fp.write("\n## شوخی‌های داخلی\n\n")
            for j in jokes:
                fp.write(f"- {j}\n")

        themes = ai.get("recurring_themes") or []
        if themes:
            fp.write("\n## موضوعات تکرارشونده\n\n")
            for th in themes:
                fp.write(f"- {th}\n")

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
    print(f"Analyzing: {ident}")
    ai = analyze(raw)
    out_dir = Path(f"data/analyzed/{ident}")
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "result.json").write_text(
        json.dumps(ai, ensure_ascii=False, indent=2), "utf-8")
    write_report(out_dir / "report.md", ai, ident, raw)
    print(f"OK: {out_dir}")


if __name__ == "__main__":
    main()
