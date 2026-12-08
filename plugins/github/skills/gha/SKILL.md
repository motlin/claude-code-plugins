---
name: gha
description: Debug and fix failing GitHub Actions checks for the current commit. Use when asked to fix CI, GHA, or GitHub Actions failures.
---

# GitHub Actions Fix

Use the `code:cli`, `git:git-workflow`, and `git:commit` skills when available.

Run `git fetch`, then find the failing runs for `HEAD` and read their logs:

```bash
gh run list --commit HEAD --limit 10
gh run view <run-id>
gh run view <run-id> --log-failed
```

In remote-only CI mode (`"ciRemoteOnly": true` in `.llm/settings.json`; the `build:ci-remote-only` skill shows the check), prefer fixing the failures from the logs, then pushing and watching as the `build:ci-remote-only` skill describes, over reproducing them locally. A narrow local run of one failing test is fine when it is quicker.

Otherwise, fix the failures and reproduce and verify the fix locally; if the failure can't be reproduced locally (e.g. it depends on CI-only secrets or runners), say so in the report. Stage only the files changed to fix CI, then commit:

```bash
git commit --fixup HEAD
```
