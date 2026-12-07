// Node's built-in runner and the existing TypeScript compiler; no test dependency.
// These checks exercise HTTP and session state, not native screen rendering.
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const http = require('node:http');
const ts = require('typescript');

const previousLoaders = new Map();
for (const extension of ['.ts', '.tsx']) {
  previousLoaders.set(extension, require.extensions[extension]);
  require.extensions[extension] = (module, filename) => {
    const output = ts.transpileModule(fs.readFileSync(filename, 'utf8'), {
      compilerOptions: { module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2022, jsx: ts.JsxEmit.ReactJSX },
    }).outputText;
    module._compile(output, filename);
  };
}

const { ApiError, getNearest, getHealth, REQUEST_TIMEOUT_MS } = require('../../api/client.ts');
const { createSearchSession: createSession, DEMO_POSITION } = require('./SearchProvider.tsx');
// The existing search tests never contact OSRM, including after a successful search.
const createSearchSession = (fetchNearest, locations) => createSession(fetchNearest, locations,
  async () => ({ status: 'no_route', profile: 'driving', distance_m: null, duration_s: null, geometry: null }));
const originalUrl = process.env.EXPO_PUBLIC_API_URL;

test.afterEach(() => {
  if (originalUrl === undefined) delete process.env.EXPO_PUBLIC_API_URL;
  else process.env.EXPO_PUBLIC_API_URL = originalUrl;
});
test.after(() => {
  for (const [extension, loader] of previousLoaders) {
    if (loader) require.extensions[extension] = loader;
    else delete require.extensions[extension];
  }
});

function pharmacy(id) {
  return { id, name: `Fictive ${id}`, address: 'Adresse fictive', phone: id === 1 ? null : '0000000000',
    latitude: 33.6, longitude: -7.62, distance_m: 1100 + id,
    has_active_24h_duty: true, last_status: id === 2 ? 'open' : null,
    last_confirmed_at: id === 2 ? '2026-11-29T22:00:00.123456Z' : null, minutes_ago: id === 2 ? 3 : null,
    closed_reports: id === 3 ? 1 : 0 };
}
function deferred() {
  let resolve, reject;
  const promise = new Promise((yes, no) => { resolve = yes; reject = no; });
  return { promise, resolve, reject };
}
const flush = () => new Promise((resolve) => setImmediate(resolve));
const hasCode = (code) => (error) => error instanceof ApiError && error.code === code;
function assertState(session, status, results = []) {
  assert.equal(session.getSnapshot().status, status);
  assert.deepEqual(session.getSnapshot().results, results);
}

async function serverWith(handler, run) {
  const server = http.createServer(handler);
  await new Promise((resolve) => server.listen(0, '127.0.0.1', resolve));
  process.env.EXPO_PUBLIC_API_URL = `http://127.0.0.1:${server.address().port}`;
  try { await run(server); }
  finally {
    server.closeAllConnections();
    await new Promise((resolve) => server.close(resolve));
  }
}
function json(response, value, status = 200) {
  response.writeHead(status, { 'Content-Type': 'application/json' });
  response.end(JSON.stringify(value));
}

test('URL non configurée : erreur dédiée, avant toute connexion', async () => {
  delete process.env.EXPO_PUBLIC_API_URL;
  await assert.rejects(() => getNearest(DEMO_POSITION), hasCode('missing_url'));
});

test('URL invalide : erreur distincte de la panne réseau', async () => {
  for (const url of ['incorrect', 'ftp://localhost', 'http://user:password@localhost']) {
    process.env.EXPO_PUBLIC_API_URL = url;
    await assert.rejects(() => getNearest(DEMO_POSITION), hasCode('invalid_url'));
  }
});

test('HTTP réel : position de démo, filtre open et trois réponses au maximum', async () => {
  await serverWith((request, response) => {
    const url = new URL(request.url, 'http://localhost');
    assert.equal(url.pathname, '/api/pharmacies/nearest');
    assert.equal(url.searchParams.get('lat'), String(DEMO_POSITION.latitude));
    assert.equal(url.searchParams.get('lon'), String(DEMO_POSITION.longitude));
    assert.equal(url.searchParams.get('filter'), 'open');
    json(response, [1, 2, 3, 4].map(pharmacy));
  }, async () => {
    const rows = await getNearest(DEMO_POSITION);
    assert.deepEqual(rows.map((row) => row.id), [1, 2, 3]);
    assert.equal(rows[0].phone, null);
    assert.equal(rows[1].last_confirmed_at, '2026-11-29T22:00:00.123456Z');
  });
});

