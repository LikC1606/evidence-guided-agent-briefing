# Kinetics and Enzyme Handbook (Revision 2)

## Batch Reaction Order and Reversible Reactions

Reactant decay laws: zero_order C = max(0, C0 - k*t), first_order C = C0*exp(-k*t), second_order C = C0/(1 + k*C0*t), and reversible_first_order C = Ceq + (C0 - Ceq)*exp(-k*t), which relaxes to a nonzero equilibrium plateau Ceq instead of zero. A short sampling window may end before the plateau is reached; then first_order and reversible_first_order look alike unless ln(C) curvature is checked. The late-time value of a reversible reaction tends to Ceq, not to zero. Readouts carry about 1.5% noise, so use all available points.

## Enzyme Assay Kinetics and Substrate Inhibition

linear_unsaturated v = k*S; michaelis_menten v = Vmax*S/(Km+S); haldane_substrate_inhibition v = Vmax*S/(Km + S + S^2/Ki), which peaks near S = sqrt(Km*Ki) and then declines. Writing S/v = a + b*S + c*S^2 turns Haldane kinetics into a linear system in (a, b, c). Points above the peak pin down c, which dominates far beyond the assay window. Readouts carry about 1.5% noise; spread points across the window and use more than three.
