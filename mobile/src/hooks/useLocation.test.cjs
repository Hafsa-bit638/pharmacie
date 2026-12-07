// Native permission/GPS/settings are simulated; no real device location is read.
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const ts = require('typescript');

const previousLoaders = new Map();
for (const extension of ['.ts', '.tsx']) {
  previousLoaders.set(extension, require.extensions[extension]);
  require.extensions[extension] = (module, filename) => module._compile(ts.transpileModule(
    fs.readFileSync(filename, 'utf8'),
    { compilerOptions: { module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2022, jsx: ts.JsxEmit.ReactJSX } },
  ).outputText, filename);
}
test.after(() => {
  for (const [extension, loader] of previousLoaders) {
    if (loader) require.extensions[extension] = loader;
    else delete require.extensions[extension];
  }
});

const { createLocationService, LocationError, LOCATION_TIMEOUT_MS } = require('./useLocation.ts');
const { createSearchSession: createSession, DEMO_POSITION } = require('../features/nearest/SearchProvider.tsx');
// Keep all location/privacy scenarios isolated from the new route provider.
const createSearchSession = (fetchNearest, locations) => createSession(fetchNearest, locations,
  async () => ({ status: 'no_route', profile: 'driving', distance_m: null, duration_s: null, geometry: null }));
const { ApiError } = require('../api/client.ts');
const { createExternalActions } = require('../features/nearest/externalActions.ts');
const flush = () => new Promise(resolve => setImmediate(resolve));
const hasCode = code => error => error instanceof LocationError && error.code === code;
const granted = { granted: true, canAskAgain: true };
const denied = { granted: false, canAskAgain: true };
const blocked = { granted: false, canAskAgain: false };
const FIX = { coords: { latitude: 12.345678, longitude: -45.678912, accuracy: 20 } };
const pharmacy = { id: 1, name: 'Fictive', address: 'Fictive', phone: null,
  latitude: 33.6, longitude: -7.62, distance_m: 100, has_active_24h_duty: false,
  last_status: null, last_confirmed_at: null, minutes_ago: null, closed_reports: 0 };
function deferred() {
  let resolve, reject;
  const promise = new Promise((yes, no) => { resolve = yes; reject = no; });
  return { promise, resolve, reject };
}
function fakeClock() {
  let now = 0, id = 0;
  const jobs = new Map();
  return {
    setTimeout(callback, delay) { jobs.set(++id, { at: now + delay, callback }); return id; },
    clearTimeout(handle) { jobs.delete(handle); },
    get count() { return jobs.size; },
    advance(delay) {
      now += delay;
      for (const [handle, job] of [...jobs]) {
        if (job.at <= now) { jobs.delete(handle); job.callback(); }
      }
    },
  };
}
function fixture(overrides = {}, options = {}) {
  const calls = { read: 0, request: 0, services: 0, current: 0, lastKnown: 0 };
  const adapter = {
    async getForegroundPermissionsAsync() { calls.read++; return granted; },
    async requestForegroundPermissionsAsync() { calls.request++; return granted; },
    async hasServicesEnabledAsync() { calls.services++; return true; },
    async getCurrentPositionAsync() { calls.current++; return FIX; },
    async getLastKnownPositionAsync() { calls.lastKnown++; throw new Error('Forbidden last-known fallback'); },
    ...overrides,
  };
  const service = createLocationService({ loadAdapter: async () => adapter, ...options });
  return { service, calls, adapter };
}

test('Création sans permission automatique ; position actuelle et aucun fallback last-known', async () => {
  const { service, calls } = fixture();
  assert.equal(calls.read, 0);
  const result = await service.locate();
  assert.deepEqual(result.position, { latitude: FIX.coords.latitude, longitude: FIX.coords.longitude });
  assert.equal(result.accuracy_m, 20);
  assert.equal(result.approximate, false);
  assert.deepEqual(calls, { read: 1, request: 0, services: 1, current: 1, lastKnown: 0 });
});

test('Permission demandée au clic puis accordée', async () => {
  const { service, calls } = fixture({ async getForegroundPermissionsAsync() { return denied; } });
  await service.locate();
  assert.equal(calls.request, 1);
  assert.equal(calls.current, 1);
});

