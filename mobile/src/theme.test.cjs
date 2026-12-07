const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const ts = require('typescript');

const previous = require.extensions['.ts'];
require.extensions['.ts'] = (module, filename) => module._compile(ts.transpileModule(
  fs.readFileSync(filename, 'utf8'), { compilerOptions: { module: ts.ModuleKind.CommonJS } },
).outputText, filename);
test.after(() => { if (previous) require.extensions['.ts'] = previous; else delete require.extensions['.ts']; });
const tokens = require('./theme.ts');
const { colors, typography } = tokens;

function luminance(hex) {
  const rgb = [1, 3, 5].map(i => parseInt(hex.slice(i, i + 2), 16) / 255)
    .map(v => v <= 0.04045 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4);
  return rgb.reduce((sum, v, i) => sum + v * [0.2126, 0.7152, 0.0722][i], 0);
}
function contrast(a, b) {
  const [low, high] = [luminance(a), luminance(b)].sort((x, y) => x - y);
  return (high + 0.05) / (low + 0.05);
}
const pairs = [
  ['Texte principal / blanc', 'text', 'surface', 4.5],
  ['Texte secondaire / blanc', 'secondaryText', 'surface', 4.5],
  ['Texte secondaire / fond écran', 'secondaryText', 'background', 4.5],
  ['Liens, distance, bouton secondaire / blanc', 'primary', 'surface', 4.5],
  ['Bouton principal blanc / vert', 'surface', 'primary', 4.5],
  ['Bouton principal appuyé', 'surface', 'primaryPressed', 4.5],
  ['Bouton secondaire appuyé', 'primary', 'primarySoft', 4.5],
  ['Texte désactivé / fond désactivé', 'disabledText', 'disabledBackground', 4.5],
  ['Erreur / fond erreur', 'error', 'errorSurface', 4.5],
  ['Erreur / blanc', 'error', 'surface', 4.5],
  ['Erreur / fond écran', 'error', 'background', 4.5],
  ['Légende position réelle / blanc', 'mapRealPosition', 'surface', 4.5],
  ['Légende position démo / blanc', 'mapDemoPosition', 'surface', 4.5],
  ['Texte / attente carte', 'secondaryText', 'mapBackground', 4.5],
  ['Repère réel / attente carte', 'mapRealPosition', 'mapBackground', 3],
  ['Repère démo / attente carte', 'mapDemoPosition', 'mapBackground', 3],
  ['Pharmacie / attente carte', 'primary', 'mapBackground', 3],
  ['Tracé / contour blanc', 'primary', 'surface', 3],
];

test('Contrastes calculés des textes, liens, erreurs, états désactivés et couleurs de carte', () => {
  for (const [label, front, back, minimum] of pairs) {
    const ratio = contrast(colors[front], colors[back]);
    assert.ok(ratio >= minimum, `${label}: ${ratio.toFixed(3)} < ${minimum}`);
    process.stdout.write(`Contraste ${label}: ${colors[front]} / ${colors[back]} = ${ratio.toFixed(3)}:1\n`);
  }
  // Informational, not a claim that moving map tiles or adjacent marker colors pass.
  process.stdout.write(`Information repère réel/pharmacie: ${contrast(colors.mapRealPosition, colors.primary).toFixed(3)}:1\n`);
  process.stdout.write(`Information repère démo/pharmacie: ${contrast(colors.mapDemoPosition, colors.primary).toFixed(3)}:1\n`);
});

function source(relative) {
  const file = path.join(__dirname, relative);
  return ts.createSourceFile(file, fs.readFileSync(file, 'utf8'), ts.ScriptTarget.Latest, true, ts.ScriptKind.TSX);
}
function styles(relative) {
  let expression;
  const file = source(relative);
  function visit(node) {
    if (ts.isCallExpression(node) && node.expression.getText(file) === 'StyleSheet.create') expression = node.arguments[0];
    ts.forEachChild(node, visit);
  }
  visit(file);
  assert.ok(expression, `StyleSheet missing in ${relative}`);
  return vm.runInNewContext(`(${expression.getText(file)})`, tokens);
}
const components = ['app/index.tsx', 'app/result.tsx', 'features/nearest/PharmacyCard.tsx',
  'features/nearest/LocationSummary.tsx', 'features/nearest/RouteDetails.tsx', 'components/PharmacyMap.tsx'];

test('Cibles tactiles : contrôles de 48 dp minimum et liens OSM/OSRM entièrement utilisables', () => {
  for (const file of components.filter(f => !f.includes('LocationSummary'))) {
    const sheet = styles(file);
    assert.ok(sheet.button.minHeight >= 48, file);
  }
  const route = styles('features/nearest/RouteDetails.tsx');
  assert.ok(route.link.minHeight >= 48 && route.link.minWidth >= 48);
  assert.equal(route.links.flexWrap, 'wrap');
  assert.equal(route.link.maxWidth, '100%');
});

test('Petit écran et grande police : pas de troncature forcée, cartes extensibles et boutons sur plusieurs lignes', () => {
  for (const file of components) {
    const code = source(file);
    function visit(node) {
      if (ts.isJsxAttribute(node)) {
        const name = node.name.getText(code);
        assert.notEqual(name, 'numberOfLines', `${file}: truncated text`);
        assert.notEqual(name, 'maxFontSizeMultiplier', `${file}: capped accessibility font`);
        if (name === 'allowFontScaling') assert.notEqual(node.initializer?.getText(code), '{false}', file);
      }
      ts.forEachChild(node, visit);
    }
    visit(code);
    const sheet = styles(file);
    for (const name of ['card', 'panel', 'button', 'secondaryButton', 'body', 'value', 'name', 'distance']) {
      if (sheet[name]) {
        assert.equal(sheet[name].height, undefined, `${file}/${name}: fixed height`);
        assert.notEqual(sheet[name].overflow, 'hidden', `${file}/${name}: clipping`);
      }
    }
    if (sheet.buttonText) {
      assert.equal(sheet.buttonText.maxWidth, '100%');
      assert.equal(sheet.buttonText.flexShrink, 1);
    }
  }
  const card = styles('features/nearest/PharmacyCard.tsx');
  assert.equal(card.actions.flexWrap, 'wrap');
  const content = styles('app/result.tsx').content;
  const availableAt320 = 320 - 2 * content.padding - 2 * card.card.padding;
  assert.ok(2 * card.button.minWidth + card.actions.gap > availableAt320, 'buttons should wrap on a 320 dp screen');
  assert.ok(card.button.minWidth <= availableAt320, 'one button fits on a 320 dp screen');
  for (const value of Object.values(typography)) assert.ok(value.lineHeight >= value.fontSize * 1.2);
});

test('Thème commun : constantes seules, aucun état, langue, mode ni dépendance', () => {
  const file = source('theme.ts');
  for (const statement of file.statements) assert.ok(ts.isVariableStatement(statement));
  assert.deepEqual(Object.keys(tokens).sort(), ['colors', 'radii', 'spacing', 'typography']);
});
