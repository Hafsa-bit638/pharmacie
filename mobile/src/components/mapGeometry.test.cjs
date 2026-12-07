const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const ts = require('typescript');

const oldLoader = require.extensions['.ts'];
require.extensions['.ts'] = (module, filename) => module._compile(ts.transpileModule(
  fs.readFileSync(filename, 'utf8'),
  { compilerOptions: { module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2022 } },
).outputText, filename);
test.after(() => { if (oldLoader) require.extensions['.ts'] = oldLoader; else delete require.extensions['.ts']; });

const { getMapGeometry, getPositionMarker, positionsFromGeoJson, createMapLoadController, MAP_LOAD_TIMEOUT_MS } = require('./mapGeometry.ts');
const from = { latitude: 33.59, longitude: -7.62 };
const to = { latitude: 33.6, longitude: -7.62 };
const wrap = value => ((value + 540) % 360) - 180;
function contains(result, point) {
  assert.ok(result.ok);
  assert.ok(Math.abs(point.latitude - result.region.latitude) <= result.region.latitudeDelta / 2 + 1e-8);
  assert.ok(Math.abs(wrap(point.longitude - result.region.longitude)) <= result.region.longitudeDelta / 2 + 1e-8);
  for (const value of Object.values(result.region)) assert.ok(Number.isFinite(value));
}
function fakeClock() {
  const jobs = new Map();
  let next = 0;
  return {
    setTimeout(callback, delay) { assert.equal(delay, MAP_LOAD_TIMEOUT_MS); jobs.set(++next, callback); return next; },
    clearTimeout(handle) { jobs.delete(handle); },
    expire() { for (const [id, job] of [...jobs]) { jobs.delete(id); job(); } },
    get count() { return jobs.size; },
  };
}

test('Cadrage : ordre latitude/longitude conservé et marges autour de la démo', () => {
  const result = getMapGeometry(from, to);
  assert.deepEqual(result.origin, from);
  assert.deepEqual(result.pharmacy, to);
  contains(result, from); contains(result, to);
  assert.ok(result.region.latitudeDelta > Math.abs(to.latitude - from.latitude));
});

test('Points très proches : zoom limité, deux points cadrés', () => {
  const near = { latitude: from.latitude + 1e-8, longitude: from.longitude + 1e-8 };
  const result = getMapGeometry(from, near);
  contains(result, from); contains(result, near);
  assert.ok(result.region.longitudeDelta >= 0.004);
});

test('Points éloignés et tailles de conteneur : les deux restent dans les bornes', () => {
  for (const distant of [{ latitude: 48.86, longitude: 2.35 }, { latitude: -33.87, longitude: 151.21 }, { latitude: -80, longitude: 170 }]) {
    for (const [width, height] of [[320, 240], [560, 240], [240, 360]]) {
      const result = getMapGeometry(from, distant, width, height);
      contains(result, from); contains(result, distant);
    }
  }
});

test('GeoJSON longitude,latitude : conversion et cadrage de tous les points du détour routier', () => {
  const path = positionsFromGeoJson([[-7.62, 33.59], [-7.5, 33.7], [-7.62, 33.6]]);
  assert.deepEqual(path[0], from);
  const result = getMapGeometry(from, to, 320, 240, path);
  path.forEach(point => contains(result, point));
  assert.deepEqual(result.line, path);
  assert.deepEqual(getMapGeometry(from, to).line, [from, to]); // A/c2 default preserved.
});

test('Tracé absent ou invalide : comportement c2 ou repli sans planter', () => {
  assert.ok(getMapGeometry(from, to, 320, 240, undefined).ok);
  for (const path of [[], [from], [from, { latitude: NaN, longitude: 0 }]]) {
    assert.equal(getMapGeometry(from, to, 320, 240, path).ok, false);
  }
});

