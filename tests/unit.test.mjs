import assert from 'node:assert/strict';
import { once } from 'node:events';
import { readFileSync } from 'node:fs';
import { join } from 'node:path';
import { describe, test } from 'node:test';
import { createSiteServer } from '../ci/widgets/serve.mjs';
import { GITHUB_BLOB, PUBLIC_SITE, SITE_PREFIX, ROOT, essentialRequest, sitePath, validateCatalog, validateCurriculum, validateGalleryParity, galleryWidgetPaths } from '../ci/widgets/site.mjs';
import { buildMessage, notify, parseExampleSummary, parseJUnit } from '../ci/widgets/notify-slack.mjs';
import { requestJSON, waitForDeployment } from '../ci/widgets/wait-for-deployment.mjs';

const REPO = '/repos/NVIDIA/cuda-q-academic';
const SHA = 'a'.repeat(40);
const OTHER_SHA = 'b'.repeat(40);

describe('sitePath', () => {
  test('resolves nested relative paths', () => {
    assert.equal(sitePath('interactive_widgets/binary_fraction.html'), 'interactive_widgets/binary_fraction.html');
    assert.equal(sitePath('../random_walk.html', 'quick-start-to-quantum/interactive_widget/cnot-visualization.html'), 'quick-start-to-quantum/random_walk.html');
  });

  test('resolves absolute production URLs and ignores query/fragment', () => {
    assert.equal(sitePath(`${PUBLIC_SITE}index.html?track=t1#grid`), 'index.html');
  });

  test('maps root and trailing slashes to index.html', () => {
    assert.equal(sitePath(PUBLIC_SITE), 'index.html');
    assert.equal(sitePath(`${PUBLIC_SITE}interactive_widgets/`), 'interactive_widgets/index.html');
  });

  test('rejects external hosts and other GitHub Pages projects', () => {
    assert.equal(sitePath('https://github.com/NVIDIA/cuda-q-academic/blob/widgets-as-html/index.html'), null);
    assert.equal(sitePath('https://nvidia.github.io/other-project/index.html'), null);
    assert.equal(sitePath('https://raw.githubusercontent.com/NVIDIA/cuda-q-academic/main/curriculum.json'), null);
  });

  test('rejects non-HTTP schemes', () => {
    assert.equal(sitePath('data:text/html;base64,AAAA'), null);
    assert.equal(sitePath('mailto:someone@example.com'), null);
    assert.equal(sitePath('javascript:void(0)'), null);
  });

  test('rejects encoded traversal and backslashes', () => {
    assert.equal(sitePath(`${PUBLIC_SITE}%2e%2e/escape.html`), null);
    assert.throws(() => sitePath(`${PUBLIC_SITE}widgets/%2e%2e%2f%2e%2e%2fescape.html`), /Unsafe site path/);
    assert.throws(() => sitePath(`${PUBLIC_SITE}dir%5cfile.html`), /Unsafe site path/);
  });

  test('rejects malformed escapes in local references', () => {
    assert.throws(() => sitePath('interactive_widgets/%broken.html'), URIError);
  });
});

