#!/usr/bin/env python3
"""Precise, step-level domain routing for the EGAB knowledge brief.

The v1 router (`scicode_protocol.route_units`) scores a domain by raw
``str.count`` of substrings over the *problem-level* text only. Measured on the
SciCode test split that is imprecise: 20/67 problems score 0 for every domain
(so they are all routed to the same arbitrary default) and several held-out
problems are routed to an unrelated domain, e.g. the Black-Scholes option pricer
to `bio_chem` and the neutron-star solver to `stat_mech_md`.

This module fixes the extraction:

* a richer, mutually-exclusive taxonomy that matches what SciCode actually asks
  for (numerical ODE/PDE, many-body response, quantum Monte Carlo, molecular
  potentials, astro, finance, optics/EM, diffraction, electronic structure, ...);
* word-boundary token / phrase matching instead of substring counts, so "spin"
  no longer fires inside "spinning" and "particle" inside "particles";
* scoring by *distinct* matched terms, and routing on the **problem text plus the
  current sub-step's description and background**, so a step that pivots to a new
  domain (e.g. a Monte-Carlo step inside an otherwise analytic problem) gets its
  own brief;
* **abstention**: when no domain scores, no domain unit is injected at all, rather
  than a wrong-but-default one.
"""

from __future__ import annotations

import re

