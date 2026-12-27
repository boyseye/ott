"""Export subtitle recommendations and counts from confirmed video/work records."""

import argparse
import csv
from collections import Counter, defaultdict
from datetime import date
import json
from pathlib import Path
import re
from urllib.parse import urlsplit

from record_archive import ROOT, norm

SOURCES = {
    **json.loads((ROOT / "scripts/channels.json").read_text(encoding="utf-8")),
    "출발! 비디오 여행": "UC5biYYSX5sh4QR98ekCd8KA",
    "SBS · 영화는 수다다": "UCb-jCr2tAZT3aj-RqfEF7MA",
}

FIELDS = ["게시일", "채널ID", "채널", "작품", "OTT", "영상URL", "추천근거", "시청처근거", "시청처확인일"]


def export(evidence, cache, output, start, end, partial=False):
    labels = {channel_id: name for name, channel_id in SOURCES.items()}
    available = {norm(name): value for name, value in cache.items()}
    items = {}
    for entry in evidence:
        day = date.fromisoformat(entry["date"])
        title = " ".join(entry["title"].split())
        video = entry["video"]
        channel = entry["channelId"]
        year = int(entry["year"])
        if not start <= day <= end or not title or not re.fullmatch(r"[\w-]{11}", video):
            raise ValueError(f"Invalid recommendation record for {video}")
        if entry["source"] != labels[channel]:
            raise ValueError(f"Invalid recommendation source for {video}")
        items.setdefault((video, year, norm(title)), entry | {"title": title})

    counts = defaultdict(set)
    totals = Counter()
    for (video, year, key), entry in items.items():
        counts[entry["channelId"]].add(video)
        totals[(year, key)] += 1

    ordered = sorted(items.items(), key=lambda pair: (pair[1]["date"], pair[0]), reverse=True)
    grouped = defaultdict(set)
    names = {}
    release_years = defaultdict(set)
    for (_, year, key), entry in ordered:
        names.setdefault((year, key), entry["title"])
        grouped[(year, key)].add(entry["source"])
        release_years[key].add(year)
    output.mkdir(parents=True, exist_ok=True)
    with (output / "subtitle-recommendations.txt").open("w", encoding="utf-8", newline="") as file:
        file.write(f"# 검색기간\t{start}\t{end}\n")
        if partial:
            file.write("# 수집상태\t중간 집계\n")
        for label, channel in SOURCES.items():
            file.write(f"# 채널\t{channel}\t{label}\t{len(counts[channel])}\n")
        writer = csv.writer(file, delimiter="\t", lineterminator="\n")
        writer.writerow(FIELDS)
        for (video, year, key), entry in ordered:
            title = names[(year, key)]
            services, source_url, checked = available.get(key, ([], "", ""))
            if len(release_years[key]) > 1:
                title += f" ({year})"
                services, source_url, checked = [], "", ""
            parsed_url = urlsplit(source_url)
            if parsed_url.scheme != "https" or parsed_url.hostname not in {
                "www.justwatch.com", "www.netflix.com", "www.coupangplay.com",
            }:
                source_url = checked = ""
                services = []
            second = entry.get("seconds")
            reason = "한국어 자막에서 추천 발언 확인"
            if type(second) is int and second >= 0:
                reason += f" ({second // 60}:{second % 60:02d})"
            url = "https://www.youtube.com/watch?v=" + video
            writer.writerow([entry["date"], entry["channelId"], entry["source"], title,
                             "|".join(services) or "시청처 미확인", url, reason, source_url, checked or "-"])

    with (output / "subtitle-totals.txt").open("w", encoding="utf-8", newline="") as file:
        writer = csv.writer(file, delimiter="\t", lineterminator="\n")
        for key in sorted(totals, key=lambda k: (-totals[k], -k[0], names[k])):
            writer.writerow([key[0], names[key], totals[key], ", ".join(sorted(grouped[key]))])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("evidence", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--cache", type=Path, required=True)
    parser.add_argument("--start", type=date.fromisoformat, required=True)
    parser.add_argument("--end", type=date.fromisoformat, required=True)
    parser.add_argument("--partial", action="store_true")
    args = parser.parse_args()
    cache = json.loads(args.cache.read_text(encoding="utf-8"))
    with args.evidence.open(encoding="utf-8") as file:
        export((json.loads(line) for line in file), cache, args.output, args.start, args.end, args.partial)


if __name__ == "__main__":
    main()
