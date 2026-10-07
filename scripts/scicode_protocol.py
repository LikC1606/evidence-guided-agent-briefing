#!/usr/bin/env python3
"""EGAB method units for SciCode (scientific-computing code generation).

SciCode hands the model a scientific problem and asks it to implement one
sub-step at a time; earlier sub-steps' code stays in scope, so a later step may
call a function written earlier. The failure modes we target are therefore
scientific-computing specific, not library-API specific: unit/sign conventions,
array-shape discipline, numerical stability, and honouring the exact return
contract the step asks for.

The structured brief and the prose control are rendered from the SAME unit
sentences, so the arm contrast isolates presentation (structure) from content.
"""

from __future__ import annotations

import re

PROTOCOL_UNITS = r"""## EGAB Protocol Brief - scientific computing

### Method Unit 1: restate the physical/mathematical contract
- Translate the step description into the exact input -> output mapping first:
  which symbols are inputs, what each represents, and what the return value must be.
- Pin down units, sign conventions and normalisation (e.g. radians vs degrees,
  log base, probability vs amplitude) before writing any code; the hidden tests
  compare numbers, so a convention slip shows up as an allclose failure.

### Method Unit 2: shape, dtype and index conventions
- State the expected shape/dtype of every array you return and reshape explicitly
  rather than relying on broadcasting to "just work".
- Scientific code indexes from 0 but textbook formulas often index from 1; convert
  deliberately. Keep axis order consistent (row-major state vectors, column vectors
  as (d,1) when a matrix product needs it).
- Complex amplitudes must stay complex128; casting to float silently drops physics.

### Method Unit 3: reuse the previous steps' functions verbatim
- Earlier steps are in scope. Call their functions by the exact name and signature
  in their headers; do not re-implement them and do not assume extra arguments.
- If the step says "using the <f> function", your solution must actually call <f>.

### Method Unit 4: numerical stability and tolerances
- Prefer numerically stable formulations (log-sum-exp, solving a linear system with
  `sp.linalg.solve` instead of forming an explicit inverse, vectorised reductions
  instead of Python loops over floats).
- Guard against the special cases the description mentions (zero/near-zero
  denominators, empty or single-element sets, singular matrices) with the correct
  mathematical limit rather than an arbitrary epsilon guess.

### Method Unit 5: match the declared return line
- End the function with exactly the `return <expr>` the header/return line declares,
  returning the computed object, not a dict or a tuple unless that is what is asked.
- Do not print, do not run the example, and do not include imports or the other
  steps' code; only the body for this step, inside the provided header.
"""


def render_protocol(units_text: str) -> str:
    return units_text.strip()


def render_prose(units_text: str) -> str:
    """Render the same unit sentences as flowing prose (structure removed)."""
    body = re.sub(r"^#{2,3} .*\n", "", units_text.strip(), count=1)
    blocks = [b for b in re.split(r"\n(?=### )", body.strip()) if b.strip()]
    pieces: list[str] = []
    for block in blocks:
        lines = block.splitlines()
        if lines and lines[0].startswith("### "):
            heading = re.sub(r"^Method Unit \d+:\s*", "", lines[0][4:].strip())
            lines = lines[1:]
            if heading.lower().startswith("egab protocol"):
                continue
            pieces.append(heading[0].upper() + heading[1:] + ".")
        bullets: list[str] = []
        current: str | None = None
        for line in lines:
            if not line.strip():
                continue
            if line.lstrip().startswith("- "):
                if current:
                    bullets.append(current)
                current = line.lstrip()[2:].strip()
            elif current is not None:
                current += " " + line.strip()
            else:
                current = line.strip()
        if current:
            bullets.append(current)
        pieces.extend(b if b.endswith(".") else b + "." for b in bullets)
    return " ".join(pieces)


if __name__ == "__main__":
    print(render_protocol(PROTOCOL_UNITS))
    print("\n----PROSE----\n")
    print(render_prose(PROTOCOL_UNITS))


# --- EGAB-3: domain-routed method units (content enrichment) ------------------
# Routed by keywords in the problem name/description; these add concrete method
# knowledge to the generic protocol above. As before, structured and prose arms
# carry the exact same sentences.

