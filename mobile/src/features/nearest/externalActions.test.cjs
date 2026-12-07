// Pure URL/state tests: the native opener is always replaced. No real dialer/call.
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const ts = require('typescript');

const oldLoader = require.extensions['.ts'];
require.extensions['.ts'] = (module, filename) => module._compile(ts.transpileModule(
  fs.readFileSync(filename, 'utf8'),
  { compilerOptions: { module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2022 } },
).outputText, filename);
test.after(() => {
  if (oldLoader) require.extensions['.ts'] = oldLoader;
  else delete require.extensions['.ts'];
});

const { buildCallUrl, buildNavigationUrl, createExternalActions } = require('./externalActions.ts');
const fictive = { phone: '0000000000', latitude: 33.6, longitude: -7.62 };
function deferred() {
  let resolve, reject;
  const promise = new Promise((yes, no) => { resolve = yes; reject = no; });
  return { promise, resolve, reject };
}

test('Composeur tel: : numéro fictif, espaces et séparateurs, jamais un appel direct', () => {
  assert.equal(buildCallUrl('0000000000'), 'tel:0000000000');
  assert.equal(buildCallUrl(' 00 00 (00)-00.00 '), 'tel:0000000000');
  assert.equal(buildCallUrl('+00 00 00 00 00'), 'tel:+0000000000');
});

test('Téléphone absent, vide ou espaces : aucune URL ni ouverture', async () => {
  for (const phone of [null, undefined, '', '  \t\n']) {
    assert.equal(buildCallUrl(phone), null);
    let calls = 0;
    const actions = createExternalActions({ ...fictive, phone }, async () => { calls++; });
    assert.equal(await actions.run('call'), false);
    assert.equal(calls, 0);
    assert.deepEqual(actions.getSnapshot(), { pending: null, error: null });
  }
});

test('Pas de paramètres, commande USSD ou autre schéma dans tel:', async () => {
  for (const phone of ['tel:0000000000', '*000#', '0000000000;123', '0000000000?x=1', 'abc', '---']) {
    assert.equal(buildCallUrl(phone), null);
    let calls = 0;
    const actions = createExternalActions({ ...fictive, phone }, async () => { calls++; });
    assert.equal(await actions.run('call'), false);
    assert.equal(calls, 0);
    assert.equal(actions.getSnapshot().error.value, phone);
    assert.equal(actions.getSnapshot().pending, null);
  }
});

test('Maps HTTPS universel : latitude PUIS longitude, virgule encodée, aucune origine ni clé', () => {
  const value = buildNavigationUrl(33.6, -7.62);
  assert.equal(value, 'https://www.google.com/maps/dir/?api=1&destination=33.6%2C-7.62');
  const url = new URL(value);
  assert.equal(url.protocol, 'https:');
  assert.equal(url.hostname, 'www.google.com');
  assert.equal(url.pathname, '/maps/dir/');
  assert.equal(url.searchParams.get('destination'), '33.6,-7.62');
  assert.deepEqual([...url.searchParams.keys()], ['api', 'destination']);
});

test('Maps : coordonnées limites et invalides', () => {
  for (const [lat, lon] of [[0, 0], [90, 180], [-90, -180]]) {
    assert.equal(new URL(buildNavigationUrl(lat, lon)).searchParams.get('destination'), `${lat},${lon}`);
  }
  for (const [lat, lon] of [[NaN, 0], [Infinity, 0], [0, -Infinity], [90.01, 0], [0, -180.01]]) {
    assert.equal(buildNavigationUrl(lat, lon), null);
  }
});

test('Succès : ouverture simulée, actions réutilisables sans attente du retour utilisateur', async () => {
  const urls = [];
  const actions = createExternalActions(fictive, async url => { urls.push(url); });
  assert.equal(await actions.run('call'), true);
  assert.equal(await actions.run('navigate'), true);
  assert.deepEqual(urls, ['tel:0000000000', buildNavigationUrl(33.6, -7.62)]);
  assert.deepEqual(actions.getSnapshot(), { pending: null, error: null });
});

test('Échec du composeur : message fixe et numéro à copier, puis nouvelle tentative possible', async () => {
  let attempt = 0;
  const actions = createExternalActions(fictive, async () => {
    if (++attempt === 1) throw new Error('PRIVATE_NATIVE_ERROR');
  });
  assert.equal(await actions.run('call'), false);
  assert.match(actions.getSnapshot().error.message, /composeur/);
  assert.equal(actions.getSnapshot().error.value, '0000000000');
  assert.ok(!JSON.stringify(actions.getSnapshot()).includes('PRIVATE_NATIVE_ERROR'));
  assert.equal(actions.getSnapshot().pending, null);
  assert.equal(await actions.run('call'), true);
  assert.equal(actions.getSnapshot().error, null);
});

test('Échec Maps/navigateur : lien complet récupérable, puis nouvel essai possible', async () => {
  let fail = true;
  const actions = createExternalActions(fictive, async () => { if (fail) throw new Error('No browser'); });
  assert.equal(await actions.run('navigate'), false);
  assert.match(actions.getSnapshot().error.message, /Google Maps ou le navigateur/);
  assert.equal(actions.getSnapshot().error.value, buildNavigationUrl(33.6, -7.62));
  assert.equal(actions.getSnapshot().pending, null);
  fail = false;
  assert.equal(await actions.run('navigate'), true);
});