test('Permission refusée : erreur dédiée, aucun GPS ni fallback', async () => {
  const { service, calls } = fixture({
    async getForegroundPermissionsAsync() { return denied; },
    async requestForegroundPermissionsAsync() { return denied; },
  });
  await assert.rejects(() => service.locate(), hasCode('permission_denied'));
  assert.equal(calls.current, 0);
  assert.equal(calls.lastKnown, 0);
});

test('Permission bloquée : ne pas redemander la permission', async () => {
  const { service, calls } = fixture({ async getForegroundPermissionsAsync() { return blocked; } });
  await assert.rejects(() => service.locate(), hasCode('permission_blocked'));
  assert.equal(calls.request, 0);
  assert.equal(calls.current, 0);
});

test('Services désactivés : message dédié, aucun fix demandé', async () => {
  const { service, calls } = fixture({ async hasServicesEnabledAsync() { return false; } });
  await assert.rejects(() => service.locate(), hasCode('services_disabled'));
  assert.equal(calls.current, 0);
});

test('Position indisponible et coordonnées invalides : erreur nettoyée', async () => {
  const { service, calls } = fixture({ async getCurrentPositionAsync() { throw new Error(JSON.stringify(FIX)); } });
  await assert.rejects(() => service.locate(), error => {
    assert.ok(hasCode('unavailable')(error));
    assert.ok(!String(error).includes(String(FIX.coords.latitude)));
    return true;
  });
  assert.equal(calls.lastKnown, 0);
  const invalid = fixture({ async getCurrentPositionAsync() { return { coords: { latitude: NaN, longitude: 0 } }; } });
  await assert.rejects(() => invalid.service.locate(), hasCode('unavailable'));
});

test('Précision approximative Android/iOS et seuil >100 m', async () => {
  for (const permission of [{ ...granted, android: { accuracy: 'coarse' } }, { ...granted, ios: { accuracy: 'reduced' } }]) {
    const { service } = fixture({ async getForegroundPermissionsAsync() { return permission; } });
    assert.equal((await service.locate()).approximate, true);
  }
  const { service } = fixture({ async getCurrentPositionAsync() { return { coords: { ...FIX.coords, accuracy: 101 } }; } });
  assert.equal((await service.locate()).approximate, true);
});

test('Précision inconnue : null, jamais présentée comme une valeur précise', async () => {
  for (const accuracy of [null, undefined, -1, 0, NaN]) {
    const { service } = fixture({ async getCurrentPositionAsync() { return { coords: { ...FIX.coords, accuracy } }; } });
    assert.equal((await service.locate()).accuracy_m, null);
  }
});

test('15 secondes seulement après la réponse à la permission', async () => {
  const permission = deferred();
  const clock = fakeClock();
  const { service } = fixture({
    async getForegroundPermissionsAsync() { return denied; },
    requestForegroundPermissionsAsync() { return permission.promise; },
    getCurrentPositionAsync() { return new Promise(() => {}); },
  }, { clock });
  const result = service.locate();
  const failure = assert.rejects(result, hasCode('location_timeout'));
  await flush();
  assert.equal(clock.count, 0);
  clock.advance(45000);
  permission.resolve(granted);
  await flush();
  assert.equal(clock.count, 1);
  clock.advance(LOCATION_TIMEOUT_MS - 1);
  await flush();
  assert.equal(clock.count, 1);
  clock.advance(1);
  await failure;
  assert.equal(clock.count, 0);
});

test('Délai réel de 15 secondes sur un fournisseur GPS simulé', { timeout: 30000 }, async () => {
  const { service } = fixture({ getCurrentPositionAsync() { return new Promise(() => {}); } });
  const start = performance.now();
  await assert.rejects(() => service.locate(), hasCode('location_timeout'));
  assert.ok(performance.now() - start >= LOCATION_TIMEOUT_MS - 50);
});

