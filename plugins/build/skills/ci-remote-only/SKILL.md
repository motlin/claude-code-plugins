---
name: ci-remote-only
description: Prefer pushing and watching GitHub Actions over local builds, for repositories that opt in with `ciRemoteOnly` set to true in `.llm/settings.json`. Use when another skill finds remote-only CI mode on, after rebasing or reordering a stack in such a repository, or when the user asks to push and watch CI instead of building locally.
---

# CI Remote-Only Mode

Some repositories run CI on every pull request and take tens of minutes to build locally. They opt in to remote-only CI mode, and skills that would build or test locally prefer to push and watch CI instead.

## Check the setting

```bash
jq --exit-status .ciRemoteOnly "$(git rev-parse --show-toplevel)/.llm/settings.json"
```

The mode is on only when this prints `true`. A missing file, a missing key, or any other value means off, and the calling skill keeps its local build steps.

The user turns the mode on by putting this in `.llm/settings.json` at the repository root:

```json
{ "ciRemoteOnly": true }
```

`.llm/` is untracked and belongs to one worktree. Each worktree needs its own `.llm/settings.json`, or a `.llm` symlink to a shared directory.

## Don't test a rebased stack locally

This is where local builds waste the most time. After a rebase, reorder, or fixup that rewrites many stacked commits, don't run `git test run` over the stack, and don't run the `build:test-branch` or `build:test-all` skills on it. Twenty-five commits at tens of minutes each is hours of local building for checks CI runs anyway.

Instead, push each rewritten branch with a lease, bottom to top, and let CI check each pull request. Fix whatever goes red as described below. Resolve conflicts in recorded expected files during the rebase by taking the base branch's side; CI shows any that need updating.

## Prefer CI over local builds

While the mode is on, prefer pushing and watching CI over a local build or full test suite as the gate before committing, pushing, or moving on. Pushing replaces `git test run`, `just precommit`, and full `mvn` or `npm test` runs.

A narrow local run is fine when it is quicker than waiting for CI, such as one test class or module to show a red/green step.

Git hooks still run on every commit; never bypass them with `--no-verify`.

## Push and watch

Run these in order.

### Commit

Commit with the `git:commit` skill. A change to an existing commit is a `git commit --fixup <sha>` commit. Fold fixups in with the `git:git-rebase` skill before pushing, so CI tests the commits that will merge.

### Find the pull request

```bash
gh pr view --json number,url,headRefName,headRefOid
```

Workflows in these repositories usually run on `pull_request` only, so a branch without a pull request gets no CI. If the branch has no pull request, open a draft one only when the user has already authorized pull requests for this work, such as a standing instruction for a stack. Otherwise push the branch, report that it has no pull request, and stop.

### Push with a lease

```bash
git push --force-with-lease origin <branch>
```

In a stack, a rebase rewrites every branch above the changed one; push each rewritten branch, bottom to top. Never push to `main`.

### Watch the checks

Confirm the pull request's `headRefOid` equals `git rev-parse HEAD`, then watch:

```bash
gh pr checks <number> --watch --fail-fast
```

In Claude Code, run it in the background and continue when it exits. In Codex, run it in the foreground with the longest timeout allowed. If it reports no checks yet, the new run has not registered; wait with a condition check until `gh pr checks <number>` lists checks, rather than rerunning the push.

Exit status 0 means every check passed.

### Fix red checks

Find the failed runs and save their logs, which can run past 10K lines:

```bash
gh pr checks <number> --json name,state,link
gh run view <run-id> --log-failed > <scratch>/ci-<run-id>.log
```

Read the end of each log and fix the failures from it. A test that compares output against a recorded expected file prints the actual output in the log: copy it into the expected file by hand rather than rebuilding locally to rerecord it.

Commit each fix as a fixup of the commit that introduced the failure, fold it in with the `git:git-rebase` skill, push again, and watch again.

Don't change code for a failure the change could not have caused, such as a runner outage or a billing block. Report it instead. Stop and report when the same check fails the same way after a fix.

## Report

Start the final message with one of:

- "✅ **CI passed** on `<short sha>` (<pull request url>)"
- "✅ **CI passed** on `<short sha>` (<pull request url>) after fixing [brief description]"
- "⛔ **CI failed** on `<short sha>`": name the failing checks and what was tried
- "⏸️ **Pushed without CI**": the branch has no pull request
