---
name: code-review-bot
description: Address the user's review comments on a pull request, reply in each comment's thread as the repository's GitHub App bot, and keep watching for more feedback, merge conflicts, and failed GitHub Actions checks. Use when the user says they left comments or feedback on a PR, asks you to reply as a bot, or asks you to watch a PR for feedback.
---

# Code Review Bot

Use the `code:cli`, `git:git-workflow`, and `git:commit` skills when available.

Resolve `<plugin-root>` before running plugin scripts:

- In Claude Code, use `${CLAUDE_PLUGIN_ROOT}`.
- In Codex, use the plugin root that contains this `skills/code-review-bot/SKILL.md` file.

## Start watching first

Start the watcher in the background before reading any comments, so that nothing written in the meantime is missed:

```bash
<plugin-root>/scripts/watch-pull-requests <owner>/<repo> <user-login> <state-file>
```

It polls once a minute and exits as soon as there is something new, printing each item:

- `comment`: the user wrote an inline or conversation comment on any pull request in the repository, merged and closed ones included.
- `conflict`: one of the user's open pull requests conflicts with its base branch.
- `failure`: a check failed on one of the user's open pull requests. Cancelled checks don't count.

Keep the state file outside the repository, such as in the session's scratch directory, and pass the same file every time. It records what was already reported, so nothing is reported twice or missed between runs. Every time the watcher exits with news, start it again before handling what it printed. If it exits with an error, find the cause before starting it again.

The watcher does not see the text of a submitted review. Read reviews whenever you read a pull request's comments.

Keep watching until the user says to stop. A pull request that is merged or closed drops out of the conflict and check reports by itself.

## Read the new comments

Read inline comments, reviews, and conversation comments. Track the highest comment id already handled, and read only comments newer than it:

```bash
gh api repos/<owner>/<repo>/pulls/<number>/comments \
    --jq '.[] | select(.id > <last-id>) | "\(.id) \(.user.login) \(.path):\(.line) reply_to=\(.in_reply_to_id)\n\(.body)\n---"'
gh api repos/<owner>/<repo>/pulls/<number>/reviews --jq '.[] | "\(.id) \(.user.login) \(.state): \(.body)"'
gh api repos/<owner>/<repo>/issues/<number>/comments --jq '.[] | "\(.id) \(.user.login): \(.body)"'
```

Handle only comments from the user. Comments from other bots, such as coverage or deploy reports, are not feedback.

## Handle each comment

Decide whether each comment asks for a change or asks a question.

- A change request: make the change with red/green TDD where it touches behavior. Commit it as a fixup of the commit it changes, run the `build:precommit` skill, fold the fixups in with the `git:git-rebase` skill, and push with `git push --force-with-lease`. Run every check that failed in CI before pushing again. In remote-only CI mode, `build:precommit` defers to the `build:ci-remote-only` skill, so prefer pushing and watching CI over running the checks locally.
- A question: answer it in the thread, and don't change code. When the answer suggests a change, describe the options in the reply and ask which the user wants.

Investigate before replying. For example, when the user asks why the code doesn't reuse an existing utility, find that utility and check whether it fits before answering.

## Handle conflicts and failed checks

Handle these without waiting for the user to notice them. Conflicts come first: the user can review a pull request whose CI is red, running or cancelled, but not one that conflicts with its base. A conflict at the bottom of a stack holds up every pull request above it.

- A conflict: rebase the pull request onto its base branch, resolve the conflicts with the `git:conflicts` skill, run the `build:precommit` skill, and push with `git push --force-with-lease`. Then rebase every pull request stacked above it in the same round. When a merge caused the conflict, the pull requests that were stacked on the merged one usually need the same.
- A failed check: read the failing job's log and fix the cause as the `github:gha` skill describes. Commit the fix as a fixup of the commit that caused it.

When resolving a conflict:

- Read what the commit on the base changed, and keep the intent of both sides.
- Never merge a generated or recorded file by hand. Take the base's side and regenerate it, locally with the narrowest test that writes it, or through CI when only a full build can.
- Stop the rebase and ask when the resolution needs a decision that only the user can make, for example because the base changed the design the pull request builds on or already contains its change.
- Resolving a conflict can change what the user approved, so follow the approval rules under "Land approved pull requests".

GitHub computes `mergeable` lazily and often answers `UNKNOWN`. Before asking the user to review pull requests, and after restacking, check them with local test merges, which touch no worktree:

```bash
git fetch origin
gh pr list --state open --limit 300 --json number,headRefName,baseRefName \
    --jq '.[] | "\(.number) \(.headRefName) \(.baseRefName)"' |
while read -r number head base; do
    result=0
    git merge-tree --write-tree "origin/$base" "origin/$head" >/dev/null 2>&1 || result=$?
    case "$result" in
        0) ;;
        1) echo "#$number conflicts with $base" ;;
        *) echo "#$number could not be checked" ;;
    esac
done
```

## Reply as the bot

The bot is a GitHub App whose credentials live in a 1Password item, usually titled `<name>-bot GitHub App` after the repository or its owner. Find it with:

```bash
op item list | grep -i 'GitHub App'
```

