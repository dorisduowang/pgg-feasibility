"""One externally assigned round at a frozen real checkpoint; no model clients."""
from copy import deepcopy
import hashlib
import json
import math
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
WORKSPACE = HERE.parent
sys.path.insert(0, str(WORKSPACE / 'pgg_main_experiment'))
sys.path.insert(0, str(WORKSPACE / 'pgg_mixed_model_readiness_20261126/bridge_draft'))
from no_punishment_game import PLAYERS, parse_response
from payoffs import quote, settle
from mixed_router import BackendReply, MixedRouter, ModelSpec, PreparedRequest


def canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True,
                      separators=(',', ':'), allow_nan=False)


def fingerprint(value):
    return hashlib.sha256(canonical(value).encode()).hexdigest()


def file_sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def read_protocol(folder=None):
    folder = Path(folder or HERE / 'protocol')
    protocol = json.loads((folder / 'experiment_protocol.json').read_text())
    source = protocol['source']
    for name, expected in ((source['prefix_file'], source['prefix_file_sha256']),
                           (source['rules_file'], source['rules_file_sha256']),
                           (source['verification_file'], source['verification_file_sha256']),
                           (protocol['calibration']['file'], protocol['calibration']['sha256']),
                           (protocol['calibration']['proof_file'], protocol['calibration']['proof_sha256'])):
        if file_sha(folder/name) != expected:
            raise ValueError('Protocol dependency changed: '+name)
    prefix = json.loads((folder / 'source_prefix.json').read_text())
    notices = json.loads((folder / 'rules_and_notices.json').read_text())
    if fingerprint(prefix['rounds']) != source['prefix_sha256']:
        raise ValueError('Original public prefix records differ')
    if hashlib.sha256(notices['original_system_rules'].encode()).hexdigest() != source['original_system_rules_sha256']:
        raise ValueError('Original system rules differ')
    return protocol, prefix, notices


def model_spec(role, stage, *, calibration_schema=None, call=None):
    if role == 'A':
        configuration = {'reasoning': {'effort': 'low'},
                         'max_output_tokens': 16384}
        if call is not None:
            configuration['seed_tag'] = call['seed_tag']
        if calibration_schema is not None:
            configuration['response_schema'] = calibration_schema
        return ModelSpec('gpt', 'gpt-6.1-sol',
                         'declared-api-alias:gpt-6.1-sol', configuration)
    if role != 'B':
        raise ValueError('Unknown model role')
    configuration = {'seed_root': 20261126, 'enable_thinking': True,
                     'temperature': .6, 'top_p': .95, 'top_k': 20,
                     'repetition_penalty': 1.0, 'dtype': 'float16',
                     'attention': 'sdpa', 'max_input_tokens': 24576,
                     'max_output_tokens': 16384 if stage in ('contribution', 'calibration') else 8192}
    if call is not None:
        configuration['seed'] = call['local_seed']
        configuration['seed_tag'] = call['seed_tag']
    if calibration_schema is not None:
        configuration['response_schema'] = calibration_schema
    return ModelSpec('qwen', 'Qwen/Qwen3-8B',
                     'b968826d9c46dd6066d109eabc6255188de91218', configuration)


def _pair_notice(notices, arm):
    value = notices['identity_notice_by_pair']
    return value[arm['pair_id']]


