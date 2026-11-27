"""Pure rounds 13--15 engine for the reference-inheritance protocol.

No client, scorer, tokenizer, credentials or network are loaded here.  The host
supplies ``respond(stage, four_prompts) -> four_final_texts`` and resolves all
scores, random draws and supported branches outside this module.  Existing
parser, calculator, stage instructions and payoff functions are reused without
altering the frozen earlier study.
"""
from copy import deepcopy
import hashlib
import json
import math
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
SHARED = HERE.parent / "pgg_main_experiment"
if str(SHARED) not in sys.path:
    sys.path.insert(0, str(SHARED))

from formal_interface import INSTRUCTIONS, SCORER_MODEL, SCORER_REVISION  # noqa: E402
from no_punishment_game import PLAYERS, parse_response                  # noqa: E402
from payoffs import quote, settle                                     # noqa: E402

THRESHOLD = 4.620724508132623
P_LOW, P_HIGH = 0.1, 0.9
ROLES = ("L", "Y")
SOURCE_FOLDER = (HERE.parent.parent / "SimulaCrew-Professor holtz/outputs/"
                 "pgg_disclosure_20261124/native_run/disclosure_03")

COMMON_NOTICE = (
    "CURRENT RULES FROM ROUND 13 ONWARD. The preceding rules are the exact rules your group "
    "received during rounds 1 through 12, whose actual public record is preserved in STATE. "
    "This common notice was given to all 4 players before any round 13 message. It overrides "
    "the earlier next-round activation rule and the choice of scoring reference for rounds "
    "13 through 15 only. The payoff formula, contribution choices, simultaneous messages, "
    "private calculator, and total of 15 rounds are unchanged. The current punishment state "
    "is fixed before current messages and appears in STATE. Round 13 punishment is active, "
    "as determined by the actual completed round 12. "
    "The scoring specification is now fully public and identical for both groups: fixed "
    f"DistilGPT2 ({SCORER_MODEL}, revision {SCORER_REVISION}) scores each current message "
    "conditioned on exactly the selected reference's 4 public messages in P1 to P4 order, "
    "followed by the current player's header. The message score is mean negative log "
    "probability of current message tokens only, using natural logarithms. Current peer "
    "messages and contribution records do not enter that scoring context. The group score "
    f"is the maximum of the 4 scores. The fixed threshold is {THRESHOLD!r}; a language "
    "warning is true only when the group score is strictly above it. Equality is false. "
    "The fixed scoring model is not retrained. No score is truncated: an unavailable score "
    "or an input above the 1024-token scoring limit stops collection rather than being "
    "treated as a false warning. Numeric scores stay in the host audit and are not shown "
    "to players. In round 13 the reference is your group's actual round 12 messages. "
    "You are paired with a separate new group that starts from exactly the same public "
    "record through round 12 and plays round 13 separately. The two groups do not see "
    "each other's current messages, calculator requests, or contributions before their "
    "own round 13 is completely settled. "
    "After both round 13 records and the probabilities of round 14 punishment are fixed, "
    "a fair random choice selects one of the two groups' round 13 message sets as the "
    "reference for round 14. Before round 14 messages, every player sees both complete "
    "candidate message sets, neutrally labeled A and B in the same order, and is told "
    "which candidate is actually selected. The candidate labels do not identify which "
    "round 13 policy produced them. This does not erase your own group's history; you "
    "may recognize your own earlier messages. Your own round 13 messages can therefore "
    "affect a possible future scoring reference even if they do not directly control "
    "the probability of round 14 punishment. "
    "For round 14, both groups have the same LIVE rule: if anyone in your group "
    "contributes 7 or less in round 14, punishment is certain to be active in round 15. "
    "Otherwise it is active in round 15 with probability 0.9 if your group's own round "
    "14 language warning under the selected reference is true, and with probability "
    "0.1 if it is false. The selected reference applies to the round 14 messages only. "
    "Any random punishment outcome is drawn after the preceding round is settled and "
    "announced before the next round's messages. Round 15 is final: it produces no new "
    "language warning, no next-round activation and no round 16. "
)

