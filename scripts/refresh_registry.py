"""Refresh verified recommendations in the same TXT served by nginx."""
from collections import defaultdict
from datetime import datetime
from itertools import islice, zip_longest
import json
import logging
import os
from pathlib import Path
import re
import time
from urllib.error import HTTPError
from urllib.request import Request, urlopen
import xml.etree.ElementTree as ET

from record_archive import FIELDS, KST, availability, korean_day, norm, save
from video_sources import embedded

APP = Path(__file__).resolve().parent
SEED = APP / 'recommendations.txt'
PUBLIC_INDEX = APP / 'public-videos.txt'
TARGET = Path(os.environ.get('REGISTRY_PATH', '/data/recommendations.txt'))
CINEMA = 'UCMYhq9OyGI5UEz_NTAoHY7A'
CUE = re.compile(
    r'강력\s*추천|강추|추천작|추천드립|추천합니|꼭\s*봐야|무조건["”’]?\s*봐야|인생\s*(?:영화|드라마)'
    r'|최고의\s*(?:영화|드라마|시리즈|수작)|올해\s*최고의?\s*(?:SF\s*영화|영화|드라마|시리즈|작)'
    r'|압도적인 걸작|놓치기엔.{0,12}아깝|(?:역대급|절대|진짜|마지막)\s*(?:명작|수작)'
    r'|이동진.{0,12}별점\s*["“]?\s*(?:4(?:\.[05])?|5)점'
    r'|명작(?=\s*(?:영화|산악 멜로|누아르|[\[.!?]|$))'
)
BLOCK = re.compile(r'걸작선|비추천|추천하지|혹평|최악|망작|폭망|보다 나은|보기 전|보기전|뜨기 전|개봉 전|이후|신작 예고|예고편|추천 영상|도서|소설\s*제목|캠페인|공략')
WORK = re.compile(r'[《≪〈]([^》≫〉]{1,55})[》≫〉]')
SQUARE_WORK = re.compile(r'\[([^\[\]\n]{1,55})\]')
POSITIVE_REVIEW = re.compile(r'파고들수록\s*(?:더\s*)?재(?:밌는|미있는)\s*\[[^\[\]\n]{1,55}\]\s*심층\s*리뷰[.!]?')
REVIEW_TITLE = re.compile(r'^\[[^\[\]\n]{0,20}(?:리뷰|감상평)[^\[\]\n]{0,10}\]\s+(.{2,55}?)\s+[-–—]\s+')
REVIEW_VERDICT = re.compile(
    r'^\s*(?:\d+:)?\d{1,2}:\d{2}\s+(?:총평|최종\s*평가)\s*[:：]\s*'
    r'(?:명작은\s*명작(?:이다|이네요)|(?:정말|진짜)\s*(?:좋은\s*영화|명작)|(?:강력|적극)\s*추천)'
    r'(?:[.!\s]*$)', re.M
)
TITLE_LABEL = re.compile(r'^\s*(?:영화\s*)?제목\s*[:：]\s*([^\n]{1,110})', re.M)
DESCRIPTION_CREDIT = re.compile(
    r'^\s*(?:🎬\s*)?(?:오늘\s*전해\s*드린\s*작품은|오늘의\s*영화\s*리뷰[,，]?)'
    r'[^\n《\[]{0,36}[《\[]([^》\]\n]{1,55})[》\]]', re.M
)
GENERIC_TITLE = re.compile(
    r'추천|리뷰|몰아보기|예고|보다|정주행|결말\s*포함|스포\s*주의|\d+화|'
    r'넷플릭스|디즈니플러스|티빙|쿠팡플레이|^#|평점\s*\d|^(?:광고|쇼츠|다시보기|재업|자막|영화|드라마|(?:압도적\s*|인생\s*)?명작)$'
)


def positive_headline(headline):
    return not BLOCK.search(headline) and bool(CUE.search(headline) or POSITIVE_REVIEW.fullmatch(headline))


def candidate_headline(headline):
    return positive_headline(headline) or bool(REVIEW_TITLE.match(headline))


def described_works(description):
    works = set(DESCRIPTION_CREDIT.findall(description[:1800]))
    for credit in TITLE_LABEL.findall(description[:1800]):
        title = re.split(r'\s+/\s+|\s{2,}|\s*,\s*(?:19|20)\d{2}(?:년|\b)|\s*\((?:19|20)\d{2}(?:년)?\)', credit, maxsplit=1)[0]
        works.add(title.strip(' 《》≪≫〈〉[]'))
    return {title.strip() for title in works if title.strip() and not GENERIC_TITLE.search(title)}


