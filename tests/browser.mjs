// Real-browser integration tests of the deployed site, using installed Chrome.
import assert from 'node:assert/strict';
import {chromium} from 'playwright-core';

const base = process.env.GEMS_URL || 'https://meetarash.ir/gems/';
const browser = await chromium.launch({
  executablePath: process.env.CHROME_PATH || '/usr/bin/google-chrome',
  headless: true,
  args: ['--no-sandbox', '--disable-dev-shm-usage'],
});
const context = await browser.newContext({viewport:{width:1280,height:800}});
const page = await context.newPage();
const catalogRequests = [];
const errors = [];
page.on('request', request => {
  if (request.url().includes('/data/browse.')) catalogRequests.push(request.url());
});
page.on('pageerror', error => errors.push(String(error)));

async function waitForSelect2() {
  await page.locator('html[data-select2="ready"]').waitFor({timeout:30_000});
  assert.equal(await page.locator('select.select2-hidden-accessible').count(), await page.locator('select').count());
}
async function chooseSingle(selector, query, text) {
  await page.locator(selector + ' + .select2 .select2-selection').click();
  await page.locator('.select2-container--open .select2-search--dropdown input').fill(query);
  await page.locator('.select2-results__option').filter({hasText:text}).first().click();
}
async function chooseMultiple(selector, query, text) {
  const widget = page.locator(selector + ' + .select2');
  const input = widget.locator('input.select2-search__field');
  await input.click();
  await input.fill(query);
  await page.locator('.select2-results__option').filter({hasText:text}).first().click();
}
async function waitForResults() {
  await page.waitForFunction(() => !document.querySelector('#grid').hasAttribute('aria-busy'));
}

