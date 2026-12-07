// All route HTTP requests and native link openings are simulated. No live OSRM/socket.
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const ts = require('typescript');
const oldLoaders = new Map();
for (const extension of ['.ts', '.tsx']) {
  oldLoaders.set(extension, require.extensions[extension]);
  require.extensions[extension] = (module, filename) => module._compile(ts.transpileModule(
    fs.readFileSync(filename, 'utf8'), { compilerOptions: { module: ts.ModuleKind.CommonJS,
      target: ts.ScriptTarget.ES2022, jsx: ts.JsxEmit.ReactJSX } }).outputText, filename);
}
const { ApiError, getDrivingRoute, parseRetryAfter, ROUTE_TIMEOUT_MS } = require('../../api/client.ts');
const { createSearchSession, DEMO_POSITION } = require('./SearchProvider.tsx');
const { formatDistance, formatMinutes } = require('./routeFormatting.ts');
const { openAttribution, ROUTE_ATTRIBUTION } = require('./externalActions.ts');
const { createMapLoadController } = require('../../components/mapGeometry.ts');
const originalFetch = globalThis.fetch, originalUrl = process.env.EXPO_PUBLIC_API_URL;
test.afterEach(() => {
  globalThis.fetch = originalFetch;
  if (originalUrl === undefined) delete process.env.EXPO_PUBLIC_API_URL;
  else process.env.EXPO_PUBLIC_API_URL = originalUrl;
});
test.after(() => { for (const [ext, loader] of oldLoaders) {
  if (loader) require.extensions[ext] = loader; else delete require.extensions[ext];
} });
const GOOD = { status: 'ok', profile: 'driving', distance_m: 1750, duration_s: 200,
  geometry: { type: 'LineString', coordinates: [[-7.62, 33.59], [-7.615, 33.595], [-7.62, 33.6]] } };
const NONE = { status: 'no_route', profile: 'driving', distance_m: null, duration_s: null, geometry: null };
const pharmacy = id => ({ id, name: 'Fictif', address: 'Fictive', phone: null,
  latitude: 33.6 + id / 1000, longitude: -7.62, distance_m: 1111,
  has_active_24h_duty: false, last_status: null, last_confirmed_at: null, minutes_ago: null, closed_reports: 0 });
const flush = () => new Promise(resolve => setImmediate(resolve));
function deferred() { let resolve, reject; const promise = new Promise((a, b) => { resolve = a; reject = b; }); return { promise, resolve, reject }; }
const response = (value, status = 200, headers = {}) => new Response(JSON.stringify(value), { status, headers: { 'Content-Type': 'application/json', ...headers } });

test('Trajet POST vers notre API : positions dans le corps uniquement, aucune URL OSRM mobile', async () => {
  process.env.EXPO_PUBLIC_API_URL = 'http://api.invalid';
  let count = 0;
  globalThis.fetch = async (url, options) => {
    count++;
    assert.equal(url, 'http://api.invalid/api/routes/driving');
    assert.equal(options.method, 'POST');
    assert.equal(options.cache, 'no-store');
    assert.equal(options.headers['Content-Type'], 'application/json');
    assert.deepEqual(JSON.parse(options.body), { origin: DEMO_POSITION,
      destination: { latitude: 33.601, longitude: -7.62 } });
    return response(GOOD);
  };
  assert.deepEqual(await getDrivingRoute(DEMO_POSITION, pharmacy(1)), GOOD);
  assert.equal(count, 1);
});

test('Aucun itinéraire : résultat normal, jamais une durée calculée depuis la distance aérienne', async () => {
  process.env.EXPO_PUBLIC_API_URL = 'http://api.invalid';
  globalThis.fetch = async () => response(NONE);
  assert.deepEqual(await getDrivingRoute(DEMO_POSITION, pharmacy(1)), NONE);
});

test('429 : Retry-After disponible sans exposer le corps ou les coordonnées', async () => {
  process.env.EXPO_PUBLIC_API_URL = 'http://api.invalid';
  let calls = 0;
  globalThis.fetch = async () => { calls++; return response({ private: DEMO_POSITION }, 429, { 'Retry-After': '5' }); };
  await assert.rejects(() => getDrivingRoute(DEMO_POSITION, pharmacy(1)), error => {
    assert.equal(error.code, 'rate_limited'); assert.equal(error.retryAfterSeconds, 5);
    assert.ok(!JSON.stringify(error).includes('33.59')); return true;
  });
  assert.equal(calls, 1);
});