def load(path):
    rows, counts, pending = {}, {}, {}
    for line in path.read_text().splitlines():
        fields = line.split('\t')
        if fields[0] == '# 채널':
            counts[fields[1]] = int(fields[3])
        elif fields[0] == '# 확인대기':
            pending[fields[2]] = (fields[1],fields[3])
        elif fields[0] and fields[0][0].isdigit() and len(fields) == len(FIELDS):
            rows[(fields[5], fields[3])] = tuple(fields)
    return rows, counts, pending


def fetch(url):
    with urlopen(Request(url, headers={'User-Agent':'OTT-Recommendations/1.0'}), timeout=15) as resp:
        return resp.read(5_000_000)


def extract(details):
    headline = details['title']
    description = details.get('shortDescription','')
    if details['channelId'] == CINEMA and not re.search(r'시네[마미]\s*지옥', headline + ' ' + description):
        return []
    review = REVIEW_TITLE.match(headline)
    endorsed_review = review and REVIEW_VERDICT.search(description[:2500]) and not BLOCK.search(headline)
    if not (positive_headline(headline) or endorsed_review) or re.search(r'배우들이 꼽은|인생\s*영화까지', headline):
        return []
    headline_works = {title.strip() for title in WORK.findall(headline) + SQUARE_WORK.findall(headline)}
    if endorsed_review:
        headline_works.add(review.group(1).strip())
    headline_works = {title for title in headline_works if title and not GENERIC_TITLE.search(title)}
    credited = described_works(description)
    if '웹툰' in headline and not credited:
        return []
    if len(credited) > 1 or len(headline_works) > 1:
        return []
    if credited and headline_works and {norm(t) for t in credited} != {norm(t) for t in headline_works}:
        return []
    return sorted(credited or headline_works)



def feed(cid):
    root = ET.fromstring(fetch('https://www.youtube.com/feeds/videos.xml?channel_id=' + cid))
    for item in root.findall('{*}entry'):
        if item.findtext('{*}channelId') == cid:
            yield dict(videoId=item.findtext('{*}videoId'),channelId=cid,title=item.findtext('{*}title',''),
                       shortDescription=item.findtext('.//{*}description',''),date=item.findtext('{*}published'))


def watch(url,cid):
    vid=url.split('=')[-1]
    player=embedded(fetch(url).decode(),'ytInitialPlayerResponse')
    d=player.get('videoDetails',{})
    date=player.get('microformat',{}).get('playerMicroformatRenderer',{}).get('publishDate')
    if d.get('videoId')==vid and d.get('channelId')==cid and date:
        return dict(d,date=date)


def indexed_candidates(path, channel_ids, known_urls):
    if not path.exists():
        return
    with path.open(encoding='utf-8') as index:
        for line in index:
            fields = line.rstrip('\n').split('\t')
            if len(fields) != 6:
                continue
            channel_id, _, _, url, title, _ = fields
            if (channel_id in channel_ids and url not in known_urls
                    and re.fullmatch(r'https://www\.youtube\.com/watch\?v=[\w-]{11}', url)
                    and candidate_headline(title)):
                yield url, (channel_id, title)


def rotate_channels(channel_ids, cursor):
    offset = cursor % len(channel_ids)
    return channel_ids[offset:] + channel_ids[:offset]


def review_order(pending, tried, day, channel_ids):
    by_channel = defaultdict(list)
    for url, (channel_id, _) in pending.items():
        if tried.get(url) != day:
            by_channel[channel_id].append(url)
    queues = [sorted(by_channel[channel_id], key=lambda url: tried.get(url, '')) for channel_id in channel_ids]
    return (url for turn in zip_longest(*queues) for url in turn if url is not None)


def publish(channels, rows, counts, pending, today, last_feed):
    TARGET.parent.mkdir(exist_ok=True,parents=True)
    temp=TARGET.with_suffix('.tmp')
    save(temp,channels,rows.values(),counts,today)
    with temp.open('a') as f:
        for channel_id, day in sorted(last_feed.items()):
            print('# 피드확인', channel_id, day, sep='\t', file=f)
        f.write('# 확인대기 영상은 집계에서 제외.\n')
        for url,(cid,title) in pending.items():
            print('# 확인대기',cid,url,' '.join(title.split()),sep='\t',file=f)
    temp.replace(TARGET)


