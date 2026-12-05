"""Real runtime schemas; scripted model output, no external navigation/inference."""
from copy import deepcopy
from pathlib import Path

import pytest

from ledger.browser import Browser, BrowserAgent, LocalOllama, function_tool
from ledger.browser_chat import BrowserChat


@pytest.mark.parametrize('json_mode', [False, True])
def test_installed_runtime_menu_fits_explicit_small_actor_envelope(tmp_path, json_mode):
    model = LocalOllama(thinking=False, output_tokens=2048, context_headroom=2048)
    model.json_tools = json_mode
    with Browser(tmp_path) as browser:
        actor = BrowserAgent(model, browser)
        browser.set_context_usage(0, 120000)
        tools = actor._context_tools()
        original = deepcopy(tools)
        messages = actor.messages + [{'role': 'user', 'content': 'Open https://example.org and inspect the page.'}]
        prepared = model.prepare_request(messages, tools)
        assessment = model.context_assessment(messages, tools)
        assert len(tools) >= 41, 'Exercise the installed menu; the historical 28-tool fixture missed this regression'
        assert assessment['admitted'] and assessment['state'] == 'normal'
        assert tools == original
        assert prepared.context_limit == 32768 and prepared.output_limit == 2048
        assert prepared.payload['messages'][-1] == messages[-1]
        assert assessment['telemetry']['observation_reserve'] == 2048
        assert assessment['telemetry']['recovery_reserve'] == 2048


@pytest.mark.parametrize('value', [0, -1, True, '2048', 8193])
def test_output_limit_rejects_invalid_configuration(value):
    with pytest.raises(ValueError, match='output_tokens'):
        LocalOllama(output_tokens=value)


@pytest.mark.parametrize('value', [-1, True, '2048', 8193])
def test_headroom_rejects_invalid_configuration(value):
    with pytest.raises(ValueError, match='context_headroom'):
        LocalOllama(context_headroom=value)


class FakeBrowser:
    logins = None
    tools = [function_tool('browser_snapshot', 'Observe the current page', {}, [])]
    def __init__(self, *args, **kwargs):
        self.calls = []
        self.closed = False
    def call(self, name, arguments):
        self.calls.append((name, deepcopy(arguments)))
        return {'text': 'Observed result.'}
    def close(self):
        self.closed = True
    def set_provider_context_pressure(self, value):
        self.pressure = value


def test_output_exhaustion_preserves_browser_task_and_resume_does_not_duplicate_prompt(tmp_path):
    from ledger.browser import ModelOutputLimitError
    class Model:
        vision = False
        count = 0
        def preflight(self): pass
        def chat(self, messages, tools):
            self.count += 1
            if self.count == 1:
                raise ModelOutputLimitError('Model response reached its token limit; narrow the request')
            assert [m['content'] for m in messages if m['role'] == 'user'] == ['Read the public page.']
            return {'content': 'Observed.'}
    controller = BrowserChat(tmp_path, model_factory=lambda **kwargs: Model(), browser_factory=FakeBrowser,
                             pause_on_output_limit=True)
    controller._routed_text = 'Read the public page.'
    controller.last_route = 'browser'
    answer = controller.ask('Read the public page.')
    saved_browser = controller._browser
    assert 'paused' in answer.lower() and not saved_browser.closed
    assert controller.context_status['state'] == 'paused'
    assert controller.context_status['reason'] == 'output_limit'
    assert controller.resume() == 'Observed.'
    assert controller._browser is saved_browser and saved_browser.calls == []
    assert controller.context_status['state'] == 'idle'
    with pytest.raises(ValueError, match='paused'):
        controller.resume()
    controller.close()


def test_resume_never_resets_provider_budget_or_skips_required_readback():
    class Model:
        vision = False
        def context_assessment(self, messages, tools, *, recovery=False):
            return {'state': 'insufficient', 'admitted': False, 'telemetry': {'reason': 'provider_rejected_context_epoch'}}
        def new_context_epoch(self):
            raise AssertionError('Resume cannot waive the provider rejection')
        def chat(self, *args, **kwargs):
            raise AssertionError('Unsafe request must not dispatch')
    actor = BrowserAgent(Model(), FakeBrowser())
    actor.ask('Keep the complete task.')
    assert actor.context_status['reason'] == 'context_budget'
    original = deepcopy(actor.messages)
    actor.resume()
    assert actor.messages == original and actor.paused


@pytest.mark.parametrize('json_mode', [False, True])
def test_provider_length_stop_is_typed_before_any_partial_action(json_mode):
    from ledger.browser import ModelOutputLimitError
    model = LocalOllama(thinking=False, output_tokens=2048)
    model.json_tools = json_mode
    model.request = lambda *args: {'done_reason': 'length', 'message': {'content': '{"tool":"browser_click"'},
                                 'prompt_eval_count': 100, 'eval_count': 2048}
    with pytest.raises(ModelOutputLimitError):
        model.chat([{'role': 'user', 'content': 'Observe.'}], FakeBrowser.tools)


def test_actor_envelope_is_explicit_and_does_not_change_legacy_defaults(tmp_path):
    assert LocalOllama().generation_options()['num_predict'] == 8192
    created = []
    def factory(**kwargs):
        created.append(kwargs)
        model = LocalOllama(**kwargs)
        model.preflight = lambda: None
        return model
    controller = BrowserChat(tmp_path, model_factory=factory, browser_factory=FakeBrowser,
                             actor_thinking=False, actor_output_tokens=2048, actor_context_headroom=2048)
    controller._start()
    assert created == [{'thinking': False, 'output_tokens': 2048, 'context_headroom': 2048}]
    controller.close()


def test_observation_headroom_requests_checkpoint_before_hard_capacity():
    messages = [{'role': 'user', 'content': 'x' * 50000}]
    ordinary = LocalOllama(thinking=False, output_tokens=2048)
    reserved = LocalOllama(thinking=False, output_tokens=2048, context_headroom=2048)
    assert ordinary.context_assessment(messages, [])['admitted']
    pressure = reserved.context_assessment(messages, [])
    assert pressure['state'] == 'recovery' and not pressure['admitted']
    assert pressure['telemetry']['reason'] == 'reserved_checkpoint_capacity_reached'
    recovery = reserved.context_assessment(messages, [], recovery=True)
    assert recovery['admitted'] and recovery['telemetry']['observation_reserve'] == 0
    assert recovery['telemetry']['context_limit'] == 32768


def test_explicit_tool_limit_resume_keeps_completed_action_in_transcript():
    class Model:
        vision = False
        def chat(self, messages, tools):
            if any(m['role'] == 'tool' for m in messages):
                assert [m['content'] for m in messages if m['role'] == 'user'] == ['Observe once.']
                return {'content': 'Observed once.'}
            return {'content': '', 'tool_calls': [{'function': {'name': 'browser_snapshot', 'arguments': {}}}]}
    browser = FakeBrowser()
    actor = BrowserAgent(Model(), browser, max_tools=1)
    actor.ask('Observe once.')
    assert actor.context_status['reason'] == 'tool_limit'
    assert actor.resume() == 'Observed once.'
    assert browser.calls == [('browser_snapshot', {})]
