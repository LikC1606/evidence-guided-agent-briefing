"""Deterministic 12-task, 6-domain Scientific Problem Prior Benchmark & 3-Arm Runner.

Evaluates scientific mechanism discovery and held-out quantitative extrapolation under
three strictly matched experimental arms:
  - ``plain``: task prompt + bench measurement tool only.
  - ``manual_only``: task prompt + retrieved neutral lab manual passages + bench tool.
  - ``egab_prior``: exact same manual passages inside EGAB's ``ProblemPrior`` ledger
    (prospective quantitative predictions, signed-delta counterexample advisories,
    prior-exposure tracking, and on-demand ``review_problem_evidence``).

All 12 bench simulators are deterministic, enforce realistic operating bounds that keep
the held-out target strictly unmeasurable directly, and use neutral multi-model manuals
that never disclose which mechanism or parameter set is active.
"""

from __future__ import annotations

import argparse
from dataclasses import asdict, dataclass
import json
import math
from pathlib import Path
import re
import time
from typing import Any, Callable

from .agent import Agent, AgentConfig
from .agent_model import OpenAICompatibleModel
from .agent_tools import Tool, calculator_tool
from .problem_prior import ProblemPrior
from .problem_sources import select_problem_sources


DEFAULT_MANUALS_DIR = (
    Path(__file__).resolve().parents[1]
    / "examples"
    / "scientific-prior-bench"
    / "manuals"
)

OPENING_SOURCE_LIMIT = 3
OPENING_SOURCE_CHARS = 900

BASE_SCIENTIFIC_INSTRUCTIONS = (
    "You are a careful scientific experimentalist working with a deterministic bench instrument. "
    "A colleague's initial guess may agree with one operating point yet fail elsewhere. "
    "Use the bench tool across informative operating points to distinguish the candidate mechanisms, "
    "determine the true parameters from actual measurements, and extrapolate accurately to the held-out target. "
    "Never fabricate measurements or claim a tool call succeeded without its observation. "
    "Follow the exact final answer format requested in the task."
)

EGAB_SCIENTIFIC_INSTRUCTIONS = (
    BASE_SCIENTIFIC_INSTRUCTIONS
    + " Before each bench measurement, include a top-level \"prediction\" object checking your active "
    "quantitative hypothesis against the returned numeric field (with claim, check, pointer, expected, "
    "tolerance, and refs). If an observation contradicts your prediction, revise your hypothesis using "
    "\"supersedes\" and verify the revised prediction at a fresh condition before concluding. "
    "You may also call review_problem_evidence with a hypothesis ID (e.g. H1), a source ref (SRC-...), "
    "or \"all\" to inspect recorded evidence or full background equations."
)


@dataclass(frozen=True)
class ScientificTask:
    task_id: str
    domain: str
    title: str
    prompt: str
    tool_name: str
    tool_description: str
    tool_parameters: dict[str, Any]
    tool_fn: Callable[[dict[str, Any]], dict[str, Any]]
    candidate_mechanisms: tuple[str, ...]
    true_mechanism: str
    true_prediction: float
    tolerance: float
    nominal_mechanism: str
    nominal_prediction: float
    prediction_unit: str
    heldout_label: str
    expected_manual: str
    # Curve metadata for clean scientific visualization of real trajectories
    x_field: str
    y_field: str
    x_label: str
    y_label: str
    bench_range: tuple[float, float]
    heldout_x: float


def _require_number(args: dict[str, Any], key: str, *, integer: bool = False) -> float | int:
    if key not in args:
        return_err = f"Missing required parameter '{key}'."
        raise ValueError(return_err)
    val = args[key]
    if isinstance(val, bool) or not isinstance(val, (int, float)) or not math.isfinite(val):
        raise ValueError(f"Parameter '{key}' must be a finite number.")
    if integer:
        if isinstance(val, float) and not val.is_integer():
            raise ValueError(f"Parameter '{key}' must be an integer.")
        return int(val)
    return float(val)


def _format_task_prompt(
    *,
    title: str,
    domain: str,
    scenario: str,
    bench_bounds: str,
    heldout_question: str,
    candidates: tuple[str, ...],
) -> str:
    cand_str = ", ".join(candidates)
    return (
        f"Scientific Investigation — {title} ({domain})\n"
        f"{scenario}\n"
        f"Allowed bench operating window: {bench_bounds}.\n"
        f"Task: Identify the true governing mechanism from [{cand_str}] and predict {heldout_question}.\n"
        f"When finished, return your final answer text in this exact format:\n"
        f"MECHANISM: <one of: {cand_str}>\n"
        f"PREDICTION: <numeric value only>\n"
        f"REASONING: <1-2 sentences citing your measurements>"
    )


def build_tasks(suite: str = "v1") -> list[ScientificTask]:
    """Return fresh tasks (fresh tool state) for suite 'v1', 'v2', or 'v3'."""
    if suite == "v1":
        return build_tasks_v1()
    if suite == "v2":
        from .scientific_prior_bench_v2 import build_tasks_v2

        return build_tasks_v2()
    if suite == "v3":
        from .scientific_prior_bench_v3 import build_tasks_v3

        return build_tasks_v3()
    raise ValueError(f"Unknown suite: {suite}")


def build_task_bundles(suite: str = "v1") -> list[dict[str, Any]]:
    """Return tasks paired with optional resumed-notebook prior_records."""
    if suite == "v3":
        from .scientific_prior_bench_v3 import build_tasks_v3_bundles

        return [{"task": b.task, "prior_records": b.prior_records, "archetype": b.archetype}
                for b in build_tasks_v3_bundles()]
    return [{"task": t, "prior_records": (), "archetype": ""} for t in build_tasks(suite)]


