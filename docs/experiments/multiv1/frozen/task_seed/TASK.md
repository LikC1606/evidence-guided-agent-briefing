# Anonymous Crystal-Structure Regression

Predict an anonymous continuous response from species, occupancies, atomic
coordinates, and lattice geometry. The benchmark identity and target name are
not supplied to the research agent.

- Edit only `method.py`.
- Keep the hypothesis space open; do not assume a required model family.
- Use `python evaluate.py` for public feedback.
- Lower MAE is better.
- Each candidate evaluation has a 180 second CPU timeout.
- The startup artifact in `STARTUP_CONTEXT.md`, when present, is available in
  round one only and must not be treated as an enforced route.
