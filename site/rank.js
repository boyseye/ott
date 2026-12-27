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

function ranked(sources, provider, today, months = 1) {
  const cutoff = periodStart(today, months);
  const titles = new Map();
  for (const source of sources) {
    if (source.provider !== provider || source.date < cutoff || source.date > today) continue;
    for (const title of source.titles) {
      if (!titles.has(title)) titles.set(title, new Map());
      titles.get(title).set(source.url, source);
    }
  }
  return Array.from(titles, ([title, urls]) => {
    const refs = [...urls.values()].sort((a, b) => b.date.localeCompare(a.date));
    const count = new Set(refs.map(ref => ref.author)).size;
    const activeMonths = new Set(refs.map(ref => ref.date.slice(0,7))).size;
    const votes = months === 1 ? count : new Set(refs.map(ref => ref.date.slice(0,7) + '/' + ref.author)).size;
    return {title, refs, count, activeMonths, votes};
  }).sort((a,b) => b.votes - a.votes || (months > 1 && b.activeMonths - a.activeMonths) || b.count - a.count || b.refs[0].date.localeCompare(a.refs[0].date)
    || a.title.localeCompare(b.title, 'ko'));
}

function nextBatch(pool, start) {
  if (pool.length <= 10) return pool;
  return Array.from({length: Math.min(10, pool.length - 10)}, (_, i) => pool[(start + i) % pool.length]);
}
