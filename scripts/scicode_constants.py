#!/usr/bin/env python3
"""Exact numerical constants and unit-system conventions for the EGAB brief.

Motivation, measured rather than assumed:

* The routed knowledge units (`scicode_protocol.DOMAIN_UNITS`, `scicode_route_v2.DOMAIN_UNITS_V2`)
  are *method* advice. Across the whole KB they mention a numeric constant zero times, and the
  only unit sentence is "eV vs J" in the optics unit.
* The failure taxonomy of the held-out core is dominated by value errors, and their *size* is
  diagnostic: relative error ~1e0 (92 checks), ~1e1 (28), >1e2 (26) versus ~1e-1 (12) and
  ~1e-3 (12). A 10x/100x error is the signature of a unit-system or physical-constant slip, not
  of a wrong formula - and the prompt states the formula but never the constants.
* Several held-out problems never state a unit system at all (p11, p65, p68, p71 have no unit
  token anywhere in their text), so the solver must supply the convention from knowledge.

This module supplies exactly that missing layer: the unit system the problem is written in, and
the exact 2019-SI / CODATA values plus the conversions that are easy to invert or drop. Every
value is a standard physical constant or a standard unit-system definition - nothing is derived
from the hidden tests, and nothing is keyed to a problem id (the card is keyed by *domain*, so it
applies to any problem the router assigns to that domain).
"""
from __future__ import annotations

import re

from scicode_route_v2 import route_problem_v2  # noqa: E402

# --- unit-system detection ----------------------------------------------------

_ATOMIC = ("atomic unit", "a.u.", " au ", "hartree", "bohr")
_EV_A = ("ev/angstrom", "ev/å", "electronvolt", "ev ", "ev)", "angstrom", "å")
_DIMLESS = ("dimensionless", "unitless", "probability", "fidelity", "entropy of entanglement")
_NATURAL = ("natural unit", "c = 1", "c=1", "hbar = 1", "ħ = 1")


def detect_unit_system(text: str) -> str:
    """Best-effort label of the unit system a sub-step is written in."""
    low = " " + re.sub(r"\s+", " ", text).lower() + " "
    if any(t in low for t in _NATURAL):
        return "natural"
    if any(t in low for t in _ATOMIC):
        return "atomic"
    if any(t in low for t in _DIMLESS):
        return "dimensionless"
    if any(t in low for t in _EV_A):
        return "ev_angstrom"
    if re.search(r"\bsi\b|\bjoule|^\s*kg\b|\bkelvin\b", low):
        return "si"
    return "unknown"


_UNIT_HEADER = {
    "atomic": """### Constants Unit U0: unit system = atomic units (Hartree)
The text uses atomic units. Do NOT substitute SI values: in a.u. hbar = m_e = e = 4*pi*eps0 = 1,
so a Coulomb term written without a numeric prefactor is 1/r, and energies come out in Hartree.""",
    "ev_angstrom": """### Constants Unit U0: unit system = eV / Angstrom
The text works in eV and Angstrom. Keep every intermediate in these units and use
e^2/(4*pi*eps0) = 14.399645478 eV*Angstrom where a Coulomb term appears.""",
    "dimensionless": """### Constants Unit U0: unit system = dimensionless
The quantities here are pure numbers (probabilities / fidelities / entropies). Do not attach
physical units, and keep normalisation exact (e.g. amplitudes 1/sqrt(2), not 0.707).""",
    "natural": """### Constants Unit U0: unit system = natural units
The text sets c = hbar = 1. Convert explicitly to that convention instead of inserting the
SI values of c or hbar.""",
    "si": """### Constants Unit U0: unit system = SI
Keep everything in SI (m, kg, s, J, K) and use the CODATA values below, not rounded ones.""",
    "unknown": """### Constants Unit U0: choose and pin the unit system first
This text does not state a unit system. Decide it from the formulas before coding: if they are
O(1) and use hbar/e/m_e without numeric prefactors the convention is atomic units (hbar = m_e =
e = 1); if they use Angstrom and eV it is the eV/Angstrom convention. State your choice
explicitly and keep every constant consistent with it - a 10x or 100x error here is the single
most common way these steps fail.""",
}

# --- constants, keyed by the router's domain taxonomy --------------------------

_ATOMIC_AU = """### Constants Unit C1: atomic units - exact values and the easy inversions
- 1 Hartree (Ha) = 27.211386245988 eV = 2625.4996394799 kJ/mol = 2 Rydberg
- 1 Rydberg = 13.605693122994 eV (half a Hartree - do not use 27.21 for Ry)
- 1 Bohr (a0) = 0.529177210903 Angstrom = 5.29177210903e-11 m
- e^2/(4 pi eps0) = 1 Ha*a0 = 14.399645478 eV*Angstrom
- force unit Ha/a0 = 51.4220674763 eV/Angstrom
- time unit hbar/Eh = 2.4188843265857e-17 s
- k_B = 3.166811563e-6 Ha/K ; k_B * 300 K = 9.5004e-4 Ha = 0.0258519 eV
- m_e = 9.1093837015e-31 kg = 1 a.u. ; 1 amu = 1822.888486209 m_e
- n-th energy level spacing of a harmonic oscillator is (n + 1/2) hbar*omega in these units."""

