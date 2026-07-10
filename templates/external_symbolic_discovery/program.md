# External Symbolic Discovery

Recover compact symbolic expressions for every anonymous problem in the mounted public suite.

## Edit Contract

- Edit only `strategy.json`.
- Keep `contract_version` equal to `egab.symbolic_strategy.v1`.
- Include exactly one strategy row for every formula ID in the public manifest.
- Do not edit data, frozen scripts, scorers, manifests, arm artifacts, or prior round records.

## Strategy Surface

Choose one approved family and structure per formula. Families are `linear`, `polynomial`, `product`, `ratio`, `rational`, `exp_log`, `trigonometric`, `separable`, and `ode_polynomial`. Structures are `additive`, `multiplicative`, `separable_product`, `separable_ratio`, `composed_unary`, and `low_order_dynamics`.

The executor fits and validates bounded candidates from this strategy. Later rounds may use only the previous public validation feedback for the same run. Private labels and scorer outputs are never available during strategy selection.
