---
name: todos
applies: any
shard: whole-repo
invokes: "the TODO comments in {paths} and the open tasks in the repository's .llm/todo.md"
evidence: "Each commit names the TODO comment it removes or the task it completes, quoting its text, and shows the change working: a test that covers it, or the command output that proves it. The build and tests pass after it."
---

Do the small pending work the repository already wrote down. There are two sources:

- `TODO` comments in the shard's code. Find them with `git grep -n TODO`.
- Open `[ ]` tasks in the repository's own `.llm/todo.md`, beside the repository, not in your worktree, since `.llm/` is not in git. Read it with the `markdown-tasks:tasks` skill's `task_get.py`, and never edit it from the track. Skip tasks marked `[>]`, because another session is working on them, and tasks marked `[!]`.

Do every item small enough to finish and prove in one commit with no decision a maintainer would want to make, one commit per item. In the commit that does a `TODO` comment's work, delete the comment. For a task, return an `afterKept` step that marks it done with the `markdown-tasks:tasks` skill's `task_mark.py`, passing the absolute path of the repository's `.llm/todo.md` and `--title` with the task's first line, so the task is checked off only once the branch survives verify and gate.

Check every open `[ ]` task, whatever its size, for work that is already done, and return each one whose every part the base commit contains in `alreadyDone`, with the commit or code that shows it. A fresh agent confirms the evidence and marks the task done, even when this track commits nothing. Work that sits only on an unlanded branch is not done. A `TODO` comment whose work is already done is an ordinary item: delete it in its own commit, with the same evidence.

An item that needs a design decision is a finding with the change you would build, and the idea phase builds it. Leave an item untouched when it is too large for one commit, or when it waits on something outside the repository, such as another project's release or access the run does not have. Never add a task to `.llm/todo.md` and never add a `TODO` comment. With nothing done, commit nothing.
