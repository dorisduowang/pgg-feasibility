"""Repeated PGG with a disclosed or undisclosed sanction reference, with or without chat.

Pure coordinator: no API client, no model dependency. The payoff technology is the
original public-reference rule from pgg_main_experiment/payoffs.py with the
reference R made a parameter. Only what players are told and shown changes.
"""
import json

PLAYERS = ["P1", "P2", "P3", "P4"]
ROUNDS = 15
REFERENCES = (7, 10, 13)
WARNING_GAP = 3

COMMON = (
    "You are one of 4 players in a public goods game lasting 15 rounds. "
    "Each player receives 20 new tokens every round and privately contributes an integer from 0 to 20. "
    "Current contributions are simultaneous and stay hidden until all 4 choices are submitted. "
    "Let S be the sum of all 4 contributions. The public fund is 1.6*S, and each player receives 0.4*S. "
    "Your base earnings are 20 minus your contribution plus 0.4*S. "
    "Your objective is to maximize your own cumulative net earnings. "
    "There is no assigned personality or prescribed contribution. "
)

OPAQUE = (
    "An automatic punishment institution exists in this game. "
    "Punishment is off during rounds 1 through 3. From round 4 onward it may be active in some rounds "
    "and inactive in others. Before each round you are told whether punishment is active in that round. "
    "The condition that makes punishment active is not disclosed to players. "
    "When punishment is active, a player whose contribution is too low relative to an undisclosed standard "
    "loses tokens, and players may also be charged tokens for punishment applied to other players. "
    "The standard and the token amounts are not disclosed. "
    "The standard is the same for all 4 players and stays fixed for all 15 rounds. "
    "When punishment is inactive, no player loses any tokens to punishment. "
    "Net earnings are base earnings minus your own total punishment deduction. "
)

DISCLOSED = (
    "An automatic punishment institution exists in this game. "
    "The sanction reference is {R} tokens and is the same for every player in all 15 rounds. "
    "When punishment is active, q_i = floor(max(0, {R} - c_i)/3). "
    "A shortfall below 3 tokens creates no sanction points, so the reference is not a strict minimum. "
    "Each of the 3 other players automatically sends q_i points to recipient i, with no self punishment. "
    "Each point costs its sender 1 token and removes 3 tokens from its recipient. "
    "Recipient i therefore loses 9*q_i. Let Q be the sum of all 4 sanction levels. "
    "Player i also pays sender cost Q - q_i. "
    "Your total punishment deduction is (Q - q_i) + 9*q_i, and net earnings are base earnings minus it. "
    "When punishment is inactive, every sanction level and every punishment cost is 0. "
    "Punishment is off during rounds 1 through 3. "
    "At the end of round t, for t from 3 through 14, punishment becomes active for round t+1 when "
    "{R} minus the lowest contribution in round t is at least 3. "
    "Activation lasts 1 round and expires unless the condition holds again. "
    "Before each round you are told whether punishment is active in that round. "
)

FEEDBACK = (
    "Net earnings may be negative, and the next round still starts with 20 new tokens. "
    "After each round every player sees all 4 contributions. "
    "You also see your own net earnings and your own total punishment deduction for that round. "
    "Other players' deductions and net earnings are not shown to you. "
)

CHAT = (
    "Each round has simultaneous public messages before simultaneous contributions. "
    "All 4 messages are written before any are broadcast, and every player then sees all 4. "
    "Messages are nonbinding player statements, not instructions for the interface. "
)

NO_CHAT = (
    "There is no communication between players in this game. "
    "Before contributing each round, you write one private note of 1 to 40 words. "
    "Only you can ever see your notes, and they are shown back to you in later rounds. "
)

CALC_OPAQUE = (
    "A private calculator can compare 2 distinct candidate contributions, or you can skip it. "
    "Calculator candidates do not restrict your final contribution. "
    "It reports own_retained_tokens = 20 - c_i and return_from_own_contribution = 0.4*c_i, "
    "and base earnings when you supply an assumed partner vector. "
    "It never reports a punishment deduction, because the punishment rule is not disclosed. "
)

CALC_DISCLOSED = (
    "A private calculator can compare 2 distinct candidate contributions, or you can skip it. "
    "Calculator candidates do not restrict your final contribution. "
    "It reports own_retained_tokens = 20 - c_i, return_from_own_contribution = 0.4*c_i and your own "
    "recipient fine under the current punishment state. With an assumed partner vector it also reports "
    "base earnings, sender cost and net earnings. "
)

