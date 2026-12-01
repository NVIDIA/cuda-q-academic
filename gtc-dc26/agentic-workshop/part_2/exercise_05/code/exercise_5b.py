#!/usr/bin/env python3
# SPDX-FileCopyrightText: Copyright (c) 2026 NVIDIA CORPORATION & AFFILIATES.
# SPDX-License-Identifier: Apache-2.0
"""Compact adaptation of NVIDIA/Ising-Decoding cookbook/predecoder.ipynb.

Compare four decoding strategies on the same 5,000 simulated distance-9 memory experiments.
Run with python3; relaunch into the image's isolated decoder interpreter.
"""
import os
from pathlib import Path
import sys

RUNTIME = Path('/opt/ising-decoder')
if Path(sys.prefix) != RUNTIME / 'venv':
    launcher = RUNTIME / 'run-python'
    if not launcher.exists():
        raise SystemExit('Part 2 Exercise 5 runtime is not installed. Ask the instructor to build the decoder image.')
    os.execv(str(launcher), [str(launcher), str(Path(__file__).resolve()), *sys.argv[1:]])

MODEL = RUNTIME / 'model/ising_decoder_surface_code_1_fast_r9_v1.0.77_fp16.safetensors'
if not MODEL.is_file():
    raise SystemExit('Bundled decoder weights are missing. Ask the instructor to rebuild the image.')
import torch
if not torch.cuda.is_available():
    raise SystemExit('This exercise needs one NVIDIA GPU; CUDA is unavailable.')
torch.set_num_threads(1)
print('Simulating 5,000 distance-9 surface-code experiments (9 rounds, p=0.005).', flush=True)
import numpy as np
import pymatching
from types import SimpleNamespace

from qec.noise_model import NoiseModel
from qec.surface_code.memory_circuit import MemoryCircuit
from model.registry import get_model_spec
from model.factory import ModelFactory
from evaluation.logical_error_rate import PreDecoderMemoryEvalModule, _build_stab_maps

# ── 1. Generate syndrome data ────────────────────────────────────────────────
distance, n_rounds, basis, code_rotation, num_samples = 9, 9, "X", "XV", 5000

noise = NoiseModel.from_single_p(0.005)
p_max = noise.get_max_probability()  # largest value across all 25 params (~2p/3)

circ = MemoryCircuit(
    distance=distance, n_rounds=n_rounds, basis=basis, code_rotation=code_rotation,
    idle_error=p_max, sqgate_error=p_max, tqgate_error=p_max,
    spam_error=(2/3)*p_max, noise_model=noise, add_boundary_detectors=True,
)
circ.set_error_rates()

shots       = circ.stim_circuit.compile_sampler(seed=42).sample(num_samples)

conv        = circ.stim_circuit.compile_m2d_converter()
dets_obs    = conv.convert(measurements=shots, append_observables=True)
num_obs     = circ.stim_circuit.num_observables
detectors   = dets_obs[:, :-num_obs].astype(np.uint8)   # shape: (shots, n_detectors)
observables = dets_obs[:, -num_obs:].astype(np.uint8)   # shape: (shots, n_observables)

dem = circ.stim_circuit.detector_error_model(
    decompose_errors=True,       # split multi-detector errors into pairs for graph compatibility
    approximate_disjoint_errors=True,  # merge nearly-identical error mechanisms
)

# ── 2. Load pre-trained model ────────────────────────────────────────────────

model_id = 1
spec     = get_model_spec(model_id)

model_cfg = SimpleNamespace(
    code="surface", distance=distance, n_rounds=n_rounds,
    model=SimpleNamespace(
        version="predecoder_memory_v1",
        num_filters=list(spec.num_filters), kernel_size=list(spec.kernel_size),
        dropout_p=0.0, activation="gelu", input_channels=4, out_channels=4,
    ),
)
model = ModelFactory.create_model(model_cfg)

from safetensors.torch import load_file
model_path = MODEL
sd = load_file(model_path, device="cpu")
sd = {(k[7:] if k.startswith("module.") else k): v for k, v in sd.items()}
# Preserve the bundled checkpoint's FP16 tensors instead of copying into FP32 parameters.
model.load_state_dict(sd, assign=True)
model.eval()

# ── 3. Build inference pipeline ──────────────────────────────────────────────

device = torch.device("cuda")
model  = model.to(device)

maps = _build_stab_maps(distance, code_rotation)

eval_cfg = SimpleNamespace(
    distance=distance,
    test=SimpleNamespace(meas_basis_test=basis, th_data=0.0, th_syn=0.0,
                         sampling_mode="threshold", temperature=1.0,
                         temperature_data=None, temperature_syn=None, n_rounds=n_rounds),
    data=SimpleNamespace(code_rotation=code_rotation),
    enable_fp16=True,
)
pipeline = PreDecoderMemoryEvalModule(model, eval_cfg, maps, device).to(device)
pipeline.eval();


