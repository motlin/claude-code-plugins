---
name: git-rebase
description: Rebase local commits on the configured upstream using the plugin rebase script.
---

# Git Rebase

Resolve `<plugin-root>` before running plugin scripts:

- In Claude Code, use `${CLAUDE_PLUGIN_ROOT}`.
- In Codex, use the plugin root that contains this `skills/git-rebase/SKILL.md` file.

Run `git status`. If there are uncommitted changes, stop and report them.

Then run this, with no added arguments:

```bash
<plugin-root>/scripts/rebase
```

It reads `UPSTREAM_REMOTE`, which defaults to `upstream`, and `UPSTREAM_BRANCH`, which defaults to `main`. When the repository has no `upstream` remote, pass `UPSTREAM_REMOTE=origin`, and suggest adding `export UPSTREAM_REMOTE=origin` to the project's `.envrc`.

Other rebase commands pick the wrong base: `git rebase` and `git replay` don't know the upstream, and `git pull --rebase` and `git rebase @{upstream}` use the branch's tracking info, such as `origin/<current-branch>`.

## Outcomes

- Success: report success.
- Merge conflicts: use the `git:conflicts` skill.
- Other errors: report the specific error and stop.
