"""Host-control acceptance matrix, before implementation.

Requirement/source                    Runnable check / independently expected outcome
Remote cancel must outrank the model   This module: zero later dispatch/completion after cancel.
Approval refusal/timeout stops task    Guarded browser signals propagate; transcript remains paired.
Unknown mutation outcome stays held   Uncertain pause cannot resume or overwrite known receipts.
Pause retains task/browser/privacy    BrowserChat forwards signal unchanged, keeps state, no secret prose.
Legacy ordinary tool errors recover   RuntimeError still becomes TOOL ERROR and model can continue.

Run: python -B -m pytest -q tests/test_browser_host_control.py --tb=short -W error
These are scripted-model integration checks against real BrowserAgent/BrowserChat.
"""
from copy import deepcopy

import pytest

from ledger import browser as runtime
from ledger.browser_chat import BrowserChat


def call(name='browser_click', ident='first'):
    return {'id': ident, 'function': {'name': name, 'arguments': {}}}


class Browser:
    logins = None
    tools = [runtime.function_tool('browser_click', 'Click observed target', {}, []),
             runtime.function_tool('browser_snapshot', 'Observe', {}, [])]
    def __init__(self, *args, **kwargs):
        self.calls = []
        self.closed = False
        self.hook = None
    def call(self, name, arguments):
        self.calls.append((name, deepcopy(arguments)))
        if self.hook:
            return self.hook(name, arguments)
        return {'text': 'Observed successful dispatch receipt.'}
    def close(self):
        self.closed = True


class Model:
    vision = False
    def __init__(self, decisions):
        self.decisions = iter(decisions)
        self.calls = []
        self.after_inference = None
    def preflight(self): pass
    def chat(self, messages, tools, **kwargs):
        self.calls.append(deepcopy(messages))
        result = next(self.decisions)
        if self.after_inference:
            self.after_inference()
        return result


@pytest.mark.parametrize('reason,uncertain', [('approval_denied', False), ('approval_timeout', False),
                                           ('uncertain_action', True)])
def test_tool_host_pause_propagates_and_closes_pending_batch_without_dispatch(reason, uncertain):
    signal = runtime.HostPaused(reason=reason, uncertain=uncertain)
    browser = Browser()
    def stop(*args): raise signal
    browser.hook = stop
    model = Model([{'content': '', 'tool_calls': [call(), call(ident='second')]},
                   {'content': 'Must not run.'}])
    actor = runtime.BrowserAgent(model, browser)
    with pytest.raises(runtime.HostPaused) as caught:
        actor.ask('Perform the original task.')
    assert caught.value is signal and len(model.calls) == 1
    assert len(browser.calls) == 1 and not browser.closed
    assert actor.context_status['state'] == 'paused'
    assert actor.context_status['reason'] == reason
    assert actor.context_status['can_resume'] is (not uncertain)
    results = [m for m in actor.messages if m['role'] == 'tool']
    assert [m['tool_call_id'] for m in results] == ['first', 'second']
    assert 'TOOL ERROR' not in ''.join(m['content'] for m in results)
    assert 'not executed' in results[1]['content'].lower()
    if uncertain:
        assert 'unknown' in results[0]['content'].lower()
        with pytest.raises(ValueError, match='resum'):
            actor.resume()
        original = deepcopy(actor.messages)
        with pytest.raises(runtime.HostPaused):
            actor.ask('A new prompt cannot reconcile the unknown action.')
        assert actor.messages == original and len(browser.calls) == 1


def test_host_cancel_before_inference_never_dispatches_and_is_not_resumable():
    def check(): raise runtime.HostCancelled()
    model = Model([])
    actor = runtime.BrowserAgent(model, Browser(), host_control=check)
    with pytest.raises(runtime.HostCancelled): actor.ask('Do this.')
    assert model.calls == []
    assert actor.context_status['state'] == 'cancelled'
    assert not actor.context_status['can_resume']
    with pytest.raises(ValueError, match='resum'): actor.resume()


@pytest.mark.parametrize('completion', ['tool', 'text'])
def test_cancel_during_inference_prevents_action_and_terminal_completion(completion):
    cancelled = False
    def check():
        if cancelled: raise runtime.HostCancelled()
    def cancel():
        nonlocal cancelled
        cancelled = True
    decision = ({'content': '', 'tool_calls': [
        {'function': {'name': 'task_finish', 'arguments': {'status': 'completed', 'summary': 'Done'}}}]}
        if completion == 'tool' else {'content': 'Done'})
    model = Model([decision]); model.after_inference = cancel
    browser = Browser()
    actor = runtime.BrowserAgent(model, browser, host_control=check,
                                 completion_protocol='task_finish-v1' if completion == 'tool' else 'legacy')
    with pytest.raises(runtime.HostCancelled): actor.ask('Do this.')
    assert browser.calls == [] and actor.terminal_decision is None
    assert not any(event['accepted'] for event in actor.terminal_events)