test('Passage de la longitude ±180 : cadrage sur le petit arc', () => {
  const a = { latitude: 10, longitude: 179.9 }, b = { latitude: 10.1, longitude: -179.9 };
  const result = getMapGeometry(a, b);
  contains(result, a); contains(result, b);
  assert.ok(result.region.longitudeDelta < 1);
});

test('Coordonnées absentes, invalides ou pôles : message de repli, aucune exception', () => {
  for (const invalid of [null, undefined, {}, { latitude: NaN, longitude: 0 }, { latitude: 0, longitude: Infinity },
    { latitude: '33.59', longitude: 0 }, { latitude: 91, longitude: 0 }, { latitude: 0, longitude: -181 },
    { latitude: 90, longitude: 0 }]) {
    for (const result of [getMapGeometry(invalid, to), getMapGeometry(from, invalid)]) {
      assert.equal(result.ok, false);
      assert.ok(result.message.length > 10);
    }
  }
});

test('Positions identiques, y compris +180/-180 : repli explicite', () => {
  for (const result of [getMapGeometry(from, { ...from }), getMapGeometry(
    { latitude: 10, longitude: 180 }, { latitude: 10, longitude: -180 })]) {
    assert.equal(result.ok, false);
    assert.match(result.message, /identiques/);
  }
});

test('Dimensions invalides : cadrage par défaut sans NaN', () => {
  for (const size of [0, -1, NaN, Infinity]) {
    const result = getMapGeometry(from, to, size, size);
    contains(result, from); contains(result, to);
  }
});

test('Repère réel et démo : libellés et couleurs distincts', () => {
  assert.match(getPositionMarker('demo').title, /démo/);
  assert.match(getPositionMarker('current').title, /lors de la recherche/);
  assert.notEqual(getPositionMarker('demo').color, getPositionMarker('current').color);
});

test('Aucun chargement avant montage ; prêt annule le délai', () => {
  const clock = fakeClock(), map = createMapLoadController(clock);
  assert.equal(clock.count, 0);
  map.retry();
  map.loaded(map.getSnapshot().attempt);
  assert.equal(map.getSnapshot().status, 'ready');
  assert.equal(clock.count, 0);
});

test('Carte non chargée : délai, repli et Réessayer sans recherche/GPS', () => {
  const clock = fakeClock(), map = createMapLoadController(clock);
  map.retry();
  const old = map.getSnapshot().attempt;
  clock.expire();
  assert.equal(map.getSnapshot().status, 'error');
  assert.equal(map.accepts(old), false);
  map.retry();
  assert.equal(map.getSnapshot().status, 'loading');
  assert.notEqual(map.getSnapshot().attempt, old);
  map.loaded(map.getSnapshot().attempt);
  assert.equal(map.getSnapshot().status, 'ready');
});

test('Échec module/rendu : repli immédiat puis nouvel essai', () => {
  const clock = fakeClock(), map = createMapLoadController(clock);
  map.retry();
  map.fail(map.getSnapshot().attempt);
  assert.equal(map.getSnapshot().status, 'error');
  assert.equal(clock.count, 0);
  map.retry();
  map.loaded(map.getSnapshot().attempt);
  assert.equal(map.getSnapshot().status, 'ready');
});

test('Événements tardifs de la première carte : ne modifient pas le nouvel essai', () => {
  const clock = fakeClock(), map = createMapLoadController(clock);
  map.retry();
  const old = map.getSnapshot().attempt;
  map.retry();
  map.loaded(old); map.fail(old);
  assert.equal(map.getSnapshot().status, 'loading');
  map.loaded(map.getSnapshot().attempt);
  assert.equal(map.getSnapshot().status, 'ready');
});

test('Démontage : annuler le délai et ignorer la réponse tardive', () => {
  const clock = fakeClock(), map = createMapLoadController(clock);
  map.retry();
  const old = map.getSnapshot().attempt;
  map.stop();
  assert.equal(clock.count, 0);
  map.loaded(old); map.fail(old);
  assert.equal(map.accepts(old), false);
});
