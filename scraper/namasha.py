#!/usr/bin/env python3
import sys, re, json, time
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor, as_completed

try:
    from bs4 import BeautifulSoup
except ImportError:
    print("pip install beautifulsoup4"); sys.exit(1)

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

BASE = "https://www.namasha.com"
TIMEOUT = 20
PARALLEL = 5


def build_session():
    s = requests.Session()
    retry = Retry(total=3, backoff_factor=0.5,
                  status_forcelist=[429, 502, 503, 504])
    s.mount("https://", HTTPAdapter(max_retries=retry, pool_maxsize=16))
    s.headers.update({
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                      "AppleWebKit/537.36 Chrome/124.0 Safari/537.36",
        "Accept-Language": "fa-IR,fa;q=0.9,en;q=0.8",
    })
    return s


def classify_url(url):
    url = url.split("?")[0].split("#")[0].rstrip("/")
    m = re.search(r"namasha\.com/v/([A-Za-z0-9]+)", url)
    if m: return "video", m.group(1)
    m = re.search(r"namasha\.com/(?:channel/?)?([A-Za-z0-9_\-\.]+)", url)
    if m: return "channel", m.group(1)
    return None, None


THUMB_RE = re.compile(r'data-id="(\d+)"[^>]*class="[^"]*thumbnail', re.I)
SLUG_RE = re.compile(r'href="[^"]*?/v/([A-Za-z0-9]+)"')
TITLE_RE = re.compile(r'<a[^>]+title="([^"]+)"')


def parse_video_cards(html):
    out, seen = [], set()
    for m in THUMB_RE.finditer(html):
        vid = m.group(1)
        if vid in seen: continue
        block = html[m.end():m.end() + 2000]
        s = SLUG_RE.search(block)
        t = TITLE_RE.search(block)
        if s:
            seen.add(vid)
            out.append({"vid": vid, "slug": s.group(1),
                        "url": f"{BASE}/v/{s.group(1)}",
                        "title": t.group(1).strip() if t else ""})
    return out


def fetch_channel_videos(session, channel):
    r = session.get(f"{BASE}/{channel}", timeout=TIMEOUT)
    if r.status_code != 200: return []
    videos = {v["vid"]: v for v in parse_video_cards(r.text)}
    m = re.search(r'data-params="lastId:(\d+)"', r.text)
    last_id = m.group(1) if m else None
    page = 2
    while last_id and page <= 100:
        try:
            rr = session.post(f"{BASE}/{channel}",
                              data={"lastId": last_id},
                              headers={"X-Requested-With": "XMLHttpRequest"},
                              timeout=15)
            if rr.status_code != 200: break
            cards = parse_video_cards(rr.text)
            if not cards: break
            new = 0
            for c in cards:
                if c["vid"] not in videos:
                    videos[c["vid"]] = c; new += 1
            if new == 0: break
            m = re.search(r'data-params="lastId:(\d+)"', rr.text)
            if not m or m.group(1) == last_id: break
            last_id = m.group(1); page += 1
            time.sleep(0.3)
        except Exception:
            break
    return list(videos.values())


def parse_comments(html):
    soup = BeautifulSoup(html, "html.parser")
    out = []
    for div in soup.find_all("div", class_="comment"):
        cid = div.get("data-id", "")
        parent = div.get("data-parent-id") or ""
        a = div.find("a", class_="comment-author")
        author = a.get("title", "") if a else ""
        author_url = a.get("href", "") if a else ""
        t = div.find("time")
        ts = t.get_text(strip=True) if t else ""
        p = div.find("p", class_="comment-text")
        text = ""
        if p:
            for img in p.find_all("img"):
                img.replace_with(f"[{img.get('alt','')}]")
            text = p.get_text().strip()
        lk = div.find("span", class_="comment-rate-count")
        likes = lk.get_text(strip=True) if lk else "0"
        out.append({
            "id": cid, "parent_id": parent,
            "reply": "reply" in (div.get("class") or []),
            "author": author, "author_url": author_url,
            "time": ts, "text": text, "likes": likes,
        })
    return out


def fetch_comments(session, slug):
    all_c = {}
    headers = {"X-Requested-With": "XMLHttpRequest",
               "Referer": f"{BASE}/v/{slug}"}
    for page in range(1, 50):
        params = {"id": slug}
        if page > 1: params["page"] = page
        try:
            r = session.get(f"{BASE}/videoComments", params=params,
                            headers=headers, timeout=TIMEOUT)
            if r.status_code != 200: break
            new = 0
            for c in parse_comments(r.text):
                if c["id"] and c["id"] not in all_c:
                    all_c[c["id"]] = c; new += 1
            if new == 0: break
            time.sleep(0.2)
        except Exception:
            break
    return list(all_c.values())


def fetch_all_comments(session, videos):
    results = {}
    with ThreadPoolExecutor(max_workers=PARALLEL) as pool:
        futures = {pool.submit(fetch_comments, session, v["slug"]): v
                   for v in videos}
        for i, fut in enumerate(as_completed(futures), 1):
            v = futures[fut]
            try:
                results[v["slug"]] = fut.result()
                print(f"  [{i}/{len(videos)}] {v['slug']} -> {len(results[v['slug']])} comments")
            except Exception as e:
                results[v["slug"]] = []
                print(f"  [!] {v['slug']}: {e}")
    return results


def scrape(url):
    kind, ident = classify_url(url)
    if not kind:
        print("Invalid URL"); return None
    session = build_session()
    if kind == "channel":
        videos = fetch_channel_videos(session, ident)
        if not videos:
            print("No videos found"); return None
    else:
        videos = [{"vid": ident, "slug": ident,
                   "url": f"{BASE}/v/{ident}", "title": ""}]
    print(f"{len(videos)} videos")
    comments_map = fetch_all_comments(session, videos)
    return {"kind": kind, "ident": ident, "url": url,
            "videos": videos, "comments": comments_map}


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: python namasha.py <url>"); sys.exit(1)
    result = scrape(sys.argv[1])
    if result:
        out = Path("data/raw") / f"{result['ident']}.json"
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(result, ensure_ascii=False, indent=2), "utf-8")
        print(f"Saved: {out}")