Post as the bot only through the plugin's `github-app-gh` script. It mints a token and passes it to `gh` through `GH_TOKEN`, and it stops before running `gh` when minting fails, for example when 1Password times out waiting for authorization. Never set `GH_TOKEN="$(github-app-token ...)"` inline: when minting fails, that leaves `GH_TOKEN` empty, `gh` falls back to the user's own login, and the reply is posted as them:

```bash
<plugin-root>/scripts/github-app-gh '<1password-item>' \
    api -X POST repos/<owner>/<repo>/pulls/<number>/comments/<comment-id>/replies \
    -f body='<reply>' --jq '"\(.user.login) \(.html_url)"'
```

Check that the printed login ends in `[bot]`. If it doesn't, delete the reply with the user's permission and post it again once minting works. Never print the token, write it to a file, or put it in a command's output.

Reply in the thread of the comment being answered, never as a new top-level comment. A conversation comment has no thread, so answer it with a conversation comment: `gh api -X POST repos/<owner>/<repo>/issues/<number>/comments -f body='<reply>'`. Name the commit that holds the change, using the short sha after the push.

Write each reply so it stays accurate when someone rereads it later:

- Use past tense only for changes that are pushed. Describe anything not yet done in future tense.
- When a change is still in progress, say so plainly.
- When the reply asks the user a question, end with the question.

## Keep the conversation out of public replies

A pull request thread is public, and the conversation with the user is private. The user chooses on purpose what to write in each, so treat the two as separate and keep track of where each thing was said.

- In a reply, respond only to what is written in that thread. Describe the change and its technical reason.
- Never mention the conversation, or that anything was asked or decided outside the thread. Don't write "per your request", "as you asked in chat", or "as discussed".
- Never quote or paraphrase what the user said in the conversation: their reasons, opinions, plans, or decisions.
- When a change the user asked for in the conversation lands in the pull request, report it in the conversation. If a thread has to mention the change, state it as a plain fact about the commit.
- Never mention a file that another contributor could not open: one that is git-ignored, listed in `.git/info/exclude`, untracked, or outside the repository. That covers notes and task lists, scratch files, logs, local settings, and paths in the user's home directory. Refer only to files committed to the repository, by their repository-relative path.
- The same holds for commit messages, pull request titles, and pull request descriptions.
- When you hand a comment to a subagent, tell it which parts of its brief come from the thread and which are private background, and that private background must not appear in anything it posts.

## Land approved pull requests

Some users approve a pull request by writing "LGTM" as a conversation comment rather than submitting an approving review. Treat that comment as approval of the pull request's content at the moment it was written.

- When you change an approved pull request's content, delete the user's LGTM comment and tell the user in the conversation what changed. A rebase that leaves the patch identical (same `git patch-id --stable`) keeps the approval; any other change, including a conflict resolution or a re-recorded file, removes it. Never write an LGTM on the user's behalf.
- Merge an approved pull request once it is at the bottom of its stack, its required checks are green, and its branch is up to date with the base. Then rebase what is stacked above it.
- When the base requires branches to be up to date, every merge puts the other open pull requests behind, and each needs a new CI run before it can merge. Put the approved pull requests in one stack, bottom first, so they land together in one CI run. Keep unapproved pull requests above the approved ones.
- When a required check fails for a transient reason, such as a rate limit or a runner error, re-run the failed jobs with `gh run rerun <run-id> --failed`, and look for the cause in parallel.

### Land everything while the user is away

When the user is about to go offline, or the computer may sleep, set up the approved pull requests so that GitHub merges them without this session. Do this without waiting to be asked, once the user has put you in charge of merging, and tell them what will land.

GitHub refuses auto-merge on stacked pull requests ("Auto-merge is not supported for stacked pull requests"), so land the whole stack through its top pull request:

- Pick only pull requests with the user's LGTM that you expect to pass CI. Leave out any that conflict or whose patch would change.
- Rebase them into one line of commits on the base branch, test the top commit locally, and dissolve the stack with `gh stack unstack <stack-number>`.
- Change the top pull request's base to the base branch before pushing. Changing it afterwards starts a second run on the same commit, the two cancel each other, and the cancelled required check blocks the merge.
- Push the top branch, then turn on auto-merge with the GraphQL mutation `enablePullRequestAutoMerge`. Don't use `gh pr merge --auto`, which merges immediately when nothing blocks the pull request.
- Set up only one such pull request. When the base requires branches to be up to date, the first merge leaves any other one behind.
- Cancel CI on every other pull request, and confirm that the remaining run is on the pushed commit.

After it merges, close the other pull requests whose commits it carried, with a comment that names it. GitHub doesn't mark them as merged after a rebase merge.

### Keep the runners free

CI runners are shared, so a run on an unapproved pull request delays the approved ones. While approved pull requests are waiting to land, keep a background loop that cancels queued and running pull request runs on branches whose pull request has no LGTM from the user, with `gh api -X POST repos/<owner>/<repo>/actions/runs/<run-id>/cancel`. Leave runs on the default branch alone. Every push and every merge that restacks a pull request starts new runs, so a one-time sweep is not enough. A cancelled pull request gets a new run the next time it is rebased.

## Report

After each batch of replies, tell the user in the conversation which comments you handled, what changed, and which replies ask them a question. Include any conflicts and failed checks you fixed. Then say that the watcher is running again.
