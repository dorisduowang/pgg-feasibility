"""Public messages retain numbers, so surprisal is not a pure wording measure.
No model is loaded until make_scorer is explicitly called.
"""
import hashlib
import json
import math
from pathlib import Path
import re


def fingerprint(value):
    text = json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False)
    return hashlib.sha256(text.encode()).hexdigest()


def _hashes(value):
    if not isinstance(value, dict) or not value or any(
            not isinstance(k, str) or not k.strip() or not isinstance(v, str) or
            re.fullmatch(r"[0-9a-f]{64}", v) is None for k, v in value.items()):
        raise ValueError("Provide named SHA256 fingerprints")
    return dict(value)


def _fingerprints(value):
    if not isinstance(value, dict) or set(value) != {"model", "interface", "scorer"}:
        raise ValueError("Fingerprints must specify model, interface and scorer")
    return _hashes(value)


def _groups(values):
    if not isinstance(values, (list, tuple)) or not values or any(
            not isinstance(x, str) or not x.strip() for x in values):
        raise ValueError("Provide nonempty group IDs")
    if len(set(values)) != len(values):
        raise ValueError("Group IDs must be unique")
    return set(values)


def _losses(values):
    if not isinstance(values, (list, tuple)) or not values or any(
            type(x) not in (int, float) or not math.isfinite(x) or x < 0 for x in values):
        raise ValueError("Losses must be finite nonnegative numbers")
    return tuple(float(x) for x in values)


def _current_mean(losses, context_tokens):
    if type(context_tokens) is not int or not 1 <= context_tokens <= len(losses):
        raise ValueError("A nonempty context and target are required")
    target = _losses(list(losses)[context_tokens - 1:])
    return sum(target) / len(target)


def _token_inputs(tokenizer, previous, current, limit):
    for messages in (previous, current):
        if not isinstance(messages, (list, tuple)) or len(messages) != 4 or any(
                not isinstance(s, str) or not s.strip() for s in messages):
            raise ValueError("Exactly 4 nonempty public messages are required")
    history = "Previous round public messages\n" + "\n".join(
        f"P{i+1}\n{message}" for i, message in enumerate(previous))
    inputs = []
    for i, message in enumerate(current):
        prefix = tokenizer.encode(history + f"\nCurrent message P{i+1}\n", add_special_tokens=False)
        target = tokenizer.encode(message, add_special_tokens=False)
        if not prefix or not target or len(prefix) + len(target) > limit:
            raise ValueError("Empty tokenization or context limit exceeded without truncation")
        inputs.append((prefix + target, len(prefix)))
    return inputs


