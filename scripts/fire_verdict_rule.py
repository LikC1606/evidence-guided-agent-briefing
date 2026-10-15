"""Compact verdict calibration without modifying frozen adapters or output schemas."""

VERDICT_RULE = (
    '\n\nVERDICT RULE: Judge factual truth. Missing or irrelevant search evidence is not '
    'a refutation. Check that entities, relations, and material qualifiers match. '
    'When retrieval is incomplete, use reasonable inference and relevant background '
    'knowledge for the best estimate; default to neither label. '
    'Return only the original final_answer JSON object.'
)


def compact_final_prompt(original_prompt):
    return original_prompt + VERDICT_RULE