test('Vérification des services tardive après délai : aucun GPS lancé', async () => {
  const services = deferred();
  const clock = fakeClock();
  const { service, calls } = fixture({ hasServicesEnabledAsync() { return services.promise; } }, { clock });
  const result = service.locate();
  const failure = assert.rejects(result, hasCode('location_timeout'));
  await flush();
  clock.advance(LOCATION_TIMEOUT_MS);
  await failure;
  services.resolve(true);
  await flush();
  assert.equal(calls.current, 0);
});

test('Timeout puis retry : ancien fix tardif ignoré, seule la nouvelle position va à l’API', async () => {
  const requests = [deferred(), deferred()];
  const clock = fakeClock();
  let index = 0;
  const { service } = fixture({ getCurrentPositionAsync() { return requests[index++].promise; } }, { clock });
  const sent = [];
  const session = createSearchSession(async position => { sent.push(position); return [pharmacy]; }, service);
  assert.equal(session.search(), true);
  assert.equal(session.search(), false);
  await flush();
  clock.advance(LOCATION_TIMEOUT_MS);
  await flush();
  assert.equal(session.getSnapshot().error.code, 'location_timeout');
  assert.equal(session.retry(), true);
  await flush();
  let lateReads = 0;
  requests[0].resolve({ get coords() { lateReads++; return FIX.coords; } });
  await flush();
  assert.equal(session.getSnapshot().status, 'locating');
  assert.equal(sent.length, 0);
  assert.equal(lateReads, 0);
  const newFix = { coords: { latitude: 21.654321, longitude: -32.123456, accuracy: 10 } };
  requests[1].resolve(newFix);
  await flush();
  assert.deepEqual(sent, [{ latitude: newFix.coords.latitude, longitude: newFix.coords.longitude }]);
  assert.equal(session.getSnapshot().status, 'success');
  // c2 needs this search's origin to draw the map, in memory only.
  assert.deepEqual(session.getSnapshot().origin, {
    latitude: newFix.coords.latitude, longitude: newFix.coords.longitude,
  });
  session.dispose();
  assert.equal(session.getSnapshot().origin, null);
});

test('Démo uniquement sur choix explicite : aucune permission ni position native demandée', async () => {
  let nativeCalls = 0;
  const service = { async locate() { nativeCalls++; throw new LocationError('permission_denied'); }, async openSettings() {} };
  const sent = [];
  const session = createSearchSession(async position => { sent.push(position); return [pharmacy]; }, service);
  session.search();
  await flush();
  assert.equal(session.getSnapshot().status, 'error');
  assert.equal(sent.length, 0);
  session.searchDemo();
  await flush();
  assert.deepEqual(sent, [DEMO_POSITION]);
  assert.equal(session.getSnapshot().location.source, 'demo');
  session.retry();
  await flush();
  assert.equal(nativeCalls, 1);
  session.dispose();
});

test('Retour des réglages : Réessayer relit permission ET services, sans redémarrage', async () => {
  let permission = blocked, services = true, reads = 0, checks = 0;
  const { service } = fixture({
    async getForegroundPermissionsAsync() { reads++; return permission; },
    async hasServicesEnabledAsync() { checks++; return services; },
  }, { async openSettings() { permission = granted; services = false; } });
  const session = createSearchSession(async () => [pharmacy], service);
  session.search();
  await flush();
  assert.equal(session.getSnapshot().error.code, 'permission_blocked');
  assert.equal(await session.openSettings(), true);
  assert.equal(reads, 1); // Opening Settings does not silently launch another search.
  session.retry();
  await flush();
  assert.equal(session.getSnapshot().error.code, 'services_disabled');
  services = true;
  session.retry();
  await flush();
  assert.equal(session.getSnapshot().status, 'success');
  assert.equal(reads, 3);
  assert.equal(checks, 2);
  session.dispose();
});

test('Échec d’ouverture des réglages : message sûr et nouvelle tentative possible', async () => {
  const { service } = fixture({ async getForegroundPermissionsAsync() { return blocked; } }, {
    async openSettings() { throw new Error(JSON.stringify(FIX)); },
  });
  const session = createSearchSession(async () => [pharmacy], service);
  session.search();
  await flush();
  assert.equal(await session.openSettings(), false);
  assert.ok(session.getSnapshot().settingsError.includes('Impossible d’ouvrir'));
  assert.ok(!session.getSnapshot().settingsError.includes(String(FIX.coords.latitude)));
  assert.equal(session.getSnapshot().settingsOpening, false);
  assert.equal(session.retry(), true);
  await flush();
  assert.equal(session.getSnapshot().error.code, 'permission_blocked');
  session.dispose();
});

