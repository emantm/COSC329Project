/* Play the game using its displayed suggestions, not a supplied answer key.
 * Start python editor.py with trained models first. Requires Playwright, with
 * the same optional environment variables as tools/test_answer_entry.cjs.
 * Run: node tools/test_suggestion_flow.cjs http://127.0.0.1:8765
 */
const {chromium} = require(process.env.PLAYWRIGHT_MODULE || 'playwright');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const base = new URL(process.argv[2] || 'http://127.0.0.1:8765').origin;
const output = process.env.CODEQUEST_QA_OUTPUT;

(async () => {
  const browser = await chromium.launch({headless: true,
    ...(process.env.CODEQUEST_BROWSER_EXECUTABLE ? {executablePath: process.env.CODEQUEST_BROWSER_EXECUTABLE} : {})});
  try {
    const page = await browser.newPage({viewport: {width: 1365, height: 1050}});
    const errors = [], exercises = [], modelChecks = [];
    page.on('pageerror', error => errors.push(error.message));
    await page.goto(base + '/?v=suggestion-flow-test', {waitUntil: 'networkidle'});
    await page.locator('#start-game').click();
    const ready = () => page.waitForFunction(() =>
      document.getElementById('suggestion-instruction').textContent.startsWith('Choose a word that fits') &&
      document.querySelectorAll('#suggestions .word-button').length > 0);
    const check = async () => {
      const pending = page.waitForResponse(r => new URL(r.url()).pathname === '/check' && r.request().method() === 'POST');
      await page.locator('#check-code').click();
      const response = await pending;
      assert.equal(response.status(), 200);
      const data = await response.json();
      await page.waitForFunction(() => !document.getElementById('check-code').textContent.includes('Checking'));
      assert.equal(data.tests.length, 5);
      assert(data.tests.every(test => test.actual !== 'Not run'), JSON.stringify(data));
      return data;
    };
    for (let index = 0; index < 5; index++) {
      await ready();
      const title = await page.locator('#mission-title').textContent();
      const words = await page.locator('#suggestions .word-button').allTextContents();
      assert(words.length > 0, title + ' offers no words');
      const attempts = [];
      for (const word of words) {
        await page.locator('#suggestions').getByRole('button', {name: word, exact: true}).click();
        const result = await check();
        attempts.push({word, passed: result.passed, checksPassed: result.passed_count, total: result.total});
      }
      const passing = attempts.find(attempt => attempt.passed);
      assert(passing, title + ' has no passing suggestion: ' + JSON.stringify(attempts));
      if (!attempts.at(-1).passed) {
        await page.locator('#suggestions').getByRole('button', {name: passing.word, exact: true}).click();
        assert.equal((await check()).passed, true);
      }
      exercises.push({exercise: title, offered: words, attempts});
      if (index === 4) {
        const wrong = attempts.find(attempt => attempt.word === 'or');
        assert(wrong && !wrong.passed && wrong.checksPassed > 0,
          'Syntax filtering must retain the valid but functionally incorrect or keyword.');
        if (output) {
          fs.mkdirSync(output, {recursive: true});
          await page.screenshot({path: path.join(output, 'code-quest-suggestions.png'), fullPage: true});
        }
      }
      await page.locator('#next-mission').click();
    }
    assert.equal(await page.locator('#finish-title').isVisible(), true);
    assert.equal(await page.locator('#finish-missions .finish-mission').count(), 5);
    assert.equal(await page.locator('#progress-meter').getAttribute('aria-valuenow'), '5');

    await page.locator('#review-missions').click();
    await ready();
    assert.equal((await check()).passed, true);
    await page.locator('#compare-panel summary').click();
    assert.equal(await page.locator('#model-a option').count(), 21);
    assert.equal(await page.locator('#model-b option').count(), 21);
    assert.equal(await page.locator('#compare-a button, #compare-b button').count(), 0);
    const models = await page.locator('#model-a option').evaluateAll(options => options.map(option => option.value));
    for (const model of models) {
      const pending = page.waitForResponse(r => new URL(r.url()).pathname === '/suggest' && r.request().postDataJSON().models[0] === model);
      await page.locator('#model-a').selectOption(model);
      const response = await pending;
      assert.equal(response.status(), 200);
      const data = await response.json();
      await ready();
      await page.waitForFunction(raw =>
        JSON.stringify([...document.querySelectorAll('#compare-a .raw-prediction')].map(el => el.textContent)) === JSON.stringify(raw),
      data.results[0].predictions);
      assert.equal(data.results[0].model, model);
      assert.equal(data.game_results[0].model, model);
      assert((await page.locator('#suggestions .word-button').allTextContents()).includes('return'));
      assert.equal(await page.locator('#next-mission').isVisible(), true);
      modelChecks.push(model);
    }
    await page.route('**/suggest', async route => {
      const response = await route.fetch();
      const body = await response.json();
      body.game_results = body.results.map(result => ({...result, predictions: []}));
      await route.fulfill({response, json: body});
    });
    await page.locator('#reset-mission').click();
    await page.waitForFunction(() => document.getElementById('suggestion-instruction').textContent === 'Type your answer or select Hint for help.');
    assert.equal(await page.locator('#suggestions .word-button').count(), 0);
    assert((await page.locator('#compare-a .raw-prediction').count()) > 0);
    await page.locator('#custom-word').fill('return');
    assert.equal((await check()).passed, true);
    await page.unroute('**/suggest');

    let release, reached;
    const gate = new Promise(resolve => {release = resolve;});
    const intercepted = new Promise(resolve => {reached = resolve;});
    let held = false;
    await page.route('**/suggest', async route => {
      if (!held && route.request().postDataJSON().mission_id === 'win-percentage') {
        held = true;
        const response = await route.fetch();
        reached(); await gate;
        await route.fulfill({response});
      } else { await route.continue(); }
    });
    await page.locator('#model-a').selectOption('ast');
    await intercepted;
    await page.locator('#mission-nav button').nth(2).click();
    await ready();
    const lists = async () => ({
      primary: await page.locator('#suggestions .word-button').allTextContents(),
      raw: await page.locator('#compare-a .raw-prediction').allTextContents()
    });
    const before = await lists();
    const stale = page.waitForResponse(r => new URL(r.url()).pathname === '/suggest' && r.request().postDataJSON().mission_id === 'win-percentage');
    release(); await (await stale).finished();
    // A round trip through the page runs after the completed fetch's DOM update.
    await page.evaluate(() => new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve))));
    assert.equal(await page.locator('#mission-title').textContent(), 'Count wins');
    assert.deepEqual(await lists(), before);
    await page.unroute('**/suggest');
    assert.deepEqual(errors, []);
    const report = {passed: true, exercises, modelConfigurationsChecked: modelChecks, finishBadges: 5,
      regressions: ['Empty filtered lists never expose raw choices; manual entry still works.',
        'A delayed old-exercise response cannot overwrite either current suggestion list.'], errors};
    if (output) fs.writeFileSync(path.join(output, 'suggestion-flow-results.json'), JSON.stringify(report, null, 2));
    console.log(JSON.stringify(report, null, 2));
  } finally { await browser.close(); }
})().catch(error => {console.error(error.stack); process.exitCode = 1;});
