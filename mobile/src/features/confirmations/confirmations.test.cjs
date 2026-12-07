const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const http = require('node:http');
const ts = require('typescript');

const originalUrl = process.env.EXPO_PUBLIC_API_URL;
const previousLoader = require.extensions['.ts'];
require.extensions['.ts'] = (module, filename) => {
  const output = ts.transpileModule(fs.readFileSync(filename, 'utf8'), {
    compilerOptions: { module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2022 },
  }).outputText;
  module._compile(output, filename);
};

const { ApiError, getCoverage, getDistrictCoverage, getOpenNow, getRecentConfirmations, getReinforcements, sendConfirmation } =
  require('../../api/client.ts');

test.afterEach(() => {
  if (originalUrl === undefined) delete process.env.EXPO_PUBLIC_API_URL;
  else process.env.EXPO_PUBLIC_API_URL = originalUrl;
});

test.after(() => {
  if (previousLoader) require.extensions['.ts'] = previousLoader;
  else delete require.extensions['.ts'];
});

async function withServer(handler, run) {
  const server = http.createServer(handler);
  await new Promise((resolve) => server.listen(0, '127.0.0.1', resolve));
  process.env.EXPO_PUBLIC_API_URL = `http://127.0.0.1:${server.address().port}`;
  try {
    await run();
  } finally {
    server.closeAllConnections();
    await new Promise((resolve) => server.close(resolve));
  }
}

function respond(response, body, status = 200) {
  response.writeHead(status, { 'Content-Type': 'application/json' });
  response.end(JSON.stringify(body));
}

test('confirmation list and recent reports use the shared API endpoints', async () => {
  await withServer((request, response) => {
    const url = new URL(request.url, 'http://localhost');
    if (url.pathname === '/open-now') {
      respond(response, [{ id: 1, name: 'Test', address: 'Casablanca', phone: null,
        last_status: 'open', last_confirmed_at: null, minutes_ago: 3 }]);
      return;
    }
    if (url.pathname === '/confirmations/recent') {
      assert.equal(url.searchParams.get('limit'), '8');
      respond(response, [{ id: 4, name: 'Test', status: 'closed', confirmed_at: '2026-12-03T19:00:00Z', minutes_ago: 2 }]);
      return;
    }
    response.writeHead(404).end();
  }, async () => {
    assert.equal((await getOpenNow())[0].minutes_ago, 3);
    assert.equal((await getRecentConfirmations(8))[0].status, 'closed');
  });
});

test('confirmation send accepts 202 and sends only the agreed fields (anonymous reporter id, no position)', async () => {
  await withServer((request, response) => {
    assert.equal(request.method, 'POST');
    assert.equal(new URL(request.url, 'http://localhost').pathname, '/confirmations');
    let body = '';
    request.setEncoding('utf8');
    request.on('data', chunk => { body += chunk; });
    request.on('end', () => {
      const sent = JSON.parse(body);
      assert.deepEqual(Object.keys(sent).sort(), ['pharmacy_id', 'reporter_id', 'status']);
      assert.equal(sent.pharmacy_id, 7);
      assert.equal(sent.status, 'closed');
      assert.match(sent.reporter_id, /^[A-Za-z0-9_-]{8,64}$/);
      respond(response, { event_id: 'demo-event', status: 'closed' }, 202);
    });
  }, async () => {
    assert.deepEqual(await sendConfirmation(7, 'closed'),
      { event_id: 'demo-event', status: 'closed', verified: false, distance_m: null });
  });
});

test('the reporter id stays the same for every report of one launch', async () => {
  const ids = [];
  await withServer((request, response) => {
    let body = '';
    request.setEncoding('utf8');
    request.on('data', chunk => { body += chunk; });
    request.on('end', () => {
      ids.push(JSON.parse(body).reporter_id);
      respond(response, { event_id: 'e', status: 'open' }, 202);
    });
  }, async () => {
    await sendConfirmation(1, 'open');
    await sendConfirmation(2, 'closed');
  });
  assert.equal(ids.length, 2);
  assert.equal(ids[0], ids[1]);
});

test('verified send: the position goes in the request, the distance comes back', async () => {
  await withServer((request, response) => {
    let body = '';
    request.setEncoding('utf8');
    request.on('data', chunk => { body += chunk; });
    request.on('end', () => {
      const sent = JSON.parse(body);
      assert.equal(sent.verify_location, true);
      assert.equal(sent.latitude, 33.59);
      assert.equal(sent.longitude, -7.63);
      respond(response, { event_id: 'e', status: 'open', verified: true, distance_m: 42 }, 202);
    });
  }, async () => {
    assert.deepEqual(
      await sendConfirmation(7, 'open', undefined, { verify: true, position: { latitude: 33.59, longitude: -7.63 } }),
      { event_id: 'e', status: 'open', verified: true, distance_m: 42 });
  });
});

