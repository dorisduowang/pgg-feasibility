"""Neutral 15 round coordinator with no API adapter or collection command."""
import json

from formal_interface import (SCORER_MODEL, SCORER_REVISION, family_fingerprints,
                              render_prompts, render_rules)
from no_punishment_game import PLAYERS, parse_response
from payoffs import ROUNDS, quote, settle
from policy import bind_language_policy, group_language_score, next_policy_state


def play_game(respond, record, *, institution, group_id, scorer=None, calibration=None):
    # Validate language binding before any response callback can run.
    if not isinstance(group_id, str) or not group_id.strip():
        raise ValueError("Provide a group identifier")
    threshold, calibration_id = None, None
    if institution == "history_language":
        spec = getattr(scorer, "spec", {})
        if (not callable(scorer) or not isinstance(spec, dict)
                or spec.get("model_id") != SCORER_MODEL or spec.get("revision") != SCORER_REVISION):
            raise ValueError("Use the pinned language scorer")
        binding = bind_language_policy(scorer, calibration, family_fingerprints(getattr(scorer, "fingerprint", None)),
                                       evaluation_groups=[group_id])
        threshold = binding["threshold"]
        calibration_id = binding["scorer_spec"]["calibration_id"]
    elif scorer is not None or calibration is not None:
        raise ValueError("This institution does not use a language binding")
    render_rules(institution, language_threshold=threshold)
    history, cumulative, active = [], [0.0] * 4, False

    def emit(event):
        record(json.loads(json.dumps(event, allow_nan=False)))

    def ask(stage, contexts, t):
        prompts = render_prompts(stage, contexts, institution=institution, language_threshold=threshold)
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
        messages = ask("message", contexts, t)
        public = dict(zip(PLAYERS, messages))
        contexts = [{**context, "current_public_messages": public} for context in contexts]
        queries = ask("calculator", contexts, t)
        quotes = [None if query is None else [quote(c, query["assumed_other_contributions"], active)
                  for c in query["candidate_contributions"]] for query in queries]
        emit({"event": "private_calculator_results", "audience": "host_only", "round": t,
              "player_order": PLAYERS, "queries": queries, "results": quotes})
        private = [{**context, "own_calculator_result": result}
                   for context, result in zip(contexts, quotes)]
        actions = ask("contribution", private, t)
        ledger = settle(actions, active)
        scores, score = None, None
        if institution == "history_language" and t >= 2:
            previous = [history[-1]["messages"][player] for player in PLAYERS]
            scores = scorer(previous, list(messages))
            score = group_language_score(scores)
        following = next_policy_state(actions, t, institution, score=score, threshold=threshold)
        cumulative = [round(a + b, 8) for a, b in zip(cumulative, ledger["net_payoffs"])]
        current = {"round": t, "messages": public, "contributions": actions,
                   "ledger": ledger, "cumulative_net_earnings": list(cumulative),
                   "punishment_active_next": following["next_active"]}
        history.append(current)
        emit({"event": "completed_round", **current})
        emit({"event": "policy_check", "audience": "host_only", **following,
              "message_scores": scores, "calibration_id": calibration_id})
        active = following["next_active"]
    return {"status": "protocol_completed", "group_id": group_id, "institution": institution,
            "completed_rounds": ROUNDS, "player_order": PLAYERS, "rounds": history,
            "individual_cumulative_net_payoffs": cumulative,
            "group_cumulative_net_payoff": round(sum(cumulative), 8), "calibration_id": calibration_id}
