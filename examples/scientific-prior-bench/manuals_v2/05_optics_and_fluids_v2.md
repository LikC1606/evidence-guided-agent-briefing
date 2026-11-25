# Optics and Fluids Handbook (Revision 2)

## Photodiode Distance Calibration, Saturation and Dark Current

Irradiance counts at distance d: inverse_square_ideal I = A/d^2, inverse_square_dark_current I = A/d^2 + I_dark, exponential_attenuation I = I0*exp(-mu*d). Close distances can saturate the 12-bit ADC (truncated = true, ceiling near 4095); discard saturated readings. Regress counts against u = 1/d^2: the intercept is the dark current. Readouts carry about 1.5% noise; far points constrain I_dark best.

## Wind-Tunnel Sphere Drag and Drag Crisis

stokes_linear F = b*v, newton_quadratic F = c*v^2, mixed_linear_quadratic F = b*v + c*v^2 (F/v = b + c*v is a straight line). At high Reynolds number a drag crisis can occur: beyond a critical speed v_c the quadratic coefficient changes by a stated factor. The tunnel may not reach v_c, so v_c and the factor appear in the instrument notes; mixed_with_drag_crisis denotes the mixed law with that change. Readouts carry about 1.5% noise; spread speeds across the window.
