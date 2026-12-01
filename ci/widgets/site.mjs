import assert from 'node:assert/strict';
import { existsSync, readFileSync, readdirSync } from 'node:fs';
import { join } from 'node:path';
import { fileURLToPath } from 'node:url';

export const ROOT = fileURLToPath(new URL('../../', import.meta.url));
export const SITE_PREFIX = '/cuda-q-academic/';
export const PUBLIC_SITE = `https://nvidia.github.io${SITE_PREFIX}`;
export const LOCAL_SITE = `http://127.0.0.1:4173${SITE_PREFIX}`;

export function sitePath(reference, page = 'index.html') {
  const url = new URL(reference, new URL(page, PUBLIC_SITE));
  if (url.origin !== new URL(PUBLIC_SITE).origin || !url.pathname.startsWith(SITE_PREFIX)) return null;
  let path = decodeURIComponent(url.pathname.slice(SITE_PREFIX.length));
  assert(!path.startsWith('/') && !path.includes('\\') && !path.split('/').includes('..'), 'Unsafe site path');
  if (!path || path.endsWith('/')) path += 'index.html';
  return path;
}

export function htmlFiles(directory = ROOT, prefix = '') {
  const excluded = new Set(['node_modules', 'ci', 'tests', 'test-results', 'playwright-report']);
  return readdirSync(directory, { withFileTypes: true }).flatMap(entry => {
    if (entry.name.startsWith('.') || excluded.has(entry.name)) return [];
    const relative = prefix + entry.name;
    if (entry.isDirectory()) return htmlFiles(join(directory, entry.name), relative + '/');
    return entry.isFile() && entry.name.endsWith('.html') ? [relative] : [];
  }).sort();
}

export function validateCatalog(catalog, exists = path => existsSync(join(ROOT, path))) {
  assert(Array.isArray(catalog.widget_gallery_order) && catalog.widget_gallery_order.length > 0, 'Missing widget gallery order');
  assert(catalog.widgets && typeof catalog.widgets === 'object', 'Missing widgets');
  assert.equal(new Set(catalog.widget_gallery_order).size, catalog.widget_gallery_order.length, 'Duplicate gallery IDs');
  for (const id of catalog.widget_gallery_order) assert(catalog.widgets[id], `Unknown widget ${id}`);
  return Object.entries(catalog.widgets).flatMap(([id, widget]) => {
    if (widget.coming_soon === true) return [];
    assert.equal(typeof widget.live_url, 'string', `Missing live URL for ${id}`);
    assert(widget.live_url.trim().length > 0, `Missing live URL for ${id}`);
    const path = sitePath(widget.live_url);
    assert(path && path.endsWith('.html'), `Invalid widget URL for ${id}`);
    if (widget.source_repo_path) assert.equal(widget.source_repo_path, path, `Source/live URL mismatch for ${id}`);
    assert(exists(path), `Missing widget page: ${path}`);
    return [path];
  });
}

export const SOURCE_BRANCH = 'widgets-as-html';
export const GITHUB_BLOB = `https://github.com/NVIDIA/cuda-q-academic/blob/${SOURCE_BRANCH}/`;
export const GALLERY_SECTIONS = new Set(['core', 'domain-specific', 'calibration']);
export const EXAMPLE_MANIFEST = 'widget-examples/manifest.json';