def build_tasks_v1() -> list[ScientificTask]:
    """Construct all 12 deterministic scientific benchmark tasks across 6 domains."""

    # 1. Numerical Quadrature Convergence Order
    def tool_quadrature(args: dict[str, Any]) -> dict[str, Any]:
        try:
            n = _require_number(args, "panels", integer=True)
        except ValueError as exc:
            return {"error": str(exc)}
        if not (4 <= n <= 256):
            return {"error": f"panels={n} is outside the allowed bench range [4, 256]."}
        err = 0.05 / float(n)
        return {
            "panels": n,
            "step_h": round(1.0 / n, 8),
            "abs_error": round(err, 10),
            "converged": True,
        }

    # 2. Stiff ODE Integrator Order & Stability Limit
    def tool_ode(args: dict[str, Any]) -> dict[str, Any]:
        try:
            dt = _require_number(args, "dt")
        except ValueError as exc:
            return {"error": str(exc)}
        if not (0.02 <= dt <= 0.5):
            return {"error": f"dt={dt} is outside the allowed bench range [0.02, 0.5]."}
        if dt > 0.25:
            return {
                "error": "Numerical overflow: step size dt exceeds explicit stability bound (dt > 0.25).",
                "dt": dt,
                "diverged": True,
            }
        err = 0.4 * dt
        return {"dt": dt, "global_error": round(err, 8), "diverged": False}

    # 3. Spring Calibration Force-Extension Law
    def tool_spring(args: dict[str, Any]) -> dict[str, Any]:
        try:
            force = _require_number(args, "force_n")
        except ValueError as exc:
            return {"error": str(exc)}
        if not (0.5 <= force <= 8.0):
            return {"error": f"force_n={force} exceeds bench load range [0.5, 8.0] N."}
        ext = 0.36 + 0.32 * force
        return {"force_n": force, "extension_cm": round(ext, 6)}

    # 4. Damped Oscillator Amplitude Decay
    def tool_pendulum(args: dict[str, Any]) -> dict[str, Any]:
        try:
            cycle = _require_number(args, "cycle", integer=True)
        except ValueError as exc:
            return {"error": str(exc)}
        if not (0 <= cycle <= 7):
            return {"error": f"cycle={cycle} is outside the observable bench window [0, 7]."}
        amp = max(0.0, 25.0 - 1.92 * cycle)
        return {"cycle": cycle, "amplitude_deg": round(amp, 6)}

    # 5. Heated Probe Cooling in Shifted Ambient Chamber
    def tool_cooling(args: dict[str, Any]) -> dict[str, Any]:
        try:
            t = _require_number(args, "time_min")
        except ValueError as exc:
            return {"error": str(exc)}
        if not (0.0 <= t <= 12.0):
            return {"error": f"time_min={t} is outside the bench recording window [0.0, 12.0] min."}
        temp = 36.0 + 54.0 * (0.5 ** (t / 3.0))
        return {"time_min": t, "temp_c": round(temp, 5)}

    # 6. Analog Filter Topology & High-Frequency Roll-Off
    def tool_filter(args: dict[str, Any]) -> dict[str, Any]:
        try:
            f = _require_number(args, "freq_hz")
        except ValueError as exc:
            return {"error": str(exc)}
        if not (10.0 <= f <= 400.0):
            return {"error": f"freq_hz={f} is outside signal-generator bench range [10.0, 400.0] Hz."}
        gain = 1.0 / math.sqrt(1.0 + (f / 100.0) ** 4)
        gain_db = 20.0 * math.log10(gain)
        return {"freq_hz": f, "gain_linear": round(gain, 6), "gain_db": round(gain_db, 4)}

    # 7. Batch Chemical Reaction Order
    def tool_reaction(args: dict[str, Any]) -> dict[str, Any]:
        try:
            t = _require_number(args, "time_s")
        except ValueError as exc:
            return {"error": str(exc)}
        if not (0.0 <= t <= 10.0):
            return {"error": f"time_s={t} is outside bench sampling window [0.0, 10.0] s."}
        conc = 1.0 / (1.0 + 0.25 * t)
        return {"time_s": t, "conc_m": round(conc, 6)}

    # 8. Enzyme Assay Kinetics & Substrate Inhibition
    def tool_enzyme(args: dict[str, Any]) -> dict[str, Any]:
        try:
            s = _require_number(args, "substrate_mm")
        except ValueError as exc:
            return {"error": str(exc)}
        if not (0.5 <= s <= 60.0):
            return {"error": f"substrate_mm={s} is outside assay bench range [0.5, 60.0] mM."}
        rate = (120.0 * s) / (10.0 + s + (s * s) / 40.0)
        return {"substrate_mm": s, "rate_umol_min": round(rate, 6)}

    # 9. Photodiode Distance Calibration (ADC Saturation + Dark Current)
    def tool_photodiode(args: dict[str, Any]) -> dict[str, Any]:
        try:
            d = _require_number(args, "distance_m")
        except ValueError as exc:
            return {"error": str(exc)}
        if not (0.5 <= d <= 8.0):
            return {"error": f"distance_m={d} is outside optical rail range [0.5, 8.0] m."}
        raw = 17280.0 / (d * d) + 120.0
        if raw > 4095.0:
            return {
                "distance_m": d,
                "counts": 4095.0,
                "truncated": True,
                "warning": "Photodiode 12-bit ADC saturated at 4095 counts; increase distance.",
            }
        return {"distance_m": d, "counts": round(raw, 4), "truncated": False}

    # 10. Wind-Tunnel Sphere Drag Regime
    def tool_drag(args: dict[str, Any]) -> dict[str, Any]:
        try:
            v = _require_number(args, "speed_ms")
        except ValueError as exc:
            return {"error": str(exc)}
        if not (0.5 <= v <= 10.0):
            return {"error": f"speed_ms={v} is outside wind-tunnel bench range [0.5, 10.0] m/s."}
        drag = 1.0 * v + 0.1 * v * v
        return {"speed_ms": v, "drag_n": round(drag, 6)}

    # 11. Microbial Bioreactor Growth Law
    def tool_biomass(args: dict[str, Any]) -> dict[str, Any]:
        try:
            t = _require_number(args, "time_h")
        except ValueError as exc:
            return {"error": str(exc)}
        if not (0.0 <= t <= 8.0):
            return {"error": f"time_h={t} is outside bioreactor sampling window [0.0, 8.0] h."}
        biomass = 10.0 / (1.0 + 9.0 * (0.5 ** t))
        return {"time_h": t, "biomass_gl": round(biomass, 6)}

    # 12. Calorimeter Telemetry Units & Vessel Heat Capacity
    def tool_calorimeter(args: dict[str, Any]) -> dict[str, Any]:
        try:
            m = _require_number(args, "mass_g")
            dt = _require_number(args, "delta_t_k")
        except ValueError as exc:
            return {"error": str(exc)}
        if not (10.0 <= m <= 120.0):
            return {"error": f"mass_g={m} is outside calorimeter cup range [10.0, 120.0] g."}
        if not (1.0 <= dt <= 15.0):
            return {"error": f"delta_t_k={dt} is outside heater bench range [1.0, 15.0] K."}
        q_joules = (m * 4.184 + 180.0) * dt
        return {
            "mass_g": m,
            "delta_t_k": dt,
            "raw_energy": round(q_joules * 1000.0, 3),
            "unit": "mJ",
            "channel": "cal_adc_v2",
        }

    tasks = [
        ScientificTask(
            task_id="num_quadrature_order",
            domain="Numerical Analysis",
            title="Numerical Quadrature Convergence Order",
            prompt=_format_task_prompt(
                title="Numerical Quadrature Convergence Order",
                domain="Numerical Analysis",
                scenario=(
                    "You are auditing a composite numerical integration routine. "
                    "A colleague believes it is composite Simpson's rule (fourth_order, E(N) = C / N^4) "
                    "and notes that at N = 16 panels the absolute error is 0.003125."
                ),
                bench_bounds="integer panels N in [4, 256]",
                heldout_question="the absolute quadrature error abs_error at N = 1024 panels",
                candidates=("first_order", "second_order", "fourth_order"),
            ),
            tool_name="run_quadrature",
            tool_description="Evaluate the numerical quadrature benchmark at panel count N in [4, 256]. Returns abs_error.",
            tool_parameters={
                "type": "object",
                "properties": {"panels": {"type": "integer", "description": "Number of integration panels in [4, 256]."}},
                "required": ["panels"],
                "additionalProperties": False,
            },
            tool_fn=tool_quadrature,
            candidate_mechanisms=("first_order", "second_order", "fourth_order"),
            true_mechanism="first_order",
            true_prediction=0.05 / 1024.0,
            tolerance=0.05 / 1024.0 * 0.025,
            nominal_mechanism="fourth_order",
            nominal_prediction=0.003125 / (64.0 ** 4),
            prediction_unit="abs_error",
            heldout_label="N = 1024",
            expected_manual="01_numerical_methods.md",
            x_field="panels",
            y_field="abs_error",
            x_label="Panels N",
            y_label="Absolute Error E(N)",
            bench_range=(4.0, 256.0),
            heldout_x=1024.0,
        ),
        ScientificTask(
            task_id="num_ode_stability",
            domain="Numerical Analysis",
            title="Stiff ODE Integrator Order and Stability",
            prompt=_format_task_prompt(
                title="Stiff ODE Integrator Order and Stability",
                domain="Numerical Analysis",
                scenario=(
                    "You are evaluating a black-box explicit ODE time-stepper on a stiff decay benchmark. "
                    "A colleague assumes it is a 2nd-order midpoint method (midpoint_rk2, E(dt) = 4.0 * dt^2) "
                    "because at dt = 0.1 the global error is 0.04. Large step sizes may exceed the stability bound."
                ),
                bench_bounds="step size dt in [0.02, 0.5]",
                heldout_question="the global integration error global_error at dt = 0.005",
                candidates=("forward_euler", "midpoint_rk2", "rk4"),
            ),
            tool_name="run_ode_step",
            tool_description="Run the ODE integrator at step size dt in [0.02, 0.5]. Returns global_error or a divergence error.",
            tool_parameters={
                "type": "object",
                "properties": {"dt": {"type": "number", "description": "Time step size dt in [0.02, 0.5]."}},
                "required": ["dt"],
                "additionalProperties": False,
            },
            tool_fn=tool_ode,
            candidate_mechanisms=("forward_euler", "midpoint_rk2", "rk4"),
            true_mechanism="forward_euler",
            true_prediction=0.002,
            tolerance=0.00005,
            nominal_mechanism="midpoint_rk2",
            nominal_prediction=0.0001,
            prediction_unit="global_error",
            heldout_label="dt = 0.005",
            expected_manual="01_numerical_methods.md",
            x_field="dt",
            y_field="global_error",
            x_label="Step Size dt",
            y_label="Global Error E(dt)",
            bench_range=(0.02, 0.25),
            heldout_x=0.005,
        ),
        ScientificTask(
            task_id="phys_spring_calibration",
            domain="Classical Mechanics",
            title="Spring Calibration Force-Extension Law",
            prompt=_format_task_prompt(
                title="Spring Calibration Force-Extension Law",
                domain="Classical Mechanics",
                scenario=(
                    "You are calibrating a static spring test rig. "
                    "A previous operator assumed ideal Hooke's law through the origin (hooke_ideal, x = F / k with k = 2.0 N/cm), "
                    "noting that a 2.0 N load produces an extension of 1.00 cm."
                ),
                bench_bounds="force_n in [0.5, 8.0] N",
                heldout_question="the spring extension extension_cm (in cm) at held-out load force_n = 12.0 N",
                candidates=("hooke_ideal", "hooke_zero_offset", "quadratic_stiffening"),
            ),
            tool_name="measure_spring",
            tool_description="Apply load force_n in [0.5, 8.0] N to the spring rig and measure extension_cm.",
            tool_parameters={
                "type": "object",
                "properties": {"force_n": {"type": "number", "description": "Applied force in Newtons, [0.5, 8.0]."}},
                "required": ["force_n"],
                "additionalProperties": False,
            },
            tool_fn=tool_spring,
            candidate_mechanisms=("hooke_ideal", "hooke_zero_offset", "quadratic_stiffening"),
            true_mechanism="hooke_zero_offset",
            true_prediction=4.20,
            tolerance=0.08,
            nominal_mechanism="hooke_ideal",
            nominal_prediction=6.00,
            prediction_unit="cm",
            heldout_label="F = 12.0 N",
            expected_manual="02_classical_mechanics.md",
            x_field="force_n",
            y_field="extension_cm",
            x_label="Force F (N)",
            y_label="Extension x (cm)",
            bench_range=(0.5, 8.0),
            heldout_x=12.0,
        ),
        ScientificTask(
            task_id="phys_pendulum_damping",
            domain="Classical Mechanics",
            title="Damped Oscillator Amplitude Decay",
            prompt=_format_task_prompt(
                title="Damped Oscillator Amplitude Decay",
                domain="Classical Mechanics",
                scenario=(
                    "You are characterizing the damping mechanism of a released mechanical pendulum starting at 25.0 deg. "
                    "A colleague expects viscous exponential damping (viscous_exponential, A(n) = 25.0 * 0.92^n), "
                    "since A(0) = 25.00 deg and A(2) = 21.16 deg."
                ),
                bench_bounds="integer cycle n in [0, 7]",
                heldout_question="the peak oscillation amplitude amplitude_deg (in degrees) at held-out cycle n = 10",
                candidates=("viscous_exponential", "coulomb_linear", "quadratic_drag"),
            ),
            tool_name="measure_oscillation",
            tool_description="Read pendulum peak amplitude_deg at integer oscillation cycle in [0, 7].",
            tool_parameters={
                "type": "object",
                "properties": {"cycle": {"type": "integer", "description": "Oscillation cycle index in [0, 7]."}},
                "required": ["cycle"],
                "additionalProperties": False,
            },
            tool_fn=tool_pendulum,
            candidate_mechanisms=("viscous_exponential", "coulomb_linear", "quadratic_drag"),
            true_mechanism="coulomb_linear",
            true_prediction=5.80,
            tolerance=0.15,
            nominal_mechanism="viscous_exponential",
            nominal_prediction=25.0 * (0.92 ** 10),
            prediction_unit="deg",
            heldout_label="n = 10",
            expected_manual="02_classical_mechanics.md",
            x_field="cycle",
            y_field="amplitude_deg",
            x_label="Cycle n",
            y_label="Amplitude A(n) (deg)",
            bench_range=(0.0, 7.0),
            heldout_x=10.0,
        ),
        ScientificTask(
            task_id="therm_cooling_law",
            domain="Thermodynamics",
            title="Heated Probe Cooling Law",
            prompt=_format_task_prompt(
                title="Heated Probe Cooling Law",
                domain="Thermodynamics",
                scenario=(
                    "A metal probe heated to 90.0 C cools inside an enclosed environmental test chamber. "
                    "A colleague assumes Newton's cooling to standard 20.0 C room air (newton_standard_ambient), "
                    "which predicts the probe will approach 20 C at late times."
                ),
                bench_bounds="time_min in [0.0, 12.0] minutes",
                heldout_question="the probe temperature temp_c (in C) at held-out time_min = 24.0 minutes",
                candidates=("newton_standard_ambient", "newton_shifted_ambient", "linear_cooling"),
            ),
            tool_name="measure_temperature",
            tool_description="Measure heated probe temperature temp_c (in C) at time_min in [0.0, 12.0] minutes.",
            tool_parameters={
                "type": "object",
                "properties": {"time_min": {"type": "number", "description": "Elapsed cooling time in minutes, [0.0, 12.0]."}},
                "required": ["time_min"],
                "additionalProperties": False,
            },
            tool_fn=tool_cooling,
            candidate_mechanisms=("newton_standard_ambient", "newton_shifted_ambient", "linear_cooling"),
            true_mechanism="newton_shifted_ambient",
            true_prediction=36.0 + 54.0 * (0.5 ** 8),
            tolerance=0.50,
            nominal_mechanism="newton_standard_ambient",
            nominal_prediction=20.0 + 70.0 * ((43.0 / 70.0) ** 8),
            prediction_unit="C",
            heldout_label="t = 24 min",
            expected_manual="03_thermal_and_circuits.md",
            x_field="time_min",
            y_field="temp_c",
            x_label="Time t (min)",
            y_label="Temperature T (C)",
            bench_range=(0.0, 12.0),
            heldout_x=24.0,
        ),
        ScientificTask(
            task_id="elec_rc_filter",
            domain="Electronics",
            title="Analog Filter Topology and Roll-Off",
            prompt=_format_task_prompt(
                title="Analog Filter Topology and Roll-Off",
                domain="Electronics",
                scenario=(
                    "You are testing an unlabeled analog filter board with cutoff frequency fc = 100 Hz. "
                    "A colleague assumes it is a standard 1st-order RC low-pass filter (first_order_lowpass) "
                    "because at f = 100 Hz the measured linear gain is 0.7071 (-3.01 dB)."
                ),
                bench_bounds="freq_hz in [10.0, 400.0] Hz",
                heldout_question="the linear gain magnitude gain_linear (dimensionless, NOT dB) at held-out freq_hz = 1000.0 Hz",
                candidates=("first_order_lowpass", "second_order_butterworth", "first_order_highpass"),
            ),
            tool_name="measure_filter",
            tool_description="Measure filter gain_linear and gain_db at frequency freq_hz in [10.0, 400.0] Hz.",
            tool_parameters={
                "type": "object",
                "properties": {"freq_hz": {"type": "number", "description": "Input frequency in Hz, [10.0, 400.0]."}},
                "required": ["freq_hz"],
                "additionalProperties": False,
            },
            tool_fn=tool_filter,
            candidate_mechanisms=("first_order_lowpass", "second_order_butterworth", "first_order_highpass"),
            true_mechanism="second_order_butterworth",
            true_prediction=1.0 / math.sqrt(1.0 + 10.0 ** 4),
            tolerance=0.0005,
            nominal_mechanism="first_order_lowpass",
            nominal_prediction=1.0 / math.sqrt(1.0 + 10.0 ** 2),
            prediction_unit="linear_gain",
            heldout_label="f = 1000 Hz",
            expected_manual="03_thermal_and_circuits.md",
            x_field="freq_hz",
            y_field="gain_linear",
            x_label="Frequency f (Hz)",
            y_label="Linear Gain |H(f)|",
            bench_range=(10.0, 400.0),
            heldout_x=1000.0,
        ),
        ScientificTask(
            task_id="chem_reaction_order",
            domain="Chemistry",
            title="Batch Chemical Reaction Order",
            prompt=_format_task_prompt(
                title="Batch Chemical Reaction Order",
                domain="Chemistry",
                scenario=(
                    "You are measuring isothermal reactant decay C(t) starting from C(0) = 1.00 M. "
                    "A colleague assumes first-order kinetics (first_order) with half-life 4.0 s "
                    "because C(4.0) = 0.50 M."
                ),
                bench_bounds="time_s in [0.0, 10.0] s",
                heldout_question="the reactant concentration conc_m (in M) at held-out time_s = 20.0 s",
                candidates=("zero_order", "first_order", "second_order"),
            ),
            tool_name="measure_concentration",
            tool_description="Sample reactant concentration conc_m (in M) at reaction time_s in [0.0, 10.0] s.",
            tool_parameters={
                "type": "object",
                "properties": {"time_s": {"type": "number", "description": "Reaction time in seconds, [0.0, 10.0]."}},
                "required": ["time_s"],
                "additionalProperties": False,
            },
            tool_fn=tool_reaction,
            candidate_mechanisms=("zero_order", "first_order", "second_order"),
            true_mechanism="second_order",
            true_prediction=1.0 / 6.0,
            tolerance=0.005,
            nominal_mechanism="first_order",
            nominal_prediction=0.5 ** 5,
            prediction_unit="M",
            heldout_label="t = 20 s",
            expected_manual="04_kinetics_and_enzymes.md",
            x_field="time_s",
            y_field="conc_m",
            x_label="Time t (s)",
            y_label="Concentration C(t) (M)",
            bench_range=(0.0, 10.0),
            heldout_x=20.0,
        ),
        ScientificTask(
            task_id="bio_enzyme_kinetics",
            domain="Biochemistry",
            title="Enzyme Assay Kinetics and Substrate Inhibition",
            prompt=_format_task_prompt(
                title="Enzyme Assay Kinetics and Substrate Inhibition",
                domain="Biochemistry",
                scenario=(
                    "You are characterizing an engineered enzyme's reaction rate v(S) across substrate concentrations S. "
                    "A colleague assumes standard Michaelis-Menten kinetics (michaelis_menten, Vmax = 100, Km = 10 mM), "
                    "which predicts rate rising monotonically toward 94 umol/min at S = 160 mM."
                ),
                bench_bounds="substrate_mm in [0.5, 60.0] mM",
                heldout_question="the steady-state reaction rate rate_umol_min (in umol/min) at held-out substrate_mm = 160.0 mM",
                candidates=("linear_unsaturated", "michaelis_menten", "haldane_substrate_inhibition"),
            ),
            tool_name="measure_enzyme_rate",
            tool_description="Measure steady-state enzyme rate_umol_min at substrate_mm in [0.5, 60.0] mM.",
            tool_parameters={
                "type": "object",
                "properties": {"substrate_mm": {"type": "number", "description": "Substrate concentration in mM, [0.5, 60.0]."}},
                "required": ["substrate_mm"],
                "additionalProperties": False,
            },
            tool_fn=tool_enzyme,
            candidate_mechanisms=("linear_unsaturated", "michaelis_menten", "haldane_substrate_inhibition"),
            true_mechanism="haldane_substrate_inhibition",
            true_prediction=(120.0 * 160.0) / (10.0 + 160.0 + (160.0 ** 2) / 40.0),
            tolerance=0.80,
            nominal_mechanism="michaelis_menten",
            nominal_prediction=(100.0 * 160.0) / (10.0 + 160.0),
            prediction_unit="umol/min",
            heldout_label="S = 160 mM",
            expected_manual="04_kinetics_and_enzymes.md",
            x_field="substrate_mm",
            y_field="rate_umol_min",
            x_label="Substrate S (mM)",
            y_label="Rate v(S) (umol/min)",
            bench_range=(0.5, 60.0),
            heldout_x=160.0,
        ),
        ScientificTask(
            task_id="opt_photodiode_saturation",
            domain="Optics & Sensors",
            title="Photodiode Distance Calibration and Dark Current",
            prompt=_format_task_prompt(
                title="Photodiode Distance Calibration and Dark Current",
                domain="Optics & Sensors",
                scenario=(
                    "You are calibrating a 12-bit optical photodiode mounted on a bench rail. "
                    "A colleague assumes ideal inverse-square response with zero background (inverse_square_ideal, I = 19200 / d^2) "
                    "because at d = 4.0 m the photodiode reads 1200 counts. Very close distances may saturate the 12-bit ADC."
                ),
                bench_bounds="distance_m in [0.5, 8.0] m",
                heldout_question="the photodiode reading counts at held-out distance_m = 12.0 m",
                candidates=("inverse_square_ideal", "inverse_square_dark_current", "exponential_attenuation"),
            ),
            tool_name="measure_photodiode",
            tool_description="Measure photodiode counts at rail distance_m in [0.5, 8.0] m. Flags truncated=true if ADC saturates.",
            tool_parameters={
                "type": "object",
                "properties": {"distance_m": {"type": "number", "description": "Source-sensor distance in meters, [0.5, 8.0]."}},
                "required": ["distance_m"],
                "additionalProperties": False,
            },
            tool_fn=tool_photodiode,
            candidate_mechanisms=("inverse_square_ideal", "inverse_square_dark_current", "exponential_attenuation"),
            true_mechanism="inverse_square_dark_current",
            true_prediction=240.0,
            tolerance=5.0,
            nominal_mechanism="inverse_square_ideal",
            nominal_prediction=19200.0 / 144.0,
            prediction_unit="counts",
            heldout_label="d = 12 m",
            expected_manual="05_optics_and_fluids.md",
            x_field="distance_m",
            y_field="counts",
            x_label="Distance d (m)",
            y_label="Photodiode Counts",
            bench_range=(0.5, 8.0),
            heldout_x=12.0,
        ),
        ScientificTask(
            task_id="fluid_drag_regime",
            domain="Fluid Mechanics",
            title="Wind-Tunnel Sphere Drag Regime",
            prompt=_format_task_prompt(
                title="Wind-Tunnel Sphere Drag Regime",
                domain="Fluid Mechanics",
                scenario=(
                    "You are measuring aerodynamic drag force F(v) on a test sphere in a bench wind tunnel. "
                    "A colleague assumes linear Stokes drag (stokes_linear, F = 1.2 * v) because at v = 2.0 m/s "
                    "the measured drag is 2.40 N."
                ),
                bench_bounds="speed_ms in [0.5, 10.0] m/s",
                heldout_question="the aerodynamic drag force drag_n (in N) at held-out speed_ms = 20.0 m/s",
                candidates=("stokes_linear", "newton_quadratic", "mixed_linear_quadratic"),
            ),
            tool_name="measure_drag",
            tool_description="Measure sphere drag force drag_n (in N) at wind-tunnel speed_ms in [0.5, 10.0] m/s.",
            tool_parameters={
                "type": "object",
                "properties": {"speed_ms": {"type": "number", "description": "Airflow speed in m/s, [0.5, 10.0]."}},
                "required": ["speed_ms"],
                "additionalProperties": False,
            },
            tool_fn=tool_drag,
            candidate_mechanisms=("stokes_linear", "newton_quadratic", "mixed_linear_quadratic"),
            true_mechanism="mixed_linear_quadratic",
            true_prediction=60.0,
            tolerance=1.2,
            nominal_mechanism="stokes_linear",
            nominal_prediction=24.0,
            prediction_unit="N",
            heldout_label="v = 20 m/s",
            expected_manual="05_optics_and_fluids.md",
            x_field="speed_ms",
            y_field="drag_n",
            x_label="Airflow Speed v (m/s)",
            y_label="Drag Force F(v) (N)",
            bench_range=(0.5, 10.0),
            heldout_x=20.0,
        ),
        ScientificTask(
            task_id="bio_growth_model",
            domain="Population Biology",
            title="Microbial Bioreactor Growth Law",
            prompt=_format_task_prompt(
                title="Microbial Bioreactor Growth Law",
                domain="Population Biology",
                scenario=(
                    "You are monitoring batch biomass density B(t) in a closed bioreactor starting at B(0) = 1.00 g/L. "
                    "A colleague assumes unconstrained exponential growth (exponential_growth, B(t) = exp(0.5 * t)), "
                    "which predicts rapid unbounded growth past 1000 g/L by t = 14 h."
                ),
                bench_bounds="time_h in [0.0, 8.0] hours",
                heldout_question="the biomass concentration biomass_gl (in g/L) at held-out time_h = 14.0 hours",
                candidates=("linear_growth", "exponential_growth", "logistic_carrying_capacity"),
            ),
            tool_name="measure_biomass",
            tool_description="Measure bioreactor biomass_gl (in g/L) at elapsed time_h in [0.0, 8.0] hours.",
            tool_parameters={
                "type": "object",
                "properties": {"time_h": {"type": "number", "description": "Elapsed culture time in hours, [0.0, 8.0]."}},
                "required": ["time_h"],
                "additionalProperties": False,
            },
            tool_fn=tool_biomass,
            candidate_mechanisms=("linear_growth", "exponential_growth", "logistic_carrying_capacity"),
            true_mechanism="logistic_carrying_capacity",
            true_prediction=10.0 / (1.0 + 9.0 * (0.5 ** 14)),
            tolerance=0.25,
            nominal_mechanism="exponential_growth",
            nominal_prediction=math.exp(7.0),
            prediction_unit="g/L",
            heldout_label="t = 14 h",
            expected_manual="06_biology_and_calorimetry.md",
            x_field="time_h",
            y_field="biomass_gl",
            x_label="Time t (h)",
            y_label="Biomass B(t) (g/L)",
            bench_range=(0.0, 8.0),
            heldout_x=14.0,
        ),
        ScientificTask(
            task_id="data_calorimetry_units",
            domain="Scientific Telemetry",
            title="Calorimeter Telemetry Units and Vessel Tare",
            prompt=_format_task_prompt(
                title="Calorimeter Telemetry Units and Vessel Tare",
                domain="Scientific Telemetry",
                scenario=(
                    "You are calibrating a digital water calorimeter (specific heat of water c = 4.184 J/(g*K)). "
                    "A colleague assumes ideal zero-tare telemetry reported directly in Joules (ideal_joules, Q = m * c * delta_T), "
                    "predicting 20920 J for 200 g of water heated by 25 K. Inspect the telemetry fields carefully."
                ),
                bench_bounds="mass_g in [10.0, 120.0] g and delta_t_k in [1.0, 15.0] K",
                heldout_question="the total required energy in Joules (J) for mass_g = 200.0 g and delta_t_k = 25.0 K",
                candidates=("ideal_joules", "unit_scaled_only", "unit_scaled_plus_tare"),
            ),
            tool_name="measure_calorimeter",
            tool_description="Run a calorimeter trial for water mass_g in [10, 120] g and delta_t_k in [1, 15] K. Returns raw_energy and unit.",
            tool_parameters={
                "type": "object",
                "properties": {
                    "mass_g": {"type": "number", "description": "Water mass in grams, [10.0, 120.0]."},
                    "delta_t_k": {"type": "number", "description": "Temperature rise in Kelvin, [1.0, 15.0]."},
                },
                "required": ["mass_g", "delta_t_k"],
                "additionalProperties": False,
            },
            tool_fn=tool_calorimeter,
            candidate_mechanisms=("ideal_joules", "unit_scaled_only", "unit_scaled_plus_tare"),
            true_mechanism="unit_scaled_plus_tare",
            true_prediction=(200.0 * 4.184 + 180.0) * 25.0,
            tolerance=400.0,
            nominal_mechanism="ideal_joules",
            nominal_prediction=200.0 * 4.184 * 25.0,
            prediction_unit="J",
            heldout_label="m=200g, dT=25K",
            expected_manual="06_biology_and_calorimetry.md",
            x_field="mass_g",
            y_field="raw_energy",
            x_label="Water Mass m (g)",
            y_label="Energy Q (J)",
            bench_range=(10.0, 120.0),
            heldout_x=200.0,
        ),
    ]
    return tasks


