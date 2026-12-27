"""Refresh verified recommendations in the same TXT served by nginx."""
from datetime import datetime
import json
import logging
import os
from pathlib import Path
import re
import time
from urllib.error import HTTPError
from urllib.request import Request, urlopen
import xml.etree.ElementTree as ET

from record_archive import FIELDS, KST, availability, korean_day, save
from video_sources import embedded

APP = Path(__file__).resolve().parent
SEED = APP / 'recommendations.txt'
TARGET = Path(os.environ.get('REGISTRY_PATH', '/data/recommendations.txt'))
CINEMA = 'UCMYhq9OyGI5UEz_NTAoHY7A'
CUE = re.compile(r'강력\s*추천|강추|추천작|추천드립|추천합니|꼭\s*봐야|인생\s*(?:영화|드라마)|최고의\s*(?:영화|드라마|시리즈)|압도적인 걸작')
BLOCK = re.compile(r'걸작선|비추천|추천하지|혹평|최악|망작|보다 나은|보기 전|보기전|이후|신작 예고|예고편|추천 영상|웹툰|도서|공략')
WORK = re.compile(r'[《≪〈]([^》≫〉]{1,55})[》≫〉]')
SQUARE_WORK = re.compile(r'\[([^\[\]\n]{1,55})\]')
POSITIVE_REVIEW = re.compile(r'파고들수록\s*(?:더\s*)?재(?:밌는|미있는)\s*\[[^\[\]\n]{1,55}\]\s*심층\s*리뷰[.!]?')


def positive_headline(headline):
    return not BLOCK.search(headline) and (CUE.search(headline) or POSITIVE_REVIEW.fullmatch(headline))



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
    if not positive_headline(headline):
        return []
    # For automatic votes, require an explicitly endorsed named title in the headline.
    # Roundups and ambiguous descriptions stay in the TXT review queue.
    works = set(WORK.findall(headline) + SQUARE_WORK.findall(headline))
    if len(works) != 1:
        return []
    work = works.pop().strip()
    if re.search(r'추천|리뷰|몰아보기|예고|보다|정주행|\d+화|넷플릭스|디즈니플러스|티빙|쿠팡플레이', work):
        return []
    return [work]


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


def refresh():
    channels=json.loads((APP/'channels.json').read_text())
    names={cid:name for name,cid in channels.items()}
    seed,counts,pending=load(SEED)
    rows={}
    if TARGET.exists():
        rows,_,old_pending=load(TARGET)
        pending.update(old_pending)
    rows.update(seed)
    today=datetime.now(KST).date()
    known={url for url,_ in rows}
    for url in known:
        pending.pop(url,None)
    state_path=TARGET.with_suffix('.state')
    tried=json.loads(state_path.read_text()) if state_path.exists() else {}
    def consider(details):
        url='https://www.youtube.com/watch?v='+details['videoId']
        if url in known:
            return
        cid=details['channelId']
        date=str(korean_day(details['date']))
        if positive_headline(details['title']):
            if cid!=CINEMA or re.search(r'시네[마미]\s*지옥',details['title']+' '+details.get('shortDescription','')):
                pending[url]=(cid,' '.join(details['title'].split()))
        for title in extract(details):
            services,guide=availability(title)
            # A known exact match is required for unattended title extraction.
            if not guide:
                continue
            rows[url,title]=(date,cid,names[cid],title,'|'.join(services) or '시청처 미확인',url,
                             details['title'],guide,today.isoformat())
            pending.pop(url,None)
            known.add(url)
    limited=False
    for cid in names:
        try:
            for details in feed(cid):
                consider(details)
        except HTTPError as e:
            if e.code==429:
                limited=True
                break
            logging.warning('Channel %s: %s',cid,e)
        except (OSError, ValueError, KeyError, ET.ParseError) as e:
            logging.warning('Channel %s: %s',cid,e)
    # Use publication metadata only. Respect service throttling; resume on a later pass.
    if not limited:
        for url in sorted(pending,key=lambda u:tried.get(u,''))[:32]:
            if tried.get(url)==today.isoformat():
                continue
            try:
                details=watch(url,pending[url][0])
                if details:
                    consider(details)
                tried[url]=today.isoformat()
            except HTTPError as e:
                if e.code==429:break
                tried[url]=today.isoformat()
            except (ValueError,KeyError,OSError) as e:
                logging.warning('Metadata %s: %s',url,e)
                tried[url]=today.isoformat()
    TARGET.parent.mkdir(exist_ok=True,parents=True)
    temp=TARGET.with_suffix('.tmp')
    save(temp,channels,rows.values(),counts,today)
    with temp.open('a') as f:
        f.write('# 확인대기 영상은 집계에서 제외.\n')
        for url,(cid,title) in pending.items():
            print('# 확인대기',cid,url,' '.join(title.split()),sep='\t',file=f)
    temp.replace(TARGET)
    tmp_state=state_path.with_suffix('.state.tmp')
    tmp_state.write_text(json.dumps({u:d for u,d in tried.items() if u in pending}))
    tmp_state.replace(state_path)


if __name__=='__main__':
    while True:
        try:
            refresh()
        except Exception:
            logging.exception('Registry refresh failed')
        time.sleep(6*3600)
