const list = document.querySelector('#list');
const next = document.querySelector('#next');
const status = document.querySelector('#status');
const hero = document.querySelector('.hero');
const projectorToggle = hero.querySelector('.projector-toggle');
projectorToggle.onclick = () => {
  const paused = hero.classList.toggle('is-paused');
  projectorToggle.textContent = paused ? '영사기 재생' : '영사기 멈춤';
};
let catalog = [];
const range = document.querySelector('#range');
const search = document.querySelector('#title-search');
let searchStart = 0;
function resetSearchPage() {
  searchStart = 0;
  render();
}
range.onchange = resetSearchPage;
search.oninput = resetSearchPage;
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

  label.append(node('strong', item.title, 'title'), node('span', (range.value === '1' ? '추천 채널 ' + item.count + '곳' : '보정점수 ' + item.score.toFixed(2) + ' · 월별 추천 ' + item.votes + '표 · ' + item.activeMonths + '개 달 · 채널 ' + item.count + '곳'), 'meta'));
  const services = [...new Set(item.refs.flatMap(ref => ref.providers))].filter(service => service !== '시청처 미확인');
  label.append(node('span', services.join(' · ') || '시청처 미확인', 'meta'));
  const plus = node('span', '+', 'plus');
  plus.setAttribute('aria-hidden','true');
  summary.append(node('span', String(rank).padStart(2,'0'), 'rank'), label, plus);
  details.append(summary);
  if (range.value !== '1') details.append(node('p', item.breakdown.map(m =>
    m.month + ' 추천 ' + m.votes + '곳 / 관측 채널 ' + m.total + '곳').join(' · '), 'meta'));
  const guides = new Set(item.refs.flatMap(ref => ref.guide ? ref.guide.split('|') : []));
  const watchLinks = new Map();
  for (const href of guides) {
    const service = watchService(href);
    if (service && !watchLinks.has(service)) watchLinks.set(service, href);
  }
  const watch = document.createElement('div');
  watch.className = 'watch-links';
  for (const [service, href] of watchLinks) {
    const paid = services.includes(service + ' 구매·대여') && !services.includes(service);
    const link = node('a', service + (paid ? ' 구매·대여 ↗' : '에서 보기 ↗'));
    link.href = href;
    link.target = '_blank';
    link.rel = 'noopener noreferrer';
    watch.append(link);
  }
  if (!watchLinks.size) {
    const guide = [...guides].find(isWatchGuide);
    if (guide) {
      const link = node('a', '한국 시청처 확인 ↗');
      link.href = guide;
      link.target = '_blank';
      link.rel = 'noopener noreferrer';
      watch.append(link);
    } else {
      watch.append(node('p', '확인된 OTT 시청 링크가 없습니다.', 'meta'));
    }
  }
  details.append(watch);
  for (const ref of item.refs) {
    const link = node('a', ref.author + ' · ' + ref.date + ' ↗');
    link.href = ref.url;
    link.target = '_blank';
    link.rel = 'noopener noreferrer';
    details.append(link, node('p', ref.evidence, 'evidence'));
  }
  li.append(details);
  return li;
}

