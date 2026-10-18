Superseded SciCode runs. The evaluator/protocol is unchanged; the difference is
that `glm-flash` thinking was LEFT ON, and the model burned its full token budget
on the reasoning channel for hard sub-steps, returning empty content. Those runs
have heavy infrastructure attrition and are not used for any reported number.

* `scicode/`     - base arm, R=1 headroom probe (thinking on)
* `scicode_r3/`  - base and egab, R=3 (thinking on); 13 and 21 LLM failures resp.

Reported numbers use `../scicode_r3nt/` and `../scicode_test12/`, where thinking is
disabled (`chat_template_kwargs.enable_thinking=false`) and all arms have 0 LLM
errors.
