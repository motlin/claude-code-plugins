#!/usr/bin/env bats

# Each poll reads inline comments, conversation comments, and pull requests from
# files named for the poll, so a test scripts what GitHub says over time.
setup() {
    PROJECT_ROOT="$(command cd "$BATS_TEST_DIRNAME/../.." && pwd)"
    STUBS="$BATS_TEST_TMPDIR/stubs"
    STATE="$BATS_TEST_TMPDIR/state.json"
    mkdir -p "$STUBS"
    echo 0 >"$BATS_TEST_TMPDIR/polls"

    cat >"$STUBS/gh" <<STUB
#!/usr/bin/env bash
cd "$BATS_TEST_TMPDIR"
case "\$*" in
    *repos/o/r/pulls/comments*)
        echo "\$((\$(cat polls) + 1))" >polls
        kind=inline default='[]'
        ;;
    *repos/o/r/issues/comments*) kind=conversation default='[]' ;;
    *graphql*) kind=pulls default='{"data":{"repository":{"pullRequests":{"nodes":[]}}}}' ;;
esac
poll="\$(cat polls)"
if [ -e "\$kind-\$poll" ]; then cat "\$kind-\$poll"; else echo "\$default"; fi
[ ! -e "\$kind-\$poll-fails" ]
STUB
    # A failing sleep ends a test that would otherwise poll forever.
    cat >"$STUBS/sleep" <<STUB
#!/usr/bin/env bash
[ "\$(cat "$BATS_TEST_TMPDIR/polls")" -lt 3 ]
STUB
    chmod +x "$STUBS/gh" "$STUBS/sleep"
    printf '{"since":"2020-01-01T00:00:00Z","comments":[],"problems":[]}\n' >"$STATE"
}

# comment <id> <author> <created-at> <body>
comment() {
    printf '[{"id":%s,"html_url":"https://example.com/%s","user":{"login":"%s"},"created_at":"%s","path":"a.txt","line":7,"body":"%s"}]\n' "$1" "$1" "$2" "$3" "$4"
}

# pull <author> <head> <mergeable> <failed-count> <cancelled-count>
pull() {
    printf '{"data":{"repository":{"pullRequests":{"nodes":[{"number":5,"url":"https://example.com/pull/5","author":{"login":"%s"},"headRefOid":"%s","baseRefName":"main","mergeable":"%s","reviews":{"nodes":[]},"commits":{"nodes":[{"commit":{"statusCheckRollup":{"contexts":{"checkRunCountsByState":[{"state":"FAILURE","count":%s},{"state":"CANCELLED","count":%s}],"statusContextCountsByState":[]}}}}]}}]}}}}\n' "$1" "$2" "$3" "$4" "$5"
}

# review <author> <state> <submitted-at> <body>
review() {
    pull alice aaa MERGEABLE 0 0 | jq -c --arg author "$1" --arg state "$2" --arg submitted "$3" --arg body "$4" \
        '.data.repository.pullRequests.nodes[0].reviews.nodes = [{url: "https://example.com/review", state: $state, submittedAt: (if $submitted == "" then null else $submitted end), body: $body, author: {login: $author}}]'
}

watch_pull_requests() {
    run env PATH="$STUBS:$PATH" "$PROJECT_ROOT/plugins/github/scripts/watch-pull-requests" o/r alice "$STATE"
}

polls() {
    cat "$BATS_TEST_TMPDIR/polls"
}

