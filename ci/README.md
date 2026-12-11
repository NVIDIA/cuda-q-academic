# CI/CD for the `widgets-as-html` branch

This branch is the static GitHub Pages site for [CUDA-Q Academic](https://nvidia.github.io/cuda-q-academic/). It has two independent assets to validate:

- **HTML widgets** (and entry pages) — tested with Node + Playwright.
- **Standalone CUDA-Q examples** under `widget-examples/` — tested with a small Python stdlib checker.

The pipeline does **not** run any notebooks, kernels, or GPU workloads. That lives in `.gitlab-ci.yml` on `main`.

## Pipeline layout

| Stage | Job | When | Purpose |
|-------|-----|------|---------|
| `test` | `widgets:check` | MR/push to `widgets-as-html` | Unit tests + Playwright against a local server. |
| `test` | `widgets:examples` | MR/push to `widgets-as-html` | Fast static gate: Python parse, manifest validation, snippet-drift check. |
| `test` | `widgets:examples-run` | MR/push, once `widget-examples/` exists | Executes every example against CUDA-Q; fails on CUDA-Q API errors. |
| `verify` | `widgets:verify-live` | push to `widgets-as-html` | Wait for the exact pushed commit to deploy, then smoke the live site. |
| `verify` | `widgets:verify-live-scheduled` | daily schedule on `widgets-as-html` | Smoke the currently deployed site, regardless of commit. |
| `notify` | `notify:slack:scheduled` | daily schedule on `widgets-as-html` | Post the daily result to Slack. |

`widgets:examples-run` is the one test job that also runs on the daily schedule. Most examples float on unpinned `cudaq`, so a breaking change upstream arrives with no commit here; without a scheduled run it would not surface until someone next touched the branch. Its per-environment outcome is written to `test-results/examples-<env>.txt` and folded into the Slack message, so a healthy live site is never reported as a pass while an example is broken.

## HTML checks (`widgets:check`)

Run locally:

```bash
npm ci --ignore-scripts
npx playwright install chromium
npm test
```

`npm test` runs `node --test tests/unit.test.mjs` then `playwright test` against the checkout. The local server is started by Playwright's `webServer` using `ci/widgets/serve.mjs`.

What it covers:

- Every `*.html` loads with HTTP 200, a title, a visible heading, no page errors, and no failed essential resources.
- Local `href`/`src` attributes point to files that exist in the checkout.
- `curriculum.json` is internally consistent (tracks, lessons, gallery order) and its widget entries map to real pages.
- When `widget-examples/manifest.json` exists, each listed widget has a matching `curriculum.json` entry and agrees on the page path.
- Interaction checks cover the CNOT state, binary fraction toggles, gallery preview iframe, and LCU slider values in the copyable Python example.

## Python example checks (`widgets:examples`)

Run locally:

```bash
python3 ci/widgets/check_examples.py --skip-missing
```

What it covers:

- Each `widget-examples/*.py` parses as Python.
- `widget-examples/manifest.json` is valid JSON, has unique `widget_id`s and `python` paths, and every referenced file exists.
- Each `.py` starts with `# pip install ...`.
- The copyable code in the matching HTML widget is exactly the `.py` source with that leading comment rewritten as `%pip install ...`.
- No `.py` files are present but unlisted in the manifest.

This job is the fast gate: stdlib only, no installs, so it fails in seconds on an obvious mistake. It cannot catch a CUDA-Q API that has been renamed or removed — that is what `widgets:examples-run` is for.

The two jobs are not redundant. `widgets:examples-run` proves the `.py` files work; the snippet check above proves the HTML shows *those same* files. Without it, a widget page could display code that CI never executed, which is the version learners actually copy. Keep both.

### Building the LCU and Double Factorization snippets

Edit their scripts in `widget-examples/`, then run `npm run build` from the repository root. This reads the current Python files and regenerates the code listings in both widget pages. Commit the updated HTML alongside the scripts so the branch-served site publishes the new listings. CI flags a script change if its published listing would be stale. The builder updates entries marked `generate_snippet` in the manifest. The HTML includes the source so the widgets also open offline. LCU substitutes the current slider values for the coefficient list. The remaining Python is shared across settings.

## Executing the examples (`widgets:examples-run`)

This is the check that fails on CUDA-Q API errors. Each example is executed in a subprocess; a non-zero exit or a hang fails the job, and the traceback is printed.

No GPU is required: no example calls `set_target`, so they all run on the default `qpp-cpu` simulator, and none uses more than 8 qubits or 10,000 shots.

Examples declare their dependencies in a leading `# pip install ...` comment. `ci/widgets/run_examples.py` groups those declarations into environments:

| Environment | Packages | Examples |
|---|---|---|
| `general` | `cudaq qutip matplotlib scipy` | 18 |
| `qec` | `cudaq-qec` | 1 |
| `algorithms` | `cudaq-algorithms pyscf` (CUDA-Q is installed by CUDA-Q Algorithms) | 2 |
| `chemistry` | `cudaq==0.15.1 cudaq-algorithms==0.1.0 pyscf` | 3 |

The chemistry examples pin CUDA-Q 0.15.1 and must not share an environment with the rest (their own `# pip install` lines pin it, and MR !79 documents the requirement), so each environment is a separate parallel job. The unpinned groups are mutually compatible and share one environment to avoid repeating a large install.

If an example declares a dependency that is not covered by exactly one environment, the job fails with an explicit message rather than guessing — adding a new dependency is a deliberate update to `ENVIRONMENTS` in `ci/widgets/run_examples.py`.

Run locally (Linux; CUDA-Q publishes no macOS wheels):

```bash
python3 -m pip install $(python3 ci/widgets/run_examples.py --requirements general)
python3 ci/widgets/run_examples.py --group general
```

## Live verification

`widgets:verify-live` waits until GitHub Pages reports the latest `github-pages` deployment as `success` and its SHA matches `CI_COMMIT_SHA`, then confirms `widgets-as-html` still points at that SHA. It then runs `playwright test` against `https://nvidia.github.io/cuda-q-academic/`.

`widgets:verify-live-scheduled` runs daily from a CI/CD schedule on `widgets-as-html`. It uses `--latest` mode, which takes the latest successful GitHub Pages deployment and tests it without requiring the deployment to match the current branch head. This catches site rot (failed CDN assets, reverted deployments, broken external links) without failing on normal mirror lag between GitLab and GitHub.

## Slack notifications

The daily scheduled run posts its result to the same Slack channel as the nightly notebook run on `main`, reusing the existing `SLACK_WEBHOOK_URL` variable. `notify:slack:scheduled` runs after `widgets:verify-live-scheduled` with `when: always`, since the interesting case is a failure.

`ci/widgets/notify-slack.mjs` reads the JUnit report Playwright already writes, so the test jobs need no changes. It deliberately mirrors the behaviour of `ci/notify_slack.py` on `main`:

- A **missing** report is reported, not ignored. The scheduled job waits for a successful GitHub Pages deployment before Playwright starts, so "the site is not deploying at all" yields no report rather than a failed test — silence there would hide the worst case.
- An unset `SLACK_WEBHOOK_URL` prints a notice and exits 0, so the job is safe before the variable is configured.
- `allow_failure: true`, so a Slack outage cannot fail the pipeline.

It posts on both success and failure, matching the nightly notebook job. Pass `--on-failure` to stay silent on green runs if the channel gets noisy.

Merge requests and pushes never notify.

## Required CI/CD variables

- `WIDGETS_GITHUB_TOKEN` (optional, masked+protected): read-only GitHub token for higher API rate limits when polling deployments.
- `SLACK_WEBHOOK_URL` (already configured, masked): the incoming webhook shared with the nightly notebook notification on `main`.
- No CUDA, no GPU, no notebook secrets are used here.

## Linting the CI config

After every edit to `.gitlab-ci.yml`:

```bash
glab ci lint .gitlab-ci.yml
```

## Files

- `ci/widgets/site.mjs` — path resolution, catalog validator, curriculum validator.
- `ci/widgets/serve.mjs` — local static server used by tests.
- `ci/widgets/wait-for-deployment.mjs` — GitHub Pages deployment poller (`commit` and `latest` modes).
- `ci/widgets/check_examples.py` — Python example static checks.
- `ci/widgets/run_examples.py` — executes the examples per dependency environment.
- `tests/unit.test.mjs` — tests for the above.
- `tests/widgets.spec.mjs` — browser smoke tests.
- `tests/test_check_examples.py` — unit tests for `check_examples.py`.
- `tests/test_run_examples.py` — unit tests for `run_examples.py`.