DOMAIN_UNITS: dict[str, str] = {
    "numerical_linear_algebra": r"""### Routed Unit N1: iterative linear solvers
- State the iteration you are implementing and its update rule before coding:
  Jacobi updates all components from the previous vector; Gauss-Seidel updates in
  place and reuses the newest value. The two differ only in that detail.
- Convergence is checked on the residual `||b - A x||`, not on `||x_new - x||` alone;
  use the exact stopping criterion the description names.
- Never invert a matrix to solve a system; use the triangular solve / `sp.linalg.solve`.

### Routed Unit N2: orthogonalisation and eigensolvers
- Gram-Schmidt: subtract the projection on every previously built vector, then
  normalise; modified Gram-Schmidt re-subtracts against the *updated* vectors.
- Lanczos/Arnoldi: the tridiagonal/Hessenberg recursion uses the previous two
  vectors and the inner products `alpha_i = <v_i, A v_i>`; keep the sign convention
  the description fixes.
""",
    "quantum": r"""### Routed Unit Q1: state and operator conventions
- A state is a complex vector of norm 1; a density matrix is Hermitian,
  positive semi-definite, unit trace. Keep `complex128` throughout.
- `|j>` in d dimensions is the unit vector with a 1 at index j; a bipartite state
  of systems of dimension d is a (d*d,) vector under the standard Kronecker order
  (system A slower, B faster) unless the description says otherwise.

### Routed Unit Q2: channels and measurement
- Kraus operators satisfy sum_k K_k^dagger K_k = I; apply them as
  rho -> sum_k K_k rho K_k^dagger with the correct subsystem indices.
- Partial trace over subsystem S sums the diagonal blocks of S; permute the tensor
  factors into the order (kept, traced) first with the provided `syspermute`.
- Von Neumann entropy is -sum_i lambda_i log2(lambda_i) with eigenvalues clipped at 0.

### Routed Unit Q3: variational / SCF
- Energy expectation is <psi|H|psi>/<psi|psi>; the SCF loop re-diagonalises the
  Fock/density matrix until the density (or energy) change is below tolerance.
- When building a Hamiltonian, respect the symmetry/anti-symmetry the description
  requires (e.g. symmetric stiffness matrix, Hermitian H).
""",
    "stat_mech_md": r"""### Routed Unit M1: periodic boundaries and minimum image
- Wrap coordinates with `np.mod(r, L)` and use the minimum-image convention
  `d - L*np.round(d/L)` for every pairwise displacement; distances are built from
  the minimum image, not the raw difference.
- Energy and force must be consistent: F = -dU/dr; check the sign.

### Routed Unit M2: thermostats, barostats, integrators
- Velocity Verlet: update positions with the current velocity, recompute forces,
  then update velocities with the average of old and new forces.
- Berendsen thermostat rescales velocities by sqrt(1 + dt/tau*(T0/T - 1));
  the barostat rescales positions and the box by a factor derived from the
  pressure difference. Keep the reference temperature/pressure in the correct units.

### Routed Unit M3: ensembles and observables
- Averages are over configurations; the partition function weighting is
  exp(-beta E). Report the observable the description names, not a proxy.
- Long-range (Ewald) sums split into real-space and reciprocal-space parts plus a
  self term; all three are required before the total energy is correct.
""",
    "solid_state": r"""### Routed Unit S1: reciprocal space and bands
- A reciprocal lattice vector is `G = 2*pi * inv(A)^T @ n` for direct lattice
  matrix `A` (rows are primitive vectors); keep the 2*pi convention the description fixes.
- Band energies come from diagonalising the Bloch Hamiltonian at each k; return
  the arrays in the order the description/example shows.

### Routed Unit S2: transport / device models
- Junction/diode relations are exponential in the applied bias; take care with
  sign conventions (forward vs reverse bias) and with units (eV vs J, V vs mV).
- Charge neutrality / continuity must hold at every node before you compute the
  observable.
""",
    "bio_chem": r"""### Routed Unit B1: concentrations and kinetics
- Serial dilution: the concentration after n transfers is C0 * (V_transfer/V_total)^n;
  track the dilution factor explicitly rather than iterating floating-point divisions.
- Rate/steady-state problems: write the balance equations first, then solve them;
  conservation laws (mass, charge) are a cheap correctness check.
- Keep units consistent (M, mM, uM) and report the quantity the description names.
""",
}

_ROUTES = (
    ("numerical_linear_algebra",
     ("lanczos", "gauss", "seidel", "gram", "chol", "conjugate gradient",
      "davidson", "orthogonal", "jacobi", "arnoldi", "eigen", "linear system",
      "iteration", "precondition")),
    ("quantum",
     ("quantum", "hamiltonian", "entangle", "density matrix", "vqe", "qubit",
      "schrodinger", "schrödinger", "dft", "scf", "kraus", "von neumann",
      "amplitude damping", "eigenstate", "spin", "pauli")),
    ("stat_mech_md",
     ("molecular dynamics", "thermostat", "barostat", "lennard", "ewald",
      "nbody", "n-body", "particle", "verlet", "brownian", "replica",
      "statistical", "monte carlo", "partition", "temperature", "pressure")),
    ("solid_state",
     ("lattice", "band", "diode", "semiconductor", "crystal", "reciprocal",
      "phonon", "brillouin", "density of states")),
    ("bio_chem",
     ("dilution", "concentration", "protein", "gene", "bio", "crispr",
      "michaelis", "kinetics", "chemical", "reaction")),
)


def route_units(problem: dict) -> str:
    """Route a problem to its best-matching domain (highest keyword count)."""
    text = ((problem.get("problem_name") or "") + " "
            + (problem.get("problem_description_main") or "") + " "
            + (problem.get("problem_io") or "")).lower()
    scored = [(sum(text.count(k) for k in keys), name) for name, keys in _ROUTES]
    best = max(scored)[0]
    if best == 0:
        chosen = ["numerical_linear_algebra"]
    else:
        chosen = [name for score, name in scored if score == best]
    return "\n\n".join(DOMAIN_UNITS[c].strip() for c in chosen)


def render_v3_structured(problem: dict) -> str:
    return (PROTOCOL_UNITS.strip() + "\n\n" + route_units(problem)).strip()


def render_v3_prose(problem: dict) -> str:
    return render_prose(render_v3_structured(problem))
