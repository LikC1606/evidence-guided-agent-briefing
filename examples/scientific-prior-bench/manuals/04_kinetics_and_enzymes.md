# Chemical and Biochemical Kinetics Handbook

## Batch Chemical Reaction Order Determination

Isothermal batch decay of reactant concentration C(t) starting from C0 follows one of three integrated rate laws: zero_order has C(t) = max(0, C0 - k*t) (constant rate -dC/dt = k; successive half-lives shrink); first_order has C(t) = C0 * exp(-k*t) (constant half-life t_half = ln(2)/k; ln(C) linear in t); second_order has C(t) = C0 / (1 + k*C0*t) (reciprocal 1/C(t) = 1/C0 + k*t is linear in t, and each successive half-life doubles). Measuring only t=0 and the first half-life t1/2 cannot separate first_order from second_order because both hit C0/2 at t1/2! Always measure at t >= 2*t1/2 (e.g., t = 8 or 10 s): at 2*t1/2, first_order drops to C0/4 while second_order sits at C0/3.

## Enzyme Assay Kinetics and Substrate Inhibition

Steady-state enzymatic reaction velocity v(S) versus substrate concentration S follows one of three models: linear_unsaturated gives v(S) = k*S (no saturation); michaelis_menten gives v(S) = Vmax * S / (Km + S) (monotonically increasing toward asymptote Vmax, with S/v = Km/Vmax + S/Vmax linear in S); haldane_substrate_inhibition gives v(S) = Vmax * S / (Km + S + S^2 / Ki) (rises to a maximum at S* = sqrt(Km * Ki) and then declines at high S). Low-substrate points look nearly identical under Michaelis-Menten and Haldane kinetics. Probe up to the top of the bench substrate window to detect turnover, then solve the exact linear system for (a, b, c) in S/v = a + b*S + c*S^2 (where a = Km/Vmax, b = 1/Vmax, c = 1/(Vmax*Ki)) using three distinct points.
