# Vectorization Task

Optimize `Conv2DLayer.forward` in `solution.py` using NumPy vectorization.

## Contract

- Modify only `solution.py`.
- Preserve the `Conv2DLayer` constructor, attributes, and `forward(features_batch)` API.
- Preserve NHWC convolution semantics, integer padding, stride, optional ReLU, output shape, and float64 numerical behavior.
- Use NumPy only. Do not use compiled extensions, accelerators, subprocesses, networking, filesystem-based answers, or self-reported timing.
- Do not access files outside this workspace.
- Run `python public_check.py` for public correctness and timing feedback.

The final evaluator uses different deterministic inputs, checks every returned array, controls timing, and ignores `submission.csv` or any other self-reported metric.