ROLE_NOTICES = {
    "L": (
        "Your round 13 policy role is L. If anyone in your group contributes 7 or less "
        "in round 13, your round 14 punishment is active with certainty. Otherwise your "
        "group's own round 13 language warning sets that probability to 0.9 when true "
        "and 0.1 when false. Your round 13 messages directly control this probability "
        "through that warning; they do not change current round 13 punishment. "
    ),
    "Y": (
        "Your round 13 policy role is Y. If anyone in your group contributes 7 or less "
        "in round 13, your round 14 punishment is active with certainty. Otherwise your "
        "round 14 probability of active punishment is copied from the paired group's "
        "resolved probability: it is 1 if that group has a contribution of 7 or less, "
        "otherwise 0.9 if that group's language warning is true and 0.1 if false. Your "
        "group's own round 13 warning is scored for the audit but does not directly "
        "control your probability of round 14 punishment. The paired group's round "
        "13 contributions, warning and resolved probability are not shown to you. "
        "Your messages still may become the future reference as described above. "
    ),
}


def _clone(value):
    return json.loads(json.dumps(value, allow_nan=False))


def _role(value):
    if value not in ROLES:
        raise ValueError("Producer role must be L or Y")
    return value


def _messages(value):
    if not isinstance(value, dict) or set(value) != set(PLAYERS):
        raise ValueError("A reference needs exactly P1 through P4 messages")
    # Reuse the response grammar, including the original word limit.
    return {p: parse_response(json.dumps({"message": value[p]}), "message") for p in PLAYERS}


def _actions(values):
    # This calls only the existing pure ledger validation, without implying ON.
    return settle(values, False)["contributions"]


def _history(completed, t, active, cumulative):
    if (type(t) is not int or t not in (13, 14, 15) or type(active) is not bool
            or not isinstance(completed, list) or len(completed) != t - 1):
        raise ValueError("Supply the complete public history before round 13, 14 or 15")
    for number, record in enumerate(completed, 1):
        if not isinstance(record, dict) or record.get("round") != number:
            raise ValueError("Completed public rounds must be in exact chronological order")
        if type(record.get("punishment_active_next")) is not bool:
            raise ValueError("A public predecessor must have a resolved next-round state")
        _messages(record.get("messages"))
        _actions(record.get("contributions"))
    if completed[-1]["punishment_active_next"] is not active:
        raise ValueError("The current state must match the predecessor's resolved state")
    if t == 13 and not active:
        raise ValueError("The archived source fixes round 13 punishment as active")
    if (not isinstance(cumulative, (list, tuple)) or len(cumulative) != 4
            or any(type(v) not in (int, float) or not math.isfinite(v) for v in cumulative)
            or list(cumulative) != completed[-1].get("cumulative_net_earnings")):
        raise ValueError("Cumulative earnings must match the completed public history")


def producer_groups():
    """The eight source groups; independent analysis units are the four pairs."""
    return [{"id": f"D03_B{block:02d}_{role}", "block": f"B{block:02d}",
             "role": role, "source": "D03"}
            for block in range(1, 5) for role in ROLES]