test('Retry-After : secondes, date HTTP, valeur invalide', () => {
  assert.equal(parseRetryAfter('3'), 3);
  assert.equal(parseRetryAfter('Thu, 01 Jan 1970 00:00:05 GMT', 0), 5);
  for (const value of [null, 'bad', '-1']) assert.equal(parseRetryAfter(value, 0), 1);
});

test('Réponse trajet invalide : métriques ou géométrie refusées sans fiche partielle', async () => {
  process.env.EXPO_PUBLIC_API_URL = 'http://api.invalid';
  for (const value of [{ ...GOOD, duration_s: -1 }, { ...GOOD, geometry: null },
    { ...GOOD, geometry: { type: 'LineString', coordinates: [[0, 0]] } },
    { ...GOOD, geometry: { type: 'LineString', coordinates: [[181, 0], [0, 0]] } }]) {
    globalThis.fetch = async () => response(value);
    await assert.rejects(() => getDrivingRoute(DEMO_POSITION, pharmacy(1)), error => error.code === 'invalid_response');
  }
});

test('Délai mobile réel 5 s avec fetch simulé, sans appel réseau', { timeout: 15000 }, async () => {
  process.env.EXPO_PUBLIC_API_URL = 'http://api.invalid';
  globalThis.fetch = (url, options) => new Promise((resolve, reject) => {
    options.signal.addEventListener('abort', () => reject(new Error('Aborted with private payload')), { once: true });
  });
  const start = Date.now();
  await assert.rejects(() => getDrivingRoute(DEMO_POSITION, pharmacy(1)), error => error.code === 'route_timeout');
  assert.ok(Date.now() - start >= ROUTE_TIMEOUT_MS - 50);
});

test('AbortController interrompt le trajet HTTP simulé', async () => {
  process.env.EXPO_PUBLIC_API_URL = 'http://api.invalid';
  globalThis.fetch = (url, options) => new Promise((resolve, reject) => {
    options.signal.addEventListener('abort', () => reject(new Error('Abort')), { once: true });
  });
  const controller = new AbortController();
  const promise = getDrivingRoute(DEMO_POSITION, pharmacy(1), controller.signal);
  controller.abort();
  await assert.rejects(promise, error => error.code === 'cancelled');
});

test('Une demande automatique pour la première pharmacie, fiche disponible avant OSRM', async () => {
  const pending = deferred(), calls = [];
  const session = createSearchSession(async () => [pharmacy(1), pharmacy(2), pharmacy(3)], undefined,
    (origin, destination, signal) => { calls.push({ origin, destination }); return pending.promise; });
  session.searchDemo(); await flush();
  assert.equal(session.getSnapshot().status, 'success');
  assert.equal(session.getSnapshot().route.status, 'loading');
  assert.equal(calls.length, 1);
  assert.equal(calls[0].destination.latitude, pharmacy(1).latitude);
  assert.equal(session.retryRoute(), false);
  await flush(); assert.equal(calls.length, 1);
  pending.resolve(GOOD); await flush();
  assert.equal(session.getSnapshot().route.status, 'ready');
  assert.equal(session.getSnapshot().results[0].distance_m, 1111);
  assert.equal(session.retryRoute(), false);
  assert.equal(calls.length, 1);
  session.dispose();
});

test('Fermeture/nouvelle recherche : annuler et ignorer toute réponse tardive après changement de résultat', async () => {
  const first = deferred(), second = deferred(); let search = 0, routes = 0, oldSignal;
  const session = createSearchSession(async () => [pharmacy(++search)], undefined, (origin, destination, signal) => {
    if (++routes === 1) { oldSignal = signal; return first.promise; }
    return second.promise;
  });
  session.searchDemo(); await flush();
  session.searchDemo(); assert.ok(oldSignal.aborted); await flush();
  assert.equal(session.getSnapshot().results[0].id, 2);
  first.resolve(GOOD); await flush();
  assert.equal(session.getSnapshot().route.status, 'loading');
  second.resolve(NONE); await flush();
  assert.equal(session.getSnapshot().route.status, 'unavailable');
  session.dispose();
  assert.equal(session.getSnapshot().origin, null);
  assert.equal(session.getSnapshot().route.data, null);
});