# 4. Compare logical accuracy and the syndrome passed to matching.
# Keep the cookbook's one 5,000-shot batch and four correction strategies.
BATCH = num_samples
matcher = pymatching.Matching.from_detector_error_model(dem)
truth = observables[:, 0]

print(f'Ising device: {torch.cuda.get_device_name()} (FP16 inference); PyMatching: CPU.', flush=True)
print('Comparing four decoding strategies on the same 5,000 shots...', flush=True)
baseline = matcher.decode_batch(detectors)[:, 0]
with torch.inference_mode():
    batch = torch.from_numpy(detectors).to(device)
    # Returning to CPU waits for GPU completion before residual matching.
    out = pipeline(batch).to('cpu').numpy().astype(np.uint8)
residual = out[:, 1:]
remaining = matcher.decode_batch(residual)[:, 0]
combined = out[:, 0] ^ remaining

names = ['Undecoded', 'PyMatching only', 'Ising alone', 'Ising + PyMatching']
predictions = [np.zeros_like(truth), baseline, out[:, 0], combined]
errors = [int(np.count_nonzero(pred != truth)) for pred in predictions]
rates = [count / num_samples for count in errors]
before, after = int(detectors.sum()), int(residual.sum())
reduction = 1 - after / before if before else None
print(f'\n{"Strategy":<23} {"Logical errors":>14} {"Logical error rate":>19}')
for name, count, rate in zip(names, errors, rates):
    print(f'{name:<23} {count:>7,d} / {num_samples:,} {rate:>18.2%}')
print(f'\nFired detection events passed to PyMatching: {before:,} original -> {after:,} residual')
print(f'Mean fired events per shot: {before / num_samples:.4f} -> {after / num_samples:.4f}')
if reduction is not None:
    print(f'Detection-event reduction: {reduction:.2%}')
print('Both matching paths receive all 5,000 syndromes; Ising reduces their fired bits.')
print('Event counts describe syndrome sparsity, not an operation count or speedup factor.')
print('Small logical-error differences in 5,000 shots have sampling uncertainty.')
print('No timing comparison: GPU predecoding adds more cost than it saves for this small T4 example.')

import json
import matplotlib.pyplot as plt
from matplotlib.ticker import PercentFormatter, StrMethodFormatter
output = Path(__file__).resolve().parent
results = dict(shots=num_samples, distance=distance, rounds=n_rounds, p=0.005,
               seed=42, batch_size=BATCH, device=torch.cuda.get_device_name(),
               model_dtype=str(next(model.parameters()).dtype), inference_precision='FP16',
               decoder=names, logical_errors=errors, logical_error_rates=rates,
               detector_bits_before=before, detector_bits_after=after,
               detector_bits_per_shot_before=before / num_samples,
               detector_bits_per_shot_after=after / num_samples,
               detector_event_reduction_fraction=reduction,
               detector_positions_per_shot=int(detectors.shape[1]))
(output / 'results.json').write_text(json.dumps(results, indent=2) + '\n')
fig, axes = plt.subplots(1, 2, figsize=(12, 4.8), layout='constrained')
labels = ['Undecoded', 'PyMatching\nonly', 'Ising alone', 'Ising +\nPyMatching']
colors = ['#777777', '#76b900']
quality_rates = rates
quality_errors = errors
bars = axes[0].bar(labels, quality_rates, color=['#aaaaaa', '#777777', '#3b8fa3', '#76b900'])
axes[0].bar_label(bars, labels=[f'{rate:.2%}\n({count} / {num_samples:,})'
                              for rate, count in zip(quality_rates, quality_errors)], padding=4)
axes[0].yaxis.set_major_formatter(PercentFormatter(xmax=1))
axes[0].set_ylabel('Logical error rate (errors / shots)')
axes[0].set_title('Logical accuracy — lower error rate is better')
bars = axes[1].bar(['Original syndromes', 'After Ising predecoding'], [before, after], color=colors)
axes[1].bar_label(bars, labels=[f'{count:,}' for count in [before, after]], padding=4)
axes[1].yaxis.set_major_formatter(StrMethodFormatter('{x:,.0f}'))
axes[1].set_ylabel('Fired detection events across 5,000 shots')
axes[1].set_title('Syndrome passed to PyMatching')
for ax in axes:
    ax.margins(y=0.30)
    ax.spines[['top', 'right']].set_visible(False)
fig.suptitle('Ising predecoding: logical accuracy and syndrome reduction')
fig.savefig(output / 'comparison.png', dpi=150)
plt.close(fig)
print('Saved comparison.png and results.json beside this script.')
