"""Opt-in repairs; frozen FIRE/EGAB v1 and v2 are never modified."""
from __future__ import annotations


FINAL_CALIBRATION = (
    '\n\nFINAL VERDICT CALIBRATION:\n'
    'Judge whether the statement is factually true, not whether this search has proved it. '
    'Assess the retrieved evidence as supported, refuted, or insufficient. '
    'Insufficient evidence is distinct from refutation and does not determine either binary label. '
    'Use relevant passages, reasonable inference, and your background knowledge to make the '
    'best factual estimate when retrieval is incomplete. Check entity, relation, and qualifiers. '
    'Do not default to False because a matching quote is absent; do not default to True either. '
    'Return one JSON object with evidence_status (supported/refuted/insufficient) and '
    'final_answer (True/False). No search action is allowed at this mandatory final step.'
)


def calibrated_final_prompt(original_prompt):
    """Separate public-evidence assessment from the benchmark's required binary estimate."""
    return original_prompt + FINAL_CALIBRATION