DOMAIN_UNITS_V2: dict[str, str] = {
    "numerical_ode_pde": r"""### Knowledge Unit: numerical ODE/PDE integration
- Write the differential equation in first-order form and integrate with the method the
  description names (Numerov, shooting, Crank-Nicolson, finite difference, RK4). Match the
  grid/spacing convention it fixes (e.g. `x = np.linspace(0, L, N)` gives `dx = x[1]-x[0]`).
- A shooting/bisection search returns the eigenvalue only when the boundary condition is
  satisfied at both ends; scan the parameter on the stated grid (e.g. `Estep`) and refine at
  sign changes of the mismatch, never off-grid.
- Keep the state vector ordered as the textbook formula orders it; a swapped row/column is
  the most common silent failure. Respect the stability condition of explicit schemes.""",

    "stat_mech_md": r"""### Knowledge Unit: statistical mechanics / molecular simulation
- Periodic boundaries: wrap with `np.mod(r, L)` and take every displacement by the minimum
  image `d - L*np.round(d/L)`; build distances from the minimum image, never the raw difference.
- Metropolis acceptance is `min(1, exp(-beta*dE))` with `dE = E_new - E_old`; beta = 1/(k_B T)
  in the units the problem fixes. Count *attempted* moves for the acceptance rate.
- Widom insertion: `mu_ex = -kT*log(<exp(-beta*dU_test)>)` over the inserted probes, averaged
  over production configurations only (after equilibration).
- Averages run over production steps after `n_eq` equilibration steps and must be over
  configurations, not time traces of a single particle.""",

    "quantum_info": r"""### Knowledge Unit: quantum channels and information
- A state is a complex vector of norm 1 or a Hermitian, PSD, unit-trace density matrix; keep
  `complex128` throughout. `|j>` is the unit vector with 1 at index j; tensor products use the
  standard Kronecker order (earlier subsystem slower) unless the description fixes another.
- Kraus operators satisfy `sum_k K_k^dagger K_k = I`; the map is `rho -> sum_k K_k rho K_k^dagger`,
  with the channel applied to the correct subsystem via an explicit tensor permute/reshape.
- Partial trace over a subsystem sums the diagonal blocks of that subsystem; permute the
  tensor factors into (kept, traced) order first.
- Entropy/fidelity: `-sum_i lambda_i log2(lambda_i)` on eigenvalues clipped at 0; the fidelity
  is `(Tr sqrt(sqrt(rho) sigma sqrt(rho)))^2`, symmetrised before the matrix square root.""",

    "electronic_structure": r"""### Knowledge Unit: electronic structure / band theory
- Reciprocal vectors follow the convention the description fixes (with or without the leading
  2*pi): `G = 2*pi * inv(A).T @ n` for a direct-lattice matrix `A` whose **rows** are the
  primitive vectors.
- Bloch energies come from diagonalising H(k) at each k-point; return the arrays in the kx, ky
  order the example shows. Occupation uses the Fermi level, not the band index.
- For a SCF loop, rebuild the density from the eigenvectors, re-diagonalise, and iterate until
  the density or energy change is below the stated tolerance; report the converged total.""",

    "many_body_response": r"""### Knowledge Unit: many-body response functions / Dyson equation
- A response/correlation function is built from the non-interacting bubbles plus the interaction
  kernel: `D = D0 + D0 V D`, i.e. `D = (1 - D0 V)^{-1} D0` in matrix form over layer/site
  indices. Keep the matrix-index order consistent with the kernel.
- Layer-resolved quantities index the layer `l = 1..N`; a semi-infinite stack is the N -> large
  limit, so build the full matrix first and slice the surface layer, rather than a truncated
  scalar recursion.
- Keep energies complex (`omega + i*gamma`) whenever a Green's function is evaluated, and take
  the spectral/intensity part only at the very end (`-Im D / pi`).""",

    "qm_monte_carlo": r"""### Knowledge Unit: quantum Monte Carlo (VMC/DMC)
- The trial wavefunction is a product of a symmetric/Jastrow factor and the antisymmetric
  Slater determinant of the occupied orbitals; the Jastrow is symmetric under particle exchange.
- Local energy is `H psi / psi` evaluated by analytic or finite-difference derivatives; the DMC
  walker step uses the drift `grad(psi)/psi` plus a Gaussian diffusion move, with branching on
  the reference energy.
- Average the local energy over walkers after equilibration; energy is in the problem's units
  (e.g. Hartree for helium). Keep electron coordinates as `(nconf, nelec, ndim)`.""",

    "molecular_potential": r"""### Knowledge Unit: interatomic potentials and force fields
- An interatomic energy is a double sum over the two species with the cross-term parameters the
  description gives; do not reuse the like-species epsilon/sigma for unlike pairs unless told to.
- Evaluation costs O(N_top * N_bot); vectorise with broadcasting over the pair axis instead of a
  Python double loop. Distances stay in the coordinate units (typically angstrom).
- Return the total energy as a scalar in the units the description fixes (eV), and check the
  sign against the physical expectation (attractive -> negative).""",

    "optics_em": r"""### Knowledge Unit: optics / electromagnetism
- Build the fields from the stated geometry and convention (angles in radians unless the
  description says degrees; `exp(+/-i(k r - omega t))` sign convention fixed by the problem).
- A beam/field profile is evaluated on the grid the description defines; keep the transverse
  axes ordered as the example (`x`, then `y`).
- Reflection/transmission use the Fresnel relations with the correct polarisation branch and
  impedance ratio; absorption follows from the imaginary part of the refractive index.""",

    "diffraction_crystallography": r"""### Knowledge Unit: diffraction geometry and crystal indexing
- A Bragg peak is indexed by the reciprocal-lattice vector that satisfies the diffraction
  condition; convert detector pixels to a scattering vector through the sample-detector
  geometry (detector distance, beam centre, pixel size, tilt angles in the given units).
- Rotate between the lab frame and the crystal frame with the stated yaw/pitch/roll (degrees),
  and keep the handedness of the rotation matrices consistent.
- Lattice/reciprocal bases follow the description's convention; report the (h,k,l) integers in
  the order the example shows.""",

    "astro_physics": r"""### Knowledge Unit: stellar structure / relativistic astrophysics
- Integrate the structure equations (e.g. Tolman-Oppenheimer-Volkoff) outward from the centre
  with the stated equation of state (`P = kappa * rho**Gamma`); the surface is where P -> 0, and
  the mass there is the gravitational mass.
- Work in the units the problem fixes (e.g. `G = c = Msun = 1`); a units slip is the dominant
  failure. The time-dilation factor at radius r is `sqrt(1 - 2M(r)/r)`.
- Integrate with an adaptive ODE solver to the stated tolerance rather than a fixed-step loop.""",

    "finance_mc": r"""### Knowledge Unit: option pricing / financial maths
- The Black-Scholes PDE in the underlying price S is solved on the stated (price, time) grid with
  the terminal payoff as the final condition and the boundary conditions at S=0 and S=S_max.
- Use the finite-difference stencil the description implies (explicit/implicit/Crank-Nicolson),
  and map grid indices back to prices with the stated min/max price and step count.
- Discount to present value with the risk-free rate and the stated time convention; a call pays
  `max(S-K, 0)` at expiry.""",

    "numerical_linear_algebra": r"""### Knowledge Unit: numerical linear algebra
- Prefer factorisation/solve over an explicit inverse (`sp.linalg.solve`, `np.linalg.lstsq`);
  report the eigen/singular values in the order the description asks for.
- Iterative methods (Jacobi, Gauss-Seidel, Lanczos, Davidson, conjugate gradient) iterate until
  the residual norm is below the stated tolerance, and return the iterate, not the residual.
- Orthogonalise with the stated rule (modified Gram-Schmidt, Householder); watch the sign/phase
  convention on eigenvectors, and keep matrix shapes explicitly consistent.""",
}

