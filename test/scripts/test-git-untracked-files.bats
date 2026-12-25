#!/usr/bin/env bats

setup() {
    PROJECT_ROOT="$(command cd "$BATS_TEST_DIRNAME/../.." && pwd)"
    SCRIPTS="$PROJECT_ROOT/plugins/git/scripts"
}

# A pipe holds up to 64 KB, so the status output has to exceed that to catch a
# check that stops reading at the first match and kills `git status`.
@test "dirty tree checks report untracked files when git status prints more than a pipe holds" {
    REPOSITORY="$BATS_TEST_TMPDIR/repository"
    git init --quiet "$REPOSITORY"
    command cd "$REPOSITORY"
    touch "$(printf 'x%.0s' {1..200})"-{1..500}.txt
    [ "$(git status --porcelain | wc -c)" -gt 65536 ]

    run "$SCRIPTS/check-dirty-tree.sh" </dev/null
    [ "$status" -eq 0 ]
    [ "$output" = " Untracked files exist." ]

    run "$SCRIPTS/check-local-modifications"
    [ "$status" -eq 1 ]
    [[ "$output" == *"- Untracked files exist"* ]]
}
