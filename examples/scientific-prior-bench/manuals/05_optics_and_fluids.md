# Optics and Fluid Mechanics Bench Handbook

## Photodiode Distance Calibration, Saturation, and Dark Current

Optical irradiance sensors measured at distance d from a point source follow one of three regimes outside detector saturation: inverse_square_ideal obeys I(d) = A / d^2 (product I * d^2 is constant); inverse_square_dark_current obeys I(d) = A / d^2 + I_dark (linear in u = 1/d^2 with positive intercept I_dark > 0); exponential_attenuation obeys I(d) = I0 * exp(-mu * d) (ln(I) linear in d). Watch for sensor clipping: near the source, the 12-bit ADC may saturate (truncated = true, ceiling ~4095 counts), making short-distance readings unusable for parameter fitting. Discard any truncated/saturated measurements, collect at least three unsaturated mid-to-far distances, regress I against u = 1/d^2 to test for dark current I_dark, and extrapolate cleanly.

## Wind-Tunnel Sphere Drag Regimes

Aerodynamic drag force F(v) on a test sphere as a function of airflow speed v obeys one of three drag regimes: stokes_linear gives F(v) = b*v (ratio F/v is constant across speeds); newton_quadratic gives F(v) = c*v^2 (ratio F/v^2 is constant and F/v is proportional to v with zero intercept); mixed_linear_quadratic gives F(v) = b*v + c*v^2 (ratio F/v = b + c*v is linear in v with BOTH a positive slope c > 0 and positive intercept b > 0). Single-speed tests cannot separate these laws, and fitting pure quadratic to one high-speed point overpredicts at higher v when a linear term is present. Measure at least three well-spaced speeds, plot or compute y = F(v)/v against v to read slope c and intercept b directly, and extrapolate F(v) = b*v + c*v^2.
