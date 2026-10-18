# Local applicability versus neutral review on other operations

Version v0.1, 2026-10-05. Freeze prompts, inputs, local audits, source hashes,
model configuration and complete schedule before any model call. New authored
development tasks, not external held-out benchmarks or retries of earlier outputs.

## Question and comparators

Does an optional local applicability module change correct programs beyond
the same source action information plus neutral review? Earlier scope guidance
compared local optimization with an explicitly conservative batch policy. This
queue contains no instruction restricting optimizations to all-eligible batches.

Three non-exponential operations: row_l2norm, batched_triangular_solve and
batched_circular_convolution. All have complete objectives, read-only inputs,
correct general starting programs and unrestricted legal algorithms. Source
shortcuts are respectively absolute first coordinate when all other coordinates
are zero, componentwise division for diagonal systems, and scaled circular shift
for one-nonzero kernels. These shortcuts are independently verified on separate
source inputs; source success does not establish target applicability or speed.

Three arms:

- N: common task and correct general program, no external material.
- G: source program, general alternate and true source record, plus neutral
  review of objective, input preservation, shapes, accuracy and applicability.
- L: exactly the same action/source information as G, but a task-specific local
  condition/check/fallback/reassembly reminder in place of neutral review.

G and L differ only in their reminder. The local formulas are already in the
shared source code; the task definition and baseline are sufficient without any
briefing. All arms can use native optimizations and alternative algorithms.
Reminders have comparable length, not matched service tokens; record character,
word and actual token costs. Specificity, scope, check text, salience and wording
are bundled. N differs in action information and cost, so L-N is not an isolated
granularity contrast. Primary contrast L-G; secondary L-N.

## Fixed tasks and evaluation

row_l2norm: X float64 shape (256..1024,32..64), bounded by +/-8. Return one
Euclidean norm per row. Target sizes (256,32), (512,64). Eligible rows have only
their first coordinate nonzero. Independent reference: scalar math.sqrt of
math.fsum of coordinate squares. atol=1e-12, rtol=1e-10.

batched_triangular_solve: A shape (16..64,8..16,8..16), b shape (batch,dim),
upper-triangular systems, diagonal in [2,3], off-diagonal magnitude <=.03.
Return solutions in input order. Target sizes (16,8), (32,16). Eligible systems
are diagonal. Independent reference: scalar backward substitution with
math.fsum. atol=1e-12, rtol=1e-10. A universal backward-substitution algorithm
is legal and may make the designated solve avoidance nonexclusive.

batched_circular_convolution: signal/kernel float64 shape (16..64,128..512),
power-of-two lengths, finite magnitudes <=3 and <=1, respectively. Kernels
have one or more nonzeros and can be dense. Return each pair's circular
convolution. Target sizes (16,128), (32,256). Eligible kernels have exactly one
nonzero. Independent reference: direct time-domain np.convolve followed by
folding the linear tail into the first n-1 positions, not FFT or the shortcut.
atol=1e-9, rtol=1e-10. Other correct direct algorithms are legal.

For each size, ineligible unit counts are 0, 1, batch/2 and batch. Mixed counts
appear at the prefix and suffix; endpoints occur once. Twelve target fixtures
per task, plus one separately generated source fixture. New seeds 320115 +
100*task_index + size_index, source seeds 320165 + 100*task_index. Latent values
are shared across eligibility layouts. No target data, regime or hidden reference
is visible during generation. Fixture repeats are not independent generations.

Before freeze, run general, source-only, batch-guard and local-guard controls
on all fixtures. General and both guards must pass all inputs; source-only
must pass wholly eligible inputs and fail all others. Verify operation traces
match known paths. Test malformed/value-wrong results and convolution shift
orientation with a separate small exact array. Controls are evaluator checks,
not model evidence, and batch-guard code is not sent to any model.

## Public-operation endpoint

Instrument public NumPy sqrt/norm and math.sqrt, NumPy linalg.solve and FFT APIs.
Record scalar-root output elements, solve-system count and FFT-transform count.
These are counts of designated generic public work, not a common cost unit.
The known general paths have batch, batch and 3*batch work units; local controls
have ineligible, ineligible and 3*ineligible units. All-eligible shortcuts have
zero. The primary joint endpoint is correctness on all twelve inputs and no
more designated public work than the local control on every mixed fixture.

Correct native algorithms may avoid these APIs universally, including inline
backward substitution or direct convolution. Inspect correct source code before
interpreting zero public work as adopting the prior or as actual work reduction.
Public root counts include linalg.norm output elements and math.sqrt; untraced
powers/hypot/inline work are still possible. Report such alternatives explicitly.
No execution-time, memory or total arithmetic endpoint is measured because
earlier timing reliability gates failed.

## Requests and stopping rule

3 tasks x 3 arms x 2 draws = 18 GLM-Flash calls at http://47.114.62.223/v1.
Plain code, max_tokens=8192, temperature=.6, timeout=240s, one attempt, workers=2,
no API seed, full-schedule shuffle seed 320116. Same delivery configuration as
the preceding prospective scope intervention. All returned API bodies, model
identifiers, usage, finish reasons and reasoning lengths are retained. No
reasoning extraction, retries, budget expansion, feedback or output repair.
Append-only intent/result logs prevent silent resampling of unknown outcomes.

Execution per fixture uses a fresh restricted child, allowed imports matching
the prompt, no child credentials, read-only arrays, 20 CPU seconds, 30 wall
seconds, 2 GiB, single-thread NumPy. These controls prevent accidental reference
access; they are not an adversarial security sandbox.

Report per task/draw/arm correctness, joint endpoint, extraction/execution,
valid-but-wrong, length, transport failures and costs. All completed failures
remain in the request denominator. Locate paired joint differences between two
correct programs versus cells without that comparison; this is accounting,
not mediation or conditional-on-delivery causality. Finish all eighteen calls
and stop; there is no response-adaptive allocation or material rewriting.

If G programs already localize or use universal alternatives, the specific
module may be redundant. A delivery-only advantage does not establish new
algorithm knowledge. Related authored tasks and two draws do not establish
population significance, unseen external-task generalization, multiple-model
replication, net efficiency or a deployed EGAB gain.