test('Double appui : une seule ouverture, même entre Appeler et Naviguer', async () => {
  const opening = deferred();
  let calls = 0;
  const actions = createExternalActions(fictive, () => { calls++; return opening.promise; });
  const first = actions.run('call');
  assert.equal(actions.getSnapshot().pending, 'call');
  assert.equal(await actions.run('call'), false);
  assert.equal(await actions.run('navigate'), false);
  assert.equal(calls, 1);
  opening.resolve();
  assert.equal(await first, true);
  assert.equal(actions.getSnapshot().pending, null);
});

test('Retour dans l’application : déverrouiller et ignorer l’échec tardif de l’ancienne ouverture', async () => {
  const old = deferred(), next = deferred();
  let count = 0;
  const actions = createExternalActions(fictive, () => (++count === 1 ? old.promise : next.promise));
  const first = actions.run('call');
  actions.releasePending();
  assert.equal(actions.getSnapshot().pending, null);
  const second = actions.run('navigate');
  old.reject(new Error('Old failure after return'));
  assert.equal(await first, false);
  assert.equal(actions.getSnapshot().pending, 'navigate');
  assert.equal(actions.getSnapshot().error, null);
  next.resolve();
  assert.equal(await second, true);
  assert.equal(await actions.run('call'), true);
});

test('Échec reçu au retour, sans nouvelle action : message récupérable et boutons disponibles', async () => {
  const opening = deferred();
  const actions = createExternalActions(fictive, () => opening.promise);
  const pending = actions.run('call');
  actions.releasePending();
  opening.reject(new Error('Native cancellation'));
  assert.equal(await pending, false);
  assert.equal(actions.getSnapshot().pending, null);
  assert.equal(actions.getSnapshot().error.value, '0000000000');
});

test('Nouvelle fiche : aucune erreur héritée, même si l’ancienne ouverture finit plus tard', async () => {
  const late = deferred();
  const old = createExternalActions(fictive, () => late.promise);
  const first = old.run('navigate');
  old.releasePending();
  const next = createExternalActions({ ...fictive }, async () => {});
  late.reject(new Error('Old result'));
  await first;
  assert.deepEqual(next.getSnapshot(), { pending: null, error: null });
  assert.equal(await next.run('navigate'), true);
});

test('Au lancement d’une autre action, effacer immédiatement le message précédent', async () => {
  const next = deferred();
  let count = 0;
  const actions = createExternalActions(fictive, () => {
    if (++count === 1) return Promise.reject(new Error('Failure'));
    return next.promise;
  });
  await actions.run('call');
  assert.ok(actions.getSnapshot().error);
  const second = actions.run('navigate');
  assert.equal(actions.getSnapshot().error, null);
  next.resolve();
  await second;
});

const { buildShareText, buildWhatsAppUrl } = require('./externalActions.ts');

test('WhatsApp : lien wa.me, message encodé, rien sans texte', () => {
  const url = buildWhatsAppUrl('Pharmacie Al Amal, 1,40 km — https://x.test/?a=1&b=2');
  assert.ok(url.startsWith('https://wa.me/?text='));
  assert.equal(new URL(url).searchParams.get('text'), 'Pharmacie Al Amal, 1,40 km — https://x.test/?a=1&b=2');
  assert.ok(!url.includes(' ') && !url.includes('&b=2'));
  for (const value of [null, undefined, '', '   ']) assert.equal(buildWhatsAppUrl(value), null);
});

test('WhatsApp : texte partagé = nom, distance, adresse et lien Google Maps', () => {
  const text = buildShareText({ name: 'Pharmacie Al Amal', address: '12 rue Test', latitude: 33.6, longitude: -7.62 }, '1,40 km');
  assert.equal(text, 'Pharmacie ouverte : Pharmacie Al Amal, 1,40 km. Adresse : 12 rue Test. '
    + 'Itinéraire : https://www.google.com/maps/dir/?api=1&destination=33.6%2C-7.62');
  assert.ok(!buildShareText({ name: 'A', address: '  ', latitude: 33.6, longitude: -7.62 }, '1 m').includes('Adresse'));
  assert.ok(!buildShareText({ name: 'A', address: 'x', latitude: 99, longitude: 0 }, '1 m').includes('Itinéraire'));
});

test('WhatsApp : ouverture par le lien wa.me, texte invalide ignoré, erreur copiable', async () => {
  const opened = [];
  const actions = createExternalActions(fictive, async (url) => { opened.push(url); });
  assert.equal(await actions.run('whatsapp', ''), false);
  assert.equal(await actions.run('whatsapp'), false);
  assert.deepEqual(opened, []);
  assert.equal(await actions.run('whatsapp', 'Bonjour'), true);
  assert.deepEqual(opened, ['https://wa.me/?text=Bonjour']);

  const failing = createExternalActions(fictive, async () => { throw new Error('no app'); });
  assert.equal(await failing.run('whatsapp', 'Bonjour'), false);
  assert.match(failing.getSnapshot().error.message, /WhatsApp/);
  assert.equal(failing.getSnapshot().error.value, 'Bonjour');
  assert.equal(failing.getSnapshot().pending, null);
});
