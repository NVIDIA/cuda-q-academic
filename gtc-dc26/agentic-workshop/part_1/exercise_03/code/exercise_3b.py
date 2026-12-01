"""Explore the layers widget's simplest circuit with CUDA-Q Logical.

Circuit adapted from the widget's dj_constant example:
https://nvidia.github.io/cuda-q-academic/interactive_widgets/cudaq-logical-layers.html
Target API: https://nvidia.github.io/cuda-quantum/latest/preview/logical/index.html
"""
import cudaq
import cudaq.logical as cql
from cudaq.logical.qec import steane
from collections import Counter
from math import ceil, sqrt


# The widget's constant-oracle circuit. Only q0 and q1 are measured.
# Preserve the gates displayed in the widget when estimating their resources.
@cudaq.kernel(disable_quantum_optimization=True)
def dj_constant():
    q = cudaq.qvector(3)
    h(q[2])
    s(q[2])
    s(q[2])
    h(q[0])
    h(q[1])
    h(q[0])
    h(q[1])
    mz(q[0])
    mz(q[1])


# First check the ideal circuit's output.
cudaq.set_target("qpp-cpu")
cudaq.set_random_seed(42)
counts = cudaq.sample(dj_constant, shots_count=1000)
assert dict(counts.items()) == {"00": 1000}


# Use the widget's Steane encoding and physical gate implementations.
code = cql.codes.Steane
architecture = cql.devices.QECArchitecture(
    "steaneCliffords", code.default_encoding,
    link_roots=(steane.prepare_zero_gadget, steane.prepare_plus_gadget,
                steane.transversal_h, steane.steane_logical_s,
                steane.transversal_cx, cql.gadgets.measure_z(code)),
)

# Layout A groups consecutive code-block sites on alternate grid rows/columns.
# The widget counts the whole occupied region (including routing sites).
# Empty Region B contributes no sites or operations to its displayed metrics.
capacity = 3
code_sites = capacity * code.block.size
block_columns = ceil(sqrt(code_sites))
block_rows = ceil(code_sites / block_columns)
rows, columns = 2 * block_rows - 1, 2 * block_columns - 1
region_sites = rows * columns
sites = [2 * (i // block_columns) * columns + 2 * (i % block_columns)
         for i in range(code_sites)]
builder = cql.devices.DeviceBuilder("RegionA")
logical = builder.logical.add_compute(
    name="compute_A", capacity=capacity,
    capabilities=(cql.architecture.capability.logical_measurement,))
encoded = builder.qec.bind(logical, architecture=architecture)
physical = builder.physical.add_qubits(
    region_sites, name="carriers_A",
    topology=cql.architecture.Topology.grid(rows=rows, columns=columns),
    native_actions=cql.architecture.physical_actions.clifford_set(),
    native_instruments=(cql.architecture.physical_instruments.MZ,
                        cql.architecture.physical_instruments.MPP),
    capabilities=(cql.architecture.NATIVE_PAULI_PRODUCT_ROTATION,))
patches = tuple(physical[tuple(sites[i:i + code.block.size])]
                for i in range(0, code_sites, code.block.size))
builder.physical.bind(encoded, to=physical, patches=patches)
builder.physical.set_operating_point(timing={
    "cycle_ns": 1000.0, "surface_cycle_ns": 1000.0, "mpp_ns": 3000.0,
    "rpp_ns": 3000.0, "condition_ns": 1000.0,
})

# Capture the widget's P0 logical program from the CUDA-Q kernel.
class CaptureProgram(cql.targets.ProgramBackend):
    def compile(self, source, **options):
        self.program = super().compile(source, **options)
        return self.program


backend = CaptureProgram(next_backend=cql.targets.estimator.runtime_endpoint)
cudaq.set_target(cql.targets.Target.from_backend("capture", backend))
cudaq.estimate(dj_constant)
p0 = backend.program

# Compile through placement, error-correcting code, and physical operations.
device = builder.build()
refs = [ref for group in p0.values for ref in group]
assert len(refs) == capacity
placement = tuple(cql.architecture.local(ref, at=device.logical.compute_A, slot=i)
                  for i, ref in enumerate(refs))
p1 = cql.compiler.place(p0, device=device, placement=placement)
p2 = cql.compile(p1, device=device, pipeline=cql.compiler.pipelines.qec())
p3 = cql.compile(p2, device=device, pipeline=cql.compiler.pipelines.physical())
schedule = cql.compiler.schedule(p3)
for stage in (p0, p1, p2, p3, schedule.build):
    assert stage.module.operation.verify()

# Count physical operations in the compiled program, including batched lanes.
def walk(op):
    yield op
    for region in op.regions:
        for block in region.blocks:
            for child in block.operations:
                yield from walk(child.operation)


gates = Counter()
for op in walk(p3.module.operation):
    if op.name == "phys.apply":
        lanes = op.attributes["batch_lanes"].value if "batch_lanes" in op.attributes else 1
        gates[op.attributes["action"].value] += lanes

print("Deutsch–Jozsa (constant) · all three qubits in Region A · Steane code · grid")
print("| Resource estimate | Value |")
print("|---|---:|")
print(f"| Physical qubits in use | {region_sites} |")
print(f"| Qubits in active code blocks | {len(refs) * code.block.size} |")
print(f"| Physical gate operations | {sum(gates.values())} |")
print(f"| Routing SWAPs included above | {gates['swap']} |")
print(f"| Scheduled algorithm duration (µs) | {schedule.makespan_ns / 1000:g} |")
