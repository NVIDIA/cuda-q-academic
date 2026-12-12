import { test as base, expect } from '@playwright/test';
import { existsSync, readFileSync } from 'node:fs';
import { join } from 'node:path';
import {
  ROOT,
  PUBLIC_SITE,
  essentialRequest,
  htmlFiles,
  sitePath,
  validateCatalog,
  validateCurriculum,
  validateGalleryParity,
} from '../ci/widgets/site.mjs';

function countComingSoon(catalog) {
  return Object.values(catalog.widgets).filter(widget => widget.coming_soon === true).length;
}

const live = process.env.WIDGETS_LIVE === '1';
const LIVE_PAGES = [
  'visualization-gallery.html',
  'quick-start-to-quantum/interactive_widget/cnot-visualization.html',
  'interactive_widgets/binary_fraction.html',
];
const GALLERY_PATH = 'visualization-gallery.html';
const CNOT_PATH = 'quick-start-to-quantum/interactive_widget/cnot-visualization.html';
const BINARY_FRACTION_PATH = 'interactive_widgets/binary_fraction.html';

const test = base.extend({
  page: async ({ page, context }, use) => {
    const failures = [];
    page.on('pageerror', error => failures.push(error.message));
    page.on('requestfailed', request => {
      if (essentialRequest(request)) failures.push(`${request.url()}: ${request.failure()?.errorText}`);
    });
    page.on('response', response => {
      if (response.status() >= 400 && essentialRequest(response.request())) failures.push(`${response.status()} ${response.url()}`);
    });
    if (!live) await context.route(`${PUBLIC_SITE}**`, async route => {
      const url = new URL(route.request().url());
      const response = await route.fetch({ url: `http://127.0.0.1:4173${url.pathname}${url.search}`, maxRedirects: 0 });
      await route.fulfill({ response });
    });
    await use(page);
    expect(failures, 'Browser errors or failed essential resources').toEqual([]);
  },
});

async function openPage(page, path) {
  const response = await page.goto(path, { waitUntil: 'load' });
  expect(response.status()).toBe(200);
  await expect(page).toHaveTitle(/\S/);
  if (path.endsWith('cudaq-hello-world.html')) {
    await expect(page.locator('.widget-container .controls strong').first()).toBeVisible();
  } else {
    await expect(page.locator('h1').first()).toBeVisible();
  }
  if (path === 'learningpath.html') {
    await expect.poll(() => page.locator('#grid-container .pathway-card').count()).toBeGreaterThan(0);
  }
  if (path === GALLERY_PATH) {
    await expect.poll(() => page.locator('.pathway-card:not(.coming-soon) .btn-nvidia-primary').count()).toBeGreaterThan(0);
  }
  await page.evaluate(() => window.MathJax?.startup?.promise);
  await page.evaluate(() => new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve))));
  return response;
}

const pages = live ? LIVE_PAGES : htmlFiles();