function render() {
  if (!catalog.length) return;
  const today = koreaDay();
  if (today !== pageDay) {
    cache.clear();
    searchStart = 0;
    pageDay = today;
  }
  const months = Number(range.value);
  const firstDay = periodStart(today, months);
  document.querySelector('#period').textContent = firstDay.replaceAll('-', '.') + ' — ' + today.replaceAll('-', '.');
  if (!cache.has(months)) {
    const rows = catalog.filter(s => s.date >= firstDay && s.date <= today);
    const pool = ranked(rows, null, today, months);
    const covered = new Set(pool.flatMap(item => item.breakdown.map(m => m.month))).size;
    const programs = [...new Map(rows.filter(s => s.program).map(s => [s.url,s])).values()]
      .sort((a,b) => b.date.localeCompare(a.date));
    cache.set(months, {pool, covered, programs, start: 0});
  }
  const selection = cache.get(months);
  const {covered, programs} = selection;
  const query = titleKey(search.value);
  const pool = query ? selection.pool.filter(item => titleKey(item.title).includes(query)) : selection.pool;
  const start = query ? searchStart : selection.start;
  const monthIndex = day => Number(day.slice(0,4))*12 + Number(day.slice(5,7));
  const calendarMonths = monthIndex(today) - monthIndex(firstDay) + 1;
  document.querySelector('#coverage').textContent = range.value === '1' ? '' :
    '기간에 걸친 달 ' + calendarMonths + '개 중 추천 근거가 있는 달 ' + covered + '개 (첫달·끝달 일부 포함)' +
    (covered * 2 < calendarMonths ? ' · 절반 미만의 달에서 추천을 확인해 전체 기간의 대표작을 판단하기 어렵습니다.' : '');
  document.querySelector('#shows').replaceChildren(...programs.map(s => {
    const a = node('a', s.author + ' · ' + s.date + ' · ' + (s.titles.length ? '추천' : '관련 방송') + ' — ' + s.program);
    a.href = s.url; a.target = '_blank'; a.rel = 'noopener noreferrer'; return a;
  }));
  document.querySelector('#programs').hidden = !programs.length;
  const batch = nextBatch(pool, start);
  document.querySelector('#heading').textContent = query ? '작품 검색 결과' : (start ? '재추천' : '전체 추천');
  list.replaceChildren(...batch.map((item, index) => row(item, index + 1)));
  const remaining = pool.length - start - batch.length;
  next.disabled = remaining === 0;
  status.textContent = pool.length
    ? '확인된 추천 ' + pool.length + '편 중 ' + (start + 1) + '–' + (start + batch.length) + '번째 작품 표시'
    : (query ? '선택한 기간에 이 작품의 추천 기록이 없습니다. 기간을 넓혀 보세요.' : '선택한 기간에 확인된 추천이 없습니다.');
  status.textContent += remaining
    ? ' · 재추천 가능 ' + remaining + '편'
    : ' · 재추천할 작품이 더 없습니다.';
  next.onclick = () => {
    if (remaining > 0) {
      if (query) searchStart += batch.length;
      else selection.start += batch.length;
      render();
    }
  };
}
async function loadRegistry() {
  const [baseResponse, subtitleResponse] = await Promise.all([
    fetch('recommendations.txt', {cache:'no-store'}),
    fetch('subtitle-recommendations.txt', {cache:'no-store'}),
  ]);
  if (!baseResponse.ok) throw Error('HTTP ' + baseResponse.status);
  const base = parseRegistry(await baseResponse.text());
  let data = base;
  if (subtitleResponse.status !== 404) {
    if (!subtitleResponse.ok) throw Error('HTTP ' + subtitleResponse.status);
    const subtitles = parseRegistry(await subtitleResponse.text(), 33);
    data = combineRegistries(base, subtitles);
    document.querySelector('#source-method').textContent =
      '영상 제목·설명·챕터와 한국어 자막에서 확인한 추천을 함께 집계합니다. 같은 영상의 같은 작품은 한 건으로 셉니다. 시청처는 확인일의 한국 기준입니다.';
  }
  catalog = data.records;
  const dates = catalog.map(row => row.date).sort();
  const represented = [...data.channels.values()].filter(c => c.videos.size).length;
  document.querySelector('#data-info').textContent = (data.partial ? '20년치 자막 수집 중 · 중간 집계 · ' : '') + '검색 ' + data.period.join(' ~ ') +
    ' · 확인 기록 ' + dates[0] + ' ~ ' + dates[dates.length-1] + ' · ' +
    represented + '/' + data.channels.size + '개 출처에서 영상별 작품 추천 ' + data.total + '건' +
    ' · 확인 대기 영상 ' + data.pending + '개';
  for (const channel of data.channels.values()) {
    const listing = channel.listed ? ' · 공개 목록 ' + channel.listed + '개' : '';
    const lastFeed = channel.lastFeed ? ' · 최근 피드 확인 ' + channel.lastFeed : '';
    const count = ' · 추천 확인 영상 ' + channel.videos.size + '개';
    document.querySelector('#channel-counts').append(node('li', channel.name + listing + count + lastFeed));
  }
  render();
}
loadRegistry().catch(() => {
  status.textContent = '추천 목록을 불러오지 못했습니다. 잠시 후 새로고침해 주세요.';
  next.disabled = true;
});
setInterval(() => { if (koreaDay() !== pageDay) render(); }, 60000);
