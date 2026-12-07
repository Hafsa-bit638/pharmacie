// Messages, pop-ups and the demo switch of a report. No network, no device: every dependency is injected.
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

const { ApiError } = require('../../api/client.ts');
const { createReporterId, getReporterId } = require('../../api/reporter.ts');
const { LocationError } = require('../../hooks/useLocation.ts');
const { feedbackForError, feedbackForSent } = require('./reportFeedback.ts');
const { submitReport } = require('./submitReport.ts');
const { verificationStore } = require('./verificationStore.ts');

const POSITION = { latitude: 33.59, longitude: -7.63 };
const tooFar = () => new ApiError('too_far', 403, undefined, { distance_m: 4811, radius_m: 300 });
const answer = (overrides = {}) => ({ event_id: 'e', status: 'open', verified: false, distance_m: null, ...overrides });

function deps({ send, locate } = {}) {
  const calls = { send: [], locate: 0 };
  return {
    calls,
    send: async (...args) => { calls.send.push(args); return (send ?? (() => answer()))(args, calls); },
    locate: async () => { calls.locate++; return (locate ?? (() => ({ position: POSITION })))(); },
  };
}

test('unverified success: message in the page, no pop-up', () => {
  const feedback = feedbackForSent(answer());
  assert.deepEqual([feedback.kind, feedback.popup, feedback.title], ['sent', false, 'Signalement transmis']);
  assert.equal(feedback.message, 'Signalement transmis. Il sera pris en compte après traitement.');
});

test('verified success: pop-up with the distance', () => {
  const feedback = feedbackForSent(answer({ verified: true, distance_m: 42 }));
  assert.deepEqual([feedback.kind, feedback.popup, feedback.title], ['sent', true, 'Signalement vérifié']);
  assert.equal(feedback.message, 'Vous êtes à 42 m de la pharmacie. Votre signalement a été transmis.');
});

test('a closed report explains that several different people are needed', () => {
  assert.match(feedbackForSent(answer({ status: 'closed' })).message, /plusieurs signalements « fermée » de personnes différentes/);
  assert.doesNotMatch(feedbackForSent(answer({ status: 'open' })).message, /plusieurs signalements/);
});

test('too far: refusal pop-up with the distance and the allowed radius', () => {
  const feedback = feedbackForError(tooFar());
  assert.deepEqual([feedback.kind, feedback.popup, feedback.title], ['refused', true, 'Signalement refusé']);
  assert.equal(feedback.message,
    'Vous êtes à 4,81 km de la pharmacie. Il faut être à moins de 300 m pour signaler son état.');
});

test('no position: the "Position nécessaire" pop-up, for the device and for the server', () => {
  for (const error of [new LocationError('permission_denied'), new LocationError('location_timeout'),
    new ApiError('location_required', 422)]) {
    const feedback = feedbackForError(error);
    assert.deepEqual([feedback.kind, feedback.popup, feedback.title], ['refused', true, 'Position nécessaire']);
    assert.equal(feedback.message, 'Activez la localisation pour vérifier votre signalement.');
  }
});

test('other failures stay inline and never leak server text', () => {
  const network = feedbackForError(new ApiError('network'));
  assert.deepEqual([network.kind, network.popup], ['error', false]);
  assert.match(network.message, /Impossible de joindre l’API/);
  assert.equal(feedbackForError(new Error('secret')).message, 'Le signalement n’a pas pu être envoyé.');
});

test('switch OFF: one request without position, no device location, no pop-up', async () => {
  const d = deps();
  const outcome = await submitReport(7, 'open', false, d);
  assert.deepEqual([outcome.sent, outcome.popup, outcome.kind], [true, false, 'sent']);
  assert.equal(d.calls.locate, 0);
  assert.deepEqual(d.calls.send, [[7, 'open', undefined, {}]]);
});

test('switch ON near the pharmacy: real position sent, "vérifié" pop-up', async () => {
  const d = deps({ send: () => answer({ verified: true, distance_m: 42 }) });
  const outcome = await submitReport(7, 'open', true, d);
  assert.deepEqual([outcome.sent, outcome.popup, outcome.title], [true, true, 'Signalement vérifié']);
  assert.deepEqual(d.calls.send, [[7, 'open', undefined, { verify: true, position: POSITION }]]);
});

test('switch ON too far: refusal pop-up, nothing sent after it, no retry', async () => {
  const d = deps({ send: () => { throw tooFar(); } });
  const outcome = await submitReport(7, 'closed', true, d);
  assert.deepEqual([outcome.sent, outcome.popup, outcome.title], [false, true, 'Signalement refusé']);
  assert.equal(d.calls.send.length, 1);
});

test('switch ON but the position is refused: nothing is sent to the server', async () => {
  const d = deps({ locate: () => { throw new LocationError('permission_denied'); } });
  const outcome = await submitReport(7, 'open', true, d);
  assert.deepEqual([outcome.sent, outcome.popup, outcome.title], [false, true, 'Position nécessaire']);
  assert.equal(d.calls.send.length, 0);
});

test('server in production mode: location asked once, request repeated once with verification', async () => {
  let attempt = 0;
  const d = deps({ send: () => {
    attempt++;
    if (attempt === 1) throw new ApiError('location_required', 422);
    return answer({ verified: true, distance_m: 12 });
  } });
  const outcome = await submitReport(7, 'open', false, d);
  assert.deepEqual([outcome.sent, outcome.popup, outcome.title], [true, true, 'Signalement vérifié']);
  assert.equal(d.calls.locate, 1);
  assert.deepEqual(d.calls.send, [[7, 'open', undefined, {}], [7, 'open', undefined, { verify: true, position: POSITION }]]);
});

test('server in production mode and the position is refused: one request only', async () => {
  const d = deps({ send: () => { throw new ApiError('location_required', 422); },
    locate: () => { throw new LocationError('services_disabled'); } });
  const outcome = await submitReport(7, 'open', false, d);
  assert.deepEqual([outcome.sent, outcome.popup, outcome.title], [false, true, 'Position nécessaire']);
  assert.equal(d.calls.send.length, 1);
});

test('a network error is reported inline and not retried', async () => {
  const d = deps({ send: () => { throw new ApiError('network'); } });
  const outcome = await submitReport(7, 'open', false, d);
  assert.deepEqual([outcome.sent, outcome.popup, outcome.kind], [false, false, 'error']);
  assert.equal(d.calls.send.length, 1);
});

test('the demo switch is shared, notifies once per change and survives unmounting', () => {
  let calls = 0;
  const unsubscribe = verificationStore.subscribe(() => { calls++; });
  assert.equal(verificationStore.get(), false);
  verificationStore.set(true);
  verificationStore.set(true);
  assert.equal(verificationStore.get(), true);
  assert.equal(calls, 1);
  unsubscribe();
  verificationStore.set(false);
  assert.equal(calls, 1);
  assert.equal(verificationStore.get(), false);
});

test('reporter id: random, URL-safe, long enough, stable during a launch', () => {
  assert.match(createReporterId(), /^[A-Za-z0-9_-]{8,64}$/);
  assert.notEqual(createReporterId(), createReporterId());
  assert.match(createReporterId(() => 0), /^app-a{20}$/);
  assert.match(createReporterId(() => 0.999999), /^app-9{20}$/);
  assert.equal(getReporterId(), getReporterId());
});
