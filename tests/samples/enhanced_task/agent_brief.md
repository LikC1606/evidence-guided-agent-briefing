# Agent Brief: Efficient Attention for 8k+ Contexts

## Route summary

policy_ir.json specifies two ranked routes leveraging typed evidence:

1. **Sliding window attention** (priority 1, score 0.84)
   - Supported by E003 (Mistral sliding window)
   - Implemented via E005 (FlashAttention v3)
   - 50% compute reduction for 8k-32k contexts

2. **KV cache compression** (priority 2, score 0.68)
   - Limited by E002 (linear attention instability)
   - Constrained by E004 (sparse pattern degradation)
   - Fallback if sliding window fails

## Pivot strategy

If attention_sw is rejected after 3 steps, pivot to attention_kv.
If attention_kv shows no improvement after 2 rounds or GPU hours exhausted, abstain.