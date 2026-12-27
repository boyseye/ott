const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const context = vm.createContext({URL});
for (const file of ['sources','rank']) vm.runInContext(fs.readFileSync('site/' + file + '.js','utf8'),context);
const { sources, ranked, nextBatch } = vm.runInContext('({sources, ranked, nextBatch})',context);
const largePool = Array.from({length: 215}, (_, index) => index);
for (const [offset, length] of [[0,20], [20,20], [200,15], [215,0]]) {
  assert.deepEqual(nextBatch(largePool, offset), largePool.slice(offset, offset + length));
}
for (const source of sources) {
  assert.equal(new URL(source.url).protocol, 'https:');
  assert.match(source.date,/^\d{4}-\d\d-\d\d$/);
}
for (const provider of new Set(sources.map(s => s.provider))) {
  const pool = ranked(sources, provider, '2026-12-27');
  assert.ok(pool.length >= 20,provider);
  const seen = new Set();
  for (let start = 0; start < pool.length; start += 20) {
    const batch = nextBatch(pool, start);
    assert.equal(batch.length, Math.min(20, pool.length - start));
    for (const item of batch) {
      assert.ok(!seen.has(item.title));
      seen.add(item.title);
    }
  }
  assert.equal(seen.size, pool.length);
  assert.equal(nextBatch(pool, pool.length).length, 0);
  console.log(provider, pool.length);
}
const source = {...sources[0], titles:['A']};
const boundary = ['2026-11-27','2026-11-28','2026-12-28'].map((date,i) => ({...source,date,url:'https://example.org/' + i}));
assert.equal(ranked(boundary,source.provider,'2026-12-27')[0].refs.length,1);

const periodStart = vm.runInContext('periodStart',context);
assert.equal(periodStart('2024-03-31',1),'2024-03-01');
assert.equal(periodStart('2024-02-29',12),'2023-03-01');
for (const months of [1,2,6,12,36,60]) {
  const begin = periodStart('2026-12-27', months);
  const previous = new Date(Date.parse(begin)-86400000).toISOString().slice(0,10);
  const refs = [previous, begin, '2026-12-27', '2026-12-28'].map(date => ({...source,date,url:'https://example.org/'+date}));
  assert.deepEqual(Array.from(ranked(refs,source.provider,'2026-12-27',months)[0].refs,s=>s.date),['2026-12-27',begin]);
}
const repeated = ['2026-11-29','2026-12-11','2026-12-23'].map(date => ({...source,date,url:'https://example.org/'+date}));
for (const months of [1,2,6,12,36,60]) {
  const [item] = ranked([...repeated,{...source,titles:[],reviewed:['A']}],source.provider,'2026-12-27',months);
  assert.equal(item.votes,months === 1 ? 1 : 2);
  assert.equal(item.count,1);
}

// A crowded launch month, a quiet historical month, and repeated independent support.
const article = (author, date, titles, id) => ({provider:'N', author, date, titles, url:'https://example.org/'+id});
const sample = Array.from({length:10}, (_,i) => article('press'+i,'2026-12-03',[i<5?'launch':'other'],i));
sample.push(article('critic','2026-11-01',['steady'],'a'), article('critic','2026-12-01',['steady'],'b'),
  article('press0','2026-12-05',['steady'],'c'), article('critic','2026-12-08',['steady'],'b?utm_source=x'),
  article('넷플릭스 코리아','2026-12-04',['promo'],'official'), article('unrelated','2026-12-01',[],'review'));
