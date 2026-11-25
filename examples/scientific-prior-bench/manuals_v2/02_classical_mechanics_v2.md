# Classical Mechanics Handbook (Revision 2)

## Spring Calibration, Offsets and Coil Bind

Static spring rigs follow hooke_ideal x = F/k through the origin, hooke_zero_offset x = x0 + F/k with a baseline offset, or quadratic_stiffening x = a*F + b*F^2. A closed-coil spring cannot extend beyond its coil-bind limit x_max, so any model is capped: x(F) = min(x_model(F), x_max). The rig prints instrument notes next to each reading; x_max is usually stated there rather than reachable on the bench. hooke_zero_offset_coil_bind denotes an offset linear law capped at x_max. Readouts carry about 1.5% noise.

## Damped Pendulum Decay and Arrest

Peak amplitude after cycle n follows viscous_exponential A = A0*exp(-lambda*n), coulomb_linear A = max(0, A0 - d*n) (constant drop per cycle, then arrest at zero), or quadratic_drag A = A0/(1 + alpha*n). Amplitude is never negative: once a Coulomb-damped pendulum has arrested its amplitude stays exactly zero, and extrapolating the straight line below zero is non-physical. Use at least three well-spaced cycles; readouts carry about 1.5% noise.