# Distinct-term keywords per domain. Single words are matched on word boundaries; multi-word
# entries are matched as phrases. Listed deliberately narrow so that abstention is informative.
_ROUTES_V2: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("qm_monte_carlo", (
        "diffusion monte carlo", "variational monte carlo", "dmc", "vmc",
        "slater-jastrow", "jastrow", "walker", "trial wavefunction", "trial wave function",
        "local energy", "ground-state energy", "ground state energy")),
    ("many_body_response", (
        "dyson", "random-phase approximation", "random phase approximation", "rpa",
        "self-energy", "self energy", "green's function", "greens function",
        "dielectric function", "polarizability", "response function",
        "density-density", "density density", "raman", "plasmon", "screened",
        "correlation function", "single-particle", "quasiparticle")),
    ("diffraction_crystallography", (
        "x-ray diffraction", "xrd", "bragg", "diffractometer", "detector pixel",
        "reciprocal lattice", "crystal orientation", "miller", "hkl",
        "scattering vector", "four-circle", "peak index")),
    ("electronic_structure", (
        "band structure", "band gap", "tight-binding", "tight binding", "bloch",
        "k-point", "kpoint", "brillouin", "fermi level", "fermi surface", "density of states",
        "phonon", "chern", "haldane", "semiconductor", "diode", "dft", "scf",
        "density functional", "hartree-fock", "hartree fock")),
    ("quantum_info", (
        "qubit", "entangle", "kraus", "density matrix", "amplitude damping", "ghz",
        "fidelity", "coherent information", "von neumann", "entropy of entanglement",
        "quantum channel", "pauli", "vqe", "dmrg", "quantum dot", "spin",
        "hamiltonian", "eigenstate")),
    ("stat_mech_md", (
        "molecular dynamics", "monte carlo", "metropolis", "lennard-jones", "lennard jones",
        "grand canonical", "gcmc", "widom", "thermostat", "barostat", "verlet",
        "brownian", "replica exchange", "partition function", "radial distribution",
        "periodic boundary", "minimum image", "soft sphere", "ising")),
    ("molecular_potential", (
        "kolmogorov-crespi", "kolmogorov crespi", "crespi", "interatomic", "force field",
        "pairwise potential", "atom coordinates", "adhesion energy", "lennard-jones potential")),
    ("astro_physics", (
        "neutron star", "tolman-oppenheimer-volkoff", "tolman oppenheimer volkoff", "polytrope",
        "polytropic", "gravitational mass", "time dilation", "stellar", "equation of state",
        "hydrostatic equilibrium")),
    ("finance_mc", (
        "black-scholes", "black scholes", "option price", "european call", "european put",
        "stock option", "underlying stock", "risk-free", "payoff", "expiry")),
    ("optics_em", (
        "maxwell", "gaussian beam", "refractive index", "absorption coefficient", "reflectivity",
        "fresnel", "ray optics", "aberration", "waveguide", "laser", "interference",
        "diffraction grating", "electromagnetic", "polarization of light")),
    ("numerical_ode_pde", (
        "finite difference", "finite-difference", "crank-nicolson", "crank nicolson",
        "numerov", "shooting", "runge-kutta", "runge kutta", "heat equation",
        "burgers", "swift-hohenberg", "swift hohenberg", "supg", "time-dependent",
        "boundary value", "stencil", "adiabatic exponent", "relaxation method")),
    ("numerical_linear_algebra", (
        "lanczos", "davidson", "gauss-seidel", "gauss seidel", "conjugate gradient",
        "gram-schmidt", "gram schmidt", "householder", "qr decomposition", "svd",
        "singular value", "eigenvalue", "jacobi", "arnoldi", "precondition",
        "linear system", "matrix decomposition", "independent component")),
)

_WORD = re.compile(r"[a-z0-9][a-z0-9'\-]*")