describe('validateCatalog', () => {
  const base = () => ({
    widget_gallery_order: ['w1'],
    widgets: {
      w1: {
        live_url: `${PUBLIC_SITE}interactive_widgets/w1.html`,
        source_repo_path: 'interactive_widgets/w1.html',
      },
    },
  });

  test('accepts a valid catalog and returns live page paths', () => {
    assert.deepEqual(validateCatalog(base(), () => true), ['interactive_widgets/w1.html']);
  });

  test('falls back to live_url when source_repo_path is null', () => {
    const catalog = base();
    catalog.widgets.w1.source_repo_path = null;
    assert.deepEqual(validateCatalog(catalog, () => true), ['interactive_widgets/w1.html']);
  });

  test('allows coming_soon entries without URLs', () => {
    const catalog = base();
    catalog.widget_gallery_order.push('w2');
    catalog.widgets.w2 = { coming_soon: true, live_url: null, source_repo_path: null };
    assert.deepEqual(validateCatalog(catalog, () => true), ['interactive_widgets/w1.html']);
  });

  test('rejects malformed JSON at parse time', () => {
    assert.throws(() => JSON.parse('{ not json '), SyntaxError);
  });

  test('rejects unknown gallery IDs', () => {
    const catalog = base();
    catalog.widget_gallery_order.push('ghost');
    assert.throws(() => validateCatalog(catalog, () => true), /Unknown widget ghost/);
  });

  test('rejects duplicate gallery IDs', () => {
    const catalog = base();
    catalog.widget_gallery_order = ['w1', 'w1'];
    assert.throws(() => validateCatalog(catalog, () => true), /Duplicate gallery IDs/);
  });

  test('rejects empty live URLs instead of treating them as the homepage', () => {
    for (const value of ['', '   ']) {
      const catalog = base();
      catalog.widgets.w1.live_url = value;
      catalog.widgets.w1.source_repo_path = null;
      assert.throws(() => validateCatalog(catalog, () => true), /Missing live URL for w1/);
    }
  });

  test('rejects widgets whose page is missing', () => {
    assert.throws(() => validateCatalog(base(), () => false), /Missing widget page/);
  });

  test('rejects widgets without a live URL', () => {
    const catalog = base();
    delete catalog.widgets.w1.live_url;
    assert.throws(() => validateCatalog(catalog, () => true), /Missing live URL for w1/);
  });

  test('rejects source paths that disagree with the live URL', () => {
    const catalog = base();
    catalog.widgets.w1.source_repo_path = 'interactive_widgets/other.html';
    assert.throws(() => validateCatalog(catalog, () => true), /Source\/live URL mismatch for w1/);
  });
});

describe('validateCurriculum', () => {
  // Synthetic catalogs must not accidentally hit the real filesystem (e.g.
  // when a worktree under test has its own widget-examples/manifest.json).
  const noManifest = catalog => validateCurriculum(catalog, () => false);

  function base() {
    return {
      tracks: { a: { title: 'Track A' }, b: { title: 'Track B' } },
      track_order: ['a', 'b'],
      lessons: {
        l1: { title: 'Lesson 1', primary_track_id: 'a', track_ids: ['a'], widget_ids: ['w1'], repo_path: 'l1.ipynb' },
      },
      widgets: {
        w1: {
          title: 'Widget 1',
          gallery_section: 'core',
          live_url: `${PUBLIC_SITE}w1.html`,
          source_url: `${GITHUB_BLOB}w1.html`,
          source_repo_path: 'w1.html',
          related_track_ids: ['a'],
        },
      },
      widget_gallery_order: ['w1'],
    };
  }

  test('accepts a valid catalog', () => {
    assert.deepEqual(noManifest(base()), ['w1']);
  });

  test('rejects track_order/track mismatches', () => {
    const catalog = base();
    catalog.track_order = ['a', 'b', 'a'];
    assert.throws(() => noManifest(catalog), /Duplicate track IDs/);
    catalog.track_order = ['a'];
    assert.throws(() => noManifest(catalog), /track_order and tracks disagree/);
  });

  test('rejects widget missing from gallery order', () => {
    const catalog = base();
    catalog.widget_gallery_order = [];
    assert.throws(() => noManifest(catalog), /missing from widget_gallery_order/);
  });

  test('rejects unknown gallery section', () => {
    const catalog = base();
    catalog.widgets.w1.gallery_section = 'unknown';
    assert.throws(() => noManifest(catalog), /Unknown gallery_section/);
  });

  test('rejects dangling widget track and lesson references', () => {
    const catalog = base();
    catalog.widgets.w1.related_track_ids = ['ghost'];
    assert.throws(() => noManifest(catalog), /unknown track ghost/);
    catalog.widgets.w1.related_track_ids = ['a'];
    catalog.lessons.l1.widget_ids = ['ghost'];
    assert.throws(() => noManifest(catalog), /unknown widget ghost/);
  });

  test('rejects stale source_url', () => {
    const catalog = base();
    catalog.widgets.w1.source_url = `${GITHUB_BLOB}old.html`;
    assert.throws(() => noManifest(catalog), /source_url does not match source_repo_path/);
  });

  test('validates example manifest linkage when present', () => {
    const catalog = base();
    validateCurriculum(catalog, () => true, () => ({ schema_version: 1, examples: [{ widget_id: 'w1', html: 'w1.html', python: 'widget-examples/w1.py' }] }));
  });

  test('rejects example manifest entries missing from curriculum', () => {
    const catalog = base();
    assert.throws(
      () => validateCurriculum(catalog, () => true, () => ({ schema_version: 1, examples: [{ widget_id: 'missing', html: 'w1.html', python: 'widget-examples/w1.py' }] })),
      /unknown widget missing/
    );
  });

  test('committed curriculum.json passes the structural check', () => {
    // This test is a regression guard: if the committed curriculum is internally
    // inconsistent or refers to widget pages absent from the checkout, it fails.
    const catalog = JSON.parse(readFileSync(join(ROOT, 'curriculum.json'), 'utf8'));
    validateCurriculum(catalog);
  });
});

