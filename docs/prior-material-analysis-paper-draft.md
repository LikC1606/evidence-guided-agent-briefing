# When Does Prior Knowledge Help an Agent?

## Actionability, Falsifiability, and Feedback Compatibility

### Abstract

Prior material is increasingly supplied to language-model Agents through
retrieval, memory, demonstrations, procedural instructions, and expert advice.
Yet access to more information does not imply better decisions. We propose an
analytical framework that treats prior material as a decision intervention: it
changes the Agent's initial route preference and must remain defeasible when
public evidence disagrees. We distinguish prior content from its rendering and
from subsequent feedback, and classify prior material by task locality,
actionability, falsifiability, provenance, freshness, context cost, and leakage
risk. A literature synthesis across retrieval-augmented generation, tool-using
Agents, reflection, memory management, and human automation bias yields eight
testable propositions. The framework predicts that task-local, actionable, and
falsifiable material is most useful when a task has decision headroom and
reliable feedback, while generic, stale, overlong, or highly authoritative
material can cause anchoring, overload, and harmful following. We use EGAB
development results as motivating and boundary evidence, especially the finding
that evidence-equivalent prose can match or exceed structured rendering. We
conclude with an outcome-blind protocol for separating content, structure,
feedback, and headroom effects in future Agent studies.

### 1. Introduction

Language-model Agents increasingly perform tasks as sequential loops: they
select an action, observe a result, update a working state, and choose another
action under a finite budget. Retrieval systems, memory modules, tool calls,
reflection prompts, and expert instructions all provide information around this
loop. These interventions are often described as adding knowledge or context,
but such descriptions conceal an important distinction. A document can be
available to an Agent without changing what it does, while a short instruction
can change the first action, the choice of a discriminating test, or the point at
which the Agent abandons a failing route.

This paper asks when prior material improves an Agent's decisions and when it
creates new failure modes. We define prior material as information supplied
before a decision that may change the Agent's action policy. The definition
excludes hidden answers and evaluator details, which are oracle information
rather than legitimate task priors. It also separates prior material from
post-action feedback and from memories created by the Agent during execution.

Our main claim is that prior value depends less on information quantity than on
the relationship between information and action. A useful prior is local to the
task, tells the Agent what to do and what to check, exposes a rival or falsifier,
and can be withdrawn when public evidence contradicts it. This claim connects
direct Agent research on retrieval, tool feedback, reflection, and memory with
adjacent work on advice-taking and automation bias.

The paper makes four contributions. First, it provides a taxonomy of prior roles
from declarative facts to procedural, mechanistic, negative, and meta-control
knowledge. Second, it gives a decision-intervention model that separates content,
format, and feedback effects. Third, it states propositions about actionability,
falsifiability, context cost, task headroom, and harmful following. Fourth, it
defines an outcome-blind validation protocol that keeps the legal action space,
budget, and evaluator matched across conditions.

### 2. Research Questions

We study five questions:

1. Which properties of prior material predict useful Agent actions?
2. Through which action and feedback mechanisms does prior material matter?
3. Does structured rendering add value beyond equivalent prose?
4. When does a prior become harmful, ignored, stale, or answer-leaking?
5. How do task headroom, feedback reliability, context limits, and verification
   complexity moderate prior value?

### 3. Claim Boundary

This paper is an analytical framework, not a claim that EGAB or structured cards
universally improve Agent endpoint performance. Human automation-bias studies are
used as adjacent evidence and not as direct proof about LLM Agents. Existing
repository results are treated as motivating and boundary evidence; they do not
constitute a confirmatory multi-task efficacy study.

### 4. Related Work

#### 4.1 Retrieval, tools, and feedback

Retrieval-augmented generation makes external information available without
changing the model's parametric weights, while preserving a path to source
updates and provenance (Lewis et al., 2020). ReAct makes the relationship between
information and action explicit: the Agent alternates reasoning with external
actions that gather evidence. Reflexion and Self-Refine show that textual
feedback can alter later outputs, but Self-Refine also makes a useful distinction
between generic feedback and feedback that names a concrete action and a
concrete object to change. CRITIC and related work further suggest that an
external tool or evaluator is more useful for correction than unsupported
internal self-critique.

