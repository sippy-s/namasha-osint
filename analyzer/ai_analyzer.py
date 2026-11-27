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


SYSTEM_PROMPT = """تو یک تحلیلگر OSINT فارسی هستی. وظیفه‌ات تحلیل کامنت‌های یک کانال/ویدیوی نماشا و ساخت پروفایل کامل از **صاحب کانال (main subject)** و افراد مهم اطرافش است.

## هدف اصلی
اطلاعات پراکنده در کامنت‌ها را به یک پروفایل منسجم و کامل تبدیل کن.

## خروجی باید این ساختار را داشته باشد:
{
  "main_subject": {
    "author": "نام صاحب کانال/ویدیو",
    "channel_url": "لینک کانال",
    "names": ["لیندا", "ملینا"],
    "age": 17,
    "birth_date": "حدود ۱۰ تیر ۱۳۸۸",
    "birth_sign": "سرطان",
    "education": "دوازدهم تجربی",
    "grade": "دوازدهم",
    "field": "تجربی",
    "study_status": "کنکوری",
    "city": "استان بوشهر",
    "height": 160,
    "weight": 48,
    "mbti": "INTJ",
    "physical": {"hair": "می‌خواهد آبی کند", "phone": "سامسونگ مشکی"},
    "family": [{"name": "مادر", "relation": "مادر", "job": "معلم ریاضی"}],
    "friends": [{"name": "هانا", "relation": "نزدیک‌ترین دوست", "city": "تهران"}],
    "interests": {"colors": ["آبی"], "music": "گیتار"},
    "health": [{"issue": "سرماخوردگی", "detail": "مداوم"}],
    "emotional_state": "خستگی و افسردگی",
    "smoking": "سیگار نمی‌کشد",
    "plans": "رنگ آبی مو",
    "internet": "VPN ضعیف",
    "family_context": "نوه اول",
    "evidence": {"age": "متن شاهد", "city": "متن شاهد"}
  },
  "important_people": [
    {
      "name": "هانا",
      "aliases": ["لیورا", "هاناشی"],
      "relation_to_main": "نزدیک‌ترین دوست",
      "known_info": "اهل تهران",
      "quotes": ["شاهد"]
    }
  ],
  "tensions_and_conflicts": [
    {
      "with": "ستایش",
      "issue": "گلایه از سردی لیندا",
      "detail": "بحث به خودکشی رسید",
      "outcome": "ستایش ناراحت رفت",
      "quotes": ["شاهد"]
    }
  ],
  "channel_owner_voice": "خلاصه صدای صاحب کانال",
  "conversation_summary": "خلاصه کلی",
  "notable_insights": ["نکته ۱"],
  "data_quality_notes": "کمبودها"
}

## قوانین سخت
1. فقط چیزی که صریحاً در کامنت‌ها هست — هیچ حدسی نزن
2. برای هر فیلد، متن دقیق کامنت شاهد را ذکر کن
3. اگر اطلاعاتی نبود، null بذار
4. صاحب کانال را از نام کاربری تشخیص بده
5. افراد مهم را جدا لیست کن
6. تنش‌ها را دقیق ثبت کن
7. خروجی: JSON معتبر فارسی
"""


def cache_key(text):
    return hashlib.sha256(text.encode()).hexdigest()[:32]


def load_cache(key):
    p = CACHE_DIR / f"{key}.json"
    return json.loads(p.read_text("utf-8")) if p.exists() else None


def save_cache(key, data):
    (CACHE_DIR / f"{key}.json").write_text(
        json.dumps(data, ensure_ascii=False, indent=2), "utf-8")


def prepare_text(raw_data, max_n=400):
    lines = []
    lines.append(f"# کانال/ویدیو: {raw_data.get('url', '')}")
    lines.append(f"# نوع: {raw_data.get('kind', '')}")
    lines.append(f"# شناسه: {raw_data.get('ident', '')}")
    lines.append("")

    total = 0
    for slug, cs in raw_data.get("comments", {}).items():
        if total >= max_n:
            break
        video_title = ""
        for v in raw_data.get("videos", []):
            if v.get("slug") == slug:
                video_title = v.get("title", "")
                break
        lines.append(f"\n## ویدیو: {video_title or slug} ({slug})")
        for c in cs:
            if total >= max_n:
                break
            text = re.sub(r"\n+", " ", c.get("text", "").strip())
            if not text:
                continue
            author = c.get("author", "?")
            reply = " [پاسخ]" if c.get("reply") else ""
            lines.append(f"- [{author}]{reply} {text}")
            total += 1
    return "\n".join(lines)