def make_scorer(model_id, revision, *, device="cpu"):
    if not isinstance(model_id, str) or not model_id.strip() or not isinstance(revision, str) or \
            re.fullmatch(r"[0-9a-fA-F]{40}", revision) is None:
        raise ValueError("Provide an explicit model ID and a 40 character checkpoint SHA")
    import torch
    import transformers
    from transformers import AutoModelForCausalLM, AutoTokenizer
    revision = revision.lower()
    tokenizer = AutoTokenizer.from_pretrained(model_id, revision=revision, trust_remote_code=False)
    model = AutoModelForCausalLM.from_pretrained(
        model_id, revision=revision, trust_remote_code=False).eval().to(device)
    limit = getattr(model.config, "max_position_embeddings", None) or getattr(model.config, "n_positions", None)
    if type(limit) is not int or limit < 2:
        raise ValueError("The model must declare a finite context limit")
    def score(previous, current):
        inputs = _token_inputs(tokenizer, previous, current, limit)
        scores = []
        with torch.inference_mode():
            for tokens, context in inputs:
                ids = torch.tensor([tokens], dtype=torch.long, device=device)
                logits = model(input_ids=ids, use_cache=False).logits[0, :-1].float()
                losses = torch.nn.functional.cross_entropy(logits, ids[0, 1:], reduction="none")
                scores.append(_current_mean(losses.tolist(), context))
        return _losses(scores)
    score.spec = {"model_id": model_id, "revision": revision, "format_version": 1,
                  "target": "current_message_tokens_only", "overlong": "reject",
                  "context_limit": limit,
                  "torch_version": str(torch.__version__),
                  "transformers_version": transformers.__version__,
                  "dtype": str(model.dtype), "device": str(model.device),
                  "source_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest()}
    score.fingerprint = fingerprint(score.spec)
    return score


def _complete_rows(rows):
    if not isinstance(rows, list) or not rows:
        raise ValueError("Calibration rows are required")
    groups, values = {}, []
    for row in rows:
        if not isinstance(row, dict):
            raise ValueError("Each calibration row must be an object")
        group, period = row.get("group_id"), row.get("round")
        _groups([group])
        if type(period) is not int or period not in (2, 3) or period in groups.get(group, set()):
            raise ValueError("Each group needs exactly 1 record for rounds 2 and 3")
        groups.setdefault(group, set()).add(period)
        values.append(_losses([row.get("score")])[0])
    if len(groups) < 2 or any(periods != {2, 3} for periods in groups.values()):
        raise ValueError("At least 2 complete development groups are required")
    return set(groups), values


def _linear95(values):
    ordered = sorted(_losses(values))
    position = 0.95 * (len(ordered) - 1)
    low, high = math.floor(position), math.ceil(position)
    return ordered[low] + (position - low) * (ordered[high] - ordered[low])


def calibrate_threshold(records, fingerprints, *, prospective_groups, source_hashes):
    """Validate development records and return an artifact without saving a threshold file."""
    expected, prospective = _fingerprints(fingerprints), _groups(prospective_groups)
    sources, rows = _hashes(source_hashes), []
    if not isinstance(records, (list, tuple)) or not records:
        raise ValueError("Development records are required")
    for record in records:
        if not isinstance(record, dict):
            raise ValueError("Each development record must be an object")
        if record.get("split") != "development" or record.get("institution") != "none" or \
                record.get("punishment_active") is not False:
            raise ValueError("Use only unpunished development records")
        if _fingerprints(record.get("fingerprints")) != expected:
            raise ValueError("Record fingerprints do not match this protocol")
        scores = _losses(record.get("message_scores"))
        if len(scores) != 4:
            raise ValueError("Each round needs 4 message losses")
        rows.append({"group_id": record.get("group_id"), "round": record.get("round"), "score": max(scores)})
    groups, values = _complete_rows(rows)
    if groups & prospective:
        raise ValueError("Development and prospective groups must be disjoint")
    artifact = {"kind": "development_calibration", "fingerprints": expected,
                "calibration_groups": sorted(groups), "prospective_groups": sorted(prospective),
                "source_sha256": sources, "records_sha256": fingerprint(records), "scores": rows,
                "n_groups": len(groups), "n_records": len(rows), "quantile": 0.95,
                "estimator": "linear", "threshold": _linear95(values),
                "limitation": "Minimum completeness is not evidence of a stable tail estimate."}
    artifact["calibration_id"] = fingerprint(artifact)
    return artifact


def validate_calibration(artifact, fingerprints, *, evaluation_groups):
    """Return tau only from a matching artifact with disjoint evaluation groups."""
    if not isinstance(artifact, dict):
        raise ValueError("A saved calibration artifact is required")
    payload = {k: v for k, v in artifact.items() if k != "calibration_id"}
    if artifact.get("calibration_id") != fingerprint(payload):
        raise ValueError("The calibration artifact was modified")
    if _fingerprints(artifact.get("fingerprints")) != _fingerprints(fingerprints):
        raise ValueError("Evaluation fingerprints do not match calibration")
    groups, values = _complete_rows(artifact.get("scores"))
    if groups != _groups(artifact.get("calibration_groups")) or \
            artifact.get("n_groups") != len(groups) or artifact.get("n_records") != len(values):
        raise ValueError("Calibration group counters are inconsistent")
    evaluation, prospective = _groups(evaluation_groups), _groups(artifact.get("prospective_groups"))
    if groups & (evaluation | prospective) or not evaluation <= prospective:
        raise ValueError("Evaluation groups must be reserved and disjoint from calibration")
    if artifact.get("kind") != "development_calibration" or artifact.get("estimator") != "linear" or \
            artifact.get("quantile") != 0.95 or artifact.get("threshold") != _linear95(values):
        raise ValueError("Use the unchanged linear 95th percentile threshold")
    _hashes(artifact.get("source_sha256"))
    _hashes({"records": artifact.get("records_sha256")})
    return _losses([artifact["threshold"]])[0]


def bind_calibration(scorer, artifact, fingerprints, *, evaluation_groups):
    """Bind the actual scorer and artifact to coordinator keyword arguments."""
    expected, spec = _fingerprints(fingerprints), getattr(scorer, "spec", None)
    if not callable(scorer) or not isinstance(spec, dict) or \
            not isinstance(spec.get("model_id"), str) or not spec["model_id"].strip() or \
            not isinstance(spec.get("revision"), str) or \
            re.fullmatch(r"[0-9a-f]{40}", spec["revision"]) is None:
        raise ValueError("Bind a callable scorer with its pinned specification")
    actual = getattr(scorer, "fingerprint", None)
    if actual != fingerprint(spec) or actual != expected["scorer"]:
        raise ValueError("The actual scorer does not match the frozen fingerprint")
    tau = validate_calibration(artifact, expected, evaluation_groups=evaluation_groups)
    return {"scorer": scorer, "threshold": tau,
            "scorer_spec": {"name": spec["model_id"], "revision": spec["revision"],
                            "calibration_id": artifact["calibration_id"]}}