test('Échec OSRM et aucun trajet : garder la fiche, ne pas réessayer automatiquement', async () => {
  for (const failure of [NONE, new ApiError('unavailable', 503)]) {
    let calls = 0;
    const session = createSearchSession(async () => [pharmacy(1)], undefined, async () => {
      calls++; if (failure instanceof Error) throw failure; return failure;
    });
    session.searchDemo(); await flush(); await flush();
    assert.equal(session.getSnapshot().status, 'success');
    assert.equal(session.getSnapshot().route.status, 'unavailable');
    assert.equal(calls, 1);
    session.dispose();
  }
});

test('429 : réessai explicite seulement après Retry-After ; aucun appel avant échéance', async () => {
  let now = 1000, calls = 0;
  const session = createSearchSession(async () => [pharmacy(1)], undefined, async () => {
    if (++calls === 1) throw new ApiError('rate_limited', 429, 3); return GOOD;
  }, () => now);
  session.searchDemo(); await flush();
  assert.equal(session.getSnapshot().route.retryAt, 4000);
  assert.equal(session.retryRoute(), false); assert.equal(calls, 1);
  now = 3999; assert.equal(session.retryRoute(), false);
  now = 4000; await flush(); assert.equal(calls, 1); // Time alone triggers nothing.
  assert.equal(session.retryRoute(), true); assert.equal(session.retryRoute(), false);
  await flush(); assert.equal(calls, 2); assert.equal(session.getSnapshot().route.status, 'ready');
  session.dispose();
});

test('Réessai échoué : état indisponible conservé ; après succès, plus de réessai ni double appel', async () => {
  let calls = 0;
  const session = createSearchSession(async () => [pharmacy(1)], undefined, async () => {
    calls++;
    if (calls === 1) return NONE;
    if (calls === 2) throw new ApiError('route_timeout');
    return GOOD;
  });
  session.searchDemo(); await flush();
  assert.equal(session.getSnapshot().route.status, 'unavailable');
  assert.equal(session.retryRoute(), true);
  assert.equal(session.retryRoute(), false);
  await flush();
  assert.equal(session.getSnapshot().route.status, 'unavailable');
  assert.equal(session.getSnapshot().route.data, null);
  assert.equal(session.retryRoute(), true);
  await flush();
  assert.equal(session.getSnapshot().route.status, 'ready');
  assert.equal(session.retryRoute(), false);
  assert.equal(calls, 3);
  session.dispose();
});

test('Réessayer la carte est indépendant : aucune nouvelle demande OSRM', async () => {
  let calls = 0;
  const session = createSearchSession(async () => [pharmacy(1)], undefined, async () => { calls++; return GOOD; });
  session.searchDemo(); await flush();
  const clock = { setTimeout() { return 1; }, clearTimeout() {} };
  const map = createMapLoadController(clock); map.retry(); map.retry(); map.stop();
  assert.equal(calls, 1); assert.equal(session.getSnapshot().route.status, 'ready');
  session.dispose();
});

test('Zéro résultat ou recherche échouée : ne jamais solliciter OSRM', async () => {
  for (const nearest of [async () => [], async () => { throw new ApiError('network'); }]) {
    let calls = 0;
    const session = createSearchSession(nearest, undefined, async () => { calls++; return GOOD; });
    session.searchDemo(); await flush(); assert.equal(calls, 0); session.dispose();
  }
});

test('Arrondis UI : mètres/km distincts et minutes, sans vitesse inventée', () => {
  assert.equal(formatDistance(1750), '1,75 km');
  assert.equal(formatDistance(110), '110 m');
  assert.equal(formatMinutes(200), '3 min');
  assert.equal(formatMinutes(90), '2 min');
  assert.equal(formatMinutes(15), 'moins d’une minute');
  assert.equal(formatMinutes(0), '0 min');
});

test('Attributions : liens fixes sans position ; ouvreur toujours simulé, échec contenu', async () => {
  const urls = [];
  for (const kind of Object.keys(ROUTE_ATTRIBUTION)) {
    assert.equal(await openAttribution(kind, async url => { urls.push(url); }), true);
  }
  assert.ok(urls.every(url => !url.includes('?') && !url.includes('33.59')));
  assert.equal(await openAttribution('osm', async () => { throw new Error('Native'); }), false);
});