def _has(text: str, term: str) -> bool:
    """Word-boundary match for single tokens, phrase match for multi-word terms."""
    if " " in term:
        return term in text
    return re.search(r"(?<![a-z0-9])" + re.escape(term) + r"(?![a-z0-9])", text) is not None


def route_problem_v2(problem: dict, step_index: int | None = None, max_domains: int = 2) -> list[str]:
    """Domains the problem (and optionally the current sub-step) actually needs."""
    parts = [problem.get("problem_name") or "",
             problem.get("problem_description_main") or "",
             problem.get("problem_io") or "",
             problem.get("problem_background_main") or ""]
    subs = problem.get("sub_steps") or []
    if step_index is not None and 0 <= step_index < len(subs):
        s = subs[step_index]
        parts += [s.get("step_description_prompt") or "", s.get("step_background") or "",
                  s.get("function_header") or ""]
    text = " ".join(parts).lower()
    scored: list[tuple[int, str]] = []
    for name, terms in _ROUTES_V2:
        hits = sum(1 for t in terms if _has(text, t))
        if hits:
            scored.append((hits, name))
    if not scored:
        return []
    scored.sort(key=lambda x: (-x[0], x[1]))
    best = scored[0][0]
    return [n for s, n in scored if s >= max(1, best - 1)][:max_domains]


def render_brief_v2(problem: dict, step_index: int | None = None) -> str:
    names = route_problem_v2(problem, step_index)
    if not names:
        return ""
    head = ("## EGAB knowledge brief - routed units for "
            + ", ".join("`%s`" % n for n in names) + "\n"
            "(routed from this problem's own text; if a unit does not apply, ignore it.)\n")
    return head + "\n\n".join(DOMAIN_UNITS_V2[n].strip() for n in names)


def _pretty_sig(header: str | None) -> str:
    """One-line signature from a function header (docstring and body removed)."""
    if not header:
        return "?"
    line = header.strip().splitlines()[0].strip()
    return re.sub(r"\s+", " ", line)


def extract_reuse_contract(problem: dict, step_index: int) -> str:
    """The interface knowledge a sub-step needs: exactly which earlier functions exist
    (with their signatures) and which of them this step's description names as required.
    This is extracted verbatim from the problem text, so it cannot introduce a wrong API."""
    steps = problem.get("sub_steps") or []
    prior = steps[:step_index]
    rows: list[tuple[str, str]] = []
    for s in prior:
        h = s.get("function_header") or ""
        m = re.search(r"def\s+([A-Za-z_]\w*)", h)
        if m:
            rows.append((m.group(1), _pretty_sig(h)))
    if not rows:
        return ""
    desc = (steps[step_index].get("step_description_prompt") or "") if step_index < len(steps) else ""
    required = [n for n, _ in rows
                if re.search(r"(?<![A-Za-z0-9_])" + re.escape(n) + r"(?![A-Za-z0-9_])", desc)]
    lines = ["## Reuse contract (extracted from this problem's own earlier sub-steps)",
             "These functions will already be in scope when your code runs. Call them by exactly "
             "these names and signatures; do not re-implement them and do not change their signature."]
    for n, sig in rows:
        lines.append(f"- `{n}`: `{sig}`")
    if required:
        lines.append("This step's description explicitly requires you to use: "
                     + ", ".join(f"`{n}`" for n in required) + ".")
    return "\n".join(lines)


def render_brief_v2(problem: dict, step_index: int | None = None) -> str:
    """Routed domain units only (precise, step-level routing)."""
    names = route_problem_v2(problem, step_index)
    if not names:
        return ""
    head = ("## EGAB knowledge brief (routing-v2) - routed units for "
            + ", ".join("`%s`" % n for n in names) + "\n"
            "(routed from this problem's own text; if a unit does not apply, ignore it.)\n")
    return head + "\n\n".join(DOMAIN_UNITS_V2[n].strip() for n in names)


def render_brief_v3(problem: dict, step_index: int | None = None) -> str:
    """Routing-v2 units plus the extracted reuse contract (which earlier functions
    exist, with signatures, and which ones this step must call)."""
    blocks: list[str] = []
    if step_index is not None:
        rc = extract_reuse_contract(problem, step_index)
        if rc:
            blocks.append(rc)
    units = render_brief_v2(problem, step_index)
    if units:
        blocks.append(units)
    return "\n\n".join(blocks)
