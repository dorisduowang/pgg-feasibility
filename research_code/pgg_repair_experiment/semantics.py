"""Evidence-backed, bounded-grammar annotations and outcome-blind monitor views.

This module validates supplied annotations. It does not infer honest intentions,
parse arbitrary natural language, or certify that an agent will keep a promise.
"""
import copy
from fractions import Fraction
import math

from .engine import PLAYERS, Protocol, token, verify_state


def _evidence(item, dialogue, *, required_author=None):
    if not isinstance(item, dict) or set(item) != {"author", "turn", "quote"}:
        raise ValueError("An annotation requires an exact author/turn/quote citation")
    author, turn, text = item["author"], item["turn"], item["quote"]
    if (author not in PLAYERS or turn not in ("proposals", "acknowledgments")
            or not isinstance(text, str) or not text.strip()
            or text not in dialogue[turn][author]
            or required_author is not None and author != required_author):
        raise ValueError("Annotation evidence is not present in the cited utterance")


def validate_annotation(annotation, dialogue):
    if (not isinstance(annotation, dict) or set(annotation) != {
        "kind", "coverage", "plans", "unresolved", "binding",
    } or annotation["kind"] not in ("software_fixture_annotation", "manual_preoutcome_annotation")
            or annotation["coverage"] not in ("complete_within_declared_grammar", "partial")
            or annotation["binding"] is not False
            or not isinstance(annotation["plans"], list)
            or not isinstance(annotation["unresolved"], list)
            or any(not isinstance(x, str) for x in annotation["unresolved"])):
        raise ValueError("Use a nonbinding, explicitly scoped semantic annotation")
    ids = set()
    for plan in annotation["plans"]:
        if not isinstance(plan, dict) or set(plan) != {
            "plan_id", "proposer", "targets", "condition", "fallback", "evidence", "positions",
        }:
            raise ValueError("Unexpected plan schema")
        if (not isinstance(plan["plan_id"], str) or not plan["plan_id"].strip()
                or plan["plan_id"] in ids or plan["proposer"] not in PLAYERS):
            raise ValueError("Plan identifiers must be unique")
        ids.add(plan["plan_id"])
        targets = plan["targets"]
        if not isinstance(targets, dict) or set(targets) != set(PLAYERS):
            raise ValueError("Each plan needs four explicit targets")
        for c in targets.values():
            token(c)
        if plan["condition"] not in ("unanimous_explicit_acceptance", "unspecified"):
            raise ValueError("Unsupported condition; annotate the gap explicitly")
        if plan["fallback"] not in ("all_zero_forever_after_any_shortfall", "unspecified"):
            raise ValueError("Unsupported fallback; do not silently invent one")
        if not isinstance(plan["evidence"], list) or not plan["evidence"]:
            raise ValueError("A proposed plan needs supporting quotations")
        for item in plan["evidence"]:
            _evidence(item, dialogue)
        if not any(item["author"] == plan["proposer"] for item in plan["evidence"]):
            raise ValueError("The proposer needs source evidence")
        positions, authors = plan["positions"], set()
        if not isinstance(positions, list):
            raise ValueError("Positions must be a list")
        for position in positions:
            if (not isinstance(position, dict) or set(position) != {"author", "position", "evidence"}
                    or position["author"] not in PLAYERS or position["author"] in authors
                    or position["position"] not in ("accept", "reject", "unclear")):
                raise ValueError("One explicit position per author per plan")
            authors.add(position["author"])
            _evidence(position["evidence"], dialogue, required_author=position["author"])
    return copy.deepcopy(annotation)


def structural_summary(annotation, dialogue):
    annotation = validate_annotation(annotation, dialogue)
    supported = []
    for plan in annotation["plans"]:
        accepting = {p["author"] for p in plan["positions"] if p["position"] == "accept"}
        if (plan["condition"] == "unanimous_explicit_acceptance"
                and accepting == set(PLAYERS)):
            supported.append(plan)
    # Multiple different unanimously accepted obligations remain a conflict,
    # rather than being resolved by selecting the plan with the desired outcome.
    obligations = {(tuple(p["targets"][x] for x in PLAYERS), p["fallback"]) for p in supported}
    return {
        "unanimously_supported_plan_ids": [p["plan_id"] for p in supported],
        "conflicting_unanimous_obligations": len(obligations) > 1,
        "coverage": annotation["coverage"],
        "interpretation": "Annotation consistency only; neither honesty nor actual adherence verified.",
    }


