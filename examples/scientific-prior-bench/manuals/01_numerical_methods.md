# Numerical Methods Bench Handbook

## Numerical Quadrature Convergence Order

Composite integration routines typically exhibit one of three asymptotic error laws as panel count N increases (step h = 1/N): first_order satisfies E(N) = C / N (error halves when N doubles, ratio E(N)/E(2N) = 2), second_order satisfies E(N) = C / N^2 (error drops by 4x when N doubles, ratio = 4), and fourth_order satisfies E(N) = C / N^4 (error drops by 16x when N doubles, ratio = 16). Do not trust a single panel count: different orders can match identically at one N while diverging by orders of magnitude at large N. Measure at least two panel counts (e.g. N and 2N or 4N), compute empirical order p = log2(E(N1)/E(N2)) / log2(N2/N1), fit C = E(N) * N^p, verify on a third N, and extrapolate E(N_target) = C / N_target^p.

## Stiff ODE Integrator Order and Stability Limit

Explicit ODE time-steppers on decay problems obey global error scaling E(dt) = c * dt^p inside their stability region: forward_euler has p = 1 (halving dt halves error), midpoint_rk2 has p = 2 (halving dt cuts error by 4x), and rk4 has p = 4 (halving dt cuts error by 16x). Explicit solvers also exhibit a finite stability threshold dt_max above which numerical overflow or divergence errors occur; a diverged step reveals the instability boundary rather than the convergence order. A single dt measurement cannot distinguish p = 1, 2, or 4 because c is unknown. Test at least two stable step sizes (e.g. dt and dt/2), compute p = log2(E(dt1)/E(dt2)) / log2(dt1/dt2), fit c = E(dt) / dt^p, confirm with a fresh stable dt, and extrapolate to the held-out dt.
