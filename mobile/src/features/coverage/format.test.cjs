const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const ts = require('typescript');

const previousLoader = require.extensions['.ts'];
require.extensions['.ts'] = (module, filename) => module._compile(ts.transpileModule(
  fs.readFileSync(filename, 'utf8'),
  { compilerOptions: { module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2022 } },
).outputText, filename);
test.after(() => {
  if (previousLoader) require.extensions['.ts'] = previousLoader;
  else delete require.extensions['.ts'];
});

const { formatGain, formatPercent } = require('./format.ts');

test('pourcentages à la française', () => {
  assert.equal(formatPercent(12.5), '12,5 %');
  assert.equal(formatPercent(100), '100,0 %');
  assert.equal(formatPercent(0), '0,0 %');
});

test('gain en points, pluriel à partir de 2', () => {
  assert.equal(formatGain(1.4), '+1,4 point');
  assert.equal(formatGain(13.5), '+13,5 points');
});
