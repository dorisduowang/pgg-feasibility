"""Proposed next-round language extension, without a live game runner."""
import math

from language_measure import bind_calibration
from payoffs import next_active as history_next_active


def _number(value, name):
    if type(value) not in (int, float) or not math.isfinite(value) or value < 0:
        raise ValueError(f"{name} must be a finite nonnegative number")
    return float(value)


def group_language_score(message_scores):
    # Score each current message against the previous round, then take the maximum.
    if not isinstance(message_scores, (list, tuple)) or len(message_scores) != 4:
        raise ValueError("Exactly four message scores are required")
    return max(_number(value, "Message score") for value in message_scores)


def next_policy_state(actions, t, institution, *, score=None, threshold=None):
    # This function only sets next-round status and never settles the current round.
    history_activation = history_next_active(actions, t)
    if institution not in ("none", "history", "history_language"):
        raise ValueError("Unknown institution")
    eligible = 3 <= t <= 14
    history_warning = 10 - min(actions) >= 3
    score = None if score is None else _number(score, "Language score")
    if institution == "history_language":
        threshold = _number(threshold, "Frozen language threshold")
        if t >= 2 and score is None:
            raise ValueError("A missing language score cannot silently become no warning")
    elif threshold is not None:
        threshold = _number(threshold, "Shadow threshold")
    language_warning = None if score is None or threshold is None else score > threshold
    if institution == "none":
        active = False
    elif institution == "history":
        active = history_activation
    else:
        active = eligible and (history_warning or language_warning is True)
    return {"round": t, "institution": institution, "eligible": eligible,
            "history_warning": history_warning, "language_warning": language_warning,
            "language_score": score, "threshold": threshold, "next_active": bool(active)}


def bind_language_policy(scorer, calibration, fingerprints, *, evaluation_groups):
    # Only a compatible, disjoint calibration artifact can supply a real threshold.
    return bind_calibration(scorer, calibration, fingerprints, evaluation_groups=evaluation_groups)
