# pip install cudaq-algorithms
import cudaq
import numpy as np
from cudaq_algorithms import PauliLCU, sim_utils

# The sliders set the signed coefficients of I, X, Y and Z, respectively.
coefficients = [1.00, 1.00, 1.00, 1.00]
weights = np.abs(coefficients)
normalization = weights.sum()
beta = np.sqrt(weights / normalization)
low = np.hypot(beta[0], beta[1])
high = np.hypot(beta[2], beta[3])
angles = [
    2 * np.arctan2(high, low),
    2 * np.arctan2(beta[1], beta[0]) if low else 0.0,
    2 * np.arctan2(beta[3], beta[2]) if high else 0.0,
]


@cudaq.kernel
def lcu(th: list[float], h: list[float], system_bit: int):
    anc = cudaq.qvector(2)
    sys = cudaq.qubit()
    if system_bit == 1:
        x(sys)

    # PREPARE the label amplitudes from the coefficient magnitudes.
    ry(th[0], anc[0])
    x(anc[0])
    ry.ctrl(th[1], anc[0], anc[1])
    x(anc[0])
    ry.ctrl(th[2], anc[0], anc[1])

    # SELECT the Pauli for each active label. A negative coefficient
    # adds a minus sign only on the branch that selected that Pauli.
    if h[0] < 0.0:  # |00>: I needs only its sign
        x(anc[0])
        x(anc[1])
        z.ctrl(anc[0], anc[1])
        x(anc[1])
        x(anc[0])

    if h[1] != 0.0:  # |01>: X
        x(anc[0])
        x.ctrl([anc[0], anc[1]], sys)
        if h[1] < 0.0:
            z.ctrl(anc[0], anc[1])
        x(anc[0])

    if h[2] != 0.0:  # |10>: Y
        x(anc[1])
        y.ctrl([anc[0], anc[1]], sys)
        if h[2] < 0.0:
            z.ctrl(anc[0], anc[1])
        x(anc[1])

    if h[3] != 0.0:  # |11>: Z
        z.ctrl([anc[0], anc[1]], sys)
        if h[3] < 0.0:
            z.ctrl(anc[0], anc[1])

    # UNPREPARE by reversing the preparation gates.
    ry.ctrl(-th[2], anc[0], anc[1])
    x(anc[0])
    ry.ctrl(-th[1], anc[0], anc[1])
    x(anc[0])
    ry(-th[0], anc[0])


# One simulation per input basis state gives the two columns of H/alpha.
# anc[0], anc[1], sys are allocated in order, so rows 0 and 4 have label 00.
columns = []
for bit in (0, 1):
    state = np.asarray(cudaq.get_state(lcu, angles, coefficients, bit))
    columns.append(state[[0, 4]])
block = np.column_stack(columns)
print("H =", block * normalization)
print("P(00) for system input |0> =", np.linalg.norm(block[:, 0]) ** 2)

i, x_weight, y_weight, z_weight = coefficients
expected = [[i + z_weight, x_weight - 1j*y_weight],
            [x_weight + 1j*y_weight, i - z_weight]]
# The simulator may run in single precision, so allow float32 rounding.
np.testing.assert_allclose(block * normalization, expected, rtol=1e-5, atol=1e-6)

# CUDA-Q Algorithms can construct the encoding from the same signed terms.
terms = dict(zip("IXYZ", coefficients))
encoding = PauliLCU(terms)
kernel = encoding.encode_kernel()
for bit in (0, 1):
    psi = sim_utils.state_from(np.eye(2, dtype=complex)[:, bit].copy())
    output = np.asarray(cudaq.get_state(kernel, psi))
    good = sim_utils.good_subspace(encoding, output)
    np.testing.assert_allclose(good, block[:, bit], rtol=1e-5, atol=1e-6)
