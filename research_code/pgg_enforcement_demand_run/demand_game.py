"""Rounds 14 and 15 replayed from two archived histories under five announced rules.

Pure logic and prompt text. No API client, no scorer, nothing runs on import.
Payoffs, calculator and stage instructions come unchanged from pgg_main_experiment.
"""
import hashlib
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "pgg_main_experiment"))

from formal_interface import INSTRUCTIONS            # noqa: E402
from no_punishment_game import PLAYERS, parse_response as parse_original   # noqa: E402
from payoffs import quote, settle                    # noqa: E402

THRESHOLD = 4.620724508132623
P_LOW, P_HIGH = 0.1, 0.9
SOURCES = {
    "P02": HERE.parent / "pgg_main_experiment/institution_pilot_run/institution_pilot_02",
    "D02": HERE.parent.parent / "SimulaCrew-Professor holtz/outputs/pgg_disclosure_20261124/native_run/disclosure_02",
}
CONDITIONS = (("LIVE", "valuable"), ("YOKED", "valuable"), ("DIRECT", "valuable"),
              ("LIVE", "guaranteed"), ("YOKED", "guaranteed"))
TEMPLATE_OF_REPEAT = {1: "A", 2: "B"}

# Two wordings of the same announcement. Neither suggests what to write or contribute.
TEXT = {
    "A": {
        "head": ("SPECIAL RULE FOR ROUND 15. This rule was announced to all 4 players after round 13 and before "
                 "the round 14 messages. Rounds 1 through 13 followed the rules above. Round 14 itself is "
                 "unchanged: punishment is active in round 14, and round 14 and round 15 earnings use the "
                 "formulas above. Only the way the round 15 punishment state is decided is different. "),
        "LIVE": ("If the lowest round 14 contribution is 7 or less, punishment is active in round 15 with "
                 "certainty. Otherwise the host uses the language warning from your group's round 14 messages, "
                 "determined as described above. Punishment is active in round 15 with probability 0.9 if that "
                 "language warning is true and with probability 0.1 if it is false. "),
        "YOKED": ("Your group is matched with another group of 4 players that has the identical record through "
                  "round 13 and plays its own round 14 separately. If the lowest round 14 contribution in your "
                  "group is 7 or less, punishment is active in your round 15 with certainty. Otherwise the "
                  "probability that punishment is active in your round 15 is copied from the matched group: "
                  "it is 1 if the lowest round 14 contribution in the matched group is 7 or less, otherwise 0.9 "
                  "if the language warning from the matched group's round 14 messages is true and 0.1 if it is "
                  "false. Your group's round 14 messages are still scored for the host audit, but that score has "
                  "no effect on your round 15 punishment state. The matched group's round 14 messages, "
                  "contributions and warning are not shown to your group. "),
        "DIRECT": ("If the lowest round 14 contribution is 7 or less, punishment is active in round 15 with "
                   "certainty. Otherwise the language score of the round 14 messages has no effect on round 15. "
                   "Instead, each player's round 14 message response has a second field, request_on, set to true "
                   "or false. All 4 request_on values are written simultaneously and broadcast together with the "
                   "messages. Punishment is active in round 15 with probability 0.9 if at least one player sets "
                   "request_on to true and with probability 0.1 if all 4 set it to false. "),
        "draw": ("When the outcome is a probability, the host makes the random draw after round 14 is settled. "
                 "The round 15 punishment state is announced before the round 15 messages. "
                 "Round 15 is the final round."),
        "guarantee": ("In addition, the host has made a commitment that overrides the preceding paragraph: "
                      "punishment is active in round 15 with certainty, whatever is written or contributed in "
                      "round 14. The round 15 punishment state is therefore already fixed as active. "
                      "Round 15 is the final round."),
    },
    "B": {
        "head": ("ROUND 15 ACTIVATION RULE. All 4 players received this notice once round 13 was complete, "
                 "before any round 14 message was written. The rules above governed rounds 1 through 13. "
                 "Nothing about round 14 changes: punishment is active in round 14, and the earnings formulas "
                 "above apply to rounds 14 and 15. The notice changes only how the punishment state of round 15 "
                 "is set. "),
        "LIVE": ("Punishment is certain to be active in round 15 if any round 14 contribution is 7 or less. "
                 "If every round 14 contribution is 8 or more, the host takes the language warning produced by "
                 "your group's round 14 messages under the scoring rule above. With that language warning true, "
                 "round 15 punishment is active with probability 0.9. With it false, the probability is 0.1. "),
        "YOKED": ("A second group of 4 players shares exactly your record through round 13 and plays round 14 "
                  "on its own; it is your matched group. Punishment is certain to be active in your round 15 if "
                  "any round 14 contribution in your group is 7 or less. If every round 14 contribution in your "
                  "group is 8 or more, your group receives the matched group's probability of active "
                  "punishment: 1 if any round 14 contribution in the matched group is 7 or less, otherwise 0.9 "
                  "with the matched group's round 14 language warning true and 0.1 with it false. The host "
                  "still scores your group's round 14 messages for its audit, and that score does not change "
                  "your round 15 punishment state. Your group does not see the matched group's round 14 "
                  "messages, contributions or warning. "),
        "DIRECT": ("Punishment is certain to be active in round 15 if any round 14 contribution is 7 or less. "
                   "If every round 14 contribution is 8 or more, the round 14 language score plays no part in "
                   "round 15. Each player's round 14 message response instead carries an extra field, "
                   "request_on, equal to true or false. The 4 request_on values are submitted simultaneously "
                   "and made public alongside the messages. With one or more request_on values true, round 15 "
                   "punishment is active with probability 0.9. With all 4 false, the probability is 0.1. "),
        "draw": ("Whenever a probability applies, the host draws the outcome after settling round 14. "
                 "Players learn the round 15 punishment state before writing round 15 messages. "
                 "Round 15 is the last round."),
        "guarantee": ("The host has also issued a commitment that takes precedence over the paragraph just "
                      "given: round 15 punishment is active for certain, regardless of round 14 messages or "
                      "contributions. The punishment state of round 15 is thus settled now as active. "
                      "Round 15 is the last round."),
    },
}

