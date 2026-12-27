"""Collect explicitly identified works from Korean editorial features."""
import html
import json
import logging
import os
import re
import time
import urllib.request
from email.utils import parsedate_to_datetime
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlencode, urlparse

KST = timezone(timedelta(hours=9))
TARGET = Path(os.environ.get("FEED_PATH", "site/live/sources.js"))
PREFIX = "const liveSources = "


def fetch(url):
    request = urllib.request.Request(url, headers={"User-Agent": "OTT-Selection/1.0"})
    with urllib.request.urlopen(request, timeout=20) as response:
        return response.read(5_000_000)


def youtube():
    feed = ET.fromstring(fetch("https://www.youtube.com/feeds/videos.xml?channel_id=UCiEEF51uRAeZeCo8CJFhGWw"))
    for entry in feed.findall("{*}entry"):
        if "주간 넷플릭스" not in entry.findtext("{*}title", ""):
            continue
        titles = re.findall("《([^《》]{1,100})》", entry.findtext(".//{*}description", ""))
        yield dict(provider="넷플릭스", author="넷플릭스 코리아", titles=titles,
                   date=datetime.fromisoformat(entry.findtext("{*}published").replace("Z","+00:00")).astimezone(KST).date().isoformat(),
                   url=entry.find("{*}link").attrib["href"])


def coupang():
    feed = ET.fromstring(fetch("https://www.youtube.com/feeds/videos.xml?channel_id=UCjn-VbcIkAeXQKCmLJV8YwQ"))
    for entry in feed.findall("{*}entry"):
        headline = entry.findtext("{*}title", "")
        match = re.search(r"['‘’]([^'‘’]{1,80})['‘’](?:\s*시즌\s*(\d+))?(?:\s+\d+화 하이라이트)?\s*$", headline)
        if not match:
            continue
        title = match[1].strip()
        if match[2]:
            title += " 시즌 " + match[2]
        published = datetime.fromisoformat(entry.findtext("{*}published").replace("Z", "+00:00"))
        yield dict(provider="쿠팡플레이", author="쿠팡플레이 공식 유튜브", titles=[title],
                   date=published.astimezone(KST).date().isoformat(), url=entry.find("{*}link").attrib["href"])


def tving():
    url = "https://cjnews.cj.net/feed/?" + urlencode({"s": "티빙 위클리 픽"})
    feed = ET.fromstring(fetch(url))
    for item in feed.findall(".//item"):
        if "티빙 위클리 픽" not in item.findtext("title", ""):
            continue
        headings = re.findall(r"<h[234]\b[^>]*>(.*?)</h[234]>", item.findtext("{*}encoded", ""), re.S | re.I)
        titles = []
        for heading in headings:
            label = html.unescape(re.sub("<[^>]+>", "", heading))
            titles.extend(re.findall(r"<([^<>]{1,90})>", label))
        yield dict(provider="티빙", author="CJ 뉴스룸", titles=titles,
                   url=item.findtext("link"), date=parsedate_to_datetime(item.findtext("pubDate")).astimezone(KST).date().isoformat())


def articles(domain, query, provider, author, cutoff):
    params = urlencode(dict(search=query, after=cutoff + "T00:00:00", per_page=50))
    for post in json.loads(fetch(f"https://{domain}/wp-json/wp/v2/posts?{params}")):
        headline = html.unescape(post["title"]["rendered"])
        if query not in headline:
            continue
        text = post["content"]["rendered"]
        headings = re.findall(r"<h[234]\b[^>]*>(.*?)</h[234]>", text, re.S | re.I)
        titles = []
        for heading in headings:
            heading = html.unescape(re.sub("<[^>]+>", "", heading)).strip()
            numbered = re.fullmatch(r"\d{1,2}[.)]\s+(.{1,80})", heading)
            if numbered:
                titles.append(numbered[1])
        yield dict(provider=provider, author=author, titles=titles,
                   url=post["link"], date=post["date"][:10])


def refresh():
    today = datetime.now(KST).date()
    cutoff = (today - timedelta(days=29)).isoformat()
    saved = json.loads(TARGET.read_text()[len(PREFIX):].strip().rstrip(";")) if TARGET.exists() else []
    records = {(s["provider"], s["url"]): s for s in saved if s["date"] >= cutoff}
    feeds = [youtube(), coupang(), tving(),
             articles("gflix.kr", "디즈니플러스 영화 추천", "디즈니+", "지플릭스", cutoff)]
    for feed in feeds:
        try:
            for s in feed:
                s["titles"] = list(dict.fromkeys(t.strip() for t in s["titles"] if t.strip()))
                if s["titles"] and cutoff <= s["date"] <= today.isoformat() and urlparse(s["url"]).scheme == "https":
                    records[(s["provider"], s["url"])] = s
        except Exception:
            logging.exception("Source refresh failed")
    TARGET.parent.mkdir(parents=True, exist_ok=True)
    temp = TARGET.with_suffix(".tmp")
    temp.write_text(PREFIX + json.dumps(list(records.values()), ensure_ascii=False) + ";\n")
    temp.replace(TARGET)


if __name__ == "__main__":
    while True:
        refresh()
        time.sleep(6 * 3600)
