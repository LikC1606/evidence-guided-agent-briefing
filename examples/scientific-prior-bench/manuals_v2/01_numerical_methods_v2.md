# Numerical Methods Handbook (Revision 2)

## Numerical Quadrature Convergence Order and Floating-Point Floor

Composite quadrature error laws in panel count N: first_order E = C/N, second_order E = C/N^2, fourth_order E = C/N^4; empirical order p = log2(E1/E2)/log2(N2/N1). At very large N, summation roundoff adds an additive floor f that does not shrink with N: second_order_roundoff_floor means E(N) = C/N^2 + f. The floor is invisible while C/N^p is much larger than f, so compare the measured error at the largest allowed N with the C/N^p value fitted from small N; any excess estimates f. Bench readouts carry about 1.5% noise, so fit several points instead of trusting a single pair.

## Explicit ODE Step Size, Order and Roundoff Floor

Global error of a fixed-step explicit integrator scales as E = c*dt^p: forward_euler p = 1, midpoint_rk2 p = 2, rk4 p = 4. Roundoff accumulated over many tiny steps adds a floor f independent of dt, so midpoint_rk2_roundoff_floor means E(dt) = c*dt^2 + f. The floor is hidden at large dt and only emerges at the smallest allowed dt, where the excess over the fitted c*dt^p estimates f. Explicit steps also diverge above a stability bound (an error is returned, not a number). Readouts carry about 1.5% noise; use several step sizes.
