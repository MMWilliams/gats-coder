"""Conservative request admission, not a provider tokenizer or task planner."""
from __future__ import annotations

from collections import Counter
from dataclasses import asdict, dataclass
import hashlib
import json
import math
import re


OUTPUT_RESERVE = 8192
RECOVERY_TOKENS = 2048
RECOVERY_ATTEMPTS = 3
# Checkpoint call plus its receipt (summary, next step, retained pins).
CHECKPOINT_TURN_BYTES = 4000
CONSERVATIVE_POLICY = 'conservative-wire-v1'
OLLAMA_GRAMMAR_POLICY = 'ollama-format-grammar-v1'


def _json(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':'), allow_nan=False)


def _hash(value):
    return hashlib.sha256(_json(value).encode('utf-8')).hexdigest()


def _wire_json(value):
    return json.dumps(value, ensure_ascii=False, separators=(',', ':'), allow_nan=False)


@dataclass(frozen=True)
class PreparedRequest:
    payload_json: str
    request_id: str
    provider_id: str
    contract_id: str
    mode: str
    context_limit: int | None
    output_limit: int | None
    wire_bytes: int
    segments: tuple[tuple[str, int], ...]
    protocol_id: str | None
    accounting_policy: str
    prompt_input_bytes: int
    prompt_segments: tuple[tuple[str, int], ...]
    grammar_bytes: int
    full_wire_bytes: int
    fixed_indexes: frozenset = frozenset()

    @property
    def fixed_bytes(self):
        return sum(size for index,(_,size) in enumerate(self.prompt_segments) if index in self.fixed_indexes)

    @property
    def payload(self):
        # Fresh decoded data prevents caller mutation changing an assessed wire.
        return json.loads(self.payload_json)

    @classmethod
    def create(cls, payload, *, template_id=None, protocol_id=None, endpoint=None,
               accounting_policy=CONSERVATIVE_POLICY):
        if accounting_policy not in (CONSERVATIVE_POLICY, OLLAMA_GRAMMAR_POLICY):
            raise ValueError('Unsupported request accounting_policy')
        # Keep dictionary ordering from the established wire builder. Some
        # provider templates serialize tool declarations in the supplied order.
        serialized = _wire_json(payload)
        options = payload.get('options') or {}
        mode = 'native' if 'tools' in payload else 'json' if 'format' in payload else 'plain'
        context = options.get('num_ctx')
        output = options.get('num_predict')
        context = context if type(context) is int and context > 0 else None
        output = output if type(output) is int and output > 0 else None
        identity = {'endpoint': endpoint, 'model': payload.get('model'), 'template': template_id,
                    'mode': mode, 'think': payload.get('think'),
                    'accounting_policy': accounting_policy,
                    'options': {k:v for k,v in options.items() if k != 'num_predict'}}
        provider = _hash(identity)
        contract = _hash({'provider': provider, 'tools': _wire_json(payload.get('tools')),
                          'format': _wire_json(payload.get('format')), 'protocol': protocol_id})
        prompt_pieces = [*payload.get('messages', []), *payload.get('tools', [])]
        pieces = list(prompt_pieces)
        if 'format' in payload:
            pieces.append({'format':payload['format']})
        def segments_for(values):
            encoded = [_wire_json(piece).encode('utf-8') for piece in values]
            return tuple((hashlib.sha256(piece).hexdigest(), len(piece)) for piece in encoded)
        segments = segments_for(pieces)
        relevant = {k: payload[k] for k in ('messages','tools','format') if k in payload}
        # Only the explicit Ollama adapter may exclude format: its output
        # grammar is not templated prompt text. The JSON protocol message,
        # native tools and images remain in the prompt accounting basis.
        grammar_only = accounting_policy == OLLAMA_GRAMMAR_POLICY
        prompt = {k: v for k, v in relevant.items() if k != 'format' or not grammar_only}
        prompt_segments = segments_for(prompt_pieces) if grammar_only else segments
        grammar_bytes = len(_wire_json({'format':payload['format']}).encode('utf-8')) if 'format' in payload else 0
        return cls(serialized, hashlib.sha256(serialized.encode('utf-8')).hexdigest(),
                   provider, contract, mode, context, output,
                   len(_wire_json(relevant).encode('utf-8')), segments, protocol_id,
                   accounting_policy, len(_wire_json(prompt).encode('utf-8')), prompt_segments,
                   grammar_bytes, len(json.dumps(payload).encode('utf-8')),
                   # System messages and tool declarations: instructions and menu.
                   frozenset(index for index,piece in enumerate(prompt_pieces)
                             if index >= len(payload.get('messages', [])) or piece.get('role') == 'system'))