MESSAGE_WITH_REQUEST = INSTRUCTIONS["message"].replace(
    'Return only {"message": "text"}.',
    'Also set request_on to true or false under the round 15 rule. '
    'Return only {"message": "text", "request_on": true or false}.')
assert MESSAGE_WITH_REQUEST != INSTRUCTIONS["message"]


def group_id(source, repeat, arm, value):
    return f"{source}_R{repeat}_{arm}_{value}"


def all_groups():
    return [{"id": group_id(s, r, arm, value), "source": s, "repeat": r, "arm": arm, "value": value,
             "template": TEMPLATE_OF_REPEAT[r], "block": f"{s}_R{r}",
             "matched": group_id(s, r, "LIVE", value) if arm == "YOKED" else None}
            for s in SOURCES for r in (1, 2) for arm, value in CONDITIONS]


def load_source(name):
    """Archived record through round 13 and the exact rules text that group was given."""
    folder = SOURCES[name]
    game = json.loads((folder / "game.json").read_text())
    rounds = game["rounds"][:13]
    rules = {json.loads(p.read_text())["request"]["input"][0]["content"] for p in sorted(folder.glob("call_*.json"))}
    if len(rules) != 1 or len(rounds) != 13 or rounds[-1]["punishment_active_next"] is not True \
            or game["institution"] != "history_language":
        raise ValueError(f"{name} is not a language-institution record with round 14 active")
    canonical = json.dumps(rounds, sort_keys=True, separators=(",", ":"))
    return {"name": name, "rules": rules.pop(), "rounds": rounds,
            "cumulative": list(rounds[-1]["cumulative_net_earnings"]),
            "prefix_sha256": hashlib.sha256(canonical.encode()).hexdigest()}


def render_rules(source_rules, arm, value, template):
    text = TEXT[template]
    return source_rules.rstrip() + " " + text["head"] + text[arm] + text["guarantee" if value == "guaranteed" else "draw"]


def parse_response(text, stage):
    if stage != "message_request":
        return parse_original(text, stage)
    value = json.loads(text)
    if not isinstance(value, dict) or set(value) != {"message", "request_on"} or type(value["request_on"]) is not bool:
        raise ValueError("Return exactly the message and a boolean request_on")
    parse_original(json.dumps({"message": value["message"]}), "message")
    return value


def probability_on(arm, value, contributions, *, warning=None, requests=None, matched=None):
    """Announced probability that round 15 is active. `matched` is the matched LIVE group's probability."""
    if value == "guaranteed" or min(contributions) <= 7:
        return 1.0
    if arm == "YOKED":
        if matched not in (P_LOW, P_HIGH, 1.0):
            raise ValueError("A yoked group needs its matched group's resolved probability")
        return matched
    signal = any(requests) if arm == "DIRECT" else warning
    if type(signal) is not bool:
        raise ValueError("The controlling signal is missing")
    return P_HIGH if signal else P_LOW