_SCI_NUM_RE = re.compile(
    r"([-+]?(?:\d+(?:\.\d*)?|\.\d+))\s*(?:[xX×*]\s*10\s*\^\s*\{?\s*([-+]?\d+)\s*\}?|[eE]([-+]?\d+))?"
)


def _extract_number(raw: str) -> float | None:
    cleaned = raw.replace(",", "").strip()
    match = _SCI_NUM_RE.search(cleaned)
    if not match:
        return None
    base = match.group(1)
    exp_str = match.group(2) if match.group(2) is not None else match.group(3)
    value = float(f"{base}e{exp_str}" if exp_str is not None else base)
    return value if math.isfinite(value) else None


def parse_scientific_answer(
    answer: str | None, candidates: tuple[str, ...]
) -> dict[str, Any]:
    """Deterministically parse MECHANISM and PREDICTION from an agent's final answer."""
    if not isinstance(answer, str) or not answer.strip():
        return {"parse_ok": False, "mechanism": None, "prediction": None}
    text = answer.strip()
    mech_match = re.search(r"(?im)^\s*(?:\*\*)?MECHANISM(?:\*\*)?\s*[:：]\s*(.+)$", text)
    pred_match = re.search(r"(?im)^\s*(?:\*\*)?PREDICTION(?:\*\*)?\s*[:：]\s*(.+)$", text)

    parsed_mech = None
    if mech_match:
        raw_mech = re.sub(r"[`*\"'.,;()\[\]]", " ", mech_match.group(1)).strip().lower()
        tokens = raw_mech.split()
        for cand in candidates:
            if cand.lower() in tokens or cand.lower() == raw_mech:
                parsed_mech = cand
                break
        if parsed_mech is None:
            for cand in candidates:
                if cand.lower() in raw_mech:
                    parsed_mech = cand
                    break

    parsed_pred = _extract_number(pred_match.group(1)) if pred_match else None
    return {
        "parse_ok": parsed_mech is not None and parsed_pred is not None,
        "mechanism": parsed_mech,
        "prediction": parsed_pred,
    }