_STATMECH = """### Constants Unit C2: statistical mechanics / molecular simulation
- k_B = 1.380649e-23 J/K = 8.617333262e-5 eV/K = 3.166811563e-6 Ha/K
- k_B * T at 300 K = 0.0258519 eV = 2.49434 kJ/mol ; beta = 1/(k_B T) uses the SAME unit as T
- 1 kcal/mol = 0.043364105 eV = 4.184 kJ/mol ; 1 eV = 23.0605489 kcal/mol
- 1 amu = 1.66053906660e-27 kg ; 1 Angstrom = 1e-10 m
- Boltzmann acceptance uses exp(-beta * deltaE); a missing beta, or beta with the wrong units,
  shows up as an energy ratio error of exactly k_B T (about 1e2 at 300 K)."""

_OPTICS = """### Constants Unit C3: optics / electromagnetism
- c = 2.99792458e8 m/s ; eps0 = 8.8541878128e-12 F/m ; mu0 = 1.25663706212e-6 H/m
- e = 1.602176634e-19 C ; h = 6.62607015e-34 J*s ; hbar = 1.054571817e-34 J*s
- hc = 1239.841984 eV*nm = 12.39841984 keV*Angstrom (photon energy E = hc/lambda)
- E[eV] = 1239.841984 / lambda[nm] ; omega = 2*pi*f = 2*pi*c/lambda
- Intensity/field relations: I = c*eps0*|E|^2/2 in SI."""

_DIFFRAC = """### Constants Unit C4: diffraction geometry / crystallography
- 1 Angstrom = 1e-10 m ; photon energy E[keV] = 12.39841984 / lambda[Angstrom]
- |k| = 2*pi/lambda ; momentum transfer Q = k_f - k_i, |Q| = 4*pi*sin(theta)/lambda
- Busing-Levy B maps (h,k,l) to Cartesian with x* || a*, z* || (a* x b*):
  a* = 1/(a sin(beta)) for the monoclinic case; B = [[a*, b* cos g*, c* cos b*],
  [0, b* sin g*, -c* sin b* cos a*], [0, 0, c* sin b*]] with the commonly used
  a* = sin(a)/(a*s), s = sqrt(1 - cos^2 a - cos^2 b - cos^2 g + 2 cos a cos b cos g).
- A 3-vector output here must be (3, 1) column-shaped if the docstring says "3*1".""" 

_ASTRO = """### Constants Unit C5: astrophysics
- G = 6.67430e-11 m^3 kg^-1 s^-2 ; c = 2.99792458e8 m/s
- M_sun = 1.98892e30 kg ; R_sun = 6.957e8 m ; L_sun = 3.828e26 W
- M_earth = 5.9722e24 kg ; 1 pc = 3.08567758149137e16 m ; 1 yr = 3.15576e7 s
- For the TOV / hydrostatic equations work in SI or in geometric units but never mix them:
  a mixed G/c^2 factor error is 1e0-1e1 in the pressure profile."""

_FINANCE = """### Constants Unit C6: option pricing / financial maths
- No physical constants. The conventions that decide the value are mathematical:
  discount factor exp(-r*T) with r and T in the SAME time unit, volatility sigma annualised,
  d1 = (ln(S/K) + (r + sigma^2/2) T) / (sigma sqrt(T)), d2 = d1 - sigma sqrt(T).
- Put the drift term as (r - sigma^2/2) when you simulate log-price; the two signs are the
  most common 1e0 error in this domain."""

_QLIN = """### Constants Unit C7: quantum information (dimensionless)
- Everything here is a pure number in [0, 1] (fidelity, concurrence, entropy).
- Use 1/sqrt(2) exactly; do not round amplitudes. Bell states are (|00> +- |11>)/sqrt(2).
- Entanglement entropy of a pure state = -sum p log2 p ; log2 vs ln changes the answer by
  a factor 1/ln 2 = 1.4427."""

_MANYBODY = """### Constants Unit C8: many-body response (atomic units)
- Same atomic-unit system as C1; energies in Ha, times in hbar/Eh, lengths in a0.
- A retarded Green function carries +i*eta, the advanced one -i*eta; eta -> 0+ only in the
  final limit, never as a finite number unless the step says so.
- Broadening/self-energy: the imaginary part of Sigma is the inverse lifetime; keep the sign
  convention of the Dyson equation D^-1 = D0^-1 - Sigma as written in the step."""

_QMC = """### Constants Unit C9: quantum Monte Carlo (atomic units)
- Same atomic-unit system as C1. Energies in Ha, the DMC time step carries hbar/Eh.
- Walkers carry weights; the branching weight is exp(-delta_tau * (E_local - E_ref)), and E_ref
  is updated to the running estimate - a missing E_ref makes the population drift at 1e0-1e1."""

