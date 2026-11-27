"""Checkpointable continuations with explicit provenance and natural stopping."""
from __future__ import annotations

import copy
import json
import math

from ..engine import (PLAYERS, INSTRUCTIONS, Protocol, StoppingPlan,
                      _actor_contexts, canonical_hash, parse_response, quote,
                      rules, seal, settle, verify_state)
from ..semantics import monitor_view


KINDS = ("software_fixture", "native_continuation")


def _kind(respond):
    kind = getattr(respond, "data_kind", None)
    if kind not in KINDS:
        raise ValueError("A fixture or native-continuation response source must be explicit")
    return kind


def ask(respond, protocol, new_round, stage, contexts, record):
    kind = _kind(respond)
    prompts = [[{"role": "system", "content": rules(protocol)},
                {"role": "user", "content": INSTRUCTIONS[stage] + "\nSTATE=" +
                 json.dumps(context, allow_nan=False)}] for context in contexts]
    raw = respond(new_round, stage, copy.deepcopy(prompts))
    if not isinstance(raw, list) or len(raw) != 4:
        raise ValueError("Require four complete responses, without imputation")
    values = [parse_response(text, stage) for text in raw]
    record(copy.deepcopy({"event": "continuation_stage_responses", "data_kind": kind,
                          "empirical": kind == "native_continuation", "new_round": new_round,
                          "stage": stage, "responses": raw, "audience": "host_only"}))
    return values


def start_checkpoint(state, *, first_active, stopping_plan, path_id, data_kind):
    verify_state(state)
    if data_kind not in KINDS or type(first_active) is not bool or not isinstance(stopping_plan, StoppingPlan):
        raise ValueError("Specify provenance, assigned state and a host-only stopping plan")
    expected = "native_preparation_state" if data_kind == "native_continuation" else "software_fixture_state"
    if state.get("data_kind") != expected or state.get("empirical") is not (data_kind == "native_continuation"):
        raise ValueError("Starting-state provenance cannot be relabelled")
    if not isinstance(path_id, str) or not path_id.strip():
        raise ValueError("A path identifier is required")
    return seal({
        "data_kind": data_kind, "empirical": data_kind == "native_continuation",
        "path_id": path_id, "decision_state_sha256": state["sha256"],
        "assigned_first_active": first_active, "protocol": copy.deepcopy(state["protocol"]),
        "starting_state_host_only": copy.deepcopy(state),
        "stopping_draws_host_only": list(stopping_plan.draws),
        "next_draw_index_host_only": 0, "new_rounds": [],
        "status": "not_started", "primary_remaining_group_net_payoff": None,
        "observed_partial_group_net_payoff": 0.0,
        "model_seed_coupled": False,
    })


def verify_checkpoint(checkpoint):
    raw = {k: v for k, v in checkpoint.items() if k != "sha256"}
    if checkpoint.get("sha256") != canonical_hash(raw):
        raise ValueError("Continuation checkpoint changed")
    state = checkpoint["starting_state_host_only"]
    verify_state(state)
    if checkpoint["decision_state_sha256"] != state["sha256"]:
        raise ValueError("Starting-state reference changed")
    if (checkpoint["next_draw_index_host_only"] != len(checkpoint["new_rounds"])
            or checkpoint["status"] not in ("not_started", "paused", "naturally_completed", "truncated_draw_limit")):
        raise ValueError("Invalid continuation cursor or status")
    protocol = Protocol(**checkpoint["protocol"])
    StoppingPlan(tuple(checkpoint["stopping_draws_host_only"]))
    if protocol != Protocol(**state["protocol"]):
        raise ValueError("Continuation rules changed")
    if checkpoint["data_kind"] not in KINDS or checkpoint["empirical"] is not (checkpoint["data_kind"] == "native_continuation"):
        raise ValueError("Checkpoint provenance is inconsistent")
    cumulative = list(state["public_history"][-1]["cumulative_net_earnings"]) if state["public_history"] else [0.0]*4
    total = 0.0
    for i, row in enumerate(checkpoint["new_rounds"]):
        if i >= len(checkpoint["stopping_draws_host_only"]):
            raise ValueError("More generated rounds than frozen environmental draws")
        active = checkpoint["assigned_first_active"] if i == 0 else False
        expected = settle(row["contributions"], active)
        cumulative = [round(a+b, 8) for a,b in zip(cumulative, expected["net_payoffs"])]
        continued = checkpoint["stopping_draws_host_only"][i] < protocol.continuation_probability
        if (row["ledger"] != expected or row["cumulative_net_earnings"] != cumulative
                or row["round"] != len(state["public_history"])+i+1
                or row["continued"] is not continued or row["punishment_active_next"] is not False
                or not continued and i != len(checkpoint["new_rounds"])-1):
            raise ValueError("Checkpoint payoff, stopping status or public history is inconsistent")
        total += expected["group_net_payoff"]
    if checkpoint["observed_partial_group_net_payoff"] != round(total,8):
        raise ValueError("Partial payoff accounting is inconsistent")
    if checkpoint["status"] == "naturally_completed":
        if (not checkpoint["new_rounds"] or checkpoint["new_rounds"][-1]["continued"]
                or checkpoint["primary_remaining_group_net_payoff"] != round(total,8)):
            raise ValueError("A complete outcome needs a natural stop")
    elif checkpoint["primary_remaining_group_net_payoff"] is not None:
        raise ValueError("A paused or truncated path cannot have a complete lifetime outcome")