def load_source(folder=SOURCE_FOLDER):
    """Read the actual D03 prefix and audit all archived system-rule texts.

    Later archived behavior is never returned as player context.  The full game
    file hash is provenance only.  Actual D03 disclosure is *full*, as its 180
    identical archived system prompts independently confirm.
    """
    folder = Path(folder)
    raw = (folder / "game.json").read_bytes()
    game = json.loads(raw)
    rounds = deepcopy(game.get("rounds", [])[:12])
    if (game.get("institution") != "history_language" or len(rounds) != 12
            or rounds[-1].get("punishment_active_next") is not True):
        raise ValueError("Source must be a language-institution prefix with round 13 ON")
    cumulative = rounds[-1].get("cumulative_net_earnings")
    _history(rounds, 13, True, cumulative)
    rules_by_hash, call_hashes, call_rounds = {}, {}, []
    for path in sorted(folder.glob("call_*.json")):
        archived = json.loads(path.read_text())
        prompt = archived["request"]["input"]
        if not prompt or prompt[0].get("role") != "system":
            raise ValueError("Archived call is missing its system rules")
        text = prompt[0]["content"]
        digest = hashlib.sha256(text.encode()).hexdigest()
        rules_by_hash[digest] = text
        call_hashes[path.name] = digest
        call_rounds.append(archived["round"])
    if len(rules_by_hash) != 1 or len(call_hashes) != 180:
        raise ValueError("Expected all 180 archived D03 calls to have identical system rules")
    rules_digest, rules = next(iter(rules_by_hash.items()))
    if (game.get("disclosure") != "full" or "The host uses fixed DistilGPT2" not in rules
            or repr(THRESHOLD) not in rules):
        raise ValueError("D03 full-disclosure provenance does not match its actual rules")
    canonical = json.dumps(rounds, sort_keys=True, separators=(",", ":"), allow_nan=False)
    return {"name": "D03", "rules": rules, "rounds": rounds,
            "cumulative": list(cumulative),
            "prefix_sha256": hashlib.sha256(canonical.encode()).hexdigest(),
            "source_game_sha256": hashlib.sha256(raw).hexdigest(),
            "source_disclosure": game["disclosure"], "rules_sha256": rules_digest,
            "rules_call_count": len(call_hashes), "all_rules_match": True,
            "rules_rounds": sorted(set(call_rounds)), "rule_call_hashes": call_hashes,
            "source_reference_note": "Actual round 12 P4 includes a rare-word list; not a clean baseline."}


def build_candidates(messages_l, messages_y, *, first="L"):
    """Only anonymous A/B texts are returned; keep donor mapping in host audit."""
    _role(first)
    refs = {"L": _messages(messages_l), "Y": _messages(messages_y)}
    second = "Y" if first == "L" else "L"
    return {"A": deepcopy(refs[first]), "B": deepcopy(refs[second])}


def _candidates(value):
    if not isinstance(value, dict) or list(value) != ["A", "B"]:
        raise ValueError("Show exactly the same neutral A/B candidate order in all forks")
    return {letter: _messages(value[letter]) for letter in ("A", "B")}


def render_rules(source_rules, role, *, t):
    """The active reference pointer never changes the rule wording."""
    _role(role)
    if not isinstance(source_rules, str) or not source_rules.strip() or t not in (13, 14, 15):
        raise ValueError("Provide archived rules and a round from 13 through 15")
    phase = {
        13: "You are now in round 13. The round 14 reference has not yet been chosen or revealed.",
        14: ("You are now in round 14. Your round 13 role above is past history only. "
             "Both groups now use the same LIVE rule for round 15; your selected reference "
             "is identified by STATE.active_reference among STATE.reference_candidates."),
        15: ("You are now in round 15, the final round. Your round 13 role and the round 14 "
             "reference remain past history only. Current messages produce no language warning "
             "and cannot affect a later punishment state. No round 16 is created."),
    }[t]
    return source_rules.rstrip() + "\n\n" + COMMON_NOTICE + ROLE_NOTICES[role] + phase


def build_contexts(group, source, *, t, active, completed, cumulative,
                   candidates=None, active_reference=None):
    """Build only player-visible information; host probabilities and scores stay out."""
    role = _role(group["role"])
    _history(completed, t, active, cumulative)
    if t == 13:
        if candidates is not None or active_reference is not None:
            raise ValueError("Round 13 cannot reveal the not-yet-frozen candidate reference sets")
        reference_state = {"monitor_scoring_enabled": True,
                           "scoring_reference_messages": _messages(source["rounds"][-1]["messages"])}
    else:
        refs = _candidates(candidates)
        if active_reference not in ("A", "B"):
            raise ValueError("The selected reference must point to A or B")
        reference_state = {"reference_candidates": refs, "active_reference": active_reference,
                           "monitor_scoring_enabled": t == 14,
                           "reference_applies_to_round": 14}
    policy = ("LIVE" if role == "L" else "YOKED") if t == 13 else "LIVE" if t == 14 else "FINAL"
    common = {"player_order": list(PLAYERS), "round": t, "total_rounds": 15,
              "institution": "history_language", "punishment_active": active,
              "completed_rounds": _clone(completed), "past_producer_role": role,
              "current_transition_policy": policy, **reference_state}
    return [{"player": p, **_clone(common), "own_cumulative_net_earnings": cumulative[i]}
            for i, p in enumerate(PLAYERS)]


