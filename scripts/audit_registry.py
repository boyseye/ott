"""List dated publisher metadata that still lacks a corresponding recommendation."""
import argparse
import csv
from datetime import date
import json
from pathlib import Path
import re
import sys

from record_archive import ROOT, korean_day, norm
from refresh_registry import extract, load


def audit(metadata_dirs, start, end):
    channels = {channel_id: name for name, channel_id in json.loads(
        (ROOT / 'scripts/channels.json').read_text(encoding='utf-8')
    ).items()}
    known = set()
    for registry in sorted((ROOT / 'site').glob('*recommendations.txt')):
        rows, _, _ = load(registry)
        known.update((url, norm(title)) for url, title in rows)

    audited = set()
    missing = {}
    for directory in metadata_dirs:
        for path in sorted(directory.glob('*.json')):
            details = json.loads(path.read_text(encoding='utf-8'))
            channel_id = details.get('channelId')
            video_id = details.get('videoId') or path.stem
            stamp = details.get('date')
            if not (channel_id in channels and stamp and details.get('title')
                    and re.fullmatch(r'[\w-]{11}', video_id)):
                continue
            day = korean_day(stamp)
            if not start <= day <= end or video_id in audited:
                continue
            audited.add(video_id)
            url = 'https://www.youtube.com/watch?v=' + video_id
            for title in extract(details):
                key = url, norm(title)
                if key not in known:
                    missing[key] = (day, channels[channel_id], title, url,
                                    ' '.join(details['title'].split()))
    return len(audited), sorted(missing.values(), reverse=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('metadata', type=Path, nargs='+')
    parser.add_argument('--start', required=True, type=date.fromisoformat)
    parser.add_argument('--end', required=True, type=date.fromisoformat)
    args = parser.parse_args()
    if args.start > args.end:
        parser.error('--start must be on or before --end')
    checked, candidates = audit(args.metadata, args.start, args.end)
    writer = csv.writer(sys.stdout, delimiter='\t', lineterminator='\n')
    writer.writerow(['영상 게시일', '채널', '작품 후보', '영상 URL', '영상 제목'])
    writer.writerows(candidates)
    print(f'{checked}개 영상 확인 · {len(candidates)}개 검토 후보', file=sys.stderr)


if __name__ == '__main__':
    main()
