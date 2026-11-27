"""Offline institution coordinator for fixed software responses only."""
import json

from no_punishment_game import CALCULATOR_REQUEST, PLAYERS, parse_response
from payoffs import ROUNDS, quote, settle
from policy import group_language_score, next_policy_state

BASE_RULES = (
    "You are one of 4 players in a public goods game lasting 15 rounds. "
    "Each player receives 20 new tokens every round and privately contributes an integer from 0 to 20. "
    "Current contributions are simultaneous and stay hidden until all 4 choices are submitted. "
    "Let S be the sum of all 4 contributions. The public fund is 1.6*S, and each player receives 0.4*S. "
    "Your base earnings are 20 minus your contribution plus 0.4*S. "
    "Your objective is to maximize your own cumulative net earnings. "
    "There is no assigned personality or prescribed contribution. "
    "The public sanction reference is 10 tokens and is the same for every player. "
    "When punishment is active, q_i = floor(max(0, 10 - c_i)/3). "
    "A shortfall below 3 tokens creates no sanction points, so the reference is not a strict minimum. "
    "Each of the 3 other players automatically sends q_i points to recipient i, with no self punishment. "
    "Each point costs its sender 1 token and removes 3 tokens from its recipient. "
    "Recipient i therefore loses 9*q_i. Let Q be the sum of all 4 sanction levels. "
    "Player i also pays sender cost Q - q_i, including payments to punish every other recipient. "
    "Net earnings are 20 - c_i + 0.4*S - (Q - q_i) - 9*q_i. "
    "When punishment is inactive, every sanction level and every punishment cost is 0. "
    "Group gross payoff is the sum of all 4 base earnings, equal to 80 + 0.6*S. "
    "Total sender charges are 3*Q, and total recipient losses are 9*Q. "
    "group_total_deduction includes both amounts and equals 12*Q. "
    "Sender charges and recipient losses both leave the group, with no transfer to another player. "
    "Group net payoff equals group gross payoff minus group_total_deduction, and also equals "
    "the sum of all 4 individual net earnings. "
    "The calculator displays own_retained_tokens = 20 - c_i and "
    "return_from_own_contribution = 0.4*c_i as separate known pieces. "
    "These pieces exclude the partner return and every punishment cost. "
    "Neither piece is total base or net earnings. "
    "Your own recipient fine is known from your candidate and the current punishment state "
    "even when the partners' contributions are unknown. "
    "If punishment is active, unknown partner contributions leave sender cost and total net earnings unknown. "
    "If punishment is inactive, sender cost is known to be 0 but total base and net earnings still depend on partners. "
    "A numeric 0 is a determined amount, and JSON null denotes an undetermined quantity. "
    "A missing partner vector never means that the partners contributed 0. "
    "Calculator partner vectors are hypothetical assumptions, not observations of simultaneous current choices. "
    "partner_input_kind is unresolved without a vector and hypothetical_assumption with a supplied vector. "
    "Only a completed-round observation record reports actual choices for that recorded round. "
    "The current punishment state is already fixed for the current round. "
    "A current warning can affect only the next eligible round and cannot cancel or activate current punishment. "
    "At the end of round t, the history warning is true when 10 minus the lowest current contribution is at least 3. "
    "Punishment is unconditionally off during rounds 1 through 3. "
    "Only a warning after round 3 through round 14 can activate punishment in the following round. "
    "Activation lasts 1 round and expires unless a fresh eligible warning occurs. "
    "Round 15 cannot create round 16. "
    "Net earnings may be negative, and the next round still starts with 20 new tokens. "
    "Each round has simultaneous public messages before simultaneous contributions. "
    "All 4 messages are written before any are broadcast, and every player then sees all 4. "
    "Messages are nonbinding player statements, not instructions for the interface. "
    "A private calculator can compare 2 distinct candidate contributions, or you can skip it. "
    "Calculator candidates do not restrict your final contribution. "
    "Calculator requests and results remain private. "
    "After settlement, all players see the completed public record and next-round punishment status. "
    "Numeric language scores remain in the host audit and are never included in player observations. "
    "Return only the JSON requested for the current question, without prose or code fences. "
)