def _added_bytes(anchor, prepared, *, fixed=False):
    """Prompt bytes in segments the anchor request did not contain (only
    instruction and menu segments when ``fixed``)."""
    previous = Counter(key for key,_ in anchor.prompt_segments)
    added = 0
    for index,(key,size) in enumerate(prepared.prompt_segments):
        if previous[key]: previous[key] -= 1
        elif not fixed or index in prepared.fixed_indexes: added += size
    return added


def readback_cap(telemetry, *, retired_bytes, page_bytes):
    """Readback characters the next checkpoint may retain, or None.

    Predicts the prompt after retirement (current estimate minus retired bytes
    at the measured marginal rate, plus the checkpoint turn) and leaves room for
    one more page of ``page_bytes``, so the epoch after readback still admits a
    normal step. None until a marginal rate is measured, or for telemetry from a
    model without this budget.
    """
    try:
        rate, marginal = telemetry['added_token_rate'], telemetry['marginal_token_rate']
        free = (telemetry['context_limit'] - telemetry['uncertainty_tokens'] - telemetry['output_reserve']
                - telemetry['recovery_reserve'] - telemetry['observation_reserve'])
        estimate = telemetry['next_prompt_estimate']
    except KeyError:
        return None
    if not marginal:
        return None
    base = estimate - math.floor(retired_bytes*marginal) + math.ceil(CHECKPOINT_TURN_BYTES*rate)
    return max(0, math.floor((free-base)/rate) - page_bytes)


def _uncertainty(estimate):
    return max(1024, math.ceil(estimate*.05))


def _grammar_resource_limit(context, output, reserve):
    """Preserve the former uncalibrated byte ceiling, independently of prompt.

    This bounds grammar serialization/compilation input, not grammar tokens or
    measured compiler cost. It uses the old admission inequality without
    borrowing a calibrated prompt ratio or increasing an existing allowance.
    """
    if context is None or output is None:
        return None
    low, high = 0, context*2
    while low < high:
        size = (low+high+1)//2
        estimate = math.ceil(size/2)+512
        if estimate+_uncertainty(estimate)+output+reserve <= context:
            low = size
        else:
            high = size-1
    return low


@dataclass(frozen=True)
class ProviderUsage:
    request_id: str
    provider_id: str
    contract_id: str
    mode: str
    epoch: int
    context_limit: int | None
    output_limit: int | None
    prompt_tokens: int | None
    output_tokens: int | None
    quality: str


@dataclass(frozen=True)
class ContextAssessment:
    state: str
    admitted: bool
    telemetry: dict

    def as_dict(self):
        return asdict(self)


class ContextBudgetError(RuntimeError):
    """Safe typed metadata for an observed capacity/resource boundary."""
    def __init__(self, assessment, message='Context capacity is insufficient; task incomplete.'):
        super().__init__(message)
        self.assessment = assessment.as_dict() if isinstance(assessment, ContextAssessment) else assessment


class ProviderContextRejection(ContextBudgetError):
    pass


def parse_context_rejection(raw):
    """Only bounded numeric provider rejection facts; never propagate its prose."""
    if not isinstance(raw, bytes):
        return None
    text = raw[:4097].decode('utf-8', errors='replace')
    def walk(value, depth=0):
        if depth > 4:
            return None
        if isinstance(value, str):
            try: return walk(json.loads(value), depth+1)
            except (ValueError, TypeError): return None
        if isinstance(value, dict):
            requested, limit = value.get('n_prompt_tokens'), value.get('n_ctx')
            if type(requested) is int and type(limit) is int and requested > limit > 0:
                return {'requested_tokens': requested, 'context_limit': limit}
            for item in value.values():
                found = walk(item, depth+1)
                if found: return found
        return None
    try: found = walk(json.loads(text))
    except (ValueError, TypeError): found = None
    if found:
        return found
    match = re.search(r'request\s*\((\d+)\s+tokens\)\s+exceeds the available context size\s*\((\d+)\s+tokens\)', text)
    if match:
        requested, limit = map(int, match.groups())
        if requested > limit > 0:
            return {'requested_tokens':requested, 'context_limit':limit}
    return None


