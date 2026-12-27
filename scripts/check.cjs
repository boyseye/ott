const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const context = vm.createContext({URL});
for (const file of ['sources','rank']) vm.runInContext(fs.readFileSync('site/' + file + '.js','utf8'),context);
const { sources, ranked, nextBatch } = vm.runInContext('({sources, ranked, nextBatch})',context);
for (const source of sources) {
  assert.equal(new URL(source.url).protocol, 'https:');
  assert.match(source.date,/^\d{4}-\d\d-\d\d$/);
}
for (const provider of new Set(sources.map(s => s.provider))) {
  const pool = ranked(sources, provider, '2026-12-27');
  assert.ok(pool.length >= 20,provider);
  const seen = new Set();
  for (let start = 0; start < pool.length; start += 10) {
    const batch = nextBatch(pool, start);
    assert.equal(batch.length, Math.min(10, pool.length - start));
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
