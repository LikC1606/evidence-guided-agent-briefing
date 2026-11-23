# Thermal and Analog Electronics Bench Handbook

## Heated Probe Cooling Laws and Chamber Ambient

Thermal cooling curves T(t) are governed by three candidate laws: newton_standard_ambient assumes fixed room ambient T_env = 20 C with T(t) = 20 + (T0 - 20)*exp(-k*t); newton_shifted_ambient obeys T(t) = T_env + (T0 - T_env)*exp(-k*t) with an unknown chamber ambient T_env != 20 C; linear_cooling obeys T(t) = T0 - r*t with constant cooling rate. For any three equally spaced times t0, t0+dt, t0+2*dt with readings T0, T1, T2, exponential decay satisfies (T2 - T1)/(T1 - T0) = exp(-k*dt) = rho < 1 (whereas linear cooling gives rho = 1), and the true asymptote is exact: T_env = (T0*T2 - T1^2) / (T0 + T2 - 2*T1). Always verify whether T_env equals 20 C before extrapolating to late times.

## Analog Filter Topology and Frequency Roll-Off

Single-stage and two-stage analog filters are distinguished by gain magnitude |H(f)| vs frequency f (cutoff fc): first_order_lowpass has |H(f)| = 1 / sqrt(1 + (f/fc)^2) (-20 dB/decade, ~1/f at f >> fc); second_order_butterworth has |H(f)| = 1 / sqrt(1 + (f/fc)^4) (-40 dB/decade, ~1/f^2 at f >> fc); first_order_highpass has |H(f)| = (f/fc) / sqrt(1 + (f/fc)^2) (rises with f and approaches 1 at high f). Crucially, first_order_lowpass and second_order_butterworth share the EXACT same -3.01 dB gain (0.7071) at f = fc! Probe well above fc (such as 2*fc and 4*fc) to measure the roll-off exponent n in |H(f)| = 1 / sqrt(1 + (f/fc)^(2n)): doubling frequency in the stopband drops gain by ~2x (-6 dB) for n=1 vs ~4x (-12 dB) for n=2.