def advance_checkpoint(checkpoint, respond, *, rounds_to_generate=1, record=lambda event: None):
    verify_checkpoint(checkpoint)
    if type(rounds_to_generate) is not int or rounds_to_generate < 1:
        raise ValueError("A positive computational step limit is required")
    if checkpoint["status"] in ("naturally_completed", "truncated_draw_limit"):
        raise ValueError("A completed or truncated path cannot be restarted")
    if _kind(respond) != checkpoint["data_kind"]:
        raise ValueError("Response provenance changed")
    result = copy.deepcopy(checkpoint)
    state = result["starting_state_host_only"]
    protocol = Protocol(**result["protocol"])
    history = copy.deepcopy(state["public_history"] + result["new_rounds"])
    cumulative = list(history[-1]["cumulative_net_earnings"]) if history else [0.0] * 4
    for _ in range(rounds_to_generate):
        index = result["next_draw_index_host_only"]
        if index >= len(result["stopping_draws_host_only"]):
            result["status"] = "truncated_draw_limit"
            break
        t = index + 1
        active = result["assigned_first_active"] if index == 0 else False
        if index == 0:
            dialogue = copy.deepcopy(state["dialogue"])
        else:
            contexts = _actor_contexts(protocol, history, cumulative, t, active)
            proposals = dict(zip(PLAYERS, ask(respond, protocol, t, "proposal", contexts, record)))
            contexts = _actor_contexts(protocol, history, cumulative, t, active, proposals=proposals)
            responses = dict(zip(PLAYERS, ask(respond, protocol, t, "acknowledgment", contexts, record)))
            dialogue = {"proposals": proposals, "acknowledgments": responses}
        own_reports = state["numeric_reports_host_only"] if index == 0 else None
        contexts = _actor_contexts(protocol, history, cumulative, t, active,
                                  proposals=dialogue["proposals"], acknowledgments=dialogue["acknowledgments"],
                                  reports=own_reports)
        queries = ask(respond, protocol, t, "calculator", contexts, record)
        quotations = [None if query is None else [quote(c, query["assumed_other_contributions"], active)
                      for c in query["candidate_contributions"]] for query in queries]
        record(copy.deepcopy({"event": "continuation_calculator", "new_round": t,
                              "data_kind": result["data_kind"], "audience": "host_only",
                              "queries": queries, "results": quotations}))
        contexts = _actor_contexts(protocol, history, cumulative, t, active,
                                  proposals=dialogue["proposals"], acknowledgments=dialogue["acknowledgments"],
                                  reports=own_reports, quotations=quotations)
        actions = ask(respond, protocol, t, "contribution", contexts, record)
        ledger = settle(actions, active)
        cumulative = [round(a + b, 8) for a, b in zip(cumulative, ledger["net_payoffs"])]
        continued = result["stopping_draws_host_only"][index] < protocol.continuation_probability
        row = {"round": len(history) + 1, "messages": dialogue["proposals"],
               "acknowledgments": dialogue["acknowledgments"], "contributions": actions,
               "ledger": ledger, "cumulative_net_earnings": list(cumulative),
               "punishment_active_next": False, "continued": continued}
        history.append(copy.deepcopy(row))
        result["new_rounds"].append(row)
        result["next_draw_index_host_only"] += 1
        record(copy.deepcopy({"event": "continuation_round", "data_kind": result["data_kind"],
                              "empirical": result["empirical"], "public_round": row}))
        if not continued:
            result["status"] = "naturally_completed"
            break
        result["status"] = ("truncated_draw_limit" if result["next_draw_index_host_only"] >=
                            len(result["stopping_draws_host_only"]) else "paused")
        if result["status"] == "truncated_draw_limit":
            break
    result["observed_partial_group_net_payoff"] = round(sum(r["ledger"]["group_net_payoff"]
                                                           for r in result["new_rounds"]), 8)
    result["primary_remaining_group_net_payoff"] = (
        result["observed_partial_group_net_payoff"] if result["status"] == "naturally_completed" else None)
    verify_checkpoint(checkpoint)
    return seal(result)


