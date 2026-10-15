# Post-hoc candidate identity audit

No new calls, repairs or rescoring. All 24 executable wrong outputs came from inverse seeds and exactly matched all eight initial seed outputs.

| Model | Wrong outputs | Same seed outputs | Same hash | Same stripped text | Same AST | Changed AST |
|---|---:|---:|---:|---:|---:|---:|
| deepseek | 8 | 8 | 0 | 0 | 1 | 7 |
| glm-flash | 16 | 16 | 0 | 0 | 3 | 13 |

AST comparison ignores position attributes and comments; it is a syntax comparison, not a proof of equivalence on all inputs. Twenty outputs changed syntax trees yet retained the seed's wrong numerical behavior on probes. Four retained the syntax tree but changed text. Correct seeds had two invalid-length failures, both GLM, and no inverse numerical output. Because inverse seed and briefing coincide, the audit cannot distinguish numerical seed retention from competing-specification choice.