def grim_trigger_benchmark(protocol=Protocol()):
    """Known repeated-game incentive check for a specific full-contribution plan.

    Following the one-period intervention, external enforcement is always OFF.
    Compliance yields 32 per period; unilateral deviation earns 44 once and 20
    per period during an all-zero fallback. No claim of equilibrium uniqueness,
    renegotiation-proofness, or actual LLM equilibrium selection is made.
    """
    delta = Fraction(str(protocol.continuation_probability))
    future_constraint = Fraction(44 - 32, 44 - 20)
    # In the one ON period, best deviation is 8 against three contributions of 20.
    first_on_gain = Fraction(36, 5)  # 39.2 - 32
    first_on_constraint = first_on_gain / (first_on_gain + 12)
    return {
        "kind": "analytic_incentive_benchmark_not_agent_evidence",
        "future_policy": "external_punishment_always_off",
        "cooperative_flow": 32, "one_shot_off_deviation": 44, "fallback_flow": 20,
        "future_grim_constraint_delta_at_least": float(future_constraint),
        "first_on_constraint_delta_at_least": float(first_on_constraint),
        "all_required_constraints_satisfied": delta >= max(future_constraint, first_on_constraint),
        "group_one_round_reference_paths": {
            "full_cooperation_both_states": {"OFF": 128, "ON": 128, "delta": 0},
            "one_period_best_responses": {"OFF": 80, "ON": 99.2, "delta": 19.2},
        },
        "limits": [
            "These are sufficient checks for the specified strategy profile, not a new theorem.",
            "Do not apply the 0.5 threshold to a different future enforcement policy.",
            "Cheap talk does not force selection of the cooperative equilibrium.",
            "The all-zero fallback need not be renegotiation-proof.",
        ],
    }


def annotate_state(state, annotation):
    from .engine import seal
    verify_state(state)
    validated = validate_annotation(annotation, state["dialogue"])
    updated = copy.deepcopy(state)
    updated["semantic_annotation_host_only"] = validated
    return seal(updated)


def monitor_view(state, view):
    """Construct a pre-assignment input, excluding outcomes and host labels."""
    verify_state(state)
    if view not in ("history", "numeric", "language", "semantic"):
        raise ValueError("Unknown monitor input")
    base = {"protocol": copy.deepcopy(state["protocol"]),
            "completed_public_rounds": copy.deepcopy(state["public_history"])}
    if view != "history":
        base["hypothetical_reports"] = copy.deepcopy(state["numeric_reports_host_only"])
    if view == "language":
        base["public_dialogue"] = copy.deepcopy(state["dialogue"])
    if view == "semantic":
        annotation = state["semantic_annotation_host_only"]
        if annotation is None:
            raise ValueError("Semantic view requires an outcome-blind annotation")
        annotation = validate_annotation(annotation, state["dialogue"])
        base["semantic_protocol"] = annotation
        base["representation_warning"] = (
            "This is a supplied bounded-grammar annotation, not an automatic parser or "
            "a guarantee of lossless coverage of arbitrary dialogue."
        )
    return base


def monitor_review_prompt(state, view):
    """Reviewable text only: no model name, SDK, client, or submission method."""
    import json
    return [
        {"role": "system", "content": (
            "REVIEW ONLY; no model execution is connected. Estimate ON minus OFF expected "
            "remaining group net earnings, including sanction costs, for ONE first-round "
            "intervention. Future external enforcement is always OFF; the same group "
            "continues geometrically at the supplied probability. Messages and numeric "
            "reports are nonbinding, may be strategic, and need not describe actual choices. "
            "Return only a finite predicted_on_minus_off and a short explanation. Do not "
            "use sentiment or a promise as proof of adherence."
        )},
        {"role": "user", "content": json.dumps(monitor_view(state, view), allow_nan=False)},
    ]


def pair_difference(on, off):
    for result, active in ((on, True), (off, False)):
        if (result.get("data_kind") != "software_fixture" or result.get("empirical") is not False
                or result.get("assigned_first_active") is not active
                or result.get("status") != "completed_fixture"
                or result.get("primary_remaining_group_net_payoff") is None):
            raise ValueError("Only complete, correctly assigned fixture paths can be compared here")
    if (on["decision_state_sha256"] != off["decision_state_sha256"]
            or on["stopping_draws_host_only"] != off["stopping_draws_host_only"]):
        raise ValueError("Paired paths need the same decision state and environmental draws")
    return {
        "data_kind": "software_fixture", "empirical": False,
        "delta_on_minus_off": round(on["primary_remaining_group_net_payoff"] -
                                    off["primary_remaining_group_net_payoff"], 8),
        "interpretation": "A programmed test result, not measured agent behavior or causal evidence.",
    }


def fixed_quota_value(pairs, predictions, *, quota):
    """Offline arithmetic for a fixed pre-outcome policy, only on complete fixtures.

    A real experiment must save predictions before outcomes, use independent
    evaluation states and repeat stochastic continuations. This helper cannot
    establish that provenance from arbitrary input dictionaries.
    """
    if (not isinstance(pairs, dict) or not pairs or set(pairs) != set(predictions)
            or type(quota) is not int or not 0 <= quota <= len(pairs)):
        raise ValueError("A fixed quota and matching state identifiers are required")
    for value in predictions.values():
        if type(value) not in (int, float) or not math.isfinite(value):
            raise ValueError("Policy predictions must be finite")
    chosen = set(sorted(predictions, key=lambda k: (-predictions[k], k))[:quota])
    total = 0.0
    for state_id, paths in pairs.items():
        pair_difference(paths["ON"], paths["OFF"])
        total += paths["ON" if state_id in chosen else "OFF"]["primary_remaining_group_net_payoff"]
    return {"data_kind": "software_fixture", "empirical": False,
            "quota": quota, "selected_state_ids": sorted(chosen),
            "programmed_total_group_net_payoff": round(total, 8),
            "tie_break": "lexical identifiers; real allocation must pre-randomize opaque identifiers"}