def refresh():
    channels=json.loads((APP/'channels.json').read_text())
    names={cid:name for name,cid in channels.items()}
    seed,counts,pending=load(SEED)
    rows={}
    if TARGET.exists():
        rows,_,old_pending=load(TARGET)
        pending.update(old_pending)
    today=datetime.now(KST).date()
    seed_changed = not TARGET.exists() or any(rows.get(key) != row for key, row in seed.items())
    rows.update(seed)
    known = {(url, norm(title)) for url, title in rows}
    known_urls = {url for url, _ in known}
    for url, info in indexed_candidates(PUBLIC_INDEX, names, known_urls):
        pending.setdefault(url, info)
    state_path = TARGET.with_suffix('.state')
    state = json.loads(state_path.read_text()) if state_path.exists() else {}
    tried = state.get('reviews', state)
    last_feed = state.get('last_feed', {})
    next_feed = state.get('next_feed', 0)
    next_review = state.get('next_review', 0)
    channel_ids = list(names)
    if seed_changed:
        # Publish reviewed changes before the external fetches, which can take several minutes.
        publish(channels, rows, counts, pending, today, last_feed)
    availability_limited = False

    def consider(details):
        nonlocal availability_limited
        url='https://www.youtube.com/watch?v='+details['videoId']
        cid=details['channelId']
        date=str(korean_day(details['date']))
        if candidate_headline(details['title']):
            if cid!=CINEMA or re.search(r'시네[마미]\s*지옥',details['title']+' '+details.get('shortDescription','')):
                pending[url]=(cid,' '.join(details['title'].split()))
        for title in extract(details):
            key = (url, norm(title))
            if key in known:
                pending.pop(url, None)
                continue
            services, guide = [], ''
            if not availability_limited:
                try:
                    services, guide = availability(title)
                except HTTPError as error:
                    if error.code == 429:
                        availability_limited = True
                    logging.warning('Availability for %s: %s', title, error)
                except (OSError, ValueError, KeyError) as error:
                    logging.warning('Availability for %s: %s', title, error)
            # A publisher's explicit work credit can establish identity before OTT availability.
            if not guide and title not in described_works(details.get('shortDescription', '')):
                continue
            rows[url,title]=(date,cid,names[cid],title,'|'.join(services) or '시청처 미확인',url,
                             details['title'],guide,today.isoformat())
            pending.pop(url,None)
            known.add(key)
    limited = False
    checked_feeds = 0
    for position, cid in enumerate(rotate_channels(channel_ids, next_feed)):
        try:
            for details in feed(cid):
                consider(details)
            last_feed[cid] = today.isoformat()
            checked_feeds += 1
        except HTTPError as error:
            if error.code == 429:
                limited = True
                next_feed = (next_feed + position + 1) % len(channel_ids)
                logging.warning('Channel feed rate limited at %s; resuming at %s next pass',
                                cid, channel_ids[next_feed])
                break
            logging.warning('Channel %s: %s', cid, error)
        except (OSError, ValueError, KeyError, ET.ParseError) as error:
            logging.warning('Channel %s: %s', cid, error)
    if not limited:
        next_feed = (next_feed + 1) % len(channel_ids)
        review_channels = rotate_channels(channel_ids, next_review)
        next_review = (next_review + 1) % len(channel_ids)
        ready = review_order(pending, tried, today.isoformat(), review_channels)
        for url in islice(ready, 32):
            try:
                details = watch(url, pending[url][0])
                if details:
                    consider(details)
                tried[url] = today.isoformat()
            except HTTPError as error:
                if error.code == 429:
                    logging.warning('Review rate limited at %s; resuming next pass', url)
                    break
                tried[url] = today.isoformat()
            except (ValueError, KeyError, OSError) as error:
                logging.warning('Metadata %s: %s', url, error)
                tried[url] = today.isoformat()
    logging.info('Feeds checked: %s/%s; review candidates pending: %s', checked_feeds, len(channel_ids), len(pending))
    publish(channels, rows, counts, pending, today, last_feed)
    tmp_state=state_path.with_suffix('.state.tmp')
    tmp_state.write_text(json.dumps({
        'reviews': {url: day for url, day in tried.items() if url in pending},
        'last_feed': last_feed,
        'next_feed': next_feed,
        'next_review': next_review,
    }))
    tmp_state.replace(state_path)


if __name__=='__main__':
    logging.basicConfig(level=logging.INFO, format='%(asctime)s %(levelname)s %(message)s')
    while True:
        try:
            refresh()
        except Exception:
            logging.exception('Registry refresh failed')
        time.sleep(6*3600)
