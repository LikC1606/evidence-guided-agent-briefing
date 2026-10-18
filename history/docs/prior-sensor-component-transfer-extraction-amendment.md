# MotionSense extraction amendment before fits and calls

2026-10-06. Original `prepare` stops at
`A_DeviceMotion_data/dws_11/sub_13.csv`: trimming 250 samples at both ends
leaves no 128-sample window. No assets/input manifest, fitted classifier,
reference score or model request exists at this stop. Preserve the original
protocol, script, frozen design and archive without modification.

An inventory of file lengths only finds four original ineligible files.
The shortest file has 377 samples. All 360 participant/trial files remain
eligible under this single revised rule:

```text
trim = min(250, floor(file_sample_count / 10)) at each end
starts = range(trim, file_sample_count - trim - 128 + 1, 128)
select up to eight evenly spaced starts, retaining all files
```

This changes sampling before outcome measurement, based on file length;
there is no score-based inclusion. Windows, channels, trial/participant sets,
splits, rotations, materials, fitting, generation and endpoint rules remain
those of `docs/prior-sensor-component-transfer-protocol.md`. Register this
amendment and the new extractor hashes before extraction. If a file still
fails any extraction condition, stop again without dropping it.

The new extractor writes separate amendment/input records. Generation must
hash this protocol amendment, extractor and amendment manifest in addition
to the original frozen sources. Report the technical stop and repair in
the cohort's provenance; do not describe the original unamended trim as run.
