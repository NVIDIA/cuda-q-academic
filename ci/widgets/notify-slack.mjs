// Post the daily live-site check result to the Slack incoming webhook.
//
// Reads the JUnit report Playwright already writes (test-results/junit.xml),
// so the test jobs need no changes. Behaviour deliberately mirrors
// ci/notify_slack.py on main, which notifies for the nightly notebook run:
//
//   - A *missing* report is reported, not ignored. For the scheduled widgets
//     run that is the most important alert: the job waits for a successful
//     GitHub Pages deployment before Playwright starts, so "the site is not
//     deploying at all" produces no report rather than a failed test.
//   - An unset SLACK_WEBHOOK_URL is a notice, not a failure, so the job is
//     safe to run before the variable is configured.
//   - Standard library only (Node 20 has global fetch); no new dependency.
//
// Usage: node ci/widgets/notify-slack.mjs [--on-failure]
//   --on-failure  stay silent when everything passed.

import { existsSync, readFileSync, readdirSync } from 'node:fs';
import { join, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';
import { ROOT } from './site.mjs';

export const REPORT = 'test-results/junit.xml';
const MAX_LISTED_FAILURES = 25;

function decode(value) {
  return value
    .replace(/&lt;/g, '<')
    .replace(/&gt;/g, '>')
    .replace(/&quot;/g, '"')
    .replace(/&#39;/g, "'")
    .replace(/&amp;/g, '&');
}

// Minimal JUnit reader. Playwright's output is machine-readable, so this
// parses the report rather than scraping the job log.
export function parseJUnit(xml) {
  const root = xml.match(/<testsuites\b[^>]*>/)?.[0] ?? '';
  const count = name => Number(root.match(new RegExp(`\\b${name}="(\\d+)"`))?.[1] ?? 0);
  const failed = [];
  for (const chunk of xml.split('<testcase').slice(1)) {
    const openTag = chunk.match(/^[^>]*>/)?.[0] ?? '';
    // A self-closing <testcase …/> has no body and therefore no failure.
    const body = openTag.endsWith('/>') ? '' : chunk.slice(openTag.length).split('</testcase>')[0];
    if (!/<(failure|error)\b/.test(body)) continue;
    const name = decode(openTag.match(/\bname="([^"]*)"/)?.[1] ?? 'unknown test');
    const suite = openTag.match(/\bclassname="([^"]*)"/)?.[1];
    failed.push(suite ? `${decode(suite)} › ${name}` : name);
  }
  return { tests: count('tests'), failures: count('failures'), errors: count('errors'), skipped: count('skipped'), failed };
}

// Outcomes written by ci/widgets/run_examples.py, one file per dependency
// environment. Scheduled runs execute the examples too, so a green live site
// must not be reported as a pass while an example is broken.
export function parseExampleSummary(text) {
  const field = name => text.match(new RegExp(`^${name}=(.*)$`, 'm'))?.[1] ?? '';
  const failed = Number(field('failed') || 0);
  const lines = text.split('\n').filter(line => line.trim() && !/^(group|total|failed)=/.test(line));
  return { group: field('group') || 'unknown', total: Number(field('total') || 0), failed, failures: lines };
}

export function buildMessage(report, env = process.env, examples = []) {
  const branch = env.CI_COMMIT_BRANCH ?? 'unknown';
  const commit = env.CI_COMMIT_SHORT_SHA ?? 'unknown';
  const pipeline = env.CI_PIPELINE_URL ?? '';
  const context = [`branch \`${branch}\``, `commit \`${commit}\``, pipeline && `<${pipeline}|pipeline>`]
    .filter(Boolean)
    .join(' · ');

  const brokenExamples = examples.filter(summary => summary.failed > 0);
  const exampleLines = brokenExamples.flatMap(summary => [
    `• ${summary.group} examples: ${summary.failed} of ${summary.total} failed`,
    ...summary.failures.slice(0, 5).map(failure => `        ${failure}`),
  ]);
  const exampleTotal = examples.reduce((sum, summary) => sum + summary.total, 0);

  if (report === null) {
    return {
      ok: false,
      text: [
        ':rotating_light: *CUDA-Q Academic widgets — daily live check did not finish*',
        'No test report was produced. The run most likely timed out, died before the',
        'tests started, or never saw a successful GitHub Pages deployment to test.',
        ...exampleLines,
        context,
      ].join('\n'),
    };
  }

  const broken = report.failures + report.errors;
  if (broken === 0 && exampleLines.length === 0) {
    const examplesNote = exampleTotal ? `, ${exampleTotal} CUDA-Q examples` : '';
    return {
      ok: true,
      text: `:white_check_mark: *CUDA-Q Academic widgets — daily live check passed* (${report.tests} tests${examplesNote})\n${context}`,
    };
  }

  const listed = report.failed.slice(0, MAX_LISTED_FAILURES).map(name => `• ${name}`);
  const remainder = report.failed.length - listed.length;
  if (remainder > 0) listed.push(`• …and ${remainder} more`);
  const headline = broken > 0
    ? `:x: *CUDA-Q Academic widgets — daily live check failed* (${broken} of ${report.tests} tests)`
    : ':x: *CUDA-Q Academic widgets — CUDA-Q examples failed* (live site is healthy)';
  return { ok: false, text: [headline, ...listed, ...exampleLines, context].join('\n') };
}

export function readExampleSummaries(root = ROOT, read = readFileSync, list = readdirSync) {
  const directory = join(root, 'test-results');
  let entries = [];
  try {
    entries = list(directory);
  } catch {
    return [];
  }
  return entries
    .filter(name => /^examples-.+\.txt$/.test(name))
    .map(name => parseExampleSummary(read(join(directory, name), 'utf8')));
}

export function readReport(root = ROOT, exists = existsSync, read = readFileSync) {
  const path = join(root, REPORT);
  if (!exists(path)) return null;
  return parseJUnit(read(path, 'utf8'));
}

export async function notify({
  report,
  examples = [],
  webhook = process.env.SLACK_WEBHOOK_URL,
  onFailureOnly = false,
  env = process.env,
  post = (url, body) => fetch(url, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body }),
  log = console.log,
} = {}) {
  const message = buildMessage(report, env, examples);
  if (message.ok && onFailureOnly) {
    log('Live check passed; --on-failure set, so nothing was posted.');
    return 0;
  }
  if (!webhook) {
    log('SLACK_WEBHOOK_URL is not set; skipping Slack notification.');
    log(message.text);
    return 0;
  }
  const response = await post(webhook, JSON.stringify({ text: message.text }));
  if (!response.ok) {
    log(`Slack webhook returned ${response.status}.`);
    return 1;
  }
  log('Posted the live check result to Slack.');
  return 0;
}

if (process.argv[1] && resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  process.exitCode = await notify({
    report: readReport(),
    examples: readExampleSummaries(),
    onFailureOnly: process.argv.includes('--on-failure'),
  });
}
