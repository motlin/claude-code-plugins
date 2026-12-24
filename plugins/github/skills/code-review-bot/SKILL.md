---
name: code-review-bot
description: Address the user's review comments on a pull request, reply in each comment's thread as the repository's GitHub App bot, and keep watching for more feedback, merge conflicts, and failed GitHub Actions checks. Use when the user says they left comments or feedback on a PR, asks you to reply as a bot, asks you to watch a PR for feedback, asks what to review next, or asks you to open the pull requests or questions that wait on them.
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
- `review`: the user submitted a review of an open pull request, with a summary or a verdict such as `APPROVED`. A review that only holds inline comments is reported as those comments.
- `conflict`: one of the user's open pull requests conflicts with its base branch.
- `failure`: a check failed on one of the user's open pull requests. Cancelled checks don't count.

Keep the state file outside the repository, such as in the session's scratch directory, and pass the same file every time. It records what was already reported, so nothing is reported twice or missed between runs. Every time the watcher exits with news, start it again before handling what it printed. If it exits with an error, find the cause before starting it again.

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

## Stay inside GitHub's rate limits

Every `gh` call from you, your background loops and every agent you started draws on one account quota: 5,000 REST requests an hour, and a separate 5,000 points an hour for GraphQL, which `gh pr view`, `gh pr list` and `gh pr checks` use. GitHub also refuses bursts with a secondary limit while quota remains. A refusal reads "API rate limit exceeded".

Read the quota before starting anything that makes many calls, and whenever a call is refused. This call is free:

```bash
gh api rate_limit --jq '.resources | {core, graphql}'
```

- Size background loops to the quota. Count the calls one round makes, multiply by the rounds per hour and by the number of loops and agents running, and lengthen the interval until the total is well under the limit.
- Prefer one batched query over a call per pull request.
- When a call is refused, stop calling. Do not retry in a loop. Tell every agent you started to stop its `gh` calls, tell the user the limit was hit and when it resets, and schedule one wake-up for after the reset.
- Find what used the quota and fix it before resuming, as you would any other failure.

### Verify locally while GitHub is limited

While the limit holds, CI results cannot be read and new runs may not start, so verification moves to local builds until the reset. Local builds are slow and contend for the machine, so run them one at a time:

- Start one subagent that owns local builds, on a Sonnet or Opus model, and keep it for the whole limited period. Only this agent runs builds. Every other agent, and you, send it a request and wait for its answer.
- A request names one commit and the narrowest build that verifies it. The build owner runs requests in order, one commit at a time, in its own worktree, never two builds at once.
- It reports each result with the commit, the command and the failing output, and does not fix anything itself.
- Order the queue by what the user is waiting on: approved pull requests first, bottom of each stack first.
- Never push only to trigger CI while limited. When the limit lifts, stop the build owner once its current build ends and go back to CI.

## Choose what the user reviews next

When the user asks what to review next, or for the next batch, offer the pull requests that their approval would let land. Query GitHub for the current state each time instead of relying on an earlier list.

Include a pull request when all of these are true:

- It does not conflict with its base.
- It has no approval that still holds.
- It is not waiting on you: every question the user asked is answered, and every change they asked for is pushed.
- Everything below it in its stack is approved or in the same batch, or it can move below what is not. See "Move ready pull requests ahead of blocked ones".

Put small and uncontroversial ones first, such as added tests, renames and one-line fixes, and keep the pull requests of one stack together, bottom first. Leave out anything over about 1,000 changed lines and offer to split it instead. Don't repeat one from an earlier batch unless it has changed since.

For each, give the link, what it does in one line, and its size. List separately the threads where the bot asked the user something and has no answer yet, because those hold up work too.

## Open what waits on the user in their browser

The user reviews in the browser and may not see a question in the terminal. When a bot reply asks the user something, open it in their browser without being asked, once per question. Open any other tabs only when asked, and open exactly the set asked for.

Link to a pull request's main page, not its `/changes` view, unless the user asks for that view.

Give the browser one URL per argument. An unquoted variable holding several URLs is one argument in zsh, and the browser opens it as a single broken address. Write the URLs to a file, one per line, and pass them with `xargs`:

```bash
xargs open -na "Google Chrome" --args --profile-directory="Default" < urls.txt
```

On another machine the user names, run the same command there over `ssh`. Tell the user how many tabs opened and how they are grouped, bottom of each stack first, so they can pick where to start.

### Recent pull requests the user has not touched

When the user asks to open recent pull requests, open every open pull request created in the window they give, 24 hours when they give none, that has no sign of them: no conversation comment, no inline comment and no review from the user. An approval comment counts as a sign. Replace the values on the first line:

