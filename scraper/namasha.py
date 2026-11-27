#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Namasha Scraper — ویدیو تکی + کانال کامل + کامنت‌ها
سازگار با workflow قبلی:
    python scraper/namasha.py <url>
خروجی: data/raw/<ident>.json  (همان فرمت قبلی که ai_analyzer انتظار دارد)
"""
import argparse, json, os, re, sys, time, threading
from concurrent.futures import ThreadPoolExecutor, as_completed

try:
    from bs4 import BeautifulSoup
except ImportError:
    print("pip install beautifulsoup4"); sys.exit(1)

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

if sys.platform == "win32":
    try:
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stderr.reconfigure(encoding="utf-8")
    except Exception:
        pass

COOKIE_FILE = "cookies.json"
BASE = "https://www.namasha.com"
TIMEOUT = 20
PARALLEL_COMMENTS = 5


# ============ کوکی/سشن ============
def load_cookies(path=COOKIE_FILE):
    if not os.path.exists(path):
        return {}
    try:
        with open(path, "r", encoding="utf-8") as f:
            d = json.load(f)
    except Exception:
        return {}
    if isinstance(d, list):
        return {c["name"]: c["value"] for c in d
                if c.get("name") and c.get("value")}
    return {k: v for k, v in d.items() if isinstance(v, str)}


def build_session():
    s = requests.Session()
    retry = Retry(total=3, backoff_factor=0.5,
                  status_forcelist=[429, 502, 503, 504])
    s.mount("https://", HTTPAdapter(max_retries=retry,
                                     pool_connections=32, pool_maxsize=64))
    s.headers.update({
        "User-Agent": ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                       "AppleWebKit/537.36 Chrome/124.0.0.0 Safari/537.36"),
        "Accept-Language": "fa-IR,fa;q=0.9,en;q=0.8",
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    })
    for n, v in load_cookies().items():
        try:
            s.cookies.set(n, v, domain=".namasha.com")
        except Exception:
            pass
    return s


# ============ URL classification ============
def classify_url(url):
    """برمی‌گرداند ('video'|'channel', ident)."""
    if not url:
        return None, None
    u = url.strip().split("?")[0].split("#")[0].rstrip("/")
    m = re.search(r"namasha\.com/v/([A-Za-z0-9]+)", u)
    if m:
        return "video", m.group(1)
    # channel<id>  مثل channel7272540963
    m = re.search(r"namasha\.com/channel(\d+)$", u)
    if m:
        return "channel", "channel" + m.group(1)
    # channel/<id>  یا  channel/<name>
    m = re.search(r"namasha\.com/channel/([A-Za-z0-9_\-\.]+)", u)
    if m:
        return "channel", m.group(1)
    # /<name>  ساده
    m = re.search(r"namasha\.com/([A-Za-z0-9_\-\.]+)$", u)
    if m:
        name = m.group(1)
        if name in ("v", "channel", "videoComments", "channelVideos"):
            return None, None
        return "channel", name
    return None, None


def normalize_channel(url):
    if not url:
        return None
    url = url.strip().split("?")[0].split("#")[0].rstrip("/")
    if not url.startswith("http"):
        url = f"{BASE}/{url.lstrip('/')}"
    # channel<id>  ->  channel/<id>
    m = re.search(r"namasha\.com/channel(\d+)$", url, re.IGNORECASE)
    if m:
        return f"{BASE}/channel/{m.group(1)}"
    # channel/<id|name>
    m = re.search(r"namasha\.com/channel/?([A-Za-z0-9_\-]+)", url, re.IGNORECASE)
    if m:
        return f"{BASE}/channel/{m.group(1)}"
    # /<name>
    m = re.search(r"namasha\.com/([A-Za-z0-9_\-\.]+)$", url)
    if m:
        return f"{BASE}/{m.group(1)}"
    return url


def channel_ident(channel_url):
    if not channel_url:
        return ""
    # channel/<id|name>
    m = re.search(r"namasha\.com/channel/([A-Za-z0-9_\-\.]+)", channel_url)
    if m:
        return m.group(1)
    # channel<id>
    m = re.search(r"namasha\.com/channel(\d+)", channel_url)
    if m:
        return m.group(1)
    # /<name>
    m = re.search(r"namasha\.com/([A-Za-z0-9_\-\.]+)$", channel_url)
    if m:
        return m.group(1)
    return ""


# ============ Parse video cards ============
THUMB_RE = re.compile(
    r'<div[^>]*class="[^"]*thumbnail[^"]*"[^>]*data-id="(\d+)"',
    re.IGNORECASE)
THUMB_RE_ALT = re.compile(
    r'<div[^>]*data-id="(\d+)"[^>]*class="[^"]*thumbnail[^"]*"',
    re.IGNORECASE)
SLUG_RE = re.compile(r'href="[^"]*?/v/([A-Za-z0-9]+)"')
TITLE_RE = re.compile(r'<a[^>]+title="([^"]+)"')
LOAD_MORE_RE = re.compile(
    r'id="load-more-btn"[^>]*data-params="lastId:(\d+)"')
LOAD_MORE_RE_ALT = re.compile(r'data-params="lastId:(\d+)"')


def parse_video_cards(html):
    out, seen = [], set()
    for regex in (THUMB_RE, THUMB_RE_ALT):
        for m in regex.finditer(html):
            vid = m.group(1)
            if vid in seen:
                continue
            block = html[m.end():m.end() + 2500]
            slug_m = SLUG_RE.search(block)
            title_m = TITLE_RE.search(block)
            if slug_m:
                seen.add(vid)
                out.append({
                    "vid": vid,
                    "slug": slug_m.group(1),
                    "url": f"{BASE}/v/{slug_m.group(1)}",
                    "title": title_m.group(1).strip() if title_m else "",
                })
    return out


def get_last_id(html):
    m = LOAD_MORE_RE.search(html) or LOAD_MORE_RE_ALT.search(html)
    return m.group(1) if m else None


# ============ Auto-detect endpoint ============
def discover_endpoint(session, channel_url, first_html):
    last_id = get_last_id(first_html)
    if not last_id:
        return None
    ident = channel_ident(channel_url)
    headers = {"X-Requested-With": "XMLHttpRequest",
               "Referer": channel_url, "Accept": "*/*"}
    candidates = [
        ("POST", channel_url, {"lastId": last_id}),
        ("GET", channel_url, {"lastId": last_id}),
        ("POST", f"{BASE}/channelVideos", {"channel": ident, "lastId": last_id}),
        ("GET", f"{BASE}/channelVideos", {"channel": ident, "lastId": last_id}),
        ("POST", f"{BASE}/loadMoreChannelVideos", {"channel": ident, "lastId": last_id}),
        ("GET", f"{BASE}/loadMoreChannelVideos", {"channel": ident, "lastId": last_id}),
        ("POST", f"{channel_url}/videos", {"lastId": last_id}),
        ("GET", f"{channel_url}/videos", {"lastId": last_id}),
        ("POST", f"{BASE}/loadMoreVideos", {"channel": ident, "lastId": last_id}),
        ("GET", f"{BASE}/loadMoreVideos", {"channel": ident, "lastId": last_id}),
    ]
    for method, url, payload in candidates:
        try:
            if method == "POST":
                r = session.post(url, data=payload, headers=headers, timeout=15)
            else:
                r = session.get(url, params=payload, headers=headers, timeout=15)
            if r.status_code != 200:
                continue
            if parse_video_cards(r.text):
                return (method, url)
            try:
                j = r.json()
                for key in ("html", "content", "data", "videos"):
                    if key in j and isinstance(j[key], str):
                        if parse_video_cards(j[key]):
                            return (method, url)
            except Exception:
                pass
        except Exception:
            continue
    return None


# ============ Fetch all videos ============
def fetch_channel_videos(session, channel_url, limit=None):
    channel_url = normalize_channel(channel_url)
    all_videos, seen = {}, set()
    try:
        r = session.get(channel_url, timeout=TIMEOUT)
        if r.status_code != 200:
            print(f"  [!] status {r.status_code}")
            return []
        first_html = r.text
    except Exception as e:
        print(f"  [!] {e}")
        return []

    for c in parse_video_cards(first_html):
        if c["vid"] not in seen:
            seen.add(c["vid"])
            all_videos[c["vid"]] = c
    print(f"  صفحه 1: {len(all_videos)} ویدیو")

    if limit and len(all_videos) >= limit:
        return list(all_videos.values())[:limit]

    last_id = get_last_id(first_html)
    if not last_id:
        return list(all_videos.values())

    endpoint = discover_endpoint(session, channel_url, first_html)
    if not endpoint:
        return list(all_videos.values())
    method, url = endpoint

    ident = channel_ident(channel_url)
    headers = {"X-Requested-With": "XMLHttpRequest",
               "Referer": channel_url, "Accept": "*/*"}
    page = 2
    empty = 0
    while True:
        if limit and len(all_videos) >= limit:
            break
        if page > 200:
            break
        payload = {"lastId": last_id}
        if "channelVideos" in url or "loadMoreChannelVideos" in url or "loadMoreVideos" in url:
            payload["channel"] = ident
        try:
            if method == "POST":
                r = session.post(url, data=payload, headers=headers, timeout=15)
            else:
                r = session.get(url, params=payload, headers=headers, timeout=15)
            if r.status_code != 200:
                break
            page_cards = parse_video_cards(r.text)
            if not page_cards:
                try:
                    j = r.json()
                    for key in ("html", "content", "data", "videos"):
                        if key in j and isinstance(j[key], str):
                            page_cards = parse_video_cards(j[key])
                            if page_cards:
                                break
                except Exception:
                    pass
            new = 0
            for c in page_cards:
                if c["vid"] not in seen:
                    seen.add(c["vid"])
                    all_videos[c["vid"]] = c
                    new += 1
            next_last = get_last_id(r.text)
            if not next_last and page_cards:
                next_last = page_cards[-1]["vid"]
            print(f"  صفحه {page}: +{new} (کل {len(all_videos)})")
            if new == 0:
                empty += 1
                if empty >= 2:
                    break
            else:
                empty = 0
            if not next_last or next_last == last_id:
                break
            last_id = next_last
            page += 1
            time.sleep(0.2)
        except Exception as e:
            print(f"  [!] خطا صفحه {page}: {e}")
            break
    return list(all_videos.values())


# ============ Comments ============
def parse_comments(html):
    soup = BeautifulSoup(html, "html.parser")
    out = []
    for div in soup.find_all("div", class_="comment"):
        classes = div.get("class", [])
        cid = div.get("data-id", "")
        parent = div.get("data-parent-id") or ""
        author_a = div.find("a", class_="comment-author")
        author = author_a.get("title", "") if author_a else ""
        author_url = author_a.get("href", "") if author_a else ""
        time_el = div.find("time")
        ts = time_el.get_text(strip=True) if time_el else ""
        text_p = div.find("p", class_="comment-text")
        text = ""
        if text_p:
            for img in text_p.find_all("img"):
                alt = img.get("alt", "")
                img.replace_with(f"[{alt}]" if alt else "")
            text = text_p.get_text().strip()
        like_btn = div.find("button", class_="comment-rate-btn")
        likes = "0"
        if like_btn:
            ls = like_btn.find("span", class_="comment-rate-count")
            if ls:
                likes = ls.get_text(strip=True)
        out.append({
            "id": cid, "parent_id": parent,
            "reply": "reply" in classes,
            "author": author, "author_url": author_url,
            "time": ts, "text": text, "likes": likes,
        })
    return out


def fetch_comments(session, vid, slug=""):
    all_c = {}
    headers = {"X-Requested-With": "XMLHttpRequest",
               "Referer": f"{BASE}/v/{slug or vid}", "Accept": "*/*"}
    for page in range(1, 50):
        params = {"id": vid}
        if page > 1:
            params["page"] = page
        try:
            r = session.get(f"{BASE}/videoComments", params=params,
                            headers=headers, timeout=TIMEOUT)
            if r.status_code != 200:
                break
            comments = parse_comments(r.text)
            new = 0
            for c in comments:
                if c["id"] and c["id"] not in all_c:
                    all_c[c["id"]] = c
                    new += 1
            if new == 0:
                break
            time.sleep(0.15)
        except Exception:
            break
    return list(all_c.values())


def fetch_all_comments(session, videos):
    results = {}
    done = 0
    total = len(videos)
    lock = threading.Lock()

    def worker(v):
        try:
            return v["slug"], fetch_comments(session, v["vid"], v["slug"])
        except Exception as e:
            print(f"  [!] {v['slug']}: {e}")
            return v["slug"], []

    with ThreadPoolExecutor(max_workers=PARALLEL_COMMENTS) as pool:
        futures = {pool.submit(worker, v): v for v in videos}
        for fut in as_completed(futures):
            v = futures[fut]
            try:
                slug, comments = fut.result()
            except Exception:
                continue
            with lock:
                results[slug] = comments
                done += 1
                print(f"  [{done}/{total}] {slug} -> {len(comments)} comments")
    return results


# ============ Main scrape ============
def scrape(url):
    kind, ident = classify_url(url)
    if not kind:
        print("Invalid URL")
        return None
    session = build_session()

    if kind == "channel":
        videos = fetch_channel_videos(session, url)
        if not videos:
            print("No videos found")
            return None
        ident = channel_ident(normalize_channel(url)) or ident
    else:
        videos = [{"vid": ident, "slug": ident,
                   "url": f"{BASE}/v/{ident}", "title": ""}]
        ident = ident

    print(f"{len(videos)} videos")
    comments_map = fetch_all_comments(session, videos)
    return {
        "kind": kind, "ident": ident, "url": url,
        "videos": videos, "comments": comments_map,
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("url", nargs="?")
    ap.add_argument("--output", "-o", default=None)
    args = ap.parse_args()
    url = args.url or input("URL: ").strip()
    result = scrape(url)
    if not result:
        print("Scrape failed")
        return 1
    out = args.output or f"data/raw/{result['ident']}.json"
    from pathlib import Path
    p = Path(out)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(result, ensure_ascii=False, indent=2), "utf-8")
    print(f"Saved: {p}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
