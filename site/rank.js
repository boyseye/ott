function koreaDay(now = new Date()) {
  return new Date(now.getTime() + 9 * 3600000).toISOString().slice(0, 10);
}

function periodStart(today, months) {
  const end = new Date(today);
  const year = end.getUTCFullYear();
  const month = end.getUTCMonth() - months;
  const last = new Date(Date.UTC(year, month + 1, 0)).getUTCDate();
  const day = Math.min(end.getUTCDate(), last);
  return new Date(Date.UTC(year, month, day + 1)).toISOString().slice(0, 10);
}

// Platform-owned editorial feeds also contain trailers, launch notices and highlights.
const officialPublishers = new Set([
  '넷플릭스 코리아', '디즈니+ 코리아', 'Disney Plus Korea 디즈니 플러스 코리아',
  'CJ 뉴스룸', '쿠팡 뉴스룸', '쿠팡플레이 공식 유튜브', '쿠팡플레이 Coupang Play', '웨이브 뉴스룸'
]);

function publicationKey(url) {
  const link = new URL(url);
  if (link.hostname === 'youtu.be') return 'youtube/' + link.pathname.slice(1);
  if (['www.youtube.com','m.youtube.com','youtube.com'].includes(link.hostname) && link.searchParams.has('v'))
    return 'youtube/' + link.searchParams.get('v');
  link.hash = '';
  for (const key of [...link.searchParams.keys()]) {
    if (key.startsWith('utm_')) link.searchParams.delete(key);
  }
  return link.href;
}

function ranked(sources, provider, today, months = 1) {
  const cutoff = periodStart(today, months);
  const titles = new Map();
  const monthlyPublishers = new Map();
  for (const source of sources) {
    if ((provider !== null && source.provider !== provider) || source.date < cutoff || source.date > today) continue;
    if (months > 1 && officialPublishers.has(source.author)) continue;
    for (const title of source.titles) {
      if (!titles.has(title)) titles.set(title, new Map());
      const urls = titles.get(title);
      const key = months === 1 ? source.url : publicationKey(source.url);
      // Count the earliest dated observation of the same work in the same publication.
      if (months === 1 || !urls.has(key) || source.date < urls.get(key).date) urls.set(key, source);
    }
  }
  const items = Array.from(titles, ([title, urls]) => {
    const refs = [...urls.values()].sort((a, b) => b.date.localeCompare(a.date));
    const byMonth = new Map();
    for (const ref of refs) {
      const month = ref.date.slice(0,7);
      if (!byMonth.has(month)) byMonth.set(month, new Set());
      if (!monthlyPublishers.has(month)) monthlyPublishers.set(month, new Set());
      byMonth.get(month).add(ref.author);
      monthlyPublishers.get(month).add(ref.author);
    }
    const count = new Set(refs.map(ref => ref.author)).size;
    return {title, refs, count, activeMonths: byMonth.size, byMonth};
  });
  for (const item of items) {
    item.breakdown = Array.from(item.byMonth, ([month, publishers]) => ({
      month, votes: publishers.size, total: monthlyPublishers.get(month).size
    }));
    item.votes = months === 1 ? item.count : item.breakdown.reduce((sum,m) => sum + m.votes, 0);
    item.score = item.breakdown.reduce((sum,m) => sum + m.votes / (m.total + 2), 0);
  }
  if (months === 1) return items.sort((a,b) => b.count - a.count ||
    b.refs[0].date.localeCompare(a.refs[0].date) || a.title.localeCompare(b.title,'ko'));
  return items.sort((a,b) => Math.round(b.score * 1e9) - Math.round(a.score * 1e9) ||
    b.activeMonths - a.activeMonths || b.count - a.count || a.title.localeCompare(b.title,'ko'));
}

const recommendationBatchSize = 100;

function nextBatch(pool, start) {
  return pool.slice(start, start + recommendationBatchSize);
}