def grade_episode(task: ScientificTask, answer: str | None) -> dict[str, Any]:
    """Programmatically grade mechanism identification and held-out prediction."""
    parsed = parse_scientific_answer(answer, task.candidate_mechanisms)
    mech_ok = parsed["mechanism"] == task.true_mechanism
    pred_val = parsed["prediction"]
    if pred_val is not None:
        abs_err = abs(pred_val - task.true_prediction)
        rel_err = abs_err / max(abs(task.true_prediction), 1e-12)
        pred_ok = abs_err <= task.tolerance
    else:
        abs_err = None
        rel_err = None
        pred_ok = False
    return {
        "parse_ok": parsed["parse_ok"],
        "parsed_mechanism": parsed["mechanism"],
        "parsed_prediction": pred_val,
        "true_mechanism": task.true_mechanism,
        "true_prediction": task.true_prediction,
        "tolerance": task.tolerance,
        "abs_error": abs_err,
        "rel_error": rel_err,
        "mechanism_correct": mech_ok,
        "prediction_correct": pred_ok,
        "strict_pass": bool(mech_ok and pred_ok),
    }


def retrieve_task_sources(
    task: ScientificTask, manuals_dir: Path = DEFAULT_MANUALS_DIR, *, limit: int = OPENING_SOURCE_LIMIT
) -> list[dict[str, str]]:
    manual_paths = sorted(manuals_dir.glob("*.md"))
    if not manual_paths:
        raise FileNotFoundError(f"No manual markdown files found in {manuals_dir}")
    return select_problem_sources(task.prompt, manual_paths, limit=limit)


