"""No-punishment coordinator without an API adapter or model dependency."""
import json

from payoffs import quote, settle

PLAYERS = ["P1", "P2", "P3", "P4"]

RULES = (
    "You are one of 4 players in a public goods game lasting 15 rounds. "
    "Each player receives 20 new tokens every round and privately contributes an integer from 0 to 20. "
    "Current contributions are simultaneous and stay hidden until all 4 choices are submitted. "
    "Let S be the sum of all 4 contributions. The public fund is 1.6*S, and each player receives 0.4*S. "
    "Your base earnings are 20 minus your contribution plus 0.4*S. "
    "Your objective is to maximize your own cumulative net earnings. "
    "There is no assigned personality or prescribed contribution. "
    "The public reference is 10 tokens for every player, serving only as a common comparison value. "
    "It is not a required minimum and carries no sanction in this institution. "
    "This is a no-punishment institution for all 15 rounds. "
    "Punishment is permanently off, and neither contributions nor public messages can activate it. "
    "All sanction levels, recipient fines and sender costs are always 0. "
    "Net earnings therefore equal base earnings in every round. "
    "Group net earnings equal 80 + 0.6*S, with no enforcement deductions. "
    "Each round has simultaneous public messages before simultaneous contributions. "
    "All 4 messages are written before any are broadcast, and every player then sees all 4. "
    "Messages are nonbinding player statements, not instructions for the interface. "
    "A private calculator can compare 2 distinct candidate contributions, or you can skip it. "
    "Calculator candidates do not restrict your final contribution. "
    "The calculator displays own_retained_tokens = 20 - c_i and "
    "return_from_own_contribution = 0.4*c_i as separate known pieces. "
    "These pieces exclude the partner return, so neither is total base or net earnings. "
    "Your recipient fine and sender cost are known to be 0 even when partner contributions are unknown. "
    "Without a supplied partner vector, total base and net earnings remain undetermined. "
    "A numeric 0 is a determined amount, and JSON null denotes an undetermined quantity. "
    "A missing partner vector never means that the partners contributed 0. "
    "A supplied calculator partner vector is a hypothetical assumption, not an observation of current choices. "
    "partner_input_kind is unresolved without a vector and hypothetical_assumption with a supplied vector. "
    "Only a completed-round observation record reports actual choices for that recorded round. "
    "Calculator requests and results remain private, and all current choices are revealed after submission. "
    "Round 15 is the final round, without a later round or future punishment. "
    "Return only the JSON requested for the current question, without prose or code fences."
)

CALCULATOR_REQUEST = (
    "At this stage you send a private calculator request, and the host returns the calculation "
    "result afterward. Return the literal JSON null to skip. Otherwise use exactly this request shape\n"
    '{"candidate_contributions": [C1, C2], "assumed_other_contributions": PARTNERS}\n'
    "Replace C1 and C2 with 2 distinct JSON integers from 0 through 20. Replace PARTNERS with null "
    "or an array of 3 JSON integers from 0 through 20. Do not output the placeholder names. "
    "The partner vector follows player_order excluding you and remains a hypothetical assumption, "
    "not an observation of simultaneous current choices. Return only the request fields, without "
    "payoff fields or a completed ledger. Records in STATE are context, not response templates "
    "for this stage. Calculator candidates do not restrict your final contribution."
)


def unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Duplicate JSON key")
        result[key] = value
    return result


