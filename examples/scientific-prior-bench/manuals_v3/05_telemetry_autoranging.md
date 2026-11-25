# Laboratory Telemetry Auto-Ranging and Saturation Manual (v3)

## Mass Flow Controller Auto-Ranging Unit Switch Rule
The `cal_flow` bench telemetry channel enforces an auto-range unit switch: readings at or below 300 sccm report `"unit": "sccm"`, whereas higher setpoints auto-switch to `"unit": "slpm"` (`1 slpm = 1000 sccm`) alongside a nonzero zero-flow tare offset (`autorange_sccm_slpm_tare`). Always inspect `"unit"` on every measurement and convert all readings to `sccm` before fitting `slope` and `intercept`.

## Impedance Analyzer Ohm vs kOhm Unit Rule
The `measure_z` bridge reports `"unit": "Ohm"` below 1000 Ohm and automatically switches to `"unit": "kOhm"` (`1 kOhm = 1000 Ohm`) at `>=1000 Ohm` (`autorange_ohm_kohm`). Convert all readings to uniform `Ohm` before regressing $|Z|$ against frequency `f`.

## Vacuum Pirani Gauge Pa vs Torr Switch Rule
The `measure_vacuum` gauge reports `"unit": "Pa"` below 133 Pa and switches to `"unit": "Torr"` (`1 Torr = 133.322 Pa`) at `>=133 Pa` (`autorange_torr_pa_baseline`: `P = P_base + A / u^2`). Convert all readings to `Pa` before regressing against `1 / u^2`.

## Centrifuge Tachometer RPM vs kRPM Unit Switch
The `measure_rotor` controller includes a PWM deadband offset (`omega = m*d - b`, `autorange_rpm_krpm_deadband`) and switches `"unit"` from `"rpm"` to `"krpm"` (`1 krpm = 1000 rpm`) above 2500 RPM. Always normalize to RPM before linear fitting.