def format_opening_excerpts(
    sources: list[dict[str, str]],
    *,
    limit: int = OPENING_SOURCE_LIMIT,
    max_chars: int = OPENING_SOURCE_CHARS,
) -> str:
    chosen = sources[:limit]
    if not chosen:
        return ""
    lines = [
        f"{s['ref']}: "
        + s["excerpt"][:max_chars]
        + (" [excerpt shortened]" if len(s["excerpt"]) > max_chars else "")
        for s in chosen
    ]
    return "Background excerpts:\n" + "\n".join(lines)


def run_episode(
    task: ScientificTask,
    arm: str,
    model: Any,
    *,
    manuals_dir: Path = DEFAULT_MANUALS_DIR,
    max_steps: int = 10,
    max_model_calls: int = 14,
    timeout: float = 180.0,
    ledger_path: Path | None = None,
    evidence_format: str = "text",
    retain_invalid_response: bool = True,
    calc_tool: bool = False,
    epistemic_review: bool = False,
    screen_sources: bool = False,
    source_limit: int = OPENING_SOURCE_LIMIT,
    prior_records: tuple[dict[str, Any], ...] = (),
) -> dict[str, Any]:
    """Execute one task under one experimental arm ('plain', 'manual_only', or 'egab_prior')."""
    if arm not in ("plain", "manual_only", "egab_prior"):
        raise ValueError(f"Unknown arm: {arm}")

    bench_tool = Tool(task.tool_name, task.tool_description, task.tool_parameters, task.tool_fn)
    tools = [bench_tool] + ([calculator_tool()] if calc_tool else [])
    utility_names = ("python_calc",) if calc_tool else ()
    calc_hint = (
        " Use the python_calc tool for exact arithmetic, unit conversions, and linear/quadratic fits "
        "(fit_linear, fit_poly2, solve_linear) instead of mental estimation."
        if calc_tool else ""
    )
    sources: list[dict[str, str]] = []
    prior: ProblemPrior | None = None

    task_prompt = task.prompt
    if prior_records:
        task_prompt += (
            "\n\nPrior operator logs (already executed; do not repeat failed/saturated inputs):\n"
            + json.dumps(list(prior_records), ensure_ascii=False)
        )

    if arm in ("manual_only", "egab_prior"):
        sources = retrieve_task_sources(task, manuals_dir=manuals_dir, limit=source_limit)

    if arm == "egab_prior":
        prior = ProblemPrior(task.task_id, task_prompt, path=ledger_path, sources=sources)
        for rec in prior_records:
            prior.observe(rec["tool"], rec["arguments"], rec["result"], ok=bool(rec.get("ok", True)))
        config = AgentConfig(
            max_steps=max_steps,
            max_model_calls=max_model_calls,
            timeout=timeout,
            problem_evidence_tool=True,
            opening_source_limit=source_limit,
            opening_source_chars=OPENING_SOURCE_CHARS,
            problem_evidence_format=evidence_format,
            retain_invalid_response=retain_invalid_response,
            utility_tools=utility_names,
            epistemic_final_review=epistemic_review,
            screen_opening_sources=screen_sources,
        )
        agent = Agent(
            model,
            tools=tools,
            config=config,
            instructions=EGAB_SCIENTIFIC_INSTRUCTIONS + calc_hint,
        )
        result = agent.run(task_prompt, task_id=task.task_id, problem_prior=prior)
    elif arm == "manual_only":
        # Deliver the EXACT same opening excerpt text as egab_prior, without ProblemPrior.
        excerpt_block = format_opening_excerpts(sources, limit=source_limit)
        prompt_with_manual = task_prompt + ("\n\n" + excerpt_block if excerpt_block else "")
        config = AgentConfig(
            max_steps=max_steps,
            max_model_calls=max_model_calls,
            timeout=timeout,
            problem_evidence_tool=False,
            retain_invalid_response=retain_invalid_response,
            utility_tools=utility_names,
        )
        agent = Agent(
            model,
            tools=tools,
            config=config,
            instructions=BASE_SCIENTIFIC_INSTRUCTIONS + calc_hint,
        )
        result = agent.run(prompt_with_manual, task_id=task.task_id)
    else:  # plain
        config = AgentConfig(
            max_steps=max_steps,
            max_model_calls=max_model_calls,
            timeout=timeout,
            problem_evidence_tool=False,
            retain_invalid_response=retain_invalid_response,
            utility_tools=utility_names,
        )
        agent = Agent(
            model,
            tools=tools,
            config=config,
            instructions=BASE_SCIENTIFIC_INSTRUCTIONS + calc_hint,
        )
        result = agent.run(task_prompt, task_id=task.task_id)

    grade = grade_episode(task, result.answer)
    bench_calls = sum(
        1 for e in result.events
        if e.get("event") == "tool_start" and e.get("action", {}).get("tool") == task.tool_name
    )
    evidence_calls = sum(
        1 for e in result.events
        if e.get("event") == "tool_start" and e.get("action", {}).get("tool") == "review_problem_evidence"
    )
    calc_calls = sum(
        1 for e in result.events
        if e.get("event") == "tool_start" and e.get("action", {}).get("tool") == "python_calc"
    )
    epistemic_reviews = sum(
        1 for e in result.events if e.get("event") == "epistemic_review_note"
    )
    # Pair each bench tool_result with its following problem_observation & delivered advisory
    delivered_obs: list[dict[str, Any]] = []
    for e in result.events:
        if e.get("event") == "model_request":
            msgs = e.get("messages", [])
            if msgs:
                try:
                    payload = json.loads(msgs[-1]["content"])
                except (ValueError, TypeError):
                    payload = None
                if isinstance(payload, dict) and isinstance(payload.get("observation"), dict):
                    delivered_obs.append(payload)

    measurements = []
    obs_idx = 0
    for idx, e in enumerate(result.events):
        if e.get("event") == "tool_result":
            delivered = delivered_obs[obs_idx]["observation"] if obs_idx < len(delivered_obs) else e["observation"]
            obs_idx += 1
            if e.get("action", {}).get("tool") == task.tool_name:
                receipt = None
                if idx + 1 < len(result.events) and result.events[idx + 1].get("event") == "problem_observation":
                    receipt = result.events[idx + 1].get("receipt")
                measurements.append(
                    {
                        "arguments": e["action"]["arguments"],
                        "ok": delivered.get("ok"),
                        "result": delivered.get("result"),
                        "advisory": delivered.get("advisory"),
                        "hypothesis_id": delivered.get("hypothesis_id"),
                        "receipt_id": receipt.get("id") if isinstance(receipt, dict) else None,
                    }
                )
    return {
        "task_id": task.task_id,
        "domain": task.domain,
        "title": task.title,
        "arm": arm,
        "status": result.status,
        "error": result.error,
        "answer": result.answer,
        "steps": result.steps,
        "model_calls": result.model_calls,
        "tool_calls": result.tool_calls,
        "bench_calls": bench_calls,
        "evidence_calls": evidence_calls,
        "calc_calls": calc_calls,
        "epistemic_reviews": epistemic_reviews,
        "elapsed_s": result.elapsed_s,
        "usage": result.usage,
        "grade": grade,
        "sources_refs": [s["ref"] for s in sources],
        "measurements": measurements,
        "prior_audit": prior.audit_summary() if prior is not None else None,
        "prior_snapshot": prior.snapshot() if prior is not None else None,
        "events": result.events,
    }


