# N1 primary-source evidence

All three sources were read in full-text extraction through the deep-research CLI on 2026-11-11 Asia/Shanghai. The claims below use the indicated sections, not search snippets. This is a directed nearest-work check, not proof of worldwide priority.

| Source | Direct evidence (E) | Implication for N1 (I) |
| --- | --- | --- |
| [SAG: Selective Critique for Cost-Aware LLM Agents in Long-Horizon Decision Making](https://arxiv.org/html/2610.07335v1), §3.2–3.3, Algorithm 1 | An ambiguity gate invokes critique; the critic recommends an admissible action. §3.3: "If the critic output cannot be parsed as an admissible action, SAG falls back to the actor’s top-1 action under qt." | Advice-to-action scheduling, restricted action sets and fallback already exist. Adding an ask limit or an action fallback is not a standalone method innovation. |
| [The Intervention Paradox: Accurate Failure Prediction in Agents Does Not Imply Effective Failure Prevention](https://arxiv.org/html/2602.03338), introduction eqs. 1–4, appendix F–G, pp. 14 | Defines recovery versus disruption. Appendix F: "An intervention cascade occurs when an intervention increases the likelihood of subsequent interventions within the same episode." Reports budget exhaustion preventing final-answer emission. Appendix G explicitly discusses rollback loops. | "Intervention can induce loops and prevent completion" is already known, including disruption–recovery analysis. EGAB must isolate a narrower optional-consultation affordance and recovery mechanism rather than claim the general phenomenon as new. |
| [Quantifying Language Models’ Sensitivity to Spurious Features in Prompt Design](https://arxiv.org/html/2310.11324v2), abstract, §1–3 | Meaning-preserving formatting changes can produce large performance swings; sensitivity persists across size, more examples and instruction tuning. FORMATSPREAD samples plausible formats. | A notice-position effect replicated in 7B/14B is insufficient as a new general finding. Closure must be compared with removing the notice and other matched formatting changes, not only the broken tail prompt. |

Source snapshots:

- SAG: `REF-F99AA5FB0090CA33`; snapshot `6de300ae3b4fb3a90abadd8a9d0245715a92aba74b430a88d0099024d77accbb`; text SHA256 `ca38875e47db321d35afa22d5ee533abd877762c2e6b20df1edf5aa85e66951b`.
- Intervention Paradox: `REF-253C0CA3B2247EA6`; snapshot `653d2a9e972bce1f763bd7f077f303875269c8f0feee1e19578b6393090bd246`; text SHA256 `bdbe4ce252b3838c314e9d5959b0b2b2fc71a3da2e60dad5589b1adb74f21103`.
- Sclar et al.: `REF-AEC9BCB6402E8D18`; snapshot `84d7564ad0463e8cb4e90aec89db0c046825e4d4292bf7620eb281141fee4221`; text SHA256 `134f8306f3fe54e848c8b7868a9a43fd6f4a55f9b502d91d74dc85da702a0819`.

Full local snapshots and read events are under `literature/.deep-research/`. The SAG metadata did not contain a matching literal "fallback" because the text says "falls back"; that paragraph was then directly read from the saved full text. No false negative was inferred from the initial term miss.