try {
  await page.goto(base, {waitUntil:'domcontentloaded', timeout:45_000});
  await page.locator('html[data-catalog]').waitFor();
  await page.locator('#grid .card').first().waitFor();
  assert.equal(await page.locator('#grid .card').count(), 12);
  assert.equal(catalogRequests.length, 0, 'initial HTML must not download the browser index');
  await waitForSelect2();
  assert.equal(await page.locator('.featured-card').count(), 5);
  assert.equal(await page.locator('.featured-card:visible').count(), 1);
  await page.locator('[data-slide="next"]').click();
  assert.equal(await page.locator('.featured-position').innerText(), '2 / 5');
  await page.locator('[data-slide="prev"]').click();
  if (!(await page.locator('#filters').evaluate(el => el.open))) await page.locator('#filters summary').click();
  assert.equal(await page.evaluate(() => Boolean(window.jQuery?.fn?.select2)), true);
  const expectedTotal = Number((await page.locator('#total').innerText()).replace(/,/g,''));
  assert.ok(expectedTotal >= 467);
  const firstId = await page.locator('#grid .card').first().getAttribute('data-entry-id');
  const first = page.locator('#grid .card').first();

  // Hydrated favorites work without downloading or rebuilding the catalog.
  await first.locator('.bookmark').click();
  assert.equal(await first.locator('.bookmark').getAttribute('aria-pressed'), 'true');
  assert.equal(catalogRequests.length, 0);
  await page.locator('[data-filter="saved"]').click();
  await waitForResults();
  await page.waitForFunction(() => document.querySelectorAll('#grid .card').length === 1);
  assert.equal(await page.locator('#grid .card').first().getAttribute('data-entry-id'), firstId);
  assert.equal(catalogRequests.length, 1, 'browsing index fetched only once per session');

  await page.locator('#reset').click();
  await waitForResults();
  await page.locator('[data-filter="video"]').click();
  await waitForResults();
  await page.waitForFunction(() => document.querySelector('#count').textContent !== '');
  const videoCount = Number((await page.locator('#count').innerText()).split(' ')[0].replace(/,/g,''));
  assert.ok(videoCount >= 14, 'video collection must include original 14 picks');

  await page.locator('#reset').click();
  await waitForResults();
  await chooseSingle('#model', 'Claude', 'Claude');
  await page.waitForFunction(() => new URLSearchParams(location.search).has('model'));
  await waitForResults();
  await page.locator('#reset').click();
  await waitForResults();

  await chooseMultiple('#technology','Three.js','Three.js');
  await page.waitForFunction(() => new URLSearchParams(location.search).get('technology') === 'Three.js');
  await chooseMultiple('#technology','WebGPU','WebGPU');
  await page.waitForFunction(() => new URLSearchParams(location.search).get('technology')?.includes('WebGPU'));
  assert.equal(await page.locator('#technology + .select2 .select2-selection__choice').count(),2);
  await page.keyboard.press('Escape');
  await chooseMultiple('#company','OpenAI','OpenAI');
  await page.waitForFunction(() => new URLSearchParams(location.search).has('company'));
  await page.keyboard.press('Escape');
  await waitForResults();
  assert.ok(await page.locator('#grid .card').count() > 0);
  const shared = page.url();
  await page.reload({waitUntil:'domcontentloaded'});
  await waitForSelect2();
  await waitForResults();
  assert.equal(await page.locator('#technology + .select2 .select2-selection__choice').count(),2);
  assert.equal(await page.locator('#company + .select2 .select2-selection__choice').count(),1);
  assert.equal(page.url(),shared);
  await page.locator('#technology + .select2 .select2-selection__choice__remove').first().click();
  await waitForResults();
  await page.waitForFunction(() => document.querySelector('#technology').selectedOptions.length === 1);
  await page.locator('#reset').click();
  await waitForResults();
  assert.equal(await page.locator('#technology option:checked').count(), 0);
  assert.equal(await page.locator('#technology + .select2 .select2-selection__choice').count(), 0);

  await chooseSingle('#forks', '10+', '10+ forks');
  await chooseSingle('#sort', 'forks', 'Most forks');
  await waitForResults();
  assert.match(await page.locator('#grid .card').first().innerText(), /⑂/);
  assert.match(page.url(), /forks=10/);
  await page.locator('#reset').click();
  await waitForResults();
  // Select2 dropdown must remain inside the modal's top layer.
  await page.locator('[data-submit]').first().click();
  await page.locator('dialog select + .select2 .select2-selection').click();
  await page.locator('dialog .select2-search--dropdown input').fill('Puzzle');
  await page.locator('dialog .select2-results__option').filter({hasText:'Puzzle'}).click();
  assert.equal(await page.locator('select[name=genre]').inputValue(), 'Puzzle');
  await page.locator('dialog .close').click();

  const title = await page.locator('#grid .card-title').first().innerText();
  await page.locator('#search').fill(title);
  await page.waitForFunction(value => [...document.querySelectorAll('#grid .card-title')].some(el => el.textContent === value), title);
  await page.locator('#reset').click();
  await waitForResults();

  await page.locator('#more').click();
  await waitForResults();
  await page.waitForFunction(() => document.querySelectorAll('#grid .card').length === 24);
  await page.locator('#view').click();
  assert.ok(await page.locator('#grid.list').count());
  await page.locator('#view').click();

  await page.locator('#grid .card .details').first().click();
  await page.locator('.detail-main').waitFor();
  await waitForSelect2();
  assert.ok(await page.getByRole('link',{name:'▶ Play game'}).count());
  assert.ok((await page.locator('script[type="application/ld+json"]').textContent()).includes('VideoGame'));
  assert.ok((await context.request.get(new URL('index.md',page.url()).href)).ok());

  // Verify static directory without JavaScript, not just the client application.
  const staticContext = await browser.newContext({javaScriptEnabled:false});
  const noJs = await staticContext.newPage();
  await noJs.goto(base + 'all/', {waitUntil:'domcontentloaded'});
  assert.equal(await noJs.locator('.directory li').count(), expectedTotal);
  await staticContext.close();

  for (const resource of ['sitemap.xml', 'feed.xml', 'llms.txt', 'llms-full.txt', 'data/games.json', 'catalog.md', 'showcase/', 'showcase/index.md']) {
    assert.ok((await context.request.get(base + resource)).ok(), resource + ' must be available');
  }

  await page.setViewportSize({width:390,height:844});
  await page.goto(base, {waitUntil:'domcontentloaded'});
  await waitForSelect2();
  const overflow = await page.evaluate(() => document.documentElement.scrollWidth > innerWidth);
  assert.equal(overflow, false, 'mobile horizontal overflow');
  for (const [lang, dir, heading] of [
    ['fa', 'rtl', 'هوش مصنوعی'],
    ['ar', 'rtl', 'الذكاء الاصطناعي'],
    ['es', 'ltr', 'Creados con IA'],
    ['tr', 'ltr', 'Yapay zekâyla'],
  ]) {
    await page.goto(base + lang + '/', {waitUntil:'domcontentloaded'});
    await waitForSelect2();
    assert.equal(await page.locator('html').getAttribute('lang'), lang);
    assert.equal(await page.locator('html').getAttribute('dir'), dir);
    assert.equal(await page.locator('#featured-heading').count(), 1);
    assert.equal(await page.locator('.featured-card:visible').count(), 1);
    assert.equal(await page.locator('#grid .card').count(), 12);
    assert.equal(await page.evaluate(() => document.documentElement.scrollWidth > innerWidth), false, lang + ' mobile horizontal overflow');
    if (dir === 'rtl') {
      assert.match(await page.locator('body').evaluate(el => getComputedStyle(el).fontFamily), /Vazirmatn/);
      assert.ok((await context.request.get(base + 'fonts/Vazirmatn.woff2')).ok());
    }
    await page.locator('[data-filter="video"]').click();
    await waitForResults();
    assert.match(page.url(), /collection=video/);
    assert.ok(await page.locator('#grid .card').count() > 0);
    await chooseSingle('#language-select','English','English');
    await page.waitForURL(url => url.pathname === new URL(base).pathname && url.searchParams.get('collection') === 'video');
    await waitForResults();
    assert.equal(await page.locator('html').getAttribute('lang'), 'en');
  }
  assert.deepEqual(errors, []);
  console.log('Browser tests passed: local Select2 on every select, searchable single and multi-selects, clear/reset, URL restore, submission modal, lazy data, saved games, pagination, detail, SEO, mobile layout and five locales.');
} catch (error) {
  const {mkdir} = await import('node:fs/promises');
  await mkdir('reports', {recursive:true});
  await page.screenshot({path:'reports/browser-failure.png', fullPage:true}).catch(() => {});
  throw error;
} finally {
  await browser.close();
}
