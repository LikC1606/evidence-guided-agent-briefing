# LLM-SRBench Prior Usability Screen v1

The new gate was replayed on the frozen calibration tasks for the two older
LLM-SRBench prior families. No agent was called and no development or
confirmatory task was opened.

| Family | Visible protocol | TP / FP / TN / FN | LOO improvement | Decision |
|---|---|---:|---:|---|
| BPG | random in-support visible rows; internal in-support validation of a baseline versus explicit time-modulated response | 8 / 2 / 0 / 2 | -0.033401 | `abstain` |
| CRK | random in-support visible rows; internal in-support validation of a baseline versus explicit time-modulated response | 16 / 1 / 0 / 1 | -0.035154 | `abstain` |

The older BPG and CRK builders previously accepted calibration admission alone,
while their agent-facing observable text referred to official hidden OOD NMSE.
They now require an admitted agent-visible usability gate and will reject the
historical calibration artifacts. This prevents the previous strong-looking
BPG development result from being treated as clean evidence under the repaired
protocol.

The equation space remains open. The response comparison above is controller
diagnostic code only; it is never supplied as an agent candidate set or route
list.
