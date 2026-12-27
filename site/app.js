const catalog = sources.concat(archivedSources, typeof liveSources === "undefined" ? [] : liveSources);
const providers = [...new Set(sources.map(source => source.provider))];
const list = document.querySelector('#list');
const next = document.querySelector('#next');
let provider = providers[0];
const range = document.querySelector('#range');
range.onchange = render;
const cache = new Map();
let pageDay = koreaDay();

function node(tag, text, className) {
  const element = document.createElement(tag);
  element.textContent = text;
  if (className) element.className = className;
  return element;
}

function row(item, rank) {
  const li = document.createElement('li');
  const details = document.createElement('details');
  const summary = document.createElement('summary');
  const label = document.createElement('span');
  const vod = ['오디세이','미트 페어런츠 4'].includes(item.title) ? ' · 개별 구매' : '';
  label.append(node('strong', item.title, 'title'), node('span', (range.value === '1' ? '추천 매체 ' + item.count + '곳' : '월별 추천 ' + item.votes + '표 · ' + item.activeMonths + '개 달 · 매체 ' + item.count + '곳') + vod, 'meta'));
  const plus = node('span', '+', 'plus');
  plus.setAttribute('aria-hidden','true');
  summary.append(node('span', String(rank).padStart(2,'0'), 'rank'), label, plus);
  details.append(summary);
  for (const ref of item.refs) {
    const link = node('a', ref.author + ' · ' + ref.date + ' ↗');
    link.href = ref.url;
    link.target = '_blank';
    link.rel = 'noopener noreferrer';
    details.append(link);
  }
  li.append(details);
  return li;
}

function render() {
  const today = koreaDay();
  if (today !== pageDay) { cache.clear(); pageDay = today; }
  const firstDay = periodStart(today, Number(range.value));
  document.querySelector('#period').textContent = firstDay.replaceAll('-', '.') + ' — ' + today.replaceAll('-', '.');
  const key = provider + '/' + range.value;
  if (!cache.has(key)) {
    const rows = catalog.filter(s => s.provider === provider && s.date >= firstDay && s.date <= today);
    const pool = ranked(rows, provider, today, Number(range.value));
    const covered = new Set(rows.filter(s => s.titles.length).map(s => s.date.slice(0,7))).size;
    const programs = [...new Map(rows.filter(s => s.program).map(s => [s.url,s])).values()]
      .sort((a,b) => b.date.localeCompare(a.date));
    cache.set(key, {pool, covered, programs, start: 0});
  }
  const selection = cache.get(key);
  const {pool, covered, programs, start} = selection;
  const monthIndex = day => Number(day.slice(0,4))*12 + Number(day.slice(5,7));
  document.querySelector('#coverage').textContent = range.value === '1' ? '' :
    '기간에 걸친 달 ' + (monthIndex(today)-monthIndex(firstDay)+1) + '개 중 추천 근거가 있는 달 ' + covered + '개 (첫달·끝달 일부 포함)';
  document.querySelector('#shows').replaceChildren(...programs.map(s => {
    const a = node('a', s.author + ' · ' + s.date + ' · ' + (s.titles.length ? '추천' : '관련 방송') + ' — ' + s.program);
    a.href = s.url; a.target = '_blank'; a.rel = 'noopener noreferrer'; return a;
  }));
  document.querySelector('#programs').hidden = !programs.length;
  const batch = nextBatch(pool, start);
  document.querySelector('#heading').textContent = provider + (start ? ' 다시 고른 작품' : ' 추천 TOP 10');
  document.querySelector('#status').textContent = pool.length ? '추천 후보 ' + pool.length + '편 중 ' + batch.length + '편' : '선택한 기간에 등록된 추천이 없습니다.';
  list.replaceChildren(...batch.map((item, index) => row(item, index + 1)));
  const remaining = pool.length - start - batch.length;
  next.disabled = remaining === 0;
  if (pool.length) document.querySelector('#status').textContent += remaining
    ? ' · 남은 작품 ' + remaining + '편' : ' · 모든 작품을 확인했습니다.';
  next.onclick = () => { if (remaining > 0) { selection.start += batch.length; render(); } };
  for (const tab of document.querySelector('#providers').children) tab.setAttribute('aria-pressed', String(tab.textContent === provider));
}
for (const name of providers) {
  const tab = node('button',name);
  tab.onclick = () => { provider = name; render(); };
  document.querySelector('#providers').append(tab);
}
render();
setInterval(() => { if (koreaDay() !== pageDay) render(); }, 60000);
