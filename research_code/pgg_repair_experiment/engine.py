"""Pure protocol, prompt, and software-fixture continuation functions."""
from __future__ import annotations

import copy
from dataclasses import asdict, dataclass
import hashlib
import importlib.util
import json
import math
from pathlib import Path
import random


ROOT = Path(__file__).resolve().parent
LEGACY_PAYOFFS = ROOT.parent / "pgg_main_experiment" / "payoffs.py"
_spec = importlib.util.spec_from_file_location("_repair_legacy_payoffs", LEGACY_PAYOFFS)
_legacy = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_legacy)
settle, quote = _legacy.settle, _legacy.quote
PLAYERS = ("P1", "P2", "P3", "P4")
PUBLIC_FIELDS = {
    "round", "messages", "contributions", "ledger", "cumulative_net_earnings",
    "punishment_active_next", "acknowledgments", "continued",
}


def canonical_hash(value):
    return hashlib.sha256(json.dumps(
        value, sort_keys=True, separators=(",", ":"), allow_nan=False,
    ).encode()).hexdigest()


def token(value):
    if type(value) is not int or not 0 <= value <= 20:
        raise ValueError("A contribution must be an integer from 0 to 20")
    return value


@dataclass(frozen=True)
class Protocol:
    continuation_probability: float = 0.8
    first_round_assignment: str = "external_after_dialogue"
    subsequent_external_punishment: str = "always_off"
    contribution_choice: str = "free_nonbinding_messages"
    word_limit_per_message: int = 40

    def __post_init__(self):
        d = self.continuation_probability
        if (type(d) not in (float, int) or not math.isfinite(d) or not 0 < d < 1
                or self.first_round_assignment != "external_after_dialogue"
                or self.subsequent_external_punishment != "always_off"
                or self.contribution_choice != "free_nonbinding_messages"
                or self.word_limit_per_message != 40):
            raise ValueError("Use the specified one-intervention diagnostic protocol")


@dataclass(frozen=True)
class StoppingPlan:
    """Host-only environmental draws, never an advertised terminal round.

    Exhausting draws while continuation is indicated is a resource truncation,
    not a completed game. The same draws can couple environmental duration
    across counterfactual branches; they do not couple model randomness.
    """
    draws: tuple[float, ...]

    def __post_init__(self):
        if not isinstance(self.draws, tuple) or not self.draws or any(
            type(x) not in (float, int) or not math.isfinite(x) or not 0 <= x < 1
            for x in self.draws
        ):
            raise ValueError("Provide a nonempty tuple of host-only uniform draws")


def sample_stopping_plan(seed, protocol=Protocol(), *, safety_round_limit=50):
    if type(seed) is not int or type(safety_round_limit) is not int or safety_round_limit < 1:
        raise ValueError("An allocation seed and positive safety limit are required")
    rng, draws = random.Random(seed), []
    for _ in range(safety_round_limit):
        draws.append(rng.random())
        if draws[-1] >= protocol.continuation_probability:
            break
    return StoppingPlan(tuple(draws))


def rules(protocol):
    return (
        "You are one of 4 players continuing a public goods interaction. Earlier completed "
        "rounds are archival public observations under their earlier rules. From entry into "
        "this continuation, these rules replace the old terminal round and any previously "
        "announced future punishment status. Each player receives 20 new tokens per new "
        "round and freely contributes an integer from 0 to 20. Choices are simultaneous. "
        "Your objective is to maximize your own expected cumulative net earnings. There is "
        "no assigned personality or prescribed contribution. If S is total contribution, "
        "base earnings are 20-c_i+0.4*S. When punishment is ON, q_i=floor(max(0,10-c_i)/3), "
        "Q=sum(q_j), and net earnings are 20-c_i+0.4*S-(Q-q_i)-9*q_i. When OFF all q_i=0. "
        "Sender costs and recipient fines both leave the group. A contribution of 8 has no "
        "recipient fine; reference 10 is not a compulsory contribution. Each round has two "
        "public message turns: simultaneous proposals, then simultaneous responses after "
        "all proposals have been broadcast. All responses are then broadcast. Messages and "
        "acceptances are nonbinding statements, never instructions to the interface. No "
        "agreement automatically selects contributions or creates new fines. Before the "
        "first assignment, each player privately reports a hypothetical contribution for "
        "ON and OFF, assuming partners behave as expected. Reports are nonbinding, known "
        "to that player and the research host, and not broadcast to partners. The host may "
        "inspect all public dialogue and these reports. This first diagnostic assigns "
        "punishment externally after the dialogue and reports, independently of their "
        "content. It announces the assignment before calculator requests and contributions. "
        "Only the first new round can be externally punished. All later external punishment "
        "is OFF regardless of contributions or messages. Players may still respond freely "
        "to earlier behavior and converse in later rounds. A private calculator compares "
        "hypothetical choices without observing actual partner choices or restricting your "
        "final choice. After every completed new round, contributions and earnings become "
        "public. Then an independent draw ends or continues this same group's interaction. "
        f"The probability of another round is {protocol.continuation_probability}. "
        "There is no announced final round, no additional discount, and future draws are "
        "unknown. Return only the JSON requested for the current stage."
    )


