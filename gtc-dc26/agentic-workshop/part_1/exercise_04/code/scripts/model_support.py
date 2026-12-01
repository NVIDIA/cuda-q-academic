"""Bookkeeping for Exercise 4; the learner-facing physics is in exercise_4a.py."""
import argparse
from datetime import datetime, timezone
import hashlib
import importlib.metadata
import itertools
import json
import math
from pathlib import Path
import platform
import sys
import numpy as np

SCHEMA = "maxcut.physical.v1"
I = np.eye(2, dtype=complex)
X = np.array([[0, 1], [1, 0]], dtype=complex)
Z = np.diag([1, -1]).astype(complex)
IDEAL = {"H": (X+Z)/np.sqrt(2), "X": X,
         "CX": np.array([[1,0,0,0],[0,1,0,0],[0,0,0,1],[0,0,1,0]], complex)}


def pauli_basis(n):
    matrices = {"I": I, "X": X, "Y": 1j*X@Z, "Z": Z}
    for letters in itertools.product("IXYZ", repeat=n):
        matrix = np.ones((1,1), complex)
        for letter in letters: matrix = np.kron(matrix, matrices[letter])
        yield "".join(letters), matrix


def dynamics_operator(matrix):
    import cudaq
    name = "maxcut_" + hashlib.sha256(matrix.tobytes()).hexdigest()
    cudaq.operators.define(name, [len(matrix)], lambda: matrix, override=True)
    return cudaq.operators.instantiate(name, [0])


def prepare_channel(gate, hamiltonian, t1_us, tphi_us):
    import cudaq
    import cupy as cp
    n = 2 if gate == "CX" else 1
    d = 2**n
    reference = np.eye(d)
    phi = np.eye(d).ravel()/np.sqrt(d)
    initial = cudaq.State.from_data(cp.asarray(np.outer(phi,phi), dtype=cp.complex128, order="F"))
    collapse = []
    lowering = np.array([[0,1],[0,0]], complex)
    for j in range(n):
        for local in (lowering/np.sqrt(t1_us), Z/np.sqrt(2*tphi_us)):
            operator = np.ones((1,1), complex)
            for k in range(n): operator = np.kron(operator, local if k == j else I)
            collapse.append(dynamics_operator(np.kron(operator,reference)))
    return dynamics_operator(np.kron(hamiltonian,reference)), {0:d*d}, initial, collapse


def extract_noise(result, gate):
    d = len(IDEAL[gate])
    # E = N after U: move U^-1 onto the noiseless reference of the Choi state.
    change = np.kron(np.eye(d), IDEAL[gate].conj())
    choi = change @ np.array(result.final_state()) @ change.conj().T
    return characterize_error_choi(choi, 2 if gate == "CX" else 1)


def characterize_error_choi(choi, qubits):
    """Validate a normalized post-gate Choi state and take its Bell diagonal.

    This diagonal is a physical probability distribution for any CPTP input
    channel, including non-Pauli noise. Replacing the whole channel by that
    diagonal is the approximation: coherent terms and relaxation's nonunital
    shift are discarded. Within-CX Pauli correlations are retained. Tiny
    negative probabilities from floating-point roundoff alone are clipped.
    """
    d = 2**qubits
    choi = np.asarray(choi, dtype=complex)
    if choi.shape != (d*d, d*d) or not np.all(np.isfinite(choi)):
        raise RuntimeError("Invalid Choi shape or nonfinite entries")
    tolerance = 1e-10
    if not np.allclose(choi, choi.conj().T, atol=tolerance, rtol=0):
        raise RuntimeError("Choi state is not Hermitian")
    # Trace over the output (system) must leave the reference maximally mixed.
    marginal = np.trace(choi.reshape(d, d, d, d), axis1=0, axis2=2)
    if not np.allclose(marginal, np.eye(d)/d, atol=tolerance, rtol=0):
        raise RuntimeError("Pulse channel is not trace preserving")
    minimum_eigenvalue = float(np.linalg.eigvalsh(choi).min())
    if minimum_eigenvalue < -tolerance:
        raise RuntimeError("Pulse channel is not completely positive")
    phi = np.eye(d).ravel()/math.sqrt(d)
    probabilities = {}
    for label, pauli in pauli_basis(qubits):
        bell = np.kron(pauli, np.eye(d)) @ phi
        value = float(np.vdot(bell, choi @ bell).real)
        if not -tolerance <= value <= 1+tolerance:
            raise RuntimeError("Invalid Bell probability")
        probabilities[label] = float(np.clip(value, 0, 1))
    total = sum(probabilities.values())
    if abs(total-1) > tolerance:
        raise RuntimeError("Bell probabilities are not normalized")
    probabilities = {label: value/total for label, value in probabilities.items()}
    fe = probabilities["I"*qubits]
    # This scalar is a summary ONLY; consumers use the whole distribution.
    return dict(average_gate_fidelity=(d*fe+1)/(d+1),
                entanglement_fidelity=fe, pauli_error_probability=1-fe,
                pauli_probabilities=probabilities,
                error_choi=[[[float(z.real), float(z.imag)] for z in row] for row in choi],
                choi_minimum_eigenvalue=minimum_eigenvalue)



