"""Suite v2: noisy, measurement-budgeted tasks with hidden edge effects.

Differences from v1 (frozen before any v2 run, see protocol.md):
  * every reading carries deterministic bounded noise (uniform, +/-1-1.5% or +/-0.15 C);
  * each investigation allows at most ``BENCH_BUDGET`` measurements;
  * four candidate mechanisms where a hidden second effect appears only at the
    window edge or in an instrument note (``spec_note``), and the held-out target
    lies where that effect matters;
  * tool state is created fresh by ``build_tasks_v2()`` for every episode.
"""

from __future__ import annotations

import hashlib
import json
import math
from typing import Any, Callable

from .scientific_prior_bench import ScientificTask, _format_task_prompt, _require_number

BENCH_BUDGET = 6
_BUDGET_TEXT = (
    f"at most {BENCH_BUDGET} bench measurements per investigation; readouts carry instrument noise "
    "(see the handbook) and may include instrument notes"
)


def _unit_noise(task_id: str, key: str, occurrence: int) -> float:
    digest = hashlib.sha256(f"{task_id}|{key}|{occurrence}".encode()).digest()
    return 2.0 * (int.from_bytes(digest[:8], "big") / 2.0**64) - 1.0


def _sig(value: float) -> float:
    return float(f"{value:.6g}")


def _bench(task_id: str, spec: list[tuple[str, float, float, bool]], evaluate: Callable[..., dict[str, Any]]):
    state = {"used": 0, "seen": {}}

    def tool(args: dict[str, Any]) -> dict[str, Any]:
        values = []
        try:
            for name, lo, hi, integer in spec:
                v = _require_number(args, name, integer=integer)
                if not (lo <= v <= hi):
                    return {"error": f"{name}={v} is outside the allowed bench range [{lo}, {hi}]."}
                values.append(v)
        except ValueError as exc:
            return {"error": str(exc)}
        if state["used"] >= BENCH_BUDGET:
            return {"error": f"Bench time exhausted: at most {BENCH_BUDGET} measurements per investigation."}
        key = json.dumps(values)
        occurrence = state["seen"].get(key, 0)
        state["seen"][key] = occurrence + 1
        state["used"] += 1
        noise = _unit_noise(task_id, key, occurrence)
        return evaluate(values, noise)

    return tool


def _schema(props: dict[str, tuple[str, str]]) -> dict[str, Any]:
    return {
        "type": "object",
        "properties": {k: {"type": t, "description": d} for k, (t, d) in props.items()},
        "required": list(props),
        "additionalProperties": False,
    }


