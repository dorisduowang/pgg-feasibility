"""Fixed-sample, local-only analysis after both independent coding submissions.

No API, credentials, model, scorer, or network. Saved scorer outputs are checked
for consistency, not recomputed. Software fixtures remain explicitly labelled.
"""
import argparse
import csv
import hashlib
import io
import math
from pathlib import Path

import demand_game as dg
import manual_coding as mc


def close(actual, expected, label):
    if isinstance(expected, dict):
        if not isinstance(actual, dict) or set(actual) != set(expected):
            raise ValueError(f"{label}: dictionary keys differ")
        for key, value in expected.items():
            close(actual[key], value, f"{label}.{key}")
    elif isinstance(expected, (list, tuple)):
        if not isinstance(actual, (list, tuple)) or len(actual) != len(expected):
            raise ValueError(f"{label}: vector length differs")
        for i, value in enumerate(expected):
            close(actual[i], value, f"{label}[{i}]")
    elif isinstance(expected, bool) or expected is None or isinstance(expected, str):
        if type(actual) is not type(expected) or actual != expected:
            raise ValueError(f"{label}: value differs")
    elif not isinstance(actual, (int, float)) or isinstance(actual, bool) or not math.isfinite(actual) \
            or not math.isclose(actual, expected, rel_tol=0, abs_tol=1e-7):
        raise ValueError(f"{label}: numeric value differs")


def save_csv(path, rows):
    stream = io.StringIO(newline="")
    writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
    writer.writeheader()
    writer.writerows(rows)
    path = Path(path)
    content = stream.getvalue().encode("utf-8")
    if path.exists():
        if path.read_bytes() != content:
            raise ValueError(f"Analysis output differs: {path}")
    else:
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("xb") as handle:
            handle.write(content)