@test "watch-pull-requests reports the user's new comments once" {
    comment 1 example-bot '2020-01-02T00:00:00Z' 'from a bot' >"$BATS_TEST_TMPDIR/inline-1"
    comment 2 alice '2019-01-01T00:00:00Z' 'too old' >"$BATS_TEST_TMPDIR/conversation-1"
    comment 3 alice '2020-01-02T00:00:00Z' 'Rename this' >"$BATS_TEST_TMPDIR/inline-2"
    comment 3 alice '2020-01-02T00:00:00Z' 'Rename this' >"$BATS_TEST_TMPDIR/inline-3"

    watch_pull_requests
    [ "$status" -eq 0 ]
    [ "$output" = "comment 3 https://example.com/3 a.txt:7 2020-01-02T00:00:00Z
Rename this
---" ]
    [ "$(polls)" = 2 ]

    watch_pull_requests
    [ "$status" -ne 0 ]
    [ "$output" = "" ]
}

@test "watch-pull-requests reports the user's new review summaries once" {
    review alice PENDING '' 'Not submitted yet' >"$BATS_TEST_TMPDIR/pulls-1"
    review alice COMMENTED '2020-01-02T00:00:00Z' 'Split this up' >"$BATS_TEST_TMPDIR/pulls-2"
    review alice COMMENTED '2020-01-02T00:00:00Z' 'Split this up' >"$BATS_TEST_TMPDIR/pulls-3"

    watch_pull_requests
    [ "$status" -eq 0 ]
    [ "$output" = "review https://example.com/review COMMENTED 2020-01-02T00:00:00Z
Split this up
---" ]
    [ "$(polls)" = 2 ]

    watch_pull_requests
    [ "$status" -ne 0 ]
    [ "$output" = "" ]
}

@test "watch-pull-requests reports an approving review without a summary" {
    review alice APPROVED '2020-01-02T00:00:00Z' '' >"$BATS_TEST_TMPDIR/pulls-1"

    watch_pull_requests

    [ "$status" -eq 0 ]
    [ "$output" = "review https://example.com/review APPROVED 2020-01-02T00:00:00Z

---" ]
}

@test "watch-pull-requests ignores other people's reviews, old ones, and ones that only hold inline comments" {
    review bob APPROVED '2020-01-02T00:00:00Z' 'Nice' >"$BATS_TEST_TMPDIR/pulls-1"
    review alice APPROVED '2019-01-02T00:00:00Z' 'Old' >"$BATS_TEST_TMPDIR/pulls-2"
    review alice COMMENTED '2020-01-02T00:00:00Z' '' >"$BATS_TEST_TMPDIR/pulls-3"

    watch_pull_requests

    [ "$status" -ne 0 ]
    [ "$output" = "" ]
    [ "$(polls)" = 3 ]
}

@test "watch-pull-requests reports a conflict once until it is resolved" {
    pull alice aaa CONFLICTING 0 0 >"$BATS_TEST_TMPDIR/pulls-1"
    pull alice aaa UNKNOWN 0 0 >"$BATS_TEST_TMPDIR/pulls-2"
    pull alice aaa CONFLICTING 0 0 >"$BATS_TEST_TMPDIR/pulls-3"

    watch_pull_requests
    [ "$status" -eq 0 ]
    [ "$output" = "conflict https://example.com/pull/5 with main" ]

    watch_pull_requests
    [ "$status" -ne 0 ]
    [ "$output" = "" ]

    echo 0 >"$BATS_TEST_TMPDIR/polls"
    pull alice aaa MERGEABLE 0 0 >"$BATS_TEST_TMPDIR/pulls-1"
    pull alice aaa CONFLICTING 0 0 >"$BATS_TEST_TMPDIR/pulls-2"
    watch_pull_requests
    [ "$status" -eq 0 ]
    [ "$output" = "conflict https://example.com/pull/5 with main" ]
}

@test "watch-pull-requests reports failed checks once per head and ignores cancelled ones" {
    pull alice aaa MERGEABLE 0 34 >"$BATS_TEST_TMPDIR/pulls-1"
    pull alice aaa MERGEABLE 2 34 >"$BATS_TEST_TMPDIR/pulls-2"
    pull alice bbb MERGEABLE 1 0 >"$BATS_TEST_TMPDIR/pulls-3"

    watch_pull_requests
    [ "$status" -eq 0 ]
    [ "$output" = "failure https://example.com/pull/5 at aaa" ]
    [ "$(polls)" = 2 ]

    watch_pull_requests
    [ "$status" -eq 0 ]
    [ "$output" = "failure https://example.com/pull/5 at bbb" ]
}

@test "watch-pull-requests ignores other authors' pull requests" {
    pull bob aaa CONFLICTING 3 0 >"$BATS_TEST_TMPDIR/pulls-1"

    watch_pull_requests

    [ "$output" = "" ]
    [ "$(polls)" = 3 ]
}

@test "watch-pull-requests starts from now without a state file and stops when GitHub fails" {
    STATE="$BATS_TEST_TMPDIR/new-state.json"
    comment 3 alice '2020-01-02T00:00:00Z' 'Before the watcher started' >"$BATS_TEST_TMPDIR/inline-1"
    touch "$BATS_TEST_TMPDIR/pulls-2-fails"

    watch_pull_requests

    [ "$status" -ne 0 ]
    [ "$output" = "" ]
    [ "$(polls)" = 2 ]
}

@test "watch-pull-requests rejects missing arguments" {
    run "$PROJECT_ROOT/plugins/github/scripts/watch-pull-requests" o/r

    [ "$status" -eq 2 ]
    [[ "$output" == *"Usage: watch-pull-requests <owner>/<repo> <user-login> <state-file>"* ]]
}
