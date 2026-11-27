"""Pure independent complete-policy ledger/total/inference audit. No file or API IO."""
from copy import deepcopy
from decimal import Decimal
from fractions import Fraction
import hashlib
from itertools import product
import json
import math

TAU = 4.620724508132623
T95_DF5 = 2.570581835636314
INSTITUTIONS = {"H": "history", "HL": "history_language"}


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def numeric(value):
    require(type(value) in (int, float) and math.isfinite(value), "Nonfinite/nonnumeric value")
    return value


def close(actual, expected, label="value"):
    if isinstance(expected, dict):
        require(isinstance(actual, dict) and set(actual) == set(expected), label + ": keys differ")
        for key in expected: close(actual[key], expected[key], label + "." + key)
    elif isinstance(expected, list):
        require(isinstance(actual, list) and len(actual) == len(expected), label + ": vector differs")
        for i, value in enumerate(expected): close(actual[i], value, label + f"[{i}]")
    elif type(expected) in (bool, str) or expected is None:
        require(type(actual) is type(expected) and actual == expected, label + ": type/value differs")
    else:
        require(abs(numeric(actual) - float(expected)) <= 1e-7, label + ": number differs")


def tenth(value):
    numeric(value)
    exact = Decimal(str(value)) * 10
    nearest = exact.to_integral_value()
    require(abs(exact - nearest) <= Decimal("0.000001"), "Payoff outside tenth-token lattice")
    return int(nearest)


def independent_ledger(contributions, active):
    require(isinstance(contributions, list) and len(contributions) == 4
            and all(type(v) is int and 0 <= v <= 20 for v in contributions), "Illegal actions")
    require(type(active) is bool, "Active state must be boolean")
    c = list(contributions)
    q = [max(0, 10 - v) // 3 if active else 0 for v in c]
    send = [sum(q) - qi for qi in q]
    fine = [9 * qi for qi in q]
    base10 = [200 - 10 * ci + 4 * sum(c) for ci in c]
    net10 = [b - 10 * s - 10 * f for b, s, f in zip(base10, send, fine)]
    return {"contributions": c, "punishment_active": active,
        "total_contribution": sum(c), "sanction_levels": q, "sender_costs": send,
        "recipient_fines": fine, "base_payoffs": [v / 10 for v in base10],
        "net_payoffs": [v / 10 for v in net10], "group_enforcement_cost": 12 * sum(q),
        "group_net_payoff": sum(net10) / 10}


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":"),
        allow_nan=False).encode()).hexdigest()


def audit_calibration_registration(source, registered, new_ids, source_file_sha256):
    require(isinstance(source_file_sha256, str) and len(source_file_sha256) == 64
            and all(c in "0123456789abcdef" for c in source_file_sha256), "Source byte hash required")
    for artifact in (source, registered):
        payload = {k: v for k, v in artifact.items() if k != "calibration_id"}
        require(artifact["calibration_id"] == digest(payload), "Calibration ID does not bind full artifact")
        require(artifact["kind"] == "development_calibration" and artifact["quantile"] == .95
                and artifact["estimator"] == "linear" and artifact["threshold"] == TAU,
                "Calibration family/threshold changed")
    immutable = lambda x: {k: v for k, v in x.items() if k not in ("prospective_groups", "calibration_id")}
    close(immutable(registered), immutable(source), "unchanged calibration evidence")
    expected_prospective = set(source["prospective_groups"]) | set(new_ids)
    require(len(new_ids) == len(set(new_ids)) == 12
            and not set(new_ids).intersection(source["prospective_groups"])
            and set(registered["prospective_groups"]) == expected_prospective
            and len(registered["prospective_groups"]) == len(expected_prospective)
            and not set(registered["calibration_groups"]).intersection(new_ids),
            "New evaluation ID registration is incomplete or overlaps development")
    return {"registration_only_verified": True, "source_file_sha256": source_file_sha256,
        "parent_calibration_id": source["calibration_id"], "registered_calibration_id": registered["calibration_id"],
        "changed_fields": ["prospective_groups", "calibration_id"],
        "threshold_and_all_development_evidence_unchanged": True,
        "source_file_bytes_must_also_be_checked_by_frozen_file_audit": True}


def audit_registration_source_bytes(source_bytes, plan):
    """Pure byte-hash check for caller's already read original calibration file."""
    require(type(source_bytes) is bytes, "Original artifact bytes required")
    registration = plan["calibration_registration"]
    expected = registration.get("source_file_sha256", registration.get("source_artifact_sha256"))
    require(hashlib.sha256(source_bytes).hexdigest() == expected, "Original calibration byte hash changed")
    expected_artifact = plan.get("source_calibration", registration.get("source"))
    close(json.loads(source_bytes), expected_artifact, "source bytes/full original calibration")
    return {"original_calibration_byte_hash_verified": True, "source_file_sha256": expected}


