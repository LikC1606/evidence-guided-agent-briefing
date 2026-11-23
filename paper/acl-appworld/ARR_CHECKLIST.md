# ARR Responsible NLP form notes

Use these notes to fill out the
[Responsible NLP form](https://aclrollingreview.org/responsibleNLPresearch/).
Paper references use headings that also appear in the review PDF.

The [ACL 2027 call for papers](https://2027.aclweb.org/calls/main/)
sets January 4, 2027 (23:59 AoE) as the final ARR submission deadline.
Papers committed to ACL 2027 are also considered for Findings if the
main conference does not select them. The local review package contains an
anonymous PDF plus separate software and evidence archives. Submit the
long paper in the LLM Agents for NLP track with a dedicated Limitations
section and at most eight pages through the conclusion.

[ARR submission rules](https://aclrollingreview.org/cfp) require accurate
OpenReview profiles for the authors and service contributor. A qualified
service contributor guarantees review subject to the other submission
requirements. Papers without a qualifying contributor enter a lottery.
The contributor registration and Responsible NLP form are due within 48
hours of the submission deadline. These submission steps require the
authors' own details and commitments.

| Item | Answer and location |
| --- | --- |
| A1 | Yes. Limitations explains the single benchmark and seed, how the gap detector can miss or overreport gaps, and how service scheduling can change results. |
| A2 | Yes. Ethical considerations covers incorrect actions and sandboxed evaluation. Limitations describes failures the mechanism cannot prevent. |
| B | We use AppWorld and ten released checkpoints. We supply code and paired aggregate evidence. |
| B1 | Yes. Evaluation, the two small checkpoint appendices and the references identify AppWorld and the checkpoints. The reproduction guide specifies revisions, images and package versions. |
| B2 | Yes. The supplement and reproduction guide state artifact terms, including separate distribution conditions for AppWorld's protected assets. |
| B3 | Yes. Evaluation specifies the official task splits and intended simulation setting. Limitations discloses selected test trajectory inspection after the earlier automatic reads policies were frozen. The supplement is for controlled experiments on the simulated apps. |
| B4 | We use the official benchmark with fictitious users and perform no new collection or offensive content screening. Ethical considerations and the supplement describe the isolated execution and use of aggregate outputs without task identifiers. |
| B5 | Yes. Evaluation identifies the English AppWorld tasks. The introduction describes the simulated application domain and the cited benchmark paper documents its construction. |
| B6 | Yes. Evaluation gives the splits used. Table 1 gives tasks and scenarios. |
| C | We run inference, native evaluation and fixed reply replays. |
| C1 | The paper gives model sizes and hardware and estimates allocated H200 time for recorded rollout windows in Inference compute. An exact total covering earlier exploration is unavailable. |
| C2 | Yes. Agent, Evaluation and the reproduction guide specify prompts, model settings, gates and budgets. The protocol describes development on Dev before the complete test comparisons. |
| C3 | Yes. The paper reports paired 95% scenario bootstrap intervals and keeps Dev results visible. It also reports independent Qwen3.5-4B rollouts at the same seed on both complete test splits. The intervals capture variation across scenarios within each recorded service configuration and seed. |
| C4 | Yes. Evaluation and the reproduction guide describe the native AppWorld evaluator, versions, settings and project code. |
| D | No new participant study or annotator data. We consume the official benchmark. |
| E and E1 | Yes. Acknowledgements describes AI assistance in implementation, analysis, literature retrieval and writing. |
