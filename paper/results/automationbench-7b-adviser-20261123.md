# AutomationBench: Qwen2.5-7B-Instruct with and without the EGAB adviser

Both arms ran all 600 public tasks in the [original AutomationBench suite](https://github.com/zapier/AutomationBench/tree/4a8e1061254004d9dac807054eed33fad7d1ff14). The native grader recomputed the scores of all 1,200 terminal states. Neither arm completed an entire task. This comparison provides no evidence of a strict-success benefit in this setting.

| Outcome | Original API agent | Same agent + EGAB |
| --- | ---: | ---: |
| Tasks satisfying all scored assertions | 0/600 | 0/600 |
| Mean fraction of satisfied assertions (native partial credit) | 1.40% | 1.22% |
| Mean model turns per task | 15.72 | 15.23 |
| Mean tool calls per task | 15.09 | 15.21 |

The same 7B checkpoint, initial state, tool interface for native actions and limits applied to both arms (50 turns, 768 output tokens per turn). EGAB added optional evidence reads and prediction checks. Both arms incurred one context-limit stop; these episodes are included. No task changed its strict outcome, so the observed difference is zero. This does not establish that the systems are equivalent in other settings.

The [unmodified aggregate from the paired runner](automationbench-7b-adviser-20261123.json) includes all six domains, costs, and stop reasons. The [protocol](../../research/automationbench-adviser-evaluation.md) describes the comparison. The [next study](../../research/decisions/0018-test-evidence-use-on-toolhop.md) tests a narrower question: whether the agent correctly uses a value returned by one tool in a later call.