for (const months of [2,6,12,36,60]) {
  const result = ranked(sample,'N','2026-12-27',months);
  assert.equal(result[0].title,'steady');
  assert.equal(result[0].votes,3);
  assert.equal(result[0].refs.length,3);
  assert.ok(Math.abs(result[0].score - (1/3+2/13)) < 1e-10);
  assert.ok(!result.some(x=>x.title==='promo'));
  assert.deepEqual(result.map(x=>x.title),ranked([...sample].reverse(),'N','2026-12-27',months).map(x=>x.title));
}
assert.ok(ranked(sample,'N','2026-12-27',1).some(x=>x.title==='promo'));
const sameVideo = article('critic','2026-12-01',['shared'],'shared');
const unknown = {...article('critic','2026-12-02',['unknown'],'unknown'),provider:'시청처 미확인'};
const multipleProviders = [sameVideo,{...sameVideo,provider:'Other'},unknown];
for (const months of [1,2]) {
  const combined = ranked(multipleProviders,null,'2026-12-27',months);
  assert.equal(combined.length,2);
  assert.equal(combined.find(item=>item.title==='shared').refs.length,1);
  assert.equal(combined.find(item=>item.title==='shared').votes,1);
  assert.ok(combined.some(item=>item.title==='unknown'));
  assert.equal(ranked(multipleProviders,'N','2026-12-27',months).length,1);
}
vm.runInContext(fs.readFileSync('site/registry.js','utf8'),context);
const { parseRegistry, combineRegistries, titleKey } = vm.runInContext('({parseRegistry, combineRegistries, titleKey})',context);
assert.equal(titleKey('와일드 호스 나인'), titleKey('와일드 호스나인'));
const txt = fs.readFileSync('site/recommendations.txt','utf8');
const registry = parseRegistry(txt);
const channels = JSON.parse(fs.readFileSync('scripts/channels.json','utf8'));
assert.equal(Object.keys(channels).length,31);
assert.equal(registry.channels.size,31);
for(const [name,id] of Object.entries(channels)) assert.equal(registry.channels.get(id).name,name);
assert.ok(registry.total>0);
assert.equal(registry.total,txt.split('\n').filter(s=>/^\d{4}-/.test(s)).length);
assert.equal(registry.pending,txt.split('\n').filter(s=>s.startsWith('# 확인대기\t')).length);
assert.equal(periodStart('2026-12-27',240),'2006-12-28');
const posters = JSON.parse(fs.readFileSync('site/posters.json', 'utf8'));
assert.ok(Object.keys(posters).length > 0);
for (const [title, poster] of Object.entries(posters)) {
  assert.ok(title.trim());
  assert.match(poster, /^\/poster\/\d+\/s166\/[\w%.+-]+\.webp$/);
}
if (fs.existsSync('site/subtitle-recommendations.txt') || fs.existsSync('site/subtitle-totals.txt')) {
  const subtitles = parseRegistry(fs.readFileSync('site/subtitle-recommendations.txt','utf8'),33);
  const totals = fs.readFileSync('site/subtitle-totals.txt','utf8').trim().split(/\r?\n/);
  const count = totals.reduce((sum,line) => {
    const fields = line.split('\t');
    assert.equal(fields.length,4);
    assert.match(fields[0],/^\d{4}$/);
    assert.ok(fields[1] && fields[3]);
    assert.match(fields[2],/^[1-9]\d*$/);
    return sum + Number(fields[2]);
  },0);
  const merged = combineRegistries(registry, subtitles);
  const expected = new Set([...registry.records, ...subtitles.records].map(
    record => record.url + '\t' + titleKey(record.titles[0])
  ));
  assert.equal(merged.channels.size, 33);
  assert.equal(merged.records.length, expected.size);
  assert.equal(merged.total, expected.size);
  const wildHorseNine = item => item.title === '와일드 호스 나인';
  const heartOfTheBeast = item => item.title === '하트 오브 비스트';
  const month = ranked(merged.records, null, '2026-12-28', 1);
  const twoMonths = ranked(merged.records, null, '2026-12-28', 2);
  const historical = ranked(merged.records, null, '2026-12-28', 240);
  for (const [title, id] of [
    ['기생충','3cMdHR2hOTA'], ['타이타닉','fkEDlbzJHrg'], ['이터널 선샤인','AvHIo7dCCds'], ['포레스트 검프','WSbju_KQg0A']
  ]) {
    assert.ok(historical.find(item => item.title === title)?.refs.some(ref => ref.url.endsWith(id)), title);
  }
  assert.ok(month.find(wildHorseNine).refs.some(record => record.date === '2026-12-02'));
  assert.equal(twoMonths.find(wildHorseNine).refs.filter(record => record.url.endsWith('DtJrxNc-8kM')).length, 1);
  assert.ok(!month.find(wildHorseNine).refs.some(record => record.url.endsWith('bGr-0Sod_qw')));
  assert.equal(twoMonths.find(wildHorseNine).refs.filter(record => record.url.endsWith('bGr-0Sod_qw')).length, 1);
  assert.ok(!month.find(heartOfTheBeast)?.refs.some(record => record.date === '2026-10-30'));
  assert.ok(twoMonths.find(heartOfTheBeast).refs.some(record => record.date === '2026-10-30'));
  assert.ok(subtitles.total > 0);
  assert.equal(count,subtitles.total);
  for (const r of subtitles.records) {
    assert.ok(r.date >= subtitles.period[0] && r.date <= subtitles.period[1]);
  }
}
for(const r of registry.records) assert.ok(r.date>=registry.period[0] && r.date<=registry.period[1]);
for(const service of new Set(registry.records.map(r=>r.provider))){
  for(const months of [1,2,6,12,36,60,120,240]){
    const pool=ranked(registry.records,service,registry.period[1],months);
    const all=new Set();
    for(let offset=0;offset<pool.length;offset+=20){
      const batch = nextBatch(pool, offset);
      assert.equal(batch.length, Math.min(20, pool.length - offset));
      for(const r of batch){assert.ok(!all.has(r.title));all.add(r.title);}
    }
    assert.equal(all.size,pool.length);
  }
}
