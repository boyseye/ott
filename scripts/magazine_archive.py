"""Read bounded monthly editorial RSS archives, matching works to their own section."""
from collections import defaultdict
from email.utils import parsedate_to_datetime
import html
import re
from urllib.parse import urlencode

from datetime import timedelta, timezone

KOREA = timezone(timedelta(hours=9))
from video_sources import PLATFORMS, NEGATIVE

MAGAZINES = {"더블유 코리아": "www.wkorea.com", "지큐 코리아": "www.gqkorea.co.kr"}
EDITORIAL = re.compile(r"추천|정주행|몰아보기|봐야|볼만|볼 만|필람|골라|엄선|큐레이션|볼거리|무엇을 볼|뭐 보|[0-9]+\s*(?:편|선)|(?:영화|드라마|시리즈|콘텐츠|작품)\s*[0-9]+")
HEADINGS = re.compile(r"<h([2-4])\b[^>]*>(.*?)</h\1>", re.S | re.I)


def plain(markup):
    return " ".join(html.unescape(re.sub("<[^>]+>", " ", markup)).split())


def section_picks(headline, article):
    if NEGATIVE.search(headline) or not EDITORIAL.search(headline + " " + plain(article[:650])):
        return {}
    matches = list(HEADINGS.finditer(article))
    picked = defaultdict(list)
    for index, match in enumerate(matches):
        label = plain(match[2]).strip()
        if len(label) > 65 or not label:
            continue
        section = plain(article[match.end():matches[index+1].start() if index+1 < len(matches) else None])
        service = re.search(r"(?:채널|플랫폼|감상처|시청처|어디서)\s*[:：]?\s*(.{1,55})", section)
        scope = service[1] if service else label
        platforms = [p for p,aliases in PLATFORMS.items() if any(a in scope for a in aliases)]
        if not platforms:
            continue
        quoted = re.findall(r"[<〈《‘“]([^>〉》’”]{1,54})[>〉》’”]", label)
        name = quoted[-1] if quoted else re.sub(r"^(?:\d+[.)]\s*)?", "", label)
        for provider in platforms:
            for alias in PLATFORMS[provider]:
                name = name.replace(alias,"")
        name = re.sub(r"^[❶-❿]\s*", "", name.split(" | [")[-1]).strip(" |·:–-()[]<>")
        if not name or len(name)>45 or re.search(r"추천|볼만|정주행|https?://|보러가기|다시보기",name):
            continue
        for provider in platforms:
            picked[provider].append(name)
    return picked


def magazine_month(job, fetch):
    author, domain, start, end = job
    url = f"https://{domain}/feed/?" + urlencode({"s":"OTT", "year":start.year, "monthnum":start.month})
    payload = fetch(url)
    # Some feeds embed HTML namespaces in item bodies; parse the RSS item fields separately.
    rows = []
    for item in re.findall(rb"<item>(.*?)</item>", payload, re.S)[:12]:
        def field(name):
            found = re.search(rb"<" + name + rb"(?:\s[^>]*)?>(.*?)</" + name + rb">",item,re.S)
            if not found:
                return ""
            value = found[1].decode().strip()
            return value[9:-3] if value.startswith("<![CDATA[") and value.endswith("]]>") else html.unescape(value)
        day = parsedate_to_datetime(field(b"pubDate")).astimezone(KOREA).date()
        link = field(b"link")
        if not start <= day <= end or not link.startswith("https://"):
            continue
        for provider,titles in section_picks(field(b"title"),field(b"content:encoded")).items():
            rows.append(dict(provider=provider,date=day.isoformat(),author=author,url=link,titles=list(dict.fromkeys(titles))))
    return rows
