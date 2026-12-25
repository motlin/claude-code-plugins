# How to queue work and run it with markdown-tasks

This guide gets work into `.llm/todo.md` and has the agent do it, one commit per task. The invocations are for Claude Code; Codex has the same skills.

## Before you start

- [Install](../../README.md#install-plugins) `markdown-tasks` and the [plugins it needs to execute tasks](README.md).
- Run `/build:test-setup` in the repository to configure `git test`. It expects a `just precommit` recipe, and asks about a custom test command when there is none.
- If the repository has no `upstream` remote, set the environment variable `UPSTREAM_REMOTE=origin`, because each task ends with a rebase on `upstream/main` by default.

## Fill the queue

Pick the skill that matches what you have. Each one appends to the queue, so you can use several.

| You have                | Run                                                   |
| ----------------------- | ----------------------------------------------------- |
| One piece of work       | `/markdown-tasks:add-one-task <description>`          |
| A planning conversation | `/markdown-tasks:plan-tasks`, before any coding       |
| A plan file             | `/markdown-tasks:import-plan <path>`                  |
| `TODO` comments in code | `/markdown-tasks:sweep-todos`, which adds all of them |

`import-plan` moves the plan file into `.llm/plans/` and adds two tasks after the plan's steps: one to verify the whole plan, and one to archive it. Without a path, it uses the plan from this conversation, or offers the newest one in `~/.claude/plans/`.

## Check that each task stands alone

Open `.llm/todo.md` and read each new task as if it were the only one, because [the agent that runs it sees nothing else](../../docs/posts/markdown-tasks/README.md). Check that it has:

- Absolute file paths
- Exact class, function, or command names
- Existing code to use as a pattern
- Dependencies and prerequisites
- The expected outcome
- Any background it shares with other tasks, repeated in full

Edit the file or ask the agent to fill in what is missing. Tasks swept from `TODO` comments need this most: they start with only the location and the comment text.

## Run the queue

To do only the next task, run:

```text
/markdown-tasks:do-one-task
```

It implements the first `[ ]` task, commits it, runs the precommit checks, rebases, and marks the task `[x]`. If the task fails, it stays `[ ]` and you get a report.

To work through the whole queue, run:

```text
/markdown-tasks:do-all-tasks
```

Add instructions after the name to limit the run, such as `/markdown-tasks:do-all-tasks stop after three tasks`. You see:

- A count of tasks still blocked from earlier runs, before the first task starts.
- One new commit per completed task.
- A failed task marked `[!]` with a `Blocked` line giving the reason, after which the run moves on to the next task.
- When no `[ ]` tasks remain, the list archived to `.llm/YYYY-MM-DD-todo.md`. Blocked tasks carry over into a new `.llm/todo.md`.

The run stops early, without archiving, when it cannot trust the result of a task, such as when uncommitted changes are left behind or the latest commit does not pass its checks. Fix the problem, then run it again to continue with the remaining tasks.

## Recover blocked tasks

Neither run skill picks up `[!]` tasks. To retry them:

```text
/markdown-tasks:markdown-unblock-tasks
```

It lists the blocked tasks in the queue and its archives from a dry run, then asks whether to recover them. When you confirm, it reopens every one as `[ ]` in `.llm/todo.md`, keeping the `Blocked` line. You cannot recover only some, so tell the agent which tasks you no longer want and it marks them complete afterwards.

Read the `Blocked` lines and fix what caused them, then run the queue again.