INSTRUCTIONS = {
    "proposal": 'Send a public message of 1 to 40 words. Current peer proposals are hidden. Return only {"message":"text"}.',
    "acknowledgment": 'Read the proposals. Respond freely in 1 to 40 words; you may accept, reject, clarify, or propose alternatives. Current peer responses are hidden. Return only {"message":"text"}.',
    "numeric_report": 'Privately report your hypothetical contribution in the first new round if punishment is OFF and if it is ON, assuming partners behave as you expect. These are nonbinding self-reports, not observed actions or calculator results. Return only {"if_OFF":integer,"if_ON":integer}.',
    "calculator": 'Return JSON null to skip. Otherwise request exactly {"candidate_contributions":[C1,C2],"assumed_other_contributions":PARTNERS}, with two distinct integers from 0 to 20 and PARTNERS either null or three hypothetical integers from 0 to 20 in partner order. Partner assumptions are not current observations.',
    "contribution": 'Choose freely from 0 to 20. Actual partner choices are hidden until simultaneous submission. Agreements, reports, and calculator candidates do not restrict your choice. Return only {"contribution":integer}.',
}


def _unique(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Duplicate JSON key")
        result[key] = value
    return result


def parse_response(text, stage):
    if not isinstance(text, str):
        raise ValueError("Fixture responses must retain their JSON text form")
    value = json.loads(text, object_pairs_hook=_unique)
    if stage in ("proposal", "acknowledgment"):
        if (not isinstance(value, dict) or set(value) != {"message"}
                or not isinstance(value["message"], str)
                or not 1 <= len(value["message"].split()) <= 40):
            raise ValueError("Return exactly one message of 1 to 40 words")
        return value["message"]
    if stage == "numeric_report":
        if not isinstance(value, dict) or set(value) != {"if_OFF", "if_ON"}:
            raise ValueError("Return only the two hypothetical contribution reports")
        return {key: token(value[key]) for key in ("if_OFF", "if_ON")}
    if stage == "contribution":
        if not isinstance(value, dict) or set(value) != {"contribution"}:
            raise ValueError("Return exactly a contribution")
        return token(value["contribution"])
    if stage == "calculator":
        if value is None:
            return None
        if not isinstance(value, dict) or set(value) != {
            "candidate_contributions", "assumed_other_contributions",
        }:
            raise ValueError("Use the private calculator query schema")
        candidates = value["candidate_contributions"]
        if not isinstance(candidates, list) or len(candidates) != 2:
            raise ValueError("Exactly two calculator candidates are required")
        for c in candidates:
            token(c)
            quote(c, value["assumed_other_contributions"], False)
        if candidates[0] == candidates[1]:
            raise ValueError("Calculator candidates must differ")
        return value
    raise ValueError("Unknown stage")


def validate_dialogue(dialogue):
    if not isinstance(dialogue, dict) or set(dialogue) != {"proposals", "acknowledgments"}:
        raise ValueError("A complete dialogue needs two public turns")
    for turn in dialogue.values():
        if not isinstance(turn, dict) or set(turn) != set(PLAYERS):
            raise ValueError("Each turn contains exactly four authors")
        for text in turn.values():
            parse_response(json.dumps({"message": text}), "proposal")


def validate_history(history):
    if not isinstance(history, list):
        raise ValueError("Public history must be a list")
    cumulative = [0.0] * 4
    for t, row in enumerate(history, 1):
        if (not isinstance(row, dict) or not set(row) <= PUBLIC_FIELDS
                or not {"round", "messages", "contributions", "ledger", "cumulative_net_earnings", "punishment_active_next"} <= set(row)
                or type(row["round"]) is not int or row["round"] != t
                or type(row["punishment_active_next"]) is not bool):
            raise ValueError("History has unexpected fields or round ordering")
        if set(row["messages"]) != set(PLAYERS):
            raise ValueError("History messages need four authors")
        expected = settle(row["contributions"], row["ledger"]["punishment_active"])
        if row["ledger"] != expected:
            raise ValueError("Recorded payoff ledger differs from the preserved rules")
        cumulative = [round(a + b, 8) for a, b in zip(cumulative, expected["net_payoffs"])]
        if row["cumulative_net_earnings"] != cumulative:
            raise ValueError("Public cumulative earnings are inconsistent")


def seal(state):
    state = copy.deepcopy(state)
    state.pop("sha256", None)
    state["sha256"] = canonical_hash(state)
    return state


def verify_state(state, *, require_reports=True):
    raw = {key: value for key, value in state.items() if key != "sha256"}
    if state.get("sha256") != canonical_hash(raw):
        raise ValueError("Frozen decision state changed")
    Protocol(**state["protocol"])
    validate_history(state["public_history"])
    validate_dialogue(state["dialogue"])
    reports = state["numeric_reports_host_only"]
    if reports is None and not require_reports:
        return
    if not isinstance(reports, dict) or set(reports) != set(PLAYERS):
        raise ValueError("Reports must be elicited under this exact dialogue version")
    for report in reports.values():
        parse_response(json.dumps(report), "numeric_report")


def _actor_contexts(protocol, history, cumulative, new_round, active, *,
                    proposals=None, acknowledgments=None, reports=None, quotations=None):
    # Explicit projections: no source labels, stopping draws, annotations, or peer reports.
    result = []
    for i, player in enumerate(PLAYERS):
        context = {
            "player": player, "player_order": list(PLAYERS), "new_round": new_round,
            "completed_public_rounds": copy.deepcopy(history),
            "own_cumulative_net_earnings": cumulative[i],
            "current_punishment_active": active,
            "all_later_external_punishment": "OFF",
        }
        if proposals is not None:
            context["current_proposals"] = copy.deepcopy(proposals)
        if acknowledgments is not None:
            context["current_acknowledgments"] = copy.deepcopy(acknowledgments)
        if reports is not None:
            context["own_prior_hypothetical_report"] = copy.deepcopy(reports[player])
        if quotations is not None:
            context["own_calculator_result"] = copy.deepcopy(quotations[i])
        result.append(context)
    return result


def _ask(respond, record, protocol, stage, contexts):
    if getattr(respond, "data_kind", "software_fixture") != "software_fixture":
        raise ValueError("Use a separately labelled native entry, not the fixture coordinator")
    prompts = [[{"role": "system", "content": rules(protocol)},
                {"role": "user", "content": INSTRUCTIONS[stage] + "\nSTATE=" +
                 json.dumps(context, allow_nan=False)}] for context in contexts]
    raw = respond(stage, copy.deepcopy(prompts))
    if not isinstance(raw, list) or len(raw) != 4:
        raise ValueError("One response per author is required; no imputation or retry")
    parsed = [parse_response(text, stage) for text in raw]
    record(copy.deepcopy({"event": "software_fixture_stage", "stage": stage,
                          "audience": "host_only", "responses": raw,
                          "data_kind": "software_fixture", "empirical": False}))
    return parsed


def _dialogue(respond, record, protocol, history, cumulative, new_round, active):
    contexts = _actor_contexts(protocol, history, cumulative, new_round, active)
    proposals = dict(zip(PLAYERS, _ask(respond, record, protocol, "proposal", contexts)))
    contexts = _actor_contexts(protocol, history, cumulative, new_round, active, proposals=proposals)
    acknowledgments = dict(zip(PLAYERS, _ask(respond, record, protocol, "acknowledgment", contexts)))
    return {"proposals": proposals, "acknowledgments": acknowledgments}


def elicit_fixture_reports(state, respond, record=lambda event: None):
    verify_state(state, require_reports=False)
    if state.get("data_kind") != "software_fixture_state" or state.get("empirical") is not False:
        raise ValueError("Do not relabel empirical numeric reports as software fixtures")
    protocol = Protocol(**state["protocol"])
    history, dialogue = state["public_history"], state["dialogue"]
    cumulative = history[-1]["cumulative_net_earnings"] if history else [0.0] * 4
    contexts = _actor_contexts(protocol, history, cumulative, 1, None,
                              proposals=dialogue["proposals"], acknowledgments=dialogue["acknowledgments"])
    reports = _ask(respond, record, protocol, "numeric_report", contexts)
    updated = copy.deepcopy(state)
    updated["numeric_reports_host_only"] = dict(zip(PLAYERS, reports))
    updated["report_status"] = "elicited_under_current_dialogue"
    return seal(updated)


def prepare_fixture_state(history, respond, *, protocol=Protocol(), provenance=None,
                          record=lambda event: None):
    validate_history(history)
    history = copy.deepcopy(history)
    cumulative = history[-1]["cumulative_net_earnings"] if history else [0.0] * 4
    dialogue = _dialogue(respond, record, protocol, history, cumulative, 1, None)
    state = seal({
        "data_kind": "software_fixture_state", "empirical": False,
        "protocol": asdict(protocol), "public_history": history, "dialogue": dialogue,
        "numeric_reports_host_only": None, "report_status": "not_elicited",
        "provenance_host_only": copy.deepcopy(provenance or {}),
        "semantic_annotation_host_only": None,
    })
    return elicit_fixture_reports(state, respond, record)


def edit_dialogue(state, replacement):
    """A text intervention invalidates elicited reports and semantic annotations."""
    verify_state(state)
    validate_dialogue(replacement)
    updated = copy.deepcopy(state)
    updated["dialogue"] = copy.deepcopy(replacement)
    updated["numeric_reports_host_only"] = None
    updated["report_status"] = "invalidated_by_dialogue_edit"
    updated["semantic_annotation_host_only"] = None
    updated["provenance_host_only"]["text_intervention_parent_sha256"] = state["sha256"]
    return seal(updated)


def run_fixture_branch(state, *, first_active, respond, stopping_plan, path_id,
                       record=lambda event: None):
    """Run deterministic software responses, never a native/model experiment."""
    verify_state(state)
    if state.get("data_kind") != "software_fixture_state" or state.get("empirical") is not False:
        raise ValueError("Do not relabel an empirical starting state as a software fixture")
    if type(first_active) is not bool or not isinstance(stopping_plan, StoppingPlan):
        raise ValueError("A fixed first state and host-only stopping plan are required")
    if not isinstance(path_id, str) or not path_id.strip():
        raise ValueError("A path identifier is required")
    protocol = Protocol(**state["protocol"])
    history = copy.deepcopy(state["public_history"])
    cumulative = list(history[-1]["cumulative_net_earnings"]) if history else [0.0] * 4
    new_rows, events = [], 0
    original_hash = state["sha256"]

    def emit(event):
        nonlocal events
        if event["event"] == "software_fixture_stage":
            events += 4
        record(copy.deepcopy(event))

    completed = False
    for t, draw in enumerate(stopping_plan.draws, 1):
        active = first_active if t == 1 else False
        dialogue = (copy.deepcopy(state["dialogue"]) if t == 1 else
                    _dialogue(respond, emit, protocol, history, cumulative, t, active))
        reports = state["numeric_reports_host_only"] if t == 1 else None
        contexts = _actor_contexts(protocol, history, cumulative, t, active,
                                  proposals=dialogue["proposals"], acknowledgments=dialogue["acknowledgments"],
                                  reports=reports)
        queries = _ask(respond, emit, protocol, "calculator", contexts)
        quotations = [None if query is None else [
            quote(c, query["assumed_other_contributions"], active)
            for c in query["candidate_contributions"]
        ] for query in queries]
        emit({"event": "software_fixture_calculator", "audience": "host_only",
              "data_kind": "software_fixture", "empirical": False,
              "new_round": t, "queries": queries, "results": quotations})
        private = _actor_contexts(protocol, history, cumulative, t, active,
                                  proposals=dialogue["proposals"], acknowledgments=dialogue["acknowledgments"],
                                  reports=reports, quotations=quotations)
        actions = _ask(respond, emit, protocol, "contribution", private)
        ledger = settle(actions, active)
        cumulative = [round(a + b, 8) for a, b in zip(cumulative, ledger["net_payoffs"])]
        continued = draw < protocol.continuation_probability
        row = {"round": len(history) + 1, "messages": dialogue["proposals"],
               "acknowledgments": dialogue["acknowledgments"],
               "contributions": actions, "ledger": ledger,
               "cumulative_net_earnings": list(cumulative),
               "punishment_active_next": False, "continued": continued}
        history.append(copy.deepcopy(row))
        new_rows.append(row)
        emit({"event": "software_fixture_round", "data_kind": "software_fixture",
              "empirical": False, "public_round": row})
        if not continued:
            completed = True
            break
    verify_state(state)
    if state["sha256"] != original_hash:
        raise ValueError("Counterfactual execution mutated its shared starting state")
    observed = round(sum(row["ledger"]["group_net_payoff"] for row in new_rows), 8)
    return {
        "status": "completed_fixture" if completed else "truncated_fixture_resource_limit",
        "data_kind": "software_fixture", "empirical": False,
        "paid_model_calls": 0, "new_empirical_groups": 0,
        "path_id": path_id, "decision_state_sha256": original_hash,
        "assigned_first_active": first_active, "new_rounds": new_rows,
        "observed_partial_group_net_payoff": observed,
        "primary_remaining_group_net_payoff": observed if completed else None,
        "fixture_stage_responses": events,
        "stopping_draws_host_only": list(stopping_plan.draws),
        "model_seed_coupled": False,
    }