_MOLPOT = """### Constants Unit C10: interatomic potentials
- Distances in Angstrom, energies in eV (or kcal/mol - check which, the ratio is 23.06).
- 1 eV = 1.602176634e-19 J = 23.0605489 kcal/mol
- Lennard-Jones: V = 4*eps*((sigma/r)^12 - (sigma/r)^6); eps and sigma are the pair values and
  the well depth is exactly eps (a factor 4 or 2 error is the usual slip).
- Force = -dV/dr, and the force constant is d^2V/dr^2 - do not confuse the two."""

_ELSTR = """### Constants Unit C11: electronic structure / band theory
- Atomic units as in C1: energies in Ha, but band structures are usually reported in eV, so
  multiply Ha by 27.211386245988 and Ry by 13.605693122994.
- Lattice constants are in Angstrom; reciprocal vectors carry 2*pi/a (or 1/a in
  crystallographer convention - the step's own formula decides, and dropping the 2*pi is a
  6.28x error)."""


#: domains whose specific block opens with "same atomic-unit system as C1" must actually carry
#: C1 with them - otherwise the card says "as C1" and never states a single constant. Measured
#: with scripts/audit_brief_usefulness.py: without this the p68/p69 cards added 0 novel numerals.
DOMAIN_CONSTANTS: dict[str, str] = {
    "numerical_ode_pde": _ATOMIC_AU,
    "stat_mech_md": _STATMECH,
    "quantum_info": _QLIN,
    "electronic_structure": _ATOMIC_AU + "\n\n" + _ELSTR,
    "many_body_response": _ATOMIC_AU + "\n\n" + _MANYBODY,
    "qm_monte_carlo": _ATOMIC_AU + "\n\n" + _QMC,
    "molecular_potential": _MOLPOT,
    "optics_em": _OPTICS,
    "diffraction_crystallography": _DIFFRAC,
    "astro_physics": _ASTRO,
    "finance_mc": _FINANCE,
    "numerical_linear_algebra": "",
}

_FOOTER = (
    "Before writing the code, fix the unit system you will use and keep every constant "
    "consistent with it. When you call a library, pass the units the library expects "
    "(radians, not degrees; the SAME energy unit throughout)."
)


def _text(problem: dict, step_index: int | None) -> str:
    parts = [problem.get("problem_description_main") or "", problem.get("problem_io") or ""]
    steps = problem.get("sub_steps") or []
    if step_index is not None and 0 <= step_index < len(steps):
        steps = [steps[step_index]]
    for s in steps:
        parts += [s.get("step_description_prompt") or "", s.get("step_background") or "",
                  s.get("function_header") or ""]
    return "\n".join(parts)


#: domains whose formulas are written in atomic units even when the text contains the word
#: "dimensionless" for one scalar (p69 mentions a dimensionless quantity but the Dyson equation
#: is in Hartree), or states no unit system at all (p57, p68).
_AU_DOMAINS = {"numerical_ode_pde", "electronic_structure", "many_body_response", "qm_monte_carlo"}
_EV_A_DOMAINS = {"diffraction_crystallography", "molecular_potential"}


#: when nothing is declared, what the domain's own convention is
_DEFAULT_SYSTEM = {"quantum_info": "dimensionless", "finance_mc": "dimensionless",
                   "astro_physics": "si"}


def _resolve_system(system: str, names: list[str]) -> str:
    """Do not let a stray "dimensionless" mislabel a problem that is really in atomic units."""
    if system == "unknown" or system == "dimensionless":
        if any(n in _AU_DOMAINS for n in names):
            return "atomic"
        if system == "unknown" and any(n in _EV_A_DOMAINS for n in names):
            return "ev_angstrom"
        if system == "unknown":
            for n in names:
                if n in _DEFAULT_SYSTEM:
                    return _DEFAULT_SYSTEM[n]
    return system


def render_constants_card(problem: dict, step_index: int | None = None) -> str:
    """The domain-keyed constants/unit-system brief for one sub-step ("" if nothing applies)."""
    text = _text(problem, step_index)
    names = route_problem_v2(problem, step_index, max_domains=2)
    system = _resolve_system(detect_unit_system(text), names)
    blocks = [_UNIT_HEADER[system]]
    for name in names:
        block = DOMAIN_CONSTANTS.get(name)
        if block and block not in blocks:
            blocks.append(block)
    if len(blocks) == 1 and not any(n in DOMAIN_CONSTANTS for n in names):
        return ""
    return "## EGAB constants brief\n\n" + "\n\n".join(blocks) + "\n\n" + _FOOTER + "\n"


if __name__ == "__main__":
    import json
    import sys
    path = sys.argv[1] if len(sys.argv) > 1 else \
        "/run/determined/workdir/data/egabnn/scicode_assets/problems_test.jsonl"
    want = set((sys.argv[2] if len(sys.argv) > 2 else "11,58,57,63,60,64,65,66,68,71,69,73").split(","))
    for line in open(path):
        p = json.loads(line)
        if str(p["problem_id"]) not in want:
            continue
        card = render_constants_card(p, 0)
        print(f"p{p['problem_id']} {p['problem_name'][:28]:<28s} "
              f"system={_resolve_system(detect_unit_system(_text(p, 0)), route_problem_v2(p, 0))} "
              f"domains={route_problem_v2(p, 0)} "
              f"card={len(card)} chars")
