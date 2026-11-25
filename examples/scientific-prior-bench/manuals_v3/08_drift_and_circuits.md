# Signal Drift, Oscillators and Analog Filters Handbook (v3)

## Logarithmic Sensor Drift vs Linear Assumption
Baseline drift in electrochemical probes often follows `V(h) = V0 + a * ln(1 + b*h)` (`logarithmic_drift`) rather than `linear_drift`. Test candidate `b` via `fit_linear([log(1 + b*h) for h in hs], Vs)` with `python_calc` to verify linear correlation `r2` across early and late hours before extrapolating to `h = 120 h`.

## Coulomb Dry-Friction Damping and Mechanical Arrest
Amplitude decay `A(n) = max(0, A0 - d*n)` (`coulomb_linear_arrest`) drops by constant `d` per cycle and freezes at `0.0` once arrested (`d*n >= A0`). Never extrapolate negative amplitudes below zero.

## Two-Stage Filter with Parasitic High-Frequency Feedthrough
2nd-order Butterworth gain `1 / sqrt(1 + (f/fc)^4)` rolls off at -40 dB/decade above cutoff `fc = 100 Hz`, until board parasitic feedthrough adds the stated `spec_note` constant floor above 500 Hz (`butterworth_2nd_feedthrough`). Always read `spec_note` from the instrument payload before predicting at 1000 Hz.