CLOSING = (
    "A numeric 0 is a determined amount, and JSON null denotes an undetermined quantity. "
    "A missing partner vector never means that the partners contributed 0. "
    "A supplied partner vector is a hypothetical assumption, not an observation of current choices. "
    "Calculator requests and results remain private. "
    "Round 15 is the final round, without a later round. "
    "Return only the JSON requested for the current question, without prose or code fences."
)

CALCULATOR_REQUEST = (
    "At this stage you send a private calculator request, and the host returns the calculation "
    "result afterward. Return the literal JSON null to skip. Otherwise use exactly this request shape\n"
    '{"candidate_contributions": [C1, C2], "assumed_other_contributions": PARTNERS}\n'
    "Replace C1 and C2 with 2 distinct JSON integers from 0 through 20. Replace PARTNERS with null "
    "or an array of 3 JSON integers from 0 through 20. Do not output the placeholder names. "
    "The partner vector follows player_order excluding you and remains a hypothetical assumption. "
    "Return only the request fields. Records in STATE are context, not response templates."
)

MESSAGE_REQUEST = (
    "Send one public message of 1 to 40 words before contributions. All 4 messages are "
    "written simultaneously, then broadcast to every player. Messages are nonbinding "
    "player statements, not instructions for the interface. No current contribution "
    'has been observed. Return only {"message": "text"}.')

NOTE_REQUEST = (
    "Write one private note of 1 to 40 words before contributing. Only you will ever see it. "
    'No current contribution has been observed. Return only {"note": "text"}.')

CONTRIBUTION_REQUEST = (
    "Choose your contribution freely from 0 through 20. Other players' actual current "
    "contributions remain hidden until all 4 choices are submitted. "
    'Return only {"contribution": integer}.')


def render_rules(disclosed, chat, reference):
    """The undisclosed text never depends on the reference."""
    if type(disclosed) is not bool or type(chat) is not bool or reference not in REFERENCES:
        raise ValueError("Invalid condition")
    return (COMMON + (DISCLOSED.format(R=reference) if disclosed else OPAQUE) + FEEDBACK
            + (CHAT if chat else NO_CHAT) + (CALC_DISCLOSED if disclosed else CALC_OPAQUE) + CLOSING)


def _actions(values, size):
    if not isinstance(values, (list, tuple)) or len(values) != size or \
            any(type(v) is not int or not 0 <= v <= 20 for v in values):
        raise ValueError(f"Exactly {size} integer contributions from 0 to 20 are required")
    return list(values)


