# Thermal and Analog Electronics Handbook (Revision 2)

## Heated Probe Cooling in an Unknown Ambient

Candidate cooling laws: newton_standard_ambient T = 20 + (T0-20)*exp(-k*t), newton_shifted_ambient T = Tenv + (T0-Tenv)*exp(-k*t) with unknown chamber ambient Tenv, and linear_cooling T = T0 - r*t. For three equally spaced readings T0, T1, T2 the asymptote is (T0*T2 - T1^2)/(T0 + T2 - 2*T1), but that formula divides by a small difference and strongly amplifies readout noise (about 0.15 C here). With a short window prefer a regression over all readings, e.g. fitting ln(T - Tenv) against t, and check that Tenv is stable when one reading is dropped.

## Analog Filter Topology and Parasitic Feedthrough

first_order_lowpass |H| = 1/sqrt(1+(f/fc)^2), second_order_butterworth |H| = 1/sqrt(1+(f/fc)^4), first_order_highpass |H| = (f/fc)/sqrt(1+(f/fc)^2). Both low-pass types read 0.7071 at f = fc; probe above fc to separate them. Real boards add parasitic feedthrough: above a frequency f_p the measured linear gain is the ideal gain plus a constant g_p. The signal generator may not reach f_p, so g_p and f_p appear in the instrument notes; second_order_butterworth_feedthrough denotes that combination. Readouts carry about 1.5% noise.
