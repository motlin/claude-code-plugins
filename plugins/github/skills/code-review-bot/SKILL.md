---
name: code-review-bot
description: Address the user's review comments on a pull request, reply in each comment's thread as the repository's GitHub App bot, and keep watching the pull request for more feedback. Use when the user says they left comments or feedback on a PR, asks you to reply as a bot, or asks you to watch a PR for feedback.
---

# Code Review Bot

Use the `code:cli`, `git:git-workflow`, and `git:commit` skills when available.

Resolve `<plugin-root>` before running plugin scripts:

- In Claude Code, use `${CLAUDE_PLUGIN_ROOT}`.
- In Codex, use the plugin root that contains this `skills/code-review-bot/SKILL.md` file.

## Start watching first

Start the listener in the background before reading any comments, because it misses changes made before it starts:

```bash
gh event listen --resource https://github.com/<owner>/<repo>/pull/<number> \
    --event com.github.pull_request.review.submitted.v1,com.github.pull_request.state.changed.v1 \
    --timeout 24h
```

The listener exits after the first event. Every time it exits, start it again before reading the pull request, then read what changed. Events carry no details.

Every bot reply also submits a review, so the bot's own replies wake the listener. When the only new reviews come from the bot, restart the listener and say nothing.

The listener has no event for a conversation comment, the kind written in the box at the bottom of the pull request. The user writes those too, for example "LGTM" or feedback about the pull request as a whole, and none of them wakes the listener. Beside the listener, run a background loop that reads the conversation comments once a minute and exits when the user has written one that no later bot comment answers:

```bash
gh api --paginate repos/<owner>/<repo>/issues/<number>/comments \
    --jq '.[] | "\(.id) \(.user.login) \(.created_at): \(.body)"'
```

When it exits, start it again before handling what it found. When watching several pull requests, run the same loop over all of them, and use it for inline comments as well.

Stop watching when the pull request is merged or closed, or when the user says to stop.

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

## Keep pull requests free of conflicts

The user cannot review a pull request that conflicts with its base. A pull request under review may be red or have its CI cancelled, but it must merge cleanly. This matters most at the bottom of a stack, where a conflict with the default branch hides every pull request above it.

Every merge into the default branch can put a conflict into any other open pull request, including ones nobody has touched for days. Check after each merge you make, and keep a background loop that checks every few minutes while you are watching, because the user and other sessions merge too.

Check with a local test merge instead of asking GitHub, which computes `mergeable` lazily and often answers `UNKNOWN`:

```bash
git fetch origin
gh pr list --state open --limit 300 --json number,headRefOid,baseRefName \
    --jq '.[] | "\(.number) \(.headRefOid) \(.baseRefName)"' |
while read -r number head base; do
    git merge-tree --write-tree --name-only "origin/$base" "$head" >/dev/null ||
        echo "#$number conflicts with $base"
done
```

`git merge-tree` exits non-zero on a conflict and prints the conflicted paths, without touching a worktree. When the repository fetches `refs/pull/*/head`, the head commits are already local. Report each conflict once per pair of head and base commits, so the loop stays quiet until something new conflicts.

Check every open pull request, not only the ones being reviewed now. The bottom of each stack is tested against the default branch, and each stacked pull request against the branch below it.

When a pull request conflicts, rebase its whole stack onto the base and push, without waiting to be asked:

- Resolve source conflicts by reading what the commit on the base changed, and keep the intent of both sides.
- Never merge a generated or recorded file by hand. Take the base's side and regenerate it, locally with the narrowest test that writes it, or through CI when only a full build can.
- When the conflict is not mechanical, because the base changed the design the pull request builds on or already contains its change, stop and tell the user what collides.
- Restack the pull requests above it in the same round, and run the test merge again on each before reporting.
- A resolution changes the patch, so the approval rule below applies to an approved pull request.

Tell the user which pull requests conflicted, what collided, and how each was resolved.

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

## Open what waits on the user in their browser

The user reviews in the browser and asks for tabs in two ways. Open tabs only when asked, and open exactly the set asked for.

Give the browser one URL per argument. An unquoted variable holding several URLs is one argument in zsh, and the browser opens it as a single broken address. Write the URLs to a file, one per line, and pass them with `xargs`:

```bash
xargs open -na "Google Chrome" --args --profile-directory="Default" < urls.txt
```

On another machine the user names, run the same command there over `ssh`. Tell the user how many tabs opened and how they are grouped, bottom of each stack first, so they can pick where to start.

### Recent pull requests the user has not touched

When the user asks to open recent pull requests, open every open pull request created in the window they give, 24 hours when they give none, that has no sign of them: no conversation comment, no inline comment and no review from the user. An approval comment counts as a sign. Open each at its changes view:

```bash
since=$(date -u -v-24H +%Y-%m-%dT%H:%M:%SZ)
gh pr list --state open --limit 300 --json number,createdAt \
    --jq ".[] | select(.createdAt >= \"$since\") | .number" |
while read -r number; do
    signs=$(
        {
            gh api "repos/{owner}/{repo}/issues/$number/comments" --paginate --jq '.[].user.login'
            gh api "repos/{owner}/{repo}/pulls/$number/comments" --paginate --jq '.[].user.login'
            gh api "repos/{owner}/{repo}/pulls/$number/reviews" --paginate --jq '.[].user.login'
        } | grep -c -x "$user"
    )
    [ "$signs" -eq 0 ] && echo "https://github.com/$owner/$repo/pull/$number/changes"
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

Some users approve a pull request by writing "LGTM" as a conversation comment rather than submitting an approving review. Treat that comment as approval of the pull request's content at the moment it was written.

- When you change an approved pull request's content, delete the user's LGTM comment and tell the user in the conversation what changed. A rebase that leaves the patch identical (same `git patch-id --stable`) keeps the approval; any other change, including a conflict resolution or a re-recorded file, removes it. Never write an LGTM on the user's behalf.
- Merge an approved pull request once it is at the bottom of its stack, its required checks are green, and its branch is up to date with the base. Then rebase what is stacked above it.
- When the base requires branches to be up to date, every merge puts the other open pull requests behind, and each needs a new CI run before it can merge. Put the approved pull requests in one stack, bottom first, so they land together in one CI run. Keep unapproved pull requests above the approved ones.
- When a required check fails for a transient reason, such as a rate limit or a runner error, re-run the failed jobs with `gh run rerun <run-id> --failed`, and look for the cause in parallel.

CI runners are shared, so a run on an unapproved pull request delays the approved ones. While approved pull requests are waiting to land, keep a background loop that cancels queued and running pull request runs on branches whose pull request has no LGTM from the user, with `gh api -X POST repos/<owner>/<repo>/actions/runs/<run-id>/cancel`. Leave runs on the default branch alone. Every push and every merge that restacks a pull request starts new runs, so a one-time sweep is not enough. A cancelled pull request gets a new run the next time it is rebased.

## Report

After each batch of replies, tell the user in the conversation which comments you handled, what changed, and which replies ask them a question. Then say that the listener is running again.
