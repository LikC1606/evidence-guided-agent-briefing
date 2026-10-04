# DS-1000 replication: committed run vs independent re-run

Same three seeds and the same 72 sampled problems; 6 problems are excluded symmetrically because they repeatedly hit backend read timeouts in at least one arm. Two runs give 132 paired observations per arm for the pooled contrasts.

| arm | original pass@1 | original pass@budget | re-run pass@1 | re-run pass@budget |
|---|---|---|---|---|
| base | 56/66 | 58/66 | 56/66 | 61/66 |
| free_text | 57/66 | 62/66 | 60/66 | 62/66 |
| prior | 57/66 | 63/66 | 58/66 | 62/66 |
| feedback | 55/66 | 63/66 | 55/66 | 64/66 |
| free_text_feedback | 58/66 | 64/66 | 56/66 | 61/66 |
| egab | 59/66 | 64/66 | 59/66 | 65/66 |
| free_text_v2 | 56/66 | 66/66 | 61/66 | 65/66 |
| egab_v2 | 59/66 | 65/66 | 60/66 | 66/66 |

## Pooled paired contrasts (132 paired observations, exact sign test)

| contrast | pass@1 | pass@budget |
|---|---|---|
| structure: EGAB-2 protocol vs matched prose: egab_v2 vs free_text_v2 | 8W/6L/118T p=0.7905 | 1W/1L/130T p=1.0 |
| structure: round-2 EGAB vs round-2 prose: egab vs free_text_feedback | 8W/4L/120T p=0.3877 | 4W/0L/128T p=0.125 |
| structure: round-2 structured vs prose, no feedback: prior vs free_text | 5W/7L/120T p=0.7744 | 1W/0L/131T p=1.0 |
| content: enriched prose vs round-2 prose: free_text_v2 vs free_text | 8W/8L/116T p=1.0 | 7W/0L/125T p=0.0156 |
| content: EGAB-2 vs round-2 EGAB: egab_v2 vs egab | 5W/4L/123T p=1.0 | 3W/1L/128T p=0.625 |
| EGAB-2 vs the round-2 prose control: egab_v2 vs free_text_feedback | 10W/5L/117T p=0.3018 | 7W/1L/124T p=0.0703 |
| round-2 prose control vs base: free_text_feedback vs base | 8W/6L/118T p=0.7905 | 7W/1L/124T p=0.0703 |
| round-2 EGAB vs base: egab vs base | 9W/3L/120T p=0.146 | 10W/0L/122T p=0.002 |
| EGAB-2 vs base: egab_v2 vs base | 10W/3L/119T p=0.0923 | 12W/0L/120T p=0.0005 |
| enriched prose vs base: free_text_v2 vs base | 13W/8L/111T p=0.3833 | 12W/0L/120T p=0.0005 |

pass@budget agreement between runs: base 63/66, free_text 66/66, prior 65/66, feedback 65/66, free_text_feedback 63/66, egab 65/66, free_text_v2 65/66, egab_v2 65/66
