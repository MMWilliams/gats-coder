# gats-coder handoff (pointer)

The task in flight is Ledger Remote, in the worktree C:/Users/reese/gats-coder/.claude/worktrees/ledger-remote-control (branch feature/ledger-remote-control). Its full handoff, kept current, is that worktree's .claude/HANDOFF.md: read it, starting at 'NEWEST 2026-11-11 20:40' in section 5.

1. Goal: Ledger Remote runs the apartment search with phone approvals; plus (11-11) context handling for long-horizon web tasks.
2. Files changed 11-11: ledger/memguard.py + tests/test_memguard.py (commit 3e8afd5, branch fix/memguard-pagefile, worktree .claude/worktrees/memguard-pagefile); installed copy ~/bin/memguard.py. Trial artifacts in C:/Users/reese/outputs/ledger-qwen38-trials-20261111.
3. Decisions 11-11 (user): measure before changing context code; restart the LedgerRemoteAgent worker; fix the 27b failures by having the memory guard count page-file growth room.
4. Failed or wrong: the first diagnosis (schema/tool requests crash qwen3.8:27b) was wrong; the memory guard was killing the runner. use_mmap and draft_num_predict 0 change nothing.
5. Next step: fix B committed 9bece2f; small27 queued. Read the worktree handoff NEWEST entry, then the small27 log.
6. Checks: in the ledger-remote-control worktree, `C:/Users/reese/miniconda3/python.exe -B -m pytest tests/test_browser_provider_recovery.py -q -p no:cacheprovider` -> 19 passed (includes the small24 livelock repro). Main checkout has unrelated uncommitted work; leave it.