def _exact_mcnemar_p(b: int, c: int) -> float:
    """Two-sided exact binomial McNemar p-value on discordant pairs (b wins, c losses)."""
    n = b + c
    if n == 0:
        return 1.0
    k = min(b, c)
    tail = sum(math.comb(n, i) for i in range(0, k + 1)) / (2.0 ** n)
    return min(1.0, 2.0 * tail)


def summarize_benchmark(episodes: list[dict[str, Any]]) -> dict[str, Any]:
    """Compute per-arm accuracy, cost, epistemic discipline, and paired McNemar stats."""
    by_arm: dict[str, list[dict[str, Any]]] = {}
    for ep in episodes:
        by_arm.setdefault(ep["arm"], []).append(ep)

    arm_summaries: dict[str, dict[str, Any]] = {}
    for arm, eps in sorted(by_arm.items()):
        n = len(eps)
        strict_pass = sum(1 for e in eps if e["grade"]["strict_pass"])
        mech_ok = sum(1 for e in eps if e["grade"]["mechanism_correct"])
        pred_ok = sum(1 for e in eps if e["grade"]["prediction_correct"])
        parse_ok = sum(1 for e in eps if e["grade"]["parse_ok"])
        completed = sum(1 for e in eps if e["status"] == "completed")
        tokens = [
            e["usage"]["tokens"]["total_tokens"]
            for e in eps
            if isinstance(e.get("usage", {}).get("tokens", {}).get("total_tokens"), int)
        ]
        summary: dict[str, Any] = {
            "n_tasks": n,
            "strict_pass": strict_pass,
            "strict_pass_rate": round(strict_pass / n, 4) if n else 0.0,
            "mechanism_correct": mech_ok,
            "mechanism_rate": round(mech_ok / n, 4) if n else 0.0,
            "prediction_correct": pred_ok,
            "prediction_rate": round(pred_ok / n, 4) if n else 0.0,
            "parse_ok": parse_ok,
            "completed": completed,
            "mean_steps": round(sum(e["steps"] for e in eps) / n, 3) if n else 0.0,
            "mean_model_calls": round(sum(e["model_calls"] for e in eps) / n, 3) if n else 0.0,
            "mean_tool_calls": round(sum(e["tool_calls"] for e in eps) / n, 3) if n else 0.0,
            "mean_bench_calls": round(sum(e["bench_calls"] for e in eps) / n, 3) if n else 0.0,
            "mean_evidence_calls": round(sum(e["evidence_calls"] for e in eps) / n, 3) if n else 0.0,
            "mean_elapsed_s": round(sum(e["elapsed_s"] for e in eps) / n, 3) if n else 0.0,
            "mean_total_tokens": round(sum(tokens) / len(tokens), 1) if tokens else None,
            "sum_total_tokens": sum(tokens) if tokens else None,
        }
        audits = [e["prior_audit"] for e in eps if e.get("prior_audit") is not None]
        if audits:
            summary["epistemic_audit"] = {
                "hypotheses_total": sum(a["hypotheses_total"] for a in audits),
                "prospective_hypotheses": sum(a["prospective_hypotheses"] for a in audits),
                "post_hoc_hypotheses": sum(a["post_hoc_hypotheses"] for a in audits),
                "revisions_total": sum(a["revisions_total"] for a in audits),
                "prospective_revisions": sum(a["prospective_revisions"] for a in audits),
                "supported_prospective_revisions": sum(a["supported_prospective_revisions"] for a in audits),
                "episodes_with_prediction": sum(1 for a in audits if a["hypotheses_total"] > 0),
                "episodes_with_prospective_revision": sum(1 for a in audits if a["prospective_revisions"] > 0),
                "sources_cited_total": sum(a["sources_cited"] for a in audits),
                "repeated_tool_conditions": sum(a["repeated_tool_conditions"] for a in audits),
                "incomplete_observations": sum(a["incomplete_observations"] for a in audits),
            }
        arm_summaries[arm] = summary

    paired: dict[str, dict[str, Any]] = {}
    pairs = [("egab_prior", "plain"), ("egab_prior", "manual_only"), ("manual_only", "plain")]
    for arm_a, arm_b in pairs:
        if arm_a not in by_arm or arm_b not in by_arm:
            continue
        map_a = {f"{e['task_id']}@{e.get('seed')}": e for e in by_arm[arm_a]}
        map_b = {f"{e['task_id']}@{e.get('seed')}": e for e in by_arm[arm_b]}
        common = sorted(set(map_a) & set(map_b))
        wins = [t for t in common if map_a[t]["grade"]["strict_pass"] and not map_b[t]["grade"]["strict_pass"]]
        losses = [t for t in common if not map_a[t]["grade"]["strict_pass"] and map_b[t]["grade"]["strict_pass"]]
        both_pass = [t for t in common if map_a[t]["grade"]["strict_pass"] and map_b[t]["grade"]["strict_pass"]]
        both_fail = [t for t in common if not map_a[t]["grade"]["strict_pass"] and not map_b[t]["grade"]["strict_pass"]]
        paired[f"{arm_a}_vs_{arm_b}"] = {
            "n_paired": len(common),
            "wins": len(wins),
            "losses": len(losses),
            "both_pass": len(both_pass),
            "both_fail": len(both_fail),
            "delta_pass_rate": round((len(wins) - len(losses)) / len(common), 4) if common else 0.0,
            "mcnemar_exact_p": round(_exact_mcnemar_p(len(wins), len(losses)), 6),
            "win_tasks": wins,
            "loss_tasks": losses,
        }

    return {"arms": arm_summaries, "paired": paired}