def test_cancel_from_progress_is_checked_before_dispatch():
    cancelled = False
    def check():
        if cancelled: raise runtime.HostCancelled()
    def progress(_):
        nonlocal cancelled
        cancelled = True
    browser = Browser()
    model = Model([{'content': '', 'tool_calls': [call()]}])
    actor = runtime.BrowserAgent(model, browser, host_control=check)
    with pytest.raises(runtime.HostCancelled): actor.ask('Click once.', progress)
    assert browser.calls == []
    assert actor.messages[-1]['role'] == 'tool'
    assert 'not executed' in actor.messages[-1]['content'].lower()


def test_cancel_after_tool_preserves_its_receipt_and_skips_remaining_batch():
    cancelled = False
    def check():
        if cancelled: raise runtime.HostCancelled()
    def completed(*args):
        nonlocal cancelled
        cancelled = True
        return {'text': 'Actual successful first-action receipt.'}
    browser = Browser(); browser.hook = completed
    model = Model([{'content': '', 'tool_calls': [call(), call(ident='second')]}])
    actor = runtime.BrowserAgent(model, browser, host_control=check)
    with pytest.raises(runtime.HostCancelled): actor.ask('Two actions.')
    assert len(browser.calls) == 1
    results = [m for m in actor.messages if m['role'] == 'tool']
    assert results[0]['content'] == 'Actual successful first-action receipt.'
    assert results[1]['tool_call_id'] == 'second' and 'not executed' in results[1]['content'].lower()


def test_cancel_raised_by_completion_verifier_cannot_become_success():
    def verifier(): raise runtime.HostCancelled()
    actor = runtime.BrowserAgent(Model([{'content': '', 'tool_calls': [call()]}]),
                                 Browser(), check_complete=verifier)
    with pytest.raises(runtime.HostCancelled): actor.ask('Verify this.')
    assert not any(m.get('content', '').startswith('Verified completion:') for m in actor.messages)


def test_ordinary_tool_exception_still_reaches_model_as_tool_error():
    browser = Browser()
    def failed(*args): raise RuntimeError('Ordinary read/control validation error')
    browser.hook = failed
    model = Model([{'content': '', 'tool_calls': [call()]}, {'content': 'Observed blocker.'}])
    actor = runtime.BrowserAgent(model, browser)
    assert actor.ask('Try it.') == 'Observed blocker.'
    assert 'TOOL ERROR: RuntimeError' in model.calls[1][-1]['content']


def test_controller_preserves_pause_browser_and_original_task_through_resume(tmp_path):
    signal = runtime.HostPaused(reason='approval_denied')
    browser = Browser()
    def stop(*args): raise signal
    browser.hook = stop
    model = Model([{'content': '', 'tool_calls': [call()]}, {'content': 'Observed blocker.'}])
    controller = BrowserChat(tmp_path, model_factory=lambda **kw: model,
                             browser_factory=lambda *args, **kw: browser)
    controller._routed_text = 'Original request.'; controller.last_route = 'browser'
    with pytest.raises(runtime.HostPaused) as caught: controller.ask('Original request.')
    assert caught.value is signal and not browser.closed and controller._agent is not None
    assert controller.context_status['can_resume']
    assert controller.resume() == 'Observed blocker.'
    assert [m['content'] for m in model.calls[-1] if m['role'] == 'user'] == ['Original request.']
    assert len(browser.calls) == 1
    controller.close()


def test_controller_cancel_during_router_does_not_start_browser(tmp_path):
    cancelled = False
    def check():
        if cancelled: raise runtime.HostCancelled()
    class Router:
        model = 'test'
        def preflight(self): pass
        def generation_options(self): return {'num_ctx': 32768, 'num_predict': 512}
        def request(self, *args):
            nonlocal cancelled
            cancelled = True
            return {'message': {'content': '{"intent":"browser","task":"","needs_login":false}'}}
    browsers = []
    controller = BrowserChat(tmp_path, model_factory=lambda **kw: Router(), host_control=check,
                             browser_factory=lambda *args, **kw: browsers.append(True))
    with pytest.raises(runtime.HostCancelled): controller.ask('Open a page.')
    assert browsers == []


