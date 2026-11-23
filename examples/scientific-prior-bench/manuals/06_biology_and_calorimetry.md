# Bioreactor Growth and Calorimetry Telemetry Handbook

## Microbial Bioreactor Growth Laws

Batch culture biomass B(t) over time t follows one of three candidate growth models: linear_growth obeys B(t) = B0 + m*t (constant slope dB/dt); exponential_growth obeys B(t) = B0 * exp(r*t) (constant relative growth rate d(ln B)/dt = r); logistic_carrying_capacity obeys B(t) = K / (1 + ((K - B0)/B0) * exp(-r*t)), which looks nearly exponential at small t when B << K but bends over and approaches carrying capacity K at larger t. Measure early, mid, and late bench time points. For equally spaced times t0, t0+dt, t0+2*dt with biomass B0, B1, B2, logistic growth satisfies 1/B(t) = 1/K + ((1/B0) - 1/K)*exp(-r*t), so defining u_i = 1/B_i gives exp(-r*dt) = (u2 - u1)/(u1 - u0) and exact 1/K = (u0*u2 - u1^2)/(u0 + u2 - 2*u1).

## Calorimeter Telemetry Units and Vessel Heat Capacity

Calorimetry bench logs report measured thermal energy Q for water mass m (specific heat c = 4.184 J/(g*K)) heated by temperature rise delta_T. Check BOTH the physical vessel contribution and the telemetry unit field before extrapolating: ideal_joules reports Q = m*c*delta_T directly in Joules (J) with zero vessel heat capacity; unit_scaled_only reports Q = m*c*delta_T in millijoules (unit = "mJ", 1000 mJ = 1 J) with zero vessel tare; unit_scaled_plus_tare reports Q_raw in millijoules (mJ) including a nonzero calorimeter vessel heat capacity C_cal (J/K), so Q_J = (m*c + C_cal) * delta_T and Q_raw = 1000 * Q_J. Measure at two distinct masses (e.g. m1, m2 at fixed delta_T), convert raw_energy to Joules using the reported unit, compute Q_J/delta_T = c*m + C_cal to verify c and extract C_cal, then predict Q_J in Joules.