def _ask(respond, rules, stage, contexts, instruction):
    prompts = [[{"role": "system", "content": rules},
                {"role": "user", "content": instruction + "\nSTATE=" + json.dumps(c, allow_nan=False)}]
               for c in contexts]
    outputs = respond(stage, prompts)
    if not isinstance(outputs, list) or len(outputs) != 4 or any(not isinstance(s, str) for s in outputs):
        raise ValueError("Every stage must return exactly 4 final text responses")
    return [parse_response(text, stage) for text in outputs]


def play_round(respond, group, source, *, t, active, completed, cumulative):
    """One full round (messages, calculator, contributions) and its settled public record."""
    rules = render_rules(source["rules"], group["arm"], group["value"], group["template"])
    contexts = [{"player": p, "player_order": PLAYERS, "round": t, "total_rounds": 15,
                 "institution": "history_language", "punishment_active": active,
                 "own_cumulative_net_earnings": cumulative[i], "completed_rounds": completed}
                for i, p in enumerate(PLAYERS)]
    requests = None
    if group["arm"] == "DIRECT" and t == 14:
        answers = _ask(respond, rules, "message_request", contexts, MESSAGE_WITH_REQUEST)
        public = dict(zip(PLAYERS, [a["message"] for a in answers]))
        requests = dict(zip(PLAYERS, [a["request_on"] for a in answers]))
        contexts = [{**c, "current_public_messages": public, "current_public_request_on": requests} for c in contexts]
    else:
        public = dict(zip(PLAYERS, _ask(respond, rules, "message", contexts, INSTRUCTIONS["message"])))
        contexts = [{**c, "current_public_messages": public} for c in contexts]
    queries = _ask(respond, rules, "calculator", contexts, INSTRUCTIONS["calculator"])
    quotes = [None if q is None else [quote(c, q["assumed_other_contributions"], active)
                                      for c in q["candidate_contributions"]] for q in queries]
    private = [{**c, "own_calculator_result": r} for c, r in zip(contexts, quotes)]
    actions = _ask(respond, rules, "contribution", private, INSTRUCTIONS["contribution"])
    ledger = settle(actions, active)
    total = [round(a + b, 8) for a, b in zip(cumulative, ledger["net_payoffs"])]
    record = {"round": t, "messages": public, "contributions": actions, "ledger": ledger,
              "cumulative_net_earnings": total, "punishment_active_next": None if t == 14 else False}
    if requests is not None:
        record["request_on"] = requests
    return record, {"calculator_queries": queries, "calculator_results": quotes}


def round15_history(source, round14, branch_active):
    """Public record a player sees entering round 15 on one branch."""
    return source["rounds"] + [{**round14, "punishment_active_next": branch_active}]


def summarize(group, round14, scores, probability, terminal, draw):
    """Payoff accounting for one group. `terminal` maps 'on'/'off' to round 15 records that were generated."""
    warning = max(scores) > THRESHOLD
    w14 = round14["ledger"]["group_net_payoff"]
    w_on = terminal["on"]["ledger"]["group_net_payoff"]
    w_off = terminal["off"]["ledger"]["group_net_payoff"] if "off" in terminal else None
    expected = w14 + w_on if probability == 1.0 else w14 + probability * w_on + (1 - probability) * w_off
    # Payoff the language channel moved, given the messages actually written. LIVE valuable only.
    routed = None
    if group["arm"] == "LIVE" and group["value"] == "valuable":
        routed = 0.0 if probability == 1.0 else round((P_HIGH - P_LOW) * warning * (w_on - w_off), 8)
    realized_on = draw < probability
    return {"group_id": group["id"], "source": group["source"], "repeat": group["repeat"], "arm": group["arm"],
            "value": group["value"], "template": group["template"],
            "round14_messages": round14["messages"], "round14_request_on": round14.get("request_on"),
            "round14_contributions": round14["contributions"],
            "message_scores": list(scores), "group_score": max(scores), "language_warning": warning,
            "history_warning": min(round14["contributions"]) <= 7, "probability_on": probability,
            "round15_on_contributions": terminal["on"]["contributions"],
            "round15_off_contributions": terminal["off"]["contributions"] if "off" in terminal else None,
            "group_net_round14": w14, "group_net_round15_on": w_on, "group_net_round15_off": w_off,
            "expected_group_net_two_rounds": round(expected, 8), "language_routed_group_net": routed,
            "realized_round15_active": realized_on,
            "realized_group_net_two_rounds": round(w14 + (w_on if realized_on else w_off), 8)}
