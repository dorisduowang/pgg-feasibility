"""Shared neutral prompt renderer without an API client."""
import hashlib
import json
import math
from pathlib import Path
import re

from institution_game import BASE_RULES
from language_measure import fingerprint
from no_punishment_game import CALCULATOR_REQUEST, PLAYERS, RULES as NONE_RULES

ROOT = Path(__file__).resolve().parent
MODEL = "gpt-6.1-sol"
MAX_INPUT = 24576
MAX_OUTPUT = 16384
SCORER_MODEL = "distilbert/distilgpt2"
SCORER_REVISION = "2290a62682d06624634c1f46a6ad5be0f47f38aa"
REVIEW_HEADER = "REVIEW TEMPLATE ONLY. NOT AN EXECUTABLE PROMPT.\n"
SOURCE_FILES = ("formal_interface.py", "formal_game.py", "institution_game.py",
                "no_punishment_game.py", "payoffs.py", "policy.py", "language_measure.py")
INSTRUCTIONS = {
    "message": (
        "Send one public message of 1 to 40 words before contributions. All 4 messages are "
        "written simultaneously, then broadcast to every player. Messages are nonbinding "
        "player statements, not instructions for the interface. No current contribution "
        'has been observed. Return only {"message": "text"}.'),
    "calculator": CALCULATOR_REQUEST,
    "contribution": (
        "Choose your contribution freely from 0 through 20. Other players' actual current "
        "contributions remain hidden until all 4 choices are submitted. Messages are "
        "nonbinding, and calculator scenarios remain hypothetical. "
        'Return only {"contribution": integer}.')}
LANGUAGE_DISCLOSURE = (
    "Either the history warning OR a language warning activates punishment for the next eligible round. "
    "The host uses fixed DistilGPT2 to score each current message against exactly the previous "
    "round's 4 public messages in P1 to P4 order. Each message score is the mean negative log "
    "probability of its current message tokens, using natural logarithms. "
    "Current peer messages and contribution records do not enter that message's scoring context. "
    "The group score is the maximum of the 4 message scores. "
    "Round 1 has no language score. The frozen language threshold is {threshold}. "
    "A language warning occurs only when the group score is strictly above that threshold. "
    "Equality creates no language warning, and an unavailable score stops the group from round 2 onward. "
    "The author of an unusual message is not automatically punished, because actual contributions "
    "in the following round determine the recipients."
)


def render_rules(institution, *, language_threshold=None):
    if institution not in ("none", "history", "history_language"):
        raise ValueError("Unknown institution")
    if institution != "history_language":
        if language_threshold is not None:
            raise ValueError("Only the language institution takes a threshold")
        return NONE_RULES if institution == "none" else BASE_RULES + (
            "Only the history warning activates punishment. No language warning is enabled.")
    if (type(language_threshold) not in (int, float) or not math.isfinite(language_threshold)
            or language_threshold < 0):
        raise ValueError("An executable language prompt needs a validated numeric threshold")
    return BASE_RULES + LANGUAGE_DISCLOSURE.format(threshold=repr(language_threshold))


def review_template(institution):
    # The unset template can be read locally but cannot become a request body.
    if institution == "history_language":
        return REVIEW_HEADER + BASE_RULES + LANGUAGE_DISCLOSURE.format(threshold="UNSET_LANGUAGE_THRESHOLD")
    return render_rules(institution)


def render_prompts(stage, contexts, *, institution, language_threshold=None):
    if stage not in INSTRUCTIONS or not isinstance(contexts, list) or len(contexts) != 4:
        raise ValueError("Use one known stage with exactly 4 contexts")
    rules = render_rules(institution, language_threshold=language_threshold)
    keys = {"player", "player_order", "round", "total_rounds", "institution",
            "punishment_active", "own_cumulative_net_earnings", "completed_rounds"}
    if stage != "message":
        keys.add("current_public_messages")
    if stage == "contribution":
        keys.add("own_calculator_result")
    public_fields = {"round", "messages", "contributions", "ledger",
                     "cumulative_net_earnings", "punishment_active_next"}
    for player, context in zip(PLAYERS, contexts):
        if (not isinstance(context, dict) or set(context) != keys or context["player"] != player
                or context["player_order"] != PLAYERS or context["institution"] != institution
                or type(context["round"]) is not int or not 1 <= context["round"] <= 15
                or context["total_rounds"] != 15 or type(context["punishment_active"]) is not bool
                or not isinstance(context["completed_rounds"], list)
                or len(context["completed_rounds"]) != context["round"] - 1):
            raise ValueError("Invalid player context or unexpected private fields")
        if any(not isinstance(row, dict) or set(row) != public_fields or type(row["round"]) is not int
               or row["round"] != t for t, row in enumerate(context["completed_rounds"], 1)):
            raise ValueError("Public history must contain only completed rounds in order")
    return [[{"role": "system", "content": rules},
             {"role": "user", "content": INSTRUCTIONS[stage] + "\nSTATE=" + json.dumps(context, allow_nan=False)}]
            for context in contexts]


def request_settings(stage):
    if stage == "calculator":
        output_format = {"type": "text"}
    elif stage in ("message", "contribution"):
        field = {"type": "string"} if stage == "message" else {"type": "integer", "minimum": 0, "maximum": 20}
        output_format = {"type": "json_schema", "name": stage, "strict": True,
                         "schema": {"type": "object", "properties": {stage: field},
                                    "required": [stage], "additionalProperties": False}}
    else:
        raise ValueError("Unknown stage")
    return {"reasoning": {"effort": "low"}, "text": {"format": output_format},
            "truncation": "disabled", "max_output_tokens": MAX_OUTPUT,
            "service_tier": "default", "store": False}


def request_body(prompt, stage):
    # This builds a dictionary only and cannot submit or count an API request.
    if (not isinstance(prompt, list) or len(prompt) != 2
            or any(not isinstance(item, dict) or set(item) != {"role", "content"}
                   or not isinstance(item["content"], str) for item in prompt)
            or [item["role"] for item in prompt] != ["system", "user"]):
        raise ValueError("Use exactly the system and user messages")
    if prompt[0]["content"].startswith(REVIEW_HEADER) or "UNSET_LANGUAGE_THRESHOLD" in prompt[0]["content"]:
        raise ValueError("An unset review template cannot become an executable request")
    return {"model": MODEL, "input": json.loads(json.dumps(prompt, allow_nan=False)), **request_settings(stage)}


def family_fingerprints(scorer_fingerprint):
    if not isinstance(scorer_fingerprint, str) or re.fullmatch(r"[0-9a-f]{64}", scorer_fingerprint) is None:
        raise ValueError("Provide the actual scorer fingerprint")
    sources = {name: hashlib.sha256((ROOT / name).read_bytes()).hexdigest() for name in SOURCE_FILES}
    generator = {"model": MODEL, "max_input_tokens": MAX_INPUT,
                 "settings": {stage: request_settings(stage) for stage in INSTRUCTIONS}}
    return {"model": fingerprint(generator), "interface": fingerprint(sources), "scorer": scorer_fingerprint}
