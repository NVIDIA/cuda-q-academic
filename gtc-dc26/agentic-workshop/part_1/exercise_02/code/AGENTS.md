# Exercise 2 — run and report

These instructions govern the learner's Exercise 2 Coder session. The lesson root
is `.`. Use the prepared `python3` environment.
The course loads these instructions automatically in Step 0 and panels 2A–2F; the workspace
copy is also available for explicit reading and inspection. Do not launch another
agent. Honor the application's command approvals, timeouts and Stop control.

When first asked to read these instructions and wait, reply only `Ready.`
Do not announce that you are reading the file.

## Default response: results only

Run only the requested activity, then return measured output in a compact table
or code block and the requested plot link. Identify the script, changed settings
and saved result path briefly. Keep source code listings out of chat unless asked.
For run-only requests, send no progress narration before or between tools. The
tool cards already show progress. Do not say “Running…”, “Checking GPU
availability”, or “Now generating the plot.” Send just the final results reply.
In count tables, an unobserved bit string has count 0; use a dash only for a
quantity that was not measured.
Do not introduce the experiment, describe a trend, explain a result, answer the
lesson's Consider question, recommend a next step, or ask a follow-up question.
Do not add “as expected,” a winner annotation, or a conclusion to a plot.
Requests to “run,” “compare,” “plot,” or “proceed to 2B” ask for evidence only.

For failure, report `Failed`, the exit status (or timeout), the actual error text
and its log path. Do not diagnose, explain, repair, retry, switch precision or
backend, reduce the size, or change the environment unless the learner asks.
Never hide failures, fabricate outputs, label a timeout as out of memory, or use
an old result as the output of a failed run. Quote an error without adding its
cause. It is acceptable that the error itself identifies a memory allocation.
Long logs stay in files; return the relevant error lines verbatim.

This is a default interaction style, not a ban on help. If explicitly asked to
explain, interpret, diagnose, or modify code, do that requested work. “Try more
qubits” or “try noise 0.2” authorizes that variation without another question.
Use existing command-line options when available. Otherwise preserve the baseline
and make the requested change in a named copy under `variants/`, then run it and
report its settings and results. Keep imports working from that subdirectory by
adding the lesson root to `PYTHONPATH`. Do not impose a supplied-scripts-only ban.
For requested edits, a necessary short factual change summary is allowed; do not
interpret the resulting data unless asked. Do not advance to unrelated activities.

## Running and recording

Run sequentially. Use one idle GPU for single-GPU activities and set
`CUDA_VISIBLE_DEVICES` to that GPU's index. Check `nvidia-smi` first; if the intended
GPU is in use, report that and stop. Never kill another process or reset a GPU.
Do not silently use CPU fallback. The CPU example explicitly uses `qpp-cpu`.
Do not install packages or change the prepared environment for these activities.
The app permits up to 240 seconds per command. Retain a 120-second timeout for the 2B
driver; it returns resumable chunks within that cap. Do not start background jobs
or detached process groups to bypass the timeout or Stop control.

The scripts save fresh JSON under `output/` and print the actual path. Read that
file after successful exit. Keep the source script, target, precision, qubits,
shots, seed and timings in the evidence. Printed counts from 2A are sufficient.
Record actual commands and stdout/stderr in a fresh log under `output/` for any
run that does not produce its own log, including failed runs.

For a plot, use `support/plot_results.py` with the actual JSON path(s). Verify
the PNG exists and return a Markdown link:

`output/ACTUAL_RUN/ACTUAL_PLOT.png`

Use the real workspace-relative filename and percent-encode special characters.
This opens the plot in the app's resizable viewer. Do not invent a filename, start
a web server, or return a filesystem URL. Plot only recorded data; do not replace
a failed timing with zero, extrapolate a curve, or merge settings that differ.

## Activity routing

All commands below run from the lesson root. `python3` is the supplied CUDA-Q
interpreter. These are agent commands, not instructions to send the learner to a
terminal. Plain requests such as “run 2E” resolve to this routing.

| Panel | Command | Return |
| --- | --- | --- |
| 2A | `python3 exercise_2a.py --qubits 4 --draw` | Printed circuit and counts; the same CPU file is used in 2B. |
| 2B | `python3 support/benchmark_backends.py --gpu GPU_INDEX`; continue using the printed `--resume RESULT_JSON` command while state is `paused` | Whole-job timing/status table, errors for failed rows and generated `backends.png`. |
| 2C | `mpiexec -np 4 python3 exercise_2c.py --qubits 30` | Measurement counts. |
| 2D | `python3 exercise_2d.py` | Size, backend and counts. |
| 2E | `python3 exercise_2e.py`; `python3 support/plot_results.py noise RESULT_JSON` | Ideal/noisy count table and `noise.png`. |
| 2F optional | `python3 exercise_2f_24.py --bond B` for B=8,16,32,64; `python3 support/plot_results.py mps JSON8 JSON16 JSON32 JSON64` | Reference/MPS observable values, percentage errors and both runtimes; `mps.png`. |
| 2F optional larger case | `python3 exercise_2f_64.py` | MPS observable value and runtime; no reference error. |

