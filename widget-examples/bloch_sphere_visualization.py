# pip install cudaq qutip matplotlib
import cudaq
import numpy as np
import qutip


cudaq.set_target("qpp-cpu")  # One qubit can run on the CPU.


# Match the widget’s radius; rotation angles in the circuit use radians.
radius = 1.0  # 1: pure; 0: maximally mixed; between: partially mixed


@cudaq.kernel
def circuit():
    qubit = cudaq.qubit()
    # Add gates here, or build a circuit in the widget.


state = cudaq.get_state(circuit)
psi = np.array(state)

# Mix the circuit output with I/2 using ordinary matrix arithmetic.
# The same matrix results from rotating a mixed input with this radius.
rho = radius * np.outer(psi, psi.conj()) + (1 - radius) * np.eye(2) / 2
print("Density matrix:\n", np.round(rho, 3))
print("Purity:", np.trace(rho @ rho).real)

sphere = qutip.Bloch()
sphere.vector_color = ["#76b900"]
if radius == 0:
    sphere.point_color = ["#76b900"]
    sphere.add_points([0, 0, 0])
else:
    sphere.add_states(qutip.Qobj(rho))
cudaq.show(sphere)