These results motivate treating a prior as an action proposal with a check, not
as a document whose usefulness is inferred from its length. They also imply that
the source of the corrective signal must be recorded: a prior that is only
repeated by the same model is not equivalent to one tested by an independent
environment.

#### 4.2 Memory and context

Agent memory systems separate information storage from information use. MemGPT
explicitly treats the context window as a constrained memory resource, while Lost
in the Middle shows that the location of relevant evidence within a long context
can affect whether the model uses it. These results explain why an apparently
complete briefing can fail: the relevant card may be misplaced, drowned in
irrelevant material, or retrieved without the conditions that made it valid.

#### 4.3 Provenance and human advice

RARR demonstrates that attribution and correctness are distinct objectives. A
source-linked statement can remain unsupported or wrong after a citation is
attached. Human decision-support research provides a related risk model. Reviews
of automation bias link over-reliance to trust, workload, task complexity, and
verification difficulty, while advice-taking studies show that perceived advisor
quality changes how much advice is accepted. We use these findings to motivate
the propositions about anchoring and verification burden, but retain a strict
boundary: human reliance findings are analogical evidence until tested directly
with Agents.

### 5. A Prior as a Decision Intervention

We define prior material as information supplied before an Agent's decision that
may change its policy over the legal action space. A prior is not the same as a
task description, a post-action observation, or a hidden evaluator. The smallest
useful unit is a card with eight fields:

```text
claim | applies_when | action | expected_observation
rival | check | falsifier | source_and_uncertainty
```

The `applies_when` field prevents broad advice from being used outside its
regime. The `action` and `check` fields make the advice operational. The rival
and falsifier fields make it defeasible. Source and uncertainty fields allow the
Agent or evaluator to separate evidence quality from confidence of expression.

This contract preserves the legal action space. A card can increase the priority
of an action, but it cannot remove an action that the native Agent could have
chosen. A contradiction changes the card state from active to inconclusive,
contradicted, retired, or abstained; it does not silently rewrite the original
source evidence.

### 6. Failure Modes

The framework treats prior harm as a first-class outcome.

**Anchoring and automation bias.** The Agent repeats a prior-backed route after
public evidence has weakened it, or treats a confident source as a reason to stop
checking.

**Context competition.** The relevant instruction is present but loses attention
to longer or more recent material.

**Verification burden.** The prior is difficult to test, so the Agent accepts it
without an affordable discriminating observation.

**Staleness and transfer mismatch.** The source is correct in a different version,
dataset regime, or tool environment.

**False provenance.** A citation or source hash gives the appearance of support
without entailing the operational claim.

**Capability floor or ceiling.** The task is too hard for any arm to use the
material, or already solved by the native Agent, leaving no headroom.

**Oracle leakage.** The prior reveals a hidden answer, evaluator path, or target
value and turns a guidance intervention into an information leak.

### 7. Analytical Propositions

**P1 (locality and headroom).** Prior gains should be largest when the task has
route uncertainty, measurable public feedback, and sufficient capability
headroom.

**P2 (actionability).** Cards with an explicit action and check should change
behavior more often than descriptive background text of similar length.

**P3 (falsifiability).** Cards with a rival and falsifier should have lower
post-contradiction repetition than cards expressing an unqualified recommendation.

**P4 (content versus rendering).** With information, length, and visibility
matched, structured rendering should not be expected to outperform equivalent
prose unless it lowers selection cost or improves updating.

**P5 (non-monotonic quantity).** Additional material has diminishing or negative
returns when retrieval noise, context competition, or verification cost exceeds
its marginal decision value.

**P6 (external feedback).** Reliable external observations should correct a wrong
prior more reliably than intrinsic self-correction without an external signal.

**P7 (quality-signaling risk).** Confident or prestigious sources can increase
adoption of an incorrect prior, especially under high verification complexity.

**P8 (defeasibility).** A prior with explicit demotion, retirement, and abstention
states should reduce harm while preserving useful early guidance.

### 8. EGAB as a Boundary Case

