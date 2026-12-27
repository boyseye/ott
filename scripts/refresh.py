"""Collect explicitly identified works from Korean editorial features."""
from month_sample import sample_months
import html
from video_sources import recommendations, search_queries, SHOWS, records as video_records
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


REVIEW_CHANNELS = {
    "김시선": "UC79hJz6y1EEiIkwfHOuWC4w",
    "고몽": "UCpcft4FJXgUjnxWoQYsl7Ug",
    "B tv 이동진의 파이아키아": "UCuKKkBSGK4e9fuaquWXorJg",
}
EDITORIAL_FEEDS = {
    "정주행": "https://jeongjuhaeng.kr/feed/",
    "인포픽": "https://info-pick.kr/feed/?" + urlencode({"s": "영화 추천"}),
    "인포맨스": "https://infomans.com/feed/?" + urlencode({"s": "추천작"}),
    "김시선": "https://rss.blog.naver.com/kimsiseon.xml",
}
PICKS = re.compile(r"추천|정주행|몰아보기|필람|꼭 봐|올해의 영화|최고의 영화|명작|강추|인생작|개미쳤|연기 미침")
EXCLUDE = re.compile(r"비추천|추천하지 않|추천하지않|공개 예정|개봉 예정")


def match_picks(headline, body, catalog):
    if not PICKS.search(headline) or EXCLUDE.search(headline):
        return {}
    matches = {}
    for provider, works in catalog.items():
        found = []
        for title, pattern in works:
            if pattern.search(headline) or (body and pattern.search(body)):
                found.append(title)
        if found:
            matches[provider] = found
    return matches


def compile_catalog(sources):
    titles = {}
    for source in sources:
        titles.setdefault(source["provider"], set()).update(source["titles"])
    catalog = {}
    for provider, names in titles.items():
        works = []
        for name in names:
            # Allow typographic differences in season numbers, but never match the base film to a sequel.
            words = re.findall(r"\d+|[^\s\d]+", name)
            expression = r"\s*".join(map(re.escape, words))
            pattern = re.compile(r"(?<![\w])" + expression + r"(?![\w]|\s*[:：]|\s*(?:시즌|파트|\d))", re.I)
            works.append((name, pattern))
        catalog[provider] = works
    return catalog


def review_series(author, channel, catalog):
    root = ET.fromstring(fetch("https://www.youtube.com/feeds/videos.xml?channel_id=" + channel))
    for entry in root.findall("{*}entry"):
        stamp = datetime.fromisoformat(entry.findtext("{*}published").replace("Z", "+00:00"))
        details = dict(title=entry.findtext("{*}title", ""), shortDescription=entry.findtext(".//{*}description", ""),
                       channelId=channel, author=author)
        yield from video_records(entry.findtext("{*}videoId"), details, stamp.astimezone(KST).date().isoformat(), catalog)


def review_videos(author, channel, catalog):
    root = ET.fromstring(fetch("https://www.youtube.com/feeds/videos.xml?channel_id=" + channel))
    for entry in root.findall("{*}entry"):
        headline = entry.findtext("{*}title", "")
        # A quoted title may be followed by its season outside the quotation marks.
        headline = re.sub(r"[≫⟫》\]’']\s*,?\s*(시즌\s*\d+)", r" \1", headline)
        date = datetime.fromisoformat(entry.findtext("{*}published").replace("Z", "+00:00"))
        for provider, titles in match_picks(headline, "", catalog).items():
            yield dict(provider=provider, author=author, date=date.astimezone(KST).date().isoformat(),
                       url=entry.find("{*}link").attrib["href"], titles=titles)


def editorial_picks(author, url, catalog):
    root = ET.fromstring(fetch(url))
    for item in root.findall(".//item"):
        headline = html.unescape(item.findtext("title", ""))
        # Read editorial headings only; paragraphs may mention works merely for comparison.
        headings = re.findall(r"<h[234]\b[^>]*>(.*?)</h[234]>", item.findtext("{*}encoded", ""), re.S | re.I)
        body = "\n".join(html.unescape(re.sub("<[^>]+>", " ", h)) for h in headings)
        publisher = author or item.findtext("source", "").strip()
        if not publisher:
            continue
        for provider, titles in match_picks(headline, body, catalog).items():
            yield dict(provider=provider, author=publisher, titles=titles, url=item.findtext("link"),
                       date=parsedate_to_datetime(item.findtext("pubDate")).astimezone(KST).date().isoformat())


def refresh():
    today = datetime.now(KST).date()
    cutoff = (today - timedelta(days=29)).isoformat()
    archive_cutoff = today.replace(year=today.year - 5, day=28 if today.month == 2 and today.day == 29 else today.day).isoformat()
    saved = json.loads(TARGET.read_text()[len(PREFIX):].strip().rstrip(";")) if TARGET.exists() else []
    records = {(s["provider"], s["url"]): s for s in saved if s["date"] > archive_cutoff}
    feeds = [youtube(), coupang(), tving(),
             articles("gflix.kr", "디즈니플러스 영화 추천", "디즈니+", "지플릭스", cutoff)]
    seed_path = Path(__file__).resolve().parent / "sources.js"
    if not seed_path.exists():
        seed_path = Path(__file__).resolve().parents[1] / "site" / "sources.js"
    seed = json.loads(seed_path.read_text()[len("const sources = "):].strip().rstrip(";"))
    archive = json.loads(seed_path.with_name("archive.js").read_text().removeprefix("const archivedSources = ").strip().rstrip(";"))
    catalog = compile_catalog(seed + archive + list(records.values()))
    TARGET.parent.mkdir(parents=True, exist_ok=True)
    feeds.extend(review_videos(author, channel, catalog) for author, channel in REVIEW_CHANNELS.items())
    feeds.extend(editorial_picks(author, url, catalog) for author, url in EDITORIAL_FEEDS.items())
    for provider in catalog:
        query = urlencode({"q": provider + " 추천작 OR 영화추천 OR 정주행 when:30d", "hl": "ko", "gl": "KR", "ceid": "KR:ko"})
        feeds.append(editorial_picks(None, "https://news.google.com/rss/search?" + query, {provider: catalog[provider]}))
    feeds.extend(review_series(author, channel, catalog) for channel, author in SHOWS.items())
    feeds.append(recommendations(fetch, catalog, lambda stamp: datetime.fromisoformat(stamp.replace("Z", "+00:00")).astimezone(KST).date().isoformat(), search_queries(catalog)))
    feeds.append(lambda: sample_months(today, fetch, catalog, TARGET.with_name("monthly-state.json")))
    for feed in feeds:
        try:
            for s in (feed() if callable(feed) else feed):
                s["titles"] = list(dict.fromkeys(t.strip() for t in s["titles"] if t.strip()))
                if (s["titles"] or s.get("program")) and archive_cutoff < s["date"] <= today.isoformat() and urlparse(s["url"]).scheme == "https":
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
