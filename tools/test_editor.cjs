/* Browser regression check for the autocomplete editor.
 * Start `python editor.py` with trained models first. Requires a development
 * installation of Playwright (PLAYWRIGHT_MODULE may point at it); set
 * MINICOPILOT_SCREENSHOT to save a screenshot of the final state.
 * Run: node tools/test_editor.cjs http://127.0.0.1:8765
 */
const {chromium} = require(process.env.PLAYWRIGHT_MODULE || 'playwright');
const assert = require('node:assert/strict');
const base = new URL(process.argv[2] || 'http://127.0.0.1:8765').origin;

(async () => {
  const browser = await chromium.launch({headless: true});
  try {
    const page = await browser.newPage({viewport: {width: 1400, height: 1000}});
    const errors = [];
    page.on('pageerror', error => errors.push(error.message));
    await page.goto(base + '/?v=editor-test', {waitUntil: 'networkidle'});
    const ghost = () => page.evaluate(() => document.querySelector('.ghost')?.textContent ?? null);
    const waitForGhost = () => page.waitForFunction(() => document.querySelector('.ghost'), null, {timeout: 5000});
    const typeFresh = async text => {
      await page.selectOption('#example-select', 'Empty file');
      await page.click('#code');
      await page.keyboard.type(text, {delay: 5});
      await waitForGhost();
    };

    // Finishing a keyword with Tab (AST and word models).
    await page.selectOption('#model-a', 'ast');
    await page.selectOption('#model-b', 'word-3');
    await typeFresh('def score(team):\n    ret');
    assert.equal(await ghost(), 'urn');
    await page.keyboard.press('Tab');
    await page.waitForFunction(() => document.getElementById('code').value.endsWith('return'));
    assert.match(await page.textContent('#accepted-count'), /^1 accepted/);

    // A new name after def: the model predicts what follows it, and Enter indents a block.
    await typeFresh('def add');
    assert.ok((await ghost()).startsWith('('), 'expected a bracket after a new function name');
    await page.keyboard.type('(a, b):', {delay: 5});
    await page.keyboard.press('Enter');
    assert.equal(await page.inputValue('#code'), 'def add(a, b):\n    ');

    // Inspector fields for each family.
    await typeFresh('items = []\nfor item in ');
    const inspector = side => page.evaluate(s => [...document.querySelectorAll(`#inspect-${s} dt`)].map(dt => dt.textContent), side);
    assert.ok((await inspector('a')).includes('Grammar recovery'));
    assert.ok((await inspector('b')).includes('Backoff'));
    await page.selectOption('#model-b', 'letter-4');
    await page.waitForFunction(() => [...document.querySelectorAll('#inspect-b dt')].some(dt => dt.textContent === 'First character'));

    // Alternatives, dismissing, and switching the active model.
    await page.click('#code');
    await page.keyboard.press('Alt+ArrowDown');
    assert.ok(await page.isVisible('#popup'));
    await page.keyboard.press('Escape');
    assert.equal(await ghost(), null);
    await page.keyboard.press('Alt+Digit2');
    assert.ok(await page.evaluate(() => document.getElementById('card-b').classList.contains('is-active')));

    // Clicking a suggestion chip inserts it.
    await page.keyboard.type('x', {delay: 5});
    await page.keyboard.press('Backspace');
    await waitForGhost();
    const before = await page.inputValue('#code');
    await page.locator('#list-b .chip').first().click();
    assert.notEqual(await page.inputValue('#code'), before);

    // No suggestions inside a string.
    await page.selectOption('#example-select', 'Empty file');
    await page.click('#code');
    await page.keyboard.type('name = "ret', {delay: 5});
    await page.waitForFunction(() => /inside a string/.test(document.getElementById('status-reason').textContent));

    if (process.env.MINICOPILOT_SCREENSHOT) {
      await page.selectOption('#model-a', 'ast');
      await page.selectOption('#model-b', 'word-3');
      await page.keyboard.press('Alt+Digit1');
      await page.selectOption('#example-select', 'Player class');
      await waitForGhost();
      await page.screenshot({path: process.env.MINICOPILOT_SCREENSHOT});
    }
    assert.deepEqual(errors, []);
    console.log('Editor browser checks passed.');
  } finally {
    await browser.close();
  }
})().catch(error => { console.error(error); process.exit(1); });
