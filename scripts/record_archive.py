"""Build the downloadable UTF-8 registry from reviewed channel recommendations."""
import csv
from datetime import date, datetime, timedelta, timezone
import json
from pathlib import Path
import re
import unicodedata
from urllib.parse import quote, urlsplit
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
KST = timezone(timedelta(hours=9))
FIELDS = ['게시일','채널ID','채널','작품','OTT','영상URL','추천근거','시청처근거','시청처확인일']
SERVICES = {'Netflix':'넷플릭스','Netflix Standard with Ads':'넷플릭스','Disney Plus':'디즈니+',
            'TVING':'티빙','Coupang Play':'쿠팡플레이','wavve':'웨이브','Watcha':'왓챠',
            'Apple TV':'Apple TV','Apple TV Plus':'Apple TV','Amazon Prime Video':'프라임 비디오'}
WATCH_DESTINATIONS = {
    '넷플릭스': {'www.netflix.com': ('/title/', '/kr/title/')},
    '디즈니+': {'www.disneyplus.com': ('/browse/entity-', '/ko-kr/browse/entity-')},
    '티빙': {'www.tving.com': ('/contents/',)},
    '쿠팡플레이': {'www.coupangplay.com': ('/content/',)},
    '웨이브': {'www.wavve.com': ('/player/movie', '/player/vod')},
    '왓챠': {'watcha.com': ('/contents/',)},
    'Apple TV': {'tv.apple.com': ('/kr/movie/', '/kr/show/')},
    '프라임 비디오': {'app.primevideo.com': ('/detail',)},
}
WATCH_TYPES = {'FLATRATE', 'ADS', 'FREE'}


def watch_service(url):
    parsed = urlsplit(url)
    if parsed.scheme != 'https' or parsed.netloc != parsed.hostname:
        return None
    for service, hosts in WATCH_DESTINATIONS.items():
        if parsed.path.startswith(hosts.get(parsed.hostname, ())):
            return service
    return None


def is_watch_guide(url):
    return url.startswith('https://www.justwatch.com/kr/')


def offer_links(offers, subscription_services):
    links = {}
    for offer in offers:
        service = SERVICES.get(offer['package']['clearName'])
        url = offer.get('standardWebURL') or ''
        if not service or watch_service(url) != service:
            continue
        kind = offer['monetizationType']
        if kind in WATCH_TYPES:
            links.setdefault(service, url)
        elif kind in {'BUY', 'RENT'} and service not in subscription_services:
            links.setdefault(service + ' 구매·대여', url)
    return links


def norm(value):
    return ''.join(c.lower() for c in unicodedata.normalize('NFKC',value) if c.isalnum())

def korean_day(stamp):
    return datetime.fromisoformat(stamp.replace('Z','+00:00')).astimezone(KST).date()

def availability(title):
    fields = 'content(country:KR,language:ko){title originalReleaseYear fullPath} offers(country:KR,platform:WEB){monetizationType standardWebURL package{clearName}}'
    query = 'query($title:String!){popularTitles(country:KR,filter:{searchQuery:$title},first:12){edges{node{... on Movie{'+fields+'} ... on Show{'+fields+'}}}}}'
    data=json.dumps({'query':query,'variables':{'title':title}}).encode()
    req=Request('https://apis.justwatch.com/graphql',data,{'Content-Type':'application/json','User-Agent':'OTT-Recommendations/1.0'})
    with urlopen(req,timeout=15) as resp:
        edges=json.load(resp)['data']['popularTitles']['edges']
    hits={n['content']['fullPath']:n for e in edges if (n:=e['node']).get('content') and norm(n['content']['title'])==norm(title)}
    if len(hits)!=1:
        return [],''
    path,node=next(iter(hits.items()))
    offers = node['offers']
    subscriptions = {SERVICES[o['package']['clearName']] for o in offers
                     if o['monetizationType'] in WATCH_TYPES and o['package']['clearName'] in SERVICES}
    links = offer_links(offers, subscriptions)
    guide = 'https://www.justwatch.com' + quote(path, safe='/')
    return sorted(subscriptions | links.keys()), '|'.join([guide, *sorted(set(links.values()))])

def save(path, channels, rows, counts, today):
    rows=sorted(set(rows),key=lambda r:(r[0],r[1],r[5],r[3]),reverse=True)
    start=today.replace(year=today.year-20,day=min(today.day,28) if today.month==2 and today.day==29 else today.day)+timedelta(days=1)
    with path.open('w',encoding='utf-8',newline='') as f:
        f.write('# 상영표 | 유튜브 영화·OTT 추천 기록 (UTF-8 TSV)\n')
        f.write(f'# 검색기간\t{start}\t{today}\n')
        f.write('# 날짜는 한국시간 게시일. 명시적 추천·긍정 평가를 확인한 영상과 작품의 조합당 한 행. 플랫폼은 확인일의 한국 구독·광고형 시청처. 미확인은 제공 여부 미판정.\n')
        f.write('# 공개 영상의 제목·설명 위주로 확인한 표본. 누락된 영상·비공개·삭제 영상·영상 안에서만 언급한 작품이 있을 수 있음.\n')
        for name,cid in channels.items():
            f.write(f'# 채널\t{cid}\t{name}\t{counts.get(cid,0)}\n')
        writer=csv.writer(f,delimiter='\t',quoting=csv.QUOTE_NONE,quotechar=None,lineterminator='\n')
        writer.writerow(FIELDS)
        for row in rows:
            if start.isoformat()<=row[0]<=today.isoformat():
                writer.writerow([' '.join(str(v).split()) for v in row])

if __name__=='__main__':
    import argparse
    parser=argparse.ArgumentParser(description='Rebuild the TXT from reviewed video IDs and public metadata.')
    parser.add_argument('metadata',type=Path,help='Directory of VIDEO_ID.json records (videoId, channelId, date, title, shortDescription)')
    parser.add_argument('reviewed',type=Path,help='UTF-8 TSV: video ID, work title, evidence')
    parser.add_argument('output',type=Path)
    parser.add_argument('--cache',type=Path,required=True)
    parser.add_argument('--counts',type=Path,required=True,help='JSON of inventoried public upload counts per channel ID')
    args=parser.parse_args()
    channels=json.loads((ROOT/'scripts/channels.json').read_text())
    names={cid:name for name,cid in channels.items()}
    cache=json.loads(args.cache.read_text()) if args.cache.exists() else {}
    today=datetime.now(KST).date()
    rows=[]
    for vid,title,evidence in csv.reader(args.reviewed.read_text().splitlines(),delimiter='\t',quoting=csv.QUOTE_NONE):
        d=json.loads((args.metadata/(vid+'.json')).read_text())
        cid=d['channelId']
        if cid not in names or vid!=d['videoId'] or not re.fullmatch(r'[\w-]{11}',vid):raise ValueError(vid)
        if cid=='UCMYhq9OyGI5UEz_NTAoHY7A' and not re.search(r'시네[마미]\s*지옥', d['title']+' '+d['shortDescription']):raise ValueError('Not Cinema Hell: '+vid)
        if title not in cache:
            services,link=availability(title)
            cache[title]=[services,link,today.isoformat()]
            args.cache.write_text(json.dumps(cache,ensure_ascii=False))
        services,link,checked=cache[title]
        rows.append((str(korean_day(d['date'])),cid,names[cid],title,'|'.join(services) or '시청처 미확인','https://www.youtube.com/watch?v='+vid,evidence,link,checked))
    save(args.output,channels,rows,json.loads(args.counts.read_text()),today)