```bash
owner=<owner> repo=<repo> user=<user-login>
since=$(date -u -v-24H +%Y-%m-%dT%H:%M:%SZ)
gh pr list --repo "$owner/$repo" --state open --limit 300 --json number,createdAt \
    --jq ".[] | select(.createdAt >= \"$since\") | .number" |
while read -r number; do
    signs=$(
        {
            gh api "repos/$owner/$repo/issues/$number/comments" --paginate --jq '.[].user.login'
            gh api "repos/$owner/$repo/pulls/$number/comments" --paginate --jq '.[].user.login'
            gh api "repos/$owner/$repo/pulls/$number/reviews" --paginate --jq '.[].user.login'
        } | grep -c -x "$user"
    )
    [ "$signs" -eq 0 ] && echo "https://github.com/$owner/$repo/pull/$number"
done > urls.txt
```

A pull request the user read without writing anything looks untouched. Say so when you report the count.

### Bot replies the user has not answered

When the user asks to open the questions waiting on them, open every place where the bot spoke last and the user has neither replied nor resolved it:

- a review thread that is not resolved and whose last comment is the bot's;
- a pull request conversation whose last comment, ignoring CI and other automation, is the bot's.

Open each at the bot's last comment, using the comment's own URL, so the tab lands on the thread. Whether a thread is resolved is only in the GraphQL API:

```bash
gh api graphql --paginate -f query='
query($endCursor: String) {
  repository(owner: "OWNER", name: "REPO") {
    pullRequests(states: OPEN, first: 20, after: $endCursor) {
      pageInfo { hasNextPage endCursor }
      nodes {
        number
        reviewThreads(first: 100) {
          nodes { isResolved comments(last: 1) { nodes { author { login } url } } }
        }
        comments(last: 15) { nodes { author { login } url } }
      }
    }
  }
}'
```

The cursor variable must be named `$endCursor` and the query must select `pageInfo { hasNextPage endCursor }`. With any other name `--paginate` requests the first page again and again until the account's rate limit is used up.

Most bot replies are reports of finished work, not questions. List the ones that ask something first, and tell the user how many of each there are.

## Land approved pull requests

Some users approve a pull request by writing "LGTM", as a conversation comment or as the summary of a review, rather than submitting an approving review. Treat it as approval of the pull request's content at the moment it was written.

- Merge an approved pull request once it is at the bottom of its stack, its required checks are green, and its branch is up to date with the base. Then rebase what is stacked above it.
- When the base requires branches to be up to date, every merge puts the other open pull requests behind, and each needs a new CI run before it can merge. Put the approved pull requests in one stack, bottom first, so they land together in one CI run. Keep unapproved pull requests above the approved ones.
- When a required check fails for a transient reason, such as a rate limit or a runner error, re-run the failed jobs with `gh run rerun <run-id> --failed`, and look for the cause in parallel.

### Decide whether an approval still holds

An approval covers the lines the user read. After every push to an approved pull request, compare its patch with the approved one before deciding anything. Compare without context lines, because a rebase can change those while every added and removed line stays the same:

```bash
git diff -U0 <approved-base> <approved-head> | git patch-id --stable
git diff -U0 <new-base> <new-head> | git patch-id --stable
```

The approved head is the one the pull request had when the user approved it. When the ids differ, read what differs with `git range-diff <approved-base>..<approved-head> <new-base>..<new-head>`.

The approval holds when:

- the ids are the same;
- the only difference is in files that CI generates or re-records;
- the only difference is a line that dropped out because an approved pull request that landed earlier already made the same change.

In the last two cases, tell the user in the conversation what changed. Any other difference ends the approval, however small, including a rename, a formatting fix, or a conflict resolution that changes a line. Then:

- Delete the user's LGTM comment when you push the change, not later, and tell the user in the conversation what changed. A deleted comment cannot be restored, so delete it only after comparing the patches yourself, never on another agent's word.
- GitHub cannot delete a submitted review, so when the LGTM is in one, tell the user that it no longer holds.
- Never write an LGTM on the user's behalf.

### Move ready pull requests ahead of blocked ones

A pull request that will not land soon holds up everything stacked above it. That happens when the user asks for a rewrite, says they dislike the approach, or approves a pull request that sits above unapproved ones. Before starting on the blocked one, look at what is above it:

- Find the pull requests that don't depend on it. Try each one with `git rebase --onto <base-of-blocked> <head-of-the-one-beneath-it> <its-head-sha>`, which leaves its branch alone because it is given a commit. A clean rebase is not enough, because the code may still use something the blocked pull request adds, so also build it and run its tests without the blocked one.
- Move the independent ones below it, with the approved ones at the bottom, then restack the rest.
- When only part of a pull request is blocked or controversial, offer to split off the rest so that it can land first.
- Check each approval as described in "Decide whether an approval still holds".

Tell the user the new order and which pull requests stayed above the blocked one because they depend on it.

### Land everything while the user is away

When the user is about to go offline, or the computer may sleep, set up the approved pull requests so that GitHub merges them without this session. Do this without waiting to be asked, once the user has put you in charge of merging, and tell them what will land.

GitHub refuses auto-merge on stacked pull requests ("Auto-merge is not supported for stacked pull requests"), so land the whole stack through its top pull request:

- Pick only pull requests with the user's LGTM that you expect to pass CI. Leave out any that conflict or whose approval would not hold after the rebase.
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
