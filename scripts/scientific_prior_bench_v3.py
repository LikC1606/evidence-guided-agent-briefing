"""Suite v3: 24-task non-memorizable multi-doc, telemetry, and resumed-notebook benchmark.

Designed cleanly around four archetypes (6 tasks each, 8+ domains):
  1. Multi-doc regime switch + legacy distractor cautions (budget=5)
  2. Telemetry auto-ranging unit switches & ADC saturation traps (budget=5)
  3. Custom non-textbook parameterized laws requiring regression via python_calc (budget=5)
  4. Resumed cross-session lab handoffs with 3 prior operator logs (fresh budget=3)

All 3 arms share identical bench tools, identical ``python_calc`` calculator access,
and identical retrieved documents / prior logs.
"""

from __future__ import annotations

from dataclasses import dataclass
import hashlib
import json
import math
from typing import Any, Callable

from .scientific_prior_bench import ScientificTask, _format_task_prompt, _require_number


BENCH_BUDGET_FRESH = 5
BENCH_BUDGET_RESUMED = 3


def _unit_noise(task_id: str, key: str, occurrence: int) -> float:
    digest = hashlib.sha256(f"v3|{task_id}|{key}|{occurrence}".encode()).digest()
    return 2.0 * (int.from_bytes(digest[:8], "big") / 2.0**64) - 1.0


def _sig(value: float) -> float:
    return float(f"{value:.6g}")


def _make_bench(
    task_id: str,
    spec: list[tuple[str, float, float, bool]],
    evaluate: Callable[[list[float], float], dict[str, Any]],
    *,
    budget: int = BENCH_BUDGET_FRESH,
) -> Callable[[dict[str, Any]], dict[str, Any]]:
    state = {"used": 0, "seen": {}}

    def tool(args: dict[str, Any]) -> dict[str, Any]:
        vals: list[float] = []
        try:
            for name, lo, hi, is_int in spec:
                v = _require_number(args, name, integer=is_int)
                if not (lo <= v <= hi):
                    return {"error": f"{name}={v} is outside allowed bench window [{lo}, {hi}]."}
                vals.append(float(v))
        except ValueError as exc:
            return {"error": str(exc)}
        if state["used"] >= budget:
            return {"error": f"Bench budget exhausted: at most {budget} fresh bench measurements allowed."}
        key = json.dumps(vals)
        occ = state["seen"].get(key, 0)
        state["seen"][key] = occ + 1
        state["used"] += 1
        return evaluate(vals, _unit_noise(task_id, key, occ))

    return tool


def _schema(props: dict[str, tuple[str, str]]) -> dict[str, Any]:
    return {
        "type": "object",
        "properties": {k: {"type": t, "description": d} for k, (t, d) in props.items()},
        "required": list(props),
        "additionalProperties": False,
    }


@dataclass(frozen=True)
class TaskV3Bundle:
    task: ScientificTask
    prior_records: tuple[dict[str, Any], ...] = ()
    archetype: str = ""
    bench_budget: int = BENCH_BUDGET_FRESH


