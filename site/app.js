const list = document.querySelector('#list');
const next = document.querySelector('#next');
const status = document.querySelector('#status');
const hero = document.querySelector('.hero');
const projectorToggle = hero.querySelector('.projector-toggle');
projectorToggle.onclick = () => {
  const paused = hero.classList.toggle('is-paused');
  const action = paused ? '재생' : '멈춤';
  projectorToggle.textContent = action;
  projectorToggle.setAttribute('aria-label', '영사기 ' + action);
};
let catalog = [];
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
  const plus = node('span', '+', 'plus');
  plus.setAttribute('aria-hidden','true');
  summary.append(node('span', String(rank).padStart(2,'0'), 'rank'), node('strong', item.title, 'title'), plus);
  details.append(summary);
  const services = new Set(item.refs.flatMap(ref => ref.providers));
  const guides = new Set(item.refs.flatMap(ref => ref.guide ? ref.guide.split('|') : []));
  const watchLinks = new Map();
  for (const href of guides) {
    const service = watchService(href);
    if (service && !watchLinks.has(service)) watchLinks.set(service, href);
  }
  const watch = document.createElement('div');
  watch.className = 'watch-links';
  for (const [service, href] of watchLinks) {
    const paid = services.has(service + ' 구매·대여') && !services.has(service);
    const link = node('a', service + (paid ? ' 구매·대여 ↗' : '에서 보기 ↗'));
    link.href = href;
    link.target = '_blank';
    link.rel = 'noopener noreferrer';
    watch.append(link);
  }
  if (!watchLinks.size) {
    const guide = [...guides].find(isWatchGuide);
    if (guide) {
      const link = node('a', '시청처 안내 ↗');
      link.href = guide;
      link.target = '_blank';
      link.rel = 'noopener noreferrer';
      watch.append(link);
    }
  }
  if (watch.childElementCount) details.append(watch);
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
  if (!catalog.length) return;
  const today = koreaDay();
  if (today !== pageDay) {
    cache.clear();
    pageDay = today;
  }
  const months = Number(range.value);
  const firstDay = periodStart(today, months);
  document.querySelector('#period').textContent = firstDay.replaceAll('-', '.') + ' — ' + today.replaceAll('-', '.');
  if (!cache.has(months)) {
    const rows = catalog.filter(s => s.date >= firstDay && s.date <= today);
    const pool = ranked(rows, null, today, months);
    cache.set(months, {pool, start: 0});
  }
  const selection = cache.get(months);
  const {pool, start} = selection;
  const batch = nextBatch(pool, start);
  document.querySelector('#heading').textContent = start ? '재추천' : '전체 추천';
  list.replaceChildren(...batch.map((item, index) => row(item, index + 1)));
  const remaining = pool.length - start - batch.length;
  next.disabled = remaining === 0;
  status.textContent = pool.length
    ? '확인된 추천 ' + pool.length + '편 중 ' + (start + 1) + '–' + (start + batch.length) + '번째 작품 표시'
    : '선택한 기간에 확인된 추천이 없습니다.';
  status.textContent += remaining
    ? ' · 재추천 가능 ' + remaining + '편'
    : ' · 재추천할 작품이 더 없습니다.';
  next.onclick = () => {
    if (remaining > 0) {
      selection.start += batch.length;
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
  }
  catalog = data.records;
  render();
}
loadRegistry().catch(() => {
  status.textContent = '추천 목록을 불러오지 못했습니다. 잠시 후 새로고침해 주세요.';
  next.disabled = true;
});
setInterval(() => { if (koreaDay() !== pageDay) render(); }, 60000);
