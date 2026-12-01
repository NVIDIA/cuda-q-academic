# One hypothesis, one optimizer experiment, one result

This study runs 20 sequential experiments on a fixed depth-15, six-qubit QAOA
circuit. Each gets up to 300 circuit evaluations from the same initial vector.
The first records the untouched baseline. Later rounds test one hypothesis,
edit optimizer.py, execute it, and use its ledger result to choose the next idea.
There are no batches or model subagents. The learner can Stop and continue later.

Part 2 Exercise 2 starts this study, then invites learners to inspect the
FIND ME markers in `AGENTS.md`, `benchmark.py`, `evaluate.py`, and
`initial_optimizer.py` while it runs. Learner inspection does not permit the
research agent to use analytic shortcuts or change the fixed scientific rules.

The fixed baseline is `initial_optimizer.py` at this study's root; the editable
copy is `research/qaoa_depth15/optimizer.py`. Resolve file paths from the optimizer study directory.

Round 1 is a supplied, runnable SciPy COBYLA baseline: `rhobeg=1.0`,
`tol=1e-7`, `catol=0.0`, with accepted-iteration callbacks and the same
300-evaluation budget as later rounds. No optimizer implementation is needed
before this first run. Keep both baseline copies unchanged until it is recorded.

Use normal Python, entering this study folder in each command:

```bash
cd ../optimizer && python run_round.py qaoa_depth15
```

In a fresh study, that command runs only the baseline and records round 1.
To continue afterward, ask Coder to resume from the existing ledger through
round 20; do not erase or repeat the baseline.

The environment selects its pinned dependencies automatically for both Terminal
and Coder. The plot updates after each recorded round. Click Open Live Optimizer
Progress in the lesson to watch; a separately opened HTML tab needs reloading.
Read AGENTS.md for the scientific rules and permitted evidence. Initial cheap
searches, parameter subsets and refinement stages are allowed within each
round's same circuit-evaluation budget. No finished research is supplied.

Validate a fresh study with `python verify_study.py --ready`. After 20 rounds,
follow AGENTS.md for the summary, exact winner restoration and brief findings,
then run `python plot_results.py` and `python verify_study.py --complete`.