def test_host_signals_bypass_exception_handlers_but_not_baseexception():
    assert not issubclass(runtime.HostCancelled, Exception)
    assert not issubclass(runtime.HostPaused, Exception)


def test_cancel_arriving_during_terminal_receipt_prevents_accepted_completion():
    cancelled = False
    def check():
        if cancelled: raise runtime.HostCancelled()
    decision = {'content': '', 'tool_calls': [{'function': {'name': 'task_finish',
                'arguments': {'status': 'completed', 'summary': 'Done'}}}]}
    actor = runtime.BrowserAgent(Model([decision]), Browser(), host_control=check,
                                 completion_protocol='task_finish-v1')
    # ask() initializes its broker, so wrap at the trusted browser dispatch guard.
    def guard(*args):
        original = actor._terminal_broker.call
        def complete(arguments):
            nonlocal cancelled
            result = original(arguments)
            cancelled = True
            return result
        actor._terminal_broker.call = complete
    actor.browser.before_tool_dispatch = guard
    with pytest.raises(runtime.HostCancelled): actor.ask('Finish only if still active.')
    assert actor.terminal_decision is None and actor.completion_channel is None
    assert actor.terminal_events and not any(e['accepted'] for e in actor.terminal_events)
    assert actor.terminal_events[-1]['accepted_before_host_stop'] is True
    assert actor.terminal_events[-1]['host_interruption'] == 'cancelled'


def test_cancel_during_failed_inference_outranks_transport_error():
    cancelled = False
    def check():
        if cancelled: raise runtime.HostCancelled()
    class Failing(Model):
        def chat(self, *args, **kwargs):
            nonlocal cancelled
            cancelled = True
            raise RuntimeError('Transport failed while cancelled')
    actor = runtime.BrowserAgent(Failing([]), Browser(), host_control=check)
    with pytest.raises(runtime.HostCancelled): actor.ask('Read a page.')
    assert actor.context_status['state'] == 'cancelled'


def test_legacy_progress_callback_error_is_not_converted_to_tool_error():
    def progress(_): raise RuntimeError('Host progress transport failed')
    browser = Browser()
    actor = runtime.BrowserAgent(Model([{'content': '', 'tool_calls': [call()]}]), browser)
    with pytest.raises(RuntimeError, match='Host progress'):
        actor.ask('Observe.', progress)
    assert browser.calls == []


def test_invalid_host_metadata_still_interrupts_and_cannot_leak_prose():
    signal = runtime.HostPaused(reason='private host exception detail', uncertain='invalid')
    assert signal.reason == 'invalid_host_control' and signal.uncertain is True
    assert 'private host exception detail' not in str(signal)
    browser = Browser()
    def stop(*args): raise signal
    browser.hook = stop
    actor = runtime.BrowserAgent(Model([{'content': '', 'tool_calls': [call()]}]), browser)
    with pytest.raises(runtime.HostPaused): actor.ask('Observe.')
    assert not actor.context_status['can_resume']
    assert 'private host exception detail' not in str(actor.messages)


def test_explicit_host_review_preserves_exact_history_budget_pins_and_original_task(tmp_path):
    signal = runtime.HostPaused(reason='uncertain_action', uncertain=True)
    browser = Browser()
    browser.pending_readback = {'source-1': {'sha256': 'immutable-pin'}}
    def stop(*args): raise signal
    browser.hook = stop
    model = Model([{'content': '', 'tool_calls': [call()]}, {'content': 'Current state needs inspection.'}])
    model.budget = {'recovery_attempts': 2, 'epoch': 4, 'provider_rejection': 'retained'}
    def reset_forbidden(): raise AssertionError('Host review must not reset provider epoch')
    model.new_context_epoch = reset_forbidden
    controller = BrowserChat(tmp_path, model_factory=lambda **kw: model,
                             browser_factory=lambda *args, **kw: browser)
    controller._routed_text = 'Original task.'; controller.last_route = 'browser'
    with pytest.raises(runtime.HostPaused): controller.ask('Original task.')
    actor = controller._agent
    history = deepcopy(actor.messages)
    pins = deepcopy(browser.pending_readback)
    budget = deepcopy(model.budget)
    receipt = controller.acknowledge_host_review('approval-123')
    assert receipt['host_review_id'] == 'approval-123' and receipt['prior_action_outcome'] == 'unknown'
    assert actor.messages[:-1] == history and actor.messages[-1]['role'] == 'user'
    marker, payload = actor.messages[-1]['content'].split('\n', 1)
    assert marker.startswith('[LEDGER HOST NOTICE -') and 'not a new user request' in marker
    import json
    notice = json.loads(payload)
    assert notice['host_notice'] == 'uncertain_action_review' and notice['original_task_unchanged'] is True
    assert all(notice[key] == value for key, value in receipt.items())
    assert [i for i, m in enumerate(actor.messages) if m['role'] == 'system'] == [0]
    assert 'unknown' in actor.messages[-2]['content'].lower()
    assert browser.pending_readback == pins and model.budget == budget
    assert controller._browser is browser and controller._model is model and controller._agent is actor
    assert len(model.calls) == 1 and len(browser.calls) == 1
    assert actor.context_status['can_resume'] and actor.context_status['state'] == 'paused'
    assert controller.resume() == 'Current state needs inspection.'
    assert sum(m['content'] == 'Original task.' for m in actor.messages) == 1
    assert len(browser.calls) == 1 and browser.pending_readback == pins and model.budget == budget
    controller.close()