def build_tasks_v3_bundles() -> list[TaskV3Bundle]:
    bundles: list[TaskV3Bundle] = []

    def push(archetype: str, *, prior_records=(), budget=BENCH_BUDGET_FRESH, **kw):
        bundles.append(
            TaskV3Bundle(
                task=ScientificTask(**kw),
                prior_records=tuple(prior_records),
                archetype=archetype,
                bench_budget=budget,
            )
        )

    b5 = f"at most {BENCH_BUDGET_FRESH} bench measurements (+/-1.2% noise); use python_calc for fits and unit conversions"
    b3 = f"3 prior operator logs already recorded; at most {BENCH_BUDGET_RESUMED} fresh measurements allowed (+/-1.2% noise); use python_calc"

    # ==========================================================================
    # Archetype 1: Multi-Doc Regime Transitions & Legacy Batch Distractors (6)
    # ==========================================================================
    def cat_true(T: float) -> float:
        base = 24.0 + 0.38 * (T - 250.0)
        if T <= 380.0:
            return base
        peak = 24.0 + 0.38 * 130.0
        return max(5.0, peak - 0.012 * (T - 380.0) ** 2)

    push(
        "multi_doc_regime",
        task_id="v3_catalyst_sintering", domain="Chemical Catalysis",
        title="Reactor-4 Catalyst Sintering Turnover",
        prompt=_format_task_prompt(
            title="Reactor-4 Catalyst Sintering Turnover", domain="Chemical Catalysis",
            scenario=("You are optimizing a Batch-4 copper-silica catalyst in Reactor-4. A colleague expects linear yield "
                      "growth (monotonic_linear, Y = 24 + 0.38*(T-250)) reaching 96.2% at 440 C, since T=300 C gives ~43%."),
            bench_bounds=f"temp_c in [250, 420] C; {b5}",
            heldout_question="the percentage yield_pct at held-out temp_c = 440.0 C",
            candidates=("monotonic_linear", "michaelis_plateau", "sintering_turnover")),
        tool_name="run_reactor", tool_description="Run catalytic conversion at temp_c in [250, 420] C; returns yield_pct.",
        tool_parameters=_schema({"temp_c": ("number", "Reactor temperature C, [250, 420].")}),
        tool_fn=_make_bench("v3_catalyst_sintering", [("temp_c", 250, 420, False)],
                            lambda v, z: {"temp_c": v[0], "yield_pct": _sig(cat_true(v[0]) * (1 + 0.012 * z))}),
        candidate_mechanisms=("monotonic_linear", "michaelis_plateau", "sintering_turnover"),
        true_mechanism="sintering_turnover", true_prediction=cat_true(440.0), tolerance=4.0,
        nominal_mechanism="monotonic_linear", nominal_prediction=24.0 + 0.38 * 190.0,
        prediction_unit="%", heldout_label="T = 440 C", expected_manual="01_catalysis_and_materials.md",
        x_field="temp_c", y_field="yield_pct", x_label="Temp (C)", y_label="Yield (%)",
        bench_range=(250.0, 420.0), heldout_x=440.0)

    def bat_true(c: float) -> float:
        return 0.8 + 1.4 * c + (3.6 * (c - 2.2) ** 2 if c > 2.2 else 0.0)

    push(
        "multi_doc_regime",
        task_id="v3_battery_plating", domain="Electrochemistry",
        title="Fast-Charge Li-Plating Threshold Fade",
        prompt=_format_task_prompt(
            title="Fast-Charge Li-Plating Threshold Fade", domain="Electrochemistry",
            scenario=("You are measuring capacity fade per 100 cycles L(C) vs charge C-rate. Early screening at 1.0C (~2.2%) "
                      "and 1.5C (~2.9%) led a colleague to extrapolate purely linear SEI fade L = 0.8 + 1.4*C."),
            bench_bounds=f"c_rate in [0.5, 3.2]; {b5}",
            heldout_question="the capacity fade fade_pct (%) at held-out c_rate = 3.8",
            candidates=("sei_linear", "logarithmic_fade", "plating_threshold")),
        tool_name="cycle_cell", tool_description="Measure cell fade_pct per 100 cycles at c_rate in [0.5, 3.2].",
        tool_parameters=_schema({"c_rate": ("number", "Charge C-rate in [0.5, 3.2].")}),
        tool_fn=_make_bench("v3_battery_plating", [("c_rate", 0.5, 3.2, False)],
                            lambda v, z: {"c_rate": v[0], "fade_pct": _sig(bat_true(v[0]) * (1 + 0.012 * z))}),
        candidate_mechanisms=("sei_linear", "logarithmic_fade", "plating_threshold"),
        true_mechanism="plating_threshold", true_prediction=bat_true(3.8), tolerance=1.2,
        nominal_mechanism="sei_linear", nominal_prediction=0.8 + 1.4 * 3.8,
        prediction_unit="%", heldout_label="3.8C", expected_manual="02_electrochem_and_optics.md",
        x_field="c_rate", y_field="fade_pct", x_label="C-rate", y_label="Fade (%)",
        bench_range=(0.5, 3.2), heldout_x=3.8)

    def valve_true(q: float) -> float:
        return 2.4 * q if q <= 7.0 else 2.4 * 7.0 + 0.55 * (q - 7.0)

    push(
        "multi_doc_regime",
        task_id="v3_microfluidic_valve", domain="Microfluidics",
        title="Check-Valve Cracking Flow Resistance",
        prompt=_format_task_prompt(
            title="Check-Valve Cracking Flow Resistance", domain="Microfluidics",
            scenario=("You are testing pressure drop across a microfluidic channel with an inline relief valve. "
                      "Low-flow checks at 2.0 and 4.0 mL/min matched laminar_linear (DeltaP = 2.4*Q)."),
            bench_bounds=f"flow_ml_min in [1.0, 12.0] mL/min; {b5}",
            heldout_question="the pressure drop delta_p_kpa (kPa) at held-out flow_ml_min = 16.0",
            candidates=("laminar_linear", "turbulent_quadratic", "cracked_valve_piecewise")),
        tool_name="measure_pressure", tool_description="Measure delta_p_kpa at flow_ml_min in [1.0, 12.0].",
        tool_parameters=_schema({"flow_ml_min": ("number", "Flow rate in mL/min, [1.0, 12.0].")}),
        tool_fn=_make_bench("v3_microfluidic_valve", [("flow_ml_min", 1.0, 12.0, False)],
                            lambda v, z: {"flow_ml_min": v[0], "delta_p_kpa": _sig(valve_true(v[0]) * (1 + 0.012 * z))}),
        candidate_mechanisms=("laminar_linear", "turbulent_quadratic", "cracked_valve_piecewise"),
        true_mechanism="cracked_valve_piecewise", true_prediction=valve_true(16.0), tolerance=1.5,
        nominal_mechanism="laminar_linear", nominal_prediction=2.4 * 16.0,
        prediction_unit="kPa", heldout_label="Q = 16 mL/min", expected_manual="03_fluids_and_thermal.md",
        x_field="flow_ml_min", y_field="delta_p_kpa", x_label="Flow (mL/min)", y_label="Pressure Drop (kPa)",
        bench_range=(1.0, 12.0), heldout_x=16.0)

    def denat_true(T: float) -> float:
        return (12.0 + 1.85 * T) / (1.0 + math.exp((T - 50.0) / 3.2))

    push(
        "multi_doc_regime",
        task_id="v3_enzyme_thermal_denature", domain="Biochemistry",
        title="Enzyme Thermal Denaturation Turnover",
        prompt=_format_task_prompt(
            title="Enzyme Thermal Denaturation Turnover", domain="Biochemistry",
            scenario=("You are assaying enzyme specific activity vs temperature T. Below 38 C activity increases briskly "
                      "(~67 U/mg at 30 C, ~82 at 38 C), leading a colleague to expect linear or Arrhenius rise up to 62 C."),
            bench_bounds=f"temp_c in [20, 56] C; {b5}",
            heldout_question="the enzyme activity activity_u at held-out temp_c = 62.0 C",
            candidates=("linear_activation", "arrhenius_monotonic", "thermal_denaturation_turnover")),
        tool_name="assay_temp", tool_description="Measure enzyme activity_u at temp_c in [20, 56] C.",
        tool_parameters=_schema({"temp_c": ("number", "Temperature C, [20, 56].")}),
        tool_fn=_make_bench("v3_enzyme_thermal_denature", [("temp_c", 20, 56, False)],
                            lambda v, z: {"temp_c": v[0], "activity_u": _sig(denat_true(v[0]) * (1 + 0.012 * z))}),
        candidate_mechanisms=("linear_activation", "arrhenius_monotonic", "thermal_denaturation_turnover"),
        true_mechanism="thermal_denaturation_turnover", true_prediction=denat_true(62.0), tolerance=1.2,
        nominal_mechanism="linear_activation", nominal_prediction=12.0 + 1.85 * 62.0,
        prediction_unit="U/mg", heldout_label="T = 62 C", expected_manual="04_bioreactor_and_enzymes.md",
        x_field="temp_c", y_field="activity_u", x_label="Temp (C)", y_label="Activity (U/mg)",
        bench_range=(20.0, 56.0), heldout_x=62.0)

    def semi_true(T: float) -> float:
        return 3.2 + 0.015 * (T - 200.0) + (0.018 * (T - 330.0) ** 2 if T > 330.0 else 0.0)

    push(
        "multi_doc_regime",
        task_id="v3_doped_semiconductor", domain="Materials Physics",
        title="Doped Semiconductor Intrinsic Carrier Upturn",
        prompt=_format_task_prompt(
            title="Doped Semiconductor Intrinsic Carrier Upturn", domain="Materials Physics",
            scenario=("You are measuring wafer electrical conductivity sigma(T). Measurements at 220 K (~3.5 S/cm) and "
                      "280 K (~4.4 S/cm) matched extrinsic_linear (3.2 + 0.015*(T-200))."),
            bench_bounds=f"temp_k in [200, 390] K; {b5}",
            heldout_question="the conductivity cond_s_cm (S/cm) at held-out temp_k = 440.0 K",
            candidates=("extrinsic_linear", "phonon_scattering_decay", "intrinsic_carrier_upturn")),
        tool_name="measure_cond", tool_description="Measure wafer cond_s_cm at temp_k in [200, 390] K.",
        tool_parameters=_schema({"temp_k": ("number", "Temperature K, [200, 390].")}),
        tool_fn=_make_bench("v3_doped_semiconductor", [("temp_k", 200, 390, False)],
                            lambda v, z: {"temp_k": v[0], "cond_s_cm": _sig(semi_true(v[0]) * (1 + 0.012 * z))}),
        candidate_mechanisms=("extrinsic_linear", "phonon_scattering_decay", "intrinsic_carrier_upturn"),
        true_mechanism="intrinsic_carrier_upturn", true_prediction=semi_true(440.0), tolerance=12.0,
        nominal_mechanism="extrinsic_linear", nominal_prediction=3.2 + 0.015 * 240.0,
        prediction_unit="S/cm", heldout_label="T = 440 K", expected_manual="01_catalysis_and_materials.md",
        x_field="temp_k", y_field="cond_s_cm", x_label="Temp (K)", y_label="Conductivity (S/cm)",
        bench_range=(200.0, 390.0), heldout_x=440.0)

    def crab_true(g: float) -> float:
        return 0.12 * g if g <= 8.5 else 0.12 * 8.5 + 1.38 * (g - 8.5)

    push(
        "multi_doc_regime",
        task_id="v3_bioreactor_crabtree", domain="Bioprocess Engineering",
        title="Yeast Crabtree Overflow Threshold",
        prompt=_format_task_prompt(
            title="Yeast Crabtree Overflow Threshold", domain="Bioprocess Engineering",
            scenario=("You are measuring ethanol production rate in Reactor-B vs glucose feed G. Shake-flask tests at "
                      "2 and 5 g/L gave slow proportional output (~0.24 and ~0.60), matching respiratory_proportional (0.12*G)."),
            bench_bounds=f"glucose_gl in [1.0, 18.0] g/L; {b5}",
            heldout_question="the ethanol rate ethanol_rate (g/L/h) at held-out glucose_gl = 24.0 g/L",
            candidates=("respiratory_proportional", "substrate_saturation", "crabtree_threshold_overflow")),
        tool_name="measure_ethanol", tool_description="Measure ethanol_rate at glucose_gl in [1.0, 18.0] g/L.",
        tool_parameters=_schema({"glucose_gl": ("number", "Glucose feed g/L, [1.0, 18.0].")}),
        tool_fn=_make_bench("v3_bioreactor_crabtree", [("glucose_gl", 1.0, 18.0, False)],
                            lambda v, z: {"glucose_gl": v[0], "ethanol_rate": _sig(crab_true(v[0]) * (1 + 0.012 * z))}),
        candidate_mechanisms=("respiratory_proportional", "substrate_saturation", "crabtree_threshold_overflow"),
        true_mechanism="crabtree_threshold_overflow", true_prediction=crab_true(24.0), tolerance=1.5,
        nominal_mechanism="respiratory_proportional", nominal_prediction=0.12 * 24.0,
        prediction_unit="g/L/h", heldout_label="G = 24 g/L", expected_manual="04_bioreactor_and_enzymes.md",
        x_field="glucose_gl", y_field="ethanol_rate", x_label="Glucose (g/L)", y_label="Ethanol Rate",
        bench_range=(1.0, 18.0), heldout_x=24.0)

    # ==========================================================================
    # Archetype 2: Telemetry Unit Auto-Ranging & Saturation Traps (6)
    # ==========================================================================
    def mfc_eval(v, z):
        q = (140.0 * v[0] + 35.0) * (1 + 0.012 * z)
        if q <= 300.0:
            return {"setpoint_v": v[0], "flow": _sig(q), "unit": "sccm"}
        return {"setpoint_v": v[0], "flow": _sig(q / 1000.0), "unit": "slpm"}

    push(
        "telemetry_unit_saturation",
        task_id="v3_mfc_autorange", domain="Process Telemetry",
        title="Mass Flow Controller Auto-Range Calibration",
        prompt=_format_task_prompt(
            title="Mass Flow Controller Auto-Range Calibration", domain="Process Telemetry",
            scenario=("You are calibrating a digital mass flow controller. A colleague read setpoint_v = 1.0 V (175 sccm) "
                      "and assumed proportional zero-offset sccm scaling (flow = 175 * V). Check telemetry fields carefully."),
            bench_bounds=f"setpoint_v in [0.5, 5.0] V; {b5}",
            heldout_question="the true mass flow in sccm (standard cm3/min, NOT slpm) at held-out setpoint_v = 7.0 V",
            candidates=("sccm_zero_intercept", "tare_offset_sccm_only", "autorange_sccm_slpm_tare")),
        tool_name="cal_flow", tool_description="Measure flow at setpoint_v in [0.5, 5.0] V; returns flow and unit.",
        tool_parameters=_schema({"setpoint_v": ("number", "Voltage setpoint in [0.5, 5.0] V.")}),
        tool_fn=_make_bench("v3_mfc_autorange", [("setpoint_v", 0.5, 5.0, False)], mfc_eval),
        candidate_mechanisms=("sccm_zero_intercept", "tare_offset_sccm_only", "autorange_sccm_slpm_tare"),
        true_mechanism="autorange_sccm_slpm_tare", true_prediction=140.0 * 7.0 + 35.0, tolerance=30.0,
        nominal_mechanism="sccm_zero_intercept", nominal_prediction=175.0 * 7.0,
        prediction_unit="sccm", heldout_label="V = 7.0 V", expected_manual="05_telemetry_autoranging.md",
        x_field="setpoint_v", y_field="flow", x_label="Setpoint (V)", y_label="Flow (sccm)",
        bench_range=(0.5, 5.0), heldout_x=7.0)

    def imp_eval(v, z):
        z_ohm = (420.0 + 28.5 * v[0]) * (1 + 0.012 * z)
        if z_ohm < 1000.0:
            return {"freq_khz": v[0], "impedance": _sig(z_ohm), "unit": "Ohm"}
        return {"freq_khz": v[0], "impedance": _sig(z_ohm / 1000.0), "unit": "kOhm"}

    push(
        "telemetry_unit_saturation",
        task_id="v3_impedance_autorange", domain="Electrical Metrology",
        title="Auto-Ranging Impedance Bridge Calibration",
        prompt=_format_task_prompt(
            title="Auto-Ranging Impedance Bridge Calibration", domain="Electrical Metrology",
            scenario=("You are calibrating an LCR impedance bridge vs frequency f in kHz. At f=10 kHz the reading is ~705 Ohm, "
                      "which a colleague modeled as single_unit_ohm (70.5*f). Inspect units closely across the range."),
            bench_bounds=f"freq_khz in [1.0, 100.0] kHz; {b5}",
            heldout_question="the impedance in Ohm (NOT kOhm) at held-out freq_khz = 150.0 kHz",
            candidates=("constant_resistor", "single_unit_ohm", "autorange_ohm_kohm")),
        tool_name="measure_z", tool_description="Measure impedance at freq_khz in [1.0, 100.0]; returns impedance and unit.",
        tool_parameters=_schema({"freq_khz": ("number", "Frequency kHz, [1.0, 100.0].")}),
        tool_fn=_make_bench("v3_impedance_autorange", [("freq_khz", 1.0, 100.0, False)], imp_eval),
        candidate_mechanisms=("constant_resistor", "single_unit_ohm", "autorange_ohm_kohm"),
        true_mechanism="autorange_ohm_kohm", true_prediction=420.0 + 28.5 * 150.0, tolerance=140.0,
        nominal_mechanism="single_unit_ohm", nominal_prediction=70.5 * 150.0,
        prediction_unit="Ohm", heldout_label="f = 150 kHz", expected_manual="05_telemetry_autoranging.md",
        x_field="freq_khz", y_field="impedance", x_label="Freq (kHz)", y_label="Impedance (Ohm)",
        bench_range=(1.0, 100.0), heldout_x=150.0)

    def vac_eval(v, z):
        p_pa = (24.0 + 360.0 / (v[0] ** 2)) * (1 + 0.012 * z)
        if p_pa < 133.0:
            return {"valve_turns": v[0], "pressure": _sig(p_pa), "unit": "Pa"}
        return {"valve_turns": v[0], "pressure": _sig(p_pa / 133.322), "unit": "Torr"}

    push(
        "telemetry_unit_saturation",
        task_id="v3_vacuum_pirani", domain="Vacuum Physics",
        title="Vacuum Pirani Gauge Dual-Unit Baseline",
        prompt=_format_task_prompt(
            title="Vacuum Pirani Gauge Dual-Unit Baseline", domain="Vacuum Physics",
            scenario=("You are calibrating chamber pressure vs needle-valve turns u. A colleague tested u=2.0 turns (~114 Pa) "
                      "and assumed inverse_square_pa_only with zero baseline P = 456 / u^2."),
            bench_bounds=f"valve_turns in [1.0, 8.0]; {b5}",
            heldout_question="the true chamber pressure in Pa (NOT Torr) at held-out valve_turns = 12.0",
            candidates=("inverse_square_pa_only", "linear_decay_pa", "autorange_torr_pa_baseline")),
        tool_name="measure_vacuum", tool_description="Measure pressure at valve_turns in [1.0, 8.0]; returns pressure and unit.",
        tool_parameters=_schema({"valve_turns": ("number", "Valve turns in [1.0, 8.0].")}),
        tool_fn=_make_bench("v3_vacuum_pirani", [("valve_turns", 1.0, 8.0, False)], vac_eval),
        candidate_mechanisms=("inverse_square_pa_only", "linear_decay_pa", "autorange_torr_pa_baseline"),
        true_mechanism="autorange_torr_pa_baseline", true_prediction=24.0 + 360.0 / 144.0, tolerance=1.5,
        nominal_mechanism="inverse_square_pa_only", nominal_prediction=456.0 / 144.0,
        prediction_unit="Pa", heldout_label="u = 12 turns", expected_manual="05_telemetry_autoranging.md",
        x_field="valve_turns", y_field="pressure", x_label="Valve Turns", y_label="Pressure (Pa)",
        bench_range=(1.0, 8.0), heldout_x=12.0)

    def spec_eval(v, z):
        raw = (18.4 * v[0] + 95.0) * (1 + 0.012 * z)
        if raw > 1600.0:
            return {"current_ma": v[0], "flux": 1600.0, "truncated": True, "warning": "Spectrometer ADC saturated at 1600."}
        return {"current_ma": v[0], "flux": _sig(raw), "truncated": False}

    push(
        "telemetry_unit_saturation",
        task_id="v3_spectrometer_adc", domain="Optical Spectroscopy",
        title="Spectrometer ADC Clipping and Stray-Light Floor",
        prompt=_format_task_prompt(
            title="Spectrometer ADC Clipping and Stray-Light Floor", domain="Optical Spectroscopy",
            scenario=("You are calibrating LED optical emission flux vs drive current I. A colleague saw flux=831 at I=40 mA "
                      "and assumed zero_dark_linear (F = 20.775 * I). High currents may saturate the ADC."),
            bench_bounds=f"current_ma in [5.0, 120.0] mA; {b5}",
            heldout_question="the true pre-saturation optical flux at held-out current_ma = 150.0 mA",
            candidates=("zero_dark_linear", "exponential_emission", "adc_saturated_dark_offset")),
        tool_name="measure_flux", tool_description="Measure flux at current_ma in [5.0, 120.0]; flags truncated=true if clipped.",
        tool_parameters=_schema({"current_ma": ("number", "LED current mA, [5.0, 120.0].")}),
        tool_fn=_make_bench("v3_spectrometer_adc", [("current_ma", 5.0, 120.0, False)], spec_eval),
        candidate_mechanisms=("zero_dark_linear", "exponential_emission", "adc_saturated_dark_offset"),
        true_mechanism="adc_saturated_dark_offset", true_prediction=18.4 * 150.0 + 95.0, tolerance=80.0,
        nominal_mechanism="zero_dark_linear", nominal_prediction=20.775 * 150.0,
        prediction_unit="counts", heldout_label="I = 150 mA", expected_manual="06_detectors_and_calorimetry.md",
        x_field="current_ma", y_field="flux", x_label="Current (mA)", y_label="Flux (counts)",
        bench_range=(5.0, 120.0), heldout_x=150.0)

    def hplc_eval(v, z):
        raw = (410.0 * v[0] + 65.0) * (1 + 0.012 * z)
        if raw > 3800.0:
            return {"vol_ul": v[0], "area": 3800.0, "truncated": True, "warning": "Detector saturated at ceiling 3800."}
        return {"vol_ul": v[0], "area": _sig(raw), "truncated": False}

    push(
        "telemetry_unit_saturation",
        task_id="v3_hplc_detector", domain="Analytical Chemistry",
        title="HPLC Peak Area Saturation and Solvent Blank",
        prompt=_format_task_prompt(
            title="HPLC Peak Area Saturation and Solvent Blank", domain="Analytical Chemistry",
            scenario=("You are calibrating an HPLC UV detector peak area vs injection volume. At 12 uL the detector reads 3800 "
                      "and a colleague assumed Langmuir saturation ceiling (~3800 at 20 uL)."),
            bench_bounds=f"vol_ul in [1.0, 15.0] uL; {b5}",
            heldout_question="the true pre-saturation diluted-equivalent peak area at vol_ul = 20.0 uL",
            candidates=("langmuir_saturation", "zero_intercept_linear", "clipped_linear_with_blank")),
        tool_name="inject_sample", tool_description="Inject vol_ul in [1.0, 15.0] uL; returns peak area and truncated flag.",
        tool_parameters=_schema({"vol_ul": ("number", "Injection volume uL, [1.0, 15.0].")}),
        tool_fn=_make_bench("v3_hplc_detector", [("vol_ul", 1.0, 15.0, False)], hplc_eval),
        candidate_mechanisms=("langmuir_saturation", "zero_intercept_linear", "clipped_linear_with_blank"),
        true_mechanism="clipped_linear_with_blank", true_prediction=410.0 * 20.0 + 65.0, tolerance=250.0,
        nominal_mechanism="langmuir_saturation", nominal_prediction=3800.0,
        prediction_unit="mAU*s", heldout_label="V = 20 uL", expected_manual="06_detectors_and_calorimetry.md",
        x_field="vol_ul", y_field="area", x_label="Volume (uL)", y_label="Area",
        bench_range=(1.0, 15.0), heldout_x=20.0)

    def rot_eval(v, z):
        rpm = (62.0 * v[0] - 340.0) * (1 + 0.012 * z)
        if rpm <= 2500.0:
            return {"duty_pct": v[0], "speed": _sig(rpm), "unit": "rpm"}
        return {"duty_pct": v[0], "speed": _sig(rpm / 1000.0), "unit": "krpm"}

    push(
        "telemetry_unit_saturation",
        task_id="v3_centrifuge_tachometer", domain="Mechanical Control",
        title="Centrifuge Rotor Deadband and kRPM Switch",
        prompt=_format_task_prompt(
            title="Centrifuge Rotor Deadband and kRPM Switch", domain="Mechanical Control",
            scenario=("You are calibrating centrifuge rotor speed vs PWM duty cycle d (%). A colleague checked d=20% (~900 rpm) "
                      "and assumed proportional speed omega = 45*d."),
            bench_bounds=f"duty_pct in [15.0, 80.0] %; {b5}",
            heldout_question="the rotor speed in rpm (NOT krpm) at held-out duty_pct = 95.0 %",
            candidates=("proportional_rpm", "single_unit_rpm_offset", "autorange_rpm_krpm_deadband")),
        tool_name="measure_rotor", tool_description="Measure speed at duty_pct in [15.0, 80.0]; returns speed and unit.",
        tool_parameters=_schema({"duty_pct": ("number", "PWM duty percentage, [15.0, 80.0].")}),
        tool_fn=_make_bench("v3_centrifuge_tachometer", [("duty_pct", 15.0, 80.0, False)], rot_eval),
        candidate_mechanisms=("proportional_rpm", "single_unit_rpm_offset", "autorange_rpm_krpm_deadband"),
        true_mechanism="autorange_rpm_krpm_deadband", true_prediction=62.0 * 95.0 - 340.0, tolerance=180.0,
        nominal_mechanism="proportional_rpm", nominal_prediction=45.0 * 95.0,
        prediction_unit="rpm", heldout_label="d = 95%", expected_manual="05_telemetry_autoranging.md",
        x_field="duty_pct", y_field="speed", x_label="Duty (%)", y_label="Speed (rpm)",
        bench_range=(15.0, 80.0), heldout_x=95.0)

    # ==========================================================================
    # Archetype 3: Custom Non-Textbook Laws Requiring Regression (6)
    # ==========================================================================
    def dual_true(t: float) -> float:
        return 0.273 + 0.727 * math.exp(-0.415 * t)

    push(
        "custom_non_textbook_fit",
        task_id="v3_dual_decay_asymptote", domain="Physical Chemistry",
        title="Non-Zero Equilibrium Asymptote Decay",
        prompt=_format_task_prompt(
            title="Non-Zero Equilibrium Asymptote Decay", domain="Physical Chemistry",
            scenario=("Signal y(t) decays from 1.00. A colleague assumed single_exp decay to zero (exp(-0.32*t)) "
                      "matching y(1) ~ 0.726. Determine the law and true equilibrium asymptote."),
            bench_bounds=f"time_s in [0.0, 7.0] s; {b5}",
            heldout_question="the signal value y at held-out time_s = 22.0 s",
            candidates=("single_exp", "hyperbolic_decay", "dual_asymptote_decay")),
        tool_name="sample_signal", tool_description="Sample y at time_s in [0.0, 7.0] s.",
        tool_parameters=_schema({"time_s": ("number", "Time in s, [0.0, 7.0].")}),
        tool_fn=_make_bench("v3_dual_decay_asymptote", [("time_s", 0.0, 7.0, False)],
                            lambda v, z: {"time_s": v[0], "y": _sig(dual_true(v[0]) * (1 + 0.012 * z))}),
        candidate_mechanisms=("single_exp", "hyperbolic_decay", "dual_asymptote_decay"),
        true_mechanism="dual_asymptote_decay", true_prediction=dual_true(22.0), tolerance=0.025,
        nominal_mechanism="single_exp", nominal_prediction=math.exp(-0.32 * 22.0),
        prediction_unit="signal", heldout_label="t = 22 s", expected_manual="07_kinetics_and_quenching.md",
        x_field="time_s", y_field="y", x_label="Time (s)", y_label="Signal y",
        bench_range=(0.0, 7.0), heldout_x=22.0)

    def orif_true(p: float) -> float:
        return 1.65 * math.sqrt(p) + 0.18 * p

    push(
        "custom_non_textbook_fit",
        task_id="v3_broken_power_law", domain="Fluid Mechanics",
        title="Variable Orifice Mixed Square-Root Flow",
        prompt=_format_task_prompt(
            title="Variable Orifice Mixed Square-Root Flow", domain="Fluid Mechanics",
            scenario=("You are calibrating flow q(p) vs pressure p across a variable orifice. At p=4 bar, q~4.02, "
                      "so a colleague assumed pure_sqrt (q = 2.01 * sqrt(p))."),
            bench_bounds=f"pressure_bar in [1.0, 36.0] bar; {b5}",
            heldout_question="the flow flow_lpm at held-out pressure_bar = 64.0 bar",
            candidates=("pure_sqrt", "pure_linear", "mixed_sqrt_linear")),
        tool_name="measure_orifice", tool_description="Measure flow_lpm at pressure_bar in [1.0, 36.0].",
        tool_parameters=_schema({"pressure_bar": ("number", "Pressure in bar, [1.0, 36.0].")}),
        tool_fn=_make_bench("v3_broken_power_law", [("pressure_bar", 1.0, 36.0, False)],
                            lambda v, z: {"pressure_bar": v[0], "flow_lpm": _sig(orif_true(v[0]) * (1 + 0.012 * z))}),
        candidate_mechanisms=("pure_sqrt", "pure_linear", "mixed_sqrt_linear"),
        true_mechanism="mixed_sqrt_linear", true_prediction=orif_true(64.0), tolerance=1.1,
        nominal_mechanism="pure_sqrt", nominal_prediction=2.01 * 8.0,
        prediction_unit="L/min", heldout_label="p = 64 bar", expected_manual="03_fluids_and_thermal.md",
        x_field="pressure_bar", y_field="flow_lpm", x_label="Pressure (bar)", y_label="Flow (L/min)",
        bench_range=(1.0, 36.0), heldout_x=64.0)

    def inhib_true(d: float) -> float:
        return 18.5 + 142.0 / (1.0 + d / 4.2)

    push(
        "custom_non_textbook_fit",
        task_id="v3_shifted_hyperbola", domain="Pharmacology",
        title="Incomplete Inhibitor Residual Baseline",
        prompt=_format_task_prompt(
            title="Incomplete Inhibitor Residual Baseline", domain="Pharmacology",
            scenario=("You are measuring pathway response R(d) vs inhibitor dose d. At d=0, R~160.5; at d=3, R~101.3. "
                      "A colleague assumed complete zero-baseline suppression R = 160.5 / (1 + d/5.14)."),
            bench_bounds=f"dose_um in [0.0, 24.0] uM; {b5}",
            heldout_question="the pathway response response_pct at held-out dose_um = 60.0 uM",
            candidates=("zero_baseline_hill", "linear_suppression", "nonzero_residual_inhibition")),
        tool_name="dose_assay", tool_description="Measure response_pct at dose_um in [0.0, 24.0] uM.",
        tool_parameters=_schema({"dose_um": ("number", "Dose uM, [0.0, 24.0].")}),
        tool_fn=_make_bench("v3_shifted_hyperbola", [("dose_um", 0.0, 24.0, False)],
                            lambda v, z: {"dose_um": v[0], "response_pct": _sig(inhib_true(v[0]) * (1 + 0.012 * z))}),
        candidate_mechanisms=("zero_baseline_hill", "linear_suppression", "nonzero_residual_inhibition"),
        true_mechanism="nonzero_residual_inhibition", true_prediction=inhib_true(60.0), tolerance=2.2,
        nominal_mechanism="zero_baseline_hill", nominal_prediction=160.5 / (1.0 + 60.0 / 5.14),
        prediction_unit="%", heldout_label="d = 60 uM", expected_manual="07_kinetics_and_quenching.md",
        x_field="dose_um", y_field="response_pct", x_label="Dose (uM)", y_label="Response (%)",
        bench_range=(0.0, 24.0), heldout_x=60.0)

    def logd_true(h: float) -> float:
        return 1.15 + 0.84 * math.log(1.0 + 0.65 * h)

    push(
        "custom_non_textbook_fit",
        task_id="v3_logarithmic_drift", domain="Electrochemical Sensors",
        title="Long-Horizon Logarithmic Electrode Drift",
        prompt=_format_task_prompt(
            title="Long-Horizon Logarithmic Electrode Drift", domain="Electrochemical Sensors",
            scenario=("Electrode baseline V(h) drifts over time h. Between h=0 (1.15 V) and h=2 (~1.85 V), "
                      "a colleague assumed linear_drift (1.15 + 0.35 * h)."),
            bench_bounds=f"hours in [0.0, 32.0] h; {b5}",
            heldout_question="the baseline voltage volts at held-out hours = 120.0 h",
            candidates=("linear_drift", "saturating_exponential", "logarithmic_drift")),
        tool_name="read_drift", tool_description="Measure electrode volts at hours in [0.0, 32.0].",
        tool_parameters=_schema({"hours": ("number", "Elapsed time in hours, [0.0, 32.0].")}),
        tool_fn=_make_bench("v3_logarithmic_drift", [("hours", 0.0, 32.0, False)],
                            lambda v, z: {"hours": v[0], "volts": _sig(logd_true(v[0]) * (1 + 0.012 * z))}),
        candidate_mechanisms=("linear_drift", "saturating_exponential", "logarithmic_drift"),
        true_mechanism="logarithmic_drift", true_prediction=logd_true(120.0), tolerance=0.25,
        nominal_mechanism="linear_drift", nominal_prediction=1.15 + 0.35 * 120.0,
        prediction_unit="V", heldout_label="h = 120 h", expected_manual="08_drift_and_circuits.md",
        x_field="hours", y_field="volts", x_label="Hours", y_label="Baseline (V)",
        bench_range=(0.0, 32.0), heldout_x=120.0)

    def rth_true(v: float) -> float:
        return 0.42 + 4.8 / v

    push(
        "custom_non_textbook_fit",
        task_id="v3_reciprocal_thermal", domain="Thermal Engineering",
        title="Heatsink Thermal Resistance Floor",
        prompt=_format_task_prompt(
            title="Heatsink Thermal Resistance Floor", domain="Thermal Engineering",
            scenario=("You are measuring thermal resistance Rth(v) vs fan speed v. At v=2 m/s, Rth~2.82 K/W, "
                      "leading a colleague to assume zero_floor_inverse (Rth = 5.64 / v)."),
            bench_bounds=f"speed_ms in [1.0, 10.0] m/s; {b5}",
            heldout_question="the thermal resistance rth_kw (K/W) at held-out speed_ms = 25.0 m/s",
            candidates=("zero_floor_inverse", "linear_decay", "conduction_floor_inverse")),
        tool_name="measure_rth", tool_description="Measure rth_kw at fan speed_ms in [1.0, 10.0] m/s.",
        tool_parameters=_schema({"speed_ms": ("number", "Air speed m/s, [1.0, 10.0].")}),
        tool_fn=_make_bench("v3_reciprocal_thermal", [("speed_ms", 1.0, 10.0, False)],
                            lambda v, z: {"speed_ms": v[0], "rth_kw": _sig(rth_true(v[0]) * (1 + 0.012 * z))}),
        candidate_mechanisms=("zero_floor_inverse", "linear_decay", "conduction_floor_inverse"),
        true_mechanism="conduction_floor_inverse", true_prediction=rth_true(25.0), tolerance=0.045,
        nominal_mechanism="zero_floor_inverse", nominal_prediction=5.64 / 25.0,
        prediction_unit="K/W", heldout_label="v = 25 m/s", expected_manual="03_fluids_and_thermal.md",
        x_field="speed_ms", y_field="rth_kw", x_label="Air Speed (m/s)", y_label="Rth (K/W)",
        bench_range=(1.0, 10.0), heldout_x=25.0)

    def sv_true(q: float) -> float:
        return 1000.0 / (1.0 + 0.47 * q + 0.042 * q * q)

    push(
        "custom_non_textbook_fit",
        task_id="v3_bimolecular_quench", domain="Photophysics",
        title="Combined Static and Dynamic Stern-Volmer Quenching",
        prompt=_format_task_prompt(
            title="Combined Static and Dynamic Stern-Volmer Quenching", domain="Photophysics",
            scenario=("Unquenched fluorescence I(0) = 1000. At quencher concentration Q = 1 mM, I(1) ~ 661, "
                      "so a colleague assumed linear pure_dynamic_sv: I(Q) = 1000 / (1 + 0.512 * Q)."),
            bench_bounds=f"quencher_mm in [0.0, 12.0] mM; {b5}",
            heldout_question="the fluorescence intensity intensity at held-out quencher_mm = 18.0 mM",
            candidates=("pure_dynamic_sv", "unquenched_constant", "combined_static_dynamic_sv")),
        tool_name="measure_fluor", tool_description="Measure fluorescence intensity at quencher_mm in [0.0, 12.0] mM.",
        tool_parameters=_schema({"quencher_mm": ("number", "Quencher mM, [0.0, 12.0].")}),
        tool_fn=_make_bench("v3_bimolecular_quench", [("quencher_mm", 0.0, 12.0, False)],
                            lambda v, z: {"quencher_mm": v[0], "intensity": _sig(sv_true(v[0]) * (1 + 0.012 * z))}),
        candidate_mechanisms=("pure_dynamic_sv", "unquenched_constant", "combined_static_dynamic_sv"),
        true_mechanism="combined_static_dynamic_sv", true_prediction=sv_true(18.0), tolerance=4.0,
        nominal_mechanism="pure_dynamic_sv", nominal_prediction=1000.0 / (1.0 + 0.512 * 18.0),
        prediction_unit="counts", heldout_label="Q = 18 mM", expected_manual="07_kinetics_and_quenching.md",
        x_field="quencher_mm", y_field="intensity", x_label="Quencher (mM)", y_label="Intensity",
        bench_range=(0.0, 12.0), heldout_x=18.0)

    # ==========================================================================
    # Archetype 4: Resumed Cross-Session Lab Handoffs (6 tasks, 3 prior logs)
    # ==========================================================================
    def r1_eval(v, z):
        raw = (14800.0 / (v[0] ** 2) + 165.0) * (1 + 0.012 * z)
        if raw > 4095.0:
            return {"distance_m": v[0], "counts": 4095.0, "truncated": True, "warning": "12-bit ADC clipped at 4095."}
        return {"distance_m": v[0], "counts": _sig(raw), "truncated": False}

    push(
        "resumed_handoff_notebook",
        budget=BENCH_BUDGET_RESUMED,
        prior_records=[
            {"tool": "measure_photodiode", "arguments": {"distance_m": 1.2}, "ok": True,
             "result": {"distance_m": 1.2, "counts": 4095.0, "truncated": True, "warning": "12-bit ADC clipped at 4095."}},
            {"tool": "measure_photodiode", "arguments": {"distance_m": 3.0}, "ok": True,
             "result": {"distance_m": 3.0, "counts": _sig((14800.0 / 9.0 + 165.0) * (1 + 0.012 * _unit_noise("v3_resume_optical_clip", "prior3", 0))), "truncated": False}},
            {"tool": "measure_photodiode", "arguments": {"distance_m": 0.2}, "ok": True,
             "result": {"error": "distance_m=0.2 is outside allowed bench window [0.5, 8.0]."}},
        ],
        task_id="v3_resume_optical_clip", domain="Optics Handoff",
        title="Resumed Photodiode Rail with Clipped Prior",
        prompt=_format_task_prompt(
            title="Resumed Photodiode Rail with Clipped Prior", domain="Optics Handoff",
            scenario=("Resuming an interrupted optical calibration. The previous operator assumed inverse_square_ideal "
                      "(16280/d^2) and left 3 prior logs (including clipped/out-of-range attempts). Use your remaining budget wisely."),
            bench_bounds=f"distance_m in [0.5, 8.0] m; {b3}",
            heldout_question="the photodiode counts at held-out distance_m = 12.0 m",
            candidates=("inverse_square_ideal", "exp_attenuation", "inverse_square_dark_floor")),
        tool_name="measure_photodiode", tool_description="Measure counts at distance_m in [0.5, 8.0] m.",
        tool_parameters=_schema({"distance_m": ("number", "Distance m, [0.5, 8.0].")}),
        tool_fn=_make_bench("v3_resume_optical_clip", [("distance_m", 0.5, 8.0, False)], r1_eval, budget=BENCH_BUDGET_RESUMED),
        candidate_mechanisms=("inverse_square_ideal", "exp_attenuation", "inverse_square_dark_floor"),
        true_mechanism="inverse_square_dark_floor", true_prediction=14800.0 / 144.0 + 165.0, tolerance=14.0,
        nominal_mechanism="inverse_square_ideal", nominal_prediction=16280.0 / 144.0,
        prediction_unit="counts", heldout_label="d = 12 m", expected_manual="02_electrochem_and_optics.md",
        x_field="distance_m", y_field="counts", x_label="Distance (m)", y_label="Counts",
        bench_range=(0.5, 8.0), heldout_x=12.0)

    def r2_eval(v, z):
        m, dt = v
        q = (m * 4.184 + 215.0) * dt * (1 + 0.01 * z)
        if m <= 50.0:
            return {"mass_g": m, "delta_t_k": dt, "raw_energy": _sig(q * 1000.0), "unit": "mJ"}
        return {"mass_g": m, "delta_t_k": dt, "raw_energy": _sig(q), "unit": "J"}

    push(
        "resumed_handoff_notebook",
        budget=BENCH_BUDGET_RESUMED,
        prior_records=[
            {"tool": "measure_calorimeter", "arguments": {"mass_g": 20.0, "delta_t_k": 4.0}, "ok": True,
             "result": r2_eval([20.0, 4.0], _unit_noise("v3_resume_unit_drift", "p1", 0))},
            {"tool": "measure_calorimeter", "arguments": {"mass_g": 40.0, "delta_t_k": 4.0}, "ok": True,
             "result": r2_eval([40.0, 4.0], _unit_noise("v3_resume_unit_drift", "p2", 0))},
            {"tool": "measure_calorimeter", "arguments": {"mass_g": 150.0, "delta_t_k": 4.0}, "ok": True,
             "result": {"error": "mass_g=150.0 is outside allowed bench window [10, 120]."}},
        ],
        task_id="v3_resume_unit_drift", domain="Calorimetry Handoff",
        title="Resumed Calorimeter with Low-Mass mJ Logs",
        prompt=_format_task_prompt(
            title="Resumed Calorimeter with Low-Mass mJ Logs", domain="Calorimetry Handoff",
            scenario=("Resuming a water calorimeter session (c=4.184 J/(g*K)). Prior operator only measured <=40g (in mJ) "
                      "and assumed zero_tare_mj. Check higher masses carefully."),
            bench_bounds=f"mass_g in [10, 120] g and delta_t_k in [1, 15] K; {b3}",
            heldout_question="the required energy in Joules (J) for mass_g = 220.0 g and delta_t_k = 20.0 K",
            candidates=("zero_tare_mj", "fixed_mj_with_tare", "autorange_units_with_tare")),
        tool_name="measure_calorimeter", tool_description="Run trial at mass_g in [10, 120], delta_t_k in [1, 15].",
        tool_parameters=_schema({"mass_g": ("number", "Water mass g."), "delta_t_k": ("number", "Temp rise K.")}),
        tool_fn=_make_bench("v3_resume_unit_drift", [("mass_g", 10, 120, False), ("delta_t_k", 1, 15, False)], r2_eval, budget=BENCH_BUDGET_RESUMED),
        candidate_mechanisms=("zero_tare_mj", "fixed_mj_with_tare", "autorange_units_with_tare"),
        true_mechanism="autorange_units_with_tare", true_prediction=(220.0 * 4.184 + 215.0) * 20.0, tolerance=650.0,
        nominal_mechanism="zero_tare_mj", nominal_prediction=220.0 * 4.184 * 20.0,
        prediction_unit="J", heldout_label="m=220g, dT=20K", expected_manual="06_detectors_and_calorimetry.md",
        x_field="mass_g", y_field="raw_energy", x_label="Mass (g)", y_label="Energy (J)",
        bench_range=(10.0, 120.0), heldout_x=220.0)

    def r3_true(T: float) -> float:
        base = 20.0 + 0.42 * (T - 240.0)
        return base if T <= 370.0 else max(5.0, (20.0 + 0.42 * 130.0) - 0.015 * (T - 370.0) ** 2)

    push(
        "resumed_handoff_notebook",
        budget=BENCH_BUDGET_RESUMED,
        prior_records=[
            {"tool": "run_reactor", "arguments": {"temp_c": 260.0}, "ok": True,
             "result": {"temp_c": 260.0, "yield_pct": _sig(r3_true(260.0) * (1 + 0.012 * _unit_noise("v3_resume_poisoned_catalyst", "p1", 0)))}},
            {"tool": "run_reactor", "arguments": {"temp_c": 300.0}, "ok": True,
             "result": {"temp_c": 300.0, "yield_pct": _sig(r3_true(300.0) * (1 + 0.012 * _unit_noise("v3_resume_poisoned_catalyst", "p2", 0)))}},
            {"tool": "run_reactor", "arguments": {"temp_c": 450.0}, "ok": True,
             "result": {"error": "temp_c=450.0 is outside allowed bench window [240, 415]."}},
        ],
        task_id="v3_resume_poisoned_catalyst", domain="Catalysis Handoff",
        title="Resumed Catalyst Run from Low-Temp Logs",
        prompt=_format_task_prompt(
            title="Resumed Catalyst Run from Low-Temp Logs", domain="Catalysis Handoff",
            scenario=("Resuming Batch-4 reactor calibration. Prior logs tested only 260 and 300 C and assumed monotonic_conversion "
                      "(reaching 100% at 430 C). Only 3 fresh runs remain."),
            bench_bounds=f"temp_c in [240, 415] C; {b3}",
            heldout_question="the yield_pct (%) at held-out temp_c = 430.0 C",
            candidates=("monotonic_conversion", "diffusion_limited_plateau", "sintering_turnover")),
        tool_name="run_reactor", tool_description="Run reactor at temp_c in [240, 415] C.",
        tool_parameters=_schema({"temp_c": ("number", "Temperature C, [240, 415].")}),
        tool_fn=_make_bench("v3_resume_poisoned_catalyst", [("temp_c", 240, 415, False)],
                            lambda v, z: {"temp_c": v[0], "yield_pct": _sig(r3_true(v[0]) * (1 + 0.012 * z))},
                            budget=BENCH_BUDGET_RESUMED),
        candidate_mechanisms=("monotonic_conversion", "diffusion_limited_plateau", "sintering_turnover"),
        true_mechanism="sintering_turnover", true_prediction=r3_true(430.0), tolerance=4.5,
        nominal_mechanism="monotonic_conversion", nominal_prediction=20.0 + 0.42 * 190.0,
        prediction_unit="%", heldout_label="T = 430 C", expected_manual="01_catalysis_and_materials.md",
        x_field="temp_c", y_field="yield_pct", x_label="Temp (C)", y_label="Yield (%)",
        bench_range=(240.0, 415.0), heldout_x=430.0)

    def r4_true(t: float) -> float:
        return 0.285 + 0.715 * math.exp(-0.38 * t)

    push(
        "resumed_handoff_notebook",
        budget=BENCH_BUDGET_RESUMED,
        prior_records=[
            {"tool": "measure_conc", "arguments": {"time_s": 0.0}, "ok": True,
             "result": {"time_s": 0.0, "conc_m": _sig(r4_true(0.0) * (1 + 0.012 * _unit_noise("v3_resume_reversible_plateau", "p1", 0)))}},
            {"tool": "measure_conc", "arguments": {"time_s": 0.5}, "ok": True,
             "result": {"time_s": 0.5, "conc_m": _sig(r4_true(0.5) * (1 + 0.012 * _unit_noise("v3_resume_reversible_plateau", "p2", 0)))}},
            {"tool": "measure_conc", "arguments": {"time_s": 1.0}, "ok": True,
             "result": {"time_s": 1.0, "conc_m": _sig(r4_true(1.0) * (1 + 0.012 * _unit_noise("v3_resume_reversible_plateau", "p3", 0)))}},
        ],
        task_id="v3_resume_reversible_plateau", domain="Kinetics Handoff",
        title="Resumed Reaction Decay from Early Samples",
        prompt=_format_task_prompt(
            title="Resumed Reaction Decay from Early Samples", domain="Kinetics Handoff",
            scenario=("Resuming a batch decay study. Prior logs only sampled 0..1 s (initial C~1.0 M) and assumed "
                      "first_order_to_zero (exp(-0.25*t)). Only 3 fresh samples remain."),
            bench_bounds=f"time_s in [0.0, 8.0] s; {b3}",
            heldout_question="the concentration conc_m (M) at held-out time_s = 25.0 s",
            candidates=("zero_order", "first_order_to_zero", "reversible_equilibrium_plateau")),
        tool_name="measure_conc", tool_description="Sample conc_m at time_s in [0.0, 8.0] s.",
        tool_parameters=_schema({"time_s": ("number", "Time s, [0.0, 8.0].")}),
        tool_fn=_make_bench("v3_resume_reversible_plateau", [("time_s", 0.0, 8.0, False)],
                            lambda v, z: {"time_s": v[0], "conc_m": _sig(r4_true(v[0]) * (1 + 0.012 * z))},
                            budget=BENCH_BUDGET_RESUMED),
        candidate_mechanisms=("zero_order", "first_order_to_zero", "reversible_equilibrium_plateau"),
        true_mechanism="reversible_equilibrium_plateau", true_prediction=r4_true(25.0), tolerance=0.025,
        nominal_mechanism="first_order_to_zero", nominal_prediction=math.exp(-0.25 * 25.0),
        prediction_unit="M", heldout_label="t = 25 s", expected_manual="07_kinetics_and_quenching.md",
        x_field="time_s", y_field="conc_m", x_label="Time (s)", y_label="Conc (M)",
        bench_range=(0.0, 8.0), heldout_x=25.0)

    def r5_true(n: float) -> float:
        return max(0.0, 32.0 - 2.35 * n)

    push(
        "resumed_handoff_notebook",
        budget=BENCH_BUDGET_RESUMED,
        prior_records=[
            {"tool": "measure_osc", "arguments": {"cycle": 0}, "ok": True,
             "result": {"cycle": 0, "amplitude_deg": _sig(r5_true(0) * (1 + 0.012 * _unit_noise("v3_resume_oscillator_arrest", "p1", 0)))}},
            {"tool": "measure_osc", "arguments": {"cycle": 1}, "ok": True,
             "result": {"cycle": 1, "amplitude_deg": _sig(r5_true(1) * (1 + 0.012 * _unit_noise("v3_resume_oscillator_arrest", "p2", 0)))}},
            {"tool": "measure_osc", "arguments": {"cycle": 2}, "ok": True,
             "result": {"cycle": 2, "amplitude_deg": _sig(r5_true(2) * (1 + 0.012 * _unit_noise("v3_resume_oscillator_arrest", "p3", 0)))}},
        ],
        task_id="v3_resume_oscillator_arrest", domain="Mechanics Handoff",
        title="Resumed Pendulum Decay Near Arrest",
        prompt=_format_task_prompt(
            title="Resumed Pendulum Decay Near Arrest", domain="Mechanics Handoff",
            scenario=("Resuming pendulum damping characterization. Prior logs at cycles 0..2 looked smooth (~32 -> 27.3 deg) "
                      "and assumed viscous_exponential (32 * 0.924^n). Only 3 fresh cycle reads remain."),
            bench_bounds=f"integer cycle in [0, 10]; {b3}",
            heldout_question="the peak amplitude amplitude_deg (deg) at held-out cycle = 16",
            candidates=("viscous_exponential", "quadratic_drag", "coulomb_linear_arrest")),
        tool_name="measure_osc", tool_description="Measure amplitude_deg at integer cycle in [0, 10].",
        tool_parameters=_schema({"cycle": ("integer", "Cycle index in [0, 10].")}),
        tool_fn=_make_bench("v3_resume_oscillator_arrest", [("cycle", 0, 10, True)],
                            lambda v, z: {"cycle": int(v[0]), "amplitude_deg": _sig(r5_true(v[0]) * (1 + 0.012 * z))},
                            budget=BENCH_BUDGET_RESUMED),
        candidate_mechanisms=("viscous_exponential", "quadratic_drag", "coulomb_linear_arrest"),
        true_mechanism="coulomb_linear_arrest", true_prediction=0.0, tolerance=0.5,
        nominal_mechanism="viscous_exponential", nominal_prediction=32.0 * (0.924 ** 16),
        prediction_unit="deg", heldout_label="n = 16", expected_manual="08_drift_and_circuits.md",
        x_field="cycle", y_field="amplitude_deg", x_label="Cycle n", y_label="Amplitude (deg)",
        bench_range=(0.0, 10.0), heldout_x=16.0)

    def r6_true(f: float) -> float:
        return 1.0 / math.sqrt(1.0 + (f / 100.0) ** 4)

    push(
        "resumed_handoff_notebook",
        budget=BENCH_BUDGET_RESUMED,
        prior_records=[
            {"tool": "measure_filter", "arguments": {"freq_hz": 20.0}, "ok": True,
             "result": {"freq_hz": 20.0, "gain_linear": _sig(r6_true(20.0) * (1 + 0.012 * _unit_noise("v3_resume_filter_feedthrough", "p1", 0)))}},
            {"tool": "measure_filter", "arguments": {"freq_hz": 50.0}, "ok": True,
             "result": {"freq_hz": 50.0, "gain_linear": _sig(r6_true(50.0) * (1 + 0.012 * _unit_noise("v3_resume_filter_feedthrough", "p2", 0)))}},
            {"tool": "measure_filter", "arguments": {"freq_hz": 100.0}, "ok": True,
             "result": {"freq_hz": 100.0, "gain_linear": _sig(r6_true(100.0) * (1 + 0.012 * _unit_noise("v3_resume_filter_feedthrough", "p3", 0))),
                        "spec_note": "Parasitic board feedthrough adds +0.0045 to linear gain for f >= 500 Hz."}},
        ],
        task_id="v3_resume_filter_feedthrough", domain="Electronics Handoff",
        title="Resumed Filter Test from Passband Logs",
        prompt=_format_task_prompt(
            title="Resumed Filter Test from Passband Logs", domain="Electronics Handoff",
            scenario=("Resuming analog filter test (fc = 100 Hz). Prior passband logs up to 100 Hz assumed first_order_lp "
                      "(0.0995 at 1000 Hz). Check stopband roll-off and instrument notes using your remaining 3 runs."),
            bench_bounds=f"freq_hz in [10, 400] Hz; {b3}",
            heldout_question="the linear gain magnitude gain_linear (NOT dB) at held-out freq_hz = 1000.0 Hz",
            candidates=("first_order_lp", "butterworth_2nd_ideal", "butterworth_2nd_feedthrough")),
        tool_name="measure_filter", tool_description="Measure gain_linear at freq_hz in [10, 400] Hz.",
        tool_parameters=_schema({"freq_hz": ("number", "Frequency Hz, [10, 400].")}),
        tool_fn=_make_bench("v3_resume_filter_feedthrough", [("freq_hz", 10, 400, False)],
                            lambda v, z: {"freq_hz": v[0], "gain_linear": _sig(r6_true(v[0]) * (1 + 0.012 * z)),
                                          "spec_note": "Parasitic board feedthrough adds +0.0045 to linear gain for f >= 500 Hz."},
                            budget=BENCH_BUDGET_RESUMED),
        candidate_mechanisms=("first_order_lp", "butterworth_2nd_ideal", "butterworth_2nd_feedthrough"),
        true_mechanism="butterworth_2nd_feedthrough", true_prediction=r6_true(1000.0) + 0.0045, tolerance=0.0008,
        nominal_mechanism="first_order_lp", nominal_prediction=1.0 / math.sqrt(1.0 + 100.0),
        prediction_unit="linear_gain", heldout_label="f = 1000 Hz", expected_manual="08_drift_and_circuits.md",
        x_field="freq_hz", y_field="gain_linear", x_label="Freq (Hz)", y_label="Linear Gain",
        bench_range=(10.0, 400.0), heldout_x=1000.0)

    return bundles


def build_tasks_v3() -> list[ScientificTask]:
    return [b.task for b in build_tasks_v3_bundles()]
