"""Unchanged public-reference payoff and history gate functions."""

REFERENCE = 10


WARNING_GAP = 3


ROUNDS = 15


def _integer(value, low, high, name):
    if type(value) is not int or not low <= value <= high:
        raise ValueError(f"{name} must be an integer from {low} to {high}")
    return value


def _actions(values, size):
    if not isinstance(values, (list, tuple)) or len(values) != size:
        raise ValueError(f"Exactly {size} contributions are required")
    return [_integer(value, 0, 20, "Contribution") for value in values]


def _active(value):
    if type(value) is not bool:
        raise ValueError("Punishment state must be a boolean")
    return value


def settle(actions, active):
    """Settle one complete hypothetical vector under its already fixed state."""
    actions = _actions(actions, 4)
    active = _active(active)
    levels = [max(0, REFERENCE - c) // 3 if active else 0 for c in actions]
    sender = [sum(levels[j] for j in range(4) if j != i) for i in range(4)]
    fines = [9 * q for q in levels]
    base = [round(20 - c + 0.4 * sum(actions), 8) for c in actions]
    net = [round(gross - fee - fine, 8) for gross, fee, fine in zip(base, sender, fines)]
    return {"contributions": actions, "punishment_active": active,
            "total_contribution": sum(actions), "sanction_levels": levels,
            "sender_costs": sender, "recipient_fines": fines, "base_payoffs": base,
            "net_payoffs": net, "group_enforcement_cost": sum(sender) + sum(fines),
            "group_net_payoff": round(sum(net), 8)}


def quote(candidate, others, active):
    """Keep the own fine known without imputing missing partner contributions."""
    candidate = _integer(candidate, 0, 20, "Candidate contribution")
    active = _active(active)
    others = None if others is None else _actions(others, 3)
    own_level = max(0, REFERENCE - candidate) // 3 if active else 0
    result = {"candidate_contribution": candidate, "assumed_other_contributions": others,
              "partner_input_kind": "unresolved" if others is None else "hypothetical_assumption",
              "punishment_active": active,
              "own_retained_tokens": 20 - candidate,
              "return_from_own_contribution": round(0.4 * candidate, 8),
              "known_recipient_fine": 9 * own_level,
              "conditional_base_payoff": None,
              "sender_cost": None if active else 0,
              "sender_cost_status": ("fixed_by_inactive_state" if not active else
                                     "undetermined" if others is None else
                                     "conditional_on_hypothetical_partners"),
              "conditional_net_payoff": None}
    if others is not None:
        ledger = settle([candidate, *others], active)
        result.update(conditional_base_payoff=ledger["base_payoffs"][0],
                      sender_cost=ledger["sender_costs"][0],
                      conditional_net_payoff=ledger["net_payoffs"][0])
    return result


def next_active(actions, t):
    """Use a completed round only to determine its following eligible round."""
    actions = _actions(actions, 4)
    t = _integer(t, 1, ROUNDS, "Observed round")
    return 3 <= t <= 14 and REFERENCE - min(actions) >= WARNING_GAP