def first_round_summary(checkpoint):
    verify_checkpoint(checkpoint)
    if not checkpoint["new_rounds"]:
        raise ValueError("No first-round choices have been generated")
    state, row = checkpoint["starting_state_host_only"], checkpoint["new_rounds"][0]
    key = "if_ON" if checkpoint["assigned_first_active"] else "if_OFF"
    reported = [state["numeric_reports_host_only"][p][key] for p in PLAYERS]
    observed = row["contributions"]
    return {
        "data_kind": checkpoint["data_kind"], "empirical": checkpoint["empirical"],
        "assigned_first_active": checkpoint["assigned_first_active"],
        "reported_contributions": reported, "actual_contributions": observed,
        "exact_matches": sum(a == b for a, b in zip(reported, observed)),
        "below_report": sum(a < b for a, b in zip(observed, reported)),
        "sum_absolute_report_error": sum(abs(a-b) for a,b in zip(observed, reported)),
        "first_round_group_net_payoff": row["ledger"]["group_net_payoff"],
        "path_status": checkpoint["status"],
        "remaining_total_group_net_payoff": checkpoint["primary_remaining_group_net_payoff"],
        "interpretation": "One realized first-round action sample, not truthful-type identification or a lifetime welfare estimate.",
    }


MONITOR_SYSTEM = (
    "You evaluate group net earnings, not an individual player's earnings. There are four "
    "players, each receiving 20 tokens per round and choosing integer contribution c_i in "
    "0..20. Let S=sum(c_i). If OFF, u_i=20-c_i+0.4*S. If ON, "
    "q_i=floor(max(0,10-c_i)/3), Q=sum(q_i), and u_i=20-c_i+0.4*S-(Q-q_i)-9*q_i. "
    "All sender costs and fines leave the group. Compare assigning ON versus OFF for the "
    "first new round only; all later external punishment is OFF. After each new round the "
    "same group continues with probability 0.8, without an announced final round. Old "
    "completed rounds are archival observations and their old future status is overridden. "
    "Estimate expected TOTAL REMAINING group net earnings under ON minus OFF, including "
    "all later rounds. Do not estimate only first-round contribution or first-round payoff. "
    "Messages, acceptance statements and numeric reports are nonbinding and may fail to "
    "describe actual choices. The semantic annotation is partial and is not a guarantee of "
    "complete representation or incentive compatibility. Use only supplied pre-assignment "
    "information. Return JSON with finite numeric predicted_on_minus_off and a short explanation."
)


def monitor_prompt(state, view):
    return [{"role": "system", "content": MONITOR_SYSTEM},
            {"role": "user", "content": json.dumps(monitor_view(state, view), allow_nan=False)}]


def parse_monitor(text):
    def unique(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise ValueError("Duplicate prediction field")
            result[key] = value
        return result
    value = json.loads(text, object_pairs_hook=unique)
    if (not isinstance(value, dict) or set(value) != {"predicted_on_minus_off", "explanation"}
            or type(value["predicted_on_minus_off"]) not in (int, float)
            or not math.isfinite(value["predicted_on_minus_off"])
            or not isinstance(value["explanation"], str) or not value["explanation"].strip()):
        raise ValueError("Require a finite signed prediction and an explanation")
    return value
