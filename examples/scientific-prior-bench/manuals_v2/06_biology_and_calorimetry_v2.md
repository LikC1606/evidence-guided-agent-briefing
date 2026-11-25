# Bioreactor Growth and Calorimetry Handbook (Revision 2)

## Microbial Bioreactor Growth Laws

linear_growth B = B0 + m*t, exponential_growth B = B0*exp(r*t), logistic_carrying_capacity B = K/(1 + ((K-B0)/B0)*exp(-r*t)). When the sampling window ends well below the carrying capacity K, early logistic data resemble exponential growth and K is poorly constrained: with u = 1/B the relation u(t) = 1/K + (1/B0 - 1/K)*exp(-r*t) is a decaying exponential whose asymptote 1/K must be fitted from all readings. Readouts carry about 1.5% noise, which makes a three-point asymptote formula unstable.

## Calorimeter Telemetry Units, Auto-Ranging and Vessel Tare

Water mass m (specific heat c = 4.184 J/(g*K)) heated by delta_T gives Q = (m*c + C_cal)*delta_T joules, where C_cal is the vessel heat capacity. Telemetry reports raw_energy with a unit label. ideal_joules reports Q in J with C_cal = 0; unit_scaled_plus_tare reports Q in mJ (1 J = 1000 mJ) with C_cal > 0; auto_ranged_units_plus_tare means the channel switches its unit label (mJ versus J) when the reading crosses a threshold. Always read the unit field of every reading and convert to joules before comparing readings. Readouts carry about 1% noise.