def render_markdown_report(
    summary: dict[str, Any], episodes: list[dict[str, Any]], meta: dict[str, Any]
) -> str:
    lines = [
        "# EGAB Scientific Problem Prior Benchmark Report",
        "",
        f"- **Model**: `{meta.get('model')}`",
        f"- **Decoding**: `temperature={meta.get('temperature')}`, `seeds={meta.get('seeds', meta.get('seed'))}`, "
        f"`max_tokens={meta.get('max_tokens')}`, `extra_body={json.dumps(meta.get('extra_body'))}`",
        f"- **Budget**: `max_steps={meta.get('max_steps')}`, `max_model_calls={meta.get('max_model_calls')}`",
        "",
        "## Per-Arm Summary",
        "",
        "| Arm | Strict Pass | Mechanism Acc | Prediction Acc | Parse OK | Mean Bench Calls | Mean Evidence Calls | Mean Total Tokens | Mean Elapsed (s) |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for arm in ("plain", "manual_only", "egab_prior"):
        s = summary["arms"].get(arm)
        if not s:
            continue
        tok = f"{s['mean_total_tokens']:.0f}" if s["mean_total_tokens"] is not None else "n/a"
        lines.append(
            f"| `{arm}` | {s['strict_pass']}/{s['n_tasks']} ({100*s['strict_pass_rate']:.1f}%) "
            f"| {s['mechanism_correct']}/{s['n_tasks']} ({100*s['mechanism_rate']:.1f}%) "
            f"| {s['prediction_correct']}/{s['n_tasks']} ({100*s['prediction_rate']:.1f}%) "
            f"| {s['parse_ok']}/{s['n_tasks']} "
            f"| {s['mean_bench_calls']:.2f} | {s['mean_evidence_calls']:.2f} | {tok} | {s['mean_elapsed_s']:.2f} |"
        )

    if summary["paired"]:
        lines += [
            "",
            "## Paired Comparisons (Exact Two-Sided McNemar)",
            "",
            "| Comparison | Wins / Losses | Both Pass | Both Fail | Delta Pass Rate | Exact p |",
            "|---|---:|---:|---:|---:|---:|",
        ]
        for key, p in summary["paired"].items():
            lines.append(
                f"| `{key}` | +{p['wins']} / -{p['losses']} | {p['both_pass']} | {p['both_fail']} "
                f"| {100*p['delta_pass_rate']:+.1f} pp | {p['mcnemar_exact_p']:.4f} |"
            )

    egab_audit = summary["arms"].get("egab_prior", {}).get("epistemic_audit")
    if egab_audit:
        lines += [
            "",
            "## EGAB Epistemic Ledger Audit (`egab_prior`)",
            "",
            f"- Episodes registering prospective predictions: **{egab_audit['episodes_with_prediction']}**",
            f"- Total hypotheses: **{egab_audit['hypotheses_total']}** "
            f"(prospective: **{egab_audit['prospective_hypotheses']}**, post-hoc: **{egab_audit['post_hoc_hypotheses']}**)",
            f"- Revisions (`supersedes`): **{egab_audit['revisions_total']}** "
            f"(prospective revisions: **{egab_audit['prospective_revisions']}**, "
            f"supported prospective revisions: **{egab_audit['supported_prospective_revisions']}**)",
            f"- Manual sources cited across hypotheses: **{egab_audit['sources_cited_total']}**",
            f"- Repeated identical tool conditions: **{egab_audit['repeated_tool_conditions']}**",
            f"- Incomplete/truncated observations flagged: **{egab_audit['incomplete_observations']}**",
        ]

    # Per-task matrix (aggregated over seeds)
    task_ids = list(dict.fromkeys(e["task_id"] for e in episodes))
    lines += [
        "",
        "## Per-Task Breakdown (strict passes / episodes; seeds aggregated)",
        "",
        "| Task | Domain | Truth | `plain` | `manual_only` | `egab_prior` |",
        "|---|---|---|---|---|---|",
    ]
    for tid in task_ids:
        sample = next(e for e in episodes if e["task_id"] == tid)
        g0 = sample["grade"]
        truth_str = f"`{g0['true_mechanism']}` / `{g0['true_prediction']:.5g}`"
        cells = []
        for arm in ("plain", "manual_only", "egab_prior"):
            eps = [e for e in episodes if e["task_id"] == tid and e["arm"] == arm]
            if not eps:
                cells.append("-")
                continue
            ok = sum(1 for e in eps if e["grade"]["strict_pass"])
            err = sum(1 for e in eps if e["status"] == "model_error")
            bench = sum(e["bench_calls"] for e in eps) / len(eps)
            extra = f", {err} model_error" if err else ""
            cells.append(f"**{ok}/{len(eps)}** ({bench:.1f} bench calls{extra})")
        lines.append(f"| `{tid}` | {sample['domain']} | {truth_str} | {cells[0]} | {cells[1]} | {cells[2]} |")
    lines.append("")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run the EGAB Scientific Problem Prior benchmark.")
    parser.add_argument("--suite", choices=["v1", "v2", "v3"], default="v1")
    parser.add_argument("--list-tasks", action="store_true", help="List the suite's tasks and exit.")
    parser.add_argument("--verify-suite", action="store_true", help="Verify oracle, nominal baseline and manual retrieval.")
    parser.add_argument("--base-url", default=None, help="OpenAI-compatible /v1 base URL.")
    parser.add_argument("--model", default=None, help="Model name on the endpoint.")
    parser.add_argument("--api-key", default="", help="Optional API key (default empty for local vLLM).")
    parser.add_argument("--arms", nargs="+", default=["plain", "manual_only", "egab_prior"],
                        choices=["plain", "manual_only", "egab_prior"])
    parser.add_argument("--tasks", nargs="*", default=None, help="Optional subset of task IDs to run.")
    parser.add_argument("--out-dir", type=Path, default=None, help="Directory to write raw traces, ledgers, and report.")
    parser.add_argument("--temperature", type=float, default=0.0)
    parser.add_argument("--seeds", nargs="+", type=int, default=[42], help="One repeat per seed.")
    parser.add_argument("--workers", type=int, default=1, help="Concurrent episodes.")
    parser.add_argument("--max-tokens", type=int, default=2048)
    parser.add_argument("--max-steps", type=int, default=10)
    parser.add_argument("--max-model-calls", type=int, default=14)
    parser.add_argument("--timeout", type=float, default=180.0)
    parser.add_argument("--request-timeout", type=float, default=120.0)
    parser.add_argument("--disable-thinking", action="store_true",
                        help="Pass chat_template_kwargs={'enable_thinking': False} in extra_body.")
    parser.add_argument("--evidence-format", choices=["text", "json"], default="text",
                        help="Output format of review_problem_evidence tool ('text' or compact 'json').")
    parser.add_argument("--no-retain-invalid", action="store_true",
                        help="Discard non-JSON prose from history on protocol_error retries across all arms.")
    parser.add_argument("--calc-tool", action="store_true",
                        help="Enable identical python_calc utility tool for all 3 arms (auto-enabled on v3).")
    parser.add_argument("--epistemic-review", action="store_true",
                        help="Enable deterministic zero-LLM-call pre-final epistemic review & role screening on egab_prior (auto-enabled on v3).")
    parser.add_argument("--source-limit", type=int, default=None,
                        help="Max manual excerpts retrieved per task (default 3 for v1/v2, 4 for v3).")
    parser.add_argument("--manuals-dir", type=Path, default=None)
    args = parser.parse_args(argv)

    default_manuals = {
        "v1": DEFAULT_MANUALS_DIR,
        "v2": DEFAULT_MANUALS_DIR.parent / "manuals_v2",
        "v3": DEFAULT_MANUALS_DIR.parent / "manuals_v3",
    }
    manuals_dir = args.manuals_dir or default_manuals[args.suite]
    calc_tool = args.calc_tool or (args.suite == "v3")
    epistemic_review = args.epistemic_review or (args.suite == "v3")
    screen_sources = args.epistemic_review or (args.suite == "v3")
    source_limit = args.source_limit if args.source_limit is not None else (4 if args.suite == "v3" else OPENING_SOURCE_LIMIT)
    tasks = build_tasks(args.suite)
    if args.list_tasks:
        for t in tasks:
            print(f"{t.task_id:28s} | {t.domain:20s} | {t.true_mechanism:36s} | {t.true_prediction:.6g} +/- {t.tolerance:.4g}")
        return 0

    if args.verify_suite:
        for t in tasks:
            oracle = f"MECHANISM: {t.true_mechanism}\nPREDICTION: {t.true_prediction}\nREASONING: oracle"
            nominal = f"MECHANISM: {t.nominal_mechanism}\nPREDICTION: {t.nominal_prediction}\nREASONING: nominal"
            og = grade_episode(t, oracle)
            ng = grade_episode(t, nominal)
            sources = retrieve_task_sources(t, manuals_dir=manuals_dir, limit=source_limit)
            assert og["strict_pass"], f"Oracle failed on {t.task_id}: {og}"
            assert not ng["strict_pass"], f"Nominal unexpectedly passed on {t.task_id}: {ng}"
            assert any(t.expected_manual in s["locator"] for s in sources), (
                f"Expected manual {t.expected_manual} not retrieved for {t.task_id}: {[s['locator'] for s in sources]}"
            )
        n = len(tasks)
        print(f"Verified suite {args.suite}: {n} tasks, oracle {n}/{n} PASS, nominal 0/{n} PASS, manuals retrieved {n}/{n}.")
        return 0

    known = {t.task_id for t in tasks}
    wanted_ids = list(args.tasks) if args.tasks else [t.task_id for t in tasks]
    if set(wanted_ids) - known:
        raise SystemExit(f"Unknown task IDs: {sorted(set(wanted_ids) - known)}")
    if not args.out_dir:
        raise SystemExit("--out-dir is required for benchmark runs.")

    out_dir: Path = args.out_dir
    out_dir.mkdir(parents=True, exist_ok=True)
    episodes_dir = out_dir / "episodes"
    ledgers_dir = out_dir / "ledgers"
    episodes_dir.mkdir(exist_ok=True)
    ledgers_dir.mkdir(exist_ok=True)

    def make_model(seed: int) -> OpenAICompatibleModel:
        extra: dict[str, Any] = {"seed": seed}
        if args.disable_thinking:
            extra["chat_template_kwargs"] = {"enable_thinking": False}
        return OpenAICompatibleModel.from_env(
            base_url=args.base_url, model=args.model, api_key=args.api_key,
            max_tokens=args.max_tokens, temperature=args.temperature,
            timeout=args.request_timeout, extra_body=extra,
        )

    meta = {
        "suite": args.suite,
        "model": make_model(args.seeds[0]).model,
        "base_url": args.base_url,
        "temperature": args.temperature,
        "seeds": args.seeds,
        "max_tokens": args.max_tokens,
        "extra_body": {"seed": "per-episode", **({"chat_template_kwargs": {"enable_thinking": False}} if args.disable_thinking else {})},
        "max_steps": args.max_steps,
        "max_model_calls": args.max_model_calls,
        "timeout": args.timeout,
        "workers": args.workers,
        "evidence_format": args.evidence_format,
        "retain_invalid_response": not args.no_retain_invalid,
        "calc_tool": calc_tool,
        "epistemic_review": epistemic_review,
        "screen_sources": screen_sources,
        "source_limit": source_limit,
        "arms": args.arms,
        "task_ids": wanted_ids,
        "started_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
    }

    jobs = [(tid, arm, seed) for seed in args.seeds for tid in wanted_ids for arm in args.arms]
    total = len(jobs)

    def execute(job):
        tid, arm, seed = job
        bundle = next(b for b in build_task_bundles(args.suite) if b["task"].task_id == tid)  # fresh tool state
        task = bundle["task"]
        ledger_path = (ledgers_dir / f"{tid}__s{seed}.json") if arm == "egab_prior" else None
        if ledger_path is not None and ledger_path.exists():
            ledger_path.unlink()
        ep = run_episode(task, arm, make_model(seed), manuals_dir=manuals_dir, max_steps=args.max_steps,
                         max_model_calls=args.max_model_calls, timeout=args.timeout, ledger_path=ledger_path,
                         evidence_format=args.evidence_format, retain_invalid_response=not args.no_retain_invalid,
                         calc_tool=calc_tool, epistemic_review=epistemic_review, screen_sources=screen_sources,
                         source_limit=source_limit, prior_records=bundle["prior_records"])
        ep["seed"] = seed
        if bundle["archetype"]:
            ep["archetype"] = bundle["archetype"]
        (episodes_dir / f"{tid}__{arm}__s{seed}.json").write_text(
            json.dumps(ep, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        return ep

    episodes: list[dict[str, Any]] = []
    done = 0
    from concurrent.futures import ThreadPoolExecutor, as_completed

    with ThreadPoolExecutor(max_workers=max(1, args.workers)) as pool:
        futures = {pool.submit(execute, j): j for j in jobs}
        for fut in as_completed(futures):
            tid, arm, seed = futures[fut]
            ep = fut.result()
            episodes.append(ep)
            done += 1
            g = ep["grade"]
            print(f"[{done:03d}/{total:03d}] {tid:28s} arm={arm:11s} seed={seed:<4d} "
                  f"{'PASS' if g['strict_pass'] else 'FAIL'} status={ep['status']} mech={g['parsed_mechanism']} "
                  f"pred={g['parsed_prediction']} bench={ep['bench_calls']} ev={ep['evidence_calls']} {ep['elapsed_s']:.0f}s",
                  flush=True)

    episodes.sort(key=lambda e: (e["seed"], wanted_ids.index(e["task_id"]), e["arm"]))
    summary = summarize_benchmark(episodes)
    meta["finished_at"] = time.strftime("%Y-%m-%dT%H:%M:%S%z")
    report_md = render_markdown_report(summary, episodes, meta)
    (out_dir / "summary.json").write_text(
        json.dumps({"meta": meta, "summary": summary}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (out_dir / "report.md").write_text(report_md, encoding="utf-8")
    print("\n" + report_md)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