test('HTTP 503 : indisponibilité distincte et aucun détail serveur exposé', async () => {
  await serverWith((_request, response) => json(response, { detail: 'PRIVATE_TEST_DETAIL' }, 503), async () => {
    await assert.rejects(() => getNearest(DEMO_POSITION), (error) => {
      assert.equal(error.code, 'unavailable');
      assert.equal(error.status, 503);
      assert.ok(!error.message.includes('PRIVATE_TEST_DETAIL'));
      return true;
    });
  });
});

test('API inaccessible : erreur réseau distincte du 503', async () => {
  let closedUrl;
  await serverWith((_request, response) => json(response, []), async () => {
    closedUrl = process.env.EXPO_PUBLIC_API_URL;
  });
  process.env.EXPO_PUBLIC_API_URL = closedUrl;
  await assert.rejects(() => getNearest(DEMO_POSITION), hasCode('network'));
});

test('Une réponse HTTP qui répète les coordonnées ne les expose pas dans l’erreur', async () => {
  const position = { latitude: 12.345678, longitude: -45.678912 };
  await serverWith((request, response) => json(response, { detail: request.url }, 422), async () => {
    await assert.rejects(() => getNearest(position), error => {
      assert.equal(error.code, 'http');
      for (const coordinate of Object.values(position)) {
        assert.ok(!String(error).includes(String(coordinate)));
        assert.ok(!JSON.stringify(error).includes(String(coordinate)));
      }
      return true;
    });
  });
});

test('HTTP réel : délai de huit secondes dépassé', { timeout: 20000 }, async () => {
  await serverWith(() => { /* Deliberately keep the response open. */ }, async () => {
    const start = Date.now();
    await assert.rejects(() => getNearest(DEMO_POSITION), hasCode('timeout'));
    assert.ok(Date.now() - start >= REQUEST_TIMEOUT_MS - 50);
  });
});

test('Liste vide : réponse valide, pas une erreur', async () => {
  await serverWith((_request, response) => json(response, []), async () => {
    assert.deepEqual(await getNearest(DEMO_POSITION), []);
  });
});

test('Réponse mal formée : aucune fiche partiellement définie', async () => {
  await serverWith((_request, response) => json(response, [{ id: 1 }]), async () => {
    await assert.rejects(() => getNearest(DEMO_POSITION), hasCode('invalid_response'));
  });
});

test('/health reste utilisable avec le client partagé', async () => {
  await serverWith((request, response) => {
    assert.equal(request.url, '/health');
    json(response, { status: 'ok' });
  }, async () => assert.deepEqual(await getHealth(), { status: 'ok' }));
});

test('Session : pas de recherche automatique, une seule requête pour deux appels simultanés', async () => {
  const request = deferred();
  let calls = 0;
  const session = createSearchSession((position) => {
    calls += 1;
    assert.equal(position, DEMO_POSITION);
    return request.promise;
  });
  assert.equal(session.getSnapshot().status, 'idle');
  assert.equal(calls, 0);
  assert.equal(session.searchDemo(), true);
  assert.equal(session.searchDemo(), false);
  assertState(session, 'loading');
  await flush();
  assert.equal(calls, 1);
  request.resolve([1, 2, 3, 4].map(pharmacy));
  await flush();
  assert.equal(session.getSnapshot().status, 'success');
  assert.deepEqual(session.getSnapshot().results.map((row) => row.id), [1, 2, 3]);
  session.dispose();
});

test('Session : ancien résultat effacé pendant la recherche, après échec et au retry', async () => {
  const requests = [deferred(), deferred(), deferred()];
  let index = 0;
  const session = createSearchSession(() => requests[index++].promise);
  session.searchDemo();
  await flush();
  requests[0].resolve([pharmacy(1)]);
  await flush();
  assert.equal(session.getSnapshot().results[0].id, 1);
  session.searchDemo();
  assertState(session, 'loading');
  await flush();
  requests[1].reject(new ApiError('unavailable', 503));
  await flush();
  assert.equal(session.getSnapshot().status, 'error');
  assert.deepEqual(session.getSnapshot().results, []);
  session.searchDemo();
  assertState(session, 'loading');
  await flush();
  requests[2].resolve([pharmacy(2)]);
  await flush();
  assert.equal(session.getSnapshot().results[0].id, 2);
  session.dispose();
});

test('Session : aucun résultat est un état empty, sans erreur', async () => {
  const session = createSearchSession(async () => []);
  session.searchDemo();
  await flush();
  assertState(session, 'empty');
  session.dispose();
});

test('Session démontée : annulation et réponse tardive ignorée', async () => {
  const old = deferred();
  let signal;
  const session = createSearchSession((_position, currentSignal) => { signal = currentSignal; return old.promise; });
  session.searchDemo();
  await flush();
  session.dispose();
  assert.ok(signal.aborted);
  old.resolve([pharmacy(1)]);
  await flush();
  assertState(session, 'idle');
});
