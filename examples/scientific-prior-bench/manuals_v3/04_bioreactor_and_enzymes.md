# Biochemical Assay and Bioreactor Handbook (v3)

## Legacy Yeast Respiration Note (Deprecated)
Batch-0 shake-flask assays below 5 g/L glucose assumed monotonic oxidative proportionality (`respiratory_proportional`) at all feed concentrations.

## Bioreactor Crabtree Overflow Threshold Constraint
In bench reactor-B (`measure_ethanol`), ethanol production rises slowly `a * G` below the Crabtree threshold `Gc` (6-10 g/L), then jumps steeply above `Gc` as `a*Gc + b*(G - Gc)` (`crabtree_threshold_overflow`). Probing only `<=6 g/L` misses the threshold completely; always sample near the upper feed bound (`>=18 g/L`).

## Enzyme Thermal Denaturation Turnover Model
Enzyme activity rises smoothly with temperature until thermal unfolding begins near `Tm`, causing sharp bell-shaped collapse above 45-50 C (`thermal_denaturation_turnover`: `(a + b*T) / (1 + exp((T - T0)/w))`). Measure well above 50 C rather than trusting monotonic `arrhenius_monotonic` fits.
