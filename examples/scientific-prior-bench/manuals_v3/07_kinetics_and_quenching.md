# Chemical Kinetics, Quenching and Inhibitor Handbook (v3)

## Dual-Asymptote Exponential Decay and Reversible Equilibrium
When decay does not reach zero, concentration/signal obeys `y(t) = y_eq + (y0 - y_eq)*exp(-k*t)` (`dual_asymptote_decay` or `reversible_equilibrium_plateau`). Testing candidate asymptotes `y_eq` via `fit_linear(ts, [log(y - y_eq) for y in ys])` identifies the exact `y_eq` that maximizes linearity (`r2` closest to 1) before extrapolating to late times.

## Inhibitor Dose-Response with Nonzero Residual Floor
Incomplete pathway inhibition satisfies `R(d) = R_min + A / (1 + d / d0)` (`nonzero_residual_inhibition`), approaching floor `R_min > 0` rather than zero at high dose. Solve via nonlinear search or linearizing `R = R_min + A * (1 / (1 + d/d0))` over trial `d0`.

## Combined Static and Dynamic Stern-Volmer Quenching
Fluorescence quenching follows `I0 / I(Q) = 1 + K_tot*Q + K_s*K_d*Q^2` (`combined_static_dynamic_sv`). Using `fit_poly2(Qs, [I0 / i for i in Is])` cleanly recovers the quadratic upward curvature vs linear `pure_dynamic_sv`.