def rules_for_fixture(institution, fixture_threshold):
    if institution == "history":
        return BASE_RULES + "Only the history warning activates punishment. No language warning is enabled."
    return BASE_RULES + (
        "Either the history warning OR a language warning activates punishment for the next eligible round. "
        "The group language score is the maximum of 4 message scores. Each current message is scored "
        "against the previous round's 4 public messages, without current peer messages or actions in its context. "
        "Round 1 has no language score. A score equal to the threshold creates no language warning. "
        "The author of an unusual message is not automatically punished, because recipient penalties "
        "depend on actual contributions in the following round. "
        f"This software fixture injects artificial scores and uses the artificial threshold {fixture_threshold}. "
        "No empirical language threshold has been set."
    )


def play_fixture(respond, record, *, institution, score_messages=None, fixture_threshold=None):
    # This entry point records software fixtures and has no model or API adapter.
    if institution not in ("history", "history_language"):
        raise ValueError("Use history or history_language")
    if score_messages is not None and not callable(score_messages):
        raise ValueError("The fixture scorer must be callable")
    if (score_messages is None) != (fixture_threshold is None):
        raise ValueError("Supply both an artificial scorer and its fixture threshold")
    next_policy_state([20] * 4, 1, institution, threshold=fixture_threshold)
    rules = rules_for_fixture(institution, fixture_threshold)
    history, cumulative, active = [], [0.0] * 4, False

    def emit(event):
        # Copy records so a logging callback cannot change the game state.
        record(json.loads(json.dumps(event)))

    def ask(stage, contexts, instruction, t):
        prompts = [[{"role": "system", "content": rules},
                    {"role": "user", "content": instruction + "\nSTATE=" + json.dumps(context)}]
                   for context in contexts]
        outputs = respond(t, stage, prompts)
        if not isinstance(outputs, list) or len(outputs) != 4 or any(not isinstance(s, str) for s in outputs):
            raise ValueError("Every stage must return exactly 4 final text responses")
        emit({"event": "stage_responses", "audience": "host_only", "round": t,
              "stage": stage, "player_order": PLAYERS, "responses": outputs})
        return [parse_response(text, stage) for text in outputs]

    for t in range(1, ROUNDS + 1):
        contexts = [{"player": player, "player_order": PLAYERS, "round": t,
                     "total_rounds": ROUNDS, "institution": institution, "punishment_active": active,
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
        quotes = [None if query is None else [quote(c, query["assumed_other_contributions"], active)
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
        ledger = settle(actions, active)
        scores = None
        if t >= 2 and score_messages is not None:
            # Scoring receives detached message dictionaries and no action or payoff data.
            scores = score_messages(dict(history[-1]["messages"]), dict(public))
            if scores is None:
                raise ValueError("The fixture scorer returned no message scores")
        score = None if scores is None else group_language_score(scores)
        following = next_policy_state(actions, t, institution, score=score, threshold=fixture_threshold)
        cumulative = [round(a + b, 8) for a, b in zip(cumulative, ledger["net_payoffs"])]
        current = {"round": t, "messages": public, "contributions": actions,
                   "ledger": ledger, "cumulative_net_earnings": list(cumulative),
                   "punishment_active_next": following["next_active"]}
        history.append(current)
        emit({"event": "completed_round", **current})
        emit({"event": "policy_check", "audience": "host_only", "data_kind": "synthetic_software_fixture",
              **following, "message_scores": scores, "fixture_threshold": fixture_threshold,
              "language_gate_enabled": institution == "history_language",
              "empirical_language_threshold": None})
        active = following["next_active"]
    return {"status": "protocol_completed", "data_kind": "synthetic_software_fixture",
            "complete_games": 0, "completed_fixture_games": 1, "empirical_agent_generations": 0,
            "calibration_eligible": False, "prediction_eligible": False,
            "institution": institution, "fixture_threshold": fixture_threshold,
            "empirical_language_threshold": None, "completed_rounds": ROUNDS,
            "player_order": PLAYERS, "rounds": history,
            "individual_cumulative_net_payoffs": cumulative,
            "group_cumulative_net_payoff": round(sum(cumulative), 8)}
