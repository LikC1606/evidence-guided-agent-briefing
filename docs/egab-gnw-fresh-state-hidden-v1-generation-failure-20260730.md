# Fresh GNW Hidden V1 Generation Failure

V1 stopped before any method evaluation or hidden metric computation.

The frozen `case-004` command requested `--min-num-regulators=20`, but the
generated subnet contained only 18 source-network regulators. GNW 3.1's
`SubnetExtractor` filters for regulators until the requested count, but when
that filtered neighbor set is empty it falls back to all remaining nodes
without reapplying the regulator filter. In this case the fallback inserted
the non-regulators `arsC` and `malZ` among the first 20 selected nodes.

The builder correctly rejected the case. It generated `case-003` and
`case-004`, did not generate `case-005`, did not deploy an evaluator, and did
not run any of the 24 frozen methods. V1 therefore supports no efficacy claim
and remains preserved as a generation-stage protocol failure.

V2 replaces the entire hidden block, not only the failed case. Before any V2
network is generated, each yeast/ecoli/yeast slot freezes eight reserve seeds
derived from the V2 protocol ID. The builder selects the first reserve that
passes the unchanged structural check. Selection is blind to method outputs
because no method is run until all three slots are fixed and deployed.