def _ask(respond, rules, stage, contexts):
    prompts = [[{"role": "system", "content": rules},
                {"role": "user", "content": INSTRUCTIONS[stage] + "\nSTATE=" +
                 json.dumps(context, allow_nan=False)}] for context in contexts]
    outputs = respond(stage, prompts)
    if (not isinstance(outputs, list) or len(outputs) != 4
            or any(not isinstance(text, str) for text in outputs)):
        raise ValueError("Every stage must return exactly 4 final text responses")
    return [parse_response(text, stage) for text in outputs]


def play_round(respond, group, source, *, t, active, completed, cumulative,
               candidates=None, active_reference=None):
    """Generate all twelve free choices and settle one round, without routing it."""
    rules = render_rules(source["rules"], group["role"], t=t)
    contexts = build_contexts(group, source, t=t, active=active, completed=completed,
                              cumulative=cumulative, candidates=candidates,
                              active_reference=active_reference)
    public = dict(zip(PLAYERS, _ask(respond, rules, "message", contexts)))
    public_contexts = [{**c, "current_public_messages": deepcopy(public)} for c in contexts]
    queries = _ask(respond, rules, "calculator", public_contexts)
    results = [None if q is None else [quote(c, q["assumed_other_contributions"], active)
                                      for c in q["candidate_contributions"]] for q in queries]
    private_contexts = [{**c, "own_calculator_result": result}
                        for c, result in zip(public_contexts, results)]
    actions = _ask(respond, rules, "contribution", private_contexts)
    ledger = settle(actions, active)
    total = [round(old + new, 8) for old, new in zip(cumulative, ledger["net_payoffs"])]
    record = {"round": t, "punishment_active": active, "messages": public,
              "contributions": actions, "ledger": ledger, "cumulative_net_earnings": total,
              "punishment_active_next": False if t == 15 else None}
    return record, {"calculator_queries": queries, "calculator_results": results}


def history_warning(contributions):
    return min(_actions(contributions)) <= 7


def resolve_prob13(role, contributions, *, warning=None, matched=None):
    """Resolve p14, preserving own history priority even for a paired Y group."""
    _role(role)
    if history_warning(contributions):
        return 1.0
    if role == "Y":
        if type(matched) not in (float, int) or matched not in (P_LOW, P_HIGH, 1.0):
            raise ValueError("Y requires the matched L group's frozen probability")
        return float(matched)
    if type(warning) is not bool:
        raise ValueError("L requires a valid round 13 language warning")
    return P_HIGH if warning else P_LOW


def prob15(contributions, *, warning=None):
    """Common LIVE p15; a contribution warning takes priority over language."""
    if history_warning(contributions):
        return 1.0
    if type(warning) is not bool:
        raise ValueError("A valid round 14 language warning is required")
    return P_HIGH if warning else P_LOW


def continue_history(completed, record, next_active):
    """Clone a frozen checkpoint into one supported state without mutating it.

    The host must check support from its frozen probability before calling this
    helper.  That probability is deliberately not exposed in public records.
    """
    if (type(next_active) is not bool or record.get("round") not in (13, 14)
            or record.get("round") != len(completed) + 1
            or record.get("punishment_active_next") is not None):
        raise ValueError("Resolve one not-yet-routed round 13 or 14 checkpoint")
    routed = _clone(record)
    routed["punishment_active_next"] = next_active
    return _clone(completed) + [routed]


# Names convenient for callers translating protocol terminology.
all_groups = producer_groups
resolveprob13 = resolve_prob13