@pytest.mark.parametrize('review_id', ['', None, 'private arbitrary prose', 'x' * 129])
def test_invalid_host_review_cannot_clear_uncertainty(review_id):
    browser = Browser()
    def stop(*args): raise runtime.HostPaused(reason='uncertain_action', uncertain=True)
    browser.hook = stop
    actor = runtime.BrowserAgent(Model([{'content': '', 'tool_calls': [call()]}]), browser)
    with pytest.raises(runtime.HostPaused): actor.ask('Original task.')
    history = deepcopy(actor.messages)
    with pytest.raises(ValueError, match='approval identifier'):
        actor.acknowledge_host_review(review_id)
    assert not actor.context_status['can_resume'] and actor.messages == history


def test_review_cannot_revive_cancelled_task():
    def stop(): raise runtime.HostCancelled(uncertain=True)
    actor = runtime.BrowserAgent(Model([]), Browser(), host_control=stop)
    with pytest.raises(runtime.HostCancelled): actor.ask('Original task.')
    with pytest.raises(ValueError, match='uncertain paused'):
        actor.acknowledge_host_review('approval-123')
    assert actor.context_status['state'] == 'cancelled' and not actor.context_status['can_resume']


def test_host_review_preserves_real_provider_budget_and_enforced_source_pins(tmp_path):
    import json
    import re
    from types import SimpleNamespace
    from ledger.browser_work import WORK_TOOLS
    browser = runtime.Browser.__new__(runtime.Browser)
    browser.logins = None; browser._credential_mode = False
    browser._work = None; browser._work_scope = 'host-review-pins'
    browser._work_observations = browser._work_observation_chars = 0
    browser.data = SimpleNamespace(output=tmp_path)
    browser.tools = deepcopy(WORK_TOOLS) + [runtime.function_tool('browser_snapshot', 'Observe', {}, [])]
    browser._call = lambda *args: {'text': '### Page\n- Page URL: https://example.test\n### Snapshot\n- paragraph [ref=e1]: Original exact evidence\n'}
    browser.set_context_usage(0, 120000)
    try:
        result = browser.call('browser_snapshot', {})['text']
        source = re.search(r'^source_id: (\S+)$', result, re.M).group(1)
        receipt = json.loads(browser.call('work_checkpoint', {
            'summary': 'Chosen evidence.', 'next_step': 'Read it back.', 'source_ids': [source]})['text'])
        browser.context_checkpoint_committed(receipt)
        model = runtime.LocalOllama(thinking=False)
        prepared = model.prepare_request([{'role': 'user', 'content': 'Original task.'}], [])
        model._budget().observe(prepared, {'prompt_eval_count': 100, 'eval_count': 5})
        model._budget().recovery_attempts = 2
        model._budget().rejection = {'requested_tokens': 33000, 'context_limit': 32768}
        budget = deepcopy(model._budget().__dict__)
        pins = deepcopy(browser._work_source_readback_pending)
        def hold(): raise runtime.HostPaused(reason='uncertain_action', uncertain=True)
        actor = runtime.BrowserAgent(model, browser, host_control=hold)
        with pytest.raises(runtime.HostPaused): actor.ask('Original task.')
        history = deepcopy(actor.messages)
        actor.acknowledge_host_review('approval-real-contract')
        assert actor.messages[:-1] == history
        assert model._budget().__dict__ == budget
        assert browser._work_source_readback_pending == pins
        assert browser._work_readback_checkpoint == receipt['checkpoint_id']
        assert browser.context_readback_required()
        with pytest.raises(ValueError, match='Readback required'):
            browser.call('browser_snapshot', {})
    finally:
        if browser._work is not None:
            browser.work.close()