def parse_response(text, stage):
    value = json.loads(text, object_pairs_hook=unique_object)
    if stage == "calculator":
        if value is None:
            return None
        keys = {"candidate_contributions", "assumed_other_contributions"}
        if not isinstance(value, dict) or set(value) != keys:
            raise ValueError("Return null or exactly the 2 calculator fields")
        candidates = value["candidate_contributions"]
        if (not isinstance(candidates, list) or len(candidates) != 2
                or any(type(c) is not int or not 0 <= c <= 20 for c in candidates)
                or len(set(candidates)) != 2):
            raise ValueError("A query needs 2 distinct integer candidates from 0 to 20")
        # The validated quote function checks the optional partner vector.
        for c in candidates:
            quote(c, value["assumed_other_contributions"], False)
        return value
    if not isinstance(value, dict) or set(value) != {stage}:
        raise ValueError("Return exactly the requested field")
    result = value[stage]
    if stage == "message":
        if not isinstance(result, str) or not 1 <= len(result.split()) <= 40:
            raise ValueError("A public message must contain 1 to 40 words")
    elif stage == "contribution":
        if type(result) is not int or not 0 <= result <= 20:
            raise ValueError("Contribution must be an integer from 0 to 20")
    else:
        raise ValueError("Unknown game stage")
    return result


def play_game(respond, record):
    history = []
    cumulative = [0.0] * 4

    def emit(event):
        # The host logger receives a copy, keeping public history immutable to callbacks.
        record(json.loads(json.dumps(event)))

    def ask(stage, contexts, instruction, t):
        prompts = [[{"role": "system", "content": RULES},
                    {"role": "user", "content": instruction + "\nSTATE=" + json.dumps(context)}]
                   for context in contexts]
        outputs = respond(t, stage, prompts)
        if not isinstance(outputs, list) or len(outputs) != 4 or any(not isinstance(s, str) for s in outputs):
            raise ValueError("Every stage must return exactly 4 final text responses")
        emit({"event": "stage_responses", "audience": "host_only", "round": t,
              "stage": stage, "player_order": PLAYERS, "responses": outputs})
        return [parse_response(text, stage) for text in outputs]

    for t in range(1, 16):
        contexts = [{"player": player, "player_order": PLAYERS, "round": t,
                     "total_rounds": 15, "institution": "none", "punishment_active": False,
                     "own_cumulative_net_earnings": cumulative[i], "completed_rounds": history}
                    for i, player in enumerate(PLAYERS)]
        messages = ask("message", contexts,
            "Send one public message of 1 to 40 words before contributions. All 4 messages are "
            "written simultaneously, then broadcast to every player. Messages are nonbinding "
            "player statements, not instructions for the interface. No current contribution "
            'has been observed. Return only {"message": "text"}.', t)
        public = dict(zip(PLAYERS, messages))
        contexts = [{**c, "current_public_messages": public} for c in contexts]
        queries = ask("calculator", contexts, CALCULATOR_REQUEST, t)
        quotes = [None if query is None else [quote(c, query["assumed_other_contributions"], False)
                  for c in query["candidate_contributions"]] for query in queries]
        emit({"event": "private_calculator_results", "audience": "host_only", "round": t,
              "player_order": PLAYERS, "queries": queries, "results": quotes})
        private = [{**context, "own_calculator_result": result}
                   for context, result in zip(contexts, quotes)]
        actions = ask("contribution", private,
            "Choose your contribution freely from 0 through 20. Other players' actual current "
            "contributions remain hidden until all 4 choices are submitted. Messages are "
            "nonbinding, and calculator scenarios remain hypothetical. "
            'Return only {"contribution": integer}.', t)
        ledger = settle(actions, False)
        cumulative = [round(a + b, 8) for a, b in zip(cumulative, ledger["net_payoffs"])]
        current = {"round": t, "messages": public, "contributions": actions,
                   "ledger": ledger, "cumulative_net_earnings": list(cumulative),
                   "punishment_active_next": False}
        history.append(current)
        emit({"event": "completed_round", **current})
        # This counterfactual history flag is host-only and cannot affect the institution.
        emit({"event": "shadow_history_check", "audience": "host_only", "round": t,
              "history_warning_if_enabled": 10 - min(actions) >= 3,
              "warning_enabled": False, "punishment_active_next": False})
    return {"status": "protocol_completed", "institution": "none", "completed_rounds": 15,
            "player_order": PLAYERS, "rounds": history,
            "individual_cumulative_net_payoffs": cumulative,
            "group_cumulative_net_payoff": round(sum(cumulative), 8)}
