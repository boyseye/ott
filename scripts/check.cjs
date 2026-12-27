const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const context = vm.createContext({});
for (const file of ['sources','rank']) vm.runInContext(fs.readFileSync('site/' + file + '.js','utf8'),context);
const { sources, ranked, nextBatch } = vm.runInContext('({sources, ranked, nextBatch})',context);
for (const source of sources) {
  assert.equal(new URL(source.url).protocol, 'https:');
  assert.match(source.date,/^\d{4}-\d\d-\d\d$/);
}
for (const provider of new Set(sources.map(s => s.provider))) {
  const pool = ranked(sources, provider, '2026-12-27');
  assert.ok(pool.length >= 20,provider);
  let last = pool.slice(0,10);
  for(let turn = 1; turn <= pool.length; turn++) {
    const batch = nextBatch(pool, (turn * 10) % pool.length);
    assert.equal(batch.length,10);
    assert.equal(new Set([...last,...batch]).size,20);
    last = batch;
  }
  console.log(provider, pool.length);
}
const source = {...sources[0], titles:['A']};
const boundary = ['2026-11-27','2026-11-28','2026-12-28'].map((date,i) => ({...source,date,url:'https://example.org/' + i}));
assert.equal(ranked(boundary,source.provider,'2026-12-27')[0].refs.length,1);
