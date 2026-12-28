"""Run the 12-qubit GHZ example directly or under mpiexec."""
import sys
import cudaq

@cudaq.kernel
def ghz(n: int):
    q = cudaq.qvector(n)
    h(q[0])
    for i in range(n - 1):
        x.ctrl(q[i], q[i + 1])

distributed = "--mgpu" in sys.argv
if distributed:
    cudaq.mpi.initialize()
try:
    cudaq.set_target("nvidia", option="fp64,mgpu" if distributed else "fp64")
    counts = dict(cudaq.sample(ghz, 12, shots_count=10_000).items())
    assert sum(counts.values()) == 10_000
    assert set(counts) <= {"0" * 12, "1" * 12}
    if not distributed or cudaq.mpi.rank() == 0:
        print(counts)
finally:
    if distributed:
        cudaq.mpi.finalize()