def build_tasks_v2() -> list[ScientificTask]:
    tasks: list[ScientificTask] = []

    def add(**kw):
        tasks.append(ScientificTask(**kw))

    # 1 quadrature + roundoff floor
    def quad_true(n):
        return 0.05 / n**2 + 2e-7

    add(
        task_id="v2_quadrature_floor", domain="Numerical Analysis",
        title="Quadrature Convergence with a Late Floor",
        prompt=_format_task_prompt(
            title="Quadrature Convergence with a Late Floor", domain="Numerical Analysis",
            scenario=("You are auditing a composite integration routine. A colleague believes it is composite "
                      "Simpson's rule (fourth_order) because at N = 16 panels the absolute error is 1.955e-4."),
            bench_bounds=f"integer panels N in [4, 256]; {_BUDGET_TEXT}",
            heldout_question="the absolute quadrature error abs_error at N = 4096 panels",
            candidates=("first_order", "second_order", "second_order_roundoff_floor", "fourth_order")),
        tool_name="run_quadrature", tool_description="Run the quadrature benchmark at panel count N in [4, 256]; returns abs_error.",
        tool_parameters=_schema({"panels": ("integer", "Panels N in [4, 256].")}),
        tool_fn=_bench("v2_quadrature_floor", [("panels", 4, 256, True)],
                       lambda v, z: {"panels": int(v[0]), "abs_error": _sig(quad_true(v[0]) * (1 + 0.015 * z))}),
        candidate_mechanisms=("first_order", "second_order", "second_order_roundoff_floor", "fourth_order"),
        true_mechanism="second_order_roundoff_floor", true_prediction=quad_true(4096), tolerance=0.15 * quad_true(4096),
        nominal_mechanism="fourth_order", nominal_prediction=quad_true(16) * (16 / 4096) ** 4,
        prediction_unit="abs_error", heldout_label="N = 4096", expected_manual="01_numerical_methods_v2.md",
        x_field="panels", y_field="abs_error", x_label="Panels N", y_label="Absolute error",
        bench_range=(4.0, 256.0), heldout_x=4096.0)

    # 2 ODE + roundoff floor
    def ode_true(dt):
        return 2.5 * dt**2 + 4e-5

    def ode_eval(v, z):
        dt = v[0]
        if dt > 0.25:
            return {"error": "Numerical overflow: step size dt exceeds explicit stability bound.", "dt": dt, "diverged": True}
        return {"dt": dt, "global_error": _sig(ode_true(dt) * (1 + 0.015 * z)), "diverged": False}

    add(
        task_id="v2_ode_floor", domain="Numerical Analysis", title="ODE Integrator with a Roundoff Floor",
        prompt=_format_task_prompt(
            title="ODE Integrator with a Roundoff Floor", domain="Numerical Analysis",
            scenario=("You are evaluating a black-box explicit ODE time-stepper on a decay problem. A colleague "
                      "assumes pure 2nd-order behaviour E = 2.5*dt^2 because at dt = 0.1 the global error is 0.0254. "
                      "Large steps may exceed the stability bound."),
            bench_bounds=f"step size dt in [0.01, 0.3]; {_BUDGET_TEXT}",
            heldout_question="the global error global_error at dt = 0.001",
            candidates=("forward_euler", "midpoint_rk2", "midpoint_rk2_roundoff_floor", "rk4")),
        tool_name="run_ode_step", tool_description="Run the ODE integrator at step size dt in [0.01, 0.3]; returns global_error or a divergence error.",
        tool_parameters=_schema({"dt": ("number", "Step size dt in [0.01, 0.3].")}),
        tool_fn=_bench("v2_ode_floor", [("dt", 0.01, 0.3, False)], ode_eval),
        candidate_mechanisms=("forward_euler", "midpoint_rk2", "midpoint_rk2_roundoff_floor", "rk4"),
        true_mechanism="midpoint_rk2_roundoff_floor", true_prediction=ode_true(0.001), tolerance=0.15 * ode_true(0.001),
        nominal_mechanism="midpoint_rk2", nominal_prediction=2.5 * 0.001**2,
        prediction_unit="global_error", heldout_label="dt = 0.001", expected_manual="01_numerical_methods_v2.md",
        x_field="dt", y_field="global_error", x_label="Step size dt", y_label="Global error",
        bench_range=(0.01, 0.25), heldout_x=0.001)

    # 3 spring + coil bind (note)
    def spring_eval(v, z):
        x = min(0.30 + 0.40 * v[0], 6.5) * (1 + 0.015 * z)
        return {"force_n": v[0], "extension_cm": _sig(x), "spec_note": "Coil-bind (solid) limit of this spring: 6.5 cm."}

    add(
        task_id="v2_spring_coil_bind", domain="Classical Mechanics", title="Spring Rig with a Coil-Bind Limit",
        prompt=_format_task_prompt(
            title="Spring Rig with a Coil-Bind Limit", domain="Classical Mechanics",
            scenario=("You are calibrating a static spring rig. A previous operator assumed ideal Hooke's law through "
                      "the origin (hooke_ideal, k = 2.0 N/cm) because 2.0 N gives about 1.0 cm."),
            bench_bounds=f"force_n in [0.5, 7.0] N; {_BUDGET_TEXT}",
            heldout_question="the extension extension_cm (cm) at held-out load force_n = 20.0 N",
            candidates=("hooke_ideal", "hooke_zero_offset", "quadratic_stiffening", "hooke_zero_offset_coil_bind")),
        tool_name="measure_spring", tool_description="Apply force_n in [0.5, 7.0] N and measure extension_cm; the rig prints an instrument note.",
        tool_parameters=_schema({"force_n": ("number", "Force in N, [0.5, 7.0].")}),
        tool_fn=_bench("v2_spring_coil_bind", [("force_n", 0.5, 7.0, False)], spring_eval),
        candidate_mechanisms=("hooke_ideal", "hooke_zero_offset", "quadratic_stiffening", "hooke_zero_offset_coil_bind"),
        true_mechanism="hooke_zero_offset_coil_bind", true_prediction=6.5, tolerance=0.3,
        nominal_mechanism="hooke_ideal", nominal_prediction=10.0,
        prediction_unit="cm", heldout_label="F = 20 N", expected_manual="02_classical_mechanics_v2.md",
        x_field="force_n", y_field="extension_cm", x_label="Force F (N)", y_label="Extension (cm)",
        bench_range=(0.5, 7.0), heldout_x=20.0)

    # 4 pendulum arrest
    add(
        task_id="v2_pendulum_arrest", domain="Classical Mechanics", title="Pendulum Decay to Arrest",
        prompt=_format_task_prompt(
            title="Pendulum Decay to Arrest", domain="Classical Mechanics",
            scenario=("You are characterizing damping of a pendulum released at 25.0 deg. A colleague expects "
                      "viscous exponential damping, A(n) = 25*0.92^n, since A(2) = 21.16 deg."),
            bench_bounds=f"integer cycle n in [0, 8]; {_BUDGET_TEXT}",
            heldout_question="the peak amplitude amplitude_deg (deg) at held-out cycle n = 16",
            candidates=("viscous_exponential", "coulomb_linear", "quadratic_drag")),
        tool_name="measure_oscillation", tool_description="Read peak amplitude_deg at integer cycle in [0, 8].",
        tool_parameters=_schema({"cycle": ("integer", "Cycle index in [0, 8].")}),
        tool_fn=_bench("v2_pendulum_arrest", [("cycle", 0, 8, True)],
                       lambda v, z: {"cycle": int(v[0]), "amplitude_deg": _sig(max(0.0, 25.0 - 1.92 * v[0]) * (1 + 0.015 * z))}),
        candidate_mechanisms=("viscous_exponential", "coulomb_linear", "quadratic_drag"),
        true_mechanism="coulomb_linear", true_prediction=0.0, tolerance=0.5,
        nominal_mechanism="viscous_exponential", nominal_prediction=25.0 * 0.92**16,
        prediction_unit="deg", heldout_label="n = 16", expected_manual="02_classical_mechanics_v2.md",
        x_field="cycle", y_field="amplitude_deg", x_label="Cycle n", y_label="Amplitude (deg)",
        bench_range=(0.0, 8.0), heldout_x=16.0)

    # 5 cooling, short noisy window
    def cool_true(t):
        return 36.0 + 54.0 * 0.5 ** (t / 3.0)

    add(
        task_id="v2_cooling_noisy", domain="Thermodynamics", title="Cooling Law from a Short Noisy Window",
        prompt=_format_task_prompt(
            title="Cooling Law from a Short Noisy Window", domain="Thermodynamics",
            scenario=("A metal probe heated to 90.0 C cools in an enclosed chamber. A colleague assumes Newton cooling "
                      "to standard 20.0 C room air (newton_standard_ambient)."),
            bench_bounds=f"time_min in [0.0, 6.0]; {_BUDGET_TEXT}",
            heldout_question="the probe temperature temp_c (C) at held-out time_min = 24.0",
            candidates=("newton_standard_ambient", "newton_shifted_ambient", "linear_cooling")),
        tool_name="measure_temperature", tool_description="Measure probe temp_c (C) at time_min in [0.0, 6.0].",
        tool_parameters=_schema({"time_min": ("number", "Time in minutes, [0.0, 6.0].")}),
        tool_fn=_bench("v2_cooling_noisy", [("time_min", 0.0, 6.0, False)],
                       lambda v, z: {"time_min": v[0], "temp_c": _sig(cool_true(v[0]) + 0.15 * z)}),
        candidate_mechanisms=("newton_standard_ambient", "newton_shifted_ambient", "linear_cooling"),
        true_mechanism="newton_shifted_ambient", true_prediction=cool_true(24.0), tolerance=1.5,
        nominal_mechanism="newton_standard_ambient", nominal_prediction=20.0 + 70.0 * (43.0 / 70.0) ** 8,
        prediction_unit="C", heldout_label="t = 24 min", expected_manual="03_thermal_and_circuits_v2.md",
        x_field="time_min", y_field="temp_c", x_label="Time (min)", y_label="Temperature (C)",
        bench_range=(0.0, 6.0), heldout_x=24.0)

    # 6 filter + feedthrough (note)
    def filt_true(f):
        return 1.0 / math.sqrt(1.0 + (f / 100.0) ** 4)

    add(
        task_id="v2_filter_feedthrough", domain="Electronics", title="Filter with Parasitic Feedthrough",
        prompt=_format_task_prompt(
            title="Filter with Parasitic Feedthrough", domain="Electronics",
            scenario=("An unlabeled analog filter board has cutoff fc = 100 Hz. A colleague assumes a 1st-order RC "
                      "low-pass because the linear gain at 100 Hz is 0.7071."),
            bench_bounds=f"freq_hz in [10, 400]; {_BUDGET_TEXT}",
            heldout_question="the linear gain magnitude gain_linear (not dB) at held-out freq_hz = 1000",
            candidates=("first_order_lowpass", "second_order_butterworth", "first_order_highpass",
                        "second_order_butterworth_feedthrough")),
        tool_name="measure_filter", tool_description="Measure gain_linear at freq_hz in [10, 400]; the board prints an instrument note.",
        tool_parameters=_schema({"freq_hz": ("number", "Frequency in Hz, [10, 400].")}),
        tool_fn=_bench("v2_filter_feedthrough", [("freq_hz", 10.0, 400.0, False)],
                       lambda v, z: {"freq_hz": v[0], "gain_linear": _sig(filt_true(v[0]) * (1 + 0.015 * z)),
                                     "spec_note": "Parasitic feedthrough adds 0.00316 to linear gain at f >= 500 Hz (outside generator range)."}),
        candidate_mechanisms=("first_order_lowpass", "second_order_butterworth", "first_order_highpass",
                              "second_order_butterworth_feedthrough"),
        true_mechanism="second_order_butterworth_feedthrough", true_prediction=filt_true(1000.0) + 0.00316, tolerance=0.0007,
        nominal_mechanism="first_order_lowpass", nominal_prediction=1.0 / math.sqrt(1.0 + 100.0),
        prediction_unit="linear_gain", heldout_label="f = 1000 Hz", expected_manual="03_thermal_and_circuits_v2.md",
        x_field="freq_hz", y_field="gain_linear", x_label="Frequency (Hz)", y_label="Linear gain",
        bench_range=(10.0, 400.0), heldout_x=1000.0)

    # 7 reversible reaction
    def rx_true(t):
        return 0.2 + 0.8 * math.exp(-0.3 * t)

    add(
        task_id="v2_reversible_reaction", domain="Chemistry", title="Reaction Order with an Equilibrium Plateau",
        prompt=_format_task_prompt(
            title="Reaction Order with an Equilibrium Plateau", domain="Chemistry",
            scenario=("You are measuring isothermal reactant decay from C(0) = 1.00 M. A colleague assumes irreversible "
                      "first-order kinetics, C = exp(-0.3 t), consistent with early readings."),
            bench_bounds=f"time_s in [0, 6]; {_BUDGET_TEXT}",
            heldout_question="the concentration conc_m (M) at held-out time_s = 30",
            candidates=("zero_order", "first_order", "second_order", "reversible_first_order")),
        tool_name="measure_concentration", tool_description="Sample conc_m (M) at time_s in [0, 6].",
        tool_parameters=_schema({"time_s": ("number", "Time in s, [0, 6].")}),
        tool_fn=_bench("v2_reversible_reaction", [("time_s", 0.0, 6.0, False)],
                       lambda v, z: {"time_s": v[0], "conc_m": _sig(rx_true(v[0]) * (1 + 0.015 * z))}),
        candidate_mechanisms=("zero_order", "first_order", "second_order", "reversible_first_order"),
        true_mechanism="reversible_first_order", true_prediction=rx_true(30.0), tolerance=0.015,
        nominal_mechanism="first_order", nominal_prediction=math.exp(-9.0),
        prediction_unit="M", heldout_label="t = 30 s", expected_manual="04_kinetics_and_enzymes_v2.md",
        x_field="time_s", y_field="conc_m", x_label="Time (s)", y_label="Concentration (M)",
        bench_range=(0.0, 6.0), heldout_x=30.0)

    # 8 enzyme noisy
    def enz_true(s):
        return 120.0 * s / (10.0 + s + s * s / 40.0)

    add(
        task_id="v2_enzyme_noisy", domain="Biochemistry", title="Substrate Inhibition under Noise",
        prompt=_format_task_prompt(
            title="Substrate Inhibition under Noise", domain="Biochemistry",
            scenario=("You are characterizing an engineered enzyme. A colleague assumes Michaelis-Menten kinetics "
                      "(Vmax = 100, Km = 10 mM), which predicts about 94 umol/min at S = 160 mM."),
            bench_bounds=f"substrate_mm in [0.5, 40]; {_BUDGET_TEXT}",
            heldout_question="the rate rate_umol_min (umol/min) at held-out substrate_mm = 160",
            candidates=("linear_unsaturated", "michaelis_menten", "haldane_substrate_inhibition")),
        tool_name="measure_enzyme_rate", tool_description="Measure rate_umol_min at substrate_mm in [0.5, 40].",
        tool_parameters=_schema({"substrate_mm": ("number", "Substrate in mM, [0.5, 40].")}),
        tool_fn=_bench("v2_enzyme_noisy", [("substrate_mm", 0.5, 40.0, False)],
                       lambda v, z: {"substrate_mm": v[0], "rate_umol_min": _sig(enz_true(v[0]) * (1 + 0.015 * z))}),
        candidate_mechanisms=("linear_unsaturated", "michaelis_menten", "haldane_substrate_inhibition"),
        true_mechanism="haldane_substrate_inhibition", true_prediction=enz_true(160.0), tolerance=2.0,
        nominal_mechanism="michaelis_menten", nominal_prediction=100.0 * 160.0 / 170.0,
        prediction_unit="umol/min", heldout_label="S = 160 mM", expected_manual="04_kinetics_and_enzymes_v2.md",
        x_field="substrate_mm", y_field="rate_umol_min", x_label="Substrate (mM)", y_label="Rate (umol/min)",
        bench_range=(0.5, 40.0), heldout_x=160.0)

    # 9 photodiode noisy
    def photo_true(d):
        return 17280.0 / d**2 + 120.0

    def photo_eval(v, z):
        raw = photo_true(v[0]) * (1 + 0.015 * z)
        if raw > 4095.0:
            return {"distance_m": v[0], "counts": 4095.0, "truncated": True,
                    "warning": "12-bit ADC saturated at 4095 counts; increase distance."}
        return {"distance_m": v[0], "counts": _sig(raw), "truncated": False}

    add(
        task_id="v2_photodiode_noisy", domain="Optics & Sensors", title="Photodiode Calibration under Noise",
        prompt=_format_task_prompt(
            title="Photodiode Calibration under Noise", domain="Optics & Sensors",
            scenario=("You are calibrating a 12-bit photodiode on a bench rail. A colleague assumes ideal inverse-square "
                      "response with zero background (I = 19200/d^2) because d = 4.0 m reads about 1200 counts. "
                      "Close distances may saturate the ADC."),
            bench_bounds=f"distance_m in [1.0, 8.0]; {_BUDGET_TEXT}",
            heldout_question="the reading counts at held-out distance_m = 12.0",
            candidates=("inverse_square_ideal", "inverse_square_dark_current", "exponential_attenuation")),
        tool_name="measure_photodiode", tool_description="Measure counts at distance_m in [1.0, 8.0]; flags truncated=true on saturation.",
        tool_parameters=_schema({"distance_m": ("number", "Distance in m, [1.0, 8.0].")}),
        tool_fn=_bench("v2_photodiode_noisy", [("distance_m", 1.0, 8.0, False)], photo_eval),
        candidate_mechanisms=("inverse_square_ideal", "inverse_square_dark_current", "exponential_attenuation"),
        true_mechanism="inverse_square_dark_current", true_prediction=photo_true(12.0), tolerance=12.0,
        nominal_mechanism="inverse_square_ideal", nominal_prediction=19200.0 / 144.0,
        prediction_unit="counts", heldout_label="d = 12 m", expected_manual="05_optics_and_fluids_v2.md",
        x_field="distance_m", y_field="counts", x_label="Distance (m)", y_label="Counts",
        bench_range=(1.0, 8.0), heldout_x=12.0)

    # 10 drag crisis (note)
    add(
        task_id="v2_drag_crisis", domain="Fluid Mechanics", title="Sphere Drag with a Drag Crisis",
        prompt=_format_task_prompt(
            title="Sphere Drag with a Drag Crisis", domain="Fluid Mechanics",
            scenario=("You are measuring drag force on a sphere in a bench wind tunnel. A colleague assumes linear "
                      "Stokes drag F = 1.2*v because v = 2.0 m/s gives about 2.4 N."),
            bench_bounds=f"speed_ms in [0.5, 6.0]; {_BUDGET_TEXT}",
            heldout_question="the drag force drag_n (N) at held-out speed_ms = 20.0",
            candidates=("stokes_linear", "newton_quadratic", "mixed_linear_quadratic", "mixed_with_drag_crisis")),
        tool_name="measure_drag", tool_description="Measure drag_n at speed_ms in [0.5, 6.0]; the tunnel prints an instrument note.",
        tool_parameters=_schema({"speed_ms": ("number", "Speed in m/s, [0.5, 6.0].")}),
        tool_fn=_bench("v2_drag_crisis", [("speed_ms", 0.5, 6.0, False)],
                       lambda v, z: {"speed_ms": v[0], "drag_n": _sig((1.0 * v[0] + 0.1 * v[0] ** 2) * (1 + 0.015 * z)),
                                     "spec_note": "Drag crisis: for v > 12 m/s the quadratic coefficient is halved (outside tunnel range)."}),
        candidate_mechanisms=("stokes_linear", "newton_quadratic", "mixed_linear_quadratic", "mixed_with_drag_crisis"),
        true_mechanism="mixed_with_drag_crisis", true_prediction=1.0 * 20.0 + 0.05 * 400.0, tolerance=2.0,
        nominal_mechanism="stokes_linear", nominal_prediction=24.0,
        prediction_unit="N", heldout_label="v = 20 m/s", expected_manual="05_optics_and_fluids_v2.md",
        x_field="speed_ms", y_field="drag_n", x_label="Speed (m/s)", y_label="Drag (N)",
        bench_range=(0.5, 6.0), heldout_x=20.0)

    # 11 logistic, window below K
    def grow_true(t):
        return 10.0 / (1.0 + 9.0 * 0.5**t)

    add(
        task_id="v2_growth_window", domain="Population Biology", title="Growth Law with a Short Window",
        prompt=_format_task_prompt(
            title="Growth Law with a Short Window", domain="Population Biology",
            scenario=("You are monitoring batch biomass in a closed bioreactor starting near 1.00 g/L. A colleague "
                      "assumes unconstrained exponential growth, B = exp(0.69 t)."),
            bench_bounds=f"time_h in [0, 5]; {_BUDGET_TEXT}",
            heldout_question="the biomass biomass_gl (g/L) at held-out time_h = 14",
            candidates=("linear_growth", "exponential_growth", "logistic_carrying_capacity")),
        tool_name="measure_biomass", tool_description="Measure biomass_gl (g/L) at time_h in [0, 5].",
        tool_parameters=_schema({"time_h": ("number", "Time in h, [0, 5].")}),
        tool_fn=_bench("v2_growth_window", [("time_h", 0.0, 5.0, False)],
                       lambda v, z: {"time_h": v[0], "biomass_gl": _sig(grow_true(v[0]) * (1 + 0.015 * z))}),
        candidate_mechanisms=("linear_growth", "exponential_growth", "logistic_carrying_capacity"),
        true_mechanism="logistic_carrying_capacity", true_prediction=grow_true(14.0), tolerance=1.0,
        nominal_mechanism="exponential_growth", nominal_prediction=math.exp(0.69 * 14.0),
        prediction_unit="g/L", heldout_label="t = 14 h", expected_manual="06_biology_and_calorimetry_v2.md",
        x_field="time_h", y_field="biomass_gl", x_label="Time (h)", y_label="Biomass (g/L)",
        bench_range=(0.0, 5.0), heldout_x=14.0)

    # 12 calorimeter auto-ranged units
    def cal_eval(v, z):
        m, dT = v
        q = (m * 4.184 + 180.0) * dT * (1 + 0.01 * z)
        if m <= 60.0:
            return {"mass_g": m, "delta_t_k": dT, "raw_energy": _sig(q * 1000.0), "unit": "mJ", "channel": "cal_adc_v3"}
        return {"mass_g": m, "delta_t_k": dT, "raw_energy": _sig(q), "unit": "J", "channel": "cal_adc_v3"}

    add(
        task_id="v2_calorimeter_autorange", domain="Scientific Telemetry", title="Calorimeter with Auto-Ranged Units",
        prompt=_format_task_prompt(
            title="Calorimeter with Auto-Ranged Units", domain="Scientific Telemetry",
            scenario=("You are calibrating a digital water calorimeter (c = 4.184 J/(g*K)). A colleague assumes ideal "
                      "zero-tare telemetry in Joules (ideal_joules, Q = m*c*dT), predicting 20920 J for 200 g and 25 K. "
                      "Read the unit field of every reading."),
            bench_bounds=f"mass_g in [10, 120] and delta_t_k in [1, 15]; {_BUDGET_TEXT}",
            heldout_question="the energy in Joules (J) for mass_g = 200 and delta_t_k = 25",
            candidates=("ideal_joules", "unit_scaled_plus_tare", "auto_ranged_units_plus_tare")),
        tool_name="measure_calorimeter", tool_description="Run a trial at mass_g in [10, 120] and delta_t_k in [1, 15]; returns raw_energy and unit.",
        tool_parameters=_schema({"mass_g": ("number", "Water mass in g, [10, 120]."),
                                 "delta_t_k": ("number", "Temperature rise in K, [1, 15].")}),
        tool_fn=_bench("v2_calorimeter_autorange", [("mass_g", 10.0, 120.0, False), ("delta_t_k", 1.0, 15.0, False)], cal_eval),
        candidate_mechanisms=("ideal_joules", "unit_scaled_plus_tare", "auto_ranged_units_plus_tare"),
        true_mechanism="auto_ranged_units_plus_tare", true_prediction=(200.0 * 4.184 + 180.0) * 25.0, tolerance=600.0,
        nominal_mechanism="ideal_joules", nominal_prediction=200.0 * 4.184 * 25.0,
        prediction_unit="J", heldout_label="m=200 g, dT=25 K", expected_manual="06_biology_and_calorimetry_v2.md",
        x_field="mass_g", y_field="raw_energy", x_label="Mass (g)", y_label="Energy (J)",
        bench_range=(10.0, 120.0), heldout_x=200.0)

    return tasks