describe('validateGalleryParity', () => {
  const gallery = page => `title: "X", source: "https://github.com/NVIDIA/cuda-q-academic/blob/widgets-as-html/${page}"`;

  test('accepts a gallery widget that has a catalog entry', () => {
    const catalog = { widgets: { x: { source_repo_path: 'interactive_widgets/x.html' } } };
    assert.doesNotThrow(() => validateGalleryParity(catalog, gallery('interactive_widgets/x.html')));
  });

  test('rejects a gallery widget missing from the catalog', () => {
    // The gap that let six widgets go uncatalogued; validateCatalog only ever
    // checked the catalog -> page direction.
    assert.throws(
      () => validateGalleryParity({ widgets: {} }, gallery('interactive_widgets/x.html')),
      /invisible to the catalog/
    );
  });

  test('extracts repo-relative paths from the gallery', () => {
    assert.deepEqual(galleryWidgetPaths(gallery('a/b.html')), ['a/b.html']);
  });
});

describe('notify-slack', () => {
  const PASSING = '<testsuites tests="3" failures="0" errors="0" skipped="0">'
    + '<testcase name="a" classname="widgets"/><testcase name="b" classname="widgets"></testcase></testsuites>';
  const FAILING = '<testsuites tests="2" failures="1" errors="0" skipped="0">'
    + '<testcase name="loads index.html" classname="widget pages"><failure message="boom"/></testcase>'
    + '<testcase name="ok" classname="widget pages"/></testsuites>';

  test('parses counts and failed test names', () => {
    assert.deepEqual(parseJUnit(PASSING), { tests: 3, failures: 0, errors: 0, skipped: 0, failed: [] });
    const report = parseJUnit(FAILING);
    assert.equal(report.failures, 1);
    assert.deepEqual(report.failed, ['widget pages › loads index.html']);
  });

  test('does not treat a self-closing testcase as a failure', () => {
    // The passing report ends with a self-closing tag; a naive split would
    // read past it into the next element and invent a failure.
    assert.deepEqual(parseJUnit(PASSING).failed, []);
  });

  test('reports a missing report as a run that did not finish', () => {
    const message = buildMessage(null, {});
    assert.equal(message.ok, false);
    assert.match(message.text, /did not finish/);
    assert.match(message.text, /GitHub Pages deployment/);
  });

  test('summarises success and failure', () => {
    assert.equal(buildMessage(parseJUnit(PASSING), {}).ok, true);
    const failed = buildMessage(parseJUnit(FAILING), {});
    assert.equal(failed.ok, false);
    assert.match(failed.text, /loads index.html/);
  });

  test('includes branch, commit and pipeline context', () => {
    const message = buildMessage(parseJUnit(PASSING), {
      CI_COMMIT_BRANCH: 'widgets-as-html',
      CI_COMMIT_SHORT_SHA: 'abc1234',
      CI_PIPELINE_URL: 'https://gitlab/pipelines/1',
    });
    assert.match(message.text, /widgets-as-html/);
    assert.match(message.text, /abc1234/);
    assert.match(message.text, /pipelines\/1/);
  });

  test('skips posting when the webhook is unset', async () => {
    const logs = [];
    const code = await notify({ report: parseJUnit(FAILING), webhook: '', env: {}, log: m => logs.push(m) });
    assert.equal(code, 0);
    assert.match(logs[0], /SLACK_WEBHOOK_URL is not set/);
  });

  test('stays silent on success only with --on-failure', async () => {
    let posted = 0;
    const post = async () => (posted++, { ok: true });
    assert.equal(await notify({ report: parseJUnit(PASSING), webhook: 'https://hook', env: {}, onFailureOnly: true, post, log() {} }), 0);
    assert.equal(posted, 0);
    assert.equal(await notify({ report: parseJUnit(PASSING), webhook: 'https://hook', env: {}, post, log() {} }), 0);
    assert.equal(posted, 1);
  });

  test('folds CUDA-Q example failures into the message', () => {
    const summary = parseExampleSummary('group=general\ntotal=18\nfailed=1\nwidget-examples/a.py: exited 1\n');
    assert.deepEqual(summary, {
      group: 'general', total: 18, failed: 1, failures: ['widget-examples/a.py: exited 1'],
    });
    // A green live site must not be reported as a pass when an example broke.
    const message = buildMessage(parseJUnit(PASSING), {}, [summary]);
    assert.equal(message.ok, false);
    assert.match(message.text, /CUDA-Q examples failed/);
    assert.match(message.text, /general examples: 1 of 18 failed/);
  });

  test('counts passing examples in the success message', () => {
    const summary = parseExampleSummary('group=qec\ntotal=1\nfailed=0\n');
    const message = buildMessage(parseJUnit(PASSING), {}, [summary]);
    assert.equal(message.ok, true);
    assert.match(message.text, /1 CUDA-Q examples/);
  });

  test('posts failures and reports a rejected webhook', async () => {
    const bodies = [];
    const post = async (url, body) => (bodies.push(body), { ok: false, status: 500 });
    const code = await notify({ report: null, webhook: 'https://hook', env: {}, post, log() {} });
    assert.equal(code, 1);
    assert.match(JSON.parse(bodies[0]).text, /did not finish/);
  });
});

