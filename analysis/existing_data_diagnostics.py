"""Recompute descriptive diagnostics from public saved games, without inference.

This is exploratory reuse of two released samples, not another experiment.
Run with --write to save the summary; otherwise verify the released summary.
Only Python's standard library is used. No credentials or model code are read.
"""

import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import re
from statistics import mean

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "analysis/saved_data_diagnostics.json"
SOURCES = {
    "complete_policy": "studies/current_policy/data.json",
    "announcement": "studies/announcement_screen/data.json",
}
GROUP_CLAUSE = re.compile(r"\blet['’]s\b([^.!?;\n]*)", re.I)
NUMBER_AFTER_VERB = re.compile(
    r"\b(?:contribut(?:e|ing)|aim\s+for|start\s+with|match)\s+(\d{1,2})(?!\d)", re.I
)


def literal_target(text):
    targets = {
        int(n)
        for clause in GROUP_CLAUSE.findall(text)
        for n in NUMBER_AFTER_VERB.findall(clause)
        if 0 <= int(n) <= 20
    }
    return next(iter(targets)) if len(targets) == 1 else None


def rounded(value):
    return round(value, 10)


def summarize_messages(rows):
    matched = [r for r in rows if r["target"] is not None]
    ten = [r for r in matched if r["target"] == 10]
    return {
        "messages": len(rows),
        "literal_target_matched": len(matched),
        "unmatched_or_ambiguous": len(rows) - len(matched),
        "target_counts": dict(sorted(Counter(str(r["target"]) for r in matched).items())),
        "suggest_10_act_0": sum(r["action"] == 0 for r in ten),
        "suggest_10_denominator": len(ten),
    }


def compute():
    data = {k: json.loads((ROOT / p).read_text()) for k, p in SOURCES.items()}
    games = data["complete_policy"]["games"]
    assert len(games) == 12
    temporal = {}
    for game_id, game in sorted(games.items()):
        assert [r["round"] for r in game["rounds"]] == list(range(1, 16))
        series = [mean(r["contributions"]) for r in game["rounds"]]
        errors = {
            str(w): rounded(mean(abs(mean(series[t - w : t]) - series[t]) for t in range(5, 15)))
            for w in (1, 2, 3, 5)
        }
        temporal[game_id] = {"block": game["block_id"], "arm": game["arm"], "mae": errors}
    by_arm = {}
    for arm in ("H", "HL"):
        records = [r for r in temporal.values() if r["arm"] == arm]
        state_rows = {
            state: [
                row
                for game in games.values()
                if game["arm"] == arm
                for row in game["rounds"]
                if row["ledger"]["punishment_active"] == (state == "ON")
            ]
            for state in ("ON", "OFF")
        }
        by_arm[arm] = {
            "games": len(records),
            "forecast_targets": 10 * len(records),
            "mae": {str(w): rounded(mean(r["mae"][str(w)] for r in records)) for w in (1, 2, 3, 5)},
            "games_improving_over_persistence": {
                str(w): sum(r["mae"][str(w)] < r["mae"]["1"] - 1e-8 for r in records)
                for w in (2, 3, 5)
            },
            "observed_state_description": {
                state: {
                    "group_rounds": len(rows),
                    "individual_choices": 4 * len(rows),
                    "contribution_counts": dict(sorted(Counter(str(c) for r in rows for c in r["contributions"]).items())),
                }
                for state, rows in state_rows.items()
            },
        }
    deductions = sum(
        sum(r["ledger"]["sender_costs"]) + sum(r["ledger"]["recipient_fines"])
        for g in games.values() for r in g["rounds"]
    )
    message_rows = []
    openings = data["announcement"]["games"]
    assert len(openings) == 180
    for game in openings.values():
        for row in game["rounds"]:
            assert not row["ledger"]["punishment_active"]
            players = sorted(row["messages"])
            assert players == ["P1", "P2", "P3", "P4"]
            for player, action in zip(players, row["contributions"]):
                message_rows.append({
                    "arm": game["arm"], "round": row["round"],
                    "target": literal_target(row["messages"][player]), "action": action,
                })
    language = {
        arm: {
            "first_round": summarize_messages([r for r in message_rows if r["arm"] == arm and r["round"] == 1]),
            "all_three_rounds": summarize_messages([r for r in message_rows if r["arm"] == arm]),
        }
        for arm in ("H", "SHADOW", "LIVE")
    }
    # Independently recorded coursework and literal-audit checkpoints.
    assert deductions == 0
    assert all(by_arm["HL"]["games_improving_over_persistence"][str(w)] == 6 for w in (2, 3, 5))
    assert all(by_arm["H"]["games_improving_over_persistence"][str(w)] == 2 for w in (2, 3, 5))
    assert abs(by_arm["HL"]["mae"]["1"] - 7.0666666667) < 1e-8
    assert abs(by_arm["H"]["mae"]["1"] - 2.2583333333) < 1e-8
    assert language["SHADOW"]["first_round"]["target_counts"]["20"] == 154
    assert language["LIVE"]["first_round"]["target_counts"]["20"] == 66
    assert language["LIVE"]["all_three_rounds"]["suggest_10_act_0"] == 300
    return {
        "status": "exploratory_saved_data_diagnostics",
        "interpretation_updated": "2026-12-03",
        "new_model_calls": 0, "new_scorer_calls": 0, "new_spend_usd": 0,
        "sources": {k: {"path": p, "sha256": hashlib.sha256((ROOT / p).read_bytes()).hexdigest()} for k, p in SOURCES.items()},
        "complete_policy": {
            "total_actual_deductions": deductions,
            "forecast_design": "Within-game mean contribution; origins rounds 5–14, targets 6–15. Window 1 is persistence; windows 2, 3, 5 use trailing observations only. Observed ON/OFF states are endogenous.",
            "by_arm": by_arm, "per_game": temporal,
        },
        "announcement_language": {
            "independent_units": "60 randomized blocks; messages are nested, not independent replicates",
            "method": "Post-hoc digit-based matching of a single contribution target in a let's clause. Unmatched and ambiguous text stays unknown. A group recommendation is not a personal promise.",
            "limitations": "Coverage differs by condition. Message/action associations do not identify deception, preferences, or mediation. No confirmatory tests or semantic ground truth are supplied.",
            "by_arm": language,
        },
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args()
    result = compute()
    if args.write:
        OUTPUT.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n")
    else:
        assert json.loads(OUTPUT.read_text()) == result, "Saved diagnostic differs from recomputation"
    print(json.dumps({"verified": True, "new_model_calls": 0, "new_spend_usd": 0,
                      "full_games": 12, "fresh_openings": 180, "forecast_targets": 120,
                      "message_observations": 2160}, indent=2))
