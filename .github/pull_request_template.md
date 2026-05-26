## Summary

- 

## Changed artifacts or contracts

- [ ] No artifact contract change
- [ ] `policy_ir.json`
- [ ] `agent_brief.md`
- [ ] route trajectory audit
- [ ] valid-run curation
- [ ] failure diagnosis
- [ ] schemas

## Claim-boundary checks

- [ ] GPT-only review is labeled `proxy review`
- [ ] No current-ablation endpoint results are used to regenerate the same treatment brief
- [ ] Benchmark-specific assumptions are not hard-coded into generic scripts or `SKILL.md`
- [ ] Matched-seed/equal-budget requirements are preserved for endpoint claims

## Validation

```bash
pytest -q tests
```
