# Electrochemistry and Photodiode Bench Handbook (v3)

## Legacy Fast-Charge Battery Assumption (Deprecated)
Early cell screening at 0.5-1.5C assumed capacity fade per 100 cycles increases strictly linearly (`sei_linear`) at high C-rates up to 4.0C.

## Li-Plating Threshold Constraint and Cell Degradation Model
Fast charging below critical plating rate `C*` (2.0-2.5C) follows linear SEI fade `a + b*C`. Exceeding `C*` triggers metallic lithium plating, adding quadratic fade `+ k*(C - C*)^2` (`plating_threshold`). Probe both below `2.0C` and near `3.0-3.2C` before extrapolating to `>=3.5C`.

## Photodiode Optical Rail Saturation Constraint and Dark Floor
12-bit/14-bit optical bench photodiodes clip (`truncated = true`) above the detector ceiling; discard any clipped readings completely and do not include them in fits. Outside saturation, true detector response may include an electronic dark offset `I_dark` (`inverse_square_dark_floor`: `I = A / d^2 + I_dark`), separating from `inverse_square_ideal` when regressing `I` vs `1/d^2`.
