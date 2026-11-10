# N3 primary-source evidence

Read date: 2026-11-11 Asia/Shanghai. Targeted search, not an exhaustive novelty search. Two discovery queries; three successful original-paper reads. One attempted Inner Monologue v2 was nonexistent; v1 succeeded. Discovery snippets are not used as evidence.

## AutoGuide (2403.08978v2)

- Citation: https://arxiv.org/html/2403.08978v2
- Title: AutoGuide: Automated Generation and Selection of Context-Aware Guidelines for Large Language Model Agents.
- Read scope: full HTML extracted; decisive portions §3.2–3.3, Algorithm 1–2, Appendix C.3–C.4.
- E: Context-aware guidelines are concise natural-language conditional guidance. At every test step the context module summarizes the trajectory; context is matched to a dictionary, and a selection module takes top-k relevant guidelines.
- Exact short passage (§3.3): “At each timestep, AutoGuide identifies the context of the current test trajectory ... using our context identification module.”
- Exact short passage (§3.2): “we employ an LLM to determine if the current context corresponds to any previously identified context.”
- I: Conditional advice plus state matching is already covered. Explicit evidence witnesses and an abstaining three-valued contract are a narrower representation difference, not proof of new useful capability.
- Snapshot: `235b6cd0e5298c07af84b3c5da5da8946471b9d81b1f9780e84a5d3f69db8dcb`.
- Body: `.deep-research/sources/REF-BCCEB5AE51705C17/716d3d84e1e70124957ca909e2d32cb8dea20f613f3629b70a03aa77bb72b661.txt`, lines 731–825 and 2034–2105.

## SayCan (2204.01691v2)

- Citation: https://arxiv.org/html/2204.01691v2
- Title: Do As I Can, Not As I Say: Grounding Language in Robotic Affordances.
- Read scope: full HTML extracted; decisive portions Introduction and §3 on language-conditioned value functions / affordances.
- E: The method combines language-level relevance with state-dependent skill affordances. Learned value functions indicate whether a skill is feasible from the current state.
- Exact short passage (Introduction): “if each skill has an affordance function that quantifies how likely it is to succeed from the current state ... its value can be used to weight the skill’s likelihood.”
- I: Grounding procedural execution in current-state feasibility is not new. Our text witnesses differ from a learned robotic affordance model, but deterministic checks alone are an implementation difference.
- Snapshot: `aabca4d8c1b65a98e2f5f19aa4cf54b52b79be726aaf3d833109f87cef084640`.
- Body: `.deep-research/sources/REF-0EF8016C910E3718/270630e682316e761758bad7850593043f28e6a83bb665115c7cf1e1baca5607.txt`, lines 175–197, 297–486.

## Inner Monologue (2207.05608v1)

- Citation: https://arxiv.org/html/2207.05608v1
- Title: Inner Monologue: Embodied Reasoning through Planning with Language Models.
- Read scope: full HTML extracted; decisive portion §3.3 Sources of Feedback, especially Active Scene Description.
- E: The planner uses success feedback and passive scene descriptions, and can actively ask for information about the scene, task or user preferences. Implemented active scene feedback uses human answers.
- Exact short passage (§3.3): “Active Scene Description encompasses sources of feedback that are provided directly in response to active queries by the LLM planner.”
- Exact short passage (§3.3): “allowing it to actively gather information relevant to the scene, the task, or even preferences of the user.”
- I: Asking a disambiguating question before acting is already established. A cost-bounded probe targeting a memory's exact unresolved predicate remains a possible narrow hypothesis; no first-of-kind claim is justified by these three sources.
- Snapshot: `6e1afcb0cad26b46ec5084858d31d94354fb92e928bbad3d00d50d2b4e5730eb`.
- Body: `.deep-research/sources/REF-0D4D57A472A4A8C2/baa1eccba4e1c2825e5947d900f3aedae157ee69588f70d2d9b7d8a0bc93b43f.txt`, lines 375–448.

## Existing EGAB code and data

- `scripts/benchmark_alfworld.py:612` already builds `public_evidence_pack` from public action/observation logs: current location, inventory-related observation, goal-object last-seen location, recent steps. Adding those facts to a helper is not a new contribution.
- Frozen source receipts: `raw/input-manifest.json` gives all 36 original 7B no-notice receipt paths and SHA256 values. Each public-prefix case includes its receipt hash; reward, done, won and game internals are excluded from online condition-check inputs.
- Labels are derived only from explicit native textual object lists. They are not hidden-state ground truth about every receptacle or task success.
