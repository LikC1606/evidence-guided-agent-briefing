# Catalysis, Polymer and Materials Handbook (v3)

## Legacy Batch-1 Catalytic Conversion Note (Deprecated)
Historical trials on Batch-1 copper-silica catalyst suggested yield increases monotonically (`monotonic_linear` or `michaelis_plateau`) with reactor temperature up to 500 C without degradation.

## Local Reactor-4 Catalyst Sintering Constraint and Model
Active Batch-4 catalyst shows linear yield activation `Y0 + alpha*(T - 250)` only below the thermal sintering threshold `Ts` (~350-400 C); above `Ts` particle agglomeration causes a sharp quadratic downturn `Y(Ts) - beta*(T - Ts)^2` (`sintering_turnover`). Always probe above 390 C before predicting at >=420 C; bench limit is 5 measurements.

## Legacy Alloy Extrapolation Note (Deprecated)
Old textbook curves assumed single-slope `Larson-Miller` or `extrinsic_linear` behavior across the entire temperature span of semiconductor and turbine rigs.

## Semiconductor Carrier Activation Constraint and Piecewise Law
At moderate temperatures below the intrinsic threshold `Ti`, conductivity rises mildly as `a + b*(T - 200)` (`extrinsic_linear`). Above the local intrinsic transition `Ti` (typically 310-360 K), thermal carrier excitation adds a sharp quadratic upturn `+ c*(T - Ti)^2` (`intrinsic_carrier_upturn`). Measure at both low (`<=300 K`) and upper (`>=360 K`) bench bounds within budget before extrapolating.
