import json, tempfile, subprocess
from pathlib import Path
from ledger.goal_loop import GoalLoop, _end, _final_props, _success, _next_edge, loop_dir
from ledger.llm import FakeBackend
from ledger.planner import PlanConfig
from ledger.journal import Journal, current_run
import tests.test_goal_loop as t

tmp = Path(tempfile.mkdtemp())
root = t._git_repo(tmp)
memory = str(root / '.ledger' / 'memory.jsonl')
goal = GoalLoop(['repo.clean', 'tests.pass:unit', 'patch.applied:target'], task_id='goal', root=root, cfg=PlanConfig(), max_episodes=2, memory_path=memory)
run_kwargs = {'gate': lambda *a, **k: True, 'slots': ['target'], 'test_cmd': t.TEST_CMD, 'backend': FakeBackend(t._respond)}
before = set(goal.read_digest().what_is_true)
run_dir = loop_dir(root, n=0)
_, _, jp = goal._run_repo_episode(root, run_dir, frozenset(['repo.clean','tests.pass:unit','patch.applied:target']), [], cfg=PlanConfig(), gate=run_kwargs['gate'], slots=['target'], backend=FakeBackend(t._respond), test_cmd=t.TEST_CMD)
print('journal_path=', jp)
entries = current_run(Journal.read(str(jp)))
for e in entries:
    if e.get('t') in ('END', 'ESCALATION', 'PLAN', 'OBSERVE'):
        print(e.get('t'), 'final_props=', e.get('final_props'), 'success=', e.get('success'), 'next=', e.get('next'))
print('END->', _end(jp))
print('final_props=', _final_props(jp))
print('success=', _success(jp))
print('next_edge=', _next_edge(jp))
