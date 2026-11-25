# Microfluidics, Thermal Resistance and Orifice Handbook (v3)

## Check-Valve Cracking Constraint and Piecewise Flow Law
In microfluidic channel testing (`measure_pressure`), laminar resistance follows `R0 * Q` (`laminar_linear`) only below the relief-valve cracking flow `Qc`. Once differential pressure cracks the relief bypass at `Qc`, marginal slope drops sharply: `DeltaP(Q) = R0*Qc + R1*(Q - Qc)` (`cracked_valve_piecewise`). Measure near the top of the flow window (`>=10 mL/min`) to detect the break before predicting at 15 mL/min.

## Orifice Mixed Square-Root and Linear Flow Law
Real variable-area flow orifices obey `q(p) = a*sqrt(p) + b*p` (`mixed_sqrt_linear`). Dividing `q(p)/sqrt(p) = a + b*sqrt(p)` converts calibration into a linear regression in `sqrt(p)` via `fit_linear`. A single pressure point cannot distinguish `pure_sqrt` from `mixed_sqrt_linear`.

## Convective Thermal Resistance with Conduction Floor
Heatsink thermal resistance across airflow speed `v` follows `Rth(v) = R_cond + K / v` (`conduction_floor_inverse`) rather than zero-floor `K / v`. Regress `Rth` against `1/v` via `fit_linear` to obtain slope `K` and intercept `R_cond`.