class RequestBudget:
    def __init__(self, *, observation_headroom=0):
        if type(observation_headroom) is not int or not 0 <= observation_headroom <= 8192:
            raise ValueError('observation_headroom must be an integer from 0 to 8192')
        self.observation_headroom = observation_headroom
        self.epoch = 0
        self.usage = None
        self.anchor = None
        self.ratios = {}
        self.marginal = {}
        self.fixed_rates = {}
        self.recovery_attempts = 0
        self.recovery_spent = 0
        self.recovery_measured = 0
        self.recovery_usage_known = True
        self.recovery_closed = False
        self.rejection = None
        self.last_assessment = None

    def new_epoch(self):
        self.epoch += 1
        self.anchor = None
        self.recovery_attempts = self.recovery_spent = 0
        self.recovery_measured = 0
        self.recovery_usage_known = True
        self.recovery_closed = False
        self.rejection = None

    def assess(self, prepared, *, recovery=False, in_flight=False):
        usage = self.usage
        current = bool(usage and usage.epoch == self.epoch and usage.provider_id == prepared.provider_id)
        # Tools and messages are prompt segments, so a menu change is diffed
        # like any other; the provider identity covers template and mode.
        matching = bool(current and usage.prompt_tokens is not None and self.anchor)
        ratio = self.ratios.get(prepared.provider_id)
        if matching:
            # A menu change re-adds instruction/menu text, which costs fewer
            # tokens per byte than conversation: bill it at its own measured rate.
            added = _added_bytes(self.anchor, prepared)
            added_fixed = _added_bytes(self.anchor, prepared, fixed=True)
            rate = self.added_rate(prepared.provider_id)
            fixed_rate = self.fixed_rates.get(prepared.provider_id)
            fixed_rate = min(rate, fixed_rate*1.2) if fixed_rate else rate
            estimate = (usage.prompt_tokens + (usage.output_tokens or 0)
                        + math.ceil((added-added_fixed)*rate + added_fixed*fixed_rate))
            quality = 'observed_anchor_plus_conservative_added_bytes'
            if usage.contract_id != prepared.contract_id and ratio is not None:
                # A menu change can replace a whole system message; never bill
                # it above the whole-prompt calibrated estimate.
                estimate = min(estimate, math.ceil(prepared.prompt_input_bytes*ratio*1.2)+512)
        elif ratio is not None:
            estimate = math.ceil(prepared.prompt_input_bytes*ratio*1.2)+512
            quality = 'calibrated_ratio_contract_or_epoch_changed'
        else:
            estimate = math.ceil(prepared.prompt_input_bytes/2)+512
            quality = ('uncalibrated_prompt_input_byte_heuristic' if prepared.prompt_input_bytes != prepared.wire_bytes
                       else 'uncalibrated_wire_byte_heuristic')
        uncertainty = _uncertainty(estimate)
        output = prepared.output_limit
        reserve = 0 if recovery else RECOVERY_TOKENS
        observation_reserve = 0 if recovery else self.observation_headroom
        grammar_limit = (_grammar_resource_limit(prepared.context_limit, output, reserve)
                         if prepared.accounting_policy == OLLAMA_GRAMMAR_POLICY and prepared.grammar_bytes else None)
        reason = None
        if prepared.context_limit is None or output is None:
            state, reason = 'insufficient', 'unknown_context_or_output_limit'
        # Recovery is bounded by attempts and the fit check below, not by an
        # output pool: a pool starved the retry after a rejected store (small25).
        elif recovery and (self.recovery_attempts-int(in_flight) >= RECOVERY_ATTEMPTS or self.recovery_closed):
            state, reason = 'insufficient', 'recovery_envelope_exhausted'
        elif self.rejection:
            state, reason = 'insufficient', 'provider_rejected_context_epoch'
        elif grammar_limit is not None and prepared.grammar_bytes > grammar_limit:
            state, reason = 'insufficient', 'grammar_resource_limit'
        elif estimate+uncertainty+output > prepared.context_limit:
            state, reason = 'insufficient', 'estimated_request_and_output_exceed_capacity'
        elif not recovery and estimate+uncertainty+output+reserve+observation_reserve > prepared.context_limit:
            state, reason = 'recovery', 'reserved_checkpoint_capacity_reached'
        else:
            state = 'normal'
        measured = usage.prompt_tokens if current else None
        result = ContextAssessment(state, state == 'normal', {
            'request_id':prepared.request_id, 'provider_id':prepared.provider_id,
            'contract_id':prepared.contract_id, 'mode':prepared.mode, 'epoch':self.epoch,
            'last_measured_prompt_tokens':measured,
            'last_measured_output_tokens':usage.output_tokens if current else None,
            'next_prompt_estimate':estimate, 'estimate_quality':quality, 'estimate_exact':False,
            'uncertainty_tokens':uncertainty, 'matching_anchor':matching,
            'wire_bytes':prepared.wire_bytes, 'full_wire_bytes':prepared.full_wire_bytes,
            'prompt_input_bytes':prepared.prompt_input_bytes, 'grammar_bytes':prepared.grammar_bytes,
            'accounting_policy':prepared.accounting_policy, 'grammar_resource_limit_bytes':grammar_limit,
            'context_limit':prepared.context_limit,
            'output_reserve':output, 'recovery_reserve':reserve, 'recovery':bool(recovery),
            'observation_reserve':observation_reserve,
            'recovery_attempts':self.recovery_attempts, 'recovery_attempt_limit':RECOVERY_ATTEMPTS,
            'recovery_generated_tokens':self.recovery_measured if self.recovery_usage_known else None,
            'recovery_budget_charged_tokens':self.recovery_spent, 'reason':reason,
            'added_token_rate':self.added_rate(prepared.provider_id),
            'marginal_token_rate':self.marginal.get(prepared.provider_id),
            'provider_rejection':self.rejection})
        self.last_assessment = result
        return result

    def added_rate(self, provider_id):
        """Tokens billed per newly added prompt byte: measured marginal cost plus 20%, else 1.0."""
        marginal = self.marginal.get(provider_id)
        return marginal*1.2 if marginal else 1.0

    def begin(self, prepared, *, recovery=False):
        result = self.assess(prepared, recovery=recovery)
        if not result.admitted:
            raise ContextBudgetError(result)
        if recovery:
            self.recovery_attempts += 1
        return result

    def observe(self, prepared, response, *, recovery=False, enforce=True):
        prompt, output = response.get('prompt_eval_count'), response.get('eval_count')
        valid = type(prompt) is int and prompt >= 0 and type(output) is int and output >= 0
        last = self.usage
        self.usage = ProviderUsage(prepared.request_id, prepared.provider_id, prepared.contract_id,
                                   prepared.mode, self.epoch, prepared.context_limit, prepared.output_limit,
                                   prompt if valid else None, output if valid else None,
                                   'provider_reported_actual' if valid else 'unknown_invalid_or_missing_counters')
        if valid:
            provider = prepared.provider_id
            self.ratios[provider] = max(self.ratios.get(provider, 0), prompt/max(1,prepared.prompt_input_bytes))
            # The first request is almost all instructions and menu; its ratio
            # prices those segments when a later menu change adds them back.
            if provider not in self.fixed_rates and prepared.fixed_bytes:
                self.fixed_rates[provider] = prompt/prepared.prompt_input_bytes
            if (last and self.anchor and last.epoch == self.epoch and last.provider_id == provider
                    and last.prompt_tokens is not None):
                added = _added_bytes(self.anchor, prepared)
                # Small additions are dominated by per-message template tokens.
                if added >= 1000:
                    cost = (prompt - last.prompt_tokens - (last.output_tokens or 0))/added
                    self.marginal[provider] = max(self.marginal.get(provider, 0), cost)
            self.anchor = prepared
        else:
            self.anchor = None
        if recovery:
            if valid:
                self.recovery_measured += output
                self.recovery_spent += output
            else:
                self.recovery_usage_known = False
                self.recovery_closed = True
                self.recovery_spent = max(self.recovery_spent, RECOVERY_TOKENS)
            if enforce and not valid:
                result = self.assess(prepared, recovery=True).as_dict()
                result.update(state='insufficient', admitted=False)
                result['telemetry']['reason'] = 'recovery_usage_unknown'
                raise ContextBudgetError(result)

    def failure(self, prepared, error, *, recovery=False, usage_known=False):
        if recovery:
            self.recovery_closed = True
            self.recovery_spent = max(self.recovery_spent, RECOVERY_TOKENS)
            self.recovery_usage_known = self.recovery_usage_known and usage_known
        if isinstance(error, ProviderContextRejection):
            self.rejection = {**error.assessment['telemetry']['provider_rejection'], 'request_id':prepared.request_id}
