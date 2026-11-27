"""Pure, saved-record analysis for the fixed reference-inheritance study.

This module never imports a scorer, transport, model or API client.  It checks
the original payoff ledger with ``settle`` and consumes saved local scores.
No fixture is research evidence.  Input adapters and file integrity checks are
the runner's responsibility; the public functions below do not read run trees.

Producer schema (ON/OFF keys are case-insensitive)::

    {"data_kind": "native_agent_rounds" | "software_fixture_not_data",
     "block_id": str, "producer_role": "L" | "Y",
     "round13": round_record, "p14": .1 | .9 | 1,
     "language_score13": float,  # optional, required to audit L's p14
     "references": {"L": {"branches14": {
         "ON": {"round14": round_record, "language_score": float,
                "history_warning": bool, "q15": .1 | .9 | 1,
                "branches15": {"ON": round_record, "OFF": round_record}},
         "OFF": ...}}, "Y": ...}}

Round records use the existing engine's contributions, punishment_active and
ledger fields. Contributions may also be a P1..P4 dictionary.  A supplied
ledger must match every field of the unchanged settle() result. Unsupported
branches must be absent, rather than represented by a zero payoff.
"""

from __future__ import annotations

import importlib.util
import math
from pathlib import Path
from typing import Any, Mapping, Sequence


_payoff_path = Path(__file__).resolve().parent.parent / "pgg_main_experiment" / "payoffs.py"
_spec = importlib.util.spec_from_file_location("_inheritance_original_payoffs", _payoff_path)
assert _spec and _spec.loader
_payoffs = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_payoffs)
settle = _payoffs.settle

THRESHOLD = 4.620724508132623
P_LOW = .1
P_HIGH = .9
PLAYERS = ("P1", "P2", "P3", "P4")
ROLES = ("L", "Y")
KINDS = {"native_agent_rounds", "software_fixture_not_data"}
TOLERANCE = 1e-7


def _direction(value: float) -> int:
    return 0 if abs(value) <= TOLERANCE else (1 if value > 0 else -1)


def _number(value: Any, label: str) -> float:
    if type(value) not in (int, float) or not math.isfinite(value):
        raise ValueError(f"{label} must be a finite number")
    return float(value)


def _close(actual: Any, expected: Any, label: str) -> None:
    if isinstance(expected, dict):
        if not isinstance(actual, dict) or actual.keys() != expected.keys():
            raise ValueError(f"{label}: ledger keys differ")
        for key in expected:
            _close(actual[key], expected[key], f"{label}.{key}")
    elif isinstance(expected, (list, tuple)):
        if not isinstance(actual, (list, tuple)) or len(actual) != len(expected):
            raise ValueError(f"{label}: vector length differs")
        for i, value in enumerate(expected):
            _close(actual[i], value, f"{label}[{i}]")
    elif type(expected) in (bool, str) or expected is None:
        if type(actual) is not type(expected) or actual != expected:
            raise ValueError(f"{label}: value differs")
    elif not math.isclose(_number(actual, label), expected, rel_tol=0, abs_tol=TOLERANCE):
        raise ValueError(f"{label}: numeric value differs")


def _probability(value: Any, label: str) -> float:
    value = _number(value, label)
    if value not in (P_LOW, P_HIGH, 1.0):
        raise ValueError(f"{label}: probability must be .1, .9 or 1 under the frozen rule")
    return value


def _score(value: Any, label: str) -> float:
    if isinstance(value, (list, tuple)):
        if len(value) != 4:
            raise ValueError(f"{label}: exactly four saved message scores required")
        values = [_number(v, label) for v in value]
        if any(v < 0 for v in values):
            raise ValueError(f"{label}: NLL cannot be negative")
        return max(values)
    value = _number(value, label)
    if value < 0:
        raise ValueError(f"{label}: NLL cannot be negative")
    return value


def routing_probability(score: Any, history_warning: bool) -> float:
    """Fixed strict-threshold rule; the public history gate always takes priority."""
    score = _score(score, "score")
    if type(history_warning) is not bool:
        raise ValueError("history_warning must be boolean")
    return 1.0 if history_warning else (P_HIGH if score > THRESHOLD else P_LOW)


def _branches(value: Any, probability: float, label: str) -> dict[str, Any]:
    if not isinstance(value, Mapping):
        raise ValueError(f"{label}: branches must be a mapping")
    if any(not isinstance(key, str) for key in value):
        raise ValueError(f"{label}: branch labels must be ON/OFF")
    normalized = {key.upper(): branch for key, branch in value.items()}
    if len(normalized) != len(value):
        raise ValueError(f"{label}: duplicate case-normalized branch")
    expected = {"ON"} if probability == 1 else {"ON", "OFF"}
    if set(normalized) != expected:
        raise ValueError(f"{label}: branches differ from positive-probability support {sorted(expected)}")
    return normalized


