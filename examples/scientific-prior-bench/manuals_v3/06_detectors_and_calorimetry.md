# Spectrometer, HPLC and Calorimetry Telemetry Manual (v3)

## Optical Spectrometer ADC Ceiling and Stray-Light Floor Rule
The `measure_flux` spectrometer follows linear gain plus a stray-light baseline (`F = m*I + F_dark`, `adc_saturated_dark_offset`), but clips at ceiling 1600 (`truncated = true`) for bright currents. Exclude all `truncated = true` points and fit `m` and `F_dark` solely from clean unsaturated points via `fit_linear`.

## HPLC Detector Saturation and Blank Offset Rule
The `inject_sample` detector gives linear peak area plus solvent blank (`A = m*v + b`, `clipped_linear_with_blank`), clipping at ceiling 3800 (`truncated = true`). Calibrate exclusively on low-to-mid unsaturated volumes (`truncated = false`) before predicting true pre-saturation diluted signal.

## Auto-Ranged Calorimeter Unit Switch and Vessel Tare Constraint
Water calorimetry telemetry (`c = 4.184 J/(g*K)`) with nonzero vessel heat capacity `C_cal` follows `Q = (m*c + C_cal)*dT` (`autorange_units_with_tare`), switching `"unit"` between `"mJ"` (1 J = 1000 mJ) at low mass (`<= 50 g`) and `"J"` at larger mass (`> 50 g`). Always normalize to Joules before solving for `C_cal`.
