"""Discover public movie videos and use their dated, publisher-supplied metadata."""
from urllib.error import HTTPError
import json
import logging
import re
from urllib.parse import urlencode
from functools import lru_cache

SHOWS = {
    "UCMYhq9OyGI5UEz_NTAoHY7A": "매불쇼 · 시네마지옥",
    "UCKFakQUa9S6TXO15xjYA1Eg": "거의없다",
    "UCIXvXBYSc9fQ7Ri5SM1r8xA": "라이너의 컬쳐쇼크",
    "UCaHGOzOyeYzLQeKsVkfLEGA": "지무비",
}
PLATFORMS = {"넷플릭스": ("넷플릭스",), "디즈니+": ("디즈니+", "디즈니플러스"),
             "티빙": ("티빙",), "쿠팡플레이": ("쿠팡플레이", "쿠플")}
POSITIVE = re.compile(r"추천|정주행|강추|최고의 영화|인생 영화|꼭 보|꼭 봐|사랑에 빠진 드라마|띵작|압도적인 걸작|극찬")
NEGATIVE = re.compile(r"비추천|추천하지|추천 안|최악|실망|혹평|망작")
CHAPTER = re.compile(r"^\s*(?:\d+:)?\d{1,2}:\d{2}\s+")
QUOTED = re.compile(r"""[《≪⟪〈「\[‘“]([^》≫⟫〉」\]’”]{2,60})[》≫⟫〉」\]’”]""")


def embedded(page, name):
    match = re.search(r"(?:var\s+)?" + name + r"\s*=\s*", page)
    if not match:
        raise ValueError(f"YouTube page missing {name}")
    return json.JSONDecoder().raw_decode(page[match.end():])[0]


def video_ids(obj):
    if isinstance(obj, list):
        for child in obj:
            yield from video_ids(child)
    elif isinstance(obj, dict):
        if "videoRenderer" in obj:
            yield obj["videoRenderer"].get("videoId", "")
        else:
            for child in obj.values():
                yield from video_ids(child)


@lru_cache(maxsize=128)
def metadata(fetch, video):
    page = fetch("https://www.youtube.com/watch?v=" + video).decode()
    player = embedded(page, "ytInitialPlayerResponse")
    details = player.get("videoDetails", {})
    stamp = player.get("microformat", {}).get("playerMicroformatRenderer", {}).get("publishDate")
    if details.get("videoId") != video or not stamp:
        return None
    return details, stamp


def classify(headline, description, catalog):
    # Exclude cross-promotion, sponsorship boilerplate and lists of unrelated links.
    intro = re.split(r"[-─━]{5,}|광고 문의|협업문의|이전 회차", description)[0][:1800]
    platforms = {p for p, aliases in PLATFORMS.items() if any(a in headline + " " + intro for a in aliases)}
    chapters = [CHAPTER.sub("", line) for line in description.splitlines() if CHAPTER.match(line)]
    headline = re.sub(r"(가족계획)\s*2(?=[≫⟫》\]’'\s]|$)", r"\1 시즌 2", headline)
    segments = [headline] + chapters + [line for line in intro.splitlines() if line.strip() and not line.startswith(("#","http"))]
    mixed = bool(NEGATIVE.search(headline))
    roundup = bool(POSITIVE.search(headline)) and not mixed
    found = {}
    for provider, works in catalog.items():
        if platforms and provider not in platforms:
            continue
        for title, pattern in works:
            for i, segment in enumerate(segments):
                if not pattern.search(segment):
                    continue
                positive = not NEGATIVE.search(segment) and (
                    bool(POSITIVE.search(segment)) or (roundup and i <= len(chapters)))
                found[provider, title] = found.get((provider, title), False) or positive
    # A single explicitly named service and bracketed work in a recommendation headline
    # can introduce a work before it appears in the site's existing catalogue.
    if len(platforms) == 1 and roundup:
        provider = next(iter(platforms))
        candidates = QUOTED.findall(headline)
        # For an explicitly recommended platform collection, chapter labels can be titles.
        for chapter in chapters:
            if re.fullmatch(r"[가-힣A-Za-z0-9][가-힣A-Za-z0-9 :·,]{1,29}", chapter):
                candidates.append(chapter)
        for title in candidates:
            title = title.strip()
            if re.search(r"추천|하이라이트|리뷰|몰아보기|예고|특집|스포|시네마|뉴스|기자|기획|주말|이슈|OTT|TOP|Pick|픽|카드|랭킹|종합|포토|단독|오늘|이번|인트로|오프닝|엔딩|마무리|광고|인사|보도자료|자막|구독|시작|[!?#]|EP\.|^\d+$|^.{1,2}위$|몇 위|번째|총정리|이상|소개", title, re.I):
                continue
            if title in {"ENG", "KOR", "SUB", "INTRO", "OUTRO", "난리도 아니야"} or any(a in title for aliases in PLATFORMS.values() for a in aliases):
                continue
            found[provider, title] = True
    return found, platforms


def recommendations(fetch, catalog, korea_date, queries, limit=5):
    seen = set()
    for query in queries:
        try:
            url = "https://www.youtube.com/results?" + urlencode({"search_query": query, "hl": "ko", "gl": "KR"})
            page = embedded(fetch(url).decode(), "ytInitialData")
            candidates = list(dict.fromkeys(video_ids(page)))[:limit]
        except Exception as exc:
            if isinstance(exc, HTTPError) and exc.code == 429:
                raise
            logging.warning("YouTube search failed for %s: %s", query, exc)
            continue
        for video in candidates:
            if video in seen or not re.fullmatch(r"[\w-]{11}", video):
                continue
            seen.add(video)
            try:
                result = metadata(fetch, video)
                if not result:
                    continue
                details, stamp = result
                yield from records(video, details, korea_date(stamp), catalog)
            except Exception as exc:
                if isinstance(exc, HTTPError) and exc.code == 429:
                    raise
                logging.warning("YouTube metadata failed for %s: %s", video, exc)


def records(video, details, day, catalog):
    title, desc = details["title"], details.get("shortDescription", "")
    channel = details["channelId"]
    if channel == "UCMYhq9OyGI5UEz_NTAoHY7A" and not re.search(r"시네[마미]\s*지옥", title + desc):
        return
    author = SHOWS.get(channel, details["author"])
    found, platforms = classify(title, desc, catalog)
    for provider in set(p for p, _ in found) | platforms:
        picks = sorted(t for (p,t), positive in found.items() if p == provider and positive)
        related = sorted(t for p,t in found if p == provider)
        if not related and not (POSITIVE.search(title) and not NEGATIVE.search(title)):
            continue
        yield dict(provider=provider, author=author, date=day, titles=picks,
                   program=title, reviewed=related, url="https://www.youtube.com/watch?v=" + video)


def search_queries(providers):
    return [p + " 영화 드라마 추천" for p in providers] + [
        "영화 평론가 OTT 추천 시네마지옥", "매불쇼 시네마지옥 추천 영화",
        "거의없다 넷플릭스 영화 리뷰", "라이너 올해 최고의 영화", "지무비 쿠팡플레이 드라마",
        "주말에 볼 영화 추천 OTT 영화 유튜버", "OTT 영화 추천 타임스탬프"]
