# pip install cudaq-algorithms pyscf
# PySCF supplies the molecular integrals used in this example.
# X-DF and C-DF double factorization of the two-electron integrals,
# after Cohn, Motta and Parrish, PRX Quantum 2, 040352 (2021).
import numpy as np
import cudaq_algorithms as algorithms

df = algorithms.double_factorization


def water_mo_eri():
    from pyscf import ao2mo, gto, scf
    mol = gto.M(atom="O 0 0 0; H 0 0 0.957; H 0 0.926 -0.24",
                basis="sto-3g", verbose=0)
    mf = scf.RHF(mol).run()
    n = mf.mo_coeff.shape[1]
    return np.asarray(
        ao2mo.restore("s1", ao2mo.kernel(mol, mf.mo_coeff), n))


def main():
    eri = water_mo_eri()
    norm = np.linalg.norm(eri)

    # the factorization you built by hand, at full rank:
    # eigendecomposition of G is the first factorization used above
    full = df.explicit_double_factorization(
        eri, threshold=0.0,
        first_factorization="eigendecomposition")
    print(f"X-DF (eig) full rank: {full.num_leaves} leaves, "
          f"error {df.factorization_error(eri, full):.3e}")

    # the library default is pivoted Cholesky: different individual
    # leaves, same count at full rank, same reconstructed tensor
    chol = df.explicit_double_factorization(eri, threshold=0.0)
    print(f"X-DF (chol) full rank: {chol.num_leaves} leaves, "
          f"error {df.factorization_error(eri, chol):.3e}")

    np.testing.assert_allclose(df.factorization_error(eri, full), 0.0, atol=1e-8)
    np.testing.assert_allclose(df.factorization_error(eri, chol), 0.0, atol=1e-8)

    # stop early and the leaves you drop become the error
    for threshold in (1.0e-2, 1.0e-3, 1.0e-4):
        trunc = df.explicit_double_factorization(eri, threshold=threshold)
        rel = df.factorization_error(eri, trunc) / norm
        print(f"  threshold {threshold:.0e}: leaves={trunc.num_leaves:2d}  "
              f"rel error={rel:.3e}")

    # C-DF re-optimizes the rotations and cores at a fixed leaf budget
    for num_leaves in (2, 4):
        explicit = df.explicit_double_factorization(
            eri, threshold=0.0, max_num_leaves=num_leaves)
        compressed = df.compressed_double_factorization(
            eri, num_leaves=num_leaves, max_iterations=600)
        print(f"  leaves={num_leaves:2d}:  "
              f"X-DF {df.factorization_error(eri, explicit) / norm:.3e}   "
              f"C-DF {df.factorization_error(eri, compressed) / norm:.3e}")


if __name__ == "__main__":
    main()