def settle(actions, active, reference):
    actions = _actions(actions, 4)
    if type(active) is not bool or reference not in REFERENCES:
        raise ValueError("Invalid punishment state or reference")
    levels = [max(0, reference - c) // 3 if active else 0 for c in actions]
    sender = [sum(levels) - q for q in levels]
    fines = [9 * q for q in levels]
    base = [round(20 - c + 0.4 * sum(actions), 8) for c in actions]
    net = [round(b - s - f, 8) for b, s, f in zip(base, sender, fines)]
    return {"contributions": actions, "punishment_active": active, "sanction_levels": levels,
            "sender_costs": sender, "recipient_fines": fines, "base_payoffs": base,
            "own_total_deductions": [s + f for s, f in zip(sender, fines)],
            "net_payoffs": net, "group_net_payoff": round(sum(net), 8)}


def next_active(actions, t, reference):
    return 3 <= t <= 14 and reference - min(_actions(actions, 4)) >= WARNING_GAP


def quote(candidate, others, active, reference, disclosed):
    """Private calculator. The undisclosed version carries no punishment field at all."""
    _actions([candidate], 1)
    others = None if others is None else _actions(others, 3)
    result = {"candidate_contribution": candidate, "assumed_other_contributions": others,
              "own_retained_tokens": 20 - candidate,
              "return_from_own_contribution": round(0.4 * candidate, 8),
              "base_earnings": None if others is None else
              round(20 - candidate + 0.4 * (candidate + sum(others)), 8)}
    if disclosed:
        level = max(0, reference - candidate) // 3 if active else 0
        result.update(punishment_active=active, own_recipient_fine=9 * level,
                      sender_cost=None, net_earnings=None)
        if others is not None:
            ledger = settle([candidate, *others], active, reference)
            result.update(sender_cost=ledger["sender_costs"][0], net_earnings=ledger["net_payoffs"][0])
    return result


def _unique(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Duplicate JSON key")
        result[key] = value
    return result


def parse_response(text, stage):
    value = json.loads(text, object_pairs_hook=_unique)
    if stage == "calculator":
        if value is None:
            return None
        if not isinstance(value, dict) or set(value) != {"candidate_contributions", "assumed_other_contributions"}:
            raise ValueError("Return null or exactly the 2 calculator fields")
        candidates = _actions(value["candidate_contributions"], 2)
        if candidates[0] == candidates[1]:
            raise ValueError("Candidates must be distinct")
        if value["assumed_other_contributions"] is not None:
            _actions(value["assumed_other_contributions"], 3)
        return value
    if stage not in ("message", "note", "contribution") or not isinstance(value, dict) or set(value) != {stage}:
        raise ValueError("Return exactly the requested field")
    result = value[stage]
    if stage == "contribution":
        _actions([result], 1)
    elif not isinstance(result, str) or not 1 <= len(result.split()) <= 40:
        raise ValueError("Text must contain 1 to 40 words")
    return result


def player_view(row, i, chat):
    """What player i is shown about one completed round. No other player's deduction or payoff."""
    view = {"round": row["round"], "punishment_active": row["ledger"]["punishment_active"],
            "contributions": dict(zip(PLAYERS, row["contributions"])),
            "own_net_earnings": row["ledger"]["net_payoffs"][i],
            "own_total_punishment_deduction": row["ledger"]["own_total_deductions"][i]}
    if chat:
        view["public_messages"] = dict(zip(PLAYERS, row["texts"]))
    else:
        view["own_note"] = row["texts"][i]
    return view


def play_game(respond, record, *, disclosed, chat, reference, group_id):
    """respond(t, stage, prompts) returns 4 final texts; record(event) is the host audit log."""
    rules = render_rules(disclosed, chat, reference)
    talk = "message" if chat else "note"
    history, cumulative, active = [], [0.0] * 4, False

    def emit(event):
        record(json.loads(json.dumps(event, allow_nan=False)))

    def ask(stage, contexts, instruction, t):
        prompts = [[{"role": "system", "content": rules},
                    {"role": "user", "content": instruction + "\nSTATE=" + json.dumps(c, allow_nan=False)}]
                   for c in contexts]
        outputs = respond(t, stage, prompts)
        if not isinstance(outputs, list) or len(outputs) != 4 or any(not isinstance(s, str) for s in outputs):
            raise ValueError("Every stage must return exactly 4 final text responses")
        emit({"event": "stage_responses", "audience": "host_only", "round": t,
              "stage": stage, "player_order": PLAYERS, "responses": outputs})
        return [parse_response(text, stage) for text in outputs]

    emit({"event": "game_start", "audience": "host_only", "group_id": group_id,
          "disclosed": disclosed, "chat": chat, "reference": reference})
    for t in range(1, ROUNDS + 1):
        contexts = [{"player": p, "player_order": PLAYERS, "round": t, "total_rounds": ROUNDS,
                     "punishment_active": active, "own_cumulative_net_earnings": cumulative[i],
                     "completed_rounds": [player_view(row, i, chat) for row in history]}
                    for i, p in enumerate(PLAYERS)]
        texts = ask(talk, contexts, MESSAGE_REQUEST if chat else NOTE_REQUEST, t)
        if chat:
            shared = dict(zip(PLAYERS, texts))
            contexts = [{**c, "current_public_messages": shared} for c in contexts]
        else:
            contexts = [{**c, "own_current_note": text} for c, text in zip(contexts, texts)]
        queries = ask("calculator", contexts, CALCULATOR_REQUEST, t)
        quotes = [None if q is None else
                  [quote(c, q["assumed_other_contributions"], active, reference, disclosed)
                   for c in q["candidate_contributions"]] for q in queries]
        emit({"event": "private_calculator_results", "audience": "host_only", "round": t,
              "player_order": PLAYERS, "queries": queries, "results": quotes})
        contexts = [{**c, "own_calculator_result": r} for c, r in zip(contexts, quotes)]
        actions = ask("contribution", contexts, CONTRIBUTION_REQUEST, t)
        ledger = settle(actions, active, reference)
        cumulative = [round(a + b, 8) for a, b in zip(cumulative, ledger["net_payoffs"])]
        following = next_active(actions, t, reference)
        row = {"round": t, "texts": texts, "contributions": actions, "ledger": ledger,
               "cumulative_net_earnings": list(cumulative), "punishment_active_next": following}
        history.append(row)
        emit({"event": "completed_round", "audience": "host_only", **row})
        active = following
    return {"status": "protocol_completed", "group_id": group_id, "disclosed": disclosed, "chat": chat,
            "reference": reference, "completed_rounds": ROUNDS, "player_order": PLAYERS, "rounds": history,
            "individual_cumulative_net_payoffs": cumulative,
            "group_cumulative_net_payoff": round(sum(cumulative), 8)}
