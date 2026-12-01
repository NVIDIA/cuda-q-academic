# Study state: ready

- Case: `qaoa_depth15`
- Graph: workshop weighted N=6 `small` graph
- QAOA layers: 15
- Parameters: 30 (`gamma[0:15]`, then `beta[0:15]`)
- Rounds: 20 sequential
- Scientific budget per round: 300 counted observes, including the fixed start
- Secondary evaluator time guard: 120 seconds
- Subprocess safety timeout: 90 seconds
- Convergence tolerance: `1e-6`
- Convergence patience: 3 accepted iterations
- Minimum accepted optimizer iterations: 5
- Close-energy tie tolerance: `1e-6`
- Score: lowest completed energy, with convergence/early-finish tie-breaks
- Exact weighted Max-Cut energy: `-5.797` (diagnostic only)
- Simulator: CUDA-Q `nvidia` target with `fp64`
- Round-one optimizer: COBYLA (`rhobeg=1.0`, `tol=1e-7`, `catol=0.0`)
- Proposal roles: one hypothesis at a time, adapting from the previous result
- Runtime ledgers and generated deliverables: absent

Call-capped non-converged rounds remain valid. The evaluator never begins call
301 and preserves the best energy among completed calls.