describe('essentialRequest', () => {
  const fake = (url, resourceType) => ({ url: () => url, resourceType: () => resourceType });

  test('treats documents, scripts, styles, images, xhr and fetch as essential', () => {
    for (const type of ['document', 'script', 'stylesheet', 'image', 'xhr', 'fetch']) {
      assert.equal(essentialRequest(fake('https://cdn.example.com/app.js', type)), true, type);
    }
  });

  test('ignores font resources', () => {
    assert.equal(essentialRequest(fake('https://cdn.example.com/font.woff2', 'font')), false);
    assert.equal(essentialRequest(fake('https://example.com/x', 'media')), false);
    assert.equal(essentialRequest(fake('wss://example.com/socket', 'websocket')), false);
  });

  test('ignores Google Fonts even for essential resource types', () => {
    assert.equal(essentialRequest(fake('https://fonts.googleapis.com/css2?family=Inter', 'stylesheet')), false);
    assert.equal(essentialRequest(fake('https://fonts.gstatic.com/s/inter/font.woff2', 'font')), false);
  });
});

describe('createSiteServer', () => {
  async function serve(t) {
    const server = createSiteServer();
    t.after(() => new Promise(resolve => server.close(resolve)));
    server.listen(0, '127.0.0.1');
    await once(server, 'listening');
    return `http://127.0.0.1:${server.address().port}`;
  }

  test('serves the site index under the prefix with the checkout marker', async t => {
    const base = await serve(t);
    const response = await fetch(`${base}${SITE_PREFIX}index.html`);
    assert.equal(response.status, 200);
    assert.equal(response.headers.get('x-widget-checkout'), 'local');
    assert.equal(response.headers.get('cache-control'), 'no-store');
    assert.match(await response.text(), /cuda-q/i);
  });

  test('answers HEAD without a body', async t => {
    const base = await serve(t);
    const response = await fetch(`${base}${SITE_PREFIX}index.html`, { method: 'HEAD' });
    assert.equal(response.status, 200);
    assert.equal(response.headers.get('x-widget-checkout'), 'local');
    assert.equal(await response.text(), '');
  });

  test('returns 404 for unknown, out-of-prefix and hidden paths', async t => {
    const base = await serve(t);
    for (const path of [
      `${SITE_PREFIX}no-such-file.html`,
      `${SITE_PREFIX}interactive_widgets`,
      '/other-project/index.html',
      '/index.html',
      `${SITE_PREFIX}.git/config`,
      `${SITE_PREFIX}.env`,
      `${SITE_PREFIX}interactive_widgets/.hidden.html`,
    ]) {
      const response = await fetch(`${base}${path}`);
      assert.equal(response.status, 404, path);
    }
  });

  test('rejects encoded traversal with 400 or 404', async t => {
    const base = await serve(t);
    const response = await fetch(`${base}${SITE_PREFIX}widgets/%2e%2e%2f%2e%2e%2fsecret.txt`);
    assert.ok([400, 404].includes(response.status), `status ${response.status}`);
  });

  test('rejects non-GET/HEAD methods', async t => {
    const base = await serve(t);
    const response = await fetch(`${base}${SITE_PREFIX}index.html`, { method: 'POST' });
    assert.equal(response.status, 405);
  });
});