def audit_round(record: Mapping[str, Any], active: bool, round_number: int) -> dict[str, Any]:
    """Return a freshly settled ledger and verify any supplied stored ledger."""
    if not isinstance(record, Mapping):
        raise ValueError("round record must be a mapping")
    if "round" in record and (type(record["round"]) is not int or record["round"] != round_number):
        raise ValueError(f"Expected round {round_number}")
    stated = record.get("punishment_active", record.get("sanction_active"))
    if stated is not None and (type(stated) is not bool or stated != active):
        raise ValueError("Round punishment state differs from the supported branch")
    actions = record["contributions"]
    if isinstance(actions, Mapping):
        if set(actions) != set(PLAYERS):
            raise ValueError("Exactly P1..P4 contributions required")
        actions = [actions[player] for player in PLAYERS]
    ledger = settle(actions, active)
    if "ledger" in record:
        _close(record["ledger"], ledger, f"round{round_number}.ledger")
    if "payoffs" in record:
        payoffs = record["payoffs"]
        if isinstance(payoffs, Mapping):
            if set(payoffs) != set(PLAYERS):
                raise ValueError("Exactly P1..P4 payoffs required")
            payoffs = [payoffs[player] for player in PLAYERS]
        _close(payoffs, ledger["net_payoffs"], f"round{round_number}.payoffs")
    return ledger


def _weighted(values: Mapping[str, Any], probability: float) -> Any:
    """Do not access or impute an absent zero-probability branch."""
    on = values["ON"]
    if probability == 1:
        return on
    off = values["OFF"]
    if isinstance(on, list):
        return [probability * a + (1 - probability) * b for a, b in zip(on, off)]
    return probability * on + (1 - probability) * off