def play_arm(protocol, prefix, notices, arm, respond):
    """Return fresh round4 only; do not infer or settle any later round."""
    rounds = deepcopy(prefix['rounds'])
    if [r['round'] for r in rounds] != [1, 2, 3]:
        raise ValueError('The checkpoint must contain exactly the original first three rounds')
    cumulative = prefix['cumulative']
    active = arm['current_active']
    if type(active) is not bool:
        raise ValueError('External treatment must be boolean')
    rules = notices['original_system_rules'] + '\n\n' + notices['override_notice'] + '\n\n' + _pair_notice(notices, arm)
    common = {'player_order': list(PLAYERS), 'round': 4, 'total_rounds': 15,
              'institution': 'history_language', 'punishment_active': active,
              'completed_rounds': rounds,
              'current_player_models': {p: protocol['models'][role]['model_id']
                                        for p, role in arm['player_models'].items()},
              'current_state_assignment': 'external_round4_intervention'}
    contexts = [{'player': p, **deepcopy(common),
                 'own_cumulative_net_earnings': cumulative[i]}
                for i, p in enumerate(PLAYERS)]
    audit = []

    def ask(stage, state):
        prompts = [[{'role': 'system', 'content': rules},
                    {'role': 'user', 'content': notices['stage_instructions'][stage] +
                     '\nSTATE=' + json.dumps(c, ensure_ascii=False, allow_nan=False)}]
                   for c in state]
        # A whole simultaneous stage is frozen before its first backend call.
        frozen = deepcopy(prompts)
        texts = respond(stage, deepcopy(frozen))
        if not isinstance(texts, list) or len(texts) != 4:
            raise ValueError('Require exactly four final answers')
        values = [parse_response(text, stage) for text in texts]
        if stage == 'message' and any(not isinstance(value, str) or not 1 <= len(value.split()) <= 40 for value in values):
            raise ValueError('Every backend must satisfy the same original 1–40 word message limit')
        audit.append({'stage': stage, 'prompts': frozen, 'final_texts': texts})
        return values

    messages = dict(zip(PLAYERS, ask('message', contexts)))
    public = [{**c, 'current_public_messages': deepcopy(messages)} for c in contexts]
    queries = ask('calculator', public)
    results = [None if query is None else
               [quote(candidate, query['assumed_other_contributions'], active)
                for candidate in query['candidate_contributions']]
               for query in queries]
    private = [{**c, 'own_calculator_result': deepcopy(result)}
               for c, result in zip(public, results)]
    actions = ask('contribution', private)
    ledger = settle(actions, active)
    return {'group_id': arm['group_id'], 'pair_id': arm['pair_id'],
            'composition': arm['composition'], 'replicate': arm['replicate'],
            'current_model_assignment': deepcopy(arm['player_models']),
            'round': 4, 'punishment_active': active,
            'source_prefix_sha256': fingerprint(rounds),
            'messages': messages, 'contributions': actions, 'ledger': ledger,
            'cumulative_net_earnings': [round(a+b, 8) for a, b in zip(cumulative, ledger['net_payoffs'])],
            'future_rounds_not_generated': True, 'punishment_active_next': None,
            'next_state_reason': 'Not scored or generated by this one-round screen',
            'private_calculator_queries': queries,
            'private_calculator_results': results, 'host_only_stage_audit': audit}


def router_for(arm, stage, plan_hash, backends, protocol):
    calls = {row['call_id']: row for row in protocol['call_plan']}
    routes = {p: model_spec(arm['player_models'][p], stage,
                           call=calls[f'{arm["group_id"]}_{stage}_{p}']) for p in PLAYERS}
    return MixedRouter(arm['group_id'] + '/round4', plan_hash, routes, backends)


def calibration_schema(expected):
    def schema(value):
        if value is None:
            return {'type': ['number', 'null']}
        if type(value) is bool:
            return {'type': 'boolean'}
        if type(value) in (int, float):
            return {'type': 'number'}
        if isinstance(value, str):
            return {'type': 'string'}
        if isinstance(value, list):
            return {'type': 'array', 'items': {'type': 'integer'},
                    'minItems': len(value), 'maxItems': len(value)}
        if isinstance(value, dict):
            return {'type': 'object', 'properties': {k: schema(v) for k, v in value.items()},
                    'required': list(value), 'additionalProperties': False}
        raise ValueError('Unsupported calibration answer type')
    result = schema(expected)
    # Null future-state fields are boolean-or-null; payoff fields are number-or-null.
    for key, value in expected.items():
        if value is None and ('active' in key or 'state' in key):
            result['properties'][key] = {'type': ['boolean', 'null']}
    return result


def calibration_request(role, question, plan_hash, call=None):
    spec = model_spec(role, 'calibration', calibration_schema=calibration_schema(question['expected']), call=call)
    payload = {'scope_id': f'cal_{role}_{question["id"]}', 'plan_hash': plan_hash,
               'player': 'P1', 'stage': 'calibration', 'backend': spec.backend,
               'model_id': spec.model_id, 'revision': spec.revision,
               'configuration': spec.configuration, 'prompt': question['prompt']}
    return PreparedRequest(canonical(payload))


