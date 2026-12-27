"""Match recommendation titles to compact JustWatch poster images."""
import argparse
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import re
from urllib.parse import unquote, urlsplit
from urllib.request import Request, urlopen

from record_archive import ROOT, norm

FIELDS = 'content(country:KR,language:ko){title originalReleaseYear fullPath posterUrl(profile:S166,format:WEBP)}'
VERIFIED_POSTERS = {
    '랜턴스': '/poster/347103107/s166/lanterns.webp',
    '크리스탈 레이크': '/poster/354826679/s166/crystal-lake.webp',
}
POSTER = re.compile(r'/poster/\d+/s166/[\w%.+-]+\.webp')

VERIFIED_PATHS = {
    '라이어니스': '/kr/TV-프로그램/special-ops-lioness',
    '라이어니스 시즌3': '/kr/TV-프로그램/special-ops-lioness',
    '슬로 호시스': '/kr/TV-프로그램/slow-horses',
    '슬로 호시스 시즌6': '/kr/TV-프로그램/slow-horses',
    '위도우스 베이': '/kr/TV-프로그램/widows-bay',
    '위도우스 베이의 저주': '/kr/TV-프로그램/widows-bay',
    '로키': '/kr/TV-프로그램/roki',
    '썬더볼츠*': '/kr/영화/sseondeobolteu',
}


def read_catalog(site):
    titles = defaultdict(set)
    years = defaultdict(set)
    for path in site.glob('*recommendations.txt'):
        for line in path.read_text(encoding='utf-8').splitlines():
            fields = line.split('\t')
            if len(fields) != 9 or not fields[0][:4].isdigit():
                continue
            paths = titles[fields[3]]
            for url in fields[7].split('|'):
                parsed = urlsplit(url)
                if parsed.hostname == 'www.justwatch.com':
                    paths.add(unquote(parsed.path))
    totals = site / 'subtitle-totals.txt'
    if totals.exists():
        for line in totals.read_text(encoding='utf-8').splitlines():
            year, title, *_ = line.split('\t')
            years[title].add(int(year))
    for title in titles.keys() & VERIFIED_PATHS.keys():
        titles[title] = {VERIFIED_PATHS[title]}
    return titles, years


def search_title(title):
    label = re.sub(r'\s*\(\d{4}\)$', '', title)
    season = re.search(r'\s*(?:시즌|Season)\s*\d+$', label, re.I)
    return label if not season else label[:season.start()].rstrip(), bool(season)


def lookup_batch(titles, paths):
    fields = []
    for index, title in enumerate(titles):
        if len(paths[title]) == 1:
            path = json.dumps(next(iter(paths[title])), ensure_ascii=False)
            fields.append(f't{index}:urlV2(fullPath:{path}){{node{{... on MovieOrShow{{{FIELDS}}}}}}}')
        else:
            name = json.dumps(search_title(title)[0], ensure_ascii=False)
            fields.append(f't{index}:popularTitles(country:KR,filter:{{searchQuery:{name}}},first:12)'
                          f'{{edges{{node{{... on MovieOrShow{{{FIELDS}}}}}}}}}')
    query = 'query {' + ' '.join(fields) + '}'
    request = Request('https://apis.justwatch.com/graphql', data=json.dumps({'query': query}).encode(),
                      headers={'Content-Type': 'application/json', 'User-Agent': 'OTT-Recommendations/1.0'})
    with urlopen(request, timeout=20) as response:
        data = json.load(response)
    if data.get('errors'):
        raise RuntimeError(str(data['errors']))
    return data['data']


def select_poster(title, result, paths, years):
    if not result:
        return None
    if 'node' in result:
        nodes = [result['node']]
    else:
        nodes = [edge['node'] for edge in result['edges']]
    label, season = search_title(title)
    allowed_title = norm(label)
    explicit_year = re.search(r'\((\d{4})\)$', title)
    allowed_years = {int(explicit_year.group(1))} if explicit_year else years.get(title, set())
    matches = {}
    for node in nodes:
        content = (node or {}).get('content') or {}
        path = content.get('fullPath', '')
        if path not in paths[title]:
            if norm(content.get('title', '')) != allowed_title:
                continue
            if season and not path.startswith('/kr/TV-프로그램/'):
                continue
            if allowed_years and not season and content.get('originalReleaseYear') not in allowed_years:
                continue
        matches[path] = content
    if len(matches) == 1:
        poster = next(iter(matches.values())).get('posterUrl') or ''
        if POSTER.fullmatch(poster):
            return poster


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--site', type=Path, default=ROOT / 'site')
    args = parser.parse_args()
    paths, years = read_catalog(args.site)
    output = args.site / 'posters.json'
    posters = json.loads(output.read_text(encoding='utf-8')) if output.exists() else {}
    posters.update({title: VERIFIED_POSTERS[title] for title in paths.keys() & VERIFIED_POSTERS.keys()})
    missing = sorted(paths.keys() - posters.keys())
    batches = [missing[i:i+8] for i in range(0, len(missing), 8)]

    def collect(batch):
        try:
            data = lookup_batch(batch, paths)
        except (OSError, ValueError, RuntimeError) as error:
            print(f'Poster lookup deferred for {len(batch)} works: {error}')
            return {}
        found = {}
        for index, title in enumerate(batch):
            poster = select_poster(title, data.get(f't{index}'), paths, years)
            if poster:
                found[title] = poster
        return found

    with ThreadPoolExecutor(max_workers=3) as pool:
        for found in pool.map(collect, batches):
            posters.update(found)
    output.write_text(json.dumps(posters, ensure_ascii=False, indent=2, sort_keys=True)+'\n', encoding='utf-8')
    print(f'{len(paths.keys() & posters.keys())}/{len(paths)} titles matched')


if __name__ == '__main__':
    main()