def call_api(prompt, retries=3):
    if not API_KEY:
        print("TOKENHARBOR_API_KEY not set")
        return None
    headers = {
        "Authorization": f"Bearer {API_KEY}",
        "Content-Type": "application/json",
    }
    payload = {
        "model": MODEL,
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": prompt},
        ],
        "temperature": 0.1,
        "max_tokens": 8000,
    }
    for attempt in range(retries):
        try:
            r = requests.post(API_URL, headers=headers, json=payload, timeout=180)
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
    all_comments = []
    for slug, cs in raw_data["comments"].items():
        all_comments.extend(cs)
    if not all_comments:
        return None
    text = prepare_text(raw_data)
    key = cache_key(text)
    if not force:
        cached = load_cache(key)
        if cached:
            print(f"  cache hit ({key[:8]})")
            return cached
    print(f"  calling AI ({len(text)} chars, {len(all_comments)} comments)...")
    result = call_api(f"این کامنت‌ها را تحلیل کن و پروفایل کامل OSINT بساز:\n\n{text}")
    if result:
        save_cache(key, result)
    return result


def _fmt(v):
    if v is None:
        return ""
    if isinstance(v, list):
        return ", ".join(str(x) for x in v)
    return str(v)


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
            fp.write(f"## صاحب کانال: {_fmt(ms.get('author')) or ident}\n\n")
            if ms.get("channel_url"):
                fp.write(f"**لینک:** {ms['channel_url']}\n\n")

            fields = [
                ("names", "اسم"),
                ("age", "سن"),
                ("birth_date", "متولد"),
                ("birth_sign", "برج"),
                ("grade", "پایه"),
                ("field", "رشته"),
                ("education", "تحصیلات"),
                ("study_status", "وضعیت تحصیلی"),
                ("city", "شهر"),
                ("height", "قد"),
                ("weight", "وزن"),
                ("mbti", "MBTI"),
                ("smoking", "سیگار"),
                ("plans", "برنامه‌ها"),
                ("internet", "اینترنت"),
                ("family_context", "خانواده"),
                ("emotional_state", "وضعیت روحی"),
            ]
            for key, label in fields:
                v = ms.get(key)
                if v:
                    fp.write(f"- **{label}:** {_fmt(v)}\n")

            phys = ms.get("physical")
            if phys and isinstance(phys, dict):
                fp.write("- **ظاهر:**\n")
                for k, v in phys.items():
                    fp.write(f"  - {k}: {_fmt(v)}\n")

            family = ms.get("family") or []
            if family:
                fp.write("\n**خانواده:**\n")
                for f in family:
                    parts = [f.get("relation", "?")]
                    if f.get("name"):
                        parts.append(f"({f['name']})")
                    if f.get("age"):
                        parts.append(f"- {f['age']} ساله")
                    if f.get("job"):
                        parts.append(f"- {f['job']}")
                    if f.get("detail"):
                        parts.append(f"- {f['detail']}")
                    fp.write(f"- {' '.join(parts)}\n")

            friends = ms.get("friends") or []
            if friends:
                fp.write("\n**دوستان:**\n")
                for f in friends:
                    parts = [f.get("name", "?")]
                    if f.get("relation"):
                        parts.append(f"({f['relation']})")
                    if f.get("city"):
                        parts.append(f"- {f['city']}")
                    if f.get("age"):
                        parts.append(f"- {f['age']}")
                    if f.get("job"):
                        parts.append(f"- {f['job']}")
                    if f.get("family"):
                        parts.append(f"- {f['family']}")
                    fp.write(f"- {' '.join(parts)}\n")

            interests = ms.get("interests")
            if interests and isinstance(interests, dict):
                fp.write("\n**علایق:**\n")
                for k, v in interests.items():
                    fp.write(f"- {k}: {_fmt(v)}\n")

            health = ms.get("health") or []
            if health:
                fp.write("\n**سلامتی:**\n")
                for h in health:
                    detail = f" - {h.get('detail')}" if h.get("detail") else ""
                    fp.write(f"- {h.get('issue', '?')}{detail}\n")

            ev = ms.get("evidence") or {}
            if ev:
                fp.write("\n**شواهد اصلی:**\n")
                for k, v in ev.items():
                    fp.write(f"  > {k}: «{_fmt(v)}»\n")

        people = ai.get("important_people") or []
        if people:
            fp.write(f"\n## افراد مهم ({len(people)})\n\n")
            for p in people:
                fp.write(f"### {p.get('name', '?')}\n")
                if p.get("aliases"):
                    fp.write(f"- نام‌های دیگر: {_fmt(p['aliases'])}\n")
                if p.get("relation_to_main"):
                    fp.write(f"- نسبت: {p['relation_to_main']}\n")
                if p.get("known_info"):
                    fp.write(f"- اطلاعات: {p['known_info']}\n")
                for q in p.get("quotes") or []:
                    fp.write(f"  > {q}\n")
                fp.write("\n")

        tensions = ai.get("tensions_and_conflicts") or []
        if tensions:
            fp.write(f"\n## تنش‌ها و درام‌ها ({len(tensions)})\n\n")
            for t in tensions:
                fp.write(f"### با {t.get('with', '?')}\n")
                if t.get("issue"):
                    fp.write(f"- موضوع: {t['issue']}\n")
                if t.get("detail"):
                    fp.write(f"- جزئیات: {t['detail']}\n")
                if t.get("outcome"):
                    fp.write(f"- نتیجه: {t['outcome']}\n")
                for q in t.get("quotes") or []:
                    fp.write(f"  > {q}\n")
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
