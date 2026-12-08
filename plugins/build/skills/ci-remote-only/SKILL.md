---
name: ci-remote-only
description: Push and watch GitHub Actions instead of building locally, for repositories that opt in with `git config ci.remoteOnly true`. Use when another skill finds remote-only CI mode on, or when the user asks to push and watch CI instead of running local builds.
---

# CI Remote-Only Mode

Some repositories run CI on every pull request and take tens of minutes to build locally. They opt in to remote-only CI mode with a repo-local switch, and skills that would build or test locally push and watch CI instead.

## Check the switch

```bash
git config --type=bool --get ci.remoteOnly
```

The mode is on only when this prints `true`. No output (exit status 1) or `false` means off, and the calling skill keeps its local build steps.

The switch lives in the repository's shared config, so every worktree of the repository sees it. Turn it on or off with:

```bash
git config ci.remoteOnly true
git config --unset ci.remoteOnly
```

Only the user turns the switch on or off.

## Skip local builds

While the mode is on, don't run the build or tests locally as a gate before committing, pushing, or moving on: no `git test run`, `just precommit`, `mvn`, `npm test`, or similar, not even for one module. Run a local build only when the user asks for that specific run.

Git hooks still run on every commit. Never bypass them with `--no-verify`.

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

Read the end of each log and fix the failures from it. A test that compares output against a recorded expected file prints the actual output in the log: copy it into the expected file by hand. Don't run the test locally to rerecord it.

Commit each fix as a fixup of the commit that introduced the failure, fold it in with the `git:git-rebase` skill, push again, and watch again.

Don't change code for a failure the change could not have caused, such as a runner outage or a billing block. Report it instead. Stop and report when the same check fails the same way after a fix.

## Report

Start the final message with one of:

- "✅ **CI passed** on `<short sha>` (<pull request url>)"
- "✅ **CI passed** on `<short sha>` (<pull request url>) after fixing [brief description]"
- "⛔ **CI failed** on `<short sha>`": name the failing checks and what was tried
- "⏸️ **Pushed without CI**": the branch has no pull request
