---
name: finish
description: Run the completion pipeline (commit, precommit, rebase, simplify) after a task that changed files or git state, before returning control to the user.
---

# Finish Workflow

If the working tree is clean and there is nothing to verify, report that there is nothing to finish.

Use the caller's prompt as the commit intent. Run every applicable step, in order:

- Commit with the `git:commit` skill, distilling the caller's prompt into a single-line message. Commit before precommit because `git test run HEAD` refuses a dirty tree and tests the committed `HEAD`.
- Run the `build:precommit` skill. Cached successes pass quickly.
- Rebase with the `git:git-rebase` skill.
- Review the committed diff for reuse, quality, and efficiency, and make cleanup changes when warranted.
- If cleanup changed anything, create a fixup commit for `HEAD`.
- Run the `build:precommit` skill again.

In remote-only CI mode (`"ciRemoteOnly": true` in `.llm/settings.json`; the `build:ci-remote-only` skill shows the check), `build:precommit` follows the `build:ci-remote-only` skill, which pushes and watches CI rather than building locally. Skip the first `build:precommit` run so CI runs once, after the rebase and any cleanup fixup.

If the work added many tests or the suite got slower, a `code:test-speed` pass is an option. Judge whether it is warranted and mention it to the user when it is.
