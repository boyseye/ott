"""Find unregistered works mentioned near explicit viewing recommendations."""
import argparse
import bisect
import csv
from datetime import date
import json
from pathlib import Path
import re
import sys

from record_archive import ROOT, korean_day, norm
from refresh_registry import CINEMA, load

ENDORSEMENT = re.compile(
    r'(?:꼭|반드시)\s*(?:한\s*번\s*)?(?:보시길|보시기를|보세요|봐\s*주세요|보는\s*걸)'
    r'|보시(?:길|기를)\s*(?:권|추천)|(?:적극|강력)\s*추천'
    r'|추천\s*(?:해\s*)?(?:드립니다|드립니|합니다|드리고\s*싶|하고\s*싶)'
    r'|(?:한\s*번|한번)쯤\s*(?:꼭\s*)?(?:보셔도|보시면)'
)
EXCLUDED = re.compile(r'구독|좋아요|제\s*영상|다음\s*영상|추천\s*안|추천하지|보지\s*마|광고')


def collect(captions, metadata, catalog, start, end):
    channel_names = {cid: name for name, cid in json.loads(
        (ROOT / 'scripts/channels.json').read_text(encoding='utf-8')).items()}
    known = set()
    for path in (ROOT / 'site').glob('*recommendations.txt'):
        rows, _, _ = load(path)
        known.update((url, norm(title)) for url, title in rows)
    by_key = {}
    for work in catalog.values():
        title = work['title']
        key = norm(title)
        if len(key) >= 4:
            by_key.setdefault(key, set()).add(title)
    keys = {key: next(iter(names)) for key, names in by_key.items() if len(names) == 1}
    pattern = re.compile('|'.join(map(re.escape, sorted(keys, key=len, reverse=True))))
    results = []
    scanned = 0
    for path in sorted(captions.glob('*.json')):
        video = path.stem
        meta_file = metadata / path.name
        if not meta_file.exists() or not re.fullmatch(r'[\w-]{11}', video):
            continue
        details = json.loads(meta_file.read_text(encoding='utf-8'))
        channel_id = details.get('channelId')
        if channel_id not in channel_names or not details.get('date'):
            continue
        headline = details.get('title', '')
        if channel_id == CINEMA and not re.search(r'시네[마미]\s*지옥', headline + ' ' + details.get('shortDescription', '')):
            continue
        day = korean_day(details['date'])
        if not start <= day <= end:
            continue
        captions_rows = json.loads(path.read_text(encoding='utf-8'))
        if not captions_rows:
            continue
        scanned += 1
        times = [time for time, _ in captions_rows]
        url = 'https://www.youtube.com/watch?v=' + video
        seen = set()
        for index, (time, line) in enumerate(captions_rows):
            previous = captions_rows[index-1][1] if index and time - times[index-1] <= 5 else ''
            current = previous + ' ' + line
            if not ENDORSEMENT.search(current) or EXCLUDED.search(current):
                continue
            first = bisect.bisect_left(times, time - 8)
            last = bisect.bisect_right(times, time + 3)
            context = ' '.join(text for _, text in captions_rows[first:last])
            matches = set(pattern.findall(norm(context)))
            for key in matches - seen:
                if (url, key) not in known:
                    results.append((day, channel_names[channel_id], keys[key], url, int(time),
                                    headline, context))
                seen.add(key)
    return scanned, sorted(results, reverse=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--captions', type=Path, required=True)
    parser.add_argument('--metadata', type=Path, required=True)
    parser.add_argument('--catalog', type=Path, required=True)
    parser.add_argument('--start', type=date.fromisoformat, required=True)
    parser.add_argument('--end', type=date.fromisoformat, required=True)
    args = parser.parse_args()
    catalog = json.loads(args.catalog.read_text(encoding='utf-8'))
    count, rows = collect(args.captions, args.metadata, catalog, args.start, args.end)
    writer = csv.writer(sys.stdout, delimiter='\t', lineterminator='\n')
    writer.writerow(['게시일', '채널', '작품 후보', '영상 URL', '초', '제목', '검토 구간 자막'])
    writer.writerows(rows)
    print(f'{count}개 영상 자막 대조 · {len(rows)}개 검토 후보', file=sys.stderr)


if __name__ == '__main__':
    main()