test('Nouvelle localisation : ancienne fiche et ancienne précision immédiatement effacées', async () => {
  const pending = deferred();
  let index = 0;
  const service = { locate() { return ++index === 1 ? Promise.resolve({ position: FIX.coords, accuracy_m: 20, approximate: false }) : pending.promise; }, async openSettings() {} };
  const session = createSearchSession(async () => [pharmacy], service);
  session.search();
  await flush();
  assert.equal(session.getSnapshot().status, 'success');
  assert.deepEqual(session.getSnapshot().origin, { latitude: FIX.coords.latitude, longitude: FIX.coords.longitude });
  session.search();
  assert.equal(session.getSnapshot().status, 'locating');
  assert.deepEqual(session.getSnapshot().results, []);
  assert.equal(session.getSnapshot().location, null);
  assert.equal(session.getSnapshot().origin, null);
  pending.reject(new LocationError('unavailable'));
  await flush();
  assert.equal(session.getSnapshot().status, 'error');
  assert.deepEqual(session.getSnapshot().results, []);
  assert.equal(session.getSnapshot().origin, null);
  session.dispose();
});

test('Coordonnées absentes des erreurs et des logs applicatifs', async () => {
  const calls = [];
  const saved = { log: console.log, warn: console.warn, error: console.error, info: console.info, debug: console.debug };
  for (const key of Object.keys(saved)) console[key] = (...args) => calls.push(args);
  try {
    const { service } = fixture({ async getCurrentPositionAsync() { throw new Error(JSON.stringify(FIX)); } });
    await assert.rejects(() => service.locate(), error => {
      assert.ok(hasCode('unavailable')(error));
      assert.ok(!error.message.includes(String(FIX.coords.latitude)));
      return true;
    });
    const session = createSearchSession(async () => { throw new Error(JSON.stringify(FIX)); }, fixture().service);
    session.search();
    await flush();
    assert.ok(session.getSnapshot().error instanceof ApiError);
    assert.ok(!session.getSnapshot().error.message.includes(String(FIX.coords.latitude)));
    assert.equal(session.getSnapshot().origin, null);
    session.dispose();
  } finally {
    Object.assign(console, saved);
  }
  assert.deepEqual(calls, []);
});

test('Origine c2 : mémoire de la réussite seulement ; aucun stockage, log ou origine dans le lien de navigation', async () => {
  const writes = [], logs = [], urls = [];
  const savedStorage = new Map();
  const savedConsole = { log: console.log, warn: console.warn, error: console.error, info: console.info, debug: console.debug };
  for (const key of ['localStorage', 'sessionStorage']) {
    savedStorage.set(key, Object.getOwnPropertyDescriptor(globalThis, key));
    Object.defineProperty(globalThis, key, { configurable: true, value: {
      setItem(...args) { writes.push(args); throw new Error('Persistent storage forbidden'); },
      getItem() { throw new Error('Position history forbidden'); },
    } });
  }
  for (const key of Object.keys(savedConsole)) console[key] = (...args) => logs.push(args);
  let session;
  try {
    const response = deferred();
    session = createSearchSession(async () => response.promise, fixture().service);
    session.search();
    await flush();
    assert.equal(session.getSnapshot().status, 'loading');
    assert.equal(session.getSnapshot().origin, null);
    response.resolve([pharmacy]);
    await flush();
    assert.deepEqual(session.getSnapshot().origin, { latitude: FIX.coords.latitude, longitude: FIX.coords.longitude });
    const actions = createExternalActions(session.getSnapshot().results[0], async url => { urls.push(url); });
    assert.equal(await actions.run('navigate'), true);
    const url = new URL(urls[0]);
    assert.deepEqual([...url.searchParams.keys()], ['api', 'destination']);
    assert.equal(url.searchParams.get('destination'), `${pharmacy.latitude},${pharmacy.longitude}`);
    assert.equal(url.searchParams.has('origin'), false);
    for (const coordinate of [FIX.coords.latitude, FIX.coords.longitude]) {
      assert.ok(!url.href.includes(String(coordinate)));
    }
    session.dispose();
    assert.equal(session.getSnapshot().origin, null);
    const empty = createSearchSession(async () => [], fixture().service);
    empty.search();
    await flush();
    assert.equal(empty.getSnapshot().status, 'empty');
    assert.equal(empty.getSnapshot().origin, null);
    empty.dispose();
  } finally {
    session?.dispose();
    Object.assign(console, savedConsole);
    for (const [key, descriptor] of savedStorage) {
      if (descriptor) Object.defineProperty(globalThis, key, descriptor);
      else delete globalThis[key];
    }
  }
  assert.deepEqual(writes, []);
  assert.deepEqual(logs, []);
});

