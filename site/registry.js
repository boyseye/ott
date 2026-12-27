const watchServices = [
  [/^https:\/\/www\.netflix\.com\/(?:kr\/)?title\/\d+(?:[?#]|$)/, '넷플릭스'],
  [/^https:\/\/www\.disneyplus\.com\/(?:ko-kr\/)?browse\/entity-[\da-f-]+(?:[?#]|$)/i, '디즈니+'],
  [/^https:\/\/www\.tving\.com\/contents\/[\w-]+(?:[?#]|$)/, '티빙'],
  [/^https:\/\/www\.coupangplay\.com\/content\/[\w-]+(?:[?#]|$)/, '쿠팡플레이'],
  [/^https:\/\/www\.wavve\.com\/player\/(?:movie|vod)\?(?:movieid|contentid)=[\w.-]+(?:[&#]|$)/, '웨이브'],
  [/^https:\/\/watcha\.com\/contents\/[\w-]+(?:[?#]|$)/, '왓챠'],
  [/^https:\/\/(?:app\.primevideo\.com\/detail\?gti=amzn1\.dv\.gti\.[\w-]+|www\.primevideo\.com\/(?:[^/?#]+\/)*detail\/[\w.-]+)(?:[?&#]|$)/, '프라임 비디오'],
  [/^https:\/\/tv\.apple\.com\/kr\/(?:movie|show)\/[^/?#]+\/umc\.cmc\.[\w-]+(?:[?#]|$)/, 'Apple TV'],
];

function watchService(url) {
  return watchServices.find(([pattern]) => pattern.test(url))?.[1];
}

function isWatchGuide(url) {
  return /^https:\/\/www\.justwatch\.com\/kr\//.test(url);
}

function parseRegistry(text, expectedSources = 31) {
  const channels = new Map();
  const records = [];
  const seen = new Set();
  let period, header;
  let pending = 0;
  let partial = false;
  for (const line of text.split(/\r?\n/)) {
    const fields = line.split('\t');
    if (fields[0] === '# 수집상태') partial = fields[1] === '중간 집계';
    if (fields[0] === '# 확인대기') pending++;
    if (fields[0] === '# 피드확인' && channels.has(fields[1])) channels.get(fields[1]).lastFeed = fields[2];
    if (fields[0] === '# 검색기간') period = fields.slice(1);
    if (fields[0] === '# 채널') channels.set(fields[1], {name: fields[2], listed: Number(fields[3]), videos: new Set()});
    if (line.startsWith('#') || !line) continue;
    if (!header) {
      if (line !== '게시일\t채널ID\t채널\t작품\tOTT\t영상URL\t추천근거\t시청처근거\t시청처확인일') throw Error('TXT 열 형식 오류');
      header = true;
      continue;
    }
    const [date, id, author, title, services, url, evidence, guide, checked] = fields;
    const channel = channels.get(id);
    if (fields.length !== 9 || !channel || author !== channel.name || !title || !evidence ||
        !/^\d{4}-\d\d-\d\d$/.test(date) || !/^https:\/\/www\.youtube\.com\/watch\?v=[\w-]{11}$/.test(url) ||
        (guide && !guide.split('|').every(url => watchService(url) || isWatchGuide(url)))) throw Error('TXT 추천 기록 오류');
    const key = url + '\t' + title;
    if (seen.has(key)) throw Error('TXT 추천 기록 중복');
    seen.add(key);
    channel.videos.add(url);
    const providers = services.split('|');
    for (const provider of providers) {
      records.push({date, author, titles:[title], provider, providers, url, evidence, guide, checked, program:title});
    }
  }
  if (!header || !period || channels.size !== expectedSources) throw Error('TXT 출처 목록 오류');
  return {records, channels, period, pending, partial, total:seen.size};
}

function titleKey(title) {
  return title.normalize('NFKC').toLowerCase().replace(/\s+/g, '');
}

function combineRegistries(base, subtitles) {
  const channels = new Map();
  const unique = new Map();
  for (const registry of [base, subtitles]) {
    for (const [id, channel] of registry.channels) {
      const existing = channels.get(id);
      channels.set(id, {
        ...channel,
        listed: Math.max(existing?.listed ?? 0, channel.listed),
        lastFeed: channel.lastFeed ?? existing?.lastFeed,
        videos: new Set([...(existing?.videos ?? []), ...channel.videos]),
      });
    }
    for (const record of registry.records) {
      const key = record.url + '\t' + titleKey(record.titles[0]);
      const existing = unique.get(key);
      if (!existing) {
        unique.set(key, record);
        continue;
      }
      // Prefer subtitle evidence and keep the most recently checked viewing information.
      const availability = existing.checked > record.checked ? existing : record;
      unique.set(key, {
        ...record,
        provider: availability.provider,
        providers: availability.providers,
        guide: availability.guide,
        checked: availability.checked,
      });
    }
  }
  const period = [base.period[0], subtitles.period[0], base.period[1], subtitles.period[1]].sort();
  return {
    ...base,
    channels,
    records: [...unique.values()],
    period: [period[0], period[period.length - 1]],
    total: unique.size,
    partial: subtitles.partial,
  };
}