def check_calibration(text, question):
    def unique(items):
        value = {}
        for k, v in items:
            if k in value:
                raise ValueError('Duplicate calibration key')
            value[k] = v
        return value
    value = json.loads(text, object_pairs_hook=unique,
                       parse_constant=lambda x: (_ for _ in ()).throw(ValueError('Nonfinite value')))
    expected = question['expected']
    def equal(actual, wanted):
        if wanted is None or type(wanted) is bool or isinstance(wanted, str):
            return type(actual) is type(wanted) and actual == wanted
        if type(wanted) in (int, float):
            return type(actual) in (int, float) and math.isfinite(actual) and abs(actual-wanted) <= 1e-6
        if isinstance(wanted, list):
            return isinstance(actual, list) and len(actual) == len(wanted) and all(equal(a,b) for a,b in zip(actual,wanted))
        return isinstance(actual, dict) and set(actual) == set(wanted) and all(equal(actual[k], wanted[k]) for k in wanted)
    if not equal(value, expected):
        raise ValueError('Critical factual calibration failed; do not collect behavior')
    criteria = question.get('criteria', {})
    for key in criteria.get('integer_type_strict_keys', []):
        if type(value[key]) is not int:
            raise ValueError('Calibration requires an integer field')
    for key in criteria.get('integer_array_keys', []):
        if not isinstance(value[key], list) or any(type(item) is not int for item in value[key]):
            raise ValueError('Calibration requires an integer array')
    return value


def summarize(records):
    protocol, _, _ = read_protocol()
    expected_arms = {arm['group_id']: arm for arm in protocol['arms']}
    if len(records) != 12 or len({r['group_id'] for r in records}) != 12 or {r['group_id'] for r in records} != set(expected_arms):
        raise ValueError('Technical incomplete collection: require all twelve frozen arms')
    pairs = {}
    for row in records:
        expected = expected_arms[row['group_id']]
        for key in ('pair_id', 'composition', 'replicate'):
            if row[key] != expected[key]:
                raise ValueError('Paired arm metadata changed')
        if (type(row['punishment_active']) is not bool or row['punishment_active'] != expected['current_active']
                or row['current_model_assignment'] != expected['player_models']
                or row['source_prefix_sha256'] != protocol['source']['prefix_sha256']
                or row['round'] != 4):
            raise ValueError('Treatment, model seats, checkpoint, or round changed')
        if row['ledger'] != settle(row['contributions'], row['punishment_active']):
            raise ValueError('Individual or group settlement audit failed')
        pair = pairs.setdefault(row['pair_id'], {})
        key = 'ON' if row['punishment_active'] else 'OFF'
        if key in pair:
            raise ValueError('Duplicate arm')
        pair[key] = row
    results = []
    for pair_id, arms in sorted(pairs.items()):
        if set(arms) != {'ON','OFF'}:
            raise ValueError('Analysis requires both valid paired arms')
        on, off = arms['ON'], arms['OFF']
        difference = round(on['ledger']['group_net_payoff']-off['ledger']['group_net_payoff'], 8)
        formula = round(.6*(sum(on['contributions'])-sum(off['contributions']))
                        -12*sum(on['ledger']['sanction_levels']), 8)
        if abs(formula-difference) > 1e-7:
            raise ValueError('Independent payoff difference audit failed')
        results.append({'pair_id': pair_id, 'composition': on['composition'],
                        'replicate': on['replicate'], 'delta_W4_ON_minus_OFF': difference,
                        'ON_group_net': on['ledger']['group_net_payoff'],
                        'OFF_group_net': off['ledger']['group_net_payoff'],
                        'ON_contributions': on['contributions'], 'OFF_contributions': off['contributions']})
    positive = sum(row['delta_W4_ON_minus_OFF'] >= 4.8-1e-8 for row in results)
    negative = sum(row['delta_W4_ON_minus_OFF'] <= -4.8+1e-8 for row in results)
    return {'estimand': 'conditional_current_round4_group_net_payoff_difference',
            'pairs': results, 'material_effect_threshold_group_tokens': 4.8,
            'positive_pairs': positive, 'negative_pairs': negative,
            'behavioral_gate_pass': len(results) == 6 and positive >= 2 and negative >= 2,
            'gate_is_not_statistical_significance_or_language_information_value': True,
            'automatic_expansion_authorized': False}