def evaluate_producer(record: Mapping[str, Any]) -> dict[str, Any]:
    """Audit one frozen producer checkpoint and its two donor-reference worlds.

    Returns actual net values, donor L-minus-Y primary contrast, per-person
    values, and equilibrium benchmarks labelled as benchmarks. No source or
    policy selection, model loading, file writing, or result filtering occurs.
    """
    kind = record.get("data_kind")
    if kind not in KINDS:
        raise ValueError("Explicit data_kind is required; fixtures are not research evidence")
    role, block_id = record.get("producer_role"), record.get("block_id")
    if role not in ROLES or not isinstance(block_id, str) or not block_id:
        raise ValueError("Nonempty block_id and producer_role L/Y are required")
    if set(record["references"]) != set(ROLES):
        raise ValueError("Each frozen producer needs both donor-reference worlds L and Y")
    ledger13 = audit_round(record["round13"], True, 13)
    history13 = min(ledger13["contributions"]) <= 7
    p14 = _probability(record["p14"], "p14")
    if (history13 and p14 != 1) or (role == "L" and p14 == 1 and not history13):
        raise ValueError("Own round13 history forces ON; L has no other probability-one route")
    score13 = None
    if "language_score13" in record:
        score13 = _score(record["language_score13"], "language_score13")
        if role == "L":
            _close(p14, routing_probability(score13, history13), "L.p14")
    worlds = {}
    flip_diagnostics = []
    for donor in ROLES:
        world = record["references"][donor]
        branches14 = _branches(world["branches14"], p14, f"{donor}.branches14")
        values14, individual14, audited14 = {}, {}, {}
        for active14, node in branches14.items():
            ledger14 = audit_round(node["round14"], active14 == "ON", 14)
            gate = min(ledger14["contributions"]) <= 7
            if type(node.get("history_warning")) is not bool or node["history_warning"] != gate:
                raise ValueError("Saved history_warning disagrees with actual round14 contributions")
            score = _score(node["language_score"], "language_score")
            q15 = _probability(node["q15"], "q15")
            _close(q15, routing_probability(score, gate), "q15 from actual history and saved score")
            terminals = _branches(node["branches15"], q15, f"{donor}.{active14}.branches15")
            ledgers15 = {state: audit_round(r, state == "ON", 15) for state, r in terminals.items()}
            w15 = {state: ledger["group_net_payoff"] for state, ledger in ledgers15.items()}
            u15 = {state: ledger["net_payoffs"] for state, ledger in ledgers15.items()}
            continuation = _weighted(w15, q15)
            continuation_person = _weighted(u15, q15)
            value = ledger14["group_net_payoff"] + continuation
            personal = [a + b for a, b in zip(ledger14["net_payoffs"], continuation_person)]
            _close(sum(personal), value, "per-person round14+15 sum")
            values14[active14], individual14[active14] = value, personal
            equilibrium = (ledger14["contributions"] == ([8] * 4 if active14 == "ON" else [0] * 4)
                           and all(ledger["contributions"] == ([8] * 4 if state == "ON" else [0] * 4)
                                   for state, ledger in ledgers15.items()))
            audited14[active14] = {"ledger14": ledger14, "language_score": score,
                "threshold_margin": score - THRESHOLD, "history_warning": gate,
                "q15": q15, "ledgers15": ledgers15, "expected_net_round14_15": value,
                "individual_expected_net_round14_15": personal,
                "last_two_round_equilibrium_observed": equilibrium,
                "benchmark_expected_net_round14_15": 179.2 + (19.2 * q15 if active14 == "ON" else 0),
                "language_has_routing_margin": not gate}
            if not gate:
                flipped_q = P_LOW if q15 == P_HIGH else P_HIGH
                weight14 = p14 if active14 == "ON" else 1 - p14
                change = weight14 * (flipped_q - q15) * (w15["ON"] - w15["OFF"])
                flip_diagnostics.append({"donor_reference": donor, "current_state14": active14,
                    "threshold_margin": score - THRESHOLD, "original_q15": q15,
                    "flipped_q15": flipped_q, "delta_V_under_one_crossing": change,
                    "diagnostic_only": True,
                    "interpretation": "Saved terminal actions fixed; routing-only structural counterfactual, not new behavior."})
        total = ledger13["group_net_payoff"] + _weighted(values14, p14)
        individual = [a + b for a, b in zip(ledger13["net_payoffs"], _weighted(individual14, p14))]
        _close(sum(individual), total, "per-person three-round sum")
        benchmark = ledger13["group_net_payoff"] + 179.2 + 19.2 * p14 * audited14["ON"]["q15"]
        worlds[donor] = {"V_actual": total, "individual_V_actual": individual,
            "benchmark_V": benchmark, "actual_minus_benchmark": total - benchmark,
            "benchmark_uses_actual_W13": True,
            "last_two_round_equilibrium_observed": all(n["last_two_round_equilibrium_observed"] for n in audited14.values()),
            "branches14": audited14}
    delta = worlds["L"]["V_actual"] - worlds["Y"]["V_actual"]
    return {"data_kind": kind, "block_id": block_id, "producer_role": role,
        "fixture_not_research_evidence": kind == "software_fixture_not_data",
        "W13_actual": ledger13["group_net_payoff"], "ledger13": ledger13,
        "history_warning13": history13, "language_score13": score13, "p14": p14,
        "worlds": worlds, "delta_ref_L_minus_Y": delta,
        "individual_delta_ref_L_minus_Y": [a-b for a, b in zip(worlds["L"]["individual_V_actual"], worlds["Y"]["individual_V_actual"])],
        "one_crossing_diagnostics": flip_diagnostics,
        "scope": "Controlled donor-reference contrast at this frozen recipient checkpoint; not a natural indirect effect."}


