# Sequential QAOA autoresearch: 20 hypotheses and experiments

Work in this main Coder chat, one experiment at a time. No batches, subagents,
separate model sessions or external model APIs. Use normal `python` commands;
the learning environment selects the correct Python environment automatically.

## File locations

Start each round in the optimizer study directory.

- Fixed baseline to read: `../optimizer/initial_optimizer.py`.
- Optimizer to edit: `../optimizer/research/qaoa_depth15/optimizer.py`.
- Ledger after the first run: `../optimizer/research/qaoa_depth15/results.tsv`.

The baseline is at the study root, not inside `research/qaoa_depth15/`.
Other relative paths below are relative to `../optimizer`.
For each shell command, enter that folder explicitly; a previous command's
`cd` does not carry over to the next command.

## Part 2 Exercise 2: learner inspection

Learners may inspect `benchmark.py`, `evaluate.py`, and `initial_optimizer.py`
in Editor while the study runs. This does not authorize the research agent to
use benchmark/evaluator internals, reference parameters, or uncounted objective
work to choose experiments. Use only the counted objective interface and the
permitted ledger evidence below. Preserve the untouched round-one baseline.

## The research loop

Run 20 rounds, including the untouched baseline in round 1. The learner may
press Stop at any time and continue later from the recorded ledger. Do not
restart from round 1 or erase earlier results when continuing.

1. Read the latest ledger feedback and the current best valid optimizer.
2. Identify what limited it. State one hypothesis in no more than two sentences:
   what you will change, why it could help, and what result would support it.
3. Edit only `research/qaoa_depth15/optimizer.py` to test that hypothesis.
4. Run one command with timeout_ms=120000:

   ```bash
   cd ../optimizer && python run_round.py qaoa_depth15
   ```

5. Read the printed result. Briefly report energy, calls, status and whether
   the hypothesis was supported. The harness records the ledger and updates
   the live HTML; do not create a separate planning or progress document.
6. Use that evidence to choose the next hypothesis. After two unsuccessful
   small adjustments, try a materially different mechanism. There are no
   fixed Explorer/Improver roles or mandatory optimizer sequences.

Round 1 uses optimizer.py exactly as supplied, without editing. Before research,
read this contract and `../optimizer/initial_optimizer.py`
once. Use README.md and program.md
only if needed; avoid repeatedly rereading instructions or unchanged sources.
Keep hypotheses, edits and progress concise. An implementation error is not
evidence that an optimizer family is poor: distinguish errors from losing tests.
Before tuning a setting, check whether it can affect the run within its budget.
Continue to round 20 without asking for new research decisions; ordinary file
and command approvals still apply. If interrupted during a round, inspect the
ledger and resume the first unrecorded round; keep every recorded failure.

## Fixed scientific rules

The weighted six-node graph, depth-15 QAOA circuit, seeded 30-parameter initial
vector, NVIDIA FP64 simulator, random seed, scoring and convergence are fixed.
The objective is a noiseless statevector expectation, not a shot-noisy sample.
Do not edit the benchmark, evaluator, harness, reference or manifest.

Each experiment has at most 300 counted objective evaluations, including the
fixed initial point as call 1. All probes, finite differences, line searches,
restarts and preliminary optimization count. Call 300 is scored, then execution
stops before call 301. Lower observed energy wins, including evaluated probes;
a valid call-cap result can win without convergence. A 90-second subprocess
guard leaves reporting time inside this exercise's 120-second command timeout.

`call_cap` is a normal, valid budget stop, not an execution error. It can occur
before an optimizer completes its first iteration, leaving zero accepted
iterations. That alone does not mean its callback is broken; use the reported
status and error reason before proposing a callback repair.

Pre-optimization is allowed within a round: a cheap initial search, a subset
of parameters, or another representation followed by refinement. All stages
must use the same counted objective and fixed circuit. Do not import a winner's
parameter vector or carry optimized parameters between rounds. Every experiment
starts from the same supplied vector.

The initial point is already accepted iteration 0; do not call accepted at entry.
Call `accepted(parameters)` after every accepted iteration, including unchanged
accepted points. Keep the exact vector passed to objective rather than rebuilding
it by undoing floating-point perturbations. There must be new objective work
since the previous accepted report. Every SciPy minimize stage must explicitly
forward its accepted point; adapt the callback signature if its API passes extra
arguments. Never suppress callbacks to bypass convergence.

Before running a candidate, check every SciPy `minimize(...)` call, including
each hybrid stage, for an explicit `callback=accepted` or a wrapper such as
`callback=lambda xk: accepted(xk)`. Calling `accepted` inside the objective
does not replace an iteration callback: objective probes are not necessarily
accepted optimizer iterations. Preserve the callback even if a previous run
exhausted its budget before that callback fired.

Three consecutive accepted-energy changes <=1e-6, after at least five accepted
iterations, stop the round. Energies within 1e-6 of the raw best use convergence
or early return, then evaluator time, fewer calls, and earlier round as tie-breaks.
Missing or no-op callbacks are rejected before evaluation; fix that source and
retry the same unrecorded round. Keep failures that already have a ledger row.

## Evidence and live progress

Benchmark-result evidence for new proposals is limited to
`research/qaoa_depth15/results.tsv` and the compact printed feedback. You may
read the baseline, current optimizer and best valid source snapshot. General
optimizer documentation and the workshop QAOA/graph scripts are permitted.