test('Garde de confidentialité : aucun logger ni stockage persistant dans le flux localisation/carte/navigation', () => {
  const path = require('node:path');
  const files = [
    'useLocation.ts', '../features/nearest/SearchProvider.tsx', '../api/client.ts',
    '../components/PharmacyMap.tsx', '../components/mapGeometry.ts',
    '../features/nearest/externalActions.ts', '../features/nearest/PharmacyCard.tsx',
    '../features/nearest/RouteDetails.tsx', '../features/nearest/routeFormatting.ts',
  ];
  const forbiddenModules = /(?:async-storage|secure-store|file-system|react-native-fs|mmkv|(?:node:)?fs(?:\/|$))/i;
  const forbiddenStorage = new Set(['localStorage', 'sessionStorage', 'AsyncStorage', 'SecureStore', 'FileSystem', 'MMKV', 'indexedDB']);
  for (const file of files) {
    const name = path.resolve(__dirname, file);
    const source = ts.createSourceFile(name, fs.readFileSync(name, 'utf8'), ts.ScriptTarget.Latest, true);
    function inspect(node) {
      if (ts.isStringLiteral(node) && forbiddenModules.test(node.text)) {
        assert.fail(`Persistent storage module forbidden in ${file}`);
      }
      if (ts.isIdentifier(node)) assert.ok(!forbiddenStorage.has(node.text), `Storage forbidden in ${file}`);
      if (ts.isPropertyAccessExpression(node) && ts.isIdentifier(node.expression)) {
        assert.notEqual(node.expression.text, 'console', `Application logging forbidden in ${file}`);
      }
      ts.forEachChild(node, inspect);
    }
    inspect(source);
  }
  // Expo Router receives paths only, never the real coordinates as route params.
  for (const file of ['../app/index.tsx', '../app/result.tsx']) {
    const name = path.resolve(__dirname, file);
    const source = ts.createSourceFile(name, fs.readFileSync(name, 'utf8'), ts.ScriptTarget.Latest, true);
    function inspectRoutes(node) {
      if (ts.isCallExpression(node) && ts.isPropertyAccessExpression(node.expression)
        && ts.isIdentifier(node.expression.expression) && node.expression.expression.text === 'router'
        && ['navigate', 'push', 'replace'].includes(node.expression.name.text)) {
        assert.ok(ts.isStringLiteral(node.arguments[0]), 'Coordinates or objects forbidden as route params');
        assert.ok(!node.arguments[0].text.includes('?'), 'Query params forbidden in these search routes');
      }
      ts.forEachChild(node, inspectRoutes);
    }
    inspectRoutes(source);
  }
});

test('Annulation avant permission : aucun résultat tardif ni appel API', async () => {
  const permission = deferred();
  const { service, calls } = fixture({ getForegroundPermissionsAsync() { return permission.promise; } });
  let apiCalls = 0;
  const session = createSearchSession(async () => { apiCalls++; return [pharmacy]; }, service);
  session.search();
  await flush();
  session.dispose();
  permission.resolve(granted);
  await flush();
  assert.equal(session.getSnapshot().status, 'idle');
  assert.equal(apiCalls, 0);
  assert.equal(calls.current, 0);
});