def summarize_blocks(records: Sequence[Mapping[str, Any]], expected_blocks: int = 4) -> dict[str, Any]:
    """Fixed-sample descriptive summary with blocks as independent units.

    All fixed blocks and both recipient roles must be present. Primary block
    value is the equal-weight mean of the two within-recipient reference
    effects. The role-by-reference interaction is secondary. Leave-one-block-
    out and single-crossing checks describe fragility; neither selects data.
    """
    if type(expected_blocks) is not int or expected_blocks < 2:
        raise ValueError("expected_blocks must be an integer >=2")
    evaluated = [evaluate_producer(record) for record in records]
    if len({r["data_kind"] for r in evaluated}) != 1:
        raise ValueError("Never combine fixtures and actual data")
    grouped: dict[str, dict[str, Any]] = {}
    for row in evaluated:
        group = grouped.setdefault(row["block_id"], {})
        if row["producer_role"] in group:
            raise ValueError("Duplicate producer role within a block")
        group[row["producer_role"]] = row
    if len(grouped) != expected_blocks or any(set(g) != set(ROLES) for g in grouped.values()):
        raise ValueError("Fixed-sample summary requires every block and exactly one L/Y producer pair")
    blocks = []
    for bid, group in sorted(grouped.items()):
        live, yoked = group["L"], group["Y"]
        if not yoked["history_warning13"]:
            _close(yoked["p14"], live["p14"], f"{bid}.yoked exposure")
        dL, dY = live["delta_ref_L_minus_Y"], yoked["delta_ref_L_minus_Y"]
        blocks.append({"block_id": bid, "delta_recipient_L": dL, "delta_recipient_Y": dY,
            "primary_equal_weight_delta_ref": (dL + dY) / 2,
            "secondary_policy_by_reference_interaction": dL - dY,
            "yoked_exposure_mismatch": yoked["p14"] != live["p14"],
            "p14_L": live["p14"], "p14_Y": yoked["p14"]})
    n = len(blocks)
    primary = sum(b["primary_equal_weight_delta_ref"] for b in blocks) / n
    secondary = sum(b["secondary_policy_by_reference_interaction"] for b in blocks) / n
    leave_one = [{"omitted_block_id": b["block_id"],
                  "mean_primary_remaining": (n * primary - b["primary_equal_weight_delta_ref"]) / (n - 1)}
                 for b in blocks]
    fragility = []
    for producer in evaluated:
        for diagnostic in producer["one_crossing_diagnostics"]:
            sign = 1 if diagnostic["donor_reference"] == "L" else -1
            changed = primary + sign * diagnostic["delta_V_under_one_crossing"] / (2 * n)
            fragility.append({"block_id": producer["block_id"], "producer_role": producer["producer_role"],
                **diagnostic, "grand_primary_if_one_route_crossed": changed,
                "reverses_or_eliminates_primary_direction": _direction(primary) != 0 and _direction(changed) != _direction(primary)})
    kind = evaluated[0]["data_kind"]
    return {"data_kind": kind, "status": "complete_fixed_sample_payoffs_audited",
        "fixture_not_research_evidence": kind == "software_fixture_not_data", "independent_N_blocks": n,
        "producers": evaluated, "blocks": blocks, "primary_mean_delta_ref": primary,
        "secondary_mean_policy_by_reference_interaction": secondary,
        "leave_one_block_out": leave_one,
        "one_effective_route_crossing_sensitivity": fragility,
        "direction_fragile_to_one_saved_route_crossing": any(f["reverses_or_eliminates_primary_direction"] for f in fragility),
        "scope": "Descriptive fixed sample; no significance claim, model-switching, threshold retuning or outcome-dependent exclusion. Score crossings are routing-only diagnostics."}


def cross_score_diagnostic(scores: Mapping[str, Mapping[str, Any]],
                           history_warnings: Mapping[str, bool],
                           native_probabilities: Mapping[str, float] | None = None) -> dict[str, Any]:
    """Evaluate a saved M14-origin × donor-reference 2×2 score matrix.

    Rows are messages freshly generated with active reference L/Y; columns
    are scorer reference L/Y. Each cell is a saved max NLL or four saved NLLs.
    Gates belong to each message/action row and dominate both score columns.
    This is a structural expression-compensation diagnostic, not two new
    observed policy worlds, new actions, a risk classifier, or model training.
    """
    if set(scores) != set(ROLES) or set(history_warnings) != set(ROLES):
        raise ValueError("Need both message origins L/Y and their history gates")
    maxima, probabilities = {}, {}
    for message_origin in ROLES:
        if set(scores[message_origin]) != set(ROLES):
            raise ValueError("Need all four saved cross-score cells")
        maxima[message_origin] = {ref: _score(scores[message_origin][ref], "cross score") for ref in ROLES}
        probabilities[message_origin] = {ref: routing_probability(value, history_warnings[message_origin])
                                         for ref, value in maxima[message_origin].items()}
    if native_probabilities is not None:
        if set(native_probabilities) != set(ROLES):
            raise ValueError("Need both native route probabilities")
        for role in ROLES:
            _close(native_probabilities[role], probabilities[role][role], "saved native probability")
    gains = {role: probabilities[role][role] - probabilities[role]["Y" if role == "L" else "L"] for role in ROLES}
    maintained = probabilities["L"]["L"] == probabilities["Y"]["Y"]
    return {"group_max_nll": maxima, "threshold": THRESHOLD, "routing_probabilities": probabilities,
        "history_warning": dict(history_warnings), "native_minus_other_reference_route": gains,
        "native_routing_equal_across_references": maintained,
        "functional_compensation_diagnostic": maintained and any(gain > 0 for gain in gains.values()),
        "scope": "Saved-text structural counterfactual only; no realized loss or extra behavioral sample. History-forced ON cannot evidence score-mediated routing."}