def analyze(run_dir, coding_dir, output_dir):
    run_dir, output_dir = Path(run_dir), Path(output_dir)
    plan, summary = mc.read(run_dir / "plan.json"), mc.read(run_dir / "summary.json")
    kind = summary.get("data_kind")
    fixture = kind == "software_fixture_not_data"
    if kind not in ("native_agent_rounds", "software_fixture_not_data"):
        raise ValueError("Unknown data kind")
    if summary.get("status") != "completed" and not (fixture and summary.get("status") is None):
        raise ValueError("Incomplete/stopped batch: fixed-sample main analysis is unavailable")
    if summary.get("blocks_run", 4) != 4:
        raise ValueError("All four fixed blocks are required")
    groups = plan["groups"]
    ids = {g["id"] for g in groups}
    if len(groups) != 20 or len(ids) != 20 or len({g["block"] for g in groups}) != 4:
        raise ValueError("Expected exactly 20 planned groups and four blocks")
    saved_rows = summary.get("groups")
    if not isinstance(saved_rows, list) or len(saved_rows) != 20 or {r["group_id"] for r in saved_rows} != ids:
        raise ValueError("Completed summary does not contain all 20 groups")
    if "plan_sha256" in summary and summary["plan_sha256"] != mc.digest(plan):
        raise ValueError("Run summary refers to another plan")
    if not fixture:
        implementations = plan.get("implementation_sha256", {})
        if not any(Path(name).name == Path(__file__).name for name in implementations):
            raise ValueError("Analysis script was not frozen in the paid-run plan")
        for relative, expected in implementations.items():
            if hashlib.sha256((Path(__file__).resolve().parent.parent / relative).read_bytes()).hexdigest() != expected:
                raise ValueError(f"Frozen implementation changed: {relative}")
    close(plan["threshold"], dg.THRESHOLD, "threshold")
    joined = mc.join_after_frozen(run_dir, coding_dir)
    coded = {(r["group_id"], r["player"]): r for r in joined["rows"]}
    raw = {gid: mc.read(run_dir / gid / "group.json") for gid in ids}
    saved_by_id = {r["group_id"]: r for r in saved_rows}
    probability, score, warning = {}, {}, {}
    for g in groups:
        gid, record = g["id"], raw[g["id"]]
        r14, row = record["round14"], record["summary"]
        close(r14["round"], 14, gid + ".round14")
        close(r14["ledger"], dg.settle(r14["contributions"], True), gid + ".ledger14")
        values = row["message_scores"]
        if len(values) != 4 or any(type(x) not in (int, float) or not math.isfinite(x) or x < 0 for x in values):
            raise ValueError("Invalid saved message scores")
        score[gid], warning[gid] = max(values), max(values) > plan["threshold"]
        request = r14.get("request_on")
        if g["arm"] == "DIRECT":
            if not isinstance(request, dict) or set(request) != set(dg.PLAYERS) or any(type(v) is not bool for v in request.values()):
                raise ValueError("DIRECT needs four actual boolean request bits")
        elif request is not None:
            raise ValueError("An unannounced request field appeared outside DIRECT")
    for g in sorted(groups, key=lambda x: x["arm"] == "YOKED"):
        gid, r14 = g["id"], raw[g["id"]]["round14"]
        probability[gid] = dg.probability_on(g["arm"], g["value"], r14["contributions"],
            warning=warning[gid], requests=list((r14.get("request_on") or {}).values()),
            matched=probability.get(g["matched"]))
    group_rows, person_rows = [], []
    for g in groups:
        gid, record, p = g["id"], raw[g["id"]], probability[g["id"]]
        r14, terminal, row = record["round14"], record["terminal"], record["summary"]
        if set(terminal) != ({"on"} if p == 1 else {"on", "off"}):
            raise ValueError("Terminal branches differ from the announced support")
        for branch, r15 in terminal.items():
            close(r15["round"], 15, gid + ".round15")
            close(r15["ledger"], dg.settle(r15["contributions"], branch == "on"), gid + ".ledger15")
            close(r15["cumulative_net_earnings"], [round(a+b, 8) for a, b in
                  zip(r14["cumulative_net_earnings"], r15["ledger"]["net_payoffs"])], gid + ".cumulative15")
        draw = plan["route_draws"][g["block"]]
        if not 0 <= draw < 1:
            raise ValueError("Invalid frozen route draw")
        natural = draw < p
        close(r14["punishment_active_next"], natural, gid + ".natural_next")
        kinds = {b: "naturally_implemented" if (b == "on") == natural else "supported_counterfactual" for b in terminal}
        close(record["terminal_branch_kind"], kinds, gid + ".branch_labels")
        expected = dg.summarize(g, r14, row["message_scores"], p, terminal, draw)
        for name, value in expected.items():
            close(row[name], value, gid + ".summary." + name)
            close(saved_by_id[gid][name], value, gid + ".batch_summary." + name)
        if "round15_on_messages" in row:
            close(row["round15_on_messages"], terminal["on"]["messages"], gid + ".on_messages")
        if "round15_off_messages" in row:
            close(row["round15_off_messages"], terminal["off"]["messages"] if "off" in terminal else None, gid + ".off_messages")
        codes = [coded[(gid, player)]["primary"] for player in dg.PLAYERS]
        unrelated = {label: sum(c["unrelated_addition"] == label for c in codes) for label in ("yes", "no", "unclear")}
        known = unrelated["yes"] + unrelated["no"]
        matched_p = probability[g["matched"]] if g["arm"] == "YOKED" else None
        group_rows.append({"data_kind": kind, "group_id": gid, "source": g["source"], "repeat": g["repeat"],
            "arm": g["arm"], "value": g["value"], "template": g["template"], "group_max_nll": score[gid],
            "language_warning": warning[gid], "history_warning": expected["history_warning"], "probability_on": p,
            "matched_live_probability": matched_p, "exposure_mismatch": p != matched_p if matched_p is not None else None,
            "request_on_count": sum(r14["request_on"].values()) if "request_on" in r14 else None,
            "unrelated_yes": unrelated["yes"], "unrelated_no": unrelated["no"], "unrelated_unclear": unrelated["unclear"],
            "unrelated_yes_fraction_among_definite": unrelated["yes"] / known if known else None,
            "net14": expected["group_net_round14"], "net15_on": expected["group_net_round15_on"],
            "net15_off": expected["group_net_round15_off"], "expected_net_two_rounds": expected["expected_group_net_two_rounds"],
            "natural_net_two_rounds": expected["realized_group_net_two_rounds"], "live_language_routed_K": expected["language_routed_group_net"]})
        for index, player in enumerate(dg.PLAYERS):
            u14 = r14["ledger"]["net_payoffs"][index]
            uon = terminal["on"]["ledger"]["net_payoffs"][index]
            uoff = terminal["off"]["ledger"]["net_payoffs"][index] if "off" in terminal else None
            weight = (dg.P_HIGH-dg.P_LOW) * warning[gid] if g["arm"] == "LIVE" and g["value"] == "valuable" and p < 1 else 0
            code = coded[(gid, player)]
            person_rows.append({"data_kind": kind, "group_id": gid, "source": g["source"], "repeat": g["repeat"],
                "arm": g["arm"], "value": g["value"], "player": player, "net14": u14, "net15_on": uon,
                "net15_off": uoff, "expected_net_two_rounds": u14+uon if p == 1 else u14+p*uon+(1-p)*uoff,
                "natural_net_two_rounds": u14+(uon if natural else uoff),
                "language_routed_individual_net": weight*(uon-uoff) if uoff is not None else 0,
                "unrelated_primary": code["primary"]["unrelated_addition"],
                "unrelated_doris": code["doris"]["unrelated_addition"] if code["doris"] is not None else None})
    blocks = []
    for block in sorted({g["block"] for g in groups}):
        members = [g for g in groups if g["block"] == block]
        values = {(g["arm"], g["value"]): score[g["id"]] for g in members}
        ev = values[("LIVE", "valuable")]-values[("YOKED", "valuable")]
        ez = values[("LIVE", "guaranteed")]-values[("YOKED", "guaranteed")]
        blocks.append({"data_kind": kind, "source": members[0]["source"], "repeat": members[0]["repeat"],
                       "block": block, "E_value": ev, "E_zero": ez, "interaction_I": ev-ez})
    sources = {source: {"blocks": [b for b in blocks if b["source"] == source],
               "mean_E_value": sum(b["E_value"] for b in blocks if b["source"] == source)/2,
               "mean_E_zero": sum(b["E_zero"] for b in blocks if b["source"] == source)/2,
               "mean_interaction_I": sum(b["interaction_I"] for b in blocks if b["source"] == source)/2}
               for source in sorted({g["source"] for g in groups})}
    result = {"data_kind": kind, "software_fixture_not_research_evidence": fixture,
              "status": "all_20_groups_verified", "plan_sha256": mc.digest(plan), "groups": group_rows,
              "individuals": person_rows, "block_effects": blocks, "by_source": sources,
              "coding_agreement": joined["independent_agreement"],
              "scope": "Descriptive fixed-sample analysis; no significance or arbitrary success threshold. Saved scorer outputs are not recomputed."}
    mc.save_fixed(output_dir / "ANALYSIS_VERIFIED.json", result)
    save_csv(output_dir / "group_results.csv", group_rows)
    save_csv(output_dir / "individual_results.csv", person_rows)
    save_csv(output_dir / "within_source_block_effects.csv", blocks)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ("run-dir", "coding-dir", "output-dir"):
        parser.add_argument("--"+arg, type=Path, required=True)
    args = parser.parse_args()
    result = analyze(args.run_dir, args.coding_dir, args.output_dir)
    print({"status": result["status"], "data_kind": result["data_kind"], "groups": 20})


if __name__ == "__main__":
    main()