// curriculum.json is the single binding between three independently edited
// artifacts: the gallery page, the widget pages, and the Python example
// manifest. validateCatalog above answers "does every gallery widget have a
// page?"; this answers "is the catalog internally consistent?", which is where
// hand edits actually go wrong — a widget added to `widgets` but not to
// `widget_gallery_order`, a renamed page left in a stale `source_url`, or a
// track/lesson ID that no longer resolves.
export function validateCurriculum(
  catalog,
  exists = path => existsSync(join(ROOT, path)),
  readManifest = () => JSON.parse(readFileSync(join(ROOT, EXAMPLE_MANIFEST), 'utf8'))
) {
  const { tracks, lessons, widgets, track_order: trackOrder } = catalog;
  assert(tracks && typeof tracks === 'object', 'Missing tracks');
  assert(lessons && typeof lessons === 'object', 'Missing lessons');
  assert(Array.isArray(trackOrder), 'Missing track order');
  assert.equal(new Set(trackOrder).size, trackOrder.length, 'Duplicate track IDs in track_order');
  assert.deepEqual(new Set(trackOrder), new Set(Object.keys(tracks)), 'track_order and tracks disagree');

  const gallery = new Set(catalog.widget_gallery_order);
  for (const [id, widget] of Object.entries(widgets)) {
    assert(gallery.has(id), `Widget ${id} is missing from widget_gallery_order`);
    assert(typeof widget.title === 'string' && widget.title.trim(), `Missing title for ${id}`);
    assert(
      GALLERY_SECTIONS.has(widget.gallery_section),
      `Unknown gallery_section ${widget.gallery_section} for ${id}; add it to GALLERY_SECTIONS if intended`
    );
    for (const track of widget.related_track_ids ?? []) {
      assert(tracks[track], `Widget ${id} references unknown track ${track}`);
    }
    // source_url encodes the branch, so a renamed page silently leaves it stale.
    if (widget.source_url) {
      assert(
        widget.source_repo_path && widget.source_url === GITHUB_BLOB + widget.source_repo_path,
        `source_url does not match source_repo_path for ${id}`
      );
    }
  }

  for (const [id, lesson] of Object.entries(lessons)) {
    assert(typeof lesson.title === 'string' && lesson.title.trim(), `Missing title for lesson ${id}`);
    const trackIds = lesson.track_ids ?? [];
    assert(tracks[lesson.primary_track_id], `Lesson ${id} references unknown track ${lesson.primary_track_id}`);
    assert(trackIds.includes(lesson.primary_track_id), `Lesson ${id} omits its primary track from track_ids`);
    for (const track of trackIds) assert(tracks[track], `Lesson ${id} references unknown track ${track}`);
    // Lesson notebooks live on main, so only the reference can be checked here.
    for (const widget of lesson.widget_ids ?? []) {
      assert(widgets[widget], `Lesson ${id} references unknown widget ${widget}`);
    }
  }

  // The Python examples are a separate, later addition; only check the link
  // when the manifest is actually on the branch.
  if (exists(EXAMPLE_MANIFEST)) validateExampleLinkage(catalog, readManifest());
  return Object.keys(widgets);
}

export function validateExampleLinkage(catalog, manifest) {
  for (const entry of manifest.examples ?? []) {
    const widget = catalog.widgets[entry.widget_id];
    assert(widget, `Example manifest references unknown widget ${entry.widget_id}; add it to curriculum.json`);
    assert.equal(entry.html, widget.source_repo_path, `Example manifest and curriculum.json disagree on the page for ${entry.widget_id}`);
  }
}

// The reverse of validateCatalog: that one checks catalog -> page, which never
// noticed a widget published in the gallery with no catalog entry at all. Six
// had accumulated that way, invisible to the learning path. Parsed from the
// gallery's `source:` field because it carries the repo-relative path.
export function galleryWidgetPaths(html) {
  return [...html.matchAll(/source:\s*"[^"]*\/blob\/[^/]+\/([^"]+\.html)"/g)].map(match => match[1]);
}

export function validateGalleryParity(catalog, galleryHtml) {
  const catalogued = new Set(Object.values(catalog.widgets ?? {}).map(widget => widget.source_repo_path));
  for (const path of galleryWidgetPaths(galleryHtml)) {
    assert(
      catalogued.has(path),
      `${path} is published in visualization-gallery.html but has no curriculum.json entry, so it is invisible to the catalog and learning path`
    );
  }
}

export function essentialRequest(request) {
  const url = new URL(request.url());
  if (['fonts.googleapis.com', 'fonts.gstatic.com'].includes(url.hostname)) return false;
  return ['document', 'script', 'stylesheet', 'image', 'xhr', 'fetch'].includes(request.resourceType());
}
