# Classical Mechanics Bench Handbook

## Spring Calibration Force-Extension Models

Static spring benches commonly display three distinct force-extension laws x(F): hooke_ideal follows x(F) = F / k through the origin (constant ratio x/F); hooke_zero_offset follows x(F) = x0 + F / k with a nonzero baseline offset x0 (constant incremental slope dx/dF = 1/k, but x/F varies with F); quadratic_stiffening follows x(F) = a*F + b*F^2 (zero intercept, while x/F = a + b*F varies linearly with F and incremental slope dx/dF changes across force intervals). Because all three models can coincide at a single calibration force F1, always measure at least three well-spaced forces across the bench range. Compare slopes (x2 - x1)/(F2 - F1) vs (x3 - x2)/(F3 - F2): equal slopes with nonzero intercept identify hooke_zero_offset; changing slopes with zero intercept identify quadratic_stiffening.

## Damped Oscillator Amplitude Decay Laws

Free oscillation peak amplitude A(n) after cycle n obeys one of three classic damping mechanisms: viscous_exponential gives A(n) = A0 * exp(-lambda * n) (constant ratio A(n+k)/A(n) between equal cycle gaps); coulomb_linear (dry pivot friction) gives A(n) = max(0, A0 - d * n) (constant arithmetic drop d per cycle until arrest); quadratic_drag gives A(n) = A0 / (1 + alpha * n) (reciprocal 1/A(n) grows linearly with n). Two points such as n=0 and n=2 can be fit identically by all three laws. Measure at least three well-spaced cycles including near the upper bench limit, check whether first differences A(n2)-A(n1) per cycle, log ratios ln(A(n1)/A(n2))/(n2-n1), or reciprocal differences (1/A(n2)-1/A(n1))/(n2-n1) stay constant, then extrapolate cleanly.