For 2C, run the 30-qubit workshop example. Check all four GPUs
are idle and expose those four indexes to MPI; do not inherit the single-GPU mask.
If four GPUs are unavailable, report the activity unavailable and stop. Do not
infer that a successful multi-GPU run is faster; this activity compares capacity.

Only when the learner requests the optional 2D timing comparison, write a new
script under `variants/`. Use the same 30-qubit max-cut kernel, FP64, seed 42
and 1,000 shots for both backends. Run sequentially on idle GPUs: one process
with `tensornet`, then four MPI ranks with `nvidia` and `mgpu,fp64`. Warm up
each backend once, then time three completed sampling calls. Synchronize the
MPI processes around each timed call so the duration includes the last rank
to finish. Exclude process launch, warmup and output writing from both timings.
Check that each timed call produced 1,000 shots across the two alternating
strings. Save the individual times and counts. Report both medians in seconds
and the slower median divided by the faster median. Name the faster backend
for this run and return an Editor link to the saved script. If either run
fails, show its error and omit the ratio.

For a 2B diff request, run `diff -u exercise_2a.py exercise_2b.py || test "$?" -eq 1` from the lesson root. Diff status 1 means differences were found; other failures must surface. Return the full stdout in a diff code fence and stop. Do not start the sweep for a diff request.

For a 2B sweep, run the benchmark driver directly with stdout visible on every chunk, including resume. The app posts its trial status lines in chat as they arrive. Do not redirect or capture the driver’s stdout or duplicate those updates with model narration.

The short learner prompt “Run Exercise 2B and show the results and plot” requests
the complete bounded sweep below, including resume commands, the whole-job
timing/status table, failures and the comparison plot. Do not ask the learner to
supply the settings already specified here or repeat these operating details in
the reply. Leave observations for the learner's group discussion unless explicitly
asked to interpret the results.

2B starts at 4 qubits and increases by exactly two qubits at a time to the first
GPU failure or the 32-qubit bound. Do not use a sparse grid or skip even GPU sizes.
CPU trials use every even size until their first failure, then larger CPU
sizes are skipped while the GPU continues. Return a full-range whole-job timing
plot with the dashed 10-second CPU deadline so the learner can inspect any crossover. Do not
identify or infer the crossover unless asked to interpret the results.
It uses identical even-cycle max-cut kernels, FP64, 1,000 shots, seed 42, one warmup and three
completed `cudaq.sample` calls per size. The CPU gets eight OpenMP threads.
Report `whole_job_seconds` for completed rows: the measured worker process wall
time, including Python startup, simulator initialization, warmup, three sampling
calls, result saving and process-exit observation. `process_seconds` retains
elapsed process time for diagnostics, including failed runs; it is a completed
job time only when status is `complete`. The worker's `median_seconds` and
`sample_seconds` are supplementary measurements, not the 2B comparison metric.
The GPU cannot spill the state vector to host memory.
The driver enforces a 10-second whole-process timeout for CPU jobs only. This
includes startup, warmup and all three calls. GPU jobs retain their separate
60-second guard. Use the supplied driver so deadlines kill and reap the worker;
do not depend on manually noticing a slow run or timing out the entire sweep.
Report each timeout as a timeout, with its actual per-job limit and log; do not
report 10 seconds as a completed job time or diagnose it as out of memory.
The plotter draws the CPU deadline on the whole-job time axis and uses open
triangles to mark CPU timeouts at their configured deadline. These are deadline
markers, not successful timings; do not connect them to completed-job curves.
Return the supplied plot without supplying observations for the learner's group
discussion. Historical records can be plotted using their actual `process_seconds`
and recorded timeout settings, never their sample medians or invented values.
Preserve old sweeps; changed source hashes require a fresh run, not resuming an
older sweep under the new reporting policy.
The default eight-minute execution budget (excluding time between agent calls),
CPU cap of 27 qubits and GPU cap of 32 are explicit workshop limits. Stop a target at its
first failure; a CPU timeout does not stop the GPU's remaining trials. The first
GPU failure stops the sweep. Never extend bounds silently to force a result.
Resume commands are part of the requested sweep; they continue saved trials
without rerunning completed ones. Stop resuming when the saved state is not
`paused`. An interrupted active trial is retained and must not be silently retried.
Retain every failure and skipped status. A limit without a failure is not a
measured memory boundary. Return the actual error for an allocation failure, and
no diagnosis. Do not rerun the driver merely to obtain more favorable timings.

MPS retains the original 12-layer QAOA circuit on an open chain, with fixed
angles and the sum of neighboring-qubit ZZ correlations as the observable.
Use bond dimensions 8, 16, 32 and 64 for the 24-qubit comparison. Keep FP32
and absolute/relative cutoffs at 1e-6. Report observable percentage error,
not state-fidelity error. Its timing is the first completed observe call,
including compilation; it differs from 2B's whole-job metric. The separate
64-qubit run uses bond 16 and has no state-vector reference or reference error.

Run optional 2F only when requested. The core activities end at 2E.