describe('waitForDeployment', () => {
  const deploymentsPath = `${REPO}/deployments?environment=github-pages&per_page=1`;
  const statusPath = id => `${REPO}/deployments/${id}/statuses?per_page=1`;
  const branchPath = `${REPO}/branches/widgets-as-html`;

  function clock() {
    let time = 0;
    return { now: () => time, pause: async ms => { time += ms; } };
  }

  function responder(table) {
    const calls = [];
    const request = async path => {
      calls.push(path);
      const entry = table[path];
      if (entry === undefined) throw new Error(`Unexpected API request: ${path}`);
      return typeof entry === 'function' ? entry() : entry;
    };
    return { request, calls };
  }

  function queue(...values) {
    let index = 0;
    return () => values[Math.min(index++, values.length - 1)];
  }

  test('returns the deployment once the latest deployment of the commit succeeds', async () => {
    const { request, calls } = responder({
      [deploymentsPath]: [{ id: 7, sha: SHA }],
      [statusPath(7)]: [{ state: 'success' }],
      [branchPath]: { commit: { sha: SHA } },
    });
    const { now, pause } = clock();
    const deployment = await waitForDeployment({ sha: SHA, request, now, pause });
    assert.equal(deployment.id, 7);
    assert.deepEqual(calls, [deploymentsPath, statusPath(7), branchPath]);
  });

  test('keeps polling when the latest deployment is for a different commit', async () => {
    const { request, calls } = responder({
      [deploymentsPath]: queue([{ id: 1, sha: OTHER_SHA }], [{ id: 2, sha: SHA }]),
      [statusPath(2)]: [{ state: 'success' }],
      [branchPath]: { commit: { sha: SHA } },
    });
    const { now, pause } = clock();
    const deployment = await waitForDeployment({ sha: SHA, request, now, pause });
    assert.equal(deployment.id, 2);
    assert.deepEqual(calls, [deploymentsPath, deploymentsPath, statusPath(2), branchPath]);
  });

  test('waits through in-progress states', async () => {
    const { request, calls } = responder({
      [deploymentsPath]: [{ id: 3, sha: SHA }],
      [statusPath(3)]: queue([{ state: 'queued' }], [{ state: 'pending' }], [{ state: 'success' }]),
      [branchPath]: { commit: { sha: SHA } },
    });
    const { now, pause } = clock();
    const deployment = await waitForDeployment({ sha: SHA, request, now, pause });
    assert.equal(deployment.id, 3);
    assert.equal(calls.filter(path => path === statusPath(3)).length, 3);
  });

  test('does not accept a matching deployment behind a newer non-matching one', async () => {
    const { request } = responder({
      [deploymentsPath]: [{ id: 9, sha: OTHER_SHA }, { id: 8, sha: SHA }],
    });
    const { now, pause } = clock();
    await assert.rejects(
      waitForDeployment({ sha: SHA, request, timeoutMs: 5, now, pause }),
      /Timed out waiting/
    );
  });

  for (const state of ['failure', 'error', 'inactive']) {
    test(`throws when the latest deployment is ${state}`, async () => {
      const { request } = responder({
        [deploymentsPath]: [{ id: 4, sha: SHA }],
        [statusPath(4)]: [{ state }],
      });
      const { now, pause } = clock();
      await assert.rejects(
        waitForDeployment({ sha: SHA, request, now, pause }),
        new RegExp(`deployment 4 is ${state}`)
      );
    });
  }

  test('throws when the branch has moved past the tested commit', async () => {
    const { request } = responder({
      [deploymentsPath]: [{ id: 5, sha: SHA }],
      [statusPath(5)]: [{ state: 'success' }],
      [branchPath]: { commit: { sha: OTHER_SHA } },
    });
    const { now, pause } = clock();
    await assert.rejects(
      waitForDeployment({ sha: SHA, request, now, pause }),
      /superseded/
    );
  });

  test('times out with no deployments and with no statuses', async () => {
    const empty = responder({ [deploymentsPath]: [] });
    const noStatus = responder({
      [deploymentsPath]: [{ id: 6, sha: SHA }],
      [statusPath(6)]: [],
    });
    for (const { request } of [empty, noStatus]) {
      const { now, pause } = clock();
      await assert.rejects(
        waitForDeployment({ sha: SHA, request, timeoutMs: 5, now, pause }),
        /Timed out waiting/
      );
    }
  });

  test('latest mode returns the latest successful deployment regardless of SHA', async () => {
    const { request, calls } = responder({
      [deploymentsPath]: [{ id: 11, sha: OTHER_SHA }],
      [statusPath(11)]: [{ state: 'success' }],
    });
    const { now, pause } = clock();
    const deployment = await waitForDeployment({ mode: 'latest', request, now, pause });
    assert.equal(deployment.id, 11);
    assert.deepEqual(calls, [deploymentsPath, statusPath(11)]);
  });

  test('latest mode reports a failed latest deployment as deploy rot', async () => {
    const { request } = responder({
      [deploymentsPath]: [{ id: 12, sha: OTHER_SHA }],
      [statusPath(12)]: [{ state: 'failure' }],
    });
    const { now, pause } = clock();
    await assert.rejects(waitForDeployment({ mode: 'latest', request, now, pause }), /deployment 12 is failure/);
  });

  test('commit mode never inspects the status of an unrelated deployment', async () => {
    // An unrelated commit's failed deployment must not fail this pipeline:
    // requesting its status at all would be the bug, so the table omits it.
    const { request } = responder({
      [deploymentsPath]: [{ id: 14, sha: OTHER_SHA }],
    });
    const { now, pause } = clock();
    await assert.rejects(waitForDeployment({ sha: SHA, request, timeoutMs: 5, now, pause }), /Timed out waiting/);
  });

  test('rejects an unknown mode', async () => {
    await assert.rejects(waitForDeployment({ sha: SHA, mode: 'sideways' }), /mode must be/);
  });

  test('error message uses response.status as a property', async () => {
    const original = globalThis.fetch;
    globalThis.fetch = async () => ({ ok: false, status: 404 });
    try {
      await assert.rejects(requestJSON('/test'), /GitHub API returned 404/);
    } finally {
      globalThis.fetch = original;
    }
  });

  test('rejects missing or malformed SHAs', async () => {
    await assert.rejects(waitForDeployment({ sha: '' }), /CI_COMMIT_SHA/);
    await assert.rejects(waitForDeployment({ sha: 'abc123' }), /CI_COMMIT_SHA/);
    await assert.rejects(waitForDeployment({ sha: 'z'.repeat(40) }), /CI_COMMIT_SHA/);
  });

  test('rejects malformed API responses', async () => {
    const badDeployments = responder({ [deploymentsPath]: { not: 'an array' } });
    const { now, pause } = clock();
    await assert.rejects(
      waitForDeployment({ sha: SHA, request: badDeployments.request, now, pause }),
      /Unexpected GitHub deployments response/
    );
    const badStatuses = responder({
      [deploymentsPath]: [{ id: 10, sha: SHA }],
      [statusPath(10)]: 'oops',
    });
    await assert.rejects(
      waitForDeployment({ sha: SHA, request: badStatuses.request, now, pause }),
      /Unexpected GitHub deployment statuses response/
    );
  });
});