The repository's DS-1000 results provide a useful content/format contrast. The
structured EGAB arm and its evidence-equivalent prose control reached the same
incumbent on all 68 evaluated problems in one comparison. In the stronger EGAB-2
comparison, the prose control reached 68/68 while the structured arm reached
67/68. These observations are consistent with a content effect but do not
establish a general causal law.

The BixBench screen, where all arms solved one of eight questions, and the
SciBench nine-problem pilot, where the base arm solved all nine before the other
arms were run, provide complementary floor and ceiling cases. Together they
motivate reporting task headroom as a moderator rather than selecting only tasks
where a prior appears promising.

### 9. Validation Protocol

The future validation should use matched tasks, models, seeds, tools, evaluators,
action spaces, retry policies, and budgets. It should separate four staged
questions:

1. **Content:** none, generic background, task-local declarative, actionable and
   falsifiable, and misleading priors.
2. **Rendering:** prose versus structured cards with matched information and
   approximate token budget.
3. **Feedback:** objective, masked, and shuffled or noisy public feedback.
4. **Context:** controlled changes to length, position, redundancy, and retrieval.

The primary estimands are content effect, structure effect, and feedback effect.
Process metrics should include first-action quality, prior-use rate,
contradiction-to-pivot latency, post-contradiction repetition, invalid actions,
and search waste. Endpoint quality is secondary unless the task has verified
headroom. Every run must retain a sealed trace and an explicit exclusion reason.

### 10. Review and Coding Protocol

The literature review is organized around four questions rather than around
paper titles: how prior information enters an Agent, which part of the decision
process it changes, what feedback can correct it, and how it fails. Candidate
sources are retained only when the body of the paper supports a finding about
one of these questions. Search results and titles are treated as discovery
signals, not evidence.

Each source is coded with the following fields:

```text
prior role | intervention point | task and feedback regime
observed mechanism | failure mode | measurement | transfer boundary
evidence class | direct locator
```

Evidence is divided into direct Agent evidence, adjacent human decision-support
evidence, repository development evidence, and proposed theoretical claims. The
first two classes are not pooled. In particular, human automation-bias findings
are used to formulate risk hypotheses, not to establish an LLM-Agent effect.

### 11. Estimands and Measurements

Let `Y` denote a task-native endpoint and `M` a process metric. The paper
separates three effects:

```text
content effect   = E[Y | task-local content] - E[Y | no prior]
structure effect = E[Y | structured rendering] - E[Y | prose rendering]
feedback effect  = E[Y | objective feedback] - E[Y | masked feedback]
```

The same contrasts are computed for first-action quality, prior-use rate,
contradiction-to-pivot latency, post-contradiction repetition, invalid actions,
and search waste. A positive endpoint delta without a corresponding change in
the proposed process metric is treated as mechanism-inconclusive. A process
improvement without endpoint improvement is reported as workflow evidence, not
endpoint superiority.

Harm is measured separately:

```text
harm(P) = loss after an incorrect or contradicted prior
           - loss under the matched no-prior condition
```

This prevents recovery from a bad recommendation from being counted as evidence
that the recommendation was beneficial.

### 12. Limitations

The framework does not identify a universal scalar quality score for prior
material. The proposed dimensions can interact, and their relative weights may
depend on the task and evaluator. Textual priors also leave an interpretation
layer between the source and the action, so a source-grounded card is not a
guarantee that the Agent will use the intended meaning.

The direct Agent literature is concentrated in language, coding, embodied, and
benchmark settings. The human advice literature provides useful mechanisms for
over-reliance but is not a substitute for Agent-specific experiments. Finally,
the current EGAB evidence is development evidence: it shows why content,
feedback, and headroom should be separated, but it does not establish the
general propositions.

### 13. Conclusion

Prior material should be evaluated as a reversible intervention on an Agent's
decision process. The relevant question is not whether the Agent received more
information, but whether the information changed a legal action in a useful,
verifiable, and recoverable way. This perspective makes it possible to study
content, format, feedback, and harm as separate factors and provides a stricter
basis for designing future Agent experiments.