Do not inspect traces, round logs, benchmark/evaluator internals, reference
parameters, tests, completed studies or external results for this benchmark
while choosing experiments. Similar final energies do not prove identical
trajectories or a local minimum, especially when the call budget was exhausted.

Tell the learner they can click **Open Live Optimizer Progress** while you work.
The HTML updates after each recorded experiment, including failures. Do not use
its embedded traces to propose experiments. If rendering fails, rebuild with
`python build_demo_widget.py` without repeating the recorded round. Timings in
the plot exclude agent reasoning and approval waits.

## Permitted optimizer changes

The researcher may change:

- `OPTIMIZER_LABEL`, `RATIONALE`, and `HYPOTHESIS`;
- the complete body of `optimize`;
- optimizer family, schedules, steps, termination, restarts, hybrids, and
  time-use strategy;
- permitted NumPy, SciPy, math, statistics, and random utilities;
- counted finite-difference, parameter-shift, stochastic, or other gradient
  estimators.

The required API remains:

```python
def optimize(
    objective,
    initial_parameters,
    initial_energy,
    max_calls,
    seed,
    accepted,
):
    ...
```

`max_calls` is the hard scientific budget of 300 total objective calls,
including the fixed initial evaluation. Optimizer code receives that value but
not the evaluator clock. It should budget its probes so it can finish cleanly,
or continue useful work until convergence, return, or the evaluator stops it
before call 301.

## Circuit-call accounting

- Every objective invocation is charged, including duplicate vectors.
- The fixed initial evaluation is call 1.
- At most 299 optimizer-initiated objective calls remain after the fixed start.
- Call 300 is recorded and scored, then the round stops before call 301.
- Finite differences, shifts, line searches, stochastic samples, restart
  probes, and SciPy evaluations all count.
- Each objective call evaluates one vector. Run experiments one at a time.
- `accepted(parameters)` reuses a counted observation and costs no call.
- No post-optimization circuit evaluations occur.
- Gradient construction must operate through the counted objective.
- No free CUDA-Q gradient, direct Hamiltonian access, alternate simulator, or
  hidden analytic energy is allowed.

## Anti-gaming rules

<!-- FIND ME 1: Fixed starting parameters and counted evaluations keep rounds comparable. -->

- Always begin from the provided `initial_parameters`.
- Do not replace or warm-start the fixed input.
- Do not hard-code parameter vectors, energies, or case-specific guesses
  learned from prior traces.
- Do not carry parameters or state between rounds.
- Generic algorithm constants and ledger-supported hyperparameters may be
  hard-coded.
- Optimizer code may not read files, environment variables, local modules,
  process state, evaluator internals, or clocks.
- Do not import CUDA-Q or call a simulator directly.
- Do not inspect, replace, monkey-patch, or introspect the objective or
  accepted callback.
- Do not persist state outside the recorded optimizer source.
- Do not intentionally waste time after useful optimization has ended.

The source audit rejects common file, process, network, reflection, CUDA-Q,
clock, and local-harness access.

## Completion

After exactly 20 rounds:

1. Run `python summarize_results.py` and read
   the generated summary to identify the winner under all close-tie rules,
   including elapsed time. Do not choose the earliest round before applying
   the preceding tie-breakers.
2. Copy the winning file from `research/qaoa_depth15/sources/` over
   `research/qaoa_depth15/optimizer.py` byte for byte. Do not reconstruct it
   or change even its docstring. Do not run an extra evaluation.
3. Write `research/qaoa_depth15/insights.md` using only the ledger and saved
   optimizer sources.
4. Write two or three sentences to
   `research/qaoa_depth15/figure_summary.txt` (not the study root).
5. Run:

   ```bash
   python summarize_results.py
   python plot_results.py
   python verify_study.py --complete
   ```

The three plots below are saved directly in the study root
`../optimizer/`, not in
`research/qaoa_depth15/`. Use these exact locations for file checks and links;
do not rerun experiments because a check used the wrong directory.

Required deliverables are:

- `../optimizer/lowest_energy_by_round.png`: lowest energy per round, with marker shape for
  convergence and color for new-best status;
- `../optimizer/energy_trajectories_3d.png`: static round × observe call × best-energy
  trajectories;
- `../optimizer/energy_trajectories_3d.html`: polished, rotatable, dependency-free
  NVIDIA-style demo widget;
- mechanical Markdown summaries, ledger, traces, logs, and source snapshots.

Keep `insights.md` brief (about 200 words). It must explain the winning optimizer, improvement over round 1,
which hypotheses helped or failed, convergence versus budget-cap behavior,
useful and wasteful optimizer mechanisms, reversals, failures, and evidence
that is weak or sensitive to the 300-observe boundary.

Check every comparison numerically: lower energy means more negative, and
status labels and call counts must match the ledger exactly. Distinguish
measured outcomes from explanations you have not tested. Identical results
from a few variants do not prove that defaults are optimal or that a method
generalizes. A losing hybrid may still beat one of its components. Report
improvement in energy units and the winning round's convergence/cap status;
do not claim global optimality or a general speedup from this one fixed case.

The completed verifier must pass before the study is reported as finished.

## Local documentation

Consult the [CUDA-Q documentation](https://nvidia.github.io/cuda-quantum/latest/) for API details. Only this study's permitted measured evidence establishes optimizer/decoder
performance; upstream examples and results are not study evidence.