test.describe('widget pages', () => {
  for (const path of pages) {
    test(`loads ${path}`, async ({ page }) => {
      await openPage(page, path);
      if (live) return;
      const references = await page.locator('[href], [src]').evaluateAll(elements =>
        elements.flatMap(element => ['href', 'src'].map(name => element.getAttribute(name)))
      );
      const missing = [];
      for (const reference of references) {
        if (!reference) continue;
        const target = sitePath(reference, path);
        if (target && !existsSync(join(ROOT, target))) missing.push(`${reference} -> ${target}`);
      }
      expect(missing, `Missing local resources referenced by ${path}`).toEqual([]);
    });
  }

  if (!live) {
    test('LCU sliders change only the inputs in the tested Python example', async ({ page }) => {
      await openPage(page, 'interactive_widgets/lcu-block-encoding.html');
      await page.locator('details.code summary').click();
      const source = readFileSync(join(ROOT, 'widget-examples/lcu_block_encoding.py'), 'utf8')
        .trimEnd().replace(/^# pip install /, '%pip install ');
      const listing = page.locator('#code .snippet-code');
      expect(await listing.textContent()).toBe(source);

      await page.locator('#a1').press('Home');
      await page.locator('#a2').press('End');
      expect(await listing.textContent()).toBe(source.replace(
        /^coefficients = .*$/m, 'coefficients = [1.00, -2.00, 2.00, 1.00]'));
    });

    test('Markdown lessons expose their source and gallery widgets from Get Started', async ({ page }) => {
      const catalog = JSON.parse(readFileSync(join(ROOT, 'curriculum.json'), 'utf8'));
      const lessons = Object.values(catalog.lessons).filter(lesson => lesson.source_kind === 'local_markdown');
      expect(lessons.length).toBeGreaterThan(0);
      await openPage(page, 'learningpath.html');
      for (const lesson of lessons) {
        const row = page.locator('.notebook-item').filter({ has: page.getByTitle(lesson.title, { exact: true }) }).first();
        await row.getByRole('button', { name: 'Get Started' }).click();
        const source = row.getByRole('link', { name: 'Read Markdown lesson' });
        await expect(source).toHaveAttribute('href', lesson.link);
        await expect(source).toBeVisible();
        for (const id of lesson.widget_ids) {
          const widget = catalog.widgets[id];
          const link = row.getByRole('link', { name: widget.title, exact: true });
          await expect(link).toBeVisible();
          await expect(link).toHaveAttribute('href', widget.live_url);
        }
      }
    });

    test('curriculum widget catalog resolves to committed pages', () => {
      const catalog = JSON.parse(readFileSync(join(ROOT, 'curriculum.json'), 'utf8'));
      const paths = validateCatalog(catalog);
      expect(paths.length).toBeGreaterThan(0);
      // Catalog-internal consistency: tracks, lessons, gallery order, and the
      // Python example manifest when it is present on the branch.
      expect(validateCurriculum(catalog).length).toBe(paths.length + countComingSoon(catalog));
      // And the reverse direction: nothing published in the gallery may be
      // missing from the catalog.
      validateGalleryParity(catalog, readFileSync(join(ROOT, 'visualization-gallery.html'), 'utf8'));
    });

    test('production URLs are served from the local checkout', async ({ page }) => {
      const response = await page.goto(`${PUBLIC_SITE}index.html`);
      expect(response.headers()['x-widget-checkout']).toBe('local');
      await expect(page.locator('h1').first()).toBeVisible();
    });
  }

  test('CNOT visualizer computes the |11> state', async ({ page }) => {
    await openPage(page, CNOT_PATH);
    await page.selectOption('#q0-select', '1');
    await page.selectOption('#q1-select', '0');
    await expect(page.locator('#state-text')).toContainText('|11⟩');
    await expect(page.locator('#bar-11 .bar-value')).toHaveText('100.0%');
    for (const id of ['bar-00', 'bar-01', 'bar-10']) {
      await expect(page.locator(`#${id} .bar-value`)).toHaveText('0%');
    }
  });

  test('binary fraction explorer toggles bits', async ({ page }) => {
    await openPage(page, BINARY_FRACTION_PATH);
    const sum = page.locator('[aria-labelledby="current-label"]');
    await expect(sum).toHaveText('0.00000');
    const bit = page.getByRole('button', { name: /^Toggle bit 2⁻1\./ });
    await bit.click();
    await expect(sum).toHaveText('0.50000');
    await expect(bit).toHaveAttribute('aria-pressed', 'true');
    await bit.click();
    await expect(sum).toHaveText('0.00000');
  });

  test('gallery preview embeds the widget page', async ({ page }) => {
    await openPage(page, GALLERY_PATH);
    const card = page.locator('article.pathway-card').filter({ has: page.getByRole('heading', { name: 'CNOT Gate Visualizer' }) });
    const preview = card.getByRole('button', { name: 'Preview' });
    const frameResponse = live ? null : page.waitForResponse(response => response.url() === `${PUBLIC_SITE}${CNOT_PATH}`);
    await preview.click();
    await expect(page.locator('#preview-modal')).toHaveClass(/open/);
    await expect(page.locator('#modal-title')).toHaveText('CNOT Gate Visualizer');
    await expect(page.frameLocator('#preview-frame').locator('#q0-select')).toBeVisible();
    await expect(page.locator('#preview-frame')).toHaveAttribute('src', `${PUBLIC_SITE}${CNOT_PATH}`);
    if (frameResponse) expect((await frameResponse).headers()['x-widget-checkout']).toBe('local');
    await page.keyboard.press('Escape');
    await expect(page.locator('#preview-modal')).not.toHaveClass(/open/);
    await expect(page.locator('#preview-frame')).toHaveAttribute('src', '');
  });

  test('Hello World drags gates and copied gates onto the circuit', async ({ page }) => {
    test.skip(live, 'This regression checks the local checkout.');
    await openPage(page, 'quick-start-to-quantum/interactive_widget/cudaq-hello-world.html');
    await page.selectOption('#qubit-select', '2');
    await page.getByRole('button', { name: 'Clear Circuit', exact: true }).click();

    await page.locator('[data-type="x"]').hover();
    await expect(page.locator('#matrix-tooltip .tt-description'))
      .toHaveText('Flips the bit: swaps |0⟩ and |1⟩.');
    await expect(page.locator('#matrix-tooltip .tt-matrix > span')).toHaveCount(4);

    const circuitSvg = page.locator('#circuit-svg');
    await page.locator('[data-type="h"]').dragTo(circuitSvg, {
      targetPosition: { x: 160, y: 400 / 3 },
    });
    await expect(page.locator('.gate-group')).toHaveCount(1);
    await page.locator('.gate-group').first().click();
    await page.locator('#btn-popup-copy').click();
    await expect(page.locator('#btn-paste')).toBeEnabled();
    await page.locator('#btn-paste').dragTo(circuitSvg, {
      targetPosition: { x: 220, y: 800 / 3 },
    });

    await expect(page.locator('.gate-group')).toHaveCount(2);
    expect(await page.evaluate(() => circuit.map(op => [op.gate, op.target])))
      .toEqual([['h', 0], ['h', 1]]);
    await expect.poll(async () =>
      ((await page.locator('#code-kernel').innerText()).match(/\bh\(/g) || []).length
    ).toBe(2);
  });

  test('Quantum Gate trail follows rotations and respects Clear, Backstep, and Reset', async ({ page }) => {
    test.skip(live, 'This regression checks the local checkout.');
    const path = 'quantum-applications-to-finance/images/gate-widget.html';
    const source = readFileSync(join(ROOT, path), 'utf8');
    // Expose read-only geometry in the test response, not in the delivered widget.
    await page.route(`**/${path}`, route => route.fulfill({
      contentType: 'text/html',
      body: source.replace('// --- Initial Call ---', `
        window.gateTrailSnapshot = () => ({
          points: trailPoints.map(point => point.toArray()),
          segments: trailLine.count,
          visible: trailLine.visible,
          circuit: circuitSequence.slice(),
          direction: new THREE.Vector3(0, 0, 1).applyQuaternion(blochSphereViz.vectorGeom.quaternion).toArray()
        });
        // --- Initial Call ---`),
    }));
    await openPage(page, path);
    const snapshot = () => page.evaluate(() => window.gateTrailSnapshot());
    const closeTo = (actual, expected) => actual.forEach((value, index) =>
      expect(value).toBeCloseTo(expected[index], 7));
    const toggle = page.getByRole('checkbox', { name: 'Show trail', exact: true });
    const clear = page.getByRole('button', { name: 'Clear trail', exact: true });
    await expect(toggle).not.toBeChecked();
    await expect(clear).toBeDisabled();
    await toggle.check();
    await page.locator('#gate-h').click();
    let state = await snapshot();
    closeTo(state.direction, [1, 0, 0]);
    for (const point of state.points) {
      expect(Math.hypot(...point)).toBeCloseTo(1, 10);
      expect((point[0] + point[2]) / Math.SQRT2).toBeCloseTo(1 / Math.SQRT2, 7);
    }
    const hCount = state.points.length;
    await page.locator('#gate-t').click();
    state = await snapshot();
    closeTo(state.direction, [Math.SQRT1_2, Math.SQRT1_2, 0]);
    for (const point of state.points.slice(hCount - 1)) expect(point[2]).toBeCloseTo(0, 7);
    await page.locator('#backstep-btn').click();
    expect((await snapshot()).points).toHaveLength(hCount);
    await clear.click();
    state = await snapshot();
    expect(state.circuit).toEqual(['H']);
    closeTo(state.direction, [1, 0, 0]);
    expect(state.segments).toBe(0);
    await page.locator('#gate-s').click();
    closeTo((await snapshot()).direction, [0, 1, 0]);
    await page.locator('#backstep-btn').click();
    expect((await snapshot()).segments).toBe(0);
    await page.locator('#reset-btn').click();
    state = await snapshot();
    expect(state.circuit).toEqual([]);
    expect(state.visible).toBe(false);
    closeTo(state.direction, [0, 0, 1]);
    await page.locator('#gate-x').evaluate(button => {
      for (let index = 0; index < 20; index++) button.click();
    });
    state = await snapshot();
    expect(state.points).toHaveLength(1200);
    expect(state.segments).toBe(1199);
    closeTo(state.direction, [0, 0, 1]);
    await toggle.uncheck();
    expect((await snapshot()).segments).toBe(0);
    await expect(clear).toBeDisabled();
  });
});
