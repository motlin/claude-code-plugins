---
name: test-all
description: Run git-test on every local branch that contains upstream, fix failures in a subagent that folds each fix into the breaking commit, and loop until all commits pass. Use when asked to run or fix test-all.
---

# Test All

Resolve `<plugin-root>` first: in Claude Code use `${CLAUDE_PLUGIN_ROOT}`; in Codex use the plugin root that contains this `skills/test-all/SKILL.md` file.

Check for remote-only CI mode (`"ciRemoteOnly": true` in `.llm/settings.json`; the `build:ci-remote-only` skill shows the check) first. When it is on, skip git-test across the branches, especially right after rebasing a stack. Push each rewritten branch with a lease, read `gh pr checks <number>` for each local branch with an open pull request, and fix each red one in a subagent that follows the `build:ci-remote-only` skill for that branch. Report branches without a pull request instead of testing them.

Otherwise run with a timeout of at least 30 minutes:

```bash
<plugin-root>/scripts/test-all
```

The script runs `<plugin-root>/scripts/test-branch` on every local branch that contains `${UPSTREAM_REMOTE:-upstream}/${UPSTREAM_BRANCH:-main}`. That writes the branch name to `JUSTFILE_BRANCH` and runs `git test run --retest --verbose --verbose` over the branch's commits. With the default `FAIL_FAST=false` it continues past failures, so read the output for failed branches instead of trusting the exit code; `FAIL_FAST=true` stops at the first failure. A failure leaves HEAD detached at the failing commit.

When a branch fails, spawn a subagent to repair it, naming the failing branch. Direct it to, in order:

- Fix the failure following the `build:precommit` skill.
- Commit the fix with `git commit --fixup <sha>` targeting the commit that broke the build, following the `git:commit` skill.
- Replay the branch onto the fixup commit: `git replay --onto HEAD HEAD^..<branch>`.
- Autosquash non-interactively: `GIT_SEQUENCE_EDITOR=true git rebase --autosquash ${UPSTREAM_REMOTE:-upstream}/${UPSTREAM_BRANCH:-main}`.
- Resolve rebase conflicts with the `git:conflicts` skill.

Don't fix, commit, or rebase in the main thread: fixes made on git-test's detached HEAD without that replay are stranded off the branch. Then rerun `<plugin-root>/scripts/test-all`, which resumes where it left off, and repeat until everything passes.

Never run `git test forget-results`; the cache lets the script skip already-passing commits.