def provenance():
    sources = {p.name: hashlib.sha256(p.read_bytes()).hexdigest()
               for p in sorted(Path(__file__).parent.glob("*.py"))}
    versions = {}
    for package in ("cudaq", "cuda-quantum-cu12", "cuda-quantum-cu13", "numpy", "cupy-cuda12x", "cupy-cuda13x"):
        try: versions[package] = importlib.metadata.version(package)
        except importlib.metadata.PackageNotFoundError: pass
    return dict(created_utc=datetime.now(timezone.utc).isoformat(), python=platform.python_version(),
                packages=versions, source_sha256=sources, command=sys.argv)


def save_json(path, data):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    # Never replace an existing learner model/result.
    with path.open("x") as f: json.dump(data, f, indent=2, allow_nan=False)
    return path


def positive(value):
    n = int(value)
    if n < 1: raise argparse.ArgumentTypeError("must be positive")
    return n


def physics_args():
    p = argparse.ArgumentParser(description="Simulate H/X/CNOT pulses and save their noise model.")
    p.add_argument("--coupling", type=float, default=1.)
    p.add_argument("--t1-us", type=float, default=60.)
    p.add_argument("--output", type=Path, default=Path("output/noise-model.json"))
    a = p.parse_args()
    if not math.isfinite(a.coupling) or not .25 <= a.coupling <= 8: p.error("coupling must be in [0.25,8]")
    if not math.isfinite(a.t1_us) or not .05 <= a.t1_us <= 1e6: p.error("T1 must be in [.05,1000000] microseconds")
    if a.output.exists(): p.error("output already exists; choose a new filename")
    return a


def algorithm_args():
    p = argparse.ArgumentParser(description="Run the 8-qubit max-cut circuit using a saved noise model.")
    p.add_argument("--noise-model", type=Path, required=True)
    p.add_argument("--output", type=Path, default=Path("output/maxcut-results.json"))
    p.add_argument("--shots", type=positive, default=1000000)
    p.add_argument("--seed", type=int, default=42)
    p.add_argument("--target", choices=["nvidia", "density-matrix-cpu"], default="nvidia")
    p.add_argument("--ideal", action="store_true", help="verification only: apply no gate noise")
    a = p.parse_args()
    if a.output.exists(): p.error("output already exists; choose a new filename")
    return a


def read_model(path):
    model = json.loads(Path(path).read_text())
    if model.get("schema") != SCHEMA: raise ValueError("Use a noise model produced by the current exercise_4a.py")
    if model.get("status") != "complete": raise ValueError("Noise model is not complete")
    for gate in ("H", "X", "CX"):
        entry = model["gates"][gate]
        n = 2 if gate == "CX" else 1
        p = entry["pauli_probabilities"]
        if set(p) != {label for label, _ in pauli_basis(n)}: raise ValueError("Incorrect Pauli labels")
        if any(not math.isfinite(v) or not 0 <= v <= 1 for v in p.values()) or abs(sum(p.values())-1)>1e-9:
            raise ValueError("Invalid Pauli probabilities")
        packed = np.asarray(entry["error_choi"])
        checked = characterize_error_choi(packed[...,0]+1j*packed[...,1],n)
        if any(abs(p[k]-checked["pauli_probabilities"][k])>1e-9 for k in p):
            raise ValueError("Saved probabilities do not match the saved channel")
        for field in ("average_gate_fidelity", "entanglement_fidelity", "pauli_error_probability"):
            value = entry[field]
            if not math.isfinite(value) or abs(value-checked[field]) > 1e-9:
                raise ValueError(f"Saved {field} does not match the saved channel")
        if not math.isfinite(entry["duration_us"]) or entry["duration_us"] <= 0:
            raise ValueError("Invalid pulse duration")
    return model


def wilson(successes, shots):
    z = 1.959963984540054
    p = successes/shots
    denom = 1+z*z/shots
    center = (p+z*z/(2*shots))/denom
    half = z*math.sqrt(p*(1-p)/shots+z*z/(4*shots*shots))/denom
    return [max(0.,center-half), min(1.,center+half)]


def save_algorithm(args, model, counts, elapsed):
    counts = dict(sorted((str(k),int(v)) for k,v in counts.items()))
    if sum(counts.values()) != args.shots or any(len(k)!=8 or set(k)-set("01") for k in counts):
        raise ValueError("Unexpected measured bit strings or shot total")
    success = sum(counts.get(k,0) for k in ("01010101","10101010"))
    result = dict(schema="maxcut.application.v1", status="complete", device=model["device"],
                  noise_model=str(args.noise_model), noise_model_sha256=hashlib.sha256(args.noise_model.read_bytes()).hexdigest(),
                  noise_model_snapshot=model, target=args.target, seed=args.seed, shots=args.shots,
                  qubits=8, gate_counts={"H":1,"X":4,"CX":7}, ideal=args.ideal,
                  successful_bitstrings=["01010101","10101010"], successes=success,
                  success_probability=success/args.shots, wilson95=wilson(success,args.shots),
                  counts=counts, elapsed_seconds=elapsed, provenance=provenance())
    save_json(args.output,result)
    lo,hi=result["wilson95"]
    print(f"Maximum-cut success: {success}/{args.shots} = {100*success/args.shots:.4f}%")
    print(f"95% sampling interval: [{100*lo:.4f}%, {100*hi:.4f}%]")
    print(f"Saved: {args.output}")
    return result