def analyze(plan, games):
    """Require all 12 fresh complete games; return observed primary irrespective of sign."""
    assignments = plan["groups"]
    require(isinstance(assignments, list) and len(assignments) == 12, "Twelve assigned groups required")
    by_id = {row["group_id"]: row for row in assignments}
    require(len(by_id) == 12 and set(games) == set(by_id),
            "Incomplete assigned study; complete-case primary is forbidden")
    blocks = plan["block_order"]
    require(len(blocks) == len(set(blocks)) == 6 and {r["block_id"] for r in assignments} == set(blocks),
            "Six preassigned blocks required")
    order = plan["group_execution_order"]
    require(len(order) == 12 and set(order) == set(by_id), "Frozen execution order differs")
    for i, block in enumerate(blocks):
        rows = [r for r in assignments if r["block_id"] == block]
        require(len(rows) == 2 and {r["arm"] for r in rows} == {"H", "HL"}
                and len({r["slot_id"] for r in rows}) == 2
                and set(order[2*i:2*i+2]) == {r["group_id"] for r in rows}, "Invalid block/slot assignment")
    require(plan["max_generation_calls"] == 2160, "Fixed 2160-call design changed")
    for key, expected in {"public_reference": 10, "history_gap": 3, "threshold": TAU}.items():
        close(plan[key], expected, "fixed policy " + key)
    fixture_flags = [g.get("software_fixture") for g in games.values()]
    require(all(type(v) is bool for v in fixture_flags) and len(set(fixture_flags)) == 1,
            "Missing/mixed fixture labels")
    fixture = fixture_flags[0]
    registration = plan.get("calibration_registration")
    require(isinstance(registration, dict), "Transparent calibration registration proof required")
    proof = audit_calibration_registration(
        plan.get("source_calibration", registration.get("source")),
        plan.get("registered_calibration", registration.get("registered")),
        list(by_id), registration.get("source_file_sha256", registration.get("source_artifact_sha256")))
    close(registration.get("parent_calibration_id", registration.get("source_artifact_id")),
        proof["parent_calibration_id"], "parent ID")
    registered_id = proof["registered_calibration_id"]
    rows, totals10 = [], {}
    for gid in order:
        game, assigned = games[gid], by_id[gid]
        arm, institution = assigned["arm"], assigned["institution"]
        require(institution == INSTITUTIONS[arm], "Arm/institution mismatch")
        for field, expected in {"game_id": gid, "group_id": gid, "block_id": assigned["block_id"],
            "arm": arm, "institution": institution, "status": "protocol_completed", "completed_rounds": 15}.items():
            close(game[field], expected, "complete assigned game " + field)
        require(len(game["rounds"]) == 15, "Incomplete 15-round trajectory")
        close(game["calibration_id"], registered_id if arm == "HL" else None, "game calibration")
        events = [e for e in game["host_only_events"] if e.get("event") == "policy_check"]
        require(len(events) == 15 and {e["round"] for e in events} == set(range(1, 16)),
                "Exactly one saved policy check per round required")
        event_by_t = {e["round"]: e for e in events}
        cumulative10, active = [0, 0, 0, 0], False
        active_rounds, extra_origins = [], []
        sumc = sender = recipient = total10 = 0
        for t, record in enumerate(game["rounds"], 1):
            require(type(record["round"]) is int and record["round"] == t, "Round order differs")
            require(set(record["messages"]) == {"P1", "P2", "P3", "P4"}
                and all(type(v) is str and 1 <= len(v.split()) <= 40 for v in record["messages"].values()),
                "Missing/invalid actual public messages")
            actual = independent_ledger(record["contributions"], active)
            close(record["ledger"], actual, "independent integer-tenth round ledger")
            cumulative10 = [old + tenth(value) for old, value in zip(cumulative10, actual["net_payoffs"])]
            close(record["cumulative_net_earnings"], [v / 10 for v in cumulative10], "cumulative ledger")
            policy = event_by_t[t]
            eligible, h = 3 <= t <= 14, min(actual["contributions"]) <= 7
            message_scores = policy["message_scores"]
            score, lang = None, None
            if arm == "HL" and t >= 2:
                require(isinstance(message_scores, list) and len(message_scores) == 4
                        and all(numeric(v) >= 0 for v in message_scores), "Missing/invalid actual language scores")
                score = max(message_scores)
                lang = score > TAU
            else:
                require(message_scores is None, "Unexpected language score in H or round1")
            following = eligible and (h or (arm == "HL" and lang is True))
            for field, expected in {"round": t, "institution": institution, "eligible": eligible,
                "history_warning": h, "language_warning": lang, "language_score": score,
                "threshold": TAU if arm == "HL" else None, "next_active": bool(following),
                "calibration_id": registered_id if arm == "HL" else None}.items():
                close(policy[field], expected, "saved policy route " + field)
            close(record["punishment_active_next"], bool(following), "next state")
            if active: active_rounds.append(t)
            if eligible and arm == "HL" and lang is True and not h: extra_origins.append(t)
            sumc += sum(actual["contributions"])
            sender += sum(actual["sender_costs"])
            recipient += sum(actual["recipient_fines"])
            total10 += tenth(actual["group_net_payoff"])
            active = bool(following)
        close(game["individual_cumulative_net_payoffs"], [v / 10 for v in cumulative10], "individual total")
        close(game["group_cumulative_net_payoff"], total10 / 10, "15-round primary total")
        require(total10 == sum(cumulative10) == 12000 + 6 * sumc - 10 * (sender + recipient),
                "Independent complete-game accounting identity failed")
        totals10[gid] = total10
        rows.append({"game_id": gid, "block_id": assigned["block_id"], "arm": arm,
            "institution": institution, "group_net_15": total10 / 10,
            "individual_net_15": [v / 10 for v in cumulative10],
            "total_contribution": sumc, "mean_contribution_per_player_round": sumc / 60,
            "sender_cost_total": sender, "recipient_loss_total": recipient,
            "actual_total_deduction": sender + recipient, "active_rounds": active_rounds,
            "active_count": len(active_rounds), "active_frequency_eligible_rounds": len(active_rounds) / 12,
            "extra_language_activation_origins": extra_origins,
            "extra_language_activation_frequency": len(extra_origins) / 12})
    differences, block_results = [], []
    for block in blocks:
        ids = {r["arm"]: r["group_id"] for r in assignments if r["block_id"] == block}
        difference = Fraction(totals10[ids["HL"]] - totals10[ids["H"]], 10)
        differences.append(difference)
        block_results.append({"block_id": block, "H_game_id": ids["H"], "HL_game_id": ids["HL"],
            "H_net_15": totals10[ids["H"]] / 10, "HL_net_15": totals10[ids["HL"]] / 10,
            "difference_HL_minus_H": float(difference)})
    average = sum(differences, Fraction(0)) / 6
    variance = sum((v - average) ** 2 for v in differences) / 5
    sd, se = math.sqrt(float(variance)), math.sqrt(float(variance) / 6)
    randomization_values = [sum((sign * value for sign, value in zip(signs, differences)), Fraction(0)) / 6
                           for signs in product((-1, 1), repeat=6)]
    exceed = sum(abs(value) >= abs(average) for value in randomization_values)
    sign = "positive" if average > 0 else "negative" if average < 0 else "zero"
    return {"schema_version": 1, "complete_independent_audit": True,
        "software_fixture": fixture,
        "data_kind": "SOFTWARE_FIXTURE_NOT_RESEARCH_DATA" if fixture else "FRESH_RANDOMIZED_COMPLETE_POLICY_PILOT",
        "new_model_or_scorer_calls_by_analysis": 0, "calibration_registration_audit": proof,
        "groups": rows, "block_results": block_results, "independent_block_differences": 6,
        "mean_difference_HL_minus_H": float(average), "observed_difference_sign": sign,
        "descriptive": {"block_SD": sd, "block_SE": se,
            "block_difference_range": [float(min(differences)), float(max(differences))]},
        "exploratory_t_interval": {"confidence_level": .95, "df": 5, "critical": T95_DF5,
            "lower": float(average) - T95_DF5 * se, "upper": float(average) + T95_DF5 * se,
            "small_sample_model_dependent_not_power_guarantee": True,
            "zero_observed_SD_is_not_proof_of_population_precision": sd == 0},
        "appendix_sharp_null_randomization": {"label_flip_assignments": 64,
            "two_sided_including_ties_exceedances": exceed, "p_value": exceed / 64,
            "assumes_equal_probability_within_block_label_swap_and_no_interference": True,
            "not_a_completion_or_expansion_gate": True},
        "primary_pilot_completed_regardless_of_sign": True,
        "confirmatory_power_or_publication_claim": False, "automatic_expansion_authorized": False,
        "old_pilot_pooled": False, "fixed_ON_or_structured_superiority_identified": False,
        "source_prompt_transport_and_model_identity_require_separate_frozen_audit": True}