test('a verified answer without distance is an invalid response', async () => {
  await withServer((_request, response) => {
    respond(response, { event_id: 'e', status: 'open', verified: true }, 202);
  }, async () => {
    await assert.rejects(() => sendConfirmation(7, 'open'), (error) =>
      error instanceof ApiError && error.code === 'invalid_response');
  });
});

test('403 too_far becomes a dedicated error carrying the distance and the radius', async () => {
  await withServer((_request, response) => {
    respond(response, { detail: { code: 'too_far', distance_m: 4811, radius_m: 300, message: 'x' } }, 403);
  }, async () => {
    await assert.rejects(() => sendConfirmation(7, 'open'), (error) =>
      error instanceof ApiError && error.code === 'too_far' && error.status === 403
      && error.details.distance_m === 4811 && error.details.radius_m === 300);
  });
});

test('422 location_required becomes a dedicated error', async () => {
  await withServer((_request, response) => {
    respond(response, { detail: { code: 'location_required', message: 'x' } }, 422);
  }, async () => {
    await assert.rejects(() => sendConfirmation(7, 'open'), (error) =>
      error instanceof ApiError && error.code === 'location_required');
  });
});

test('other 403/422/404 answers stay generic: no server text is exposed', async () => {
  for (const [status, body] of [[403, { detail: 'secret server text' }], [422, { detail: [{ msg: 'secret' }] }],
    [404, { detail: 'Pharmacie inconnue.' }], [403, { detail: { code: 'too_far', distance_m: 'x', radius_m: 1 } }]]) {
    await withServer((_request, response) => { respond(response, body, status); }, async () => {
      await assert.rejects(() => sendConfirmation(7, 'open'), (error) =>
        error instanceof ApiError && error.code === 'http' && !error.message.includes('secret') && error.details === undefined);
    });
  }
  await withServer((_request, response) => { response.writeHead(403).end('not json'); }, async () => {
    await assert.rejects(() => sendConfirmation(7, 'open'), (error) => error instanceof ApiError && error.code === 'http');
  });
});

test('district coverage and reinforcement responses are validated', async () => {
  const district = { id: 1, name: 'Anfa', area_km2: 25.9, covered_pct: 88.1, open_pharmacies: 1, total_pharmacies: 3 };
  const reco = { rank: 1, id: 4, name: 'Pharmacie X', address: 'Adresse', district: null, lat: 33.5, lon: -7.6,
    gain_pct: 13.5, covered_pct_after: 64.8 };
  await withServer((request, response) => {
    const url = new URL(request.url, 'http://localhost');
    if (url.pathname === '/coverage/districts') {
      assert.equal(url.searchParams.get('radius_km'), '3');
      respond(response, { radius_m: 3000, approximate: true, districts: [district] });
    } else if (url.pathname === '/coverage/reinforcements') {
      assert.equal(url.searchParams.get('count'), '3');
      respond(response, { radius_m: 3000, current_covered_pct: 51.4, final_covered_pct: 64.9, recommendations: [reco] });
    } else response.writeHead(404).end();
  }, async () => {
    const districts = await getDistrictCoverage();
    assert.equal(districts.approximate, true);
    assert.equal(districts.districts[0].name, 'Anfa');
    const reinforcement = await getReinforcements();
    assert.equal(reinforcement.recommendations[0].gain_pct, 13.5);
  });

  await withServer((_request, response) => {
    respond(response, { radius_m: 3000, approximate: true, districts: [{ ...district, covered_pct: 140 }] });
  }, async () => {
    await assert.rejects(() => getDistrictCoverage(), (error) => error.code === 'invalid_response');
  });
  await withServer((_request, response) => {
    respond(response, { radius_m: 3000, current_covered_pct: 51.4, final_covered_pct: 64.9,
      recommendations: [{ ...reco, lat: 400 }] });
  }, async () => {
    await assert.rejects(() => getReinforcements(), (error) => error.code === 'invalid_response');
  });
});

test('coverage response validates GeoJSON coordinates before map rendering', async () => {
  const geometry = { type: 'Polygon', coordinates: [[[-7.6, 33.5], [-7.5, 33.5], [-7.5, 33.6], [-7.6, 33.5]]] };
  await withServer((_request, response) => {
    respond(response, {
      radius_m: 3000, open_count: 1, covered_pct: 60, uncovered_pct: 40,
      covered: geometry, uncovered: null,
      open_pharmacies: [{ id: 1, name: 'Test', lat: 33.55, lon: -7.55 }],
    });
  }, async () => {
    const coverage = await getCoverage();
    assert.equal(coverage.radius_m, 3000);
    assert.equal(coverage.covered?.type, 'Polygon');
  });

  await withServer((_request, response) => {
    respond(response, {
      radius_m: 3000, open_count: 1, covered_pct: 60, uncovered_pct: 40,
      covered: { type: 'Polygon', coordinates: [[[400, 33.5], [401, 33.5], [400, 33.5]]] },
      uncovered: null, open_pharmacies: [],
    });
  }, async () => {
    await assert.rejects(() => getCoverage(), (error) =>
      error instanceof ApiError && error.code === 'invalid_response');
  });
});
