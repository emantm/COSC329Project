/* Browser regression checks for guided answer entry.
 * Start the local Python server with trained models first: python editor.py
 * Uses a locally installed Playwright package, or PLAYWRIGHT_MODULE pointing to
 * a separate test installation. CODEQUEST_BROWSER_EXECUTABLE may select an
 * existing compatible Chromium binary. No browser/dependency is installed here.
 * Run: node tools/test_answer_entry.cjs http://127.0.0.1:8765
 * Optional CODEQUEST_QA_OUTPUT writes a JSON record and one passing screenshot.
 */
const { chromium } = require(process.env.PLAYWRIGHT_MODULE || 'playwright');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const base = new URL(process.argv[2] || 'http://127.0.0.1:8765').origin;
const output = process.env.CODEQUEST_QA_OUTPUT;

(async () => {
  const browser = await chromium.launch({
    headless: true,
    ...(process.env.CODEQUEST_BROWSER_EXECUTABLE ? {executablePath: process.env.CODEQUEST_BROWSER_EXECUTABLE} : {})
  });
  try {
    const context = await browser.newContext({viewport: {width: 1365, height: 1050}});
    const page = await context.newPage();
    const errors = [], requests = [], checks = [];
    page.on('pageerror', error => errors.push(error.message));
    page.on('request', request => {
      if (new URL(request.url()).pathname === '/check') requests.push(request.postDataJSON());
    });
    const response = await context.request.get(base + '/missions');
    assert.equal(response.status(), 200);
    const {missions} = await response.json();
    const answers = ['return', 'for', 'if', 'else', 'and'];
    assert.equal(missions.length, answers.length);
    await page.goto(base + '/?v=answer-entry-test', {waitUntil: 'networkidle'});
    await page.locator('#start-game').click();
    await page.waitForLoadState('networkidle');
    const source = () => page.locator('#code-input').inputValue();
    const reset = async index => {
      await page.locator('#mission-nav button').nth(index).click();
      await page.locator('#reset-mission').click();
      await page.waitForLoadState('networkidle');
    };
    const check = async () => {
      const pending = page.waitForResponse(r => new URL(r.url()).pathname === '/check' && r.request().method() === 'POST');
      await page.locator('#check-code').click();
      const result = await pending;
      assert.equal(result.status(), 200);
      const data = await result.json();
      await page.waitForFunction(() => !document.getElementById('check-code').textContent.includes('Checking'));
      return data;
    };
    const add = async word => {
      await page.locator('#custom-word').fill(word);
      await page.locator('#insert-word').click();
    };

    for (const [index, word] of answers.entries()) {
      await reset(index);
      await page.locator('#custom-word').fill(word);
      assert.equal(await page.locator('#check-code').isDisabled(), false);
      assert.match(await page.locator('#action-status').textContent(), new RegExp('Check code will use'));
      const result = await check();
      assert.equal(result.passed, true, JSON.stringify(result));
      assert.equal(result.passed_count, 5);
      assert.equal(requests.at(-1).code, missions[index].starter_code.replace('___', word));
      assert.equal(await page.locator('#custom-word').inputValue(), '');
      if (index === 0 && output) {
        fs.mkdirSync(output, {recursive: true});
        await page.screenshot({path: path.join(output, 'code-quest-answer-entry.png'), fullPage: true});
      }
    }
    checks.push('All five correct typed answers submit directly through Check code, without Add, and pass25/25 checks.');

    await reset(0);
    await add('self');
    assert.equal((await check()).passed, false);
    await page.locator('#custom-word').fill('return');
    assert.equal((await check()).passed, true);
    assert.equal(requests.at(-1).code, missions[0].starter_code.replace('___', 'return'));
    checks.push('A pending correct answer replaces the previously checked incorrect word; the old source is not resubmitted.');

    await reset(0);
    await page.locator('#custom-word').fill('return wins');
    await page.locator('#suggestions .word-button').filter({hasText: /^return$/}).click();
    assert.equal(await page.locator('#custom-word').inputValue(), '');
    assert.equal(await page.locator('#check-code').isDisabled(), false);
    assert.equal((await check()).passed, true);
    checks.push('Selecting a suggestion clears an invalid draft and keeps Check enabled.');

    await page.locator('#custom-word').fill('self');
    await page.locator('#reset-mission').click();
    assert.equal(await page.locator('#custom-word').inputValue(), '');
    assert((await source()).includes('___'));
    await page.locator('#custom-word').fill('return');
    assert.equal((await check()).passed, true);
    checks.push('Reset clears pending answer text and restores a fresh gap.');

    for (const value of ['return wins', ';', '   ']) {
      const before = requests.length, original = await source();
      await page.locator('#custom-word').fill(value);
      assert.equal(await page.locator('#next-mission').isVisible(), false);
      await page.locator('#check-code').click();
      await page.waitForFunction(() => document.getElementById('action-status').textContent.includes('Use one Python word'));
      assert.equal(requests.length, before);
      assert.equal(await source(), original);
      assert.equal(await page.locator('#custom-word').inputValue(), value);
    }
    checks.push('Invalid pending answers preserve the input, hide Next, and never submit stale prior source.');

    await reset(0);
    await page.getByRole('button', {name: 'Enter the missing word', exact: true}).click();
    assert.equal(await page.locator('#custom-word').evaluate(el => el === document.activeElement), true);
    assert.equal(await page.locator('#code-input').isVisible(), false);
    await page.locator('#custom-word').pressSequentially('return');
    await page.locator('#custom-word').press('Enter');
    assert.equal(await source(), missions[0].starter_code.replace('___', 'return'));
    assert.equal((await check()).passed, true);
    checks.push('Gap clicks focus the answer box; Enter adds the word without inserting a Python newline.');

    await reset(0);
    await add('return');
    assert.equal((await check()).passed, true);
    await reset(0);
    await page.locator('#toggle-editor').click();
    await page.locator('#code-input').fill(missions[0].starter_code.replace('___', 'return'));
    assert.equal((await check()).passed, true);
    checks.push('Explicit Add, Enter, and the advanced full-code editor remain usable.');

    const custom = missions[0].starter_code.replace('___', 'return').replace('* 100', '* 50');
    await page.locator('#code-input').fill(custom);
    await page.locator('#toggle-editor').click();
    await page.locator('#custom-word').fill('return');
    const before = requests.length;
    await page.locator('#check-code').click();
    assert.match(await page.locator('#action-status').textContent(), /Edit code or Reset exercise/);
    assert.equal(requests.length, before);
    assert.equal(await source(), custom);
    assert.equal(await page.locator('#custom-word').inputValue(), 'return');
    checks.push('A nonrecoverable custom function body is preserved and blocks stale submission.');

    await reset(0);
    const progressBefore = await page.locator('#progress-meter').getAttribute('aria-valuenow');
    let release, reached;
    const gate = new Promise(resolve => {release = resolve;});
    const intercepted = new Promise(resolve => {reached = resolve;});
    await page.route('**/check', async route => {reached(); await gate; await route.continue();});
    await page.locator('#custom-word').fill('return');
    await page.locator('#check-code').click();
    await intercepted;
    await page.locator('#custom-word').fill('self');
    const pending = page.waitForResponse(r => new URL(r.url()).pathname === '/check');
    release();
    await (await pending).finished();
    await page.waitForTimeout(50);
    assert.equal(await page.locator('#next-mission').isVisible(), false);
    assert.equal(await page.locator('#progress-meter').getAttribute('aria-valuenow'), progressBefore);
    assert.equal(await page.locator('#custom-word').inputValue(), 'self');
    assert.match(await page.locator('#action-status').textContent(), /Check code will use/);
    await page.unroute('**/check');
    checks.push('Typing a new pending answer invalidates a prior in-flight check and prevents stale success.');

    assert.deepEqual(errors, []);
    const report = {passed: true, checks, errors};
    if (output) {
      fs.mkdirSync(output, {recursive: true});
      fs.writeFileSync(path.join(output, 'answer-entry-results.json'), JSON.stringify(report, null, 2));
    }
    console.log(JSON.stringify(report, null, 2));
  } finally {
    await browser.close();
  }
})().catch(error => {console.error(error.stack); process.exitCode = 1;});
