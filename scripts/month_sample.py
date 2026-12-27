"""Bounded monthly discovery. Reads public metadata only; no model or transcript calls."""
from calendar import monthrange
from hashlib import sha256
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
import json
import logging
from threading import Event
from urllib.error import HTTPError
import xml.etree.ElementTree as ET
from urllib.parse import urlencode
from magazine_archive import MAGAZINES, magazine_month
from video_sources import classify, recommendations, POSITIVE, NEGATIVE, PLATFORMS

KOREA = timezone(timedelta(hours=9))


def windows(today):
    prior_year = today.year - 5
    left = today.replace(year=prior_year, day=min(today.day, monthrange(prior_year, today.month)[1])) + timedelta(days=1)
    while left <= today:
        end = min(today, left.replace(day=monthrange(left.year, left.month)[1]))
        yield left, end
        left = end + timedelta(days=1)


def collect_window(job, fetch, catalog, paused, video_paused):
    provider, start, end = job
    # Adjacent search dates account for index time zones; check the publication day below.
    bounds = f" after:{start - timedelta(days=1)} before:{end + timedelta(days=1)}"
    records = []
    errors = []
    args = {"hl": "ko", "gl": "KR", "ceid": "KR:ko", "q": provider + " 추천작 OR 영화추천 OR 정주행" + bounds}
    try:
        if paused.is_set():
            raise RuntimeError("News provider rate-limited this collection pass")
        root = ET.fromstring(fetch("https://news.google.com/rss/search?" + urlencode(args)))
        for item in root.findall(".//item")[:20]:
            author = item.findtext("source", "").strip()
            url = item.findtext("link", "")
            headline = item.findtext("title", "").removesuffix(" - " + author)
            day = parsedate_to_datetime(item.findtext("pubDate")).astimezone(KOREA).date()
            if not start <= day <= end or not author or not url.startswith("https://"):
                continue
            if not POSITIVE.search(headline) or NEGATIVE.search(headline):
                continue
            found, platforms = classify(headline, "", catalog)
            if platforms != {provider}:
                continue
            titles = [t for (p,t),positive in found.items() if p == provider and positive]
            if titles:
                records.append(dict(provider=provider, author=author, date=day.isoformat(), url=url, titles=titles))
    except Exception as exc:
        if isinstance(exc, HTTPError) and exc.code == 429:
            paused.set()
        errors.append(str(exc))
    try:
        if video_paused.is_set():
            raise RuntimeError("Video provider rate-limited this collection pass")
        query = provider + " 영화 드라마 추천" + bounds
        for row in recommendations(fetch, catalog, lambda s: datetime.fromisoformat(s.replace("Z","+00:00")).astimezone(KOREA).date().isoformat(), [query], limit=3):
            if row["provider"] == provider and start.isoformat() <= row["date"] <= end.isoformat():
                records.append(row)
    except Exception as exc:
        if isinstance(exc, HTTPError) and exc.code == 429:
            video_paused.set()
        errors.append(str(exc))
    if errors:
        logging.warning("Monthly sample %s %s: %s", provider, start, errors)
    return records, not errors


def sample_months(today, fetch, catalog, checkpoint=None, baseline=None):
    previous = json.loads(checkpoint.read_text()) if checkpoint and checkpoint.exists() else {}
    initialized = baseline or {}
    paused = Event()
    jobs = [(provider, start, end) for start,end in windows(today) for provider in PLATFORMS]
    state = {}
    pending = []
    video_paused = Event()
    for job in jobs:
        provider, start, end = job
        key = f"{provider}/{start:%Y-%m}"
        entry = previous.get(key, initialized.get(key, {}))
        state[key] = entry
        if entry.get("archive_version") == 1 and entry.get("from", "9999") <= start.isoformat() and entry.get("through", "") >= (end if end < today else end - timedelta(days=6)).isoformat():
            continue
        if entry.get("attempt") == today.isoformat():
            continue
        pending.append((entry.get("attempt",""), sha256(key.encode()).hexdigest(), key, job))
    # Spread each small batch across years and platforms. Untouched windows take priority.
    editorial_cache = {}
    blocked_magazines = set()
    for _, _, key, job in sorted(pending)[:6]:
        _, start, end = job
        rows, success = collect_window(job, fetch, catalog, paused, video_paused)
        for author, domain in MAGAZINES.items():
            cache_key = (domain, start, end)
            if domain in blocked_magazines:
                success = False
                continue
            try:
                if cache_key not in editorial_cache:
                    editorial_cache[cache_key] = magazine_month((author, domain, start, end), fetch)
                rows.extend(row for row in editorial_cache[cache_key] if row["provider"] == job[0])
            except Exception as exc:
                success = False
                if isinstance(exc, HTTPError) and exc.code == 429:
                    blocked_magazines.add(domain)
                logging.warning("Editorial archive %s %s: %s", domain, start, exc)
        entry = state[key]
        merged = {r["url"]: r for r in entry.get("rows", []) + rows}
        state[key] = {"archive_version": 1 if success else 0, "attempt": today.isoformat(), "from": start.isoformat(),
                      "through": end.isoformat() if success else entry.get("through",""),
                      "rows": list(merged.values())}
    if checkpoint:
        temp = checkpoint.with_suffix(".tmp")
        temp.write_text(json.dumps(state,ensure_ascii=False))
        temp.replace(checkpoint)
    return [row for value in state.values() for row in value.get("rows", [])]
